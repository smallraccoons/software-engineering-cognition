#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""决策收束机制（R230）：把 done/auto/ask 三态细化为可复算的动作分级。

问题量（用户 2026-12-12 补充第 3 条）：task_priority 的三态把「有判例」
与「无判据」之间所有情形压成 auto，又把「外部不可逆」与「业务方向」
压成 ask，粒度太粗，导致真正需要人介入的问题没有被收束到最小。

第一性划分（两轴，不新增第六类生长）：
  A 可逆性：改动是否可在本地无外部痕迹地回退。
  B 证据充分度：mechanism(母规则/产生层判据) > precedent(判例) > none。
  C 外部性：local / shared / public（public 含发包、PR、改宿主 profile）。
  D 价值判断：是否必须用人对目标本身取舍（不是执行细节）。

动作分级（互斥，优先级自上而下）：
  done           完成证据已实证 → 直接关闭，不再问（R228 核心回归）。
  execute        本地 + 可逆 + mechanism + 无价值判断 → 直接执行。
  execute_record 本地 + 可逆 + precedent（或全局影响面）→ 执行并强记录回验/回退。
  prepare_only   shared/public 或不可逆，即使有判据 → 只产载荷，不执行
                 （判断权留人，但不是「提问」，人只需审载荷）。
  observe        无判据、低影响、非价值判断 → 只登记观测，不改系统。
  ask            价值判断 且 无判例/无第一性推荐 → 唯一需人决策类，批量上报。
  defer          ask 超出当轮 ask 预算 → 顺延，不伪造决策。

收束率：ask_ratio = ask / (n - n_done)，auto_ratio = (execute + execute_record) / (n - n_done)。
目标不是「零 ask」，而是「ask 只含真价值判断」；降低 ask_ratio 靠证据升级，不靠压绿。

边界：
  - 不执行任何动作；本模块只产出决策与载荷描述，执行归各域硬边界。
  - 无 source 的完成证据不判 done（继承 task_priority 诚实边界）。
  - selftest 纯函数，不联网不写盘。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import ENGINE_ROOT as _ENGINE_ROOT  # noqa: E402,F401（SS/R161：引擎资产只从引擎解析）

ENG = _ENGINE_ROOT
DEFAULT_QUEUE = ENG / "archive" / "governance" / "task-queue.json"

# 动作分级排序（越靠前越优先）
RANK = {
    "done": 0, "execute": 1, "execute_record": 2, "prepare_only": 3,
    "observe": 4, "ask": 5, "defer": 6,
}
ASK_ACTIONS = ("ask", "defer")
AUTO_ACTIONS = ("execute", "execute_record")


def _done_evidence(task):
    for ev in task.get("evidence") or []:
        if (isinstance(ev, dict) and ev.get("verified") is True
                and ev.get("proves") == "complete" and ev.get("source")):
            return ev
    return None


def _evidence_level(task):
    """证据充分度必须是可复算凭据，不是自报标签（R230 独立审视阻断项）。

    反例：`mechanism="x"` 可把价值判断 ask 改成 execute ⇒ 判据量(标签)与缺陷量
    (真实可回验机制)错配。故 mechanism 须带 mechanism_source（file:/cmd:/api:）。
    """
    label = task.get("mechanism") or task.get("mother_rule")
    if label:
        src = str(task.get("mechanism_source") or "")
        if src.startswith(("file:", "cmd:", "api:")):
            return "mechanism"
        return "none"  # 自报标签不算证据，降为观测/ask，不伪造自动执行
    if task.get("has_precedent") or task.get("precedent"):
        return "precedent"
    return "none"


def _externality(task):
    if task.get("is_external_irreversible") or task.get("externality") == "public":
        return "public"
    if task.get("externality") == "shared" or task.get("shared"):
        return "shared"
    return "local"


