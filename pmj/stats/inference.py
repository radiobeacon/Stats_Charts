"""Phase 1 scipy backend for extended statistics.

Design boundary (roadmap D2 / §11, updated 2026-11-27)
-----------------------------------------------------
The delivered exe bundles scipy and enables the four Phase 1 report features
by default. ``PMJ_WITH_SCIPY=0`` still builds a dependency-free classic
variant: ``render()`` checks ``scipy_available()`` and falls back to the
3-plot report, so that build never calls this module's computations.

``pmj.stats.inference`` is the *facade* Phase 1 features call. It is safe to
import on a bare numpy machine (scipy is resolved lazily, by name, via
``importlib``), and ``scipy_available()`` tells a caller whether the extended
feature set can be used. Without scipy, any direct computation raises a clear
``RuntimeError`` instead of an ImportError from deep inside the stack.

The authoritative derivations live in :mod:`pmj.stats.scipy_ref`; the numbers
here are validated field-by-field against ``tests/golden/expected/*.json``
by ``tests/test_inference.py``. New in this module (not yet in scipy_ref):

  * mean / sd confidence intervals, prediction intervals
  * normal tolerance intervals (Howe approximation) and non-parametric ones
  * one-sample t test, iterative two-sided Grubbs outlier test
  * capability report that separates within-sigma and overall-sigma indices

Known limits (do not silently "fix" these without a JMP/Minitab reference):
  * the Howe k factor is an approximation, not the exact Odeh/Howe solution;
  * AD p-values are scipy variants, not Stephens (1974) analytic p-values;
  * Cp/Cpk in the current report use the overall sample sd (ddof=1), while
    Minitab defines within-sigma Cp/Cpk and overall-sigma Pp/Ppk.
"""
from __future__ import annotations

import importlib
import math

import numpy as np

SCIPY_HINT = (
    "Extended statistics need scipy. Run `pip install -r requirements.txt` "
    "for a source checkout, or use --no-extras / the classic exe to fall "
    "back to the 3-plot report."
)


# --------------------------------------------------------------------------
# Availability / lazy resolution
# --------------------------------------------------------------------------
def scipy_available() -> bool:
    """True when scipy can be imported in this interpreter / frozen bundle."""
    try:
        import scipy  # noqa: F401
    except ImportError:
        return False
    return True


def require_scipy() -> None:
    if not scipy_available():
        raise RuntimeError(SCIPY_HINT)


def _ref():
    """Resolve pmj.stats.scipy_ref by name.

    The string form matters: PyInstaller's static analysis must NOT see an
    import of scipy_ref, otherwise the classic (scipy-free) build would fail
    at startup because that module is deliberately filtered out.
    """
    require_scipy()
    return importlib.import_module("pmj.stats.scipy_ref")


def _stats():
    require_scipy()
    from scipy import stats

    return stats


def versions() -> dict[str, str]:
    return _ref().versions()


# --------------------------------------------------------------------------
# Thin, report-friendly views over the authoritative scipy_ref derivations
# --------------------------------------------------------------------------
def normality(values, *, seed: int = 20261127, include_mc: bool = False) -> dict:
    """Shapiro-Wilk + Anderson-Darling. A2 is the authoritative statistic."""
    return _ref().normality_tests(_as_array(values), seed=seed,
                                  include_mc=include_mc)


def fit_all(values) -> dict:
    """MLE fits for 5 distributions + AIC/AICc ranking (JMP 'Fit All')."""
    return _ref().distribution_fit(_as_array(values))


def control_limits(values) -> dict:
    """I-MR limits and c4/d2 constants (Phase 2 SPC landing zone)."""
    return _ref().control_chart(_as_array(values))


def capability(values, lsl=None, usl=None) -> dict:
    """Capability indices with the sigma estimator named explicitly."""
    v = _as_array(values)
    desc = _ref().descriptives(v, lsl, usl)
    imr = _ref().control_chart(v)["i_mr"]
    sigma_within = imr["sigma_within"]
    mean, sd = desc["mean"], desc["sd"]

    def _cpk(sigma):
        if not math.isfinite(sigma) or sigma <= 0:
            return float("nan")
        cands = []
        if usl is not None:
            cands.append((usl - mean) / (3.0 * sigma))
        if lsl is not None:
            cands.append((mean - lsl) / (3.0 * sigma))
        return min(cands) if cands else float("nan")

    cp_within = ((usl - lsl) / (6.0 * sigma_within)
                 if lsl is not None and usl is not None
                 and math.isfinite(sigma_within) and sigma_within > 0
                 else float("nan"))
    return {
        "sigma_overall_ddof1": sd,
        "sigma_within_mr_d2": sigma_within,
        "cp_overall": desc["cp"],
        "cpk_overall": desc["cpk"],
        "cp_within": cp_within,
        "cpk_within": _cpk(sigma_within),
        "pp": desc["pp"],
        "ppk": desc["ppk"],
        "cpm": desc["cpm"],
        "dpmo_expected": desc["dpmo_expected"],
        "dpmo_observed": desc["dpmo_observed"],
        "sigma_level": desc["sigma_level"],
        "note": ("Current report shows cp_overall / cpk_overall. Minitab "
                 "labels within-sigma indices Cp/Cpk and overall-sigma "
                 "indices Pp/Ppk. Both are provided here so Phase 1 can "
                 "choose without recomputing."),
    }


