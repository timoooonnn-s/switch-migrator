"""ERS aggregation from the running-config: IST, SMLT, SLT and LACP
(doc-derived fixture tests/fixtures/ers_doc_pair - see its README)."""

from pathlib import Path

from captures import needs
from switch_migrator.collectors.switch import (
    LACP_KEY_MLT_BASE,
    SLT_MLT_BASE,
    Reads,
    collect_switch,
)
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import Platform, SwitchAudit
from switch_migrator.plan import DUAL, SINGLE, Layout, attachments, make_plan

PAIR = Path(__file__).parent / "fixtures" / "ers_doc_pair"
pytestmark = needs("ers_doc_pair")
HOSTS = {"ers-a": "10.1.2.1", "ers-b": "10.1.2.2"}


def _cfg() -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=["core-*"], isid_offsets=[],
                  isid_explicit={}, excluded_vlans={1}, ssh=SshSettings())


def _collect(name: str) -> SwitchAudit:
    return collect_switch(SwitchTarget(name, HOSTS[name], Platform.ERS),
                          OfflineRunner(name, PAIR), _cfg(), Reads(config=True))


def test_the_ist_is_known_by_its_config_not_its_name() -> None:
    """MLT 1 is called 'core-peer': only `ist enable peer-ip` says it is the IST."""
    audit = _collect("ers-a")
    mlts = {m.mlt_id: m for m in audit.mlts}
    assert mlts[1].is_ist
    assert audit.ist is not None
    assert audit.ist.peer_ip == "10.1.2.2"


def test_smlt_slt_and_lacp_become_aggregations() -> None:
    mlts = {m.mlt_id: m for m in _collect("ers-a").mlts}
    assert mlts[2].smlt_id == 2
    slt = mlts[SLT_MLT_BASE + 33]
    assert (slt.members, slt.smlt_id) == (["11"], 33)
    bound = mlts[4]                                   # lacp key 20 mlt-id 4
    assert (bound.members, bound.lacp) == (["5", "6"], True)
    loose = mlts[LACP_KEY_MLT_BASE + 30]              # key 30, no MLT bound
    assert (loose.members, loose.lacp) == (["7", "8"], True)
    assert "no MLT bound" in loose.origin


def test_the_plan_pairs_smlt_legs_by_smlt_id_and_keeps_lacp_bundles() -> None:
    """SMLT 2 is MLT 2 on ers-a and MLT 3 on ers-b; paired by MLT id it was
    two unrelated links. The SLT pairs the same way; an LACP bundle on one
    switch stays one aggregation, not loose ports; the IST does not move."""
    audits = [_collect("ers-a"), _collect("ers-b")]
    plan = make_plan(audits, ["leaf-a", "leaf-b"], Layout(ports=24, uplinks=4))
    moves = {(m.link.old_switch, m.link.old_port): m for m in plan.moves}

    smlt_a, smlt_b = moves[("ers-a", "17")], moves[("ers-b", "17")]
    assert {smlt_a.new_switch, smlt_b.new_switch} == {"leaf-a", "leaf-b"}
    assert smlt_a.new_port == smlt_b.new_port
    assert smlt_a.new_mlt_id == smlt_b.new_mlt_id is not None
    assert "SMLT 2" in smlt_a.rule

    slt_a, slt_b = moves[("ers-a", "11")], moves[("ers-b", "11")]
    assert slt_a.new_mlt_id == slt_b.new_mlt_id is not None
    assert {slt_a.new_switch, slt_b.new_switch} == {"leaf-a", "leaf-b"}

    for port in ("5", "6", "7", "8"):
        assert moves[("ers-a", port)].new_mlt_id is not None
    assert moves[("ers-a", "5")].new_mlt_id == moves[("ers-a", "6")].new_mlt_id

    not_moved = {(n.link.old_switch, n.link.old_port) for n in plan.not_moved}
    assert {("ers-a", "21"), ("ers-a", "23"), ("ers-b", "21")} <= not_moved
    assert moves[("ers-a", "9")].rule == "single-homed"


def test_the_kinds_of_attachment() -> None:
    atts, _, _ = attachments([_collect("ers-a"), _collect("ers-b")])
    kinds = sorted((a.kind, len(a.links)) for a in atts)
    assert kinds.count((DUAL, 2)) >= 3        # SMLT 2, SLT 33, both LACP bundles
    assert (SINGLE, 1) in kinds               # port 9 on each switch


def test_a_bundle_without_an_mlt_is_named_by_its_key() -> None:
    """The synthetic id of an LACP-only bundle never reaches a person."""
    plan = make_plan([_collect("ers-a"), _collect("ers-b")], ["leaf-a", "leaf-b"],
                     Layout(ports=24, uplinks=4))
    note = next(m.note for m in plan.moves if m.link.old_port == "7")
    assert "lacp key 30" in note
    assert str(LACP_KEY_MLT_BASE + 30) not in note


def test_with_the_config_read_lacp_is_known_both_ways() -> None:
    """A static MLT or SLT is LACP 'no', not 'unknown': the config was read,
    and none of its ports runs LACP."""
    mlts = {m.mlt_id: m for m in _collect("ers-a").mlts}
    assert mlts[2].lacp is False                    # static SMLT leg
    assert mlts[SLT_MLT_BASE + 33].lacp is False
    assert mlts[4].lacp is True
