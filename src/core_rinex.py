# -*- coding: utf-8 -*-
"""预处帮 · 核心业务：GFZRNX 的 RINEX 切分与合并

思路和用户原来那三个 PowerShell 脚本完全一致，只是搬进界面里：
  1) 切分：gfzrnx -finp <文件> -fout <目录>::RX2:: -kv -f -split <秒>
  2) 对半合并：按「文件名去掉最后一位」分组，组内按最后一位排序，
     从中间向上取整切开，前一半合并成一个、后一半合并成一个，
     输出名 <组名>_<首尾后缀>.26o，每半不足 2 个文件就跳过。
  3) 全部合并：整目录的切片合成一个文件。

所有输出都落在用户指定的目录里，源目录只读不写。
"""

import math
import os
import re
import subprocess
import threading
import time

OBS_RE = re.compile(r"\.\d{2}[oO]$")
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_PROCESS_SUSPEND_RESUME = 0x0800


# ---------------------------------------------------------------- 基础
def is_obs(name):
    return bool(OBS_RE.search(name or ""))


def list_obs(folder):
    """目录里的 RINEX 观测文件（不递归，和原脚本一致）"""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return sorted(n for n in names
                  if is_obs(n) and os.path.isfile(os.path.join(folder, n)))


def year_tag(files):
    """从切片文件名里取两位年号（.26o → 26），取不到就用 26"""
    for f in files:
        ext = os.path.splitext(f)[1]
        if len(ext) >= 4 and ext[-3:].lower() == "o" and ext[1:3].isdigit():
            return ext[1:3]
    return "26"


def find_gfzrnx(extra_dirs=()):
    """自动找 gfzrnx：环境变量、程序目录、桌面/下载、指定目录、各盘 Tools 目录"""
    cands = []
    env = os.environ.get("GFZRNX")
    if env:
        cands.append(env)
    here = os.path.dirname(os.path.abspath(__file__))
    home = os.path.expanduser("~")
    roots = [here, os.path.dirname(here), os.path.join(home, "Desktop"),
             os.path.join(home, "Downloads"), os.path.join(home, "Documents"),
             os.path.join(home, "桌面"), os.path.join(home, "下载")]
    roots.extend(extra_dirs)
    for d in roots:
        if not d or not os.path.isdir(d):
            continue
        try:
            for n in sorted(os.listdir(d)):
                if n.lower().startswith("gfzrnx") and n.lower().endswith(".exe"):
                    cands.append(os.path.join(d, n))
                sub = os.path.join(d, n, "Tools")
                if os.path.isdir(sub):
                    for m in sorted(os.listdir(sub)):
                        if m.lower().startswith("gfzrnx") and m.lower().endswith(".exe"):
                            cands.append(os.path.join(sub, m))
        except OSError:
            continue
    for p in cands:
        if p and os.path.isfile(p):
            return os.path.normpath(p)
    return ""


def _win_suspend(pid, on):
    """把子进程挂起 / 恢复（Windows 的 NtSuspendProcess），失败就当没停"""
    if os.name != "nt" or not pid:
        return False
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(_PROCESS_SUSPEND_RESUME, False, int(pid))
        if not h:
            return False
        try:
            fn = (ctypes.windll.ntdll.NtSuspendProcess if on
                  else ctypes.windll.ntdll.NtResumeProcess)
            return fn(h) == 0
        finally:
            k32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        return False


def _wait_resume(state, log=None):
    """暂停时卡在这里，直到点「继续」或被停止；返回 True 表示已被停止"""
    if not state:
        return False
    said = False
    while state.get("pause") and not state.get("cancel"):
        if not said and log:
            log("  · 已暂停，等待继续…")
            said = True
        time.sleep(0.08)
    return bool(state.get("cancel"))


def _run(exe, args, log=None, cancel=None):
    """跑一次 gfzrnx，返回 (returncode, output lines)

    cancel = {"cancel": bool, "pause": bool}
    pause 为 True 时挂起子进程（gfzrnx 不会继续写任何切片），恢复后接着跑。
    """
    cmd = [exe] + list(args)
    if log:
        log("  > " + " ".join('"%s"' % a if " " in a else a for a in cmd[1:]))
    out = []
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace",
                             creationflags=_NO_WINDOW)
    except OSError as exc:
        return -1, ["无法启动 gfzrnx：%s" % exc]

    stop_watch = threading.Event()
    suspended = {"on": False}

    def watch():
        while not stop_watch.is_set():
            want = bool(cancel and cancel.get("pause")) and not (
                cancel and cancel.get("cancel"))
            if want != suspended["on"]:
                if _win_suspend(p.pid, want):
                    suspended["on"] = want
            stop_watch.wait(0.1)

    def safe_kill():
        if suspended["on"]:
            _win_suspend(p.pid, False)
            suspended["on"] = False
        try:
            p.kill()
        except OSError:
            pass

    if cancel is not None and os.name == "nt":
        threading.Thread(target=watch, daemon=True).start()
    try:
        for line in p.stdout:
            line = line.rstrip()
            out.append(line)
            if log and line:
                log("    " + line)
            if cancel and cancel.get("cancel"):
                safe_kill()
                break
    finally:
        stop_watch.set()
        try:
            p.stdout.close()
        except OSError:
            pass
    code = p.wait()
    if suspended["on"]:
        _win_suspend(p.pid, False)
    return code, out


