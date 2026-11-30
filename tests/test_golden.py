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

    # Cross-check against the real JMP 16 column-level values. The walk is
    # driven by the JMP block so a renamed field is a MISSING_KEY, never a
    # silently smaller comparison.
    jmp_block = expected.get("jmp_reference")
    assert isinstance(jmp_block, dict), (
        f"{case['id']}: expected file has no jmp_reference - re-run "
        "tests/jmp_ref/build_jmp_reference.py then generate_golden --force")
    vg.compare(jmp_block, vg.project_to_jmp(jmp_block, actual),
               "jmp_reference", case["id"], int(expected["n"]),
               float(TOL["absolute"]), float(TOL["relative"]), diffs)

    hard = [d for d in diffs if d["classification"] == "FAIL"]
    assert not hard, "\n".join(
        f"{d['path']}: {d.get('expected')} -> {d.get('actual')}"
        for d in hard)


def test_jmp_reference_coverage():
    """Every case carries a complete real-JMP column-level reference.

    Guards against the reference silently shrinking: 8 descriptive fields and
    all eleven report percentiles, per case. The only accepted nulls are the
    skewness/kurtosis JMP itself reports as n/a (n<5 or zero variance).
    """
    scalars = ("n", "mean", "sd", "min", "max", "median", "skew", "kurt")
    for case in CASES:
        rec = json.loads(
            (GOLDEN / case["expected_file"]).read_text(encoding="utf-8"))
        jmp = rec["jmp_reference"]
        assert sorted(jmp["descriptives"]) == sorted(scalars)
        assert sorted(jmp["quantiles"]) == sorted(
            [f"{p:g}" for p in [0, 0.5, 2.5, 10, 25, 50,
                                75, 90, 97.5, 99.5, 100]])
        for key in ("n", "mean", "sd", "min", "max", "median"):
            assert jmp["descriptives"][key] is not None, (
                f"{case['id']}: JMP {key} is null")
        for key in ("skew", "kurt"):
            if jmp["descriptives"][key] is None:
                assert case["id"] in ("normal_tiny_n3", "constant"), (
                    f"{case['id']}: unexpected null JMP {key}")
        for key, val in jmp["quantiles"].items():
            assert val is not None, f"{case['id']}: JMP q{key} is null"
        assert jmp["descriptives"]["n"] == rec["n"]


def test_manifest_integrity():
    assert MANIFEST["counts"]["total"] == len(CASES)
    assert all((GOLDEN / c["expected_file"]).is_file() for c in CASES)
    assert all((GOLDEN / c["csv_file"]).is_file() for c in CASES)
    # Column-level values now come from licensed JMP; only Minitab and the
    # platform-level JMP numbers are still pending.
    auth = MANIFEST["authority"]
    assert "COLUMN-LEVEL VALUES VERIFIED" in auth["jmp_minitab"]
    assert "PENDING" in auth["jmp_minitab"]
    assert "Type 6" in auth["quantile_convention"]
    assert "JMP_VERIFIED" in MANIFEST["field_authority"]["quantiles.*"]
    assert "JMP_VERIFIED" in MANIFEST["field_authority"]["jmp_reference"]
    assert MANIFEST["field_authority"]["minitab_reference"] == "PENDING (null)"
    assert "jmp_reference" in MANIFEST["verify_scope"]["compared_now"]
    assert any(d["id"] == "quantile_type6" for d in MANIFEST["decisions"])
