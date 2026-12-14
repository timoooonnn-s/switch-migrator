"""Migration-day deliverables: port info sheet, cabling sheet, commands."""

import io
import shutil
import tempfile
from pathlib import Path

import pytest
from rich.console import Console

from captures import capture_set
from mlt_reads import mlts_by_id, mlts_from
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import (
    UNTAGGED,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
)
from switch_migrator.parsers.common import normalize_mac, parse_mac_table, port_sort_key
from switch_migrator.plan import Layout, make_plan
from switch_migrator.report import console as console_report
from switch_migrator.report.migration import (
    PORT_PLACEHOLDER,
    assign_port_uids,
    build_cabling,
    build_commands,
    build_engineering,
    id_ranges,
)
from switch_migrator.report.tables import Table

FIXTURES = Path(__file__).parent / "fixtures"

# real VOSS 'show interfaces gigabitEthernet fdb-entry' output ("Port Fdb"):
# VOSS has NO 'show mac-address-table'.
VOSS_MACS = """\
====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT
ID   STATUS     ADDRESS            INTERFACE  REMOTE
----------------------------------------------------------------------------------------------------
695  learned    00:11:22:00:00:01  Port-1/7      false
695  learned    00:11:22:00:00:02  Port-1/7      false
174  learned    00:11:22:00:00:04  MLT035.s.1/2/23/24 true

c: customer vid   u: untagged-traffic

3 out of 7 entries in all fdb(s) displayed.
"""

# real ERS/BOSS 'show mac-address-table': MAC first, source is 'Port:48'
ERS_MACS = """\
Mac Address Table Aging Time: 300
Number of addresses: 1655

   MAC Address    Vid   Type       Source
----------------- ---- ------- --------------
0011.2200.0011       735 Dynamic Port:7
0011.2200.0012       735 Dynamic Port:8
0011.2200.0013       174 Dynamic Trunk:1
"""


# --------------------------- parsers ---------------------------------------

ACCESS_VLAN = 695         # the untagged VLAN the fixtures put on access ports
FIXTURE_MLT_ID = 35       # the old aggregation's MLT 35 (1/1,1/2,1/23,1/24)
MLT_35_VLANS = 34         # VLANs MLT 35 carries in the prod capture


def test_normalize_mac_forms():
    assert normalize_mac("00:11:22:33:44:55") == "00:11:22:33:44:55"
    assert normalize_mac("0011.2233.4455") == "00:11:22:33:44:55"
    assert normalize_mac("00-11-22-33-44-55") == "00:11:22:33:44:55"


def test_parse_mac_table_voss_port_prefix_and_mlt():
    t = parse_mac_table(VOSS_MACS)
    # 'Port-1/7' must be attributed to port 1/7, not dropped
    assert [m for m, _ in t["1/7"]] == ["00:11:22:00:00:01", "00:11:22:00:00:02"]
    assert t["1/7"][0][1] == ACCESS_VLAN                      # VLAN column picked up
    assert [m for m, _ in t["name:MLT035.s.1/2/23/24"]] == ["00:11:22:00:00:04"]
    # the footer line carries no MAC and must not create an entry
    assert all(not k.startswith("2 ") for k in t)


def test_parse_mac_table_ers_bare_ports_and_trunk():
    t = parse_mac_table(ERS_MACS)
    assert [m for m, _ in t["7"]] == ["00:11:22:00:00:11"]
    assert [m for m, _ in t["8"]] == ["00:11:22:00:00:12"]
    assert "mlt:1" in t                                # 'Trunk 1'


def test_parse_mac_table_keeps_the_stack_unit(fixture):
    """Real capture, ERS 5952GTS on 7.9.4: a stack prints the source as
    'Unit:1 Port:11' - and, where the number is padded, 'Unit:1 Port: 2'.

    Reading the Port half alone keyed both units' port 11 as '11', which is no
    port of a stack, so every access-port MAC was filed where nothing looks.
    Only the 'Trunk:3' rows survived, which is why the box came out with MACs
    on its two uplinks and on nothing else - and on a migration that is the
    before side of the MAC baseline reading empty for every server.
    """
    t = parse_mac_table(fixture("ers_794_stack", "show_mac_address_table.txt"))
    assert "11" not in t                                  # no bare keys left
    assert "2" not in t
    assert [m for m, _ in t["1/11"]] == ["00:10:db:be:58:a7"]
    assert len(t["1/2"]) == 2                            # 'Port: 2', padded
    assert "2/1" in t                                     # both units are read
    assert "1/47" in t
    assert "mlt:3" in t                                   # 'Trunk:3' still works
    assert sum(len(v) for v in t.values()) == ERS_STACK_MACS


