# What the tool still needs from you

Every item names the finding or feature it unblocks. Captures are **text**, not
screenshots.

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
switch-migrator anonymize output/raw raw-anon                     # a new folder
```

Every replaced value keeps its length (some tables are read by column
position), names map the same way in every file, and keys, passwords, SNMP
users, location and contact are masked. It is best effort: skim the copy for
names in free text (banners, descriptions) before sending it.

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

**Round 5:** fresh nodes or the nodes as you left them; each paste works on both. Paste into the empty `text` blocks,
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

### R5-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: the MAC check on flex-UNI new switches (FOLLOW-UPS #1).

Same topology as R4-1. **One paste per node, the same whether the nodes are
fresh or still as you left them**: on the nodes as they are, some lines are
refused because they are already set ("already in use", "Circuit Already
Exists", "Maximum number of areas"), which is fine; a `y` that gets no
question is refused too, also fine. node-b: `prompt node-b` and nick-name
`0.00.22`.

```
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
spbm
spbm ethertype 0x8100
router isis
spbm 1
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
interface gigabitEthernet 1/1
encapsulation dot1q
no spanning-tree mstp force-port-state enable
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
end
```

(`no spanning-tree mstp force-port-state enable` on the fabric port is what
your lab6 builds do too.) Wait a minute, then on node-a:
`show isis adjacencies`.

**Then the service, on both nodes** (on nodes still as you left them it is
already there; paste it anyway):

```
configure terminal
interface gigabitEthernet 1/2
default-vlan-id 0
flex-uni enable
no shutdown
exit
i-sid 30100 elan
untagged-traffic port 1/2
exit
end
```

VPCS-1: `ip 10.30.100.11/24` · VPCS-2: `ip 10.30.100.12/24` · on VPCS-1:
`ping 10.30.100.12`. Right after the ping, on **node-a**:

```
show i-sid mac-address-entry
show interfaces gigabitEthernet fdb-entry
show vlan mac-address-entry
show isis spbm i-sid all
```

Output (both pastes, the adjacencies, the ping, the shows):

```text

```

### R5-2. Does a trunk send its default VLAN tagged?
Unblocks: the VOSS default-VLAN reading (D20).

Same cabling as R4-3 (node-a 1/5 — node-b 1/5, VPCS-3 on node-a 1/6, VPCS-4
on node-b 1/6). This time node-b's trunk has default VLAN **51**, so an
untagged frame from node-a lands in 51 and only a **tagged** VLAN 50 frame
reaches VPCS-4. Spanning tree is off on 1/5. Again one paste per node, fresh
or as left.

**First, before any paste**, on node-b (to see whether spanning tree blocked
1/5 last time):

```
show spanning-tree mstp port role 1/1-1/6
```

node-a:

```
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no untag-port-default-vlan enable
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6
```

node-b:

```
enable
configure terminal
interface gigabitEthernet 1/5-1/6
no auto-sense enable
exit
vlan create 50 name "test-50" type port-mstprstp 0
vlan create 51 name "test-51" type port-mstprstp 0
interface gigabitEthernet 1/5
encapsulation dot1q
exit
vlan members add 50 1/5-1/6
vlan members add 51 1/5
interface gigabitEthernet 1/5
default-vlan-id 51
no spanning-tree mstp force-port-state enable
no shutdown
exit
interface gigabitEthernet 1/6
no shutdown
exit
end
show interfaces gigabitEthernet vlan 1/5-1/6
```

Both should show 1/5 TAGGING `enable`, node-a DEFAULT VLANID 50 with UNTAG
DEFVLAN `disable`, node-b DEFAULT VLANID 51.

1. VPCS-3: `ip 10.50.0.13/24` · VPCS-4: `ip 10.50.0.14/24` · on VPCS-3:
   `ping 10.50.0.14`. **Works** = node-a sends its default VLAN tagged (the
   tool is right). **Fails** = it sends it untagged.
2. node-a: `configure terminal` / `interface gigabitEthernet 1/5` /
   `untag-port-default-vlan enable` / `exit` / `end`, then the ping again.
   Expected: fails (untagged now, lands in VLAN 51).

If `no untag-port-default-vlan enable` is refused, try `no
untag-port-default-vlan` and paste both.

Output (the spanning-tree show, both pastes, both pings):

```text

```

---

## B — ERS / BOSS, from work (real gear)

### B1. One ERS that is part of an IST pair, with a server that uses LACP or SMLT
Unblocks: idea 3 / review finding 2 (LACP, SMLT/SLT and IST on ERS). This is
`OPEN-QUESTIONS` C3, plus the commands the ERS side does not read today.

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

### B3. ERS modules: `show interfaces gbic-info`
Unblocks: D24 - which ERS links are fibre, DAC or a copper SFP, so the plan puts
them on SFP ports and the pack list counts their modules. ERS prints no media
type, so without this every ERS link is planned as copper.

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

### C1. A new Fabric Engine switch, fresh from your ZTP
Unblocks: idea 7 (baseline check) and finding 4. The lab node in A3 is
*factory* default, which may differ from what your ZTP leaves behind.

```
show running-config
show sys-info
show interfaces gigabitEthernet state
show isis interface
show interfaces gigabitEthernet auto-sense
```

### C2. A finished production leaf with an LACP server MLT
Unblocks: finding 3 as your company configures it (A2 shows the syntax; C2 shows
your standard): `show running-config` — the MLT, port and I-SID sections are
enough — plus `show lacp`.

### C3. AixBOMS export (`OPEN-QUESTIONS` R13–R17)
Unblocks: idea 8 (importer). One switch or one rack, CSV **and** Excel, the same
switch as B1 if possible.

### C4. Standards to confirm
| # | Question | Unblocks |
|---|---|---|
| C4.1 | Does ZTP set `lacp smlt-sys-id` (and the vIST) on new pairs, or is that by hand? A 9.4 switch warns on every `smlt`: "the same LACP smlt-sys-id must be configured on both sides". | whether the new-switch config must set or check it |
| C4.2 | ~~Does your ZTP leave access ports in auto-sense?~~ **Answered (2026-11-28):** the DC does not use auto-sense; it runs during ZTP only and is switched off by hand right after. | - |
| C4.3 | An I-SID the DvR controllers attach to a VLAN that does **not** follow the 250/251/270/271/299 convention: reuse it, or stop and ask? (Today: reused and now marked `[!]`.) | finding 6 |
| C4.4 | ERS servers with LACP: is the **LACP key** = an MLT id on ERS, or free-form? | idea 3 |
| C4.5 | Old-switch snapshots: how many days before the window is the plan made, and is a fresh read on the night allowed? | idea 6 (changes since the plan) |
| C4.7 | LACP towards servers: `timeout-time short` on the member ports (your lab builds use it), or the default? And does your ZTP set `lacp enable` globally? (A fresh 9.4 box has it off; `--preflight` now refuses LACP MLTs without it.) | the LACP lines of the generated config |
| C4.6 | Still open from round 2: R6 (downstream switches), R19 (paper or tablet, language), R20 (how many real migrations so far). | prioritising |
