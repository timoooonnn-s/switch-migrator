"""`switch_migrator/commands.toml` against the code, in both directions.

The catalogue is a data file, so nothing stops it from being wrong - which is
the one real objection to having it at all. This file is the answer. It does not
check that the catalogue reads well; it checks that it is TRUE:

* every command the tool can send is listed (a new command in the code with no
  entry fails here, not on a migration night);
* every entry is a command the tool can still send (an entry whose code was
  deleted fails here, so the file cannot quietly become a historical document);
* every entry is read-only, by the same function a config override goes through.

The authority for "what the tool can send" is `preview_commands`, which walks
the real collectors with a runner that answers every command empty - so every
fallback branch is taken. One branch it cannot take is the per-port FDB
fallback: a preview has no ports. That is the only thing `--dry-run` takes from
the catalogue, and this file measures the gap rather than trusting it - it walks
the collectors itself, and asserts that what the walk misses is EXACTLY the
entries carrying an `unreached` line. So the exemption cannot be claimed by an
entry that does not need it, which would otherwise be the one way to hide a
command from the comparison.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from rich.console import Console

from migration_check import catalogue as check_catalogue
from migration_check import cli as check_cli
from migration_check.model import Platform as CheckPlatform
from migration_check.platforms import ADAPTERS, boss, fabric_engine
from switch_migrator import catalogue, cli, mac_check, menu
from switch_migrator.catalogue import CatalogueError, Command
from switch_migrator.collectors.dvr import collect_dvr
from switch_migrator.collectors.switch import Reads, collect_switch
from switch_migrator.config import Config, DvrTarget, SshSettings, SwitchTarget
from switch_migrator.connection import DryRunRunner
from switch_migrator.models import FabricState, Platform
from switch_migrator.workflow.collect import CollectOptions, preview_commands

ROOT = Path(__file__).resolve().parent.parent
VOSS, ERS, DVR = "gx-01", "ers-01", "dvr-01"


ALL_READS = Reads(config=True, macs=True, keep_config=True, auto_sense=True)


def _cfg() -> Config:
    return Config(dvr_controllers=[], core_switch_patterns=["dvr-*"],
                  isid_offsets=[10000], isid_explicit={}, excluded_vlans={1},
                  ssh=SshSettings())


def _as_catalogued(commands) -> set[str]:
    """A list of sent commands, keyed the way the catalogue spells them."""
    return {command.replace(catalogue.PORT_PLACEHOLDER, catalogue.PORT_ARGUMENT)
            for command in commands}


@pytest.fixture(scope="module")
def sent() -> dict[str, set[str]]:
    """{device kind: every command a run could send to it}, from `--dry-run`.

    Every read is switched on at once - the running-config, the MAC tables, the
    auto-sense state, and the MAC check's own list on top - because the
    catalogue covers what the tool CAN send, not what one invocation does.
    """
    preview = preview_commands(
        [SwitchTarget(VOSS, "10.0.0.1", Platform.VOSS),
         SwitchTarget(ERS, "10.0.0.2", Platform.ERS)],
        _cfg(), CollectOptions(reads=ALL_READS),
        dvrs=[DvrTarget(DVR, "10.0.0.3")], mac_for=[VOSS, ERS],
    )
    return {"voss": _as_catalogued(preview[VOSS]),
            "ers": _as_catalogued(preview[ERS]),
            "dvr": _as_catalogued(preview[f"{DVR} (DvR controller)"])}


@pytest.fixture(scope="module")
def walked() -> dict[str, set[str]]:
    """{device kind: the commands the COLLECTORS themselves ask for}.

    The same walk `preview_commands` does, without the catalogue's help, so the
    difference between this and `sent` is exactly what the catalogue contributes.
    """
    out: dict[str, set[str]] = {}
    for kind, platform, name in (("voss", Platform.VOSS, VOSS),
                                 ("ers", Platform.ERS, ERS)):
        runner = DryRunRunner(name, platform)
        collect_switch(SwitchTarget(name, "10.0.0.1", platform), runner, _cfg(),
                       ALL_READS)
        mac_check.send_remaining(platform, runner, mac_check.AnswerMemo(runner))
        out[kind] = set(runner.commands)
    runner = DryRunRunner(DVR, Platform.VOSS)
    collect_dvr(DVR, runner, FabricState())
    out["dvr"] = set(runner.commands)
    return out


@pytest.mark.parametrize("kind", catalogue.DEVICE_KINDS)
def test_the_catalogue_lists_exactly_what_the_tool_sends(kind, sent) -> None:
    listed = {command.send for command in catalogue.for_device(kind)}
    missing = sent[kind] - listed
    assert not missing, (
        f"{kind}: the tool sends {sorted(missing)} and commands.toml does not list "
        f"it - add an entry with 'on' and 'reads', or stop sending it")
    orphans = listed - sent[kind]
    assert not orphans, (
        f"{kind}: commands.toml lists {sorted(orphans)} and no run sends it - "
        f"remove the entry, or give it an 'unreached' line saying why a preview "
        f"cannot find it")


@pytest.mark.parametrize("kind", catalogue.DEVICE_KINDS)
def test_unreached_is_claimed_by_exactly_the_entries_a_walk_misses(kind, walked) -> None:
    """`unreached` is an exemption from the comparison above, so it may not be
    claimed by an entry that does not need it - that would be the one way to
    hide a command from the cross-check. Measured, not trusted: the walk is run
    here without the catalogue, and the difference has to match entry for entry."""
    claimed = {command.send for command in catalogue.unreachable_by_preview(kind)}
    actual = {command.send for command in catalogue.for_device(kind)
              if command.send not in _as_catalogued(walked[kind])}
    assert claimed == actual, (
        f"{kind}: {sorted(claimed - actual)} claim an 'unreached' line and the "
        f"collectors do ask for them (drop the line); "
        f"{sorted(actual - claimed)} are never asked for by the collectors and "
        f"say nothing about why (add an 'unreached' line, or remove the entry)")


def test_every_entry_is_read_only() -> None:
    for command in catalogue.COMMANDS:
        assert command.send.startswith(("show", "terminal", "term ", "enable")), command


def test_every_entry_still_exists_in_the_code() -> None:
    """The literal of every entry appears in a source file.

    The set comparison above already catches an orphan on the collected path.
    This catches the other half: a command sent from somewhere a preview does
    not walk, renamed in the code and left behind here.
    """
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for folder in ("switch_migrator", "migration_check")
        for path in sorted((ROOT / folder).rglob("*.py")))
    for command in catalogue.COMMANDS:
        literal = command.send.replace(catalogue.PORT_ARGUMENT, "{port}")
        assert literal in sources, (
            f"{literal!r} is in commands.toml and in no .py file - the code that "
            f"sent it is gone, so the entry is a historical document")


def test_a_command_is_listed_once_with_every_device_kind_it_is_sent_to() -> None:
    for command in catalogue.COMMANDS:
        assert len(set(command.on)) == len(command.on), command
    sends = [command.send for command in catalogue.COMMANDS]
    assert len(sends) == len(set(sends))


def test_every_entry_says_what_it_reads() -> None:
    for command in catalogue.COMMANDS:
        assert len(command.reads.split()) >= 3, f"{command.send}: {command.reads!r}"
        assert not command.reads.endswith("."), (
            f"{command.send}: 'reads' is a label, not a sentence - no full stop")


def test_the_one_argument_is_substituted() -> None:
    per_port = [c for c in catalogue.COMMANDS if c.takes_a_port]
    assert per_port, "the per-port FDB command should be in the catalogue"
    assert per_port[0].for_port("1/7").endswith("fdb-entry 1/7")
    assert not catalogue.for_device("ers")[0].takes_a_port


# --------------------------------------------------------------------------
# the loader refuses a catalogue that would weaken the read-only claim
# --------------------------------------------------------------------------

def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "commands.toml"
    path.write_text(body, encoding="utf-8")
    return path


GOOD = '[[command]]\nsend = "show vlan"\non = ["ers"]\nreads = "every VLAN there is"\n'


def test_a_good_entry_loads(tmp_path) -> None:
    assert catalogue.load(_write(tmp_path, GOOD)) == (
        Command(send="show vlan", on=("ers",), reads="every VLAN there is", unreached=""),)


@pytest.mark.parametrize(("body", "says"), [
    ('[[command]]\nsend = "configure terminal"\non = ["voss"]\nreads = "nothing good"\n',
     "not a read-only command"),
    ('[[command]]\nsend = "show vlan\\nreload"\non = ["voss"]\nreads = "two commands"\n',
     "more than one command"),
    (GOOD + GOOD, "listed twice"),
    ('[[command]]\nsend = "show vlan"\non = ["nx-os"]\nreads = "a platform we have not"\n',
     "not one of"),
    ('[[command]]\nsend = "show vlan"\non = []\nreads = "nobody"\n', "no 'on' list"),
    ('[[command]]\nsend = "show vlan"\non = ["ers"]\n', "does not say what it reads"),
    ('[[command]]\non = ["ers"]\nreads = "no command at all"\n', "has no 'send'"),
    ('[[command]]\nsend = "show vlan"\non = ["ers"]\nreads = "fine"\nwhy = "typo"\n',
     "unknown field"),
    ("", "no [[command]] entries"),
])
def test_a_bad_catalogue_is_refused(tmp_path, body, says) -> None:
    with pytest.raises(CatalogueError, match=re.escape(says)):
        catalogue.load(_write(tmp_path, body))


def test_a_missing_catalogue_says_the_install_is_incomplete(tmp_path) -> None:
    with pytest.raises(CatalogueError, match="ships with the package"):
        catalogue.load(tmp_path / "not-here.toml")


# --------------------------------------------------------------------------
# `switch-migrator commands`
# --------------------------------------------------------------------------

def test_the_commands_verb_prints_every_command_and_reads_nothing(capsys) -> None:
    assert catalogue.main([]) == 0
    printed = capsys.readouterr().out
    for command in catalogue.COMMANDS:
        assert command.send in printed
        assert command.reads in printed
    for kind in catalogue.DEVICE_KINDS:
        assert f"{kind} ({len(catalogue.for_device(kind))} commands)" in printed
    # the claim the list exists to support, said on the page itself
    assert "never" in printed or "Nothing this tool sends changes" in printed
    assert "commands:" in printed            # how to replace one


def test_the_commands_verb_takes_one_device_kind(capsys) -> None:
    assert catalogue.main(["ers"]) == 0
    printed = capsys.readouterr().out
    assert "show mac-address-table" in printed
    assert "show i-sid" not in printed       # VOSS only


@pytest.mark.parametrize("argv", [["nx-os"], ["voss", "ers"]])
def test_the_commands_verb_refuses_anything_else(capsys, argv) -> None:
    assert catalogue.main(argv) == 2
    assert "expected one of" in capsys.readouterr().out


def test_the_commands_verb_is_reachable_from_the_cli() -> None:
    """It is dispatched before the argument parser, like the other verbs that
    need no config, no credentials and no device."""
    assert cli._OFFLINE_VERBS["commands"] is catalogue.main


# --------------------------------------------------------------------------
# migration_check's own catalogue (its own file, because D14 lets it import
# nothing from switch_migrator - see migration_check/commands.toml)
# --------------------------------------------------------------------------

# Every platform the MAC check has, from ADAPTERS itself - so a new one is
# covered by the tests below the moment it is added, instead of being ignored by
# a list in this file.
CHECK_PLATFORMS = sorted(ADAPTERS, key=lambda platform: platform.value)


@pytest.mark.parametrize("platform", CHECK_PLATFORMS, ids=lambda p: p.value)
def test_the_mac_checks_catalogue_lists_exactly_what_its_adapter_sends(platform) -> None:
    sends = set(ADAPTERS[platform].commands)
    listed = {command.send for command in check_catalogue.for_platform(platform.value)}
    assert listed == sends, (
        f"{platform.value}: commands.toml and the adapter disagree - only in the "
        f"file: {sorted(listed - sends)}; only in the code: {sorted(sends - listed)}")


@pytest.mark.parametrize("platform", CHECK_PLATFORMS, ids=lambda p: p.value)
def test_the_mac_checks_catalogue_agrees_about_which_commands_are_required(
        platform) -> None:
    """`required` is the one field that is policy rather than prose, so it is
    the one that can be wrong without anybody noticing. Read back from the
    adapter's own set: a device that will not answer a required command cannot
    be compared at all, and the file may not claim otherwise."""
    required = ADAPTERS[platform].required
    for command in check_catalogue.for_platform(platform.value):
        assert command.required == (command.send in required), (
            f"{platform.value}: commands.toml says required = "
            f"{str(command.required).lower()} for {command.send!r} and the adapter "
            f"says otherwise")


@pytest.mark.parametrize("platform", CHECK_PLATFORMS, ids=lambda p: p.value)
def test_every_platform_of_the_mac_check_has_entries(platform) -> None:
    assert check_catalogue.for_platform(platform.value), (
        f"{platform.value} is in ADAPTERS and has no entry in "
        f"migration_check/commands.toml")


def test_the_adapters_required_set_is_the_platform_modules_own() -> None:
    """ADAPTERS now carries `required` so one accessor covers every platform.
    It must stay the module's own set, not a second copy that can drift."""
    assert ADAPTERS[CheckPlatform.FABRIC_ENGINE].required is fabric_engine.REQUIRED
    assert ADAPTERS[CheckPlatform.BOSS].required is boss.REQUIRED


