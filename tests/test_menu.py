"""Interactive menu: session model, target selection, output actions."""

import csv
import io
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from rich.console import Console

import switch_migrator.menu as menu_mod
from captures import capture_set, needs
from mac_check_samples import FE_LAB2, FE_LAB6
from switch_migrator import connection as C
from switch_migrator import menu as M
from switch_migrator import paths
from switch_migrator import profiles as profiles_mod
from switch_migrator.collectors.switch import Reads
from switch_migrator.config import Credentials, load_config, load_inventory

FIXTURES = Path(__file__).parent / "fixtures"


INVENTORY_SWITCHES = 2    # the env fixture's inventory names two switches
PROMPTS_TO_QUIT = 2       # the aborted prompt, then the one that quits


class ScriptedConsole(Console):
    """A Console whose input() replays a scripted list of answers."""

    def __init__(self, answers):
        super().__init__(file=io.StringIO(), force_terminal=False)
        self._answers = list(answers)
        self.asked = []

    def input(self, prompt="", **kw):
        self.asked.append(str(prompt))
        if not self._answers:
            raise EOFError("script exhausted")
        return self._answers.pop(0)


@pytest.fixture
def env(tmp_path):
    """A config + inventory + offline capture dir the menu can work on."""
    raw = tmp_path / "raw"
    raw.mkdir()
    shutil.copytree(capture_set("voss_prod") / "gx-11-s72-p1-priv", raw / "sw-voss")
    shutil.copytree(FIXTURES / "ers", raw / "sw-ers")
    (raw / "sw-voss" / "show_mac_address_table.txt").write_text(
        "VLAN  STATUS   MAC-ADDRESS       INTERFACE\n"
        "695   learned  00:11:22:00:00:01 Port-1/7\n")
    shutil.copy(FIXTURES / "voss" / "show_running_config.txt",
                raw / "sw-voss" / "show_running_config.txt")
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text('excluded_vlan_names: ["quarant*"]\n')
    inv = tmp_path / "inv.yaml"
    inv.write_text("switches:\n"
                   "  - name: sw-voss\n    platform: voss\n"
                   "  - name: sw-ers\n    platform: ers\n")
    return tmp_path, cfg_path, inv, raw


def _session(env):
    tmp, cfg_path, inv, raw = env
    s = M.Session(config_path=cfg_path,
                  cfg=load_config(cfg_path, require_fabric=False),
                  inventory_path=inv, output_dir=tmp / "out", offline_dir=raw)
    s.all_targets = load_inventory(inv)
    s.selected = list(s.all_targets)
    return s


def _offline_creds(s, console):
    return Credentials("offline", "offline"), Credentials("offline", "offline")


# ------------------------------ session ------------------------------------

def test_menu_opens_without_fabric_config(env, monkeypatch):
    # a config with no dvr_controllers/isid_conventions must not block the menu
    tmp, cfg_path, inv, _raw = env
    console = ScriptedConsole(["0"])          # straight to quit
    rc = M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out"), console=console,
                    creds_fn=_offline_creds)
    assert rc == 0


def test_the_session_builds_the_same_collect_options_as_the_cli(env):
    """The menu drives the same workflow as the flags; its session carries how
    the devices are reached (offline replay, raw capture)."""
    s = _session(env)
    s.save_raw = True
    opts = s.collect_options(migration_sheets=True)
    assert opts.offline == s.offline_dir
    assert opts.raw_dir == s.output_dir / "raw"
    assert opts.reads == Reads(config=True, macs=True, keep_config=False)


# ------------------------------ selection ----------------------------------

def test_select_subset_by_number(env):
    s = _session(env)
    console = ScriptedConsole(["2"])          # keep only the second switch
    M.action_select(s, console)
    assert [t.name for t in s.selected] == ["sw-ers"]


def test_select_range_and_all(env):
    s = _session(env)
    M.action_select(s, ScriptedConsole(["1-2"]))
    assert len(s.selected) == INVENTORY_SWITCHES
    M.action_select(s, ScriptedConsole(["all"]))
    assert len(s.selected) == INVENTORY_SWITCHES


def test_select_ignores_bad_input_without_crashing(env):
    s = _session(env)
    M.action_select(s, ScriptedConsole(["9,abc"]))
    assert len(s.selected) == INVENTORY_SWITCHES   # unchanged, nothing valid picked


