"""The AixBOMS importer, against the real export (aixboms.py).

Every number in here comes from `tests/fixtures/aixboms/vsp-8404-export.csv`,
the production export of the switch the next migration moves, and from the
matched running-config of the same switch (capture C4). The two disagree, which
is the point: these tests pin the disagreement in both directions, because a
one-way check would have hidden either six real servers or four real cables
depending on which way it ran.
"""

import csv as csv_mod
import shutil
from pathlib import Path

import pytest
from openpyxl import Workbook

from captures import capture_set
from switch_migrator import aixboms, handover, usage, window
from switch_migrator.cli import main
from switch_migrator.models import PortState, SwitchAudit
from switch_migrator.plan import attachments
from switch_migrator.report.migration import build_cabling, build_engineering

# the 18 ports the real VSP-8404 carries an LACP member on, with the port names
# the DC wrote on six of them (capture C4)
LACP_PORTS = {
    "1/4": "Qielz_lli7484-yx-92_Mfiht", "1/8": "Qielz_lli7484-yx-92_Bftcy",
    "1/10": "", "1/13": "", "1/14": "", "1/15": "", "1/16": "",
    "1/18": "Qielz_lli7484-yx-92_Mfiht", "1/19": "",
    "2/2": "Qielz_lli7484-yx-92_Bftcy", "2/3": "",
    "2/4": "Qielz_lli7484-yx-92_Bftcy", "2/7": "Qielz_lli7484-yx-92_Mfiht",
    "2/9": "", "2/10": "", "2/11": "", "2/12": "", "2/15": "",
}


def _export() -> Path:
    return capture_set("aixboms") / "vsp-8404-export.csv"


@pytest.fixture
def imp() -> aixboms.DocImport:
    return aixboms.read_export(_export(), ["vsp-8404"])


def _audit(name: str = "vsp-8404", ports: list[PortState] | None = None) -> SwitchAudit:
    audit = SwitchAudit(name=name, host="10.0.0.1", platform="voss")
    audit.reachable = True
    audit.ports = ports if ports is not None else []
    return audit


def _real_switch() -> SwitchAudit:
    """The VSP-8404 as its own config describes it: 18 LACP members, the two
    members of the static MLT 1 (which DO have LLDP), and a port that is down."""
    ports = [PortState(port=port, usage=usage.IN_USE, oper_up=True, admin_up=True,
                       name=name)
             for port, name in LACP_PORTS.items()]
    ports += [
        PortState(port="1/23", usage=usage.IN_USE, oper_up=True, mlt_id=1,
                  lldp_neighbor="zx-31-s84-i8"),
        PortState(port="2/23", usage=usage.IN_USE, oper_up=True, mlt_id=1,
                  lldp_neighbor="zx-31-s84-i8.productive.domain"),
        PortState(port="2/24", usage=usage.UNUSED, oper_up=False),
    ]
    return _audit(ports=ports)


# --------------------------------------------------------------------------
# reading the export
# --------------------------------------------------------------------------

def test_every_row_of_the_real_export_is_accounted_for(imp) -> None:
    """170 rows in, and not one of them unexplained.

    This is the test that would have caught the shape of this file: a naive
    importer reads 170 links off it and plans 170 cable moves, 154 of which do
    not exist. 16 links x 6 rows (three nesting levels x RX and TX) + 72
    containment rows + 2 chassis-level cables = 170.
    """
    assert imp.rows == 170
    assert len(imp.links) == 16
    assert len(imp.other) == 2
    assert imp.containment == 72
    assert len(imp.links) * 6 + imp.containment + len(imp.other) == imp.rows
    assert imp.unplaced == []
    assert imp.problems == []


def test_all_six_rows_of_one_link_collapse_into_it(imp) -> None:
    """And the link remembers which rows it came from, so a person who doubts
    the dedupe can go and look at them."""
    link = next(x for x in imp.links if x.our_port == "1/10")
    assert len(link.rows) == 6
    assert link.end_device == "nas1008-ea-03.engineering.domain"
    assert link.our_cable == "106252"
    assert link.end_cable == "103151"
    assert link.medium == "fibre"


