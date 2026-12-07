"""Did the paste take? The generated config against the switch's own
(config_check.py)."""

import shutil
from pathlib import Path

from captures import capture_set
from switch_migrator import cli
from switch_migrator import config_check as C

FIXTURES = Path(__file__).parent / "fixtures"

GENERATED = """\
# NEW SWITCH CONFIG - leaf-a - GENERATED
mlt 197 enable name "srv-lag"

interface mlt 197
smlt
lacp enable key 197
flex-uni enable
exit

interface GigabitEthernet 1/4
encapsulation dot1q
exit

interface GigabitEthernet 1/4
default-vlan-id 0
flex-uni enable
no shutdown
slpp-guard enable timeout 0
spanning-tree mstp edge-port true
exit

i-sid 2500695 elan
c-vid 695 port 1/4
untagged-traffic port 1/4
exit

# [REVIEW] VLAN 100: I-SID undecided
# i-sid <ISID> elan
# c-vid 100 port 1/4
# exit
"""


def _running() -> str:
    return (FIXTURES / "voss" / "show_running_config.txt").read_text()


def test_a_complete_paste_has_nothing_missing() -> None:
    """The real 8.10 running-config holds every statement of this file - in
    two PHASE blocks for the port, and around plenty of other sections."""
    result = C.check("leaf-a", GENERATED, _running())
    assert result.missing == []
    assert result.present == result.expected > 0


def test_a_rejected_line_is_missing() -> None:
    generated = GENERATED.replace("c-vid 695 port 1/4", "c-vid 695 port 1/4\nc-vid 100 port 1/4")
    result = C.check("leaf-a", generated, _running())
    assert [(f.context, f.statement) for f in result.missing] == [
        ("i-sid 2500695 elan", "c-vid 100 port 1/4")]


def test_a_port_list_and_a_range_are_the_same_ports() -> None:
    """The switch prints 1/18-1/20 where the file said 1/18,1/19,1/20."""
    generated = "i-sid 10 elan\nuntagged-traffic port 1/18,1/19,1/20\nexit\n"
    running = "i-sid 10 elan\nuntagged-traffic port 1/18-1/20\nexit\n"
    assert C.check("x", generated, running).missing == []
    ranged = "interface GigabitEthernet 1/5-1/6\nflex-uni enable\nexit\n"
    single = ("interface GigabitEthernet 1/5\nflex-uni enable\nexit\n"
              "interface GigabitEthernet 1/6\nflex-uni enable\nexit\n")
    assert C.check("x", single, ranged).missing == []


def test_commented_out_review_blocks_are_not_expected() -> None:
    statements = C.statements(GENERATED)
    assert not any("100" in s for block in statements.values() for s in block)


def test_extras_in_a_configured_context_are_noted_not_failed() -> None:
    running = ("interface GigabitEthernet 1/4\nflex-uni enable\nlacp enable\n"
               "exit\n")
    result = C.check("x", "interface GigabitEthernet 1/4\nflex-uni enable\nexit\n",
                     running)
    assert result.missing == []
    assert [f.statement for f in result.extra] == ["lacp enable"]


def test_no_running_config_cannot_be_checked() -> None:
    assert C.check("x", GENERATED, "").problem


def test_the_check_reads_only_the_switches_the_files_name(tmp_path: Path, capsys) -> None:
    """--check-config: no inventory, no fabric - the file names are the
    switches, and a missing statement fails the run."""
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-a")
    generated = tmp_path / "new"
    generated.mkdir()
    (generated / "leaf-a.cfg").write_text(
        GENERATED.replace("c-vid 695 port 1/4", "c-vid 695 port 1/4\nc-vid 100 port 1/4"))
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n")
    code = cli.main(["-c", str(config), "--check-config", str(generated), "--offline",
                     str(raw), "--no-excel", "-o", str(tmp_path / "out")])
    out = capsys.readouterr()
    assert code == 1
    assert "MISSING" in out.err
    assert "c-vid 100 port 1/4" in out.err


