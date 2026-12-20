#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""decision_closure · 待决事项收束机制（R324）—— 人只核查，不干涉决策。

## 第一性（用户 R324 纠正）

我上一轮说「specimens 全量 gate 收窄是影响面大的设计决策，须先请示，不能自主」——
用户纠正：**要收束，而不是什么都不做；任何需要人决定的，都要收束、要机制化，
目的是人最多起到核查，不干涉决策。**

缺陷量 = 用「须请示」把决策挂起（伪阻断）：决策没有默认安全行为、没有可复算判定、
没有核查点，人被迫做决策而非核查 —— 与在场依赖同族（决策正确性依赖特定人在场拍板）。

判据量 = **决策收束六要素 × 默认安全行为 × 可复算判定 × 核查点 × 升级触发 × 收束态**：
  C1 决策本体：待决事项唯一 id + 描述 + 影响面
  C2 默认安全行为：不请示也能动的方向（fail-safe：宁可保守不降级，不许挂起）
  C3 可复算判定：判定函数/证据（能机算就机算，不能机算则列出可核查的事实集）
  C4 核查点：人验证什么（证据真伪/边界是否漏），不是"要不要做"的决策
  C5 升级触发：仅当证据矛盾/超出边界才真正升级给人（且给出建议默认）
  C6 收束态：resolved（机制已判定）/ waived-with-due（带到期）/ escalated（附默认+核查点）

不变量：
  ① 任何 pending 决策缺 C2 默认行为 → 判红（挂起=伪阻断，不许"什么都不做"）；
  ② 人只在 C4 核查 / C5 升级出现，不参与 C3 判定（不干涉决策）；
  ③ 默认行为必须 fail-safe（不因收束而降低判据强度/回归覆盖）；
  ④ 收束态必须可机检，escalated 必须附建议默认+核查点（不得裸抛给人）。

## 诚实边界
本模块不替人做价值取舍（那是 E5 边界）；它保证**任何待决都被收束成
"默认行为+证据+核查点"**，人从"决策者"退为"核查者"。价值冲突若真不可机判，
走 C5 escalated 且附默认，人只核查/推翻，不是从零决策。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.decision-closure.json"
REQUIRED = ("id", "question", "impact", "default_action", "decision_basis",
            "checkpoint", "escalate_if", "status")
STATES = ("resolved", "waived", "escalated")
FAIL_SAFE_HINTS = ("保持", "不降级", "不减少", "保守", "全量", "维持", "reject", "拒绝",
                   "fail", "阻断", "不放宽")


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


