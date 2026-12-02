"""The catalogue of commands this tool sends: `commands.toml`, loaded and checked.

The readable answer to "what does this thing send to my switches?", which
`migration-check commands` prints. It does NOT decide what is sent - the
platform adapters do, each command bound to the parser that reads it - but
`tests/test_commands_catalogue.py` pins the two together in both directions, so
the file cannot drift away from the code.

This package stands alone and imports nothing from switch_migrator (D14), so the
read-only check below is its own copy of the one in `switch_migrator.config`.
Two copies of four prefixes is the price of that boundary; the alternative is an
import that makes this tool part of the other one.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from migration_check.model import Platform

CATALOGUE_FILE = Path(__file__).with_name("commands.toml")
# Taken from the model's own enum, not written out here: a platform added there
# with no entry in the file then fails the cross-check instead of being ignored.
PLATFORMS = tuple(platform.value for platform in Platform)

# `show` is the read; `enable` and `terminal`/`term` are the session setup. The
# same four prefixes switch_migrator checks a command against, for the same
# reason: this tool's read-only claim covers everything it sends.
READ_ONLY_PREFIXES = ("show", "terminal", "term ", "enable")
_COMMAND_CHAINS = ("\n", "\r", ";")


class CatalogueError(Exception):
    """commands.toml does not say what a catalogue has to say."""


@dataclass(frozen=True, slots=True)
class Command:
    """One command this tool sends, as the catalogue describes it."""

    send: str
    on: tuple[str, ...]
    reads: str
    required: bool     # a device that does not answer it cannot be compared


def _entry(raw: Any, index: int, path: Path) -> Command:
    where = f"{path}: command #{index + 1}"
    if not isinstance(raw, dict):
        raise CatalogueError(f"{where} is not a table")
    unknown = set(raw) - {"send", "on", "reads", "required"}
    if unknown:
        raise CatalogueError(f"{where}: unknown field(s) {sorted(unknown)}")
    send = str(raw.get("send", "")).strip()
    if not send:
        raise CatalogueError(f"{where} has no 'send'")
    if any(chain in send for chain in _COMMAND_CHAINS):
        raise CatalogueError(f"{where}: {send!r} holds more than one command")
    if not send.startswith(READ_ONLY_PREFIXES):
        raise CatalogueError(
            f"{where}: {send!r} is not a read-only command - it must start with "
            f"'show', 'terminal'/'term' or 'enable', because this tool's "
            f"read-only claim covers everything it sends")
    on = raw.get("on")
    if not isinstance(on, list) or not on or any(p not in PLATFORMS for p in on):
        raise CatalogueError(f"{where} ({send!r}): 'on' must list one or more of "
                             f"{list(PLATFORMS)}, not {on!r}")
    reads = " ".join(str(raw.get("reads", "")).split())
    if not reads:
        raise CatalogueError(f"{where} ({send!r}) does not say what it reads - the "
                             f"line is the point of the catalogue")
    required = raw.get("required")
    if not isinstance(required, bool):
        raise CatalogueError(f"{where} ({send!r}): 'required' must be true or false - "
                             f"whether a device that will not answer it can be "
                             f"compared at all is not a detail")
    return Command(send=send, on=tuple(dict.fromkeys(on)), reads=reads, required=required)


def load(path: Path = CATALOGUE_FILE) -> tuple[Command, ...]:
    """Read and check the catalogue. Raises CatalogueError on anything wrong."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise CatalogueError(f"{path} is missing - it ships with the package, so an "
                             f"install without it is incomplete") from error
    except tomllib.TOMLDecodeError as error:
        raise CatalogueError(f"{path} is not valid TOML: {error}") from error
    raw = data.get("command")
    if not isinstance(raw, list) or not raw:
        raise CatalogueError(f"{path} has no [[command]] entries")
    commands = tuple(_entry(entry, index, path) for index, entry in enumerate(raw))
    seen: set[str] = set()
    for command in commands:
        if command.send in seen:
            raise CatalogueError(f"{path}: {command.send!r} is listed twice - one entry "
                                 f"per command, with every platform in 'on'")
        seen.add(command.send)
    return commands


COMMANDS: tuple[Command, ...] = load()


def for_platform(platform: str) -> tuple[Command, ...]:
    """Every command sent to one platform, in catalogue order."""
    if platform not in PLATFORMS:
        raise CatalogueError(f"{platform!r} is not one of {list(PLATFORMS)}")
    return tuple(command for command in COMMANDS if platform in command.on)


def lines() -> Iterator[str]:
    """The catalogue as `migration-check commands` prints it."""
    width = max(len(command.send) for command in COMMANDS)
    for platform in PLATFORMS:
        commands = for_platform(platform)
        yield f"\n{platform} ({len(commands)} commands)"
        for command in commands:
            mark = "  " if command.required else "? "
            yield f"{mark}{command.send.ljust(width)}  {command.reads}"
    yield ("\n'?' marks a command whose absence only thins the comparison; every "
           "other one\nis needed for a device to be comparable at all. Each is a "
           "'show': nothing this\ntool sends changes a device's configuration.")