def decide(task, ask_budget=None):
    """单任务决策：返回 {id, action, basis, record}。ask_budget 只影响 ask→defer。"""
    tid = task.get("id", "?")
    ev = _done_evidence(task)
    if ev:
        return {"id": tid, "action": "done",
                "basis": "完成证据实证（%s），关闭而非提问" % ev["source"],
                "record": {"source": ev["source"]}}

    level = _evidence_level(task)
    ext = _externality(task)
    reversible = task.get("reversible")
    if reversible is None:
        reversible = ext == "local"  # 外部动作默认不可逆，除非显式声明
    value_judgment = bool(task.get("is_business_direction") or task.get("value_judgment"))
    impact = task.get("impact") or "local"

    # 价值判断且无判据 → 唯一 ask 类（预算外 defer）
    if value_judgment and level == "none":
        action = "ask"
        if ask_budget is not None and ask_budget <= 0:
            action = "defer"
        return {"id": tid, "action": action,
                "basis": "价值判断且无判据/第一性推荐（R225 唯一上报类）" if action == "ask"
                         else "ask 超当轮预算，顺延不伪造决策",
                "record": {"evidence_level": level, "externality": ext}}

    # 外部或不可逆：有判据也只产载荷，判断权留人，但不是「提问」
    if ext in ("shared", "public") or not reversible:
        return {"id": tid, "action": "prepare_only",
                "basis": "%s/可逆=%s：有判据亦只产载荷，外部动作判断权留人" % (ext, reversible),
                "record": {"externality": ext, "reversible": reversible,
                           "payload_required": True}}

    # 本地可逆：按证据分级执行
    if level == "mechanism":
        src = str(task.get("mechanism_source"))
        return {"id": tid, "action": "execute",
                "basis": "本地可逆且有可复算产生层机制（%s @ %s）" % (task.get("mechanism"), src),
                "record": {"evidence_level": "mechanism", "mechanism_source": src}}

    if level == "precedent" or impact == "global":
        return {"id": tid, "action": "execute_record",
                "basis": "本地可逆且有判例/全局影响面，执行并强记录回验与回退",
                "record": {"evidence_level": level, "impact": impact,
                           "revisit_if": task.get("revisit_if") or "下一轮门禁/回归复验",
                           "revert": task.get("revert") or "见任务载荷回退锚点"}}

    # 无判据但非价值判断、低影响 → 观测面，不改造系统
    return {"id": tid, "action": "observe",
            "basis": "无判据且非价值判断，降为观测面（不伪造 auto）",
            "record": {"evidence_level": "none", "impact": impact}}


def decide_plan(tasks, ask_budget=1):
    """批量决策：预算内 ask 保留，超预算 defer；输出收束率与排序计划。"""
    rows = []
    budget = ask_budget
    for t in tasks:
        d = decide(t, ask_budget=budget if t.get("is_business_direction") else None)
        if d["action"] == "ask":
            budget -= 1
        d["subject"] = t.get("subject", "")
        rows.append(d)
    rows.sort(key=lambda r: (RANK.get(r["action"], 9), str(r["id"])))

    active = [r for r in rows if r["action"] != "done"]
    n = len(active)
    n_ask = sum(1 for r in active if r["action"] in ASK_ACTIONS)
    n_auto = sum(1 for r in active if r["action"] in AUTO_ACTIONS)
    summary = {
        "n_total": len(rows),
        "n_done": len(rows) - n,
        "n_active": n,
        "n_execute": sum(1 for r in active if r["action"] == "execute"),
        "n_execute_record": sum(1 for r in active if r["action"] == "execute_record"),
        "n_prepare_only": sum(1 for r in active if r["action"] == "prepare_only"),
        "n_observe": sum(1 for r in active if r["action"] == "observe"),
        "n_ask": sum(1 for r in active if r["action"] == "ask"),
        "n_defer": sum(1 for r in active if r["action"] == "defer"),
        "ask_budget": ask_budget,
        # ask_ratio=本轮实际提问率；pending_human_ratio=含顺延的待人类判断率。
        # 二者必须分开：把 defer 混进 ask_ratio 会把「顺延」伪装成「已提问」，
        # 反过来把 defer 排除在待办外则会掩盖未收束的问题量。
        "ask_ratio": round(sum(1 for r in active if r["action"] == "ask") / n, 4) if n else 0.0,
        "pending_human_ratio": round(n_ask / n, 4) if n else 0.0,
        "auto_ratio": round(n_auto / n, 4) if n else 0.0,
    }
    return {"summary": summary, "plan": rows}


