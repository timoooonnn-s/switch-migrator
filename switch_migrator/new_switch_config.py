"""The config for each NEW switch, from the plan (council decision D3).

One file per new switch, holding ONLY what this tool is for (round 2, R9/R10):

1. MLTs - definition and interface block, 4xx id, SMLT towards the peer, LACP only
   where the old aggregation ran it;
2. ports - in the two phases the switch itself prints (phase I `encapsulation dot1q`
   for ports that carry tagged traffic, phase II flex-UNI and the access hygiene
   lines from `plan.port_lines`);
3. I-SID services - flex-UNI `i-sid <id> elan` with `c-vid <vlan> port|mlt ...`
   and `untagged-traffic port|mlt ...`, on the NEW ports.

Everything ZTP owns (domain, DNS, syslog, SSH, SNMP, mgmt) and the vIST / NNI
uplinks have no code path here: they cannot appear by accident.

What goes on a port comes from the OLD port's VLAN bindings - which VLANs, tagged or
untagged - read from the old running-config. The I-SID per VLAN is resolved in the
order of `isid.resolve`: excluded -> explicit decision -> the I-SID the old switch or
the fabric already uses -> a commented-out [REVIEW] block plus a decision worksheet.
Nothing is guessed.

Lines no real capture shows yet are marked [UNVERIFIED] and listed in the header, so
the first box is where they get checked, not the hundredth. Since capture C6
(2026-12-03) there are none left; the mechanism stays for the next one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from switch_migrator import standard
from switch_migrator.config import Config
from switch_migrator.isid import IsidDecision, resolve
from switch_migrator.mlt_generate import LACP_ON, MltPlan, auto_sense_off, render_sections
from switch_migrator.models import (
    BOTH,
    TAGGED,
    UNTAGGED,
    MltState,
    PortState,
    SwitchAudit,
    VlanBinding,
)
from switch_migrator.parsers.common import port_sort_key
from switch_migrator.plan import MigrationPlan, Move

# What no capture has shown yet, named in the header of every file that uses it.
#
# There were three of these and all three are now settled, so nothing is marked
# [UNVERIFIED] any more:
#
# * `mlt <id> encapsulation dot1q` on an LACP MLT - lab round 4 with both
#   members (tests/fixtures/voss_94_lab3/r4_*);
# * LACP members joining from the port side - the 9.4 lab6 build, whose LACP
#   MLTs were up with their members and no `mlt N member` line (D19);
# * `untagged-traffic mlt <id>` - **capture C6, 2026-12-03.** The last one, and
#   the one the lab could not settle, because what was missing was never the
#   spelling but the PASTE. C6 is a production MLT block pasted onto a
#   production switch, and its untagged variant ends `i-sid 2500695 elan` /
#   `untagged-traffic mlt 409`.
#
# The mechanism stays, with nothing in it. It is cheap to keep and the next
# line nobody has seen pasted will want it - and the lesson from the first
# three is in the history: the header listed all three for months after two
# were answered, which costs the marker its meaning, because a list of three
# where one is real gets read as boilerplate and then the real one is skipped
# too. An entry here is removed the day its capture arrives.
#
# global config an LACP SMLT needs that this file cannot know: the vIST pair's
LACP_SMLT_SYS_ID = ("an LACP SMLT needs the same 'lacp smlt-sys-id' on both peers "
                    "(vIST pair setup - not in this file; a 9.4 switch warns about it "
                    "on every 'smlt')")


@dataclass
class NewSwitchConfig:
    switch: str
    text: str
    decisions: list[IsidDecision] = field(default_factory=list)   # need a human
    problems: list[str] = field(default_factory=list)
    unverified: list[str] = field(default_factory=list)


@dataclass
class _Target:
    kind: str          # "port" or "mlt"
    ident: str         # '1/24' or '401'

    @property
    def sort(self) -> tuple[int, tuple[int, tuple[int, ...], str]]:
        return (0 if self.kind == "mlt" else 1, port_sort_key(self.ident))


@dataclass
class _Service:
    isid: int
    source: str
    cvids: dict[int, list[_Target]] = field(default_factory=dict)
    untagged: list[_Target] = field(default_factory=list)


@dataclass(frozen=True)
class _Use:
    """One binding as it lands on a target: the VLAN, how it egresses
    ('t' tagged, 'u' untagged) and where it came from, for messages."""
    vlan: int | None
    kinds: tuple[str, ...]
    where: str


@dataclass
class _Sections:
    """The rendered parts of one new switch's config.

    `mlt_blocks` is one list per MLT (member ports, the MLT, `interface mlt`)
    and `ports` one block per port that is not in a LAG. The two phases a
    `show running-config` prints are gone: the device SPLITS `encapsulation
    dot1q` from the rest because that is how it replays a config on boot, while
    a paste into a live switch takes the port in one block - which is what the
    production paste does, and it is one block per port a person can read
    against one port on the faceplate.
    """
    mlt_plans: list[MltPlan] = field(default_factory=list)
    auto_sense: list[str] = field(default_factory=list)
    mlt_blocks: list[list[str]] = field(default_factory=list)
    ports: list[str] = field(default_factory=list)


class _Builder:
    def __init__(self, switch: str, plan: MigrationPlan, audits: list[SwitchAudit],
                 cfg: Config):
        self.switch = switch
        self.plan = plan
        self.cfg = cfg
        # the company standard names ports only on a management switch
        self.name_ports = cfg.is_management_switch(switch)
        self.ports = {(a.name, p.port): p for a in audits for p in a.ports}
        self.mlts = {(a.name, m.mlt_id): m for a in audits for m in a.mlts}
        self.vlan_names = {v.vlan_id: v.name for a in audits for v in a.vlans}
        self.services: dict[int, _Service] = {}
        self.review: dict[int, tuple[IsidDecision, list[tuple[str, _Target]]]] = {}
        self.notes: list[str] = []          # comments for the I-SID section
        self.problems: list[str] = []
        self.unverified: set[str] = set()
        self.global_notes: set[str] = set()    # global config this file needs
        self.lacp = False                       # any LACP MLT: LACP on globally
        self.decisions: dict[int, IsidDecision] = {}
        self.untagged_isid: dict[str, int] = {}   # target -> the I-SID it is untagged in
        # new MLT id -> services pooled across both peers (see `peer_services`)
        self.pooled: dict[int, list[VlanBinding]] = {}

    # -- bindings -> services ------------------------------------------------
    def bind(self, target: _Target, bindings: list[VlanBinding], where: str) -> bool:
        """Add a port's or MLT's bindings to the services. True if anything on it
        egresses tagged (so a port needs phase I)."""
        tagged = False
        for b in bindings:
            kinds = {TAGGED: ("t",), UNTAGGED: ("u",), BOTH: ("t", "u")}.get(
                b.tagging, ("t",))
            if not b.tagging and b.vlan is not None:
                self.problems.append(
                    f"{where}: the old switch did not say whether VLAN {b.vlan} is "
                    f"tagged or untagged - emitted as a tagged c-vid; check it (was "
                    f"the old running-config read?)")
            if b.vlan is None:
                if b.isid is None:
                    continue
                self._add(b.isid, "the old switch", target, _Use(None, ("u",), where))
                continue
            if b.vlan in standard.RESERVED_VLAN_IDS:
                self.notes.append(f"# VLAN {b.vlan} on {where}: reserved estate-wide "
                                  f"- not configured")
                continue
            decision = resolve(b.vlan, self.vlan_names.get(b.vlan, ""), self.cfg, b.isid)
            if decision.excluded:
                self.notes.append(f"# VLAN {b.vlan} on {where}: excluded in config.yaml "
                                  f"- not configured")
                continue
            if kinds == ("t", "u"):
                # a 9.4 switch refuses c-vid AND untagged-traffic of one I-SID
                # on one port ("cannot be configured for different c-vid for
                # same I-SID") - and with the port in a list, every other port
                # of that line lost its service too
                kinds = ("t",)
                self.problems.append(
                    f"{where}: VLAN {b.vlan} was tagged AND the native VLAN on the "
                    f"old port - flex-UNI cannot carry a c-vid and untagged traffic "
                    f"of one I-SID on one port. Emitted as tagged c-vid only; if the "
                    f"device also sends untagged frames, decide by hand")
            if decision.needs_decision:
                self.decisions[b.vlan] = decision
                self.review.setdefault(b.vlan, (decision, []))[1].append(
                    ("".join(k for k in kinds), target))
                tagged = tagged or "t" in kinds
                continue
            source = {"explicit": "your decision in config.yaml",
                      "fabric": "the old switch / the fabric"}.get(decision.source,
                                                                    decision.source)
            assert decision.isid is not None   # explicit and fabric decisions carry one
            if decision.source == "fabric" and decision.candidates \
                    and decision.isid not in decision.candidates:
                # VLAN numbers are local and the fabric is not: an attachment
                # outside the convention may be another site's service that
                # happens to use the same VLAN id
                source = "the fabric - NOT the convention, check it"
                self.problems.append(
                    f"{where}: VLAN {b.vlan} gets I-SID {decision.isid} because the "
                    f"old switch or the DvR controllers use it, but it is not a "
                    f"convention I-SID for this VLAN "
                    f"({' / '.join(map(str, decision.candidates)) or 'no offsets'}) - "
                    f"make sure it is this site's service, then record it under "
                    f"isid_conventions.explicit")
            self._add(decision.isid, source, target, _Use(b.vlan, kinds, where))
            tagged = tagged or "t" in kinds
        return tagged

    def _add(self, isid: int, source: str, target: _Target, use: _Use) -> None:
        vlan, kinds, where = use.vlan, use.kinds, use.where
        service = self.services.setdefault(isid, _Service(isid, source))
        tagged_here = any(target in ts for ts in service.cvids.values())
        if "t" in kinds and vlan is not None:
            if target in service.untagged:
                self.problems.append(
                    f"{where}: VLAN {vlan} would be a c-vid of I-SID {isid}, which "
                    f"this port already carries untagged - one I-SID is either "
                    f"tagged or untagged on a port; the c-vid is left out")
            else:
                service.cvids.setdefault(vlan, []).append(target)
        if "u" in kinds and tagged_here:
            self.problems.append(
                f"{where}: untagged traffic of I-SID {isid}, which this port already "
                f"carries as a c-vid - one I-SID is either tagged or untagged on a "
                f"port; the untagged-traffic line is left out")
            return
        if "u" in kinds:
            key = f"{target.kind} {target.ident}"
            other = self.untagged_isid.get(key)
            if other is not None and other != isid:
                self.problems.append(
                    f"{where}: untagged traffic would land in I-SID {other} AND {isid} "
                    f"- one port has one untagged service; fix the old port's "
                    f"tagging in the sheet")
                return
            self.untagged_isid[key] = isid
            service.untagged.append(target)


def _lacp(ports: list[PortState]) -> bool | None:
    states = {p.lacp for p in ports} - {None}
    if True in states:
        return True
    return False if states == {False} else None


def _comment_for(move: Move, port: PortState | None) -> list[str]:
    seen = (port.lldp_neighbor or port.lldp_neighbor_ip) if port else ""
    head = (f"# {move.new_port} <- {move.link.old_switch} {move.link.old_port}"
            + (f" ({seen})" if seen else "") + f" - {move.rule}")
    return [head] + [f"# [!] {flag}" for flag in [*move.link.flags, *move.flags]]


def render_switch(switch: str, plan: MigrationPlan, audits: list[SwitchAudit],
                  cfg: Config,
                  pooled: Mapping[int, list[VlanBinding]] | None = None
                  ) -> NewSwitchConfig:
    b = _Builder(switch, plan, audits, cfg)
    # the services pooled across BOTH new peers of each MLT; computed once per
    # run by `peer_services`. Defaulted here so a caller rendering one switch on
    # its own still works - it then simply has nothing to pool.
    b.pooled = dict(pooled or {})
    moves = sorted((m for m in plan.moves if m.new_switch == switch),
                   key=lambda m: port_sort_key(m.new_port))
    peer = next((f.peer for f in plan.fill if f.name == switch), "")

    lags: dict[int, list[Move]] = {}
    plain: list[Move] = []
    for move in moves:
        (lags.setdefault(move.new_mlt_id, []) if move.new_mlt_id is not None
         else plain).append(move)
    sec = _Sections()
    for mlt_id, members in sorted(lags.items()):
        _render_lag(b, sec, mlt_id, members, peer)
    for move in plain:
        _render_plain_port(b, sec, move)

    mlt = render_sections(sec.mlt_plans, cfg.plan.mlt_member_lines,
                          cfg.plan.auto_sense_off)
    sec.mlt_blocks = mlt.blocks
    if cfg.plan.auto_sense_off:
        # only where the site asks for it: see `mlt_generate.auto_sense_off`
        sec.auto_sense = auto_sense_off([m.new_port for m in moves])
    text = _assemble(b, peer, moves, sec)
    return NewSwitchConfig(switch, text, sorted(b.decisions.values(),
                                                 key=lambda d: d.vlan_id),
                           b.problems, sorted(b.unverified))


def _render_lag(b: _Builder, sec: _Sections, mlt_id: int, members: list[Move],
                peer: str) -> None:
    """One MLT of the plan: its definition, its services, its member ports."""
    old_ports = [b.ports.get(m.link.key) for m in members]
    old_mlts: list[MltState] = [b.mlts[(m.link.old_switch, m.link.old_mlt_id)]
                                for m in members if m.link.old_mlt_id is not None
                                and (m.link.old_switch, m.link.old_mlt_id) in b.mlts]
    lacp = _lacp([p for p in old_ports if p is not None])
    problems = []
    if lacp is None:
        problems.append("LACP unknown: the old aggregation's LACP state was not "
                        "read - add 'lacp enable key <id>' by hand if the far "
                        "end runs it")
    own = _dedupe(old_mlts[0].bindings if old_mlts and old_mlts[0].bindings else
                  [x for p in old_ports if p is not None for x in p.bindings])
    bindings, added = _pooled_bindings(b, mlt_id, own)
    if added:
        # b.problems, not the MltPlan's: this has to reach the file's own
        # "PROBLEMS - read these first" header, because a service added for the
        # peer's sake is a decision the engineer must agree with before pasting
        b.problems.append(
            f"VLAN(s) {', '.join(map(str, added))} are on this SMLT's other peer "
            f"but were NOT on the old leg that lands here. An SMLT must carry the "
            f"same services on both peers (a Layer 2 VSN created on one vIST peer "
            f"must exist on the other), so they have been added to MLT {mlt_id} "
            f"here too. Usually one old trunk was missing a VLAN - check which "
            f"old leg is right before pasting")
    target = _Target("mlt", str(mlt_id))
    tagged = b.bind(target, _dedupe(bindings), f"MLT {mlt_id}")
    if lacp:
        b.lacp = True
        if peer:
            b.global_notes.add(LACP_SMLT_SYS_ID)
    sec.mlt_plans.append(MltPlan(
        switch=b.switch, mlt_id=mlt_id,
        name=members[0].new_mlt_name or _template_name(members[0].new_port, mlt_id,
                                                       b.cfg.plan.mlt_name),
        members=sorted({m.new_port for m in members}, key=port_sort_key),
        smlt=bool(peer), lacp=lacp, flex_uni=True,
        id_source="from the plan (4xx of the first port)",
        old_mlt=", ".join(sorted({f"{m.link.old_switch} MLT {m.link.old_mlt_id}"
                                  for m in members if m.link.old_mlt_id is not None})),
        neighbors=sorted({p.lldp_neighbor for p in old_ports if p and p.lldp_neighbor}),
        vlans=sorted({x.vlan for x in bindings if x.vlan is not None}),
        problems=problems, tagged=tagged))
    # the member ports are rendered by `mlt_generate.member_port_block`, so the
    # two generators cannot drift apart again; this only hands it the per-port
    # annotations it cannot know - where the link came from, and the name a
    # management switch puts on a port
    plan_of = sec.mlt_plans[-1]
    for move in members:
        port = b.ports.get(move.link.key)
        plan_of.member_notes[move.new_port] = _comment_for(move, port)
        if port and port.name and b.name_ports:
            plan_of.member_names[move.new_port] = port.name


def _render_plain_port(b: _Builder, sec: _Sections, move: Move) -> None:
    """One port that is not in a LAG, in one block, as the production paste
    writes it (capture C6).

    `encapsulation dot1q` is emitted whether or not the port carries a c-vid.
    It used to be the test for the whole phase-I block, so an access port whose
    only service is untagged got no `encapsulation dot1q` at all - and both
    production port blocks have it, the tagged one and the untagged one.

    `untagged-frames-discard` is new here too, and only on a port that carries
    a c-vid: C6 has it on the tagged port and not on the untagged one, which is
    the only way round that works. On a tagged port it drops what arrives
    without a tag instead of letting it into a service nobody chose; on an
    untagged port it would discard the port's entire reason for existing.
    """
    port = b.ports.get(move.link.key)
    target = _Target("port", move.new_port)
    where = f"{move.new_port} (old {move.link.old_switch} {move.link.old_port})"
    bindings, carried = _plain_port_bindings(b, move, port)
    tagged = b.bind(target, _dedupe(bindings), where)
    notes: list[str] = []
    if carried:
        notes.append(f"# [!] services carried over from {carried}: the old port "
                     f"had none of its own (on a flex-UNI/CVLAN BEB the c-vids "
                     f"sit on the MLT, not on its member ports)")
        b.problems.append(
            f"{where}: the old port's services were configured on {carried}, "
            f"which this link leaves behind - its c-vids have been carried onto "
            f"the new port. Check they are the services this device needs")
    elif not bindings:
        b.problems.append(
            f"{where}: no VLAN on the old port and none on any MLT it belonged "
            f"to, so the port would be flex-UNI in NO I-SID and would forward "
            f"nothing. Either the old running-config was not read, or this port "
            f"really carried no service - decide before pasting")
    sec.ports += ["", *_comment_for(move, port), *notes,
                  f"interface GigabitEthernet {move.new_port}"]
    if port and port.name and b.name_ports:
        sec.ports.append(f'name "{port.name}"')
    sec.ports.append("encapsulation dot1q")
    if tagged:
        sec.ports.append("untagged-frames-discard")
    sec.ports += ["default-vlan-id 0", "flex-uni enable"]
    if port is not None and port.admin_up is False:
        sec.ports.append("# [!] was admin-down on the old switch")
        sec.ports.append("shutdown")
    else:
        sec.ports.append("no shutdown")
    sec.ports += [*standard.with_confirmations(b.cfg.plan.port_lines), "exit"]


def _pooled_bindings(b: _Builder, mlt_id: int, own: list[VlanBinding]
                     ) -> tuple[list[VlanBinding], list[int]]:
    """This peer's services for `mlt_id`, widened to what both peers need.

    Returns the bindings to emit and the VLAN ids that this peer's own old leg
    did not have. See `peer_services` for why the union rather than a refusal.
    """
    pooled = b.pooled.get(mlt_id)
    if not pooled:
        return own, []
    mine = {(x.vlan, x.tagging) for x in own}
    extra = [x for x in pooled if (x.vlan, x.tagging) not in mine]
    if not extra:
        return own, []
    added = sorted({x.vlan for x in extra if x.vlan is not None}
                   - {x.vlan for x in own if x.vlan is not None})
    return _dedupe([*own, *extra]), added


def _plain_port_bindings(b: _Builder, move: Move, port: PortState | None
                         ) -> tuple[list[VlanBinding], str]:
    """The services a port that is NOT in a new LAG should carry, and where they
    came from if they were not on the old port itself.

    Bindings are collected from member ports UP onto their MLT; nothing pushes
    an MLT's services DOWN onto its members. On a flex-UNI or CVLAN BEB the
    services live on the MLT (`c-vid 695 mlt 197`, or the VLAN IDS column of
    `show mlt`), so a member port's own binding list is empty. Consolidation
    routinely turns an aggregation into a plain port - a one-live-leg MLT, an
    SMLT whose peer is not in this run, a one-link MLT - and the port was then
    rendered with no service at all: flex-UNI enabled, in no I-SID, forwarding
    nothing, while the link came up and the verification passed it.

    So when the old port has no bindings of its own and belonged to an old MLT
    that does, the MLT's services are what the device was actually getting and
    they are carried over - never silently: the caller names the source in the
    config and raises a problem, because an aggregation becoming a single port
    is a change the engineer has to agree with.
    """
    own = list(port.bindings) if port is not None else []
    if own or port is None or move.link.old_mlt_id is None:
        return own, ""
    mlt = b.mlts.get((move.link.old_switch, move.link.old_mlt_id))
    if mlt is None or not mlt.bindings:
        return own, ""
    label = f"{move.link.old_switch} MLT {mlt.mlt_id}"
    return list(mlt.bindings), f"{label} ({mlt.name})" if mlt.name else label


def _template_name(first_port: str, mlt_id: int, template: str) -> str:
    """The standard's MLT name for a LAG on `first_port` - never the device's."""
    try:
        return standard.mlt_name_for_new_lag(first_port, template)
    except standard.ConventionError:
        return f"MLT{mlt_id}"


def _dedupe(bindings: list[VlanBinding]) -> list[VlanBinding]:
    seen, out = set(), []
    for x in bindings:
        if (x.vlan, x.isid, x.tagging) not in seen:
            seen.add((x.vlan, x.isid, x.tagging))
            out.append(x)
    return out


def _targets(targets: list[_Target]) -> list[str]:
    """'mlt 401', 'port 1/1', 'port 1/24' - one line per target. A switch
    refuses a whole line when one port of it does not fit, and a refused
    list took every other port's service down with it."""
    ports = sorted({t.ident for t in targets if t.kind == "port"}, key=port_sort_key)
    mlts = sorted({t.ident for t in targets if t.kind == "mlt"}, key=port_sort_key)
    return [f"mlt {m}" for m in mlts] + [f"port {p}" for p in ports]


