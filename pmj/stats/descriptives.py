"""Descriptive statistics, quantiles and capability indices."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .distributions import normal_scores, t_ppf


@dataclass
class Stats:
    n: int
    mean: float
    sd: float
    se: float
    var: float
    min: float
    q1: float
    median: float
    q3: float
    max: float
    skew: float
    kurt: float
    ci_lo: float
    ci_hi: float
    lsl: float | None = None
    usl: float | None = None
    r2_normal: float = float("nan")

    @property
    def cv(self) -> float:
        return 100.0 * self.sd / self.mean if self.mean else float("nan")

    @property
    def cp(self) -> float:
        if self.lsl is None or self.usl is None or self.sd <= 0:
            return float("nan")
        return (self.usl - self.lsl) / (6.0 * self.sd)

    @property
    def cpk(self) -> float:
        if self.sd <= 0:
            return float("nan")
        cands = []
        if self.usl is not None:
            cands.append((self.usl - self.mean) / (3.0 * self.sd))
        if self.lsl is not None:
            cands.append((self.mean - self.lsl) / (3.0 * self.sd))
        return min(cands) if cands else float("nan")


QUANTILE_PCTS = [0, 0.5, 2.5, 10, 25, 50, 75, 90, 97.5, 99.5, 100]

# JMP / Minitab quantile convention: Type 6 (Weibull), plotting position
# p_k = k/(n+1), i.e. numpy method="weibull" with h = (n+1)p clamped to
# [1, n] so 0% and 100% land on min/max. Verified point-for-point against real
# JMP 16 (see tests/jmp_ref and the ROADMAP): all eleven report percentiles
# match to ~1e-14. The former numpy "linear" (Type 7) axis was only correct at
# the median, so this is a correctness fix, not a cosmetic change.
Q_METHOD = "weibull"


def pctile(v: np.ndarray, p: float | list[float]):
    """Quantile(s) under the single project-wide JMP convention (Type 6)."""
    return np.percentile(v, p, method=Q_METHOD)


def compute_stats(v: np.ndarray, lsl=None, usl=None) -> Stats:
    n = int(v.size)
    mean = float(np.mean(v))
    sd = float(np.std(v, ddof=1)) if n > 1 else float("nan")
    var = sd ** 2 if n > 1 else float("nan")
    se = sd / math.sqrt(n) if n > 1 else float("nan")
    if n > 1 and not math.isnan(se):
        tq = t_ppf(0.975, n - 1)
        ci_lo, ci_hi = mean - tq * se, mean + tq * se
    else:
        ci_lo = ci_hi = float("nan")
    q1, med, q3 = pctile(v, [25, 50, 75])
    # JMP uses sample-corrected G1 / G2.
    if n > 2 and sd > 0:
        d = v - mean
        m2 = np.mean(d ** 2)
        m3 = np.mean(d ** 3)
        m4 = np.mean(d ** 4)
        g1 = m3 / m2 ** 1.5 if m2 > 0 else 0.0
        g2 = m4 / m2 ** 2 - 3.0 if m2 > 0 else 0.0
        skew = math.sqrt(n * (n - 1)) / (n - 2) * g1 if n > 3 else g1
        kurt = (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * g2 + 6) if n > 4 else g2
    else:
        skew = kurt = float("nan")
    if n > 2:
        q = normal_scores(n)
        sv = np.sort(v)
        coef = np.polyfit(q, sv, 1)
        fit = np.polyval(coef, q)
        ss_res = float(np.sum((sv - fit) ** 2))
        ss_tot = float(np.sum((sv - sv.mean()) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    else:
        r2 = float("nan")
    return Stats(n=n, mean=mean, sd=sd, se=se, var=var,
                 min=float(v.min()), q1=float(q1), median=float(med), q3=float(q3),
                 max=float(v.max()), skew=float(skew), kurt=float(kurt),
                 ci_lo=float(ci_lo), ci_hi=float(ci_hi),
                 lsl=lsl, usl=usl, r2_normal=r2)


def compute_quantiles(v: np.ndarray) -> list[tuple[float, float]]:
    """The report percentile table under the single Type 6 (weibull) rule.

    0% / 100% clamp to min / max through ``pctile`` itself, so no special
    casing is needed here anymore.
    """
    return [(p, float(pctile(v, p))) for p in QUANTILE_PCTS]
