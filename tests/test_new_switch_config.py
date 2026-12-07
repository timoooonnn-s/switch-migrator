"""The config per new switch, rendered from the plan (new_switch_config.py)."""

import re
import shutil
from pathlib import Path

from switch_migrator import cli
from switch_migrator.config import Config, PlanSettings, SshSettings
from switch_migrator.config_check import statements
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

DATA, VOICE, SRV = 695, 735, 2200


def _b(vlan, isid, tagging, note=""):
    return VlanBinding(vlan=vlan, isid=isid, tagging=tagging, isid_note=note)


def _stack() -> SwitchAudit:
    def port(p, bindings, **kw):
        return PortState(port=p, oper_up=True, usage="IN USE", bindings=bindings, **kw)
    lag = [_b(SRV, 2502200, TAGGED)]
    ports = [
        # a desk: voice tagged, data untagged
        port("1/1", [_b(VOICE, 2510735, TAGGED), _b(DATA, 2500695, UNTAGGED)],
             name="desk-12"),
        port("1/2", [_b(100, None, UNTAGGED, "unresolved")]),      # needs a decision
        port("1/3", [_b(31, 1531100, TAGGED), _b(DATA, 2500695, UNTAGGED)]),
        port("1/4", [_b(DATA, 2500695, "")]),                       # tagging unknown
        port("1/5", lag, mlt_id=1, lacp=True), port("2/5", lag, mlt_id=1, lacp=True),
        port("1/6", [_b(DATA, 2500695, BOTH)], admin_up=False),
    ]
    mlts = [MltState(1, "srv-lag", members=["1/5", "2/5"], lacp=True, bindings=lag)]
    vlans = [VlanInfo(100, "Users Floor 1"), VlanInfo(DATA, "E010035016000_21")]
    return SwitchAudit("ers-1", "ers-1", Platform.ERS, reachable=True, ports=ports,
                       mlts=mlts, vlans=vlans)


def _cfg(**kw) -> Config:
    """A Config for the tests. Keyword arguments that name a `plan:` setting
    (`auto_sense_off`, `port_lines`, `mlt_member_lines`, `mlt_name`) are routed
    into PlanSettings, the rest into Config itself."""
    plan_keys = {"auto_sense_off", "port_lines", "mlt_member_lines", "mlt_name"}
    plan = PlanSettings(**{k: kw.pop(k) for k in list(kw) if k in plan_keys})
    return Config([], [], [2500000, 2510000], kw.pop("explicit", {}), {1},
                  ssh=SshSettings(), plan=plan, **kw)


def _configs(cfg=None):
    audit = _stack()
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    return {c.switch: c for c in render_all([audit], plan, cfg or _cfg())}, plan


def _block(text: str, head: str) -> str:
    """The lines of one config block, from `head` to its `exit`."""
    start = text.index(head + "\n")
    return text[start:text.index("\nexit", start)]


def _on(block: str, line_start: str, port: str) -> bool:
    """Is `port` in the comma list of the block's line starting `line_start`?"""
    return any(line.startswith(line_start) and port in line[len(line_start):].split(",")
               for line in block.splitlines())


def test_a_desk_port_gets_its_services_on_the_new_port():
    configs, plan = _configs()
    new = plan.move_for("ers-1", "1/1")
    text = configs[new.new_switch].text
    assert _on(_block(text, "i-sid 2510735 elan"), f"c-vid {VOICE} port ", new.new_port)
    assert _on(_block(text, "i-sid 2500695 elan"), "untagged-traffic port ", new.new_port)
    # one block per port, in the production order (capture C6). The standard
    # names no ports on a normal switch, so there is no `name` line; and the
    # `y` answers the question `no spanning-tree ... force-port-state` asks,
    # which without it would eat the `exit` that follows.
    port = _block(text, f"interface GigabitEthernet {new.new_port}")
    assert port.splitlines()[1:] == ["encapsulation dot1q",
                                     "untagged-frames-discard",
                                     "default-vlan-id 0",
                                     "flex-uni enable", "no shutdown",
                                     "slpp-guard enable",
                                     "spanning-tree bpduguard enable",
                                     "no spanning-tree mstp force-port-state enable",
                                     "y"]


def test_only_a_management_switch_names_its_ports():
    configs, plan = _configs(_cfg(management_switches=["leaf-*"]))
    new = plan.move_for("ers-1", "1/1")
    port = _block(configs[new.new_switch].text,
                  f"interface GigabitEthernet {new.new_port}")
    assert 'name "desk-12"' in port.splitlines()
    plain, _ = _configs(_cfg(management_switches=["mgmt-*"]))
    assert 'name "desk-12"' not in plain[new.new_switch].text


