"""Migration-day deliverables: the per-device info sheet and the DC cabling
sheet, plus ready-to-paste commands for the migration window.

Both sheets are keyed by a sequential migration port ID (P0001, ...) assigned
across the whole run - the same physical link keeps one ID even though several
old switches consolidate onto fewer new ones.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from switch_migrator import location, usage
from switch_migrator.aixboms import Doc
from switch_migrator.config_extract import extract_voss_config
from switch_migrator.location import LocationRules
from switch_migrator.models import (
    BOTH,
    UNTAGGED,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
)
from switch_migrator.parsers.common import port_sort_key
from switch_migrator.plan import CAGE_NAMES, OVERFLOW, MigrationPlan, Move
from switch_migrator.report.tables import MODULES_TITLE, Table


def new_switch_names(value: str) -> list[str]:
    """The NEW switches this window targets, from the --new-switch value.

    One name is the common case; several, comma-separated, is a consolidation
    onto more than one box. The list becomes the dropdown on the sheet's NEW
    switch column, so a technician picks a target instead of typing one.
    """
    return [part.strip() for part in str(value or "").split(",") if part.strip()]


def assign_port_uids(audits: list[SwitchAudit], prefix: str = "P",
                     keep: dict[tuple[str, str], str] | None = None) -> None:
    """Assign sequential migration IDs across all audited switches.

    Deterministic: switches in name order, ports in faceplate order, so a
    re-run of the same inventory produces the same IDs and they ascend along
    the front of the switch.

    `keep` holds the IDs an earlier sheet already gave, {(switch, port): id}:
    those ports keep them, so a switch added to the inventory does not shift
    every ID after it - IDs that may already be on a printed cabling sheet. Ports
    new since then are numbered after the highest ID in use; none is reused.
    """
    keep = keep or {}
    used = [_uid_number(uid, prefix) for uid in keep.values()]
    n = max((u for u in used if u is not None), default=0)
    for audit in sorted(audits, key=lambda a: a.name):
        for port in sorted(audit.ports, key=lambda x: port_sort_key(x.port)):
            kept = keep.get((audit.name, port.port))
            if kept:
                port.uid = kept
                continue
            n += 1
            port.uid = f"{prefix}{n:04d}"


def _uid_number(uid: str, prefix: str) -> int | None:
    rest = uid[len(prefix):] if uid.startswith(prefix) else ""
    return int(rest) if rest.isdigit() else None


def _macs_cell(p: PortState) -> str:
    if not p.macs:
        return ""
    text = ",".join(p.macs)
    extra = p.mac_total - len(p.macs)
    return text + (f" (+{extra} more)" if extra > 0 else "")


def _neighbor(p: PortState) -> str:
    """Best available identity of the device on the port."""
    return p.lldp_neighbor or p.lldp_neighbor_ip or p.lldp_sys_descr or ""


def _fmt_bool(v: bool | None, true: str, false: str) -> str:
    return "?" if v is None else (true if v else false)


def _pairs_cell(bindings: list[VlanBinding]) -> str:
    """The VLAN<->I-SID pairs of one port or MLT, as one self-contained cell.

    Untagged first, because that is the one a technician looking at an access
    port cares about, then by VLAN id. Every binding is printed - including the
    ones whose I-SID could not be resolved, which show '?' rather than being
    dropped, because a missing I-SID is a task and a blank cell is a trap.
    """
    ordered = sorted(bindings, key=lambda b: (
        0 if b.tagging in (UNTAGGED, BOTH) else 1, b.vlan is None, b.vlan or 0))
    return ", ".join(b.render() for b in ordered)


# The installer's sheet: the link, where it is, where it goes, a tick, a note.
# The Engineering tab starts with exactly these columns in this order, so the
# planner and the installer point at the same row and read the same words.
INSTALLER_HEADERS = ["Port ID", "End device", "Rack (old)", "Old switch", "Old port",
                     "Rack (new)", "NEW switch", "NEW port", "Done", "Notes"]
# what the installer writes - on the Cabling tab only; the Engineering tab shows
# the same cells through a lookup by Port ID, so the two cannot disagree
INSTALLER_FILLS = ["Rack (old)", "Rack (new)", "NEW switch", "NEW port", "Done", "Notes"]
# the installer's columns on paper (Excel character widths), in the order above:
# together they fill an A4 landscape page with 1 cm margins at 100 %
PRINT_WIDTHS = (8, 30, 9, 16, 8, 9, 16, 9, 6, 30)
# What the engineer needs per link, and nothing twice: the VLAN -> I-SID
# pairs carry the tagging too ('695->2500695 (u)'), and are exactly what the
# new port or MLT gets in its config (an MLT member: the MLT's).
ENGINEERING_HEADERS = [
    *INSTALLER_HEADERS,
    "Usage", "Why", "Type", "Neighbor (LLDP)", "AixBOMS",
    "Old MLT ID", "LACP", "NEW MLT ID", "Plan note",
    "VLAN -> I-SID", "MAC addresses", "Media",
]
# both tabs keep the link's identity on screen while scrolling right
_FREEZE = 2
# a row nobody re-patches: shaded, still on the sheet to be checked
MUTED = "muted"


@dataclass
class _SheetRow:
    """One old port as both tabs show it."""
    audit: SwitchAudit
    port: PortState
    mlt: MltState | None
    move: Move | None
    kind: str
    notes: str
    severity: str | None
    module: str = ""                  # what the new port needs plugged in


def build_cabling_by_location(audits: list[SwitchAudit],
                              rules: LocationRules,
                              new_switches: list[str] | None = None,
                              plan: MigrationPlan | None = None,
                              doc: Doc | None = None) -> list[Table]:
    """A Cabling and an Engineering tab per location group.

    Deliberately NOT accompanied by a combined sheet. This is a document people
    write into by hand: if the same link appeared on both a per-site tab and an
    all-sites tab, two technicians could fill in two copies of the same row and
    one set of answers would be lost. Each link belongs to exactly one sheet.

    The split keys on the OLD switch name, which is the only thing that exists
    when the sheet is written - the NEW columns are what gets filled in.
    """
    groups = location.split([a.name for a in audits], rules)
    by_name = {a.name: a for a in audits}
    tables = []
    for group, names in groups.items():
        chosen = [by_name[n] for n in names]
        tables.append(build_cabling(chosen, new_switches, plan,
                                    title=f"Cabling {group}", doc=doc))
        tables.append(build_engineering(chosen, plan, title=f"Engineering {group}",
                                        cabling_title=f"Cabling {group}", doc=doc))
    return tables


def _kind(p: PortState, mlt: MltState | None) -> str:
    if p.is_uplink or (mlt is not None and mlt.is_uplink):
        return "uplink"
    if mlt is not None and mlt.is_ist:
        return "vIST"
    return "mlt" if p.mlt_id is not None else "access"


# what the installer reads in Notes, in their words
_KIND_NOTES = {"uplink": "stays - the new switch has its own uplinks",
               "vIST": "stays - the new pair has its own vIST"}
_USAGE_NOTES = {
    usage.UNUSED: "not moving: looks unused - check nothing is plugged in",
    usage.LIKELY_UNUSED: "not moving: looks unused - check nothing is plugged in",
    usage.DEGRADED: "link was down on the old switch - check the cable",
    usage.UNCERTAIN: "was down - check a device is really there",
}
_NO_ROOM = "no room on the new switches - ask the engineer"


def _installer_note(p: PortState, kind: str, plan: MigrationPlan | None,
                    switch: str) -> str:
    """What the installer needs to know about the row."""
    if kind in _KIND_NOTES:
        return _KIND_NOTES[kind]
    if plan is not None and any(n.link.key == (switch, p.port) and n.reason.startswith(OVERFLOW)
                                for n in plan.not_moved):
        return _NO_ROOM
    return _USAGE_NOTES.get(p.usage, "")


def _severity(p: PortState, kind: str, notes: str) -> str | None:
    if kind in ("uplink", "vIST") or p.usage in (usage.UNUSED, usage.LIKELY_UNUSED):
        return MUTED
    if notes == _NO_ROOM:
        return "error"
    if p.usage in (usage.DEGRADED, usage.UNCERTAIN):
        return "warn"
    return None


def _sheet_rows(audits: list[SwitchAudit], plan: MigrationPlan | None) -> list[_SheetRow]:
    """The rows both tabs share, in the order the installer walks: old switch by
    old switch, along the faceplate. Ports nobody re-patches stay in their place
    (shaded, with a note), because at the rack every port is looked at."""
    out = []
    for audit in sorted(audits, key=lambda a: a.name):
        mlt_by_id = {m.mlt_id: m for m in audit.mlts}
        for p in sorted(audit.ports, key=lambda x: port_sort_key(x.port)):
            if not usage.is_connected(p) and not p.usage:
                continue
            mlt = mlt_by_id.get(p.mlt_id) if p.mlt_id is not None else None
            kind = _kind(p, mlt)
            notes = _installer_note(p, kind, plan, audit.name)
            move = plan.move_for(audit.name, p.port) if plan else None
            module = plan.module_for(move) if plan and move else p.plug
            out.append(_SheetRow(audit, p, mlt, move, kind, notes,
                                 _severity(p, kind, notes), module))
    return out


def _end_device(p: PortState, documented: str = "") -> str:
    """What the installer looks for, in D6's order: the AixBOMS name, else the
    neighbour as the switch saw it, else the port's configured name.

    The documented name comes first because it is the name on the rack label
    and in the ticket - the one an installer can actually find. The switch's
    own view is kept beside it when it says something different, so a wrong
    label is visible on the paper rather than only in the reconciliation.
    """
    neighbor = _neighbor(p)
    if p.name and p.name.lower() not in neighbor.lower():
        neighbor = f'{neighbor} "{p.name}"' if neighbor else p.name
    if not documented:
        return neighbor
    if not neighbor or documented.split(".", 1)[0].lower() in neighbor.lower():
        return documented
    return f"{documented} ({neighbor})"


def _module_note(module: str) -> str:
    """The module the new port needs, for a link that moves: the installer
    brings it (or moves the old one). None on a new RJ45 port."""
    return f"new port needs {module}" if module else ""


def _installer_cells(r: _SheetRow, doc: Doc | None = None) -> list[object]:
    """The ten leading cells - the same on both tabs."""
    notes = r.notes
    if r.severity != MUTED and (module := _module_note(r.module)):
        notes = f"{notes}; {module}" if notes else module
    key = (r.audit.name, r.port.port)
    device = _end_device(r.port, doc.devices.get(key, "") if doc else "")
    # Rack (old) stays a cell the installer may correct, but it arrives filled
    # when the documentation knows the switch's rack - which is the only source
    # that does
    rack_old = doc.rack_of(r.audit.name) if doc else ""
    return [r.port.uid, device, rack_old, r.audit.name, r.port.port,
            "", r.move.new_switch if r.move else "", r.move.new_port if r.move else "",
            "", notes]


def build_cabling(audits: list[SwitchAudit],
                  new_switches: list[str] | None = None,
                  plan: MigrationPlan | None = None,
                  title: str = "Cabling",
                  doc: Doc | None = None) -> Table:
    """The installer's sheet: one row per old port with something on it - which
    link (Port ID, end device), where it is (rack, switch, port), where it goes
    (rack, switch, port), Done when the cable has moved, and Notes.

    With a `plan`, NEW switch and NEW port come pre-filled with the plan's
    proposal. Everything stays editable: what a human changes here is read back
    as a pin next time, and a ticked Done tells a verification mid-window which
    rows have really moved. Rack (old) arrives filled when a `doc` (an AixBOMS
    export) says which rack the switch is in, and empty otherwise - no switch
    knows. Rack (new) is always the installer's to write: where the new pair
    goes is a decision, not a record.

    Everything the engineer needs to configure the link is on the Engineering
    tab, row for row in the same order with the same leading columns.
    """
    t = Table(title, list(INSTALLER_HEADERS))
    t.manual_columns = list(INSTALLER_FILLS)
    t.wrap_columns = ["End device", "Old switch", "NEW switch", "Notes"]
    # printed on A4 landscape at full size: these add up to the page width
    t.column_widths = dict(zip(INSTALLER_HEADERS, PRINT_WIDTHS, strict=True))
    # room to write a rack or a port number by hand
    t.min_row_height = 24
    t.page_break_column = "Old switch"
    t.freeze_columns = _FREEZE
    if new_switches:
        t.choice_columns = {"NEW switch": sorted(set(new_switches))}
    rows = _sheet_rows(audits, plan)
    for r in rows:
        t.add(_installer_cells(r, doc), r.severity)
    _add_pack_list(t, rows, plan)
    return t


# the pack list's columns over the ten installer columns: Count over Port ID,
# Module over End device..Old port, NEW switch over Rack (new) + NEW switch,
# Packed over NEW port (Done is too narrow for the word), Port IDs over Done +
# Notes
PACK_COLUMNS = [("Count", 1), ("Module", 4), ("NEW switch", 2), ("Packed", 1),
                ("Port IDs", 2)]
_NOT_PLACED = "not placed yet"
_UNKNOWN = "unknown - the old switch did not report the port media: look at the cable"


def _add_pack_list(t: Table, rows: list[_SheetRow], plan: MigrationPlan | None) -> None:
    """Which modules to bring, how many, for which new switch - on its own page
    under the rows. Every link that moves and sat in a module keeps that module
    (it belongs to the end device); a link whose media nobody read is counted
    apart, so the list is never quietly short."""
    groups: dict[tuple[str, str], list[str]] = {}
    for r in rows:
        if r.severity == MUTED:
            continue
        module = r.module or ("" if r.port.cable else _UNKNOWN)
        if not module:
            continue
        switch = r.move.new_switch if r.move else (_NOT_PLACED if plan else "")
        groups.setdefault((module, switch), []).append(r.port.uid)
    t.summary_title = MODULES_TITLE
    t.summary_columns = list(PACK_COLUMNS)
    t.summary_manual = ["Packed"]
    if not groups:
        t.summary = [[0, "none - every link that moves is on a fixed copper port", "", "", ""]]
        return
    # real modules first, most used first; the unknown ones last
    totals = Counter[str]()
    for (module, _), uids in groups.items():
        totals[module] += len(uids)
    order = sorted(totals, key=lambda m: (m == _UNKNOWN, -totals[m], m))
    for module in order:
        lines = sorted((sw, uids) for (m, sw), uids in groups.items() if m == module)
        for switch, uids in lines:
            t.summary.append([len(uids), module, switch, "", id_ranges(uids)])
        if len(lines) > 1:
            t.summary.append([totals[module], f"{module} - in all", "", "", ""])


def id_ranges(uids: list[str]) -> str:
    """['P0001', 'P0002', 'P0003', 'P0007'] -> 'P0001-P0003, P0007'."""
    out: list[list[str]] = []
    for uid in sorted(u for u in uids if u):
        prefix, digits = uid.rstrip("0123456789"), uid[len(uid.rstrip("0123456789")):]
        # out[-1][2] can be "" - a Port ID a human typed with no number in it
        # ('P', 'TBD'); int("") raises, and the sheet's Port ID column is a cell
        # a human can reach
        if out and digits and out[-1][2] and out[-1][0] == prefix \
                and int(out[-1][2]) + 1 == int(digits):
            out[-1][2] = digits
        else:
            out.append([prefix, digits, digits])
    return ", ".join(f"{p}{a}" if a == b else f"{p}{a}-{p}{b}" for p, a, b in out)


# an I-SID that is missing on purpose: no service by design, excluded, or a run
# that did not look at the fabric - only '?' is a decision still to make
_DECIDED = ("local", "excluded", "no-fabric")


def _engineering_severity(r: _SheetRow) -> str | None:
    """The installer's colour, plus: a VLAN whose I-SID nobody resolved is a
    decision to make before the window."""
    if r.severity is None and any(b.isid is None and b.isid_note not in _DECIDED
                                  for b in _carried(r)):
        return "warn"
    return r.severity


def _carried(r: _SheetRow) -> list[VlanBinding]:
    """What the link carries, as the new config will: an MLT member gets the
    MLT's services, a plain port its own (new_switch_config._render_lag)."""
    if r.mlt is not None and r.mlt.bindings:
        return r.mlt.bindings
    return r.port.bindings


