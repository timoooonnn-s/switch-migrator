"""`lacp smlt-sys-id` is ZTP's, so --preflight is what makes that safe (C4.1).

The user's answer, 2026-11-30: *ZTP sets it - only check it.* So the generated
config deliberately does not emit it; it names it under "NEEDS GLOBAL CONFIG
THIS FILE CANNOT SET". That is only safe if something notices when ZTP did not,
or when the two peers disagree - which a 9.4 switch reports as a warning on
every `smlt` command, in a paste log nobody reads at 02:00.
"""

from __future__ import annotations

from switch_migrator import preflight
from switch_migrator.models import Platform, PortState, SwitchAudit

LACP_SMLT = """\
interface mlt 401
smlt
lacp enable key 401
flex-uni enable
exit
"""
PLAIN_MLT = """\
interface mlt 401
flex-uni enable
exit
"""


def _audit(name: str, running: str = "") -> SwitchAudit:
    return SwitchAudit(name=name, host=name, platform=Platform.VOSS, reachable=True,
                       ports=[PortState(port="1/1")], running_config=running)


def _findings(generated: str, running: str, name: str = "leaf-a") -> list[str]:
    result = preflight.check(name, generated, _audit(name, running))
    return [f"{f.level} {f.what}" for f in result.findings if f.where == "LACP SMLT"]


def test_an_lacp_smlt_without_the_id_is_an_error() -> None:
    (one,) = _findings(LACP_SMLT, "lacp enable\nprompt \"leaf-a\"\n")
    assert one.startswith(preflight.ERROR)
    assert "no 'lacp smlt-sys-id'" in one
    assert "ZTP sets it" in one


def test_an_lacp_smlt_with_the_id_is_silent() -> None:
    assert _findings(LACP_SMLT, "lacp smlt-sys-id 00:11:22:33:44:55\nlacp enable\n") == []


def test_a_plain_mlt_needs_no_smlt_sys_id() -> None:
    """Only an SMLT that runs LACP needs it - a normal MLT does not."""
    assert _findings(PLAIN_MLT, "lacp enable\n") == []


def test_without_a_running_config_it_says_it_could_not_check() -> None:
    """Silence would read as 'checked and fine'."""
    (one,) = _findings(LACP_SMLT, "")
    assert one.startswith(preflight.NOTE)
    assert "not checked here" in one
    assert "--extract-config" in one


def test_two_peers_with_different_ids_are_both_told() -> None:
    """The one thing no single switch can see. Both peers are named, because
    which of the two is wrong is not this tool's call."""
    audits = [_audit("leaf-a", "lacp smlt-sys-id 00:11:22:33:44:55\n"),
              _audit("leaf-b", "lacp smlt-sys-id 00:11:22:33:44:66\n")]
    results = [preflight.check(a.name, LACP_SMLT, a) for a in audits]
    preflight.check_pair(results, audits)

    for result in results:
        (one,) = [f for f in result.findings if "do not share" in f.what]
        assert one.level == preflight.ERROR
        assert "leaf-a has 'lacp smlt-sys-id 00:11:22:33:44:55'" in one.what
        assert "leaf-b has 'lacp smlt-sys-id 00:11:22:33:44:66'" in one.what


def test_two_peers_that_agree_are_not_told_anything() -> None:
    same = "lacp smlt-sys-id 00:11:22:33:44:55\n"
    audits = [_audit("leaf-a", same), _audit("leaf-b", same)]
    results = [preflight.check(a.name, LACP_SMLT, a) for a in audits]
    preflight.check_pair(results, audits)
    assert not [f for r in results for f in r.findings if "do not share" in f.what]


def test_one_peer_alone_cannot_answer_it_and_says_nothing() -> None:
    """A run that reads one switch has nothing to compare, and a guess here
    would be an error on a switch that is probably fine."""
    audits = [_audit("leaf-a", "lacp smlt-sys-id 00:11:22:33:44:55\n")]
    results = [preflight.check("leaf-a", LACP_SMLT, audits[0])]
    preflight.check_pair(results, audits)
    assert not [f for r in results for f in r.findings if "do not share" in f.what]
