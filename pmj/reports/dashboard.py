"""Phase 2A one-page multi-unit capability dashboard.

Input is a list of :class:`~pmj.stats.aggregate.UnitRecord`; output is a single
PNG plus a ``dashboard_summary.csv``. This is a deliberately *separate* render
path from :mod:`pmj.reports.distribution`: that one is "one file -> one figure"
and its PNG baselines are frozen, while the dashboard aggregates every unit in
a directory onto one board. Nothing here is imported by the classic report.

All figure text comes from ``LABELS["dashboard"]`` (English, per project rule);
colours come from ``PALETTE`` so the Cpk grading bands stay consistent with the
verdicts in :mod:`pmj.stats.assessment`.
"""
from __future__ import annotations

import csv
import math
import os

import numpy as np

from ..core.config import BASE_DPI
from ..core.theme import LABELS as L
from ..core.theme import PALETTE as C
from ..core.theme import setup_fonts
from ..stats.aggregate import UnitRecord, grid, rank, summarize

D = L["dashboard"]

# Same bands as pmj.stats.assessment (1.0 / 1.33 / 1.67), so map colours and
# the per-unit verdict text can never disagree.
CPK_BANDS = ((1.0, "cpk_bad"), (1.33, "cpk_marginal"),
             (1.67, "cpk_good"), (math.inf, "cpk_excellent"))