# ------------------------------ collect + outputs --------------------------

def test_collect_once_then_multiple_outputs(env):
    s = _session(env)
    # collect: (no fabric question - config has no DvRs), config? n, macs? y
    M.action_collect(s, ScriptedConsole(["n", "y"]), _offline_creds)
    assert s.has_data
    assert len(s.audits) == INVENTORY_SWITCHES
    # the MAC/migration-sheet collection reads the running-config for its
    # tagging, but declining the config extract means the text is not kept -
    # so the session must not claim to have it
    assert s.collected_macs
    assert not s.collected_config
    collected_at = s.collected_at

    # two different outputs from the SAME collected data - no re-collection
    M.action_inventory(s, ScriptedConsole([]))
    M.action_sheets(s, ScriptedConsole(["new-01"]), _offline_creds)
    assert s.collected_at == collected_at

    out = s.output_dir
    assert list(out.glob("inventory-report-*.xlsx"))
    assert list(out.glob("migration-sheets-*.xlsx"))
    assert list(out.glob("migration-commands-*.txt"))


def test_audit_refuses_without_fabric_data(env):
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    assert not s.collected_fabric
    M.action_audit(s, ScriptedConsole([]))
    # nothing written: the audit needs fabric data it doesn't have
    assert not list(s.output_dir.glob("migration-audit-*.xlsx"))


def test_config_extract_refuses_without_running_config(env):
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    M.action_config(s, ScriptedConsole([]))
    assert not (s.output_dir / "config").exists()


def test_config_extract_writes_when_running_config_present(env):
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["y", "n"]), _offline_creds)  # config yes
    assert s.collected_config
    M.action_config(s, ScriptedConsole([]))
    assert (s.output_dir / "config" / "old-1to1" / "sw-voss.cfg").is_file()


def test_settings_change_one_at_a_time(env):
    """The settings menu changes exactly the setting that was picked - a
    crash (or an abort) mid-way can no longer lose every other answer."""
    tmp, _cfg_path, _inv, raw = env
    s = _session(env)
    console = ScriptedConsole([
        "1", str(tmp / "other"),                        # output dir
        "4", "y",                                       # manifest on
        "6", "y", "Frankfurt=gx-11,gx-12; Munich=mu-01",  # split + groups
        "8", "new-99",                                  # new switch
        "",                                             # back to the menu
    ])
    M.action_settings(s, console)
    assert s.output_dir == tmp / "other"
    assert s.offline_dir == raw               # untouched: still the replay dir
    assert s.write_manifest
    assert s.split_by_location
    assert s.location_groups == {"Frankfurt": ["gx-11", "gx-12"],
                                 "Munich": ["mu-01"]}
    assert s.new_switch == "new-99"


def test_settings_keeps_the_config_groups_when_none_are_typed(env):
    _tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_settings(s, ScriptedConsole(["6", "y", "", ""]))
    assert s.split_by_location
    assert s.location_groups == {}


def test_settings_rejects_a_mistyped_group_rather_than_scattering_ports(env):
    _tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_settings(s, ScriptedConsole(["6", "y", "Frankfurt gx-11", ""]))
    assert s.location_groups == {}      # fell back to the config, not a half-group


def test_x_aborts_an_action_at_any_prompt(env):
    s = _session(env)
    with pytest.raises(M.Abort):
        M.action_settings(s, ScriptedConsole(["1", "x"]))
    with pytest.raises(M.Abort):
        M.action_generate_mlt(s, ScriptedConsole(["x"]))


def test_blank_at_the_main_menu_redisplays_instead_of_quitting(env):
    tmp, cfg_path, inv, _raw = env
    console = ScriptedConsole(["", "", "0"])   # two stray Enters, then quit
    rc = M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out"), console=console,
                    creds_fn=_offline_creds)
    assert rc == 0
    # all three answers were consumed: blank never quit the menu early
    assert not console._answers


# ------------------------- snapshot & dry run -------------------------------

