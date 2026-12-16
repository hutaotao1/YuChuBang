# -*- coding: utf-8 -*-
"""预处帮 · 文件预处理工作台（主程序入口）v5

通用文件操作平台：功能模块入口随主题变形（顶部大卡 / 左侧导航 / 顶部页签），
扫描文件夹时工作区里直接出进度条，改完立刻自动预览。
"""

import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import core_ops as O
import themes
import ui_theme as T
from ui_module_blank import PlaceholderModule
from ui_module_export import ExportModule
from ui_module_merge import MergeModule
from ui_module_rename import RenameModule
from ui_module_rinex import RinexModule

VERSION = "v7.8.1"
UI_VER = 7

MODULES = [
    {"key": "rename", "icon": "▤", "title": "批量改名", "sub": "自定义 / 编号表匹配",
     "color": "CYAN", "real": True},
    {"key": "export", "icon": "⤓", "title": "批量导出", "sub": "复制副本，源文件不动",
     "color": "GOLD", "real": True},
    {"key": "rinex", "icon": "✂", "title": "RINEX 切分合并", "sub": "GFZRNX 切分 · 合并",
     "color": "GREEN", "real": True},
    {"key": "merge", "icon": "⇉", "title": "批量合并", "sub": "同名表格 / 目录汇总",
     "color": "VIOLET", "real": True},
    {"key": "convert", "icon": "⇄", "title": "格式转换", "sub": "HTML / Word → PDF",
     "color": "VIOLET", "real": False,
     "name": "格式转换",
     "desc": "把选中的文件批量转成另一种格式，例如 HTML 转 PDF、Word 转 PDF、图片转 JPG。",
     "plans": ["HTML / 网页 → PDF（整页导出，保留表格样式）",
               "Word / Excel → PDF",
               "图片格式互换（含批量压缩体积）",
               "转换结果可以直接导出到新文件夹，源文件不动"]},
    {"key": "image", "icon": "◫", "title": "图片处理", "sub": "缩放 / 水印 / 压缩",
     "color": "GREEN", "real": False,
     "name": "图片处理",
     "desc": "批量改尺寸、加水印、压缩体积、统一命名，适合整理报告截图和现场照片。",
     "plans": ["批量缩放（按长边 / 固定宽高）",
               "批量加水印（文字或 Logo，可调位置透明度）",
               "压缩体积（保画质瘦身，适合发微信）",
               "按拍摄时间或表格清单批量重命名"]},
    {"key": "dedup", "icon": "⧉", "title": "文件查重", "sub": "内容指纹 / 同名文件",
     "color": "ORANGE", "real": False,
     "name": "文件查重",
     "desc": "找出内容重复或名字重复的文件，先看清单再决定删谁，避免误删。",
     "plans": ["按内容指纹查重（同一份文件改了名字也能认出来）",
               "按文件名查重（跨文件夹的同名文件）",
               "重复清单导出成表格，标注建议保留哪一个",
               "一键把多余的副本移到「待删除」文件夹"]},
    {"key": "pack", "icon": "⧈", "title": "批量压缩", "sub": "按文件夹打包 zip",
     "color": "RED", "real": False,
     "name": "批量压缩",
     "desc": "按文件夹或按清单打包成 zip，方便一次性发送和归档。",
     "plans": ["每个子文件夹各打一个包（按项目 / 按水库）",
               "整体打一个包，保留目录层级",
               "打包时跳过临时文件和大体积无关文件",
               "压缩包命名可套用表格里的编号"]},
]

ABOUT_META = {"key": "about", "icon": "⚙", "title": "关于与设置"}


def _res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, name)
    if not os.path.exists(path):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    return path


