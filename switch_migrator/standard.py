"""The estate's naming and numbering conventions - the company standard.

Copied from the `port-preparer` experiment (council decision D4, revised: copy, do
not depend). Two sources of truth disagree on purpose:

* the RULES are what new objects must follow - the `*_for_new_*` functions;
* the estate is older than its rules, so existing objects that break them are
  LEGACY, not wrong - the `classify_*` / `is_legacy_*` functions.

Confusing the two is how a tool ends up calling 300 switches broken.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

# a convention I-SID: three prefix digits, four VLAN digits
ISID_DIGITS = 7
# a slot/port id
SLOT_PORT_PARTS = 2
# 4xx encodes the port in two digits
MAX_MLT_PORT = 99


class ConventionError(ValueError):
    """The value cannot be expressed under the estate's conventions."""


class Environment(StrEnum):
    PROD = "prod"
    NONPROD = "nonprod"
    SPECIAL = "special"
    INFRA = "infra"          # vIST, B-VLANs: reserved, never generated


# --- I-SID numbering -----------------------------------------------------------
#
# `<prefix><VLAN zero-padded to 4>`. The prefix encodes the environment. Within an
# environment the two variants are equivalent ("the engineer's mood"); new
# services get the lower one.

ISID_PREFIX_CANONICAL: dict[Environment, int] = {
    Environment.PROD: 250,
    Environment.NONPROD: 270,
    Environment.SPECIAL: 299,
}
ISID_PREFIX_ACCEPTED: dict[int, Environment] = {
    250: Environment.PROD, 251: Environment.PROD,
    270: Environment.NONPROD, 271: Environment.NONPROD,
    299: Environment.SPECIAL,
}
# infrastructure I-SIDs (1531100 on the vIST VLAN) follow their own scheme and
# are never generated
KNOWN_INFRA_PREFIXES: set[int] = {153}

MIN_VLAN_ID = 2
MAX_VLAN_ID = 4084
# VLAN 31 is the inter-switch trunk VLAN, estate-wide: never allocated, never touched
RESERVED_VLAN_IDS: set[int] = {1, 31}


def isid_for_new_service(vlan_id: int, environment: Environment) -> int:
    """The I-SID a NEW service on `vlan_id` gets: 695 in prod -> 2500695."""
    if environment not in ISID_PREFIX_CANONICAL:
        raise ConventionError(f"no I-SID prefix for environment {environment.value!r}; "
                              f"infrastructure I-SIDs are never generated")
    if not MIN_VLAN_ID <= vlan_id <= MAX_VLAN_ID:
        raise ConventionError(f"VLAN {vlan_id} is outside {MIN_VLAN_ID}-{MAX_VLAN_ID}")
    if vlan_id in RESERVED_VLAN_IDS:
        raise ConventionError(f"VLAN {vlan_id} is reserved estate-wide")
    return int(f"{ISID_PREFIX_CANONICAL[environment]}{vlan_id:04d}")


@dataclass(frozen=True)
class IsidClassification:
    isid: int
    prefix: int
    environment: Environment | None
    vlan_id: int | None
    canonical: bool
    note: str = ""


def classify_isid(isid: int) -> IsidClassification:
    """Take an existing I-SID apart. Unknown shapes are described, not rejected."""
    text = str(isid)
    if len(text) != ISID_DIGITS:
        return IsidClassification(isid, 0, None, None, False,
                                  f"not 7 digits, cannot decompose ({text})")
    prefix, tail = int(text[:3]), int(text[3:])
    if prefix in KNOWN_INFRA_PREFIXES:
        return IsidClassification(isid, prefix, Environment.INFRA, None, False,
                                  "infrastructure prefix; follows its own scheme")
    environment = ISID_PREFIX_ACCEPTED.get(prefix)
    if environment is None:
        return IsidClassification(isid, prefix, None, tail, False,
                                  f"unrecognised prefix {prefix}")
    canonical = prefix == ISID_PREFIX_CANONICAL[environment]
    note = "" if canonical else (f"legacy variant of the {environment.value} prefix "
                                 f"(canonical is {ISID_PREFIX_CANONICAL[environment]})")
    return IsidClassification(isid, prefix, environment, tail, canonical, note)


