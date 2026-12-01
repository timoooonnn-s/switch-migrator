"""Before pasting: does the generated config fit the switch it is meant for?

`--check-config` answers "did the paste take?" afterwards. This answers the
question before it, from the new switch as it is now - its port table, MLTs,
I-SID endpoints and running-config - so a wrong target is found at the desk,
not halfway through a paste on the night:

    ERROR  a port the file configures does not exist on this switch (another
           model, or the wrong switch), runs IS-IS (a fabric uplink), or an
           MLT id the file creates already exists with other members.
    WARN   a port the file configures is already up with a neighbour, or
           already carries an I-SID; an MLT id exists with the same members.
    NOTE   an I-SID the file creates already exists here (it is extended,
           which is fine - said so the reader is not surprised).

Auto-sense (on every port of a factory-default Fabric Engine): the generated
file turns it off port by port, which is expected and not reported. A port
auto-sense has already made a fabric link (STATE mentions NNI) is an ERROR; one
where it found something else (STATE other than DOWN) is a WARN.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from switch_migrator.config_check import statements
from switch_migrator.models import SwitchAudit
from switch_migrator.parsers.common import expand_port_list, port_sort_key

ERROR = "ERROR"
WARN = "WARN"
NOTE = "NOTE"

_GIGE = re.compile(r"^interface gigabitethernet (\S+)$")
_MLT_CONTEXT = re.compile(r"^interface mlt (\d+)$")
_MLT_MEMBER = re.compile(r"^mlt (\d+) member (\S+)$")
_ISID_CONTEXT = re.compile(r"^i-sid (\d+)\b")


@dataclass
class Finding:
    switch: str
    where: str
    level: str
    what: str


@dataclass
class PreflightResult:
    switch: str
    findings: list[Finding] = field(default_factory=list)
    problem: str = ""

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == ERROR]


def _ports_in(generated: dict[str, set[str]]) -> set[str]:
    out = set()
    for context in generated:
        m = _GIGE.match(context)
        if m:
            out.add(m.group(1))
    return out


def _mlts_in(generated: dict[str, set[str]]) -> dict[int, set[str]]:
    """{MLT id: members} the file creates (members from 'mlt N member')."""
    out: dict[int, set[str]] = {}
    for context in generated:
        m = _MLT_CONTEXT.match(context)
        if m:
            out.setdefault(int(m.group(1)), set())
    for statement in generated.get("", set()):
        m = _MLT_MEMBER.match(statement)
        if m:
            out.setdefault(int(m.group(1)), set()).update(expand_port_list(m.group(2)))
    return out


def check(switch: str, generated_text: str, audit: SwitchAudit | None) -> PreflightResult:
    result = PreflightResult(switch)
    if audit is None or not audit.reachable:
        result.problem = "the switch could not be read - nothing can be checked"
        return result
    if not audit.ports:
        result.problem = "no port table was read from the switch"
        return result
    generated = statements(generated_text)
    running = statements(audit.running_config) if audit.running_config else {}
    found = [*_port_findings(generated, running, audit),
             *_mlt_findings(generated, audit),
             *_member_findings(generated, audit),
             *_lacp_findings(generated, running),
             *_smlt_sys_id_findings(generated, running, audit),
             *_isid_findings(generated, running, audit)]
    result.findings = [Finding(switch, where, level, what) for where, level, what in found]
    return result


# (where, level, what)
_Found = tuple[str, str, str]


def _port_findings(generated: dict[str, set[str]], running: dict[str, set[str]],
                   audit: SwitchAudit) -> list[_Found]:
    ports = {p.port: p for p in audit.ports}
    isids_on_port: dict[str, set[int]] = {}
    for row in audit.port_isid_rows:
        isids_on_port.setdefault(row["port"], set()).add(row["isid"])
    out: list[_Found] = []
    for port in sorted(_ports_in(generated), key=port_sort_key):
        state = ports.get(port)
        if state is None:
            out.append((port, ERROR, "does not exist on this switch - another model, "
                                     "or the wrong switch?"))
            continue
        if "isis enable" in running.get(f"interface gigabitethernet {port}", set()):
            out.append((port, ERROR, "runs IS-IS: a fabric uplink, not an access port"))
        sensed = audit.auto_sense.get(port, "")
        if "nni" in sensed.lower():
            out.append((port, ERROR, f"auto-sense made it a fabric link (state "
                                     f"{sensed}) - an uplink, not an access port"))
        elif sensed and sensed.upper() != "DOWN":
            out.append((port, WARN, f"auto-sense is handling a device here (state "
                                    f"{sensed}) - the file turns auto-sense off"))
        neighbor = state.lldp_neighbor or state.lldp_neighbor_ip
        if state.oper_up and neighbor:
            out.append((port, WARN, f"already up, neighbour {neighbor} - something "
                                    f"is plugged in"))
        if isids_on_port.get(port):
            out.append((port, WARN, "already carries I-SID(s) "
                        + ", ".join(map(str, sorted(isids_on_port[port])))))
    return out


def _mlt_findings(generated: dict[str, set[str]], audit: SwitchAudit) -> list[_Found]:
    def listed(ports: set[str]) -> str:
        return ",".join(sorted(ports, key=port_sort_key)) or "none"

    existing = {m.mlt_id: set(m.members) for m in audit.mlts}
    out: list[_Found] = []
    for mlt_id, members in sorted(_mlts_in(generated).items()):
        if mlt_id not in existing:
            continue
        if members and existing[mlt_id] != members:
            out.append((f"MLT {mlt_id}", ERROR,
                        f"exists with members {listed(existing[mlt_id])} - the file "
                        f"gives it {listed(members)}"))
        else:
            out.append((f"MLT {mlt_id}", WARN, "exists already with the same members "
                                               "- pasted before?"))
    return out


def _member_findings(generated: dict[str, set[str]], audit: SwitchAudit) -> list[_Found]:
    """A port the file configures that already belongs to another MLT - on a
    switch fresh from ZTP that is auto-sense's own fabric MLT (512 in the lab),
    and turning auto-sense off on it cut the fabric (9.4 lab, round 3)."""
    ours = set(_mlts_in(generated))
    out: list[_Found] = []
    for mlt in audit.mlts:
        if mlt.mlt_id in ours:
            continue
        for port in sorted(set(mlt.members) & _ports_in(generated), key=port_sort_key):
            out.append((port, ERROR, f"is a member of MLT {mlt.mlt_id}"
                        + (f" ({mlt.name})" if mlt.name else "")
                        + " - an auto-sense fabric link on a new switch; not an "
                          "access port"))
    return out


def _lacp_findings(generated: dict[str, set[str]],
                   running: dict[str, set[str]]) -> list[_Found]:
    """LACP needs `lacp enable` in global config; a factory-default 9.4 box
    does not have it, and without it no port runs LACP (lab). A generated file
    sets it itself; a hand-written one may not."""
    uses_lacp = any(s.startswith("lacp enable key") for c, block in generated.items()
                    if _MLT_CONTEXT.match(c) for s in block)
    if not uses_lacp or not running or "lacp enable" in running.get("", set()) \
            or "lacp enable" in generated.get("", set()):
        return []
    return [("LACP", ERROR, "the file has LACP MLTs but LACP is off globally on this "
                            "switch ('lacp enable' in global config) - no port will "
                            "run LACP")]


def _has_lacp_smlt(generated: dict[str, set[str]]) -> bool:
    """Does this file create an SMLT that runs LACP?"""
    return any({"smlt"} <= block and any(s.startswith("lacp enable key") for s in block)
               for context, block in generated.items() if _MLT_CONTEXT.match(context))


def smlt_sys_id(running: dict[str, set[str]]) -> str | None:
    """The `lacp smlt-sys-id` of a switch's global config, if it has one."""
    return next((s for s in running.get("", set())
                 if s.startswith("lacp smlt-sys-id")), None)


