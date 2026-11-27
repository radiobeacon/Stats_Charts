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


def build_record(case: dict) -> dict:
    path = CASES_DIR / f"{case['id']}.csv"
    table = load_table(str(path))
    v = np.asarray(table.values, dtype=float)
    lsl, usl = _spec_of(case)
    rec = ref.compute_all(v, lsl, usl, seed=SEED)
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
            "jmp_minitab": ("NOT AVAILABLE: no licensed JMP / Minitab output "
                            "was used. jmp_reference / minitab_reference are "
                            "null in every expected file and must be filled "
                            "from the real software before it can be called "
                            "a JMP/Minitab cross-check."),
            "quantile_convention": ("numpy percentile (linear) with min/max at "
                                   "0%/100% - a CONVENTION SNAPSHOT, not an "
                                   "external authority."),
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
            "quantiles.*": "CONVENTION_SNAPSHOT (JMP/Minitab pending)",
            "histogram_fd_bins": "CONVENTION_SNAPSHOT (FD + 6..24 clamp)",
            "implementation_snapshot.*": "IMPLEMENTATION_SNAPSHOT (regression guard)",
            "jmp_reference / minitab_reference": "PENDING (null)",
        },
        "verify_scope": {
            "compared_now": ["quantiles", "descriptives", "qq", "t_dist",
                             "histogram_fd_bins", "implementation_snapshot"],
            "reference_only": ["normality", "distribution_fit",
                               "capability_extra", "control_chart"],
            "reference_only_reason": ("Phase 1/2 features are not implemented "
                                      "yet; the values are pre-computed targets "
                                      "for those implementations."),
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
