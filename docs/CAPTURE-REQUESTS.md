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

**Before each round-4 item:** fresh nodes. Paste into the empty `text` blocks,
prompts included. A y/n question takes the next pasted line as its answer, so
where one is expected the answer (`y`) is in the paste, on the next line.

### Round 4 (2026-11-29) - what it settled so far

Kept verbatim in `tests/fixtures/voss_94_lab3/round4_transcript.md`.

| Request | Result | What changed |
|---|---|---|
| R4-1 steps 1-2, manual fabric | `no auto-sense enable` on every port leaves auto-sense's fabric half there: IS-IS on, a **dynamic** SPBM instance 1 and **dynamic** B-VLANs 4051/4052 (`vlan create`: "already in use"). With IS-IS on, `spbm 1`, `nick-name`, `is-type` are refused ("runtime change not allowed"); `b-vid` is refused while the instance is dynamic. node-a came up on the dynamic B-VLANs; node-b's `spbm 1` (IS-IS off) made the instance manual and (most likely) dropped the dynamic B-VLANs, so `router isis enable` failed: "Vlan does not exist". `no router isis enable` + `y` pasted works; `router isis enable` asked nothing here | Steps 1-2 rewritten: IS-IS off, `spbm 1`, then the B-VLANs, then the rest - one paste |

Only the lab is affected: a DC switch after ZTP keeps the manual fabric ZTP
built. Nothing in the tool changes.

### R4-1. Where flex-UNI MACs are learned — **highest priority**
Unblocks: verification and the MAC check on the new switches (idea 1).

Topology - two fresh FE nodes, two VPCS, plus the two LACP links for R4-2:

```
node-a 1/1  <--->  node-b 1/1      (fabric link, configured by hand)
node-a 1/2  <--->  VPCS-1
node-b 1/2  <--->  VPCS-2
node-a 1/3  <--->  node-b 1/3      (R4-2)
node-a 1/4  <--->  node-b 1/4      (R4-2)
```

**Fresh nodes again** (node-a and node-b as they are now can't be repaired
by a paste; restart both).

**1+2. Like a DC switch after ZTP, fabric by hand.** One paste per node; the
`y` after `no router isis enable` is the answer to its y/n question, so paste
it with the rest. On node-b change two lines (`prompt node-b`,
nick-name `0.00.22`):

```
enable
configure terminal
prompt node-a
interface gigabitEthernet 1/1-1/26
no auto-sense enable
exit
no router isis enable
y
router isis
spbm 1
exit
show vlan basic
vlan create 4051 name "bvlan-1" type spbm-bvlan
vlan create 4052 name "bvlan-2" type spbm-bvlan
spbm
spbm ethertype 0x8100
router isis
spbm 1 nick-name 0.00.21
spbm 1 b-vid 4051-4052 primary 4051
is-type l1
manual-area 49.0001
exit
interface gigabitEthernet 1/1
encapsulation dot1q
isis
isis spbm 1
isis enable
no shutdown
exit
router isis enable
```

Why this order (from your first attempt, below): auto-sense leaves a
*dynamic* SPBM instance and dynamic B-VLANs 4051/4052 behind, and IS-IS still
running. While IS-IS runs, `spbm 1`, `nick-name` and `is-type` are refused.
`spbm 1` typed with IS-IS off turns the instance manual and, by all signs,
**drops the dynamic B-VLANs** - that is why node-b's `router isis enable` said "Vlan does
not exist": its `vlan create` had come before and been refused as "already in
use". So: IS-IS off, `spbm 1`, then create the B-VLANs, then the rest, and
`router isis enable` last. The `show vlan basic` in the middle shows whether
4051/4052 are gone at that point.

If `router isis enable` asks y/n, answer `y`. When both nodes are done, wait
a minute; on node-a:

```
show isis adjacencies
show isis spbm
show isis manual-area
```

Output (both pastes and the shows):

