"""`show interfaces gigabitEthernet i-sid` -> the rows the collector keeps.

The parsing moved into fabric-weft (D27). What switch-migrator still owns is
which three fields it keeps and the VLANID-then-C-VID rule, so that is what
these tests ask about.
"""

from __future__ import annotations

from switch_migrator.collectors.switch import _read_port_isids
from switch_migrator.models import Platform, PortIsidRow, SwitchAudit


def _audit() -> SwitchAudit:
    return SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)


def port_isids_from(output: str) -> list[PortIsidRow]:
    return _read_port_isids(_audit(), output)


def port_isid_errors(output: str) -> list[str]:
    audit = _audit()
    _read_port_isids(audit, output)
    return audit.errors
