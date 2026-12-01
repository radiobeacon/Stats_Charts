"""Multi-unit aggregation for the Phase 2 dashboard and SPC screens.

Zero-dependency core (numpy only), matching the rest of ``pmj.stats``: no
scipy import anywhere in this module, so it stays importable on a bare target
machine exactly like :mod:`pmj.stats.descriptives`.

The production data set is one CSV per unit named ``X{m}_Y{n}`` sitting on a
die-attach mosaic (22 x 15 positions with a handful of vacancies). Every unit
holds the same 156 ``Ball ID`` positions, which makes two orthogonal spatial
aggregations meaningful:

* across units, at a fixed ball   -> outlier-ball detection (later slice)
* across balls, within a unit     -> the strip/wafer map (later slice)

This module only answers the *unit-level* questions the dashboard needs - the
per-unit statistics, the mosaic placement, out-of-spec counts and rankings -
and keeps every function pure so it is unit-testable without matplotlib.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field

import numpy as np

from ..data.reader import find_csvs, load_table
from .descriptives import Stats, compute_stats

# ``X10_Y3`` - the unit naming convention of the mosaic export. Leading zeros
# and an optional ``UNIT`` prefix are tolerated; anything else yields (None, None).
_NAME_RE = re.compile(r"(?:^|_)(?:X(\d+))[\-_](?:Y(\d+))$", re.IGNORECASE)


@dataclass
class UnitRecord:
    """Everything the dashboard needs about one unit."""

    name: str
    path: str
    mx: int | None          # mosaic column parsed from the file name
    my: int | None          # mosaic row parsed from the file name
    stats: Stats
    values: np.ndarray = field(repr=False, default_factory=lambda: np.array([]))
    oos_low: int = 0        # values strictly below LSL
    oos_high: int = 0       # values strictly above USL

    # --- convenience passthroughs -------------------------------------------
    @property
    def n(self) -> int:
        return self.stats.n

    @property
    def mean(self) -> float:
        return self.stats.mean

    @property
    def sd(self) -> float:
        return self.stats.sd

    @property
    def cp(self) -> float:
        return self.stats.cp

    @property
    def cpk(self) -> float:
        return self.stats.cpk

    @property
    def oos_count(self) -> int:
        return self.oos_low + self.oos_high

    @property
    def oos_pct(self) -> float:
        return 100.0 * self.oos_count / self.n if self.n else float("nan")


def parse_unit_name(name: str) -> tuple[int | None, int | None]:
    """``"X10_Y3"`` -> ``(10, 3)``; returns ``(None, None)`` when unparseable."""
    m = _NAME_RE.search(os.path.splitext(os.path.basename(name))[0])
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


def _oos(v: np.ndarray, lsl, usl) -> tuple[int, int]:
    lo = int(np.count_nonzero(v < lsl)) if lsl is not None else 0
    hi = int(np.count_nonzero(v > usl)) if usl is not None else 0
    return lo, hi


def load_unit(path: str, column: str | None = None, lsl: float | None = None,
              usl: float | None = None) -> UnitRecord:
    """Load a single unit CSV (mosaic coords fall back to the X/Y columns)."""
    t = load_table(path, column)
    v = np.asarray(t.values, dtype=float)
    mx, my = parse_unit_name(t.name)
    if mx is None or my is None:
        for key, slot in (("coord_x", 0), ("coord_y", 1)):
            arr = t.coords.get(key)
            if arr is None or len(arr) == 0:
                continue
            first = np.asarray(arr, dtype=float)[0]
            if not math.isnan(first):
                if slot == 0 and mx is None:
                    mx = int(first)
                elif slot == 1 and my is None:
                    my = int(first)
    lo, hi = _oos(v, lsl, usl)
    return UnitRecord(name=t.name, path=path, mx=mx, my=my,
                      stats=compute_stats(v, lsl, usl), values=v,
                      oos_low=lo, oos_high=hi)


def load_units(input_path: str, column: str | None = None,
               lsl: float | None = None, usl: float | None = None,
               on_error=None) -> list[UnitRecord]:
    """Aggregate every CSV under ``input_path`` into unit records.

    ``on_error`` receives ``(path, exception)`` for files that fail to parse;
    they are skipped rather than aborting the whole dashboard.
    """
    recs: list[UnitRecord] = []
    for p in find_csvs(input_path):
        try:
            recs.append(load_unit(p, column, lsl, usl))
        except Exception as e:  # a bad unit must not kill the board
            if on_error is not None:
                on_error(p, e)
    recs.sort(key=lambda r: r.name)
    return recs


# --- ranking / summaries ----------------------------------------------------

def rank(recs: list[UnitRecord], key: str = "cpk",
         worst_first: bool = True) -> list[UnitRecord]:
    """Units sorted by a metric. NaN (no capability index) always sorts last.

    A unit whose Cpk cannot be computed (sd <= 0) is not "the worst" - it is
    unknown - so it must not head a worst-first action list.
    """
    def metric(r: UnitRecord) -> float:
        if key in ("oos", "oos_count"):
            return float(r.oos_count)
        return getattr(r, key)

    def sort_key(r: UnitRecord):
        v = metric(r)
        is_nan = v is None or (isinstance(v, float) and math.isnan(v))
        x = 0.0 if is_nan else float(v)
        return (1 if is_nan else 0, x if worst_first else -x)
    return sorted(recs, key=sort_key)


def grid(recs: list[UnitRecord], metric: str = "cpk"
         ) -> tuple[np.ndarray, list[int], list[int]]:
    """Mosaic matrix of ``metric`` indexed ``[row_of_Y][col_of_X]``.

    Vacant mosaic positions stay NaN, so an ``imshow`` with ``origin="lower"``
    renders the physical layout (including the known gaps) directly.
    """
    xs = sorted({r.mx for r in recs if r.mx is not None})
    ys = sorted({r.my for r in recs if r.my is not None})
    xi = {x: i for i, x in enumerate(xs)}
    yi = {y: i for i, y in enumerate(ys)}
    m = np.full((len(ys), len(xs)), np.nan, dtype=float)
    for r in recs:
        if r.mx is None or r.my is None:
            continue
        v = float(r.oos_count) if metric in ("oos", "oos_count") \
            else float(getattr(r, metric))
        m[yi[r.my], xi[r.mx]] = v
    return m, xs, ys


def summarize(recs: list[UnitRecord]) -> dict:
    """Headline numbers for the dashboard header band."""
    n_ok = sum(1 for r in recs if r.cpk == r.cpk)  # cpk is NaN when sd<=0
    cpks = np.array([r.cpk for r in recs], dtype=float)
    means = np.array([r.mean for r in recs], dtype=float)
    sds = np.array([r.sd for r in recs], dtype=float)
    oos = np.array([r.oos_count for r in recs], dtype=float)
    return {
        "units": len(recs),
        "obs": int(sum(r.n for r in recs)),
        "units_with_cpk": n_ok,
        "mean": float(np.mean(means)),
        "sd_mean": float(np.mean(sds)),
        "cpk_min": float(np.nanmin(cpks)) if n_ok else float("nan"),
        "cpk_max": float(np.nanmax(cpks)) if n_ok else float("nan"),
        "cpk_median": float(np.nanmedian(cpks)) if n_ok else float("nan"),
        "units_oos": int(np.count_nonzero(oos)),
        "obs_oos": int(oos.sum()),
    }