def test_a_real_paste_is_checked_line_for_line() -> None:
    """The 9.4 lab paste of the first generated config, against the switch's
    running-config afterwards: MISSING is exactly the seven lines the paste log
    shows refused - and nothing the switch simply does not print (the admin-down
    port's `shutdown`) is reported."""
    lab = capture_set("voss_94_lab3")
    result = C.check("lab-a", (lab / "paste_test_lab_a_v1.cfg").read_text(),
                     (lab / "after_paste_show_running_config.txt").read_text())
    assert sorted((f.context, f.statement) for f in result.missing) == [
        ("(global)", "mlt 401 member 1/1"),
        ("(global)", "mlt 402 member 1/2"),
        ("i-sid 2500695 elan", "untagged-traffic port 1/18"),
        ("i-sid 2500695 elan", "untagged-traffic port 1/19"),
        ("i-sid 2500695 elan", "untagged-traffic port 1/20"),
        ("interface mlt 401", "encapsulation dot1q"),
        ("interface mlt 402", "encapsulation dot1q"),
    ]
    refused = (lab / "paste_log_lab_a.txt").read_text().count("Error:") \
        + (lab / "paste_log_lab_a.txt").read_text().count("% Invalid input")
    assert refused == len({(f.context, f.statement.rsplit(" ", 1)[0])
                           for f in result.missing})


def test_the_answer_to_a_prompt_is_not_a_missing_statement():
    """The generated file answers the (y/n) question that `no spanning-tree
    mstp force-port-state enable` asks. A switch never prints `y` back, so
    counting it would report one MISSING 'y' per port block - noise that would
    bury the refused lines this check exists to find."""
    generated = C.statements(
        "interface GigabitEthernet 1/1\n"
        "flex-uni enable\n"
        "no spanning-tree mstp force-port-state enable\n"
        "y\n"
        "exit\n")
    assert generated["interface gigabitethernet 1/1"] == {
        "flex-uni enable", "no spanning-tree mstp force-port-state enable"}


# --- the global level: a hand-made change nobody could see (idea I2) -----------
#
# Before 2026-12-05 a statement at the global level was neither MISSING (the
# file never asked for it) nor EXTRA (the global level was not compared), so a
# platform VLAN created during a window was invisible to every later run.

_WITH_A_PLATFORM_VLAN = (
    'vlan create 40 name "servers" type port-mstprstp 0\n'
    "vlan members 40 1/4 portmember\n"
    "vlan i-sid 40 20040\n"
    'vlan create 4051 name "bvlan-1" type spbm-bvlan\n'
    "vlan members remove 1 1/1-1/26 portmember\n"
    "interface GigabitEthernet 1/4\n"
    "flex-uni enable\n"
    "exit\n")
_FILE = "interface GigabitEthernet 1/4\nflex-uni enable\nexit\n"
# the site's own `excluded_vlans`: VLAN 1, the IST VLAN, the B-VLANs
_EXCLUDED = frozenset({1, 31, *range(4048, 4060)})


def test_a_platform_vlan_the_file_never_asked_for_is_reported() -> None:
    """R9 settled that a DC leaf is flex-UNI I-SID throughout, which is what
    makes this a deviation rather than a shape to expect."""
    result = C.check("leaf-a", _FILE, _WITH_A_PLATFORM_VLAN, ignore_vlans=_EXCLUDED)

    assert result.missing == []
    assert [f.statement for f in result.extra] == [
        'vlan create 40 name "servers" type port-mstprstp 0',
        "vlan i-sid 40 20040",
        "vlan members 40 1/4 portmember",
    ]
    assert {f.context for f in result.extra} == {C.GLOBAL}


def test_the_vlans_the_site_excludes_are_not_somebody_s_hand() -> None:
    """The B-VLANs and the IST VLAN are ZTP's and the fabric's. Reported, they
    would be three notes on every switch on every run - and a note that always
    fires is one the reader learns to skip."""
    with_only_vlan_1 = C.check("leaf-a", _FILE, _WITH_A_PLATFORM_VLAN,
                               ignore_vlans={1})
    assert [f.statement for f in with_only_vlan_1.extra if "4051" in f.statement]

    result = C.check("leaf-a", _FILE, _WITH_A_PLATFORM_VLAN, ignore_vlans=_EXCLUDED)
    assert [f.statement for f in result.extra if "4051" in f.statement] == []
    assert [f.statement for f in result.extra if f.statement.startswith(
        "vlan members remove 1")] == []
    assert len(result.extra) == 3


