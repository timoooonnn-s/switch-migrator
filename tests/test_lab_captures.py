"""The 9.4 GNS3 lab captures of 2026-11-28 (tests/fixtures/voss_94_lab3).

Each test pins one thing the lab showed - where it settled a question the
parsers had answered from 8.x behaviour or from documentation."""

import shutil
from pathlib import Path

from fabric_weft import parse_port_auto_sense, parse_vlans

from captures import capture_set, needs
from switch_migrator import cabling_sheet, config_check, preflight, verify
from switch_migrator.collectors.switch import Reads, collect_switch, full_vlan_name
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import FabricState, Platform, PortState, SwitchAudit
from switch_migrator.parsers import voss_config, voss_parsers
from switch_migrator.workflow.report import ReportOptions, build_report

LAB = Path(__file__).parent / "fixtures" / "voss_94_lab3"
pytestmark = needs("voss_94_lab3")


def _read(name: str) -> str:
    return (LAB / name).read_text()


def _auto_sense(name: str) -> dict[str, str]:
    """{port: STATE} for the ports auto-sense is ON for - what the collector
    keeps (`collectors/switch.py:_read_auto_sense`) out of fabric-weft's
    per-port records."""
    result = parse_port_auto_sense(_read(name))
    assert result.complete, [s.reason for s in result.skipped]
    return {row.port: row.state for row in result if row.enabled}


def test_9x_cuts_a_long_vlan_name_with_a_tilde() -> None:
    """VLAN NAME does not spill into I-SID NAME on 9.4: it is cut at 31
    characters and marked '~'. The I-SID name next to it stays whole."""
    vlans = {v.vlan_id: v for v in voss_parsers.parse_vlan_isid(_read("show_vlan_i_sid.txt"))}
    assert vlans[77].name == "dc1-servers-production-backend-~"
    assert vlans[77].isid == 20077
    assert vlans[77].isid_name == "ISID-20077"
    assert vlans[4048].isid_name == "Onboarding I-SID"


def test_the_whole_vlan_name_wins_only_when_it_continues_the_cut_one() -> None:
    cut = "dc1-servers-production-backend-~"
    assert full_vlan_name(cut, "dc1-servers-production-backend-vlan-xxxx") == \
        "dc1-servers-production-backend-vlan-xxxx"
    assert full_vlan_name(cut, "something-else") == cut
    assert full_vlan_name("servers", "servers-old") == "servers"
    assert full_vlan_name("", "servers") == "servers"


def test_9x_lets_a_long_host_name_run_into_the_next_column() -> None:
    """HOST_NAME is not cut on 9.4: a 33-character sysname pushes ISID NAME one
    space to the right. Cut at the header it named a BEB that does not exist."""
    long_name = "gx-11-s72-p1-core-distribution-01"
    for capture in ("show_isis_spbm_i_sid_all.txt", "fe-02_show_isis_spbm_i_sid_all.txt"):
        rows = voss_parsers.parse_isis_spbm_isid(_read(capture))
        hosts = {r["host"] for r in rows}
        assert long_name in hosts
        assert all(h in {long_name, "fe-02", "fe-03", "fe-04"} for h in hosts)


def test_a_c_vid_port_range_in_show_i_sid() -> None:
    isids = voss_parsers.parse_isid_local(_read("show_i_sid.txt"))
    assert isids[30100] == {"cvids": {102}, "name": "ISID-30100"}
    assert isids[15999999]["name"] == "Onboarding I-SID"


def test_a_factory_default_switch_has_auto_sense_on_every_port() -> None:
    """Read by fabric-weft now (decision 0019). The 26 matters: this capture
    has a blank line after every twelfth row, and a parser that treats it as
    the end of the table reports 12 ports with nothing skipped - which reads
    as 'auto-sense is off on 1/13-1/26' and lets a paste go ahead."""
    states = _auto_sense("factory_show_interfaces_gigabitethernet_auto_sense.txt")
    assert len(states) == 26
    assert set(states.values()) == {"DOWN"}
    running = _read("factory_show_running_config.txt")
    assert running.count("auto-sense enable") >= 26


