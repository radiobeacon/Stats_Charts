"""Assessment verdicts: capability plus four independent views of normality.

Reporting only "deviates" hides the cause, so normality is broken down into
QQ fit (R2), asymmetry (skewness), tail weight (kurtosis) and which tail
actually bends away from the fitted line.
"""
from __future__ import annotations

import math

import numpy as np

from ..core.theme import LABELS
from .descriptives import Stats


def build_assessment(stats: Stats, q: np.ndarray,
                     sv: np.ndarray) -> list[tuple[str, str]]:
    """Return ordered (label, value) rows. All values are English."""
    out: list[tuple[str, str]] = []
    v = LABELS["verdict"]

    if not math.isnan(stats.cpk):
        cpk = stats.cpk
        c = LABELS["cpk"]
        level = (c["poor"] if cpk < 1.0 else
                 c["marginal"] if cpk < 1.33 else
                 c["good"] if cpk < 1.67 else c["excellent"])
        out.append((v["Cpk"], level))

    if not math.isnan(stats.r2_normal):
        r2 = stats.r2_normal
        f = LABELS["normality"]
        fit = (f["very_close"] if r2 >= 0.995 else
               f["approx"] if r2 >= 0.99 else
               f["slight"] if r2 >= 0.98 else
               f["moderate"] if r2 >= 0.95 else f["significant"])
        out.append((v["Normality"], f"{fit} ({r2:.4f})"))

    if not math.isnan(stats.skew):
        sk = stats.skew
        s = LABELS["skew"]
        if abs(sk) < 0.5:
            shape = s["near"]
        elif abs(sk) < 1.0:
            shape = s["mod_right"] if sk > 0 else s["mod_left"]
        else:
            shape = s["strong_right"] if sk > 0 else s["strong_left"]
        out.append((v["Skewness"], shape))

    if not math.isnan(stats.kurt):
        ku = stats.kurt
        k = LABELS["kurt"]
        tail = (k["heavy"] if ku > 0.5 else
                k["light"] if ku < -0.5 else k["normal"])
        out.append((v["Kurtosis"], tail))

    if stats.n > 10:
        coef = np.polyfit(q, sv, 1)
        resid = sv - np.polyval(coef, q)
        # Mean residual over the most extreme 5% at each end (not the median:
        # a few outlying balls ARE the signal here). Within 0.2 sigma is
        # treated as "on the fit line".
        k = max(3, int(stats.n * 0.05))
        tol = max(0.20 * stats.sd, 1e-9)
        lo_m, hi_m = float(resid[:k].mean()), float(resid[-k:].mean())
        d = LABELS["qq"]
        lo = d["below"] if lo_m < -tol else d["above"] if lo_m > tol else ""
        hi = d["below"] if hi_m < -tol else d["above"] if hi_m > tol else ""
        if lo and hi:
            qq = (d["both_below"] if lo == hi == d["below"] else
                  d["both_above"] if lo == hi == d["above"] else d["sshape"])
        elif lo:
            qq = d["left"].format(d=lo)
        elif hi:
            qq = d["right"].format(d=hi)
        else:
            qq = d["follow"]
        out.append((v["QQTail"], qq))

    return out
