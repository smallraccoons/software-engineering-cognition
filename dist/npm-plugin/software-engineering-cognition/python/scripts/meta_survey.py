#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meta_survey · 元机制普查地图（R48）。

## 第一性

元机制＝「检测体系里认知/机制是否长成」的检查器（meta_gap / motif_mine /
coordinate authority / criteria 自重等）。普查若靠手写清单，清单即第二个真相
（改了机制没改清单→地图过期，地图说绿而实体已缺）。

故普查地图必须**从现实派生**：从 registry + mechanism-map + criteria-index +
scripts 里读实体，逐项判「元机制吗」，输出可复算地图 `archive/.meta-survey.json`。
"""
import argparse
import json
import os
import re
import sys
import io
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
try:
    import paths as _P
except Exception:
    _P = None

OUT = ROOT / "archive" / ".meta-survey.json"
CEFF_OUT = ROOT / "archive" / ".criteria-effectiveness.json"


def _load(rel):
    p = (ROOT / rel)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def survey():
    """从实体派生元机制普查地图。"""
    reg = _load("archive/.registry.json") or {}
    mm = _load("archive/.mechanism-map.json") or {}
    ci = _load("archive/.criteria-index.json") or {}
    rows = []
    # 1) mechanism-map 的 MM 族：0 member 的列为「域外承载/无执行器」
    for e in mm.get("entries") or []:
        mem = e.get("members") or []
        rows.append({
            "kind": "mm_family",
            "id": e.get("id"),
            "family": e.get("family"),
            "members": len(mem),
            "status": "has_executor" if mem else "no_member",
        })
    # 2) 元判据的**非词表**识别（R50 第一性修复）：元机制=作用对象是机制/判据本身，
    #    即 criteria-index 的 cell[0]=='CRITERION'（对象层 CRITERION × 关系层
    #    CONTAIN/REFER/JUDGE/ALIGN/COVER/CONSERVE）。原实现用名字正则
    #    (meta|self|selfref|guard) 识别——词表追不上新形态，实测只认 8 条、
    #    漏 54 条（cell=CRITERION 共 61）。改按**语义坐标**认，不按名字认。
    crit = ci.get("criteria") or {}
    meta_names = sorted(n for n, v in crit.items()
                        if (v.get("cell") or [""])[0] == "CRITERION")
    # 3) 元机制脚本（R50 第一性修复）：不按文件名词表，按「该脚本的判据里有
    #    cell[0]=='CRITERION' 的」= 它的判据作用对象是机制/判据本身。实测：
    #    词表版 5 个（meta_gap/meta_survey/motif_mine/negderived/criteria_meta），
    #    非词表版 7 个文件（含 cogledger/evolution_signal/index_audit/semantic_alignment/
    #    target_audit 等作用对象=CRITERION 的判据宿主）；cognition_gate.py 为默认宿主。
    meta_files = set()
    for k, v in crit.items():
        if (v.get("cell") or [""])[0] == "CRITERION":
            meta_files.add(k.split("#")[0] if "#" in k else "cognition_gate.py")
    scripts = sorted(p.name for p in (HERE).glob("*.py"))
    meta_scripts = sorted(x for x in meta_files if x in set(scripts))
    # 4) R49 元机制薄弱处：判据有效性簿记（audit-log 里「判据命中/复现 → 判据修订」无表化追踪）
    #    普查地图要只报事实：从 audit-log 数「缺陷/复现」记录与「判据」条目，算出行覆盖比。
    audit_txt = ""
    try:
        audit_txt = (_ROOT_ARCH() / "governance" / "audit-log.md").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        audit_txt = ""
    n_audit = audit_txt.count("## R") + audit_txt.count("### R")
    ceff_p = ROOT / "archive" / ".criteria-effectiveness.json"
    has_ceff = ceff_p.is_file()
    eff = {
        "audit_blocks": n_audit,
        "has_criteria_effectiveness_ledger": has_ceff,
        "note": ("R49 已建 .criteria-effectiveness.json：judge 判据点名（命中/复发/修订）次数"
                 "从 audit-log 现算，meta_survey --write 落盘；仍属从叙述派生，未接门禁判红"
                 if has_ceff else
                 "元机制薄弱处 R49：判据有效性仅以 append-only 叙述记在 audit-log，"
                 "未表化追踪「判据→命中/复发→修订」；应先跑 meta_survey --write"),
    }
    # R53 算子元机制（第一性）：算子不是「声明了就有」——算子的真载体是
    # 判据 cell 的第二维（对象×关系）与第一维（对象类）。从实体派生「算子→判据承载数」：
    #   relation_usage: {算子: 承载判据数}（实算，不是声明）
    #   relation_dormant: 声明了但 0 承载（ORDER 等）——dormant 不是缺陷，但是「算子无判据」的事实
    #   object_usage: {对象类: 承载判据数}
    #   composite: 4 个复合算子（lattice.COMPOSITES）的声明→承载
    # 为什么放普查地图：这与 MM 族/policy 同属「元机制普查」——算子本体表是挖掘的
    # 第一阶段产物（具体→抽象→关系算子），它的承载度是「挖掘是否停在声明」的直接读数。
    op_usage = {}
    obj_usage = {}
    for _n, _v in crit.items():
        _c = (_v.get("cell") or [])
        if len(_c) >= 2 and _c[1]:
            op_usage[str(_c[1])] = op_usage.get(str(_c[1]), 0) + 1
        if len(_c) >= 1 and _c[0]:
            obj_usage[str(_c[0])] = obj_usage.get(str(_c[0]), 0) + 1
    _ops = ci.get("operators") or {}
    _decl_rel = list((_ops.get("relation") or {}).keys()) if isinstance(_ops.get("relation"), dict) else []
    _decl_obj = list((_ops.get("object") or {}).keys()) if isinstance(_ops.get("object"), dict) else []
    operator_survey = {
        "declared_relation": _decl_rel,
        "declared_object": _decl_obj,
        "relation_usage": dict(sorted(op_usage.items(), key=lambda kv: -kv[1])),
        "object_usage": dict(sorted(obj_usage.items(), key=lambda kv: -kv[1])),
        "relation_dormant": sorted(r for r in _decl_rel if not op_usage.get(r)),
        "object_dormant": sorted(o for o in _decl_obj if not obj_usage.get(o)),
        "composite_declared": sorted((_ops.get("composite") or {}).keys()),
    }
    # R50：地图新鲜度不能靠手写 'at'——它只是记录谁改过。真正的不变量是「地图
    # 内容 == 从当前实体重新派生的内容」：加 content_hash（对核心结果 sha256），
    # check_meta_survey 用它判断地图是否陈旧（改了 registry 没重生成 → hash 不等 → WARN）。
    import hashlib as _hl
    _core = json.dumps({"mm_families": rows, "meta_scripts": meta_scripts,
                        "meta_criteria_names": meta_names,
                        "operator_survey": operator_survey,
                        "totals": {"mm_families": len(rows),
                                   "zero_member": sum(1 for r in rows if r["members"] == 0),
                                   "meta_scripts": len(meta_scripts),
                                   "operators_dormant": len(operator_survey["relation_dormant"])}},
                       ensure_ascii=False, sort_keys=True)
    data = {
        "schema": 1,
        "at": "R53",
        "content_hash": _hl.sha256(_core.encode("utf-8")).hexdigest()[:16],
        "note": "元机制普查地图（从实体派生，非手写）",
        "mm_families": rows,
        "mm_zero_member": [r["id"] for r in rows if r["members"] == 0],
        "meta_criteria_names": meta_names,
        "meta_scripts": meta_scripts,
        "operator_survey": operator_survey,
        "criteria_effectiveness": eff,
        "totals": {
            "mm_families": len(rows),
            "zero_member": sum(1 for r in rows if r["members"] == 0),
            "meta_scripts": len(meta_scripts),
            "operators_dormant": len(operator_survey["relation_dormant"]),
        },
    }
    return data


def _ROOT_ARCH():
    return ROOT / "archive"


def main():
    ap = argparse.ArgumentParser(description="元机制普查地图（R48）")
    ap.add_argument("--write", action="store_true", help="写 archive/.meta-survey.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = survey()
    if a.write:
        OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        # R49 判据有效性簿记：从 audit-log 现算「判据点名（命中/复发/修订）次数」并落盘
        # （writer 就在本函数；.stores.json 声明 writers: meta_survey.py#main）
        ceff = _criteria_effectiveness()
        CEFF_OUT.write_text(json.dumps(ceff, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1) if a.json else
          "元机制普查：%s" % json.dumps(d["totals"], ensure_ascii=False))
    return 0


def _criteria_effectiveness():
    """R49 判据有效性簿记：audit-log 中点名判据的次数（按 criteria-index 键归一化）。"""
    ci = _load("archive/.criteria-index.json") or {}
    crit = ci.get("criteria") or {}
    names = set(crit.keys())
    by_short = {}
    for k in names:
        by_short.setdefault(k.split("#")[-1], k)
    audit = ""
    try:
        audit = (ROOT / "archive" / "governance" / "audit-log.md").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        audit = ""
    hits = {}
    for m in re.finditer(r"(?:scripts/)?([A-Za-z0-9_]+\.py#check_[A-Za-z0-9_]+|check_[A-Za-z0-9_]+)", audit):
        key = m.group(1)
        tgt = key if key in names else by_short.get(key.split("#")[-1])
        if tgt:
            hits[tgt] = hits.get(tgt, 0) + 1
    return {"schema": 1, "at": "R49",
            "note": "判据有效性簿记（R49）：audit-log 中「判据被点名（命中/复发/修订）」次数，按 criteria-index 键归一化",
            "n_criteria": len(names), "named_in_audit": len(hits),
            "hits": dict(sorted(hits.items(), key=lambda x: -x[1]))}


def check_meta_survey(root=None):
    """gate 体检位（R48）：元机制普查地图新鲜度 + 0-member 族（域外承载）观测。"""
    errors, warnings, rows = [], [], []
    fresh = survey()
    try:
        cur = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else None
    except Exception:
        cur = None
    if cur is None:
        warnings.append("元机制普查地图未生成（archive/.meta-survey.json 缺）")
    elif cur.get("totals") != fresh.get("totals") or \
            cur.get("content_hash") != fresh.get("content_hash"):
        warnings.append("元机制普查地图过期：须 python scripts/meta_survey.py --write")
    zm = fresh.get("mm_zero_member") or []
    if zm:
        warnings.append("元机制普查：%d 个 MM 族 0 成员（例 %s）——域外承载/无执行器，观测面"
                        % (len(zm), ",".join(zm[:3])))
    # R49：判据有效性簿记（.criteria-effectiveness.json）——存在即观测，缺失即 WARN
    #（元机制薄弱处：判据有效性不表化追踪，地图空转）
    if not fresh.get("criteria_effectiveness", {}).get("has_criteria_effectiveness_ledger"):
        warnings.append("元机制普查：判据有效性簿记缺失（archive/.criteria-effectiveness.json）"
                        "→ 跑 python scripts/meta_survey.py --write 生成")
    rows.append({"item": "MS", "level": "体检位",
                 "doc": "通过" if cur else "未生成",
                 "guard": "WARN（地图缺失/过期/0-member 族观测）",
                 "note": "元机制普查：%s" % json.dumps(fresh.get("totals"), ensure_ascii=False)})
    return errors, warnings, rows


if __name__ == "__main__":
    sys.exit(main())
