#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""practice_reflow.py — 实践回流闭环审计（R474 · SOP 123 推广 · 实践认知飞轮）

第一性（把自反闭环三态从「轮次工作」推广到「实践产生的实践认知」）：
  reflexivity_closure 审轮次工作认知回流（Rxxx → 台账三态）。实践产生的实践
  认知另有两条回流通道，同样须闭合「实践→认知→再实践」飞轮：
    ① PIL/PR 通道（practice_loop）：decide 强制 cognition_ref 或 no_new_cognition_reason；
    ② 收割通道（harvest）：工作日志教训被收割进队列，须「落位」（落产生层），
       未落位＝收割了却未回流（飞轮断点·H1 未落位即此）。
  任一通道的实践认知「产生/收割了却未回流」而无人看见，飞轮即死停（死骨架）。

修复（把三态纪律推广到实践认知·非实例·惠及所有未来实践）：
  PR 通道三态：reflowed（cognition_ref 真台账）/ declared（no_new_cognition_reason）/ gap（皆无）
  收割通道两态：landed（landing 含≥1 个非 pending-rule 落位形态·已落位）/ pending（无真实载体·待落位欠账）。
  R494 口径单源：pending-rule 占位是「说了要建」不是「建了」（harvest.py R178 :522-524 明文禁止），
  旧口径「landing 非空＝landed」把 122 条占位误计已落位、闭合率虚高 ~15pp（44.6% vs 29.7%）且每轮进螺旋报告。
  审计报各通道闭合率＋欠账候选，接入螺旋每轮被消费（脱死骨架）。

