"""What this output folder already holds, and what the window still needs.

A migration window is a sequence of steps (docs/MIGRATION-NIGHT.md) run hours
or days apart, often by whoever is awake: collect, plan, preflight, paste,
check, re-patch, verify, hand over. Every one of them writes into the output
folder, and at 03:00 the question nobody can answer from a prompt is the
simplest one - **which of them has already run here, and what is next?**

This answers it by reading what the tool itself wrote, and nothing else:

* a **snapshot** carries its own meta - when it was taken and of which switches;
* a **workbook** carries the hidden stamp sheet and, in its tab names, exactly
  which sections that run produced: a run with a Preflight tab preflighted, one
  with a Verification tab verified. The tab names are the tool's, not a guess;
* a **Cabling tab** says how many links are planned and how many are ticked
  **Done** - the one number that says how far the re-patching got;
* a **csv-<stamp>/** export says the same: its file names are the tab names
  slugified, so a `--csv --no-excel` run is read exactly like a workbook;
* **config/new/*.cfg** are the files somebody has to paste, one per new switch;
* a **mac-check** folder or report is the MAC-level check of that window.

It sends no command, needs no credentials and opens nothing but files already
on this disk, so it is safe to run while something else is in flight - which is
exactly when it is asked.

It reports what it finds, never what it concludes about work done elsewhere: a
step somebody did by hand, or whose output went to another folder, is invisible
here, and the summary says so rather than claiming the step is outstanding.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from rich.console import Console

from switch_migrator import cabling_sheet, snapshot
from switch_migrator.report.excel import STAMP_SHEET

# the steps of a window, in the order docs/MIGRATION-NIGHT.md runs them
COLLECT = "collect"
PLAN = "plan"
PREFLIGHT = "preflight"
PASTE = "paste"
WINDOW = "window"
VERIFY = "verify"
HANDOVER = "handover"
STEPS = (COLLECT, PLAN, PREFLIGHT, PASTE, WINDOW, VERIFY, HANDOVER)

# a workbook tab name -> the step whose output it is. Matched on the start of
# the tab name, because --split-by-location suffixes the site ('Cabling Munich').
_TAB_STEPS: tuple[tuple[str, str], ...] = (
    ("Cabling", PLAN),
    ("Engineering", PLAN),
    ("Plan", PLAN),
    ("Preflight", PREFLIGHT),
    ("Config Check", PASTE),
    ("Changes Since Plan", WINDOW),
    ("Health", WINDOW),
    ("Verification", VERIFY),
)

_STAMPED = re.compile(r"-(\d{8}-\d{6})$")


@dataclass(frozen=True)
class Artefact:
    """One file or folder the tool wrote, and what it proves."""
    step: str
    what: str
    path: Path
    when: datetime
    detail: str = ""

    @property
    def line(self) -> str:
        return f"{self.what} ({self.detail})" if self.detail else self.what


@dataclass
class WindowState:
    output_dir: Path
    artefacts: list[Artefact] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def steps_done(self) -> set[str]:
        return {a.step for a in self.artefacts}

    def of(self, step: str) -> list[Artefact]:
        return sorted((a for a in self.artefacts if a.step == step),
                      key=lambda a: a.when, reverse=True)

    @property
    def latest(self) -> Artefact | None:
        return max(self.artefacts, key=lambda a: a.when, default=None)


def _when(path: Path) -> datetime:
    """The stamp in the name where there is one - it is when the RUN was, which
    a copied file's mtime is not - else the mtime."""
    found = _STAMPED.search(path.stem)
    if found:
        try:
            return datetime.strptime(found.group(1), "%Y%m%d-%H%M%S")
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def _snapshots(out: Path, state: WindowState) -> None:
    for path in sorted(out.glob("*.json")):
        if path.name.startswith("manifest-"):
            continue
        try:
            audits, _fabric, meta = snapshot.load(path)
        except snapshot.SnapshotError:
            continue                      # some other .json: not ours to read
        names = ", ".join(sorted(a.name for a in audits))
        state.artefacts.append(Artefact(
            COLLECT, "snapshot of the old switches", path, _when(path),
            f"{len(audits)} switch(es): {names}" if names else str(meta.get("tool", ""))))


