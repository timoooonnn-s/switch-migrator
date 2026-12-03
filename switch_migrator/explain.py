"""Show every line this tool can put on a new switch, and where to change it.

    switch-migrator explain-config

Why this exists, and why it is not a template file. The engineer's question is
a fair one: *what exactly will this tool paste on my switch, and how do I
change it?* Today that answer is spread over `new_switch_config.py`, which is
600 lines, because the lines are not a flat document - they are decided. One
access port's block depends on whether the port was tagged, untagged or both,
whether its aggregation runs LACP, whether the old port was admin-down, whether
it had a name worth keeping, whether its VLAN's I-SID resolved, and which of
two ordered phases each line has to land in.

Moving that into a Jinja2 template would move those decisions into Jinja -
where `ruff` and `mypy --strict` cannot see them, this project runs both with no
ignore list, and a mistake surfaces at render time on a migration night. And
the same statements are read back by `config_check` and `preflight`; today the
emitter and the checker are coupled in one language, and a template would
couple them by convention.

So the answer to "show me the lines in one place" is this verb instead, and the
reason it is better than a file is that it cannot drift: it builds one
switch of every shape the generator handles and runs the REAL generator over
it. What it prints is what the generator emits, today, from this code.

The parts that genuinely vary from site to site are already outside the code,
in `config.yaml`, and the legend below names each one.
"""

from __future__ import annotations

from switch_migrator.config import (
    DEFAULT_MLT_MEMBER_LINES,
    DEFAULT_PORT_LINES,
    Config,
    PlanSettings,
    SshSettings,
)
from switch_migrator.models import (
    BOTH,
    TAGGED,
    UNTAGGED,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
    VlanInfo,
)
from switch_migrator.new_switch_config import render_all
from switch_migrator.plan import Layout, make_plan

# the VLANs of the example: one tagged service, one untagged, one on a LAG
VOICE, DATA, SRV, ODD = 735, 695, 2200, 100
_LAYOUT = Layout(ports=28, uplinks=4)
_NEW = ["leaf-a", "leaf-b"]

# what each line of config.yaml reaches
WHERE_TO_CHANGE = (
    ("plan.port_lines", "the closing hygiene set of every access port",
     ", ".join(DEFAULT_PORT_LINES)),
    ("plan.mlt_member_lines", "the same set on a port that joins an MLT",
     ", ".join(DEFAULT_MLT_MEMBER_LINES)),
    ("plan.auto_sense_off", "prepend 'no auto-sense enable' to every port",
     "off: no production capture has that line"),
    ("plan.mlt_name", "how a new MLT is named ({slot}, {port}, {id})",
     PlanSettings().mlt_name),
    ("isid_conventions.offsets", "the VLAN -> I-SID rule for a new service",
     "prefix x 10000 + VLAN"),
    ("isid_conventions.explicit", "an I-SID the convention does not produce",
     "VLAN: I-SID"),
    ("excluded_vlans / excluded_vlan_names", "VLANs that never reach a new port",
     "1, and whatever the estate reserves"),
    ("downstream_switch_patterns", "which neighbours are switches, not devices",
     "flagged, not treated differently"),
)


def _example() -> SwitchAudit:
    """One old switch carrying every shape the generator has a branch for."""
    def port(at: str, bindings: list[VlanBinding], **kw: object) -> PortState:
        return PortState(port=at, oper_up=True, usage="IN USE",
                         bindings=bindings, **kw)  # type: ignore[arg-type]

    def binding(vlan: int, isid: int | None, tagging: str, note: str = "") -> VlanBinding:
        return VlanBinding(vlan=vlan, isid=isid, tagging=tagging, isid_note=note)

    lag = [binding(SRV, 2502200, TAGGED)]
    ports = [
        # tagged and untagged on one port, with a name worth keeping
        port("1/1", [binding(VOICE, 2510735, TAGGED), binding(DATA, 2500695, UNTAGGED)],
             name="desk-12"),
        # a VLAN whose I-SID the fabric did not resolve: needs a decision
        port("1/2", [binding(ODD, None, UNTAGGED, "unresolved")]),
        # tagging unknown - the old switch did not say
        port("1/3", [binding(DATA, 2500695, "")]),
        # an LACP aggregation, one leg per old unit -> an SMLT on the new pair
        port("1/4", lag, mlt_id=1, lacp=True),
        port("2/4", lag, mlt_id=1, lacp=True),
        # admin-down, and both-tagged
        port("1/5", [binding(DATA, 2500695, BOTH)], admin_up=False),
        # a downstream switch: planned the same, flagged (R6)
        port("1/6", [binding(DATA, 2500695, UNTAGGED)], lldp_neighbor="acc-sw-3",
             lldp_sys_descr="Ethernet Routing Switch 5952GTS",
             downstream="neighbour says it is network gear"),
    ]
    return SwitchAudit(
        "old-stack", "old-stack", Platform.ERS, reachable=True, ports=ports,
        mlts=[MltState(1, "srv-lag", members=["1/4", "2/4"], lacp=True, bindings=lag)],
        vlans=[VlanInfo(ODD, "Users Floor 1"), VlanInfo(DATA, "servers")])


def _config() -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=[],
                  isid_offsets=[2500000, 2510000], isid_explicit={},
                  excluded_vlans={1}, ssh=SshSettings())


def explain() -> str:
    """The generated config for the example, with the legend around it."""
    audit = _example()
    plan = make_plan([audit], _NEW, _LAYOUT)
    configs = {c.switch: c for c in render_all([audit], plan, _config())}
    out = [
        "Every line this tool can put on a new switch",
        "=" * 44,
        "",
        "This is not a sample: it is the REAL generator, run over one old switch",
        "built to carry every shape it has a branch for - a port with a tagged and",
        "an untagged service, a VLAN whose I-SID did not resolve, a port whose",
        "tagging the old switch never said, an LACP aggregation with one leg per",
        "old unit, an admin-down port, and a downstream switch. What you see below",
        "is what the code emits today.",
        "",
        "Nothing here is pasted by this tool. It writes the file; a person pastes it.",
        "",
        "What varies from site to site is in config.yaml, not in the code:",
        "",
    ]
    width = max(len(key) for key, _, _ in WHERE_TO_CHANGE)
    for key, what, now in WHERE_TO_CHANGE:
        out.append(f"  {key:<{width}}  {what}")
        out.append(f"  {'':<{width}}  now: {now}")
    out += [
        "",
        "Everything else is the flex-UNI model itself (`flex-uni enable`,",
        "`default-vlan-id 0`, `i-sid <n> elan`, `c-vid`/`untagged-traffic`, the",
        "order of the two port phases) or is decided per port from what the old",
        "switch said. Those live in new_switch_config.py, and they are in Python",
        "rather than in a template because `ruff` and `mypy --strict` read Python",
        "and because config_check.py parses the same statements back.",
        "",
    ]
    for name in _NEW:
        config = configs.get(name)
        if config is None:
            continue
        out += ["", "#" * 74, f"# {name}", "#" * 74, "", config.text]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    print(explain())
    return 0
