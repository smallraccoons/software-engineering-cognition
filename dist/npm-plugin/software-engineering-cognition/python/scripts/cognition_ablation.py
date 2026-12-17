#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognition_ablation · 认知消融：逐维度开关，量「哪个认知组件在干活」（R277）。

## 第一性：为什么必须做消融

一个判据系统最容易犯的错是**「全绿」掩盖「某维度根本不工作」**——
gate PASS 只说明「没人报错」，不说明「每个维度都在产生判定的分辨力」。
「认知消融」= 把每个维度（判据/机制族/算子/工具层/可复算约束）单独关掉，
量**关掉后系统少判出了什么**；少得多的维度 = 冗余/装饰，多 = 承重墙。
不做消融的经验：R53/R275 查出的「ORDER 声明但 0 承载」「双源漂移」
都是靠手工对账才看见的；消融把这个变成**自动可复算**的体检。

## 消融维度（每个维度可独立开关，结果可复算）

  A. **判据维度**（criteria）：判据 cell 的**关系算子**分布——去掉某关系 r 的判据
     后，覆盖率/格数掉多少（r 的承载权重）。
  B. **对象维度**（objects）：去掉某对象 o 后掉多少（格数/判据数）。
  C. **量子维度**（quanta）：去掉某 quantum 类后掉多少。
  D. **机制族维度**（families）：每个机制族 members 中判据数——去掉后
     该族是否有成员（0 成员族 = 空族）。
  E. **算子维度**（operators）：每个关系算子是否有判据承载（dormant）。
  F. **来源维度**（provenance）：每条判据 born_from 是否可追溯（缺 = 来源断链）。

**消融的字典编码（没有 ML，纯语料）**：
  每个维度 = 一个「词典」D（cell 值/量子/关系/族名/算子名）；
  消融 r 后系统失去的「判别」= 该维度值上的判据覆盖数（drop）。
  这不是训练，是**直接统计**：消融后的 loss = Σ 被消融维度上失掉的判据数。
  这就是「用消融量维度权重」的符号版（ml 消融是重新训练；符号消融是重新计数）。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「冗余/空转的维度」：
    · 空族（机制族 0 成员）→ 机制族维度下无判据承载；
    · dormant（声明了无承载）→ 算子维度空转；
    · 空 quantum 类（某类判据 0 条）→ 量子维度空转。
  判据量 = 消融后掉落的判据数 / 各维度计数比。

用法：python cognition_ablation.py [--json] [--write] [--selftest]
输出 archive/.cognition-ablation.json（可复算，hash 封存）。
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

