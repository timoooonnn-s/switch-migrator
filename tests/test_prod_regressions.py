"""Regressions pinned to a REAL production VOSS capture (gx-11-s72-p1).

This is the switch dump from the field where:
  * every `show interfaces gigabitEthernet ...` and `show lldp neighbor ...`
    variant is rejected with '% Invalid input' (so there is NO port state), and
  * `show mlt` / `show vlan i-sid` / `show vlan basic` / `show virtual-ist`
    succeed.

The bugs these guard against:
  Issue 2 - VLAN 99 (quarantine) and other no-I-SID VLANs were flagged
            MISSING_ON_DVR (error) instead of being recognised as local-only.
  Issue 3 - populated MLTs were flagged 'only 0/N member ports up' purely
            because no port state could be read.
"""

import shutil
from pathlib import Path

from captures import needs
from switch_migrator.collectors.switch import collect_switch
from switch_migrator.compare import compare_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import CompStatus, FabricState, Platform
from switch_migrator.new_switch_config import render_all
from switch_migrator.plan import Layout, make_plan

FIXTURES = Path(__file__).parent / "fixtures"
PROD = FIXTURES / "voss_prod"
pytestmark = needs("voss_prod")
DEVICE = "gx-11-s72-p1"


VIST_ISID = 1531100       # VLAN 31's infrastructure I-SID in the prod capture
PROD_PORTS = 54           # 48 + 6 x 40G
PROD_PORTS_UP = 15
MLT_35_MEMBERS = 4        # 1/1,1/2,1/23,1/24


def _cfg() -> Config:
    return Config(
        dvr_controllers=[],
        core_switch_patterns=["dvr-*", "core-*"],
        isid_offsets=[2500000, 2510000],
        isid_explicit={},
        excluded_vlans=set(),
        ssh=SshSettings(),
    )


def _audit():
    target = SwitchTarget(DEVICE, DEVICE, Platform.VOSS)
    return collect_switch(target, OfflineRunner(DEVICE, PROD), _cfg())


def _fabric_from_switch(audit) -> FabricState:
    """A healthy fabric that confirms every I-SID the switch actually binds,
    so ONLY the no-I-SID VLANs can end up 'missing'."""
    fabric = FabricState()
    for v in audit.vlans:
        if v.isid is not None:
            fabric.get_or_create(v.isid).cvids.add(v.vlan_id)
    fabric.dvrs_ok = ["dvr-01"]
    return fabric


# --------------------------------------------------------------------------- #
# Issue 3: MLT member up-state with no port state available
# --------------------------------------------------------------------------- #

def test_prod_all_mlts_parsed_with_members_and_datapath():
    audit = _audit()
    by_id = {m.mlt_id: m for m in audit.mlts}
    assert set(by_id) == {1, 35, 38, 196, 197, 198, 199, 200}
    # members read fine from `show mlt`...
    assert by_id[1].members == ["1/8", "1/16"]
    assert by_id[35].members == ["1/1", "1/2", "1/23", "1/24"]
    # ...and every one is programmed in the data path (LOCAL / LOCAL & REMOTE)
    assert all(m.in_datapath is True for m in audit.mlts)


def test_prod_no_port_state_leaves_members_up_unknown():
    audit = _audit()
    # all interface variants were rejected -> no ports, and this IS reported
    assert audit.ports == []
    assert any("no port state obtained" in e for e in audit.errors)
    # members_up must be unknown (None), never a fabricated 0
    assert all(m.members_up is None for m in audit.mlts)


def test_prod_populated_mlts_not_flagged_as_zero_up():
    audit = _audit()
    bogus = [w for w in audit.warnings if "member ports up" in w]
    assert bogus == [], f"populated MLTs falsely flagged down: {bogus}"
    # and no data-path warnings either, since all MLTs are forwarding
    assert not [w for w in audit.warnings if "not programmed in the data path" in w]


def test_prod_datapath_none_is_flagged_when_port_state_missing(tmp_path):
    # take the real capture but force MLT 196 out of the data path
    dev = tmp_path / DEVICE
    shutil.copytree(PROD / DEVICE, dev)
    mlt = (dev / "show_mlt.txt").read_text().replace(
        "196  f110    LOC & REM  1/10              1/10              LOCAL & REMOTE",
        "196  f110    LOC & REM  1/10              1/10              NONE")
    (dev / "show_mlt.txt").write_text(mlt)

    target = SwitchTarget(DEVICE, DEVICE, Platform.VOSS)
    audit = collect_switch(target, OfflineRunner(DEVICE, tmp_path), _cfg())
    hits = [w for w in audit.warnings
            if "MLT 196" in w and "not programmed in the data path" in w]
    assert len(hits) == 1
    # the healthy MLTs are still silent
    assert not [w for w in audit.warnings if "MLT 35" in w]


