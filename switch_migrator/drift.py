"""What changed on the old switches since the plan was made.

A plan is made from a collection days before the window, and the estate does
not stand still in between: a server is patched into a free port, another one
is decommissioned, a VLAN is added to a trunk. None of that is in the cabling
sheet, and the first anyone hears of it is a link nobody planned for.

    switch-migrator -i old.yaml --migration-sheets --changes-since snapshot-<plan>.json
    switch-migrator --from-snapshot today.json --changes-since snapshot-<plan>.json

compares the state the plan was made from (the snapshot) with the state now,
per old switch and port. What matters for the plan is a warning; the rest is a
note.

    port came up        something new is plugged in - it is not in the plan
    port went down      a planned link may be gone, or only down for now
    other neighbour     LLDP names a different device than the plan saw
    other device        the learned MACs have nothing in common any more
    VLANs changed       the new port's services would be out of date
    MLT changed         members added or removed
    switch/VLAN added or removed
"""

from __future__ import annotations

from dataclasses import dataclass

from switch_migrator.models import MltState, PortState, SwitchAudit
from switch_migrator.parsers.common import port_sort_key

WARN = "warn"
NOTE = "note"


@dataclass
class Change:
    switch: str
    where: str            # a port, 'MLT 35', 'VLAN 100' or '' for the switch
    what: str
    before: str
    after: str
    severity: str

    @property
    def sort(self) -> tuple[str, int, tuple[int, tuple[int, ...], str]]:
        return (self.switch, 0 if self.severity == WARN else 1, port_sort_key(self.where))


def _vlans(p: PortState) -> set[int]:
    return {b.vlan for b in p.bindings if b.vlan is not None} or set(p.vlans)


def _neighbor(p: PortState) -> str:
    return p.lldp_neighbor or p.lldp_neighbor_ip


def _complete_macs(p: PortState) -> set[str] | None:
    """The port's MACs when the list is the whole table (not cut at mac_cap),
    else None - two capped lists can be disjoint for the same device."""
    if not p.macs or (p.mac_total and p.mac_total > len(p.macs)):
        return None
    return {m.lower() for m in p.macs}


def _port_changes(switch: str, old: PortState, new: PortState) -> list[Change]:
    out: list[Change] = []

    def add(what: str, before: str, after: str, severity: str = WARN) -> None:
        out.append(Change(switch, old.port, what, before, after, severity))

    if old.oper_up is False and new.oper_up:
        add("port came up - something new is plugged in, not in the plan",
            "down", f"up{f' ({_neighbor(new)})' if _neighbor(new) else ''}")
    elif old.oper_up and new.oper_up is False:
        add("port went down - the planned link may be gone",
            f"up{f' ({_neighbor(old)})' if _neighbor(old) else ''}",
            f"down{f' ({new.state_reason})' if new.state_reason else ''}")
    if _neighbor(old) and _neighbor(new) and _neighbor(old) != _neighbor(new):
        add("other LLDP neighbour", _neighbor(old), _neighbor(new))
    before, after = _complete_macs(old), _complete_macs(new)
    if before and after and not before & after:
        add("other device: none of the learned MACs is the same",
            ", ".join(sorted(before)[:3]), ", ".join(sorted(after)[:3]))
    vb, va = _vlans(old), _vlans(new)
    if vb and va and vb != va:
        add("VLANs changed", ",".join(map(str, sorted(vb))), ",".join(map(str, sorted(va))))
    if old.mlt_id != new.mlt_id:
        add("MLT membership changed", str(old.mlt_id or "-"), str(new.mlt_id or "-"))
    if old.admin_up is not None and new.admin_up is not None and old.admin_up != new.admin_up:
        add("admin state changed", "enabled" if old.admin_up else "disabled",
            "enabled" if new.admin_up else "disabled", NOTE)
    return out


def _mlt_changes(switch: str, old: dict[int, MltState],
                 new: dict[int, MltState]) -> list[Change]:
    out = []
    for mlt_id in sorted(set(old) | set(new)):
        a, b = old.get(mlt_id), new.get(mlt_id)
        if a is None:
            out.append(Change(switch, f"MLT {mlt_id}", "MLT added", "-",
                              ",".join(b.members) if b else "", WARN))
        elif b is None:
            out.append(Change(switch, f"MLT {mlt_id}", "MLT removed",
                              ",".join(a.members), "-", WARN))
        elif sorted(a.members) != sorted(b.members):
            out.append(Change(switch, f"MLT {mlt_id}", "MLT members changed",
                              ",".join(a.members), ",".join(b.members), WARN))
    return out


def _switch_changes(old: SwitchAudit, new: SwitchAudit) -> list[Change]:
    if not old.reachable or not new.reachable:
        return [Change(new.name, "", "could not compare - the switch was not read "
                       + ("then" if not old.reachable else "now"),
                       "read" if old.reachable else "not read",
                       "read" if new.reachable else "not read", WARN)]
    out: list[Change] = []
    before = {p.port: p for p in old.ports}
    for port in new.ports:
        if port.port in before:
            out += _port_changes(new.name, before[port.port], port)
    out += _mlt_changes(new.name, {m.mlt_id: m for m in old.mlts},
                        {m.mlt_id: m for m in new.mlts})
    vb, va = {v.vlan_id for v in old.vlans}, {v.vlan_id for v in new.vlans}
    out += [Change(new.name, f"VLAN {v}", "VLAN added", "-", "exists", NOTE)
            for v in sorted(va - vb)]
    out += [Change(new.name, f"VLAN {v}", "VLAN removed", "exists", "-", WARN)
            for v in sorted(vb - va)]
    return out


def changes(before: list[SwitchAudit], after: list[SwitchAudit]) -> list[Change]:
    """Everything that differs between the plan's collection and now."""
    old = {a.name: a for a in before}
    new = {a.name: a for a in after}
    out: list[Change] = []
    for name in sorted(set(old) | set(new)):
        if name not in new:
            out.append(Change(name, "", "switch in the plan's snapshot, not read now",
                              "read", "-", NOTE))
        elif name not in old:
            out.append(Change(name, "", "switch read now, not in the plan's snapshot",
                              "-", "read", NOTE))
        else:
            out += _switch_changes(old[name], new[name])
    return sorted(out, key=lambda c: c.sort)
