"""Configuration & inventory loading with validation.

Credentials never live in config files. They come from environment variables
(SM_USERNAME / SM_PASSWORD, optionally SM_DVR_USERNAME / SM_DVR_PASSWORD) or
from an interactive prompt.
"""

from __future__ import annotations

import fnmatch
import getpass
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from switch_migrator import paths, standard
from switch_migrator import snapshot as snapshot_mod
from switch_migrator.location import LocationRules
from switch_migrator.models import Platform

# -s NAME:PLATFORM[:HOST]
NAME_AND_PLATFORM = 2
HOST_PART = 2


class ConfigError(Exception):
    pass


@dataclass
class DvrTarget:
    name: str
    host: str


@dataclass
class SwitchTarget:
    name: str
    host: str
    platform: Platform
    # console-server line/port id. When set (and console_server is configured)
    # the tool reaches this switch through the terminal server instead of a
    # direct SSH to `host` - for boxes with no management IP yet.
    console: str = ""


@dataclass
class ConsoleServerSettings:
    """How to reach a switch's serial console through a terminal server.

    Only the mechanics live here; WHICH line a switch hangs off is the
    per-switch `console:` field in the inventory. Two common flavors, both
    template-driven so the exact scheme stays in the config:

    * username-embedded (Avocent-style `ssh user:7003@tsserver`):
        username_template: "{username}:70{port}"
    * TCP-port-per-line (OpenGear-style `ssh -p 3003 tsserver`):
        tcp_port_template: "30{port}"

    `{port}` is the switch's `console:` value; `{username}` the login name.
    """
    host: str = ""
    username_template: str = ""       # e.g. "{username}:70{port}"
    tcp_port_template: str = ""       # e.g. "70{port}" -> SSH TCP port
    device_type: str = "generic_termserver"   # netmiko terminal-server driver

    @property
    def configured(self) -> bool:
        return bool(self.host)

    def resolve(self, username: str, console: str) -> tuple[str, int]:
        """(login username, TCP port) for one console line."""
        user = username
        if self.username_template:
            user = self.username_template.format(username=username,
                                                 port=console)
        port = 22
        if self.tcp_port_template:
            port = int(self.tcp_port_template.format(port=console))
        return user, port


@dataclass
class SshSettings:
    conn_timeout: int = 20
    read_timeout: int = 60
    workers: int = 4
    retries: int = 1                # reconnect attempts after a connect failure
    # re-sends of a single command that died on a transport error (a stuck
    # pager, one dropped read). A command the DEVICE rejected is never retried
    # - that answer will not change.
    command_retries: int = 1
    # consecutive transport failures after which the session is abandoned
    max_transport_failures: int = 2
    legacy_algorithms: bool = True  # old ERS/BOSS kex/ciphers/host keys
    global_delay_factor: float = 1.0  # slow gear: raise to give reads more time
    default_enter: str | None = None  # e.g. "\r\n" for ERS/BOSS that ignore "\n"
    # advanced: paramiko disabled_algorithms, e.g. {"kex": ["curve25519-..."]}
    # to pin OUT a modern algorithm a device negotiates but implements badly
    disabled_algorithms: dict[str, list[str]] | None = None


@dataclass
class MacCheckSettings:
    """How --mac-watch re-reads the new switches (migration-check's `watch`).

    The first after snapshot always over-reports: a host that has not sent a frame
    since the cutover is in no MAC table yet. So the new switches are read again
    every `interval_seconds`, until every MAC is back, the number not back has not
    fallen for `stable_rounds` rounds, or `max_rounds` is reached.
    """
    interval_seconds: float = 120.0
    max_rounds: int = 15
    stable_rounds: int = 3


@dataclass
class VerifyWatchSettings:
    """How --verify-watch re-reads the new switches (`verify_watch:`).

    The first verification after a cutover always over-reports: a host that has
    not sent a frame yet has no MAC on its new port, and LLDP needs a cycle, so
    verify.py reports those as warns that turn into passes on their own. The
    pacing is its own, not the MAC check's: a link and its neighbour come back
    in under a minute, while a MAC table ages out over five.
    """
    interval_seconds: float = 60.0
    max_rounds: int = 10
    stable_rounds: int = 2


# The closing lines of a new UNI port, from the company standard (capture C6).
# They live in `standard.py` with the evidence and the two captures that
# disagree; re-exported here because `plan:` in config.yaml is their home and
# config.py is what reads it.
DEFAULT_PORT_LINES = standard.DEFAULT_PORT_LINES
DEFAULT_MLT_MEMBER_LINES = standard.DEFAULT_MLT_MEMBER_LINES