def test_snapshot_save_then_load_restores_the_session(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "y"]), _offline_creds)
    before = [(a.name, len(a.ports), len(a.mlts)) for a in s.audits]
    assert before

    snap = tmp / "snap.json"
    M.action_snapshot(s, ScriptedConsole(["1", str(snap)]))
    assert snap.is_file()

    fresh = _session(env)
    assert not fresh.has_data
    M.action_snapshot(fresh, ScriptedConsole([str(snap)]))
    assert [(a.name, len(a.ports), len(a.mlts)) for a in fresh.audits] == before
    assert fresh.loaded_from == snap
    assert fresh.collected_macs                 # MAC collection is remembered


def test_the_menu_says_when_the_snapshot_it_loads_has_gone_stale(env):
    """The same warning the CLI prints (D41). The menu is where a snapshot is
    most likely to be re-opened weeks later - it is the surface somebody uses
    when they are not sure what they have."""
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "y"]), _offline_creds)
    snap = tmp / "old.json"
    M.action_snapshot(s, ScriptedConsole(["1", str(snap)]))
    aged = json.loads(snap.read_text())
    aged["created"] = (datetime.now() - timedelta(days=40)).isoformat(
        timespec="seconds")
    snap.write_text(json.dumps(aged))

    console = ScriptedConsole([str(snap)])
    M.action_snapshot(_session(env), console)

    printed = console.file.getvalue()
    assert "40 days old" in printed
    assert "--changes-since" in printed


def test_reports_from_a_loaded_snapshot_need_no_devices(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "y"]), _offline_creds)
    snap = tmp / "snap.json"
    M.action_snapshot(s, ScriptedConsole(["1", str(snap)]))

    fresh = _session(env)
    fresh.offline_dir = None                    # no replay dir, no SSH, nothing
    M.action_snapshot(fresh, ScriptedConsole([str(snap)]))
    fresh.new_switch = "new-01"
    M.action_sheets(fresh, ScriptedConsole([]), _offline_creds)
    assert list((tmp / "out").glob("migration-sheets-*.xlsx"))


def test_loading_a_bad_snapshot_keeps_the_session_intact(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    kept = list(s.audits)
    bad = tmp / "bad.json"
    bad.write_text("{}")
    M.action_snapshot(s, ScriptedConsole(["2", str(bad)]))
    assert s.audits == kept
    assert s.loaded_from is None


def test_dry_run_action_sends_nothing(env):
    s = _session(env)
    console = ScriptedConsole(["n", "y"])       # no running-config, yes MACs
    M.action_dry_run(s, console)
    assert not s.has_data                       # a preview is not a collection


def test_manifest_is_written_when_enabled(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    s.write_manifest = True
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    manifests = list((tmp / "out").glob("manifest-*.json"))
    assert len(manifests) == 1
    data = json.loads(manifests[0].read_text())
    assert data["totals"]["switches"] == INVENTORY_SWITCHES
    assert data["switches"][0]["commands"]["sent"] > 0


# ------------------- health / MLT blocks / verification ---------------------

def test_health_action_writes_a_report_and_needs_no_devices(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    s.offline_dir = None                        # nothing left to talk to
    M.action_health(s, ScriptedConsole([]))
    assert list((tmp / "out").glob("health-check-*.xlsx"))


def test_generate_mlt_action_writes_blocks(env, tmp_path):
    tmp, _cfg_path, _inv, _raw = env
    sheet = tmp / "cabling.csv"
    with sheet.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Old switch", "Old port", "NEW switch", "NEW port",
                    "MLT ID", "MLT name", "Type"])
        w.writerow(["gx-01", "1/1", "leaf-01", "1/1", "35", "srv-lag", "mlt"])
        w.writerow(["gx-01", "1/2", "leaf-01", "1/2", "35", "srv-lag", "mlt"])
    s = _session(env)
    M.action_generate_mlt(s, ScriptedConsole([str(sheet), "y"]))
    out = (tmp / "out" / "config" / "mlt-blocks.cfg").read_text()
    assert 'mlt 35 enable name "f101"' in out    # the standard's name, not srv-lag
    assert "mlt 35 member 1/1,1/2" in out
    assert "smlt" in out


def test_generate_mlt_action_reports_a_bad_sheet(env):
    tmp, _cfg_path, _inv, _raw = env
    bad = tmp / "notasheet.csv"
    bad.write_text("a,b\n1,2\n")
    s = _session(env)
    M.action_generate_mlt(s, ScriptedConsole([str(bad)]))
    assert not (tmp / "out" / "config" / "mlt-blocks.cfg").exists()


def test_verify_action_collects_the_switches_the_sheet_names(env):
    tmp, _cfg_path, _inv, _raw = env
    sheet = tmp / "cabling.csv"
    with sheet.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Old switch", "Old port", "NEW switch", "NEW port",
                    "Port ID"])
        # 'sw-voss' is the offline capture, so it stands in for the new switch
        w.writerow(["old-01", "1/7", "sw-voss", "1/1", "P0001"])
    s = _session(env)
    M.action_verify(s, ScriptedConsole([str(sheet)]), _offline_creds)
    assert list((tmp / "out").glob("verification-*.xlsx"))


