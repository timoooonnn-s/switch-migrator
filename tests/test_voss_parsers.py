from fabric_weft import parse_dvr_interfaces, parse_virtual_ist, parse_vlans

from switch_migrator.parsers import voss_parsers
from switch_migrator.parsers.common import name_says_ist, parse_lldp_neighbors
from switch_migrator.parsers.common import parse_lldp_neighbors as p

FIXTURE_PORTS = 5         # rows of the VOSS port fixtures
IST_VLAN = 4000
ISID_VLAN_100, ISID_VLAN_200, NONSTANDARD_ISID = 10100, 10200, 77777


def test_parse_ports(fixture):
    # full `show interfaces gigabitEthernet` output with Port Interface,
    # Port Name and Port Config sections - only the first may be parsed
    ports = voss_parsers.parse_ports(
        fixture("voss", "show_interfaces_gigabitethernet.txt"))
    assert len(ports) == FIXTURE_PORTS
    by_port = {p.port: p for p in ports}
    assert by_port["1/1"].admin_up is True
    assert by_port["1/1"].oper_up is True
    assert by_port["1/2"].admin_up is True
    assert by_port["1/2"].oper_up is False
    assert by_port["1/48"].admin_up is False
    assert by_port["2/1/1"].oper_up is True  # channelized port
    # descriptions come from the Port Interface section, not Port Name
    assert by_port["1/1"].media == "1000BaseTX"


def test_parse_ports_without_section_banner(fixture):
    # partial capture: just the data lines, no banners -> still parses
    full = fixture("voss", "show_interfaces_gigabitethernet.txt")
    section = full.split("Port Name")[0]
    data_only = "\n".join(line for line in section.splitlines() if line[:1].isdigit())
    ports = voss_parsers.parse_ports(data_only)
    assert len(ports) == FIXTURE_PORTS


def test_parse_mlt(fixture):
    # full real-world output: 4 tables, footers, wrapped VLAN IDS column
    mlts = voss_parsers.parse_mlt(fixture("voss", "show_mlt.txt"))
    # exactly one entry per MLT: the LACP / port-members / ENCAP tables and
    # the 'All N out of M' footers must not create extra or duplicate rows
    assert [m.mlt_id for m in mlts] == [1, 2, 10]
    ist = mlts[0]
    assert ist.is_ist
    assert ist.members == ["1/47", "1/48"]
    assert mlts[1].name == "MLT002.s.1/1/2"  # names may contain slashes
    assert mlts[1].members == ["1/1", "1/2"]  # trailing VLAN IDS column ignored
    assert mlts[1].admin == "smlt"
    assert mlts[2].mlt_type == "access"
    assert mlts[2].members == ["2/1/1"]


def test_parse_mlt_wrapped_vlan_ids_continuation():
    # a wrapped VLAN IDS continuation line must never become an MLT,
    # regardless of how many VLAN ids it carries
    output = (
        "38  6181  s129         trunk   smlt   smlt     1/29              174 695 735\n"
        "2246 2901 2952\n"
        "2600\n"
    )
    mlts = voss_parsers.parse_mlt(output)
    assert [m.mlt_id for m in mlts] == [38]
    assert mlts[0].members == ["1/29"]


def test_parse_port_state(fixture):
    ports = voss_parsers.parse_port_state(
        fixture("voss", "show_interfaces_gigabitethernet_state.txt"))
    assert len(ports) == FIXTURE_PORTS
    by_port = {p.port: p for p in ports}
    assert by_port["1/1"].admin_up is True
    assert by_port["1/1"].oper_up is True
    assert by_port["1/2"].admin_up is True
    assert by_port["1/2"].oper_up is False
    assert by_port["1/48"].admin_up is False
    assert by_port["1/48"].state_reason == "SSH"
    assert by_port["1/47"].state_reason == ""
    assert by_port["2/1/1"].oper_up is True


