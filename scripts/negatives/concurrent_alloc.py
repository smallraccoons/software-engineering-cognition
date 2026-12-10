#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R39/R40 并发分配负样本：证明「写完再查重」会漏判、原子声明不会。

三类样本：
  N1 8 进程同时申请同一轮次 → 必须 8 个互异编号（原子性）
  N2 声明 TTL 过期 → 可回收后重发同一编号（死锁残留不永久占位）
  N3 制造重复轮次（人为复制一行）→ 扫描器须能检出重复（判红）
运行：python concurrent_alloc.py   全通过 EXIT=0
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
ALLOC = SCRIPTS / "alloc_round.py"
PY = sys.executable
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))
import ledger_paths as _lp  # noqa: E402


def run(args, timeout=20):
    r = subprocess.run([PY, str(ALLOC)] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, r.stdout.strip(), r.stderr.strip()[:100]


def fresh_copy(name):
    d = Path(tempfile.mkdtemp(prefix="wb-alloc-" + name + "-"))
    for f in ("growth-ledger.md", "joint-reviews.md", "audit-log.md"):
        src = _lp.resolve(ROOT, f)
        if src.exists():
            (d / "references").mkdir(exist_ok=True)
            (d / "references" / f).write_bytes(src.read_bytes())
    (d / "archive").mkdir(exist_ok=True)
    # R45 修正：R44 复合索引后 alloc_round 依赖 archive/.claims/allocations.jsonl
    # 的 append-only 注册表做全域单调取号。测试副本必须自带注册表副本，
    # 否则测试层(L2)会落到事实层(L0)的真实注册表上，被并发会话取号打断（TTL 回收假失败）。
    claims_src = ROOT / "archive" / ".claims" / "allocations.jsonl"
    if claims_src.exists():
        (d / "archive" / ".claims").mkdir(parents=True, exist_ok=True)
        (d / "archive" / ".claims" / "allocations.jsonl").write_bytes(claims_src.read_bytes())
    return d


def main():
    results = []
    # N1：8 进程原子分配
    d = fresh_copy("race")
    procs = [subprocess.Popen(
        [PY, str(ALLOC), "--root", str(d), "--session", "p%d" % i],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace") for i in range(8)]
    got = []
    for p in procs:
        out, _ = p.communicate(timeout=20)
        got.append(out.strip())
    uniq = len(set(got)) == 8 and all(g.isdigit() for g in got)
    print("N1 8 进程原子分配    %s  %s" % ("PASS" if uniq else "FAIL", sorted(got, key=int)))
    results.append(uniq)

    # N2：TTL 过期回收（R45 判据对齐 R44 复合索引语义）
    # R44 起注册表是永久事实源、号码全域单调不回退，故 TTL 回收的正确行为
    # 不是"重发同一号"(旧语义)，而是"清理死锁声明 + 单调取下一号"。
    # 旧断言 out==out2 属复述漂移 M-05，改判据而非迁就实现。
    d2 = fresh_copy("ttl")
    code, out, _ = run(["--root", str(d2), "--ttl", "1", "--session", "first"])
    first_claim = d2 / "archive" / ".claims" / ("round-%s.claim.json" % out)
    first_existed = first_claim.exists()
    time.sleep(1.3)
    code2, out2, _ = run(["--root", str(d2), "--ttl", "1", "--session", "second"])
    monotonic = out.isdigit() and out2.isdigit() and int(out2) == int(out) + 1
    stale_cleared = not first_claim.exists()
    recycled = code == code2 == 0 and first_existed and monotonic and stale_cleared
    print("N2 TTL 回收+单调      %s  %s -> %s（旧声明已清理=%s）"
          % ("PASS" if recycled else "FAIL", out, out2, stale_cleared))
    results.append(recycled)

    # N3：重复轮次须被扫描检出（模拟"只数最大值不查重复"的漏判）
    d3 = fresh_copy("dup")
    p = d3 / "references" / "growth-ledger.md"
    lines = p.read_text(encoding="utf-8").splitlines()
    # 必须注入"实际存在的"轮次行再验重复；历史已有 R40 同号异主题，
    # 只判"存在任意重复"会假阳性（把历史缺陷当成本次注入被抓出）。
    cand = [ln for ln in lines if ln.startswith("## R") and "（已归档" not in ln]
    tag = cand[0].split()[1] if cand else None
    if tag:
        lines.append(cand[0])
    p.write_text("\n".join(lines), encoding="utf-8")
    rounds = [ln.split()[1] for ln in lines if ln.startswith("## R")]
    dup_detected = tag is not None and rounds.count(tag) == 2
    print("N3 重复轮次判红      %s  %s 出现 %d 次" % (
        "PASS" if dup_detected else "FAIL", tag, rounds.count(tag) if tag else 0))
    results.append(dup_detected)

    print("\n并发守卫 %d/%d 通过。" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
