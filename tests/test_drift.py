"""What changed on the old switches since the plan was made (drift.py)."""

import copy
from pathlib import Path

from switch_migrator import cli, drift
from switch_migrator import snapshot as snapshot_mod
from switch_migrator.models import (
    UNTAGGED,
    FabricState,
    MltState,
    Platform,
    PortState,
    SwitchAudit,
    VlanBinding,
    VlanInfo,
)


def _switch() -> SwitchAudit:
    ports = [
        PortState("1/1", oper_up=True, lldp_neighbor="srv-01",
                  macs=["00:11:22:33:44:01"], mac_total=1,
                  bindings=[VlanBinding(695, None, UNTAGGED)]),
        PortState("1/2", oper_up=False),
        PortState("1/3", oper_up=True, mlt_id=5),
        PortState("1/4", oper_up=True, mlt_id=5),
    ]
    return SwitchAudit("old-01", "old-01", Platform.ERS, reachable=True, ports=ports,
                       mlts=[MltState(5, members=["1/3", "1/4"])],
                       vlans=[VlanInfo(695), VlanInfo(735)])


def _by(found: list[drift.Change]) -> dict[tuple[str, str], drift.Change]:
    return {(c.where, c.what.split(" -")[0].split(":")[0]): c for c in found}


def test_nothing_changed_is_nothing() -> None:
    assert drift.changes([_switch()], [_switch()]) == []


def test_what_the_plan_does_not_know_is_a_warning() -> None:
    now = _switch()
    ports = {p.port: p for p in now.ports}
    ports["1/2"].oper_up = True                     # someone patched a server in
    ports["1/2"].lldp_neighbor = "srv-new"
    ports["1/1"].lldp_neighbor = "srv-99"           # a different device on 1/1
    ports["1/1"].macs = ["00:11:22:33:44:99"]
    ports["1/1"].bindings = [VlanBinding(735, None, UNTAGGED)]
    now.mlts[0].members = ["1/3"]
    now.vlans = [VlanInfo(695), VlanInfo(100)]
    found = _by(drift.changes([_switch()], [now]))

    assert found[("1/2", "port came up")].after == "up (srv-new)"
    assert found[("1/1", "other LLDP neighbour")].before == "srv-01"
    assert ("1/1", "other device") in found
    assert found[("1/1", "VLANs changed")].after == "735"
    assert found[("MLT 5", "MLT members changed")].after == "1/3"
    assert found[("VLAN 735", "VLAN removed")].severity == drift.WARN
    assert found[("VLAN 100", "VLAN added")].severity == drift.NOTE


def test_capped_mac_lists_are_not_called_another_device() -> None:
    """Two lists cut at mac_cap can share nothing and still be the same host."""
    now = _switch()
    port = now.ports[0]
    port.macs, port.mac_total = ["00:11:22:33:44:99"], 40
    before = _switch()
    before.ports[0].mac_total = 40
    assert not [c for c in drift.changes([before], [now]) if "other device" in c.what]


def test_a_switch_that_is_gone_or_new_is_noted() -> None:
    other = copy.deepcopy(_switch())
    other.name = "old-02"
    found = drift.changes([_switch()], [other])
    assert {c.what for c in found} == {"switch in the plan's snapshot, not read now",
                                       "switch read now, not in the plan's snapshot"}


def test_two_snapshots_compare_without_any_device(tmp_path: Path, capsys) -> None:
    then = snapshot_mod.save(tmp_path / "plan.json", [_switch()], FabricState())
    now_audit = _switch()
    now_audit.ports[1].oper_up = True
    now = snapshot_mod.save(tmp_path / "now.json", [now_audit], FabricState())
    config = tmp_path / "config.yaml"
    config.write_text("core_switch_patterns: ['dvr-*']\n")
    cli.main(["-c", str(config), "--from-snapshot", str(now), "--changes-since",
              str(then), "--no-excel", "-o", str(tmp_path / "out")])
    out = capsys.readouterr().err
    assert "Changes since the plan:" in out
    assert "port came up" in out
