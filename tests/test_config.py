import re
from pathlib import Path

import pytest

from switch_migrator.config import ConfigError, default_inventory, load_config, load_inventory
from switch_migrator.snapshot import STALE_AFTER_DAYS

MINIMAL = """
dvr_controllers:
  - name: dvr-01
    host: 10.0.0.1
isid_conventions:
  offsets: [10000]
"""


def _write(tmp_path: Path, extra: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(MINIMAL + extra)
    return path


def test_excluded_vlan_names_parsed(tmp_path: Path):
    cfg = load_config(_write(tmp_path, """
excluded_vlans: [1, 4000]
excluded_vlan_names:
  - "quarant*"
  - "mgmt"
"""))
    assert cfg.excluded_vlans == {1, 4000}
    assert cfg.excluded_vlan_names == ["quarant*", "mgmt"]


def test_vlan_name_in_excluded_vlans_gives_helpful_error(tmp_path: Path):
    # this is exactly the mistake that happens in practice: putting the
    # quarantine VLAN's NAME into the numeric id list
    with pytest.raises(ConfigError, match="excluded_vlan_names"):
        load_config(_write(tmp_path, """
excluded_vlans: [1, quarantaine]
"""))


NO_FABRIC = """
switches: []
"""


def test_no_fabric_makes_dvr_and_conventions_optional(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text("excluded_vlan_names: [\"quarant*\"]\n")
    # default (require_fabric=True) still demands a fabric...
    with pytest.raises(ConfigError):
        load_config(path)
    # ...but --no-fabric mode does not
    cfg = load_config(path, require_fabric=False)
    assert cfg.dvr_controllers == []
    assert cfg.isid_offsets == []
    assert cfg.isid_explicit == {}
    assert cfg.excluded_vlan_names == ["quarant*"]


# ------------------- default inventory / commands / console server ----------

def test_config_inventory_key_is_relative_to_the_config_file(tmp_path):
    cfg_dir = tmp_path / "deploy"
    cfg_dir.mkdir()
    cfg_path = cfg_dir / "config.yaml"
    cfg_path.write_text("inventory: switches-prod.yaml\n")
    cfg = load_config(cfg_path, require_fabric=False)
    assert cfg.inventory == cfg_dir / "switches-prod.yaml"
    assert default_inventory(cfg) == cfg_dir / "switches-prod.yaml"


def test_default_inventory_falls_back_to_switches_yaml_beside_the_config(tmp_path,
                                                                          monkeypatch):
    cfg_dir = tmp_path / "deploy"
    cfg_dir.mkdir()
    cfg_path = cfg_dir / "config.yaml"
    cfg_path.write_text("excluded_vlans: [1]\n")
    cfg = load_config(cfg_path, require_fabric=False)
    assert default_inventory(cfg) is None          # nothing to find
    # a switches.yaml in the working directory is NOT it: the tool is run from
    # anywhere on the server (switch_migrator.paths)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "switches.yaml").write_text("switches: []\n")
    assert default_inventory(cfg) is None
    (cfg_dir / "switches.yaml").write_text("switches: []\n")
    assert default_inventory(cfg) == cfg_dir / "switches.yaml"


def test_command_overrides_must_stay_read_only(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("commands:\n  'show mlt': 'reset'\n")
    with pytest.raises(ConfigError, match="read-only"):
        load_config(cfg_path, require_fabric=False)
    cfg_path.write_text("commands:\n  'show mlt': 'show mlt all'\n")
    cfg = load_config(cfg_path, require_fabric=False)
    assert cfg.command_overrides == {"show mlt": "show mlt all"}


def test_console_server_settings_resolve_both_flavors(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "console_server:\n"
        "  host: tsserver\n"
        "  username_template: '{username}:70{port}'\n")
    cfg = load_config(cfg_path, require_fabric=False)
    assert cfg.console_server.configured
    # Avocent-style: the line rides in the username, TCP port stays 22
    assert cfg.console_server.resolve("admin", "03") == ("admin:7003", 22)

    cfg_path.write_text(
        "console_server:\n"
        "  host: tsserver\n"
        "  tcp_port_template: '70{port}'\n")
    cfg = load_config(cfg_path, require_fabric=False)
    # OpenGear-style: one TCP port per line, username unchanged
    assert cfg.console_server.resolve("admin", "03") == ("admin", 7003)


def test_inventory_console_line_is_read(tmp_path):
    inv = tmp_path / "inv.yaml"
    inv.write_text("switches:\n"
                   "  - name: sw-1\n    platform: ers\n    console: 12\n"
                   "  - name: sw-2\n    platform: voss\n")
    targets = load_inventory(inv)
    assert targets[0].console == "12"
    assert targets[1].console == ""


def test_management_switches_match_by_name_pattern(tmp_path: Path):
    cfg = load_config(_write(tmp_path, "management_switches: ['*-oob-*', 'MGMT*']\n"))
    assert cfg.is_management_switch("dc2-oob-01")
    assert cfg.is_management_switch("mgmt-e12")          # case does not matter
    assert not cfg.is_management_switch("dc2-e12-fe01a")


def test_without_management_switches_no_switch_is_one(tmp_path: Path):
    assert not load_config(_write(tmp_path, "")).is_management_switch("dc2-oob-01")


def test_plan_media_maps_port_ranges_to_cages(tmp_path: Path):
    cfg = load_config(_write(tmp_path, "plan:\n  ports: 52\n  uplinks: 4\n  media:\n"
                                       "    rj45: 1-24\n"
                                       "    SFP: ['25-40', 41, '42-48, 49-52']\n"))
    assert cfg.plan.media[1] == cfg.plan.media[24] == "rj45"
    assert cfg.plan.media[25] == cfg.plan.media[52] == "sfp"
    assert len(cfg.plan.media) == 52
    assert load_config(_write(tmp_path, "plan:\n  ports: 52\n")).plan.media == {}


@pytest.mark.parametrize(("media", "message"), [
    ("{rj45: 1-24, sfp: 20-48}", "port 20 as both rj45 and sfp"),
    ("{qsfp: 49-52}", "only rj45 and sfp"),
    ("{rj45: 1-x}", "'1-x' is not a port number"),
    ("{rj45: 24-1}", "bad range '24-1'"),
    ("1-24", "must map rj45/sfp"),
])
def test_plan_media_mistakes_are_named(tmp_path: Path, media: str, message: str):
    with pytest.raises(ConfigError, match=re.escape(message)):
        load_config(_write(tmp_path, f"plan:\n  media: {media}\n"))


def test_a_mistyped_console_template_is_a_config_error_not_a_dead_run(tmp_path):
    """`resolve()` formats these at connect time with no guard, and
    `collect_one_switch` catches per device so one bad box cannot kill a run -
    so a typo'd field made EVERY switch come back unreachable with
    `unexpected connect error: KeyError: 'user'`, which reads like a network
    fault and arrives after a full run's wait."""
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "console_server:\n"
        "  host: tsserver\n"
        "  username_template: '{user}:70{port}'\n")       # {username}, not {user}
    with pytest.raises(ConfigError) as caught:
        load_config(cfg_path, require_fabric=False)
    assert "username_template" in str(caught.value)
    assert "{username}" in str(caught.value)


def test_a_console_port_template_that_is_not_a_number_is_a_config_error(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "console_server:\n"
        "  host: tsserver\n"
        "  tcp_port_template: 'port-{port}'\n")
    with pytest.raises(ConfigError) as caught:
        load_config(cfg_path, require_fabric=False)
    assert "does not make a TCP port number" in str(caught.value)


def test_how_old_a_snapshot_may_get_is_configurable(tmp_path: Path):
    """C4.5: the warning's threshold is the estate's change cycle, not ours.
    `0` turns it off - a site that re-collects for every window does not need
    telling, and a warning nobody needs is one more line to learn to skip."""
    assert load_config(_write(tmp_path, "")).snapshot_stale_days == STALE_AFTER_DAYS
    assert load_config(_write(tmp_path, "snapshot_stale_days: 14\n")
                       ).snapshot_stale_days == 14
    assert load_config(_write(tmp_path, "snapshot_stale_days: 0\n")
                       ).snapshot_stale_days == 0
    # a negative number is somebody meaning 'off', not every snapshot warning
    assert load_config(_write(tmp_path, "snapshot_stale_days: -1\n")
                       ).snapshot_stale_days == 0