class AboutModule(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG0)
        self.app = app
        box = T.Panel(self, "预处帮 · 文件预处理工作台", accent=T.CYAN, pad=14)
        box.pack(fill="x")
        for line in ("版本：%s（通用文件操作平台，改名只是其中一个组件）" % VERSION,
                     "改名组件：支持自选文件后缀、编号表匹配、规则批量、直接改名或导出副本",
                     "RINEX 组件：调用本机 gfzrnx 做切分 / 对半合并 / 全部合并，源文件只读不改",
                     "数据目录：%s" % O.DATA_DIR,
                     "配置文件：%s" % O.CONFIG_PATH):
            tk.Label(box.body, text=line, bg=T.PANEL, fg=T.SUB, font=T.f(9),
                     anchor="w").pack(fill="x", pady=2)
        row = tk.Frame(box.body, bg=T.PANEL)
        row.pack(fill="x", pady=(12, 0))
        T.HudButton(row, "打开数据目录", lambda: O.open_folder(O.DATA_DIR), width=156,
                    height=36, color=T.CYAN, icon="▤").pack(side="left")
        T.HudButton(row, "打开配置文件夹", lambda: O.open_folder(os.path.dirname(O.CONFIG_PATH)),
                    width=176, height=36, color=T.SUB, icon="⚙").pack(side="left", padx=8)

        th = T.Panel(self, "界面风格", accent=T.VIOLET, pad=14)
        th.pack(fill="x", pady=(10, 0))
        tk.Label(th.body, text="点右上角风格按钮随时切换，一共 %d 套，功能模块都在左侧竖排导航，"
                 "每套的配色、字体、圆角、按钮形状都不一样：" % len(themes.THEMES),
                 bg=T.PANEL, fg=T.SUB, font=T.f(9), anchor="w").pack(fill="x")
        for thm in themes.THEMES:
            row = tk.Frame(th.body, bg=T.PANEL)
            row.pack(fill="x", pady=(8, 0))
            dots = tk.Canvas(row, width=44, height=18, bg=T.PANEL, highlightthickness=0)
            dots.pack(side="left")
            T.round_rect(dots, 0, 4, 13, 15, 2, fill=thm["accent"], outline="")
            T.round_rect(dots, 15, 4, 28, 15, 2, fill=thm["accent2"], outline="")
            T.round_rect(dots, 30, 4, 43, 15, 2, fill=thm["panel3"],
                         outline=thm["line"])
            tk.Label(row, text=thm["name"], width=10, anchor="w", bg=T.PANEL,
                     fg=T.CYAN if thm["key"] == T.CUR["key"] else T.TXT,
                     font=T.f(9, thm["key"] == T.CUR["key"])).pack(side="left", padx=(4, 0))
            tk.Label(row, text=thm["desc"], bg=T.PANEL, fg=T.DIM,
                     font=T.f(9)).pack(side="left")

        log = T.Panel(self, "操作记录", accent=T.GOLD, pad=14)
        log.pack(fill="x", pady=(10, 0))
        tk.Label(log.body, text="每一次改名、撤销都会记到：%s" % O.cb.LOG_PATH,
                 bg=T.PANEL, fg=T.SUB, font=T.f(9), anchor="w").pack(fill="x")
        T.HudButton(log.body, "打开操作记录", self._open_log, width=170, height=36,
                    color=T.GOLD, icon="⧉").pack(anchor="w", pady=(10, 0))

    def _open_log(self):
        try:
            os.startfile(O.cb.LOG_PATH)
        except OSError:
            messagebox.showinfo("还没有记录", "目前还没有操作记录。", parent=self)


