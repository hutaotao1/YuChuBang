# -*- coding: utf-8 -*-
"""匹配加速版：与 core_base.match_by_table 结果完全一致，但预编译模式 + 缓存归一化"""

import os
import re

import core_base as cb

_NORM_CACHE = {}
_PAT_CACHE = {}
_SESS_CACHE = {}
_ALNUM = re.compile(r"[0-9A-Za-z_\-\.]+")


def _norm(s):
    s = "" if s is None else str(s)
    v = _NORM_CACHE.get(s)
    if v is None:
        v = cb.norm_text(s)
        _NORM_CACHE[s] = v
    return v


def _matcher(tok):
    """返回 ('re', pattern) 或 ('in', 子串) 或 None"""
    t = _norm(tok)
    if not t:
        return None
    if _ALNUM.fullmatch(t):
        p = _PAT_CACHE.get(t)
        if p is None:
            p = re.compile(r"(?<![0-9A-Za-z])" + re.escape(t) + r"(?![0-9A-Za-z])")
            _PAT_CACHE[t] = p
        return ("re", p)
    return ("in", t)


def _hit(m, text):
    if m is None:
        return False
    if m[0] == "re":
        return m[1].search(text) is not None
    return m[1] in text


def _sess_pat(tok):
    """编码只差一个时段后缀：预编译 (?...) 模式"""
    t = _norm(tok)
    if not t:
        return None
    p = _SESS_CACHE.get(t)
    if p is None:
        p = re.compile(re.escape(t) + r"([AB])(?![0-9A-Za-z])")
        _SESS_CACHE[t] = p
    return p


def _prepare(records, cols, key_col=""):
    name_col = cols.get("name_col", "")
    old_col = cols.get("old_col", "")
    new_col = cols.get("new_col", "")
    res_col = cols.get("res_col", "")
    out = []
    for rec in records:
        name_raw = rec.get(name_col, "") if name_col else ""
        namev = _norm(name_raw)
        base_name, name_sess = cb.strip_session_prefix(namev) if namev else ("", "")
        old_raw = rec.get(old_col, "") if old_col else ""
        new_raw = rec.get(new_col, "") if new_col else ""
        res_raw = rec.get(res_col, "") if res_col else ""
        newv = _norm(new_raw)
        rec_sess = name_sess
        if not rec_sess and newv and len(newv) > 1 and newv[-1] in "AB" and newv[-2].isdigit():
            rec_sess = newv[-1]
        resv = _norm(res_raw)
        key_raw = rec.get(key_col, "") if key_col else ""
        out.append({
            "rec": rec, "namev": namev, "base": base_name if base_name != namev else "",
            "sess": rec_sess,
            "old_m": _matcher(old_raw), "new_m": _matcher(new_raw),
            "res_m": _matcher(res_raw) if len(resv) >= 2 else None,
            "old_raw": old_raw, "new_raw": new_raw,
            "old_s": _sess_pat(old_raw), "new_s": _sess_pat(new_raw),
            "key_raw": key_raw, "key_m": _matcher(key_raw),
        })
    return out


def match_files(file_rows, records, cols, template, require_name=True,
                key_col="", search_path=True):
    prepared = _prepare(records, cols, key_col)
    results = []
    total = max(1, len(prepared))
    for row in file_rows:
        stem = os.path.splitext(row["name"])[0]
        fname = _norm(stem)
        text = fname
        if search_path and row.get("parts"):
            text = _norm("".join(row["parts"])) + fname
        cands = []
        for p in prepared:
            namev = p["namev"]
            score = 0
            sess_hit = ""
            if key_col:
                if p["key_raw"] and _hit(p["key_m"], text):
                    score = 6
                    if _hit(p["key_m"], fname):
                        score += 1
            else:
                if _hit(p["old_m"], text):
                    score += 4
                if _hit(p["new_m"], text):
                    score += 3
                if _hit(p["res_m"], text):
                    score += 1
                if namev and namev in text:
                    score += 2
                elif p["base"] and p["base"] in text:
                    score += 2
                    sess_hit = p["sess"]
                if score == 0:
                    for raw, weight, pat in ((p["old_raw"], 3, p["old_s"]), (p["new_raw"], 2, p["new_s"])):
                        if not raw or pat is None:
                            continue
                        m = pat.search(text)
                        if m:
                            score = weight
                            sess_hit = m.group(1)
                            break
                if score and (_hit(p["old_m"], fname) or _hit(p["new_m"], fname)
                              or (namev and namev in fname)):
                    score += 1
            if score and require_name and namev and namev not in text \
                    and not (p["base"] and p["base"] in text):
                score = 0
            if score:
                cands.append({"score": score, "rec": p["rec"], "sess": p["sess"],
                              "hit": sess_hit,
                              "name_ok": bool(namev and (namev in text or
                                                         (p["base"] and p["base"] in text)))})
        item = {"row": row, "rec": None, "new": "", "status": "未匹配（可手动填）", "note": ""}
        if cands:
            top = max(c["score"] for c in cands)
            best = [c for c in cands if c["score"] == top]
            if len(best) > 1:
                hint = cb.detect_session(text)
                if hint:
                    narrowed = [c for c in best if (c["sess"] or c["hit"]) == hint]
                    if narrowed:
                        best = narrowed
            if len(best) > 1:
                item["status"] = "多个候选，需手动"
                item["note"] = " / ".join(
                    "%s(%s)" % (c["rec"].get(cols.get("name_col", ""), ""),
                                c["rec"].get(cols.get("new_col", ""), ""))
                    for c in best[:4])
            else:
                rec = best[0]["rec"]
                item["rec"] = rec
                newname = cb.build_new_name(template, rec, cols, stem)
                if not os.path.splitext(newname)[1]:
                    newname += os.path.splitext(row["name"])[1]
                item["new"] = newname
                if not newname:
                    item["status"] = "模板未生成名称"
                elif newname == row["name"]:
                    item["status"] = "无需修改"
                else:
                    ok, msg = cb.check_name(newname)
                    note = ""
                    if not ok:
                        fixed = re.sub(r'[<>:"/\\|?*]', "-", newname).strip().rstrip(".")
                        ok2, _ = cb.check_name(fixed)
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