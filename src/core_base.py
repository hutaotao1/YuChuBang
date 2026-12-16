# -*- coding: utf-8 -*-
"""
质检报告批量改名助手  v1.0

功能：
  1. 选择一个根文件夹，递归读取其中所有 .html / .htm 质检报告
  2. 表格第一列是文件名，后面依次是各级文件夹名称、大小、修改时间、完整路径
  3. 双击任意单元格直接改名，回车即生效，磁盘文件/文件夹同步改变
  4. 批量改名：查找替换 / 加前后缀 / 重新编号 / 按文件夹模板命名，执行前先预览
  5. 改名可撤销，并自动写改名记录

依赖：仅 Python 标准库（tkinter），双击「启动助手.bat」即可运行。
"""

import os
import re
import csv
import json
import shutil
import zipfile
import datetime
import xml.etree.ElementTree as ET
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_TITLE = "质检报告批量改名助手"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOG_PATH = os.path.join(APP_DIR, "操作记录.csv")

HTML_EXTS = (".html", ".htm")
ILLEGAL_CHARS = set('<>:"/\\|?*')
NOT_EDITABLE = ("size", "mtime", "path")
CN_NUM = "一二三四五六七八九十"

TEMPLATE_TOKEN = re.compile(r"\{([^{}]+)\}")


# ---------------------------------------------------------------- 工具函数
def cn_level(i):
    """1 -> 一级，11 -> 11级"""
    if 1 <= i <= 10:
        return CN_NUM[i - 1]
    return str(i)


def human_size(n):
    if n < 1024:
        return "%d B" % n
    n /= 1024.0
    if n < 1024:
        return "%.1f KB" % n
    n /= 1024.0
    return "%.2f MB" % n


def check_name(name):
    """返回 (是否合法, 错误说明)"""
    name = (name or "").strip()
    if not name:
        return False, "名称不能为空"
    if any(c in ILLEGAL_CHARS for c in name):
        return False, '名称不能包含以下字符：< > : " / \\ | ? *'
    if name.endswith("."):
        return False, "名称不能以英文句号结尾"
    if len(name) > 200:
        return False, "名称过长（超过 200 个字符）"
    return True, ""


def safe_rename(src, dst):
    """重命名；仅改大小写时用 replace，避免 Windows 报“已存在”"""
    if src != dst and os.path.normcase(src) == os.path.normcase(dst):
        os.replace(src, dst)
    else:
        os.rename(src, dst)


# ---------------------------------------------------------------- 编号表读取与匹配
NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

FORWARD_FILL_KEYS = ("序号", "市州", "地区", "市", "县", "州", "行政区", "单位", "分组")

TEMPLATE_PRESETS = (
    "{水库名称}{新编码}",
    "{水库名称}_{新编码}",
    "{水库名称}{新编码}质检报告",
    "{水库名称}质检报告{新编码}",
    "{序号}_{水库名称}_{新编码}",
    "{市州}_{水库名称}_{新编码}",
)


def _col_index(ref):
    m = re.match(r"([A-Z]+)", (ref or "").upper())
    if not m:
        return 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _clean_cell(v):
    if v is None:
        return ""
    v = str(v).strip()
    if re.match(r"^-?\d+\.0+$", v):
        v = v.split(".")[0]
    return v