_BAR = "# " + "=" * 74


def _header(b: _Builder, peer: str, moves: list[Move]) -> list[str]:
    """What the config is, what it leaves out, and what to read first."""
    switch, plan, bar = b.switch, b.plan, _BAR
    olds = sorted({m.link.old_switch for m in moves})
    out = [bar, f"# NEW SWITCH CONFIG - {switch} - GENERATED, REVIEW BEFORE PASTING",
           f"# From the plan: {len(moves)} link(s) from {', '.join(olds) or '-'}"
           + (f"; SMLT peer {peer}" if peer else "; no peer (no SMLT)"),
           f"# Access ports 1/1-1/{plan.layout.access_ports}; the last "
           f"{plan.layout.uplinks} are uplinks and are not touched.",
           "#",
           "# Contains ONLY the MLTs, the ports and the flex-UNI I-SID services.",
           "# Not here, on purpose: everything ZTP set (domain, DNS, syslog, SSH, SNMP,",
           "# mgmt) and the vIST / NNI uplinks.",
           "# Apply after review: enable / configure terminal / <paste> / end",
           "#",
           # D46's consistency argument, applied to the third file in this
           # family: the extract says it, the ERS draft says it, and this one
           # names MORE devices than either - the switch, the old switches and
           # the SMLT peer above, and the far end of every link in the port
           # comments below (which is a server's name, not a switch's).
           "# NOT ANONYMISED: this file names the switches above and, per port,",
           "#   the end device at the far end of each link. Before it leaves the",
           "#   building run:  switch-migrator anonymize <file> <copy>"]
    if b.unverified:
        out += ["#", "# UNVERIFIED - no real capture shows these yet; check them on the",
                "# first switch before pasting the rest:"]
        out += [f"#   - {u}" for u in sorted(b.unverified)]
    if b.global_notes:
        out += ["#", "# NEEDS GLOBAL CONFIG THIS FILE CANNOT SET:"]
        out += [f"#   - {n}" for n in sorted(b.global_notes)]
    if b.decisions:
        out += ["#", f"# DECISIONS NEEDED: {len(b.decisions)} VLAN(s) have no I-SID "
                     f"yet - their services are commented out below.",
                f"#   See {switch}.isid-decisions.txt; record the choice under "
                f"isid_conventions.explicit and plan again."]
    if b.problems:
        out += ["#", "# PROBLEMS - read these first:"]
        out += [f"# [!] {p}" for p in b.problems]
    out.append(bar)
    return out


