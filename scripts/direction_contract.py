#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""direction_contract · R373 P5 方向与结果契约（用户主掌，机器只读校验）。

补的是 S5：没有“为谁/本阶段结果/非目标/边界”，全局观就退化为全量数据，优先级只能均摊。
此文件不设认知阈值、不替用户选价值；它只保证方向可读、可到期复盘、可被简报/编排引用。
"""
from __future__ import annotations
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

state_rel = "archive/.direction.json"
default_root = Path(__file__).resolve().parent.parent
modes = ("观", "守", "用", "断", "探", "炼")


def load(root=None):
    p = Path(root or default_root) / state_rel
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def validate(doc):
    errors, warnings = [], []
    if not isinstance(doc, dict) or not doc:
        return ["方向契约缺失或不可解析"], []
    for k in ("mission", "primary_bet", "authority"):
        if not str(doc.get(k) or "").strip():
            errors.append("方向契约缺 %s（方向/授权不可由脚本代填）" % k)
    if doc.get("status") != "active":
        errors.append("方向契约 status 必须为 active（停用/换向须显式新版本）")
    h = doc.get("horizon") or {}
    if not re.match(r"^R\d+$", str(h.get("from_round") or "")):
        errors.append("方向契约 horizon.from_round 非法")
    if not re.match(r"^R\d+$", str(h.get("review_at_round") or "")):
        errors.append("方向契约 horizon.review_at_round 缺失（无到期=永久方向）")
    if h.get("from_round") and h.get("review_at_round"):
        try:
            # R376修复：按数值比较，R10 vs R9 不能靠字符串字面序漏判。
            if int(str(h["from_round"])[1:]) >= int(str(h["review_at_round"])[1:]):
                errors.append("方向契约复看轮必须晚于起始轮")
        except ValueError:
            errors.append("方向契约轮号不可解析")
    outs = doc.get("outcomes") or []
    if not (1 <= len(outs) <= 3):
        errors.append("方向契约结果数须在1..3（超过3不是聚焦）")
    seen = set()
    for i, o in enumerate(outs):
        oid = str((o or {}).get("id") or "")
        if not oid or oid in seen:
            errors.append("方向结果[%d] id缺失或重复" % i)
        seen.add(oid)
        for k in ("name", "statement", "evidence_ref"):
            if not str((o or {}).get(k) or "").strip():
                errors.append("方向结果 %s 缺 %s" % (oid or i, k))
    if not isinstance(doc.get("non_goals"), list) or not any(str(x).strip() for x in doc.get("non_goals") or []):
        errors.append("方向契约缺非目标/Stop-doing（无不做清单=无取舍）")
    if not isinstance(doc.get("boundaries"), list) or not any(str(x).strip() for x in doc.get("boundaries") or []):
        errors.append("方向契约缺边界")
    ca = doc.get("current_assessment") or {}
    if not str(ca.get("current_constraint") or "").strip():
        errors.append("方向契约缺当前主约束 current_assessment.current_constraint")
    orch = doc.get("orchestration") or {}
    if not all(m in (orch.get("mode_order") or []) for m in modes):
        errors.append("编排策略未覆盖五模一观(%s)" % "/".join(modes))
    wip = orch.get("wip_limits") or {}
    if not isinstance(wip, dict) or not wip:
        errors.append("编排策略缺试点WIP上限（无上限即无聚焦）")
    else:
        for k, v in wip.items():
            if not isinstance(v, int) or v < 1:
                errors.append("WIP上限 %s=%r 非正整数" % (k, v))
    if not isinstance(orch.get("buckets"), list) or len(orch.get("buckets") or []) < 2:
        errors.append("编排策略缺注意力桶（至少主攻与守成）")
    if not str(orch.get("attention_rule") or "").strip():
        warnings.append("编排策略未声明注意力计量/排序规则")
    return errors, warnings


def check(root=None):
    doc = load(root)
    e, w = validate(doc)
    rows = [{"item": "DIR", "level": "人工方向", "doc": "通过" if not e else "未通过",
             "guard": "ERROR（无方向/无结果/无非目标/无边界/无复看轮/WIP非法）",
             "note": "方向契约：%s｜主攻：%s｜复看 %s｜结果 %d 非目标 %d" %
                     (doc.get("status", "缺失"), str(doc.get("primary_bet") or "")[:50],
                      (doc.get("horizon") or {}).get("review_at_round", "?"),
                      len(doc.get("outcomes") or []), len(doc.get("non_goals") or []))}]
    return e, w, rows


def _fixture():
    return {"schema": 1, "status": "active", "mission": "m", "primary_bet": "b", "authority": "user",
            "horizon": {"from_round": "R1", "review_at_round": "R5"},
            "outcomes": [{"id": "O1", "name": "n", "statement": "s", "evidence_ref": "cmd"}],
            "non_goals": ["不凑数"], "boundaries": ["不造假"],
            "current_assessment": {"current_constraint": "c"},
            "orchestration": {"mode_order": list(modes), "wip_limits": {"断": 1}, "buckets": [{"id": "a"}, {"id": "b"}], "attention_rule": "x"}}


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    rep(validate(_fixture())[0] == [], "正例方向契约通过")
    for name, mutate in (("缺非目标", lambda d: d.pop("non_goals")),
                         ("结果超过3", lambda d: d.update(outcomes=[dict(d["outcomes"][0], id="O%d" % i) for i in range(4)])),
                         ("复看不晚于起始", lambda d: d.update(horizon={"from_round": "R5", "review_at_round": "R5"})),
                         ("WIP非法", lambda d: d["orchestration"].update(wip_limits={"断": 0}))):
        d = json.loads(json.dumps(_fixture())); mutate(d)
        rep(validate(d)[0] != [], "负例：%s被抓" % name)
    d = json.loads(json.dumps(_fixture())); d["orchestration"]["mode_order"] = ["守"]
    rep(any("五模" in e for e in validate(d)[0]), "负例：编排只覆盖一种模式被抓")
    d = json.loads(json.dumps(_fixture())); d["horizon"] = {"from_round": "R10", "review_at_round": "R9"}
    rep(any("复看轮必须晚于" in e for e in validate(d)[0]), "R376负例：R10起始/R9复看按数值比较被抓（非字符串序）")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R373 方向与结果契约")
    ap.add_argument("--root", default=str(default_root)); ap.add_argument("--json", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows: print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    e, w, rows = check(a.root)
    if a.json: print(json.dumps({"errors": e, "warnings": w, "rows": rows}, ensure_ascii=False, indent=1))
    else:
        for r in rows: print("[%s] %s｜%s" % (r["doc"], r["guard"], r["note"]))
    return 1 if e else 0


if __name__ == "__main__":
    raise SystemExit(main())