def test_our_port_is_found_however_deep_the_row_starts(imp) -> None:
    """R14, answered by the export: `…s<NN>x<PP>` is slot/port, and the column
    it arrives in changes from row to row - the deepest non-empty one wins."""
    assert sorted((x.our_port for x in imp.links), key=lambda p: tuple(
        int(n) for n in p.split("/"))) == [
        "1/10", "1/13", "1/14", "1/15", "1/16", "1/19", "1/23",
        "2/3", "2/6", "2/9", "2/10", "2/11", "2/12", "2/15", "2/23", "2/24"]


def test_the_far_ends_rack_is_found_by_shape_not_by_column(imp) -> None:
    """Where the end is a device the rack is one level up; where it is a port
    inside a slot inside a chassis it is three. Neither has a column."""
    by_port = {x.our_port: x for x in imp.links}
    # end is a device: [host, rack]
    assert by_port["1/13"].end_device == "nas1020-ea-01.engineering.domain"
    assert by_port["1/13"].location == "zx-31.ue05"
    # end is a port object: [port, slot, host, rack]
    assert by_port["2/23"].end_device == "zx-31-s84-i8.productive.domain"
    assert by_port["2/23"].end_port == "2/23"
    assert by_port["2/23"].location == "zx-31.ul06"
    # ... and the rail is dropped so the two spellings of one position compare
    assert by_port["2/23"].location_raw == "zx-31.ul06.r1"


def test_a_far_end_with_no_slot_layer_is_slot_one(imp) -> None:
    """'zx-31-x40-01x08' is port 8 of a device that has no slots - which is
    what a standalone switch calls its only slot."""
    link = next(x for x in imp.links if x.our_port == "2/24")
    assert link.end_device == "zx-31-x40-01.productive.domain"
    assert link.end_port == "1/8"


def test_the_switchs_own_rack_comes_from_the_containment_rows(imp) -> None:
    """The sheet's `Rack (old)` column says no switch knows which rack it is
    in. None does - but the export's containment rows do, and nothing else in
    this tool has ever been able to fill that cell."""
    assert imp.rack_of("vsp-8404") == "zx-31.ua12"
    # by hostname or by FQDN, since the inventory may carry either
    assert imp.rack_of("vsp-8404.hostname") == "zx-31.ua12"
    assert imp.rack_of("some-other-switch") == ""


def test_the_console_and_management_cables_are_kept_but_not_on_a_port(imp) -> None:
    """Real links, genuinely useful on the night (this is which console server
    port the switch hangs off), and they must never be reconciled against a
    switch port - there is no port."""
    kinds = {x.medium: x for x in imp.other}
    assert sorted(kinds) == ["DSUB", "MGMT"]
    assert kinds["DSUB"].end_device == "zx-31-ts4-02.productive.domain"
    assert kinds["MGMT"].end_device == "zx-31-s55-m5.productive.domain"
    assert all(x.our_port == "" for x in imp.other)
    assert not any(x.our_port == "" for x in imp.links)


def test_the_patch_cable_numbers_survive(imp) -> None:
    """D6's rack sheet wants them, and they are the only identifier a person at
    a patch panel can read off the cable in their hand."""
    cables = {(x.our_cable, x.end_cable) for x in imp.links}
    assert ("300903", "300746") in cables
    assert len(cables) == 16            # no two links share a pair


def test_locations_only_cover_the_links_that_have_one(imp) -> None:
    """A link with no rack must leave `Link.location` alone: the allocator's
    fallback (the old vIST pair) is a worse answer than the real rack and a far
    better one than grouping everything under ''."""
    places = imp.locations()
    assert places[("vsp-8404", "1/13")] == "zx-31.ue05"
    assert len(places) == 16
    assert "" not in places.values()


# --------------------------------------------------------------------------
# the shapes
# --------------------------------------------------------------------------

@pytest.mark.parametrize(("value", "kind"), [
    ("vsp-8404s01x10", aixboms.PORT),
    ("zx-31-x40-01x08", aixboms.PORT),
    ("vsp-8404s01", aixboms.SLOT),
    ("zx-31.uf10", aixboms.RACK),
    ("zx-31.ua12.r1", aixboms.RACK),
    ("nas1008-ea-03.engineering.domain", aixboms.HOST),
    ("zx-31-s84-i8.productive.domain", aixboms.HOST),
    ("", aixboms.EMPTY),
])
def test_every_shape_in_the_real_export_classifies(value, kind) -> None:
    assert aixboms._classify(value).kind == kind