@dataclass
class PlanSettings:
    """The new switches a plan fills (`plan:` in config.yaml).

    `ports` is every port of the new model (1/1..1/<ports>); the last `uplinks` of
    them are the fabric uplinks and never planned (round 2, R1). Both have no
    default on purpose: a wrong guess plans servers onto uplink ports.
    `mlt_name` names new MLTs: {slot}, {port} (the first member) and {id}.
    `port_lines` close every new flex-UNI access port and `mlt_member_lines`
    every port that joins an MLT - the two hygiene sets of the company
    standard, which differ by `timeout 0` on the two guards (see `standard.py`).
    A command in either list that the CLI answers with a (y/n) question is
    followed by `y` in the generated file; nothing has to be written here.
    `auto_sense_off` prepends `no auto-sense enable` to every port the file
    touches. False by default: no production capture has that line and the data
    centre switches auto-sense off after ZTP, so it was three lines of noise per
    run of ports (see `mlt_generate.auto_sense_off`).
    `media` is for a model that mixes RJ45 and SFP ports: port number -> 'rj45'
    or 'sfp', so a fibre link is never planned onto a copper port. Empty: every
    access port takes any cable.
    """
    ports: int | None = None
    uplinks: int | None = None
    mlt_name: str = standard.DEFAULT_MLT_NAME
    port_lines: list[str] = field(default_factory=lambda: list(DEFAULT_PORT_LINES))
    mlt_member_lines: list[str] = field(
        default_factory=lambda: list(DEFAULT_MLT_MEMBER_LINES))
    auto_sense_off: bool = False
    media: dict[int, str] = field(default_factory=dict)


@dataclass
class Credentials:
    username: str
    password: str


# learned MACs kept per port unless config.yaml says otherwise
DEFAULT_MAC_CAP = 10


@dataclass
class Config:
    dvr_controllers: list[DvrTarget]
    core_switch_patterns: list[str]
    isid_offsets: list[int]
    isid_explicit: dict[int, int]
    excluded_vlans: set[int]
    excluded_vlan_names: list[str] = field(default_factory=list)
    # LLDP sysnames of DOWNSTREAM switches: planned like any other attachment,
    # but flagged so an engineer checks the port config by hand (R6). Globs,
    # the same mechanism as core_switch_patterns.
    downstream_switch_patterns: list[str] = field(default_factory=list)
    # a port down longer than this counts as unused (see usage.py)
    unused_after_days: int = 30
    # how old a loaded snapshot has to be before the tool says so; 0 turns the
    # warning off (snapshot.STALE_AFTER_DAYS has the reasoning)
    snapshot_stale_days: int = snapshot_mod.STALE_AFTER_DAYS
    # learned MACs kept per port for the migration sheets. Raise it on
    # server-heavy access ports, lower it on busy uplinks - the full count is
    # always reported as '(+N more)' regardless.
    mac_cap: int = DEFAULT_MAC_CAP
    # how switch names map to sites, and which sites share a cabling worksheet
    locations: LocationRules = field(default_factory=LocationRules)
    ssh: SshSettings = field(default_factory=SshSettings)
    # default inventory file, so a plain `switch-migrator` needs no -i;
    # resolved relative to the config file's own directory
    inventory: Path | None = None
    # the file this config was read from, so the inventory beside it can be
    # found from any working directory (paths.py)
    source: Path | None = None
    # per-command spelling overrides ({'show mlt': 'show mlt all', ...}),
    # applied at the runner - replacements are restricted to read-only
    # spellings so the tool's licence to run in a change window survives
    command_overrides: dict[str, str] = field(default_factory=dict)
    # optional terminal server for switches with a `console:` line
    console_server: ConsoleServerSettings = field(
        default_factory=ConsoleServerSettings)
    # --mac-watch pacing (the MAC check by migration-check)
    mac_check: MacCheckSettings = field(default_factory=MacCheckSettings)
    # --verify-watch pacing (re-verifying the moved links)
    verify_watch: VerifyWatchSettings = field(
        default_factory=VerifyWatchSettings)
    # the new switches a --plan fills
    plan: PlanSettings = field(default_factory=PlanSettings)
    # Management switches (globs on the switch name). The company standard
    # names no ports on a normal switch - only on a management switch do the
    # generated configs carry the port's name (the device on it).
    management_switches: list[str] = field(default_factory=list)

    def is_management_switch(self, name: str) -> bool:
        lowered = name.lower()
        return any(fnmatch.fnmatch(lowered, p.lower()) for p in self.management_switches)


