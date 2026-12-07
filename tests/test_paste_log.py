"""`check-paste`: reading what the switch said while the config was pasted.

The two lab logs of 2026-11-28 are the evidence. The first was pasted from the
generator as it stood then and the switch refused five lines; D36 rewrote the
generator off the back of exactly those refusals, and the second log is the
same switch taking the corrected file without a word. So these tests have a
real before and a real after, and a reader of the tool's output would have
reached D36's conclusion from the log alone.
"""

from __future__ import annotations

from pathlib import Path

from captures import capture_set, needs
from switch_migrator import cli
from switch_migrator import paste_log as P

LAB = Path(__file__).parent / "fixtures" / "voss_94_lab3"
pytestmark = needs("voss_94_lab3")


def _read(name: str) -> str:
    return (capture_set("voss_94_lab3") / name).read_text()


# --- the real logs -------------------------------------------------------------

def test_the_first_lab_paste_names_the_five_lines_the_switch_refused() -> None:
    """Every one of them became a generator fix in D36."""
    result = P.check(_read("paste_log_lab_a.txt"), _read("paste_test_lab_a_v1.cfg"))

    assert result.switch == "5520-24T-FabricEngine"
    refused = [(e.command, e.said) for e in result.refused]
    assert [c for c, _ in refused] == ["mlt 401 member 1/1", "mlt 402 member 1/2",
                                       "encapsulation dot1q", "encapsulation dot1q",
                                       "untagged-traffic port 1/18,1/19,1/20"]
    # the switch's own words, not our guess at what went wrong
    assert refused[0][1] == "Error: Manual configuration not allowed on Auto-Sense port"
    assert refused[2][1] == "% Invalid input detected at '^' marker."
    assert "different c-vid for same I-SID" in refused[4][1]
    assert not result.clean


def test_the_corrected_file_on_the_same_switch_is_clean() -> None:
    """The after. Nothing refused, nothing missing - and the notes still shown,
    because `Auto-Sense will be disabled` is worth reading even when it worked."""
    result = P.check(_read("r2_paste_log_lab_a.txt"), _read("paste_test_lab_a_v2.cfg"))

    assert result.refused == []
    assert result.of(P.NOT_PASTED) == []
    assert result.clean
    assert len(result.of(P.OK)) > len(result.of(P.WARNED)) > 0


def test_a_line_the_file_never_asked_for_is_reported_as_typed_by_hand() -> None:
    """`prompt node-a` and `end` were typed at the console, not pasted."""
    result = P.check(_read("r2_paste_log_lab_a.txt"), _read("paste_test_lab_a_v2.cfg"))

    assert [e.command for e in result.unasked] == ["prompt node-a", "end"]


def test_the_rest_of_a_pasted_block_is_not_read_as_the_switch_s_answer() -> None:
    """A terminal that takes the whole paste at once echoes the buffer under the
    first prompt and says nothing until it has worked through it. Those lines
    are the paste, so quoting them as the switch's answer would bury the one
    sentence that matters."""
    result = P.check(_read("paste_log_alternative_lacp.txt"))

    assert [e.said for e in result.refused] == [
        "Error: Cannot delete flex-uni/Fabric Attach enabled MLT",
        "Error: Entry already exists",
        "Error: SMLT is already configured on this MLT.",
        "Error: Attribute field already configured to the same value.",
    ]


def test_the_log_alone_still_reports_the_refusals() -> None:
    """Most logs will arrive without the file that made them."""
    result = P.check(_read("paste_log_lab_a.txt"))

    assert not result.checked
    assert len(result.refused) == 5
    assert result.findings == []


# --- the shapes a transcript arrives in ----------------------------------------

_LOG = """\
sw-1:1(config)#mlt 401 enable name "f11"
sw-1:1(config)#mlt 401 member 1/1
sw-1:1(config)#interface mlt 401
sw-1:1(config-mlt)#smlt
sw-1:1(config-mlt)#exit
sw-1:1(config)#
"""


def test_a_statement_that_was_never_echoed_did_not_run() -> None:
    """The failure mode `--check-config` cannot see: a `(y/n)` question eats the
    line after it, and an eaten line leaves nothing behind to find."""
    generated = ('mlt 401 enable name "f11"\n'
                 'no spanning-tree mstp force-port-state enable\n'
                 'y\n'
                 'mlt 401 member 1/1\n')
    result = P.check(_LOG, generated)

    assert [f.statement for f in result.of(P.NOT_PASTED)] == [
        "no spanning-tree mstp force-port-state enable"]
    assert [f.statement for f in result.of(P.OK)] == ['mlt 401 enable name "f11"',
                                                      "mlt 401 member 1/1"]
    assert not result.clean


