"""The AixBOMS export: what the cabling documentation says is on each port.

AixBOMS is the company's cabling documentation. It has no API (D5), so the
only way in is the export a person clicks: one CSV or XLSX of one switch or one
rack. This module reads it and answers three questions the switches cannot:

1. **which rack the far end of each link sits in** - `Link.location`, which the
   allocator balances whole locality groups on (D26). Until this importer
   existed that field was filled from the OLD vIST pair, which is right only
   while the new leaves go where the old ones were;
2. **which rack the old switch itself sits in** - the sheet's `Rack (old)`
   column, which says "no switch knows which rack it is in" because none does;
3. **what the documentation thinks is plugged in**, which is compared against
   what the switch says - in BOTH directions, because either source can be the
   one that is missing a port (`reconcile`).

### The export is hierarchical, not a list of links

This was the surprise of the first real export (D36). It is not one row per
link. The same link appears **six** times:

* three times because the export repeats the whole tree from each level - once
  with `Id` = the chassis and the port in `Von Kind2 Id`, once with `Id` = the
  slot and the port in `Von Kind Id`, once with `Id` = the port itself;
* twice within each of those because a fibre link is two strands, one row for
  RX and one for TX (R15: yes, one row per strand).

And 74 of the 170 rows in the first export are not links at all: they are the
containment tree (chassis contains slot contains port), which arrives in the
same shape as a link.

So the first job is not classification, it is **dedupe**. Everything here is
built on one rule: the identity of a link is (our port, the far-end device, the
patch cables) - the strand is not part of it.

### Values are classified by shape, not by column

D5's rule, and the export confirms it: the same kind of value turns up in
different columns from row to row. `End Id` is a hostname on one row and a port
object on the next; the far end's rack is in `End Elternidentität` when the end
is a device and in `End Elternidentität3` when the end is a port inside a slot
inside a chassis. So nothing here reads "column N means rack". Values are
classified (`_classify`), and the meaning is taken from the shape.

The shapes are read off ONE export, which is the honest state of this module:
anything that does not classify goes on `DocImport.unplaced` with the reason
and the whole row, and is never dropped (D5 step 6). A second export from a
different part of the estate may well widen them, and the unplaced list is how
that announces itself instead of silently losing a link.

### What it cannot do yet, and says so rather than guessing

* **A channelised port has no known spelling.** `s<NN>x<PP>` carries a slot and
  a port, so `2/1/1` - a breakout port on a VSP - cannot be written in it. Such
  a port reconciles as SWITCH ONLY, which is visible on the sheet and in the
  run, rather than being quietly matched to `2/1`.
* **No real .xlsx export exists.** `_xlsx_rows` is the same column logic over
  openpyxl and is tested against a workbook this suite writes, not against
  AixBOMS. The CSV is the evidence.
* **Nothing is written back, and nothing will be.** D5's "AixBOMS changes"
  list was cancelled by R17's answer (D38): the Cabling tab already is that
  list, and the DC techs who maintain AixBOMS own that tool and have their own
  rules for editing a record. The patch cable numbers are read and reported;
  whether they belong on the Cabling tab is idea I1 in docs/IDEAS.md.
* **The rack shape is read off one export** (R24). Which component of
  `<room>.<rack>[.<sub>]` a technician actually walks to decides whether a
  locality group is one rack or five. `_RACK` keys on the first two and drops
  the third; if that is wrong, D26 groups confidently wrong rather than merely
  incompletely.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from switch_migrator import usage
from switch_migrator.models import PortState, SwitchAudit

# ---------------------------------------------------------------------------
# the shapes
# ---------------------------------------------------------------------------

# An AixBOMS id for something INSIDE a chassis never has a dot: 'vsp-8404s01'
# is a slot, 'vsp-8404s01x10' is a port, and 'vsp-8404.hostname' is the chassis
# itself. That one rule keeps a hostname out of the port patterns, which would
# otherwise claim anything ending in 'x<digits>'.
_PORT = re.compile(r"^(?P<stem>.*?)s(?P<slot>\d{1,2})x(?P<port>\d{1,3})$", re.IGNORECASE)
# a device with no slot layer: 'zx-31-x40-01x08'. The [^x] stops 'xx12' from
# being read as port 12 of a stem ending in 'x'.
_PORT_NO_SLOT = re.compile(r"^(?P<stem>.*[^x])x(?P<port>\d{1,3})$", re.IGNORECASE)
_SLOT = re.compile(r"^(?P<stem>.*?)s(?P<slot>\d{1,2})$", re.IGNORECASE)
# A place in the DC, which the company names the same way everywhere
# (answered 2026-12-03, R24): '<building><floor+room>.<rack>[.<rack unit>]' -
# 'zx-31.ua12' is rack ua12 in room 31 of building zx, and 'zx-31.ua12.r1' adds
# a height inside that rack.
#
# The RACK is the middle part, and that is what a technician walks to, so it is
# what `place` keys on; the unit is dropped, because two devices at different
# heights of one rack are one walk. The room is NOT the unit of locality: it
# can be 200 m2 or more.
#
# The rack part is two letters and up to three digits. Both letters are matched
# loosely on purpose: in the one export seen so far every rack began 'u' and
# the second letter varied (ua, ue, uf, uh, ul), but which of the two encodes
# the ROW is not yet confirmed - so a site whose racks read 'aa12' or 'ba12'
# must not be silently reclassified as a hostname and lose its location. Two
# letters plus digits is still discriminating: no label of a real hostname
# ('engineering', 'productive', 'domain') looks like it.
_RACK = re.compile(r"^(?P<room>[^.\s]+)\.(?P<rack>[a-z]{1,2}\d{1,3})"
                   r"(?:\.(?P<unit>[^.\s]+))?$", re.IGNORECASE)

PORT = "port"
SLOT = "slot"
RACK = "rack"
HOST = "host"
NAME = "name"          # a dotless word that is no port, slot or rack
EMPTY = "empty"

# the two strand labels of a fibre link, stripped to find the link under them
_STRANDS = ("RX", "TX")


@dataclass(frozen=True)
class Shape:
    """One export value, classified."""
    kind: str
    value: str
    stem: str = ""                  # PORT/SLOT: the object it sits in
    slot: int | None = None
    port: int | None = None
    # RACK: '<building><floor+room>.<rack>', the rack unit dropped - the rack is
    # what a technician walks to, so it is the unit of locality (R24)
    place: str = ""


# the shapes an id inside a chassis can have, most specific first
_INSIDE: tuple[tuple[re.Pattern[str], str], ...] = (
    (_PORT, PORT), (_PORT_NO_SLOT, PORT), (_SLOT, SLOT))


def _classify(value: str) -> Shape:
    """What kind of thing this export value is, by its shape alone."""
    value = value.strip()
    if not value:
        return Shape(EMPTY, "")
    if "." in value:
        rack = _RACK.match(value)
        if rack is None:
            return Shape(HOST, value)
        # the rack UNIT is dropped from `place` on purpose: the same rack
        # arrives as 'zx-31.ul06.r1' on one row and 'zx-31.ul12' on another,
        # a locality group has to be able to compare the two, and a height
        # inside a rack is not a second walk
        return Shape(RACK, value,
                     place=f"{rack['room']}.{rack['rack']}".lower())
    for pattern, kind in _INSIDE:
        found = pattern.match(value)
        if found is None:
            continue
        groups = found.groupdict()
        return Shape(kind, value, found["stem"],
                     int(groups["slot"]) if groups.get("slot") else None,
                     int(groups["port"]) if groups.get("port") else None)
    return Shape(NAME, value)


def chassis_of(value: str) -> str:
    """The chassis an id belongs to, as a comparable name.

    'vsp-8404s01x10' -> 'vsp-8404', 'vsp-8404.hostname' -> 'vsp-8404',
    'nas1008-ea-03.engineering.domain' -> 'nas1008-ea-03'. Short enough to
    compare with an inventory name, which is the switch's hostname without the
    domain.
    """
    shape = _classify(value)
    if shape.kind in (PORT, SLOT):
        return shape.stem.lower()
    return value.split(".", 1)[0].strip().lower()


def port_name(shape: Shape) -> str:
    """'1/10' from a classified port id. A device with no slot layer counts as
    slot 1, which is what a standalone switch calls its only slot."""
    if shape.kind != PORT or shape.port is None:
        return ""
    return f"{shape.slot if shape.slot is not None else 1}/{shape.port}"


def _strand(end_port: str) -> str:
    """The far-end port label with the strand stripped off, so the two rows of
    one fibre link collapse into one.

    'TX3b'/'RX3b' -> '3b', 'e3aTX'/'e3aRX' -> 'e3a', 'TX'/'RX' -> ''. The
    label itself is kept on the link as text: the first export spells it six
    different ways ('TX3b', 'RX11b', 'CU15', 'e3aRX', 'SLOT', '09'), so it is
    not a port number and must not be parsed into one.
    """
    text = end_port.strip()
    for strand in _STRANDS:
        if text.upper().startswith(strand):
            return text[len(strand):]
        if text.upper().endswith(strand):
            return text[:-len(strand)]
    return text


# ---------------------------------------------------------------------------
# the columns
# ---------------------------------------------------------------------------

def _key(header: str) -> str:
    """A column name reduced to something that survives the trip through
    Excel, a Windows code page and whoever typed the header.

    'End Elternidentität' and 'End Elternidentitaet' and 'END ELTERNIDENTITAT'
    all land on 'endelternidentitat'.
    """
    folded = unicodedata.normalize("NFKD", header).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", folded.lower())


# The export's own column names. Several spellings per field because the German
# header is the one thing in this file guaranteed to arrive mangled.
_FIELDS: dict[str, tuple[str, ...]] = {
    "id": ("id",),
    "kind1": ("vonkindid",),
    "kind2": ("vonkind2id",),
    "kind3": ("vonkind3id",),
    "von_port": ("vonport",),
    "von_cable": ("vonportpatchkabel", "vonpatchkabel"),
    "end_cable": ("endportpatchkabel", "endpatchkabel"),
    "end_port": ("endport",),
    "end_id": ("endid",),
    # 'ä' survives as 'a' when the accent is stripped and as 'ae' when whoever
    # exported it transliterated instead - both spellings arrive in the wild
    "parent1": ("endelternidentitat", "endelternidentitaet",
                "endelternidentitat1", "endelternidentitaet1"),
    "parent2": ("endelternidentitat2", "endelternidentitaet2"),
    "parent3": ("endelternidentitat3", "endelternidentitaet3"),
}
# without these the file is not an AixBOMS link export and nothing can be read
_REQUIRED = ("id", "von_port", "end_id")

# our side, shallowest to deepest: the export repeats the tree from each level,
# so the deepest non-empty one is the object the row is really about
_VON = ("id", "kind1", "kind2", "kind3")
_PARENTS = ("end_id", "parent1", "parent2", "parent3")


class AixbomsError(Exception):
    """The file is not an AixBOMS export, or cannot be read at all."""


# ---------------------------------------------------------------------------
# what comes out
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DocLink:
    """One documented link, with the strands and the repeated levels collapsed."""
    chassis: str                    # our side's chassis, comparable: 'vsp-8404'
    chassis_id: str                 # as the export spells it: 'vsp-8404.hostname'
    our_port: str                   # '1/10'; '' for a chassis-level link (DSUB)
    our_id: str                     # 'vsp-8404s01x10'
    end_device: str                 # 'nas1008-ea-03.engineering.domain'
    end_port_text: str              # the label as written: 'TX3b', 'CU15', '09'
    end_port: str                   # '1/23' when the far end is a port object
    # 'zx-31.uf10' - the RACK the far end is in, which is what a technician
    # walks to and so what a locality group is (R24). Not the room: one room
    # can be 200 m2.
    location: str
    location_raw: str               # as written, rack unit and all: 'zx-31.ul06.r1'
    medium: str                     # 'fibre' for an RX/TX pair, else 'DSUB'...
    our_cable: str                  # patch cable number, our side
    end_cable: str                  # patch cable number, far side
    rows: tuple[int, ...] = ()      # the export rows that collapsed into this

    @property
    def key(self) -> tuple[str, str]:
        """The plan's port key, for a switch named like the export's chassis."""
        return (self.chassis, self.our_port)


@dataclass(frozen=True)
class UnplacedRow:
    """A row the importer could not turn into a link. Never dropped (D5)."""
    row: int                        # 1-based data row, as a person counts them
    reason: str
    values: Mapping[str, str]

    def render(self) -> str:
        shown = ", ".join(f"{k}={v!r}" for k, v in self.values.items() if v)
        return f"row {self.row}: {self.reason} ({shown})"


@dataclass
class DocImport:
    """One export, read."""
    source: str = ""
    links: list[DocLink] = field(default_factory=list)
    # real links with no port of ours on them: the console cable (DSUB) and the
    # OOB management cable. Kept because they are genuinely useful on the
    # night, held apart because they must never be reconciled against a
    # switch port.
    other: list[DocLink] = field(default_factory=list)
    unplaced: list[UnplacedRow] = field(default_factory=list)
    # chassis -> its own rack position, from the containment rows
    racks: dict[str, str] = field(default_factory=dict)
    containment: int = 0            # hierarchy rows recognised and skipped
    rows: int = 0                   # data rows read
    problems: list[str] = field(default_factory=list)

    @property
    def switches(self) -> list[str]:
        return sorted({link.chassis for link in self.links})

    def links_of(self, switch: str) -> list[DocLink]:
        """Every documented port link of a switch, matched by hostname."""
        want = chassis_of(switch)
        return [link for link in self.links if link.chassis == want]

    def locations(self, switches: Iterable[str] = ()) -> dict[tuple[str, str], str]:
        """(switch, port) -> the far end's rack position, for `Link.location`.

        Keyed by the name the RUN uses, not the chassis id: the plan's keys are
        the inventory's spelling, and `Link.key` compares them exactly. An
        export naming `VSP-8404.hostname` against an inventory saying
        `vsp-8404` would otherwise place nothing at all and say nothing about
        it. Pass the run's switch names; without them the chassis name is used.

        Only links whose far end has a rack-shaped position: a link with no
        location must leave the field alone so the allocator falls back to the
        old vIST pair rather than grouping everything under ''.
        """
        names = {chassis_of(s): s for s in switches}
        return {(names.get(link.chassis, link.chassis), link.our_port): link.location
                for link in self.links if link.location}

    def rack_of(self, switch: str) -> str:
        """Which rack the switch itself is in, '' when the export does not say."""
        return self.racks.get(chassis_of(switch), "")


def merge(imports: Sequence[DocImport]) -> DocImport:
    """Several exports as one. A link documented twice is kept once; the same
    port documented with two different far ends is a problem, not a merge."""
    out = DocImport(source=", ".join(i.source for i in imports if i.source))
    seen: dict[tuple[str, str], DocLink] = {}
    others: dict[tuple[str, str, str], DocLink] = {}
    for imp in imports:
        out.unplaced += imp.unplaced
        for link in imp.other:
            others.setdefault((link.chassis, link.medium, link.end_device), link)
        out.problems += imp.problems
        out.containment += imp.containment
        out.rows += imp.rows
        for chassis, rack in imp.racks.items():
            if out.racks.setdefault(chassis, rack) != rack:
                out.problems.append(
                    f"the exports disagree on which rack {chassis} is in: "
                    f"{out.racks[chassis]} and {rack}")
        for link in imp.links:
            first = seen.get(link.key)
            if first is None:
                seen[link.key] = link
                out.links.append(link)
            elif (first.end_device, first.our_cable) != (link.end_device, link.our_cable):
                out.problems.append(
                    f"{link.chassis} {link.our_port} is documented twice with "
                    f"different ends: {first.end_device} (cable "
                    f"{first.our_cable or '-'}) and {link.end_device} (cable "
                    f"{link.our_cable or '-'})")
    out.other = sorted(others.values(), key=lambda link: (link.chassis, link.medium))
    return out


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def read_export(path: Path, switches: Iterable[str] = ()) -> DocImport:
    """One export file (.csv or .xlsx) as a `DocImport`.

    `switches` is the run's old switches, used only to say so when the export
    documents a chassis this run does not touch - the file is still read.
    """
    rows = _rows(path)
    if not rows:
        raise AixbomsError(f"{path}: no rows")
    index = _header(rows[0], path)
    imp = DocImport(source=path.name)
    for number, raw in enumerate(rows[1:], start=1):
        _row(imp, number, {name: _cell(raw, pos) for name, pos in index.items()})
    _finish(imp, switches)
    return imp


def read_exports(paths: Iterable[Path], switches: Iterable[str] = ()) -> DocImport:
    """Every export in `paths`; a directory contributes its .csv and .xlsx."""
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files += sorted(p for p in path.iterdir()
                            if p.suffix.lower() in (".csv", ".xlsx"))
        else:
            files.append(path)
    if not files:
        raise AixbomsError("no AixBOMS export files found")
    return merge([read_export(f, switches) for f in files])


def _rows(path: Path) -> list[list[str]]:
    if path.suffix.lower() == ".xlsx":
        return _xlsx_rows(path)
    text = _text(path)
    return [list(row) for row in csv.reader(text.splitlines()) if any(c.strip() for c in row)]


def _text(path: Path) -> str:
    """The file as text. An export that went through Excel on a German Windows
    is cp1252, not UTF-8, and the only column with a non-ASCII character in it
    is the one holding the rack."""
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AixbomsError(f"{path}: not UTF-8 and not cp1252")


def _xlsx_rows(path: Path) -> list[list[str]]:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book[book.sheetnames[0]]
        out = []
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if c is None else str(c).strip() for c in row]
            if any(cells):
                out.append(cells)
        return out
    finally:
        book.close()


def _header(row: Sequence[str], path: Path) -> dict[str, int]:
    """Where each field we need sits in this file's header."""
    seen = {_key(h): i for i, h in enumerate(row) if h.strip()}
    index: dict[str, int] = {}
    for name, spellings in _FIELDS.items():
        for spelling in spellings:
            if spelling in seen:
                index[name] = seen[spelling]
                break
    missing = [n for n in _REQUIRED if n not in index]
    if missing:
        wanted = ", ".join(_FIELDS[n][0] for n in missing)
        raise AixbomsError(
            f"{path}: this does not look like an AixBOMS link export - no "
            f"column for {wanted} in header {list(row)!r}")
    return index


