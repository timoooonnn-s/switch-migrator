#!/usr/bin/env python3
"""Pack switch-migrator into ONE self-extracting text file, e.g. to send it by mail -
together with fabric-weft, the Fabric Engine parser its MAC check reads with, from the
sibling checkout ../fabric-engine-parser (into vendor/). The MAC check itself
(migration_check) is part of switch-migrator since D14 and needs no vendoring.

    python3 tools/make-bundle.py            ->  dist/switch-migrator-bundle-<versions>.py
    python3 tools/make-bundle.py --force    ->  replace a bundle of the same name
    python3 tools/make-bundle.py --out DIR  ->  write it to DIR instead of dist/

The file name carries both versions (__version__ of each, which must match its
pyproject.toml), so bump one before shipping changed contents: two different bundles must
never share a name, or someone installs the wrong one.

On the target machine:

    python3 switch-migrator-bundle-<versions>.py           # inside an existing copy (or its
                                                            # git checkout): update in place;
                                                            # elsewhere: a new ./switch-migrator
    python3 switch-migrator-bundle-<versions>.py /srv/sm   # unpack / update exactly there
    python3 switch-migrator-bundle-<versions>.py --list    # only show what is inside

The bundle is plain ASCII (a base64-encoded tar.gz) with a SHA-256 checksum, so a damaged
attachment is detected before anything is written. It never contains, overwrites or removes
the site's own files (config.yaml, switches.yaml, inventories, profiles.yaml, output/,
snapshots, .venv), so it is also the way to update. Only files under git are packed - as
they are on disk, uncommitted edits included (they are listed). council/ and docs/lab/
stay home, and of tests/fixtures/ only BUNDLED_CAPTURES: the test suite ships (running it is how an
install is proved on a machine nobody can log into) but our archive of release shapes and
lab captures does not, and the tests that read one of those sets skip and say so.
BOTH suites ship, ours and the library's (WEFT_CAPTURES for its captures), because the
library parses the migration-night path since D27 and `pytest vendor/fabric-weft/tests`
on the server is the only way to prove it there. A module of a shipped package that is
not in git is refused outright (D29): the shipped suite cannot catch that one, because
an editable install here answers the import from this working tree.

Building needs git and both checkouts. Unpacking needs Python 3.8+ and nothing else.
Then the bundle prints two pip steps, in the order they must run: the third-party packages
from the index, pinned by constraints.txt, then our own two packages with --no-index. The
same contents always give the same checksum, so rebuilding an unchanged tree is a no-op.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import re
import subprocess
import sys
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Part:
    """One git checkout that goes into the bundle."""

    label: str           # its name, as the bundle's title gives it
    root: Path
    prefix: str          # where its files land inside the bundle; "" = the top level
    ship: str            # regex: which of its tracked files are shipped
    version_file: str    # holds its __version__
    leaves_home: str     # what `ship` keeps out, for the one line that says so


# --- what this bundle is (the only part that differs between the projects) ----------------
FOLDER = "switch-migrator"              # the folder a fresh unpack creates
WORK = ROOT.parent                      # the sibling checkout of the one library left
# fabric-weft, which the collectors and the MAC check parse Fabric Engine output with:
# its package, its suite and the captures that suite needs - everything we wrote.
# migration_check is no longer here: it is switch-migrator's own package (D14), so Part
# one below ships it, its tests, its fixtures and its decision records like any other
# tracked file - commit a new one before building.
# fabric-weft's own capture sets, as ITS tools/make-bundle.py ships them. The
# library parses the migration-night path since D27, so its suite travels with
# it: `pytest` in vendor/fabric-weft on the server is the only way to prove the
# parser there, and 181 files is a cheap way to be able to. One list in each
# repository, pinned against the other by test_make_bundle.py.
WEFT_CAPTURES = ("prod-vsp7254-voss8.10", "fe-9.4-gns3-lab6-fe-01",
                 "fe-9.4-gns3-lab6-fe-04", "fe-9.4-gns3-r5-node-a",
                 "fe-9.4-gns3-factory", "fe-9.4-gns3-r1-after-paste",
                 # Read BY NAME by a test that ships, so a bundle without them
                 # is a suite that fails - measured 2026-12-13 by running
                 # `pytest` in the unpacked `vendor/fabric-weft`, which no test
                 # here did until then: 9 failures, all FileNotFoundError.
                 # They are not in the library's own BUNDLED_CAPTURES either,
                 # so ITS bundle has the same hole - reported, not fixed here.
                 "fe-9.4-gns3-lab2-fe-04",      # test_parsing, test_session_*
                 "fe-9.4-gns3-lab4-fe-01",      # test_parsing
                 "fe-9.4-gns3-r1-fe-03",        # test_counts, test_parsing
                 "prod-vsp7400-dvr-controller-9.1",  # test_column_overflow
                 # The production VSP-7520 on 9.4.2.0, added 2026-12-14. VOSS -
                 # the platform this tool migrates TO - read by the library
                 # parsers this tool actually calls, which is why it ships where
                 # the library's ERS and Junos sets stay home (D48). Its
                 # `show mlt i-sid` and `show lacp interface` are read by name by
                 # `test_parsing.py`, so the vendored suite fails without it.
                 # It became affordable the same day: its I-SID FDB moved into
                 # `prod-vsp7520-fe9.4.2-isid-fdb/`, which does NOT ship, taking
                 # the set from 1.7 MB to ~168 KB.
                 "prod-vsp7520-fe9.4.2")
_WEFT_KEPT = "|".join(re.escape(n) for n in WEFT_CAPTURES)
# Tests of the library that do NOT travel, each for its own reason:
#
#   test_make_bundle.py  a vendored copy is a library, not a buildable
#       checkout, so it cannot even import (its tools/ is not here) - and its
#       bundle is tested in its own repository, where that is the point.
#   test_ers.py, test_junos.py  they read `ers-7.9-work/`, `junos-doc-derived/`
#       and `junos-doc-derived-ae-parents/` BY NAME, and those capture sets
#       stay home (the engineer's call, 2026-12-13: this is an ERS->VOSS
#       migration, nobody at the site runs Junos, and a capture does not leave
#       the building to test a parser nobody there calls). Shipping the test
#       without the fixture is five failures in the one command that is meant
#       to prove the install.
_WEFT_TESTS_LEFT_HOME = ("test_make_bundle.py", "test_ers.py", "test_junos.py")
_WEFT_SKIP = "|".join(re.escape(n) for n in _WEFT_TESTS_LEFT_HOME)
_LIBRARY = (r"^(pyproject\.toml|README\.md|LICENSE|src/"
            rf"|tests/(?!(?:{_WEFT_SKIP})$)(?:[^/]+\.py|fixtures/README\.md)$"
            rf"|tests/fixtures/(?:{_WEFT_KEPT})/"
            # ...and one data file out of its tools/: the list of commands its
            # capture tool sends, which `tests/test_session_read_only.py`
            # reads to prove that every one of them passes the read-only
            # guard. Of everything in that suite this is the test a site has
            # most reason to run - it is the proof that nothing here can write
            # to a switch - and without the file it is a FileNotFoundError.
            r"|tools/capture_commands\.txt$)")
# The capture sets the suite is shipped with. `tests/` goes in - the suite run from the
# unpacked copy is how an install is proved on a machine we cannot see - but of
# `tests/fixtures/` only these: the rest is our archive of release shapes and lab runs,
# evidence we need and the site does not (and captures do not leave the building twice).
# `tests/captures.py` skips on exactly this list, so the shipped suite PASSES, saying
# which sets stayed home; test_make_bundle.py pins the two lists against each other.
BUNDLED_CAPTURES = ("ers", "voss")
_KEPT = "|".join(BUNDLED_CAPTURES)
# docs/lab/: configs generated for the GNS3 paste tests - lab material, no use on site
_MIGRATOR = rf"^(?!council/)(?!docs/lab/)(?!tests/fixtures/(?!(?:{_KEPT})/))"
PARTS = (
    Part("switch-migrator", ROOT, "", _MIGRATOR, "switch_migrator/__init__.py",
         f"council/, docs/lab/, and every capture set but "
         f"{', '.join(n + '/' for n in BUNDLED_CAPTURES)}"),
    Part("fabric-weft", WORK / "fabric-engine-parser", "vendor/fabric-weft/",
         _LIBRARY, "src/fabric_weft/__init__.py",
         "its docs, its tools, its council and every capture set but "
         f"{', '.join(n + '/' for n in WEFT_CAPTURES)}"),
)
# the site's own files: never packed, never overwritten, never removed by an update
SITE_FILES = (
    r"(^|/)(config\.yaml|switches\.yaml|profiles\.yaml|output|snapshots?|raw|dist|\.git"
    r"|\.venv|venv|\.claude|__pycache__|\.DS_Store)(/|$)"
    r"|(^|/)inventory(?![^/]*\.example\.)[^/]*\.ya?ml$"
    r"|(^|/)(snapshot|manifest|mac-check)[^/]*\.json$|\.(pyc|log|xlsx)$"
)
REQUIRES = (3, 11)                      # the tool's own Python floor (pyproject)
# in this order, inside the target: first everything from the index, at the tested
# versions; then our two packages from vendor/ and here - --no-index, so pip never
# looks their names up on an index (they are not reserved on PyPI)
INSTALL = (
    "-c constraints.txt -r requirements.txt setuptools",
    "--no-index --no-build-isolation -e vendor/fabric-weft -e .",
)
EXAMPLES = (("config.yaml", "config.example.yaml"),
            ("switches.yaml", "switches.example.yaml"))
# both entry points of the one package: the second proves the MAC check still runs alone
CHECK = ".venv/bin/switch-migrator --version && .venv/bin/migration-check --version"
# the two suites, which is how an install is proved on a machine nobody can log into.
# They are separate runs: this package's pyproject points pytest at tests/ only, and
# the library sits under vendor/ with a pyproject of its own.
SUITES = (".venv/bin/python -m pytest -q",
          ".venv/bin/python -m pytest -q vendor/fabric-weft/tests")
NOTES = (
    "Network: the first pip step needs the package index (or pip --proxy ...); the second "
    "none.",
    "Where:   the files above belong in this folder, or in ~/.config/switch-migrator "
    "or /etc/switch-migrator - whichever holds a config.yaml wins, and the working "
    "directory decides nothing. 'switch-migrator --where' prints the one it uses.",
)
# ------------------------------------------------------------------------------------------

_VERSION_RE = re.compile(r'^__version__ = "([^"]+)"', re.MULTILINE)
_PYPROJECT_VERSION_RE = re.compile(r'^\[project\][^\[]*?^version = "([^"]+)"',
                                   re.MULTILINE | re.DOTALL)
_PAYLOAD_LINE = 76


class BundleError(Exception):
    """The bundle cannot be built as asked."""


def _git(root: Path, *args: str) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), *args, "-z"], capture_output=True,
                          check=False)
    if done.returncode:
        raise BundleError(f"{root}: git {' '.join(args)} failed - bundles are built from "
                          f"a git checkout ({done.stderr.decode(errors='replace').strip()})")
    return [n for n in done.stdout.decode("utf-8").split("\0") if n]


def part_files(part: Part) -> list[str]:
    """The part's shipped files, relative to its root. What is left out and why is said."""
    site = re.compile(SITE_FILES)
    ship = re.compile(part.ship)
    for name in _git(part.root, "ls-files", "--others", "--exclude-standard"):
        print(f"  not included ({part.label}, not in git - commit it to ship it): {name}")
    for name in _git(part.root, "ls-files", "--modified"):
        print(f"  packed with UNCOMMITTED changes ({part.label}): {name}")
    names = []
    left_home = 0
    for name in _git(part.root, "ls-files", "--cached"):
        if not (part.root / name).is_file():
            continue
        if not ship.search(name):
            left_home += 1
            continue
        if site.search(name):
            print(f"  not included ({part.label}, a site file even though tracked): {name}")
            continue
        names.append(name)
    if left_home:
        print(f"  not included ({part.label}, {part.leaves_home}): {left_home} files")
    return sorted(names)