@needs("mac-check")
def test_mac_compare_action_compares_two_folders_without_ssh(env):
    """Option `c`: the MAC comparison on folders that already exist (D14). The
    session is empty and no credential function is passed - it must not need
    either."""
    tmp, _cfg_path, _inv, _raw = env
    console = ScriptedConsole([str(FE_LAB2), str(FE_LAB6), ""])   # before, after, no sheet
    M.action_mac_compare(_session(env), console)

    text = list((tmp / "out").glob("mac-check-*.txt"))
    assert len(text) == 1
    assert list((tmp / "out").glob("mac-check-*.json"))
    assert "edge MACs" in console.file.getvalue()


@needs("mac-check")
def test_mac_compare_action_takes_the_sheet_as_the_port_map(env):
    tmp, _cfg_path, _inv, _raw = env
    sheet = tmp / "cabling.csv"
    with sheet.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Old switch", "Old port", "NEW switch", "NEW port", "Port ID"])
        w.writerow(["fe-01", "1/1", "fe-02", "1/1", "P0001"])
    console = ScriptedConsole([str(FE_LAB2), str(FE_LAB6), str(sheet)])
    M.action_mac_compare(_session(env), console)

    assert "Port map: 1 moved link(s)" in console.file.getvalue()
    assert list((tmp / "out").glob("mac-check-*.txt"))


@needs("mac-check")
def test_mac_compare_action_names_a_folder_that_is_not_there(env):
    tmp, _cfg_path, _inv, _raw = env
    console = ScriptedConsole([str(tmp / "nope"), str(FE_LAB6), ""])
    M.action_mac_compare(_session(env), console)

    assert "No such folder" in console.file.getvalue()
    assert not list((tmp / "out").glob("mac-check-*"))


# ------------------- auto-snapshot, pre-flight, profiles ---------------------

def test_collect_auto_saves_a_snapshot(env):
    """Crash insurance: the expensive collection lands on disk immediately,
    timestamped, without being asked for."""
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    snaps = list((tmp / "out" / "snapshots").glob("snapshot-*.json"))
    assert len(snaps) == 1


def test_snapshot_can_be_loaded_by_number(env):
    _tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "y"]), _offline_creds)
    fresh = _session(env)
    assert not fresh.has_data
    # option 8 lists the auto-saved snapshot; '1' picks the newest
    M.action_snapshot(fresh, ScriptedConsole(["1"]))
    assert fresh.has_data
    assert fresh.collected_macs


