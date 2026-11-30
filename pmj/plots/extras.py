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
from ..stats.descriptives import pctile
from .registry import PlotResult, register


def _horizontal_boxplot(ax, v, **kw):
    """Horizontal boxplot drawn from Type 6 (weibull) quartiles.

    ``ax.boxplot`` computes quartiles with numpy "linear" (Type 7) internally and
    exposes no ``method`` kwarg, so we precompute the five-number summary under
    the project-wide JMP convention and hand it to ``ax.bxp``. Whiskers reach
    the most extreme points inside the 1.5 x IQR fences; points beyond are
    fliers.
    """
    q1, med, q3 = pctile(v, [25.0, 50.0, 75.0])
    iqr = q3 - q1
    lo_fence, hi_fence = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    inliers = v[(v >= lo_fence) & (v <= hi_fence)]
    stats = dict(
        med=float(med), q1=float(q1), q3=float(q3),
        whislo=float(inliers.min()) if inliers.size else float(q1),
        whishi=float(inliers.max()) if inliers.size else float(q3),
        fliers=np.asarray(v[(v < lo_fence) | (v > hi_fence)], dtype=float),
    )
    try:
        return ax.bxp([stats], orientation="horizontal", **kw)
    except TypeError:  # matplotlib < 3.x without ``orientation``
        return ax.bxp([stats], vert=False, **kw)


@register("outlier_boxplot", needs=("y",),
          tags=("distribution", "jmp", "minitab", "phase1"))
def outlier_boxplot(ax, ctx) -> PlotResult:
    v = ctx.values
    q1, q3 = pctile(v, [25.0, 75.0])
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


def _style_axes(ax, ctx, title, xlabel=None, ylabel=None, labelsize=9.0):
    ax.set_title(title, fontsize=10.6, color=C["ink"], loc="left", pad=4)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=9.6, color=C["ink"])
    else:
        ax.tick_params(axis="x", labelbottom=False)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9.6, color=C["ink"])
    ax.grid(color=C["grid"], lw=0.7, ls="-", zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=labelsize, colors=C["ink"], length=3)


@register("probability_plot", needs=("y",),
          tags=("distribution", "jmp", "minitab", "phase1"))
def probability_plot(ax, ctx) -> PlotResult:
    """JMP-style probability plot of the AICc-best distribution + residuals.

    Main axes: data vs a **standard normal score** position axis whose ticks
    are labelled with percentiles - that is what turns the fitted quantile
    function into a straight line, as in JMP / Minitab. A 95% confidence band
    surrounds the fit and spec limits are horizontal reference lines. Lower
    sub-axes: standardized residuals with a zero reference and +/-2 sentinels.

    scipy is imported lazily through ``inference`` so importing this module
    keeps the classic report's dependency-free import chain intact.
    """
    from matplotlib.ticker import FixedLocator

    from ..stats import inference as inf  # lazy on purpose

    data = inf.probability_plot_data(ctx.values)
    best = data["best"]

    if not best:
        # Degenerate sample (constant): no fit, so show why instead of axes.
        _style_axes(ax, ctx, LABELS["prob_title"], ylabel=LABELS["qq_y"])
        ax.text(0.5, 0.5, data.get("reason") or LABELS["prob_undetermined"],
                transform=ax.transAxes, ha="center", va="center",
                fontsize=9.5, color=C["subtitle"])
        ax.set_xlim(-3, 3)
        # ctx limits are padded, so they stay valid even for a constant sample.
        ax.set_ylim(ctx.lo_lim, ctx.hi_lim)
        return PlotResult("probability_plot", {"best": None})

    zg, zplot = np.asarray(data["x"]), np.asarray(data["x_data"])
    ax.fill_between(zg, data["lo"], data["hi"], color=C["pts"],
                    alpha=0.15, lw=0, zorder=1,
                    label=LABELS["prob_band"])
    ax.plot(zg, data["y"], color=C["fit"], lw=1.6, zorder=3,
            label=data["best_label"] or LABELS["prob_undetermined"])
    ax.plot(zplot, data["sorted"], "o",
            ms=3.0, mfc=C["pts"], mec="white", mew=0.35, alpha=0.95,
            zorder=4, label=LABELS["prob_data"])

    # Data on y, normal scores on x; residuals share the x axis below.
    ylo = min(float(np.min(data["lo"])), float(data["sorted"].min()))
    yhi = max(float(np.max(data["hi"])), float(data["sorted"].max()))
    yspan = yhi - ylo if yhi > ylo else max(abs(yhi) * 0.02, 0.1)
    xlo, xhi = min(zg.min(), zplot.min()), max(zg.max(), zplot.max())
    xspan = xhi - xlo if xhi > xlo else 1.0
    ax.set_xlim(xlo - xspan * 0.03, xhi + xspan * 0.03)
    ax.set_ylim(ylo - yspan * 0.05, yhi + yspan * 0.05)

    # Percentile-labelled ticks at normal-score positions (probability scale).
    tick_z = np.asarray(data["tick_z"], dtype=float)
    ax.xaxis.set_major_locator(FixedLocator(tick_z))
    ax.set_xticklabels([f"{p:g}%" for p in data["tick_p"]])

    # The percentile scale is read once, from the residual strip below, so the
    # main axes drop their own x labels to keep the shared gap clean.
    _style_axes(ax, ctx, LABELS["prob_title"], ylabel=LABELS["qq_y"])

    # Spec limits as horizontal references (only those inside the data range).
    for val, lab in ctx.specs:
        if ylo <= val <= yhi:
            ax.axhline(val, color=C["spec"], lw=1.4, ls="-", zorder=2,
                       alpha=0.7)
            ax.text(ax.get_xlim()[0] + xspan * 0.015, val, f"{lab} {val:g}",
                    color=C["spec"], fontsize=8.2, va="bottom", ha="left",
                    zorder=8)
    ax.legend(fontsize=8.0, frameon=False, loc="lower right",
              handlelength=1.6, borderaxespad=0.25)

    resid = np.asarray(data["resid"], dtype=float)
    sd = ctx.stats.sd
    rstd = resid / sd if sd and sd > 0 else resid
    rmax = float(np.max(np.abs(rstd))) if rstd.size else 1.0
    rhi = max(rmax * 1.2, 2.6)

    # Residual strip lives inside the same grid cell: make_axes_locatable
    # shrinks the parent axes instead of overflowing into the next row.
    from mpl_toolkits.axes_grid1 import make_axes_locatable

    ax_r = make_axes_locatable(ax).append_axes("bottom", size="34%", pad=0.35,
                                               sharex=ax)
    ax_r.axhline(0.0, color=C["ink"], lw=1.2, zorder=3)
    for sgn in (-2.0, 2.0):
        ax_r.axhline(sgn, color=C["spec"], lw=0.9, ls="--", zorder=2,
                     alpha=0.75)
    ax_r.vlines(data["resid_x"], 0.0, rstd, color=C["pts"],
                lw=0.8, alpha=0.85, zorder=4)
    ax_r.plot(data["resid_x"], rstd, "o", ms=2.4, mfc=C["pts"],
              mec="none", zorder=5)
    ax_r.set_ylim(-rhi, rhi)
    _style_axes(ax_r, ctx, LABELS["prob_resid_title"],
                xlabel=LABELS["prob_x"], ylabel=LABELS["prob_resid_y"],
                labelsize=8.4)
    return PlotResult("probability_plot", {"best": best, "aicc": (
        data["info"] or {}).get("aicc")})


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
