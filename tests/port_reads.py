"""The two port tables of `show interfaces gigabitEthernet` -> the `PortState`
fields the collector fills from them.

The parsing moved into fabric-weft (D27). What switch-migrator still owns is
the shape: `state_reason` as a string ('' for the switch's '--'), the DATE
column as text in the one spelling `usage.parse_last_change_days` reads, and
the DESCRIPTION column as `media`. That is what these tests ask about, because
it is what the sheets and the usage verdict read.
"""

from __future__ import annotations

from switch_migrator.collectors.switch import _read_port_interfaces, _read_port_states
from switch_migrator.models import Platform, PortState, SwitchAudit


def _audit() -> SwitchAudit:
    return SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)


def port_states_from(output: str) -> list[PortState]:
    """`show interfaces gigabitEthernet state`."""
    return _read_port_states(_audit(), output)


def port_states_by_port(output: str) -> dict[str, PortState]:
    return {p.port: p for p in port_states_from(output)}


def port_state_warnings(output: str) -> list[str]:
    audit = _audit()
    _read_port_states(audit, output)
    return audit.warnings


def port_interfaces_from(output: str) -> list[PortState]:
    """`show interfaces gigabitEthernet [interface]`."""
    return _read_port_interfaces(_audit(), output)


def port_interfaces_by_port(output: str) -> dict[str, PortState]:
    return {p.port: p for p in port_interfaces_from(output)}


def port_interface_warnings(output: str) -> list[str]:
    audit = _audit()
    _read_port_interfaces(audit, output)
    return audit.warnings
