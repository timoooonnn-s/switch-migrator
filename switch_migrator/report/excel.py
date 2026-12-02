"""Excel (and CSV) export of the report tables.

The workbook is not just a data dump: the cabling sheet is a document that goes
to a data centre, gets written on by hand, and comes back. So the writer takes
the presentation hints each Table carries - which columns a human fills in,
which need wrapping, which are a dropdown - and turns them into a sheet that is
hard to fill in wrongly and readable on paper:

* the columns a technician writes into are shaded, unlocked and wide enough to
  write in, and everything derived from the devices is locked so it cannot be
  edited by accident (no password: this is a guard rail, not a security
  control - the sheet's protection is trivially removable by anyone who needs
  to);
* a NEW switch is picked from a dropdown rather than typed, and the MLT id
  cell refuses anything that is not a whole number;
* wide columns wrap instead of being cut off at the column edge;
* the header row and the identifying columns stay put while scrolling right;
* it prints landscape, fit to width, with the header repeated on every page and
  a page break whenever the old switch changes - so no rack's rows straddle two
  sheets of paper.

A hidden sheet records which tool version wrote the workbook and what the
columns were, so reading a filled-in sheet back can tell a current sheet from
one produced by an older build.
"""

from __future__ import annotations

import csv
import math
import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import (
    Alignment,
    Border,
    Font,
    PatternFill,
    Protection,
    Side,
)
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from switch_migrator import __version__
from switch_migrator.report.tables import Table

# row 1 is the header
FIRST_DATA_ROW = 2
# an inline dropdown list is limited to this many characters by the file format
INLINE_LIST_MAX = 255

# Bumped whenever the cabling sheet's columns change in a way that a read-back
# should know about. Recorded in the hidden stamp sheet.
SHEET_SCHEMA = 5
STAMP_SHEET = "_migrator"

_FILLS = {
    "ok": PatternFill("solid", start_color="C6EFCE"),
    "warn": PatternFill("solid", start_color="FFEB9C"),
    "error": PatternFill("solid", start_color="FFC7CE"),
    # a row nobody re-patches (uplink, vIST, a dead port): there to be looked
    # at, not worked on
    "muted": PatternFill("solid", start_color="EDEDED"),
}
_HEADER_FILL = PatternFill("solid", start_color="1F3864")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
# the columns a human writes into: pale amber, so they are obvious on a colour
# screen and still visibly lighter than everything else on a mono printout
_MANUAL_FILL = PatternFill("solid", start_color="FFF2CC")
_MANUAL_HEADER_FILL = PatternFill("solid", start_color="BF8F00")

_THIN = Side(style="thin", color="BFBFBF")
_GRID = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

# Excel worksheet titles: 31 characters, and these are illegal in them.
# Location names come from the user's config ('Frankfurt DC1/DC2'), so both
# limits are reachable in normal use.
SHEET_TITLE_MAX = 31
_ILLEGAL_TITLE = re.compile(r"[\[\]:*?/\\]")

# Column widths. Wrapped columns get a fixed, readable width rather than one
# derived from their longest cell (a 14-VLAN pair list would otherwise ask for
# 200 characters and be clipped at the cap anyway).
_WRAP_WIDTH = 34
_MANUAL_WIDTH = 16
_MAX_WIDTH = 46


def _sheet_title(title: str, used: set[str]) -> str:
    clean = _ILLEGAL_TITLE.sub("-", title).strip() or "Sheet"
    clean = clean[:SHEET_TITLE_MAX]
    if clean not in used:
        used.add(clean)
        return clean
    # two long location names can collide once truncated; number them rather
    # than letting openpyxl silently rename or raise
    for n in range(2, 100):
        suffix = f" ({n})"
        candidate = clean[:SHEET_TITLE_MAX - len(suffix)] + suffix
        if candidate not in used:
            used.add(candidate)
            return candidate
    used.add(clean)
    return clean


def _column_width(table: Table, index: int, header: str) -> int:
    if header in table.wrap_columns:
        return _WRAP_WIDTH
    longest = max([len(str(header))]
                  + [len(str(r[index])) for r in table.rows[:500]], default=0)
    if header in table.manual_columns:
        return max(_MANUAL_WIDTH, min(longest + 2, _MAX_WIDTH))
    return min(longest + 2, _MAX_WIDTH)


def _write_header(ws: Worksheet, table: Table) -> None:
    ws.append(table.headers)
    for index, header in enumerate(table.headers, start=1):
        cell = ws.cell(row=1, column=index)
        cell.fill = (_MANUAL_HEADER_FILL
                     if header in table.manual_columns or header in table.linked_columns
                     else _HEADER_FILL)
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="center",
                                   wrap_text=True)
        cell.border = _GRID
    ws.row_dimensions[1].height = 30


