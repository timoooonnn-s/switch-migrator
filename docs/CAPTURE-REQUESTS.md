# What the tool still needs from you

**Everything open, in one list — 2026-11-30.** Nothing below is blocking the
work; each item unblocks one thing that is currently a guess. The decisions take
a sentence each and need no device, so they are first.

**One decision is left in that first table (2026-12-05): R18, and it blocks
nothing** - see its row. C4.4 and C4.5 were answered without you, from
documentation and from what the code already did (D39-D41). Everything else
this tool still wants is **output from a switch**, in the tables below: no
amount of work here substitutes for one capture of real ERS gear (**B1**).

## Decisions — no device, no capture, one line each

| # | The question | What it unblocks |
|---|---|---|
| ~~C4.4~~ | ERS servers with LACP: is the **LACP key** an MLT id, or free-form? | **answered from documentation 2026-12-05, no decision needed:** free-form, and *bound* to an MLT id by a global `lacp key <key> mlt-id <mlt>` line. `parsers/ers_config` already reads that binding and the collector already uses it. What is left is **B1** confirming the spelling on a 4800/5900 release |
| ~~C4.5~~ | How many days before a window is the plan made, and is a fresh read of the old switches allowed on the night? | **answered 2026-12-05 without you** (D41): `--changes-since` was already built, and the staleness policy is now **seven days** - a week is the shortest period in which a DC port can move without you hearing about it, prep starts weeks before a window so one or two days must stay silent, and `snapshot_stale_days` in config.yaml is there because the number is a guess at your change cycle. A warning, never an error, and it names `--changes-since` as the way to find out what moved |
| R18 | Which RHEL, and is the package index PyPI or an internal mirror? | **neither half blocks anything (2026-12-05).** The RHEL *major* version is not used anywhere - the one RHEL-sensitive note (paramiko vs system crypto policy) already covers 8 and 9. PyPI-vs-mirror is a fact about your network that only you can state, and D13 already mitigates it with `--no-index` everywhere; a mirror would close it *for good*, which D13 records as your action |
| ~~R14–R17~~ | AixBOMS columns: the exact shape of `switch(unit)x(port)`; one row per fibre strand or per link; do patch panels get their own rows; who updates it after a migration | **all answered 2026-12-03** - R14–R16 by the export itself (D37), R17 by cancelling what it blocked (D38). **R24** took its place: how the rack names work |

## Captures from work — one folder per switch, anonymised first

### Arrived 2026-12-03 — C2, C4, C4.7, C6, R21 and C3

The first production captures. What they found is **D36**; what is left is the
table below. Six defects, each in a place the suite was green over, and the two
parts that had never met a real switch were the two that were broken: the DvR
parser could not read a real Controller's header at all, and an MLT member port
was generated with four of its twelve lines.

| # | What arrived | What it settled |
|---|---|---|
| **C2 / C4** | A finished production DvR leaf (VSP-7400-48Y-8C, 9.1.2) and the VSP-8404 (8.10.9.0) the next migration moves, both `show running-config`, anonymised | the standard by example: the access-port set, `vlan mlt` and LACP-keyed membership on the legacy side, `lacp smlt-sys-id` and the global `lacp enable` on both |
| **C4.7** | both of the above, plus C6 | `timeout-time short` IS the standard (C6 and all 18 LACP ports of the 8404); the global `lacp enable` is already set on both switches |
| **C6 / R21** | the MLT and port blocks in four shapes - tagged/untagged × MLT/no MLT - pasted verbatim | `plan.port_lines` is no longer a guess. `edge-port true` is out (R21 was right to suspect it), `bpduguard` is in, `slpp-guard` stays, `untagged-frames-discard` and `no flex-uni enable` were missing entirely, and the paste needs its own `y` |
| **(new)** | the real header of `show dvr interfaces` from a 9.1 Controller | it spells the gateway column `GW IPv4`, not `GW-IPV4`, and nothing had ever read a real one |
| **C3** | AixBOMS export of the 8404, **CSV only** (deliberate: "the content per se is the same") | the importer, built the same day as **D37**: `--aixboms`. It answered R13-R16 and is kept as a fixture (`tests/fixtures/aixboms/`) - the shape is below |

