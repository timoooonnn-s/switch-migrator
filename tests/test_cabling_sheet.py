"""Reading a filled-in cabling sheet back in.

The sheet has been through a data centre and a spreadsheet program before it
comes back, so these tests are mostly about tolerance: added columns, moved
columns, hand-typed port ids, half-finished rows.
"""

import csv
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from switch_migrator import cabling_sheet as CS
from switch_migrator.models import UNTAGGED, Platform, PortState, SwitchAudit, VlanBinding
from switch_migrator.plan import uids_from_sheet
from switch_migrator.report.excel import (
    SHEET_SCHEMA,
    STAMP_SHEET,
    printable_width_mm,
    printed_width_mm,
    write_csv,
    write_excel,
)
from switch_migrator.report.migration import (
    ENGINEERING_HEADERS,
    assign_port_uids,
    build_cabling,
    build_engineering,
)
from switch_migrator.report.tables import Table

HEADERS = ["VLAN", "Type", "Port ID", "End device / neighbor", "NEW switch",
           "NEW port", "NEW MLT ID", "NEW MLT name", "NEW VLAN", "Old switch",
           "Old port", "MLT ID", "MLT name", "MLT VLANs", "MLT I-SIDs",
           "Port VLANs", "Port I-SIDs", "MAC addresses", "Media", "Usage", "Why"]


ROW_MLT_ID = 35           # the MLT id the filled-in row carries


def _row(**kw) -> list:
    values = dict.fromkeys(HEADERS, "")
    values.update(kw)
    return [values[h] for h in HEADERS]


def _csv(tmp_path: Path, rows: list[list], headers: list[str] | None = None) -> Path:
    path = tmp_path / "cabling.csv"
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers or HEADERS)
        writer.writerows(rows)
    return path


def test_reads_the_columns_the_tool_wrote(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7",
                "End device / neighbor": "srv-esx-01",
                "MAC addresses": "00:11:22:33:44:55,00:11:22:33:44:56",
                "Port VLANs": "695,735", "Port I-SIDs": "2500695,2510735",
                "MLT ID": "35", "MLT name": "MLT035", "Media": "10GbSR",
                "Usage": "IN USE", "Type": "mlt"}),
    ])
    sheet = CS.load(path)
    row = sheet.rows[0]
    assert row.uid == "P0001"
    assert (row.old_switch, row.old_port) == ("gx-01", "1/7")
    assert (row.new_switch, row.new_port) == ("leaf-01", "1/7")
    assert row.neighbor == "srv-esx-01"
    assert row.macs == ["00:11:22:33:44:55", "00:11:22:33:44:56"]
    assert row.port_vlans == [695, 735]
    assert row.port_isids == [2500695, 2510735]
    assert row.mlt_id == ROW_MLT_ID
    assert row.mlt_name == "MLT035"
    assert row.media == "10GbSR"
    assert row.usage == "IN USE"
    assert row.kind == "mlt"
    assert row.migrated
    assert sheet.problems == []


def test_extra_and_reordered_columns_are_fine(tmp_path):
    """People add their own columns and move things around. That must not
    break a file the whole migration depends on."""
    headers = ["Done by", "Old port", "NEW port", "Old switch", "NEW switch",
               "Rack", "Port ID"]
    path = _csv(tmp_path, [["TK", "1/7", "1/9", "gx-01", "leaf-01", "R14",
                            "P0001"]], headers)
    sheet = CS.load(path)
    row = sheet.rows[0]
    assert (row.old_switch, row.old_port) == ("gx-01", "1/7")
    assert (row.new_switch, row.new_port) == ("leaf-01", "1/9")
    assert row.uid == "P0001"
    assert sheet.problems           # says it kept columns it does not know


def test_hand_typed_port_ids_are_normalised(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": " Port 1/7 ",
                "NEW switch": "leaf-01", "NEW port": "1 / 9"}),
        _row(**{"Old switch": "ers-01", "Old port": "48",
                "NEW switch": "leaf-01", "NEW port": "GigabitEthernet 1/12"}),
    ])
    rows = CS.load(path).rows
    assert (rows[0].old_port, rows[0].new_port) == ("1/7", "1/9")
    assert (rows[1].old_port, rows[1].new_port) == ("48", "1/12")


