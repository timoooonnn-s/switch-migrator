# Follow-ups

Work that is understood but waits on something, most important first. Each
says what it waits on; the device output is listed in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md).

## 1. The MAC check on flex-UNI new switches

**Waits on:** lab R6-1 (a `LOCAL` row of `show i-sid mac-address-entry`), and
your decision on where its parser lives (below).

Round 5 confirmed the table's header against a real 9.4 capture, character for
character, with a `NON-LOCAL` row in the expected columns. Only a MAC learned
on the switch's own port has not been seen.

The verification (`--verify-migration`) reads the I-SID FDB, so a server's
MAC on a flex-UNI port is found (`parse_isid_mac_table`, doc-derived rows).
The MAC check (`--mac-baseline`, `migration-check diff`) does not. Its Fabric
Engine adapter reads only `show vlan mac-address-entry`, and on a flex-UNI
leaf every end-device MAC is in the I-SID FDB instead. Today it warns when the
after side has ELAN endpoints (decision 0007), and every MAC comes out
"missing" or "elsewhere".

**Proposal.** `migration_check` keys a sighting by (MAC, VLAN), and a flex-UNI
sighting has an I-SID and often no VLAN (untagged traffic). So the adapter
turns an I-SID sighting into a VLAN sighting:

* the port's own c-vid for that I-SID, from `show interfaces gigabitEthernet
  i-sid` (already read);
* otherwise the old VLAN that I-SID served, from a VLAN↔I-SID map the caller
  passes in. switch-migrator has the pairs: the cabling sheet's
  `VLAN -> I-SID` column, or the old switches' bindings.

This needs a decision record (it extends 0005/0007) and a parser for the
I-SID FDB that `migration_check` can use. It imports nothing from
`switch_migrator`, and its Fabric Engine parsers come from fabric-weft
(decision 0006), which has none for this table. **Your call:**

* **in fabric-weft** (`parse_isid_mac_entries`): fits 0006, but it is a change
  in the other repository;
* **in `migration_check`**, as an exception to 0006 until fabric-weft has
  one: stays in this repository, but it's a second copy of a parser
  switch-migrator already has.

## 2. ERS aggregation from a real config

**Waits on:** B1 (an ERS IST pair's running-config with SMLT, SLT and LACP).

`ers_config` reads the IST, SMLT ids, SLTs and LACP from syntax in Nortel's
SMLT guide and Extreme KB 000118263 (`tests/fixtures/ers_doc_pair`). Unknown
until a real config is seen:
* whether the generated config prints `ist enable peer-ip … vlan …` or
  `ist peer-ip …` followed by `ist enable` (both are read);
* how `show mlt` lists a running LACP trunk that has no MLT bound;
* `lacp key … mlt-id …` on 4800/5900 releases.

Also: Avaya's ERS 5000 configuration guide says that series does not run LACP
over SMLT. If B1 shows a 5000-series pair, an "LACP over SMLT" plan entry on
it means the old side was static.

## 3. AixBOMS import

**Waits on:** C3 (an export of one switch, CSV and Excel).

Designed in council D5: classify values by shape, find our side of each row,
reconcile against LLDP, and list unplaced rows instead of dropping them.

## 4. Smaller

* **`lacp smlt-sys-id`** in `--preflight`: an LACP SMLT needs the same value on
  both peers. Waits on C4.1 (is it ZTP's?) and a config that shows how it
  prints.
* **LACP timeout**: the lab builds use `timeout-time short`; the generator uses
  the default. Waits on C4.7 (the company standard).
* **Old VOSS baselines for the MAC check** (D9): a `--save-raw` folder of old
  VOSS switches holds `fdb-entry`, which `migration_check` does not read.
  `--mac-snapshot` is the way today.
