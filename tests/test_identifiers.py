"""What counts as identity-shaped, and what the review list says (identifiers.py)."""

import pytest

from switch_migrator.identifiers import (
    SHOW_PER_KIND,
    Finding,
    domains,
    labelled_value,
    looks_like_ipv6,
    render,
    scan,
)


@pytest.mark.parametrize("value", [
    "2001:db8:0:1::25",
    "fe80::21b:21ff:fe3a:1",
    "0:0:0:0:0:0:0:1",
    "2001:0db8:85a3:0000:0000:8a2e:0370:7334",
])
def test_an_ipv6_address_is_recognised(value: str) -> None:
    assert looks_like_ipv6(value)


@pytest.mark.parametrize("value", [
    "0c:52:cf:92:00:81",          # a MAC address is spelled the same way
    "0C-52-CF-92-00-81".lower().replace("-", ":"),
    "18:29:51",                   # and so is a clock
    "0:0:0:0:0:0:0:0",            # LLDP's way of saying 'this neighbour has none'
    "1:2:3",                      # too few groups, no ::
    "1:2:3:4:5:6:7:8:9",          # too many
    "12345::1",                   # a group that is not four hex digits
])
def test_what_only_looks_like_an_ipv6_address_is_not_one(value: str) -> None:
    """A MAC, a timestamp and the all-zero address all have colons in them.

    The all-zero one is the interesting case: `show lldp neighbor` prints it for
    a neighbour with no IPv6 address at all, the parsers read that answer, and a
    substitute would invent a management address that does not exist.
    """
    assert not looks_like_ipv6(value)


def test_a_file_name_is_not_a_domain() -> None:
    """A capture folder is full of dots: `show_vlan_basic.txt`, `capture.py`."""
    assert domains("see show_vlan_basic.txt and capture.py") == []
    assert domains("image FEGNS3.9.4.0.0.GA") == []        # a build, not a host
    assert domains("SysContact: www.extremenetworks.com/x") == []   # the vendor's own


def test_a_company_host_is_a_domain() -> None:
    assert domains("ntp server ntp1.corp.example-ag.de") == ["ntp1.corp.example-ag.de"]
    assert domains("ip domain-name rz.acme-holding.com") == ["rz.acme-holding.com"]


def test_a_serial_under_a_label_is_found_wherever_the_label_starts() -> None:
    """Serials are never at the start of their line, which is why the one
    pattern anchored there missed every one of them."""
    assert labelled_value("#       CardSerial#       : SIM32F1-0000") == \
        ("serial", "SIM32F1-0000")
    assert labelled_value("  Vendor Serial:       XYZ0001") == ("serial", "XYZ0001")
    assert labelled_value("\tSysLocation  : Hall 4, Rack B12") == \
        ("location", "Hall 4, Rack B12")


@pytest.mark.parametrize("line", [
    "\tPs#1 Serial Number: ",          # nothing there
    "\tSysLocation  : -",
    "\tOperStatus        : up",
    "\tNumPorts           : 27",
    "  Slot#   CardType   Serial#   Part#",        # a table header, not a value
])
def test_a_label_with_nothing_worth_reading_is_not_reported(line: str) -> None:
    assert labelled_value(line) is None


def test_only_what_came_through_unchanged_is_reported() -> None:
    """The whole point of the list: it says what the anonymiser LEFT."""
    before = 'snmp-server contact "admin@acme-ag.de"\nip domain-name rz.acme-ag.de\n'
    after = 'snmp-server contact "xxxxx@xxxx.xx"\nip domain-name rz.acme-ag.de\n'
    found = scan({"cfg": (before, after)})
    assert [(f.kind, f.token) for f in found] == [("domain", "rz.acme-ag.de")]


def test_a_sentence_the_switch_printed_is_not_free_text_somebody_typed() -> None:
    quoted = '"Manual configuration not allowed on Auto-Sense port"'
    short = '"Acme Hall 4"'
    found = scan({"log": (quoted + short, quoted + short)})
    assert [f.token for f in found if f.kind == "quoted"] == ["Acme Hall 4"]


def test_the_list_says_plainly_when_there_is_nothing_to_look_at() -> None:
    text = render([])
    assert "Nothing identity-shaped came through unchanged" in text
    assert "the folder is what goes" in text


def test_the_list_groups_by_kind_caps_each_group_and_counts_the_rest() -> None:
    many = [Finding("domain", f"host{i}.acme.de", "cfg", i) for i in range(SHOW_PER_KIND + 4)]
    text = render([*many, Finding("email", "a@acme.de", "cfg", 1)], ["## a note"])
    assert "## a note" in text
    assert f"## domain - {SHOW_PER_KIND + 4} distinct" in text
    assert "... and 4 more" in text
    assert "## email - 1 distinct" in text
    # the kinds come out in the order the module declares, not in discovery order
    assert text.index("## email") < text.index("## domain")


def test_where_a_thing_physically_is_gets_in_front_of_a_person() -> None:
    """'Rack B12, hall 4' in a note is a sentence - nothing replaces it, so the
    only useful thing to do is say it is there."""
    line = "Rack B12, hall 4. Spare in DC2."
    found = scan({"notes.md": (line, line)})
    assert [f.token for f in found if f.kind == "place"] == ["Rack B12", "hall 4", "DC2"]


def test_an_ordinary_line_of_switch_output_is_not_a_place() -> None:
    for line in ("PORT NUM  STATUS", "1/14  enabled  up", "vlan members 695 7-8"):
        assert [f for f in scan({"x": (line, line)}) if f.kind == "place"] == []
