"""Toggle resolution and optional statistics rows for Phase 1.

Nothing in this module imports scipy at module scope. ``compute_extra_rows``
resolves ``pmj.stats.inference`` lazily, so the default report path stays
dependency-free (guarded by tests/test_inference.py's subprocess assertion).
"""
from __future__ import annotations

from ..core.theme import LABELS
from .rows import Row, fmt

FEATURE_ORDER = ("boxplot", "cdf", "ad_p", "ppk")


def parse_extras(spec) -> tuple[str, ...]:
    """Parse a CLI string / iterable into a validated tuple of feature names."""
    if spec is None or spec == "" or spec is False:
        return ()
    if isinstance(spec, str):
        names = [s.strip() for s in spec.split(",") if s.strip()]
    else:
        names = [str(s).strip() for s in spec if str(s).strip()]
    if any(n == "all" for n in names):
        return FEATURE_ORDER
    unknown = [n for n in names if n not in FEATURE_ORDER]
    if unknown:
        raise ValueError(
            f"unknown extra(s): {', '.join(unknown)}; "
            f"available: {', '.join(FEATURE_ORDER)}, all")
    return tuple(dict.fromkeys(names))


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

    if "ad_p" in features:
        nt = inf.normality(ctx.values)
        rows.append(("R", LABELS["rows_ext"]["AD_A2"],
                     fmt(nt.get("anderson_A2"), 4)))
        rows.append(("R", LABELS["rows_ext"]["AD_p"],
                     fmt(nt.get("anderson_p_table"), 4)))

    if "ppk" in features:
        cap = inf.capability(ctx.values, ctx.stats.lsl, ctx.stats.usl)
        rows.append(("R", LABELS["rows_ext"]["Pp"], fmt(cap.get("pp"), 3)))
        rows.append(("R", LABELS["rows_ext"]["Ppk"], fmt(cap.get("ppk"), 3)))

    return rows
