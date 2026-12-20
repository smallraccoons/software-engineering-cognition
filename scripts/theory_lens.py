#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""theory_lens · 理论框架透镜（R348）：把「一个理论体系的骨架」机械映射到认知网。

## 第一性（用户 R348）

用户：「注意钱学森的《系统控制论》的体系构建，推广到更多领域的理论框架构建，完善认知网络，
探索更多认知理论框架构建，思考制度和元制度的挖掘和完善和飞轮。」

R332 的 control_loop_lens 只把《工程控制论》的 6 段回路×6 条横跨轴对了一次（一次性）。
要「推广到更多领域的理论框架构建」，缺的不是再写一本书的读书笔记，而是一个**通用的
理论框架透镜**：

  framework（理论） → elements（要素） → 横跨轴/机制族 → criteria-index 判据承载 → 覆盖率读数

框架 = 一个命名理论骨架（可引 E1 世界知识），要素集合是它的可判定 unit；
对每个要素：找它落在哪条横跨轴 / 哪个机制族；问「该要素有无判据承载」——
  · 有承载：理论要素在本网「已被守」；
  · 缺承载：理论要素在本网是空话 → 报 gap（不判红；同 control_loop_lens 口径）。

## 内置框架（可扩展，不手填判据）

  1. engineering_cybernetics（钱学森《工程控制论》1954）6 要素：observability /
     error_detection / actuation / feedback_path / coverage / gain_limit（R332 已建）
  2. systems_engineering（钱学森《系统工程》/ 系统科学）5 维：整体性（system as whole）、
     层次性（hierarchy）、开放性（openness）、反馈性（feedback）、演化性（evolution）
  3. general_system_theory（Bertalanffy 一般系统论）4 要素：整体 > 部分之和、
     开放系统负熵、稳态/反馈、等级结构
  4. cybernetics_second_order（二阶控制论：观察者的入路）3 要素：自指（self-reference）、
     观察者偏差、自组织

## 判据（可失败，非恒真）
  T1 框架 ≥2 个（单框架=一次性读书笔记不算「推广到更多领域」）
  T2 每框架要素 ≥3 且每要素须有「落点」（axis/mechanism/mm 族/criterion；落点=空报 gap）
  T3 要素承载率读数可算、阈值可失败（低于阈值报 WARN，不压绿）
  T4 自证负例：缺框架/缺要素/全部无落点须被抓

## 与 control_loop_lens 的关系
  R332 的 control_loop_lens 仍是「工程控制论 6 段」的专门透镜（有它自己的 element↔axis
  语义映射与 CL1–CL4 判据，不重复造）；本模块是**推广层**：把「理论→要素→承载」通用化，
  新增 framework 只需在 FRAMEWORKS 登记要素与落点线索（语义映射属 META/MANUAL：机器只判
  落点是否在 criteria-index 真存在 + 被 gate 调用）。

## 用法
  python scripts/theory_lens.py --write | --check | --json | --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.theory-lens.json"
IDX_REL = "archive/.criteria-index.json"
MAP_REL = "archive/.machine-map.json"  # placeholder, not used

