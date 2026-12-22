#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""family_split · 族内语义一致性复核候选（R285 出口；R356 彻底去数值上限）。

## 第一性：族 Belonging 的物理量是「共享机理」，不是成员数

R285 把「超限后的出口」做成可复算候选（少数 cell 成员 / 按格拆分建议）。
R330/UA-01 只把判红降成 WARN，却保留了 FAMILY_CAP=12 与 overflow；作者侧仍按
「MM-13 已满」把新判据推入 MM-19，MM-19 又涨到 13——限制换了一个族复发。
R356 因此把数值上限从**两个产生层**同时撤掉：本文件与 cognition_gate.check_family_cap。
族规模**不设上限、不报超限、不进 overflow**；大小只作分布观测。

可机检的语义信号（与数量无关）仍保留：
  · 族内**少数 cell 成员**（与族声明 cell 不一致、占比<30%）→ 归属复核候选（不是判决）
  · 成员跨多个 cell 且最大 cell 占比<50% → 拆分复核建议
  · 候选带 evidence（成员名 + cell + 占比）；不自动改 members（人保留最终否决）

## 判据（可失败）

  · 清单陈旧（src_hash 不等于现行索引）→ ERROR
  · 输出 schema 2：无 cap / overflow / over_cap 字段（去上限后不得换名复活）
  · 语义复核候选不按计数触发；候选存在只报数，不判红、不告警

用法：python family_split.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.family-split.json"
IDX = "archive/.criteria-index.json"
MM = "archive/.mechanism-map.json"
# R356：FAMILY_CAP 已撤除。族规模不是缺陷量；不得以任何数值上界参与归属/告警。
SCHEMA = 2  # R356：无 cap/overflow/over_cap 的输出契约


_RETIRED_CAP_RE = re.compile(r"超上限|超限族|家族上限（观测|条成员\s*>\s*上限|上限\s*12")
_CAP_NAME = re.compile(r"(family|fam).*(cap|limit|max)|(cap|limit|max).*(family|fam)", re.I)
_FAMILY_WORDS = re.compile(r"family|fam|member|成员|族", re.I)


def _cap_reentry_in_source(src):
    """扫描活跃**代码**是否重新引入族成员数阈值（注释/文档字符串/自证不误报）。

    R356 只删掉了两个已知产生层的阈值；R414 又发现影子解释器
    `criteria_interp.py` 私藏 `v > 12` 并打印「超上限(>12)」。故去上限必须
    还有反复活面：对全部活跃脚本做 AST 扫描，而非修完某一条再等下一条复发。
    """
    findings = []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return findings
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                docstrings.add(id(body[0].value))
    # 检测器自己的正则常量不是「对外输出」；不把防御规则误判为违规。
    pattern_strings = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and (t.id.endswith("_RE") or t.id.endswith("_PATTERN"))
                for t in node.targets):
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    pattern_strings.add(id(sub))

    def walk(node, funcs):
        # 自证里的 ≥13 是负例断言，不是活跃政策；整段不参与反复活扫描。
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("selftest"):
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs = funcs + [node]
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings and id(node) not in pattern_strings
                and _RETIRED_CAP_RE.search(node.value)):
            findings.append((node.lineno, "runtime string resurrects retired cap: %s"
                             % node.value[:80]))
        if isinstance(node, ast.Assign):
            for target in node.targets:
                name = target.id if isinstance(target, ast.Name) else ""
                if _CAP_NAME.search(name) and isinstance(node.value, ast.Constant) \
                        and isinstance(node.value.value, (int, float)):
                    findings.append((node.lineno, "numeric family cap assignment %s=%s"
                                     % (name, node.value.value)))
        if isinstance(node, ast.Compare):
            nums = [c.value for c in ([node.left] + list(node.comparators))
                    if isinstance(c, ast.Constant) and isinstance(c.value, (int, float))]
            if any(n in (12, 13) for n in nums):
                scope_src = ast.get_source_segment(src, funcs[-1] if funcs else tree) or src
                if _FAMILY_WORDS.search(scope_src):
                    findings.append((node.lineno, "numeric family-size comparison: %s"
                                     % (ast.get_source_segment(src, node) or "")))
        for child in ast.iter_child_nodes(node):
            walk(child, funcs)

    walk(tree, [])
    return findings


def scan_active_cap_reentry():
    """全活跃引擎脚本反复活：任一脚本重引 >12 族阈值即返回 ERROR 文本。"""
    out = []
    base = Path(__file__).resolve().parent
    for path in sorted(base.glob("*.py")):
        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, why in _cap_reentry_in_source(src):
            out.append("R356 撤除的族人数上限在活跃代码中复活：scripts/%s:%d %s"
                       % (path.name, lineno, why[:180]))
    return out


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except Exception:
        return {}