def test_preflight_judges_what_auto_sense_did_to_a_port() -> None:
    audit = SwitchAudit("leaf-a", "leaf-a", Platform.VOSS, reachable=True,
                        ports=[PortState(f"1/{n}", oper_up=False) for n in range(1, 4)])
    audit.auto_sense = {"1/1": "DOWN", "1/2": "NNI", "1/3": "UNI"}
    generated = "".join(f"interface GigabitEthernet 1/{n}\nflex-uni enable\nexit\n"
                        for n in range(1, 4))
    found = {f.where: f.level for f in preflight.check("leaf-a", generated, audit).findings}
    assert found == {"1/2": preflight.ERROR, "1/3": preflight.WARN}


# --- round 2 ------------------------------------------------------------------

def test_the_second_paste_takes_completely() -> None:
    """The regenerated config on a fresh 9.4 node: nothing refused, nothing
    missing. `mlt 401 encapsulation dot1q` is not printed for the LACP MLT
    without members - round 3's `show mlt` shows such an MLT's DOT1Q enabled
    while its config does not print it - so it is not reported either."""
    result = config_check.check("lab-a", _read("paste_test_lab_a_v2.cfg"),
                                _read("r2_after_paste_show_running_config.txt"))
    assert result.missing == []
    log = _read("r2_paste_log_lab_a.txt")
    assert "Error" not in log
    assert "% Invalid" not in log


def test_show_vlan_basic_cuts_a_name_even_shorter() -> None:
    """15 characters and '~' - shorter than show vlan i-sid's 31, so it never
    replaces that one; only the running-config has the name whole."""
    names = {v.vlan_id: v.name
             for v in parse_vlans(_read("r2_show_vlan_basic.txt"))}
    assert names[77] == "dc1-servers-pro~"
    assert full_vlan_name("dc1-servers-production-backend-~", names[77]) == \
        "dc1-servers-production-backend-~"


def test_a_cut_vlan_name_is_completed_from_the_running_config(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    shutil.copytree(Path(__file__).parent / "fixtures" / "voss", raw / "leaf")
    (raw / "leaf" / "show_vlan_i_sid.txt").write_text(_read("show_vlan_i_sid.txt"))
    (raw / "leaf" / "show_running_config.txt").write_text(
        'vlan create 77 name "dc1-servers-production-backend-vlan-xxxx" '
        'type port-mstprstp 0\n')
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("leaf", "leaf", Platform.VOSS),
                           OfflineRunner("leaf", raw), cfg, Reads(config=True))
    names = {v.vlan_id: v.name for v in audit.vlans}
    assert names[77] == "dc1-servers-production-backend-vlan-xxxx"
    assert names[40] == "servers"


def test_mlt_endpoints_are_not_in_the_per_port_isid_table() -> None:
    """`show interfaces gigabitEthernet i-sid` lists port endpoints only: '4 out
    of 6' - the two `c-vid 2200 mlt N` endpoints are not there. Untagged and a
    c-vid of two different I-SIDs on one port (1/20) are fine."""
    rows = voss_parsers.parse_port_isid(
        _read("r2_after_paste_show_interfaces_gigabitethernet_i_sid.txt"))
    assert sorted((r["port"], r["isid"], r["vlan"]) for r in rows) == [
        ("1/18", 2500695, 695), ("1/19", 2500695, None), ("1/20", 2500695, None),
        ("1/20", 2510735, 735)]


def test_auto_sense_can_also_be_off_everywhere() -> None:
    """A node of the second round reported every port Disable/OFF - not
    the factory default of the first. Nothing is then judged."""
    assert _auto_sense(
        "r2_node-a_show_interfaces_gigabitethernet_auto_sense.txt") == {}


# --- round 3 ------------------------------------------------------------------

R3_NODE_A = """\
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
"""


def test_an_lacp_mlts_tagging_is_set_but_not_printed() -> None:
    """`show mlt` shows MLT 403 with DOT1Q enabled; its running-config does
    not print `mlt 403 encapsulation dot1q`. So the config check takes the
    line as in effect, and finds the whole block on the switch."""
    lines = _read("r3_node-a_show_mlt_lacp_no_partner.txt").splitlines()
    header = next(i for i, line in enumerate(lines) if "DOT1Q" in line)
    encap_row = next(line for line in lines[header:] if line.startswith("403"))
    assert encap_row.split()[2] == "enable"                     # the DOT1Q column
    running = _read("r3_node-a_show_running_config.txt")
    assert "mlt 403 encapsulation dot1q" not in running
    assert config_check.check("node-a", R3_NODE_A, running).missing == []


