"""A baseline that holds the per-port FDB instead of the VLAN FDB (follow-up 4).

switch-migrator's `--save-raw` capture of an **old VOSS** switch holds
`show interfaces gigabitEthernet fdb-entry`. migration-check's own `snap` writes
`show vlan mac-address-entry`. Until fabric-weft could read the first
(decision 0026) every MAC of such a device dropped out of the comparison, and
`switch_migrator.mac_check` named the folder so a person would know.

It is read now. These tests are the terms on which: the same ports and VLANs as
the VLAN FDB, and one recorded problem per device saying what the per-port table
cannot say - it has no TUNNEL column, so a MAC learned over the fabric is
counted as local.
"""

from __future__ import annotations

from migration_check.model import Platform
from migration_check.platforms import read_device
from migration_check.platforms.fabric_engine import MAC_TABLE, PORT_FDB
from migration_check.snapshot import RawDevice, command_slug

# 9.4 output. Two end devices on a front port, one MLT entry the switch printed
# by NAME, the flag legend under the body, and the switch's own tally.
PORT_FDB_OUTPUT = """\
====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT
ID   STATUS     ADDRESS            INTERFACE  REMOTE
----------------------------------------------------------------------------------------------------
695  learned    00:11:22:00:00:01  Port-1/7      false
695  learned    00:11:22:00:00:02  Port-1/8      false
174  learned    00:11:22:00:00:04  MLT-35        true

c: customer vid   u: untagged-traffic

3 out of 3 entries in all fdb(s) displayed.
"""

# `show mlt`, in the real 9.4 column layout (narrowed to fit this file's line
# length - the parser cuts the columns by their header offsets, so the widths do
# not matter), so the MLT entry above resolves to its member ports the way a
# VLAN FDB entry's does.
MLTS = """\
====================================================================================
                                      Mlt Info
====================================================================================
                               PORT    MLT   MLT       PORT                    VLAN
MLTID IFINDEX NAME             TYPE   ADMIN CURRENT   MEMBERS       ORIGIN      IDS
------------------------------------------------------------------------------------
35    6178    MLT-35           trunk   norm   norm     1/1,1/2      CONFIG      174

All 1 out of 1 Total Num of mlt displayed
"""


def _device(**outputs: str) -> RawDevice:
    return RawDevice("old-voss-01", Platform.FABRIC_ENGINE,
                     {command_slug(command): text for command, text in outputs.items()})


def test_the_per_port_fdb_is_read_when_the_vlan_fdb_is_not_in_the_capture() -> None:
    state = read_device(_device(**{PORT_FDB: PORT_FDB_OUTPUT, "show mlt": MLTS}))
    learned = sorted((mac.mac, mac.vlan_id, mac.ports) for mac in state.macs if not mac.own)
    assert learned == [
        ("00:11:22:00:00:01", 695, ("1/7",)),
        ("00:11:22:00:00:02", 695, ("1/8",)),
        # the MLT is resolved to its member ports through `show mlt`, as the
        # VLAN FDB's entries are
        ("00:11:22:00:00:04", 174, ("1/1", "1/2")),
    ]


def test_reading_it_is_recorded_as_a_caveat_and_not_as_a_failure() -> None:
    state = read_device(_device(**{PORT_FDB: PORT_FDB_OUTPUT, "show mlt": MLTS}))
    about_the_fdb = [problem for problem in state.problems if PORT_FDB in problem]
    assert len(about_the_fdb) == 1
    assert MAC_TABLE in about_the_fdb[0]
    assert "TUNNEL" in about_the_fdb[0]
    # ... and it is a caveat, not the failure it used to be: the MACs are there,
    # and nothing says the VLAN FDB is missing, because it was not needed
    assert len(state.macs) == 3
    assert not [problem for problem in state.problems
                if MAC_TABLE in problem and "not in the snapshot" in problem]


def test_no_mac_from_the_per_port_fdb_is_marked_as_behind_another_beb() -> None:
    """There is no TUNNEL column to read one from. `None` is what the record
    says, and the recorded problem is what keeps that from being read as proof
    that no MAC was learned over the fabric."""
    state = read_device(_device(**{PORT_FDB: PORT_FDB_OUTPUT, "show mlt": MLTS}))
    assert {mac.remote_beb for mac in state.macs} == {None}


def test_the_vlan_fdb_still_wins_when_the_capture_has_both() -> None:
    """A folder with both is a migration-check snapshot of a fabric switch. The
    VLAN FDB is the fuller table - it has the TUNNEL column and the switch's own
    Port-cpp rows - so nothing changes for it, and no caveat is recorded."""
    vlan_fdb = """\
=======================================================================================================
                                               Vlan Fdb
=======================================================================================================
VLAN            MAC                                   SMLT
ID   STATUS     ADDRESS            INTERFACE          REMOTE   TUNNEL
-------------------------------------------------------------------------------------------------------
695  learned    00:11:22:00:00:09  Port-1/9           false    -

All 1 out of 1 entries in all fdb(s) displayed.
"""
    state = read_device(_device(**{MAC_TABLE: vlan_fdb, PORT_FDB: PORT_FDB_OUTPUT,
                                   "show mlt": MLTS}))
    assert [mac.mac for mac in state.macs if not mac.own] == ["00:11:22:00:00:09"]
    assert not [p for p in state.problems if PORT_FDB in p]


def test_a_capture_with_neither_still_says_the_mac_table_is_missing() -> None:
    state = read_device(_device(**{"show mlt": MLTS}))
    assert any(MAC_TABLE in problem for problem in state.problems)
    assert state.macs == ()
