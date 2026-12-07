"""Snapshot persistence: collect once, report as often as you like."""

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from switch_migrator import snapshot
from switch_migrator.cli import main
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import FabricState, Platform, SwitchAudit

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def cfg() -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=["dvr-*"],
                  isid_offsets=[10000], isid_explicit={}, excluded_vlans={1},
                  ssh=SshSettings())


@pytest.fixture
def collected(tmp_path, cfg):
    shutil.copytree(FIXTURES / "voss", tmp_path / "sw1")
    shutil.copytree(FIXTURES / "ers", tmp_path / "sw2")
    audits = [
        collect_switch(SwitchTarget("sw1", "sw1", Platform.VOSS),
                       OfflineRunner("sw1", tmp_path), cfg, Reads(macs=True)),
        collect_switch(SwitchTarget("sw2", "sw2", Platform.ERS),
                       OfflineRunner("sw2", tmp_path), cfg, Reads(macs=True)),
    ]
    fabric = FabricState()
    rec = fabric.get_or_create(10100)
    rec.cvids, rec.names, rec.seen_on = {100}, {"users"}, {"dvr-01"}
    fabric.dvrs_ok = ["dvr-01"]
    fabric.dvr_errors = ["dvr-02: unreachable"]
    return audits, fabric


def test_round_trip_is_lossless(tmp_path, collected):
    """The whole point: what comes back must be what went in, or a report built
    from a snapshot would quietly differ from the one built live."""
    audits, fabric = collected
    path = snapshot.save(tmp_path / "s.json", audits, fabric)
    back, back_fabric, meta = snapshot.load(path)

    assert snapshot._plain(back) == snapshot._plain(audits)
    assert snapshot._plain(back_fabric) == snapshot._plain(fabric)
    assert meta["tool_version"]


def test_types_survive_json(tmp_path, collected):
    # JSON has no enums, sets or tuples - every one of them must come back as
    # the type the rest of the code expects to work with
    audits, fabric = collected
    back, back_fabric, _ = snapshot.load(
        snapshot.save(tmp_path / "s.json", audits, fabric))
    voss = next(a for a in back if a.name == "sw1")
    assert isinstance(voss, SwitchAudit)
    assert voss.platform is Platform.VOSS
    assert voss.ports
    assert isinstance(voss.ports[0].vlans, list)
    assert voss.mlts
    assert isinstance(voss.mlts[0].members, list)
    assert voss.ist is not None
    assert voss.ist.enabled is True
    assert voss.vlans
    assert voss.vlans[0].vlan_id == 1
    isid = back_fabric.isids[10100]
    assert isid.cvids == {100}
    assert isid.seen_on == {"dvr-01"}
    assert back_fabric.dvrs_ok == ["dvr-01"]
    # derived properties still work on the rebuilt objects
    assert voss.ports_up == sum(1 for p in voss.ports if p.oper_up)


def test_usage_classification_survives(tmp_path, collected):
    audits, fabric = collected
    back, _, _ = snapshot.load(snapshot.save(tmp_path / "s.json", audits, fabric))
    before = {(a.name, p.port): (p.usage, p.usage_evidence, p.last_change_days)
              for a in audits for p in a.ports}
    after = {(a.name, p.port): (p.usage, p.usage_evidence, p.last_change_days)
             for a in back for p in a.ports}
    assert before == after
    assert before


def test_missing_fields_fall_back_to_defaults(tmp_path):
    """A snapshot written by an older build still opens."""
    thin = {
        "format": snapshot.SNAPSHOT_FORMAT,
        "tool_version": "0.9.0",
        "created": "2026-01-01T00:00:00",
        "fabric": {},
        "switches": [{"name": "old", "host": "old", "platform": "ers"}],
    }
    path = tmp_path / "thin.json"
    path.write_text(json.dumps(thin))
    audits, fabric, meta = snapshot.load(path)
    assert audits[0].name == "old"
    assert audits[0].platform is Platform.ERS
    assert audits[0].ports == []
    assert audits[0].reachable is False
    assert fabric.isids == {}
    assert meta["tool_version"] == "0.9.0"


def test_unknown_fields_are_ignored(tmp_path, collected):
    """...and one written by a NEWER build does not crash this one."""
    audits, fabric = collected
    path = snapshot.save(tmp_path / "s.json", audits, fabric)
    data = json.loads(path.read_text())
    data["switches"][0]["a_field_from_the_future"] = {"x": 1}
    path.write_text(json.dumps(data))
    back, _, _ = snapshot.load(path)
    assert back[0].name == audits[0].name


def test_a_different_format_version_is_refused(tmp_path, collected):
    audits, fabric = collected
    path = snapshot.save(tmp_path / "s.json", audits, fabric)
    data = json.loads(path.read_text())
    data["format"] = snapshot.SNAPSHOT_FORMAT + 1
    path.write_text(json.dumps(data))
    with pytest.raises(snapshot.SnapshotError, match="format"):
        snapshot.load(path)


