"""Parse a VOSS / Fabric Engine `show running-config` into an L2 port model.

`show` output tells you which VLANs are on a port. Only the running-config
tells you *how* they egress it - `c-vid <vlan> port ...` versus
`untagged-traffic port ...` on a flex-UNI leaf, VLAN membership against
`default-vlan-id` on a traditional one. That distinction is what gets
configured on the new switch, so it belongs on the migration sheet, and the
config is the only place it can be read from.

Scope is deliberately narrow: VLANs, I-SIDs, port and MLT membership, tagging.
Everything else in the config - and every secret in it - is ignored here, the
same way `config_extract` ignores it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from switch_migrator.models import BOTH, TAGGED, UNTAGGED, VlanBinding
from switch_migrator.parsers.common import MAX_VLAN_ID, expand_port_list, is_vlan_id

SOURCE = "running-config"


@dataclass
class FlexService:
    """One I-SID as it attaches to one port or MLT (flex-UNI / switched-UNI)."""
    cvids: set[int] = field(default_factory=set)   # 'c-vid <vid> port ...'
    untagged: bool = False                         # 'untagged-traffic port ...'


@dataclass
class VossConfigModel:
    vlan_names: dict[int, str] = field(default_factory=dict)
    vlan_types: dict[int, str] = field(default_factory=dict)
    vlan_isid: dict[int, int] = field(default_factory=dict)
    vlan_members: dict[int, list[str]] = field(default_factory=dict)
    port_default_vlan: dict[str, int] = field(default_factory=dict)
    port_dot1q: set[str] = field(default_factory=set)
    # `untag-port-default-vlan enable`: a tagged port sends its default VLAN
    # untagged. Off by default (VOSS CLI reference)
    port_untag_default: set[str] = field(default_factory=set)
    port_flex_uni: set[str] = field(default_factory=set)
    port_names: dict[str, str] = field(default_factory=dict)
    mlt_members: dict[int, list[str]] = field(default_factory=dict)
    mlt_names: dict[int, str] = field(default_factory=dict)
    # 'vlan mlt <vid> <mlt id>': VLAN membership of an MLT on a traditional
    # (non-flex-UNI) BEB. The MLT's counterpart to `vlan members`, and the only
    # statement there is for it - a legacy VOSS switch does not repeat the MLT's
    # VLANs on its member ports
    mlt_vlans: dict[int, list[int]] = field(default_factory=dict)
    # 'mlt <id> encapsulation dot1q': the MLT is a trunk
    mlt_dot1q: set[int] = field(default_factory=set)
    # 'lacp key <n>' on a port. On a legacy VOSS switch an LACP MLT has NO
    # `mlt <id> member` line at all - its members join from the port side - so
    # this is the only statement that says which ports an MLT has. All 18 MLTs
    # of the VSP-8404 being migrated are of that shape
    port_lacp_key: dict[str, int] = field(default_factory=dict)
    # ('port', '1/4') / ('mlt', '197') -> {isid: FlexService}
    flex: dict[tuple[str, str], dict[int, FlexService]] = field(default_factory=dict)

    def service(self, kind: str, target: str, isid: int) -> FlexService:
        return self.flex.setdefault((kind, target), {}).setdefault(isid, FlexService())


def _vlan_ids(spec: str) -> list[int]:
    """'100' / '4051-4052' / '100,200' -> the VLAN ids they name."""
    ids: list[int] = []
    for part in (chunk.strip() for chunk in spec.split(",")):
        if not part:
            continue
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.isdigit() and hi.isdigit() and 0 <= int(hi) - int(lo) <= MAX_VLAN_ID:
                ids.extend(range(int(lo), int(hi) + 1))
            continue
        if part.isdigit():
            ids.append(int(part))
    return [v for v in ids if is_vlan_id(v)]


def parse_voss_config(text: str) -> VossConfigModel:
    """Read the L2 model out of a VOSS running-config.

    Context blocks (`interface GigabitEthernet ...`, `i-sid <n> elan`,
    `interface mlt <n>`) are tracked by their opening line and closed by
    `exit`, so a line like `name "x"` is attributed to the right owner.
    """
    model = VossConfigModel()
    ctx_kind = ""        # '' | 'port' | 'isid' | 'mlt'
    ctx_ports: list[str] = []
    ctx_isid: int | None = None
    ctx_mlt: int | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        if line == "exit":
            ctx_kind, ctx_ports, ctx_isid, ctx_mlt = "", [], None, None
            continue

        m = re.match(r"interface GigabitEthernet\s+(\S+)", line, re.IGNORECASE)
        if m:
            ctx_kind, ctx_ports = "port", expand_port_list(m.group(1))
            continue

        m = re.match(r"interface mlt\s+(\d+)", line, re.IGNORECASE)
        if m:
            ctx_kind, ctx_mlt = "mlt", int(m.group(1))
            continue

        # 'i-sid 2500695 elan' opens a flex-UNI service block. The bare
        # 'i-sid <n>' form (no keyword) is the same block on some releases.
        m = re.match(r"i-sid\s+(\d+)\b(?!\s*\.)", line, re.IGNORECASE)
        if m and not line.lower().startswith("vlan"):
            ctx_kind, ctx_isid = "isid", int(m.group(1))
            continue

        if ctx_kind == "isid" and ctx_isid is not None:
            _parse_isid_block_line(model, line, ctx_isid)
            continue

        if ctx_kind == "port" and ctx_ports:
            _parse_port_block_line(model, line, ctx_ports)
            continue

        if ctx_kind == "mlt" and ctx_mlt is not None:
            m = re.match(r'name\s+"(.*)"', line)
            if m:
                model.mlt_names[ctx_mlt] = m.group(1)
            continue

        _parse_global_line(model, line)

    return model


def _parse_isid_block_line(model: VossConfigModel, line: str, isid: int) -> None:
    # 'c-vid 695 port 1/4' / 'c-vid 695 mlt 197'
    m = re.match(r"c-vid\s+(\d+)\s+(port|mlt)\s+(\S+)", line, re.IGNORECASE)
    if m:
        vid, kind, target = int(m.group(1)), m.group(2).lower(), m.group(3)
        for tgt in (expand_port_list(target, span_subports=True)
                    if kind == "port" else _vlan_ids(target)):
            model.service(kind, str(tgt), isid).cvids.add(vid)
        return
    # 'untagged-traffic port 1/4' - untagged frames on that port land in this
    # I-SID. There is no c-vid for them, which is exactly the state the sheet
    # has to show rather than guess a VLAN for.
    m = re.match(r"untagged-traffic\s+(port|mlt)\s+(\S+)", line, re.IGNORECASE)
    if m:
        kind, target = m.group(1).lower(), m.group(2)
        for tgt in (expand_port_list(target, span_subports=True)
                    if kind == "port" else _vlan_ids(target)):
            model.service(kind, str(tgt), isid).untagged = True


def _parse_port_block_line(model: VossConfigModel, line: str,
                           ports: list[str]) -> None:
    m = re.match(r"default-vlan-id\s+(\d+)", line, re.IGNORECASE)
    if m:
        vid = int(m.group(1))
        for p in ports:
            # 0 means 'no port-based VLAN' (the flex-UNI case), not VLAN 0
            if vid:
                model.port_default_vlan[p] = vid
        return
    if re.match(r"encapsulation dot1q", line, re.IGNORECASE):
        model.port_dot1q.update(ports)
        return
    if re.match(r"untag-port-default-vlan(?: enable)?$", line, re.IGNORECASE):
        model.port_untag_default.update(ports)
        return
    if re.match(r"flex-uni enable", line, re.IGNORECASE):
        model.port_flex_uni.update(ports)
        return
    m = re.match(r"lacp key\s+(\d+)", line, re.IGNORECASE)
    if m:
        for p in ports:
            model.port_lacp_key[p] = int(m.group(1))
        return
    m = re.match(r'name\s+"(.*)"', line)
    if m:
        for p in ports:
            model.port_names[p] = m.group(1)


def _parse_global_line(model: VossConfigModel, line: str) -> None:
    m = re.match(r'vlan create\s+(\S+)(?:\s+name\s+"([^"]*)")?'
                 r'(?:\s+type\s+(\S+))?', line, re.IGNORECASE)
    if m:
        for vid in _vlan_ids(m.group(1)):
            if m.group(2):
                model.vlan_names[vid] = m.group(2)
            if m.group(3):
                model.vlan_types[vid] = m.group(3)
        return

    m = re.match(r'vlan name\s+(\d+)\s+"(.*)"', line, re.IGNORECASE)
    if m:
        model.vlan_names[int(m.group(1))] = m.group(2)
        return

    m = re.match(r"vlan i-sid\s+(\d+)\s+(\d+)", line, re.IGNORECASE)
    if m:
        model.vlan_isid[int(m.group(1))] = int(m.group(2))
        return

    # 'vlan members add 100 1/1-1/2 portmember' - the operation keyword is
    # optional and defaults to add
    m = re.match(r"vlan members(?:\s+(add|remove))?\s+(\S+)\s+(\S+)",
                 line, re.IGNORECASE)
    if m:
        _vlan_members(model, m)
        return

    # 'vlan mlt 932 203' - a VLAN on an MLT, the MLT's `vlan members`. Must be
    # matched BEFORE `vlan members`, whose regex would otherwise read 'mlt' as
    # the operation keyword. Unparsed until 2026-12-03: on a traditional BEB
    # this is the only place an MLT's VLANs are written down, so an MLT whose
    # member ports were not also listed in `vlan members` came out carrying no
    # service at all. (On the VSP-8404 being migrated every member port IS also
    # a `vlan members` port, 20 statements out of 20, so nothing was lost there
    # - which is exactly why this went unnoticed.)
    m = re.match(r"vlan mlt\s+(\d+)\s+(\d+)\s*$", line, re.IGNORECASE)
    if m:
        vid, mlt_id = int(m.group(1)), int(m.group(2))
        if is_vlan_id(vid):
            current = model.mlt_vlans.setdefault(mlt_id, [])
            if vid not in current:
                current.append(vid)
        return

    # 'mlt 197 enable name "srv-lag"' / 'mlt 35 member 1/11,1/12'
    m = re.match(r"mlt\s+(\d+)\s+(.*)", line, re.IGNORECASE)
    if m:
        _mlt(model, int(m.group(1)), m.group(2))


def _vlan_members(model: VossConfigModel, m: re.Match[str]) -> None:
    op = (m.group(1) or "add").lower()
    ports = expand_port_list(m.group(3), span_subports=True)
    for vid in _vlan_ids(m.group(2)):
        current = model.vlan_members.setdefault(vid, [])
        if op == "remove":
            model.vlan_members[vid] = [p for p in current if p not in ports]
        else:
            current.extend(p for p in ports if p not in current)


def _mlt(model: VossConfigModel, mlt_id: int, rest: str) -> None:
    name = re.search(r'name\s+"([^"]*)"', rest)
    if name:
        model.mlt_names[mlt_id] = name.group(1)
    members = re.search(r"member\s+(\S+)", rest)
    if members:
        model.mlt_members[mlt_id] = expand_port_list(members.group(1))
    if re.search(r"encapsulation\s+dot1q", rest, re.IGNORECASE):
        model.mlt_dot1q.add(mlt_id)


def mlt_member_ports(model: VossConfigModel, mlt_id: int) -> list[str]:
    """The ports of one MLT: its `member` line, else the ports whose `lacp key`
    names it. An LACP MLT has no member line - the members join from the port
    side - so without the LACP keys a legacy LACP MLT has no ports at all."""
    named = model.mlt_members.get(mlt_id)
    if named:
        return list(named)
    return sorted(port for port, key in model.port_lacp_key.items()
                  if key == mlt_id)


# BOTH first: a VLAN that is a trunk's default VLAN egresses tagged AND
# untagged, which `new_switch_config` handles explicitly (and raises a problem
# for), while reading it as plain untagged moves the service to
# `untagged-traffic` where the device's tagged frames no longer arrive.
_TAGGING_PRECEDENCE = (BOTH, TAGGED, UNTAGGED)


def _mlt_tagging(model: VossConfigModel, mlt_id: int, vid: int) -> str:
    """How VLAN `vid` egresses MLT `mlt_id` on a traditional BEB.

    From the MEMBER PORTS, not from the MLT: on this platform `encapsulation
    dot1q` is a port setting and the real VSP-8404 capture has it on the member
    ports with no `mlt <id> encapsulation dot1q` anywhere - so deciding tagging
    from the MLT line alone called every one of its 18 aggregations untagged,
    including the two that carry two VLANs each (which cannot both be).
    `mlt <id> encapsulation dot1q` is the fallback for an MLT whose member ports
    are not in the config at all.
    """
    found = {_member_tagging(model, port, vid)
             for port in mlt_member_ports(model, mlt_id)}
    for tagging in _TAGGING_PRECEDENCE:
        if tagging in found:
            return tagging
    return TAGGED if mlt_id in model.mlt_dot1q else UNTAGGED


def _flex_bindings(services: dict[int, FlexService]) -> list[VlanBinding]:
    """Turn one target's flex-UNI services into VLAN<->I-SID pairs."""
    out: list[VlanBinding] = []
    for isid, svc in sorted(services.items()):
        if svc.cvids:
            for vid in sorted(svc.cvids):
                # a single c-vid sharing its I-SID with the untagged traffic is
                # one binding that egresses both ways; with several c-vids
                # there is no way to say which one the untagged frames are, so
                # they get their own row instead of being attributed to a guess
                tagging = BOTH if (svc.untagged and len(svc.cvids) == 1) else TAGGED
                out.append(VlanBinding(vlan=vid, isid=isid, tagging=tagging,
                                       source=SOURCE))
            if svc.untagged and len(svc.cvids) > 1:
                out.append(VlanBinding(vlan=None, isid=isid, tagging=UNTAGGED,
                                       source=SOURCE))
        elif svc.untagged:
            out.append(VlanBinding(vlan=None, isid=isid, tagging=UNTAGGED,
                                   source=SOURCE))
    return out


