# -*- coding: utf-8 -*-
"""预处帮 · 功能组件：RINEX 切分与合并（GFZRNX）

把原来 splitConfig.ps1 / mergeHalfConfig.ps1 / mergeall.ps1 三个脚本的流程
做成一个界面：选软件、选目录、填切分时长，一键切分 + 对半合并 + 全部合并。
"""

import datetime
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core_ops as O
import core_rinex as R
import ui_theme as T


def _btn(btn, text):
    """改按钮文字（失败静默，不影响主流程）"""
    try:
        btn.set_text(text)
    except Exception:  # noqa: BLE001
        pass


class RinexModule(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG0)
        self.app = app
        self.cfg = app.cfg
        self.var_exe = tk.StringVar(value=self.cfg.get("gfzrnx", ""))
        self.var_in = tk.StringVar(value=self.cfg.get("rinex_in", ""))
        self.var_out = tk.StringVar(value=self.cfg.get("rinex_out", ""))
        self.var_sec = tk.StringVar(value=str(self.cfg.get("split_sec", 7200)))
        _sec0 = str(self.cfg.get("split_sec", 7200))
        self.var_mode = tk.StringVar(value=_sec0 if _sec0 in ("3600", "7200") else "custom")
        self.var_do_split = tk.BooleanVar(value=True)
        self.var_merge = tk.StringVar(value="half")
        self.var_info = tk.StringVar(value="")
        self.var_outinfo = tk.StringVar(value="")

        self._q = queue.Queue()
        self._state = {"cancel": False}
        self._busy = False
        self._last_out = ""
        self._build()
        # 选中预设卡片时把秒数同步进自定义框，保证「框里看到的 = 实际用的」
        self.var_mode.trace_add("write", lambda *a: self._mode_changed())

    def _mode_changed(self):
        mode = (self.var_mode.get() or "").strip()
        if mode in ("3600", "7200") and self.var_sec.get().strip() != mode:
            self.var_sec.set(mode)

    # ------------------------------------------------------------ 界面
    def _build(self):
        box = T.Panel(self, "① 软件与目录", accent=T.CYAN, pad=12)
        self.panel_box = box
        box.pack(fill="x")

        r1 = tk.Frame(box.body, bg=T.PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text="处理软件", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(side="left")
        e1 = T.make_entry(r1, self.var_exe, width=64, mono=True)
        e1.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        e1.bind("<FocusOut>", lambda ev: self._save_exe())
        e1.bind("<Return>", lambda ev: self._save_exe())
        T.HudButton(r1, "选择…", self.pick_exe, width=92, height=32,
                    color=T.SUB).pack(side="left")
        T.HudButton(r1, "自动查找", self.auto_exe, width=112, height=32,
                    color=T.GOLD, icon="⌕").pack(side="left", padx=(6, 0))

        r2 = tk.Frame(box.body, bg=T.PANEL)
        r2.pack(fill="x", pady=(10, 0))
        tk.Label(r2, text="输入文件夹", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(
            side="left")
        e2 = T.make_entry(r2, self.var_in, width=58, mono=True)
        e2.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        e2.bind("<FocusOut>", lambda ev: self._typed_in())
        e2.bind("<Return>", lambda ev: self._typed_in())
        T.HudButton(r2, "选择文件夹", self.pick_in, width=124, height=32,
                    color=T.SUB, icon="▤").pack(side="left")
        tk.Label(r2, textvariable=self.var_info, bg=T.PANEL, fg=T.CYAN,
                 font=T.f(9, True)).pack(side="left", padx=(10, 4))

        r3 = tk.Frame(box.body, bg=T.PANEL)
        r3.pack(fill="x", pady=(10, 0))
        tk.Label(r3, text="输出文件夹", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(
            side="left")
        e3 = T.make_entry(r3, self.var_out, width=58, mono=True)
        e3.pack(side="left", padx=8, ipady=3, fill="x", expand=True)
        e3.bind("<FocusOut>", lambda ev: self._save_out())
        e3.bind("<Return>", lambda ev: self._save_out())
        T.HudButton(r3, "选择文件夹", self.pick_out, width=124, height=32,
                    color=T.SUB, icon="▤").pack(side="left")

        r4 = tk.Frame(box.body, bg=T.PANEL)
        r4.pack(fill="x", pady=(10, 0))
        tk.Label(r4, text="切分时长", bg=T.PANEL, fg=T.TXT, font=T.f(10, True)).pack(
            side="left", anchor="n", pady=(16, 0))
        T.make_radio(r4, "1 小时", self.var_mode, "3600", sub="3600 秒/片",
                     height=50).pack(side="left", padx=(10, 6),
                                     anchor="n", pady=(0, 0))
        T.make_radio(r4, "2 小时", self.var_mode, "7200", sub="7200 秒/片",
                     height=50).pack(side="left", padx=(0, 6), anchor="n")
        T.CardEntry(r4, "自定义", self.var_mode, "custom", self.var_sec, unit="秒",
                    sub="自己填秒数", height=50, chars=6).pack(side="left", anchor="n")
        tk.Label(r4, text="（10800 = 3 小时）", bg=T.PANEL, fg=T.DIM,
                 font=T.f(8)).pack(side="left", anchor="n", padx=(8, 0), pady=(16, 0))

        step = T.Panel(self, "② 处理步骤", accent=T.VIOLET, pad=10)
        step.pack(fill="x", pady=(10, 0))
        rs = tk.Frame(step.body, bg=T.PANEL)
        rs.pack(fill="x")
        T.make_check(rs, "切分", self.var_do_split, height=44).pack(side="left")
        tk.Label(rs, text="→", bg=T.PANEL, fg=T.DIM, font=T.f(11, True)).pack(
            side="left", padx=5)
        tk.Label(rs, text="合并方式", bg=T.PANEL, fg=T.TXT, font=T.f(9, True)).pack(
            side="left", padx=(0, 6))
        T.make_radio(rs, "对半合并", self.var_merge, "half",
                     sub="前半 / 后半各一个", height=46).pack(side="left", padx=(0, 6))
        T.make_radio(rs, "全部合并", self.var_merge, "all",
                     sub="整目录合成一个", height=46).pack(side="left", padx=(0, 6))
        T.make_radio(rs, "不合并", self.var_merge, "none",
                     sub="只要切片", height=46).pack(side="left")

        self.btn_run = T.HudButton(rs, "开始处理", self.start, width=150, height=40,
                                   color=T.CYAN, icon="▶")
        self.btn_run.pack(side="right")
        self.btn_stop = T.HudButton(rs, "停止", self.stop, width=96, height=40,
                                    color=T.RED, icon="■")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_pause = T.HudButton(rs, "暂停", self.toggle_pause, width=104, height=40,
                                     color=T.GOLD)
        self.btn_pause.pack(side="right", padx=(0, 8))
        T.HudButton(rs, "打开输出文件夹", self.open_out, width=150, height=38,
                    color=T.SUB, icon="▤").pack(side="right", padx=(0, 8))
        self.btn_stop.set_enabled(False)
        self.btn_pause.set_enabled(False)

        rn = tk.Frame(step.body, bg=T.PANEL)
        rn.pack(fill="x", pady=(8, 0))
        tk.Label(rn, textvariable=self.var_outinfo, bg=T.PANEL, fg=T.SUB,
                 font=T.f(9), anchor="w").pack(side="left")

        self.bar = T.ScanBar(step.body, bg=T.PANEL)

        logbox = T.Panel(self, "③ 运行日志", accent=T.GOLD, pad=8)
        logbox.pack(fill="both", expand=True, pady=(10, 0))
        wrap = tk.Frame(logbox.body, bg=T.PANEL)
        wrap.pack(fill="both", expand=True)
        self.txt = tk.Text(wrap, height=12, bg=T.PANEL2, fg=T.TXT, relief="flat", bd=0,
                           font=T.fm(9), wrap="none", padx=10, pady=8,
                           insertbackground=T.TXT, selectbackground=T.mix(T.PANEL2, T.CYAN, .3))
        vs = ttk.Scrollbar(wrap, orient="vertical", style="Game.Vertical.TScrollbar",
                           command=self.txt.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", style="Game.Horizontal.TScrollbar",
                           command=self.txt.xview)
        self.txt.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.txt.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        self.txt.configure(state="disabled")
        self._hint_on = True
        self.txt.configure(state="normal")
        self.txt.insert("1.0", "还没有运行记录。\n选好上面的目录、勾好步骤，点右边的 [ ▶ 开始处理 ]，"
                               "这里会一行一行显示 gfzrnx 的输出和进度。")
        self.txt.tag_add("hint", "1.0", "end")
        self.txt.tag_config("hint", foreground=T.SUB)
        self.txt.configure(state="disabled")

        rb = tk.Frame(logbox.body, bg=T.PANEL)
        rb.pack(fill="x", pady=(6, 0))
        tk.Label(rb, text="日志只在这个页面里显示，不会写到你的数据目录；源文件只读不改。",
                 bg=T.PANEL, fg=T.DIM, font=T.f(8)).pack(side="left")
        T.HudButton(rb, "清空日志", self.clear_log, width=104, height=30,
                    color=T.SUB).pack(side="right")
        T.HudButton(rb, "复制日志", self.copy_log, width=104, height=30,
                    color=T.SUB).pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------ 状态
    def _cur_sec(self):
        """当前生效的切分秒数：选了哪张卡片就以哪张为准，不再两处打架"""
        mode = (self.var_mode.get() or "").strip()
        if mode in ("3600", "7200"):
            return int(mode)
        try:
            return int(float(self.var_sec.get() or "0"))
        except ValueError:
            return 0

    def on_show(self):
        if not self.var_exe.get().strip():
            found = R.find_gfzrnx([self.app.root_dir or ""])
            if found:
                self.var_exe.set(found)
                self.cfg["gfzrnx"] = found
                O.save_config(self.cfg)
        if not self.var_in.get().strip() and self.app.root_dir:
            self.var_in.set(self.app.root_dir)
        self._refresh_in()

    def _refresh_in(self):
        d = self.var_in.get().strip()
        if not d or not os.path.isdir(d):
            self.var_info.set("")
            self.var_outinfo.set("先选输入文件夹。切分后自动对半合并（前半 / 后半各自合成一个文件），"
                                 "输出命名 <原名>_<首尾切片号>.26o")
            return
        names = R.list_obs(d)
        self.var_info.set("共 %d 个 RINEX" % len(names) if names else "没找到 *.??o")

        mode = self.var_merge.get()
        if mode == "half":
            self.var_outinfo.set(
                "规则：切片按文件名最后一位分组（如 abcd123a…abcd123f），"
                "6 片 → 前 3 片 / 后 3 片，5 片 → 前 3 片 / 后 2 片，每半不足 2 片则跳过")
        elif mode == "all":
            self.var_outinfo.set("规则：整目录（或切出来的全部切片）按文件名顺序合成一个文件，"
                                 "输出 3_全部合并.<年号>o")
        else:
            self.var_outinfo.set("规则：只切分，不再合并；切片都在「输出\\1_切分」里")

    def _save_exe(self):
        p = self.var_exe.get().strip()
        if p and os.path.isfile(p) and not p.startswith('"'):
            self.var_exe.set(os.path.normpath(p))
        self.cfg["gfzrnx"] = self.var_exe.get()
        O.save_config(self.cfg)

    def _typed_in(self):
        self.var_in.set(self.var_in.get().strip().strip('"'))
        self.cfg["rinex_in"] = self.var_in.get()
        O.save_config(self.cfg)
        self._refresh_in()

    def _save_out(self):
        self.var_out.set(self.var_out.get().strip().strip('"'))
        self.cfg["rinex_out"] = self.var_out.get()
        O.save_config(self.cfg)


    # ------------------------------------------------------------ 选择
    def pick_exe(self):
        init = os.path.dirname(self.var_exe.get().strip()) or os.path.expanduser("~")
        f = filedialog.askopenfilename(title="选择 gfzrnx 可执行文件", initialdir=init,
                                       filetypes=[("gfzrnx", "gfzrnx*.exe"), ("程序", "*.exe")],
                                       parent=self)
        if f:
            self.var_exe.set(os.path.normpath(f))
            self.cfg["gfzrnx"] = self.var_exe.get()
            O.save_config(self.cfg)

    def auto_exe(self):
        found = R.find_gfzrnx([self.var_in.get().strip(), self.var_out.get().strip()])
        if found:
            self.var_exe.set(found)
            self.cfg["gfzrnx"] = found
            O.save_config(self.cfg)
            T.toast(self.winfo_toplevel(), "已找到：%s" % os.path.basename(found))
        else:
            messagebox.showinfo("没找到", "没在常见目录里找到 gfzrnx，请用 [ 选择… ] 手动指定。",
                                parent=self)

    def pick_in(self):
        init = self.var_in.get().strip() or self.app.root_dir or os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择原始 RINEX 所在文件夹", initialdir=init,
                                    parent=self)
        if not d:
            return
        self.var_in.set(os.path.normpath(d))
        self.cfg["rinex_in"] = self.var_in.get()
        O.save_config(self.cfg)
        self._refresh_in()
        if not self.var_out.get().strip():
            self._default_out()

    def pick_out(self):
        init = self.var_out.get().strip() or self.var_in.get().strip() or os.path.expanduser("~")
        d = filedialog.askdirectory(title="选择输出文件夹", initialdir=init, parent=self)
        if d:
            self.var_out.set(os.path.normpath(d))
            self.cfg["rinex_out"] = self.var_out.get()
            O.save_config(self.cfg)

    def _default_out(self):
        src = self.var_in.get().strip().rstrip("\\/")
        if not src:
            return
        out = "%s_切分合并_%s" % (src, datetime.datetime.now().strftime("%Y%m%d_%H%M"))
        self.var_out.set(out)

    def open_out(self):
        d = self._last_out or self.var_out.get().strip()
        if d and os.path.isdir(d):
            O.open_folder(d)
        else:
            messagebox.showinfo("还没有输出", "先跑一次处理，或手动选个输出文件夹。", parent=self)

    # ------------------------------------------------------------ 日志
    def _log(self, line):
        self._q.put(("log", line))

    def _append(self, line):
        try:
            self.txt.configure(state="normal")
            if self._hint_on:
                self.txt.delete("1.0", "end")
                self._hint_on = False
            self.txt.insert("end", line + "\n")
            self.txt.see("end")
            self.txt.configure(state="disabled")
        except tk.TclError:
            pass

    def clear_log(self):
        try:
            self.txt.configure(state="normal")
            self.txt.delete("1.0", "end")
            self._hint_on = False
            self.txt.configure(state="disabled")
        except tk.TclError:
            pass

    def copy_log(self):
        try:
            text = self.txt.get("1.0", "end").strip()
            self.clipboard_clear()
            self.clipboard_append(text)
            T.toast(self.winfo_toplevel(), "日志已复制")
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 执行
    def start(self):
        if self._busy:
            return
        exe = self.var_exe.get().strip()
        if not exe or not os.path.isfile(exe):
            messagebox.showinfo("先指定软件", "请先选择 gfzrnx_2.1.12_win64.exe 的位置。",
                                parent=self)
            return
        in_dir = self.var_in.get().strip()
        if not in_dir or not os.path.isdir(in_dir):
            messagebox.showinfo("先选目录", "请先选择放原始 RINEX 的文件夹。", parent=self)
            return
        sec = self._cur_sec()
        if sec <= 0 or sec % 60:
            messagebox.showinfo(
                "切分时长不对",
                "切分秒数要是 60 的整数倍，常见 3600（1 小时）或 7200（2 小时）。\n"
                "选了「自定义」的话，请先在自定义卡片里把秒数填对。", parent=self)
            return
        do_split = self.var_do_split.get()
        merge = self.var_merge.get()
        do_half = merge == "half"
        do_all = merge == "all"
        if not do_split and merge == "none":
            messagebox.showinfo("选个步骤", "「切分」没勾、「合并方式」又选了不合并，没有可做的事。",
                                parent=self)
            return

        files = [os.path.join(in_dir, n) for n in R.list_obs(in_dir)]
        if not files:
            messagebox.showinfo("没有 RINEX", "这个文件夹里没有 *.??o 观测文件（如 ABCD1230.26o）。",
                                parent=self)
            return
        out_dir = self.var_out.get().strip()
        if not out_dir:
            self._default_out()
            out_dir = self.var_out.get().strip()
        self.cfg["rinex_out"] = out_dir
        self.cfg["split_sec"] = sec
        O.save_config(self.cfg)

        self._busy = True
        self._state = {"cancel": False, "pause": False}
        self.clear_log()
        self._log("软件：%s" % exe)
        self._log("输入：%s（%d 个 RINEX）" % (in_dir, len(files)))
        self._log("输出：%s" % out_dir)
        self._log("切分时长：%d 秒 / 步骤：%s%s%s" % (
            sec, "切分 " if do_split else "", "对半合并 " if do_half else "",
            "全部合并" if do_all else ("（不合并）" if not do_half else "")))
        self._log("")
        self.bar.pack(fill="x", pady=(10, 0))
        self.bar.show("准备开始…", cancel_cb=self._cancel)
        try:
            self.btn_run.set_enabled(False)
            self.btn_run.set_text("处理中…")
            self.btn_pause.set_enabled(True)
            self.btn_pause.set_text("暂停")
            self.btn_stop.set_enabled(True)
        except Exception:
            pass
        threading.Thread(target=self._work,
                         args=(exe, files, in_dir, out_dir, sec, do_split, do_half, do_all),
                         daemon=True).start()
        self._poll()

    def _cancel(self):
        self._state["pause"] = False
        self._state["cancel"] = True
        self._log(">> 收到停止，正在收尾…")

    def stop(self):
        if not self._busy:
            return
        self._cancel()

    def toggle_pause(self):
        if not self._busy:
            return
        paused = not bool(self._state.get("pause"))
        self._state["pause"] = paused
        if paused:
            self._log(">> 已暂停（当前 gfzrnx 进程挂起，点「继续」接着跑）")
            _btn(self.btn_pause, "继续")
            self.bar.hold("已暂停 · 点「继续」接着跑")
        else:
            self._log(">> 继续")
            _btn(self.btn_pause, "暂停")
            self.bar.unhold()

    def _poll(self):
        try:
            while True:
                kind, payload = self._q.get_nowait()
                if kind == "log":
                    self._append(payload)
                elif kind == "prog":
                    d, t, s = payload
                    self.bar.set(d, t, s)
                elif kind == "done":
                    self._finish(payload)
        except queue.Empty:
            pass
        if self._busy:
            try:
                self.after(90, self._poll)
            except tk.TclError:
                pass

    def _finish(self, res):
        self._busy = False
        self._state["pause"] = False
        try:
            self.btn_run.set_enabled(True)
            self.btn_run.set_text("开始处理")
            self.btn_pause.set_enabled(False)
            _btn(self.btn_pause, "暂停")
            self.btn_stop.set_enabled(False)
        except Exception:
            pass
        ok = res.get("ok", True)
        secs = res.get("secs", 0)
        msg = res.get("msg", "")
        self._append("")
        self._append("=" * 60)
        self._append(msg)
        self._last_out = res.get("out_dir") or self.var_out.get().strip()
        self.bar.finish(msg.splitlines()[0] if msg else "处理结束", ok=ok,
                        ms=6000 if ok else 9000)
        T.toast(self.winfo_toplevel(), "处理完成，用时 %.1f 秒" % secs if ok
                else "处理中断，看日志里的提示", T.CUR["ok"] if ok else T.CUR["danger"])

    def _prog(self, frac, text):
        frac = max(0.0, min(1.0, frac))
        self._q.put(("prog", (int(frac * 1000), 1000, text)))

    def _work(self, exe, files, in_dir, out_dir, sec, do_split, do_half, do_all):
        t0 = time.time()
        lines = []
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as exc:
            self._q.put(("done", {"ok": False, "secs": 0,
                                  "msg": "输出文件夹建不了：%s" % exc,
                                  "out_dir": out_dir}))
            return

        split_dir = os.path.join(out_dir, "1_切分")
        half_dir = os.path.join(out_dir, "2_对半合并")
        all_file = os.path.join(out_dir, "3_全部合并.%so" % R.year_tag(
            [os.path.basename(f) for f in files]))
        weights = []
        if do_split:
            weights.append(("split", 0.55))
        if do_half:
            weights.append(("half", 0.35))
        if do_all:
            weights.append(("all", 0.10))
        total_w = sum(w for _n, w in weights) or 1.0
        base = 0.0
        wmap = {n: w / total_w for n, w in weights}

        n_split_err = 0
        pieces = []
        if do_split:
            self._log("=== 第一步：切分（每段 %d 秒）===" % sec)
            self._prog(0.0, "正在切分 0/%d" % len(files))

            def rep(i, tot, name):
                self._prog(base + wmap["split"] * (i / float(tot or 1)),
                           "切分 %d/%d · %s" % (i, tot, name))

            errs = R.split_all(exe, files, split_dir, sec, log=self._log,
                               progress=rep, cancel=self._state)
            n_split_err = len(errs)
            pieces = R.list_obs(split_dir)
            lines.append("切分：%d 个文件 → %d 个切片，失败 %d 个" %
                         (len(files), len(pieces), n_split_err))
            base += wmap["split"]

        if do_half:
            if self._state.get("cancel"):
                lines.append("对半合并：已取消，跳过")
                base += wmap["half"]
            else:
                src_names = pieces or R.list_obs(split_dir if do_split else in_dir)
                src_dir = split_dir if do_split else in_dir
                plans = R.half_plans(src_names)
                self._log("=== 第二步：对半合并（%d 组）===" % len(plans))
                for out_name, names in plans:
                    self._log("  %s ← %d 片（%s…%s）" % (out_name, len(names), names[0],
                                                        names[-1]))
                if not plans:
                    self._log("  没有可合并的组（每组至少 2 片），跳过")
                    base += wmap["half"]
                else:
                    def rep2(i, tot, name):
                        self._prog(base + wmap["half"] * (i / float(tot or 1)),
                                   "合并 %d/%d · %s" % (i, tot, name))

                    done, failed = R.merge_groups(exe, plans, src_dir, half_dir,
                                                  log=self._log, progress=rep2,
                                                  cancel=self._state)
                    lines.append("对半合并：成功 %d 个，失败 %d 个" % (len(done), len(failed)))
                    base += wmap["half"]

        if do_all:
            if self._state.get("cancel"):
                lines.append("全部合并：已取消，跳过")
            else:
                src_names = pieces or R.list_obs(split_dir if do_split else in_dir)
                src_dir = split_dir if do_split else in_dir
                self._log("=== 第三步：全部合并 ===")
                self._prog(base, "正在全部合并…")
                ok_all = R.merge_all(exe, src_names, src_dir, all_file, log=self._log,
                                     cancel=self._state)
                lines.append("全部合并：%s → %s" % ("成功" if ok_all else "失败",
                                                  os.path.basename(all_file)))
                base += wmap["all"]

        secs = time.time() - t0
        cancelled = self._state.get("cancel")
        head = "已取消" if cancelled else ("处理完成" if n_split_err == 0 else "处理完成（有失败）")
        lines.append("用时 %.1f 秒" % secs)
        lines.append("输出目录：%s" % out_dir)
        self._q.put(("done", {"ok": n_split_err == 0 and not cancelled, "secs": secs,
                              "msg": head + "\n" + "\n".join(lines), "out_dir": out_dir}))


