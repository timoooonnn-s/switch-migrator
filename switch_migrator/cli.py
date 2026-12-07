"""Command-line entry point: flags in, the workflow run, an exit code out.

All the work lives in `switch_migrator.workflow`; this module only turns the
flags into its option types, checks them before any switch is touched, and
prints. The interactive menu drives the same workflow.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from rich.console import Console

from switch_migrator import (
    __version__,
    aixboms,
    anonymize,
    cabling_sheet,
    catalogue,
    config_check,
    explain,
    handover,
    health,
    location,
    mac_check,
    mlt_generate,
    paste_log,
    paths,
    standard,
    usage,
    verify,
    version_check,
    window,
)
from switch_migrator import manifest as manifest_mod
from switch_migrator import profiles as profiles_mod
from switch_migrator import snapshot as snapshot_mod
from switch_migrator.collectors.switch import Reads
from switch_migrator.config import (
    Config,
    ConfigError,
    Credentials,
    SwitchTarget,
    default_inventory,
    get_credentials,
    load_config,
    load_inventory,
    parse_switch_arg,
)
from switch_migrator.connection import enable_legacy_ssh_algorithms
from switch_migrator.menu import MenuStart, run_menu
from switch_migrator.models import FabricState, Platform, SwitchAudit
from switch_migrator.plan import Layout as PlanLayout
from switch_migrator.plan import pins_from_sheet, uids_from_sheet
from switch_migrator.report import console as console_report
from switch_migrator.report.migration import new_switch_names
from switch_migrator.report.progress import NullProgress, make_progress
from switch_migrator.workflow import recheck
from switch_migrator.workflow.collect import (
    CollectContext,
    Collected,
    CollectOptions,
    collect,
    collect_one_switch,
    make_runner,
    preview_commands,
    render_dry_run,
)
from switch_migrator.workflow.macs import after_recorder, mac_check_targets, run_mac_check
from switch_migrator.workflow.outputs import OutputOptions, write_outputs
from switch_migrator.workflow.report import (
    PlanSetup,
    Report,
    ReportOptions,
    build_report,
    print_changes,
    print_config_check,
    print_preflight,
)

log = logging.getLogger("switch_migrator")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="switch-migrator",
        usage="%(prog)s [collect | plan | verify SHEET] [options]",
        description="Migration toolkit for Extreme VOSS/ERS switches onto an SPB "
                    "fabric. Read-only: only 'show' commands are ever sent.",
        epilog="The three verbs of a migration, each a shorthand for flags:\n"
               "  collect        read the old switches once, keep a snapshot\n"
               "                 (= --migration-sheets --save-snapshot)\n"
               "  plan           place every link on the new switches, write the\n"
               "                 sheets and the new configs (= --plan; add\n"
               "                 --from-snapshot FILE to plan without SSH)\n"
               "  verify SHEET   after the window: check every moved link\n"
               "                 (= --verify-migration SHEET)\n"
               "and one that only looks at what they already wrote:\n"
               "  status         which of those steps this output folder holds,\n"
               "                 and what is left (= --status; reads no device)\n"
               "  commands       every command this tool can send and what each\n"
               "                 one is read for (reads no device, no config)\n"
               "No arguments at all opens the interactive menu.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-c", "--config", type=Path,
                        help="config file (default: the config.yaml in the "
                             "tool's home directory, --where shows which)")
    parser.add_argument("-i", "--inventory", type=Path,
                        help="inventory YAML with the switches to migrate")
    parser.add_argument("-s", "--switch", action="append", default=[],
                        metavar="NAME:PLATFORM[:HOST]",
                        help="add a switch on the CLI, e.g. old-sw-01:ers "
                             "(repeatable, combines with -i)")
    parser.add_argument("-o", "--output-dir", type=Path,
                        help="directory for reports and logs (default: "
                             "<home>/output, or $SM_OUTPUT_DIR; --where shows "
                             "which)")
    parser.add_argument("--no-fabric", action="store_true",
                        help="inventory/state report only: read and report each "
                             "switch's port/MLT/IST/VLAN state and do NOT collect "
                             "or compare against any DvR fabric. For isolated "
                             "environments whose VLANs/I-SIDs are intentionally "
                             "not in the fabric. DvR controllers and I-SID "
                             "conventions become optional in the config.")
    parser.add_argument("--extract-config", action="store_true",
                        help="also pull each VOSS switch's running-config and "
                             "write a neutralized, migration-ready extract "
                             "(port/MLT/VLAN/I-SID only, no secrets and no "
                             "addresses, uplinks annotated) to "
                             "<output>/config/<device>.cfg. Review before use - "
                             "it keeps port/VLAN/MLT names, so it is not "
                             "anonymised.")
    parser.add_argument("--migration-sheets", action="store_true",
                        help="add the migration-day deliverables: a per-port "
                             "info sheet, a DC cabling sheet (connected ports, "
                             "with empty NEW switch/port columns) and a "
                             "commands file with per-port MAC checks for the "
                             "new switch. Combine with --extract-config to "
                             "include the device config in that file.")
    parser.add_argument("--new-switch", metavar="NAME[,NAME...]", default="",
                        help="the new switch(es): A,B for one vIST pair, "
                             "A,B,C,D for two. The cabling sheet offers them in "
                             "a dropdown; --plan fills them pair by pair.")
    parser.add_argument("--aixboms", metavar="PATH", action="append", default=[],
                        type=Path,
                        help="read the AixBOMS cabling documentation: an "
                             "exported .csv or .xlsx, or a folder of them. "
                             "Repeatable. It fills the end device and Rack "
                             "(old) columns, gives --plan the END DEVICE's rack "
                             "to balance the new pairs on instead of the old "
                             "pair's name, and reconciles every port in BOTH "
                             "directions - a port the documentation has and the "
                             "switch does not is as much a finding as the other "
                             "way round. Written out whole as "
                             "aixboms-<stamp>.txt.")
    parser.add_argument("--read-new-switch", action="store_true",
                        help="read the --new-switch switches too, and keep the "
                             "plan off the ports that already have a device on "
                             "them. For a new switch that is already in service "
                             "rather than fresh from ZTP. Read-only, and "
                             "optional: a switch that cannot be reached is named "
                             "and the plan goes on without it.")
    parser.add_argument("--plan", action="store_true",
                        help="plan where every old link goes on the --new-switch "
                             "pair(s) and pre-fill the cabling sheet: dual-homed "
                             "links from port 1 up (same port on both peers, MLT "
                             "4xx), single-homed from the last access port down, "
                             "the last --new-uplinks ports never. Implies "
                             "--migration-sheets; works with --from-snapshot.")
    parser.add_argument("--new-ports", type=int, metavar="N",
                        help="--plan: ports on the new switch model (config "
                             "plan.ports)")
    parser.add_argument("--new-uplinks", type=int, metavar="N",
                        help="--plan: how many of the LAST ports are fabric "
                             "uplinks and never planned (config plan.uplinks)")
    parser.add_argument("--pins", type=Path, metavar="SHEET",
                        help="--plan: keep every NEW switch/port an edited "
                             "cabling sheet already has, and plan the rest "
                             "around them")
    parser.add_argument("--split-by-location", action="store_true",
                        help="give the cabling sheet one worksheet per "
                             "location instead of one for everything, so each "
                             "site's technicians get only their own links. "
                             "The location comes from the switch name (see the "
                             "'locations' section of the config).")
    parser.add_argument("--location-group", action="append", default=[],
                        metavar="NAME=LOC1,LOC2",
                        help="for this run only, put these locations on one "
                             "worksheet, e.g. --location-group "
                             "'Frankfurt=gx-11,gx-12'. Repeatable; replaces "
                             "the groups from the config. Implies "
                             "--split-by-location.")
    parser.add_argument("--csv", action="store_true",
                        help="additionally export the tables as CSV files")
    parser.add_argument("--no-excel", action="store_true",
                        help="skip the Excel report")
    parser.add_argument("--save-raw", action="store_true",
                        help="save the raw CLI output of every command under "
                             "<output>/raw/<device>/ (for troubleshooting and "
                             "--offline replays)")
    parser.add_argument("--offline", type=Path, metavar="RAW_DIR",
                        help="don't SSH anywhere; replay raw outputs previously "
                             "captured with --save-raw")
    parser.add_argument("--dry-run", action="store_true",
                        help="connect to nothing and print every command the "
                             "run would send to each device, then exit. Use it "
                             "to show a change board exactly what the tool "
                             "does - the list is produced by the real "
                             "collection code, not a written-down copy.")
    parser.add_argument("--save-snapshot", nargs="?", const="", metavar="FILE",
                        help="write the complete collected state to a JSON "
                             "snapshot (default: <output>/snapshot-<stamp>.json) "
                             "so any report can be regenerated later without "
                             "touching the switches again")
    parser.add_argument("--from-snapshot", type=Path, metavar="FILE",
                        help="produce the reports from a saved snapshot instead "
                             "of collecting: no SSH, no credentials, no load on "
                             "the devices")
    parser.add_argument("--manifest", action="store_true",
                        help="write a run manifest (<output>/manifest-<stamp>.json): "
                             "every command sent and its outcome, what failed, "
                             "which files were produced - an audit trail of the "
                             "pre-migration check")
    parser.add_argument("--handover", action="store_true",
                        help="collect this run's output into "
                             "<output>/handover-<stamp>/ with an index.html "
                             "tying it together - the folder to hand to a "
                             "reviewer, a change record or your future self")
    parser.add_argument("--health-check", action="store_true",
                        help="go/no-go check before the migration window: "
                             "flags anything already broken that the migration "
                             "would make worse (degraded MLTs, a down vIST, "
                             "lost uplink redundancy, VLANs with nowhere to "
                             "land). Sends no extra commands - it is derived "
                             "from the same collection.")
    parser.add_argument("--verify-migration", type=Path, metavar="SHEET",
                        help="after the window: read the filled-in cabling "
                             "sheet (.xlsx or .csv) and check every re-patched "
                             "link on the NEW switches - link up, expected MACs "
                             "back, LLDP neighbor, VLANs and MLT membership. "
                             "The switches named here are the ones to collect.")
    parser.add_argument("--check-config", nargs="?", const="", default=None,
                        metavar="DIR",
                        help="after pasting: read the running-config of every new "
                             "switch with a generated config in DIR (default "
                             "<output>/config/new, from --plan) and list every "
                             "statement of the file the switch does not have - a "
                             "rejected line scrolls past in a paste. The file "
                             "names are the switches to read.")
    parser.add_argument("--adopt", action="store_true",
                        help="with --check-config: write what each switch has "
                             "that its file does not ask for to "
                             "<output>/config/adopted/<switch>.adopted.txt, "
                             "grouped by whether it can be folded back into "
                             "config.yaml, needs a decision first, or must "
                             "never be adopted (the fabric's own lines, link "
                             "state). A window ends with the switch and the "
                             "file diverged; the next plan starts from the file.")
    parser.add_argument("--preflight", nargs="?", const="", default=None, metavar="DIR",
                        help="before pasting: read every new switch with a "
                             "generated config in DIR (default <output>/config/new) "
                             "and check the file fits it - ports that do not exist "
                             "or run IS-IS, ports already in use, MLT ids already "
                             "taken. Reads only; the file names are the switches.")
    parser.add_argument("--changes-since", type=Path, metavar="SNAPSHOT",
                        help="compare the switches read now (or --from-snapshot) "
                             "with the snapshot the plan was made from: ports "
                             "that came up or went down, other neighbours or "
                             "devices, changed VLANs and MLTs - what the cabling "
                             "sheet does not know yet. Use with --migration-sheets "
                             "so VLANs and MACs are read as well.")
    parser.add_argument("--mac-snapshot", type=Path, metavar="DIR",
                        help="also save a migration-check snapshot of every "
                             "switch read in this run, on the same sessions - "
                             "the baseline for --mac-baseline. Take it of the "
                             "OLD switches before the window (the day before "
                             "and right before is better than once). DIR must "
                             "not exist yet.")
    parser.add_argument("--mac-baseline", type=Path, action="append",
                        default=[], metavar="DIR",
                        help="with --verify-migration: also check every "
                             "end-device MAC the old switches learned - back "
                             "anywhere, right VLAN, on the port the sheet "
                             "says? DIR is a --mac-snapshot folder, a "
                             "migration-check snapshot, or a --save-raw folder "
                             "of old ERS switches taken with --migration-sheets. "
                             "Repeatable: several baselines are merged.")
    parser.add_argument("--mac-watch", action="store_true",
                        help="with --mac-baseline: read the new switches again "
                             "every interval until every MAC is back or the "
                             "number stops falling (config mac_check: "
                             "interval / rounds / stable; default 120 s, 15 "
                             "rounds, 3)")
    parser.add_argument("--verify-watch", action="store_true",
                        help="with --verify-migration: verify again every "
                             "interval until every moved link passes or the "
                             "number not passing stops falling. A host that "
                             "has not sent a frame since the cutover has no "
                             "MAC on its new port yet, so the first "
                             "verification always over-reports (config "
                             "verify_watch: interval / rounds / stable; "
                             "default 60 s, 10 rounds, 2). Ctrl-C ends the "
                             "watch, not the run.")
    parser.add_argument("--sheet-name", metavar="NAME", default="",
                        help="worksheet to read from the .xlsx given to "
                             "--verify-migration / --generate-mlt (default: "
                             "the 'Cabling' sheet)")
    parser.add_argument("--generate-mlt", type=Path, metavar="SHEET",
                        help="generate the VOSS MLT config blocks for the new "
                             "switches from a filled-in cabling sheet, to "
                             "<output>/config/mlt-blocks.cfg. Reads no device.")
    parser.add_argument("--no-smlt", action="store_true",
                        help="--generate-mlt: emit plain single-switch MLTs "
                             "instead of SMLT pairs")
    parser.add_argument("--profile", metavar="NAME",
                        help="apply a named profile from the profiles file: "
                             "inventory, output dir, new switch, save-raw, "
                             "manifest, offline replay, location groups. Any "
                             "flag given explicitly on the command line wins "
                             "over the profile's value.")
    parser.add_argument("--profiles-file", type=Path,
                        help="where the named profiles live (default: the "
                             "profiles.yaml in the tool's home directory)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="also print the ports/MLTs/fabric tables to the console")
    parser.add_argument("--debug", action="store_true",
                        help="debug logging (includes netmiko)")
    parser.add_argument("--menu", action="store_true",
                        help="open the interactive toolkit menu (also the "
                             "default when no arguments are given): select "
                             "switches, collect once, then produce any output "
                             "from that same data")
    parser.add_argument("--where", action="store_true",
                        help="print the home directory the config, the "
                             "inventory and the profiles come from, where the "
                             "reports go, and every place that was searched - "
                             "then exit. Reads nothing else.")
    parser.add_argument("--status", action="store_true",
                        help="print which steps of this migration window the "
                             "output folder already holds - the snapshot, the "
                             "sheets and configs, the preflight, the config "
                             "check, the verification, the handover - how far "
                             "the Done column got, and what is left to run. "
                             "Reads files only: no device, no credentials.")
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def setup_logging(output_dir: Path, debug: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.FileHandler(output_dir / "switch-migrator.log")
    ]
    stderr = logging.StreamHandler(sys.stderr)
    stderr.setLevel(logging.DEBUG if debug else logging.WARNING)
    handlers.append(stderr)
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )
    if not debug:
        logging.getLogger("paramiko").setLevel(logging.WARNING)
        logging.getLogger("netmiko").setLevel(logging.WARNING)



# --------------------------------------------------------------------------
# where the files are
# --------------------------------------------------------------------------

# the paths that name a file to READ. A relative one is looked up in the
# working directory first and in the tool's home second (paths.input_path);
# the ones that name something to WRITE (-o, --mac-snapshot, --save-snapshot)
# stay exactly as typed, because a run writes where it was told to.
_INPUT_PATHS = ("inventory", "offline", "from_snapshot", "pins", "changes_since",
                "verify_migration", "generate_mlt")


def _resolve_paths(args: argparse.Namespace) -> None:
    """Fill in the paths the command line left open from the tool's home, and
    find the relative ones it did name (paths.py).

    Nothing has been read yet when this runs, so the profile, the log file and
    every report agree on one set of paths - whatever directory the tool was
    started from. --output-dir is left for later: a profile may still set it.
    """
    args.config = (paths.input_path(args.config) if args.config
                   else paths.config_file())
    args.profiles_file = (paths.input_path(args.profiles_file) if args.profiles_file
                          else paths.profiles_file())
    for attr in _INPUT_PATHS:
        given = getattr(args, attr)
        if given is not None:
            setattr(args, attr, paths.input_path(given))
    args.mac_baseline = [paths.input_path(p) for p in args.mac_baseline]


def _print_where(args: argparse.Namespace, console: Console) -> int:
    """--where: the resolved paths, and every place that was searched. Reads
    no config, creates no directory - it answers 'which config is it using?'
    when something is missing, which is exactly when nothing else may run."""
    home = paths.home()
    console.print(f"[bold]switch-migrator {__version__}[/bold]")
    rows = [
        ("home", home, "holds config.yaml" if (home / paths.CONFIG_NAME).is_file()
                       else "[yellow]no config.yaml here yet[/yellow]"),
        ("config", args.config, "" if args.config.is_file() else "[yellow]missing[/yellow]"),
        ("inventory", paths.inventory_file(),
         "used when neither -i nor the config names one"),
        ("profiles", args.profiles_file,
         "" if args.profiles_file.is_file() else "none yet"),
        ("output", args.output_dir or paths.output_root(), ""),
    ]
    # soft_wrap: a path cut in half by the terminal width is no answer
    for name, value, note in rows:
        console.print(f"  {name:<10} {value}" + (f"  [dim]{note}[/dim]" if note else ""),
                      soft_wrap=True)
    for i, place in enumerate(paths.looked_in()):
        console.print(f"  [dim]{'searched' if i == 0 else '':<10} {place}[/dim]",
                      soft_wrap=True)
    for var in (paths.HOME_ENV, paths.OUTPUT_ENV):
        set_to = os.environ.get(var)
        console.print(f"  [dim]{var:<13}{set_to if set_to else '(not set)'}[/dim]",
                      soft_wrap=True)
    return 0


def _print_status(output_dir: Path, console: Console) -> int:
    """--status: which steps of this window the output folder holds, and what
    is left. Reads no config and contacts nothing, so it answers 'where are we'
    while something else is still running."""
    console.print(f"[bold]switch-migrator {__version__}[/bold]")
    window.render(window.read(output_dir), console)
    return 0


# --------------------------------------------------------------------------
# checks before the run
# --------------------------------------------------------------------------

def _load_sheet(path: Path, args: argparse.Namespace) -> cabling_sheet.Sheet:
    return cabling_sheet.load(path, sheet_name=args.sheet_name or None)


def _targets_from_sheet(args: argparse.Namespace,
                        console: Console) -> list[SwitchTarget]:
    """The switches to verify are the ones the sheet says links moved to."""
    try:
        sheet = _load_sheet(args.verify_migration, args)
    except cabling_sheet.SheetError as exc:
        raise ConfigError(str(exc)) from None
    names = sorted(sheet.by_new_switch())
    if not names:
        raise ConfigError(
            f"{args.verify_migration}: no row has both a NEW switch and a NEW "
            f"port yet, so there is nothing to verify")
    console.print(f"Verifying against {len(names)} new switch(es) named in the "
                  f"sheet: {', '.join(names)} [dim](assumed VOSS; use -s to "
                  f"say otherwise)[/dim]")
    return [SwitchTarget(name=n, host=n, platform=Platform.VOSS) for n in names]


def _check_mac_args(args: argparse.Namespace, from_snapshot: Path | None,
                    console: Console | None = None) -> None:
    """--mac-snapshot / --mac-baseline / --mac-watch: everything that can be
    wrong, before any switch is read."""
    if not (args.mac_snapshot or args.mac_baseline or args.mac_watch):
        return
    if args.mac_watch and not args.mac_baseline:
        raise ConfigError("--mac-watch goes with --mac-baseline")
    if args.mac_baseline and not args.verify_migration:
        raise ConfigError(
            "--mac-baseline goes with --verify-migration: it is the BEFORE side, and "
            "the verification reads the AFTER side off the new switches. To compare "
            "two folders you already have, with no switch touched, use the menu's "
            "'Compare MAC snapshots' or `migration-check diff --before DIR --after DIR` "
            "(same install)")
    if args.mac_snapshot and args.verify_migration:
        raise ConfigError("--mac-snapshot records a baseline of the OLD switches; "
                          "a verification with --mac-baseline saves the new "
                          "switches' snapshot by itself (mac-check-<stamp>/after)")
    if from_snapshot or args.generate_mlt:
        raise ConfigError("the MAC options read switches; they cannot run from a "
                          "saved snapshot or with --generate-mlt")
    if args.mac_snapshot and args.mac_snapshot.exists() and (
            not args.mac_snapshot.is_dir() or any(args.mac_snapshot.iterdir())):
        raise ConfigError(f"--mac-snapshot: {args.mac_snapshot} exists and is not "
                          f"an empty folder - a snapshot is never overwritten")
    missing = [str(p) for p in args.mac_baseline if not p.is_dir()]
    if missing:
        raise ConfigError(f"--mac-baseline: no such folder: {', '.join(missing)}")
    port_fdb = mac_check.baselines_read_through_the_port_fdb(list(args.mac_baseline))
    if port_fdb and console is not None:
        console.print(
            f"[bold yellow]MAC baseline:[/bold yellow] {len(port_fdb)} old VOSS "
            f"folder(s) hold 'show interfaces gigabitEthernet fdb-entry' and not "
            f"'show vlan mac-address-entry'. Their MACs ARE compared, but that "
            f"table prints no TUNNEL column, so a MAC learned over the fabric "
            f"counts as local: {', '.join(port_fdb)}")


def _check_verify_args(args: argparse.Namespace) -> None:
    """--verify-watch: wrong before any switch is read."""
    if not args.verify_watch:
        return
    if not args.verify_migration:
        raise ConfigError("--verify-watch goes with --verify-migration")
    if args.from_snapshot:
        raise ConfigError("--verify-watch reads the new switches again; it cannot "
                          "run from a saved snapshot")


def _check_plan_args(args: argparse.Namespace, cfg: Config) -> PlanSetup:
    """--plan: the new switches and their layout, and the pins. Everything that can
    be wrong is found before any switch is read."""
    args.migration_sheets = True
    names = new_switch_names(args.new_switch)
    if not names:
        raise ConfigError("--plan needs the new switches: --new-switch A,B "
                          "(a vIST pair; A,B,C,D for two pairs)")
    if len(set(names)) != len(names):
        raise ConfigError(f"--new-switch names a switch twice: {args.new_switch}")
    ports = args.new_ports if args.new_ports is not None else cfg.plan.ports
    uplinks = args.new_uplinks if args.new_uplinks is not None else cfg.plan.uplinks
    if ports is None or uplinks is None:
        raise ConfigError("--plan needs the new model's layout: --new-ports N "
                          "--new-uplinks N (or plan: {ports: 52, uplinks: 4} in "
                          "config.yaml) - the last N ports are the fabric uplinks")
    try:
        layout = PlanLayout(ports=ports, uplinks=uplinks, media=cfg.plan.media)
        standard.mlt_name_for_new_lag("1/1", cfg.plan.mlt_name)
    except (ValueError, standard.ConventionError) as exc:
        raise ConfigError(f"--plan: {exc}") from None
    if not args.pins:
        return PlanSetup(layout)
    try:
        rows = _load_sheet(args.pins, args).rows
    except cabling_sheet.SheetError as exc:
        raise ConfigError(f"--pins: {exc}") from None
    return PlanSetup(layout, pins_from_sheet(rows), uids_from_sheet(rows))


def _run_generate_mlt(args: argparse.Namespace, cfg: Config,
                      console: Console) -> int:
    """--generate-mlt: cabling sheet in, MLT config blocks out. No device.

    It takes the config for the same reason the per-new-switch renderer does:
    the MLT name template, the member port's hygiene lines and the auto-sense
    switch are all `plan:` settings, and the two files this tool writes have to
    agree about them. `--generate-mlt` used the hard-coded defaults until
    2026-12-03, so a site that had changed `plan.mlt_name` got one name in
    `config/new/<switch>.cfg` and another in `config/mlt-blocks.cfg`.
    """
    try:
        sheet = _load_sheet(args.generate_mlt, args)
    except cabling_sheet.SheetError as exc:
        console.print(f"[bold red]Cabling sheet:[/bold red] {exc}")
        return 2
    result = mlt_generate.plan(sheet, smlt=not args.no_smlt,
                               name_template=cfg.plan.mlt_name)
    text = mlt_generate.render(result, source=str(args.generate_mlt),
                               member_lines=cfg.plan.mlt_member_lines,
                               auto_sense=cfg.plan.auto_sense_off)
    path = args.output_dir / "config" / "mlt-blocks.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

    for problem in sheet.problems:
        console.print(f"[yellow]{problem}[/yellow]")
    for problem in result.problems:
        console.print(f"[bold yellow]![/bold yellow] {problem}")
    per_switch = result.by_switch
    console.print(f"[bold]{len(result.plans)} MLT(s)[/bold] across "
                  f"{len(per_switch)} new switch(es) from "
                  f"{len(sheet.migrated)} re-patched link(s)")
    for switch, plans in sorted(per_switch.items()):
        for p in plans:
            flags = " ".join(f for f, on in (("smlt", p.smlt), ("lacp", p.lacp),
                                             ("flex-uni", p.flex_uni)) if on)
            console.print(f"  {switch}  MLT {p.mlt_id} \"{p.name}\"  "
                          f"members {','.join(p.members)}  [dim]{flags}[/dim]")
    console.print(f"Written: [bold]{path}[/bold]")
    console.print("[dim]Review before pasting - LACP and the SMLT peer are "
                  "the two things this cannot know from the sheet alone.[/dim]")
    return 1 if result.problems else 0


def _render_health(report: health.HealthReport, console: Console) -> None:
    counts = report.counts()
    verdict = report.verdict
    color = {health.BLOCK: "bold red", health.WARN: "bold yellow",
             health.OK: "bold green"}.get(verdict, "bold")
    console.print(f"\n[{color}]Pre-migration health: {verdict}[/{color}] - "
                  f"{counts[health.BLOCK]} switch(es) blocked, "
                  f"{counts[health.WARN]} with warnings, "
                  f"{counts[health.UNKNOWN]} not judged, "
                  f"{counts[health.OK]} clean")
    for f in report.blockers:
        console.print(f"  [red]BLOCK[/red] {f.switch} {f.check}: {f.detail}")
        if f.action:
            console.print(f"        [dim]{f.action}[/dim]")


def _apply_cli_profile(args: argparse.Namespace, console: Console) -> None:
    """--profile NAME: fill in run values from the named profile, but only
    where the command line kept the parser default - an explicit flag always
    wins over the profile."""

    try:
        profiles = profiles_mod.load_profiles(args.profiles_file)
    except profiles_mod.ProfileError as exc:
        raise ConfigError(str(exc)) from None
    prof = profiles.get(args.profile)
    if prof is None:
        known = ", ".join(sorted(profiles)) or "(none)"
        raise ConfigError(f"no profile '{args.profile}' in "
                          f"{args.profiles_file} - known: {known}")
    if "inventory" in prof and args.inventory is None:
        args.inventory = prof["inventory"]
    if "output_dir" in prof and args.output_dir is None:
        args.output_dir = prof["output_dir"]
    if "offline" in prof and args.offline is None:
        args.offline = prof["offline"]
    if "new_switch" in prof and not args.new_switch:
        args.new_switch = prof["new_switch"]
    for key, attr in (("save_raw", "save_raw"), ("manifest", "manifest"),
                      ("split_by_location", "split_by_location")):
        if prof.get(key) and not getattr(args, attr):
            setattr(args, attr, True)
    if prof.get("auto_snapshot") and args.save_snapshot is None:
        args.save_snapshot = ""        # the default-name sentinel
    if prof.get("location_groups") and not args.location_group:
        args.location_group = [f"{g}={','.join(m)}"
                               for g, m in prof["location_groups"].items()]
    console.print(f"[dim]Profile '{args.profile}' applied from "
                  f"{args.profiles_file}.[/dim]")


# --------------------------------------------------------------------------
# flags -> workflow options
# --------------------------------------------------------------------------

def _collect_options(args: argparse.Namespace) -> CollectOptions:
    return CollectOptions(
        reads=Reads.for_run(extract_config=args.extract_config,
                            migration_sheets=args.migration_sheets,
                            verify=bool(args.verify_migration),
                            check_config=_reads_generated(args)),
        fabric=not args.no_fabric, offline=args.offline, dry_run=args.dry_run,
        raw_dir=(args.output_dir / "raw") if args.save_raw else None)


def _report_options(args: argparse.Namespace, cfg: Config, run: _Run) -> ReportOptions:
    split = None
    if args.migration_sheets and (args.split_by_location or args.location_group):
        split = cfg.locations
        if args.location_group:
            # a per-run scope replaces the config's groups, but keeps the name
            # patterns - those describe the estate, not this window
            split = replace(split, groups=location.parse_group_args(args.location_group))
    return ReportOptions(
        fabric_checked=not args.no_fabric, migration_sheets=args.migration_sheets,
        new_switches=new_switch_names(args.new_switch), plan=run.plan,
        split=split, health=args.health_check, verify_sheet=run.verify_sheet,
        check_config=run.check_config, changes_since=run.changes_since,
        preflight=run.preflight, doc=run.doc)


def _output_options(args: argparse.Namespace, stamp: str) -> OutputOptions:
    return OutputOptions(output_dir=args.output_dir, stamp=stamp,
                         excel=not args.no_excel, csv=args.csv,
                         extract_config=args.extract_config,
                         commands=args.migration_sheets, new_switch=args.new_switch,
                         adopt=args.adopt)


@dataclass
class _Run:
    """What the checks before the run produced."""
    cfg: Config
    targets: list[SwitchTarget]
    creds: Credentials
    dvr_creds: Credentials
    plan: PlanSetup | None = None
    verify_sheet: cabling_sheet.Sheet | None = None
    check_config: dict[str, str] | None = None
    changes_since: tuple[list[SwitchAudit], str] | None = None
    preflight: dict[str, str] | None = None
    doc: aixboms.DocImport | None = None


def _reads_generated(args: argparse.Namespace) -> bool:
    """--check-config or --preflight: a run about the generated configs."""
    return args.check_config is not None or args.preflight is not None


def _config_check_only(args: argparse.Namespace) -> bool:
    """A config check (before or after the paste) on its own reads the new
    switches and nothing else: no fabric to compare, no DvR controllers to log
    in to."""
    return _reads_generated(args) and not (
        args.migration_sheets or args.verify_migration or args.health_check
        or args.extract_config or args.plan)


def _load_generated(value: str, flag: str, args: argparse.Namespace,
                    targets: list[SwitchTarget],
                    console: Console) -> tuple[dict[str, str], list[SwitchTarget]]:
    """The generated configs `flag` is about, and the switches to read for them."""
    folder = (paths.input_path(Path(value)) if value
              else args.output_dir / "config" / "new")
    if not folder.exists():
        raise ConfigError(f"{flag}: {folder} does not exist - run --plan "
                          f"first, or name the folder of generated configs")
    generated = config_check.load_generated(folder)
    if not generated:
        raise ConfigError(f"{flag}: no .cfg file in {folder}")
    if not targets:
        console.print(f"{flag}: reading the {len(generated)} new switch(es) named "
                      f"by the files in {folder}: {', '.join(sorted(generated))} "
                      f"[dim](assumed VOSS; use -i/-s to say otherwise)[/dim]")
        targets = [SwitchTarget(name=n, host=n, platform=Platform.VOSS)
                   for n in sorted(generated)]
    return generated, targets


@dataclass
class _AfterInputs:
    """What the checks after a change read before any switch is: the sheet to
    verify, the configs to check, the plan's snapshot - and, when they name
    the switches, the switches."""
    targets: list[SwitchTarget]
    verify_sheet: cabling_sheet.Sheet | None = None
    check_config: dict[str, str] | None = None
    changes_since: tuple[list[SwitchAudit], str] | None = None
    preflight: dict[str, str] | None = None


def _after_inputs(args: argparse.Namespace, targets: list[SwitchTarget],
                  cfg: Config, console: Console) -> _AfterInputs:
    out = _AfterInputs(targets)
    if args.verify_migration:
        try:
            out.verify_sheet = _load_sheet(args.verify_migration, args)
        except cabling_sheet.SheetError as exc:
            raise ConfigError(str(exc)) from None
        if not out.targets:
            # the sheet already names the switches to check: the new ones the
            # links were moved onto. They are fabric leaves, hence VOSS.
            out.targets = _targets_from_sheet(args, console)
    if args.check_config is not None:
        out.check_config, out.targets = _load_generated(
            args.check_config, "--check-config", args, out.targets, console)
    elif args.adopt:
        # Nothing to adopt FROM: the file is one half of the comparison, and
        # without it there is no "what the switch has that the file does not".
        raise ConfigError(
            "--adopt goes with --check-config: it writes out what the check "
            "finds on the switch and not in the generated config. Run "
            "`switch-migrator --check-config --adopt`.")
    if args.preflight is not None:
        out.preflight, out.targets = _load_generated(
            args.preflight, "--preflight", args, out.targets, console)
    if _config_check_only(args):
        # nothing to compare against a fabric: the whole run is --no-fabric
        args.no_fabric = True
    if args.changes_since is not None:
        try:
            before, _, _ = snapshot_mod.load(args.changes_since)
        except snapshot_mod.SnapshotError as exc:
            raise ConfigError(f"--changes-since: {exc}") from None
        # under TODAY's config, so a drift report never shows a port that only
        # "changed" because core_switch_patterns was edited in between
        usage.reclassify(before, cfg)
        out.changes_since = (before, args.changes_since.name)
    return out


def _prepare(args: argparse.Namespace, console: Console) -> _Run:
    """Everything that can be wrong, found before any switch is touched."""
    from_snapshot = args.from_snapshot
    # generating MLT blocks reads a sheet, not a fabric; a snapshot run
    # compares nothing. Neither needs the DvR/I-SID sections to be present.
    cfg = load_config(args.config,
                      require_fabric=(not args.no_fabric and not from_snapshot
                                      and not args.generate_mlt
                                      and not _config_check_only(args)))
    targets = _named_targets(args, cfg, console)
    if args.location_group:
        try:
            location.parse_group_args(args.location_group)
        except ValueError as exc:
            raise ConfigError(str(exc)) from None
    inputs = _after_inputs(args, targets, cfg, console)
    targets = inputs.targets
    _check_mac_args(args, from_snapshot, console)
    _check_verify_args(args)
    if args.save_snapshot:          # an explicit file name, not the '' sentinel
        try:
            snapshot_mod.check_target(Path(args.save_snapshot))
        except snapshot_mod.SnapshotError as exc:
            raise ConfigError(str(exc)) from None
    plan = _check_plan_args(args, cfg) if args.plan else None
    if not targets and not from_snapshot and not args.generate_mlt:
        raise ConfigError("no switches given: use -i inventory.yaml and/or "
                          "-s NAME:PLATFORM[:HOST]")
    dupes = sorted(n for n, c in Counter(t.name for t in targets).items() if c > 1)
    if dupes:
        raise ConfigError(f"duplicate switch names: {', '.join(dupes)}")
    if (args.split_by_location or args.location_group) and not args.migration_sheets:
        console.print("[yellow]--split-by-location/--location-group only affect the "
                      "cabling sheet - add --migration-sheets for them to have any "
                      "effect.[/yellow]")
    creds, dvr_creds = _credentials(args, cfg)
    doc = _read_aixboms(args, targets, console)
    return _Run(cfg, targets, creds, dvr_creds, plan, inputs.verify_sheet,
                inputs.check_config, inputs.changes_since, inputs.preflight, doc)


def _read_aixboms(args: argparse.Namespace, targets: list[SwitchTarget],
                  console: Console) -> aixboms.DocImport | None:
    """The AixBOMS exports, read before any switch is touched.

    A file that cannot be read is a ConfigError and the run stops: the export
    is the thing the plan places the new pairs with, and a run that silently
    went on without it would produce a plan that LOOKS located and is not -
    the same shape of failure as a DvR table that could not be read (D36).
    """
    if not args.aixboms:
        return None
    missing = [str(p) for p in args.aixboms if not p.exists()]
    if missing:
        raise ConfigError(f"--aixboms: no such file or folder: {', '.join(missing)}")
    try:
        imp = aixboms.read_exports(args.aixboms, [t.name for t in targets])
    except aixboms.AixbomsError as exc:
        raise ConfigError(f"--aixboms: {exc}") from None
    if not imp.links:
        console.print(f"[yellow]--aixboms: {imp.source} has no link rows this "
                      f"tool could read ({imp.rows} row(s), "
                      f"{len(imp.unplaced)} unplaced) - the plan will place on "
                      f"the old pair's name as it did before.[/yellow]")
    return imp


def _named_targets(args: argparse.Namespace, cfg: Config,
                   console: Console) -> list[SwitchTarget]:
    """The switches named by -i/-s, or the default inventory when none are."""
    if not args.inventory and not args.switch and not args.from_snapshot \
            and not args.generate_mlt and not args.verify_migration \
            and not _reads_generated(args):
        # no switches named anywhere: fall back to the config's default
        # inventory (or a ./switches.yaml), so routine runs need no -i
        fallback = default_inventory(cfg)
        if fallback is not None:
            args.inventory = fallback
            console.print(f"[dim]Using default inventory: {fallback}[/dim]")
    targets: list[SwitchTarget] = []
    if args.inventory:
        targets.extend(load_inventory(args.inventory))
    targets += [parse_switch_arg(raw) for raw in args.switch]
    return targets


def _credentials(args: argparse.Namespace,
                 cfg: Config) -> tuple[Credentials, Credentials]:
    """Switch and DvR credentials; nothing is prompted for a run that connects
    to nothing."""
    if args.offline or args.dry_run or args.generate_mlt or args.from_snapshot:
        offline = Credentials("offline", "offline")
        return offline, offline
    creds = get_credentials("switches", "SM")
    # no-fabric mode never touches a DvR, so don't prompt for its creds
    dvr_creds = creds if args.no_fabric else get_credentials(
        "DvR controllers", "SM_DVR", fallback=creds)
    if cfg.ssh.legacy_algorithms:
        # initialize once on the main thread before any worker connects
        enable_legacy_ssh_algorithms()
    return creds, dvr_creds


# --------------------------------------------------------------------------
# the runs
# --------------------------------------------------------------------------

def _run_dry_run(args: argparse.Namespace, run: _Run, console: Console) -> int:
    mac_for: set[str] = set()
    if args.mac_snapshot:
        mac_for = {t.name for t in run.targets}
    elif args.mac_baseline and run.verify_sheet is not None:
        mac_for = {t.name for t in mac_check_targets(run.targets, run.verify_sheet)}
    render_dry_run(preview_commands(
        run.targets, run.cfg, _collect_options(args),
        dvrs=[] if args.no_fabric else run.cfg.dvr_controllers, mac_for=mac_for),
        console)
    return 0


def _read_new_switches(args: argparse.Namespace, run: _Run, opts: CollectOptions,
                       console: Console) -> None:
    """Read the switches on --new-switch and record which ports are already in use.

    For a new switch that is already running with devices plugged into it, not
    one fresh from ZTP (R23): the planner otherwise fills it from port 1 up and
    the sheet sends an installer to a port with a cable already in it.

    Opt-in, and failure is not fatal. The plan has to work with no connection
    to the new switches at all - that is the normal case, days before a window,
    and often from a snapshot - so a switch that cannot be read is named here,
    left out, and named again in the plan's own hints.
    """
    if run.plan is None or not args.read_new_switch:
        return
    names = new_switch_names(args.new_switch)
    if not names:
        return
    console.print(f"--read-new-switch: reading {', '.join(names)} to find the "
                  f"ports already in use [dim](assumed VOSS)[/dim]")
    in_use: dict[str, set[str]] = {}
    with NullProgress() as progress:
        context = CollectContext(run.cfg, opts, progress, None)
        for name in names:
            audit = collect_one_switch(
                SwitchTarget(name=name, host=name, platform=Platform.VOSS),
                run.creds, context)
            if not audit.reachable:
                console.print(f"  [yellow]{name} could not be read "
                              f"({'; '.join(audit.errors) or 'no reason given'})[/yellow] "
                              f"- planning without it")
                continue
            in_use[name] = usage.ports_in_use(audit)
            console.print(f"  {name}: {len(in_use[name])} port(s) already in use")
    if in_use:
        run.plan = replace(run.plan, in_use=in_use)


def _collect_or_load(args: argparse.Namespace, run: _Run, opts: CollectOptions,
                     recorder: mac_check.SnapshotRecorder | None,
                     console: Console) -> Collected | int:
    """The state to report on: from the devices, or from a snapshot. An int is
    an exit code - the run cannot go on."""
    if args.from_snapshot:
        try:
            audits, fabric, meta = snapshot_mod.load(args.from_snapshot)
        except snapshot_mod.SnapshotError as exc:
            console.print(f"[bold red]Snapshot error:[/bold red] {exc}")
            return 2
        console.print(f"[bold]switch-migrator {__version__}[/bold] - "
                      f"{snapshot_mod.describe(meta, audits)}")
        console.print("[yellow]No device was contacted: reporting from the "
                      "saved snapshot.[/yellow]")
        if stale := snapshot_mod.staleness(meta, run.cfg.snapshot_stale_days):
            console.print(f"[bold yellow]{stale}[/bold yellow]")
        # A snapshot carries facts; the policy on top of them is this run's.
        # Without this, a wrong `core_switch_patterns` was only fixable by
        # re-reading every old switch - inside the window, after the
        # collection was the expensive part (see usage.reclassify).
        usage.reclassify(audits, run.cfg)
        return Collected(audits, fabric)

    if args.no_fabric:
        console.print(f"[bold]switch-migrator {__version__}[/bold] - read-only "
                      f"inventory of {len(run.targets)} switch(es) "
                      f"[yellow](--no-fabric: no DvR comparison)[/yellow]")
    else:
        console.print(f"[bold]switch-migrator {__version__}[/bold] - read-only "
                      f"audit of {len(run.targets)} switch(es) against "
                      f"{len(run.cfg.dvr_controllers)} DvR controller(s)")
    dvrs = 0 if args.no_fabric else len(run.cfg.dvr_controllers)
    with make_progress(console, len(run.targets), dvrs) as progress:
        collected = collect(run.targets, run.creds, run.dvr_creds,
                            CollectContext(run.cfg, opts, progress, recorder))
    if args.mac_snapshot and recorder is not None:
        console.print(f"MAC snapshot (migration-check baseline): "
                      f"[bold]{recorder.path}[/bold]")
    if not args.no_fabric:
        fabric = collected.fabric
        if not fabric.dvrs_ok:
            console.print("[bold red]No DvR controller could be read - aborting, "
                          "there is no fabric state to compare against.[/bold red]")
            for err in fabric.dvr_errors:
                console.print(f"  [red]{err}[/red]")
            console.print("[dim]The switches were read successfully; re-run with "
                          "--no-fabric for an inventory report without the fabric "
                          "comparison.[/dim]")
            return 1
        _print_fabric_state(fabric, console)
    return collected


#: DvR errors printed in full under the fabric-state line; the rest are counted
_DVR_ERRORS_SHOWN = 5


def _print_fabric_state(fabric: FabricState, console: Console) -> None:
    """What was actually read from the controllers, in numbers an operator can
    act on, and every error in words.

    The I-SID count on its own hid the failure that mattered: `show isis spbm
    i-sid all` says an I-SID EXISTS, `show dvr interfaces` says which VLAN it
    carries, and only the second one can be lost while the first succeeds. On
    2026-12-03 it was, on every controller at once, and the line read
    "Fabric state: 1174 I-SIDs from dvr-01, dvr-02 (1 DvR error(s))" - a
    healthy-looking number, a yellow count, and no VLAN attachments at all
    behind it. So the attachments are counted separately and in red when there
    are none, and the errors are printed rather than tallied: a DvR error is
    never routine, and burying it in the Issues sheet meant nobody read it
    until the plan was wrong.
    """
    from_dvr = sum(1 for rec in fabric.isids.values() if "dvr" in rec.sources)
    colour = "red" if not from_dvr else "bold"
    console.print(f"Fabric state: {len(fabric.isids)} I-SIDs, "
                  f"[{colour}]{from_dvr}[/{colour}] of them from DvR "
                  f"interfaces, read from {', '.join(fabric.dvrs_ok)}")
    if not from_dvr:
        console.print("[bold red]  Not one DvR interface was read from any "
                      "controller. The I-SIDs above come from IS-IS and the "
                      "controllers' own attachments only, so the fabric's "
                      "VLAN <-> I-SID statement is missing and VLANs that ARE "
                      "in the fabric will compare as not attached. Fix the "
                      "error(s) below before planning from this run."
                      "[/bold red]")
    for err in fabric.dvr_errors[:_DVR_ERRORS_SHOWN]:
        console.print(f"  [yellow]{err}[/yellow]")
    if len(fabric.dvr_errors) > _DVR_ERRORS_SHOWN:
        console.print(f"  [yellow]... and "
                      f"{len(fabric.dvr_errors) - _DVR_ERRORS_SHOWN} more DvR "
                      f"error(s); all of them are in the Issues sheet[/yellow]")


def _print_verification(report: verify.VerifyReport, console: Console) -> None:
    counts = report.counts()
    color = "bold red" if counts[verify.FAIL] else (
        "bold yellow" if counts[verify.WARN] else "bold green")
    console.print(f"\n[{color}]Migration verification:[/{color}] "
                  f"{counts[verify.PASS]} pass, {counts[verify.WARN]} warn, "
                  f"{counts[verify.FAIL]} fail, "
                  f"{counts[verify.PENDING]} not migrated yet")
    for problem in report.problems:
        console.print(f"  [yellow]{problem}[/yellow]")
    for v in report.verdicts:
        if v.result == verify.FAIL:
            console.print(f"  [red]FAIL[/red] {v.uid} {v.old_switch} "
                          f"{v.old_port} -> {v.new_switch} {v.new_port}: {v.why}")


def _print_findings(report: Report, console: Console) -> None:
    """The console lines of the checks a report carries."""
    if report.health is not None:
        _render_health(report.health, console)
    if report.verify is not None:
        _print_verification(report.verify, console)
    if report.config_check is not None:
        print_config_check(report.config_check, console)
    if report.changes is not None:
        print_changes(report.changes, console)
    if report.preflight is not None:
        print_preflight(report.preflight, console)


def _watch_verification(args: argparse.Namespace, run: _Run, collected: Collected,
                        report: Report, console: Console
                        ) -> tuple[list[SwitchAudit], Report]:
    """--verify-watch: verify again every interval until it settles.

    The round the reports, the exit code and the snapshot come from is the LAST
    one - anything else would hand a change record the picture from before the
    waiting. Rounds 2..N read only the new switches, with no raw capture and no
    DvR round-trip: the fabric does not change while a cable is being plugged
    in, and a round must not overwrite the run's own capture.
    """
    sheet = run.verify_sheet
    if sheet is None or report.verify is None:
        return collected.audits, report
    rounds = replace(_collect_options(args), raw_dir=None, fabric=False)
    settings = run.cfg.verify_watch

    def read() -> list[SwitchAudit]:
        with make_progress(console, len(run.targets), 0) as progress:
            return collect(run.targets, run.creds, run.dvr_creds,
                           CollectContext(run.cfg, rounds, progress)).audits

    result = recheck.run(recheck.Round(1, report.verify, collected.audits),
                         recheck.Watching(settings, read, sheet), console)
    if len(result.rounds) == 1:
        return collected.audits, report
    audits = result.last.audits
    final = build_report(audits, collected.fabric, run.cfg,
                         _report_options(args, run.cfg, run), console)
    if final.verify is not None:
        _print_verification(final.verify, console)
    return audits, final


def _run(args: argparse.Namespace, run: _Run, console: Console) -> int:
    started = datetime.now()
    stamp = started.strftime("%Y%m%d-%H%M%S")
    opts = _collect_options(args)
    try:
        recorder = _mac_recorder(args, run, stamp)
    except Exception as exc:  # broad on purpose: checked above; this is the unexpected rest
        console.print(f"[bold red]MAC snapshot could not be started:[/bold red] {exc}")
        return 2

    collected = _collect_or_load(args, run, opts, recorder, console)
    if isinstance(collected, int):
        return collected
    audits, fabric = collected.audits, collected.fabric
    _print_unreachable(audits, console)
    _read_new_switches(args, run, opts, console)

    report = build_report(audits, fabric, run.cfg, _report_options(args, run.cfg, run),
                          console)
    console_report.render(report.tables, Console(), verbose=args.verbose)
    _print_findings(report, console)
    if args.verify_watch:
        audits, report = _watch_verification(args, run, collected, report, console)

    written: list[Path] = []
    mac_check_failed = False
    sheet = run.verify_sheet
    if args.mac_baseline and report.verify is not None and recorder is not None \
            and sheet is not None:
        # later --mac-watch rounds re-read the new switches on fresh sessions;
        # without the raw capture, so a round never overwrites the run's own
        rounds = replace(opts, raw_dir=None)
        try:
            job = mac_check.MacCheckJob(args.mac_baseline, recorder.path, sheet,
                                        args.output_dir, stamp)
            watch = mac_check.Watching(
                run.cfg.mac_check, run.targets,
                lambda t: make_runner(t, t.platform, run.creds, run.cfg, rounds),
                run.cfg.ssh.workers) if args.mac_watch else None
            check = run_mac_check(job, watch, console)
        except Exception as exc:  # broad on purpose: the other reports must still be written
            mac_check_failed = True
            log.exception("MAC check failed")
            console.print(f"[bold red]MAC check could not run:[/bold red] {exc}")
        else:
            written += [check.text, check.json]

    written += write_outputs(report, audits, run.cfg, _output_options(args, stamp),
                             console)
    if args.save_snapshot is not None and not args.from_snapshot:
        written.append(_save_snapshot(args, audits, fabric, started, stamp))
    for path in written:
        console.print(f"Report written: [bold]{path}[/bold]")

    # a MAC not back yet is a warning, like 'no MAC yet' in the verification; a
    # check that could not run at all is an error a script must see
    code = report.exit_code(audits, fabric, extra_failure=mac_check_failed)

    if args.manifest:
        path = manifest_mod.write(
            args.output_dir / f"manifest-{stamp}.json",
            manifest_mod.build(audits, fabric, manifest_mod.RunRecord(
                args, started, datetime.now(), written, collected.commands,
                config_path=args.config, exit_code=code)))
        console.print(f"Run manifest: [bold]{path}[/bold]")
        written.append(path)
    # last, so the folder contains everything the run produced - the manifest
    # included, which is the file a change record actually wants
    if args.handover:
        bundle = handover.build(args.output_dir, handover.Contents(
            written, report.tables, audits,
            meta={"started": started.isoformat(timespec="seconds"),
                  "config": str(args.config),
                  "switches": ", ".join(a.name for a in audits)},
            stamp=stamp))
        console.print(f"Handover bundle: [bold]{bundle}[/bold]\n"
                      f"  open [bold]{bundle / 'index.html'}[/bold]")
    return code


def _mac_recorder(args: argparse.Namespace, run: _Run,
                  stamp: str) -> mac_check.SnapshotRecorder | None:
    """What records the MAC snapshot during this run's collection, if anything."""
    if args.mac_snapshot:
        return mac_check.SnapshotRecorder(args.mac_snapshot,
                                          label=args.mac_snapshot.name)
    if args.mac_baseline and run.verify_sheet is not None:
        return after_recorder(args.output_dir, stamp, args.mac_watch,
                              run.targets, run.verify_sheet)
    return None