def _src_hash():
    """R322 母规则：缓存/一致性键不得含消费方自写收据——这里只 hash 输入源，
    不 hash 自身输出（OUT_REL），否则写完即陈旧（与 PORT/GATE_RUN_RECEIPTS 同律）。"""
    h = hashlib.sha256()
    for rel in ("references/67-性能量纲与母规则复发守卫.md",
                "archive/.absorption-audit.json",
                "archive/.specimens.json"):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def _collect_pending():
    """从可机读源探测待决事项（不靠人报）。当前源：
       - growth-ledger 中"须请示/须人决定/待确认"字样
       - absorption_audit 的承重浅吸收（需决定补落地 or 降级背景）
       - references/67 的 specimens 作用域取舍
    探测到即建收束条目（缺字段由 validate 判红，逼出默认行为）。
    """
    pending = []
    # 1) specimens 作用域取舍（本轮实际待决）
    p67 = _eng("references/67-性能量纲与母规则复发守卫.md")
    if p67.exists() and "待确认" in p67.read_text(encoding="utf-8", errors="replace"):
        pending.append({
            "id": "DEC-SPECIMENS-SCOPE",
            "question": "specimens 每样本全量 gate（26×~19s=497s）是否收窄为按样本最小判据集",
            "impact": "high",
            "default_action": "保持全量 gate（不降级回归强度）——收窄与否由可复算判别力证据判定，人不做决策",
            "decision_basis": [
                "每个样本须声明 guard_scope（触发的判据清单）",
                "收窄前须判别力回测：最小集须仍检出该样本注入的红形态（全量 gate 结果作 oracle）",
                "判别力等价（最小集检出 == 全量检出）才可用最小集；否则维持全量",
            ],
            "checkpoint": "人核查：判别力回测的 oracle 是否真是全量 gate、guard_scope 是否覆盖注入缺陷；不核查'要不要收窄'",
            "escalate_if": "判别力回测出现不一致（最小集检出≠全量）且无法定位是 scope 漏配还是判据失效",
            "status": "resolved",
            "resolution": "机制判定：先建 guard_scope 声明 + 判别力回测证据；未过回测前默认全量（fail-safe）。人只核查证据。",
        })
    # 2) 吸收审计的承重浅吸收（本轮实际待决：补落地 vs 降级背景级）
    ap = _eng("archive/.absorption-audit.json")
    if ap.exists():
        try:
            d = json.loads(ap.read_text(encoding="utf-8"))
            for s in d.get("systems") or []:
                for sub in s.get("shallow_gaps") or []:
                    pending.append({
                        "id": "DEC-ABSORB-" + s["name"] + "-" + sub,
                        "question": "承重子机理 %s/%s 浅吸收（L2），补落地到 L3+ 还是降级为背景级" %
                                    (s["name"], sub),
                        "impact": "medium",
                        "default_action": "保持承重判定（不降级为背景级），登记为待补落地缺口",
                        "decision_basis": [
                            "承重性由 A2 分级规则判定（是否承载本仓核心能力）",
                            "补落地成本：需脚本载体+判据+元门禁（L2→L3→L4）",
                            "降级理由须可核查：该机理是否真不承重（影响面证据）",
                        ],
                        "checkpoint": "人核查：承重性判定是否漏考虑、降级理由是否成立；不决策补不补",
                        "escalate_if": "补落地成本与承重收益冲突且无客观判据（价值取舍）",
                        "status": "resolved",
                        "resolution": "机制判定：维持承重+登记缺口（fail-safe 不掩盖浅吸收）；"
                                      "落地由 deep_absorption D1-D5 推进，缺口消失后本项自动不再探测；人只核查分级。",
                    })
        except Exception:
            pass
    return pending


def _specimens_guard_scope():
    """派生 specimens 样本的 guard_scope 证据（判别力回测的可核查输入）。

    每个样本已有 `criterion` 字段（它验证的判据）——这就是最小判据集的现成来源，
    不必新造声明。收窄与否由"最小集是否仍检出注入缺陷"的判别力回测判定；
    本读数只提供可核查证据，不改变默认行为（默认仍全量，fail-safe）。
    """
    d = _load("archive/.specimens.json", {}) or {}
    sp = d.get("specimens") or []
    def is_retired(x):
        r = x.get("retired")
        if isinstance(r, bool):
            return r
        if isinstance(r, dict):
            return bool(r.get("at"))
        return False
    active = [x for x in sp if not is_retired(x)]
    by_crit = {}
    for x in active:
        c = x.get("criterion") or "UNDECLARED"
        by_crit.setdefault(c, []).append(x.get("id"))
    return {
        "n_active": len(active),
        "n_criteria_scoped": len(by_crit),
        "undeclared_scope": by_crit.get("UNDECLARED", []),
        "sample_to_criterion": {x.get("id"): x.get("criterion") for x in active},
        "criterion_to_samples": by_crit,
        "note": "每样本已声明 criterion=最小判据集；判别力回测须证'最小集检出==全量检出'，未证前默认全量",
    }


