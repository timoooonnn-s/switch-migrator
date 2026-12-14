"""Collect the migration-relevant state from one legacy switch (VOSS or ERS)."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass

from fabric_weft import (
    DeviceError,
    WeftError,
    parse_isid_mac_entries,
    parse_isids,
    parse_mlts,
    parse_port_auto_sense,
    parse_port_fdb,
    parse_port_interfaces,
    parse_port_isids,
    parse_port_states,
    parse_virtual_ist,
    parse_vlan_isids,
    parse_vlan_members,
    parse_vlans,
)

from switch_migrator.config import Config, SwitchTarget
from switch_migrator.connection import CommandError, CommandSource
from switch_migrator.models import (
    ERS_NO_MODULE,
    IstState,
    LldpNeighbor,
    MltState,
    Platform,
    PortIsidRow,
    PortState,
    SwitchAudit,
    VlanBinding,
    VlanInfo,
    tagging_summary,
)
from switch_migrator.parsers import ers_config, ers_parsers, voss_config
from switch_migrator.parsers.common import (
    PORT_RE,
    name_says_ist,
    parse_lldp_neighbors,
    parse_lldp_neighbors_summary,
    parse_mac_table,
    port_sort_key,
)
from switch_migrator.usage import (
    classify_audit,
    format_last_change,
    parse_release_and_model,
    parse_uptime_days,
    reclassify,
)

# fallback cap on learned MACs kept per port; the configured value
# (Config.mac_cap) is what the collection actually uses
MAC_CAP = 10

log = logging.getLogger(__name__)

# a per-port VOSS table row: the port, then at least one value
MIN_PORT_ROW_FIELDS = 2


@dataclass(frozen=True)
class Reads:
    """What one switch read includes beyond the core port/MLT/VLAN state."""
    config: bool = False        # `show running-config`: the only tagging source
    macs: bool = False          # MAC tables, optics, counters, uptime
    keep_config: bool = True    # keep the config text; False drops it once read
    auto_sense: bool = False    # VOSS port auto-sense state (new switches only)

    @staticmethod
    def for_run(*, extract_config: bool = False, migration_sheets: bool = False,
                verify: bool = False, check_config: bool = False) -> Reads:
        """The usual derivation: the sheets need the running-config for
        tagging, the sheets and the verification need the MACs, and only the
        config extract and the config check keep the config's text."""
        return Reads(config=extract_config or migration_sheets or check_config,
                     macs=migration_sheets or verify,
                     keep_config=extract_config or check_config,
                     auto_sense=check_config)


# the default: the always-needed reads only
NO_EXTRA_READS = Reads()


def collect_switch(target: SwitchTarget, runner: CommandSource, cfg: Config,
                   reads: Reads = NO_EXTRA_READS) -> SwitchAudit:
    """Everything one switch is read for.

    A crash part-way keeps what was read before it, with the crash as an error
    of this switch - it was reachable, and its ports and VLANs are still worth
    having. The config text is dropped either way when it was not asked to be
    kept: a partial audit goes into a snapshot like any other."""
    audit = SwitchAudit(name=target.name, host=target.host,
                        platform=target.platform, reachable=True)
    # session-setup problems (e.g. paging disable rejected) must be visible
    audit.warnings.extend(getattr(runner, "setup_warnings", []))
    try:
        _read_switch(audit, target, runner, cfg, reads)
    except Exception as exc:  # broad on purpose: keep what was read
        audit.errors.append(f"collection stopped part-way ({exc.__class__.__name__}: "
                            f"{exc}) - what was read before it is kept, and is "
                            f"incomplete")
        log.exception("[%s] collection stopped part-way", target.name)
    finally:
        if not reads.keep_config:
            # The config was read for the tagging it carries, which is now in
            # the bindings. The text itself holds RADIUS keys, SNMP users and
            # the SPB identity, and it would otherwise travel on into the
            # snapshot - a file meant to be handed to a colleague. Only
            # --extract-config and the config checks keep the original.
            audit.running_config = ""
    return audit


def _read_switch(audit: SwitchAudit, target: SwitchTarget, runner: CommandSource,
                 cfg: Config, reads: Reads) -> None:
    if target.platform is Platform.VOSS:
        _collect_voss(audit, runner)
    else:
        _collect_ers(audit, runner)
    # The running-config feeds --extract-config (VOSS: filter+neutralize; ERS:
    # translate to VOSS flex-UNI) AND is the only source that knows tagged from
    # untagged, so it has to be read before the per-port bindings are built.
    if reads.config:
        out = _run(audit, runner, "show running-config", required=False, absent_ok=True)
        audit.running_config = out or ""
        if out:
            _complete_vlan_names(audit, out)
        if not out:
            # absent_ok keeps this out of the warnings, but it is exactly the
            # invisibility the coverage sheet exists to end: without the config
            # the tagging columns are empty, and nothing else would say why
            audit.record_source("running-config", False,
                                "the device returned no running-config")
    if reads.auto_sense and target.platform is Platform.VOSS:
        # 8.x has no auto-sense: its absence is version variance, not a finding
        out = _run(audit, runner, "show interfaces gigabitEthernet auto-sense",
                   required=False, absent_ok=True)
        audit.auto_sense = _read_auto_sense(audit, out) if out else {}
    # Who this box is and what it runs. One read-only command on every run,
    # not only the ones that pull MACs: a report is read months later, and
    # which release printed the tables behind it is part of what it rests on.
    # It also carries the uptime, which says how long the interface counters
    # have been accumulating ('0 packets' proves nothing on a box that
    # rebooted an hour ago).
    _read_identity(audit, runner)
    _enrich(audit, runner, cfg, pull_macs=reads.macs)
    if reads.macs:
        classify_audit(audit, unused_after_days=cfg.unused_after_days,
                       uptime_days=audit.uptime_days)


def _read_auto_sense(audit: SwitchAudit, out: str) -> dict[str, str]:
    """{port: STATE} for the ports auto-sense is ON for, read by fabric-weft.

    `--preflight` asks this one question: is the port still in auto-sense? A
    port left in auto-sense refuses to become an MLT member, and the DC turns
    auto-sense off by hand right after ZTP, so a port that still has it on is
    a port ZTP is not finished with.

    The library returns every port with its full row; only the enabled ones
    are kept, because a port auto-sense is OFF for has nothing to warn about.
    A row the library could not read becomes a warning rather than a silently
    absent port: a missing port reads as 'auto-sense is off here', which is
    the answer that lets the paste go ahead.
    """
    try:
        result = parse_port_auto_sense(out)
    except WeftError as exc:
        audit.warnings.append(f"'show interfaces gigabitEthernet auto-sense' "
                              f"could not be read ({exc}) - --preflight cannot "
                              f"tell which ports are still in auto-sense")
        return {}
    for line in result.skipped:
        audit.warnings.append(
            f"an auto-sense row could not be read ({line.reason}) - if that "
            f"port is still in auto-sense, --preflight will not say so: "
            f"{line.line.strip()!r}")
    return {row.port: row.state for row in result if row.enabled}


def _read_identity(audit: SwitchAudit, runner: CommandSource) -> None:
    """Model, release and uptime from `show sys-info`, and a coverage row.

    Recorded as a source either way: a device that does not answer it is a
    device whose report cannot say which release it describes, and that is
    exactly the kind of thinness the coverage sheet exists to show.
    """
    has_capture = getattr(runner, "has_capture", None)
    if has_capture is not None and not has_capture("show sys-info"):
        # replaying a capture taken before every run read sys-info: the
        # device was never asked, so it is not a source that failed - marking
        # it as one turned every Coverage row of an old capture to 'warn'
        log.info("[%s] capture has no 'show sys-info' - release and model "
                 "unknown", audit.name)
        return
    out = _run(audit, runner, "show sys-info", required=False, absent_ok=True)
    if not out:
        audit.record_source("sys-info", False,
                            "the device did not answer 'show sys-info' - the "
                            "release and model of this switch are unknown")
        return
    audit.uptime_days = parse_uptime_days(out)
    audit.release, audit.model = parse_release_and_model(out)
    detail = " ".join(part for part in (audit.model, audit.release) if part)
    audit.record_source("sys-info", True, detail or "no model or release printed")


