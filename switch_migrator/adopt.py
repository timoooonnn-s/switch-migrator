"""What the switch has and the file does not, written down to be folded back.

`--check-config` already computes this. Every window ends with the switch and
the generated file diverged - that is not an accident but the designed outcome
of a window, because a window *is* "shut / no shut and eventually
troubleshooting if something doesn't work and maybe then changing some
parameters" (the engineer, D31). The next window's prep starts from the file,
and over a few windows the file stops describing the fleet. What suffers first
is `--preflight`, whose whole value is comparing a file against a switch.

So `--check-config --adopt` writes the divergence out, per switch, as a
worksheet for a human to fold into the generator's inputs.

**It is not a dump of EXTRA, and the 2026-12-02 review was wrong to say it
needed "no new decision".** Measured against the lab captures, the EXTRA list
holds three very different things, and one of them must never be carried
forward:

    adopt    a UNI port parameter or a hygiene line: the file is the authority
             on it and a hand-made one will be lost at the next plan.
    check    a platform VLAN at the global level. R9 says a DC leaf is flex-UNI
             I-SID throughout, so the question is not "which config.yaml key
             carries this forward" but "should this exist at all".
    refused  the fabric's own lines (`isis`, `spbm`, auto-sense) and link state
             (`shutdown` / `no shutdown`). On the lab node the EXTRA list held
             `isis enable` and `isis spbm 1` on a port auto-sense had made an
             NNI. Folded into a UNI port's config that is IS-IS on a server
             port - the exact thing `--preflight` calls an ERROR.

The file names the destination too, which the data gives for free: a statement
the switch has on EVERY port the generated file configures is a candidate for
`plan.port_lines` in config.yaml - one line, every future port - while one on a
single port is that port's own and the generator has no place for it.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from switch_migrator import config_check

ADOPT = "adopt"
CHECK = "check"
REFUSED = "refused"

# The fabric's. A UNI port does not run IS-IS: `preflight` reports a port that
# does as an ERROR, because it is an uplink or auto-sense has made it one. The
# generated file must never learn these from a switch.
_FABRIC = ("isis", "spbm", "auto-sense", "no auto-sense", "no isis", "no spbm")
# Link state, not configuration. The window is `shut` / `no shut`: adopting
# `no shutdown` would bake an operator's action on the night into the file that
# every later window is pasted from.
_STATE = frozenset({"shutdown", "no shutdown"})

_WHY_FABRIC = ("the fabric's own: a UNI port that runs IS-IS or auto-sense is "
               "an uplink, and --preflight calls one an ERROR")
_WHY_STATE = ("link state, not configuration - an operator sets this in the "
              "window and the file is pasted before it")
_WHY_GLOBAL = ("a platform VLAN, and R9 says a DC leaf is flex-UNI I-SID "
               "throughout: decide whether it should exist at all before "
               "deciding where to carry it")


@dataclass(frozen=True)
class Candidate:
    """One statement the switch has and the file does not."""

    context: str
    statement: str
    verdict: str
    why: str = ""
    on: int = 0               # contexts of this kind that have it
    of: int = 0               # contexts of this kind the file configures

    @property
    def everywhere(self) -> bool:
        """On every context of its kind that the file configures - so it looks
        like a standard line rather than one port's exception."""
        return self.of > 1 and self.on == self.of


def _kind(context: str) -> str:
    """Which family of context this is, so 'on every one of them' counts the
    comparable ones: ports with ports, MLTs with MLTs."""
    if context == config_check.GLOBAL:
        return config_check.GLOBAL
    return context.rsplit(" ", 1)[0] or context


def _verdict(candidate_context: str, statement: str) -> tuple[str, str]:
    if candidate_context == config_check.GLOBAL:
        return CHECK, _WHY_GLOBAL
    if statement in _STATE:
        return REFUSED, _WHY_STATE
    if statement.startswith(_FABRIC):
        return REFUSED, _WHY_FABRIC
    return ADOPT, ""


def candidates(result: config_check.CheckResult,
               file_contexts: tuple[str, ...]) -> list[Candidate]:
    """Every EXTRA finding of one switch, classified and counted."""
    of: dict[str, int] = {}
    for context in file_contexts:
        of[_kind(context or config_check.GLOBAL)] = of.get(
            _kind(context or config_check.GLOBAL), 0) + 1
    on: dict[tuple[str, str], int] = {}
    for finding in result.extra:
        key = (_kind(finding.context), finding.statement)
        on[key] = on.get(key, 0) + 1
    out: list[Candidate] = []
    for finding in result.extra:
        verdict, why = _verdict(finding.context, finding.statement)
        kind = _kind(finding.context)
        out.append(Candidate(finding.context, finding.statement, verdict, why,
                             on=on[(kind, finding.statement)], of=of.get(kind, 0)))
    return out


