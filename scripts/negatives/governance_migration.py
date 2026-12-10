#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R50 治理外置负样本：副本上验证守恒、消费者读真值、篡改判伪、回滚可逆。

不污染真实台账；所有 --root 指向临时副本。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PY = sys.executable
BOOKS = ("audit-log.md", "growth-ledger.md", "joint-reviews.md")


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-gov-" + tag + "-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(
        ".rollback", "__pycache__", "*.pyc"))
    # 源 ROOT 可能已外置：把副本还原到"迁移前"，否则 --apply 会二次搬走暖层指针。
    if (ROOT / "archive" / "governance").exists():
        snaps = sorted((ROOT / "archive" / ".rollback").glob("manual-R50-governance-*"))
        if snaps:
            for b in BOOKS:
                s = snaps[-1] / b
                if s.exists():
                    (r / "references" / b).write_bytes(s.read_bytes())
        shutil.rmtree(r / "archive" / "governance", ignore_errors=True)
    proj = d / "project"
    proj.mkdir()
    return d, r, proj


def run(script, *args):
    p = subprocess.run([PY, str(script)] + [str(x) for x in args],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout + p.stderr


def main():
    res = []
    d, r, proj = fresh("apply")
    # 脚本用模块 ROOT；副本内运行副本脚本即指向副本，无需 --root
    c, out = run(r / "scripts" / "migrate_governance.py", "--apply")
    n1 = c == 0 and "守恒：PASS" in out
    print("N1 迁移逐本守恒              %s" % ("PASS" if n1 else "FAIL"))
    res.append(n1)
    if not n1:
        print(out[:600])
        return 1

    gov = r / "archive" / "governance"
    state = json.loads((gov / ".governance-state.json").read_text(encoding="utf-8"))
    n2 = all((gov / b).exists() and len((gov / b).read_bytes()) == state["per_book"][b]
             for b in BOOKS)
    print("N2 逐本字节与基线一致        %s" % ("PASS" if n2 else "FAIL"))
    res.append(n2)

    warm_small = sum((r / "references" / b).stat().st_size for b in BOOKS)
    n3 = warm_small < 2000
    print("N3 暖层退化为指针            %s (三本共 %d B)" % ("PASS" if n3 else "FAIL", warm_small))
    res.append(n3)

    c, out = run(r / "scripts" / "cognition_gate.py", "--root", str(r), "--project", str(proj))
    n4 = c == 0
    print("N4 外置后 gate 放行          %s (exit=%d)" % ("PASS" if n4 else "FAIL", c))
    res.append(n4)
    if not n4:
        print(out[-800:])

    c, out = run(r / "scripts" / "collision_scan.py", "--root", str(r))
    has_rounds = "轮次号碰撞扫描" in out or "未取号写入" in out
    n5 = c in (0, 1) and has_rounds
    print("N5 碰撞扫描读治理真值        %s (exit=%d)" % ("PASS" if n5 else "FAIL", c))
    res.append(n5)

    c, out = run(r / "scripts" / "archive_lookup.py", "--check", "--root", str(r))
    n6 = c == 0
    print("N6 历史归档指针仍可解析      %s (exit=%d)" % ("PASS" if n6 else "FAIL", c))
    res.append(n6)

    target = gov / "growth-ledger.md"
    raw = target.read_bytes()
    target.write_bytes(b"TAMPER" + raw[6:])  # 篡改原文前缀（哈希锁定段）
    c, out = run(r / "scripts" / "migrate_governance.py", "--check")
    n7 = c == 1 and "不一致" in out
    print("N7 篡改原文前缀判伪          %s (exit=%d)" % ("PASS" if n7 else "FAIL", c))
    res.append(n7)

    target.write_bytes(raw + "\n## R50 append ok\n".encode("utf-8"))  # 正常 append-only 登记
    c, out = run(r / "scripts" / "migrate_governance.py", "--check")
    n9 = c == 0 and "可追加" in out
    print("N9 合法追加仍守恒            %s (exit=%d)" % ("PASS" if n9 else "FAIL", c))
    res.append(n9)
    target.write_bytes(raw)

    snap = Path(state["rollback_from"]).name
    c, out = run(r / "scripts" / "migrate_governance.py", "--rollback", snap)
    restored = all((r / "references" / b).stat().st_size == state["per_book"][b] for b in BOOKS)
    n8 = c == 0 and restored and not gov.exists()
    print("N8 快照回滚逐本恢复          %s (exit=%d)" % ("PASS" if n8 else "FAIL", c))
    res.append(n8)

    print("结果：%d/%d" % (sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
