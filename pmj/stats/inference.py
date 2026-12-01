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
  * non-parametric tolerance intervals
  * one-sample t test, iterative two-sided Grubbs outlier test
  * capability report that separates within-sigma and overall-sigma indices

The two-sided normal tolerance factor is NOT computed here - it is delegated
to ``scipy_ref.tolerance_interval`` (exact Odeh-Owen root) so the report and
the golden expectations share one implementation.

Known limits (do not silently "fix" these without a JMP/Minitab reference):
  * AD p-values are scipy variants, not Stephens (1974) analytic p-values;
  * Cp/Cpk in the current report use the overall sample sd (ddof=1), while
    Minitab defines within-sigma Cp/Cpk and overall-sigma Pp/Ppk.
"""
from __future__ import annotations

import hashlib
import importlib
import math
from collections import OrderedDict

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


# --------------------------------------------------------------------------
# fit_all memo
# --------------------------------------------------------------------------
# scipy's dist.fit() runs Nelder-Mead on 5 distributions, ~0.6 s per sample.
# The probability plot and the "Fit All" table rows need the *same* result for
# one unit, so without a memo a default report pays that cost twice (and batch
# mode re-enters build_figure per file). The key is the sample's raw float64
# bytes, so it cannot collide across units; the LRU stays tiny on purpose -
# batch mode touches hundreds of units and only repeats within one render().
_FIT_CACHE: "OrderedDict[bytes, dict]" = OrderedDict()
_FIT_CACHE_MAX = 4


def fit_all_cached(values) -> dict:
    """``fit_all`` with a small LRU on the sample's exact bytes.

    Returns the same object for repeated calls on an unchanged sample. Callers
    must treat the result as read-only (the report layer only reads it).
    """
    v = _as_array(values)
    key = np.ascontiguousarray(v).tobytes()
    hit = _FIT_CACHE.get(key)
    if hit is not None:
        _FIT_CACHE.move_to_end(key)
        return hit
    res = _ref().distribution_fit(v)
    _FIT_CACHE[key] = res
    while len(_FIT_CACHE) > _FIT_CACHE_MAX:
        _FIT_CACHE.popitem(last=False)
    return res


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
# Probability plot (JMP / Minitab "Individual Distribution Identification")
# --------------------------------------------------------------------------
_FIT_LABEL = {
    "normal": "Normal", "lognormal": "LogNormal", "weibull_2p": "Weibull",
    "gamma_2p": "Gamma", "exponential_1p": "Exponential",
}
_FIT_ORDER = ("normal", "lognormal", "weibull_2p", "gamma_2p",
              "exponential_1p")
# maps fit keys onto scipy.stats attribute names
_DIST_ATTR = {
    "normal": "norm", "lognormal": "lognorm", "weibull_2p": "weibull_min",
    "gamma_2p": "gamma", "exponential_1p": "expon",
}


_PLOT_CACHE: "OrderedDict[bytes, dict]" = OrderedDict()


def probability_plot_data(values, *, conf: float = 0.95,
                          grid: int = 200) -> dict:
    """Memoised wrapper around :func:`_probability_plot`.

    A default report asks for this twice (the plot and the table rows) and the
    numerical Hessian below is not free, so results are cached on the sample
    bytes with ``conf`` / ``grid`` folded into the key. SHA-1 keeps the key
    small; the cached value is read-only for callers.
    """
    v = _as_array(values)
    key = hashlib.sha1(np.ascontiguousarray(v).tobytes()).digest()
    key += f"|{conf}|{grid}".encode()
    hit = _PLOT_CACHE.get(key)
    if hit is not None:
        _PLOT_CACHE.move_to_end(key)
        return hit
    res = _probability_plot(v, conf=conf, grid=grid)
    _PLOT_CACHE[key] = res
    while len(_PLOT_CACHE) > _FIT_CACHE_MAX:
        _PLOT_CACHE.popitem(last=False)
    return res


def _probability_plot(v, *, conf: float = 0.95, grid: int = 200) -> dict:
    """Probability plot data for the AICc-best distribution.

    All x arrays are returned on the **standard normal score axis** (``z``),
    not on a linear percentile axis: that is what makes the fitted quantile
    function a straight line, matching JMP / Minitab probability plots. The
    plotting layer keeps a list of percentile tick positions (``tick_z`` /
    ``tick_p``) and labels them as percentages, so no scipy is needed there.

    Band construction (documented, not JMP-identical):
      delta method on the MLE, ``se(Q(p)) = sqrt(g' Σ g)`` with
      ``g = dQ/dθ`` by central differences and ``Σ`` the inverse numerical
      observed Fisher information (BFGS Hessian from ``scipy.optimize``).
      This carries **parameter uncertainty only** - it excludes the
      order-statistic term ``p(1-p)/n`` that JMP's band also includes, so it
      is slightly narrower than JMP's. Do not present it as a JMP match
      until a real JMP reference exists.
    """
    st = _stats()
    n = int(v.size)
    sv = np.sort(v)
    pplot = (np.arange(1, n + 1) - 0.5) / n          # Hazen plotting positions
    zplot = st.norm.ppf(pplot)

    fits = fit_all_cached(v)
    best = fits.get("_best_aicc")
    tick_p = (1.0, 5.0, 10.0, 25.0, 50.0, 75.0, 90.0, 95.0, 99.0)
    tick_z = st.norm.ppf(np.asarray(tick_p) / 100.0)
    out = {"n": n, "conf": conf, "sorted": sv, "x_data": zplot,
           "plotting_positions": pplot,
           "tick_p": np.asarray(tick_p), "tick_z": tick_z,
           "best": best, "best_label": _FIT_LABEL.get(best, ""),
           "fits": fits, "x": None, "y": None, "lo": None, "hi": None,
           "resid_x": None, "resid": None, "info": None, "reason": None}
    if best is None:
        out["reason"] = "no distribution could be fitted (constant sample)"
        return out

    entry = fits[best]
    from scipy import optimize

    dist = getattr(st, _DIST_ATTR[best])
    theta = np.asarray(entry["params"], dtype=float)

    def nll(t):
        try:
            ll = np.sum(dist.logpdf(v, *t))
        except Exception:
            return 1e12
        return -float(ll) if math.isfinite(ll) else 1e12

    # Observed information by central differences on the negative log-lik.
    k = theta.size
    h = np.maximum(np.abs(theta) * 1e-4, 1e-6)
    hess = np.empty((k, k))
    f0 = nll(theta)
    for i in range(k):
        for j in range(i, k):
            ei = np.zeros(k); ei[i] = h[i]
            ej = np.zeros(k); ej[j] = h[j]
            fpp = nll(theta + ei + ej)
            fpm = nll(theta + ei - ej)
            fmp = nll(theta - ei + ej)
            fmm = nll(theta - ei - ej)
            hess[i, j] = hess[j, i] = (fpp - fpm - fmp + fmm) / (4 * h[i] * h[j])
    try:
        cov = np.linalg.pinv(hess)
        cov = (cov + cov.T) / 2.0
        if not np.all(np.isfinite(cov)) or np.any(np.diag(cov) <= 0):
            raise np.linalg.LinAlgError("non-positive information")
    except Exception:
        out["reason"] = "confidence band undefined (singular information matrix)"
        cov = None

    zq = float(st.norm.ppf((1.0 + conf) / 2.0))
    lo_p, hi_p = 0.5 / max(n, 1) * 0.98, 1.0 - 0.5 / max(n, 1) * 0.98
    xg = np.linspace(lo_p, hi_p, grid)

    def quantile(t, p):
        return np.asarray(dist.ppf(p, *t), dtype=float)

    y = quantile(theta, xg)
    if cov is not None:
        g = np.empty((xg.size, k))
        for i in range(k):
            ei = np.zeros(k); ei[i] = max(abs(theta[i]) * 1e-4, 1e-7)
            g[:, i] = (quantile(theta + ei, xg) -
                       quantile(theta - ei, xg)) / (2 * ei[i])
        var = np.einsum("ij,jk,ik->i", g, cov, g)
        se = np.sqrt(np.maximum(var, 0.0))
        lo, hi = y - zq * se, y + zq * se
    else:
        lo = hi = y

    # Residuals = observed minus fitted quantile, in data units.
    res = sv - quantile(theta, pplot)

    # Fitted distribution's own mean / sd (model-based, not the sample's).
    try:
        f_mean = float(dist.mean(*theta))
        f_sd = float(dist.std(*theta))
    except Exception:
        f_mean = f_sd = float("nan")

    out.update(x=st.norm.ppf(xg), y=y, lo=lo, hi=hi, resid_x=zplot,
               resid=res,
               info={"aicc": entry.get("aicc"), "aic": entry.get("aic"),
                     "loglik": entry.get("loglik"), "k": entry.get("k"),
                     "m2loglik": (-2.0 * entry["loglik"]
                                  if entry.get("loglik") is not None else None),
                     "mean": f_mean, "sd": f_sd,
                     "params": [float(t) for t in theta]})
    return out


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

    # Two-sided normal tolerance interval, delegating to the authoritative
    # Odeh-Owen solution in scipy_ref (single implementation - the report and
    # the golden expectations can never drift apart from each other).
    ref = _ref()
    tn = ref.tolerance_interval(v, conf=conf, coverage=coverage)
    k_exact = tn["k_exact"]
    k_howe = tn["k_howe"]
    tol = (tn["lower"], tn["upper"]) if math.isfinite(k_exact) else (None, None)
    tol_norm = {
        "level": conf, "coverage": coverage,
        "k_exact": k_exact, "lower": tol[0], "upper": tol[1],
        "k_howe": k_howe,
        "howe_minus_exact": tn["howe_minus_exact"],
        "achieved_conf_at_howe_k": tn["achieved_conf_at_howe_k"],
        "method": tn["method"],
    }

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
        "tolerance_normal": tol_norm,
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
