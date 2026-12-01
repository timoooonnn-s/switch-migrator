"""Decide whether a port is actually IN USE, from evidence that carries history.

A single snapshot cannot answer "is this port used?" - link state is one
instant, and a momentarily-down MLT member looks exactly like a dead port. So
the classification combines three pieces of evidence, each of which says
something about TIME:

  * how long the port has been in its current state (the DATE column of
    `show interfaces gigabitEthernet state`),
  * whether it has ever passed traffic (interface counters, read together with
    the switch uptime so "0 packets" is only trusted on a long-running box),
  * whether it belongs to an MLT that is still forwarding - a down member of a
    live MLT is a FAULT, not an unused port.

Nothing is ever silently dropped: every port gets a class and the evidence
behind it, so a human can overrule the tool.
"""

from __future__ import annotations

import fnmatch
import logging
import re
from collections.abc import Iterable, Set
from datetime import datetime
from typing import TYPE_CHECKING

from switch_migrator.models import MltState, PortState, SwitchAudit

# for the annotation only: no runtime import, so config.py stays free to
# import whatever it likes without a cycle through here
if TYPE_CHECKING:
    from switch_migrator.config import Config

log = logging.getLogger(__name__)

IN_USE = "IN USE"
DEGRADED = "IN USE - degraded"
UNCERTAIN = "UNCERTAIN"
LIKELY_UNUSED = "LIKELY UNUSED"
UNUSED = "UNUSED"

# sort order for the reports: work top-down, dead ports last
ORDER = {IN_USE: 0, DEGRADED: 1, UNCERTAIN: 2, LIKELY_UNUSED: 3, UNUSED: 4}

_DATE_FORMATS = ("%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S",
                 "%m/%d/%y", "%m/%d/%Y")


def format_last_change(when: datetime | None) -> str:
    """A last-change stamp in the spelling `parse_last_change_days` reads.

    The DATE column is collected by fabric-weft, which returns a `datetime`;
    `PortState.last_change` is a string, because the age in days is computed
    against the age of the RUN and not of the collection. The pair lives here
    so the two spellings cannot drift apart: whatever this writes, the parser
    below reads. It is the spelling every real capture prints
    (`11/22/26 11:51:53`), so a switch's own output and a re-formatted one look
    the same on a sheet.
    """
    return when.strftime(_DATE_FORMATS[0]) if when is not None else ""


def parse_last_change_days(raw: str, now: datetime | None = None) -> int | None:
    """Age in days of a `MM/DD/YY HH:MM:SS` last-change stamp, or None."""
    raw = (raw or "").strip()
    if not raw:
        return None
    now = now or datetime.now()
    for fmt in _DATE_FORMATS:
        try:
            when = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        delta = (now - when).days
        return delta if delta >= 0 else 0
    return None


_SYS_DESCR = re.compile(r"^(?P<indent>\s*)sysDescr\s*:\s*(?P<descr>.+?)\s*$",
                        re.IGNORECASE | re.MULTILINE)
_MODEL_NAME = re.compile(r"^\s*ModelName\s*:\s*(?P<model>\S.*?)\s*$",
                         re.IGNORECASE | re.MULTILINE)
# VOSS: 'SysDescr : 5520-24T-FabricEngine (9.4.0.0)'
_VOSS_RELEASE = re.compile(r"\((?P<release>\d+(?:\.\d+)+)\)\s*$")
# ERS/BOSS: 'SW:v5.6.1.053', on the sysDescr line or on the one below it
_BOSS_RELEASE = re.compile(r"\bSW:\s*v?(?P<release>\d+(?:\.\d+)+)", re.IGNORECASE)
# where the ERS version fields start: everything from here on is not the model
_BOSS_FIELDS = re.compile(r"\s+(?:HW|FW|SW):.*$", re.IGNORECASE)
# a continuation line may sit a column or two left of the value it continues
_CONTINUATION_SLACK = 2