def _media(p: PortState) -> str:
    if p.transceiver and p.transceiver != p.media:
        return f"{p.media} - {p.transceiver}" if p.media else p.transceiver
    return p.media


def build_engineering(audits: list[SwitchAudit],
                      plan: MigrationPlan | None = None,
                      title: str = "Engineering",
                      cabling_title: str = "Cabling",
                      doc: Doc | None = None) -> Table:
    """The engineer's sheet: the Cabling tab's rows and leading columns, then
    what it takes to configure and check the link - and nothing twice.

    The installer's columns are not a copy: in Excel they look the row up on
    the Cabling tab by Port ID, so whatever the installer wrote is what the
    engineer reads. NEW MLT ID is the engineer's to change; with a plan it comes
    pre-filled and 'Plan note' says which rule placed the link. The MLT's name
    follows the standard (plan.mlt_name) and is not a column.
    """
    t = Table(title, list(ENGINEERING_HEADERS))
    t.manual_columns = ["NEW MLT ID"]
    t.int_columns = ["NEW MLT ID"]
    t.wrap_columns = ["End device", "Notes", "Why", "AixBOMS", "Plan note",
                      "VLAN -> I-SID", "MAC addresses"]
    t.console_columns = ["Port ID", "End device", "Old switch", "Old port",
                         "NEW switch", "NEW port", "Usage", "VLAN -> I-SID"]
    t.page_break_column = "Old switch"
    t.freeze_columns = _FREEZE
    t.linked_columns = list(INSTALLER_FILLS)
    t.linked_table = cabling_title
    for r in _sheet_rows(audits, plan):
        p, move = r.port, r.move
        pairs = _pairs_cell(_carried(r)) or ("" if r.severity == MUTED else "(nothing read)")
        t.add([
            *_installer_cells(r, doc),
            p.usage, p.usage_evidence, r.kind, _neighbor(p),
            doc.status.get((r.audit.name, p.port), "") if doc else "",
            p.mlt_id if p.mlt_id is not None else "",
            # carried to --generate-mlt, which must never invent LACP
            _fmt_bool(p.lacp, "yes", "no") if p.mlt_id is not None else "",
            (move.new_mlt_id if move and move.new_mlt_id is not None else ""),
            move.note if move else _not_moved_note(plan, r.audit.name, p.port),
            pairs, _macs_cell(p), _media(p),
        ], _engineering_severity(r))
    return t


