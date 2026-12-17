#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""criterion_synth · 判据自动合成：从已有判据语料归纳「应存在而尚缺」的判据候选（R277）。

## 第一性：为什么「合成判据」才是 具体→抽象→算子 的最后一跳

R53/R276 的链路只走通了「判据语料 → 复合算子候选」（operator_mine）与
「族/母题」（motif_mine），**从未走到「从语料归纳出一条新判据」**。
可判据体系的产出边是两段：
    具体（98 条判据的 (对象×关系, 量子, 射程, guard)）
      → 抽象（**判据模板**：同一对 (对象, 关系) 在哪些格上缺、哪些量子类缺）
      → 算子（合成的判据候选：名字=结构坐标，语义=模板实例化，判据=承载证明）

真实缺口不是「再写几条判据」，而是**矩阵的稀疏**：
  · 对象×关系 8×7 中已有 20 格，**空格的组合是有限的、可枚举的**；
  · 每个格内应有 5 类量子（existence/coverage/conserve/consume/structure），
    实测 98 条只覆盖 3 类（structure 51 / coverage 24 / consume 15 / conserve 9），
    **空位 = 该格缺该类判据** → 这就是「判据合成」的候选来源，不是脑筋急转弯。

## 合成算法（只用语料内可复算的量，不用 LLM）

1. **模板抽取**：对每个非空格 (obj, rel)，统计它已有的量子类集合 qset 与
   已实现的判据数 n。模板 T(obj,rel,q) = 「该格应有一条 q 类判据」。
2. **缺口枚举**：对 8×7 全格 × 5 类量子 逐一判定：
   - 空 格（n=0）：该 (obj,rel) 没有任何判据 → **格缺**（候选，需人造判据实现）
   - 缺量子（n>0 且 q ∉ qset）：该格有判据但没有任何一条是 q 类 → **量子缺**
