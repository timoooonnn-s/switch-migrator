"""VLAN<->I-SID bindings: the pairs, their tagging, and where they came from.

These pin the four defects that made cabling sheets come back incomplete, and
the running-config source that makes tagged-vs-untagged knowable at all.
"""

from pathlib import Path

from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.compare import compare_switch, resolve_binding_isids
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import (
    BOTH,
    TAGGED,
    UNTAGGED,
    FabricState,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
    tagging_summary,
)
from switch_migrator.parsers import ers_config, voss_config
from switch_migrator.report.migration import _pairs_cell
from switch_migrator.report.tables import build_coverage

FIXTURES = Path(__file__).parent / "fixtures"


# in the ERS running-config fixture, but not in its 'show vlan' output
CONFIG_ONLY_VLAN = 2950
CONFIG_ONLY_ISID = 2502950     # prod convention: 250 + VLAN


def _cfg(**kw) -> Config:
    base = {"dvr_controllers": [], "core_switch_patterns": ["core-*", "dvr-*"],
                "isid_offsets": [2500000], "isid_explicit": {}, "excluded_vlans": {1},
                "ssh": SshSettings()}
    base.update(kw)
    return Config(**base)


def _collect(platform: str):
    target = SwitchTarget(platform, platform, Platform(platform))
    return collect_switch(target, OfflineRunner(platform, FIXTURES), _cfg(),
                          Reads(config=True, macs=True))


def _with_fabric(audit):
    """Resolve against a fabric that attaches every VLAN at offset 2500000."""
    fabric = FabricState()
    for vlan in audit.vlans:
        fabric.get_or_create(2500000 + vlan.vlan_id).cvids.add(vlan.vlan_id)
    fabric.dvrs_ok = ["dvr-01"]
    resolve_binding_isids([audit], {audit.name: compare_switch(audit, fabric, _cfg())})
    return audit


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

def test_a_binding_renders_as_one_self_contained_pair():
    assert VlanBinding(200, 10200, TAGGED).render() == "200->10200 (t)"
    assert VlanBinding(100, 10100, UNTAGGED).render() == "100->10100 (u)"
    assert VlanBinding(695, 2500695, BOTH).render() == "695->2500695 (t+u)"


def test_an_unresolved_isid_says_so_instead_of_going_blank():
    """A blank cell reads as 'no I-SID here'. These mean something else."""
    assert VlanBinding(4000, None, isid_note="local").render() == "4000->(local)"
    assert VlanBinding(99, None, isid_note="excluded").render() == "99->(excluded)"
    assert VlanBinding(2200, None).render() == "2200->?"


def test_untagged_traffic_without_a_cvid_is_still_a_row():
    assert VlanBinding(None, 2500695, UNTAGGED).render() == "untagged->2500695 (u)"


def test_pairs_are_ordered_untagged_first_then_by_vlan():
    cell = _pairs_cell([VlanBinding(200, None, ""),
                        VlanBinding(174, None, TAGGED),
                        VlanBinding(735, None, UNTAGGED),
                        VlanBinding(100, 10100, TAGGED)])
    assert cell == "735->? (u), 100->10100 (t), 174->? (t), 200->?"


def test_tagging_summary_only_speaks_when_the_bindings_do():
    assert tagging_summary([]) == ""
    assert tagging_summary([VlanBinding(1, None, "")]) == ""
    assert tagging_summary([VlanBinding(1, None, TAGGED)]) == "tagged"
    assert tagging_summary([VlanBinding(1, None, UNTAGGED)]) == "untagged"
    assert tagging_summary([VlanBinding(1, None, TAGGED),
                            VlanBinding(2, None, UNTAGGED)]) == "mixed"


def test_a_single_tagged_vlan_is_not_called_untagged():
    """The rule this replaced counted VLANs: one meant untagged, which turned
    a trunk carrying one tagged VLAN into a wrong port on the new switch."""
    assert tagging_summary([VlanBinding(695, 2500695, TAGGED)]) == "tagged"


# --------------------------------------------------------------------------- #
# running-config as the source of tagging
# --------------------------------------------------------------------------- #

def test_voss_flex_uni_cvid_and_untagged_traffic_are_read():
    model = voss_config.parse_voss_config(
        (FIXTURES / "voss" / "show_running_config.txt").read_text())
    bindings = voss_config.port_bindings(model)
    assert [b.render() for b in bindings["1/4"]] == [
        "695->2500695 (t+u)",     # a c-vid that also takes the untagged traffic
        "735->2510735 (t)",
    ]


