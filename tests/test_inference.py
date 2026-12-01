"""Phase 1 optional scipy backend: golden-aligned + internal-consistency tests.

    python -m pytest tests/test_inference.py -q

The golden-alignment tests reuse verify_golden.compare, so the exact same
tolerances / NaN rules apply. Monte-Carlo AD p-values are excluded by design:
the runtime facade turns them off for speed (the golden generator keeps them).
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy", reason="extended backend needs scipy")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GOLDEN = HERE / "golden"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(GOLDEN) not in sys.path:
    sys.path.insert(0, str(GOLDEN))

import verify_golden as vg  # noqa: E402
from pmj.data.reader import load_table  # noqa: E402
from pmj.stats import inference as inf  # noqa: E402

MANIFEST = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))
CASES = MANIFEST["cases"]
TOL = MANIFEST["tolerances"]


def _values(case):
    return np.asarray(load_table(str(GOLDEN / case["csv_file"])).values,
                      dtype=float)


def _golden_comparable(rec):
    """Fields whose authoritative values exist in expected/*.json."""
    keys = ("n", "spec", "quantiles", "descriptives", "qq", "t_dist",
            "normality", "distribution_fit", "capability_extra",
            "control_chart", "histogram_fd_bins", "jmp_reference",
            "minitab_reference")
    out = {k: rec[k] for k in keys}
    # MC AD p-value is intentionally not computed at runtime.
    out["normality"] = {k: v for k, v in out["normality"].items()
                        if "p_mc" not in k}
    return out


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_extended_stats_matches_golden(case):
    expected = json.loads(
        (GOLDEN / case["expected_file"]).read_text(encoding="utf-8"))
    lsl, usl = case["spec"]
    rec = inf.extended_stats(_values(case), lsl, usl, include_mc=False)
    actual = _golden_comparable(rec)

    # jmp_reference holds real JMP 16 output, not a value this program
    # produces, so the runtime record legitimately carries null there.
    # Project the implementation onto the shape of the JMP block instead and
    # let the same comparator check it (see verify_golden.project_to_jmp).
    jmp_block = expected.get("jmp_reference")
    if isinstance(jmp_block, dict):
        actual["jmp_reference"] = vg.project_to_jmp(jmp_block, actual)

    diffs: list = []
    checked = vg.compare(expected, actual, "", case["id"],
                         int(expected["n"]), float(TOL["absolute"]),
                         float(TOL["relative"]), diffs)
    hard = [d for d in diffs if d["classification"] == "FAIL"]
    assert not hard, "\n".join(
        f"{d['path']}: {d.get('expected')} -> {d.get('actual')}"
        for d in hard)
    assert checked > 100, "golden comparison unexpectedly shallow"


# --------------------------------------------------------------------------
# New Phase 1 quantities: internal consistency (no external reference yet)
# --------------------------------------------------------------------------
def test_intervals_monotonic():
    v = _values(next(c for c in CASES if c["id"] == "normal_n156"))
    base = inf.intervals(v, conf=0.95, coverage=0.99)
    k_base = base["tolerance_normal"]["k_exact"]
    assert math.isfinite(k_base) and k_base > 0

    assert inf.intervals(v, conf=0.95, coverage=0.999)[
        "tolerance_normal"]["k_exact"] > k_base
    assert inf.intervals(v, conf=0.99, coverage=0.99)[
        "tolerance_normal"]["k_exact"] > k_base
    # Larger n -> tighter factor (closer to z((1+p)/2)).
    assert inf.intervals(v[:30])["tolerance_normal"]["k_exact"] > k_base
    assert k_base > 2.5758  # asymptotic z(0.995)


# --------------------------------------------------------------------------
# Exact two-sided tolerance factor: published-table + definitional checks
# --------------------------------------------------------------------------
# Published exact factors for two-sided normal tolerance intervals
# (solutions of the Odeh-Owen integral equation). Source: clinicalbiostats
# normal tolerance interval factor table, which states the values are exact
# Odeh-Owen solutions and explicitly contrasts them with Howe's
# approximation (3.379 Howe vs 3.393 exact at n=10, P=0.95, conf=0.95).
# Tables carry 3 decimals, hence the 6e-4 acceptance band below.
TOL_TABLE_95 = {
    (5, 0.90): 4.291, (5, 0.95): 5.077, (5, 0.99): 6.598,
    (10, 0.90): 2.856, (10, 0.95): 3.393, (10, 0.99): 4.437,
    (15, 0.90): 2.492, (15, 0.95): 2.965, (15, 0.99): 3.885,
    (20, 0.90): 2.319, (20, 0.95): 2.760, (20, 0.99): 3.621,
    (25, 0.90): 2.215, (25, 0.95): 2.638, (25, 0.99): 3.462,
    (30, 0.90): 2.145, (30, 0.95): 2.555, (30, 0.99): 3.355,
    (50, 0.90): 1.999, (50, 0.95): 2.382, (50, 0.99): 3.129,
    (60, 0.90): 1.960, (60, 0.95): 2.335, (60, 0.99): 3.068,
    (100, 0.90): 1.875, (100, 0.95): 2.234, (100, 0.99): 2.936,
    (150, 0.90): 1.826, (150, 0.95): 2.176, (150, 0.99): 2.859,
    (200, 0.90): 1.798, (200, 0.95): 2.143, (200, 0.99): 2.816,
    (300, 0.90): 1.767, (300, 0.95): 2.106, (300, 0.99): 2.767,
    (500, 0.90): 1.737, (500, 0.95): 2.070, (500, 0.99): 2.721,
    (1000, 0.90): 1.709, (1000, 0.95): 2.036, (1000, 0.99): 2.676,
}
TOL_TABLE_99 = {
    (10, 0.90): 3.617, (10, 0.95): 4.294, (10, 0.99): 5.610,
    (15, 0.90): 2.967, (15, 0.95): 3.529, (15, 0.99): 4.621,
    (25, 0.90): 2.506, (25, 0.95): 2.984, (25, 0.99): 3.915,
    (30, 0.90): 2.394, (30, 0.95): 2.851, (30, 0.99): 3.742,
    (100, 0.90): 1.978, (100, 0.95): 2.357, (100, 0.99): 3.098,
}


def test_k_tolerance_exact_matches_published_tables():
    pytest.importorskip("scipy", reason="needs scipy")
    from pmj.stats import scipy_ref as ref

    for table, conf in ((TOL_TABLE_95, 0.95), (TOL_TABLE_99, 0.99)):
        for (n, p), published in table.items():
            got = ref.k_tolerance_exact(n, p, conf)
            assert abs(got - published) <= 6e-4, (
                f"n={n} p={p} conf={conf}: computed {got} vs published "
                f"{published} (table rounds to 3 decimals)")


def test_k_tolerance_exact_solves_its_defining_equation():
    pytest.importorskip("scipy", reason="needs scipy")
    from pmj.stats import scipy_ref as ref

    for n, p, conf in [(10, 0.95, 0.95), (25, 0.99, 0.95),
                       (156, 0.99, 0.95), (10, 0.99, 0.99),
                       (60, 0.90, 0.99)]:
        k = ref.k_tolerance_exact(n, p, conf)
        assert ref.tolerance_gamma(k, n, p) == pytest.approx(conf, abs=1e-9)


def test_k_tolerance_monte_carlo():
    """Independent MC check of gamma(k) and of the root it produces."""
    pytest.importorskip("scipy", reason="needs scipy")
    import numpy as np
    from scipy import special

    from pmj.stats import scipy_ref as ref

    rng = np.random.default_rng(20261201)
    for n, p in [(10, 0.95), (156, 0.99)]:
        k = ref.k_tolerance_exact(n, p, 0.95)
        reps, hit, done = 200_000, 0, 0
        while done < reps:
            m = min(50_000, reps - done)
            U = rng.normal(size=m)
            V = rng.chisquare(n - 1, size=m)
            s = U / math.sqrt(n)
            d = k * np.sqrt(V / (n - 1))
            content = special.ndtr(s + d) - special.ndtr(s - d)
            hit += int(np.count_nonzero(content >= p))
            done += m
        frac = hit / reps
        se = math.sqrt(frac * (1 - frac) / reps)
        assert abs(frac - 0.95) <= 4 * se, f"MC {frac} vs 0.95 (se {se})"


def test_howe_differs_from_exact_and_direction():
    """The Howe closed form is NOT conservative: it undershoots the nominal
    confidence at the report's operating point (n=156, p=0.99)."""
    pytest.importorskip("scipy", reason="needs scipy")
    from pmj.stats import scipy_ref as ref

    ke = ref.k_tolerance_exact(156, 0.99, 0.95)
    kh = ref.k_tolerance_howe(156, 0.99, 0.95)
    assert ke != kh
    assert kh < ke  # Howe factor smaller -> actual confidence below nominal
    assert ref.tolerance_gamma(kh, 156, 0.99) < 0.95
    # ... while it over-shoots for small n with very high coverage:
    ke10 = ref.k_tolerance_exact(10, 0.99, 0.95)
    kh10 = ref.k_tolerance_howe(10, 0.99, 0.95)
    assert kh10 > ke10


def test_nonparametric_tolerance_confidence():
    from scipy import stats

    v = _values(next(c for c in CASES if c["id"] == "normal_n156"))
    n = int(v.size)
    np_tol = inf.intervals(v)["tolerance_nonparametric"]
    expected_conf = float(stats.beta.sf(0.99, n - 1, 2))
    assert np_tol["achieved_confidence"] == pytest.approx(expected_conf, abs=1e-12)
    assert np_tol["lower"] == float(v.min())
    assert np_tol["upper"] == float(v.max())

    need = inf.minimum_n_nonparametric(0.99, 0.95)
    assert float(stats.beta.sf(0.99, need - 1, 2)) >= 0.95
    assert float(stats.beta.sf(0.99, need - 2, 2)) < 0.95
    assert need > n, "N=156 is not enough for a 95/99 [min,max] interval"


def test_prediction_interval_wider_than_ci_and_sd_ci():
    v = _values(next(c for c in CASES if c["id"] == "normal_small_n8"))
    iv = inf.intervals(v)
    ci = iv["mean_ci"]
    pred = iv["prediction_interval"]
    assert pred["lower"] < ci["lower"] < ci["upper"] < pred["upper"]
    sd_ci = iv["sd_ci"]
    assert sd_ci["lower"] < iv["sd_overall"] < sd_ci["upper"]


def test_one_sample_t():
    v = _values(next(c for c in CASES if c["id"] == "normal_n156"))
    near = inf.one_sample_t(v, mu0=50.0)
    far = inf.one_sample_t(v, mu0=55.0)
    assert near["p_two_sided"] > 0.05
    assert far["p_two_sided"] < 1e-10
    assert near["df"] == v.size - 1


def test_grubbs_detects_injected_outliers():
    case = next(c for c in CASES if c["id"] == "with_outliers")
    res = inf.grubbs(_values(case), alpha=0.05)
    assert len(res["outliers"]) >= 2
    assert all(o["G"] > o["G_critical"] for o in res["outliers"])
    assert any(o["value"] > 75.0 or o["value"] < 25.0
               for o in res["outliers"])


def test_capability_names_both_sigma_estimators():
    v = _values(next(c for c in CASES if c["id"] == "real_X8_Y6"))
    cap = inf.capability(v, 40.0, 65.0)
    assert math.isfinite(cap["sigma_overall_ddof1"])
    assert math.isfinite(cap["sigma_within_mr_d2"])
    assert cap["sigma_overall_ddof1"] != pytest.approx(
        cap["sigma_within_mr_d2"], rel=1e-6)
    assert cap["cpk_overall"] != pytest.approx(
        cap["cpk_within"], rel=1e-6)
    assert cap["dpmo_observed"] >= 0.0


def test_default_import_chain_does_not_load_scipy():
    """Import stays lazy: scipy is resolved at render time, not at import."""
    code = (
        "import sys, jmp_dist; "
        "print('scipy' in sys.modules, "
        "'pmj.stats.inference' in sys.modules, "
        "'pmj.stats.scipy_ref' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False False False", out.stdout + out.stderr
