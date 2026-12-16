# -*- coding: utf-8 -*-
"""预处帮 · 功能组件：批量导出（复制副本，源文件不动）

v7.1：加「待导出文件」列表（选完文件夹就自动列出来）、内联进度条、
暂停 / 继续 / 停止三个控制按钮。
"""

import datetime
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core_ops as O
import ui_theme as T


class ExportModule(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG0)
        self.app = app
        self.var_scope = tk.StringVar(value="all")
        self.var_dst = tk.StringVar()
        self.var_keep = tk.BooleanVar(value=True)
        self.var_info = tk.StringVar(value="")
        self.var_listinfo = tk.StringVar(value="")
        self._q = queue.Queue()
        self._state = {"cancel": False, "pause": False}
        self._busy = False
        self._shown = []
        self._build()
        self.var_scope.trace_add("write", lambda *a: self._refresh())

    # ------------------------------------------------------------ 界面
    def _build(self):
        box = T.Panel(self, "① 导出设置", accent=T.GOLD, pad=12)
        self.panel_set = box
        box.pack(fill="x")

        r1 = tk.Frame(box.body, bg=T.PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text="导出范围", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(
            side="left", padx=(2, 12))
        T.make_radio(r1, "全部文件", self.var_scope, "all",
                     sub="当前格式的全部文件").pack(side="left", padx=(0, 8))
        T.make_radio(r1, "仅选中的文件", self.var_scope, "sel",
                     sub="只导出在改名列表里选中的").pack(side="left", padx=(0, 10))
        T.make_check(r1, "保留原来的目录层级", self.var_keep,
                     sub="按原目录结构摆放").pack(side="left")

        r2 = tk.Frame(box.body, bg=T.PANEL)
        r2.pack(fill="x", pady=(10, 0))
        tk.Label(r2, text="目标文件夹", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
        ent = T.make_entry(r2, self.var_dst, width=58)
        ent.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        T.HudButton(r2, "选择…", self.pick, width=96, height=32,
                    color=T.SUB).pack(side="left")
        tk.Label(r2, text="不填就导出到源目录同级，名字带日期时间",
                 bg=T.PANEL, fg=T.DIM, font=T.f(8)).pack(side="left", padx=(8, 0))

        # 底部执行区先占位（side=bottom），列表再怎么长也不会把进度条挤没
        foot = tk.Frame(self, bg=T.BG0)
        foot.pack(side="bottom", fill="x", pady=(8, 0))

        # ---------------- 待导出文件列表（不设标题栏，直接铺表格）
        lst = tk.Frame(self, bg=T.PANEL, highlightthickness=1,
                       highlightbackground=T.mix(T.PANEL, T.CUR["line2"], .7))
        lst.pack(fill="both", expand=True, pady=(10, 0))
        head = tk.Frame(lst, bg=T.PANEL)
        head.pack(fill="x", padx=10, pady=(8, 6))
        tk.Label(head, textvariable=self.var_listinfo, bg=T.PANEL, fg=T.TXT,
                 font=T.f(10, True)).pack(side="left")

        wrap = tk.Frame(lst, bg=T.PANEL)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        cols = ("idx", "name", "lv1", "lv2", "lv3")
        self.tree = ttk.Treeview(wrap, style="Game.Treeview", show="headings",
                                 columns=cols, height=8)
        for cid, text, w, anchor in (("idx", "序号", 54, "center"),
                                     ("name", "文件名", 230, "w"),
                                     ("lv1", "一级文件夹", 270, "w"),
                                     ("lv2", "二级文件夹", 220, "w"),
                                     ("lv3", "三级文件夹", 240, "w")):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=w, minwidth=54, anchor=anchor,
                             stretch=(cid in ("name", "lv1", "lv2", "lv3")))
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
        self.tree.bind("<Double-1>", self._open_row)
        self.tree.tag_configure("odd", background=T.mix(T.PANEL, T.PANEL2, .55))

        # ---------------- 执行条
        bar = tk.Frame(foot, bg=T.BG0)
        bar.pack(fill="x")
        tk.Label(bar, textvariable=self.var_info, bg=T.BG0, fg=T.SUB,
                 font=T.f(9)).pack(side="left")
        self.btn_go = T.HudButton(bar, "开始导出", self.execute, width=170, height=44,
                                  color=T.CYAN, icon="⤓", sub="源文件保持原样")
        self.btn_go.pack(side="right")
        self.btn_stop = T.HudButton(bar, "停止", self.stop, width=96, height=44,
                                    color=T.RED, icon="■")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_pause = T.HudButton(bar, "暂停", self.toggle_pause, width=104, height=44,
                                     color=T.GOLD)
        self.btn_pause.pack(side="right", padx=(0, 8))
        self.btn_stop.set_enabled(False)
        self.btn_pause.set_enabled(False)
        T.HudButton(bar, "打开目标文件夹", self.open_dst, width=160, height=42,
                    color=T.SUB, icon="▤").pack(side="right", padx=(0, 8))

        self.bar = T.ScanBar(foot, bg=T.BG0)

    # ------------------------------------------------------------ 数据
    def _rows(self):
        if self.var_scope.get() == "sel":
            return self.app.selected_rows() or list(self.app.rows)
        return list(self.app.rows)

    def _refresh(self):
        rows = self._rows()
        self.tree.delete(*self.tree.get_children())
        self._shown = rows
        for i, r in enumerate(rows, 1):
            parts = r.get("parts") or []
            lv = [parts[k] if k < len(parts) else "" for k in range(3)]
            self.tree.insert("", "end", iid=str(i - 1),
                             values=(i, r["name"], lv[0], lv[1], lv[2]),
                             tags=("odd",) if i % 2 else ())
        self.var_listinfo.set("共 %d 个文件" % len(rows) if rows else "还没有文件（先选文件夹）")
        self.var_info.set("当前范围：%d 个文件" % len(rows) if rows
                          else "当前范围：0 个文件（先在上面选文件夹）")

    def on_show(self):
        self._refresh()

    def _open_row(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        try:
            r = self._shown[int(sel[0])]
        except (ValueError, IndexError):
            return
        O.reveal_file(r["path"])

    def pick(self):
        d = filedialog.askdirectory(title="选择导出目标文件夹",
                                    initialdir=self.app.root_dir or os.path.expanduser("~"),
                                    parent=self)
        if d:
            self.var_dst.set(os.path.normpath(d))

    def open_dst(self):
        d = self.var_dst.get().strip()
        if d and os.path.isdir(d):
            O.open_folder(d)
        elif self.app.root_dir and os.path.isdir(self.app.root_dir):
            O.open_folder(self.app.root_dir)
        else:
            messagebox.showinfo("还没有目录", "先选一个目标文件夹，或先导出一次。", parent=self)

    # ------------------------------------------------------------ 执行
    def execute(self):
        if self._busy:
            return
        rows = self._rows()
        if not rows:
            messagebox.showinfo("没有文件", "请先在上方选择源文件夹并扫描。", parent=self)
            return
        dst = self.var_dst.get().strip()
        if not dst:
            base = (self.app.root_dir or os.path.expanduser("~")).rstrip("\\/")
            dst = "%s_导出_%s" % (base, datetime.datetime.now().strftime("%Y%m%d_%H%M"))
            self.var_dst.set(dst)
        pairs = [(r["path"], r["name"]) for r in rows]
        keep = self.var_keep.get()
        root_dir = self.app.root_dir

        self._busy = True
        self._state = {"cancel": False, "pause": False}
        self.btn_go.set_enabled(False)
        self.btn_go.set_text("导出中…")
        self.btn_pause.set_enabled(True)
        self.btn_stop.set_enabled(True)
        self.bar.pack(fill="x", pady=(8, 0))
        self.bar.show("正在导出 0/%d 个文件…" % len(pairs), cancel_cb=self.stop)

        def work():
            try:
                res = O.export_copy(pairs, root_dir, dst, keep_tree=keep,
                                    progress=lambda d, t, n: self._q.put(("p", d, t, n)),
                                    cancel=self._state)
                self._q.put(("ok", (res, dst)))
            except Exception as exc:  # noqa: BLE001
                self._q.put(("err", exc))

        threading.Thread(target=work, daemon=True).start()
        self._poll()

    def _poll(self):
        try:
            while True:
                msg = self._q.get_nowait()
                if msg[0] == "p":
                    _k, done, total, name = msg
                    self.bar.set(done, total, "正在导出 %d/%d · %s" % (done, total, name))
                elif msg[0] == "ok":
                    self._finish(*msg[1])
                    return
                else:
                    self._fail(msg[1])
                    return
        except queue.Empty:
            pass
        if self._busy:
            try:
                self.after(80, self._poll)
            except tk.TclError:
                pass

    def _finish(self, res, dst):
        ok, errs = res
        self._busy = False
        self.btn_go.set_enabled(True)
        self.btn_go.set_text("开始导出")
        self.btn_pause.set_enabled(False)
        self.btn_pause.set_text("暂停")
        self.btn_stop.set_enabled(False)
        cancelled = self._state.get("cancel")
        if cancelled:
            self.bar.finish("已停止 · 已导出 %d 个文件" % len(ok), ok=False, ms=8000)
        else:
            self.bar.finish("导出完成 · %d 个文件%s · %s"
                            % (len(ok), ("（失败 %d）" % len(errs)) if errs else "",
                               dst), ok=not errs, ms=8000)
        self._refresh()
        T.toast(self.winfo_toplevel(),
                ("已停止，导出了 %d 个" if cancelled else "导出完成：%d 个文件") % len(ok),
                T.CUR["warn"] if cancelled else T.CUR["ok"])
        if not cancelled and not errs:
            O.open_folder(dst)

    def _fail(self, exc):
        self._busy = False
        self.btn_go.set_enabled(True)
        self.btn_go.set_text("开始导出")
        self.btn_pause.set_enabled(False)
        self.btn_stop.set_enabled(False)
        self.bar.finish("导出失败：%s" % exc, ok=False, ms=8000)
        messagebox.showerror("导出失败", str(exc), parent=self)

    def stop(self):
        if not self._busy:
            return
        self._state["pause"] = False
        self._state["cancel"] = True
        self.bar.hold("正在停止…")

    def toggle_pause(self):
        if not self._busy:
            return
        paused = not bool(self._state.get("pause"))
        self._state["pause"] = paused
        if paused:
            self.btn_pause.set_text("继续")
            self.bar.hold("已暂停 · 点「继续」接着导出")
        else:
            self.btn_pause.set_text("暂停")
            self.bar.unhold()


