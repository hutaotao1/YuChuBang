# -*- coding: utf-8 -*-
"""预处帮 · 核心业务：表格批量合并

支持 csv / txt / tsv / xlsx，四种合并单位（按文件名、按文件夹、按格式、全部一张），
四种表头策略，按列名或按列位置对齐，可选重排序号、加来源列、去掉重复行，
输出 csv（UTF-8 带 BOM，Excel 直接开）或 xlsx（标准库直接写，不依赖 openpyxl）。

典型场景：某目录下有 47 个按日期命名的文件夹，每个文件夹里都有同样 5 张 csv，
同名表格的表头一致、序号各自从 1 开始。按文件名合并后得到 5 张汇总表，
序号重排后是一条连续的主键，来源列能回查每一行出自哪一次观测。
"""

import csv
import datetime
import os
import re
import time
import zipfile

import core_base as cb

SUPPORTED = (".csv", ".txt", ".tsv", ".xlsx", ".xlsm")
ENCODINGS = ("utf-8-sig", "utf-8", "gbk", "gb18030", "utf-16")

MODES = (
    ("byname", "按文件名", "同名追加成一张"),
    ("byfolder", "按文件夹", "每个文件夹一张"),
    ("byext", "按格式", "同格式合成一张"),
    ("all", "全部一张", "全部拼成一张"),
)

HEADER_MODES = (
    ("auto", "自动", "首行像表头就只留一份"),
    ("each", "每份都有", "每份文件都跳过首行"),
    ("once", "只第一份", "只跳过第一份的首行"),
    ("none", "没表头", "原样拼接，不加表头行"),
)

_NUM_RE = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?$")
_NUM_COLS = {"序号", "序", "编号", "编号.", "no", "no.", "#", "index", "id", "行号"}


# ---------------------------------------------------------------- 基础
def natural_key(text):
    """20260710 这种名字按数字大小排，不会出现 10 排在 9 前面"""
    parts = re.split(r"(\d+)", text or "")
    key = []
    for i, p in enumerate(parts):
        if i % 2:
            key.append((1, int(p), ""))
        else:
            key.append((0, 0, p.lower()))
    return key


