"""tools/make-bundle.py: the bundle unpacks to exactly the shipped files, updates a copy
in place without touching the site's own files, carries the suite but not our capture
archive, and refuses a damaged copy."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

import captures

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "make-bundle.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_bundle", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module       # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> tuple[ModuleType, Path]:
    mb = _load()
    missing = [str(p.root) for p in mb.PARTS if not (p.root / ".git").exists()]
    if missing:
        pytest.skip(f"bundles are built from git checkouts: {', '.join(missing)}")
    try:
        out: Path = mb.build(tmp_path_factory.mktemp("dist"))
    except mb.BundleError as exc:
        # a complete bundle cannot be built from this tree right now, and the
        # builder says which files to `git add`. A skip that repeats the reason
        # beats six failures that bury it.
        pytest.skip(str(exc))
    return mb, out


def _run(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, input="",
                          capture_output=True, text=True, check=False)


def _manifest(mb: ModuleType) -> str:
    return f".{mb.FOLDER}-files"


def test_it_unpacks_exactly_the_shipped_files(bundle: tuple[ModuleType, Path],
                                              tmp_path: Path) -> None:
    mb, script = bundle
    done = _run(script, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    target = tmp_path / mb.FOLDER
    expected = {p.prefix + n: p.root / n for p in mb.PARTS for n in mb.part_files(p)}
    found = {f.relative_to(target).as_posix() for f in target.rglob("*") if f.is_file()}
    assert found - {_manifest(mb)} == set(expected)
    for name, source in expected.items():
        assert (target / name).read_bytes() == source.read_bytes(), name


def test_an_update_keeps_the_sites_files_and_drops_what_is_gone(
        bundle: tuple[ModuleType, Path], tmp_path: Path) -> None:
    mb, script = bundle
    _run(script, cwd=tmp_path)
    target = tmp_path / mb.FOLDER
    own = target / ".venv" / "pyvenv.cfg"               # the site's: never touched
    own.parent.mkdir()
    own.write_text("mine")
    gone = target / "dropped-in-this-version.txt"       # an earlier bundle's file
    gone.write_text("old")
    with (target / _manifest(mb)).open("a") as manifest:
        manifest.write("dropped-in-this-version.txt\n.venv/pyvenv.cfg\n")

    done = _run(script, cwd=target)                      # inside a copy: update in place
    assert done.returncode == 0, done.stderr
    assert own.read_text() == "mine"
    assert not gone.exists()
    assert "removed dropped-in-this-version.txt" in done.stdout
    assert "file(s) unchanged" in done.stdout


def test_a_damaged_bundle_writes_nothing(bundle: tuple[ModuleType, Path],
                                         tmp_path: Path) -> None:
    mb, script = bundle
    damaged = tmp_path / "damaged.py"
    damaged.write_text(script.read_text().replace('SHA256 = "', 'SHA256 = "0', 1))
    done = _run(damaged, cwd=tmp_path)
    assert done.returncode != 0
    assert "damaged" in done.stderr
    assert not (tmp_path / mb.FOLDER).exists()


def test_the_same_contents_give_the_same_bundle(bundle: tuple[ModuleType, Path],
                                                capsys: pytest.CaptureFixture[str]) -> None:
    mb, script = bundle
    assert mb.build(script.parent) == script
    assert "already up to date" in capsys.readouterr().out


# --- the capture archive stays home, and the suite still has to pass without it ------

def test_only_the_base_capture_sets_are_shipped(bundle: tuple[ModuleType, Path]) -> None:
    """`tests/` goes in - running it is how an install is proved on a machine
    nobody can log into - but of `tests/fixtures/` only the base sets. The rest
    is our evidence archive: release shapes and lab runs the site has no use
    for, and captures that should not leave the building twice."""
    mb, _ = bundle
    shipped = mb.part_files(mb.PARTS[0])

    sets = {n.split("/")[2] for n in shipped if n.startswith("tests/fixtures/")}
    assert sets == set(mb.BUNDLED_CAPTURES)
    assert "tests/test_make_bundle.py" in shipped        # the suite itself does ship
    assert "tests/captures.py" in shipped                # ... and what makes it skip
    assert not [n for n in shipped if n.startswith(("council/", "docs/lab/"))]


def test_the_suite_and_the_bundle_name_the_same_sets() -> None:
    """Two declarations, one fact: `captures.BUNDLED` decides what a test skips
    on, `BUNDLED_CAPTURES` decides what is packed. Drifting apart means either
    a shipped test that cannot pass, or a capture nobody reads."""
    mb = _load()
    assert captures.BUNDLED == mb.BUNDLED_CAPTURES


def test_the_shipped_suite_passes_from_an_unpacked_copy(bundle: tuple[ModuleType, Path],
                                                        tmp_path: Path) -> None:
    """D13's check as a test: `pytest` in the unpacked copy passes, where most
    capture sets are not there at all. Every test that reads one of them has to
    skip and say which - a FileNotFoundError at the site would look like a
    broken install instead of a thinner tree."""
    mb, script = bundle
    _run(script, cwd=tmp_path)
    target = tmp_path / mb.FOLDER
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                          cwd=target, env={**os.environ, "PYTHONPATH": str(target)},
                          capture_output=True, text=True, check=False)

    assert done.returncode == 0, done.stdout[-3000:]
    summary = done.stdout.strip().splitlines()[-1]
    assert "failed" not in summary, summary
    assert "error" not in summary, summary
    assert "skipped" in summary, summary      # the sets that stayed home, reported


def test_a_file_the_bundle_would_carry_but_git_has_not_is_refused(
        tmp_path: Path) -> None:
    """The one thing running the shipped suite cannot prove.

    A bundle is built from git, so a module that is only on disk is left out -
    and on a machine with a checkout the shipped suite still passes for a
    PACKAGE module, because `pip install -e` puts a finder on sys.meta_path,
    consulted BEFORE sys.path, and the unpacked copy's package answers the
    missing submodule from the working tree. Measured with
    `switch_migrator/identifiers.py` untracked: `switch_migrator.__init__`
    loaded from the unpacked folder, `switch_migrator.identifiers` from the
    developer's tree, 692 tests passed, and the same folder on the work server
    is an ImportError on the first command. So the builder checks the files
    instead of trusting the imports.

    Not only Python: a FIXTURE a shipped test reads by name fails the same way
    and in the same place, which is why this check is about every file `ship`
    would carry.
    """
    mb = _load()
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    part = mb.Part("thing", tmp_path, "", r"^(pkg/|tests/)", "pkg/__init__.py", "nothing")
    for folder in ("pkg", "tests", "tests/fixtures", "tests/fixtures/cap", "docs"):
        (tmp_path / folder).mkdir()
    for name in ("pkg/__init__.py", "pkg/gone.py", "tests/helper.py",
                 "docs/notes.py", "pkg/notes.md",
                 "tests/fixtures/cap/show_thing.txt"):
        (tmp_path / name).write_text("")

    missing = mb.missing_files(part)
    # a package module and a test helper are the same mistake and both are
    # named - and so is a fixture a shipped test reads by name
    assert missing == ["pkg/__init__.py", "pkg/gone.py", "pkg/notes.md",
                       "tests/fixtures/cap/show_thing.txt", "tests/helper.py"]
    # what `ship` keeps out anyway is not missing
    assert "docs/notes.py" not in missing

    subprocess.run(["git", "-C", str(tmp_path), "add", "pkg", "tests"], check=True)
    assert mb.missing_files(part) == []


def test_the_library_ships_the_capture_sets_its_own_bundle_ships() -> None:
    """Which of fabric-weft's captures travel inside OUR bundle, against which
    travel in its own - and the three that deliberately do not (D48).

    This used to assert the two lists were EQUAL, which stopped being the
    truth when the library added ERS/BOSS and Junos: `parsers/ers_parsers.py`
    is what reads ERS here and nobody at the site runs Junos, so the library's
    captures for those stay home and `test_ers.py` / `test_junos.py` - which
    read them by name - stay home with them. What is left is the question
    equality was asking: is a set the library adds one we have decided about?
    A new name here fails this test, and deciding is the point.

    It worked. `ers-7.9.4-5952-stack-prod` is the fourth, added by the library
    on 2026-12-14, and this test is what made somebody decide about it: it is
    the production ERS stack, `test_ers.py` reads it by name, and the same
    reasoning sends it home. switch-migrator has its own copy of that switch in
    `tests/fixtures/ers_794_stack/`, read by the parsers that actually run
    here, and whether THAT travels is `captures.BUNDLED`'s question, not this
    one.

    Only this direction is checked. The reverse is not empty, because the
    library's own list is missing four sets its own shipped tests read by name
    - its bundle's hole, reported there, and ours is proved by actually
    running the suite below rather than by comparing lists.
    """
    mb = _load()
    weft = next(p for p in mb.PARTS if p.label == "fabric-weft")
    script = weft.root / "tools" / "make-bundle.py"
    if not script.is_file():
        pytest.skip(f"no fabric-weft checkout at {weft.root}")
    spec = importlib.util.spec_from_file_location("weft_make_bundle", script)
    assert spec is not None
    assert spec.loader is not None
    theirs = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = theirs
    spec.loader.exec_module(theirs)

    left_home = set(theirs.BUNDLED_CAPTURES) - set(mb.WEFT_CAPTURES)

    assert left_home == {"ers-7.9-work", "ers-7.9.4-5952-stack-prod",
                         "junos-doc-derived", "junos-doc-derived-ae-parents"}
    # ...and the VOSS sets the library adds DO ship, which is the other half of
    # the same rule: `prod-vsp7520-fe9.4.2` arrived on 2026-12-14 and is read by
    # the library parsers this tool calls, so it travels. Its I-SID FDB is a set
    # of its own and is in neither list - 1.6 MB that no named test reads.
    assert "prod-vsp7520-fe9.4.2" in mb.WEFT_CAPTURES
    assert "prod-vsp7520-fe9.4.2-isid-fdb" not in mb.WEFT_CAPTURES
    assert "prod-vsp7520-fe9.4.2-isid-fdb" not in theirs.BUNDLED_CAPTURES
    # and the tests that read them travel no further than the captures do
    shipped = set(mb.part_files(weft))
    assert "tests/test_ers.py" not in shipped
    assert "tests/test_junos.py" not in shipped
    assert "tests/test_parsing.py" in shipped          # the core one still does


def test_the_vendored_library_suite_passes_from_an_unpacked_copy(
        bundle: tuple[ModuleType, Path], tmp_path: Path) -> None:
    """`pytest` in `vendor/fabric-weft` of an unpacked bundle, which is the
    stated reason its suite travels at all: *"the only way to prove the parser
    there"*.

    No test ran it until 2026-12-13, and it had stopped passing - nine
    failures, every one a FileNotFoundError for a capture set or a data file
    the bundle did not carry. Comparing the two capture lists was meant to
    catch exactly that and could not, because a list says nothing about what a
    test reads BY NAME (D48).
    """
    mb, script = bundle
    _run(script, cwd=tmp_path)
    weft = tmp_path / mb.FOLDER / "vendor" / "fabric-weft"
    assert weft.is_dir(), "the library did not unpack"

    done = subprocess.run([sys.executable, "-m", "pytest", "-q",
                           "-p", "no:cacheprovider"],
                          cwd=weft, env={**os.environ, "PYTHONPATH": str(weft / "src")},
                          capture_output=True, text=True, check=False)

    assert done.returncode == 0, done.stdout[-3000:]
    summary = done.stdout.strip().splitlines()[-1]
    assert "failed" not in summary, summary
    assert "error" not in summary, summary


def test_the_library_suite_ships_but_not_its_own_bundle_tests() -> None:
    """A vendored copy is a library, not a buildable checkout: fabric-weft's
    `tools/` is not shipped, so its `test_make_bundle.py` cannot even import.
    Five collection errors in the one command that is supposed to prove the
    install - measured, before it was left out."""
    mb = _load()
    weft = next(p for p in mb.PARTS if p.label == "fabric-weft")
    if not (weft.root / ".git").exists():
        pytest.skip(f"no fabric-weft checkout at {weft.root}")
    shipped = set(mb.part_files(weft))
    assert "tests/test_tables.py" in shipped
    assert "tests/conftest.py" in shipped
    assert "tests/test_make_bundle.py" not in shipped
    # nothing executable out of tools/ - but one data file, the command list
    # test_session_read_only.py reads to prove the read-only guard (D48)
    assert [n for n in shipped if n.startswith("tools/")] == [
        "tools/capture_commands.txt"]
