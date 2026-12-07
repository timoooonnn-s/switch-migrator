"""The migration plan: every rule of the allocator, on synthetic old switches."""

import csv
import io
import shutil
from pathlib import Path

import pytest
from openpyxl import load_workbook
from rich.console import Console

from switch_migrator import cabling_sheet, cli, menu, standard, verify
from switch_migrator import plan as P
from switch_migrator.config import Credentials, SwitchTarget, load_config
from switch_migrator.models import IstState, MltState, Platform, PortState, SwitchAudit, VlanBinding
from switch_migrator.report.excel import write_excel
from switch_migrator.report.migration import (
    assign_port_uids,
    build_cabling,
    build_engineering,
    build_plan_tables,
    id_ranges,
)
from switch_migrator.report.migration_tables import build_verification

LAYOUT = P.Layout(ports=28, uplinks=4)          # 24 access ports, 25-28 uplinks


CONFIG_ERROR = 2          # main()'s exit code for a config error
ACCESS_PORTS = 24         # LAYOUT: 28 ports, the last 4 uplinks
MENU_PORTS = 28           # the port count typed into the menu
PROD_ISID_695 = 2500695   # the standard: prod prefix 250 + VLAN as 4 digits


def _port(port, usage="IN USE", mlt=None, neighbor="", uplink=False, **kw):
    return PortState(port=port, oper_up=usage != "UNCERTAIN", usage=usage,
                     mlt_id=mlt, lldp_neighbor=neighbor, is_uplink=uplink, **kw)


def _ers_stack():
    ports = [
        _port("1/1", neighbor="srv-a"), _port("1/2"), _port("1/3"),
        _port("1/4", usage="UNUSED"),
        _port("1/5", mlt=1), _port("2/5", mlt=1),                       # DMLT across units
        _port("1/6", mlt=2), _port("1/7", mlt=2), _port("2/6", mlt=2), _port("2/7", mlt=2),
        _port("1/8", usage="UNCERTAIN"),
        _port("1/25", neighbor="core-01", uplink=True),
        _port("2/1", neighbor="srv-a"),                                 # teamed? (R5)
    ]
    mlts = [MltState(1, "srv-lag", members=["1/5", "2/5"]),
            MltState(2, "big-lag", members=["1/6", "1/7", "2/6", "2/7"])]
    return SwitchAudit("ers-1", "ers-1", Platform.ERS, reachable=True, ports=ports, mlts=mlts)


def _plan(audits, switches=("leaf-a", "leaf-b"), layout=LAYOUT, **kw):
    """`kw` are Placement fields: mlt_name, pins, in_use."""
    return P.make_plan(audits, list(switches), layout, P.Placement(**kw))


def _where(plan):
    return {(m.link.old_switch, m.link.old_port): (m.new_switch, m.new_port, m.new_mlt_id)
            for m in plan.moves}


def test_the_layout_never_plans_the_uplink_ports():
    assert LAYOUT.access_ports == ACCESS_PORTS
    with pytest.raises(ValueError, match="more ports than uplinks"):
        P.Layout(ports=4, uplinks=4)


def test_dual_homed_from_the_bottom_single_homed_from_the_top():
    where = _where(_plan([_ers_stack()]))
    # a DMLT over two units: one leg per new peer, same port, MLT 4xx of that port
    assert where[("ers-1", "1/5")] == ("leaf-a", "1/1", 401)
    assert where[("ers-1", "2/5")] == ("leaf-b", "1/1", 401)
    # two links per side: consecutive ports, the MLT id is the FIRST port's (R3)
    assert where[("ers-1", "1/6")] == ("leaf-a", "1/2", 402)
    assert where[("ers-1", "1/7")] == ("leaf-a", "1/3", 402)
    assert where[("ers-1", "2/6")] == ("leaf-b", "1/2", 402)
    assert where[("ers-1", "2/7")] == ("leaf-b", "1/3", 402)
    # single-homed from the last access port down, balanced over the pair (R4);
    # srv-a is on unit 1 and unit 2 (teamed?), so it keeps one leg per new peer
    singles = [where[("ers-1", p)] for p in ("1/1", "1/2", "1/3", "1/8", "2/1")]
    assert singles == [("leaf-a", "1/24", None), ("leaf-b", "1/24", None),
                       ("leaf-a", "1/23", None), ("leaf-b", "1/23", None),
                       ("leaf-b", "1/22", None)]