def _cell(row: Sequence[str], position: int) -> str:
    return row[position].strip() if position < len(row) else ""


@dataclass(frozen=True)
class _Row:
    """One data row, with our side already resolved.

    The export repeats the whole tree from each level, so which column holds
    the object a row is about changes from row to row - `ours` is the deepest
    non-empty one, and everything downstream reads that instead of a column.
    """
    number: int
    cell: Mapping[str, str]
    chassis: str                    # comparable: 'vsp-8404'
    our_id: str                     # the deepest Von value: 'vsp-8404s01x10'
    ours: Shape

    @property
    def cables(self) -> tuple[str, str]:
        return (self.cell.get("von_cable", ""), self.cell.get("end_cable", ""))

    def unplaced(self, reason: str) -> UnplacedRow:
        return UnplacedRow(self.number, reason, self.cell)


def _row(imp: DocImport, number: int, cell: Mapping[str, str]) -> None:
    """One data row: a link, a piece of the containment tree, or unplaced."""
    imp.rows += 1
    chain = [cell.get(name, "") for name in _VON if cell.get(name, "")]
    if not chain:
        imp.unplaced.append(UnplacedRow(number, "no id on our side of the row", cell))
        return
    row = _Row(number, cell, chassis_of(chain[0]), chain[-1], _classify(chain[-1]))
    end_id = cell.get("end_id", "")

    # the containment tree: the row says our chassis holds this slot or port.
    # Recognised by the END being inside US, not by the word 'SLOT' in a
    # column - that is a label, and labels get renamed.
    if (not any(row.cables) and chassis_of(end_id) == row.chassis
            and end_id != row.our_id):
        imp.containment += 1
        _learn_rack(imp, row)
        return

    if row.ours.kind == PORT:
        _link(imp, row)
        return
    if row.ours.kind in (HOST, NAME) and any(row.cables):
        # a chassis-level cable: the console (DSUB) and the OOB management
        # port. Real links, but not on a port that migrates.
        _link(imp, row, other=True)
        return
    imp.unplaced.append(row.unplaced(
        f"our side of the row is a {row.ours.kind}, not a port, and the row "
        f"has no patch cable either"))


