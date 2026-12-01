"""Scipy-backed reference statistics for the golden comparison dataset.

This is the *landing zone* for scipy (roadmap D2 / Phase 1). The default
shipped exe does NOT bundle scipy and the existing report numbers still come
from the dependency-free ``pmj/stats/*`` core. Phase 1 features reach this
module through the optional facade :mod:`pmj.stats.inference`, which resolves
it lazily via ``importlib`` so the default build never needs scipy.

The functions below are independent re-derivations used to produce
authoritative expected values in ``tests/golden`` and to quantify how far the
dependency-free core sits from scipy *before* the runtime is switched over.

scipy is imported lazily inside each function so that collecting ``pmj``
submodules for PyInstaller never needs scipy at build time.
"""
from __future__ import annotations

import math

import numpy as np

QUANTILE_PCTS = (0, 0.5, 2.5, 10, 25, 50, 75, 90, 97.5, 99.5, 100)


def _degenerate(v: np.ndarray) -> bool:
    """True for samples where MLE fits / normality tests are ill-defined."""
    if int(v.size) < 3:
        return True
    m = abs(float(np.mean(v)))
    return float(np.ptp(v)) <= 1e-6 * max(m, 1.0)


def versions() -> dict[str, str]:
    import sys

    import scipy

    return {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def _stats():
    from scipy import stats

    return stats


# --------------------------------------------------------------------------
# Distributions
# --------------------------------------------------------------------------
def t_ppf(p: float, df: float) -> float:
    return float(_stats().t.ppf(p, df))


def t_cdf(t: float, df: float) -> float:
    return float(_stats().t.cdf(t, df))


def t_reference(df: float) -> dict[str, float]:
    """Authoritative t-distribution values for a given degrees of freedom."""
    if not math.isfinite(df) or df <= 0:
        return {}
    st = _stats()
    return {
        "t_ppf_0.975": float(st.t.ppf(0.975, df)),
        "t_ppf_0.995": float(st.t.ppf(0.995, df)),
        "t_cdf_at_2.0": float(st.t.cdf(2.0, df)),
        "t_sf_at_1.5": float(st.t.sf(1.5, df)),
    }


def normal_scores(n: int, method: str = "blom") -> np.ndarray:
    """Normal order scores. JMP uses Blom; Minitab uses Benard median rank."""
    i = np.arange(1, n + 1, dtype=float)
    if method == "blom":
        p = (i - 0.375) / (n + 0.25)
    elif method == "rankit":
        p = (i - 0.5) / n
    elif method == "median_rank":
        p = (i - 0.3) / (n + 0.4)
    else:
        raise ValueError(f"unknown plotting position: {method!r}")
    return np.asarray(_stats().norm.ppf(p), dtype=float)


def score_positions(n: int) -> dict[str, list[float]]:
    return {m: normal_scores(n, m).tolist()
            for m in ("blom", "rankit", "median_rank")}


# --------------------------------------------------------------------------
# Quantiles and descriptives
# --------------------------------------------------------------------------
def quantiles(v: np.ndarray, pcts=QUANTILE_PCTS) -> dict[str, float]:
    """Type 6 (Weibull, p_k = k/(n+1)) quantiles - the JMP/Minitab convention.

    ``np.percentile(..., method="weibull")`` reproduces JMP's interpolation
    point-for-point at every report percentile and clamps 0% / 100% to the
    sample min/max. This was confirmed against real JMP 16 output
    (tests/jmp_ref); the previous numpy "linear" (Type 7) axis only agreed at
    the median. Kept as an independent numpy re-derivation (not imported from
    the dependency-free core) so a divergence here flags a real bug.
    """
    out: dict[str, float] = {}
    for p in pcts:
        out[f"{p:g}"] = float(np.percentile(v, p, method="weibull"))
    return out


def histogram_fd_bins(v: np.ndarray) -> int:
    """Freedman-Diaconis bin count with the 6..24 clamp used by the report."""
    n = int(v.size)
    span = float(np.max(v) - np.min(v))
    q1, q3 = np.percentile(v, [25, 75], method="weibull")
    iqr = float(q3 - q1)
    if iqr > 0:
        fd = 2.0 * iqr / n ** (1.0 / 3.0)
        bins = int(math.ceil(span / fd)) if fd > 0 else 10
    else:
        bins = 10
    return max(6, min(24, bins))


def descriptives(v: np.ndarray, lsl: float | None = None,
                 usl: float | None = None) -> dict:
    """Independent scipy/numpy derivation of every summary statistic.

    ``sd`` is the sample sd (ddof=1); ``sd_pop`` is the population sd
    (ddof=0). Cp/Cpk use ``sd`` (the project's current, overall-sigma Cpk),
    Pp/Ppk use ``sd_pop`` (Minitab's overall sigma). The gap between the two
    is one of the roadmap's known traps and is recorded explicitly.
    """
    st = _stats()
    n = int(v.size)
    mean = float(np.mean(v))
    sd = float(np.std(v, ddof=1)) if n > 1 else float("nan")
    sd_pop = float(np.std(v, ddof=0)) if n > 0 else float("nan")
    var = sd ** 2 if n > 1 else float("nan")
    se = sd / math.sqrt(n) if n > 1 else float("nan")
    if n > 1:
        tq = float(st.t.ppf(0.975, n - 1))
        ci_lo, ci_hi = mean - tq * se, mean + tq * se
    else:
        ci_lo = ci_hi = float("nan")
    q1, med, q3 = np.percentile(v, [25, 50, 75], method="weibull")

    # scipy's bias=False matches JMP's sample-corrected G1 / G2 for n>=5.
    # Near-constant samples trigger a precision-loss RuntimeWarning; the
    # values are still recorded so the boundary can be diffed, but keep the
    # generator output clean.
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        skew = float(st.skew(v, bias=False)) if n > 2 and sd > 0 else float("nan")
        kurt = (float(st.kurtosis(v, bias=False, fisher=True))
                if n > 4 and sd > 0 else float("nan"))
    # Raw moment ratios (g1 / g2) are kept so boundary cases (n=3,4,5) can
    # be diagnosed: the dependency-free core falls back to these for small n.
    d = v - mean
    m2 = float(np.mean(d ** 2))
    g1 = float(np.mean(d ** 3) / m2 ** 1.5) if m2 > 0 else float("nan")
    g2 = float(np.mean(d ** 4) / m2 ** 2 - 3.0) if m2 > 0 else float("nan")

    out = {
        "n": n,
        "mean": mean,
        "sd": sd,
        "sd_pop": sd_pop,
        "se": se,
        "var": var,
        "cv": 100.0 * sd / mean if mean else float("nan"),
        "skew": skew,
        "kurt": kurt,
        "skew_raw_g1": g1,
        "kurt_raw_g2": g2,
        "min": float(np.min(v)),
        "q1": float(q1),
        "median": float(med),
        "q3": float(q3),
        "max": float(np.max(v)),
        "ci_lo": float(ci_lo),
        "ci_hi": float(ci_hi),
    }

    has_lower = lsl is not None
    has_upper = usl is not None
    if has_lower and has_upper and sd > 0:
        out["cp"] = (usl - lsl) / (6.0 * sd)
    else:
        out["cp"] = float("nan")
    if sd > 0 and (has_lower or has_upper):
        cands = []
        if has_upper:
            cands.append((usl - mean) / (3.0 * sd))
        if has_lower:
            cands.append((mean - lsl) / (3.0 * sd))
        out["cpk"] = min(cands)
    else:
        out["cpk"] = float("nan")
    if has_lower and has_upper and sd_pop > 0:
        out["pp"] = (usl - lsl) / (6.0 * sd_pop)
    else:
        out["pp"] = float("nan")
    if sd_pop > 0 and (has_lower or has_upper):
        cands = []
        if has_upper:
            cands.append((usl - mean) / (3.0 * sd_pop))
        if has_lower:
            cands.append((mean - lsl) / (3.0 * sd_pop))
        out["ppk"] = min(cands)
    else:
        out["ppk"] = float("nan")
    if sd > 0 and (has_lower or has_upper):
        frac = 0.0
        if has_lower:
            frac += float(st.norm.cdf((lsl - mean) / sd))
        if has_upper:
            frac += float(st.norm.sf((usl - mean) / sd))
        out["dpmo_expected"] = frac * 1e6
        mask = np.zeros(v.size, dtype=bool)
        if has_lower:
            mask |= v < lsl
        if has_upper:
            mask |= v > usl
        out["dpmo_observed"] = float(np.mean(mask)) * 1e6
        # Six Sigma convention: 1.5 sigma long-term shift added to the
        # short-term Z from the expected tail fraction. When the tail
        # fraction underflows to 0 (spec limits many sigmas away) or saturates
        # at 1 (spec limits entirely outside the data), the Z is not finite:
        # record NaN rather than +/-inf so the JSON golden value and the
        # runtime facade agree (both serialise to null).
        if 0.0 < frac < 1.0:
            z = float(st.norm.isf(max(frac, 1e-300))) + 1.5
            out["sigma_level"] = z if math.isfinite(z) else float("nan")
        else:
            out["sigma_level"] = float("nan")
        if has_lower and has_upper:
            target = 0.5 * (lsl + usl)
            tau = math.sqrt(sd ** 2 + (mean - target) ** 2)
            out["cpm"] = (usl - lsl) / (6.0 * tau) if tau > 0 else float("nan")
        else:
            out["cpm"] = float("nan")
    else:
        out["dpmo_expected"] = out["dpmo_observed"] = float("nan")
        out["sigma_level"] = out["cpm"] = float("nan")
    return out


# --------------------------------------------------------------------------
# QQ / normality / distribution fitting
# --------------------------------------------------------------------------
def qq_fit(v: np.ndarray) -> dict:
    st = _stats()
    n = int(v.size)
    q = normal_scores(n, "blom")
    sv = np.sort(v)
    coef = np.polyfit(q, sv, 1)
    fit = np.polyval(coef, q)
    ss_res = float(np.sum((sv - fit) ** 2))
    ss_tot = float(np.sum((sv - sv.mean()) ** 2))
    r2_poly = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    try:
        lr = st.linregress(q, sv)
        slope, intercept, r2 = float(lr.slope), float(lr.intercept), float(lr.rvalue ** 2)
    except Exception:  # constant / degenerate samples
        slope, intercept, r2 = float(coef[0]), float(coef[1]), r2_poly
    return {
        "slope": slope,
        "intercept": intercept,
        "r2": r2,
        "polyfit_slope": float(coef[0]),
        "polyfit_intercept": float(coef[1]),
        "r2_polyfit": r2_poly,
        "scores_blom": q.tolist(),
        "scores_rankit": normal_scores(n, "rankit").tolist(),
        "scores_median_rank": normal_scores(n, "median_rank").tolist(),
        "sorted_values": sv.tolist(),
    }


def normality_tests(v: np.ndarray, seed: int = 20261127,
                    include_mc: bool = True) -> dict:
    """Shapiro-Wilk + Anderson-Darling, with every p-value convention labelled.

    scipy's ``anderson`` has no single canonical p-value: the legacy result
    exposes a critical-value table, scipy >=1.17 offers a table-interpolated
    p-value (capped at 0.15) or a Monte-Carlo p-value. All are recorded with
    their method so a later JMP/Minitab comparison can pick the matching
    convention instead of silently inheriting one.

    ``include_mc=False`` skips the seeded 10,000-sample Monte-Carlo run. The
    golden generator keeps it on (so the reference is complete); the runtime
    facade ``pmj.stats.inference`` turns it off by default because it costs
    ~0.3 s per call and is not needed for the A2 / Shapiro report rows.
    """
    import warnings

    st = _stats()
    n = int(v.size)
    out: dict = {"n": n}
    if _degenerate(v):
        out["skipped"] = ("n<3 or (near-)zero range: normality tests and "
                          "Monte-Carlo null distribution are undefined")
        for k in ("shapiro_W", "shapiro_p", "anderson_A2",
                  "anderson_critical_values", "anderson_reject_at_5pct",
                  "anderson_p_table", "anderson_p_mc"):
            out[k] = None
        return out

    try:
        sw = st.shapiro(v)
        out["shapiro_W"] = float(sw.statistic)
        out["shapiro_p"] = float(sw.pvalue)
    except Exception as exc:  # n < 3, constant data, ...
        out["shapiro_W"] = out["shapiro_p"] = None
        out["shapiro_error"] = type(exc).__name__

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            legacy = st.anderson(v, dist="norm")
        out["anderson_A2"] = float(legacy.statistic)
        out["anderson_critical_values"] = {
            f"{float(sl):g}": float(cv)
            for sl, cv in zip(legacy.significance_level, legacy.critical_values)
        }
        out["anderson_reject_at_5pct"] = bool(
            float(legacy.statistic) > float(legacy.critical_values[
                list(legacy.significance_level).index(5.0)]))
    except Exception as exc:
        out["anderson_A2"] = None
        out["anderson_error"] = type(exc).__name__

    try:
        tab = st.anderson(v, dist="norm", method="interpolate")
        out["anderson_p_table"] = float(tab.pvalue)
        out["anderson_p_table_note"] = (
            "scipy>=1.17 table-interpolated p-value; capped at 0.15, "
            "coarse for well-fitting samples")
    except Exception as exc:
        out["anderson_p_table"] = None
        out["anderson_p_table_error"] = type(exc).__name__

    if not include_mc:
        out["anderson_p_mc"] = None
        out["anderson_p_mc_note"] = (
            "skipped (include_mc=False); runtime uses the A2 statistic and "
            "the table-interpolated p-value instead")
    else:
        try:
            from scipy.stats import goodness_of_fit

            gof = goodness_of_fit(st.norm, v, statistic="ad",
                                  n_mc_samples=10000, random_state=seed)
            out["anderson_p_mc"] = float(gof.pvalue)
            out["anderson_p_mc_note"] = (
                "scipy.stats.goodness_of_fit, statistic='ad', "
                "n_mc_samples=10000, random_state=SEED (seeded Monte Carlo)")
        except Exception as exc:
            out["anderson_p_mc"] = None
            out["anderson_p_mc_error"] = type(exc).__name__

    out["p_value_note"] = (
        "JMP/Minitab report a Stephens(1974) analytic AD p-value; none of "
        "the scipy variants above matches it exactly. Keep the A2 statistic "
        "as the authoritative value and fill jmp_reference / "
        "minitab_reference when real software output is available.")
    return out


def distribution_fit(v: np.ndarray) -> dict:
    """MLE fits + AIC / AICc for the Phase 1 'Fit All' comparison."""
    st = _stats()
    n = int(v.size)
    candidates = {
        "normal": (st.norm, (), 2),
        "lognormal": (st.lognorm, (0,), 2),
        "weibull_2p": (st.weibull_min, (0,), 2),
        "gamma_2p": (st.gamma, (0,), 2),
        "exponential_1p": (st.expon, (0,), 1),
    }
    out: dict[str, dict] = {}
    if _degenerate(v):
        for name, (_dist, _floc, k) in candidates.items():
            out[name] = {"k": k, "aic": None, "aicc": None,
                         "loglik": None, "params": None, "error": None,
                         "skipped": "(near-)constant sample: MLE undefined"}
        out["_best_aicc"] = None
        return out
    for name, (dist, floc, k) in candidates.items():
        entry: dict = {"k": k, "aic": None, "aicc": None,
                       "loglik": None, "params": None, "error": None}
        try:
            if floc:
                params = dist.fit(v, floc=0)
            else:
                params = dist.fit(v)
            ll = float(np.sum(dist.logpdf(v, *params)))
            if math.isfinite(ll):
                aic = 2 * k - 2 * ll
                denom = n - k - 1
                aicc = aic + 2 * k * (k + 1) / denom if denom > 0 else None
                entry.update(aic=aic, aicc=aicc, loglik=ll,
                             params=[float(p) for p in params])
                if name == "weibull_2p":
                    # JMP parameterisation: alpha = scale, beta = shape.
                    entry["jmp_alpha"] = float(params[2])
                    entry["jmp_beta"] = float(params[0])
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"[:200]
        out[name] = entry
    ranked = [(e["aicc"] if e["aicc"] is not None else e["aic"], name)
              for name, e in out.items() if e["aic"] is not None]
    out["_best_aicc"] = min(ranked)[1] if ranked else None
    return out


# --------------------------------------------------------------------------
# Tolerance intervals (exact two-sided normal factor)
# --------------------------------------------------------------------------
# The delivered report needs x_bar +- k*S such that the interval covers at
# least a fraction ``p`` of the population with probability ``conf``. That
# k has a closed-form *approximation* (Wald-Wolfowitz / Howe) but the exact
# value is the root of an integral equation (Odeh & Owen 1980).
#
# Derivation (location/scale invariant -> set mu=0, sigma=1):
#     U = sqrt(n) (xbar - mu) / sigma ~ N(0,1)
#     V = (n - 1) S^2 / sigma^2       ~ chi2(df = n-1),  U and V independent
#     content C(k, U, V) = Phi(s + d) - Phi(s - d)
#         with s = U / sqrt(n),  d = k * sqrt(V / df)
#     confidence gamma(k) = P( C >= p )
#
# dC/dd = phi(s + d) + phi(s - d) > 0, so C is strictly increasing in V and
# the event {C >= p} is exactly {V >= V*(U)}:
#     V*(u) = df * d*(u)^2 / k^2,  d*(u) solves Phi(s+d) - Phi(s-d) = p
#     gamma(k) = INT phi(u) * chi2_sf( df * d*(u)^2 / k^2 , df ) du
# d*(u) does not depend on k, so it is computed once per (n, p) and reused
# across the root solve.
#
# Validation (tests/test_inference.py):
#   * 57 published exact table points (two-sided, conf .95/.99, p .90/.95/.99,
#     n 5..1000) reproduced to <= 5e-4 = the tables' own 3-decimal rounding;
#   * brute-force Monte Carlo of the definition agrees within sampling error;
#   * gamma(k*) hits the nominal confidence to ~1e-12.
_TOL_CACHE: dict[tuple[int, float], tuple] = {}


def _phi_arr(x):
    return np.exp(-0.5 * np.asarray(x, dtype=float) ** 2) / math.sqrt(2.0 * math.pi)


def _dstar_grid(s, p: float) -> np.ndarray:
    """Newton solve for the unique d >= 0 with Phi(s+d) - Phi(s-d) = p.

    The derivative w.r.t. d is phi(s+d) + phi(s-d) - strictly positive, so
    the root is unique and Newton converges from d=2. Underflow of that
    derivative (far tails) is handled by freezing the step, not dividing.
    """
    s = np.asarray(s, dtype=float)
    from scipy import special

    d = np.full(s.shape, 2.0)
    for _ in range(200):
        c = special.ndtr(s + d) - special.ndtr(s - d) - p
        dc = _phi_arr(s + d) + _phi_arr(s - d)
        with np.errstate(divide="ignore", invalid="ignore"):
            step = np.where(dc > 0.0, c / dc, 0.0)
        d = np.clip(d - step, 0.0, 60.0)
        if np.max(np.abs(step)) < 1e-15:
            break
    return d


def _tol_cache(n: int, p: float):
    """Fixed Gauss-Legendre nodes for gamma(k): (weight*phi(u), df*d*^2)."""
    key = (n, p)
    hit = _TOL_CACHE.get(key)
    if hit is not None:
        return hit
    from numpy.polynomial.legendre import leggauss

    x, w = leggauss(400)
    lo, hi = -9.0, 6.0
    u = 0.5 * (hi - lo) * x + 0.5 * (hi + lo)
    wu = 0.5 * (hi - lo) * w * _phi_arr(u)
    vstar = (n - 1) * _dstar_grid(u / math.sqrt(n), p) ** 2
    _TOL_CACHE[key] = (wu, vstar)
    return _TOL_CACHE[key]


def tolerance_gamma(k: float, n: int, p: float) -> float:
    """Confidence that xbar +- k*S covers at least fraction p of N(mu, sd).

    This is the defining integral of the exact two-sided tolerance factor;
    ``k_tolerance_exact`` is its inverse. Returns NaN for n < 2 or k <= 0.
    """
    if n < 2 or not (k > 0):
        return float("nan")
    from scipy import stats

    wu, vstar = _tol_cache(int(n), float(p))
    return float(np.dot(wu, stats.chi2.sf(vstar / (k * k), n - 1)))


def k_tolerance_howe(n: int, p: float, conf: float) -> float:
    """Wald-Wolfowitz / Howe closed-form approximation of the factor.

    Kept only as a labelled contrast: it is NOT conservative in general.
    At the report's operating point (n=156, p=0.99, conf=0.95) it yields an
    actual confidence of ~0.9496, i.e. slightly anti-conservative.
    """
    from scipy import stats

    if n < 2:
        return float("nan")
    z = float(stats.norm.ppf((1.0 + p) / 2.0))
    df = n - 1
    chi = float(stats.chi2.ppf(1.0 - conf, df))
    if chi <= 0:
        return float("nan")
    return math.sqrt(df * (1.0 + 1.0 / n) * z * z / chi)


_K_EXACT_CACHE: dict[tuple[int, float, float], float] = {}


def k_tolerance_exact(n: int, p: float, conf: float) -> float:
    """Exact two-sided normal tolerance factor: the root of gamma(k) = conf.

    Depends only on (n, p, conf) - never on the data - so it is memoised.
    """
    from scipy.optimize import brentq

    if n < 2:
        return float("nan")
    if not (0.0 < conf < 1.0) or not (0.0 < p < 1.0):
        raise ValueError("conf and p must both be in (0, 1)")
    key = (int(n), float(p), float(conf))
    hit = _K_EXACT_CACHE.get(key)
    if hit is not None:
        return hit

    from scipy import stats

    wu, vstar = _tol_cache(key[0], key[1])
    df = key[0] - 1

    def g(k):
        return float(np.dot(wu, stats.chi2.sf(vstar / (k * k), df))) - conf

    z = float(stats.norm.ppf((1.0 + p) / 2.0))
    k_lo, k_hi = z, k_tolerance_howe(n, p, conf) * 1.10
    while g(k_lo) > 0.0 and k_lo > z * 0.01:
        k_hi, k_lo = k_lo, k_lo * 0.5
    while g(k_hi) < 0.0:
        k_hi *= 1.2
    root = float(brentq(g, k_lo, k_hi, xtol=1e-13, rtol=8.9e-16))
    _K_EXACT_CACHE[key] = root
    return root


def tolerance_interval(v: np.ndarray, conf: float = 0.95,
                       coverage: float = 0.99) -> dict:
    """Two-sided normal tolerance interval with the exact Odeh-Owen factor."""
    n = int(v.size)
    mean = float(np.mean(v))
    sd = float(np.std(v, ddof=1)) if n > 1 else float("nan")
    k = k_tolerance_exact(n, coverage, conf) if n > 1 else float("nan")
    k_hw = k_tolerance_howe(n, coverage, conf) if n > 1 else float("nan")
    ok = math.isfinite(k) and math.isfinite(sd)
    return {
        "n": n, "conf": conf, "coverage": coverage,
        "mean": mean, "sd": sd,
        "k_exact": k,
        "lower": mean - k * sd if ok else float("nan"),
        "upper": mean + k * sd if ok else float("nan"),
        "k_howe": k_hw,
        "howe_minus_exact": (k_hw - k if math.isfinite(k_hw) and ok
                             else float("nan")),
        "achieved_conf_at_howe_k": (tolerance_gamma(k_hw, n, coverage)
                                    if math.isfinite(k_hw) else float("nan")),
        "method": ("Exact two-sided normal tolerance factor: root of "
                   "gamma(k) = INT phi(u) chi2_sf(df*d*(u)^2/k^2, df) du = "
                   "conf, where d*(u) solves Phi(s+d)-Phi(s-d)=coverage. "
                   "Odeh-Owen integral equation, solved numerically. NOT the "
                   "Wald-Wolfowitz/Howe closed form (kept as k_howe for "
                   "contrast; it is slightly anti-conservative)."),
    }


# --------------------------------------------------------------------------
# SPC constants (Phase 2 landing zone)
# --------------------------------------------------------------------------
def c4(n: int) -> float:
    """Unbiasing constant for the sample standard deviation."""
    from scipy import special

    return math.sqrt(2.0 / (n - 1)) * math.exp(
        special.gammaln(n / 2.0) - special.gammaln((n - 1) / 2.0))


def d2(n: int) -> float:
    """Expected range of n standard normals, by numerical integration."""
    from scipy import integrate

    st = _stats()
    f = lambda x: 1.0 - (1.0 - st.norm.cdf(x)) ** n - st.norm.cdf(x) ** n
    return float(integrate.quad(f, -9.0, 9.0, epsabs=1e-11)[0])


def control_chart(v: np.ndarray) -> dict:
    """I-MR reference limits plus unbiased constants for common subgroup sizes."""
    mr = np.abs(np.diff(v))
    mr_bar = float(np.mean(mr)) if mr.size else float("nan")
    d2_2 = d2(2)
    sigma_within = mr_bar / d2_2 if math.isfinite(mr_bar) else float("nan")
    mean = float(np.mean(v))
    constants = {}
    for k in (2, 3, 5, 10):
        try:
            constants[str(k)] = {"c4": c4(k), "d2": d2(k)}
        except Exception as exc:
            constants[str(k)] = {"error": type(exc).__name__}
    return {
        "i_mr": {
            "center": mean,
            "mr_bar": mr_bar,
            "d2_n2": d2_2,
            "sigma_within": sigma_within,
            "i_ucl": mean + 3.0 * sigma_within,
            "i_lcl": mean - 3.0 * sigma_within,
            "mr_ucl": 3.267 * mr_bar,  # D4(n=2), standard table constant
            "mr_lcl": 0.0,
        },
        "constants": constants,
        "constants_note": (
            "c4 from gamma functions; d2 from numerical integration of the "
            "range expectation. A2/D3/D4 for n>2 are computed in Phase 2; "
            "D4(n=2)=3.267 is the published table value."),
    }


def compute_all(v: np.ndarray, lsl=None, usl=None, seed: int = 20261127,
                include_mc: bool = True) -> dict:
    """One call producing the complete authoritative record for a case."""
    n = int(v.size)
    desc = descriptives(v, lsl, usl)
    return {
        "n": n,
        "spec": {"lsl": lsl, "usl": usl},
        "quantiles": quantiles(v),
        "descriptives": desc,
        "qq": qq_fit(v),
        "t_dist": t_reference(n - 1) if n > 1 else {},
        "normality": normality_tests(v, seed, include_mc=include_mc),
        "distribution_fit": distribution_fit(v),
        "capability_extra": {
            "pp": desc["pp"],
            "ppk": desc["ppk"],
            "cpm": desc["cpm"],
            "dpmo_expected": desc["dpmo_expected"],
            "dpmo_observed": desc["dpmo_observed"],
            "sigma_level": desc["sigma_level"],
            "note": ("Cp/Cpk currently use the overall sample sd (ddof=1); "
                     "Minitab defines within-sigma Cp/Cpk and overall-sigma "
                     "Pp/Ppk. This is a known Phase 1 decision point."),
        },
        "control_chart": control_chart(v),
        "tolerance_interval": tolerance_interval(v),
        "histogram_fd_bins": histogram_fd_bins(v),
        "jmp_reference": None,
        "minitab_reference": None,
    }