def test_a_dotted_name_is_never_read_as_a_port() -> None:
    """The one rule the whole classifier rests on: an id for something INSIDE a
    chassis has no dot. Without it 'host-x12.example.com' is port 12, and a
    hostname silently becomes a cable on a port that does not exist.
    """
    assert aixboms._classify("host-x12.example.com").kind == aixboms.HOST
    assert aixboms._classify("host-x12").kind == aixboms.PORT


def test_a_port_number_is_never_invented_from_the_end_port_label() -> None:
    """`End Port` is 'TX3b' on one row and 'CU15', 'e3aRX', 'SLOT' or '09' on
    others. Reading a number out of that would put a cable on a port nobody
    documented; the strand is stripped only to collapse the two rows."""
    assert aixboms._strand("TX3b") == "3b"
    assert aixboms._strand("RX3b") == "3b"
    assert aixboms._strand("e3aTX") == "e3a"
    assert aixboms._strand("TX") == ""
    assert aixboms._strand("CU15") == "CU15"


def test_the_column_names_survive_excel_and_a_windows_code_page(tmp_path) -> None:
    """'End Elternidentität' is the column that holds the rack, and it is the
    one guaranteed to arrive mangled. All of these have to find it."""
    for header in ("End Elternidentität", "End Elternidentitaet",
                   "END ELTERNIDENTITAT", "end_elternidentitat"):
        path = tmp_path / "x.csv"
        path.write_text(
            f'"Id","Von Kind Id","Von Port","Von Port Patchkabel",'
            f'"End Port Patchkabel","End Port","End Id","{header}"\n'
            f'"sw.dom","sw-s01x05","RX","111","222","TX1a","srv.dom","zx-31.ue05"\n',
            encoding="utf-8")
        imp = aixboms.read_export(path)
        assert [x.location for x in imp.links] == ["zx-31.ue05"], header


def test_a_cp1252_export_is_read(tmp_path) -> None:
    """An export that went through Excel on a German Windows is not UTF-8."""
    path = tmp_path / "x.csv"
    path.write_bytes(
        'Id,Von Kind Id,Von Port,Von Port Patchkabel,End Port Patchkabel,'
        'End Port,End Id,End Elternidentität\n'
        'sw.dom,sw-s01x05,RX,111,222,TX1a,srv.dom,zx-31.ue05\n'.encode("cp1252"))
    assert aixboms.read_export(path).links[0].our_port == "1/5"


def test_a_file_that_is_not_an_export_says_so(tmp_path) -> None:
    path = tmp_path / "x.csv"
    path.write_text("name,port,vlan\nsw,1/1,100\n", encoding="utf-8")
    with pytest.raises(aixboms.AixbomsError, match="does not look like an AixBOMS"):
        aixboms.read_export(path)


def test_a_row_that_cannot_be_read_is_listed_not_dropped(tmp_path) -> None:
    """D5 step 6, and the whole safety net of a shape-based importer: the
    shapes come from ONE export, so the next one may hold something they do not
    cover - and the unplaced list is how that announces itself instead of a
    link quietly going missing."""
    path = tmp_path / "x.csv"
    path.write_text(
        '"Id","Von Kind Id","Von Port","Von Port Patchkabel",'
        '"End Port Patchkabel","End Port","End Id","End Elternidentität"\n'
        '"sw.dom","sw-s01x05","RX","111","222","TX1a","srv.dom","zx-31.ue05"\n'
        '"sw.dom","","WEIRD","","","","nothing-inside-us","zx-31.ue05"\n',
        encoding="utf-8")
    imp = aixboms.read_export(path)
    assert len(imp.links) == 1
    assert len(imp.unplaced) == 1
    assert "not a port" in imp.unplaced[0].reason
    assert "WEIRD" in imp.unplaced[0].render()