def test_clear_errors_for_junk_input(tmp_path):
    with pytest.raises(snapshot.SnapshotError, match="not found"):
        snapshot.load(tmp_path / "nope.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(snapshot.SnapshotError, match="valid JSON"):
        snapshot.load(bad)
    other = tmp_path / "other.json"
    other.write_text('{"something": "else"}')
    with pytest.raises(snapshot.SnapshotError, match="not a switch-migrator"):
        snapshot.load(other)


def test_a_port_saved_with_description_comes_back_as_media(tmp_path):
    """PortState.description held the media type and was renamed to media."""
    old = {
        "format": snapshot.SNAPSHOT_FORMAT, "tool_version": "1.0.0",
        "created": "2026-08-01T00:00:00", "fabric": {},
        "switches": [{"name": "sw", "host": "sw", "platform": "voss", "reachable": True,
                      "ports": [{"port": "1/1", "description": "10GbSR"}]}],
    }
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old))
    audits, _, _ = snapshot.load(path)
    assert audits[0].ports[0].media == "10GbSR"
    assert audits[0].ports[0].name == ""


# --- how old is it? (C4.5, answered 2026-12-05) --------------------------------
#
# A snapshot is a photograph, and nothing in it looks older than it is: every
# report, sheet and generated config is made out of one, and a port that moved
# last week still reads as it did. So loading one says how old it is, and says
# more than that once it is old enough to have stopped being true.

def _meta(created: str) -> dict[str, str]:
    return {"created": created, "tool_version": "1.0.0"}


def _days_ago(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")


def test_loading_a_snapshot_says_how_long_ago_it_was_taken():
    """The stamp alone is a date an engineer has to subtract in their head."""
    line = snapshot.describe(_meta(_days_ago(12)), [])

    assert "12 day(s) ago" in line


def test_a_snapshot_older_than_the_threshold_warns_and_names_the_way_out():
    text = snapshot.staleness(_meta(_days_ago(30)))

    assert "30 days old" in text
    assert "--changes-since" in text          # the question it raises has an answer


def test_a_fresh_snapshot_says_nothing():
    """Prep starts weeks before a window, so a snapshot a day or two old is the
    normal case - a warning on it would be noise, and noise gets ignored."""
    assert snapshot.staleness(_meta(_days_ago(1))) == ""
    assert snapshot.staleness(_meta(_days_ago(snapshot.STALE_AFTER_DAYS - 1))) == ""


def test_the_threshold_is_configurable_and_zero_turns_it_off():
    old = _meta(_days_ago(10))

    assert snapshot.staleness(old, after_days=14) == ""
    assert snapshot.staleness(old, after_days=3) != ""
    assert snapshot.staleness(old, after_days=0) == ""


def test_an_unreadable_stamp_costs_the_age_and_not_the_run():
    """A snapshot is a text file somebody may have edited. The age is a
    courtesy; the report that was asked for is the job."""
    assert snapshot.staleness({"created": "last Tuesday"}) == ""
    assert snapshot.staleness({}) == ""
    assert snapshot.age({"created": ""}) is None
    assert "ago" not in snapshot.describe({"created": "last Tuesday"}, [])


def test_a_run_from_an_old_snapshot_says_so_on_the_console(tmp_path, capsys):
    """The unit tests above prove the sentence; this one proves a real
    --from-snapshot run prints it, which is the only place it does any good."""
    old = {
        "format": snapshot.SNAPSHOT_FORMAT, "tool_version": "1.0.0",
        "created": _days_ago(21), "fabric": {},
        "switches": [{"name": "sw", "host": "sw", "platform": "voss",
                      "reachable": True, "ports": [{"port": "1/1"}]}],
    }
    snap = tmp_path / "old.json"
    snap.write_text(json.dumps(old))
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: []\n")

    # the exit code is the report's verdict on the switch, not this test's
    main(["-c", str(config), "--from-snapshot", str(snap),
          "-o", str(tmp_path / "out"), "--no-fabric", "--no-excel"])

    assert "21 days old" in capsys.readouterr().err


def test_the_same_run_from_a_fresh_snapshot_is_quiet(tmp_path, capsys):
    fresh = {
        "format": snapshot.SNAPSHOT_FORMAT, "tool_version": "1.0.0",
        "created": _days_ago(1), "fabric": {},
        "switches": [{"name": "sw", "host": "sw", "platform": "voss",
                      "reachable": True, "ports": [{"port": "1/1"}]}],
    }
    snap = tmp_path / "fresh.json"
    snap.write_text(json.dumps(fresh))
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: []\n")

    main(["-c", str(config), "--from-snapshot", str(snap),
          "-o", str(tmp_path / "out"), "--no-fabric", "--no-excel"])

    assert "days old" not in capsys.readouterr().err
