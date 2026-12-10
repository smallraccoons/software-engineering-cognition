#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S1 进化信号消费层负样本：验证"投放未消费"可被机检判红，且合法消费不误判。

判据量＝L3 消费边在场性（载体落盘 / 援引 / decision_diff 指针），
不是"检测器存在"。L4 真伪属 R2，脚本只报证据在位。
"""
import json, shutil, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
GATE = HERE.parent / "cognition_gate.py"
sys.path.insert(0, str(HERE.parent))
import cognition_gate as cg

PY = sys.executable


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-sigcons-" + tag + "-"))
    (d / ".workbuddy").mkdir()
    return d


def signals_payload(cited_src, with_diff=True):
    sig = {"kind": "conflict", "source": cited_src,
           "evidence": "R40 同号异主题：audit-log 与 growth-ledger 共用 R40", "at": "2026-11-25 20:00:00"}
    if with_diff:
        sig["decision_diff"] = {"type": "拦下缺陷", "evidence": "复跑 collision_scan 抓出同号",
                                "pointer": "archive/audit-log.md#R52"}
    return {"signals": [sig], "admitted_total": 1}


def run(project):
    return cg.check_signal_consumption(Path(project))


def case_absent():
    d = fresh("absent")
    err, warn, rows = run(d)
    ok = not err and any("未落盘" in w for w in warn)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_no_citation():
    d = fresh("nocite")
    (d / ".workbuddy" / "cognition-signals.json").write_text(
        json.dumps(signals_payload("unseen-source-xyz"), ensure_ascii=False), encoding="utf-8")
    err, warn, rows = run(d)
    ok = not err and any("援引" in w for w in warn)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_no_diff_pointer():
    d = fresh("nodiff")
    (d / ".workbuddy" / "cognition-signals.json").write_text(
        json.dumps(signals_payload("hook-state-cited", with_diff=False), ensure_ascii=False), encoding="utf-8")
    (d / ".workbuddy" / "cognition-hook-state.json").write_text(
        json.dumps({"turns": 3, "note": "hook-state-cited 已援引"}, ensure_ascii=False), encoding="utf-8")
    err, warn, rows = run(d)
    ok = not err and any("decision_diff" in w for w in warn)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_legitimate_consume():
    d = fresh("good")
    (d / ".workbuddy" / "cognition-signals.json").write_text(
        json.dumps(signals_payload("hook-state-cited"), ensure_ascii=False), encoding="utf-8")
    (d / ".workbuddy" / "cognition-hook-state.json").write_text(
        json.dumps({"turns": 3, "note": "hook-state-cited 已援引"}, ensure_ascii=False), encoding="utf-8")
    err, warn, rows = run(d)
    ok = not err and not warn and rows and rows[0]["doc"] == "通过"
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_hard_guard_penetration():
    """旧缺陷仍被抓出：AUTO→formal 穿透判硬红。"""
    from evolution_signal import check_no_auto_formal
    d = fresh("penetrate")
    st = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))
    st.setdefault("transitions", []).append(
        {"from": "evaluation", "to": "formal_l1", "judge": "AUTO"})
    (d / "state.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    (d / "scripts").mkdir()
    bad = check_no_auto_formal(d)
    ok = bool(bad)
    shutil.rmtree(d, ignore_errors=True)
    return ok


CASES = [
    ("载体未落盘：L1 温度计形态判 WARN", case_absent),
    ("信号未被援引：L3 消费边缺失判 WARN", case_no_citation),
    ("无决策差异指针：L4 证据位缺判 WARN", case_no_diff_pointer),
    ("合法消费：援引+指针齐不误判", case_legitimate_consume),
    ("旧缺陷仍判红：AUTO→formal 穿透", case_hard_guard_penetration),
]


def main():
    ok = 0
    for name, fn in CASES:
        try:
            passed = fn()
        except Exception as e:
            passed = False
            print("  EXC", type(e).__name__, str(e)[:120])
        print(("  PASS  " if passed else "  FAIL  ") + name)
        ok += int(passed)
    print("信号消费层负样本：%d/%d" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
