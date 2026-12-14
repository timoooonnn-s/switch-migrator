# Independent review, 2026-12-02

A cold read of the whole codebase with `docs/` and `council/` deliberately
unopened (only the README), then the docs, then fixes. Every change is
**unstaged**; nothing was committed, staged or pushed, and nothing under
`docs/decisions/` was touched.

**Gates.** Before: `pytest` 944 passed / **1 failed**, `mypy --strict` clean
(71 files), `ruff check .` clean. After: **962 passed / 0 failed**, `mypy`
clean, `ruff check .` clean. `ruff format` was not run — it is not one of this
project's gates and would reformat 116 files.

> One thing to know about that number: this file itself turns 6 of the
> `test_make_bundle.py` tests into skips (`952 passed, 6 skipped`), because a
> root-level `.md` would travel in a bundle and git does not have this one yet
> — the guard D25 describes, doing its job. The 958 above is the suite with
> `REVIEW.md` moved aside. Commit or delete this file and the six come back.

The one pre-existing failure was
`tests/test_make_bundle.py::test_the_shipped_suite_passes_from_an_unpacked_copy`,
and it was right. See F2.

Each finding below was **run**, not just read. Where a fix changes behaviour the
pre-fix behaviour is quoted from an actual execution of the committed code at
`def7792`.

---

## Summary

| # | Rating | What | Where |
|---|---|---|---|
| F1 | **10/10** | Two new pairs pool each other's SMLT services | `new_switch_config.py:549` |
| F2 | **9/10** | The mailed bundle ships a suite that fails 5 tests | `tests/test_weft_sweep.py`, `tests/test_port_fdb.py` |
| F3 | **8/10** | `--preflight` ERRORs on two correctly configured new pairs | `preflight.py:257` |
| F4 | **8/10** | A LACP MLT colliding with an existing id is reported as "same members" | `preflight.py:75`, `:164` |
| F5 | 6/10 | One MAC in two VLANs counted twice; stops `--changes-since` comparing MACs | `collectors/switch.py:1173` |
| F6 | 6/10 | A duplicated Port ID merges the wrong Engineering row | `cabling_sheet.py:630` |
| F7 | 6/10 | Menu option 7 "Everything" produces strictly less than option 5 | `menu.py:774` |
| F8 | 5/10 | The commands file makes the engineer substitute hundreds of port numbers | `report/migration.py:495` |
| F9 | 3/10 | The commands file points at a folder that no longer exists | `report/migration.py` §3 |
| F10 | 3/10 | An offline verb not in first place gets argparse's wrong error | `cli.py:1163` |
| F11 | 2/10 | `id_ranges` raises on a Port ID with no digits | `report/migration.py:330` |
| F12 | 2/10 | A `(+N more)` counted against a different number | `report/migration_tables.py:15` |
| F13 | 2/10 | A test that claims to cross-check two catalogues checks nothing | `tests/test_commands_catalogue.py` |
| F14 | 1/10 | `collect_fabric` raises on an empty DvR list | `workflow/collect.py:164` |
| F15 | **7/10** | A brace in a location name destroys the whole workbook | `report/excel.py:254` |
| F16 | 4/10 | A config typo makes every switch look unreachable | `config.py:431` |
| F17 | 3/10 | The dropdown's promised fallback note does not exist | `report/excel.py:137` |

All seventeen are fixed, each with a test that fails on the code before it.
F15-F17 came out of a second pass over the modules the first pass had not
read — see **Coverage** at the end for what is still unread.

---

## F1 — Two new pairs pool each other's SMLT services (10/10)

`new_switch_config.peer_services` pools an SMLT's services across both new
peers, which is right and well argued (the vendor quote in its docstring is
exactly the point). It keys the pool on **`new_mlt_id` alone**.

An MLT id is unique on a switch, not in a window. **D26** fills two new pairs
evenly and that is now the planned shape; dual-homed links start at port 1 on
every pair; the id follows the first member port (`400 + port`). So
`leaf1-a/leaf1-b` and `leaf2-a/leaf2-b` both get **MLT 401**, for two unrelated
end devices — and the union crossed the pairs.

Run against `def7792`, two old vIST pairs (one carrying VLAN 100, one VLAN 300)
onto two new pairs:

```
leaf-a ['c-vid 100 mlt 401', 'c-vid 300 mlt 401']
   PROBLEM: VLAN(s) 300 are on this SMLT's other peer but were NOT on the old leg that lands here...
leaf-b ['c-vid 100 mlt 401', 'c-vid 300 mlt 401']
leaf-c ['c-vid 100 mlt 401', 'c-vid 300 mlt 401']
leaf-d ['c-vid 100 mlt 401', 'c-vid 300 mlt 401']
```

