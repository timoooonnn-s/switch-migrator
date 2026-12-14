# Decisions

Each decision: what, why, who objected and what happened to the objection.
Decisions marked **(draft)** depend on an open question in `OPEN-QUESTIONS.md`
and may change when it is answered.

---

## D1 — Scope: DC migrations onto flex-UNI Fabric Engine leaves (2026-11-19)

Source platforms: ERS (main case) and Fabric Engine/VOSS. Target: flex-UNI
Fabric Engine leaves, usually as an SMLT pair, usually fewer switches than
before. Office/branch (90 %+ 1:1) is **out of scope**; the existing outputs
keep working for it, but no new work is done for it.

*Critic:* the old VOSS→VOSS "verbatim extract" was built for 1:1 moves and
is wrong for consolidation. **Accepted:** it stays for office/branch use, is
labelled as such, and is not the DC path.

## D2 — The migration plan is the spine (built 2026-11-24, `plan.py`)

A `MigrationPlan` maps every in-use old link to a new switch and port. All
DC outputs (config, MLT blocks, sheets, verification, AixBOMS changes) are
renderings of facts + plan + standard. The plan is a file (YAML) that a human
can edit and that the Excel sheet round-trips into.

The allocator encodes the user's manual rule:

1. **Infrastructure is never allocated** — uplinks to the core, vIST, NNI,
   and ports reserved on the new model (R1).
2. **Dual-homed attachments** — real MLTs whose links reach both new
   switches, and hosts seen on two old switches/units — get ports **from the
   bottom up, at the same port number on both peers**. Same number on both
   peers is what makes the SMLT's MLT id (`4xx`) identical on both, which
   SMLT requires.
3. **Single-homed attachments** get ports **from the top down** (last access
   port of the model first).
4. When the two blocks meet, the pair is full: the plan says how many ports
   are left over. It never silently overflows.
5. **Deterministic and pinnable.** Same input, same plan. A port a human
   has fixed in the plan file is kept; the allocator fills around it.

How a host is recognised on two ports, best evidence first: the old MLT ·
the same AixBOMS end device · the same LLDP system name · overlapping learned
MACs. Weaker evidence is shown, never acted on silently.

*Field Engineer:* "the allocator must never move something I pinned."
**Adopted** as rule 5.
*Fabric Architect:* "an SMLT leg on only one peer is the worst outcome,
because it looks redundant and isn't." **Adopted:** the plan validator
refuses a dual-homed attachment that has a leg on only one peer.

## D3 — Config is produced per NEW switch, in three blocks only (draft: R9–R11; **R9 closed 2026-12-04**)

One file per new switch, containing **only**:

1. **I-SID services** — `i-sid <id> elan` with `c-vid <vlan> port …` and
   `untagged-traffic port …`, on the **new** port numbers;
2. **port config** — per new port, in the two phases the switch itself uses
   (phase I `encapsulation dot1q`, phase II `flex-uni enable` and the access
   hygiene set from the profile);
3. **MLT / SMLT** — `4xx` id, LACP key = MLT id, members per peer.

Everything ZTP owns (domain, DNS, syslog, SSH, SNMP, mgmt) is excluded *by
construction*: the renderer has no code path that could emit it. When a
baseline capture of the new switch exists (C1), it is used as a check:
I-SIDs that already exist are not created again, and NNI / vIST /
`auto-sense` ports are refused.

**Built differently, and better (noted 2026-12-05).** The baseline is read
**live**, not from a stored capture: `--preflight` reads the new switch as it is
now and reports against the generated file (IS-IS or auto-sense-NNI port →
ERROR, MLT id clash → ERROR, port already up or already carrying an I-SID →
WARN, existing I-SID the file extends → NOTE), and `--read-new-switch` feeds
ports already in use into the allocator (D32). The file itself is **not**
subtracted: it stays complete and idempotent, so it can be re-pasted and
re-read, and what the switch already has is reported to a human instead of
silently omitted. C1 is therefore not a prerequisite for this check - it is the
fixture that would prove the check against a real ZTP'd box.

I-SID per VLAN, in order: explicit decision → the fabric's existing I-SID
(DvR read) → `port-preparer`'s rule for a new service (lower prefix of the
environment) **only if** a human has named the environment → otherwise a
`[REVIEW]` placeholder, commented out.

**Amended 2026-12-04 — R9's second half is answered, and the answer is "never".**
R9 had been half-answered since round 2 ("the user's choice, I-SID by default"),
which left open whether a VLAN on a DC leaf is ever plain platform-VLAN config
instead of an I-SID service - and therefore whether the three blocks above are
all of it. The engineer: *"each DC leaf looks like what I provided, so no"*, and
no, a port does not carry both. So **there is no fourth block and no renderer
option**: flex-UNI I-SID services are not the default form, they are the only
one. The consequences are worth stating because they are what the question was
for:

* a `[REVIEW]` block has exactly **one** meaning - an I-SID nobody has decided
  yet - and never the wrong *shape* for the service. Noted in `isid.py` so it
  is not re-derived;
* nothing is ever inferred from "the fabric has no I-SID for this VLAN". That
  reading was the tempting one and it would have emptied the REVIEW list, which
  is the only thing that makes an unresolved VLAN visible;
* port choice in `--plan` needs no knowledge of VLAN form. The one branch of R9
  that could have reached back into phase 1 (a port carrying a platform VLAN
  *and* flex-UNI services, which would have had no single-port answer) does not
  exist;
* capture **C7** was written down for this and withdrawn the same day, unasked.

D1's "flex-UNI only" is therefore not just the scope of the tool, it is the
scope of the estate it runs on.

*Critic:* LACP member-port syntax on VOSS is still unverified (no real
running-config of an LACP port). **Accepted:** no LACP line is emitted until
C2 or C4 arrives and the syntax is pinned in a test.

### D3 — built 2026-11-25 (`new_switch_config.py`)

As decided above, with these choices:
* It renders from facts + plan (old VLAN bindings, new ports), not from the
  sheet's text cells: a re-plan with `--pins` from the snapshot regenerates it.
* Three kinds of line no capture shows yet are emitted but marked
  `[UNVERIFIED]` and listed in the header: `c-vid … mlt`, `encapsulation
  dot1q` on an MLT, and LACP member ports. *Critic:* D3 said "no LACP line
  until C2/C4" - **revised**: `interface mlt / lacp enable key` IS in a real
  capture (MLT 197), only the member-port side is unknown, so that part is
  marked instead of withheld.
  **Down to one, 2026-11-30:** `encapsulation dot1q` on an MLT was settled by
  lab round 4 and LACP member ports by the 9.4 lab6 build (both already
  recorded under D18/D19), but the constants, this file, the generator's
  header and the README all went on listing three. A marker list where two
  entries in three are already answered reads as boilerplate, and then the
  real one is skipped with them. `UNVERIFIED_MLT_ENCAP` and
  `UNVERIFIED_LACP_MEMBERS` are deleted; `untagged-traffic mlt <id>` is the
  one that stays, worded to say that it is the paste that is missing and not
  the spelling (its tagged counterpart was accepted and stored by 9.4).
  `tests/test_new_switch_config.py` now also asserts it DOES appear on a file
  that renders untagged traffic onto an MLT - the set only ever proved it
  stayed silent.
* A VLAN with unknown tagging is emitted as a tagged c-vid and named as a
  PROBLEM on that port, not hidden.
* An old port that was admin-down stays `shutdown`, flagged.
* Only flex-UNI (I-SID) output. R9's "VLAN config by user choice" is not built:
  untagged membership in the platform-VLAN model is not in any capture.

## D4 — The company standard comes from port-preparer (revised 2026-11-24)

**Revised after R12:** port-preparer was an experiment and will not be used, so
its conventions are **copied** into `switch_migrator/standard.py` (I-SID rule,
reserved VLANs, MLT 4xx, LACP key = MLT id, MLT name template). The VLAN-name
codec was not copied: flex-UNI creates no VLAN names. The text below is the
original draft, kept for the record.

`switch-migrator` does not hold its own copy of the conventions. I-SID,
MLT id, LACP key, VLAN-name and reserved-object rules, and the access-port
profile, come from `port-preparer`. Start as a library dependency; extract a
shared package once it is clear which pieces both use.

*Software Engineer:* objects to a dependency on a tool that is itself at
"Phase 1". **Recorded, not adopted:** the conventions module is the stable,
tested part of `port-preparer`; the alternative is two copies that drift.
Revisit if `port-preparer` changes those APIs.

## D5 — AixBOMS is read from its export files, never scraped (draft: R13–R17)

An importer reads the AixBOMS Excel/CSV export. Because the same kind of
value appears in different columns from row to row (`ID`, `von Kind ID`,
`von Kind2 ID`, `End ID`, `End Elternidentität 1–3` hold a rack location,
a switch, `switch(unit)x(port)` or a host name, depending on the record),
the importer does **not** map columns to meanings. It:

1. classifies every value by its shape — `switch(unit)x(port)`, a switch
   name from the inventory, a rack location, otherwise a host name;
2. finds the side of the row that is one of *our* old switches;
3. reads the other side as the far end: device, device port, rack;
4. keeps the patch cable numbers (`von Port Patchkabel`, `End Port
   Patchkabel`) and the medium (`von Port`);
5. merges fibre TX/RX rows of the same port;
6. puts every row it cannot place on an **"unplaced rows"** list — never
   drops one.

Then reconciliation per (old switch, port): **agree** · **doc-only** (hidden
host: it gets a new port in the plan like any other, and is flagged "verify
at the rack") · **switch-only** (AixBOMS is missing it) · **conflict** (the
doc says host A, LLDP says host B).

After the migration the tool writes the **AixBOMS changes** list — every
record to edit by hand, old value → new value — because AixBOMS has no API.
**Cancelled 2026-12-03 (D38):** the Cabling tab already is that list, and the
DC techs who maintain AixBOMS own it and have their own process. The rest of
D5 is built as D37.

*Documentation Steward:* browser automation would save the export step.
**Rejected:** needs credentials, breaks on UI changes, and the export is one
click.

## D6 — Two sheets: rack sheet and engineer sheet

* **Rack sheet** — per old switch, in **faceplate order** (numeric port
  sort, unit by unit), narrow enough to print: Port ID · old port · **patch
  cable no.** · what is on it (AixBOMS name, else LLDP, else port name) ·
  new switch/port · ✔ · note. Hidden hosts are on it with "verify at rack".
* **Engineer sheet** — everything else (VLAN → I-SID, tagging, MLT, MACs,
  usage evidence, provenance, reconciliation status).

Both are renderings of the plan. Editing the new port on either one and
reading it back updates the plan file.

## D7 — No big-bang rewrite

The new spine (`model/plan.py`, `workflow/`) is built next to the existing
code. A module moves into the new structure when the new spine touches it.
`PortState` is split into facts / derived / plan as part of phase 1, because
the plan cannot be built on the mutable god-object.

*Software Engineer:* wanted the restructure first. *Field Engineer:* wanted
features first. **Chair:** the plan is both — it is the first new feature
and it forces the one split that matters. Everything else follows when
touched.

## D9 — migration-check is the MAC-level verification (2026-11-23) — *amended by D13 and D14*

`pre-migration-checker` (`migration-check`) stays a separate package; the
arrow is switch-migrator → migration-check → fabric-weft, never back (its own
decisions 0001/0012). It is an **optional** dependency: without it everything
else works and the MAC options say how to install it. It is not declared in
`pyproject.toml`, because it is not on PyPI and a same-named package there
would be installed instead (dependency confusion).

> **D14:** the package is no longer separate - it lives in this repository, as
> `migration_check/`. The *arrow* is unchanged and now has a test. The
> dependency-confusion point below applies to `fabric-weft` alone.

* **One session per switch.** Its commands ride on the session the collection
  already has open (`mac_check.SnapshotRecorder`), and every command the
  collection already sent is reused (`AnswerMemo`). ERS: zero extra commands;
  VOSS: three or four.
* **Baselines are taken by switch-migrator** (`--mac-snapshot DIR`), with
  migration-check's own command list. That closes both gaps its 0.2.0 left:
  old BOSS gear (legacy SSH) and old VOSS (`show vlan mac-address-entry`
  instead of `fdb-entry`).
* **After side**: `--verify-migration --mac-baseline DIR`, optionally
  `--mac-watch` (its `watch()`, paced by `mac_check:` in config.yaml; Ctrl-C
  ends the watch, not the run).
* Menu: option 2 offers the snapshot, option `v` offers it as the baseline.
* `--dry-run` lists the added commands; every one is checked to be a `show`.

*Software Engineer:* the menu and the CLI still each drive collection
themselves; this adds a shared `run_mac_check` but does not fix D7's
underlying duplication. **Accepted** — D7 fixes it when the workflow layer
lands.
*Critic:* a `--save-raw` folder of old VOSS switches is still not a usable
baseline. **Accepted:** the run names such folders before it starts, and the
README says to take VOSS baselines with `--mac-snapshot`. Teaching
migration-check to read `fdb-entry` is its own backlog item, and needs a real
capture first.

## D7 — built 2026-11-25: the workflow layer

`switch_migrator/workflow/` is the pipeline: `collect.py` (runners, per-switch
collection, fabric, dry run), `report.py` (compare, sheets, plan, health,
verification -> tables, and the exit-code rule), `outputs.py` (every file),
`macs.py` (the MAC-check steps). It takes small option types
(`CollectOptions`, `ReportOptions`, `OutputOptions`), never an argparse
namespace. `cli.py` turns flags into them; `menu.py` turns its session into
them - `Session.to_args`, the fake namespace, is gone, and the menu imports
nothing from `cli`. `manifest.build` takes a plain mapping of options.

Checked by the 461 tests and by replaying ten CLI runs over the fixtures
before and after: every sheet, config, commands file, manifest, log and exit
code identical. One intended change: with `--split-by-location` the per-site
Cabling tabs now come right after Port Info instead of after the plan sheets.
A verification sheet that does not load now fails before any switch is read
(exit 2), not after the collection.

Still open from D7: the PortState split (facts / derived / plan).

## D11 — Lint and type checks (2026-11-25) — *tightened by D12*

`pytest && ruff check . && mypy` all pass and are the bar for a change
(config in `pyproject.toml`, tools in the `dev` extra).

* **ruff:** pre-migration-checker's rule families. Ignored, with a reason in
  the config: magic values, early-return tables, many arguments, imports
  inside functions (optional dependencies). Complexity capped at 18 branches /
  60 statements; four decision tables carry an explained `noqa`
  (`_collect_voss`, `_verify_row`, `run_menu`, `generate_voss_from_ers`).
  `load_config` and `_enrich_migration_fields` were split instead.
* **mypy:** not strict - `check_untyped_defs` on an untyped-by-default code
  base. migration-check / fabric-weft are skipped (optional, Python 3.11).
* **Not done:** `ruff format`. The code base was never formatted by a tool;
  formatting it now would rewrite most lines and bury every real change of the
  next weeks in the diff. Worth doing once, on its own, when nothing else is
  in flight.

What the checks found that mattered: closures over loop variables in the LLDP
summary parser, row/severity `zip`s that would drop rows silently, an optional
console-server setting dereferenced unchecked, one variable holding two types
in the ERS generator, a module constant used before its definition, and the
collectors typed for a runner when the MAC check hands them a memo (now a
`CommandSource` protocol). Behaviour unchanged: the same fixture replay as
D7, every file identical.

## D12 — Review round 2 fixed; no suppressions left (2026-11-25)

The council's second breakdown, fixed in the code:

