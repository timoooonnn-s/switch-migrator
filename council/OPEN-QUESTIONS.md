# Open questions

## Round 1 — answered 2026-11-19

| Q | Answer (user) | Consequence |
|---|---|---|
| Q1 migration shape | Mostly **ERS → Fabric Engine**, sometimes FE → FE. Usually a **move with consolidation**: switches are cut because fewer ports are used. | The plan must allocate ports across *fewer* new switches and say when they are full. ERS is the main source platform, so the ERS path needs real captures. |
| Q2 new-port rule | Manual today. **Real MLTs and servers on two switches start at port 1 upward; servers on one switch start at the last port downward** (24, 36, 48 – whatever the model has). | A deterministic two-ended allocator (D2). |
| Q3 ZTP baseline | ZTP sets ip domain, DNS, syslog, SSH, SNMP, probably mgmt. **This tool must produce: VLAN → I-SID conversion and the I-SID (or VLAN) config, port config for the new ports, and MLTs.** | Config scope is defined *by construction*: three blocks, nothing else (D3). |
| Q4 company standard | `port-preparer` has most of it. | Reuse its conventions and profiles, do not re-invent them (D4). |
| Q5 UNI model | **flex-UNI.** This tool is for **DC**. Office/branch is 90 %+ 1:1. | flex-UNI only; office/branch out of scope (D1). |
| Q6 cabling doc | **AixBOMS**, exports Excel / CSV / PDF. Column shapes described (see D5). | File importer, no scraping (D5). |
| Q7 hidden hosts | Could be all kinds: powered off, no LLDP and silent, passive, admin-down. | Reconciliation must handle every kind; doc-only links are first-class plan entries (D5). |
| Q19 version | Local main fast-forwarded to `origin/main`. | Version discipline still open (R12). |

Inferred by the council, **please confirm or correct**:

* **Q8 (is the fabric audit needed?)** — yes, but in a new role. ERS VLANs have
  no I-SID; on a DC move they already exist in the fabric, so the DvR read is
  *the source of the I-SID* for every ERS VLAN. The audit stays, as the I-SID
  resolver, not as a separate report the night depends on.

## Round 2 — answered 2026-11-24

| R | Answer (user) | Consequence |
|---|---|---|
| R1 reserved ports | The **last 4 or 6 ports** of a new switch are the uplinks (DAC/fibre). | Layout = ports + uplinks per run (`plan:` in config, `--new-ports/--new-uplinks`); the allocator never touches the last N. |
| R2 order in a block | The proposal (old switch, then old port) is fine. | Deterministic order; re-running gives the same plan. |
| R3 two links per side | Consecutive ports; **MLT id = 4xx of the first port**. | `standard.mlt_id_for_new_lag(first port)`. |
| R4 single-homed side | **Balance them** so both switches fill equally. | Alternating, deterministic (not random: the same input must give the same plan). |
| R5 teamed without LACP | **Two plain ports**, port config as it is. | Dual-homed block, same port number on both peers, no MLT. |
| R6 downstream switches | Unknown. | Treated like any other attachment; still open. |
| R7 unused / uncertain | Leave unused out, but **mark that there may be devices to check**; uncertain goes in, flagged. | Unused ports listed on the rack sheet as "check: cable plugged?"; uncertain rows flagged in the plan. |
| R8 pair full | Report it; usually known or decided from this output. | Several pairs on `--new-switch` are filled in order; the rest is reported as overflow. |
| R9 I-SID or VLAN config | The user's choice, **I-SID by default** — and on 2026-12-04 the second half closed it: **always** I-SID on a DC leaf, never a platform VLAN. | Phase 3 renders flex-UNI I-SID services only; no renderer option was needed (round 8). |
| R10 vIST / NNI | ZTP, or the user by hand. | Out of scope for this tool. |
| R11 MLT names | `f<port>` is fine, **make it easy to change**. | `plan.mlt_name` template in config.yaml, default `f{slot}{port:02d}` (1/1 -> `f101`, 1/10 -> `f110`; the padding was wrong until C6 showed a real one, D36). |
| R12 port-preparer | **Copy what is needed**; port-preparer was an experiment. | D4 changed: `switch_migrator/standard.py` holds the copied conventions. |

## Round 2 — still open

> **Most of this section is now answered, by the round-2 table above or by what
> was built since** (2026-11-30). The allocator exists: R1 (the last N ports
> are the uplinks) is `--new-uplinks`; R2 (old switch, then old port) is the
> order; R3, R4, R5, R7, R8, R10, R11 and R12 are answered in the table and
> built as D2/D10/D21/D26, and R8's "filled in order" was superseded by D26's
> balanced split. R6 (downstream switches) and **R13-R16** (AixBOMS) were
> answered on 2026-11-30 and 2026-12-03 and are built as the
> `downstream_switch_patterns` flag and D37's importer. The second half of **R9** (is it ever
> VLAN config on a flex-UNI DC leaf) was written up and **answered on
> 2026-12-04 - never**, so round 2 is now closed in full; see round 8 at the
> end of this file. The finer questions below are kept because they say what the
> answers had to cover. **R17 was answered on 2026-12-03 by cancelling what it
> blocked** (D38), so of the AixBOMS questions nothing is left open - but
> **R24** opened in its place: how the rack names work, which is what decides
> whether D26 groups the right links together. **R24 was answered in full on
> 2026-12-04** and is closed.

