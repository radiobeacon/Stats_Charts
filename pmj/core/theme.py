"""Visual theme: palette, fonts and every fixed English string on the figure.

All figure text lives here so that a future locale switch or wording change
touches exactly one file. Nothing here affects the GUI, which stays Chinese.
"""
from __future__ import annotations

_FONTS_READY = False

PALETTE = {
    "ink": "#1a1a1a",
    "grid": "#d9dde3",
    "hist": "#8fa8c8",
    "hist_edge": "#5b7392",
    "curve": "#c0392b",
    "mean": "#c0392b",
    "median": "#1f7a4d",
    "spec": "#d81b1b",
    "pts": "#2c5f96",
    "fit": "#c0392b",
    "panel_bg": "#f6f7f9",
    "spine": "#9aa3ad",
    "rule": "#b9c0c9",
    "row_label": "#3c4450",
    "subtitle": "#55606d",
    "footer": "#98a1ab",
    # Phase 2 dashboard: capability grading + mosaic vacancies. Thresholds are
    # the conventional Cpk bands already used by LABELS["cpk"] (1.0 / 1.33 /
    # 1.67), so the map colours and the text verdicts can never disagree.
    "cpk_bad": "#c0392b",
    "cpk_marginal": "#e08a1e",
    "cpk_good": "#2e8b57",
    "cpk_excellent": "#1f6f43",
    # A vacant mosaic position must never look like an in-spec unit, so the
    # two get clearly different greys in both mosaic panels.
    "vacancy": "#c9ced4",
    "oos_clean": "#eaf0f6",
    "accent": "#2c5f96",
    # Phase 2B SPC charts: violation markers and CUSUM/EWMA traces.
    "spc_violation": "#d81b1b",
    "spc_center": "#1f7a4d",
    "cusum_hi": "#2c5f96",
    "cusum_lo": "#e08a1e",
}