def missing_files(part: Part) -> list[str]:
    """Files that are not in git but that `ship` would carry if they were.

    Worth its own check, because nothing else notices in time. A bundle is
    built from git, so a module that is only on disk is left out - and the
    shipped test suite does NOT catch a missing PACKAGE module on a machine
    that has a checkout: `pip install -e` puts a finder on sys.meta_path, which
    is consulted BEFORE sys.path, so the unpacked copy's package answers the
    missing submodule from the working tree and every test passes. Measured
    with `switch_migrator/identifiers.py` untracked: `switch_migrator.__init__`
    loaded from the unpacked folder, `switch_migrator.identifiers` from the
    developer's tree, 692 tests passed, and the same folder on the work server
    is an ImportError on the first command.

    A missing test HELPER is caught by running the shipped suite (nothing
    shadows `tests/`), but by then it is four collection errors inside a
    subprocess. Both are the same mistake, so both are refused here, by the
    same rule: git does not have it, and `ship` says it should travel.

    It is not only about Python. A FIXTURE a shipped test reads by name is the
    same mistake with the same shape - the dev tree has it, the bundle does
    not, and the failure happens on the server. `tests/fixtures/
    fe-9.4-gns3-r1-after-paste/` was exactly that: the only capture anywhere
    with an MLT range in an I-SID binding, added together with the test that
    reads it, and this check said nothing because it only looked at `.py`.

    `ls-files --others --exclude-standard` is the right source: it honours
    .gitignore, so `vendor/` and `.venv/` are out of the question, and it is
    the same list the build already prints one line each for.
    """
    ship = re.compile(part.ship)
    site = re.compile(SITE_FILES)
    return [name for name in _git(part.root, "ls-files", "--others", "--exclude-standard")
            if ship.search(name) and not site.search(name)]


