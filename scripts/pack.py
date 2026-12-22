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

import hashlib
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
    "references/*.md",                     # 认知文档：judgment 的语义载体
    # R229/#31：来源注册表声明表——sources.py 的 REGISTRY 在 import 期从此文件装载，
    # 不构成可选项：缺了它 sources.py 直接 RuntimeError（fail-closed），PKA 隔离副本
    # 首接即红。这是「新增引擎资产忘了登记清单」的第 3 次（前两次 .family-method-map /
    # .host-capability）：被判据读取且不含项目数据的声明文件属 engine，须显式随包走。
    # 不逐处补白（不在 bootstrap 里另造一份），只登记唯一声明源。
    "scripts/sources/sources.json",
    # 散件引擎资产：paths.ENGINE_EXTRA（README / inbox 契约 / 用例定义 / 寻址挂账表）。
    # 与 archive 清单同判据：换成空，插件还能不能被理解或被判据读取？不能 ⇒ engine。
    # 这里是**派生**，不另抄一份——R240 修的正是「同一文件两处答案」。
    # archive/ 下的引擎资产：清单由 paths.ENGINE_ARCHIVE_ASSETS 派生（唯一声明源）。
    # 原先在此另抄一份，与 paths.scope_of 的「archive→state」规则给出相反归属——
    # 同一文件两处答案不同，是 M-05 复述漂移的静态形态，R164 起改为派生。
    # 其中：判据登记（删掉判据体系即失去定义）/ 母规则（rule: 落位的解析目标）/
    # 真相源元信息（WO 判据的解析目标）/ 门禁规格 / 机制族等价表 / 落位锚点 /
    # 回归样本的**定义**（不是运行结果）/ 状态机模板（schema 是引擎，data 由项目长）。
) + tuple(_P.ENGINE_EXTRA) + tuple("archive/" + n
                                  for n in _P.ENGINE_ARCHIVE_ASSETS)

