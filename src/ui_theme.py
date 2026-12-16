# -*- coding: utf-8 -*-
"""预处帮 · 界面组件库（纯 tkinter 手绘，支持多主题切换）"""

import queue
import random
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import themes

CUR = themes.get(themes.DEFAULT)

_COLOR_MAP = {
    "BG0": "bg0", "BG1": "bg1", "PANEL": "panel", "PANEL2": "panel2", "PANEL3": "panel3",
    "LINE": "line", "LINE2": "line2", "CYAN": "accent", "ACCENT": "accent",
    "VIOLET": "accent2", "ACCENT2": "accent2", "GOLD": "warn", "WARN": "warn",
    "GREEN": "ok", "OK": "ok", "RED": "danger", "DANGER": "danger",
    "ORANGE": "orange", "TXT": "text", "SUB": "sub", "DIM": "dim",
    "FONT": "font", "MONO": "mono", "ONACC": "on_accent", "TFONT": "title_font",
}

# 主题缺省开关：老主题没有这些键也能正常跑
_DEFAULTS = {"style": "corporate", "nav": "rail", "header": "topbar", "table": "zebra",
             "radius": 12, "btn_radius": 8, "bw": 1, "pill": False, "shadow": True,
             "rowheight": 30, "pad": 12, "on_accent": "#FFFFFF", "rail_w": 220,
             "title_font": "Microsoft YaHei UI", "dark": False, "backdrop": "flat"}


def __getattr__(name):
    if name in _COLOR_MAP:
        return CUR[_COLOR_MAP[name]]
    raise AttributeError(name)


def apply_theme(key):
    global CUR
    CUR = themes.get(key)
    for k, v in _DEFAULTS.items():
        CUR.setdefault(k, v)
    if not CUR.get("title_font"):
        CUR["title_font"] = CUR["font"]
    return CUR


# 字号统一抬一档：正文不再挤在 9pt，长表格看久了更舒服
_SCALE = {7: 8, 8: 9, 9: 10}


def f(size=10, bold=False, family=None):
    """正文字体：Linear 是紧凑型界面，整体小一档；漫画风字距松、字号略大"""
    s = _SCALE.get(size, size)
    st = CUR.get("style")
    if st == "linear" and s >= 10:
        s -= 1
    elif st == "comic" and s >= 10:
        s += 1
    weight = "bold" if bold else "normal"
    if st == "comic" and bold:
        weight = "bold"
    return (family or CUR["font"], s, weight)


def tf(size=16, bold=True):
    """标题字体：漫画用 Impact（爆炸字），其余用与正文同族的黑体加粗"""
    s = _SCALE.get(size, size)
    st = CUR.get("style")
    if st == "linear":
        s -= 1
    elif st in ("comic", "apple"):
        s += 2
    else:
        s += 1
    return (CUR["title_font"], s, "bold" if bold else "normal")


def fm(size=10, bold=False):
    return (CUR["mono"], _SCALE.get(size, size), "bold" if bold else "normal")


