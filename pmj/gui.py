"""Desktop GUI (Chinese). Body kept verbatim from the legacy single-file build.

Only the imports changed: business functions now come from the pmj package.
The exported figure stays fully English; the GUI stays Chinese.
"""
from __future__ import annotations

import math
import os
import sys

from .core.config import BASE_DPI, load_config, parse_size, save_config
from .core.theme import setup_fonts as _setup_fonts
from .data.reader import (find_csvs, load_dataset, pick_value_column,
                          read_csv_table)
from .output import process_one, write_summary
from .reports.distribution import build_figure
from .stats.descriptives import compute_stats


def _enable_high_dpi() -> None:
    """Windows high-DPI awareness, avoids a blurry stretched interface."""
    if os.name != "nt":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def run_gui(initial=None) -> None:
    """initial: 单个路径，或路径列表（来自拖放 / 命令行）。"""
    import threading
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import filedialog, messagebox, ttk

    _enable_high_dpi()

    root = tk.Tk()
    root.title("JMP 风格分布报表  ·  Histogram + Normal Quantile Plot")
    root.minsize(1180, 760)

    # 依屏幕尺寸给一个合适初始大小
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    win_w = min(1560, int(sw * 0.88))
    win_h = min(960, int(sh * 0.88))
    root.geometry(f"{win_w}x{win_h}+{(sw - win_w) // 2}+{max(0, (sh - win_h) // 2 - 20)}")

    BG, CARD, ACC = "#eef0f4", "#ffffff", "#1f5fa8"
    INK, MUT, LINE = "#1b2027", "#6b7481", "#c9d0d8"
    ui_font = "Microsoft YaHei UI"

    try:
        tkfont.nametofont("TkDefaultFont").configure(family=ui_font, size=9)
        tkfont.nametofont("TkTextFont").configure(family=ui_font, size=9)
    except Exception:
        pass

    root.configure(bg=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=INK, font=(ui_font, 9))
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=CARD)
    st.configure("TLabel", background=BG, foreground=INK)
    st.configure("Card.TLabel", background=CARD, foreground=INK)
    st.configure("Hdr.TLabel", background=BG, foreground="#12233b",
                 font=(ui_font, 13, "bold"))
    st.configure("Sub.TLabel", background=BG, foreground=MUT, font=(ui_font, 8))
    st.configure("Hint.TLabel", background=CARD, foreground=MUT, font=(ui_font, 8))
    st.configure("Sec.TLabel", background=CARD, foreground="#12233b",
                 font=(ui_font, 9, "bold"))
    st.configure("TButton", padding=(9, 5), background="#f7f8fa")
    st.map("TButton", background=[("active", "#e6ebf2")])
    st.configure("Accent.TButton", font=(ui_font, 10, "bold"),
                 background=ACC, foreground="white", padding=(10, 8))
    st.map("Accent.TButton", background=[("active", "#17497f"),
                                         ("disabled", "#9fb2c9")])
    st.configure("TEntry", fieldbackground="white")
    st.configure("TCombobox", fieldbackground="white")
    st.configure("TCheckbutton", background=CARD)
    st.configure("TRadiobutton", background=CARD)
    st.configure("TLabelframe", background=BG, relief="flat")
    st.configure("TProgressbar", background=ACC, troughcolor="#dde3ea",
                 thickness=12, borderwidth=0)
    st.configure("Treeview", background="white", fieldbackground="white",
                 rowheight=21, font=(ui_font, 8), borderwidth=0)
    st.configure("Treeview.Heading", font=(ui_font, 8, "bold"),
                 background="#e9edf3", relief="flat")

    cfg = load_config()

    # ---------------- 布局骨架 ----------------
    outer = ttk.Frame(root, padding=(14, 10, 14, 12))
    outer.pack(fill="both", expand=True)

    topbar = ttk.Frame(outer)
    topbar.pack(fill="x")
    ttk.Label(topbar, text="分布报表生成器", style="Hdr.TLabel").pack(side="left")
    ttk.Label(topbar, text="   Ball_Value → 直方图 + QQ + 箱线图 + CDF + 统计表 → 定尺寸 PNG",
              style="Sub.TLabel").pack(side="left", pady=(3, 0))

    body = ttk.Frame(outer)
    body.pack(fill="both", expand=True, pady=(8, 0))

    left = ttk.Frame(body, width=388)
    left.pack(side="left", fill="y")
    left.pack_propagate(False)
    right = ttk.Frame(body)
    right.pack(side="left", fill="both", expand=True, padx=(12, 0))

    def card(parent, title):
        box = tk.Frame(parent, bg=CARD, highlightbackground=LINE,
                       highlightthickness=1, bd=0)
        box.pack(fill="x", pady=(0, 8))
        tk.Label(box, text=title, bg=CARD, fg="#12233b",
                 font=(ui_font, 9, "bold"), anchor="w").pack(
            fill="x", padx=10, pady=(8, 4))
        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="x", padx=10, pady=(0, 10))
        return inner

    # ---------------- 数据源 ----------------
    c_src = card(left, "1  选择数据")
    var_summary = tk.StringVar(value="尚未选择文件")
    tk.Label(c_src, textvariable=var_summary, bg=CARD, fg=MUT,
             font=(ui_font, 8), anchor="w", justify="left").pack(fill="x")

    btns = tk.Frame(c_src, bg=CARD)
    btns.pack(fill="x", pady=(6, 6))

    def flat_btn(parent, text, cmd, accent=False, width=None):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", bd=0,
                      bg=ACC if accent else "#eaeef4",
                      fg="white" if accent else INK,
                      activebackground="#17497f" if accent else "#dde4ed",
                      activeforeground="white" if accent else INK,
                      font=(ui_font, 9, "bold" if accent else "normal"),
                      cursor="hand2", padx=10, pady=6, takefocus=0,
                      width=width if width else 0)
        b.pack(side="left", padx=(0, 6))
        return b

    listbox_frame = tk.Frame(c_src, bg="white", highlightbackground=LINE,
                             highlightthickness=1)
    lb = tk.Listbox(listbox_frame, height=8, bg="white", fg=INK, bd=0,
                    highlightthickness=0, activestyle="none",
                    selectbackground="#cfe0f5", selectforeground=INK,
                    font=(ui_font, 8), exportselection=False)
    lb_sb = ttk.Scrollbar(listbox_frame, orient="vertical", command=lb.yview)
    lb.configure(yscrollcommand=lb_sb.set)
    lb.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)
    lb_sb.pack(side="right", fill="y")

    var_col = tk.StringVar()
    var_lsl = tk.StringVar(value=str(cfg.get("lsl", "")))
    var_usl = tk.StringVar(value=str(cfg.get("usl", "")))
    var_bins = tk.StringVar(value=str(cfg.get("bins", "auto")))
    var_size = tk.StringVar(value=cfg.get("size", "1/4K"))
    var_outdir = tk.StringVar(value="")
    var_auto_out = tk.BooleanVar(value=bool(cfg.get("auto_out", True)))
    var_summary_csv = tk.BooleanVar(value=bool(cfg.get("summary_csv", True)))
    var_extras = tk.BooleanVar(value=bool(cfg.get("extras", True)))

    def refresh_summary():
        files = state["files"]
        if not files:
            var_summary.set("尚未选择文件")
        elif len(files) == 1:
            var_summary.set(f"1 个文件：{os.path.basename(files[0])}")
        else:
            var_summary.set(f"{len(files)} 个文件（{state['src_kind']}）")
        state["busy"] = state.get("busy", False)

    def set_files(files, kind="文件"):
        state["files"] = files
        state["src_kind"] = kind
        lb.delete(0, "end")
        for f in files:
            lb.insert("end", "  " + os.path.basename(f))
        refresh_summary()
        if files:
            if len(files) == 1:
                auto_out_dir(files[0])
            detect_columns(files[0])
            if lb.size():
                lb.selection_set(0)
        toggle_buttons()

    def auto_out_dir(sample: str):
        if not var_auto_out.get():
            return
        base = (os.path.dirname(os.path.abspath(sample)) if os.path.isfile(sample)
                else os.path.abspath(sample))
        var_outdir.set(os.path.join(base, "dist_out"))

    def detect_columns(sample: str):
        try:
            header, body = read_csv_table(sample)
            cbo_col["values"] = header
            var_col.set(pick_value_column(header, body))
        except Exception:
            cbo_col["values"] = []
            var_col.set("")

    def choose_files():
        paths = filedialog.askopenfilenames(
            title="选择 CSV 文件（可按住 Ctrl / Shift 多选）",
            filetypes=[("CSV / 文本", "*.csv *.txt *.tsv"), ("所有文件", "*.*")])
        if paths:
            set_files([p for p in paths], "多选文件")

    def choose_dir():
        p = filedialog.askdirectory(title="选择包含 CSV 的文件夹（含子目录）")
        if not p:
            return
        files = find_csvs(p)
        if not files:
            messagebox.showwarning("提示", f"该目录下没有找到 CSV：\n{p}")
            return
        set_files(files, "目录递归")

    def clear_files():
        state["files"] = []
        state["src_kind"] = ""
        lb.delete(0, "end")
        refresh_summary()
        toggle_buttons()

    flat_btn(btns, "选择文件", choose_files)
    flat_btn(btns, "选择目录", choose_dir)
    flat_btn(btns, "清空", clear_files)

    listbox_frame.pack(fill="x", pady=(0, 6))

    col_row = tk.Frame(c_src, bg=CARD)
    col_row.pack(fill="x")
    tk.Label(col_row, text="数值列", bg=CARD, fg=MUT, font=(ui_font, 8),
             width=6, anchor="w").pack(side="left")
    cbo_col = ttk.Combobox(col_row, textvariable=var_col, width=16,
                           state="readonly", font=(ui_font, 8))
    cbo_col.pack(side="left", fill="x", expand=True)
    tk.Label(c_src, text="默认自动识别 Ball_Value，可按需改列", bg=CARD, fg=MUT,
             font=(ui_font, 8), anchor="w").pack(fill="x", pady=(4, 0))

    # ---------------- 规格限 / 分箱 ----------------
    c_spec = card(left, "2  规格限与分箱")
    g = tk.Frame(c_spec, bg=CARD)
    g.pack(fill="x")
    tk.Label(g, text="LSL", bg=CARD, fg=INK, width=4, anchor="w").grid(
        row=0, column=0, sticky="w")
    ttk.Entry(g, textvariable=var_lsl, width=8).grid(row=0, column=1, padx=(0, 10))
    tk.Label(g, text="USL", bg=CARD, fg=INK, width=4, anchor="w").grid(
        row=0, column=2, sticky="w")
    ttk.Entry(g, textvariable=var_usl, width=8).grid(row=0, column=3)
    g2 = tk.Frame(c_spec, bg=CARD)
    g2.pack(fill="x", pady=(6, 0))
    tk.Label(g2, text="Bins", bg=CARD, fg=INK, width=4, anchor="w").grid(
        row=0, column=0, sticky="w")
    ttk.Entry(g2, textvariable=var_bins, width=8).grid(row=0, column=1, padx=(0, 10))
    tk.Label(g2, text="auto = 自动", bg=CARD, fg=MUT, font=(ui_font, 8),
             anchor="w").grid(row=0, column=2, columnspan=2, sticky="w")
    tk.Label(c_spec, text="不填 LSL/USL 则不计算 Cp / Cpk", bg=CARD, fg=MUT,
             font=(ui_font, 8), anchor="w").pack(fill="x", pady=(6, 0))

    # ---------------- 输出 ----------------
    c_out = card(left, "3  输出")
    o1 = tk.Frame(c_out, bg=CARD)
    o1.pack(fill="x")
    tk.Label(o1, text="尺寸", bg=CARD, fg=INK, width=4, anchor="w").pack(side="left")
    cbo_size = ttk.Combobox(o1, textvariable=var_size, width=12, state="readonly",
                            values=["1/4K", "4K", "1280x720", "1600x900", "1920x1080",
                                    "2560x1440", "3840x2160"], font=(ui_font, 8))
    cbo_size.pack(side="left")
    tk.Label(o1, text="  1/4K=1920×1080", bg=CARD, fg=MUT,
             font=(ui_font, 8)).pack(side="left")

    o2 = tk.Frame(c_out, bg=CARD)
    o2.pack(fill="x", pady=(6, 0))
    ttk.Entry(o2, textvariable=var_outdir, width=22).pack(
        side="left", fill="x", expand=True)

    def choose_outdir():
        p = filedialog.askdirectory(title="选择输出目录")
        if p:
            var_auto_out.set(False)
            var_outdir.set(p)

    flat_btn(o2, "…", choose_outdir, width=2)

    # 用原生 Checkbutton：clam 主题会把选中态画成黑色叉号，容易误读为“未选”
    def card_check(parent, text, var):
        cb = tk.Checkbutton(parent, text=text, variable=var, bg=CARD, fg=INK,
                            activebackground=CARD, activeforeground=INK,
                            selectcolor="white", bd=0, highlightthickness=0,
                            font=(ui_font, 9), anchor="w", cursor="hand2",
                            padx=0, pady=2)
        cb.pack(anchor="w", fill="x")
        return cb

    card_check(c_out, "自动在源文件旁建 dist_out 目录", var_auto_out)
    card_check(c_out, "批量时输出 summary.csv 汇总表", var_summary_csv)
    card_check(c_out, "扩展报表：箱线图 / CDF / 概率图 / 容差区间 / Fit All", var_extras)
    tk.Label(c_out, text="含 AD 正态性、Pp·Ppk 与 95%/99% 容差区间行；关闭则回到经典 3 图型。"
                         "扩展项需要 scipy（交付 exe 已内置）",
             bg=CARD, fg=MUT, font=(ui_font, 8), anchor="w", wraplength=352,
             justify="left").pack(fill="x")

    # ---------------- 操作 ----------------
    act = tk.Frame(left, bg=BG)
    act.pack(fill="x", pady=(2, 6))
    btn_prev = tk.Button(act, text="预览选中项", command=lambda: do_preview(),
                         relief="flat", bd=0, bg="#4a7ab7", fg="white",
                         activebackground="#3b669c", activeforeground="white",
                         font=(ui_font, 9, "bold"), cursor="hand2", pady=7,
                         takefocus=0)
    btn_prev.pack(fill="x", pady=(0, 6))
    btn_run = tk.Button(act, text="生成全部图片", command=lambda: do_export(),
                        relief="flat", bd=0, bg=ACC, fg="white",
                        activebackground="#17497f", activeforeground="white",
                        font=(ui_font, 10, "bold"), cursor="hand2", pady=8, takefocus=0)
    btn_run.pack(fill="x")

    prog = ttk.Progressbar(left, mode="determinate", maximum=100)
    prog.pack(fill="x", pady=(8, 3))
    var_status = tk.StringVar(value="就绪")
    tk.Label(left, textvariable=var_status, bg=BG, fg=MUT, font=(ui_font, 8),
             anchor="w").pack(fill="x")

    # ---------------- 日志 ----------------
    log_box = tk.Frame(left, bg=CARD, highlightbackground=LINE, highlightthickness=1)
    log_box.pack(fill="both", expand=True, pady=(8, 0))
    txt_log = tk.Text(log_box, height=5, bd=0, bg="#fbfcfd", fg="#39424e",
                      font=("Consolas", 8), wrap="word", highlightthickness=0,
                      padx=8, pady=6)
    txt_log.pack(fill="both", expand=True)
    lb_sb2 = ttk.Scrollbar(log_box, orient="vertical", command=txt_log.yview)
    txt_log.configure(yscrollcommand=lb_sb2.set)

    # ---------------- 右侧预览区 ----------------
    panel = tk.Frame(right, bg=CARD, highlightbackground=LINE, highlightthickness=1)
    panel.pack(fill="both", expand=True)
    hint = tk.Label(panel, text="选择文件后可预览\n\n支持：单个 CSV、多选文件、整个目录（递归）\n"
                                "也可以把 CSV 或文件夹直接拖到 exe 图标上启动",
                    bg=CARD, fg="#9aa4b0", font=(ui_font, 11), justify="center")
    hint.pack(fill="both", expand=True)

    state = {"files": [], "src_kind": "", "busy": False, "cancel": False,
             "fig": None, "canvas": None, "img": None}

    def log(msg: str):
        txt_log.insert("end", msg + "\n")
        txt_log.see("end")

    def toggle_buttons():
        busy = state["busy"]
        has = bool(state["files"])
        btn_run.configure(state="normal" if (has and not busy) else "disabled")
        btn_prev.configure(state="normal" if (has and not busy) else "disabled")
        if busy:
            btn_run.configure(text="生成中…（点击无效果）")

    def get_params():
        try:
            size = parse_size(var_size.get())
        except Exception as e:
            raise ValueError(f"尺寸无效：{e}")
        a, b = var_lsl.get().strip(), var_usl.get().strip()
        try:
            lsl = float(a) if a else None
            usl = float(b) if b else None
        except ValueError:
            raise ValueError("LSL / USL 必须是数字")
        if lsl is not None and usl is not None and lsl >= usl:
            raise ValueError("LSL 必须小于 USL")
        bt = var_bins.get().strip().lower()
        try:
            bins = None if bt in ("", "auto") else int(bt)
        except ValueError:
            raise ValueError("Bins 必须是整数或 auto")
        if bins is not None and bins < 2:
            raise ValueError("Bins 至少为 2")
        return size, lsl, usl, bins

    def extras_spec():
        """UI 开关 → extras 规格；无 scipy 时自动回退并提示，避免界面与输出不一致。"""
        if not var_extras.get():
            return ""
        from .stats import inference as inf
        if not inf.scipy_available():
            var_extras.set(False)
            log("[提示] 未检测到 scipy，已自动切换为经典 3 图型报表")
            return ""
        return "all"

    def current_selection():
        sel = lb.curselection()
        if sel:
            return state["files"][sel[0]]
        return state["files"][0] if state["files"] else None

    def do_preview(idx=None):
        if state["busy"]:
            return
        try:
            size, lsl, usl, bins = get_params()
            path = current_selection() if idx is None else state["files"][idx]
            if not path:
                messagebox.showwarning("提示", "请先选择数据文件")
                return
            col = var_col.get().strip() or None
            ds = load_dataset(path, col)
            s = compute_stats(ds.values, lsl, usl)
            import matplotlib
            matplotlib.use("TkAgg")
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            fig = build_figure(ds, s, size=size, bins=bins,
                               title=f"{ds.name}   |   {ds.column}",
                               extras=extras_spec())
            # 预览按可用区域缩放，避免超出窗口
            panel.update_idletasks()
            avail_w = max(420, panel.winfo_width() - 4)
            avail_h = max(240, panel.winfo_height() - 4)
            fig.set_dpi(max(40.0, min(avail_w / fig.get_size_inches()[0],
                                      avail_h / fig.get_size_inches()[1])))
            if state["canvas"] is not None:
                state["canvas"].get_tk_widget().destroy()
                state["canvas"] = None
            if state["fig"] is not None:
                import matplotlib.pyplot as plt
                plt.close(state["fig"])
                state["fig"] = None
            hint.pack_forget()
            canvas = FigureCanvasTkAgg(fig, master=panel)
            canvas.draw()
            canvas.get_tk_widget().pack(fill="both", expand=True)
            state["canvas"], state["fig"] = canvas, fig
            log(f"[预览] {ds.name}  N={s.n}  Mean={s.mean:.3f}  SD={s.sd:.3f}"
                f"  Cpk={('%.3f' % s.cpk) if not math.isnan(s.cpk) else '—'}")
        except Exception as e:
            log(f"[错误] {e}")
            messagebox.showerror("预览失败", str(e))

    def do_export():
        if state["busy"]:
            return
        try:
            size, lsl, usl, bins = get_params()
        except Exception as e:
            messagebox.showerror("参数错误", str(e))
            return
        files = list(state["files"])
        if not files:
            messagebox.showwarning("提示", "请先选择数据文件或目录")
            return
        outdir = var_outdir.get().strip()
        if not outdir:
            auto_out_dir(files[0])
            outdir = var_outdir.get().strip()
        if not outdir:
            messagebox.showwarning("提示", "请指定输出目录")
            return
        try:
            os.makedirs(outdir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("无法创建输出目录", str(e))
            return

        col = var_col.get().strip() or None
        want_summary = var_summary_csv.get()
        want_extras = extras_spec()
        state["busy"] = True
        state["cancel"] = False
        toggle_buttons()
        prog.configure(maximum=len(files), value=0)
        var_status.set(f"0 / {len(files)}")
        log(f"--- 开始：{len(files)} 个文件  →  {outdir}  ({size[0]}×{size[1]})")

        def worker():
            rows, fails, skipped = [], 0, 0
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            _setup_fonts()
            shared = plt.figure(figsize=(size[0] / BASE_DPI, size[1] / BASE_DPI),
                                dpi=BASE_DPI)
            names = [os.path.splitext(os.path.basename(f))[0] for f in files]
            dup = {n for n in names if names.count(n) > 1}
            for i, f in enumerate(files, 1):
                if state["cancel"]:
                    break
                name = os.path.splitext(os.path.basename(f))[0]
                try:
                    # 同名文件（不同子目录）时加序号，避免互相覆盖
                    tag = f"{name}_dist.png"
                    if name in dup:
                        tag = f"{name}_{i:03d}_dist.png"
                    _, s = process_one(f, os.path.join(outdir, tag), size=size,
                                       column=col, lsl=lsl, usl=usl, bins=bins,
                                       fig=shared, extras=want_extras)
                    rows.append((name, s))
                    cpk = "—" if math.isnan(s.cpk) else f"{s.cpk:.3f}"
                    root.after(0, log, f"  [{i}/{len(files)}] {name}  "
                                       f"N={s.n}  SD={s.sd:.3f}  Cpk={cpk}")
                except Exception as e:
                    skipped += 1
                    root.after(0, log, f"  [{i}/{len(files)}] 跳过 {name}：{e}")
                root.after(0, lambda v=i: (prog.configure(value=v),
                                           var_status.set(f"{v} / {len(files)}")))
            plt.close(shared)
            if want_summary and rows:
                try:
                    sp = write_summary(outdir, rows)
                    root.after(0, log, f"[OK] 汇总表 {os.path.basename(sp)}")
                except Exception as e:
                    root.after(0, log, f"[警告] summary 写入失败：{e}")
            root.after(0, finish, len(rows), skipped)

        def finish(ok: int, bad: int):
            state["busy"] = False
            toggle_buttons()
            var_status.set(f"完成：成功 {ok}，失败 {bad}")
            log(f"--- 完成：成功 {ok}，失败 {bad}")
            if messagebox.askyesno("完成", f"成功 {ok} 个，失败 {bad} 个。\n\n"
                                          f"输出目录：\n{outdir}\n\n是否打开该目录？"):
                try:
                    os.startfile(outdir)  # noqa: S606
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def on_list_select(_evt=None):
        if state["busy"]:
            return
        p = current_selection()
        if p:
            detect_columns(p)
            auto_out_dir(p)

    lb.bind("<<ListboxSelect>>", on_list_select)
    lb.bind("<Double-1>", lambda _e: do_preview())

    def collect_cfg():
        return {"lsl": var_lsl.get().strip(), "usl": var_usl.get().strip(),
                "bins": var_bins.get().strip(), "size": var_size.get(),
                "auto_out": bool(var_auto_out.get()),
                "summary_csv": bool(var_summary_csv.get()),
                "extras": bool(var_extras.get())}

    def on_close():
        try:
            save_config(collect_cfg())
        except Exception:
            pass
        try:
            import matplotlib.pyplot as plt
            plt.close("all")
        except Exception:
            pass
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    # ---------------- 启动时载入命令行/拖放给的路径 ----------------
    def bootstrap():
        raw = list(initial) if isinstance(initial, (list, tuple)) else \
            ([initial] if initial else [])
        raw += [a for a in sys.argv[1:] if not a.startswith("-")]
        paths = [p for p in raw if os.path.exists(p)]
        if not paths:
            return
        files, kind = [], ""
        for p in paths:
            if os.path.isdir(p):
                got = find_csvs(p)
                files.extend(got)
                kind = f"目录 {os.path.basename(p) or p}"
                log(f"已载入目录：{p}（{len(got)} 个 CSV）")
            else:
                files.append(p)
        if not files:
            return
        files = list(dict.fromkeys(files))  # 去重保序
        if not kind:
            kind = "多选文件" if len(files) > 1 else "文件"
        set_files(files, kind)
        if state["files"]:
            root.after(120, lambda: do_preview(0))

    root.after(60, bootstrap)
    root.mainloop()

