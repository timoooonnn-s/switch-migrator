"""The migration plan: where every old link goes (council decisions D2, D10).

Input is what the collection read from the OLD switches; output is, for every link
that moves, a NEW switch and port - and for an aggregation, the new MLT id and name.
The cabling sheet is the rendering of this plan, and the file a human edits: what
they change there is read back as a pin the next time the plan is made.

The rule is the one the planners used by hand (user, round 1 Q2 and round 2):

* **Infrastructure never moves** - uplinks to the core and the IST/vIST peer link are
  replaced by the new switch's own (ZTP's or the user's).
* **Unused ports are left out** and listed, so somebody checks at the rack that
  nothing is plugged in after all. Uncertain ports go in, flagged.
* **Dual-homed** attachments - real MLTs, and old SMLTs across a vIST pair - get ports
  from **port 1 upward, at the same port number on both new peers**, consecutive when
  a side has several links. The MLT id is 4xx of the first port, the same on both
  peers, which SMLT requires.
* **Single-homed** attachments get ports from the **last access port downward**,
  balanced so both peers fill equally.
* The **last N ports are uplinks** and are never planned. When a pair is full the next
  pair on `--new-switch` is used; what fits nowhere is reported, never squeezed in.
* On a model that **mixes RJ45 and SFP ports** (`plan.media`), a link only goes to a
  port that takes its cable: copper to RJ45, fibre and DAC to SFP. A link whose media
  the old switch did not report (ERS) is planned as copper, and listed.
* **Deterministic and pinnable**: old switch, then old port, in faceplate order; the
  same input gives the same plan, and a link a human fixed keeps its place.

A server teamed across two switches without LACP (two plain ports) is not detected
automatically: the switch cannot tell it from two servers. Candidates are listed as
hints; pin them by hand (round 2, R5).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from switch_migrator import standard, usage
from switch_migrator.cabling_sheet import CablingRow
from switch_migrator.models import (
    RJ45,
    SFP,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    is_copper,
)
from switch_migrator.parsers.common import SLOT_PORT_PARTS, port_sort_key

# two new peers; two sides of an aggregation
PAIR = 2

# (old switch, old port): one port anywhere in the scope
PortKey = tuple[str, str]
# what a human fixed in the sheet: (new switch, new port, new MLT id, new MLT name)
Pins = dict[PortKey, tuple[str, str, "int | None", str]]

DUAL = "dual-homed"
SINGLE = "single-homed"
PINNED = "pinned in the sheet"



@dataclass(frozen=True)
class Layout:
    """One new switch model: ports 1..`ports` on `slot`, the last `uplinks` of
    them reserved for the fabric uplinks (round 2, R1)."""
    ports: int
    uplinks: int
    slot: int = 1
    # port number -> the cage it has (RJ45 / SFP), for a model that mixes
    # them (plan.media). Empty: every access port takes any cable.
    media: Mapping[int, str] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        if self.ports < 1 or self.uplinks < 0 or self.uplinks >= self.ports:
            raise ValueError(f"a new switch needs more ports than uplinks "
                             f"(ports {self.ports}, uplinks {self.uplinks})")
        if not self.media:
            return
        if bad := sorted(n for n in self.media if n > self.ports):
            raise ValueError(f"plan.media names port {bad[0]}, but the model has "
                             f"{self.ports} ports")
        if missing := [n for n in range(1, self.access_ports + 1) if n not in self.media]:
            raise ValueError(f"plan.media does not say what port(s) "
                             f"{_ranges(missing)} take - list every access port "
                             f"(1-{self.access_ports}) under rj45 or sfp")

    @property
    def mixed(self) -> bool:
        return bool(self.media)

    def takes(self, number: int, cable: str) -> bool:
        """Port `number` takes a cable of this kind. Unknown media is planned
        as copper: most access links are, and it is listed for a check."""
        return not self.media or self.media.get(number) == (cable or RJ45)

    def cage(self, port: str) -> str:
        """RJ45 / SFP of a new port, '' when the layout does not say."""
        number = self.number(port)
        return self.media.get(number, "") if number is not None else ""

    @property
    def access_ports(self) -> int:
        return self.ports - self.uplinks

    def port(self, number: int) -> str:
        return f"{self.slot}/{number}"

    def number(self, port: str) -> int | None:
        """The port number of `port` on this layout's slot, or None."""
        parts = port.strip().split("/")
        if len(parts) == SLOT_PORT_PARTS and parts[0] == str(self.slot) and parts[1].isdigit():
            return int(parts[1])
        return None


@dataclass
class Link:
    """One old port with something on it that has to move."""
    old_switch: str
    old_port: str
    uid: str = ""
    usage: str = ""
    neighbor: str = ""
    old_mlt_id: int | None = None
    flags: list[str] = field(default_factory=list)
    unit: str = "1"                   # the box it sits on: the ERS stack unit
    # which of the two new peers it belongs on, 0 or 1, when the old network
    # had two boxes: the old vIST pair, or two stack units. None = either.
    # Keeps the redundancy a device had: an HA pair split across the old A and
    # B switch stays split across the new ones.
    side: int | None = None
    vlans: frozenset[int] = frozenset()   # what the old port carried
    plug: str = ""                    # optic / DAC the old port held
    cable: str = ""                   # RJ45 / SFP: the port it needs; '' unknown
    # Where this link physically is, as well as anything currently knows. The
    # allocator balances whole locality groups onto whole new pairs, so the
    # devices that sat together keep sitting together: a technician walks one
    # rack, and a pair of new leaves is cabled from the ports nearest it.
    #
    # Filled from the END DEVICE's rack when the AixBOMS export covers the
    # port ('zx-31.ue05') - the real answer, and the only one that is right
    # when the new leaves do not go where the old ones were. Without an export
    # it falls back to the OLD vIST pair the link hung off ('gx-a/gx-b'), a
    # free and usually exact proxy. Pass `--aixboms` to get the first;
    # `attachments(audits, locations)` is where it enters.
    location: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return (self.old_switch, self.old_port)


