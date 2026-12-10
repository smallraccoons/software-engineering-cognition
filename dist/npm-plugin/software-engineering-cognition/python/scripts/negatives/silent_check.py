#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R50 静默检视标记负样本：验证自激第①②③环被切断，且双载体不造假。

判据量：每轮注入次数与是否出现静默标记，不是"脚本跑通"。
- 无缺口轮不再推动治理写入（①断）；治理写入不再触发再注入（③断）。
- Stop 无实质变更写静默标记；有实质变更则不写（防冒充）。
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import hook_adapter as ha  # noqa: E402


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-silent-" + tag + "-"))
    return d, d / ".workbuddy"


def emit(fn, *args, **kwargs):
    ha._EMITTED[0] = False
    ha._WATCHDOG[0] = None
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*args, **kwargs)
    raw = buf.getvalue().strip()
    try:
        payload = json.loads(raw)
    except Exception:
        payload = {}
    ctx = payload.get("hookSpecificOutput", {}).get("additionalContext", "")
    return payload, ctx


def trace(project):
    # emit 传入的 project 已是 .workbuddy 目录，_trace_dir 会再加一层。
    p = project / ".workbuddy" / "cognition-hook-trace.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def main():
    results = []

    d, proj = fresh("pass")
    ha._gate_cache_read = lambda: "PASS"
    _, ctx = emit(ha._user_prompt, proj, {})
    n1 = len(ctx) < 140 and "取号消费" not in ctx
    print("N1 自检PASS轮极简注入          %s (len=%d)" % ("PASS" if n1 else "FAIL", len(ctx)))
    results.append(n1)

    d2, proj2 = fresh("fail")
    ha._gate_cache_read = lambda: "FAIL"
    _, ctx2 = emit(ha._user_prompt, proj2, {})
    n2 = len(ctx2) > 200 and "取号消费" in ctx2 and "静默检视标记" in ctx2
    print("N2 自检FAIL轮完整清单          %s (len=%d)" % ("PASS" if n2 else "FAIL", len(ctx2)))
    results.append(n2)

    d3, proj3 = fresh("gov")
    ha._gate_cache_read = lambda: "PASS"
    delivered = 0
    for i in range(5):
        _, c = emit(ha._post_tool, proj3, {"tool_name": "Write", "tool_input": {
            "file_path": str(ROOT / "scripts" / "hook_adapter.py")}})
        delivered += bool(c)
    gov_rows = [r for r in trace(proj3) if r.get("event") == "PostToolUse" and r.get("gov")]
    n3 = delivered == 0 and len(gov_rows) == 5
    print("N3 治理写入5次零注入           %s (gov标记=%d)" % ("PASS" if n3 else "FAIL", len(gov_rows)))
    results.append(n3)

    d4, proj4 = fresh("throttle")
    ha._round_state(proj4, "bump")
    _, a = emit(ha._post_tool, proj4, {"tool_name": "Write", "tool_input": {
        "file_path": str(d4 / "note.md")}})
    _, b = emit(ha._post_tool, proj4, {"tool_name": "Write", "tool_input": {
        "file_path": str(d4 / "note2.md")}})
    n4 = bool(a) and not b
    print("N4 产物写入同轮节流1次         %s (首次=%s 二次=%s)" % (
        "PASS" if n4 else "FAIL", bool(a), bool(b)))
    results.append(n4)

    d5, proj5 = fresh("silent")
    ha._gate_cache_read = lambda: "PASS"
    ha._round_state(proj5, "bump")
    emit(ha._stop, proj5, {})
    s = ha._round_state(proj5, "peek").get("last_silent_check") or {}
    n5 = s.get("reason") == "no_new_evidence" and s.get("turn") == 1 and s.get("gate_status") == "PASS"
    print("N5 无实质变更写静默标记        %s (%s)" % ("PASS" if n5 else "FAIL", s.get("reason")))
    results.append(n5)

    d6, proj6 = fresh("changed")
    ha._gate_cache_read = lambda: "PASS"
    ha._round_state(proj6, "bump")
    emit(ha._post_tool, proj6, {"tool_name": "Write", "tool_input": {
        "file_path": str(d6 / "real-output.md")}})
    _, ctx6 = emit(ha._stop, proj6, {})
    s6 = ha._round_state(proj6, "peek").get("last_silent_check")
    n6 = bool(ctx6) and s6 is None
    print("N6 有实质变更不写静默标记      %s (ctx=%s)" % ("PASS" if n6 else "FAIL", bool(ctx6)))
    results.append(n6)

    rv6 = ha._round_state(proj6, "peek").get("last_review") or {}
    n6b = rv6.get("kind") == "ledger" and rv6.get("turn") == 1
    print("N6b 有实质变更写台账载体标记   %s (%s)" % ("PASS" if n6b else "FAIL", rv6.get("kind")))
    results.append(n6b)

    d7, proj7 = fresh("idem")
    ha._gate_cache_read = lambda: "PASS"
    ha._round_state(proj7, "bump")
    emit(ha._stop, proj7, {})
    first = ha._round_state(proj7, "peek")["last_silent_check"]["t"]
    emit(ha._stop, proj7, {})
    second = ha._round_state(proj7, "peek")["last_silent_check"]["t"]
    n7 = first == second
    print("N7 同轮静默标记幂等            %s" % ("PASS" if n7 else "FAIL"))
    results.append(n7)

    print("结果：%d/%d" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
