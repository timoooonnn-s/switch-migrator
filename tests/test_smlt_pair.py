"""A real SMLT across a vIST pair: two old switches, two MLTs, paired by SMLT id.

This shape had no fixture anywhere in the suite. `test_new_switch_config.py`'s
`test_an_smlt_gets_the_same_4xx_on_both_peers_...` builds ONE `MltState` on an
ERS stack whose members sit on two units, which `plan._split` turns into a
dual-homed attachment - so everything the suite proved about SMLTs was proved on
a stack-split MLT. The target design of every migration this tool is for (two
Fabric Engine leaves, vIST, SMLT) was untested, and two defects lived there:

  * the two peers' configs were built from one old leg each and never compared,
    so legs carrying different VLANs produced an asymmetric SMLT in silence;
  * the old pair's vIST was planned as a movable server LAG unless its name or
    its admin/current state happened to say 'ist'.
"""

import pytest

from switch_migrator.config import Config, SshSettings
from switch_migrator.models import (
    TAGGED,
    IstState,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
    VlanInfo,
)
from switch_migrator.new_switch_config import render_all
from switch_migrator.plan import Layout, make_plan

APP, DB = 100, 300
APP_ISID, DB_ISID = 2500100, 2500300
SMLT_ID = 5
IST_MLT = 99
IST_VLAN = 31
BVLAN = 4051
NEW_PEERS = ["leaf-a", "leaf-b"]


def _b(vlan: int, isid: int) -> VlanBinding:
    return VlanBinding(vlan=vlan, isid=isid, tagging=TAGGED)


def _old(name: str, host: str, peer_host: str, peer_name: str,
         bindings: list[VlanBinding]) -> SwitchAudit:
    """One half of an old vIST pair, with an SMLT to a server and the peer link."""
    members = ["1/5", "1/6"]
    ports = [PortState(port=p, oper_up=True, usage="IN USE", bindings=list(bindings),
                       mlt_id=SMLT_ID, lacp=True, lldp_neighbor="srv-01")
             for p in members]
    # the vIST: named like the real production one (no 'ist' in it), state
    # 'norm', carrying only the SPB B-VLAN
    ports.append(PortState(port="1/1", oper_up=True, usage="IN USE",
                           mlt_id=IST_MLT, lldp_neighbor=peer_name))
    mlts = [
        MltState(SMLT_ID, "srv-smlt", members=members, lacp=True,
                 bindings=list(bindings), smlt_id=SMLT_ID,
                 admin="smlt", current="smlt", vlans=[b.vlan for b in bindings
                                                      if b.vlan is not None]),
        MltState(IST_MLT, "MLT099.svi.108.116", members=["1/1"],
                 admin="norm", current="norm", vlans=[BVLAN]),
    ]
    vlans = [VlanInfo(APP, "app", vlan_type="byPort"),
             VlanInfo(DB, "db", vlan_type="byPort"),
             VlanInfo(BVLAN, "BVLAN-1", vlan_type="spbm-bvlan")]
    return SwitchAudit(name, host, Platform.VOSS, reachable=True, ports=ports,
                       mlts=mlts, vlans=vlans,
                       ist=IstState(enabled=True, peer_ip=peer_host,
                                    vlan=IST_VLAN, session_up=True))


def _pair(a_bindings: list[VlanBinding],
          b_bindings: list[VlanBinding]) -> list[SwitchAudit]:
    return [_old("old-a", "10.0.0.1", "10.0.0.2", "old-b", a_bindings),
            _old("old-b", "10.0.0.2", "10.0.0.1", "old-a", b_bindings)]


def _cfg() -> Config:
    return Config([], [], [2500000], {}, {1}, ssh=SshSettings())


def _plan_and_configs(audits):
    plan = make_plan(audits, NEW_PEERS, Layout(ports=28, uplinks=4))
    return plan, {c.switch: c for c in render_all(audits, plan, _cfg())}


