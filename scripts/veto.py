#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""veto · 人的「最后一票否决权」（R283）。

## 第一性：为什么「元层由人守」要收敛成「人只保留否决权，不必常驻」

R277 已推翻「不自动命名」：可复算的判定（结构坐标名）交给机器自动收束。但「元层
（本体：算子/判据/元认知）」是**价值判断**（语义是否对）——若每一轮都必须有人
在场拍板，人就成了系统的**薄弱点**（人不在→停在候选；人在→逐条看得慢）。
更可对的形态：**机器自动收束 + 人保留最后一票否决权（veto）**——人不需要常驻，
只在看到自动收束的结果**不同意**时按一次否决（可逆、留痕、带理由）。

先例：`budget_governor` 的 `policy.human_veto`（改阈值/删机制条款=人保留，机器不执行）。

## 机制（最小、可逆、留痕）

  台账 `archive/.veto-log.jsonl`（append-only）：
     {"at": "<UTC>", "kind": "operator_composite|meta_cognition", "target": "<name>",
      "why": "...", "by": "human", "action": "veto"}
  落地点（--apply 时）：
     · operator_composite：从 criteria-index 的 operators.composite 删除该复合算子，
       并把原条目压进 `operators.composite_vetoed`（可逆：--undo 恢复）
     · meta_cognition：把 meta-distill-state 里对应 pattern 标 vetoed=true
  判据（可失败）：
     · 否决必须带 why（无理由的否决=假处置，R272 已立「裁定=否 须有依据」）
     · 否决可逆（undo 恢复）
     · veto 后自动收束不得再把该 target 自动加回来（auto 收束须检查 veto 台账）

用法：python veto.py --kind operator_composite --target X --why "..." [--apply] [--undo]
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)

VETO_LOG = "archive/.veto-log.jsonl"
IDX = "archive/.criteria-index.json"
MDSTATE = "archive/.meta-distill-state.json"


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT)

def _load(rel, default=None):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except Exception:
        return default


def _append_log(rec):
    p = _eng(VETO_LOG)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def list_vetoed():
    p = _eng(VETO_LOG)
    out = []
    try:
        for ln in p.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if ln:
                out.append(json.loads(ln))
    except OSError:
        pass
    return out


def is_vetoed(kind, target):
    for r in list_vetoed():
        if r.get("kind") == kind and r.get("target") == target and r.get("action") == "veto":
            # 若之后有 undo，则不算被否决
            pass
    # 取最后一条有效状态
    st = None
    for r in list_vetoed():
        if r.get("kind") == kind and r.get("target") == target:
            st = r.get("action")
    return st == "veto"


def veto(kind, target, why="", apply=False, by="human", undo=False):
    """人的最后一票否决权：veto（undo=True 时撤销）。写盘只走 _write_index/_write_state 单点。"""
    if undo:
        rec = {"at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
               "kind": kind, "target": target, "action": "undo"}
        out = {"ok": True, "logged": rec, "applied": False}
        if apply:
            if kind == "operator_composite":
                d = _load(IDX, {}) or {}
                ops = d.get("operators") or {}
                v = (ops.get("composite_vetoed") or {}).pop(target, None)
                if v is not None:
                    ops.setdefault("composite", {})[target] = v
                    _eng(IDX).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                    out["applied"] = True
            elif kind == "meta_cognition":
                st = _load(MDSTATE, {}) or {"schema": 1, "items": {}}
                it = (st.get("items") or {}).get(target)
                if it is not None:
                    it["vetoed"] = False
                    _eng(MDSTATE).write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                    out["applied"] = True
        _append_log(rec)
        return out
    if not why or not str(why).strip():
        return {"ok": False, "err": "否决必须带 why（无理由的否决=假处置）"}
    rec = {"at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
           "kind": kind, "target": target, "why": str(why), "by": by, "action": "veto"}
    out = {"ok": True, "logged": rec, "applied": False}
    if apply:
        if kind == "operator_composite":
            d = _load(IDX, {}) or {}
            ops = d.get("operators") or {}
            comp = ops.get("composite") or {}
            if target in comp:
                ops.setdefault("composite_vetoed", {})[target] = comp.pop(target)
                _eng(IDX).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                out["applied"] = True
                out["moved_to"] = "operators.composite_vetoed"
            else:
                out["note"] = "target 不在 operators.composite"
        elif kind == "meta_cognition":
            st = _load(MDSTATE, {}) or {"schema": 1, "items": {}}
            it = (st.get("items") or {}).get(target)
            if it is not None:
                it["vetoed"] = True
                _eng(MDSTATE).write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                out["applied"] = True
            else:
                out["note"] = "target 不在 meta-distill-state.items"
    _append_log(rec)
    return out

def main():
    ap = argparse.ArgumentParser(description="人的最后一票否决权（veto）")
    ap.add_argument("--kind", choices=["operator_composite", "meta_cognition"])
    ap.add_argument("--target", default=None)
    ap.add_argument("--why", default="")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        print(json.dumps(list_vetoed(), ensure_ascii=False, indent=1))
        return 0
    if not a.kind or not a.target:
        raise SystemExit("须 --kind 与 --target")
    r = veto(a.kind, a.target, a.why, apply=a.apply, undo=a.undo)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