def _print_unreachable(audits: list[SwitchAudit], console: Console) -> None:
    """Unreachable devices go to the report too, but say it loudly right away."""
    for audit in audits:
        if not audit.reachable:
            reason = audit.errors[-1] if audit.errors else "unknown error"
            console.print(f"[bold red]UNREACHABLE[/bold red] {audit.name} "
                          f"({audit.host}): {reason}")


def _save_snapshot(args: argparse.Namespace, audits: list[SwitchAudit],
                   fabric: FabricState, started: datetime, stamp: str) -> Path:
    # '--save-snapshot' on its own carries the empty sentinel -> default
    # name in the output dir; '--save-snapshot FILE' names it explicitly
    args.save_snapshot = (Path(args.save_snapshot) if args.save_snapshot
                          else args.output_dir / f"snapshot-{stamp}.json")
    return snapshot_mod.save(
        args.save_snapshot, audits, fabric,
        meta={"started": started.isoformat(timespec="seconds"),
              "config": str(args.config), "no_fabric": bool(args.no_fabric)})


def _warn_if_stale(console: Console) -> None:
    """Say so when this checkout is behind its upstream (as of the last fetch)."""
    state = version_check.checkout_state()
    message = state.warning() if state is not None else ""
    if message:
        console.print(f"[bold yellow]{message}[/bold yellow]")