def isid_matches_vlan(isid: int, vlan_id: int) -> bool:
    """True if `isid` encodes `vlan_id` under any accepted prefix."""
    decoded = classify_isid(isid)
    return decoded.vlan_id == vlan_id and decoded.environment in ISID_PREFIX_CANONICAL


# --- MLT numbering and naming --------------------------------------------------
#
# NEW MLTs are 4xx, where xx is the number of the FIRST member port: a LAG on
# 1/10 (and 1/11) is MLT 410. The LACP key is the MLT id. Ids outside the block
# predate the rule and are legacy.

MLT_NEW_BASE = 400
MLT_ID_MAX = 512
# The default MLT name, as observed in production: f110 = server LAG on 1/10,
# f101 = server LAG on 1/1. Changed with `plan.mlt_name` in config.yaml.
#
# The PORT IS ZERO-PADDED TO TWO DIGITS. It was not until 2026-12-03, and the
# only test of this function used port 1/10 - the one width where padding makes
# no difference - so ports 1/1 to 1/9 were named `f11`..`f19` for as long as the
# rule existed, against a production standard of `f101`..`f109`. A name is not
# cosmetic here: it is how an engineer finds the LAG a server hangs off.
DEFAULT_MLT_NAME = "f{slot}{port:02d}"


def _slot_port(port_id: str) -> tuple[int, int]:
    parts = port_id.strip().split("/")
    if len(parts) != SLOT_PORT_PARTS:
        raise ConventionError(
            f"the 4xx MLT rule is only defined for slot/port ids; {port_id!r} "
            f"needs an explicit MLT id")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        raise ConventionError(f"cannot read slot/port out of {port_id!r}") from None


def mlt_id_for_new_lag(first_port: str) -> int:
    """MLT id for a NEW LAG whose first member is `first_port`: 1/10 -> 410."""
    _, port = _slot_port(first_port)
    if not 1 <= port <= MAX_MLT_PORT:
        raise ConventionError(f"the 4xx rule only encodes ports 1-99; port {port} "
                              f"needs an explicit MLT id")
    return MLT_NEW_BASE + port


def mlt_name_for_new_lag(first_port: str, template: str = DEFAULT_MLT_NAME) -> str:
    """The NEW LAG's name from the template. Fields: {slot}, {port}, {id}."""
    slot, port = _slot_port(first_port)
    try:
        return template.format(slot=slot, port=port, id=mlt_id_for_new_lag(first_port))
    except (KeyError, IndexError, ValueError) as exc:
        raise ConventionError(f"MLT name template {template!r} is not usable: {exc}") from None


def is_legacy_mlt_id(mlt_id: int) -> bool:
    """An id outside the 4xx block: it predates the rule."""
    return not (MLT_NEW_BASE < mlt_id <= MLT_NEW_BASE + 99)


def lacp_key_for(mlt_id: int) -> int:
    """The LACP key is the MLT id (production: `mlt 197` / `lacp enable key 197`)."""
    return mlt_id


