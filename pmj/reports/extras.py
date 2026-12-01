"""Toggle resolution and optional statistics rows for Phase 1.

Nothing in this module imports scipy at module scope. ``compute_extra_rows``
resolves ``pmj.stats.inference`` lazily, so *importing* the report package
still does not drag scipy into the process. All features are enabled by
default: see :func:`resolve_extras`. Pass ``""`` / ``"none"`` to fall back to
the classic 3-plot report.
"""
from __future__ import annotations

from ..core.theme import LABELS
from .rows import Row, fmt

FEATURE_ORDER = ("boxplot", "cdf", "probability", "ad_p", "ppk",
                 "tolerance", "fit_all")
# User-facing default. The shipped exe bundles scipy, so all features
# are live; on a bare interpreter render() falls back if scipy is missing.
DEFAULT_EXTRAS = FEATURE_ORDER
_DISABLE = frozenset({"none", "off", "classic", "no"})


def parse_extras(spec) -> tuple[str, ...]:
    """Parse a CLI string / iterable into a validated tuple of feature names.

    ``None`` / ``""`` mean "no extras" at this level; callers that need the
    user-facing default should use :func:`resolve_extras` instead.
    """
    if spec is None or spec == "" or spec is False:
        return ()
    if isinstance(spec, str):
        names = [s.strip() for s in spec.split(",") if s.strip()]
    else:
        names = [str(s).strip() for s in spec if str(s).strip()]
    lowered = [n.lower() for n in names]
    if any(n in _DISABLE for n in lowered):
        return ()
    if any(n == "all" for n in lowered):
        return FEATURE_ORDER
    unknown = [n for n in lowered if n not in FEATURE_ORDER]
    if unknown:
        raise ValueError(
            f"unknown extra(s): {', '.join(unknown)}; "
            f"available: {', '.join(FEATURE_ORDER)}, all, none")
    return tuple(dict.fromkeys(lowered))


def resolve_extras(spec=None) -> tuple[str, ...]:
    """Resolve a user-facing extras spec; ``None`` means the default (all on)."""
    if spec is None:
        return DEFAULT_EXTRAS
    return parse_extras(spec)


def resolve_toggles(report, enabled) -> tuple[list[str], list[str]]:
    """Split enabled toggles into plot ids and statistics row features."""
    plot_ids: list[str] = []
    row_features: list[str] = []
    for name in enabled:
        conf = report.toggles.get(name)
        if conf is None:
            raise ValueError(
                f"report {report.id!r} has no toggle {name!r}; "
                f"available: {sorted(report.toggles)}")
        kind = conf.get("type")
        if kind == "plot":
            plot_ids.append(conf["plot"])
        elif kind == "rows":
            row_features.extend(conf["rows"])
        else:
            raise ValueError(f"bad toggle config for {name!r}: {conf!r}")
    return plot_ids, row_features


def compute_extra_rows(features, ctx) -> list[Row]:
    """Build the appended stats-panel rows. Requires scipy only when called."""
    features = set(features)
    if not features:
        return []

    from ..stats import inference as inf  # lazy on purpose

    inf.require_scipy()
    rows: list[Row] = [("H", LABELS["extended"], "")]
    ex = LABELS["rows_ext"]

    if "ad_p" in features:
        nt = inf.normality(ctx.values)
        rows.append(("R", ex["AD_A2"], fmt(nt.get("anderson_A2"), 4)))
        rows.append(("R", ex["AD_p"], fmt(nt.get("anderson_p_table"), 4)))

    if "ppk" in features:
        # Same rule as Cp/Cpk in Summary Statistics: with no spec limits there
        # is nothing to assess, so the panel does not carry two NaN rows.
        has_spec = (ctx.stats.lsl is not None or ctx.stats.usl is not None)
        if has_spec:
            cap = inf.capability(ctx.values, ctx.stats.lsl, ctx.stats.usl)
            rows.append(("R", ex["Pp"], fmt(cap.get("pp"), 3)))
            rows.append(("R", ex["Ppk"], fmt(cap.get("ppk"), 3)))

    if "tolerance" in features:
        rows.extend(_tolerance_rows(inf, ctx))

    if "prob_fit" in features:
        # Same memoised call the probability plot makes - no extra MLE work.
        data = inf.probability_plot_data(ctx.values)
        info = data.get("info") or {}
        rows.append(("R", ex["Prob_Mean"], fmt(info.get("mean"), 4)))
        rows.append(("R", ex["Prob_Sd"], fmt(info.get("sd"), 4)))
        rows.append(("R", ex["Prob_CI"], _sd_ci_text(ctx, data)))

    if "fit_compare" in features:
        rows.extend(_fit_all_rows(inf, ctx))

    return rows


