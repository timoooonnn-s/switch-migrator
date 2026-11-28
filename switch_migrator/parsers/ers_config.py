"""Parse an ERS/BOSS `show running-config` into a small L2 model.

Only what the VOSS flex-UNI generator needs: VLANs (+names+members), per-port
tagging / PVID / name / admin state, and MLTs. Everything else is ignored.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from switch_migrator.models import BOTH, TAGGED, UNTAGGED, VlanBinding
from switch_migrator.parsers.common import expand_port_list

# 'vlan ports X tagging <mode>'. ERS spells the four combinations out:
#   untagAll       every frame egresses untagged (the default)
#   tagAll         every frame egresses tagged
#   untagPvidOnly  the PVID egresses untagged, everything else tagged
#                  - the ordinary trunk-with-a-native-VLAN
#   tagPvidOnly    the inverse, and rare
UNTAG_ALL = "untagAll"
TAG_ALL = "tagAll"
UNTAG_PVID_ONLY = "untagPvidOnly"
TAG_PVID_ONLY = "tagPvidOnly"
_TAGGING_MODES = {m.lower(): m for m in
                  (UNTAG_ALL, TAG_ALL, UNTAG_PVID_ONLY, TAG_PVID_ONLY)}


@dataclass
class ErsPort:
    port: str                 # ERS unit port number as a string, e.g. "7"
    name: str = ""
    tagging_mode: str = UNTAG_ALL   # the port's 'vlan ports ... tagging' mode
    pvid: int | None = None   # untagged/native VLAN
    shutdown: bool = False

    @property
    def tagged(self) -> bool:
        """Does this port egress tagged at all? (kept for the VOSS generator,
        which only needs the tagAll/not distinction it always used.)"""
        return self.tagging_mode == TAG_ALL


@dataclass
class ErsVlan:
    vlan_id: int
    name: str = ""
    members: list[str] = field(default_factory=list)


@dataclass
class ErsMlt:
    mlt_id: int
    name: str = ""
    members: list[str] = field(default_factory=list)


@dataclass
class ErsLacp:
    """A port's LACP settings, as far as the config states them."""
    key: int | None = None
    mode: str = ""                # active / passive / off
    aggregation: bool = False     # `lacp aggregation ... enable`


@dataclass
class ErsModel:
    vlans: dict[int, ErsVlan] = field(default_factory=dict)
    ports: dict[str, ErsPort] = field(default_factory=dict)
    mlts: list[ErsMlt] = field(default_factory=list)
    # aggregation beyond the MLT table: the IST, SMLT ids, single-port SMLTs
    # and LACP. DOC-DERIVED: the syntax is Nortel's SMLT guide (NN48500-518
    # v3.8, ERS 5520) and Extreme KB 000118263 (ERS 4900/5900) - no captured
    # ERS config has shown these lines yet (docs/CAPTURE-REQUESTS.md, B1)
    ist_mlt: int | None = None
    ist_peer: str = ""
    ist_vlan: int | None = None
    smlt: dict[int, int] = field(default_factory=dict)          # MLT id -> SMLT id
    slt: dict[str, int] = field(default_factory=dict)           # port -> SLT id
    lacp: dict[str, ErsLacp] = field(default_factory=dict)      # port -> LACP
    lacp_key_mlt: dict[int, int] = field(default_factory=dict)  # key -> MLT id
    context: str = ""             # the `interface ...` block a line sits in

    def port(self, p: str) -> ErsPort:
        return self.ports.setdefault(p, ErsPort(port=p))

    def vlan(self, vid: int) -> ErsVlan:
        return self.vlans.setdefault(vid, ErsVlan(vlan_id=vid))


def _ids(spec: str) -> list[int]:
    return [int(x) for x in expand_port_list(spec)]


def parse_ers_config(text: str) -> ErsModel:
    m = ErsModel()
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("!"):
            continue
        if s.lower().startswith("interface "):
            m.context = s
            continue
        if s.lower() == "exit":
            m.context = ""
            continue
        # the first rule whose pattern matches AND that takes the line wins
        for pattern, apply in _LINE_RULES:
            mm = pattern.match(s)
            if mm and apply(m, mm):
                break
    return m


def _vlan_create(m: ErsModel, mm: re.Match[str]) -> bool:
    for vid in _ids(mm.group(1)):
        m.vlan(vid)
    return True


def _vlan_name(m: ErsModel, mm: re.Match[str]) -> bool:
    m.vlan(int(mm.group(1))).name = mm.group(2)
    return True


