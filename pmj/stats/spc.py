"""Shewhart control charts, CUSUM/EWMA and the Nelson rules — Phase 2B core.

Zero-dependency by design (numpy + math only, exactly like
:mod:`pmj.stats.aggregate`), so the whole SPC engine stays importable on a
bare target machine. The authoritative scipy reference
(:func:`pmj.stats.scipy_ref.control_chart`) keeps the I-MR golden record;
this module reproduces its numbers with published table constants instead
of numerical integration:

* ``sigma_within = MRbar / d2(2)``  with ``d2(2) = 1.128`` (table), matching
  the scipy quadrature ``1.1283791671`` to 4 decimals — table values are the
  industry-standard rounding (ASTM E2587 / Montgomery Table VI).
* ``MR UCL = D4(2) * MRbar = 3.267 * MRbar`` — same constant as the scipy ref.

Every function is pure and returns plain dicts so the report layer and the
unit tests share one implementation.

Nelson rules (Nelson, J. 1984, "The Shewhart Control Chart — Tests for
Special Causes", JQT 16(4)) are detected on a standardized series
``z = (x - center) / sigma`` and reported as the index of the *last* point
of each qualifying run, which is the convention control-chart software uses
to paint the violating point.
"""
from __future__ import annotations

import math

import numpy as np

# --------------------------------------------------------------------------
# Control-chart constants (ASTM E2587 / Montgomery Table VI), n = 2..10.
# --------------------------------------------------------------------------
#: subgroup size -> constant value. Keys mirror the textbook column names.
CONSTANTS: dict[str, dict[int, float]] = {
    # expected range / expected s of n standard normals
    "d2": {2: 1.128, 3: 1.693, 4: 2.059, 5: 2.326, 6: 2.534,
           7: 2.704, 8: 2.847, 9: 2.970, 10: 3.078},
    "d3": {2: 0.853, 3: 0.888, 4: 0.880, 5: 0.864, 6: 0.848,
           7: 0.833, 8: 0.820, 9: 0.808, 10: 0.797},
    # unbiasing factor for s
    "c4": {2: 0.7979, 3: 0.8862, 4: 0.9213, 5: 0.9400, 6: 0.9515,
           7: 0.9594, 8: 0.9650, 9: 0.9693, 10: 0.9727},
    # Xbar factors
    "A2": {2: 1.880, 3: 1.023, 4: 0.729, 5: 0.577, 6: 0.483,
           7: 0.419, 8: 0.373, 9: 0.337, 10: 0.308},
    "A3": {2: 2.659, 3: 1.954, 4: 1.628, 5: 1.427, 6: 1.287,
           7: 1.182, 8: 1.099, 9: 1.032, 10: 0.975},
    # R-chart factors
    "D3": {2: 0.000, 3: 0.000, 4: 0.000, 5: 0.000, 6: 0.000,
           7: 0.076, 8: 0.136, 9: 0.184, 10: 0.223},
    "D4": {2: 3.267, 3: 2.575, 4: 2.282, 5: 2.115, 6: 2.004,
           7: 1.924, 8: 1.864, 9: 1.816, 10: 1.777},
    # S-chart factors
    "B3": {2: 0.000, 3: 0.000, 4: 0.000, 5: 0.000, 6: 0.030,
           7: 0.118, 8: 0.185, 9: 0.239, 10: 0.284},
    "B4": {2: 3.267, 3: 2.568, 4: 2.266, 5: 2.089, 6: 1.970,
           7: 1.882, 8: 1.815, 9: 1.761, 10: 1.716},
}

#: smallest n the table covers
N_MIN, N_MAX = 2, 10


def constant(name: str, n: int) -> float:
    """Table constant ``name`` for subgroup size ``n`` (2..10)."""
    try:
        return CONSTANTS[name][int(n)]
    except KeyError:
        raise ValueError(
            f"constant {name!r} is tabulated for n={N_MIN}..{N_MAX}, got {n}"
        ) from None


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _finite(values) -> np.ndarray:
    v = np.asarray(values, dtype=float).ravel()
    return v[np.isfinite(v)]


def _limits(center: float, sigma: float) -> tuple[float, float]:
    return center + 3.0 * sigma, center - 3.0 * sigma


