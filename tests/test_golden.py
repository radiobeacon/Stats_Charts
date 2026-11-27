"""pytest entry point for the golden comparison dataset.

    python -m pytest tests/test_golden.py -q

Each case is a separate test. Known small-sample / degenerate-numeric
differences (see verify_golden._classify) are reported but do not fail the
suite; any other difference is a hard failure. Neither scipy nor matplotlib
is needed here - expected values are static JSON.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden"
sys.path.insert(0, str(GOLDEN))

import verify_golden as vg  # noqa: E402

MANIFEST = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))
CASES = MANIFEST["cases"]
TOL = MANIFEST["tolerances"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_golden_case(case):
    expected = json.loads(
        (GOLDEN / case["expected_file"]).read_text(encoding="utf-8"))
    csv_path = GOLDEN / case["csv_file"]
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    assert digest == expected["csv_sha256"], (
        "input CSV changed - regenerate the golden dataset with --force")

    actual = vg.actual_values(csv_path, *case["spec"])
    diffs: list = []
    vg.compare(expected, actual, "", case["id"], int(expected["n"]),
               float(TOL["absolute"]), float(TOL["relative"]), diffs)
    hard = [d for d in diffs if d["classification"] == "FAIL"]
    assert not hard, "\n".join(
        f"{d['path']}: {d.get('expected')} -> {d.get('actual')}"
        for d in hard)


def test_manifest_integrity():
    assert MANIFEST["counts"]["total"] == len(CASES)
    assert all((GOLDEN / c["expected_file"]).is_file() for c in CASES)
    assert all((GOLDEN / c["csv_file"]).is_file() for c in CASES)
    assert MANIFEST["authority"]["jmp_minitab"].startswith("NOT AVAILABLE")