def _old_pair(*ports_a, peer_ports=()):
    """An old vIST pair, vsp-a and vsp-b, with single-homed devices."""
    def audit(name, host, peer, ports):
        return SwitchAudit(name, host, Platform.VOSS, reachable=True,
                           ports=[_port(p, neighbor=n) for p, n in ports],
                           ist=IstState(True, peer, 4093, True))
    return [audit("vsp-a", "10.0.0.1", "10.0.0.2", ports_a),
            audit("vsp-b", "10.0.0.2", "10.0.0.1", peer_ports)]


def test_an_ha_pair_split_across_the_old_pair_stays_split():
    """Council finding (2026-11-28): both firewalls of an HA pair, one on each
    old vIST switch, were planned onto the same new switch - balancing by count
    ignored which side they came from."""
    audits = _old_pair(("1/13", "fw-01"), ("1/14", "srv-x"), ("1/15", "dc-02"),
                       peer_ports=[("1/13", "fw-02"), ("1/14", "srv-x")])
    where = _where(_plan(audits))
    assert where[("vsp-a", "1/13")][0] == "leaf-a"
    assert where[("vsp-b", "1/13")][0] == "leaf-b"
    assert {where[("vsp-a", "1/14")][0], where[("vsp-b", "1/14")][0]} == {"leaf-a", "leaf-b"}
    # everything from the old A side is on the new A side
    assert where[("vsp-a", "1/15")][0] == "leaf-a"


def test_a_full_side_spills_over_and_says_so():
    audits = _old_pair(*[(f"1/{n}", f"dev-{n}") for n in range(1, 4)])
    plan = _plan(audits, layout=P.Layout(ports=4, uplinks=2))      # 2 access ports
    spilled = [m for m in plan.moves if m.new_switch == "leaf-b"]
    assert len(spilled) == 1
    assert "belongs on leaf-a (its old side), which is full" in spilled[0].flags[0]


def test_a_teaming_hint_needs_both_sides_and_the_same_vlans():
    """A firewall's data port on the server switch and its management port on
    the OOB stack share a name - that is not a teamed server."""
    data = _port("1/13", neighbor="fw-01")
    data.bindings = [VlanBinding(110, 10110, "t")]
    mgmt = _port("1/11", neighbor="fw-01")
    mgmt.bindings = [VlanBinding(900, 10900, "u")]
    audits = [SwitchAudit("vsp-a", "a", Platform.VOSS, reachable=True, ports=[data]),
              SwitchAudit("oob-1", "o", Platform.ERS, reachable=True, ports=[mgmt])]
    assert _plan(audits).hints == []
    teamed = _old_pair(("1/14", "srv-x"), peer_ports=[("1/14", "srv-x")])
    assert len(_plan(teamed).hints) == 1


def test_the_mlt_name_follows_the_template():
    plan = _plan([_ers_stack()])
    lag = standard.mlt_id_for_new_lag("1/1")
    # the port is padded to two digits: 1/1 -> f101, as production names it.
    # It was not until 2026-12-03, and the only test of the template used 1/10
    # - the one width where padding makes no difference - so every LAG on
    # ports 1 to 9 was named f11..f19 against a standard of f101..f109.
    assert {m.new_mlt_name for m in plan.moves if m.new_mlt_id == lag} == {"f101"}
    plan = _plan([_ers_stack()], mlt_name="srv-{id}")
    lag = standard.mlt_id_for_new_lag("1/2")
    assert {m.new_mlt_name for m in plan.moves if m.new_mlt_id == lag} == {f"srv-{lag}"}


def test_uplinks_and_unused_ports_do_not_move_and_say_why():
    reasons = {n.link.old_port: n.reason for n in _plan([_ers_stack()]).not_moved}
    assert reasons["1/25"].startswith("uplink to the core")
    assert "check at the rack" in reasons["1/4"]            # R7: marked, not planned


def test_uncertain_ports_are_planned_but_flagged():
    move = _plan([_ers_stack()]).move_for("ers-1", "1/8")
    assert move is not None
    assert "uncertain" in move.note


def test_an_old_smlt_across_a_vist_pair_is_one_attachment():
    def leaf(name, peer):
        ports = [_port("1/10", mlt=196), _port("1/8", mlt=1, neighbor=peer)]
        mlts = [MltState(196, "f110", admin="smlt", current="smlt", members=["1/10"]),
                MltState(1, "MLT001.svi", members=["1/8"], is_ist=True)]
        return SwitchAudit(name, name, Platform.VOSS, reachable=True, ports=ports,
                           mlts=mlts, ist=IstState(peer_ip="10.0.0.9"))
    plan = _plan([leaf("old-p1", "old-p2"), leaf("old-p2", "old-p1")])
    where = _where(plan)
    assert where[("old-p1", "1/10")] == ("leaf-a", "1/1", 401)
    assert where[("old-p2", "1/10")] == ("leaf-b", "1/1", 401)
    assert all("vIST" in n.reason for n in plan.not_moved)  # the peer link stays