def _add_validations(ws: Worksheet, table: Table, last_row: int) -> None:
    """Dropdowns and whole-number checks on the columns a human fills in."""
    if last_row < FIRST_DATA_ROW:
        return
    for header, choices in table.choice_columns.items():
        if header not in table.headers or not choices:
            continue
        letter = get_column_letter(table.headers.index(header) + 1)
        # An inline list is limited to 255 characters in the file format, and
        # past that the dropdown silently does not appear. The comment here
        # promised a plain note instead; the code just skipped the column, so a
        # window naming twenty new switches produced a sheet with no dropdown
        # and nothing saying why.
        letter_cells = f"{letter}2:{letter}{last_row}"
        formula = '"' + ",".join(choices) + '"'
        if len(formula) > INLINE_LIST_MAX:
            note = DataValidation(showInputMessage=True, allow_blank=True)
            note.promptTitle = "Type one of these"
            note.prompt = ("Too many target switches for a dropdown - type the "
                           "name exactly:\n" + ", ".join(choices))[:255]
            ws.add_data_validation(note)
            note.add(letter_cells)
            continue
        dv = DataValidation(type="list", formula1=formula, allow_blank=True,
                            showDropDown=False)
        dv.error = "Pick one of the switches this migration targets."
        dv.errorTitle = "Not a target switch"
        dv.prompt = "Pick the switch this link now lands on."
        ws.add_data_validation(dv)
        dv.add(letter_cells)

    for header in table.int_columns:
        if header not in table.headers:
            continue
        letter = get_column_letter(table.headers.index(header) + 1)
        dv = DataValidation(type="whole", operator="between", formula1=1,
                            formula2=1000000, allow_blank=True)
        dv.error = "This cell takes a number only."
        dv.errorTitle = "Numbers only"
        ws.add_data_validation(dv)
        dv.add(f"{letter}2:{letter}{last_row}")


def _add_page_breaks(ws: Worksheet, table: Table) -> None:
    """One printed page per group, so a rack's rows never span two sheets."""
    if not table.page_break_column or table.page_break_column not in table.headers:
        return
    index = table.headers.index(table.page_break_column)
    previous = None
    for offset, row in enumerate(table.rows):
        value = row[index]
        if previous is not None and value != previous:
            # break BEFORE this row, i.e. after the previous one
            ws.row_breaks.append(Break(id=offset + 1))
        previous = value


# A4 landscape, 1 cm side margins: what a printed sheet has to fit into
PAGE_WIDTH_MM = 297.0
SIDE_MARGIN_IN = 0.4
_MM_PER_INCH = 25.4
# Calibri 11: a column of width w is about 7*w+5 pixels at 96 dpi
_PX_PER_CHAR, _PX_PER_COLUMN, _DPI = 7, 5, 96
# one wrapped line of Calibri 11, in points, and the padding around a cell's text
_LINE_PT, _CELL_PAD_PT = 14.5, 6.0


def printed_width_mm(widths: list[float]) -> float:
    """How wide these columns print at 100 %."""
    px = sum(w * _PX_PER_CHAR + _PX_PER_COLUMN for w in widths)
    return px / _DPI * _MM_PER_INCH


def printable_width_mm() -> float:
    return PAGE_WIDTH_MM - 2 * SIDE_MARGIN_IN * _MM_PER_INCH


def _setup_printing(ws: Worksheet, table: Table) -> None:
    """A4 landscape, every column on the page, the header row on every page, one
    page per group (old switch), and on each page which tab, when and which
    page - a printout that comes back from the floor still says what it is."""
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_margins.left = ws.page_margins.right = SIDE_MARGIN_IN
    ws.page_margins.top = ws.page_margins.bottom = 0.6
    ws.page_margins.header = ws.page_margins.footer = 0.25
    ws.oddHeader.left.text = "&F"
    ws.oddHeader.center.text = "&A"
    ws.oddHeader.right.text = "printed &D &T"
    ws.oddFooter.center.text = "page &P of &N"
    ws.print_title_rows = "1:1"
    ws.print_options.horizontalCentered = True
    _add_page_breaks(ws, table)


def _row_heights(ws: Worksheet, table: Table) -> None:
    """Room to write in, and wrapped text never cut off on paper (Excel does
    not grow a row for wrapped text it did not lay out itself)."""
    if not table.min_row_height:
        return
    wrapped = [(i, table.column_widths.get(h, _WRAP_WIDTH))
               for i, h in enumerate(table.headers) if h in table.wrap_columns]
    for offset, row in enumerate(table.rows):
        lines = max([math.ceil(len(str(row[i])) / max(width - 1, 1)) for i, width in wrapped]
                    + [1])
        ws.row_dimensions[FIRST_DATA_ROW + offset].height = max(
            table.min_row_height, lines * _LINE_PT + _CELL_PAD_PT)