def _member_tagging(model: VossConfigModel, port: str, vid: int) -> str:
    """How VLAN `vid` egresses a member port.

    A tagged port (`encapsulation dot1q`) sends EVERY VLAN tagged, its default
    VLAN included, unless `untag-port-default-vlan enable` says otherwise (off
    by default - VOSS CLI reference); the default VLAN additionally takes the
    port's untagged frames, which is BOTH. Reading the default VLAN of a trunk
    as untagged moved it to `untagged-traffic` on the new switch, where the
    server's tagged frames no longer arrive. A port without `encapsulation
    dot1q` is an access port and sends untagged, whether or not the config
    prints its `default-vlan-id`: 9.4 prints none for an access port whose
    default VLAN follows its membership (lab round 4, 1/6 in VLAN 50)."""
    if port not in model.port_dot1q:
        return UNTAGGED
    if model.port_default_vlan.get(port) == vid:
        return UNTAGGED if port in model.port_untag_default else BOTH
    return TAGGED


def port_bindings(model: VossConfigModel) -> dict[str, list[VlanBinding]]:
    """Per-port VLAN<->I-SID pairs with tagging, from the config alone."""
    result: dict[str, list[VlanBinding]] = {}
    for (kind, target), services in model.flex.items():
        if kind == "port":
            result.setdefault(target, []).extend(_flex_bindings(services))

    for vid, members in model.vlan_members.items():
        for port in members:
            result.setdefault(port, []).append(VlanBinding(
                vlan=vid, isid=model.vlan_isid.get(vid),
                tagging=_member_tagging(model, port, vid), source=SOURCE))
    for bindings in result.values():
        bindings.sort(key=lambda b: (b.vlan is None, b.vlan or 0, b.isid or 0))
    return result