Every leaf gets a Switched-UNI endpoint for a service its pair never carried,
and all four are told, as "a data defect somebody has to look at", that a VLAN
was missing from the old trunk. It is wrong in the generated config, wrong in
the problems list, and the problems list points the engineer at the old
switches, which are fine.

This is the most serious thing I found and it is a direct consequence of the
most recent planning decision. D26 is asserted by tests for *placement*; nothing
asserted that two pairs' configs stay apart.

**Fixed.** `peer_services` now returns `{new switch: {mlt id: services}}` and
keys the pool on the **vIST pair** — `tuple(sorted({f.name, f.peer}))` from
`plan.fill`, canonical from either side. A switch with no peer pools only with
itself. After:

```
leaf-a / leaf-b : ['c-vid 100 mlt 401']
leaf-c / leaf-d : ['c-vid 300 mlt 401']
no problems
```

Test: `test_two_new_pairs_do_not_pool_each_others_services`, which asserts the
premise (`{m.new_mlt_id for m in plan.moves} == {401}`) before the conclusion.

---

## F2 — The mailed bundle ships a suite that fails 5 tests (9/10)

`tools/make-bundle.py` ships the test suite because *running it is how an
install is verified*, and of `tests/fixtures/` only `BUNDLED_CAPTURES =
("ers", "voss")`. `tests/captures.py` exists precisely so a test that needs
another set skips instead of erroring. Two test modules did not use it:

* `tests/test_weft_sweep.py` read a module-level `REAL` path into
  `tests/fixtures/voss_94_lab3/` — four tests, `FileNotFoundError`.
* `tests/test_port_fdb.py::test_the_library_and_the_local_parser_still_agree`
  rglobs for `*fdb_entry*.txt` and **asserts** the corpus is non-empty. Both
  such captures live only in `voss_94_lab3/`.

Reproduced by hand in a thinned copy of the tree:

```
5 failed, 808 passed, 132 skipped
```

which is, line for line, the output the repo's own guard was already printing:
`test_the_shipped_suite_passes_from_an_unpacked_copy` was **red on `main`**.
D25 recorded a comparable red as "the test doing its job" because two modules
were untracked; this one is not that — these files are tracked, and the guard
was reporting a real defect in the deliverable.

**Fixed.**

* `test_weft_sweep.py` reads the capture through a `real` fixture backed by
  `captures.capture_set("voss_94_lab3")`. Gating the module would have been
  simpler and worse: `test_our_own_captures_all_pass_the_oracle` sweeps whatever
  the copy *does* carry, and in a thin tree it and the two
  no-capture-needed oracle tests are the only proof of the oracle left.
* `test_port_fdb.py` calls `captures.capture_set(...)` — which skips on a thin
  tree — and only then raises the original assertion, so a **full** tree with no
  capture still fails as a broken copy.

Thin tree now: `809 passed, 137 skipped`. The repo's own bundle test is green.

---

## F3 — `--preflight` ERRORs on two correctly configured new pairs (8/10)

`preflight.check_pair`'s docstring says it checks "both peers of a vIST pair",
and **D33** records the C4.1 answer as "two checks, per switch and **across the
pair**". The code compared every switch in the run against every other:

```python
if len(set(seen.values())) < MIN_DISAGREEMENT:
    return
```

Two new pairs in one window must each have their **own** `lacp smlt-sys-id` — a
shared one is a different fault. Four correctly configured leaves therefore
produced `ERROR … the peers of this run do not share one 'lacp smlt-sys-id'` on
all four, with exit code 1, on the screen the engineer reads in the minute
before a paste. A genuine intra-pair mismatch was also reported with three
irrelevant switches named in the message.

**Fixed.** `check_pair` takes an optional `peers` mapping (`{f.name: f.peer for
f in plan.fill}`, passed from `workflow/report.py`) and groups by pair. Without
it — `--preflight` can run with no plan — a run of exactly two switches is still
taken as the one pair it almost certainly is and still an ERROR; a larger
ungrouped run becomes a **WARN that says the ids could not be matched to
pairs**, rather than an ERROR about a mismatch that may not exist. Three tests.

---

## F4 — A LACP MLT colliding with an existing id is reported as "same members" (8/10)

`preflight._mlts_in` read members from `mlt N member` only. A LACP MLT gets no
such line — the generator says so itself:

```python
sec.definitions.append(f"# members join from the port side (LACP key {p.mlt_id}): ...")
```

So for **every LACP MLT in every generated file** the member set came back
empty, and `_mlt_findings` fell through to its `else`:

```python
out.append((f"MLT {mlt_id}", WARN, "exists already with the same members - pasted before?"))
```

Nothing had been compared. The worst case is the one `_member_findings` was
written for: on a switch fresh from ZTP the id that most often already exists is
**auto-sense's own fabric MLT**, and `_member_findings` skips it (`if
mlt.mlt_id in ours: continue`) precisely because the file creates that id. So
the single most dangerous collision was reported as a reassuring "pasted
before?".

**Fixed.** `_mlts_in` also collects members from the port side, both spellings
the two generators emit (`lacp key N aggregation enable` from
`new_switch_config`, `lacp enable key N` from `mlt_generate`). And
`_mlt_findings` now has three branches, so the empty case states what it is
instead of claiming a match.

Documented in `docs/REFERENCE.md`.

---

## F5 — One MAC in two VLANs counted twice (6/10)

`collectors/switch._apply_learned_macs` did `port.mac_total += 1` per FDB
**row**, while deduplicating the stored list. The FDB is keyed by (VLAN, MAC):
a device reachable in two VLANs — a router sub-interface, a downstream switch
(which `PortState.downstream` exists to flag), a VRRP peer — prints one row per
VLAN with the same INTERFACE.

Pre-fix, four rows for two devices on one port gave `mac_total == 4`. Two
consequences:

* `_macs_cell` renders `00:11:…:01,00:11:…:02 (+2 more)` for two MACs.
* worse, `drift._complete_macs` takes `mac_total > len(macs)` as "the list was
  cut at `mac_cap`" and returns `None` — so **`--changes-since` silently stops
  comparing MACs** on exactly the ports where a change matters most.

**Fixed.** One MAC counts once per port (case-insensitively), and the count
still rises past the cap. Test
`test_one_mac_in_two_vlans_is_one_mac_on_the_port`; against `def7792` it fails
with `assert 4 == 2`.

MLT fan-out to member ports is unchanged — you cannot know which leg a MAC was
learned on, and the docstring says so.

---

## F6 — A duplicated Port ID merges the wrong Engineering row (6/10)

`_drop_duplicate_links` is a careful, well-reasoned backstop for one old port
appearing twice. The **Port ID** has no equivalent, and it is the one
identifying cell on a page people write into by hand: fill-handled down the
column, or copied with a row and then only half edited.

`_merge_engineering` keyed on it first (`by_uid = {r.uid: r for r in sheet.rows
if r.uid}` — last wins). Run against `def7792` with two links sharing `P0001`:

```
{('1/7', None), ('1/8', 402)}      # expected {('1/7', 401), ('1/8', 402)}
```

Both Engineering rows merged onto one Cabling row, so one link transiently got
the **other link's NEW MLT ID** and the other got none. `uids_from_sheet` also
carried the clash into `assign_port_uids`, which kept the duplicate on both
ports, and the next printed sheet had it twice.

**Fixed.** Two changes:

* the merge matches on the **old switch and port** first — the link's identity,
  written by the tool on both tabs, already unique after
  `_drop_duplicate_links` — and on the Port ID only as a fallback for a sheet
  whose old columns are empty;
* `_name_duplicate_uids` names every repeated ID in `sheet.problems`, keeps it
  on the first row and clears it on the rest so they are numbered afresh.

Two tests, both failing on `def7792`.

---

## F7 — Menu option 7 "Everything" produces strictly less than option 5 (6/10)

Option 7 is advertised as *"run 3-6 in one go with the collected data"*. It
asked for `"Name of the NEW switch (for the commands file)"` — singular — and
passed `migration_sheets=True` with **no `plan=`**. `ReportOptions.plan is
None`, so `build_report` never calls `make_plan` and `write_outputs` skips
`write_new_switch_configs`.

Run against `def7792`:

```
workbook:   ['migration-full-20261202-040930.xlsx']
config/new: []
```

Empty NEW switch/port columns, no dropdown, no dual-homing, and none of
`config/new/*.cfg` — which D25 itself calls option 5's *largest* output. D25
corrected option 5's **hint** for under-promising; option 7 was under-*doing*.

**Fixed.** Both options now call one `_ask_targets_and_plan`, so they cannot ask
different questions. After: `['leaf-a.cfg', 'leaf-b.cfg']`.

---

## F8 — The commands file makes the engineer substitute the port numbers (5/10)

`build_commands` emitted, for every connected port:

```
show interfaces gigabitEthernet fdb-entry <NEW-PORT>   # was gx-01 1/7
```

under a header saying *"substitute the new port number once the cabling sheet
is filled in"* — with the run grouped by **old** switch. When `--plan` ran, the
tool knew the new switch and the new port and printed a placeholder anyway:
several hundred substitutions by hand, at the hour of the night when a
transposed port number is most likely, grouped by a box nobody is logged in to.

**Built.** With a plan the real port is written in and the checks are grouped by
the **new switch**; a link the plan did not place (an uplink that stays) keeps
the placeholder under its own heading, and the header points at
`--verify-migration` as the thing that does this automatically. Without a plan
the old behaviour and the old wording are unchanged.

```
# --- on new-01 ---
# P0001  old old-01 1/1  expect: 00:11:22:00:00:01
show interfaces gigabitEthernet fdb-entry 1/24   # was old-01 1/1

# --- not placed by the plan - fill these in by hand ---
# P0003  old old-01 1/48  expect: (no MACs learned)
show interfaces gigabitEthernet fdb-entry <NEW-PORT>   # was old-01 1/48
```

`docs/REFERENCE.md` updated.

---

## F9 — The commands file points at a folder that no longer exists (3/10)

Section 3 for an ERS source said `# see config/{name}.cfg`.
`write_config_extracts` writes `config/old-1to1/{name}.cfg`, and its docstring
explains at length that the folder was introduced *so an engineer cannot mistake
a 1:1 extract for a planned config*. The commands file was still sending them
to the old path — i.e. to nothing. **Fixed.**

## F10 — An offline verb not in first place gets the wrong error (3/10)

`expand_verb` goes to real trouble to accept a run verb anywhere on the line
(`-c site.yaml verify sheet.xlsx`), with a test saying why. `_offline_verb`
checked `given[0]` only, so `-c site.yaml commands voss` reached the argument
parser and produced `error: unrecognized arguments: commands voss` — the one
message that sends a reader hunting for a mistyped flag.

The verb genuinely must come first (everything after it is the verb's own
command line, and these verbs read no config), so the fix is not to relocate it
but to say so. **Fixed**: exit 2 with the line to type and what is being
dropped.

## F11 — `id_ranges` raises on a Port ID with no digits (2/10)

`int(out[-1][2])` on an entry whose digits are `""`. Reachable because Port ID
is read back from a sheet cell a human can type into: `id_ranges(["P",
"P0001"])` raised `ValueError`, which loses the whole workbook, not just the
pack list. **Fixed** and tested.

## F12 — A `(+N more)` counted against a different number (2/10)

`build_verification_summary` listed `extra_ports[:10]` and then computed the
overflow against `SHOW_EXTRA_PORTS`. Equal today, so the message is correct
today. **Fixed** (one constant).

## F13 — A catalogue cross-check that checks nothing (2/10)

`test_the_two_catalogues_describe_the_commands_they_share_the_same_way` says
*"both name the same thing being read"* and then:

```python
subject = command.reads.split(",")[0].split(" - ")[0].lower()
assert subject, command
```

It never looks at `mine[command.send]`. It asserts that one of the two lines is
non-empty — which `catalogue._entry` already refuses — and would pass with the
two files describing different tables. Two files are the price of D14; this was
the only thing keeping them honest about the thirteen commands they share.

**Fixed.** The two descriptions must now share a content word (filler words
dropped, crude singularisation). It passes on all thirteen pairs today, and
rejects a drift: a `show mlt` entry rewritten to the port-description text has
no overlap. Verified both ways.

## F14 — `collect_fabric` raises on an empty DvR list (1/10)

`ThreadPoolExecutor(max_workers=min(len(dvrs), …))` refuses `max_workers=0`.
Not reachable today — the one caller checks `cfg.dvr_controllers` first — so
this is a latent trap rather than a live bug, and I had it rated higher until I
traced the caller. **Fixed** (a one-line guard, so a second caller would not
have to know).

## F15 — A brace in a location name destroys the whole workbook (7/10)

The Engineering tab shows the installer's cells through an Excel lookup into
the Cabling tab, which is a good design — the two tabs cannot disagree about
what a human wrote. The formula embeds the source sheet's **title**, and the
row number is substituted per row with `str.format`:

```python
cell.value = linked[index].format(row=excel_row)
```

The sheet title is a location **group name the user chose** — `--location-group
'NAME=loc1,loc2'`, or `location.groups` in config.yaml, or derived from the
switch name. `parse_group_args` validates only that the name is non-empty, and
`_ILLEGAL_TITLE` strips `[]:*?/\` — not braces. So a group called
`Frankfurt {neu}` makes `.format` read `{neu}` as a field of its own:

```
=IFERROR(""&INDEX('Cabling {DC1}'!$B:$B,MATCH($A{row},...
CRASH: KeyError 'DC1'
```

It fails while the workbook is being written — at the *end* of a collection
run, after every switch has been read — and takes the entire deliverable with
it. The traceback says `KeyError: 'DC1'` from inside the Excel writer, which
points at nothing.

**Fixed.** The row marker is substituted with `str.replace`, which interprets
nothing, and is now a named constant (`ROW_MARKER`) so the reason is written
down where the formula is built. Test
`test_a_location_name_with_a_brace_still_writes_the_workbook`.

Same class as F1, F3 and F6: data that identifies something being handled by a
mechanism that does not know it is data.

---

## F16 — A config typo makes every switch look unreachable (4/10)

`ConsoleServerSettings.resolve` formats two user templates at **connect** time
with no guard:

```python
user = self.username_template.format(username=username, port=console)
port = int(self.tcp_port_template.format(port=console))
```

Nothing validates them at load, though `config.py` validates almost everything
else. A mistyped field — `{user}` for `{username}` — raises an uncaught
`KeyError` inside `make_runner`, which `collect_one_switch` catches, because
"one bad device must not kill the run":

```python
failed.errors.append(f"unexpected connect error: {exc.__class__.__name__}: {exc}")
```

So **every** switch comes back unreachable with `unexpected connect error:
KeyError: 'user'` as its reason. The run completes, the report says the whole
site is dead, and the cause is one line in config.yaml — reported in the
language of a network fault, after a full run's wait. The console-server path
has 832 lines of documentation in `docs/CONNECTIONS.md`; this is the one thing
that documentation cannot save you from.

**Fixed.** `_check_console_templates` renders both once at load and raises
`ConfigError` naming the field and the two legal names — where every other
config error is already reported, before anything connects. Two tests.

---

## F17 — The dropdown's promised fallback note does not exist (3/10)

```python
# an inline list is limited to 255 characters in the file format; past
# that the dropdown would silently not appear, so fall back to a plain
# (still helpful) note rather than pretending it is there
formula = '"' + ",".join(choices) + '"'
if len(formula) > INLINE_LIST_MAX:
    continue
```

There is no note. The comment describes a behaviour the code does not have, and
the code does exactly what the comment says it is avoiding: a window naming
enough new switches to pass 255 characters (around twenty, at realistic name
lengths) gets a **NEW switch** column with no dropdown and nothing saying why,
on the sheet whose whole point is that a target is picked rather than typed.

**Fixed.** The over-long case now attaches an input message listing the names to
type. Test `test_too_many_target_switches_for_a_dropdown_leave_a_note`.

---

---

## Counter-cases: where I disagree with a standing decision

Per your instruction these are **argued, not implemented**, and nothing under
`docs/decisions/` was edited.

### 1. D30 / R22 part 2 — one global `Layout`: the escape hatch does not cover the mode you asked for

Before I opened the docs, the single thing I had written down as the biggest
structural weakness in `plan.py` was that `allocate` hands one `Layout` to every
switch on `--new-switch` while `PlanSettings` holds one global
`ports`/`uplinks`/`media`. D30 stands it down on two grounds, and the second one
does not hold:

* *"all the new switches in one window are the same model mostly"* — your call,
  and I accept it.
* *"the rare case cannot pass silently … `--preflight` reads each new switch and
  reports every planned port the switch does not have as ERROR"*.

D30 is already honest that this is one-sided (a **larger** second model is not
caught, only under-used). The part it misses is that `--preflight` is not
guaranteed to run. R23's answer, which you gave in the same session, is *"the
plan step needs to work without connection to the new switch"* — and D32 built
exactly that: `--read-new-switch` is an opt-in flag, and a plan made without it
touches no new switch at all. For a window planned that way, where the new
leaves are not yet racked at prep time, a second model is caught by **nothing**.
`--preflight` is a check that happens *after* the sheet is printed; if it fires
then, the repair is a reprint and a re-plan, which is the cost D30 is trying to
avoid.

**Built 2026-12-05** (D43), in the form this paragraph proposed and no other:
the Plan notes' first row names the model, its port and uplink counts, and
every switch planned with it. D30 is untouched.

What I would change is not the `Layout` schema — D30 is right that per-model
layouts bloat `plan:` and the flags for a case that has not happened. It is one
line in the plan's own output: **the Plan notes should say which model the plan
assumed, by port count and uplink count, and that every switch on
`--new-switch` was planned with it.** That turns a silent assumption into a
sentence on the sheet a human reads, costs nothing, and closes the hole without
touching the decision. I did not build it because it is a change to a
deliberate decision's reasoning rather than a defect.

### 2. D31 / R23 — "a parameter changed by hand is not carried back" is the highest-value unbuilt feature, not a someday

D31 names this and parks it: *"That is a gap worth a feature, not a doc fix"*,
and R23 closes with *"That is a feature, and nobody has asked for it yet."* I
think the docs under-rate it, on the strength of D31's own quote from you:

> *"Migration night should only be shut / no shut and eventually troubleshooting
> if something doesn't work and **maybe then changing some parameters**, but the
> rest is prep work definitely."*

If that is what a window is, then **every window ends with the switch and the
generated file diverged**, and the next window's prep starts from the file. The
divergence is not an exception; it is the designed outcome of troubleshooting.
Over a few windows the file stops describing the fleet, and the thing that
suffers first is `--preflight`, whose whole value is comparing a file against a
switch.

The machinery already exists. `--check-config` reads the running-config of every
switch a file is named after and already computes the delta, already labels it
`EXTRA` — *"on the switch, in a port/MLT/I-SID the file configures, but not in
the file"*. What is missing is one output: a `--check-config --adopt` that
writes those EXTRA statements to `config/adopted/<switch>.cfg`, grouped by
context, for a human to fold into the generator's inputs or into
`plan.port_lines`. No new read, no new parse, no write access, no new decision —
one file over a computation that is already performed and already printed.

I did not build it because it is a feature the decisions explicitly set aside,
and because the judgement of whether an engineer wants that file is yours.

**Built 2026-12-05 and 2026-12-06** (D42, D44): the global level is now
compared for `vlan create` / `vlan members` / `vlan i-sid`, so a hand-made
platform VLAN is a reported note instead of being invisible, and
`--check-config --adopt` writes the divergence out per switch.

**One claim above did not survive contact with the captures.** *"No new read,
no new parse, no write access, no new decision - one file over a computation
that is already performed"* is wrong on the last point. Measured against the
lab node, the EXTRA list of one switch against its own generated file held four
kinds of thing, and one of them was `isis` / `isis enable` / `isis spbm 1` on a
port auto-sense had made an NNI. Dumped into a file for folding back, that is
IS-IS on a server port - what `--preflight` reports as an ERROR. The filter
turned out to *be* the feature, which is why D44 sorts every statement into
adopt / decide first / never rather than writing the EXTRA list out. The
recommendation was right; its cost estimate was not.

### 3. Where my cold read agreed with the decision, for the record

* **D34, templates for the generated config.** I did not reach for Jinja on the
  cold read, and D34's reasoning is the reasoning I would have given — in
  particular the third cost, that `config_check.py` and `preflight.py` parse the
  same statements back, so emitter and checker are coupled today in one language
  and one test suite. F4 is a small, live demonstration of that coupling being
  load-bearing. Nothing to argue.
* **No combined cabling sheet beside the split ones** (`build_cabling_by_location`,
  D21/D22). "One link belongs to exactly one sheet, because this is a document
  people write into by hand" is correct and I would not have thought of it.
* **R21, the access hygiene set may be inert.** Here the docs are ahead of my
  cold read: I read `plan.port_lines` and did not question `slpp-guard enable
  timeout 0` or `spanning-tree mstp edge-port true` on a Switched-UNI port. R21
  already has it, with your own lab log as the citation. I have nothing to add
  beyond agreeing it is worth the capture.

---

## One feature I recommend building, which no decision argues against

**Built 2026-12-05** as `switch-migrator check-paste` (D40), with one change of
scope: the generated `.cfg` is optional, because most logs arrive without it
and the refusals are worth quoting on their own. The verdict below held up -
run against both lab logs it reports five refusals on the first paste and none
on the second, which is D36 read off the log alone.

**Read the paste log.** `--check-config` infers what a paste missed by reading
the running-config afterwards, and cannot always tell a rejected line from a
default. But a switch rejects a line *to the terminal, at the moment of the
paste*, with its own error text — and that transcript is something you already
keep: `tests/fixtures/voss_94_lab3/r2_paste_log_lab_a.txt` is one, and D18
records that the first lab paste rewrote the generator off the back of it.

A `switch-migrator --check-paste <log>` would diff the generated file against
the transcript and report, per line, what the switch said. It needs no device,
no credentials and no write access; it is strictly more precise than reading the
config back; it closes the window between "pasted" and "checked"; and the repo
already holds the fixtures to build it against. I did not build it because it is
a new command surface and D8 froze features — it is a proposal, not an
omission.

---

## What I deliberately did not do

* **No git state touched.** Everything is unstaged; nothing committed, staged or
  pushed, no branch created.
* **Nothing under `docs/decisions/` edited.** `docs/REFERENCE.md` was updated
  where my changes made it inaccurate (the commands file, the pair-aware
  preflight check); `council/` was not touched.
* **`ruff format` not run.** It is not a gate here and would reformat 116 files,
  burying every change above.
* **No AixBOMS importer, no ERS aggregation work.** Both are blocked on files
  from your side (C3/C5) and a doc-derived version would be weaker evidence than
  what `ers_config` already rests on. The follow-up list is right about this.
* **`_place_dual`/`_place_single` left alone.** D26's balancing is settled
  design and I reviewed it as such; F1 is a bug *downstream* of it, not an
  argument against it.
* **One hypothesis dropped as wrong.** I expected
  `parsers/common.expand_port_list` to raise `ValueError` on a non-numeric range
  reached through `config_check._expand` on a quoted port name. A probe showed
  it returns `[]` and logs, and `_expand` falls back to the whole statement. No
  finding.

---

## Files changed

```
 docs/REFERENCE.md                          |  18 +++++-
 switch_migrator/cabling_sheet.py           |  60 +++++++++++++++--
 switch_migrator/cli.py                     |  26 +++++++-
 switch_migrator/collectors/switch.py       |  19 +++++-
 switch_migrator/menu.py                    |  45 ++++++++-----
 switch_migrator/new_switch_config.py       |  33 ++++++++--
 switch_migrator/preflight.py               | 100 ++++++++++++++++++++++++---
 switch_migrator/report/migration.py        |  75 ++++++++++++++++++----
 switch_migrator/report/migration_tables.py |   2 +-
 switch_migrator/workflow/collect.py        |  10 ++-
 switch_migrator/workflow/outputs.py        |   4 +-
 switch_migrator/workflow/report.py         |   7 +-
 tests/  (10 files)                         | 323 +++++++++++++++++++++++++
```

New tests, each failing on `def7792`:

| Test | Finding |
|---|---|
| `test_new_switch_config.py::test_two_new_pairs_do_not_pool_each_others_services` | F1 |
| `test_preflight_smlt_sys_id.py::test_two_new_pairs_with_an_id_each_are_correct_and_not_reported` | F3 |
| `test_preflight_smlt_sys_id.py::test_a_mismatch_inside_one_pair_names_that_pair_only` | F3 |
| `test_preflight_smlt_sys_id.py::test_more_than_two_switches_and_no_plan_warns_instead_of_erroring` | F3 |
| `test_operations.py::test_one_mac_in_two_vlans_is_one_mac_on_the_port` | F5 |
| `test_cabling_sheet.py::test_one_port_id_on_two_links_is_named_and_renumbered` | F6 |
| `test_cabling_sheet.py::test_a_repeated_port_id_does_not_move_an_engineering_row` | F6 |
| `test_menu.py::test_everything_plans_like_option_5_does` | F7 |
| `test_migration_sheets.py::test_the_commands_file_writes_the_planned_port_in` | F8 |
| `test_operations.py::test_an_offline_verb_after_options_says_what_to_type` | F10 |
| `test_migration_sheets.py::test_a_port_id_with_no_number_in_it_does_not_crash_the_pack_list` | F11 |
| `test_preflight.py::test_a_lacp_mlt_clashing_with_an_existing_id_is_an_error` | F4 |
| `test_preflight.py::test_an_mlt_whose_members_the_file_does_not_name_claims_nothing` | F4 |
| `test_cabling_sheet.py::test_a_location_name_with_a_brace_still_writes_the_workbook` | F15 |
| `test_config.py::test_a_mistyped_console_template_is_a_config_error_not_a_dead_run` | F16 |
| `test_config.py::test_a_console_port_template_that_is_not_a_number_is_a_config_error` | F16 |
| `test_cabling_sheet.py::test_too_many_target_switches_for_a_dropdown_leave_a_note` | F17 |

F2 is covered by the repo's own `test_make_bundle.py` guard, which was red
before and is green now. F12, F13 and F14 are covered by the rewritten check
itself and by the existing suites.


---

## Coverage: what I read, and what I did not

Worth stating plainly, because "no more bugs found" and "no more bugs" are not
the same sentence.

**Read closely, hunting for defects:** `plan.py`, `new_switch_config.py`,
`preflight.py`, `config_check.py`, `cabling_sheet.py`, `report/migration.py`,
`report/migration_tables.py`, `report/tables.py`, `report/excel.py`,
`collectors/switch.py`, `workflow/{collect,report,outputs,recheck}.py`,
`config.py`, `models.py`, `compare.py`, `isid.py`, `standard.py`, `usage.py`,
`verify.py`, `health.py`, `drift.py`, `mac_check.py`, `snapshot.py`,
`catalogue.py` + `commands.toml`, `mlt_generate.py`, `location.py`,
`handover.py`, `parsers/common.py`, `cli.py`, `menu.py`, `tools/weft-sweep.py`,
`migration_check/portmap.py`, `migration_check/compare.py`.

**Skimmed — read for shape, not audited line by line:** `report/console.py`,
`report/progress.py`, `window.py`, `workflow/macs.py`, `connection.py`,
`manifest.py`, `tools/make-bundle.py`.

**Not read at all:** `anonymize.py`, `explain.py`, `identifiers.py`,
`profiles.py`, `version_check.py`, `config_extract.py`, `config_generate.py`,
`parsers/voss_config.py`, `parsers/ers_config.py`, `parsers/ers_parsers.py`,
and most of `migration_check/` (`snapshot.py`, `watch.py`, `catalogue.py`,
`model.py`, `roles.py`, `capture.py`, `report.py`, `platforms/*`).

Two notes on that last list. `anonymize.py` is the one I would look at next if
you want more: D28 makes it the gate — *"the anonymiser is the gate, so it has
to be checkable"* — and D25 already found one real defect in it (a non-ASCII
letter surviving), which says the area rewards reading. The ERS and VOSS config
parsers are the other: `ers_config` is doc-derived and waiting on capture B1,
so reading it would mostly re-derive what `docs/FOLLOW-UPS.md` item 2 already
says is unproven.

**Followed up 2026-12-06: `anonymize.py` was read, and the guess was right.**
Five leaks (**D45**), found by sweeping the files the tool *writes* rather than
the captures it reads. Four came out under a review list that reported nothing
- the read-back looks for the values that were learned, so a name in a shape no
learner reads is never checked for - and one was a whole running-config inside
a JSON string, which came through with the switch's name, its location, its
contact and two RADIUS keys in clear. That part of the list is now read; the
config parsers below it are not.

**And 2026-12-06: `config_extract.py` too** (**D46**), picked because it makes
a claim about itself in the header of every file it writes - *"device identity
& secrets are NOT here"*. The secrets half holds and is now a test over all
eight VOSS captures; the identity half was false twice. VOSS prints the
management interface and an addressed VLAN interface inside sections the file
keeps, so the mechanism never covered the claim's own first example - and the
file deliberately keeps every port, MLT, VLAN and I-SID name, which D28 calls
identity in as many words. A false assurance is read instead of the file.

**And 2026-12-08: `profiles.py`** (**D47**), picked by the same rule - it opens
by promising *"nothing in a profile is ever a credential"*. True on the reading
side, which refuses any key not on a fixed list; not on the writing side, which
wrote whatever the caller passed, twenty lines below the function that resolves
the session's credentials. The same gap was a plain bug too: the writer could
write a key the reader refuses, and the reader refuses the whole file. One list
now governs both ends.

The pattern across D45, D46 and D47 is worth naming for whoever reviews next:
each was a module whose promise was enforced on one path and merely stated on
the other. The read-back checked learned values but not unlearned ones; the
extract filtered sections but claimed something about lines; the profile reader
had a key list and the writer did not. Prose in this repository is unusually
careful, which is exactly why it is worth checking which half of a claim the
code actually implements.

**D48 is the same lesson one step further out:** there the check existed and
measured a *proxy*. `test_make_bundle.py` compared two capture lists to prove
that the library's suite can pass inside our bundle - a list says nothing about
what a test opens by name, and the suite had been unable to pass for a while.
It is now proved by unpacking a bundle and running it. Worth asking of any
guard in here: does it measure the thing, or something that correlates with it?

I also chased and **dropped** several hypotheses rather than report them, which
is worth recording so they are not re-chased:

* `parsers/common.expand_port_list` raising on a non-numeric range — it returns
  `[]` and logs; `config_check._expand` falls back to the whole statement.
* `parse_mac_table` losing the VLAN when a port number equals its VLAN id
  (`numbers[-1]` is the port, and the VLAN scan skips `t != iface`) — real, but
  no caller in switch-migrator consumes that VLAN, so it has no consequence.
* `mlt_generate._smlt_pairing_problems` missing "MLT 401 on one leg of each of
  two pairs" — real, and already covered by its own docstring: *"We cannot know
  from the sheet alone which two new switches are peers, so this reports the
  shape rather than asserting it."* `--generate-mlt` has no plan to ask, so the
  limitation is structural and honestly stated.
* `handover.build` flattening `path.name` into the bundle — no two files it
  copies share a basename, and the `config/` subtree is handled separately.
* `_sheet_title` giving up after 100 truncation collisions — unreachable in
  practice and it degrades rather than raises.