def test_auto_snapshot_can_be_turned_off(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    s.auto_snapshot = False
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    assert not (tmp / "out" / "snapshots").exists()


def test_preflight_offline_session_skips_the_check(env, monkeypatch):
    s = _session(env)                              # offline_dir is set

    def boom(*a, **k):
        raise AssertionError("must not be called offline")

    monkeypatch.setattr(C, "quick_auth_check", boom)
    creds = Credentials("u", "p")
    assert M._preflight_credentials(s, ScriptedConsole([]), creds) is creds


def test_preflight_lets_wrong_credentials_be_corrected(env, monkeypatch):
    s = _session(env)
    s.offline_dir = None                           # live SSH session
    results = iter(["auth", None])                 # refused, then accepted
    seen = []

    def fake_check(host, creds, ssh):
        seen.append((host, creds.username, creds.password))
        return next(results)

    monkeypatch.setattr(C, "quick_auth_check", fake_check)
    console = ScriptedConsole(["admin2", "pw2"])   # corrected username + password
    out = M._preflight_credentials(s, console, Credentials("admin", "pw"))
    assert out == Credentials("admin2", "pw2")
    assert seen[0][1] == "admin"
    assert seen[1][1] == "admin2"


def test_preflight_unreachable_is_a_warning_not_a_verdict(env, monkeypatch):
    s = _session(env)
    s.offline_dir = None
    monkeypatch.setattr(C, "quick_auth_check",
                        lambda *a, **k: "SSHException: timed out")
    creds = Credentials("admin", "pw")
    # continue? -> yes
    assert M._preflight_credentials(s, ScriptedConsole(["y"]), creds) is creds
    # continue? -> no
    assert M._preflight_credentials(s, ScriptedConsole(["n"]), creds) is None


def test_profiles_save_then_load_into_a_fresh_session(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    s.profiles_path = tmp / "profiles.yaml"
    s.new_switch = "leaf-a-01"
    s.save_raw = True
    M.action_profiles(s, ScriptedConsole(["2", "site-a"]))
    assert (tmp / "profiles.yaml").is_file()

    fresh = _session(env)
    fresh.profiles_path = tmp / "profiles.yaml"
    assert fresh.new_switch == ""
    M.action_profiles(fresh, ScriptedConsole(["1", "site-a"]))
    assert fresh.new_switch == "leaf-a-01"
    assert fresh.save_raw
    # loading only SET values - the session stays fully changeable
    fresh.new_switch = "changed-later"
    assert fresh.new_switch == "changed-later"


# ------------------------------ getting out again --------------------------

class _InterruptingConsole(ScriptedConsole):
    """A console whose input() raises KeyboardInterrupt, like a real Ctrl-C."""

    def __init__(self, times=3):
        super().__init__([])
        self.times = times
        self.count = 0

    def input(self, prompt="", **kw):
        self.count += 1
        if self.count <= self.times:
            raise KeyboardInterrupt
        raise EOFError("script exhausted")


def test_ctrl_c_at_the_main_menu_quits(env):
    """Ctrl-C at the menu prompt used to be swallowed and the loop continued,
    so there was no way out of the program short of SIGKILL."""
    tmp, cfg_path, inv, _raw = env
    console = _InterruptingConsole()
    rc = M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out"), console=console,
                    creds_fn=_offline_creds)
    assert rc == 0
    assert console.count == 1, "it should quit on the first Ctrl-C, not loop"


def test_x_at_the_main_menu_still_just_reshows_it(env):
    """'x' abandons an action; at the menu there is no action, so it redraws -
    only Ctrl-C means quit."""
    tmp, cfg_path, inv, _raw = env
    console = ScriptedConsole(["x", "0"])
    assert M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out"), console=console,
                      creds_fn=_offline_creds) == 0
    assert len(console.asked) == PROMPTS_TO_QUIT


def test_ctrl_c_inside_an_action_returns_to_the_menu(env):
    """Ctrl-C at a prompt WITHIN an action keeps its documented meaning."""

    class _OneInterrupt(ScriptedConsole):
        def input(self, prompt="", **kw):
            self.asked.append(str(prompt))
            raise KeyboardInterrupt

    with pytest.raises(M.Abort):
        M._ask(_OneInterrupt([]), "Choose")


# ------------------------------ profiles ------------------------------------

def test_menu_applies_a_named_profile(env, tmp_path):
    """`--menu --profile X` used to ignore the profile entirely."""
    tmp, cfg_path, inv, _raw = env
    profiles = tmp / "profiles.yaml"
    profiles.write_text(
        "profiles:\n"
        "  site-a:\n"
        f"    output_dir: {tmp / 'site-a-out'}\n"
        "    new_switch: leaf-a-01\n"
        "    split_by_location: true\n")

    seen = {}

    def _capture(s, console):
        seen["output_dir"] = s.output_dir
        seen["new_switch"] = s.new_switch
        seen["split"] = s.split_by_location
        raise M.Abort()

    original = menu_mod.action_select
    menu_mod.action_select = _capture
    try:
        M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out", profile="site-a",
                               profiles_file=profiles),
                   console=ScriptedConsole(["1", "0"]), creds_fn=_offline_creds)
    finally:
        menu_mod.action_select = original

    assert seen["output_dir"] == tmp / "site-a-out"
    assert seen["new_switch"] == "leaf-a-01"
    assert seen["split"] is True