def _not_moved_note(plan: MigrationPlan | None, switch: str, port: str) -> str:
    if plan is None:
        return ""
    for item in plan.not_moved:
        if item.link.key == (switch, port):
            return f"not planned: {item.reason}"
    return ""


def _modules(plan: MigrationPlan, moves: list[Move]) -> str:
    """'12x 10GBASE-SR SFP+, 2x 40GbCR4' - what to bring for these links."""
    counts = Counter(module for m in moves if (module := plan.module_for(m)))
    return ", ".join(f"{n}x {plug}" for plug, n in sorted(counts.items(),
                                                           key=lambda kv: (-kv[1], kv[0])))


def _layout_note(plan: MigrationPlan) -> str:
    """Which model the plan assumed, on the sheet a human reads.

    One layout is planned onto every switch of a run, which is D30's decision
    and the right one - per-model layouts would bloat `plan:` and the flags for
    a case that has not happened. What D30 leaves open is that the assumption
    is silent: a run that mixes a 24-port and a 48-port leaf plans servers onto
    ports the smaller one does not have, or onto its uplinks, and the only
    check that would catch it (`--preflight`) happens after this sheet is
    printed. So the sheet says what was assumed and to which switches, which
    turns a silent assumption into a sentence - and costs nothing.
    """
    layout = plan.layout
    names = ", ".join(f.name for f in plan.fill) or "every --new-switch"
    media = (" The RJ45/SFP split of its ports comes from `plan.media`."
             if layout.mixed else "")
    return (f"all of {names} planned as one model: {layout.ports} port(s) on slot "
            f"{layout.slot}, the last {layout.uplinks} of them fabric uplinks and "
            f"never planned, leaving {layout.access_ports} access port(s) "
            f"(`plan.ports` / `plan.uplinks`).{media} A switch of a DIFFERENT "
            f"model in this run is planned wrong - onto ports it has not got, or "
            f"onto its uplinks. Check the port count of each before the sheet "
            f"goes out.")