def test_parse_port_isid(fixture):
    rows = voss_parsers.parse_port_isid(
        fixture("voss", "show_interfaces_gigabitethernet_i_sid.txt"))
    assert rows == [
        {"port": "1/1", "isid": 10100, "vlan": 100},
        {"port": "1/2", "isid": 10200, "vlan": 200},
        {"port": "2/1/1", "isid": 77777, "vlan": 300},  # CVLAN row
    ]


def test_virtual_ist_is_read_by_fabric_weft(fixture):
    """`show virtual-ist` is fabric-weft's now. Asserted on what the collector
    keeps (`collectors/switch.py:_read_virtual_ist` -> `IstState`), since that
    is what the planner and the vIST checks read."""
    result = parse_virtual_ist(fixture("voss", "show_virtual_ist.txt"))
    assert result.complete
    ist = next(iter(result))
    assert ist.peer_ip == "192.168.255.2"
    assert ist.vlan_id == IST_VLAN
    assert ist.enabled is True
    assert ist.up is True


def test_no_virtual_ist_is_no_record_rather_than_a_guess(fixture):
    """Most switches have no vIST. `_read_virtual_ist` turns no record into
    `audit.ist = None`; what matters here is that nothing is invented."""
    assert list(parse_virtual_ist("no data")) == []


def test_parse_vlan_isid(fixture):
    vlans = voss_parsers.parse_vlan_isid(fixture("voss", "show_vlan_i_sid.txt"))
    by_id = {v.vlan_id: v for v in vlans}
    # footer '5 out of 5 Total ...' (real format, no leading 'All') must not
    # become VLAN 5
    assert set(by_id) == {1, 100, 200, 300, 4000}
    assert by_id[100].isid == ISID_VLAN_100
    # the third column is the I-SID name, kept separate from the VLAN name
    # (which comes from 'show vlan basic')
    assert by_id[100].isid_name == "Server-VLAN-100"
    assert by_id[100].name == ""
    assert by_id[200].isid == ISID_VLAN_200
    assert by_id[300].isid == NONSTANDARD_ISID
    assert by_id[300].isid_name == "quarantaine"
    assert by_id[1].isid is None
    assert by_id[4000].isid is None


def test_parse_isid_local(fixture):
    isids = voss_parsers.parse_isid_local(fixture("voss", "show_i_sid.txt"))
    # footer '4 out of 4 Total ...' must not become I-SID 4
    assert set(isids) == {10100, 10200, 20300, 2502201}
    assert isids[10100]["cvids"] == {100}
    assert isids[10200]["cvids"] == {200}
    assert isids[20300]["cvids"] == {300}
    assert isids[10100]["name"] == "Server-100"
    # CVLAN type rows and lowercase names must work
    assert isids[2502201]["cvids"] == {2201}
    assert isids[2502201]["name"] == "quarantaine"


def test_parse_isid_local_unknown_type_and_vlanid_column():
    # future/unknown TYPE values must still anchor a new I-SID (never leak
    # endpoints into the previous one), and the VLANID column of newer
    # releases must be harvested; names starting with 'c' are real names
    output = (
        "10100    ELAN       100    c100:1/10           CONFIG   Server-100\n"
        "99999    FANCYNEW   555    -                   CONFIG   cvlan-names-ok\n"
        "3 out of 3 Total Num of i-sids displayed\n"
    )
    isids = voss_parsers.parse_isid_local(output)
    assert set(isids) == {10100, 99999}
    assert isids[10100]["cvids"] == {100}
    assert isids[99999]["cvids"] == {555}
    assert isids[99999]["name"] == "cvlan-names-ok"


def test_parse_isis_spbm_isid(fixture):
    rows = voss_parsers.parse_isis_spbm_isid(
        fixture("voss", "show_isis_spbm_i_sid_all.txt"))
    assert len(rows) == FIXTURE_PORTS
    assert {r["isid"] for r in rows} == {10100, 10200, 20300, 20400}
    assert rows[0] == {"isid": 10100, "type": "config", "host": "dvr-01"}
    assert rows[1] == {"isid": 10100, "type": "discover", "host": "beb-07"}