class _RecordingConsole(ScriptedConsole):
    """A scripted console that also keeps what was printed."""

    def __init__(self, answers):
        Console.__init__(self, record=True, width=200,
                         file=io.StringIO(), force_terminal=False)
        self._answers = list(answers)
        self.asked = []


def test_menu_says_so_when_the_named_profile_is_missing(env):
    tmp, cfg_path, inv, _raw = env
    console = _RecordingConsole(["0"])
    rc = M.run_menu(M.MenuStart(cfg_path, inv, tmp / "out", profile="nope",
                                profiles_file=tmp / "profiles.yaml"), console=console,
                    creds_fn=_offline_creds)
    assert rc == 0
    assert "No profile 'nope'" in console.export_text()


def test_the_panel_shows_the_home_once_and_file_names_after_it(tmp_path,
                                                               monkeypatch):
    """Nothing is relative to the working directory any more (paths.py), so the
    panel would wrap three absolute paths into unreadable thirds."""
    home = tmp_path / "home"
    (home / "deep").mkdir(parents=True)
    monkeypatch.setenv(paths.HOME_ENV, str(home))

    assert M._short(home / "config.yaml") == "config.yaml"
    assert M._short(home / "deep" / "switches.yaml") == "deep/switches.yaml"

    # outside the home: '~' where it helps, the plain path otherwise
    monkeypatch.setattr(M.Path, "home", classmethod(lambda _cls: tmp_path / "me"))
    assert M._short(tmp_path / "me" / "sheets" / "x.xlsx") == "~/sheets/x.xlsx"
    assert M._short(Path("/srv/other/x.xlsx")) == "/srv/other/x.xlsx"


# ------------------------- the checks around the change ----------------------

def test_new_switch_check_before_the_paste_reads_the_named_switch(env):
    """Option k, before: the generated file names the switch to read (here the
    offline 'sw-voss' stands in for a new switch); a port it does not have is
    refused at the desk, not on the night."""
    tmp, _cfg_path, _inv, _raw = env
    new = tmp / "new"
    new.mkdir()
    (new / "sw-voss.cfg").write_text("interface GigabitEthernet 9/99\nflex-uni enable\nexit\n")
    s = _session(env)
    console = ScriptedConsole(["b", str(new)])
    M.action_new_switch_check(s, console, _offline_creds)
    assert list((tmp / "out").glob("preflight-*.xlsx"))
    assert "does not exist on this switch" in console.file.getvalue()


def test_new_switch_check_after_the_paste_lists_what_is_missing(env):
    tmp, _cfg_path, _inv, _raw = env
    new = tmp / "new"
    new.mkdir()
    (new / "sw-voss.cfg").write_text("i-sid 2500695 elan\nc-vid 999 port 1/4\nexit\n")
    s = _session(env)
    console = ScriptedConsole(["a", str(new)])
    M.action_new_switch_check(s, console, _offline_creds)
    assert list((tmp / "out").glob("config-check-*.xlsx"))
    assert "c-vid 999 port 1/4" in console.file.getvalue()


def test_changes_since_plan_compares_the_session_with_a_snapshot(env):
    tmp, _cfg_path, _inv, _raw = env
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["n", "n"]), _offline_creds)
    plan = sorted((tmp / "out").rglob("snapshot-*.json"))[0]
    up = next(p for p in s.audits[0].ports if not p.oper_up)
    up.oper_up = True                                 # a server patched in since
    console = ScriptedConsole([str(plan)])
    M.action_changes(s, console)
    assert list((tmp / "out").glob("changes-since-plan-*.xlsx"))
    assert "port came up" in console.file.getvalue()


def test_anonymise_action_makes_a_safe_copy(env):
    tmp, _cfg_path, _inv, raw = env
    s = _session(env)
    M.action_anonymize(s, ScriptedConsole([str(raw), str(tmp / "safe")]))
    assert (tmp / "safe").is_dir()
    assert "sw-voss" not in "".join(p.name for p in (tmp / "safe").iterdir())