def _assemble(b: _Builder, peer: str, moves: list[Move], sec: _Sections) -> str:
    out = _header(b, peer, moves)
    if sec.auto_sense:
        out += ["", "#", "# PORTS: AUTO-SENSE OFF - a safety net, silently accepted where "
                "it is off already;", "# a port left in auto-sense refuses to become "
                "an MLT member", "#", *sec.auto_sense]
    if sec.mlt_blocks:
        out += ["", "#", "# MLT CONFIGURATION - member ports, then the MLT, "
                "per MLT", "#"]
        for block in sec.mlt_blocks:
            out += block
    if sec.ports:
        out += ["", "#", "# PORT CONFIGURATION - one block per port", "#",
                *sec.ports]
    if b.lacp:
        out += ["", "#", "# LACP CONFIGURATION - on globally, last: a fresh switch has it",
                "# off, and without it no port runs LACP", "#", *LACP_ON]

    services = _service_lines(b)
    if services or b.notes:
        out += ["", "#", "# I-SID CONFIGURATION", "#", *b.notes, *services]
    if not moves:
        out += ["", "# (the plan puts nothing on this switch)"]
    return "\n".join(out).rstrip() + "\n"


def _service_lines(b: _Builder) -> list[str]:
    """The I-SID services, then the ones waiting for a decision (commented out)."""
    services: list[str] = []
    for isid in sorted(b.services):
        s = b.services[isid]
        services += ["", f"# from {s.source}", f"i-sid {isid} elan"]
        for vlan in sorted(s.cvids):
            services += [f"c-vid {vlan} {t}" for t in _targets(s.cvids[vlan])]
        services += [f"untagged-traffic {t}" for t in _targets(s.untagged)]
        services.append("exit")
    for vlan, (decision, uses) in sorted(b.review.items()):
        cands = " / ".join(map(str, decision.candidates)) or "(no offsets configured)"
        name = f" ({decision.vlan_name})" if decision.vlan_name else ""
        services += ["", f"# [REVIEW] VLAN {vlan}{name}: I-SID undecided - candidates "
                         f"{cands}. Decide, then plan again:", "# i-sid <ISID> elan"]
        tagged = [t for kinds, t in uses if "t" in kinds]
        untagged = [t for kinds, t in uses if "u" in kinds]
        services += [f"# c-vid {vlan} {t}" for t in _targets(tagged)]
        services += [f"# untagged-traffic {t}" for t in _targets(untagged)]
        services.append("# exit")
    return services