# --------------------------------------------------------------------------
# I-MR (individuals and moving range)
# --------------------------------------------------------------------------
def individuals_moving_range(values) -> dict:
    """I-MR chart for a series of individual measurements.

    Mirrors :func:`pmj.stats.scipy_ref.control_chart` in structure:
    ``sigma_within = MRbar / d2(2)``, ``I limits = mean ± 3 sigma_within``,
    ``MR UCL = D4(2) · MRbar`` with the table constant 3.267, LCL fixed at 0.
    """
    v = _finite(values)
    n = int(v.size)
    if n < 2:
        raise ValueError("I-MR needs at least two observations")
    mr = np.abs(np.diff(v))
    mr_bar = float(np.mean(mr))
    d2_2 = constant("d2", 2)
    sigma_within = mr_bar / d2_2
    center = float(np.mean(v))
    ucl, lcl = _limits(center, sigma_within)
    mr_ucl = constant("D4", 2) * mr_bar
    return {
        "kind": "I-MR",
        "n": n,
        "values": v,
        "moving_range": mr,
        "center": center,
        "mr_bar": mr_bar,
        "d2_n2": d2_2,
        "sigma_within": sigma_within,
        "i_ucl": ucl,
        "i_lcl": lcl,
        "mr_ucl": mr_ucl,
        "mr_lcl": 0.0,
        "sigma_1": sigma_within,          # zone helpers for Nelson rules
        "sigma_2": 2.0 * sigma_within,
    }


# --------------------------------------------------------------------------
# Xbar-R / Xbar-S
# --------------------------------------------------------------------------
def _as_subgroups(subgroups) -> tuple[list[np.ndarray], int | None]:
    """Validate a ragged or rectangular subgroup collection.

    Returns ``(groups, n)`` where ``n`` is the common size or ``None`` for
    ragged input (which Xbar-R/S cannot use with tabulated constants).
    """
    groups = [np.asarray(g, dtype=float).ravel() for g in subgroups]
    if not groups:
        raise ValueError("need at least one subgroup")
    sizes = {int(g.size) for g in groups}
    if any(g.size == 0 for g in groups):
        raise ValueError("empty subgroup")
    n = sizes.pop() if len(sizes) == 1 else None
    if n is not None and not (N_MIN <= n <= N_MAX):
        raise ValueError(f"subgroup size must be {N_MIN}..{N_MAX}, got {n}")
    return groups, n


def xbar_r(subgroups) -> dict:
    """Xbar-R chart from subgroups of equal size (2..10)."""
    groups, n = _as_subgroups(subgroups)
    if n is None:
        raise ValueError("Xbar-R needs equal-size subgroups")
    xbars = np.array([float(g.mean()) for g in groups])
    ranges = np.array([float(g.max() - g.min()) for g in groups])
    r_bar = float(ranges.mean())
    x_bar = float(xbars.mean())
    sigma_within = r_bar / constant("d2", n)
    a2 = constant("A2", n)
    return {
        "kind": "XBar-R",
        "k": len(groups),
        "n": n,
        "xbars": xbars,
        "ranges": ranges,
        "center": x_bar,
        "r_bar": r_bar,
        "sigma_within": sigma_within,
        "xbar_ucl": x_bar + a2 * r_bar,
        "xbar_lcl": x_bar - a2 * r_bar,
        "r_ucl": constant("D4", n) * r_bar,
        "r_lcl": constant("D3", n) * r_bar,
        "sigma_1": sigma_within,
        "sigma_2": 2.0 * sigma_within,
    }


def xbar_s(subgroups) -> dict:
    """Xbar-S chart from subgroups of equal size (2..10)."""
    groups, n = _as_subgroups(subgroups)
    if n is None:
        raise ValueError("Xbar-S needs equal-size subgroups")
    xbars = np.array([float(g.mean()) for g in groups])
    sds = np.array([float(g.std(ddof=1)) for g in groups])
    s_bar = float(sds.mean())
    x_bar = float(xbars.mean())
    c4 = constant("c4", n)
    sigma_within = s_bar / c4
    a3 = constant("A3", n)
    return {
        "kind": "XBar-S",
        "k": len(groups),
        "n": n,
        "xbars": xbars,
        "sds": sds,
        "center": x_bar,
        "s_bar": s_bar,
        "c4_n": c4,
        "sigma_within": sigma_within,
        "xbar_ucl": x_bar + a3 * s_bar,
        "xbar_lcl": x_bar - a3 * s_bar,
        "s_ucl": constant("B4", n) * s_bar,
        "s_lcl": constant("B3", n) * s_bar,
        "sigma_1": sigma_within,
        "sigma_2": 2.0 * sigma_within,
    }