def test_dvr_interfaces_are_read_by_fabric_weft(fixture):
    """`show dvr interfaces` is fabric-weft's now; this repository has no
    parser for it any more. The fixture stays - it is the only capture
    anywhere with DvR interface rows in it, and the assertion is what the
    collector actually consumes (`_merge_dvr_interfaces`)."""
    result = parse_dvr_interfaces(fixture("voss", "show_dvr_interfaces.txt"))
    assert result.complete
    assert [(r.l2_isid, r.vlan_id) for r in result] == [
        (10100, 100),
        (10200, 200),
        (1501050, 1050),       # L3VSN row: L3ISID 55501, VRF 5
    ]


def test_parse_lldp_neighbors_voss(fixture):
    neighbors = parse_lldp_neighbors(fixture("voss", "show_lldp_neighbor.txt"))
    assert {p: n.sysname for p, n in neighbors.items()} == {
        "1/1": "core-01", "1/47": "old-agg-02"}


def test_parse_lldp_neighbors_captures_ip_name_and_descr():
    # real VOSS 8.10.9 block form: NIC advertises an adapter model as SysName
    # (no IP), a server has an EMPTY SysName but an IP + SysDescr, and a switch
    # neighbor has all three. Two blocks on one port: the named one wins.
    out = (
        "Port: 1/3       Index    : 17\n"
        "                SysName  : 10/25Gb 2-port SFP28 BCM57414 OCP3 Adapter fw_version:AFW_1\n"
        "                PortDescr: NIC 1/10/25Gb\n"
        "                SysDescr : 235.1.164.2 fw_version:AFW_1\n"
        "                Address  : 0.0.0.0\n"
        "           IPv6 Address  : 0:0:0:0:0:0:0:0\n"
        "Port: 1/7       Index    : 6\n"
        "                SysName  :\n"
        "                PortDescr: Embedded ALOM, Port 1\n"
        "                SysDescr : HPE ProLiant DL380 Gen10\n"
        "                Address  : 10.0.48.192\n"
        "Port: 1/9       Index    : 2\n"
        "                SysName  :\n"
        "                Address  : 0.0.0.0\n"
        "Port: 1/9       Index    : 18\n"
        "                SysName  : esx-host-01\n"
        "                SysDescr : VMware ESXi\n"
        "                Address  : 0.0.0.0\n"
        "Port: 2/1       Index    : 14\n"
        "                SysName  : core-s72-q4\n"
        "                SysDescr : VSP-7254XSQ (8.10.9.0)\n"
        "                Address  : 10.0.148.88\n"
    )
    n = p(out)
    assert n["1/3"].sysname.startswith("10/25Gb 2-port SFP28")
    assert n["1/3"].ip == ""
    assert n["1/7"].sysname == ""
    assert n["1/7"].ip == "10.0.48.192"
    assert n["1/7"].sys_descr == "HPE ProLiant DL380 Gen10"
    # port 1/9 has two blocks - the one advertising a name wins, no field mixing
    assert n["1/9"].sysname == "esx-host-01"
    assert n["2/1"].sysname == "core-s72-q4"
    assert n["2/1"].ip == "10.0.148.88"


def test_parse_mlt_in_datapath(fixture):
    # the data-path table (LOCAL / LOCAL & REMOTE) is parsed onto each MLT so we
    # have a liveness signal even when no per-port state can be read
    mlts = {m.mlt_id: m for m in
            voss_parsers.parse_mlt(fixture("voss", "show_mlt.txt"))}
    assert mlts[1].in_datapath is True    # LOCAL & REMOTE
    assert mlts[10].in_datapath is True   # LOCAL


