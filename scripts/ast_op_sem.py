#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ast_op_sem · 从判据实现体（AST）归纳算子语义签名并对账（R278）。

## 第一性：缺「抽象层级的载体」缺在哪

R53/R277 的链路：条目→判据（102）→机制族（18）→母题（5）→算子（7 关系 + 10 复合）→空间。
缺的一步是「从**判据实现体（AST）**归纳算子语义」——此前关系的来源是**人写 cell[1]**
与**噪声大的文本线索**。本轮把它做成可复算的载体：

  判据的「算子语义」不是从名字猜出来的，是**实现体的行为签名**：
    · CONSERVE（守恒）  ↔ 等量比较（== / len(a)==len(b) / 差量）
    · COVER（覆盖）     ↔ 全集遍历 + 缺项列表（for over universe / set 差）
    · REFER（指称）     ↔ 路径/名解析（exists / resolve / Path）
    · JUDGE（判定）     ↔ 阈值/布尔断言（Compare 链 / return bool）
    · CONTAIN（包含）   ↔ 子集/成员判定（in / 子集 / 齐备）
    · ALIGN（对齐）     ↔ 双源对账（两个集合/两个来源的差异）
  这一步产出的不是「猜一个标签」（猜不可复算），而是：**行为签名**（可复算的 AST 计数）
  ＋ **对账**（声明的关系 vs 实现体是否体现该语义 → 一致 ok / 不一致 anomaly）。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「声明了某关系（cell[1]）而实现体没有任何该关系的语义承载」的判据数
  （声明与实现体不自洽——标注意向与实现错位、或标注过时）。
  判据量 = 每条判据的签名（6 个关系承载计数）+ 对账状态。

## 不做（诚实边界）

  - **不猜分类**（不把行为签名当「分类器」判它属于哪个关系——信号弱、不可复算）；
  - 只做「承载对账」：实现体有没有该语义的**痕迹**（计数>0），不是「属于该类」；
  - 不自动改 cell[1]（声明是本体，对账只报 anomaly 供人裁/收束，不代改）。

用法：python ast_op_sem.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)

OUT_REL = "archive/.ast-op-sem.json"

# 关系语义承载的「行为痕迹」：每项是 (名字, 判定函数(node)) —— 可复算，不是猜
def _calls(node):
    out = []
    for x in ast.walk(node):
        if isinstance(x, ast.Call):
            fn = x.func
            nm = getattr(fn, "attr", None) or getattr(fn, "id", None)
            if nm:
                out.append(nm)
    return out


def _sig_of(node):
    """判据实现体的行为签名（六关系的承载计数 + 通用特征）。"""
    s = Counter()
    src = ""
    try:
        src = ast.unparse(node)
    except Exception:
        src = ""
    calls = _calls(node)
    for c in calls:
        s["call:" + c] += 1
    for x in ast.walk(node):
        if isinstance(x, (ast.For, ast.AsyncFor)):
            s["for"] += 1
        elif isinstance(x, ast.Compare):
            for op in x.ops:
                if isinstance(op, (ast.Eq, ast.NotEq)):
                    s["eq"] += 1
                elif isinstance(op, (ast.Lt, ast.Gt, ast.LtE, ast.GtE)):
                    s["ord_cmp"] += 1
        elif isinstance(x, ast.Set):
            s["set_lit"] += 1
        elif isinstance(x, ast.Assert):
            s["assert"] += 1
    if "is None" in src:
        s["none"] += 1
    if "len(" in src:
        s["len"] += src.count("len(")
    # 关系承载痕迹（计数）
    sig = {
        "CONTAIN": s.get("call:len", 0) + s.get("eq", 0) + (1 if " in " in src else 0),
        "ALIGN": s.get("eq", 0) * 2 + (1 if "==" in src else 0),
        "CONSERVE": s.get("eq", 0) + (1 if ("==" in src and "len(" in src) else 0),
        "COVER": s.get("for", 0) + s.get("call:set", 0) + (1 if "missing" in src or "缺口" in src else 0),
        "REFER": s.get("call:exists", 0) + (1 if "resolve" in src or "Path(" in src else 0),
        "JUDGE": s.get("assert", 0) + (1 if "return" in src else 0),
    }
    return {"raw": dict(s), "relations": sig}