def test_lacp_is_off_globally_on_a_fresh_node() -> None:
    """Without `lacp enable` in global config no port runs LACP: MLT 403 had a
    partner and stayed 'enable down', with no members."""
    mlts = {m.mlt_id: m for m in voss_parsers.parse_mlt(
        _read("r3_node-a_show_mlt_lacp_no_partner.txt"))}
    assert mlts[403].members == []
    running = config_check.statements(_read("r3_node-a_show_running_config.txt"))
    assert "lacp enable" not in running[""]
    assert "lacp enable" in running["interface gigabitethernet 1/3"]


def test_every_port_of_a_fresh_node_starts_in_auto_sense() -> None:
    states = _auto_sense("r3_fresh_show_interfaces_gigabitethernet_auto_sense.txt")
    assert set(states.values()) == {"DOWN"}
    assert len(states) >= 12           # the capture stops at the pager


# --- the I-SID FDB (flex-UNI MACs) --------------------------------------------

def test_the_isid_fdb_keeps_only_macs_learned_on_this_switchs_ports() -> None:
    """LOCAL rows on a port or an MLT; NON-LOCAL (learned over the fabric),
    IST_PEER (the vIST peer's leg) and the switch's own 'self' MACs are not
    on a port of this switch."""
    table = voss_parsers.parse_isid_mac_table(
        (capture_set("voss_94_doc") / "show_i_sid_mac_address_entry.txt").read_text())
    assert table == {"1/2": [("00:50:79:66:68:01", None)],
                     "mlt:403": [("00:50:79:66:68:03", None)]}
    assert voss_parsers.parse_isid_mac_table(_read("show_i_sid_mac_address_entry.txt")) == {}


def test_a_flex_uni_mac_reaches_the_port_and_passes_verification(tmp_path: Path) -> None:
    """Every port the new-switch config writes is flex-UNI, whose MACs are not
    in the VLAN FDB. Read from the I-SID FDB, the server's MAC is on its new
    port and the link verifies - without it, every row was 'no MAC yet'."""
    raw = tmp_path / "raw"
    shutil.copytree(capture_set("voss_94"), raw / "leaf-a")
    shutil.copy(capture_set("voss_94_doc") / "show_i_sid_mac_address_entry.txt",
                raw / "leaf-a" / "show_i_sid_mac_address_entry.txt")
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("leaf-a", "leaf-a", Platform.VOSS),
                           OfflineRunner("leaf-a", raw), cfg, Reads(macs=True))
    ports = {p.port: p for p in audit.ports}
    assert ports["1/2"].macs == ["00:50:79:66:68:01"]
    assert "00:50:79:66:68:02" not in ports["1/1"].macs      # NON-LOCAL

    sheet = tmp_path / "cabling.csv"
    sheet.write_text("Old switch,Old port,NEW switch,NEW port,MAC addresses\n"
                     "ers-1,7,leaf-a,1/2,00:50:79:66:68:01\n")
    verdict = verify.verify(cabling_sheet.load(sheet), [audit]).verdicts[0]
    assert verdict.result == verify.PASS


def test_mlt_services_come_from_show_i_sid() -> None:
    """`c-vid 2200 mlt 401` and `mlt 402` print as 'c2200:401-402' (9.4 lab);
    the per-port table does not list them at all."""
    endpoints = voss_parsers.parse_isid_mlt_endpoints(_read("after_paste_show_i_sid.txt"))
    assert endpoints == {401: {2502200}, 402: {2502200}}
    eight = (capture_set("voss") / "show_i_sid.txt").read_text()
    assert voss_parsers.parse_isid_mlt_endpoints(eight) == {2: {10100, 10200}}


def test_an_mlt_member_port_verifies_by_its_mlts_isid(tmp_path: Path) -> None:
    """A member of a flex-UNI MLT has no I-SID of its own on the switch; its
    services are the MLT's. Read from `show i-sid`, they count - and survive
    the report step that rebuilds I-SIDs from bindings."""
    raw = tmp_path / "raw"
    shutil.copytree(capture_set("voss_94"), raw / "leaf-a")
    shutil.copy(LAB / "after_paste_show_i_sid.txt", raw / "leaf-a" / "show_i_sid.txt")
    (raw / "leaf-a" / "show_mlt.txt").write_text(
        (raw / "leaf-a" / "show_mlt.txt").read_text().replace(
            "10    6153    lacp-to-peer", "401   6153    lacp-to-peer"))
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("leaf-a", "leaf-a", Platform.VOSS),
                           OfflineRunner("leaf-a", raw), cfg, Reads(macs=True))
    sheet = tmp_path / "cabling.csv"
    sheet.write_text("Old switch,Old port,NEW switch,NEW port,Port VLANs,Port I-SIDs\n"
                     "ers-1,7,leaf-a,1/6,2200,2502200\n")
    report = build_report([audit], FabricState(), cfg,
                          ReportOptions(verify_sheet=cabling_sheet.load(sheet)))
    assert report.verify is not None
    verdict = report.verify.verdicts[0]
    assert verdict.isids_found == [2502200]
    assert "every expected I-SID" in verdict.why


