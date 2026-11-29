"""Which capture sets this copy of the tree carries, and skipping what it does not.

A bundle (`tools/make-bundle.py`) ships the suite, but of `tests/fixtures/` only
the base captures - `ers/` and `voss/`. The rest is our archive of release
shapes and lab runs: the evidence this parser package is built on, and dead
weight for the site that gets the tool by mail.

So every test that reads one of the other sets asks for it here. A copy without
it reports a skip and the reason instead of a `FileNotFoundError`, which is what
lets `pytest` pass from an unpacked bundle - with what it could not prove on the
screen rather than hidden. A set that IS shipped and still missing is a broken
copy, not a thin one, and fails as it always did.
"""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
# exactly what tools/make-bundle.py ships; tests/test_make_bundle.py pins the pair
BUNDLED = ("ers", "voss")


def _why(name: str) -> str:
    kept = ", ".join(f"{n}/" for n in BUNDLED)
    return (f"tests/fixtures/{name}/ is not in this copy of the tree - a bundle ships "
            f"only {kept} (tools/make-bundle.py)")


def capture_set(name: str) -> Path:
    """`tests/fixtures/<name>/`, or a skip when this copy does not carry it.

    Call it where the capture is read - inside the test, a helper or a pytest
    fixture - so the skip lands on the test that needed it.
    """
    path = FIXTURES / name
    if name not in BUNDLED and not path.is_dir():
        pytest.skip(_why(name))
    return path


def needs(name: str) -> pytest.MarkDecorator:
    """A mark for a test, or a whole module as `pytestmark`, whose capture set
    may have stayed home: for the modules that read theirs from a module-level
    constant, where a skip from inside the test body would come too late."""
    return pytest.mark.skipif(name not in BUNDLED and not (FIXTURES / name).is_dir(),
                              reason=_why(name))
