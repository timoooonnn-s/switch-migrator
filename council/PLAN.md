# Plan

Owner: the Chair. The single source of truth for what happens next.
Revised 2026-11-19 after round 1 answers. Decisions referenced as D1–D8
(`DECISIONS.md`), questions as R1–R20 (`OPEN-QUESTIONS.md`).

## Target workflow

```
collect ──▶ facts ──────────────▶ plan ─────────────▶ render ──────────────▶ verify
 old switches    switch facts        allocator (D2)       per NEW switch:          against the plan
 new switches    + AixBOMS import    + human pins         I-SIDs, ports, MLTs (D3) against the sheet
 DvR fabric      + reconciliation    + validation         rack sheet, engineer
                   (D5/D37)                                sheet (D6), verify cmds
```

Three verbs for the field engineer: **collect**, **plan**, **verify**.
`render` runs as part of `plan` and on demand.

## Phases

Each phase ends with something usable on a real migration, tests green.

### Done 2026-12-01 — the command catalogue, and what it found (D35)

Every command either package can send is in a data file read by the code
(`switch_migrator/commands.toml`, `migration_check/commands.toml`), printed by
`switch-migrator commands` / `migration-check commands` and by menu key `l`, and
pinned to the code in both directions by `tests/test_commands_catalogue.py`. The
dispatch stays in Python and that is the decision, not an omission (D35). The
read-only gate is now one function both a config override and the catalogue pass.

What the exercise turned up, all of it in hand-maintained prose nobody had
re-read:

* `--dry-run` had **never** listed the per-port FDB fallback, while
  `_collect_vlan_fdb`'s docstring claimed for months that it did. The preview
  now appends it from the catalogue, with `<PORT>` where the port goes.
* REFERENCE.md's command table had the DvR controller at 5 commands when it is
  7, and was missing four reads added since it was written. The table is gone;
  the reasoning around it stayed.
* A test fixture for the MAC cap was a made-up FDB header no switch prints.

Also done the same day, each with its own test:

* **`_collect_vlan_fdb` reads through fabric-weft** (`parse_port_fdb`, D27's
  compare-first rule re-run first: six inputs, zero differences). The per-port
  fallback deliberately still uses the local shape-guessing parser, because
  nobody has ever captured that form - the one line of the swap left undone, and
  said so in `docs/FOLLOW-UPS.md`. Output that holds MACs and yields no records
  is now a warning naming what is lost.
* **The MAC check reads a per-port-FDB baseline** (`docs/decisions/0015`),
  closing follow-up 4 with no new capture. The missing `TUNNEL` column is
  recorded as a problem on the device rather than assumed away.
* **`tools/weft-sweep.py` checks the switch's own row count**, the oracle a
  golden file cannot be (fabric-weft 0026). All 150 captures here pass, and so do
  the library's 750. The oracle itself has a test, because its failure mode is
  silence.

### Done 2026-11-25 — review round 2 (D12)

Extract leaves out ZTP-owned lines, ERS draft numbering by stack unit and
access range, I-SID worksheet without pre-filled choices, version check,
stable port IDs across re-plans, the three verbs. Lint and types at the
strictest setting with no suppressions. Still open: the PortState split (now
planned for phase 2, see D12).

### Done 2026-11-23 — migration-check integrated (D9)