def _run(audit: SwitchAudit, runner: CommandSource, command: str,
         required: bool, absent_ok: bool = False) -> str | None:
    try:
        return runner.run(command)
    except CommandError as exc:
        # condense the device's answer so the report shows WHY it failed
        detail = " | ".join(
            line.strip() for line in str(exc.output or exc).splitlines()
            if line.strip())[:200]
        # absent_ok: this command legitimately does not exist on every model /
        # release (e.g. 'show ist' on access ERS without an IST, the lldp
        # variant of the other platform, 'show vlan members' on older BOSS).
        # Its failure is expected version variance - log it, but keep it out of
        # the report entirely.
        if absent_ok and not required:
            log.info("[%s] '%s' unavailable on this device (%s) - skipped",
                     audit.name, command, detail)
            return None
        msg = f"'{command}' failed: {detail}"
        (audit.errors if required else audit.warnings).append(msg)
        log.log(logging.ERROR if required else logging.INFO, "[%s] %s", audit.name, msg)
        return None


def _merge_port_details(audit: SwitchAudit, extra: list[PortState]) -> None:
    """Fill gaps in the already-collected ports from a second port table.

    Only ever adds: the first source stays authoritative for the state it
    reported, and ports it never mentioned are appended rather than dropped.
    """
    by_port = {p.port: p for p in audit.ports}
    for other in extra:
        port = by_port.get(other.port)
        if port is None:
            audit.ports.append(other)
            continue
        port.media = port.media or other.media
        if port.admin_up is None:
            port.admin_up = other.admin_up
        if port.oper_up is None:
            port.oper_up = other.oper_up


def _collect_voss(audit: SwitchAudit, runner: CommandSource) -> None:
    """The VOSS reads, in device order."""
    _read_voss_ports(audit, runner)
    out = _run(audit, runner, "show mlt", required=True)
    if out:
        audit.mlts = _read_mlts(audit, out)
    out = _run(audit, runner, "show virtual-ist", required=False)
    if out:
        audit.ist = _read_virtual_ist(audit, out)
    _read_voss_vlans(audit, runner)
    # port-level I-SID bindings catch services (e.g. CVLAN/switched-UNI) that
    # `show vlan i-sid` may not list
    out = _run(audit, runner, "show interfaces gigabitEthernet i-sid", required=False)
    if out:
        _merge_port_isids(audit, _read_port_isids(audit, out))


def _read_vlan_isids(audit: SwitchAudit, out: str) -> list[VlanInfo]:
    """`show vlan i-sid` -> the VLAN/I-SID spine, read by fabric-weft.

    This is the one read the whole plan hangs off: which VLAN carries which
    service. 9.x prints the VLAN's OWN name between the two, and a release read
    as the other glued two names into one cell - which then travelled into
    every sheet's name column and into the fabric's I-SID names. The library
    cuts by column with the overflow tolerance, so a VLAN name longer than its
    column pushes the I-SID name right instead of bleeding into it
    (fabric-weft decision 0018).

    `vlan_type` is deliberately not set here: it comes from `show vlan basic`
    a few lines later, and this table does not print it.
    """
    vlans: list[VlanInfo] = []
    try:
        result = parse_vlan_isids(out)
    except WeftError as exc:
        audit.errors.append(f"'show vlan i-sid' could not be read: {exc}")
        return vlans
    for row in result:
        vlans.append(VlanInfo(vlan_id=row.vlan_id, isid=row.isid,
                              name=row.vlan_name or "",
                              isid_name=row.isid_name or ""))
    for skipped in result.skipped:
        audit.errors.append(
            f"'show vlan i-sid': a row could not be read ({skipped.reason}) - "
            f"that VLAN's I-SID is missing, and the plan is built on this table")
    return vlans


def _read_vlan_members(audit: SwitchAudit, out: str) -> dict[int, list[str]]:
    """`show vlan members` -> {vlan: configured member ports}, by fabric-weft.

    A VLAN the table lists with NO members is left OUT of the answer rather
    than mapped to an empty list, which is what the local parser did and what
    the one caller needs: it writes `vlan.members = members.get(id, what it
    had)`, so an empty list would WIPE a membership another source knew. On a
    flex-UNI box that is the normal case - membership is per I-SID there and
    this table is legitimately empty - and the read is documented as "never
    load-bearing". Absence of data must not overwrite data.

    The library reads the wrapped PORT MEMBER column (a long list broken after
    a comma) and guesses a breakout range's channel count, which is right here:
    membership is joined against the real port table, so a port that does not
    exist is dropped there, while one left out silently loses its VLAN
    (fabric-weft decision 0020).
    """
    members: dict[int, list[str]] = {}
    try:
        result = parse_vlan_members(out)
    except WeftError as exc:
        audit.warnings.append(f"'show vlan members' could not be read: {exc}")
        return members
    for row in result:
        if row.ports:
            members[row.vlan_id] = list(row.ports)
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show vlan members': a row could not be read ({skipped.reason}) - "
            f"that VLAN's port membership is missing from the report")
    return members


def _read_port_isids(audit: SwitchAudit, out: str) -> list[PortIsidRow]:
    """`show interfaces gigabitEthernet i-sid` -> the rows the collector keeps.

    Read by fabric-weft; the shape stays the collector's own, so nothing
    downstream of `audit.port_isid_rows` changes. The library's record carries
    more than this (the I-SID type, its name, the origin flags, BPDU,
    mac-suni); only the three fields the sheets and the preflight read are
    taken, and the rest waits for a consumer that wants it.

    The VLAN is VLANID, falling back to C-VID: a switched-UNI row prints
    'N/A' for the platform VLAN because a flex-UNI box has none, and the c-vid
    is then the VLAN the service actually carries.
    """
    rows: list[PortIsidRow] = []
    try:
        result = parse_port_isids(out)
    except WeftError as exc:
        audit.errors.append(f"'show interfaces gigabitEthernet i-sid' could not "
                            f"be read: {exc}")
        return rows
    for row in result:
        vlan = row.vlan_id if row.vlan_id is not None else row.customer_vid
        rows.append({"port": row.port, "isid": row.isid, "vlan": vlan})
    for skipped in result.skipped:
        audit.errors.append(
            f"'show interfaces gigabitEthernet i-sid': a row could not be read "
            f"({skipped.reason}) - if it is a port's I-SID, that port's service "
            f"is missing from the plan and from the comparison")
    return rows


def _read_mlts(audit: SwitchAudit, out: str) -> list[MltState]:
    """`show mlt` -> MltState per MLT, read by fabric-weft.

    The command prints four tables and the library merges all four into one
    record, so what used to be two local parsers (`parse_mlt` for the Mlt Info
    and data-path tables, `parse_mlt_lacp` for the LACP one) is one call.

    This reader could not exist until fabric-weft could say what it does not
    know: a channelized range that crosses parent ports ('1/17/1-1/18/4') does
    not print how many channels each port has, and the library used to guess.
    Guessed members are the one thing an MLT must never gain - an invented leg
    reads as a degraded MLT on the check that says whether a re-patched link
    came back - so the library now refuses unless the caller asks, and the
    caller for members never does (its decision 0020).
    """
    mlts: list[MltState] = []
    try:
        result = parse_mlts(out)
    except WeftError as exc:
        audit.errors.append(f"'show mlt' could not be read: {exc}")
        return mlts
    for row in result:
        mlts.append(MltState(
            mlt_id=row.mlt_id,
            name=row.name,
            mlt_type=row.port_type,
            admin=row.admin_type,
            current=row.current_type,
            members=list(row.members),
            in_datapath=_programmed(row.programmed_on),
            lacp=row.lacp_enabled,
            vlans=list(row.vlan_ids),
            # the name, or an ADMIN/CURRENT of 'ist' - the same two signals the
            # local parser used. Only what the switch SAYS: the production vIST
            # says neither, which is what `infra_reason` is for (D26).
            is_ist=name_says_ist(row.name)
            or "ist" in (row.admin_type.lower(), row.current_type.lower()),
        ))
    for skipped in result.skipped:
        audit.errors.append(
            f"'show mlt': a row could not be read ({skipped.reason}) - if it is "
            f"an MLT, its members are missing from the comparison")
    return mlts


