"""`show vlan i-sid` -> the VLAN/I-SID spine the collector keeps.

The one read the whole plan hangs off: which VLAN carries which service. The
parsing moved into fabric-weft (D27); what switch-migrator owns is the mapping
onto `VlanInfo`, and that `vlan_type` is NOT set here - it comes from
`show vlan basic` a few lines later, because this table does not print it.
"""

from __future__ import annotations

from switch_migrator.collectors.switch import _read_vlan_isids
from switch_migrator.models import Platform, SwitchAudit, VlanInfo


def vlan_isids_from(output: str) -> list[VlanInfo]:
    audit = SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)
    return _read_vlan_isids(audit, output)


def vlan_isid_errors(output: str) -> list[str]:
    audit = SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)
    _read_vlan_isids(audit, output)
    return audit.errors