def _sys_descr(sys_info: str) -> tuple[str, str]:
    """(first line, whole value) of sysDescr, continuation lines included.

    ERS/BOSS wraps it: a real 4548GT-PWR prints

        sysDescr:              Ethernet Routing Switch 4548GT-PWR
                               HW:12       FW:5.3.0.3   SW:v5.6.1.053
                               Mfg Date:20120121    HW Dev:

    so the release is NOT on the sysDescr line, and reading that line alone
    left the release of every such ERS empty. A continuation line is one
    indented about as far as the value itself; the next field's label sits
    further left (labels are right-aligned on some releases, left on others).
    """
    found = _SYS_DESCR.search(sys_info)
    if not found:
        return "", ""
    value_col = found.start("descr") - found.start()
    label_col = len(found["indent"])
    lines = [found["descr"]]
    for line in sys_info[found.end():].splitlines()[1:]:
        indent = len(line) - len(line.lstrip())
        if not line.strip() or indent <= label_col \
                or indent < value_col - _CONTINUATION_SLACK:
            break
        lines.append(line.strip())
    return lines[0], " ".join(lines)


def parse_release_and_model(sys_info: str) -> tuple[str, str]:
    """(release, model) from `show sys-info`, '' for whatever is not printed.

    Which release a switch runs is what scopes a parser problem: VOSS 9.x
    inserts table columns 8.x does not print, so 'which of these 300 boxes
    produced output this build reads differently' is a question the evidence
    has to be able to answer. VOSS puts the release in the parentheses of
    SysDescr (capture: tests/fixtures/voss_94); ERS/BOSS in a `SW:` field
    that may wrap onto the line below (see `_sys_descr`).
    """
    first, text = _sys_descr(sys_info)
    model = _MODEL_NAME.search(sys_info)
    found = _VOSS_RELEASE.search(first) or _BOSS_RELEASE.search(text)
    release = found["release"] if found else ""
    if model:
        return release, model["model"]
    # no ModelName (ERS/BOSS): the descr itself names the box, minus the
    # release in parentheses and the HW:/FW:/SW: fields - otherwise every
    # firmware level would count as a different model
    return release, _BOSS_FIELDS.sub("", _VOSS_RELEASE.sub("", first)).strip()


def parse_uptime_days(sys_info: str) -> int | None:
    """Days from `SysUpTime : 135 day(s), 07:12:09`. Tells us how long the
    interface counters have been accumulating - '0 packets' on a box that
    rebooted an hour ago proves nothing."""
    m = re.search(r"SysUpTime\s*:\s*([\d,]+)\s*day", sys_info, re.IGNORECASE)
    if m:
        return int(m.group(1).replace(",", ""))
    return None


# (class, the evidence that decided it - it leads the evidence text)
Verdict = tuple[str, list[str]]


def classify_port(port: PortState, mlt: MltState | None,
                  unused_after_days: int = 30,
                  uptime_days: int | None = None) -> tuple[str, str]:
    """Return (class, evidence) for one port."""
    ev: list[str] = []
    days = port.last_change_days
    if days is not None:
        ev.append(f"state unchanged {days}d")
    if port.has_traffic is True:
        ev.append("has traffic counters")
    elif port.has_traffic is False:
        ev.append("0 traffic counters"
                  + (f" over {uptime_days}d uptime" if uptime_days else ""))
    usage, lead = (_in_use(port) or _degraded(mlt)
                   or _down(port, unused_after_days, uptime_days))
    return usage, ", ".join([*lead, *ev])


def _in_use(port: PortState) -> Verdict | None:
    """Positively in use, in decreasing directness."""
    if port.oper_up:
        lead = ["link up"]
        if port.lldp_neighbor or port.lldp_neighbor_ip:
            lead.append(f"LLDP {port.lldp_neighbor or port.lldp_neighbor_ip}")
        if port.macs:
            lead.append(f"{port.mac_total or len(port.macs)} MAC(s)")
        return IN_USE, lead
    if port.macs:
        return IN_USE, [f"{port.mac_total or len(port.macs)} MAC(s) learned"]
    return None


def _degraded(mlt: MltState | None) -> Verdict | None:
    """Down, but part of an MLT that is still forwarding => a FAULT, and the
    cable is definitely still in use."""
    if mlt is None or not (mlt.in_datapath is True or bool(mlt.members_up)):
        return None
    up = (f"{mlt.members_up}/{mlt.members_total}"
          if mlt.members_up is not None else "?")
    return DEGRADED, [f"member of MLT {mlt.mlt_id} still forwarding ({up} up)"]