def _programmed(column: str | None) -> bool | None:
    """The `PROGRAMMED IN DATA PATH` column -> has this MLT ports forwarding?

    LOCAL, REMOTE or both => yes; NONE or anything else => no; the column
    absent (a release that does not print that table) => unknown, which is NOT
    the same as no and must never be rendered as '0 up'.
    """
    if column is None:
        return None
    return "LOCAL" in column.upper() or "REMOTE" in column.upper()


def _read_port_states(audit: SwitchAudit, out: str) -> list[PortState]:
    """`show interfaces gigabitEthernet state` -> the preferred port-state
    source, read by fabric-weft.

    The shape stays the collector's own: `state_reason` is a string ('' where
    the switch printed '--'), and `last_change` the DATE column as text, which
    is what the sheets and `usage.reclassify` already read. The library returns
    a real `datetime` for it and REFUSES a row whose DATE is in a shape it
    cannot read, instead of leaving the stamp in REASON and reporting the port
    as never having changed state (its decision 0005).

    A refused row means that port is not in this answer at all, so it is a
    warning naming the row. The `interface` variant below is read next and
    appends a port this table lost, with its admin/oper state but no date -
    and if that variant is refused too, the port is missing from the sheet
    with the warning saying so. That is the trade decision 0005 makes: a port
    nobody can see is looked at, while a port that claims it has never changed
    state since boot reads as decommissioned and gets planned as unused.
    """
    states: list[PortState] = []
    try:
        result = parse_port_states(out)
    except DeviceError as exc:
        # this release does not know the variant - the caller tries the next
        log.info("[%s] %s", audit.name, exc)
        return states
    except WeftError as exc:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet state' could not be read ({exc})")
        return states
    for row in result:
        states.append(PortState(
            port=row.port, admin_up=row.admin_up, oper_up=row.oper_up,
            state_reason=row.reason or "",
            last_change=format_last_change(row.changed_at)))
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet state': a row could not be read "
            f"({skipped.reason}) - that port is left out of the port state; "
            f"check it by hand: {skipped.line.strip()!r}")
    return states


def _read_port_interfaces(audit: SwitchAudit, out: str) -> list[PortState]:
    """`show interfaces gigabitEthernet [interface]` -> port state and the
    media type, read by fabric-weft.

    Second in the fallback chain, and the only source of `media` (the
    DESCRIPTION column: '10GbSR', 'Gbic1000BaseT'). The library's record also
    carries the ifindex, LINK TRAP, PORT LOCK, MTU and the port's own MAC;
    nothing reads those yet.

    What the local parser did and this does not: read a capture with no header
    at all, by scanning every line for a port id followed by two up/down
    tokens. That fallback had no caller - the collector feeds it the output of
    a real command, which always prints its header first - and it was not
    harmless: given a Port STATE table it read the PORTSTATE column as the
    media type and reported every port's media as 'up'. The library says "no
    table with the columns INDEX DESCRIPTION MTU" instead, which is the honest
    answer.
    """
    ports: list[PortState] = []
    try:
        result = parse_port_interfaces(out)
    except DeviceError as exc:
        log.info("[%s] %s", audit.name, exc)
        return ports
    except WeftError as exc:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet interface' could not be read ({exc})")
        return ports
    for row in result:
        ports.append(PortState(port=row.port, media=row.description,
                               admin_up=row.admin_up, oper_up=row.oper_up))
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet interface': a row could not be "
            f"read ({skipped.reason}): {skipped.line.strip()!r}")
    return ports


def _read_voss_ports(audit: SwitchAudit, runner: CommandSource) -> None:
    # Port-state fallback chain: which variants exist differs across 8.x
    # releases. First command that yields ports wins. The plain
    # `show interfaces gigabitEthernet` is deliberately NOT used: it prints
    # several full-width sections (Port Interface, Port Name, Port Config, ...)
    # per port - 2000+ lines on large stacks - which is slow and can desync the
    # session. Both variants below are one narrow row per port and carry the
    # ADMIN/OPER state we actually need.
    port_sources = (
        ("show interfaces gigabitEthernet state", _read_port_states),
        ("show interfaces gigabitEthernet interface", _read_port_interfaces),
    )
    for command, read in port_sources:
        # once we already have the port state, a later variant only adds the
        # media type - its absence on this release is not worth a warning
        out = _run(audit, runner, command, required=False,
                   absent_ok=bool(audit.ports))
        if not out:
            continue
        parsed = read(audit, out)
        if not parsed:
            continue
        if not audit.ports:
            audit.ports = parsed
            # the 'state' table has no DESCRIPTION column, so on its own it
            # leaves the media type blank. Keep going to the 'interface'
            # variant and merge that column in rather than sending a second
            # command later; both tables are one narrow row per port.
            if all(p.media for p in parsed):
                break
            continue
        _merge_port_details(audit, parsed)
        break
    if not audit.ports:
        audit.errors.append(
            "no port state obtained: all 'show interfaces gigabitEthernet' "
            "variants failed or returned nothing")


def _read_virtual_ist(audit: SwitchAudit, out: str) -> IstState | None:
    """`show virtual-ist` -> this switch's vIST, read by fabric-weft.

    None when the switch has no vIST, which is most switches. The library
    returns the richer record (dialect, state, role); only what `IstState`
    carries is kept, because nothing downstream asks for the rest yet.
    """
    try:
        result = parse_virtual_ist(out)
    except WeftError as exc:
        audit.warnings.append(f"'show virtual-ist' could not be read ({exc})")
        return None
    for line in result.skipped:
        audit.warnings.append(f"a 'show virtual-ist' row could not be read "
                              f"({line.reason}): {line.line.strip()!r}")
    for ist in result:
        return IstState(peer_ip=ist.peer_ip, vlan=ist.vlan_id,
                        enabled=ist.enabled, session_up=ist.up,
                        raw=f"{ist.peer_ip} {ist.vlan_id} {ist.enabled} {ist.up}")
    return None


def _read_vlan_basic(audit: SwitchAudit,
                     out: str) -> tuple[dict[int, str], dict[int, str]]:
    """`show vlan basic` -> ({vlan: name}, {vlan: type}), read by fabric-weft.

    This was two local parsers over one command (`parse_vlan_basic` and
    `parse_vlan_types`); the library's `Vlan` already carries both, plus the
    MSTP instance, protocol id, subnet and VRF nothing here asks for yet.

    The TYPE column matters as much as the name: it is the only place the
    switch says a VLAN is an SPB backbone VLAN, which is how the planner knows
    an MLT carrying nothing else is the fabric and not a server LAG.
    """
    try:
        result = parse_vlans(out)
    except WeftError as exc:
        audit.warnings.append(f"'show vlan basic' could not be read ({exc}) - "
                              f"VLAN names and types are missing")
        return {}, {}
    for line in result.skipped:
        audit.warnings.append(
            f"a 'show vlan basic' row could not be read ({line.reason}) - that "
            f"VLAN keeps the I-SID name and no type, so an SPB backbone VLAN "
            f"on it would not be recognised: {line.line.strip()!r}")
    vlans = list(result)
    return ({v.vlan_id: v.name or "" for v in vlans},
            {v.vlan_id: v.vlan_type or "" for v in vlans})


