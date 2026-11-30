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
           show_preview_dpi: float | None = None,
           enabled=()):
    """Assemble a figure from a Report. Passing ``fig`` reuses it (batch mode).

    ``enabled`` empty runs the classic 3-plot drawing code untouched. The
    public ``build_figure`` resolves the user-facing default to all four
    Phase 1 features; here we still guard the scipy dependency, so a build
    without scipy (e.g. the 40 MB classic exe) degrades to the classic
    report instead of crashing.
    """
    if enabled:
        from ..stats import inference as inf  # lazy: keeps import chain clean

        if not inf.scipy_available():
            import sys
            print("warning: scipy unavailable - falling back to the classic "
                  "3-plot report (install requirements.txt, or use the "
                  "shipped exe)", file=sys.stderr)
            enabled = ()
        else:
            return _render_with_extras(report, ctx, tuple(enabled), fig=fig,
                                       size=size,
                                       show_preview_dpi=show_preview_dpi)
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


def _extras_grid(n_plots: int):
    """Left plot area geometry for ``n_plots`` charts plus the stats column.

    Up to 4 charts stay in a single stacked column (the original extended
    layout). From 5 up they flow into two columns, otherwise each row gets too
    short to read; an odd count leaves the final chart spanning both columns,
    which suits the probability plot (it carries a residual strip).
    """
    ncol = 2 if n_plots >= 5 else 1
    nrow = int(math.ceil(n_plots / ncol))
    width_ratios = (1.31, 1.31, 1.0) if ncol == 2 else (2.62, 1.0)
    return nrow, ncol, width_ratios


def _extras_cells(plot_ids: list[str], ncol: int) -> list[Cell]:
    """Flow histogram + qq + extras into the grid, row-major.

    With two columns, an odd count lets the final chart span the full *plot*
    area (that is the probability plot, which carries a residual strip). The
    span must stop before the stats column, or the chart would be drawn under
    the statistics panel.
    """
    flow = ["histogram", "normal_quantile", *plot_ids]
    tail = len(flow) - 1 if (ncol == 2 and len(flow) % 2) else len(flow)
    cells = [Cell(pid, (i // ncol, i % ncol))
             for i, pid in enumerate(flow[:tail])]
    for i, pid in enumerate(flow[tail:]):
        row = tail // ncol + i
        span = slice(0, ncol) if ncol == 2 else 0
        cells.append(Cell(pid, (row, span)))
    return cells


def _render_with_extras(report: Report, ctx: PlotContext, enabled, fig=None,
                        size=None, show_preview_dpi=None):
    """Extended layout used only when optional Phase 1 features are enabled.

    Extra plots take new cells in the left plot area; the stats panel always
    spans every row in its own column and receives the appended statistic rows
    through ``ctx.extra``. The classic 2x2 layout is never touched here.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    from .extras import compute_extra_rows, resolve_toggles

    setup_fonts()
    plot_ids, row_features = resolve_toggles(report, enabled)
    extra_rows = compute_extra_rows(row_features, ctx)
    local = PlotContext(**{**ctx.__dict__,
                           "extra": {**ctx.extra,
                                     "extra_rows": tuple(extra_rows)}})

    nrow, ncol, width_ratios = _extras_grid(2 + len(plot_ids))
    height_ratios = (1.0,) * nrow
    g = GridSpecDef(rows=nrow, cols=ncol + 1,
                    width_ratios=width_ratios,
                    height_ratios=height_ratios,
                    top=0.865, bottom=0.075,
                    hspace=0.32 if nrow <= 2 else 0.30)
    cells = _extras_cells(list(plot_ids), ncol)
    cells.append(Cell("stats_panel", (slice(None), ncol)))

    size = size or local.size
    w_px, h_px = size
    if fig is None:
        fig = plt.figure(figsize=(w_px / BASE_DPI, h_px / BASE_DPI), dpi=BASE_DPI)
    else:
        fig.clear()
        fig.set_size_inches(w_px / BASE_DPI, h_px / BASE_DPI)
        fig.set_dpi(BASE_DPI)
    fig.patch.set_facecolor("white")

    gs = GridSpec(g.rows, g.cols, figure=fig,
                  width_ratios=list(g.width_ratios),
                  height_ratios=list(g.height_ratios),
                  left=g.left, right=g.right, top=g.top, bottom=g.bottom,
                  wspace=g.wspace, hspace=g.hspace)
    for cell in cells:
        spec = get_plot(cell.plot)
        ax = fig.add_subplot(gs[cell.pos])
        spec.fn(ax, local)

    for deco in report.decorations:
        deco(fig, local)

    if show_preview_dpi:
        fig.set_dpi(show_preview_dpi)
    return fig
