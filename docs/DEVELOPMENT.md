# Development

Part 3 of three: what you need to work ON the tool. Part 1 is
[README.md](../README.md), part 2 is [REFERENCE.md](REFERENCE.md).


```bash
# after the two install steps in REFERENCE.md#installation
# (fabric-weft is there, so pip does not look for it)
.venv/bin/pip install -e '.[dev]'
pytest && ruff check . && mypy
```

All three must pass before a change goes in:

* **pytest** — the suite (offline, see below).
* **ruff** — one rule set for both packages, at ruff's default complexity
  limits (12 branches, 50 statements, 6 returns, 5 arguments per function),
  over the tests as well. In `switch_migrator/` there is no ignore and no
  `noqa`: a function past a limit is split, a long parameter list becomes a
  small dataclass, and a number a test checks gets a name that says what it is.
  Two scoped exceptions, both in `pyproject.toml` with their reasons:
  `migration_check/` keeps the four ignores it arrived with (D14 - rewriting
  moved code during the move would have buried the move), and `tests/` allows a
  bare expected number in an assertion.
* **mypy** — `strict`, against Python 3.11, with no `type: ignore`, over both
  packages. `fabric_weft` is checked through too (it ships type information).

The test suite runs entirely offline against captured CLI fixtures in
`tests/fixtures/` — including a full end-to-end pipeline test through
collectors, comparison and report writers. A test reads a set other than
`ers/` or `voss/` through `captures.capture_set()` (or carries
`captures.needs()`), which turns a set this copy does not have into a skip with
the reason: a bundle ships the base sets only, and the shipped suite has to
pass. In a checkout nothing skips.

Fixtures come in two kinds, and every folder's README says which:

* **Captured**: `voss/`, `voss_94/`, `voss_prod/`, `ers/`, `mac-check/`,
  `aixboms/` (the production AixBOMS export of capture C3), `voss_94_lab3/`,
  the GNS3 9.4 lab rounds of docs/CAPTURE-REQUESTS.md kept with their
  transcripts, and - production, 2026-12-14 - `ers_794_stack/` (a two-unit ERS
  5952GTS stack on BOSS 7.9.4) and `voss_942_prod/` (a VSP-7520 flex-UNI leaf on
  Fabric Engine 9.4.2.0, capture C5). Each of those two carries a README saying
  what it proved and, for the ERS, which file is deliberately not in it.
* **Doc-derived, not captured from a device**: `voss_9x/`, `ers_boss8x/`,
  `voss_94_doc/` (I-SID FDB rows) and `ers_doc_pair/` (ERS IST/SMLT/SLT/LACP
  config). They pin behaviour for shapes no capture exists for yet. Replace
  them with real `--save-raw` output when you have it, and keep the tests.

`docs/CONNECTIONS.md` documents the connection layer in depth (both platforms,
its invariants, and how to add a third one). `docs/MAC-CHECK.md` documents the
MAC check as a tool in its own right, and `docs/decisions/` holds its decision
records; decisions about the repository as a whole are in
`council/DECISIONS.md`.

### Project layout