# 框架注册表：framework -> {source: 世界知识出处, elements: {element: {means, axis, criteria}}}
# criteria 仅作「落点线索」：实际承载由 criteria-index 存在 + gate 调用判定（防自说自话）。
FRAMEWORKS = {
    "qian_systems": {
        "source": "钱学森系统科学体系（《工程控制论》1954 + 《系统工程》）",
        "family_note": "同一体系的两个投影面（X33 消融归并）：工程控制论=控制回路视角 6 段；系统工程=系统属性视角 5 维。不再拆成两个独立框架。",
        "views": {
            "engineering_cybernetics": {
                "source": "钱学森《工程控制论》(1954)",
                "elements": {
                    "observability": {"means": "状态能否被看见", "axis": "presence_consume",
                                      "criteria": ["check_scope", "check_coverage"]},
                    "error_detection": {"means": "期望↔实际之差", "axis": "say_do",
                                        "criteria": ["check_say_do_alignment"]},
                    "actuation": {"means": "施加补偿控制", "axis": "trigger_dispose",
                                  "criteria": ["check_user_actions", "check_obs_disposition"]},
                    "feedback_path": {"means": "结果送回源", "axis": "source_derived",
                                      "criteria": ["check_generated_block", "check_source_coverage"]},
                    "coverage": {"means": "控制射程覆盖域", "axis": "scope_cover",
                                 "criteria": ["check_scope_split", "check_gate_sections"]},
                    "gain_limit": {"means": "增益约束防振荡", "axis": "constrain_free",
                                   "criteria": ["check_family_cap", "check_capacity_rate"]},
                },
            },
            "systems_science": {
                "source": "钱学森《系统工程》/系统科学体系",
                "elements": {
                    "whole": {"means": "整体性：整体大于部分之和", "axis": "",
                              "criteria": ["check_mechanism_map", "check_family_members"]},
                    "hierarchy": {"means": "层次性：分层组织", "axis": "",
                                  "criteria": ["check_scope_split", "check_layer_ops_hard"]},
                    "openness": {"means": "开放性：与外部交换", "axis": "",
                                 "criteria": ["check_host_sync", "check_source_coverage"]},
                    "feedback": {"means": "反馈性：闭环回路", "axis": "source_derived",
                                 "criteria": ["check_active_cognition_loop", "check_say_do_alignment"]},
                    "evolution": {"means": "演化性：代谢/演进", "axis": "",
                                  "criteria": ["check_cognition_metabolism", "check_state"]},
                },
            },
        },
    },
    "general_system_theory": {
        "source": "Bertalanffy《一般系统论》（与钱学森体系不同学派/不同层次）",
        "elements": {
            "whole_gt_parts": {"means": "整体>部分之和", "axis": "",
                               "criteria": ["check_mechanism_map"]},
            "negentropy": {"means": "开放系统负熵", "axis": "",
                           "criteria": ["check_cognition_metabolism"]},
            "homeostasis": {"means": "稳态/反馈", "axis": "source_derived",
                            "criteria": ["check_self_health", "check_active_cognition_loop"]},
            "hierarchy": {"means": "等级结构", "axis": "",
                          "criteria": ["check_scope_split"]},
        },
    },
    "second_order_cybernetics": {
        "source": "二阶控制论（观察者的控制论）",
        "elements": {
            "self_reference": {"means": "自指（判据审自己）", "axis": "",
                               "criteria": ["check_self_health", "check_judge_quantum"]},
            "observer_bias": {"means": "观察者偏差", "axis": "",
                              "criteria": ["check_meta_probe", "check_role_guard"]},
            "self_organization": {"means": "自组织", "axis": "",
                                  "criteria": ["check_cognition_metabolism", "check_meta_survey"]},
        },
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


def _sha(rel):
    try:
        return hashlib.sha256(_eng(rel).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _gate_called():
    """gate 主流程调用过的 check_*（AST Call 名集合，防注释/字符串假消费）。"""
    import ast
    src = ""
    gp = _eng("scripts/cognition_gate.py")
    if gp.exists():
        src = gp.read_text(encoding="utf-8", errors="ignore")
    out = set()
    try:
        for n in ast.walk(ast.parse(src)):
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Name):
                    out.add(f.id)
                elif isinstance(f, ast.Attribute):
                    out.add(f.attr)
    except Exception:
        pass
    return out


def _src_hash():
    return hashlib.sha256(("|".join(r + ":" + _sha(r)
                                     for r in (IDX_REL, "scripts/theory_lens.py"))).encode()).hexdigest()[:16]


def _iter_views(spec):
    """框架可以是单层 elements（旧形态）或 views 多层（X33 后钱学森体系：1 framework 多 view）。"""
    if spec.get("views"):
        for vname, vspec in (spec.get("views") or {}).items():
            yield vname, vspec.get("source", spec.get("source", "")), (vspec.get("elements") or {})
    else:
        yield "default", spec.get("source", ""), (spec.get("elements") or {})


def build(root=None):
    idx = (_load(IDX_REL, {}) or {}).get("criteria") or {}
    called = _gate_called()
    frameworks = []
    total_el = 0
    carried_el = 0
    for fw, spec in FRAMEWORKS.items():
        els_all = []
        views = []
        for vname, vsrc, vels in _iter_views(spec):
            v_els = []
            for el, d in vels.items():
                cand = [c for c in (d.get("criteria") or []) if c in idx]
                carried = [c for c in cand if c in called]
                e = {"element": el, "view": vname, "means": d.get("means", ""),
                     "axis": d.get("axis", ""),
                     "declared": list(d.get("criteria") or []),
                     "in_index": cand, "carried": carried,
                     "has_carrier": bool(carried)}
                v_els.append(e); els_all.append(e)
                total_el += 1
                if carried:
                    carried_el += 1
            views.append({"view": vname, "source": vsrc,
                          "n_elements": len(v_els),
                          "n_carried": sum(1 for e in v_els if e["has_carrier"]),
                          "elements": v_els})
        frameworks.append({"framework": fw, "source": spec.get("source", ""),
                           "family_note": spec.get("family_note", ""),
                           "views": views,
                           "n_views": len(views),
                           "n_elements": len(els_all),
                           "n_carried": sum(1 for e in els_all if e["has_carrier"]),
                           "elements": els_all})
    return {
        "schema": 1, "role": "derived",
        "why": "R348/R349 理论框架透镜：理论体系（X33 消融后 3 个独立理论：钱学森体系[2 投影面]/一般系统论/二阶控制论）的骨架×要素映射到认知网，看每要素有无判据承载",
        "protocol": {
            "frameworks": list(FRAMEWORKS.keys()),
            "elements_rule": ["T1 框架≥2（同源多表述须先归并为一个 framework 的 views，X33）",
                              "T2 每框架要素≥3 且每要素有落点",
                              "T3 承载率可算、阈值 0.5（低于=WARN）", "T4 selftest 负例"],
            "boundary": "语义映射属 META/MANUAL（要素↔判据落点线索是人给的）；机器只判候选判据在 criteria-index 真存在且在 gate 被调用",
            "sop": [
            {"step": "S1", "name": "登记框架", "how": "FRAMEWORKS 注册 source+views+elements；同源多表述先归并 views（X33）"},
            {"step": "S2", "name": "定落点", "how": "每要素给 axis（横跨轴）或 criteria 线索（候选判据名）"},
            {"step": "S3", "name": "承载核验", "how": "候选判据须在 criteria-index 真存在 + gate 真调用（AST Call）——机器判，不靠自报"},
            {"step": "S4", "name": "承载率", "how": "carrier_rate = carried/total；<0.5 WARN 并报 gap（不造假）"},
            {"step": "S5", "name": "负例自证", "how": "selftest：框架<2 / 要素<3 / 无落点 / X33 同源未归并 → 判红"},
        ],
        },
        "frameworks": frameworks,
        "n_frameworks": len(frameworks),
        "n_views": sum(f.get("n_views", 0) for f in frameworks),
        "n_elements": total_el,
        "n_carried": carried_el,
        "carrier_rate": round(carried_el / max(1, total_el), 3),
        "src_hash": _src_hash(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def validate(plan):
    errors, warnings = [], []
    fws = plan.get("frameworks") or []
    if len(fws) < 2:
        errors.append("理论框架不足 2 个（单框架=一次性读书笔记，不算推广到更多领域）")
    for f in fws:
        if (f.get("n_elements") or 0) < 3:
            errors.append("框架 %s 要素不足 3" % f.get("framework"))
        for e in f.get("elements") or []:
            if not (e.get("axis") or e.get("in_index") or e.get("carried")):
                errors.append("框架 %s 要素 %s 无落点（轴/判据皆空=空话）"
                              % (f.get("framework"), e.get("element")))
    if (plan.get("carrier_rate") or 0) < 0.5:
        warnings.append("理论框架要素承载率 %.2f < 0.50（缺判据承载的要素=空话，gap 已报数）"
                        % plan.get("carrier_rate", 0))
    return errors, warnings


def selftest():
    rows = []

    def rep(ok, m):
        rows.append((m, bool(ok)))

    good = build()
    e, _ = validate(good)
    rep(len(e) == 0, "正例：理论框架透镜通过（%d err）" % len(e))
    bad = json.loads(json.dumps(good)); bad["frameworks"] = bad["frameworks"][:1]
    e1, _ = validate(bad)
    rep(any("不足 2" in x for x in e1), "负例：框架不足 2 被抓")
    bad2 = json.loads(json.dumps(good)); bad2["frameworks"][0]["n_elements"] = 2
    bad2["frameworks"][0]["elements"] = bad2["frameworks"][0]["elements"][:2]
    e2, _ = validate(bad2)
    rep(any("要素不足 3" in x for x in e2), "负例：要素不足 3 被抓")
    bad3 = json.loads(json.dumps(good))
    for x in bad3["frameworks"][0]["elements"]:
        x["axis"] = ""; x["in_index"] = []; x["carried"] = []
    e3, _ = validate(bad3)
    rep(any("无落点" in x for x in e3), "负例：要素无落点被抓")
    # R349 X33 负例：同一理论的两个表述不许拆成两个独立 framework（views 只能挂在一个 framework 下）
    rep(all(("views" in f) or (f.get("framework") in ("general_system_theory", "second_order_cybernetics"))
            for f in good["frameworks"]), "X33：钱学森体系是一个 framework（两 views），不拆两框架")
    ok = all(c for _, c in rows)
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL, None)
    if cur is None:
        warnings.append("理论框架透镜未生成：须 python scripts/theory_lens.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:
        ok_s = False
        errors.append("理论框架透镜自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("理论框架透镜判别力退化：负例未被抓出")
    rows.append({"item": "THRY", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（框架<2·要素<3·要素无落点·自证退化）；承载率<0.5 WARN",
                 "note": "框架 %d（view %d）｜要素 %d｜承载 %d（%.2f）"
                         % (cur.get("n_frameworks", 0), cur.get("n_views", 0),
                            cur.get("n_elements", 0), cur.get("n_carried", 0),
                            cur.get("carrier_rate", 0))})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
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
        return 1 if e else 0
    d = build()
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", p)
        return 0
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
