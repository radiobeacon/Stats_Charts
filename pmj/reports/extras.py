"""Toggle resolution and optional statistics rows for Phase 1.

Nothing in this module imports scipy at module scope. ``compute_extra_rows``
resolves ``pmj.stats.inference`` lazily, so *importing* the report package
still does not drag scipy into the process. The four features are enabled by
default: see :func:`resolve_extras`. Pass ``""`` / ``"none"`` to fall back to
the classic 3-plot report.
"""
from __future__ import annotations

from ..core.theme import LABELS
from .rows import Row, fmt

FEATURE_ORDER = ("boxplot", "cdf", "ad_p", "ppk")
# User-facing default. The shipped exe bundles scipy, so all four features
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