def test_an_xlsx_export_reads_the_same_as_a_csv(tmp_path) -> None:
    """No real .xlsx export exists yet (the engineer sent CSV on purpose), so
    this pins the reader against a workbook of the same columns rather than
    against AixBOMS. When a real one arrives, point this at it."""
    book = Workbook()
    sheet = book.active
    sheet.append(["Id", "Von Kind Id", "Von Port", "Von Port Patchkabel",
                  "End Port Patchkabel", "End Port", "End Id",
                  "End Elternidentität"])
    sheet.append(["sw.dom", "sw-s01x05", "RX", 111, 222, "TX1a", "srv.dom",
                  "zx-31.ue05"])
    sheet.append(["sw.dom", "sw-s01x05", "TX", 111, 222, "RX1a", "srv.dom",
                  "zx-31.ue05"])
    path = tmp_path / "export.xlsx"
    book.save(path)
    imp = aixboms.read_export(path)
    assert len(imp.links) == 1          # the two strands are one link
    link = imp.links[0]
    assert (link.our_port, link.end_device, link.our_cable) == (
        "1/5", "srv.dom", "111")


# --------------------------------------------------------------------------
# reconciliation, both directions
# --------------------------------------------------------------------------

def test_the_real_export_and_the_real_switch_disagree_both_ways(imp) -> None:
    """The six defects of D36 were found by comparing the tool's output with a
    real switch; this is the same comparison made a feature.

    The numbers are the real ones: of the 8404's 18 live LACP ports, SIX have
    no AixBOMS row at all, and the export documents TWO ports the switch shows
    nothing on. A one-way check - D5 only planned to list the export's own
    unplaced rows - would have reported one of those sets and not the other.
    """
    findings = aixboms.reconcile(imp, [_real_switch()])
    by_status: dict[str, list[str]] = {}
    for f in findings:
        by_status.setdefault(f.status, []).append(f.port)
    assert sorted(by_status[aixboms.SWITCH_ONLY]) == sorted(
        ["1/4", "1/8", "1/18", "2/2", "2/4", "2/7"])
    assert sorted(by_status[aixboms.DOC_ONLY]) == sorted(["2/6", "2/24"])
    assert aixboms.counts(findings)[aixboms.AGREE] == 14
    assert aixboms.CONFLICT not in by_status


def test_a_switch_only_port_says_what_it_risks(imp) -> None:
    """'whichever source lists more has the right to be checked, just to be
    sure we don't miss an actual port' - the finding has to say that, not just
    name a status."""
    findings = aixboms.reconcile(imp, [_real_switch()])
    f = next(x for x in findings if x.port == "1/4")
    assert f.status == aixboms.SWITCH_ONLY
    assert "not misse" in f.detail or "not missed" in f.detail
    assert "Qielz_lli7484-yx-92_Mfiht" in f.detail


def test_a_documented_port_the_switch_shows_nothing_on_names_its_cable(imp) -> None:
    """The person has to walk to a rack and look. Give them the cable number."""
    findings = aixboms.reconcile(imp, [_real_switch()])
    f = next(x for x in findings if x.port == "2/6")
    assert f.status == aixboms.DOC_ONLY
    assert "nas1009-pa-01.productive.domain" in f.detail
    assert "302276" in f.detail                     # the patch cable
    assert "verify at the rack" in f.detail


def test_lldp_against_the_documentation_is_the_only_conflict(imp) -> None:
    """A port's configured name is a free-text label the DC writes
    ('Qielz_lli7484-yx-92_Mfiht'), not a hostname. Comparing it with a
    documented hostname would mark all 14 agreeing ports a conflict and bury
    the one that matters - so only LLDP's sysname raises one, and the label is
    printed for a person to judge.
    """
    switch = _real_switch()
    moved = next(p for p in switch.ports if p.port == "2/23")
    moved.lldp_neighbor = "some-other-switch-99"
    findings = aixboms.reconcile(imp, [switch])
    conflicts = [f for f in findings if f.status == aixboms.CONFLICT]
    assert [f.port for f in conflicts] == ["2/23"]
    assert "zx-31-s84-i8.productive.domain" in conflicts[0].detail
    assert "some-other-switch-99" in conflicts[0].detail
    # and the 6 ports whose only name is a DC label still agree
    assert aixboms.counts(findings)[aixboms.AGREE] == 13


def test_a_short_lldp_name_and_a_documented_fqdn_are_the_same_host(imp) -> None:
    """One source carries the domain and the other does not, far more often
    than not. Calling that a conflict would make the check useless."""
    findings = aixboms.reconcile(imp, [_real_switch()])
    f = next(x for x in findings if x.port == "1/23")
    assert f.status == aixboms.AGREE       # LLDP 'zx-31-s84-i8', doc '...domain'


