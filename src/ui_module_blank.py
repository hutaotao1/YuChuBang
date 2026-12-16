# -*- coding: utf-8 -*-
"""预处帮 · 功能组件占位页（为后续扩展预留位置）"""

import tkinter as tk

import ui_theme as T


class PlaceholderModule(tk.Frame):
    def __init__(self, master, app, meta):
        super().__init__(master, bg=T.BG0)
        self.app = app
        self.meta = meta
        self._build()

    def _build(self):
        m = self.meta
        wrap = tk.Frame(self, bg=T.BG0)
        wrap.place(relx=.5, rely=.42, anchor="center")

        cv = tk.Canvas(wrap, width=132, height=132, bg=T.BG0, highlightthickness=0)
        cv.pack()
        col = getattr(T, m.get("color", "CYAN"))
        T.round_rect(cv, 10, 10, 122, 122, 26, fill=T.mix(T.BG0, col, .10),
                     outline=T.mix(T.BG0, col, .45), width=2)
        T.round_rect(cv, 22, 22, 110, 110, 18, fill="", outline=T.mix(T.BG0, col, .22))
        cv.create_text(66, 68, text=m["icon"], fill=col, font=(T.CUR["mono"], 40, "bold"))

        tk.Label(wrap, text=m["name"], bg=T.BG0, fg=T.TXT,
                 font=T.f(19, True)).pack(pady=(16, 4))
        T.Chip(wrap, "功能位已预留 · 开发中", T.GOLD, T.BG0).pack()
        tk.Label(wrap, text=m["desc"], bg=T.BG0, fg=T.SUB, font=T.f(10),
                 wraplength=560, justify="center").pack(pady=(12, 0))

        box = T.Panel(wrap, "计划支持", accent=T.VIOLET, pad=14)
        box.pack(fill="x", pady=(18, 0))
        for line in m["plans"]:
            row = tk.Frame(box.body, bg=T.PANEL)
            row.pack(fill="x", pady=3)
            cv2 = tk.Canvas(row, width=12, height=12, bg=T.PANEL, highlightthickness=0)
            cv2.pack(side="left", padx=(0, 8))
            cv2.create_polygon(2, 1, 11, 6, 2, 11, fill=T.mix(T.PANEL, T.VIOLET, .7), outline="")
            tk.Label(row, text=line, bg=T.PANEL, fg=T.SUB, font=T.f(9),
                     anchor="w", justify="left").pack(side="left")

        tk.Label(wrap, text="想先做哪一个？跟助手说一声，这里就填上真正的功能。",
                 bg=T.BG0, fg=T.DIM, font=T.f(9)).pack(pady=(16, 0))