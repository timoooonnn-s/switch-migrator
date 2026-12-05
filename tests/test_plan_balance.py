"""Which new PAIR an attachment lands on (R22, answered 2026-11-30).

Both placement functions used to walk the pairs in order and return on the
first that fits, so pair 1 was filled to capacity before pair 2 saw a single
link - 40 links onto two pairs of 24-port leaves gave 20/20/0/0. R8 had
authorised that, but R8 was answered when the shape was still "a move with
consolidation", and nobody buys a second pair so the first can run at 83%.

The user's rule: four old switches replaced by two new pairs put half on each
pair, and the halves follow the RACKS - an installer walks one rack at a time,
and a new leaf should be cabled from the ports nearest it.
"""

import pytest

from switch_migrator import plan as P
from switch_migrator.models import (
    IstState,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanInfo,
)

LAYOUT = P.Layout(ports=28, uplinks=4)      # 24 access ports per switch
ACCESS = 24
BVLAN = 4051
TWO_PAIRS = ["leaf-1a", "leaf-1b", "leaf-9a", "leaf-9b"]


def _old(name: str, host: str, *, peer: tuple[str, str] | None = None,
         singles: int = 0, lags: int = 0) -> SwitchAudit:
    """An old switch with `singles` plain server ports and `lags` SMLT legs.

    With `peer` = (its host, its name) it also carries the vIST, named like
    the real production one and recognised only by its SPB B-VLAN - so these
    fixtures exercise the pairing that `_set_locations` reads.
    """
    ports, mlts = [], []
    for i in range(1, singles + 1):
        ports.append(PortState(port=f"1/{i}", oper_up=True, usage="IN USE",
                               lldp_neighbor=f"srv-{name}-{i}"))
    for k in range(lags):
        mlt_id = 10 + k
        members = [f"1/{singles + 2 * k + 1}", f"1/{singles + 2 * k + 2}"]
        for member in members:
            ports.append(PortState(port=member, oper_up=True, usage="IN USE",
                                   mlt_id=mlt_id, lacp=True,
                                   lldp_neighbor=f"lag-{name}-{k}"))
        mlts.append(MltState(mlt_id, f"lag{k}", members=members, lacp=True,
                             smlt_id=mlt_id, admin="smlt", current="smlt"))
    ist = None
    if peer is not None:
        peer_host, peer_name = peer
        ports.append(PortState(port="1/23", oper_up=True, usage="IN USE",
                               mlt_id=99, lldp_neighbor=peer_name))
        mlts.append(MltState(99, f"MLT099.{name}", members=["1/23"],
                             admin="norm", current="norm", vlans=[BVLAN]))
        ist = IstState(enabled=True, peer_ip=peer_host, vlan=31, session_up=True)
    return SwitchAudit(name, host, Platform.VOSS, reachable=True, ports=ports,
                       mlts=mlts, ist=ist,
                       vlans=[VlanInfo(BVLAN, "BVLAN-1", vlan_type="spbm-bvlan")])


def _two_old_pairs(singles: int = 8, lags: int = 2) -> list[SwitchAudit]:
    return [
        _old("rack1-a", "10.0.0.1", peer=("10.0.0.2", "rack1-b"),
             singles=singles, lags=lags),
        _old("rack1-b", "10.0.0.2", peer=("10.0.0.1", "rack1-a"),
             singles=singles, lags=lags),
        _old("rack9-a", "10.0.9.1", peer=("10.0.9.2", "rack9-b"),
             singles=singles, lags=lags),
        _old("rack9-b", "10.0.9.2", peer=("10.0.9.1", "rack9-a"),
             singles=singles, lags=lags),
    ]


def _used(plan: P.MigrationPlan) -> dict[str, int]:
    return {f.name: f.dual + f.single + f.pinned for f in plan.fill}


def _olds_per_new(plan: P.MigrationPlan) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for move in plan.moves:
        out.setdefault(move.new_switch, set()).add(move.link.old_switch)
    return out


# --- the headline ------------------------------------------------------------

def test_two_pairs_get_half_the_work_each():
    plan = P.make_plan(_two_old_pairs(), TWO_PAIRS, LAYOUT)
    used = _used(plan)
    assert not plan.overflow
    assert len(set(used.values())) == 1, (
        f"every new switch must carry the same share, got {used}")
    assert sum(used.values()) == len(plan.moves)


def test_one_pair_of_old_switches_does_not_get_spread_over_both_new_pairs():
    """Half the point of balancing is locality: the devices that hung off one
    old pair sat in one row of racks and belong on one new pair, or an
    installer walks the hall twice per cable."""
    plan = P.make_plan(_two_old_pairs(), TWO_PAIRS, LAYOUT)
    per_new = _olds_per_new(plan)
    assert set(per_new) == set(TWO_PAIRS), per_new
    first = per_new["leaf-1a"] | per_new["leaf-1b"]
    second = per_new["leaf-9a"] | per_new["leaf-9b"]
    assert not first & second, (
        f"the two old pairs must not share a new pair: {first} / {second}")
    assert len(first) == len(second) == 2