```
switch_migrator/        # the migrator; `switch-migrator` on the command line
├── cli.py              # flags -> workflow options, checks, console output
├── workflow/           # the pipeline both front ends drive
│   ├── collect.py      # runners, per-switch collection, fabric, dry run
│   ├── report.py       # compare, sheets, plan, health, verification -> tables
│   ├── outputs.py      # workbook, CSV, configs, commands
│   ├── recheck.py      # verify again until it settles (--verify-watch)
│   └── macs.py         # the MAC check steps (migration_check)
├── menu.py             # interactive toolkit menu (session: collect once, reuse)
├── config.py           # YAML config/inventory loading, credential resolution
├── connection.py       # netmiko SSH runner + offline replay runner
├── models.py           # dataclasses + comparison status model
├── compare.py          # VLAN↔I-SID comparison engine
├── config_extract.py   # VOSS running-config -> neutralized extract
├── config_generate.py  # ERS L2 model -> VOSS flex-UNI draft
├── isid.py             # per-VLAN I-SID resolution + decision worksheet
├── usage.py            # is this port actually in use? (evidence-based)
├── health.py           # pre-migration go/no-go, derived from collected state
├── location.py         # switch name -> site, and which sites share a sheet
├── cabling_sheet.py    # read the filled-in cabling sheet back (.xlsx/.csv)
├── aixboms.py          # the cabling documentation's export: links, racks, reconciliation
├── mlt_generate.py     # cabling sheet -> new switches' MLT config blocks
├── verify.py           # post-migration: did every link come back up?
├── mac_check.py        # glue to migration_check: MAC snapshots + the MAC comparison
├── plan.py             # where every old link goes on the new switches (--plan)
├── new_switch_config.py # the config for each new switch, from the plan
├── standard.py         # company conventions: I-SID, MLT 4xx, LACP key, names
├── snapshot.py         # save/load the whole collected state as JSON
├── manifest.py         # per-run audit trail: commands, outcomes, files
├── handover.py         # one folder + index.html to hand the run over
├── window.py           # what this output folder already holds (status)
├── collectors/
│   ├── switch.py       # legacy switch collection (VOSS + ERS)
│   └── dvr.py          # DvR fabric-state collection + merge
├── parsers/
│   ├── voss_config.py  # VOSS running-config -> per-port VLAN/I-SID + tagging
│   ├── ers_parsers.py  # ERS/BOSS CLI parsers
│   ├── ers_config.py   # ERS running-config -> L2 model + tagging
│   └── common.py       # port-list expansion, LLDP block parser
└── report/
    ├── tables.py       # builds report tables once, shared by all renderers
    ├── migration.py    # cabling + engineering sheets, plan tables, migration commands
    ├── migration_tables.py  # health-check and verification tables
    ├── progress.py     # live per-device progress during collection
    └── excel.py        # xlsx + csv export; console.py renders to terminal

migration_check/        # the MAC check; `migration-check` on the command line.
│                       # Imports nothing from switch_migrator (D14), so it still
│                       # stands alone - see docs/decisions/ for its own records.
├── cli.py              # snap | show | diff | watch
├── capture.py          # read switches over netmiko (its own sessions)
├── snapshot.py         # the snapshot folder layout, read and write
├── compare.py          # before vs after, by MAC; the verdicts
├── report.py           # the text and JSON renderings
├── model.py            # devices, MAC sightings, neighbours, verdicts
├── roles.py            # edge port or uplink? (only edge MACs are compared)
├── portmap.py          # CSV port map: old switch/port -> new switch/port
├── watch.py            # re-snap until the result settles
└── platforms/
    ├── boss.py         # ERS/BOSS adapter (its own parsers)
    ├── fabric_engine.py # Fabric Engine, through fabric-weft
    └── common.py       # what both adapters share
```

## Can the parser read our captures? (`tools/weft-sweep.py`)

Every VOSS table this tool reads comes from fabric-weft (D27). This sweep runs
the library over every Fabric Engine capture in `tests/fixtures/` - in strict
mode, where a skipped line is a finding - and lists what it cannot read:

```bash
python3 tools/weft-sweep.py            # only what needs a look; exit 1 if anything does
python3 tools/weft-sweep.py --all      # every capture, with its record count
python3 tools/weft-sweep.py tests/fixtures/voss_prod
```

Run it when captures arrive. The suites on both sides pass over the captures
each *expects*; this is the only check that asks what the library makes of the
ones nobody tried. The first run found two defects on captures that had sat here
for days (fabric-weft decisions 0024 and 0025) - a `show lacp interface` title
spelled `Extention` on some 9.4 builds, which cost that command's whole answer,
and four shapes of `show running-config verbose` that made 5257 readable lines
unreadable in strict mode.

Since 2026-12-01 it also checks each capture against **the switch's own row
count**: most of these tables end in `N out of M ... displayed`, and a parser
that built fewer records than the switch said it printed is reported as `TOO FEW
RECORDS`. That footer is the one oracle a golden file cannot be - a golden
records what the parser *did*, so a parser that silently drops rows gets a golden
that agrees with it. fabric-weft runs the same check over its own corpus
(`tests/test_counts.py`, its decision 0026, where it caught a table split by a
page break that had been costing five MAC addresses with `complete=True`); the
sweep runs it over the ~150 Fabric Engine captures that live *here*, which that
suite has never seen. All 150 pass, and so do the library's 750. The comparison
is one-sided and takes the largest tally in a file rather than their sum:
multi-table output repeats a tally per table, and a parser legitimately builds
more records than one table's footer counts.

