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


def test_feature_order_is_seven_features():
    """Phase 1 completion added probability plot + Fit All + tolerance rows."""
    assert FEATURE_ORDER == ("boxplot", "cdf", "probability", "ad_p",
                             "ppk", "tolerance", "fit_all")
    assert DEFAULT_EXTRAS == FEATURE_ORDER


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
    assert get_plot("probability_plot").id == "probability_plot"
    plots, rows = resolve_toggles(DIST_REPORT, FEATURE_ORDER)
    assert plots == ["outlier_boxplot", "empirical_cdf", "probability_plot"]
    # Row features are decoupled from toggle names on purpose: the probability
    # toggle is a *plot*, the fit_all toggle carries the table rows.
    assert rows == ["ad_p", "ppk", "tolerance", "prob_fit", "fit_compare"]
    plots2, rows2 = resolve_toggles(
        DIST_REPORT, ("boxplot", "cdf", "ad_p", "ppk"))
    assert plots2 == ["outlier_boxplot", "empirical_cdf"]
    assert rows2 == ["ad_p", "ppk"]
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


def test_default_figure_axis_counts():
    """Default = 3 extra plots + 2 core plots + panel (+ residual strip).

    The probability plot draws its residual strip inside its own grid cell via
    ``make_axes_locatable``, so it contributes two axes. ``extras=""`` must
    stay at the classic three.
    """
    pytest.importorskip("scipy", reason="default report needs scipy")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from pmj.data.reader import load_dataset
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    st = compute_stats(ds.values, 40.0, 65.0)
    try:
        assert len(build_figure(ds, st).axes) == 7
        assert len(build_figure(ds, st, extras="").axes) == 3
        assert len(build_figure(ds, st, extras="boxplot").axes) == 4
        assert len(build_figure(ds, st, extras="probability").axes) == 5
    finally:
        plt.close("all")


