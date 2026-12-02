# 0015 A baseline may hold the per-port FDB; it is read, with the caveat recorded

**Status:** accepted, 2026-12-01. Extends 0002 (snapshots are raw output in
switch-migrator's layout) and 0007 (lenient parsing, loud about it).

**Context.** `snap` writes `show vlan mac-address-entry` for a Fabric Engine
switch. switch-migrator's `--save-raw` capture of an **old VOSS** switch writes
`show interfaces gigabitEthernet fdb-entry` instead - the same forwarding
database, printed per front port. Because 0002 makes any such folder a valid
snapshot, those captures were loadable but their MAC table was not readable: the
adapter looked for a command that was not there, and every MAC of the device
dropped out of the comparison. switch-migrator warned about it up front
(`mac_check.unreadable_baselines`) and the follow-up list carried the gap as
item 4, waiting on a parser.

fabric-weft gained that parser on 2026-12-01 (`parse_port_fdb`, its decision
0026), together with the finding that the two tables are the same rows: the
per-port one leaves out the switch's own `Port-cpp` entries, and it prints no
`TUNNEL` column. Proved on two switches at matching timestamps - 12 rows against
18, the six being `Port-cpp`; and 0 rows against 4, all `Port-cpp`.

**Decision.**

* The Fabric Engine adapter reads `show interfaces gigabitEthernet fdb-entry`
  **when the snapshot has no `show vlan mac-address-entry`**, through
  `parse_port_fdb` (per 0006, the parser lives in fabric-weft). A folder with
  both is unaffected: the VLAN FDB is the fuller table and keeps winning.
* It is **read, never sent**. `PORT_FDB` is not in `COMMANDS`, so `snap` still
  asks for the one table that has everything. This is a fallback for reading a
  folder another tool wrote, and the command catalogue
  (`migration_check/commands.toml`) therefore does not list it - that file is
  what this tool *sends*.
* Reading it **records a problem on the device**, in the sense of 0007: the
  per-port table has no `TUNNEL` column, so a MAC learned over the fabric cannot
  be told from one on a local port. `remote_beb` is `None` for every entry from
  it, and the recorded note is what stops that `None` from being read as proof
  that nothing was learned over the fabric.
* switch-migrator's up-front warning stays but changes its claim:
  `mac_check.baselines_read_through_the_port_fdb` names the same folders and says
  the MACs *are* compared, with the missing column as the caveat.

**Why the caveat is acceptable.** A baseline of this shape is a switch being
migrated *onto* a fabric, which is not a BEB and has no tunnel to miss. Where one
does exist, the port carrying it is an uplink, and an uplink's MACs are not
compared at all (0004). The failure direction is also the safe one: a remote MAC
counted as local is expected back on a port it will not return to, which shows up
as a reported finding and not as a silence.

**Why not a `MacEntry` with `tunnel=None`.** That is fabric-weft's 0026 reasoning
and it holds here: one value for "the switch printed `-`" and for "this command
cannot say" is the silent wrong answer. The library keeps the two record types
apart; this package collapses them at the one point where it has to - building a
sighting - and records that it did.

**Evidence.** Real 9.4 lab captures of both commands from the same switch at the
same second, now fabric-weft fixtures. `tests/test_mac_port_fdb_baseline.py`
covers the four cases: the per-port table read when the VLAN FDB is absent, the
caveat recorded rather than a failure, no entry marked as behind another BEB, and
the VLAN FDB still winning when a folder has both.

**What this closes.** Follow-up 4's "old VOSS baselines for the MAC check" (D9),
without any new capture.
