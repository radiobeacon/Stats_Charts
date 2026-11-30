"""Merge the real JMP column-level values into one portable reference JSON.

Inputs (produced by the per-case headless JSL runs, see jsl/*.jsl):

    jmpout/<case>.txt   n / mean / sd / min / max / median / skew + 11 percentiles
    kurt/<case>.txt     kurtosis

Output:

    jmp_reference.json  {case_id: {field: value}}  -- consumed by
                        tests/golden/generate_golden.py, which embeds it as the
                        "jmp_reference" block of every expected/<case>.json.

JMP missing values ('.') become JSON null. Before anything is written the
script re-verifies that tests/golden/cases/<case>.csv holds exactly the same
values that were handed to JMP (tests/jmp_ref/norm/<case>.csv), so the
reference can never silently drift away from the golden inputs.

    python tests/jmp_ref/build_jmp_reference.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pmj.data.reader import load_table  # noqa: E402

GOLDEN_CASES = ROOT / "tests" / "golden" / "cases"
NORM = HERE / "norm"
JMPOUT = HERE / "jmpout"
KURT = HERE / "kurt"
OUT = HERE / "jmp_reference.json"

QUANTILE_PCTS = [0, 0.5, 2.5, 10, 25, 50, 75, 90, 97.5, 99.5, 100]
SCALARS = ["n", "mean", "sd", "min", "max", "median", "skew", "kurt"]


def _num(tok: str):
    """JMP writes missing as '.'; everything else is a decimal string."""
    tok = tok.strip()
    if tok in (".", "", "n/a", "NaN"):
        return None
    return float(tok)


def parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8").strip()
    fields = {}
    for part in text.split("|"):
        if "=" not in part:
            continue
        key, val = part.split("=", 1)
        fields[key.strip()] = _num(val)
    return fields


def verify_inputs(case_ids: list[str]) -> None:
    """The golden CSV must be value-identical to the CSV fed to JMP."""
    problems = []
    for cid in case_ids:
        gp, jp = GOLDEN_CASES / f"{cid}.csv", NORM / f"{cid}.csv"
        if not gp.is_file() or not jp.is_file():
            problems.append(f"{cid}: missing golden or norm CSV")
            continue
        a = np.sort(np.asarray(load_table(str(gp)).values, dtype=float))
        b = np.sort(np.asarray(load_table(str(jp)).values, dtype=float))
        if a.size != b.size:
            problems.append(f"{cid}: n {a.size} != JMP {b.size}")
        elif not np.array_equal(a, b):
            problems.append(f"{cid}: values differ from the JMP input")
    if problems:
        raise SystemExit("input verification FAILED:\n  " +
                         "\n  ".join(problems))


def main() -> int:
    case_ids = sorted(p.stem for p in JMPOUT.glob("*.txt")
                      if p.stem != "DONE")
    verify_inputs(case_ids)

    cases = {}
    for cid in case_ids:
        vals = parse(JMPOUT / f"{cid}.txt")
        ku = parse(KURT / f"{cid}.txt")
        scalars = {k: vals.get(k) for k in SCALARS if k != "kurt"}
        scalars["kurt"] = ku.get("kurt")
        missing_q = [p for p in QUANTILE_PCTS if f"q{p:g}" not in vals]
        if missing_q:
            raise SystemExit(f"{cid}: no JMP value for {missing_q}")
        if scalars["n"] is not None:
            scalars["n"] = int(scalars["n"])
        # Only keys that verify_golden.py can also produce on the `actual`
        # side, so the recursive comparator walks jmp_reference unchanged.
        cases[cid] = {
            "descriptives": dict(scalars),
            "quantiles": {f"{p:g}": vals[f"q{p:g}"] for p in QUANTILE_PCTS},
        }

    doc = {
        "source": ("JMP Pro 16.1.0 (C:/Program Files/SAS/JMPPRO/16), "
                   "headless command-line batch JSL, run 2026-11-30"),
        "extraction": ("Open(csv, invisible); v = dt:v << Get Values; "
                       "Mean/Std Dev/Min/Max/Quantile(p, v) in JSL; "
                       "Save Text File. No report tree is read - JMP's "
                       "command-line mode does not render reports."),
        "input_check": ("tests/golden/cases/<id>.csv verified value-identical "
                        "to tests/jmp_ref/norm/<id>.csv before writing"),
        "quantile_convention": ("Type 6 (Weibull, plotting position "
                                "p_k = k/(n+1)); 0% / 100% clamp to min / max"),
        "skew_kurt": ("JMP sample-corrected G1 / G2 from the biased moment "
                      "ratios: G1 = sqrt(n(n-1))/(n-2) * g1 and "
                      "G2 = (n-1)/((n-2)(n-3)) * ((n+1)*g2 + 6)"),
        "missing": "JMP '.' (n/a) -> null",
        "scope": ("COLUMN-LEVEL ONLY. Platform-level JMP values (N Items, "
                  "-2LogLikelihood, AIC/AICc/BIC, fitted distribution "
                  "parameters, Ppk, capability histogram) require the report "
                  "object model, which does not resolve under command-line "
                  "batch execution, and therefore remain PENDING."),
        "cases": cases,
    }
    OUT.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} - {len(cases)} cases")
    for cid in case_ids:
        r = cases[cid]["descriptives"]
        nulls = [k for k in SCALARS if r.get(k) is None]
        print(f"  {cid:<22} n={r['n']:<5} nulls={nulls if nulls else '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