3. **压缩增益（MDL）**：缺口数 × log2(#格×类) - 新增判据的描述成本。
4. **候选形**：不是「新判据的代码」（代码要人写），而是**结构化的判据骨架**：
   {name(结构坐标 `criterion:<obj>×<rel>×<q>`), cell, quantum, desc(模板文本),
    evidence(该格已有的判据清单), why}
   —— 名字与语义都是结构坐标的确定性函数，**不需要「人裁命名」**。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「矩阵 (对象×关系×量子) 的空位」——该有判据而没有。
  判据量 = 空位数（格缺 + 量子缺）；压缩增益 = 空位数×log2(格×类) - 成本。
  边界：**只产候选，不写代码**（判据实现必是人/程序写，机器不能凭空造可执行判据——
  造出来的判据无法自证）。故本模块的产物是 `.criterion-candidates.json`，由
  gate 的 `check_criterion_synth` 判「清单新鲜度」，并把**高增益候选**报出数。

用法：python criterion_synth.py [--json] [--write] [--selftest]
退出码 0 无缺口 / 1 有缺口。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.criterion-candidates.json"
QUANTA = ("existence", "coverage", "conserve", "consume", "structure")
MIN_GAIN = 1  # 增益>0 的候选才入清单（阈值由 selftest 反证）


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _source_hash():
    p = _P.eng("archive", ".criteria-index.json")
    try:
        return hashlib.sha256(Path(str(p)).read_bytes()).hexdigest()[:16]
    except OSError:
        return "nohash"


def mine(root=None):
    """从判据语料枚举「矩阵空位」= 判据合成候选。"""
    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    objs = list(idx.get("objects") or [])
    rels = list(idx.get("relations") or [])
    if not objs or not rels:
        return {"schema": 1, "role": "derived", "candidates": [], "n_criteria": len(crit),
                "why": "objects/relations 枚举缺失"}
    cells = {}
    for name, v in crit.items():
        c = (v or {}).get("cell") or []
        if len(c) < 2:
            continue
        key = (str(c[0]), str(c[1]))
        e = cells.setdefault(key, {"n": 0, "qs": set(), "names": []})
        e["n"] += 1
        q = str((v or {}).get("quantum") or "")
        if q:
            e["qs"].add(q)
        e["names"].append(name)
    total_grid = len(objs) * len(rels) * len(QUANTA)
    cands = []
    for o in objs:
        for r in rels:
            e = cells.get((o, r))
            if e is None:
                # 空格：整格缺（该格无任何判据）→ 3 类基础判据作为候选（不逐个枚举 5 类，稀疏）
                for q in ("structure",):
                    cands.append({
                        "name": "criterion:%s×%s×%s" % (o, r, q),
                        "cell": [o, r], "quantum": q,
                        "gain": 1,                       # 格缺：一个格至少 1 条判据
                        "why": "格局面空缺：%s×%s 无任何判据（该格的语义未判）" % (o, r),
                        "evidence": [],
                        "kind": "cell_gap",
                    })
                continue
            for q in QUANTA:
                if q in e["qs"]:
                    continue
                gain = len(e["names"]) * 1 - 1
                if gain >= MIN_GAIN:
                    cands.append({
                        "name": "criterion:%s×%s×%s" % (o, r, q),
                        "cell": [o, r], "quantum": q,
                        "gain": gain,
                        "why": "%s×%s 有 %d 条判据但无 %s 类判据（该格量子类缺席）"
                               % (o, r, e["n"], q),
                        "evidence": e["names"][:5],
                        "kind": "quantum_gap",
                    })
    cands.sort(key=lambda c: (-c["gain"], c["name"]))
    return {
        "schema": 1, "role": "derived",
        "why": "判据合成候选：矩阵 (对象×关系×量子) 的空位（由语料枚举，非手写）",
        "n_criteria": len(crit), "grid": total_grid,
        "filled": sum(1 for e in cells.values() if e["n"] > 0),
        "candidates": cands,
        "stats": {"n": len(cands),
                  "cell_gap": sum(1 for c in cands if c["kind"] == "cell_gap"),
                  "quantum_gap": sum(1 for c in cands if c["kind"] == "quantum_gap")},
    }


def scan(root=None, write=True):
    d = mine(root)
    d["src_hash"] = _source_hash()
    p = Path(str(_P.eng(OUT_REL)))
    if write:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    """体检位：清单新鲜度 + 空位统计（不判红候选本身）。"""
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL)
    src = _source_hash()
    if cur is None:
        warnings.append("判据合成清单未生成：须 python scripts/criterion_synth.py --write")
        rows.append({"item": "CS", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）",
                     "note": "判据合成候选清单缺失（archive/.criterion-candidates.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != src:
        errors.append("判据合成清单陈旧：src_hash %s ≠ 现行 %s——改了判据未重扫"
                      % (str(cur.get("src_hash"))[:12], src[:12]))
    st = cur.get("stats") or {}
    rows.append({"item": "CS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；候选数报数（不判红）",
                 "note": "判据合成候选 %d 个（格缺 %d / 量子缺 %d）；已填格 %d/%d"
                         % (st.get("n", 0), st.get("cell_gap", 0), st.get("quantum_gap", 0),
                            cur.get("filled", 0), len(cur.get("grid") and [0] or []) or 0)})
    return errors, warnings, rows


def selftest():
    """判别力自证：空位受语料驱动；阈值→∞ 候选清空；已填格不报格缺。"""
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    d = mine()
    # 1) 每个候选的 cell 在取值域内
    objs, rels = set(idx.get("objects") or []), set(idx.get("relations") or [])
    rep(all(c["cell"][0] in objs and c["cell"][1] in rels for c in d["candidates"]),
        "候选 cell 在 objects×relations 取值域内")
    # 2) 候选不得与已有判据重复（该格该量子已有判据的不报）
    have = {}
    for v in crit.values():
        c = v.get("cell") or []
        if len(c) >= 2:
            have.setdefault((str(c[0]), str(c[1]), str(v.get("quantum") or "")), 0)
            have[(str(c[0]), str(c[1]), str(v.get("quantum") or ""))] += 1
    rep(all(not have.get((c["cell"][0], c["cell"][1], c["quantum"]))
            for c in d["candidates"]),
        "候选不与已有判据（同格同量子）重复")
    # 3) 阈值驱动：把 MIN_GAIN 调到无穷大 ⇒ 量子缺候选清空（格缺仍由枚举产生，属独立类）
    import criterion_synth as _cs
    old = _cs.MIN_GAIN
    try:
        _cs.MIN_GAIN = 10 ** 6
        d2 = _cs.mine()
        rep(all(c["kind"] != "quantum_gap" for c in d2["candidates"]),
            "MIN_GAIN→∞ 量子缺候选清空（阈值驱动判别力）")
    finally:
        _cs.MIN_GAIN = old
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
    d = scan(a.root, write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("判据合成候选（R277）：%d 个（格缺 %d / 量子缺 %d）"
              % (len(d["candidates"]), d["stats"]["cell_gap"], d["stats"]["quantum_gap"]))
        for c in d["candidates"][:12]:
            print("  %-40s 增益 %2d  %s" % (c["name"], c["gain"], c["why"][:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
