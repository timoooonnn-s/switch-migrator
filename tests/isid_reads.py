"""`show i-sid` and `show i-sid mac-address-entry` -> what the collectors keep.

The parsing moved into fabric-weft (D27). What switch-migrator still owns is
which of the library's richer records it keeps:

- the fabric's view: an I-SID's c-vids and its name, whichever column the c-vid
  was printed in;
- the MLT view: {MLT id: the I-SIDs it is an endpoint of}, binding and plain
  VLAN membership alike;
- the FDB: only `learned` + `LOCAL` rows, keyed the way `parse_mac_table` keys
  a port, an MLT id or an MLT name.
"""

from __future__ import annotations

from switch_migrator.collectors.dvr import _merge_local_isids
from switch_migrator.collectors.switch import _read_isid_fdb, _read_isid_mlt_endpoints
from switch_migrator.models import FabricState, Platform, SwitchAudit


def _audit() -> SwitchAudit:
    return SwitchAudit(name="dev", host="dev", platform=Platform.VOSS)


def local_isids(output: str) -> dict[int, dict[str, object]]:
    """{isid: {'cvids': set[int], 'name': str}} - the old local shape, built
    from the fabric record the collector actually fills, so the tests that
    asked about c-vids and names keep asking about them."""
    fabric = FabricState()
    _merge_local_isids("dev", output, fabric)
    return {isid: {"cvids": set(rec.cvids),
                   "name": next(iter(sorted(rec.names)), "")}
            for isid, rec in fabric.isids.items()}


def local_isid_errors(output: str) -> list[str]:
    fabric = FabricState()
    _merge_local_isids("dev", output, fabric)
    return fabric.dvr_errors


def isid_mlt_endpoints(output: str) -> dict[int, set[int]]:
    return _read_isid_mlt_endpoints(_audit(), output)


def isid_fdb(output: str) -> dict[str, list[tuple[str, int | None]]]:
    return _read_isid_fdb(_audit(), output)