def test_the_more_tail_of_a_mac_cell_is_not_read_as_a_mac(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7",
                "MAC addresses": "00:11:22:33:44:55 (+37 more)"})])
    assert CS.load(path).rows[0].macs == ["00:11:22:33:44:55"]


def test_unfilled_rows_are_pending_not_errors(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7"}),
        _row(**{"Old switch": "gx-01", "Old port": "1/8",
                "NEW switch": "leaf-01", "NEW port": "1/8"}),
    ])
    sheet = CS.load(path)
    assert len(sheet.pending) == 1
    assert len(sheet.migrated) == 1
    assert not sheet.pending[0].problems


def test_half_filled_rows_are_flagged(tmp_path):
    """A technician who started a line and got interrupted is the one case
    worth complaining about - it looks migrated but is not."""
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01"}),
        _row(**{"Old switch": "gx-01", "Old port": "1/8", "NEW port": "1/8"}),
    ])
    rows = CS.load(path).rows
    assert "NEW port is empty" in rows[0].problems[0]
    assert "NEW switch is empty" in rows[1].problems[0]
    assert not rows[0].migrated
    assert not rows[1].migrated


def test_new_vlan_overrides_the_old_one(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7", "Port VLANs": "695",
                "NEW VLAN": "800"}),
        _row(**{"Old switch": "gx-01", "Old port": "1/8", "Port VLANs": "695"}),
        _row(**{"Old switch": "gx-01", "Old port": "1/9", "MLT VLANs": "200,300"}),
    ])
    rows = CS.load(path).rows
    assert rows[0].expected_vlans == [800]      # the planner's decision wins
    assert rows[1].expected_vlans == [695]
    assert rows[2].expected_vlans == [200, 300]  # MLT VLANs when the port has none


def test_a_nonsense_number_is_a_row_problem_not_a_crash(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7",
                "NEW MLT ID": "ask Timo"})])
    row = CS.load(path).rows[0]
    assert row.new_mlt_id is None
    assert any("not a number" in p for p in row.problems)
    assert row.migrated             # the rest of the row is still usable


def test_blank_and_spacer_lines_are_skipped(tmp_path):
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7"}),
        [""] * len(HEADERS),
        _row(),
        _row(**{"Old switch": "gx-01", "Old port": "1/8"}),
    ])
    assert [r.old_port for r in CS.load(path).rows] == ["1/7", "1/8"]


def test_a_file_that_is_not_a_cabling_sheet_says_so(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("name,value\nfoo,1\n")
    with pytest.raises(CS.SheetError, match="'Old switch', 'Old port'"):
        CS.load(path)


def test_clear_errors_for_missing_or_empty_files(tmp_path):
    with pytest.raises(CS.SheetError, match="not found"):
        CS.load(tmp_path / "nope.csv")
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    with pytest.raises(CS.SheetError, match="empty"):
        CS.load(empty)
    headers_only = _csv(tmp_path, [])
    with pytest.raises(CS.SheetError, match="no data rows"):
        CS.load(headers_only)


# --------------------------- the real .xlsx --------------------------------

def test_reads_the_xlsx_the_tool_writes(tmp_path):
    """Round-trip through the actual writer: the sheet the technicians get is
    the sheet this has to read."""

    table = Table("Cabling", HEADERS)
    table.add(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                      "Old port": "1/7", "Port VLANs": "695",
                      "MAC addresses": "00:11:22:33:44:55"}))
    other = Table("Port Info", ["Port ID", "Switch"])
    other.add(["P0001", "gx-01"])
    path = tmp_path / "sheets.xlsx"
    write_excel([other, table], path)          # cabling is NOT the first sheet

    sheet = CS.load(path)
    assert len(sheet.rows) == 1
    assert sheet.rows[0].old_port == "1/7"
    assert sheet.rows[0].macs == ["00:11:22:33:44:55"]


def test_xlsx_sheet_can_be_named(tmp_path):

    table = Table("Patching", HEADERS)
    table.add(_row(**{"Old switch": "gx-01", "Old port": "1/7"}))
    path = tmp_path / "sheets.xlsx"
    write_excel([table], path)
    assert CS.load(path, sheet_name="Patching").rows[0].old_switch == "gx-01"
    with pytest.raises(CS.SheetError, match="no sheet named"):
        CS.load(path, sheet_name="Nope")