# collect / plan / verify: the three things a migration does, as shorthands for
# the flags that do them (council review, Field Engineer 5)
VERBS = {
    # --save-snapshot takes an OPTIONAL value, so it must never be the LAST
    # flag of an expansion: `collect switches.yaml` would make the inventory
    # the snapshot's file name and write the collected state over it
    "collect": ["--save-snapshot", "--migration-sheets"],
    "plan": ["--plan"],
    "verify": ["--verify-migration"],      # takes the sheet as its argument
    "status": ["--status"],
}


def expand_verb(argv: list[str]) -> list[str]:
    """'plan -i x.yaml ...' -> '--plan -i x.yaml ...'. Flags-only command lines
    pass through untouched, so every existing script keeps working.

    The verb is the first word that is neither an option nor an option's
    value, so `-c site.yaml verify sheet.xlsx` works as well as `verify
    sheet.xlsx -c site.yaml` - only the second did, and the first failed with
    'unrecognized arguments'."""
    takes_value = {opt: action.nargs for action in build_arg_parser()._actions
                   for opt in action.option_strings if action.nargs != 0}
    i = 0
    while i < len(argv):
        token = argv[i]
        if token in VERBS:
            return [*argv[:i], *VERBS[token], *argv[i + 1:]]
        if not token.startswith("-"):
            return argv                     # a word that is not a verb
        follows = argv[i + 1] if i + 1 < len(argv) else ""
        # an option with an optional value (--save-snapshot) leaves a verb or
        # another option alone
        consumes = token in takes_value and "=" not in token and not (
            takes_value[token] == "?" and (follows.startswith("-") or follows in VERBS))
        i += 2 if consumes else 1
    return argv