def test_a_new_mlt_is_named_by_the_standard_not_by_the_old_name():
    configs, plan = _configs()
    lag = plan.move_for("ers-1", "1/5")
    text = configs[lag.new_switch].text
    assert f'name "{lag.new_mlt_name}"' in text
    assert "srv-lag" not in text.split("# ", 1)[0]


def test_an_smlt_gets_the_same_4xx_on_both_peers_with_its_lacp_and_service():
    configs, _ = _configs()
    for switch in ("leaf-a", "leaf-b"):
        text = configs[switch].text
        assert 'mlt 401 enable name "f101"' in text
        # LACP: members join from the port side - a 9.4 switch accepted that
        assert "mlt 401 member" not in text
        # The member port, in full, as the production paste writes it. This
        # block had four lines until 2026-12-03 - the LACP ones - so a member
        # port arrived without `no flex-uni enable` (the ZTP baseline, which
        # has to go before the port can join an MLT), without
        # `default-vlan-id 0` and without either guard.
        assert ("interface GigabitEthernet 1/1\n"
                "no flex-uni enable\n"
                "encapsulation dot1q\n"
                "untagged-frames-discard\n"
                "default-vlan-id 0\n"
                "no shutdown\n"
                "lacp key 401 aggregation enable timeout-time short\n"
                "lacp enable\n"
                "slpp-guard enable timeout 0\n"
                "spanning-tree bpduguard enable timeout 0\n"
                "no spanning-tree mstp force-port-state enable\n"
                "y\n"
                "exit") in text
        lacp_section = text.index("# LACP CONFIGURATION")
        assert text.index("lacp key 401") < lacp_section < text.index("# I-SID CONFIGURATION")
        assert "#\nlacp enable\n" in text[lacp_section:]
        assert "NEEDS GLOBAL CONFIG THIS FILE CANNOT SET" in text
        assert "lacp smlt-sys-id" in text
        block = _block(text, "interface mlt 401")
        assert block.splitlines()[1:4] == ["smlt", "lacp enable key 401", "flex-uni enable"]
        assert "encapsulation" not in block          # invalid input inside interface mlt
        assert "mlt 401 encapsulation dot1q" in text  # the form the switch prints
        assert "c-vid 2200 mlt 401" in _block(text, "i-sid 2502200 elan")
        assert configs[switch].unverified == []
        assert "# UNVERIFIED" not in text


def test_untagged_traffic_on_an_mlt_is_emitted_and_no_longer_marked():
    """`untagged-traffic mlt <id>` was the last [UNVERIFIED] line: the spelling
    was never in doubt (a 9.4 switch accepted and stored the tagged
    counterpart), the PASTE was. Capture C6 is that paste, from production, so
    the marker is gone and nothing in this file is marked any more."""
    audit = _stack()
    # the server LAG, untagged instead of tagged
    untagged = [_b(SRV, 2502200, UNTAGGED)]
    audit.mlts[0].bindings = untagged
    for port in audit.ports:
        if port.mlt_id == 1:
            port.bindings = untagged
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    configs = {c.switch: c for c in render_all([audit], plan, _cfg())}

    emitted = [c for c in configs.values() if "untagged-traffic mlt" in c.text]
    assert emitted, "the untagged server LAG has to reach its I-SID somehow"
    for config in emitted:
        assert config.unverified == []
        assert "# UNVERIFIED" not in config.text
        # an untagged member port must NOT discard untagged frames
        assert "untagged-frames-discard" not in _block(
            config.text, "interface GigabitEthernet 1/1")


def test_an_undecided_vlan_is_commented_out_and_asked_for():
    configs, plan = _configs()
    new = plan.move_for("ers-1", "1/2")
    result = configs[new.new_switch]
    assert [d.vlan_id for d in result.decisions] == [100]
    assert _on(result.text, "# untagged-traffic port ", new.new_port)
    assert "# [REVIEW] VLAN 100 (Users Floor 1)" in result.text


def test_your_decision_in_config_yaml_settles_it():
    configs, plan = _configs(_cfg(explicit={100: 2700100}))
    new = plan.move_for("ers-1", "1/2")
    result = configs[new.new_switch]
    assert result.decisions == []
    assert _on(_block(result.text, "i-sid 2700100 elan"), "untagged-traffic port ",
               new.new_port)


def test_reserved_vlans_and_unknown_tagging_are_said_not_guessed():
    configs, plan = _configs()
    text = configs[plan.move_for("ers-1", "1/3").new_switch].text
    assert "VLAN 31" in text
    assert "reserved estate-wide" in text
    assert "i-sid 1531100" not in text
    unknown = plan.move_for("ers-1", "1/4")
    problems = configs[unknown.new_switch].problems
    assert any("did not say whether VLAN 695" in p for p in problems)