# 状态：不进包（用户自己长）。列出来是为了让"为什么不打"可复核，
# 而不是让读者去猜"怎么少了一堆文件"。
STATE_PATHS = (
    "state.json", ".cognition-init.json", ".sink-ledger.json",
    "references/*.json",                   # harvest-queue / coverage / 各类队列（判据输入见 ENGINE_EXTRA）
    "archive/governance",                  # 台账真值（append-only 的落点）
    "archive/cold",                        # 历史轮次（被暖层指针消费的知识正文已在 paths.ENGINE_ARCHIVE 登记，manifest 按 engine 优先排除）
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
                    # R239：anchor_why 是「这条认知为什么能落在该锚点」的理由，
                    # 属知识不属进度；旧投影把它当进度丢弃，PKA K1 实测抓出
                    # WD-30 的证据（harvest-queue.json#anchor_why）在包内消失。
                    "anchor_why",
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
    _eng_ids = {x.resolve() for x in eng}
    for pat in STATE_PATHS:
        for p in sorted(glob.glob(str(ENG / pat))):
            f = Path(p)
            # R239：同一文件不得既是 engine 又是 state。显式登记为 engine 的
            # references/*.json（如 legacy-coverage-cases）被宽状态规则再次命中时，
            # skipped_state 会把它报成"被排除"，与实际打包相反（M-05 双答案）。
            if f.is_file() and f.resolve() not in _eng_ids:
                st.append(f)
    # scripts/ 整目录属引擎（判据实现）；但排除压缩缓存与过程产物。
    # R409 加固（非实例修复）：rglob("*.py") 曾把 .bak-cogtopo-1222-RC1.py
    # 当判据实现收进载荷并写进引擎清单（gitignore 管 git，管不到打包器——
    # 同一物理量两处答案）。第一性：载荷是判据知识闭包，备份/临时件是过程
    # 残影，换成空判据体系不受损 ⇒ 永不属 engine。点号开头与 bak/tmp 形态
    # 一律排除，与 STATE_PATHS 的备份排除口径对齐；未来新备份形态无需再打补丁。
    for f in sorted((ENG / "scripts").rglob("*.py")):
        if "__pycache__" in f.parts or f.name.startswith(".") \
                or ".bak" in f.name:
            continue
        eng.append(f)
    return eng, st


def payload():
    """分发/安装的**唯一载荷定义**（R240）。返回 [(rel, bytes)]，已按 rel 排序。

    为什么要有这一层：此前"装什么"有两份互不相同的定义——`build()` 用的
    ENGINE_FILES+PROJECTIONS（164+2），DSH 适配器自己算的闭包（118，且不含
    archive/）。两个答案都自称是"这个插件的知识闭包"，于是 DSH 装上后门禁
    直接 exit=2「状态根未初始化」——它拿到的根本不是可跑的最小集。
    这与 R239 修的 `.stores.json#engine_asset` 双声明是同一缺陷类：**同一物理量
    有两个实现**。故 zip 与各宿主安装点都从这里取，谁都不再自算。

    投影（PROJECTIONS）在这里渲染成 bytes：安装点拿到的是**投影后**的形态，
    与包内逐字节一致——否则"同一个 artifact_hash"只是口号。
    """
    eng, _ = manifest()
    out = []
    for f in eng:
        rel = f.relative_to(ENG).as_posix()
        out.append((rel, f.read_bytes()))
    for rel, fn in PROJECTIONS.items():
        src = ENG / rel
        if not src.is_file():
            continue
        data = fn(src)
        if data is None:
            continue
        out.append((rel, json.dumps(data, ensure_ascii=False,
                                    indent=1).encode("utf-8")))
    # R247：同一 rel 只允许一个载荷条目。archive/.method-index.json 既被登记为
    # ENGINE_ARCHIVE（让 scope_of 判 engine，消除归属双答案），又在 PROJECTIONS
    # 里投影（给它看的正确形态）——两条路径都合法，但 zip 里同名条目重复会
    # 触发 Duplicate name 且解压顺序隐式决定内容。投影版是设计意图，故按 rel
    # 去重并保留后者（dict 保序，投影在 manifest 之后追加）。这是不变量，不是
    # 为某一个文件打补丁：任何未来的清单重叠都不得产出双入口。
    seen = {}
    for rel, data in out:
        seen[rel] = data
    out = sorted(seen.items(), key=lambda x: x[0])
    return out


def artifact_hash(entries=None):
    """载荷的内容寻址身份。返回 (总哈希, {rel: sha256})。

    只有一件用途：让「这个宿主装的是哪个产物」可判。时间戳证明"装过"，
    文件数证明"数量像"，都不证明"装的是同一版"。
    """
    entries = payload() if entries is None else entries
    total = hashlib.sha256()
    per = {}
    for rel, data in entries:
        d = hashlib.sha256(data).hexdigest()
        per[rel] = d
        total.update(rel.encode("utf-8"))
        total.update(b"\0")
        total.update(d.encode("ascii"))
        total.update(b"\n")
    return total.hexdigest(), per


def build(out_dir=None, name=None):
    """产出 engine 包（zip）。返回 (path, n_files, bytes, skipped_state)。"""
    ents = payload()
    _, st = manifest()
    out_dir = Path(out_dir or (ENG / "dist"))
    out_dir.mkdir(parents=True, exist_ok=True)
    ver = _version()
    zp = out_dir / (name or ("cognition-plugin-%s.zip" % ver))
    n, size, proj = 0, 0, 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in ents:
            z.writestr("cognition/" + rel, data)
            n += 1
            size += len(data)
            if rel in PROJECTIONS:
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
        # R246：发布版的第一不变量是「解包即载荷」。把解包目录按**安装动作**
        # 落地一次（幂等，应 0 变更）并写回执，再对账——zip 与安装点从此用同一条
        # 判据（artifact_hash），而不是「zip 能解压」这种弱代理。
        try:
            import install_receipt as _IR
            _ins = _IR.install(root)
            _rv = _IR.verify(root)
            out["receipt_state"] = _rv["state"]
            out["receipt_extras"] = len(_rv["extras"])
            out["receipt_changed"] = _ins.get("changed")
            # R246：回执的 `source_root` 指向**作者开发根**。留在解包目录里，后面
            # 两段门禁就会把作者仓库当状态根读（R163 同一坑：验证环境不严，测的
            # 不是包而是作者机器）。回执已对账完毕，此处删掉，让后续两段仍是
            # 「真陌生环境」——解包目录只代表它自己。
            (root / ".install-receipt.json").unlink(missing_ok=True)
        except Exception as _exc:  # noqa: BLE001
            out["receipt_state"] = "error:%s" % str(_exc)[:60]
            out["receipt_extras"] = -1
            out["receipt_changed"] = -1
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
        # R247（JR-152 挂账收口）：hook 冒烟段。发布态最后一公里——
        # 在「未初始化的陌生解包目录」喂 SessionStart 给 hook_adapter，验证：
        # ① 进程不崩（rc=0）② 输出合法 JSON 且 continue:true
        # ③ 无状态根时报 INSTALLED 而非 MISSING（R244 回归点）。
        # 只验协议与状态判定，不验注入语义（那是宿主侧 MANUAL）。
        try:
            _hook_in = json.dumps({"hook_event_name": "SessionStart"}).encode("utf-8")
            # 刻意从解包产物取脚本（不是 paths.eng()）：冒烟的对象是**这份发布包**，
            # 用作者开发根的脚本就变成"测源不测包"（R163 同一坑）。expr 是解包副本，
            # 语义与 scope_split 判据假设的"目标项目状态根 root"不同，故变量名不叫 root。
            _unpacked_hook = root.joinpath("scripts", "hook_adapter.py")
            rh = subprocess.run([py, str(_unpacked_hook)],
                                input=_hook_in, cwd=str(root), env=env,
                                capture_output=True, timeout=60)
            out["hook_rc"] = rh.returncode
            try:
                _hj = json.loads(rh.stdout.decode("utf-8", "replace"))
                out["hook_continue"] = bool(_hj.get("continue"))
                _ctx = ((_hj.get("hookSpecificOutput") or {}).get("additionalContext") or "")
                out["hook_installed"] = ("引擎=INSTALLED" in _ctx)
            except Exception:
                out["hook_continue"] = False
                out["hook_installed"] = False
        except Exception as _exc:  # noqa: BLE001
            out["hook_rc"] = -1
            out["hook_continue"] = False
            out["hook_installed"] = False
            out["hook_err"] = str(_exc)[:60]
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
        print("  解包文件 %d｜回执 %s（变更 %s，非载荷 %s）｜未初始化 rc=%s err=%s｜"
              "bootstrap rc=%s｜初始化后 rc=%s err=%s"
              % (v["files"], v.get("receipt_state"), v.get("receipt_changed"),
                 v.get("receipt_extras"), v["pre_init_rc"], v["pre_init_err"],
                 v["bootstrap_rc"], v["post_init_rc"], v["post_init_err"]))
        print("  hook 冒烟 rc=%s｜continue=%s｜无状态报INSTALLED=%s"
              % (v.get("hook_rc"), v.get("hook_continue"), v.get("hook_installed")))
        if v.get("post_init_first"):
            print("  首条：%s" % v["post_init_first"])
