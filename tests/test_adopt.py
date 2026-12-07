"""`--check-config --adopt`: the divergence written out to be folded back.

The 2026-12-02 review proposed this as *"one file over a computation that is
already performed"* - no new decision. Measuring the EXTRA list against the lab
captures disproved that: it holds a UNI port's parameters, a platform VLAN, the
fabric's own IS-IS lines and link state, and folding the third kind into a UNI
port's config would put IS-IS on a server port. So most of these tests are
about the classification, because that is where the thinking went.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from rich.console import Console

from captures import capture_set
from switch_migrator import adopt, cli
from switch_migrator import config_check as C
from switch_migrator.workflow.outputs import write_adopted

FIXTURES = Path(__file__).parent / "fixtures"
# the site's own `excluded_vlans`: VLAN 1, the IST VLAN, the B-VLANs
EXCLUDED = frozenset({1, 31, *range(4048, 4060)})


def _cands(generated: str, running: str, switch: str = "leaf-a") -> list[adopt.Candidate]:
    result = C.check(switch, generated, running, ignore_vlans=EXCLUDED)
    return adopt.candidates(result, result.file_contexts)


def _verdicts(items: list[adopt.Candidate]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for item in items:
        out.setdefault(item.verdict, []).append(item.statement)
    return {k: sorted(v) for k, v in out.items()}


_FILE = ("interface GigabitEthernet 1/1\n"
         "flex-uni enable\n"
         "exit\n"
         "interface GigabitEthernet 1/2\n"
         "flex-uni enable\n"
         "exit\n")


# --- the classification, which is the decision --------------------------------

def test_the_fabric_s_own_lines_are_never_adopted() -> None:
    """A UNI port does not run IS-IS: `--preflight` reports one that does as an
    ERROR, because it is an uplink or auto-sense has made it one. Folding these
    into a UNI port's config is the one outcome this file must not have."""
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\nisis\nisis enable\n"
               "isis spbm 1\nauto-sense enable\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\nexit\n")

    refused = _verdicts(_cands(_FILE, running)).get(adopt.REFUSED, [])

    assert refused == ["auto-sense enable", "isis", "isis enable", "isis spbm 1"]
    assert adopt.ADOPT not in _verdicts(_cands(_FILE, running))


def test_link_state_is_never_adopted() -> None:
    """The window is shut / no shut. `no shutdown` is what an operator did on
    the night, and the file is pasted days before."""
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\nno shutdown\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\nshutdown\nexit\n")

    items = _cands(_FILE, running)

    assert _verdicts(items)[adopt.REFUSED] == ["no shutdown", "shutdown"]
    assert adopt.ADOPT not in _verdicts(items)
    # Both spellings, though a 9.4 box prints neither for an admin-down port -
    # it prints nothing, and `config_check` reads that absence as the setting
    # (D36). The running-config above is written by hand to carry both.


def test_a_platform_vlan_needs_a_decision_before_a_destination() -> None:
    """R9: a DC leaf is flex-UNI I-SID throughout. So the question is not which
    config.yaml key carries this forward - it is whether it should be there."""
    running = ('vlan create 50 name "test-50" type port-mstprstp 0\n'
               "vlan members 50 1/5-1/6 portmember\n" + _FILE)

    items = _cands(_FILE, running)

    assert _verdicts(items)[adopt.CHECK] == [
        'vlan create 50 name "test-50" type port-mstprstp 0',
        "vlan members 50 1/5-1/6 portmember"]
    assert all("R9" in i.why for i in items if i.verdict == adopt.CHECK)


def test_a_port_parameter_is_adopted() -> None:
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\n"
               "default-vlan-id 0\nencapsulation dot1q\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\nexit\n")

    assert _verdicts(_cands(_FILE, running))[adopt.ADOPT] == [
        "default-vlan-id 0", "encapsulation dot1q"]


# --- where it should go, which the data answers for free ----------------------

def test_a_statement_on_every_port_the_file_touches_is_a_standard_line() -> None:
    """One line in `plan.port_lines` covers every future port on every switch;
    the same line written per port is four places to forget."""
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\n"
               "slpp-guard enable\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\n"
               "slpp-guard enable\nexit\n")

    items = [i for i in _cands(_FILE, running) if i.statement == "slpp-guard enable"]

    assert len(items) == 2
    assert all(item.everywhere for item in items)
    assert all((item.on, item.of) == (2, 2) for item in items)
    assert "plan.port_lines" in adopt.render("leaf-a", items)


def test_a_statement_on_one_port_of_several_is_that_port_s_own() -> None:
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\n"
               "slpp-guard enable\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\nexit\n")

    item = next(i for i in _cands(_FILE, running) if i.verdict == adopt.ADOPT)

    assert not item.everywhere
    assert (item.on, item.of) == (1, 2)


def test_one_port_in_the_file_is_never_called_every_port() -> None:
    """With a single context, "on all of them" says nothing - it is one port
    either way, and calling it a standard line would send somebody to edit
    config.yaml on the strength of one switch's one port."""
    one = "interface GigabitEthernet 1/1\nflex-uni enable\nexit\n"
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\n"
               "slpp-guard enable\nexit\n")

    item = next(i for i in _cands(one, running) if i.verdict == adopt.ADOPT)

    assert not item.everywhere
    assert "ON EVERY PORT" not in adopt.render("leaf-a", [item])


