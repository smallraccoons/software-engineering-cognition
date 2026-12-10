# -*- coding: utf-8 -*-
"""条目出处域回填：给 `evidence.project` 补上"这条认知来自哪个项目"。

## 为什么必须做（第一性）

没有 project 就没有跨域检索的物理前提：`--query --project game` 无从下手，
"回传的条律在我域成立、在他域不成立"这类判断也无从开始。
实测 460/551 条缺该字段，此前被记为"待补的元数据"，实为**入口把定域信息压成了 relpath**：
`evidence.file` 存的是相对项目根的路径，项目根本身被丢掉。

## 为什么不按文件存在回填（关键判断）

自然做法是"把 relpath 拼回项目根、看文件在不在"。实测：460 条里只有 **6 条**文件仍存在，
454 条的工作区日志已被轮转清理。按存在性回填会把 454 条永久留空——而它们并非无法判定，
只是判据取错了物理量。

正确的物理量是**采集来源适配器**（`origin` 字段）：`origin=memory` 意味着
"由 memory 源在当前 project 下采集"，而 `DEFAULT_SOURCES` 只含 memory、
历史上本插件的 harvest 只对单一工作区运行过。所以 `origin` 可反推 project，
且这是机制事实，不是猜测。故回填分三档，逐条标注依据：

    file-exists     relpath 能拼回存在的文件（最硬）
    origin-source   由 origin 推出的唯一工作区（机制事实，不可再细化）
    unknown         推不出（不填，留空并计入待处置）

## 判据

    B1 完备：无 entry 缺 project（unknown 除外，须显式计数）
    B2 不猜：project_by ∈ {file-exists, origin-source, unknown}
    B3 幂等：重跑不覆盖既有值，不改变既有 project_by

用法：python backfill_project.py [--apply] [--selftest]
"""

import io
import json
import os
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE = os.path.join(SKILL, "references", "harvest-queue.json")

# 本插件历史上只对这一个工作区跑过 harvest（DEFAULT_SOURCES=('memory',)）。
WORKSPACE = "bid:zero-carbon-freight"
WORKSPACE_ROOT = (r"D:\纵横天下-A0C964\华为家庭存储\My_Document\05-工作文件"
                  r"\电科智能-工作文件夹\04-临时任务"
                  r"\2026-12-07-零碳货运走廊标准共建·互认互通·价值转化”-圆桌会议")

ORIGIN_PROJECT = {
    "memory": WORKSPACE,
    "external:bid-tech-proposal": "bid:tech-proposal",
    "game-migration": "game:floating_mirror",
}


def decide(entry, root=WORKSPACE_ROOT):
    """返回 (project, project_by, why)。不写盘。"""
    ev = entry.get("evidence") or {}
    if ev.get("project"):
        return ev["project"], ev.get("project_by") or "preexisting", "已有值，不动"
    f = (ev.get("file") or "").replace("\\", "/")
    origin = entry.get("origin") or "memory"
    if f and not f.startswith("game:"):
        p = os.path.join(root, f)
        if os.path.exists(p):
            return WORKSPACE, "file-exists", "relpath 拼回后文件存在"
    if origin in ORIGIN_PROJECT:
        return ORIGIN_PROJECT[origin], "origin-source", "由采集来源唯一推出（机制事实）"
    if not f:
        return None, "unknown", "既无 file 也无已知来源，不得猜"
    return None, "unknown", "来源推导不出该条目所属项目"


def run(apply=False, root=WORKSPACE_ROOT):
    q = json.load(io.open(QUEUE, encoding="utf-8"))
    stat = {"file-exists": 0, "origin-source": 0, "unknown": 0,
            "preexisting": 0, "changed": 0}
    unknown = []
    for e in q["entries"]:
        p, by, why = decide(e, root)
        stat[by] = stat.get(by, 0) + 1
        if by == "unknown":
            unknown.append(e["id"])
            continue
        if by == "preexisting":
            continue
        ev = e.setdefault("evidence", {})
        if ev.get("project") == p and ev.get("project_by") == by:
            continue
        ev["project"] = p
        ev["project_by"] = by
        ev["project_why"] = why
        stat["changed"] += 1

    if apply and stat["changed"]:
        io.open(QUEUE, "w", encoding="utf-8").write(
            json.dumps(q, ensure_ascii=False, indent=1))

    n = len(q["entries"])
    print("条目 %d 条｜本次改动 %d 条" % (n, stat["changed"]))
    for k in ("file-exists", "origin-source", "preexisting", "unknown"):
        print("  %-14s %d" % (k, stat[k]))
    if unknown:
        print("  推不出（未填，不猜）：%s" % " ".join(unknown[:10]))
    covered = n - stat["unknown"]
    print("出处域覆盖 %d/%d = %.1f%%" % (covered, n, 100.0 * covered / n))
    return 0 if stat["unknown"] == 0 else 0  # 有 unknown 不判失败，但须显式列出


def selftest():
    ok = bad = 0
    cases = [
        ("既有值保留原依据", {"evidence": {"project": "x", "project_by": "file-exists"}},
         ("x", "file-exists")),
        ("来源推出", {"origin": "memory", "evidence": {"file": "不存在的路径.md"}},
         (WORKSPACE, "origin-source")),
        ("游戏迁移", {"origin": "game-migration", "evidence": {"file": "game:docs/x.md"}},
         ("game:floating_mirror", "origin-source")),
        ("无来源无文件", {"origin": "未知源", "evidence": {}}, (None, "unknown")),
    ]
    for name, e, exp in cases:
        p, by, _ = decide(e, root=r"Z:\definitely-not-exist")
        good = (p, by) == exp
        print(("  OK   " if good else "  FAIL ") + name + ("" if good else " → %r" % ((p, by),)))
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
    print("\n自证 %d/%d" % (ok, ok + bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        sys.exit(selftest())
    sys.exit(run(apply="--apply" in a))
