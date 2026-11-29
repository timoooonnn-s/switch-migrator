"""--verify-watch: verify again until there is nothing left to wait for.

A host that has not sent a frame since the cutover has no MAC on its new port,
and LLDP needs a cycle, so the first verification over-reports warns that turn
into passes by themselves (verify.py). These tests drive the loop with no sleep
and no switch.
"""

import argparse
import csv
import shutil
from pathlib import Path

import pytest

from switch_migrator import cabling_sheet as CS
from switch_migrator import cli, verify
from switch_migrator.config import ConfigError, VerifyWatchSettings, load_config
from switch_migrator.models import Platform, PortState, SwitchAudit
from switch_migrator.workflow import recheck

HEADERS = ["Port ID", "Old switch", "Old port", "NEW switch", "NEW port",
           "MAC addresses"]
MAC = "00:11:22:33:44:55"
NO_WAIT = VerifyWatchSettings(interval_seconds=0, max_rounds=5, stable_rounds=2)


def _sheet(tmp_path: Path, rows: list[dict]) -> CS.Sheet:
    path = tmp_path / "cabling.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        for r in rows:
            w.writerow([r.get(h, "") for h in HEADERS])
    return CS.load(path)


def _two_links(tmp_path: Path) -> CS.Sheet:
    return _sheet(tmp_path, [
        {"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/1",
         "NEW switch": "leaf-01", "NEW port": "1/1", "MAC addresses": MAC},
        {"Port ID": "P0002", "Old switch": "gx-01", "Old port": "1/2",
         "NEW switch": "leaf-01", "NEW port": "1/2", "MAC addresses": MAC},
    ])


def _leaf(*ports: PortState) -> list[SwitchAudit]:
    return [SwitchAudit("leaf-01", "leaf-01", Platform.VOSS, reachable=True,
                        ports=list(ports))]


def _quiet(port: str) -> PortState:
    """Up, but its host has not spoken yet: a warn that may still become a pass."""
    return PortState(port=port, oper_up=True)


def _talking(port: str) -> PortState:
    return PortState(port=port, oper_up=True, macs=[MAC])


def _round_one(sheet: CS.Sheet, audits: list[SwitchAudit]) -> recheck.Round:
    return recheck.Round(1, verify.verify(sheet, audits), audits)


def _watch(sheet, first, reads, settings=NO_WAIT):
    """Run the loop over a list of states, one per round after the first."""
    taken = iter(reads)
    slept: list[float] = []
    result = recheck.watch(
        first, recheck.Watching(settings, lambda: next(taken), sheet),
        sleep=slept.append)
    return result, slept


def test_a_verification_that_already_passes_reads_nothing_again(tmp_path):
    """The run has already verified once. Everything passed, so a watch is over
    before it waits - it must not cost a session, let alone an interval."""
    sheet = _two_links(tmp_path)
    audits = _leaf(_talking("1/1"), _talking("1/2"))
    result, slept = _watch(sheet, _round_one(sheet, audits), reads=[])
    assert result.reason is recheck.StopReason.ALL_PASS
    assert len(result.rounds) == 1
    assert slept == []


def test_a_quiet_host_that_starts_talking_settles_the_watch(tmp_path):
    sheet = _two_links(tmp_path)
    first = _round_one(sheet, _leaf(_quiet("1/1"), _quiet("1/2")))
    assert first.not_passing == 2
    result, slept = _watch(sheet, first, reads=[
        _leaf(_talking("1/1"), _quiet("1/2")),      # one host woke up
        _leaf(_talking("1/1"), _talking("1/2")),    # the other followed
    ])
    assert result.reason is recheck.StopReason.ALL_PASS
    assert [r.not_passing for r in result.rounds] == [2, 1, 0]
    assert slept == [0, 0]
    assert result.settled


def test_nothing_changing_stops_the_watch_instead_of_running_the_limit(tmp_path):
    """Waiting is only worth it while the number is falling. Two rounds without
    progress and the answer is the list, not another interval."""
    sheet = _two_links(tmp_path)
    same = _leaf(_quiet("1/1"), _quiet("1/2"))
    result, _ = _watch(sheet, _round_one(sheet, same), reads=[same] * 4)
    assert result.reason is recheck.StopReason.STABLE
    assert len(result.rounds) == 3            # round 1 + two without progress


