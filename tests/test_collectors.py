"""Collector-level behavior: fallback chains, partial-DvR handling."""

import shutil
from pathlib import Path

import pytest

from captures import capture_set
from switch_migrator.collectors import switch as switch_mod
from switch_migrator.collectors.dvr import collect_dvr
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, SshSettings, SwitchTarget
from switch_migrator.connection import OfflineRunner
from switch_migrator.models import FabricState, Platform, SwitchAudit
from switch_migrator.parsers.common import parse_lldp_neighbors_summary

FIXTURES = Path(__file__).parent / "fixtures"

INVALID = "                     ^\n% Invalid input detected at '^' marker.\n"


PARTIAL_ISID = 10100      # from the fixture's 'show i-sid': merged even when partial
FIXTURE_PORTS_UP = 3      # ports up in the VOSS fixture


@pytest.fixture
def cfg() -> Config:
    return Config(
        dvr_controllers=[],
        core_switch_patterns=["dvr-*", "core-*"],
        isid_offsets=[10000, 20000],
        isid_explicit={},
        excluded_vlans={1, 4000},
        ssh=SshSettings(),
    )


def test_dvr_without_fabric_wide_data_is_not_authoritative(tmp_path: Path):
    # only the local attachment commands succeed -> the controller must NOT
    # count as an authoritative fabric source (would cause false MISSING)
    device = tmp_path / "dvr-01"
    device.mkdir()
    shutil.copy(FIXTURES / "voss" / "show_vlan_i_sid.txt",
                device / "show_vlan_i_sid.txt")
    shutil.copy(FIXTURES / "voss" / "show_i_sid.txt", device / "show_i_sid.txt")

    fabric = FabricState()
    collect_dvr("dvr-01", OfflineRunner("dvr-01", tmp_path), fabric)
    assert fabric.dvrs_ok == []
    assert any("not counted as an authoritative" in e for e in fabric.dvr_errors)
    # the partial data itself is still merged (harmless extra attachments)
    assert PARTIAL_ISID in fabric.isids


def test_voss_port_fallback_chain_and_lldp_warning(tmp_path: Path, cfg: Config):
    # box rejects `state` and plain `show int gig` (real capture behavior),
    # accepts the `interface` subcommand; LLDP rejected entirely
    device = tmp_path / "old-agg-01"
    shutil.copytree(FIXTURES / "voss", device)
    (device / "show_interfaces_gigabitethernet_state.txt").write_text(INVALID)
    plain = (device / "show_interfaces_gigabitethernet.txt").read_text()
    (device / "show_interfaces_gigabitethernet.txt").write_text(INVALID)
    (device / "show_interfaces_gigabitethernet_interface.txt").write_text(plain)
    (device / "show_lldp_neighbor.txt").write_text(INVALID)
    (device / "show_lldp_neighbor_summary.txt").write_text(INVALID)

    target = SwitchTarget("old-agg-01", "old-agg-01", Platform.VOSS)
    audit = collect_switch(target, OfflineRunner("old-agg-01", tmp_path), cfg)
    assert audit.ports, "third command in the chain must have delivered ports"
    assert audit.ports_up == FIXTURE_PORTS_UP
    assert not audit.errors
    assert any("no LLDP neighbor data" in w for w in audit.warnings)


def test_parse_lldp_neighbors_summary():
    output = (
        "Port     ChassisId           PortId        SysName          SysCap\n"
        "-------  ------------------  ------------  ---------------  ------\n"
        "1/1      b0:ad:aa:41:b4:df   1/47          dvr-01           rB/rB\n"
        "1/47     b0:ad:aa:41:c2:aa   1/48          old-agg-02       rB/rB\n"
    )
    assert {p: n.sysname for p, n in parse_lldp_neighbors_summary(output).items()} == {
        "1/1": "dvr-01", "1/47": "old-agg-02"}