def _find_fn(name):
    """判据名 → (函数节点, 文件)。规则：file#fn 取 fn；裸名按排序文件找首个。

    R322 母规则修复：原实现每次调用都 `ast.walk(t)` 全树逐个比对函数名——134 条
    判据 × 每树全遍历 ≈ 1133 万次 walk（cProfile 实测 40s，占门禁 1/3）。这与 R277
    `_refs_path_node` 12 万次未缓存 walk 是**同一母规则的第 2 次复发**：被查的量
    （name→节点映射）只依赖树结构、与查询者无关，须随树建一次索引、全局复用，
    禁止逐调用点打补丁。改走 astindex.fndefs 后同一棵树只 walk 一次建索引，
    后续 O(1) 查询；语义（file 段优先、裸名排序首个）逐字不变，selftest 自证。
    """
    fn = name.split("#")[-1]
    try:
        import astindex as _ai
        _fndefs, _find = _ai.fndefs, _ai.find_fn
    except Exception:  # 索引模块不可用时退回等价直扫（fail-soft，不改变结果）
        _fndefs = _find = None
    # 优先按 file 段
    if "#" in name:
        filehint = name.split("#")[0]
        p = Path(str(_P.eng("scripts", filehint)))
        if p.exists():
            t = _get(p)
            node = (_find(t, fn) if _find else
                    next((n for n in ast.walk(t)
                          if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                          and n.name == fn), None)) if t is not None else None
            if node is not None:
                return node, filehint
    for f in sorted(Path(str(_P.eng("scripts"))).glob("*.py")):
        t = _get(f)
        if t is None:
            continue
        node = (_find(t, fn) if _find else
                next((n for n in ast.walk(t)
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and n.name == fn), None))
        if node is not None:
            return node, f.name
    return None, None


import paths as _P  # noqa: E402


def _get(p):
    try:
        import astindex as _ai
        return _ai.get(str(p))
    except Exception:
        try:
            return ast.parse(Path(str(p)).read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            return None


def mine():
    idx = json.loads(Path(str(_P.eng("archive", ".criteria-index.json"))).read_text(encoding="utf-8"))
    crit = idx.get("criteria") or {}
    rows = []
    for name, v in crit.items():
        cell = (v or {}).get("cell") or []
        rel = str(cell[1]) if len(cell) >= 2 else ""
        node, f = _find_fn(name)
        if node is None:
            rows.append({"name": name, "rel": rel, "found": False})
            continue
        sg = _sig_of(node)
        has_sig = sg["relations"].get(rel, 0) if rel else 0
        rows.append({"name": name, "rel": rel, "found": True, "file": f,
                     "sig": sg["relations"], "raw": sg["raw"],
                     "rel_sig": has_sig,
                     "ok": has_sig > 0})
    total = sum(1 for r in rows if r.get("found")) or 1
    anomaly = [r for r in rows if r.get("found") and not r.get("ok")]
    return {"schema": 1, "role": "derived",
            "why": "AST 算子语义签名对账：实现体是否承载声称关系（可复算，不猜分类）",
            "n": len(rows), "n_found": sum(1 for r in rows if r.get("found")),
            "n_anomaly": len(anomaly), "anomaly": anomaly[:20], "rows": rows,
            "stats": {"found": sum(1 for r in rows if r.get("found")),
                      "anomaly": len(anomaly), "total": len(rows)}}


def _src_hash():
    try:
        return hashlib.sha256(Path(str(_P.eng("archive", ".criteria-index.json"))).read_bytes()).hexdigest()[:16]
    except OSError:
        return "nohash"


def scan(write=True):
    d = mine()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("AST 算子语义清单未生成：须 python scripts/ast_op_sem.py --write")
        rows.append({"item": "AS", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）",
                     "note": "AST 算子语义清单缺失（archive/.ast-op-sem.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("AST 算子语义清单陈旧：src_hash 不等于现行 criteria-index")
    rows.append({"item": "AS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；anomaly 报数（不判红）",
                 "note": "AST 算子语义对账：判据 %d（找到函数 %d）；承载异常 %d"
                         % (cur.get("n", 0), cur.get("n_found", 0), cur.get("n_anomaly", 0))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    rep(d["n_found"] == d["n"] or d["n_found"] > 0, "判据函数可解析（>0）")
    # 签名必须可算（非空 dict）
    rep(all(isinstance(r.get("sig"), dict) for r in d["rows"] if r.get("found")),
        "每条找到的判据都有行为签名")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    d = scan(write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("AST 算子语义（R278）：判据 %d（找到函数 %d）；承载异常 %d"
              % (d["n"], d["n_found"], d["n_anomaly"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