def _smlt_sys_id_findings(generated: dict[str, set[str]], running: dict[str, set[str]],
                          audit: SwitchAudit) -> list[_Found]:
    """An LACP SMLT needs `lacp smlt-sys-id`, and the same one on both peers.

    ZTP sets it (C4.1, answered 2026-11-30), so the generated file deliberately
    does not: it names it under "NEEDS GLOBAL CONFIG THIS FILE CANNOT SET" and
    this check is what makes that safe. A 9.4 switch warns about it on every
    `smlt` command, which is a warning in a paste log nobody reads at 02:00;
    this says it in prep, before the paste, with the switch named.
    """
    if not _has_lacp_smlt(generated):
        return []
    if not audit.running_config:
        return [("LACP SMLT", NOTE, "this file creates an LACP SMLT, whose "
                                    "'lacp smlt-sys-id' ZTP sets - not checked here "
                                    "because no running-config was read (--extract-config)")]
    if smlt_sys_id(running) is None:
        return [("LACP SMLT", ERROR, "this file creates an LACP SMLT but the switch has "
                                     "no 'lacp smlt-sys-id' in global config - ZTP sets "
                                     "it, so this pair is not finished")]
    return []


def check_pair(results: list[PreflightResult], audits: list[SwitchAudit]) -> None:
    """Add what can only be seen across the switches of one run.

    `lacp smlt-sys-id` has to be the SAME on both peers of a vIST pair, which
    no per-switch check can see. Every switch in this run that creates an LACP
    SMLT is compared against the others; a run that reads only one peer cannot
    answer it and says nothing rather than guessing.
    """
    by_name = {a.name: a for a in audits}
    seen: dict[str, str] = {}
    for result in results:
        audit = by_name.get(result.switch)
        if audit is None or not audit.running_config:
            continue
        found = smlt_sys_id(statements(audit.running_config))
        if found is not None:
            seen[result.switch] = found
    if len(set(seen.values())) < MIN_DISAGREEMENT:
        return
    named = ", ".join(f"{name} has '{value}'" for name, value in sorted(seen.items()))
    for result in results:
        if result.switch in seen:
            result.findings.append(Finding(
                result.switch, "LACP SMLT", ERROR,
                f"the peers of this run do not share one 'lacp smlt-sys-id' "
                f"({named}) - an LACP SMLT needs the same id on both sides, and "
                f"a 9.4 switch only warns about it"))


MIN_DISAGREEMENT = 2


def _isid_findings(generated: dict[str, set[str]], running: dict[str, set[str]],
                   audit: SwitchAudit) -> list[_Found]:
    known = {row["isid"] for row in audit.port_isid_rows}
    known |= {int(m.group(1)) for c in running if (m := _ISID_CONTEXT.match(c))}
    return [(f"I-SID {m.group(1)}", NOTE, "exists on this switch already - the file "
                                          "extends it")
            for context in sorted(generated)
            if (m := _ISID_CONTEXT.match(context)) and int(m.group(1)) in known]
