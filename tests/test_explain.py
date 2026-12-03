"""`explain-config`: every line the generator can emit, in one place.

The point of the verb is that it cannot drift from the generator, because it IS
the generator - so the tests check that property rather than the wording.
"""

from __future__ import annotations

from switch_migrator import cli, explain
from switch_migrator.config_check import statements


def test_it_runs_the_real_generator_over_every_shape_it_handles() -> None:
    """One switch of each branch: tagged and untagged on one port, an
    unresolved I-SID, unknown tagging, an LACP aggregation, an admin-down port
    and a downstream switch."""
    text = explain.explain()

    assert "i-sid 2500695 elan" in text          # a resolved service
    assert "c-vid 695" in text                   # tagged
    assert "untagged-traffic" in text            # untagged
    assert "flex-uni enable" in text
    assert "interface mlt 401" in text           # the LACP aggregation became an SMLT
    assert "lacp enable key 401" in text
    assert "[REVIEW] VLAN 100" in text           # the I-SID nobody decided
    assert "did not say whether VLAN 695 is tagged" in text
    assert "no auto-sense enable" in text


def test_every_configurable_line_is_named_with_its_config_key() -> None:
    """The reason an engineer reads this: what can I change, and where."""
    text = explain.explain()
    for key, _, _ in explain.WHERE_TO_CHANGE:
        assert key in text, key
    # and the current value of the one that is a list of literal lines
    assert "slpp-guard enable timeout 0" in text     # the MLT member set
    assert "f{slot}{port:02d}" in text


def test_it_says_what_it_does_not_put_in_config_yaml_and_why() -> None:
    text = explain.explain()
    assert "new_switch_config.py" in text
    assert "mypy --strict" in text
    assert "config_check.py parses the same statements back" in text


def test_what_it_prints_is_a_config_a_switch_could_take() -> None:
    """Not a mock-up: the output's config half parses as VOSS statements, with
    the contexts the checker reads."""
    text = explain.explain()
    config = text[text.index("# NEW SWITCH CONFIG"):]
    parsed = statements(config)

    assert "interface mlt 401" in parsed
    assert "lacp enable key 401" in parsed["interface mlt 401"]
    assert any(c.startswith("interface gigabitethernet") for c in parsed)
    assert "lacp enable" in parsed[""]           # the global the file sets itself


def test_both_new_peers_are_shown() -> None:
    text = explain.explain()
    for name in ("leaf-a", "leaf-b"):
        assert f"# {name}" in text


def test_the_verb_needs_no_config_no_credentials_and_no_device(capsys) -> None:
    assert cli.main(["explain-config"]) == 0
    out = capsys.readouterr().out
    assert "Every line this tool can put on a new switch" in out
    assert "i-sid" in out


def test_help_says_why_it_is_not_a_template(capsys) -> None:
    assert cli.main(["explain-config", "--help"]) == 0
    out = capsys.readouterr().out
    assert "Jinja2" in out
    assert "cannot drift" in out