@dataclass
class Attachment:
    """One device as the new switches will see it: a single link, or the links of
    one aggregation split into the two sides that go to the two new peers."""
    kind: str                         # DUAL or SINGLE
    sides: list[list[Link]]           # DUAL: [side A, side B]; SINGLE: [[link]]
    lag: bool = False                 # becomes an MLT on the new switches
    evidence: str = ""                # why the links belong together

    @property
    def links(self) -> list[Link]:
        return [link for side in self.sides for link in side]

    @property
    def order(self) -> tuple[str, tuple[int, tuple[int, ...], str]]:
        first = min(self.links, key=lambda link: (link.old_switch, port_sort_key(link.old_port)))
        return (first.old_switch, port_sort_key(first.old_port))


@dataclass
class Move:
    """Where one old link goes."""
    link: Link
    new_switch: str
    new_port: str
    new_mlt_id: int | None = None
    new_mlt_name: str = ""
    rule: str = ""                    # which rule placed it
    flags: list[str] = field(default_factory=list)

    @property
    def note(self) -> str:
        return "; ".join([self.rule, *self.link.flags, *self.flags])


@dataclass
class NotMoved:
    link: Link
    reason: str


@dataclass
class SwitchFill:
    name: str
    peer: str
    access_ports: int
    dual: int = 0                     # ports used from the bottom (dual-homed)
    single: int = 0                   # ports used from the top (single-homed)
    pinned: int = 0
    # ports that already had a device on them before this migration: a new
    # switch that is already in service, not one fresh from ZTP (R23)
    occupied: int = 0
    # free ports per cage on a mixed model: {'rj45': 3, 'sfp': 10}
    free_by_media: dict[str, int] = field(default_factory=dict)

    @property
    def free(self) -> int:
        return (self.access_ports - self.dual - self.single - self.pinned
                - self.occupied)


@dataclass(frozen=True)
class Placement:
    """What a plan needs beyond the attachments, the new switch names and the
    model: the MLT naming standard, the pins a human set in an edited sheet,
    and which ports of a new switch already have a device on them.

    `pins` is {(old switch, old port): (new switch, new port, new MLT id or
    None, new MLT name)}.

    `in_use` is {new switch: ports already in service}, for a new switch that
    is NOT fresh from ZTP - the case where devices are moved onto a switch
    that is already running with things plugged into it (R23). Those ports are
    not planned onto, so the sheet never sends an installer to a port with a
    cable already in it. Empty is the normal case and is exactly the behaviour
    before it existed: a plan has to work with no connection to the new
    switches at all, so this can only ever be an improvement on what is known,
    never a requirement.
    """
    mlt_name: str = standard.DEFAULT_MLT_NAME
    pins: Pins = field(default_factory=dict)
    in_use: Mapping[str, set[str]] = field(default_factory=dict)


@dataclass
class MigrationPlan:
    layout: Layout
    moves: list[Move] = field(default_factory=list)
    not_moved: list[NotMoved] = field(default_factory=list)
    fill: list[SwitchFill] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)

    def move_for(self, old_switch: str, old_port: str) -> Move | None:
        return self._by_key().get((old_switch, old_port))

    def _by_key(self) -> dict[tuple[str, str], Move]:
        return {m.link.key: m for m in self.moves}

    @property
    def overflow(self) -> list[NotMoved]:
        return [n for n in self.not_moved if n.reason.startswith(OVERFLOW)]

    def module_for(self, move: Move) -> str:
        """The module the new port needs: the one the old port held - none on
        an RJ45 port, where the cable goes straight in."""
        if self.layout.cage(move.new_port) == RJ45:
            return ""
        return move.link.plug


OVERFLOW = "no room"

CAGE_NAMES = {RJ45: "RJ45", SFP: "SFP"}


def _ranges(numbers: list[int]) -> str:
    """[1, 2, 3, 7] -> '1-3, 7'."""
    out: list[str] = []
    for n in sorted(numbers):
        if out and int(out[-1].rsplit("-", 1)[-1]) == n - 1:
            out[-1] = f"{out[-1].split('-')[0]}-{n}"
        else:
            out.append(str(n))
    return ", ".join(out)


# --------------------------------------------------------------------------
# facts -> attachments
# --------------------------------------------------------------------------

def _link(audit: SwitchAudit, p: PortState) -> Link:
    flags = []
    if p.usage == usage.UNCERTAIN:
        flags.append("uncertain: was down - check a device is really there")
    elif p.usage == usage.DEGRADED:
        flags.append("down leg of a live MLT - check the cable")
    if p.downstream:
        # planned like any other attachment, flagged because its port config is
        # not a server's (R6, answered 2026-11-30)
        flags.append(f"downstream switch - check the port config by hand "
                     f"({p.downstream})")
    return Link(audit.name, p.port, p.uid, p.usage,
                p.lldp_neighbor or p.lldp_neighbor_ip or p.name, p.mlt_id, flags,
                unit=_unit(audit.platform, p.port),
                vlans=frozenset(b.vlan for b in p.bindings if b.vlan is not None),
                plug=p.plug, cable=p.cable)


