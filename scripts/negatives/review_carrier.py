#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R50 检视载体负样本：验证 gate 双向判据（无载体判红、重复承载判红、伪造型判红）。

判据量＝载体在场性与互斥性；以临时工作区注入 hook state，不污染真实会话。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
GATE = ROOT / "scripts" / "cognition_gate.py"
PY = sys.executable


def run(tag, state):
    d = Path(tempfile.mkdtemp(prefix="wb-rv-" + tag + "-"))
    wb = d / ".workbuddy"
    wb.mkdir(parents=True, exist_ok=True)
    if state is not None:
        (wb / "cognition-hook-state.json").write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
    p = subprocess.run([PY, str(GATE), "--root", str(ROOT), "--project", str(d)],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def silent(turn=3, reason="no_new_evidence"):
    return {"t": "2026-11-25 18:00:00", "turn": turn, "gate_status": "PASS",
            "reason": reason, "scope": "cognition-core"}


def ledger(turn=3):
    return {"t": "2026-11-25 18:00:00", "turn": turn, "kind": "ledger"}


def main():
    r = []
    c1, o1 = run("none", None)
    n1 = c1 == 0 and "检视载体体检位：未找到" in o1
    print("N1 无hook state跳过机检        %s (exit=%d)" % ("PASS" if n1 else "FAIL", c1))
    r.append(n1)

    c2, o2 = run("silent", {"turns": 3, "last_silent_check": silent()})
    n2 = c2 == 0 and "RV" in o2
    print("N2 当轮静默标记放行            %s (exit=%d)" % ("PASS" if n2 else "FAIL", c2))
    r.append(n2)

    c3, o3 = run("carry", {"turns": 3, "last_review": ledger(2)})
    n3 = c3 == 0
    print("N3 台账载体容一轮差放行        %s (exit=%d)" % ("PASS" if n3 else "FAIL", c3))
    r.append(n3)

    c4, o4 = run("missing", {"turns": 3})
    n4 = c4 == 1 and "无检视结论" in o4
    print("N4 双载体皆无判红              %s (exit=%d)" % ("PASS" if n4 else "FAIL", c4))
    r.append(n4)

    c5, o5 = run("dup", {"turns": 3, "last_silent_check": silent(), "last_review": ledger(3)})
    n5 = c5 == 1 and "重复承载" in o5
    print("N5 同轮双载体判红              %s (exit=%d)" % ("PASS" if n5 else "FAIL", c5))
    r.append(n5)

    c6, o6 = run("fake", {"turns": 3, "last_silent_check": silent(reason="growth_done")})
    n6 = c6 == 1 and "no_new_evidence" in o6
    print("N6 伪造reason判红              %s (exit=%d)" % ("PASS" if n6 else "FAIL", c6))
    r.append(n6)

    c7, o7 = run("stale", {"turns": 3, "last_silent_check": silent(0)})
    n7 = c7 == 1
    print("N7 过期静默标记不得放行        %s (exit=%d)" % ("PASS" if n7 else "FAIL", c7))
    r.append(n7)

    c8, o8 = run("first", {"turns": 1})
    n8 = c8 == 0 and "观察期不判红" in o8
    print("N8 首轮观察期放行              %s (exit=%d)" % ("PASS" if n8 else "FAIL", c8))
    r.append(n8)

    print("结果：%d/%d" % (sum(r), len(r)))
    return 0 if all(r) else 1


if __name__ == "__main__":
    sys.exit(main())