def test_a_full_pair_overflows_into_the_next_and_then_reports():
    small = P.Layout(ports=3, uplinks=1)                     # 2 access ports
    plan = _plan([_ers_stack()], switches=["a1", "a2", "b1", "b2"], layout=small)
    used = {m.new_switch for m in plan.moves}
    assert used == {"a1", "a2", "b1", "b2"}
    assert plan.overflow
    assert any("did not fit" in p for p in plan.problems)
    for fill in plan.fill:
        assert fill.free >= 0


def test_pins_from_the_sheet_are_kept_and_the_rest_fills_around_them():
    pins = {("ers-1", "1/1"): ("leaf-b", "1/24", None, "")}
    plan = _plan([_ers_stack()], pins=pins)
    where = _where(plan)
    assert where[("ers-1", "1/1")] == ("leaf-b", "1/24", None)
    assert plan.move_for("ers-1", "1/1").rule == "pinned in the sheet"
    taken = [w[:2] for w in where.values()]
    assert len(taken) == len(set(taken))                     # nothing double-booked


def test_a_partly_pinned_aggregation_is_left_to_the_human():
    pins = {("ers-1", "1/5"): ("leaf-a", "1/5", 405, "f15")}
    plan = _plan([_ers_stack()], pins=pins)
    assert plan.move_for("ers-1", "2/5") is None
    assert any("place those by hand" in p for p in plan.problems)


def test_the_same_input_gives_the_same_plan():
    assert _where(_plan([_ers_stack()])) == _where(_plan([_ers_stack()]))


def test_a_server_on_two_units_with_the_same_name_is_a_hint_not_an_action():
    plan = _plan([_ers_stack()])
    assert any("'srv-a'" in h and "teamed" in h for h in plan.hints)
    assert _where(plan)[("ers-1", "2/1")][2] is None         # still a plain port


def test_an_unpaired_new_switch_is_named():
    plan = _plan([_ers_stack()], switches=["a1", "a2", "c1"])
    assert any("c1 has no peer" in p for p in plan.problems)


def test_conventions_copied_from_port_preparer():
    assert standard.mlt_id_for_new_lag("1/10") == standard.MLT_NEW_BASE + 10
    assert standard.mlt_name_for_new_lag("1/10") == "f110"
    assert standard.mlt_name_for_new_lag("1/1") == "f101"
    assert standard.mlt_name_for_new_lag("1/9") == "f109"
    mlt_id = standard.mlt_id_for_new_lag("1/10")
    assert standard.lacp_key_for(mlt_id) == mlt_id
    assert standard.isid_for_new_service(695, standard.Environment.PROD) == PROD_ISID_695
    assert standard.classify_isid(2510695).note.startswith("legacy variant")
    with pytest.raises(standard.ConventionError):
        standard.isid_for_new_service(31, standard.Environment.PROD)
    with pytest.raises(standard.ConventionError):
        standard.mlt_id_for_new_lag("1/1/2")


# --------------------------------------------------------------------------
# through the command line, on the fixture captures
# --------------------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures"


def _run(tmp_path, *extra, plan="{ports: 52, uplinks: 4}"):
    raw = tmp_path / "raw"
    if not raw.exists():
        shutil.copytree(FIXTURES / "ers", raw / "old-ers")
        shutil.copytree(FIXTURES / "voss", raw / "old-voss")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*', 'core-*']\n"
                      f"plan: {plan}\n")
    out = tmp_path / f"out{len(list(tmp_path.glob('out*')))}"
    code = cli.main(["-c", str(config), "-s", "old-ers:ers", "-s", "old-voss:voss",
                     "--no-fabric", "--offline", str(raw), "--csv", "--no-excel",
                     "--plan", "--new-switch", "leaf-a,leaf-b", "-o", str(out), *extra])
    return code, next(out.glob("csv-*"))