def test_a_link_that_is_down_counts_and_does_not_heal_itself(tmp_path):
    """A FAIL stays a FAIL until somebody walks to the rack, so it counts
    towards 'not passing' and the watch settles rather than waiting on it."""
    sheet = _two_links(tmp_path)
    dead = _leaf(PortState(port="1/1", oper_up=False), _talking("1/2"))
    result, _ = _watch(sheet, _round_one(sheet, dead), reads=[dead] * 4)
    assert result.reason is recheck.StopReason.STABLE
    assert result.last.report.counts()[verify.FAIL] == 1
    assert not result.settled


def test_the_round_limit_is_the_last_word(tmp_path):
    sheet = _two_links(tmp_path)
    settings = VerifyWatchSettings(interval_seconds=0, max_rounds=3, stable_rounds=9)
    falling = [_leaf(_quiet("1/1"), _quiet("1/2")),
               _leaf(_talking("1/1"), _quiet("1/2"))]
    result, _ = _watch(sheet, _round_one(sheet, falling[0]), reads=falling,
                       settings=settings)
    assert result.reason is recheck.StopReason.ROUND_LIMIT
    assert len(result.rounds) == 3


def test_ctrl_c_ends_the_watch_not_the_run(tmp_path):
    """The last finished round is the result, and the verification's other
    reports are still written - as --mac-watch does."""
    sheet = _two_links(tmp_path)
    quiet = _leaf(_quiet("1/1"), _quiet("1/2"))

    def read() -> list[SwitchAudit]:
        raise KeyboardInterrupt

    result = recheck.watch(_round_one(sheet, quiet),
                           recheck.Watching(NO_WAIT, read, sheet),
                           sleep=lambda _s: None)
    assert result.reason is recheck.StopReason.INTERRUPTED
    assert len(result.rounds) == 1
    assert result.last.audits is quiet


def test_the_trend_is_one_line_per_round(tmp_path):
    sheet = _two_links(tmp_path)
    result, _ = _watch(sheet, _round_one(sheet, _leaf(_quiet("1/1"), _quiet("1/2"))),
                       reads=[_leaf(_talking("1/1"), _talking("1/2"))])
    assert result.trend == ["round 1: 0 pass, 2 warn, 0 fail",
                            "round 2: 2 pass, 0 warn, 0 fail"]


# --------------------------- the flag ---------------------------------------

def test_the_flag_needs_a_sheet_and_a_switch_to_read(tmp_path):
    """Both wrong before any switch is touched, so a refusal costs no session."""
    check = cli._check_verify_args

    def args(**over):
        values = {"verify_watch": True, "verify_migration": Path("sheet.csv"),
                  "from_snapshot": None}
        values.update(over)
        return argparse.Namespace(**values)

    with pytest.raises(ConfigError, match="goes with --verify-migration"):
        check(args(verify_migration=None))
    with pytest.raises(ConfigError, match="cannot run from a saved snapshot"):
        check(args(from_snapshot=tmp_path / "s.json"))
    check(args())                              # both given: nothing to say
    check(args(verify_watch=False, verify_migration=None))


def test_bad_pacing_in_the_config_is_refused(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['core-*']\n"
                      "verify_watch: {interval: 0, rounds: 0}\n")
    with pytest.raises(ConfigError, match="verify_watch needs interval >= 0"):
        load_config(config, require_fabric=False)
    config.write_text("core_switch_patterns: ['core-*']\n"
                      "verify_watch: {interval: soon}\n")
    with pytest.raises(ConfigError, match="verify_watch interval/rounds/stable"):
        load_config(config, require_fabric=False)


def test_the_watch_runs_through_the_real_cli(tmp_path):
    """The whole wiring on a replayed switch: the state never changes, so the
    watch stops on STABLE and the reports come from the last round."""
    raw = tmp_path / "raw"
    shutil.copytree(Path(__file__).parent / "fixtures" / "voss", raw / "gx-01")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['core-*', 'dvr-*']\n"
                      "verify_watch: {interval: 0, rounds: 4, stable: 1}\n")
    sheet = tmp_path / "cabling.csv"
    with sheet.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADERS)
        w.writerow(["P0001", "old-01", "1/1", "gx-01", "1/1", MAC])
        w.writerow(["P0002", "old-01", "1/2", "gx-01", "1/2", MAC])
    out = tmp_path / "out"
    code = cli.main(["-c", str(config), "--offline", str(raw), "--no-fabric",
                     "--no-excel", "--csv", "-o", str(out),
                     "--verify-migration", str(sheet), "--verify-watch"])
    assert code == 1                       # 1/2 is down in the capture: a fail
    rows = {r["Port ID"]: r for r in csv.DictReader(
        next(out.glob("csv-*/verification.csv")).open())}
    assert rows["P0001"]["Result"] == verify.WARN
    assert rows["P0002"]["Result"] == verify.FAIL