def old_peers(audits: list[SwitchAudit]) -> dict[str, str]:
    """Old switches that form a vIST/IST pair, both directions.

    Two independent signs, either is enough: the IST peer IP is the other switch's
    host, or the IST MLT's LLDP neighbour is the other switch's name.
    """
    by_host = {a.host: a.name for a in audits}
    names = {a.name for a in audits}
    peers: dict[str, str] = {}
    for a in audits:
        candidates = set()
        if a.ist is not None and a.ist.peer_ip in by_host:
            candidates.add(by_host[a.ist.peer_ip])
        ports = {p.port: p for p in a.ports}
        for mlt in a.mlts:
            if mlt.is_ist:
                candidates |= {ports[m].lldp_neighbor for m in mlt.members
                               if m in ports and ports[m].lldp_neighbor in names}
        candidates.discard(a.name)
        if len(candidates) == 1:
            other = candidates.pop()
            peers[a.name] = other
            peers[other] = a.name
    return peers


def _mark_peer_facing_mlts(audit: SwitchAudit, peer: str,
                           ports: Mapping[str, PortState]) -> None:
    """An aggregation whose every member faces the switch's own old pair peer is
    the peer link, whatever it is called.

    The third and last signal for the vIST (the collector supplies the other
    two from the SPB B-VLAN type and the IST VLAN). It lives here because it
    needs `old_peers`, which only exists once the whole run is known. It fires
    only when the peer is in the run and every member sees it: one member
    facing the peer is an ordinary cross-connect, not an IST.
    """
    if not peer:
        return
    for mlt in audit.mlts:
        if mlt.is_infrastructure or not mlt.members:
            continue
        seen = {ports[m].lldp_neighbor for m in mlt.members if m in ports}
        if seen == {peer}:
            mlt.infra_reason = (f"every member faces {peer}, this switch's own "
                                f"old pair peer - the peer link")


def _unit(platform: Platform, port: str) -> str:
    """The physical box a port is on: the stack unit on ERS ('2/7' -> '2'); a
    VOSS chassis is one box."""
    if platform is Platform.ERS and "/" in port:
        return port.split("/", 1)[0]
    return "1"


def _split(links: list[Link]) -> list[list[Link]]:
    """Two sides for the two new peers. Links that already sat on two different
    units (an ERS distributed MLT) keep that split; otherwise they alternate."""
    links = sorted(links, key=lambda link: port_sort_key(link.old_port))
    units = sorted({link.unit for link in links}, key=port_sort_key)
    if len(units) >= PAIR:
        sides: list[list[Link]] = [[], []]
        for link in links:
            sides[units.index(link.unit) % 2].append(link)
        return sides
    return [links[0::2], links[1::2]]


@dataclass
class _Scan:
    """What a pass over the old ports found."""
    out: list[Attachment] = field(default_factory=list)
    not_moved: list[NotMoved] = field(default_factory=list)
    lags: dict[tuple[str, int], list[Link]] = field(default_factory=dict)
    # (switch, MLT id) -> the id its SMLT pairs under on the two cores, None
    # when the MLT is not an SMLT leg
    smlt: dict[tuple[str, int], int | None] = field(default_factory=dict)
    # (switch, MLT id) -> how a person calls it: 'MLT 4', or for an
    # aggregation `show mlt` does not list, its own name ('lacp key 30')
    labels: dict[tuple[str, int], str] = field(default_factory=dict)


def attachments(audits: list[SwitchAudit],
                locations: Mapping[tuple[str, str], str] | None = None,
                ) -> tuple[list[Attachment], list[NotMoved], list[str]]:
    """Every old link that moves, grouped into attachments; what does not move and
    why; and hints a human should look at.

    `locations` is {(old switch, old port): the END DEVICE's rack}, which only
    the cabling documentation knows - the AixBOMS importer's output. A link it
    covers keeps that location and the inference below never runs on it.
    """
    scan = _Scan()
    peers = old_peers(audits)
    ports_by_switch = {a.name: {p.port: p for p in a.ports} for a in audits}
    for audit in sorted(audits, key=lambda a: a.name):
        if audit.reachable:
            _mark_peer_facing_mlts(audit, peers.get(audit.name, ""),
                                   ports_by_switch[audit.name])
            _scan_audit(scan, audit)
    _attach_lags(scan, peers, {a.name for a in audits})
    out = scan.out
    if locations:
        for att in out:
            for link in att.links:
                link.location = locations.get(link.key, link.location)
    _set_locations(out, peers)
    _set_sides([a for a in out if a.kind == SINGLE], peers)
    hints = _teaming_hints([a for a in out if a.kind == SINGLE])
    out.sort(key=lambda a: a.order)
    return out, scan.not_moved, hints


def _set_locations(atts: list[Attachment], peers: Mapping[str, str]) -> None:
    """Name the locality group of every link that does not already have one.

    The old vIST pair, both members under one name, so the two legs of an SMLT
    and every single-homed port of either old switch share a group: they are
    the ports of one row of racks, and they should land on one new pair.

    A link that already carries a location keeps it - that is how the AixBOMS
    importer's end-device racks survive, and a real rack always beats this
    inference.
    """
    for att in atts:
        for link in att.links:
            if link.location:
                continue
            peer = peers.get(link.old_switch, "")
            link.location = ("/".join(sorted((link.old_switch, peer))) if peer
                             else link.old_switch)