It reports rather than fails, because "fabric-weft has no parser for this" is a
legitimate state: `show spanning-tree mstp port-role` is a capture nothing asks
the library for. It said the same about `show interfaces gigabitEthernet
fdb-entry`, and that was **wrong** - this tool has read that command since before
the parser migration, with a local shape-guessing parser D27 never moved. Writing
the library parser for it found a page break that had been costing five MAC
addresses in silence (fabric-weft 0026). A line on this list is worth reading
twice: it is either a command nobody needs, or one being read somewhere else.
Point it at any folder - `../fabric-engine-parser/tests/fixtures` sweeps the
library's own 746 captures, which come back with no parse error and 57 commands
it has no parser for yet.

## The command catalogue

Every command either package can send to a device is listed in a data file:
`switch_migrator/commands.toml` and `migration_check/commands.toml`.
`switch-migrator commands` and `migration-check commands` print them.

**The file does not decide what is sent.** The collectors and the platform
adapters do, in Python. That is deliberate, and it is the part worth
understanding before extending any of it:

* Which command to try is rarely a lone string. Two of the reads are **fallback
  chains** - `show interfaces gigabitEthernet state` then `... interface`, and
  the LLDP pair, whose order is reversed between platforms - and each variant is
  bound to a *different* parser function. A catalogue that held the string
  without the parser would describe half of a decision.
* Each command also carries policy: `required=`, `absent_ok=`, and what a
  warning says when it is missing. Moving that into TOML would move it out of
  reach of `ruff` and `mypy --strict`, which is the opposite of what this
  repository gets its confidence from.
* So the file is a **description**, kept true by a test rather than by care.

**What keeps it true.** `tests/test_commands_catalogue.py` compares the file
against the code in both directions:

| It fails when | Because |
|---|---|
| a command is sent and not listed | a new read must be declared before it reaches a switch |
| an entry is listed and never sent | the file may not become a historical document |
| an entry's literal is in no `.py` file | the code that sent it was renamed or deleted |
| an entry claims `unreached` and the collectors do ask for it | that field is an exemption from the comparison, so it may not be claimed by an entry that does not need it |
| the MAC check's `required` disagrees with its adapter | the one field that is policy rather than prose |
| an entry is not read-only | the same check a `commands:` override passes (`config.read_only_command`) |

The authority for "what the tool can send" is `preview_commands` - the same code
path `--dry-run` uses. It walks the real collectors with a runner that answers
every command with an empty string, which sends them down every fallback branch,
so the set it produces is what *could* be sent and not what one release accepts.

**The one gap, and why it is in the file.** A preview has no ports, so the
per-port FDB fallback cannot be walked: the collector reaches it and finds
nothing to iterate. That entry carries an `unreached` line saying so, and
`preview_commands` appends it from the catalogue with `<PORT>` where the port
goes, so `--dry-run` stays complete. The test measures the gap rather than
trusting it: it walks the collectors itself and asserts that what the walk
misses is *exactly* the entries claiming the exemption. Before the catalogue
existed, `--dry-run` had never listed that command and `_collect_vlan_fdb`'s
docstring had claimed for months that it did.

**Adding a command.** Write the collector call and its parser first, run
`pytest tests/test_commands_catalogue.py`, and it will tell you the entry is
missing. Then write the entry. `send` is also the key a `commands:` override in
config.yaml uses, so it is the exact literal, `{port}` included.

**Two files, not one.** `migration_check` imports nothing from
`switch_migrator` (D14) - it installs and runs as a tool in its own right - so it
carries its own catalogue, its own loader and its own copy of the four read-only
prefixes. Two copies of that list is the price of the boundary; the alternative
is an import that makes the MAC check part of the migrator. The catalogue there
is checked against `ADAPTERS` rather than against a preview, because its
commands are a flat per-platform tuple with no fallback chains.

**It ships as package data.** Both files are in `[tool.setuptools.package-data]`,
and `catalogue.py` reads its own at import - so an install without it raises on
the first command rather than later. `tools/make-bundle.py` refuses to build
while either file is untracked, by the same rule it uses for a module or a
fixture: git is what a bundle is built from.