def _require(data: dict[str, Any], key: str, path: Path) -> Any:
    if key not in data or data[key] in (None, [], {}):
        raise ConfigError(f"{path}: missing or empty required key '{key}'")
    return data[key]


def load_config(path: Path, require_fabric: bool = True) -> Config:
    """Load the config. With require_fabric=False (the --no-fabric report mode)
    the DvR controllers and I-SID conventions are optional: the tool only reads
    and reports per-switch state and never compares against a fabric.

    One loader per section below; each validates its own keys and names the
    file in every error.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        raise ConfigError(paths.missing_config(path)) from None
    except IsADirectoryError:
        raise ConfigError(f"{path} is a directory, not a config file") from None
    except OSError as exc:
        raise ConfigError(f"config file cannot be read: {path}: {exc}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")

    offsets, explicit = _isid_conventions(data, path, require_fabric)
    return Config(
        dvr_controllers=_dvr_controllers(data, path, require_fabric),
        core_switch_patterns=[str(p) for p in (data.get("core_switch_patterns") or [])],
        downstream_switch_patterns=[
            str(p) for p in (data.get("downstream_switch_patterns") or [])],
        isid_offsets=offsets,
        isid_explicit=explicit,
        excluded_vlans=_excluded_vlans(data, path),
        excluded_vlan_names=[str(p) for p in (data.get("excluded_vlan_names") or [])],
        unused_after_days=int(data.get("unused_after_days", 30)),
        snapshot_stale_days=max(0, int(data.get("snapshot_stale_days",
                                                snapshot_mod.STALE_AFTER_DAYS))),
        mac_cap=max(1, int(data.get("mac_cap", DEFAULT_MAC_CAP))),
        locations=_locations(data, path),
        ssh=_ssh(data, path),
        inventory=_inventory(data, path),
        command_overrides=_command_overrides(data, path),
        console_server=_console_server(data, path),
        mac_check=_mac_check(data, path),
        verify_watch=_verify_watch(data, path),
        plan=_plan(data, path),
        management_switches=_patterns(data, "management_switches", path),
        source=path,
    )


def _patterns(data: dict[str, Any], key: str, path: Path) -> list[str]:
    raw = data.get(key) or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raise ConfigError(f"{path}: '{key}' must be a list of name patterns, "
                          f"e.g. ['*-mgmt-*']")
    return [str(p) for p in raw]


def _section(data: dict[str, Any], key: str, path: Path, shape: str) -> dict[str, Any]:
    """A mapping-valued section, or {} when absent."""
    raw = data.get(key) or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: '{key}' must be a mapping with {shape}")
    return raw


def _dvr_controllers(data: dict[str, Any], path: Path, require_fabric: bool) -> list[DvrTarget]:
    entries = (_require(data, "dvr_controllers", path) if require_fabric
               else (data.get("dvr_controllers") or []))
    dvrs = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or "host" not in entry:
            raise ConfigError(f"{path}: dvr_controllers[{i}] needs at least 'host'")
        dvrs.append(DvrTarget(name=str(entry.get("name", entry["host"])),
                              host=str(entry["host"])))
    return dvrs


def _isid_conventions(data: dict[str, Any], path: Path,
                      require_fabric: bool) -> tuple[list[int], dict[int, int]]:
    conventions = data.get("isid_conventions") or {}
    offsets = [int(o) for o in (conventions.get("offsets") or [])]
    explicit = {int(k): int(v) for k, v in (conventions.get("explicit") or {}).items()}
    if require_fabric and not offsets and not explicit:
        raise ConfigError(
            f"{path}: isid_conventions must define at least one offset or explicit mapping"
        )
    return offsets, explicit


def _ssh(data: dict[str, Any], path: Path) -> SshSettings:
    raw = data.get("ssh") or {}
    disabled_algorithms = raw.get("disabled_algorithms")
    if disabled_algorithms is not None and not isinstance(disabled_algorithms, dict):
        raise ConfigError(
            f"{path}: ssh.disabled_algorithms must be a mapping like "
            f"{{kex: [...], ciphers: [...], keys: [...]}}")
    default_enter = raw.get("default_enter")
    return SshSettings(
        conn_timeout=int(raw.get("conn_timeout", 20)),
        read_timeout=int(raw.get("read_timeout", 60)),
        workers=max(1, int(raw.get("workers", 4))),
        retries=max(0, int(raw.get("retries", 1))),
        command_retries=max(0, int(raw.get("command_retries", 1))),
        max_transport_failures=max(1, int(raw.get("max_transport_failures", 2))),
        legacy_algorithms=bool(raw.get("legacy_algorithms", True)),
        global_delay_factor=float(raw.get("global_delay_factor", 1.0)),
        default_enter=str(default_enter) if default_enter else None,
        disabled_algorithms=disabled_algorithms,
    )


def _excluded_vlans(data: dict[str, Any], path: Path) -> set[int]:
    excluded: set[int] = set()
    for v in data.get("excluded_vlans") or []:
        try:
            excluded.add(int(v))
        except (TypeError, ValueError):
            raise ConfigError(
                f"{path}: excluded_vlans entry '{v}' is not a VLAN id - to "
                f"exclude VLANs by NAME (e.g. 'quarantaine') use the "
                f"excluded_vlan_names list instead") from None
    return excluded


def _locations(data: dict[str, Any], path: Path) -> LocationRules:
    loc = _section(data, "locations", path,
                   "'patterns', 'fallback_segments' and/or 'groups'")
    patterns = loc.get("patterns") or {}
    groups_raw = loc.get("groups") or {}
    if not isinstance(patterns, dict) or not isinstance(groups_raw, dict):
        raise ConfigError(f"{path}: locations.patterns and locations.groups "
                          f"must both be mappings")
    groups: dict[str, list[str]] = {}
    for name, value in groups_raw.items():
        members = [value] if isinstance(value, str) else value
        if not isinstance(members, list) or not members:
            raise ConfigError(
                f"{path}: locations.groups['{name}'] must be a non-empty list "
                f"of location names, e.g. ['Frankfurt DC1', 'Frankfurt DC2']")
        groups[str(name)] = [str(m) for m in members]
    return LocationRules(
        patterns={str(k): str(v) for k, v in patterns.items()},
        fallback_segments=max(1, int(loc.get("fallback_segments", 2))),
        groups=groups,
    )


def _inventory(data: dict[str, Any], path: Path) -> Path | None:
    raw = data.get("inventory")
    if not raw:
        return None
    inventory = Path(str(raw))
    # relative to the config file, so `-c deploy/config.yaml` works from any
    # working directory
    return inventory if inventory.is_absolute() else path.parent / inventory


# what would turn one override into two commands: a newline is sent to the
# device as a newline, and ';' chains commands on the CLIs that accept it. The
# read-only check looks at the START of the value, so anything that can carry a
# SECOND command past it has to be refused outright.
_COMMAND_CHAINS = ("\n", "\r", ";")


# The prefixes a command of ours may start with. `show` is the read itself;
# `enable` and `terminal`/`term` are the session setup every read needs.
_READ_ONLY_PREFIXES = ("show", "terminal", "term ", "enable")


def read_only_command(command: str, what: str = "a command") -> str:
    """`command`, stripped, once it is proved to be a single read-only command.

    The one gate the tool's read-only claim rests on, and both places a command
    can come from go through it: a `commands:` override in config.yaml, and
    `commands.toml`, the catalogue of what the code itself sends
    (`catalogue.py`). One rule, one message, one place to change it.
    """
    text = command.strip()
    if any(chain in text for chain in _COMMAND_CHAINS):
        raise ConfigError(
            f"{what} holds more than one command ({text!r}) - it must be a single "
            f"read-only command, so it may not contain a newline or ';'. Only the "
            f"first part is checked for being read-only; the rest would be sent "
            f"unchecked.")
    if not text.startswith(_READ_ONLY_PREFIXES):
        raise ConfigError(
            f"{what} = '{text}' is not a read-only command - it must start with "
            f"'show', 'terminal'/'term' or 'enable', because the tool's read-only "
            f"claim covers everything it sends")
    return text


def _command_overrides(data: dict[str, Any], path: Path) -> dict[str, str]:
    raw = data.get("commands") or {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: 'commands' must be a mapping of "
                          f"original -> replacement command")
    overrides: dict[str, str] = {}
    for original, replacement in raw.items():
        command = read_only_command(str(replacement),
                                    f"{path}: commands['{original}']")
        overrides[str(original).strip()] = command
    return overrides


def _console_server(data: dict[str, Any], path: Path) -> ConsoleServerSettings:
    raw = _section(data, "console_server", path,
                   "'host' and a username_template/tcp_port_template")
    settings = ConsoleServerSettings(
        host=str(raw.get("host") or ""),
        username_template=str(raw.get("username_template") or ""),
        tcp_port_template=str(raw.get("tcp_port_template") or ""),
        device_type=str(raw.get("device_type") or "generic_termserver"),
    )
    _check_console_templates(settings, path)
    return settings


def _check_console_templates(settings: ConsoleServerSettings, path: Path) -> None:
    """Render both templates once, here, where a config error belongs.

    `resolve()` formats them at connect time with no guard, so a mistyped field
    - `{user}` for `{username}`, `{prt}` for `{port}` - raised an uncaught
    `KeyError` inside `make_runner`. That is caught per device as "one bad
    device must not kill the run", so EVERY switch came back unreachable with
    `unexpected connect error: KeyError: 'user'` as the reason: a config typo
    wearing the clothes of a network fault, after a full run's wait.
    """
    try:
        settings.resolve("probe", "1")
    except (KeyError, IndexError) as error:
        raise ConfigError(
            f"{path}: console_server username_template/tcp_port_template uses "
            f"{error} - the fields are {{username}} and {{port}}") from None
    except ValueError as error:
        raise ConfigError(
            f"{path}: console_server tcp_port_template "
            f"{settings.tcp_port_template!r} does not make a TCP port number "
            f"({error})") from None


def _mac_check(data: dict[str, Any], path: Path) -> MacCheckSettings:
    raw = _section(data, "mac_check", path, "'interval', 'rounds' and/or 'stable'")
    try:
        settings = MacCheckSettings(
            interval_seconds=float(raw.get("interval", 120)),
            max_rounds=int(raw.get("rounds", 15)),
            stable_rounds=int(raw.get("stable", 3)),
        )
    except (TypeError, ValueError):
        raise ConfigError(f"{path}: mac_check interval/rounds/stable must be "
                          f"numbers") from None
    if (settings.interval_seconds < 0 or settings.max_rounds < 1
            or settings.stable_rounds < 1):
        raise ConfigError(f"{path}: mac_check needs interval >= 0, rounds >= 1 "
                          f"and stable >= 1")
    return settings


def _verify_watch(data: dict[str, Any], path: Path) -> VerifyWatchSettings:
    raw = _section(data, "verify_watch", path, "'interval', 'rounds' and/or 'stable'")
    try:
        settings = VerifyWatchSettings(
            interval_seconds=float(raw.get("interval", 60)),
            max_rounds=int(raw.get("rounds", 10)),
            stable_rounds=int(raw.get("stable", 2)),
        )
    except (TypeError, ValueError):
        raise ConfigError(f"{path}: verify_watch interval/rounds/stable must be "
                          f"numbers") from None
    if (settings.interval_seconds < 0 or settings.max_rounds < 1
            or settings.stable_rounds < 1):
        raise ConfigError(f"{path}: verify_watch needs interval >= 0, rounds >= 1 "
                          f"and stable >= 1")
    return settings


def _plan(data: dict[str, Any], path: Path) -> PlanSettings:
    raw = _section(data, "plan", path, "'ports', 'uplinks' and/or 'mlt_name'")
    try:
        settings = PlanSettings(
            ports=int(raw["ports"]) if raw.get("ports") is not None else None,
            uplinks=int(raw["uplinks"]) if raw.get("uplinks") is not None else None,
            mlt_name=str(raw.get("mlt_name") or standard.DEFAULT_MLT_NAME),
            port_lines=([str(x) for x in raw["port_lines"]]
                        if raw.get("port_lines") is not None
                        else list(DEFAULT_PORT_LINES)),
            mlt_member_lines=([str(x) for x in raw["mlt_member_lines"]]
                              if raw.get("mlt_member_lines") is not None
                              else list(DEFAULT_MLT_MEMBER_LINES)),
            auto_sense_off=bool(raw.get("auto_sense_off", False)),
        )
    except (TypeError, ValueError):
        raise ConfigError(f"{path}: plan ports/uplinks must be numbers") from None
    settings.media = _plan_media(raw.get("media"), path)
    return settings


# the cages a new port can have (plan.media); kept in step with models.RJ45/SFP
PLAN_MEDIA = ("rj45", "sfp")


def _plan_media(raw: Any, path: Path) -> dict[int, str]:
    """plan.media: {rj45: '1-24', sfp: '25-48'} -> {1: 'rj45', ..., 48: 'sfp'}.
    A range is '1-24', '1-12, 37-48', a number or a list of those."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: plan.media must map rj45/sfp to port ranges, "
                          f"e.g. {{rj45: '1-24', sfp: '25-48'}}")
    out: dict[int, str] = {}
    for name, ranges in raw.items():
        kind = str(name).strip().lower()
        if kind not in PLAN_MEDIA:
            raise ConfigError(f"{path}: plan.media '{kind}' - only "
                              f"{' and '.join(PLAN_MEDIA)} (an SFP cage of any speed is 'sfp')")
        for number in _port_numbers(ranges, path, kind):
            if out.get(number, kind) != kind:
                raise ConfigError(f"{path}: plan.media lists port {number} as "
                                  f"both {out[number]} and {kind}")
            out[number] = kind
    return out