def _freeze(ws: Worksheet, table: Table) -> None:
    """Keep the header - and the columns that identify a row - on screen."""
    columns = min(table.freeze_columns, len(table.headers))
    ws.freeze_panes = f"{get_column_letter(columns + 1)}2" if columns else "A2"


# the column both linked tabs find a row by
LINK_KEY = "Port ID"


def _quoted(title: str) -> str:
    return "'" + title.replace("'", "''") + "'"


# What a link formula carries in place of its own row number, substituted per
# row. NOT a `str.format` field: the formula embeds the source sheet's TITLE,
# which comes from a location group name the user chose
# (`--location-group 'NAME=...'`). A name holding a brace - 'Frankfurt {neu}' -
# made `.format(row=...)` read it as a field of its own and raise
# `KeyError: 'neu'` while the workbook was being written, which loses the whole
# deliverable at the end of a collection run. `str.replace` interprets nothing.
ROW_MARKER = "{row}"


def _link_formulas(table: Table, source: Table | None,
                   source_title: str) -> dict[int, str]:
    """{column index: formula template carrying ROW_MARKER} for the linked columns.

    Looked up by Port ID rather than by row number, so sorting or filtering
    either tab never shows one link's cell on another link's row. ""& makes an
    empty source cell show empty instead of 0.
    """
    if source is None or LINK_KEY not in table.headers or LINK_KEY not in source.headers:
        return {}
    key = get_column_letter(table.headers.index(LINK_KEY) + 1)
    src_key = get_column_letter(source.headers.index(LINK_KEY) + 1)
    sheet = _quoted(source_title)
    out = {}
    for header in table.linked_columns:
        if header not in table.headers or header not in source.headers:
            continue
        col = get_column_letter(source.headers.index(header) + 1)
        out[table.headers.index(header)] = (
            f'=IFERROR(""&INDEX({sheet}!${col}:${col},MATCH(${key}{ROW_MARKER},'
            f'{sheet}!${src_key}:${src_key},0)),"")')
    return out


def _add_link_prompts(ws: Worksheet, table: Table, linked: dict[int, str],
                      last_row: int) -> None:
    """Say where to write instead, on the cells that only show another tab."""
    if not linked or last_row < FIRST_DATA_ROW:
        return
    dv = DataValidation(showInputMessage=True, allow_blank=True)
    dv.promptTitle = "Shown from the Cabling tab"
    dv.prompt = f"Write this on '{table.linked_table}'; this cell follows it."
    ws.add_data_validation(dv)
    for index in linked:
        letter = get_column_letter(index + 1)
        dv.add(f"{letter}2:{letter}{last_row}")


def _write_table(wb: Workbook, table: Table, used_titles: set[str],
                 written: dict[str, tuple[Table, str]]) -> None:
    title = _sheet_title(table.title, used_titles)
    written[table.title] = (table, title)
    ws = wb.create_sheet(title=title)
    _write_header(ws, table)
    source, source_title = written.get(table.linked_table, (None, ""))
    linked = _link_formulas(table, source, source_title)

    manual = {i for i, h in enumerate(table.headers)
              if h in table.manual_columns}
    wrapped = {i for i, h in enumerate(table.headers) if h in table.wrap_columns}
    protect = bool(table.manual_columns)

    for row, severity in zip(table.rows, table.severities, strict=True):
        ws.append([str(c) if not isinstance(c, (int, float)) else c
                   for c in row])
        excel_row = ws.max_row
        fill = _FILLS.get(severity or "")
        for index in range(len(table.headers)):
            cell = ws.cell(row=excel_row, column=index + 1)
            cell.border = _GRID
            if index in linked:
                cell.value = linked[index].replace(ROW_MARKER, str(excel_row))
                cell.fill = _MANUAL_FILL    # the same look as where it is written
            elif index in manual:
                # the technician's columns keep their own shading even on a
                # coloured row - that is where the eye has to land
                cell.fill = _MANUAL_FILL
                # Text, so Excel keeps what is typed: in a General cell a
                # technician's '1/7' becomes the 7th of January
                cell.number_format = "@"
                if protect:
                    cell.protection = Protection(locked=False)
            elif fill is not None:
                cell.fill = fill
            if index in wrapped:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            else:
                cell.alignment = Alignment(vertical="top")

    _freeze(ws, table)
    last_row = ws.max_row
    ws.auto_filter.ref = f"A1:{get_column_letter(len(table.headers))}{last_row}"
    for index, header in enumerate(table.headers, start=1):
        ws.column_dimensions[get_column_letter(index)].width = \
            table.column_widths.get(header) or _column_width(table, index - 1, header)
    _row_heights(ws, table)
    _add_validations(ws, table, last_row)
    _add_link_prompts(ws, table, linked, last_row)
    _setup_printing(ws, table)
    if table.summary_title:
        _write_summary(ws, table, last_row, protect)
    if protect:
        # a guard rail against overwriting collected data by accident, not a
        # lock: no password, and every fill-in column is left editable
        ws.protection.sheet = True
        ws.protection.formatCells = False
        ws.protection.selectLockedCells = False
        ws.protection.autoFilter = False
        ws.protection.sort = False


