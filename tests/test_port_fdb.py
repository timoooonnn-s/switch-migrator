"""`show interfaces gigabitEthernet fdb-entry` -> what the collector keeps.

The parsing moved into fabric-weft (`parse_port_fdb`, library decision 0026);
switch-migrator keeps the keying - a front port under its own name, an MLT under
`mlt:<id>` or `name:<interface>` - so the per-port MAC columns of the sheets
read the same as before. Proved equal to the local `parse_mac_table` on every
capture either repository holds before the swap, as D27 requires; these tests
are what keeps it equal.

`parse_mac_table` itself stays: it also reads ERS `show mac-address-table`,
which is a different OS family the library does not cover (library decision
0002), and the never-captured PER-PORT form of this command.
"""

from __future__ import annotations

from pathlib import Path

import captures
from switch_migrator.collectors.switch import _read_port_fdb
from switch_migrator.models import Platform, SwitchAudit
from switch_migrator.parsers.common import parse_mac_table

FIXTURES = Path(__file__).parent / "fixtures"

# Real 9.4 output (lab round 1), trimmed to the rows that matter: two MACs on a
# front port, one on an MLT the switch printed by NAME, and the flag legend that
# follows the body.
REAL = """\
====================================================================================================
                                    Port Fdb
====================================================================================================
VLAN            MAC                           SMLT
ID   STATUS     ADDRESS            INTERFACE  REMOTE
----------------------------------------------------------------------------------------------------
695  learned    00:11:22:00:00:01  Port-1/7      false
695  learned    00:11:22:00:00:02  Port-1/7      false
174  learned    00:11:22:00:00:04  MLT035.s.1/2/23/24 true

c: customer vid   u: untagged-traffic

3 out of 7 entries in all fdb(s) displayed.
"""


def _audit() -> SwitchAudit:
    return SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)


def test_a_front_port_keeps_its_port_and_its_vlan() -> None:
    audit = _audit()
    table = _read_port_fdb(audit, REAL)
    assert [mac for mac, _ in table["1/7"]] == ["00:11:22:00:00:01", "00:11:22:00:00:02"]
    assert {vlan for _, vlan in table["1/7"]} == {695}
    assert not audit.warnings


def test_an_mlt_printed_by_name_is_kept_under_its_name() -> None:
    """Real VOSS prints the MLT's NAME, not `MLT-<id>`, so the collector cannot
    resolve it here - it hands the name on for the caller to match against the
    MLTs it read, rather than guessing an id."""
    table = _read_port_fdb(_audit(), REAL)
    assert [mac for mac, _ in table["name:MLT035.s.1/2/23/24"]] == ["00:11:22:00:00:04"]


def test_an_mlt_printed_by_id_is_keyed_by_id() -> None:
    by_id = REAL.replace("MLT035.s.1/2/23/24", "MLT-35             ")
    table = _read_port_fdb(_audit(), by_id)
    assert [mac for mac, _ in table["mlt:35"]] == ["00:11:22:00:00:04"]


def test_an_empty_fdb_is_an_answer_and_not_a_warning() -> None:
    """A flex-UNI leaf has nothing in its VLAN FDB - proved twice in the lab -
    so no rows is a result, not a problem (library decision 0026)."""
    header, _, _ = REAL.partition("-" * 100)
    empty = header + "-" * 100 + "\n\n0 out of 2 entries in all fdb(s) displayed.\n"
    audit = _audit()
    assert _read_port_fdb(audit, empty) == {}
    assert not audit.warnings


def test_output_holding_macs_that_could_not_be_read_is_said_out_loud() -> None:
    """The one failure the swap to the library could introduce: its parser
    matches on the 'Port Fdb' title, so a release printing the table under
    another heading yields nothing at all. One warning about the command, not
    one per row about a row - and it says what is lost."""
    unknown = REAL.replace("Port Fdb", "Forwarding Database")
    audit = _audit()
    assert _read_port_fdb(audit, unknown) == {}
    assert len(audit.warnings) == 1
    assert "every MAC of this switch is missing" in audit.warnings[0]
    assert "--save-raw" in audit.warnings[0]


def test_one_unreadable_row_among_good_ones_is_reported_per_row() -> None:
    """The other half: rows that did read are kept, and each row that did not
    names the MAC it cost, because that is what tells you which port is thin."""
    broken = REAL.replace("174  learned    00:11:22:00:00:04  MLT035.s.1/2/23/24 true",
                          "174  learned")
    audit = _audit()
    table = _read_port_fdb(audit, broken)
    assert [mac for mac, _ in table["1/7"]] == ["00:11:22:00:00:01", "00:11:22:00:00:02"]
    assert len(audit.warnings) == 1
    assert "a row could not be read" in audit.warnings[0]
    assert "174  learned" in audit.warnings[0]


def test_the_library_and_the_local_parser_still_agree() -> None:
    """D27's compare-first rule, kept as a test rather than a one-off script.

    `parse_mac_table` has to stay for ERS and for the per-port form, so the two
    readers of this one table go on living side by side. Any capture of it in
    this repository must read the same through both.
    """
    corpus = sorted(FIXTURES.rglob("*fdb_entry*.txt"))
    if not corpus:
        # Every capture of this table lives in `voss_94_lab3`, a set a bundle
        # leaves at home (tests/captures.py): a thin tree cannot run the
        # comparison and skips here, which is what lets `pytest` pass from an
        # unpacked bundle. A FULL tree reaching this line is a broken copy, and
        # still fails as it always did - the reconstruction below proves the
        # keying, not that the two readers agree on real output.
        captures.capture_set("voss_94_lab3")
        raise AssertionError("no 'fdb-entry' capture found - this test would "
                             "prove nothing")
    for capture in corpus:
        text = capture.read_text(errors="replace")
        assert _read_port_fdb(_audit(), text) == parse_mac_table(text), capture
    # and the reconstruction above, which carries the MLT-name row no capture has
    assert _read_port_fdb(_audit(), REAL) == parse_mac_table(REAL)