# --------------------------------------------------------------------------- #
# Issue 2: local-only VLANs (no I-SID) must not be MISSING_ON_DVR errors
# --------------------------------------------------------------------------- #

def test_prod_quarantine_and_local_vlans_are_local_only():
    audit = _audit()
    res = {c.vlan_id: c for c in compare_switch(audit, _fabric_from_switch(audit), _cfg())}
    for vid in (1, 99, 4051, 4052):     # default, quarantine, two B-VLANs
        assert res[vid].status is CompStatus.LOCAL_ONLY, f"VLAN {vid}: {res[vid].status}"
        assert res[vid].severity == "ok"
    # nothing on this switch should be a false MISSING_ON_DVR
    assert not [c for c in res.values() if c.status is CompStatus.MISSING_ON_DVR]


def test_prod_bound_vlan_still_verified_against_fabric():
    audit = _audit()
    res = {c.vlan_id: c for c in compare_switch(audit, _fabric_from_switch(audit), _cfg())}
    # VLAN 31 binds I-SID 1531100 which the fabric confirms -> not local-only
    assert res[31].status is not CompStatus.LOCAL_ONLY
    assert res[31].matched_isid == VIST_ISID


# --------------------------------------------------------------------------- #
# Privileged session (post-'enable') - the state the tool reaches now that it
# sends 'enable' after login. Fixtures are the REAL gx-11-s72-p1 outputs from
# a privileged interactive session (VSP-7254XSQ, VOSS 8.10.9.0).
# --------------------------------------------------------------------------- #

PRIV = "gx-11-s72-p1-priv"


def _cfg_priv() -> Config:
    cfg = _cfg()
    cfg.core_switch_patterns = ["gx-11-s74-*"]   # the new fabric BEBs
    return cfg


def _priv_audit():
    target = SwitchTarget(PRIV, PRIV, Platform.VOSS)
    return collect_switch(target, OfflineRunner(PRIV, PROD), _cfg_priv())


def test_priv_ports_come_from_interface_variant_fallback():
    # no `state` capture on purpose: the chain must fall back to
    # `show interfaces gigabitEthernet interface` and parse the real table
    audit = _priv_audit()
    assert len(audit.ports) == PROD_PORTS
    assert audit.ports_up == PROD_PORTS_UP
    assert not audit.errors
    by_port = {p.port: p for p in audit.ports}
    assert by_port["1/4"].admin_up is True
    assert by_port["1/4"].oper_up is False
    assert by_port["2/6"].admin_up is False


def test_priv_lldp_summary_all_caps_header_and_server_rows():
    # real 8.10.9 header is ALL-CAPS 'SYSNAME' on the second header line, and
    # server neighbors have an EMPTY sysname cell - they must not pollute
    # neighbor names with 'ProLiant'/'HPE'
    audit = _priv_audit()
    neigh = {p.port: p.lldp_neighbor for p in audit.ports if p.lldp_neighbor}
    assert neigh == {
        "1/1": "gx-11-s74-wu", "1/2": "gx-11-s74-wu",
        "1/8": "gx-11-s72-p2", "1/16": "gx-11-s72-p2",
        "1/23": "gx-11-s74-wv", "1/24": "gx-11-s74-wv",
        "1/29": "gx-11-s59-p1",
    }
    assert not any("no LLDP neighbor data" in w for w in audit.warnings)


def test_priv_mlts_fully_up_and_uplink_detected():
    audit = _priv_audit()
    by_id = {m.mlt_id: m for m in audit.mlts}
    # every member port of every MLT is oper up on this box
    assert all(m.members_up == m.members_total for m in audit.mlts)
    assert not [w for w in audit.warnings if "member ports up" in w]
    # MLT 35 (1/1,1/2,1/23,1/24) faces the new gx-11-s74-* BEBs -> uplink
    assert by_id[35].members_up == MLT_35_MEMBERS
    assert by_id[35].is_uplink
    # single-port server MLTs are not uplinks
    assert not by_id[196].is_uplink