def test_parse_lldp_neighbors_summary_ip_and_empty_sysname():
    # real VOSS 8.10.9 layout: IP/IPv6 ADDR column, and an EMPTY SYSNAME cell
    # for a server (its REMOTE PORT/SYSDESCR must not bleed into the name)
    output = (FIXTURES / "voss" / "show_lldp_neighbor_summary_ip_column.txt").read_text()
    n = parse_lldp_neighbors_summary(output)
    assert n["1/3"].sysname == "10/25Gb"
    assert n["1/3"].ip == ""
    assert n["1/7"].sysname == ""
    assert n["1/7"].ip == "10.0.48.192"
    assert n["1/7"].sys_descr == "HPE ProLiant DL380 Gen10"
    assert n["2/1"].sysname == "core-s72-q4"
    assert n["2/1"].ip == "10.0.148.88"


def test_ers_unsupported_commands_stay_out_of_the_report(tmp_path: Path, cfg: Config):
    # real access-ERS behavior: 'show ist' and 'show lldp neighbor summary'
    # don't exist on the box (Invalid input). The audit must stay quiet about
    # them - block-form LLDP is the native command and is tried first.
    device = tmp_path / "old-access-01"
    shutil.copytree(FIXTURES / "ers", device)
    (device / "show_ist.txt").write_text(INVALID)

    target = SwitchTarget("old-access-01", "old-access-01", Platform.ERS)
    audit = collect_switch(target, OfflineRunner("old-access-01", tmp_path), cfg)
    assert audit.ist is None
    assert not audit.errors
    assert not [w for w in audit.warnings if "show ist" in w]
    assert not [w for w in audit.warnings if "summary" in w]
    # block-form LLDP delivered neighbors on the first try
    assert any(p.lldp_neighbor for p in audit.ports)


def test_media_column_is_filled_even_when_the_state_command_works(
        tmp_path: Path, cfg: Config):
    """`show ... state` carries ADMIN/OPER and the last-change DATE but has no
    DESCRIPTION column, so on its own it leaves the migration sheets' Media
    column blank. The `interface` variant must still be read and merged in."""
    device = tmp_path / "gx-01"
    shutil.copytree(FIXTURES / "voss", device)
    (device / "show_interfaces_gigabitethernet_interface.txt").write_text(
        "                                      Port Interface\n"
        "PORT                               LINK  PORT          PHYSICAL          STATUS\n"
        "NUM      INDEX DESCRIPTION         TRAP  LOCK    MTU   ADDRESS           ADMIN  OPERATE\n"
        "----------------------------------------------------------------------------------\n"
        "1/1      192   10GbSR              true  false   1950  b0:ad:aa:41:b4:01 up     up\n"
        "1/2      193   10GbLR              true  false   1950  b0:ad:aa:41:b4:02 up     down\n"
    )
    target = SwitchTarget("gx-01", "gx-01", Platform.VOSS)
    audit = collect_switch(target, OfflineRunner("gx-01", tmp_path), cfg)
    by_port = {p.port: p for p in audit.ports}
    # state stays authoritative for the port list and the last-change date
    assert set(by_port) >= {"1/1", "1/2", "1/47", "1/48"}
    assert by_port["1/48"].last_change == "05/13/26 15:54:53"
    # ... and the media type now comes across from the interface table
    assert by_port["1/1"].media == "10GbSR"
    assert by_port["1/2"].media == "10GbLR"
    assert by_port["1/47"].media == ""       # not in the second table, no guess


def test_missing_media_table_is_not_reported_as_a_failure(tmp_path: Path,
                                                          cfg: Config):
    """If `state` already delivered the ports, a release that rejects the
    `interface` variant costs only the media column - not a report warning."""
    device = tmp_path / "gx-02"
    shutil.copytree(FIXTURES / "voss", device)
    (device / "show_interfaces_gigabitethernet_interface.txt").write_text(INVALID)
    target = SwitchTarget("gx-02", "gx-02", Platform.VOSS)
    audit = collect_switch(target, OfflineRunner("gx-02", tmp_path), cfg)
    assert audit.ports
    assert not any("gigabitEthernet interface" in w for w in audit.warnings)
    assert not audit.errors


