# Follow-ups

Work that is understood but waits on something, most important first. Each
says what it waits on; the device output is listed in
[CAPTURE-REQUESTS.md](CAPTURE-REQUESTS.md).

Everything here is **decided and designed**. Something that might be worth
building but has not been decided goes in [IDEAS.md](IDEAS.md) instead, so this
list stays a list of work rather than a list of maybes.

**Last verified against the code: 2026-12-14.** An entry here records what was
true when it was written, and the code keeps moving - in two days three entries
turned out to describe gaps that had since been closed (C1's baseline check,
C4.4's LACP key, C4.5's `--changes-since`), each still listed as blocking.
Re-reading this list against the code is therefore part of the work, not
tidying: a stale "waits on" makes real work look blocked and sends somebody to
ask for a capture nobody needs. What the 2026-12-05 sweep found is recorded in
`council/OPEN-QUESTIONS.md` under "the staleness sweep".

## 1. ~~The MAC check on flex-UNI new switches: confirm on real gear~~ — **C5 arrived 2026-12-14, and the path was broken** (D49)

**Was waiting on:** C5 from work: a `LOCAL` row of `show i-sid
mac-address-entry`. The GNS3 image cannot learn one (round 6).

It arrived (`tests/fixtures/voss_942_prod`, a production VSP-7520 on 9.4.2.0,
3278 rows, three of them `learned` + `LOCAL`) and the doc-derived fixture was
wrong about the one thing it existed to pin. **A LOCAL row does not name an
interface. It names the binding** - `u:1/9`, `u:MLT-408`, `c695:MLT-401` - the
same spelling `show i-sid` uses. All three readers matched that against
`Port-1/7` / `MLT-403`, found neither, and put every MAC a flex-UNI leaf learned
itself on no port at all. `IsidMacEntry.endpoint` is what they read now;
`tests/test_mac_flex_uni.py::test_the_real_local_rows_name_a_binding_not_an_interface`
pins it on the capture. Nothing is left waiting here.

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
**Still waits on it after 2026-12-14** (D49): the ERS capture that arrived is a
two-unit STACK, not an IST pair. `show ist`, `show smlt` and `show slt` are all
`% Invalid input detected` on BOSS 7.9.4 - the caret sits just past the word, so
each wants a subcommand this tool does not send - LACP is `off` on every port by
running-config, and the box's one trunk is static. So none of the three
questions below moved.

**One sentence of this entry was stale and is withdrawn:** "ERS LACP state is
never read, so on ERS→FE every MLT comes out LACP unknown" (Phase 0). It is
read, from the running-config, by `_apply_ers_lacp` and
`_apply_ers_aggregation`, and on this capture they correctly report
`lacp=False` for its one MLT. What is *not* read is `show lacp aggr` /
`show lacp port`: the tool does not send either, and this capture is the first
and only sample of both. Whether to send them is undecided - with LACP off
everywhere they add nothing the running-config did not already say, so it waits
on B1 too.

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

* **The production VSP-7520 capture cannot go through the pipeline** - it is
  **partial**. Seven of the collector's commands are missing and two of those are
  fatal: `show interfaces gigabitEthernet` (every variant, so there is no port
  state at all) and `show vlan i-sid`. `show virtual-ist` and
  `show lldp neighbor` are missing too, which disables uplink detection. The
  `MLT 401/402: lists VLAN(s) that no member port carries` warnings on that run
  are cascades of the missing port state, not defects.

  So the most realistic capture in the tree is the one the pipeline has never
  processed, and `tests/test_end_to_end.py` still runs on the small bundled
  `voss`/`ers` sets. `ers_794_stack` is complete by contrast - nothing missing
  against the `ers` set - which is why its collector run worked.

  *Waits on* `show interfaces gigabitEthernet state`, `show vlan i-sid`,
  `show virtual-ist` and `show lldp neighbor` from that same 7520. The first of
  those also settles whether the switch lists the insight port at all.