def _scan_audit(scan: _Scan, audit: SwitchAudit) -> None:
    """Sort one old switch's ports: not moved, single, or a LAG member."""
    mlts = {m.mlt_id: m for m in audit.mlts}
    for p in sorted(audit.ports, key=lambda x: port_sort_key(x.port)):
        mlt = mlts.get(p.mlt_id) if p.mlt_id is not None else None
        link = _link(audit, p)
        if mlt is not None and mlt.is_infrastructure:
            reason = mlt.infra_reason or "vIST/IST peer link"
            scan.not_moved.append(NotMoved(
                link, f"infrastructure, not moved: {reason} - the new pair has its own"))
            continue
        if p.is_uplink or (mlt is not None and mlt.is_uplink):
            scan.not_moved.append(NotMoved(link, "uplink to the core - the new switch has its own"))
            continue
        if not usage.is_connected(p):
            if p.usage or p.oper_up is not None:
                scan.not_moved.append(NotMoved(
                    link, f"unused ({p.usage or 'down, nothing learned'}) - "
                          f"check at the rack that nothing is plugged in"))
            continue
        if mlt is not None:
            scan.lags.setdefault((audit.name, mlt.mlt_id), []).append(link)
            scan.smlt[(audit.name, mlt.mlt_id)] = _smlt_key(mlt)
            scan.labels[(audit.name, mlt.mlt_id)] = (mlt.name if mlt.origin
                                                     else f"MLT {mlt.mlt_id}")
        else:
            scan.out.append(Attachment(SINGLE, [[link]]))


def _smlt_key(mlt: MltState) -> int | None:
    """The id the two cores pair this SMLT leg under: the SMLT id where the
    switch states one (ERS: `smlt 2` under `interface mlt 5` - it need not be
    the MLT id), else the MLT id of an MLT whose state says smlt (VOSS)."""
    if mlt.smlt_id is not None:
        return mlt.smlt_id
    if "smlt" in (mlt.admin.lower(), mlt.current.lower()):
        return mlt.mlt_id
    return None


def _attach_lags(scan: _Scan, peers: dict[str, str], in_run: set[str]) -> None:
    """One attachment per old LAG; the two legs of an SMLT become one."""
    lags = scan.lags
    by_smlt = {(switch, key): (switch, mlt_id)
               for (switch, mlt_id), key in scan.smlt.items() if key is not None}
    done: set[tuple[str, int]] = set()
    for (switch, mlt_id), links in sorted(lags.items()):
        if (switch, mlt_id) in done:
            continue
        done.add((switch, mlt_id))
        peer = peers.get(switch)
        key = scan.smlt[(switch, mlt_id)]
        smlt = key is not None
        other = by_smlt.get((peer, key)) if key is not None and peer else None
        if other is not None:
            done.add(other)
            (first, first_id), (second, second_id) = sorted([(switch, mlt_id), other])
            sides = [sorted(lags[(name, lag_id)], key=lambda link: port_sort_key(link.old_port))
                     for name, lag_id in ((first, first_id), (second, second_id))]
            scan.out.append(Attachment(DUAL, sides, lag=True,
                                       evidence=f"SMLT {key} on {first} + {second}"))
            continue
        if len(links) == 1:
            link = links[0]
            label = scan.labels[(switch, mlt_id)]
            if smlt and peer and peer not in in_run:
                link.flags.append(f"other SMLT leg is on {peer}, which is not in this run")
            elif smlt and not peer:
                link.flags.append(f"was SMLT {key}: the other leg's switch is not "
                                  f"in this run - planned as a plain port")
            elif smlt:
                link.flags.append(f"was SMLT {key}, but {peer} has no live leg of it "
                                  f"(down or unused there?) - planned as a plain port")
            else:
                link.flags.append(f"was {label} with one link - planned as a plain port")
            scan.out.append(Attachment(SINGLE, [[link]]))
            continue
        scan.out.append(Attachment(DUAL, _split(links), lag=True,
                                   evidence=f"{scan.labels[(switch, mlt_id)]} on {switch}"))


def _set_sides(singles: list[Attachment], peers: dict[str, str]) -> None:
    """The new peer a single-homed link belongs on, where the old network had
    two sides:

    * an old vIST pair: everything on the first old switch goes to the first
      new peer, everything on the second to the second - the old network was
      built A/B, so an HA pair (two firewalls, two NICs) stays split;
    * a stack: only a device whose name is on two units (a server teamed
      across units) - odd units first, even second. Other stack ports have
      no side and are balanced, or one new switch would take a whole stack.
    """
    names_on_units: dict[tuple[str, str], set[str]] = {}
    for att in singles:
        link = att.links[0]
        if link.neighbor:
            names_on_units.setdefault((link.old_switch, link.neighbor), set()).add(link.unit)
    for att in singles:
        link = att.links[0]
        peer = peers.get(link.old_switch)
        if peer:
            link.side = sorted([link.old_switch, peer]).index(link.old_switch)
        elif (link.unit.isdigit() and link.neighbor
              and len(names_on_units[(link.old_switch, link.neighbor)]) >= PAIR):
            link.side = (int(link.unit) - 1) % PAIR