def _down_age_unknown(port: PortState) -> Verdict:
    """Down, and nothing says since when - every down port of an ERS, whose
    `show interfaces` has no date (and whose counters are not read).

    Calling all of them UNCERTAIN planned every dead port of an ERS stack onto
    the new switches, which defeats the consolidation the move is for. So a
    port is UNCERTAIN only when something points to a device behind it - a
    name someone configured, an LLDP neighbour. With nothing, it is LIKELY
    UNUSED: not planned, but listed to be checked at the rack (round 2, R7).
    """
    if port.admin_up is False:
        return LIKELY_UNUSED, ["admin disabled, age of the change unknown"]
    neighbor = port.lldp_neighbor or port.lldp_neighbor_ip
    if neighbor:
        return UNCERTAIN, [f"link down, age unknown - LLDP still names {neighbor}"]
    if port.name:
        return UNCERTAIN, [f"link down, age unknown - the port is named '{port.name}'"]
    return LIKELY_UNUSED, ["link down, age of the change unknown, nothing on it "
                           "names a device"]


def _down(port: PortState, unused_after_days: int, uptime_days: int | None) -> Verdict:
    """Down: how confident are we that it is dead?"""
    days = port.last_change_days
    if port.has_traffic is True:
        return UNCERTAIN, ["link down but has passed traffic"]
    if days is None:
        return _down_age_unknown(port)
    if days < unused_after_days:
        return UNCERTAIN, [f"link down only {days}d (< {unused_after_days}d)"]
    # down long enough to call it. Counters make it certain; without them, or on
    # a box whose uptime we do not know, stay at LIKELY.
    #
    # An UNKNOWN uptime is not a long one. '0 packets' only means something
    # when the counters have been running longer than the port has been down,
    # and `show sys-info` is read with absent_ok - a release that does not
    # answer it leaves uptime_days None. (A box up for less than a day reads
    # 0, which is below any threshold, so it lands on LIKELY the same way.)
    # Treating that as trustworthy promoted ports from LIKELY UNUSED to
    # UNUSED on exactly the evidence this module says not to trust, and UNUSED
    # is what makes the planner leave a cable unpatched.
    counters_trustworthy = (port.has_traffic is False
                            and uptime_days is not None
                            and uptime_days >= unused_after_days)
    usage = UNUSED if counters_trustworthy else LIKELY_UNUSED
    if port.admin_up is False:
        return usage, ["admin disabled"]
    return usage, [f"link down {days}d"]


def classify_audit(audit: SwitchAudit, unused_after_days: int = 30,
                   uptime_days: int | None = None,
                   now: datetime | None = None) -> None:
    """Fill in usage/usage_evidence for every port of one switch."""
    by_mlt = {m.mlt_id: m for m in audit.mlts}
    for port in audit.ports:
        if port.last_change_days is None:
            port.last_change_days = parse_last_change_days(port.last_change, now)
        mlt = by_mlt.get(port.mlt_id) if port.mlt_id is not None else None
        port.usage, port.usage_evidence = classify_port(
            port, mlt, unused_after_days=unused_after_days,
            uptime_days=uptime_days)


# --------------------------------------------------------------------------
# policy-dependent derivation
# --------------------------------------------------------------------------
# Everything below is a function of the collected facts AND of config.yaml.
# It used to be computed once, inside the collector, and baked into the
# snapshot - which made snapshot.py's promise ("re-run any report, try a
# different I-SID convention ... without touching a single switch again")
# true for I-SIDs and false for exactly the two settings people get wrong
# first: `core_switch_patterns`, which decides whether a port is an uplink to
# the core or an access port the planner may move a server onto, and
# `unused_after_days`. Fixing a wrong pattern meant SSHing every old switch
# again, inside the window, after the collection was the expensive part.
#
# So the policy loops live here, in one place, and `reclassify` runs them on
# BOTH paths: from the collector right after the facts are read, and again
# after `snapshot.load`. A snapshot now carries facts; the policy is applied
# fresh every run.

# the usage classes that mean "nothing is plugged in here"
_DEAD = (LIKELY_UNUSED, UNUSED)