def _sniff(path):
    """返回 (编码, 分隔符)；读不出文本时编码为 None（按 xlsx 处理）"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return None, ","
    with open(path, "rb") as fp:
        raw = fp.read(16384)
    for enc in ENCODINGS:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
        if not text.strip():
            continue
        sample = text[:4000]
        delim = ","
        best = sample.count(delim)
        for cand in ("\t", ";", "|"):
            if sample.count(cand) > best:
                delim, best = cand, sample.count(cand)
        return enc, delim
    return "gb18030", ","


def read_rows(path):
    """读整张表成二维列表；返回 (rows, meta)"""
    enc, delim = _sniff(path)
    if enc is None:
        return [[cb._clean_cell(c) for c in r] for r in cb.read_xlsx(path)], {"xlsx": True}
    with open(path, "r", encoding=enc, newline="") as fp:
        rows = [[(c or "").strip() for c in r] for r in csv.reader(fp, delimiter=delim)]
    # 全空的尾行去掉，避免合并结果里出现一堆空行
    while rows and not any(c for c in rows[-1]):
        rows.pop()
    return rows, {"enc": enc, "delim": delim}


def first_row(path):
    enc, delim = _sniff(path)
    if enc is None:
        rows = cb.read_xlsx(path)
        return [cb._clean_cell(c) for c in rows[0]] if rows else []
    with open(path, "r", encoding=enc, newline="") as fp:
        for r in csv.reader(fp, delimiter=delim):
            return [(c or "").strip() for c in r]
    return []


def _norm(text):
    return re.sub(r"\s+", "", str(text or "")).lower()


def _is_header(candidate, header):
    """候选行是不是同一张表的表头：完全一致，或六成以上的列名能对上"""
    if not candidate:
        return False
    a = [_norm(c) for c in candidate if _norm(c)]
    b = set(_norm(c) for c in header if _norm(c))
    if not a or not b:
        return False
    if [_norm(c) for c in candidate] == [_norm(c) for c in header]:
        return True
    hit = sum(1 for c in a if c in b)
    return hit >= max(2, int(len(a) * 0.6))


def _looks_header(candidate):
    """没得比时，靠"没有数字"粗略判断首行是不是表头"""
    cells = [c for c in candidate if str(c).strip()]
    if not cells:
        return False
    numeric = sum(1 for c in cells if _NUM_RE.match(str(c).strip()))
    return numeric <= max(0, int(len(cells) * 0.2))


# ---------------------------------------------------------------- 分组
def _walk_files(root, exts=None, progress=None, cancel=None):
    exts = tuple(e.lower() for e in (exts or SUPPORTED))
    found = []
    dirs = []
    for dirpath, dirnames, _f in os.walk(root):
        dirnames.sort(key=natural_key)
        dirs.append(dirpath)
    total = max(1, len(dirs)) + 1
    for i, dirpath in enumerate(dirs):
        if cancel and cancel.get("cancel"):
            break
        try:
            names = sorted(os.listdir(dirpath), key=natural_key)
        except OSError:
            names = []
        for fn in names:
            if not fn.lower().endswith(exts):
                continue
            full = os.path.join(dirpath, fn)
            if os.path.isfile(full):
                found.append({"path": full, "name": fn,
                              "rel": os.path.relpath(full, root),
                              "dir": os.path.basename(dirpath) or root})
        if progress:
            progress(i + 1, total, "正在清点 %s" % (os.path.basename(dirpath) or root))
    return found


def group_files(files, mode):
    """按合并方式分组，返回 [{key, name, files, kind}]，顺序稳定"""
    buckets = {}
    for f in files:
        if mode == "byname":
            key = f["name"].lower()
            name = os.path.splitext(f["name"])[0]
            kind = "同名表格"
        elif mode == "byfolder":
            key = os.path.dirname(f["path"]).lower()
            name = f["dir"]
            kind = "同一文件夹"
        elif mode == "byext":
            ext = os.path.splitext(f["name"])[1].lower().lstrip(".")
            key = ext
            name = "全部%s表" % ext.upper()
            kind = "同一格式"
        else:
            key = "__all__"
            name = "全部表格"
            kind = "整目录"
        b = buckets.get(key)
        if b is None:
            b = buckets[key] = {"key": key, "name": name, "files": [], "kind": kind}
        b["files"].append(f)
    out = list(buckets.values())
    for g in out:
        g["files"].sort(key=lambda x: natural_key(x["rel"]))
    out.sort(key=lambda g: natural_key(g["name"]))
    return out


# ---------------------------------------------------------------- 表头与列
def plan_group(g, opts):
    """算出一组的列名、每份文件要跳过的表头行数、以及提示"""
    hmode = opts.get("header", "auto")
    align = opts.get("align", "name")
    files = g["files"]
    heads = {f["path"]: first_row(f["path"]) for f in files}
    warns = []
    skip = {f["path"]: 0 for f in files}
    cols = []

    if hmode == "none":
        width = max([len(h) for h in heads.values()] or [0])
        cols = ["列%d" % (i + 1) for i in range(width)]
        return {"columns": cols, "skip": skip, "warns": warns, "header": []}

    base_head = heads.get(files[0]["path"], [])
    for i, f in enumerate(files):
        h = heads.get(f["path"], [])
        if hmode == "each":
            skip[f["path"]] = 1
            if not base_head:
                base_head = h
        elif hmode == "once":
            skip[f["path"]] = 1 if i == 0 else 0
        else:  # auto
            if i == 0:
                skip[f["path"]] = 1 if (h and _looks_header(h)) else 0
                if skip[f["path"]]:
                    base_head = h
                else:
                    base_head = []
            elif not base_head:
                skip[f["path"]] = 0
            elif _is_header(h, base_head):
                skip[f["path"]] = 1
            elif _looks_header(h):
                skip[f["path"]] = 1
                warns.append("%s 的表头与首份不一致，按列名对齐" % f["name"])
            else:
                skip[f["path"]] = 0
    if hmode == "each" and not base_head:
        base_head = heads.get(files[0]["path"], [])

    if align == "name" and base_head:
        cols = list(base_head)
        for f in files:
            h = heads.get(f["path"], [])
            if not skip[f["path"]]:
                continue
            for c in h:
                if c and c not in cols:
                    cols.append(c)
        if len(cols) > len(base_head):
            warns.insert(0, "几张表结构不一样，已按列名并集对齐（共 %d 列）" % len(cols))
    else:
        width = max([len(h) for h in heads.values()] or [0])
        cols = list(base_head) + ["列%d" % (i + 1) for i in range(len(base_head), width)]
    return {"columns": cols, "skip": skip, "warns": warns, "header": base_head}


def _row_to_map(row, head, skip_head):
    """一行按列名对到字典；行比列名长时多出来的挂到 _extra 里"""
    m, extra = {}, []
    if not skip_head:
        for i, c in enumerate(row):
            if i < len(head):
                m[head[i]] = c
            else:
                extra.append(c)
    return m, extra


def _iter_rows(path):
    rows, _meta = read_rows(path)
    for r in rows:
        yield r


def _source_value(f, root, mode):
    if mode == "folder":
        return f["dir"]
    if mode == "file":
        return f["name"]
    if mode == "rel":
        return f["rel"]
    return None


def merge_group(g, opts, out_path, root, progress=None, cancel=None):
    """执行合并并写文件；返回统计信息"""
    plan = plan_group(g, opts)
    cols = plan["columns"]
    skip = plan["skip"]
    align = opts.get("align", "name")
    src_mode = opts.get("source", "")
    renum = bool(opts.get("renum"))
    dedup = bool(opts.get("dedup"))
    files = g["files"]

    out_header = list(cols)
    if src_mode:
        label = {"folder": "来源文件夹", "file": "来源文件", "rel": "来源路径"}[src_mode]
        out_header = [label] + out_header

    seq_at = None
    if renum:
        for i, c in enumerate(out_header):
            if _norm(c) in _NUM_COLS:
                seq_at = i
                break

    written, seen, warns = 0, set(), list(plan["warns"])
    buf = []
    writer = None
    fh = None
    fmt = opts.get("fmt", "csv")
    if fmt == "csv":
        fh = open(out_path, "w", newline="", encoding="utf-8-sig")
        writer = csv.writer(fh)

    def emit(row):
        nonlocal written
        if dedup:
            key = tuple(row)
            if key in seen:
                return False
            seen.add(key)
        written += 1
        if seq_at is not None:
            row[seq_at] = str(written)
        if writer is not None:
            writer.writerow(row)
        else:
            buf.append(row)
        return True

    if out_header and opts.get("header", "auto") != "none":
        if writer is not None:
            writer.writerow(out_header)
        else:
            buf.append(list(out_header))

    total = max(1, len(files))
    for i, f in enumerate(files):
        if cancel and cancel.get("cancel"):
            break
        while cancel and cancel.get("pause") and not cancel.get("cancel"):
            time.sleep(0.1)
            if progress:
                progress(i, total, "已暂停 · %s" % f["name"])
        if cancel and cancel.get("cancel"):
            break
        try:
            rows, _meta = read_rows(f["path"])
        except Exception as exc:  # noqa: BLE001
            warns.append("%s 读取失败：%s" % (f["name"], exc))
            continue
        skip_n = skip.get(f["path"], 0)
        head = rows[0] if (rows and skip_n) else []
        src = _source_value(f, root, src_mode)
        overflow = 0
        for row in rows[skip_n:]:
            if align == "name" and head:
                m, extra = _row_to_map(row, head, False)
                if extra:
                    overflow += 1
                out = [m.get(c, "") for c in cols]
            else:
                out = list(row) + [""] * max(0, len(cols) - len(row))
            if src is not None:
                out = [src] + out
            if not any(str(c).strip() for c in out):
                continue
            emit(out)
        if overflow:
            warns.append("%s 有 %d 行的列数多于表头，多出的列已丢弃" % (f["name"], overflow))
        if progress:
            progress(i + 1, total, "%s · 已写入 %d 行" % (f["name"], written))

    if fmt == "xlsx":
        write_xlsx(out_path, buf, sheet=g["name"])
    elif fh is not None:
        fh.close()
    width = len(out_header)
    return {"path": out_path, "rows": max(0, written), "cols": width,
            "sources": len(files), "warns": warns, "columns": out_header}


def preview_group(g, opts, limit=200, root=""):
    """不写盘，算出一组合并后的前若干行，用于界面预览"""
    plan = plan_group(g, opts)
    cols = plan["columns"]
    skip = plan["skip"]
    align = opts.get("align", "name")
    src_mode = opts.get("source", "")
    renum = bool(opts.get("renum"))
    head_out = list(cols)
    if src_mode:
        label = {"folder": "来源文件夹", "file": "来源文件", "rel": "来源路径"}[src_mode]
        head_out = [label] + head_out
    seq_at = None
    if renum:
        for i, c in enumerate(head_out):
            if _norm(c) in _NUM_COLS:
                seq_at = i
                break
    out = [head_out]
    n = 0
    root = root or g.get("root", "")
    for f in g["files"]:
        try:
            rows, _m = read_rows(f["path"])
        except Exception:  # noqa: BLE001
            continue
        skip_n = skip.get(f["path"], 0)
        head = rows[0] if (rows and skip_n) else []
        src = _source_value(f, root, src_mode)
        for row in rows[skip_n:]:
            if align == "name" and head:
                m, _extra = _row_to_map(row, head, False)
                line = [m.get(c, "") for c in cols]
            else:
                line = list(row) + [""] * max(0, len(cols) - len(row))
            if src is not None:
                line = [src] + line
            if not any(str(c).strip() for c in line):
                continue
            n += 1
            if seq_at is not None:
                line[seq_at] = str(n)
            out.append(line)
            if n >= limit:
                return out
    return out


# ---------------------------------------------------------------- 统计
def plan_all(root, mode, opts, exts=None, progress=None, cancel=None):
    """清点 + 分组 + 数行数，返回可直接铺到表格里的计划"""
    files = _walk_files(root, exts, progress, cancel)
    groups = group_files(files, mode)
    plans = []
    total = max(1, len(groups))
    for i, g in enumerate(groups):
        if cancel and cancel.get("cancel"):
            break
        g["root"] = root
        plan = plan_group(g, opts)
        rows_n, reads_ok = 0, 0
        for f in g["files"]:
            if cancel and cancel.get("cancel"):
                break
            try:
                rows, _meta = read_rows(f["path"])
            except Exception:  # noqa: BLE001
                continue
            reads_ok += 1
            rows_n += max(0, len(rows) - plan["skip"].get(f["path"], 0))
        plans.append({
            "name": g["name"], "kind": g["kind"], "files": g["files"],
            "rows": rows_n, "cols": len(plan["columns"]),
            "sources": len(g["files"]), "warns": plan["warns"],
            "columns": plan["columns"], "root": root,
            "bad": len(g["files"]) - reads_ok,
        })
        if progress:
            progress(i + 1, total, "正在统计 %s" % g["name"])
    plans.sort(key=lambda p: (0 if p["kind"] == "同名表格" else 1, natural_key(p["name"])))
    return plans


def out_name(name, suffix="_合并", ext="csv"):
    safe = re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "合并结果"
    return "%s%s.%s" % (safe, suffix, ext) if ext else "%s%s" % (safe, suffix)


def run(plans, opts, dst, progress=None, cancel=None):
    """按计划批量合并；返回 (完成列表, 失败列表)"""
    ok, errs = [], []
    os.makedirs(dst, exist_ok=True)
    taken = set()
    fmt = opts.get("fmt", "csv")
    suffix = opts.get("suffix", "_合并")
    total = max(1, len(plans))
    for i, p in enumerate(plans):
        if cancel and cancel.get("cancel"):
            break
        stem = out_name(p["name"], suffix, "")
        path = os.path.join(dst, "%s.%s" % (stem, fmt))
        k = 2
        while path in taken or os.path.exists(path):
            path = os.path.join(dst, "%s_%d.%s" % (stem, k, fmt))
            k += 1
        taken.add(path)
        g = {"key": p["name"], "name": p["name"], "files": p["files"],
             "kind": p["kind"], "root": p.get("root", "")}
        try:
            res = merge_group(g, opts, path, p.get("root", ""),
                              progress=None, cancel=cancel)
            ok.append(res)
            cb.write_log("合并", p["name"], path,
                         "成功：%d 行 / %d 份来源" % (res["rows"], res["sources"]))
        except Exception as exc:  # noqa: BLE001
            errs.append((p["name"], str(exc)))
            cb.write_log("合并", p["name"], path, "失败：" + str(exc))
        if progress:
            progress(i + 1, total, "已合并 %s" % os.path.basename(path))
    return ok, errs


# ---------------------------------------------------------------- 输出：xlsx
_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\
<Default Extension="xml" ContentType="application/xml"/>\
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>\
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>\
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>\
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>\
</Relationships>"""