def _read_voss_vlans(audit: SwitchAudit, runner: CommandSource) -> None:
    out = _run(audit, runner, "show vlan i-sid", required=True)
    if out:
        audit.vlans = _read_vlan_isids(audit, out)
    out = _run(audit, runner, "show vlan basic", required=False)
    names, types = _read_vlan_basic(audit, out) if out else ({}, {})
    for vlan in audit.vlans:
        # the VLAN's own name; if 'show vlan basic' didn't cover it, fall back
        # to the I-SID name so the name column is never needlessly blank
        vlan.name = (full_vlan_name(vlan.name, names.get(vlan.vlan_id, ""))
                     or vlan.isid_name)
        vlan.vlan_type = types.get(vlan.vlan_id, vlan.vlan_type)
    # configured port membership per VLAN (for the inventory report); optional
    # and quiet - not every release has it and it is never load-bearing
    out = _run(audit, runner, "show vlan members", required=False, absent_ok=True)
    if out:
        members = _read_vlan_members(audit, out)
        for vlan in audit.vlans:
            vlan.members = members.get(vlan.vlan_id, vlan.members)


_VLAN_CREATE_NAME = re.compile(r'^\s*vlan create (\d+) name "([^"]*)"', re.MULTILINE)


def _complete_vlan_names(audit: SwitchAudit, running_config: str) -> None:
    """Whole VLAN names from the running-config, for the ones a table cut.

    9.4 cuts a VLAN name with '~' in both tables that print it: `show vlan
    i-sid` at 31 characters, `show vlan basic` at 15 (lab). Only the config
    holds it whole, and it is read anyway whenever the sheets or a config
    output are made."""
    if audit.platform is not Platform.VOSS:
        return
    whole = {int(m.group(1)): m.group(2)
             for m in _VLAN_CREATE_NAME.finditer(running_config)}
    for vlan in audit.vlans:
        if vlan.name.endswith("~") and whole.get(vlan.vlan_id, "").startswith(
                vlan.name[:-1]):
            vlan.name = whole[vlan.vlan_id]


def full_vlan_name(from_isid_table: str, from_basic: str) -> str:
    """The VLAN's name, whole where possible.

    9.x `show vlan i-sid` cuts a long VLAN name at its column and marks it with
    '~' ('dc1-servers-production-backend-~', 9.4 lab). `show vlan basic` may
    carry it whole: it is taken when it continues the cut name, and the cut
    one, '~' and all, otherwise - a visible cut beats a silent guess."""
    if not from_isid_table:
        return from_basic
    if from_isid_table.endswith("~") and from_basic.startswith(from_isid_table[:-1]):
        return from_basic
    return from_isid_table


def _merge_port_isids(audit: SwitchAudit,
                      port_isid_rows: list[PortIsidRow]) -> None:
    # keep them for the per-port VLAN/I-SID columns (flex-UNI boxes have no
    # platform-VLAN members) instead of re-running the command later
    audit.port_isid_rows = port_isid_rows
    by_vlan = {v.vlan_id: v for v in audit.vlans}
    for row in port_isid_rows:
        if row["vlan"] is None:
            continue
        existing = by_vlan.get(row["vlan"])
        if existing is None:
            new = VlanInfo(vlan_id=row["vlan"], isid=row["isid"])
            audit.vlans.append(new)
            by_vlan[row["vlan"]] = new
        elif existing.isid is None:
            existing.isid = row["isid"]
        elif existing.isid != row["isid"]:
            audit.warnings.append(
                f"VLAN {row['vlan']}: port {row['port']} binds I-SID "
                f"{row['isid']} but the VLAN-level binding is {existing.isid}")


def _collect_ers(audit: SwitchAudit, runner: CommandSource) -> None:
    out = _run(audit, runner, "show interfaces", required=True)
    if out:
        audit.ports = ers_parsers.parse_ports(out)
    out = _run(audit, runner, "show mlt", required=True)
    if out:
        audit.mlts = ers_parsers.parse_mlt(out)
    # access ERS boxes dual-homed to an SMLT core have no IST of their own and
    # reject the command outright - that is expected, not a finding
    out = _run(audit, runner, "show ist", required=False, absent_ok=True)
    if out:
        audit.ist = ers_parsers.parse_ist(out)
    out = _run(audit, runner, "show vlan", required=True)
    if out:
        audit.vlans = ers_parsers.parse_vlans(out)


def _collect_fdb(audit: SwitchAudit, runner: CommandSource
                 ) -> dict[str, list[tuple[str, int | None]]]:
    """Learned MAC addresses per port.

    VOSS has no `show mac-address-table`; the forwarding database is read per
    port with `show interfaces gigabitEthernet fdb-entry [<port>]`. The bare
    form (whole box in one command) is tried first; if the release insists on a
    port argument, fall back to asking only the ports that are operationally UP
    - a down port has nothing learned, and this keeps a 48-port box from costing
    48 commands. ERS/BOSS keeps the classic `show mac-address-table`.
    """
    if audit.platform is not Platform.VOSS:
        out = _run(audit, runner, "show mac-address-table",
                   required=False, absent_ok=True)
        return parse_mac_table(out) if out else {}

    table = _collect_vlan_fdb(audit, runner)
    # flex-UNI MACs are in the I-SID FDB, not the VLAN FDB (decision 0007), and
    # every port the new-switch config writes is flex-UNI: without this read a
    # verification on the new switches found no MAC on any of them
    out = _run(audit, runner, "show i-sid mac-address-entry", required=False,
               absent_ok=True)
    for key, entries in (_read_isid_fdb(audit, out) if out else {}).items():
        known = {mac for mac, _ in table.get(key, [])}
        table.setdefault(key, []).extend(e for e in entries if e[0] not in known)
    return table


# the I-SID FDB prints an MLT by id ('MLT-401') or by its name; a front port is
# 'Port-1/7', and 'Port-cpp' is the CPU, which is nobody's access port
_FDB_MLT = re.compile(r"^MLT-(\d+)$", re.IGNORECASE)


def _read_isid_fdb(audit: SwitchAudit, out: str
                   ) -> dict[str, list[tuple[str, int | None]]]:
    """`show i-sid mac-address-entry` -> {interface: [(mac, None)]}, by
    fabric-weft, in the shape `parse_mac_table` returns.

    Flex-UNI (Switched UNI) MACs live in the I-SID FDB, not the VLAN FDB
    (decision 0007), and every port the new-switch config writes is flex-UNI.

    Only `learned` + `LOCAL` rows are a port of THIS switch: a NON-LOCAL row
    was learned over the fabric, so its interface is the uplink, and an
    IST_PEER row sits on the vIST peer's leg. Counting either would put the
    whole fabric's MACs on one uplink port and make a re-patched link look
    alive wherever it landed.

    Those are also the rows that name a BINDING rather than an interface -
    'u:1/9', 'u:MLT-408', 'c695:MLT-401' (production VSP-7520, 9.4.2.0) - so
    every one of them is read through `endpoint`, which fabric-weft strips the
    prefix off. Read through `interface` they keyed as 'name:u:1/9': a front
    port filed under an MLT name nothing could match, and a flex-UNI leaf's own
    MACs landed on no port at all. `_read_port_fdb` below keeps `interface`:
    the VLAN FDB names a port or an MLT and never a binding.

    No VLAN is returned with the MAC (the `None`): this table names the I-SID,
    and the VLAN a c-vid maps to is the sheets' business, not the FDB's.
    """
    found: dict[str, list[tuple[str, int | None]]] = {}
    try:
        result = parse_isid_mac_entries(out)
    except WeftError as exc:
        audit.warnings.append(
            f"'show i-sid mac-address-entry' could not be read ({exc}) - the "
            f"MACs of every flex-UNI port are missing from this collection")
        return found
    for row in result:
        if row.status.lower() != "learned" or row.entry_type.upper() != "LOCAL":
            continue
        mlt = _FDB_MLT.match(row.endpoint)
        if row.port:
            key = row.port
        elif mlt:
            key = f"mlt:{mlt.group(1)}"      # fanned out to the members later
        else:
            key = f"name:{row.endpoint}"     # real VOSS prints the MLT's NAME
        found.setdefault(key, []).append((row.mac, None))
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show i-sid mac-address-entry': a row could not be read "
            f"({skipped.reason}) - that MAC is missing from the port it was "
            f"learned on: {skipped.line.strip()!r}")
    return found


