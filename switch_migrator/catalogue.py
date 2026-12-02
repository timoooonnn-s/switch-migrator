"""The catalogue of commands this tool can send: `commands.toml`, loaded and checked.

The file is the readable answer to "what does this thing send to my switches?",
and `switch-migrator commands` prints it. It does NOT decide what is sent - the
collectors do, in Python - but `tests/test_commands_catalogue.py` pins the two
together in both directions, so the file cannot drift away from the code and a
command cannot be added to the code without appearing here.

The read-only check is the same one a `commands:` override in config.yaml goes
through, from the same function (`config.read_only_command`), because the claim
it defends is the same one: every command this tool sends is read-only, whoever
wrote it down.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from switch_migrator.config import ConfigError, read_only_command

CATALOGUE_FILE = Path(__file__).with_name("commands.toml")

# Which devices a command can be sent to. A DvR controller is a VOSS box, but it
# is read for the fabric and not for itself, so it gets its own key: the two
# command sets barely overlap.
DEVICE_KINDS = ("voss", "ers", "dvr")

# The one argument any command of ours takes. A command whose `send` holds it is
# sent once per port, with the port substituted.
PORT_ARGUMENT = "{port}"

# What `--dry-run` and `switch-migrator commands` put where the port would go.
# Not a port, and not valid on a switch, on purpose: a reader of either list must
# not be able to mistake one line for a command that was or will be sent as-is.
PORT_PLACEHOLDER = "<PORT>"


class CatalogueError(Exception):
    """commands.toml does not say what a catalogue has to say."""


@dataclass(frozen=True, slots=True)
class Command:
    """One command the tool can send, as the catalogue describes it."""

    send: str                  # the exact text, and the key an override uses
    on: tuple[str, ...]        # device kinds, a subset of DEVICE_KINDS
    reads: str                 # what it is asked for, one line
    unreached: str             # why --dry-run cannot reach it by walking; "" when it can

    @property
    def takes_a_port(self) -> bool:
        return PORT_ARGUMENT in self.send

    def for_port(self, port: str) -> str:
        """The command as it is sent for one port."""
        return self.send.replace(PORT_ARGUMENT, port)


def _entry(raw: Any, index: int, path: Path) -> Command:
    where = f"{path}: command #{index + 1}"
    if not isinstance(raw, dict):
        raise CatalogueError(f"{where} is not a table")
    unknown = set(raw) - {"send", "on", "reads", "unreached"}
    if unknown:
        raise CatalogueError(f"{where}: unknown field(s) {sorted(unknown)}")
    send = str(raw.get("send", "")).strip()
    if not send:
        raise CatalogueError(f"{where} has no 'send'")
    # The same gate a config override passes, for the same reason: this file is
    # one of the two places a command can come from, so it is one of the two
    # places the read-only claim has to be defended.
    try:
        read_only_command(send, where)
    except ConfigError as error:
        raise CatalogueError(str(error)) from error
    on = raw.get("on")
    if not isinstance(on, list) or not on:
        raise CatalogueError(f"{where} ({send!r}) has no 'on' list of device kinds")
    bad = [kind for kind in on if kind not in DEVICE_KINDS]
    if bad:
        raise CatalogueError(f"{where} ({send!r}): 'on' has {bad}, not one of "
                             f"{list(DEVICE_KINDS)}")
    reads = " ".join(str(raw.get("reads", "")).split())
    if not reads:
        raise CatalogueError(f"{where} ({send!r}) does not say what it reads - the "
                             f"line is the point of the catalogue")
    return Command(send=send, on=tuple(dict.fromkeys(on)), reads=reads,
                   unreached=" ".join(str(raw.get("unreached", "")).split()))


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
    seen: dict[str, int] = {}
    for index, command in enumerate(commands):
        if command.send in seen:
            raise CatalogueError(f"{path}: {command.send!r} is listed twice (#"
                                 f"{seen[command.send] + 1} and #{index + 1}) - one "
                                 f"entry per command, with every device kind in 'on'")
        seen[command.send] = index
    return commands


COMMANDS: tuple[Command, ...] = load()


def for_device(kind: str) -> tuple[Command, ...]:
    """Every command that can be sent to one kind of device, in catalogue order."""
    if kind not in DEVICE_KINDS:
        raise CatalogueError(f"{kind!r} is not one of {list(DEVICE_KINDS)}")
    return tuple(command for command in COMMANDS if kind in command.on)


def unreachable_by_preview(kind: str) -> tuple[Command, ...]:
    """The commands of one device kind that `--dry-run` cannot find by walking.

    A preview answers every command with empty text to walk the collectors down
    all of their fallback branches, which is what makes its list complete - with
    one exception: a branch that needs a port list cannot run, because a preview
    has no ports. `--dry-run` appends these so its answer stays the whole truth.
    """
    return tuple(command for command in for_device(kind) if command.unreached)


# --------------------------------------------------------------------------
# `switch-migrator commands`
# --------------------------------------------------------------------------

_USAGE = """switch-migrator commands [voss|ers|dvr]

Every command this tool can send, what each one is read for, and the key that
replaces it. Reads no file of yours and connects to nothing.

To replace one, put it under `commands:` in config.yaml keyed by the text on the
left. `--dry-run` prints the same set as a per-device list for a change board."""


def lines(kinds: tuple[str, ...] = DEVICE_KINDS) -> Iterator[str]:
    """The catalogue as `switch-migrator commands` and the menu print it."""
    width = max(len(command.send) for command in COMMANDS)
    for kind in kinds:
        commands = for_device(kind)
        yield f"\n{kind} ({len(commands)} commands)"
        for command in commands:
            mark = " *" if command.unreached else "  "
            yield f"{mark}{command.send.ljust(width)}  {command.reads}"
    if any(command.unreached for kind in kinds for command in for_device(kind)):
        yield ("\n* sent once per port, with the port in place of "
               f"{PORT_ARGUMENT} - and only on a release that refuses the "
               "whole-box form of the same command")
    yield ("\nEvery line above is a 'show', the 'enable' privilege mode switch "
           "or a\nterminal-paging setting. Nothing this tool sends changes a "
           "device's\nconfiguration. Override one under `commands:` in "
           "config.yaml, keyed by\nthe text on the left.")


def main(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help"):
        print(_USAGE)
        return 0
    if len(argv) > 1 or (argv and argv[0] not in DEVICE_KINDS):
        print(f"commands: expected one of {list(DEVICE_KINDS)} or nothing, got "
              f"{' '.join(argv)!r}\n\n{_USAGE}")
        return 2
    for line in lines((argv[0],) if argv else DEVICE_KINDS):
        print(line)
    return 0