# ---- round 4 (2026-11-29) ----

def test_a_generated_lacp_flex_uni_mlt_with_a_c_vid_comes_up() -> None:
    """R4-2: the MLT exactly as the generator writes it (LACP, flex-UNI, a
    c-vid on the MLT) formed with both members against an LACP partner."""
    out = _read("r4_node-a_show_mlt_lacp_flex_uni_up.txt")
    (mlt,) = voss_parsers.parse_mlt(out)
    assert (mlt.mlt_id, mlt.members, mlt.current) == (403, ["1/3", "1/4"], "norm")
    assert mlt.in_datapath is True
    assert voss_parsers.parse_mlt_lacp(out) == {403: True}
    model = voss_config.parse_voss_config(_read("r4_node-a_show_running_config.txt"))
    assert [(b.vlan, b.isid, b.tagging) for b in voss_config.mlt_bindings(model)[403]] \
        == [(100, 30200, "t")]
    # its tagging is set (ENCAP DOT1Q enable) but, as in round 3, not printed
    assert "mlt 403 encapsulation" not in _read("r4_node-a_show_running_config.txt")


def test_an_access_port_prints_no_default_vlan_id_and_is_untagged() -> None:
    """R4-3: 1/6 is in VLAN 50 without `encapsulation dot1q`; the running-
    config prints no `default-vlan-id` for it (the switch reports 50). 1/5 is
    a trunk with `untag-port-default-vlan enable`, printed as such."""
    model = voss_config.parse_voss_config(_read("r4_node-a_show_running_config.txt"))
    assert "1/6" not in model.port_default_vlan
    assert model.port_untag_default == {"1/5"}
    bindings = voss_config.port_bindings(model)
    assert [(b.vlan, b.tagging) for b in bindings["1/6"]] == [(50, "u")]
    assert [(b.vlan, b.tagging) for b in bindings["1/5"]] == [(50, "u")]
    # auto-sense off leaves every port out of VLAN 1
    assert model.vlan_members[1] == []


def test_an_untagged_flex_uni_port_has_no_vlan_in_the_port_isid_table() -> None:
    rows = voss_parsers.parse_port_isid(
        _read("r4_node-a_show_interfaces_gigabitethernet_i_sid_untag.txt"))
    assert rows == [{"port": "1/2", "isid": 30100, "vlan": None}]


def test_an_empty_isid_fdb_reads_as_empty() -> None:
    assert voss_parsers.parse_isid_mac_table(
        _read("r4_node-a_show_i_sid_mac_address_entry_empty.txt")) == {}


# ---- round 5 (2026-11-29) ----

def test_the_real_isid_fdb_header_is_the_one_the_parser_was_built_on() -> None:
    """R5-1: the first real `show i-sid mac-address-entry` with a row. Its
    header is the doc-derived fixture's, character for character; the row is
    a MAC behind the fabric (NON-LOCAL), so it is not this switch's port."""
    real = _read("r5_node-a_show_i_sid_mac_address_entry_remote.txt")
    doc = (LAB.parent / "voss_94_doc" / "show_i_sid_mac_address_entry.txt").read_text()

    def header(text: str) -> str:
        return next(line for line in text.splitlines() if line.startswith("I-SID"))

    assert header(real) == header(doc)
    assert "NON-LOCAL" in real
    assert voss_parsers.parse_isid_mac_table(real) == {}


def test_a_trunk_reports_its_default_vlan_and_its_other_vlans() -> None:
    """R5-2: node-b 1/5, default VLAN 51, member of 50 and 51, tagged."""
    out = _read("r5_node-b_show_interfaces_gigabitethernet_vlan.txt")
    row = next(line.split() for line in out.splitlines() if line.startswith("1/5"))
    assert row[:6] == ["1/5", "enable", "false", "false", "51", "50,51"]
    assert row[7] == "disable"          # UNTAG DEFVLAN: off by default
