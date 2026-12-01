"""Phase 2B one-page SPC screen for a single unit: I-MR + CUSUM + EWMA.

A deliberately *separate* render path (like :mod:`pmj.reports.dashboard`):
the frozen single-unit PNG baselines never import this module, so adding
control charts cannot regress them.

The numbers come entirely from :mod:`pmj.stats.spc` (zero-dependency); this
file only paints. Nelson violations are marked on the I chart in red and
listed under the page title. All figure text lives in ``LABELS["spc"]``
(English, per project rule).
"""
from __future__ import annotations

import os

import numpy as np

from ..core.config import BASE_DPI
from ..core.theme import LABELS as L
from ..core.theme import PALETTE as C
from ..core.theme import setup_fonts
from ..stats.spc import (NELSON_DESCRIPTIONS, cusum, ewma,
                         individuals_moving_range, nelson_points,
                         nelson_rules)

S = L["spc"]


def _chrome(ax, title: str) -> None:
    """Same panel style as the dashboard: left title, muted spines."""
    ax.set_title(title, fontsize=10.5, color=C["ink"], loc="left", pad=5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(C["spine"])
    ax.spines["bottom"].set_color(C["spine"])
    ax.tick_params(labelsize=8.0, colors=C["ink"], length=3)
    ax.set_axisbelow(True)
    ax.grid(color=C["grid"], lw=0.6, zorder=0)


def _hline(ax, y: float, label: str, color: str, ls: str,
           unit_fmt: bool = True) -> None:
    ax.axhline(y, color=color, lw=1.1, ls=ls, zorder=4)
    ax.text(1.002, y, label, transform=ax.get_yaxis_transform(),
            fontsize=7.2, color=color, va="center", ha="left")


def _panel_i(ax, imr: dict, marks) -> None:
    v = imr["values"]
    x = np.arange(v.size)
    ax.plot(x, v, "-", color=C["accent"], lw=1.0, zorder=2)
    ax.plot(x, v, ".", ms=3.4, color=C["accent"], zorder=3, linestyle="none")
    _hline(ax, imr["i_ucl"], S["ucl"], C["spec"], "--")
    _hline(ax, imr["center"], S["cl"], C["spc_center"], "-")
    _hline(ax, imr["i_lcl"], S["lcl"], C["spec"], "--")
    if marks:
        bad = [i for i in marks if i < v.size]
        ax.plot(x[bad], v[bad], "o", ms=7.5, mfc="none", mew=1.6,
                color=C["spc_violation"], zorder=5, linestyle="none")
    ax.set_xlim(-0.6, v.size - 0.4)
    ax.set_xlabel(S["x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(S["i_y"], fontsize=9, color=C["ink"])
    _chrome(ax, f"{S['i_title']}   {S['sigma_within']}"
                  f"{imr['sigma_within']:.4f}")


def _panel_mr(ax, imr: dict) -> None:
    mr = imr["moving_range"]
    x = np.arange(1, mr.size + 1)
    ax.plot(x, mr, "-", color=C["accent"], lw=1.0, zorder=2)
    ax.plot(x, mr, ".", ms=3.2, color=C["accent"], zorder=3, linestyle="none")
    _hline(ax, imr["mr_ucl"], S["ucl"], C["spec"], "--")
    _hline(ax, imr["mr_bar"], S["cl"], C["spc_center"], "-")
    viol = np.where(mr > imr["mr_ucl"] + 1e-12)[0]
    if viol.size:
        ax.plot(x[viol], mr[viol], "o", ms=7.0, mfc="none", mew=1.5,
                color=C["spc_violation"], zorder=5, linestyle="none")
    ax.set_xlim(-0.6, mr.size + 0.4)
    ax.set_ylim(bottom=-0.02 * max(mr.max(), imr["mr_ucl"]))
    ax.set_xlabel(S["x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(S["mr_y"], fontsize=9, color=C["ink"])
    _chrome(ax, S["mr_title"])


def _panel_cusum(ax, cu: dict) -> None:
    x = np.arange(cu["s_high"].size)
    ax.plot(x, cu["s_high"], "-", color=C["cusum_hi"], lw=1.2, zorder=2)
    ax.plot(x, -cu["s_low"], "-", color=C["cusum_lo"], lw=1.2, zorder=2)
    ax.axhline(0, color=C["spine"], lw=0.9, zorder=3)
    ax.axhline(cu["h"], color=C["spec"], lw=1.1, ls="--", zorder=4)
    ax.axhline(-cu["h"], color=C["spec"], lw=1.1, ls="--", zorder=4)
    if cu["alarms"]:
        a = np.asarray(cu["alarms"])
        hi = a[cu["s_high"][a] > cu["h"]]
        lo = a[cu["s_low"][a] > cu["h"]]
        if hi.size:
            ax.plot(x[hi], cu["s_high"][hi], "o", ms=6.0, mfc="none",
                    mew=1.5, color=C["spc_violation"], zorder=5,
                    linestyle="none")
        if lo.size:
            ax.plot(x[lo], -cu["s_low"][lo], "o", ms=6.0, mfc="none",
                    mew=1.5, color=C["spc_violation"], zorder=5,
                    linestyle="none")
    ax.text(1.002, cu["h"], S["decision"], transform=ax.get_yaxis_transform(),
            fontsize=7.2, color=C["spec"], va="center", ha="left")
    ax.plot([], [], color=C["cusum_hi"], lw=1.2, label=S["cusum_hi"])
    ax.plot([], [], color=C["cusum_lo"], lw=1.2, label=S["cusum_lo"])
    # reserve a band below the data so the legend never sits on the traces
    lo_lim = min(float(cu["s_high"].min()), 0.0)
    hi_lim = max(float(cu["s_high"].max()), cu["h"])
    span = max(hi_lim - lo_lim, 1e-9)
    ax.set_ylim(lo_lim - span * 0.42, hi_lim + span * 0.06)
    ax.legend(loc="lower left", fontsize=7.0, frameon=False, ncol=2,
              handlelength=1.6, columnspacing=1.2, labelcolor=C["ink"])
    ax.set_xlim(-0.6, x.size - 0.4)
    ax.set_xlabel(S["x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(S["cusum_y"], fontsize=9, color=C["ink"])
    _chrome(ax, S["cusum_title"])


def _panel_ewma(ax, ew: dict) -> None:
    x = np.arange(ew["z"].size)
    ax.plot(x, ew["ucl"], "--", color=C["spec"], lw=1.1, zorder=4)
    ax.plot(x, ew["lcl"], "--", color=C["spec"], lw=1.1, zorder=4)
    ax.axhline(ew["target"], color=C["spc_center"], lw=1.0, zorder=3)
    ax.plot(x, ew["z"], "-", color=C["accent"], lw=1.4, zorder=2)
    if ew["alarms"]:
        a = np.asarray(ew["alarms"])
        ax.plot(x[a], ew["z"][a], "o", ms=6.5, mfc="none", mew=1.5,
                color=C["spc_violation"], zorder=5, linestyle="none")
    ax.set_xlim(-0.6, x.size - 0.4)
    ax.set_xlabel(S["x"], fontsize=9, color=C["ink"])
    ax.set_ylabel(S["ewma_y"], fontsize=9, color=C["ink"])
    _chrome(ax, S["ewma_title"])


def build_spc(values, name: str = "", size=(1920, 1080),
              target: float | None = None, fig=None):
    """Render the SPC page (I-MR on top, CUSUM + EWMA below) and return
    ``(fig, info)`` with the Nelson-rule summary."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    setup_fonts()
    imr = individuals_moving_range(values)
    rules = nelson_rules(imr["values"], imr["center"], imr["sigma_within"])
    pts = nelson_points(rules, imr["n"])
    cu = cusum(imr["values"], target=target, sigma=imr["sigma_within"])
    ew = ewma(imr["values"], target=target, sigma=imr["sigma_within"])

    w_px, h_px = size
    if fig is None:
        fig = plt.figure(figsize=(w_px / BASE_DPI, h_px / BASE_DPI),
                         dpi=BASE_DPI)
    else:
        fig.clear()
        fig.set_size_inches(w_px / BASE_DPI, h_px / BASE_DPI)
        fig.set_dpi(BASE_DPI)
    fig.patch.set_facecolor("white")

    fig.text(0.012, 0.978, S["title"].format(name=name or S["i_y"]),
             fontsize=15, weight="bold", color=C["ink"], ha="left", va="top")
    if pts["points"]:
        hit_rules = sorted({r for v in pts["by_point"].values() for r in v})
        viol = (f"{S['violations']}{len(pts['points'])} points"
                f"{S['rules_hit']}"
                + ",".join(NELSON_DESCRIPTIONS[r][0] for r in hit_rules))
    else:
        viol = S["violations"] + S["none"]
    fig.text(0.012, 0.947, viol, fontsize=8.8,
             color=C["spc_violation"] if pts["points"] else C["subtitle"],
             ha="left", va="top")

    gs = GridSpec(3, 2, figure=fig,
                  left=0.055, right=0.925, top=0.882, bottom=0.065,
                  hspace=0.52, wspace=0.18)
    ax_i = fig.add_subplot(gs[0, :])
    ax_mr = fig.add_subplot(gs[1, :])
    ax_cu = fig.add_subplot(gs[2, 0])
    ax_ew = fig.add_subplot(gs[2, 1])
    _panel_i(ax_i, imr, pts["points"])
    _panel_mr(ax_mr, imr)
    _panel_cusum(ax_cu, cu)
    _panel_ewma(ax_ew, ew)

    fig.text(0.975, 0.014, S["footer"], fontsize=7.4, color=C["footer"],
             ha="right", va="bottom")

    info = {
        "sigma_within": imr["sigma_within"],
        "center": imr["center"],
        "n": imr["n"],
        "violation_points": pts["points"],
        "rules_hit": sorted({r for v in pts["by_point"].values() for r in v}),
        "cusum_alarms": cu["alarms"],
        "ewma_alarms": ew["alarms"],
    }
    return fig, info


def generate_spc(values, outdir: str, name: str = "",
                 size=(1920, 1080), target: float | None = None) -> dict:
    """Render the SPC PNG into ``outdir``. Returns ``{"png", ...info}``."""
    from ..output import save_figure
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, f"{name or 'unit'}_spc.png")
    fig, info = build_spc(values, name=name, size=size, target=target)
    save_figure(fig, png, size=size)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return {"png": png, **info}