def _safe_mkdir(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)


# ---------------------------------------------------------------- 切分
def rx2_token(out_dir):
    """gfzrnx 的自动命名占位符：必须是「目录\\::RX2::」这种带反斜杠的字符串。
    注意不能用 os.path.join —— ntpath 会把 '::RX2::' 当成盘符，把前面的目录吞掉。"""
    return out_dir.rstrip("\\/") + "\\" + "::RX2::"


def split_all(exe, files, out_dir, seconds, log=None, progress=None, cancel=None):
    """把 files 逐个按 seconds 秒切成小片，输出到 out_dir（gfzrnx 自动命名）"""
    _safe_mkdir(out_dir)
    token = rx2_token(out_dir)
    total = len(files)
    errors = []
    for i, path in enumerate(files, 1):
        if cancel and cancel.get("cancel"):
            break
        if cancel and _wait_resume(cancel, log):
            break
        name = os.path.basename(path)
        if log:
            log("[%d/%d] 切分 %s（每段 %d 秒）" % (i, total, name, seconds))
        code, out = _run(exe, ["-finp", path, "-fout", token,
                               "-kv", "-f", "-split", str(int(seconds))],
                         log=log, cancel=cancel)
        if code != 0:
            errors.append((name, code))
            if log:
                log("  ! 失败（返回码 %s）" % code)
        if progress:
            progress(i, total, name)
    return errors


# ---------------------------------------------------------------- 分组
def group_pieces(files):
    """按「去掉最后一位」分组：abcd123a / abcd123b → abcd123"""
    groups = {}
    for name in files:
        stem, ext = os.path.splitext(name)
        if len(stem) < 2:
            continue
        base, suffix = stem[:-1], stem[-1]
        groups.setdefault(base, {"ext": ext, "items": []})
        groups[base]["items"].append((suffix, name))
    for g in groups.values():
        g["items"].sort(key=lambda t: t[0])
    return groups


def half_plans(files, keep_ext=True):
    """对半合并计划：[(输出文件名, [输入文件名...]), ...]"""
    plans = []
    groups = group_pieces(files)
    for base in sorted(groups):
        g = groups[base]
        items = g["items"]
        n = len(items)
        if n < 2:
            continue
        pos = int(math.ceil(n / 2.0))
        parts = [items[:pos]]
        if pos <= n - 1:
            parts.append(items[pos:])
        ext = g["ext"] if keep_ext else os.path.splitext(items[0][1])[1]
        for part in parts:
            if len(part) < 2:
                continue
            tag = part[0][0] + part[-1][0]
            plans.append(("%s_%s%s" % (base, tag, ext), [p[1] for p in part]))
    return plans


def merge_groups(exe, plans, in_dir, out_dir, log=None, progress=None, cancel=None):
    """按计划合并：plans 里是 (输出名, [输入名...])"""
    _safe_mkdir(out_dir)
    total = len(plans)
    done = []
    failed = []
    for i, (out_name, names) in enumerate(plans, 1):
        if cancel and cancel.get("cancel"):
            break
        if cancel and _wait_resume(cancel, log):
            break
        out_path = os.path.join(out_dir, out_name)
        if log:
            log("[%d/%d] 合并 %d 个切片 → %s" % (i, total, len(names), out_name))
        args = ["-finp"] + [os.path.join(in_dir, n) for n in names] + \
               ["-fout", out_path, "-kv", "-f"]
        code, _out = _run(exe, args, log=log, cancel=cancel)
        if code == 0 and os.path.isfile(out_path):
            done.append(out_path)
        else:
            failed.append(out_name)
            if log:
                log("  ! 失败：%s" % out_name)
        if progress:
            progress(i, total, out_name)
    return done, failed


def merge_all(exe, names, in_dir, out_file, log=None, cancel=None):
    """整个目录合成一个文件"""
    if not names:
        return False
    if cancel and _wait_resume(cancel, log):
        return False
    args = ["-finp"] + [os.path.join(in_dir, n) for n in names] + \
           ["-fout", out_file, "-kv", "-f"]
    if log:
        log("全部合并：%d 个切片 → %s" % (len(names), os.path.basename(out_file)))
    code, _out = _run(exe, args, log=log, cancel=cancel)
    return code == 0 and os.path.isfile(out_file)