def _vlan_members(m: ErsModel, mm: re.Match[str]) -> bool:
    op, idspec, portspec = mm.groups()
    ports = [] if portspec.upper() == "NONE" else expand_port_list(portspec)
    for vid in _ids(idspec):
        vlan = m.vlan(vid)
        if op == "remove":
            vlan.members = [p for p in vlan.members if p not in ports]
        else:
            vlan.members += [p for p in ports if p not in vlan.members]
    return True


def _vlan_tagging(m: ErsModel, mm: re.Match[str]) -> bool:
    mode = _TAGGING_MODES.get(mm.group(2).lower())
    if mode is None:
        return False
    for p in expand_port_list(mm.group(1)):
        m.port(p).tagging_mode = mode
    return True


def _vlan_pvid(m: ErsModel, mm: re.Match[str]) -> bool:
    for p in expand_port_list(mm.group(1)):
        m.port(p).pvid = int(mm.group(2))
    return True


def _port_name(m: ErsModel, mm: re.Match[str]) -> bool:
    for p in expand_port_list(mm.group(1)):
        m.port(p).name = mm.group(2)
    return True


def _port_shutdown(m: ErsModel, mm: re.Match[str]) -> bool:
    for p in expand_port_list(mm.group(1)):
        m.port(p).shutdown = True
    return True


def _mlt(m: ErsModel, mm: re.Match[str]) -> bool:
    rest = mm.group(2)
    if "member" not in rest:
        return False            # 'mlt spanning-tree ...' and the like
    name_m = re.search(r'name\s+"([^"]*)"', rest)
    mem_m = re.search(r"member\s+(\S+)", rest)
    m.mlts.append(ErsMlt(
        mlt_id=int(mm.group(1)),
        name=name_m.group(1) if name_m else "",
        members=expand_port_list(mem_m.group(1)) if mem_m else []))
    return True


_MLT_CONTEXT = re.compile(r"interface mlt (\d+)$", re.IGNORECASE)
_PORT_CONTEXT = re.compile(r"interface (?:fastEthernet|gigabitEthernet|Ethernet)\s+(\S+)$",
                           re.IGNORECASE)


def _context_mlt(m: ErsModel) -> int | None:
    found = _MLT_CONTEXT.match(m.context)
    return int(found.group(1)) if found else None


def _context_ports(m: ErsModel) -> list[str]:
    """The ports of an `interface fastEthernet 1/5-6` block; none for ALL."""
    found = _PORT_CONTEXT.match(m.context)
    if not found or found.group(1).upper() == "ALL":
        return []
    return expand_port_list(found.group(1))


def _ist(m: ErsModel, mm: re.Match[str]) -> bool:
    """`ist enable peer-ip 10.1.2.2 vlan 2` (5520) or `ist peer-ip ... vlan ...`
    inside `interface mlt N`."""
    mlt = _context_mlt(m)
    if mlt is None:
        return False
    m.ist_mlt, m.ist_peer, m.ist_vlan = mlt, mm.group(1), int(mm.group(2))
    return True


def _ist_enable(m: ErsModel, mm: re.Match[str]) -> bool:
    mlt = _context_mlt(m)
    if mlt is None:
        return False
    m.ist_mlt = mlt
    return True


def _smlt(m: ErsModel, mm: re.Match[str]) -> bool:
    """`smlt 2` inside `interface mlt N`: MLT N is one leg of SMLT 2."""
    mlt = _context_mlt(m)
    if mlt is None:
        return False
    m.smlt[mlt] = int(mm.group(1))
    return True


def _slt(m: ErsModel, mm: re.Match[str]) -> bool:
    """`smlt port 11 33`: port 11 is single-port SMLT 33."""
    for p in expand_port_list(mm.group(1)):
        m.slt[p] = int(mm.group(2))
    return True


def _lacp_key_mlt(m: ErsModel, mm: re.Match[str]) -> bool:
    """`lacp key 20 mlt-id 2`: LACP key 20 forms MLT 2."""
    m.lacp_key_mlt[int(mm.group(1))] = int(mm.group(2))
    return True


def _lacp_ports(m: ErsModel, spec: str | None) -> list[str]:
    return expand_port_list(spec) if spec else _context_ports(m)


def _lacp_key(m: ErsModel, mm: re.Match[str]) -> bool:
    """`lacp key port 1/49-50 20` (under `interface Ethernet ALL`) or
    `lacp key 13` inside `interface fastEthernet 33-34`."""
    ports = _lacp_ports(m, mm.group(1))
    for p in ports:
        m.lacp.setdefault(p, ErsLacp()).key = int(mm.group(2))
    return bool(ports)