def test_voss_traditional_membership_is_tagged_against_the_default_vlan():
    model = voss_config.parse_voss_config("""
vlan create 100 name "a" type port
vlan create 200 name "b" type port
vlan i-sid 100 10100
vlan i-sid 200 10200
vlan members add 100 1/1-1/2 portmember
vlan members add 200 1/2 portmember
interface GigabitEthernet 1/2
default-vlan-id 100
encapsulation dot1q
exit
""")
    bindings = voss_config.port_bindings(model)
    # a tagged port sends its default VLAN tagged too (untag-port-default-vlan
    # is off by default, VOSS CLI reference) and takes the untagged frames
    # into it: t+u, not u
    assert [b.render() for b in bindings["1/2"]] == ["100->10100 (t+u)",
                                                     "200->10200 (t)"]
    # 1/1 has no dot1q: an access port, untagged even without a
    # default-vlan-id line (9.4 prints none for it - lab round 4)
    assert bindings["1/1"][0].tagging == "u"


def test_voss_untag_port_default_vlan_makes_the_default_vlan_untagged():
    model = voss_config.parse_voss_config("""
vlan create 100 name "a" type port
vlan create 200 name "b" type port
vlan members add 100 1/2 portmember
vlan members add 200 1/2,1/3 portmember
interface GigabitEthernet 1/2
default-vlan-id 100
encapsulation dot1q
untag-port-default-vlan enable
exit
interface GigabitEthernet 1/3
default-vlan-id 200
exit
""")
    bindings = voss_config.port_bindings(model)
    assert [b.tagging for b in bindings["1/2"]] == [UNTAGGED, TAGGED]
    assert [b.tagging for b in bindings["1/3"]] == [UNTAGGED]       # an access port


def test_voss_vlan_members_remove_is_honoured():
    model = voss_config.parse_voss_config("""
vlan members add 100 1/1-1/4 portmember
vlan members remove 100 1/2-1/3 portmember
""")
    assert model.vlan_members[100] == ["1/1", "1/4"]


def test_ers_tagging_comes_from_the_tagging_and_pvid_lines():
    model = ers_config.parse_ers_config(
        (FIXTURES / "ers" / "show_running_config.txt").read_text())
    bindings = ers_config.port_bindings(model)
    # port 49 is tagAll: everything egresses tagged
    assert {b.tagging for b in bindings["49"]} == {TAGGED}
    # port 7 is untagAll with pvid 695
    assert [b.render() for b in bindings["7"]] == ["695->? (u)"]
    # port 10 is tagAll and a member of one VLAN - still tagged, not untagged
    assert [b.render() for b in bindings["10"]] == ["174->? (t)"]


# --------------------------------------------------------------------------- #
# The four defects, end to end
# --------------------------------------------------------------------------- #

def test_ers_ports_and_mlts_get_isids_from_the_fabric():
    """D2: ERS has no local VLAN<->I-SID binding, so without the comparison
    every ERS I-SID cell on the sheet was empty."""
    audit = _with_fabric(_collect("ers"))
    port = {p.port: p for p in audit.ports}["49"]
    assert port.isids, "an ERS port reached the sheet with no I-SID"
    assert all(b.isid is not None for b in port.bindings if b.vlan != 1)
    uplink = {m.mlt_id: m for m in audit.mlts}[1]
    assert uplink.isids


def test_ers_mlt_vlans_are_derived_from_its_members():
    """D3: ERS 'show mlt' has no VLAN column, so MLT VLANs were always empty."""
    audit = _collect("ers")
    uplink = {m.mlt_id: m for m in audit.mlts}[1]
    assert uplink.members == ["49", "50"]
    members = {p.port: p for p in audit.ports}
    assert set(uplink.vlans) == set(members["49"].vlans) | set(members["50"].vlans)
    assert uplink.vlans


def test_no_vlan_is_dropped_for_want_of_an_isid():
    """D4: the I-SID list used to be shorter than the VLAN list, silently."""
    audit = _collect("voss")
    for holder in [*audit.ports, *audit.mlts]:
        rendered = _pairs_cell(holder.bindings)
        for vlan in holder.vlans:
            assert f"{vlan}->" in rendered, f"VLAN {vlan} vanished from the cell"


def test_ers_tagging_survives_into_the_collected_ports():
    audit = _collect("ers")
    by_port = {p.port: p for p in audit.ports}
    assert by_port["49"].tagging == "tagged"      # tagAll uplink
    assert by_port["1"].tagging == "untagged"     # access port


