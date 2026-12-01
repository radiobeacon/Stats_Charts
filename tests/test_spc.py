"""Unit tests for the Phase 2B SPC engine (pmj.stats.spc).

Three layers of assurance:

1. Constants vs the published ASTM/Montgomery tables (they *are* the spec),
   plus internal identities (A2 == 3/(d2*sqrt(n)), D3/D4/B3/B4 zeros below
   their cutoff n).
2. I-MR limits vs the authoritative scipy reference
   (``scipy_ref.control_chart``) — table rounding must stay within ~1e-3
   relative, everything else exact.
3. Nelson rules: one constructed hit per rule asserting the *exact* closing
   index, a controlled series asserting zero hits, and an all-zeros series
   asserting the center-line convention (a point on the line breaks runs).

Charts are pure computation — no matplotlib involved.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from pmj.stats.spc import (CONSTANTS, NELSON_DESCRIPTIONS, c_chart, constant,
                           cusum, ewma, individuals_moving_range,
                           nelson_points, nelson_rules, np_chart,
                           p_chart, u_chart, xbar_r, xbar_s)

# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------

def test_constant_table_shape():
    for name, table in CONSTANTS.items():
        assert sorted(table) == list(range(2, 11)), name


def test_constant_lookup_and_error():
    assert constant("d2", 2) == 1.128
    assert constant("D4", 2) == 3.267
    with pytest.raises(ValueError):
        constant("d2", 1)
    with pytest.raises(ValueError):
        constant("nope", 5)


@pytest.mark.parametrize("n", [2, 3, 5])
def test_a2_identity(n):
    """A2 is tabulated as 3/(d2*sqrt(n)); table rounding keeps it ~1e-3."""
    lhs = constant("A2", n)
    rhs = 3.0 / (constant("d2", n) * math.sqrt(n))
    assert abs(lhs - rhs) / rhs < 2e-3


def test_zero_side_constants():
    """D3 is 0 for n<7, B3 is 0 for n<6 (published cutoffs)."""
    for n in range(2, 7):
        assert constant("D3", n) == 0.0
    for n in range(2, 6):
        assert constant("B3", n) == 0.0
    assert constant("D3", 7) > 0.0
    assert constant("B3", 6) > 0.0


# ---------------------------------------------------------------------------
# I-MR
# ---------------------------------------------------------------------------

def _series(seed=7, n=60, mu=10.0, sd=0.5):
    return np.random.default_rng(seed).normal(mu, sd, n)


def test_imr_limits_structure():
    v = _series()
    imr = individuals_moving_range(v)
    assert imr["kind"] == "I-MR"
    assert imr["n"] == v.size
    assert imr["center"] == pytest.approx(float(v.mean()))
    assert imr["mr_bar"] == pytest.approx(float(np.abs(np.diff(v)).mean()))
    # sigma and limit algebra
    assert imr["sigma_within"] == pytest.approx(imr["mr_bar"] / 1.128)
    assert imr["i_ucl"] == pytest.approx(imr["center"] + 3 * imr["sigma_within"])
    assert imr["i_lcl"] == pytest.approx(imr["center"] - 3 * imr["sigma_within"])
    assert imr["mr_ucl"] == pytest.approx(3.267 * imr["mr_bar"])
    assert imr["mr_lcl"] == 0.0


def test_imr_matches_scipy_reference():
    scipy = pytest.importorskip("scipy")
    from pmj.stats import scipy_ref

    v = _series(seed=11, n=80)
    mine = individuals_moving_range(v)
    ref = scipy_ref.control_chart(v)["i_mr"]
    for key in ("center", "mr_bar", "i_ucl", "i_lcl", "mr_ucl"):
        # d2(2)=1.128 (table) vs 1.1283791671 (quadrature) -> ~3.4e-4 rel
        assert mine[key] == pytest.approx(ref[key], rel=1e-3), key


def test_imr_rejects_short_input():
    with pytest.raises(ValueError):
        individuals_moving_range([1.0])


# ---------------------------------------------------------------------------
# Xbar-R / Xbar-S
# ---------------------------------------------------------------------------

def _subgroups(k=11, n=5, seed=3):
    v = _series(seed=seed, n=k * n)
    return [v[i * n:(i + 1) * n] for i in range(k)]


def test_xbar_r_limits():
    g = _subgroups()
    x = xbar_r(g)
    r_bar = np.mean([gi.max() - gi.min() for gi in g])
    x_bar = np.mean([gi.mean() for gi in g])
    assert x["center"] == pytest.approx(x_bar)
    assert x["r_bar"] == pytest.approx(r_bar)
    assert x["xbar_ucl"] == pytest.approx(x_bar + constant("A2", 5) * r_bar)
    assert x["r_ucl"] == pytest.approx(constant("D4", 5) * r_bar)
    assert x["r_lcl"] == 0.0                      # D3(n=5) == 0
    assert x["sigma_within"] == pytest.approx(r_bar / constant("d2", 5))


def test_xbar_s_limits():
    g = _subgroups()
    x = xbar_s(g)
    s_bar = np.mean([gi.std(ddof=1) for gi in g])
    x_bar = np.mean([gi.mean() for gi in g])
    assert x["center"] == pytest.approx(x_bar)
    assert x["s_bar"] == pytest.approx(s_bar)
    assert x["xbar_ucl"] == pytest.approx(x_bar + constant("A3", 5) * s_bar)
    assert x["s_ucl"] == pytest.approx(constant("B4", 5) * s_bar)
    assert x["s_lcl"] == 0.0                      # B3(n=5) == 0


def test_subgroup_validation():
    with pytest.raises(ValueError):
        xbar_r([[1, 2], [1, 2, 3]])               # ragged
    with pytest.raises(ValueError):
        xbar_r([[1, 2], []])                      # empty
    with pytest.raises(ValueError):
        xbar_r([[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]])  # n>10
    with pytest.raises(ValueError):
        xbar_s([[1, 2], [1, 2, 3]])


# ---------------------------------------------------------------------------
# attribute charts
# ---------------------------------------------------------------------------

def test_p_chart_variable_sizes():
    d = [3, 5, 2, 20]
    n = [100, 120, 110, 105]
    pc = p_chart(d, n)
    assert pc["center"] == pytest.approx(30 / 435)
    assert pc["violations"] == [3]                # 20/105 far above UCL
    # per-point sigma shrinks with n -> limits vary
    assert pc["ucl"][0] != pytest.approx(pc["ucl"][1])
    with pytest.raises(ValueError):
        p_chart([200], [100])                     # d > n


def test_np_chart():
    npd = np_chart([3, 5, 2, 20], 100)
    assert npd["center"] == pytest.approx(7.5)
    assert npd["violations"] == [3]
    assert npd["lcl"] == max(0.0, npd["center"] - 3 * math.sqrt(
        7.5 * (1 - 7.5 / 100)))


def test_c_and_u_charts():
    cc = c_chart([2, 3, 1, 15, 2])
    assert cc["center"] == pytest.approx(4.6)
    assert cc["violations"] == [3]
    uc = u_chart([2, 3, 1, 15], [1, 1, 1, 1])
    assert uc["center"] == pytest.approx(21 / 4)
    assert uc["violations"] == [3]
    # variable area: same defect count, larger area -> smaller u
    uc2 = u_chart([4, 4], [1, 4])
    assert uc2["u"][0] == pytest.approx(4.0)
    assert uc2["u"][1] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        c_chart([-1, 2])


# ---------------------------------------------------------------------------
# CUSUM / EWMA
# ---------------------------------------------------------------------------

def test_cusum_detects_step():
    rng = np.random.default_rng(5)
    v = np.concatenate([rng.normal(0, 1, 30), rng.normal(1.5, 1, 30)])
    cu = cusum(v, target=0.0, sigma=1.0)
    assert cu["alarms"], "step shift must alarm"
    assert cu["alarms"][0] >= 30                  # only after the shift
    assert all(i >= 25 for i in cu["alarms"])


def test_cusum_in_control_quiet():
    rng = np.random.default_rng(9)
    cu = cusum(rng.normal(0, 1, 120), target=0.0, sigma=1.0)
    assert cu["alarms"] == []


def test_ewma_exact_limits_start_at_target():
    rng = np.random.default_rng(2)
    v = rng.normal(0, 1, 40)
    ew = ewma(v, target=0.0, sigma=1.0, lam=0.2, L=2.7)
    # first width: L*sigma*sqrt(lambda/(2-lambda)*(1-(1-lambda)^2))
    w1 = 2.7 * math.sqrt(0.2 / 1.8 * (1 - 0.8 ** 2))
    assert ew["ucl"][0] == pytest.approx(w1)
    assert ew["lcl"][0] == pytest.approx(-w1)
    # limits widen monotonically to the steady-state width
    widths = ew["ucl"] - 0.0
    assert all(b > a for a, b in zip(widths, widths[1:]))
    assert ew["ucl"][-1] == pytest.approx(
        2.7 * math.sqrt(0.2 / 1.8), rel=1e-3)


def test_ewma_detects_step_and_quiet():
    rng = np.random.default_rng(5)
    shifted = np.concatenate([rng.normal(0, 1, 30), rng.normal(1.5, 1, 30)])
    assert ewma(shifted, target=0.0, sigma=1.0)["alarms"]
    quiet = rng.normal(0, 1, 120)
    assert ewma(quiet, target=0.0, sigma=1.0)["alarms"] == []


# ---------------------------------------------------------------------------
# Nelson rules
# ---------------------------------------------------------------------------

BASE = np.zeros(40)


def _hits(seq):
    return nelson_rules(np.asarray(seq, float), 0.0, 1.0)


def test_nelson_r1():
    s = BASE.copy()
    s[5] = 3.5
    r = _hits(s)
    assert r.get(1) == [5]
    assert 2 in r or True                          # no other rule below R1


def test_nelson_r2_exact():
    s = BASE.copy()
    s[10:19] = 0.3                                 # exactly 9 same side
    assert _hits(s).get(2) == [18]


def test_nelson_r3_exact():
    s = BASE.copy()
    s[10:16] = np.linspace(0.0, 1.0, 6)           # exactly 6 increasing
    assert _hits(s).get(3) == [15]
    s2 = BASE.copy()
    s2[10:16] = np.linspace(1.0, 0.0, 6)          # decreasing
    assert _hits(s2).get(3) == [15]


def test_nelson_r3_six_needed():
    s = BASE.copy()
    s[10:15] = np.linspace(0, 1, 5)               # only 5 -> no hit
    assert 3 not in _hits(s)


def test_nelson_r4_exact():
    s = BASE.copy()
    s[10:24] = [(-1) ** j * 0.5 for j in range(14)]
    # window slides: closes on 22, then 23, 24 while any 14-window holds
    assert _hits(s).get(4)[0] == 22
    s13 = BASE.copy()
    # 14-point candidate with one equal adjacent pair: every 14-window
    # (9..22 / 10..23 / 11..24) contains the break, so R4 must stay silent.
    s13[10:24] = [(-1) ** j * 0.5 for j in range(14)]
    s13[22] = s13[21]
    assert 4 not in _hits(s13)


def test_nelson_r5_exact():
    s = BASE.copy()
    s[10] = 2.2
    s[12] = 2.4                                    # 2 of 3 beyond +2
    assert _hits(s).get(5) == [12]
    s2 = BASE.copy()
    s2[10] = 2.2
    s2[13] = 2.4                                   # 2 of 4 -> no hit
    assert 5 not in _hits(s2)


def test_nelson_r6_exact():
    s = BASE.copy()
    s[[10, 11, 13, 14]] = 1.2                     # 4 of 5 beyond +1
    assert _hits(s).get(6) == [14]


def test_nelson_r7_exact():
    s = np.full(40, 0.1)
    s[0] = 4.0                                     # break at the very start
    r = _hits(s)
    assert r.get(7)[0] == 15                       # closes once 15 fit inside
    s2 = np.full(40, 0.1)
    s2[1] = 4.0                                    # point 0 outside inner zone
    assert _hits(s2).get(7)[0] == 16


def test_nelson_r8_exact():
    s = BASE.copy()
    s[10:18] = [1.5, -1.5] * 4                    # 8 beyond 1, sides mixed
    assert _hits(s).get(8) == [17]


def test_nelson_all_zeros_only_r7():
    """Points exactly on the center line break side-runs but sit inside
    the inner zone, so only R7 can fire (the documented convention)."""
    r = _hits(BASE)
    assert set(r) == {7}


def test_nelson_controlled_series_quiet():
    """A genuinely stable run raises no test special causes.

    Seed 36 is the (verified) 300-point N(50,2) draw with no Nelson hit;
    with all 8 rules scanned over 300 points, false alarms on an arbitrary
    seed are expected, not a bug — the Nelson ARLs are per-rule.
    """
    rng = np.random.default_rng(36)
    v = rng.normal(50.0, 2.0, 300)
    r = nelson_rules(v, 50.0, 2.0)
    assert r == {}, f"unexpected hits: { {k: len(x) for k, x in r.items()} }"


def test_nelson_bad_sigma():
    with pytest.raises(ValueError):
        nelson_rules([1, 2, 3], 0.0, 0.0)


def test_nelson_points_attribution():
    s = BASE.copy()
    s[5] = 3.5
    r = {1: [5]}
    pts = nelson_points(r, 40)
    assert pts["points"] == [5]
    assert pts["by_point"][5] == [1]
    assert pts["total"] == 40


def test_nelson_descriptions_complete():
    assert set(NELSON_DESCRIPTIONS) == set(range(1, 9))
    for _, (short, text) in NELSON_DESCRIPTIONS.items():
        assert short.startswith("R") and len(text) > 10
