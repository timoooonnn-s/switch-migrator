"""`show isis spbm i-sid all` -> the fabric state the collector builds.

The parsing moved into fabric-weft (D27). What switch-migrator owns is the
merge into `FabricState`: which I-SIDs the fabric advertises, from which
nodes, and whether each node configured the service itself (`config`) or
learned it (`discover`). The B-VLAN column is deliberately not read.

The row-level pairing of host and type is not kept by the consumer either, so
these helpers answer at the level the tool actually uses.
"""

from __future__ import annotations

from switch_migrator.collectors.dvr import _merge_fabric_isids
from switch_migrator.models import FabricState


def fabric_from(output: str, name: str = "dvr-a") -> FabricState:
    fabric = FabricState()
    _merge_fabric_isids(name, output, fabric)
    return fabric


def hosts_in(output: str) -> set[str]:
    """Every node named as advertising something."""
    hosts: set[str] = set()
    for isid in fabric_from(output).isids.values():
        hosts |= isid.hosts
    return hosts


def announced(output: str) -> dict[int, tuple[set[str], set[str]]]:
    """{I-SID: (how it was learned, which nodes advertise it)}."""
    return {isid: (rec.sources - {"dvr"}, rec.hosts)
            for isid, rec in fabric_from(output).isids.items()}