```text

```

**If the adjacency still doesn't come up**, don't spend time on it: the
question here is where the MACs are learned, and that doesn't depend on how
the fabric link was built. Fresh nodes, then on each only
`interface gigabitEthernet 1/2-1/7` / `no auto-sense enable` / `exit` (1/1
keeps auto-sense and its automatic fabric, as in round 3), check `show isis
adjacencies`, and go on with step 3.

**3. The service**, on **both** nodes:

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
show interfaces gigabitEthernet i-sid
```

Output (ping and node-a):

```text

```

### R4-2. An LACP MLT that comes up
Unblocks: whether a generated LACP MLT gets its members (the last two
`[UNVERIFIED]` lines).

Same nodes, after R4-1 (auto-sense is already off everywhere).

node-a, the MLT the way the generator writes it:

```
configure terminal
mlt 403 enable name "f13"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
flex-uni enable
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
i-sid 30200 elan
c-vid 100 mlt 403
exit
lacp enable
end
```

node-b, only the LACP partner (no service, so nothing loops):

```
configure terminal
mlt 403 enable name "partner"
mlt 403 encapsulation dot1q
interface mlt 403
lacp enable key 403
exit
interface gigabitEthernet 1/3
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
interface gigabitEthernet 1/4
encapsulation dot1q
lacp key 403 aggregation enable
lacp enable
no shutdown
exit
lacp enable
end
```

Wait about 30 seconds, then on **node-a**:

```
show mlt
show lacp interface gigabitEthernet 1/3-1/4
show running-config
```

Output (both config logs and node-a):

```text

```

### R4-3. Does a trunk send its default VLAN tagged?
Unblocks: the VOSS default-VLAN reading (D20). The tool now reads the default
VLAN of an `encapsulation dot1q` port as tagged (BOTH), unless
`untag-port-default-vlan enable` is set. If that is wrong, a VOSS->FE move puts
that VLAN on `c-vid` where it belongs on `untagged-traffic`, or the reverse.

Needs no fabric and nothing from R4-1/R4-2: it works on fresh nodes too. Plain
VLAN 50, two VPCS, one trunk between the nodes:

```
node-a 1/5  <--->  node-b 1/5      (trunk)
node-a 1/6  <--->  VPCS-3
node-b 1/6  <--->  VPCS-4
```

The test: node-a's trunk has **default VLAN 50**, node-b's trunk has default
VLAN 1 and VLAN 50 **tagged**. If node-a sends VLAN 50 tagged, node-b puts it
in VLAN 50 and the ping works. If node-a sends it untagged, node-b puts it in
VLAN 1 and the ping fails.

**1.** node-a:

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
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
default-vlan-id 50
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
```

node-b, the same **without** `default-vlan-id 50` on 1/5:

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
vlan members remove 1 1/6
vlan members add 50 1/5-1/6
interface gigabitEthernet 1/5
no shutdown
exit
interface gigabitEthernet 1/6
default-vlan-id 50
no shutdown
exit
end
```

VPCS-3: `ip 10.50.0.13/24` · VPCS-4: `ip 10.50.0.14/24` · on VPCS-3:
`ping 10.50.0.14`. Then on **node-a** and **node-b**:

```
show interfaces gigabitEthernet vlan 1/5-1/6
show vlan members 50
```

**2.** Turn on untagging of the default VLAN on node-a's trunk:

```
configure terminal
interface gigabitEthernet 1/5
untag-port-default-vlan enable
exit
end
```

On VPCS-3: `ping 10.50.0.14` again (expected now: fails). Then on **node-a**:

```
show interfaces gigabitEthernet vlan 1/5
show running-config
```

Output (both config logs, both pings, the shows):

```text

```

If a command is refused, paste the error and carry on; the refusal is an
answer too. (`vlan members remove 1 1/6` may say 1/6 is not in VLAN 1; fine.)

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
