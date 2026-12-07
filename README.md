# switch-migrator

A migration toolkit for Extreme Networks switches: **VOSS / Fabric Engine
8.x–9.4.x** and **ERS / BOSS** stackables being moved onto an SPB fabric.

It reads the old switches and the fabric over SSH, tells you what would break,
produces the paperwork the migration night runs on, and checks the result
afterwards.

**Only `show` commands are ever sent.** The tool never changes a device
configuration, so it is safe against production at any time — including inside
the maintenance window. `--dry-run` prints the exact list it would send, for a
change board.

### The documentation is in three parts

| | | |
|---|---|---|
| **1** | **This file** | An overview: what the tool does, how to get it running, and what you type day to day. Enough to use it. |
| **2** | [docs/REFERENCE.md](docs/REFERENCE.md) | Every section of this file in full - every flag, every output, every setting, and the reasoning. |
| **3** | [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Working on the tool: the gates, the test suite, the fixtures, the project layout. |

Each heading below links to its section in part 2. For the migration night
itself, read [docs/MIGRATION-NIGHT.md](docs/MIGRATION-NIGHT.md) instead - it is
the walkthrough, in order, for the two people doing it.

## What you run, and when

| Stage | Command | Menu | The question it answers |
|---|---|---|---|
| Weeks before | *(no extra flag)* | 3 | Does every VLAN on the old switches exist in the fabric? |
| Days before | `--migration-sheets --plan --save-snapshot` | 5 | What moves where, what is on each port, and the config for each new switch |
| | `… --aixboms EXPORT` | 5 | …and where the cabling documentation and the switches disagree about which port has what - in both directions |
| New switches racked | `--preflight` | k | Does each generated config fit the switch it is for? |
| After the paste *(still prep)* | `--check-config` | k | Did every line of the pasted config take? |
| | `--check-config --adopt` | k | …and what does this switch have that its file doesn't - the worksheet for folding a hand-made change back into config.yaml |
| | `check-paste LOG [FILE.cfg]` | - | What did the switch *say* while you pasted - what it refused, in its own words, and what never ran at all |
| Window opens | `--changes-since SNAPSHOT` | d | What changed on the old switches since the plan? |
| | `--health-check` | h | Is anything already broken that this would make worse? |
| After the re-patch | `--verify-migration SHEET` | v | Did every link come back where it should? |
| | `--verify-migration SHEET --verify-watch` | v | …and again every minute until it settles, without retyping it |
| Handover | `--handover` | b | One folder, with an index, for a reviewer or the change record |
| At any point | `switch-migrator status` | w | Which of these has already run here, and what is left? |

**[docs/MIGRATION-NIGHT.md](docs/MIGRATION-NIGHT.md)** walks through one
migration in the two phases that matter: **prep** - plan, preflight, paste the
new switch's configuration, print the sheet - and **the window**, which is
cables, `shut` / `no shut` and the checks that say whether what moved came
back. Everything that can be ready beforehand is prep, on purpose. Each step
has its own section in [part 2](docs/REFERENCE.md#the-migration-itself), with
what to do when it says no. Running
`switch-migrator` with no arguments opens an interactive menu that does all of
it without flags.

The three steps every migration has also exist as verbs, shorthands for the
flags that do them (every flag still works on its own):

| Verb | Same as |
|---|---|
| `switch-migrator collect …` | `--migration-sheets --save-snapshot …` |
| `switch-migrator plan …` | `--plan …` |
| `switch-migrator verify SHEET …` | `--verify-migration SHEET …` |
| `switch-migrator status` | `--status` |

On start the tool also says when this checkout is behind its upstream branch
(as of the last `git fetch`; it never fetches itself), so a stale copy on a
jump host does not run a migration night unnoticed.

## What it does → [reference](docs/REFERENCE.md#the-audit)

The audit is the original job and still the core. Given a list of switches it

1. **reads the legacy switches** - ports that are up with their LLDP neighbors,
   which of those are uplinks to your core, MLT/SMLT and IST/vIST state down to
   the member link, every VLAN, and on VOSS the local VLAN <-> I-SID bindings;
2. **reads the fabric from the DvR controllers** - the domain-wide DvR
   interfaces with their L2 I-SID <-> VLAN pairs, which I-SIDs exist fabric-wide,
   and the controllers' own c-vid attachments;
3. **compares** every VLAN on every switch against that fabric state and flags
   what would break.

A VLAN is matched to its I-SID two ways at once: by your offset **convention**
(candidate I-SID = offset + VLAN id, with per-VLAN overrides) and by the
**actual DvR state**. Where they disagree, the DvR state wins and the row says
how they disagreed - `OK_NONSTANDARD`, `IN_FABRIC_NOT_ATTACHED`, `AMBIGUOUS`,
`MISSING_ON_DVR`, `LOCAL_ISID_NOT_IN_FABRIC`, `LOCAL_BINDING_CONFLICT`. The
[eight statuses and what to do about each](docs/REFERENCE.md#how-a-vlan-is-matched-to-an-i-sid)
are in part 2.

## Get it running → [reference](docs/REFERENCE.md#installation)

Python **3.11+** on Linux, SSH reachability to the devices, and an account that
may run `show` commands (read-only is enough, and recommended). The tool needs
one package of ours alongside it: **fabric-weft**, the Fabric Engine output
parser, from the `fabric-engine-parser` repository. Check both out side by side:

```bash
git clone <switch-migrator> && git clone <fabric-engine-parser>
cd switch-migrator
python3 -m venv .venv
.venv/bin/pip install -c constraints.txt -r requirements.txt setuptools
.venv/bin/pip install --no-index --no-build-isolation -e ../fabric-engine-parser -e .
.venv/bin/switch-migrator --version
```

The second step's `--no-index` is **not** optional: a plain `pip install .`
would look `fabric-weft` up on PyPI, where the name is not ours.
[Why, and what to do when the target host has no git](docs/REFERENCE.md#installation)
- there is a one-file bundle for that.

## Configure it → [reference](docs/REFERENCE.md#configuration)

Two files, copied from the examples and then yours (both gitignored - never
commit device data):

```bash
cp config.example.yaml   ~/.config/switch-migrator/config.yaml
cp switches.example.yaml ~/.config/switch-migrator/switches.yaml
```

`switches.yaml` is the inventory: name, platform, host. `config.yaml` is the
site: which **DvR controllers** to read the fabric from, your **I-SID offsets**,
the name globs that identify your **core uplinks**, which VLANs are
**excluded**, and how switch names map to **locations**. Everything that varies
between sites lives there rather than in the code - `switch-migrator
explain-config` prints every line the tool can put on a switch with the
config.yaml key beside each configurable part. Credentials come from the
environment, a keyring, a prompt or `profiles.yaml`;
[four places, in order](docs/REFERENCE.md#credentials).

## Daily use → [reference](docs/REFERENCE.md#usage)

Run it with no arguments for the menu, which does everything the flags do and
remembers one collection across all of it:

```bash
switch-migrator                  # the menu
switch-migrator --where          # which files it would read and write, and nothing else
```

The lines worth knowing by heart:

```bash
# the audit: inventory in, workbook out
switch-migrator -c config.yaml -i switches.yaml

# the three steps every migration has
switch-migrator collect -i switches.yaml
switch-migrator plan    -i switches.yaml --new-switch leaf-a,leaf-b \
                        --aixboms exports/      # the cabling documentation, optional
switch-migrator verify  cabling.xlsx

# collect once, then rebuild any report from the snapshot - no SSH
switch-migrator --from-snapshot output/snapshot-<stamp>.json --migration-sheets

# the night itself
switch-migrator -i switches.yaml --health-check      # before: go / no-go
switch-migrator --generate-mlt cabling.xlsx          # during: the MLT blocks
switch-migrator --verify-migration cabling.xlsx      # after: did every link return
switch-migrator --verify-migration cabling.xlsx \
                --mac-baseline output-pre/mac-pre     # after: did every MAC return
# (the baseline it compares against is taken before the window, on the same
#  sessions as the plan: ... --migration-sheets --mac-snapshot output-pre/mac-pre)

# for a change board: what would be sent, and afterwards what was sent
switch-migrator -i switches.yaml --dry-run
switch-migrator -i switches.yaml --manifest
```

A `--save-raw` capture can be replayed with `--offline output/raw`, which
touches no device at all. `switch-migrator status` says which steps have already
run in an output folder and what is left.

## What comes out → [reference](docs/REFERENCE.md#what-the-tool-produces)

Everything lands in `./output/`. The ones you will actually open:

| File | From | What it is |
|---|---|---|
| `migration-audit-<stamp>.xlsx` | every run | One workbook: Summary, VLAN vs Fabric, Ports, MLTs, Fabric I-SIDs, Coverage, Issues - plus **Cabling** and **Engineering** with `--migration-sheets` |
| `config/new/<switch>.cfg` | `--plan` | The configuration for each new switch, for a person to paste |
| `config/mlt-blocks.cfg` | `--generate-mlt` | The MLT blocks, from the cabling sheet as the technicians filled it in |
| `migration-commands-<stamp>.txt` | `--migration-sheets` | The commands for the window, in order |
| `aixboms-<stamp>.txt` | `--aixboms` | What the cabling documentation says, and every port where it and the switches disagree - in both directions |
| `handover-<stamp>/` | `--handover` | Every file above plus an `index.html` tying them together |
| `snapshot-<stamp>.json` | `--save-snapshot` | What the devices said, so any report can be rebuilt without SSH |

The **Cabling** tab is the installer's paper: one row per link to re-patch, A4,
printed. **Engineering** mirrors it with the same rows for whoever reviews it.
Exit codes are scriptable: `0` clean, `1` errors found, `2` bad invocation -
[the full list](docs/REFERENCE.md#output-files-and-exit-codes).

## Only `show` commands → [reference](docs/REFERENCE.md#commands-sent-to-the-devices)

Every command the tool can send is a `show`, on both platforms, and every one of
them is listed in [`switch_migrator/commands.toml`](switch_migrator/commands.toml)
with what it is read for:

```bash
switch-migrator commands             # all of them, by platform; reads no device
switch-migrator -i switches.yaml --dry-run   # the same for your inventory
```

A test pins that file to the code in both directions, so it cannot drift and it
cannot leave a command out. `commands:` in config.yaml replaces any one of them
without touching code. Nothing this tool runs changes a device configuration: it
writes the configuration files, and a person pastes them.

## The rest of the documentation

| | |
|---|---|
| [docs/REFERENCE.md](docs/REFERENCE.md) | part 2: all of the above, in full |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | part 3: gates, tests, fixtures, project layout |
| [docs/MIGRATION-NIGHT.md](docs/MIGRATION-NIGHT.md) | one migration, in order, in prep and window phases |
| [docs/CONNECTIONS.md](docs/CONNECTIONS.md) | the connection layer: both platforms, its invariants, adding a third |
| [docs/MAC-CHECK.md](docs/MAC-CHECK.md) | `migration-check`, the MAC check, as a tool in its own right |
| [docs/FOLLOW-UPS.md](docs/FOLLOW-UPS.md) | understood work that waits on something, and what it waits on |
| [docs/CAPTURE-REQUESTS.md](docs/CAPTURE-REQUESTS.md) | device output still needed, and what each request would settle |
| [docs/decisions/](docs/decisions/) | the MAC check's decision records; `council/DECISIONS.md` for the repository as a whole |