def _learn_rack(imp: DocImport, row: _Row) -> None:
    """A containment row names our own chassis's rack in its parent chain -
    the one thing no switch can be asked (the sheet's `Rack (old)`)."""
    for name in _PARENTS:
        shape = _classify(row.cell.get(name, ""))
        if shape.kind == RACK:
            imp.racks.setdefault(row.chassis, shape.place)
            return


def _link(imp: DocImport, row: _Row, other: bool = False) -> None:
    device, end_port, place, place_raw = _end(row.cell)
    if not device:
        imp.unplaced.append(row.unplaced(
            "nothing on the far side of the row names a device"))
        return
    von_port = row.cell.get("von_port", "")
    link = DocLink(
        chassis=row.chassis,
        chassis_id=row.cell.get("id", ""),
        # a chassis-level cable has no port of ours, and must not borrow one
        our_port="" if other else port_name(row.ours),
        our_id=row.our_id,
        end_device=device,
        end_port_text=row.cell.get("end_port", ""),
        end_port=end_port,
        location=place,
        location_raw=place_raw,
        medium="fibre" if von_port.upper() in _STRANDS else von_port,
        our_cable=row.cables[0],
        end_cable=row.cables[1],
        rows=(row.number,))
    (imp.other if other else imp.links).append(link)