def test_probability_plot_uses_normal_score_axis():
    """The fit must be a straight line: x is a z axis, ticks are percentiles."""
    pytest.importorskip("scipy", reason="optional features need scipy")
    import numpy as np
    from statistics import NormalDist

    from pmj.data.reader import load_dataset
    from pmj.stats import inference as inf
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    st = compute_stats(ds.values, 40.0, 65.0)
    d = inf.probability_plot_data(ds.values)

    nd = NormalDist()
    z = np.asarray(d["x_data"])
    p = np.asarray(d["plotting_positions"])
    assert z.shape == p.shape
    assert np.allclose(z, [nd.inv_cdf(float(x)) for x in p], atol=1e-9)
    assert np.array_equal(d["tick_p"], [1, 5, 10, 25, 50, 75, 90, 95, 99])
    assert np.allclose(d["tick_z"], [nd.inv_cdf(x / 100.0) for x in d["tick_p"]])

    # A quantile function plotted against its own scores is linear for Normal.
    assert d["best"] == "normal"
    xg, yg = np.asarray(d["x"]), np.asarray(d["y"])
    coef = np.polyfit(xg, yg, 1)
    assert np.max(np.abs(np.polyval(coef, xg) - yg)) < 1e-8
    # Band brackets the fit and is widest in the tails.
    assert np.all(d["lo"] <= d["y"] + 1e-12) and np.all(d["hi"] >= d["y"] - 1e-12)
    assert d["lo"][0] < d["lo"][xg.size // 2] and d["hi"][-1] > d["hi"][xg.size // 2]


def test_fit_all_rows_rank_by_aicc():
    pytest.importorskip("scipy", reason="optional features need scipy")
    from pmj.data.reader import load_dataset
    from pmj.reports.extras import compute_extra_rows
    from pmj.reports.layout import build_context
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    st = compute_stats(ds.values, 40.0, 65.0)
    rows = compute_extra_rows(["prob_fit", "fit_compare"], build_context(ds, st))
    d = {r[1]: r[2] for r in rows}
    assert rows[0][1] == "Extended Statistics"
    assert d["Best Fit (AICc)"] in ("Normal", "LogNormal", "Weibull", "Gamma",
                                   "Exponential")
    assert "-2LogLike" in d and "AICc" in d and "Weibull α / β" in d
    # Competitor rows are indented, listed in ascending AICc, and the best fit
    # is not repeated among them.
    best = d["Best Fit (AICc)"]
    comp = [(float(v), k) for k, v in d.items()
            if k.startswith("  ") and k.endswith(" AICc")]
    assert comp == sorted(comp)
    assert all(not k.strip().startswith(best) for _s, k in comp)


def test_probability_plot_fits_are_cached():
    """Rows and plot must share one MLE run (the memo returns one object)."""
    pytest.importorskip("scipy", reason="optional features need scipy")
    import numpy as np

    from pmj.data.reader import load_dataset
    from pmj.stats import inference as inf

    vals = np.asarray(load_dataset(str(CSV)).values, dtype=float)
    assert inf.probability_plot_data(vals) is inf.probability_plot_data(vals)
    assert inf.fit_all_cached(vals) is inf.fit_all_cached(vals)


def test_ppk_rows_follow_spec_presence():
    """No spec limits -> no Pp/Ppk rows (same rule as Cp/Cpk above)."""
    pytest.importorskip("scipy", reason="optional features need scipy")
    from pmj.data.reader import load_dataset
    from pmj.reports.extras import compute_extra_rows
    from pmj.reports.layout import build_context
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    with_spec = compute_extra_rows(["ppk"], build_context(ds, compute_stats(ds.values, 40.0, 65.0)))
    without = compute_extra_rows(["ppk"], build_context(ds, compute_stats(ds.values, None, None)))
    assert "Pp (overall)" in [r[1] for r in with_spec]
    assert "Pp (overall)" not in [r[1] for r in without]
    assert [r[1] for r in without] == ["Extended Statistics"]


def test_tolerance_rows_match_intervals():
    """The three tolerance rows must be the intervals() numbers, not ad-hoc."""
    pytest.importorskip("scipy", reason="optional features need scipy")

    from pmj.data.reader import load_dataset
    from pmj.reports.extras import compute_extra_rows
    from pmj.reports.layout import build_context
    from pmj.stats import inference as inf
    from pmj.stats.descriptives import compute_stats

    ds = load_dataset(str(CSV))
    ctx = build_context(ds, compute_stats(ds.values, 40.0, 65.0))
    rows = {r[1]: r[2] for r in compute_extra_rows(["tolerance"], ctx)}
    iv = inf.intervals(ds.values)
    tn, npv = iv["tolerance_normal"], iv["tolerance_nonparametric"]

    assert rows["95%/99% Tol Int (Normal, Exact)"] == \
        f"{tn['lower']:.3f} ~ {tn['upper']:.3f}"
    assert rows["  Exact tolerance factor k"] == f"{tn['k_exact']:.3f}"
    # Non-parametric row carries its achieved confidence inline.
    assert rows["95%/99% Tol Int (Non-parametric)"] == \
        (f"{npv['lower']:.3f} ~ {npv['upper']:.3f}"
         f"  (conf {npv['achieved_confidence'] * 100.0:.1f}%)")
    # Sanity: k>1 and the normal interval is inside the sample range's spread
    # of mean +/- k*sd with sd>0; confidence must be 1.0 at n=156 for p=0.99.
    assert tn["k_exact"] > 1.0
    # The row must print the EXACT factor, not the Howe closed form. At
    # n=156 / p=0.99 they differ in the 3rd decimal (2.853 vs 2.852), so a
    # silent revert to Howe fails this assertion.
    assert f"{tn['k_exact']:.3f}" != f"{tn['k_howe']:.3f}"
    assert rows["  Exact tolerance factor k"] != f"{tn['k_howe']:.3f}"
    # n=156 is well below the ~630 needed for [min,max] to reach 95% confidence
    # at 99% coverage, which is exactly why the row prints its own confidence
    # instead of implying the nominal 95%.
    conf = npv["achieved_confidence"]
    assert 0.0 < conf < 0.95
    assert f"conf {conf * 100.0:.1f}%" in rows["95%/99% Tol Int (Non-parametric)"]
    assert npv["minimum_n"] > 156
    # tolerance is a rows-only toggle: no extra plot.
    plots, rws = resolve_toggles(DIST_REPORT, ("tolerance",))
    assert plots == [] and rws == ["tolerance"]


def test_extras_grid_flows_to_two_columns():
    """>=5 plots -> two columns; the odd tail spans the plot columns only."""
    from pmj.reports.layout import _extras_cells, _extras_grid

    nrow, ncol, ratios = _extras_grid(2 + 3)
    assert (nrow, ncol) == (3, 2) and ratios == (1.31, 1.31, 1.0)
    cells = _extras_cells(["outlier_boxplot", "empirical_cdf",
                           "probability_plot"], ncol)
    assert [c.plot for c in cells] == [
        "histogram", "normal_quantile", "outlier_boxplot", "empirical_cdf",
        "probability_plot"]
    assert [c.pos for c in cells[:4]] == [(0, 0), (0, 1), (1, 0), (1, 1)]
    row, col = cells[-1].pos
    assert row == 2 and col == slice(0, 2), \
        "the tail chart must not reach into the stats column"

    # A single-column extras set keeps the original stacked layout.
    nrow1, ncol1, ratios1 = _extras_grid(2 + 1)
    assert (nrow1, ncol1) == (3, 1) and ratios1 == (2.62, 1.0)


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