# --------------------------------------------------------------------------
# Intervals and tests (new in Phase 1)
# --------------------------------------------------------------------------
def intervals(values, *, conf: float = 0.95, coverage: float = 0.99,
              k_future: int = 1) -> dict:
    """Confidence / prediction / tolerance intervals for a normal sample.

    ``coverage`` is the population proportion a tolerance interval must cover
    and ``conf`` the confidence in that coverage - a two-parameter problem,
    deliberately kept separate from the prediction interval.
    """
    st = _stats()
    v = _as_array(values)
    n = int(v.size)
    if not (0.0 < conf < 1.0) or not (0.0 < coverage < 1.0):
        raise ValueError("conf and coverage must both be in (0, 1)")
    if k_future < 1:
        raise ValueError("k_future must be >= 1")
    mean = float(np.mean(v))
    sd = float(np.std(v, ddof=1)) if n > 1 else float("nan")
    se = sd / math.sqrt(n) if n > 1 else float("nan")
    alpha = 1.0 - conf
    tcrit = float(st.t.ppf(1.0 - alpha / 2.0, n - 1)) if n > 1 else float("nan")

    mean_ci = (mean - tcrit * se, mean + tcrit * se) if n > 1 else (None, None)
    if n > 1:
        chi_hi = float(st.chi2.ppf(1.0 - alpha / 2.0, n - 1))
        chi_lo = float(st.chi2.ppf(alpha / 2.0, n - 1))
        sd_ci = (sd * math.sqrt((n - 1) / chi_hi),
                 sd * math.sqrt((n - 1) / chi_lo))
    else:
        sd_ci = (None, None)
    hw = (tcrit * sd * math.sqrt(1.0 / k_future + 1.0 / n)
          if n > 1 else float("nan"))
    pred = (mean - hw, mean + hw) if n > 1 else (None, None)

    # Howe / Wald-Wolfowitz two-sided normal tolerance factor (approximate).
    z = float(st.norm.ppf((1.0 + coverage) / 2.0))
    df = n - 1
    chi_alpha = float(st.chi2.ppf(alpha, df)) if n > 1 else float("nan")
    k_howe = (math.sqrt(df * (1.0 + 1.0 / n) * z ** 2 / chi_alpha)
              if n > 1 and chi_alpha > 0 else float("nan"))
    tol = (mean - k_howe * sd, mean + k_howe * sd) if math.isfinite(k_howe) \
        else (None, None)

    # Exact non-parametric interval: [min, max] covers C ~ Beta(n-1, 2).
    nonparam_conf = (float(st.beta.sf(coverage, n - 1, 2))
                     if n > 1 else float("nan"))
    return {
        "n": n, "conf": conf, "coverage": coverage, "k_future": k_future,
        "mean": mean, "sd_overall": sd,
        "mean_ci": {"level": conf, "lower": mean_ci[0], "upper": mean_ci[1],
                    "t_crit": tcrit},
        "sd_ci": {"level": conf, "lower": sd_ci[0], "upper": sd_ci[1]},
        "prediction_interval": {
            "level": conf, "lower": pred[0], "upper": pred[1],
            "note": ("k_future=1 is a single future observation; larger k "
                     "is the mean of k future observations"),
        },
        "tolerance_normal": {
            "level": conf, "coverage": coverage, "k_howe": k_howe,
            "lower": tol[0], "upper": tol[1],
            "method": ("Howe/Wald-Wolfowitz approximation: "
                       "k = sqrt( (n-1)(1+1/n) z^2((1+p)/2) / chi2(alpha, n-1) ). "
                       "Approximate, NOT the exact Odeh/Howe factor."),
        },
        "tolerance_nonparametric": {
            "level": conf, "coverage": coverage,
            "lower": float(np.min(v)), "upper": float(np.max(v)),
            "achieved_confidence": nonparam_conf,
            "confidence_formula": "1 - n*p^(n-1) + (n-1)*p^n  (= beta.sf(p, n-1, 2))",
            "minimum_n": minimum_n_nonparametric(coverage, conf),
            "note": ("[min, max] only reaches the requested confidence when "
                     "n >= minimum_n; otherwise report it as insufficient."),
        },
    }