def _end(cell: Mapping[str, str]) -> tuple[str, str, str, str]:
    """The far end, read by shape: device, its port, its rack, the rack as written.

    The chain is `End Id` and up to three parents, deepest first. Where the end
    is a device the chain is [host, rack]; where it is a port inside a slot
    inside a chassis it is [port, slot, host, rack]. So neither the device nor
    the rack has a column of its own - each is the first value of its shape.
    """
    chain = [_classify(cell.get(name, "")) for name in _PARENTS]
    chain = [s for s in chain if s.kind != EMPTY]
    device = ""
    place = place_raw = ""
    for shape in chain:
        if not device and shape.kind == HOST:
            device = shape.value
        if not place and shape.kind == RACK:
            place, place_raw = shape.place, shape.value
    if not device:
        # no hostname anywhere in the chain: fall back to the stem of the
        # deepest port or slot ('zx-31-x40-01' from 'zx-31-x40-01x08'), else
        # the first thing that is not a rack
        for shape in chain:
            if shape.kind in (PORT, SLOT) and shape.stem:
                device = shape.stem
                break
        else:
            for shape in chain:
                if shape.kind != RACK:
                    device = shape.value
                    break
    end = chain[0] if chain else Shape(EMPTY, "")
    return device, port_name(end), place, place_raw