RULE = "# " + "-" * 69
WIDTH = 74              # the generated configs' own comment width


def _wrapped(text: str) -> list[str]:
    return [f"# {line}" for line in textwrap.wrap(text, WIDTH)]


def _grouped(items: list[Candidate]) -> list[tuple[str, dict[str, list[Candidate]]]]:
    """By reason, then by context - so a reason is written once above the lines
    it explains instead of after every one of them."""
    out: dict[str, dict[str, list[Candidate]]] = {}
    for item in items:
        out.setdefault(item.why, {}).setdefault(item.context, []).append(item)
    return sorted(out.items())


def render(switch: str, items: list[Candidate], source: str = "") -> str:
    """The worksheet. Every context line is a comment, so the file cannot be
    pasted into a switch - deliberately: it describes a switch that already has
    all of this, and pasting it anywhere else would configure the wrong box."""
    when = datetime.now().strftime("%Y-%m-%d %H:%M")
    standard = sorted({i.statement for i in items
                       if i.verdict == ADOPT and i.everywhere})
    lines = [f"# ADOPTED FROM {switch} - {when}", "#"]
    lines += _wrapped(
        "Statements this switch has that its generated config does not ask for. "
        "A window ends with the two diverged - that is what a window is - and "
        "the next plan starts from the file, so anything here is lost unless "
        "somebody puts it back. This is the worksheet for doing that.")
    lines.append("#")
    lines += _wrapped(
        "NOT A CONFIG. Every context line below is a comment, so this file "
        "cannot be pasted: the switch already has all of it, and another switch "
        f"should not. Read it beside {source or 'the generated config'} and "
        "config.yaml.")
    lines.append("#")
    if standard:
        lines += [RULE, "# ON EVERY PORT OR MLT THE FILE CONFIGURES"]
        lines += _wrapped(
            "So these are standard lines rather than one port's exception, and "
            "they belong in `plan.port_lines` / `plan.mlt_member_lines` in "
            "config.yaml - one line there, every future port on every switch "
            "(`standard.py` carries the current sets and why they differ).")
        lines += [RULE, *standard, ""]
    lines += _section(
        "ON ONE CONTEXT ONLY",
        "That context's own. If it should apply everywhere it goes into "
        + ("config.yaml like the block above" if standard else
           "`plan.port_lines` / `plan.mlt_member_lines` in config.yaml")
        + "; if it should not, the port is an exception and only a person can "
          "carry that.",
        [i for i in items if i.verdict == ADOPT and not i.everywhere])
    lines += _section(
        "DECIDE FIRST - not a question of where to carry these",
        "",
        [i for i in items if i.verdict == CHECK])
    lines += _section(
        "NEVER ADOPTED - listed so nobody goes looking for them",
        "",
        [i for i in items if i.verdict == REFUSED], comment=True)
    return "\n".join(lines) + "\n"


def _section(title: str, blurb: str, items: list[Candidate],
             comment: bool = False) -> list[str]:
    if not items:
        return []
    out = [RULE, f"# {title}"]
    if blurb:
        out += _wrapped(blurb)
    out.append(RULE)
    for why, by_context in _grouped(items):
        if why:
            out += [*_wrapped(why), "#"]
        for context, group in sorted(by_context.items()):
            out.append(f"# {context}")
            out += [("#   " if comment else "") + item.statement
                    for item in sorted(group, key=lambda i: i.statement)]
            out.append("")
    return out


def write(folder: Path, switch: str, text: str) -> Path:
    """`<output>/config/adopted/<switch>.adopted.txt`.

    Not `<switch>.cfg`, for two reasons that both end in somebody pasting the
    wrong thing: it is not a config, and `--check-config DIR` reads every
    `*.cfg` in a folder as a generated config - pointed at this folder it would
    compare the switch against its own leftovers.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{switch}.adopted.txt"
    path.write_text(text, encoding="utf-8")
    return path


def counts(items: list[Candidate]) -> dict[str, int]:
    return {verdict: sum(1 for i in items if i.verdict == verdict)
            for verdict in (ADOPT, CHECK, REFUSED)}