def cpk_color(v: float | None) -> str:
    """Colour for one Cpk value using the report's own grading bands."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return C["vacancy"]
    for hi, key in CPK_BANDS:
        if v < hi:
            return C[key]
    return C["cpk_excellent"]


def _mix(c1: str, c2: str, t: float) -> str:
    """Blend two hex colours, t=0 -> c1, t=1 -> c2."""
    def rgb(h):
        return [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    p, q = rgb(c1), rgb(c2)
    r = [round(p[i] + (q[i] - p[i]) * t) for i in range(3)]
    return "#%02x%02x%02x" % tuple(r)


# --- shared panel chrome ------------------------------------------------------

def _panel(ax, title: str) -> None:
    """Left-aligned title, muted spines, small ticks (grid set by caller)."""
    ax.set_title(title, fontsize=10.5, color=C["ink"], loc="left", pad=5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=8.0, colors=C["ink"], length=3)
    ax.set_axisbelow(True)


def _draw_mosaic_base(ax, xs: list[int], ys: list[int]) -> None:
    """Common axis frame for the two mosaic panels (origin = lower-left)."""
    ax.set_xlim(-0.5, len(xs) - 0.5)
    ax.set_ylim(-0.5, len(ys) - 0.5)
    ax.set_xticks(range(len(xs)))
    ax.set_xticklabels(xs, fontsize=6.6)
    ax.set_yticks(range(len(ys)))
    ax.set_yticklabels(ys, fontsize=6.6)
    ax.set_xlabel(D["mosaic_x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(D["mosaic_y"], fontsize=9, color=C["ink"])
    ax.set_aspect("equal", adjustable="box")


# --- panels -------------------------------------------------------------------

def _panel_cpk_rank(ax, recs: list[UnitRecord], cap: int = 320) -> None:
    """Horizontal Cpk bars, worst first, with the grading thresholds."""
    rs = rank(recs, "cpk")[:cap]
    vals = np.array([r.cpk for r in rs], dtype=float)
    plotted = np.where(np.isnan(vals), 0.0, vals)   # nan -> zero-length bar
    y = np.arange(len(rs))[::-1]
    ax.barh(y, plotted, color=[cpk_color(v) for v in vals], height=0.92,
            edgecolor="none", zorder=2)
    ax.set_yticks([])
    ax.set_ylim(-0.8, len(rs) - 0.2)
    finite = vals[np.isfinite(vals)]
    lo = min(float(finite.min()), 0.0) if finite.size else 0.0
    hi = float(finite.max()) if finite.size else 2.0
    for t in (1.0, 1.33, 1.67):
        if lo <= t <= hi:
            ax.axvline(t, color=C["rule"], lw=0.9, ls="--", zorder=3)
    ax.axvline(0, color=C["spine"], lw=0.9, zorder=3)
    ax.set_xlim(lo - 0.05, hi + (hi - lo) * 0.18 + 0.05)
    ax.grid(axis="x", color=C["grid"], lw=0.6, zorder=0)
    ax.set_xlabel(D["cpk_rank_x"], fontsize=9, color=C["ink"])
    _panel(ax, D["cpk_rank_title"])
    # Name bars only as often as the panel height allows: with 316 units in a
    # ~3.6 in panel, labelling every row paints an unreadable smudge. The worst
    # units are named in full by the shortlist table, so here we thin the
    # labels to fit and let the bars + colours carry the rest.
    fig = ax.get_figure()
    h_in = ax.get_position().height * (fig.get_size_inches()[1] if fig else 9.0)
    slots = max(2, int(h_in * 72.0 / (6.8 * 1.5)))
    stride = max(1, math.ceil(len(rs) / slots))
    pad = (hi - lo) * 0.015 + 0.01
    for i in range(0, len(rs), stride):
        ax.text(plotted[i] + pad, y[i], rs[i].name, fontsize=6.8, color=C["ink"],
                va="center", ha="left")


def _panel_mosaic(ax, recs: list[UnitRecord]) -> None:
    """Unit Cpk at its physical mosaic position; vacancies drawn distinctly."""
    from matplotlib.patches import Rectangle
    m, xs, ys = grid(recs, "cpk")
    xi = {x: i for i, x in enumerate(xs)}
    yi = {y: i for i, y in enumerate(ys)}
    placed = {(r.mx, r.my): r for r in recs if r.mx is not None and r.my is not None}
    for y in ys:
        for x in xs:
            r = placed.get((x, y))
            face = cpk_color(r.cpk) if r is not None else C["vacancy"]
            ax.add_patch(Rectangle((xi[x] - 0.5, yi[y] - 0.5), 1.0, 1.0,
                                   facecolor=face, edgecolor="white",
                                   linewidth=0.6, zorder=2))
    _draw_mosaic_base(ax, xs, ys)
    # mark the single worst unit so it is locatable on the board
    placed = [r for r in recs if r.mx is not None and r.my is not None]
    worst = min(placed, key=lambda r: np.nan_to_num(r.cpk, nan=9e9), default=None)
    if worst is not None:
        ax.plot(xi[worst.mx], yi[worst.my], marker="x", ms=9, mew=2.0,
                color=C["ink"], zorder=6)
    _panel(ax, D["mosaic_title"])


def _panel_oos(ax, recs: list[UnitRecord]) -> None:
    """Out-of-spec counts over the mosaic, shaded red by severity."""
    from matplotlib.patches import Rectangle
    _panel(ax, D["oos_title"])
    if not any(r.stats.lsl is not None or r.stats.usl is not None for r in recs):
        ax.axis("off")
        ax.text(0.0, 0.5, D["no_spec"], fontsize=8.5, color=C["subtitle"],
                transform=ax.transAxes, va="center")
        return
    m, xs, ys = grid(recs, "oos")
    xi = {x: i for i, x in enumerate(xs)}
    yi = {y: i for i, y in enumerate(ys)}
    maxo = int(np.nanmax(m)) if np.isfinite(np.nanmax(m)) else 0
    placed = {(r.mx, r.my): r for r in recs if r.mx is not None and r.my is not None}
    for y in ys:
        for x in xs:
            r = placed.get((x, y))
            if r is None:
                face = C["vacancy"]           # vacancy: distinct grey
            elif r.oos_count > 0 and maxo > 0:
                face = _mix("#ffffff", C["cpk_bad"], 0.25 + 0.75 * r.oos_count / maxo)
            else:
                face = C["oos_clean"]         # in spec: light blue
            ax.add_patch(Rectangle((xi[x] - 0.5, yi[y] - 0.5), 1.0, 1.0,
                                   facecolor=face, edgecolor="white", lw=0.6,
                                   zorder=2))
    _draw_mosaic_base(ax, xs, ys)
    ax.set_title(f"{D['oos_title']}  (max {maxo})", fontsize=10.5,
                 color=C["ink"], loc="left", pad=5)


def _panel_cpk_hist(ax, recs: list[UnitRecord]) -> None:
    """Histogram of unit Cpk with the grading thresholds marked."""
    cpks = np.array([r.cpk for r in recs], dtype=float)
    cpks = cpks[~np.isnan(cpks)]
    _panel(ax, D["hist_title"])
    if cpks.size == 0:
        ax.axis("off")
        return
    lo, hi = float(cpks.min()), float(cpks.max())
    edges = np.linspace(lo, hi, 18) if hi > lo else np.array([lo - 0.5, hi + 0.5])
    ax.hist(cpks, bins=edges, color=C["accent"], edgecolor="white",
            linewidth=0.6, zorder=2)
    for t, key in ((1.0, "cpk_bad"), (1.33, "cpk_marginal"), (1.67, "cpk_good")):
        if edges[0] <= t <= edges[-1]:
            ax.axvline(t, color=C[key], lw=1.4, ls="--", zorder=4)
    ax.grid(axis="y", color=C["grid"], lw=0.6, zorder=0)
    ax.set_xlabel(D["hist_x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(D["hist_y"], fontsize=9, color=C["ink"])


def _panel_mean_interval(ax, recs: list[UnitRecord]) -> None:
    """Unit mean +/- 1 sd with units sorted by mean: shows drift and spread."""
    rs = sorted(recs, key=lambda r: r.mean)
    idx = np.arange(len(rs))
    means = np.array([r.mean for r in rs])
    sds = np.array([r.sd for r in rs])
    ax.vlines(idx, means - sds, means + sds, color=C["accent"], lw=1.1,
              alpha=0.75, zorder=2)
    ax.plot(idx, means, ".", ms=3.0, color=C["accent"], zorder=3, linestyle="none")
    lsl = next((r.stats.lsl for r in rs if r.stats.lsl is not None), None)
    usl = next((r.stats.usl for r in rs if r.stats.usl is not None), None)
    for lim in (lsl, usl):
        if lim is not None:
            ax.axhline(lim, color=C["spec"], lw=1.2, zorder=4)
    ax.grid(axis="y", color=C["grid"], lw=0.6, zorder=0)
    ax.set_xlabel(D["mean_x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(D["mean_y"], fontsize=9, color=C["ink"])
    ax.set_xticks([])
    _panel(ax, D["mean_title"])


def _panel_table(ax, recs: list[UnitRecord], top_n: int = 12) -> None:
    """Text table of the worst units - the actionable shortlist."""
    ax.axis("off")
    _panel(ax, D["top_title"].format(n=top_n))
    rs = rank(recs, "cpk")[:top_n]
    has_spec = any(r.stats.lsl is not None or r.stats.usl is not None for r in rs)
    cols = [D["col_rank"], D["col_unit"], D["col_cpk"], D["col_mean"],
            D["col_sd"], D["col_oos"]]
    rows = []
    for i, r in enumerate(rs, 1):
        rows.append([str(i), r.name,
                     "n/a" if math.isnan(r.cpk) else f"{r.cpk:.3f}",
                     f"{r.mean:.3f}", f"{r.sd:.4f}",
                     str(r.oos_count) if has_spec else "n/a"])
    tbl = ax.table(cellText=rows, colLabels=cols, loc="upper left",
                   cellLoc="center", colWidths=[0.06, 0.24, 0.14, 0.16, 0.16, 0.11])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.6)
    tbl.scale(1.0, 1.22)
    for (row, col), cell in tbl.get_celld().items():
        cell.set_edgecolor(C["grid"])
        if row == 0:
            cell.set_facecolor(C["panel_bg"])
            cell.set_text_props(weight="bold", color=C["ink"])
        elif col == 2:  # Cpk column coloured by grade
            cell.set_text_props(color=cpk_color(rs[row - 1].cpk))
    if not has_spec:
        ax.text(0.0, -0.04, D["no_spec"], fontsize=7, color=C["subtitle"],
                transform=ax.transAxes)


# --- figure assembly ----------------------------------------------------------

def _spec_caption(recs: list[UnitRecord]) -> str:
    lsl = next((r.stats.lsl for r in recs if r.stats.lsl is not None), None)
    usl = next((r.stats.usl for r in recs if r.stats.usl is not None), None)
    if lsl is not None and usl is not None:
        return f"   LSL {lsl:g}   USL {usl:g}"
    if lsl is not None:
        return f"   LSL {lsl:g}"
    if usl is not None:
        return f"   USL {usl:g}"
    return ""


def build_dashboard(recs: list[UnitRecord], size=(1920, 1080),
                    title: str | None = None, top_n: int = 12, fig=None):
    """Render the whole board onto a figure and return it."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    setup_fonts()
    w_px, h_px = size
    if fig is None:
        fig = plt.figure(figsize=(w_px / BASE_DPI, h_px / BASE_DPI), dpi=BASE_DPI)
    else:
        fig.clear()
        fig.set_size_inches(w_px / BASE_DPI, h_px / BASE_DPI)
        fig.set_dpi(BASE_DPI)
    fig.patch.set_facecolor("white")

    s = summarize(recs)
    fig.text(0.012, 0.975, title or D["title"], fontsize=15, weight="bold",
             color=C["ink"], ha="left", va="top")
    kpi = (f"{D['units']}: {s['units']}    {D['obs']}: {s['obs']}    "
           f"{D['grand_mean']}: {s['mean']:.3f}    {D['mean_sd']}: {s['sd_mean']:.4f}    "
           f"{D['cpk_range']}: {s['cpk_min']:.3f}~{s['cpk_max']:.3f}    "
           f"{D['cpk_median']}: {s['cpk_median']:.3f}    "
           f"{D['oos_units']}: {s['units_oos']}    {D['oos_obs']}: {s['obs_oos']}"
           f"{_spec_caption(recs)}")
    fig.text(0.012, 0.941, kpi, fontsize=8.6, color=C["subtitle"], ha="left", va="top")

    gs = GridSpec(2, 3, figure=fig,
                  width_ratios=(1.15, 1.25, 1.15), height_ratios=(1.05, 1.0),
                  left=0.05, right=0.975, top=0.885, bottom=0.075,
                  wspace=0.16, hspace=0.34)
    _panel_cpk_rank(fig.add_subplot(gs[0, 0]), recs)
    _panel_mosaic(fig.add_subplot(gs[0, 1]), recs)
    _panel_mean_interval(fig.add_subplot(gs[0, 2]), recs)
    _panel_cpk_hist(fig.add_subplot(gs[1, 0]), recs)
    _panel_oos(fig.add_subplot(gs[1, 1]), recs)
    _panel_table(fig.add_subplot(gs[1, 2]), recs, top_n=top_n)

    fig.text(0.975, 0.014, D["footer"], fontsize=7.4, color=C["footer"],
             ha="right", va="bottom")
    return fig


