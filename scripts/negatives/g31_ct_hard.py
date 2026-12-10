#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R56 G31/CT 硬门禁负样本：验证"能判红"而非"文案写了硬门禁"。

判据量 = 注入缺陷后 gate EXIT=1 且错误含对应标记；
正样本（真实目录 0 缺陷）须放行；开关关闭时缺陷只 WARN 不阻断（可回退性）。
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
GATE = ROOT / "scripts" / "cognition_gate.py"
PY = sys.executable


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-g31ct-" + tag + "-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".rollback", "__pycache__", "*.bak-*"))
    return d, r


def run(root):
    p = subprocess.run([PY, str(GATE), "--root", str(root)],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def state_of(r, mutate):
    p = r / "state.json"
    s = json.loads(p.read_text(encoding="utf-8"))
    mutate(s)
    p.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    results = []
    # N1 正样本：真实目录无缺陷 → 放行
    code, out = run(ROOT)
    n1 = code == 0
    print("N1 正样本无缺陷放行          %s (exit=%d)" % ("PASS" if n1 else "FAIL", code))
    results.append(n1)

    # N2 G31：注入未取号写入（治理账本裸轮次行，注册表无该号）→ EXIT=1
    d, r = fresh("unreg")
    gov = r / "archive" / "governance" / "growth-ledger.md"
    with open(gov, "a", encoding="utf-8") as fh:
        fh.write("\n## R9999 未取号注入测试（负样本，不真实）\n- 注入：无 alloc token\n")
    code, out = run(r)
    n2 = code == 1 and "G31 R56 硬判红" in out
    print("N2 G31未取号写入硬判红       %s (exit=%d)" % ("PASS" if n2 else "FAIL", code))
    results.append(n2)
    shutil.rmtree(d, ignore_errors=True)

    # N3 CT：注入一个未登记判据（policy 新增键但索引缺登记）→ EXIT=1
    d, r = fresh("orphan")
    state_of(r, lambda s: s.setdefault("policy", {}).__setitem__("zz_injected_policy", True))
    code, out = run(r)
    n3 = code == 1 and "CT R56 硬判红" in out
    print("N3 CT孤儿判据硬判红          %s (exit=%d)" % ("PASS" if n3 else "FAIL", code))
    results.append(n3)
    shutil.rmtree(d, ignore_errors=True)

    # N4 可回退：关闭两个开关后，同类缺陷只 WARN 不阻断
    d, r = fresh("off")
    state_of(r, lambda s: s["policy"].__setitem__("g31_unregistered_hard", False))
    state_of(r, lambda s: s["policy"].__setitem__("ct_taxonomy_hard", False))
    state_of(r, lambda s: s["policy"].__setitem__("zz_injected_policy", True))
    code, out = run(r)
    n4 = code == 0 and "orphan" not in out.lower() or (code == 0 and "WARN" in out)
    print("N4 关开关后仅WARN不阻断      %s (exit=%d)" % ("PASS" if n4 else "FAIL", code))
    results.append(n4)
    shutil.rmtree(d, ignore_errors=True)

    print("G31/CT硬门禁负样本：%d/%d" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