def _workbook_tabs(path: Path) -> list[str] | None:
    """The tab names of a workbook this tool wrote, or None for any other file."""
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception:  # broad on purpose: a workbook somebody has open, a .xlsx that is not one
        return None
    try:
        return list(wb.sheetnames) if STAMP_SHEET in wb.sheetnames else None
    finally:
        wb.close()


def _workbooks(out: Path, state: WindowState) -> None:
    for path in sorted(out.glob("*.xlsx")):
        if path.name.startswith("~$"):
            continue                      # Excel's lock file for an open workbook
        tabs = _workbook_tabs(path)
        if tabs is None:
            continue
        when = _when(path)
        for prefix, step in _TAB_STEPS:
            if not any(t.startswith(prefix) for t in tabs):
                continue
            state.artefacts.append(Artefact(step, f"'{prefix}' in the workbook",
                                            path, when))
        if any(t.startswith("Cabling") for t in tabs):
            _cabling_progress(path, when, state)


def _cabling_progress(path: Path, when: datetime, state: WindowState) -> None:
    """How far the re-patching got, from the sheet's own Done column."""
    try:
        sheet = cabling_sheet.load(path)
    except cabling_sheet.SheetError as exc:
        state.problems.append(f"{path.name}: {exc}")
        return
    planned = len(sheet.migrated)
    done = len([r for r in sheet.rows if r.done])
    detail = f"{len(sheet.rows)} row(s), {planned} planned"
    detail += f", {done} ticked Done" if sheet.tracks_done else ", none ticked Done yet"
    state.artefacts.append(Artefact(PLAN, "cabling sheet", path, when, detail))


def _slug(title: str) -> str:
    """The file name write_csv gives a table: 'Config Check' -> 'config_check'."""
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def _csv_exports(out: Path, state: WindowState) -> None:
    """A --csv run writes one file per tab, named after it: read as a workbook."""
    for folder in sorted(p for p in out.glob("csv-*") if p.is_dir()):
        names = [p.name for p in folder.glob("*.csv")]
        if not names:
            continue
        when = _when(folder)
        for prefix, step in _TAB_STEPS:
            if any(n.startswith(_slug(prefix)) for n in names):
                state.artefacts.append(Artefact(
                    step, f"'{prefix}' in the CSV export", folder, when))
        cabling = folder / "cabling.csv"
        if cabling.is_file():
            _cabling_progress(cabling, when, state)


def _configs(out: Path, state: WindowState) -> None:
    new = sorted((out / "config" / "new").glob("*.cfg"))
    if new:
        state.artefacts.append(Artefact(
            PLAN, "generated config per new switch", out / "config" / "new",
            max(_when(p) for p in new),
            f"{len(new)}: {', '.join(p.stem for p in new)}"))
    old = sorted((out / "config" / "old-1to1").glob("*.cfg"))
    if old:
        state.artefacts.append(Artefact(
            PLAN, "1:1 config extract per old switch (OLD port numbers)",
            out / "config" / "old-1to1", max(_when(p) for p in old),
            f"{len(old)}: {', '.join(p.stem for p in old)}"))
    blocks = out / "config" / "mlt-blocks.cfg"
    if blocks.is_file():
        # `--generate-mlt` writes it, and it used to be counted as a 'config
        # extract per old switch' by a glob over config/*.cfg
        state.artefacts.append(Artefact(
            PLAN, "MLT blocks generated from the cabling sheet", blocks,
            _when(blocks), ""))


def _documentation(out: Path, state: WindowState) -> None:
    """The AixBOMS reconciliation, which belongs to the plan: it is what said
    whether the plan was made on the end devices' real racks or on the old
    pair's name, and which ports the two sources disagree about."""
    for path in sorted(out.glob("aixboms-*.txt")):
        state.artefacts.append(Artefact(
            PLAN, "cabling documentation read and reconciled", path, _when(path),
            _doc_note(path)))