数据源（复用既有·不新造真相源）：practice-loop.jsonl（decision 事件）/ harvest-queue.json（entries[].landing）。
fail-safe：任一数据源不可读诚实标该通道 ok=False，不假称已审计、不伪造。
纯函数 evaluate_pr_text/evaluate_harvest_text 可单测；判别案锚定「产生了却未回流」回归。
"""
import json
import sys
from pathlib import Path

from harvest import _landing_forms  # R494 口径单源：R178 落位形态判定唯一实现（harvest.py:184-185「形态判定只保留一处实现」）；harvest 不依赖本模块，无循环导入

_SCRIPTS = Path(__file__).resolve().parent
_ENG = _SCRIPTS.parent


def _read(root, rel):
    """读数据源文件（fail-closed：不可读抛错·由 evaluate 捕获诚实标）。"""
    p = Path(root) / rel if root else _ENG / rel
    return p.read_text(encoding="utf-8", errors="replace")


def evaluate_pr_text(text):
    """纯函数：practice-loop.jsonl 文本 → PR 通道三态（可单测·不依赖文件系统）。

    三态：reflowed（cognition_ref）/ declared（no_new_cognition_reason）/ gap（皆无）。
    仅计 decision 事件（intake/delivery 是过程态·不计）。
    返回 pr_total/reflowed/declared/gaps/closure_rate/gap_ids。
    """
    reflowed = declared = gap = 0
    gap_ids = []
    total = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        if not isinstance(e, dict) or e.get("event") != "decision":
            continue
        total += 1
        cr = str(e.get("cognition_ref") or "").strip()
        nn = str(e.get("no_new_cognition_reason") or "").strip()
        if cr:
            reflowed += 1
        elif nn:
            declared += 1
        else:
            gap += 1
            gap_ids.append(e.get("id"))
    closed = reflowed + declared
    return {
        "pr_total": total,
        "pr_reflowed": reflowed,
        "pr_declared": declared,
        "pr_gaps": gap,
        "pr_closure_rate": round(closed / total, 3) if total else 0.0,
        "pr_gap_ids": gap_ids,
    }


def evaluate_harvest_text(text):
    """纯函数：harvest-queue.json 文本 → 收割通道落位状态（可单测·不依赖文件系统）。

    两态：landed（landing 含≥1 个非 pending-rule 形态·已落位）/ pending（无真实载体·待落位欠账）。
    R494 口径单源：复用 harvest._landing_forms（R178 pending-rule 不计载体）；null 与
    pending-rule 同计 pending。纯函数层不做指针解析——bad_ids 守恒（R151）属 harvest H1 文件系统层。
    返回 harvest_total/landed/pending/closure_rate/pending_ids。
    """
    try:
        d = json.loads(text)
    except Exception:
        return {"harvest_total": 0, "harvest_landed": 0, "harvest_pending": 0,
                "harvest_unlanded_by_status": {}, "harvest_closure_rate": 0.0,
                "harvest_pending_ids": []}
    if isinstance(d, dict):
        entries = d.get("entries") or []
    elif isinstance(d, list):
        entries = d
    else:
        entries = []
    landed = pending = 0
    pending_ids = []
    unlanded_by_status = {}
    for it in entries:
        if not isinstance(it, dict):
            continue
        # R494 口径单源：_landing_forms 非空＝含真实载体（pending-rule 占位不计·R178）。
        # 旧口径「landing 非空」把占位误计已落位（122 条·闭合率虚高 ~15pp·每轮进螺旋报告）。
        if _landing_forms(it, frozenset()):
            landed += 1
        else:
            pending += 1
            st = str(it.get("status") or "?")
            unlanded_by_status[st] = unlanded_by_status.get(st, 0) + 1
            pending_ids.append(it.get("id"))
    total = landed + pending
    return {
        "harvest_total": total,
        "harvest_landed": landed,
        "harvest_pending": pending,
        "harvest_unlanded_by_status": unlanded_by_status,
        "harvest_closure_rate": round(landed / total, 3) if total else 0.0,
        "harvest_pending_ids": pending_ids,
    }


def evaluate(root=None, recent_window=10):
    """审计入口：读两数据源 → 各通道审计 → fail-safe 汇总。

    任一数据源不可读，该通道 ok=False（诚实标），另一通道不受影响。
    ok＝两通道均可读（审计跑成）；缺口/欠账是发现（findings）非失败（failures）。
    """
    root = str(root) if root else None
    rep = {}
    # PR 通道
    try:
        rep.update(evaluate_pr_text(_read(root, "archive/governance/practice-loop.jsonl")))
        rep["pr_ok"] = True
    except Exception as exc:
        rep["pr_ok"] = False
        rep["pr_error"] = repr(exc)[:160]
    # 收割通道
    try:
        rep.update(evaluate_harvest_text(_read(root, "references/harvest-queue.json")))
        rep["harvest_ok"] = True
    except Exception as exc:
        rep["harvest_ok"] = False
        rep["harvest_error"] = repr(exc)[:160]
    # 汇总飞轮（两通道均可读时）
    if rep.get("pr_ok") and rep.get("harvest_ok"):
        pr_total = rep.get("pr_total", 0)
        hv_total = rep.get("harvest_total", 0)
        closed = (rep.get("pr_reflowed", 0) + rep.get("pr_declared", 0)
                  + rep.get("harvest_landed", 0))
        total = pr_total + hv_total
        rep["flywheel_total"] = total
        rep["flywheel_closed"] = closed
        rep["flywheel_rate"] = round(closed / total, 3) if total else 0.0
    rep["ok"] = bool(rep.get("pr_ok") and rep.get("harvest_ok"))
    # 近期欠账候选
    pg = rep.get("pr_gap_ids") or []
    hp = rep.get("harvest_pending_ids") or []
    rep["recent_pr_gaps"] = pg[-recent_window:] if pg else []
    rep["recent_harvest_pending"] = hp[-recent_window:] if hp else []
    return rep


def format_view(rep):
    """人读视图。"""
    if not rep.get("ok"):
        errs = []
        if not rep.get("pr_ok"):
            errs.append("PR 通道:%s" % rep.get("pr_error"))
        if not rep.get("harvest_ok"):
            errs.append("收割通道:%s" % rep.get("harvest_error"))
        return "实践回流审计：不可用（%s）" % "；".join(errs)
    lines = [
        "实践回流审计（practice_reflow · SOP 123 推广·实践认知飞轮）",
        "  PR 通道：总 %d · 已回流 %d · 已声明 %d · 缺口 %d · 闭合 %.1f%%" % (
            rep["pr_total"], rep["pr_reflowed"], rep["pr_declared"], rep["pr_gaps"],
            rep["pr_closure_rate"] * 100),
        "  收割通道：总 %d · 已落位 %d · 未落位 %d · 落位率 %.1f%%" % (
            rep["harvest_total"], rep["harvest_landed"], rep["harvest_pending"],
            rep["harvest_closure_rate"] * 100),
        "    未落位 status 分布：%s（含基线/退役存量·可行动欠账以 harvest.py H1 为准·本审计只报落位可见性）" % (
            "、".join("%s %d" % (k, v) for k, v in sorted(
                (rep.get("harvest_unlanded_by_status") or {}).items(),
                key=lambda kv: -kv[1])) or "?"),
        "  飞轮闭合：实践认知 %d 条·已回流/落位 %d · 闭合率 %.1f%%" % (
            rep.get("flywheel_total", 0), rep.get("flywheel_closed", 0),
            rep.get("flywheel_rate", 0) * 100),
    ]
    if rep.get("recent_pr_gaps"):
        lines.append("  PR 近期缺口（候选·须补认知或声明）：%s" % rep["recent_pr_gaps"])
    if rep.get("recent_harvest_pending"):
        lines.append("  收割近期待落位（候选·须落位产生层）：%s" % rep["recent_harvest_pending"])
    return "\n".join(lines)


def selftest():
    """判别案：锚定「产生/收割了却未回流」回归（无判别力＝未修）。"""
    results = []

    def check(cond, msg):
        results.append((bool(cond), msg))

    # 案1：PR 有 cognition_ref → reflowed（正例·不误报）
    t1 = json.dumps({"event": "decision", "id": "PR-1", "decision": "accepted",
                     "cognition_ref": "C-100"}) + "\n"
    r1 = evaluate_pr_text(t1)
    check(r1["pr_reflowed"] == 1 and r1["pr_gaps"] == 0,
          "PR 有 cognition_ref 判 reflowed·不误报")

    # 案2：PR 有 no_new_cognition_reason → declared（豁免路径有效）
    t2 = json.dumps({"event": "decision", "id": "PR-2", "decision": "accepted",
                     "no_new_cognition_reason": "纯执行"}) + "\n"
    r2 = evaluate_pr_text(t2)
    check(r2["pr_declared"] == 1 and r2["pr_gaps"] == 0,
          "PR 显式声明判 declared·豁免路径有效")

    # 案3（判别力核心）：PR 皆无 → gap（产生了却未回流必被抓）
    t3 = json.dumps({"event": "decision", "id": "PR-3", "decision": "accepted"}) + "\n"
    r3 = evaluate_pr_text(t3)
    check(r3["pr_gaps"] == 1 and r3["pr_closure_rate"] == 0.0,
          "PR 无认知无声明判 gap·判别力核心（静默漏掉必被抓）")

    # 案4：仅 decision 事件计（intake/delivery 过程态不计）
    t4 = json.dumps({"event": "intake", "id": "PR-4"}) + "\n" + t3
    r4 = evaluate_pr_text(t4)
    check(r4["pr_total"] == 1, "仅 decision 事件计·intake/delivery 不计")

    # 案5（R494 判别力·负例）：pending-rule 占位须判 pending——旧口径「非空＝landed」下
    # 本条不开火（H-2 被误计 landed），修后开火；真实形态仍判 landed·空判 pending。
    h1 = json.dumps({"entries": [{"id": "H-1", "landing": "scripts/x.py"},
                                 {"id": "H-2", "landing": "pending-rule:fam:口径@2099-01-01"},
                                 {"id": "H-5", "landing": ""}]})
    rh1 = evaluate_harvest_text(h1)
    check(rh1["harvest_landed"] == 1 and rh1["harvest_pending"] == 2,
          "R494 判别案：真实形态判 landed·pending-rule 占位判 pending（旧口径误计 H-2＝负例不开火）")

    # 案6（判别力）：收割全未落位 → pending 欠账显形
    h2 = json.dumps({"entries": [{"id": "H-3", "landing": ""},
                                 {"id": "H-4", "landing": None}]})
    rh2 = evaluate_harvest_text(h2)
    check(rh2["harvest_pending"] == 2 and rh2["harvest_closure_rate"] == 0.0,
          "收割全未落位判 pending·欠账显形（判别力）")

    # 案7：坏数据不崩·fail-safe
    rh3 = evaluate_harvest_text("not json{{{")
    check(rh3["harvest_total"] == 0, "收割坏 JSON 不崩·返回空")
    rp = evaluate_pr_text("{{{坏行\n")
    check(rp["pr_total"] == 0, "PR 坏行不崩·跳过")

    # 案9：未落位 status 分解（诚实呈现 baseline/retired/open·不混淆 harvest.py H1）
    h4 = json.dumps({"entries": [
        {"id": "H-a", "landing": "", "status": "open"},
        {"id": "H-b", "landing": "", "status": "baseline"},
        {"id": "H-c", "landing": "", "status": "open"}]})
    rh4 = evaluate_harvest_text(h4)
    check(rh4["harvest_unlanded_by_status"] == {"open": 2, "baseline": 1},
          "未落位 status 分解正确（open 2/baseline 1）")

    n_pass = sum(1 for c, _ in results if c)
    for c, msg in results:
        print(("PASS" if c else "FAIL"), msg)
    print("practice_reflow selftest: %d/%d %s"
          % (n_pass, len(results), "ALL PASS" if n_pass == len(results) else "FAIL"))
    return n_pass == len(results)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="实践回流闭环审计（实践认知飞轮·SOP 123 推广）")
    ap.add_argument("--root", default=None, help="状态根（缺省引擎目录）")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--selftest", action="store_true", help="判别案")
    ap.add_argument("--window", type=int, default=10, help="近期欠账窗口")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    rep = evaluate(a.root, recent_window=a.window)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print(format_view(rep))


if __name__ == "__main__":
    main()