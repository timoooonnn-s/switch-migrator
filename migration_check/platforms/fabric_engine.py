"""Fabric Engine / VOSS: raw output -> DeviceState, through fabric-weft (decision 0006)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, TypeVar

from fabric_weft import (
    ArpEntry,
    DeviceError,
    IsidMacEntry,
    LldpNeighbor,
    MacEntry,
    Mlt,
    ParseResult,
    PortIsid,
    PortName,
    PortState,
    Vlan,
    VlanIsid,
    parse_arp_entries,
    parse_isid_mac_entries,
    parse_lldp_neighbors,
    parse_mac_entries,
    parse_mlts,
    parse_port_isids,
    parse_port_names,
    parse_port_states,
    parse_vlan_isids,
    parse_vlans,
)

from migration_check.model import DeviceState, MacSighting, Neighbor, Platform, PortStatus
from migration_check.platforms.common import enabled_capabilities
from migration_check.snapshot import RawDevice

MAC_TABLE = "show vlan mac-address-entry"
LLDP = "show lldp neighbor"
MLTS = "show mlt"
VLANS = "show vlan basic"
PORT_STATES = "show interfaces gigabitEthernet state"
PORT_NAMES = "show interfaces gigabitEthernet name"
PORT_ISIDS = "show interfaces gigabitEthernet i-sid"
ARP = "show ip arp"
# Decision 0014: on a flex-UNI switch the end-device MACs are here, not in MAC_TABLE
ISID_MAC_TABLE = "show i-sid mac-address-entry"
VLAN_ISIDS = "show vlan i-sid"

COMMANDS = (
    MAC_TABLE,
    LLDP,
    MLTS,
    VLANS,
    PORT_STATES,
    PORT_NAMES,
    PORT_ISIDS,
    ARP,
    ISID_MAC_TABLE,
    VLAN_ISIDS,
)
REQUIRED = frozenset({MAC_TABLE, LLDP, MLTS, VLANS})
NETMIKO_DEVICE_TYPE = "extreme_vsp"

RecordT = TypeVar("RecordT")


def read_device(raw: RawDevice) -> DeviceState:
    problems: list[str] = []

    def records(
        command: str, parser: Callable[..., ParseResult[Any]], record_type: type[RecordT]
    ) -> tuple[RecordT, ...]:
        text = raw.output(command)
        if text is None:
            if command in REQUIRED:
                problems.append(raw.why_missing(command))
            return ()
        try:
            result = parser(text, command=command)
        except DeviceError as error:
            problems.append(str(error))
            return ()
        if result.skipped:
            first = result.skipped[0]
            problems.append(
                f"{command!r}: {len(result.skipped)} line(s) not read, "
                f"first: {first.line.strip()!r} ({first.reason})"
            )
        return tuple(record for record in result if isinstance(record, record_type))

    vlans = records(VLANS, parse_vlans, Vlan)
    mlts = records(MLTS, parse_mlts, Mlt)
    backbone_vlans = {vlan.vlan_id for vlan in vlans if "bvlan" in vlan.vlan_type.lower()}
    macs = tuple(
        _sighting(raw.name, entry, mlts)
        for entry in records(MAC_TABLE, parse_mac_entries, MacEntry)
        # B-VLAN entries are the fabric's own backbone MACs, never an end device
        if entry.vlan_id not in backbone_vlans
    )
    vlan_isids = {
        row.vlan_id: row.isid
        for row in records(VLAN_ISIDS, parse_vlan_isids, VlanIsid)
        if row.isid is not None
    }
    endpoints = records(PORT_ISIDS, parse_port_isids, PortIsid)
    isid_fdb_read = raw.output(ISID_MAC_TABLE) is not None
    isid_macs = tuple(
        _isid_sighting(raw.name, entry, mlts, endpoints, vlan_isids)
        for entry in records(ISID_MAC_TABLE, parse_isid_mac_entries, IsidMacEntry)
    )
    return DeviceState(
        name=raw.name,
        platform=Platform.FABRIC_ENGINE,
        macs=macs + isid_macs,
        neighbors=tuple(
            _neighbor(raw.name, lldp) for lldp in records(LLDP, parse_lldp_neighbors, LldpNeighbor)
        ),
        ports=_ports(
            raw.name,
            records(PORT_STATES, parse_port_states, PortState),
            records(PORT_NAMES, parse_port_names, PortName),
        ),
        vlans={vlan.vlan_id: vlan.name for vlan in vlans if vlan.vlan_id not in backbone_vlans},
        ip_by_mac={arp.mac: arp.ip_address for arp in records(ARP, parse_arp_entries, ArpEntry)},
        elan_endpoints=sum(
            1 for endpoint in endpoints if endpoint.isid_type.upper().startswith("ELAN")
        ),
        vlan_isids=vlan_isids,
        isid_fdb_read=isid_fdb_read,
        problems=tuple(problems),
    )


def _sighting(device: str, entry: MacEntry, mlts: tuple[Mlt, ...]) -> MacSighting:
    own = entry.status.lower() == "self" or "cpp" in entry.interface.lower()
    if entry.port is not None:
        return MacSighting(
            device=device,
            mac=entry.mac,
            vlan_id=entry.vlan_id,
            interface=entry.interface,
            ports=(entry.port,),
            remote_beb=entry.tunnel,
            own=own,
        )
    # An MLT-learned entry prints the MLT's *name* in INTERFACE (real 8.10 output,
    # per switch-migrator), so it is matched against `show mlt` by name.
    mlt = next((m for m in mlts if m.name == entry.interface), None)
    return MacSighting(
        device=device,
        mac=entry.mac,
        vlan_id=entry.vlan_id,
        interface=entry.interface,
        ports=mlt.members if mlt else (),
        mlt_id=mlt.mlt_id if mlt else None,
        remote_beb=entry.tunnel,
        own=own,
    )


def _isid_sighting(
    device: str,
    entry: IsidMacEntry,
    mlts: tuple[Mlt, ...],
    endpoints: tuple[PortIsid, ...],
    vlan_isids: dict[int, int],
) -> MacSighting:
    """One I-SID FDB entry as a sighting (decision 0014).

    Its VLAN: the c-vid the learning port carries this I-SID with; else the VLAN of a
    CVLAN I-SID on this switch; else 0 - untagged traffic of an ELAN I-SID has no
    VLAN, and the comparison matches it by I-SID instead.
    """
    mlt = _mlt_of(entry.interface, mlts) if entry.port is None else None
    ports = (entry.port,) if entry.port else (mlt.members if mlt else ())
    cvids = {
        endpoint.customer_vid
        for endpoint in endpoints
        if endpoint.isid == entry.isid
        and endpoint.port in ports
        and endpoint.customer_vid is not None
    }
    by_isid = {isid: vlan for vlan, isid in vlan_isids.items()}
    vlan = cvids.pop() if len(cvids) == 1 else by_isid.get(entry.isid, 0)
    remote = entry.entry_type.upper() not in ("LOCAL", "IST_PEER")
    return MacSighting(
        device=device,
        mac=entry.mac,
        vlan_id=vlan,
        interface=entry.interface,
        ports=ports,
        mlt_id=mlt.mlt_id if mlt else None,
        # a NON-LOCAL entry sits behind another BEB, like a VLAN FDB entry with a TUNNEL
        remote_beb=(entry.dest_sysname or entry.dest_mac or "fabric") if remote else None,
        own=entry.status.lower() == "self" or "cpp" in entry.interface.lower(),
        isid=entry.isid,
    )


def _mlt_of(interface: str, mlts: tuple[Mlt, ...]) -> Mlt | None:
    """'MLT-403' (the doc-derived form) by id, else by name as the VLAN FDB prints it."""
    found = re.fullmatch(r"mlt-?(\d+)", interface.strip().lower())
    if found:
        return next((m for m in mlts if m.mlt_id == int(found[1])), None)
    return next((m for m in mlts if m.name == interface), None)


def _neighbor(device: str, lldp: LldpNeighbor) -> Neighbor:
    return Neighbor(
        device=device,
        local_port=lldp.local_port,
        chassis_id=lldp.chassis_id,
        remote_port=lldp.port_id,
        system_name=lldp.system_name,
        capabilities=enabled_capabilities(lldp.system_capabilities),
        address=lldp.address,
    )


def _ports(
    device: str, states: tuple[PortState, ...], names: tuple[PortName, ...]
) -> tuple[PortStatus, ...]:
    name_by_port = {name.port: name for name in names}
    if states:
        return tuple(
            PortStatus(
                device=device,
                port=state.port,
                oper_up=state.oper_up,
                admin_up=state.admin_up,
                name=name_by_port[state.port].name if state.port in name_by_port else None,
            )
            for state in states
        )
    return tuple(
        PortStatus(device=device, port=name.port, oper_up=name.oper_up, name=name.name)
        for name in names
    )