def _services(text: str) -> set[int]:
    return {isid for isid in (APP_ISID, DB_ISID) if f"i-sid {isid} elan" in text}


# --- the pair is recognised as a pair -----------------------------------------

def test_the_old_vist_is_never_planned_even_though_nothing_calls_it_ist():
    audits = _pair([_b(APP, APP_ISID)], [_b(APP, APP_ISID)])
    plan, _ = _plan_and_configs(audits)
    for audit in audits:
        assert plan.move_for(audit.name, "1/1") is None
    reasons = [n.reason for n in plan.not_moved if n.link.old_port == "1/1"]
    assert reasons
    assert all("infrastructure" in r for r in reasons)


def test_both_legs_of_the_smlt_land_on_the_same_port_number_and_mlt_id():
    audits = _pair([_b(APP, APP_ISID)], [_b(APP, APP_ISID)])
    plan, _ = _plan_and_configs(audits)
    a = plan.move_for("old-a", "1/5")
    b = plan.move_for("old-b", "1/5")
    assert {a.new_switch, b.new_switch} == set(NEW_PEERS)
    # SMLT requires the same MLT id on both peers, which requires the same port
    assert a.new_port == b.new_port
    assert a.new_mlt_id == b.new_mlt_id is not None


# --- symmetric legs: nothing to say -------------------------------------------

def test_matching_legs_give_both_peers_the_same_services_and_no_problem():
    audits = _pair([_b(APP, APP_ISID)], [_b(APP, APP_ISID)])
    _, configs = _plan_and_configs(audits)
    for peer in NEW_PEERS:
        assert _services(configs[peer].text) == {APP_ISID}
    assert not any("other peer" in p for peer in NEW_PEERS
                   for p in configs[peer].problems)


# --- diverging legs: union on both peers, loudly ------------------------------

def test_a_vlan_on_only_one_old_leg_reaches_both_new_peers():
    """The vendor requires a Layer 2 VSN created on one vIST peer to exist on
    the other; a service on one half of an SMLT drops the flows that hash to
    the other half."""
    audits = _pair([_b(APP, APP_ISID)],
                   [_b(APP, APP_ISID), _b(DB, DB_ISID)])
    _, configs = _plan_and_configs(audits)
    for peer in NEW_PEERS:
        assert _services(configs[peer].text) == {APP_ISID, DB_ISID}, (
            f"{peer} must carry both services - an asymmetric SMLT drops half "
            f"the flows of the missing VLAN")


def test_the_peer_that_gained_a_vlan_says_so_in_its_problems():
    audits = _pair([_b(APP, APP_ISID)],
                   [_b(APP, APP_ISID), _b(DB, DB_ISID)])
    _, configs = _plan_and_configs(audits)
    gained = [p for peer in NEW_PEERS for p in configs[peer].problems
              if "other peer" in p]
    assert len(gained) == 1, "exactly the peer whose old leg lacked it reports it"
    assert str(DB) in gained[0]
    assert "both peers" in gained[0]
    # and it is in the file's own header, not only in the returned object
    added_to = next(peer for peer in NEW_PEERS
                    if any("other peer" in p for p in configs[peer].problems))
    assert "PROBLEMS" in configs[added_to].text
    assert str(DB) in configs[added_to].text


@pytest.mark.parametrize("which", [0, 1])
def test_it_does_not_matter_which_leg_is_the_poorer_one(which):
    legs = [[_b(APP, APP_ISID)], [_b(APP, APP_ISID), _b(DB, DB_ISID)]]
    if which:
        legs.reverse()
    audits = _pair(*legs)
    _, configs = _plan_and_configs(audits)
    for peer in NEW_PEERS:
        assert _services(configs[peer].text) == {APP_ISID, DB_ISID}
    assert sum(1 for peer in NEW_PEERS for p in configs[peer].problems
               if "other peer" in p) == 1
