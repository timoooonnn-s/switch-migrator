"""--status / menu `w`: which steps of this window the output folder holds.

Everything it reports is read from files the tool itself wrote, so the tests
produce them with the real CLI and then ask what the folder proves.
"""

import csv
import shutil
from pathlib import Path

from openpyxl import Workbook
from rich.console import Console

from switch_migrator import cli, window
from switch_migrator.report.excel import write_excel
from switch_migrator.report.tables import Table

FIXTURES = Path(__file__).parent / "fixtures"
CABLING = ["Port ID", "Old switch", "Old port", "NEW switch", "NEW port", "Done"]


def _table(title: str, headers: list[str], rows: list[list[str]]) -> Table:
    t = Table(title, headers)
    for row in rows:
        t.add(row)
    return t


def _config(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text("core_switch_patterns: ['core-*', 'dvr-*']\n"
                    "plan: {ports: 28, uplinks: 4}\n")
    return path


def _raw(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "old-01")
    return raw


def test_an_empty_folder_says_so_and_names_every_step(tmp_path: Path) -> None:
    state = window.read(tmp_path / "nothing-here")
    assert state.artefacts == []
    assert any("does not exist" in p for p in state.problems)
    assert len(window.next_steps(state)) == len(window.STEPS)


def test_a_plan_run_shows_up_as_the_plan_step(tmp_path: Path) -> None:
    """One real run, then the question: what does this folder prove?"""
    out = tmp_path / "out"
    cli.main(["-c", str(_config(tmp_path)), "--offline", str(_raw(tmp_path)),
              "-s", "old-01:voss", "--no-fabric", "--plan",
              "--new-switch", "leaf-a,leaf-b", "-o", str(out),
              "--save-snapshot", str(out / "snap.json")])
    state = window.read(out)
    assert window.COLLECT in state.steps_done          # the snapshot
    assert window.PLAN in state.steps_done
    assert window.VERIFY not in state.steps_done
    snap = state.of(window.COLLECT)[0]
    assert "old-01" in snap.detail
    what = [a.line for a in state.of(window.PLAN)]
    assert any("cabling sheet" in line for line in what)
    assert any("generated config per new switch" in line for line in what)
    assert any("leaf-a" in line for line in what)
    left = " ".join(window.next_steps(state))
    assert "--preflight" in left
    assert "verify" in left
    assert "collect" not in left                       # that one has run


def test_the_done_column_is_the_progress_of_the_night(tmp_path: Path) -> None:
    """The one number nobody can get from a prompt: how far the re-patching got."""
    out = tmp_path / "out"
    out.mkdir()
    rows = [["P0001", "old-01", "1/1", "leaf-a", "1/1", "yes"],
            ["P0002", "old-01", "1/2", "leaf-a", "1/2", ""],
            ["P0003", "old-01", "1/3", "", "", ""]]
    write_excel([_table("Cabling", CABLING, rows)],
                out / "migration-audit-20261129-010203.xlsx")
    sheet = next(a for a in window.read(out).of(window.PLAN)
                 if a.what == "cabling sheet")
    assert sheet.detail == "3 row(s), 2 planned, 1 ticked Done"
    # the stamp in the name is when the RUN was, not when the file was copied
    assert (sheet.when.year, sheet.when.hour, sheet.when.minute) == (2026, 1, 2)


def test_a_csv_export_reads_like_a_workbook(tmp_path: Path) -> None:
    """A --csv --no-excel run must not look like a window where nothing ran."""
    out = tmp_path / "out"
    folder = out / "csv-20261129-010203"
    folder.mkdir(parents=True)
    with (folder / "cabling.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CABLING)
        w.writerow(["P0001", "old-01", "1/1", "leaf-a", "1/1", "yes"])
    (folder / "verification.csv").write_text("Port ID\nP0001\n")
    state = window.read(out)
    assert window.PLAN in state.steps_done
    assert window.VERIFY in state.steps_done
    assert any("1 ticked Done" in a.detail for a in state.of(window.PLAN))


def test_the_tabs_of_a_workbook_say_which_checks_that_run_made(tmp_path: Path) -> None:
    """Preflight, config check and verification write no file of their own -
    they are tabs. The tab names are the tool's, so they are evidence."""
    out = tmp_path / "out"
    out.mkdir()
    write_excel([_table("Preflight", ["Switch"], [["leaf-a"]]),
                 _table("Config Check", ["Switch"], [["leaf-a"]]),
                 _table("Verification", ["Port ID"], [["P0001"]]),
                 _table("Changes Since Plan", ["Switch"], [["old-01"]])],
                out / "migration-audit-20261129-020304.xlsx")
    state = window.read(out)
    assert {window.PREFLIGHT, window.PASTE, window.VERIFY,
            window.WINDOW} <= state.steps_done
    assert window.next_steps(state) == [
        window._NEXT[window.COLLECT], window._NEXT[window.PLAN],
        window._NEXT[window.HANDOVER]]


def test_a_foreign_xlsx_in_the_folder_is_left_alone(tmp_path: Path) -> None:
    """Somebody's own spreadsheet has no stamp sheet: it is not this tool's
    output and must not be read as evidence of anything."""
    out = tmp_path / "out"
    out.mkdir()
    wb = Workbook()
    wb.active.title = "Verification"           # the name alone proves nothing
    wb.save(out / "notes.xlsx")
    assert window.read(out).artefacts == []


def test_the_status_run_touches_no_config_and_no_device(tmp_path: Path, capsys) -> None:
    """`switch-migrator status -o DIR` with no config.yaml anywhere still
    answers - it is asked exactly when something else is broken."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "handover-20261129-030405").mkdir()
    assert cli.main(["status", "-o", str(out)]) == 0
    printed = capsys.readouterr().err
    assert "handover bundle" in printed
    assert "collect the old switches" in printed


def test_the_renderer_lists_every_step_in_window_order(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    with (tmp_path / "x.txt").open("w") as fh:
        window.render(window.read(out), Console(width=200, file=fh))
    text = (tmp_path / "x.txt").read_text()
    assert [step for step in window.STEPS if step in text] == list(window.STEPS)
