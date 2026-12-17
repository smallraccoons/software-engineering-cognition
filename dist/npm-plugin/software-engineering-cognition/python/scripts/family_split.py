#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""family_split · 家族上限的「出口」：超限时给可复算的分流候选（R285）。

## 第一性：上限有机制≠超限有出口

`check_family_cap`（MM-01）是硬判据：单族成员 > FAMILY_CAP(12) → EXIT=1 判红。
但**判红之后「成员该去哪」没有可复算的判定**——本轮实测：MM-09 涨到 13 条被判红，
I（模型）手动把 3 条挪到别的族才消红。**挪得对不对？没人验。**
这正是用户说的「认知黑洞」：超限 → 报红 → 人挪 → 无人核。

第一性：上限是**刹车**，不是**出口**。出口需要一个可复算的「分流候选」：
  · 族内**少数 cell 成员**（与族 cell 不一致、占比<30%）→ 最可能「误入」的 → 移出候选
  · 成员移出后**去哪**：按该成员 cell 找「该格多数族」→ 归族建议（可复算：cell 匹配）
  · 或者该族**本来就该超 12**（横跨多个 cells）→ 拆分建议（按 cell 分子族）
出口是候选（人保留最终否决——同 veto/auto 收束）；**判红后若无可复算出口=观测到黑洞**。

## 判据（可失败）

  · 每个超限族必须有 ≥1 分流候选（少数 cell 成员或拆分建议）——否则超限=无出口（报 WARN）
  · 候选带 evidence（成员名 + cell + 占比）
  · 不自动改 members（人裁，保留否决）

用法：python family_split.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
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
FAMILY_CAP = 12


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
    out = {"schema": 1, "role": "derived",
           "why": "家族上限出口：超限族的可复算分流候选（少数 cell 成员→移出；按 cell 找主导族→归族）",
           "cap": FAMILY_CAP, "families": [], "overflow": []}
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
               "over_cap": n > FAMILY_CAP,
               "cells": [list(c) for c in cnt],
               "minority_candidates": minority,
               "split_suggested": split}
        out["families"].append(fam)
        if n > FAMILY_CAP:
            out["overflow"].append(e.get("family"))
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
    # 超限族必须可复算出口（有少数 cell 候选或拆分建议），否则=超限黑洞
    for f in cur.get("families") or []:
        if f.get("over_cap"):
            has_exit = bool(f.get("minority_candidates")) or f.get("split_suggested")
            if not has_exit:
                warnings.append("家族超限无出口：%s（%d 条 > %d）且无可复算分流候选——认知黑洞"
                                % (f.get("family"), f.get("n", 0), cur.get("cap", 12)))
    n_ov = len(cur.get("overflow") or [])
    n_mc = sum(len(f.get("minority_candidates") or []) for f in (cur.get("families") or []))
    rows.append({"item": "FS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；超限无出口报数",
                 "note": "家族分流：超限族 %d；分流候选（少数 cell）%d；各族 minority 见 .family-split.json"
                         % (n_ov, n_mc)})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = build()
    rep(all("member" in m and "cell" in m for f in d["families"]
            for m in (f.get("minority_candidates") or [])),
        "分流候选带 member+cell（可复算）")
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
        print("家族分流：超限族 %s；分流候选 %d"
              % (d["overflow"], sum(len(f["minority_candidates"]) for f in d["families"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