def test_every_cabling_worksheet_is_read_not_just_the_first(tmp_path):
    """--split-by-location writes one worksheet per site. Reading only the
    first would verify one site and silently ignore the rest - the migration
    would look complete while half of it was never checked."""

    tables = [Table("Summary", ["Switch", "Ports up"])]
    tables[0].add(["gx-11-s72-p1", "12/48"])          # not a cabling sheet
    for site, switch in (("Frankfurt", "gx-11-s72-p1"), ("Munich", "mu-01-a")):
        t = Table(f"Cabling {site}", HEADERS)
        t.add(_row(**{"Port ID": f"P-{site}", "Old switch": switch,
                      "Old port": "1/1", "NEW switch": "leaf-01",
                      "NEW port": "1/1"}))
        tables.append(t)
    path = tmp_path / "sheets.xlsx"
    write_excel(tables, path)

    sheet = CS.load(path)
    assert sheet.sheets_read == ["Cabling Frankfurt", "Cabling Munich"]
    assert {r.old_switch for r in sheet.rows} == {"gx-11-s72-p1", "mu-01-a"}
    # and each row remembers where it came from, for the error messages
    assert {r.sheet for r in sheet.rows} == {"Cabling Frankfurt",
                                             "Cabling Munich"}


def test_one_worksheet_can_still_be_singled_out(tmp_path):

    tables = []
    for site, switch in (("Frankfurt", "gx-11-s72-p1"), ("Munich", "mu-01-a")):
        t = Table(f"Cabling {site}", HEADERS)
        t.add(_row(**{"Old switch": switch, "Old port": "1/1"}))
        tables.append(t)
    path = tmp_path / "sheets.xlsx"
    write_excel(tables, path)
    sheet = CS.load(path, sheet_name="Cabling Munich")
    assert [r.old_switch for r in sheet.rows] == ["mu-01-a"]