def _tolerance_rows(inf, ctx) -> list[Row]:
    """Two-sided 95%/99% tolerance intervals (normal + non-parametric).

    The normal interval uses the exact two-sided tolerance factor (root of
    the Odeh-Owen integral equation), not the Howe/Wald-Wolfowitz closed
    form - the label therefore says "Exact". The non-parametric row is
    distribution-free [min, max]; its achieved confidence is printed inline
    because with small n it silently falls short of the nominal 95%.
    """
    ex = LABELS["rows_ext"]
    iv = inf.intervals(ctx.values)  # conf=0.95, coverage=0.99 defaults
    tn = iv["tolerance_normal"]
    npv = iv["tolerance_nonparametric"]
    conf_pct = npv.get("achieved_confidence")
    if conf_pct is not None and conf_pct == conf_pct:  # not NaN
        np_text = (f"{fmt(npv['lower'])} ~ {fmt(npv['upper'])}"
                   f"  (conf {conf_pct * 100.0:.1f}%)")
    else:
        np_text = f"{fmt(npv.get('lower'))} ~ {fmt(npv.get('upper'))}"
    return [
        ("R", ex["Tol_Normal"], f"{fmt(tn.get('lower'))} ~ {fmt(tn.get('upper'))}"),
        ("R", ex["Tol_k"], fmt(tn.get("k_exact"), 3)),
        ("R", ex["Tol_NP"], np_text),
    ]


def _sd_ci_text(ctx, data) -> str:
    """Model-based Std Dev with its 95% CI; delta method for non-normal fits.

    For the Normal fit this is exactly the classic chi-square interval on the
    sample sd (already in Summary Statistics) - recomputed here so the
    probability-plot block reads standalone. For a 2-parameter skewed fit the
    sd is a function of the MLEs, so the interval comes from the delta method
    on the same information matrix the plot's band uses. ``inf`` is imported
    by the caller's scope; both branches degrade to NaN text.
    """
    from ..stats import inference as inf

    best = data.get("best")
    info = data.get("info") or {}
    fitted_sd = info.get("sd")
    if not best:
        return LABELS["prob_undetermined"]
    if best == "normal":
        iv = inf.intervals(ctx.values, conf=0.95)
        sd_iv = iv["sd_ci"]
        return f"{fmt(sd_iv['lower'])} ~ {fmt(sd_iv['upper'])}"
    se = _fitted_sd_se(inf, ctx.values, best, info.get("params") or [])
    if se is None or fitted_sd is None:
        return fmt(fitted_sd, 4)
    return f"{fmt(fitted_sd - 1.96 * se)} ~ {fmt(fitted_sd + 1.96 * se)}"


def _fitted_sd_se(inf, values, best, theta):
    """Delta-method se of the fitted distribution's sd (None if undefined)."""
    import numpy as np

    try:
        st = inf._stats()
        dist = getattr(st, inf._DIST_ATTR[best])
        th = np.asarray(theta, dtype=float)
        if th.size == 0 or not np.all(np.isfinite(th)):
            return None

        def sd_of(t):
            s = dist.std(*t)
            s = float(s)
            return s if np.isfinite(s) else 0.0

        from scipy import optimize

        def nll(t):
            try:
                ll = float(np.sum(dist.logpdf(np.asarray(values, dtype=float), *t)))
            except Exception:
                return 1e12
            return -ll if np.isfinite(ll) else 1e12

        k = th.size
        h = np.maximum(np.abs(th) * 1e-4, 1e-6)
        hess = np.empty((k, k))
        for i in range(k):
            for j in range(i, k):
                ei = np.zeros(k); ei[i] = h[i]
                ej = np.zeros(k); ej[j] = h[j]
                hess[i, j] = hess[j, i] = (
                    nll(th + ei + ej) - nll(th + ei - ej)
                    - nll(th - ei + ej) + nll(th - ei - ej)) / (4 * h[i] * h[j])
        cov = np.linalg.pinv(hess)
        g = np.empty(k)
        for i in range(k):
            ei = np.zeros(k); ei[i] = max(abs(th[i]) * 1e-4, 1e-7)
            g[i] = (sd_of(th + ei) - sd_of(th - ei)) / (2 * ei[i])
        var = float(g @ cov @ g)
        return np.sqrt(var) if np.isfinite(var) and var >= 0 else None
    except Exception:
        return None


def _fit_all_rows(inf, ctx) -> list[Row]:
    """Distribution comparison block, ranked by AICc (JMP 'Fit All')."""
    ex = LABELS["rows_ext"]
    names = LABELS["fit_names"]
    fits = inf.fit_all_cached(ctx.values)
    best = fits.get("_best_aicc")

    scored = sorted(
        ((e.get("aicc") if e.get("aicc") is not None else e.get("aic"), name)
         for name, e in fits.items()
         if name != "_best_aicc" and e.get("aic") is not None),
        key=lambda t: t[0])

    out: list[Row] = []
    out.append(("R", ex["BestFit"],
                names.get(best, LABELS["prob_undetermined"])))
    if best:
        entry = fits[best]
        ll = entry.get("loglik")
        out.append(("R", ex["M2LogLike"],
                    fmt(-2.0 * ll, 2) if ll is not None else LABELS["nan"]))
        out.append(("R", ex["AICc"], fmt(entry.get("aicc"), 2)))
    for _score, name in scored:
        if name == best:
            continue
        out.append(("R", f"  {names.get(name, name)} AICc",
                    fmt(fits[name].get("aicc"), 2)))
    wb = fits.get("weibull_2p") or {}
    if wb.get("jmp_alpha") is not None:
        out.append(("R", ex["Weibull"],
                    f"{wb['jmp_alpha']:.3f} / {wb['jmp_beta']:.3f}"))
    return out