def test_counter_sections_do_not_reset_has_traffic(tmp_path, cfg):
    """`show int gig statistics` prints several sections (traffic, errors) and
    a port appears in each; an all-zero error row must not overwrite a
    non-zero traffic row - that misclassifies a formerly-active port as
    UNUSED and drops it from the commands file."""
    d = tmp_path / "sw1"
    shutil.copytree(FIXTURES / "voss", d)
    (d / "show_interfaces_gigabitethernet_statistics.txt").write_text(
        "Port Stats Interface\n"
        "PORT_NUM IN_OCTETS OUT_OCTETS\n"
        "1/1 123456 654321\n"
        "Port Stats Interface Error\n"
        "PORT_NUM IN_ERROR OUT_ERROR\n"
        "1/1 0 0\n")
    audit = collect_switch(SwitchTarget("sw1", "sw1", Platform.VOSS),
                           OfflineRunner("sw1", tmp_path), cfg, Reads(macs=True))
    port = next(p for p in audit.ports if p.port == "1/1")
    assert port.has_traffic is True


def test_an_unparsable_running_config_is_reported_once(tmp_path):
    """The failure path returned before caching, so the second consumer parsed
    the config again and appended a duplicate warning and coverage row."""

    audit = SwitchAudit(name="sw", host="h", platform=Platform.VOSS,
                        reachable=True)
    audit.running_config = "irrelevant"
    cache: dict = {}

    def _boom(_text):
        raise ValueError("unparsable")

    original = switch_mod.voss_config.parse_voss_config
    switch_mod.voss_config.parse_voss_config = _boom
    try:
        switch_mod._config_bindings(audit, cache)
        switch_mod._config_bindings(audit, cache)
    finally:
        switch_mod.voss_config.parse_voss_config = original

    assert len(audit.warnings) == 1
    assert sum(1 for s in audit.sources if s.name == "running-config") == 1


def test_dvr_vlan_isid_merges_the_isid_name(tmp_path: Path):
    """`show vlan i-sid` names an I-SID, and that name belongs in the fabric
    state. The merge tested `VlanInfo.name` - the VLAN's OWN name, which this
    parser only fills where the release prints a VLAN NAME column - so on 8.x
    the branch collected nothing at all and said nothing about it."""
    device = tmp_path / "dvr-01"
    device.mkdir()
    shutil.copy(FIXTURES / "voss" / "show_vlan_i_sid.txt",
                device / "show_vlan_i_sid.txt")

    fabric = FabricState()
    collect_dvr("dvr-01", OfflineRunner("dvr-01", tmp_path), fabric)
    assert fabric.isids[10100].names == {"Server-VLAN-100"}
    assert fabric.isids[10100].cvids == {100}


def test_the_release_and_model_are_recorded_on_every_run(tmp_path: Path, cfg: Config):
    """`show sys-info` is read on a plain audit too, not only when MACs are
    pulled: a report is read months later and has to be able to say which
    release printed the tables behind it. 9.x does not print 8.x's tables."""
    device = tmp_path / "voss"
    shutil.copytree(FIXTURES / "voss", device)
    audit = collect_switch(SwitchTarget("voss", "voss", Platform.VOSS),
                           OfflineRunner("voss", tmp_path), cfg)
    assert (audit.release, audit.model) == ("8.10.9.0", "VSP-7254XSQ")
    assert audit.uptime_days == 135
    sys_info = next(s for s in audit.sources if s.name == "sys-info")
    assert sys_info.ok
    assert sys_info.detail == "VSP-7254XSQ 8.10.9.0"