def build_plan_tables(plan: MigrationPlan) -> list[Table]:
    """The plan at a glance: how full each new switch is and which modules its
    ports need, and what a human should look at before the sheet goes out.
    What does not move is on the Cabling tab itself, shaded, with the reason."""
    mixed = plan.layout.mixed
    fill = Table("Plan", ["New switch", "Peer", "Access ports", "Dual-homed (from 1)",
                          "Single-homed (from the top)", "Pinned", "Free",
                          *(["Free by media"] if mixed else []),
                          "Modules for its new ports"])
    fill.wrap_columns = ["Modules for its new ports"]
    by_switch: dict[str, list[Move]] = {}
    for move in plan.moves:
        by_switch.setdefault(move.new_switch, []).append(move)
    for f in plan.fill:
        by_media = ", ".join(f"{CAGE_NAMES[kind]} {n}" for kind, n in f.free_by_media.items())
        full = f.free == 0 or (mixed and 0 in f.free_by_media.values())
        fill.add([f.name, f.peer, f.access_ports, f.dual, f.single, f.pinned, f.free,
                  *([by_media] if mixed else []),
                  _modules(plan, by_switch.get(f.name, []))],
                 "error" if f.free < 0 else ("warn" if full else None))
    notes = Table("Plan notes", ["Kind", "Note"])
    notes.wrap_columns = ["Note"]
    notes.add(["assumed", _layout_note(plan)])
    for problem in plan.problems:
        notes.add(["problem", problem], "warn")
    for item in plan.overflow:
        notes.add(["problem", f"{item.link.old_switch} {item.link.old_port} "
                              f"({item.link.uid}): {item.reason}"], "error")
    for hint in plan.hints:
        notes.add(["hint", hint])
    for move in plan.moves:
        for flag in [*move.link.flags, *move.flags]:
            notes.add(["check", f"{move.link.old_switch} {move.link.old_port} -> "
                                f"{move.new_switch} {move.new_port}: {flag}"])
    return [fill, notes]


