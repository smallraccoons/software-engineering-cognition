# -*- coding: utf-8 -*-
"""layout_hygiene · 格局体检（R45+；R364 从 budget_governor 抽出，职责独立、主控制器 <1000 行）。

两个物理量：A 跟踪备份=git index 成员资格∩备份形态（ERROR）；B 散乱备份=文件系统
布局在 .rollback 托管位之外（WARN，GC 托管/归位出口）。从预算控制器抽出不改变语义/调用名。
"""
import os
import subprocess
from pathlib import Path


def _is_backup_shape(n):
    """备份形态谓词（名字字符串）：点族 .bak*/.orig + 下划线族 _bak_。

    R45+ 格局治理（Stage C/D）：_bak_ 族不含 ".bak" 点标记，原 _is_snapshot 不认，
    于是 measure/gc 对它永久不可见——与 gitignore 缺口同族的「识别机制短一层」。
    谓词与 .gitignore 备份段同一形态集合（判据的物理量 = 缺陷的物理量）。
    """
    return (".bak" in n) or (".orig" in n) or ("_bak_" in n)


# R409 非实例修复：公开别名——跨模块复用本谓词的唯一入口。
# 为什么需要：派生清单的源哈希基准（negderived._srcs / self_health._src_hash 扫
# scripts/*.py）必须与隔离副本剔除面（port_audit._copy_plugin 剔 *.bak/.bak* 等）
# 同谓词。否则主仓哈希含备份形态文件（如 scripts/.bak-cogtopo-1222-RC1.py）而副本
# 不含 → 同一份清单在主仓判「新」、在隔离副本永判「陈旧」——PORT 自指死锁的根因
# （实测：红形态清单 2ef7b0c7≠2c0f87e0、自身健康视图 e84c74ee≠c506d12d，差的就是
# 这一个 .bak 文件）。各模块不再各写各的备份谓词，单一真相源。
is_backup_shape = _is_backup_shape


def _git_tracked(root):
    """git index 成员资格（跟踪维度的权威源）。git 不可用/非仓库 → None。

    为什么权威源是 index 而非磁盘存在性：跟踪备份的缺陷量 =「会随分发面（npm 包/
    clone）与历史面传播」，这个量由 index 成员资格决定——git rm --cached 之后磁盘
    残留只是文件，不再是分发问题；反之磁盘没有但 index 里还挂着（删除未暂存），
    checkout 即复活，仍是缺陷。
    """
    try:
        r = subprocess.run(["git", "ls-files", "-z"], cwd=str(root),
                           capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    out = r.stdout.decode("utf-8", "replace")
    return {x for x in out.split("\0") if x}


def layout_hygiene(root):
    """格局体检（LH）：备份布局缺陷的两个物理量，逐条对齐（R45+ 格局治理 Stage D）。

    缺陷 A「跟踪备份」：量 = git index 成员资格（_git_tracked ∩ 备份形态谓词）。
      → ERROR。这是分发包/历史面污染，必须解除跟踪（git rm --cached）。
    缺陷 B「散乱备份」：量 = 文件系统布局（机制托管位之外的备份形态）。
      → WARN。gc_snapshots 第 3 节有 TTL 回收通道，报出来即有出口，不阻断。

    射程完备性（R102 母题自查）：扫描集合 = os.walk 全树，仅剪 .git/node_modules
    与机制托管位 .rollback（后者有保留策略，属「在治」而非「化外」）。
    退化不静默：git 不可用时缺陷 A 维度明报「不可判」，不冒充通过。
    """
    root = Path(root)
    errors, warnings = [], []
    tracked = _git_tracked(root)
    tracked_bad = []
    if tracked is None:
        warnings.append("git index 维度不可判（git 不可用或非仓库）——缺陷 A 未报，非判通过")
    else:
        tracked_bad = sorted(t for t in tracked
                             if _is_backup_shape(t.rsplit("/", 1)[-1]))
        for t in tracked_bad:
            errors.append("跟踪备份 %s——应 git rm --cached（分发面/历史面污染）" % t)
    scattered, scanned = [], 0
    for dirpath, dirnames, filenames in os.walk(str(root)):
        base = Path(dirpath)
        keep = []
        for d in dirnames:
            if d in (".git", "node_modules"):
                continue
            dp = base / d
            if _is_backup_shape(d):
                if ".rollback" not in dp.parts:
                    scattered.append(str(dp.relative_to(root)) + "/")
                continue          # 备份目录不下钻：内容随目录一并判、一并回收
            keep.append(d)
        dirnames[:] = keep
        for f in filenames:
            scanned += 1
            fp = base / f
            if ".rollback" in fp.parts:
                continue
            if _is_backup_shape(f):
                scattered.append(str(fp.relative_to(root)))
    scattered.sort()
    for s in scattered:
        warnings.append("散乱备份 %s——应 gitignore（防跟踪）或由 gc 超期回收" % s)
    return {"errors": errors, "warnings": warnings,
            "tracked_bad": tracked_bad, "scattered": scattered,
            "scanned_files": scanned, "git": tracked is not None}
