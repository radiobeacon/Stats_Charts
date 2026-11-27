"""Data model: column-oriented table with roles, coordinates and spec limits.

Phase 0 keeps the legacy ``Dataset`` shape intact (values/column/name/unit)
while attaching a full ``DataTable``. Later phases consume ``coords`` for
wafer/strip maps and ``roles`` for grouping/time analyses without re-reading
or re-parsing the CSV.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class SpecLimits:
    lsl: float | None = None
    usl: float | None = None
    target: float | None = None

    def override(self, lsl=None, usl=None, target=None) -> "SpecLimits":
        """CLI/GUI values take precedence over spec limits stored on the table."""
        return SpecLimits(
            lsl=self.lsl if lsl is None else lsl,
            usl=self.usl if usl is None else usl,
            target=self.target if target is None else target,
        )


@dataclass
class DataTable:
    path: str
    header: list[str]
    rows: list[list[str]]
    numeric: dict[str, np.ndarray] = field(default_factory=dict)
    text: dict[str, list[str]] = field(default_factory=dict)
    roles: dict[str, str] = field(default_factory=dict)
    coords: dict[str, object] = field(default_factory=dict)
    spec: SpecLimits = field(default_factory=SpecLimits)
    n_raw: int = 0
    unit: str = ""

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def y_column(self) -> str:
        return self.roles.get("y", "")

    @property
    def values(self) -> np.ndarray:
        return self.numeric[self.y_column]

    @property
    def n(self) -> int:
        return int(self.values.size)

    def column(self, name: str) -> np.ndarray | list[str] | None:
        return self.numeric.get(name) or self.text.get(name)


@dataclass
class Dataset:
    """Legacy view kept for 100% API compatibility with the original script."""
    path: str
    values: np.ndarray
    column: str
    n_raw: int = 0
    unit: str = ""
    table: DataTable | None = None

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]