OUT_REL = "archive/.cognition-ablation.json"


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def mine(root=None):
    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    mm = _load("archive/.mechanism-map.json") or {}
    families = mm.get("entries") or []
    n = len(crit) or 1

    def _cnt(fn):
        out = {}
        for name, v in crit.items():
            k = fn(v)
            if k is None:
                continue
            out[k] = out.get(k, 0) + 1
        return out

    by_rel = _cnt(lambda v: ((v or {}).get("cell") or [None, None])[1] if len((v or {}).get("cell") or []) >= 2 else None)
    by_obj = _cnt(lambda v: ((v or {}).get("cell") or [None, None])[0] if len((v or {}).get("cell") or []) >= 2 else None)
    by_q = _cnt(lambda v: (v or {}).get("quantum"))

    # dimension A: drop(rel) = n - (n - by_rel[r]) = by_rel[r]（去掉 r 失掉的判据）
    dims = {
        "criteria": {"kind": "count", "n": n, "note": "判据总数（消融基底）"},
        "relation": {"drop": {k: v for k, v in sorted(by_rel.items(), key=lambda kv: -kv[1])},
                     "share": {k: round(v / n, 3) for k, v in by_rel.items()}},
        "object": {"drop": {k: v for k, v in sorted(by_obj.items(), key=lambda kv: -kv[1])},
                   "share": {k: round(v / n, 3) for k, v in by_obj.items()}},
        "quantum": {"drop": {k: v for k, v in sorted(by_q.items(), key=lambda kv: -kv[1])},
                    "share": {k: round(v / n, 3) for k, v in by_q.items()}},
    }

    # dimension D: 机制族消融——每个族 members 的判据数（去掉该族失掉多少判据）
    fam_drop = {}
    empty_fams = []
    for e in families:
        mem = e.get("members") or []
        fam_drop[e.get("id")] = len(mem)
        if not mem:
            empty_fams.append(e.get("id"))
    dims["family"] = {"drop": fam_drop, "empty": empty_fams,
                      "n_families": len(families),
                      "n_empty": len(empty_fams)}

    # dimension E: 算子维度——每个关系算子是否有判据承载
    ops = (idx.get("operators") or {})
    dormant = [r for r in (ops.get("relation") or {}) if not by_rel.get(r)]
    dims["operator"] = {"dormant": dormant, "n_relations": len(ops.get("relation") or {})}

    # dimension F: 来源维度——born_from 缺失
    no_born = [k for k, v in crit.items() if not (v or {}).get("born_from")]
    dims["provenance"] = {"n_no_born": len(no_born),
                          "sample": no_born[:5],
                          "coverage": round(1 - len(no_born) / n, 3)}

    # 空转维度（有声明无承载）总表
    idle = []
    if empty_fams:
        idle.append({"dim": "family", "name": ",".join(empty_fams), "why": "空族（0 成员）"})
    for r in dormant:
        idle.append({"dim": "operator", "name": r, "why": "dormant（声明无承载）"})
    for q in ("existence", "coverage", "conserve", "consume", "structure"):
        if not by_q.get(q):
            idle.append({"dim": "quantum", "name": q, "why": "量子类空转（0 判据）"})
    return {"schema": 1, "role": "derived",
            "why": "认知消融：逐维度开关量承重（可复算，非训练）",
            "n_criteria": n, "dimensions": dims,
            "idle": idle, "n_idle": len(idle),
            "top_relation": sorted(by_rel.items(), key=lambda kv: -kv[1])[:5],
            "top_object": sorted(by_obj.items(), key=lambda kv: -kv[1])[:5]}


def _source_hash():
    p = _P.eng("archive", ".criteria-index.json")
    try:
        return hashlib.sha256(Path(str(p)).read_bytes()).hexdigest()[:16]
    except OSError:
        return "nohash"


def scan(write=True):
    d = mine()
    d["src_hash"] = _source_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    """体检位：消融清单新鲜度 + 空转维度数（不判红空转，只报数）。"""
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL)
    src = _source_hash()
    if cur is None:
        warnings.append("认知消融清单未生成：须 python scripts/cognition_ablation.py --write")
        rows.append({"item": "ABL", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）",
                     "note": "认知消融清单缺失（archive/.cognition-ablation.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != src:
        errors.append("认知消融清单陈旧：src_hash %s ≠ 现行 %s" % (str(cur.get("src_hash"))[:12], src[:12]))
    rows.append({"item": "ABL", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）",
                 "note": "认知消融：判据 %d；空转维度 %d（%s）"
                         % (cur.get("n_criteria", 0), cur.get("n_idle", 0),
                            "、".join(i["name"] for i in (cur.get("idle") or [])[:4]))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    n = d["n_criteria"]
    # 1) relation drop 之和 ≤ n（每个判据只算一个 cell[1]）
    s = sum(d["dimensions"]["relation"]["drop"].values())
    rep(s <= n and s > 0, "relation 消融 drop 守恒（≤判据数）")
    # 2) 空转维度判定：idle 里的算子确 0 承载
    for i in d["idle"]:
        if i["dim"] == "operator":
            rep(i["name"] not in d["dimensions"]["relation"]["drop"],
                "dormant 算子 %s 确实 0 承载" % i["name"])
    # 3) 来源覆盖 + born_from 缺失数一致
    prov = d["dimensions"]["provenance"]
    rep(prov["coverage"] == round(1 - prov["n_no_born"] / n, 3),
        "provenance 覆盖率与计数一致")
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
        print("认知消融（R277）：判据 %d；空转维度 %d" % (d["n_criteria"], d["n_idle"]))
        for i in d["idle"][:10]:
            print("  [%s] %s — %s" % (i["dim"], i["name"], i["why"]))
        print("  承重 top 关系:", d["top_relation"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