def _finish(imp: DocImport, switches: Iterable[str]) -> None:
    """Collapse the repeated levels and the two strands, then check the result."""
    merged: dict[tuple[str, ...], DocLink] = {}
    for link in [*imp.links, *imp.other]:
        key = (link.chassis, link.our_port, link.end_device,
               _strand(link.end_port_text), link.our_cable, link.end_cable)
        first = merged.get(key)
        if first is None:
            merged[key] = link
        else:
            merged[key] = replace_rows(first, first.rows + link.rows)
    imp.links = sorted((link for link in merged.values() if link.our_port),
                       key=lambda link: (link.chassis, _port_sort(link.our_port)))
    imp.other = sorted((link for link in merged.values() if not link.our_port),
                       key=lambda link: (link.chassis, link.medium))

    for link in imp.links:
        if not link.location:
            imp.problems.append(
                f"{link.chassis} {link.our_port} -> {link.end_device}: nothing "
                f"in the far end's parents is a rack position, so this link "
                f"cannot help place the new pairs")
    by_port: dict[tuple[str, str], DocLink] = {}
    for link in imp.links:
        clash = by_port.setdefault(link.key, link)
        if clash is not link:
            imp.problems.append(
                f"{link.chassis} {link.our_port} has two documented links: "
                f"{clash.end_device} ({clash.end_port_text or '-'}) and "
                f"{link.end_device} ({link.end_port_text or '-'}) - a port has "
                f"one cable, so one of the two is stale")
    known = {chassis_of(s) for s in switches}
    if known:
        for chassis in sorted({link.chassis for link in imp.links} - known):
            imp.problems.append(
                f"the export documents {chassis}, which is not one of this "
                f"run's switches - its links are read but place nothing")


