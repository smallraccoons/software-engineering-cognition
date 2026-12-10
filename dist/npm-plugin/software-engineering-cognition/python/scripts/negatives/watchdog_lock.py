#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R36 反例：看门狗不得依赖被守卫对象（锁竞争 / stdout 缓冲 / daemon 收尾）。

判据量=宿主在 DEADLINE 后再加 2s 内必须从 fd1 读到合法 JSON 且无 fatal error。
三类样本：
  N1 主线程持有 _EMIT_LOCK 后阻塞 → 看门狗须绕过锁写出（R35 原实现在此判 0 输出）
  N2 主线程持有 sys.stdout 锁（模拟慢管道）→ 看门狗须绕过 Python 缓冲
  N3 正常路径 → 只有一个 JSON、无 WATCHDOG 标记、无多余输出
运行：python watchdog_lock.py    全 PASS → EXIT=0
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
PY = sys.executable
PROBE = HERE / "_watchdog_probe.py"


def _write_probe():
    PROBE.write_text('''#!/usr/bin/env python3
import json, os, sys, time
sys.path.insert(0, r"%s")
import hook_adapter as h
mode = sys.argv[1]
h.DEADLINE = 1.0
if mode == "emit_lock":
    h._EMIT_LOCK.acquire()
elif mode == "stdout_lock":
    # 占住 Python stdout 的内部锁，模拟慢管道/缓冲未刷新
    sys.stdout.buffer.raw.write = lambda *a, **k: time.sleep(30)
h._arm_watchdog()
if mode == "normal":
    # 正常路径必须立刻输出（不能等 watchdog），否则 N3 是脚手架假阳性
    h._out(event="UserPromptSubmit")
else:
    time.sleep(3)
if mode == "emit_lock":
    h._EMIT_LOCK.release()
''' % str(SCRIPTS).replace("\\", "/"), encoding="utf-8")


def run(mode):
    t0 = time.monotonic()
    p = subprocess.Popen([PY, str(PROBE), mode], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace")
    box = {}

    def _read():
        box["out"] = p.stdout.readline()

    th = threading.Thread(target=_read, daemon=True)
    th.start()
    th.join(timeout=5)
    elapsed = round(time.monotonic() - t0, 2)
    if th.is_alive():
        p.kill()
        return elapsed, "", "读超时", -1
    out = box.get("out", "").strip()
    try:
        err = p.stderr.read()
        p.wait(timeout=2)
    except Exception:
        err, rc = "", -1
    else:
        rc = p.returncode
    return elapsed, out, err.strip()[:120], rc


def verdict(name, elapsed, out, err, rc, expect_watchdog):
    why = []
    if not out:
        why.append("无 stdout")
    else:
        try:
            d = json.loads(out)
            if not d.get("continue"):
                why.append("continue 非 true")
            tag = (d.get("hookSpecificOutput") or {}).get("hookEventName", "")
            if expect_watchdog and tag != "WATCHDOG":
                why.append("未标 WATCHDOG:" + str(tag))
            if not expect_watchdog and tag == "WATCHDOG":
                why.append("正常路径误触看门狗")
        except Exception as e:
            why.append("非法 JSON:" + str(e)[:60])
    if elapsed > 4.0:
        why.append("超过 4s 未见输出")
    if "Fatal Python error" in err:
        why.append("解释器 fatal error")
    ok = not why
    print("%-26s %-4s %.2fs rc=%s %s" % (name, "PASS" if ok else "FAIL",
                                          elapsed, rc, "; ".join(why) or (err[:40] if err else "")))
    return ok


def main():
    _write_probe()
    results = []
    for mode, label, expect in (
        ("emit_lock", "N1 主线程持 _EMIT_LOCK", True),
        ("stdout_lock", "N2 主线程占 stdout 缓冲", True),
        ("normal", "N3 正常路径", False),
    ):
        e, o, err, rc = run(mode)
        results.append(verdict(label, e, o, err, rc, expect))
    print("\n看门狗 %d/%d 通过。" % (sum(results), len(results)))
    try:
        PROBE.unlink()
    except Exception:
        pass
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