def test_a_bare_confirmation_is_not_looked_for() -> None:
    """A `y` is typed AT the question, not on a line of its own, so the switch
    never echoes one. Looking for it would report a missing statement called
    'y' per port block - the noise that would hide the real ones."""
    result = P.check(_LOG, 'y\nmlt 401 enable name "f11"\n')

    assert result.of(P.NOT_PASTED) == []
    assert len(result.of(P.OK)) == 1


def test_a_comment_is_not_a_command_and_the_prose_around_a_log_is_not_either() -> None:
    """A log gets pasted into a markdown fence, a change record or a mail, and
    the generated file is three-quarters comments."""
    wrapped = ('Here is what happened:\n\n```text\n'
               'sw-1:1(config)## MLT CONFIGURATION\n'
               'sw-1:1(config)#mlt 401 enable name "f11"\n'
               '```\n\nand then I went home.\n')
    result = P.check(wrapped, '# MLT CONFIGURATION\nmlt 401 enable name "f11"\n')

    assert result.commands == 1
    assert len(result.of(P.OK)) == 1
    assert result.unasked == []


def test_the_console_s_own_log_is_not_an_answer() -> None:
    """Syslog arrives when the switch feels like it - in the lab, between a
    comment and the i-sid line below it. Read as an answer it would hang a
    warning on whichever command it interrupted."""
    log = ('sw-1:1(config)#mlt 401 enable name "f11"\n'
           '1 2026-11-28T14:46:13.048Z sw-1 CP1 - 0x0000c5d3 - 00000000 GlobalRouter '
           'HW INFO Admin Edge Port status changes will take effect\n'
           'sw-1:1(config)#mlt 401 member 1/1\n')
    result = P.check(log, 'mlt 401 enable name "f11"\nmlt 401 member 1/1\n')

    assert result.noted == []
    assert len(result.of(P.OK)) == 2


def test_a_show_command_is_not_part_of_the_paste() -> None:
    """A log usually holds the `show`s that were run afterwards."""
    log = _LOG + "sw-1:1(config)#show mlt\nsw-1:1(config)#\n"
    result = P.check(log, 'mlt 401 enable name "f11"\n')

    assert result.commands == 5
    assert [e.command for e in result.unasked] == ["mlt 401 member 1/1",
                                                   "interface mlt 401", "smlt", "exit"]


def test_a_file_that_is_not_a_session_log_says_so() -> None:
    """Rather than '0 refused', which reads as a clean paste."""
    result = P.check("mlt 401 enable name \"f11\"\nmlt 401 member 1/1\n")

    assert result.commands == 0
    assert result.switch == ""


def test_the_same_statement_twice_matches_twice_in_order() -> None:
    """`exit`, `smlt` and a port block's hygiene lines repeat all through a
    file, so a set-of-lines comparison would call a whole block present on the
    strength of one of them."""
    log = ("sw-1:1(config)#interface mlt 401\n"
           "sw-1:1(config-mlt)#smlt\n"
           "sw-1:1(config-mlt)#exit\n"
           "sw-1:1(config)#interface mlt 402\n"
           "sw-1:1(config-mlt)#smlt\n\nError: SMLT is already configured on this MLT.\n"
           "sw-1:1(config-mlt)#exit\n"
           "sw-1:1(config)#\n")
    generated = ("interface mlt 401\nsmlt\nexit\n"
                 "interface mlt 402\nsmlt\nexit\n")
    result = P.check(log, generated)

    assert [f.status for f in result.findings] == [P.OK, P.OK, P.OK,
                                                   P.OK, P.REJECTED, P.OK]
    assert result.findings[4].mode == "config-mlt"


# --- the verb ------------------------------------------------------------------

def test_the_verb_needs_no_config_and_fails_when_a_line_was_refused(capsys) -> None:
    log = capture_set("voss_94_lab3") / "paste_log_lab_a.txt"
    config = capture_set("voss_94_lab3") / "paste_test_lab_a_v1.cfg"

    code = cli.main(["check-paste", str(log), str(config)])

    out = capsys.readouterr().out
    assert code == 1
    assert "5 REFUSED by the switch" in out
    assert "Manual configuration not allowed" in out


def test_the_verb_passes_on_a_clean_paste(capsys) -> None:
    log = capture_set("voss_94_lab3") / "r2_paste_log_lab_a.txt"
    config = capture_set("voss_94_lab3") / "paste_test_lab_a_v2.cfg"

    code = cli.main(["check-paste", str(log), str(config)])

    out = capsys.readouterr().out
    assert code == 0
    assert "0 refused" in out
    assert "never echoed" in out


def test_the_verb_says_what_a_missing_file_was(capsys) -> None:
    code = cli.main(["check-paste", "no-such-log.txt"])

    assert code == 2
    assert "no-such-log.txt" in capsys.readouterr().out