def _doc_note(path: Path) -> str:
    """The one line of the file that says whether anything disagrees."""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("Reconciliation:"):
                return line.removeprefix("Reconciliation:").strip()
    except OSError:
        pass
    return ""


def _mac_checks(out: Path, state: WindowState) -> None:
    for path in sorted(out.glob("mac-check-*.txt")):
        state.artefacts.append(Artefact(VERIFY, "MAC check report", path, _when(path)))
    for path in sorted(p for p in out.glob("mac-check-*") if p.is_dir()):
        rounds = len(list(path.glob("round-*")))
        state.artefacts.append(Artefact(
            VERIFY, "MAC snapshot of the new switches", path, _when(path),
            f"{rounds} watch round(s)" if rounds else "one read"))


def _bundles(out: Path, state: WindowState) -> None:
    for path in sorted(p for p in out.glob("handover-*") if p.is_dir()):
        state.artefacts.append(Artefact(HANDOVER, "handover bundle", path, _when(path)))
    for path in sorted(out.glob("manifest-*.json")):
        state.artefacts.append(Artefact(HANDOVER, "run manifest", path, _when(path)))


_READERS = (_snapshots, _workbooks, _csv_exports, _configs, _documentation,
            _mac_checks, _bundles)


def read(output_dir: Path) -> WindowState:
    """Everything this output folder proves about the window. Reads files only."""
    state = WindowState(output_dir)
    if not output_dir.is_dir():
        state.problems.append(f"{output_dir} does not exist - nothing has been "
                              f"written here yet")
        return state
    for reader in _READERS:
        reader(output_dir, state)
    return state


# what to do next when a step has left nothing behind here, in window order
_NEXT = {
    COLLECT: "collect the old switches: `switch-migrator collect -i switches.yaml` "
             "(menu 2, then 8 to save the snapshot)",
    PLAN: "plan the new ports and write the sheets and configs: "
          "`switch-migrator plan --new-switch A,B` (menu 5)",
    PREFLIGHT: "check each generated config against the switch it is for: "
               "`switch-migrator --preflight` (menu k)",
    PASTE: "after pasting, check every statement took: "
           "`switch-migrator --check-config` (menu k)",
    WINDOW: "as the window opens: `--changes-since SNAPSHOT` and `--health-check` "
            "(menu d and h)",
    VERIFY: "after the re-patch: `switch-migrator verify cabling.xlsx "
            "--verify-watch` (menu v)",
    HANDOVER: "bundle it for the change record: `--handover` (menu b)",
}


def next_steps(state: WindowState) -> list[str]:
    """The steps this folder has nothing from, in window order. Advice, not a
    verdict: a step run by hand or into another folder leaves nothing here."""
    done = state.steps_done
    return [_NEXT[step] for step in STEPS if step not in done]


def render(state: WindowState, console: Console) -> None:
    """One line per step of the window, newest first within a step, then what
    is left. Used by `--status` and by the menu's `w`."""
    console.print(f"[bold]Window in {state.output_dir}[/bold]", soft_wrap=True)
    for step in STEPS:
        found = state.of(step)
        if not found:
            console.print(f"  [dim]{step:<10} -[/dim]")
            continue
        head = found[0]
        console.print(f"  [bold green]{step:<10}[/bold green] "
                      f"{head.when:%Y-%m-%d %H:%M}  {head.line}", soft_wrap=True)
        for more in found[1:]:
            console.print(f"  {'':<10} [dim]{more.when:%Y-%m-%d %H:%M}  "
                          f"{more.line}[/dim]", soft_wrap=True)
    for problem in state.problems:
        console.print(f"  [yellow]! {problem}[/yellow]", soft_wrap=True)
    left = next_steps(state)
    if not left:
        console.print("\n[bold green]Every step has written something here."
                      "[/bold green]")
        return
    console.print(f"\n[bold]Nothing here from {len(left)} step(s)[/bold] "
                  f"[dim](a step run by hand, or into another folder, leaves "
                  f"nothing here):[/dim]")
    for line in left:
        console.print(f"  - {line}", soft_wrap=True)
