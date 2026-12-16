# -*- coding: utf-8 -*-
"""预处帮 · 功能组件：批量合并

一把梭的场景：某个目录下几十个按日期命名的文件夹，每个文件夹里都有同样几张表，
同名表格的表头一致、序号各自从 1 开始。这里按文件名把它们纵向拼成一张汇总表，
序号重排成连续主键，再补一列来源文件夹，方便回查每一行出自哪一次观测。

界面同 v7.7：不要标题栏，设置压到四行，剩下全给数据表。
"""

import datetime
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core_merge as M
import core_ops as O
import ui_theme as T


class MergeModule(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG0)
        self.app = app
        self.var_root = tk.StringVar(value=app.cfg.get("merge_root", ""))
        self.var_dst = tk.StringVar(value=app.cfg.get("merge_dst", ""))
        self.var_mode = tk.StringVar(value=app.cfg.get("merge_mode", "byname"))
        self.var_header = tk.StringVar(value=app.cfg.get("merge_header", "auto"))
        self.var_align = tk.StringVar(value=app.cfg.get("merge_align", "name"))
        self.var_fmt = tk.StringVar(value=app.cfg.get("merge_fmt", "csv"))
        self.var_src = tk.StringVar(value=app.cfg.get("merge_src", "folder"))
        self.var_renum = tk.BooleanVar(value=bool(app.cfg.get("merge_renum", True)))
        self.var_dedup = tk.BooleanVar(value=bool(app.cfg.get("merge_dedup", False)))
        self.var_stat = tk.StringVar(value="")
        self.var_listinfo = tk.StringVar(value="还没清点")
        self.var_find = tk.StringVar(value="")
        self.var_cols = tk.StringVar(value="")

        self._plans = []
        self._shown = []
        self._busy = False
        self._q = queue.Queue()
        self._state = {"cancel": False, "pause": False}
        self._dirty = False
        self._preview = None

        self._build()
        for v in (self.var_mode, self.var_header, self.var_align, self.var_fmt,
                  self.var_src, self.var_renum, self.var_dedup):
            v.trace_add("write", lambda *a: self._on_opt_changed())
        self.var_find.trace_add("write", lambda *a: self._fill_table())

    # ------------------------------------------------------------ 界面
    def _build(self):
        box = T.Panel(self, "① 合并设置", accent=T.VIOLET, pad=10)
        box.pack(fill="x")
        body = box.body

        # ---- 源目录
        r1 = tk.Frame(body, bg=T.PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text="源文件夹", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(side="left")
        ent = T.make_entry(r1, self.var_root, width=52)
        ent.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        ent.bind("<Return>", lambda e: self.scan())
        T.HudButton(r1, "选择文件夹", self.pick_root, width=130, height=32,
                    color=T.SUB, icon="▤").pack(side="left", padx=(0, 8))
        self.btn_scan = T.HudButton(r1, "清点分组", self.scan, width=126, height=32,
                                    color=T.CYAN, icon="↻")
        self.btn_scan.pack(side="left")
        tk.Label(r1, textvariable=self.var_listinfo, bg=T.PANEL, fg=T.CYAN,
                 font=T.f(9, True)).pack(side="left", padx=(12, 0))

        # ---- 合并方式
        r2 = tk.Frame(body, bg=T.PANEL)
        r2.pack(fill="x", pady=(8, 0))
        tk.Label(r2, text="合并方式", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(
            side="left", padx=(0, 10))
        for key, label, sub in M.MODES:
            T.make_radio(r2, label, self.var_mode, key, sub=sub, height=40).pack(
                side="left", padx=(0, 6))

        # ---- 表头 / 对齐 / 格式
        r3 = tk.Frame(body, bg=T.PANEL)
        r3.pack(fill="x", pady=(6, 0))
        tk.Label(r3, text="表头", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
        for key, label, _sub in M.HEADER_MODES:
            T.make_radio(r3, label, self.var_header, key, height=32).pack(
                side="left", padx=(3, 0))
        tk.Label(r3, text="对齐", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(
            side="left", padx=(12, 0))
        T.make_radio(r3, "按列名", self.var_align, "name", height=32).pack(side="left", padx=(3, 0))
        T.make_radio(r3, "按位置", self.var_align, "pos", height=32).pack(side="left", padx=(3, 0))
        tk.Label(r3, text="输出", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(
            side="left", padx=(12, 0))
        T.make_radio(r3, "CSV", self.var_fmt, "csv", height=32).pack(side="left", padx=(3, 0))
        T.make_radio(r3, "Excel", self.var_fmt, "xlsx", height=32).pack(side="left", padx=(3, 0))

        # ---- 选项 / 来源列 / 输出目录
        r4 = tk.Frame(body, bg=T.PANEL)
        r4.pack(fill="x", pady=(6, 0))
        T.make_check(r4, "重排序号", self.var_renum, height=30).pack(side="left")
        T.make_check(r4, "去掉重复行", self.var_dedup, height=30).pack(side="left", padx=(6, 0))
        tk.Label(r4, text="来源", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(
            side="left", padx=(12, 0))
        for key, label in (("", "不加"), ("folder", "文件夹"), ("file", "文件名"),
                           ("rel", "路径")):
            T.make_radio(r4, label, self.var_src, key, height=30).pack(side="left", padx=(3, 0))
        tk.Label(r4, text="输出到", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(
            side="left", padx=(12, 0))
        ent2 = T.make_entry(r4, self.var_dst, width=12, mono=True)
        ent2.pack(side="left", padx=6, ipady=2, fill="x", expand=True)
        T.HudButton(r4, "选择…", self.pick_dst, width=78, height=30,
                    color=T.SUB).pack(side="left")

        # ---- 底部执行条（先占位，表格再长也挤不掉）
        foot = tk.Frame(self, bg=T.BG0)
        foot.pack(side="bottom", fill="x", pady=(8, 0))

        # ---- 数据区：没有标题栏，直接是表
        wrap_box = tk.Frame(self, bg=T.PANEL, highlightthickness=1,
                            highlightbackground=T.mix(T.PANEL, T.CUR["line2"], .7))
        wrap_box.pack(fill="both", expand=True, pady=(8, 0))
        bar = tk.Frame(wrap_box, bg=T.PANEL)
        bar.pack(fill="x", padx=10, pady=(7, 5))
        tk.Label(bar, textvariable=self.var_stat, bg=T.PANEL, fg=T.TXT,
                 font=T.f(9, True)).pack(side="left")
        tk.Label(bar, textvariable=self.var_cols, bg=T.PANEL, fg=T.DIM,
                 font=T.f(8)).pack(side="left", padx=(10, 0))
        T.HudButton(bar, "打开输出文件夹", self.open_dst, width=142, height=30,
                    color=T.SUB).pack(side="right")
        e = T.make_entry(bar, self.var_find, width=16)
        e.pack(side="right", padx=(6, 6), ipady=2)
        tk.Label(bar, text="搜索", bg=T.PANEL, fg=T.SUB, font=T.f(8)).pack(side="right")

        wrap = tk.Frame(wrap_box, bg=T.PANEL)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        cols = ("sel", "idx", "name", "kind", "sources", "rows", "cols", "sample", "note")
        self.tree = ttk.Treeview(wrap, style="Game.Treeview", show="headings", columns=cols)
        for cid, text, w, anchor in (("sel", "☑", 44, "center"),
                                     ("idx", "序号", 48, "center"),
                                     ("name", "合并结果", 196, "w"),
                                     ("kind", "方式", 88, "w"),
                                     ("sources", "来源数", 66, "center"),
                                     ("rows", "数据行", 78, "center"),
                                     ("cols", "列数", 58, "center"),
                                     ("sample", "来源示例（前几个）", 300, "w"),
                                     ("note", "提示", 220, "w")):
            self.tree.heading(cid, text=text, anchor=anchor)
            self.tree.column(cid, width=w, minwidth=44 if cid == "sel" else 50,
                             anchor=anchor, stretch=(cid in ("sample", "note")))
        self.tree.heading("sel", text="☑", anchor="center", command=self.toggle_all)
        vs = ttk.Scrollbar(wrap, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=self.tree.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", style="Game.Horizontal.TScrollbar",
                           command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.tree.tag_configure("odd", background=T.mix(T.PANEL, T.PANEL2, .55))
        self.tree.tag_configure("off", foreground=T.DIM)
        self.tree.bind("<Double-1>", self.preview_row)
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<space>", self._on_space)

        bar2 = tk.Frame(foot, bg=T.BG0)
        bar2.pack(fill="x")
        tk.Label(bar2, text="点最前面的 ☐ 选要不要合并（表头 ☑ 全选）· 双击一行看合并结果的前 200 行",
                 bg=T.BG0, fg=T.DIM, font=T.f(8)).pack(side="left")
        self.btn_go = T.HudButton(bar2, "开始合并", self.execute, width=170, height=44,
                                  color=T.VIOLET, icon="⇉", sub="源文件只读不改")
        self.btn_go.pack(side="right")
        self.btn_stop = T.HudButton(bar2, "停止", self.stop, width=92, height=44,
                                    color=T.RED, icon="■")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_pause = T.HudButton(bar2, "暂停", self.toggle_pause, width=100, height=44,
                                     color=T.GOLD)
        self.btn_pause.pack(side="right", padx=(0, 8))
        self.btn_stop.set_enabled(False)
        self.btn_pause.set_enabled(False)

        self.scanbar = T.ScanBar(foot, bg=T.BG0)

    # ------------------------------------------------------------ 状态
    def _opts(self):
        return {"header": self.var_header.get(), "align": self.var_align.get(),
                "renum": self.var_renum.get(), "dedup": self.var_dedup.get(),
                "source": self.var_src.get(), "fmt": self.var_fmt.get(),
                "suffix": "_合并"}

    def _save_cfg(self):
        c = self.app.cfg
        c.update({"merge_root": self.var_root.get().strip(),
                  "merge_dst": self.var_dst.get().strip(),
                  "merge_mode": self.var_mode.get(), "merge_header": self.var_header.get(),
                  "merge_align": self.var_align.get(), "merge_fmt": self.var_fmt.get(),
                  "merge_src": self.var_src.get(), "merge_renum": self.var_renum.get(),
                  "merge_dedup": self.var_dedup.get()})
        O.save_config(c)

    def _on_opt_changed(self):
        self._save_cfg()
        if self._plans and not self._busy:
            self._dirty = True
            self._update_stat()
        elif not self._busy:
            self.refresh_dst_hint()

    def _total_rows(self):
        n = sum(p["rows"] for p in self._plans)
        return "{:,}".format(n)

    def refresh_dst_hint(self):
        if self.var_dst.get().strip():
            return
        root = self.var_root.get().strip()
        if root and os.path.isdir(root):
            self.var_dst.set("%s_合并_%s" % (root.rstrip("\\/"),
                                            datetime.datetime.now().strftime("%Y%m%d_%H%M")))

    def on_show(self):
        if not self.var_root.get().strip() and self.app.root_dir:
            self.var_root.set(self.app.root_dir)
        self.refresh_dst_hint()
        if not self._plans and not self._busy:
            self.var_stat.set("先选源文件夹，点「清点分组」看看会合成哪几张表")
            self.var_listinfo.set("还没清点")

    # ------------------------------------------------------------ 选目录
    def pick_root(self):
        init = self.var_root.get().strip()
        if not os.path.isdir(init):
            init = self.app.root_dir if os.path.isdir(self.app.root_dir or "") else os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择要合并的源文件夹（可以有子文件夹）",
                                    initialdir=init, parent=self)
        if not d:
            return
        self.var_root.set(os.path.normpath(d))
        self.var_dst.set("")
        self.refresh_dst_hint()
        self._save_cfg()
        self.scan()

    def pick_dst(self):
        init = self.var_dst.get().strip()
        if not os.path.isdir(init):
            init = self.var_root.get().strip() or os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择合并结果的输出文件夹",
                                    initialdir=init, parent=self)
        if d:
            self.var_dst.set(os.path.normpath(d))
            self._save_cfg()

    def open_dst(self):
        d = self.var_dst.get().strip()
        if d and os.path.isdir(d):
            O.open_folder(d)
        else:
            messagebox.showinfo("还没有输出目录", "先点「开始合并」，或在右侧选一个输出文件夹。",
                                parent=self)

    # ------------------------------------------------------------ 清点分组
    def scan(self):
        if self._busy:
            return
        root = self.var_root.get().strip()
        if not root or not os.path.isdir(root):
            messagebox.showinfo("先选文件夹", "请先选择要合并的源文件夹。", parent=self)
            return
        self.refresh_dst_hint()
        self._save_cfg()
        self._busy = True
        self.btn_scan.set_text("清点中…")
        self.btn_scan.set_enabled(False)
        self.scanbar.pack(fill="x", pady=(8, 0))
        self.scanbar.show("正在清点表格…", cancel_cb=self.stop)
        self._state = {"cancel": False, "pause": False}
        opts = self._opts()
        mode = self.var_mode.get()

        def work():
            try:
                plans = M.plan_all(root, mode, opts,
                                   progress=lambda d, t, s: self._q.put(("p", d, t, s)),
                                   cancel=self._state)
                self._q.put(("ok", plans))
            except Exception as exc:  # noqa: BLE001
                self._q.put(("err", exc))

        threading.Thread(target=work, daemon=True).start()
        self._poll("scan")

    def _poll(self, kind):
        try:
            while True:
                msg = self._q.get_nowait()
                if msg[0] == "p":
                    _k, done, total, text = msg
                    self.scanbar.set(done, total, text)
                elif msg[0] == "ok":
                    if kind == "scan":
                        self._finish_scan(msg[1])
                    else:
                        self._finish_run(*msg[1])
                    return
                else:
                    self._fail(msg[1])
                    return
        except queue.Empty:
            pass
        if self._busy:
            try:
                self.after(80, lambda: self._poll(kind))
            except tk.TclError:
                pass

    def _finish_scan(self, plans):
        self._busy = False
        self._dirty = False
        self.btn_scan.set_text("清点分组")
        self.btn_scan.set_enabled(True)
        self._plans = plans
        self._fill_table()
        if plans:
            total_src = sum(p["sources"] for p in plans)
            self.scanbar.finish("清点完成 · %d 组 · 来源 %d 张表 · 合计 %s 行"
                                % (len(plans), total_src, self._total_rows()), ok=True)
        else:
            self.scanbar.finish("这个文件夹里没找到表格（支持 csv / txt / tsv / xlsx）", ok=False)
        self.var_listinfo.set("%d 张表 · %d 组" % (sum(p["sources"] for p in plans), len(plans))
                              if plans else "没找到表格")

    def _fill_table(self):
        self.tree.delete(*self.tree.get_children())
        kw = (self.var_find.get() or "").strip().lower()
        rows = [p for p in self._plans
                if not kw or kw in p["name"].lower() or kw in p["kind"].lower()]
        self._shown = rows
        for i, p in enumerate(rows, 1):
            self.tree.insert("", "end", iid=str(i - 1), values=self._row_values(i, p),
                             tags=self._row_tags(i, p))
        self._update_stat()

    # ------------------------------------------------------------ 勾选
    @staticmethod
    def _is_on(p):
        return bool(p.get("on", True))

    def _row_values(self, i, p):
        sample = "、".join(dict.fromkeys(
            [os.path.basename(os.path.dirname(f["path"])) or f["dir"] for f in p["files"][:4]]
        )) + ("…" if p["sources"] > 4 else "")
        note = "；".join(p["warns"][:2])
        if p["bad"]:
            note = ("%d 张读不了；" % p["bad"]) + note
        if p["sources"] == 1:
            note = ("只 1 份来源；" + note).rstrip("；")
        return ("☑" if self._is_on(p) else "☐", i, p["name"], p["kind"], p["sources"],
                "{:,}".format(p["rows"]), p["cols"], sample, note)

    def _row_tags(self, i, p):
        tags = ("odd",) if i % 2 else ()
        if not self._is_on(p):
            tags = tags + ("off",)
        return tags

    def _repaint(self, iid, i):
        p = self._shown[int(iid)]
        self.tree.item(iid, values=self._row_values(i, p), tags=self._row_tags(i, p))

    def _on_click(self, e):
        """单击第一列（☑）切换这一组要不要合并"""
        if self.tree.identify_region(e.x, e.y) not in ("cell", "tree"):
            return None
        if self.tree.identify_column(e.x) != "#1":
            return None
        iid = self.tree.identify_row(e.y)
        if not iid:
            return None
        i = int(iid)
        if i >= len(self._shown):
            return None
        p = self._shown[i]
        p["on"] = not self._is_on(p)
        self.tree.selection_set(iid)
        self._repaint(iid, i + 1)
        self._update_stat()
        return "break"

    def _on_space(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return "break"
        for iid in sel:
            i = int(iid)
            if i >= len(self._shown):
                continue
            p = self._shown[i]
            p["on"] = not self._is_on(p)
            self._repaint(iid, i + 1)
        self._update_stat()
        return "break"

    def toggle_all(self):
        """点表头 ☑ 全选 / 全不选（只作用于当前搜索出来的行）"""
        if not self._shown:
            return
        target = not all(self._is_on(p) for p in self._shown)
        for i, p in enumerate(self._shown, 1):
            p["on"] = target
            self.tree.item(str(i - 1), values=self._row_values(i, p),
                           tags=self._row_tags(i, p))
        self._update_stat()

    def _selected(self):
        return [p for p in self._plans if self._is_on(p)]

    def _update_stat(self):
        if not self._plans:
            self.var_stat.set("")
            self.var_cols.set("")
            return
        n_all = len(self._plans)
        sel = self._selected()
        rows = sum(p["rows"] for p in sel)
        src = sum(p["sources"] for p in sel)
        all_on = len(sel) == n_all
        txt = ("共 %d 组 · 合计 %s 行 · 来源 %d 张表"
               % (n_all, self._total_rows(), sum(p["sources"] for p in self._plans)))
        if not all_on:
            txt = ("共 %d 组（选中 %d 组 · %s 行 · 来源 %d 张表），没勾的不合并"
                   % (n_all, len(sel), "{:,}".format(rows), src))
        if self._dirty:
            txt += " · 参数已改，点「清点分组」更新"
        self.var_stat.set(txt)
        self.tree.heading("sel", text="☑" if all_on else ("☐" if not sel else "◪"))
        self.btn_go.set_text("开始合并（%d 组）" % len(sel) if not self._busy else "合并中…")
        cols = self._plans[0]["columns"]
        shown = "、".join(cols[:6]) + ("…（共 %d 列）" % len(cols) if len(cols) > 6 else "")
        self.var_cols.set("列名：" + shown if cols else "")

    # ------------------------------------------------------------ 预览
    def preview_row(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        try:
            p = self._shown[int(sel[0])]
        except (ValueError, IndexError):
            return
        g = {"name": p["name"], "files": p["files"], "kind": p["kind"]}
        try:
            rows = M.preview_group(g, self._opts(), limit=200, root=p.get("root", ""))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("预览失败", str(exc), parent=self)
            return
        _PreviewWindow(self, p["name"], rows, p["sources"])

    # ------------------------------------------------------------ 执行
    def execute(self):
        if self._busy:
            return
        if not self._plans:
            messagebox.showinfo("先清点", "请先点「清点分组」，确认要合成哪几张表。", parent=self)
            return
        plans = self._selected()
        if not plans:
            messagebox.showinfo("还没勾选", "左边一列一个都没勾。点每行最前面的小方框，\n"
                                "或点表头的 ☑ 全选，再开始合并。", parent=self)
            return
        dst = self.var_dst.get().strip()
        if not dst:
            self.refresh_dst_hint()
            dst = self.var_dst.get().strip()
        if not dst:
            messagebox.showinfo("还没有输出目录", "请先选一个输出文件夹。", parent=self)
            return
        opts = self._opts()
        if opts["fmt"] == "xlsx" and sum(p["rows"] for p in plans) > 400000:
            if not messagebox.askokcancel("行数较多", "输出 Excel 时数据会先放内存，"
                                          "这次合计 %s 行，可能要等一会儿。继续吗？"
                                          % "{:,}".format(sum(p["rows"] for p in plans)),
                                          parent=self):
                return
        self._save_cfg()
        self._busy = True
        self._state = {"cancel": False, "pause": False}
        self.btn_go.set_enabled(False)
        self.btn_go.set_text("合并中…")
        self.btn_pause.set_enabled(True)
        self.btn_stop.set_enabled(True)
        self.scanbar.pack(fill="x", pady=(8, 0))
        self.scanbar.show("正在合并 %d 组…" % len(plans), cancel_cb=self.stop)

        def work():
            try:
                res = M.run(plans, opts, dst,
                            progress=lambda d, t, s: self._q.put(("p", d, t, s)),
                            cancel=self._state)
                self._q.put(("ok", (res, dst)))
            except Exception as exc:  # noqa: BLE001
                self._q.put(("err", exc))

        threading.Thread(target=work, daemon=True).start()
        self._poll("run")

    def _finish_run(self, res, dst):
        ok, errs = res
        self._busy = False
        self.btn_go.set_enabled(True)
        self.btn_pause.set_enabled(False)
        self.btn_pause.set_text("暂停")
        self.btn_stop.set_enabled(False)
        self._update_stat()
        cancelled = self._state.get("cancel")
        rows = sum(r["rows"] for r in ok)
        if cancelled:
            self.scanbar.finish("已停止 · 已合并 %d 组" % len(ok), ok=False, ms=8000)
        else:
            self.scanbar.finish("合并完成 · %d 组 · 合计 %s 行%s · %s"
                                % (len(ok), "{:,}".format(rows),
                                   ("（失败 %d）" % len(errs)) if errs else "", dst),
                                ok=not errs, ms=9000)
        T.toast(self.winfo_toplevel(),
                ("已停止，合并了 %d 组" if cancelled else "合并完成：%d 组 / %s 行")
                % (len(ok), "{:,}".format(rows)), T.CUR["warn"] if cancelled else T.CUR["ok"])
        if not cancelled:
            for name, why in errs[:3]:
                print("[合并失败] %s: %s" % (name, why))
            O.open_folder(dst)

    def _fail(self, exc):
        self._busy = False
        self.btn_scan.set_text("清点分组")
        self.btn_scan.set_enabled(True)
        self.btn_go.set_enabled(True)
        self.btn_go.set_text("开始合并")
        self.btn_pause.set_enabled(False)
        self.btn_stop.set_enabled(False)
        self.scanbar.finish("出错了：%s" % exc, ok=False, ms=8000)
        self._update_stat()
        messagebox.showerror("出错了", str(exc), parent=self)

    def stop(self):
        if not self._busy:
            return
        self._state["pause"] = False
        self._state["cancel"] = True
        self.scanbar.hold("正在停止…")

    def toggle_pause(self):
        if not self._busy:
            return
        paused = not bool(self._state.get("pause"))
        self._state["pause"] = paused
        if paused:
            self.btn_pause.set_text("继续")
            self.scanbar.hold("已暂停 · 点「继续」接着合并")
        else:
            self.btn_pause.set_text("暂停")
            self.scanbar.unhold()


class _PreviewWindow(tk.Toplevel):
    """合并结果预览：只读表格，前 200 行"""

    def __init__(self, master, name, rows, sources):
        super().__init__(master)
        self.title("合并预览 · %s（%d 份来源，前 %d 行）"
                   % (name, sources, max(0, len(rows) - 1)))
        self.configure(bg=T.BG0)
        self.geometry("1080x620")
        T.setup_style(self)
        head = tk.Frame(self, bg=T.BG0)
        head.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(head, text=name, bg=T.BG0, fg=T.TXT, font=T.f(11, True)).pack(side="left")
        tk.Label(head, text="%d 列 · 显示 %d 行" % (len(rows[0]) if rows else 0, max(0, len(rows) - 1)),
                 bg=T.BG0, fg=T.DIM, font=T.f(9)).pack(side="left", padx=(10, 0))
        T.HudButton(head, "关闭", self.destroy, width=88, height=30,
                    color=T.SUB).pack(side="right")

        wrap = tk.Frame(self, bg=T.PANEL, highlightthickness=1,
                        highlightbackground=T.mix(T.PANEL, T.CUR["line2"], .7))
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        cols = ["c%d" % i for i in range(len(rows[0]) if rows else 0)]
        tree = ttk.Treeview(wrap, style="Game.Treeview", show="headings", columns=cols)
        for i, c in enumerate(cols):
            title = rows[0][i] if rows and rows[0][i] else "列%d" % (i + 1)
            tree.heading(c, text=title)
            tree.column(c, width=112 if i == 0 else 150, anchor="w", stretch=False)
        for r in rows[1:]:
            tree.insert("", "end", values=[str(x)[:80] for x in r])
        vs = ttk.Scrollbar(wrap, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=tree.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", style="Game.Horizontal.TScrollbar",
                           command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.transient(master.winfo_toplevel())
        self.focus_set()