**What the AixBOMS export shows**, which D5 did not assume and the importer has
to handle:

* it is **hierarchical, not flat**. 170 rows for 16 links: each link appears
  **six times** - once at each of three levels (chassis, slot, port) × RX and TX
  as separate strands. 74 rows are not links at all but the chassis-to-port
  child rows (`Von Port` = `x01`, `DSUB`, `MGMT`);
* **our port** is the deepest non-empty of `Von Kind3 Id` / `Von Kind2 Id` /
  `Von Kind Id` / `Id` that matches `…s<NN>x<PP>` - so `vsp-8404s01x10` is
  `1/10` (this answers R14);
* **`End Elternidentität`** is the far end's rack position (`zx-31.ue05`,
  `zx-31.uf10`), which is the `Link.location` D26 needs. Levels 2 and 3 are
  populated on about half the rows;
* **`End Port`** has no single format: `TX3b`, `RX11b`, `CU15`, `e3aRX`, `SLOT`,
  `09`. It cannot be parsed into a port id and should be carried as text;
* **it disagrees with the switch in both directions.** Of the 8404's 18 live
  LACP ports, **6 have no AixBOMS row** (1/4, 1/8, 1/18, 2/2, 2/4, 2/7); and
  AixBOMS has **4 ports the config does not present as servers** (1/23 and 2/23,
  which are MLT 1's members, plus 2/6 and 2/24). The user's instruction:
  *"whichever source lists more has the right to be checked, just to be sure we
  don't miss an actual port"* - so the importer owes **errors in both
  directions**, not only D5's unplaced rows.

| # | What | What it unblocks |
|---|---|---|
| **C1** | A new FE switch fresh from your ZTP: `show running-config`, `show sys-info`, `show interfaces gigabitEthernet state`, `show isis interface`, `show interfaces gigabitEthernet auto-sense` | **nothing is blocked on it** (2026-12-05): the baseline check is built as `--preflight`, reading the switch live. It would *verify* that path against a real ZTP'd box - which ports arrive NNI, and whether auto-sense is still on when a switch is handed over (`plan.auto_sense_off` is off by default since D36) |
| ~~**C5**~~ | ~~One production flex-UNI leaf's I-SID MAC table~~ | **ARRIVED 2026-12-14** (`tests/fixtures/voss_942_prod`, a VSP-7520 on 9.4.2.0). The `LOCAL` row does not name an interface, it names the BINDING (`u:1/9`, `u:MLT-408`), and all three readers found neither - so every MAC a flex-UNI leaf learned itself landed on no port. Fixed; D49 |
| **(DvR)** | the **full** `show dvr interfaces` of a Controller, unmasked or masked at fixed width | the fixture's rows are reconstructed: the capture was anonymised by replacing digits with `**`, which shortens values and shifts every column to their right. The header is real and is what the parser needs, so this is nice-to-have, not blocking |
| **B1** | ERS from work: one ERS **in an IST pair** with an LACP/SMLT server | **still open after 2026-12-14.** A production ERS arrived (`tests/fixtures/ers_794_stack`, a 5952GTS stack on BOSS 7.9.4) and it is a STACK: `show ist`, `show smlt` and `show slt` are all `% Invalid input detected` on that release and LACP is `off` on every port, so the IST spelling, a running LACP trunk's `show mlt` row and `lacp key … mlt-id …` are all still unseen (FOLLOW-UPS #2) |
| ~~**B2–B3**~~ | ~~a standalone ERS access switch, and `show interfaces gbic-info`~~ | **B3 answered 2026-12-14**: the real shape has `Unit 1` on its own line and a BARE port number under it, and the labels padded into columns - both of which were bugs (two 10G uplinks printed as RJ45 on the cabling sheet). D49 |
| **(AixBOMS, two small ones)** | an export as **`.xlsx`**, and any export holding a **channelised port** (`2/1/1`) | the XLSX reader is tested against a workbook the suite writes, not against AixBOMS; and `s<NN>x<PP>` has no third level, so a breakout port reconciles as `SWITCH ONLY` until an export shows how AixBOMS spells one (D37) |

**Answered on 2026-11-30, nothing more needed:** C4.1 (ZTP sets
`lacp smlt-sys-id`, so the generated file only names it and `--preflight` now
checks it, on each switch and across the pair), C4.3 (an off-convention I-SID is
reused and marked `[!]` - today's behaviour, confirmed), R6 (a downstream switch
is planned like any other link and flagged, `downstream_switch_patterns`), R22
part 2 (one model per window) and R23 (a new switch already in service).

**Answered on 2026-12-03, nothing more needed** (all from the engineer, with
the captures): the 4xx MLT rule needs no slot (**there is no slot 2 on a new
switch** - 2/1-2/6 are a VIM module used only for uplinks and ring links, and
every other ring member is its own host), ports **1/49-1/56 are never service
ports** so the two-digit rule never has to encode them (and it would extend
anyway: 1/70 would be MLT 470), only the `no spanning-tree ...` and IS-IS
commands prompt for confirmation, the production paste order is the one to
keep, **both** old 8404s are in the migration, and the AixBOMS CSV is the whole
content.

Also in `council/OPEN-QUESTIONS.md`, with the analysis behind each: the R-items
above, and the ones already answered (R19-R24). **R18 is the exception** - its
RHEL version and PyPI-vs-mirror halves are still unanswered, and were confirmed
on 2026-12-05 to block nothing.

---

Every item below names the finding or feature it unblocks. Captures are
**text**, not screenshots.

* **Lab output (section A): paste it into this file**, into the empty `text`
  block under each item. Paste the terminal as it is, prompts included, so each
  command is visible above its output. Long output is fine.
* **Output from work (B, C): one file per command** in one folder per switch,
  named like `--save-raw` does (`show running-config` →
  `show_running_config.txt`), anonymised first (below).

Three groups:

* **A — VOSS / Fabric Engine from the GNS3 lab.** Syntax and table shapes only;
  nothing company-specific. Can be done now.
* **B — ERS / BOSS from work.** No virtual ERS exists, so these need real gear.
* **C — company outputs and standards.** Need someone at work to look or decide.

From work, anonymise before it leaves the building:

```bash
switch-migrator -i switches.yaml --migration-sheets --save-raw   # or capture by hand
switch-migrator anonymize output/raw raw-anon \
    --key-file ~/anon.key --replace <company> --replace <site-code>
```

Every replaced value keeps its length (some tables are read by column
position), and names map the same way in every file - so an LLDP neighbour
still matches the other switch's sysname.

Three things to know before you run it:

* **`--key-file`.** Use the same key file every time. It is what makes the
  configs you send today and the show output you send next week agree on
  which switch is which. The file maps the copy back to the real names, so it
  stays on the work machine, like the captures themselves.
* **`--replace`.** Your company, the site code, a customer, a project name -
  nothing in a capture says those are identities, and you are the only one who
  knows. Repeat the flag, or put one word per line in a file and pass
  `--replace-file`.
* **`<target>-review.txt`**, written next to the folder. It lists what came
  through **unchanged** and looks like it names something, plus any file that
  was not text and therefore **not copied** at all. It is a few lines; read
  them. It quotes the real capture, so it stays - the folder is what goes.

If the run ends with `DO NOT SEND ... YET`, it found a value it replaced in one
place and left in another. Send the review list's leak section instead of the
folder, and it gets fixed here.

All of it, including how to read each section of the review list:
**[ANONYMIZING.md](ANONYMIZING.md)**.

---

## A — VOSS / Fabric Engine, GNS3 lab (9.4)

### Round 1 (2026-11-28) - what it settled

Everything pasted in round 1 is kept verbatim in
`tests/fixtures/voss_94_lab3/round1_transcript.md`, and cut into fixtures the
tests now run against (see the README there).

| Request | Result | What changed |
|---|---|---|
| A1 flex-UNI MACs | Inconclusive: the I-SID FDB was empty, the I-SID config and the ping were not in the output | Asked again, from scratch: R2-1 |
| A2 LACP syntax | fe-01 had no LACP MLT any more (lab reset); its full 9.4 config is a fixture now | Answered by A3 step 4 instead |
| A3 paste test | 7 lines refused - see below | Generator fixed; paste the new file: R2-2 |
| A4 `q` at a prompt | `% Invalid input` on 9.4 | `q` is now sent only when paging could not be turned off |
| A5 long names | VLAN NAME cut at 31 + `~`; HOST_NAME spills one space into ISID NAME | Both parsers pinned to these captures |

The paste test found, on a factory-default 5520:
* **auto-sense is on for every port**, and `mlt N member` is refused on such a
  port ("Manual configuration not allowed on Auto-Sense port") → every port in
  the file now gets `no auto-sense enable` first;
* `encapsulation dot1q` inside `interface mlt` is invalid → `mlt N encapsulation
  dot1q`, the form the switch prints;
* `c-vid` and `untagged-traffic` of one I-SID on one port are refused - and the
  whole port list of that line with it → only the c-vid is emitted (and named
  as a problem), and every port gets a line of its own;
* `c-vid … mlt N`, `lacp enable key N` and the port-side `lacp key N aggregation
  enable` / `lacp enable` are accepted → LACP members now join from the port.

### Round 2 (2026-11-28) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round2_transcript.md`, and as
`r2_*` fixtures.

| Request | Result | What changed |
|---|---|---|
| R2-1 flex-UNI MACs | No fabric: 0 IS-IS adjacencies, the ping failed, no MACs. On that node **every port was auto-sense Disable/OFF**, so the fabric could not build itself | Fabric set up by hand: R3-1 |
| R2-2 paste, regenerated file | **Nothing refused**, every line stored - except `mlt 401 encapsulation dot1q`: accepted silently, not stored, on the LACP MLT that has no members without an LACP partner. Untagged + c-vid of two *different* I-SIDs on one port is fine. MLT endpoints (`c-vid … mlt N`) are not in `show interfaces gigabitEthernet i-sid` | LACP MLT with a real partner: R3-2 |
| R2-3 `show vlan basic` | Cuts even shorter: 15 characters + `~` | A cut name is now completed from the running-config, the only place it is whole |

### Round 3 (2026-11-28) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round3_transcript.md`, and as
`r3_*` fixtures.

| Request | Result | What changed |
|---|---|---|
| R3-0 fresh node | **Every port auto-sense Enable/DOWN** on every new node (R2-1's all-OFF node was not untouched) | - |
| R3-1 flex-UNI MACs | Auto-sense had **already built the fabric** (an automatic NNI on MLT 512); `no auto-sense enable` on 1/1 tore it down. `no router isis enable` asks y/n and **ate the next pasted line**; typed by hand, `router isis enable` then failed: the B-VLANs no longer existed. My instructions, not your lab | R4-1 leaves the fabric link alone |
| R3-2 LACP | `mlt 403 encapsulation dot1q` before LACP: **set** (`show mlt` ENCAP `DOT1Q enable`), but not printed in the running-config; after the c-vid: "Operation not allowed". LACP stayed **down**: LACP is **off globally** on a fresh node | `--preflight` refuses LACP MLTs while global `lacp enable` is missing; tagged LACP members get `encapsulation dot1q` before their `lacp` lines; `--check-config` takes a non-printed MLT tagging as set |

Your own `fabric-engine-parser/tools/lab/*.cli` (the builds behind lab6) had
the answers: `lacp enable` globally and last, encapsulation before LACP, and
"`router isis enable` asks y/n: never paste past it". Round 4 follows them.
Also from round 3: on a switch fresh from ZTP the fabric uplinks may be
auto-sense's own MLT - `--preflight` now refuses a port that is a member of
any MLT the file does not create.

**Auto-sense is not part of the DC** (it runs during ZTP only and is switched
off by hand right after). The lab nodes start with it on, so round 4 first
makes each node look like a DC switch after ZTP - auto-sense off on every port -
and builds the fabric by hand, the way `fabric-engine-parser/tools/lab/*.cli`
does. The generated configs keep their `no auto-sense enable` lines only as a
safety net (silently accepted where it is off).

**From round 5 on:** fresh nodes or the nodes as you left them; each paste works on both. Paste into the empty `text` blocks,
prompts included. A y/n question takes the next pasted line as its answer, so
where one is expected the answer (`y`) is in the paste, on the next line.

### Round 4 (2026-11-29) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round4_transcript.md` (first
try) and `round4b_transcript.md` (everything else), and as `r4_*` fixtures.

| Request | Result | What changed |
|---|---|---|
| R4-1 manual fabric, try 1 | `no auto-sense enable` leaves IS-IS running with a **dynamic** SPBM instance and dynamic B-VLANs; `spbm 1`, `nick-name`, `is-type` are refused while IS-IS runs | Order changed |
| R4-1 manual fabric, try 2 | `vlan create … type spbm-bvlan` is refused **before** `spbm 1 b-vid` ("Associate VLAN to SPBM instance before create the VLAN"); `router isis enable` then fails: "Vlan does not exist". So: `b-vid` first, then the B-VLANs. `no router isis enable` + `y` in the paste works | R5-1 |
| R4-1 MACs | No fabric, so the ping failed and every FDB was empty. Shown anyway: an untagged flex-UNI port is `untag` in the C-VID column of `show interfaces gigabitEthernet i-sid` (parsed right) | Asked again: R5-1 |
| R4-2 LACP MLT | **Up**: the MLT exactly as generated (LACP, `flex-uni enable`, `c-vid 100 mlt 403`) formed with both members (`sync col dis`), `show mlt` ENCAP DOT1Q enable, FLEX-UNI enable. `mlt 403 encapsulation dot1q` again not printed | Its `[UNVERIFIED]` line is gone from the generated header |
| R4-3 default VLAN | Inconclusive: both pings failed, with and without `untag-port-default-vlan`. Two faults in my test: node-b's trunk got default VLAN **50**, not 1 (after `no auto-sense enable` no port is in VLAN 1: `vlan members remove 1 1/1-1/26 portmember`), and 1/5 runs spanning tree next to 1/1 between the same two nodes, so it was most likely blocked. Shown anyway: `show interfaces gigabitEthernet vlan` has an **UNTAG DEFVLAN** column (`disable` by default, `enable` after the command), and the running-config prints `untag-port-default-vlan enable` under the port | R5-2 |
| R4-3 running-config | An access port (no `encapsulation dot1q`) in VLAN 50 prints **no** `default-vlan-id` line | The tool now reads every port without dot1q as untagged; it read such a port as "unknown" before |

Your `show run verbose` of node-b is kept as a fixture: every default of
this image.

### Round 5 (2026-11-29) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round5_transcript.md`, and as
`r5_*` fixtures.

| Request | Result | What changed |
|---|---|---|
| R5-1 fabric | **Up**: the one paste worked on the nodes as you left them (the expected "already exists" errors only), adjacency UP, I-SID 30100 seen from both sides in `show isis spbm i-sid all` | The R5-1 paste is the lab's manual fabric from now on |
| R5-1 MACs | The ping failed again, and VPCS-1's MAC is in **no** table on node-a - not even on its own port 1/2. But the I-SID FDB had its **first real row**: node-b's onboarding MAC, `NON-LOCAL` behind `Port-1/1`. Its header is the doc-derived one character for character | The parser's columns are confirmed; a row on this switch's own port (`LOCAL`) is still unseen: R6-1 |
| R5-2 default VLAN | **Answered.** With node-b's trunk on default VLAN 51, the ping over VLAN 50 **worked**, so node-a sent its default VLAN **tagged**. After `untag-port-default-vlan enable` it **failed** (untagged, landed in 51) | The tool's reading (D20) is confirmed: a dot1q port's default VLAN is tagged (t+u) unless `untag-port-default-vlan` is set |
| R5-2 spanning tree | Not the R4-3 cause: node-b's 1/5 was Root/Forwarding. `no spanning-tree mstp force-port-state enable` on an ordinary port **asks y/n** ("Disabling CIST would also disable all other MST instances"), and the pasted `no shutdown` was taken as the answer. You set it by hand and bounced 1/5 and 1/6; only then the ping worked | The tool never generates that line. Lab pastes avoid it from now on |

### Round 6 (2026-11-29) - what it settled

Kept verbatim in `tests/fixtures/voss_94_lab3/round6_transcript.md`.

| Request | Result | What changed |
|---|---|---|
| R6-1 local flex-UNI MAC | Port 1/2 up, flex-UNI enabled, I-SID 30100 `untag` on it, fabric up, both VPCS addressed, ports bounced on both nodes: the ping fails both ways and VPCS-1's MAC is in **no** table on node-a, not even on its own port | **The lab stops here for this question.** This image does not learn on an untagged flex-UNI port. Your lab2 build did carry VPCS traffic over a CVLAN I-SID (fe-01 learned fe-02's VPCS MAC with TUNNEL fe-02), so the fabric itself forwards; the gap is flex-UNI. The one missing row shape, a `LOCAL` I-SID FDB entry, now comes from work: C5 |