def test_the_mac_check_sends_only_read_only_commands() -> None:
    for command in check_catalogue.COMMANDS:
        assert command.send.startswith(check_catalogue.READ_ONLY_PREFIXES), command


def test_the_mac_checks_commands_verb_prints_them(capsys) -> None:
    assert check_cli.main(["commands"]) == 0
    printed = capsys.readouterr().out
    for command in check_catalogue.COMMANDS:
        assert command.send in printed
        assert command.reads in printed


def test_the_two_catalogues_describe_the_commands_they_share_the_same_way() -> None:
    """Two files are the price of D14. They may differ in what they list - the
    two tools read different things - but a command both send must not be
    described as doing two different jobs, or one of the two is wrong."""
    mine = {command.send: command.reads for command in catalogue.COMMANDS}
    shared = [command for command in check_catalogue.COMMANDS if command.send in mine]
    assert len(shared) >= 5, "the two tools used to share most of their reads"
    # Not word-for-word: the same table is read for different reasons here and
    # there, and each line says which. What must hold is that both name the
    # same thing being READ - so the two lines have to share a content word.
    # The check this replaced took the first clause of ONE of the two lines and
    # asserted it was not empty, which `catalogue._entry` already refuses: it
    # never looked at the other line at all, and would have passed with the two
    # describing different tables.
    divergent = [(command.send, command.reads, mine[command.send])
                 for command in shared
                 if not _subject(command.reads) & _subject(mine[command.send])]
    assert not divergent, "\n".join(
        f"{send}:\n  migration-check: {theirs}\n  switch-migrator: {ours}"
        for send, theirs, ours in divergent)