# --------------------------------------------------------------------------
# Attribute charts: P / NP / C / U
# --------------------------------------------------------------------------
def p_chart(defectives, sample_sizes) -> dict:
    """P chart (fraction nonconforming), variable sample sizes allowed."""
    d = np.asarray(defectives, dtype=float).ravel()
    n = np.asarray(sample_sizes, dtype=float).ravel()
    if d.shape != n.shape or d.size == 0:
        raise ValueError("defectives and sample_sizes must match, non-empty")
    if np.any(n <= 0) or np.any(d < 0) or np.any(d > n):
        raise ValueError("need 0 <= defectives <= sample_sizes and n > 0")
    p_bar = float(d.sum() / n.sum())
    sigma_i = np.sqrt(p_bar * (1.0 - p_bar) / n)
    ucl_i = np.clip(p_bar + 3.0 * sigma_i, 0.0, 1.0)
    lcl_i = np.clip(p_bar - 3.0 * sigma_i, 0.0, 1.0)
    p_i = d / n
    return {
        "kind": "P",
        "k": int(d.size),
        "p": p_i,
        "center": p_bar,
        "ucl": ucl_i,
        "lcl": lcl_i,
        "violations": np.where((p_i > ucl_i + 1e-15) |
                               (p_i < lcl_i - 1e-15))[0].tolist(),
    }


def np_chart(defectives, sample_size) -> dict:
    """NP chart (number nonconforming), constant sample size."""
    d = np.asarray(defectives, dtype=float).ravel()
    n = float(sample_size)
    if d.size == 0 or n <= 0:
        raise ValueError("need defectives and a positive sample size")
    if np.any(d < 0) or np.any(d > n):
        raise ValueError("need 0 <= defectives <= sample_size")
    np_bar = float(d.mean())
    sigma = math.sqrt(np_bar * (1.0 - np_bar / n))
    return {
        "kind": "NP",
        "k": int(d.size),
        "n": n,
        "np": d,
        "center": np_bar,
        "ucl": np_bar + 3.0 * sigma,
        "lcl": max(0.0, np_bar - 3.0 * sigma),
        "violations": np.where((d > np_bar + 3.0 * sigma + 1e-9) |
                               (d < np_bar - 3.0 * sigma - 1e-9))[0].tolist(),
    }


def c_chart(counts) -> dict:
    """C chart (defect count per unit of constant opportunity)."""
    c = np.asarray(counts, dtype=float).ravel()
    if c.size == 0 or np.any(c < 0):
        raise ValueError("counts must be non-negative and non-empty")
    c_bar = float(c.mean())
    sigma = math.sqrt(c_bar)
    return {
        "kind": "C",
        "k": int(c.size),
        "counts": c,
        "center": c_bar,
        "ucl": c_bar + 3.0 * sigma,
        "lcl": max(0.0, c_bar - 3.0 * sigma),
        "violations": np.where((c > c_bar + 3.0 * sigma + 1e-9) |
                               (c < c_bar - 3.0 * sigma - 1e-9))[0].tolist(),
    }


def u_chart(counts, sample_sizes) -> dict:
    """U chart (defects per unit), variable areas of opportunity."""
    c = np.asarray(counts, dtype=float).ravel()
    n = np.asarray(sample_sizes, dtype=float).ravel()
    if c.shape != n.shape or c.size == 0:
        raise ValueError("counts and sample_sizes must match, non-empty")
    if np.any(n <= 0) or np.any(c < 0):
        raise ValueError("need counts >= 0 and sample_sizes > 0")
    u_bar = float(c.sum() / n.sum())
    u_i = c / n
    sigma_i = np.sqrt(u_bar / n)
    ucl_i = u_bar + 3.0 * sigma_i
    lcl_i = np.clip(u_bar - 3.0 * sigma_i, 0.0, None)
    return {
        "kind": "U",
        "k": int(c.size),
        "u": u_i,
        "center": u_bar,
        "ucl": ucl_i,
        "lcl": lcl_i,
        "violations": np.where((u_i > ucl_i + 1e-15) |
                               (u_i < lcl_i - 1e-15))[0].tolist(),
    }