### The port allocator (blocks phase 1)

**R1. Ports the allocator must never use on a new switch.** Which ports are
NNI / fabric uplinks, vIST, or ZTP `auto-sense` ports? Fixed per model (e.g.
"the 4 last SFP28/QSFP ports"), or different per switch? Which new models
are in use, with how many access ports each?

**R2. Order inside each block.** When several dual-homed servers start at
port 1: in which order? Proposal: old switch, then old port — stable, and
the techs can follow it. Alternatives: by host name, by VLAN, by rack.

**R3. A server with two links per switch** (4-link LAG): consecutive ports
(1–2 on both peers)? And is the MLT id then `4xx` of the **first** port
(port 1/1 → MLT 401)?

**R4. Single-homed servers: which of the two new switches?** Alternate to
balance them? Fill switch A first? Or does the old position decide (old
unit 1 → new A)?

**R5. "Ports on two switches" without an MLT.** A server with
switch-independent NIC teaming (active/backup, no LACP) on two ERS units:
does it become an SMLT, or two plain access ports at the **same port number**
on both peers?

**R6. Downstream switches and other infrastructure** on the old switches
(e.g. an ERS stack hanging off a DC leaf, `s129` style): same rule as servers,
or reserved / handled by hand?

**R7. Ports the tool thinks are unused** (`UNUSED` / `LIKELY UNUSED`) — leave
them out of the plan by default? And `UNCERTAIN` (down, but has passed traffic
or went down recently) — in the plan, flagged?

**R8. When the new pair is full** — the plan reports "needs another pair, N
ports over", or do you already know the target switches before planning?

### Config

**R9. "I-SID or VLAN config"** — when is it VLAN config on a flex-UNI DC leaf?
A VLAN that stays local (no I-SID)? The FE → FE case where the old box is
CVLAN? Something else? **Answered 2026-12-04: never** — every DC leaf looks
like the captures, so every service is an I-SID. Closed with no code; the
write-up and the answer are
[at the end of this file](#r9-second-half-when-is-it-platform-vlan-config-on-a-flex-uni-dc-leaf--never-closed-2026-12-04).

**R10. vIST / SMLT pair and the NNI uplinks** of the new switches — set by ZTP,
by hand, or should this tool produce them?

**R11. MLT names** on the new switches. `port-preparer` saw `f<port>` for
server LAGs and `s<port>` for switch links, and still has open what they mean.
What should a new MLT be called?

**R12. Shared code with `port-preparer`.** Its `conventions.py` (I-SID,
MLT `4xx`, LACP key, VLAN names), `profiles/default.yaml` and `Binding` model
are exactly what this tool needs. Options:
* **a)** `switch-migrator` depends on `port-preparer` as a library (one
  `pip install` from git);
* **b)** extract a small shared package (`fabric-standard`) both depend on;
* **c)** copy the module and keep the copies in sync by hand.
Council recommendation: **b)** — but only once (a) has shown which pieces
are shared; start with (a).

### AixBOMS