def _rows(folder, name="cabling.csv"):
    with (folder / name).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_plan_prefills_the_cabling_sheet(tmp_path):
    code, csvs = _run(tmp_path)
    assert code in (0, 1)
    rows = {(r["Old switch"], r["Old port"]): r for r in _rows(csvs, "engineering.csv")}
    srv = rows[("old-voss", "2/1/1")]            # MLT 10, one link: a plain port
    # single-homed: from the top of the 48 access ports, never the 4 uplinks
    assert srv["NEW switch"] in ("leaf-a", "leaf-b")
    top_of_access = range(40, 48 + 1)
    assert int(srv["NEW port"].split("/")[1]) in top_of_access
    assert "single-homed" in srv["Plan note"]
    assert "one link" in srv["Plan note"]
    singles = [r for r in rows.values() if "single-homed" in r["Plan note"]]
    per_switch = [sum(r["NEW switch"] == s for r in singles) for s in ("leaf-a", "leaf-b")]
    assert abs(per_switch[0] - per_switch[1]) <= 1                # balanced (R4)
    uplink = rows[("old-ers", "49")]
    assert uplink["NEW port"] == ""
    assert uplink["Plan note"].startswith("not planned: uplink")
    assert {r["New switch"] for r in _rows(csvs, "plan.csv")} == {"leaf-a", "leaf-b"}
    # what does not move is on the sheet itself, with the reason
    assert uplink["Notes"].startswith("stays")
    assert not (csvs / "not_moved.csv").exists()


def test_a_changed_port_is_kept_when_planning_again(tmp_path):
    _, csvs = _run(tmp_path)
    rows = _rows(csvs)
    for row in rows:
        if (row["Old switch"], row["Old port"]) == ("old-voss", "2/1/1"):
            row["NEW switch"], row["NEW port"] = "leaf-b", "1/30"
    edited = tmp_path / "edited.csv"
    with edited.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    _, again = _run(tmp_path, "--pins", str(edited))
    moved = {(r["Old switch"], r["Old port"]): r for r in _rows(again, "engineering.csv")}
    assert (moved[("old-voss", "2/1/1")]["NEW switch"],
            moved[("old-voss", "2/1/1")]["NEW port"]) == ("leaf-b", "1/30")
    assert "pinned" in moved[("old-voss", "2/1/1")]["Plan note"]


def test_plan_needs_the_layout_and_the_new_switches(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("{}\n")
    base = ["-c", str(config), "-s", "x:ers", "--no-fabric", "--plan",
            "-o", str(tmp_path / "out")]
    assert cli.main([*base, "--new-switch", "a,b"]) == CONFIG_ERROR          # no layout
    assert cli.main([*base, "--new-ports", "52",
                     "--new-uplinks", "4"]) == CONFIG_ERROR  # no switches
    assert cli.main([*base, "--new-switch", "a,b", "--new-ports", "4",
                     "--new-uplinks", "4"]) == CONFIG_ERROR      # nothing left to plan


def test_a_planned_row_is_pending_until_done_is_ticked():
    rows = [cabling_sheet.CablingRow(old_switch="o", old_port="1", new_switch="n",
                                     new_port="1/1", done=True),
            cabling_sheet.CablingRow(old_switch="o", old_port="2", new_switch="n",
                                     new_port="1/2")]
    sheet = cabling_sheet.Sheet(rows=rows)
    report = verify.verify(sheet, [])
    by_port = {v.old_port: v for v in report.verdicts}
    assert by_port["2"].result == verify.PENDING
    assert by_port["2"].reasons == ["planned, not ticked Done yet"]
    assert by_port["1"].result == verify.FAIL                 # moved, switch not read
    rows[0].done = None                                        # nobody ticked anything:
    assert {v.result for v in verify.verify(cabling_sheet.Sheet(rows=rows), [])
            .verdicts} == {verify.FAIL}                        # read as before


def test_the_menu_plans_with_the_layout_it_asks_for(tmp_path):


    class Scripted(Console):
        def __init__(self, answers):
            super().__init__(file=io.StringIO())
            self.answers = list(answers)

        def input(self, prompt="", **kw):
            if not self.answers:
                raise EOFError
            return self.answers.pop(0)

    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "ers", raw / "old-ers")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n")
    s = menu.Session(config_path=config, cfg=load_config(config, require_fabric=False),
                     output_dir=tmp_path / "out", offline_dir=raw)
    s.all_targets = s.selected = [SwitchTarget("old-ers", "old-ers", Platform.ERS)]
    def creds(s, c):
        return Credentials("o", "o"), Credentials("o", "o")
    menu.action_collect(s, Scripted(["n", "y", "n"]), creds)
    # new switches, no AixBOMS export, plan? yes, 28 ports, 4 uplinks, no pins
    # the last answer runs out before the "already in service?" question,
    # which then takes its default: no, do not read the new switches
    menu.action_sheets(s, Scripted(["leaf-a,leaf-b", "", "y", "28", "4", ""]),
                       lambda _s, _c: (None, None))
    wb = load_workbook(next((tmp_path / "out").glob("migration-sheets-*.xlsx")))
    assert {"Cabling", "Engineering", "Plan", "Plan notes"} <= set(wb.sheetnames)
    assert not {"Port Info", "Not moved"} & set(wb.sheetnames)
    sheet = wb["Cabling"]
    header = [c.value for c in sheet[1]]
    ports = {r[header.index("NEW port")] for r in sheet.iter_rows(min_row=2, values_only=True)}
    assert "1/24" in ports
    assert s.cfg.plan.ports == MENU_PORTS