Not the gateway: VPCS without a gateway pings inside its own subnet (R5-2 did,
with `GATEWAY 0.0.0.0`).

**No lab requests are open.** Section A is done unless something new comes up.

---

## B — ERS / BOSS, from work (real gear)

### B1. One ERS that is part of an IST pair, with a server that uses LACP or SMLT
Unblocks: reading LACP, SMLT/SLT and IST off a real ERS pair - the Field
Engineer's second finding in `council/REVIEW-2026-11-19.md`. This is
`OPEN-QUESTIONS` C3, plus the commands the ERS side does not read today.
(The old "idea 3 / review finding 2" numbering is kept out of this file from
2026-12-05 on: there has never been a numbered list of ideas, and each seat in
the review has its own finding 3.)

```
show sys-info
show running-config
show interfaces
show interfaces names
show vlan
show mlt
show ist
show smlt
show slt
show lacp aggr
show lacp port
show lldp neighbor
show mac-address-table
```

Ideally the IST peer as well (same commands), so an SMLT pair can be matched
across both. What the doc-derived parser assumes and these would confirm or
correct (`tests/fixtures/ers_doc_pair/README.txt`): `ist enable peer-ip X vlan
N` (or `ist peer-ip` + `ist enable`) and `smlt N` inside `interface mlt M`;
`smlt port P N` for an SLT; `lacp key port P K`, `lacp mode port P active`,
`lacp aggregation port P enable` under `interface Ethernet ALL` and `lacp key
K mlt-id M` - and how `show mlt` lists an LACP trunk. Also type `q` and Enter at the ERS prompt and note what happens
(finding 7, the ERS side).