* **Extract:** the old VOSS extract leaves out what a ZTP'd switch already
  has or what names the old hardware's ports (the SPB B-VLANs, `vlan members
  remove 1 1/1-1/48,...`) and lists them under `LEFT OUT`. It still carries the
  old port numbers and says so: `--plan` is the route for a move.
* **ERS draft:** only stack unit 1's access ports keep their number as 1/N;
  other units and ports above the access range are flagged, never renumbered.
  The access range comes from `plan.ports` / `plan.uplinks` (48 assumed, and
  said so, when unset); per-port lines come from `plan.port_lines`.
* **I-SID worksheet:** the `explicit` snippet is no longer pre-filled with the
  first candidate. Every line is commented out with `<ISID>`, so pasting it
  unread decides nothing.
* **Version check:** on start the tool says when the checkout is behind its
  upstream, from the last fetch only (no network, no writes).
* **Port IDs** survive a re-plan: with `--pins` the sheet's IDs are kept and
  new ports get numbers above the highest.
* **Verbs:** `collect`, `plan`, `verify` as shorthands for their flags (PLAN.md's
  three verbs); every flag still works.
* Docstrings that told the story of a past bug now say what the code does.

**Checks, tightened from D11:** ruff at its default complexity limits over the
package *and* the tests, with no ignore list and no `noqa`; mypy `strict` with
no `type: ignore`. Long functions were split along their own steps (the VLAN
comparison is now a list of rules tried in order, the DvR and ERS-config
readers are tables, the menu's actions and the new-switch renderer are one
function per section), long parameter lists became small dataclasses
(`handover.Contents`, `connection.Device` / `RunnerSettings`,
`menu.MenuStart`), and every number a test checks has a name or is derived
from the fixture. Two limits the tests check are now named in the package:
`config.DEFAULT_MAC_CAP`, `report.excel.SHEET_TITLE_MAX`.

Behaviour: 468 tests pass (453 + 1 skip without migration-check). The fixture
replay from D7, run again, differs from the last one only where the fixes
above meant it to (extract `LEFT OUT`, worksheet placeholders, ERS
numbering note) and in log timestamps.

**Not done, on purpose:**
* *The PortState split* (facts / derived / plan), open since D7. The plan
  already lives in its own model; nothing today needs PortState to be
  immutable. **Recommendation:** do it when the AixBOMS import (phase 2) adds a
  second source of facts per port - that is the first time "where did this
  value come from" has two answers.
* *Raw captures inside snapshots.* A snapshot that carried the raw CLI output
  would also carry the running-config, which the collection drops on purpose
  unless it was asked for (secrets). **Recommendation:** keep snapshots to the
  parsed state; `--save-raw` stays the separate, explicit way to keep raw
  output - and it already leaves the running-config out unless the config
  was asked for.
* `ruff format`: still as in D11.

## D13 — One bundle, Python 3.11, migration-check required (2026-11-25)

* **Python 3.11** (the work server: Linux x86_64, 3.11 - R18). `requires-python`,
  ruff and mypy targets; the three `(str, Enum)` classes are `StrEnum`. The
  fixture replay differs only in paths and timestamps.
* **migration-check is required**, `migration-check>=0.2,<0.3` in
  `pyproject.toml` (and migration-check declares `fabric-weft>=0.1,<0.2`). With
  both on 3.11, D9's reason for optional was gone. The runtime gate
  (`problem()` / `available()` / `require()`, the version check, the import
  fallback) is removed; pip guarantees the version, and mypy now checks the
  calls instead of skipping the package.
* **D9's dependency-confusion point still stands**: the names are not reserved
  on PyPI. Our three packages are installed only with `--no-index` - in the
  bundle's second pip step and in the README. A plain `pip install .` into a
  fresh venv would fetch them from PyPI and must not be used. *Closing it for
  good* (placeholder registrations or an internal index) is the user's action
  and **open**.
* **One bundle** (`tools/make-bundle.py`): switch-migrator plus
  `vendor/migration-check/` and `vendor/fabric-weft/`, built from the sibling
  checkouts. It prints the install in order: third-party packages from the
  index with `-c constraints.txt`, then our three with `--no-index
  --no-build-isolation` (the user chose: pip fetches the dependencies, the
  bundle prints the commands rather than running them).
* **`constraints.txt`**: every third-party version, compiled for Linux x86_64 /
  Python 3.11. Tested: a fresh 3.11 venv with pip 24.0 installs from it, `pip
  check` is clean, and the suite passes from the unpacked copy (468 + the 4
  bundle-builder tests, which need git). Replace it with the server's `pip
  freeze --all --exclude-editable` once a migration ran there.

**Not merged.** The repositories stay separate (D9; migration-check's 0001 and
0012 - it is meant to stand alone and maybe become a TRuffle command).
*Critic:* three repos for one person's toolchain is overhead if nobody runs
migration-check on its own. **Recommendation:** revisit after a few real
migrations - if most migration-check changes need a matching `mac_check.py`
change and it never ran alone, merge it then.

> **Superseded the same day by D14**, which does what the Critic recommended.
> The user did not wait for the few real migrations: the three-checkout install
> was already the most awkward part of D13, and nothing about it was going to
> read better after a window at 3 a.m. Everything else in D13 stands - Python
> 3.11, one bundle, `constraints.txt`, and the open PyPI-name item, which now
> concerns `fabric-weft` only.

## D14 — migration-check moves in; it still runs on its own (2026-11-25)

**Supersedes** the "stays separate" halves of D9 and D13, and
`pre-migration-checker`'s own 0001 placement. Recorded there as
[decision 0013](../docs/decisions/0013-one-repository.md).

`migration_check` is a package of **this** repository, beside `switch_migrator`,
and ships in the same distribution. Nobody ran it alone, and D13's required-
dependency arrangement cost: three checkouts side by side, a second `pip`
invocation with `--no-index` so the unreserved PyPI names could not be hijacked,
`vendor/migration-check/` in every bundle, three `__version__`s in every bundle
name, and two suites - one of which skipped a test when the checkouts were not
neighbours.

**It is still usable by itself.** That was 0001's whole reason and it survives:

* `migration-check` is still a console script of this install -
  `snap | show | diff | watch`, same options, same exit codes.
* `migration_check` imports nothing from `switch_migrator`. The arrow is
  switch_migrator → migration_check → fabric_weft, as before, and
  `tests/test_mac_versions.py` fails on the first import that breaks it. The
  package can be lifted back out.
* **fabric-weft stays its own repository.** A parser library with its own tests
  and records, plausibly useful to something else, and the only part of the
  toolchain that is. Still installed from `../fabric-engine-parser` or
  `vendor/fabric-weft/`, still with `--no-index`.

**Used through the whole workflow, not just bolted on.** Everything 0012 and D9
wired up is unchanged (`--mac-snapshot`, `--verify-migration --mac-baseline`,
`--mac-watch`, menu option 2 and `v`). Three gaps closed with the move:

* **Menu option `c`, "Compare MAC snapshots"** - the comparison on two folders
  that already exist, no SSH, no collected data, no credentials. It was only ever
  reachable by dropping to a shell for `migration-check diff`; the menu is where
  the field engineer actually is. The cabling sheet is optional there and says
  what is lost without it (a port-exact verdict).
* `MacCheckJob.sheet` is `Sheet | None`, so one glue path serves both the
  collection-driven check and the offline one - the report, its JSON and the
  handover pickup are identical.
* The handover index page now **describes** `mac-check-*.txt/.json`. It had been
  copying them in with no blurb since D9.

**One version, one suite.** `migration_check.__version__` is this repository's,
asserted against `switch_migrator.__version__` and `pyproject.toml`; it is the
`tool` field of every `snapshot.json`, while compatibility stays
`SNAPSHOT_FORMAT`. The tests came in as `tests/test_mac_*.py`, fixtures under
`tests/fixtures/mac-check/`; the ERS capture is read from `tests/fixtures/ers`
here, so the formerly-skipped cross-repo test always runs. **528 tests pass, no
skips** (was 472 here + 56 there, of which one skipped), `ruff check .` and
`mypy` clean.

*Software Engineer:* two `ruff` bars in one repository - `migration_check` kept
the four ignores its own config carried (magic values, many arguments, imports
inside functions, the early-return table in `roles.py`) as `per-file-ignores`,
while D11 made `switch_migrator` split functions instead. **Accepted:** rewriting
moved code during a move buries the move in the diff - the same reason D11 left
`ruff format` alone. The scoped ignores are commented with their reasons and are
for whoever next touches those files.
*Critic:* 0001 said the verification should be usable without the migrator, and
this makes it a thing you get by installing the migrator. **Accepted as the
trade:** the import boundary and the console script are what "usable without"
has to mean in practice, and both are kept and tested. If it ever has to stand
alone again - the TRuffle command 0012 mentions - the test is the guarantee that
lifting the folder back out still works.
*Field Engineer:* nothing to relearn. Same commands, one fewer `git clone`.

## D15 — One home directory; the working directory decides nothing (2026-11-26)

switch-migrator is installed once on the work server (D13's bundle, or a `pip`
install) and run from wherever the engineer is standing. Until now the defaults
were `./config.yaml`, `./switches.yaml`, `./profiles.yaml` and `./output`, so
the tool only worked from the one directory it had been unpacked into: run it
from `/home/me` and it reported a missing config, or - worse - picked up a
`switches.yaml` that happened to be there. **No default path is relative to the
working directory any more.** `switch_migrator/paths.py` resolves one home
directory, in this order:

1. `$SM_HOME` - when set, that directory and nothing else (a typo in it is an
   error you can see, not a silent fallback to someone else's config);
2. `$XDG_CONFIG_HOME/switch-migrator`, default `~/.config/switch-migrator`;
3. `/etc/switch-migrator`, for a server-wide deployment;
4. the installation directory, when it carries a `config.yaml` - the checkout
   or unpacked bundle, which is where `cp config.example.yaml config.yaml`
   has always put it.

The first one holding a `config.yaml` wins, so a per-user config beats the
server's and both beat the install folder. With none of them holding one, the
home is the install folder when the tool runs from a checkout or an unpacked
bundle and the user's config directory otherwise, so the error names the place
the file should be created - and names every place it looked.

* **Reports** go to `<home>/output`, or `$SM_OUTPUT_DIR`. A home that cannot be
  written to (`/etc/switch-migrator` as a normal user) sends them to
  `~/switch-migrator/output`: a run must not fail on the directory it was going
  to write its log into.
* **Names resolve to each other.** The config's `inventory:` key already
  resolved against the config file; every path in a profile now does the same
  against `profiles.yaml`, and the bare-`switches.yaml` fallback is the one
  beside the config, not the one in the working directory.
* **A path the user types stays the user's** - relative to their shell, like
  every other command's arguments - with one addition: a relative path that is
  not there is tried in the home directory too (`paths.input_path`), so
  `-i switches.yaml` works from anywhere. Paths the tool WRITES (`-o`,
  `--mac-snapshot`, `--save-snapshot FILE`) are taken exactly as typed: a run
  writes where it was told to.
* **`--where`** prints the resolved paths and every place searched, and reads
  nothing else. It is the answer to "which config is it using?", which is asked
  exactly when nothing else may run.
* The test session sets `$SM_HOME` to a throwaway directory (`tests/conftest.py`),
  so no test can read the developer's own config or write into their home.

*Field Engineer:* the bundle's own folder still works as before - it holds a
`config.yaml`, so it is place 4 and `<home>/output` is the same `output/` as
yesterday. Nothing to move, and `--where` to check.
*Critic:* four places is a search path, not "static". **Accepted:** one fixed
order, printed on demand, with an env variable that short-circuits it. A single
hard-coded directory would be either unwritable (`/etc`) for the config or
unshareable (`~`) for a server-wide deployment.

## D16 — What the feature review changed (2026-11-26)

A review of the whole tool alongside D15. Three findings were real; each one
also settles a rule.

* **A snapshot never overwrites something that is not a snapshot.**
  `switch-migrator collect switches.yaml` wrote the collected state **over the
  inventory file**: `--save-snapshot` takes an optional value, so the verb's
  expansion put it last and the next word on the command line became the file
  name. The expansion now leads with `--save-snapshot` (its value can only be
  swallowed from the end), and `snapshot.check_target()` refuses an existing
  file that is not one of ours - before anything is collected, so a refusal
  costs no session. Replacing an earlier snapshot is still allowed.
* **A `commands:` override is ONE command.** The read-only check looked only at
  the start of the value, so `'show mlt': "show mlt\nreset"` passed and netmiko
  sent both lines to the device. A value holding a newline or `;` is now
  rejected outright. The read-only claim is what lets this tool run in a change
  window; a check that only inspects the first command of a line is not one.
* **A `.csv` is read with whichever separator Excel wrote.** The sheet goes
  through a data centre and comes back as a CSV from somebody's laptop, where
  Excel uses the locale's list separator - a semicolon across most of Europe.
  The reader assumed a comma and reported the result as a header row "missing
  the 'Old switch', 'Old port' column(s)", which sends you looking at the
  columns instead of the file. The separator is now read off the header line
  (comma, semicolon or tab), which quoted data cannot shift.

Reported and not fixed, as judgement calls rather than defects:

* `plan.py` `_apply_pins` accepts a pin to a NEW switch that is not on
  `--new-switch`: the link is planned onto a switch this run knows nothing
  about, with no warning. Fixing it means deciding whether that is a typo or a
  deliberate hand-placement outside the planned pairs.
* The health summary line counts BLOCK/WARN/OK switches; a switch whose verdict
  is UNKNOWN is in neither total.
* `health.py` writes the literal `8` and `10` beside `SHOW_DEGRADED` and
  `SHOW_VLANS`: right today, a lie the day a constant changes.

## D10 — The cabling sheet is the plan file (2026-11-24)

D2 said "a YAML file the Excel sheet round-trips into". Two edit surfaces for one
plan is one too many, and the field already lives in the sheet. So the plan is
rendered **into** the cabling sheet (NEW switch / port / MLT ID / MLT name, plus a
*Plan note*), the human edits the sheet, and `--pins SHEET` reads those edits
back as pins for the next plan. No YAML.

Consequence: a filled NEW column now means *planned*, not *moved*. The sheet
gets a **Done** column; once anyone ticks it, verification and the MAC check
look at ticked rows only and leave planned rows pending. Untouched, the sheet is
read exactly as before.

Other choices made while building it:
* R4 "balance at random" is implemented as **alternating**, not random: the
  same input must give the same plan, or two runs disagree on the floor.
* The rule for an old SMLT across a vIST pair: both old switches must be in the
  run and recognised as peers (IST peer IP, or the IST MLT's LLDP neighbour).
  One leg alone becomes a plain port, flagged.
* A one-link MLT becomes a plain port, flagged.
* The layout has no default (`plan.ports` / `plan.uplinks` must be given): a
  wrong guess plans servers onto uplink ports.

*Software Engineer:* D7's PortState split (facts / derived / plan) did **not**
happen: the plan lives in its own model (`MigrationPlan`), which was the part
that mattered, and PortState is unchanged. **Recorded:** the split stays on the
list for when the config renderer (phase 3) needs immutable facts.
*Field Engineer:* R6 (downstream switches) is still unanswered; they are
planned like any other device. **Accepted** until someone says otherwise.

## D8 — Frozen

No new work on: console server, profiles (the CLI kind), handover bundle,
run manifest, location split, coverage sheet, progress UI. They keep working
and keep their tests. Unfreezing needs a reason from the field (R20).

## D17 — Review round 3: the night's outputs get their own checks (2026-11-28)

A review of the whole tool against the captures found that the outputs that
matter most on the night - the pasted config and the verification - have the
least evidence behind them. Fixed or built, without a new capture:

* **Verification reads I-SIDs, not only VLAN numbers.** On flex-UNI the old
  native VLAN arrives as `untagged-traffic`, with no VLAN on the port; every
  such port warned. When the new port has all the old port's I-SIDs, the
  services moved.
* **The plan's NEW MLT ID decides.** On a sheet from `--plan`, a blank NEW MLT
  ID is a plain port by decision: `--generate-mlt` no longer regroups it by the
  old MLT id (two generators disagreed), and verification no longer expects it
  in the old MLT.
* **A non-convention I-SID taken from the fabric is marked `[!]`** in the new
  switch config: VLAN ids are local, the fabric is not.
* **Fill-in cells are Text** (Excel made a typed `1/7` the 7th of January), and
  a port that is already a date is a row problem, not a garbage port.
* `switch-migrator anonymize SRC DST` - same-length, consistent anonymisation,
  so captures can leave work (the capture requests have waited on that).
* `--preflight` (before the paste: does the file fit the switch) and
  `--check-config` (after: did every statement take).
* `--changes-since SNAPSHOT` - what changed on the old switches since the plan.

Waiting on captures, listed in `docs/CAPTURE-REQUESTS.md`: where flex-UNI MACs
are learned (`show i-sid mac-address-entry`), the LACP member-port syntax,
`auto-sense` on a fresh switch, what `q` does at a prompt (all lab), and ERS
LACP / SMLT / SLT / IST (work). *Critic:* three new flags on a tool D8 calls
big enough. **Accepted:** they are the checks D3 and D10 assumed someone would
do by hand on the night, and none of them adds a report people fill in.

## D18 — The first lab paste rewrote the generator (2026-11-28)

The generated config was pasted on a factory-default 5520 (9.4, GNS3). Seven
lines were refused; all seven were generator bugs, and `--check-config` on the
switch's config afterwards reports exactly those seven
(`tests/fixtures/voss_94_lab3`, now pinned by tests):

* auto-sense is on for every port of a factory-default box, and an MLT member
  is refused while it is → `no auto-sense enable` on every port of the file,
  before anything else;
* `encapsulation dot1q` inside `interface mlt` is invalid → `mlt N
  encapsulation dot1q`, as the switch prints it;
* c-vid and untagged-traffic of one I-SID on one port are refused, with every
  other port of the same line → c-vid only plus a PROBLEM, one port per line;
* LACP members join from the port side (`lacp key N aggregation enable`,
  `lacp enable`), accepted by the switch → no `mlt N member` for LACP MLTs.

Also from the lab: 9.x cuts a long VLAN NAME with `~` and lets HOST_NAME spill
(both parsers pinned to the captures); a switch prints nothing for an
admin-down port or auto-sense off (`--check-config` reads absence as such);
`q` at a 9.4 prompt is an error, so it is now sent only while paging is not
known to be off. `--preflight` reads the auto-sense table on new switches.

Still open for the lab (round 2 in docs/CAPTURE-REQUESTS.md): where flex-UNI
MACs are learned, the second paste, whether `show vlan basic` keeps long names.

**Round 2, same day:** the regenerated config pasted on a fresh node without a
single refused line; every statement was stored except `mlt N encapsulation
dot1q` on the LACP MLT, accepted but not stored while it has no members (still
[UNVERIFIED], round 3 gives it an LACP partner). `show vlan basic` cuts a VLAN
name at 15 + `~`, so a cut name is completed from the running-config. The
flex-UNI MAC question is still open: on that node auto-sense was off on every
port and no fabric formed; round 3 builds it by hand.

**Round 3, same day:** every new node starts with auto-sense on all ports, and
auto-sense builds the fabric by itself (an automatic NNI MLT); turning it off on
that port cut the fabric. `--preflight` now refuses a port that belongs to an
MLT the file does not create. LACP is off globally on a fresh node, so an LACP
MLT stays down: `--preflight` refuses LACP MLTs while global `lacp enable` is
missing, and the generated header names it - the file does not set it, global
config stays out of the three blocks (D3). An LACP MLT's tagging must be set
before LACP runs and is not printed in its config: tagged LACP members get
`encapsulation dot1q` first, and `--check-config` takes the MLT line as set.
The lab builds in fabric-engine-parser/tools/lab had all three answers; round 4
follows them.

**User, same day:** the DC does not use auto-sense - it runs during ZTP only and
is switched off by hand right after. So the lab's auto-sense effects are lab
effects: the generated `no auto-sense enable` lines stay as a safety net (one
block per run of ports; silently accepted where it is off, and a port left in
auto-sense would refuse to become an MLT member), and lab fabrics are built by
hand like production, not by auto-sense.

## D19 — The new switch config sets `lacp enable` (2026-11-28)

**Amends D3** (three blocks, no global config). User decision: a file with LACP
MLTs ends its port part with `lacp enable` in global config. A fresh 9.4 switch
has LACP off and no port runs LACP without it (lab round 3); naming it in the
header was one more thing to forget at 3 a.m. It is the only global line, and
only when the file needs it. `--preflight` still refuses a hand-written file
with LACP MLTs on a switch where LACP is off. An LACP SMLT's `lacp
smlt-sys-id` stays out: it is vIST pair setup (R10), named in the header.

The 9.4 lab6 build (fabric-engine-parser fixtures; `show mlt` in
tests/fixtures/voss_94) had LACP MLTs up with their members and no `mlt N
member` line: members joining from the port side is verified, and no longer
[UNVERIFIED]. Still unverified: flex-UNI c-vids on an LACP MLT that is up.

## D20 — Working session on branch review-round-4 (2026-11-28)

User decisions this session: ERS aggregation built **doc-derived** now and
corrected when B1 arrives; the generated config sets global `lacp enable`
(D19); the new checks go into the **menu**; work lands as commits on a branch.

Built:
* **I-SID FDB** read with the MAC tables (flex-UNI MACs are only there), so
  verification finds a server's MAC on a flex-UNI port; MLT services from `show
  i-sid` (`c2200:401-402`), so an MLT member port is verified by its MLT's
  I-SIDs. The MAC check (`migration_check`) still reads only the VLAN FDB -
  docs/FOLLOW-UPS.md #1 has the proposal, which waits on lab R4-1.
* **ERS IST / SMLT / SLT / LACP** from the running-config; the plan pairs SMLT
  legs by SMLT id and keeps LACP bundles together (`tests/fixtures/ers_doc_pair`).
* **Menu** `k` (preflight / check-config), `d` (changes since plan), `a`
  (anonymise); new-switch targets take the inventory's entry when it has one.
* **docs/**: MIGRATION-NIGHT.md (one window, in order), FOLLOW-UPS.md, an index.

Fixed - each a real wrong value or a silent loss, each with a test:
* ERS stack ranges `1/25-26` lost every port but the first.
* A VOSS trunk's default VLAN was read as untagged (it is tagged unless
  `untag-port-default-vlan`), so a VOSS->FE move put it on untagged-traffic.
* Every down ERS port was UNCERTAIN (no date on ERS), so the plan placed every
  dead port of a stack - consolidation defeated. Now LIKELY UNUSED unless a
  name or LLDP neighbour points to a device.
* The per-port FDB fallback ran on every empty table - up to 48 extra commands
  per verification of a flex-UNI leaf.
* A collection that stopped part-way dropped everything it had read.
* A pin to a switch outside --new-switch was covered by no config file, silently.
* Verbs failed after options (`-c x.yaml verify sheet`).
* Smaller: carried-over MLT ids no VOSS switch takes, non-convention warnings
  with no convention configured, health counts, handover blurbs, README counts.

Behaviour changes to confirm: the ERS unknown-age rule above (it changes what
the plan places - R7 is kept, the definition of 'uncertain' is narrower), and
the VOSS default-VLAN reading (from the VOSS CLI reference; no capture shows
`untag-port-default-vlan` either way).

Confirmed 2026-11-28: the ERS unknown-age rule (user: "is okay"). The VOSS
default-VLAN reading was confirmed by lab R5-2 (2026-11-29): a dot1q trunk
sent its default VLAN tagged, and untagged only after
`untag-port-default-vlan enable`.

Lab round 4 (2026-11-29): the generated LACP flex-UNI MLT with a c-vid came up
(its [UNVERIFIED] header line is gone). A port without `encapsulation dot1q`
is now always read as untagged: 9.4 prints no `default-vlan-id` for an access
port, so the old "unknown" was wrong for every such port.

## D21 — Two tabs: Cabling for the installer, Engineering for the engineer (2026-11-28)

Carries out D6's two sheets inside the workbook.

The user, after seeing a realistic example: the Cabling tab carried 31 columns,
but it is the paper the installer takes to the rack. *(user)* The installer
needs the ID, the end device, rack / switch / port old and new, and a note;
everything else is the engineer's. The engineer's table must look as much like
the installer's as possible, so both talk about the same row.

* **Cabling** (sheet schema 5): Port ID, End device, Rack (old), Old switch,
  Old port, Rack (new), NEW switch, NEW port, Done, Notes. Done stays *(user)*:
  a mid-window verification needs it. Notes is pre-filled where the installer
  must know something (stays / looks unused / check the cable).
* **Engineering**: the same rows, same order, same Port IDs, starting with the
  same ten columns - then usage, neighbour, port name, NEW MLT ID / name /
  VLAN, plan note, VLAN → I-SID, MLT, LACP, MACs, media, transceiver, evidence.
* **One place to write.** In Excel, Engineering's ten installer columns are
  `INDEX/MATCH` lookups into Cabling by Port ID, not copies: they cannot drift,
  and sorting either tab keeps rows together. The read-back joins the tabs by
  Port ID and takes the installer's fields from Cabling only; a CSV export
  pairs `cabling*.csv` with `engineering*.csv`. Older one-tab sheets still read.
* **Faceplate order**, not in-use first: the installer walks the switch. Ports
  that stay (uplink, vIST) or look unused keep their place, shaded, with a note.
* A VLAN without a resolved I-SID shades its Engineering row (a decision to
  make before the window).

**Naming** *(user, company standard)*: ports are not named, except uplinks and
(v)ISTs - which ZTP sets up, so the generated configs name no port - and except
on a **management switch** (`management_switches:` name globs in config.yaml),
where ports carry the device's name. MLTs are named by `plan.mlt_name`, never
after the device: `--generate-mlt` and the new-switch configs no longer carry
the old MLT's name over.

*Critic:* the formulas are only computed when Excel (or LibreOffice) opens the
file; a workbook nobody opened shows them uncomputed to a script. **Accepted:**
the read-back never needs them - it takes those fields from Cabling.
*Field Engineer:* the rack sheet (D6) now overlaps the Cabling tab.
**Open:** keep it as the print view, or drop it - the user's call.

## D22 — The workbook cut to what a migration uses; the plan keeps A/B sides (2026-11-28)

*(user)* The Cabling tab is the paper the installer carries: it must print on
A4 landscape with every column. And: are all the Engineering columns needed?
Decide, be honest about what a migration needs.

**Printing.** Cabling prints on A4 landscape at full size: the ten columns have
fixed widths that add up to 274 mm of the 277 mm a page with 1 cm margins
holds (`excel.printed_width_mm`; a test fails if a column added later pushes it
over). Header row on every page, one page per old switch, rows at least 24 pt
(room for a handwritten rack or port), file / tab / date / page x of y on every
page. The workbook opens on Cabling.

**Engineering: 34 columns -> 21.** Kept: what verification, `--generate-mlt`,
`--pins` and a human deciding something read. Cut:
* Untagged VLAN, Tagging, Port VLANs, Port I-SIDs, MLT VLANs, MLT I-SIDs, MLT
  VLAN → I-SID - one fact said seven times. **VLAN → I-SID** stays and carries
  VLAN, I-SID and tagging (`695->2500695 (u)`); it shows what the new config
  gives the link (an MLT member: the MLT's services), and the reader parses it
  back.
* **NEW VLAN** - only verification read it; the config generator ignored it.
  Changing it gave a config and a verification that disagreed. A VLAN change
  is an I-SID decision (`isid_conventions.explicit`), not a cell.
* NEW MLT name, old MLT name - the standard names MLTs by port (D21).
* Port name - it is in End device. VLAN source - an empty cell says
  "(nothing read)" itself. Transceiver - merged into Media.

**Tabs cut.** *Port Info* - every port is on Engineering now (usage runs with
the MAC tables, which the sheets need). *Not moved* - those rows are on Cabling,
shaded, with the reason; a link that did not fit is an error line in *Plan
notes*. The audit tabs stay: they are the audit, not the sheet.

**Rack sheet removed** (`--rack-sheet`, menu `r`). The printable Cabling tab
is the rack paper, and two print versions of one link are two places to write
it down. Supersedes the rack-sheet half of D6.

**Planner** (findings of the realistic example, 2026-11-28):
* Single-homed links keep their **side**: from the first switch of an old vIST
  pair to the first new peer, the second to the second. Both firewalls of an HA
  pair had been planned onto one new switch, because single-homed links were
  balanced by count. A stack has no A/B side; there only a device whose name is
  on two units keeps one (odd units first), the rest is balanced. A full side
  spills over, flagged.
* The **teaming hint** needs both sides of the old pair (or two units) and the
  same VLANs: a firewall's data port and its management port on the OOB stack
  had been offered as one teamed server.
* **Modules**: a fibre or DAC link that moves says on Cabling what its new port
  needs (the module the old port held); the *Plan* tab totals them per new
  switch - the list to pack. Copper says nothing.

*Critic:* the plan still does not know which new ports are SFP+ and which RJ45.
**Open, for the user:** do the new switches mix media? If yes, `plan:` needs the
port ranges per media, and placement has to respect them. *Answered yes: D23.*

## D23 — The plan knows which new ports are RJ45 and which SFP (2026-11-29)

The user: the new switches mix media, so the tool has to tell them apart.

* **`plan.media`** maps port ranges to a cage: `{rj45: 1-24, sfp: 25-52}`.
  Two kinds only. An SFP cage of any speed (SFP, SFP+, SFP28) is `sfp`: what
  the planner has to get right is whether the cable goes in, not the speed.
  When it is given, **every access port must be listed** - no default, for the
  same reason `ports`/`uplinks` have none. Left out: every port takes anything,
  as before.
* **The cable a link needs** is read from the old port: the optic the switch
  read, else the media type. Copper (`1000BaseTX`, `10GbTX`, a 1000BASE-T SFP
  module) → RJ45; fibre and DAC → SFP; an empty cage (`40GbNone`) or nothing
  → unknown.
* **Placement** only uses ports that take the cable: dual-homed from the
  lowest matching port up, single-homed from the highest matching port down -
  the same rules inside each media block. An MLT needs the right cage at
  every member's position on both peers.
* **Unknown is planned as copper**, and said **once** in Plan notes, not on
  every row: ERS reports no media at all, so on an ERS run it is every link.
  Most access links are copper; a fibre one is plain to see at the rack.
  *Critic:* this is a guess. Refusing to plan unknown links would make
  `--plan` useless on ERS; a per-row warning would be noise on every row.
* **No automatic copper-into-SFP fallback.** When RJ45 runs out the link is
  *no room*, and the reason says a free SFP port with a 1000BASE-T module
  would take it - a pin in the sheet. It costs a module and caps the link at
  1G; that is the engineer's choice, not the planner's.
* A **pin** onto the wrong cage is kept as written and reported as a problem.
* **Modules** follow the new port: a link on a new RJ45 port needs none (the
  old copper SFP stays behind). The Plan tab gets **Free by media** per switch.

*Not done:* the old ERS port's media. Which ERS command lists its SFP modules
was not checked, no capture of one is in the fixtures, and commands are only
added from real output. A capture from a lab ERS would close the guess.
*Superseded in part by D24* (copper SFPs, ERS modules).

## D24 — The module belongs to the end device; a pack list; ERS gbic-info (2026-11-29)

The user: "the module is bound to the end device. If the end device was SFP+
(10 gig fibre) before, it's 10 gig fibre again after. Maybe some manual
changes." The installer needs "which and how many SFPs" on the cabling sheet.
And: is there no ERS command for the pluggables - and do old ERS not take
modules?

* **The module goes with the device.** A link that sat in a module gets an SFP
  port and the same module - a copper SFP included (D23 had sent those to
  RJ45). A fixed copper port goes to RJ45. VOSS: the optic it read, else a
  media type that is a module (`10GbSR`, `Gbic1000BaseT`, `10GbTwinax`). The
  manual changes stay manual: a copper SFP's device pinned onto RJ45 is not a
  problem, and needs no module there.
* **Modules to bring** under the Cabling rows, on a page of its own: count,
  module, new switch, Packed, Port IDs (as ranges), a total per module. The
  installer packs from the same paper they patch from. Unknown media is a
  line of its own, never left out. *Critic:* the module names are what the
  switches print, so one optic can show as two lines (`10GBASE-SR SFP+
  (Extreme 10301)` and `10GbSR` where the optic was not read) - the part
  number is what is bought, and only the read one has it.
* **ERS: `show interfaces gbic-info`** (documented: `show interfaces
  [<portlist>] gbic-info`, "display GBIC details"). Old ERS take modules:
  the 5952GTS of the fixtures has four SFP+ cages, 4850GTS shared SFP ports,
  5632FD is all SFP+. A port it lists with a module is a module; once the
  output named any port, every port it does not list is fixed copper
  (`RJ45 (no module)`). If nothing could be read, nothing is guessed: the
  links stay unknown and the plan says so (D23).
  *Critic:* the parser is **doc-derived** - field labels from an Avaya KB
  example of an ES 470, values made up (`tests/fixtures/ers_doc_gbic`).
  Colons, the empty-cage line and stack numbering are guesses; request B3.
  If the real output has another shape, it reads as nothing - unknown, as
  before - rather than as something wrong.

## D25 — Review round 5: the night's two unanswered questions (2026-11-29)

A whole-tool audit against the four goals in `ROSTER.md`, with the user's
answers to R19 and R20 in hand: **English on the Cabling tab** (R19 — closed,
no second language), and the tool has carried **one migration, as a test and
not the main focus of it**, and has not been used since because of small things
now mostly fixed, with real migrations coming up (R20). So nothing is frozen on
the strength of field use yet, and what matters is the next window.

The audit found little: D11/D12/D22 had already taken the code to the bar, and
`pytest && ruff check . && mypy` were clean before it started. Four real
findings, each with a test that fails on the code before it:

* **A typo'd NEW port crashed the planner.** `_apply_pins` never bounded the
  pinned port number. On a `plan.media` layout a hand-typed `1/0` raised
  `KeyError: 0` and lost the whole plan; on a plain layout it was *silently*
  booked as a planned port, and a pin on another slot (`2/5` on a one-box
  5520) was accepted with no flag and no accounting at all. Same class as the
  pin bug D16 found and D20 fixed: a cell a human typed, swallowed instead of
  named. `_check_pin` now keeps it as written - it may be a deliberate
  placement on hardware this run was not told about - flags the row, lists it
  in Plan notes, and does **not** book it against the pair's free ports.
* **A pin onto an uplink port reported one free port too few.** It was counted
  in `fill.pinned`, which is subtracted from the access-port budget it is not
  part of. The port is still marked used, so a second pin onto it is still
  caught as planned twice.
* **`anonymize` left a letter outside ASCII standing.** `ch.isalpha() and
  ch.isascii()` fell through to the branch that keeps the character, so
  `Büro-Switch-Köln` came out with its umlauts - a distinguishing mark of the
  real name, in the one tool whose whole job is removing them. A non-ASCII
  letter now becomes an ASCII one, still one character for one, so a
  column-aligned table keeps its widths.
* `health.check` carried a `cfg` parameter it never used. Gone.

Also: `asd` in the repository root (*user:* a copy-paste file of his) deleted,
the stale test count in `ROSTER.md` corrected, and the menu's option 5 hint now
says what it actually produces - it listed the two sheets and the commands file
but not the plan or the new-switch configs, which are its largest outputs.

### Built: the two questions a night asks that the tool could not answer

Both are **critical product gaps that need no capture**, which is why they were
built now; the two that outrank them (the AixBOMS importer and a real ERS
capture) are blocked on files from the user's side and were left alone - a
doc-derived AixBOMS importer would be built on a verbal description of its
columns, which is weaker evidence than the vendor KBs D24's parsers rest on.

* **`--verify-watch` (menu `v`)** — "run it again in a few minutes" was in
  `verify.py`'s own docstring and in the night guide, and it was the engineer's
  job to remember. The verification now re-runs itself every interval, reading
  only the new switches, and stops on *every link passed*, *the number not
  passing stopped falling* (`stable` rounds - a FAIL does not heal by itself,
  so a round of nothing but failures lands here and leaves the list to act on)
  or the round limit. Rounds 2..N take no `--save-raw` capture and read no DvR
  controller, and the **last** round is what the reports, the snapshot and the
  exit code come from. Ctrl-C ends the watch, not the run, as `--mac-watch`
  does. Paced by its own `verify_watch:` section (60 s / 10 / 2): a link and
  its LLDP neighbour come back in under a minute, a MAC table ages out over
  five, so sharing `mac_check:` would have been wrong for both.
  The loop is `workflow/recheck.py` and is **not** `migration_check.watch`
  generalised: that one is typed to a `Comparison` and carries its own decision
  record (0011), and widening it for one caller would rewrite moved code -
  D14's reason for leaving `migration_check`'s own ruff ignores alone.
  *Known limit, said in the README:* `--manifest` records the first read's
  commands only. A later round sends the same `show` commands to the same
  switches, so the manifest is still a true list of WHAT was sent, not of how
  many times.
* **`switch-migrator status` / `--status` (menu `w`)** — a window runs over
  hours or days with a different person awake for each step, and "which of
  these has already run here?" had no answer but `ls`. `window.py` reads what
  the tool itself wrote: a snapshot's own meta, a workbook's hidden stamp sheet
  and its **tab names** (a run with a Preflight tab preflighted - the names are
  the tool's, not a guess), the Cabling tab's **Done** column (how far the
  re-patching got), `config/new/*.cfg`, the mac-check folders, the handover
  bundles. A `--csv --no-excel` export reads the same way, through the slug
  `write_csv` gives each tab. No device, no credentials, no config - it is
  asked exactly when something else is broken.

*Critic:* D8 froze new features and D17 was already told the tool is big enough
- two more flags and a menu key. **Accepted as the trade:** neither adds a
report anybody fills in, and both only re-read or re-read-back what the tool
already produces. `status` in particular adds no state and no file format: it
is the output folder, read.
*Critic, second:* `status` reports absence as "nothing here from this step",
which is not the same as "this step did not run". **Accepted and said on the
page**: the summary names the limit in its own header line, because a status
that claimed a hand-run step was outstanding would be worse than none.
*Field Engineer:* `--verify-watch` is the flag he would have asked for; `status`
is the one he would not have thought to.

**Open, and the user's to close:** an **AixBOMS export of one switch** (C5/R13)
is still the single most valuable thing missing - goal 4 of the four in
`ROSTER.md` ("hosts the switch cannot see") is the only one not delivered, and
it is designed and waiting. A **production ERS capture** (C3) is the other:
PLAN.md's own "done when" for phase 1 is unmet, ERS is the main source
platform, and `ers_config` and the `gbic-info` parser are both doc-derived.

**Checks:** 720 tests pass, `ruff check .` and `mypy` clean. One failure is
expected until the two new modules are committed: `test_make_bundle.py`'s
shipped-suite test packs only git-tracked files, so an untracked
`workflow/recheck.py` and `window.py` make the unpacked copy fail to import -
which is the test doing its job (`make-bundle.py`: "commit a new one before
building").

## D26 — Two new pairs are filled evenly, and the split follows the racks (2026-11-30)

**Supersedes R8** ("several pairs on `--new-switch` are filled in order").

The deep audit measured what R8 authorised: 40 single-homed links onto two
pairs of 24-port leaves gave **20 / 20 / 0 / 0** — pair 1 at 83%, pair 2 a
spare. `_place_dual` and `_place_single` both walked `_pairs(order)` and
returned on the first pair that fits. R8 was answered when the shape was still
"a move with consolidation", and the reason to add a pair is almost never
"pair 1 is full".

**User decision:** balance it. Four old switches replaced by two new pairs put
half on one pair and half on the other — *and* take the rack into account: if
the new leaves do not sit next to each other, or next to the old member they
replace, balance on the END DEVICE's location, which comes from AixBOMS.

**Built as one rule, because the two wants are one rule.** The attachments are
walked in **locality order** and each pair is handed its **balanced share**:
the groups stay contiguous, so locality is preserved for free, and the shares
are equal, so the pairs fill evenly. Same input, 12/12/12/12 with each old
pair wholly on its own new pair.

* `Link.location` names the locality group. It is filled from the old vIST
  pair (`gx-a/gx-b`), which is free and usually exact — the new leaves
  normally go where the old ones were. The **AixBOMS importer writes through
  this one field** (R13/C5) and the allocator needs no change when it does;
  a location already on a link is never overwritten.
* Balancing only chooses which pair is **offered first**. Everything inside a
  pair is untouched: dual-homed from port 1 up, single-homed from the last
  access port down, A/B sides kept, media-aware. A locality group larger than
  its share still falls through to the other pairs, so **no input that used to
  be placeable becomes unplaceable** — asserted by a test.
* Determinism is unchanged (D2): the share and the order are both computed
  from the input, so a pinned re-plan still reproduces the plan.
* It stands down on an odd number of new switches: the last "pair" is half a
  pair, rotating the name list would re-pair it wrongly, and `make_plan`
  already reports the unpaired switch.
* The split is reported once as a hint naming which old switches landed on
  which new pair — the one planning decision a human most wants to check
  against the floor plan, and the cabling sheet shows it one row at a time.

**Amended 2026-12-04 (R24 answered in full).** "Locality order" now means
what the data centre means by it. The DC is laid out like a table: a rack is
`<room>.<row><position>`, the **letters are the row** of racks and the number
is the position along it (GX runs `ua01` to `ul17`; ZX is two tables, `ua-uf`
01-15 and `ug-ul` 01-17). The engineer's rule, verbatim: *"near each other in
the U* row is more important than the numbers"* — so the row letter sorts
before the number, which is what the old plain string sort already did, and
only because every number in the one export is written with two digits. One
rack typed `ua2` instead of `ua02` and a string sort files it after `ua10`,
splitting the row. `plan._location_key` now compares runs of digits as numbers
and the text between them as text, so the row leads and the position is read
as a number; `port_sort_key` could not be reused, because it keeps only the
digits and `ue05` and `uf05` would sort equal. No name seen so far orders
differently than before. ZX's two tables stay whole and two rooms never
interleave, both for free — the first from row-major order, the second because
the room is the leading component — and both are pinned by tests rather than
left to look right. See R24 in
[OPEN-QUESTIONS.md](OPEN-QUESTIONS.md#r24-how-the-rack-names-work--offered-by-the-engineer-answered-in-full-2026-12-04).

**Still open (R22 part 2):** `allocate` hands ONE `Layout` to every switch on
`--new-switch`, and `PlanSettings` holds one global `ports`/`uplinks`/`media`,
so two different models in one window are planned with the first model's port
count and media map. Per-model layouts change the config schema and the
`--new-ports`/`--new-uplinks` flags, so this waits on the user's answer to
"are all the new switches the same model?".

## D27 — The VOSS parsers move to fabric-weft, one record at a time (2026-11-30)

**User decision:** consider moving the parser code out of this repository into
fabric-weft so other projects can use it; be brutally honest about it.

**The honest answer was "not all of it, and not yet".** `ers_parsers.py` (239
lines) and `ers_config.py` (328) are ERS/BOSS and never move — a Fabric Engine
library that also parses BOSS is a worse product than two honest ones. And the
VOSS half could not move as it stood: `fabric_weft/tables.py` had no tolerance
for a value that overflows its column, which `parsers/common.py:spilled_cells`
has and which the user wrote after being burned by a real 8.x `show i-sid`.
Moving onto the library first would have been a **regression in correctness**.

So: engine first, parsers second.

1. **The table engine** (fabric-weft decision 0018): `Columns` takes optional
   `shapes`, opt-in per table; the whole migration-night path is opted in.
   Porting it found a defect in the ORIGINAL — `spilled_cells` measured the
   next column from its header offset instead of where the line really starts
   it (decision 0012's one-left shift), fixed in both trees.
2. **The two missing parsers** (fabric-weft decision 0019): `show dvr
   interfaces` and `show interfaces gigabitEthernet auto-sense`. Nothing in
   `voss_parsers.py` now reads a table the library cannot.
3. **Consumers, one record at a time.** The log, the order and what each step
   turned up are in [PARSER-MIGRATION.md](PARSER-MIGRATION.md) - in the
   repository since 2026-11-30, because a scratch directory is cleared and the
   order is what makes the next step safe.

**The rule that makes this safe, and it is not optional:** before a consumer is
switched, the local parser and the library's are run over **every capture in
both trees** and the results diffed. The library is never taken on trust. That
rule has already paid for itself once: on the factory auto-sense capture the
local parser found 26 ports and fabric-weft 12, with `complete=True`, because
9.4 prints a blank line after every twelfth row and the new parser was not
using `gaps=True`. `--preflight` would have read the missing ports as
"auto-sense is off here" — the answer that lets a paste go ahead. The golden
file written when that parser was added had pinned the loss as correct.

**Layering unchanged.** `switch_migrator -> migration_check -> fabric_weft`
(migration-check decision 0001) only forbids `migration_check` importing
`switch_migrator`. fabric-weft is already a declared runtime dependency of this
repository, so the collectors calling it directly breaks nothing.

---

## D28. The anonymiser is the gate, so it has to be checkable (2026-11-30)

**Decision.** `anonymize` stops being "best effort, skim it" and becomes a gate
with three properties a person can check: nothing reaches the copy without
going through it, the copy is read back for what was replaced, and what it did
not recognise is written down in a list short enough to read.

**Why now.** The tool's parsers are tested against real output, and the real
output has to leave a building that does not let identities out. Every capture
request in `docs/CAPTURE-REQUESTS.md` depends on this one command being
trustworthy. "Best effort, skim the result before sending it" asked for a review
nobody can perform: a production `show running-config` is four thousand lines.

**What was actually wrong.** Running it over all twelve of this repository's
fixture sets and searching the output for the input found:

1. **The suffix list was a hole.** `TEXT_SUFFIXES` decided what got
   anonymised; everything else was `shutil.copy2`'d into the copy and counted
   as "skipped". Seven of this repo's own lab transcripts (`.md`) went through
   that branch with **19 addresses, 29 MAC addresses and 3 mail addresses
   intact**. An `.xlsx` migration plan - every real name in the window - would
   have gone the same way. The suffix is now not asked at all: a file is read
   as text if it *is* text, and a file that is not text is **not copied** and
   is named instead.
2. **A device name in a FILE name survived.** The folder `gx-11-s72-p1/` was
   renamed and the file `gx-11-s72-p1_show_mlt.txt` inside it was not, because
   the name was looked for with a `\w` boundary and `_` is a word character.
   That is the normal way a capture saved by hand is named, and it is how this
   repository's own lab fixtures are named. Letters and digits now bound a
   name; `-`, `_` and `.` are separators.
3. **One value had two answers.** `9.4.0.0` was kept under
   `# software version :` and rewritten as an address in a sentence, in the
   same run. The version/address decision is now taken once per value for the
   whole run and reported in the review list.
4. **The IS-IS system id was not a MAC.** SPBM log lines print
   `0c03.5436.0084.00`; the trailing selector byte put the whole thing outside
   the MAC pattern, so every one came through. Serials were looked for only at
   the start of a line, where `CardSerial#` and `Vendor Serial` never are.
   IPv6 addresses and mail addresses were not handled at all.

**The read-back is the part that changes the tool's character.** Every value
replaced anywhere is looked for **where it came from**: the same value, on the
same line, unchanged. A survivor is a leak, reported with file and line, and
the run exits non-zero with `DO NOT SEND`. Free text that was *masked* is
checked too but only softly, onto the review list: a sys-location of `site` is
an ordinary word, and the same letters in a VLAN name are nobody's address.

**Correction (2026-11-30, same day): the check then found a real leak, and I
had called the risk measured.** I reported "132 runs with random keys over all
eleven capture sets report nothing". That was a sample, and the event it was
looking for happens about once in 130 runs - the next sweep hit it.

The leak: a port named `to-core-01` and the switch `core-01` are both learned
names. Names are matched longest-first, so `to-core-01` is substituted as a
unit - and `core` is a KEEP_WORD, so only `t`, `o` and the two digits change.
When the digits landed on themselves, which is one key in a hundred, the output
read `mz-core-01` and the real switch name was in the copy, in plain sight, on
the line it came from. The read-back caught it exactly as designed; what was
wrong was my confidence in a sample.

**The fix is a rule, not a patch: a replaced character is never the one it
replaced.** `_unlike` picks from the alphabet minus the original, for every
letter, digit, IPv4 octet and MAC hex digit. A name with at least one
non-kept character therefore always changes, so a shorter learned name cannot
survive inside a longer one; no octet of a real address is left standing; and
the host half of a MAC differs in every digit. The cost is one value in ten,
or one letter in twenty-six. Measured after: the embedded name survives in
**0 of 2000** keys, and **1500** random-key runs over the capture set that
failed report nothing.

It is pinned by tests that loop over 200 keys rather than using the suite's
fixed one - the MAC test passed with the fix reverted when it used a single
key, which is a test that pins nothing.

**Position is what makes the check mean anything, and the first version of it
did not have that.** It asked "is this original anywhere in the output", which
also finds the case where a random substitute happens to spell some other
original - and then says `DO NOT SEND` about a folder that is fine. The key is
random unless `--key-file` is given, so this is not a theoretical worry: the
test suite went flaky at roughly one run in three on the ERS capture set, which
is how it was found. A signal that cries wolf is worse than no signal, because
it is the signal that is supposed to stop a folder going out. Positional now,
and 132 runs with random keys over all eleven capture sets report nothing.

**A `.json` file needed its own learner.** A snapshot says what a name is with
a key (`"sysname": "..."`), not with a label, so not one of the line patterns
saw it: a `--save-snapshot` file came out of the anonymiser with every switch
name, port name, VLAN name and LLDP neighbour intact, under a summary that said
it had been anonymised. Names are now read by key, with the keys that hold this
tool's own labels (`sources[].name` is `sys-info`) excluded - and the review
list skips its quoted-free-text detector inside JSON, where every key and value
is quoted and it reported 489 findings for one snapshot.

**A learned name can be a keyword.** `end#node b`, a stray line in a pasted
transcript, taught one run that `end` was a device name - and `end` is a line of
every ERS config. Bare CLI words are now harmless by definition, next to the
vendor defaults that already were.

**Two flags exist because the person running it knows things the captures do
not say.** `--replace WORD` takes their company, site code or customer with the
length and keyword guards off. `--key-file FILE` reuses one mapping key, so the
configs sent in one week and the show output sent in the next agree about which
switch is which - without it each run picks a random key and the two folders
cannot be matched at all. The key file maps the copy back, so it is as
sensitive as the captures and stays behind.

**What is unchanged, and is the reason for all the shape-keeping:** every
replaced value keeps its length, so column-positioned tables still parse. Four
capture sets - including the production one - were parsed before and after and
compared on ports, VLANs, MLTs, uplinks, bindings, usage, MACs and media:
identical on all eight, for all four.

**Still best effort for prose,** and said plainly in the README rather than
implied: a banner that names a customer in a sentence is a sentence. The review
list is what makes that visible and `--replace` is how it gets answered.

---

## D29. The bundle refuses to ship a package with a module missing (2026-11-30)

**Decision.** `tools/make-bundle.py` checks, before it writes anything, that
every `.py` file inside a shipped package is actually being shipped, and
refuses the build by name if one is not.

**Why it is not covered by what was already there.** A bundle is built from
git, so a module that exists only on disk is left out - and the builder already
printed one line per untracked file. What it did not do was distinguish "a doc
I have not committed" from "a module the package imports". The second is fatal:
the unpacked copy cannot import `switch_migrator` at all.

**And the shipped test suite cannot catch it.** This was the part worth
writing down. `test_the_shipped_suite_passes_from_an_unpacked_copy` runs
`pytest` inside the unpacked folder with `PYTHONPATH` pointing at it, which
looks airtight. It is not: `pip install -e` puts a finder on `sys.meta_path`,
and `sys.meta_path` is consulted **before** `sys.path`. Measured with
`switch_migrator/identifiers.py` untracked - `switch_migrator.__init__` loaded
from the unpacked folder, `switch_migrator.identifiers` loaded from the
developer's working tree, 692 tests passed. The same folder on the work server,
where no checkout exists, is an `ImportError` on the first command.

So the check is on the files, not on the imports: imports are exactly what the
machine doing the checking is lying about.

**What it says.** The refusal names each file and the fix - `git add` them,
which is enough, since the bundle is built from the index and a commit is not
needed. The six bundle tests that need a complete bundle **skip** with that
same text rather than failing, because the tree being mid-change is not a
regression and six red tests would bury the one sentence that matters.

**What it would have shipped today, caught:** `switch_migrator/identifiers.py`
(D28) and fabric-weft's `src/fabric_weft/parsers/dvr.py` (decision 0019). Both
are imported unconditionally by their packages, so the bundle would have been a
730 KB file that cannot start.

**Both suites ship, not just ours (same day).** The bundle used to carry
fabric-weft as package source only - `pyproject.toml`, `README.md`, `src/`.
That was right while the library was something the MAC check happened to read
with; it is not right since D27, where the collectors call it directly on the
migration-night path (`show i-sid`, `show vlan i-sid`, `show lldp neighbor
summary`, auto-sense, DvR). A server with no way to run `pytest` on the parser
has no way to find out that the parser is the thing that is wrong.

So the vendored part now carries its suite and the five capture sets that suite
needs (`WEFT_CAPTURES` here, `BUNDLED_CAPTURES` there, pinned against each
other by a test). Cost: 383 files instead of 202, 840 KB instead of 731 KB.
Its own `test_make_bundle.py` is the one thing left out - a vendored copy is a
library, not a buildable checkout, its `tools/` is not there, and those tests
produced five collection errors in the very command that is supposed to prove
the install.

The two suites are two runs, because this package's pyproject points pytest at
`tests/` and the library has a pyproject of its own. The bundle prints both:

    Prove:   cd <target> && .venv/bin/python -m pytest -q
    Prove:   cd <target> && .venv/bin/python -m pytest -q vendor/fabric-weft/tests

**Third-party packages are deliberately NOT in the bundle.** The work server
reaches a PyPI mirror, so the first pip step is fine as it stands; vendoring the
19 pinned wheels would be 11 MB for a 0.84 MB file. The bundle carries
everything we wrote and nothing we did not.


**`show mlt` as well, once February item F6 landed (2026-11-30).** It was the
one record listed as blocked, and the block was real: the library guessed the
channel count of a breakout range unconditionally, so moving the MLT reader
would have put invented members on the one path that decides whether a
re-patched link came back. F6 fixed that (fabric-weft 0020), and the move then
found two more defects - one in the library (0022: 9.4 prints the `show mlt`
data-path table with a blank line inside its header, so the whole table went
missing, and with it the only member-liveness signal there is on a box that
answers no `show interfaces` variant) and one in this repository's anonymiser
(it was learning a name made of two columns and rewriting a TYPE column with
it). Seven of the eleven VOSS parsers have now moved; `voss_parsers.py` is 557
lines, from 893.

**The compare rule gained a fifth step, from a mistake of mine.** The first
`_read_mlts` dropped `is_ist`, and the comparison did not catch it because I
wrote the field list by hand. The rule now says: diff **every** field of the
record the consumer builds, read off the dataclass. All 36 `show mlt` captures
agree on every field of `MltState`.
---

## D30. One `Layout` for a window, because preflight catches the exception (2026-11-30)

**Decision.** `allocate` keeps handing one `Layout` to every switch on
`--new-switch`, and `PlanSettings` keeps one global `ports`/`uplinks`/`media`.
Per-model layouts are not built.

**Why.** R22 part 2, answered by the user: the new switches of a window are the
same model, "mostly" - the chance of a mixed window exists and has not
happened, and every window currently being planned is single-model. Per-model
layouts change the `plan:` schema and two flags, for a case that is not on the
calendar.

**Why that is safe rather than merely cheap.** A mixed window cannot pass
silently in the direction that matters. `--preflight` reads each new switch and
reports every planned port the switch does not have as an ERROR naming the
port - "does not exist on this switch - another model, or the wrong switch?" -
and that runs in **prep**, before a single line is pasted (D31). So a second
model with fewer ports is caught by name, on the right day, by a check that
already exists for a different reason.

The other direction - a second model with MORE ports - is not caught, because
every planned port exists on it. The plan then under-uses that switch. That
costs ports, not a window, and the Plan tab's per-switch fill shows it.

**What would change this.** A window where the models differ, planned ahead
rather than discovered. Then the `plan:` schema takes a layout per new switch
(or per pair) and `--new-ports`/`--new-uplinks` become per-switch, and this
decision gets a successor.

---

## D31. Configuring the new switch is prep, not window work (2026-11-30)

**The correction, from the person who runs the windows:** *"I don't configure
the new switch during the migration night. That's prep work. I want everything
ready that can be ready. Migration night should only be shut / no shut and
eventually troubleshooting if something doesn't work and maybe then changing
some parameters, but the rest is prep work definitely."*

**What was wrong.** Only the documentation, which is the part a person reads at
03:00. `docs/MIGRATION-NIGHT.md` numbered the steps 1-7 in one list and put
"Paste, then check the paste" at step 5 - *after* "Window opens" at step 3. The
tool's own model was already right: `window.py` orders the steps
`collect, plan, preflight, paste, window, verify, handover`, with the paste
before the window.

**Now.** The document has two phases with a heading each:

| Prep — days before the window | The window |
|---|---|
| 1. Collect, plan, baseline | 5. Window opens: what changed, what is already broken? |
| 2. New switches racked: does the config fit? (`--preflight`) | 6. Re-patch, tick Done, verify |
| 3. Paste the new switch's configuration, and check it | 7. Hand over |
| 4. Print the Cabling tab | |

and the window's own description says what it is: cables, `shut` / `no shut`,
and the checks that say whether what moved came back - plus, when a link does
not come up, a parameter changed by hand.

**The consequence for the tool, stated so it is not forgotten:** a parameter
changed by hand in the window is a parameter the next window's prep should
carry. Nothing records that today. The verification run's handover bundles what
the run wrote, not what somebody typed into a switch at 02:30, and
`--check-config` after the fact would report it as EXTRA - "something on the
switch the file didn't ask for" - with no way to say "and it should be in the
file next time". That is a gap worth a feature, not a doc fix.

**And the other half of the same message, which is a feature:** *"sometimes we
move stuff from old switches to new switches, but the new switches are already
running and have shit plugged in already."* The planner assumes a new switch
fresh from ZTP and fills it from port 1 up. `--preflight` already WARNS about
it per port ("already up, neighbour X - something is plugged in"; "already
carries I-SID(s) ..."), so the detection exists - but it arrives after the
sheet is printed, and the fix is a human re-planning with `--pins`. Open; the
shape of it is in OPEN-QUESTIONS R23.

---

## D32. A new switch may already be in service, and the plan keeps off its ports (2026-11-30)

**The requirement, from the person who runs the windows:** *"sometimes we move
stuff from old switches to new switches, but the new switches are already
running and have shit plugged in already."* (R23)

**What was wrong.** The planner's model was one new switch fresh from ZTP:
every access port empty, dual-homed filled from port 1 up, single-homed from
the last access port down. On a switch that is already running, the sheet sends
an installer to a port with a cable already in it. `--preflight` already warned
about exactly that, per port - *"already up, neighbour X - something is plugged
in"*, *"already carries I-SID(s) ..."* - but it runs after the sheet is
printed, and the only fix then is a human re-planning with `--pins`.

**Decision.** `plan.Placement.in_use` is `{new switch: ports that already have
a device on them}`. `_Switch` seeds those port numbers into its "not
available" set, which is all it takes: every placement rule already asks that
set, so a dual-homed run that needs the same free port number on both peers
steps over an occupied port on either of them, and a single-homed link walking
down from the top does the same. `SwitchFill.occupied` counts them, so the Plan
tab's Free column is right.

**It is optional, and that is the point.** The user: *"It should be able to read
them. But the plan step needs to work without connection to the new switch."*
So:

* `--read-new-switch` reads the named new switches and fills `in_use`;
* without it, `in_use` is empty and the behaviour is exactly what it was;
* a switch that cannot be read is named on the console **and** in the plan's
  own hints - *"check: leaf-b was not read, so a device already plugged into it
  is not known here"* - because silence about a switch nobody read would
  otherwise be indistinguishable from "that switch is empty";
* reading is read-only, isolated per switch (`collect_one_switch`), and a
  failure costs the plan nothing.

**One rule for what counts as in use.** `usage.ports_in_use` - a connected
port (`usage.is_connected`), a port already carrying an I-SID, or a port
auto-sense is holding. Those are the signals `--preflight` already warns on, so
the plan and the preflight cannot disagree about which ports are taken. It
lives in `usage.py` next to `is_connected` for the same reason that one does:
two copies of this rule is the one disagreement a migration night cannot
survive.

**What was NOT built, and why.** Listing the already-plugged devices as rows in
the sheet - the user chose "plan around them" over "plan around them and list
them". And refusing to plan until a human confirms which ports are free: that
turns a routine case into a manual step every time.

**A signature change came with it.** `allocate` and `make_plan` were at five
arguments and this would have been the sixth, so `mlt_name`, `pins` and
`in_use` are now one `Placement` object. No test passed any of them, so the
churn was one helper in `tests/test_plan.py` and one call in
`workflow/report.py`.


**Two more records (2026-11-30): `show interfaces gigabitEthernet i-sid` and
`show isis spbm i-sid all`.** The first agreed on all 58 captures. The second
disagreed on 2 of 25, and the library was wrong: it truncated a 33-character
switch name in the HOST_NAME column, which is the node that advertises the
I-SID - so the service would have read as advertised by nobody. The table had
never been opted into fabric-weft's column-overflow tolerance (its 0018),
because that opt-in list was written by reading the parsers. switch-migrator
already had two tests for exactly this defect in its own parser; fabric-weft's
561 golden rows could not show it, because its longest captured host name is 21
characters. The comparison is what carried the knowledge across.

**`show vlan members` as well.** Its one difference is kept on purpose: the
library reports a memberless VLAN as an empty list, and the consumer would then
WIPE a membership another source knew - which on a flex-UNI box, where
membership is per I-SID, is the normal case. `_read_vlan_members` drops the
empty entries and all 24 captures then agree.

**And `show vlan i-sid`, the spine.** The read the whole plan hangs off - which
VLAN carries which service - and the one with two consumers, the switch
collector and the DvR one. Compared on every field of `VlanInfo` over 25
captures: identical. Eleven of eleven movable VOSS parsers... not quite: five
remain (`parse_ports`, `parse_port_state`, `parse_isid_local`,
`parse_isid_mac_table`, `parse_isid_mlt_endpoints`). `voss_parsers.py` is 363
lines, from 893.

### 2026-12-01: the file is gone

The last five moved, and with them the module: `switch_migrator/parsers/
voss_parsers.py` is **deleted**, 893 lines to nothing. Every VOSS table this
tool reads is now read by fabric-weft; what stays in `parsers/` is ERS/BOSS and
the two running-config readers, which parse a config file and not a table.

The two port tables (`show interfaces gigabitEthernet state` and the Port
Interface table) agreed on every field over 48 and 18 captures. Two things
about the answer changed on purpose, both recorded in `PARSER-MIGRATION.md`:
the DATE column is a real `datetime` now, re-formatted by `usage.
format_last_change` so the formatter and `parse_last_change_days` sit side by
side and cannot drift; and the header-less fallback is gone, because it had no
caller and, given the Port STATE table, read the PORTSTATE column as the media
type - every port's media `up`, on all 30 state captures in both trees.

The `show i-sid` family agreed over 56 captures and the I-SID FDB over 7, once
**the comparison found a fifth library defect**. An MLT binding may name a
RANGE - `c2200:401-402`, from `c-vid 2200 mlt 401` and `mlt 402` - and
`int('401-402')` raised, taking the whole I-SID row with it: its name, its
c-vid and every port endpoint, over two MLTs it could have placed. The
consequence had it shipped: `_read_mlt_services` finds no services on either
MLT, and the check that says whether a re-patched link came back has nothing to
compare. Fixed in fabric-weft as `values.id_list` (a flat id range needs no
guess, unlike a channelized port range - recorded as a correction to its
decision 0020), and the capture that proves it was copied into the library's
corpus, because nothing in its 840 tests had that shape.

The compare-first rule has now found **five** library defects and one of the
anonymiser's. It also kept catching the same mistake of mine: three times now a
test I moved carried a hand-made header no switch prints - this time a
header-LESS `show i-sid` fragment - and each one had to be rebuilt by editing a
real capture. A hand-written table is not evidence about a parser that reads
tables by their header.
---

## D33. Three answers from 2026-11-30, and what each one became

**C4.1 — `lacp smlt-sys-id`: "ZTP sets it — only check it."**

So the generated config keeps doing what it does: it names the id under *NEEDS
GLOBAL CONFIG THIS FILE CANNOT SET* and emits nothing. What that was missing is
the check that makes it safe, and `--preflight` now has it, in two parts:

* **per switch** — a file that creates an LACP SMLT, on a switch whose global
  config has no `lacp smlt-sys-id`, is an ERROR: *"ZTP sets it, so this pair is
  not finished"*. When no running-config was read it says so as a NOTE rather
  than passing silently, because silence reads as "checked and fine".
* **across the pair** — the peers of one run must share one id. No per-switch
  check can see that, so `preflight.check_pair` compares them and names both
  values on both switches; which of the two is wrong is not the tool's call. A
  run that reads one peer only says nothing rather than guessing.

The device's own answer to this is a warning printed on every `smlt` command,
in a paste log nobody reads at 02:00. This says it in prep, before the paste,
with the switch named.

**C4.3 — an off-convention I-SID: "reuse it, keep the `[!]` mark."** Today's
behaviour, confirmed rather than changed. The fabric is the authority for what
an I-SID is; the 250/251/270/271/299 convention is only how a NEW one is named.
Recorded so the next person does not re-litigate it.

**R6 — downstream switches: "flag them, same placement."** A downstream switch
is now marked, and only marked:

* `PortState.downstream` says why, in words fit for the sheet. Set by
  `usage.mark_downstream_ports`, which is where policy lives (F4) and which
  runs on every load including a snapshot's, so the mark follows this run's
  config and not the collection's.
* Two signals: the neighbour's sysname matches `downstream_switch_patterns`
  (new in config.yaml, the same mechanism `core_switch_patterns` has used for
  uplinks), or its SysDescr names a switch family. A switch says what it is in
  its own description, and this tool already reads those descriptions to tell
  platforms apart - so the common case needs no configuration.
* An uplink is never called downstream: it is already out of the plan.
* The placement is **unchanged** - same port, same rules - and the flag reaches
  the sheet's note column plus one line in Plan notes naming every such port.

The reason it is a flag and not a rule: a switch's port config is not a
server's. The spanning-tree and bpdu-guard set an access port gets is the part
a human has to look at, and the tool does not know enough to decide it.

**C4.7 is not answered and is now a capture request rather than a question.**
The user's own words: *"I need to check that. Don't want to give you fake news."*
That is the right answer to a question about what is really on the switches, so
the LACP member-port line (`timeout-time short` or default) and the global
`lacp enable` moved into the sheet as something to read off a finished leaf.
Until then the generator leaves the timeout at the default and sets the global
itself, which is what the lab builds proved works.

---

## D34. The generated config stays in Python; `explain-config` answers the question a template was for (2026-11-30)

**The question, from the user:** *"for other projects i've done, i've put
commands into a jinja2 template, or any other external file. Does this make
sense for this project too? I think I'd like to so it's easier for an engineer
to troubleshoot, expand or do any changes to this tool. Be brutally honest."*

**Brutally honest: no, not for the config generator — and the read side already
has the thing you want, done better.**

### The read side is already externalised, twice

`command_overrides` in config.yaml replaces any command the tool sends without
touching code. And `--dry-run` prints **every** command a run would send, per
device, produced by running the real collectors against a runner that answers
everything with an empty string - so it walks every fallback branch. A file
listing the commands would be worse than this in the one way that matters: a
file can be wrong, and `--dry-run` cannot, because it is the collectors
talking.

What a command list could *not* express is the part that matters anyway: the
port-state read is a **fallback chain** - first command that yields ports wins -
and each variant is parsed differently. "Which command, then which parser, and
what if it is empty" is a program, not a list.

### The write side: a template would move decisions out of the checked language

One access port's block depends on whether the port was tagged, untagged or
both; whether its aggregation runs LACP; whether the old port was admin-down;
whether it had a name worth keeping; whether its VLAN's I-SID resolved; and
which of two **ordered** phases each line lands in. A Jinja template of that is
one of two things:

* the decisions move into the template - a program in a language `ruff` and
  `mypy --strict` cannot read, in a project that runs both with no ignore list
  and no `noqa`, where a mistake surfaces at render time on a migration night;
* or the decisions stay in Python and the template is
  `{% for line in lines %}{{ line }}{% endfor %}` - a new runtime dependency
  that expresses nothing.

There is a third cost specific to this tool: `config_check.py` and
`preflight.py` parse the same statements back off the switch. Today the emitter
and the checker are coupled in one language and one test suite. Split across a
template, they would be coupled by convention, and a drift between them makes
the post-paste check silently pass.

And the site-variable parts are **already** outside the code, in config.yaml:
`plan.port_lines`, `plan.mlt_name`, `isid_conventions`, `excluded_vlans`, and
now `downstream_switch_patterns`. That is the right mechanism - YAML, validated
on load, no second language.

### What was actually missing, and is now built

The legitimate half of the request: *where is the one place that shows me what
this tool will put on a switch?* There was none - it was spread over 600 lines
of `new_switch_config.py`. So `switch-migrator explain-config` prints every line
the generator can emit, with the config.yaml key for each configurable part.

It is the **real generator**, run over one old switch built to carry every shape
it has a branch for, which is the property a template file could not have: it
cannot drift. A hand-written document of the emitted lines would be stale by the
next change; this is stale only if the code is.

**If the answer ever changes** it will be because a second site wants a
different port-config *shape*, not different values - at which point the thing
to externalise is `plan.port_lines`' bigger sibling (a per-role line set in
config.yaml), still YAML, still validated, still not a template.

## D35. The commands are in a data file; the collectors still choose them (2026-12-01)

**Asked for:** "the commands that we run to the switches are written in an
external file, like a jinja2 template or anything like that."

[D34](#d34-the-generated-config-stays-in-python-explain-config-answers-the-question-a-template-was-for-2026-11-30)
answered the same question for the **write** side - the config a person pastes -
and declined it. That answer stands. This is the **read** side, it is a different
question, and the first pass at it was wrong: it was treated as already settled
by `command_overrides` and `--dry-run`, which was a restatement of a decision and
not an answer. Two weaknesses in that reasoning, conceded:

* "already externalised, twice" is weaker than it sounded. `command_overrides`
  only helps someone who already knows the exact literal to key on, which means
  reading the Python first; `--dry-run` needs an inventory and only walks the
  branches that inventory triggers. Neither is *here is what this tool can send*.
* "a file can be wrong" was presented as unfixable. It is fixable, by a test that
  compares the file to the code in both directions. That test is now the whole
  basis of this decision.

**Decided.** Split the request, because its two halves have opposite risk:

1. **The inventory: built.** `switch_migrator/commands.toml` and
   `migration_check/commands.toml` list every command either package can send,
   with the platform and what it is read for. `switch-migrator commands` and
   `migration-check commands` print them. They ship with the code, in git, and
   are read at import - they are *not* site-editable config.
2. **The dispatch: not built, and not an oversight.** Which command to try, in
   what order, with which parser, and whether its absence is a finding stays in
   Python. Two of the reads are fallback chains whose variants bind to
   *different* parser functions, with the order reversed between platforms, and
   every call carries its own `required=` / `absent_ok=`. A data file that held
   that would be a program in TOML, outside what `ruff` and `mypy --strict` can
   see - which is where this repository's confidence comes from.
3. **Not jinja2.** Nothing is templated. The one command that takes an argument
   is the per-port FDB fallback, and `{port}` in a TOML string covers it.
   Rendering a template to produce `show mlt` is machinery for nothing.
4. **Site-level change stays `command_overrides`**, which already existed,
   already validates read-only, and already applies at one choke point
   (`connection.BaseRunner._map`) so collection, raw capture, dry run and
   offline replay see the same spelling. The catalogue's `send` value is the
   key it is written against, which is the half that was genuinely missing: the
   override mechanism was undiscoverable without reading the collectors.

**What the file is worth, concretely.** Not the file - the test.
`tests/test_commands_catalogue.py` fails when a command is sent and unlisted,
when an entry is listed and never sent, when an entry's literal is in no `.py`
file, when the `unreached` exemption is claimed by an entry that does not need
it, when the MAC check's `required` disagrees with its adapter, and when any
entry is not read-only. The read-only check is now one function
(`config.read_only_command`) that both a config override and the catalogue pass,
so the claim the tool rests on is defended in one place instead of two.

**It earned its keep the day it was written.** Three things the hand-maintained
prose had got wrong and nobody had noticed:

* `--dry-run` had **never** listed the per-port FDB fallback, and
  `_collect_vlan_fdb`'s docstring had said for months that it did. A preview
  answers every command empty, so the collector falls through to that branch
  with no ports to walk. The catalogue now declares it and the preview appends
  it, so the list a change board reads is complete.
* REFERENCE.md's command table had the DvR controller at 5 commands when it is
  7, and left out four reads added since it was written
  (`auto-sense`, `vlan mac-address-entry`, `gigabitEthernet name`, `ip arp`).
* Its command counts were stale in every column.

That is the argument for the inventory in one line: a data file the code reads
cannot drift, and 95 lines of hand-written prose had.

**Also done while there:** `ADAPTERS` entries now carry `required`, so one
accessor covers every platform of the MAC check instead of two module-level
sets, and the catalogue cross-check is general over `ADAPTERS` rather than over
a list of platforms written out in the test.

**Rated, honestly:** the inventory 8/10, the subcommand 2/10 effort for real
discoverability (41 lines, under the 50 asked for), the dispatch 3/10 and not
built. If a second site ever needs a command this tool does not send, the work
is a parser, not a catalogue entry - which is the limit of what this buys.

## D36. The first production captures, and the six defects they found (2026-12-03)

**What arrived.** Three files, anonymised, from the engineer who runs the next
migration: a finished production **DvR leaf** (VSP-7400-48Y-8C, 9.1.2,
`show running-config`), the **VSP-8404** that migration moves (8.10.9.0), and an
**AixBOMS export** of that 8404. Plus, pasted by hand, the estate's MLT and port
blocks in four shapes (tagged/untagged × MLT/no MLT) and the real header of
`show dvr interfaces`. Those answer **C2**, **C4**, **C4.7**, **C6** and **R21**,
and deliver **C3**.

**What they found.** Six defects, every one in a place the test suite was green
over - 962 tests, in which the two parts that had never met a real switch were
the two that were broken:

1. **The DvR table could not be read at all.** A 9.1 Controller spells the
   gateway column `GW IPv4`; fabric-weft looked for `GW-IPV4`, matched on word
   boundaries, found nothing and skipped the table. A controller holding 61 DvR
   interfaces contributed none. `show isis spbm i-sid all` still succeeded, so
   `dvrs_ok` was satisfied, the run continued, and every VLAN compared against a
   fabric with no attachments in it. The only warning said *"a row could not be
   read"* and quoted `''`. Fixed in fabric-weft (its decision 0027: a column
   label may have several spellings, anchored on `GW` - pointing it at `IPV4`
   parses and returns `20.7.1` for `10.20.7.1`, which nothing validates). The
   consumer now distinguishes one row from the whole table and says *"not one
   row, the table ... do not plan from this run"*, and the fabric-state line
   counts DvR interfaces separately and in red at zero.

   The parser had been written against one reconstruction whose origin was not
   recorded, in a directory called `shapes-unverified`, because every real lab
   capture of that command is `There is no DVR instance.` Twenty captures agreed
   with the parser and not one of them had a row in it.

2. **An MLT member port got four of its twelve lines.** `_render_plain_port`
   applied `plan.port_lines`; `_render_lag` applied nothing. So a member port
   arrived without `default-vlan-id 0`, without either guard and - the one that
   costs a window - without **`no flex-uni enable`**. A switch comes out of ZTP
   with `flex-uni enable` on its access ports; on an MLT the flex-UNI endpoint
   is the MLT, so the port's own has to go before it can join. The two
   generators built that block separately, which is how one of them kept a set
   of lines the other never had; there is now one `member_port_block`.

3. **The paste could eat its own next line.** `no spanning-tree mstp
   force-port-state enable` asks *"Are you sure you want to continue (y/n) ?"*
   and, unanswered, takes the next pasted line as the answer. Our own lab log
   has it three times, since round 5 (2026-11-29), with `isis` and
   `no shutdown` swallowed - and nobody read it. The command is cancelled AND
   the eaten line never runs, and `--check-config` then reports two MISSING
   statements with no hint that one line ate the other. `port_lines` is
   free-form YAML, so this was latent only until somebody wrote the standard's
   line into config.yaml. Generated blocks now answer the question themselves
   (`standard.with_confirmations`), and `config_check` skips a bare answer.

4. **Every MLT on ports 1-9 had the wrong name.** `f{slot}{port}` does not pad,
   so 1/1 was `f11` against a standard of `f101`. The only test of the template
   used 1/10 - the single width where padding makes no difference.

5. **`untagged-frames-discard` was emitted nowhere**, and an access port whose
   only service is untagged got no `encapsulation dot1q` at all, because that
   line was the test for the whole phase-I block.

6. **`vlan mlt <vid> <mlt id>` was not parsed**, and nor were the LACP keys that
   give a legacy LACP MLT its members. On a traditional BEB that statement is
   the only place an MLT's VLANs are written down. Latent, not live: on the 8404
   every member port is also listed in `vlan members`, 20 statements out of 20,
   which is exactly why it went unnoticed.

**Decided.**

* **The newer capture is the standard where two disagree** (the user:
  *"per case honestly but take the newer output as current standard"*). The
  2025 leaf has `spanning-tree mstp edge-port true` and no `slpp-guard`; C6, a
  year later, has `slpp-guard enable` and `no spanning-tree mstp
  force-port-state enable` and no `edge-port true`. So `edge-port true` is gone
  - **R21 suspected it of being a stored no-op on a Switched UNI port and the
  current standard simply does not set it** - and `bpduguard` joins the set,
  which is the other half of R21: it is the mechanism that works with STP off,
  and the leaf carries it on all 48 ports, configured or not.
* **Two hygiene sets, not one.** `plan.port_lines` and
  `plan.mlt_member_lines`, differing by `timeout 0` on the two guards. The
  asymmetry is the estate's, and the user's answer was that it *"isn't that
  deep"*, so it is carried as observed rather than normalised away.
* **The file is grouped per MLT**, member ports first, then the MLT, then
  `interface mlt` - the production paste's order, which the user confirmed
  works - and a plain port is one block instead of two phases. The phases exist
  because that is how a device replays a config on boot; a paste into a live
  switch takes the port whole, and one block per port is one thing a person can
  hold against one port on the faceplate.
* **`no auto-sense enable` is opt-in** (`plan.auto_sense_off`, default false).
  Neither production capture has that line anywhere, including a leaf on which
  43 of 48 ports carry no port config at all, and the data centre switches
  auto-sense off by hand after ZTP. The refusal it guarded was observed on a
  *factory-default* GNS3 node, which is not the state a ZTP'd switch arrives
  in. Three lines per run of ports on every port of every file, to guard a
  state the estate does not have, is not free: noise in a paste script is what
  makes the lines that matter skippable.
* **`timeout-time short` on the member port** (closes the LACP-timeout
  follow-up, question C4.7): it is in C6 and on all 18 LACP ports of the 8404.
* **Nothing is marked `[UNVERIFIED]` any more.** `untagged-traffic mlt <id>`
  was the last one, and what was missing was never the spelling but the paste;
  C6 is that paste. The mechanism stays, empty.
* **An MLT's tagging comes from its member ports**, not from `mlt <id>
  encapsulation dot1q`. On this platform `encapsulation dot1q` is a port
  setting, and the 8404 has it on the member ports with no MLT-level line
  anywhere - so reading the MLT line alone called all 18 of its aggregations
  untagged, including two that carry two VLANs each.

**Not done, and why.** The AixBOMS importer (phase 2) is a feature and waits
for a go-ahead. What the export already shows is recorded in
`docs/CAPTURE-REQUESTS.md`: it is hierarchical rather than flat (each link
appears six times - three levels × RX/TX), the port is the deepest
`…s<NN>x<PP>` field, `End Elternidentität` carries the rack position D26 wants,
and reconciling its 16 links against the switch leaves **6 live LACP ports with
no AixBOMS row** and **4 AixBOMS rows the switch does not present as servers**.
The user's instruction for that is bidirectional: *"whichever source lists more
has the right to be checked"*, so the importer owes a report in both
directions, not only D5's unplaced rows.

## D37. The AixBOMS importer, and what the real export turned out to be (2026-12-03)

Built on the engineer's yes, against the one real export (capture C3, CSV).
`switch_migrator/aixboms.py`, `--aixboms <file|folder>`, 43 tests in
`tests/test_aixboms.py`, the export kept as a fixture with its provenance in
`tests/fixtures/aixboms/README.md`.

### What the export is, which D5 did not assume

**170 rows for 16 links.** Not one row per link, not even two: the export
repeats the whole tree from each level (chassis, slot, port) **and** a fibre
link is two strands with a row each, so every link arrives **six** times. 72
further rows are the containment tree (chassis holds slot holds port), which
arrives in exactly the same shape as a link, and 2 are chassis-level cables
(the console `DSUB` and the OOB `MGMT` port) which are real links on no port
that migrates.

So the importer's first job is **dedupe**, not classification. D5 had
classification right and never guessed the shape. A naive reader of this file
plans 170 cable moves, 154 of which do not exist.

### Decisions

1. **The identity of a link is (our port, the far-end device, the patch
   cables).** The strand is not part of it, and neither is the nesting level.
   Everything else follows from that one rule.
2. **Values are classified by shape, and the shapes rest on one fact:** an
   AixBOMS id for something *inside* a chassis has no dot. `vsp-8404s01x10` is
   a port, `vsp-8404.hostname` is the chassis. Without that rule
   `host-x12.example.com` is port 12 and a hostname silently becomes a cable on
   a port that does not exist. It is pinned by a test of its own.
3. **The far end's rack has no column.** Where the end is a device it is one
   level up (`End Elternidentität`); where the end is a port inside a slot
   inside a chassis it is three (`End Elternidentität3`). It is found as the
   first rack-shaped value in the chain, and the rack unit is dropped from the
   key (`zx-31.ul06.r1` and `zx-31.ul12` are the same kind of thing and have to
   compare), with the raw string kept for display. This answers **R13/R14/R15/
   R16** together: one row per strand, the whole link per row rather than one
   row per panel hop, and `…s<NN>x<PP>` with no brackets.
   **Confirmed the same day (R24):** `zx-31.ua12.r1` is building `zx`, floor
   and room `31`, rack `ua12`, height `r1`, and that is the naming concept
   company-wide - so the middle part is the rack, which is what a technician
   walks to, and the height is rightly dropped. Two consequences: the room is
   **not** the group (it can be 200 m2), and the pattern was loosened so the
   rack's first letter need not be `u`, since which letter encodes the row is
   not yet confirmed and a site reading `aa12` would otherwise lose every
   location silently. What is still open is the rack *order* - ordering only,
   never grouping; see `OPEN-QUESTIONS.md` R24.
4. **The switch's own rack comes from the containment rows** - the 72 rows a
   dedupe-only importer would throw away. It fills the Cabling tab's
   `Rack (old)`, the one cell in this tool whose comment has always read "no
   switch knows which rack it lives in". It stays editable.
5. **Reconciliation runs in both directions.** The field engineer's rule:
   *"whichever source 'lists more' has the right to be checked, just to be sure
   we don't miss an actual port."* D5 planned only to list the export's own
   unplaced rows. On the one switch where both sources exist, that would have
   reported nothing about the **6** live LACP ports the export has no row for
   (1/4, 1/8, 1/18, 2/2, 2/4, 2/7) and only the **2** the other way (2/6,
   2/24). Four statuses: `AGREE`, `SWITCH ONLY`, `DOC ONLY`, `CONFLICT`.
6. **A `CONFLICT` is raised only against LLDP's sysname.** A port's configured
   name is a free-text label the DC writes (`Qielz_lli7484-yx-92_Mfiht`), not a
   hostname. Comparing it with a documented hostname would mark all 14 agreeing
   ports a conflict and bury the one that matters, so the label is printed in
   the detail for a person to judge instead. A short LLDP name and a documented
   FQDN of the same host agree.
7. **A switch the export does not cover is named once, not per port.** An
   export is of one switch or one rack; a switch that is not in it has not had
   every cable undocumented, it has not been exported. Reporting 50
   `SWITCH ONLY` findings for it would drown the ports that really are missing.
8. **An export that cannot be read stops the run.** Straight out of D36: a run
   that quietly went on would produce a plan that *looks* located and is not -
   the same failure as the DvR table that could not be read. A file that reads
   but holds no link rows is a loud warning and the run continues on the old
   fallback.
9. **No new column on the Cabling tab.** It is A4 installer paper. `End device`
   prefers the documented name (D6's order: AixBOMS, else LLDP, else the port
   name) and keeps the switch's own view beside it when it differs, so a wrong
   label is visible on the paper rather than only in the reconciliation. The
   reconciliation itself gets one column on **Engineering**, where D6 put it;
   it is written and never read back, being derived from the export each run.
10. **`Link.location` is filled before the inference runs**, through
    `attachments(audits, locations)`. A link the export does not cover keeps
    the old vIST pair's name - an empty group would be worse than a proxy.
    D26's allocator needed no change, which is what that hook was for.
11. **Every lookup the rest of the tool makes is keyed on the name the RUN
    uses, not the chassis id in the export.** The export says
    `vsp-8404.hostname`; an inventory may say `vsp-8404`, `VSP-8404` or the
    FQDN, and `Link.key` compares exactly. Keying on the export's own spelling
    would have placed nothing, documented nothing and reported nothing - a
    silent no-op of exactly the D36 kind, found by review rather than by a
    test, and now pinned by one. `locations()` takes the run's switch names and
    `sheet_facts` derives its lookups from the findings, which already carry
    them.

### Not done, and why

* **The "AixBOMS changes" list** - D5's other half - waits on **R17**: who
  updates AixBOMS after the migration and which fields change per record. The
  importer holds everything the list needs; the destination is what is
  undefined. Guessing it would produce a file nobody can act on.
  **Superseded the same day: R17 was answered and the list is cancelled, not
  deferred - see D38.**
* **A channelised port** (`2/1/1`) cannot be written as `s<NN>x<PP>`, which has
  no third level. Such a port reconciles as `SWITCH ONLY` - visible on the
  sheet and in the run - rather than being quietly matched to `2/1`. The
  alternative was inventing a spelling for a format nobody has seen.
* **The `.xlsx` reader** is the same column logic over openpyxl, tested against
  a workbook this suite writes. No real AixBOMS `.xlsx` exists yet, and C3 was
  sent as CSV on purpose.
* **Patch panels (R16) are assumed to be one row per link**, which is what this
  export shows (`Von Port Patchkabel` and `End Port Patchkabel` on the same
  row). If a panel ever gets its own row, it arrives as an unplaced row rather
  than as a wrong link - which is the whole reason nothing is dropped.

## D38. The AixBOMS changes list is cancelled, not deferred (2026-12-03)

**R17 answered**, and the answer removes work rather than unblocking it. The
engineer: *"The cabling sheet per se is an AixBOMS changes list. AixBOMS gets
updated by the datacenter techs. They don't need an additional paper for that.
They are in charge of the tool and have their rules and whatever how they do
it."*

So D5's second half - "after the migration the tool writes the **AixBOMS
changes** list, every record to edit by hand, old value → new value" - is
**dropped**. The reasoning, kept because a dropped feature is worth being able
to re-argue:

* **It would duplicate the Cabling tab.** Every value such a list would hold is
  already on one row of it: the old switch and port, the new switch and port,
  the end device, and - with `--aixboms` - the documented name beside them. A
  second sheet would be the same facts in a different order, which then has to
  be kept in step with the first.
* **Its readers did not ask for it and own the tool.** The DC techs maintain
  AixBOMS, with their own rules for how a record is edited. A list written by
  someone who does not know those rules is not help, it is a second opinion on
  paper.
* **Paper has a cost.** D21/D22 fought the Cabling tab down to ten columns on
  one A4 page because an installer carries it. Handing the same people a second
  sheet undoes that on purpose.

What is kept: the patch cable numbers are read, and they go in
`aixboms-<stamp>.txt` beside the links. Whether they belong on the Cabling tab
itself is **not** decided and is now written up as idea **I1** in
[../docs/IDEAS.md](../docs/IDEAS.md) with what it would displace, at the
engineer's request - *"maybe it makes sense to put it on there but I'd need to
think that really out."* That file is new, and the distinction it draws is the
point of it: FOLLOW-UPS is work that is decided and waiting; IDEAS is work
nobody has decided they want.

**And R17's place in the list was taken by R24**, raised by the importer and
offered by the engineer in the same message: how the rack names actually work.
The importer's rack shape (`<room>.<rack>[.<sub>]`, keyed on the first two) was
read off one export. Which component a technician walks to decides whether a
locality group is one rack or five - in the 8404's export, exactly that
difference - so D26 could group confidently wrong rather than merely
incompletely. Nothing is blocked: the importer reports every location it cannot
read. The four questions are in `OPEN-QUESTIONS.md` R24.

## D39. Four things built without asking (2026-12-05)

The engineer: *"DO what you can without any inputs from my side!"* - after a
sweep that had just established that every remaining item on the three waiting
lists needs a capture from the estate or a decision from them. So the four
decisions below (D40-D43) were taken without them, and each names what would
reverse it. Three of the four had been written down already and parked for
exactly this reason:

| Built | Was parked as | Parked because |
|---|---|---|
| `check-paste` | REVIEW.md, *"one feature I recommend building, which no decision argues against"* | a new command surface, and D8 froze features |
| the snapshot staleness warning | **C4.5**, *"an idea, not a blocker"* | nobody had picked N |
| the global-level check | **I2**'s cheaper half, *"just see it"* | nobody had asked for either half |
| the layout note on the Plan sheet | REVIEW.md recommendation 1 | *"a change to a deliberate decision's reasoning rather than a defect"* |

None of them needs a device, a capture or an answer, which is why these four
and not others: **B1**, **B2**, **B3**, **C5**, the per-port `fdb-entry` form
and **C1** are all still waiting on output from the estate, and no amount of
work here substitutes for it. Nothing was invented to fill the time.

## D40. `check-paste`: the switch already said what it thought of every line (2026-12-05)

`--check-config` asks the switch afterwards what it has and infers what the
paste missed. That inference has a floor it cannot get under, and both halves
of the floor are recorded in this file already:

* a switch prints a setting, not its absence (D36's `_present` rules: an
  admin-down port, auto-sense off, an MLT's tagging with no static members), so
  a rejected line and a line the switch simply does not print read the same;
* a `(y/n)` question eats the next line of the paste as its answer (D33), and
  an eaten line configures nothing while leaving nothing behind to find.

The switch said what it thought of each line *at the moment it was typed*, in
its own words, and the transcript is kept anyway - `--save-raw` keeps the
reads, and a console session keeps the paste. `switch-migrator check-paste
<log> [<file.cfg>]` reads it and reports what was refused, quoted, and - with
the file - every statement that never echoed at all.

**It is evidence this repo already had.** Run against the two lab logs of
2026-11-28 it reports five refusals on the first paste and none on the second:
the before and after of D36, derived from the log alone. A reader of that
output would have reached D36's six fixes without the switch in front of them.

Decisions inside it:

* **an offline verb** (`cli._OFFLINE_VERBS`), not a flag on a run. It reads two
  files and connects to nothing, so it has no inventory, no credentials and no
  config - the same shape as `anonymize` and `explain-config`.
* **the file is optional.** Most logs will arrive without it (pasted into a
  change record, mailed after the fact), and the refusals are worth reporting
  on their own. With the file it also answers "did every line run".
* **matched in order, not as a set.** `exit`, `smlt` and the hygiene lines
  repeat all through a file; a set comparison would call a whole port block
  present on the strength of one line. A statement that is not found ahead of
  the last match consumes nothing, so a paste the switch took in a different
  order still lines up.
* **no menu key.** The menu is the migration-night surface and this is read
  after the fact, usually on a laptop with the log and not the switch. If it
  turns out to be used during a window it belongs on key `k` beside
  `--check-config`.

**What would reverse it:** nothing short of the logs stopping - if a site
pastes from a script that keeps no transcript, the verb has nothing to read and
`--check-config` is the only check there is. That is why this is an addition
and not a replacement.

## D41. How old a snapshot may get: seven days, and it only warns (2026-12-05)

**C4.5 answered** - *"should the tool warn when the plan's snapshot is older
than N days, and what is N?"* Yes, and seven.

A snapshot is a photograph of the old switches, and the plan, the cabling sheet
and every generated config are made out of one (that is D-everything about
`--from-snapshot`: collection is the expensive, disruptive part, so the state is
worth keeping). Nothing in it looks older than it is: a port moved last week
still reads as it did, and the sheet sends an installer to the rack with a cable
for a server that is not there.

* **Seven days**, because a week is the shortest period in which a DC port can
  move without the migration engineer hearing about it - the ordinary change
  cycle - and because prep starts weeks before a window, so a snapshot one or
  two days old is the normal case and has to say nothing. A warning that fires
  every run is one the reader learns to skip.
* **A warning, not an error.** An old snapshot is still the truth about the
  night it was taken, and re-reading 300 switches is the thing `--from-snapshot`
  exists to avoid. The tool says how old, and names `--changes-since` - which
  exists and answers exactly the question the warning raises.
* **`snapshot_stale_days: 0` turns it off**, for a site that re-collects for
  every window.
* **Every load says the age** regardless of the threshold (`snapshot from
  2026-11-15T..., 20 day(s) ago`). The stamp alone is a date the reader has to
  subtract in their head.
* **Not on `--changes-since`.** There the old snapshot is *meant* to be old: it
  is the before-state, and the report is what answers the warning.

**What would reverse it:** the estate's own change cycle. If ports here move
weekly by design, seven days is noise and the number should be three; if the DC
is frozen for a month at a time, it should be thirty. `snapshot_stale_days` is
in `config.yaml` for exactly that, and the default is a guess at an estate the
tool has not watched for a year yet.

## D42. `--check-config` compares a named list of global statements (2026-12-05)

**Idea I2's cheaper half, built.** The whole idea - carry a hand-made change
back into the next plan - still needs a decision nobody has made. The half that
did not was *seeing* it.

The global level is exempt from EXTRA because it holds far more than the
generated file ever writes, and that exemption had a hole: a hand-made change at
the global level was not EXTRA either, it was **invisible**. A `vlan create`
typed during a window to get a server talking is neither MISSING (the file never
asked for it) nor EXTRA (the global level is not compared), so no later run
mentions it and `--preflight` goes on comparing a file that has stopped
describing the switch.

So the global level is now compared for three command families and nothing else:
`vlan create`, `vlan members`, `vlan i-sid`.

* **Why those three.** **R9** settled on 2026-12-04 that every DC leaf is
  flex-UNI I-SID throughout, which is exactly what makes a platform VLAN on one
  a deviation somebody made by hand rather than a shape to expect. R9 closed
  with no code; this is the one place its answer earns something.
* **`mlt` is deliberately not in the list**, though the file writes global `mlt`
  lines. A new leaf's vIST is an MLT and ZTP owns it, so it would be a note on
  every switch on every run.
* **The site's `excluded_vlans` is the exemption**, not a second list. It
  already holds VLAN 1, the IST VLAN and the B-VLANs - the VLANs ZTP and the
  fabric own. On the 9.4 lab node this is the difference between three findings
  and eight: with the exclusions it reports `vlan create 40`, `vlan members 40
  1/4` and `vlan i-sid 40 20040` - the platform VLAN somebody made - and stays
  quiet about the onboarding VLAN and the two B-VLANs.
* **It is a note, not an error**, and it prints on the console rather than only
  landing in the table, because it is the newly visible thing.

**What would reverse it:** a DC leaf that legitimately carries a platform VLAN.
R9 says there is no such leaf; if one appears, its VLAN goes in
`excluded_vlans` and the note stops.

## D43. The Plan sheet says which model it assumed (2026-12-05)

**D30 is unchanged**: one `Layout` per run, because per-model layouts would
bloat `plan:` and the flags for a case that has not happened, and `--preflight`
catches the exception. What D30 leaves silent is the assumption itself, and the
2026-12-02 review named the consequence: a run that mixes a 24-port and a
48-port leaf plans servers onto ports the smaller one has not got, or onto its
uplinks - and `--preflight` happens *after* the sheet is printed, so the repair
is a reprint and a re-plan, which is the cost D30 is trying to avoid.

The fix is one row on the Plan notes, first, before the problems: all of
`leaf-1a, leaf-1b` planned as one model, so many ports on slot 1, the last so
many uplinks and never planned, where to change it, and that a switch of a
different model in the run is planned wrong. It turns a silent assumption into
a sentence a human reads before the paper goes out, and costs nothing.

**What would reverse it:** the day a window really does mix two models. Then
the note is not enough and D30 is the decision to re-open, with `Layout`
per new switch.

## D44. `--check-config --adopt`, and why it was not "one file over a computation" (2026-12-06)

Built on the engineer's instruction, from the second recommendation of the
2026-12-02 review (`REVIEW.md`, *"the highest-value unbuilt feature, not a
someday"*). The problem it addresses is D31's own quote:

> *"Migration night should only be shut / no shut and eventually
> troubleshooting if something doesn't work and **maybe then changing some
> parameters**, but the rest is prep work definitely."*

If that is what a window is, then **every window ends with the switch and the
generated file diverged** - not by accident but as the designed outcome - and
the next window's prep starts from the file. Over a few windows the file stops
describing the fleet, and what suffers first is `--preflight`, whose whole
value is comparing a file against a switch.

`switch-migrator --check-config --adopt` writes
`<output>/config/adopted/<switch>.adopted.txt`: what that switch has and its
file does not, grouped for a human to fold back into the generator's inputs.

**The review was wrong about the cost, and the measurement is why.** It argued
*"no new read, no new parse, no write access, no new decision - one file over a
computation that is already performed and already printed"*. Running the
comparison over the lab captures first says otherwise: the EXTRA list of one
real switch against its own generated file held **four kinds** of thing, and
dumping them into one file would have been actively dangerous.

| In the EXTRA list | What it is | Verdict |
|---|---|---|
| `default-vlan-id 0`, `encapsulation dot1q`, `slpp-guard enable`, a hygiene line | a UNI port's own configuration, and the file is the authority on it | **adopt** |
| `vlan create 50`, `vlan members 50 1/5-1/6` | a platform VLAN, which **R9** says a DC leaf never has | **decide first** |
| `isis`, `isis enable`, `isis spbm 1`, `auto-sense enable` | the fabric's, on a port auto-sense made an NNI | **never** |
| `no shutdown` | link state an operator set on the night | **never** |

The third row is the one that matters: folded into a UNI port's config that is
**IS-IS on a server port**, which is exactly what `--preflight` reports as an
ERROR. A feature whose output has to be hand-filtered before it is safe is not
a file over a computation; the filter *is* the feature. So:

* **adopt** - a port, MLT or I-SID parameter at a context the file already
  configures.
* **decide first** - the global level. R9's answer means the question is not
  "which config.yaml key carries this forward" but "should this exist at all".
  Carrying a platform VLAN into the generator would institutionalise the one
  thing the estate says it does not do.
* **never** - `isis*` / `spbm*` / `auto-sense*`, and `shutdown` / `no
  shutdown`. Listed with the reason, commented out, so nobody goes looking for
  them.

**Where it should go, which the data answers for free.** A statement the switch
has on *every* port the file configures is a standard line and belongs in
`plan.port_lines` / `plan.mlt_member_lines` - one line in config.yaml, every
future port on every switch. One on a single port is that port's exception, and
only a person can carry that. Ports and MLTs are counted apart, and a file with
one context never reports "on every one of them" - with a single port that
sentence says nothing and would send somebody to edit config.yaml on the
strength of one port.

**`<switch>.adopted.txt`, not `<switch>.cfg`.** Two reasons that both end in
somebody pasting the wrong thing: it is not a config, and `--check-config DIR`
reads every `*.cfg` in a folder as a generated config - pointed at
`config/adopted/` it would compare each switch against its own leftovers and
call the whole file missing. For the same reason every context line in the file
is a comment, so a paste of the whole thing reaches the global level and is
refused there rather than configuring anything.

**A switch with nothing extra gets no file.** An empty worksheet in the folder
is one more thing to open and close.

**What this is not.** It is the *manual* bridge: a worksheet, read by a person,
who edits config.yaml. Idea **I2**'s whole half - the tool carrying a hand-made
change into the next plan by itself - still needs a decision about what
"changed by hand" means and somewhere to record intent, and still nobody has
asked for it. Three features now sit on this gap and none of them closes it:
`--check-config` sees a divergence at a configured context, D42 made the global
level visible, and this writes both down. The next step would be the tool
deciding, which is a different kind of thing.

**What would reverse it:** nobody opening the file. It is a worksheet, and a
worksheet that is not read is worse than nothing, because `--check-config`
already said the same thing on the console. If after a couple of windows the
adopted files are untouched, the honest move is to delete the flag rather than
to make the file prettier.

---

## D45. Five leaks in the gate, and the rule they all broke (2026-12-06)

**Decision.** The anonymiser learns a device name from five more places, and
one of them changed how a file is processed rather than which pattern is
applied. Found by sweeping every file this tool **writes**, which D28's sweep
did not do: it ran over the twelve fixture *capture* sets - the files the tool
reads - and the tool has since grown a dozen writers of its own.

**What they had in common.** In every one of the five, the name was *in the
file* and *not in a shape a learner reads*. That is worse than a pattern miss,
because of how the gate is built: the read-back looks for the values that were
replaced, **so a name that is never learned is never a value the read-back
looks for**. Four of these five came out under a review list that reported
nothing and a summary that said the folder had been anonymised. The read-back
checks the learner's work. It cannot check the file.

| Found in | The name was in | Now learned from |
|---|---|---|
| a paste log | `gx-11-s72-p1:1(config-if)#` on 138 lines | `identifiers.PROMPT`, which now knows the `(config)` brackets |
| a capture saved by hand | the file name `<device>_show_x.txt` | `identifiers.names_in_file_name` |
| a generated config, an extract, two worksheets | our own headers, and `; SMLT peer <name>` / `link(s) from <names>` in the header's prose | a list of our four header spellings, and the two list-valued lines |
| a generated config | `# 1/24 <- fe-old-01 1/1 (esx-prod-07)` and `#   far end: ...` - the **far end**, so a server's name, not a switch's | the same two shapes |
| a `--save-snapshot --extract-config` file | the whole running-config, inside one JSON string | the string is lifted out and handled as the text it is |

**The fifth is the serious one, and it is not a pattern.** A snapshot keeps a
whole running-config as a single JSON string, where the newlines are `\n`
escapes. Every line-anchored pattern in `anonymize.py` - `_NAME_LINES`,
`_MASK_LINES`, and the secret pass, which works line by line - therefore saw
one enormous line and matched nothing in it. Measured on the ERS fixture: the
copy came out with `snmp-server name`, `prompt`, `snmp-server location`,
`snmp-server contact` and **two RADIUS keys in clear**.

What made it look anonymised is the part worth remembering: the addresses in it
*were* replaced, because the address and MAC passes are the only ones that do
not care where a line starts. A reader opening that file sees rewritten IPs and
concludes the pass ran.

So an embedded multi-line string is now lifted out of the JSON, rewritten as
the text it is, encoded and put back. It is rewritten **apart from** the file
around it rather than as part of it: doing both would rewrite its addresses
twice, and an address replaced twice no longer matches the same address in the
`show lldp` capture beside it - the one promise this file makes about a folder.
Pinned by two tests: that the config inside the copy has none of the five
values and keeps its line count, and that the anonymised snapshot still
**replays** under `--from-snapshot`, which is the only thing a snapshot is for.

**A far end is a name too, and an address is not.** `#   far end: <name>` and
the parenthesis of a port comment hold what LLDP reported - a server, a NAS, a
neighbour switch. In a raw capture folder the neighbour tables teach those
names, which is why this was invisible until a generated `.cfg` was anonymised
on its own, and a `.cfg` on its own is exactly what a person sends when they
ask "is this config right?". The same parenthesis holds a management **address**
when the neighbour gave no sysname, and that is skipped deliberately: the
address pass is prefix-preserving, so hosts of one subnet stay in one subnet,
and the name pass knows nothing of subnets.

**Why a list of our own headers is not a guess.** Prose stays best effort (D28:
*"a banner that names a customer in a sentence is a sentence"*). These
sentences are not prose we found - this tool writes them, in one place in the
code, in one shape. That is the same reasoning as `_JSON_NAME_KEYS`: where we
own the format, a list is exact.

**The sweep is a test, not a one-off.** The risk the five share is that the
next writer added to this tool is the sixth, and a sweep run once on
2026-12-06 does not cover that. `test_nothing_this_tool_writes_keeps_a_device_name`
makes one offline run with every output flag on - forty-odd files: configs,
extracts, worksheets, CSVs, a commands file, a manifest, a snapshot, a handover
bundle - anonymises the whole output folder and fails with file and line on any
device name left in it, in a file's contents or in its name.

**What would reverse it:** nothing here is a judgement call to revisit. What
remains exposed is what neither the sweep nor the read-back can see: a name
this repository's capture fixtures do not contain, in a shape no pattern reads,
in a file written by something the sweep's one run does not switch on. The
review list beside the copy is still the only thing standing there, and it is
still best effort.

---

## D46. Auditing the extract's own claim: it was half true (2026-12-06)

**Why this file.** The 2026-12-02 review listed `config_extract.py` among the
modules it had not read, and D45 had just shown what an unread module next to
the data path is worth. This one makes a claim about itself, in the header of
every file it writes, which somebody reads before deciding whether to send it:

> `# Neutralized by construction - device identity & secrets are NOT here`
> `#   (mgmt/OOB, SNMP, RADIUS/TACACS, SSH/cert, syslog/NTP, boot flags,`
> `#    SPB/IS-IS core identity: nick-name, system-id, manual-area).`

A claim like that is checkable, so it was checked: the extract was run over
every VOSS capture in the repository - eight of them, including the 5257-line
9.4 verbose dump - and the output scanned for secrets, addresses, MACs and
anything the tool's own anonymiser calls identity-shaped.

**The secrets half holds, and now holds by test.** Not one of the forbidden
statements appears in any of the eight extracts. The mechanism is real: VOSS
prints SNMP, RADIUS, TACACS, SSH, NTP, logging, boot config, `prompt`,
`sys-name`, nick-name, system-id and manual-area in sections this file does not
keep, and the omitted-sections list in the header names them one by one. The
only addresses and MACs that come through are `255.255.255.255`,
`00:00:00:00:00:00` and `01:80:c2:00:11:00` - a broadcast, an unset MAC and the
802.1 reserved group address a default config prints as the VLACP function MAC.

**Two things the mechanism did not cover, because the claim reasoned about
sections rather than lines.**

| Printed by VOSS inside | Which is | So the claim was |
|---|---|---|
| `interface mgmtEthernet mgmt` in `PORT CONFIGURATION - PHASE II` | the management interface - *the claim's own first example* | false |
| an addressed `interface Vlan N` in `VLAN CONFIGURATION` | this box's L3 address | false |

The lab box has no management address configured, so the capture shows the
*placement* rather than a leak - but on a switch with an OOB address this file
would have carried it out of the building under a line saying it could not.
Both are now dropped by name - the management interface as a whole block, since
the settings inside it would otherwise land under whatever interface came
before - and listed in the header's `LEFT OUT`. Nothing of migration value goes
with them: ZTP sets management up on the new switch, and a routed VLAN's
address is the DvR gateway's decision, not a line to carry over.

**The identity half was simply wrong, and the fix is the opposite of a
filter.** The file keeps - verbatim, deliberately, and usefully - the names a
person typed: the source switch in its header, and every port, MLT, VLAN and
I-SID name in its body. This repository's own VOSS fixture has `name
"core-s74-w5"` on a port: a port named after the neighbouring switch. D28's
list of what the anonymiser replaces is *"switch names ..., port names, VLAN
and I-SID names"* - exactly these four. So the tool's two halves disagreed
about what identity means, and the extract was the half that was wrong.

Those names are why the file is worth reading, so they stay. What goes is the
sentence that said they were not there:

> `# BUT THIS IS NOT ANONYMISED. It keeps, verbatim and deliberately, the`
> `#   names a person typed ... Before this file leaves the`
> `#   building run:  switch-migrator anonymize <file> <copy>`

**A false assurance is worse than no assurance**, which is the whole finding
here. Nobody skims a 200-line config for a RADIUS key if the top of the file
says there is none; the sentence is read *instead of* the file. The same
sentence had been copied into `docs/REFERENCE.md` and the `--extract-config`
help, so it was corrected in all three.

**The ERS draft got the same sentence.** `config_generate.py` was audited in
the same pass and makes no false claim - its first line says DRAFT, and it
carries no address, no MAC and no secret from any ERS capture here. But it sits
in the same `config/old-1to1/` folder and carries the same class of name: the
switch, the old box's VLAN names in its I-SID comments, and on a management
switch the port names, one of which is `srv-esx-01` in this repository's own
fixture. Two files in one folder should not disagree about whether they may be
sent.

**What would reverse it:** a release that prints the management interface or an
`ip address` somewhere else again, or prints something else sensitive inside
one of the eight kept sections. The parametrised test is what would catch that
- it runs over every VOSS capture in the repository, so a new capture that
breaks the claim fails the suite the day it is added rather than the day
somebody sends the file.

---

## D47. One key list for both ends of a profile (2026-12-08)

**Why this file.** `profiles.py` was next on the review's not-read list, and
like the extract in D46 it opens with a claim about itself:

> *"Loading a profile only SETS the session/run values ... and nothing in a
> profile is ever a credential."*

`profiles.yaml` is plain YAML in the tool's home directory, written to be
*"reviewed, diffed and handed around"*. So the claim is worth the same check.

**What was true.** The reading side enforces it properly: `_clean` keeps a
fixed list of keys and *raises* on anything else, so a credential typed into
the file by hand is refused rather than loaded. None of the seven keys a
profile may carry is a credential, and the tool takes credentials only from
`SM_USERNAME` / `SM_PASSWORD` or a prompt (D-era rule, `docs/REFERENCE.md`).

**What was not.** `save_profile` had no such list. It wrote whatever dict the
caller handed it, straight into the file. Today's only caller,
`menu._session_profile`, happens to build exactly the right seven keys - so the
promise held by the discipline of one function, twenty lines above
`menu._default_creds`, which resolves the session's `Credentials`. One
well-meant `prof.update(...)` in that function and a password would have been
written to a file whose own documentation invites handing it around.

**And the same gap was a plain bug, credentials aside.** The reader refuses the
whole FILE on one unknown key - deliberately, because *"a typo should not lose
a setting"*. The writer accepting a key the reader refuses therefore meant:
save a profile with a mistyped key, and from then on **every** profile in that
file is unloadable, with an error about the file rather than about the profile
that broke it. Write once, never load again.

**The fix is one list, used at both ends.** `KNOWN_KEYS` is now module-level
and both `load_profiles` and `save_profile` go through the same
`_refuse_unknown`; nothing is written when a key is not on it, so the file that
was fine a moment ago still loads. The promise is now a property of the format
instead of a property of the caller - and a new key has to be added in one
place, where the type coercions already live.

Pinned by four tests: a key the reader refuses is never written (and the
already-saved profile survives the attempt), five credential spellings are
refused and no file is created, everything the writer takes the reader gives
back (which fails if a key is added without a line in the test), and the live
caller's keys are a subset of the list.

**What would reverse it:** a wanted key that genuinely cannot be coerced here -
then it goes on the list with its coercion, which is the point. Nothing about
this trades anything away: the strict reader was already the design, and the
writer simply did not share it.

---

## D48. The library's suite travels to be run, so it is run here (2026-12-13)

**What started it.** `test_the_library_ships_the_capture_sets_its_own_bundle_ships`
began failing: fabric-weft had added ERS/BOSS and Junos parsers with three
capture sets, and this repository's `WEFT_CAPTURES` had not followed. The test
was pinning the two lists equal.

**The engineer's call on the three: they stay home.** This is an ERS->VOSS
migration and nobody at the site runs Junos, so those captures do not travel -
and `test_ers.py` / `test_junos.py`, which read all three folders by name, stay
home with them. A test shipped without its fixture is a failure in the one
command that is meant to prove the install.

**Then the real finding, from running what the bundle ships.** Nothing here had
ever executed `pytest` in the unpacked `vendor/fabric-weft` - the thing the
whole arrangement exists for (*"the only way to prove the parser on the
server"*). Done once by hand, with the two Junos test modules already left out:

    9 failed, 548 passed, 8 skipped

Every failure a `FileNotFoundError`. Four capture sets that shipped library
tests read BY NAME were in neither list -
`fe-9.4-gns3-lab2-fe-04`, `fe-9.4-gns3-lab4-fe-01`, `fe-9.4-gns3-r1-fe-03`,
`prod-vsp7400-dvr-controller-9.1` - and `tests/test_session_read_only.py` reads
`tools/capture_commands.txt`, while this bundle deliberately ships nothing out
of the library's `tools/`.

So the bundle has been carrying a suite that cannot pass, under a comment
saying running it is how the parser is proved. **Comparing two lists was the
wrong instrument**: a list says nothing about what a test opens by name. It was
also the only instrument, which is why nobody noticed.

**What changed.**

| | |
|---|---|
| `WEFT_CAPTURES` | + the four sets a shipped test reads by name. The bundle grew 73 KB, to 1230 KB |
| `_LIBRARY` | + `tools/capture_commands.txt`, and - `test_make_bundle.py`, `test_ers.py`, `test_junos.py` |
| the list test | no longer equality: it checks that what the library ships and we do not is exactly the three sets whose tests stay home, so a FOURTH name fails it and somebody decides |
| a new test | unpacks a bundle and runs `pytest` in `vendor/fabric-weft`. **665 passed, 16 skipped** |

The one data file out of `tools/` earns its place: the test that reads it
checks that every command the library's capture tool sends passes the
read-only guard. Of everything in that suite, that is the test a site has most
reason to run - it is the proof that nothing in there can write to a switch.

**The library's own bundle had the same hole, and it is fixed too** (its
decision **0033**, on the engineer's instruction the same day). Those four
capture sets were not in its `BUNDLED_CAPTURES` either and its own shipped
tests read them, so `pytest` from its own bundle failed the same way: 8
failures, now **721 passed, 22 skipped**, its bundle 359 -> 431 KB. It gained
the same test - unpack, then run the suite inside. Its command-coverage check
could not have caught this and is not at fault: those four sets' *commands* are
covered by other sets, so coverage was satisfied while a test that opens a
named folder still could not find it.

This repository nevertheless checks only the direction it owns - what the
library ships and we leave out - so when its list changes again, nothing here
breaks on the mere difference. Our side is proved by running the suite.

**What would reverse it:** the run test is about a second of a build that
already happens, so cost is not a reason. If the library's suite ever needs a
capture set the site genuinely must not have, the answer is a skip mechanism
over there - `tests/captures.py` in this repository is the pattern - rather
than a bundle that ships a failing test.

## D49. Two production switches, five bugs, and a leak the review list did not see (2026-12-14)

**What started it.** The engineer captured two switches in the DC being
migrated and said they were anonymised: a two-unit ERS 5952GTS stack on BOSS
7.9.4 and a VSP-7520 DC leaf on Fabric Engine 9.4.2.0 - the first production
capture of either release family, and capture **C5** (follow-up 1) among them.
They arrived as macOS `.textClipping` files in another repository's working
tree; what is in `tests/fixtures/ers_794_stack/` and
`tests/fixtures/voss_942_prod/` was extracted, run through `anonymize` here,
and the review list read line by line.

Nothing in either capture needed a new feature to be read. Everything below is
something the tool was already doing wrong and nobody could see.

### The leak: a dotted quad in brackets was kept as a software version

`_VERSION_BEFORE` matched a bare `(` before the quad, and `_is_version` also
accepted a `)` after it. The rule was there for a sysDescr's `(9.4.0.0)`. A
session log's own first line is

    # session log: <host> (10.125.36.220) as <login>, 2026-12-14 08:36:41

so the **management address of the switch** matched it - and because a quad
seen as a version anywhere is a version everywhere (D45's consistency rule,
which is right), that one line kept the address in clear in **every** file of
the run. `0 address(es)` on the summary line.

A substitute could never have looked like that: a two-digit first octet is
drawn from 10..99 minus itself, so an anonymised address never starts `10`.
That is how it is known the value was never replaced rather than replaced with
something similar.

The review list DID file it, under "kept as software versions, not addresses",
which is the list doing exactly its job - but the heading says the value is
harmless and a reader scanning for leaks has no reason to stop. The word in
front of the quad decides now; a release in brackets is still kept, through the
run-wide set, because a capture that prints one in brackets prints it after
`Build` or `software version :` somewhere as well. Test:
`test_an_address_in_brackets_is_an_address_not_a_version`.

### The leak the review list genuinely did not see: a neighbour's PortDesc

On the ERS, `show lldp neighbor` carries

    PortDesc:  IfType[Customer:Branch] Customer[<a real company>]
               SID[CPE1410…] Site[ZRH6] Comment[…] IfStatus[Monitored]

from a managed CPE two hops away. It is a **third party's** name, service id
and site code; it is free text under a label no learner reads; it came through
untouched and **is not in the review list at all**. Every structured field of
the same block is handled correctly (`SysName: TPZ581284` -> `RFS335735`), which
is what made it invisible: the read-back looks for the values that were learned,
and nothing here was ever learned.

**Decided the same day: mask the whole value**, both spellings - `PortDesc` on
ERS/BOSS, `PortDescr` on VOSS - as one more entry in `_MASK_LINES`, beside
sys-location and sys-contact. The mask keeps the length and the word spacing, so
a fixed-width table still cuts the same way.

The alternatives were masking only `Key[Value]` contents, which guesses at a
shape, and reporting every PortDesc in the review list and leaving it to a
person, which keeps the leak and adds reading. **The cost of masking whole is
real and was taken knowingly:** the same field on a switch-to-switch link reads
`Extreme Networks 5520-24T-FabricEngine - 1000BaseTX Port 1/1`, and the model
and the far-end port go with it. Nothing in either tool reads
`port_description`, so nothing breaks; a future parser of it needs a capture
taken with `--replace` instead.

With the value masked the capture went into both repositories - and **adding the
field to the library's ERS parser turned up three more things 7.9.4 does**,
each of which lost the whole command in strict mode:

* the banner carries a centred `LLDP neighbor` title between two rules, which
  was reported as content outside a neighbour block. `block` is never set back
  to None once one opens, so that branch could only ever have been banner;
* `PortDesc` was a field the parser did not know, so it raised on it - the
  parser working exactly as designed, and the reason it is a field now
  (`ErsLldpNeighbor.port_description`);
* `SysDescr:` prints **empty** with its value on the lines below, hard wrapped
  at 132 characters and mid-token: `Copyright (c) 199` / `6-2017`. Continuation
  lines are rejoined with **no separator**, so that reads 1996-2017 again; a
  space would have read `199 6-2017`. A continuation is told from a field by
  whether the line's first word carries the colon, so a genuinely new field is
  still reported rather than folded into the description.

**The production 7520's I-SID FDB is a capture set of its own, and the rest of
that switch ships** (fabric-weft 0037, decided 2026-12-14). Committing the new
fixtures turned the library's
`test_only_real_capture_sets_ship_and_they_cover_every_command` red on
`show_mlt_i-sid.txt`: a tracked command whose only capture was in a set no bundle
carried. That set was 1.7 MB and 1.6 MB of it was one capture - `show i-sid
mac-address-entry`, 3278 rows - with its golden, so bundling it whole would have
taken the library's bundle from 367 KB to about 2 MB to ship two files of 12 KB.

The big capture moved to `prod-vsp7520-fe9.4.2-isid-fdb/` instead. What is left
is ~168 KB and now ships from **both** repositories: this tool vendors the
library and runs its suite, and `test_the_vendored_library_suite_passes_from_an_
unpacked_copy` failed until `WEFT_CAPTURES` gained it too. VOSS is the platform
this tool migrates to and it calls those parsers, which is why this set travels
where the library's ERS and Junos sets stay home (D48) - the two halves of that
rule are now both pinned by a test. Bundles: **468 KB** for the library,
**1270 KB** for this tool.

**A memberless MLT is not automatically residue.** Running the production
VSP-7520 capture through the whole offline pipeline - something no test does,
since the end-to-end tests use the small bundled `voss`/`ers` sets - turned up
the one piece of advice in the run that was wrong:

    MLT 410 (z823): DEAD MLT - no member ports left; does not need to be
                    recreated on the new switch

The "no member ports" half is right: `show mlt` prints an empty MEMBERS cell,
`PORTS` reads `null` and OPER `down`. The advice is not. The audit's own record
for that MLT carries `isids: [2500695]` and a `VlanBinding` from
`untagged-traffic mlt 410` in the running-config, and `lacp: true`. That is a
named MLT with a configured service whose cable is out or whose port moved - not
an id somebody freed and never deleted. **No sheet row names it either**, because
a sheet row is a link and this MLT has none, so "does not need to be recreated"
was the only thing standing between that service and nobody deciding about it.

Three places asserted it, all from the same `not mlt.members` test:
`collectors/switch.py` (the warning), `health.py` (which skipped such an MLT
silently, commented "an empty MLT id is config residue"), and a stale comment in
`report/tables.py`. Where a service is bound, the warning now names the I-SIDs
and leaves the decision to the engineer; the health check raises a WARN instead
of skipping; where nothing is bound, both keep the old wording, because residue
really is residue and is not worth a finding.

Checked what else reads `not mlt.members`: `plan._mark_peer_link` needs member
ports to look at LLDP neighbours and is right to skip, and `mlt_generate` builds
from sheet rows rather than from the audit, so nothing was being mis-generated.
This was advice only - which is the whole of its danger, since advice is what the
engineer acts on.

**`show mlt i-sid` was a wrong dispatch, not a missing parser** (fabric-weft
0037). `find_parser` matches the longest command and ignores the rest as
arguments, so the capture went to `show mlt`, looked for its
MLTID/IFINDEX/NAME/MEMBERS table and reported "no table with the columns" on
output that is perfectly well formed. Registering the three-word command fixes
it; `MltIsid` mirrors `PortIsid` but for `mac_suni`. The records were
cross-checked against `show i-sid` from the same switch seconds earlier and
agree row for row - 7 endpoints, same MLT ids, customer VIDs, VLAN, name and
origin - and that check is a test, because a column cut off by one still parses
and still looks plausible alone.

That is the **second** line on `tools/weft-sweep.py`'s list that turned out to be
"being read wrongly" rather than "nobody needs it", which is what the tool's own
docstring warns about. The list is down to two: `show lacp` (the bare form - the
per-port `show lacp interface` is parsed) and `show spanning-tree mstp
port-role`. Both are genuinely parser-less, and nothing asks for either.

**The insight port cost one more fix, in the library.** `show lacp interface`
prints `1/s1` as a row in all five of its tables, and fabric-weft's `PORT` token
matched none of them: strict, the whole command was lost on every box with an
insight port; lenient, 54 of 55 ports and five skipped lines. `PORT` learned the
`sN` form (fabric-weft 0036), the capture is a fixture with a strict golden, and
974 captures across both trees were compared old against new - that one capture
changed and nothing else did.

The two repositories answer "is the insight port a port?" **differently, on
purpose**: the library reports what the switch printed, this tool drops it from
a port list. A faithful parser underneath, a decision about relevance above it.

**The `1/s1` half was closed the same day too.** `expand_port_list` drops an
element it cannot read and keeps the rest, warning with the element named;
`_port_chunks` keeps its all-or-nothing contract for `is_port_list`, whose one
caller is the ERS continuation scan where a wrong yes reads the next column as
ports. The insight port is dropped rather than taught to the grammar, because
nothing collects it and a member port that is missing from the switch is a
finding about a port nobody patches. Checked old against new over every
running-config fixture in the tree: **no parser output changes anywhere** - the
real lines are a `vlan members remove` on an excluded VLAN and a
`qos queue-profile` nothing reads. A latent bug closed, not a wrong sheet fixed.

**One test cannot pass until the fixtures are committed.** The library's
`test_the_suite_passes_from_an_unpacked_copy` unpacks a bundle and runs the
suite inside it, and a bundle packs only files under git (decision 0033). The
new capture set is in `BUNDLED_CAPTURES` - `test_ers.py` reads it by name, which
is the hole 0033 exists to catch - but untracked on disk, so the unpacked suite
cannot find it. It is a true positive about an uncommitted state, not a defect,
and it goes green on `git add tests/fixtures/ers-7.9.4-5952-stack-prod`.

### Four parse bugs, each proved on the capture and each with a test that
fails on the code before it

1. **A `learned` + `LOCAL` row of the I-SID FDB names a binding, not an
   interface** - `u:1/9`, `u:MLT-408`, `c695:MLT-401`, the same spelling
   `show i-sid` uses. Those are the only rows that are the switch's own, and
   all three readers (`collectors/switch.py:_read_isid_fdb`,
   `migration_check/platforms/fabric_engine.py:_mlt_of`, and the library's own
   `port_of`) matched them against `Port-1/7` / `MLT-403` and found neither. A
   front port came out as the MLT-name key `name:u:1/9`. **On a real flex-UNI
   leaf every MAC the switch learned itself landed on no port** - the one thing
   decision 0014 was built for. `IsidMacEntry` gained `endpoint` (the interface
   with the prefix taken off) and `customer_vid`; `port` resolves through it.
   The doc-derived fixture had guessed the plain form and was wrong about the
   one thing it existed to pin.

2. **A wrapped `show i-sid` row with `-` above lost the whole I-SID.** An ELAN
   prints its MLT bindings on the first line and its port bindings on the
   continuation; `_join_wrapped` glued `-` and `u:1/4,1/9` into `-u:1/4,1/9`,
   which is neither a binding nor a port, so the row raised and took the
   service, its name and the only record of its two flex-UNI ports with it.
   A lone empty marker is now replaced by the continuation, not concatenated.
   Every other capture in both trees parses identically after the change -
   D27's compare-first rule, re-run.

3. **`show interfaces gbic-info` threw the stack unit away.** A stack prints
   `Unit 1` on a line of its own and a BARE `Port  Number     52` under it, so
   both uplinks are "port 52". Keyed on `52`, which is no port of a stack, one
   module was lost and the other matched nothing - and because nothing matched,
   `_apply_ers_modules` fell through to "every port the output does not list is
   fixed copper" and printed **RJ45 for two 10G fibre uplinks on the cabling
   sheet**, which is the paper the installer patches from. The padded labels
   were a second bug in the same function: a pattern with single spaces read
   none of them, so the TYPE was dropped from every module.

4. **`show mac-address-table` threw it away too**, by a different route:
   `Unit:1 Port:11`, and where the number is padded, `Unit:1 Port: 2`. Both
   units' port 11 keyed as `11`. 143 MACs were read and 87 of them - the
   `Trunk:3` rows - were the only ones that landed anywhere, which is why the
   box came out with MACs on its two uplinks and on nothing else. **On a stack
   being migrated that is the before side of the MAC baseline reading empty for
   every server.** 44 ports carry MACs now.

Bugs 3 and 4 are the same mistake in two unrelated functions, and the reason is
that `tests/fixtures/ers/` is a STANDALONE box: nothing in either tree had ever
read stack output, and both tables name a stack's ports in a way a standalone
box never does.

### Two things the library's ERS parsers got wrong, found the same way

`show mlt` on 7.9.4 appends a `MODE Legend:` block whose first line was read as
a row (`int('MODE')`), and `show interfaces` prints the SPEED with its unit
(`1000Mbps`). In strict mode each loses the whole command. Neither parser has a
consumer in switch-migrator - `parsers/ers_parsers.py` is what runs - so this
changed nothing here; it is fixed because a committed capture that the package's
own parser cannot read is worse than no capture.

### What the captures did NOT settle

**Follow-up 2 is not unblocked.** The ERS box is a stack, not an IST pair:
`show ist`, `show smlt` and `show slt` are all `% Invalid input detected` on
7.9.4 (the caret sits just past the word, so each wants a subcommand), LACP is
`off` on every port by running-config, and its one trunk is static. So the IST
spelling, a running LACP trunk's `show mlt` row, and `lacp key … mlt-id …` are
all still unseen. **B1 still wants an ERS IST pair.**

Follow-up 2's own first sentence - "ERS LACP state is never read" - is stale and
has been for a while: `_apply_ers_lacp` and `_apply_ers_aggregation` read it
from the running-config, and on this capture they correctly report `lacp=False`
for MLT 3. What is not read is `show lacp aggr` / `show lacp port`, which the
tool does not send and which this capture is the first and only sample of.

**C4.6 / B3 is answered**: `show interfaces gbic-info`'s real shape is known,
and `ers_doc_gbic/` is now the lesser evidence of the two. It stays, because its
colon-and-no-unit form is a release this one does not cover and its test still
asks something real.

**What would reverse the anonymiser change.** A capture that prints its release
in brackets and nowhere else would now have it rewritten as an address. That is
a cosmetic wrong in a copy, against an address in clear in a file that leaves
the building, and the review list names every quad decided either way.