def build():
    idx = (_load(IDX).get("criteria") or {})
    mm = (_load(MM).get("entries") or [])
    # cell → 主导族（该格的多数族）——归族建议的可复算依据
    cell_fam = defaultdict(Counter)
    for e in mm:
        for m in (e.get("members") or []):
            c = tuple(idx.get(m, {}).get("cell") or [])
            if len(c) == 2:
                cell_fam[c][e.get("family")] += 1
    out = {"schema": SCHEMA, "role": "derived",
           "why": "族内语义一致性复核候选：少数 cell 成员/跨格拆分建议；"
                  "无成员数上限（R356），不自动改 members",
           "families": [], "review_candidates": []}
    for e in mm:
        mem = e.get("members") or []
        n = len(mem)
        if n == 0:
            continue
        cells = [tuple(idx.get(m, {}).get("cell") or []) for m in mem]
        cnt = Counter(cells)
        decl = tuple(e.get("cell") or [])
        # 少数 cell 成员（与族 cell 不一致、且该 cell 占比<30%）→ 移出候选
        minority = []
        for m, c in zip(mem, cells):
            if len(c) != 2:
                continue
            if decl and c != decl and cnt[c] / max(1, n) < 0.30:
                tgt = cell_fam.get(c)
                tgt_fam = tgt.most_common(1)[0][0] if tgt else None
                minority.append({"member": m, "cell": list(c),
                                 "suggest_family": tgt_fam,
                                 "why": "cell 与族 cell %s 不一致且占比<30%%" % (list(decl),)})
        # 拆分建议：该族成员跨多个 cell 且最大 cell 占比<50%
        top_cell, top_n = (cnt.most_common(1)[0] if cnt else ((), 0))
        split = (len(cnt) > 1 and top_n / max(1, n) < 0.50)
        fam = {"id": e.get("id"), "family": e.get("family"), "n": n,
               "cells": [list(c) for c in cnt],
               "minority_candidates": minority,
               "split_suggested": split}
        out["families"].append(fam)
        # 语义复核候选与数量无关：小族也可能混格，大族也可能全部同机理。
        if minority or split:
            out["review_candidates"].append({
                "id": e.get("id"), "family": e.get("family"), "n": n,
                "minority": len(minority), "split_suggested": split})
    return out


def _src_hash():
    h = hashlib.sha256()
    for f in (IDX, MM):
        try:
            h.update(Path(str(_P.eng(f))).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def scan(write=True):
    d = build()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        errors.extend(scan_active_cap_reentry())
    except Exception as exc:  # noqa: BLE001
        errors.append("族人数上限反复活扫描不可执行：%s" % str(exc)[:100])
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("家族分流清单未生成：须 python scripts/family_split.py --write")
        rows.append({"item": "FS", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "家族分流清单缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("家族分流清单陈旧：src_hash 不等于现行索引")
    # R356：不再有「超限族」。只对结构性语义信号（混格/拆分）报数，不按成员数告警。
    fams = cur.get("families") or []
    n_mc = sum(len(f.get("minority_candidates") or []) for f in fams)
    n_rc = sum(1 for f in fams if f.get("minority_candidates") or f.get("split_suggested"))
    rows.append({"item": "FS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧/自证失败/族人数阈值反复活）；语义复核候选只报数，无成员数上限",
                 "note": "族语义复核：族 %d｜有候选族 %d｜少数 cell 候选 %d｜无上限（不按计数判红/告警）｜反复活扫描 0 违例"
                         % (len(fams), n_rc, n_mc) if not errors else
                         "族语义复核：族 %d｜有候选族 %d｜少数 cell 候选 %d｜反复活扫描发现问题"
                         % (len(fams), n_rc, n_mc)})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = build()
    rep(d.get("schema") == SCHEMA
        and "cap" not in d and "overflow" not in d
        and all("over_cap" not in f for f in d["families"]),
        "输出契约无 cap/overflow/over_cap（数值上限不得换名复活）")
    rep(all("member" in m and "cell" in m for f in d["families"]
            for m in (f.get("minority_candidates") or [])),
        "语义复核候选带 member+cell（可复算）")
    # 负例：≥13 成员族不得产生任何按计数的超限判定/告警。
    big = [f for f in d["families"] if f.get("n", 0) >= 13]
    rep(all("over_cap" not in f and "limit" not in f and "overflow" not in f
            for f in big),
        "≥13 成员族仍无超限标记（%d 个实测大族）" % len(big))
    e, w, _rows = check()
    rep(not any("超限" in str(x) for x in (e + w)),
        "check() 不再产出超限类错误/告警")
    bad_src = ("FAMILY_CAP = 12\n"
               "def main(family_sizes):\n"
               "    over = {k: v for k, v in family_sizes.items() if v > 12}\n"
               "    print('超上限(>12)')\n")
    good_src = ("def main(cell_sizes):\n"
                "    return sorted(cell_sizes.items())\n")
    rep(bool(_cap_reentry_in_source(bad_src)),
        "R414 反复活负例：私有 12 阈值/超上限输出被 AST 扫描抓出")
    rep(not _cap_reentry_in_source(good_src),
        "R414 反复活正例：无阈值的分布读取不误报")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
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
        print("族语义复核：族 %d｜有候选族 %d｜少数 cell 候选 %d｜无成员数上限"
              % (len(d["families"]), len(d.get("review_candidates") or []),
                 sum(len(f["minority_candidates"]) for f in d["families"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
