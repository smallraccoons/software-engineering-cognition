#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""memory_search.py — 记忆统一检索入口（把「查认知」接进三层解析层）。

## 为什么存在（「检索一次就没检索到」的机制层根因）

记忆框架的三层解析都是第一性单源，且各自早已在位：
  · paths.py          —— 路径作用域唯一权威（ENGINE/STATE/TARGET 分区，R161）；
  · ledger_paths.py   —— 台账指针唯一解析源（R49，resolve() 把暖层指针接到治理真身）；
  · archive_lookup.py —— 冷存定位检索器（「尺子必须与载体同宽」）。

但此前**没有统一检索入口**：通用检索（grep）不走解析层。实测——在
references/growth-ledger.md（指针文件，正文只剩一行指针）上查号型 0 命中，
真身在 archive/governance/growth-ledger.md（数千行）。工具在、解析层在，
唯独「检索」这条 path 没有消费它们——这是「有 ≠ 被消费」的又一例。

## 第一性修复（非实例级）

不改任何解析器、不新造真相源、不引入宿主外依赖。只把「查认知」接到既有
解析层上：每一类载体先按各自的解析源解析到真身，再进检索。尺子与载体同宽——
凡是承载记忆的载体都进检索射程，且指针一律先解析成真身才计数。

## 载体（按类枚举，不写死文件名）

  · 五本治理台账（paths.LEDGER_NAMES，按类）→ ledger_paths.resolve（指针→治理真身）；
  · archive/governance/*.md 治理真身目录（与台账解析去重）；
  · references/*.md 非台账文档（知识卷）→ 直查；
  · archive/cold/*.md 冷存 → 直查。

## 用法

    python memory_search.py "分母"               # 全载体检索（指针已解析真身）
    python memory_search.py "C-378" --kind ledger  # 只查五本治理台账
    python memory_search.py --carriers            # 列出全部载体与解析状态（诊断）

退出码：0=有命中；1=无命中；2=参数/载体错误。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P          # noqa: E402  作用域唯一权威
import ledger_paths as _LP  # noqa: E402  台账指针唯一解析源

# 载体种类：ledger=五本治理台账（经 resolve）；gov=治理真身目录其余文档；
#           ref=references 非台账知识卷；cold=冷存。
_KINDS = ("ledger", "gov", "ref", "cold")


def iter_carriers(root: Path):
    """枚举全部记忆载体：yield (kind, label, resolved_path)。

    指针载体在此就解析成真身——检索层只看得见真身，永远看不见指针。
    同一路径只出现一次（台账 resolve 与 gov 目录去重）。
    """
    seen = set()

    def emit(kind, label, p):
        key = str(p)
        if key in seen:
            return None
        seen.add(key)
        return (kind, label, p)

    # 五本治理台账（按类，不写死）：指针 → 治理真身（缺则回退暖层）。
    for book in _P.LEDGER_NAMES:
        c = emit("ledger", book, _LP.resolve(root, book))
        if c:
            yield c

    # 治理真身目录里的其余 .md（非台账的治理文档，如 carrier-manifest 等）。
    gov = _LP.gov_dir(root)
    if gov.is_dir():
        for p in sorted(gov.glob("*.md")):
            c = emit("gov", p.name, p)
            if c:
                yield c

    # references 非台账文档（知识卷）：台账指针已由 resolve 覆盖，跳过。
    refs = _P.st("references")
    if refs.is_dir():
        for p in sorted(refs.glob("*.md")):
            if p.name in _P.LEDGER_NAMES:
                continue
            c = emit("ref", p.name, p)
            if c:
                yield c

    # 冷存。
    cold = _P.st("archive/cold")
    if cold.is_dir():
        for p in sorted(cold.glob("*.md")):
            c = emit("cold", p.name, p)
            if c:
                yield c


def search(root: Path, query: str, kinds=None, max_hits: int = 50):
    """全载体检索。返回 (hits, scanned, skipped, truncated)。

    hits = [(kind, label, lineno, line_text)]；大小写不敏感（中文无大小写，
    号型/英文统一小写比对）。max_hits 截断时 truncated=True。
    """
    q = query.lower()
    hits, scanned, skipped, truncated = [], 0, 0, False
    for kind, label, p in iter_carriers(root):
        if kinds and kind not in kinds:
            continue
        if not p.exists():
            skipped += 1
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            skipped += 1
            continue
        scanned += 1
        for i, line in enumerate(text.splitlines(), 1):
            if q in line.lower():
                hits.append((kind, label, i, line.strip()))
                if len(hits) >= max_hits:
                    truncated = True
                    return hits, scanned, skipped, truncated
    return hits, scanned, skipped, truncated


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="记忆统一检索入口（把查认知接进 paths/ledger_paths/archive_lookup 三层解析）")
    ap.add_argument("query", nargs="?", help="检索子串（大小写不敏感）")
    ap.add_argument("--root", default=".", help="状态根（缺省当前目录）")
    ap.add_argument("--kind", action="append", choices=list(_KINDS),
                    help="限定载体种类，可重复（ledger/gov/ref/cold）")
    ap.add_argument("--max", type=int, default=50, help="命中上限（缺省 50）")
    ap.add_argument("--carriers", action="store_true",
                    help="只列出全部载体与解析状态后退出（诊断用）")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    _P.configure(root)  # 单根形态：STATE=TARGET=root，st() 据此解析状态路径
    kinds = set(args.kind) if args.kind else None

    if args.carriers:
        n = 0
        for kind, label, p in iter_carriers(root):
            mark = "OK  " if p.exists() else "MISS"
            print("%s %-6s %-44s %s" % (mark, kind, label, p))
            n += 1
        print("-- 载体 %d 个（指针已解析真身；MISS=解析目标不存在）" % n)
        return 0

    if not args.query:
        ap.error("需要检索子串（或用 --carriers 查看载体清单）")

    hits, scanned, skipped, truncated = search(root, args.query, kinds, args.max)
    for kind, label, i, line in hits:
        print("%s:%d  %s" % (label, i, line))
    print("-- 命中 %d / 扫描载体 %d / 跳过 %d%s" %
          (len(hits), scanned, skipped, " / 已截断(加 --max 提高)" if truncated else ""))
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())