#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mode_router · R375 判域建议模板 v1（R379 正名：显式信号驱动的可解释规则查表）。

**名实边界（R379 审计整改）**：本模块**不会**从自然语言任务/日志自动抽取信号；输入必须由调用者
显式给出 signals 字典（cause_clarity/uncertainty/stakes/...），缺信号时默认审慎断并说明。
它不是黑箱 LLM 自动判域器，也不终裁价值。只配称「判域建议模板」——规则可查表、可解释、可回退。

输入处境信号，输出五模一观中的动作模式、注意力桶、触发理由与边界。用于新任务/机会的
初判建议；最终高风险/价值冲突仍由有权者决定。原则：先硬护栏→复盘到期→清晰熟练→可试复杂→断；
不确定或价值冲突默认偏审慎（断），不用漂亮分数伪装精确。
"""
from __future__ import annotations
import argparse
import json
import sys

modes = ("守", "用", "断", "探", "炼")
bucket_by_mode = {"守": "maintenance", "用": "maintenance", "炼": "support", "探": "explore", "断": "main_bet"}
next_by_mode = {
    "守": "先止血/回滚/保真值源；风险受控后再重新判域，不用日常琐事长期抢占主攻。",
    "用": "按可靠 playbook 快速执行并留验证收据；允许没有新认知产出，不凑台账。",
    "断": "开/复用重大判断案卷：列≥2备选、假设、反方、预测/触发、owner；未到期不冒充已校准。",
    "探": "写可证伪假设→最小安全实验/原型→观察→按kill/stop收束；探索预算独立且不超WIP。",
    "炼": "对照预测/假设与真实结果，提炼/修正模型、规则与优先级；必要时双环改目标/退役旧规则。",
}


def route(signals=None):
    s = signals if isinstance(signals, dict) else {}
    why = []
    # 1) 硬护栏优先：诚信/不可逆/扩散风险/混沌先止血。
    if s.get("integrity_breach") or s.get("irreversible_risk") or s.get("spreading_incident") or s.get("cause_clarity") == "chaotic":
        why = [k for k in ("integrity_breach", "irreversible_risk", "spreading_incident") if s.get(k)]
        if s.get("cause_clarity") == "chaotic": why.append("cause_clarity=chaotic")
        return _out("守", why, "硬护栏/不可逆/Chaotic 先守；止血后重新判域，不长期守势。", confidence="high")
    # 2) 到期复盘/重复意外：已有结果进入双环校准。
    if s.get("outcome_due") or s.get("repeat_surprise"):
        why = ["outcome_due" if s.get("outcome_due") else "repeat_surprise"]
        mode = "炼"
        note = "结果已出现/同类意外重复：先对照预测与假设；若错在目标/边界则双环，不是机械补规则。"
        return _out(mode, why, note, confidence="high")
    clarity, uncertainty = s.get("cause_clarity"), s.get("uncertainty")
    stakes, rev, novelty = s.get("stakes"), s.get("reversibility"), s.get("novelty")
    cheap, pressure = bool(s.get("experiment_cheap")), s.get("deadline_pressure") or "low"
    # 3) 清晰/熟悉/低风险/可逆→用。
    clear_safe = (clarity == "clear" and novelty == "familiar" and stakes == "low" and rev == "easy" and uncertainty in ("low", None))
    if clear_safe:
        return _out("用", ["cause_clear", "familiar", "low_stakes", "reversible"], "清晰、熟悉、低风险、可逆：走已有可靠 playbook，快执行；不为普通任务强写长案卷。", confidence="high")
    # 4) 复杂/高不确定且可便宜试→探；有紧迫时限/不可试则进断。
    exploratory = (cheap and pressure != "high" and (clarity == "complex" or uncertainty == "high") and stakes not in ("high",) and rev != "irreversible")
    if exploratory:
        why = ["experiment_cheap", "uncertainty=%s" % uncertainty if uncertainty else "cause_complex"]
        return _out("探", why, "未知可较便宜地试验，且非高不可逆风险：小步找模式让证据说话。", confidence="medium")
    # 5) 可分析但需要专业/高影响/新情境/价值冲突→断。
    why = []
    if stakes == "high": why.append("stakes=high")
    if rev in ("hard", "irreversible"): why.append("reversibility=%s" % rev)
    if clarity in ("analyzable", "complex"): why.append("cause_clarity=%s" % clarity)
    if novelty == "novel": why.append("novel")
    if s.get("values_conflict"): why.append("values_conflict")
    if uncertainty == "high" and not cheap: why.append("high_uncertainty_not_cheap_to_test")
    if why:
        return _out("断", why, "影响大/难逆/新情境/分析可帮助或价值冲突：进入刻意判断，权衡备选与反方；价值选择不机器代裁。", confidence="medium")
    # 6) 信息不足：保守建议断（说明缺信号），不伪装精确。
    return _out("断", ["insufficient_or_ambiguous_signals"], "信号不足或处于边界：默认偏审慎走判断案卷；若确认低风险可复用的清晰任务，请补齐信号后重判。", confidence="low")


def _out(mode, why, note, confidence):
    return {"mode": mode, "bucket": bucket_by_mode[mode], "why": why, "next": next_by_mode[mode],
            "confidence": confidence, "note": note,
            "tool_role": "判域建议模板",
            "requires_explicit_signals": True, "auto_extracts_signals": False,
            "boundary": "判域建议模板v1：只对调用者显式给出的信号做可解释规则查表，不自动抽取任务信号、不是黑箱LLM判域、不是自动终裁；高风险/价值/外部授权由有权者裁定。"}


def validate_result(r):
    errs = []
    if not isinstance(r, dict): return ["结果非对象"]
    if r.get("mode") not in modes: errs.append("mode 非法")
    if r.get("bucket") != bucket_by_mode.get(r.get("mode")): errs.append("bucket 与 mode 不一致")
    if not isinstance(r.get("why"), list) or not r.get("why"): errs.append("缺触发理由")
    if not str(r.get("next") or "").strip(): errs.append("缺下一步")
    if r.get("confidence") not in ("low", "medium", "high"): errs.append("confidence 仅定性")
    return errs


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    cases = [
        ({"integrity_breach": True, "cause_clarity": "clear", "stakes": "low", "reversibility": "easy"}, "守", "诚信红线压过一切"),
        ({"cause_clarity": "chaotic", "stakes": "high"}, "守", "Chaotic先止血"),
        ({"outcome_due": True, "cause_clarity": "clear"}, "炼", "到期复盘进入学习"),
        ({"repeat_surprise": True, "experiment_cheap": True}, "炼", "重复意外优先双环不机械补丁"),
        ({"cause_clarity": "clear", "novelty": "familiar", "stakes": "low", "reversibility": "easy", "uncertainty": "low"}, "用", "清晰熟悉低风险可逆→用"),
        ({"cause_clarity": "complex", "uncertainty": "high", "experiment_cheap": True, "deadline_pressure": "low", "stakes": "medium", "reversibility": "easy"}, "探", "复杂可便宜试错→探"),
        ({"cause_clarity": "complex", "uncertainty": "high", "experiment_cheap": True, "deadline_pressure": "high", "stakes": "high", "reversibility": "irreversible"}, "断", "紧迫且不可逆不拿人做试验→断"),
        ({"cause_clarity": "analyzable", "stakes": "high", "reversibility": "hard", "values_conflict": True}, "断", "高影响难逆价值冲突→断"),
        ({}, "断", "信号不足默认审慎并说明"),
    ]
    for sig, exp, msg in cases:
        r = route(sig); rep(r["mode"] == exp and validate_result(r) == [], "%s（得%s）" % (msg, r["mode"]))
    rep(route({"cause_clarity": "clear", "novelty": "familiar", "stakes": "low", "reversibility": "easy", "uncertainty": "low"})["bucket"] == "maintenance", "低风险熟练执行归守成维护不当主攻")
    rep(any(x["mode"] == "守" for x in [route({"experiment_cheap": True, "stakes": "high", "reversibility": "irreversible", "irreversible_risk": True})]), "高不可逆风险不因 experiment_cheap 被误派探")
    bad = route({"outcome_due": True}); bad["bucket"] = "main_bet"; rep(validate_result(bad) != [], "负例：bucket与mode不一致被抓")
    r0 = route({})
    rep(r0.get("tool_role") == "判域建议模板" and r0.get("auto_extracts_signals") is False and r0.get("requires_explicit_signals") is True,
        "R379名实：输出声明为显式信号判域建议模板，不宣称自动抽取/自动终裁")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R375/R379 判域建议模板（显式信号驱动的可解释规则查表；非自动抽取信号）")
    ap.add_argument("--signals", default="{}", help="JSON信号对象"); ap.add_argument("--json", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows: print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    try: sig = json.loads(a.signals)
    except ValueError as e: print("signals JSON 非法：%s" % e); return 2
    r = route(sig)
    if a.json: print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("建议模式 %s → 桶 %s（%s）\n理由 %s\n下一步 %s\n边界 %s" % (r["mode"], r["bucket"], r["confidence"], r["why"], r["next"], r["boundary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
