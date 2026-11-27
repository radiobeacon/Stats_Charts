"""Optional Phase 1 plots: outlier box plot and empirical CDF.

Registered through the same ``@register`` mechanism as the three shipped
plots, but never referenced by ``DIST_REPORT.cells`` in the default path.
Importing this module must NOT import scipy - the extended-statistics backend
is resolved lazily, only when a toggle is actually enabled.
"""
from __future__ import annotations

from statistics import NormalDist

import numpy as np

from ..core.theme import LABELS, PALETTE as C
from .registry import PlotResult, register


def _horizontal_boxplot(ax, v, **kw):
    """Prefer ``orientation`` (matplotlib >= 3.9); fall back to ``vert``."""
    try:
        return ax.boxplot(v, orientation="horizontal", **kw)
    except TypeError:
        return ax.boxplot(v, vert=False, **kw)


@register("outlier_boxplot", needs=("y",),
          tags=("distribution", "jmp", "minitab", "phase1"))
def outlier_boxplot(ax, ctx) -> PlotResult:
    v = ctx.values
    q1, q3 = np.percentile(v, [25.0, 75.0])
    iqr = q3 - q1
    lo_fence, hi_fence = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    n_out = int(np.count_nonzero((v < lo_fence) | (v > hi_fence)))

    _horizontal_boxplot(
        ax, v, widths=0.42, patch_artist=True,
        boxprops=dict(facecolor=C["hist"], edgecolor=C["hist_edge"], lw=1.2),
        medianprops=dict(color=C["median"], lw=1.9),
        whiskerprops=dict(color=C["ink"], lw=1.1),
        capprops=dict(color=C["ink"], lw=1.1),
        flierprops=dict(marker="o", markersize=4.6, markerfacecolor=C["spec"],
                        markeredgecolor="white", markeredgewidth=0.5,
                        linestyle="none"))

    for val, _lab in ctx.specs:
        ax.axvline(val, color=C["spec"], lw=1.2, ls="-", zorder=2, alpha=0.45)

    ax.set_xlim(ctx.lo_lim, ctx.hi_lim)
    ax.set_yticks([])
    ax.tick_params(axis="x", labelbottom=False)
    ax.set_title(f"{LABELS['boxplot_title']}   outliers = {n_out}",
                 fontsize=11.0, color=C["ink"], loc="left", pad=5)
    ax.grid(axis="x", color=C["grid"], lw=0.7, ls="-", zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=9.0, colors=C["ink"], length=3)
    return PlotResult("outlier_boxplot", {"n_outliers": n_out})


@register("empirical_cdf", needs=("y",),
          tags=("distribution", "jmp", "minitab", "phase1"))
def empirical_cdf(ax, ctx) -> PlotResult:
    sv = ctx.sv
    n = sv.size
    y = np.arange(1, n + 1, dtype=float) / n
    ax.step(sv, y, where="post", color=C["pts"], lw=1.8, zorder=3,
            label=LABELS["empirical"])

    if ctx.stats.sd and ctx.stats.sd > 0:
        xs = np.linspace(ctx.lo_lim, ctx.hi_lim, 350)
        nd = NormalDist(mu=ctx.stats.mean, sigma=ctx.stats.sd)
        ax.plot(xs, [nd.cdf(float(x)) for x in xs], color=C["curve"],
                lw=1.6, zorder=4, label=LABELS["normal_fit"])

    for val, _lab in ctx.specs:
        ax.axvline(val, color=C["spec"], lw=1.2, ls="-", zorder=2, alpha=0.45)

    ax.set_xlim(ctx.lo_lim, ctx.hi_lim)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel(LABELS["qq_y"], fontsize=10.0, color=C["ink"])
    ax.set_ylabel(LABELS["cdf_y"], fontsize=10.0, color=C["ink"])
    ax.set_title(LABELS["cdf_title"], fontsize=11.0, color=C["ink"],
                 loc="left", pad=5)
    ax.grid(color=C["grid"], lw=0.7, ls="-", zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=9.0, colors=C["ink"], length=3)
    ax.legend(fontsize=8.6, frameon=False, loc="lower right")
    return PlotResult("empirical_cdf")