def _teaming_hints(singles: list[Attachment]) -> list[str]:
    """The same neighbour name on two plain ports, one on each side of the old
    pair (or on two stack units), carrying the same VLANs, may be ONE server
    teamed without LACP (R5) - or two servers with the same NIC model, which is
    why this is never acted on. A device's data port and its management port
    (same name, different VLANs, often on another switch) is not a candidate."""
    by_name: dict[str, list[Link]] = {}
    for att in singles:
        link = att.links[0]
        if link.neighbor:
            by_name.setdefault(link.neighbor, []).append(link)
    out = []
    for name, links in sorted(by_name.items()):
        boxes = {(link.old_switch, link.unit) for link in links}
        sides = {link.side for link in links}
        if (len(links) == PAIR and len(boxes) == PAIR and None not in sides
                and len(sides) == PAIR and links[0].vlans == links[1].vlans):
            where = " and ".join(f"{link.old_switch} {link.old_port}" for link in links)
            out.append(f"'{name}' is on {where} with the same VLANs: one server "
                       f"teamed across the pair? Its legs stay one per new peer, "
                       f"as two plain ports - check at the server that it does not "
                       f"expect LACP")
    return out


# --------------------------------------------------------------------------
# attachments -> ports
# --------------------------------------------------------------------------

class _Switch:
    def __init__(self, name: str, peer: str, layout: Layout,
                 occupied: Iterable[int] = ()):
        self.fill = SwitchFill(name, peer, layout.access_ports)
        # `used` is simply "not available", so a port that already has a device
        # on it is seeded here and every placement rule skips it for free: a
        # dual-homed run needs the same free port number on both peers, and an
        # occupied port fragments that space exactly as it should.
        self.used: set[int] = {n for n in occupied if 1 <= n <= layout.access_ports}
        self.fill.occupied = len(self.used)
        self.access = layout.access_ports
        self.layout = layout

    def free(self, number: int, cable: str | None = None) -> bool:
        """Port `number` is free - and, with a `cable`, takes it."""
        return (1 <= number <= self.access and number not in self.used
                and (cable is None or self.layout.takes(number, cable)))

    def free_by_media(self) -> dict[str, int]:
        access = range(1, self.access + 1)
        counts = dict.fromkeys(sorted({self.layout.media[n] for n in access}), 0)
        for n in access:
            if n not in self.used:
                counts[self.layout.media[n]] += 1
        return counts


def _pairs(names: list[str]) -> list[tuple[str, str | None]]:
    return [(names[i], names[i + 1] if i + 1 < len(names) else None)
            for i in range(0, len(names), 2)]


# --------------------------------------------------------------------------
# which new PAIR an attachment goes to (R22, answered 2026-11-30)
# --------------------------------------------------------------------------
# Both placement functions used to walk `_pairs(order)` and return on the
# first pair that fits, so pair 1 was filled to capacity before pair 2 saw a
# single link: 40 links onto two pairs of 24-port leaves gave 20/20/0/0.
# R8 authorised that ("several pairs are filled in order"), but R8 was
# answered when the shape was "a move with consolidation" - and nobody buys a
# second pair so that the first can run at 83%.
#
# The user's rule: four old switches replaced by two new pairs put half on
# each pair - and the halves must follow the RACKS, not the port numbers,
# because an installer walks one rack at a time and a leaf should be cabled
# from the ports nearest it. Those two wants are one rule: walk the
# attachments in locality order and hand each pair its balanced share. The
# groups stay contiguous, so locality is preserved for free; the share is
# equal, so the pairs fill evenly.
#
# This only chooses which pair to TRY FIRST. Everything about placement
# inside a pair is unchanged (dual-homed from port 1 up, single-homed from the
# last access port down, media-aware), and a group that does not fit still
# falls through to the other pairs rather than overflowing - so no input that
# used to be placeable becomes unplaceable.


def _ports_needed(att: Attachment) -> int:
    """Access ports this attachment consumes, counted across both peers."""
    if att.kind == DUAL:
        # the same port number is taken on both peers, even on an uneven side
        return PAIR * max(len(att.sides[0]), len(att.sides[1]))
    return 1


# How rack names order (R24, answered 2026-12-04). The data centre is laid out
# like a table: a rack is `<room>.<row><position>`, the letters name the ROW of
# racks and the number is the position along that row - GX runs ua01 to ul17,
# ZX is two tables, ua-uf 01-15 and ug-ul 01-17. The engineer's rule: "near
# each other in the U* row is more important than the numbers", so the row
# letter sorts first and the number along it second. The room is the leading
# component, so two rooms never interleave.
#
# Why this is not a plain string sort, which would also put ue05 before uf10:
# that only works while every number is written with the same number of
# digits. One rack typed `ua2` instead of `ua02` and a string sort files it
# after `ua10`, splitting the row - silently, and nowhere near this code. So
# every run of digits compares as a number, the same idea as `port_sort_key`
# for ports (which cannot be reused here: it keeps only the digits, and `ue05`
# and `uf05` would then sort equal, losing the row).
_DIGIT_RUN = re.compile(r"(\d+)")


def _location_key(location: str) -> tuple[tuple[int, int, str], ...]:
    """Rack order within a room: row letter first, then position along the row.

    `re.split` on a capturing group alternates text and digits, always starting
    with text, so text only ever meets text and a number only ever a number -
    `(kind, number, text)` keeps the tuple one comparable type for both. An
    empty location (nothing placed it) sorts first, as it did before.
    """
    return tuple((0, int(part), "") if at % 2 else (1, 0, part)
                 for at, part in enumerate(_DIGIT_RUN.split(location.lower())))


def _locality_key(att: Attachment) -> tuple[tuple[tuple[int, int, str], ...],
                                            str, tuple[int, tuple[int, ...], str]]:
    first = min(att.links, key=lambda link: (link.old_switch,
                                             port_sort_key(link.old_port)))
    return (_location_key(first.location), first.old_switch,
            port_sort_key(first.old_port))


