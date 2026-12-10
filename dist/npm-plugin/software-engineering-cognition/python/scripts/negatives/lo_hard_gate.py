#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LO 硬门禁负样本（R49）：验证越界写入尝试让 gate EXIT=1。

判据量：账本 REJECTED 条数（越界尝试发生），不是"拦下多少"（守卫绩效）。
正样本（0 拒绝）应放行；注入 1 条 REJECTED 应判红 EXIT=1。
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
GATE = ROOT / "scripts" / "cognition_gate.py"
PY = sys.executable


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-lohard-" + tag + "-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".rollback", "__pycache__"))
    return d, r


def run(root):
    p = subprocess.run([PY, str(GATE), "--root", str(root)],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def main():
    r = []
    # N1 正样本：真实目录 0 拒绝 → EXIT=0
    code, out = run(ROOT)
    n1 = code == 0
    print("N1 正样本0拒绝放行          %s (exit=%d)" % ("PASS" if n1 else "FAIL", code))
    r.append(n1)

    # N2 注入 1 条 REJECTED → EXIT=1
    d, rdir = fresh("rejected")
    ops = rdir / "archive" / ".layer-ops.jsonl"
    ops.parent.mkdir(parents=True, exist_ok=True)
    bad = {"status": "REJECTED", "actor": "inject", "from": "L2", "to": "L3",
           "verb": "promote_formal_fake", "issues": ["INJECTED violation"]}
    with open(ops, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(bad, ensure_ascii=False) + "\n")
    code, out = run(rdir)
    n2 = code == 1 and "层间操作硬门禁" in out
    print("N2 越界REJECTED硬判红       %s (exit=%d)" % ("PASS" if n2 else "FAIL", code))
    r.append(n2)

    # N3 注入合法 OK 记录 → 仍放行（守卫绩效不算缺陷）
    d, rdir = fresh("ok")
    ops = rdir / "archive" / ".layer-ops.jsonl"
    ops.parent.mkdir(parents=True, exist_ok=True)
    good = {"status": "OK", "actor": "test", "from": "L2", "to": "L1", "verb": "alloc"}
    with open(ops, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(good, ensure_ascii=False) + "\n")
    code, out = run(rdir)
    n3 = code == 0
    print("N3 合法OK记录不判红         %s (exit=%d)" % ("PASS" if n3 else "FAIL", code))
    r.append(n3)

    shutil.rmtree(d, ignore_errors=True)
    print("LO硬门禁负样本：%d/%d" % (sum(r), len(r)))
    return 0 if all(r) else 1


if __name__ == "__main__":
    sys.exit(main())