PORT_PLACEHOLDER = "<NEW-PORT>"


def _mac_check_groups(audits: list[SwitchAudit], plan: MigrationPlan | None
                      ) -> list[tuple[str, list[tuple[SwitchAudit, PortState,
                                                      Move | None]]]]:
    """The MAC-check lines, grouped under the heading they belong to.

    By NEW switch with a plan - one heading per box someone logs in to, with
    the unplaced links under their own - and by old switch without one, which
    is all a run with no plan knows.
    """
    rows = [(audit, p, plan.move_for(audit.name, p.port) if plan else None)
            for audit in sorted(audits, key=lambda a: a.name)
            for p in sorted(audit.ports, key=lambda x: port_sort_key(x.port))
            if usage.is_connected(p)]
    if plan is None:
        return [(f"from {a.name}", [r for r in rows if r[0] is a])
                for a in sorted(audits, key=lambda x: x.name)
                if any(r[0] is a for r in rows)]
    groups: dict[str, list[tuple[SwitchAudit, PortState, Move | None]]] = {}
    for row in rows:
        move = row[2]
        groups.setdefault(f"on {move.new_switch}" if move and move.new_port
                          else "not placed by the plan - fill these in by hand",
                          []).append(row)
    return sorted(groups.items(), key=lambda kv: (kv[0].startswith("not "), kv[0]))