ERS_STACK_MACS = 143        # 'Number of addresses: 145' less the two 'Self' rows


def test_the_lacp_table_is_found_despite_its_two_line_header(fixture):
    # real VOSS header spans two lines ('... LACP LACP' then 'MLTID IFINDEX ...')
    lacp = {mlt.mlt_id: mlt.lacp for mlt in mlts_from(fixture("voss", "show_mlt.txt"))}
    assert lacp, "LACP table must be found despite the two-line header"
    assert set(lacp.values()) <= {True, False}


# --------------------------- sheets ----------------------------------------

def _audit_with_ports() -> SwitchAudit:
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS,
                    reachable=True)
    a.ports = [
        PortState(port="1/1", media="10GbSR", admin_up=True, oper_up=True,
                  lldp_neighbor="srv-a", macs=["00:11:22:00:00:01"], mac_total=1,
                  vlans=[695], isids=[2500695], tagging="untagged",
                  bindings=[VlanBinding(vlan=695, isid=2500695, tagging=UNTAGGED,
                                        source="running-config")]),
        PortState(port="1/2", media="10GbSR", admin_up=True, oper_up=False),
        PortState(port="1/48", media="10GbSR", admin_up=True, oper_up=True,
                  lldp_neighbor="core-01", is_uplink=True, mlt_id=1,
                  mlt_name="uplink", lacp=True),
    ]
    return a


def test_uids_are_sequential_and_stable():
    a, b = _audit_with_ports(), _audit_with_ports()
    b.name = "aaa-00"
    assign_port_uids([a, b])
    # sorted by switch name: aaa-00 first
    assert [p.uid for p in b.ports] == ["P0001", "P0002", "P0003"]
    assert [p.uid for p in a.ports] == ["P0004", "P0005", "P0006"]


def test_the_engineering_tab_carries_what_the_link_needs():
    a = _audit_with_ports()
    assign_port_uids([a])
    t = build_engineering([a])
    hdr = t.headers
    row = t.rows[0]
    assert row[hdr.index("Port ID")] == "P0001"
    assert row[hdr.index("End device")] == "srv-a"
    assert row[hdr.index("Neighbor (LLDP)")] == "srv-a"
    assert row[hdr.index("MAC addresses")] == "00:11:22:00:00:01"
    # one cell for VLANs, I-SIDs and tagging - nothing said twice
    assert row[hdr.index("VLAN -> I-SID")] == "695->2500695 (u)"
    assert row[hdr.index("Media")] == "10GbSR"
    for gone in ("Untagged VLAN", "Tagging", "Port VLANs", "NEW VLAN", "NEW MLT name",
                 "Port name", "VLAN source", "Transceiver"):
        assert gone not in hdr, gone
    uplink = t.rows[1]
    assert uplink[hdr.index("LACP")] == "yes"
    assert uplink[hdr.index("Old MLT ID")] == 1


def test_cabling_sheet_only_connected_ports_with_blank_new_columns():
    a = _audit_with_ports()
    assign_port_uids([a])
    t = build_engineering([a])
    # 1/2 is down with no neighbor/MAC -> not something to re-patch
    assert len(t.rows) == len(a.ports) - 1
    assert len(build_cabling([a]).rows) == len(t.rows)     # the same rows
    hdr = t.headers
    first = t.rows[0]
    assert first[hdr.index("VLAN -> I-SID")] == f"{ACCESS_VLAN}->2500695 (u)"
    assert first[hdr.index("Rack (old)")] == ""        # filled in by hand
    assert first[hdr.index("Type")] == "access"
    assert first[hdr.index("Port ID")] == "P0001"
    assert first[hdr.index("Old switch")] == "old-01"
    assert first[hdr.index("Old port")] == "1/1"
    # the technician fills these in
    assert first[hdr.index("NEW switch")] == ""
    assert first[hdr.index("NEW port")] == ""
    assert t.rows[1][hdr.index("Type")] == "uplink"


