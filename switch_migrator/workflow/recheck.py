"""Re-verify the moved links until there is nothing left to wait for.

A link that came back carries no MAC until its host sends a frame, and LLDP
needs a cycle to run: the first `--verify-migration` after a cutover reports
warns that turn into passes on their own, which is why `verify.py` says to run
it again in a few minutes. `--verify-watch` does the running: it re-reads the
new switches on a fresh session every interval and verifies the same sheet
again, and stops when waiting longer is not the answer.

Stop reasons, checked in this order after every round:

    ALL_PASS     every moved link passed - the window is done
    STABLE       the number not passing has not fallen for `stable_rounds`
    ROUND_LIMIT  `max_rounds` rounds taken

A FAIL does not heal by itself - a link that is down stays down until somebody
walks to the rack - so it counts towards 'not passing' like a warn does, and a
round of nothing but FAILs settles on STABLE. That is the point: the tool stops
telling you to wait and leaves you with the list to act on.

Ctrl-C ends the watch, not the run: the last finished round is the result, and
every other report of the verification is still written.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum

from rich.console import Console

from switch_migrator import verify
from switch_migrator.cabling_sheet import Sheet
from switch_migrator.config import VerifyWatchSettings
from switch_migrator.models import SwitchAudit


class StopReason(StrEnum):
    ALL_PASS = "every moved link passed"
    STABLE = "the number not passing stopped falling"
    ROUND_LIMIT = "round limit reached"
    INTERRUPTED = "stopped by Ctrl-C"


@dataclass(frozen=True)
class Round:
    number: int
    report: verify.VerifyReport
    # the state this round read; round 1's is the collection the run already did
    audits: list[SwitchAudit]

    @property
    def not_passing(self) -> int:
        counts = self.report.counts()
        return counts[verify.FAIL] + counts[verify.WARN]

    @property
    def line(self) -> str:
        counts = self.report.counts()
        return (f"round {self.number}: {counts[verify.PASS]} pass, "
                f"{counts[verify.WARN]} warn, {counts[verify.FAIL]} fail")


@dataclass(frozen=True)
class Result:
    rounds: tuple[Round, ...]
    reason: StopReason

    @property
    def last(self) -> Round:
        return self.rounds[-1]

    @property
    def settled(self) -> bool:
        return self.reason is StopReason.ALL_PASS

    @property
    def trend(self) -> list[str]:
        return [r.line for r in self.rounds]


def _ignore(_round: Round) -> None:
    return None


@dataclass(frozen=True)
class Watching:
    """How --verify-watch re-reads the new switches between rounds."""
    settings: VerifyWatchSettings
    # collect the new switches again, on a fresh session
    read: Callable[[], list[SwitchAudit]]
    sheet: Sheet
    on_round: Callable[[Round], None] = _ignore


def watch(first: Round, watching: Watching,
          sleep: Callable[[float], None] = time.sleep) -> Result:
    """Rounds 2..`max_rounds`. `first` is the verification the run has already
    done, so a watch costs no extra read before it has waited once. `on_round`
    is called for each new round only - the caller has already reported the
    first."""
    settings = watching.settings
    rounds = [first]
    fewest = first.not_passing
    if fewest == 0:
        return Result(tuple(rounds), StopReason.ALL_PASS)
    without_progress = 0
    try:
        for number in range(2, settings.max_rounds + 1):
            sleep(settings.interval_seconds)
            audits = watching.read()
            this = Round(number, verify.verify(watching.sheet, audits), audits)
            rounds.append(this)
            watching.on_round(this)
            if this.not_passing == 0:
                return Result(tuple(rounds), StopReason.ALL_PASS)
            if this.not_passing < fewest:
                fewest, without_progress = this.not_passing, 0
            else:
                without_progress += 1
            if without_progress >= settings.stable_rounds:
                return Result(tuple(rounds), StopReason.STABLE)
    except KeyboardInterrupt:
        return Result(tuple(rounds), StopReason.INTERRUPTED)
    return Result(tuple(rounds), StopReason.ROUND_LIMIT)


def run(first: Round, watching: Watching, console: Console) -> Result:
    """`watch`, with the console output a human watching it needs: what it is
    about to do, one line per round, and why it stopped."""
    settings = watching.settings
    console.print(f"Verification watch: re-reading the new switch(es) every "
                  f"{settings.interval_seconds:g} s, at most {settings.max_rounds} "
                  f"round(s) [dim](Ctrl-C stops)[/dim]")
    result = watch(first, replace(watching,
                                  on_round=lambda r: console.print(f"  {r.line}")),
                   )
    color = "bold green" if result.settled else "bold yellow"
    console.print(f"[{color}]Verification watch:[/{color}] stopped after "
                  f"{len(result.rounds)} round(s) - {result.reason.value}")
    return result
