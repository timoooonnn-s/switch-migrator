"""What moving the two port tables onto fabric-weft changed (D27).

Three things the local parsers did differently, each of which can put a wrong
port on a migration sheet:

- the DATE column is now a real `datetime`, re-formatted into the one spelling
  `usage.parse_last_change_days` reads;
- a DATE in a shape the parser does not know is refused, not left in REASON;
- a capture with no header is refused instead of scanned for port-shaped rows.
"""

from __future__ import annotations

from datetime import datetime

from port_reads import (
    port_interfaces_by_port,
    port_interfaces_from,
    port_state_warnings,
    port_states_by_port,
)
from switch_migrator.usage import format_last_change, parse_last_change_days

# a real 9.4 Port State table: the DATE column 2-digit-year, REASON '--'
STATE = """\
====================================================================================================
                                   Port State
====================================================================================================
PORT NUM   ADMINSTATUS  PORTSTATE   REASON        DATE               FA/Flex UNI
-----------------------------------------------------------------------------------------------------------
1/1        up           up          --            11/22/26 11:51:53  disable
1/2        up           down        SSH           11/20/26 08:00:00  disable
1/3        down         down        --            --                 disable
"""

AGE_DAYS = 10


def test_the_date_column_comes_back_in_the_spelling_the_age_is_read_from():
    """`last_change` is a string because the age is computed against the age of
    the RUN, not of the collection - and the library hands over a datetime. The
    round trip has to hold, or every port's age silently becomes unknown and
    `usage` widens every verdict."""
    states = port_states_by_port(STATE)
    assert states["1/1"].last_change == "11/22/26 11:51:53"
    assert parse_last_change_days(
        states["1/1"].last_change, now=datetime(2026, 12, 2, 11, 51, 53)) == AGE_DAYS
    # the pair, directly: whatever the formatter writes, the parser reads
    assert parse_last_change_days(
        format_last_change(datetime(2026, 11, 22, 11, 51, 53)),
        now=datetime(2026, 12, 2, 11, 51, 53)) == AGE_DAYS
    assert format_last_change(None) == ""


def test_a_reason_and_a_date_both_printed_as_dashes_are_empty():
    states = port_states_by_port(STATE)
    assert states["1/3"].state_reason == ""
    assert states["1/3"].last_change == ""
    assert states["1/2"].state_reason == "SSH"


def test_a_date_shape_the_parser_cannot_read_is_named_not_swallowed():
    """It used to land in REASON, with no date and no complaint - a port
    reported as never having changed state since boot, which reads as
    decommissioned and gets planned as unused (fabric-weft 0005)."""
    iso = STATE.replace("11/20/26 08:00:00", "2026-11-20 08:00:00")
    states = port_states_by_port(iso)
    assert "1/2" not in states                       # left out, not guessed
    assert set(states) == {"1/1", "1/3"}
    warnings = port_state_warnings(iso)
    assert len(warnings) == 1
    assert "1/2" in warnings[0]
    assert "left out of the port state" in warnings[0]
    assert "check it by hand" in warnings[0]


def test_a_header_less_capture_is_refused_rather_than_scanned():
    """The local `parse_ports` scanned any line that started with a port id and
    carried two up/down tokens. Given the Port STATE table that read the
    PORTSTATE column as the media type and reported every port's media as
    'up'."""
    assert port_interfaces_from(STATE) == []
    rows_only = "\n".join(line for line in STATE.splitlines()
                          if line[:1].isdigit())
    assert port_interfaces_from(rows_only) == []


INTERFACE = """\
                                      Port Interface
PORT                               LINK  PORT           PHYSICAL          STATUS
NUM      INDEX DESCRIPTION         TRAP  LOCK     MTU   ADDRESS           ADMIN  OPERATE
------------------------------------------------------------------------------------------
1/1      192   10GbSR              true  false    1950  b0:ad:aa:41:b4:01 up     up
1/9      200                       true  false    1950  b0:ad:aa:41:b4:09 down   down
"""


def test_the_media_column_is_media_or_empty_never_a_shifted_column():
    """DESCRIPTION is blank on a port with no module, which slides LINK TRAP
    into its place: the media read 'true'."""
    ports = port_interfaces_by_port(INTERFACE)
    assert ports["1/1"].media == "10GbSR"
    assert ports["1/9"].media == ""
    assert (ports["1/9"].admin_up, ports["1/9"].oper_up) == (False, False)
