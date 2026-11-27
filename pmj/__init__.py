"""PMJ - JMP / Minitab style statistical reporting toolkit."""
from __future__ import annotations

__version__ = "0.2.0"  # Phase 0: architecture refactor, feature-identical.

from .core.config import (BASE_DPI, CONFIG_NAME, SIZE_PRESETS, app_dir,
                          config_path, error_log_path, load_config,
                          parse_size, save_config)
from .core.theme import LABELS, PALETTE, _setup_fonts, setup_fonts
from .data.reader import (find_csvs, load_dataset, load_table,
                          pick_value_column, read_csv_table)
from .data.table import DataTable, Dataset, SpecLimits
from .plots.registry import (PLOTS, PlotContext, PlotResult, PlotSpec,
                             available_plots, get_plot, register)
from .reports.distribution import DIST_REPORT, build_figure
from .reports.layout import Cell, GridSpecDef, Report, build_context, render
from .reports.rows import build_report_lines
from .output import SUMMARY_COLS, process_one, save_figure, write_summary
from .stats.assessment import build_assessment
from .stats.descriptives import (QUANTILE_PCTS, Stats, compute_quantiles,
                                 compute_stats)
from .stats.distributions import normal_scores, t_cdf, t_ppf

__all__ = [
    "__version__", "SIZE_PRESETS", "BASE_DPI", "CONFIG_NAME", "parse_size",
    "app_dir", "config_path", "error_log_path", "load_config", "save_config",
    "LABELS", "PALETTE", "setup_fonts", "_setup_fonts",
    "DataTable", "Dataset", "SpecLimits", "load_table", "load_dataset",
    "read_csv_table", "pick_value_column", "find_csvs",
    "Stats", "compute_stats", "compute_quantiles", "QUANTILE_PCTS",
    "normal_scores", "t_cdf", "t_ppf", "build_assessment",
    "PLOTS", "PlotContext", "PlotResult", "PlotSpec", "register", "get_plot",
    "available_plots", "build_report_lines",
    "Cell", "GridSpecDef", "Report", "build_context", "render",
    "DIST_REPORT", "build_figure", "save_figure", "write_summary",
    "SUMMARY_COLS", "process_one",
]
