"""Regenerate tests/baseline_summary.csv - the 316 real-unit regression summary.

This is the wide-field snapshot of every real unit in the sample directory,
written with the exact column set, rounding and CRLF+BOM layout the file has
had since Phase 0. It exists so that a convention change can be *re-derived*
rather than hand-edited: run it, diff against the committed file, and confirm
that only the columns the convention actually touches moved.

    python tests/generate_baseline_summary.py            # write to stdout diff
    python tests/generate_baseline_summary.py --write    # overwrite the file

`--expect-only COL[,COL]` turns the diff into an assertion: the named columns
may differ, everything else must match the committed file at its own printed
precision. That is the check to run before accepting a regenerated baseline.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pmj.data.reader import load_table  # noqa: E402
from pmj.stats.descriptives import compute_stats  # noqa: E402

SAMPLE_DIR = Path("C:/Users/radio/Downloads/JSCK/STRIP-MOSAIC/units_csv")
OUT = ROOT / "tests" / "baseline_summary.csv"
LSL, USL = 40.0, 65.0

# (header, attribute, decimals) - decimals=None means "print the raw value".
COLUMNS = [
    ("UNIT", None, None),
    ("N", "n", 0),
    ("Mean", "mean", 6),
    ("StdDev", "sd", 6),
    ("Min", "min", 6),
    ("Q1", "q1", 6),
    ("Median", "median", 6),
    ("Q3", "q3", 6),
    ("Max", "max", 6),
    ("CV%", "cv", 4),
    ("Skew", "skew", 4),
    ("Kurt", "kurt", 4),
    ("R2_Normal", "r2_normal", 6),
    ("LSL", None, None),
    ("USL", None, None),
    ("Cp", "cp", 4),
    ("Cpk", "cpk", 4),
]
NUMERIC = [h for h, _, d in COLUMNS if h not in
           ("UNIT", "LSL", "USL") and d is not None]


def build_rows() -> list[dict]:
    units = sorted(p.stem for p in SAMPLE_DIR.glob("X*_Y*.csv"))
    rows = []
    for unit in units:
        v = np.asarray(load_table(str(SAMPLE_DIR / f"{unit}.csv")).values,
                       dtype=float)
        st = compute_stats(v, LSL, USL)
        row = {}
        for header, attr, dec in COLUMNS:
            if header == "UNIT":
                row[header] = unit
            elif header == "LSL":
                row[header] = repr(LSL)
            elif header == "USL":
                row[header] = repr(USL)
            else:
                val = getattr(st, attr)
                row[header] = ("nan" if np.isnan(val)
                               else f"{val:.{dec}f}")
        rows.append(row)
    return rows


def write(rows: list[dict], path: Path) -> None:
    text = "\ufeff" + "\r\n".join(
        [",".join(h for h, _, _ in COLUMNS)]
        + [",".join(r[h] for h, _, _ in COLUMNS) for r in rows]) + "\r\n"
    path.write_text(text, encoding="utf-8", newline="")


def diff_vs_committed(rows: list[dict]) -> dict[str, list[str]]:
    """column -> unit ids where the regenerated value differs."""
    old = {r["UNIT"]: r for r in csv.DictReader(
        OUT.read_text(encoding="utf-8-sig").splitlines())}
    moved: dict[str, list[str]] = {}
    for r in rows:
        o = old.get(r["UNIT"])
        if o is None:
            moved.setdefault("<new unit>", []).append(r["UNIT"])
            continue
        for header, _, dec in COLUMNS:
            if header in ("UNIT",):
                continue
            if r[header] == o[header]:
                continue
            if header not in NUMERIC:
                moved.setdefault(header, []).append(r["UNIT"])
                continue
            # Must agree within the column's own printed precision: any
            # difference larger than one ulp of the printed form is a real
            # change, a one-digit difference is a rounding-boundary artefact.
            tol = 0.5 * 10 ** -dec + 1e-12
            try:
                delta = abs(float(r[header]) - float(o[header]))
            except ValueError:
                moved.setdefault(header, []).append(r["UNIT"])
                continue
            if delta > tol:
                moved.setdefault(header, []).append(r["UNIT"])
    if set(old) != {r["UNIT"] for r in rows}:
        moved.setdefault("<unit set>", []).append(
            f"{len(old)} vs {len(rows)}")
    return moved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true",
                    help="overwrite tests/baseline_summary.csv")
    ap.add_argument("--expect-only",
                    help="comma-separated columns allowed to differ; "
                         "any other difference fails")
    args = ap.parse_args()

    if not SAMPLE_DIR.is_dir():
        print(f"sample directory missing: {SAMPLE_DIR}", file=sys.stderr)
        return 2
    rows = build_rows()
    moved = diff_vs_committed(rows) if OUT.is_file() else {}

    print(f"{len(rows)} units, spec {LSL} / {USL}, "
          f"quantile method = "
          f"{__import__('pmj.stats.descriptives', fromlist=['Q_METHOD']).Q_METHOD}")
    if not moved:
        print("  no differences against the committed file")
    for col, units in sorted(moved.items()):
        print(f"  {col}: {len(units)} differ  (e.g. {units[0]})")

    if args.expect_only is not None:
        allowed = {c.strip() for c in args.expect_only.split(",") if c.strip()}
        unexpected = sorted(set(moved) - allowed)
        if unexpected:
            print(f"\nFAILED - columns changed beyond {sorted(allowed)}: "
                  f"{unexpected}", file=sys.stderr)
            return 1
        print(f"\nOK - only {sorted(allowed)} changed, as expected")

    if args.write:
        write(rows, OUT)
        print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