def ports_in_use(audit: SwitchAudit) -> set[str]:
    """Ports of a NEW switch that already have something on them.

    For the case the person who runs the windows described: devices are moved
    onto a new switch that is already running, with things plugged into it. The
    planner otherwise fills such a switch from port 1 up and the sheet sends an
    installer to a port with a cable already in it (R23).

    The signals are the ones `--preflight` already warns on per port, so the
    plan and the preflight cannot disagree about which ports are taken:

    * `is_connected` - a link, or a port that has passed traffic;
    * an I-SID already configured on the port, which is a service even if
      nothing is plugged in at this instant;
    * auto-sense holding the port, which on a prepared switch should be off
      (it runs during ZTP and is switched off by hand) but is decisive if not.

    A port this does NOT name may still be in use: the switch may simply not
    have been read. An empty answer means "nothing found", never "the switch is
    empty" - which is why the plan says which new switches it could not read.
    """
    taken = {port.port for port in audit.ports if is_connected(port)}
    taken |= {str(row["port"]) for row in audit.port_isid_rows}
    taken |= {port for port, state in audit.auto_sense.items()
              if state and state.upper() != "DOWN"}
    return taken


def is_connected(port: PortState) -> bool:
    """A port the DC techs actually have to re-patch.

    Not just 'link is up right now': a momentarily-down member of a still
    forwarding MLT, or a port that has passed traffic but is down at this
    instant, is very much still cabled. When the usage classification ran it
    is authoritative; otherwise fall back to the live signals.

    It lives here because the planner and the cabling sheet each used to carry
    a private copy, so the sheet and the plan could in principle disagree
    about which ports are links - the one disagreement a migration night
    cannot survive, because the sheet is what the installer holds.
    """
    if port.usage:
        return port.usage not in _DEAD
    return bool(port.oper_up or port.lldp_neighbor or port.lldp_neighbor_ip
                or port.macs)


def is_core_neighbor(sysname: str, patterns: Iterable[str]) -> bool:
    """Does this LLDP SysName match one of `core_switch_patterns`?"""
    return any(fnmatch.fnmatch(sysname.lower(), p.lower()) for p in patterns)


def mark_uplinks(audit: SwitchAudit, patterns: Iterable[str]) -> None:
    """Set `is_uplink` on every port and MLT from `core_switch_patterns`.

    Uplink detection keys on the advertised name (a hostname); adapter models
    and empty names simply never match. Recomputed in full, both ways: a
    pattern REMOVED from the config has to un-mark the port it used to match,
    or editing the config could only ever add uplinks.
    """
    patterns = list(patterns)
    for port in audit.ports:
        port.is_uplink = bool(port.lldp_neighbor) and is_core_neighbor(
            port.lldp_neighbor, patterns)
    uplink_ports = {p.port for p in audit.ports if p.is_uplink}
    for mlt in audit.mlts:
        mlt.is_uplink = any(m in uplink_ports for m in mlt.members)


# SysDescr words that mean the neighbour is network gear, not an end device.
# Deliberately short: the families this estate has, plus the word any switch
# puts in its description. Anything else goes in `downstream_switch_patterns`,
# and a wrong guess here costs an engineer one glance, not a wrong plan.
SWITCH_DESCR_WORDS = ("vsp", "voss", "fabric engine", "fabricengine", "ethernet "
                      "routing switch", "baystack", "exos", "summit", "switch")


def mark_downstream_ports(audit: SwitchAudit, patterns: Iterable[str]) -> None:
    """Name the ports whose neighbour is another switch rather than a device.

    The user's answer to R6 (2026-11-30): *flag them, same placement.* A
    downstream switch is migrated exactly like a server - same port, same
    placement rules - but its port config is not a server's: spanning-tree and
    the bpdu-guard set an access port gets are the lines someone has to look at
    by hand. So this marks, and nothing more.

    Two signals, either of which is enough for a flag:

    * the neighbour's sysname matches `downstream_switch_patterns` from
      config.yaml, the same mechanism `core_switch_patterns` uses for uplinks;
    * its SysDescr names a switch family (`SWITCH_DESCR_WORDS`). A switch says
      what it is in its own description, and this tool already reads those
      descriptions to tell platforms apart.

    An uplink is left alone: it is already excluded from the plan, and calling
    it "downstream" would be wrong as well as useless.
    """
    globs = list(patterns)
    for port in audit.ports:
        port.downstream = ""
        if port.is_uplink:
            continue
        name = port.lldp_neighbor
        if name and any(fnmatch.fnmatch(name.lower(), g.lower()) for g in globs):
            port.downstream = f"neighbour {name} matches downstream_switch_patterns"
            continue
        descr = port.lldp_sys_descr.lower()
        if descr and any(word in descr for word in SWITCH_DESCR_WORDS):
            port.downstream = (f"neighbour says it is network gear: "
                               f"{port.lldp_sys_descr!r}")


