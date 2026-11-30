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

`voss_parsers.py`: 893 -> 557 lines. Seven parsers, three private helpers, one
TypedDict and five constants gone. Nine parsers left (listed under "Next").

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

## Next, in order

| local parser | library | note |
|---|---|---|
| `parse_port_isid` | `parse_port_isids` | 1 call site, shape differs (`PortIsidRow` vs `PortIsid`) |
| `parse_isis_spbm_isid` | `parse_spbm_isids` | 1 call site, in `collectors/dvr.py` |
| `parse_vlan_members` | `parse_vlan_members` | |
| `parse_vlan_isid` | `parse_vlan_isids` | the VLAN↔I-SID spine: carefully |
| `parse_ports`, `parse_port_state` | `parse_port_interfaces`, `parse_port_states` | **the big one**: 79 `PortState(` constructions across 13 test files depend on the local shape |
| `parse_isid_local`, `parse_isid_mac_table`, `parse_isid_mlt_endpoints` | `parse_isids`, `parse_isid_mac_entries` | |

**Never moves:** `ers_parsers.py` (239 lines) and `ers_config.py` (328) are
ERS/BOSS. Nothing else reads that gear, and fabric-weft is a Fabric Engine
parser.