def mlt_bindings(model: VossConfigModel) -> dict[int, list[VlanBinding]]:
    """Per-MLT VLAN<->I-SID pairs the config attaches directly to the MLT.

    Two shapes, because the estate runs both: a flex-UNI BEB attaches services
    to the MLT with `c-vid`/`untagged-traffic`, and a traditional one puts the
    MLT in a VLAN with `vlan mlt <vid> <mlt id>`. Tagging on the traditional
    shape comes from `mlt <id> encapsulation dot1q` - a trunk MLT sends every
    VLAN tagged, an access MLT sends untagged - which is the MLT's counterpart
    to `_member_tagging`, and is why reading only the flex shape left a legacy
    MLT's VLANs with nowhere to be read from.
    """
    result: dict[int, list[VlanBinding]] = {}
    for (kind, target), services in model.flex.items():
        if kind == "mlt" and target.isdigit():
            result.setdefault(int(target), []).extend(_flex_bindings(services))
    for mlt_id, vlans in model.mlt_vlans.items():
        known = {b.vlan for b in result.get(mlt_id, [])}
        result.setdefault(mlt_id, []).extend(
            VlanBinding(vlan=vid, isid=model.vlan_isid.get(vid),
                        tagging=_mlt_tagging(model, mlt_id, vid), source=SOURCE)
            for vid in vlans if vid not in known)
    for bindings in result.values():
        bindings.sort(key=lambda b: (b.vlan is None, b.vlan or 0, b.isid or 0))
    return result