def test_ports_and_mlts_are_counted_apart() -> None:
    """"On every one of them" has to compare the comparable: an MLT line on the
    only MLT in the file is not a line on every port."""
    generated = (_FILE + "interface mlt 401\nflex-uni enable\nexit\n"
                 "interface mlt 402\nflex-uni enable\nexit\n")
    running = (_FILE + "interface mlt 401\nflex-uni enable\nsmlt\nexit\n"
               "interface mlt 402\nflex-uni enable\nsmlt\nexit\n")

    items = [i for i in _cands(generated, running) if i.statement == "smlt"]

    assert all(item.everywhere for item in items)
    assert all((item.on, item.of) == (2, 2) for item in items)


# --- the file itself ----------------------------------------------------------

def test_the_worksheet_cannot_be_pasted_into_a_switch() -> None:
    """It describes a switch that already has all of it, and another switch
    should not have any of it. Every context line is a comment, so a paste of
    the whole file reaches the global level and is refused there."""
    running = ("interface GigabitEthernet 1/1\nflex-uni enable\n"
               "default-vlan-id 0\nisis enable\nexit\n"
               "interface GigabitEthernet 1/2\nflex-uni enable\nexit\n")
    text = adopt.render("leaf-a", _cands(_FILE, running))

    contexts = [line for line in text.splitlines()
                if "interface" in line and not line.startswith("#")]
    assert contexts == []
    assert "NOT A CONFIG" in text
    # and a refused statement is commented out as well, not merely explained
    assert "#   isis enable" in text


def test_a_switch_with_nothing_extra_gets_no_worksheet(tmp_path) -> None:
    """An empty file in the folder is one more thing to open and close."""
    result = C.check("leaf-a", _FILE, _FILE, ignore_vlans=EXCLUDED)
    written = write_adopted([result], tmp_path, Console(quiet=True))

    assert written == []
    assert not (tmp_path / "config" / "adopted").exists()


def test_the_worksheet_is_not_a_cfg_file(tmp_path) -> None:
    """`--check-config DIR` reads every *.cfg in a folder as a generated
    config. Pointed at this folder it would compare each switch against its own
    leftovers and call the whole thing missing."""
    path = adopt.write(tmp_path, "leaf-a", "# anything\n")

    assert path.name == "leaf-a.adopted.txt"
    assert not list(tmp_path.glob("*.cfg"))


# --- the real captures --------------------------------------------------------

def test_the_lab_node_s_divergence_is_sorted_three_ways() -> None:
    """The measurement that settled the design: one real switch, one real
    generated file, and all three verdicts in the result."""
    lab = capture_set("voss_94_lab3")
    items = _cands((lab / "paste_test_lab_a_v2.cfg").read_text(),
                   (lab / "r4_node-a_show_running_config.txt").read_text())

    found = _verdicts(items)
    assert found[adopt.CHECK] == ['vlan create 50 name "test-50" type port-mstprstp 0',
                                  "vlan members 50 1/5-1/6 portmember"]
    assert found[adopt.REFUSED] == ["isis", "isis enable", "isis spbm 1", "no shutdown"]
    assert "encapsulation dot1q" in found[adopt.ADOPT]
    assert adopt.counts(items) == {adopt.ADOPT: 6, adopt.CHECK: 2, adopt.REFUSED: 4}


# --- the run ------------------------------------------------------------------

def test_the_flag_writes_one_worksheet_per_switch(tmp_path, capsys) -> None:
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES / "voss", raw / "leaf-a")
    running = raw / "leaf-a" / "show_running_config.txt"
    running.write_text(running.read_text() +
                       '\nvlan create 40 name "servers" type port-mstprstp 0\n')
    generated = tmp_path / "new"
    generated.mkdir()
    (generated / "leaf-a.cfg").write_text(
        "interface GigabitEthernet 1/4\nflex-uni enable\nexit\n")
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n"
                      "excluded_vlans: [1, 31, 4051, 4052]\n")

    cli.main(["-c", str(config), "--check-config", str(generated), "--adopt",
              "--offline", str(raw), "--no-excel", "-o", str(tmp_path / "out")])

    sheet = tmp_path / "out" / "config" / "adopted" / "leaf-a.adopted.txt"
    assert sheet.is_file()
    assert 'vlan create 40 name "servers"' in sheet.read_text()
    assert "Adopted from leaf-a" in capsys.readouterr().err


def test_the_flag_needs_the_check_it_adopts_from(tmp_path, capsys) -> None:
    """Without the file there is no "what the switch has that the file does
    not" - and the flag silently doing nothing is worse than an error."""
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: []\n")

    code = cli.main(["-c", str(config), "--adopt", "--no-fabric", "-s", "sw:voss",
                     "-o", str(tmp_path / "out")])

    assert code == 2
    assert "--adopt goes with --check-config" in capsys.readouterr().err