# --------------------------------------------------------------------------
# CUSUM and EWMA
# --------------------------------------------------------------------------
def cusum(values, target: float | None = None, sigma: float | None = None,
          k: float = 0.5, h: float = 4.0) -> dict:
    """Two-sided tabular CUSUM on standardized deviations.

    ``k`` and ``h`` are in sigma units (defaults: k=0.5σ slack, h=4σ
    decision interval — the standard Montgomery recommendation). When
    ``sigma`` is omitted the I-MR within-sigma (MRbar/d2(2)) is used; pass
    an explicit ``sigma`` (e.g. from capability) to reuse a fixed estimate.
    """
    v = _finite(values)
    if v.size < 2:
        raise ValueError("CUSUM needs at least two observations")
    mu = float(np.mean(v)) if target is None else float(target)
    if sigma is None:
        sigma = individuals_moving_range(v)["sigma_within"]
    sigma = float(sigma)
    if not math.isfinite(sigma) or sigma <= 0:
        raise ValueError("CUSUM needs a positive finite sigma")
    delta = (v - mu) / sigma
    s_hi = np.zeros(v.size)
    s_lo = np.zeros(v.size)
    hi = lo = 0.0
    for i, d in enumerate(delta):
        hi = max(0.0, hi + d - k)
        lo = max(0.0, lo - d - k)
        s_hi[i], s_lo[i] = hi, lo
    alarms = np.where((s_hi > h) | (s_lo > h))[0]
    return {
        "kind": "CUSUM",
        "target": mu,
        "sigma": sigma,
        "k": float(k),
        "h": float(h),
        "s_high": s_hi,
        "s_low": s_lo,
        "alarms": alarms.tolist(),
    }


def ewma(values, target: float | None = None, sigma: float | None = None,
         lam: float = 0.2, L: float = 2.7) -> dict:
    """EWMA chart with exact time-varying limits.

    ``z_i = λ·x_i + (1-λ)·z_{i-1}``, start ``z_0 = target``. Limits use the
    exact variance factor ``σ·sqrt(λ/(2-λ)·(1-(1-λ)^{2i}))`` so the first
    subgroups are not over-controlled (Montgomery eq. 9.4).
    """
    v = _finite(values)
    if v.size < 2:
        raise ValueError("EWMA needs at least two observations")
    if not (0.0 < lam <= 1.0):
        raise ValueError("lambda must be in (0, 1]")
    mu = float(np.mean(v)) if target is None else float(target)
    if sigma is None:
        sigma = individuals_moving_range(v)["sigma_within"]
    sigma = float(sigma)
    if not math.isfinite(sigma) or sigma <= 0:
        raise ValueError("EWMA needs a positive finite sigma")
    z = np.zeros(v.size)
    ucl = np.zeros(v.size)
    lcl = np.zeros(v.size)
    prev = mu
    for i, x in enumerate(v):
        prev = lam * float(x) + (1.0 - lam) * prev
        z[i] = prev
        width = L * sigma * math.sqrt(
            lam / (2.0 - lam) * (1.0 - (1.0 - lam) ** (2 * (i + 1))))
        ucl[i], lcl[i] = mu + width, mu - width
    alarms = np.where((z > ucl + 1e-12) | (z < lcl - 1e-12))[0]
    return {
        "kind": "EWMA",
        "target": mu,
        "sigma": sigma,
        "lambda": float(lam),
        "L": float(L),
        "z": z,
        "ucl": ucl,
        "lcl": lcl,
        "alarms": alarms.tolist(),
    }


# --------------------------------------------------------------------------
# Nelson rules (1984)
# --------------------------------------------------------------------------
#: rule number -> (short id, human description) for report legends
NELSON_DESCRIPTIONS: dict[int, tuple[str, str]] = {
    1: ("R1", "1 point beyond 3 sigma"),
    2: ("R2", "9 points in a row on the same side of center"),
    3: ("R3", "6 points in a row all increasing or all decreasing"),
    4: ("R4", "14 points in a row alternating up and down"),
    5: ("R5", "2 of 3 points beyond 2 sigma, same side"),
    6: ("R6", "4 of 5 points beyond 1 sigma, same side"),
    7: ("R7", "15 points in a row within 1 sigma, either side"),
    8: ("R8", "8 points in a row beyond 1 sigma, either side"),
}


def _runs_mask(mask: np.ndarray, length: int) -> list[int]:
    """Closing indices of every run of ``length`` consecutive True."""
    return [i for i in range(length - 1, mask.size)
            if mask[i - length + 1:i + 1].all()]


def _m_of_n_beyond(z: np.ndarray, m: int, n: int, zone: float) -> list[int]:
    """Windows of ``n`` points with >= ``m`` strictly beyond ``zone`` one side."""
    idx = []
    hi = z > zone
    lo = z < -zone
    for i in range(n - 1, z.size):
        if hi[i - n + 1:i + 1].sum() >= m or lo[i - n + 1:i + 1].sum() >= m:
            idx.append(i)
    return idx