def test_config_only_vlans_reach_the_comparison():
    """A VLAN the running-config configures but 'show vlan' never listed still
    exists on the box - and has to be resolved, not left as a '?'."""
    audit = _with_fabric(_collect("ers"))
    # 2950 is in the ERS running-config fixture, not in its 'show vlan' output
    assert CONFIG_ONLY_VLAN in {v.vlan_id for v in audit.vlans}
    uplink = {p.port: p for p in audit.ports}["49"]
    binding = next(b for b in uplink.bindings if b.vlan == CONFIG_ONLY_VLAN)
    assert binding.isid == CONFIG_ONLY_ISID


# --------------------------------------------------------------------------- #
# Provenance and coverage
# --------------------------------------------------------------------------- #

def test_a_binding_records_every_source_that_contributed():
    audit = _collect("voss")
    by_port = {p.port: p for p in audit.ports}
    assert "vlan-members" in by_port["1/1"].binding_sources
    assert "port-i-sid" in by_port["1/1"].binding_sources


def test_the_running_config_is_recorded_as_a_source():
    audit = _collect("ers")
    named = {s.name: s for s in audit.sources}
    assert named["running-config"].ok


def test_coverage_flags_a_switch_whose_ports_have_no_vlans():

    thin = SwitchAudit(name="thin-01", host="h", platform=Platform.VOSS,
                       reachable=True)
    thin.ports = [PortState(port=f"1/{n}") for n in range(1, 11)]
    thin.record_source("vlan membership", False, "no VLAN carried member ports")
    table = build_coverage([thin])
    row = dict(zip(table.headers, table.rows[0], strict=True))
    assert row["Ports with VLANs"] == 0
    assert row["VLAN coverage"] == "0%"
    assert "vlan membership" in row["Sources that did not"]
    assert table.severities[0] == "error"


def test_coverage_is_clean_when_every_port_has_vlans():
    audit = _collect("ers")
    coverage = build_coverage([audit])
    row = dict(zip(coverage.headers, coverage.rows[0], strict=True))
    assert row["VLAN coverage"] == "100%"
    assert row["Ports with tagging"] == len(audit.ports)


def test_coverage_names_the_model_and_release_behind_the_tables():
    """Which release printed a switch's tables is what a report rests on, and
    the README promises it on this sheet - not only in the JSON manifest."""
    coverage = build_coverage([_collect("ers")])
    row = dict(zip(coverage.headers, coverage.rows[0], strict=True))
    assert row["Model"] == "Ethernet Routing Switch 5952GTS"
    assert row["Release"] == "7.6.9.012"


def test_no_fabric_mode_does_not_claim_a_failed_lookup():
    """--no-fabric is for estates with no fabric by design. Rendering '?' there
    would flag every VLAN on the sheet for a lookup that never happened."""
    audit = _collect("ers")
    resolve_binding_isids([audit], {}, fabric_checked=False)
    cell = _pairs_cell({p.port: p for p in audit.ports}["49"].bindings)
    assert "?" not in cell
    assert "(no fabric)" in cell


def test_an_unresolved_isid_still_says_so_when_the_fabric_was_read():
    audit = _collect("ers")
    fabric = FabricState()
    fabric.dvrs_ok = ["dvr-01"]          # read, but it knows nothing
    resolve_binding_isids([audit], {audit.name: compare_switch(audit, fabric, _cfg())})
    cell = _pairs_cell({p.port: p for p in audit.ports}["49"].bindings)
    assert "?" in cell


def test_the_raw_config_is_dropped_once_its_tagging_is_extracted():
    """The config is read for tagging on every migration-sheets run, but it
    holds RADIUS keys and SNMP users - and the snapshot is a file meant to be
    handed to a colleague. Only --extract-config, which exists to neutralize
    it, keeps the original text."""
    target = SwitchTarget("ers", "ers", Platform.ERS)
    audit = collect_switch(target, OfflineRunner("ers", FIXTURES), _cfg(),
                           Reads(config=True, macs=True, keep_config=False))
    assert audit.running_config == ""
    # ...and the tagging it was read for survived
    assert {p.port: p for p in audit.ports}["49"].tagging == "tagged"


def test_keeping_the_config_is_still_possible_for_the_extract():
    audit = _collect("ers")           # collect_switch(..., keep_config default)
    assert "radius server host" in audit.running_config