def test_a_switch_the_export_does_not_cover_is_named_once_not_per_port(imp) -> None:
    """An export is of one switch or one rack. A switch that is not in it has
    not had every port undocumented - it has not been exported, and reporting
    50 SWITCH ONLY findings for it would drown the ports that really are
    missing."""
    other = _audit("gx-11-s72-p1", [
        PortState(port=f"1/{n}", usage=usage.IN_USE, oper_up=True) for n in range(1, 20)])
    findings = aixboms.reconcile(imp, [_real_switch(), other])
    assert {f.switch for f in findings} == {"vsp-8404"}
    assert aixboms.undocumented(imp, [_real_switch(), other]) == ["gx-11-s72-p1"]


def test_an_unreachable_switch_is_not_reconciled(imp) -> None:
    """Nothing was read from it, so the documentation is not wrong about it."""
    dark = _audit()
    dark.reachable = False
    assert aixboms.reconcile(imp, [dark]) == []


# --------------------------------------------------------------------------
# merging several exports
# --------------------------------------------------------------------------

def test_the_same_link_in_two_exports_is_one_link(imp) -> None:
    second = aixboms.read_export(_export(), ["vsp-8404"])
    merged = aixboms.merge([imp, second])
    assert len(merged.links) == 16
    assert merged.problems == []


def test_two_exports_that_disagree_about_a_port_say_so(imp, tmp_path) -> None:
    """A port has one cable. Two documented ends mean one record is stale, and
    silently keeping the first would be a guess."""
    path = tmp_path / "other.csv"
    path.write_text(
        '"Id","Von Kind Id","Von Port","Von Port Patchkabel",'
        '"End Port Patchkabel","End Port","End Id","End Elternidentität"\n'
        '"vsp-8404.hostname","vsp-8404s01x13","RX","999","888","TX1a",'
        '"somebody-else.dom","zx-31.uf10"\n',
        encoding="utf-8")
    merged = aixboms.merge([imp, aixboms.read_export(path)])
    assert any("1/13 is documented twice" in p for p in merged.problems)


def test_one_port_with_two_documented_links_in_one_export(tmp_path) -> None:
    path = tmp_path / "x.csv"
    path.write_text(
        '"Id","Von Kind Id","Von Port","Von Port Patchkabel",'
        '"End Port Patchkabel","End Port","End Id","End Elternidentität"\n'
        '"sw.dom","sw-s01x05","RX","111","222","TX1a","a.dom","zx-31.ue05"\n'
        '"sw.dom","sw-s01x05","RX","333","444","TX1a","b.dom","zx-31.ue05"\n',
        encoding="utf-8")
    imp = aixboms.read_export(path)
    assert any("one cable, so one of the two is stale" in p for p in imp.problems)


def test_an_export_of_a_switch_this_run_does_not_touch_is_read_and_flagged() -> None:
    imp = aixboms.read_export(_export(), ["gx-11-s72-p1"])
    assert len(imp.links) == 16
    assert any("not one of this run's switches" in p for p in imp.problems)


# --------------------------------------------------------------------------
# what the sheets and the report get
# --------------------------------------------------------------------------

def test_the_sheet_facts_carry_the_detail_not_just_the_word(imp) -> None:
    """An engineer reading 'CONFLICT' in a cell needs both names in front of
    them; going to look the finding up somewhere else is how a check gets
    skipped."""
    findings = aixboms.reconcile(imp, [_real_switch()])
    facts = aixboms.sheet_facts(imp, findings)
    assert facts.devices[("vsp-8404", "1/13")] == "nas1020-ea-01.engineering.domain"
    assert facts.rack_of("vsp-8404") == "zx-31.ua12"
    assert facts.status[("vsp-8404", "1/13")] == aixboms.AGREE
    assert facts.status[("vsp-8404", "2/6")].startswith(aixboms.DOC_ONLY)
    assert "302276" in facts.status[("vsp-8404", "2/6")]


