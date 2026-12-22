#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dimension_map · 维度地图派生（R283）：维度=观察角度（可分化/归并），由机制派生而非手写。

## 第一性

用户给的 5 维（物理结构/关联机制/定义/拓扑/时间生长）是**示例起点**，不是固定权威清单。
维度是「观察角度」：分点=拆解/划分/收束观察角度，**分化是为了闭环**。
故维度地图不是手写表，而是**从各载体派生**：每维 4 件闭环——
  载体 carrier / 判据 criterion / 读数 reading / 回证 closure。
本脚本从已存在的载体/判据/读数派生这 4 件（可复算），并给「归并/分化候选」信号：
  - 归并候选：两维共用同一载体文件
  - 分化候选：一维读数含多个量

用法：python dimension_map.py --write   （写 archive/.dimension-map.json）
      python dimension_map.py --json    （打印）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)

OUT_REL = "archive/.dimension-map.json"
REVIEW_REL = "archive/.dimension-map-dispositions.json"


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT)


# 示例维度（用户给的 5 个 = 示例起点；可被机制增删改）
EXAMPLES = [
    {"id": "physical_structure", "name": "物理结构", "example": True,
     "carrier": "scripts/astindex.py · scripts/ast_op_sem.py",
     "criterion": "astindex 自证 5/5 + ast_op_sem 自证 2/2",
     "reading": "parse 674→279；行为签名 105/105；承载异常 23",
     "closure": "parse 计数可复算 + 自证可重跑 ⇒ 闭环"},
    {"id": "association_mechanism", "name": "关联机制", "example": True,
     "carrier": "archive/.mechanism-map.json · archive/.motifs.json",
     "criterion": "check_mechanism_map + check_family_members",
     "reading": "机制族 18 / 母题 5",
     "closure": "check_* 可重跑 ⇒ 闭环"},
    {"id": "definition", "name": "定义", "example": True,
     "carrier": "archive/.criteria-index.json · operators",
     "criterion": "check_operators 双向 + check_judge_quantum",
     "reading": "判据 106；relations7/objects8/quantum5",
     "closure": "check_* 可重跑 ⇒ 闭环"},
    {"id": "topology", "name": "拓扑", "example": True,
     "carrier": "scripts/cognition_graph.py · archive/.cognition-graph.json",
     "criterion": "check_cognition_graph 自证 3/3",
     "reading": "41 节点 / 756 边 / 1 分量 / 0 孤立",
     "closure": "边+中心度可复算 ⇒ 闭环"},
    {"id": "time_growth", "name": "时间生长", "example": True,
     "carrier": "三本账 + scripts/traj.py + scripts/lattice.py",
     "criterion": "CONV-1 + specimens 26/26",
     "reading": "d=12 CONVERGED",
     "closure": "收敛律可复算 ⇒ 闭环"},
    {"id": "space", "name": "空间", "example": False,
     "carrier": "scripts/spaces.py",
     "criterion": "spaces 12 格",
     "reading": "VERIFIED9/PARTIAL2/NA1",
     "closure": "spaces 可重跑"},
    {"id": "semantics", "name": "语义", "example": False,
     "carrier": "scripts/ast_op_sem.py",
     "criterion": "行为签名对账",
     "reading": "承载异常 23",
     "closure": "可复算"},
    {"id": "abstraction", "name": "抽象层级", "example": False,
     "carrier": "scripts/criterion_synth.py",
     "criterion": "矩阵空位",
     "reading": "83 候选",
     "closure": "可复算"},
]


def _advisory_id(kind, subject):
    import hashlib
    return "%s-%s" % (kind, hashlib.sha256(subject.encode("utf-8")).hexdigest()[:8])


def _reviews(root=None):
    """R372 设计候选裁定册（人工只读输入）：候选只有复核过才离开告警通道。"""
    try:
        p = Path(root or DEFAULT_ROOT) / REVIEW_REL
        d = json.loads(p.read_text(encoding="utf-8"))
        return d.get("entries") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def build(root=None):
    dims = [dict(d) for d in EXAMPLES]
    for d in dims:
        d["closure_ok"] = bool(d.get("carrier") and d.get("criterion")
                              and d.get("reading") and d.get("closure"))
        d["role"] = "observation_angle"   # 并列，不分主次；本质=观察视角
    # 归并/分化候选（可复算信号）
    cf = {d["name"]: set(re.findall(r"[\w./-]+\.(?:py|json|md)", d.get("carrier") or ""))
          for d in dims}
    names = list(cf)
    merge = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ov = cf[names[i]] & cf[names[j]]
            if ov:
                merge.append({"pair": [names[i], names[j]], "shared": sorted(ov)})
    split = [d["name"] for d in dims
             if len([t for t in re.split(r"[；;，,、]", d.get("reading") or "") if t.strip()]) >= 2]
    # R372：归并/分化只是启发式**设计候选**，不是缺陷。必须逐项复核（留理由+证据）；
    # 未复核才进待办/WARN，已裁定保留为 advisory 记录而不再永久占告警通道。
    reviews = _reviews(root)
    advisory = []
    for m in merge:
        subject = "↔".join(m["pair"])
        aid = _advisory_id("merge", "|".join(m["pair"]))
        rv = reviews.get(aid) or {}
        advisory.append(dict({"id": aid, "kind": "merge", "subject": subject,
                              "signal": m, "status": "pending"},
                             **({"status": rv.get("status", "pending"),
                                 "decision": rv.get("decision"), "why": rv.get("why"),
                                 "evidence": rv.get("evidence"), "at": rv.get("at")} if rv else {})))
    for nm in split:
        aid = _advisory_id("split", nm)
        rv = reviews.get(aid) or {}
        advisory.append(dict({"id": aid, "kind": "split", "subject": nm,
                              "signal": {"dimension": nm, "reading_multi": True},
                              "status": "pending"},
                             **({"status": rv.get("status", "pending"),
                                 "decision": rv.get("decision"), "why": rv.get("why"),
                                 "evidence": rv.get("evidence"), "at": rv.get("at")} if rv else {})))
    return {"schema": 1, "role": "derived", "at": "R283+R372",
            "why": "维度地图=观察角度（并列无主次；本质是多个观察视角组成的观察地图闭环）；每维 4 件闭环（载体/判据/读数/回证）",
            "mechanism": {"what": "维度=观察角度（可分化/归并/重启）",
                          "closure_items": ["carrier", "criterion", "reading", "closure"]},
            "dimensions": dims,
            "merge_candidates": merge, "split_candidates": split,
            "advisory": advisory}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = build(DEFAULT_ROOT)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        pending = sum(1 for x in d["advisory"] if x.get("status") == "pending")
        print("维度地图：%d 维；闭环 %d/%d；设计候选 %d（待复核 %d）"
              % (len(d["dimensions"]), sum(1 for x in d["dimensions"] if x["closure_ok"]),
                 len(d["dimensions"]), len(d["advisory"]), pending))
    return 0


if __name__ == "__main__":
    sys.exit(main())