`--mac-snapshot` (baseline on the collection's own sessions), `--mac-baseline`
on the verification, `--mac-watch`, menu options 2 and `v`, dry-run, README.

### Phase 0 — fix what is wrong today — **done 2026-11-23**

All six items below are in, each with a test that fails on the code before it
(8 new tests; 433 pass). Found on the way, now a follow-up: **ERS LACP state is
never read**, so on ERS→FE every MLT comes out "LACP unknown" (honest, but
manual). Needs a real ERS capture with an LACP trunk (C3) before it is parsed.

Small, separate commits on the existing code:

1. `--generate-mlt`: stop switching LACP on for every MLT — carry the old
   LACP state (add it to the sheet), never invent it.
2. `--generate-mlt`: a single-member SMLT is the standard server design, not a
   problem — no warning when the MLT is an SMLT.
3. Cabling sheet: sort ports numerically (faceplate order), not as strings.
4. Configured port names on the sheets: VOSS `name`, ERS `name port`.
5. Rename `PortState.description` → `media`.
6. Add the AixBOMS-free half of the rack sheet (D6) so the techs get a
   printable sheet now.

**Done when:** each fix has a test that failed before it.

### Phase 1 — the migration plan — **done 2026-11-24** (D2, D10)

`--plan` / menu option 5: allocator, validator (double-booked, uplink port,
partly pinned, overflow), plan sheets, pins from an edited sheet, Done column,
rack sheet listing unused ports. Not done from the list below: step 1 (the
PortState split, see D10) and a YAML plan file (replaced by the sheet, D10).
**Done when** still needs its real test: one real old switch (C3).

1. Split `PortState` into facts / derived / plan (D7).
2. `model/plan.py`: `MigrationPlan`, `Attachment` (dual-/single-homed /
   infrastructure), `PortMove`, with provenance per decision.
3. The allocator (D2) with the port layout of each new model (R1).
4. The validator: double-booked port, SMLT leg on one peer, reserved port
   used, pair full.
5. Plan file (YAML) + read-back from the Excel sheet; pins respected.
6. `workflow/collect.py` and `workflow/plan.py`; CLI and menu both call them.

**Done when:** one real old switch (C3) produces a plan you would accept
with fewer than a handful of manual changes.

### Phase 2 — AixBOMS — **built 2026-12-03** (D37)

`switch_migrator/aixboms.py`, `--aixboms <file|folder>`.

1. Importer (D5): xlsx + csv, value classification, side detection, TX/RX
   merge, unplaced rows. **done** - and the export turned out to repeat the
   whole tree from each level as well as splitting the strands, so one link
   arrives six times. The first job is dedupe; D5 had not assumed that.
2. Reconciliation. **done, and in both directions** - the field engineer's
   rule, "whichever source lists more has the right to be checked". A
   `DOC ONLY` link does not become a plan attachment: the switch has nothing on
   the port, so there is nothing to move. It is a finding that sends a person
   to the rack, which is what that case actually needs.
3. Rack sheet gains patch cable numbers and AixBOMS names. **partly** - the
   documented name is on the Cabling tab's `End device` (D6's order) and
   `Rack (old)` arrives filled, which no switch could ever fill. The patch
   cable numbers are read and written to `aixboms-<stamp>.txt` but are **not**
   a Cabling column: it is A4 installer paper and the ten columns fill the page
   (D21/D22). Putting them on it means dropping something else, which is the
   engineer's call, not this tool's.