def test_the_written_report_holds_everything_a_person_could_argue_with(imp) -> None:
    findings = aixboms.reconcile(imp, [_real_switch()])
    text = "\n".join(aixboms.report_lines(imp, findings, ["gx-11-s72-p1"]))
    assert "170 row(s) read: 16 port link(s)" in text
    assert "72 containment row(s)" in text
    assert "vsp-8404 in zx-31.ua12" in text
    assert "SWITCH ONLY (6)" in text
    assert "DOC ONLY (2)" in text
    assert "gx-11-s72-p1" in text
    # the links themselves, so the dedupe can be checked by eye
    assert "nas1020-ea-01.engineering.domain" in text
    # and the chassis-level cables, which are on no port and easy to lose
    assert "zx-31-ts4-02.productive.domain" in text


# --------------------------------------------------------------------------
# what it changes in the plan, the sheets and the run
# --------------------------------------------------------------------------

def _voss_run(tmp_path: Path) -> tuple[Path, Path]:
    """The voss fixture as an offline switch named gx-01, and a config."""
    raw = tmp_path / "raw"
    raw.mkdir()
    shutil.copytree(Path(__file__).parent / "fixtures" / "voss", raw / "gx-01")
    cfg = tmp_path / "config.yaml"
    cfg.write_text("core_switch_patterns: ['core-*', 'dvr-*']\n")
    return raw, cfg


def _export_for_gx01(path: Path) -> Path:
    """An export of the voss fixture switch: two ports that exist and one the
    switch has nothing on."""
    path.write_text(
        '"Id","Von Kind Id","Von Kind2 Id","Von Port","Von Port Patchkabel",'
        '"End Port Patchkabel","End Port","End Id","End Elternidentität",'
        '"End Elternidentität2"\n'
        # the containment row, which is where our own rack comes from
        '"gx-01.dom","gx-01s01","","x01","","","SLOT","gx-01s01x01","gx-01s01",'
        '"zx-09.ub04.r1"\n'
        # 1/1: LLDP says core-01 and so does the documentation
        '"gx-01.dom","gx-01s01","gx-01s01x01","RX","501","601","TX1a",'
        '"core-01.dom","zx-09.ue01",""\n'
        '"gx-01.dom","gx-01s01","gx-01s01x01","TX","501","601","RX1a",'
        '"core-01.dom","zx-09.ue01",""\n'
        # 1/2: documented, and the switch learned no name for it
        '"gx-01.dom","gx-01s01","gx-01s01x02","RX","502","602","TX1b",'
        '"srv-a.dom","zx-09.ue01",""\n'
        # 1/5: documented, and the switch shows nothing on it
        '"gx-01.dom","gx-01s01","gx-01s01x05","RX","505","605","TX2a",'
        '"srv-ghost.dom","zx-09.uf07",""\n', encoding="utf-8")
    return path


def test_the_plan_places_on_the_end_devices_rack_when_the_export_says_one() -> None:
    """D26 balances locality groups onto whole new pairs, and until now the
    group was the OLD vIST pair's name - right only while the new leaves go
    where the old ones were. This is the hook closing."""
    switch = _real_switch()
    atts, _, _ = attachments([switch], {("vsp-8404", "1/23"): "zx-31.ul06"})
    places = {link.key: link.location for att in atts for link in att.links}
    assert places[("vsp-8404", "1/23")] == "zx-31.ul06"
    # a port the export does not cover keeps the inference, not an empty group
    assert places[("vsp-8404", "1/4")] == "vsp-8404"


def test_the_sheets_show_the_documented_name_and_the_switchs_own_rack(tmp_path) -> None:
    """D6's order for End device - AixBOMS name, else LLDP, else the port name -
    and the one column in this tool that no switch could ever fill."""
    imp = aixboms.read_export(_export_for_gx01(tmp_path / "e.csv"))
    switch = _audit("gx-01", [
        PortState(port="1/1", usage=usage.IN_USE, oper_up=True,
                  lldp_neighbor="core-01"),
        PortState(port="1/9", usage=usage.IN_USE, oper_up=True,
                  name="a-label-the-dc-wrote"),
    ])
    facts = aixboms.sheet_facts(imp, aixboms.reconcile(imp, [switch]))
    cabling = build_cabling([switch], doc=facts)
    cells = {row[4]: row for row in cabling.rows}
    # the documented name wins, and LLDP is not repeated when it says the same
    assert cells["1/1"][1] == "core-01.dom"
    assert cells["1/1"][2] == "zx-09.ub04"          # Rack (old), from the export
    # an undocumented port falls back to what the switch knows, as before
    assert cells["1/9"][1] == "a-label-the-dc-wrote"

    engineering = build_engineering([switch], doc=facts)
    column = engineering.headers.index("AixBOMS")
    status = {row[4]: row[column] for row in engineering.rows}
    assert status["1/1"] == aixboms.AGREE
    assert status["1/9"].startswith(aixboms.SWITCH_ONLY)


