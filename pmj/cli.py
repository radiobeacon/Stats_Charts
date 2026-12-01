"""Command line entry point and fatal-error handling."""
from __future__ import annotations

import argparse
import os
import sys
import traceback

from .core.config import BASE_DPI, error_log_path, parse_size
from .core.theme import setup_fonts as _setup_fonts
from .data.reader import find_csvs
from .gui import run_gui
from .output import process_one, write_summary
from .reports.extras import resolve_extras


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="JMP 风格 Distribution 报表：直方图 + Normal Quantile Plot → 1/4K 图片")
    ap.add_argument("-i", "--input", help="CSV 文件或目录")
    ap.add_argument("-o", "--output", help="输出图片路径 或 输出目录")
    ap.add_argument("-c", "--column", default=None, help="数值列名（默认自动识别 Ball_Value）")
    ap.add_argument("--lsl", type=float, default=None, help="下规格限")
    ap.add_argument("--usl", type=float, default=None, help="上规格限")
    ap.add_argument("--bins", type=int, default=None, help="直方图分箱数（默认自动）")
    ap.add_argument("--size", default="1/4K", help="1/4K | 4K | 1920x1080 ...")
    ap.add_argument("--batch", action="store_true", help="输入为目录时批量处理")
    ap.add_argument("--dashboard", action="store_true",
                    help="批量处理结束后追加多单元看板 dashboard.png + dashboard_summary.csv")
    ap.add_argument("--dashboard-only", action="store_true",
                    help="只生成多单元看板，跳过单单元图片与 summary.csv（隐含 --dashboard）")
    ap.add_argument("--spc", action="store_true",
                    help="为每个输入 CSV 追加 SPC 控制图 {name}_spc.png（I-MR + CUSUM + EWMA + Nelson 判异）")
    ap.add_argument("--title", default=None, help="自定义标题")
    ap.add_argument("--extras", default=None,
                    help="扩展报表项，逗号分隔：boxplot,cdf,probability,ad_p,"
                         "ppk,tolerance,fit_all,all；默认全部开启；none / off 关闭")
    ap.add_argument("--no-extras", action="store_true",
                    help="关闭全部扩展报表项，回到经典 3 图型（不需要 scipy）")
    # 允许把 CSV / 文件夹直接拖到 exe 图标上启动（位置参数，可多个）
    ap.add_argument("paths", nargs="*", help="拖放的文件或目录（等同 GUI 载入）")
    args = ap.parse_args(argv)
    if args.no_extras and args.extras is not None:
        print("--no-extras 与 --extras 不能同时使用", file=sys.stderr)
        return 2
    try:
        extras = () if args.no_extras else resolve_extras(args.extras)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2

    if not args.input:
        dropped = [p for p in (args.paths or []) if os.path.exists(p)]
        run_gui(dropped if dropped else None)
        return 0

    size = parse_size(args.size)
    try:
        files = find_csvs(args.input)
    except FileNotFoundError:
        print(f"输入路径不存在: {args.input}", file=sys.stderr)
        return 2
    if not files:
        print("没有找到 CSV 文件", file=sys.stderr)
        return 2

    is_batch = (args.batch or args.dashboard or args.dashboard_only
                or os.path.isdir(args.input) or len(files) > 1)
    if is_batch:
        outdir = args.output or os.path.join(
            os.path.abspath(args.input if os.path.isdir(args.input)
                            else os.path.dirname(args.input)), "dist_out")
        os.makedirs(outdir, exist_ok=True)
        import matplotlib
        matplotlib.use("Agg")
        _setup_fonts()
        rows = []
        if not args.dashboard_only:
            import matplotlib.pyplot as plt
            shared = plt.figure(figsize=(size[0] / BASE_DPI, size[1] / BASE_DPI),
                                dpi=BASE_DPI)
            for i, f in enumerate(files, 1):
                name = os.path.splitext(os.path.basename(f))[0]
                try:
                    out, st = process_one(f, os.path.join(outdir, f"{name}_dist.png"),
                                          size=size, column=args.column, lsl=args.lsl,
                                          usl=args.usl, bins=args.bins, fig=shared,
                                          extras=extras)
                    rows.append((name, st))
                    print(f"[{i}/{len(files)}] {name}  N={st.n}  Mean={st.mean:.4f}  "
                          f"SD={st.sd:.4f}  Cpk={st.cpk:.3f}")
                    if args.spc:
                        _run_spc(f, outdir, size, args)
                except Exception as e:
                    print(f"[{i}/{len(files)}] FAIL {name}: {e}", file=sys.stderr)
            plt.close(shared)
            if rows:
                sp = write_summary(outdir, rows)
                print(f"summary -> {sp}")
        if args.dashboard or args.dashboard_only:
            rc = _run_dashboard(files, outdir, size, args)
            if rc != 0:
                return rc
        if not args.dashboard_only:
            print(f"done: {len(rows)}/{len(files)} -> {outdir}")
    else:
        out = args.output or os.path.splitext(files[0])[0] + "_dist.png"
        if os.path.isdir(out):
            out = os.path.join(out, os.path.splitext(os.path.basename(files[0]))[0] + "_dist.png")
        out, st = process_one(files[0], out, size=size, column=args.column,
                              lsl=args.lsl, usl=args.usl, bins=args.bins,
                              title=args.title, extras=extras)
        print(f"N={st.n}  Mean={st.mean:.4f}  SD={st.sd:.4f}  Min={st.min:.3f}  "
              f"Max={st.max:.3f}  Cpk={st.cpk:.3f}  R2={st.r2_normal:.5f}")
        print(f"out -> {out}  ({size[0]}x{size[1]})")
        if args.spc:
            _run_spc(files[0], os.path.dirname(out) or ".", size, args)
    return 0