4. ~~The **"AixBOMS changes" list** (D5's second half).~~ **cancelled** (D38).
   R17's answer was that it is not wanted: the Cabling tab already is that
   list, and the DC techs who maintain AixBOMS own it and have their own rules.
   The patch cable numbers are read and reported; whether they belong on the
   Cabling tab is idea I1 (`docs/IDEAS.md`).

**Done when:** ~~C3 + C5 of the same switch reconcile~~ **met on 2026-12-03**
with C3 and C4 of the same switch: 16 links read from 170 rows, every row
placed or counted, and the disagreement reported both ways (6 ports the switch
has and the export does not, 2 the other way).

### Phase 3 — config per new switch — **built 2026-11-25** (D3), **corrected against production 2026-12-03** (D36)

`config/new/<switch>.cfg` from every `--plan`.

**2026-12-03:** C2, C4 and C6 arrived, and the generated file was wrong in six
places - most of them in the MLT member port, which had four of its twelve
lines. Now settled by a real switch: the member-port block (`no flex-uni
enable`, `untagged-frames-discard`, `encapsulation dot1q`, `default-vlan-id 0`,
`timeout-time short`, the hygiene set, and the bare `y` the `(y/n)` prompt
eats), the two hygiene sets, the paste order (member ports then the MLT, per
MLT; one block per port instead of two phases), the 4xx/`f1nn` naming with a
zero-padded port, and auto-sense off becoming opt-in. **Nothing is marked
[UNVERIFIED] any more**: C6 carries `untagged-traffic mlt <id>` verbatim.

**2026-12-04:** the platform-VLAN form (**R9**) is answered - *never*, every
DC leaf is flex-UNI I-SID throughout - so it closed with no code and no
renderer option (round 8 of
[OPEN-QUESTIONS.md](OPEN-QUESTIONS.md#r9-second-half-when-is-it-platform-vlan-config-on-a-flex-uni-dc-leaf--never-closed-2026-12-04),
D3 amended). Golden-file tests exist against the production captures, so C2's
item is closed too.

**2026-12-05, re-stated after reading the code:** the baseline check is
**built**, and not as the "subtract a stored capture" design D3 drafted. It is
`--preflight`, which reads the new switch *live* - port table, MLTs, I-SID
endpoints, running-config, auto-sense - and reports before the paste: a port
that runs IS-IS or that auto-sense has made a fabric link is an **ERROR**, an
MLT id that already exists with other members is an **ERROR**, a port already
up with a neighbour or already carrying an I-SID is a **WARN**, an I-SID the
file would create that already exists is a **NOTE** (it is extended, which is
fine). The generated file stays complete and idempotent rather than being
subtracted, which is what keeps it re-pasteable.

So **nothing is blocked on C1.** What C1 still buys is *evidence*: the lab node
is factory default, and nobody has seen what this DC's ZTP actually leaves
behind. It is a verification capture - a golden fixture for a path that exists
- not an enabler. Phase 3 is complete and in use; C1 would confirm it.

### Phase 3 — config per new switch (needs R9–R12, C1, C2) — original list

1. Conventions and access-port profile from `port-preparer` (D4). **done**
2. Renderer: I-SID services, port blocks, MLT/SMLT (D3, corrected in D36).
   **done** - "phases I/II" was the original design and is gone: the DC pastes
   one block per port.
3. Baseline check against C1. **built** as `--preflight` (live read, not a
   stored baseline); C1 would verify it, not unblock it.
4. Golden-file tests from C2. **done** (D36).

**Done when:** the rendered file for one new switch matches what you would
have typed, line for line, apart from documented differences.

### Done 2026-12-05 — what the switch said, and three silent gaps (D39-D43)

Built with no input from the engineer, on their instruction, after the staleness
sweep found that everything else left on the three lists needs a capture from
the estate:

* **`check-paste`** (D40), a new offline verb: the session log of a paste in,
  what the switch refused in its own words out - plus, with the generated
  `.cfg`, every statement that never echoed at all. That is the one failure
  `--check-config` cannot see: a `(y/n)` question eats the line after it, and a
  line that never ran leaves nothing behind to find. Against the two 9.4 lab
  logs it reports five refusals on the first paste and none on the second,
  which is D36 derived from the log alone.
* **a snapshot says how old it is**, and warns past seven days (D41) - **C4.5
  answered**. `snapshot_stale_days` in config.yaml, `0` to turn it off.
* **`--check-config` compares the global level** for `vlan create` /
  `vlan members` / `vlan i-sid` and nothing else (D42) - **idea I2's cheaper
  half**. A platform VLAN typed during a window used to be invisible rather
  than merely EXTRA. R9's answer (a DC leaf is I-SID throughout) is what makes
  it a finding.
* **the Plan notes say which model the plan assumed** (D43), first row, by port
  count and uplink count and to which switches by name. D30 is unchanged; what
  it left silent is now a sentence on the paper.

**2026-12-06, on the engineer's go-ahead:** **`--check-config --adopt`** (D44)
writes the divergence out per switch - `config/adopted/<switch>.adopted.txt` -
sorted into what can be folded into config.yaml, what needs a decision first
(the global level: a platform VLAN R9 says should not exist), and what must
never be adopted (the fabric's `isis` / auto-sense lines and link state).
Measuring the real EXTRA list first is what shaped it: the 2026-12-02 review
had called this "one file over a computation that is already performed", and
the lab node's list turned out to include `isis enable` on a port auto-sense
had made an NNI - which folded into a UNI port's config is IS-IS on a server
port. The filter is the feature. **Idea I2's remaining half** - the tool
carrying a change forward by itself - is unchanged and still unasked-for.

**2026-12-06, same session:** **five leaks in the anonymiser** (D45), found by
sweeping the files this tool *writes* rather than the ones it reads - which is
what D28's sweep had done. The device name was in the file and not in a shape
any learner reads: a config-mode prompt in a paste log, a hand-named capture's
file name, our own generated headers and the SMLT peer and old switches in
their prose, the **far end** of every link in a generated config's per-port
comments, and - the serious one - a whole running-config inside one JSON string
of a `--save-snapshot --extract-config` file, whose `\n` escapes made every
line-anchored pattern blind to it: it came out with the switch's name, its
location, its contact and two RADIUS keys in clear. Four of the five came out
under a review list that reported nothing, because **the read-back looks for
the values that were learned**. The sweep is now a test over one run with every
output flag on.

**2026-12-06, on the engineer's instruction to audit it:** `--extract-config`'s
header claim - *"device identity & secrets are NOT here"* - measured over all
eight VOSS captures (**D46**). Secrets, addresses and the fabric identity: not
there, and now pinned by a parametrised test instead of by the argument that
they live in sections we never emit. Identity: there twice. VOSS prints
`interface mgmtEthernet mgmt` and an addressed `interface Vlan N` inside
sections the file *does* keep - so the claim's own first example was never
covered, and a switch with an OOB address would have had it carried out of the
building. Both are dropped by name now. And the file keeps every port, MLT,
VLAN and I-SID name on purpose (one fixture names a port after the neighbouring
switch), which is what makes it useful - so the header now says it is not
anonymised and names the command that fixes that.

**2026-12-08:** the audit continued into `profiles.py` (**D47**) - promise
enforced reading, not writing: `save_profile` wrote any key the caller passed,
including one `load_profiles` then refuses, which takes the whole file down.
One `KNOWN_KEYS` list for both ends now, which also makes *"nothing in a
profile is ever a credential"* a property of the format rather than of its one
caller. The generated new-switch config got D46's `NOT ANONYMISED` line as
well: it names more devices than either file that already had it - the switch,
the old switches, the SMLT peer and, per port, the far end.

**2026-12-13:** the bundle (**D48**). fabric-weft grew ERS/BOSS and Junos
parsers with three capture sets; on the engineer's call those stay home, and
the two test modules that read them by name stay home with them. Running
`pytest` in the unpacked `vendor/fabric-weft` for the first time - the thing
the arrangement exists for - showed nine failures, all missing fixtures: four
more capture sets that shipped tests read by name were in neither repository's
list, and the read-only-guard test reads a data file out of a `tools/` the
bundle ships nothing from. Fixed here, and a test now unpacks a bundle and runs
that suite (665 passed). The library's own bundle has the same hole and that is
its own repository's call.

### Done 2026-12-14 — two production switches, five bugs (D49)

The engineer captured an ERS 5952GTS stack (BOSS 7.9.4) and a VSP-7520 DC leaf
(Fabric Engine 9.4.2.0) - the first production capture of either release family,
and **capture C5** among them. Nothing needed building; five things were already
wrong and invisible:

* **the anonymiser kept a dotted quad in brackets as a software version**, so a
  session log's `host (10.x.y.z) as <login>` header carried the switch's
  management address out in clear - and, by the run-wide consistency rule, every
  other occurrence with it. The word in front decides now.
* **a `learned` + `LOCAL` I-SID FDB row names a BINDING** (`u:1/9`,
  `u:MLT-408`), not an interface, so every MAC a flex-UNI leaf learned itself
  landed on no port - in the collection, the baseline and the night's
  comparison. `IsidMacEntry.endpoint` is what all three read now.
* **a wrapped `show i-sid` row with `-` above lost the entire I-SID**, service,
  name and the only record of its two flex-UNI ports.
* **`gbic-info` threw the stack unit away**, so two 10G fibre uplinks printed as
  RJ45 on the cabling sheet.
* **`show mac-address-table` threw it away too**: 56 access-port MACs of a
  stack filed under keys nothing matches.

Also: two of the library's ERS parsers could not read the capture at all
(a `MODE Legend:` trailer, a SPEED with its unit). Neither has a consumer here.

**Not settled, and now known not to be:** follow-up 2. The ERS box is a stack -
`show ist` / `show smlt` / `show slt` are not valid commands on 7.9.4 and LACP
is off on every port - so B1 still wants an IST pair. One more leak was found and
**decided the same day**: `show lldp neighbor` carries a third party's name and
service id in a PortDesc the anonymiser neither masked nor reported. It is
masked whole now, knowing that the same field on a switch-to-switch link carries
the neighbour's model and far-end port and loses those too. Adding the field to
the library's ERS parser then turned up three more things 7.9.4 does that it
could not read.

### Phase 4 — verify against the plan

1. `--verify-migration` reads the plan, not only the sheet.
2. ~~AixBOMS changes list (D5).~~ **cancelled 2026-12-03** (D38) - see phase 2.

~~Phases 2 and 3 can swap, depending on which input arrives first.~~ Both
arrived on the same day and both are built; phase 2's last item was dropped
rather than done, which is also a way for a phase to finish.

## Not now

Office/branch (D1). Anything in D8. Writing to devices.
