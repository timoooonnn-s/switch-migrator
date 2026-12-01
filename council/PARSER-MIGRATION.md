# Moving the VOSS parsers onto fabric-weft

The running log of D27. It was a scratch file until 2026-11-30; it is here
because the order, the rule and what each step turned up are the only things
that make the next step safe, and a scratch directory is cleared.

One record type at a time, each in the same five steps:

1. **compare first** - run the local parser and the library's over every
   capture in BOTH trees and diff the result. A difference is investigated
   before anything is switched; the library is never taken on trust.
   **Diff every field of the record the consumer builds**, taken from the
   dataclass rather than a list chosen by hand - `show mlt` is where that
   lesson came from: the hand-written list left out `is_ist`, and the first
   version of the new reader silently stopped setting it.
2. switch the consumer, keeping the collector's own shape (`IstState`,
   `{port: state}`) so nothing downstream changes.
3. delete the local parser, its helpers and its constants.
4. move its tests onto the library's API, keeping the fixture and the
   assertion that mattered.

## Done (2026-11-30)

| record | consumer | captures compared | differences |
|---|---|---|---|
| `show dvr interfaces` | `collectors/dvr.py:_merge_dvr_interfaces` | 21 | none |
| `show interfaces gigabitEthernet auto-sense` | `collectors/switch.py:_read_auto_sense` | 5 | **1 - see below** |
| `show virtual-ist` | `collectors/switch.py:_read_virtual_ist` | 23 | none |
| `show vlan basic` (names **and** types, two local parsers) | `collectors/switch.py:_read_vlan_basic` | 33 | none |
| `show mlt` (Mlt Info, LACP, data path, ENCAP — four tables, two local parsers) | `collectors/switch.py:_read_mlts` | 36 | **1 - see below** |
| `show interfaces gigabitEthernet i-sid` | `collectors/switch.py:_read_port_isids` | 58 | none |
| `show isis spbm i-sid all` | `collectors/dvr.py:_merge_fabric_isids` | 25 | **2 - see below** |
| `show vlan members` | `collectors/switch.py:_read_vlan_members` | 24 | **1, by design — see below** |
| `show vlan i-sid` (the VLAN↔I-SID spine, two consumers) | `collectors/switch.py:_read_vlan_isids`, `collectors/dvr.py:_merge_vlan_isids` | 25 | none, on every field of `VlanInfo` |
| `show interfaces gigabitEthernet state` | `collectors/switch.py:_read_port_states` | 48 | none (the DATE column: see below) |
| `show interfaces gigabitEthernet [interface]` (Port Interface) | `collectors/switch.py:_read_port_interfaces` | 18 | none |
| `show i-sid` (two local parsers: the fabric's c-vids and names, and the MLT endpoints) | `collectors/dvr.py:_merge_local_isids`, `collectors/switch.py:_read_isid_mlt_endpoints` | 56 | **1 - see below** |
| `show i-sid mac-address-entry` (the flex-UNI FDB) | `collectors/switch.py:_read_isid_fdb` | 7 | none |

`voss_parsers.py`: 893 lines -> **the file is deleted**. Sixteen parsers, nine
private helpers, two TypedDicts and every constant gone. What stays in
`parsers/` is `ers_parsers.py`, `ers_config.py`, `voss_config.py` and
`common.py`: ERS/BOSS gear, and two readers of a running-config, which is a
config file and not a table.

### `show vlan members`: the difference that stays

The library reports a VLAN with no members as an entry with an empty port list;
the local parser left it out of the answer entirely. The consumer is why that
matters: it writes `vlan.members = members.get(id, what it had)`, so an empty
list **wipes** a membership another source knew - and on a flex-UNI box an empty
table is the normal case, because membership is per I-SID there. The read is
documented as "never load-bearing", and absence of data must not overwrite data.

So `_read_vlan_members` drops the empty entries, which is the "keep the
collector's own shape" half of step 2. With that, all 24 captures agree at the
consumer's level. Two tests changed their question from "an empty list" to
"left out, so it cannot wipe", which is the thing that was always being relied
on.

One test had to be rebuilt: it carried a hand-made three-column header
(`VLAN / PORT / ACTIVE`) that no switch prints, and the library rightly refused
to recognise it as the Vlan Port table. It now edits the real capture's VLAN 300
row into a twice-wrapped one, at the real column offsets.

### The port tables: the DATE column, and a fallback with no caller

Both tables agreed on every field of every capture, but two things about the
answer changed, and both are worth having.

**The DATE column is now a `datetime`.** `show interfaces gigabitEthernet
state` prints when the port last changed state, which is the single best
evidence for "is this port actually used" - down since May is decommissioned,
down since ten minutes ago is a link flap. The local parser kept the cell as
text and `usage.parse_last_change_days` re-parsed it with a list of four
spellings; the library returns a real `datetime`.

`PortState.last_change` stays a string, because the age in days is computed
against the age of the RUN and not of the collection (`usage.reclassify` takes
a `now`, and its tests freeze it). So the datetime is formatted back - and the
formatter now lives in `usage.py` beside the parser that reads it, as
`format_last_change`, so the two spellings cannot drift. If they ever do, every
port's age becomes `None` at once, which silently widens every usage verdict
instead of failing. `test_port_reads.py` pins the round trip and fails if the
spelling changes.

Over 48 captures the only difference was the year: every real switch prints
`11/22/26`, which is what `_DATE_FORMATS[0]` writes, so the string is now
byte-identical to what the switch printed.

**A row whose DATE it cannot read, the library refuses** (its decision 0005).
It used to land in REASON - `reason='--   11/22/2026 11:51:53'`,
`changed_at=None`, nothing reported - and a port whose last state change was
never recorded reads as "never changed since boot", which is how a live port
gets planned as unused. The refusal costs that port its row in this table, so
it is a warning naming the row; the `interface` variant is read next and
appends the port without its date.

**And one fallback that went away.** `parse_ports` scanned a header-less
capture for anything that looked like a port row: a port id followed by two
up/down tokens. It had no caller - the collector feeds it the output of a real
command, which prints its header first - and it was not harmless. Given the
Port STATE table it read the PORTSTATE column as the media type and reported
every port's media as `up`, for all 30 state captures in both trees. The
library says "no table with the columns INDEX DESCRIPTION MTU" instead. The
test that pinned the fallback now pins the refusal.

### The one difference, and why step 1 exists

On the factory auto-sense capture the local parser found **26** ports and
fabric-weft found **12**, with `complete=True`. The real 9.4 output puts a
blank line after every twelfth row (a page break at 1/12 and 1/24), and a
blank line normally ends a table body. fabric-weft has `gaps=True` for exactly
this and the parser was not using it.

Consequence had it shipped: `--preflight` would see no auto-sense state for
ports 1/13-1/26 and read that as "auto-sense is off there", which is the answer
that lets a paste go ahead. A port left in auto-sense refuses to become an MLT
member.

Worse, the golden file written when the parser was added **pinned the loss as
correct**. Only the old-vs-new comparison caught it. Fixed in fabric-weft
(`gaps=True`), goldens regenerated to 26 records, and pinned by
`tests/test_column_overflow.py::test_auto_sense_rows_survive_the_page_break_after_every_twelfth`,
which fails without it.

### Two test fixtures that were shapes no switch prints

- `test_vlan_basic_footer_without_leading_all_is_not_a_vlan` carried a
  hand-trimmed 6-column header; every real `show vlan basic` has 9 columns
  (SUBNETMASK, VRFID, ORIGIN). fabric-weft rightly did not recognise it as the
  Vlan Basic table at all. Rebuilt by editing one word of a real capture.
- the auto-sense tests asserted on `{port: state}` from the local parser;
  they now assert on what the collector keeps out of the library's per-port
  records, which is the thing that actually reaches `--preflight`.

---

## `show mlt` (2026-11-30) — what F6 had to land first

It was **blocked**, and the block was real: fabric-weft's `values.ports()`
expanded a channelized range that crosses parent ports by guessing the channel
count, unconditionally. `expand_port_list('1/17/1-1/18/4')` gave 2 ports here
and 8 there. Guessed members are the one thing an MLT must never gain — an
invented leg is a leg the next comparison looks for and does not find, which
reads as a degraded MLT on the check that says whether a re-patched link came
back. So the library had to learn to refuse first: its decision **0020**
(`guess_channels` is the caller's choice — membership guesses wide, members
never invent) and, with it, **0021** (a column at the end of a row is read from
the right, so free text in front cannot absorb it).

### The one difference, and why step 1 exists — again

Over 36 `show mlt` captures the two agreed on 34. On the other two the local
parser said `in_datapath=True` (and `False`) for MLT 403 and the library said
"there is no data-path table".

The library was wrong. 9.4 prints that table with a **blank line** between its
stacked title lines and its column line, and a blank line cleared the gathered
header block — so `PROGRAMMED` was never in the header, and the table was found
by `("CREATED", "PROGRAMMED")`. 8.10 prints the same table with no blank line,
which is why every production capture was right and only the 9.4 lab ones were
wrong. Fixed in fabric-weft decision **0022**; three of the four `show mlt`
tables are found by words that sit on a title line, so the splitter was the
right place rather than that one table's label list.

What was lost with it is `PROGRAMMED IN DATA PATH` — "the only member-liveness
signal we have on boxes that reject every `show interfaces gigabitEthernet`
variant", which is how a live MLT is told from a dead one when per-port state
cannot be read at all.

### And one defect the comparison did NOT catch, because I chose the fields

The first version of `_read_mlts` dropped `is_ist`. The local parser set it
from the name or an ADMIN/CURRENT of `ist`; my field-by-field comparison did
not include it, because I wrote the list by hand. It surfaced only when the
tests that assert on IST detection were moved.

**The rule has a fifth step now:** compare **every field of the record the
consumer builds**, taken from the dataclass, not a list chosen by whoever is
doing the migration. Re-run that way, all 36 captures agree on every field of
`MltState`.

### A third thing the move turned up, in the anonymiser

`tests/test_anonymize.py::test_an_anonymised_capture_reads_like_the_original`
started failing: after anonymisation, MLT 10 of the `voss` capture vanished.
The anonymiser's `_name_cells` sliced name columns at the **header's** offsets,
and `show mlt` prints NAME at column 14 of the header and column 10 of the
rows — so the cell read `SRV      access`, that was learned as a device name,
and replacing it rewrote the row's TYPE column: `access` came out as a
six-letter nonsense word. The capture still looked fine and parsed differently.

It had been latent: under the old `\w`-boundary the garbage name never matched.
Making the boundary separator-aware (D28, so a device name in a FILE name gets
replaced) is what turned it into real corruption — and the stronger fidelity
test, added the same day, is what caught it. Name cells are now taken as whole
words.

## `show isis spbm i-sid all` (2026-11-30) — the library truncated a switch name

Two of 25 captures differed, and the library was wrong: `HOST_NAME` is 31
characters wide on 9.x and
`gx-11-s72-p1-core-distribution-01` came back as
`gx-11-s72-p1-core-distribution-`. HOST_NAME is the node that **advertises**
the I-SID, so a truncated name matches no switch and the service reads as
advertised by nobody.

The cause is the one decision 0018 exists for: the table was cut at the next
column's start, and it had never been opted into the overflow tolerance.
"The whole migration-night path is opted in" was a list written by reading the
parsers, and this is the table that list missed.

**The two repositories knew different things.** switch-migrator had already
found this defect in its own parser and had two tests for it, by name, with the
same 33-character switch name -
`test_a_long_host_name_is_not_cut_at_the_isid_name_column` and
`test_9x_lets_a_long_host_name_run_into_the_next_column`. fabric-weft could not
have found it: 561 of its golden rows carry a host name and the longest is 21
characters. The comparison is what moved the knowledge across, and the two
tests moved with it onto the library's answer.

Fixed in fabric-weft (0018's correction of 2026-11-30), no golden file moved,
pinned by a reconstruction of the real 9.4 header in its
`tests/test_column_overflow.py`.

## `show i-sid` (2026-12-01) — a range of MLTs, and a defect worth the whole rule

Two local parsers read this one table, and a third read the I-SID FDB beside
it. All three agreed with the library - once the library could read the table
at all on one capture.

`int('401-402')`. An MLT binding may name a **range**:

```
2502200  ELAN  N/A  -  c2200:401-402  C  ---  -  ---  -  -  --  ISID-2502200
```

`c-vid 2200` on MLT 401 **and** MLT 402, which is what `c-vid <vlan> mlt <id>`
on two MLTs prints. The library raised on the cell and `build_each` dropped the
whole row: the I-SID's name, its c-vid and every port endpoint, gone over two
MLTs it could have placed.

Consequence had it shipped: `_read_mlt_services` is the ONLY place an MLT's
services are read on a switch whose config was not read - the per-port I-SID
table does not list MLT endpoints at all. So the MLT would have had no services
at all, and the check that says whether a re-patched link came back on a
migration night would have had nothing to compare it with.

Fixed in fabric-weft as `values.id_list`, recorded as a correction to its
decision **0020**: that decision is about a channel count the output does not
print, and an MLT id, a VLAN id and an I-SID are single flat numbers, so
`401-402` can only mean 401 and 402 - there is nothing to guess and no caller
choice to make. It still refuses a descending range or one wider than the
widest flat id space Fabric Engine has, because that is how a cell cut in the
wrong place shows up.

**The capture moved with the fix**, as `fe-9.4-gns3-r1-after-paste/`: the only
output in either tree with that shape, and also the only one with a two-word
I-SID name (`Onboarding I-SID`). Nothing in the library's 840 tests had either.

### The FDB: a compare the corpus limits

`show i-sid mac-address-entry` has 7 captures and only ONE with `learned` +
`LOCAL` rows - the documented example (KB 000121112). The other six are empty
or carry a NON-LOCAL row, which both readers correctly exclude. So the compare
is as strong as the evidence allows and no stronger; a capture with real
learned rows is still request A1 in `docs/CAPTURE-REQUESTS.md`. What the move
did buy is that the three-field filter (`learned`, `LOCAL`, a MAC) is now
written against named fields of a record rather than against token positions.

### A sixth thing the move turned up, in the bundle builder

The new capture arrived with a test that reads it **by name**, and the bundle
ships only the capture sets on a curated list. So the shipped suite would have
failed on the server with a test that cannot find its fixture - while passing
here. `tools/make-bundle.py:missing_modules` existed for exactly this class of
mistake ("git does not have it, and `ship` says it should travel") but only
looked at `.py` files. It is `missing_files` now and looks at every file the
ship regex would carry; the capture is in both bundle lists, and
`test_the_shipped_suite_passes_from_an_unpacked_copy` covers it.

### The third hand-made header

`test_parse_isid_local_unknown_type_and_vlanid_column` had no header **at
all** - three bare data lines. The question it asked is a good one (an unknown
TYPE must anchor its own I-SID, the 9.x VLANID column is a c-vid, and a name
starting with `c` is a name and not a binding), so it was rebuilt by editing
the 9.4 capture's own VLAN-60 row. That is the third time in this migration;
see the note at the end of D27.

## Next, in order

**Nothing.** The VOSS half of D27 is finished: there is no local VOSS table
parser left to move.

The port tables were billed as "the big one" because 79 `PortState(`
constructions across 13 test files depend on its shape. They were not: those
build the model directly, and step 2 keeps the model. Only the four places that
called the two parsers moved, onto `tests/port_reads.py`.

What a future move would be, if anyone wants it:

| what | why it has not moved |
|---|---|
| `voss_config.py` | reads a running-**config**, not a table. fabric-weft has `parse_running_config`, but this one answers a different question: per-port VLAN/I-SID bindings with their tagging, assembled across contexts |
| `ers_parsers.py`, `ers_config.py` | ERS/BOSS. Nothing else reads that gear, and fabric-weft is a Fabric Engine parser |

**Never moves:** `ers_parsers.py` (239 lines) and `ers_config.py` (328) are
ERS/BOSS. Nothing else reads that gear, and fabric-weft is a Fabric Engine
parser.

## After the migration: the captures nobody had run through the library

The five-step rule compares the records the **collector** builds, over the captures
that carry them. That is its strength and its limit: it said nothing about
`show lacp interface`, `show running-config`, `show isis spbm` or any other command
on any capture nobody had tried. Both suites were green over the captures they each
expect, which is not the same question.

`tools/weft-sweep.py` asks the other one: every fabric-weft parser over all 150
Fabric Engine captures in `tests/fixtures/`, in strict mode, with the command taken
from each file's name. Two defects, within an hour, on captures that had been in
this tree for days:

| found | where | what it cost |
|---|---|---|
| `LACP Extention`, the switch's own typo, on some 9.4 builds | fabric-weft (0024) | `show lacp interface` needs all five of its per-port tables or it yields nothing: every port's LACP state, its selected aggregator and its timers. `timeout-time` is in that table and C4.7 asks what the company sets it to - the answer would have read as an empty list |
| four shapes of `show running-config verbose`: a context restated in another case, an opener switching context with no `exit`, config mode stepped out of for one command, and three unknown openers (`router bfd`, `router vrrp`, `application`) | fabric-weft (0025, correcting 0016) | 5257 readable lines came back incomplete with 33 reported lines - and in **strict** mode, the one an exact pre/post check uses, nothing at all. Now: 3945 records, nothing skipped |

One command stays unread and nothing asks for it: `show spanning-tree mstp
port-role`. The sweep prints it every run rather than hiding it, which is why it is
a tool with an exit code and not a test: "the library has no parser for this" is a
legitimate state, and a red suite over it would get silenced.

`show interfaces gigabitEthernet fdb-entry` was on that list too, with the same
"nothing asks for it" beside it, **and that was wrong**. This repository has read
that command since before this migration, in `parsers/common.py:parse_mac_table` -
the last VOSS parser D27 left behind, and the one place where a VOSS table is still
read by guessing at line shapes rather than by its columns. What writing the library
parser then found is the third and worst defect of the sweep:

| found | where | what it cost |
|---|---|---|
| a PAGE BREAK inside a table body - a blank line after the thirteenth row, which is how 9.4 paginates - ended the body | fabric-weft (0026) | `show vlan mac-address-entry` returned **13** of its 18 rows with nothing skipped, `complete=True`, and the golden file agreed because it had been written from the same wrong answer. Five MAC addresses missing from the one table a before/after check compares: a device that simply vanished |

The lesson is not about the FDB. A golden file records what the parser did, so it
cannot catch a parser that drops rows - but the captures carry the switch's own
tally (`18 out of 18 entries ... displayed`), and nothing else in them can
contradict the parser. fabric-weft's `tests/test_counts.py` now checks all 253
captures that have one. That check, not the sweep, is what would have caught this
on day one.

What the sweep does **not** do is check that a record is *right* - only that the
library reads the capture without skipping a line. Being right is what the
compare-first rule and the golden files are for.

## What the rule caught, in one place

Five defects in the library, one in the anonymiser, and three mistakes of mine.
Every one of them was found by running both parsers over every capture and
diffing the record the consumer builds - not by reading code, and not by the
test suites, which passed on both sides throughout.

| found | where | what it would have cost on a migration night |
|---|---|---|
| auto-sense rows after a page break | fabric-weft | 14 of 26 ports read as "auto-sense off", which lets a paste go ahead; an auto-sense port refuses to become an MLT member |
| the 9.4 `show mlt` data-path table | fabric-weft | the only member-liveness signal on boxes that reject every per-port read |
| a 33-character host name cut at the column | fabric-weft | an advertised I-SID attributed to a BEB that does not exist |
| `c2200:401-402` | fabric-weft | an MLT with no services, on the check that says whether a re-patched link came back |
| a memberless VLAN as an empty list | the consumer, by design | a membership another source knew, wiped |
| `_name_cells` reading `SRV      access` | the anonymiser | a capture that still looks fine and parses differently |
| a field list written by hand (`is_ist`) | me | the rule's fifth step exists because of it |
| three hand-made headers no switch prints | me | tests that proved nothing about a parser that reads headers |