def _preferred_pair(atts: list[Attachment], pair_list: list[tuple[str, str | None]],
                    switches: dict[str, _Switch]) -> dict[int, int]:
    """id(attachment) -> the index of the new pair it should be offered first.

    Empty when there is nothing to decide: one pair, no room, or an odd number
    of new switches (the last 'pair' is then half a pair, `_pairs` would
    re-pair a rotated list wrongly, and `make_plan` already reports it).
    """
    if len(pair_list) < PAIR or any(b is None for _, b in pair_list):
        return {}
    room = [sum(switches[n].fill.free for n in pair if n) for pair in pair_list]
    total_room = sum(room)
    demand = sum(_ports_needed(a) for a in atts)
    if not total_room or not demand:
        return {}
    # each pair's share of the work, in proportion to the room it has: equal
    # pairs get equal halves, and a pair that pins have already half-filled
    # asks for less
    target = [min(float(r), demand * r / total_room) for r in room]
    used = [0.0] * len(pair_list)
    at = 0
    out: dict[int, int] = {}
    for att in sorted(atts, key=_locality_key):
        need = _ports_needed(att)
        # move on once this pair has its share - but never skip a pair that is
        # still empty, or one attachment larger than a share would step over it
        while (at + 1 < len(pair_list) and used[at] > 0
                and used[at] + need > target[at]):
            at += 1
        out[id(att)] = at
        used[at] += need
    return out


def _order_from(pair_list: list[tuple[str, str | None]], first: int) -> list[str]:
    """The new-switch names with pair `first` in front, the rest after it in
    their configured order. Whole pairs are rotated, so `_pairs` rebuilds
    exactly the same pairs and 'side 0' still means the same switch."""
    rotated = [*pair_list[first:], *pair_list[:first]]
    return [n for pair in rotated for n in pair if n]


def allocate(atts: list[Attachment], new_switches: list[str], layout: Layout,
             placement: Placement | None = None) -> MigrationPlan:
    """Place every attachment onto the new switches."""
    plan = MigrationPlan(layout=layout)
    placement = placement or Placement()
    mlt_name, pins = placement.mlt_name, placement.pins
    taken = {name: _numbers(ports, layout)
             for name, ports in placement.in_use.items()}
    switches: dict[str, _Switch] = {}
    for a, b in _pairs(new_switches):
        switches[a] = _Switch(a, b or "", layout, taken.get(a, set()))
        if b:
            switches[b] = _Switch(b, a, layout, taken.get(b, set()))
    _in_use_hint(plan, switches, taken)

    remaining = _apply_pins(atts, pins, switches, layout, plan)
    pair_list = _pairs(new_switches)
    # one balanced decision over ALL of them, so a locality group's LAGs and
    # its plain ports land on the same new pair
    prefer = _preferred_pair(remaining, pair_list, switches)

    def order_for(att: Attachment) -> list[str]:
        at = prefer.get(id(att))
        return new_switches if at is None else _order_from(pair_list, at)

    for att in [a for a in remaining if a.kind == DUAL]:
        _place_dual(att, switches, order_for(att), mlt_name, plan)
    singles = [a for a in remaining if a.kind == SINGLE]
    for att in singles:
        _place_single(att, switches, order_for(att), plan)

    for s in switches.values():
        if layout.mixed:
            s.fill.free_by_media = s.free_by_media()
    plan.fill = [s.fill for s in switches.values()]
    plan.moves.sort(key=lambda m: (m.link.old_switch, port_sort_key(m.link.old_port)))
    if plan.overflow:
        plan.problems.append(
            f"{len(plan.overflow)} link(s) did not fit on {', '.join(new_switches)} - "
            f"add another pair to --new-switch, or free ports by hand")
    if layout.mixed:
        _unknown_media_hint(plan)
    _pair_split_hint(plan, pair_list)
    _downstream_hint(plan)
    return plan


def _downstream_hint(plan: MigrationPlan) -> None:
    """Name the ports whose neighbour is another switch, once, for the notes."""
    where = sorted({f"{m.link.old_switch} {m.link.old_port}" for m in plan.moves
                    if any(f.startswith("downstream switch") for f in m.link.flags)})
    if where:
        plan.hints.append(
            f"check: {len(where)} port(s) have another switch on them, not an end "
            f"device - {', '.join(where)}. They are planned like any other link; "
            f"their port config is the part to look at by hand.")


def _numbers(ports: Iterable[str], layout: Layout) -> set[int]:
    """Port names ('1/5') -> the numbers the layout counts in."""
    out = set()
    for port in ports:
        number = layout.number(port)
        if number is not None:
            out.add(number)
    return out


def _in_use_hint(plan: MigrationPlan, switches: Mapping[str, _Switch],
                 taken: Mapping[str, set[int]]) -> None:
    """Say which new switches were planned around, and which were not read.

    The second half matters more than the first: a new switch nobody could
    read may be in service, and silence about it reads as "it is empty".
    """
    busy = sorted(name for name in switches if taken.get(name))
    if busy:
        plan.hints.append(
            "already in service, so the plan keeps off the ports in use: "
            + "; ".join(f"{name} ({switches[name].fill.occupied} port(s))"
                        for name in busy))
    if taken and (quiet := sorted(name for name in switches if name not in taken)):
        plan.hints.append(
            f"check: {', '.join(quiet)} was not read, so a device already "
            f"plugged into it is not known here - --preflight names them per "
            f"port before anything is pasted")


