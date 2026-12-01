"""Build the golden comparison dataset (authority: scipy 1.18.x).

Run from anywhere:

    python tests/golden/generate_golden.py              # first build
    python tests/golden/generate_golden.py --check     # verify reproducibility
    python tests/golden/generate_golden.py --force     # regenerate / overwrite

The script writes:

    tests/golden/cases/<id>.csv        reproducible inputs (+ real snapshots)
    tests/golden/expected/<id>.json    authoritative values
    tests/golden/manifest.json         provenance, tolerances, field authority

Every expected value is computed from the CSV *as read back by pmj's own
reader*, so the ingestion layer is part of the comparison too. The numeric
values themselves come from ``pmj.stats.scipy_ref`` (independent scipy
derivations), never from ``compute_stats`` -- that would be self-validation.

scipy is a development dependency only; the shipped exe stays dependency-free.
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pmj.data.reader import load_table  # noqa: E402
from pmj.stats import scipy_ref as ref  # noqa: E402
from pmj.stats.assessment import build_assessment  # noqa: E402
from pmj.stats.descriptives import compute_stats  # noqa: E402
from pmj.stats.distributions import normal_scores  # noqa: E402

CASES_DIR = HERE / "cases"
EXPECTED_DIR = HERE / "expected"
MANIFEST = HERE / "manifest.json"
# Real JMP Pro 16 column-level values, produced by
# tests/jmp_ref/build_jmp_reference.py from headless per-case JSL runs.
JMP_REF = HERE.parent / "jmp_ref" / "jmp_reference.json"
_JMP_DOC = {"loaded": False, "cases": {}}
SAMPLE_DIR = Path("C:/Users/radio/Downloads/JSCK/STRIP-MOSAIC/units_csv")
SEED = 20261127
DEFAULT_SPEC = (40.0, 65.0)


# --------------------------------------------------------------------------
# Case catalogue
# --------------------------------------------------------------------------
CASES: list[dict] = [
    dict(id="normal_n156", category="normal", n=156, maker="normal",
         seed=20261134,
         description="Clean normal baseline (skew~0, Shapiro p~0.98), N=156.",
         tags=["baseline", "spec"]),
    dict(id="normal_small_n8", category="small_sample", n=8, maker="normal",
         description="Small sample N=8: t CI and skew/kurt corrections matter.",
         tags=["small_sample", "spec"]),
    dict(id="normal_tiny_n3", category="edge", n=3, maker="fixed3",
         description="N=3: sample-corrected G1/G2 are not defined the same way.",
         spec=None, tags=["edge", "tiny"]),
    dict(id="right_skewed", category="skewed", n=120, maker="lognormal",
         description="Right-skewed lognormal; positive G1, QQ bends upward.",
         tags=["skew", "spec"]),
    dict(id="left_skewed", category="skewed", n=120, maker="mirrored_lognormal",
         description="Mirror of the lognormal: left-skewed, negative G1.",
         tags=["skew", "spec"]),
    dict(id="heavy_tails", category="tails", n=120, maker="student_t3",
         description="Student-t(3) scaled to sd=2.5: heavy tails, outliers.",
         tags=["kurtosis", "spec"]),
    dict(id="light_tails", category="tails", n=120, maker="uniform",
         description="Uniform 45..55: light tails, strongly negative G2.",
         tags=["kurtosis", "spec"]),
    dict(id="bimodal", category="shape", n=120, maker="bimodal",
         description="Two separated normals: QQ S-shape, not normal.",
         tags=["shape", "spec"]),
    dict(id="with_outliers", category="outliers", n=120, maker="with_outliers",
         description="Normal plus 3 extreme balls; QQ tail verdict must catch them.",
         tags=["outlier", "spec"]),
    dict(id="constant", category="edge", n=60, maker="constant",
         description="All values identical: sd=0, undefined Cp/Cpk/G1/G2.",
         tags=["edge", "degenerate"]),
    dict(id="near_constant", category="edge", n=60, maker="near_constant",
         description="50 + 1e-6 noise: FD binning and float stability boundary.",
         tags=["edge", "degenerate"]),
    dict(id="shifted_mean", category="capability", n=156, maker="shifted",
         description="Mean 58 with LSL/USL 40/65: low Cpk but normal shape.",
         tags=["capability", "spec"]),
    dict(id="spec_outside_axis", category="capability", n=156, maker="normal",
         description="LSL/USL 10/20 far outside data range: off-scale spec arrows.",
         spec=(10.0, 20.0), tags=["capability", "spec_offscale"]),
    dict(id="single_spec_usl", category="capability", n=100, maker="normal",
         description="Only USL given: one-sided Cpk, Cp undefined.",
         spec=(None, 65.0), tags=["capability", "one_sided"]),
    dict(id="no_spec", category="capability", n=100, maker="normal",
         description="No spec limits: capability rows omitted from the report.",
         spec=None, tags=["capability", "no_spec"]),
    dict(id="format_edge", category="ingestion", n=60, maker="normal",
         writer="format_edge",
         description="BOM + semicolon + blanks + whitespace numbers; 2 Y cells empty.",
         tags=["ingestion", "edge"]),
    dict(id="no_header", category="ingestion", n=60, maker="normal",
         writer="no_header",
         description="Single numeric column, no header row (auto Col1 fallback).",
         tags=["ingestion", "edge"]),
    dict(id="real_X1_Y1", category="real_snapshot", n=156,
         source="real-snapshot", real_file="X1_Y1.csv",
         description="Real strip unit snapshot (byte-identical copy).",
         tags=["real", "spec"]),
    dict(id="real_X8_Y6", category="real_snapshot", n=156,
         source="real-snapshot", real_file="X8_Y6.csv",
         description="Real low-Cpk unit (Cpk~0.58); shape still near normal.",
         tags=["real", "capability", "spec"]),
    dict(id="real_X10_Y1", category="real_snapshot", n=156,
         source="real-snapshot", real_file="X10_Y1.csv",
         description="Real unit used as the Phase 0 regression reference.",
         tags=["real", "spec"]),
]


# --------------------------------------------------------------------------
# Data makers (each case gets its own seeded generator)
# --------------------------------------------------------------------------
def _normal(rng, n):
    return rng.normal(50.0, 2.5, n)


MAKERS = {
    "normal": _normal,
    "fixed3": lambda rng, n: np.array([48.5, 50.1, 51.4]),
    "lognormal": lambda rng, n: 40.0 + rng.lognormal(math.log(10.0), 0.25, n),
    "mirrored_lognormal": lambda rng, n: 60.0 - rng.lognormal(math.log(10.0), 0.25, n),
    "student_t3": lambda rng, n: 50.0 + 2.5 / math.sqrt(3.0) * rng.standard_t(3.0, n),
    "uniform": lambda rng, n: rng.uniform(45.0, 55.0, n),
    "bimodal": lambda rng, n: np.where(
        rng.random(n) < 0.5, rng.normal(46.0, 1.5, n), rng.normal(54.0, 1.5, n)),
    "with_outliers": lambda rng, n: np.concatenate(
        [rng.normal(50.0, 2.5, n - 3), np.array([20.0, 78.0, 80.0])]),
    "constant": lambda rng, n: np.full(n, 50.0),
    "near_constant": lambda rng, n: 50.0 + 1e-6 * rng.standard_normal(n),
    "shifted": lambda rng, n: rng.normal(58.0, 2.5, n),
}


# --------------------------------------------------------------------------
# CSV writers
# --------------------------------------------------------------------------
def _write_standard(path: Path, values: np.ndarray, case_id: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["X", "Y", "UNIT #", "Ball ID", "Ball_Value"])
        for i, x in enumerate(values):
            w.writerow([i // 16 + 1, i % 16 + 1, case_id, f"A{i + 1}",
                        f"{float(x):.10f}"])


def _write_format_edge(path: Path, values: np.ndarray, case_id: str) -> None:
    """BOM, semicolon dialect, header, blank rows, empty cells, padded numbers."""
    lines = ["Ball_Value;X;Y;Note"]
    for i, x in enumerate(values):
        val = f"{float(x):.10f}"
        if i in (3, 17):
            val = ""                       # Y column empty -> row dropped
        elif i in (7, 29):
            val = f"  {val}  "            # whitespace around the number
        note = "" if i in (11, 31, 44) else f"A{i + 1}"
        lines.append(f"{val};{i // 16 + 1};{i % 16 + 1};{note}")
        if i == 22:
            lines.append("")               # blank line
    path.write_bytes(("\ufeff" + "\n".join(lines) + "\n").encode("utf-8"))


def _write_no_header(path: Path, values: np.ndarray, case_id: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        for x in values:
            fh.write(f"{float(x):.10f}\n")


WRITERS = {"standard": _write_standard, "format_edge": _write_format_edge,
           "no_header": _write_no_header}


# --------------------------------------------------------------------------
# JSON helpers
# --------------------------------------------------------------------------
def _clean(obj):
    """Strict-JSON safe: NaN/Inf -> null, numpy scalars -> Python scalars."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _clean(obj.tolist())
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return f if math.isfinite(f) else None
    return obj


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spec_of(case: dict) -> tuple:
    spec = case.get("spec", DEFAULT_SPEC)
    return (None, None) if spec is None else tuple(spec)


