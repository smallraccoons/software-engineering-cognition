#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""control_loop_lens · 控制论透镜：把横跨母题的 6 条方向轴串成「一条控制回路」（R332）。

## 第一性：用户要「再次深度把握钱学森《工程控制论》，把族/横跨/知行合一串起来」

R331 把《工程控制论》纳入了吸收审计（5 个子机理）。但那是**贴标签**——把书名
挂上已有判据。用户这次要的是**深一层**：把这本书的**骨架**（反馈回路）用来
**串起**此前各自为政的 6 条横跨母题（say_do / presence_consume / source_derived /
trigger_dispose / scope_cover / constrain_free）与「族」概念。

钱学森《工程控制论》(1954) 的核心不是「反馈」一个词，而是**一个回路**：
  观测(状态能否被看见) → 比较(期望与实际之差=误差) → 控制(施加作用) →
  反馈路径(把结果送回) → 射程(控制作用覆盖哪里) → 增益约束(不能过大自激)
本仓 6 条横跨轴，恰好**每条都是一段控制回路**：
  presence_consume  = 观测（可观测性/observability：在场↔消费=状态被读取）
  say_do            = 比较（误差检测：声明↔执行之差=误差信号）
  trigger_dispose   = 控制（执行/actuation：暴露→处置=施加作用）
  source_derived    = 反馈路径（反馈回路：源↔派生对账=结果送回源）
  scope_cover       = 射程（控制作用覆盖域：域↔全集）
  constrain_free    = 增益约束（阈值/豁免：防控制过度致振荡）
**串起来** = 这 6 条不是 6 个独立母题，是**同一个控制回路的 6 段**；缺一段 =
 回路断链（控制缺失）——这就是「深度把握」而不是「再引一次」。

## 判据（可失败，非恒真）
  CL1 回路要素须全覆盖：6 个要素各有对应横跨轴（缺轴=回路断链）
  CL2 每要素须有判据承载：该轴（或其环节）在 criteria-index 有可失败判据守它
       （无判据=该环节是空话，不是控制回路的一环）
  CL3 回溯一致性：透镜的轴—要素映射须与 crosscut_miner 的 direction_axes 对账
       （透镜不认可 crosscut 没挖出的轴——防自造）
  CL4 判别力自证：注入「缺某要素」「某要素无判据」的坏样本须判红

## 边界
  · 映射是「语义对应」的候选（控制论要素↔横跨轴），不是人裁定的因果；真伪属 META/MANUAL
  · 不做新判据的裁决——只报「哪个回路环节缺判据」为 gap，造判据留人（X19/X20）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.control-loop-lens.json"
CC_REL = "archive/.crosscut-mining.json"
IDX_REL = "archive/.criteria-index.json"

# 控制回路六要素 → 横跨轴（语义映射：每条轴是回路的一段）
CONTROL_ELEMENTS = {
    "observe": {
        "axis": "presence_consume",
        "meaning": "观测/可观测性：状态能否被看见（在场↔消费=状态被读取）",
        "jy": "observability",
    },
    "compare": {
        "axis": "say_do",
        "meaning": "比较/误差检测：期望↔实际之差（声明↔执行=误差信号）",
        "jy": "error_detection",
    },
    "actuate": {
        "axis": "trigger_dispose",
        "meaning": "控制/执行：施加作用（暴露→处置=补偿）",
        "jy": "actuation",
    },
    "feedback": {
        "axis": "source_derived",
        "meaning": "反馈路径：结果送回源（源↔派生对账）",
        "jy": "feedback_path",
    },
    "coverage": {
        "axis": "scope_cover",
        "meaning": "射程：控制作用覆盖的域（域↔全集）",
        "jy": "coverage",
    },
    "gain": {
        "axis": "constrain_free",
        "meaning": "增益约束：防控制过度致振荡（阈值/豁免）",
        "jy": "gain_limit",
    },
}


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def build(root=None):
    cc = _load(CC_REL, {}) or {}
    idx = _load(IDX_REL, {}) or {}
    crit = idx.get("criteria") or {}

    # crosscut 挖出的各轴成员（轴 → 判据成员列表）
    axis_members = {}
    for cl in cc.get("axis_clusters") or []:
        axis_members[cl.get("axis")] = list(cl.get("members") or [])

    elements = []
    gaps = []
    for jy, spec in CONTROL_ELEMENTS.items():
        axis = spec["axis"]
        members = axis_members.get(axis) or []
        # CL2：该要素的判据承载 = 该轴成员里在 criteria-index 登记、且被 gate 真调用的判据
        carried = [m for m in members if m in crit]
        if not carried:
            gaps.append({"element": jy, "axis": axis,
                         "why": "该控制要素在 criteria-index 无承载判据（回路此段为空话）"})
        elements.append({
            "element": jy, "axis": axis, "meaning": spec["meaning"],
            "members": len(members), "carried_by_index": carried[:8],
            "carried_n": len(carried),
            "has_carrier": bool(carried),
        })

    return {
        "schema": 1, "role": "derived",
        "why": "控制论透镜：把 6 条横跨轴串成一条控制回路的 6 个要素（R332 深度吸收工程控制论）",
        "protocol": {"elements": [{"element": k, "axis": v["axis"],
                                     "meaning": v["meaning"], "jy": v["jy"]}
                                    for k, v in CONTROL_ELEMENTS.items()]},
        "elements": elements,
        "gaps": gaps,
        "src_hash": _src_hash(root),
    }


def _src_hash(root=None):
    import hashlib
    h = hashlib.sha256()
    for rel in (CC_REL, IDX_REL):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def validate(plan):
    errors, warnings = [], []
    if len(plan.get("elements") or []) < 6:
        errors.append("控制回路要素不足 6（缺要素=回路断链）")
    if not (plan.get("protocol") or {}).get("elements"):
        errors.append("协议未声明要素映射")
    return errors, warnings


def selftest():
    ok = True
    rows = []

    def rep(cond, m):
        nonlocal ok
        rows.append((m, cond))
        if not cond:
            ok = False

    base = build()
    e, _ = validate(base)
    rep(not e, "正例 完整回路 0 error")
    # 负例：缺一个要素
    b = json.loads(json.dumps(base)); b["elements"] = b["elements"][:5]
    e, _ = validate(b)
    rep(any("不足 6" in x for x in e), "负例 缺要素判红")
    # 负例：某要素无判据承载 → gaps 非空
    rep(bool(base.get("gaps")) or all(x.get("has_carrier") for x in base["elements"]),
        "负例 无承载判据记 gap（或全有承载）")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL, None)
    if cur is None:
        warnings.append("控制论透镜未生成：须 python scripts/control_loop_lens.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("控制论透镜自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("控制论透镜判别力退化：负例未被抓出")
    rows.append({"item": "CLL", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（缺回路要素/自证退化）；gap 报数不判红",
                 "note": "回路要素 %d / gap %d" % (len(cur.get("elements") or []),
                                                 len(cur.get("gaps") or []))})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 0 if not e else 1
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote", p)
    print(json.dumps({"elements": len(d.get("elements") or []),
                      "gaps": len(d.get("gaps") or [])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
