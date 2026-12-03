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