# --- the production vIST is infrastructure, not a server LAG ------------------
#
# Found by running the DC path over this capture: MLT 1 is `MLT001.svi.108.116`
# with admin/current `norm`, so neither the name heuristic nor the state said
# 'ist' and the planner moved it. The cabling sheet told the installer to unplug
# both vIST DACs and patch them into access port 1/3 of each new leaf; the
# generated config made an `smlt` + `flex-uni` MLT for it and asked for an I-SID
# for the SPB B-VLANs. The signals below are all in this very capture.

VIST_MLT = 1
VIST_MEMBERS = ("1/8", "1/16")
BVLANS = (4051, 4052)


def test_priv_vist_is_recognised_as_infrastructure_without_being_named_ist():
    audit = _priv_audit()
    by_id = {m.mlt_id: m for m in audit.mlts}
    vist = by_id[VIST_MLT]
    # the two heuristics that used to be the only ones both still say no
    assert not vist.is_ist, "the capture's vIST is not named or stated as an IST"
    assert vist.name == "MLT001.svi.108.116"
    assert (vist.admin, vist.current) == ("norm", "norm")
    # and it is infrastructure anyway, because of what it carries
    assert vist.is_infrastructure
    assert "backbone" in vist.infra_reason
    assert list(vist.members) == list(VIST_MEMBERS)
    # the B-VLAN type is read off `show vlan basic`
    types = {v.vlan_id: v.vlan_type for v in audit.vlans}
    for vid in BVLANS:
        assert types[vid] == "spbm-bvlan"
        assert next(v for v in audit.vlans if v.vlan_id == vid).is_bvlan
    # an ordinary server MLT is untouched by the new rule
    assert not by_id[196].is_infrastructure


def test_priv_vist_ports_are_never_planned_onto_a_new_switch():
    audit = _priv_audit()
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    for port in VIST_MEMBERS:
        assert plan.move_for(audit.name, port) is None, (
            f"{port} is a vIST member and must not be planned onto a new switch")
    reasons = {n.link.old_port: n.reason for n in plan.not_moved}
    for port in VIST_MEMBERS:
        assert "infrastructure" in reasons[port]
        assert "backbone" in reasons[port]
    # no new MLT carries a backbone VLAN into a UNI
    assert not [m for m in plan.moves if m.link.old_port in VIST_MEMBERS]


# --- an MLT that collapses to a plain port keeps its services -----------------
#
# On this capture MLTs 196-200 have ONE member each and their VLANs live on the
# MLT (`show mlt` VLAN IDS), not on the member port. Consolidation turns each
# into a plain port, and the generated port used to come out flex-UNI enabled
# and in NO I-SID - five live servers at once, link up, verification green, no
# traffic. The services are now carried over, and loudly.

SINGLE_MEMBER_MLTS = (196, 197, 198, 199, 200)


def test_priv_single_member_mlts_have_their_services_on_the_mlt():
    """The precondition for the bug: the member port carries nothing itself."""
    audit = _priv_audit()
    by_id = {m.mlt_id: m for m in audit.mlts}
    by_port = {p.port: p for p in audit.ports}
    for mlt_id in SINGLE_MEMBER_MLTS:
        mlt = by_id[mlt_id]
        assert len(mlt.members) == 1
        assert mlt.vlans, f"MLT {mlt_id} should carry VLANs on the MLT itself"
        assert not by_port[mlt.members[0]].bindings, (
            f"{mlt.members[0]} is expected to have no bindings of its own - "
            f"that is what made the services vanish")


def test_priv_a_collapsed_mlt_carries_its_services_onto_the_new_port():
    audit = _priv_audit()
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    by_id = {m.mlt_id: m for m in audit.mlts}
    configs = {c.switch: c for c in render_all([audit], plan, _cfg_priv())}

    checked = 0
    for mlt_id in SINGLE_MEMBER_MLTS:
        old_port = by_id[mlt_id].members[0]
        move = plan.move_for(audit.name, old_port)
        if move is None or move.new_mlt_id is not None:
            continue          # not collapsed to a plain port in this plan
        cfg_text = configs[move.new_switch].text
        # the port is in at least one I-SID service, not bare
        assert f"port {move.new_port}" in cfg_text, (
            f"{move.new_port} (old {old_port}, was MLT {mlt_id}) is in no "
            f"I-SID service - it would forward nothing")
        # and the carry-over is stated, in the file and as a problem
        assert f"carried over from {audit.name} MLT {mlt_id}" in cfg_text
        assert any(f"MLT {mlt_id}" in p and "carried onto" in p
                   for p in configs[move.new_switch].problems)
        checked += 1
    assert checked, "no single-member MLT collapsed to a plain port in this plan"
