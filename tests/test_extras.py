"""Phase 1 optional report features: toggle wiring + zero-regression guard."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pmj.output import process_one  # noqa: E402
from pmj.plots.registry import get_plot  # noqa: E402
from pmj.reports.distribution import DIST_REPORT  # noqa: E402
from pmj.reports.extras import (FEATURE_ORDER, compute_extra_rows,  # noqa: E402
                                parse_extras, resolve_toggles)

GOLDEN = ROOT / "tests" / "golden"
BASELINE = json.loads((ROOT / "tests" / "png_baseline.json").read_text(
    encoding="utf-8"))


def _sha(csv, **kw) -> str:
    with tempfile.TemporaryDirectory() as td:
        png = Path(td) / "out.png"
        process_one(str(csv), str(png), **kw)
        return hashlib.sha256(png.read_bytes()).hexdigest()


def test_parse_extras():
    assert parse_extras("") == ()
    assert parse_extras(None) == ()
    assert parse_extras("boxplot, cdf") == ("boxplot", "cdf")
    assert parse_extras("all") == FEATURE_ORDER
    assert parse_extras(["ppk", "ppk"]) == ("ppk",)
    with pytest.raises(ValueError, match="unknown extra"):
        parse_extras("nope")


def test_toggles_resolve_to_registered_plots():
    assert get_plot("outlier_boxplot").id == "outlier_boxplot"
    assert get_plot("empirical_cdf").id == "empirical_cdf"
    plots, rows = resolve_toggles(
        DIST_REPORT, ("boxplot", "cdf", "ad_p", "ppk"))
    assert plots == ["outlier_boxplot", "empirical_cdf"]
    assert rows == ["ad_p", "ppk"]
    with pytest.raises(ValueError):
        resolve_toggles(DIST_REPORT, ("nope",))


def test_default_path_byte_identical():
    """The shipped path must not drift from the pre-change baseline."""
    csv = GOLDEN / "cases" / "normal_n156.csv"
    assert _sha(csv, lsl=40.0, usl=65.0) == BASELINE["normal_n156"]
    assert _sha(csv, lsl=40.0, usl=65.0,
                size=(3840, 2160)) == BASELINE["var_4K"]
    assert _sha(csv, lsl=40.0, usl=65.0,
                title="Custom title") == BASELINE["var_title"]
    assert _sha(csv, extras=()) == BASELINE["var_no_spec"]


def test_extras_enabled_changes_output():
    pytest.importorskip("scipy", reason="optional features need scipy")
    csv = GOLDEN / "cases" / "normal_n156.csv"
    assert _sha(csv, lsl=40.0, usl=65.0, extras="all") != \
        _sha(csv, lsl=40.0, usl=65.0)


def test_extra_rows_are_english_and_present():
    pytest.importorskip("scipy", reason="optional features need scipy")
    from pmj.data.reader import load_dataset
    from pmj.reports.layout import build_context
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(GOLDEN / "cases" / "normal_n156.csv"))
    st = compute_stats(ds.values, 40.0, 65.0)
    rows = compute_extra_rows(["ad_p", "ppk"], build_context(ds, st))
    labels = [r[1] for r in rows]
    assert "Extended Statistics" in labels
    assert any("Anderson-Darling" in x for x in labels)
    assert "Pp (overall)" in labels and "Ppk (overall)" in labels
    assert all(r[0] in ("H", "R") for r in rows)
    assert all(isinstance(r[2], str) and (r[0] == "H" or r[2]) for r in rows)


def test_extras_modules_do_not_import_scipy():
    """Importing the new modules must not drag scipy into the default chain."""
    code = (
        "import sys, jmp_dist, pmj.plots.extras, pmj.reports.extras; "
        "print('scipy' in sys.modules, "
        "'pmj.stats.inference' in sys.modules, "
        "'pmj.stats.scipy_ref' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False False False", \
        out.stdout + out.stderr
