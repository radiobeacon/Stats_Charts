"""Phase 1 report features: default-on wiring + dual-baseline regression guard."""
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
from pmj.reports.distribution import DIST_REPORT, build_figure  # noqa: E402
from pmj.reports.extras import (DEFAULT_EXTRAS, FEATURE_ORDER,  # noqa: E402
                                compute_extra_rows, parse_extras,
                                resolve_extras, resolve_toggles)

GOLDEN = ROOT / "tests" / "golden"
BASELINE_DEFAULT = json.loads((ROOT / "tests" / "png_baseline.json").read_text(
    encoding="utf-8"))
BASELINE_CLASSIC = json.loads(
    (ROOT / "tests" / "png_baseline_classic.json").read_text(encoding="utf-8"))
CSV = GOLDEN / "cases" / "normal_n156.csv"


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
    assert parse_extras("NONE") == ()
    assert parse_extras("off") == ()
    assert parse_extras(["ppk", "ppk"]) == ("ppk",)
    with pytest.raises(ValueError, match="unknown extra"):
        parse_extras("nope")


def test_default_is_all_features_on():
    assert DEFAULT_EXTRAS == FEATURE_ORDER
    assert resolve_extras() == FEATURE_ORDER
    assert resolve_extras(None) == FEATURE_ORDER
    assert resolve_extras("") == ()
    assert resolve_extras("none") == ()
    assert resolve_extras("ppk") == ("ppk",)


def test_toggles_resolve_to_registered_plots():
    assert get_plot("outlier_boxplot").id == "outlier_boxplot"
    assert get_plot("empirical_cdf").id == "empirical_cdf"
    plots, rows = resolve_toggles(
        DIST_REPORT, ("boxplot", "cdf", "ad_p", "ppk"))
    assert plots == ["outlier_boxplot", "empirical_cdf"]
    assert rows == ["ad_p", "ppk"]
    with pytest.raises(ValueError):
        resolve_toggles(DIST_REPORT, ("nope",))


def test_default_path_matches_baseline():
    """Shipped default (all features on) is reproducible byte-for-byte."""
    pytest.importorskip("scipy", reason="default report needs scipy")
    assert _sha(CSV, lsl=40.0, usl=65.0) == BASELINE_DEFAULT["normal_n156"]
    assert _sha(CSV, lsl=40.0, usl=65.0,
                size=(3840, 2160)) == BASELINE_DEFAULT["var_4K"]
    assert _sha(CSV, lsl=40.0, usl=65.0,
                title="Custom title") == BASELINE_DEFAULT["var_title"]
    assert _sha(CSV, extras=None) == BASELINE_DEFAULT["var_no_spec"]


def test_classic_path_byte_identical():
    """``--no-extras`` reproduces the pre-Phase-1 PNGs exactly."""
    assert _sha(CSV, lsl=40.0, usl=65.0,
                extras="") == BASELINE_CLASSIC["normal_n156"]
    assert _sha(CSV, lsl=40.0, usl=65.0, size=(3840, 2160),
                extras="none") == BASELINE_CLASSIC["var_4K"]
    assert _sha(CSV, lsl=40.0, usl=65.0, title="Custom title",
                extras="off") == BASELINE_CLASSIC["var_title"]
    assert _sha(CSV, extras="") == BASELINE_CLASSIC["var_no_spec"]


def test_default_differs_from_classic():
    pytest.importorskip("scipy", reason="default report needs scipy")
    assert _sha(CSV, lsl=40.0, usl=65.0) != \
        _sha(CSV, lsl=40.0, usl=65.0, extras="")


def test_default_figure_has_four_left_column_rows():
    """Default = 4 left-column plots + stats panel; classic = 2 + panel."""
    pytest.importorskip("scipy", reason="default report needs scipy")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from pmj.data.reader import load_dataset
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    st = compute_stats(ds.values, 40.0, 65.0)
    try:
        assert len(build_figure(ds, st).axes) == 5
        assert len(build_figure(ds, st, extras="").axes) == 3
        assert len(build_figure(ds, st, extras="boxplot").axes) == 4
    finally:
        plt.close("all")


def test_missing_scipy_falls_back_to_classic(monkeypatch, capsys):
    """A scipy-free build degrades gracefully instead of crashing."""
    from pmj.stats import inference as inf
    monkeypatch.setattr(inf, "scipy_available", lambda: False)
    assert _sha(CSV, lsl=40.0, usl=65.0) == BASELINE_CLASSIC["normal_n156"]
    assert "scipy unavailable" in capsys.readouterr().err


def test_extra_rows_are_english_and_present():
    pytest.importorskip("scipy", reason="optional features need scipy")
    from pmj.data.reader import load_dataset
    from pmj.reports.layout import build_context
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    st = compute_stats(ds.values, 40.0, 65.0)
    rows = compute_extra_rows(["ad_p", "ppk"], build_context(ds, st))
    labels = [r[1] for r in rows]
    assert "Extended Statistics" in labels
    assert any("Anderson-Darling" in x for x in labels)
    assert "Pp (overall)" in labels and "Ppk (overall)" in labels
    assert all(r[0] in ("H", "R") for r in rows)
    assert all(isinstance(r[2], str) and (r[0] == "H" or r[2]) for r in rows)


def test_extras_modules_do_not_import_scipy():
    """Importing the report package must not drag scipy into the process."""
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
