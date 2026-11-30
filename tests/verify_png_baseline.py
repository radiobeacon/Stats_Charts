"""Byte-level regression guard for BOTH report modes.

The 316 real unit CSVs are not part of this workspace, so the 20 golden
cases plus size/parameter variants stand in for them. Two baselines are
maintained:

  * ``png_baseline.json``         - shipped default (all 4 Phase 1 features on)
  * ``png_baseline_classic.json`` - ``--no-extras`` classic 3-plot report.
    It held the pre-Phase-1 digests until 2026-11-30, when the project-wide
    switch to Type 6 quantiles (manifest.decisions['quantile_type6'])
    legitimately refreshed it too: the classic flow still draws the quantile
    panel, whose numbers changed. Both baselines were re-verified byte-stable
    after the refresh, and a git-stash revert to the Type 7 code reproduced the
    *old* digests 26/26, proving the drift came only from the convention.

    python tests/verify_png_baseline.py --update   # regenerate both baselines
    python tests/verify_png_baseline.py            # compare (exit 1 on drift)

The default mode needs scipy. Without it ``render()`` would silently fall
back to the classic report, so this script refuses to run in that state.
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
MANIFEST = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))

# mode -> (baseline file, extras spec). None = shipped default (all on).
MODES = {
    "default": (ROOT / "tests" / "png_baseline.json", None),
    "classic": (ROOT / "tests" / "png_baseline_classic.json", ""),
}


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


def digests(spec) -> dict[str, str]:
    out: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as td:
        for name, csv, kw in cases():
            png = Path(td) / f"{name}.png"
            process_one(csv, str(png), extras=spec, **kw)
            out[name] = hashlib.sha256(png.read_bytes()).hexdigest()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--update", action="store_true", help="regenerate baselines")
    args = ap.parse_args()

    from pmj.stats import inference as inf
    if not inf.scipy_available():
        print("ERROR: scipy unavailable; the default report would fall back "
              "to classic mode. Install requirements.txt first.",
              file=sys.stderr)
        return 2

    failed = 0
    for mode, (path, spec) in MODES.items():
        actual = digests(spec)
        if args.update:
            path.write_text(
                json.dumps(actual, indent=2, sort_keys=True) + "\n",
                encoding="utf-8")
            print(f"[{mode}] baseline written: {path.name} ({len(actual)} PNGs)")
            continue

        expected = json.loads(path.read_text(encoding="utf-8"))
        diffs = [(k, expected.get(k), actual.get(k))
                 for k in sorted(set(expected) | set(actual))
                 if expected.get(k) != actual.get(k)]
        if diffs:
            failed += 1
            for k, e, a in diffs:
                print(f"[{mode}] DRIFT {k}: {e} -> {a}")
            print(f"[{mode}] FAILED: {len(diffs)}/{len(actual)} PNG digests changed")
        else:
            print(f"[{mode}] OK: {len(actual)}/{len(expected)} PNG digests identical")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