class App:
    def __init__(self):
        self.cfg = O.load_config()
        # 界面语言整体换代：老配置里的风格 key 全部作废，重置一次到新默认
        if self.cfg.get("ui_ver") != UI_VER:
            self.cfg["ui_ver"] = UI_VER
            self.cfg["theme"] = themes.DEFAULT
            O.save_config(self.cfg)
        T.apply_theme(self.cfg.get("theme") or themes.DEFAULT)
        self.theme_key = T.CUR["key"]
        self.root_dir = self.cfg.get("root", "")
        self.exts_text = self.cfg.get("exts", "html;htm")
        self.rows = []
        self.cur = "rename"
        self.mods = {}
        self.tiles = {}
        self.menu = None
        self._scan_busy = False

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("预处帮 · 文件预处理工作台 %s" % VERSION)
        self.root.configure(bg=T.BG0)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        try:
            ico = _res("icon.ico")
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except tk.TclError:
            pass
        T.setup_style(self.root)
        T.fit_screen(self.root, 1440, 950, 46)
        self.var_count = tk.StringVar(value="共 0 个文件", master=self.root)
        
        self.var_path = tk.StringVar(value="", master=self.root)
        self.var_exts = tk.StringVar(value=self.exts_text, master=self.root)
        self._render()
        self.root.deiconify()
        self.root.after(160, lambda: T.center(self.root))
        self.root.after(400, self._startup_scan)

    # ============================================================ 渲染
    def _render(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.mods, self.tiles = {}, {}
        self.menu = None
        T.setup_style(self.root)

        self.bg = T.Backdrop(self.root)
        self.bg.place(x=0, y=0, relwidth=1, relheight=1)

        pad = {"comic": 14, "corporate": 16, "apple": 22, "linear": 10}.get(
            T.CUR.get("style"), 14)
        self.shell = tk.Frame(self.root, bg=T.BG0)
        self.shell.place(x=pad, y=pad, relwidth=1, relheight=1,
                         width=-pad * 2, height=-pad * 2)

        self._build_status(self.shell)

        # 功能选择统一放左侧：四套风格都只有一条竖向导航栏
        body = tk.Frame(self.shell, bg=T.BG0)
        body.pack(fill="both", expand=True, pady=(0, 0))
        self._build_rail(body)
        content = tk.Frame(body, bg=T.BG0)
        content.pack(side="left", fill="both", expand=True)
        self._build_workspace(content)
        self.host = tk.Frame(content, bg=T.BG0)
        self.host.pack(fill="both", expand=True, pady=(8, 0))

        self._show(self.cur)
        self._refresh_workspace()

    # ------------------------------------------------------------ 状态栏
    def _build_status(self, shell):
        style = T.CUR.get("style")
        if style == "linear":
            bg, fg, fg2, hh = T.PANEL, T.SUB, T.DIM, 30
        elif style == "comic":
            bg, fg, fg2, hh = T.PANEL, T.TXT, T.DIM, 32
        elif style == "apple":
            bg, fg, fg2, hh = T.PANEL, T.SUB, T.DIM, 30
        else:
            bg, fg, fg2, hh = T.PANEL2, T.SUB, T.DIM, 30
        if style == "comic":
            top = tk.Frame(shell, bg=T.CUR["line2"], height=3)
            top.pack(side="bottom", fill="x", before=None)
        bar = tk.Frame(shell, bg=bg, height=hh)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        if style != "corporate":
            line = tk.Frame(bar, bg=T.CUR["line"], height=1)
            line.pack(side="top", fill="x")
        tk.Label(bar, textvariable=self.var_count, bg=bg, fg=fg,
                 font=T.f(9, True)).pack(side="left", padx=16, pady=6)
        tk.Label(bar, text="预处帮 %s   \u00b7   数据目录 %s" % (VERSION, O.DATA_DIR),
                 bg=bg, fg=fg2, font=T.f(8 if style == "linear" else 9)).pack(
            side="right", padx=16)

    # ------------------------------------------------------------ 左侧导航
    def _build_rail(self, body):
        style = T.CUR.get("style")
        rw = T.CUR.get("rail_w", 220)
        # 导航条本身压一层浅色底，模块做成玻璃卡片浮在上面
        rbg = T.mix(T.PANEL, T.PANEL2, .85 if not T.CUR.get("dark") else .55)
        rail = tk.Frame(body, bg=rbg, width=rw)
        rail.pack(side="left", fill="y", padx=(0, 12))
        rail.pack_propagate(False)
        inner = tk.Frame(rail, bg=rbg, highlightthickness=1,
                         highlightbackground=T.mix(rbg, T.CUR["line2"], .55))
        inner.pack(fill="both", expand=True)

        # 品牌：原来在顶栏，挪到导航最上面，省掉整条顶栏
        brand = tk.Frame(inner, bg=rbg)
        brand.pack(fill="x", padx=12, pady=(12, 8))
        cv = tk.Canvas(brand, width=32, height=32, bg=rbg, highlightthickness=0)
        cv.pack(side="left")
        T.round_rect(cv, 2, 2, 30, 30, 9, fill=T.ACCENT, outline="")
        cv.create_text(16, 16, text="预", fill=T.CUR["on_accent"],
                       font=(T.FONT, 13, "bold"))
        nm = tk.Frame(brand, bg=rbg)
        nm.pack(side="left", padx=(9, 0))
        tk.Label(nm, text="预处帮", bg=rbg, fg=T.TXT,
                 font=T.f(11, True)).pack(anchor="w")
        tk.Label(nm, text=VERSION, bg=rbg, fg=T.DIM,
                 font=T.f(8)).pack(anchor="w")

        cap = tk.Frame(inner, bg=rbg)
        cap.pack(fill="x", padx=16, pady=(14, 10))
        tk.Label(cap, text="功能模块", bg=rbg, fg=T.DIM,
                 font=T.f(9, True)).pack(side="left")
        tk.Label(cap, text="%d" % len(MODULES), bg=rbg, fg=T.CYAN,
                 font=T.fm(9, True)).pack(side="right")

        for i, meta in enumerate(MODULES, 1):
            item = T.NavItem(inner, meta["icon"], meta["title"], meta["sub"],
                             lambda k=meta["key"]: self._show(k),
                             color=getattr(T, meta["color"]), index=i, mode="rail",
                             badge=None if meta.get("real") else "开发中",
                             width=rw - 22,
                             height=52 if style == "linear" else 60,
                             bg=rbg)
            item.pack(fill="x", padx=10, pady=3)
            self.tiles[meta["key"]] = item

        foot = tk.Frame(inner, bg=rbg)
        foot.pack(side="bottom", fill="x", padx=16, pady=(6, 14))
        tk.Label(foot, text="预处帮 %s" % VERSION, bg=rbg, fg=T.DIM,
                 font=T.f(8 if style == "linear" else 9)).pack(anchor="w")
        tk.Label(foot, text="本地运行 \u00b7 不上传", bg=rbg, fg=T.DIM,
                 font=T.f(8)).pack(anchor="w")

        # 风格 / 设置 / 撤销 都挪到导航条底部，顶部只留标题，把竖向空间让给数据区
        tools = tk.Frame(inner, bg=rbg)
        tools.pack(side="bottom", fill="x", padx=12, pady=(4, 8))
        line = tk.Frame(tools, bg=T.mix(rbg, T.CUR["line2"], .55), height=1)
        line.pack(fill="x", pady=(0, 8))
        bw = rw - 34
        self.pill = T.ThemePill(tools, T.CUR, self.toggle_theme_menu, width=bw,
                                height=32, bg=rbg)
        self.pill.pack(fill="x", pady=(0, 6))
        row = tk.Frame(tools, bg=rbg)
        row.pack(fill="x")
        half = (bw - 6) // 2
        T.HudButton(row, "设置", self._go_about, width=half, height=30, color=T.SUB,
                    icon="\u2699", kind="ghost").pack(side="left")
        T.HudButton(row, "撤销上次", self.undo, width=bw - half - 6, height=30,
                    color=T.GOLD, icon="\u21ba", kind="ghost").pack(side="left",
                                                                  padx=(6, 0))

    # ------------------------------------------------------------ 工作区
    def _build_workspace(self, container):
        box = tk.Frame(container, bg=T.PANEL, highlightthickness=1,
                       highlightbackground=T.mix(T.PANEL, T.CUR["line2"], .7))
        box.pack(fill="x")
        self.work_box = box
        wbody = tk.Frame(box, bg=T.PANEL)
        wbody.pack(fill="x", padx=12, pady=(10, 6))

        r1 = tk.Frame(wbody, bg=T.PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text="源文件夹", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(side="left")
        ent = T.make_entry(r1, self.var_path, width=60, mono=True)
        ent.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        ent.configure(state="readonly")
        T.HudButton(r1, "选择文件夹", self.pick_root, width=136, height=34,
                    color=T.SUB, icon="▤").pack(side="left", padx=(0, 8))
        self.btn_scan = T.HudButton(r1, "扫描文件", self.scan, width=128, height=34,
                                    color=T.CYAN, icon="↻")
        self.btn_scan.pack(side="left")
        tk.Label(r1, textvariable=self.var_count, bg=T.PANEL, fg=T.CYAN,
                 font=T.f(9, True)).pack(side="left", padx=(12, 0))

        r2 = tk.Frame(wbody, bg=T.PANEL)
        r2.pack(fill="x", pady=(8, 0))
        tk.Label(r2, text="文件格式", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(side="left")
        e2 = T.make_entry(r2, self.var_exts, width=24, mono=True)
        e2.pack(side="left", padx=(8, 4), ipady=3)
        e2.bind("<FocusOut>", lambda ev: self._exts_changed())
        e2.bind("<Return>", lambda ev: self._exts_changed())
        tk.Label(r2, text="可直接手填，多个用分号隔开（html;pdf;docx），* 表示全部",
                 bg=T.PANEL, fg=T.DIM, font=T.f(9)).pack(side="left", padx=(2, 0))

        r3 = tk.Frame(wbody, bg=T.PANEL)
        r3.pack(fill="x", pady=(6, 0))
        self.chip_box = tk.Frame(r3, bg=T.PANEL)
        self.chip_box.pack(side="left")
        self._build_ext_chips()

        # 扫描进度条：平时收起，一开始扫描就原地展开
        self.scanbar = T.ScanBar(wbody, bg=T.PANEL)

    def _build_ext_chips(self):
        for w in self.chip_box.winfo_children():
            w.destroy()
        cur = O.parse_exts(self.exts_text)
        for label, val in O.EXT_PRESETS:
            on = O.parse_exts(val) == cur
            T.HudButton(self.chip_box, label, lambda v=val: self._apply_ext_preset(v),
                        width=T.btn_width(label, pad=46), height=30,
                        color=T.CYAN if on else T.SUB,
                        kind="primary" if on else "ghost").pack(side="left", padx=2)

    # ------------------------------------------------------------ 组件切换
    def _show(self, key):
        self.cur = key
        for k, tile in self.tiles.items():
            tile.set_active(k == key)
        # 工作区（源文件夹 / 文件格式）只服务于改名与导出，其它组件收起来腾地方
        try:
            if key in ("rename", "export"):
                self.work_box.pack(fill="x", before=self.host)
            else:
                self.work_box.pack_forget()
        except (tk.TclError, AttributeError):
            pass
        for w in self.host.winfo_children():
            w.pack_forget()
        mod = self.mods.get(key)
        if mod is None:
            mod = self._make_module(key)
            self.mods[key] = mod
        mod.pack(fill="both", expand=True)
        if hasattr(mod, "on_show"):
            mod.on_show()

    def _go_about(self):
        self._show("about")

    def _make_module(self, key):
        if key == "rename":
            return RenameModule(self.host, self)
        if key == "export":
            return ExportModule(self.host, self)
        if key == "rinex":
            return RinexModule(self.host, self)
        if key == "merge":
            return MergeModule(self.host, self)
        if key == "about":
            return AboutModule(self.host, self)
        meta = next((m for m in MODULES if m["key"] == key), None)
        return PlaceholderModule(self.host, self, meta)

    # ------------------------------------------------------------ 主题
    def toggle_theme_menu(self, pill):
        if self.menu is not None and not self.menu._closed:
            self.menu.close()
            self.menu = None
            return
        self.menu = T.ThemeMenu(self.root, pill, self._theme_picked)

    def _theme_picked(self, key, name):
        self.menu = None
        if key == self.theme_key:
            return
        self.theme_key = key
        self.cfg["theme"] = key
        O.save_config(self.cfg)
        T.apply_theme(key)
        T.setup_style(self.root)
        self._render()
        T.toast(self.root, "界面风格已切换：%s" % name, T.CUR["accent"])

    # ------------------------------------------------------------ 工作区动作
    def _refresh_workspace(self):
        self.var_path.set(self.root_dir or "（还没选，点右边「选择文件夹」）")
        self.var_exts.set(self.exts_text)
        self._refresh_count()

    def _refresh_count(self):
        self.var_count.set("共 %d 个文件" % len(self.rows) if self.rows else "共 0 个文件")

    def _exts_changed(self):
        txt = (self.var_exts.get() or "").strip()
        if txt == self.exts_text:
            return
        self.exts_text = txt
        self.cfg["exts"] = txt
        O.save_config(self.cfg)
        self._build_ext_chips()
        self.scan(quiet=True)

    def _apply_ext_preset(self, val):
        self.var_exts.set(val)
        self._exts_changed()

    def pick_root(self):
        init = self.root_dir if os.path.isdir(self.root_dir or "") else os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择要处理的根文件夹", initialdir=init, parent=self.root)
        if not d:
            return
        self.root_dir = os.path.normpath(d)
        self.cfg["root"] = self.root_dir
        O.save_config(self.cfg)
        self.var_path.set(self.root_dir)
        self.scan()

    def _startup_scan(self):
        if self.root_dir and os.path.isdir(self.root_dir):
            self.scan(quiet=True)

    # ------------------------------------------------------------ 扫描（内联进度）
    def scan(self, quiet=False, after=None):
        root = self.root_dir
        if not root or not os.path.isdir(root):
            if not quiet:
                messagebox.showinfo("先选文件夹", "请先点「选择文件夹」选一个要处理的根文件夹。",
                                    parent=self.root)
            return
        if self._scan_busy:
            return
        exts = O.parse_exts(self.exts_text)
        if not exts and not quiet:
            if not messagebox.askokcancel(
                    "提示", "文件格式写成「*」表示所有文件都扫，文件多时会慢一些。\n继续吗？",
                    parent=self.root):
                return
        self.cfg["exts"] = self.exts_text
        O.save_config(self.cfg)

        label = O.exts_label(exts)
        unit = label if label.endswith("文件") else label + " 文件"
        self._scan_busy = True
        self.btn_scan.set_text("扫描中…")
        self.btn_scan.set_enabled(False)
        try:
            self.scanbar.pack(fill="x")
        except tk.TclError:
            pass
        state = {"cancel": False}
        self.scanbar.show("正在载入文件夹 · 只收 %s" % unit,
                          cancel_cb=lambda: state.update(cancel=True))
        q = queue.Queue()
        t0 = time.time()

        def report(done, total, text=""):
            q.put(("p", done, total, text))

        def work():
            try:
                q.put(("ok", O.scan(root, exts, progress=report, cancel=state)))
            except Exception as exc:  # noqa: BLE001
                q.put(("err", exc))

        threading.Thread(target=work, daemon=True).start()
        alive = {"yes": True}

        def roll_up():
            self._scan_busy = False
            self.btn_scan.set_text("扫描文件")
            self.btn_scan.set_enabled(True)

        def poll():
            if not alive["yes"]:
                return
            finished = False
            try:
                while True:
                    msg = q.get_nowait()
                    if msg[0] == "p":
                        self.scanbar.set(
                            msg[1], msg[2],
                            "正在载入 %d/%d 个文件夹 · %s" % (msg[1], msg[2] or 0, msg[3] or ""))
                    elif msg[0] == "ok":
                        finished = True
                        alive["yes"] = False
                        roll_up()
                        self._scan_done(msg[1], quiet, after, t0, label, state)
                        return
                    else:
                        finished = True
                        alive["yes"] = False
                        roll_up()
                        self.scanbar.finish("扫描失败：%s" % msg[1], ok=False, ms=6000)
                        messagebox.showerror("扫描出错了", str(msg[1]), parent=self.root)
                        return
            except queue.Empty:
                pass
            if not finished:
                try:
                    self.root.after(80, poll)
                except tk.TclError:
                    pass

        self.root.after(80, poll)

    def _scan_done(self, rows, quiet, after, t0, label, state):
        self.rows = rows
        self._refresh_count()
        cost = time.time() - t0
        unit = label if label.endswith("文件") else label + " 文件"
        if state.get("cancel"):
            self.scanbar.finish("已取消 · 已载入 %d 个文件" % len(rows), ok=False)
        elif label.endswith("文件"):
            self.scanbar.finish("载入完成 · 共 %d 个文件 · 用时 %.1f 秒"
                                % (len(rows), cost), ok=True)
        else:
            self.scanbar.finish("载入完成 · 共 %d 个 %s 文件 · 用时 %.1f 秒"
                                % (len(rows), label, cost), ok=True)
        rn = self.mods.get("rename")
        mod = self.mods.get(self.cur)
        if hasattr(mod, "on_show") and not (rn is not None and mod is rn and rows):
            mod.on_show()
        if rn is not None and rows:
            try:
                rn.auto_preview(show_files=(not quiet) or len(rows) <= 2000)
            except Exception:  # noqa: BLE001
                pass
        if not quiet:
            T.toast(self.root, "扫描完成：%d 个 %s 文件" % (len(rows), label), T.GREEN)
        if after:
            after()

    def rescan(self, quiet=True, after=None):
        self.scan(quiet=quiet, after=after)

    def selected_rows(self):
        mod = self.mods.get(self.cur)
        if hasattr(mod, "selected_rows"):
            return mod.selected_rows()
        return []

    def undo(self):
        if not O.UNDO:
            T.toast(self.root, "没有可撤销的操作了", T.GOLD)
            return

        def worker(report, state):
            return O.undo_last(progress=report, cancel=state)

        def done(res):
            _n, msg = res
            T.toast(self.root, msg, T.GREEN)
            self.scan(quiet=True)

        T.run_task(self.root, "正在撤销上次改名…", worker, done, total=100)

    def on_close(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    app = App()
    app.root.mainloop()


if __name__ == "__main__":
    main()













