"""Distribution plots registered for the JMP-style report.

All three functions are literal moves of the original ``build_figure`` body;
the only change is that shared values arrive through ``PlotContext`` instead
of being computed inline. Draw order is preserved so the exported PNG is
unchanged.
"""
from __future__ import annotations

from statistics import NormalDist

import numpy as np

from ..core.theme import LABELS, PALETTE as C
from ..reports.rows import build_report_lines
from .registry import PlotResult, register


@register("histogram", needs=("y",), tags=("distribution", "jmp", "minitab"))
def histogram(ax, ctx) -> PlotResult:
    from matplotlib.ticker import MaxNLocator

    v, stats = ctx.values, ctx.stats
    n = v.size
    span = stats.max - stats.min
    bins = ctx.bins
    lo_lim, hi_lim = ctx.lo_lim, ctx.hi_lim

    counts, edges, _patches = ax.hist(
        v, bins=bins, color=C["hist"], edgecolor=C["hist_edge"],
        linewidth=0.8, zorder=2, alpha=0.95)

    # Normal density scaled to counts.
    if stats.sd and stats.sd > 0:
        bw = edges[1] - edges[0]
        xs = np.linspace(stats.mean - 4.3 * stats.sd,
                         stats.mean + 4.3 * stats.sd, 400)
        nd = NormalDist(mu=stats.mean, sigma=stats.sd)
        ys = np.array([nd.pdf(float(x)) for x in xs]) * n * bw
        ax.plot(xs, ys, color=C["curve"], lw=1.9, zorder=5,
                label=LABELS["normal_curve"])

    ymax = max(counts.max(), 1)
    ax.set_ylim(0, ymax * 1.18)

    for val, col, lab in ((stats.mean, C["mean"], f"Mean {stats.mean:.3f}"),
                          (stats.median, C["median"], f"Median {stats.median:.3f}")):
        ax.axvline(val, color=col, lw=1.5, ls="--", zorder=6, label=lab)

    for val, lab in ctx.spec_in:
        ax.axvline(val, color=C["spec"], lw=2.0, ls="-", zorder=6,
                   label=f"{lab} {val:g}")

    ax.set_xlim(lo_lim, hi_lim)
    ax.set_ylabel(LABELS["hist_y"], fontsize=10.5, color=C["ink"])
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    ax.set_title(LABELS["hist_title"], fontsize=11.5, color=C["ink"],
                 loc="left", pad=5)
    ax.grid(axis="y", color=C["grid"], lw=0.7, ls="-", zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=9.5, colors=C["ink"], length=3)

    # Legend sits on the title row, above the axes, to avoid covering bars.
    # In the two-column extras layout a cell is only ~32% of the figure width,
    # so that single-row legend reaches the title and any legend above the
    # axes collides with it anyway; instead the legend moves *inside* the
    # upper headroom. The criterion is the cell's share of the figure (scale
    # invariant), so every classic size keeps the original calls exactly and
    # the classic PNGs stay byte-identical.
    wide = ax.get_position().width >= 0.45
    if wide:
        ax.legend(fontsize=8.4, frameon=False, ncol=5, loc="lower right",
                  bbox_to_anchor=(1.0, 1.005), handlelength=1.6,
                  columnspacing=1.05, handletextpad=0.5, borderaxespad=0.0)
    else:
        ax.set_ylim(0, ymax * 1.52)
        ax.legend(fontsize=7.6, ncol=3, loc="upper center",
                  handlelength=1.35, columnspacing=0.85, handletextpad=0.4,
                  borderaxespad=0.3, labelspacing=0.35,
                  facecolor="white", edgecolor="none", framealpha=0.88)

    # Spec limits outside the visible range get an arrow at the frame edge.
    for val, lab in ctx.spec_out:
        right = val > hi_lim
        x = 1.0 if right else 0.0
        yh = 0.5
        ax.annotate(
            "", xy=(x, yh), xycoords="axes fraction",
            xytext=(x + (0.035 if right else -0.035), yh),
            textcoords="axes fraction",
            arrowprops=dict(arrowstyle="-|>,head_width=0.28,head_length=0.55",
                            color=C["spec"], lw=1.7, shrinkA=1, shrinkB=1))
        ax.text(x + (0.045 if right else -0.045), yh,
                f"{lab}\n{val:g}", transform=ax.transAxes,
                color=C["spec"], fontsize=8.4, fontweight="bold",
                ha="left" if right else "right", va="center",
                linespacing=1.25, clip_on=False, zorder=8)
    return PlotResult("histogram", {"bins": bins})