def _pair_split_hint(plan: MigrationPlan, pair_list: list[tuple[str, str | None]]
                     ) -> None:
    """Say which old switches landed on which new pair, once, when it matters.

    The split is the one planning decision a human most wants to sanity-check
    against the floor plan, and the cabling sheet shows it only one row at a
    time."""
    if len(pair_list) < PAIR:
        return
    by_pair: dict[str, set[str]] = {}
    for pair in pair_list:
        names = [n for n in pair if n]
        where = " + ".join(names)
        for move in plan.moves:
            if move.new_switch in names:
                by_pair.setdefault(where, set()).add(move.link.old_switch)
    if len(by_pair) < PAIR:
        return
    parts = [f"{where} <- {', '.join(sorted(olds))}"
             for where, olds in sorted(by_pair.items())]
    plan.hints.append(
        "the work is split evenly across the new pairs, keeping the devices "
        "of one old pair together: " + "; ".join(parts)
        + ". Check it against the floor plan - the split follows the OLD "
          "switches, which is right while the new leaves go where the old "
          "ones were")


def _unknown_media_hint(plan: MigrationPlan) -> None:
    """Links whose media nobody read went to RJ45 ports: one line, not one
    per row - on an ERS run it is every link."""
    unknown = [m for m in plan.moves if not m.link.cable and m.rule != PINNED]
    if not unknown:
        return
    switches = sorted({m.link.old_switch for m in unknown})
    plan.hints.append(
        f"{len(unknown)} link(s) from {', '.join(switches)}: the old switch did not "
        f"report the port media, so they are planned on RJ45 ports. A fibre or DAC "
        f"link among them needs an SFP port - check the cables at the rack and "
        f"move those rows in the sheet")


def _apply_pins(atts: list[Attachment], pins: Pins, switches: dict[str, _Switch],
                layout: Layout, plan: MigrationPlan) -> list[Attachment]:
    remaining = []
    for att in atts:
        pinned = [link for link in att.links if link.key in pins]
        if not pinned:
            remaining.append(att)
            continue
        if len(pinned) < len(att.links):
            loose = [link for link in att.links if link.key not in pins]
            plan.problems.append(
                f"{', '.join(f'{link.old_switch} {link.old_port}' for link in pinned)} "
                f"pinned, but {', '.join(f'{link.old_switch} {link.old_port}' for link in loose)} "
                f"of the same {att.evidence or 'attachment'} not - place those by hand")
            for link in loose:
                plan.not_moved.append(NotMoved(link, "part of a partly pinned aggregation - "
                                                     "place it by hand"))
        for link in pinned:
            new_switch, new_port, mlt_id, name = pins[link.key]
            move = Move(link, new_switch, new_port, mlt_id, name, rule=PINNED)
            if att.lag and mlt_id is None:
                move.flags.append("member of an aggregation, but no NEW MLT ID in the sheet")
            switch = switches.get(new_switch)
            number = layout.number(new_port)
            if switch is None:
                # kept as written - it may be a deliberate placement - but
                # only the switches on --new-switch get a config file, so
                # this link would be in none, without a word
                move.flags.append(f"{new_switch} is not on --new-switch: kept, but "
                                  f"no config file covers it")
                plan.problems.append(
                    f"{link.old_switch} {link.old_port} is pinned to {new_switch} "
                    f"{new_port}, which is not on --new-switch - add it there, or "
                    f"configure that link by hand (no config file covers it)")
            else:
                _check_pin(move, switch, number, layout, plan)
            plan.moves.append(move)
    return remaining


def _check_pin(move: Move, switch: _Switch, number: int | None, layout: Layout,
               plan: MigrationPlan) -> None:
    """What is wrong with a pin onto a switch this run does plan, if anything.

    A pin is a cell a human typed, so every shape of typo arrives here: a port
    the model does not have ('1/0', '1/99'), or one on another slot than the
    layout's ('2/5' on a one-box 5520). Such a port is kept as written - it may
    be a deliberate placement on hardware this run was not told about - but it
    is named, never swallowed, and it is not booked against the pair's free
    ports, because nobody knows whether it exists.
    """
    link, new_switch, new_port = move.link, move.new_switch, move.new_port
    if number is None or not 1 <= number <= layout.ports:
        move.flags.append(f"{new_port} is not a port of this layout "
                          f"({layout.port(1)}-{layout.port(layout.ports)}): kept, "
                          f"but not counted as a planned port")
        plan.problems.append(
            f"{link.old_switch} {link.old_port} is pinned to {new_switch} {new_port}, "
            f"which is not "
            f"a port of the new model ({layout.port(1)}-{layout.port(layout.ports)}) "
            f"- correct the NEW port cell, or place that link by hand")
        return
    if number in switch.used:
        move.flags.append(f"{new_switch} {new_port} is planned twice")
        plan.problems.append(f"{new_switch} {new_port} is planned twice")
    switch.used.add(number)
    if number > layout.access_ports:
        # not booked as a planned port: it is not an access port, and
        # subtracting it from the access budget reported one free port too few
        move.flags.append(f"{new_port} is an uplink port on this layout")
        return
    if (link.cable and not layout.takes(number, link.cable)
            and not _copper_module(link)):
        wrong = (f"{CAGE_NAMES[link.cable]} link pinned on {new_switch} "
                 f"{new_port}, an {CAGE_NAMES[layout.media[number]]} port")
        move.flags.append(wrong)
        plan.problems.append(f"{link.old_switch} {link.old_port}: {wrong}")
    switch.fill.pinned += 1


