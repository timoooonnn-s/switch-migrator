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

* **Captured**: `voss/`, `voss_94/`, `voss_prod/`, `ers/`, `mac-check/`, and
  `voss_94_lab3/`, the GNS3 9.4 lab rounds of docs/CAPTURE-REQUESTS.md, kept
  with their transcripts.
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