def _write_summary(ws: Worksheet, table: Table, last_row: int, protect: bool) -> None:
    """The block under the rows (the pack list), on a page of its own: a title
    row, a header row and its rows, each value merged over the table columns
    its summary column spans."""
    ws.row_breaks.append(Break(id=last_row))
    title_row = last_row + 2
    ws.cell(row=title_row, column=1, value=table.summary_title).font = Font(bold=True, size=14)
    ws.row_dimensions[title_row].height = 24
    starts, column = [], 1
    for _header, span in table.summary_columns:
        starts.append((column, column + span - 1))
        column += span
    widths = [sum(ws.column_dimensions[get_column_letter(c)].width or _WRAP_WIDTH
                  for c in range(a, b + 1)) for a, b in starts]
    manual = {i for i, (h, _) in enumerate(table.summary_columns) if h in table.summary_manual}
    rows: list[list[object]] = [[h for h, _ in table.summary_columns], *table.summary]
    for offset, values in enumerate(rows):
        r = title_row + 1 + offset
        lines = 1
        for i, ((a, b), value) in enumerate(zip(starts, values, strict=True)):
            text = value if isinstance(value, (int, float)) else str(value)
            if b > a:
                ws.merge_cells(start_row=r, start_column=a, end_row=r, end_column=b)
            for c in range(a, b + 1):
                ws.cell(row=r, column=c).border = _GRID
            cell = ws.cell(row=r, column=a, value=text)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if offset == 0:
                cell.fill = _MANUAL_HEADER_FILL if i in manual else _HEADER_FILL
                cell.font = _HEADER_FONT
            elif i in manual:
                cell.fill = _MANUAL_FILL
                if protect:
                    cell.protection = Protection(locked=False)
            lines = max(lines, math.ceil(len(str(text)) / max(widths[i] - 1, 1)))
        ws.row_dimensions[r].height = max(table.min_row_height, lines * _LINE_PT + _CELL_PAD_PT)


def _write_stamp(wb: Workbook, tables: list[Table], meta: dict[str, str] | None) -> None:
    """A hidden sheet saying which build wrote this workbook, and with which
    columns - so reading a filled-in sheet back can spot version skew instead
    of quietly misreading a renamed column."""
    ws = wb.create_sheet(title=STAMP_SHEET)
    ws.append(["key", "value"])
    rows = {
        "schema": SHEET_SCHEMA,
        "tool_version": __version__,
        "generated": datetime.now().isoformat(timespec="seconds"),
    }
    rows.update({str(k): str(v) for k, v in (meta or {}).items()})
    for key, value in rows.items():
        ws.append([key, value])
    for table in tables:
        ws.append([f"columns:{table.title}", "|".join(table.headers)])
    ws.sheet_state = "hidden"


def write_excel(tables: list[Table], path: Path, meta: dict[str, str] | None = None) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    used_titles: set[str] = set()
    # a linked table looks its source up by the source's sheet title, which may
    # have been shortened or numbered - so tables are written in order and
    # every title is remembered
    written: dict[str, tuple[Table, str]] = {}
    for table in tables:
        _write_table(wb, table, used_titles, written)
    _write_stamp(wb, tables, meta)
    # a workbook with a cabling sheet opens on it: it is what gets printed
    first = next((i for i, ws in enumerate(wb.worksheets)
                  if ws.title.lower().startswith("cabling")), None)
    if first is not None:
        wb.active = first
        for ws in wb.worksheets:
            ws.sheet_view.tabSelected = ws is wb.worksheets[first]
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def write_csv(tables: list[Table], directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for table in tables:
        slug = re.sub(r"[^a-z0-9]+", "_", table.title.lower()).strip("_")
        path = directory / f"{slug}.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(table.headers)
            writer.writerows(table.rows)
        written.append(path)
    return written