# --- the hygiene lines every new UNI port carries -------------------------------
#
# Read off a finished production switch on 2026-12-03 (capture C6: one access
# port and one MLT member port, verbatim), which is what answers R21. Both sets
# are `plan.port_lines` / `plan.mlt_member_lines` in config.yaml, because this
# is the part of a port that the estate may change without the tool changing.
#
# Two captures of the estate DISAGREE and the newer one wins (the user's call,
# 2026-12-03, "per case honestly but take the newer output as current
# standard"):
#
#   * the production DvR leaf (VSP-7400, 9.1.2, Nov 2025) has
#     `spanning-tree bpduguard enable` + `spanning-tree mstp edge-port true` on
#     every access port and NO `slpp-guard` anywhere;
#   * C6, read a year later, has `slpp-guard enable` +
#     `spanning-tree bpduguard enable` +
#     `no spanning-tree mstp force-port-state enable`, and no `edge-port true`.
#
# So `edge-port true` is gone. R21 suspected it of being a stored no-op on a
# Switched UNI port (Spanning Tree is disabled there), and the current standard
# simply does not set it. `bpduguard` joins the set, which is what R21 asked:
# it is the mechanism that works with STP off, and the leaf has it on all 48
# ports, configured or not.
#
# The MLT member set is the same three lines with `timeout 0` on the two guards.
# The asymmetry is the estate's and is deliberate ("it isn't that deep", the
# user, 2026-12-03), so it is carried as observed rather than normalised.
DEFAULT_PORT_LINES: tuple[str, ...] = (
    "slpp-guard enable",
    "spanning-tree bpduguard enable",
    "no spanning-tree mstp force-port-state enable",
)
DEFAULT_MLT_MEMBER_LINES: tuple[str, ...] = (
    "slpp-guard enable timeout 0",
    "spanning-tree bpduguard enable timeout 0",
    "no spanning-tree mstp force-port-state enable",
)


# --- commands the CLI stops to confirm -----------------------------------------
#
# Not a naming rule: device behaviour, and the one piece of it a generated file
# cannot ignore. These files are PASTED, and a command that asks a question
# consumes the next line of the paste as its answer:
#
#     node-a:1(config-if)#no spanning-tree mstp force-port-state enable
#
#     Disabling CIST would also disable all other MST instances.
#     Are you sure you want to continue (y/n) ? no shutdown
#
# (`tests/fixtures/voss_94_lab3/round5_transcript.md:184,883,959`, our own lab.)
# Two things then go wrong at once and neither is reported: the command is
# cancelled, because `no shutdown` is not `y`, AND the `no shutdown` never
# runs. The switch's running-config afterwards is missing both lines, and
# `--check-config` reports two MISSING statements with no hint that one line
# ate the other.
#
# So every generated block answers the question itself. `port_lines` is config
# somebody types into config.yaml, so this is applied to whatever they put
# there, not to a fixed list of our own.
#
# The error is asymmetric, which is why these patterns match generously: a `y`
# the switch did not ask for is answered with '% Invalid input detected' and
# costs a line of noise, while a missing `y` silently eats the next line of
# configuration. When in doubt, answer.
CONFIRMATION = "y"

_CONFIRMS: tuple[re.Pattern[str], ...] = (
    # `no spanning-tree mstp force-port-state enable`, its `msti <n>` variant
    # (round1_transcript.md:623) and the abbreviations the CLI accepts
    # (`no spann mstp force ena`, round5_transcript.md:205) - every word may be
    # cut short, so this matches on prefixes rather than the full spelling.
    # `no spanning-tree bpduguard enable` does NOT prompt (round4b:1312).
    re.compile(r"^no\s+spann\S*\s+(?:\S+\s+)*?forc\S*(?:\s|$)", re.IGNORECASE),
)
# Commands regarding IS-IS also prompt, and nothing here emits one: this file's
# generators write ports, MLTs and I-SID services only, and IS-IS/NNI config is
# ZTP's. If that ever changes, the pattern belongs above and not in the caller.


def asks_to_confirm(line: str) -> bool:
    """True when the CLI answers this line with a (y/n) question."""
    return any(pattern.match(line.strip()) for pattern in _CONFIRMS)


def is_confirmation(line: str) -> bool:
    """True for a bare answer to such a question. Not configuration: a reader
    comparing a generated file against a running-config has to skip it, or
    every port block reports a MISSING statement called 'y'."""
    return line.strip().lower() in {CONFIRMATION, "yes", "n", "no"}


def with_confirmations(lines: Iterable[str]) -> list[str]:
    """`lines`, each followed by `y` where the CLI stops to ask."""
    out: list[str] = []
    for line in lines:
        out.append(line)
        if asks_to_confirm(line):
            out.append(CONFIRMATION)
    return out
