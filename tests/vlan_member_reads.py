"""`show vlan members` -> the port membership the collector keeps.

The parsing moved into fabric-weft (D27). What switch-migrator owns is the one
thing its caller needs: a VLAN the table lists with NO members is left OUT,
never mapped to an empty list. The caller writes
`vlan.members = members.get(id, what it had)`, so an empty list would wipe a
membership another source knew - and on a flex-UNI box an empty table is the
normal case, because membership is per I-SID there.
"""

from __future__ import annotations

from switch_migrator.collectors.switch import _read_vlan_members
from switch_migrator.models import Platform, SwitchAudit


def vlan_members_from(output: str) -> dict[int, list[str]]:
    audit = SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)
    return _read_vlan_members(audit, output)


def vlan_member_warnings(output: str) -> list[str]:
    audit = SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)
    _read_vlan_members(audit, output)
    return audit.warnings