def peer_services(plan: MigrationPlan, audits: list[SwitchAudit]
                  ) -> dict[str, dict[int, list[VlanBinding]]]:
    """{new switch: {new MLT id: the services that MLT must carry}}, pooled
    across BOTH new peers of each SMLT - and across those two only.

    An SMLT is one object spanning two switches, but the config is rendered one
    switch at a time, and each peer's MLT took its services from the old leg
    that landed on THAT peer. Two old legs carrying different VLAN sets
    therefore produced two different services on the two halves of one SMLT -
    `leaf-a` with `c-vid 100 mlt 401`, `leaf-b` with `c-vid 100` and
    `c-vid 300` - and nothing said so.

    The platform does not complain: each config is locally valid and a switch
    has no view of its peer's UNI table. The vendor forbids it anyway -

        "if a Layer 2 VSN is created on one vIST Peer, it must also be created
        on the other vIST peer"
        -- Fabric Engine 9.1 User Guide, Configure SMLT Parameters for SPBM

    - because frames the device hashes onto the leg without the I-SID arrive on
    a (port, VID) pair with no Switched-UNI endpoint and are dropped at
    ingress. Half of that VLAN's flows disappear, deterministically per flow,
    with link-up, LACP-up and `show mlt` green on both peers. It passes
    `--check-config` and it passes `--verify-migration`.

    So the union is what the device needs and the union is what is emitted. The
    caller names every VLAN it had to add, per peer, as a problem: almost always
    one old trunk was missing a VLAN, which is a data defect somebody has to
    look at, not a design.

    **Pooled per vIST PAIR, not per MLT id.** An MLT id is unique on a switch,
    not in a window. Dual-homed links are placed from port 1 up on every pair
    (D26 fills two pairs evenly), and the id follows the first member port
    (`400 + port`), so `leaf1-a/leaf1-b` and `leaf2-a/leaf2-b` both get MLT 401
    for two unrelated end devices. Keyed by id alone, the union crossed the
    pairs: each pair's MLT 401 was given the OTHER pair's VLANs as well, which
    is a Switched-UNI endpoint for a service that pair never carried - and both
    peers were then told, as a problem to look at, that a VLAN "was missing
    from the old trunk". The pair is the SMLT's identity, so the pair is the
    key; a switch with no peer pools only with itself.
    """
    mlts = {(a.name, m.mlt_id): m for a in audits for m in a.mlts}
    # the two switches one SMLT spans, canonical from either side
    pair_of = {f.name: tuple(sorted({f.name, f.peer} - {""})) for f in plan.fill}
    pooled: dict[tuple[str, ...], dict[int, list[VlanBinding]]] = {}
    for move in plan.moves:
        pair = pair_of.get(move.new_switch)
        if move.new_mlt_id is None or move.link.old_mlt_id is None or pair is None:
            continue
        old = mlts.get((move.link.old_switch, move.link.old_mlt_id))
        if old is not None and old.bindings:
            pooled.setdefault(pair, {}).setdefault(move.new_mlt_id,
                                                   []).extend(old.bindings)
    return {name: {mlt_id: _dedupe(bindings)
                   for mlt_id, bindings in pooled.get(pair, {}).items()}
            for name, pair in pair_of.items()}


def render_all(audits: list[SwitchAudit], plan: MigrationPlan,
               cfg: Config) -> list[NewSwitchConfig]:
    """One config per new switch of the plan."""
    pooled = peer_services(plan, audits)
    return [render_switch(f.name, plan, audits, cfg, pooled.get(f.name))
            for f in plan.fill]