def _read_port_fdb(audit: SwitchAudit, out: str
                   ) -> dict[str, list[tuple[str, int | None]]]:
    """`show interfaces gigabitEthernet fdb-entry` -> {interface: [(mac, vlan)]}.

    By fabric-weft (`parse_port_fdb`, library decision 0026), in the shape
    `parse_mac_table` returns - the same change `_read_isid_fdb` made for the
    I-SID FDB (D27). Keyed the way the caller expects: the port when the row is
    a front port, `mlt:<id>` when the switch printed `MLT-<id>`, and
    `name:<interface>` when it printed the MLT's NAME, which real VOSS does.

    What the library adds over the local shape-guessing parser: it reads the
    table as a table, so a body split by a PAGE BREAK is still read whole (the
    same defect cost five MAC addresses of `show vlan mac-address-entry` in
    silence, with a golden file agreeing); and a row it cannot read becomes a
    warning instead of a line it quietly skips. Proved equal to
    `parse_mac_table` on every capture either repository holds plus the
    reconstruction in `tests/test_migration_sheets.py` - six inputs, zero
    differences - before the swap, as D27 requires.
    """
    found: dict[str, list[tuple[str, int | None]]] = {}
    try:
        result = parse_port_fdb(out)
    except WeftError as exc:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet fdb-entry' could not be read "
            f"({exc}) - the MACs of every port are missing from this collection")
        return found
    for row in result:
        mlt = _FDB_MLT.match(row.interface)
        if row.port:
            key = row.port
        elif mlt:
            key = f"mlt:{mlt.group(1)}"      # fanned out to the members later
        else:
            key = f"name:{row.interface}"    # real VOSS prints the MLT's NAME
        found.setdefault(key, []).append((row.mac, row.vlan_id))
    if result.skipped and not found:
        # Nothing read at all, and the library complained: the TABLE was not
        # recognised, not a row in it. Its parser matches on the 'Port Fdb'
        # title, so a release that prints this FDB under another heading lands
        # here - and every MAC of the switch is gone. That is the one failure
        # the swap from the local shape-guessing parser could introduce, so it
        # says so in those words instead of once per row about a row.
        #
        # An empty FDB is NOT this: a flex-UNI leaf has nothing in its VLAN FDB
        # (library decision 0026), the library reads the empty table fine and
        # reports no records and nothing skipped.
        audit.warnings.append(
            f"'show interfaces gigabitEthernet fdb-entry' could not be read "
            f"({result.skipped[0].reason}) - every MAC of this switch is "
            f"missing from the collection. Keep the output (--save-raw) so the "
            f"parser can be taught this release's shape")
        return found
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show interfaces gigabitEthernet fdb-entry': a row could not be "
            f"read ({skipped.reason}) - that MAC is missing from the port it "
            f"was learned on: {skipped.line.strip()!r}")
    return found


def _collect_vlan_fdb(audit: SwitchAudit, runner: CommandSource
                      ) -> dict[str, list[tuple[str, int | None]]]:
    """The VLAN FDB of a VOSS switch, whole box first, per up port if not.

    Per port only when the release REFUSED the bare command. A bare command
    that answered with an empty table is an answer: a flex-UNI leaf has
    nothing in its VLAN FDB (9.4 lab: '0 out of 2 entries'), and asking each
    up port again cost up to 48 commands on every verification run. No text at
    all is not an answer - a real one has its header - so a device that says
    nothing still gets asked port by port.

    This branch is the one command `--dry-run` cannot find by walking: it
    falls through to here, and a preview has no ports to walk. (It used to say
    the opposite in this docstring, for months, and the preview had never
    listed the per-port form.) `commands.toml` declares it with an `unreached`
    line and the preview appends it from there, so the list a change board
    reads is complete."""
    out = _run(audit, runner, "show interfaces gigabitEthernet fdb-entry",
               required=False, absent_ok=True)
    if out and out.strip():
        return _read_port_fdb(audit, out)

    table: dict[str, list[tuple[str, int | None]]] = {}
    up_ports = [p.port for p in audit.ports if p.oper_up]
    if not up_ports:
        return table
    log.info("[%s] per-port FDB fallback for %d up port(s)",
             audit.name, len(up_ports))
    for port in up_ports:
        out = _run(audit, runner,
                   f"show interfaces gigabitEthernet fdb-entry {port}",
                   required=False, absent_ok=True)
        if out:
            # Deliberately still the local shape-guessing parser, not the
            # library one the whole-box form above now uses. Nobody has ever
            # captured the PER-PORT form: the library declares the argument but
            # has no fixture for it, and its parser matches on the table's
            # 'Port Fdb' title. If this release prints that table under another
            # heading, the library would return nothing and these MACs would
            # vanish - on the one path that only runs on the old releases this
            # fallback exists for. `parse_mac_table` guesses by row shape, so it
            # reads the rows whatever the heading says. Capture request C2 in
            # docs/CAPTURE-REQUESTS.md is what would let this line go too.
            for key, entries in parse_mac_table(out).items():
                table.setdefault(key, []).extend(entries)
    return table



def _merge_bindings(target: list[VlanBinding], new: list[VlanBinding]) -> None:
    """Fold one source's bindings into a port's or MLT's list.

    A binding is the same binding when it names the same VLAN (or, for
    untagged traffic that has no c-vid of its own, the same I-SID). Merging
    only ever fills gaps: whichever source spoke first keeps what it said, and
    a later source can add the I-SID or the tagging it did not know. Sources
    are accumulated so the sheet can show where a cell came from.
    """
    for incoming in new:
        match = None
        for existing in target:
            if incoming.vlan is not None and existing.vlan == incoming.vlan:
                match = existing
                break
            if incoming.vlan is None and existing.vlan is None \
                    and existing.isid == incoming.isid:
                match = existing
                break
        if match is None:
            target.append(incoming)
            continue
        if match.isid is None and incoming.isid is not None:
            match.isid, match.isid_note = incoming.isid, ""
        if not match.tagging and incoming.tagging:
            match.tagging = incoming.tagging
        if incoming.source and incoming.source not in match.source.split(","):
            match.source = ",".join(filter(None, [match.source, incoming.source]))


def _sync_flat_lists(holder: PortState | MltState) -> None:
    """Keep the flat vlans/isids lists in step with the bindings.

    Both stay: the pairs are what a human reads, the flat lists are what
    filtering and sorting in the workbook use.
    """
    holder.bindings.sort(key=lambda b: (b.vlan is None, b.vlan or 0, b.isid or 0))
    holder.vlans = sorted({b.vlan for b in holder.bindings if b.vlan is not None})
    holder.isids = sorted({b.isid for b in holder.bindings if b.isid is not None})


# (port -> bindings, MLT id -> bindings, VLAN -> (name, local I-SID or None))
ConfigBindings = tuple[dict[str, list[VlanBinding]], dict[int, list[VlanBinding]],
                       dict[int, tuple[str, "int | None"]]]