def read_xlsx(path):
    """不依赖第三方库读取 xlsx 的第一张工作表"""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(NS_MAIN + "si"):
                shared.append("".join(t.text or "" for t in si.iter(NS_MAIN + "t")))
        sheets = sorted(n for n in names
                        if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheets:
            raise ValueError("这个文件里没有工作表")
        sheet = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in names else sheets[0]
        root = ET.fromstring(z.read(sheet))
    rows = []
    for row in root.iter(NS_MAIN + "row"):
        cells = {}
        for c in row.findall(NS_MAIN + "c"):
            idx = _col_index(c.get("r"))
            ctype = c.get("t")
            v = c.find(NS_MAIN + "v")
            inner = c.find(NS_MAIN + "is")
            if ctype == "s" and v is not None:
                try:
                    val = shared[int(v.text)]
                except (ValueError, IndexError):
                    val = ""
            elif ctype == "inlineStr" and inner is not None:
                val = "".join(x.text or "" for x in inner.iter(NS_MAIN + "t"))
            elif v is not None:
                val = v.text
            else:
                val = ""
            cells[idx] = _clean_cell(val)
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
    return rows


def read_csv_table(path):
    for enc in ("utf-8-sig", "gbk", "gb18030", "utf-16"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                sample = f.read(4096)
                f.seek(0)
                delim = "\t" if sample.count("\t") > sample.count(",") else ","
                return [[_clean_cell(c) for c in r] for r in csv.reader(f, delimiter=delim)]
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise ValueError("无法识别表格编码，请另存为 xlsx 或 UTF-8 的 CSV")


def read_table(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if ext in (".csv", ".txt", ".tsv"):
        return read_csv_table(path)
    if ext == ".xls":
        raise ValueError("不支持旧版 .xls，请用 Excel 另存为 .xlsx 后再导入")
    raise ValueError("只支持 xlsx / csv 格式的编号表")


def table_to_records(rows):
    """识别表头、拆分记录；只对“序号/市州”这类合并列向下填充"""
    if not rows:
        return [], []
    head_i, best = 0, -1
    for i, r in enumerate(rows[:6]):
        nonempty = sum(1 for c in r if str(c).strip())
        if nonempty > best:
            head_i, best = i, nonempty
    headers = [str(c).strip() for c in rows[head_i]]
    data = []
    for r in rows[head_i + 1:]:
        if not any(str(c).strip() for c in r):
            continue
        data.append(list(r) + [""] * max(0, len(headers) - len(r)))

    fill_cols = [i for i, h in enumerate(headers)
                 if any(k in h for k in FORWARD_FILL_KEYS)]
    last = {}
    for r in data:
        for i in fill_cols:
            cell = str(r[i]).strip()
            if cell:
                last[i] = cell
            elif last.get(i):
                r[i] = last[i]

    keep = [i for i, h in enumerate(headers) if h]
    headers = [headers[i] for i in keep]
    data = [[r[i] for i in keep] for r in data]

    def is_note_row(rec):
        """过滤表头续行/说明行：非空单元格全是“（旧编码）”这类括号注释"""
        cells = [str(rec.get(h, "")).strip() for h in headers]
        nonempty = [c for c in cells if c]
        if not nonempty:
            return True
        return all(re.fullmatch(r"[（(][^）)]{0,15}[)）]", c) for c in nonempty)

    records = [dict(zip(headers, r)) for r in data]
    records = [r for r in records if not is_note_row(r)]
    return headers, records


def norm_text(s):
    """全角转半角、去空格、转大写，用于宽松比对"""
    s = "" if s is None else str(s)
    out = []
    for ch in s:
        code = ord(ch)
        if code == 0x3000:
            code = 32
        elif 0xFF01 <= code <= 0xFF5E:
            code -= 0xFEE0
        out.append(chr(code))
    return re.sub(r"\s+", "", "".join(out)).upper()


def token_in(token, text):
    """编码比对：B6 不会误命中 B60"""
    t = norm_text(token)
    if not t:
        return False
    if re.fullmatch(r"[0-9A-Za-z_\-\.]+", t):
        pat = r"(?<![0-9A-Za-z])" + re.escape(t) + r"(?![0-9A-Za-z])"
        return re.search(pat, text) is not None
    return t in text


def detect_cols(headers):
    def find(keys):
        for h in headers:
            hn = norm_text(h)
            for k in keys:
                if norm_text(k) in hn:
                    return h
        return ""
    return {
        "name_col": find(["水库名称", "水库名", "工程名称", "名称"]),
        "old_col": find(["旧编码", "控制点编号", "原编码", "旧编号"]),
        "new_col": find(["新编码", "解算点标号", "解算点编号", "新编号"]),
        "res_col": find(["水库编号", "水库号", "工程编号"]),
    }


def build_new_name(tpl, rec, cols, stem):
    vals = {k: ("" if v is None else str(v)) for k, v in rec.items()}
    vals["水库名称"] = rec.get(cols.get("name_col", ""), "")
    vals["旧编码"] = rec.get(cols.get("old_col", ""), "")
    vals["新编码"] = rec.get(cols.get("new_col", ""), "")
    vals["水库编号"] = rec.get(cols.get("res_col", ""), "")
    vals["原名"] = stem

    def rep(m):
        k = m.group(1).strip()
        return vals.get(k, "")

    return TEMPLATE_TOKEN.sub(rep, tpl).strip()


def strip_session_prefix(name):
    """“A新场河水库” -> (“新场河水库”, “A”)：表里用 A/B 前缀区分两个时段"""
    if len(name) >= 2 and name[0] in "AB" and ord(name[1]) > 127:
        return name[1:], name[0]
    return name, ""


def detect_session(text):
    """从文件夹/文件名里找 A/B 时段标记，如 ASZ001A、LPZ005B"""
    m = re.search(r"[A-Z]{2,}[0-9]{2,}([AB])(?![0-9A-Za-z])", text)
    return m.group(1) if m else ""


def prefix_with_session(token, text):
    """编码只差一个时段后缀：表里 ASZ001，文件夹里 ASZ001A"""
    t = norm_text(token)
    if not t:
        return ""
    m = re.search(re.escape(t) + r"([AB])(?![0-9A-Za-z])", text)
    return m.group(1) if m else ""


def match_by_table(file_rows, records, cols, template, require_name=True,
                   key_col="", search_path=True):
    """把文件与编号表逐条比对。search_path=True 时连所在文件夹名一起比对
    （很多项目水库名/编码写在文件夹名里，文件名只是观测文件名）"""
    results = []
    for row in file_rows:
        stem = os.path.splitext(row["name"])[0]
        fname = norm_text(stem)
        text = fname
        if search_path and row.get("parts"):
            text = norm_text("".join(row["parts"])) + fname
        cands = []
        for rec in records:
            namev = norm_text(rec.get(cols["name_col"], "")) if cols.get("name_col") else ""
            oldv = rec.get(cols["old_col"], "") if cols.get("old_col") else ""
            newv = rec.get(cols["new_col"], "") if cols.get("new_col") else ""
            resv = rec.get(cols["res_col"], "") if cols.get("res_col") else ""
            base_name, name_sess = strip_session_prefix(namev)
            rec_sess = name_sess
            if not rec_sess and newv:
                nv = norm_text(newv)
                if len(nv) > 1 and nv[-1] in "AB" and nv[-2].isdigit():
                    rec_sess = nv[-1]
            score = 0
            sess_hit = ""
            if key_col:
                kv = rec.get(key_col, "")
                if kv and token_in(kv, text):
                    score = 6
                    if token_in(kv, fname):
                        score += 1
            else:
                if oldv and token_in(oldv, text):
                    score += 4
                if newv and token_in(newv, text):
                    score += 3
                if resv and len(norm_text(resv)) >= 2 and token_in(resv, text):
                    score += 1
                if namev and namev in text:
                    score += 2
                elif base_name and base_name != namev and base_name in text:
                    score += 2
                    sess_hit = name_sess
                if score == 0:
                    # 编码只差一个时段后缀，如 ASZ001 vs 文件夹 ASZ001A
                    for cand, weight in ((oldv, 3), (newv, 2)):
                        if cand:
                            s = prefix_with_session(cand, text)
                            if s:
                                score = weight
                                sess_hit = s
                                break
                # 直接写在文件名里的，比只在文件夹名里的更可信
                if score and (token_in(oldv, fname) or token_in(newv, fname)
                              or (namev and namev in fname)):
                    score += 1
            if score and require_name and namev and namev not in text \
                    and not (base_name and base_name in text):
                score = 0
            if score:
                cands.append({"score": score, "rec": rec,
                              "sess": rec_sess, "hit": sess_hit,
                              "name_ok": bool(namev and (namev in text or
                                                         (base_name and base_name in text)))})

        item = {"row": row, "rec": None, "new": "", "status": "未匹配（可手动填）", "note": ""}
        if cands:
            top = max(c["score"] for c in cands)
            best = [c for c in cands if c["score"] == top]
            if len(best) > 1:
                hint = detect_session(text)
                if hint:
                    narrowed = [c for c in best if (c["sess"] or c["hit"]) == hint]
                    if narrowed:
                        best = narrowed
            if len(best) > 1:
                item["status"] = "多个候选，需手动"
                item["note"] = " / ".join(
                    "%s(%s)" % (c["rec"].get(cols["name_col"], ""),
                                c["rec"].get(cols["new_col"], ""))
                    for c in best[:4])
            else:
                rec = best[0]["rec"]
                item["rec"] = rec
                newname = build_new_name(template, rec, cols, stem)
                if not os.path.splitext(newname)[1]:
                    newname += os.path.splitext(row["name"])[1]
                item["new"] = newname
                if not newname:
                    item["status"] = "模板未生成名称"
                elif newname == row["name"]:
                    item["status"] = "无需修改"
                else:
                    ok, msg = check_name(newname)
                    note = ""
                    if not ok:
                        fixed = re.sub(r'[<>:"/\\|?*]', "-", newname).strip().rstrip(".")
                        ok2, _ = check_name(fixed)
                        if ok2:
                            newname = fixed
                            item["new"] = fixed
                            note = "名称里的非法字符已替换为 -"
                            ok = True
                        else:
                            item["status"] = "名称不合法"
                            item["note"] = msg
                    if ok:
                        if not best[0]["name_ok"]:
                            item["status"] = "已匹配（名称写法不同）"
                            note2 = "表里名称：%s" % rec.get(cols.get("name_col", ""), "")
                            item["note"] = (note + "；" if note else "") + note2
                        else:
                            item["status"] = "已匹配"
                            item["note"] = note
        results.append(item)

    # 改后重名 / 磁盘冲突 检查
    owners = {}
    for it in results:
        if it["status"].startswith("已匹配"):
            d = os.path.dirname(it["row"]["path"]).lower()
            owners.setdefault((d, it["new"].lower()), []).append(it)
    for _, its in owners.items():
        if len(its) > 1:
            for it in its:
                it["status"] = "改后重名，需手动"
    for it in results:
        if not it["status"].startswith("已匹配"):
            continue
        target = os.path.join(os.path.dirname(it["row"]["path"]), it["new"])
        if os.path.exists(target) and os.path.normcase(target) != os.path.normcase(it["row"]["path"]):
            it["status"] = "磁盘已有同名文件"
    return results


def scan_files(root):
    """递归扫描目录下所有 html 报告，返回行数据列表"""
    rows = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort(key=str.lower)
        rel = os.path.relpath(dirpath, root)
        parts = [] if rel == "." else rel.split(os.sep)
        for fn in sorted(filenames, key=str.lower):
            if not fn.lower().endswith(HTML_EXTS):
                continue
            full = os.path.join(dirpath, fn)
            try:
                st = os.stat(full)
                size = human_size(st.st_size)
                mtime = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            except OSError:
                size, mtime = "", ""
            rows.append({
                "path": full,
                "parts": parts,
                "name": fn,
                "size": size,
                "mtime": mtime,
            })
    return rows


KNOWN_EXT = {
    "html", "htm", "xhtml", "mhtml", "pdf", "doc", "docx", "wps", "xls", "xlsx",
    "csv", "txt", "md", "rtf", "ppt", "pptx", "json", "xml", "yml", "yaml",
    "png", "jpg", "jpeg", "bmp", "gif", "webp", "tif", "tiff", "svg",
    "mp4", "mov", "avi", "mkv", "mp3", "wav", "zip", "rar", "7z", "tar", "gz",
    "dwg", "dxf", "shp", "kml", "kmz", "dat", "log", "ini", "cfg",
}


def make_new_name(old_name, stem):
    """把新主体名 + 原扩展名拼成完整文件名（用户自带扩展名则保留）

    注意：像 LP004236D.26O.html 这种“主体里带点”的文件名，
    直接看 splitext 尾部会被误判成扩展名（.26O），所以只在尾部是
    已知扩展名时才认为用户自带扩展名。
    """
    ext = os.path.splitext(old_name)[1]
    new = (stem or "").strip()
    if not new:
        return new
    tail = os.path.splitext(new)[1]
    tail_key = tail.lstrip(".").lower()
    if tail and tail_key and (tail.lower() == ext.lower() or tail_key in KNOWN_EXT):
        return new
    if ext and new.lower().endswith(ext.lower()):
        return new
    return new + ext


def apply_template(tpl, row, idx):
    """模板占位符：{1}{2}..各级文件夹名，{n} 序号，{n:3} 补零序号，{原名} 原文件名"""
    stem = os.path.splitext(row["name"])[0]
    parts = row["parts"]

    def rep(m):
        tok = m.group(1).strip()
        if tok == "原名":
            return stem
        if tok.startswith("n"):
            if ":" in tok:
                _, pad = tok.split(":", 1)
                try:
                    return str(idx).zfill(int(pad))
                except ValueError:
                    return str(idx)
            return str(idx)
        if tok.isdigit():
            k = int(tok)
            return parts[k - 1] if 0 < k <= len(parts) else ""
        return m.group(0)

    return TEMPLATE_TOKEN.sub(rep, tpl)


def write_log(action, old_path, new_path, result):
    new_file = not os.path.exists(LOG_PATH)
    try:
        with open(LOG_PATH, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["时间", "操作", "原路径", "新路径", "结果"])
            w.writerow([datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        action, old_path, new_path, result])
    except OSError:
        pass


# ---------------------------------------------------------------- 批量改名窗口
