"""Parsers for ERS / BOSS CLI output (4x00/5x00 stackables).

Same philosophy as the VOSS parsers: anchor on stable tokens, not columns.
"""

from __future__ import annotations

import re

from switch_migrator.models import IstState, MltState, PortState, VlanInfo
from switch_migrator.parsers.common import (
    PORT_RE,
    expand_port_list,
    is_port_list,
    is_vlan_id,
    name_says_ist,
)

MIN_MLT_FIELDS = 6
# STATUS sits at this index when the NAME column is empty (see parse_mlt)
STATUS_WITHOUT_NAME = 4

_VLAN_TYPES = ("Port", "Protocol", "Protocol-based", "MAC", "MACSA", "SPBM-BVLAN",
               "Spbm-bvlan", "Private", "IDS", "RSPAN")


def parse_ports(output: str) -> list[PortState]:
    """`show interfaces`

    Data lines: <port> [<trunk>] Enable|Disable Up|Down Up|Down ...
    ADMIN is the Enable/Disable token, OPER is the first Up/Down after it.
    """
    ports: list[PortState] = []
    for line in output.splitlines():
        tokens = line.split()
        if not tokens or not PORT_RE.match(tokens[0]):
            continue
        admin_idx = next((i for i, t in enumerate(tokens)
                          if t.lower() in ("enable", "disable")), None)
        if admin_idx is None:
            continue
        oper = next((t for t in tokens[admin_idx + 1:] if t.lower() in ("up", "down")), None)
        if oper is None:
            continue
        ports.append(PortState(
            port=tokens[0],
            admin_up=tokens[admin_idx].lower() == "enable",
            oper_up=oper.lower() == "up",
        ))
    return ports


def parse_vlans(output: str) -> list[VlanInfo]:
    """`show vlan`

    Header line: <id> <name (may contain spaces)> <type> ... - the type keyword
    anchors the end of the name column. Many BOSS/ERS releases print an
    indented 'Port Members: <list>' continuation line under each VLAN (real
    5900 output); when present it is attached to the VLAN above. 'NONE' means
    no ports.
    """
    vlans: list[VlanInfo] = []
    type_re = re.compile(
        r"^\s*(\d{1,4})\s+(.*?)\s+(" + "|".join(re.escape(t) for t in _VLAN_TYPES) + r")\b",
        re.IGNORECASE,
    )
    # Fallback for a VLAN TYPE this build has never heard of: a release that
    # adds one would otherwise drop the whole row, and a VLAN missing from the
    # report is far worse than one whose name is a word too long. Anchored on
    # the columns after the name instead of on the type vocabulary -
    # '<id> <name...> <type> <protocol> <PID 0x....>' - so the type may be
    # anything as long as the row still has the shape of a VLAN row.
    pid_re = re.compile(r"^\s*(\d{1,4})\s+(.+?)\s+(\S+)\s+(\S+)\s+0x[0-9a-fA-F]{4}\b")
    member_re = re.compile(r"Port\s+Members?\s*:\s*(.+?)\s*$", re.IGNORECASE)
    current: VlanInfo | None = None
    raw = ""       # member list still being accumulated across wrapped lines
    for line in output.splitlines():
        m = type_re.match(line) or pid_re.match(line)
        if m:
            raw = ""
            vlan_id = int(m.group(1))
            if not is_vlan_id(vlan_id):
                current = None
                continue
            current = VlanInfo(vlan_id=vlan_id, name=m.group(2).strip())
            vlans.append(current)
            continue
        pm = member_re.search(line)
        if pm and current is not None:
            raw = pm.group(1).strip()
            current.members = [] if raw.upper() == "NONE" else expand_port_list(raw)
            if not raw.endswith(","):
                raw = ""
            continue
        # a long 'Port Members:' list wraps onto unlabelled continuation lines,
        # broken after a comma - keep absorbing them while one is still open,
        # or the VLAN keeps only the ports named before the break
        if raw and current is not None:
            cont = line.strip()
            if not is_port_list(cont):
                raw = ""
                continue
            raw += cont
            current.members = expand_port_list(raw)
            if not raw.endswith(","):
                raw = ""
    return vlans


def parse_mlt(output: str) -> list[MltState]:
    """`show mlt`

    Column layouts seen on real gear:
      classic: <id> <name> <members|NONE> <bpdu> <mode> <status> <type>
      59xx:    <id> <name> <members|NONE> <bpdu> <mode> <status> [<type>] <key>
    The 59xx LACP variant appends a KEY column and leaves TYPE empty on
    unconfigured slots, so nothing is at a fixed position from the right.
    Rows are anchored instead on the Enabled/Disabled STATUS token (searched
    from the right) with members exactly three tokens before it.

    Unconfigured trunk slots - Disabled with no members, and the 59xx prints
    all 64 of them ('Trunk #7   NONE ... Disabled') - are dropped entirely:
    there is nothing to migrate and they must not be reported as dead MLTs.
    An ENABLED trunk without members is kept (genuinely dead leftover).
    """
    mlts: list[MltState] = []
    for line in output.splitlines():
        tokens = line.split()
        if len(tokens) < MIN_MLT_FIELDS or not tokens[0].isdigit():
            continue
        status_idx = next((i for i in range(len(tokens) - 1, 0, -1)
                           if tokens[i].lower() in ("enabled", "disabled")), None)
        # With a NAME present there are four columns between the id and STATUS
        # (<name> <members> <bpdu> <mode>), putting STATUS at index 5 or later.
        # A release that leaves NAME empty shifts everything one left, and
        # requiring 5 dropped those rows entirely - a configured MLT vanishing
        # from the report. Index 4 is accepted, but only when the token three
        # back is UNAMBIGUOUSLY a port list: with an empty name it is the
        # members column, while on a normal row it would be a NAME, and a
        # digit-shaped name ('Trunk 7' named '7') must never be read as a
        # member. 'NONE' or a list carrying a separator can only be members;
        # a bare number could be either, so it is still refused.
        if status_idx is None or status_idx < STATUS_WITHOUT_NAME:
            continue
        members_tok = tokens[status_idx - 3]
        if members_tok.upper() != "NONE" and not re.match(r"^[\d/,\-]+$", members_tok):
            continue
        if status_idx == STATUS_WITHOUT_NAME and members_tok.upper() != "NONE" \
                and not re.search(r"[/,\-]", members_tok):
            continue
        status = tokens[status_idx]
        members = expand_port_list(members_tok)
        if not members and status.lower() == "disabled":
            continue  # unconfigured slot, not a dead MLT
        name = " ".join(tokens[1:status_idx - 3])
        after = tokens[status_idx + 1:]
        mlt_type = after[0] if after and after[0].upper() != "NONE" \
            and not after[0].isdigit() else ""
        mlts.append(MltState(
            mlt_id=int(tokens[0]),
            name=name,
            mlt_type=mlt_type,
            admin=status,
            members=members,
            is_ist=name_says_ist(name),
        ))
    return mlts