def _config_bindings(audit: SwitchAudit,
                     _cache: dict[str, ConfigBindings] | None = None) -> ConfigBindings:
    """Per-port and per-MLT bindings, and the VLANs, from the running-config.

    This is the only source that knows tagged from untagged, so it is read
    first and the show-command sources fill in around it. Returns
    (port bindings, MLT bindings, {vlan_id: (name, local I-SID or None)}).
    """
    if not audit.running_config:
        return {}, {}, {}
    if _cache is not None and "bindings" in _cache:
        return _cache["bindings"]
    try:
        if audit.platform is Platform.VOSS:
            voss = voss_config.parse_voss_config(audit.running_config)
            ports, mlts = voss_config.port_bindings(voss), voss_config.mlt_bindings(voss)
            vlans = {vid: (voss.vlan_names.get(vid, ""), voss.vlan_isid.get(vid))
                     for vid in set(voss.vlan_members) | set(voss.vlan_names)
                     | set(voss.vlan_isid)}
            names = dict(voss.port_names)
        else:
            ers = ers_config.parse_ers_config(audit.running_config)
            ports, mlts = ers_config.port_bindings(ers), {}
            vlans = {vid: (v.name, None) for vid, v in ers.vlans.items()}
            names = {p: port.name for p, port in ers.ports.items() if port.name}
        # the configured port names ride along: the same config, no extra command
        by_port = {p.port: p for p in audit.ports}
        for port_id, name in names.items():
            if port_id in by_port and not by_port[port_id].name:
                by_port[port_id].name = name
    except Exception as exc:                       # never lose a run to a config
        audit.warnings.append(f"running-config not usable as a VLAN source: {exc}")
        audit.record_source("running-config", False, str(exc)[:120])
        # cache the failure as well: with an empty cache the second consumer
        # would parse the config again and add a duplicate warning and a
        # duplicate coverage row
        empty: ConfigBindings = ({}, {}, {})
        if _cache is not None:
            _cache["bindings"] = empty
        return empty
    audit.record_source("running-config", True,
                        f"{len(ports)} port(s) with VLAN bindings")
    result = (ports, mlts, vlans)
    if _cache is not None:
        _cache["bindings"] = result
    return result


def _add_config_only_vlans(audit: SwitchAudit,
                           config_vlans: dict[int, tuple[str, int | None]]) -> None:
    """Adopt VLANs the config configures but `show vlan` never reported.

    A VLAN that exists in the running-config exists on the box. Leaving it out
    of `audit.vlans` would keep it out of the fabric comparison too, and every
    binding for it would then reach the sheet as an unresolved '?'.
    """
    known = {v.vlan_id for v in audit.vlans}
    added = []
    for vid, (name, isid) in sorted(config_vlans.items()):
        if vid in known:
            continue
        audit.vlans.append(VlanInfo(vlan_id=vid, name=name, isid=isid))
        added.append(vid)
    if added:
        log.info("[%s] %d VLAN(s) taken from the running-config that "
                 "'show vlan' did not list: %s", audit.name, len(added),
                 ",".join(map(str, added)))


def _build_port_bindings(audit: SwitchAudit, by_port: dict[str, PortState],
                         cfg_cache: dict[str, ConfigBindings] | None = None) -> None:
    """Assemble each port's VLAN<->I-SID pairs from every source that has them.

    Three sources, most authoritative first:
      running-config   - membership AND tagged/untagged (the only one with it)
      show vlan members - platform-VLAN membership, no tagging
      show interfaces gigabitEthernet i-sid - per-port bindings on a flex-UNI
                         box, where platform VLANs have no members at all
    """
    config_ports, _, config_vlans = _config_bindings(audit, cfg_cache)
    _add_config_only_vlans(audit, config_vlans)
    for port_name, bindings in config_ports.items():
        port = by_port.get(port_name)
        if port is not None:
            _merge_bindings(port.bindings, bindings)

    isid_of = {v.vlan_id: v.isid for v in audit.vlans}
    members_seen = False
    for vlan in audit.vlans:
        for member in vlan.members:
            port = by_port.get(member)
            if port is None:
                continue
            members_seen = True
            _merge_bindings(port.bindings, [VlanBinding(
                vlan=vlan.vlan_id, isid=isid_of.get(vlan.vlan_id),
                source="vlan-members")])
    audit.record_source("vlan membership", members_seen,
                        "" if members_seen else "no VLAN carried member ports")

    for row in audit.port_isid_rows:
        port = by_port.get(row["port"])
        if port is None:
            continue
        _merge_bindings(port.bindings, [VlanBinding(
            vlan=row["vlan"], isid=row["isid"], source="port-i-sid")])

    for port in audit.ports:
        _sync_flat_lists(port)
        port.tagging = tagging_summary(port.bindings)


def _build_mlt_bindings(audit: SwitchAudit, by_port: dict[str, PortState],
                        cfg_cache: dict[str, ConfigBindings] | None = None) -> None:
    """An MLT carries the union of what its member ports carry.

    VOSS prints a VLAN IDS column in `show mlt`; ERS prints nothing at all, so
    reading only that column would leave every ERS aggregation - the uplink MLT
    included - without VLANs on the sheet. Deriving from the members works on
    both platforms, and where `show mlt` does have an opinion the two are
    cross-checked rather than one silently winning.
    """
    _, config_mlts, _cfg_vlans = _config_bindings(audit, cfg_cache)
    isid_of = {v.vlan_id: v.isid for v in audit.vlans}
    for mlt in audit.mlts:
        from_column = list(mlt.vlans)
        mlt.bindings = []
        _merge_bindings(mlt.bindings, config_mlts.get(mlt.mlt_id, []))
        for member in mlt.members:
            port = by_port.get(member)
            if port is None:
                continue
            _merge_bindings(mlt.bindings, [VlanBinding(
                vlan=b.vlan, isid=b.isid, tagging=b.tagging,
                source=f"member {member}" if not b.source else b.source,
                isid_note=b.isid_note) for b in port.bindings])
        # compare BEFORE the column is merged in - afterwards every VLAN it
        # named is in mlt.vlans by construction and the check can never fire
        from_members = {b.vlan for b in mlt.bindings if b.vlan is not None}
        # ...and only when the members had something to say. A box that rejects
        # every 'show interfaces' variant contributes no member bindings at
        # all, and every VLAN in the column would look unaccounted for.
        missing = ([v for v in from_column if v not in from_members]
                   if from_members else [])
        _merge_bindings(mlt.bindings, [
            VlanBinding(vlan=v, isid=isid_of.get(v), source="show mlt")
            for v in from_column])
        _sync_flat_lists(mlt)
        # the column and the members disagreeing is worth knowing about: one of
        # them is describing an aggregation that is not the one on the wire
        if missing:
            audit.warnings.append(
                f"MLT {mlt.mlt_id}: 'show mlt' lists VLAN(s) "
                f"{','.join(map(str, missing))} that no member port carries")


def _enrich_migration_fields(audit: SwitchAudit, runner: CommandSource,
                             pull_macs: bool = False,
                             mac_cap: int = MAC_CAP) -> None:
    """Per-port data the migration sheets need: MLT membership + LACP, VLANs and
    their I-SIDs, tagging, and - when pull_macs is set - learned MACs, the
    pluggable optic and whether the port ever passed traffic. Everything except
    the MAC/optics/counter fetch is derived from data already collected, so it
    costs no extra commands.
    """
    by_port = {p.port: p for p in audit.ports}

    # MLT membership (+ LACP, parsed earlier from the same show mlt output)
    for mlt in audit.mlts:
        for member in mlt.members:
            port = by_port.get(member)
            if port is None:
                continue
            port.mlt_id, port.mlt_name = mlt.mlt_id, mlt.name
            port.lacp = mlt.lacp

    cfg_cache: dict[str, ConfigBindings] = {}
    _build_port_bindings(audit, by_port, cfg_cache)
    _build_mlt_bindings(audit, by_port, cfg_cache)

    if not pull_macs:
        return
    if audit.platform is Platform.VOSS and not audit.running_config:
        _read_mlt_services(audit, runner)
    _apply_learned_macs(audit, by_port, _collect_fdb(audit, runner), mac_cap)
    if audit.platform is Platform.ERS:
        _apply_ers_modules(by_port, _run(audit, runner, "show interfaces gbic-info",
                                         required=False, absent_ok=True))
    if audit.platform is Platform.VOSS:
        _apply_optics(by_port, _run(audit, runner, "show pluggable-optical-modules basic",
                                    required=False, absent_ok=True))
        _apply_traffic_counters(by_port, _run(
            audit, runner, "show interfaces gigabitEthernet statistics",
            required=False, absent_ok=True))


