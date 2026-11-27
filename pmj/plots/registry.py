"""Plot registry: adding a chart = adding one decorated function.

A plot has the uniform signature ``fn(ax, ctx) -> PlotResult | None``. The
context carries every precomputed value shared across plots (scores, sorted
values, axis limits, spec lines), so plots never recompute or depend on each
other's draw order.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from ..data.table import DataTable
from ..stats.descriptives import Stats


@dataclass
class PlotResult:
    plot_id: str
    meta: dict = field(default_factory=dict)


@dataclass
class PlotContext:
    table: DataTable
    stats: Stats
    values: np.ndarray
    q: np.ndarray
    sv: np.ndarray
    pad: float
    lo_lim: float
    hi_lim: float
    spec_in: list[tuple[float, str]]
    spec_out: list[tuple[float, str]]
    specs: list[tuple[float, str]]
    bins: int
    size: tuple[int, int]
    title: str | None = None
    dataset: object | None = None
    extra: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        if self.dataset is not None and getattr(self.dataset, "name", None):
            return self.dataset.name
        return self.table.name

    @property
    def unit(self) -> str:
        if self.dataset is not None:
            return getattr(self.dataset, "unit", "") or ""
        return self.table.unit


@dataclass(frozen=True)
class PlotSpec:
    id: str
    fn: Callable
    needs: frozenset[str]
    tags: frozenset[str]
    kind: str = "axes"


PLOTS: dict[str, PlotSpec] = {}


def register(pid: str, *, needs=(), tags=(), kind: str = "axes"):
    """Decorator registering a plot by id. Duplicate ids are rejected."""
    def deco(fn: Callable):
        if pid in PLOTS:
            raise ValueError(f"duplicate plot id: {pid}")
        PLOTS[pid] = PlotSpec(id=pid, fn=fn, needs=frozenset(needs),
                              tags=frozenset(tags), kind=kind)
        return fn
    return deco


def get_plot(pid: str) -> PlotSpec:
    try:
        return PLOTS[pid]
    except KeyError:
        raise KeyError(f"unknown plot id {pid!r}; registered: {sorted(PLOTS)}") from None


def available_plots(tags=()) -> list[str]:
    if not tags:
        return sorted(PLOTS)
    wanted = set(tags)
    return sorted(p.id for p in PLOTS.values() if wanted & p.tags)
