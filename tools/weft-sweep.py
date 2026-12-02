#!/usr/bin/env python3
"""Run fabric-weft over every Fabric Engine capture in this repository and say what breaks.

    python3 tools/weft-sweep.py                 # only what needs a look
    python3 tools/weft-sweep.py --all           # every capture, with its record count
    python3 tools/weft-sweep.py tests/fixtures/voss_prod   # only these files or folders
    python3 tools/weft-sweep.py ../fabric-engine-parser/tests/fixtures      # its own corpus

Exit code 1 when anything needs a look, so it can gate a capture import. Any folder
works, so the library's own 746 captures can be swept the same way - they come back
with no parse error at all and 57 commands it has no parser for, which is what its
fixture suite reports as "captured, parser still to write".

**Why this exists.** We hold captures the library has never been run over. The parser
migration (D27) compared the four record types the collector builds, over the captures
that carry them - it said nothing about `show lacp interface`, `show running-config`,
`show isis spbm` or any other command on any capture nobody had tried. Running the
library over all of them found three defects in an afternoon:

* `show lacp interface` on 9.4 prints `LACP Extention` on some builds and
  `LACP Extension` on others. The parser needs all five of that command's tables, so
  the typo cost every port's LACP state and timers (fabric-weft decision 0024).
* `show running-config verbose` restates a context in another case, switches context
  without `exit`, and steps out of config mode for one command. 5257 lines came back
  incomplete, and in strict mode not at all (fabric-weft decision 0025).
* `show interfaces gigabitEthernet fdb-entry` had no parser, and this list said so for
  days under the heading "nothing asks for it". Wrong: `parsers/common.py`'s
  `parse_mac_table` has read that command since before the parser migration - it was
  the last VOSS parser D27 did not move. Writing the library one put the same FDB
  beside `show vlan mac-address-entry` from the same switch at the same second, which
  is how a PAGE BREAK turned up that had been costing five MAC addresses with
  `complete=True` and a golden file agreeing (fabric-weft decision 0026).

This is a tool and not a test on purpose. "fabric-weft cannot read this capture" is a
legitimate state - `show spanning-tree mstp port-role` has no parser because nothing
asks for one - so a test would be red for reasons nobody should silence. But read each
line twice before accepting it: a command on this list is either one nobody needs, or
one that is being read somewhere else by hand. Run it when captures arrive, read the
list, and fix or record each line.

Every capture is parsed in STRICT mode: in a sweep a skipped line is a finding, not a
tolerable gap (fabric-weft decision 0005).

**The switch counts its own rows.** Most of these tables end in `N out of M ... entries
displayed`. That footer is an oracle a golden file cannot be: a golden records what the
parser DID, so a parser that silently drops rows gets a golden that agrees with it.
A capture whose parser built FEWER records than the switch said it printed is reported as
TOO FEW RECORDS. fabric-weft runs the same check over its own corpus
(`tests/test_counts.py`, its decision 0026, where it caught a table split by a page break
costing five MAC addresses with `complete=True`); this runs it over the ~150 Fabric Engine
captures that live HERE and that check has never seen.

The comparison is one-sided and takes the LARGEST tally in the file, not their sum:
multi-table output repeats a tally per table (plain `show mlt` prints four, the bare
`show interfaces gigabitEthernet` eight), and a parser legitimately builds more records
than one table's footer counts.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from fabric_weft import DeviceError, ParseError, ParseResult, UnknownCommandError
from fabric_weft.registry import Parser, find_parser, supported_commands

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
# ERS/BOSS is a different OS family and fabric-weft is a Fabric Engine parser
# (fabric-weft decision 0002), so its captures are not swept.
NOT_FABRIC_ENGINE = "ers"
# Words our capture file names add to the command to say which capture it is:
# `r4_node-a_show_interfaces_gigabitethernet_i_sid_untag.txt` is
# `show interfaces gigabitEthernet i-sid` on a port with untagged traffic. A leftover
# word that is neither a legal argument nor in here is REPORTED rather than ignored,
# because it is more likely a sub-command the library has no parser for
# (`show interfaces gigabitEthernet fdb-entry`) than a word somebody added to a name.
# Only the commands that declare arguments need this list; for every other command the
# library itself accepts trailing words, so the shortest list that works is the right
# one - a word in here suppresses a report, so an unused one is a trap.
DESCRIPTORS = frozenset({"default", "untag"})
COMMANDS = [(command, command.replace("-", " ").split()) for command in supported_commands()]
SKIP_SUFFIXES = (".json", ".md", ".cfg", ".yaml", ".yml")


def sweepable(path: Path, root: Path) -> bool:
    """Whether a file found under `root` is Fabric Engine output to try."""
    return (
        path.suffix not in SKIP_SUFFIXES
        and not path.name.startswith("README")
        and not any(part.startswith(NOT_FABRIC_ENGINE) for part in path.relative_to(root).parts)
    )


def captures(targets: list[str]) -> list[Path]:
    """The capture files to sweep. A file named outright is swept whatever it is."""
    roots = [Path(target).resolve() for target in targets] if targets else [FIXTURES]
    found: list[Path] = []
    for root in roots:
        if root.is_file():
            found.append(root)
            continue
        if not root.is_dir():
            print(f"no such file or folder: {root}", file=sys.stderr)
            continue
        found.extend(p for p in root.rglob("*") if p.is_file() and sweepable(p, root))
    return sorted(set(found))


def shown(capture: Path) -> str:
    """The path as the reader knows it: relative to this repository when it is in it."""
    try:
        return str(capture.relative_to(ROOT))
    except ValueError:
        return str(capture)


def command_of(capture: Path) -> tuple[str | None, list[str]]:
    """(the command this capture is the output of, the words left over).

    A capture's name is the command with `_` for both spaces and hyphens, around a
    prefix saying which switch and round it came from and a suffix saying which state:
    `r5_node-a_show_i_sid_mac_address_entry_remote.txt` is
    `show i-sid mac-address-entry`. The command is the LONGEST registered one that
    starts where `show` does, so `show vlan i-sid` is not read as `show vlan`.
    """
    words = [word for word in capture.stem.replace("-", "_").split("_") if word]
    if "show" not in words:
        return None, []
    words = words[words.index("show") :]
    for command, parts in sorted(COMMANDS, key=lambda item: -len(item[1])):
        if words[: len(parts)] == parts:
            return command, words[len(parts) :]
    return None, words


def parser_of(capture: Path) -> tuple[Parser[object] | None, str, str]:
    """(the parser for this capture, the command, why there is none)."""
    command, leftover = command_of(capture)
    if command is None:
        if not leftover:
            return None, "", ""                     # not a command's output at all
        return None, "", f"name starts a command this library does not have: {leftover}"
    if leftover:
        # The words left over may be real ARGUMENTS - `show ip route vrf blue` - and the
        # library is the authority on that: each parser declares which arguments it takes
        # (fabric-weft decision 0011). Only where it refuses them does our own file-name
        # vocabulary get a say, and a word in neither is reported.
        try:
            return find_parser(f"{command} {' '.join(leftover)}"), command, ""
        except UnknownCommandError:
            unknown = [word for word in leftover if word not in DESCRIPTORS]
            if unknown:
                return None, command, (
                    f"read as {command!r} with {' '.join(unknown)!r} left over - a "
                    f"sub-command this library does not read, or a file-name word to "
                    f"add to DESCRIPTORS"
                )
    try:
        return find_parser(command), command, ""
    except UnknownCommandError as error:
        return None, command, str(error).split(";")[0]


# `12 out of 16 entries in all fdb(s) displayed`, `All 1 out of 1 Total Num of mlt
# displayed`. The switch's own count of the rows it printed.
_DISPLAYED = re.compile(r"^\s*(?:All\s+)?(\d+)\s+out\s+of\s+(\d+)\b.*displayed",
                        re.IGNORECASE | re.MULTILINE)


def counted(text: str) -> int | None:
    """The largest row count the switch claimed in this output, or None."""
    shown = [int(count) for count, _ in _DISPLAYED.findall(text)]
    return max(shown) if shown else None


def read(run: Parser[object], text: str, command: str
         ) -> tuple[ParseResult[object] | None, tuple[bool, str, str]]:
    """(what the parser built, the verdict when it built nothing)."""
    try:
        return run(text, strict=True, command=command), (False, "", "")
    except DeviceError as error:
        # the switch refused the command when it was captured: the capture is the refusal
        return None, (False, "device error", str(error))
    except ParseError as error:
        return None, (True, "PARSE ERROR", " ".join(str(error).split()))
    except Exception as error:
        # a sweep reports, it does not crash: a parser raising anything else is a finding
        return None, (True, f"RAISED {type(error).__name__}", " ".join(str(error).split()))


def verdict(capture: Path) -> tuple[bool, str, str]:
    """(needs a look, one-line verdict, detail)."""
    run, command, problem = parser_of(capture)
    if run is None:
        if not problem:
            return False, "not a command's output", ""
        return True, "NO PARSER" if command else "NO COMMAND", problem
    text = capture.read_text(errors="replace")
    result, failed = read(run, text, command)
    if result is None:
        return failed
    claimed = counted(text)
    if claimed is not None and len(result) < claimed:
        return True, f"TOO FEW RECORDS ({len(result)} of {claimed})", (
            f"the switch said it displayed {claimed} rows and {len(result)} records "
            f"were built - rows were dropped WITHOUT a parse error, which is the one "
            f"failure a golden file cannot catch (fabric-weft decision 0026)")
    return False, f"ok, {len(result)} records", command


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("targets", nargs="*", help="files or folders (default: tests/fixtures)")
    ap.add_argument("--all", action="store_true", help="list the captures that read fine too")
    args = ap.parse_args(argv)

    rows = [(capture, *verdict(capture)) for capture in captures(args.targets)]
    if not rows:
        print("no captures found")
        return 1
    width = max(len(shown(capture)) for capture, *_ in rows)
    needs_a_look = 0
    for capture, flagged, said, detail in rows:
        needs_a_look += flagged
        if flagged or args.all:
            mark = "!!" if flagged else "  "
            print(f"{mark} {shown(capture):<{width}}  {said}")
            if detail and flagged:
                print(f"       {detail}")
    print(f"\n{len(rows)} captures, {needs_a_look} that need a look")
    return 1 if needs_a_look else 0


if __name__ == "__main__":
    sys.exit(main())
