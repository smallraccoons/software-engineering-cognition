#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R289 计数器归一（counter_map）—— 三套计数器的映射与对账。

第一性：为什么会有「三套并行计数器」？
- R 号：轮次（growth-ledger `## R###` 块的编号，append-only）。
- 「第N轮」：五类账（N/M/D/C/R/JR）的**段序号**（不是轮次）——曾与 R 号并行叙述。
- 取号注册表：.claims/allocations.jsonl（并发原子分配、带 token）。

三套各有职责，问题在**没有映射**：读者看到 `第63轮` 与 `R288` 不知道是同一轮；
`R151` 有 4 个不同标题段（同轮多段 append-only）被误读为「同号异主题」。

归一 = 建**可复算的映射表**（R ↔ 第N轮）并校验：同一 R 号的多个段是**同轮追加**
（append-only，标题不同不算异主题）；无映射的 R 号列出（未编号段）。
"""
import json
import re
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def _ledger(root):
    p = Path(root) / "archive" / "governance" / "growth-ledger.md"
    return p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else ""


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    t = _ledger(root)
    # 1) R 号段（同号多段 = 同轮追加）
    segs = {}
    for m in re.finditer(r"^#{2,3}\s*R(\d+)\b([^\n]*)", t, re.M):
        n = m.group(1)
        segs.setdefault(n, []).append(m.group(2).strip()[:80])
    # 2) 第N轮 → R 号（按出现顺序配对：段内第一个 '第k轮'）
    pairs = {}
    for m in re.finditer(r"^#{2,3}\s*R(\d+)\b", t, re.M):
        n = m.group(1)
        seg = t[m.start():m.start() + 400]
        k = re.search(r"第(\d+)轮", seg)
        if k:
            pairs.setdefault(n, k.group(1))
    # 3) 同号异主题：R 号多段标题是否「异主题」（保守：多段且标题首词不同 → 标记，不判红）
    multi = {n: v for n, v in segs.items() if len(v) > 1}
    out = {
        "schema": 1, "round_headers": len(segs),
        "max_round": max((int(n) for n in segs), default=0),
        "pairs": pairs, "n_pairs": len(pairs),
        "multi_seg_rounds": sorted(multi, key=int),
        "multi_is_append": "同轮多段 = append-only 追加段（非异主题）",
        "no_pairs": sorted([n for n in segs if n not in pairs], key=int)[:20],
    }
    return out


def check(root=None):
    d = scan(root)
    errors, warnings, rows = [], [], []
    # 判定：映射缺 → 观测报数（不判红，历史段本来没有第N轮）
    if d["round_headers"] and d["n_pairs"] == 0:
        errors.append("计数器归一失败：无法从账本解析出 R↔第N轮 映射")
    rows.append({"item": "CM", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（无映射）；同号多段=append-only 不判红",
                 "note": "计数器归一：R 号 %d 段（max R%d）；映射 R↔第N轮 %d 条；多段轮 %d 个（append-only）"
                         % (d["round_headers"], d["max_round"], d["n_pairs"],
                            len(d["multi_seg_rounds"]))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []
    # 自证：多段标题不算异主题（同 R 多段 = append-only）
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "archive" / "governance").mkdir(parents=True)
        (tmp / "archive" / "governance" / "growth-ledger.md").write_text(
            "## R1 · 甲（\n\n### R1 追加段二\n\n## R2 乙（第2轮）\n", encoding="utf-8")
        d = scan(tmp)
        ok = ok and d["max_round"] == 2 and d["round_headers"] == 2 and d["multi_seg_rounds"] == ["1"]
    except Exception:
        ok = False
    return ok, rows


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    else:
        print(json.dumps(scan(), ensure_ascii=False, indent=1))