def minimum_n_nonparametric(coverage: float, conf: float) -> int:
    """Smallest n for which [min, max] covers >= coverage at confidence conf."""
    st = _stats()
    if not (0.0 < conf < 1.0) or not (0.0 < coverage < 1.0):
        raise ValueError("conf and coverage must both be in (0, 1)")
    n = 2
    while n < 1_000_000:
        if float(st.beta.sf(coverage, n - 1, 2)) >= conf:
            return n
        n += 1
    raise RuntimeError("no practical sample size reaches the requested level")


def one_sample_t(values, mu0: float = 0.0, *, conf: float = 0.95) -> dict:
    st = _stats()
    v = _as_array(values)
    n = int(v.size)
    if n < 2:
        return {"n": n, "error": "n<2: t test undefined"}
    mean = float(np.mean(v))
    sd = float(np.std(v, ddof=1))
    if sd <= 0:
        return {"n": n, "mu0": mu0, "mean": mean, "sd": sd,
                "error": "zero variance: t test undefined"}
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        res = st.ttest_1samp(v, popmean=mu0)
    tstat = float(res.statistic)
    pval = float(res.pvalue)
    se = sd / math.sqrt(n)
    tcrit = float(st.t.ppf(1.0 - (1.0 - conf) / 2.0, n - 1))
    return {
        "n": n, "mu0": mu0, "mean": mean, "sd": sd,
        "t": tstat, "df": n - 1, "p_two_sided": pval,
        "mean_ci": [mean - tcrit * se, mean + tcrit * se],
        "reject_at": 1.0 - conf,
    }


def grubbs(values, *, alpha: float = 0.05, max_outliers: int | None = None) -> dict:
    """Iterative two-sided Grubbs test; returns outliers outside the report."""
    st = _stats()
    v = _as_array(values)
    n0 = int(v.size)
    remaining = v.copy().tolist()
    removed: list[dict] = []
    limit = n0 if max_outliers is None else max(1, int(max_outliers))
    while len(remaining) > 3 and len(removed) < limit:
        arr = np.asarray(remaining, dtype=float)
        n = int(arr.size)
        mean = float(np.mean(arr))
        sd = float(np.std(arr, ddof=1))
        if sd <= 0:
            break
        idx = int(np.argmax(np.abs(arr - mean)))
        g = float(abs(arr[idx] - mean) / sd)
        tq = float(st.t.ppf(1.0 - alpha / (2.0 * n), n - 2))
        gcrit = (n - 1) / math.sqrt(n) * math.sqrt(
            tq ** 2 / (n - 2 + tq ** 2))
        if g <= gcrit:
            break
        removed.append({"value": float(arr[idx]), "G": g,
                        "G_critical": gcrit, "n_at_test": n})
        remaining.pop(idx)
    return {
        "alpha": alpha, "n_original": n0, "n_remaining": len(remaining),
        "outliers": removed,
        "method": "iterative two-sided Grubbs, G_crit from t(1-alpha/2n, n-2)",
    }


# --------------------------------------------------------------------------
# One-call record
# --------------------------------------------------------------------------
def _as_array(values) -> np.ndarray:
    v = np.asarray(values, dtype=float)
    if v.size == 0:
        raise ValueError("empty sample")
    return v


def extended_stats(values, lsl=None, usl=None, *, seed: int = 20261127,
                   include_mc: bool = False, conf: float = 0.95,
                   coverage: float = 0.99) -> dict:
    """Complete extended record for one sample (golden-comparable + new)."""
    v = _as_array(values)
    r = _ref()
    rec = r.compute_all(v, lsl, usl, seed=seed, include_mc=include_mc)
    rec["capability_report"] = capability(v, lsl, usl)
    rec["intervals"] = intervals(v, conf=conf, coverage=coverage)
    rec["one_sample_t_mu0_0"] = one_sample_t(v, 0.0, conf=conf)
    rec["grubbs"] = grubbs(v)
    rec["backend"] = {"facade": "pmj.stats.inference",
                      "reference": "pmj.stats.scipy_ref",
                      "scipy": r.versions()["scipy"],
                      "monte_carlo_ad_p": bool(include_mc)}
    return rec