# --------------------------------------------------------------------------
# Expected record
# --------------------------------------------------------------------------
def implementation_snapshot(v: np.ndarray, lsl, usl) -> dict:
    """Regression guard for the phase-0 implementation (NOT authoritative)."""
    st = compute_stats(v, lsl, usl)
    q = normal_scores(v.size)
    sv = np.sort(v)
    rows = [list(r) for r in build_assessment(st, q, sv)]
    stats = {
        "n": st.n, "mean": st.mean, "sd": st.sd, "se": st.se, "var": st.var,
        "min": st.min, "q1": st.q1, "median": st.median, "q3": st.q3,
        "max": st.max, "skew": st.skew, "kurt": st.kurt,
        "ci_lo": st.ci_lo, "ci_hi": st.ci_hi, "cv": st.cv,
        "cp": st.cp, "cpk": st.cpk, "r2_normal": st.r2_normal,
    }
    return {
        "authority": ("IMPLEMENTATION_SNAPSHOT - values produced by the "
                      "current pmj implementation; a regression guard, NOT "
                      "a scipy-authoritative reference"),
        "verdict_rows": rows,
        "stats": stats,
    }


def jmp_reference(case_id: str):
    """Real JMP 16 column-level values for one case, or None if unavailable.

    ``{"descriptives": {...}, "quantiles": {...}, "unverified": [...]}`` -- the
    two value blocks mirror the shape of the scipy blocks above so
    verify_golden.py can compare them with the same recursive walker.
    """
    if not _JMP_DOC["loaded"]:
        _JMP_DOC["loaded"] = True
        if JMP_REF.is_file():
            _JMP_DOC["cases"] = json.loads(
                JMP_REF.read_text(encoding="utf-8"))["cases"]
    return copy.deepcopy(_JMP_DOC["cases"].get(case_id))


