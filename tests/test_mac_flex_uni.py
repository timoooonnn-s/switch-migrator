"""MACs on flex-UNI ports: read from the I-SID FDB, matched by I-SID (decision 0014).

The adapter test builds an after snapshot from real 9.4 lab captures plus the
doc-derived I-SID FDB (tests/fixtures/voss_94_doc): the GNS3 image never learned
a MAC on its own flex-UNI port (lab round 6), so LOCAL rows are still doc-derived.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from captures import needs
from mac_check_samples import FE_LAB2
from migration_check.compare import LoadedSnapshot, Verdict, compare, load
from migration_check.model import DeviceState, MacSighting, Platform, Role
from migration_check.snapshot import Snapshot
from switch_migrator import mac_check
from switch_migrator.cabling_sheet import CablingRow, Sheet

FIXTURES = Path(__file__).parent / "fixtures"
LAB = FIXTURES / "voss_94_lab3"
SERVER, OTHER = "00:00:00:00:aa:01", "00:00:00:00:aa:02"


def _leaf(tmp_path: Path) -> Path:
    """An after snapshot of one flex-UNI leaf, `leaf-a`."""
    leaf = tmp_path / "after" / "leaf-a"
    leaf.mkdir(parents=True)
    for name in ("show_mlt.txt", "show_vlan_basic.txt"):
        shutil.copy(FE_LAB2 / "fe-01" / name, leaf / name)
    shutil.copy(LAB / "r6_node-a_show_lldp_neighbor.txt", leaf / "show_lldp_neighbor.txt")
    shutil.copy(
        LAB / "r5_node-a_show_vlan_mac_address_entry.txt",
        leaf / "show_vlan_mac_address_entry.txt",
    )
    shutil.copy(
        LAB / "r6_node-a_show_interfaces_gigabitethernet_i_sid.txt",
        leaf / "show_interfaces_gigabitethernet_i_sid.txt",
    )
    shutil.copy(
        FIXTURES / "voss_94_doc" / "show_i_sid_mac_address_entry.txt",
        leaf / "show_i_sid_mac_address_entry.txt",
    )
    return leaf.parent


@needs("mac-check")
def test_a_flex_uni_leaf_reads_its_macs_from_the_isid_fdb(tmp_path: Path) -> None:
    (leaf,) = load(_leaf(tmp_path), platform=Platform.FABRIC_ENGINE).devices
    assert leaf.isid_fdb_read
    by_mac = {m.mac: m for m in leaf.macs if m.isid is not None}
    local = by_mac["00:50:79:66:68:01"]
    # 1/2 carries I-SID 30100 untagged (r6 capture): no VLAN, matched by I-SID
    assert (local.isid, local.vlan_id, local.ports, local.role) == (30100, 0, ("1/2",), Role.EDGE)
    assert local.vlan_label == "I-SID 30100"
    remote = by_mac["00:50:79:66:68:02"]
    assert (remote.remote_beb, remote.role) == ("node-b", Role.FABRIC)
    assert by_mac["0c:63:ca:7a:00:81"].role is Role.SWITCH  # Port-cpp, 'self'


def _snapshot(day: int, device: DeviceState) -> LoadedSnapshot:
    taken = datetime(2026, 11, day, 20, 0, tzinfo=UTC)
    return LoadedSnapshot(Snapshot(Path(f"day{day}"), (), taken, label=f"day{day}"), (device,))


def _before() -> LoadedSnapshot:
    macs = tuple(
        MacSighting("ers-1", mac, 735, f"Port:{port}", (port,), role=Role.EDGE)
        for mac, port in ((SERVER, "7"), (OTHER, "8"))
    )
    return _snapshot(22, DeviceState("ers-1", Platform.BOSS, macs=macs))


def _after(*vlan_isids: tuple[int, int]) -> LoadedSnapshot:
    macs = (
        # untagged on a flex-UNI port: an I-SID, no VLAN
        MacSighting("leaf-a", SERVER, 0, "Port-1/7", ("1/7",), role=Role.EDGE, isid=2500735),
        # the same I-SID, carried as c-vid 735
        MacSighting("leaf-a", OTHER, 735, "Port-1/8", ("1/8",), role=Role.EDGE, isid=2500735),
    )
    device = DeviceState(
        "leaf-a", Platform.FABRIC_ENGINE, macs=macs, isid_fdb_read=True, vlan_isids=dict(vlan_isids)
    )
    return _snapshot(23, device)


def test_an_untagged_flex_uni_mac_is_found_through_the_isid_map() -> None:
    comparison = compare([_before()], _after(), isid_map={735: 2500735})
    assert {r.before.mac: r.verdict for r in comparison.results} == {
        SERVER: Verdict.FOUND,
        OTHER: Verdict.FOUND,
    }
    assert not any("cannot be matched" in note for note in comparison.notes)


def test_the_switchs_own_vlan_isid_pairs_are_used_without_a_map() -> None:
    comparison = compare([_before()], _after((735, 2500735)))
    assert comparison.with_verdict(Verdict.FOUND)


def test_without_a_pair_the_untagged_mac_is_wrong_vlan_and_the_report_says_why() -> None:
    comparison = compare([_before()], _after())
    verdicts = {r.before.mac: r.verdict for r in comparison.results}
    assert verdicts == {SERVER: Verdict.WRONG_VLAN, OTHER: Verdict.FOUND}
    assert any("2500735" in note and "--isid-map" in note for note in comparison.notes)


def test_the_cabling_sheet_gives_the_pairs_and_drops_a_contradiction() -> None:
    rows = [
        CablingRow(vlan_isids={735: 2500735, 100: 30100}),
        CablingRow(vlan_isids={735: 2500735, 200: 30200}),
        CablingRow(vlan_isids={200: 30999}),  # 200 in two services: no guess
    ]
    assert mac_check.isid_map(Sheet(rows=rows)) == {735: 2500735, 100: 30100}
    assert mac_check.isid_map(None) == {}