# --- CSV ----------------------------------------------------------------------

SUMMARY_COLS = ["UNIT", "MX", "MY", "N", "Mean", "StdDev", "Min", "Max",
                "LSL", "USL", "Cp", "Cpk", "OOS_Low", "OOS_High", "OOS_Pct"]


def write_dashboard_summary(outdir: str, recs: list[UnitRecord]) -> str:
    """One row per unit (worst Cpk first), UTF-8 BOM for Excel."""
    os.makedirs(outdir, exist_ok=True)
    sp = os.path.join(outdir, "dashboard_summary.csv")
    with open(sp, "w", newline="", encoding="utf-8-sig") as fh:
        wr = csv.writer(fh)
        wr.writerow(SUMMARY_COLS)
        for r in rank(recs, "cpk"):
            st = r.stats
            wr.writerow([
                r.name, "" if r.mx is None else r.mx, "" if r.my is None else r.my,
                r.n, f"{st.mean:.6f}", f"{st.sd:.6f}", f"{st.min:.6f}",
                f"{st.max:.6f}",
                "" if st.lsl is None else st.lsl,
                "" if st.usl is None else st.usl,
                "" if math.isnan(st.cp) else f"{st.cp:.4f}",
                "" if math.isnan(st.cpk) else f"{st.cpk:.4f}",
                r.oos_low, r.oos_high, f"{r.oos_pct:.4f}"])
    return sp


def generate_dashboard(recs: list[UnitRecord], outdir: str,
                       size=(1920, 1080), title: str | None = None,
                       top_n: int = 12) -> dict:
    """Render the dashboard PNG and write the CSV. Returns paths + summary."""
    from ..output import save_figure
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, "dashboard.png")
    fig = build_dashboard(recs, size=size, title=title, top_n=top_n)
    save_figure(fig, png, size=size)
    import matplotlib.pyplot as plt
    plt.close(fig)
    csv_path = write_dashboard_summary(outdir, recs)
    return {"png": png, "csv": csv_path, "summary": summarize(recs)}
