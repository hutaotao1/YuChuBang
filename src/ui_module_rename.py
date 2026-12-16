# -*- coding: utf-8 -*-
"""预处帮 · 功能组件：批量改名（编号表匹配 / 规则批量 / 直接改名或导出副本）"""

import datetime
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import core_base as cb
import core_match_fast as F
import core_ops as O
import ui_theme as T

RULE_ORDER = ("replace", "affix", "cut", "number", "folder")
RULE_NAME = {"replace": "查找替换", "affix": "加前缀 / 后缀", "cut": "截取几位",
             "number": "重新编号", "folder": "按文件夹模板"}
RULE_HINT = {
    "replace": "把名字里的一段字换成另一段；「替换为」留空＝把查到的删掉",
    "affix": "在文件名前面 / 后面加字，扩展名不算在内",
    "cut": "只保留名字的第几位，其余丢掉：AS103225 → 前 5 位 = AS103，后 3 位 = 225",
    "number": "按顺序重排成「编号主体 + 序号」，可以替换整个名字，也可以接在后面",
    "folder": "用文件夹层级拼名字，{1}=一级文件夹、{2}=二级…，{n}=序号",
}
RULE_FIELDS = {
    "replace": ("var_find", "var_repl", "var_regex"),
    "affix": ("var_prefix", "var_suffix"),
    "cut": ("var_cut_mode", "var_cut_n1", "var_cut_n2", "var_cut_s", "var_cut_e"),
    "number": ("var_base", "var_start", "var_pad", "var_num_mode"),
    "folder": ("var_tpl2",),
}
RULE_DEFAULTS = {"var_regex": False, "var_start": "1", "var_pad": "3",
                 "var_tpl2": "{1}_{n:2}", "var_num_mode": "full",
                 "var_cut_mode": "front", "var_cut_n1": "5", "var_cut_n2": "3",
                 "var_cut_s": "1", "var_cut_e": "0"}

STATUS_BASE = {
    "已匹配": "ok",
    "已匹配（名称写法不同）": "warn",
    "无需修改": "sub",
    "多个候选，需手动": "danger",
    "改后重名，需手动": "danger",
    "磁盘已有同名文件": "danger",
    "名称不合法": "danger",
    "手工指定": "accent",
    "未匹配（可手动填）": "orange",
}


class TabButton(tk.Canvas):
    def __init__(self, master, icon, text, command, width=176, height=38):
        super().__init__(master, width=width, height=height, bg=T.BG0,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._icon, self._text, self._cmd = icon, text, command
        self._bw, self._bh = width, height
        self._active = False
        self._hover = False
        self._draw()
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False))
        self.bind("<Button-1>", lambda e: command())

    def _set(self, hover=None, active=None):
        if hover is not None:
            self._hover = hover
        if active is not None:
            self._active = active
        self._draw()

    def set_active(self, ok):
        self._set(active=ok)

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        col = T.CYAN if self._active else T.SUB
        fill = T.mix(T.BG0, col, .16 if self._active else (.07 if self._hover else 0))
        T.round_rect(self, 1, 1, w - 1, h - 1, T.CUR["radius"], fill=fill,
                     outline=T.mix(T.BG0, col, .55 if self._active else .22))
        self.create_text(18, h / 2, text=self._icon, anchor="w", fill=col,
                         font=(T.CUR["mono"], 13, "bold"))
        self.create_text(40, h / 2, text=self._text, anchor="w",
                         fill=T.TXT if self._active else T.SUB, font=T.f(10, True))
        if self._active:
            T.round_rect(self, 12, h - 3, w - 12, h - 1, 1, fill=col, outline="")


