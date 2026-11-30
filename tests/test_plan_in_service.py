"""A new switch that is already running, with devices plugged into it (R23).

The planner's model was a new switch fresh from ZTP: 24 empty access ports,
filled from port 1 up. The person who runs the windows does it the other way
sometimes - *"we move stuff from old switches to new switches, but the new
switches are already running and have shit plugged in already"* - and then a
sheet that starts at port 1 sends an installer to a port with a cable in it.

`--preflight` already warns about exactly this, per port, but it runs after the
sheet is printed and the only fix then is a human re-planning with `--pins`.
"""

import shutil

from captures import capture_set
from switch_migrator import cli, usage
from switch_migrator import plan as P
from switch_migrator.models import MltState, Platform, PortState, SwitchAudit

LAYOUT = P.Layout(ports=28, uplinks=4)      # 24 access ports
ACCESS = 24
PAIR = ["leaf-a", "leaf-b"]


def _old(singles: int = 0, lags: int = 0) -> SwitchAudit:
    """An old switch with `singles` plain server ports and `lags` SMLT legs.

    Both shapes are here because they are placed from opposite ends: a
    dual-homed LAG from port 1 up, a single-homed link from the last access
    port down. An occupied port has to be skipped by both.
    """
    ports, mlts = [], []
    for i in range(1, singles + 1):
        ports.append(PortState(port=f"1/{i}", oper_up=True, usage="IN USE",
                               lldp_neighbor=f"srv-{i}"))
    for k in range(lags):
        mlt_id = 10 + k
        members = [f"1/{singles + 2 * k + 1}", f"1/{singles + 2 * k + 2}"]
        for member in members:
            ports.append(PortState(port=member, oper_up=True, usage="IN USE",
                                   mlt_id=mlt_id, lacp=True,
                                   lldp_neighbor=f"lag-{k}"))
        mlts.append(MltState(mlt_id, f"lag{k}", members=members, lacp=True,
                             smlt_id=mlt_id, admin="smlt", current="smlt"))
    return SwitchAudit(name="gx-01", host="gx-01", platform=Platform.VOSS,
                       reachable=True, ports=ports, mlts=mlts)


def _plan(audits, in_use=None, switches=PAIR):
    return P.make_plan(audits, list(switches), LAYOUT,
                       P.Placement(in_use=in_use or {}))


def _ports_on(plan, switch):
    return sorted((m.new_port for m in plan.moves if m.new_switch == switch),
                  key=lambda p: int(p.split("/")[-1]))


def test_without_a_reading_nothing_changes() -> None:
    """A plan has to work with no connection to the new switches, so an empty
    `in_use` is the old behaviour exactly: dual-homed from port 1 up,
    single-homed from the last access port down."""
    plan = _plan([_old(singles=2, lags=1)])
    assert _ports_on(plan, "leaf-a") == ["1/1", "1/24"]
    assert _ports_on(plan, "leaf-b") == ["1/1", "1/24"]
    assert [f.occupied for f in plan.fill] == [0, 0]
    assert not [h for h in plan.hints if "in service" in h]


def test_a_port_with_a_device_on_it_is_not_planned_onto() -> None:
    """Both ends: the LAG starts above the occupied bottom ports, the single
    link lands below the occupied top one."""
    plan = _plan([_old(singles=2, lags=1)],
                 in_use={"leaf-a": {"1/1", "1/2", "1/24"}})
    # the LAG starts above the busy bottom ports, the single lands below the
    # busy top one - and leaf-b, which has nothing on it, is untouched
    assert _ports_on(plan, "leaf-a") == ["1/3", "1/23"]
    assert _ports_on(plan, "leaf-b") == ["1/3", "1/24"]

    fill = {f.name: f for f in plan.fill}
    assert fill["leaf-a"].occupied == 3
    assert fill["leaf-a"].free == ACCESS - 3 - 2      # occupied, plus the two moved
    assert fill["leaf-b"].occupied == 0


def test_the_plan_says_which_switches_it_planned_around() -> None:
    plan = _plan([_old(singles=2)], in_use={"leaf-a": {"1/1"}, "leaf-b": set()})
    (hint,) = [h for h in plan.hints if "in service" in h]
    assert "leaf-a (1 port(s))" in hint
    assert "leaf-b" not in hint                       # read, and nothing on it