def mark_infrastructure_mlts(audit: SwitchAudit,
                             excluded_vlans: Set[int]) -> None:
    """Name the aggregations that carry the fabric rather than a device.

    `MltState.is_ist` is set from the MLT's NAME or its admin/current state
    saying 'ist'. On the real production box the vIST is `MLT001.svi.108.116`
    with admin and current both `norm`, so neither fires - and the planner,
    whose only infrastructure test was `is_ist`, moved it: the cabling sheet
    told the installer to unplug both vIST DACs and patch them into access
    port 1/3 of each new leaf.

    Two signals the switch itself provides, either of which is conclusive:

    * every VLAN on the MLT is an SPB backbone VLAN (`show vlan basic` TYPE
      `spbm-bvlan`). A B-VLAN never reaches a UNI, so an MLT carrying nothing
      else is an NNI or the vIST. This needs no configuration to be right.
    * every VLAN on it is excluded in config.yaml AND one of them is the VLAN
      `show virtual-ist` names as the IST VLAN. The second half matters: a
      server trunk carrying only excluded VLANs is unusual but not fabric.

    A single signal is deliberately not enough to call something the IST by
    name, so the reason says which one fired. An MLT with no VLANs at all is
    left alone - absence of data is not evidence of infrastructure.

    The reason is cleared first: the second signal reads `excluded_vlans`, so
    a VLAN taken OUT of that list must take the mark with it. The third signal
    (every member facing this switch's own old pair peer) needs the whole run
    to be known and so lives in `plan._mark_peer_facing_mlts`, which runs
    after this on every planning pass.
    """
    bvlans = {v.vlan_id for v in audit.vlans if v.is_bvlan}
    ist_vlan = audit.ist.vlan if audit.ist is not None else None
    for mlt in audit.mlts:
        mlt.infra_reason = ""
        if mlt.is_ist or not mlt.vlans:
            continue
        on_mlt = set(mlt.vlans)
        if bvlans and on_mlt <= bvlans:
            mlt.infra_reason = (
                f"carries only SPB backbone VLAN(s) "
                f"{','.join(map(str, sorted(on_mlt)))} (show vlan basic: "
                f"spbm-bvlan) - an NNI or the vIST, never a UNI")
        elif (ist_vlan is not None and ist_vlan in on_mlt
                and on_mlt <= excluded_vlans):
            mlt.infra_reason = (
                f"carries the IST VLAN {ist_vlan} that 'show virtual-ist' "
                f"names, and nothing that is not excluded in config.yaml")
        if mlt.infra_reason:
            log.info("[%s] MLT %s (%s) is infrastructure: %s", audit.name,
                     mlt.mlt_id, ",".join(mlt.members), mlt.infra_reason)


def reclassify(audits: Iterable[SwitchAudit], cfg: Config,
               now: datetime | None = None) -> None:
    """Re-derive every policy-dependent field of already-collected state.

    Safe to call twice and safe to call on a snapshot written by an older
    build: it reads only facts the device reported.

    The usage classification is re-run only for a switch that carried one
    already. It is the collector's `--migration-sheets`/`--verify` reads that
    earn it (interface counters, MAC tables, the box's uptime); running it on
    a switch those reads skipped would invent a class out of an empty port
    table, and `UNUSED` is what makes the planner leave a cable unpatched.
    `last_change_days` stays as collected - the age of a state change is a
    fact about the collection, not about today - so the answer does not drift
    as the snapshot ages on disk.
    """
    for audit in audits:
        mark_uplinks(audit, cfg.core_switch_patterns)
        # after the uplinks: an uplink is never also 'downstream'
        mark_downstream_ports(audit, cfg.downstream_switch_patterns)
        mark_infrastructure_mlts(audit, cfg.excluded_vlans)
        if any(p.usage for p in audit.ports):
            classify_audit(audit, unused_after_days=cfg.unused_after_days,
                           uptime_days=audit.uptime_days, now=now)