def part_version(part: Part) -> str:
    """__version__ of the part, which must agree with its pyproject.toml."""
    text = (part.root / part.version_file).read_text(encoding="utf-8")
    found = _VERSION_RE.search(text)
    if found is None:
        raise BundleError(f"no __version__ in {part.root / part.version_file}")
    pyproject = (part.root / "pyproject.toml").read_text(encoding="utf-8")
    declared = _PYPROJECT_VERSION_RE.search(pyproject)
    if declared is not None and declared.group(1) != found.group(1):
        raise BundleError(f"{part.label}: {part.version_file} says {found.group(1)}, "
                          f"pyproject.toml says {declared.group(1)} - make them agree")
    return found.group(1)


def pack(files: list[tuple[Path, str]]) -> bytes:
    """A tar.gz of (path on disk, name in the bundle). Deterministic: no dates, no owners,
    so the same contents always give the same bytes and the same checksum."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path, name in files:
            data = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
            tar.addfile(info, io.BytesIO(data))
    return gzip.compress(buf.getvalue(), compresslevel=9, mtime=0)


def render(name: str, version: str, title: str, raw: bytes) -> str:
    """The extractor script with everything filled in."""
    payload = base64.b64encode(raw).decode("ascii")
    values = {
        "TITLE": title,
        "NAME": name,
        "FOLDER": FOLDER,
        "VERSION": version,
        "VERSION_FILE": PARTS[0].version_file,
        "MANIFEST": f".{FOLDER}-files",
        "CREATED": time.strftime("%Y-%m-%d %H:%M"),
        "SHA256": hashlib.sha256(raw).hexdigest(),
        "SITE_FILES": repr(SITE_FILES),
        "REQUIRES": repr(REQUIRES),
        "INSTALL": repr(INSTALL),
        "EXAMPLES": repr(EXAMPLES),
        "CHECK": CHECK,
        "SUITES": repr(SUITES),
        "NOTES": repr(NOTES),
    }
    text = EXTRACTOR
    for key, value in values.items():
        text = text.replace(f"@@{key}@@", value)
    lines = (payload[i:i + _PAYLOAD_LINE] for i in range(0, len(payload), _PAYLOAD_LINE))
    return text.replace("@@PAYLOAD@@", "\n".join(lines))


def existing_sha(path: Path) -> str | None:
    """The checksum recorded in a bundle that is already there, or None."""
    try:
        head = path.read_text(encoding="ascii", errors="replace")[:8192]
    except OSError:
        return None
    found = re.search(r'^SHA256 = "([0-9a-f]+)"', head, re.MULTILINE)
    return found.group(1) if found else None


def build(out_dir: Path, force: bool = False) -> Path:
    """Write the bundle; returns its path."""
    files: list[tuple[Path, str]] = []
    versions = []
    absent: list[str] = []
    for part in PARTS:
        versions.append((part.label, part_version(part)))
        absent += [f"  {part.label}: {n}" for n in missing_files(part)]
        files += [(part.root / n, part.prefix + n) for n in part_files(part)]
    if absent:
        raise BundleError(
            "these files would travel in this bundle and git does not have "
            "them, so they would be missing from it:\n" + "\n".join(absent)
            + "\n`git add` them - tracked is enough, a commit is not needed - and build "
              "again. A missing module of a shipped PACKAGE does not fail the shipped "
              "suite on this machine, because an editable install answers the import "
              "from this working tree; on the server it is an ImportError on the first "
              "command. A missing test helper fails the shipped suite, as four "
              "collection errors inside a subprocess, and a missing fixture as "
              "a test that cannot find its capture.")
    version = versions[0][1]
    name = "-".join([f"{FOLDER}-bundle-{version}",
                     *(f"{label}-{ver}" for label, ver in versions[1:])]) + ".py"
    title = " + ".join(f"{label} {ver}" for label, ver in versions)
    raw = pack(files)
    digest = hashlib.sha256(raw).hexdigest()
    out = out_dir / name
    old = existing_sha(out)
    if old == digest:
        print(f"{out} is already up to date (same contents).")
        return out
    if old and not force:
        raise BundleError(
            f"{out} exists already with DIFFERENT contents. Two bundles must never share "
            f"a name - someone would install the wrong one. Bump __version__ in "
            f"{PARTS[0].version_file} and pyproject.toml (now {version}), then build "
            f"again. --force overrides.")
    out_dir.mkdir(parents=True, exist_ok=True)
    text = render(name, version, title, raw)
    out.write_text(text, encoding="ascii", newline="\n")
    print(f"{title}: {len(files)} files -> {out} ({(len(text) + 1023) // 1024} KB)")
    print(f"SHA-256 of the contents: {digest}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true",
                        help="replace a bundle of the same name with different contents")
    parser.add_argument("--out", type=Path, default=ROOT / "dist",
                        help="where to write the bundle (default: dist/)")
    args = parser.parse_args(argv)
    try:
        build(args.out, force=args.force)
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


# The self-extracting script. Kept to Python 3.8 and the standard library: it is the
# one thing that has to run on a machine where nothing is installed yet.
EXTRACTOR = r'''#!/usr/bin/env python3
"""@@TITLE@@ - self-extracting bundle, created @@CREATED@@.

    python3 @@NAME@@
        inside a folder that already holds @@FOLDER@@ (e.g. its git checkout): update
        it in place; anywhere else: unpack into a new folder ./@@FOLDER@@
    python3 @@NAME@@ TARGET_DIR
        unpack / update exactly there
    python3 @@NAME@@ --list
        show the contents only

