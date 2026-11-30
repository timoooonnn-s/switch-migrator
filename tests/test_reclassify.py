"""The policy on top of a snapshot is this run's policy, not the collection's.

`snapshot.py` promises you can "re-run any report, try a different I-SID
convention ... without touching a single switch again". That was true for
I-SIDs and false for the two settings people get wrong on a first run against
an unfamiliar stack: `core_switch_patterns`, which is what separates an uplink
to the core from an access port the planner may move a server onto, and
`unused_after_days`. Both were computed once in the collector and baked into
the snapshot, so fixing a wrong pattern meant SSHing every old switch again -
inside the window, after the collection was the expensive part.

`usage.reclassify` holds those loops now and runs on both paths: from the
collector, and again after `snapshot.load`.
"""

import shutil
from pathlib import Path

from switch_migrator import plan as plan_mod
from switch_migrator import snapshot, usage
from switch_migrator.cli import main
from switch_migrator.config import Config, SshSettings
from switch_migrator.models import (
    FabricState,
    IstState,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanInfo,
)
from switch_migrator.plan import Layout, make_plan
from switch_migrator.report import migration as migration_mod

FIXTURES = Path(__file__).parent / "fixtures"

AGG = "old-agg-02"          # the LLDP neighbour on 1/47 of the voss fixture
IST_VLAN = 31
BVLAN = 4051


def _cfg(patterns: list[str], excluded: set[int] | None = None,
         unused_after_days: int = 30) -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=patterns,
                  isid_offsets=[2500000], isid_explicit={},
                  excluded_vlans={1} if excluded is None else excluded,
                  unused_after_days=unused_after_days, ssh=SshSettings())


def _audit() -> SwitchAudit:
    """One old switch: a server on 1/1, a two-member LAG to `old-agg-02`."""
    ports = [
        PortState(port="1/1", oper_up=True, usage="IN USE",
                  lldp_neighbor="srv-01"),
        PortState(port="1/2", oper_up=True, usage="IN USE",
                  lldp_neighbor=AGG, mlt_id=7),
        PortState(port="1/3", oper_up=True, usage="IN USE",
                  lldp_neighbor=AGG, mlt_id=7),
    ]
    mlts = [MltState(7, "to-agg", members=["1/2", "1/3"], vlans=[100])]
    return SwitchAudit("old-01", "10.0.0.1", Platform.VOSS, reachable=True,
                       ports=ports, mlts=mlts,
                       vlans=[VlanInfo(100, "users", vlan_type="byPort")])


def _round_trip(tmp_path, audits: list[SwitchAudit]) -> list[SwitchAudit]:
    path = snapshot.save(tmp_path / "s.json", audits, FabricState())
    back, _, _ = snapshot.load(path)
    return back


# --- core_switch_patterns -----------------------------------------------------

def test_a_core_pattern_added_after_the_collection_marks_the_uplink(tmp_path):
    collected = _audit()               # collected with no patterns at all
    usage.reclassify([collected], _cfg([]))
    assert not any(p.is_uplink for p in collected.ports)

    back = _round_trip(tmp_path, [collected])[0]
    usage.reclassify([back], _cfg(["old-agg-*"]))
    assert [p.port for p in back.ports if p.is_uplink] == ["1/2", "1/3"]
    assert back.mlts[0].is_uplink, "an MLT is an uplink when any member is"


def test_a_core_pattern_removed_after_the_collection_unmarks_the_uplink(tmp_path):
    """Both directions, or editing the config could only ever ADD uplinks -
    and the first fix anyone tries for a mis-detected uplink is to delete the
    pattern that caught it."""
    collected = _audit()
    usage.reclassify([collected], _cfg(["old-agg-*"]))
    assert collected.mlts[0].is_uplink

    back = _round_trip(tmp_path, [collected])[0]
    assert back.mlts[0].is_uplink, "the snapshot carries what was derived"
    usage.reclassify([back], _cfg([]))
    assert not any(p.is_uplink for p in back.ports)
    assert not back.mlts[0].is_uplink