### B2. A standalone ERS access switch with LACP towards a server (if B1 has none)
Same commands as B1.

### B3. ERS modules: `show interfaces gbic-info` — **verifies, blocks nothing**
Unblocks: D24 - which ERS links are fibre, DAC or a copper SFP, so the plan puts
them on SFP ports and the pack list counts their modules. ERS prints no media
type in `show interfaces`, which is why the module table is read separately.

**Corrected 2026-12-05:** this said "without this every ERS link is planned as
copper", and that is no longer true. The command is collected
(`commands.toml`), parsed (`ers_parsers.parse_gbic_info`) and applied
(`collectors/switch.py:_apply_ers_modules`), with tests - but against
`tests/fixtures/ers_doc_gbic`, which is **doc-derived**, like the rest of the
ERS path. So B3 is a verification capture: it would show that a real module
table parses, not enable the feature.

Any ERS with at least one SFP/SFP+ in use (an uplink is fine), ideally one with
a fibre or copper SFP towards an end device as well, and a stack if there is
one (to see how a unit's port is numbered):

```
show interfaces gbic-info
show interfaces
show sys-info
```

The parser (`ers_parsers.parse_gbic_info`) follows the field labels of an Avaya
KB example (Port Number, GBIC Type, Vendor Name, Vendor Part #) and is pinned
by a made-up fixture (`tests/fixtures/ers_doc_gbic`). Still a guess: whether
there are colons, how an empty cage or a port without a module is printed, and
how a stack numbers its ports.

---

## C — company outputs and standards (needs work)

### C1. A new Fabric Engine switch, fresh from your ZTP — **verifies, blocks nothing**
The baseline check it was written for is **built**: `--preflight` reads the new
switch live and reports IS-IS / auto-sense-NNI ports, MLT id clashes, ports
already up and I-SIDs that already exist (2026-12-05, see D3's amendment). So
this is now a *verification* capture, not a prerequisite - it is the only thing
that can show what **your ZTP** leaves behind, where the lab node in A3 is
*factory* default and may differ. Worth taking when a switch is next prepped;
nothing waits on it.

```
show running-config
show sys-info
show interfaces gigabitEthernet state
show isis interface
show interfaces gigabitEthernet auto-sense
```

### C2. A finished production leaf with an LACP server MLT
Unblocks: the generated server MLT as your company configures it (A2 shows the
syntax; C2 shows your standard): `show running-config` — the MLT, port and I-SID sections are
enough — plus `show lacp`.

### C3. AixBOMS export (`OPEN-QUESTIONS` R13–R17) — **arrived 2026-12-03**
~~Unblocks: idea 8 (importer).~~ The CSV of the production VSP-8404 arrived and
the importer is built on it (**D37**, `--aixboms`), which answered R13-R16. Only
**R17** was answered the same day, by cancelling what it blocked: the Cabling
tab already is the AixBOMS changes list and the DC techs own that tool (D38).
So nothing of C3 is outstanding. Two small follow-ons would still help: an
`.xlsx` export, and any export that holds a channelised port (`2/1/1`).
~~What is newly open is **R24**~~ - **R24 was answered in full on 2026-12-04**:
the letters of `ua12` are the rack row and the number is the position along it,
a locality group is one rack, and the walk is row-major
(`plan._location_key`).

### C4. Standards to confirm
| # | Question | Unblocks |
|---|---|---|
| ~~C4.1~~ | Does ZTP set `lacp smlt-sys-id` (and the vIST) on new pairs, or is that by hand? | **answered 2026-11-30** (D33): ZTP sets it, so the generated file only names it and `--preflight` checks it per switch *and* across the pair (`preflight.check_pair`) |
| C4.2 | ~~Does your ZTP leave access ports in auto-sense?~~ **Answered (2026-11-28):** the DC does not use auto-sense; it runs during ZTP only and is switched off by hand right after. | - |
| ~~C4.3~~ | An I-SID the DvR controllers attach to a VLAN that does **not** follow the 250/251/270/271/299 convention: reuse it, or stop and ask? | **answered 2026-11-30** (D33): reuse it and keep the `[!]` mark - today's behaviour, confirmed |
| ~~C4.4~~ | ERS servers with LACP: is the **LACP key** = an MLT id on ERS, or free-form? | **answered 2026-12-05 from BOSS documentation + the code that was already written to it** - see below the table |
| ~~C4.5~~ | Old-switch snapshots: how many days before the window is the plan made, and is a fresh read on the night allowed? | **answered 2026-12-05** (D41): `--changes-since` built, and a snapshot over `snapshot_stale_days` (7) old now warns on load. Change the number if your change cycle is faster or slower |
| ~~C4.7~~ | LACP towards servers: `timeout-time short` on the member ports, or the default? And does your ZTP set `lacp enable` globally? | **answered 2026-12-03 by capture C6** (D36): `timeout-time short` is on all 18 LACP member ports of the 8404 and the generator writes it; the global `lacp enable` is already there, so ZTP sets it and the file's own line is idempotent |
| ~~C4.6~~ | Still open from round 2: R6 (downstream switches), R19 (paper or tablet, language), R20 (how many real migrations so far). | **all three are answered** - R6 2026-11-30 (D33, `downstream_switch_patterns`), R19 and R20 2026-11-29. Nothing is left under C4.6 (checked 2026-12-05) |

**C4.4, answered 2026-12-05 without a device.** On BOSS the LACP key is its own
number and is **bound** to an MLT id by a global line - `lacp key 20 mlt-id 2`
in Extreme KB 000118263, which is one of the two documents `ers_config` was
already written from - while the member ports carry only `lacp key <key>`
(plus `lacp aggregation enable`, mode and timeout). So the answer is neither
"it is the MLT id" nor "free-form and unrelated": **free-form, and mapped**, and
a reader must not assume key = MLT id.

The code already does the right thing, which is why this was never really a
decision: `parsers/ers_config` keeps `lacp_key_mlt` (`key -> MLT id`) from that
global line and reads both per-port spellings, and
`collectors/switch.py:_lacp_bundles` puts the ports into the bound MLT when
there is a binding. Where there is none it falls back to
`LACP_KEY_MLT_BASE + key` (1000 + key) and **says so** in the MLT's `origin`
("LACP key N, no MLT bound") rather than inventing an id silently.

**What is genuinely left is B1, not a decision.** The documentation is for
stackable ERS generally; nobody has confirmed that a 4800 or 5900 release of
*your* estate prints the binding at all, or prints it in that spelling. A real
pair's running-config settles it - and if a release turns out to print no
binding, the fallback above is what a plan would be built on, which is exactly
the thing to check rather than trust.

### C5. One production flex-UNI leaf's I-SID MAC table — **ARRIVED 2026-12-14**
Unblocked: the MAC check on flex-UNI new switches (FOLLOW-UPS #1) - the
`LOCAL` row the GNS3 image cannot produce (round 6). Any leaf with servers on
flex-UNI ports; anonymise as usual.

**What arrived** is `tests/fixtures/voss_942_prod/`, a VSP-7520 on Fabric
Engine 9.4.2.0: 3278 FDB rows, three of them `learned` + `LOCAL`. The
doc-derived fixture had guessed `Port-1/2` and `MLT-403`; the real rows name the
binding (`u:1/9`, `u:MLT-408`, and `c695:MLT-401` on an `IST_PEER` row), so the
readers found neither form. See D49. The request stays in this file because what
it asked for is exactly what settled it, and the next person reading the list
should see that a doc-derived fixture agreed with itself for weeks.

```
show i-sid mac-address-entry
show interfaces gigabitEthernet i-sid
show mlt
```

### C6. A finished Fabric Engine access port, exactly as the DC configures it
Unblocks: R21/R9 and every access port the tool generates. `plan.port_lines` is
reconstructed from one production port, so each line in it is a guess about
your standard - including whether `slpp-guard` and `spanning-tree mstp
edge-port` are inert on a flex-UNI port, and whether `spanning-tree bpduguard
enable` belongs there at all.

The port's own config block, verbatim - `interface gigabitEthernet 1/x` through
`exit` - plus the MLT block if it is a LAG member:

```
show running-config  # the PORT and MLT sections, or just the one port's block
```