def test_an_admin_down_old_port_stays_shut_and_says_so():
    configs, plan = _configs()
    new = plan.move_for("ers-1", "1/6")
    port = _block(configs[new.new_switch].text,
                  f"interface GigabitEthernet {new.new_port}")
    assert "shutdown" in port.splitlines()
    assert "was admin-down" in port


def test_nothing_ztp_owns_can_appear():
    configs, _ = _configs()
    forbidden = re.compile(r"^(snmp|ip domain|ip name-server|logging|syslog|ssh|"
                           r"router isis|spbm|boot|sys |radius|vlan create|"
                           r"virtual-ist|isis)", re.IGNORECASE)
    for result in configs.values():
        for line in result.text.splitlines():
            if line.strip() and not line.startswith("#"):
                assert not forbidden.match(line), line


def test_one_untagged_service_per_port():
    audit = _stack()
    audit.ports[0].bindings.append(_b(SRV, 2502200, UNTAGGED))
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    problems = [p for c in render_all([audit], plan, _cfg()) for p in c.problems]
    assert any("untagged traffic would land in I-SID" in p for p in problems)


def test_plan_writes_one_config_per_new_switch(tmp_path):


    raw = tmp_path / "raw"
    shutil.copytree(Path(__file__).parent / "fixtures" / "ers", raw / "old-ers")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n"
                      "isid_conventions: {offsets: [2500000, 2510000]}\n"
                      "plan: {ports: 28, uplinks: 4, port_lines: ['no spanning-tree mstp']}\n")
    out = tmp_path / "out"
    cli.main(["-c", str(config), "-s", "old-ers:ers", "--no-fabric", "--offline",
              str(raw), "--no-excel", "--plan", "--new-switch", "leaf-a,leaf-b",
              "-o", str(out)])
    new = out / "config" / "new"
    assert sorted(p.name for p in new.glob("*.cfg")) == ["leaf-a.cfg", "leaf-b.cfg"]
    assert "no spanning-tree mstp" in (new / "leaf-a.cfg").read_text()   # port_lines
    assert list(new.glob("*.isid-decisions.txt"))      # no fabric: every VLAN asks


def test_an_isid_outside_the_convention_is_used_but_flagged():
    """VLAN ids are local and the fabric is not: an attachment that does not
    follow the convention may be another site's service on the same VLAN id.
    It is still the best evidence, so it is used - and said loudly."""
    audit = _stack()
    odd = 9990695
    for port in audit.ports:
        for b in port.bindings:
            if b.vlan == DATA:
                b.isid = odd
    plan = make_plan([audit], ["leaf-a", "leaf-b"], Layout(ports=28, uplinks=4))
    configs = {c.switch: c for c in render_all([audit], plan, _cfg())}
    text = "".join(c.text for c in configs.values())
    problems = [p for c in configs.values() for p in c.problems]

    assert f"i-sid {odd} elan" in text
    assert "NOT the convention" in text
    assert any(f"I-SID {odd}" in p and "not a convention I-SID" in p for p in problems)
    # a convention I-SID raises nothing
    assert not any("I-SID 2510735" in p for p in problems)


def test_auto_sense_is_not_switched_off_unless_the_site_asks():
    """It was, on every port of every file, three lines per run of ports.

    The net guards a port left in auto-sense, which refuses to become an MLT
    member (9.4 lab: 'Manual configuration not allowed on Auto-Sense port') -
    but that was observed on a FACTORY-DEFAULT node, and neither production
    capture has a `no auto-sense enable` line anywhere, including a finished
    leaf on which 43 of 48 ports carry no port config at all. The data centre
    switches auto-sense off by hand after ZTP. Noise in a file somebody reads
    at 03:00 is what makes the lines that matter skippable, so it is opt-in.
    """
    configs, _ = _configs()
    assert all("auto-sense" not in c.text for c in configs.values())


def test_auto_sense_off_can_be_switched_back_on_per_site():
    configs, plan = _configs(_cfg(auto_sense_off=True))
    for switch, result in configs.items():
        before_mlts = result.text[:result.text.index("MLT CONFIGURATION")]
        blocks = statements(before_mlts)
        for move in (m for m in plan.moves if m.new_switch == switch):
            assert "no auto-sense enable" in \
                blocks[f"interface gigabitethernet {move.new_port}"]
        heads = [line for line in before_mlts.splitlines()
                 if line.startswith("interface GigabitEthernet")]
        assert len(heads) < len([m for m in plan.moves if m.new_switch == switch])