def build_commands(audits: list[SwitchAudit], new_switch: str = "",
                   plan: MigrationPlan | None = None) -> str:
    """Ready-to-paste commands for the migration window: per-port MAC checks to
    run on the NEW switch, plus the neutralized config for each old device.

    With a `plan`, the new port is written in and the checks are grouped by the
    NEW switch they run on, because that is where the engineer is standing. The
    tool knew the port and still printed `<NEW-PORT>` on every line with "fill
    it in from the cabling sheet" above them - several hundred substitutions by
    hand, at the hour of the night when a transposed port number is most
    likely. A link the plan did not place keeps the placeholder.
    """
    target = new_switch or "<new-switch>"
    placed = plan is not None and any(m.new_port for m in plan.moves)
    out: list[str] = [
        "=" * 78,
        "MIGRATION COMMANDS - review before use",
        "=" * 78,
        "",
        f"### 1) MAC verification - run on the NEW switch ({target})",
        "#    After re-patching, check that the expected MACs reappear on the",
        "#    new port.",
        *(["#    The new switch and port are the plan's; a link the plan could",
           f"#    not place keeps {PORT_PLACEHOLDER}.",
           "#    `--verify-migration` does all of this and reads the sheet's",
           "#    edits as well - this is the hand fallback."]
          if placed else
          ["#    'Old port' is where the link used to sit; substitute the",
           "#    new port number once the cabling sheet is filled in."]),
        "",
    ]
    for group, rows in _mac_check_groups(audits, plan):
        out.append(f"# --- {group} ---")
        for audit, p, move in rows:
            expect = _macs_cell(p) or "(no MACs learned)"
            out.append(f"# {p.uid}  old {audit.name} {p.port}  expect: {expect}")
            port = move.new_port if move and move.new_port else PORT_PLACEHOLDER
            out.append(f"show interfaces gigabitEthernet fdb-entry {port}   "
                       f"# was {audit.name} {p.port}")
        out.append("")

    out += [
        "",
        f"### 2) Port state overview on the NEW switch ({target})",
        "show interfaces gigabitEthernet state",
        "show lldp neighbor summary",
        "show mlt",
        "show vlan i-sid",
        "",
        "### 3) Config to apply (neutralized from the old devices)",
        "#    VOSS sources are filtered/neutralized; review before pasting.",
        "",
    ]
    for audit in sorted(audits, key=lambda a: a.name):
        if audit.platform is Platform.VOSS and audit.running_config:
            out.append(f"# ===== {audit.name} =====")
            out.append(extract_voss_config(audit.running_config,
                                           device_name=audit.name).text)
        elif audit.running_config:
            out.append(f"# ===== {audit.name} (ERS) =====")
            # `write_config_extracts` puts the 1:1 extracts in their own
            # folder, apart from the planned configs in config/new/
            out.append(f"# see config/old-1to1/{audit.name}.cfg - generated VOSS "
                       f"flex-UNI draft + I-SID decision worksheet")
    if not any(a.running_config for a in audits):
        out.append("# (run with --extract-config to include the device config here)")
    return "\n".join(out).rstrip() + "\n"
