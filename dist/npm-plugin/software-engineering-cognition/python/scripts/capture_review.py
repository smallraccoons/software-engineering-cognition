#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消费捕获复盘 · 实践引用挖掘（只读 · 机制+控制点 · 反通胀）

问题（用户 12-27 裁定）：真实消费常「有实践引用而未捕获」——被动等 surfacing
命中会漏。surfacing 按 pool/age 排序，常与当前工作域不相关（如 age409 的 N-371
被选却与本轮无关），于是「形式上没 surfaced」被误当成「真的没消费」。但每一轮实践
必然触及以往认知，10 轮以上必落下多个实践消费；只是没被捕获，不是不存在。

本工具主动挖掘近 N 天 practice-log 中的认知引用，与 reuse-engagement 已记录消费
对照，把「实践有引用但复用计数低」的条目 surfaced 为**捕获候选**。

控制点（落在机制，不落在认知文本）：
  - 实践完追加：每轮实践收口后运行，捕获本轮真实应用而未记的认知。
  - 多轮复盘追加：复盘时运行 --days 30，补捕获历轮漏记的真实消费。

反通胀硬边界：
  - 本工具**只读、只 surfaced 候选，绝不自动记录**；唯一写入口仍是
    reuse_engagement.py --record（fail-closed·append-only）。
  - 候选 ≠ 消费：须核验「本 round 真实把该认知应用于某决策」才 --record；
    核验为非真相关 → 不记（surfacing/引用是提示非义务，不为抬 rate 凑数）。
  - 记录类 C/D/R 认知回流豁免（消费可见但计入 reference 轴、不计 absorbed）。
"""
import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
COG_RE = re.compile(r"\b([CMNDR])-(\d{1,4})\b")
RECORD_PREFIXES = {"C", "D", "R"}  # 记录类·回流豁免·消费计入 reference 轴不计 absorbed


def load_recorded(root):
    """reuse-engagement.jsonl → (cognition→计数, 最近事件列表)。"""
    jf = root / "archive" / "governance" / "reuse-engagement.jsonl"
    counts, recent = {}, []
    if jf.exists():
        for line in jf.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            cog = ev.get("cognition")
            if cog:
                counts[cog] = counts.get(cog, 0) + 1
                recent.append(ev)
    return counts, recent


def scan_practice_refs(root, days):
    """近 N 天 practice-log/*.md 的认知引用 → {cognition: [{file,line,snippet}]}。"""
    pdir = root / "practice-log"
    refs = {}
    if not pdir.exists():
        return refs
    cutoff = datetime.now() - timedelta(days=days)
    for f in sorted(pdir.glob("*.md")):
        try:
            fdate = datetime.strptime(f.stem, "%Y-%m-%d")
        except ValueError:
            continue
        if fdate < cutoff:
            continue
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for ln, line in enumerate(lines, 1):
            for m in COG_RE.finditer(line):
                cog = "%s-%s" % (m.group(1), m.group(2))
                refs.setdefault(cog, []).append(
                    {"file": f.name, "line": ln, "snippet": line.strip()[:70]})
    return refs


def main():
    ap = argparse.ArgumentParser(description="消费捕获复盘（只读·候选须核验·记录走 --record 正门）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--days", type=int, default=7, help="扫描近 N 天实践日志（复盘补捕获用 30）")
    ap.add_argument("--limit", type=int, default=15, help="候选输出上限")
    args = ap.parse_args()
    root = Path(args.root)

    recorded, recent = load_recorded(root)
    refs = scan_practice_refs(root, args.days)

    # 捕获候选：实践有引用、但复用计数 < 2（尚未被充分消费）
    cands = []
    for cog, occ in refs.items():
        cnt = recorded.get(cog, 0)
        if cnt < 2:
            kind = "记录类(回流豁免·reference轴)" if cog[0] in RECORD_PREFIXES \
                else "机制/认知(潜在吸收杠杆)"
            cands.append((cog, cnt, kind, occ))
    # 排序：M/N 吸收杠杆优先 → 引用次数多者优先 → 编号
    cands.sort(key=lambda x: (0 if x[0][0] in "MN" else 1, -len(x[3]), x[0]))

    out = []
    out.append("消费捕获复盘（只读·候选须核验·记录走 reuse_engagement --record 正门）")
    out.append("控制点：实践完追加 / 多轮复盘追加（--days 30）")
    out.append("近 %d 天 practice-log 认知引用 %d 个 · 已记录消费 %d 条"
               % (args.days, len(refs), len(recent)))
    out.append("")
    out.append("【捕获候选】实践有引用但复用<2 —— 核验「本 round 真实应用了它于某决策」才 --record：")
    if not cands:
        out.append("  （无 · 近 %d 天实践引用均已被充分消费或无引用）" % args.days)
    for cog, cnt, kind, occ in cands[:args.limit]:
        out.append("  %-8s 复用%d  %s  引用%d处" % (cog, cnt, kind, len(occ)))
        for o in occ[:2]:
            out.append("      └ %s:%d  %s" % (o["file"], o["line"], o["snippet"]))
    if len(cands) > args.limit:
        out.append("  …另 %d 个候选（--limit 调上限）" % (len(cands) - args.limit))
    out.append("")
    out.append("【近期已记录消费】")
    if not recent:
        out.append("  （无记录）")
    for ev in recent[-5:]:
        out.append("  %-6s %-8s %s" % (ev.get("round", "?"), ev.get("cognition", "?"),
                                        (ev.get("decision", "") or "")[:46]))
    out.append("")
    out.append("纪律：候选≠消费——须核验真实应用才 --record；非真相关→不记")
    out.append("（surfacing/引用是提示非义务，反通胀·rate 是副产品不是目标）。")
    print("\n".join(out))


if __name__ == "__main__":
    main()