**R13-R16 answered 2026-12-03 by the export itself** (capture C3, the
production VSP-8404's CSV), and the importer is built on it: D37,
`switch_migrator/aixboms.py`, `tests/fixtures/aixboms/README.md`.

* **R13. One real export** - arrived, CSV only and deliberately so ("the
  content per se is the same"). Kept as a fixture. No `.xlsx` yet, so the XLSX
  reader is the same column logic tested against a workbook the suite writes.
* **R14. The exact shape of `switch(unit)x(port)`** - no brackets and no
  spaces: `vsp-8404s01x10` is port **1/10**. "Unit" is the **slot**, and the
  stem is the chassis. A device with no slot layer (`zx-31-x40-01x08`) counts
  as slot 1, which is what a standalone switch calls its only slot. Still
  unknown: how a **channelised** port (`2/1/1`) is written - `s<NN>x<PP>` has
  no third level, so such a port reconciles as `SWITCH ONLY` rather than being
  matched to `2/1`.
* **R15. Fibre (TX/RX)** - yes, one row per strand. And worse than that: the
  export also repeats the whole tree from each level, so one link arrives
  **six** times (3 levels x 2 strands). 170 rows carried 16 links.
* **R16. Patch panels** - one row for the whole link, with both cable numbers
  on it (`Von Port Patchkabel`, `End Port Patchkabel`). No per-hop rows in this
  export. If a panel ever gets its own row it lands on the unplaced list, not
  in a wrong link.

**R17. After the migration, who updates AixBOMS,** and what changes per
record?
**Answered 2026-12-03, and the answer is that the feature is not wanted**
(D38). *"The cabling sheet per se is an AixBOMS changes list. AixBOMS gets
updated by the datacenter techs. They don't need an additional paper for that.
They are in charge of the tool and have their rules and whatever how they do
it."*

So D5's "documentation changes" sheet is **cancelled, not deferred**. The
Cabling tab already carries every value such a list would hold - old switch and
port, new switch and port, the end device, the patch cable numbers in the
AixBOMS report beside it - and the people who would read it own AixBOMS and
have their own process. A second sheet saying the same thing in a different
order would be one more piece of paper to keep in step with the first, for
readers who did not ask for it.

### Still open from round 1

**R18 (was Q13). Where does it run?** RHEL version, Python version, is
`pip install` allowed? (`port-preparer` targets Python 3.11.)
*Partly answered (2026-11-25):* Linux x86_64, Python 3.11, pip can fetch from
the index (D13). Still open: RHEL version, and whether that index is PyPI or a
mirror. A mirror could serve `fabric-weft` and close D13's dependency-confusion
gap - one name rather than three since D14 merged migration-check in, and
switch-migrator itself is installed from the checkout either way.

*Checked 2026-12-05: neither remaining half blocks anything.* The RHEL **major
version** is not read or branched on anywhere in the code, and the one
RHEL-sensitive note in the docs - paramiko doing its own crypto, against the
host's system-wide crypto policy - is already written for "a RHEL 8/9 host", so
an answer would change nothing until a specific host actually refuses a cipher.
**PyPI-vs-mirror** is a fact about the work network that nobody but the engineer
can state, and the exposure is already mitigated: the three unreserved names are
installed only with `--no-index`, in the bundle's second pip step and in the
README. What a mirror would buy is closing it *for good* rather than by
convention - which D13 already records as the user's action, not the tool's. So
R18 stays open as a fact worth knowing, and is not on anybody's critical path.

**R19 (was Q15). The paper.** *Answered 2026-11-29:* **English** on the Cabling
tab. No second language, and no language setting - D21/D22's ten columns and
their pre-filled notes stay as they are.

**R20 (was Q9). How many real migrations has the tool carried**, and which
outputs were used on the night? *Answered 2026-11-29:* **one, as a test and not
the main focus of that window**, and not used since - because of small things
the user was not happy with, which are mostly fixed. Real migrations are coming
up and will be run against it. *Consequence:* nothing is frozen on the strength
of field use yet (D8's freeze stands on scope, not on evidence), and the bar
for the next weeks is the next window rather than a backlog (D25).

---

## Capture requests (still wanted)

> The user-facing version of this list, in priority order and with the
> decisions that need no device separated out, is at the top of
> [../docs/CAPTURE-REQUESTS.md](../docs/CAPTURE-REQUESTS.md).

Text output, not screenshots. Blurring is fine, but **replace names with
substitutes of the same length** (e.g. `gx-11-s72-p1` → `aa-00-a00-a0`) —
some tables are parsed by column position.

| # | Device | Commands | Why |
|---|---|---|---|
| C1 | New switch, fresh from ZTP | `show running-config`, `show sys-info`, `show interfaces gigabitEthernet state`, `show isis interface` | Baseline to subtract, which ports exist, which are NNI (R1) |
| C2 | New switch, finished, in production | `show running-config` – port, MLT and I-SID sections are enough | The standard by example, real LACP member-port syntax |
| C3 | Old ERS stack you will migrate | `show running-config`, `show vlan`, `show interfaces`, `show interfaces names`, `show mlt`, `show lldp neighbor`, `show mac-address-table`, `show sys-info` | No production ERS capture exists; ERS is the main source platform |
| C4 | Old FE/VOSS server leaf with LACP servers | `show running-config` (port/MLT/I-SID), `show interfaces gigabitEthernet name`, `show mlt`, `show interfaces gigabitEthernet fdb-entry` | Port names, FDB shape with SMLT |
| C5 | AixBOMS | export of the same switch as C3 or C4 (R13) | Importer design, and a matched pair to test reconciliation against. **Now also the source of `Link.location`**: D26 balances the new pairs on the end device's rack, and AixBOMS is the only thing that knows it. Until it arrives the old vIST pair is used instead, which is right only while the new leaves go where the old ones were |
| C6 | A finished Fabric Engine access port, as the DC really configures it | the port's own config block, verbatim - `interface gigabitEthernet 1/x` through `exit`, plus the MLT block if it is a LAG member | `plan.port_lines` is a guess reconstructed from one production port. R21 cannot be answered without it, and every generated access port in the estate carries whatever it says |

**Status 2026-12-03:** **C2, C4, C6 and the AixBOMS export arrived** and are
closed, along with C4.7, R21 and R13-R16. The captures found **D36** - six
defects, four of them in code the test suite was green over - and the export
became **D37**, the importer. **C1** (a switch fresh from ZTP) was called the
most valuable one outstanding here, on the grounds that it alone could confirm
"the baseline the generated file subtracts". **Corrected 2026-12-05:** there is
no subtraction - the baseline check is `--preflight`, a live read, and it is
built (D3's amendment), so nothing is blocked on C1 and it is a verification
capture. The prep for the next windows is only planned for March 2027, so it
will not arrive before then. The most valuable one outstanding is now **B1**,
an ERS IST pair, because ERS is the main source platform and no production ERS
capture exists at all - and it still waits on a retiring estate.

The lesson worth keeping from this round: both parts that had never met a real
switch were broken. The DvR parser could not read a real Controller's header at
all, and an MLT member port was generated with four of its twelve lines. A
green suite over invented input proves only that the code does what its author
thought.

---

## Round 5 — raised by the deep audit (2026-11-30), waiting on the user

**R21. The access-port hygiene set may be inert.** `plan.port_lines` ships
`slpp-guard enable timeout 0` and `spanning-tree mstp edge-port true`.
Vendor documentation says Spanning Tree is DISABLED on every Switched UNI
port, which makes the MSTP line a stored no-op - and the user's own lab log
says it out loud (`voss_94_lab3/r2_paste_log_lab_a.txt:224-226`). SLPP Guard
needs SLPP configured in the core, and SLPP transmits per platform VLAN,
which an all-flex-UNI leaf does not have. The documented mechanism that does
work with STP off is `spanning-tree bpduguard enable` + a timeout.
*Needs:* does SLPP run in this fabric on VLANs that reach these I-SIDs, and
should bpduguard join the set?
**Answered 2026-12-03 by C6** (D36). The audit was half right and the fix was
not the one it proposed. The real blocks the DC pastes carry
`slpp-guard enable` and `spanning-tree bpduguard enable` **and**
`no spanning-tree mstp force-port-state enable` - so bpduguard does join the
set, `edge-port true` is gone (the audit was right to suspect it; the
production leaf has it on its flex-UNI ports, but the DC's own paste for a new
port does not), and `slpp-guard` stays, inert or not, because it is what the
standard says. Two sets exist, not one: an MLT member port gets `timeout 0` on
both guards, a plain port gets neither. Whether SLPP actually runs in the core
is still unknown and no longer blocks anything: the line is in the standard
either way. The one thing C6 added that no audit had guessed is that
`no spanning-tree mstp force-port-state enable` **asks `(y/n)`**, so the
generated file needs a bare `y` after it or the rest of the block is eaten by
the prompt - `standard.with_confirmations`.

**R22. One or two new pairs per window, and one or two models.** Two halves,
both verified in `plan.py`. *Part 1 answered 2026-11-30 (user): balance it -
four switches replaced means half on one pair and half on the other, and take
the rack into account; where the new leaves are not next to the old member
they replace, balance on the end device's location from AixBOMS. Built as
**D26**: locality order + a balanced share, with `Link.location` as the single
field the AixBOMS importer writes through. Part 2 is still open.*
1. `_place_dual` and `_place_single` both walk `_pairs(order)` and return on
   the first pair that fits, so pair 1 is filled to capacity before pair 2
   gets a single link. R8 authorises this ("several pairs on `--new-switch`
   are filled in order"), but R8 was answered when the shape was "a move with
   consolidation"; the reason to add a pair is almost never "pair 1 is full".
2. `allocate` hands ONE `Layout` to every switch on `--new-switch`
   (plan.py:525) and `PlanSettings` holds one global `ports`/`uplinks`/`media`
   (config.py:155-157). Two different models in one window are planned with
   the first model's port count and media map.
**Part 2 answered (2026-11-30):** *"All new switches in one window are the same
model mostly. I'd say the chance is there for it to be different switches once
but for the next windows we are planning it's always the same model."*

So one global `Layout` stays. Per-model layouts would change the `plan:` schema
and the `--new-ports`/`--new-uplinks` flags to serve a case that has not
happened yet and is not planned.

What matters is that the rare case cannot pass silently, and it cannot:
`--preflight` reads each new switch and reports every planned port the switch
does not have as **ERROR** - *"does not exist on this switch - another model, or
the wrong switch?"* - before anything is pasted
(`preflight.py:_port_findings`). A **smaller** second model is therefore caught
in prep, by name and by port. A **larger** one is not caught, because every
planned port does exist; it is simply under-used, which costs ports rather than
a window. Written up as **D30**.

### R23. A new switch that is already in service — **answered 2026-11-30**

*"Sometimes, (at least the option for that is here and I already did it like
that once) we move stuff from old switches to new switches, but the new
switches are already running and have shit plugged in already."*

The planner's model was a new switch fresh from ZTP: every access port empty,
dual-homed filled from port 1 up, single-homed from the last access port down.
On a switch that is already running, that sends an installer to a port with a
cable already in it.

**Answered, both halves, by the user:**

1. *What should the plan do about an occupied port?* **Plan around it.** Not
   "list it in the sheet as well" and not "refuse until told".
2. *Where does the plan learn it from?* *"It should be able to read them. But
   the plan step needs to work without connection to the new switch."*

**Built as D32.** `Placement.in_use` is `{new switch: ports already in use}`
and the allocator seeds it into the per-switch "not available" set, so every
placement rule skips those ports already. `--read-new-switch` fills it by
reading the named switches; without the flag, and for any switch that cannot
be read, the plan runs exactly as before and says which switch it could not
read. `usage.ports_in_use` is the one rule, shared with what `--preflight`
already warns about per port.

**Still open from the same message:** a parameter changed by hand during the
window - the user's *"maybe then changing some parameters"* - is not carried
back into the plan for the next window. `--check-config` would see it
afterwards as EXTRA, "something on the switch the file didn't ask for", with no
way to say "and it should be in the file next time". That is a feature, and
nobody has asked for it yet.


### Answered 2026-11-30 (see D33)

* **C4.1** `lacp smlt-sys-id` — *ZTP sets it; only check it.* Built: two
  `--preflight` checks, per switch and across the pair.
* **C4.3** an off-convention I-SID — *reuse it, keep the `[!]` mark.* Today's
  behaviour, confirmed.
* **R6** downstream switches — *flag them, same placement.* Built:
  `PortState.downstream`, `downstream_switch_patterns`, a sheet note and one
  line in Plan notes.
* **C4.7** the LACP standard — *not answered on purpose:* "I need to check
  that. Don't want to give you fake news." Now a capture request: one LACP
  member port's config and the global `lacp enable`, read off a finished leaf.


## Round 7 — raised by the AixBOMS importer (2026-12-03)

### R24. How the rack names work — offered by the engineer, **answered in full 2026-12-04**

The importer reads the far end's rack out of the export and hands it to the
allocator as `Link.location`, which D26 balances **whole locality groups** onto
whole new pairs so that "an installer walks one rack at a time". Which string
is the group decides whether that promise holds, and right now it rests on a
shape I read off one file, not on how the DC actually names things.

What the export shows (anonymised, so the letters and digits are substitutes
but the structure is real):

```
zx-31.uf10          zx-31.ue05      zx-31.uh03      zx-31.ua07
zx-31.ua12.r1       zx-31.ul06.r1   zx-31.ul12.r1
```

and in one chain **both** `zx-31.ul12.r1` and `zx-31.ul12` appear, the second
one level further out - so `zx-31` contains `ul12` contains `r1`. Three levels.

**What the importer assumes today** (`aixboms._RACK`): the rack is the first
two components, `zx-31.ul12`, and the third is detail to be dropped - because
the same place arrives as `zx-31.ul06.r1` on one row and `zx-31.ul12` on
another, and a locality group has to be able to compare the two. The raw string
is kept for display.

**The four things that would settle it:**

1. **Which component is the thing a technician walks to?** If `ua12` is the
   rack, today's key is right. If `zx-31` is the rack and `ua12` is a position
   *inside* it, then the importer is splitting one rack into five groups, and
   D26 would cable one new pair from five different racks while believing it
   was doing the opposite. In the 8404's export that is the difference between
   **one** locality group and **five**.
2. **What is `.r1`?** A side of the rack (front/rear), a sub-rack, a rail? It
   is dropped today. If it is something a technician would walk to separately,
   dropping it is wrong.
3. **Does sharing `zx-31` mean two racks are near each other** (a row, a room,
   a suite)? If yes, nothing needs building: the room is the leading component,
   so sorting on the key already puts the racks of one room next to each other
   and the groups come out in walking order. If `zx-31` is a billing code or a
   building with racks at both ends, the ordering is meaningless and D26 should
   be told so rather than left to look sensible.
4. **Is every rack named this way?** The shape the importer recognises is
   `<something>.u<letter><digits>` with an optional third part. A rack named
   any other way is classified as a host, so its links get **no** location -
   which is reported per link as a problem, not silently dropped, but it does
   quietly shrink how much of a plan is placed on real racks. One line saying
   what the naming rule is would be enough to pin it.

*Nothing is blocked on this* - the importer works and reports what it cannot
read. What is at risk is only whether the groups it produces are the groups the
DC would draw, and question 1 is the one that could make the plan confidently
wrong rather than merely incomplete.

---

**Answered 2026-12-03 by the engineer**, three of four:

> *"zx is the building. 31 is the floor and room. ua12 is the rack. r1 is the
> 'rack height'. [...] Sharing zx-31 means they are in the same room. But this
> room could be 200sqm or even more. And yes, this is the naming concept for
> all the racks in our company."*

1. **The rack is the middle part** - so the importer's key was right, and
   `Link.location` is the rack a technician walks to. A locality group is one
   rack. Confirmed, not changed.
2. **`.r1` is a height inside the rack**, so dropping it is right: two devices
   at two heights of one rack are one walk, and `zx-31.ul06.r1` and
   `zx-31.ul12` had to be comparable anyway.
3. **Same room is NOT the same place.** `zx-31` is building + floor + room, and
   a room can be 200 m2 or more - so the room must not become the group, which
   it is not. But it also means the *ordering* answer below matters more than
   it would in a small room: two racks in one room can be 20 m apart.
4. **The naming is company-wide**, so the shape is safe to build on.

**Still open: the order of the racks**, which the engineer is checking against
a rack map. *"afaik there are multiple rows that differentiate each other in
the 'ua12' part but I am not sure if the u or the a is the component that
'switches (first)'."*

This affects **ordering only, not grouping**. D26 walks the groups in sorted
order and hands each new pair a contiguous share, so the rack name's sort order
decides *which racks land on which pair*, not whether a rack gets split. In the
8404's export the racks are `ue05`, `uf10`, `uh03`, `ul06`, `ul12`: if the
second letter is the row, sorting walks row by row, which is what someone
pushing a trolley does. If the digits are the row, the current order crosses
the room repeatedly. The consequence of being wrong is a longer walk, not a
wrong plan.

**Changed on the strength of this anyway** (`aixboms._RACK`): the rack pattern
no longer requires the first letter to be `u`. Every rack in the one export
began with it and the second letter varied, but with the row component
unconfirmed, a site whose racks read `aa12` or `ba12` would have had every
location silently reclassified as a hostname and lost. Two letters plus digits
is still discriminating - no label of a real hostname looks like it - and that
is pinned by a test for each direction. This is the `GW-IPv4` lesson applied
before the fact rather than after it (D36).

---

**Answered in full 2026-12-04 by the engineer**, the fourth question with it:

> *"Our data center is built like a table. Like this: `ua. ub. uc. ud.` across,
> `17 16 15 14` down. GX is from ua01 to ul17. ZX is a bit different, split
> into two 'tables': ua-uf, 01-15 and ug-ul, 01-17. So if possible, near each
> other in the U* row is more important than the numbers."*

So the **letters are the row** and the number is the position along that row:
`ua` is a row of 17 racks in GX, and `ua01` and `ua17` are the two ends of it.
Adjacency is **row-major** - the row letter sorts before the number - which is
also the engineer's rule stated directly: being in the same `u*` row counts for
more than being at a near number.

**What changed** (`plan._location_key`, `plan._locality_key`). The old sort was
the plain string, which *does* give row-major order - `zx-31.ue05` before
`zx-31.uf10` - but only because every number in the one export is written with
two digits. One rack typed `ua2` instead of `ua02` and a string sort files it
after `ua10`, splitting the row, far from this code and with nothing to say
why. The key now splits each location into runs of text and digits and compares
the digit runs as numbers, so the row letter still leads and the position along
the row is read as a number. `parsers.common.port_sort_key` could not be reused
for this: it keeps only the digits, and `ue05` and `uf05` would sort equal,
losing the row. Behaviour on every two-digit name, which is every name seen so
far, is unchanged.

**Two things that need no code and are now pinned by tests** rather than left
to look right by accident:

* **ZX's two tables** (`ua-uf` and `ug-ul`) stay whole on their own. Row-major
  order finishes `uf` before starting `ug`, so the split needs no knowledge of
  it anywhere in the tool.
* **Two rooms never interleave**, because the room is the leading component of
  the name. A walk finishes `gx-14` before it starts `zx-31` even though both
  use the same row letters. Answer 3 above said the room must not become the
  *group*; this is the other half - it is still right for the *order*.

A group nothing placed (the empty location) still sorts first, as under the
string sort, so a run with no export is ordered exactly as it was.

The pins are in `tests/test_plan_balance.py`, under "which rack is next to
which", including one end-to-end test that four old pairs at `ua2`, `ua10`,
`ua11` and `ub1` split onto two new pairs by row and not by spelling - it fails
if the key goes back to comparing text.

---

## Round 8 — R9, written up and answered the same day (2026-12-04)

### R9 (second half). When is it platform-VLAN config on a flex-UNI DC leaf? — **never. Closed 2026-12-04**

R9's first half was answered in round 2 - *"the user's choice, I-SID by
default"* - and that is what got built. The second half was never answered and
is now the only thing left in phase 3 besides the C1 baseline: **is there ever
a VLAN on a DC leaf that should be plain platform-VLAN config rather than an
I-SID service, and if so, how does the tool know which?**

**What is built today, exactly.** There is no platform-VLAN code path at all.
`new_switch_config.py` turns every VLAN binding of an old port into a `c-vid`
or `untagged-traffic` member of `i-sid <id> elan`, and `isid.resolve` has four
outcomes - three of which end in **no port config for that VLAN**:

| outcome | what the file says | what a human must do |
|---|---|---|
| resolved (explicit / fabric) | the real `i-sid … elan` service | paste it |
| reserved estate-wide (VLAN 1, 31) | a note, no config | nothing - correct |
| excluded in `config.yaml` | a note, no config | nothing - deliberate |
| **review** - no I-SID resolvable | a **commented-out** `i-sid` / `c-vid` block, "decide, then plan again" | decide the I-SID, re-plan |

So the tool's answer to R9 today is "always I-SID, and if I cannot pick one I
will not guess". For every VLAN in every capture so far that is right. The risk
is narrow and specific: **if a platform VLAN is a real case, it arrives as the
fourth outcome** - a commented-out I-SID block - and that block is the wrong
*form* for it, not merely an undecided id. It does not fail loudly. It offers
the wrong thing politely, in the one place a human has been told to go and
decide.

**What R9 has to answer, in the order the renderer needs it.**

1. **Does the case exist on a DC leaf at all?** If every service on a flex-UNI
   leaf is an I-SID without exception, R9 **closes with no code**: outcome four
   then means exactly what it says, "an I-SID nobody has decided yet", and the
   renderer is complete. One sentence shuts this question. Everything below is
   only needed if the answer is yes.

2. **What identifies such a VLAN?** The renderer can only act on something it
   can read, and the candidates are not equally safe:
   * *an explicit list in `config.yaml`*, the same shape as `isid_explicit` -
     **the council's recommendation.** It cannot be confidently wrong, and the
     tool already has the machinery and the precedent;
   * *a name pattern*, as `excluded_vlan_names` already does - cheap, and wrong
     the first time somebody renames a VLAN;
   * *"the fabric has no I-SID for it"* - the tool already knows this, and it
     is exactly outcome four. Today "deliberately local" and "nobody has
     decided yet" are **indistinguishable**, which is why this cannot be
     inferred: inferring it would silently reclassify every undecided VLAN as a
     platform VLAN, and the REVIEW list - the one thing that makes an
     unresolved VLAN visible - would empty itself;
   * *the old box's own form* (it was a plain VLAN there and the fabric has no
     I-SID) - plausible for the FE → FE case, and it reads a fact rather than
     guessing, but it needs question 5 answered first.

3. **What do the lines look like?** A capture question, not an opinion - the
   lesson of D36 is that six of twelve lines in a reconstructed block were
   wrong. Needed from one real leaf that carries such a VLAN: the
   `vlan create … type …` line and which type, whether the port joins with a
   global `vlan members add` or from the interface, the MSTP/RSTP instance
   argument, and what `flex-uni enable` does on a port that is also a
   platform-VLAN member. Written up as **C7** at the time, conditional on
   question 1 - and withdrawn unasked when the answer arrived, so there is
   no C7 in the capture list.

4. **Can one port carry both?** The sharp one, and a planning question rather
   than a rendering one. Phase 3 already hit the neighbouring limit: a 9.4
   switch refuses a `c-vid` and `untagged-traffic` of the *same* I-SID on one
   port, so the renderer drops to tagged-only and says so
   (`new_switch_config.py`, the `("t", "u")` case). If a flex-UNI port cannot
   also be a platform-VLAN member, then a device whose old port carried one
   local VLAN and three fabric ones **has no single-port answer**, and that
   has to surface in `--plan` where ports are chosen, not in the config file
   after the port is already picked.

5. **The FE → FE / CVLAN case named in the original R9.** When the old box is a
   traditional `vlan i-sid` BEB, does the new leaf get those VLANs as flex-UNI
   `c-vid`s - today's behaviour, through the fabric-confirmed I-SID - or does
   any of it stay platform VLAN? `config_extract` already classifies a source
   box as flex-UNI leaf, `vlan i-sid` BEB, BCB or VLAN-only, so the tool can
   *tell* which kind it is reading; it simply does the same thing with all of
   them.

**One thing found while writing this up** (2026-12-04) that outlived the
question and has moved to idea **I2**: a statement written by hand at the
**global** level after the paste is invisible to `--check-config`. It reports
EXTRA only for a non-global context the file configures - the global level
"holds far more than this file" and is deliberately exempt - so a global line
nobody asked for is neither MISSING nor EXTRA. Correct for the rule as written,
and worth knowing, but it is about hand-made changes in general, not about
platform VLANs.

**Nothing is blocked.** Phase 3 generates correct config for every VLAN that
resolves to an I-SID, which is every VLAN seen so far, and an unresolvable one
is reported rather than guessed.

**What would close it:** one sentence for question 1.

---

**Answered 2026-12-04 by the engineer. R9 is closed, and it closes with no
code** - the outcome question 1 was written to allow:

> *"1. Each DC leaf looks like what I provided, so no. 2. Answer before was no.
> 3. Don't get the question. 4. Nah."*

1. **No.** Every DC leaf looks like the captures already in the repo, so there
   is no VLAN on a DC leaf that should be platform-VLAN config instead of an
   I-SID service. The renderer is complete as built: "always I-SID, and if I
   cannot pick one I will not guess" is not a default, it is **the** rule.
2. Moot, and answered the same way. No identifier is needed because there is
   nothing to identify - and in particular **nothing is inferred** from "the
   fabric has no I-SID for it", which was the candidate that could have
   emptied the REVIEW list.
3. Moot. It was only "if such a VLAN exists, send one real example of its
   config lines so that nobody reconstructs them from memory" - the D36 lesson.
   With question 1 answered no, there is nothing to capture; **C7 was written
   down and withdrawn the same day**, before it was ever asked of anybody.
4. Moot too, and the answer closes the one part of R9 that could have reached
   back into `--plan`: a port does not carry both, and since no port carries a
   platform VLAN at all, port choice stays entirely a phase-3-free question.
   `--plan` needs no change.

**What this settles for good**, and the reason the question was worth asking
even though the answer changed no code: a `[REVIEW]` block in a generated
config now has exactly **one** meaning - an I-SID nobody has decided yet. It is
never the wrong *shape* for the service. That is recorded in the code at
`isid.py`, so a later reader does not have to re-derive it, and it means the
REVIEW list stays a to-do list rather than a mixed bag (the D36 lesson about
markers that lose their meaning).

Phase 3 has no remaining item that blocks it. The **C1** baseline capture
would verify `--preflight` against a real ZTP'd switch rather than unblock
anything (corrected 2026-12-05, D3's amendment), and the engineer has said the
next switch is not prepped until March 2027.

---

## The staleness sweep (2026-12-05)

Three "waits on X" entries were found stale in two days - **C1** (the baseline
check was built as `--preflight`), **C4.4** (the ERS LACP key is answered by
documentation and the code already written to it) and **C4.5**
(`--changes-since` exists). None had been wrong when written; each recorded a
gap that the code closed afterwards, and nothing re-read them. So every
remaining dependency claim in `docs/FOLLOW-UPS.md`,
`docs/CAPTURE-REQUESTS.md` and this file was checked against the code.

**Found stale, and corrected:**

* **B3** (`show interfaces gbic-info`) claimed *"without this every ERS link is
  planned as copper"*. Not true: the command is in `commands.toml`,
  `ers_parsers.parse_gbic_info` parses it and
  `collectors/switch.py:_apply_ers_modules` applies it, with tests. The
  fixture is **doc-derived** (`tests/fixtures/ers_doc_gbic`), so B3 verifies the
  path rather than enabling it - the same correction C1 got.
* **C4.1, C4.3, C4.7 and C4.6** were still listed as open questions in
  `CAPTURE-REQUESTS.md`'s C4 table while the **same file's** summary two
  hundred lines above already recorded C4.1 and C4.3 as answered on 2026-11-30.
  C4.7 was answered by C6 on 2026-12-03, and all three questions under C4.6
  (R6, R19, R20) were answered on 2026-11-29/30. Only **C4.5** is still open in
  that table, and only as a staleness warning.
* **`lacp smlt-sys-id`** in `FOLLOW-UPS` #4 said the open part was *"whether
  `--preflight` should compare it across a pair"* - which `check_pair` has done
  since C4.1 was answered. The sentence contradicted itself in its own second
  half.
* **C3**'s entry still called **R24** "newly open"; it was answered in full on
  2026-12-04.
* **"the ones already answered (R18-R23)"** included R18, which is not
  answered. Narrowed to R19-R24 with R18 named as the exception.
* Six references to **"idea N" / "finding N"** pointed at numbering that cannot
  be resolved: there has never been a numbered list of ideas in this repo, and
  `REVIEW-2026-11-19.md` gives every seat its own 1., 2., 3., so "finding 3" is
  ambiguous. Replaced with what each one means in words.

**Checked and still true** (so the next sweep need not redo them): C5 - the
`learned` + `LOCAL` filter at `collectors/switch.py:752` is real and the only
I-SID MAC fixtures carrying `LOCAL` rows are the doc-derived ones, in both
repositories; B1 - both `ist` spellings are read (`ers_config`), and `show mlt`
for an LACP trunk with no MLT bound is genuinely unseen, with the
`1000 + key` fallback named in the MLT's `origin`; the channelised AixBOMS port
really does reconcile as `SWITCH ONLY` (`tests/test_aixboms.py`); the `.xlsx`
reader really is tested only against a workbook the suite writes itself; the
per-port `fdb-entry` fallback really does still use the local
`parse_mac_table`; and `show spanning-tree mstp port-role` really has no parser
and no caller.

**What is actually outstanding after the sweep**, in full: **B1** (an ERS IST
pair - the main source platform, and no production ERS capture exists at all),
**B2**, **B3** and the per-port `fdb-entry` form as verification captures,
**C5** (a real `LOCAL` row), the two small AixBOMS follow-ons (an `.xlsx`, a
channelised port), **C1** in March 2027, **R18** as a fact that blocks nothing, and
**C4.5**'s staleness warning. Everything else on the three lists is either done
or struck through - R9 and R24, the two questions this week opened, are both
closed.

The habit worth keeping: an entry gets a **date it was last checked against the
code**, not only a date it was written. `FOLLOW-UPS.md` now carries one at the
top.