def test_the_uplink_drops_out_of_the_plan_once_the_pattern_matches(tmp_path):
    """The consequence that matters on the night: with the pattern missing the
    planner moves the uplink LAG onto a new leaf and the cabling sheet tells
    the installer to unplug it."""
    back = _round_trip(tmp_path, [_audit()])[0]

    usage.reclassify([back], _cfg([]))
    wrong = make_plan([back], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    assert wrong.move_for("old-01", "1/2") is not None, (
        "without the pattern the agg LAG is planned as a server LAG")

    usage.reclassify([back], _cfg(["old-agg-*"]))
    fixed = make_plan([back], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    assert fixed.move_for("old-01", "1/2") is None
    assert fixed.move_for("old-01", "1/3") is None
    assert fixed.move_for("old-01", "1/1") is not None, "the server still moves"
    reasons = [n.reason for n in fixed.not_moved if n.link.old_port == "1/2"]
    assert any("uplink to the core" in r for r in reasons), reasons


# --- excluded_vlans, via the infrastructure signals ---------------------------

def _vist_audit() -> SwitchAudit:
    """A vIST named like the real production one: nothing says 'ist'."""
    return SwitchAudit(
        "old-01", "10.0.0.1", Platform.VOSS, reachable=True,
        ports=[PortState(port="1/8", oper_up=True, usage="IN USE", mlt_id=1)],
        mlts=[MltState(1, "MLT001.svi.108.116", members=["1/8"],
                       admin="norm", current="norm", vlans=[IST_VLAN])],
        vlans=[VlanInfo(IST_VLAN, "ist", vlan_type="byPort")],
        ist=IstState(enabled=True, peer_ip="10.0.0.2", vlan=IST_VLAN,
                     session_up=True))


def test_an_infra_reason_that_rests_on_excluded_vlans_goes_when_they_do(tmp_path):
    audit = _vist_audit()
    usage.reclassify([audit], _cfg([], excluded={1, IST_VLAN}))
    assert audit.mlts[0].is_infrastructure
    assert "IST VLAN" in audit.mlts[0].infra_reason

    back = _round_trip(tmp_path, [audit])[0]
    usage.reclassify([back], _cfg([], excluded={1}))
    assert back.mlts[0].infra_reason == "", (
        "the reason cited config.yaml - taking the VLAN out of excluded_vlans "
        "must take the reason with it, not leave a stale one in the snapshot")
    assert not back.mlts[0].is_infrastructure


def test_the_bvlan_signal_does_not_depend_on_the_config_at_all(tmp_path):
    """`show vlan basic` TYPE spbm-bvlan is the switch's own word: it must
    survive any config, including an empty one."""
    audit = _vist_audit()
    audit.mlts[0].vlans = [BVLAN]
    audit.vlans = [VlanInfo(BVLAN, "BVLAN-1", vlan_type="spbm-bvlan")]
    back = _round_trip(tmp_path, [audit])[0]
    usage.reclassify([back], _cfg([], excluded=set()))
    assert "spbm-bvlan" in back.mlts[0].infra_reason


# --- unused_after_days --------------------------------------------------------

def _dead_port_audit() -> SwitchAudit:
    port = PortState(port="1/9", admin_up=True, oper_up=False,
                     last_change_days=45, has_traffic=False)
    audit = SwitchAudit("old-01", "10.0.0.1", Platform.VOSS, reachable=True,
                        ports=[port])
    audit.uptime_days = 200
    usage.classify_audit(audit, unused_after_days=30, uptime_days=200)
    return audit


def test_a_longer_unused_after_days_reopens_the_question_on_a_loaded_snapshot(tmp_path):
    audit = _dead_port_audit()
    assert audit.ports[0].usage == usage.UNUSED

    back = _round_trip(tmp_path, [audit])[0]
    usage.reclassify([back], _cfg([], unused_after_days=60))
    assert back.ports[0].usage == usage.UNCERTAIN
    assert "60d" in back.ports[0].usage_evidence


def test_a_switch_collected_without_the_usage_reads_never_gains_a_class(tmp_path):
    """`UNUSED` is what makes the planner leave a cable unpatched. It is the
    counters, the MAC tables and the box's uptime that earn it, and a run
    without `--migration-sheets`/`--verify` read none of them: classifying
    that switch anyway would invent the class from an empty port table."""
    audit = _audit()
    for port in audit.ports:
        port.usage, port.usage_evidence, port.oper_up = "", "", None
    back = _round_trip(tmp_path, [audit])[0]
    usage.reclassify([back], _cfg([]))
    assert [p.usage for p in back.ports] == ["", "", ""]
    assert [p.usage_evidence for p in back.ports] == ["", "", ""]


def test_reclassify_is_idempotent(tmp_path):
    audit = _dead_port_audit()
    cfg = _cfg(["old-agg-*"])
    usage.reclassify([audit], cfg)
    once = snapshot._plain(audit)
    usage.reclassify([audit], cfg)
    assert snapshot._plain(audit) == once


# --- one is_connected, not two ------------------------------------------------

def test_the_planner_and_the_cabling_sheet_share_one_is_connected():
    """They each carried a private copy, so the plan and the paper the
    installer holds could in principle disagree about which ports are links.
    `usage.is_connected` is the only copy now."""
    assert not hasattr(plan_mod, "_connected")
    assert not hasattr(migration_mod, "_connected")
    degraded = PortState(port="1/1", oper_up=False, usage=usage.DEGRADED)
    assert usage.is_connected(degraded), (
        "a down member of a still-forwarding MLT is a fault, and its cable is "
        "very much still plugged in")


# --- the wiring, end to end ---------------------------------------------------

def _replay(tmp_path, snap: Path, name: str, patterns: str) -> str:
    """One --from-snapshot run under `patterns`; returns its engineering.csv."""
    config = tmp_path / f"{name}.yaml"
    config.write_text(f"core_switch_patterns: [{patterns}]\n")
    out = tmp_path / name
    assert main(["-c", str(config), "--from-snapshot", str(snap), "-o", str(out),
                 "--no-fabric", "--migration-sheets", "--csv",
                 "--no-excel"]) == 0
    return (next(out.glob("csv-*")) / "engineering.csv").read_text()


def _row(engineering: str, neighbour: str) -> str:
    rows = [line for line in engineering.splitlines() if neighbour in line]
    assert len(rows) == 1, f"expected one row for {neighbour}, got {rows}"
    return rows[0]


def test_the_cli_applies_todays_core_patterns_to_a_loaded_snapshot(tmp_path):
    """The unit tests above prove `reclassify` works; this one proves a
    --from-snapshot run actually calls it - and that the SAME snapshot gives
    two different answers under two configs, which is the whole promise."""
    raw = tmp_path / "raw"
    raw.mkdir()
    shutil.copytree(FIXTURES / "voss", raw / "sw-voss")

    blind = tmp_path / "collect.yaml"
    blind.write_text("core_switch_patterns: []\n")
    snap = tmp_path / "snap.json"
    assert main(["-c", str(blind), "--offline", str(raw), "-s", "sw-voss:voss",
                 "--no-fabric", "--migration-sheets", "--csv", "--no-excel",
                 "-o", str(tmp_path / "live"),
                 "--save-snapshot", str(snap)]) == 0

    # the port was collected as an access port, because the pattern was missing
    as_collected = _row(_replay(tmp_path, snap, "blind", ""), AGG)
    assert "uplink" not in as_collected, as_collected

    # same snapshot, no switch touched, one line added to config.yaml
    corrected = _row(_replay(tmp_path, snap, "fixed", f"'{AGG}'"), AGG)
    assert "uplink" in corrected, corrected
    assert "stays" in corrected, (
        "an uplink to the core must drop out of the plan: the new switch has "
        "its own, and patching this one into an access port takes the old "
        "stack off the network")
