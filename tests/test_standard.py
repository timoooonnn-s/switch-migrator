"""The estate's conventions (standard.py), and the example config that has to agree.

`isid.resolve` builds its candidate I-SIDs from `isid_conventions.offsets` in the
config, NOT from `standard.py`. So the two can drift, and when they do the drift
is invisible: every I-SID the fabric really uses is reported as "not a convention
I-SID for this VLAN", on every port of every generated config. The example config
is the file a first-time user copies, so it is the one that must not be wrong.
"""

from pathlib import Path

import pytest
import yaml

from switch_migrator import standard

EXAMPLE_CONFIG = Path(__file__).parent.parent / "config.example.yaml"

# a VLAN that is not reserved, to build a candidate I-SID with
SAMPLE_VLAN = 695
# the convention is <prefix><VLAN zero-padded to 4>, so an offset is prefix * 10000
VLAN_DIGITS = 10000


def example_offsets() -> list[int]:
    data = yaml.safe_load(EXAMPLE_CONFIG.read_text())
    return list(data["isid_conventions"]["offsets"])


def test_the_example_config_has_offsets_at_all():
    assert example_offsets(), "config.example.yaml must ship the estate's offsets"


@pytest.mark.parametrize("offset", example_offsets())
def test_every_example_offset_leaves_four_digits_for_the_vlan(offset):
    """`offset + VLAN` only encodes the VLAN if the offset's low four digits are
    free - otherwise 2500000 + 695 would not be 2500695."""
    assert offset % VLAN_DIGITS == 0, (
        f"offset {offset} does not leave four digits for the VLAN id"
    )


@pytest.mark.parametrize("offset", example_offsets())
def test_every_example_offset_decomposes_under_the_standard(offset):
    """The candidate I-SID an example offset produces must be one `standard.py`
    recognises, with the VLAN it was built from read back out of it.

    This is the test that fails when the two sources of the convention drift.
    """
    decoded = standard.classify_isid(offset + SAMPLE_VLAN)
    assert decoded.environment in standard.ISID_PREFIX_CANONICAL, (
        f"offset {offset} produces I-SID {offset + SAMPLE_VLAN}, whose prefix "
        f"{decoded.prefix} is not one standard.py knows: {decoded.note}"
    )
    assert decoded.vlan_id == SAMPLE_VLAN, (
        f"offset {offset} produces I-SID {offset + SAMPLE_VLAN}, which decodes to "
        f"VLAN {decoded.vlan_id} and not {SAMPLE_VLAN}"
    )
    assert standard.isid_matches_vlan(offset + SAMPLE_VLAN, SAMPLE_VLAN)


def test_every_accepted_prefix_is_reachable_from_the_example_config():
    """Every prefix the estate accepts should have an offset in the example, or a
    real I-SID in that environment reads as non-standard."""
    offsets = {o // VLAN_DIGITS for o in example_offsets()}
    missing = sorted(set(standard.ISID_PREFIX_ACCEPTED) - offsets)
    assert not missing, (
        f"standard.py accepts prefix(es) {missing} that config.example.yaml has no "
        f"offset for - an I-SID using one would be flagged as non-standard"
    )


def test_a_canonical_new_service_isid_is_built_from_an_example_offset():
    """The I-SID `standard.isid_for_new_service` would mint must be one the
    example config can also arrive at, so the convention and the candidates agree."""
    for environment in standard.ISID_PREFIX_CANONICAL:
        minted = standard.isid_for_new_service(SAMPLE_VLAN, environment)
        assert minted in {o + SAMPLE_VLAN for o in example_offsets()}, (
            f"{environment.value}: standard.py mints {minted} for VLAN "
            f"{SAMPLE_VLAN}, which no offset in config.example.yaml produces"
        )


# --------------------------------------------------------------------------- #
# the (y/n) question a pasted line asks
# --------------------------------------------------------------------------- #

def test_the_line_that_prompts_is_recognised_in_every_spelling():
    """Our own lab log, round 5, is the evidence AND the failure:

        node-a:1(config-if)#no spanning-tree mstp force-port-state enable
        Are you sure you want to continue (y/n) ? no shutdown

    The question ate the next line of the paste. Both go missing - the command
    is cancelled because `no shutdown` is not `y`, and the `no shutdown` never
    runs - and nothing reports it, because `--check-config` sees two MISSING
    statements with no hint that one line ate the other.
    """
    for line in ("no spanning-tree mstp force-port-state enable",
                 "no spanning-tree mstp msti 62 force-port-state enable",
                 "no spann mstp force ena",            # the CLI takes prefixes
                 "  no spanning-tree mstp force-port-state enable  "):
        assert standard.asks_to_confirm(line), line


def test_a_line_that_does_not_prompt_gets_no_answer():
    """`no spanning-tree bpduguard enable` does NOT prompt (lab round 4b), and
    a spurious `y` would be answered with '% Invalid input detected'."""
    for line in ("no spanning-tree bpduguard enable",
                 "spanning-tree bpduguard enable timeout 0",
                 "slpp-guard enable timeout 0",
                 "flex-uni enable", "no flex-uni enable", "default-vlan-id 0"):
        assert not standard.asks_to_confirm(line), line


def test_with_confirmations_answers_in_place():
    assert standard.with_confirmations([
        "slpp-guard enable",
        "no spanning-tree mstp force-port-state enable",
        "spanning-tree bpduguard enable",
    ]) == [
        "slpp-guard enable",
        "no spanning-tree mstp force-port-state enable",
        "y",
        "spanning-tree bpduguard enable",
    ]


def test_an_answer_is_not_configuration():
    """A switch never prints `y` back, so a reader comparing a generated file
    against a running-config has to skip it - or every port block reports a
    MISSING statement called 'y' and buries the real ones."""
    for answer in ("y", "Y", "yes", "n", "no"):
        assert standard.is_confirmation(answer), answer
    for line in ("no shutdown", "flex-uni enable", ""):
        assert not standard.is_confirmation(line), line


def test_the_standards_two_hygiene_sets_differ_only_by_the_timeout():
    """Capture C6, and the estate's own asymmetry: a member port's guards carry
    `timeout 0` and a plain access port's do not. Carried as observed."""
    assert [line.removesuffix(" timeout 0")
            for line in standard.DEFAULT_MLT_MEMBER_LINES] == \
        list(standard.DEFAULT_PORT_LINES)
    assert "spanning-tree mstp edge-port true" not in standard.DEFAULT_PORT_LINES
