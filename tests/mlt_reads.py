"""`show mlt` -> MltState, the way the collector reads it.

The VOSS MLT parsing moved into fabric-weft (D27, and February item F6 had to
land first - see fabric-weft decisions 0020 and 0022). What switch-migrator
still owns is the mapping onto `MltState`, so that is what these tests ask
about: give it the output a switch printed, get back what the planner and the
night checks will actually see.
"""

from __future__ import annotations

from switch_migrator.collectors.switch import _read_mlts
from switch_migrator.models import MltState, Platform, SwitchAudit


def _audit() -> SwitchAudit:
    return SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)


def mlts_from(output: str) -> list[MltState]:
    """The MLTs, in the order the collector gets them."""
    return _read_mlts(_audit(), output)


def mlts_by_id(output: str) -> dict[int, MltState]:
    return {mlt.mlt_id: mlt for mlt in mlts_from(output)}


def mlt_errors(output: str) -> list[str]:
    """What the collector would report to the run about this output."""
    audit = _audit()
    _read_mlts(audit, output)
    return audit.errors