def build_record(case: dict) -> dict:
    path = CASES_DIR / f"{case['id']}.csv"
    table = load_table(str(path))
    v = np.asarray(table.values, dtype=float)
    lsl, usl = _spec_of(case)
    rec = ref.compute_all(v, lsl, usl, seed=SEED)
    jmp = jmp_reference(case["id"])
    if jmp is not None:
        rec["jmp_reference"] = jmp
    rec.update({
        "case_id": case["id"],
        "category": case["category"],
        "description": case["description"],
        "source": case.get("source", "synthetic"),
        "tags": list(case.get("tags", [])),
        "csv_file": f"cases/{case['id']}.csv",
        "csv_sha256": _sha256(path),
        "implementation_snapshot": implementation_snapshot(v, lsl, usl),
    })
    return rec


# --------------------------------------------------------------------------
# Manifest
# --------------------------------------------------------------------------
KNOWN_TRAPS = [
    "Quantile interpolation: JMP weighted average vs Minitab vs numpy linear; "
    "extreme percentiles may take min/max.",
    "G1 / G2 sample correction factors (existing core corrects only for n>=4 / n>=5); "
    "small-n convention decided 2026-11-27, see manifest.decisions.",
    "Anderson-Darling small-sample correction and analytic p-value (Stephens 1974).",
    "Weibull parameterisation: JMP alpha(scale)/beta(shape) vs scipy c/loc/scale.",
    "Three sigma estimators: c4 unbiased, within (MR/d2), overall (ddof=1) - "
    "the Cpk vs Ppk dividing line.",
    "Control chart constants d2, c4, A2, D3, D4 and the 8 Nelson/WECO rules.",
    "Box-Cox lambda search and the lambda -> 0 limit; Johnson family selection.",
    "Tukey 1.5xIQR whiskers and 3xIQR extreme outliers.",
    "Tolerance intervals are a two-parameter (confidence x coverage) problem, "
    "not a prediction interval.",
]

