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

**Waits on:** the user's go-ahead. The input arrived on 2026-12-03 (C3, CSV
only and deliberately so - "the content per se is the same"), so this is now a
feature waiting on a yes, not on a capture.

Designed in council D5: classify values by shape, find our side of each row,
reconcile against LLDP, and list unplaced rows instead of dropping them. What
the real export adds to that design (D36, and the shape is written out in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md)):

* the export is **hierarchical**, not flat - 170 rows for 16 links, each link
  appearing six times (three nesting levels x RX and TX as separate strands),
  plus 74 rows that are chassis-to-port children and not links at all. The
  importer's first job is dedupe, not classification;
* **our port** is the deepest non-empty `Von Kind*/Id` column matching
  `…s<NN>x<PP>`, which answers R14;
* **`End Elternidentität`** is the far end's rack position and is the
  `Link.location` D26 needs;
* **`End Port`** has no single format (`TX3b`, `CU15`, `e3aRX`, `SLOT`, `09`)
  and should be carried as text, not parsed;
* reconciliation has to be **bidirectional**. On the one switch where both
  sources exist, AixBOMS is missing 6 of the switch's 18 live LACP ports and
  has 4 the config does not present as servers. D5 only planned to report
  unplaced export rows; the user's rule is *"whichever source lists more has
  the right to be checked, just to be sure we don't miss an actual port"*, so
  both directions are errors.

## 4. Smaller

* **`lacp smlt-sys-id`** in `--preflight`: an LACP SMLT needs the same value on
  both peers. C4.1 is answered twice over - both production captures carry it
  (`lacp smlt-sys-id 02:00:05:52:94:67` on the leaf,
  `02:00:07:8e:22:be` on the 8404), so it is ZTP's / the pair's, and the
  running-config form is now known. What is still open is only whether
  `--preflight` should compare it across a pair it reads live, which it does
  today from `show lacp`.
* ~~**LACP timeout**~~ **done, 2026-12-03** (D36). `timeout-time short` is in
  capture C6 and on all 18 LACP member ports of the VSP-8404 being migrated, so
  the generator writes it. C4.7 is answered: the global `lacp enable` is already
  there on both production switches, so ZTP sets it and the generated file's own
  line is idempotent.
* ~~**Old VOSS baselines for the MAC check** (D9)~~ **done, 2026-12-01**
  ([decision 0015](decisions/0015-port-fdb-baselines.md)). A `--save-raw` folder
  of old VOSS switches holds `fdb-entry` and not `show vlan mac-address-entry`;
  the Fabric Engine adapter now reads whichever of the two the folder has,
  through fabric-weft's `parse_port_fdb` (its decision 0026). No new capture was
  needed: the two tables are the same FDB, the per-port one without `Port-cpp`
  and without the `TUNNEL` column. That missing column is recorded as a problem
  on the device rather than assumed away, and switch-migrator's up-front warning
  now says the MACs *are* compared
  (`mac_check.baselines_read_through_the_port_fdb`).
* **`show spanning-tree mstp port-role`** has no parser and nothing asks for one.
  `tools/weft-sweep.py` lists it every run, which is the point of the list.
* **The per-port form of `fdb-entry`** - `show interfaces gigabitEthernet
  fdb-entry <PORT>` - has never been captured, so the collector's fallback for
  releases that refuse the whole-box form still uses the local shape-guessing
  `parse_mac_table` rather than the library parser the whole-box path now uses
  (`collectors/switch.py:_collect_vlan_fdb`). fabric-weft declares the argument
  but matches the table on its `Port Fdb` title, and nobody has seen what the
  per-port form prints. Waits on a capture of it from any release
  (C2 in [CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md)).