def _place_dual(att: Attachment, switches: dict[str, _Switch], order: list[str],
                mlt_name: str, plan: MigrationPlan) -> None:
    layout = plan.layout
    n = max(len(att.sides[0]), len(att.sides[1]))
    for a, b in _pairs(order):
        if b is None:
            continue
        sa, sb = switches[a], switches[b]
        start = next((p for p in range(1, layout.access_ports - n + 2)
                      if _fits(sa, p, att.sides[0], n) and _fits(sb, p, att.sides[1], n)),
                     None)
        if start is None:
            continue
        mlt_id, name, flags = None, "", []
        if att.lag:
            try:
                mlt_id = standard.mlt_id_for_new_lag(layout.port(start))
                name = standard.mlt_name_for_new_lag(layout.port(start), mlt_name)
            except standard.ConventionError as exc:
                flags.append(f"set the MLT id by hand: {exc}")
        if len(att.sides[0]) != len(att.sides[1]):
            flags.append(f"uneven: {len(att.sides[0])} link(s) on {a}, "
                         f"{len(att.sides[1])} on {b}")
        rule = (f"dual-homed ({att.evidence})" if att.evidence else "dual-homed")
        for switch, side in ((sa, att.sides[0]), (sb, att.sides[1])):
            for i, link in enumerate(side):
                switch.used.add(start + i)
                switch.fill.dual += 1
                plan.moves.append(Move(link, switch.fill.name, layout.port(start + i),
                                       mlt_id, name, rule, list(flags)))
        return
    media = f" ({_cables(att.links)})" if layout.mixed else ""
    for link in att.links:
        plan.not_moved.append(NotMoved(link, f"{OVERFLOW}: dual-homed, {n} port(s){media} "
                                             f"needed on both peers"))


def _copper_module(link: Link) -> bool:
    """A copper SFP: planned on SFP with its module, but an RJ45 port takes
    its patch cable just as well - a choice for a human, never a problem."""
    return link.cable == SFP and is_copper(link.plug)


def _fits(switch: _Switch, start: int, side: list[Link], n: int) -> bool:
    """Ports start..start+n-1 are free on `switch`, each taking the cable of the
    side's link at that position (a shorter side leaves its last ports free)."""
    return all(switch.free(start + i, side[i].cable if i < len(side) else None)
               for i in range(n))


def _cables(links: list[Link]) -> str:
    return " + ".join(sorted({CAGE_NAMES[link.cable or RJ45] for link in links}))


def _place_single(att: Attachment, switches: dict[str, _Switch], order: list[str],
                  plan: MigrationPlan) -> None:
    link = att.links[0]
    for a, b in _pairs(order):
        candidates = [switches[a]] + ([switches[b]] if b else [])
        if link.side is not None and b:
            # the side it had: old A -> new A, so an HA pair stays split
            wanted = candidates[link.side]
            candidates = [wanted, *[s for s in candidates if s is not wanted]]
        else:
            # no side: balance inside the pair, fewer single-homed links first
            candidates.sort(key=lambda s: (s.fill.single, order.index(s.fill.name)))
            wanted = None
        for switch in candidates:
            number = next((p for p in range(switch.access, 0, -1)
                           if switch.free(p, link.cable)), None)
            if number is None:
                continue
            switch.used.add(number)
            switch.fill.single += 1
            move = Move(link, switch.fill.name, f"{plan.layout.slot}/{number}",
                        rule="single-homed")
            if wanted is not None and switch is not wanted:
                move.flags.append(f"belongs on {wanted.fill.name} (its old side), "
                                  f"which is full - its partner may be on the same switch")
            plan.moves.append(move)
            return
    if not plan.layout.mixed:
        plan.not_moved.append(NotMoved(link, f"{OVERFLOW}: single-homed"))
    elif _copper_module(link):
        plan.not_moved.append(NotMoved(
            link, f"{OVERFLOW}: single-homed, no free SFP port - its copper module's "
                  f"cable also fits a free RJ45 port (pin it in the sheet)"))
    elif link.cable == SFP:
        plan.not_moved.append(NotMoved(link, f"{OVERFLOW}: single-homed, no free SFP port"))
    else:
        plan.not_moved.append(NotMoved(
            link, f"{OVERFLOW}: single-homed, no free RJ45 port - a free SFP port "
                  f"with a 1000BASE-T module would take it (pin it in the sheet)"))


# --------------------------------------------------------------------------

def make_plan(audits: list[SwitchAudit], new_switches: list[str], layout: Layout,
              placement: Placement | None = None,
              locations: Mapping[tuple[str, str], str] | None = None) -> MigrationPlan:
    """The whole plan from the collected old switches."""
    if not new_switches:
        raise ValueError("a plan needs the new switch names (--new-switch A,B)")
    atts, not_moved, hints = attachments(audits, locations)
    plan = allocate(atts, new_switches, layout, placement)
    plan.not_moved = not_moved + plan.not_moved
    plan.hints = hints + plan.hints
    if len(new_switches) % 2:
        plan.problems.append(
            f"{new_switches[-1]} has no peer on --new-switch: dual-homed links "
            f"never go there")
    return plan


def uids_from_sheet(rows: Iterable[CablingRow]) -> dict[PortKey, str]:
    """The Port IDs an earlier sheet gave, so a re-plan keeps them."""
    return {(r.old_switch, r.old_port): r.uid for r in rows if r.uid}


def pins_from_sheet(rows: Iterable[CablingRow]) -> Pins:
    """The NEW entries of an edited cabling sheet, as pins for the next plan."""
    return {(r.old_switch, r.old_port): (r.new_switch, r.new_port, r.new_mlt_id,
                                         r.new_mlt_name)
            for r in rows if r.new_switch and r.new_port}
