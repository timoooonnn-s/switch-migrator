# Follow-ups

Work that is understood but waits on something, most important first. Each
says what it waits on; the device output is listed in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md).

Everything here is **decided and designed**. Something that might be worth
building but has not been decided goes in [IDEAS.md](IDEAS.md) instead, so this
list stays a list of work rather than a list of maybes.

**Last verified against the code: 2026-12-05.** An entry here records what was
true when it was written, and the code keeps moving - in two days three entries
turned out to describe gaps that had since been closed (C1's baseline check,
C4.4's LACP key, C4.5's `--changes-since`), each still listed as blocking.
Re-reading this list against the code is therefore part of the work, not
tidying: a stale "waits on" makes real work look blocked and sends somebody to
ask for a capture nobody needs. What the 2026-12-05 sweep found is recorded in
`council/OPEN-QUESTIONS.md` under "the staleness sweep".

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
* `lacp key … mlt-id …` on 4800/5900 releases. **C4.4 is answered as a design
  question (2026-12-05):** the key is free-form and *bound* to an MLT id by that
  global line (KB 000118263), `ers_config.lacp_key_mlt` reads it, and
  `collectors/switch.py:_lacp_bundles` uses it - falling back to
  `1000 + key` and saying so when a config carries no binding. What B1 settles
  is whether your releases print the binding, and in that spelling; the
  documentation covers stackable ERS in general, not these two models.

Also: Avaya's ERS 5000 configuration guide says that series does not run LACP
over SMLT. If B1 shows a 5000-series pair, an "LACP over SMLT" plan entry on
it means the old side was static.

## 3. AixBOMS import — ~~waits on C3~~ **built 2026-12-03** (D37)

`switch_migrator/aixboms.py`, `--aixboms <file|folder>`. See
[REFERENCE.md](REFERENCE.md#the-cabling-documentation---aixboms) for what it
does and `tests/fixtures/aixboms/README.md` for the evidence it was built on.
What is left:

* ~~**the "AixBOMS changes" list**~~ **cancelled 2026-12-03** (D38). R17 is
  answered and the answer was that it is not wanted: the Cabling tab already
  *is* the changes list, and the DC techs who update AixBOMS own that tool and
  have their own process. A second sheet saying the same thing in a different
  order is one more piece of paper to keep in step with the first.
* **a channelised port** (`2/1/1`) has no known AixBOMS spelling: `s<NN>x<PP>`
  carries a slot and a port and no third level. Such a port reconciles as
  `SWITCH ONLY`, deliberately, rather than being matched to `2/1`. *Waits on*
  an export that contains one.
* **a real `.xlsx` export.** The reader is the same column logic over openpyxl
  and is tested against a workbook the suite writes itself. C3 arrived as CSV
  on purpose ("the content per se is the same"), so this is nice-to-have.
* ~~**the order of the racks** (**R24**)~~ — **answered in full 2026-12-04 and
  done.** The DC is a table, the letters of `ua12` are the row and the number
  is the position along it, and *"near each other in the U* row is more
  important than the numbers"*. `plan._location_key` sorts row-major with the
  digit runs read as numbers, so the walk no longer depends on every rack
  number being typed with two digits. Nothing left waiting. Details in
  [../council/OPEN-QUESTIONS.md](../council/OPEN-QUESTIONS.md#r24-how-the-rack-names-work--offered-by-the-engineer-answered-in-full-2026-12-04).
* **the second source for `Link.location`.** Today a link the export does not
  cover falls back to the old vIST pair's name. That is right far more often
  than not, but a run with a partial export now mixes two kinds of locality
  group in one allocation. Nothing has gone wrong with it; it is worth
  watching on the first real plan that uses an export.

## 4. Smaller

* **`lacp smlt-sys-id`** in `--preflight`: an LACP SMLT needs the same value on
  both peers. C4.1 is answered twice over - both production captures carry it
  (`lacp smlt-sys-id 02:00:05:52:94:67` on the leaf,
  `02:00:07:8e:22:be` on the 8404), so it is ZTP's / the pair's, and the
  running-config form is now known. ~~What is still open is only whether
  `--preflight` should compare it across a pair.~~ **Nothing is open (checked
  2026-12-05):** `preflight.check_pair` already compares the value across the
  two peers of a vIST pair, and `_smlt_sys_id_findings` already refuses an LACP
  SMLT on a switch that has none. This entry outlived its work - struck through
  rather than deleted, so the sweep that found it leaves a trace.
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