def test_mac_cap_shows_overflow_count():
    a = _audit_with_ports()
    a.ports[0].macs = [f"00:11:22:00:00:{i:02x}" for i in range(10)]
    a.ports[0].mac_total = 37
    assign_port_uids([a])
    cell = build_engineering([a]).rows[0][build_engineering([a]).headers
                                          .index("MAC addresses")]
    assert cell.endswith("(+27 more)")


def test_commands_reference_new_switch_and_expected_macs():
    a = _audit_with_ports()
    assign_port_uids([a])
    text = build_commands([a], new_switch="new-01")
    assert "new-01" in text
    assert "show interfaces gigabitEthernet fdb-entry <NEW-PORT>" in text
    assert "P0001" in text
    assert "00:11:22:00:00:01" in text
    assert "was old-01 1/1" in text


# --------------------------- end to end ------------------------------------

def test_collector_attributes_macs_and_lacp_from_real_capture(tmp_path):
    dev = tmp_path / "gx-11-s72-p1"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    (dev / "show_interfaces_gigabitethernet_fdb_entry.txt").write_text(VOSS_MACS)

    cfg = Config(dvr_controllers=[], core_switch_patterns=["gx-11-s74-*"],
                 isid_offsets=[2500000], isid_explicit={}, excluded_vlans=set(),
                 ssh=SshSettings())
    # MAC/optic collection is opt-in (pull_macs) so plain audits stay fast
    audit = collect_switch(
        SwitchTarget("gx-11-s72-p1", "gx-11-s72-p1", Platform.VOSS),
        OfflineRunner("gx-11-s72-p1", tmp_path), cfg, Reads(macs=True))
    by_port = {p.port: p for p in audit.ports}
    # port MACs land on the right port ('Port-1/7')
    assert by_port["1/7"].macs == ["00:11:22:00:00:01", "00:11:22:00:00:02"]
    # the MLT-35 MAC fans out to its member ports
    assert "00:11:22:00:00:04" in by_port["1/1"].macs
    # LACP comes from the show mlt LACP table (MLT 196 is enabled there)
    assert by_port["1/10"].lacp is True
    assert by_port["1/1"].lacp is False        # MLT 35: LACP disabled


def test_macs_not_collected_unless_requested(tmp_path):
    # a plain audit must not send 'show mac-address-table' (it can be a large
    # output on a busy switch) - the MLT/VLAN/LACP derivations still happen
    dev = tmp_path / "gx-11-s72-p1"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    (dev / "show_interfaces_gigabitethernet_fdb_entry.txt").write_text(VOSS_MACS)

    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(
        SwitchTarget("gx-11-s72-p1", "gx-11-s72-p1", Platform.VOSS),
        OfflineRunner("gx-11-s72-p1", tmp_path), cfg)          # pull_macs=False
    by_port = {p.port: p for p in audit.ports}
    assert by_port["1/7"].macs == []
    # the free derivations are still there
    assert by_port["1/1"].mlt_id == FIXTURE_MLT_ID
    assert by_port["1/1"].lacp is False


def test_fdb_per_port_fallback_when_bare_form_rejected(tmp_path):
    # some releases insist on a port argument. The bare command then fails and
    # the collector must fall back to asking each UP port individually.
    dev = tmp_path / "sw"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    invalid = "                     ^\n% Invalid input detected at '^' marker.\n"
    (dev / "show_interfaces_gigabitethernet_fdb_entry.txt").write_text(invalid)
    # per-port captures for two of the up ports (1/7 and 1/10)
    (dev / "show_interfaces_gigabitethernet_fdb_entry_1_7.txt").write_text(
        "VLAN ID   STATUS     ADDRESS            INTERFACE  REMOTE\n"
        "695  learned    00:11:22:00:00:aa  Port-1/7      false\n")
    (dev / "show_interfaces_gigabitethernet_fdb_entry_1_10.txt").write_text(
        "VLAN ID   STATUS     ADDRESS            INTERFACE  REMOTE\n"
        "735  learned    00:11:22:00:00:bb  Port-1/10     false\n")

    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("sw", "sw", Platform.VOSS),
                           OfflineRunner("sw", tmp_path), cfg, Reads(macs=True))
    by_port = {p.port: p for p in audit.ports}
    assert by_port["1/7"].macs == ["00:11:22:00:00:aa"]
    assert by_port["1/10"].macs == ["00:11:22:00:00:bb"]
    # the failed bare attempt and the missing per-port captures stay quiet
    assert not [w for w in audit.warnings if "fdb-entry" in w]