def test_everything_plans_like_option_5_does(env):
    """Option 7 is "run 3-6 in one go". It asked for "the NEW switch"
    (singular) and never offered a plan, so it wrote sheets with empty NEW
    columns and none of `config/new/*.cfg` - its largest output - which is
    strictly less than option 5 under a name that promises more."""
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["y", "y"]), _offline_creds)
    # new switches, no AixBOMS export, plan? yes, 28 ports, 4 uplinks, no pins,
    # not already in service
    M.action_everything(s, ScriptedConsole(["leaf-a,leaf-b", "", "y", "28", "4",
                                            "", "n"]),
                        _offline_creds)
    out = s.output_dir
    assert list(out.glob("migration-full-*.xlsx"))
    assert sorted(p.name for p in (out / "config" / "new").glob("*.cfg")) == \
        ["leaf-a.cfg", "leaf-b.cfg"]


# ------------------------------ AixBOMS ------------------------------------

def _export(path: Path, switch: str = "sw-voss") -> Path:
    """A small AixBOMS export of the env fixture's VOSS switch."""
    path.write_text(
        '"Id","Von Kind Id","Von Kind2 Id","Von Port","Von Port Patchkabel",'
        '"End Port Patchkabel","End Port","End Id","End Elternidentität",'
        '"End Elternidentität2"\n'
        f'"{switch}.dom","{switch}s01","","x07","","","SLOT","{switch}s01x07",'
        f'"{switch}s01","zx-09.ub04.r1"\n'
        f'"{switch}.dom","{switch}s01","{switch}s01x07","RX","501","601","TX1a",'
        f'"srv-doc.dom","zx-09.ue01",""\n'
        f'"{switch}.dom","{switch}s01","{switch}s01x07","TX","501","601","RX1a",'
        f'"srv-doc.dom","zx-09.ue01",""\n', encoding="utf-8")
    return path


def test_the_menu_offers_the_aixboms_export_and_keeps_it(env, tmp_path):
    """The menu is the default front end, so a feature only the CLI offers is
    a feature the engineer does not have. Asked once, kept for the session."""
    s = _session(env)
    export = _export(tmp_path / "export.csv")
    console = ScriptedConsole([str(export)])
    M._ask_aixboms(s, console)
    assert s.doc is not None
    assert len(s.doc.links) == 1
    assert s.doc.rack_of("sw-voss") == "zx-09.ub04"
    # and it is not asked for again unless the engineer says so
    again = ScriptedConsole(["n"])
    M._ask_aixboms(s, again)
    assert s.doc.source == "export.csv"


def test_a_blank_answer_leaves_the_session_without_documentation(env):
    s = _session(env)
    M._ask_aixboms(s, ScriptedConsole([""]))
    assert s.doc is None


def test_an_unreadable_export_is_reported_and_the_session_goes_on(env, tmp_path):
    """Unlike the CLI, where a named file that cannot be read stops the run,
    the menu is a conversation: say what is wrong and ask again next time."""
    bad = tmp_path / "bad.csv"
    bad.write_text("name,port\nsw,1/1\n", encoding="utf-8")
    s = _session(env)
    console = ScriptedConsole([str(bad)])
    M._ask_aixboms(s, console)
    assert s.doc is None
    assert "does not look like an AixBOMS" in console.file.getvalue()


def test_the_menus_sheets_carry_the_documentation(env, tmp_path):
    """End to end through the menu: option 5 with an export writes the
    reconciliation file and the documented name onto the Cabling tab."""
    s = _session(env)
    M.action_collect(s, ScriptedConsole(["y", "y"]), _offline_creds)
    s.doc = M.aixboms.read_exports([_export(tmp_path / "export.csv")],
                                   [t.name for t in s.selected])
    M.action_sheets(s, ScriptedConsole(["", "", "n"]), _offline_creds)
    written = next(s.output_dir.glob("aixboms-*.txt")).read_text()
    assert "sw-voss in zx-09.ub04" in written
    assert "srv-doc.dom" in written


def test_the_menu_saves_only_keys_a_profile_may_carry(env):
    """D47's live caller, pinned against the key list rather than read by eye.
    `_session_profile` builds its dict from a Session that holds a
    `Credentials` object - `_default_creds` is twenty lines below it."""
    s = _session(env)
    s.new_switch = "leaf-a-01"
    s.location_groups = {"Frankfurt": ["gx-11"]}

    assert set(M._session_profile(s)) <= profiles_mod.KNOWN_KEYS
