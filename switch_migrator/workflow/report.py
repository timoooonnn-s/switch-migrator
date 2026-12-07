"""Report: everything the collected state says, as tables - a pure function of
the collection plus options. No device is touched and no file written here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rich.console import Console

from switch_migrator import aixboms, config_check, drift, health, location, preflight, verify
from switch_migrator.cabling_sheet import Sheet
from switch_migrator.compare import compare_switch, resolve_binding_isids
from switch_migrator.config import Config
from switch_migrator.location import LocationRules
from switch_migrator.models import FabricState, SwitchAudit, VlanComparison
from switch_migrator.plan import (
    Layout,
    MigrationPlan,
    Pins,
    Placement,
    PortKey,
    make_plan,
)
from switch_migrator.report.migration import (
    assign_port_uids,
    build_cabling,
    build_cabling_by_location,
    build_engineering,
    build_plan_tables,
)
from switch_migrator.report.migration_tables import (
    build_changes,
    build_config_check,
    build_health,
    build_health_summary,
    build_preflight,
    build_verification,
    build_verification_summary,
)
from switch_migrator.report.tables import Table, build_all


@dataclass(frozen=True)
class PlanSetup:
    layout: Layout
    pins: Pins = field(default_factory=dict)
    # the Port IDs of the sheet the pins came from: kept, so they stay stable
    uids: dict[PortKey, str] = field(default_factory=dict)
    # {new switch: ports that already have a device on them}, when the new
    # switches were read. Empty means "not known", never "empty switch" (R23).
    in_use: dict[str, set[str]] = field(default_factory=dict)


@dataclass
class ReportOptions:
    """Which sections the report has."""
    fabric_checked: bool = False            # compare against the fabric
    migration_sheets: bool = False
    new_switches: list[str] = field(default_factory=list)
    plan: PlanSetup | None = None           # with migration_sheets: plan the ports
    split: LocationRules | None = None      # one cabling tab per location group
    health: bool = False
    verify_sheet: Sheet | None = None       # check the moved links on this sheet
    # the cabling documentation (--aixboms): the end devices' racks for the
    # allocator, the switches' own racks and the documented names for the
    # sheets, and the reconciliation that says where the two sources disagree
    doc: aixboms.DocImport | None = None
    # {new switch: generated config}: check the paste against its running-config
    check_config: dict[str, str] | None = None
    # (the plan's snapshot, its name): what changed on the old switches since
    changes_since: tuple[list[SwitchAudit], str] | None = None
    # {new switch: generated config}: does it fit the switch, before the paste
    preflight: dict[str, str] | None = None


@dataclass
class Report:
    comparisons: dict[str, list[VlanComparison]] = field(default_factory=dict)
    # what the cabling documentation said, and where it disagreed with the
    # switches - written out whole, because a reconciliation nobody can read
    # back is not a check
    doc_findings: list[aixboms.Finding] = field(default_factory=list)
    doc_report: list[str] = field(default_factory=list)
    # the tables, in the order they are written, grouped by what produced them
    sections: dict[str, list[Table]] = field(default_factory=dict)
    plan: MigrationPlan | None = None
    health: health.HealthReport | None = None
    verify: verify.VerifyReport | None = None
    config_check: list[config_check.CheckResult] | None = None
    changes: list[drift.Change] | None = None
    preflight: list[preflight.PreflightResult] | None = None

    @property
    def tables(self) -> list[Table]:
        return [t for tables in self.sections.values() for t in tables]

    def exit_code(self, audits: list[SwitchAudit], fabric: FabricState,
                  extra_failure: bool = False) -> int:
        """0 clean, 1 something a script must see: an error anywhere in the
        tables, an unreachable device, a DvR error, a health BLOCK, a failed
        link - or `extra_failure` (a MAC check that could not run)."""
        severities = [s for table in self.tables for s in table.severities]
        failed = ("error" in severities or any(not a.reachable for a in audits)
                  or bool(fabric.dvr_errors) or extra_failure)
        if self.health is not None and self.health.verdict == health.BLOCK:
            failed = True
        if self.verify is not None and not self.verify.ok:
            failed = True
        return 1 if failed else 0


def print_plan(plan: MigrationPlan, console: Console) -> None:
    for fill in plan.fill:
        console.print(f"Plan {fill.name}: {fill.dual} dual-homed + {fill.single} "
                      f"single-homed + {fill.pinned} pinned of {fill.access_ports} "
                      f"access ports, {fill.free} free")
    console.print(f"Plan: {len(plan.moves)} link(s) placed, "
                  f"{len(plan.not_moved)} not moved (shaded on the Cabling tab, with the reason)")
    for problem in plan.problems:
        console.print(f"  [bold yellow]![/bold yellow] {problem}")
    if plan.hints:
        console.print(f"  [dim]{len(plan.hints)} hint(s) on the 'Plan notes' sheet[/dim]")


# changes since the plan printed on the console; the sheet has them all
SHOW_CHANGES = 15


def print_preflight(results: list[preflight.PreflightResult], console: Console) -> None:
    for r in results:
        if r.problem:
            console.print(f"[bold red]Preflight {r.switch}:[/bold red] {r.problem}")
            continue
        color = "bold red" if r.errors else "bold green"
        console.print(f"[{color}]Preflight {r.switch}:[/{color}] {len(r.errors)} "
                      f"error(s), {len(r.findings) - len(r.errors)} other finding(s)")
        for f in r.findings:
            if f.level != preflight.NOTE:
                console.print(f"  [{'red' if f.level == preflight.ERROR else 'yellow'}]"
                              f"{f.level}[/] {f.where}: {f.what}")


def print_changes(found: list[drift.Change], console: Console) -> None:
    warns = [c for c in found if c.severity == drift.WARN]
    color = "bold yellow" if warns else "bold green"
    console.print(f"[{color}]Changes since the plan:[/{color}] {len(warns)} that "
                  f"affect it, {len(found) - len(warns)} note(s) - see the "
                  f"'Changes Since Plan' sheet")
    for c in warns[:SHOW_CHANGES]:
        console.print(f"  [yellow]{c.switch} {c.where}[/yellow]: {c.what} "
                      f"({c.before} -> {c.after})")


def print_config_check(results: list[config_check.CheckResult],
                        console: Console) -> None:
    for r in results:
        if r.problem:
            console.print(f"[bold red]Config check {r.switch}:[/bold red] {r.problem}")
            continue
        color = "bold red" if r.missing else "bold green"
        console.print(f"[{color}]Config check {r.switch}:[/{color}] {r.present} of "
                      f"{r.expected} statement(s) on the switch, {len(r.missing)} "
                      f"missing, {len(r.extra)} extra")
        for f in r.missing:
            console.print(f"  [red]MISSING[/red] {f.context}: {f.statement}")
        # The global ones are printed and the rest counted: a statement at a
        # context the file configures is usually a default the switch prints
        # back, while a watched global statement is a platform VLAN somebody
        # created by hand and the next plan will not carry (idea I2).
        for f in r.extra:
            if f.context == config_check.GLOBAL:
                console.print(f"  [yellow]NOT IN THE FILE[/yellow] {f.context}: "
                              f"{f.statement}")


# how many of each kind of disagreement to print; the rest are in the file
SHOW_DOC = 8


def print_doc(imp: aixboms.DocImport, findings: list[aixboms.Finding],
              missing: list[str], console: Console) -> None:
    """What the documentation said, and where it does not match the switches.

    Written to be read by someone who has to decide whether to plan from it.
    The disagreements come first and in full count, because the whole point of
    reading AixBOMS is the ports one of the two sources does not know about -
    on the first switch that had both, that was 6 ports the switch had and the
    documentation did not, and 2 the other way round.
    """
    tally = aixboms.counts(findings)
    console.print(f"[bold]AixBOMS:[/bold] {len(imp.links)} documented link(s) on "
                  f"{len(imp.switches)} switch(es) from {imp.source}, "
                  f"{imp.containment} containment row(s) skipped, "
                  f"{len(imp.unplaced)} row(s) unplaced")
    off = sum(tally[s] for s in aixboms.ACTIONABLE)
    colour = "bold red" if off else "bold green"
    console.print(f"  [{colour}]{tally[aixboms.AGREE]} port(s) agree, {off} do "
                  f"not[/{colour}]: {tally[aixboms.CONFLICT]} conflict, "
                  f"{tally[aixboms.SWITCH_ONLY]} on the switch only, "
                  f"{tally[aixboms.DOC_ONLY]} documented only")
    for status in aixboms.ACTIONABLE:
        rows = [f for f in findings if f.status == status]
        for f in rows[:SHOW_DOC]:
            console.print(f"  [yellow]{f.status}[/yellow] {f.switch} {f.port}: {f.detail}")
        if len(rows) > SHOW_DOC:
            console.print(f"  ... and {len(rows) - SHOW_DOC} more {status} - see "
                          f"the AixBOMS file in the output folder")
    if missing:
        console.print(f"  [yellow]not in the export:[/yellow] {', '.join(missing)} - "
                      f"their links keep placing on the old pair's location, not "
                      f"the end device's rack")
    for problem in imp.problems[:SHOW_DOC]:
        console.print(f"  [yellow]export problem[/yellow]: {problem}")
    if imp.unplaced:
        console.print(f"  [yellow]{len(imp.unplaced)} row(s) could not be read as "
                      f"a link[/yellow] - listed in full in the AixBOMS file; if "
                      f"one of them is a real cable, the shapes in aixboms.py "
                      f"need widening")


def build_report(audits: list[SwitchAudit], fabric: FabricState, cfg: Config,
                 opts: ReportOptions, console: Console | None = None) -> Report:
    report = Report()
    report.comparisons = {} if not opts.fabric_checked else {
        a.name: compare_switch(a, fabric, cfg) for a in audits if a.reachable}
    # the comparison is the only thing that knows which I-SID a VLAN without a
    # local binding lands on - push that answer back into the port/MLT bindings
    # so the sheets and the new configs can use it
    resolve_binding_isids(audits, report.comparisons,
                          fabric_checked=opts.fabric_checked)
    report.sections["audit"] = build_all(audits, fabric, report.comparisons,
                                         no_fabric=not opts.fabric_checked)

    facts = None
    if opts.doc is not None:
        report.doc_findings = aixboms.reconcile(opts.doc, audits)
        report.doc_report = aixboms.report_lines(
            opts.doc, report.doc_findings, aixboms.undocumented(opts.doc, audits))
        facts = aixboms.sheet_facts(opts.doc, report.doc_findings)
        if console is not None:
            print_doc(opts.doc, report.doc_findings,
                      aixboms.undocumented(opts.doc, audits), console)

    if opts.migration_sheets:
        assign_port_uids(audits, keep=opts.plan.uids if opts.plan else None)
        if opts.plan is not None:
            report.plan = make_plan(
                audits, opts.new_switches, opts.plan.layout,
                Placement(mlt_name=cfg.plan.mlt_name, pins=opts.plan.pins,
                          in_use=opts.plan.in_use),
                locations=(opts.doc.locations(a.name for a in audits)
                           if opts.doc else None))
            if console is not None:
                print_plan(report.plan, console)
        sheets: list[Table] = []
        if opts.split is not None:
            # no combined sheet next to the split ones: this is a fill-in
            # document, and one link on two sheets means one set of answers
            # gets lost
            sheets += build_cabling_by_location(audits, opts.split,
                                                opts.new_switches, report.plan,
                                                doc=facts)
            if console is not None:
                console.print("Cabling sheet split by location:")
                for line in location.describe(opts.split, [a.name for a in audits]):
                    console.print(f"  {line}")
        else:
            sheets.append(build_cabling(audits, opts.new_switches, report.plan,
                                        doc=facts))
            sheets.append(build_engineering(audits, report.plan, doc=facts))
        if report.plan is not None:
            sheets += build_plan_tables(report.plan)
        report.sections["sheets"] = sheets

    if opts.health:
        report.health = health.check(audits, report.comparisons)
        report.sections["health"] = [build_health_summary(report.health),
                                     build_health(report.health)]

    _add_checks(report, audits, opts, cfg)
    return report


def _add_checks(report: Report, audits: list[SwitchAudit], opts: ReportOptions,
                cfg: Config) -> None:
    """The checks around the change itself: the moved links, the pasted
    configs before and after, and what moved on the old switches since the
    plan."""
    if opts.verify_sheet is not None:
        report.verify = verify.verify(opts.verify_sheet, audits)
        extra = verify.unexpected_ports(opts.verify_sheet, audits)
        report.sections["verify"] = [build_verification_summary(report.verify, extra),
                                     build_verification(report.verify)]

    if opts.check_config is not None:
        by_name = {a.name: a for a in audits}
        report.config_check = [
            config_check.check(name, text,
                               by_name[name].running_config if name in by_name else "",
                               # so a watched global statement about the IST
                               # VLAN or a B-VLAN is not read as somebody's hand
                               ignore_vlans=cfg.excluded_vlans)
            for name, text in sorted(opts.check_config.items())]
        report.sections["config-check"] = build_config_check(report.config_check)

    if opts.changes_since is not None:
        before, since = opts.changes_since
        report.changes = drift.changes(before, audits)
        report.sections["changes"] = [build_changes(report.changes, since)]

    if opts.preflight is not None:
        by_name = {a.name: a for a in audits}
        report.preflight = [preflight.check(name, text, by_name.get(name))
                            for name, text in sorted(opts.preflight.items())]
        # the one check no single switch can answer: both peers of a vIST pair
        # need the same 'lacp smlt-sys-id' (C4.1) - and each pair its own, so
        # the plan's pairing is handed over where this run has a plan
        preflight.check_pair(report.preflight, audits,
                             {f.name: f.peer for f in report.plan.fill}
                             if report.plan is not None else None)
        report.sections["preflight"] = [build_preflight(report.preflight)]