@register("normal_quantile", needs=("y",), tags=("distribution", "jmp", "minitab"))
def normal_quantile(ax, ctx) -> PlotResult:
    stats, q, sv = ctx.stats, ctx.q, ctx.sv
    pad = ctx.pad
    ax.plot(q, sv, "o", ms=3.4, mfc=C["pts"], mec="white", mew=0.4,
            alpha=0.95, zorder=3)

    # Spec limits as horizontal reference lines (only when in range).
    for sval, slab in ctx.specs:
        if stats.min - pad <= sval <= stats.max + pad:
            ax.axhline(sval, color=C["spec"], lw=1.5, ls="-", zorder=2,
                       alpha=0.85)
            ax.text(-3.15, sval, f" {slab} {sval:g}", color=C["spec"],
                    fontsize=8.2, va="bottom", ha="left")

    if ctx.stats.n > 2:
        coef = np.polyfit(q, sv, 1)
        xq = np.linspace(min(q.min(), -3.2), max(q.max(), 3.2), 100)
        ax.plot(xq, np.polyval(coef, xq), color=C["fit"], lw=1.6, zorder=4,
                label=f"{LABELS['fit_prefix']}{coef[1]:.3f} "
                      f"{'+' if coef[0] >= 0 else '-'} "
                      f"{abs(coef[0]):.3f}\u00b7z   "
                      f"{LABELS['fit_r2']}{stats.r2_normal:.4f}")
        ax.legend(fontsize=8.4, frameon=False, loc="upper left",
                  handlelength=1.8, borderaxespad=0.25)

    ax.set_xlim(min(q.min(), -3.2) - 0.1, max(q.max(), 3.2) + 0.1)
    ax.set_ylim(stats.min - pad, stats.max + pad)
    ax.set_xlabel(LABELS["qq_x"], fontsize=10.5, color=C["ink"])
    ax.set_ylabel(LABELS["qq_y"], fontsize=10.5, color=C["ink"])
    ax.set_title(LABELS["qq_title"], fontsize=11.5, color=C["ink"],
                 loc="left", pad=5)
    ax.grid(color=C["grid"], lw=0.7, ls="-", zorder=0)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=9.5, colors=C["ink"], length=3)
    ax.set_xticks([-3, -2, -1, 0, 1, 2, 3])
    return PlotResult("normal_quantile")


@register("stats_panel", needs=("y",), tags=("distribution", "table", "jmp"))
def stats_panel(ax, ctx) -> PlotResult:
    """Quantiles + Summary Statistics + Assessment in one off-axis panel.

    Optional Phase 1 rows append an ``Extended Statistics`` block, which pushes
    the panel to ~45 lines. The classic blocks keep their original 9.3/10.2 pt
    (so ``--no-extras`` is byte-identical); only rows *below* that header are
    drawn smaller, which restores readable line spacing without reflowing.
    """
    ax.axis("off")
    lines = build_report_lines(ctx.values, ctx.stats, ctx.q, ctx.sv,
                               ctx.extra.get("extra_rows", ()))
    total = len(lines)
    top, bottom = 0.985, 0.012
    step = (top - bottom) / max(total, 1)
    extended = LABELS["extended"]
    in_ext = False
    for i, (kind, k, val) in enumerate(lines):
        y = top - step * (i + 0.5)
        if kind == "H":
            in_ext = k == extended
            ax.text(0.0, y, k, transform=ax.transAxes,
                    fontsize=9.7 if in_ext else 10.2,
                    fontweight="bold", color=C["ink"], va="center")
            ax.plot([0.0, 1.0], [y - step * 0.52] * 2,
                    transform=ax.transAxes, color=C["rule"], lw=0.8,
                    clip_on=False)
        else:
            fs = 8.4 if in_ext else 9.3
            ax.text(0.03, y, k, transform=ax.transAxes, fontsize=fs,
                    color=C["row_label"], va="center")
            ax.text(0.995, y, val, transform=ax.transAxes, fontsize=fs,
                    color=C["ink"], va="center", ha="right")
    return PlotResult("stats_panel", {"rows": total})
