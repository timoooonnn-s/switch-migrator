"""Read a filled-in DC cabling sheet back in.

The tool writes two tabs with the same rows: **Cabling**, the installer's (Port
ID, end device, old and new rack / switch / port, Done, Notes), and
**Engineering**, which starts with those columns and adds what the new port has
to carry (VLANs, I-SIDs, MLT, LACP, MACs, the plan's NEW MLT ID / VLAN). The
installer writes on Cabling only; Engineering shows those cells by lookup. This
reads both and joins them by Port ID, so the tool can generate the new MLT
blocks and, once the window is over, verify every moved link against what the
sheet says should have happened. A .csv export works the same way: next to
`cabling*.csv`, the `engineering*.csv` of the same name is read too.

A sheet an older build wrote (everything on one Cabling tab) is read as before.

It is deliberately forgiving, because a sheet that has been through a data
centre at 3am is not pristine:

* columns are matched by NAME, not position, so inserting a column of their own
  ("done?", initials, rack) breaks nothing and reordering is fine;
* both the .xlsx and the .csv export are accepted;
* a row whose NEW switch and NEW port are still empty is 'not migrated yet',
  not an error - that is the normal state of most of the sheet mid-window;
* port ids are normalised ("1/7 ", "Port 1/7", "1 / 7" all mean 1/7);
* anything it cannot make sense of is reported as a problem on that row rather
  than raising, so one bad cell never costs the whole sheet.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field, fields
from datetime import date, time
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from migration_check.portmap import read_csv_text, sniff_delimiter
from switch_migrator.models import VlanBinding, tagging_summary
from switch_migrator.report.excel import SHEET_SCHEMA, STAMP_SHEET
from switch_migrator.report.tables import MODULES_TITLE

# a stamp row: key | value
KEY_AND_VALUE = 2


class SheetError(Exception):
    pass


@dataclass
class CablingRow:
    """One physical link as the sheet describes it."""
    uid: str = ""                    # migration port ID (P0001)
    old_switch: str = ""
    old_port: str = ""
    new_switch: str = ""             # filled in by the planner/technician
    new_port: str = ""
    new_mlt_id: int | None = None
    new_mlt_name: str = ""
    new_vlan: int | None = None
    # written by hand: no switch knows which rack it lives in
    rack_old: str = ""
    rack_new: str = ""
    # what the port carried before the move - the expectations to verify
    neighbor: str = ""
    port_name: str = ""              # the old port's configured name
    macs: list[str] = field(default_factory=list)
    port_vlans: list[int] = field(default_factory=list)
    port_isids: list[int] = field(default_factory=list)
    # VLAN -> I-SID, from the 'VLAN -> I-SID' cell only: the one place a pair is kept
    vlan_isids: dict[int, int] = field(default_factory=dict)
    mlt_id: int | None = None
    mlt_name: str = ""
    mlt_vlans: list[int] = field(default_factory=list)
    mlt_isids: list[int] = field(default_factory=list)
    # did the OLD aggregation run LACP? None = the sheet does not say
    lacp: bool | None = None
    # ticked by the technician once the cable is moved; None = left blank
    done: bool | None = None
    notes: str = ""                  # the installer's notes (and the tool's hints)
    plan_note: str = ""              # why the plan put it there, or did not
    media: str = ""
    usage: str = ""
    usage_why: str = ""
    kind: str = ""                   # access / mlt / uplink
    tagging: str = ""                # tagged / untagged / mixed, as written
    sheet_vlan: str = ""             # the sheet's leading VLAN column
    row_number: int = 0              # 1-based row in the file, for messages
    sheet: str = ""                  # which worksheet the row came from
    problems: list[str] = field(default_factory=list)

    @property
    def migrated(self) -> bool:
        """Has a technician recorded where this link now lives?"""
        return bool(self.new_switch and self.new_port)

    @property
    def expected_vlans(self) -> list[int]:
        """What the new port should carry: what the old port carried. (A NEW
        VLAN column, which sheets before schema 5 had, still overrides it.)"""
        if self.new_vlan is not None:
            return [self.new_vlan]
        return self.port_vlans or self.mlt_vlans


@dataclass
class Sheet:
    rows: list[CablingRow] = field(default_factory=list)
    source: Path | None = None
    sheets_read: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # what the hidden stamp sheet said about the build that wrote this file
    written_by: str = ""
    schema: int | None = None

    @property
    def migrated(self) -> list[CablingRow]:
        return [r for r in self.rows if r.migrated]

    @property
    def pending(self) -> list[CablingRow]:
        return [r for r in self.rows if not r.migrated]

    @property
    def planned(self) -> bool:
        """Was this sheet written by --plan? Then its NEW MLT ID column is the
        plan's decision, blanks included: a link the plan made a plain port
        (a one-link MLT, an SMLT leg without its peer) has no NEW MLT ID on
        purpose, and its old MLT id must not bring the aggregation back."""
        return any(r.plan_note for r in self.rows)

    @property
    def tracks_done(self) -> bool:
        """Has anybody ticked the Done column? Then NEW switch/port is the PLAN,
        and only ticked rows have actually moved. Nobody ticked anything: the
        sheet is read as before, NEW switch/port meaning moved."""
        return any(r.done for r in self.rows)

    @property
    def moved(self) -> list[CablingRow]:
        """Rows whose cable has moved - what a verification checks."""
        if not self.tracks_done:
            return self.migrated
        return [r for r in self.migrated if r.done]

    def by_new_switch(self) -> dict[str, list[CablingRow]]:
        out: dict[str, list[CablingRow]] = {}
        for row in self.migrated:
            out.setdefault(row.new_switch, []).append(row)
        return out


# Header text -> field. Matched case-insensitively after stripping everything
# that is not a letter or digit, so 'NEW MLT ID', 'new_mlt_id' and 'New MLT-Id'
# are the same column.
_COLUMNS = {
    "portid": "uid",
    "oldswitch": "old_switch",
    "oldport": "old_port",
    "newswitch": "new_switch",
    "newport": "new_port",
    "newmltid": "new_mlt_id",
    "newmltname": "new_mlt_name",
    "newvlan": "new_vlan",
    "rackold": "rack_old",
    "racknew": "rack_new",
    "tagging": "tagging",
    "enddeviceneighbor": "neighbor",   # sheet schema 4 and older
    "neighborlldp": "neighbor",
    "notes": "notes",
    "portname": "port_name",
    "macaddresses": "macs",
    "portvlans": "port_vlans",
    "portisids": "port_isids",
    "mltid": "mlt_id",               # sheet schema 4 and older
    "oldmltid": "mlt_id",
    "vlanisid": "vlan_pairs",
    "mltname": "mlt_name",
    "mltvlans": "mlt_vlans",
    "mltisids": "mlt_isids",
    "lacp": "lacp",
    "done": "done",
    "plannote": "plan_note",
    "media": "media",
    "usage": "usage",
    "why": "usage_why",
    "type": "kind",
    "vlan": "sheet_vlan",
    "vlanuntagged": "sheet_vlan",
    "untaggedvlan": "sheet_vlan",
}
# Columns the tool WRITES but does not read back: they exist for the human at
# the rack, and their content is already carried by the flat VLAN/I-SID columns
# beside them. Listing them here keeps the sheet from reporting its own
# headers as "columns not written by this tool".
# written for the person reading the sheet, never read back: each is derived
# again from its source every run (the AixBOMS cell from the export)
_WRITE_ONLY = {"mltvlanisid", "vlansource", "enddevice", "transceiver",
               "aixboms"}

# what the installer owns: read from the Cabling tab, never from Engineering
# (whose cells only show the Cabling tab's)
_INSTALLER_FIELDS = {"uid", "old_switch", "old_port", "rack_old", "rack_new",
                     "new_switch", "new_port", "done", "notes"}
_BOOKKEEPING = {"row_number", "sheet", "problems"}
ENGINEERING_PREFIX = "engineering"

_INT_FIELDS = {"new_mlt_id", "new_vlan", "mlt_id"}
_LIST_INT_FIELDS = {"port_vlans", "port_isids", "mlt_vlans", "mlt_isids"}
_LIST_STR_FIELDS = {"macs"}
_BOOL_FIELDS = {"lacp", "done"}
_TRUE = {"yes", "y", "true", "enable", "enabled", "on", "1", "x", "ok", "done",
         "\u2713", "\u2714", "ja", "j"}
_FALSE = {"no", "n", "false", "disable", "disabled", "off", "0"}

# how many repeated links a problem line names before it says '+N more'
SHOW_DUPLICATES = 5

_REQUIRED = ("old_switch", "old_port")
# how the required columns are spelled on the sheet, for the error message
_HEADER_NAMES = {"old_switch": "'Old switch'", "old_port": "'Old port'"}

_MAC_RE = re.compile(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}")


def _key(header: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(header or "").lower())


def normalise_port(value: str) -> str:
    """'Port 1/7', ' 1 / 7 ', '1/7' -> '1/7'; '48' stays '48' (ERS)."""
    text = re.sub(r"(?i)^\s*(port|interface|gi|gigabitethernet)\b", "",
                  str(value or "")).strip()
    text = re.sub(r"\s*/\s*", "/", text)
    return text.strip().strip(",;")


def _ints(value: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", str(value or ""))]


def _one_int(value: str) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    m = re.search(r"\d+", text)
    return int(m.group()) if m else None


def _macs(value: str) -> list[str]:
    """MAC cells are written as 'aa:..,bb:..' and may carry a '(+N more)' tail;
    only real MAC-shaped tokens are taken, so the tail cannot become one."""
    return [m.lower() for m in _MAC_RE.findall(str(value or ""))]


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _set_int(row: CablingRow, field_name: str, text: str) -> None:
    if not text:
        return
    parsed = _one_int(text)
    if parsed is None:
        row.problems.append(f"{field_name.replace('_', ' ')} '{text}' is not a number")
    else:
        setattr(row, field_name, parsed)


def _set_bool(row: CablingRow, field_name: str, text: str) -> None:
    word = text.lower()
    if word in _TRUE:
        setattr(row, field_name, True)
    elif word in _FALSE:
        setattr(row, field_name, False)
    elif word not in ("", "?", "-"):
        row.problems.append(f"{field_name.upper()} '{text}' is neither yes nor no")


# one entry of a VLAN -> I-SID cell: '695->2500695 (u)', 'untagged->10120 (u)',
# '250->? (t)', '100->(local) (t)'
_PAIR_RE = re.compile(r"^(\d+|untagged)->(\d+|\?|\([a-z -]+\))(?: \((t\+u|t|u)\))?$")


def _set_pairs(row: CablingRow, text: str) -> None:
    """The VLAN -> I-SID cell is the one place a current sheet says what the
    link carries: VLANs, I-SIDs and tagging come from it. On an older sheet the
    flat columns say the same and may set it again."""
    bindings = []
    for entry in (e.strip() for e in text.split(",")):
        m = _PAIR_RE.match(entry)
        if m is None:
            continue                    # '(nothing read)', a note a human added
        vlan = None if m.group(1) == "untagged" else int(m.group(1))
        isid = int(m.group(2)) if m.group(2).isdigit() else None
        bindings.append(VlanBinding(vlan, isid, m.group(3) or ""))
    if not bindings:
        return
    row.port_vlans = sorted({b.vlan for b in bindings if b.vlan is not None})
    row.port_isids = sorted({b.isid for b in bindings if b.isid is not None})
    row.vlan_isids = {b.vlan: b.isid for b in bindings
                      if b.vlan is not None and b.isid is not None}
    row.tagging = tagging_summary(bindings) or row.tagging


def _set_field(row: CablingRow, field_name: str, text: str) -> None:
    if field_name == "vlan_pairs":
        _set_pairs(row, text)
    elif field_name in _INT_FIELDS:
        _set_int(row, field_name, text)
    elif field_name in _LIST_INT_FIELDS:
        setattr(row, field_name, _ints(text))
    elif field_name in _LIST_STR_FIELDS:
        setattr(row, field_name, _macs(text))
    elif field_name in _BOOL_FIELDS:
        _set_bool(row, field_name, text)
    elif field_name in ("old_port", "new_port"):
        setattr(row, field_name, normalise_port(text))
    else:
        setattr(row, field_name, text)


def _build_row(mapping: dict[str, object], number: int) -> CablingRow:
    row = CablingRow(row_number=number)
    for field_name, raw in mapping.items():
        if field_name in ("old_port", "new_port") and isinstance(raw, (date, time)):
            # Excel turned a typed '1/7' into a date, and which of 1 July and
            # 7 January it meant depends on the laptop's locale - so it is not
            # read back as a port but left empty, which the checks below and
            # the verification report as a row to fix
            row.problems.append(
                f"{field_name.replace('_', ' ')} is a date ({raw}) - Excel "
                f"converted the port number; retype it as text, e.g. '1/7'")
            continue
        _set_field(row, field_name, _cell(raw))
    # a half-filled row is the one thing worth complaining about: it means a
    # technician started the line and something interrupted them
    if row.new_switch and not row.new_port:
        row.problems.append("NEW switch is filled in but NEW port is empty")
    if row.new_port and not row.new_switch:
        row.problems.append("NEW port is filled in but NEW switch is empty")
    return row


def _rows_from_csv(path: Path) -> list[tuple[str, list[list[object]]]]:
    # Excel writes the locale's separator and encoding: see these two
    text = read_csv_text(path)
    reader = csv.reader(io.StringIO(text, newline=""),
                        delimiter=sniff_delimiter(text))
    rows: list[list[object]] = [[*row] for row in reader]
    return [(path.name, rows)]


def _looks_like_cabling(rows: list[list[object]]) -> bool:
    # the header is the first NON-EMPTY row - _parse_table drops blank rows
    # too, so a sheet with a leading blank row must not silently vanish here
    for row in rows:
        if not any(_cell(c) for c in row):
            continue
        return any(_key(c) == "oldport" for c in row)
    return False


def _read_stamp(wb: Any) -> dict[str, str]:   # an openpyxl Workbook
    """The hidden stamp sheet the writer leaves behind, as a plain dict.

    Absent on a .csv export and on any workbook an older build wrote, which is
    not an error - it just means the read-back cannot tell whether the columns
    are the ones it expects.
    """
    if STAMP_SHEET not in wb.sheetnames:
        return {}
    stamp: dict[str, str] = {}
    for row in wb[STAMP_SHEET].iter_rows(values_only=True):
        if row and len(row) >= KEY_AND_VALUE and row[0]:
            stamp[str(row[0])] = _cell(row[1])
    return stamp


_Tables = list[tuple[str, list[list[object]]]]


def _is_engineering(name: str) -> bool:
    return name.lower().startswith(ENGINEERING_PREFIX)


# Header keys that belong to a RESULTS table and never to a fill-in cabling
# sheet. The tool writes several tables into one workbook, and Verification
# repeats Port ID / Old switch / Old port / New switch / New port, so it looks
# exactly like a cabling tab to `_looks_like_cabling`.
_RESULT_HEADERS = {"result"}


def _is_result_table(rows: list[list[object]]) -> bool:
    """Does this worksheet's header row say it is one of our output tables?

    This used to be decided by the presence of the hidden `_migrator` stamp:
    with a stamp, only `Cabling*` tabs counted. The stamp is the wrong thing
    to hang it on, because the stamp is the FIRST thing a round trip through
    another tool loses - a LibreOffice re-save, or somebody deleting an
    odd-looking hidden tab. The guard then vanished without a word and the
    Verification tab was read as cabling rows, so `--verify-migration`
    reported 22 links for 11 and `window.py` doubled how far the re-patching
    had got. The header is the tab's own evidence and survives a re-save.
    """
    for row in rows:
        if not any(_cell(c) for c in row):
            continue                    # a leading blank row, as in _parse_table
        return any(_key(c) in _RESULT_HEADERS for c in row)
    return False


def _rows_from_xlsx(path: Path,
                    sheet_name: str | None) -> tuple[_Tables, _Tables, dict[str, str]]:
    """Every worksheet that looks like a cabling sheet, in workbook order, and
    the Engineering tabs beside them.

    ALL of them, not just the first: --split-by-location writes one worksheet
    per site ('Cabling Frankfurt', 'Cabling Munich'), and reading only the
    first would verify one site and silently ignore the rest - a migration
    would look complete while half of it was never checked.
    """
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        stamp = _read_stamp(wb)
        if sheet_name:
            if sheet_name not in wb.sheetnames:
                raise SheetError(f"{path}: no sheet named '{sheet_name}' "
                                 f"(found: {', '.join(wb.sheetnames)})")
            names = [sheet_name]
        else:
            names = list(wb.sheetnames)
        # A workbook this tool wrote (it carries the stamp) also holds tables
        # that are not fill-in sheets but have an 'Old port' column (Not moved in older builds,
        # Verification). Reading those as cabling rows would count a link twice,
        # so in such a workbook only the Cabling tabs count - unless a human
        # renamed them all, in which case the header decides as for any file.
        engineering = [(n, [list(row) for row in wb[n].iter_rows(values_only=True)])
                       for n in wb.sheetnames if _is_engineering(n)]
        names = [n for n in names if not _is_engineering(n)]
        if stamp and not sheet_name:
            cabling_tabs = [n for n in names if n.lower().startswith("cabling")]
            names = cabling_tabs or names
        out = []
        for name in names:
            if name == STAMP_SHEET:
                continue
            rows = [list(row) for row in wb[name].iter_rows(values_only=True)]
            if not sheet_name and _is_result_table(rows):
                continue        # a Verification tab, stamp or no stamp
            if sheet_name or _looks_like_cabling(rows):
                out.append((name, rows))
        if not out:
            raise SheetError(
                f"{path}: no worksheet has an 'Old port' column - is this a "
                f"cabling sheet? (sheets: {', '.join(wb.sheetnames)})")
        return out, engineering, stamp
    finally:
        wb.close()


def _parse_table(where: str, raw: list[list[object]], sheet: Sheet, path: Path) -> None:
    sheet.rows += _table_rows(where, raw, sheet, path)


def _table_rows(where: str, raw: list[list[object]], sheet: Sheet, path: Path,
                skip: frozenset[str] = frozenset()) -> list[CablingRow]:
    raw = [row for row in raw if any(_cell(c) for c in row)]
    if not raw:
        return []
    headers = [_key(c) for c in raw[0]]
    index: dict[int, str] = {i: _COLUMNS[h] for i, h in enumerate(headers)
                             if h in _COLUMNS}
    missing = [name for name in _REQUIRED if name not in index.values()]
    if missing:
        pretty = ", ".join(_HEADER_NAMES[n] for n in missing)
        raise SheetError(
            f"{path} ({where}): the header row is missing the {pretty} "
            f"column(s). Use the sheet the tool wrote (--migration-sheets); "
            f"columns may be reordered and extra ones added, but the original "
            f"headers have to survive.")

    rows = []
    for number, values in enumerate(raw[1:], start=2):
        if values and _cell(values[0]).startswith(MODULES_TITLE):
            break                       # the pack list under the rows: not links
        mapping = {index[i]: values[i] for i in index
                   if i < len(values) and index[i] not in skip}
        row = _build_row(mapping, number)
        if not row.old_switch and not row.old_port:
            continue                    # a spacer or a stray note line
        row.sheet = where
        rows.append(row)

    unknown = [h for h in headers
               if h and h not in _COLUMNS and h not in _WRITE_ONLY]
    if unknown:
        # not a problem - people add their own columns - but worth saying once
        sheet.problems.append(
            f"{where}: {len(unknown)} column(s) not written by this tool were "
            f"kept and ignored")
    return rows


def _engineering_fields() -> list[str]:
    return [f.name for f in fields(CablingRow)
            if f.name not in _INSTALLER_FIELDS | _BOOKKEEPING]


def _merge_engineering(sheet: Sheet, tables: _Tables, path: Path, partial: bool) -> None:
    """Add each Engineering row's detail to the Cabling row that is the same
    link. The installer's columns are never taken from Engineering: there they
    only show Cabling.

    Matched on the OLD switch and port first and on the Port ID second. The
    old switch and port are the link's identity, are written by the tool on
    both tabs (they are not among the looked-up columns), and are already
    unique in `sheet.rows` - `_drop_duplicate_links` saw to that. The Port ID
    is a cell a human can repeat: fill-handled down the column, or copied with
    a row and then only half edited. Keyed on it first, two links sharing an ID
    sent BOTH Engineering rows' detail - the NEW MLT ID among it - onto one
    Cabling row, and left the other with none. The ID stays as the fallback for
    a sheet whose old columns are empty.
    """
    by_uid = {r.uid: r for r in sheet.rows if r.uid}
    by_port = {(r.old_switch, r.old_port): r for r in sheet.rows}
    names = _engineering_fields()
    # the installer's cells on Engineering only show Cabling's: not read here
    skip = frozenset(_INSTALLER_FIELDS - {"uid", "old_switch", "old_port"})
    for where, raw in tables:
        for eng in _table_rows(where, raw, sheet, path, skip):
            row = (by_port.get((eng.old_switch, eng.old_port))
                   if eng.old_switch and eng.old_port else None)
            if row is None and eng.uid:
                row = by_uid.get(eng.uid)
            if row is None:
                if not partial:
                    sheet.problems.append(f"{where} row {eng.row_number}: "
                                          f"{eng.uid or eng.old_port} is not on the Cabling tab")
                continue
            for name in names:
                value = getattr(eng, name)
                if value not in (None, "", []):
                    setattr(row, name, value)
            row.problems += eng.problems
        sheet.sheets_read.append(where)


def _engineering_csv(path: Path) -> _Tables:
    """`engineering*.csv` beside `cabling*.csv`, as written by one export."""
    stem = path.stem
    if not stem.lower().startswith("cabling"):
        return []
    sibling = path.with_name(ENGINEERING_PREFIX + stem[len("cabling"):] + path.suffix)
    return _rows_from_csv(sibling) if sibling.is_file() else []


def _apply_stamp(sheet: Sheet, stamp: dict[str, str]) -> None:
    """Record which build wrote the sheet, and say so if it was not this one.

    Column matching is by name and tolerant, so version skew is rarely fatal -
    but a sheet written by a build whose columns have since changed is exactly
    the case where 'tolerant' quietly means 'reading the wrong thing', and that
    is worth one line in the problems list.
    """
    if not stamp:
        return
    sheet.written_by = stamp.get("tool_version", "")
    raw = stamp.get("schema", "")
    sheet.schema = int(raw) if str(raw).isdigit() else None
    if sheet.schema is not None and sheet.schema != SHEET_SCHEMA:
        sheet.problems.append(
            f"this sheet was written by switch-migrator "
            f"{sheet.written_by or 'an older build'} (sheet schema "
            f"{sheet.schema}, this build writes {SHEET_SCHEMA}) - columns are "
            f"matched by name, so check anything that looks wrong")


def _drop_duplicate_links(sheet: Sheet) -> None:
    """One old port is one cable: keep the first row that names it, loudly.

    A backstop below `_is_result_table`, aimed at the SYMPTOM rather than at
    any one cause. Whatever produces a second row for the same (old switch,
    old port) - one of our own output tables read as cabling, a tab somebody
    copied, a hand-merged workbook - the damage is the same and is all in the
    counting: every link is verified twice, so `--verify-migration` reports
    '22 of 22 PASS' for 11 links and the window view doubles how far the
    re-patching got. The installer patches that cable once either way.

    Dropping is safe because the duplicate adds no instruction; disagreement
    between the copies is not, so it is named separately.
    """
    seen: dict[tuple[str, str], CablingRow] = {}
    kept: list[CablingRow] = []
    dupes: list[str] = []
    for row in sheet.rows:
        if not (row.old_switch and row.old_port):
            kept.append(row)            # half-named: not a link, not a dupe
            continue
        key = (row.old_switch, row.old_port)
        first = seen.get(key)
        if first is None:
            seen[key] = row
            kept.append(row)
            continue
        where = f"{row.sheet} row {row.row_number}"
        if (first.new_switch, first.new_port) != (row.new_switch, row.new_port):
            sheet.problems.append(
                f"{where}: {row.old_switch} {row.old_port} is also on "
                f"{first.sheet} row {first.row_number}, and the two rows "
                f"disagree about where it goes "
                f"({first.new_switch} {first.new_port} vs {row.new_switch} "
                f"{row.new_port}). The first was used - fix the sheet before "
                f"anyone patches this cable")
        else:
            dupes.append(f"{row.old_switch} {row.old_port} ({where})")
    sheet.rows = kept
    if dupes:
        shown = ", ".join(dupes[:SHOW_DUPLICATES])
        more = (f" (+{len(dupes) - SHOW_DUPLICATES} more)"
                if len(dupes) > SHOW_DUPLICATES else "")
        sheet.problems.append(
            f"{len(dupes)} row(s) repeat a link that is already in the sheet "
            f"and were ignored, so the counts below are per cable: "
            f"{shown}{more}")


def _name_duplicate_uids(sheet: Sheet) -> None:
    """One Port ID is one link: say so when the sheet repeats one, and do not
    carry the repeat into the next plan.

    The ID is what the two tabs, `--verify-migration` and a re-plan all join
    on, and it is the one identifying cell on a page people write into - so it
    gets fill-handled down a column and copied with a duplicated row. Nothing
    noticed: `uids_from_sheet` handed `assign_port_uids` two ports with one ID,
    which kept it on both, and the next printed sheet had it twice as well.

    The first row keeps the ID; the rest lose it and are numbered afresh, after
    the highest ID in use, so no ID in the sheet names two cables. Whatever was
    printed already had the duplicate, which is what the problem line says.
    """
    seen: dict[str, CablingRow] = {}
    clashes: list[str] = []
    for row in sheet.rows:
        if not row.uid:
            continue
        first = seen.setdefault(row.uid, row)
        if first is row:
            continue
        clashes.append(f"{row.uid} on {first.old_switch} {first.old_port} "
                       f"({first.sheet} row {first.row_number}) and "
                       f"{row.old_switch} {row.old_port} ({row.sheet} row "
                       f"{row.row_number})")
        row.uid = ""
    if clashes:
        shown = "; ".join(clashes[:SHOW_DUPLICATES])
        more = (f" (+{len(clashes) - SHOW_DUPLICATES} more)"
                if len(clashes) > SHOW_DUPLICATES else "")
        sheet.problems.append(
            f"{len(clashes)} Port ID(s) name two different links: {shown}{more}. "
            f"The first row keeps the ID and the other is given a new one - "
            f"check any sheet already printed, where the ID appears twice")


def load(path: Path, sheet_name: str | None = None) -> Sheet:
    """Read a filled-in cabling sheet (.xlsx or .csv).

    In an .xlsx, every worksheet that carries an 'Old port' column is read, so
    a workbook split per location comes back whole.
    """
    if not path.is_file():
        raise SheetError(f"cabling sheet not found: {path}")
    suffix = path.suffix.lower()
    stamp: dict[str, str] = {}
    if suffix in (".xlsx", ".xlsm"):
        tables, engineering, stamp = _rows_from_xlsx(path, sheet_name)
    elif suffix in (".csv", ".txt", ""):
        tables, engineering = _rows_from_csv(path), _engineering_csv(path)
    else:
        raise SheetError(f"{path}: unsupported file type '{suffix}' - export "
                         f"the sheet as .xlsx or .csv")

    sheet = Sheet(source=path)
    _apply_stamp(sheet, stamp)
    for where, raw in tables:
        _parse_table(where, raw, sheet, path)
        sheet.sheets_read.append(where)
    if not sheet.rows:
        raise SheetError(f"{path}: no data rows found below the header")
    _drop_duplicate_links(sheet)
    _name_duplicate_uids(sheet)
    _merge_engineering(sheet, engineering, path, partial=sheet_name is not None)
    return sheet