def test_ers_untag_pvid_only_is_a_trunk_with_a_native_vlan():
    """The common ERS trunk. Testing only for tagAll called it wholly untagged
    - one untagged VLAN on the sheet, and the rest silently wrong."""
    model = ers_config.parse_ers_config("""
vlan create 10,20,30 type port cist
vlan members 10 5
vlan members 20 5
vlan members 30 5
vlan ports 5 tagging untagPvidOnly
vlan ports 5 pvid 10
""")
    assert [b.render() for b in ers_config.port_bindings(model)["5"]] == [
        "10->? (u)", "20->? (t)", "30->? (t)"]


def test_ers_tag_pvid_only_is_the_inverse():
    model = ers_config.parse_ers_config("""
vlan create 10,20 type port cist
vlan members 10 5
vlan members 20 5
vlan ports 5 tagging tagPvidOnly
vlan ports 5 pvid 10
""")
    assert [b.render() for b in ers_config.port_bindings(model)["5"]] == [
        "10->? (t)", "20->? (u)"]


def test_ers_tag_all_pvid_carries_both_directions():
    model = ers_config.parse_ers_config("""
vlan create 10,20 type port cist
vlan members 10 5
vlan members 20 5
vlan ports 5 tagging tagAll
vlan ports 5 pvid 10
""")
    assert [b.render() for b in ers_config.port_bindings(model)["5"]] == [
        "10->? (t+u)", "20->? (t)"]


def test_ers_port_with_no_tagging_line_defaults_to_untagged():
    model = ers_config.parse_ers_config("""
vlan create 10 type port cist
vlan members 10 5
""")
    assert ers_config.port_bindings(model)["5"][0].tagging == UNTAGGED


def test_coverage_does_not_flag_spare_ports_at_all():
    """Severities feed the exit code. Most of a 48-port box being dark is
    normal - not an error, and not even worth an amber row."""

    audit = SwitchAudit(name="sw", host="h", platform=Platform.VOSS,
                        reachable=True)
    audit.ports = [PortState(port=f"1/{n}", oper_up=False) for n in range(1, 49)]
    for port in audit.ports[:12]:
        port.oper_up = True
        port.bindings = [VlanBinding(vlan=100, isid=10100, tagging=TAGGED)]
    table = build_coverage([audit])
    assert table.severities[0] == "ok"


def test_coverage_flags_an_up_port_with_no_vlan_data():
    """The hole that matters: a live port whose VLANs nothing could read. It
    reaches the cabling sheet looking complete and empty."""

    audit = SwitchAudit(name="sw", host="h", platform=Platform.VOSS,
                        reachable=True)
    audit.ports = [
        PortState(port="1/1", oper_up=True,
                  bindings=[VlanBinding(vlan=100, isid=10100, tagging=TAGGED)]),
        PortState(port="1/2", oper_up=True),        # up, and we know nothing
    ]
    table = build_coverage([audit])
    row = dict(zip(table.headers, table.rows[0], strict=True))
    assert row["Up ports missing VLANs"] == 1
    assert table.severities[0] == "warn"


def test_coverage_reads_a_snapshot_from_an_older_build():
    """Older snapshots carry the flat vlans/isids lists and no bindings.
    Counting bindings alone reported complete data as 0% and, because that
    tripped the error branch, made --from-snapshot exit 1."""

    audit = SwitchAudit(name="sw", host="h", platform=Platform.VOSS,
                        reachable=True)
    audit.ports = [PortState(port="1/1", oper_up=True, vlans=[100],
                             isids=[10100], tagging="untagged")]
    table = build_coverage([audit])
    row = dict(zip(table.headers, table.rows[0], strict=True))
    assert row["Ports with VLANs"] == 1
    assert row["VLAN coverage"] == "100%"
    assert row["Ports with I-SIDs"] == 1
    assert row["Ports with tagging"] == 1
    assert table.severities[0] == "ok"


def test_coverage_is_quiet_on_a_plain_audit_run():
    """A plain audit never reads the running-config, so tagging is empty by
    design. Amber on every switch for that would be pure noise."""
    target = SwitchTarget("voss", "voss", Platform.VOSS)
    audit = collect_switch(target, OfflineRunner("voss", FIXTURES), _cfg())
    table = build_coverage([audit])
    row = dict(zip(table.headers, table.rows[0], strict=True))
    assert row["Ports with tagging"] == 0        # no config was pulled
    assert row["Sources that did not"] == "-"
    assert table.severities[0] == "ok"


