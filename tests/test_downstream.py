"""A downstream switch is flagged, and planned like anything else (R6).

The user's answer, 2026-11-30: *"Flag them, same placement."* So the test is in
two halves - the mark appears, and the placement does not change.
"""

from __future__ import annotations

from switch_migrator import plan as P
from switch_migrator import usage
from switch_migrator.config import Config, SshSettings
from switch_migrator.models import Platform, PortState, SwitchAudit

LAYOUT = P.Layout(ports=28, uplinks=4)


def _cfg(downstream: list[str] | None = None) -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=["core-*"],
                  isid_offsets=[2500000], isid_explicit={}, excluded_vlans={1},
                  downstream_switch_patterns=downstream or [], ssh=SshSettings())


def _audit(*ports: PortState) -> SwitchAudit:
    return SwitchAudit(name="gx-01", host="gx-01", platform=Platform.VOSS,
                       reachable=True, ports=list(ports))


def _port(name: str, **kw: object) -> PortState:
    return PortState(port=name, oper_up=True, usage="IN USE", **kw)  # type: ignore[arg-type]


def test_a_neighbour_that_says_it_is_a_switch_is_marked() -> None:
    """A switch says what it is in its own SysDescr, and this tool already
    reads those descriptions to tell platforms apart."""
    audit = _audit(
        _port("1/1", lldp_neighbor="acc-12", lldp_sys_descr="Ethernet Routing Switch 5952GTS"),
        _port("1/2", lldp_neighbor="srv-01", lldp_sys_descr="HPE ProLiant DL380 Gen10"),
        _port("1/3", lldp_neighbor="leaf-9", lldp_sys_descr="VSP-7400-48Y-8C (8.10.9.0)"),
    )
    usage.reclassify([audit], _cfg())

    marked = {p.port: p.downstream for p in audit.ports if p.downstream}
    assert set(marked) == {"1/1", "1/3"}
    assert "Ethernet Routing Switch 5952GTS" in marked["1/1"]
    assert "srv-01" not in str(marked)


def test_a_name_in_the_config_is_marked_too() -> None:
    audit = _audit(_port("1/1", lldp_neighbor="acc-sw-12", lldp_sys_descr="something"))
    usage.reclassify([audit], _cfg(["acc-sw-*"]))
    (one,) = [p.downstream for p in audit.ports if p.downstream]
    assert "downstream_switch_patterns" in one


def test_taking_the_pattern_away_takes_the_mark_with_it() -> None:
    audit = _audit(_port("1/1", lldp_neighbor="acc-sw-12", lldp_sys_descr="something"))
    usage.reclassify([audit], _cfg(["acc-sw-*"]))
    assert audit.ports[0].downstream
    usage.reclassify([audit], _cfg([]))
    assert not audit.ports[0].downstream


def test_an_uplink_is_not_called_downstream() -> None:
    """It is already out of the plan, and the word would be wrong as well."""
    audit = _audit(_port("1/1", lldp_neighbor="core-01",
                         lldp_sys_descr="VSP-7254XSQ (8.10.9.0)"))
    usage.reclassify([audit], _cfg())
    assert audit.ports[0].is_uplink
    assert not audit.ports[0].downstream


def test_it_is_planned_like_any_other_link_and_said_once() -> None:
    audit = _audit(
        _port("1/1", lldp_neighbor="acc-12", lldp_sys_descr="Ethernet Routing Switch 5952"),
        _port("1/2", lldp_neighbor="srv-01", lldp_sys_descr="HPE ProLiant DL380"),
    )
    usage.reclassify([audit], _cfg())
    plan = P.make_plan([audit], ["leaf-a", "leaf-b"], LAYOUT)

    # same placement: two single-homed links, one on each new peer, from the top
    assert sorted((m.new_switch, m.new_port) for m in plan.moves) == [
        ("leaf-a", "1/24"), ("leaf-b", "1/24")]
    flagged = [m for m in plan.moves
               if any("downstream switch" in f for f in m.link.flags)]
    assert [m.link.old_port for m in flagged] == ["1/1"]
    assert "check the port config by hand" in flagged[0].note

    (hint,) = [h for h in plan.hints if "another switch on them" in h]
    assert "gx-01 1/1" in hint
    assert "gx-01 1/2" not in hint