def _read_isid_mlt_endpoints(audit: SwitchAudit, out: str) -> dict[int, set[int]]:
    """`show i-sid` -> {MLT id: the I-SIDs it is an endpoint of}, by fabric-weft.

    Per-port tables do not list MLT endpoints at all (`show interfaces
    gigabitEthernet i-sid` prints '4 out of 6'), so this is the only place an
    MLT's services are read on a switch whose config was not.

    Both kinds of membership count: an MLT named in a binding (`c2200:401-402`
    or `u:403` - c-vid and untagged-traffic) and an MLT that is a plain member
    of a CVLAN I-SID's VLAN, which 9.x prints without a prefix. The holder is
    the same MLT and the service is the same service; which of the two it was
    is a question nothing downstream asks.
    """
    endpoints: dict[int, set[int]] = {}
    try:
        result = parse_isids(out)
    except WeftError as exc:
        audit.warnings.append(f"'show i-sid' could not be read ({exc}) - an MLT's "
                              f"services could not be compared")
        return endpoints
    for row in result:
        for mlt_id in ({b.mlt_id for b in row.mlt_bindings}
                       | set(row.vlan_member_mlts)):
            endpoints.setdefault(mlt_id, set()).add(row.isid)
    for skipped in result.skipped:
        audit.warnings.append(
            f"'show i-sid': a row could not be read ({skipped.reason}) - if that "
            f"service is on an MLT, the check that says whether a re-patched "
            f"link came back does not know about it: {skipped.line.strip()!r}")
    return endpoints


def _read_mlt_services(audit: SwitchAudit, runner: CommandSource) -> None:
    """The I-SIDs of each MLT, from `show i-sid`, when no config was read.

    The verification reads the new switches without their config, and the
    per-port I-SID table does not list MLT endpoints - so a member port's
    services could not be compared. One command, no secret in its output."""
    out = _run(audit, runner, "show i-sid", required=False, absent_ok=True)
    if not out:
        return
    endpoints = _read_isid_mlt_endpoints(audit, out)
    for mlt in audit.mlts:
        # as bindings, so the I-SID survives the report's resolution step
        # (which rebuilds every holder's I-SID list from its bindings)
        _merge_bindings(mlt.bindings, [VlanBinding(vlan=None, isid=isid,
                                                   source="show i-sid")
                                       for isid in sorted(endpoints.get(mlt.mlt_id, ()))])
        mlt.isids = sorted({b.isid for b in mlt.bindings if b.isid is not None})


def _apply_learned_macs(audit: SwitchAudit, by_port: dict[str, PortState],
                        table: dict[str, list[tuple[str, int | None]]],
                        mac_cap: int) -> None:
    """Learned MACs per port, capped; MLT entries fan out to their members.

    One MAC counts ONCE per port, however many rows of the FDB name it. The
    table is keyed by (VLAN, MAC), so a device reachable in two VLANs - a
    router sub-interface, a downstream switch, a VRRP peer - prints one row per
    VLAN with the same INTERFACE. Counting rows made `mac_total` larger than
    the list of MACs on exactly those ports, which reads as "capped": the sheet
    showed `aa:bb:... (+1 more)` for a single MAC, and `--changes-since`
    stopped comparing that port's MACs altogether, because `_complete_macs`
    takes `mac_total > len(macs)` as the list having been cut at `mac_cap`
    (drift.py).
    """
    by_mlt = {m.mlt_id: m for m in audit.mlts}
    by_mlt_name = {m.name: m for m in audit.mlts if m.name}
    for key, entries in table.items():
        targets: list[PortState] = []
        mlt = None
        if key.startswith("mlt:"):
            mlt = by_mlt.get(int(key.split(":", 1)[1]))
        elif key.startswith("name:"):
            # real VOSS prints the MLT's NAME in the fdb INTERFACE column
            mlt = by_mlt_name.get(key.split(":", 1)[1])
            if mlt is None:
                log.info("[%s] fdb interface '%s' matches no known MLT - "
                         "entries skipped", audit.name, key[5:])
        if mlt is not None:
            targets = [by_port[m] for m in mlt.members if m in by_port]
        elif key in by_port:
            targets = [by_port[key]]
        for port in targets:
            seen = {mac.lower() for mac in port.macs}
            for mac, _vlan in entries:
                if mac.lower() in seen:
                    continue
                seen.add(mac.lower())
                port.mac_total += 1
                if len(port.macs) < mac_cap:
                    port.macs.append(mac)


def _slot_port_rows(output: str | None, by_port: dict[str, PortState]
                    ) -> Iterator[tuple[PortState, list[str]]]:
    """(port, tokens) for every line of a per-port VOSS table that names a known
    slot/port in its first column."""
    for line in (output or "").splitlines():
        tokens = line.split()
        if len(tokens) < MIN_PORT_ROW_FIELDS or not PORT_RE.match(tokens[0]) \
                or "/" not in tokens[0]:
            continue
        port = by_port.get(tokens[0])
        if port is not None:
            yield port, tokens


def _apply_ers_modules(by_port: dict[str, PortState], output: str | None) -> None:
    """ERS reports no media type, so which link is fibre comes from here: a
    port with a module gets it as its transceiver; a port listed without one,
    and - once the output named at least one port - every port it does not
    list, is a fixed copper port. If nothing in the output could be read, the
    media stays unknown (and the plan says so) rather than guessed."""
    modules = ers_parsers.parse_gbic_info(output or "")
    if all(module is None for module in modules.values()):
        return                          # nothing read (or not a shape we know)
    standalone = all("/" not in p for p in by_port)
    listed = set()
    for raw_port, module in modules.items():
        name = raw_port.split("/", 1)[1] if standalone and raw_port.startswith("1/") else raw_port
        port = by_port.get(name)
        if port is None:
            continue
        listed.add(name)
        if module:
            port.transceiver = port.transceiver or module
        elif module == "" and not port.media:
            port.media = ERS_NO_MODULE
    for name, port in by_port.items():
        if name not in listed and not port.transceiver and not port.media:
            port.media = ERS_NO_MODULE


def _apply_optics(by_port: dict[str, PortState], output: str | None) -> None:
    """Pluggable optics (VOSS). Real columns are
    PORT NUM | TYPE | DDM SUPPORTED | VENDOR NAME | PART NUMBER | SKU, so
    TYPE/VENDOR/PART are taken around the TRUE/FALSE DDM token rather than by
    blind position (releases add/drop trailing columns)."""
    for port, tokens in _slot_port_rows(output, by_port):
        if port.transceiver:
            continue
        ddm = next((i for i, t in enumerate(tokens) if t.upper() in ("TRUE", "FALSE")),
                   None)
        parts = tokens[1:ddm] + tokens[ddm + 1:] if ddm is not None else tokens[1:]
        port.transceiver = " ".join(parts)[:60]


def _apply_traffic_counters(by_port: dict[str, PortState], output: str | None) -> None:
    """Has this port EVER passed traffic? Deliberately layout-independent: the
    classification only needs "are all counters on this row zero?", so no
    assumption is made about which column is packets-in vs octets-out (that
    layout varies by release and no capture pins it)."""
    for port, tokens in _slot_port_rows(output, by_port):
        counters = [int(t) for t in tokens[1:] if t.isdigit()]
        if counters:
            # OR across rows: the output has several sections (packets,
            # errors, ...) and one port appears in each - an all-zero error row
            # must not overwrite a non-zero traffic row
            port.has_traffic = bool(port.has_traffic) or any(c > 0 for c in counters)


# ids for ERS aggregations `show mlt` does not list: an LACP key with no MLT
# bound to it, and a single-port SMLT. Above any ERS MLT id (at most 64 on a
# 5900), so they never collide with a real one.
LACP_KEY_MLT_BASE = 1000
SLT_MLT_BASE = 2000


