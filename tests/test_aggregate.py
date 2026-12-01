"""Unit tests for the Phase 2A aggregation core and dashboard render path.

The dashboard is a *new* output path: it touches no frozen baseline, so these
tests focus on correctness of the pure aggregation functions plus smoke tests
that the figure and CSV build without error. The real production directory is
external; when it is absent the test degrades to synthetic fixtures instead of
failing.
"""
from __future__ import annotations

import math
import os

import numpy as np
import pytest

from pmj.reports.dashboard import (build_dashboard, cpk_color,
                                   generate_dashboard,
                                   write_dashboard_summary)
from pmj.stats.aggregate import (UnitRecord, grid, load_unit, load_units,
                                 parse_unit_name, rank, summarize)

REAL_DIR = os.environ.get(
    "PMJ_UNITS_CSV", "C:/Users/radio/Downloads/JSCK/STRIP-MOSAIC/units_csv")


def _write_unit(dirpath, mx, my, vals):
    """One unit CSV named X{mx}_Y{my} with the production header."""
    os.makedirs(dirpath, exist_ok=True)
    path = os.path.join(dirpath, f"X{mx}_Y{my}.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        fh.write("X,Y,UNIT #,Ball ID,Ball_Value\n")
        for i, v in enumerate(vals, 1):
            fh.write(f"{mx},{my},X{mx}_Y{my},B{i},{v}\n")
    return path


# --- name parsing -------------------------------------------------------------

@pytest.mark.parametrize("name,expect", [
    ("X10_Y3", (10, 3)),
    ("X1_Y1", (1, 1)),
    ("X22_Y15", (22, 15)),
    ("x5_y7", (5, 7)),            # case insensitive
    ("X08_Y03", (8, 3)),          # leading zeros
    ("normal_n156", (None, None)),
    ("report", (None, None)),
    ("Xabc_Y1", (None, None)),
])
def test_parse_unit_name(name, expect):
    assert parse_unit_name(name) == expect


def test_parse_unit_name_strips_extension():
    assert parse_unit_name("X10_Y3.csv") == (10, 3)


# --- loading ------------------------------------------------------------------

def test_load_units_synthetic(tmp_path):
    rng = np.random.default_rng(7)
    _write_unit(tmp_path, 1, 1, rng.normal(50, 1, 40))
    _write_unit(tmp_path, 2, 1, rng.normal(50, 1, 40))
    _write_unit(tmp_path, 1, 2, rng.normal(50, 1, 40))
    recs = load_units(str(tmp_path))
    assert len(recs) == 3
    assert all(r.n == 40 for r in recs)
    by_name = {r.name: r for r in recs}
    assert by_name["X1_Y2"].mx == 1 and by_name["X1_Y2"].my == 2
    assert by_name["X2_Y1"].mx == 2


def test_load_unit_oos_counts(tmp_path):
    vals = [39.0, 40.0, 50.0, 65.0, 66.0]  # lsl=40 usl=65 -> strict inequalities
    r = load_unit(_write_unit(tmp_path, 3, 4, vals), lsl=40.0, usl=65.0)
    assert r.oos_low == 1 and r.oos_high == 1
    assert r.oos_count == 2
    assert math.isclose(r.oos_pct, 100.0 * 2 / 5)
    assert r.cpk == r.stats.cpk  # passthrough agrees with Stats


def test_load_unit_no_spec(tmp_path):
    r = load_unit(_write_unit(tmp_path, 1, 1, [1.0, 2.0, 3.0]))
    assert r.oos_count == 0
    assert math.isnan(r.cpk)      # no limits -> no capability index
    assert math.isnan(r.cp)


def test_load_units_bad_file_skipped(tmp_path):
    good = _write_unit(tmp_path, 5, 5, [1.0, 2.0, 3.0])
    bad = tmp_path / "X6_Y6.csv"
    bad.write_text("\ufeffX,Y\nnot,numbers\n", encoding="utf-8")
    errors = []
    recs = load_units(str(tmp_path), on_error=lambda p, e: errors.append(p))
    assert [r.name for r in recs] == ["X5_Y5"]
    assert errors == [str(bad)]
    assert good  # sanity: the good fixture existed


# --- ranking / grid / summary -------------------------------------------------

def _fake(mx, my, cpk, mean=None, sd=1.0, oos=0):
    """A UnitRecord whose .cpk equals ``cpk``, without recomputing statistics.

    Stats derives cpk as (usl - mean) / (3 sd), so back-solve the mean for a
    fixed usl; a NaN cpk comes from sd = 0 (Stats' own rule).
    """
    from pmj.stats.descriptives import Stats
    usl = 65.0
    if math.isnan(cpk):
        sd, mean = 0.0, (50.0 if mean is None else mean)
    else:
        mean = usl - 3.0 * sd * cpk
    st = Stats(n=10, mean=mean, sd=sd, se=0.0, var=sd * sd,
               min=mean - 3, q1=mean, median=mean, q3=mean, max=mean + 3,
               skew=0.0, kurt=0.0, ci_lo=mean, ci_hi=mean, usl=usl)
    return UnitRecord(name=f"X{mx}_Y{my}", path="", mx=mx, my=my, stats=st,
                      values=np.array([]), oos_low=oos, oos_high=0)


def test_rank_worst_first_nan_last():
    a, b, c = _fake(1, 1, 1.5), _fake(2, 1, 0.8), _fake(3, 1, float("nan"))
    order = [r.name for r in rank([a, b, c], "cpk")]
    assert order == ["X2_Y1", "X1_Y1", "X3_Y1"]   # ascending; NaN (unknown) last
    order = [r.name for r in rank([a, b, c], "cpk", worst_first=False)]
    assert order == ["X1_Y1", "X2_Y1", "X3_Y1"]   # descending; NaN still last


def test_grid_shape_and_vacancies():
    # grid densifies over *observed* coordinates: xs=[1,2], ys=[1,3].
    # The vacancy is the (X=2, Y=3) position that no unit occupies.
    recs = [_fake(1, 1, 1.0), _fake(2, 1, 1.2), _fake(1, 3, 0.9)]
    m, xs, ys = grid(recs, "cpk")
    assert xs == [1, 2] and ys == [1, 3]
    assert m.shape == (2, 2)                       # rows=Y, cols=X
    assert math.isclose(m[0, 0], 1.0)              # Y=1 row, X=1 col
    assert math.isclose(m[0, 1], 1.2)              # Y=1 row, X=2 col
    assert math.isclose(m[1, 0], 0.9)              # Y=3 row (origin lower)
    assert math.isnan(m[1, 1])                     # (X=2, Y=3) vacancy
    assert int(np.isnan(m).sum()) == 1


def test_grid_oos_metric():
    recs = [_fake(1, 1, 1.0, oos=3), _fake(2, 1, 1.0, oos=0)]
    m, _xs, _ys = grid(recs, "oos")
    assert m[0, 0] == 3 and m[0, 1] == 0


def test_summarize_counts():
    recs = [_fake(1, 1, 1.0, mean=50, sd=1, oos=1),
            _fake(2, 1, 0.5, mean=52, sd=2),
            _fake(3, 1, float("nan"), mean=51, sd=1)]
    s = summarize(recs)
    assert s["units"] == 3 and s["units_with_cpk"] == 2
    assert s["units_oos"] == 1 and s["obs_oos"] == 1
    assert math.isclose(s["cpk_min"], 0.5) and math.isclose(s["cpk_max"], 1.0)
    assert s["obs"] == 30  # 3 units x n=10


# --- dashboard rendering --------------------------------------------------------

def test_cpk_color_bands():
    assert cpk_color(0.9) != cpk_color(1.1)
    assert cpk_color(1.1) != cpk_color(1.4)
    assert cpk_color(1.4) != cpk_color(1.8)
    assert cpk_color(float("nan")) == cpk_color(None)


def test_build_dashboard_smoke(tmp_path):
    pytest.importorskip("matplotlib")
    rng = np.random.default_rng(11)
    for mx in range(1, 4):
        for my in range(1, 3):
            if (mx, my) == (2, 2):
                continue  # vacancy
            _write_unit(tmp_path, mx, my, rng.normal(50, 1.5, 30))
    recs = load_units(str(tmp_path), lsl=45.0, usl=55.0)
    fig = build_dashboard(recs)
    assert len(fig.axes) == 6
    import matplotlib.pyplot as plt
    plt.close(fig)


def test_generate_dashboard_files(tmp_path):
    pytest.importorskip("matplotlib")
    rng = np.random.default_rng(12)
    _write_unit(tmp_path, 1, 1, rng.normal(50, 1.5, 30))
    _write_unit(tmp_path, 2, 1, rng.normal(48, 2.5, 30))
    recs = load_units(str(tmp_path), lsl=45.0, usl=55.0)
    res = generate_dashboard(recs, str(tmp_path / "dash"))
    assert os.path.isfile(res["png"]) and os.path.getsize(res["png"]) > 1000
    rows = open(res["csv"], encoding="utf-8-sig").read().strip().splitlines()
    assert rows[0].startswith("UNIT,MX,MY,N,Mean")
    assert len(rows) == 1 + len(recs)
    # worst Cpk first
    first_unit = rows[1].split(",")[0]
    assert first_unit == min(recs, key=lambda r: r.cpk).name


def test_dashboard_no_spec_degrades(tmp_path):
    pytest.importorskip("matplotlib")
    _write_unit(tmp_path, 1, 1, [50.0, 51.0, 49.0, 50.5, 49.5] * 6)
    recs = load_units(str(tmp_path))  # no lsl/usl
    res = generate_dashboard(recs, str(tmp_path / "dash"))
    assert os.path.isfile(res["png"])
    line2 = open(res["csv"], encoding="utf-8-sig").read().strip().splitlines()[1]
    cells = line2.split(",")
    assert cells[8] == "" and cells[9] == ""      # LSL/USL blank
    assert cells[10] == "" and cells[11] == ""    # Cp/Cpk blank


# --- real production data (external, optional) ---------------------------------

@pytest.mark.skipif(not os.path.isdir(REAL_DIR), reason="units_csv not present")
def test_real_units_dashboard():
    pytest.importorskip("matplotlib")
    recs = load_units(REAL_DIR, lsl=40.0, usl=65.0)
    assert len(recs) == 316
    s = summarize(recs)
    assert s["obs"] == 316 * 156
    # X8_Y6 is the reference bad unit from the ROADMAP acceptance criterion
    worst = rank(recs, "cpk")[0]
    assert worst.name == "X8_Y6"
    # mosaic: 22 x 15 positions with exactly 14 vacancies
    m, xs, ys = grid(recs, "cpk")
    assert m.shape == (15, 22)
    assert int(np.isnan(m).sum()) == 14