def test_an_smlt_still_lands_on_the_same_port_and_mlt_id_on_both_peers():
    """Balancing chooses the pair; everything inside a pair is untouched."""
    plan = P.make_plan(_two_old_pairs(singles=4, lags=1), TWO_PAIRS, LAYOUT)
    for a, b in (("rack1-a", "rack1-b"), ("rack9-a", "rack9-b")):
        left = plan.move_for(a, "1/5")
        right = plan.move_for(b, "1/5")
        assert left is not None
        assert right is not None
        assert left.new_switch != right.new_switch
        assert left.new_port == right.new_port
        assert left.new_mlt_id == right.new_mlt_id is not None


# --- the cases that must not change ------------------------------------------

def test_one_new_pair_is_unchanged():
    audits = _two_old_pairs(singles=4, lags=1)
    plan = P.make_plan(audits, ["leaf-a", "leaf-b"], LAYOUT)
    assert not plan.overflow
    assert {f.name for f in plan.fill} == {"leaf-a", "leaf-b"}
    assert not any("split evenly" in h for h in plan.hints)


def test_an_odd_number_of_new_switches_is_left_alone():
    """The last 'pair' is half a pair: rotating the name list would re-pair it
    wrongly, so balancing stands down and `make_plan`'s own problem stands."""
    audits = _two_old_pairs(singles=4, lags=1)
    plan = P.make_plan(audits, ["leaf-a", "leaf-b", "leaf-c"], LAYOUT)
    assert any("has no peer" in p for p in plan.problems), plan.problems
    assert not plan.overflow


def test_nothing_that_used_to_fit_overflows():
    """The share is a preference, not a cap: a locality group bigger than its
    share still falls through to the other pairs."""
    lopsided = [
        _old("big-a", "10.0.0.1", peer=("10.0.0.2", "big-b"),
             singles=22),
        _old("big-b", "10.0.0.2", peer=("10.0.0.1", "big-a"),
             singles=22),
        _old("small-a", "10.0.9.1", peer=("10.0.9.2", "small-b"),
             singles=2),
        _old("small-b", "10.0.9.2", peer=("10.0.9.1", "small-a"),
             singles=2),
    ]
    plan = P.make_plan(lopsided, TWO_PAIRS, LAYOUT)
    assert not plan.overflow, [n.reason for n in plan.overflow]
    assert len(plan.moves) == 48


def test_the_plan_is_still_deterministic():
    """D2: the same input gives the same plan, or a pinned re-plan is a lie."""
    audits = _two_old_pairs()
    first = P.make_plan(audits, TWO_PAIRS, LAYOUT)
    second = P.make_plan(_two_old_pairs(), TWO_PAIRS, LAYOUT)
    assert ([(m.link.key, m.new_switch, m.new_port) for m in first.moves]
            == [(m.link.key, m.new_switch, m.new_port) for m in second.moves])


# --- where AixBOMS plugs in --------------------------------------------------

def test_the_allocator_balances_on_the_location_it_is_given():
    """`Link.location` is the hook the AixBOMS importer writes through, and the
    allocator reads nothing else: an end device's real rack beats the
    inference from the old vIST pair, which is only right while the new leaves
    go where the old ones were.

    Here the two old pairs are interleaved on the floor - half of each sits in
    hall 1 and half in hall 9 - so a split that followed the old switches
    would send every installer down both halls.
    """
    audits = _two_old_pairs(singles=8, lags=0)
    atts, not_moved, _ = P.attachments(audits)
    for att in atts:
        for link in att.links:
            number = int(link.old_port.split("/")[1])
            link.location = "hall-1" if number <= 4 else "hall-9"

    plan = P.allocate(atts, TWO_PAIRS, LAYOUT)
    plan.not_moved = not_moved + plan.not_moved
    assert not plan.overflow

    halls: dict[str, set[str]] = {}
    for move in plan.moves:
        number = int(move.link.old_port.split("/")[1])
        halls.setdefault("hall-1" if number <= 4 else "hall-9", set()).add(
            move.new_switch)
    assert halls["hall-1"] == {"leaf-1a", "leaf-1b"}, halls
    assert halls["hall-9"] == {"leaf-9a", "leaf-9b"}, halls
    # and it is still an even split, because the halls are the same size
    used = _used(plan)
    assert len(set(used.values())) == 1, used


def test_the_old_pair_is_the_location_when_nothing_better_is_known():
    audits = _two_old_pairs(singles=4, lags=0)
    atts, _, _ = P.attachments(audits)
    by_switch = {link.old_switch: link.location
                 for att in atts for link in att.links}
    assert by_switch["rack1-a"] == by_switch["rack1-b"] == "rack1-a/rack1-b"
    assert by_switch["rack9-a"] == by_switch["rack9-b"] == "rack9-a/rack9-b"


def test_an_unpaired_old_switch_is_its_own_location():
    audits = [_old("lonely", "10.0.0.1", singles=3)]
    atts, _, _ = P.attachments(audits)
    assert {link.location for att in atts for link in att.links} == {"lonely"}