def test_mlt_vlans_parsed_from_show_mlt_incl_continuation(fixture):
    # the VLAN IDS column of the Mlt Info table, incl. lines that wrap: MLT 2
    # of this capture carries 14 VLANs and the last two are on a line of their
    # own. An MLT that reaches the sheet short of VLANs is recreated short.
    mlts = mlts_by_id(fixture("voss", "show_mlt.txt"))
    assert mlts[2].vlans == [100, 200, 300, 2200, 2201, 2230, 2232, 2233,
                             2246, 2261, 2262, 2266, 2600, 2601]
    assert mlts[2].members == ["1/1", "1/2"]


def test_cabling_sheet_carries_mlt_and_port_vlans(tmp_path):
    dev = tmp_path / "sw"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    (dev / "show_interfaces_gigabitethernet_fdb_entry.txt").write_text(VOSS_MACS)
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("sw", "sw", Platform.VOSS),
                           OfflineRunner("sw", tmp_path), cfg, Reads(macs=True))
    assign_port_uids([audit])
    t = build_engineering([audit])
    hdr = t.headers
    # 1/1 is a member of MLT 35, which carries 34 VLANs on this box: the row
    # shows the MLT's services - what the new MLT gets in its config
    row = next(r for r in t.rows if r[hdr.index("Old port")] == "1/1")
    assert row[hdr.index("Old MLT ID")] == FIXTURE_MLT_ID
    pairs = row[hdr.index("VLAN -> I-SID")].split(", ")
    assert any(p.startswith("174->") for p in pairs)
    assert len(pairs) == MLT_35_VLANS
    # a row with no MLT leaves the MLT cell blank rather than inventing data
    non_mlt = [r for r in t.rows if r[hdr.index("Old MLT ID")] == ""]
    assert all(r[hdr.index("LACP")] == "" for r in non_mlt)


def test_real_optics_columns_drop_the_ddm_flag():
    # real 'show pluggable-optical-modules basic':
    #   PORT NUM | TYPE | DDM SUPPORTED | VENDOR NAME | PART NUMBER | SKU
    # the TRUE/FALSE DDM flag must not end up in the transceiver text
    tmp = Path(tempfile.mkdtemp())
    dev = tmp / "sw"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    (dev / "show_pluggable_optical_modules_basic.txt").write_text(
        "PORT                  DDM\n"
        "NUM    TYPE           SUPPORTED          VENDOR NAME        PART NUMBER\n"
        "-----------------------------------------------------------------------\n"
        "1/7    10GbSR         TRUE               Extreme            10301\n")
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("sw", "sw", Platform.VOSS),
                           OfflineRunner("sw", tmp), cfg, Reads(macs=True))
    t = {p.port: p.transceiver for p in audit.ports}
    assert t["1/7"] == "10GbSR Extreme 10301"
    assert "TRUE" not in t["1/7"]


def test_fdb_mlt_name_fans_out_to_member_ports(tmp_path):
    # real VOSS fdb prints the MLT's NAME in the INTERFACE column; it must be
    # resolved against the known MLTs, not filed under a bogus port
    dev = tmp_path / "sw"
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", dev)
    (dev / "show_interfaces_gigabitethernet_fdb_entry.txt").write_text(VOSS_MACS)
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("sw", "sw", Platform.VOSS),
                           OfflineRunner("sw", tmp_path), cfg, Reads(macs=True))
    by_port = {p.port: p for p in audit.ports}
    # MLT035 members are 1/1,1/2,1/23,1/24 - all get the MLT-learned MAC
    for member in ("1/1", "1/2", "1/23", "1/24"):
        assert "00:11:22:00:00:04" in by_port[member].macs, member
    # and nothing was filed under the VLAN id as if it were a port
    assert "31" not in by_port
    assert "174" not in by_port


