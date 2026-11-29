"""Generate the VOSS MLT configuration blocks for the new switches.

Input is the filled-in cabling sheet: the technicians record which NEW switch
and NEW port each old link lands on, and the planner may fill in a NEW MLT ID
(the name follows the standard's template). From that this works out which new
ports belong together in one
aggregation and emits the config to create it.

Two things it deliberately does NOT do:

* it never invents an I-SID or a VLAN binding - the service configuration comes
  from --extract-config and the I-SID decision worksheet, which have their own
  rules about what may be guessed;
* it never emits a block for an MLT it only half understands. An MLT whose
  members ended up on two different new switches, or whose id collides with a
  different MLT, is reported as a problem instead.

Emitted syntax follows the sections a VOSS/Fabric Engine box prints in its own
`show running-config` (MLT CONFIGURATION, then MLT INTERFACE CONFIGURATION):

    mlt 35 enable name "MLT035"
    mlt 35 member 1/1,1/2

    interface mlt 35
    smlt
    lacp enable key 35
    flex-uni enable
    exit

SMLT: the access MLTs on these leaves are SMLT pairs, so the same MLT id has to
exist on BOTH vIST peers with the same members-facing-the-same-device. The
generator emits a block per new switch and, when an SMLT MLT only appears on
one of them, says so - an SMLT configured on one peer only is a single point of
failure wearing the costume of a redundant one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

from switch_migrator import standard, usage
from switch_migrator.cabling_sheet import CablingRow, Sheet
from switch_migrator.parsers.common import SLOT_PORT_PARTS, port_sort_key

# the far end of an SMLT is a vIST pair: two neighbours
SMLT_PAIR = 2


@dataclass
class MltPlan:
    """One MLT to create on one new switch."""
    switch: str
    mlt_id: int
    name: str
    members: list[str] = field(default_factory=list)
    smlt: bool = False
    lacp: bool | None = False   # None: the sheet did not say
    flex_uni: bool = False
    # where the id/name came from, so the file can say so
    id_source: str = ""            # sheet / carried over from <old switch>
    old_mlt: str = ""              # "gx-01 MLT 35" for the comment
    neighbors: list[str] = field(default_factory=list)
    vlans: list[int] = field(default_factory=list)
    isids: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    tagged: bool = False            # carries c-vids: 'mlt N encapsulation dot1q'


@dataclass
class MltSections:
    """The parts of the MLT config for one switch, in paste order.

    `ports_first` turns auto-sense off on every member port: a factory-default
    Fabric Engine has it on everywhere and refuses `mlt N member` on such a
    port ("Manual configuration not allowed on Auto-Sense port" - 9.4 lab).
    `ports_last` holds the LACP member lines, which go on the port, after the
    MLT exists."""
    ports_first: list[str] = field(default_factory=list)
    definitions: list[str] = field(default_factory=list)
    interfaces: list[str] = field(default_factory=list)
    ports_last: list[str] = field(default_factory=list)


@dataclass
class MltGenerateResult:
    plans: list[MltPlan] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def by_switch(self) -> dict[str, list[MltPlan]]:
        out: dict[str, list[MltPlan]] = {}
        for plan in self.plans:
            out.setdefault(plan.switch, []).append(plan)
        return out


class _GroupKey(NamedTuple):
    """One aggregation-to-be on one new switch."""
    switch: str          # the NEW switch
    mlt_id: int
    old_switch: str      # '' when the planner's NEW MLT ID is what groups it

    @property
    def from_sheet(self) -> bool:
        return not self.old_switch

    @property
    def order(self) -> str:
        """Blocks come out sheet-numbered first, then by switch and id - kept
        as the text order the file has always had."""
        if self.from_sheet:
            return str(("new", self.switch, self.mlt_id))
        return str(("old", self.switch, self.old_switch, self.mlt_id))


def _group(rows: list[CablingRow], planned: bool) -> dict[_GroupKey, list[CablingRow]]:
    """Group migrated links into the aggregations they will form.

    The planner's NEW MLT ID wins when they set one - that is the whole point
    of the column, and it is how two old MLTs get consolidated onto one new
    one. Otherwise links stay grouped by the old MLT they came from - unless
    the sheet came from --plan, where a blank NEW MLT ID is the plan's own
    decision (a plain port), and regrouping by the old id produced an MLT
    the per-switch config from the same plan does not have.
    """
    groups: dict[_GroupKey, list[CablingRow]] = {}
    for row in rows:
        if row.new_mlt_id is not None:
            key = _GroupKey(row.new_switch, row.new_mlt_id, "")
        elif row.mlt_id is not None and not planned:
            key = _GroupKey(row.new_switch, row.mlt_id, row.old_switch)
        else:
            continue                    # a plain access port is not an MLT
        groups.setdefault(key, []).append(row)
    return groups


def _sorted_ports(ports: list[str]) -> list[str]:
    return sorted(set(ports), key=port_sort_key)


def _pick_name(rows: list[CablingRow], mlt_id: int, template: str) -> tuple[str, str]:
    """(name, where it came from): the sheet's NEW MLT name, else the standard's
    template on the first new port. Never the old MLT's name - old names often
    name the device, and the standard names MLTs by port."""
    for row in rows:
        if row.new_mlt_name:
            return row.new_mlt_name, "sheet"
    first = min((r.new_port for r in rows), key=port_sort_key)
    try:
        return standard.mlt_name_for_new_lag(first, template), "standard name"
    except standard.ConventionError:
        return f"MLT{mlt_id:03d}", "generated"


def plan(sheet: Sheet, smlt: bool = True, lacp: bool | None = None,
         flex_uni: bool = True,
         name_template: str = standard.DEFAULT_MLT_NAME) -> MltGenerateResult:
    """Work out the MLTs to create from a filled-in cabling sheet.

    smlt/flex_uni describe the target design (SMLT pairs on flex-UNI leaves).
    lacp=None carries the old MLT's LACP state forward per MLT, from the
    sheet's LACP column; where the sheet does not say, no LACP line is emitted
    and the MLT says so. True/False forces it for every MLT.
    """
    result = MltGenerateResult()
    rows = sheet.migrated
    if not rows:
        result.problems.append(
            "no row in the sheet has both a NEW switch and a NEW port - fill "
            "those in as the links are re-patched, then run this again")
        return result

    for key, members in sorted(_group(rows, sheet.planned).items(),
                               key=lambda kv: kv[0].order):
        switch, mlt_id = key.switch, key.mlt_id
        first = members[0]
        id_source = "sheet" if key.from_sheet else f"carried over from {first.old_switch}"
        name, name_source = _pick_name(members, mlt_id, name_template)

        old_mlts = sorted({f"{r.old_switch} MLT {r.mlt_id}" for r in members
                           if r.mlt_id is not None})
        p = MltPlan(
            switch=switch, mlt_id=mlt_id, name=name,
            members=_sorted_ports([r.new_port for r in members]),
            smlt=smlt, flex_uni=flex_uni,
            lacp=lacp if lacp is not None else _lacp_from_sheet(members),
            id_source=id_source if id_source == "sheet" else f"{id_source}, name: {name_source}",
            old_mlt=", ".join(old_mlts),
            neighbors=sorted({r.neighbor for r in members if r.neighbor}),
            vlans=sorted({v for r in members for v in r.expected_vlans}),
            isids=sorted({i for r in members
                          for i in (r.port_isids or r.mlt_isids)}),
            tagged=any(r.tagging.strip().lower() in ("tagged", "mixed")
                       for r in members),
        )
        if p.lacp is None:
            p.problems.append(
                "LACP unknown: the sheet does not say whether the old "
                "aggregation ran LACP, so no 'lacp' line is emitted - add "
                "'lacp enable key <id>' by hand if the far end runs it")
        elif lacp is None and len({r.lacp for r in members} - {None}) > 1:
            p.problems.append(
                "the old member links disagree on LACP (some yes, some no) - "
                "LACP is emitted; check the far end")
        if not 1 <= mlt_id <= standard.MLT_ID_MAX:
            # an ERS aggregation `show mlt` does not list (an LACP-only key,
            # an SLT) carries an id of its own above any real one
            p.problems.append(
                f"MLT id {mlt_id} does not exist on a VOSS switch (1-"
                f"{standard.MLT_ID_MAX}) - it names an aggregation the old switch "
                f"had no MLT for ({p.old_mlt or p.name}); set a NEW MLT ID in the "
                f"sheet")
        not_yet = _members_not_recorded(sheet.rows, members)
        if not_yet:
            p.problems.append(
                f"{not_yet} more link(s) of the old aggregation have no NEW "
                f"switch/port yet - this block is incomplete until they do")
        elif len(p.members) == 1 and not smlt:
            # a one-member SMLT leg per peer is the normal dual-homed server
            # shape; a one-member plain MLT is a port with extra steps
            p.problems.append(
                "only one member: an aggregation of one on a single switch is "
                "a normal port with extra steps")
        p.problems += _member_warnings(members)
        result.plans.append(p)

    result.problems += _collision_problems(result.plans)
    if smlt:
        result.problems += _smlt_pairing_problems(result.plans)
    return result


def _lacp_from_sheet(members: list[CablingRow]) -> bool | None:
    """The old aggregation's LACP state, as the sheet carries it. Yes wins over
    no (a member that ran LACP proves the far end speaks it); None when no row
    says either - LACP is never invented."""
    states = {r.lacp for r in members} - {None}
    if True in states:
        return True
    if states == {False}:
        return False
    return None


def _members_not_recorded(all_rows: list[CablingRow],
                          members: list[CablingRow]) -> int:
    """Links of the same old aggregation(s) that have no NEW switch/port yet.

    Counted over the whole sheet, not per new switch: the two legs of a
    dual-homed server land on two different new switches by design, so one
    member per new switch is complete as long as nothing is still pending.
    """
    old = {(r.old_switch, r.mlt_id) for r in members if r.mlt_id is not None}
    # a member the usage classification called dead is not expected to move
    dead = {usage.UNUSED.lower(), usage.LIKELY_UNUSED.lower()}
    return sum(1 for r in all_rows
               if not r.migrated and (r.old_switch, r.mlt_id) in old
               and r.usage.strip().lower() not in dead)


def _member_warnings(members: list[CablingRow]) -> list[str]:
    out = []
    # Two neighbors is the NORMAL shape for an aggregation whose far end is
    # itself an SMLT/vIST pair - which is most uplinks here - so it is worth a
    # note, not a warning. Three or more cannot be a pair and is a real
    # problem: an MLT has to terminate on one logical device.
    neighbors = sorted({r.neighbor for r in members if r.neighbor})
    uplink = any(r.kind == "uplink" for r in members)
    if len(neighbors) > SMLT_PAIR:
        out.append(f"members face {len(neighbors)} different neighbors "
                   f"({', '.join(neighbors)}) - an aggregation must terminate "
                   f"on ONE device, or on ONE SMLT pair")
    elif len(neighbors) == SMLT_PAIR and not uplink:
        out.append(f"members face two neighbors ({', '.join(neighbors)}) - "
                   f"correct if they are a vIST/SMLT pair, wrong if they are "
                   f"two independent devices")
    old = {(r.old_switch, r.mlt_id) for r in members if r.mlt_id is not None}
    if len(old) > 1:
        out.append(f"consolidates {len(old)} old MLTs into one - intended?")
    for row in members:
        for problem in row.problems:
            out.append(f"sheet row {row.row_number}: {problem}")
    return out


def _collision_problems(plans: list[MltPlan]) -> list[str]:
    """Two different aggregations landing on the same id on one switch."""
    out = []
    seen: dict[tuple[str, int], MltPlan] = {}
    for p in plans:
        key = (p.switch, p.mlt_id)
        if key in seen:
            other = seen[key]
            out.append(
                f"{p.switch}: MLT {p.mlt_id} is claimed twice - by "
                f"{other.old_mlt or other.name} and by {p.old_mlt or p.name}. "
                f"Set a NEW MLT ID on one of them in the sheet.")
        else:
            seen[key] = p
    return out


def _smlt_pairing_problems(plans: list[MltPlan]) -> list[str]:
    """An SMLT wants the same id on both vIST peers.

    We cannot know from the sheet alone which two new switches are peers, so
    this reports the shape rather than asserting it: an MLT id that exists on
    exactly one new switch, while other ids exist on two, is the suspicious
    case worth a human look.
    """
    switches_by_id: dict[int, set[str]] = {}
    for p in plans:
        switches_by_id.setdefault(p.mlt_id, set()).add(p.switch)
    paired = {i for i, s in switches_by_id.items() if len(s) > 1}
    if not paired:
        return []                       # single-leaf migration: nothing to pair
    lonely = sorted(i for i, s in switches_by_id.items() if len(s) == 1)
    if not lonely:
        return []
    return [f"MLT {i} exists on only one new switch ({next(iter(switches_by_id[i]))}) "
            f"while other MLTs in this sheet are configured on both peers - an "
            f"SMLT on one peer only is a single point of failure that looks "
            f"redundant" for i in lonely]


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------

_HEADER = """\
# ==========================================================================
# GENERATED MLT CONFIGURATION - REVIEW BEFORE PASTING
# Source: {source}
# Generated by switch-migrator from the filled-in cabling sheet.
#
# What this is: the link aggregations to create on the NEW switches, derived
# from which new ports the technicians recorded for each old MLT member.
#
# What this is NOT: the service configuration. No I-SID, c-vid or VLAN binding
# is emitted here - those come from --extract-config and the I-SID decision
# worksheet, where a guess is never silently made.
#
# YOU MUST VERIFY:
#   - that each MLT's members really terminate on ONE device at the far end;
#   - the SMLT peer: the same MLT id must exist on BOTH vIST peers, with the
#     members that face the same device;
#   - LACP: 'lacp enable key <id>' only belongs here if the far end runs it.
#     A key mismatch brings the aggregation up in a way that looks fine and
#     forwards nothing.
# ==========================================================================
"""


# LACP on globally. A fresh 9.4 switch has it off and no port runs LACP
# without it (lab); the lab builds set it last, after every LACP port.
LACP_ON = ["lacp enable"]


def _runs(ports: list[str]) -> list[str]:
    """'1/1', '1/2', '1/3', '1/7' -> '1/1-1/3', '1/7': consecutive ports of one
    slot as a range, the form a 9.4 switch takes after `interface
    gigabitEthernet`. Anything else (a channelized 1/17/1) stays on its own."""
    out: list[str] = []
    start = prev = None
    for port in sorted(set(ports), key=port_sort_key):
        parts = port.split("/")
        simple = len(parts) == SLOT_PORT_PARTS and all(p.isdigit() for p in parts)
        if simple and prev is not None and parts[0] == prev.split("/")[0] \
                and int(parts[1]) == int(prev.split("/")[1]) + 1:
            prev = port
            continue
        if start is not None:
            out.append(start if start == prev else f"{start}-{prev}")
        start = prev = port if simple else None
        if not simple:
            out.append(port)
    if start is not None:
        out.append(start if start == prev else f"{start}-{prev}")
    return out


def auto_sense_off(ports: list[str]) -> list[str]:
    """`no auto-sense enable` on every port the config touches - a safety net.

    The data centre runs with auto-sense off (it is used during ZTP only, and
    switched off right after), and on a port where it is off the line is
    silently accepted (9.4 lab, round 3). But a port where it was left on
    refuses to become an MLT member ("Manual configuration not allowed on
    Auto-Sense port"), so one forgotten port would cost a refused line on the
    night. Ranges keep it to a block per run of ports."""
    out: list[str] = []
    for run in _runs(ports):
        out += [f"interface GigabitEthernet {run}", "no auto-sense enable", "exit"]
    return out


def _about(p: MltPlan) -> list[str]:
    """The comment lines above one MLT: where it came from, what it carries,
    what is wrong with it."""
    out = [f"# MLT {p.mlt_id} \"{p.name}\" - id/name {p.id_source}"]
    if p.old_mlt:
        out.append(f"#   was: {p.old_mlt}")
    if p.neighbors:
        out.append(f"#   far end: {', '.join(p.neighbors)}")
    if p.vlans:
        out.append(f"#   carried VLAN(s): {','.join(map(str, p.vlans))}"
                   + (f"  I-SID(s): {','.join(map(str, p.isids))}" if p.isids else ""))
    return out + [f"# [!] {problem}" for problem in p.problems]


def render_sections(plans: list[MltPlan]) -> MltSections:
    """The sections a VOSS box prints for its MLTs, for one switch.

    A static MLT gets `mlt N member`. An LACP MLT does not: its members join
    from the port side (`lacp key N aggregation enable`, `lacp enable`), the
    form a 9.4 switch accepted. Tagging is `mlt N encapsulation dot1q` at the
    global level - the form the switch prints; inside `interface mlt` it is
    invalid input. Shared by --generate-mlt and the per-new-switch config."""
    sec = MltSections(ports_first=auto_sense_off([m for p in plans for m in p.members]))
    for p in plans:
        sec.definitions += ["", *_about(p), f"mlt {p.mlt_id} enable name \"{p.name}\""]
        if p.lacp:
            sec.definitions.append(f"# members join from the port side (LACP key "
                                   f"{p.mlt_id}): {','.join(p.members)}")
        else:
            sec.definitions.append(f"mlt {p.mlt_id} member {','.join(p.members)}")
        if p.tagged:
            sec.definitions.append(f"mlt {p.mlt_id} encapsulation dot1q")
    for p in plans:
        sec.interfaces.append("")
        sec.interfaces.append(f"interface mlt {p.mlt_id}")
        if p.smlt:
            sec.interfaces.append("smlt")
        if p.lacp:
            sec.interfaces.append(f"lacp enable key {p.mlt_id}")
        if p.flex_uni:
            sec.interfaces.append("flex-uni enable")
        sec.interfaces.append("exit")
        if p.lacp:
            for port in p.members:
                sec.ports_last += [f"interface GigabitEthernet {port}",
                                   f"lacp key {p.mlt_id} aggregation enable",
                                   "lacp enable", "exit"]
    return sec


def render(result: MltGenerateResult, source: str = "") -> str:
    out = [_HEADER.format(source=source or "cabling sheet").rstrip()]
    if result.problems:
        out.append("\n#\n# PROBLEMS FOUND - read these first\n#")
        for problem in result.problems:
            out.append(f"# [!] {problem}")
    if not result.plans:
        out.append("\n# (no MLT could be derived from the sheet)")
        return "\n".join(out) + "\n"

    for switch, plans in sorted(result.by_switch.items()):
        sec = render_sections(plans)
        out.append(f"\n#\n# ===== {switch} =====\n#")
        out.append("#\n# PORTS: AUTO-SENSE OFF - a safety net; a port left in "
                   "auto-sense refuses MLT members\n#")
        out += sec.ports_first
        out.append("\n#\n# MLT CONFIGURATION\n#")
        out += sec.definitions
        out.append("\n#\n# MLT INTERFACE CONFIGURATION\n#")
        out += sec.interfaces
        if sec.ports_last:
            out.append("\n#\n# LACP MEMBER PORTS\n#")
            out += sec.ports_last
            out.append("\n#\n# LACP CONFIGURATION - on globally, last\n#")
            out += LACP_ON
    return "\n".join(out).rstrip() + "\n"