def _port_numbers(raw: Any, path: Path, kind: str) -> list[int]:
    items = raw if isinstance(raw, list) else [raw]
    numbers: list[int] = []
    for item in items:
        for piece in str(item).split(","):
            part = piece.strip()
            low, _, high = part.partition("-")
            try:
                a, b = int(low), int(high or low)
            except ValueError:
                raise ConfigError(f"{path}: plan.media {kind}: '{part}' is not a "
                                  f"port number or range like 1-24") from None
            if a < 1 or b < a:
                raise ConfigError(f"{path}: plan.media {kind}: bad range '{part}'")
            numbers += range(a, b + 1)
    return numbers


def load_inventory(path: Path) -> list[SwitchTarget]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        raise ConfigError(f"inventory file not found: {path}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from None

    entries = data.get("switches") if isinstance(data, dict) else data
    if not entries:
        raise ConfigError(f"{path}: no switches defined")

    targets = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or "name" not in entry or "platform" not in entry:
            raise ConfigError(f"{path}: switches[{i}] needs 'name' and 'platform'")
        target = _make_target(str(entry["name"]), str(entry.get("host") or entry["name"]),
                              str(entry["platform"]), where=f"{path}: switches[{i}]")
        if entry.get("console") is not None:
            # console-server line for boxes with no management IP (yet);
            # needs the config's console_server section to take effect
            target.console = str(entry["console"]).strip()
        targets.append(target)
    return targets


def default_inventory(cfg: Config) -> Path | None:
    """The inventory to use when none is given: the config's `inventory:` key,
    else a `switches.yaml` next to the config file - never one in whatever
    directory the tool happened to be started from (paths.py)."""
    if cfg.inventory is not None:
        return cfg.inventory
    beside = (cfg.source.parent if cfg.source is not None
              else paths.home()) / paths.INVENTORY_NAME
    return beside if beside.is_file() else None


def parse_switch_arg(arg: str) -> SwitchTarget:
    """Parse a CLI -s argument: NAME:PLATFORM[:HOST]."""
    parts = arg.split(":")
    if len(parts) < NAME_AND_PLATFORM:
        raise ConfigError(f"-s '{arg}': expected NAME:PLATFORM[:HOST] (e.g. old-sw-01:ers)")
    name, platform = parts[0], parts[1]
    host = parts[HOST_PART] if len(parts) > HOST_PART else name
    return _make_target(name, host, platform, where=f"-s '{arg}'")


def _make_target(name: str, host: str, platform: str, where: str) -> SwitchTarget:
    try:
        plat = Platform(platform.strip().lower())
    except ValueError:
        raise ConfigError(f"{where}: platform must be 'voss' or 'ers', got '{platform}'") from None
    return SwitchTarget(name=name.strip(), host=host.strip(), platform=plat)


def get_credentials(role: str, env_prefix: str, fallback: Credentials | None = None,
                    interactive: bool = True) -> Credentials:
    """Resolve credentials for `role` ('switches' or 'DvR controllers').

    Order: environment variables -> fallback (reuse switch creds for DvR controllers) ->
    interactive prompt.
    """
    user = os.environ.get(f"{env_prefix}_USERNAME")
    pw = os.environ.get(f"{env_prefix}_PASSWORD")
    if user and pw:
        return Credentials(user, pw)
    if fallback is not None:
        return fallback
    if not interactive or not sys.stdin.isatty():
        raise ConfigError(
            f"no credentials for {role}: set {env_prefix}_USERNAME and "
            f"{env_prefix}_PASSWORD (no TTY available for prompting)"
        )
    print(f"Credentials for {role}:", file=sys.stderr)
    user = input(f"  {role} username: ")
    pw = getpass.getpass(f"  {role} password: ")
    if not user or not pw:
        raise ConfigError(f"empty credentials for {role}")
    return Credentials(user, pw)