def test_parse_mlt_datapath_helper_reads_only_its_own_table():
    out = (
        "MLTID NAME   CREATED    PORT MEMBERS   PORT MEMBERS   IN DATA PATH\n"
        "-------------------------------------------------------------------\n"
        "1    a  LOC & REM  1/1  1/1  LOCAL\n"
        "2    b  LOC ONLY   1/2  -    NONE\n"
        "3    c  LOC & REM  1/3  1/3  LOCAL & REMOTE\n"
        "\nAll 3 out of 3 Total Num of mlt displayed\n"
        # a following table whose last column is up/down must NOT be misread
        "MLTID IFINDEX PORTS ADMIN OPER\n"
        "1  6144  1/1  enable  up\n"
    )
    assert voss_parsers._parse_mlt_datapath(out) == {1: True, 2: False, 3: True}


def test_parse_vlan_members(fixture):
    m = voss_parsers.parse_vlan_members(fixture("voss", "show_vlan_members.txt"))
    assert m[1] == []                                   # NONE -> no ports
    assert m[100] == ["1/1", "1/2", "2/1/1"]            # PORT MEMBER col, channelized
    assert m[200] == ["1/2", "1/47", "1/48"]
    assert m[4000] == ["1/47", "1/48"]
    # the 'N out of N Total' footer must not become a phantom VLAN
    assert set(m) == {1, 100, 200, 300, 4000}


# ---------------------------------------------------------------------------
# table-identification regressions in `show mlt`
# ---------------------------------------------------------------------------

# same shape as the field capture, but MLT 1 is NAMED with 'LACP' in it and the
# uplink is named 'dist-uplink' - two ordinary names that used to poison the
# parse
_MLT_TRICKY_NAMES = """\
====================================================================================================
                                    Mlt Info
====================================================================================================
                        PORT    MLT   MLT        PORT         VLAN
MLTID IFINDEX NAME      TYPE   ADMIN CURRENT    MEMBERS       IDS
-----------------------------------------------------------------------------------------------------------
1   6144  LACP-esx01   trunk   norm   norm     1/8,1/16          4051 4052
196 6339  dist-uplink  trunk   smlt   smlt     1/10              735

All 2 out of 2 Total Num of mlt displayed

               DESIGNATED   LACP      LACP
MLTID IFINDEX  PORTS        ADMIN     OPER
-----------------------------------------------------------------------------------------------------------
1      6144    1/8           disable   down
196    6339    1/10          enable      up

All 2 out of 2 Total Num of mlt displayed

                                                            WHICH PORTS
             WHERE      LOCAL             REMOTE            PROGRAMMED
MLTID NAME   CREATED    PORT MEMBERS      PORT MEMBERS      IN DATA PATH
-----------------------------------------------------------------------------------------------------------
1    LACP-esx01 LOC & REM  1/8,1/16          1/8,1/16          LOCAL
196  dist-uplink LOC & REM  1/10             1/10              LOCAL & REMOTE

All 2 out of 2 Total Num of mlt displayed

               ENCAP                          PVLAN        VID
MLTID IFINDEX  DOT1Q     LOSSLESS   PVLAN     TYPE         TYPE         FLEX-UNI
-----------------------------------------------------------------------------------------------------------
1     6144     enable    disable    disable   -            -            disable
196   6339     disable   disable    disable   -            -            disable

All 2 out of 2 Total Num of mlt displayed
"""


def test_mlt_name_containing_lacp_does_not_make_the_encap_table_the_lacp_table():
    """An MLT *named* '...LACP...' appears as a data row in the Mlt Info and
    data-path tables. Remembering that the word appeared made the parser read
    the NEXT header (ENCAP DOT1Q, also enable/disable) as the LACP table, so
    the DOT1Q state was recorded as the LACP state - here exactly inverted."""
    lacp = voss_parsers.parse_mlt_lacp(_MLT_TRICKY_NAMES)
    assert lacp == {1: False, 196: True}


def test_mlt_name_containing_ist_is_not_an_ist_peer_link():
    mlts = {m.mlt_id: m for m in voss_parsers.parse_mlt(_MLT_TRICKY_NAMES)}
    assert mlts[196].name == "dist-uplink"
    assert not mlts[196].is_ist          # 'dist' is not 'ist'
    assert not mlts[1].is_ist


