"""Did the paste take? The generated config against the switch's own.

A generated `config/new/<switch>.cfg` is a few hundred lines pasted into a CLI.
A line the switch rejects scrolls past in the paste and is never seen again -
and a rejected `c-vid` or `untagged-traffic` is a server without its service
on the night. So after the paste, this reads the switch's running-config and
checks every statement the file asked for, one by one.

Both sides are reduced to statements per context - `interface mlt 401`,
`interface gigabitethernet 1/18`, `i-sid 2500695 elan`, or the global level -
with port lists and ranges expanded (the switch prints `1/18-1/20` where the
file said `1/18,1/19,1/20`), quoted names kept as written and everything else
lower-cased. Comments are ignored, which is also what keeps the commented-out
`[REVIEW]` blocks from being expected.

    MISSING  the file asked for it and the switch does not have it: rejected,
             or never pasted. An error.
    EXTRA    the switch has it in a context the file configures, and the file
             did not ask for it - leftovers, or a default the switch prints.
             A note, not an error.

The global level is exempt from EXTRA, because it holds far more than this file
ever writes - and that exemption had a hole in it. A hand-made change at the
global level was not EXTRA either, it was *invisible*: a `vlan create` typed
during a window to get a server talking is neither missing (the file never
asked for it) nor extra (the global level is not compared), so the next plan
never learns of it and `--preflight` goes on comparing a file that has stopped
describing the switch (idea I2, `docs/IDEAS.md`).

So the global level is compared for a short, named list of command families -
`WATCHED_GLOBAL` - rather than all of it. One of them is the whole reason this
is worth doing: a platform VLAN. R9 settled that every DC leaf is flex-UNI
I-SID throughout (2026-12-04), which makes a `vlan create` on one a deviation
somebody made by hand rather than a shape the tool should expect.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from switch_migrator import standard
from switch_migrator.parsers.common import expand_port_list

MISSING = "MISSING"
EXTRA = "EXTRA"
OK = "OK"

# lines that move between modes or end a block: not configuration
_MODE_LINES = {"exit", "end", "enable", "configure terminal", "config terminal",
               "configure", "conf t"}
_CONTEXT = re.compile(r"^(interface\s+(?:gigabitethernet|mlt)\s+\S+|i-sid\s+\d+(?:\s+\S+)?"
                      r"|router\s+.+|interface\s+\S+(?:\s+\S+)?)$")
# a port list in a statement: after 'port' / 'member', or the interface id
_PORT_LIST = re.compile(r"^(.*\b(?:port|member)\s+)(\S+)(.*)$")
_GIGE = re.compile(r"^interface gigabitethernet (\S+)$")

Statements = dict[str, set[str]]


def _normal(line: str) -> str:
    """Lower-case outside quotes, single spaces."""
    return " ".join(t if t.startswith('"') else t.lower()
                    for t in re.findall(r'"[^"]*"|\S+', line))


def _expand(statement: str) -> list[str]:
    m = _PORT_LIST.match(statement)
    if not m:
        return [statement]
    ports = expand_port_list(m.group(2))
    if not ports:
        return [statement]
    return [f"{m.group(1)}{p}{m.group(3)}" for p in ports]


def _contexts(head: str) -> list[str]:
    m = _GIGE.match(head)
    if not m:
        return [head]
    return [f"interface gigabitethernet {p}" for p in expand_port_list(m.group(1))
            ] or [head]


def statements(text: str) -> Statements:
    """{context: {statement}} of a VOSS config ('' is the global level)."""
    out: Statements = {}
    current = [""]
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            continue          # VOSS comments are whole lines; '#' in a name is not one
        line = _normal(raw)
        if not line:
            continue
        if line in _MODE_LINES:
            if line == "exit":
                current = [""]
            continue
        if standard.is_confirmation(line):
            # the answer to a (y/n) question the pasted line asked, not
            # configuration. A switch never prints it back, so counting it as a
            # statement reports one MISSING 'y' per port block - noise that
            # would hide the real MISSING lines this check exists to find.
            continue
        if _CONTEXT.match(line) and current == [""]:
            current = _contexts(line)
            for context in current:
                out.setdefault(context, set())
            continue
        for context in current:
            out.setdefault(context, set()).update(_expand(line))
    return out


@dataclass
class Finding:
    switch: str
    context: str
    statement: str
    status: str


@dataclass
class CheckResult:
    switch: str
    expected: int = 0
    present: int = 0
    findings: list[Finding] = field(default_factory=list)
    problem: str = ""               # the switch could not be checked at all
    # the contexts the generated file configures - `interface gigabitethernet
    # 1/18`, `interface mlt 401`, `i-sid 2500695 elan`. Kept because a reader
    # of the findings cannot otherwise tell "on one port" from "on every port
    # this file touches", and that is the difference between a `plan.port_lines`
    # line and one port's exception (`adopt.py`).
    file_contexts: tuple[str, ...] = ()

    @property
    def missing(self) -> list[Finding]:
        return [f for f in self.findings if f.status == MISSING]

    @property
    def extra(self) -> list[Finding]:
        return [f for f in self.findings if f.status == EXTRA]


_MLT_ENCAP = re.compile(r"^mlt (\d+) encapsulation dot1q$")


def _present(statement: str, got: set[str]) -> bool:
    """Is `statement` in effect, given what the switch prints?

    A switch prints a setting, not its absence: a 9.4 box shows no line at
    all for an admin-down port or for a port whose auto-sense was turned off.
    So `shutdown` holds when `no shutdown` is not printed, and `no X` holds
    when `X` is not printed."""
    if statement in got:
        return True
    if statement == "shutdown":
        return "no shutdown" not in got
    if statement.startswith("no "):
        return statement[3:] not in got
    # an MLT without static members (LACP: they join from the port) does not
    # print its tagging - `show mlt` shows it set (9.4 lab, round 3)
    m = _MLT_ENCAP.match(statement)
    if m is None:
        return False
    return not any(s.startswith(f"mlt {m.group(1)} member ") for s in got)


# The global command families compared against the file, and nothing else at
# that level. Each is here because the generated file is the authority on it
# and a hand-made one will not survive the next plan:
#
#   vlan create / vlan members / vlan i-sid  a platform VLAN. A DC leaf is
#       flex-UNI I-SID throughout (R9), so one of these is either ZTP's (the
#       onboarding and B-VLANs, which `excluded_vlans` already lists) or
#       somebody's hand during a window.
#
# `mlt` is deliberately NOT in the list, though the file writes global `mlt`
# lines. A new leaf's vIST is an MLT, ZTP owns it, and it would be a note on
# every switch on every run - and a note that fires every time is one the
# reader learns to skip, which costs the ones that mean something.
WATCHED_GLOBAL: tuple[str, ...] = ("vlan create", "vlan members", "vlan i-sid")
GLOBAL = "(global)"
# `vlan create 40 ...`, `vlan i-sid 40 20040`, `vlan members add 40 1/4`: the
# VLAN is the first number after the family, whether or not an `add`/`remove`
# stands in between.
_VLAN_AT = 2


def vlan_of(statement: str) -> int | None:
    """The VLAN a watched global statement is about, if it names one."""
    for token in statement.split()[_VLAN_AT:]:
        if token.isdigit():
            return int(token)
    return None


def _watched(statement: str, ignore_vlans: frozenset[int]) -> bool:
    if not statement.startswith(WATCHED_GLOBAL):
        return False
    vlan = vlan_of(statement)
    return vlan is None or vlan not in ignore_vlans


def check(switch: str, generated: str, running: str,
          ignore_vlans: Collection[int] = ()) -> CheckResult:
    """Every statement of `generated` against `running`.

    `ignore_vlans` is the site's `excluded_vlans`: the VLANs the tool never
    plans and ZTP or the fabric owns (1, the IST VLAN, the B-VLANs). A watched
    global statement about one of those is not a hand-made change, it is the
    switch being a switch.
    """
    result = CheckResult(switch)
    if not running.strip():
        result.problem = ("no running-config was read from the switch - it cannot "
                          "be checked")
        return result
    want, have = statements(generated), statements(running)
    result.file_contexts = tuple(sorted(c for c in want if c))
    for context in sorted(want):
        got = have.get(context, set())
        for statement in sorted(want[context]):
            result.expected += 1
            if _present(statement, got):
                result.present += 1
            else:
                result.findings.append(Finding(switch, context or GLOBAL,
                                               statement, MISSING))
        if context:          # the global level holds far more than this file
            result.findings += [Finding(switch, context, s, EXTRA)
                                for s in sorted(got - want[context])
                                if f"no {s}" not in want[context]]
    result.findings += _global_extras(switch, want.get("", set()),
                                      have.get("", set()), frozenset(ignore_vlans))
    return result


def _global_extras(switch: str, want: set[str], have: set[str],
                   ignore_vlans: frozenset[int]) -> list[Finding]:
    """The watched global statements the switch has and the file did not ask
    for. Computed outside the loop above: a file with no global statement of
    its own still gets this check, and the switch's global level is one set
    however many contexts the file has."""
    return [Finding(switch, GLOBAL, s, EXTRA) for s in sorted(have - want)
            if _watched(s, ignore_vlans) and f"no {s}" not in want]


def load_generated(folder: Path) -> dict[str, str]:
    """{switch: generated config} from a config/new folder (or one .cfg file)."""
    files = [folder] if folder.is_file() else sorted(folder.glob("*.cfg"))
    return {f.stem: f.read_text(encoding="utf-8") for f in files}
