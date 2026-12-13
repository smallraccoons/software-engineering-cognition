#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务自动排序 / 自裁分类机制（R228）

问题量（bootstrap.py:75 明写「不自动的部分：裁定、取舍、优先级」）：
    历轮把「要不要做某任务 / 谁来裁定」逐次推回用户，形成在场依赖。
    用户跨轮常驻修正（R225）：有机制/判例可依即按第一性自裁并记录，供后续实践回验；
    只有「无判据依照、且无第一性推荐的业务方向问题」才让用户决策。

本脚本把这条裁定规则从「每次临时判断」提升为「可复算的自动分类与排序」：

分类（classify）：
  done : 存在 verified=true 的证据证明任务目标已达成（如 API 实证 PR 已 merged）。
         —— 关键：一个曾被标为 ask 的任务，一旦出现「完成证据」，必须自动改判 done，
            不得再问用户（这就是 catalog PR #22388 的教训：问之前先查证据）。
  ask  : is_business_direction=true 且 has_precedent=false（无判据、无推荐的业务方向），
         或 is_external_irreversible=true 且 has_precedent=false 且无完成证据。
  auto : 其余——有机制/判例可依，或有可机判的完成/失败条件，按第一性自裁并记录。

排序（sort_plan）：done(关陈旧问) → auto_ready → auto_blocked(依赖未满足) → ask(批量一次问)。

诚实边界：
  - 不自动执行外部不可逆动作（发包/PR/改 profile）——即使判 auto，也只产出决策记录与载荷，
    执行仍受各域硬边界约束（u3-harness-claim / 多用户协议）。
  - 完成证据须带 source（可复算锚点：cmd: / url: / file:），无 source 的 claim 不计入 done。
  - selftest 全为纯函数，不联网、不写盘。

CLI:
  --queue <json>    任务队列（list of task）；缺省 archive/governance/task-queue.json
  --json            JSON 输出排序计划
  --selftest        纯函数自证
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUEUE = ROOT / "archive" / "governance" / "task-queue.json"

# 分类优先级常量（数值越小越靠前）
ORDER = {"done": 0, "auto": 1, "ask": 2}


def _verified_done_evidence(task):
    """返回证明「已完成」的可信证据；无 source 的 claim 不算（诚实边界）。"""
    out = []
    for ev in task.get("evidence") or []:
        if not isinstance(ev, dict):
            continue
        if ev.get("verified") is True and ev.get("proves") == "complete" and ev.get("source"):
            out.append(ev)
    return out


def classify(task):
    """按 R225 裁定规则把单任务分为 done / auto / ask。

    返回 dict: {id, cls, reason, evidence}
    """
    tid = task.get("id", "?")
    done_ev = _verified_done_evidence(task)

    # 1) 完成证据优先：曾标 ask 但证据已证完成的，改判 done（防陈旧提问）
    if done_ev:
        return {
            "id": tid,
            "cls": "done",
            "reason": "完成证据已实证（%s），按证据自动关闭，不再请求裁定" % done_ev[0].get("source"),
            "evidence": done_ev[0].get("source"),
        }

    has_precedent = bool(task.get("has_precedent") or task.get("mechanism"))
    business = bool(task.get("is_business_direction"))
    external = bool(task.get("is_external_irreversible"))

    # 2) 无判据、无推荐的业务方向问题 → ask
    if business and not has_precedent:
        return {
            "id": tid,
            "cls": "ask",
            "reason": "无判据依照且无第一性推荐的业务方向问题（R225 唯一上报类）",
            "evidence": None,
        }

    # 3) 外部不可逆且无判例、且无完成证据 → ask（公开动作判断权留人）
    if external and not has_precedent:
        return {
            "id": tid,
            "cls": "ask",
            "reason": "外部不可逆动作且无判例可依，判断权留人",
            "evidence": None,
        }

    # 4) 其余：有机制/判例或可机判 → 自裁并记录
    basis = task.get("mechanism") or task.get("precedent") or "可机判的完成/失败条件"
    return {
        "id": tid,
        "cls": "auto",
        "reason": "有机制/判例可依（%s），按第一性自裁并记录供实践回验" % basis,
        "evidence": None,
    }


def _deps_satisfied(task, done_ids):
    """依赖是否已全部落入 done 集合。"""
    deps = task.get("deps") or []
    return all(d in done_ids for d in deps)


def sort_plan(tasks):
    """产出排序计划：done → auto_ready → auto_blocked → ask。

    每个任务附 classify 结果 + ready 状态；auto 项产出 decision_record 供回验。
    """
    classified = [dict(classify(t), task=t) for t in tasks]
    done_ids = {c["id"] for c in classified if c["cls"] == "done"}

    for c in classified:
        t = c["task"]
        c["ready"] = True if c["cls"] in ("done", "ask") else _deps_satisfied(t, done_ids)
        c["subject"] = t.get("subject", "")
        c["subcls"] = (
            "auto_ready" if c["cls"] == "auto" and c["ready"]
            else "auto_blocked" if c["cls"] == "auto"
            else c["cls"]
        )
        # 自裁记录：有判例即记录依据 + 回验条件（R225「自裁必须记录供实践验证」）
        if c["cls"] == "auto":
            c["decision_record"] = {
                "id": c["id"],
                "basis": c["reason"],
                "revisit_if": t.get("revisit_if") or "下一轮门禁/回归复验自裁结论",
                "revert": t.get("revert") or "见任务载荷对应回退锚点",
            }

    rank = {"done": 0, "auto_ready": 1, "auto_blocked": 2, "ask": 3}
    classified.sort(key=lambda c: (rank.get(c["subcls"], 9), str(c["id"])))
    return classified


