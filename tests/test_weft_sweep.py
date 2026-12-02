"""`tools/weft-sweep.py`: the row-count oracle bites.

The sweep is a tool and not a test on purpose - "fabric-weft has no parser for
this capture" is a legitimate state. But the check it grew on 2026-12-01 is
different in kind: it compares each parser's record count against the row count
the switch printed in its own footer, and that is the one check whose failure
mode is silence. A typo in the regex, an off-by-one in the comparison, or a
footer spelling nobody matched, and the sweep goes on reporting "0 that need a
look" while rows are being dropped - which is exactly the defect the oracle
exists to catch (fabric-weft decision 0026).

So the oracle gets a test, even though the tool does not.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

import captures

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "weft-sweep.py"
# A real 9.4 capture of a table that prints its own count: 12 rows, '12 out of
# 16'. It lives in `voss_94_lab3`, which a bundle leaves at home, so the four
# tests that read it ask for the set and skip without it (tests/captures.py).
# Read through a fixture and not a module constant: the skip then lands on each
# test that needed the file, and the two oracle tests that need no capture -
# and `test_our_own_captures_all_pass_the_oracle`, which sweeps whatever this
# copy does carry - go on running in a thin tree, where they are the only proof
# of the oracle left.
CAPTURE_SET = "voss_94_lab3"
CAPTURE = "show_interfaces_gigabitethernet_fdb_entry.txt"


@pytest.fixture(scope="module")
def real() -> Path:
    return captures.capture_set(CAPTURE_SET) / CAPTURE


@pytest.fixture(scope="module")
def sweep() -> ModuleType:
    spec = importlib.util.spec_from_file_location("weft_sweep", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_count_is_the_largest_tally_and_not_their_sum(sweep) -> None:
    """Multi-table output repeats a tally per table - plain `show mlt` prints
    four, the bare `show interfaces gigabitEthernet` eight. Summing them raised
    31 false alarms when this check was first written."""
    repeated = ("All 1 out of 1 Total Num of mlt displayed\n" * 4)
    assert sweep.counted(repeated) == 1
    assert sweep.counted("12 out of 16 entries in all fdb(s) displayed") == 12
    assert sweep.counted("3 out of 7 entries in all fdb(s) displayed\n"
                         "12 out of 16 entries in all fdb(s) displayed") == 12


def test_output_with_no_tally_has_no_count(sweep) -> None:
    assert sweep.counted("VLAN  MAC  INTERFACE\n695  00:11:22:33:44:55  Port-1/1\n") is None


def test_a_real_capture_passes(sweep, real) -> None:
    flagged, said, _ = sweep.verdict(real)
    assert not flagged, said
    assert said == "ok, 12 records"


def test_a_capture_claiming_more_rows_than_were_read_is_flagged(sweep, real, tmp_path) -> None:
    """The silent-drop shape, simulated the only way it can be without a broken
    parser: raise the switch's own claim. A parser that dropped two rows and a
    switch that printed two more are the same arithmetic."""
    text = re.sub(r"(\d+) out of", lambda m: f"{int(m[1]) + 2} out of",
                  real.read_text(), count=1)
    capture = tmp_path / real.name
    capture.write_text(text)
    flagged, said, detail = sweep.verdict(capture)
    assert flagged
    assert said == "TOO FEW RECORDS (12 of 14)"
    assert "dropped WITHOUT a parse error" in detail


def test_more_records_than_one_footer_counts_is_not_a_finding(sweep, real, tmp_path) -> None:
    """One-sided on purpose: a parser may legitimately build more records than
    the largest single tally, because the tallies belong to separate tables."""
    text = re.sub(r"(\d+) out of", "4 out of", real.read_text(), count=1)
    capture = tmp_path / real.name
    capture.write_text(text)
    flagged, said, _ = sweep.verdict(capture)
    assert not flagged, said


def test_the_sweep_exits_nonzero_when_something_needs_a_look(sweep, real, tmp_path, capsys) -> None:
    text = re.sub(r"(\d+) out of", lambda m: f"{int(m[1]) + 2} out of",
                  real.read_text(), count=1)
    (tmp_path / real.name).write_text(text)
    assert sweep.main([str(tmp_path)]) == 1
    assert "TOO FEW RECORDS" in capsys.readouterr().out


def test_our_own_captures_all_pass_the_oracle(sweep) -> None:
    """The corpus this repository holds, which fabric-weft's own `test_counts.py`
    has never seen. A capture that fails here is either a parser dropping rows or
    a footer shape the oracle reads wrongly - both worth stopping for."""
    too_few = []
    for capture in sweep.captures([]):
        flagged, said, _ = sweep.verdict(capture)
        if flagged and said.startswith("TOO FEW"):
            too_few.append(f"{capture.relative_to(ROOT)}: {said}")
    assert not too_few, "\n".join(too_few)
