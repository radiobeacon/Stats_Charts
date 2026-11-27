"""Report layout engine: a Report is data, not drawing code."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from ..core.config import BASE_DPI
from ..core.theme import setup_fonts
from ..data.table import DataTable, Dataset, SpecLimits
from ..plots.registry import PlotContext, get_plot
from ..stats.descriptives import Stats
from ..stats.distributions import normal_scores


@dataclass(frozen=True)
class Cell:
    plot: str
    pos: tuple
    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class GridSpecDef:
    rows: int = 2
    cols: int = 2
    width_ratios: tuple = (2.62, 1.0)
    height_ratios: tuple = (1.0, 1.0)
    left: float = 0.058
    right: float = 0.985
    top: float = 0.845
    bottom: float = 0.072
    wspace: float = 0.075
    hspace: float = 0.32


@dataclass(frozen=True)
class Report:
    id: str
    grid: GridSpecDef
    cells: list[Cell]
    decorations: tuple[Callable, ...] = ()
    # Optional plots keyed by switch name. Phase 1 will attach boxplot/cdf/...
    # here; keeping the field now means no layout change later.
    toggles: dict = field(default_factory=dict)


def _ensure_table(ds: Dataset, v: np.ndarray, lsl, usl) -> DataTable:
    if ds.table is not None:
        t = ds.table
        t.spec = SpecLimits(lsl=lsl, usl=usl)
        return t
    col = ds.column or "Ball_Value"
    return DataTable(path=ds.path, header=[col], rows=[],
                     numeric={col: v}, text={}, roles={"y": col},
                     spec=SpecLimits(lsl=lsl, usl=usl), unit=ds.unit)


def build_context(ds: Dataset, stats: Stats, size=(1920, 1080),
                  bins: int | None = None,
                  title: str | None = None) -> PlotContext:
    """Precompute everything the registered plots share."""
    v = np.asarray(ds.values, dtype=float)
    n = v.size
    span = stats.max - stats.min
    pad = span * 0.04 if span > 0 else max(abs(stats.mean) * 0.02, 0.1)

    specs = [(val, lab) for val, lab in ((stats.lsl, "LSL"), (stats.usl, "USL"))
             if val is not None and not math.isnan(val)]

    # Match JMP: extend the axis to include spec limits, but truncate when the
    # axis would span more than 4x the data range (bars get too thin).
    lo_data, hi_data = stats.min - pad, stats.max + pad
    lo_all, hi_all = lo_data, hi_data
    for sval, _lab in specs:
        lo_all = min(lo_all, sval - pad * 0.6)
        hi_all = max(hi_all, sval + pad * 0.6)
    if specs and span > 0 and (hi_all - lo_all) > 4.0 * span:
        sl = span * 0.6
        lo_lim, hi_lim = max(lo_all, lo_data - sl), min(hi_all, hi_data + sl)
    else:
        lo_lim, hi_lim = lo_all, hi_all
    spec_in = [(sv, sl) for sv, sl in specs if lo_lim <= sv <= hi_lim]
    spec_out = [(sv, sl) for sv, sl in specs if not (lo_lim <= sv <= hi_lim)]

    if bins is None:
        iqr = stats.q3 - stats.q1
        if iqr > 0:
            fd = 2.0 * iqr / n ** (1.0 / 3.0)
            bins = int(math.ceil(span / fd)) if fd > 0 else 10
        else:
            bins = 10
        bins = max(6, min(24, bins))

    q = normal_scores(n)
    sv = np.sort(v)
    return PlotContext(
        table=_ensure_table(ds, v, stats.lsl, stats.usl),
        stats=stats, values=v, q=q, sv=sv, pad=pad,
        lo_lim=lo_lim, hi_lim=hi_lim,
        spec_in=spec_in, spec_out=spec_out, specs=specs,
        bins=bins, size=size, title=title, dataset=ds,
    )


def render(report: Report, ctx: PlotContext, fig=None,
           size: tuple[int, int] | None = None,
           show_preview_dpi: float | None = None):
    """Assemble a figure from a Report. Passing ``fig`` reuses it (batch mode)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    setup_fonts()
    size = size or ctx.size
    w_px, h_px = size
    if fig is None:
        fig = plt.figure(figsize=(w_px / BASE_DPI, h_px / BASE_DPI), dpi=BASE_DPI)
    else:
        fig.clear()
        fig.set_size_inches(w_px / BASE_DPI, h_px / BASE_DPI)
        fig.set_dpi(BASE_DPI)
    fig.patch.set_facecolor("white")

    g = report.grid
    gs = GridSpec(g.rows, g.cols, figure=fig,
                  width_ratios=list(g.width_ratios),
                  height_ratios=list(g.height_ratios),
                  left=g.left, right=g.right, top=g.top, bottom=g.bottom,
                  wspace=g.wspace, hspace=g.hspace)

    for cell in report.cells:
        spec = get_plot(cell.plot)
        ax = fig.add_subplot(gs[cell.pos])
        local = ctx
        if cell.params:
            local = PlotContext(**{**ctx.__dict__, "extra": {**ctx.extra, **cell.params}})
        spec.fn(ax, local)

    for deco in report.decorations:
        deco(fig, ctx)

    if show_preview_dpi:
        fig.set_dpi(show_preview_dpi)
    return fig
