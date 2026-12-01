# Follow-ups

Work that is understood but waits on something, most important first. Each
says what it waits on; the device output is listed in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md).

## 1. The MAC check on flex-UNI new switches: confirm on real gear

**Waits on:** C5 from work: a `LOCAL` row of `show i-sid mac-address-entry`.
The GNS3 image cannot learn one (round 6).

Built (decision `docs/decisions/0014`): `migration-check` and `--mac-baseline`
read the I-SID FDB through fabric-weft's `parse_isid_mac_entries` (branch
`isid-fdb` of fabric-engine-parser) and match an untagged flex-UNI MAC to its
old VLAN by I-SID. The pairs come from the switches' `show vlan i-sid` and the
cabling sheet's `VLAN -> I-SID` column, or `--isid-map VLAN=ISID`. The header and
a NON-LOCAL row are real; the LOCAL row is doc-derived. When C5 arrives: add it as
a fabric-weft fixture and to `tests/test_mac_flex_uni.py`, and fix whatever differs.

Since 2026-12-01 the **collection** reads that table through the same library
call (`collectors/switch.py:_read_isid_fdb`, D27), so one capture now settles
both paths. Its `learned` + `LOCAL` filter is the part no capture has proved:
six of the seven captures are empty or NON-LOCAL.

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
  `--mac-snapshot` is the way today. Since 2026-12-01 fabric-weft **can** read
  that command (`parse_port_fdb`, decision 0026), so the blocker is now only in
  `migration_check`: its Fabric Engine adapter reads `show vlan
  mac-address-entry`, and `mac_check.unreadable_baselines` names a baseline that
  has `fdb-entry` instead. Teaching the adapter the second command would close
  this item without any new capture - the two tables are the same FDB, the
  per-port one without `Port-cpp`.
* **`show spanning-tree mstp port-role`** has no parser and nothing asks for one.
  `tools/weft-sweep.py` lists it every run, which is the point of the list.