def test_xlsx_worksheet_with_a_leading_blank_row_is_still_read(tmp_path):
    """openpyxl hands back leading blank rows; the header detection must skip
    them like the parser does, or the whole worksheet silently vanishes."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Cabling"
    ws.append([])                       # a stray empty first row
    ws.append(["Old switch", "Old port", "NEW switch", "NEW port"])
    ws.append(["gx-01", "1/7", "leaf-01", "1/1"])
    path = tmp_path / "sheet.xlsx"
    wb.save(path)
    sheet = CS.load(path)
    assert len(sheet.rows) == 1
    assert sheet.rows[0].old_port == "1/7"


# --------------------------------------------------------------------------- #
# The sheet the writer produces, read straight back in
# --------------------------------------------------------------------------- #

def _written_sheet(tmp_path, rows=None):

    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS,
                    reachable=True)
    a.ports = [PortState(port="1/1", admin_up=True, oper_up=True,
                         lldp_neighbor="srv-a", usage="IN USE",
                         bindings=[VlanBinding(vlan=695, isid=2500695,
                                               tagging=UNTAGGED,
                                               source="running-config")])]
    assign_port_uids([a])
    path = tmp_path / "cabling.xlsx"
    write_excel([build_cabling([a], ["new-01", "new-02"]), build_engineering([a])], path)
    return path


def test_the_written_cabling_sheet_reads_back(tmp_path):
    path = _written_sheet(tmp_path)
    sheet = CS.load(path)
    assert len(sheet.rows) == 1
    row = sheet.rows[0]
    assert row.old_switch == "old-01"
    assert row.old_port == "1/1"
    assert row.uid == "P0001"
    assert row.tagging == "untagged"
    # the rack columns exist and are empty - a human fills them in
    assert row.rack_old == ""
    assert row.rack_new == ""
    # the hidden stamp is not mistaken for a worksheet of links
    assert "_migrator" not in sheet.sheets_read
    # tagging lives on the Engineering tab: joined in by Port ID
    assert sheet.sheets_read == ["Cabling", "Engineering"]


def test_the_installer_tab_holds_only_what_the_installer_needs(tmp_path):
    wb = load_workbook(_written_sheet(tmp_path))
    header = [c.value for c in wb["Cabling"][1]]
    assert header == ["Port ID", "End device", "Rack (old)", "Old switch", "Old port",
                      "Rack (new)", "NEW switch", "NEW port", "Done", "Notes"]
    # the engineer's tab starts with the very same columns
    eng = [c.value for c in wb["Engineering"][1]]
    assert eng[:len(header)] == header


def test_the_engineering_tab_shows_what_the_installer_wrote(tmp_path):
    """One place to write: Engineering looks the row up on Cabling by Port ID,
    so the two tabs cannot disagree after an edit."""
    wb = load_workbook(_written_sheet(tmp_path))
    header = [c.value for c in wb["Engineering"][1]]
    cell = wb["Engineering"].cell(row=2, column=header.index("NEW port") + 1).value
    assert cell.startswith("=IFERROR(")
    assert "MATCH($A2,'Cabling'!$A:$A,0)" in cell


def test_an_edit_on_the_cabling_tab_wins_over_engineering(tmp_path):
    """The installer's columns are read from Cabling only - even if a stale
    value sits in the same column on Engineering (a pasted-over formula)."""
    path = _written_sheet(tmp_path)
    wb = load_workbook(path)
    cab, eng = wb["Cabling"], wb["Engineering"]
    col = [c.value for c in cab[1]].index("NEW port") + 1
    cab.cell(row=2, column=col).value = "1/7"
    eng.cell(row=2, column=col).value = "1/99"
    sw = [c.value for c in cab[1]].index("NEW switch") + 1
    cab.cell(row=2, column=sw).value = "new-01"
    wb.save(path)
    row = CS.load(path).rows[0]
    assert (row.new_switch, row.new_port) == ("new-01", "1/7")
    assert row.neighbor == "srv-a"                  # from Engineering


def test_the_csv_export_reads_back_as_a_pair(tmp_path):
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS, reachable=True)
    a.ports = [PortState(port="1/1", oper_up=True, lldp_neighbor="srv-a", usage="IN USE",
                         bindings=[VlanBinding(vlan=695, isid=2500695, tagging=UNTAGGED)])]
    assign_port_uids([a])
    write_csv([build_cabling([a]), build_engineering([a])], tmp_path)
    sheet = CS.load(tmp_path / "cabling.csv")
    assert sheet.sheets_read == ["cabling.csv", "engineering.csv"]
    assert sheet.rows[0].tagging == "untagged"          # from engineering.csv


def test_the_stamp_records_the_build_that_wrote_the_sheet(tmp_path):
    sheet = CS.load(_written_sheet(tmp_path))
    assert sheet.schema == SHEET_SCHEMA
    assert sheet.written_by
    # a current sheet raises no version complaint
    assert not [p for p in sheet.problems if "written by switch-migrator" in p]


def test_a_sheet_from_an_older_build_is_flagged_not_rejected(tmp_path):

    path = _written_sheet(tmp_path)
    wb = load_workbook(path)
    stamp = wb[STAMP_SHEET]
    for row in stamp.iter_rows():
        if row[0].value == "schema":
            row[1].value = "1"
    wb.save(path)

    sheet = CS.load(path)
    assert len(sheet.rows) == 1            # still read, not rejected
    assert any("sheet schema 1" in p for p in sheet.problems)


def test_rack_columns_are_read_when_filled_in(tmp_path):
    path = _written_sheet(tmp_path)
    wb = load_workbook(path)
    ws = wb["Cabling"]
    headers = [c.value for c in ws[1]]
    ws.cell(row=2, column=headers.index("Rack (old)") + 1).value = "R12"
    ws.cell(row=2, column=headers.index("Rack (new)") + 1).value = "R44"
    ws.cell(row=2, column=headers.index("NEW switch") + 1).value = "new-01"
    ws.cell(row=2, column=headers.index("NEW port") + 1).value = "Port 1/9"
    wb.save(path)

    row = CS.load(path).rows[0]
    assert row.rack_old == "R12"
    assert row.rack_new == "R44"
    assert row.migrated
    assert row.new_switch == "new-01"
    assert row.new_port == "1/9"           # normalised on the way in


def test_fill_in_cells_are_text_so_excel_keeps_a_typed_port(tmp_path):
    """In a General cell Excel turns a typed '1/7' into the 7th of January."""
    wb = load_workbook(_written_sheet(tmp_path))
    ws = wb["Cabling"]
    headers = [c.value for c in ws[1]]
    assert ws.cell(row=2, column=headers.index("NEW port") + 1).number_format == "@"


def test_a_port_excel_turned_into_a_date_is_a_row_problem(tmp_path):
    """Which of 1 July and 7 January it was depends on the laptop's locale, so
    it is not guessed back: the row says what happened and stays unmigrated."""
    path = _written_sheet(tmp_path)
    wb = load_workbook(path)
    ws = wb["Cabling"]
    headers = [c.value for c in ws[1]]
    ws.cell(row=2, column=headers.index("NEW switch") + 1).value = "new-01"
    ws.cell(row=2, column=headers.index("NEW port") + 1).value = datetime(2026, 1, 7)
    wb.save(path)

    row = CS.load(path).rows[0]
    assert row.new_port == ""
    assert not row.migrated
    assert any("Excel converted the port number" in p for p in row.problems)


def test_the_tools_own_columns_are_not_reported_as_foreign(tmp_path):
    """The sheet writes VLAN -> I-SID, MLT VLAN -> I-SID and VLAN source for
    the human at the rack and does not read them back. Counting them as
    somebody's own additions made every read-back complain about the file the
    tool had just written."""
    sheet = CS.load(_written_sheet(tmp_path))
    assert not [p for p in sheet.problems if "not written by this tool" in p]


def test_a_genuinely_foreign_column_is_still_reported(tmp_path):
    path = _written_sheet(tmp_path)
    wb = load_workbook(path)
    ws = wb["Cabling"]
    ws.cell(row=1, column=ws.max_column + 1).value = "Signed off by"
    wb.save(path)
    sheet = CS.load(path)
    assert any("1 column(s) not written by this tool" in p
               for p in sheet.problems)


# --- on paper -------------------------------------------------------------------

def test_the_cabling_tab_prints_on_a4_landscape_at_full_size(tmp_path):
    """The installer takes the Cabling tab to the rack on paper: every column on
    an A4 landscape page without shrinking it, the header on every page."""
    ws = load_workbook(_written_sheet(tmp_path))["Cabling"]
    assert int(ws.page_setup.paperSize) == int(ws.PAPERSIZE_A4)
    assert ws.page_setup.orientation == "landscape"
    assert ws.page_setup.fitToWidth == 1
    assert ws.print_title_rows.replace("$", "") == "1:1"
    widths = [ws.column_dimensions[get_column_letter(i)].width
              for i in range(1, ws.max_column + 1)]
    assert printed_width_mm(widths) <= printable_width_mm()
    assert "&A" in ws.oddHeader.center.text
    assert "&P" in ws.oddFooter.center.text
    # room to write by hand
    assert ws.row_dimensions[2].height >= 24


def test_the_vlan_cell_is_read_back_into_vlans_isids_and_tagging(tmp_path):
    path = tmp_path / "cabling.csv"
    path.write_text("Port ID,Old switch,Old port,VLAN -> I-SID\n"
                    'P1,sw,1/1,"110->10110 (t), 250->? (t), untagged->10120 (u)"\n'
                    "P2,sw,1/2,(nothing read)\n")
    one, two = CS.load(path).rows
    assert (one.port_vlans, one.port_isids, one.tagging) == ([110, 250], [10110, 10120],
                                                              "mixed")
    assert (two.port_vlans, two.tagging) == ([], "")


def test_the_workbook_opens_on_the_cabling_tab(tmp_path):
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS, reachable=True)
    a.ports = [PortState(port="1/1", oper_up=True, usage="IN USE")]
    assign_port_uids([a])
    path = tmp_path / "w.xlsx"
    write_excel([Table("Summary", ["A"]), build_cabling([a]), build_engineering([a])], path)
    assert load_workbook(path).active.title == "Cabling"


# --------------------------------------------------------------------------- #
# A workbook that lost the hidden stamp (F11)
#
# The decision "in a workbook of ours, only the Cabling tabs count" used to
# rest on the presence of the hidden `_migrator` sheet. That is the first
# thing a round trip through another spreadsheet program loses - a LibreOffice
# re-save, or somebody deleting an odd-looking hidden tab - and when it went,
# the guard went with it silently: the Verification tab, which repeats Port ID
# / Old switch / Old port / NEW switch / NEW port, was read as cabling rows.
# --verify-migration then reported 22 links for 11 and the window view doubled
# how far the re-patching had got.
# --------------------------------------------------------------------------- #

VERIFICATION_HEADERS = ["Result", "Port ID", "Old switch", "Old port",
                        "NEW switch", "NEW port", "Link", "Why"]


def _workbook_with_a_verification_tab(tmp_path, *, stamp: bool) -> Path:
    """One cabling link, written beside a Verification table of the same link."""
    cabling = Table("Cabling", HEADERS)
    cabling.add(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                        "Old port": "1/7", "NEW switch": "leaf-01",
                        "NEW port": "1/7", "Type": "single"}))
    verification = Table("Verification", VERIFICATION_HEADERS)
    verification.add(["PASS", "P0001", "gx-01", "1/7", "leaf-01", "1/7",
                      "up", "an expected MAC reappeared"])
    path = tmp_path / "sheets.xlsx"
    write_excel([cabling, verification], path)
    if not stamp:
        wb = load_workbook(path)
        del wb[STAMP_SHEET]             # what a LibreOffice re-save does
        wb.save(path)
    return path


def test_the_verification_tab_is_not_read_as_cabling_rows(tmp_path):
    path = _workbook_with_a_verification_tab(tmp_path, stamp=True)
    sheet = CS.load(path)
    assert sheet.sheets_read == ["Cabling"]
    assert len(sheet.rows) == 1


def test_the_verification_tab_is_still_excluded_without_the_stamp(tmp_path):
    """The regression this fix is for: one link must count once, whatever the
    workbook has been through. 'PASS 2 of 2' for one cable is a lie the
    engineer has no way to see."""
    path = _workbook_with_a_verification_tab(tmp_path, stamp=False)
    assert STAMP_SHEET not in load_workbook(path).sheetnames
    sheet = CS.load(path)
    assert sheet.sheets_read == ["Cabling"], (
        "the Verification tab says what it is in its own header ('Result'); "
        "that evidence survives a re-save and the hidden stamp does not")
    assert len(sheet.rows) == 1
    assert len(sheet.moved) == 1


def test_a_tab_named_verification_is_still_read_when_asked_for_by_name(tmp_path):
    """--sheet NAME is a human overruling the tool; exclusion is for the
    automatic sweep only."""
    path = _workbook_with_a_verification_tab(tmp_path, stamp=False)
    sheet = CS.load(path, sheet_name="Verification")
    assert [r.old_port for r in sheet.rows] == ["1/7"]


def test_a_repeated_link_is_counted_once_and_said_out_loud(tmp_path):
    """The backstop below the header check: whatever produces a second row for
    one old port - a copied tab, a hand-merged workbook - the installer still
    patches that cable once."""
    path = _csv(tmp_path, [
        _row(**{"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7"}),
        _row(**{"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7"}),
    ])
    sheet = CS.load(path)
    assert len(sheet.rows) == 1
    assert len(sheet.moved) == 1
    assert any("repeat a link" in p for p in sheet.problems), sheet.problems
    assert any("gx-01 1/7" in p for p in sheet.problems), sheet.problems


def test_two_rows_for_one_old_port_that_disagree_are_named_as_a_conflict(tmp_path):
    """Not the same thing as a duplicate at all: the sheet contains two
    different instructions for one cable, and only a human can say which."""
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7"}),
        _row(**{"Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-02", "NEW port": "1/9"}),
    ])
    sheet = CS.load(path)
    assert len(sheet.rows) == 1
    conflict = [p for p in sheet.problems if "disagree" in p]
    assert len(conflict) == 1, sheet.problems
    assert "leaf-01 1/7" in conflict[0]
    assert "leaf-02 1/9" in conflict[0]


def test_a_row_with_no_old_port_is_never_treated_as_a_duplicate(tmp_path):
    """Half-named rows are notes and spacers, not links: two of them are not
    two copies of one cable."""
    path = _csv(tmp_path, [
        _row(**{"Old switch": "gx-01", "Old port": "1/7"}),
        _row(**{"Old switch": "gx-01", "Notes": "spare module in the rack"}),
        _row(**{"Old switch": "gx-01", "Notes": "and another"}),
    ])
    sheet = CS.load(path)
    assert len(sheet.rows) == 3
    assert not any("repeat a link" in p for p in sheet.problems), sheet.problems


def test_one_port_id_on_two_links_is_named_and_renumbered(tmp_path):
    """The Port ID is the one identifying cell on a page people write into, so
    it gets fill-handled down the column. Nothing noticed: both links kept it,
    the next plan kept it, and the next printed sheet had it twice."""
    path = _csv(tmp_path, [
        _row(**{"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/7",
                "NEW switch": "leaf-01", "NEW port": "1/7"}),
        _row(**{"Port ID": "P0001", "Old switch": "gx-01", "Old port": "1/8",
                "NEW switch": "leaf-01", "NEW port": "1/8"}),
    ])
    sheet = CS.load(path)
    (problem,) = [p for p in sheet.problems if "name two different links" in p]
    assert "gx-01 1/7" in problem
    assert "gx-01 1/8" in problem
    assert [r.uid for r in sheet.rows] == ["P0001", ""], \
        "the first row keeps the ID; the second is numbered afresh"
    # and the next plan does not carry the clash
    assert uids_from_sheet(sheet.rows) == {("gx-01", "1/7"): "P0001"}


def test_a_repeated_port_id_does_not_move_an_engineering_row(tmp_path):
    """Keyed on the Port ID, both Engineering rows merged onto the first
    Cabling row - so one link got the other's NEW MLT ID and the other got
    none. The old switch and port are the link's identity and are on both
    tabs, so they are what the two are joined by."""
    headers = HEADERS
    cab = tmp_path / "cabling.csv"
    with cab.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerow(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                           "Old port": "1/7", "NEW switch": "leaf-01",
                           "NEW port": "1/7"}))
        w.writerow(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                           "Old port": "1/8", "NEW switch": "leaf-01",
                           "NEW port": "1/8"}))
    eng = tmp_path / "engineering.csv"
    with eng.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerow(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                           "Old port": "1/7", "NEW MLT ID": "401"}))
        w.writerow(_row(**{"Port ID": "P0001", "Old switch": "gx-01",
                           "Old port": "1/8", "NEW MLT ID": "402"}))
    sheet = CS.load(cab)
    assert {(r.old_port, r.new_mlt_id) for r in sheet.rows} == {("1/7", 401),
                                                               ("1/8", 402)}


def test_a_location_name_with_a_brace_still_writes_the_workbook(tmp_path):
    """The link formula embeds the source sheet's TITLE, which comes from a
    location group name the user chose (`--location-group 'NAME=...'`). Run
    through `str.format` to substitute the row number, a name holding a brace -
    'Frankfurt {neu}' - was read as a field of its own and raised
    `KeyError: 'neu'` while the workbook was being written, which loses the
    whole deliverable at the end of a collection run."""
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS, reachable=True)
    a.ports = [PortState(port="1/1", oper_up=True, lldp_neighbor="srv-a", usage="IN USE",
                         bindings=[VlanBinding(vlan=695, isid=2500695, tagging=UNTAGGED)])]
    assign_port_uids([a])
    cabling = build_cabling([a], title="Cabling Frankfurt {neu}")
    engineering = build_engineering([a], title="Engineering Frankfurt {neu}",
                                    cabling_title="Cabling Frankfurt {neu}")
    path = tmp_path / "sheets.xlsx"
    write_excel([cabling, engineering], path)          # used to raise KeyError
    ws = load_workbook(path)["Engineering Frankfurt {neu}"]
    formula = ws.cell(row=2, column=ENGINEERING_HEADERS.index("NEW switch") + 1).value
    assert formula.startswith("=IFERROR(")
    assert "{neu}" in formula, "the sheet name survives into the lookup"
    assert "{row}" not in formula, "and the row marker was substituted"
    assert "$A2" in formula


def test_too_many_target_switches_for_a_dropdown_leave_a_note(tmp_path):
    """Past 255 characters the dropdown silently does not appear. The code
    skipped the column and said nothing; the comment claimed it left a note."""
    a = SwitchAudit(name="old-01", host="old-01", platform=Platform.VOSS, reachable=True)
    a.ports = [PortState(port="1/1", oper_up=True, lldp_neighbor="srv-a", usage="IN USE",
                         bindings=[VlanBinding(vlan=695, isid=2500695, tagging=UNTAGGED)])]
    assign_port_uids([a])
    many = [f"leaf-{n:02d}-frankfurt-dc1" for n in range(20)]
    path = tmp_path / "many.xlsx"
    write_excel([build_cabling([a], new_switches=many)], path)
    ws = load_workbook(path)["Cabling"]
    prompts = [dv.prompt for dv in ws.data_validations.dataValidation if dv.prompt]
    assert any("type the name exactly" in p for p in prompts)
