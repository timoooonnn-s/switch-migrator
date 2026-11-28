# Follow-ups

Work that is understood but waits on something, most important first. Each
says what it waits on; the device output is listed in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md).

## 1. The MAC check on flex-UNI new switches

**Waits on:** lab R4-1 (a learned row of `show i-sid mac-address-entry`).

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

This needs a decision record (it extends 0005/0007), a parser of its own in
`migration_check` (it imports nothing from `switch_migrator`), and the row
format confirmed by R4-1. It should be built after R4-1, not before: the
format guess would otherwise sit in two packages.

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

## 3. Flex-UNI c-vids on an LACP MLT that is up

**Waits on:** lab R4-2.

The one generated combination not yet seen working: an LACP MLT carrying
`c-vid … mlt N`. Each part was accepted on its own, and the lab6 build had
LACP MLTs up as VLAN trunks. It stays `[UNVERIFIED]` in the generated header
until R4-2 shows it up.

## 4. Verifying the services of an MLT member port

**Waits on:** nothing. A design choice; small.

`show interfaces gigabitEthernet i-sid` lists port endpoints only. A `c-vid …
mlt N` endpoint is not on it (lab round 2: "4 out of 6"). So verification
cannot compare the I-SIDs of an MLT member port, and falls back to a note.
Options: read `show i-sid` (its MLT INTERFACES column), or the running-config
the check-config path already reads. The first costs one command on the new
switches and no secret.

## 5. AixBOMS import

**Waits on:** C3 (an export of one switch, CSV and Excel).

Designed in council D5: classify values by shape, find our side of each row,
reconcile against LLDP, and list unplaced rows instead of dropping them.

## 6. Smaller

* **`lacp smlt-sys-id`** in `--preflight`: an LACP SMLT needs the same value on
  both peers. Waits on C4.1 (is it ZTP's?) and a config that shows how it
  prints.
* **LACP timeout**: the lab builds use `timeout-time short`; the generator uses
  the default. Waits on C4.7 (the company standard).
* **A collection that crashes half-way** is reported unreachable and its
  partial data is dropped (`workflow/collect.py`). Keeping what was read would
  need the collector to hand back its audit when it raises.
* **Old VOSS baselines for the MAC check** (D9): a `--save-raw` folder of old
  VOSS switches holds `fdb-entry`, which `migration_check` does not read.
  `--mac-snapshot` is the way today.