def test_a_planned_workbook_reads_back_only_its_cabling_rows(tmp_path):
    """'Not moved' and 'Verification' name old ports too; only Cabling counts."""

    audit = _ers_stack()
    assign_port_uids([audit])
    plan = _plan([audit])
    path = tmp_path / "planned.xlsx"
    write_excel([build_cabling([audit], ["leaf-a", "leaf-b"], plan),
                 build_engineering([audit], plan),
                 *build_plan_tables(plan),
                 build_verification(verify.VerifyReport())], path)
    sheet = cabling_sheet.load(path)
    keys = [(r.old_switch, r.old_port) for r in sheet.rows]
    assert len(keys) == len(set(keys))
    assert sheet.sheets_read == ["Cabling", "Engineering"]
    assert sheet.planned                       # the plan notes came from Engineering


def test_port_ids_from_the_pinned_sheet_survive_a_new_switch():
    """Council review: a switch added to the inventory shifted every later
    Port ID, including IDs already on a printed rack sheet."""

    first = _ers_stack()
    assign_port_uids([first])
    printed = {("ers-1", p.port): p.uid for p in first.ports}

    earlier = SwitchAudit("aaa-new", "aaa-new", Platform.ERS, reachable=True,
                          ports=[_port("1/1"), _port("1/2")])     # sorts first
    again = _ers_stack()
    assign_port_uids([earlier, again], keep=printed)
    assert {("ers-1", p.port): p.uid for p in again.ports} == printed
    top = max(int(uid[1:]) for uid in printed.values())
    assert [p.uid for p in earlier.ports] == [f"P{top + 1:04d}", f"P{top + 2:04d}"]


def test_a_pin_to_a_switch_outside_the_run_is_said_not_swallowed():
    """Only the switches on --new-switch get a config file, so a link pinned
    to another one was in no file at all, silently (council D16)."""
    stack = _ers_stack()
    port = next(p for p in stack.ports if p.usage == "IN USE" and p.mlt_id is None)
    plan = _plan([stack], pins={(stack.name, port.port): ("leaf-z", "1/30", None, "")})
    move = plan.move_for(stack.name, port.port)
    assert move is not None
    assert move.new_switch == "leaf-z"                 # kept as written
    assert any("leaf-z" in p and "no config file" in p for p in plan.problems)


def test_the_plan_says_which_modules_each_new_switch_needs():
    """The installer has to bring an optic for every fibre link that moves;
    copper needs nothing."""
    fibre = [_port(f"1/{n}", neighbor=f"srv-{n}", media="10GbSR",
                   transceiver="10GBASE-SR SFP+") for n in (1, 2, 3)]
    copper = _port("1/4", neighbor="ilo-1", media="100/1000BaseT")
    audit = SwitchAudit("sw", "sw", Platform.VOSS, reachable=True, ports=[*fibre, copper])
    fill, _notes = build_plan_tables(_plan([audit]))
    modules = {r[0]: r[fill.headers.index("Modules for its new ports")] for r in fill.rows}
    assert sorted(modules.values()) == ["1x 10GBASE-SR SFP+", "2x 10GBASE-SR SFP+"]
    assign_port_uids([audit])
    cab = build_cabling([audit], ["leaf-a", "leaf-b"], _plan([audit]))
    notes = {r[cab.headers.index("Old port")]: r[cab.headers.index("Notes")] for r in cab.rows}
    assert notes["1/1"] == "new port needs 10GBASE-SR SFP+"
    assert notes["1/4"] == ""


# a 28-port model: RJ45 1-16, SFP 17-24, uplinks 25-28
MIXED = P.Layout(ports=28, uplinks=4,
                 media={**dict.fromkeys(range(1, 17), "rj45"),
                        **dict.fromkeys(range(17, 29), "sfp")})


def _voss(*ports, name="sw"):
    return SwitchAudit(name, name, Platform.VOSS, reachable=True, ports=list(ports))