Files a newer version no longer has are removed - but only files a bundle installed
(listed in @@MANIFEST@@). .git, .venv, the site's own configuration and output, and any
other file of yours are never touched. Python 3.8+, standard library only.
"""
import base64
import hashlib
import io
import os
import re
import sys
import tarfile

FOLDER = "@@FOLDER@@"
VERSION = "@@VERSION@@"
SHA256 = "@@SHA256@@"
MANIFEST = "@@MANIFEST@@"
VERSION_FILE = "@@VERSION_FILE@@"
SITE_FILES = re.compile(@@SITE_FILES@@)
REQUIRES = @@REQUIRES@@
INSTALL = @@INSTALL@@
EXAMPLES = @@EXAMPLES@@
CHECK = "@@CHECK@@"
SUITES = @@SUITES@@
NOTES = @@NOTES@@
# a change to one of these means: run the pip steps again
DEPENDENCY_FILES = re.compile(r"(^|/)(pyproject\.toml|(requirements|constraints)[^/]*\.txt)$")
PAYLOAD = """
@@PAYLOAD@@
"""


def safe(name):
    """A plain relative name inside the target that is not a site file."""
    parts = name.split("/")
    return (bool(name) and not name.startswith("/") and "\\" not in name
            and ".." not in parts and name != MANIFEST and not SITE_FILES.search(name))


def installed_version(folder):
    """The version already in that folder, or None when there is none."""
    try:
        with open(os.path.join(folder, *VERSION_FILE.split("/")), encoding="utf-8") as f:
            found = re.search(r'^__version__ = "([^"]+)"', f.read(), re.M)
    except OSError:
        return None
    return found.group(1) if found else "?"


def as_numbers(version):
    return [int(p) if p.isdigit() else 0 for p in re.split(r"[._-]", version or "")]


def read_payload():
    raw = base64.b64decode("".join(PAYLOAD.split()))
    if hashlib.sha256(raw).hexdigest() != SHA256:
        sys.exit("ERROR: the bundle is damaged (checksum mismatch) - nothing was written. "
                 "Please send it again.")
    tar = tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz")
    members = tar.getmembers()
    for m in members:                       # only plain files with safe, relative names
        if not m.isfile() or not safe(m.name):
            sys.exit("ERROR: unexpected entry %r in the bundle - nothing was written." % m.name)
    return tar, members


def choose_target(argv):
    if len(argv) > 1:
        return os.path.abspath(argv[1])
    if installed_version(os.getcwd()):
        return os.getcwd()                  # run inside an existing copy: update it in place
    return os.path.abspath(FOLDER)


def confirm_downgrade(here):
    print("  WARNING: %s is already installed there - this bundle is OLDER (%s)." % (here, VERSION))
    try:
        answer = input("  Install the older version anyway? [y/N] ")
    except EOFError:
        answer = ""
    return answer.strip().lower() == "y"


def write_files(tar, members, target):
    """Write what differs; returns the names that were created or updated."""
    changed = []
    for m in members:
        path = os.path.join(target, *m.name.split("/"))
        data = tar.extractfile(m).read()
        try:
            with open(path, "rb") as f:
                same = f.read() == data
        except OSError:
            same = None                     # a new file
        if not same:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as out:
                out.write(data)
            print("  %s %s" % ("updated" if same is False else "created", m.name))
            changed.append(m.name)
        os.chmod(path, 0o755 if m.mode & 0o111 else 0o644)
    return changed


def remove_dropped(target, names):
    """Remove what an earlier bundle installed and this one no longer has."""
    try:
        with open(os.path.join(target, MANIFEST), encoding="utf-8") as f:
            previous = set(line.strip() for line in f if safe(line.strip()))
    except OSError:
        previous = set()
    for name in sorted(previous - names):
        path = os.path.join(target, *name.split("/"))
        if os.path.isfile(path):
            os.remove(path)
            print("  removed %s" % name)
            folder = os.path.dirname(path)
            while folder != target and not os.listdir(folder):
                os.rmdir(folder)
                folder = os.path.dirname(folder)
    with open(os.path.join(target, MANIFEST), "w", encoding="utf-8") as f:
        f.write("".join(n + "\n" for n in sorted(names)))


def next_steps(target, changed):
    python = "python%d.%d" % REQUIRES
    if sys.version_info[:2] < REQUIRES:
        print("Python: this python3 is %d.%d; the tool needs %d.%d or newer - create the venv"
              " with that one (e.g. %s)." % (sys.version_info[0], sys.version_info[1],
                                               REQUIRES[0], REQUIRES[1], python))
    else:
        python = "python3"
    steps = ["         .venv/bin/pip install %s" % step for step in INSTALL]
    if not os.path.isdir(os.path.join(target, ".venv")):
        print("Install: cd %s" % target)
        print("         %s -m venv .venv" % python)
        print("\n".join(steps))
    elif any(DEPENDENCY_FILES.search(n) for n in changed):
        print("Update:  the dependencies changed - cd %s, then" % target)
        print("\n".join(steps))
    else:
        print("Update:  .venv is there and the dependencies did not change - nothing to install.")
    for site, example in EXAMPLES:
        if not os.path.exists(os.path.join(target, site)) \
                and os.path.exists(os.path.join(target, example)):
            print("Config:  cd %s && cp %s %s   (then fill it in)" % (target, example, site))
    if os.path.isdir(os.path.join(target, ".git")):
        print("Git:     cd %s && git status   (then commit + push as usual)" % target)
    for line in NOTES:
        print(line)
    print("Check:   cd %s && %s" % (target, CHECK))
    for suite in SUITES:
        print("Prove:   cd %s && %s" % (target, suite))


def main(argv):
    tar, members = read_payload()
    with tar:
        if argv[1:2] == ["--list"]:
            for m in members:
                print("%8d  %s" % (m.size, m.name))
            return
        target = choose_target(argv)
        here = installed_version(target)
        print("@@TITLE@@ -> %s%s\n" % (target, "   (replacing %s)" % here if here else ""))
        if here and as_numbers(here) > as_numbers(VERSION) and not confirm_downgrade(here):
            print("  Nothing changed.")
            return
        changed = write_files(tar, members, target)
    names = set(m.name for m in members)
    remove_dropped(target, names)
    unchanged = len(members) - len(changed)
    if unchanged:
        print("  %d file(s) unchanged" % unchanged)
    print("\n@@TITLE@@ is in %s\n" % target)
    next_steps(target, changed)


if __name__ == "__main__":
    main(sys.argv)
'''


if __name__ == "__main__":
    sys.exit(main())
