"""What the switch said while the config was being pasted.

`--check-config` asks the switch afterwards what it has, and infers from the
difference what the paste missed. That inference has a floor it cannot get
under: a statement the switch does not print (an admin-down port, auto-sense
off, an MLT's tagging without static members) looks the same whether the line
was rejected or merely not printed, and a line the switch *accepted* and then
overrode looks fine.

The switch already said what it thought of every line, at the moment it was
typed, in its own words::

    5520-24T-FabricEngine:1(config)#mlt 401 member 1/1

    Error: Manual configuration not allowed on Auto-Sense port

That transcript is kept anyway - a paste into a console window scrolls past
once, into a session log forever - and reading it is strictly more precise than
reading the config back. It is also the only way to see a line that never ran
at all: a `(y/n)` question eats the next line of the paste as its answer
(D33/`standard.with_confirmations`), and a line that was eaten configures
nothing while leaving nothing behind to find.

So this reads a session log and answers two questions:

    what did the switch refuse?     every command it answered with an error,
                                    quoted in the switch's own words. Needs the
                                    log and nothing else.
    did every line of the file run? with the generated `.cfg`, each statement
                                    in file order: OK, REJECTED, WARNED, or
                                    NOT PASTED - never echoed at all.

It reads a file. It connects to nothing, needs no credentials, and no inventory
(`cli._OFFLINE_VERBS`).
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from switch_migrator import identifiers, standard

OK = "OK"
REJECTED = "REJECTED"
WARNED = "WARNED"
NOT_PASTED = "NOT PASTED"

# A prompt, the one thing in a transcript that says "what follows, I typed":
# `5520-24T-FabricEngine:1(config)#`, `...(config-mlt)#`, `...(elan:2500695)#`,
# a BOSS `switch-1>`. Spelled out in `identifiers` rather than "anything up to
# a '#'" because a paste log is pasted *into* something - a markdown fence, a
# change record, a mail - and output lines carry '#' and '>' too. It lives
# there, with the rest of what looks like an identity, because the anonymiser
# learns the switch's name from the same shape: in a session log the prompt is
# the only place that name appears, so the two must never drift apart.
_PROMPT = identifiers.PROMPT
# The console's own log, which arrives whenever the switch feels like it - in
# the lab it landed between a comment and the `i-sid` line that followed it.
# It is not an answer to anything, and reading it as one would hang a WARNED on
# whichever command it happened to interrupt.
_SYSLOG = re.compile(r"^\d+ \d{4}-\d\d-\d\dT")
# the marker under the offending token of a `% Invalid input detected` answer
_CARET = re.compile(r"^\s*\^+\s*$")
# A terminal wraps a long echoed line and marks the continuation with '$'. The
# fragment is the tail of the line above, not a command: `#$on 1/19 (old ers-1
# 1/3): reserved estate-wide` is the second half of one comment.
_WRAPPED = "$"

# What the switch says when it will not do it. Matched on the START of an
# answer line, which is why the wording of the refusal itself is not in here:
# "Manual configuration not allowed on Auto-Sense port" arrives behind
# `Error:`, and a list of phrases to search for anywhere in an answer would
# find them inside the switch's prose as well.
_REFUSALS = ("error", "%", "failure")
_NOTES = ("warning", "info")


@dataclass(frozen=True)
class Echo:
    """One command the log shows typed, and what the switch said back."""

    command: str
    mode: str = ""                       # the brackets of the prompt: 'config-mlt'
    answer: tuple[str, ...] = ()

    @property
    def is_comment(self) -> bool:
        return self.command.startswith("#") or not self.command

    @property
    def status(self) -> str:
        """What the switch made of it, from its own answer."""
        if self._first(_REFUSALS) is not None:
            return REJECTED
        if self._first(_NOTES) is not None:
            return WARNED
        return OK

    def _first(self, prefixes: tuple[str, ...]) -> int | None:
        return next((at for at, line in enumerate(self.answer)
                     if line.lower().startswith(prefixes)), None)

    @property
    def said(self) -> str:
        """The answer on one line, for a report: from the word that classified
        it onwards.

        Not simply every line between two prompts. A terminal pasted a whole
        block at once echoes the buffer under the first prompt and prompts
        nothing else until it has worked through it, so the lines *before* the
        error are the rest of the paste rather than anything the switch said
        (`paste_log_alternative_lacp.txt`). The lines *after* it are the
        switch's own continuation - `INFO : The spanning tree protocol is
        disabled on the MLT port(s)` / `while configured with SMLT!` - and
        belong in the quote.
        """
        at = self._first(_REFUSALS)
        if at is None:
            at = self._first(_NOTES)
        return " ".join(self.answer[at:]) if at is not None else ""

    @property
    def where(self) -> str:
        return f"({self.mode})" if self.mode else ""


def read(text: str) -> list[Echo]:
    """Every command a session log shows typed, in order, with its answer.

    Anything before the first prompt (a fence, a covering sentence, the banner
    of the file being pasted) belongs to no command and is dropped, as is
    anything after the last one.
    """
    echoes: list[Echo] = []
    answer: list[str] = []
    for raw in text.splitlines():
        match = _PROMPT.match(raw)
        if match is None:
            if echoes and _is_answer(raw):
                answer.append(raw.strip())
            continue
        if echoes:
            echoes[-1] = _with_answer(echoes[-1], answer)
        answer = []
        echoes.append(Echo(match.group("rest").strip(), match.group("mode") or ""))
    if echoes:
        echoes[-1] = _with_answer(echoes[-1], answer)
    return echoes


def _is_answer(line: str) -> bool:
    text = line.strip()
    return bool(text) and not _SYSLOG.match(text) and not _CARET.match(text)


def _with_answer(echo: Echo, answer: list[str]) -> Echo:
    return Echo(echo.command, echo.mode, tuple(answer))


def _is_config(echo: Echo) -> bool:
    """A command that configures something, as opposed to a comment, a `show`,
    or the tail of a wrapped echo."""
    return (not echo.is_comment
            and not echo.command.startswith(_WRAPPED)
            and not echo.command.lower().startswith("show "))


def statements(generated: str) -> list[str]:
    """Every line of a generated config that the switch should have echoed.

    Comments are not typed back by the switch and a bare `y` is typed *at* a
    question rather than on a line of its own, so neither can be looked for -
    the same two exclusions `config_check` makes, for the same reason.
    """
    out: list[str] = []
    for raw in generated.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or standard.is_confirmation(line):
            continue
        out.append(line)
    return out


def _key(command: str) -> str:
    return " ".join(command.lower().split())


@dataclass(frozen=True)
class Finding:
    statement: str
    status: str
    said: str = ""
    mode: str = ""


@dataclass
class PasteResult:
    switch: str = ""
    commands: int = 0                     # configuration commands in the log
    refused: list[Echo] = field(default_factory=list)
    noted: list[Echo] = field(default_factory=list)
    checked: bool = False                 # was a generated config given?
    findings: list[Finding] = field(default_factory=list)
    unasked: list[Echo] = field(default_factory=list)

    def of(self, status: str) -> list[Finding]:
        return [f for f in self.findings if f.status == status]

    @property
    def clean(self) -> bool:
        return not self.refused and not self.of(NOT_PASTED)


def check(log: str, generated: str = "") -> PasteResult:
    """A session log, and optionally the file that was pasted into it."""
    echoes = read(log)
    config = [e for e in echoes if _is_config(e)]
    result = PasteResult(switch=_switch(log), commands=len(config),
                         refused=[e for e in config if e.status == REJECTED],
                         noted=[e for e in config if e.status == WARNED])
    if not generated.strip():
        return result
    result.checked = True
    at = 0
    for statement in statements(generated):
        key = _key(statement)
        found = next((i for i in range(at, len(config))
                      if _key(config[i].command) == key), None)
        if found is None:
            # Not echoed anywhere after the line before it: eaten by a (y/n)
            # question, or the paste stopped here. Nothing is consumed, so a
            # file the switch took in a different order still lines up.
            result.findings.append(Finding(statement, NOT_PASTED))
            continue
        result.unasked += config[at:found]
        echo = config[found]
        at = found + 1
        result.findings.append(Finding(statement, echo.status, echo.said, echo.mode))
    result.unasked += config[at:]
    return result


def _switch(log: str) -> str:
    """The host the prompts name, '' if the log has no prompt at all."""
    for raw in log.splitlines():
        match = _PROMPT.match(raw)
        if match is not None:
            return match.group("host")
    return ""


# --------------------------------------------------------------------------
# the verb
# --------------------------------------------------------------------------
SHOWN = 10          # how many of a long list are quoted before "and N more"


def _report(result: PasteResult, log: Path) -> None:
    who = f" on {result.switch}" if result.switch else ""
    print(f"{log}: {result.commands} configuration command(s){who}")
    if not result.commands:
        print("  no prompt line in this file - is it a session log?")
        return
    _print_group("REFUSED by the switch", result.refused)
    _print_group("answered with a warning or a note", result.noted)
    if not result.checked:
        print("\nName the generated .cfg as well to see whether every line of it "
              "ran at all.")
        return
    missed = result.of(NOT_PASTED)
    print(f"\nagainst the file: {len(result.of(OK))} ran clean, "
          f"{len(result.of(REJECTED))} refused, {len(result.of(WARNED))} with a "
          f"note, {len(missed)} never echoed")
    if missed:
        print("  NEVER ECHOED - the line did not run. A (y/n) question eats the "
              "line after it, so look at the statement above each of these:")
        for finding in missed[:SHOWN]:
            print(f"    {finding.statement}")
        _print_more(missed, SHOWN)
    if result.unasked:
        print(f"  {len(result.unasked)} command(s) in the log the file did not "
              f"ask for (typed by hand, or from another file):")
        for echo in result.unasked[:SHOWN]:
            print(f"    {echo.command}")
        _print_more(result.unasked, SHOWN)


def _print_group(title: str, echoes: list[Echo]) -> None:
    if not echoes:
        return
    print(f"\n  {len(echoes)} {title}:")
    for echo in echoes[:SHOWN]:
        print(f"    {echo.command} {echo.where}".rstrip())
        print(f"      {echo.said}")
    _print_more(echoes, SHOWN)


def _print_more(items: Sequence[object], shown: int) -> None:
    if len(items) > shown:
        print(f"    ... and {len(items) - shown} more")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="switch-migrator check-paste",
        description="Read a session log of a config being pasted and report what "
                    "the switch said: every command it refused, in its own words, "
                    "and - when the generated .cfg is named too - every line of "
                    "the file that never ran. Reads files; connects to nothing.")
    parser.add_argument("log", type=Path,
                        help="the session log (the terminal transcript of the paste)")
    parser.add_argument("config", type=Path, nargs="?",
                        help="the generated config that was pasted, e.g. "
                             "output/config/new/leaf-1a.cfg. Optional: without it "
                             "the refusals are still reported.")
    args = parser.parse_args(argv)
    try:
        log = args.log.read_text(encoding="utf-8", errors="replace")
        generated = (args.config.read_text(encoding="utf-8", errors="replace")
                     if args.config else "")
    except OSError as exc:
        print(f"error: {exc}")
        return 2
    result = check(log, generated)
    _report(result, args.log)
    return 0 if result.clean else 1