def test_the_rest_of_the_global_level_is_still_exempt() -> None:
    """It holds the whole switch - every default it prints, everything ZTP set,
    the uplinks, the fabric. Comparing all of it would bury the findings."""
    running = ("boot config flags ftpd\n"
               "cli timeout 65535\n"
               "snmp-server location \"rack 12\"\n"
               "mlt 1 enable name \"vist\"\n"
               "spbm 1\n") + _FILE
    result = C.check("leaf-a", _FILE, running)

    assert result.extra == []


def test_a_watched_statement_the_file_does_ask_for_is_not_extra() -> None:
    generated = 'vlan create 40 name "servers" type port-mstprstp 0\n' + _FILE
    result = C.check("leaf-a", generated, _WITH_A_PLATFORM_VLAN, ignore_vlans={1})

    assert 'vlan create 40 name "servers" type port-mstprstp 0' not in [
        f.statement for f in result.extra]
    assert result.missing == []


def test_the_vlan_a_watched_statement_is_about_is_read_past_add_and_remove() -> None:
    assert C.vlan_of('vlan create 40 name "servers" type port-mstprstp 0') == 40
    assert C.vlan_of("vlan members add 695 1/18 portmember") == 695
    assert C.vlan_of("vlan members remove 1 1/1-1/26 portmember") == 1
    assert C.vlan_of("vlan i-sid 40 20040") == 40
    # a form with no VLAN in it at all is reported rather than silently dropped
    assert C.vlan_of("vlan igmp unknown-mcast-no-flood enable") is None


def test_a_file_with_no_global_statement_of_its_own_is_still_checked() -> None:
    """The port-only shape: `--generate-mlt` writes files like it, and the
    global comparison used to live inside the loop over the file's contexts."""
    result = C.check("leaf-a", _FILE, _WITH_A_PLATFORM_VLAN, ignore_vlans=_EXCLUDED)

    assert len(result.extra) == 3


def test_the_lab_switch_s_own_platform_vlan_is_found() -> None:
    """The real thing: the 9.4 lab node carried `vlan create 40` with a member
    port and an I-SID, and the generated file for it knows nothing about it."""
    lab = capture_set("voss_94_lab3")
    result = C.check("fe-01", (lab / "paste_test_lab_a_v2.cfg").read_text(),
                     (lab / "fe-01_show_running_config.txt").read_text(),
                     ignore_vlans=_EXCLUDED)

    assert sorted(f.statement for f in result.extra if f.context == C.GLOBAL) == [
        'vlan create 40 name "servers" type port-mstprstp 0',
        "vlan i-sid 40 20040",
        "vlan members 40 1/4 portmember",
    ]


def test_the_run_passes_the_site_s_excluded_vlans_to_the_global_check(
        tmp_path: Path, capsys) -> None:
    """The wiring, end to end. The capture carries ZTP's two B-VLANs and
    `vlan members remove 1`; with the site's own `excluded_vlans` they are
    silent, and a platform VLAN beside them is not."""
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-a")
    running = raw / "leaf-a" / "show_running_config.txt"
    running.write_text(running.read_text() +
                       '\nvlan create 40 name "servers" type port-mstprstp 0\n')
    generated = tmp_path / "new"
    generated.mkdir()
    (generated / "leaf-a.cfg").write_text(GENERATED)
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n"
                      "excluded_vlans: [1, 31, 4051, 4052]\n")

    cli.main(["-c", str(config), "--check-config", str(generated), "--offline",
              str(raw), "--no-excel", "-o", str(tmp_path / "out")])

    err = capsys.readouterr().err
    assert 'NOT IN THE FILE (global): vlan create 40 name "servers"' in err
    assert "BVLAN-1" not in err