* **A banner PRINTED at login is neither masked nor reported.** In a
  running-config a banner is masked whole, both spellings - that part works and
  is now pinned by a test. Printed at login it is prose between two rules of
  asterisks with no keyword in front of it, so nothing substitutes it, and the
  review list does not report it either, because it scans for identity-*shaped*
  text and a sentence has no shape. A line of the same banner with a colon in it
  (`Site contact: ...`) IS reported, which is what made the old claim - "the
  review list is what makes that visible" - look true for weeks. Corrected in
  the module docstring and in section 2b of
  [ANONYMIZING.md](ANONYMIZING.md) on 2026-12-14.

  **Latent, not live:** no capture here is a session log, so no run has met one,
  and `--replace` is the answer until then. *Waits on* one real session log with
  its banner intact (`--save-raw` from any switch), to know what the fence
  around a printed banner looks like before widening the review list to report
  the prose above a session log's first prompt. Guessing at that fence either
  leaks or mangles a capture.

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
* ~~**A neighbour's `PortDesc` is not anonymised and not reported**~~ —
  **decided and done 2026-12-14** (D49). Masked whole, both spellings
  (`PortDesc` on ERS/BOSS, `PortDescr` on VOSS), on the engineer's call. The
  cost was taken knowingly: the same field on a switch-to-switch link carries
  the neighbour's model and far-end port, and those go too. Nothing in either
  tool reads `port_description`. The ERS capture's `show_lldp_neighbor.txt` is
  in both repositories now, and adding the field turned up three more things
  7.9.4 does that the library's parser could not read - see D49.

* ~~**`show interfaces gbic-info` is doc-derived** (B3)~~ — **answered
  2026-12-14** (D49). The real shape is in `tests/fixtures/ers_794_stack/`:
  `Unit 1` on a line of its own, a BARE port number under it, and the labels
  padded into columns (`GBIC   Type      10GB-SR`). Both of those were bugs -
  the unit was thrown away, so a stack's two 10G uplinks printed as RJ45 on the
  cabling sheet, and the padded labels meant no module's TYPE was ever read.
  `ers_doc_gbic/` stays: its colon-and-no-unit form is a release this capture
  does not cover.

* ~~**`1/s1`, the insight port, is not a port to the grammar - and one of them
  empties the whole list**~~ - **fixed 2026-12-14**, both halves. An element
  `expand_port_list` cannot read now loses **itself** and nothing else, with a
  `log.warning` naming it, so the loss is visible; and the insight port is
  **dropped rather than recognised**, on the second half of the question. The
  reasoning for dropping: nothing collects `1/s1`, so carrying it into a VLAN's
  member list would later read as a member port missing from the switch - a
  finding about a port nobody patches. Excluding it by name needs no capture to
  justify, which is why this did not wait on one.

  `is_port_list` stayed all-or-nothing, deliberately. Its one caller is the ERS
  continuation-line scan, where a wrong yes reads the next column as ports, and
  ERS boxes have no insight port.

  **The fix changes no output.** Both real lines were checked against every
  running-config fixture in the tree, old parser against new: `vlan members
  remove` takes members away rather than adding them, VLAN 1 is excluded anyway,
  and nothing reads `qos queue-profile` at all. It is a latent bug closed before
  it cost anything, not a wrong sheet corrected.

* ~~**`show lacp interface` on 9.4.2 has a `1/s1` row the library's parser
  refuses**~~ - **fixed 2026-12-14** in fabric-weft (its decision 0036). Its
  `PORT` token learned the `sN` form, so the insight port is a port there: the
  command went from 54 records, `complete=False` and five skipped lines to **55
  records, complete, nothing skipped**. Strict mode had been losing the whole
  command on every box with an insight port, a 5520 included. The capture is now
  a fixture with a golden, and the golden runs strict and allows no skipped line,
  so it is what holds the fix.

  Note the two repositories answer the question differently **on purpose**:
  fabric-weft reports what the switch printed, switch-migrator drops the insight
  port from a port list. A faithful parser underneath, a decision about relevance
  above it. Checked old against new over 974 captures in both trees - exactly the
  one capture changed, in both copies of it.

* ~~**`show mlt i-sid` has no parser**~~ - **written 2026-12-14** (fabric-weft
  0037), and it was not a missing parser but a **wrong dispatch**: `find_parser`
  matches the longest command and ignores the rest as arguments, so the capture
  went to `show mlt`, looked for its MLTID/IFINDEX/NAME/MEMBERS table and
  reported "no table with the columns" - a parse error for output that is
  perfectly well formed. Registering the three-word command fixes that.
  `MltIsid` mirrors `PortIsid` field for field but for `mac_suni`.

  The new records were cross-checked against `show i-sid` from the same switch
  seconds earlier: 7 endpoints, the same MLT ids, customer VIDs, VLAN, name and
  origin, row for row. That check is a test, and it is the one worth having - a
  column cut off by one still parses and still looks plausible alone.

  This is the second entry on the sweep's list that turned out to be "read
  wrongly" rather than "nobody needs it", which is exactly what its own docstring
  warns about. Worth re-reading the remaining two in that light.

* **`show lacp` has no parser at all.** It is in the new production capture and
  `tools/weft-sweep.py` lists it every run, which is what that list is for.
  Nothing asks for it yet. Note that the per-port `show lacp interface` IS
  parsed - this is the bare form, which prints the global LACP settings.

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