def _selftest():
    checks = []

    def rep(cond, name, detail=""):
        checks.append(bool(cond))
        print(("PASS" if cond else "FAIL"), name, ("| " + detail) if detail else "")

    # S1: 曾标 ask 的 PR 任务出现「已 merged」实证 → 改判 done（核心回归）
    pr = {
        "id": "56", "subject": "catalog PR", "is_external_irreversible": True,
        "is_business_direction": False, "has_precedent": False,
        "evidence": [{"verified": True, "proves": "complete",
                      "source": "api:GET /repos/awesome-dsh-plugin/awesome-dsh-plugin/pulls/22388 merged_at=2026-12-11T16:24:36Z"}],
    }
    c = classify(pr)
    rep(c["cls"] == "done", "S1 PR实证merged→done（不再问用户）", c["cls"])

    # S2: 无 source 的完成 claim 不算 done，回落 ask
    pr2 = dict(pr, evidence=[{"verified": True, "proves": "complete"}])
    c2 = classify(pr2)
    rep(c2["cls"] == "ask", "S2 无source的完成claim不伪造done", c2["cls"])

    # S3: 有机制的机制类任务 → auto
    mech = {"id": "33", "subject": "now()提级", "mechanism": "母规则:判据只依赖已发生事件", "deps": []}
    c3 = classify(mech)
    rep(c3["cls"] == "auto", "S3 有机制→auto自裁", c3["cls"])

    # S4: 无判据业务方向 → ask
    biz = {"id": "X", "subject": "选哪个市场定位", "is_business_direction": True, "has_precedent": False}
    c4 = classify(biz)
    rep(c4["cls"] == "ask", "S4 无判据业务方向→ask", c4["cls"])

    # S5: 排序 done → auto_ready → auto_blocked → ask
    tasks = [
        {"id": "ask1", "subject": "ask", "is_business_direction": True},
        {"id": "auto_dep", "subject": "blocked", "mechanism": "m", "deps": ["missing"]},
        {"id": "auto_ok", "subject": "ready", "mechanism": "m", "deps": []},
        pr,
    ]
    plan = sort_plan(tasks)
    seq = [c["subcls"] for c in plan]
    ok = seq == ["done", "auto_ready", "auto_blocked", "ask"]
    rep(ok, "S5 排序done→auto_ready→auto_blocked→ask", str(seq))

    # S6: auto 项带 decision_record 且含 revisit_if/revert
    rec = next(c["decision_record"] for c in plan if c["cls"] == "auto")
    rep(bool(rec.get("revisit_if") and rec.get("revert")), "S6 自裁记录含回验与回退")

    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def main():
    ap = argparse.ArgumentParser(description="任务自动排序 / 自裁分类（R228）")
    ap.add_argument("--queue", default=str(DEFAULT_QUEUE))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    qp = Path(args.queue).expanduser().resolve()
    if not qp.exists():
        print("队列文件不存在：%s" % qp, file=sys.stderr)
        return 2
    tasks = json.loads(qp.read_text(encoding="utf-8"))
    if isinstance(tasks, dict):
        tasks = tasks.get("tasks") or []

    plan = sort_plan(tasks)
    summary = {
        "n": len(plan),
        "n_done": sum(1 for c in plan if c["cls"] == "done"),
        "n_auto": sum(1 for c in plan if c["cls"] == "auto"),
        "n_ask": sum(1 for c in plan if c["cls"] == "ask"),
        "ask_ids": [c["id"] for c in plan if c["cls"] == "ask"],
        "done_ids": [c["id"] for c in plan if c["cls"] == "done"],
    }
    if args.json:
        print(json.dumps({"summary": summary, "plan": [
            {k: v for k, v in c.items() if k != "task"} for c in plan
        ]}, ensure_ascii=False, indent=2))
    else:
        print("任务自动排序：%d 项 | done=%d auto=%d ask=%d" %
              (summary["n"], summary["n_done"], summary["n_auto"], summary["n_ask"]))
        for c in plan:
            print("  [%s] %s %s — %s" %
                  (c.get("subcls", c["cls"]), c["id"], c.get("subject", ""), c.get("reason", "")))
        if summary["ask_ids"]:
            print("需用户裁定（一次问）：%s" % ", ".join(summary["ask_ids"]))
    # 零 ask 是常态目标；有 ask 仅因真无判据，不判红（诚实观测面）
    return 0


if __name__ == "__main__":
    sys.exit(main())