# Decisions that were explicitly closed rather than left as open questions.
# Keeping them in the manifest makes the acceptance of a difference auditable
# instead of looking like an unexplained "known failure".
DECISIONS = [
    {
        "id": "quantile_type6",
        "decided": "2026-11-30",
        "question": "分位数用哪种插值口径？numpy 默认 Type 7 与 JMP 不一致。",
        "decision": ("全项目切到 Type 6 (Weibull) —— pmj/stats/descriptives."
                     "Q_METHOD = 'weibull'，pctile() 是唯一入口，"
                     "compute_stats 的 Q1/Q3、compute_quantiles 的十一个报表"
                     "百分位、FD 分箱、箱线图围栏全部继承。"),
        "evidence": ("真实 JMP Pro 16.1.0 无头批处理逐点取数（tests/jmp_ref）："
                     "normal_n156 的 11 个报表百分位（含 0%/100% 边界）与 "
                     "numpy method='weibull' 全部吻合到 ~1e-14；"
                     "20 个 case 的 220 个分位数值全部吻合。"),
        "impact": [
            "黄金 expected 与 default / classic 两套 PNG 基线因此合法重刷。",
            "3 个 case（near_constant / no_spec / real_X8_Y6）的 FD 分箱数 -1。",
            "箱线图中位数与 Tukey 围栏随 Q1/Q3 同步变化。",
        ],
        "rationale": [
            "JMP 与 Minitab 都用 Type 6（绘图位置 k/(n+1)），本项目对齐目标就是"
            "这两个软件，跟随其口径而不是跟随 numpy 默认值。",
            "此前 Type 7 从未与任何外部软件对照过，属自洽快照而非权威。",
        ],
        "verification": ("expected/<id>.json['jmp_reference']['quantiles'] "
                         "保存真实 JMP 值，verify_golden.py 逐点比对。"),
    },
    {
        "id": "g1_g2_small_n",
        "decided": "2026-11-27",
        "question": "n<5 时偏度/峰度采用哪种口径？",
        "decision": ("保持现有 pmj/stats/descriptives.compute_stats 的口径，"
                     "不修改统计核心、不改变任何已验收输出。"),
        "convention": {
            "n>=5": "sample-corrected G1/G2 (与 scipy bias=False、JMP 一致)",
            "n==4": "skew 用校正 G1；kurt 用原始 g2 (scipy 对 n<=4 的峰度为 NaN)",
            "n==3": "skew / kurt 均用原始 g1 / g2",
            "n<=2": "NaN",
        },
        "rationale": [
            "316 个真实单元 n=156 均不受影响；tests/baseline_summary.csv 与 "
            "316 张 PNG 的 sha256 是已验收的回归基线，改口径会破坏 Phase 0 "
            "『功能不变、输出不变』约束。",
            "n<5 的偏度/峰度无统计意义；scipy 对 n<=4 的峰度直接返回 NaN，"
            "说明『不报告』比『给一个校正值』更诚实。",
            "差异已由 tests/golden 完整记录，属口径约定而非缺陷。",
        ],
        "phase1_report_rule": ("Phase 1 报表改造时，n<5 的 Skewness / Kurtosis "
                               "行显示 n/a (N<5)，不显示数值；这是展示层规则，"
                               "不改统计核心。"),
        "verification": ("verify_golden.py 将该差异分类为 KNOWN_BOUNDARY "
                         "(已接受的口径差异)，--strict 仍可强制视为失败。"),
        "note_2026_11_30": ("本决策只涉及 G1/G2，至今未被推翻：Skew / Kurt 在 "
                            "316 单元基准上逐字节未变。但同日 "
                            "decisions['quantile_type6'] 改变了 Q1/Q3，"
                            "tests/baseline_summary.csv 因此重生成 —— "
                            "『不改任何已验收输出』对这**两列**已被有意豁免。"),
    },
    {
        "id": "tolerance_exact_odeh_owen",
        "decided": "2026-12-01",
        "question": ("双侧正态容差因子继续用 Howe/Wald-Wolfowitz 闭式近似，"
                     "还是换成精确解？"),
        "decision": ("报表与 scipy_ref.tolerance_interval 一律使用精确因子 "
                     "k_exact：Odeh-Owen 积分方程 "
                     "gamma(k) = INT phi(u) chi2_sf(df*d*(u)^2/k^2, df) du = conf "
                     "的数值根（400 点 Gauss-Legendre 求积 + Brent 求根，"
                     "d*(u) 缓存复用）。Howe 闭式保留为 k_howe 仅作对照，"
                     "不再参与任何输出。"),
        "evidence": ("与公开 Odeh-Owen 精确因子表 57 点（n=5..1000，"
                     "p=0.90/0.95/0.99，conf=0.95/0.99）逐一吻合到表格三位小数"
                     "舍入（<=5e-4）；独立蒙特卡洛（两条采样路线）确认 "
                     "gamma(k_exact) 命中名义置信度（解析 0.9499999999999853）。"
                     "实现细节修正记录：Newton 求解 d*(u) 的导数必须是 PDF "
                     "phi(s+d)+phi(s-d)，不是 CDF —— s=0 处两者巧合，写错会被"
                     "掩蔽。"),
        "impact": [
            "n<5 之外的方向随工况变号：报告工况点 (n=156, p=0.99, conf=0.95) "
            "Howe 反保守 —— k_howe=2.852282 < k_exact=2.852926，实际置信度 "
            "0.9496 < 名义 0.95；n=10, p=0.99 时 Howe 反而偏大。",
            "报表行标签 Howe → Exact（theme.LABELS rows_ext Tol_Normal/Tol_k），"
            "default PNG 基线因此合法重刷；classic（零依赖）构建不含该行，不受影响。",
        ],
        "rationale": [
            "容差因子是报表对外承诺的置信陈述，近似式在报告工况点连名义"
            "置信度都不满足，属正确性缺陷而不仅是精度问题。",
            "精确解无闭式但可数值求根到机器精度，且已被公开权威表与蒙特卡洛"
            "双重确证，成本仅一次缓存后的求根。",
        ],
        "verification": ("tests/test_inference.py：TOL_TABLE_95/TOL_TABLE_99 对表 "
                         "±6e-4、定义方程残差 abs 1e-9、MC ±4 SE、"
                         "Howe 方向性守卫；tests/test_extras.py：报表行取 "
                         "k_exact 且与 k_howe 在第 3 位小数可分辨。"),
    },
    {
        "id": "scipy_runtime_packaging",
        "decided": "2026-11-27",
        "question": "引入 scipy 是否让交付 exe 变大到不可接受？",
        "decision": ("D2 方案 B 可行：以 PMJ_WITH_SCIPY=1 构建试验版，"
                     "默认交付仍为 40 MB 零统计依赖版本。"),
        "measurement": {
            "default_exe_mb": 40.0, "scipy_exe_mb": 75.5,
            "cold_start_default_s": 21.8, "cold_start_scipy_s": 26.6,
            "method": ("清空 PYTHON/CONDA/MPL/TCL 环境变量，PATH 仅 System32，"
                       "新 USERPROFILE；单文件 CLI 出图计时"),
            "png_sha256_identical": True,
        },
        "rationale": ["实测 +35.5 MB / +4.8 s，低于 roadmap 预估的 "
                      "90~120 MB / 20~40 s，代价可接受。"],
        "scope": ("试验版仅验证可打包与启动；Phase 1 新统计量尚未接入 "
                  "CLI/GUI，因此两版功能与输出相同。"),
    },
]