def replace_rows(link: DocLink, rows: tuple[int, ...]) -> DocLink:
    """`link` with its row list replaced (DocLink is frozen)."""
    return DocLink(**{**vars(link), "rows": rows})


def _port_sort(port: str) -> tuple[int, ...]:
    return tuple(int(p) if p.isdigit() else 0 for p in port.split("/"))


# ---------------------------------------------------------------------------
# reconciliation, in both directions
# ---------------------------------------------------------------------------

AGREE = "AGREE"
DOC_ONLY = "DOC ONLY"
SWITCH_ONLY = "SWITCH ONLY"
CONFLICT = "CONFLICT"

# the statuses a person has to do something about, worst first
ACTIONABLE = (CONFLICT, SWITCH_ONLY, DOC_ONLY)


@dataclass(frozen=True)
class Finding:
    """One port, as both sources describe it."""
    switch: str
    port: str
    status: str
    doc_device: str = ""
    switch_device: str = ""
    detail: str = ""
    link: DocLink | None = None

    def render(self) -> str:
        return f"{self.switch} {self.port}: {self.status} - {self.detail}"


def reconcile(imp: DocImport, audits: Sequence[SwitchAudit]) -> list[Finding]:
    """Every port either source says has something on it.

    Both directions, because either source can be the one that is short. On the
    first switch that had both, AixBOMS was missing 6 of the 18 ports the
    switch itself showed as LACP members, and had 4 the switch did not present
    as servers - so a one-way check would have missed either six real servers or
    four real cables, depending on which way it ran. The rule the field
    engineer gave: whichever source lists more has the right to be checked.

    A CONFLICT is only raised where both sources name a HOST: the switch's LLDP
    sysname against the documentation's device. A port's configured name is a
    free-text label the DC writes ('Qielz_lli7484-yx-92_Mfiht'), not a
    hostname, so comparing it to a documented hostname would mark every port a
    conflict and bury the real ones. It is printed in the detail instead, for a
    person to judge.
    """
    out: list[Finding] = []
    for audit in sorted(audits, key=lambda a: a.name):
        if not audit.reachable:
            continue
        documented = {link.our_port: link for link in imp.links_of(audit.name)}
        if not documented:
            # the export says nothing at all about this switch - one export is
            # of one switch or one rack, and a switch that is not in it has not
            # had every one of its ports undocumented, it has not been exported.
            # `undocumented` names those switches once, instead of per port.
            continue
        live = {p.port: p for p in audit.ports if usage.is_connected(p)}
        for port in sorted(set(documented) | set(live), key=_port_sort):
            out.append(_finding(audit.name, port, documented.get(port), live.get(port)))
    return out