LABELS = {
    # axes and titles
    "hist_title": "Histogram",
    "qq_title": "Normal Quantile Plot",
    "hist_y": "Count",
    "qq_x": "Normal Quantile",
    "qq_y": "Ball_Value",
    "normal_curve": "Normal",
    "fit_prefix": "Fit: ",
    "fit_r2": "R\u00b2=",
    "title_suffix": "Ball_Value",
    "footer": "JMP-style Distribution Report",
    "nan": "NaN",
    "unit_prefix": "UNIT",
    # table headers
    "quantiles": "Quantiles",
    "summary": "Summary Statistics",
    "assessment": "Assessment",
    "minimum": "minimum",
    "maximum": "maximum",
    # summary statistic row labels
    "rows": {
        "N": "N",
        "Mean": "Mean",
        "StdDev": "Std Dev",
        "StdErr": "Std Err Mean",
        "CI": "95% CI (mean)",
        "Variance": "Variance",
        "CV": "CV %",
        "Skewness": "Skewness",
        "Kurtosis": "Kurtosis",
        "Minimum": "Minimum",
        "Maximum": "Maximum",
        "LSL": "LSL",
        "USL": "USL",
        "Cp": "Cp",
        "Cpk": "Cpk",
    },
    # Phase 1 optional rows / plots (all figure text stays English)
    "extended": "Extended Statistics",
    "rows_ext": {
        "AD_A2": "Anderson-Darling A²",
        "AD_p": "AD p-value (table)",
        "Pp": "Pp (overall)",
        "Ppk": "Ppk (overall)",
        "Prob_Mean": "Probability Plot Mean",
        "Prob_Sd": "Probability Plot Std Dev",
        "Prob_CI": "95% CI for Std Dev",
        "BestFit": "Best Fit (AICc)",
        "M2LogLike": "-2LogLike",
        "AICc": "AICc",
        "Weibull": "Weibull α / β",
        # Tolerance intervals. "Exact" is the claim we can back up: the
        # factor is the root of the Odeh-Owen integral equation, validated
        # against published exact tables and Monte Carlo (see scipy_ref).
        # It replaced the Howe/Wald-Wolfowitz closed form on 2026-12-01 -
        # Howe is *not* conservative (it undershoots at our operating point).
        "Tol_Normal": "95%/99% Tol Int (Normal, Exact)",
        "Tol_k": "  Exact tolerance factor k",
        "Tol_NP": "95%/99% Tol Int (Non-parametric)",
    },
    "fit_names": {
        "normal": "Normal",
        "lognormal": "LogNormal",
        "weibull_2p": "Weibull",
        "gamma_2p": "Gamma",
        "exponential_1p": "Exponential",
    },
    "boxplot_title": "Outlier Box Plot (1.5 IQR)",
    "cdf_title": "Empirical CDF",
    "cdf_y": "Cumulative Probability",
    "empirical": "Empirical",
    "normal_fit": "Normal Fit",
    # probability plot (JMP/Minitab-style: data vs percentile-position axis,
    # best fit, 95% band, standardized residual strip below)
    "prob_title": "Probability Plot",
    "prob_x": "Percentile",
    "prob_resid_title": "Residuals",
    "prob_resid_y": "Std Residual",
    "prob_band": "95% Confidence Band",
    "prob_data": "Data",
    "prob_undetermined": "undetermined",
    # assessment row labels
    "verdict": {
        "Cpk": "Cpk Rating",
        "Normality": "Normality (R\u00b2)",
        "Skewness": "Skewness",
        "Kurtosis": "Kurtosis",
        "QQTail": "QQ Tail",
    },
    # assessment verdict values
    "cpk": {
        "poor": "Poor (<1.0)",
        "marginal": "Marginal (1.0~1.33)",
        "good": "Good (1.33~1.67)",
        "excellent": "Excellent (>=1.67)",
    },
    "normality": {
        "very_close": "Very close to normal",
        "approx": "Approximately normal",
        "slight": "Slight deviation",
        "moderate": "Moderate deviation",
        "significant": "Significant deviation",
    },
    "skew": {
        "near": "Near symmetric",
        "mod_right": "Moderately right-skewed",
        "mod_left": "Moderately left-skewed",
        "strong_right": "Strongly right-skewed",
        "strong_left": "Strongly left-skewed",
    },
    "kurt": {
        "heavy": "Heavy tails",
        "normal": "Normal tails",
        "light": "Light tails",
    },
    "qq": {
        "follow": "Tails follow fit",
        "left": "Left tail {d} fit",
        "right": "Right tail {d} fit",
        "both_below": "Both tails below fit",
        "both_above": "Both tails above fit",
        "sshape": "Tails deviate (S-shape)",
        "below": "below",
        "above": "above",
    },
    # Phase 2 multi-unit dashboard (all figure text stays English)
    "dashboard": {
        "title": "Multi-Unit Capability Dashboard",
        "footer": "JMP-style Multi-Unit Dashboard",
        "cpk_rank_title": "Units ranked by Cpk (worst first)",
        "cpk_rank_x": "Cpk",
        "mosaic_title": "Unit Cpk mosaic (physical X-Y layout)",
        "mosaic_x": "Mosaic X position",
        "mosaic_y": "Mosaic Y position",
        "hist_title": "Cpk distribution across units",
        "hist_x": "Unit Cpk",
        "hist_y": "Units",
        "mean_title": "Unit mean +/- 1 Std Dev (sorted)",
        "mean_x": "Units (sorted by mean)",
        "mean_y": "Ball_Value",
        "oos_title": "Units out of spec",
        "top_title": "Worst {n} units",
        "col_rank": "#",
        "col_unit": "Unit",
        "col_cpk": "Cpk",
        "col_mean": "Mean",
        "col_sd": "StdDev",
        "col_oos": "OOS",
        "vacant": "vacant",
        "units": "Units",
        "obs": "Observations",
        "grand_mean": "Grand mean",
        "mean_sd": "Mean Std Dev",
        "cpk_range": "Cpk range",
        "cpk_median": "Cpk median",
        "oos_units": "Units OOS",
        "oos_obs": "Obs OOS",
        "no_spec": "No spec limits - Cp/Cpk and out-of-spec are unavailable",
    },
    # Phase 2B SPC control charts (all figure text stays English)
    "spc": {
        "title": "Control Charts - {name}",
        "footer": "JMP-style SPC Control Charts",
        "i_title": "Individuals Chart",
        "i_y": "Ball_Value",
        "mr_title": "Moving Range Chart",
        "mr_y": "Moving Range",
        "cusum_title": "CUSUM Chart (k=0.5 sigma, h=4 sigma)",
        "cusum_y": "Cumulative Sum (sigma units)",
        "ewma_title": "EWMA Chart (lambda=0.2, L=2.7)",
        "ewma_y": "EWMA Statistic",
        "x": "Observation",
        "ucl": "UCL",
        "lcl": "LCL",
        "cl": "CL",
        "sigma_within": "Sigma (within) = ",
        "violations": "Nelson violations: ",
        "none": "none - process in control",
        "rules_hit": "rules ",
        "target": "Target",
        "decision": "Decision limit +/-h",
        "limits": "Control limits",
        "cusum_hi": "Upper CUSUM (+)",
        "cusum_lo": "Lower CUSUM (-)",
    },
}


def setup_fonts() -> None:
    """Configure matplotlib's CJK-capable sans-serif stack (idempotent)."""
    global _FONTS_READY
    if _FONTS_READY:
        return
    import matplotlib
    from matplotlib import font_manager

    preferred = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
                 "Source Han Sans SC", "PingFang SC", "Arial Unicode MS", "DejaVu Sans"]
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = [f for f in preferred if f in available]
    matplotlib.rcParams["font.sans-serif"] = chosen + ["DejaVu Sans"]
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["path.simplify"] = True
    _FONTS_READY = True


# Compatibility alias used by older callers.
_setup_fonts = setup_fonts