def test_tagged_and_native_in_one_isid_becomes_the_c_vid_and_a_problem():
    """9.4 refuses c-vid and untagged-traffic of one I-SID on one port - and
    refused the whole port list of that line, so the other ports lost their
    service too. One target per line, and only the c-vid."""
    configs, plan = _configs()
    new = plan.move_for("ers-1", "1/6")      # DATA tagged + PVID on the old port
    text = configs[new.new_switch].text
    block = _block(text, "i-sid 2500695 elan")
    assert f"c-vid 695 port {new.new_port}" in block
    assert f"untagged-traffic port {new.new_port}" not in block
    assert all("," not in line for line in block.splitlines()
               if line.startswith(("c-vid", "untagged-traffic")))
    assert any("tagged AND the native VLAN" in p
               for p in configs[new.new_switch].problems)


# commands a VOSS switch answers with a y/n question: the question eats the
# next pasted line and every line after it runs in the wrong mode (9.4 lab)
_ASKS_YES_NO = re.compile(r"^(no )?router isis enable$|^(boot|reset|sys shutdown|"
                          r"delete|copy|spbm \d+ nick-name)\b", re.IGNORECASE)


def test_no_generated_line_asks_a_question():
    configs, _ = _configs()
    for result in configs.values():
        for line in result.text.splitlines():
            assert not _ASKS_YES_NO.match(line.strip()), line


def test_without_a_convention_no_isid_breaks_it():
    """No offsets configured: there is no convention to deviate from, and
    flagging every I-SID buried the real problems."""
    configs, _ = _configs(Config([], [], [], {}, {1}, ssh=SshSettings()))
    problems = [p for c in configs.values() for p in c.problems]
    assert not any("not a convention I-SID" in p for p in problems)


def _smlt_source(name: str, mlt_id: int, vlan: int, isid: int) -> SwitchAudit:
    """One old vIST pair member whose SMLT carries exactly one VLAN."""
    lag = [VlanBinding(vlan=vlan, isid=isid, tagging=TAGGED)]
    ports = [PortState(port=p, oper_up=True, usage="IN USE", bindings=lag,
                       mlt_id=mlt_id, lacp=True) for p in ("1/1", "1/2")]
    return SwitchAudit(name, name, Platform.ERS, reachable=True, ports=ports,
                       mlts=[MltState(mlt_id, f"{name}-lag", members=["1/1", "1/2"],
                                      lacp=True, bindings=lag)])


def test_two_new_pairs_do_not_pool_each_others_services():
    """A service is pooled across the two peers of ONE SMLT and no further.

    An MLT id is unique on a switch, not in a window. D26 fills two new pairs
    evenly and dual-homed links start at port 1 on both, so the 4xx convention
    gives both pairs MLT 401 for two unrelated end devices. Pooled by id alone,
    each pair's 401 was handed the other pair's VLAN: a Switched-UNI endpoint
    for a service that pair never carried, plus a 'the old trunk was missing
    this VLAN' problem on all four switches.
    """
    audits = [_smlt_source("old-a", 5, 100, 2500100),
              _smlt_source("old-c", 7, 300, 2500300)]
    plan = make_plan(audits, ["leaf-a", "leaf-b", "leaf-c", "leaf-d"],
                     Layout(ports=8, uplinks=2))
    # the premise: both pairs really do end up with the same MLT id
    assert {m.new_mlt_id for m in plan.moves} == {401}
    by_switch = {c.switch: c for c in render_all(audits, plan, _cfg())}
    cvids = {name: sorted(line for line in c.text.splitlines()
                          if line.startswith("c-vid"))
             for name, c in by_switch.items()}
    assert cvids["leaf-a"] == cvids["leaf-b"] == ["c-vid 100 mlt 401"]
    assert cvids["leaf-c"] == cvids["leaf-d"] == ["c-vid 300 mlt 401"]
    assert not [p for c in by_switch.values() for p in c.problems], \
        "no VLAN had to be added: neither old trunk was missing anything"


def test_the_generated_config_says_it_is_not_anonymised():
    """The third file of D46's family, and the one that names most: the switch,
    every old switch, the SMLT peer, and per port the LLDP neighbour at the far
    end - a server's name, not a switch's. D45 taught the anonymiser all four
    shapes; this is the sentence that tells a person to run it."""
    configs, plan = _configs()
    text = configs[plan.move_for("ers-1", "1/1").new_switch].text

    assert "NOT ANONYMISED" in text
    assert "switch-migrator anonymize" in text
    # and it is true of this very file: the old switch is in it
    assert "ers-1" in text
