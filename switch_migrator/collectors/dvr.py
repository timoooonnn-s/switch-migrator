"""Collect and merge the SPB fabric state from the DvR controllers.

Per DvR controller we read:
  * show dvr interfaces        - every DvR interface in the domain with its
                                 L2 I-SID <-> VLAN pair (domain-wide view; no
                                 keyword needed - `l3isid <id>` is only an
                                 optional filter)
  * show isis spbm i-sid all   - every I-SID known fabric-wide (config+discover)
  * show i-sid                 - local I-SIDs incl. c-vid endpoint attachments
  * show vlan i-sid            - local platform-VLAN <-> I-SID bindings

The merged result is the authoritative FabricState the legacy switches are
compared against.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from fabric_weft import (
    WeftError,
    parse_dvr_interfaces,
    parse_isids,
    parse_spbm_isids,
    parse_vlan_isids,
)

from switch_migrator.connection import CommandError, CommandSource
from switch_migrator.models import FabricState

log = logging.getLogger(__name__)


def collect_dvr(name: str, runner: CommandSource, fabric: FabricState) -> None:
    """Merge one DvR controller's view into `fabric`. Thread-unsafe by design:
    give each thread its own FabricState and combine via FabricState.merge().

    A controller only counts as an authoritative source (dvrs_ok) when the
    fabric-wide I-SID list was obtained - comparisons check I-SID *existence*
    against it, and a controller that only delivered its local attachments
    would produce false MISSING_ON_DVR verdicts.
    """
    fabric_wide_ok = False
    partial_ok = False
    for command, merge in _READS:
        try:
            merge(name, runner.run(command), fabric)
        except CommandError as exc:
            fabric.dvr_errors.append(f"{name}: {exc}")
            log.error("[%s] %s", name, exc)
            continue
        if command == FABRIC_WIDE_READ:
            fabric_wide_ok = True
        else:
            partial_ok = True

    if fabric_wide_ok:
        fabric.dvrs_ok.append(name)
    elif partial_ok:
        fabric.dvr_errors.append(
            f"{name}: fabric-wide I-SID list unavailable ('show isis spbm "
            f"i-sid all' failed) - this controller's data is partial and not "
            f"counted as an authoritative fabric source")


def _merge_dvr_interfaces(name: str, out: str, fabric: FabricState) -> None:
    """`show dvr interfaces` -> the fabric's own L2 I-SID <-> VLAN pairs.

    Read by **fabric-weft**, not by this repository's own parser any more. The
    table is the same shape for every Fabric Engine project, and verified
    identical on all 21 captures either tree has before the switch.

    What it buys beyond one parser instead of two: the local version returned a
    list and said nothing about the lines it could not read. A DvR interface
    this tool fails to read is an I-SID/VLAN pair the fabric HAS and the
    comparison does not know about - so the next run can decide a service needs
    creating when it already exists. That is now a named error on the
    controller rather than silence.

    **One row and the whole table are not the same loss, and must not read the
    same.** A skipped line that carries no text is the table itself: the header
    could not be located, or no table had those columns, so NOTHING was read.
    That happened in production on 2026-12-03 - a 9.1 Controller spells the
    gateway column `GW IPv4` and the library looked for `GW-IPV4` (its decision
    0027) - and all 61 interfaces were lost behind a single warning that began
    "a row could not be read" and quoted an empty string. The fabric-wide I-SID
    list was still read, so `dvrs_ok` was satisfied and the run continued with
    every VLAN attachment missing. Wording that understates the loss is how a
    blind comparison looks like a healthy one.
    """
    try:
        result = parse_dvr_interfaces(out)
    except WeftError as exc:
        fabric.dvr_errors.append(f"{name}: 'show dvr interfaces' could not be "
                                 f"read ({exc}) - this controller's I-SID/VLAN "
                                 f"pairs are missing from the comparison")
        return
    for row in result:
        rec = fabric.get_or_create(row.l2_isid)
        rec.seen_on.add(name)
        rec.sources.add("dvr")
        rec.cvids.add(row.vlan_id)
    for line in result.skipped:
        if line.line.strip():
            fabric.dvr_errors.append(
                f"{name}: a 'show dvr interfaces' row could not be read "
                f"({line.reason}) - if it is a DvR interface, its I-SID/VLAN "
                f"pair is missing from the comparison: {line.line.strip()!r}")
            continue
        fabric.dvr_errors.append(
            f"{name}: the WHOLE 'show dvr interfaces' table could not be read "
            f"({line.reason}) - not one row, the table. Every I-SID/VLAN pair "
            f"this controller knows is missing from the comparison, so VLANs "
            f"that ARE in the fabric will be reported as not attached. Do not "
            f"plan from this run")


def _merge_fabric_isids(name: str, out: str, fabric: FabricState) -> None:
    """`show isis spbm i-sid all` -> which I-SIDs the fabric advertises.

    Read by fabric-weft. HOST_NAME is the node ADVERTISING the service, and it
    is the one field here that has to be exact: a truncated switch name matches
    nothing in the comparison, so the I-SID reads as advertised by nobody. That
    is what it did until the library's SPBM table was opted into the
    column-overflow tolerance (its decision 0018, corrected 2026-11-30).

    The B-VLAN column is deliberately not read: it is the fabric's own
    transport VLAN, not a customer VLAN, and nothing here wants it.
    """
    try:
        result = parse_spbm_isids(out)
    except WeftError as exc:
        fabric.dvr_errors.append(
            f"{name}: 'show isis spbm i-sid all' could not be read: {exc}")
        return
    for announced in result:
        rec = fabric.get_or_create(announced.isid)
        rec.sources.add(announced.origin.lower())
        rec.seen_on.add(name)
        if announced.host_name:
            rec.hosts.add(announced.host_name)
    for line in result.skipped:
        fabric.dvr_errors.append(
            f"{name}: a 'show isis spbm i-sid all' row could not be read "
            f"({line.reason}) - if it is an advertised I-SID, the fabric "
            f"comparison does not know about it: {line.line.strip()!r}")


def _merge_local_isids(name: str, out: str, fabric: FabricState) -> None:
    """`show i-sid` on a controller -> the services configured on it, by
    fabric-weft.

    Only three things are kept of the library's record: the I-SID, the c-vids
    attached to it here, and its name. A c-vid is a c-vid wherever it was
    printed - a port binding, an MLT binding, or the VLANID column of a 9.x
    CVLAN I-SID - because what the comparison asks is "which customer VLAN
    reaches this service", not "through which interface".
    """
    try:
        result = parse_isids(out)
    except WeftError as exc:
        fabric.dvr_errors.append(f"{name}: 'show i-sid' could not be read: {exc}")
        return
    for row in result:
        rec = fabric.get_or_create(row.isid)
        rec.seen_on.add(name)
        rec.sources.add("local")
        rec.cvids.update(b.customer_vid for b in row.port_bindings
                         if b.customer_vid is not None)
        rec.cvids.update(b.customer_vid for b in row.mlt_bindings
                         if b.customer_vid is not None)
        if row.vlan_id is not None:
            rec.cvids.add(row.vlan_id)
        if row.name:
            rec.names.add(row.name)
    for line in result.skipped:
        fabric.dvr_errors.append(
            f"{name}: a 'show i-sid' row could not be read ({line.reason}) - "
            f"that service's c-vids and name are missing from the fabric "
            f"comparison: {line.line.strip()!r}")


def _merge_vlan_isids(name: str, out: str, fabric: FabricState) -> None:
    """`show vlan i-sid` on a controller -> which VLANs carry which I-SID."""
    try:
        result = parse_vlan_isids(out)
    except WeftError as exc:
        fabric.dvr_errors.append(f"{name}: 'show vlan i-sid' could not be read: {exc}")
        return
    for vlan in result:
        if vlan.isid is None:
            continue
        rec = fabric.get_or_create(vlan.isid)
        rec.seen_on.add(name)
        rec.cvids.add(vlan.vlan_id)
        # the I-SID's name, not the VLAN's: this read is keyed on the I-SID.
        # `VlanIsid.vlan_name` is the VLAN's own and only 9.x prints it, so
        # testing that here silently collected nothing on 8.x.
        if vlan.isid_name:
            rec.names.add(vlan.isid_name)
    for line in result.skipped:
        fabric.dvr_errors.append(
            f"{name}: a 'show vlan i-sid' row could not be read ({line.reason}) "
            f"- that VLAN's I-SID is missing from the comparison")


# the one read that makes a controller authoritative: every I-SID fabric-wide
FABRIC_WIDE_READ = "show isis spbm i-sid all"
# the reads in order, each merged into the fabric by its own function
_READS: tuple[tuple[str, Callable[[str, str, FabricState], None]], ...] = (
    ("show dvr interfaces", _merge_dvr_interfaces),
    (FABRIC_WIDE_READ, _merge_fabric_isids),
    ("show i-sid", _merge_local_isids),
    ("show vlan i-sid", _merge_vlan_isids),
)
