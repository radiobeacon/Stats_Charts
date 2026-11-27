"""CSV ingestion with the original tolerance (BOM, encodings, dialects, blanks)."""
from __future__ import annotations

import csv
import os

import numpy as np

from .table import DataTable, Dataset, SpecLimits

VALUE_ALIASES = ("ball_value", "ball value", "ballvalue", "value", "height", "bh", "z")

# Roles discovered automatically from well-known column names.
_ROLE_CANDIDATES = (
    ("X", "coord_x"),
    ("Y", "coord_y"),
    ("UNIT #", "group"),
    ("UNIT", "group"),
    ("Ball ID", "label"),
    ("BALL ID", "label"),
)
_UNIT_KEYS = ("UNIT #", "UNIT", "Unit")


def _sniff_dialect(sample: str):
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t")
    except Exception:
        return csv.excel


def read_csv_table(path: str) -> tuple[list[str], list[list[str]]]:
    """Read a CSV, handling BOM and Chinese encodings."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "cp950", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover
        raise ValueError(f"\u65e0\u6cd5\u89e3\u7801\u6587\u4ef6: {path}")

    if not text.strip():
        return [], []
    dialect = _sniff_dialect(text[:4096])
    rows = [r for r in csv.reader(text.splitlines(), dialect)
            if any(c.strip() for c in r)]
    if not rows:
        return [], []
    header = [" ".join(c.split()).strip() if c else "" for c in rows[0]]
    if all(_is_number(c) for c in header if c.strip()):
        header = [f"Col{i + 1}" for i in range(len(header))]
        body = rows
    else:
        body = rows[1:]
    return header, body


def _is_number(s: str) -> bool:
    try:
        float(str(s).replace(",", "").strip())
        return True
    except Exception:
        return False


def pick_value_column(header: list[str], body: list[list[str]]) -> str:
    """Prefer BALL_VALUE, then any value-like name, then the most numeric column."""
    lower = [h.lower() for h in header]
    for alias in VALUE_ALIASES:
        for i, h in enumerate(lower):
            if h == alias:
                return header[i]
    for alias in VALUE_ALIASES:
        for i, h in enumerate(lower):
            if alias in h:
                return header[i]
    best, best_rate = (header[0] if header else ""), -1.0
    for i, h in enumerate(header):
        vals = [_is_number(r[i]) for r in body[:200] if i < len(r)]
        if vals:
            rate = sum(vals) / len(vals)
            if rate > best_rate:
                best, best_rate = header[i], rate
    return best


def find_csvs(input_path: str) -> list[str]:
    if os.path.isfile(input_path):
        return [input_path]
    if os.path.isdir(input_path):
        out = []
        for root, _dirs, files in os.walk(input_path):
            for f in sorted(files):
                if f.lower().endswith((".csv", ".txt", ".tsv")):
                    out.append(os.path.join(root, f))
        return sorted(out)
    raise FileNotFoundError(input_path)


def _cell(row: list[str], i: int) -> str:
    return str(row[i]).strip() if i < len(row) else ""


def load_table(path: str, column: str | None = None,
               spec: SpecLimits | None = None) -> DataTable:
    """Parse a CSV into a full column-oriented table.

    Every column is aligned to the rows where the Y column parses as a number,
    so ``coords`` can be used directly against ``values`` in later phases.
    """
    header, body = read_csv_table(path)
    if not header:
        raise ValueError("\u6587\u4ef6\u4e3a\u7a7a")
    y_col = column if (column and column in header) else pick_value_column(header, body)
    if y_col not in header:
        raise ValueError(f"\u627e\u4e0d\u5230\u5217: {y_col}")
    idx = header.index(y_col)

    valid: list[list[str]] = []
    y_values: list[float] = []
    for r in body:
        s = _cell(r, idx).replace(",", "")
        if not s:
            continue
        try:
            y_values.append(float(s))
        except ValueError:
            continue
        valid.append(r)
    if not y_values:
        raise ValueError(f"\u5217 [{y_col}] \u4e2d\u6ca1\u6709\u53ef\u89e3\u6790\u7684\u6570\u503c")

    numeric: dict[str, np.ndarray] = {}
    text: dict[str, list[str]] = {}
    for i, h in enumerate(header):
        text[h] = [_cell(r, i) for r in valid]
        if i == idx:
            numeric[h] = np.asarray(y_values, dtype=float)
        else:
            parsed = []
            for r in valid:
                s = _cell(r, i).replace(",", "")
                try:
                    parsed.append(float(s))
                except ValueError:
                    parsed.append(float("nan"))
            numeric[h] = np.asarray(parsed, dtype=float)

    roles = {"y": y_col}
    coords: dict[str, object] = {}
    for candidate, role in _ROLE_CANDIDATES:
        if candidate in header and candidate != y_col and role not in roles:
            roles[role] = candidate
    for key in ("coord_x", "coord_y"):
        col = roles.get(key)
        if col:
            arr = numeric.get(col)
            coords[key] = arr if arr is not None else text.get(col, [])
    if roles.get("label"):
        coords["label"] = text.get(roles["label"], [])

    unit = ""
    for key in _UNIT_KEYS:
        if key in header:
            j = header.index(key)
            unit = next((r[j] for r in body if j < len(r) and r[j].strip()), "")
            break

    return DataTable(path=path, header=header, rows=valid, numeric=numeric,
                     text=text, roles=roles, coords=coords,
                     spec=spec or SpecLimits(), n_raw=len(body), unit=unit)


def load_dataset(path: str, column: str | None = None) -> Dataset:
    """Backward-compatible loader: returns the legacy ``Dataset`` view."""
    t = load_table(path, column)
    return Dataset(path=t.path, values=t.values, column=t.y_column,
                   n_raw=t.n_raw, unit=t.unit, table=t)