def test_the_cable_a_port_needs_is_read_from_its_media():
    assert PortState("1/1", media="1000BaseTX").cable == "rj45"
    assert PortState("1/1", media="10GbTX").cable == "rj45"
    assert PortState("1/1", media="100/1000BaseT").cable == "rj45"
    assert PortState("1/1", media="RJ45 (no module)").cable == "rj45"   # ERS gbic-info
    assert PortState("1/1", media="10GbSR").cable == "sfp"
    assert PortState("1/1", media="10GbTwinax").cable == "sfp"          # a DAC
    # a copper SFP module: the module goes with the end device, so an SFP port
    assert PortState("1/1", media="Gbic1000BaseT").cable == "sfp"
    assert PortState("1/1", media="Gbic1000BaseT").plug == "Gbic1000BaseT"
    assert PortState("1/1", transceiver="1000BASE-T").cable == "sfp"
    assert PortState("1/1", media="40GbNone").cable == ""               # empty cage
    assert PortState("1/1").cable == ""                                 # ERS: not read
    assert PortState("1/1", media="1000BaseTX").plug == ""


def test_a_mixed_model_puts_each_link_on_a_port_that_takes_its_cable():
    fibre = [_port(f"1/{n}", neighbor=f"srv-{n}", media="10GbSR",
                   transceiver="10GBASE-SR SFP+") for n in (1, 2)]
    copper = [_port(f"1/{n}", neighbor=f"pc-{n}", media="1000BaseTX") for n in (3, 4)]
    lag = [_port(f"1/{n}", mlt=5, media="10GbSR") for n in (5, 6)]
    audit = _voss(*fibre, *copper, *lag)
    audit.mlts = [MltState(5, "esx", members=["1/5", "1/6"])]
    plan = _plan([audit], layout=MIXED)
    where = _where(plan)
    # single-homed fibre from the top of the SFP ports, copper from the top of RJ45
    assert {where[("sw", "1/1")][1], where[("sw", "1/2")][1]} == {"1/24"}
    assert {where[("sw", "1/3")][1], where[("sw", "1/4")][1]} == {"1/16"}
    # a fibre MLT from the bottom of the SFP ports, the MLT id of that port
    assert where[("sw", "1/5")] == ("leaf-a", "1/17", 417)
    assert where[("sw", "1/6")] == ("leaf-b", "1/17", 417)
    assert not plan.hints
    assert not plan.problems


def test_a_copper_sfp_keeps_its_module_unless_pinned_on_rj45():
    """The module is bound to the end device: a copper SFP gets an SFP port and
    the same module. Pinned by hand onto an RJ45 port it needs none."""
    audit = _voss(_port("1/1", neighbor="ilo", media="Gbic1000BaseT"),
                  _port("1/2", neighbor="kvm", media="Gbic1000BaseT"))
    plan = _plan([audit], layout=MIXED, pins={("sw", "1/2"): ("leaf-b", "1/5", None, "")})
    moves = {m.link.old_port: m for m in plan.moves}
    assert moves["1/1"].new_port == "1/24"
    assert plan.module_for(moves["1/1"]) == "Gbic1000BaseT"
    assert plan.module_for(moves["1/2"]) == ""
    assert not plan.problems           # a copper module's device on RJ45 is fine
    fill, _ = build_plan_tables(plan)
    assert fill.headers[fill.headers.index("Free") + 1] == "Free by media"
    by_media = {r[0]: r[fill.headers.index("Free by media")] for r in fill.rows}
    assert by_media == {"leaf-a": "RJ45 16, SFP 7", "leaf-b": "RJ45 15, SFP 8"}


def test_full_sfp_ports_are_no_room_not_a_copper_port():
    fibre = [_port(f"1/{n}", neighbor=f"srv-{n}", media="10GbSR") for n in range(1, 18)]
    plan = _plan([_voss(*fibre)], layout=MIXED)
    assert len(plan.moves) == 16                         # 8 SFP ports on each peer
    assert all(MIXED.media[int(m.new_port.split("/")[1])] == "sfp" for m in plan.moves)
    [over] = plan.overflow
    assert over.reason == "no room: single-homed, no free SFP port"


def test_full_rj45_ports_say_a_copper_module_would_do():
    copper = [_port(f"1/{n}", neighbor=f"pc-{n}", media="1000BaseTX") for n in range(1, 34)]
    plan = _plan([_voss(*copper)], layout=MIXED)
    [over] = plan.overflow
    assert "no free RJ45 port" in over.reason
    assert "1000BASE-T module" in over.reason


def test_unknown_media_is_planned_as_copper_and_said_once():
    plan = _plan([_ers_stack()], layout=MIXED)
    assert all(MIXED.media[int(m.new_port.split("/")[1])] == "rj45" for m in plan.moves)
    [hint] = [h for h in plan.hints if "media" in h]
    assert hint.startswith(f"{len(plan.moves)} link(s) from ers-1")
    # without plan.media nothing is said: the model takes any cable
    assert not [h for h in _plan([_ers_stack()]).hints if "media" in h]