class RenameModule(tk.Frame):
    """改名组件：两个子页共享同一个「执行方式」区"""

    def __init__(self, master, app):
        super().__init__(master, bg=T.BG0)
        self.app = app
        self.headers, self.records, self.cols, self.results, self.preview = [], [], {}, [], []
        self.cur = "map"
        self._editing = False

        # 三个页签共用的状态
        self.var_mode = tk.StringVar(value="direct")
        self.var_dst = tk.StringVar()
        self.var_keep = tk.BooleanVar(value=True)
        self.var_go_info = tk.StringVar(value="")

        # 页签一：编号表匹配
        self.var_table = tk.StringVar()
        self.var_info = tk.StringVar(value="还没有导入编号表")
        self.var_tpl = tk.StringVar(value=app.cfg.get("tpl", "{水库名称}{解算点标号}质检报告"))
        self.var_req = tk.BooleanVar(value=False)
        self.var_path = tk.BooleanVar(value=True)
        self.var_key = tk.StringVar(value="自动判断（推荐）")
        self.var_stat = tk.StringVar(value="")

        # 页签二：自定义改名（一次只用一种规则）
        self.var_rule = tk.StringVar(value="replace")
        self.rule_cur = "replace"
        self.var_num_mode = tk.StringVar(value="full")
        self.var_cut_mode = tk.StringVar(value="front")
        self.var_cut_n1 = tk.StringVar(value="5")
        self.var_cut_n2 = tk.StringVar(value="3")
        self.var_cut_s = tk.StringVar(value="1")
        self.var_cut_e = tk.StringVar(value="0")
        self.var_rule_hint = tk.StringVar(value="")
        self.var_level_hint = tk.StringVar(value="文件夹层级：先选源文件夹并扫描，这里会显示一级 / 二级 / 三级分别是啥")
        self.var_find = tk.StringVar()
        self.var_repl = tk.StringVar()
        self.var_regex = tk.BooleanVar(value=False)
        self.var_prefix = tk.StringVar()
        self.var_suffix = tk.StringVar()
        self.var_base = tk.StringVar(value="")
        self.var_start = tk.StringVar(value="1")
        self.var_pad = tk.StringVar(value="3")
        self.var_tpl2 = tk.StringVar(value="{1}_{n:2}")
        self.var_scope = tk.StringVar(value="all")
        self.var_rule_stat = tk.StringVar(value="")
        self.var_rule_sum = tk.StringVar(value="")
        self.var_map_sum = tk.StringVar(value="还没导入对应表")

        # 表格搜索 / 过滤
        self.var_find_map = tk.StringVar()
        self.var_flt_map = tk.StringVar(value="全部")
        self.var_find_rule = tk.StringVar()

        self._build()
        self.switch("rule")
        self.var_mode.trace_add("write", lambda *a: self._on_mode())
        self.var_stat.trace_add("write", lambda *a: self._refresh_go())
        self.var_rule_stat.trace_add("write", lambda *a: self._refresh_go())
        self.var_find_map.trace_add("write", lambda *a: self.render_results())
        self.var_flt_map.trace_add("write", lambda *a: self.render_results())
        self.var_find_rule.trace_add("write", lambda *a: self._fill_tree2())

    # ============================================================ 骨架
    def _build(self):
        strip = tk.Frame(self, bg=T.BG0)
        strip.pack(fill="x")
        self.tabs = {}
        for key, icon, label in (("rule", "⚙", "自定义改名"),
                                 ("map", "▤", "编号表匹配改名")):
            btn = TabButton(strip, icon, label, lambda k=key: self.switch(k),
                            height=36)
            btn.pack(side="left", padx=(0, 8))
            self.tabs[key] = btn

        act = T.Panel(self, "", accent=T.GREEN, pad=8)
        act.pack(side="bottom", fill="x", pady=(6, 0))
        self._build_action(act.body)

        self.stack = tk.Frame(self, bg=T.BG0)
        self.stack.pack(fill="both", expand=True, pady=(6, 0))
        self.pages = {"map": self._page_map(), "rule": self._page_rule()}
        for page in self.pages.values():
            page.place(x=0, y=0, relwidth=1, relheight=1)

    def _build_action(self, body):
        row = tk.Frame(body, bg=T.PANEL)
        row.pack(fill="x")
        tk.Label(row, text="执行方式", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(
            side="left", padx=(2, 12))
        T.make_radio(row, "直接改名", self.var_mode, "direct",
                     sub="改源文件本身").pack(side="left", padx=(0, 8))
        T.make_radio(row, "改名并导出副本", self.var_mode, "export",
                     sub="源文件不动，另存一份").pack(side="left", padx=(0, 8))
        T.make_check(row, "保留目录层级", self.var_keep,
                     sub="导出时保留原层级").pack(side="left")
        self.btn_go = T.HudButton(row, "执行", self.execute, width=190, height=46,
                                  color=T.CYAN, icon="⚡", sub="按上面的方式处理")
        self.btn_go.pack(side="right")
        self.lb_go = tk.Label(row, textvariable=self.var_go_info, bg=T.PANEL, fg=T.SUB,
                              font=T.f(9))
        self.lb_go.pack(side="right", padx=(0, 16))

        row2 = tk.Frame(body, bg=T.PANEL)
        row2.pack(fill="x", pady=(6, 0))
        tk.Label(row2, text="导出到", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
        ent = T.make_entry(row2, self.var_dst, width=60)
        ent.pack(side="left", padx=8, ipady=2, fill="x", expand=True)
        T.HudButton(row2, "选择…", self.pick_dst, width=92, height=32,
                    color=T.SUB).pack(side="left")
        tk.Label(row2, text="（导出时源文件保持原样，副本按新名字另存）", bg=T.PANEL, fg=T.DIM,
                 font=T.f(8)).pack(side="left", padx=8)

    # ------------------------------------------------------------ 公共小件
    def _search_box(self, parent, var):
        """表格上方的搜索框：按文件名 / 文件夹名 / 新名字 / 匹配到的记录过滤"""
        box = tk.Frame(parent, bg=T.PANEL)
        box.pack(side="right", padx=(10, 6))
        tk.Label(box, text="◎", bg=T.PANEL, fg=T.CYAN,
                 font=(T.CUR["mono"], 13, "bold")).pack(side="left")
        tk.Label(box, text="搜索", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left",
                                                                           padx=(2, 0))
        ent = T.make_entry(box, var, width=16)
        ent.pack(side="left", padx=(6, 0), ipady=2)
        clear = tk.Label(box, text="✕", bg=T.PANEL, fg=T.DIM, font=T.f(9, True),
                         cursor="hand2")
        clear.pack(side="left", padx=(6, 0))
        clear.bind("<Button-1>", lambda e: var.set(""))
        ent.bind("<Escape>", lambda e: var.set(""))
        return ent

    def _paste_ok(self, text, kw):
        return kw in text.lower()

    # ------------------------------------------------------------ 打开所在文件夹
    def _row_path(self, tree, iid):
        try:
            i = int(iid)
        except (TypeError, ValueError):
            return ""
        if tree is self.tree:
            return self.results[i]["row"]["path"] if 0 <= i < len(self.results) else ""
        return self.preview[i]["row"]["path"] if 0 <= i < len(self.preview) else ""

    def _reveal(self, path):
        if not path:
            return
        if not os.path.exists(path):
            T.toast(self, "这个文件已经不在了：%s" % os.path.basename(path), T.GOLD, 2600)
            return
        ok = O.reveal_file(path)
        if ok:
            T.toast(self, "已在资源管理器里定位：%s" % os.path.basename(path), T.CYAN, 2000)
        else:
            T.toast(self, "打不开资源管理器，可以手动去这个目录", T.GOLD, 2600)

    def _open_file(self, path):
        if not path or not os.path.exists(path):
            T.toast(self, "这个文件已经不在了", T.GOLD, 2200)
            return
        try:
            os.startfile(path)
        except (OSError, AttributeError):
            T.toast(self, "打不开这个文件", T.GOLD, 2200)

    def _copy_text(self, text):
        self.clipboard_clear()
        self.clipboard_append(text or "")
        T.toast(self, "已复制：%s" % (text if len(text) < 46 else text[:43] + "…"), T.CYAN, 1800)

    def _popup(self, tree, event):
        iid = tree.identify_row(event.y)
        if not iid:
            return
        tree.selection_set(iid)
        tree.focus(iid)
        path = self._row_path(tree, iid)
        if not path:
            return
        m = tk.Menu(self, tearoff=0, bg=T.PANEL2, fg=T.TXT, bd=0,
                    activebackground=T.mix(T.PANEL2, T.CYAN, .35),
                    activeforeground=T.TXT, font=T.f(9))
        m.add_command(label="打开所在文件夹（定位这个文件）",
                      command=lambda: self._reveal(path))
        m.add_command(label="用默认程序打开文件", command=lambda: self._open_file(path))
        m.add_separator()
        m.add_command(label="复制文件名", command=lambda: self._copy_text(os.path.basename(path)))
        m.add_command(label="复制完整路径", command=lambda: self._copy_text(path))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def open_selected_folder(self):
        tree = self.tree if self.cur == "map" else self.tree2
        sel = tree.selection()
        if not sel:
            T.toast(self, "先在表格里点一行，再点这个按钮", T.GOLD, 2200)
            return
        self._reveal(self._row_path(tree, sel[0]))

    # ------------------------------------------------------------ 页签一
    def _page_map(self):
        page = tk.Frame(self.stack, bg=T.BG0)

        p1 = T.Panel(page, "① 对应表与命名规则", accent=T.CYAN, pad=7)
        self.panel_map = p1
        p1.pack(fill="x")
        self.lb_map_toggle = tk.Label(p1.head_right, text="收起 ▲", bg=p1.head["bg"],
                                      fg=T.CYAN, font=T.f(8, True), cursor="hand2")
        self.lb_map_toggle.pack(side="right")
        self.lb_map_toggle.bind("<Button-1>", lambda e: self._toggle("map"))
        self.lb_map_sum = tk.Label(p1.head_right, text="", bg=p1.head["bg"], fg=T.SUB,
                                   font=T.f(8))
        self.lb_map_sum.pack(side="right", padx=(0, 12))

        self.setup_map = tk.Frame(p1.body, bg=T.PANEL)
        self.setup_map.pack(fill="x")
        row = tk.Frame(self.setup_map, bg=T.PANEL)
        row.pack(fill="x")
        tk.Label(row, text="对应表", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(side="left")
        ent = T.make_entry(row, self.var_table, width=60)
        ent.pack(side="left", padx=8, ipady=2, fill="x", expand=True)
        ent.configure(state="readonly")
        T.HudButton(row, "选择文件…", self.pick_table, width=126, height=32,
                    color=T.CYAN, icon="▤").pack(side="left")

        row2 = tk.Frame(self.setup_map, bg=T.PANEL)
        row2.pack(fill="x", pady=(5, 0))
        tk.Label(row2, textvariable=self.var_info, bg=T.PANEL, fg=T.SUB, font=T.f(9),
                 anchor="w").pack(side="left")
        self.chip_row = tk.Frame(row2, bg=T.PANEL)
        self.chip_row.pack(side="right")

        r1 = tk.Frame(self.setup_map, bg=T.PANEL)
        r1.pack(fill="x", pady=(5, 0))
        tk.Label(r1, text="文件名模板", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(side="left")
        self.cb_tpl = ttk.Combobox(r1, textvariable=self.var_tpl, style="Game.TCombobox",
                                   width=40, font=T.f(10), values=cb.TEMPLATE_PRESETS)
        self.cb_tpl.pack(side="left", padx=8, ipady=2, fill="x", expand=True)

        r2 = tk.Frame(self.setup_map, bg=T.PANEL)
        r2.pack(fill="x", pady=(5, 0))
        tk.Label(r2, text="匹配依据", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(side="left")
        self.cb_key = ttk.Combobox(r2, textvariable=self.var_key, style="Game.TCombobox",
                                   width=18, font=T.f(9), state="readonly")
        self.cb_key.pack(side="left", padx=8, ipady=2)
        T.make_check(r2, "文件名必须含名称", self.var_req).pack(side="left", padx=(6, 0))
        T.make_check(r2, "同时搜索文件夹名", self.var_path).pack(side="left", padx=(6, 0))
        tk.Label(r2, text="占位符 = 表里的列名，如 {水库名称}{解算点标号}；不写扩展名会沿用原扩展名",
                 bg=T.PANEL, fg=T.DIM, font=T.f(8)).pack(side="left", padx=6)

        p3 = T.Panel(page, "② 匹配结果（双击「匹配到」挑行；双击「新文件名」手打）",
                     accent=T.GOLD, pad=7)
        p3.pack(fill="both", expand=True, pady=(7, 0))
        tk.Label(p3.head_right, text="双击「所在文件夹」直接打开该目录 ｜ 右键有更多操作",
                 bg=p3.head["bg"], fg=T.DIM, font=T.f(8)).pack(side="right", padx=(0, 12))
        bar = tk.Frame(p3.body, bg=T.PANEL)
        bar.pack(fill="x", pady=(0, 6))
        tk.Label(bar, textvariable=self.var_stat, bg=T.PANEL, fg=T.TXT,
                 font=T.f(9, True)).pack(side="left")
        self.lb_map_count = tk.Label(bar, text="", bg=T.PANEL, fg=T.DIM, font=T.f(8))
        self.lb_map_count.pack(side="left", padx=(10, 0))
        self.btn_match = T.HudButton(bar, "开始匹配", self.run_match, width=118, height=32,
                                     color=T.CYAN, icon="▶")
        self.btn_match.pack(side="right", padx=(6, 0))
        T.HudButton(bar, "全选待人工", self.select_unmatched, width=110, height=30,
                    color=T.GOLD, icon="◎").pack(side="right", padx=(6, 0))
        T.HudButton(bar, "复制新名字", self.copy_names, width=112, height=30,
                    color=T.SUB, icon="⧉").pack(side="right")
        T.HudButton(bar, "打开所在文件夹", self.open_selected_folder, width=128, height=30,
                    color=T.SUB).pack(side="right", padx=(6, 0))
        self.ent_find_map = self._search_box(bar, self.var_find_map)
        ttk.Combobox(bar, textvariable=self.var_flt_map, state="readonly", width=8,
                     style="Game.TCombobox", font=T.f(9),
                     values=("全部", "只看可改名", "只看待人工", "只看无需修改")
                     ).pack(side="right", padx=(6, 0), ipady=1)

        wrap = tk.Frame(p3.body, bg=T.PANEL)
        wrap.pack(fill="both", expand=True)
        cols = ("name", "dir", "rec", "old", "new_code", "newname", "status")
        self.tree = ttk.Treeview(wrap, style="Game.Treeview", show="headings", columns=cols)
        for cid, text, w, anchor in (
                ("name", "原文件名", 150, "w"), ("dir", "所在文件夹", 250, "w"),
                ("rec", "匹配到", 120, "w"), ("old", "旧编码", 78, "center"),
                ("new_code", "新编码", 78, "center"), ("newname", "新文件名（可手动改）", 230, "w"),
                ("status", "状态", 150, "w")):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=w, minwidth=60, anchor=anchor, stretch=(cid == "newname"))
        vs = ttk.Scrollbar(wrap, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<Double-1>", self.on_dblclick)
        self.tree.bind("<Button-3>", lambda e: self._popup(self.tree, e))
        self.tree.bind("<Control-f>", lambda e: (self.ent_find_map.focus_set(), "break")[1])
        return page

    # ------------------------------------------------------------ 页签二
    def _page_rule(self):
        page = tk.Frame(self.stack, bg=T.BG0)
        p1 = T.Panel(page, "① 选择规则", accent=T.VIOLET, pad=8)
        self.panel_rule = p1
        p1.pack(fill="x")
        self.lb_rule_toggle = tk.Label(p1.head_right, text="收起 ▲", bg=p1.head["bg"],
                                       fg=T.CYAN, font=T.f(8, True), cursor="hand2")
        self.lb_rule_toggle.pack(side="right")
        self.lb_rule_toggle.bind("<Button-1>", lambda e: self._toggle("rule"))
        # 两个动作按钮放进表头，卡片那一行只留规则卡，窄窗口也不会被挤掉
        T.HudButton(p1.head_right, "生成预览", self.make_preview, width=126, height=30,
                    color=T.GREEN, icon="◎").pack(side="right", padx=(0, 10))
        T.HudButton(p1.head_right, "还原默认", self._rule_revert, width=112, height=30,
                    color=T.SUB, icon="↺").pack(side="right")

        self.setup_rule = tk.Frame(p1.body, bg=T.PANEL)
        self.setup_rule.pack(fill="x")

        # 五张规则卡：点一下换规则
        r = tk.Frame(self.setup_rule, bg=T.PANEL)
        r.pack(fill="x")
        self.rule_cards = {}
        for key in RULE_ORDER:
            card = T.make_radio(r, RULE_NAME[key], self.var_rule, key, height=40,
                                on_click=lambda k=key: self._show_rule(k))
            card.pack(side="left", padx=(0, 6))
            self.rule_cards[key] = card
        T.make_radio(r, "全部文件", self.var_scope, "all").pack(side="right", padx=(0, 6))
        T.make_radio(r, "仅选中的", self.var_scope, "sel").pack(side="right", padx=(0, 6))

        # 当前在编辑哪一条，下方就只显示这一条的输入项
        self.rule_fields = tk.Frame(self.setup_rule, bg=T.PANEL)
        self.rule_fields.pack(fill="x", pady=(6, 0))

        # 预览区不要标题栏，直接就是数据表，能多挤出一行高度
        p2 = tk.Frame(page, bg=T.PANEL, highlightthickness=1,
                      highlightbackground=T.mix(T.PANEL, T.CUR["line2"], .7))
        p2.pack(fill="both", expand=True, pady=(8, 0))
        bar = tk.Frame(p2, bg=T.PANEL)
        bar.pack(fill="x", padx=10, pady=(8, 6), anchor="w")
        tk.Label(bar, textvariable=self.var_rule_stat, bg=T.PANEL, fg=T.TXT,
                 font=T.f(9, True)).pack(side="left")
        self.lb_rule_count = tk.Label(bar, text="", bg=T.PANEL, fg=T.DIM, font=T.f(8))
        self.lb_rule_count.pack(side="left", padx=(10, 0))
        T.HudButton(bar, "打开所在文件夹", self.open_selected_folder, width=128, height=32,
                    color=T.SUB).pack(side="right", padx=(6, 0))
        self.ent_find_rule = self._search_box(bar, self.var_find_rule)
        wrap = tk.Frame(p2, bg=T.PANEL)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree2 = ttk.Treeview(wrap, style="Game.Treeview", show="headings",
                                  columns=("name", "lv1", "lv2", "lv3", "new"))
        for cid, text, w, anchor in (("name", "原文件名", 200, "w"),
                                     ("lv1", "一级文件夹", 260, "w"),
                                     ("lv2", "二级文件夹", 220, "w"),
                                     ("lv3", "三级文件夹", 210, "w"),
                                     ("new", "新文件名", 240, "w")):
            self.tree2.heading(cid, text=text)
            self.tree2.column(cid, width=w, anchor=anchor,
                              stretch=(cid in ("lv1", "lv2", "lv3", "new")))
        vs = ttk.Scrollbar(wrap, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=self.tree2.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", style="Game.Horizontal.TScrollbar",
                           command=self.tree2.xview)
        self.tree2.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.tree2.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.tree2.bind("<Double-1>", self.edit_cell)
        self.tree2.bind("<Button-3>", lambda e: self._popup(self.tree2, e))
        self.tree2.bind("<Control-f>", lambda e: (self.ent_find_rule.focus_set(), "break")[1])
        self._show_rule("replace")
        self._refresh_rule_hint()
        return page

    # ------------------------------------------------------------ 规则：切换 / 应用 / 还原
    def _show_rule(self, key, expand=False):
        """只显示当前这条规则的输入项，别的先收起来"""
        self.rule_cur = key
        if str(self.var_rule.get()) != key:
            self.var_rule.set(key)
        for w in self.rule_fields.winfo_children():
            w.destroy()
        b = self.rule_fields
        if key == "replace":
            row = tk.Frame(b, bg=T.PANEL)
            row.pack(fill="x")
            tk.Label(row, text="查找", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_find, width=22).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="替换为", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_repl, width=22).pack(side="left", padx=6, ipady=2)
            T.make_check(row, "正则", self.var_regex, height=32).pack(side="left", padx=(4, 0))
            tk.Label(row, text="留空「替换为」＝把查到的删掉", bg=T.PANEL, fg=T.DIM,
                     font=T.f(8)).pack(side="left", padx=(10, 0))
        elif key == "affix":
            row = tk.Frame(b, bg=T.PANEL)
            row.pack(fill="x")
            tk.Label(row, text="前缀", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_prefix, width=16).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="后缀", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_suffix, width=16).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="加在文件名前面 / 后面（扩展名不在里面）", bg=T.PANEL, fg=T.DIM,
                     font=T.f(8)).pack(side="left", padx=(10, 0))
        elif key == "cut":
            row = tk.Frame(b, bg=T.PANEL)
            row.pack(fill="x")
            tk.Label(row, text="保留", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_radio(row, "前", self.var_cut_mode, "front", height=32).pack(
                side="left", padx=(4, 2))
            T.make_entry(row, self.var_cut_n1, width=4, mono=True).pack(side="left", ipady=2)
            tk.Label(row, text="位", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left",
                                                                          padx=(2, 10))
            T.make_radio(row, "后", self.var_cut_mode, "back", height=32).pack(
                side="left", padx=(4, 2))
            T.make_entry(row, self.var_cut_n2, width=4, mono=True).pack(side="left", ipady=2)
            tk.Label(row, text="位", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left",
                                                                          padx=(2, 10))
            T.make_radio(row, "第", self.var_cut_mode, "range", height=32).pack(
                side="left", padx=(4, 2))
            T.make_entry(row, self.var_cut_s, width=4, mono=True).pack(side="left", ipady=2)
            tk.Label(row, text="到", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left",
                                                                          padx=4)
            T.make_entry(row, self.var_cut_e, width=4, mono=True).pack(side="left", ipady=2)
            tk.Label(row, text="位（填 0 = 到最后）", bg=T.PANEL, fg=T.DIM,
                     font=T.f(8)).pack(side="left", padx=(4, 0))
            tk.Label(row, text="例：AS103225 → 前 5 位 = AS103 ｜ 后 3 位 = 225",
                     bg=T.PANEL, fg=T.DIM, font=T.f(8)).pack(side="left", padx=(12, 0))
        elif key == "number":
            row = tk.Frame(b, bg=T.PANEL)
            row.pack(fill="x")
            tk.Label(row, text="编号主体", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_base, width=12).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="起始", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_start, width=5).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="补零位数", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_pad, width=5).pack(side="left", padx=6, ipady=2)
            T.make_radio(row, "替换整个名字", self.var_num_mode, "full", height=32).pack(
                side="left", padx=(12, 6))
            T.make_radio(row, "接在名字后面", self.var_num_mode, "append", height=32).pack(
                side="left")
            tk.Label(row, text="例：编号主体 JCD + 起始 1 + 补零 3 = JCD001", bg=T.PANEL,
                     fg=T.DIM, font=T.f(8)).pack(side="left", padx=(10, 0))
        else:
            row = tk.Frame(b, bg=T.PANEL)
            row.pack(fill="x")
            tk.Label(row, text="文件夹模板", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
            T.make_entry(row, self.var_tpl2, width=26).pack(side="left", padx=6, ipady=2)
            tk.Label(row, text="占位符 {1}{2}…=各级文件夹名，{n}=序号，{n:3}=补零，{原名}=原文件名",
                     bg=T.PANEL, fg=T.DIM, font=T.f(8)).pack(side="left", padx=6)
        tk.Label(b, textvariable=self.var_rule_hint, bg=T.PANEL, fg=T.CYAN,
                 font=T.f(8), anchor="w").pack(fill="x", pady=(3, 0))
        self._refresh_rule_hint()

    def _rule_revert(self):
        """还原默认：把当前这条规则的设置清回默认，并清掉旧预览"""
        k = self.rule_cur
        for name in RULE_FIELDS[k]:
            getattr(self, name).set(RULE_DEFAULTS.get(name, ""))
        self.var_rule.set(k)
        self.preview = []
        try:
            self.tree2.delete(*self.tree2.get_children())
        except (tk.TclError, AttributeError):
            pass
        self.var_rule_stat.set("")
        self.lb_rule_count.configure(text="")
        self._refresh_rule_hint()
        self._refresh_go()
        T.toast(self, "「%s」已还原为默认，重新点「生成预览」看结果" % RULE_NAME[k], T.SUB)

    def _refresh_rule_hint(self):
        k = self.rule_cur
        self.var_rule_hint.set("%s：%s" % (RULE_NAME[k], RULE_HINT[k]))
        try:
            self.var_rule_sum.set("当前：%s" % self._rule_brief())
        except (tk.TclError, AttributeError):
            pass
        try:
            self._refresh_level_hint()
        except (tk.TclError, AttributeError):
            pass

    def _rule_brief(self):
        """表头上那句摘要：当前这条规则现在到底会怎么改"""
        k = self.rule_cur
        if k == "replace":
            a, b = self.var_find.get(), self.var_repl.get()
            if not a:
                return "查找替换 · 还没填要查的字"
            return "查找替换 · 「%s」→「%s」" % (a, b or "删掉")
        if k == "affix":
            p, s = self.var_prefix.get(), self.var_suffix.get()
            if not p and not s:
                return "加前缀 / 后缀 · 还没填"
            return "加前缀 / 后缀 · %s…%s" % (p or "（空）", s or "（空）")
        if k == "cut":
            m = self.var_cut_mode.get()
            if m == "front":
                return "截取几位 · 保留前 %s 位" % self.var_cut_n1.get()
            if m == "back":
                return "截取几位 · 保留后 %s 位" % self.var_cut_n2.get()
            return "截取几位 · 第 %s 到 %s 位" % (self.var_cut_s.get(),
                                                 self.var_cut_e.get() or "末")
        if k == "number":
            way = "替换整个名字" if self.var_num_mode.get() == "full" else "接在名字后面"
            return "重新编号 · %s + 序号，%s" % (self.var_base.get() or "（空主体）", way)
        return "按文件夹模板 · %s" % (self.var_tpl2.get() or "（空模板）")

    def _refresh_level_hint(self):
        """把真实文件夹层级摆出来，告诉用户{1}{2}{3}各是什么"""
        rows = self._scope_rows() if self.app.rows else []
        if not rows:
            self.var_level_hint.set("文件夹层级：先选源文件夹并扫描，这里会显示一级 / 二级 / 三级分别是啥")
            return
        parts = rows[0].get("parts") or []
        names = ["一级", "二级", "三级"]
        bits = []
        for i, lab in enumerate(names):
            if i < len(parts):
                bits.append("%s＝%s" % (lab, parts[i]))
        if not bits:
            self.var_level_hint.set("文件夹层级：文件就在源文件夹根目录下，没有子层级")
            return
        self.var_level_hint.set("文件夹层级：%s　（模板里写 {1}{2}{3} 就取这几段）" % "　".join(bits))

    # ============================================================ 切换
    def switch(self, key):
        self.cur = key
        for k, btn in self.tabs.items():
            btn.set_active(k == key)
        self.pages[key].lift()
        self._refresh_go()
        if key == "rule" and self.app.rows and not self.preview:
            self.make_preview(quiet=True, collapse=False)

    # ------------------------------------------------------------ 设置区收起 / 展开
    def _toggle(self, which):
        if which == "map":
            show = not bool(self.setup_map.winfo_manager())
        else:
            show = not bool(self.setup_rule.winfo_manager())
        self._set_setup(which, show)

    def _collapse(self, which):
        self._set_setup(which, False)

    def _set_setup(self, which, show):
        """收起设置区，把竖向空间让给表格"""
        if which == "map":
            frame, lab, panel = self.setup_map, self.lb_map_toggle, self.panel_map
        else:
            frame, lab, panel = self.setup_rule, self.lb_rule_toggle, self.panel_rule
        if show:
            frame.pack(fill="x")
            panel.collapse(False)
            lab.configure(text="收起 ▲")
        else:
            if frame.winfo_manager():
                frame.pack_forget()
            panel.collapse(True)
            lab.configure(text="展开 ▼")
        try:
            self.update_idletasks()
        except tk.TclError:
            pass

    def on_show(self):
        self._refresh_go()
        # 切回来时如果已有文件还没预览过，直接补一份
        if self.cur == "rule" and self.app.rows and not self.preview:
            self.make_preview(quiet=True, collapse=False)
        elif self.cur == "map" and self.records and not self.results:
            self.run_match(silent=True)

    def auto_preview(self, show_files=False):
        """扫描/换文件夹后自动出结果，不用再点「生成预览」或「开始匹配」"""
        if not self.app.rows:
            return
        if self.cur == "rule":
            # 规则区不能跟着收起来：自定义改名是默认页，规则控件得让人一眼看到
            self.make_preview(quiet=True, collapse=False)
        elif self.records:
            self.run_match(silent=True)
        elif show_files:
            # 还没导入编号表：先把文件列表按当前规则列出来，别让人对着空表
            self.switch("rule")
            self.make_preview(quiet=True, collapse=False)

    def selected_rows(self):
        out = []
        try:
            if self.cur == "map":
                for iid in self.tree.selection():
                    i = int(iid)
                    if 0 <= i < len(self.results):
                        out.append(self.results[i]["row"])
            else:
                for iid in self.tree2.selection():
                    i = int(iid)
                    if 0 <= i < len(self.preview):
                        out.append(self.preview[i]["row"])
        except (ValueError, tk.TclError):
            return []
        return out

    def _refresh_go(self):
        if self.cur == "map":
            n = len([it for it in self.results
                     if it["new"] and it["new"] != it["row"]["name"] and it["status"] != "无需修改"])
        else:
            n = len([it for it in self.preview if it["ok"] and it["new"] != it["row"]["name"]])
        mode = "改名" if self.var_mode.get() == "direct" else "导出副本"
        self.var_go_info.set("本次将%s %d 个文件" % (mode, n))
        self.btn_go.set_enabled(n > 0)

    def _on_mode(self):
        if self.var_mode.get() == "export" and not self.var_dst.get().strip():
            self.var_dst.set(self._default_dst())
        self._refresh_go()

    def _default_dst(self):
        base = (self.app.root_dir or "").rstrip("\\/") or os.path.expanduser("~")
        return "%s_改名导出_%s" % (base, datetime.datetime.now().strftime("%Y%m%d_%H%M"))

    # ============================================================ 编号表
    def pick_table(self):
        path = filedialog.askopenfilename(
            title="选择编号表 / 对照表", parent=self,
            filetypes=[("表格文件", "*.xlsx *.xlsm *.csv *.txt"), ("所有文件", "*.*")])
        if path:
            self.load_table(path)

    def load_table(self, path):
        def worker(report, state):
            report(1, 3, "读取表格…")
            rows = cb.read_table(path)
            report(2, 3, "识别表头…")
            headers, records = cb.table_to_records(rows)
            report(3, 3, "完成")
            return headers, records

        def done(res):
            self.headers, self.records = res
            self.cols = cb.detect_cols(self.headers)
            self.var_table.set(path)
            for w in self.chip_row.winfo_children():
                w.destroy()
            for key, label in (("name_col", "名称列"), ("old_col", "旧编码列"),
                               ("new_col", "新编码列"), ("res_col", "编号列")):
                col = self.cols.get(key, "")
                T.Chip(self.chip_row, "%s：%s" % (label, col or "未识别"),
                       T.GREEN if col else T.RED, T.PANEL).pack(side="left", padx=(6, 0))
            T.Chip(self.chip_row, "%d 行" % len(self.records), T.CYAN, T.PANEL).pack(
                side="left", padx=(6, 0))
            self.var_info.set(os.path.basename(path))
            self.var_map_sum.set("对应表 %s（%d 行） ｜ 模板 %s"
                                 % (os.path.basename(path), len(self.records),
                                    self.var_tpl.get()))
            vals = list(cb.TEMPLATE_PRESETS) + ["{%s}" % h for h in self.headers]
            vals += ["{水库名称}{解算点标号}质检报告", "{水库名称}{新编码}质检报告"]
            self.cb_tpl.configure(values=vals)
            self.cb_key.configure(values=["自动判断（推荐）", "只按名称", "只按旧编码",
                                          "只按新编码", "只按编号"] + list(self.headers))
            if not self.cols["name_col"]:
                T.toast(self, "没识别到「名称」列，请在匹配依据里手动选一列", T.GOLD, 3200)
            T.toast(self, "对应表已导入：%d 行" % len(self.records), T.GREEN)
            if self.app.rows:
                self.run_match(silent=True)

        T.run_task(self, "正在读取对应表…", worker, done, total=3)

    def _key_col(self):
        choice = self.var_key.get()
        if choice.startswith("自动判断"):
            return "", True
        mapping = {"只按名称": "name_col", "只按旧编码": "old_col",
                   "只按新编码": "new_col", "只按编号": "res_col"}
        if choice in mapping:
            return self.cols.get(mapping[choice], ""), False
        return choice, False

    def run_match(self, silent=False):
        if not self.records:
            if not silent:
                messagebox.showinfo("先导入对应表", "请先点「选择文件…」导入你的编号表 / 对照表。",
                                    parent=self)
            return
        if not self.app.rows:
            if not silent:
                messagebox.showinfo("还没有文件", "请先在上方选择源文件夹并扫描。", parent=self)
            return
        tpl = (self.var_tpl.get() or "").strip()
        if not tpl:
            if not silent:
                messagebox.showinfo("模板不能为空", "写一个新文件名模板，例如 {水库名称}{解算点标号}质检报告",
                                    parent=self)
            return
        avail = set(self.headers) | {"水库名称", "旧编码", "新编码", "水库编号", "原名"}
        bad = [t for t in cb.TEMPLATE_TOKEN.findall(tpl) if t.strip() not in avail]
        if bad:
            if not silent:
                messagebox.showerror("模板里有不认识的占位符",
                                     "这些不是表里的列名：%s\n\n可用列名：%s"
                                     % ("、".join(bad), "、".join(sorted(avail))), parent=self)
            return

        rows = list(self.app.rows)
        key_col, auto_basis = self._key_col()
        cols = dict(self.cols)
        choice = self.var_key.get()
        if key_col and not auto_basis:
            if choice == "只按名称":
                cols["name_col"] = key_col
            elif choice == "只按旧编码":
                cols["old_col"] = key_col
            elif choice == "只按新编码":
                cols["new_col"] = key_col
            elif choice == "只按编号":
                cols["res_col"] = key_col
        require_name = self.var_req.get()
        search_path = self.var_path.get()
        use_key = key_col if (not auto_basis and key_col) else ""

        def worker(report, state):
            total = max(1, len(rows))
            report(0, total, "准备比对…")
            res = F.match_files(rows, self.records, cols, tpl,
                                require_name=require_name, key_col=use_key,
                                search_path=search_path)
            report(total, total, "比对完成")
            return res

        def done(res):
            self.results = res
            self.render_results()
            auto = sum(1 for r in self.results if r["status"].startswith("已匹配"))
            manual = len(self.results) - auto
            self.var_stat.set("共 %d 个文件 ｜ 可自动处理 %d ｜ 需人工 %d"
                              % (len(res), auto, manual))
            self.var_map_sum.set("对应表 %s（%d 行） ｜ 模板 %s"
                                 % (os.path.basename(self.var_table.get() or "-"),
                                    len(self.records), self.var_tpl.get()))
            self._collapse("map")
            self._refresh_go()
            if not silent:
                T.toast(self, "匹配完成：%d 个可自动改名" % auto, T.GREEN)
            self.app.cfg["tpl"] = tpl
            O.save_config(self.app.cfg)

        T.run_task(self, "正在按对应表匹配…", worker, done, total=max(1, len(rows)))

    def _map_visible(self, it):
        """搜索框 + 状态筛选：决定这一行要不要显示在表里"""
        kw = (self.var_find_map.get() or "").strip().lower()
        mode = self.var_flt_map.get()
        if mode == "只看可改名":
            if not (it["new"] and it["new"] != it["row"]["name"]):
                return False
        elif mode == "只看待人工":
            if it["status"].startswith("已匹配") or it["status"] == "无需修改":
                return False
        elif mode == "只看无需修改":
            if it["status"] != "无需修改":
                return False
        if not kw:
            return True
        row, rec = it["row"], it["rec"] or {}
        parts = [row["name"], str(it["new"]), it["status"]]
        if row["parts"]:
            parts.append(os.sep.join(row["parts"]))
        parts.extend(str(v) for v in rec.values())
        return kw in " ".join(parts).lower()

    def render_results(self):
        self.tree.delete(*self.tree.get_children())
        for st, ckey in STATUS_BASE.items():
            col = getattr(T, ckey.upper(), T.SUB) if ckey not in ("sub", "accent", "orange") else {
                "sub": T.SUB, "accent": T.CYAN, "orange": T.ORANGE}[ckey]
            self.tree.tag_configure(st, foreground=col, background=T.mix(T.PANEL, col, .07))
        shown = 0
        for i, it in enumerate(self.results):
            if not self._map_visible(it):
                continue
            row = it["row"]
            rec = it["rec"] or {}
            dir_txt = os.sep.join(row["parts"][-2:]) if row["parts"] else "（根目录）"
            vals = (row["name"], dir_txt,
                    rec.get(self.cols.get("name_col", ""), "") if rec else "—",
                    rec.get(self.cols.get("old_col", ""), "") if rec else "",
                    rec.get(self.cols.get("new_col", ""), "") if rec else "",
                    it["new"], it["status"])
            self.tree.insert("", "end", iid=str(i), values=vals, tags=(it["status"],))
            shown += 1
        total = len(self.results)
        self.lb_map_count.configure(
            text=("显示 %d / %d" % (shown, total)) if total else "")
        self._refresh_go()

    # ------------------------------------------------------------ 手动修正
    def on_dblclick(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col = self.tree.identify_column(event.x)
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        it = self.results[int(iid)]
        if col == "#2":
            self._reveal(it["row"]["path"])
        elif col == "#3":
            PickerDialog(self, it)
        elif col == "#6":
            self.edit_name(it, iid)

    def edit_name(self, it, iid):
        if self._editing:
            return
        bbox = self.tree.bbox(iid, "#6")
        if not bbox:
            return
        x, y, w, h = bbox
        var = tk.StringVar(value=it["new"] or "")
        ent = T.make_entry(self.tree, var, width=48)
        ent.place(x=x, y=y, width=max(w, 380), height=h)
        ent.focus_set()
        ent.select_range(0, "end")
        self._editing = True
        state = {"done": False}

        def finish(commit):
            if state["done"]:
                return
            state["done"] = True
            val = var.get().strip()
            try:
                ent.destroy()
            except tk.TclError:
                pass
            self._editing = False
            if commit and val:
                it["new"] = cb.make_new_name(it["row"]["name"], val)
                it["status"] = "手工指定"
            self.render_results()

        ent.bind("<Return>", lambda e: finish(True))
        ent.bind("<Escape>", lambda e: finish(False))
        ent.bind("<FocusOut>", lambda e: finish(True))

    def select_unmatched(self):
        existing = set(self.tree.get_children())
        sel = [str(i) for i, it in enumerate(self.results)
               if str(i) in existing
               and not it["status"].startswith("已匹配") and it["status"] != "无需修改"]
        self.tree.selection_set(sel)
        if sel:
            self.tree.see(sel[0])
            T.toast(self, "已选中 %d 个待人工的行" % len(sel), T.GOLD)
        elif self.results:
            T.toast(self, "当前筛选下没有待人工的行", T.SUB)

    def copy_names(self):
        names = [it["new"] for it in self.results if it["new"]]
        self.clipboard_clear()
        self.clipboard_append("\n".join(names))
        T.toast(self, "已复制 %d 个新文件名" % len(names), T.CYAN)

    # ============================================================ 规则预览
    def _scope_rows(self):
        if self.var_scope.get() == "sel":
            return self.app.selected_rows() or list(self.app.rows)
        return list(self.app.rows)

    def _new_stem(self, row, idx):
        """一次只用一种规则，做了什么就只做什么"""
        stem = os.path.splitext(row["name"])[0]
        key = self.var_rule.get()
        if key == "replace":
            find = self.var_find.get()
            if not find:
                return stem
            if self.var_regex.get():
                try:
                    return re.sub(find, self.var_repl.get(), stem)
                except re.error:
                    return stem
            return stem.replace(find, self.var_repl.get())
        if key == "affix":
            return "%s%s%s" % (self.var_prefix.get(), stem, self.var_suffix.get())
        if key == "cut":
            mode = self.var_cut_mode.get()

            def num(var, dft=0):
                try:
                    return int(str(var.get()).strip() or dft)
                except ValueError:
                    return dft

            if mode == "front":
                n = num(self.var_cut_n1)
                return stem[:n] if n > 0 else stem
            if mode == "back":
                n = num(self.var_cut_n2)
                return stem[-n:] if n > 0 else stem
            a = max(1, num(self.var_cut_s, 1))
            b = num(self.var_cut_e, 0)
            if b <= 0 or b > len(stem):
                b = len(stem)
            if a > b:
                return stem
            return stem[a - 1:b]
        if key == "number":
            try:
                start = int(self.var_start.get() or 1)
                pad = int(self.var_pad.get() or 0)
            except ValueError:
                start, pad = 1, 0
            num_txt = "%s%s" % (self.var_base.get(), str(start + idx).zfill(pad))
            return num_txt if self.var_num_mode.get() == "full" else "%s%s" % (stem, num_txt)
        return cb.apply_template(self.var_tpl2.get(), row, idx + 1)

    def make_preview(self, quiet=False, collapse=False):
        rows = self._scope_rows()
        if not rows:
            if not quiet:
                messagebox.showinfo("没有文件", "请先选择源文件夹并扫描，或先勾选要处理的文件。",
                                    parent=self)
            return
        self.preview = []
        seen = {}
        for i, row in enumerate(rows):
            new = cb.make_new_name(row["name"], self._new_stem(row, i))
            ok, _msg = cb.check_name(new)
            key = (os.path.dirname(row["path"]).lower(), new.lower())
            seen[key] = seen.get(key, 0) + 1
            self.preview.append({"row": row, "new": new if ok else "", "ok": ok})
        for it in self.preview:
            if it["ok"]:
                key = (os.path.dirname(it["row"]["path"]).lower(), it["new"].lower())
                it["dup"] = seen.get(key, 0) > 1
        self._fill_tree2()
        changed = sum(1 for it in self.preview if it["ok"] and it["new"] != it["row"]["name"])
        self.var_rule_stat.set("共 %d 个文件 ｜ %d 个会被改名" % (len(self.preview), changed))
        self._refresh_rule_hint()
        if collapse:
            self._collapse("rule")
        self._refresh_go()

    def _fill_tree2(self):
        """按搜索词把预览行填进表格（iid 仍用原下标，双击改名字不会串行）"""
        self.tree2.delete(*self.tree2.get_children())
        self.tree2.tag_configure("bad", foreground=T.RED, background=T.mix(T.PANEL, T.RED, .09))
        kw = (self.var_find_rule.get() or "").strip().lower()
        shown = 0
        for i, it in enumerate(self.preview):
            row = it["row"]
            parts = row.get("parts") or []
            lv = [parts[j] if j < len(parts) else "" for j in range(3)]
            hay = " ".join([row["name"], it["new"]] + lv).lower()
            if kw and kw not in hay:
                continue
            text = it["new"] if it["ok"] else "-- 名字不合法，跳过 --"
            if it.get("dup"):
                text += "   ← 与本目录其它文件重名"
            self.tree2.insert("", "end", iid=str(i),
                              values=(row["name"], lv[0], lv[1], lv[2], text),
                              tags=() if it["ok"] else ("bad",))
            shown += 1
        total = len(self.preview)
        self.lb_rule_count.configure(
            text=("显示 %d / %d" % (shown, total)) if total else "")
        self._refresh_level_hint()

    def edit_cell(self, event):
        col = self.tree2.identify_column(event.x)
        if col in ("#2", "#3", "#4"):
            iid0 = self.tree2.identify_row(event.y)
            if iid0:
                self._reveal(self._row_path(self.tree2, iid0))
            return
        if col != "#5":
            return
        iid = self.tree2.identify_row(event.y)
        if not iid:
            return
        bbox = self.tree2.bbox(iid, "#5")
        if not bbox:
            return
        x, y, w, h = bbox
        it = self.preview[int(iid)]
        var = tk.StringVar(value=it["new"])
        ent = T.make_entry(self.tree2, var)
        ent.place(x=x, y=y, width=max(w, 340), height=h)
        ent.focus_set()
        ent.select_range(0, "end")

        def done(_e=None):
            val = var.get().strip()
            try:
                ent.destroy()
            except tk.TclError:
                pass
            if val:
                it["new"] = val
                it["ok"] = cb.check_name(val)[0]
                self.tree2.set(iid, "new", val)
                self._refresh_go()

        ent.bind("<Return>", done)
        ent.bind("<FocusOut>", done)

    # ============================================================ 执行
    def _collect(self):
        if self.cur == "map":
            items = [it for it in self.results
                     if it["new"] and it["new"] != it["row"]["name"]
                     and it["status"] != "无需修改"]
        else:
            if not self.preview:
                self.make_preview()
            items = [it for it in self.preview if it["ok"] and it["new"] != it["row"]["name"]]
        return [(it["row"]["path"], it["new"]) for it in items]

    def pick_dst(self):
        init = self.app.root_dir or os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择导出目标文件夹", initialdir=init, parent=self)
        if d:
            self.var_dst.set(os.path.normpath(d))

    def execute(self):
        pairs = self._collect()
        if not pairs:
            messagebox.showinfo("没有要处理的", "当前没有需要改名或导出的文件。\n"
                                "先在「编号表匹配」里点开始匹配，或在「规则批量」里生成预览。",
                                parent=self)
            return
        bad = [(os.path.basename(p), n) for p, n in pairs if not cb.check_name(n)[0]]
        if bad:
            messagebox.showerror("有名字不合法", "例如：%s → %s\n请先把不合法的名字改掉。"
                                 % bad[0], parent=self)
            return
        mode = self.var_mode.get()
        dst = self.var_dst.get().strip() or self._default_dst()
        root_dir = self.app.root_dir
        if mode == "export":
            self.var_dst.set(dst)
            if root_dir and os.path.normcase(os.path.abspath(dst)).startswith(
                    os.path.normcase(os.path.abspath(root_dir))):
                if not messagebox.askokcancel(
                        "注意", "导出目录在源文件夹内部，导出后再扫描会把副本也算进来。\n继续吗？",
                        parent=self):
                    return
        keep = self.var_keep.get()

        if mode == "direct":
            def worker(report, state):
                return O.rename_pairs(pairs, progress=report, cancel=state)
            title = "正在改名（%d 个文件）" % len(pairs)
        else:
            def worker(report, state):
                return O.export_copy(pairs, root_dir, dst, keep_tree=keep,
                                     progress=report, cancel=state)
            title = "正在导出副本（%d 个文件）" % len(pairs)

        def done(res):
            ok, errs = res
            if mode == "direct":
                msg = "改名完成：成功 %d 个" % len(ok)
                if errs:
                    msg += "，失败 %d 个" % len(errs)
                self.results, self.preview = [], []
                self.tree.delete(*self.tree.get_children())
                self.tree2.delete(*self.tree2.get_children())
                self.var_stat.set("")
                self.var_rule_stat.set("")
                self.app.rescan(quiet=True, after=self._after_direct)
                messagebox.showinfo("完成", msg + "\n\n（可在右上角点「撤销上次」回退）", parent=self)
            else:
                msg = "导出完成：%d 个文件\n目标：%s" % (len(ok), dst)
                if errs:
                    msg += "\n失败 %d 个" % len(errs)
                messagebox.showinfo("完成", msg, parent=self)
                O.open_folder(dst)
            self._refresh_go()

        T.run_task(self, title, worker, done, total=max(1, len(pairs)))

    def _after_direct(self):
        # 改名后自动重新匹配一次，让列表与新文件名对齐
        if self.records and self.app.rows:
            self.run_match(silent=True)
        elif self.cur == "rule" and self.app.rows:
            self.make_preview()


class PickerDialog(tk.Toplevel):
    """从表里挑一行套用"""

    def __init__(self, parent, item):
        super().__init__(parent)
        self.parent = parent
        self.item = item
        self.title("从对应表里挑一行")
        T.fit_screen(self, 900, 560, 90)
        self.configure(bg=T.BG0)
        self.transient(parent)

        wrap = T.Panel(self, "全部记录（双击一行套用）", accent=T.CYAN, pad=10)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        top = tk.Frame(wrap.body, bg=T.PANEL)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="搜索", bg=T.PANEL, fg=T.SUB, font=T.f(9)).pack(side="left")
        self.var_kw = tk.StringVar()
        e = T.make_entry(top, self.var_kw, width=30)
        e.pack(side="left", padx=8, ipady=3)
        e.focus_set()
        self.var_kw.trace_add("write", lambda *a: self.fill())

        cols = ("seq", "name", "res", "old", "new")
        self.tree = ttk.Treeview(wrap.body, style="Game.Treeview", show="headings", columns=cols)
        for cid, text, w in (("seq", "序号", 70), ("name", "名称", 240),
                             ("res", "编号", 120), ("old", "旧编码", 120), ("new", "新编码", 120)):
            self.tree.heading(cid, text=text)
            self.tree.column(cid, width=w, anchor="center" if cid != "name" else "w")
        vs = ttk.Scrollbar(wrap.body, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.apply())
        self.fill()
        T.HudButton(self, "套用选中行", self.apply, width=150, height=38,
                    color=T.GREEN, icon="✓").pack(pady=(0, 12))
        self.grab_set()

    def fill(self):
        kw = (self.var_kw.get() or "").strip().lower()
        c = self.parent.cols
        self.tree.delete(*self.tree.get_children())
        n = 0
        for i, rec in enumerate(self.parent.records):
            txt = " ".join(str(v) for v in rec.values()).lower()
            if kw and kw not in txt:
                continue
            self.tree.insert("", "end", iid=str(i),
                             values=(rec.get("序号", ""),
                                     rec.get(c.get("name_col", ""), ""),
                                     rec.get(c.get("res_col", ""), ""),
                                     rec.get(c.get("old_col", ""), ""),
                                     rec.get(c.get("new_col", ""), "")))
            n += 1
            if n > 800:
                break

    def apply(self):
        sel = self.tree.selection()
        if not sel:
            return
        rec = self.parent.records[int(sel[0])]
        p = self.parent
        tpl = p.var_tpl.get().strip() or "{水库名称}{新编码}"
        name = cb.build_new_name(tpl, rec, p.cols, os.path.splitext(self.item["row"]["name"])[0])
        name = cb.make_new_name(self.item["row"]["name"], name)
        self.item["rec"] = rec
        self.item["new"] = name
        self.item["status"] = "手工指定"
        p.render_results()
        self.destroy()