def _lacp_mode(m: ErsModel, mm: re.Match[str]) -> bool:
    ports = _lacp_ports(m, mm.group(1))
    for p in ports:
        m.lacp.setdefault(p, ErsLacp()).mode = mm.group(2).lower()
    return bool(ports)


def _lacp_aggregation(m: ErsModel, mm: re.Match[str]) -> bool:
    ports = _lacp_ports(m, mm.group(1))
    for p in ports:
        m.lacp.setdefault(p, ErsLacp()).aggregation = mm.group(2).lower() == "enable"
    return bool(ports)


# port ids are flat on a standalone ('5') and unit-qualified on a stack
# ('1/5') - both forms appear in the same commands
_LINE_RULES: tuple[tuple[re.Pattern[str], Callable[[ErsModel, re.Match[str]], bool]], ...] = (
    (re.compile(r"vlan create\s+(\S+)\s+type"), _vlan_create),
    (re.compile(r'vlan name\s+(\d+)\s+"(.*)"'), _vlan_name),
    (re.compile(r"vlan members(?:\s+(add|remove))?\s+(\S+)\s+(\S+)"), _vlan_members),
    (re.compile(r"vlan ports\s+(\S+)\s+tagging\s+(\S+)"), _vlan_tagging),
    (re.compile(r"vlan ports\s+(\S+)\s+pvid\s+(\d+)"), _vlan_pvid),
    (re.compile(r'name port\s+(\S+)\s+"(.*)"'), _port_name),
    (re.compile(r"shutdown port\s+(\S+)"), _port_shutdown),
    # 'mlt 1 name "x" enable member 49-50'
    (re.compile(r"mlt\s+(\d+)\b(.*)"), _mlt),
    # aggregation beyond the MLT table (doc-derived, see ErsModel)
    (re.compile(r"ist (?:enable )?peer-ip (\S+) vlan (\d+)", re.IGNORECASE), _ist),
    (re.compile(r"ist enable$", re.IGNORECASE), _ist_enable),
    (re.compile(r"smlt port (\S+) (\d+)$", re.IGNORECASE), _slt),
    (re.compile(r"smlt (\d+)$", re.IGNORECASE), _smlt),
    (re.compile(r"lacp key (\d+) mlt-id (\d+)", re.IGNORECASE), _lacp_key_mlt),
    (re.compile(r"lacp key(?: port (\S+))? (\d+)$", re.IGNORECASE), _lacp_key),
    (re.compile(r"lacp mode(?: port (\S+))? (active|passive|off)$", re.IGNORECASE),
     _lacp_mode),
    (re.compile(r"lacp aggregation(?: port (\S+))? (enable|disable)$", re.IGNORECASE),
     _lacp_aggregation),
)


SOURCE = "running-config"


def port_bindings(model: ErsModel) -> dict[str, list[VlanBinding]]:
    """Per-port VLAN bindings with tagging, from an ERS running-config.

    ERS has no I-SIDs, so every binding leaves `isid` unset - it is filled in
    later from the fabric comparison, which is the only thing that knows which
    I-SID an ERS VLAN lands on. Tagging comes from the port's
    `vlan ports ... tagging` mode read against its PVID, so the ordinary
    trunk-with-a-native-VLAN (`untagPvidOnly`) comes out as one untagged VLAN
    and the rest tagged - not, as a plain tagAll/not test would have it, as a
    wholly untagged port.

    A port the config never mentions in a `vlan ports ... tagging` line is
    untagAll by default on ERS, which is why absence is read as untagged
    rather than as unknown.
    """
    result: dict[str, list[VlanBinding]] = {}
    for vid, vlan in sorted(model.vlans.items()):
        for port in vlan.members:
            cfg = model.ports.get(port)
            mode = cfg.tagging_mode if cfg else UNTAG_ALL
            is_pvid = cfg is not None and cfg.pvid == vid
            if mode == TAG_ALL:
                # everything egresses tagged; the PVID additionally takes the
                # port's untagged ingress
                tagging = BOTH if is_pvid else TAGGED
            elif mode == UNTAG_ALL:
                tagging = UNTAGGED
            elif mode == UNTAG_PVID_ONLY:
                tagging = UNTAGGED if is_pvid else TAGGED
            else:                                    # tagPvidOnly
                tagging = TAGGED if is_pvid else UNTAGGED
            result.setdefault(port, []).append(
                VlanBinding(vlan=vid, tagging=tagging, source=SOURCE))
    for bindings in result.values():
        bindings.sort(key=lambda b: (b.vlan is None, b.vlan or 0))
    return result