# --- the hint ----------------------------------------------------------------

def test_the_split_is_reported_so_a_human_can_check_the_floor_plan():
    plan = P.make_plan(_two_old_pairs(), TWO_PAIRS, LAYOUT)
    hint = next((h for h in plan.hints if "split evenly" in h), None)
    assert hint is not None, plan.hints
    assert "leaf-1a + leaf-1b" in hint
    assert "rack1-a, rack1-b" in hint
    assert "floor plan" in hint


@pytest.mark.parametrize(("singles", "lags"), [(8, 2), (12, 0), (0, 4), (20, 2)])
def test_the_halves_stay_within_one_port_of_each_other(singles, lags):
    plan = P.make_plan(_two_old_pairs(singles, lags), TWO_PAIRS, LAYOUT)
    used = _used(plan)
    first = used["leaf-1a"] + used["leaf-1b"]
    second = used["leaf-9a"] + used["leaf-9b"]
    assert abs(first - second) <= 1, used


# --- which rack is next to which (R24, answered 2026-12-04) ------------------
#
# The data centre is a table: `<room>.<row><position>`, the letters are the ROW
# of racks and the number the position along it. The engineer's rule: "near
# each other in the U* row is more important than the numbers". These pin that
# the walk follows the rows, and that it does not depend on every number being
# written with two digits.

def _order(*locations: str) -> list[str]:
    return sorted(locations, key=P._location_key)


def test_the_row_letter_is_read_before_the_number():
    assert _order("zx-31.ub01", "zx-31.ua17", "zx-31.ua01") == [
        "zx-31.ua01", "zx-31.ua17", "zx-31.ub01"]


def test_a_rack_number_without_its_leading_zero_still_sorts_along_its_row():
    """The one thing a plain string sort gets wrong: `ua2` after `ua10`, which
    would split the row at whichever rack somebody typed short."""
    assert _order("zx-31.ua10", "zx-31.ua2", "zx-31.ua1") == [
        "zx-31.ua1", "zx-31.ua2", "zx-31.ua10"]
    assert sorted(["zx-31.ua10", "zx-31.ua2"]) == ["zx-31.ua10", "zx-31.ua2"]


def test_the_racks_the_real_export_names_walk_row_by_row():
    assert _order("zx-31.ul12", "zx-31.ue05", "zx-31.uh03", "zx-31.ul06",
                  "zx-31.uf10") == [
        "zx-31.ue05", "zx-31.uf10", "zx-31.uh03", "zx-31.ul06", "zx-31.ul12"]


def test_zx_s_two_tables_stay_whole():
    """ZX is ua-uf 01-15 and ug-ul 01-17. Row order keeps each table
    contiguous on its own, with nothing in the code about the split."""
    first = [f"zx-31.u{row}{n:02d}" for row in "abcdef" for n in (1, 15)]
    second = [f"zx-31.u{row}{n:02d}" for row in "ghijkl" for n in (1, 17)]
    walk = _order(*(second + first))
    assert walk == first + second


def test_two_rooms_never_interleave():
    """The room is the leading component, so a walk finishes one room before
    starting the next even when both use the same row letters."""
    assert _order("zx-31.ua01", "gx-14.ub17", "gx-14.ua01", "zx-31.ub17") == [
        "gx-14.ua01", "gx-14.ub17", "zx-31.ua01", "zx-31.ub17"]


def test_a_group_nothing_placed_sorts_first():
    """Unchanged from the plain string sort: no location is the empty string,
    and those groups are offered the first pair."""
    assert _order("zx-31.ua01", "", "rack1-a/rack1-b")[0] == ""


def test_the_pair_split_follows_the_rows_not_the_spelling():
    """End to end, through `--aixboms` locations: four old pairs at ua2, ua10,
    ua11 and ub1. Walked by row, the ua racks fill the first new pair; sorted
    as text, `ua2` would fall after `ua11` and cross to the second."""
    audits = [
        s for i, rack in enumerate(("ua2", "ua10", "ua11", "ub1"), start=1)
        for s in (_old(f"{rack}-a", f"10.0.{i}.1",
                       peer=(f"10.0.{i}.2", f"{rack}-b"), singles=6),
                  _old(f"{rack}-b", f"10.0.{i}.2",
                       peer=(f"10.0.{i}.1", f"{rack}-a"), singles=6))
    ]
    locations = {(a.name, p.port): f"zx-31.{a.name.rsplit('-', 1)[0]}"
                 for a in audits for p in a.ports}
    plan = P.make_plan(audits, TWO_PAIRS, LAYOUT, locations=locations)
    assert not plan.overflow, plan.overflow
    rows = {}
    for move in plan.moves:
        rows.setdefault(move.link.location, set()).add(move.new_switch)
    first = {"leaf-1a", "leaf-1b"}
    assert rows["zx-31.ua2"] <= first, rows
    assert rows["zx-31.ua10"] <= first, rows
    assert rows["zx-31.ub1"] <= {"leaf-9a", "leaf-9b"}, rows