def _selftest():
    checks = []

    def rep(cond, name, detail=""):
        checks.append(bool(cond))
        print(("PASS" if cond else "FAIL"), name, ("| " + detail) if detail else "")

    base = {"id": "T", "subject": "t", "reversible": True}
    a = decide(dict(base, mechanism="母规则:判据只依赖已发生事件",
                    mechanism_source="file:scripts/decision_scope.py"))
    rep(a["action"] == "execute", "S1 本地可逆+机制→execute", a["action"])

    b = decide(dict(base, has_precedent=True))
    rep(b["action"] == "execute_record" and b["record"].get("revisit_if"),
        "S2 本地可逆+判例→execute_record含回验", b["action"])

    c = decide(dict(base, mechanism="m", is_external_irreversible=True))
    rep(c["action"] == "prepare_only" and c["record"].get("payload_required"),
        "S3 外部不可逆有判据→prepare_only（不再问用户）", c["action"])

    d = decide(dict(base, is_business_direction=True))
    rep(d["action"] == "ask", "S4 价值判断无判据→ask（唯一上报类）", d["action"])

    e = decide(dict(base, impact="single"))
    rep(e["action"] == "observe", "S5 无判据低影响→observe", e["action"])

    tasks = [dict(base, id="ask1", is_business_direction=True),
             dict(base, id="ask2", is_business_direction=True),
             dict(base, id="m", mechanism="m"),
             {"id": "PR", "is_external_irreversible": True,
              "evidence": [{"verified": True, "proves": "complete", "source": "api:x"}]}]
    plan = decide_plan(tasks, ask_budget=1)
    acts = {r["id"]: r["action"] for r in plan["plan"]}
    rep(acts["ask1"] == "ask" and acts["ask2"] == "defer",
        "S6 ask预算收束：第二个顺延", str(acts))
    rep(acts["PR"] == "done", "S7 完成证据优先→done")
    s = plan["summary"]
    rep(abs(s["ask_ratio"] - 1/3) < 1e-3
        and abs(s["pending_human_ratio"] - 2/3) < 1e-3 and s["n_done"] == 1,
        "S8 提问率与待人类率分口径", str((s["ask_ratio"], s["pending_human_ratio"])))

    no_src = decide({"id": "fake", "evidence": [
        {"verified": True, "proves": "complete"}]})
    rep(no_src["action"] != "done", "S9 无source完成claim不判done", no_src["action"])

    # S10（R230 独立审视阻断）：自报 mechanism 标签不得把价值判断伪降为执行
    fake_mech = decide(dict(base, id="fake-mech", is_business_direction=True,
                            mechanism="x"))
    rep(fake_mech["action"] == "ask", "S10 无凭据mechanism不能伪降ask",
        fake_mech["action"])
    real_mech = decide(dict(base, id="real-mech", mechanism="母规则",
                            mechanism_source="file:scripts/decision_scope.py"))
    rep(real_mech["action"] == "execute", "S11 带可复算source的mechanism可自裁",
        real_mech["action"])

    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def main():
    ap = argparse.ArgumentParser(description="决策收束：done/execute/execute_record/prepare_only/observe/ask/defer")
    ap.add_argument("--queue", default=str(DEFAULT_QUEUE))
    ap.add_argument("--ask-budget", type=int, default=1)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()

    p = Path(a.queue).expanduser().resolve()
    if not p.exists():
        print("队列不存在：%s" % p)
        return 2
    d = json.loads(p.read_text(encoding="utf-8"))
    tasks = d.get("tasks") if isinstance(d, dict) else d
    plan = decide_plan(tasks or [], ask_budget=a.ask_budget)
    if a.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        s = plan["summary"]
        print("决策收束：active=%d | execute=%d record=%d prepare=%d observe=%d ask=%d defer=%d | ask_ratio=%.3f auto_ratio=%.3f" %
              (s["n_active"], s["n_execute"], s["n_execute_record"], s["n_prepare_only"],
               s["n_observe"], s["n_ask"], s["n_defer"], s["ask_ratio"], s["auto_ratio"]))
        for r in plan["plan"]:
            print("  [%-15s] %s %s — %s" % (r["action"], r["id"], r["subject"], r["basis"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