def test_a_fibre_link_pinned_on_a_copper_port_is_a_problem():
    audit = _voss(_port("1/1", neighbor="srv", media="10GbSR"))
    plan = _plan([audit], layout=MIXED, pins={("sw", "1/1"): ("leaf-a", "1/3", None, "")})
    assert plan.moves[0].new_port == "1/3"                       # kept as written
    assert plan.problems == ["sw 1/1: SFP link pinned on leaf-a 1/3, an RJ45 port"]


def test_a_mixed_layout_must_cover_every_access_port():
    with pytest.raises(ValueError, match=r"port\(s\) 17-24 take"):
        P.Layout(ports=28, uplinks=4, media=dict.fromkeys(range(1, 17), "rj45"))
    with pytest.raises(ValueError, match="names port 29"):
        P.Layout(ports=28, uplinks=4, media=dict.fromkeys(range(1, 31), "rj45"))


def test_plan_media_from_the_config_reaches_the_sheet(tmp_path):
    """The fixtures' live links are copper or report no media (ERS; the
    channelized VOSS 2/1/1): on a model with RJ45 1-24 and SFP 25-48 they all
    land on 1-24, and the plan notes say once which are assumed copper."""
    code, csvs = _run(tmp_path, plan="{ports: 52, uplinks: 4, "
                                     "media: {rj45: 1-24, sfp: 25-52}}")
    assert code in (0, 1)
    planned = [r for r in _rows(csvs, "engineering.csv") if r["NEW port"]]
    assert planned
    assert all(int(r["NEW port"].split("/")[1]) <= 24 for r in planned)
    notes = [r["Note"] for r in _rows(csvs, "plan_notes.csv")]
    assert any(n.endswith("move those rows in the sheet") and "from old-ers" in n
               for n in notes)
    assert "Free by media" in _rows(csvs, "plan.csv")[0]


