#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pack · 分发包构建（PK，R163）。

## 缺陷

R162 的欠账写得很清楚：**物理分区没做**，两个运行时替代判据都被实测证伪——

  「ENG 下有同名 → engine」永远为真（作者仓即引擎仓，同义反复）
  「写模式追加 vs 全量重写」失效（.specimens-state.json 全量重写但属 state）

结论是：**自用形态下目录归属在运行时不可判**。原因是"归属"不是运行时属性，
它是**分发时的决定**——同一个文件在作者仓里是状态，在别人手里是初始值。
故分区只能发生在打包这一刻，而不是门禁每一轮去猜。

## 第一性

一个文件属 engine 还是 state，判据是**一个问题**：

    把它换成"空"，插件还能不能被理解？

  能  → state（少了记忆，能力仍在）      例：harvest-queue.json / governance/*.md
  不能 → engine（少了它判据体系不成立）  例：.criteria-index.json / scripts/*.py

这个判据可操作、可复核，且与"谁写的""怎么写的"无关——避开了上面两个被证伪的代理。

## 包的两段式接入

    engine 包（本模块产出） → 解包 → bootstrap 造状态骨架 → 门禁开始判

这对应 PORT 判据里的 P3「无史可跑」：新用户拿到的不是"作者的完整仓库"，
而是"能长出自己认知史的空壳"。——交付物是能力，不是历史。

## 自证

`--verify` 会真的解包到临时目录、跑 bootstrap、跑门禁，并把结果打出来。
打包器不自证"包能用"，等于只证明了 zip 命令能跑。
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P          # noqa: E402

ENG = _P.ENGINE_ROOT

# ── 打包清单：显式枚举，不用规则推导 ───────────────────────────
# 为什么显式：规则推导在 R162 试过两条都被证伪。清单是**声明**，可目检、可 diff；
# 推导是**猜测**，猜错的形态永远是"这次刚好没遇到的那种"。
ENGINE_FILES = (
    "SKILL.md",
    # R183：入口说明与典型场景必须随包走。只有 SKILL.md（给宿主读的契约）
    # 而没有 README（给人读的用法/案例），接手方拿到的是能加载但不会用的包。
    "README.md",
    "references/*.md",                     # 认知文档：judgment 的语义载体
    # R174：入口契约必须随能力分发。`inbox/README.md` 是 B 唯一需要读的东西——
    # 只打脚本不打契约，等于给了一扇没有门牌的门：B 拿到包后无从知道可以投递。
    # 数据文件（inbox/*.jsonl）属状态，见 STATE_PATHS。
    "inbox/README.md",
    # archive/ 下的引擎资产：清单由 paths.ENGINE_ARCHIVE_ASSETS 派生（唯一声明源）。
    # 原先在此另抄一份，与 paths.scope_of 的「archive→state」规则给出相反归属——
    # 同一文件两处答案不同，是 M-05 复述漂移的静态形态，R164 起改为派生。
    # 其中：判据登记（删掉判据体系即失去定义）/ 母规则（rule: 落位的解析目标）/
    # 真相源元信息（WO 判据的解析目标）/ 门禁规格 / 机制族等价表 / 落位锚点 /
    # 回归样本的**定义**（不是运行结果）/ 状态机模板（schema 是引擎，data 由项目长）。
) + tuple("archive/" + n for n in _P.ENGINE_ARCHIVE_ASSETS)

# 状态：不进包（用户自己长）。列出来是为了让"为什么不打"可复核，
# 而不是让读者去猜"怎么少了一堆文件"。
STATE_PATHS = (
    "state.json", ".cognition-init.json", ".sink-ledger.json",
    "references/*.json",                   # harvest-queue / waivers / coverage
    "archive/governance",                  # 台账真值（append-only 的落点）
    "archive/cold",                        # 历史轮次
    "archive/*.bak*", "archive/.bak*",     # 备份
    "archive/.port-state.json",            # 运行缓存（可重建）
    "archive/.rotate-state.json",
    "archive/.specimens-state.json",
    # R174：投递数据属状态（B 自己产），契约文档属引擎（见 ENGINE_FILES）。
    # 二者混在一处就会重复 R163 的错误：要么把别人的数据带走，要么把门牌丢掉。
    "inbox/*.jsonl",
    # R174：脱敏别名表是**私存**——tag → 真实项目名。进了包就等于
    # 「对外零可识别」的整个前提被撤销。它不是缓存，是不可分发资产。
    "archive/.project-alias.json",
    # R175：迁移裁定表含**外部项目的绝对路径与资产编号**（src 字段），
    # 与别名表同类：它是本地资产，进包等于把别人的项目位置一起发出去。
    # 归档副本同理——对方的认知原文属对方，不随我方包分发。
    "archive/.game-migration-map.json",
    "archive/cold/game-cognition",
    ".workbuddy",
)


# 状态文件里混着的**知识**：打包时需要"投影"成引擎形态，而不是整份丢掉。
# 实测起点：首版整份丢掉 harvest-queue.json，包里 117 个文件跑门禁报 57 项悬空——
# 引擎文档（references/*.md）大量引用 `H-0054` 这类认知条目，条目在状态文件里。
# 这不是"包打错了"，是**知识与进度混在同一个文件**里：
#   发布历史 → 把作者的进度一起带走（新用户开局就有 484 条已裁定账）
#   不发布   → 丢掉 484 条知识（引擎文档的引用全悬空）
# 正解是投影：保留知识字段，把进度字段重置为初始值。**同一份数据，两种视图**。
KNOWLEDGE_FIELDS = ("id", "text", "evidence", "family", "form", "form_by",
                    "locus", "falsifiable", "locus_by", "locus_why",
                    "landing", "landing_legacy", "landing_by", "landing_note")
PROGRESS_DEFAULT = {"status": "baseline", "due": None, "at": None,
                    "retriage": None, "triage": None, "flow": False,
                    "relocate": None, "anchor_added": None, "landed_note": None}


def project_queue(src_path):
    """把认知队列投影成引擎形态：知识保留，进度归零。"""
    try:
        d = json.loads(Path(src_path).read_text(encoding="utf-8"))
    except Exception:
        return None
    out = {"version": d.get("version"), "schema": d.get("schema"),
           "projected_by": "R163 pack：知识字段保留、进度字段重置",
           "baseline_at": None, "last_run_at": None,
           "baseline_unclassified_rate": None, "last_run_added": 0,
           "entries": []}
    for e in d.get("entries") or []:
        n = {k: e.get(k) for k in KNOWLEDGE_FIELDS if k in e}
        n.update(PROGRESS_DEFAULT)
        out["entries"].append(n)
    return out


# 方法论注册表里属于「知识」的字段：律的定义本身（P/Q/四格/证据）。
# 属于「进度」的：probes/instances/note（本仓已接通哪些 probe、落了哪些实例）。
# 这与 harvest-queue 是同一个模式，不是新机制——第一次踩到是因为
# R173 只把「族→律映射表」当规则打进包，忘了它引用的律注册表也是规则：
# 包内注册表不存在 → bootstrap 生成空表 → 16 条映射全部悬空 → PKA K1 红。
# 归因：**「规则」被按文件名逐个判断，而不是按「谁引用它」判断**。A1 的又一形态。
METHOD_KNOWLEDGE = ("P", "Q", "anchor", "name", "cells", "evidence",
                    "boundary", "boundary_text", "kind")
METHOD_PROGRESS_DEFAULT = {"probes": [], "instances": [], "note": ""}


def project_methods(src_path):
    """把方法论注册表投影成引擎形态：律的定义保留，本仓的接线归零。"""
    try:
        d = json.loads(Path(src_path).read_text(encoding="utf-8"))
    except Exception:
        return None
    ms = d.get("methods") or {}
    if not isinstance(ms, dict) or not ms:
        return None
    out = {"schema": d.get("schema") or 1,
           "projected_by": "R174 pack：律定义保留、probes/instances/note 重置",
           "note": "包内注册表是**定义**，不是本仓的接线状态。新宿主跑 "
                   "migrate_methods.py 可从 references/28、SKILL.md 重建同一份。",
           "methods": {}}
    for k, v in ms.items():
        if not isinstance(v, dict):
            continue
        n = {kk: v.get(kk) for kk in METHOD_KNOWLEDGE if kk in v}
        n.update({kk: (list(vv) if isinstance(vv, list) else vv)
                  for kk, vv in METHOD_PROGRESS_DEFAULT.items()})
        out["methods"][k] = n
    return out


PROJECTIONS = {"references/harvest-queue.json": project_queue,
               "archive/.method-index.json": project_methods}


def manifest():
    """展开清单为 (engine_files, state_files)。"""
    import glob
    import ledger_paths as _lp
    eng, st = [], []
    # R164：账本类文档（lp.LEDGERS 唯一源）不进引擎包。它们在作者仓里已外置到
    # archive/governance/，references/ 只剩一行指针；若把指针打进包，新用户拿到的
    # 是一份「指向不存在文件的导航」——首接即红，且红得莫名其妙。账本的**骨架**
    # 由 bootstrap 在解包后生成（格式在，记录空），这才是「能力不带历史」。
    books = set(_lp.LEDGERS)
    for pat in ENGINE_FILES:
        for p in sorted(glob.glob(str(ENG / pat))):
            f = Path(p)
            if f.is_file() and not (f.parent.name == "references" and f.name in books):
                eng.append(f)
    for pat in STATE_PATHS:
        for p in sorted(glob.glob(str(ENG / pat))):
            f = Path(p)
            if f.is_file():
                st.append(f)
    # scripts/ 整目录属引擎（判据实现）；但排除压缩缓存
    for f in sorted((ENG / "scripts").rglob("*.py")):
        if "__pycache__" not in f.parts:
            eng.append(f)
    return eng, st


def build(out_dir=None, name=None):
    """产出 engine 包（zip）。返回 (path, n_files, bytes, skipped_state)。"""
    eng, st = manifest()
    out_dir = Path(out_dir or (ENG / "dist"))
    out_dir.mkdir(parents=True, exist_ok=True)
    ver = _version()
    zp = out_dir / (name or ("cognition-plugin-%s.zip" % ver))
    n, size, proj = 0, 0, 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in eng:
            rel = f.relative_to(ENG).as_posix()
            z.write(f, "cognition/" + rel)
            n += 1
            size += f.stat().st_size
        for rel, fn in PROJECTIONS.items():
            src = ENG / rel
            if not src.is_file():
                continue
            data = fn(src)
            if data is None:
                continue
            z.writestr("cognition/" + rel,
                       json.dumps(data, ensure_ascii=False, indent=1))
            proj += 1
    return zp, n, size, [f.relative_to(ENG).as_posix() for f in st], proj


def _version():
    """版本号取自 SKILL.md 的 frontmatter，缺则以日期代替（不虚构版本）。"""
    p = ENG / "SKILL.md"
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")[:800]
    except OSError:
        return "unknown"
    import re
    m = re.search(r"^version:\s*([0-9][0-9.\-]*)", txt, re.M)
    if m:
        return m.group(1)
    import time
    return time.strftime("%Y%m%d")


def verify(zp, python=None):
    """真解包 + bootstrap + 门禁。返回 dict。"""
    py = python or sys.executable
    tmp = Path(tempfile.mkdtemp(prefix="cog_pack_"))
    try:
        with zipfile.ZipFile(zp) as z:
            z.extractall(tmp)
        root = tmp / "cognition"
        out = {"files": sum(1 for _ in root.rglob("*") if _.is_file())}
        # R163：验证必须在**真陌生环境**里跑。首版直接继承 os.environ，于是
        # `peers` 的 host 兜底命中了作者机器上真实存在的 peer，寻址律报 2 处挂账失效
        # ——那不是包的问题，是验证环境不严（本会话第二次踩同一个坑：
        # 上一次是只设 HOME 没设 USERPROFILE，Windows 下 Path.home() 读后者）。
        env = dict(os.environ)
        env["HOME"] = str(tmp / "fakehome")
        env["USERPROFILE"] = str(tmp / "fakehome")
        env["COGNITION_PORT_SELFTEST_RUNNING"] = "1"
        env.pop("COGNITION_WORKSPACE", None)
        env.pop("COGNITION_SKILLS_ROOT", None)
        for k in list(env):
            if k.startswith("COGNITION_PEER_"):
                env.pop(k)
        (tmp / "fakehome").mkdir(exist_ok=True)
        # 第一段：未初始化 → 应「一条首次接入」而非崩溃/伪缺陷
        r0 = subprocess.run([py, "scripts/cognition_gate.py", "--json"],
                            cwd=str(root), env=env, capture_output=True, timeout=600)
        try:
            d0 = json.loads(r0.stdout.decode("utf-8", "replace"))
            out["pre_init_rc"] = r0.returncode
            out["pre_init_err"] = len(d0.get("errors") or [])
        except Exception:
            out["pre_init_rc"] = r0.returncode
            out["pre_init_err"] = -1
        # 第二段：bootstrap 后应能判（不是"全绿"，是"能给出判定"）
        rb = subprocess.run([py, "scripts/bootstrap.py", "--state", "."],
                            cwd=str(root), env=env, capture_output=True, timeout=300)
        out["bootstrap_rc"] = rb.returncode
        r1 = subprocess.run([py, "scripts/cognition_gate.py", "--json"],
                            cwd=str(root), env=env, capture_output=True, timeout=600)
        try:
            d1 = json.loads(r1.stdout.decode("utf-8", "replace"))
            out["post_init_rc"] = r1.returncode
            out["post_init_err"] = len(d1.get("errors") or [])
            out["post_init_first"] = (d1.get("errors") or [""])[0][:140]
        except Exception:
            out["post_init_rc"] = r1.returncode
            out["post_init_err"] = -1
            out["post_init_first"] = r1.stderr.decode("utf-8", "replace")[-200:]
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="分发包构建（engine 包）")
    ap.add_argument("--out", default="")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    zp, n, sz, skipped, proj = build(a.out or None)
    res = {"zip": str(zp), "files": n, "raw_bytes": sz,
           "zip_bytes": zp.stat().st_size, "state_skipped": len(skipped),
           "projected": proj}
    if a.verify:
        res["verify"] = verify(zp)
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    print("包：%s" % zp.name)
    print("  引擎文件 %d 个｜源 %d B → 压缩 %d B｜状态未打包 %d 项｜知识投影 %d 份"
          % (n, sz, res["zip_bytes"], len(skipped), proj))
    print("  未打包的状态（用户自己长）：%s" % ", ".join(skipped[:6]))
    if a.verify:
        v = res["verify"]
        print("  解包文件 %d｜未初始化 rc=%s err=%s｜bootstrap rc=%s｜初始化后 rc=%s err=%s"
              % (v["files"], v["pre_init_rc"], v["pre_init_err"],
                 v["bootstrap_rc"], v["post_init_rc"], v["post_init_err"]))
        if v.get("post_init_first"):
            print("  首条：%s" % v["post_init_first"])