def test_without_an_export_every_cell_is_what_it_was(tmp_path) -> None:
    """A run with no --aixboms must not change by one character."""
    switch = _audit("gx-01", [PortState(port="1/1", usage=usage.IN_USE,
                                        oper_up=True, lldp_neighbor="core-01")])
    row = build_cabling([switch]).rows[0]
    assert row[1] == "core-01"
    assert row[2] == ""                              # Rack (old) left to be written


def test_a_whole_run_reads_the_export_and_writes_the_reconciliation(tmp_path, capsys) -> None:
    """Through the real CLI: the file lands in the output folder, the run says
    what disagreed, and the sheet carries the documented names."""
    raw, cfg = _voss_run(tmp_path)
    export = _export_for_gx01(tmp_path / "export.csv")
    out = tmp_path / "out"
    code = main(["-c", str(cfg), "--offline", str(raw), "--no-fabric", "--no-excel",
                 "--csv", "-o", str(out), "-s", "gx-01:voss", "--migration-sheets",
                 "--aixboms", str(export)])
    assert code == 0
    # the run's messages go to stderr (the tables go to stdout), and rich wraps
    # to the terminal width - so compare on the words
    printed = " ".join(capsys.readouterr().err.split())
    assert "AixBOMS: 3 documented link(s) on 1 switch(es)" in printed
    assert "2 port(s) agree, 4 do not" in printed
    assert "DOC ONLY gx-01 1/5" in printed
    assert "srv-ghost.dom" in printed
    assert "SWITCH ONLY gx-01 1/47" in printed

    written = next(out.glob("aixboms-*.txt")).read_text()
    assert "gx-01 in zx-09.ub04" in written
    assert "srv-ghost.dom" in written
    # 1/47, 1/48 and 2/1/1 are up on the fixture and in no export row
    assert "SWITCH ONLY (3)" in written

    sheet = next(out.glob("csv-*/cabling.csv"))
    rows = {r["Old port"]: r for r in csv_mod.DictReader(sheet.open())}
    assert rows["1/1"]["End device"] == "core-01.dom"
    assert rows["1/1"]["Rack (old)"] == "zx-09.ub04"


def test_a_missing_export_file_stops_the_run_rather_than_planning_without_it(tmp_path) -> None:
    """The same failure shape as a DvR table that could not be read (D36): a
    run that quietly went on would produce a plan that LOOKS located and is
    not."""
    raw, cfg = _voss_run(tmp_path)
    code = main(["-c", str(cfg), "--offline", str(raw), "--no-fabric", "--no-excel",
                 "-o", str(tmp_path / "out"), "-s", "gx-01:voss",
                 "--aixboms", str(tmp_path / "nope.csv")])
    assert code != 0


def test_a_folder_of_exports_is_read_whole(tmp_path) -> None:
    folder = tmp_path / "exports"
    folder.mkdir()
    _export_for_gx01(folder / "gx-01.csv")
    shutil.copy(_export(), folder / "vsp-8404.csv")
    imp = aixboms.read_exports([folder])
    assert len(imp.links) == 16 + 3
    assert sorted(imp.switches) == ["gx-01", "vsp-8404"]


def test_the_status_view_and_the_handover_both_find_the_file(tmp_path) -> None:
    """A file nobody can find later is not a record. `status` names it under the
    plan - it is what says whether the plan was made on real racks - with the
    one line that says whether anything disagrees."""
    out = tmp_path / "out"
    out.mkdir()
    imp = aixboms.read_export(_export(), ["vsp-8404"])
    findings = aixboms.reconcile(imp, [_real_switch()])
    (out / "aixboms-20261203-120000.txt").write_text(
        "\n".join(aixboms.report_lines(imp, findings)) + "\n", encoding="utf-8")
    found = [a for a in window.read(out).artefacts if "documentation" in a.what]
    assert len(found) == 1
    assert found[0].step == window.PLAN
    assert "6 switch-only" in found[0].detail
    assert any("cabling documentation" in text
               for key, text in handover._DESCRIPTIONS if key == "aixboms")