def _run_spc(path, outdir, size, args) -> int:
    """Phase 2B: one SPC page (I-MR + CUSUM + EWMA) for one unit CSV."""
    from .data.reader import load_table
    from .reports.spc_report import generate_spc

    name = os.path.splitext(os.path.basename(path))[0]
    try:
        t = load_table(path, args.column)
        res = generate_spc(t.values, outdir, name=name, size=size)
    except Exception as e:
        print(f"spc skip {name}: {e}", file=sys.stderr)
        return 1
    rules = ",".join(f"R{r}" for r in res["rules_hit"]) or "none"
    print(f"spc -> {res['png']}  (n={res['n']}, sigma_within="
          f"{res['sigma_within']:.4f}, violations={len(res['violation_points'])}"
          f"{', rules ' + rules if res['rules_hit'] else ''})")
    return 0


def _run_dashboard(files, outdir, size, args) -> int:
    """Phase 2A: aggregate every unit CSV into the one-page dashboard."""
    from .reports.dashboard import generate_dashboard
    from .stats.aggregate import load_units

    try:
        recs = load_units(args.input, column=args.column,
                          lsl=args.lsl, usl=args.usl,
                          on_error=lambda p, e: print(
                              f"dashboard skip {os.path.basename(p)}: {e}",
                              file=sys.stderr))
    except Exception as e:
        print(f"dashboard failed: {e}", file=sys.stderr)
        return 1
    if not recs:
        print("dashboard: 没有可解析的单元 CSV", file=sys.stderr)
        return 1
    res = generate_dashboard(recs, outdir, size=size,
                             title=args.title if args.title else None)
    s = res["summary"]
    print(f"dashboard -> {res['png']}  ({s['units']} units, {s['obs']} obs, "
          f"Cpk {s['cpk_min']:.3f}~{s['cpk_max']:.3f}, OOS {s['obs_oos']})")
    print(f"dashboard summary -> {res['csv']}")
    return 0


def _fatal_dialog(msg: str) -> None:
    """windowed（无控制台）模式下出错时，用弹窗告知用户而不是静默退出。"""
    text = msg
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("程序出错", text[:1200])
        r.destroy()
        return
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text[:1200], "程序出错", 0x10)
    except Exception:
        print(text, file=sys.stderr)



def run() -> int:
    """Program entry. GUI mode (double-click / drag-drop) gets an error dialog;
    CLI mode only returns an exit code so batch scripts never hang."""
    _gui_mode = not any(a in ("-i", "--input") or a.startswith("--input=")
                        for a in sys.argv[1:])
    try:
        return main()
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        try:
            import datetime
            with open(error_log_path(), "a", encoding="utf-8") as fh:
                fh.write(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
                fh.write(tb)
        except Exception:
            pass
        if _gui_mode:
            _fatal_dialog(tb)
        else:
            print(tb, file=sys.stderr)
        return 1