def test_a_device_that_will_not_say_what_it_runs_is_reported(tmp_path: Path,
                                                             cfg: Config):
    """Not knowing the release is a real thinness in the evidence, so it goes
    on the coverage sheet rather than nowhere."""
    device = tmp_path / "voss"
    shutil.copytree(FIXTURES / "voss", device)
    (device / "show_sys_info.txt").write_text(
        "% Invalid input detected at '^' marker.\n")
    audit = collect_switch(SwitchTarget("voss", "voss", Platform.VOSS),
                           OfflineRunner("voss", tmp_path), cfg)
    assert (audit.release, audit.model, audit.uptime_days) == ("", "", None)
    sys_info = next(s for s in audit.sources if s.name == "sys-info")
    assert not sys_info.ok
    assert "release and model" in sys_info.detail


def test_replaying_a_capture_older_than_sys_info_is_not_a_failed_source(
        tmp_path: Path, cfg: Config):
    """Captures taken before every run read `show sys-info` have no file for
    it. The device was never asked, so the Coverage sheet must not turn every
    switch of such a capture to 'warn' over it."""
    device = tmp_path / "voss"
    shutil.copytree(FIXTURES / "voss", device)
    (device / "show_sys_info.txt").unlink()
    audit = collect_switch(SwitchTarget("voss", "voss", Platform.VOSS),
                           OfflineRunner("voss", tmp_path), cfg)
    assert (audit.release, audit.model, audit.uptime_days) == ("", "", None)
    assert all(s.name != "sys-info" for s in audit.sources)


def test_a_crash_part_way_keeps_what_was_read_and_drops_the_config(tmp_path: Path,
                                                                   cfg: Config):
    """Reported unreachable with nothing kept, a switch whose collection broke
    after its ports were read lost them all - and the config text read before
    the crash must still not reach a snapshot."""
    device = tmp_path / "voss"
    shutil.copytree(FIXTURES / "voss", device)

    class Breaks(OfflineRunner):
        def run(self, command: str) -> str:
            if command == "show sys-info":
                raise RuntimeError("socket closed")
            return super().run(command)

    audit = collect_switch(SwitchTarget("voss", "voss", Platform.VOSS),
                           Breaks("voss", tmp_path), cfg,
                           Reads(config=True, keep_config=False))
    assert audit.reachable
    assert audit.ports                                   # read before the crash
    assert any("stopped part-way" in e for e in audit.errors)
    assert audit.running_config == ""


def test_ers_modules_come_from_gbic_info(tmp_path, cfg):
    """ERS has no media column: a port gbic-info lists with a module is a
    module (SFP on the new switch), every other port is fixed copper - but
    only once the output could be read at all."""
    d = tmp_path / "ers1"
    shutil.copytree(FIXTURES / "ers", d)
    shutil.copy(capture_set("ers_doc_gbic") / "show_interfaces_gbic_info.txt", d)
    audit = collect_switch(SwitchTarget("ers1", "ers1", Platform.ERS),
                           OfflineRunner("ers1", tmp_path), cfg, Reads(macs=True))
    ports = {p.port: p for p in audit.ports}
    assert ports["49"].transceiver == "10GBASE-SR AVAYA AA1403015-E6"
    assert ports["49"].cable == "sfp"
    assert ports["1"].media == "RJ45 (no module)"
    assert ports["1"].cable == "rj45"
    assert ports["1"].plug == ""

    # unreadable output: nothing is guessed
    (d / "show_interfaces_gbic_info.txt").write_text("something else entirely\n")
    audit = collect_switch(SwitchTarget("ers1", "ers1", Platform.ERS),
                           OfflineRunner("ers1", tmp_path), cfg, Reads(macs=True))
    assert all(p.cable == "" for p in audit.ports)
    assert not [w for w in audit.warnings if "gbic" in w]