def test_plan_media_must_fit_the_layout_given_on_the_command_line(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("plan: {media: {rj45: 1-48, sfp: 49-52}}\n")
    assert cli.main(["-c", str(config), "-s", "x:ers", "--no-fabric", "--plan",
                     "--new-switch", "a,b", "--new-ports", "28", "--new-uplinks", "4",
                     "-o", str(tmp_path / "out")]) == CONFIG_ERROR


def _pack_list(ws):
    """The rows under 'Modules to bring' as {header: value} dicts."""
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    start = next(i for i, r in enumerate(rows) if r[0] == "Modules to bring")
    header = rows[start + 1]
    cols = [i for i, h in enumerate(header) if h]
    return [{header[i]: r[i] for i in cols} for r in rows[start + 2:] if any(r)]


def test_the_cabling_tab_ends_with_the_modules_to_bring(tmp_path):
    """The installer packs from paper: which module, how many, for which new
    switch, and for which rows. Links nobody read the media of are counted
    too, so the list is never quietly short."""
    fibre = [_port(f"1/{n}", neighbor=f"srv-{n}", media="10GbSR",
                   transceiver="10GBASE-SR SFP+") for n in (1, 2, 3)]
    dac = _port("1/4", neighbor="nas", media="10GbTwinax")
    copper = _port("1/5", neighbor="ilo-1", media="1000BaseTX")
    unused = _port("1/6", usage="UNUSED", media="10GbSR", transceiver="10GBASE-LR SFP+")
    voss = _voss(*fibre, dac, copper, unused)
    ers = SwitchAudit("ers", "ers", Platform.ERS, reachable=True,
                      ports=[_port("1/1", neighbor="pdu")])
    assign_port_uids([voss, ers])
    plan = _plan([voss, ers], layout=MIXED)
    cab = build_cabling([voss, ers], ["leaf-a", "leaf-b"], plan)
    path = tmp_path / "sheet.xlsx"
    write_excel([cab, build_engineering([voss, ers], plan)], path)
    ws = load_workbook(path)["Cabling"]
    pack = _pack_list(ws)
    assert [(r["Count"], r["Module"], r["NEW switch"], r["Port IDs"]) for r in pack] == [
        (1, "10GBASE-SR SFP+", "leaf-a", "P0003"),
        (2, "10GBASE-SR SFP+", "leaf-b", "P0002, P0004"),
        (3, "10GBASE-SR SFP+ - in all", None, None),
        (1, "10GbTwinax", "leaf-a", "P0005"),
        (1, "unknown - the old switch did not report the port media: look at the cable",
         "leaf-a", "P0001"),
    ]
    # the block prints on a page of its own and is not read back as links
    assert ws.row_breaks.brk[-1].id == len(cab.rows) + 1
    assert len(cabling_sheet.load(path).rows) == len(cab.rows)


def test_without_modules_the_pack_list_says_so():
    audit = _voss(_port("1/1", neighbor="pc", media="1000BaseTX"))
    cab = build_cabling([audit], ["leaf-a", "leaf-b"], _plan([audit], layout=MIXED))
    assert cab.summary == [[0, "none - every link that moves is on a fixed copper port",
                            "", "", ""]]


def test_port_ids_are_written_as_ranges():
    assert id_ranges(["P0003", "P0001", "P0002", "P0007", "P0009", "P0010"]) == \
        "P0001-P0003, P0007, P0009-P0010"


def test_a_pin_to_a_port_the_model_does_not_have_is_named_not_a_crash():
    """The NEW port cell is typed by hand, so '1/0' and '1/99' arrive here. On a
    mixed-media layout '1/0' used to raise KeyError and lose the whole plan; on
    a plain one it was booked as a planned port that does not exist."""
    audit = _voss(_port("1/1", neighbor="srv", media="10GbSR"))
    for layout in (LAYOUT, MIXED):
        for bad in ("1/0", "1/99", "2/5"):
            plan = _plan([audit], layout=layout, pins={("sw", "1/1"): ("leaf-a", bad, None, "")})
            move = plan.move_for("sw", "1/1")
            assert move is not None
            assert move.new_port == bad                  # kept as written
            assert any("not a port of the new model" in p for p in plan.problems), (layout, bad)
            assert "not a port of this layout" in move.note
            # not booked against the pair: nobody knows whether that port exists
            assert [f.pinned for f in plan.fill] == [0, 0]


def test_a_pin_onto_an_uplink_port_is_not_booked_as_an_access_port():
    """The last N ports are the fabric uplinks. A pin onto one is flagged, and
    it must not be subtracted from the access-port budget: Free was one low."""
    audit = _voss(_port("1/1", neighbor="srv"))
    plan = _plan([audit], pins={("sw", "1/1"): ("leaf-a", "1/26", None, "")})
    leaf_a = next(f for f in plan.fill if f.name == "leaf-a")
    assert "uplink port" in plan.move_for("sw", "1/1").note
    assert leaf_a.pinned == 0
    assert leaf_a.free == ACCESS_PORTS
    # the port is still taken: a second pin onto it is caught
    again = _plan([audit, _voss(_port("1/1", neighbor="srv2"), name="sw2")],
                  pins={("sw", "1/1"): ("leaf-a", "1/26", None, ""),
                        ("sw2", "1/1"): ("leaf-a", "1/26", None, "")})
    assert any("planned twice" in p for p in again.problems)


# --- which model the plan assumed (REVIEW.md's first recommendation) ----------

def test_the_plan_notes_say_which_model_every_new_switch_was_planned_as():
    """D30 plans ONE layout onto every switch of a run, and that is the right
    decision - but it was silent. A run that mixes a 24-port and a 48-port leaf
    plans servers onto ports the smaller one has not got, and `--preflight`
    only catches it after this sheet is printed."""
    audit = SwitchAudit("sw", "sw", Platform.VOSS, reachable=True,
                        ports=[_port("1/1", neighbor="srv-1")])
    _fill, notes = build_plan_tables(_plan([audit]))

    assumed = [row for row in notes.rows if row[0] == "assumed"]
    assert len(assumed) == 1
    note = assumed[0][1]
    assert "leaf-a, leaf-b" in note              # to which switches, by name
    assert "28 port(s)" in note                  # LAYOUT
    assert "last 4" in note
    assert "24 access port(s)" in note
    assert "plan.ports" in note                  # where to change it
    assert "DIFFERENT" in note                   # and what it would cost


def test_the_assumption_is_the_first_thing_on_the_plan_notes():
    """It frames every row under it: a problem read without knowing which
    model was assumed is a problem read half way."""
    audit = SwitchAudit("sw", "sw", Platform.VOSS, reachable=True,
                        ports=[_port("1/1", neighbor="srv-1")])
    _fill, notes = build_plan_tables(_plan([audit], switches=("leaf-z",)))

    assert notes.rows[0][0] == "assumed"
    assert "leaf-z" in notes.rows[0][1]


def test_a_mixed_media_model_says_where_the_rj45_sfp_split_came_from():
    audit = SwitchAudit("sw", "sw", Platform.VOSS, reachable=True,
                        ports=[_port("1/1", neighbor="srv-1")])
    layout = P.Layout(ports=8, uplinks=2,
                      media={1: P.RJ45, 2: P.RJ45, 3: P.SFP, 4: P.SFP,
                             5: P.SFP, 6: P.SFP})
    _fill, notes = build_plan_tables(_plan([audit], layout=layout))

    assert "plan.media" in notes.rows[0][1]