def mix(c1, c2, t):
    c1, c2 = c1.lstrip("#"), c2.lstrip("#")
    a = [int(c1[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(c2[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def round_rect(cv, x1, y1, x2, y2, r=10, **kw):
    r = max(0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    if r <= 1:
        return cv.create_rectangle(x1, y1, x2, y2, **kw)
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, splinesteps=32, **kw)


def draw_hgrad(cv, x1, y1, x2, y2, r, c1, c2):
    """圆角矩形内的横向渐变（Linear 主按钮的靛紫渐变专用）"""
    r = max(0.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    w = float(x2 - x1)
    if w <= 1:
        return
    for i in range(int(w)):
        x = x1 + i
        if r > 0 and (i < r or i > w - r):
            dx = (r - i) if i < r else (i - (w - r))
            dy = r - (max(0.0, r * r - dx * dx)) ** 0.5
        else:
            dy = 0.0
        cv.create_line(x, y1 + dy, x, y2 - dy, fill=mix(c1, c2, i / (w - 1)))


# ---------------------------------------------------------------- ttk 皮肤
def setup_style(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    style = CUR.get("style")
    head_bg = CUR["panel2"]
    head_fg = CUR["text"] if style == "comic" else CUR["sub"]
    st.configure("Game.Treeview",
                 background=CUR["panel"], fieldbackground=CUR["panel"],
                 foreground=CUR["text"], rowheight=CUR.get("rowheight", 30),
                 borderwidth=0, relief="flat", font=f(10),
                 bordercolor=CUR["panel"], lightcolor=CUR["panel"],
                 darkcolor=CUR["panel"])
    st.configure("Game.Treeview.Heading",
                 background=head_bg, foreground=head_fg, relief="flat",
                 borderwidth=0, font=f(10, True),
                 padding=(8, 9))
    st.map("Game.Treeview.Heading",
           background=[("active", mix(head_bg, CUR["accent"], .16))])
    st.map("Game.Treeview",
           background=[("selected", mix(CUR["panel"], CUR["accent"], .30))],
           foreground=[("selected", CUR["on_accent"])])
    for bar in ("Vertical", "Horizontal"):
        st.configure("Game.%s.TScrollbar" % bar, background=CUR["panel3"],
                     troughcolor=CUR["panel2"], bordercolor=CUR["panel2"],
                     lightcolor=CUR["panel2"], darkcolor=CUR["panel2"],
                     arrowcolor=CUR["sub"], relief="flat", width=11, borderwidth=0)
        st.map("Game.%s.TScrollbar" % bar,
               background=[("active", mix(CUR["panel3"], CUR["text"], .18))],
               arrowcolor=[("active", CUR["text"])],
               lightcolor=[("active", CUR["panel2"])],
               darkcolor=[("active", CUR["panel2"])])
    st.configure("Game.TCombobox", fieldbackground=CUR["panel2"], background=CUR["panel3"],
                 foreground=CUR["text"], arrowcolor=CUR["accent"], bordercolor=CUR["line2"],
                 lightcolor=CUR["line2"], darkcolor=CUR["line2"],
                 selectbackground=CUR["panel2"], selectforeground=CUR["text"], padding=4)
    st.map("Game.TCombobox", fieldbackground=[("readonly", CUR["panel2"])],
           foreground=[("readonly", CUR["text"])])
    root.option_add("*TCombobox*Listbox.background", CUR["panel2"])
    root.option_add("*TCombobox*Listbox.foreground", CUR["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", mix(CUR["panel"], CUR["accent"], .35))
    root.option_add("*TCombobox*Listbox.selectForeground", CUR["on_accent"])
    root.option_add("*TCombobox*Listbox.font", f(10))
    return st


# ---------------------------------------------------------------- 背景动画
class Backdrop(tk.Canvas):
    """四种主题四种背景动画"""

    def __init__(self, master, **kw):
        kw.setdefault("bg", CUR["bg0"])
        super().__init__(master, highlightthickness=0, bd=0, **kw)
        self._parts = []
        self._job = None
        self._t = 0
        self._size = (10, 10)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, _e=None):
        w, h = max(self.winfo_width(), 20), max(self.winfo_height(), 20)
        if (w, h) == self._size:
            return
        self._size = (w, h)
        self._paint_static()
        self._make_particles()
        if self._job is None:
            self._tick()

    def _paint_static(self):
        """静态底：四套规范各自的 surface，不做会闪的动画"""
        self.delete("bg")
        w, h = self._size
        style = CUR.get("backdrop")

        if style == "halftone":
            # 漫画：纯白纸 + 网点（印刷质感，间距 12px、约 18% 墨）
            self.create_rectangle(0, 0, w, h, fill=CUR["bg0"], outline="", tags="bg")
            ink = mix(CUR["bg0"], CUR["line2"], .18)
            step = 12
            for y in range(step // 2, h, step):
                for x in range(step // 2, w, step):
                    self.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5, fill=ink,
                                     outline="", tags="bg")
            return

        if style == "flat-dark":
            # Linear：近黑纯色，不用图案和渐变
            self.create_rectangle(0, 0, w, h, fill=CUR["bg0"], outline="", tags="bg")
            return

        # 企业简洁 / Apple：纯色画布（规范明确不允许渐变背景）
        self.create_rectangle(0, 0, w, h, fill=CUR["bg0"], outline="", tags="bg")

    def _make_particles(self):
        self._parts = []

    def _tick(self):
        """静态背景：不再做帧动画，避免长时间刷新带来的眼部疲劳"""
        return


StarField = Backdrop


# ---------------------------------------------------------------- 面板
class Panel(tk.Frame):
    """内容面板：五套风格各有各的表头语言（细线 / 机柜 / 无框 / 硬线 / 玻璃）"""

    HEAD_H = {"comic": 44, "corporate": 46, "apple": 52, "linear": 40}

    def __init__(self, master, title="", accent=None, pad=None, **kw):
        accent = accent or CUR["accent"]
        style = CUR.get("style")
        pad = CUR.get("pad", 12) if pad is None else pad
        self.style = style
        if style == "comic":
            edge, hw = CUR["line2"], 3
        elif CUR.get("shadow"):
            edge, hw = CUR["line"], 1
        else:
            edge, hw = CUR["line"], 1
        super().__init__(master, bg=CUR["panel"], bd=0, highlightthickness=hw,
                         highlightbackground=edge, highlightcolor=edge, **kw)
        self.accent = accent
        self.head = None
        self.head_right = None
        self.head_label_widget = None
        if title:
            hh = self.HEAD_H.get(style, 44)
            hbg = CUR["panel"]
            head = tk.Frame(self, bg=hbg, height=hh)
            head.pack(fill="x", side="top")
            head.pack_propagate(False)
            cv = tk.Canvas(head, width=24, height=hh, bg=hbg, highlightthickness=0)
            cv.pack(side="left", padx=(14 if style != "comic" else 12, 0))
            cy = hh / 2.0
            if style == "comic":
                # 墨块 + 黄色套印偏移
                cv.create_rectangle(6, cy - 6, 20, cy + 8, fill=CUR.get("yellow", "#FFCC00"),
                                    outline="")
                cv.create_rectangle(3, cy - 9, 17, cy + 5, fill=CUR["line2"], outline="")
            elif style == "corporate":
                cv.create_rectangle(5, cy - 8, 8, cy + 8, fill=accent, outline="")
            elif style == "apple":
                cv.create_oval(7, cy - 4, 15, cy + 4, fill=accent, outline="")
            else:
                cv.create_rectangle(7, cy - 7, 9, cy + 7, fill=accent, outline="")
            tfont = {"comic": tf(12), "corporate": f(11, True),
                     "apple": f(12, True), "linear": f(10, True)}.get(style, f(11, True))
            tk.Label(head, text=title, bg=hbg, fg=CUR["text"], font=tfont).pack(
                side="left", padx=(8 if style != "comic" else 6, 0))
            self.head_right = tk.Frame(head, bg=hbg)
            self.head_right.pack(side="right", padx=14)
            self.head = head
            if style != "apple":
                sh = 4 if style == "comic" else 1
                sep = tk.Canvas(self, height=sh, bg=hbg, highlightthickness=0)
                sep.pack(fill="x")

                def _paint(e, c=sep, s=style, hb=hbg, a=accent):
                    c.delete("all")
                    if s == "comic":
                        c.create_rectangle(0, 0, e.width, 4, fill=CUR["line2"], outline="")
                    elif s == "corporate":
                        c.create_line(0, 0, e.width, 0, fill=CUR["line"])
                    else:
                        c.create_line(0, 0, e.width, 0, fill=CUR["line"])
                sep.bind("<Configure>", _paint)
        self.pad = pad
        self.body = tk.Frame(self, bg=CUR["panel"])
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)

    def collapse(self, on=True):
        """收起面板内容区（只留表头），把空间让给其它面板"""
        if on:
            self.body.pack_configure(padx=0, pady=0)
            self.body.configure(height=1)
            self.body.pack_propagate(False)
        else:
            self.body.pack_propagate(True)
            self.body.configure(height=0)
            self.body.pack_configure(padx=self.pad, pady=self.pad)

    def head_label(self, text, color=None):
        bg = self.head["bg"] if self.head is not None else CUR["panel2"]
        lb = tk.Label(self.head_right, text=text, bg=bg,
                      fg=color or CUR["sub"], font=f(9))
        lb.pack(side="right")
        return lb


class Collapser:
    """把一块设置区收成一行：表头右侧挂一句摘要 + 「编辑 ▾」，点它展开 / 收起下面那块

    用法：col = Collapser(panel, [框1, 框2], summary_var)  →  col.set(False) 收起
    """

    def __init__(self, panel, frames, summary_var=None, open_text="编辑设置 ▾",
                 shut_text="收起设置 ▲"):
        self.panel = panel
        self.frames = list(frames) if isinstance(frames, (list, tuple)) else [frames]
        hbg = panel.head["bg"] if panel.head is not None else CUR["panel2"]
        self._open, self._shut = open_text, shut_text
        self._info = []
        for fr in self.frames:
            try:
                self._info.append(dict(fr.pack_info()))
            except tk.TclError:
                self._info.append({"fill": "x"})
        self.lb = tk.Label(panel.head_right, text=shut_text, bg=hbg, fg=CUR["accent"],
                           font=f(8, True), cursor="hand2")
        self.lb.pack(side="right")
        self.lb.bind("<Button-1>", lambda e: self.toggle())
        self.sum = None
        if summary_var is not None:
            self.sum = tk.Label(panel.head_right, textvariable=summary_var, bg=hbg,
                                fg=CUR["sub"], font=f(8))
            self.sum.pack(side="right", padx=(0, 12))
        self.showing = True

    def set(self, show):
        self.showing = bool(show)
        for fr, info in zip(self.frames, self._info):
            if self.showing:
                if not fr.winfo_manager():
                    keep = {k: v for k, v in info.items()
                            if k in ("fill", "expand", "padx", "pady", "side",
                                     "anchor", "ipadx", "ipady")}
                    keep.setdefault("fill", "x")
                    fr.pack(**keep)
            elif fr.winfo_manager():
                fr.pack_forget()
        self.lb.configure(text=self._shut if self.showing else self._open)

    def toggle(self):
        self.set(not self.showing)
        return "break"


class Divider(tk.Frame):
    def __init__(self, master, color=None, **kw):
        super().__init__(master, bg=color or CUR["line"], height=1, **kw)


# ---------------------------------------------------------------- 按钮
def btn_width(text, icon="", sub="", pad=40):
    """按当前字体量一下文字真实宽度，避免宽字体的主题把按钮字挤掉"""
    try:
        import tkinter.font as tkfont
        tw = tkfont.Font(font=f(10, True)).measure(text or "")
        if sub:
            tw = max(tw, tkfont.Font(font=f(8)).measure(sub))
    except (tk.TclError, ImportError):
        tw = len(text or "") * 13
    return tw + (24 if icon else 0) + pad


class HudButton(tk.Canvas):
    def __init__(self, master, text, command=None, width=190, height=46,
                 color=None, icon="", sub="", kind="primary"):
        color = color or CUR["accent"]
        width = max(width, btn_width(text, icon=icon, sub=sub))
        try:
            bg = master["bg"]
        except tk.TclError:
            bg = CUR["panel"]
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._text, self._command = text, command
        self._color, self._icon, self._sub, self._kind = color, icon, sub, kind
        self._bw, self._bh = width, height
        self._hover = False
        self._pressed = False
        self._enabled = True
        self._draw()
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        style = CUR.get("style")
        col = self._color if self._enabled else CUR["dim"]
        bg = self["bg"]
        onac = CUR.get("on_accent", "#FFFFFF")
        primary = self._kind == "primary" and col == CUR["accent"]
        r = CUR.get("btn_radius", CUR["radius"])
        if r >= 100:
            r = h / 2.0
        r = min(float(r), h / 2.0)
        hover = self._hover and self._enabled
        ink = CUR["line2"] if style == "comic" else CUR["line"]
        mark = None
        edge, ew = "", 0

        # ---------------- 四种规范的四套按钮外观
        if style == "comic":
            # 纸白 + 3px 墨线 + 硬阴影；主操作与 hover 都是漫画黄
            fill = CUR.get("yellow", "#FFCC00") if (primary or hover) else CUR["panel"]
            edge, ew = ink, 3
            fg = "#1A1A1A" if (primary or hover) else CUR["text"]
            fg2 = "#3D3D3D"
        elif style == "corporate":
            # 企业蓝实心 / 白底 1px 描边，圆角 8
            fill = mix(col, "#000000", .12) if (primary and hover) else (
                col if primary else (CUR["panel2"] if hover else CUR["panel"]))
            edge, ew = ("" if primary else CUR["line"]), (0 if primary else 1)
            fg = onac if primary else CUR["text"]
            fg2 = mix(onac, col, .22) if primary else CUR["dim"]
        elif style == "apple":
            # 全圆角药丸，白底无描边（第二层灰），系统蓝填充主操作
            fill = mix(col, "#FFFFFF", .12) if (primary and hover) else (
                col if primary else (CUR["panel2"] if hover else CUR["panel"]))
            edge, ew = ("" if primary else CUR["line"]), (0 if primary else 1)
            fg = onac if primary else CUR["text"]
            fg2 = mix(onac, col, .26) if primary else CUR["dim"]
        else:
            # Linear：主按钮靛紫渐变，其余白 3% 填充 + 1px 白 10% 边
            fill = col if primary else mix(CUR["panel"], "#FFFFFF", .06 if hover else .03)
            if primary:
                edge, ew = "", 0
            else:
                edge, ew = CUR["line"], 1
            fg = onac if primary else CUR["text"]
            fg2 = mix(onac, col, .30) if primary else CUR["dim"]

        if not self._enabled:
            fill = mix(bg, CUR["dim"], .12)
            edge, ew = (ink if style == "comic" else mix(bg, CUR["dim"], .35)), (2 if style == "comic" else 1)
            fg = fg2 = CUR["dim"]
            mark = CUR["dim"]

        # ---------------- 阴影：漫画硬套印，企业/苹果柔和，Linear 不用阴影
        if style == "comic" and self._enabled and not self._pressed:
            self.create_rectangle(4, 4, w - 1, h - 1, fill=ink, outline="")
        elif style in ("corporate", "apple") and self._enabled:
            sh = mix(bg, "#0F172A", .11 if hover else .07)
            round_rect(self, 2, 3, w - 2, h + 1, r, fill=sh, outline="")

        # ---------------- 底面
        if style == "linear" and primary and self._enabled:
            draw_hgrad(self, 1, 1, w - 1, h - 1, r, CUR["accent"], CUR["accent2"])
        elif style == "comic" and self._pressed and self._enabled:
            round_rect(self, 3, 3, w - 3, h - 3, r, fill=fill, outline=edge, width=ew)
        else:
            round_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline=edge, width=ew)

        tx = 20
        if mark:
            round_rect(self, 12, h / 2 - 6, 15, h / 2 + 6, 1, fill=mark, outline="")
            tx = 24
        if self._icon:
            self.create_text(tx, h / 2, text=self._icon,
                             fill=fg if (primary or style in ("comic", "corporate", "apple"))
                             else col,
                             font=(CUR["mono"], 14 if not self._sub else 13, "bold"),
                             anchor="w")
            tx += 24
        ty = h / 2 - 6 if self._sub else h / 2
        tfont = tf(10) if style == "comic" else f(10, True)
        self.create_text(tx, ty, text=self._text, anchor="w",
                         fill=fg if self._enabled else CUR["sub"], font=tfont)
        if self._sub:
            self.create_text(tx, h / 2 + 11, text=self._sub, anchor="w",
                             fill=fg2, font=f(8))

    def _enter(self, _e):
        if self._enabled:
            self._hover = True
            self._draw()

    def _leave(self, _e):
        self._hover = False
        self._draw()

    def _press(self, _e):
        if self._enabled:
            self._pressed = True
            self._draw()

    def _release(self, _e):
        self._pressed = False
        self._draw()
        if self._enabled and self._command:
            x, y = self.winfo_pointerxy()
            if 0 <= x - self.winfo_rootx() <= self._bw and 0 <= y - self.winfo_rooty() <= self._bh:
                self._command()

    def set_enabled(self, ok):
        self._enabled = bool(ok)
        self.configure(cursor="hand2" if ok else "arrow")
        self._draw()

    def set_text(self, text, sub=None):
        self._text = text
        if sub is not None:
            self._sub = sub
        self._draw()


class NavButton(tk.Canvas):
    """左侧导航项：图标 + 标题 + 副标题，选中时左侧亮条"""

    def __init__(self, master, icon, title, sub="", command=None,
                 width=214, height=56, accent=None):
        super().__init__(master, width=width, height=height, bg=CUR["panel"],
                         highlightthickness=0, bd=0, cursor="hand2")
        self._icon, self._title, self._sub = icon, title, sub
        self._command = command
        self._accent = accent or CUR["accent"]
        self._bw, self._bh = width, height
        self._active = False
        self._hover = False
        self._draw()
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False))
        self.bind("<Button-1>", lambda e: command and command())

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
        r = CUR["radius"]
        if self._active:
            round_rect(self, 2, 4, w - 4, h - 4, r,
                       fill=mix(CUR["panel"], self._accent, .18),
                       outline=mix(CUR["panel"], self._accent, .55))
            round_rect(self, 2, 10, 5, h - 10, 2, fill=self._accent, outline="")
        elif self._hover:
            round_rect(self, 2, 4, w - 4, h - 4, r,
                       fill=mix(CUR["panel"], self._accent, .08),
                       outline=mix(CUR["panel"], self._accent, .25))
        col = self._accent if self._active else (CUR["text"] if self._hover else CUR["sub"])
        self.create_text(24, h / 2 - (6 if self._sub else 0), text=self._icon, anchor="w",
                         fill=col, font=(CUR["mono"], 14, "bold"))
        self.create_text(52, h / 2 - (6 if self._sub else 0), text=self._title, anchor="w",
                         fill=CUR["text"] if self._active else col, font=f(10, True))
        if self._sub:
            self.create_text(52, h / 2 + 11, text=self._sub, anchor="w",
                             fill=CUR["dim"] if not self._active else CUR["sub"], font=f(8))


# ---------------------------------------------------------------- 功能模块卡
class NavItem(tk.Canvas):
    """功能入口，按主题切换三种形态

    mode="tile"  顶部大卡（冰川玻璃 / 奶油柔光）
    mode="rail"  左侧竖直导航（纸本墨刻 / 深海控制台）
    mode="tab"   顶部文字页签（极简黑白）
    """

    def __init__(self, master, icon, title, sub="", command=None, color=None,
                 enabled=True, badge=None, mode="tile", index=1, width=10, height=80,
                 bg=None):
        bg = bg or CUR["bg0"]
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._bg = bg
        self._icon, self._title, self._sub = icon, title, sub
        self._command, self._color = command, color or CUR["accent"]
        self._enabled, self._badge = enabled, badge
        self._mode, self._index = mode, index
        self._active = False
        self._hover = False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<ButtonRelease-1>", self._click)

    def _set(self, hover):
        self._hover = hover
        self._draw()

    def set_active(self, ok):
        self._active = bool(ok)
        self._draw()

    def _click(self, _e):
        if self._command:
            self._command()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 40)
        h = max(self.winfo_height(), 24)
        if self._mode == "rail":
            return self._draw_rail(w, h)
        if self._mode == "tab":
            return self._draw_tab(w, h)
        return self._draw_tile(w, h)

    # ---------------------------------------------------- 顶部大卡
    def _draw_tile(self, w, h):
        r = CUR["radius"]
        col = self._color
        base = CUR["panel"] if self._enabled else CUR["panel2"]
        if self._active:
            fill = mix(base, col, .15)
            edge, ew = mix(base, col, .85), 2
        elif self._hover:
            fill = mix(base, col, .07)
            edge, ew = mix(base, col, .40), 1
        else:
            fill = base
            edge, ew = (mix(CUR["bg0"], CUR["line2"], .30) if CUR.get("shadow")
                        else CUR["line"]), 1
        if CUR.get("shadow"):
            round_rect(self, 4, 5, w - 1, h - 1, r,
                       fill=mix(CUR["bg0"], CUR["line2"], .18), outline="")
            round_rect(self, 1, 1, w - 4, h - 4, r, fill=fill, outline=edge, width=ew)
        else:
            round_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline=edge, width=ew)
        if self._active:
            round_rect(self, 16, h - 7, w - 16, h - 4, 2, fill=col, outline="")

        cx0, cy0 = 15, h / 2 - 19
        chip_bg = mix(CUR["panel2"], col, .24 if self._enabled else 0)
        chip_r = h / 2 - 6 if CUR.get("pill") and CUR.get("bw") == 0 else min(11, r + 2)
        round_rect(self, cx0, cy0, cx0 + 38, cy0 + 38, chip_r, fill=chip_bg,
                   outline=mix(CUR["panel2"], col, .45 if self._enabled else 0), width=1)
        self.create_text(cx0 + 19, cy0 + 19, text=self._icon,
                         fill=col if self._enabled else CUR["dim"],
                         font=(CUR["mono"], 18, "bold"))
        tx = cx0 + 50
        self.create_text(tx, h / 2 - 10, text=self._title, anchor="w",
                         fill=CUR["text"] if self._enabled else CUR["sub"],
                         font=f(12, True))
        self.create_text(tx, h / 2 + 11, text=self._sub, anchor="w",
                         fill=CUR["sub"] if self._enabled else CUR["dim"], font=f(8))
        self._draw_badge(w)

    # ---------------------------------------------------- 左侧竖排导航
    def _draw_rail(self, w, h):
        """玻璃卡片：半透明底板 + 顶边高光 + 投影；选中时整卡染色、描边加粗、左侧亮条"""
        col = self._color
        dark = bool(CUR.get("dark"))
        base = self._bg or CUR["panel"]
        r = 14 if CUR.get("pill") else (10 if CUR.get("radius", 12) >= 12 else 8)

        glass = mix(base, "#FFFFFF", .58 if not dark else .05)
        glass_h = mix(glass, "#FFFFFF", .34 if not dark else .10)
        if self._active:
            fill = mix(glass, col, .16 if not dark else .24)
            edge, ew = mix(col, base, .52 if not dark else .40), 2
        elif self._hover:
            fill = glass_h
            edge, ew = mix(glass_h, col, .38), 1
        else:
            fill = glass
            edge, ew = mix(base, CUR["line2"], .62), 1

        hi = mix(fill, "#FFFFFF", .66 if not dark else .09)
        shadow = mix(base, "#000000", .07 if not dark else .55)

        round_rect(self, 3, 5, w - 1, h - 1, r, fill=shadow, outline="")
        if self._active:
            round_rect(self, 0, 1, w - 2, h - 2, r + 2,
                       fill=mix(base, col, .16 if not dark else .22), outline="")
        round_rect(self, 1, 1, w - 3, h - 4, r, fill=fill, outline=edge, width=ew)
        round_rect(self, 9, 2, w - 11, 4, 1, fill=hi, outline="")
        if self._active:
            round_rect(self, 1, h / 2 - 12, 4, h / 2 + 12, 2, fill=col, outline="")

        if self._active:
            num_col, title_col, icon_col = col, col, col
            sub_col = mix(CUR["sub"], col, .35)
        else:
            num_col, sub_col = CUR["dim"], CUR["dim"]
            title_col = CUR["text"] if self._hover else CUR["sub"]
            icon_col = col if self._hover else CUR["sub"]

        self.create_text(18, h / 2 - (7 if self._sub else 0), text="%02d" % self._index,
                         anchor="w", fill=num_col, font=fm(9, True))
        self.create_text(42, h / 2 - (7 if self._sub else 0), text=self._icon, anchor="w",
                         fill=icon_col, font=(CUR["mono"], 13, "bold"))
        self.create_text(66, h / 2 - (7 if self._sub else 0), text=self._title, anchor="w",
                         fill=title_col, font=f(10, True))
        if self._sub:
            self.create_text(66, h / 2 + 11, text=self._sub, anchor="w",
                             fill=sub_col, font=f(8))
        if self._badge:
            self.create_text(w - 12, h / 2, text="·", anchor="e", fill=CUR["warn"],
                             font=f(9, True))

    # ---------------------------------------------------- 顶部页签
    def _draw_tab(self, w, h):
        col = self._color
        if self._active:
            self.create_rectangle(0, 0, w, h, fill=CUR["panel"], outline="")
            self.create_rectangle(0, h - 3, w, h, fill=CUR["accent"], outline="")
        elif self._hover:
            self.create_rectangle(0, 0, w, h, fill=mix(CUR["bg0"], CUR["line"], .30),
                                  outline="")
        self.create_text(12, h / 2 - (6 if self._sub else 0), text="%02d" % self._index,
                         anchor="w", fill=CUR["dim"], font=fm(8, True))
        self.create_text(40, h / 2 - (6 if self._sub else 0), text=self._title, anchor="w",
                         fill=CUR["text"] if self._active else CUR["sub"],
                         font=f(10, True))
        if self._sub:
            self.create_text(40, h / 2 + 10, text=self._sub, anchor="w",
                             fill=CUR["dim"], font=f(7))
        if self._badge:
            try:
                import tkinter.font as tkfont
                tw = tkfont.Font(font=f(10, True)).measure(self._title)
            except (tk.TclError, ImportError):
                tw = len(self._title) * 14
            bx = 40 + tw + 12
            self.create_text(bx, h / 2 + 1, text=self._badge, anchor="w",
                             fill=CUR["warn"], font=f(7, True))

    def _draw_badge(self, w):
        if not self._badge:
            return
        bw = len(self._badge) * 11 + 12
        bx1 = w - 10 - bw
        r = 10 if CUR.get("pill") else 4
        round_rect(self, bx1, 9, w - 10, 25, r,
                   fill=mix(CUR["panel2"], CUR["warn"], .20),
                   outline=mix(CUR["panel2"], CUR["warn"], .45))
        self.create_text(bx1 + bw / 2, 17, text=self._badge, fill=CUR["warn"],
                         font=f(7, True))


ModuleTile = NavItem


class ThemePill(tk.Canvas):
    """顶部一个按钮搞定主题切换"""

    def __init__(self, master, current, command, width=178, height=36, bg=None):
        bg = bg or CUR["panel2"]
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._bw, self._bh = width, height
        self._cur = current
        self._command = command
        self._hover = False
        self._draw()
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", self._click)

    def _click(self, _e):
        self._command(self)
        return "break"

    def _set(self, hover):
        self._hover = hover
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        r = max(4, CUR["radius"] - 4) if CUR["radius"] >= 8 else 0
        col = self._cur["accent"]
        round_rect(self, 1, 1, w - 1, h - 1, r,
                   fill=mix(CUR["panel2"], col, .14 if self._hover else .07),
                   outline=mix(CUR["panel2"], col, .70 if self._hover else .38))
        for i, c in enumerate((self._cur["accent"], self._cur["accent2"],
                               self._cur["panel3"])):
            x = 13 + i * 12
            round_rect(self, x, h / 2 - 5, x + 10, h / 2 + 5, 3, fill=c, outline="")
        self.create_text(55, h / 2, text=self._cur["name"], anchor="w", fill=CUR["text"],
                         font=f(9, True))
        self.create_text(w - 13, h / 2, text="▾", anchor="e", fill=CUR["sub"],
                         font=(CUR["mono"], 10))


class ThemeMenu(tk.Toplevel):
    """点一下弹出的风格列表（轻量、贴着按钮，不占界面）"""

    ROW_H = 46

    def __init__(self, master, pill, on_pick):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=CUR["line2"])
        self._on_pick = on_pick
        self._closed = False

        cur_key = CUR["key"]
        self._pw = 384
        rows = len(themes.THEMES)
        self._ph = rows * self.ROW_H + 12
        px = pill.winfo_rootx() + pill.winfo_width() - self._pw
        py = pill.winfo_rooty() + pill.winfo_height() + 8
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        px = max(8, min(px, sw - self._pw - 8))
        py = min(py, sh - self._ph - 8)
        self.geometry("%dx%d+%d+%d" % (self._pw, self._ph, px, py))

        inner = tk.Frame(self, bg=CUR["panel"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        for th in themes.THEMES:
            ThemeMenuRow(inner, th, th["key"] == cur_key,
                         lambda k: self._pick(k), width=self._pw - 2,
                         height=self.ROW_H).pack(fill="x")

        self.bind("<Escape>", lambda e: self.close())
        self._root = master.winfo_toplevel()
        self._bind_id = self._root.bind("<Button-1>", lambda e: self.close(), add="+")
        self.after(40, self._grab_focus)

    def _grab_focus(self):
        try:
            self.focus_force()
        except tk.TclError:
            pass

    def _maybe_close(self):
        try:
            w = self.focus_get()
        except (tk.TclError, KeyError):
            w = None
        if w is None or not str(w).startswith(str(self)):
            self.close()

    def _pick(self, key):
        name = themes.get(key)["name"]
        self.close()
        self._on_pick(key, name)

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._root.unbind("<Button-1>", self._bind_id)
        except (tk.TclError, AttributeError):
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass


class ThemeMenuRow(tk.Canvas):
    def __init__(self, master, theme, active, on_pick, width=266, height=46):
        super().__init__(master, width=width, height=height, bg=CUR["panel"],
                         highlightthickness=0, bd=0, cursor="hand2")
        self._th, self._active, self._on_pick = theme, active, on_pick
        self._bw, self._bh = width, height
        self._hover = False
        self._draw()
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", lambda e: self._on_pick(self._th["key"]))

    def _set(self, hover):
        self._hover = hover
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        th = self._th
        if self._hover:
            round_rect(self, 4, 3, w - 4, h - 3, 6,
                       fill=mix(CUR["panel"], th["accent"], .14), outline="")
        for i, c in enumerate((th["bg0"], th["accent"], th["accent2"], th["panel"])):
            x = 12 + i * 11
            round_rect(self, x, 15, x + 9, 24, 2, fill=c,
                       outline=mix(CUR["panel"], th["text"], .25))
        self.create_text(64, 17, text=th["name"], anchor="w", fill=CUR["text"],
                         font=f(10, True))
        self.create_text(64, 31, text=th["desc"], anchor="w", fill=CUR["dim"], font=f(8))
        if self._active:
            self.create_text(w - 16, h / 2, text="✓", anchor="e", fill=th["accent"],
                             font=(CUR["mono"], 12, "bold"))


# ---------------------------------------------------------------- 输入控件
def make_entry(master, textvariable=None, width=24, font=None, mono=False):
    return tk.Entry(master, textvariable=textvariable, width=width,
                    font=font or (fm(10) if mono else f(10)),
                    bg=CUR["panel2"], fg=CUR["text"], insertbackground=CUR["accent"],
                    relief="flat", highlightthickness=1,
                    highlightbackground=CUR["line2"], highlightcolor=CUR["accent"],
                    readonlybackground=CUR["panel2"], disabledbackground=CUR["panel3"],
                    disabledforeground=CUR["dim"],
                    selectbackground=mix(CUR["panel2"], CUR["accent"], .45),
                    selectforeground="#FFFFFF")


class OptionCard(tk.Canvas):
    """选项卡片：整块可点，选中时描边点亮 + 勾选标记，比原生小圆点显眼得多

    kind="radio" 单选（配合 StringVar）；kind="check" 多选（配合 BooleanVar）
    sub 可以写一句人话解释，副标题会自动排在主标题下面
    """

    def __init__(self, master, text, var, value=None, kind="radio", sub="",
                 bg=None, color=None, width=None, height=None, on_click=None):
        bg = bg or (master["bg"] if "bg" in master.keys() else CUR["panel"])
        self._color = color or CUR["accent"]
        self._text, self._sub, self._kind = text, sub, kind
        self._var, self._value = var, value
        self._on_click = on_click
        self._bw = width or self._measure(text, sub)
        self._bh = height or (50 if sub else 36)
        super().__init__(master, width=self._bw, height=self._bh, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._hover = False
        self._trace = None
        try:
            self._trace = var.trace_add("write", lambda *a: self._safe_draw())
        except (tk.TclError, AttributeError):
            pass
        self._draw()
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", self._click)
        self.bind("<Destroy>", self._on_destroy)

    @staticmethod
    def _measure(text, sub):
        try:
            import tkinter.font as tkfont
            w = tkfont.Font(font=f(10, True)).measure(text)
            if sub:
                w = max(w, tkfont.Font(font=f(9)).measure(sub))
        except (tk.TclError, ImportError):
            w = len(text) * 14
        return min(220, w + 60)

    def _on_destroy(self, _e=None):
        try:
            if self._trace:
                self._var.trace_remove("write", self._trace)
                self._trace = None
        except (tk.TclError, AttributeError):
            pass

    def _safe_draw(self):
        try:
            self._draw()
        except tk.TclError:
            pass

    def _set(self, hover):
        self._hover = hover
        self._safe_draw()

    def _on(self):
        try:
            if self._kind == "check":
                return bool(self._var.get())
            return str(self._var.get()) == str(self._value)
        except tk.TclError:
            return False

    def _click(self, _e=None):
        try:
            if self._kind == "check":
                self._var.set(not bool(self._var.get()))
            else:
                self._var.set(self._value)
        except tk.TclError:
            pass
        if self._on_click:
            try:
                self._on_click()
            except Exception:
                pass
        return "break"

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        style = CUR.get("style")
        if style == "comic":
            r = 0
        elif style == "apple":
            r = 13
        else:
            r = max(4, CUR["radius"] - 2)
        on = self._on()
        bg = self["bg"]
        col = self._color
        if style == "comic":
            if on:
                fill, edge, ew = CUR.get("yellow", "#FFCC00"), CUR["line2"], 3
            elif self._hover:
                fill, edge, ew = CUR["panel2"], CUR["line2"], 2
            else:
                fill, edge, ew = CUR["panel"], CUR["line2"], 2
        elif on:
            fill = mix(bg, col, .17)
            edge, ew = mix(bg, col, .78), 2
        elif self._hover:
            fill = mix(bg, col, .07)
            edge, ew = mix(bg, col, .42), 1
        else:
            fill = mix(bg, col, .02)
            edge, ew = CUR["line2"], 1
        round_rect(self, 2, 2, w - 2, h - 2, r, fill=fill, outline=edge, width=ew)

        cy = h / 2
        if self._kind == "check":
            x0, y0 = 14, cy - 8
            if style == "comic":
                round_rect(self, x0, y0, x0 + 16, y0 + 16, 0,
                           fill=CUR["line2"] if on else CUR["panel"],
                           outline=CUR["line2"], width=2)
                if on:
                    self.create_line(x0 + 4, y0 + 8, x0 + 7, y0 + 12, x0 + 12, y0 + 4,
                                     fill=CUR.get("yellow", "#FFCC00"), width=2)
            else:
                round_rect(self, x0, y0, x0 + 16, y0 + 16, 4,
                           fill=col if on else mix(bg, col, .04),
                           outline=col if on else mix(bg, col, .55), width=1)
                if on:
                    self.create_line(x0 + 4, y0 + 8, x0 + 7, y0 + 12, x0 + 12, y0 + 4,
                                     fill=mix(col, "#FFFFFF", .82), width=2)
            tx = x0 + 26
        else:
            cx = 21
            self.create_oval(cx - 7, cy - 7, cx + 7, cy + 7,
                             outline=CUR["line2"] if on and style == "comic"
                             else (col if on else edge),
                             width=2 if on else 1, fill="")
            if on:
                self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3,
                                 fill=CUR["line2"] if style == "comic" else col,
                                 outline="")
            tx = 36

        ink = style == "comic"
        tcol = CUR["text"] if (on or self._hover or ink) else CUR["sub"]
        if self._sub:
            self.create_text(tx, cy - 9, text=self._text, anchor="w",
                             fill=tcol, font=f(10, on or ink))
            self.create_text(tx, cy + 10, text=self._sub, anchor="w",
                             fill=CUR["sub"] if on else CUR["dim"], font=f(9))
        else:
            self.create_text(tx, cy, text=self._text, anchor="w",
                             fill=tcol, font=f(10, on or ink))


class CardEntry(tk.Canvas):
    """带输入框的单选卡片：整卡可点，点卡片或点输入框都算选中这一档

    和 OptionCard 长得一样（圆点 + 主标题 + 副标题），区别是右侧嵌了一个输入框，
    选中它时程序就用输入框里的值，选中别的卡片时输入框里的值不参与计算。
    """

    def __init__(self, master, text, var, value, entry_var, unit="", sub="",
                 bg=None, color=None, width=264, height=50, chars=6):
        bg = bg or (master["bg"] if "bg" in master.keys() else CUR["panel"])
        self._color = color or CUR["accent"]
        self._text, self._sub = text, sub
        self._var, self._value = var, value
        self._entry_var, self._unit = entry_var, unit
        self._bw, self._bh = width, height
        self._chars = chars
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._hover = False
        self._traces = []
        self.entry = tk.Entry(self, textvariable=entry_var, width=chars, relief="flat",
                              bd=0, font=fm(10, True), justify="center",
                              highlightthickness=1)
        self._entry_win = self.create_window(0, 0, window=self.entry, height=24)
        for v in (var, entry_var):
            try:
                self._traces.append(v.trace_add("write", lambda *a: self._safe_draw()))
            except (tk.TclError, AttributeError):
                pass
        self._draw()
        for w in (self,):
            w.bind("<Enter>", lambda e: self._set(True))
            w.bind("<Leave>", lambda e: self._set(False))
            w.bind("<Button-1>", self._click)
        # 输入框这边绝对不能返回 "break"，否则按键和光标都被吞掉，框就变成不可编辑
        self.entry.bind("<Enter>", lambda e: self._set(True))
        self.entry.bind("<Leave>", lambda e: self._set(False))
        self.entry.bind("<Button-1>", self._pick)
        self.entry.bind("<FocusIn>", self._pick)
        self.entry.bind("<Key>", self._pick)
        self.bind("<Destroy>", self._on_destroy)

    def _pick(self, _e=None):
        """点/敲输入框：把这张卡切到选中，但不拦事件，让输入框正常编辑"""
        try:
            if str(self._var.get()) != str(self._value):
                self._var.set(self._value)
        except tk.TclError:
            pass
        return None

    def _on_destroy(self, _e=None):
        for t in self._traces:
            try:
                self._entry_var.trace_remove("write", t)
            except (tk.TclError, AttributeError):
                pass
        self._traces = []

    def _safe_draw(self):
        try:
            self._draw()
        except tk.TclError:
            pass

    def _set(self, hover):
        self._hover = hover
        self._safe_draw()

    def _on(self):
        try:
            return str(self._var.get()) == str(self._value)
        except tk.TclError:
            return False

    def _click(self, _e=None):
        try:
            self._var.set(self._value)
        except tk.TclError:
            pass
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass
        return "break"

    def _unit_w(self):
        try:
            import tkinter.font as tkfont
            return tkfont.Font(font=f(9)).measure(self._unit) + 6
        except (tk.TclError, ImportError):
            return 22

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        style = CUR.get("style")
        r = 13 if style == "apple" else max(4, CUR["radius"] - 2)
        on = self._on()
        bg = self["bg"]
        col = self._color
        if on:
            fill, edge, ew = mix(bg, col, .17), mix(bg, col, .78), 2
        elif self._hover:
            fill, edge, ew = mix(bg, col, .07), mix(bg, col, .42), 1
        else:
            fill, edge, ew = mix(bg, col, .02), CUR["line2"], 1
        round_rect(self, 2, 2, w - 2, h - 2, r, fill=fill, outline=edge, width=ew)

        cy = h / 2
        cx = 21
        self.create_oval(cx - 7, cy - 7, cx + 7, cy + 7,
                         outline=col if on else edge, width=2 if on else 1, fill="")
        if on:
            self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=col, outline="")
        tx = 36
        tcol = CUR["text"] if (on or self._hover) else CUR["sub"]
        if self._sub:
            self.create_text(tx, cy - 9, text=self._text, anchor="w",
                             fill=tcol, font=f(10, on))
            self.create_text(tx, cy + 10, text=self._sub, anchor="w",
                             fill=CUR["sub"] if on else CUR["dim"], font=f(9))
        else:
            self.create_text(tx, cy, text=self._text, anchor="w", fill=tcol, font=f(10, on))

        uw = self._unit_w()
        right = w - 12 - uw
        entry_w = self._chars * 9 + 16
        ebg = mix(bg, col, .12) if on else mix(bg, col, .03)
        try:
            self.entry.configure(bg=ebg, fg=CUR["text"] if on else CUR["sub"],
                                 insertbackground=CUR["text"],
                                 highlightbackground=mix(ebg, col, .6) if on else CUR["line2"],
                                 highlightcolor=col,
                                 selectbackground=mix(ebg, col, .35))
        except tk.TclError:
            pass
        # 输入框要每次重画后重新挂上（delete("all") 会把窗口项也删掉）
        self._entry_win = self.create_window(right - entry_w / 2, cy, window=self.entry,
                                             width=entry_w, height=24)
        if self._unit:
            self.create_text(w - 12, cy, text=self._unit, anchor="e",
                             fill=CUR["sub"] if on else CUR["dim"], font=f(9))


def make_radio(master, text, var, value, bg=None, sub="", color=None, width=None,
               height=None, on_click=None):
    return OptionCard(master, text, var, value, kind="radio", sub=sub, bg=bg,
                      color=color, width=width, height=height, on_click=on_click)


def make_check(master, text, var, bg=None, sub="", color=None, width=None, height=None,
               on_click=None):
    return OptionCard(master, text, var, None, kind="check", sub=sub, bg=bg,
                      color=color, width=width, height=height, on_click=on_click)


class Chip(tk.Frame):
    def __init__(self, master, text, color=None, bg=None):
        color = color or CUR["accent"]
        bg = bg or (master["bg"] if "bg" in master.keys() else CUR["panel"])
        super().__init__(master, bg=bg, highlightthickness=1,
                         highlightbackground=mix(bg, color, .5))
        tk.Label(self, text=text, bg=bg, fg=color, font=f(8, True)).pack(padx=7, pady=1)


class ScanBar(tk.Frame):
    """工作区里的内联进度条：扫描文件夹时贴在格式行下面，不弹窗、不挡操作"""

    def __init__(self, master, bg=None):
        bg = bg or CUR["panel"]
        super().__init__(master, bg=bg)
        self._bg = bg
        self._held = False
        self._pending = ""
        self._ratio = 0.0
        self._phase = 0
        self._job = None
        self._running = False
        self._color = CUR["accent"]
        self.canvas = tk.Canvas(self, height=12, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="x", pady=(7, 0))
        row = tk.Frame(self, bg=bg)
        row.pack(fill="x", pady=(4, 0))
        row.columnconfigure(0, weight=1)
        self.lb = tk.Label(row, text="", bg=bg, fg=CUR["sub"], font=f(9), anchor="w")
        self.lb.grid(row=0, column=0, sticky="ew")
        self.lb_pct = tk.Label(row, text="", bg=bg, fg=self._color, font=fm(9, True),
                               anchor="e")
        self.lb_pct.grid(row=0, column=1, sticky="e", padx=(10, 0))
        self.btn_cancel = tk.Label(row, text="取消", bg=bg, fg=CUR["danger"],
                                   font=f(9, True), cursor="hand2")
        self.btn_cancel.grid(row=0, column=2, sticky="e", padx=(12, 0))
        self.cancel_cb = None
        self.canvas.bind("<Configure>", lambda e: self._paint())

    def show(self, text, cancel_cb=None):
        self._running = True
        self._held = False
        self._pending = ""
        self._ratio = 0.05
        self.cancel_cb = cancel_cb
        self.lb.configure(text=text, fg=CUR["sub"])
        self.lb_pct.configure(text="", fg=self._color)
        self.btn_cancel.configure(text="取消")
        if cancel_cb:
            self.btn_cancel.bind("<Button-1>", self._do_cancel)
        self.update_idletasks()
        self._paint()
        self._tick()

    def _do_cancel(self, _e=None):
        if self.cancel_cb:
            self.cancel_cb()
        self.btn_cancel.configure(text="")
        self.lb.configure(text="正在取消…", fg=CUR["warn"])

    def set(self, done, total=None, text=""):
        if not self._running:
            return
        total = total or 0
        self._ratio = max(0.05, min(0.99, (done / float(total)) if total else 0.5))
        if self._held:
            self._pending = text or self.lb.cget("text")
            self._paint()
            return
        if text:
            self.lb.configure(text=text)
        self.lb_pct.configure(text="%d%%" % int(self._ratio * 100), fg=self._color)
        self._paint()

    def hold(self, text="已暂停"):
        """挂起显示：进度条不再跳动，文字换成暂停提示"""
        self._held = True
        try:
            self.lb.configure(text=text, fg=CUR["warn"])
            self.lb_pct.configure(text="已暂停", fg=CUR["warn"])
        except tk.TclError:
            pass

    def unhold(self):
        if not self._held:
            return
        self._held = False
        try:
            self.lb.configure(fg=CUR["sub"])
            self.set(int(self._ratio * 1000), 1000, self._pending or "")
            self._pending = ""
        except tk.TclError:
            pass

    def finish(self, text="", ok=True, ms=4200):
        self._running = False
        self._held = False
        self._ratio = 1.0
        self._color = CUR["ok"] if ok else CUR["danger"]
        self.btn_cancel.configure(text="")
        self.lb.configure(text=text, fg=CUR["ok"] if ok else CUR["danger"])
        self.lb_pct.configure(text="", fg=self._color)
        self._paint()
        if ms:
            try:
                self.after(ms, self.hide)
            except tk.TclError:
                pass

    def hide(self):
        self._running = False
        try:
            self.pack_forget()
        except tk.TclError:
            pass

    def _tick(self):
        if not self._running:
            return
        self._phase = (self._phase + 1) % 60
        try:
            self.lb_pct.configure(text="%d%%" % int(self._ratio * 100))
            self._job = self.after(90, self._tick)
        except tk.TclError:
            self._running = False

    def _paint(self):
        c = self.canvas
        c.delete("all")
        w = max(c.winfo_width(), 40)
        h = 10
        r = 5 if CUR.get("radius") else 0
        round_rect(c, 0, 1, w, h, r, fill=mix(self._bg, CUR["line"], .55), outline="")
        fw = max(2, (w - 2) * self._ratio)
        round_rect(c, 1, 2, 1 + fw, h - 1, max(0, r - 1),
                   fill=mix(self._bg, self._color, .72), outline="")


class ProgressBar(tk.Canvas):
    def __init__(self, master, width=460, height=22, color=None, bg=None):
        color = color or CUR["accent"]
        bg = bg or (master["bg"] if "bg" in master.keys() else CUR["panel"])
        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0)
        self._bw, self._bh, self._color = width, height, color
        self._val = 0.0
        self._text = ""
        self._draw()

    def set(self, ratio, text=""):
        self._val = max(0.0, min(1.0, ratio or 0.0))
        self._text = text
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        r = h / 2.0 if CUR["radius"] else 0
        round_rect(self, 1, 1, w - 1, h - 1, r, fill=mix(CUR["bg0"], "#000000", .3),
                   outline=CUR["line2"], width=1)
        fw = (w - 4) * self._val
        if fw > 4:
            round_rect(self, 2, 2, 2 + fw, h - 2, max(0, r - 1),
                       fill=mix(CUR["panel"], self._color, .62), outline="")
        if self._text:
            self.create_text(w / 2, h / 2, text=self._text, fill=CUR["text"], font=f(8, True))


# ---------------------------------------------------------------- 进度浮层
class ProgressOverlay(tk.Toplevel):
    def __init__(self, master, title="处理中…", total=100, cancelable=True):
        super().__init__(master)
        self.overrideredirect(True)
        self.configure(bg=mix(CUR["panel"], CUR["accent"], .30))
        self.attributes("-topmost", True)
        self.on_cancel = None
        self._alive = True
        self._phase = 0
        w, h = 580, 196
        try:
            master.update_idletasks()
            mx, my = master.winfo_rootx(), master.winfo_rooty()
            mw, mh = master.winfo_width(), master.winfo_height()
        except tk.TclError:
            mx = my = 200
            mw = mh = 600
        self.geometry("%dx%d+%d+%d" % (w, h, mx + max(0, (mw - w) // 2),
                                       my + max(0, (mh - h) // 2)))

        outer = tk.Frame(self, bg=CUR["panel"])
        outer.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(outer, bg=CUR["panel2"], height=46)
        head.pack(fill="x")
        head.pack_propagate(False)
        cv = tk.Canvas(head, width=16, height=46, bg=CUR["panel2"], highlightthickness=0)
        cv.pack(side="left", padx=(12, 0))
        cv.create_polygon(3, 14, 13, 14, 9, 32, 0, 32, fill=CUR["accent"], outline="")
        tk.Label(head, text=title, bg=CUR["panel2"], fg=CUR["text"],
                 font=f(12, True)).pack(side="left", padx=(8, 0))
        self.lb_pct = tk.Label(head, text="0%", bg=CUR["panel2"], fg=CUR["accent"],
                               font=f(13, True))
        self.lb_pct.pack(side="right", padx=14)

        body = tk.Frame(outer, bg=CUR["panel"])
        body.pack(fill="both", expand=True, padx=18, pady=14)
        self.bar = ProgressBar(body, width=520, height=24)
        self.bar.pack(anchor="w")
        self.lb_text = tk.Label(body, text="准备中…", bg=CUR["panel"], fg=CUR["sub"],
                                font=f(9), anchor="w")
        self.lb_text.pack(fill="x", pady=(10, 0))
        if cancelable:
            self._cancel = tk.Label(outer, text="取消", bg=CUR["panel"], fg=CUR["danger"],
                                    font=f(9, True), cursor="hand2")
            self._cancel.place(relx=1.0, rely=1.0, x=-16, y=-12, anchor="se")
            self._cancel.bind("<Button-1>", self._do_cancel)
        self._bind_drag()
        try:
            self.transient(master)
            self.grab_set()
        except tk.TclError:
            pass
        self._pulse()
        self.bind("<Destroy>", lambda e: setattr(self, "_alive", False))

    def _bind_drag(self):
        def start(e):
            self._dx, self._dy = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()

        def move(e):
            self.geometry("+%d+%d" % (e.x_root - self._dx, e.y_root - self._dy))
        self.bind("<Button-1>", start)
        self.bind("<B1-Motion>", move)

    def _do_cancel(self, _e=None):
        if self.on_cancel:
            self.on_cancel()
        self.lb_text.configure(text="正在取消，请稍候…", fg=CUR["warn"])
        if hasattr(self, "_cancel"):
            self._cancel.place_forget()

    def _pulse(self):
        if not self._alive:
            return
        try:
            self._phase = (self._phase + 1) % 40
            t = abs(20 - self._phase) / 20.0
            self.lb_pct.configure(fg=mix(CUR["accent"], CUR["accent2"], t))
            self.after(90, self._pulse)
        except tk.TclError:
            self._alive = False

    def set(self, done, total=None, text=""):
        if not self._alive:
            return
        try:
            total = total or 0
            ratio = (done / float(total)) if total else 0.0
            self.bar.set(ratio, "%d / %d" % (done, total) if total else "")
            self.lb_pct.configure(text="%d%%" % int(ratio * 100))
            if text:
                self.lb_text.configure(text=text, fg=CUR["sub"])
            self.update_idletasks()
        except tk.TclError:
            self._alive = False

    def close(self):
        self._alive = False
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass


def run_task(master, title, worker, on_done=None, total=100, cancelable=True):
    ov = ProgressOverlay(master, title, total, cancelable)
    state = {"cancel": False}
    ov.on_cancel = lambda: state.update(cancel=True)
    q = queue.Queue()

    def report(done, tot=None, text=""):
        q.put(("p", done, tot, text))

    def run():
        try:
            res = worker(report, state)
            q.put(("ok", res))
        except Exception as exc:  # noqa: BLE001
            q.put(("err", exc))

    threading.Thread(target=run, daemon=True).start()

    def poll():
        finished = False
        try:
            while True:
                msg = q.get_nowait()
                if msg[0] == "p":
                    ov.set(msg[1], msg[2], msg[3])
                elif msg[0] == "ok":
                    ov.close()
                    finished = True
                    if on_done:
                        on_done(msg[1])
                    break
                else:
                    ov.close()
                    finished = True
                    messagebox.showerror("出错了", str(msg[1]), parent=master)
                    break
        except queue.Empty:
            pass
        if not finished:
            try:
                ov.after(70, poll)
            except tk.TclError:
                pass

    ov.after(70, poll)
    return ov


# ---------------------------------------------------------------- 轻提示
def toast(master, text, color=None, ms=2200):
    color = color or CUR["ok"]
    try:
        top = tk.Toplevel(master)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        frame = tk.Frame(top, bg=CUR["panel"], highlightthickness=1,
                         highlightbackground=mix(CUR["panel"], color, .6))
        frame.pack()
        tk.Label(frame, text="  " + text + "  ", bg=CUR["panel"], fg=color,
                 font=f(10, True)).pack(padx=14, pady=9)
        master.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - 260) // 2
        y = master.winfo_rooty() + master.winfo_height() - 96
        top.geometry("+%d+%d" % (max(0, x), max(0, y)))
        top.after(ms, top.destroy)
        return top
    except tk.TclError:
        return None


def fit_screen(win, width, height, margin=70):
    try:
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w = min(width, max(900, sw - 40))
        h = min(height, max(600, sh - margin))
        win.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 3)))
    except tk.TclError:
        win.geometry("%dx%d" % (width, height))


def center(win):
    try:
        win.update_idletasks()
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        if w < 50 or h < 50:
            w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        win.geometry("+%d+%d" % (max(0, (sw - w) // 2), max(0, (sh - h) // 3)))
    except tk.TclError:
        pass