def test_real_ist_names_are_still_recognised():
    for name in ("vIST", "MLT-IST", "ist", "ist-peer", "core_vist_1"):
        assert name_says_ist(name), name
    for name in ("dist-uplink", "twist", "sister", "distribution", ""):
        assert not name_says_ist(name), name


# ---------------------------------------------------------------------------
# `show vlan basic` footer
# ---------------------------------------------------------------------------

def test_vlan_basic_footer_without_leading_all_is_not_a_vlan(fixture):
    """Real captures all print `All 39 out of 39 ...`; a release that drops the
    `All` would turn the footer into a VLAN 39 named 'out'. Built by editing
    that one word in a REAL capture, so every row keeps its real width and
    column positions - a hand-trimmed header is a shape no switch prints, and
    the 9-column `show vlan basic` row does not fit in a source line anyway.
    """
    real = fixture("voss", "show_vlan_basic.txt")
    assert "All 5 out of 5" in real
    edited = real.replace("All 5 out of 5", "5 out of 5")

    before, after = parse_vlans(real), parse_vlans(edited)
    assert before.complete
    assert after.complete, [s.reason for s in after.skipped]
    assert {v.vlan_id for v in after} == {v.vlan_id for v in before}
    assert 5 not in {v.vlan_id for v in after}


# ---------------------------------------------------------------------------
# the DESCRIPTION column of the Port Interface table
# ---------------------------------------------------------------------------

def test_port_interface_media_is_media_or_empty_never_a_shifted_column():
    out = """\
                                      Port Interface
PORT                               LINK  PORT           PHYSICAL          STATUS
NUM      INDEX DESCRIPTION         TRAP  LOCK     MTU   ADDRESS           ADMIN  OPERATE
------------------------------------------------------------------------------------------
1/1      192   10GbSR              true  false    1950  b0:ad:aa:41:b4:01 up     up
1/9      200                       true  false    1950  b0:ad:aa:41:b4:09 down   down
"""
    ports = {p.port: p for p in voss_parsers.parse_ports(out)}
    assert ports["1/1"].media == "10GbSR"
    assert ports["1/9"].media == ""     # blank media, not 'true'


# --------------------------------------------------------------------------- #
# Wrapped port lists (D1)
#
# A long PORT MEMBER list is broken after a comma onto a continuation line.
# Before the fix the row was truncated at the break AND expand_port_list
# rejected the trailing comma outright, so the VLAN lost every port.
# --------------------------------------------------------------------------- #

WRAPPED_MEMBERS = """\
VLAN     PORT             ACTIVE           STATIC           NOT_ALLOW
ID       MEMBER           MEMBER           MEMBER           MEMBER
--------------------------------------------------------------------------------
1        NONE             NONE             NONE             NONE
100      1/1-1/10,1/12,   1/1-1/10         1/1-1/10,1/12,
         1/20-1/22,2/1                     1/20-1/22,2/1
200      1/2,1/47-1/48    1/47             1/2,1/47-1/48

3 out of 3 Total Num of Vlans displayed
"""


def test_wrapped_vlan_member_list_keeps_the_ports_after_the_break():
    members = voss_parsers.parse_vlan_members(WRAPPED_MEMBERS)
    assert members[100] == ["1/1", "1/2", "1/3", "1/4", "1/5", "1/6", "1/7",
                            "1/8", "1/9", "1/10", "1/12",
                            "1/20", "1/21", "1/22", "2/1"]


def test_wrapping_does_not_leak_into_the_next_vlan():
    members = voss_parsers.parse_vlan_members(WRAPPED_MEMBERS)
    assert members[200] == ["1/2", "1/47", "1/48"]
    assert members[1] == []


def test_member_list_wrapped_twice_is_fully_recovered():
    out = """\
VLAN     PORT             ACTIVE
ID       MEMBER           MEMBER
--------------------------------------------------------------------------------
300      1/1-1/2,         1/1
         1/5-1/6,
         1/9
"""
    assert voss_parsers.parse_vlan_members(out)[300] == [
        "1/1", "1/2", "1/5", "1/6", "1/9"]
