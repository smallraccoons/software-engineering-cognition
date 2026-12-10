#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实现源全集：判据扫描射程的**单一真相源**。

缺陷（R156 实测，非推断）
------------------------
`scripts/` 下有一个以 `.py` 结尾的备份 `_bak_gate_<ts>.py`，于是
`criteria_taxonomy` 把它当成实现源扫描，报「38 条判据未归入单元」——而这 38 条
全是备份里的 `check_*`。数字对不上只是**症状**，根因是「哪些文件算实现源」
从没有单一真相源：`criteria_taxonomy:46`、`scope_check:91`、`index_audit:64`
三处各写一遍 `os.listdir(d)` + `endswith(".py")`，各修一次、各漏一次。

这正是既有母规则的第三个载体：同一缺陷的物理量是「实现源集合被快照污染」，
不是「某个文件该删」。故收成一处，并遵守**任何排除都必须报数**——
否则「排除」与「缺陷消失」在输出上无法区分。

判据量说明：本模块只定义「谁算源」，不判断据对错；它自己不参与判据全集
（文件里没有 `check_*`），因此不会给自己造一条需要登记的自指判据。
"""
import os

# 快照/回滚/临时文件标记。用**组合标记**而非裸 "bak"，避免误伤 backfill 之类。
SNAPSHOT_MARKERS = ("_bak", ".bak", "bak_2", "bak3", ".bak-", "bak_r", "_old",
                    ".orig", ".rej", "~", "_snap_")


def is_snapshot(name):
    n = (name or "").lower()
    return any(m in n for m in SNAPSHOT_MARKERS)


def iter_sources(scripts_dir):
    """返回 (sources, excluded)。excluded 每项带 why，供调用方报数。"""
    d = str(scripts_dir)
    if not os.path.isdir(d):
        return [], [{"file": d, "why": "scripts 目录不存在（射程为空＝无从判读，不得判通过）"}]
    sources, excluded = [], []
    for n in sorted(os.listdir(d)):
        if not n.endswith(".py"):
            continue
        if is_snapshot(n):
            excluded.append({"file": n, "why": "快照/回滚副本：不是实现源"})
            continue
        sources.append(n)
    return sources, excluded


def reason_note(excluded):
    """统一的排除报数语，避免各调用点自己编措辞。"""
    if not excluded:
        return "快照排除 0"
    return "快照排除 %d（%s）" % (len(excluded), ", ".join(x["file"] for x in excluded[:4])
                              + ("…" if len(excluded) > 4 else ""))