def parse_ist(output: str) -> IstState | None:
    """`show ist` - key/value style output, wording differs per BOSS release."""
    ist = IstState(raw=output.strip()[:500])
    found = False
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = re.sub(r"[^a-z]", "", key.lower())
        value = value.strip()
        if key.endswith(("enable", "enabled")):
            ist.enabled = value.lower() in ("true", "enabled", "enable", "yes")
            found = True
        elif "peerip" in key or key == "peer":
            ist.peer_ip = value
            found = True
        elif "vlan" in key and value.split():
            first = value.split()[0]
            if first.isdigit():
                ist.vlan = int(first)
                found = True
        elif "status" in key:
            ist.session_up = value.lower() in ("up", "true", "established")
            found = True
    return ist if found else None


# `show interfaces gbic-info`: one block per port that has a module, label then
# value ('Port Number 47', 'GBIC Type 1000BaseSX', 'Vendor Part # AFBR-...').
# DOC-DERIVED: the labels are from an Avaya KB example (ES 470, 3.6.5), not from
# a capture of ours - request B3 in docs/CAPTURE-REQUESTS.md. The value may or
# may not follow a ':'.
_GBIC_PORT = re.compile(r"^\s*(?:unit/)?port(?:\s+number)?\s*:?\s*(\d+(?:/\d+)?)\s*$", re.I)
# A STACK prints 'Unit 1' on a line of its own and then a BARE port number under
# it - 'Port  Number     52' - so the same number appears once per unit. Read
# without the unit, both 10G uplinks of a two-unit stack collapsed onto the key
# '52', which matches no port of a stack (its ports are '1/52', '2/52'): one
# module was lost, the other landed nowhere, and - because nothing matched - the
# collector then called EVERY port of the box fixed copper, printing 'RJ45' on
# the cabling sheet for two fibre uplinks. Real capture, ERS 5952GTS 7.9.4.
_GBIC_UNIT = re.compile(r"^\s*unit\s*:?\s*(\d+)\s*$", re.I)
# The label's own spacing is the switch's, not ours: the real output pads it into
# columns ('GBIC   Type      10GB-SR'), and a label pattern with single spaces
# matched none of it - so the TYPE was dropped from every module and a
# 'No GBIC present' line would have read as a module nobody could name.
_GBIC_FIELD = re.compile(r"^\s*(gbic\s+type|sfp\s+type|vendor\s+name"
                         r"|vendor\s+part\s*(?:#|no\.?|number)?)"
                         r"\s*:?\s+(\S.*?)\s*$", re.I)
# a GBIC Type that says nothing is plugged in
_NO_MODULE = re.compile(r"\b(none|not present|no gbic|no sfp|empty|absent)\b", re.I)


def parse_gbic_info(output: str) -> dict[str, str | None]:
    """{port: module} for every port the output lists, keyed the way the rest of
    the tool keys a port ('1/52' on a stack, '52' on a standalone box) - the module as
    'type vendor part', '' when the type says nothing is plugged in, None
    when none of the port's lines could be read (unknown, never 'none').
    A type the switch calls 'Unsupported' (an optic it has no name for) is
    still a module: its vendor and part number name it."""
    blocks: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    unit = ""
    for line in output.splitlines():
        stack = _GBIC_UNIT.match(line)
        if stack:
            unit, current = stack.group(1), None
            continue
        head = _GBIC_PORT.match(line)
        if head:
            port = head.group(1)
            if unit and "/" not in port:
                port = f"{unit}/{port}"
            current = blocks.setdefault(port, {})
            continue
        field = _GBIC_FIELD.match(line)
        if field and current is not None:
            key = field.group(1).lower().split()[0:2]
            current.setdefault(" ".join(key), field.group(2))
    out: dict[str, str | None] = {}
    for port, info in blocks.items():
        if not info:
            out[port] = None
            continue
        kind = info.get("gbic type") or info.get("sfp type") or ""
        if _NO_MODULE.search(kind):
            out[port] = ""
            continue
        if kind.lower() == "unsupported":
            kind = ""
        out[port] = " ".join(v for v in (kind, info.get("vendor name", ""),
                                         info.get("vendor part", "")) if v)[:60]
    return out
