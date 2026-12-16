# -*- coding: utf-8 -*-
"""预处帮 · 核心业务：扫描、改名、导出、撤销、配置"""

import csv
import datetime
import json
import os
import shutil
import stat as statmod
import subprocess
import time

import core_base as cb

APP_NAME = "预处帮"
OLD_NAME = "质检报告助手"
_APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
DATA_DIR = os.path.join(_APPDATA, APP_NAME)
_OLD_DIR = os.path.join(_APPDATA, OLD_NAME)
try:
    os.makedirs(DATA_DIR, exist_ok=True)
    # 老版本的用户配置直接沿用，不让人重选目录
    if os.path.isdir(_OLD_DIR) and not os.path.exists(os.path.join(DATA_DIR, "config.json")):
        for fn in ("config.json", "操作记录.csv"):
            src = os.path.join(_OLD_DIR, fn)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(DATA_DIR, fn))
except OSError:
    DATA_DIR = os.path.expanduser("~")

CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
cb.LOG_PATH = os.path.join(DATA_DIR, "操作记录.csv")

UNDO = []          # 每项: {"label": str, "pairs": [(old_path, new_path), ...]}
HTML_EXTS = cb.HTML_EXTS

EXT_PRESETS = (
    ("网页报告", "html;htm"),
    ("PDF", "pdf"),
    ("Word", "docx;doc"),
    ("Excel", "xlsx;xls"),
    ("图片", "jpg;jpeg;png;bmp;tif;tiff"),
    ("全部文件", "*"),
)


# ---------------------------------------------------------------- 配置
def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return {}


def save_config(data):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
    except OSError:
        pass


# ---------------------------------------------------------------- 后缀
def parse_exts(text):
    """'html;htm' -> ('.html', '.htm')；'*' 或空 -> () 表示所有文件"""
    raw = (text or "").replace(",", ";").replace("，", ";").replace(" ", ";")
    out = []
    for tok in raw.split(";"):
        tok = tok.strip().lstrip("*").lstrip(".").lower()
        if not tok:
            continue
        if tok in ("all", "全部"):
            return ()
        out.append("." + tok)
    return tuple(dict.fromkeys(out))


def exts_label(exts):
    if not exts:
        return "全部文件"
    return " ".join(e.lstrip(".").upper() for e in exts)


# ---------------------------------------------------------------- 扫描
def scan(root, exts=HTML_EXTS, progress=None, cancel=None):
    """递归扫描；exts 为空表示所有文件"""
    rows, dirs = [], []
    for dirpath, dirnames, _files in os.walk(root):
        if cancel and cancel.get("cancel"):
            break
        dirnames.sort(key=str.lower)
        dirs.append(dirpath)
    total = max(1, len(dirs))
    for i, dirpath in enumerate(dirs):
        if cancel and cancel.get("cancel"):
            break
        rel = os.path.relpath(dirpath, root)
        parts = [] if rel == "." else rel.split(os.sep)
        try:
            names = sorted(os.listdir(dirpath), key=str.lower)
        except OSError:
            names = []
        for fn in names:
            if exts and not fn.lower().endswith(exts):
                continue
            full = os.path.join(dirpath, fn)
            if not os.path.isfile(full):
                continue
            try:
                st = os.stat(full)
                size = cb.human_size(st.st_size)
                mtime = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            except OSError:
                size, mtime = "", ""
            rows.append({"path": full, "parts": parts, "name": fn,
                         "size": size, "mtime": mtime})
        if progress:
            progress(i + 1, total, os.path.basename(dirpath) or root)
    return rows


def scan_html(root, progress=None, cancel=None):  # 兼容旧调用
    return scan(root, HTML_EXTS, progress, cancel)


# ---------------------------------------------------------------- 改名
def rename_pairs(pairs, progress=None, cancel=None):
    """pairs: [(src, new_name)] → (done_pairs, errors)"""
    done, errors = [], []
    total = max(1, len(pairs))
    for i, (src, new_name) in enumerate(pairs):
        if cancel and cancel.get("cancel"):
            break
        dst = os.path.join(os.path.dirname(src), new_name)
        try:
            cb.safe_rename(src, dst)
            cb.write_log("改名", src, dst, "成功")
            done.append((src, dst))
        except OSError as exc:
            errors.append((src, new_name, str(exc)))
            cb.write_log("改名", src, dst, "失败：" + str(exc))
        if progress:
            progress(i + 1, total, "%s → %s" % (os.path.basename(src), new_name))
    if done:
        UNDO.append({"label": "改名 %d 个" % len(done), "pairs": done})
        del UNDO[:-20]
    return done, errors