def build_manifest() -> dict:
    synthetic = sum(1 for c in CASES if c.get("source", "synthetic") == "synthetic")
    real = len(CASES) - synthetic
    return {
        "schema_version": "1.0",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "tests/golden/generate_golden.py",
        "regenerate_command": "python tests/golden/generate_golden.py --force",
        "check_command": "python tests/golden/generate_golden.py --check",
        "seed": SEED,
        "environment": {**ref.versions(), "platform": sys.platform},
        "authority": {
            "primary": ("scipy 1.18.x - independent, open-source reference "
                        "implementations in pmj/stats/scipy_ref.py"),
            "jmp_minitab": (
                "COLUMN-LEVEL VALUES VERIFIED against licensed "
                "JMP Pro 16.1.0 (headless command-line batch JSL, "
                "2026-11-30): n / mean / sd / min / max / median / skewness / "
                "kurtosis and all eleven report percentiles for all "
                "20 cases, embedded in expected/<id>.json['jmp_reference']. "
                "The CSVs handed to JMP were re-verified value-identical to "
                "cases/<id>.csv. Platform-level JMP values (N Items, "
                "-2LogLikelihood, AIC/AICc/BIC, fitted distribution "
                "parameters, Ppk, capability histogram) and every Minitab "
                "value are still PENDING: JMP's command-line mode does not "
                "render reports, so the report object model those numbers "
                "live in cannot be read."),
            "quantile_convention": (
                "Type 6 (Weibull, plotting position p_k = k/(n+1)), numpy "
                "percentile(method='weibull'), with 0% / 100% clamped to "
                "min / max. EXTERNALLY VERIFIED: this is JMP's convention, "
                "confirmed point-for-point against the real JMP 16 quantile "
                "report (all eleven percentiles, including the 0%/100% "
                "boundaries, agree to ~1e-14). Minitab uses the same Type 6 "
                "convention. The previous numpy 'linear' (Type 7) default was "
                "a self-consistent snapshot with no external backing and was "
                "replaced on 2026-11-30."),
        },
        "tolerances": {
            "absolute": 1e-8,
            "relative": 1e-8,
            "policy": ("pass when abs(a-b) <= max(absolute, relative * "
                       "max(abs(a), abs(b))); NaN/None on both sides passes; "
                       "strings must match exactly"),
            "text": "exact",
        },
        "field_authority": {
            "descriptives.*": "SCIPY_AUTHORITATIVE (scipy.stats / numpy)",
            "qq.*": "SCIPY_AUTHORITATIVE (norm.ppf + linregress)",
            "t_dist.*": "SCIPY_AUTHORITATIVE (scipy.stats.t)",
            "normality.shapiro_*": "SCIPY_AUTHORITATIVE",
            "normality.anderson_A2": "SCIPY_AUTHORITATIVE",
            "normality.anderson_critical_values": "SCIPY_AUTHORITATIVE (legacy table)",
            "normality.anderson_p_*": ("SCIPY_VARIANT - table-interpolated and "
                                       "Monte-Carlo p-values; JMP/Minitab "
                                       "analytic p pending"),
            "distribution_fit.*": "SCIPY_AUTHORITATIVE (MLE + AIC/AICc)",
            "capability_extra.*": "SCIPY_AUTHORITATIVE (closed-form)",
            "control_chart.*": "SCIPY_AUTHORITATIVE (gamma / numerical integration)",
            "tolerance_interval.*": (
                "SCIPY_AUTHORITATIVE - exact two-sided normal tolerance "
                "factor: numerical root of the Odeh-Owen integral equation "
                "gamma(k) = INT phi(u) chi2_sf(df*d*(u)^2/k^2, df) du = conf "
                "(Gauss-Legendre quadrature + Brent). EXTERNALLY VERIFIED "
                "2026-12-01 against the published Odeh-Owen exact-factor "
                "tables (57 points, n=5..1000, p=0.90/0.95/0.99, "
                "conf=0.95/0.99, agree within table rounding) and by "
                "independent Monte Carlo (tests/test_inference.py). The "
                "Howe/Wald-Wolfowitz closed form is kept only as k_howe for "
                "contrast - it is slightly anti-conservative at the report "
                "operating point (n=156, p=0.99, conf=0.95: achieved "
                "confidence 0.9496 < 0.95)."),
            "quantiles.*": ("JMP_VERIFIED - Type 6 (Weibull), matches real "
                            "JMP 16 point-for-point"),
            "histogram_fd_bins": "CONVENTION_SNAPSHOT (FD + 6..24 clamp)",
            "implementation_snapshot.*": "IMPLEMENTATION_SNAPSHOT (regression guard)",
            "jmp_reference": ("JMP_VERIFIED (column level) - real JMP Pro "
                              "16.1.0 values for descriptives + quantiles"),
            "minitab_reference": "PENDING (null)",
            "platform_level_jmp": ("PENDING - N Items / -2LogLikelihood / "
                                   "AIC / fitted params / Ppk need the JMP "
                                   "report object model, unreadable headless"),
        },
        "verify_scope": {
            "compared_now": ["quantiles", "descriptives", "qq", "t_dist",
                             "histogram_fd_bins", "implementation_snapshot",
                             "jmp_reference"],
            "reference_only": ["normality", "distribution_fit",
                               "capability_extra", "control_chart",
                               "tolerance_interval"],
            "reference_only_reason": (
                "normality / distribution_fit / capability_extra / "
                "control_chart are pre-computed targets for Phase 1/2 "
                "implementations not yet in the dependency-free core. "
                "tolerance_interval IS implemented and used by the report, "
                "but the exact factor lives only in scipy_ref (no "
                "dependency-free counterpart exists), so comparing it here "
                "would force verify_golden.py to import scipy and break its "
                "bare-numpy target-machine contract. Its authority is "
                "instead established out-of-band: published Odeh-Owen exact "
                "tables (57 points) + Monte Carlo, asserted in "
                "tests/test_inference.py."),
        },
        "known_traps": KNOWN_TRAPS,
        "decisions": DECISIONS,
        "counts": {"total": len(CASES), "synthetic": synthetic,
                   "real_snapshot": real},
        "cases": [
            {"id": c["id"], "category": c["category"],
             "description": c["description"], "n_requested": c["n"],
             "seed": c.get("seed", SEED + i),
             "spec": list(_spec_of(c)), "source": c.get("source", "synthetic"),
             "tags": list(c.get("tags", [])),
             "csv_file": f"cases/{c['id']}.csv",
             "expected_file": f"expected/{c['id']}.json"}
            for i, c in enumerate(CASES)
        ],
    }


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def write_case_files() -> None:
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for idx, case in enumerate(CASES):
        dst = CASES_DIR / f"{case['id']}.csv"
        if case.get("source") == "real-snapshot":
            src = SAMPLE_DIR / case["real_file"]
            if not src.is_file():
                raise FileNotFoundError(
                    f"real sample missing: {src}. Set SAMPLE_DIR in this script.")
            shutil.copyfile(src, dst)
            continue
        rng = np.random.default_rng(case.get("seed", SEED + idx))
        values = np.asarray(MAKERS[case["maker"]](rng, case["n"]), dtype=float)
        WRITERS[case.get("writer", "standard")](dst, values, case["id"])