# words that carry no subject: both lines are English sentences about a switch
_FILLER = frozenset({
    "the", "a", "an", "and", "or", "of", "on", "in", "is", "it", "so", "to",
    "for", "with", "which", "that", "every", "same", "not", "was", "are",
    "before", "after", "first", "choice", "two", "one", "read", "from", "its",
    "own", "as", "by", "be", "can", "has", "where", "what", "this", "back",
    "than", "unlike", "simply", "told", "apart",
})


def _subject(reads: str) -> set[str]:
    """The content words of one 'reads' line, crudely singularised."""
    words = {w for w in re.findall(r"[a-z0-9-]+", reads.lower())
             if len(w) >= 3 and w not in _FILLER}
    return {w[:-1] if len(w) >= 5 and w.endswith("s") else w for w in words}


def test_the_menu_can_print_the_catalogue_with_nothing_selected(capsys) -> None:
    """Option `l`, the counterpart to option 9: 9 needs switches selected
    because it runs the real collectors; this needs nothing."""
    menu.action_commands(Console())
    printed = capsys.readouterr().out
    assert "show mlt" in printed
    assert "voss (" in printed


def test_every_menu_key_the_entry_list_offers_has_an_action() -> None:
    """A new row in `_ENTRIES` with no action is a key that prints nothing, and
    an action with no row is one nobody can find. `_menu_actions` only builds
    closures, so it needs nothing real to be called with."""
    session = menu.Session(config_path=Path("config.yaml"), cfg=_cfg())
    offered = {key for key, *_ in menu._ENTRIES} - {"0"}
    wired = set(menu._menu_actions(session, Console(), lambda *a, **k: None))
    assert offered == wired