def _runs_same_side_beyond(z: np.ndarray, length: int, zone: float) -> list[int]:
    """Runs of ``length`` points all strictly beyond ``zone`` on the same side.

    Strict inequality: a point exactly on the zone line (in particular a
    point exactly on center) contributes to neither side, so it breaks the
    run — matches Nelson's "on the same side of the center line".
    """
    idx = []
    hi = z > zone
    lo = z < -zone
    for i in range(length - 1, z.size):
        if hi[i - length + 1:i + 1].all() or lo[i - length + 1:i + 1].all():
            idx.append(i)
    return idx


def _m_of_n_beyond(z: np.ndarray, m: int, n: int, zone: float) -> list[int]:
    """Windows of ``n`` points with >= ``m`` beyond ``zone`` on one side.

    Nelson phrases rules 5/6 as "2 of 3" and "4 of 5"; overlapping windows
    are allowed and each closing point of a qualifying window is flagged.
    """
    idx = []
    hi = z >= zone
    lo = z <= -zone
    for i in range(n - 1, z.size):
        w_hi = hi[i - n + 1:i + 1]
        w_lo = lo[i - n + 1:i + 1]
        if w_hi.sum() >= m or w_lo.sum() >= m:
            idx.append(i)
    return idx


def nelson_rules(values, center: float, sigma: float) -> dict[int, list[int]]:
    """Detect the 8 Nelson rules on ``z = (x - center) / sigma``.

    Returns ``{rule_number: [closing indices]}``. Points flagged by several
    rules appear under each rule (JMP highlights the strongest one only at
    paint time; the data layer keeps the full attribution).
    """
    v = np.asarray(values, dtype=float).ravel()
    if not math.isfinite(sigma) or sigma <= 0:
        raise ValueError("nelson_rules needs a positive finite sigma")
    z = (v - center) / sigma
    n = z.size

    hits: dict[int, list[int]] = {}

    # R1: any single point beyond 3 sigma
    hits[1] = np.where(np.abs(z) > 3.0)[0].tolist()

    # R2: 9 same side of center
    hits[2] = _runs_same_side_beyond(z, 9, 0.0) if n >= 9 else []

    # R3: 6 in a row strictly increasing / decreasing
    hits[3] = []
    if n >= 6:
        diff = np.sign(np.diff(z))
        inc = dec = 0
        for i, s in enumerate(diff):
            inc = inc + 1 if s > 0 else 0
            dec = dec + 1 if s < 0 else 0
            if inc >= 5 or dec >= 5:      # 5 rises -> 6 points
                hits[3].append(i + 1)

    # R4: 14 in a row alternating — 13 strictly alternating diffs, i.e.
    # 12 consecutive sign reversals; the run closes on the point after the
    # last diff.
    hits[4] = []
    if n >= 14:
        diff = np.sign(np.diff(z))
        alt = 0
        for i in range(1, diff.size):
            if diff[i] != 0 and diff[i - 1] != 0 and diff[i] != diff[i - 1]:
                alt += 1
            else:
                alt = 0
            if alt >= 12:
                hits[4].append(i + 1)

    # R5: 2 of 3 beyond 2 sigma same side
    hits[5] = _m_of_n_beyond(z, 2, 3, 2.0) if n >= 3 else []

    # R6: 4 of 5 beyond 1 sigma same side
    hits[6] = _m_of_n_beyond(z, 4, 5, 1.0) if n >= 5 else []

    # R7: 15 in a row within 1 sigma (either side)
    hits[7] = _runs_mask(np.abs(z) < 1.0, 15) if n >= 15 else []

    # R8: 8 in a row beyond 1 sigma (either side, sides may mix)
    hits[8] = _runs_mask(np.abs(z) > 1.0, 8) if n >= 8 else []

    return {r: sorted(set(ixs)) for r, ixs in hits.items() if ixs}


def nelson_points(rules: dict[int, list[int]], total: int) -> dict:
    """Collapse rule hits into per-point annotations for the renderer.

    ``{ "points": [idx...], "by_point": {idx: [rule, ...]} }`` — points with
    no hit are absent from ``by_point``.
    """
    by_point: dict[int, list[int]] = {}
    for rule, idxs in rules.items():
        for i in idxs:
            by_point.setdefault(int(i), []).append(int(rule))
    return {"points": sorted(by_point), "by_point": by_point,
            "total": int(total)}