def undo_last(progress=None, cancel=None):
    if not UNDO:
        return 0, "没有可撤销的操作了"
    op = UNDO[-1]
    pairs = [(new, os.path.basename(old)) for old, new in op["pairs"]][::-1]
    done, errors = [], []
    total = max(1, len(pairs))
    for i, (src, new_name) in enumerate(pairs):
        if cancel and cancel.get("cancel"):
            break
        dst = os.path.join(os.path.dirname(src), new_name)
        try:
            if os.path.exists(src):
                cb.safe_rename(src, dst)
                cb.write_log("撤销", src, dst, "成功")
                done.append((src, dst))
        except OSError as exc:
            errors.append(str(exc))
        if progress:
            progress(i + 1, total, os.path.basename(src))
    if done:
        UNDO.pop()
    msg = "已撤销 %d 个文件" % len(done)
    if errors:
        msg += "，%d 个失败" % len(errors)
    return len(done), msg


# ---------------------------------------------------------------- 导出（复制）
def _unique(path, taken):
    if path not in taken and not os.path.exists(path):
        taken.add(path)
        return path
    stem, ext = os.path.splitext(path)
    k = 2
    while True:
        cand = "%s_%d%s" % (stem, k, ext)
        if cand not in taken and not os.path.exists(cand):
            taken.add(cand)
            return cand
        k += 1


def export_copy(items, src_root, dst_root, keep_tree=True,
                progress=None, cancel=None, manifest=True):
    """items: [(src_path, new_name)] 复制到 dst_root，源文件不动"""
    done, errors = [], []
    taken = set()
    total = max(1, len(items))
    for i, (src, new_name) in enumerate(items):
        if cancel and cancel.get("cancel"):
            break
        # 暂停：导出可以在文件之间停下来，点了继续接着拷
        while cancel and cancel.get("pause") and not cancel.get("cancel"):
            time.sleep(0.1)
        if cancel and cancel.get("cancel"):
            break
        if keep_tree:
            rel = os.path.relpath(os.path.dirname(src), src_root)
            sub = "" if rel == "." else rel
        else:
            sub = ""
        dest_dir = os.path.join(dst_root, sub) if sub else dst_root
        try:
            os.makedirs(dest_dir, exist_ok=True)
            dst = _unique(os.path.join(dest_dir, new_name), taken)
            shutil.copy2(src, dst)
            # 源文件是只读的（很多导出盘/归档盘都是），复制出来的副本要能改能删
            try:
                os.chmod(dst, os.stat(dst).st_mode | statmod.S_IWRITE)
            except OSError:
                pass
            done.append((src, dst))
        except OSError as exc:
            errors.append((src, new_name, str(exc)))
        if progress:
            progress(i + 1, total, new_name)
    if manifest and done:
        try:
            path = os.path.join(dst_root, "导出清单_%s.csv"
                                % datetime.datetime.now().strftime("%Y%m%d_%H%M"))
            with open(path, "w", newline="", encoding="utf-8-sig") as fp:
                wr = csv.writer(fp)
                wr.writerow(["序号", "原文件", "导出文件"])
                for k, (src, dst) in enumerate(done, 1):
                    wr.writerow([k, src, dst])
        except OSError:
            pass
    return done, errors


def open_folder(path):
    try:
        if path and os.path.isdir(path):
            subprocess.Popen(["explorer", os.path.normpath(path)])
    except OSError:
        pass


def reveal_file(path):
    """在资源管理器里打开所在文件夹并选中这个文件；文件没了就退回到打开目录"""
    try:
        if not path:
            return False
        p = os.path.normpath(path)
        if os.path.exists(p):
            subprocess.Popen('explorer /select,"%s"' % p)
            return True
        parent = os.path.dirname(p)
        if parent and os.path.isdir(parent):
            open_folder(parent)
            return True
    except OSError:
        pass
    return False