# Verbs that need no config, no credentials and no device: files or text in,
# files or text out. They are dispatched before the argument parser, which
# exists to describe a RUN against switches and has nothing to say about these.
_OFFLINE_VERBS: dict[str, Callable[[list[str]], int]] = {
    "anonymize": anonymize.main,          # a capture folder in, an anonymised one out
    "explain-config": explain.main,       # what the config generator emits, from the real code
    "commands": catalogue.main,           # every command it can send, from commands.toml
    "check-paste": paste_log.main,        # a session log in, what the switch said back
}


def _offline_verb(given: list[str]) -> int | None:
    """The exit code of an offline verb, or None when this is an ordinary run.

    The verb has to be the first word, because everything after it is the
    verb's own command line and an option before it would belong to a run
    these verbs do not make. Written anywhere else it used to reach the
    argument parser, which knows nothing about them and said 'unrecognized
    arguments: commands voss' - the one error message that sends the reader
    looking for a mistyped flag. `expand_verb` takes the run verbs from
    anywhere on the line, so that is the shape a reader expects to work.
    """
    if not given:
        return None
    run = _OFFLINE_VERBS.get(given[0])
    if run is not None:
        return run(given[1:])
    for index, token in enumerate(given):
        if token in _OFFLINE_VERBS:
            print(f"{token}: needs nothing else on the line - it reads no config "
                  f"of yours and connects to nothing. Run:\n\n    "
                  f"switch-migrator {' '.join(given[index:])}\n\n"
                  f"(dropping {' '.join(given[:index])})", file=sys.stderr)
            return 2
    return None


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if (code := _offline_verb(given)) is not None:
        return code
    raw_argv = expand_verb(given)
    args = build_arg_parser().parse_args(raw_argv)
    console = Console(stderr=True)

    # the tool runs from anywhere on the server, so every path it was not
    # given comes from its home directory, not from the working directory
    _resolve_paths(args)
    if args.where:
        return _print_where(args, console)
    if args.status:
        if args.output_dir is None:
            args.output_dir = paths.output_root()
        return _print_status(args.output_dir, console)

    # The profile can set output_dir, and the log file lives inside it - so it
    # has to be applied BEFORE logging is set up, or the reports go to the
    # profile's directory and their log to the default one.
    if args.profile:
        try:
            _apply_cli_profile(args, console)
        except ConfigError as exc:
            console.print(f"[bold red]Config error:[/bold red] {exc}")
            return 2
    if args.output_dir is None:
        args.output_dir = paths.output_root()
    setup_logging(args.output_dir, args.debug)
    _warn_if_stale(console)

    # No arguments at all (or an explicit --menu): open the interactive toolkit
    # menu. Every flag keeps working exactly as before.
    if args.menu or not raw_argv:
        # the profile is handed on by name: the menu session carries settings
        # the CLI namespace has no place for (location groups, auto-snapshot)
        return run_menu(MenuStart(config_path=args.config,
                                  inventory_path=args.inventory,
                                  output_dir=args.output_dir, profile=args.profile,
                                  profiles_file=args.profiles_file))

    return _dispatch(args, console)


def _dispatch(args: argparse.Namespace, console: Console) -> int:
    """The non-interactive runs."""
    try:
        run = _prepare(args, console)
    except ConfigError as exc:
        console.print(f"[bold red]Config error:[/bold red] {exc}")
        return 2
    if args.dry_run:
        return _run_dry_run(args, run, console)
    # generating the MLT blocks is pure paperwork: sheet in, config out
    if args.generate_mlt:
        return _run_generate_mlt(args, run.cfg, console)
    return _run(args, run, console)


if __name__ == "__main__":
    raise SystemExit(main())