_WB = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" \
xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">\
<sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>"""

_WB_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>\
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>\
</Relationships>"""

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">\
<fonts count="2"><font><sz val="11"/><name val="\u5fae\u8f6f\u96c5\u9ed1"/></font>\
<font><b/><sz val="11"/><name val="\u5fae\u8f6f\u96c5\u9ed1"/></font></fonts>\
<fills count="2"><fill><patternFill patternType="none"/></fill>\
<fill><patternFill patternType="gray125"/></fill></fills>\
<borders count="1"><border/></borders>\
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>\
<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>\
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>\
</styleSheet>"""


def _col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def write_xlsx(path, rows, sheet="合并结果"):
    """标准库写单工作表 xlsx：表头加粗、首行冻结、按内容估列宽"""
    name = re.sub(r"[\\/*?:\[\]]", "_", sheet or "Sheet1")[:28] or "Sheet1"
    widths, body = [], []
    for r_i, row in enumerate(rows):
        cells = []
        for c_i, val in enumerate(row):
            text = "" if val is None else str(val)
            if r_i == 0:
                widths.append(min(42, max(8, len(text) * 1.7 + 2)))
            if text == "":
                continue
            if _NUM_RE.match(text) and len(text) < 16:
                cells.append('<c r="%s%d"><v>%s</v></c>' % (_col_letter(c_i), r_i + 1, text))
            else:
                cells.append('<c r="%s%d" t="inlineStr" s="%d"><is><t xml:space="preserve">%s</t></is></c>'
                             % (_col_letter(c_i), r_i + 1, 1 if r_i == 0 else 0, _esc(text)))
        body.append('<row r="%d">%s</row>' % (r_i + 1, "".join(cells)))
    cols_xml = "".join('<col min="%d" max="%d" width="%.1f" customWidth="1"/>'
                       % (i + 1, i + 1, w) for i, w in enumerate(widths))
    sheet_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                 '<sheetViews><sheetView workbookViewId="0">'
                 '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                 '</sheetView></sheetViews>'
                 '<sheetFormatPr defaultRowHeight="15"/>'
                 '<cols>%s</cols><sheetData>%s</sheetData></worksheet>'
                 % (cols_xml, "".join(body)))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("xl/workbook.xml", _WB.format(name=_esc(name)))
        z.writestr("xl/_rels/workbook.xml.rels", _WB_RELS)
        z.writestr("xl/styles.xml", _STYLES)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return path