def test_the_export_and_the_inventory_may_spell_the_switch_differently(imp) -> None:
    """The export names the chassis `vsp-8404.hostname`; an inventory may say
    `VSP-8404` or the FQDN. The plan compares its keys exactly, so keying the
    locations on the chassis id would place nothing and say nothing about it -
    the kind of silence D36 was about."""
    switch = _real_switch()
    switch.name = "VSP-8404"
    places = imp.locations([switch.name])
    assert places[("VSP-8404", "1/13")] == "zx-31.ue05"

    findings = aixboms.reconcile(imp, [switch])
    assert aixboms.counts(findings)[aixboms.AGREE] == 14
    facts = aixboms.sheet_facts(imp, findings)
    assert facts.devices[("VSP-8404", "1/13")] == "nas1020-ea-01.engineering.domain"
    assert facts.status[("VSP-8404", "1/13")] == aixboms.AGREE
    assert facts.rack_of("VSP-8404") == "zx-31.ua12"


def test_the_chassis_level_cables_are_not_duplicated_by_a_merge(imp) -> None:
    merged = aixboms.merge([imp, aixboms.read_export(_export(), ["vsp-8404"])])
    assert sorted(x.medium for x in merged.other) == ["DSUB", "MGMT"]


# --------------------------------------------------------------------------
# the DC's rack naming (R24, answered 2026-12-03)
# --------------------------------------------------------------------------

@pytest.mark.parametrize(("value", "place"), [
    # '<building><floor+room>.<rack>[.<rack unit>]': zx = building, 31 = floor
    # and room, ua12 = the rack, r1 = a height inside it
    ("zx-31.ua12", "zx-31.ua12"),
    ("zx-31.ua12.r1", "zx-31.ua12"),
    ("zx-31.uf10", "zx-31.uf10"),
    # the row letter is not confirmed to be the 'u': a site whose racks read
    # 'aa12' or 'ba12' must keep its location rather than be read as a host
    # and lose it silently
    ("zx-31.aa12", "zx-31.aa12"),
    ("zx-31.ba12.r7", "zx-31.ba12"),
    ("dc2-04.a3", "dc2-04.a3"),
])
def test_a_rack_is_the_middle_part_and_the_unit_is_dropped(value, place) -> None:
    shape = aixboms._classify(value)
    assert shape.kind == aixboms.RACK
    assert shape.place == place


@pytest.mark.parametrize("value", [
    "nas1008-ea-03.engineering.domain",
    "zx-31-s84-i8.productive.domain",
    "srv-a.dom",
    "web.example.com",
])
def test_a_hostname_is_never_read_as_a_rack(value) -> None:
    """The rack pattern is loose on the letters, so this is the test that keeps
    it from swallowing a host: no label of a real hostname is two letters and
    digits."""
    assert aixboms._classify(value).kind == aixboms.HOST


def test_two_heights_of_one_rack_are_one_locality_group(imp) -> None:
    """A rack unit is not a second walk. 1/23 and 2/23 go to two heights of
    rack ul06 ('zx-31.ul06.r1'), and 2/24 to rack ul12 - so the first two share
    a group and the third does not."""
    by_port = {x.our_port: x for x in imp.links}
    assert by_port["1/23"].location == by_port["2/23"].location == "zx-31.ul06"
    assert by_port["2/24"].location == "zx-31.ul12"
    # the room is the same for all three, and is deliberately NOT the group:
    # one room can be 200 m2
    assert by_port["1/23"].location != by_port["2/24"].location


def test_the_real_export_falls_into_the_racks_it_actually_names(imp) -> None:
    """Five racks in one room, which is what the plan will balance on."""
    groups: dict[str, list[str]] = {}
    for link in imp.links:
        groups.setdefault(link.location, []).append(link.our_port)
    assert {place: len(ports) for place, ports in sorted(groups.items())} == {
        "zx-31.ue05": 8, "zx-31.uf10": 4, "zx-31.uh03": 1,
        "zx-31.ul06": 2, "zx-31.ul12": 1}