def test_a_new_switch_that_was_not_read_is_named_as_unknown() -> None:
    """Silence about a switch nobody could read must not read as 'it is empty'."""
    plan = _plan([_old(singles=2)], in_use={"leaf-a": {"1/1"}})
    (hint,) = [h for h in plan.hints if "was not read" in h]
    assert "leaf-b" in hint
    assert "--preflight" in hint


def test_a_dual_homed_lag_keeps_the_same_port_number_on_both_peers() -> None:
    """The pair rule is unchanged: an occupied port on ONE peer moves the whole
    run, rather than letting the two legs land on different numbers."""
    plan = _plan([_old(lags=1)], in_use={"leaf-a": {"1/1"}})
    by_switch = {m.new_switch: m.new_port for m in plan.moves}
    assert set(by_switch) == {"leaf-a", "leaf-b"}
    assert by_switch["leaf-a"] == by_switch["leaf-b"] != "1/1"


def test_an_occupied_port_outside_the_access_range_is_ignored() -> None:
    """The last four ports are the fabric uplinks and were never plannable, so
    a device on one of them changes nothing and must not be double-counted."""
    plan = _plan([_old(singles=2)], in_use={"leaf-a": {"1/25", "1/28", "2/1"}})
    assert [f.occupied for f in plan.fill] == [0, 0]
    assert _ports_on(plan, "leaf-a") == ["1/24"]


def test_what_counts_as_in_use_is_what_preflight_warns_about() -> None:
    """One rule for both, so the sheet and the preflight cannot disagree."""
    audit = SwitchAudit(
        name="leaf-a", host="leaf-a", platform=Platform.VOSS, reachable=True,
        ports=[PortState(port="1/1", oper_up=True, lldp_neighbor="srv-9"),
               PortState(port="1/2", oper_up=False),
               PortState(port="1/3", oper_up=False, macs=["00:11:22:33:44:55"]),
               PortState(port="1/5", oper_up=False)])
    audit.port_isid_rows = [{"port": "1/4", "isid": 2500695, "vlan": 695}]
    audit.auto_sense = {"1/5": "UP-DATA"}

    assert usage.ports_in_use(audit) == {"1/1", "1/3", "1/4", "1/5"}


def test_the_verb_reads_the_new_switches_and_plans_around_them(
        tmp_path, capsys) -> None:
    """End to end: `--read-new-switch` reads them, the plan keeps off what is
    in use, and the Plan notes say which switch it planned around."""
    raw = tmp_path / "raw"
    for name in ("gx-01", "leaf-a", "leaf-b"):
        shutil.copytree(capture_set("voss"), raw / name)
    (tmp_path / "config.yaml").write_text("{}\n")
    out = tmp_path / "out"
    rc = cli.main([
        "-c", str(tmp_path / "config.yaml"), "--no-fabric", "--offline", str(raw),
        "-s", "gx-01:voss", "-o", str(out), "--no-excel", "--csv",
        "--migration-sheets", "--plan", "--new-switch", "leaf-a,leaf-b",
        "--new-ports", "28", "--new-uplinks", "4", "--read-new-switch",
    ])
    captured = capsys.readouterr()
    printed = captured.out + captured.err      # the run's own console is stderr
    assert rc in (0, 1), printed

    assert "--read-new-switch: reading leaf-a, leaf-b" in printed
    # the fixture has links on it, so both new switches come back busy
    assert "leaf-a: " in printed
    notes = next(iter((out).rglob("*plan-notes*.csv")), None)
    text = notes.read_text() if notes else printed
    assert "already in service" in text


def test_a_new_switch_that_cannot_be_read_does_not_stop_the_plan(
        tmp_path, capsys) -> None:
    """The plan must work with no connection to the new switches. Offline with
    no folder for them is exactly that case."""
    raw = tmp_path / "raw"
    shutil.copytree(capture_set("voss"), raw / "gx-01")
    (tmp_path / "config.yaml").write_text("{}\n")
    out = tmp_path / "out"
    rc = cli.main([
        "-c", str(tmp_path / "config.yaml"), "--no-fabric", "--offline", str(raw),
        "-s", "gx-01:voss", "-o", str(out), "--no-excel", "--csv",
        "--migration-sheets", "--plan", "--new-switch", "leaf-a,leaf-b",
        "--new-ports", "28", "--new-uplinks", "4", "--read-new-switch",
    ])
    captured = capsys.readouterr()
    printed = captured.out + captured.err      # the run's own console is stderr
    assert rc in (0, 1), printed
    assert "could not be read" in printed
    assert "planning without it" in printed
    assert list((out).rglob("*cabling*.csv")), "the sheet was written anyway"
