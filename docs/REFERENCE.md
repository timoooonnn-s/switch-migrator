# Reference

Part 2 of three. Every section here is the full version of something
[README.md](../README.md) introduces in a paragraph, in the same order, and each
one says which README heading it belongs to. Part 3 is
[DEVELOPMENT.md](DEVELOPMENT.md).

| Section | From the README |
|---|---|
| [The audit](#the-audit) | What it does |
| [Requirements](#requirements) · [Installation](#installation) | Get it running |
| [Configuration](#configuration) · [Credentials](#credentials) · [Legacy SSH on old ERS gear](#legacy-ssh-on-old-ers-gear) | Configure it |
| [Usage](#usage) | Daily use |
| [What the tool produces](#what-the-tool-produces) | What comes out |
| [The migration itself](#the-migration-itself) | What you run, and when |
| [Operations](#operations) · [Output files and exit codes](#output-files-and-exit-codes) | What comes out |
| [Commands sent to the devices](#commands-sent-to-the-devices) | Only `show` commands |
| [Design notes / limitations](#design-notes--limitations) | — |


## The audit

The audit is the tool's original job and still the core of it. Given a list of
switches it:

1. **reads the legacy switches** — which ports are up (with their LLDP
   neighbors), which of those are uplinks to your core, MLT/SMLT state including
   per-member link state, IST/vIST state, every VLAN, and on VOSS the local
   VLAN ↔ I-SID bindings;
2. **reads the fabric from the DvR controllers** — the domain-wide DvR
   interfaces with their L2 I-SID ↔ VLAN pairs (`show dvr interfaces`), which
   I-SIDs exist fabric-wide (`show isis spbm i-sid all`), and the controllers'
   own c-vid attachments (`show i-sid`, `show vlan i-sid`);
3. **compares** every VLAN on every switch against that fabric state and flags
   anything that would break during the migration.

### How a VLAN is matched to an I-SID

Your I-SIDs follow an offset convention with several possible prefixes
(candidate I-SID = *offset* + *VLAN-ID*), so the tool checks **both**:

* the **convention**: every configured offset produces a candidate I-SID
  (per-VLAN explicit overrides win), and
* the **actual DvR state**: which I-SID(s) the DvR controllers show that VLAN attached to.

The DvR state is authoritative. Match results per VLAN:

| Status | Meaning | Severity |
|---|---|---|
| `OK` | Convention I-SID exists in the fabric **and** the DvR controllers confirm the VLAN attachment (or the VOSS local binding matches). | ok |
| `OK_NONSTANDARD` | The DvR controllers attach the VLAN to an I-SID that does **not** match any configured offset. Service exists, but document the exception. | warn |
| `IN_FABRIC_NOT_ATTACHED` | A convention I-SID exists in the fabric, but no DvR controller shows this VLAN attached. Usually means the c-vid terminates on other BEBs — verify before migrating. | warn |
| `AMBIGUOUS` | Multiple candidate I-SIDs match. Resolve with an `isid_conventions.explicit` entry. | error |
| `MISSING_ON_DVR` | No candidate I-SID exists anywhere in the fabric. The L2VSN must be created before this switch can be migrated. | error |
| `LOCAL_ISID_NOT_IN_FABRIC` | A VOSS switch binds the VLAN to an I-SID that no DvR controller knows. Broken/orphaned service. | error |
| `LOCAL_BINDING_CONFLICT` | A VOSS switch binds the VLAN to one I-SID, but the DvR controllers attach that VLAN to a *different* I-SID. Resolve before migrating. | error |
| `EXCLUDED` | VLAN matches `excluded_vlans` (by id) or `excluded_vlan_names` (by name glob, e.g. a quarantine VLAN). The row stays in the report so you can see on which switches it exists, but it never counts as an error. | – |

## Requirements

* Python **3.11+** on a Linux host with direct SSH reachability to all devices
* Legacy switches: Extreme **VOSS / Fabric Engine** (tested formats 8.x–9.4.x)
  and **ERS / BOSS** stackables
* DvR controllers: VOSS / Fabric Engine
* An account with permission to run `show` commands (read-only account is
  sufficient and recommended)

## Installation

switch-migrator needs one of our own packages: **fabric-weft**, the Fabric Engine
output parser (repo `fabric-engine-parser`). The MAC check itself (`migration_check`,
the `migration-check` command) is part of this repository - it used to be
`pre-migration-checker` and moved in with D14. Check both out side by side, then
install in two steps, in this order:

```bash
git clone <switch-migrator> && git clone <fabric-engine-parser>
cd switch-migrator
python3 -m venv .venv
# 1. everything third-party, from the index, at the tested versions
.venv/bin/pip install -c constraints.txt -r requirements.txt setuptools
# 2. our two packages from the checkouts - never from an index
.venv/bin/pip install --no-index --no-build-isolation \
    -e ../fabric-engine-parser -e .
.venv/bin/switch-migrator --version
.venv/bin/migration-check --version     # the MAC check on its own, same install
```

**Never a plain `pip install .` into a fresh venv.** pip would look `fabric-weft`
up on PyPI, where that name is not ours: whatever someone uploaded under it would
be installed and run (dependency confusion). Step 2's `--no-index` is what prevents
that, until the name is reserved on PyPI or an internal index serves it.

`constraints.txt` holds the versions this was tested with on Linux x86_64 /
Python 3.11 (it says how it was made); change one only together with a test run.

### One-file bundle (no git on the target)

For a jump host that cannot reach the repositories, pack everything into one
self-extracting text file and send that instead. It carries switch-migrator and
fabric-weft (the latter under `vendor/`), built from the two checkouts side by
side. The MAC check needs no vendoring - it is part of switch-migrator:

```bash
python3 tools/make-bundle.py
# -> dist/switch-migrator-bundle-1.0.0-fabric-weft-0.1.0.py
```

On the target, with Python 3.8+ for the unpacking (3.11+ for the tool):

```bash
python3 switch-migrator-bundle-<versions>.py          # new ./switch-migrator, or update the copy you are in
python3 switch-migrator-bundle-<versions>.py --list   # what is inside
```

It prints what to do next - the venv and the two pip steps above, with
`vendor/` in place of the sibling checkouts:

```bash
python3 -m venv .venv
.venv/bin/pip install -c constraints.txt -r requirements.txt setuptools
.venv/bin/pip install --no-index --no-build-isolation -e vendor/fabric-weft -e .
```

The first step needs the package index (or `pip --proxy ...`); the second
needs no network at all. On an update the steps are printed again only when
`pyproject.toml`, `requirements.txt` or `constraints.txt` changed.

* **Updates in place.** Running a newer bundle inside an existing copy rewrites
  only what changed and removes files an earlier bundle installed that the new
  version no longer has (listed in `.switch-migrator-files`). It never writes or
  removes the site's own files: `config.yaml`, `switches.yaml`, inventories,
  `profiles.yaml`, `output/`, snapshots, `.venv`, `.git`. An older bundle asks
  before it downgrades.
* **Damage is caught.** The payload carries a SHA-256; a mangled attachment stops
  before anything is written.
* **What goes in:** every file git tracks, as it is on disk (uncommitted edits
  are listed while building), minus `council/`; of fabric-weft its
  `pyproject.toml`, `README.md`, `LICENSE`, `src/`, **its test suite and ten of
  its capture sets** (`WEFT_CAPTURES`), plus the one data file out of its
  `tools/` that its read-only-guard test reads - since D27 the library reads
  the whole migration-night path, so `pytest` in `vendor/fabric-weft` is the
  only way to prove the parser on the server, and since 2026-12-13 a test here
  actually runs it that way (**D48**). Left out of its suite:
  `test_make_bundle.py` (a vendored copy is not a buildable checkout) and
  `test_ers.py` / `test_junos.py`, with the three ERS/BOSS and Junos capture
  sets they read by name - this is an ERS->VOSS migration and nobody at the
  site runs Junos. `migration_check/` and its decision records
  are switch-migrator's own files and go in with the rest. **A file git does not
  have stops the build**, named, rather than being quietly left out: the shipped
  suite would otherwise fail on the server over a module or a fixture that only
  exists on this machine.
* **What stays home: the capture archive.** `tests/` ships — running the suite
  in the unpacked copy is how an install is proved on a machine nobody can log
  into — but of `tests/fixtures/` only the base sets `ers/` and `voss/`
  (`BUNDLED_CAPTURES` in `tools/make-bundle.py`). The other sets are release
  shapes and lab rounds: evidence this parser package is built on, and dead
  weight for the site that gets the tool by mail — captures also should not
  leave the building twice. The tests that read one of them **skip and say
  which set is missing** (`tests/captures.py`), so the shipped suite passes:
  most of it runs from an unpacked bundle and the rest report what they could
  not prove. `tests/test_make_bundle.py` pins all three facts by building,
  unpacking and running it, which is also the only honest way to count them -
  so no count is written down here to go stale.
* **One name, one content.** The name carries both `__version__`s, each of
  which must match its `pyproject.toml`. Building the same contents again is a
  no-op; different contents under an existing name are refused until you bump
  a version (`--force` overrides).
* fabric-engine-parser has a bundle of its own, for using it on its own;
  switch-migrator does not need it.

## Configuration

### Where the files live

The tool is installed once and run from anywhere on the server, so **nothing is
looked up relative to the directory you happen to be standing in**. The config,
the default inventory and the profiles come from one **home directory**, found
in a fixed order:

| | Where | |
|---|---|---|
| 1 | `$SM_HOME` | when set, that directory and nothing else |
| 2 | `$XDG_CONFIG_HOME/switch-migrator` | default `~/.config/switch-migrator` |
| 3 | `/etc/switch-migrator` | a server-wide deployment |
| 4 | the installation directory | the checkout or unpacked bundle, when it holds a `config.yaml` |

The first one that holds a `config.yaml` is the home, so a per-user config wins
over the server's and both win over the install folder. Reports, logs and
snapshots go to `<home>/output`, or to `$SM_OUTPUT_DIR`; if the home cannot be
written to (`/etc/switch-migrator` as a normal user) they go to
`~/switch-migrator/output` instead, because a run must not fail on the
directory it was going to write its log into.

```bash
switch-migrator --where        # the resolved paths, and every place searched
```

Inside the home, names resolve to each other: the config's `inventory:` key and
every path in a profile are relative to the file they are written in, so one
config means the same thing from any working directory. A path **you** type
stays yours - relative to your shell, like any other command's arguments - with
one addition: a relative path that is not in your working directory is tried in
the home directory too, so `switch-migrator -i switches.yaml` finds the
inventory next to the config from anywhere. Paths the tool WRITES (`-o`,
`--mac-snapshot`, `--save-snapshot FILE`) are always taken exactly as typed.

### The files

```bash
cp config.example.yaml ~/.config/switch-migrator/config.yaml
cp switches.example.yaml ~/.config/switch-migrator/switches.yaml
```

(In a checkout or an unpacked bundle, copying them next to `pyproject.toml`
works just as well - that is place 4 above.) Both real files are gitignored —
never commit device data.

Key settings in `config.yaml` (see the example file for full comments):

| Key | Purpose |
|---|---|
| `dvr_controllers` | The DvR controllers to read the fabric state from. Views of all DvR controllers are merged. |
| `core_switch_patterns` | Case-insensitive globs matched against LLDP `SysName`; matching neighbors mark a port/MLT as **uplink** (an uplink is never planned onto a new switch). Applied fresh on every run, including `--from-snapshot`: get it wrong on the first read and you fix the config, not the switches. |
| `isid_conventions.offsets` | All offsets in use (`I-SID = offset + VLAN`). |
| `isid_conventions.explicit` | Per-VLAN overrides, e.g. `150: 90150`. |
| `excluded_vlans` | VLANs to skip (default 1, B-VLANs 4048–4059, IST VLAN, …). |
| `excluded_vlan_names` | Name globs to skip, e.g. `quarant*` for a local quarantine VLAN. |
| `unused_after_days` | How long a port must have been down to count as unused (default 30). |
| `snapshot_stale_days` | How old a loaded snapshot may get before the tool warns that the ports may have moved since (default 7; `0` turns it off). Every load says the age regardless. |
| `mac_cap` | Learned MACs kept per port in the sheets (default 10). |
| `locations` | Maps switch names to sites, for `--split-by-location`. |
| `ssh` | Timeouts, retries, parallel workers, legacy-algorithm support. |
| `inventory` | Default inventory file, so a plain `switch-migrator` needs no `-i`. Relative to the config file; a `switches.yaml` beside the config is picked up even without this key. |
| `commands` | Per-command spelling overrides (e.g. `'show mlt': 'show mlt all'`), applied at the runner so dry-run, raw capture and offline replay all see the same spelling. A replacement must be ONE read-only command: it has to start with `show`, `terminal`/`term` or `enable`, and may not contain a newline or `;` — only the first command would be checked, and the rest would be sent unchecked. |
| `console_server` | Terminal server for switches without a management IP: SSH to the console server, land on the switch's serial console, continue there (see below). |
| `plan` | The new switch model for `--plan`: `ports` (all of them) and `uplinks` (how many of the last ones are fabric uplinks), `mlt_name` (template for new MLT names: `{slot}`, `{port}`, `{id}`; default `f{slot}{port:02d}`, so port 1/1 is MLT 401 named `f101` and 1/10 is MLT 410 named `f110`), `media` (for a model that mixes RJ45 and SFP ports: `{rj45: 1-24, sfp: 25-52}`, every access port listed), `port_lines` (closing lines of every new **plain** access port; default `slpp-guard enable`, `spanning-tree bpduguard enable`, `no spanning-tree mstp force-port-state enable`), `mlt_member_lines` (the same for an **MLT member** port, where both guards take `timeout 0`) and `auto_sense_off` (write `no auto-sense enable` on every port the file touches; **false** by default - see the generator section). Do not write the `y` that a `(y/n)` line needs into either list: the generator adds it. |
| `management_switches` | Name globs of management switches, e.g. `['*-oob-*']`. The company standard names no ports on a normal switch: only on a new switch that matches does the generated config carry the port's `name` (the device on it). MLTs are always named by `plan.mlt_name`, never after the device. |
| `mac_check` | Pacing of `--mac-watch`: `interval` seconds between rounds, at most `rounds`, stop after `stable` rounds without progress (defaults 120 / 15 / 3). |

### Console server (terminal server)

Switches that have no management IP (yet) can be reached through a terminal
server. The mechanics are template-driven, so both common flavors work:

```yaml
console_server:
  host: tsserver
  # Avocent-style - the console line rides in the SSH username
  username_template: "{username}:70{port}"
  # OR OpenGear-style - one SSH TCP port per line
  # tcp_port_template: "70{port}"
```

and in the inventory, per switch:

```yaml
switches:
  - name: new-leaf-01
    platform: voss
    console: "03"        # -> ssh admin:7003@tsserver
```

The tool SSHes to the terminal server, answers the switch's own console login
(including the ERS `Ctrl-Y` gate) with the switch credentials, and then runs
the normal collection over that console session. If the console server uses a
different account than the switches, set `SM_CONSOLE_USERNAME` /
`SM_CONSOLE_PASSWORD`.

### Profiles (`profiles.yaml`)

A profile bundles what one recurring scenario always needs - inventory, output
directory, collection settings, target switch - so "scenario A" is one load
instead of six prompts. Menu option `p` loads or saves them; on the command
line, `--profile NAME` applies one (explicit flags always win), including with
`--menu`, where the whole profile is applied to the session.

**Profiles never hold credentials**, and since 2026-12-08 (**D47**) that is the
file format rather than a habit: one key list governs both ends, so a key
nobody knows is refused on the way in *and* on the way out, and nothing is
written when it is. Before that the writer accepted anything the caller handed
it, which was also a way to write a profile the reader then refused - and it
refuses the whole file, taking every other profile in it down.

Every path in a profile is relative to `profiles.yaml` itself, so a profile
works from any working directory:

```yaml
profiles:
  site-a:
    inventory: inventories/site-a.yaml
    output_dir: output/site-a
    new_switch: leaf-a-01
    save_raw: true
    split_by_location: true
    location_groups:
      Frankfurt: [gx-11, gx-12]
```

## Credentials

Credentials are **never** stored in config files. Resolution order:

1. Environment variables `SM_USERNAME` / `SM_PASSWORD`
   (and optionally `SM_DVR_USERNAME` / `SM_DVR_PASSWORD` if the DvR controllers use a
   different account — otherwise the switch credentials are reused),
2. interactive prompt.

```bash
export SM_USERNAME=readonly
read -s SM_PASSWORD && export SM_PASSWORD
```

Authentication failures are **not retried** to avoid account lockouts.

## Legacy SSH on old ERS gear

Old ERS/BOSS switches only offer SHA-1 key exchange, CBC ciphers and
`ssh-rsa`/`ssh-dss` host keys. The tool handles this out of the box
(`ssh.legacy_algorithms: true`, the default):

* the legacy algorithms are **appended** to paramiko's client preference
  lists at runtime — modern algorithms keep priority, so VOSS switches and
  DvR controllers negotiate exactly what they would anyway; only servers
  that offer nothing better fall back to the legacy set,
* `requirements.txt` pins `paramiko>=3.4,<4` because paramiko 4.x removed
  `ssh-dss` host-key support, which the oldest ERS boxes still present.

Everything happens inside the tool's own Python environment (your venv's
paramiko does its own crypto — RHEL system-wide crypto policies and the
OpenSSH client config don't apply to it). No root access, no OS changes, no
device changes and no multi-user settings are needed; a plain user account
on a RHEL 8/9 host is enough.

A device that still can't connect is reported as **UNREACHABLE** (console +
Summary + Issues) and the audit simply continues with the remaining
switches — one dead box never aborts the run.

For the full picture of the session layer — the Ctrl-Y login gate on ERS, the
`enable`/paging phases, retries and the circuit breaker, every place the two
platforms diverge, and a symptom-to-fix decision tree — see
**[docs/CONNECTIONS.md](CONNECTIONS.md)**.

## Usage

Two interfaces over the same code: a menu for working through a migration, and
flags for scripting it.

### Interactive menu (default)

Run it with no arguments and you land in the toolkit menu:

```bash
switch-migrator                      # or: switch-migrator --menu
switch-migrator -c other.yaml -i site-b.yaml        # menu, pre-loaded
```

With no `-c`/`-i`/`-o` it uses the home directory's files, from whatever
directory you started it in (`--where` prints which).

```
╭─ switch-migrator ───────────────────────────────╮
│ Home:      /etc/switch-migrator                 │
│ Config:    config.yaml                          │
│ Inventory: switches.yaml                        │
│ Switches:  12 selected of 12                    │
│ Output:    output                               │
│ Data:      collected 14:03:11 (12 switch(es),   │
│            incl. fabric, running-config, MACs)  │
╰─────────────────────────────────────────────────╯
  1  Select switches       pick targets from the inventory or add them by hand
  2  Collect from devices  connect once; all outputs below reuse this data
  3  Audit vs fabric       compare every VLAN against the DvR fabric state
  4  Inventory report      port/MLT/VLAN state only, no fabric comparison
  5  Migration sheets      cabling + engineering sheets (+ the plan) + MAC-check commands
  6  Config extract        neutralized VOSS config / generated ERS->VOSS draft
  7  Everything            run 3-6 in one go with the collected data
  8  Snapshot              save this session's data, or load an earlier one
  9  Dry run               list every command a collection would send
  l  Command catalogue     every command the tool can send at all, and what for
  d  Changes since plan    old switches now vs the snapshot the plan was made from
  h  Health check          go/no-go before the window: what is already broken?
  k  Check new-switch config  before the paste: does it fit? after: did it take?
  m  Generate MLT blocks   new switches' MLT config from a filled-in cabling sheet
  v  Verify migration      after the window: check every re-patched link
  c  Compare MAC snapshots two saved MAC folders, by MAC - connects to nothing
  a  Anonymise captures    a raw-capture folder, made safe to send - same column widths
  b  Handover bundle      one folder with every output and an index to hand over
  s  Settings              output directory, offline replay, manifest, target switch
  0  Quit
```

The menu holds a **session**: devices are collected **once** (option 2, which
asks whether to include fabric state, running-config and MAC tables), and every
output afterwards is produced from that same data — switching between use cases
costs no further SSH round-trips. Options that need data you didn't collect say
so instead of silently producing empty columns.

A few behaviors worth knowing:

* **`x` aborts anything.** At any prompt, `x` (or Ctrl-C) abandons the current
  action and falls back to the menu. A stray Enter at the menu re-shows it —
  quitting is an explicit `0`/`q`, or **Ctrl-C at the menu itself**, where
  there is no action left to abandon.
* **Tab completes paths.** Every file/directory prompt has readline tab
  completion.
* **Default inventory.** With no `-i`, the config's `inventory:` key (or a
  `switches.yaml` beside the config) is picked up automatically.
* **Credentials are checked first.** Before the full collection, one quick SSH
  login against one device verifies the credentials — wrong ones fail in
  seconds and can be corrected on the spot, instead of costing a read-timeout
  per device (they are never blindly retried, so no lockout risk).
* **Every collection is auto-snapshotted** to
  `<output>/snapshots/snapshot-<stamp>.json` (toggle in Settings). A crash
  costs nothing: option 8 lists the snapshots and reloads one by number.
* **The AixBOMS export is asked for once.** Options 5 and 7 ask for it right
  after the new switch names and before the plan questions, and the answer is
  kept for the session (a blank skips it, and the plan then places on the old
  pair's name as it always did). Unlike `--aixboms`, a file the menu cannot
  read is reported and the action goes on - a menu is a conversation, and the
  next prompt can correct it. See
  [the cabling documentation](#the-cabling-documentation---aixboms).

**All command-line flags below keep working unchanged** — the menu is an extra
entry point, not a replacement, so existing scripts and cron jobs are unaffected.

### Command line

```bash
# Where it will read its files from and write its reports to (reads nothing else)
switch-migrator --where

# Standard audit: inventory file + Excel report + console summary
switch-migrator -c config.yaml -i switches.yaml

# The three steps as verbs
switch-migrator collect -i switches.yaml
switch-migrator plan -i switches.yaml --new-switch leaf-a,leaf-b
switch-migrator verify cabling.xlsx

# A couple of switches without an inventory file (NAME:PLATFORM[:HOST])
switch-migrator -s old-access-01:ers -s old-agg-01:voss:10.1.1.20

# CSV export, raw CLI capture, and the detail tables on the console
switch-migrator -i switches.yaml --csv --save-raw -v

# Replay a --save-raw capture instead of touching any device
switch-migrator -i switches.yaml --offline output/raw

# Isolated environment: state report only, no fabric to compare against
switch-migrator -i isolated.yaml --no-fabric

# The new device's config, from the old one
switch-migrator -i switches.yaml --extract-config

# The migration paperwork, one cabling tab per site
switch-migrator -i switches.yaml --migration-sheets --new-switch new-sw-01 \
                --extract-config --split-by-location

# Collect once; rebuild any report from the snapshot later, no SSH
switch-migrator -i switches.yaml --migration-sheets --save-snapshot
switch-migrator --from-snapshot output/snapshot-20260812-140311.json \
                --migration-sheets --csv
# A snapshot holds what the devices said, not the config you read them with:
# fix core_switch_patterns / unused_after_days / the I-SID offsets and re-run
# the line above. No switch is touched and the plan changes accordingly.

# The migration night
switch-migrator -i switches.yaml --health-check          # before: go/no-go
switch-migrator --generate-mlt cabling.xlsx              # during: MLT config
switch-migrator --verify-migration cabling.xlsx          # after: every link

# For a change board: what would be sent (connects to nothing), and
# afterwards, what was sent and how it went
switch-migrator -i switches.yaml --dry-run
switch-migrator -i switches.yaml --manifest
```

## What the tool produces

Four kinds of output, each behind its own flag. All of them work with
`--offline` / `--save-raw` and from a snapshot, so nothing here needs a second
trip to the devices.

### Migration sheets (`--migration-sheets`)

Adds the two worksheets you take into the migration window, plus a commands
file. Every port gets a **sequential migration ID** (`P0001`, …) assigned across
the whole run — the key that ties both sheets together when several old
switches consolidate onto fewer new ones.

* **Cabling** — the installer's sheet, the one that goes to the rack, **on
  paper**: it prints on **A4 landscape at full size** (the ten columns are
  sized to fill the page, nothing is shrunk), the header row on every page,
  **one page per old switch**, rows tall enough to write in, and on every page
  the file, the tab, the print date and "page x of y". Every port of the old
  switches, in **faceplate order** (`1/2` before `1/10`):

  | Port ID | End device | **Rack (old)** ✎ | Old switch | Old port | **Rack (new)** ✎ | **NEW switch** ✎ | **NEW port** ✎ | **Done** ✎ | **Notes** ✎ |
  |---|---|---|---|---|---|---|---|---|---|

  ✎ = written by hand: shaded, unlocked, stored as text (so `1/7` stays a port
  and never becomes a date). **End device** is the LLDP neighbour plus the
  port's configured name when it says something else (`fw-dc2-01 "fw-dc2-01
  ethernet1/7"`) — often the only identity a device without LLDP has. The racks
  are empty: no switch knows which rack it is in. **Notes** comes pre-filled
  where the installer has to know something ("stays - the new switch has its
  own uplinks", "not moving: looks unused - check nothing is plugged in", "link
  was down on the old switch - check the cable"); those rows are shaded grey or
  yellow. A fibre or DAC link that moves says what its new port needs ("new
  port needs 10GBASE-SR SFP+"): the module the old port held. Copper says
  nothing, and neither does a copper SFP pinned onto a new RJ45 port.
  **Under the rows, on a page of its own: Modules to bring** - each module,
  how many, for which new switch and which Port IDs, with a *Packed* box to
  tick. Links whose media nobody read are counted on a line of their own, so
  the list is never quietly short. Reading the sheet back stops at that title.
* **Engineering** — the engineer's sheet: **the same rows, in the same order,
  starting with the same ten columns**, so the planner and the installer point
  at the same row and read the same words. In Excel those ten columns look the
  row up on *Cabling* by Port ID — the installer writes on Cabling, and
  Engineering always shows it; sorting or filtering either tab never mixes rows
  up. Then what has to end up configured:

  | | Columns |
  |---|---|
  | The link | Usage, Why (the evidence), Type (access / mlt / uplink / vIST), Neighbor (LLDP) |
  | The aggregation | Old MLT ID, **LACP** (did the old MLT run it), **NEW MLT ID** ✎, Plan note |
  | What it carries | **VLAN → I-SID** — `695->2500695 (u), 110->10110 (t)`: VLAN, I-SID and tagging in one cell, exactly what the new port gets (an MLT member: the MLT's services). `(nothing read)` when no source said. |
  | Evidence for the check | MAC addresses, Media (and the module) |

  Nothing is said twice: the old flat VLAN / I-SID / tagging columns repeated
  the VLAN → I-SID cell. The new MLT's name follows `plan.mlt_name`, so it is
  not a column. A row with a VLAN whose I-SID nobody resolved (`250->?`) is
  shaded yellow: a decision to make before the window.

  Reading the file back (`--verify-migration`, `--generate-mlt`, `--pins`)
  joins the two tabs by Port ID; the installer's columns are
  always taken from Cabling. A CSV export reads back the same way: next to
  `cabling.csv` the tool reads `engineering.csv`. A sheet written by an older
  build (everything on one Cabling tab) is still read.
* **`migration-commands-<stamp>.txt`** — per-port
  `show interfaces gigabitEthernet fdb-entry` commands to run on the **new**
  switch (each annotated with the Port ID, the
  old switch/port and the MACs to expect), a post-migration state overview, and
  — when combined with `--extract-config` — the neutralized device config ready
  to copy. With `--plan` the new port is written into each command and the
  checks are grouped by the new switch they run on; a link the plan could not
  place keeps `<NEW-PORT>` under its own heading. `--verify-migration` does the
  same check and reads the sheet's edits as well — this file is the hand
  fallback for a switch the tool cannot reach.

MAC addresses are capped at 10 per port with a `(+N more)` note. Pass
`--new-switch NAME` to name the target device in the commands file;
`--new-switch a,b` names several and turns the sheet's **NEW switch** column
into a dropdown of exactly those, so a target is picked rather than typed.

Every tab prints on A4 landscape, fit to width, the header row repeated on every
page, with a page break whenever the old switch changes, so no rack's rows
straddle two sheets of paper. The Cabling tab needs no fitting: its columns are
sized to the page.

#### VLAN → I-SID, and tagged vs untagged

The Engineering tab carries the link's VLANs and I-SIDs as **pairs**, not as
two independent lists - for an MLT member, the MLT's (what the new MLT gets):

```
735->2500735 (u), 100->2500100 (t), 174->(local), 2200->?
```

* `(u)` untagged, `(t)` tagged, `(t+u)` a c-vid that also takes the port's
  untagged traffic (VOSS flex-UNI).
* `(local)` — a VLAN with no fabric service by design; `(excluded)` — matched
  `excluded_vlans`; `?` — the tool looked and found nothing. **A VLAN is never
  dropped for want of an I-SID**: a question mark is a task, a blank cell is a
  trap.
* Untagged first, then by VLAN id. This one cell is the whole statement: the
  reader takes VLANs, I-SIDs and tagging from it, so there are no flat VLAN /
  I-SID / tagging columns beside it to disagree with it.

Tagged-vs-untagged is what you actually configure on the new switch
(`c-vid <vlan> port …` versus `untagged-traffic port …`), so it matters more
than a bare PVID number — which a flex-UNI leaf does not really have. It can
only be read from the device's **running-config**, so `--migration-sheets`
pulls it as well (one extra command per device). Without it the tagging columns
stay empty rather than being guessed, and the **Coverage** sheet says so.

#### Is my data actually complete? (the Coverage sheet)

Several sources are optional — a release that rejects `show vlan members`, a
run without the running-config — and the sheet still comes out looking
finished, just with thinner VLAN columns. The **Coverage** sheet makes that a
number: per switch, how many ports have VLANs, I-SIDs and tagging at all, which
sources answered and which did not. Every row also carries a **VLAN source**
column, so an empty cell can be told apart from an unknown one.

Check it before the window. It is the sheet that would have caught a cabling
sheet reaching a data centre short of VLANs nobody knew were missing.

#### Is this port actually used?

Link state alone can't answer that — a momentarily-down MLT member looks exactly
like a dead port. Both sheets therefore carry a **Usage** column and the
**evidence** behind it, combining three signals that say something about *time*:

* **how long** the port has been in its current state (the `DATE` column of
  `show interfaces gigabitEthernet state`),
* whether it has **ever passed traffic** (interface counters, read together with
  the switch uptime — `0 packets` is only trusted on a long-running box),
* whether it belongs to an **MLT that is still forwarding**.

| Class | Meaning |
|---|---|
| `IN USE` | link up, or MACs learned |
| `IN USE - degraded` | down member of a still-forwarding MLT — a **fault on a live cable**, never filtered away |
| `UNCERTAIN` | down, but has passed traffic or went down recently (server reboot, link flap) - or nothing says since when, but a port name or an LLDP neighbour points to a device |
| `LIKELY UNUSED` | down longer than the threshold, but the counters can't be trusted - or nothing says since when and nothing on the port names a device (every down ERS port has no date) |
| `UNUSED` | down long, zero counters over a long uptime, or admin-disabled |

Nothing is ever silently dropped: likely-unused ports stay on the sheet and just
sort to the bottom, so the techs work top-down. The threshold is
`unused_after_days` in `config.yaml` (default 30).

VOSS has **no** `show mac-address-table`; the forwarding database is read with
`show interfaces gigabitEthernet fdb-entry`. The bare form (whole box, one
command) is tried first, and releases that insist on a port argument fall back
to querying only the ports that are operationally **up**. ERS/BOSS uses the
classic `show mac-address-table`.

### Planning the new ports (`--plan`)

```bash
# collect once (or plan from a snapshot as often as you like, no SSH)
switch-migrator -i old-switches.yaml --plan --new-switch leaf-01,leaf-02 \
                --new-ports 52 --new-uplinks 4
# changed some ports by hand in the sheet? plan again around them
switch-migrator --from-snapshot output/snapshot-<stamp>.json --plan \
                --new-switch leaf-01,leaf-02 --pins edited-cabling.xlsx
```

`--plan` decides where every old link goes and pre-fills **NEW switch / NEW
port** on the Cabling tab and **NEW MLT ID** on the Engineering tab (the name
follows `plan.mlt_name`), with a **Plan note** saying which rule placed it. It is the rule the planners used by hand:

* **Dual-homed** — real MLTs, and an old SMLT across a vIST pair — from
  **port 1 upward, at the same port number on both new peers**. Two links per
  side take consecutive ports. The MLT id is **4xx of the first port** (1/1 →
  MLT 401) and the name comes from `plan.mlt_name` (default
  `f{slot}{port:02d}`: 1/1 → `f101`, 1/10 → `f110`). The port is zero-padded
  because that is how the DC writes it (C6: port 1/1 is MLT 401, name `f101`).
* **Single-homed** from the **last access port downward**, on the **side it
  came from**: what was on the first switch of an old vIST pair goes to the
  first new peer, the second to the second — so an HA pair (two firewalls,
  two NICs of a server) that was split across the old pair stays split. On a
  stack only a device whose name is on two units keeps a side (odd units →
  first peer); everything without a side is balanced so both peers fill
  equally. A full side spills to the other peer, flagged.
* The **last N ports** (`--new-uplinks`) are the fabric uplinks and are never
  planned. Uplinks to the core and the old vIST link do not move.
* **Unused ports** are not planned but stay on the Cabling tab, shaded, with
  "check nothing is plugged in"; **uncertain** ports are planned and flagged.
* `--new-switch A,B,C,D` is **two pairs, and the work is split evenly across
  them** — four old switches replaced by two new pairs put half on each.
  The halves follow the **racks**, not the port numbers: the attachments are
  walked in locality order and each pair takes its balanced share, so the
  devices that hung off one old pair stay on one new pair and an installer
  walks one rack at a time. The split is named once in *Plan notes* so it can
  be checked against the floor plan. Locality is read from `Link.location`,
  filled from the end device's real rack when `--aixboms` is given, and from
  the old vIST pair otherwise — right while the new leaves go where the old
  ones were. The share is a preference, not a cap: a group too big
  for its share still falls through to the other pairs, and what fits nowhere
  is reported, never squeezed in.
* **A new switch that is already in service** — devices on it already, rather
  than fresh from ZTP — is planned around with `--read-new-switch`. It reads
  the switches named by `--new-switch` and treats a port that already has
  something on it as unavailable, exactly like a reserved uplink, so the sheet
  never sends an installer to a port with a cable in it. The Plan tab's Free
  column counts them and *Plan notes* names the switches it planned around.
  A port counts as in use when it is connected, already carries an I-SID, or
  auto-sense is holding it — the same signals `--preflight` warns about per
  port, so the two cannot disagree. It is read-only and **optional**: without
  the flag, and for any switch that cannot be reached, the plan is exactly what
  it was, and *Plan notes* says which switch it could not read rather than
  letting silence read as "that one is empty".
* **One model per run.** `plan.ports` / `plan.uplinks` / `plan.media` apply to
  every switch on `--new-switch`. The new switches of a window are the same
  model, so this is the shape of the work rather than a limitation; a second,
  **smaller** model would be caught by `--preflight` against the real device,
  by port name, in prep and before any paste. A larger one is not caught: every
  planned port exists on it, and it is simply under-used.
* **Mixed media** (`plan.media`): the **module belongs to the end device**.
  A link that sat in a module - fibre, DAC, a copper SFP - gets an SFP port
  and the same module again (10G SR before, 10G SR after); a fixed copper
  port gets an RJ45 port. The rules above apply inside each block. VOSS names
  the module and media; on ERS `show interfaces gbic-info` says which ports
  hold a module, and every other port is fixed copper. If that could not be
  read, the ERS links are planned as copper and *Plan notes* says so once.
  When RJ45 runs out the link is *no room*: a free SFP port with a 1000BASE-T
  module would take it, and a copper SFP's device fits an RJ45 port without
  its module - both are a pin you set, not a guess the planner makes.
* The same input always gives the same plan (old switch, then old port, in
  faceplate order). The sheet stays editable: `--pins SHEET` keeps every NEW
  switch/port a human changed and plans the rest around it.

A server teamed across two switches **without** LACP looks to the switch like
two servers; the plan lists such candidates under *Plan notes* - the same
neighbour name on both sides of the old pair (or on two stack units), carrying
the same VLANs - and keeps one leg on each new peer. A device's data port and
its management port share a name but not their VLANs, and are not listed.

The plan's own tabs: **Plan** (how full each new switch is - per media on a
mixed model - and which modules its new ports need: `14x 10GBASE-SR SFP+,
2x 40GbCR4` - the list to pack) and
**Plan notes** (problems, links that did not fit, hints, every flagged link).

Because the NEW columns now hold the *plan*, the cabling sheet has a **Done**
column. Once anybody ticks it (`x`, `yes`, `✓`), `--verify-migration` checks
the ticked rows and leaves the rest *pending* — a run in the middle of the
window no longer fails every link that has not moved yet. Nobody ticked
anything: the sheet is read as before.

#### The config for each new switch

Every `--plan` run also writes `config/new/<new switch>.cfg`: what has to be
pasted on that switch, on the **new** port numbers, in the order the switch
prints its own config.

* **Auto-sense off** — `no auto-sense enable` on every port the file touches,
  one block per run of ports, **only when `plan.auto_sense_off: true`**. Off by
  default since D36: the DC runs without auto-sense (it is on during ZTP only,
  then switched off by hand), so on a real switch the line is noise on every
  port, and the production captures do not carry it. Turn it on for a site or a
  run where a switch may still be in auto-sense - a port left in it refuses to
  become an MLT member, which is a refused line on the night (9.4 lab).
* **MLTs, member ports first** — one group per MLT, in the order the DC's own
  paste has them: each member port's full block, then the `mlt`/`interface mlt`
  block. That order is deliberate; see the member-port block below.
  `mlt 4xx enable name "<name>"`, `mlt 4xx member …` for a static MLT,
  `mlt 4xx encapsulation dot1q` when it carries c-vids, and `interface mlt`
  with `smlt` (when the switch has a peer), `lacp enable key 4xx` only where
  the old aggregation ran LACP, and `flex-uni enable`. An LACP MLT gets no
  member line: its ports join from the port side. The file ends its port part
  with **`lacp enable` in global config** - a fresh switch has LACP off, and
  without it no port runs LACP. The one global line the file sets; an LACP
  SMLT's `lacp smlt-sys-id` belongs to the vIST pair and is named in the header
  instead.
* **An MLT member port** — the twelve lines the DC pastes (C6, D36), in one
  block, not two: the old port's name, **`no flex-uni enable`** (an MLT member
  carries no UNI of its own - the I-SID binds to the MLT), `encapsulation
  dot1q`, `untagged-frames-discard` **only when the MLT carries tagged
  traffic**, `default-vlan-id 0`, `no shutdown`, `lacp key <4xx> aggregation
  enable timeout-time short` + `lacp enable` on an LACP MLT, and the
  `plan.mlt_member_lines` hygiene set. `no flex-uni enable` is why the member
  ports come before the `mlt` block: a port that still has flex-UNI on cannot
  join.
* **A plain port** — one block, not two phases: `encapsulation dot1q`
  (unconditional - a flex-UNI port needs it to take any c-vid, and it is
  harmless on an untagged one), `untagged-frames-discard` only when the port
  carries tagged traffic, `default-vlan-id 0`, the old port's name, `flex-uni
  enable`, `no shutdown` (`shutdown` if the old port was admin-down) and the
  `plan.port_lines` hygiene set.
* **The `y` after a prompt** — some of those hygiene lines are questions:
  `no spanning-tree mstp force-port-state enable` answers
  `Are you sure you want to continue (y/n) ?`, and the CLI eats the **next
  pasted line** as the answer. The generator writes the bare `y` itself
  (`standard.with_confirmations`), so do **not** put it in your own
  `port_lines`/`mlt_member_lines`. `--check-config` knows a `y` is not a
  statement and never reports it as MISSING.
* **I-SID services** — `i-sid <id> elan` with `c-vid <vlan> port|mlt …` for
  tagged and `untagged-traffic port|mlt …` for untagged traffic, taken from
  the old port's VLAN bindings (the running-config says which is which), **one
  port per line**: a switch refuses a whole line when one port of it does not
  fit. A VLAN that was both tagged and the native VLAN on the old port becomes
  the c-vid only, named under PROBLEMS - a switch refuses a c-vid and untagged
  traffic of one I-SID on one port.

The I-SID per VLAN: your `isid_conventions.explicit` decision, else the I-SID
the old switch or the fabric already uses, else a commented-out `[REVIEW]`
block plus `<switch>.isid-decisions.txt` — never a guess. VLANs 1 and 31 and
`excluded_vlans` are never configured.

**Not in the file, on purpose:** everything ZTP set (domain, DNS, syslog, SSH,
SNMP, mgmt), the vIST and the NNI uplinks. There is no code path that could
emit them. The single global line it does write is `lacp enable`, and only
when the file has LACP MLTs.

**Nothing is marked `[UNVERIFIED]` any more** (D36). The last one was
`untagged-traffic mlt …`, and capture C6 carries it verbatim from a production
switch, so every line the generator writes is now either in a production
running-config or was pasted on a 9.4 lab switch
(`tests/fixtures/voss_94_lab3`). Ports whose old tagging
is unknown, and a port that would get two untagged services, are named under
PROBLEMS. Edit the sheet, re-plan with `--pins` (from the snapshot, no SSH) and
the configs follow.

Only the flex-UNI (I-SID) form is generated so far; platform-VLAN config for
the cases where you choose it is not built yet.

### The cabling documentation (`--aixboms`)

```bash
switch-migrator -i switches.yaml --plan --new-switch new-a,new-b \
  --aixboms exports/vsp-8404.csv
```

AixBOMS is the cabling documentation, and it has no API (D5) - so the input is
the CSV or XLSX a person exports. `--aixboms` takes a file or a folder of them
and is repeatable. It answers three things no switch can:

1. **which rack the far end of each link is in**, which is what `--plan`
   balances the new pairs on (D26). A place reads
   `<building><floor+room>.<rack>[.<rack unit>]` - `zx-31.ua12.r1` is a height
   in rack `ua12`, room 31 of building `zx` - and the **rack** is the locality
   group, because that is what a technician walks to. The height is dropped
   (two devices in one rack are one walk) and the room is never the group (one
   room can be 200 m² or more). The groups are then walked in the order the DC
   is laid out: it is built like a table, the **letters of `ua12` are the row**
   of racks and the number is the position along it, so the row sorts first and
   the number second - "near each other in the `u*` row is more important than
   the numbers" (R24). Two rooms never interleave, because the room leads the
   name. Without an export the group is the OLD vIST pair's name - a free and
   usually exact proxy, and wrong exactly when the new leaves do not go where
   the old ones were;
2. **which rack the old switch itself is in** - the Cabling tab's `Rack (old)`
   cell, which has always been blank because no switch knows. It stays
   editable;
3. **what the documentation thinks is plugged in**, reconciled against what the
   switch says - **in both directions**.

**The export is not a list of links.** The first real one held 170 rows for 16
links: the tree is repeated from each level (chassis, slot, port) and a fibre
link is two strands with a row each, so every link arrives **six** times; 72
further rows are the containment tree and 2 are chassis-level cables (the
console and the OOB management port). The importer collapses all of that, and
reports what it could not place rather than dropping it.

**Both directions, because either source can be the one that is short.** On the
first switch that had both, AixBOMS was missing 6 of the 18 ports the switch
itself showed a server on, and documented 2 the switch showed nothing on. The
statuses:

| Status | What it means | What to do |
|---|---|---|
| `AGREE` | both sources name the same device | nothing |
| `SWITCH ONLY` | the switch has a device on the port; the documentation has no row for it | check it is not missed - it still gets planned like any other link |
| `DOC ONLY` | the documentation has a cable; the switch shows nothing on the port | verify at the rack. The finding names the patch cable number |
| `CONFLICT` | LLDP's sysname and the documented device are different hosts | resolve before migrating |

A `CONFLICT` is raised **only** against LLDP's sysname. A port's configured name
is a free-text label the DC writes (`Qielz_lli7484-yx-92_Mfiht`), not a
hostname, so comparing it with a documented hostname would mark every port a
conflict and bury the real ones; it is printed in the detail for a person to
judge instead. A short LLDP name and a documented FQDN of the same host agree.

A switch the export does not cover is named once, not once per port: an export
is of one switch or one rack, and a switch that is not in it has not had every
cable undocumented - it has not been exported.

Where it shows up:

* the run prints the counts and every disagreement (the first eight of each);
* `aixboms-<stamp>.txt` in the output folder holds all of it - the links as
  read, the disagreements, the export's own problems and every unplaced row;
* the **Cabling** tab's `End device` prefers the documented name (D6: AixBOMS,
  else LLDP, else the port name) and keeps the switch's own view beside it when
  it differs, so a wrong label is visible on the paper. `Rack (old)` arrives
  filled. **No new columns** - it is A4 installer paper;
* the **Engineering** tab gains one `AixBOMS` column carrying the status and
  its detail (D6 puts the reconciliation there). It is written, never read
  back: it is derived from the export each run.

A file that cannot be read **stops the run**. That is deliberate, and it is the
D36 lesson: a run that went on without it would produce a plan that looks
located and is not.

**Not built yet.** A channelised port (`2/1/1`) has no known AixBOMS spelling -
`s<NN>x<PP>` has no third level - so such a port reconciles as `SWITCH ONLY`
rather than being quietly matched to `2/1`. No real `.xlsx` export exists, so
the XLSX reader is tested against a workbook of the same columns, not against
AixBOMS. And nothing is written back, by decision: the Cabling tab already *is*
the list of what to change in AixBOMS, and the DC techs who maintain it own
that tool and have their own process, so a second sheet was dropped rather than
deferred (D38). The patch cable numbers are read and land in the report file;
whether they also belong on the Cabling tab - which is full at ten columns on
one A4 page - is written up as idea I1 in [IDEAS.md](IDEAS.md).

### Splitting the cabling sheet by location (`--split-by-location`)

Switch names carry the site in their prefix, so the cabling sheet can be split
per location without anyone maintaining a second list of which box is where.
Each site's technicians then get a worksheet with only their own links on it.

Configure the sites once:

```yaml
locations:
  patterns:                       # first match wins
    "gx-11-*": "Frankfurt DC1"
    "gx-12-*": "Frankfurt DC2"
    "mu-*": "Munich"
  fallback_segments: 2            # unmatched: gx-11-s72-p1 -> "gx-11"
  groups:                         # which sites share one worksheet
    Frankfurt: ["Frankfurt DC1", "Frankfurt DC2"]
```

then `--split-by-location` turns the single **Cabling** sheet into one per
group:

```
Cabling sheet split by location:
  Frankfurt: gx-11-s72-p1, gx-11-s74-wu, gx-12-s01-p9
  Munich: mu-01-a
```

A location that is in **no** group gets its own worksheet, so *"separate
everything"* is the behaviour you get by writing no groups at all. To scope one
window differently without editing the config, `--location-group` replaces the
groups for that run (repeatable):

```bash
switch-migrator -i switches.yaml --migration-sheets \
    --location-group 'Frankfurt=Frankfurt DC*' --location-group 'South=Munich'
```

Two deliberate choices:

* **No combined sheet is written alongside the split ones.** This is a document
  people write into by hand — if a link appeared on both a per-site tab and an
  all-sites tab, two technicians could fill in two copies of the same row and
  one set of answers would be lost. Every link is on exactly one sheet.
* **The split keys on the OLD switch name**, because that is the only thing
  that exists when the sheet is written — the NEW columns are what gets filled
  in afterwards.

Only the Cabling and Engineering tabs are split. The audit tables, the plan,
the health check and the verification stay whole.

### Config extraction (`--extract-config`, VOSS)

Pulls each VOSS switch's `show running-config` and writes a **neutralized,
migration-ready extract** to `<output>/config/old-1to1/<device>.cfg` for review before
you build the new device. It keeps the **port / MLT / VLAN / I-SID** banner
sections verbatim and drops everything else, so:

* **no secrets, no addresses, no fabric identity** — SNMP, RADIUS/TACACS,
  SSH/cert, syslog/NTP, boot flags and the SPB/IS-IS core identity (nick-name,
  system-id, manual-area) are printed in sections this file never keeps, and
  that is checked over every VOSS capture in the repository rather than argued
  from the mechanism. Two things the mechanism did **not** cover, found by
  auditing the claim on 2026-12-06 (**D46**): VOSS prints `interface
  mgmtEthernet mgmt` inside `PORT CONFIGURATION - PHASE II` and an addressed
  VLAN interface inside `VLAN CONFIGURATION`, both kept sections — so those are
  now dropped by name and listed in the header's `LEFT OUT`;
* **but not anonymised** — it keeps, deliberately, the names a person typed:
  the source switch in its header, and every port, MLT, VLAN and I-SID name in
  its body. One of this repo's own captures has a port named after the
  neighbouring switch. Run `switch-migrator anonymize` before the file leaves
  the building; the header says so too;
* **model-agnostic** — keys on the config's own section banners, so a flex-UNI
  leaf, a traditional `vlan i-sid` BEB, a BCB (almost nothing to keep) or an
  isolated VLAN-only box all work;
* **annotated, not paste-ready** — fabric uplink ports (those running IS-IS) get
  a `# [REVIEW]` marker, and the header lists the sections that were present but
  omitted so you remember to configure them separately;
* **nothing ZTP already did** — lines a ZTP'd switch already has (the SPB
  B-VLANs) or that name the old hardware's ports (`vlan members remove 1
  1/1-1/48,…`) are left out and listed under `LEFT OUT` in the header instead.
  The port numbers that remain are the old switch's: right for a 1:1
  replacement on the same model; for a move or a consolidation use `--plan`.

It works with `--offline`/`--save-raw` like everything else.

**ERS → VOSS (generated draft).** For an **ERS** switch, `--extract-config`
instead *generates* a best-effort VOSS **flex-UNI** config from the ERS L2 model
and writes two files:

* `<device>.cfg` — each VLAN becomes an `i-sid <isid> elan` with
  `c-vid <vlan> port …` (tagged members) and `untagged-traffic port …` (PVID
  members); access ports get the flex-UNI boilerplate. Stack unit 1's access
  ports keep their number as `1/N`; another unit, or a port above the access
  range (set `plan.ports` / `plan.uplinks`, else 48 is assumed), is flagged
  `# [REVIEW]`, never renumbered by guess. It is clearly labelled a **DRAFT** with a "YOU MUST VERIFY" header
  (tagged-vs-untagged, uplink/MLT handling, and the untranslated config).
* `<device>.isid-decisions.txt` — the **I-SID decision worksheet**: because
  several offsets run in parallel (`2500000/2510000/2700000/2710000`),
  `offset + VLAN` is ambiguous, so any VLAN the fabric didn't confirm is listed
  with all candidate I-SIDs plus an `isid_conventions.explicit` snippet whose
  lines are commented out with an `<ISID>` placeholder — nothing is pre-filled,
  so pasting it unread cannot pick an I-SID for you. Uncomment, fill in, re-run,
  and those VLANs resolve. Until then the
  service block is emitted **commented-out** with a `# [REVIEW]` marker — never a
  guessed I-SID.

I-SID resolution order is: excluded → your explicit decision → fabric-confirmed
(from the audit) → REVIEW placeholder.

### Inventory mode (`--no-fabric`)

For isolated environments whose VLANs and I-SIDs are intentionally **not** in a
fabric, `--no-fabric` turns the tool into a pure state report: it collects
ports, MLTs, IST/vIST and VLANs (with each VLAN's configured **member ports**)
from every switch and renders **Summary**, **VLANs**, **Ports**, **MLTs** and
**Issues** — no DvR controllers are contacted and the *VLAN vs Fabric* and
*Fabric I-SIDs* tables are omitted. No `dvr_controllers` or `isid_conventions`
are required in the config.

## The migration itself

The audit tells you whether the configuration lines up. These three answer the
questions asked on the night.

### Before: what changed since the plan? (`--changes-since`)

```bash
# right before the window, against the snapshot the plan was made from
switch-migrator -i old.yaml --migration-sheets --changes-since output/snapshot-<plan>.json
# or between two snapshots, with no device touched
switch-migrator --from-snapshot today.json --changes-since snapshot-<plan>.json
```

A plan is made days before the window, and the estate does not wait: a server
is patched into a free port, another is switched off, a trunk gets a VLAN. The
**Changes Since Plan** sheet lists, per old switch and port, what differs from
the snapshot the plan rests on. Warnings are what the plan does not know: a
port that came up (not in the plan), one that went down, another LLDP
neighbour, a device whose learned MACs have nothing in common any more,
changed VLANs, changed or removed MLTs, removed VLANs. Added VLANs and admin
changes are notes. MACs are only compared when neither list was cut at
`mac_cap`. Re-plan with `--pins` from the edited sheet when something here
matters.

### Before: health check (`--health-check`)

A different and more urgent question than the audit's: **is anything already
broken that the migration would make worse**, or that would hide behind the
migration and get blamed on it afterwards?

| Verdict | Meaning |
|---|---|
| `BLOCK` | do not start; fix this or re-plan the window |
| `WARN` | start, but know about it |
| `UNKNOWN` | the switch did not say enough to judge |
| `OK` | nothing found |

What blocks: an unreachable switch, no readable port state, a **degraded MLT**
(running on one leg — the first cable you unplug is an outage, not a re-patch),
a **down vIST** (the SMLT pair is not a pair right now), lost uplink
redundancy, and VLANs with nowhere to land in the fabric. What warns: an MLT
that is already fully down, ports the usage classification flagged as a fault
on a live cable, session problems that make the collected data less
trustworthy.

Every check is derived from the state the normal collection already gathers —
**no extra command is sent to any device** — so it costs nothing on top of the
audit you were running anyway. A `BLOCK` sets exit code 1, so a change pipeline
can gate on it.

### During: MLT blocks (`--generate-mlt`)

Reads the filled-in cabling sheet and emits the aggregations to create on the
new switches, in the two sections a VOSS box prints in its own
`show running-config`:

```
interface GigabitEthernet 1/11
no auto-sense enable
exit
...
mlt 35 enable name "MLT035.srv"
mlt 35 member 1/11,1/12          # static MLT; an LACP one joins from the port

interface mlt 35
smlt
flex-uni enable
exit
```

The MLT id comes from the sheet's **NEW MLT ID** when the planner filled it
in, else it is carried over from the old MLT. The name follows `plan.mlt_name`
on the first new port (`f11`) — never the old MLT's name, which often names
the device (a sheet from an older build that has a NEW MLT name column is still
honoured). So it
produces something useful from a half-filled sheet and gets more precise as the
sheet does. `--no-smlt` emits plain single-switch MLTs
instead of SMLT pairs.

**LACP is carried, never invented.** `lacp enable key <id>` is emitted only
when the sheet's **LACP** column says the old aggregation ran it. Where the
sheet says nothing (`?` — an ERS MLT read without its running-config, which
alone states LACP there), no LACP line is emitted and the MLT carries a
`# [!] LACP unknown` note to set it by hand.

It refuses to guess where guessing is dangerous. **No I-SID, c-vid or VLAN
binding is ever emitted** — that is `--extract-config` and the I-SID decision
worksheet's job, and they have their own rules about what may be assumed.
Anything it only half understands is written into the file as a `# [!]` line
rather than silently configured: an old aggregation with links that have no
NEW port yet (the block is incomplete), an id claimed twice on one switch,
members facing three different neighbours, a one-member plain MLT
(`--no-smlt`), or an SMLT that ended up on only one of the two peers (a single
point of failure wearing the costume of a redundant one). A **one-member SMLT
leg per peer** is the normal dual-homed server shape and is not flagged;
neither is an uplink facing **two** neighbours. Members the usage
classification called dead are not expected to move.

### During: the printed Cabling tab

Print the **Cabling** tab (A4 landscape, one page per old switch) and take it
to the rack. There is no separate print version any more: the tab the
installer writes on is the paper they carry, so one link is written down in
exactly one place. (`--rack-sheet` is gone; D22.)

### Before pasting: does the config fit the switch? (`--preflight`)

```bash
switch-migrator --preflight                       # the configs --plan wrote
```

Reads every new switch a generated config is named after (port table, MLTs,
I-SID endpoints, running-config; no fabric) and checks the file against it
before anyone pastes: a port that does not exist on this model or this switch,
a port running IS-IS (a fabric uplink), an MLT id that exists with other
members, a port that already belongs to an MLT the file does not create (on a
switch fresh from ZTP: auto-sense's own fabric MLT), a port auto-sense made a
fabric link, LACP MLTs on a switch with LACP off globally (`lacp enable` - a
fresh 9.4 box has it off, and the file does not set global config) - **ERROR**,
exit code 1. A port that is already up with a neighbour or already carries an
I-SID, a port auto-sense is handling a device on, an MLT that exists with the
same members (pasted before?) - **WARN**. An MLT id the file creates and whose
members the file does not name is a WARN that says so, not a claim that they
match. An I-SID that exists already is a note: the file extends it.

One check spans switches: an LACP SMLT needs the same `lacp smlt-sys-id` on
both peers of **one** vIST pair, and a different one on each pair. With a plan,
the pairing is the plan's and a mismatch is an ERROR naming that pair only;
without one (`--preflight` alone), a run of two switches is taken as the one
pair it almost certainly is, and a larger run is a WARN that says the ids could
not be matched to pairs.

### After pasting: did the config take? (`--check-config`)

```bash
switch-migrator --check-config                       # the configs --plan wrote
switch-migrator --check-config output/config/new     # or name the folder
```

A generated `config/new/<switch>.cfg` is a few hundred lines pasted into a CLI,
and a line the switch rejects scrolls past and is never seen again. This reads
the running-config of every switch a file in the folder is named after (no
inventory needed; no fabric is read) and checks every statement of the file -
MLTs, ports, I-SID services - one by one. Port lists and ranges are compared
port by port (`1/18,1/19,1/20` is `1/18-1/20`); commented-out `[REVIEW]` blocks
are not expected.

* **MISSING** - in the file, not on the switch: rejected or never pasted. Sets
  exit code 1.
* **EXTRA** - on the switch, in a port/MLT/I-SID the file configures, but not
  in the file: a leftover or a default worth a glance.
* **EXTRA at `(global)`** - a platform VLAN the file knows nothing about:
  `vlan create`, `vlan members` or `vlan i-sid` on a VLAN outside
  `excluded_vlans`. A DC leaf is flex-UNI I-SID throughout (R9), so one of
  these was configured by hand - during a window, most likely - and no later
  plan will carry it unless somebody puts it there. The rest of the global
  level is not compared: it holds the whole switch (D42).

Sheets: **Config Check Summary** and **Config Check**. Works with `--offline`.

#### Folding a hand-made change back in (`--adopt`)

```bash
switch-migrator --check-config --adopt
```

A window ends with the switch and the file diverged - that is what a window is
("shut / no shut and eventually troubleshooting ... maybe then changing some
parameters") - and the next plan starts from the file, so anything done by hand
is lost unless somebody puts it back. `--adopt` writes what each switch has
that its file does not to
`<output>/config/adopted/<switch>.adopted.txt`, sorted three ways:

* **to fold in** - a port, MLT or I-SID parameter. A statement the switch has
  on *every* port the file configures is a standard line and belongs in
  `plan.port_lines` / `plan.mlt_member_lines` in config.yaml: one line, every
  future port on every switch. One on a single port is that port's exception.
* **to decide first** - the global level. A platform VLAN on a flex-UNI leaf
  (R9 says there is none), so the question is whether it should exist at all.
* **never** - `isis`, `spbm`, auto-sense and link state (`shutdown` /
  `no shutdown`), commented out with the reason. A UNI port that runs IS-IS is
  an uplink, and `--preflight` calls one an ERROR; folding those in would put
  IS-IS on a server port.

**It is a worksheet, not a config.** Every context line in it is a comment, so
it cannot be pasted - the switch already has all of it and another switch
should not. It is `.adopted.txt` rather than `.cfg` for the same reason, and
because `--check-config DIR` reads every `*.cfg` in a folder as a generated
config. A switch with nothing extra gets no file. The flag needs
`--check-config`; alone it is a config error (D44).

### What did the switch say while you pasted? (`check-paste`)

```bash
switch-migrator check-paste paste.log                      # what it refused
switch-migrator check-paste paste.log output/config/new/leaf-1a.cfg
```

`--check-config` asks the switch afterwards what it has, and infers what the
paste missed. Two things it cannot see: a switch prints a setting and not its
absence (so a rejected line and a line the switch simply does not print read
the same), and a `(y/n)` question eats the next line of the paste as its answer
- an eaten line configures nothing and leaves nothing behind to find.

The switch said what it thought of every line *as it was typed*, in its own
words, and your terminal kept it. Save the session log and this reads it:

* **what it refused** - every command the switch answered with an `Error:`, a
  `%` or a `Failure`, quoted, with the mode it happened in. Needs the log and
  nothing else, so a log mailed after the fact is enough.
* **what never ran** - with the generated `.cfg` named too, every statement of
  the file in file order: ran clean, refused, answered with a note, or **never
  echoed at all**. A `(y/n)` question eats the line *after* it, so look at the
  statement above each of those.
* **what you typed by hand** - commands in the log the file did not ask for.

It reads files and connects to nothing: no inventory, no credentials, no
config. Exit code 1 when something was refused or never ran. Run against the
two 9.4 lab logs it reports five refusals on the first paste and none on the
second - which is D36, read off the log alone.

### After: verification (`--verify-migration`)

Reads the same sheet back, collects the **new** switches — it takes their names
from the sheet, so no inventory is needed — and checks every link a technician
recorded:

| Result | Meaning |
|---|---|
| `PASS` | the port is up **and** at least one MAC the old port used to learn is now learned here (or the LLDP neighbour matches, when the old port had learned nothing). The same machine is talking on the new port. |
| `WARN` | the port is up, but nothing else lines up yet — no expected MAC back, or the neighbour, VLANs or MLT membership differ from the sheet |
| `FAIL` | the port is down, missing from the switch, or the switch could not be read |
| `PENDING` | no NEW switch/port in the sheet yet — not migrated, not a problem |

MACs age out in about five minutes and a machine that has not sent a frame
since the cutover has no entry anywhere, so *"no MAC yet"* is a **warn with
that explanation**, never a failure — re-run a few minutes later and most warns
turn into passes on their own. A `FAIL` sets exit code 1.

**`--verify-watch` does the re-running.** It verifies the same sheet again
every interval, reading only the new switches, and stops as soon as waiting
longer is not the answer:

* **every moved link passed** — the window is done;
* **the number not passing stopped falling** for `stable` rounds — a `FAIL`
  does not heal by itself, so a round of nothing but failures lands here and
  leaves you the list to act on;
* **the round limit** was reached.

Rounds 2..N send no `--save-raw` capture and read no DvR controller (the fabric
does not change while a cable is being plugged in), and the **last** round is
what the reports, the snapshot and the exit code come from — anything else
would hand a change record the picture from before the waiting. Ctrl-C ends the
watch, not the run. Paced by `verify_watch:` in the config (default 60 s, 10
rounds, 2 stable); the menu's `v` offers it whenever something is still not
passing. With `--mac-watch` as well, the two loops run one after the other and
the MAC check's *after* snapshot stays the one taken on the first read.
`--manifest` records the commands of the first read only — a later round sends
the same `show` commands again, to the same switches.

The summary sheet also lists **ports that are up on a new switch but appear in
no sheet row** — the other direction: a link somebody patched without writing
it down.

### Every MAC, across all switches (`--mac-snapshot` / `--mac-baseline`)

The verification above checks each link a technician wrote down. With a MAC
baseline it also hands the run to the MAC check
([`migration_check/`](../migration_check), its own decision records in
[`docs/decisions/`](decisions)), which asks the scope-wide question: is
every end-device MAC the old switches learned back *anywhere*?

```bash
# before the window (the day before and right before is better than once):
# the old switches, with migration-check's MAC snapshot taken on the same sessions
switch-migrator -i old-switches.yaml --migration-sheets --mac-snapshot output-pre/mac-pre

# after the window: verify every link, and every MAC
switch-migrator --verify-migration cabling.xlsx --mac-baseline output-pre/mac-pre

# ... and keep reading the new switches until quiet hosts have spoken
switch-migrator --verify-migration cabling.xlsx --mac-baseline output-pre/mac-pre --mac-watch
```

Each MAC that was on an access port before comes out as found, **other port**
(back on an access port, but not the one the sheet says: swapped cables), wrong
VLAN, elsewhere (only over an uplink or through the fabric) or missing. Results
are grouped by old port, with IP and LLDP neighbour where known. MACs learned on
uplinks are never counted. The report is `mac-check-<timestamp>.txt` / `.json`;
the new switches' raw output is kept as a migration-check snapshot in
`mac-check-<timestamp>/after/` (one `round-NN` per round with `--mac-watch`).

- **No second login.** migration-check's commands are sent on the session this
  tool already has open, and any command the collection already sent is reused,
  not sent again. On ERS that is all of them (with `--migration-sheets`); on VOSS
  it adds `show vlan mac-address-entry`, `show interfaces gigabitEthernet name`,
  `show ip arp` and, where the summary form answered, `show lldp neighbor`.
  `--dry-run` with the same options lists them.
- Everything this tool can reach, the MAC check can: legacy SSH for old ERS, the
  console server, `--offline` replay.
- `--mac-snapshot DIR` works with any collecting run (audit, `--no-fabric`,
  `--migration-sheets`); `DIR` must not exist yet. Repeat `--mac-baseline` to
  merge several baselines (a quiet device is caught by either). A
  `migration-check snap` folder works as a baseline too, and so does a
  `--save-raw` folder of old **ERS** switches taken with `--migration-sheets`. A
  `--save-raw` folder of old **VOSS** switches does not (it holds `show
  interfaces gigabitEthernet fdb-entry`, which migration-check does not read);
  the run names such folders before it starts. Take VOSS baselines with
  `--mac-snapshot`.
- `--mac-watch` re-reads the new switches every interval until every MAC is
  back, the number not back stops falling, or the round limit is reached.
  Ctrl-C ends the watch, not the run. Pacing in `config.yaml`:
  `mac_check: {interval: 120, rounds: 15, stable: 3}`.
- A MAC not back yet does **not** change the exit code (the same reasoning as
  "no MAC yet" above). A MAC check that could not run at all does.
- In the menu: option 2 offers the MAC snapshot when MAC tables are collected,
  and option `v` offers the last one as the baseline, with or without watching.
  Option **`c`** compares two folders you already have, with no switch touched -
  see below.

#### The same check on folders you already have

Both commands above read switches. When the two snapshots already exist - a
baseline against an after side a `--verify-migration` run saved, a baseline
against one somebody mailed you, or two baselines taken days apart to see what
moved before the window started - nothing needs to be connected to:

```bash
# in the menu: option 'c', Compare MAC snapshots (no collected data, no credentials)
# on the command line, the same comparison:
migration-check diff --before output-pre/mac-pre --after output/mac-check-<stamp>/after
migration-check show output-pre/mac-pre          # what one snapshot holds, per device
```

The menu writes `mac-check-<timestamp>.txt` / `.json` into the output folder just
like a verification does, so the handover bundle picks it up. It asks for a
cabling sheet as the port map and works without one - without it a MAC only has
to be back in the right VLAN *somewhere*, so `other port` cannot be told from
`elsewhere`. `migration-check` has `snap` and `watch` as well, for reading
switches with no switch-migrator inventory at all; `--help` lists them.

- **`migration-check` is this package.** Same repository, same install, same
  version (D14) - it is not a separate dependency to install and cannot be out
  of step. It imports nothing from `switch_migrator`, which a test enforces, so
  it stays liftable. See [Installation](#installation).
- **[`docs/MAC-CHECK.md`](MAC-CHECK.md)** is the MAC check's own guide: every
  `migration-check` command, how a verdict is decided, and what the check cannot
  see. [`docs/decisions/`](decisions) holds the records behind it.

### Reading the sheet back

The cabling sheet has been through a data centre before it comes back, so
reading it is deliberately forgiving: columns are matched **by name, not
position** (add your own columns, reorder them, it does not matter), `.xlsx`
and `.csv` both work — a `.csv` with whichever separator the laptop's Excel
writes, comma, semicolon or tab — port ids are normalised (`Port 1/7`, `1 / 7`,
`1/7`),
rows nobody has filled in are *pending* rather than errors, and a cell it
cannot make sense of becomes a note on that row instead of killing the file.
The one thing it does complain about is a **half-filled row** — a NEW switch
with no NEW port, or the reverse — because that looks migrated and isn't.

In an `.xlsx`, **every** worksheet carrying an `Old port` column is read, so a
workbook that was split per location comes back whole; other sheets in the
workbook (Summary, Ports, …) are ignored. `--sheet-name 'Cabling Munich'`
restricts it to one site.

## Operations

Three things that have nothing to do with switches and everything to do with
running this on a real network: keeping the collected state, proving what the
tool sends, and recording what a run did.

### Where are we? (`status` / `--status`)

A window runs over hours or days, step by step, often with a different person
awake for each one. `switch-migrator status` answers the question a prompt
cannot: **which steps have already run in this output folder, and what is
left.**

```bash
switch-migrator status                 # menu: w
switch-migrator status -o output/dc3
```

```
  collect    2026-11-28 19:04  snapshot of the old switches (2 switch(es): gx-11, gx-12)
  plan       2026-11-28 19:12  cabling sheet (96 row(s), 71 planned, 48 ticked Done)
             2026-11-28 19:12  generated config per new switch (2: leaf-a, leaf-b)
  preflight  2026-11-28 22:40  'Preflight' in the workbook
  paste      2026-11-29 01:15  'Config Check' in the workbook
  window     -
  verify     -
  handover   -
```

Everything there is read from what the tool itself wrote, not guessed from file
names: a snapshot carries its own meta, a workbook carries the hidden stamp
sheet and, in its **tab names**, exactly which sections that run produced (a
run with a Preflight tab preflighted), and the Cabling tab's **Done** column is
how far the re-patching actually got. A `--csv --no-excel` export reads the
same way. Somebody's own spreadsheet in the folder has no stamp sheet and is
left alone.

It sends no command, needs no credentials and reads no config, so it is safe to
run while something else is in flight — which is when it gets asked. It reports
what it finds and never what it concludes about work done elsewhere: a step
somebody did by hand, or whose output went to another folder, leaves nothing
here, and the summary says so instead of calling the step outstanding.

### Snapshots (`--save-snapshot` / `--from-snapshot`)

Collecting is the expensive part: it needs credentials, network reach and a
moment when touching the switches is acceptable. Every report the toolkit
produces is a pure function of the collected state — so that state is worth
keeping.

`--save-snapshot` writes it all to one JSON file (default
`<output>/snapshot-<stamp>.json`). Naming a file that exists and is **not** a
snapshot is refused before anything is collected, so a mistyped
`--save-snapshot switches.yaml` cannot write a collection over your inventory.
`--from-snapshot` rebuilds any report from
that file: no SSH, no credentials, no load on the devices. The reports are
byte-identical to the ones the live run produced.

That makes a snapshot three useful things at once:

* **the pre-migration record** — what the network looked like before you
  touched it, in a form you can diff or re-read months later;
* **a way to iterate** — try a different I-SID convention or a different
  `unused_after_days` and re-render, without another maintenance window;
* **something to hand over** — a colleague can produce the cabling sheet
  without reaching the switches at all.

A snapshot holds device data (hostnames, IPs, MAC addresses, LLDP neighbors,
and with `--extract-config` the running-config). Keep it wherever the raw
switch output belongs.

`--migration-sheets` reads the running-config too, for the tagged/untagged
columns — but **drops the text again** once that is extracted, so a snapshot
from a sheets run carries the derived VLAN bindings and not the RADIUS keys,
SNMP users and SPB identity the config itself contains. Only
`--extract-config`, which exists to produce a neutralized version of it, keeps
the original.

### What will it put on a switch? (`explain-config`)

```bash
switch-migrator explain-config
```

Prints every line the config generator can emit, with the `config.yaml` keys
that change each part. Needs no config, no credentials and no device.

It is **the real generator**, run over one old switch built to carry every
shape it has a branch for: a port with a tagged and an untagged service, a VLAN
whose I-SID did not resolve, a port whose tagging the old switch never said, an
LACP aggregation with one leg per old unit, an admin-down port, and a
downstream switch. So it cannot drift from what the tool actually writes — a
document of the lines would, and that is why there is no template file to read
instead. The parts that vary from site to site are in `config.yaml`
(`plan.port_lines`, `plan.mlt_name`, `isid_conventions`, `excluded_vlans`,
`downstream_switch_patterns`); everything else is the flex-UNI model itself or
is decided per port, and both live in Python because `ruff` and `mypy --strict`
read Python and because `config_check.py` parses the same statements back.

### Anonymising captures (`anonymize`)

```bash
switch-migrator anonymize output/raw raw-anon            # a folder
switch-migrator anonymize running-config.txt rc-anon.txt # or one file
```

Copies captured output into a new folder (or file) with switch, server, port,
VLAN and I-SID names, serials, IPv4 and IPv6 addresses, MAC addresses, mail
addresses, location/contact and secrets replaced. **Every replaced value keeps
its length and shape** - several tables are read by column position - and the
same name maps the same way in every file, so an LLDP neighbour still matches
the other switch's sysname. Port numbers, VLAN ids, I-SIDs, MLT ids, models,
releases, and the role words the tool's rules look for (`ist`, `core`, `dvr`,
`quarantine`, ...) are kept. Needs no config and no credentials.

Three things make the result checkable rather than merely hoped for:

* **Every file goes through it.** The suffix is not asked: a file is read as
  text if it *is* text, whatever it is called. A file that is not text - an
  `.xlsx` plan, an image - is **not copied**; it is named in the summary and
  left behind. Nothing lands in the folder without having been through here.
* **The copy is read back.** Every value that was replaced is searched for in
  what was written. A survivor is a leak, it is reported with its file and
  line, and the run exits non-zero with `DO NOT SEND <folder> YET`.
* **What it did not recognise is listed.** The run writes
  `<target>-review.txt` **beside** the folder - never inside it - naming every
  token that came through unchanged and looks like it names something: mail
  addresses, domains, labels like `CardSerial#`, quoted free text, and the
  files it would not copy. That list is a few lines, so it can actually be
  read, which "skim 4000 lines of running-config" never was.

Two flags matter when the captures come from a real site:

| flag | what it is for |
|---|---|
| `--replace WORD` (repeatable), `--replace-file FILE` | words only you know are identities: the company, a site code, a customer, a project. No length or keyword guard - your words win. |
| `--key-file FILE` | reuse one mapping key, so **a later run maps the same switch to the same substitute**. Without it each run picks a random key and the configs you sent in March cannot be matched to the output you send in April. The file maps the copy back: keep it, never send it. |

A `.json` file - a `--save-snapshot`, a MAC snapshot, a manifest - is handled
too, but by key rather than by line: JSON says what a name is with
`"sysname": "..."`, which no line pattern sees. A snapshot taken with
`--extract-config` carries a whole running-config as one JSON string, newlines
and all, and that string is lifted out and handled as the text it is (D45). The
anonymised snapshot still loads and still carries the same ports, VLANs, MLTs
and uplinks, so a snapshot is a reasonable thing to hand over.

The files this tool writes itself go through the same gate and are learned from
by name: a generated config, a neutralised extract, an I-SID worksheet and an
adopted worksheet each name their switch in a header of ours, the generated
config names the old switches and the SMLT peer in its one prose line, and its
per-port comments name the **far end** of every link. A `.cfg` sent on its own
- "is this config right?" - is the normal way all of that leaves.

Still best effort for prose: a banner that names a customer in a sentence is a
sentence, and no pattern knows that. The review list is what makes that
visible, and `--replace` is how you answer it.

**[docs/ANONYMIZING.md](ANONYMIZING.md)** has the whole of it: what is
replaced and what is kept with the reason for each, how to read the review list
section by section, what it cannot do, and how a change to it is proved.

### Dry run (`--dry-run`)

Prints every command the run would send to each device — switches and DvR
controllers — and connects to nothing:

```
gx-01 (16 command(s))
    terminal more disable
    show interfaces gigabitEthernet state
    show mlt
    ...
```

The list is produced by running the **real collectors** against a runner that
answers every command with an empty string, so it cannot drift away from what
the tool actually does. Because empty answers send the collectors down every
fallback branch, what you see is the full set of commands that *could* be
sent — not just the subset one release happens to accept.

One branch cannot be walked that way: a preview has no ports, so the per-port
FDB fallback finds nothing to iterate. That command is appended from
[`commands.toml`](../switch_migrator/commands.toml) and printed with `<PORT>`
where the port would go — it is sent once per operationally up port, and only on
a release that refuses the whole-box form of the same read. Before the catalogue
existed this command was simply absent from every dry run.

`switch-migrator commands` is the other half of the same question: `--dry-run`
answers *what would this inventory be asked*, which needs an inventory;
`commands` answers *what can this tool send at all*, needs nothing, and says
what each command is read for — see
[Commands sent to the devices](#commands-sent-to-the-devices).

### Run manifest (`--manifest`)

Writes `<output>/manifest-<stamp>.json`: tool version, start/end time and
duration, every command sent to every device and whether it was accepted, the
errors and warnings raised, and the files produced. It never contains
credentials and never command output — only the command text and its outcome.
Turns "we checked before the migration" into something you can show afterwards.

### Handover bundle (`--handover`)

A migration leaves a trail across several files, and each of them assumes you
know what the others are. That is fine for whoever produced them and useless to
everybody else — the colleague reviewing the plan, the manager asking what this
window will do, or you, six months later, opening the folder for a site you
last touched in spring.

`--handover` writes `<output>/handover-<stamp>/`: every file the run produced,
**copied** (the originals stay where they were), plus an `index.html` that says
what each one is and shows the Summary, Coverage and Issues tables inline. The
page is plain self-contained HTML — no external assets — so it opens from a
file share, an email attachment or a USB stick, with no tool and no network.

In the menu it is option `b`, and it bundles whatever is already in the output
directory rather than re-running anything.

## Output files and exit codes

Output goes to `./output/` by default:

* `migration-audit-<timestamp>.xlsx` — one workbook, color-coded, filterable,
  with a frozen header row. Always: **Summary**, **VLAN vs Fabric**, **Ports**,
  **MLTs**, **Fabric I-SIDs**, **Coverage**, **Issues**. Plus **Cabling** and
  **Engineering** with `--migration-sheets` (a pair per location with
  `--split-by-location`; the workbook opens on Cabling), **Health Summary** / **Health Check** with
  `--health-check`, **Verification Summary** / **Verification** with
  `--verify-migration`,
* `migration-commands-<timestamp>.txt` with `--migration-sheets`,
* `aixboms-<timestamp>.txt` with `--aixboms` — the documented links as read,
  the reconciliation in both directions, and every row the importer could not
  place,
* `config/old-1to1/<device>.cfg` (+ `<device>.isid-decisions.txt` for ERS) with
  `--extract-config` — **old** port numbers, for a 1:1 replacement on the same
  model, never for a move; `config/new/<new switch>.cfg` (+ decisions) with `--plan`; `config/mlt-blocks.cfg` with `--generate-mlt`,
* `csv-<timestamp>/*.csv` with `--csv` — one file per sheet,
* `snapshot-<timestamp>.json` with `--save-snapshot`,
* `manifest-<timestamp>.json` with `--manifest`,
* `<DIR>/` (a migration-check snapshot) with `--mac-snapshot DIR`;
  `mac-check-<timestamp>.txt/.json` and `mac-check-<timestamp>/after/` with
  `--mac-baseline`,
* `handover-<timestamp>/` with `--handover` — every file above plus an
  `index.html` tying them together,
* `raw/<device>/<command>.txt` with `--save-raw`,
* `switch-migrator.log`.

`--no-excel` skips the workbook (useful with `--csv`); `-v` also prints the detail tables to the console.

**Exit codes** (scriptable): `0` = clean, `1` = errors found (unreachable
device, DvR read failure, any red comparison result, a health-check `BLOCK`, or
a failed link in the verification), `2` = config error.

### Reading the report

* **Summary** — one line per switch: ports up/total, **uplinks up/total**,
  MLT count and MLTs with down members, IST/vIST session state, VLAN
  comparison counters (ok/warn/error).
* **VLAN vs Fabric** — the core sheet: per VLAN the expected convention
  I-SID(s), what the DvR controllers actually attach, the matched I-SID and the status
  from the table above. This is your migration checklist.
* **Coverage** — how complete the collected data is per switch: ports with
  VLANs / I-SIDs / tagging, and which sources answered. Read this before
  trusting an empty cell anywhere else.
* **Issues** — flat, filterable list of everything that needs a human:
  unreachable devices, down IST sessions, MLTs with down members, VLAN
  mismatches.

## Commands sent to the devices

Every command this tool can send is listed in
**[`switch_migrator/commands.toml`](../switch_migrator/commands.toml)**, with the
platform it goes to and what it is read for, and

```bash
switch-migrator commands            # all of them, by platform
switch-migrator commands voss       # one platform
```

prints it. It reads no config of yours and connects to nothing.

The file does not decide what is sent - the collectors do, in Python - but a
test pins the two together in both directions, so it cannot drift away from what
the tool does and it cannot leave a command out
([why it is built that way](DEVELOPMENT.md#the-command-catalogue)).

To change what a device is asked, without touching code, put the replacement
under `commands:` in config.yaml keyed by the text in the `send` column - see
[Configuration](#the-files). It is checked for being read-only at load, and it
applies to collection, raw capture, dry run and offline replay alike.

**Reading the list.** `enable` comes first on every device (both platforms log
in at user-EXEC `>`, where whole command trees the tool needs do not exist),
then the paging-disable command, then the reads. A command marked `*` in
`switch-migrator commands`, or printed with `<PORT>` by `--dry-run`, is sent once
per operationally up port and only on a release that refuses the whole-box form
of the same read. Two commands that read the same thing are a **fallback chain**:
the second is sent only if the device rejects the first, and the two are read by
different parsers. Which variant a given 8.x release accepts really does vary -
captures show boxes rejecting the plain interfaces form, or the block-style LLDP
command, while accepting the alternative - which is why the chains exist.

**How many.** `--dry-run` is the authority, because it runs the real collectors
against a runner that answers everything empty and so walks every fallback
branch:

```bash
switch-migrator -i switches.yaml --dry-run
```

As of this writing: 15 per VOSS switch and 9 per ERS for a plain audit, 21 and
12 with `--migration-sheets`, 24 and 12 when a MAC snapshot is taken too, and 7
per DvR controller. Those are here to set expectations, not to be trusted - the
last hand-written counts in this file were wrong by the time anyone read them.

Not every read happens on every run. The MAC tables, the optics and the traffic
counters need `--migration-sheets` or `--verify-migration`; the running-config
needs `--extract-config`, `--migration-sheets` or `--check-config`, because it is
the only source that tells tagged from untagged; the auto-sense state is read by
`--check-config` only. `show sys-info` is read on **every** run, not only the
ones that pull MACs: the tables 9.x prints are not the tables 8.x prints, so
which release produced the output is part of what a report rests on - and a
report is read months after the window. The model and release land in the run
manifest and on the Coverage sheet; a device that will not answer it is listed
there as a source that did not, because then nothing can say which release the
rest of its columns describe.

A DvR controller only counts as an **authoritative** fabric source when the
fabric-wide `show isis spbm i-sid all` succeeded; a controller that only
delivered its local attachments is merged but flagged as partial, so it can
never cause false `MISSING_ON_DVR` verdicts on its own.

**If a DvR table cannot be read, the run says so loudly.** `show dvr
interfaces` is a fixed-width table, and the whole table is lost when its header
cannot be located, not one row - which turns every VLAN that *is* in the fabric
into `IN_FABRIC_NOT_ATTACHED`, a plausible-looking report built on nothing. So
the run prints how many I-SIDs came from DvR interfaces and from which
controllers, in red when that number is zero, with the first five errors
verbatim and the advice not to plan from the run. The error itself distinguishes
one unreadable row from the whole table. This was not theoretical: a 9.1
Controller spells the gateway column `GW IPv4` where the parser looked for
`GW-IPV4`, and 61 interfaces came back as zero records (D36). The parser now
accepts both spellings and anchors on `GW` rather than `IPv4` - anchoring on
`IPv4` also parses, and silently truncates `10.20.7.1` to `20.7.1`
(fabric-weft decision 0027).

Commands that a given platform or release does not support (e.g. `show ist` on a
non-SMLT ERS, `show virtual-ist` on a non-vIST VOSS) are reported as warnings,
not failures.

The MAC check has a catalogue of its own,
[`migration_check/commands.toml`](../migration_check/commands.toml), printed by
`migration-check commands`. Two files rather than one because that package
imports nothing from this one (D14) - the price of a boundary that lets the MAC
check be installed and run on its own.

Notes on syntax (checked against the Extreme VOSS/Fabric Engine command
references and real device output):

* Port state comes from `show interfaces gigabitEthernet state` — a compact
  table that includes the down `REASON` column (shown in the Ports sheet) and
  the `DATE` of the last state change, which is what the used/unused
  classification rests on. It has no `DESCRIPTION` column, so the
  `... interface` variant is read as well and its media type merged in; on a
  release that has only one of the two, that one is used and the other's
  columns stay empty rather than the run failing.
* Plain `show mlt` prints **four** tables (Mlt Info, LACP, local/remote port
  members, ENCAP) plus `All N out of M ...` footers, and the trailing VLAN IDS
  column wraps onto continuation lines for long VLAN lists. The parser accepts
  only genuine Mlt Info rows (they carry a type/state token) and keeps one
  entry per MLT id, so the extra tables, footers and continuation lines can't
  produce phantom or duplicate MLTs.
* **Paging is disabled explicitly and verified** right after login — VOSS:
  `terminal more disable`, ERS: `terminal length 0`. netmiko sends these too
  but never checks the device's answer; if the pager stayed active, every
  long output (Port Interface/State on a 50-port box) would stall at
  `--More--` and the stuck pager would swallow the *next* command. If the
  device rejects the paging command, that appears as a per-switch warning,
  and after any command timeout a `q` is sent to kill a possible stuck pager
  before the next command. No other session-tuning commands are sent (VOSS
  has no `terminal width`; unknown commands desync the channel).
* **Dead MLTs** (no member ports left) are flagged explicitly in the MLTs
  sheet and as a warning: they don't need to be recreated on the new switch.
* `show interfaces gigabitEthernet i-sid` supplements `show vlan i-sid` with
  port-level bindings, catching CVLAN/switched-UNI services; conflicting
  bindings between the two sources are flagged as warnings.
* `show vlan members` (VOSS) and the `Port Members` line of `show vlan` (ERS)
  feed the per-VLAN member-port column of the inventory report. Both are
  optional: a release that does not support them leaves that column empty
  rather than failing the run.
* `show dvr interfaces` needs no extra keyword — `l3isid <0-16777215>` exists
  only as an optional filter, and the unfiltered form lists every DvR
  interface with its `L2ISID`/`VLAN`/`GW IPv4` columns.

## Design notes / limitations

* **Parsers are token-anchored, not column-anchored.** VOSS shifts table
  layouts between releases; the parsers key on stable tokens (port IDs,
  integer IDs, `up`/`down`, `c<vid>:` markers) and are covered by unit tests
  against fixture outputs. If one of your devices produces output the parser
  misreads, capture it with `--save-raw` and add it as a test fixture.
* **c-vid visibility**: for **DvR-enabled** L2VSNs the controllers see the
  whole domain via `show dvr interfaces`, so VLAN↔I-SID attachments are
  reliable there. For L2VSNs **without** a DvR interface (pure L2, no
  gateway IP) attachments are only visible on the devices that terminate
  them; the tool additionally reads the controllers' local `show i-sid` /
  `show vlan i-sid` plus fabric-wide I-SID existence via IS-IS. A service
  that terminates only on BEBs outside your `dvr_controllers` list shows up
  as `IN_FABRIC_NOT_ATTACHED` — that's the "verify by hand" bucket by
  design. You can add important BEBs to `dvr_controllers`; any VOSS node
  works as an additional state source.
* **Where the label row decides, not the tokens.** Four tables are the
  exception to the rule above, because 9.x *inserts* a column instead of
  moving one: `VLAN NAME` in `show vlan i-sid`, `ISID NAME` / `AREA` /
  `AREA NAME` after `HOST_NAME` in `show isis spbm i-sid all`, and the
  flag-slot `ORIGIN` in `show i-sid`. A token rule cannot see an inserted
  column — it reads the new one as the old one and produces a *wrong* value
  rather than a missing one, which is the failure this package exists to
  avoid. So those four read their column offsets off the header's label row
  and fall back to the token rule only when a capture has no header. Tested
  against real 9.4 captures in `tests/fixtures/voss_94/`, and against the
  8.10 production shapes in `tests/fixtures/voss*/` at the same time, since
  the estate runs both.
* **Wrapped port lists.** Both platforms break a long member list onto a
  continuation line, either after a comma (`1/1-1/10,1/12,`) or inside a range
  (`1/1-1/16,1/17/1-`). Port lists are validated per element, both wrap marks
  keep the list open, and the member parsers absorb continuation lines - so a
  VLAN whose members wrapped keeps all of them. (Before this, the first form
  lost every port of that VLAN and the second was not recognised as a port
  list at all, which sent the column scan on to *ACTIVE MEMBER* and reported
  that instead.)
* **Channelized (breakout) ports.** VOSS prints a breakout range as
  `1/17/1-1/18/4`. The ports between the endpoints cannot be enumerated from
  the text alone - the channelization width is not in the output - so it is
  taken from the range's own last sub-port. Because that is an inference it is
  used for **VLAN membership only**: a sub-port that does not exist matches no
  collected port and is dropped, whereas on an MLT an invented member would
  look like a down leg and fake a degraded aggregation. A range across
  *different slots* is still left as its two endpoints, and says so in the log.
* **An unknown VLAN type (ERS/BOSS).** The `Type` keyword anchors the name
  column, so a release adding a type to the vocabulary would drop the whole
  VLAN. A fallback anchored on the `PID` column parses the row whatever the
  type says.
* **Tagged vs untagged comes only from the running-config.** No `show` command
  states it reliably on either platform. Without the config the tagging columns
  stay empty rather than being guessed, and Coverage reports it.
* **A VLAN in the running-config that `show vlan` never listed** is adopted
  into the switch's VLAN set, so it reaches the fabric comparison instead of
  ending up as an unresolved `?` on the sheet.
* **ERS aggregation comes from the running-config** (read with
  `--migration-sheets`): the IST (`ist enable peer-ip … vlan …` - so an IST
  MLT no longer has to be *named* "ist"), SMLT legs (`smlt N` under `interface
  mlt`), single-port SMLTs (`smlt port P N`) and LACP (`lacp key port … N`,
  `lacp aggregation port … enable`, `lacp key N mlt-id M`). The plan pairs the
  two cores' SMLT legs **by SMLT id**, which on ERS need not be the MLT id, and
  keeps an LACP bundle together. An LACP key bound to no MLT, and an SLT,
  appear as MLTs of their own (named `lacp key N` / `SLT N`, ids above 1000 so
  they never collide with a real one). The syntax is from Nortel's SMLT guide
  and Extreme's KB - **doc-derived** until a real ERS config is captured
  (`tests/fixtures/ers_doc_pair`).
* **MLT member-up counts** are computed by cross-referencing member ports
  with the live port table rather than trusting the MLT status column —
  more reliable across firmware versions.
* Uplink detection needs LLDP enabled on the legacy switch (default on both
  platforms). Without LLDP data the audit still runs (with a per-switch
  warning); uplink columns stay 0.
* **ERS with menu-based console**: units configured with the menu instead of
  the CLI as default interface (`cmd-interface menu`) fail at login and are
  reported UNREACHABLE. Set `cmd-interface cli` on the unit (or audit it by
  hand) — the tool intentionally does not try to navigate the menu.
* A device whose SSH session dies mid-audit is abandoned after 2 consecutive
  transport failures instead of burning the full read-timeout on every
  remaining command; collected partial data is kept and the failures appear
  in Issues.
