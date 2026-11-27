"""Figure export, summary CSV and the single-file processing pipeline."""
from __future__ import annotations

import csv
import io
import math
import os

from .core.config import BASE_DPI
from .data.reader import load_dataset
from .reports.distribution import build_figure
from .stats.descriptives import Stats, compute_stats

SUMMARY_COLS = ["UNIT", "N", "Mean", "StdDev", "Min", "Q1", "Median", "Q3", "Max",
                "CV%", "Skew", "Kurt", "R2_Normal", "LSL", "USL", "Cp", "Cpk"]


def save_figure(fig, out_path: str, size=(1920, 1080),
                dpi: float = BASE_DPI) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    w_px, _h_px = size
    scale = w_px / fig.get_size_inches()[0]
    fig.set_dpi(scale)
    if out_path.lower().endswith(".png"):
        # Render to memory then drop alpha: smaller, universally compatible RGB PNG.
        from PIL import Image
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=scale, facecolor="white")
        buf.seek(0)
        with Image.open(buf) as im:
            im.convert("RGB").save(out_path, format="PNG", compress_level=6,
                                   optimize=True)
    else:
        fig.savefig(out_path, dpi=scale, facecolor="white", transparent=False)
    return out_path


def write_summary(outdir: str, rows: list[tuple[str, "Stats"]]) -> str:
    """Write summary.csv (UTF-8 BOM, opens directly in Excel)."""
    sp = os.path.join(outdir, "summary.csv")
    with open(sp, "w", newline="", encoding="utf-8-sig") as fh:
        wr = csv.writer(fh)
        wr.writerow(SUMMARY_COLS)
        for name, s in rows:
            wr.writerow([
                name, s.n, f"{s.mean:.6f}", f"{s.sd:.6f}", f"{s.min:.6f}",
                f"{s.q1:.6f}", f"{s.median:.6f}", f"{s.q3:.6f}", f"{s.max:.6f}",
                f"{s.cv:.4f}", f"{s.skew:.4f}", f"{s.kurt:.4f}",
                f"{s.r2_normal:.6f}",
                "" if s.lsl is None else s.lsl,
                "" if s.usl is None else s.usl,
                "" if math.isnan(s.cp) else f"{s.cp:.4f}",
                "" if math.isnan(s.cpk) else f"{s.cpk:.4f}"])
    return sp


def process_one(csv_path: str, out_path: str, size=(1920, 1080), column=None,
                lsl=None, usl=None, bins=None, title=None, dpi=BASE_DPI,
                fig=None, extras=None) -> tuple[str, Stats]:
    ds = load_dataset(csv_path, column)
    st = compute_stats(ds.values, lsl, usl)
    reuse = fig is not None
    f = build_figure(ds, st, size=size, bins=bins, title=title, fig=fig,
                     extras=extras)
    save_figure(f, out_path, size=size, dpi=dpi)
    if not reuse:
        import matplotlib.pyplot as plt
        plt.close(f)
    return out_path, st