def undocumented(imp: DocImport, audits: Sequence[SwitchAudit]) -> list[str]:
    """The run's switches the export says nothing about.

    Reported once per switch rather than once per port: an export covers one
    switch or one rack, so a switch that is not in it is not a switch with 50
    undocumented cables - it is a switch nobody exported. Treating it as the
    former would drown the ports that really are missing.
    """
    return sorted(a.name for a in audits
                  if a.reachable and not imp.links_of(a.name))


def _finding(switch: str, port: str, link: DocLink | None,
             state: PortState | None) -> Finding:
    doc_device = link.end_device if link else ""
    seen = _switch_device(state) if state else ""
    if link is None:
        return Finding(switch, port, SWITCH_ONLY, "", seen,
                       f"the switch has a device on this port ({seen or 'nothing named'}) "
                       f"that AixBOMS does not document - check it is not missed",
                       None)
    if state is None:
        return Finding(switch, port, DOC_ONLY, doc_device, "",
                       f"AixBOMS documents {doc_device} "
                       f"({link.end_port_text or 'no port'}, cable "
                       f"{link.our_cable or '-'}) but the switch shows nothing on "
                       f"the port - verify at the rack", link)
    lldp = state.lldp_neighbor.strip()
    if lldp and not _same_host(lldp, doc_device):
        return Finding(switch, port, CONFLICT, doc_device, lldp,
                       f"AixBOMS says {doc_device}, LLDP says {lldp}"
                       + (f" (port name {state.name!r})" if state.name else ""), link)
    detail = f"both say {doc_device}" if lldp else f"AixBOMS says {doc_device}"
    if not lldp:
        detail += (f"; the switch named nothing (port name {state.name!r})"
                   if state.name else "; the switch named nothing")
    return Finding(switch, port, AGREE, doc_device, lldp or state.name, detail, link)


def _switch_device(state: PortState) -> str:
    return (state.lldp_neighbor or state.lldp_neighbor_ip or state.name).strip()


def _same_host(a: str, b: str) -> bool:
    """Two names for the same host. The first label only: one source carries
    the domain and the other does not, far more often than not."""
    return a.split(".", 1)[0].strip().lower() == b.split(".", 1)[0].strip().lower()


