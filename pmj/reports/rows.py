"""Report row builders: produce content, never draw.

Separating row generation from layout lets CLI / GUI / summary.csv / a future
HTML dashboard consume the same lines without duplicating formatting rules.
"""
from __future__ import annotations

import math

import numpy as np

from ..core.theme import LABELS
from ..stats.assessment import build_assessment
from ..stats.descriptives import Stats, compute_quantiles

Row = tuple[str, str, str]  # ("H" header | "R" row, label, value)


def fmt(x: float, nd: int = 3) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return LABELS["nan"]
    return f"{x:.{nd}f}"


def quantile_lines(v: np.ndarray) -> list[Row]:
    lines: list[Row] = [("H", LABELS["quantiles"], "")]
    for p, val in compute_quantiles(v):
        label = (LABELS["minimum"] if p == 0 else
                 LABELS["maximum"] if p == 100 else f"{p:g}%")
        lines.append(("R", label, fmt(val)))
    return lines


def summary_lines(stats: Stats) -> list[Row]:
    r = LABELS["rows"]
    rows = [
        (r["N"], f"{stats.n}"),
        (r["Mean"], fmt(stats.mean, 4)),
        (r["StdDev"], fmt(stats.sd, 4)),
        (r["StdErr"], fmt(stats.se, 4)),
        (r["CI"], f"{fmt(stats.ci_lo)} ~ {fmt(stats.ci_hi)}"),
        (r["Variance"], fmt(stats.var, 4)),
        (r["CV"], fmt(stats.cv, 2)),
        (r["Skewness"], fmt(stats.skew, 3)),
        (r["Kurtosis"], fmt(stats.kurt, 3)),
        (r["Minimum"], fmt(stats.min, 3)),
        (r["Maximum"], fmt(stats.max, 3)),
    ]
    if stats.lsl is not None or stats.usl is not None:
        if stats.lsl is not None:
            rows.append((r["LSL"], f"{stats.lsl:g}"))
        if stats.usl is not None:
            rows.append((r["USL"], f"{stats.usl:g}"))
        rows.append((r["Cp"], fmt(stats.cp, 3)))
        rows.append((r["Cpk"], fmt(stats.cpk, 3)))
    lines: list[Row] = [("H", LABELS["summary"], "")]
    lines.extend(("R", k, val) for k, val in rows)
    return lines


def assessment_lines(stats: Stats, q: np.ndarray, sv: np.ndarray) -> list[Row]:
    verdict = build_assessment(stats, q, sv)
    if not verdict:
        return []
    lines: list[Row] = [("H", LABELS["assessment"], "")]
    lines.extend(("R", k, val) for k, val in verdict)
    return lines


def build_report_lines(v: np.ndarray, stats: Stats, q: np.ndarray,
                       sv: np.ndarray,
                       extra_rows: tuple[Row, ...] = ()) -> list[Row]:
    """Assemble the stats panel. ``extra_rows`` is empty by default, so the
    shipped report keeps exactly its original row count and spacing."""
    lines = quantile_lines(v)
    lines.extend(summary_lines(stats))
    lines.extend(assessment_lines(stats, q, sv))
    lines.extend(extra_rows)
    return lines
