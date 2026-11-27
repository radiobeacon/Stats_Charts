"""Byte-level regression guard for the default (no-extras) report path.

The 316 real unit CSVs are not part of this workspace, so the 20 golden
cases plus size/parameter variants stand in for them. Any change to the
default histogram / QQ / stats-panel path must leave these SHA256 values
untouched.

    python tests/verify_png_baseline.py --update   # regenerate the baseline
    python tests/verify_png_baseline.py            # compare (exit 1 on drift)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pmj.output import process_one  # noqa: E402

GOLDEN = ROOT / "tests" / "golden"
BASELINE = ROOT / "tests" / "png_baseline.json"
MANIFEST = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))


def cases():
    for c in MANIFEST["cases"]:
        lsl, usl = c["spec"]
        yield c["id"], str(GOLDEN / c["csv_file"]), dict(lsl=lsl, usl=usl)

    base = str(GOLDEN / "cases" / "normal_n156.csv")
    variants = [
        ("var_4K", dict(size=(3840, 2160))),
        ("var_1280x720", dict(size=(1280, 720))),
        ("var_bins8", dict(bins=8)),
        ("var_title", dict(title="Custom title")),
        ("var_no_spec", dict()),
        ("var_single_usl", dict(usl=65.0)),
    ]
    for name, extra in variants:
        kw = dict(lsl=40.0, usl=65.0)
        kw.update(extra)
        if name == "var_no_spec":
            kw = dict(extra)
        yield name, base, kw


def digests() -> dict[str, str]:
    out: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as td:
        for name, csv, kw in cases():
            png = Path(td) / f"{name}.png"
            process_one(csv, str(png), **kw)
            out[name] = hashlib.sha256(png.read_bytes()).hexdigest()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--update", action="store_true", help="regenerate baseline")
    args = ap.parse_args()

    actual = digests()
    if args.update:
        BASELINE.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
        print(f"baseline written: {BASELINE} ({len(actual)} PNGs)")
        return 0

    expected = json.loads(BASELINE.read_text(encoding="utf-8"))
    diffs = [(k, expected.get(k), actual.get(k))
             for k in sorted(set(expected) | set(actual))
             if expected.get(k) != actual.get(k)]
    if diffs:
        for k, e, a in diffs:
            print(f"DRIFT {k}: {e} -> {a}")
        print(f"FAILED: {len(diffs)}/{len(actual)} PNG digests changed")
        return 1
    print(f"OK: {len(actual)}/{len(expected)} PNG digests identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