def _apply_ers_aggregation(audit: SwitchAudit) -> None:
    """The ERS aggregation the MLT table does not show, from the running-config.

    `show mlt` lists configured MLTs, but not which is the IST (recognised by
    its name alone so far), which ones are SMLT legs and under which SMLT id
    the two cores pair them, the single-port SMLTs, or the ports LACP bundles.
    Without them a server dual-homed to an ERS IST pair was planned as two
    unrelated links, and an LACP bundle as loose ports. DOC-DERIVED syntax
    (ers_config.ErsModel); a real config replaces the guesswork (B1).
    """
    if audit.platform is not Platform.ERS or not audit.running_config:
        return
    try:
        model = ers_config.parse_ers_config(audit.running_config)
    except Exception as exc:                      # never lose a run to a config
        audit.warnings.append(f"running-config: aggregation not read ({exc})")
        return
    by_id = {m.mlt_id: m for m in audit.mlts}
    _apply_ers_ist(audit, model, by_id)
    for mlt_id, smlt_id in model.smlt.items():
        if mlt_id in by_id:
            by_id[mlt_id].smlt_id = smlt_id
    _apply_ers_lacp(audit, model, by_id)
    for port, slt_id in sorted(model.slt.items()):
        audit.mlts.append(MltState(SLT_MLT_BASE + slt_id, name=f"SLT {slt_id}",
                                   admin="Enabled", members=[port], smlt_id=slt_id,
                                   origin=f"single-port SMLT {slt_id} (running-config)"))
    # the config was read: an aggregation none of whose ports runs LACP is
    # known not to - 'LACP unknown' would send someone to check every one
    for mlt in audit.mlts:
        if mlt.lacp is None:
            mlt.lacp = any(model.lacp.get(p, ers_config.ErsLacp()).aggregation
                           for p in mlt.members)


def _apply_ers_ist(audit: SwitchAudit, model: ers_config.ErsModel,
                   by_id: dict[int, MltState]) -> None:
    if model.ist_mlt is None:
        return
    if model.ist_mlt in by_id:
        by_id[model.ist_mlt].is_ist = True
    if audit.ist is None:
        audit.ist = IstState(peer_ip=model.ist_peer, vlan=model.ist_vlan, enabled=True,
                             raw="from the running-config")
    elif not audit.ist.peer_ip:
        audit.ist.peer_ip = model.ist_peer


def _apply_ers_lacp(audit: SwitchAudit, model: ers_config.ErsModel,
                    by_id: dict[int, MltState]) -> None:
    """Ports with LACP aggregation on, grouped by key: into the MLT the key is
    bound to (`lacp key 20 mlt-id 2`), or into an LACP-only bundle."""
    keys: dict[int, list[str]] = {}
    for port, lacp in model.lacp.items():
        if lacp.aggregation and lacp.key is not None and lacp.mode != "off":
            keys.setdefault(lacp.key, []).append(port)
    for key, ports in sorted(keys.items()):
        bound = model.lacp_key_mlt.get(key)
        mlt_id = bound if bound is not None else LACP_KEY_MLT_BASE + key
        mlt = by_id.get(mlt_id)
        if mlt is None:
            mlt = MltState(mlt_id, name=f"lacp key {key}", admin="Enabled",
                           smlt_id=model.smlt.get(mlt_id),
                           origin=(f"LACP key {key} -> MLT {mlt_id} (running-config)"
                                   if bound is not None else
                                   f"LACP key {key}, no MLT bound (running-config)"))
            audit.mlts.append(mlt)
            by_id[mlt_id] = mlt
        mlt.members = sorted(set(mlt.members) | set(ports), key=port_sort_key)
        mlt.lacp = True


def _enrich(audit: SwitchAudit, runner: CommandSource, cfg: Config,
            pull_macs: bool = False) -> None:
    """LLDP neighbor names, uplink flags and MLT member-up counts."""
    _apply_ers_aggregation(audit)
    neighbors = _read_lldp(audit, runner)
    have_port_state = bool(audit.ports)
    port_oper = {}
    for port in audit.ports:
        n = neighbors.get(port.port)
        if n is not None:
            port.lldp_neighbor = n.sysname
            port.lldp_neighbor_ip = n.ip
            port.lldp_sys_descr = n.sys_descr
        port_oper[port.port] = bool(port.oper_up)

    for mlt in audit.mlts:
        # Only a real port-state read gives a real up-count. With none, leave
        # members_up = None (unknown) instead of counting every member as down.
        mlt.members_up = (
            sum(1 for m in mlt.members if port_oper.get(m, False))
            if have_port_state else None)
    # `is_uplink` and `infra_reason` are functions of config.yaml, not of the
    # device, so they are derived by usage.py - the same code that re-derives
    # them after `snapshot.load`. A wrong `core_switch_patterns` is then fixed
    # by editing the config and re-running, not by SSHing every switch again.
    reclassify([audit], cfg)

    _enrich_migration_fields(audit, runner, pull_macs=pull_macs,
                             mac_cap=cfg.mac_cap)
    _warn_ist_and_mlts(audit)



def _read_lldp(audit: SwitchAudit, runner: CommandSource) -> dict[str, LldpNeighbor]:
    # Platform-native command first; the other form only as fallback. VOSS has
    # the compact one-line-per-neighbor summary (preferred - stays small on
    # fully-cabled 48-port boxes); BOSS/ERS only knows the block form and
    # answers 'Invalid input' to 'summary'. absent_ok keeps the fallback dance
    # out of the report - only the aggregate warning below matters.
    if audit.platform is Platform.VOSS:
        lldp_sources = (
            ("show lldp neighbor summary", parse_lldp_neighbors_summary),
            ("show lldp neighbor", parse_lldp_neighbors),
        )
    else:
        lldp_sources = (
            ("show lldp neighbor", parse_lldp_neighbors),
            ("show lldp neighbor summary", parse_lldp_neighbors_summary),
        )
    neighbors: dict[str, LldpNeighbor] = {}
    for command, parser in lldp_sources:
        out = _run(audit, runner, command, required=False, absent_ok=True)
        if out:
            neighbors = parser(out)
            if neighbors:
                break
    if not neighbors:
        audit.warnings.append(
            "no LLDP neighbor data - uplink detection disabled for this switch")
    return neighbors


def _warn_ist_and_mlts(audit: SwitchAudit) -> None:
    if audit.ist is not None and audit.ist.session_up is False:
        audit.warnings.append(
            f"IST/vIST session is DOWN (peer {audit.ist.peer_ip or 'unknown'})")
    for mlt in audit.mlts:
        label = f"MLT {mlt.mlt_id} ({mlt.name or 'unnamed'})"
        if not mlt.members:
            # An MLT with no members is USUALLY config residue - an id somebody
            # freed by moving its ports and never deleted - and saying it does
            # not need recreating is right for those. It is wrong for the ones
            # that still have a SERVICE bound, and the production VSP-7520 has
            # one: MLT 410 'z823', `lacp enable`, no member port, and
            # `untagged-traffic mlt 410` binding I-SID 2500695 in the
            # running-config. That is a cable that is out or a port that moved,
            # not residue, and the engineer who reads "does not need to be
            # recreated" and moves on loses the service. Nothing here can tell
            # which it is, so where there is a service bound this says what is
            # on it and leaves the decision where it belongs.
            carried = sorted({b.isid for b in mlt.bindings if b.isid} | set(mlt.isids))
            if carried:
                audit.warnings.append(
                    f"{label}: DEAD MLT - no member ports left, but it still "
                    f"carries I-SID(s) {', '.join(str(i) for i in carried)}: a "
                    f"configured service with no cable on it, not config "
                    f"residue. Decide whether it is recreated on the new switch")
            else:
                audit.warnings.append(
                    f"{label}: DEAD MLT - no member ports left and no service "
                    f"bound; does not need to be recreated on the new switch")
        elif mlt.members_up is None:
            # No usable port state. Fall back to the data-path table: NONE means
            # the MLT is genuinely down; LOCAL/REMOTE means it is forwarding.
            # Never emit a bogus '0/N up' here.
            if mlt.in_datapath is False:
                audit.warnings.append(
                    f"{label}: not programmed in the data path - member ports "
                    f"{','.join(mlt.members)} appear DOWN (per-port state "
                    f"unavailable; inferred from 'show mlt')")
        elif mlt.members_up < mlt.members_total:
            audit.warnings.append(
                f"{label}: only {mlt.members_up}/{mlt.members_total} member ports up")