def test_cabling_sheet_has_new_mlt_placeholders():
    a = _audit_with_ports()
    assign_port_uids([a])
    for t, columns in ((build_cabling([a]), ("NEW switch", "NEW port")),
                       (build_engineering([a]), ("NEW MLT ID",))):
        hdr = t.headers
        for col in columns:
            assert col in hdr, col
            assert all(r[hdr.index(col)] == "" for r in t.rows), f"{col} must be blank"


def test_per_location_cabling_sheets_stay_out_of_the_console():
    """--split-by-location titles the sheets 'Cabling <group>'; without -v the
    21-column fill-in sheets must not be dumped to the terminal."""



    t = Table("Cabling Frankfurt", ["A"])
    t.add(["x"])
    buf = io.StringIO()
    console_report.render([t], Console(file=buf, width=100), verbose=False)
    assert buf.getvalue() == ""            # file-only without -v
    buf = io.StringIO()
    console_report.render([t], Console(file=buf, width=100), verbose=True)
    assert "x" in buf.getvalue()           # -v shows it


def test_ports_are_in_faceplate_order_not_text_order():

    assert sorted(["1/10", "1/2", "2/1", "1/1/2", "1/1"], key=port_sort_key) == \
        ["1/1", "1/1/2", "1/2", "1/10", "2/1"]
    assert sorted(["10", "2", "1"], key=port_sort_key) == ["1", "2", "10"]

    ports = [PortState(port=p, oper_up=True, usage="IN USE") for p in ("1/10", "1/2", "1/1")]
    audit = SwitchAudit(name="sw", host="sw", platform=Platform.VOSS,
                        reachable=True, ports=ports)
    assign_port_uids([audit])
    assert {p.port: p.uid for p in ports} == {"1/1": "P0001", "1/2": "P0002",
                                              "1/10": "P0003"}
    for table in (build_cabling([audit]), build_engineering([audit])):
        column = table.headers.index("Old port")
        assert [row[column] for row in table.rows] == ["1/1", "1/2", "1/10"]


@pytest.mark.parametrize(("platform", "fixture", "port", "name"), [
    (Platform.ERS, "ers", "49", "uplink-a"),
    (Platform.VOSS, "voss", "1/1", "core-s74-w5"),
])
def test_the_configured_port_name_reaches_the_sheets(tmp_path, platform, fixture,
                                                     port, name):

    shutil.copytree(FIXTURES / fixture, tmp_path / "sw")
    if platform is Platform.VOSS:
        # the fixture names 2/1, which its port table does not list: move the
        # name onto a port both know
        config = tmp_path / "sw" / "show_running_config.txt"
        config.write_text(config.read_text().replace(
            "interface GigabitEthernet 2/1", "interface GigabitEthernet 1/1"))
    cfg = Config(dvr_controllers=[], core_switch_patterns=[], isid_offsets=[],
                 isid_explicit={}, excluded_vlans=set(), ssh=SshSettings())
    audit = collect_switch(SwitchTarget("sw", "sw", platform),
                           OfflineRunner("sw", tmp_path), cfg, Reads(config=True))
    assert {p.port: p.name for p in audit.ports}.get(port) == name
    cabling = build_cabling([audit])
    row = next(r for r in cabling.rows if r[cabling.headers.index("Old port")] == port)
    # the installer's End device carries the name someone gave the port
    assert name in row[cabling.headers.index("End device")]


# --- the installer's tab and the engineer's -----------------------------------