def deep_diff(a, b, path="", abs_tol=1e-8, rel_tol=1e-8, out=None):
    """Recursive comparison used by --check. Returns a list of descriptions."""
    if out is None:
        out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: key missing")
            else:
                deep_diff(a[k], b[k], f"{path}.{k}", abs_tol, rel_tol, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: length {len(a)} != {len(b)}")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                deep_diff(x, y, f"{path}[{i}]", abs_tol, rel_tol, out)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        if not math.isclose(a, b, abs_tol=abs_tol, rel_tol=rel_tol):
            out.append(f"{path}: {a} != {b}")
    elif a is None and b is None:
        pass
    elif a != b:
        out.append(f"{path}: {a!r} != {b!r}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="recompute and diff against existing expected files")
    ap.add_argument("--force", action="store_true",
                    help="overwrite existing expected files and manifest")
    args = ap.parse_args()

    try:
        import scipy  # noqa: F401
    except ImportError:
        print("scipy is required to BUILD the golden dataset "
              "(pip install -r requirements-dev.txt)", file=sys.stderr)
        return 2

    write_case_files()

    if args.check:
        problems = []
        for case in CASES:
            p = EXPECTED_DIR / f"{case['id']}.json"
            if not p.is_file():
                problems.append(f"{case['id']}: expected file missing")
                continue
            fresh = _clean(build_record(case))
            stored = json.loads(p.read_text(encoding="utf-8"))
            diffs = deep_diff(stored, fresh, case["id"])
            problems.extend(diffs[:10])
        if problems:
            print("REPRODUCIBILITY CHECK FAILED:")
            for line in problems[:40]:
                print("  -", line)
            return 1
        print(f"REPRODUCIBILITY CHECK OK - {len(CASES)} cases byte-equivalent")
        return 0

    if EXPECTED_DIR.exists() and any(EXPECTED_DIR.glob("*.json")) \
            and not args.force:
        print("expected files already exist; use --check or --force",
              file=sys.stderr)
        return 2

    EXPECTED_DIR.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        rec = _clean(build_record(case))
        out = EXPECTED_DIR / f"{case['id']}.json"
        out.write_text(json.dumps(rec, indent=2, ensure_ascii=False,
                                  allow_nan=False) + "\n", encoding="utf-8")
        n = rec["descriptives"]["n"]
        print(f"  {case['id']:<20} n={n:<4} -> {out.name}")
    MANIFEST.write_text(
        json.dumps(build_manifest(), indent=2, ensure_ascii=False,
                   allow_nan=False) + "\n", encoding="utf-8")
    print(f"\nwrote {len(CASES)} expected records + manifest.json")
    print(f"environment: {ref.versions()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