def build(root=None):
    items = _collect_pending()
    return {
        "schema": 1, "role": "state",
        "why": "R324 决策收束：任何待决都有默认安全行为+可复算依据+核查点，人只核查不决策",
        "protocol": {
            "elements": list(REQUIRED),
            "states": list(STATES),
            "invariant": "pending 缺默认行为=伪阻断判红；人只在核查点/升级触发出现；默认行为须 fail-safe",
            "boundary": "不替人做价值取舍（E5）；真冲突走 escalated 且附建议默认，人核查/推翻非从零决策",
            "borrowed_from": "obs_disposition 五态生命周期（active/accept/resolve/waive/close）迁移到决策域",
        },
        "items": items,
        "guard_scope_evidence": _specimens_guard_scope(),
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    for k in ("elements", "states", "invariant", "boundary"):
        if not proto.get(k):
            errors.append("决策收束协议缺 %s" % k)
    items = plan.get("items") or []
    for it in items:
        iid = it.get("id", "?")
        for k in REQUIRED:
            if not it.get(k):
                errors.append("决策 %s 缺收束要素 %s（挂起=伪阻断）" % (iid, k))
        if it.get("status") not in STATES:
            errors.append("决策 %s 收束态非法：%s" % (iid, it.get("status")))
        # 默认行为 fail-safe 检查（高影响面必须含保守词）
        da = str(it.get("default_action") or "")
        if it.get("impact") == "high" and not any(h in da for h in FAIL_SAFE_HINTS):
            errors.append("决策 %s 高影响面默认行为非 fail-safe：%s" % (iid, da[:60]))
        # 核查点必须明确"核查什么"而非"要不要做"
        cp = str(it.get("checkpoint") or "")
        if cp and not any(h in cp for h in ("核查", "验证", "证据", "真伪")):
            warnings.append("决策 %s 核查点未指明核查对象（可能退化成决策）" % iid)
        if it.get("status") == "escalated":
            if not it.get("default_action") or not it.get("checkpoint"):
                errors.append("决策 %s escalated 却无建议默认/核查点（裸抛给人）" % iid)
    if not items:
        warnings.append("当前无待决事项（收束册空，正常；有新决策须自动探测登记）")
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = {
        "protocol": {"elements": list(REQUIRED), "states": list(STATES),
                     "invariant": "i", "boundary": "b"},
        "items": [{"id": "D1", "question": "q", "impact": "high",
                   "default_action": "保持全量，不降级", "decision_basis": ["e"],
                   "checkpoint": "人核查证据真伪", "escalate_if": "conflict",
                   "status": "resolved"}],
    }
    rep(not validate(base)[0], "正例 0 error")
    p = json.loads(json.dumps(base)); p["items"][0]["default_action"] = ""
    rep(any("默认行为" in x for x in validate(p)[0]), "负例 缺默认行为被抓（伪阻断）")
    p = json.loads(json.dumps(base)); p["items"][0]["default_action"] = "直接收窄减少覆盖"
    rep(any("fail-safe" in x for x in validate(p)[0]), "负例 高影响面非fail-safe被抓")
    p = json.loads(json.dumps(base)); p["items"][0]["status"] = "escalated"
    p["items"][0]["default_action"] = ""
    rep(any("裸抛" in x for x in validate(p)[0]), "负例 escalated无默认被抓")
    p = json.loads(json.dumps(base)); p["items"][0]["status"] = "pending"
    rep(any("收束态非法" in x for x in validate(p)[0]), "负例 非法收束态被抓")
    p = json.loads(json.dumps(base)); p["items"][0]["checkpoint"] = "要不要收窄"
    rep(any("核查点" in x for x in validate(p)[1]), "负例 核查点退化成决策报WARN")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(_eng(OUT_REL).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("决策收束册未生成：须 python scripts/decision_closure.py --write")
        rows.append({"item": "DC", "level": "体检位", "doc": "未生成",
                     "guard": "WARN", "note": "缺 archive/.decision-closure.json"})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    if cur.get("src_hash") != _src_hash():
        errors.append("决策收束册陈旧：src_hash 不等于现行输入源（须 --write 重收束）")
    items = cur.get("items") or []
    resolved = sum(1 for x in items if x.get("status") == "resolved")
    esc = sum(1 for x in items if x.get("status") == "escalated")
    rows.append({"item": "DC", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（缺默认行为/非fail-safe/escalated裸抛/态非法）",
                 "note": "待决 %d；已收束 %d；升级给人 %d（须附默认+核查点）；人只核查不决策"
                         % (len(items), resolved, esc)})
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
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("决策收束：%d 项待决；err=%d warn=%d" % (len(d["items"]), len(e), len(w)))
        for it in d["items"]:
            print("  %-40s %-9s %s" % (it["id"][:40], it.get("status"), it.get("default_action", "")[:45]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
