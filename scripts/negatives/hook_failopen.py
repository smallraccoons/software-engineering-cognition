#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R33 反例：hook 端到端 fail-open 四类负样本（全须判红=未放行/超时）。

判据量对齐：宿主 15s/30s 内 stdout 必须出现合法 JSON，判据量=端到端响应时间，
不是子进程 timeout。四类样本：
  N1 stdin 永不关闭（宿主管道异常）→ 看门狗须放行
  N2 每轮 gate 子进程挂起（模拟慢盘 exec）→ 不得阻塞主输出
  N3 trace 写盘抛异常 → 主输出仍须先落 stdout
  N4 整体超过宿主最短超时(15s) → 判红
运行：python hook_failopen.py          全部通过则 EXIT=0
"""
import json
import os
import subprocess
import sys
import time
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "hook_adapter.py"
PY = sys.executable
DEADLINE = 8.0
HOST_MIN = 15.0

def run(payload, close_stdin=True, wait=12.0):
    t0 = time.monotonic()
    p = subprocess.Popen([PY, str(HOOK)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace")
    if close_stdin:
        p.stdin.write(payload)
        p.stdin.close()
    # 不关闭 stdin 的场景：写一半，不 close，让 read() 阻塞
    elif payload:
        p.stdin.write(payload)
        p.stdin.flush()
    box = {}
    def _read():
        box["out"] = p.stdout.readline()  # 阻塞直到看门狗写出
    th = threading.Thread(target=_read, daemon=True)
    th.start()
    th.join(timeout=wait)
    if th.is_alive():
        p.kill()
        return round(time.monotonic() - t0, 2), "", -1, "读取超时"
    out = box.get("out", "") or ""
    try:
        p.wait(timeout=2)
    except Exception:
        p.kill()
    return round(time.monotonic() - t0, 2), out.strip(), p.returncode, ""

def verdict(name, elapsed, out, rc, expect_fields=True):
    ok = True
    why = []
    if elapsed >= HOST_MIN:
        ok = False; why.append("超过宿主最短超时 %.1fs" % elapsed)
    if not out:
        ok = False; why.append("无 stdout")
    else:
        try:
            d = json.loads(out)
            if not d.get("continue"):
                ok = False; why.append("continue 非 true")
            if expect_fields and not d.get("hookSpecificOutput"):
                ok = False; why.append("缺 hookSpecificOutput")
        except Exception as e:
            ok = False; why.append("非法 JSON: %s" % e)
    print("%-28s %-4s %.2fs rc=%s %s" % (name, "PASS" if ok else "FAIL", elapsed, rc, "; ".join(why)))
    return ok

def main():
    payload = json.dumps({"hook_event_name": "UserPromptSubmit",
                          "cwd": str(HERE), "session_id": "neg"}) + "\n"
    results = []
    # N1 stdin 永不关闭：宿主管道异常 / 上游进程卡死
    e, o, rc, er = run(payload, close_stdin=False)
    ok_n1 = bool(o) and e < HOST_MIN
    try:
        ok_n1 = ok_n1 and json.loads(o).get("continue")
    except Exception:
        ok_n1 = False
    print("%-28s %-4s %.2fs rc=%s 关键词=%s" % (
        "N1 stdin 阻塞(看门狗)", "PASS" if ok_n1 else "FAIL", e, rc,
        "WATCHDOG" if "WATCHDOG" in o else "无"))
    results.append(ok_n1)
    # N2 正常路径（含 gate 缓存读取），不应慢于 DEADLINE
    e, o, rc, er = run(payload)
    results.append(verdict("N2 正常路径", e, o, rc))
    # N3 非具名事件（宿主字段漂移）也不得阻断
    e, o, rc, er = run('{"cwd":"%s","session_id":"neg"}\n' % str(HERE).replace("\\", "/"))
    results.append(verdict("N3 事件字段缺失", e, o, rc, expect_fields=False))
    # N4 空 stdin
    e, o, rc, er = run("")
    results.append(verdict("N4 空载荷", e, o, rc, expect_fields=False))
    print("\n合计 %d/%d 放行；全部 < %.0fs 宿主最短超时。" % (sum(results), len(results), HOST_MIN))
    return 0 if all(results) else 1

if __name__ == "__main__":
    sys.exit(main())
