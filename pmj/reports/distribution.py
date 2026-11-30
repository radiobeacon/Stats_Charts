"""The JMP Distribution report definition and its backward-compatible entry."""
from __future__ import annotations

import math

from ..core.theme import LABELS, PALETTE as C
from ..plots import distribution as _plots  # noqa: F401  (registers plot ids)
from ..plots import extras as _extra_plots  # noqa: F401  (registers optional ids)
from .extras import resolve_extras
from .layout import Cell, GridSpecDef, Report, build_context, render


def draw_header(fig, ctx) -> None:
    """Figure-level title, subtitle and footer."""
    name = ctx.title or f"{ctx.name}   |   {LABELS['title_suffix']}"
    fig.text(0.058, 0.955, name, fontsize=15.5, fontweight="bold",
             color=C["ink"], ha="left", va="center")
    s = ctx.stats
    sub = (f"N = {s.n}    Mean = {s.mean:.4f}    Std Dev = {s.sd:.4f}"
           f"    Min = {s.min:.3f}    Max = {s.max:.3f}")
    if not math.isnan(s.cpk):
        sub += f"    Cpk = {s.cpk:.3f}"
    if ctx.unit:
        sub = f"{LABELS['unit_prefix']} {ctx.unit}    " + sub
    fig.text(0.058, 0.917, sub, fontsize=10.5, color=C["subtitle"],
             ha="left", va="center")
    fig.text(0.985, 0.02, LABELS["footer"], fontsize=8.2,
             color=C["footer"], ha="right", va="center")


DIST_REPORT = Report(
    id="jmp_distribution",
    grid=GridSpecDef(),
    cells=[
        Cell("histogram", (0, 0)),
        Cell("normal_quantile", (1, 0)),
        Cell("stats_panel", (slice(None), 1)),
    ],
    decorations=(draw_header,),
    # Phase 1 features, enabled by default through build_figure(). The classic
    # 2x2 cells stay untouched so `--no-extras` is still byte-identical.
    toggles={
        "boxplot": {"type": "plot", "plot": "outlier_boxplot"},
        "cdf": {"type": "plot", "plot": "empirical_cdf"},
        "probability": {"type": "plot", "plot": "probability_plot"},
        "ad_p": {"type": "rows", "rows": ("ad_p",)},
        "ppk": {"type": "rows", "rows": ("ppk",)},
        "tolerance": {"type": "rows", "rows": ("tolerance",)},
        "fit_all": {"type": "rows", "rows": ("prob_fit", "fit_compare")},
    },
)


def build_figure(ds, stats, size=(1920, 1080), bins: int | None = None,
                 title: str | None = None,
                 show_preview_dpi: float | None = None, fig=None,
                 extras=None):
    """Build the JMP-style report Figure. ``fig`` may be reused in batch mode.

    ``extras=None`` enables every Phase 1 feature (the shipped default).
    Pass ``""`` / ``"none"`` for the classic 3-plot layout.
    """
    ctx = build_context(ds, stats, size=size, bins=bins, title=title)
    return render(DIST_REPORT, ctx, fig=fig, size=size,
                  show_preview_dpi=show_preview_dpi,
                  enabled=resolve_extras(extras))
