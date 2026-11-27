#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
JMP-Style Distribution Report  (Histogram + Normal Quantile Plot)
=================================================================
兼容入口 / Compatibility entry point.

The implementation now lives in the ``pmj`` package (Phase 0 refactor):

    pmj/core       configuration, theme, all fixed English figure text
    pmj/data       DataTable (columns, roles, X/Y coords, spec limits) + CSV reader
    pmj/stats      t distribution, descriptive stats, quantiles, assessment
    pmj/plots      plot registry + registered plots
    pmj/reports    layout engine, row builders, report definitions
    pmj/output     PNG export, summary.csv, processing pipeline
    pmj/gui.py     Chinese desktop GUI
    pmj/cli.py     command line entry

Every name exported by the original single-file script is re-exported below,
so existing imports, CLI arguments, GUI behaviour and output pixels are
unchanged. PyInstaller still builds a single-file exe from this script.

用法
----
GUI:      python jmp_dist.py
单个:     python jmp_dist.py -i X1_Y1.csv -o out.png --lsl 40 --usl 65
整目录:   python jmp_dist.py -i ./units_csv -o ./out --batch --lsl 40 --usl 65
尺寸:     --size 1/4K | 4K | 1280x720 | 1920x1080 ...

依赖: numpy, matplotlib（可选 tkinter 用于 GUI）
"""
from __future__ import annotations

import sys

from pmj import (BASE_DPI, CONFIG_NAME, DIST_REPORT, LABELS, PALETTE, PLOTS,
                 QUANTILE_PCTS, SIZE_PRESETS, SUMMARY_COLS, Cell, DataTable,
                 Dataset, GridSpecDef, PlotContext, PlotResult, PlotSpec,
                 Report, SpecLimits, Stats, available_plots,
                 build_assessment, build_context, build_figure,
                 build_report_lines, compute_quantiles, compute_stats,
                 config_path, error_log_path, find_csvs, get_plot, load_config,
                 load_dataset, load_table, normal_scores, parse_size,
                 pick_value_column, process_one, read_csv_table, register,
                 render, save_config, save_figure, setup_fonts, t_cdf, t_ppf,
                 write_summary)
from pmj.cli import _fatal_dialog, main, run
from pmj.core.theme import _setup_fonts
from pmj.data.reader import (VALUE_ALIASES, _is_number, _sniff_dialect)
from pmj.gui import _enable_high_dpi, run_gui
from pmj.stats.distributions import _betacf, _betainc

# Legacy aliases kept for callers that imported private/older names.
_CPI = PALETTE
_config_path = config_path

__all__ = [
    "SIZE_PRESETS", "parse_size", "BASE_DPI", "VALUE_ALIASES", "Dataset",
    "_sniff_dialect", "read_csv_table", "_is_number", "pick_value_column",
    "load_dataset", "find_csvs", "_betacf", "_betainc", "t_cdf", "t_ppf",
    "Stats", "normal_scores", "compute_stats", "QUANTILE_PCTS",
    "compute_quantiles", "_setup_fonts", "_CPI", "build_figure",
    "save_figure", "process_one", "_enable_high_dpi", "CONFIG_NAME",
    "SUMMARY_COLS", "_config_path", "load_config", "save_config",
    "write_summary", "run_gui", "main", "_fatal_dialog",
    "DataTable", "SpecLimits", "load_table", "LABELS", "PALETTE", "PLOTS",
    "PlotContext", "PlotResult", "PlotSpec", "register", "get_plot",
    "available_plots", "Cell", "GridSpecDef", "Report", "build_context",
    "render", "DIST_REPORT", "build_report_lines", "build_assessment",
]


if __name__ == "__main__":
    sys.exit(run())