def counts(findings: Iterable[Finding]) -> dict[str, int]:
    out = dict.fromkeys((AGREE, *ACTIONABLE), 0)
    for f in findings:
        out[f.status] = out.get(f.status, 0) + 1
    return out


@dataclass(frozen=True)
class Doc:
    """What the documentation says, in the shape the sheets want it.

    A plain lookup rather than the `DocImport` itself, so the sheet builders
    need to know nothing about AixBOMS - and so a run without `--aixboms`
    passes None and every cell falls back to what it printed before.
    """
    devices: Mapping[tuple[str, str], str]   # (switch, port) -> documented device
    status: Mapping[tuple[str, str], str]    # (switch, port) -> the AixBOMS cell
    racks: Mapping[str, str]                 # chassis -> its own rack position

    def rack_of(self, switch: str) -> str:
        return self.racks.get(chassis_of(switch), "")


def sheet_facts(imp: DocImport, findings: Sequence[Finding]) -> Doc:
    """The import as the Cabling and Engineering tabs read it.

    The status cell carries the detail, not just the word: an engineer reading
    'CONFLICT' needs both names in front of them, and the Engineering tab is
    the one place D6 puts the reconciliation.
    """
    # both lookups are keyed off the findings, not off the export, because a
    # finding carries the switch name the RUN uses - the same name the sheet
    # rows are built from. Keying on the chassis id instead would quietly match
    # nothing whenever the inventory and the export disagree about case or
    # domain, which is the kind of silence D36 was about.
    return Doc(
        devices={(f.switch, f.port): f.link.end_device for f in findings
                 if f.link is not None and f.link.end_device},
        status={(f.switch, f.port): (f.status if f.status == AGREE
                                     else f"{f.status} - {f.detail}")
                for f in findings},
        racks=dict(imp.racks))


def report_lines(imp: DocImport, findings: Sequence[Finding],
                 missing_switches: Sequence[str] = ()) -> list[str]:
    """The whole import as text, for the output folder. Everything a person
    needs to argue with it: what was read, what disagrees, what was not placed."""
    tally = counts(findings)
    out = [f"AixBOMS import - {imp.source}", ""]
    out.append(f"{imp.rows} row(s) read: {len(imp.links)} port link(s), "
               f"{len(imp.other)} chassis-level link(s), {imp.containment} "
               f"containment row(s), {len(imp.unplaced)} unplaced")
    if imp.racks:
        out.append("racks: " + ", ".join(f"{c} in {r}" for c, r in sorted(imp.racks.items())))
    out.append("")
    out.append(f"Reconciliation: {tally[AGREE]} agree, {tally[CONFLICT]} conflict, "
               f"{tally[SWITCH_ONLY]} switch-only, {tally[DOC_ONLY]} doc-only")
    for status in ACTIONABLE:
        rows = [f for f in findings if f.status == status]
        if not rows:
            continue
        out += ["", f"-- {status} ({len(rows)}) --"]
        out += [f"  {f.render()}" for f in rows]
    if missing_switches:
        out += ["", f"-- switches the export does not cover ({len(missing_switches)}) --",
                "  Not undocumented ports: unexported switches. Export these too,",
                "  or their links keep placing on the old vIST pair's location.",
                "  " + ", ".join(missing_switches)]
    if imp.problems:
        out += ["", f"-- problems with the export ({len(imp.problems)}) --"]
        out += [f"  {p}" for p in imp.problems]
    if imp.unplaced:
        out += ["", f"-- unplaced rows ({len(imp.unplaced)}) --",
                "  Rows the importer could not turn into a link. None is dropped:",
                "  if one is a real cable, the shapes in aixboms.py need widening."]
        out += [f"  {u.render()}" for u in imp.unplaced]
    if imp.links:
        out += ["", "-- documented links --"]
        for link in imp.links:
            out.append(f"  {link.chassis} {link.our_port:>6} -> {link.end_device} "
                       f"{link.end_port_text or ''} [{link.medium}] "
                       f"cable {link.our_cable or '-'}/{link.end_cable or '-'} "
                       f"in {link.location_raw or '?'}")
    if imp.other:
        out += ["", "-- chassis-level cables (on no port that migrates) --"]
        for link in imp.other:
            out.append(f"  {link.chassis} {link.medium:>6} -> {link.end_device} "
                       f"{link.end_port_text} cable {link.our_cable or '-'} "
                       f"in {link.location_raw or '?'}")
    return out
