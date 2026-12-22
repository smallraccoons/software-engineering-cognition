#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""remediation_registry · R407 多轮自动修复编排（第一性：warning→类规则→动作→复验→失败回流）。

不是再写一个“详情查看器”：把已经跑通的修复动作登记成表，按 gate warning 匹配自动执行；
未登记的 warning 不静默丢弃，明确列 manual。禁止删除 warning/阈值/假 keep。
用法：python scripts/remediation_registry.py --run [--verify] [--json]
"""
import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATE_VERDICT = ROOT / "archive" / ".gate-verdict.json"
STATE = ROOT / "archive" / ".remediation-state.json"

# 每条：warning 子串 → 已跑通的类修复命令（均为可逆/可审计；不删警告、不调阈值）
RULES = [
    {"id": "review-due", "match": "复审到期", "why": "RL/CL 到期：自动复审(类规则 keep, 可守夜人改判) + R407-R409 错峰",
     "cmds": [["python", "scripts/carrier_lifecycle.py", "--auto-review-due"],
              ["python", "scripts/ref_lifecycle.py", "--auto-review-due"],
              ["python", "scripts/carrier_lifecycle.py", "--write-view"],
              ["python", "scripts/pattern_governance.py", "--write-view"]]},
    {"id": "hygiene-journey", "match": "来时路复盘", "why": "journey 指针源 stale：重派生",
     "cmds": [["python", "scripts/active_cognition_loop.py", "--execute", "journey_refresh"]]},
    {"id": "hygiene-shallow", "match": "执行深度浅", "why": "hygiene 浅：重派生 journey",
     "cmds": [["python", "scripts/active_cognition_loop.py", "--execute", "journey_refresh"]]},
    {"id": "metacog-uneven", "match": "元认知产出不均匀", "why": "无信号域误报：仅计有 law/lesson 线索的域；重算 meta_domain",
     "cmds": [["python", "scripts/meta_domain.py", "--write"]]},
    {"id": "flywheel-stale", "match": "飞轮指针源", "why": "飞轮派生 stale：重算",
     "cmds": [["python", "scripts/flywheel.py", "--write"]]},
    {"id": "specimens-stale", "match": "回归集状态失效", "why": "判据源变：重跑回归（慢，谨慎）",
     "cmds": [["python", "scripts/specimens.py", "--run"]]},
    {"id": "specimens-tried", "match": "「试过」证据状态陈旧", "why": "回归证据陈旧：重跑回归（慢，谨慎）",
     "cmds": [["python", "scripts/specimens.py", "--run"]]},
]
# 已明确为人工/结构问题（自动修复会造假或破链锚）：只报 manual，不自动做
MANUAL = [
    {"match": "飞轮转率", "why": "criteria 飞轮适用性/治理飞轮设计，不能调阈值或刷绿"},
    {"match": "四步闭环", "why": "须真实补正回流 R（append-only），不能自动插入旧节"},
    {"match": "元认知产出不均匀", "why": "若确为有线索域无候选需规则修复；无信号域由 meta_domain 排除"},
    {"match": "治理账本链锚", "why": "链锚断裂须人工确认；禁止自动重写历史"},
]


def load_warnings():
    try:
        d = json.loads(GATE_VERDICT.read_text(encoding="utf-8"))
        return list(d.get("warns") or d.get("warnings") or [])
    except Exception:
        return []


def plan(warnings):
    warnings = [str(w) for w in warnings]
    acts, manual = [], []
    for w in warnings:
        hit = None
        for r in RULES:
            if r["match"] in w:
                hit = r; break
        if hit:
            acts.append({"rule": hit["id"], "warning": w[:160], "cmds": hit["cmds"]})
        else:
            m = next((m for m in MANUAL if m["match"] in w), None)
            manual.append({"warning": w[:160], "why": m["why"] if m else "未登记规则（manual，不静默丢）"})
    return acts, manual


def run(apply=False, verify=False):
    warnings = load_warnings()
    acts, manual = plan(warnings)
    done = []
    if apply:
        for a in acts:
            outs = []
            for cmd in a["cmds"]:
                p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
                outs.append({"cmd": " ".join(cmd), "rc": p.returncode, "tail": ((p.stdout or "") + (p.stderr or ""))[-160:]})
            done.append({"rule": a["rule"], "warning": a["warning"], "results": outs})
    st = {"schema": 1, "role": "derived", "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
          "warnings": warnings, "planned": [a["rule"] for a in acts], "manual": manual, "done": done,
          "verify": None}
    if verify:
        p = subprocess.run(["python", "scripts/cognition_gate.py", "--json"], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
        try:
            gd = json.loads(p.stdout or "{}")
            st["verify"] = {"ok": gd.get("ok"), "n_err": len(gd.get("errors") or []), "n_warn": len(gd.get("warnings") or [])}
        except Exception:
            st["verify"] = {"ok": False, "rc": p.returncode}
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return st


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    acts, manual = plan(["reference复审到期未审：x", "执行深度浅：hygiene", "飞轮转率 0.00"])
    rep([a["rule"] for a in acts] == ["review-due", "hygiene-shallow"], "命中两条已登记规则")
    rep(any("飞轮转率" in m["warning"] for m in manual), "未自动修的 warning 进 manual 不静默丢")
    rep(all("假" not in " ".join(cmd) for a in acts for cmd in a["cmds"]), "规则命令不含伪造/改阈值")
    acts2, manual2 = plan(["未登记的新告警ABC"])
    rep(acts2 == [] and len(manual2) == 1, "未知 warning 进 manual")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R407 多轮自动修复编排（warning→规则→动作→复验→回流）")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL"); return 0 if ok else 1
    if a.run or a.apply:
        st = run(apply=bool(a.apply), verify=bool(a.verify))
        print(json.dumps(st, ensure_ascii=False, indent=1)[:5000]); return 0
    acts, manual = plan(load_warnings())
    print(json.dumps({"planned": [a["rule"] for a in acts], "manual": manual}, ensure_ascii=False, indent=1)); return 0


if __name__ == "__main__":
    sys.exit(main())