def test_a_stacks_fibre_uplinks_are_not_called_copper(tmp_path, cfg):
    """The consequence of losing the stack unit, measured where the engineer
    sees it. Keyed on a bare '52' nothing matched a port of the stack, so
    `_apply_ers_modules` fell through to "every port the output does not list
    is fixed copper" and put RJ45 on BOTH 10G uplinks - on the cabling sheet,
    which is the paper the installer patches from.
    """
    d = tmp_path / "ers1"
    shutil.copytree(capture_set("ers_794_stack"), d)
    audit = collect_switch(SwitchTarget("ers1", "ers1", Platform.ERS),
                           OfflineRunner("ers1", tmp_path), cfg, Reads(macs=True))
    ports = {p.port: p for p in audit.ports}
    for uplink in ("1/52", "2/52"):
        assert ports[uplink].cable == "sfp", uplink
        assert "10GB-SR" in ports[uplink].transceiver
        assert ports[uplink].media != "RJ45 (no module)"
    # and a cage the output does not list is still copper, which is the point
    # of reading gbic-info at all
    assert ports["1/1"].media == "RJ45 (no module)"
    assert ports["1/1"].cable == "rj45"


# --------------------------------------------------------------------------- #
# the DvR table that could not be read at all (production, 2026-12-03)
# --------------------------------------------------------------------------- #

def test_a_real_controller_header_is_read(tmp_path: Path):
    """A 9.1 Controller spells the gateway column `GW IPv4`; the library looked
    for `GW-IPV4`, found no column and skipped the table, so a controller with
    61 DvR interfaces contributed none. Fixed in fabric-weft (decision 0027);
    pinned here because this is the consumer that goes blind when it breaks."""
    device = tmp_path / "dvr-01"
    device.mkdir()
    for name in ("show_isis_spbm_i_sid_all.txt", "show_i_sid.txt",
                 "show_vlan_i_sid.txt"):
        shutil.copy(FIXTURES / "voss" / name, device / name)
    (device / "show_dvr_interfaces.txt").write_text(
        "                                                              "
        "                          Admin        SPBMC      IGMP\n"
        "Interface       Mask           L3ISID     VRFID    L2ISID     VLAN"
        "     GW IPv4          State        State      Version\n"
        + "-" * 120 + "\n"
        "10.20.7.1       255.255.255.0  3700040    40       2700040    300"
        "      10.20.7.1        enable       disable    2\n"
        "\n1 out of 1 Total Num of DVR Interfaces displayed\n")

    fabric = FabricState()
    collect_dvr("dvr-01", OfflineRunner("dvr-01", tmp_path), fabric)
    assert fabric.dvr_errors == []
    assert fabric.dvrs_ok == ["dvr-01"]
    assert fabric.isids[2700040].cvids == {300}
    assert "dvr" in fabric.isids[2700040].sources


def test_losing_the_whole_dvr_table_does_not_read_as_one_bad_row(tmp_path: Path):
    """The wording is the fix. The table-level failure arrived as a skipped
    line with no text, and was reported as "a row could not be read … ''" -
    so 61 lost interfaces looked like one unreadable line, the fabric-wide
    I-SID read still set `dvrs_ok`, and the run carried on and planned.
    """
    device = tmp_path / "dvr-01"
    device.mkdir()
    # a table whose header has none of the expected columns: the same shape of
    # failure as an unknown spelling, without pinning one spelling as broken
    (device / "show_dvr_interfaces.txt").write_text(
        "=" * 60 + "\n            DVR Interfaces\n" + "=" * 60 + "\n"
        "WHO     WHAT      WHERE\n" + "-" * 60 + "\n"
        "a       b         c\n")

    fabric = FabricState()
    collect_dvr("dvr-01", OfflineRunner("dvr-01", tmp_path), fabric)
    assert not [rec for rec in fabric.isids.values() if "dvr" in rec.sources]
    message = fabric.dvr_errors[0]
    assert "WHOLE" in message
    assert "not one row, the table" in message
    assert "Do not plan from this run" in message