# --------------------------------------------------------------------------- #
# `vlan mlt <vid> <mlt id>`: an MLT's VLANs on a traditional (non-flex-UNI) BEB
# --------------------------------------------------------------------------- #

# A legacy VOSS LACP MLT, as the production VSP-8404 being migrated writes one:
# no `mlt <id> member` line (the members join from the port side), the VLANs on
# the MLT with `vlan mlt`, and `encapsulation dot1q` on the member PORT.
LEGACY_MLT_CONFIG = """\
mlt 203 enable name "a153"
vlan create 932 name "data" type port-mstprstp 0
vlan i-sid 932 200932
vlan create 933 name "voice" type port-mstprstp 0
vlan i-sid 933 2710933
vlan mlt 932 203
vlan mlt 933 203
interface GigabitEthernet 2/9
encapsulation dot1q
exit
interface GigabitEthernet 2/9
default-vlan-id 932
lacp key 203 aggregation enable timeout-time short
lacp enable
exit
"""


def test_vlan_mlt_is_the_only_place_a_legacy_mlts_vlans_are_written_down():
    """Unparsed until 2026-12-03. On a flex-UNI leaf an MLT's services are
    `c-vid`/`untagged-traffic` lines, which were read; on a traditional BEB
    they are `vlan mlt`, which was not, so such an MLT came out carrying no
    service at all unless its member ports happened to be listed in `vlan
    members` too. On the switch being migrated they all were - 20 statements
    out of 20 - which is why nothing failed and nobody noticed."""
    model = voss_config.parse_voss_config(LEGACY_MLT_CONFIG)
    assert model.mlt_vlans == {203: [932, 933]}
    bindings = voss_config.mlt_bindings(model)[203]
    assert [(b.vlan, b.isid) for b in bindings] == [(932, 200932), (933, 2710933)]


def test_a_legacy_mlts_members_come_from_the_lacp_keys():
    """An LACP MLT on this platform has no `member` line at all, so the ports
    whose `lacp key` names it are the only members there are."""
    model = voss_config.parse_voss_config(LEGACY_MLT_CONFIG)
    assert model.mlt_members == {}
    assert voss_config.mlt_member_ports(model, 203) == ["2/9"]


def test_an_mlts_tagging_comes_from_its_member_ports_not_from_the_mlt():
    """`encapsulation dot1q` is a PORT setting on this platform: the real
    VSP-8404 has it on the member ports and `mlt <id> encapsulation dot1q`
    nowhere. Deciding tagging from the MLT line called all 18 of its
    aggregations untagged - including two that carry two VLANs each, which
    cannot both be the untagged one."""
    model = voss_config.parse_voss_config(LEGACY_MLT_CONFIG)
    assert 203 not in model.mlt_dot1q          # the MLT line does not say it
    tagging = {b.vlan: b.tagging for b in voss_config.mlt_bindings(model)[203]}
    # 932 is the member port's default VLAN on a tagged port: tagged AND
    # untagged. 933 is only tagged.
    assert tagging == {932: BOTH, 933: TAGGED}


def test_without_member_ports_the_mlt_line_decides_the_tagging():
    """An MLT whose member ports are not in the config at all still has to get
    a tagging; `mlt <id> encapsulation dot1q` is what is left to read."""
    trunk = voss_config.parse_voss_config(
        'mlt 7 enable name "t"\nmlt 7 encapsulation dot1q\n'
        "vlan create 50\nvlan mlt 50 7\n")
    assert [b.tagging for b in voss_config.mlt_bindings(trunk)[7]] == [TAGGED]
    access = voss_config.parse_voss_config(
        'mlt 8 enable name "a"\nvlan create 60\nvlan mlt 60 8\n')
    assert [b.tagging for b in voss_config.mlt_bindings(access)[8]] == [UNTAGGED]


def test_vlan_mlt_is_not_read_as_a_vlan_members_operation():
    """`vlan members [add|remove] <vid> <ports>` and `vlan mlt <vid> <id>` both
    start `vlan m`. Matched in the wrong order, 'mlt' lands where the operation
    keyword goes and the MLT id is expanded as a port list."""
    model = voss_config.parse_voss_config(
        "vlan create 70\nvlan mlt 70 9\nvlan members 70 1/1-1/2 portmember\n")
    assert model.mlt_vlans == {9: [70]}
    assert model.vlan_members == {70: ["1/1", "1/2"]}