def _rack_walk() -> SwitchAudit:
    """One old switch as the installer meets it: a live server, a dead port, a
    degraded LAG leg, the uplink - not in that order on the faceplate."""
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS, reachable=True)
    a.ports = [
        PortState(port="1/3", oper_up=False, usage="IN USE - degraded", mlt_id=5),
        PortState(port="1/48", oper_up=True, is_uplink=True, usage="IN USE"),
        PortState(port="1/1", oper_up=True, lldp_neighbor="srv-a", name="srv-a nic1",
                  usage="IN USE",
                  bindings=[VlanBinding(vlan=250, isid=None, tagging=UNTAGGED,
                                        isid_note="unresolved")]),
        PortState(port="1/2", oper_up=False, usage="LIKELY UNUSED"),
    ]
    assign_port_uids([a])
    return a


def test_the_installer_walks_the_faceplate():
    """Rows in port order, dead and uplink ports in their place with a note -
    at the rack every port is looked at, in order."""
    t = build_cabling([_rack_walk()])
    col = t.headers.index
    assert [r[col("Old port")] for r in t.rows] == ["1/1", "1/2", "1/3", "1/48"]
    notes = {r[col("Old port")]: r[col("Notes")] for r in t.rows}
    assert notes["1/1"] == ""
    assert "check nothing is plugged in" in notes["1/2"]
    assert "check the cable" in notes["1/3"]
    assert notes["1/48"].startswith("stays")
    assert t.severities == [None, "muted", "warn", "muted"]
    # the device as the switch saw it, and the name someone gave the port
    assert t.rows[0][col("End device")] == 'srv-a "srv-a nic1"'


def test_the_engineering_tab_flags_an_unresolved_isid():
    eng = build_engineering([_rack_walk()])
    assert eng.severities[0] == "warn"                 # 250 -> ? on 1/1
    assert eng.rows[0][eng.headers.index("VLAN -> I-SID")] == "250->? (u)"
    # the same rows, the same IDs, the same leading cells as the installer's tab
    cab = build_cabling([_rack_walk()])
    width = len(cab.headers)
    assert [r[:width] for r in eng.rows] == cab.rows


def test_a_run_without_the_fabric_does_not_flag_every_row():
    """'(no fabric)' is the run's choice, not a decision left open."""
    a = _rack_walk()
    a.ports[2].bindings = [VlanBinding(vlan=110, isid=None, tagging=UNTAGGED,
                                       isid_note="no-fabric")]
    eng = build_engineering([a])
    row = next(i for i, r in enumerate(eng.rows) if r[eng.headers.index("Old port")] == "1/1")
    assert eng.severities[row] is None


def test_the_commands_file_writes_the_planned_port_in(tmp_path):
    """The plan knows the new switch and port. The file still printed
    `<NEW-PORT>` on every line, with "fill it in from the cabling sheet" above
    them - several hundred substitutions by hand, at the hour when a transposed
    port number is most likely."""
    a = _audit_with_ports()
    assign_port_uids([a])
    plan = make_plan([a], ["new-01", "new-02"], Layout(ports=28, uplinks=4))
    text = build_commands([a], new_switch="new-01", plan=plan)
    placed = {(m.link.old_port, m.new_port) for m in plan.moves if m.new_port}
    assert placed, "the premise: the plan placed something"
    for old_port, new_port in placed:
        assert f"fdb-entry {new_port}   # was old-01 {old_port}" in text
    assert "# --- on new-01 ---" in text, "grouped by the box you log in to"
    # an uplink the plan leaves where it is keeps the placeholder, under a
    # heading that says so rather than mixed in with the real ports
    section = text.split("### 2)")[0]
    unplaced = section.split("# --- not placed by the plan")[1]
    assert all(PORT_PLACEHOLDER in line for line in unplaced.splitlines()
               if line.startswith("show "))
    assert not [line for line in
                section.split("# --- not placed by the plan")[0].splitlines()
                if line.startswith("show ") and PORT_PLACEHOLDER in line]


def test_a_port_id_with_no_number_in_it_does_not_crash_the_pack_list():
    """Port ID is read back from a cell a human can reach, and `id_ranges`
    did `int("")` on an ID with no digits that shared a prefix with a numbered
    one - which lost the whole workbook, not just the pack list."""
    assert id_ranges(["P", "P0001", "P0002"]) == "P, P0001-P0002"
    assert id_ranges(["TBD", "P0001"]) == "P0001, TBD"
    assert id_ranges(["P0001", "P0002", "P0003", "P0007"]) == "P0001-P0003, P0007"
