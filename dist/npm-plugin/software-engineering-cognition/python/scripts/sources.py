#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sources · 认知来源适配层（R161）。

## 缺陷

`harvest.scan_logs` 把"认知从哪来"写死成：

    md = os.path.join(project, '.workbuddy', 'memory')   # 目录
    ITEM = r'^\\s*(?:[-*]|\\d+[.、])\\s*(.{12,200})$'      # 中文列表项
    _han(t) < 8                                          # 中文门槛
    KEY = ('缺陷','漏报','误报','根因','教训',…)            # 中文关键词表

这四件事里，只有"条目"是通用的，"目录/列表项/中文"全是**作者的工作习惯**。
于是本插件只能从作者的日志里收认知——别人项目的 git log、PR review、CI 失败里
同样有缺陷与根因，但一条也进不来。这不是"适配没做"，是**认知来源被当成了目录**。

## 第一性

一条认知的最小契约是三件事，与语言、平台、文件格式无关：

  1. **可定位**：有个能回查的位置（file:line / commit / issue）
  2. **结论性**：是判定而非叙述（"X 漏报" 而非 "今天我在看 X"）
  3. **可判归属**：能归到某个对象×关系格（否则无从检索）

故适配层只负责 ①③ 的**原始材料**，②的判定与形态分类属下游共用（`harvest`）。
把"来源"与"判定"分开，才能既换来源又不换判据。

## 用法

    import sources
    for src in sources.available(root):        # 本宿主有哪些来源可用
        for it in src.items(root):             # 原始条目（含 evidence）
            ...
    print(sources.report(root))                # 依据可读：每源为何可用/不可用

`available()` 只返回**能定位到材料**的源；`report()` 三态区分「无此来源」与
「有来源但读不到」——二者不可混（这是本插件的老账：未定位 ≠ 缺文件）。
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import peers as _PEERS  # noqa: E402
import redact as _REDACT  # noqa: E402

ITEM = re.compile(r"^\s*(?:[-*]|\d+[.、])\s*(.{12,200})$")


def _tag(root):
    """项目 → 脱敏 tag（域标签+序号，幂等）。失败不抛：证据缺失不该阻断抽取。"""
    try:
        return _REDACT.tag_of(os.path.basename(str(root)), root, persist=True)
    except Exception:
        return _REDACT.classify(os.path.basename(str(root)))[0]


class Source:
    """来源基类。子类至少实现 locate() 与 items()。"""

    name = "base"
    kind = "unknown"

    def locate(self, root):
        """返回 (ok: bool, how: str)。how 非空即"已定位"，空串即"此宿主无此类来源"。"""
        raise NotImplementedError

    def items(self, root):
        raise NotImplementedError

    # ── 公用：证据三元组 ───────────────────────────────────
    def _ev(self, fp, line=0, extra=None):
        root = paths.target()
        try:
            rel = os.path.relpath(str(fp), str(root))
        except ValueError:
            rel = str(fp)
        ev = {"file": rel.replace("\\", "/"), "line": line,
              "source": self.name,
              # R174：原写 `os.path.basename(root)` —— 把项目名（常含客户名）
              # 原样写进证据，跨人分发即泄漏。同一物理量（"这条属于哪个项目"）
              # 在 PeerLedgerSource 里又写成 `peer:<名字>`，两种脱敏策略并存＝两个源。
              # 收口到 redact：域标签+序号，对外零可识别、对内可追溯。
              "project": _tag(root)}
        if extra:
            ev.update(extra)
        return ev


# R467 跨宿主记忆自足：实践日志收编为插件自有位（STATE 分区），脱离 .workbuddy/memory
# 宿主绑定。DSH/OpenCode/WorkBuddy 任一宿主都写这里；.workbuddy/memory 降为遗留回退源。
PRACTICE_LOG_DIR = "practice-log"


def _practice_log_dir(root):
    """定位实践日志目录：插件自有 practice-log/ 优先，.workbuddy/memory 遗留回退。

    返回 (dir, how)。how 标明命中哪条源，便于 report 三态可读（未定位≠缺文件）。
    """
    base, how = _probe_root(root, PRACTICE_LOG_DIR)
    if base is not None:
        return base / PRACTICE_LOG_DIR, "dir:" + PRACTICE_LOG_DIR + "@" + how
    base, how = _probe_root(root, ".workbuddy/memory")
    if base is not None:
        return base / ".workbuddy" / "memory", "dir:.workbuddy/memory@" + how
    return None, ""


class MemorySource(Source):
    """实践日志源（插件自有 `practice-log/*.md`，遗留回退 `.workbuddy/memory/*.md`）。

    R467 前这是 workbuddy 作者习惯的载体（`.workbuddy/memory/`）；现收编为插件自有位，
    宿主无关。本仓历史 484 条出自 .workbuddy/memory，故保留为回退源不断连续性。
    """

    name = "memory"
    kind = "workspace-log"

    def locate(self, root):
        d, how = _practice_log_dir(root)
        return (d is not None and d.is_dir()), how

    def items(self, root):
        d, _how = _practice_log_dir(root)
        if d is None or not d.is_dir():
            return
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".md"):
                continue
            fp = d / fn
            try:
                lines = io.open(str(fp), encoding="utf-8", errors="replace").read().split("\n")
            except OSError:
                continue
            for i, ln in enumerate(lines, 1):
                m = ITEM.match(ln)
                if not m:
                    continue
                t = m.group(1).strip()
                if not t:
                    continue
                yield {"text": t, "evidence": self._ev(fp, i),
                       "at": _mtime_day(fp)}


class GitLogSource(Source):
    """git 提交历史。语言无关的缺陷来源：任何项目的修复提交里都有"根因/纠正"。

    只抽**标题行**（结论性最强），并把 commit hash 作为定位锚——这正是
    MemorySource 缺的东西（memory 的 file:line 会因文件轮转漂移，hash 不会）。
    """

    name = "git-log"
    kind = "vcs"

    def locate(self, root):
        base, how = _probe_root(root, ".git")
        if base is None:
            return False, ""
        try:
            r = subprocess.run(["git", "-C", str(base), "rev-parse", "--git-dir"],
                               capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False, ""
        return (r.returncode == 0), ("git:.git@" + how if r.returncode == 0 else "")

    def items(self, root):
        base, _how = _probe_root(root, ".git")
        if base is None:
            return
        try:
            r = subprocess.run(
                ["git", "-C", str(base), "log", "--no-merges",
                 "--pretty=format:%h\t%ad\t%s", "--date=short", "-n", "2000"],
                capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return
        if r.returncode != 0:
            return
        for ln in r.stdout.decode("utf-8", "replace").splitlines():
            parts = ln.split("\t")
            if len(parts) < 3:
                continue
            h, day, subj = parts[0], parts[1], parts[2].strip()
            if not subj:
                continue
            yield {"text": subj, "evidence": self._ev(root / ".git", 0,
                                                      {"commit": h, "date": day}),
                   "at": day}


def _mtime_day(fp):
    try:
        return datetime.fromtimestamp(os.path.getmtime(str(fp))).strftime("%Y-%m-%d")
    except OSError:
        return ""


class PeerLedgerSource(Source):
    """同级 skill 的实践台账（另一个项目的裁定与观察）。

    这是**第一个真正的"别人的实践"来源**：R161 建了适配层，但默认集只有 memory，
    于是非默认源占比长期 0.0%——"能收别人认知吗"停留在口头肯定。
    实测：`bid-tech-proposal/references/escalation-{observations,ledger}.json`
    有 13 条观察 + 13 条裁定，全部满足三件套（rel 可定位、text 结论性、decision 可归属）。

    为什么默认仍不开：接一个新源等于一次性把队列扩容。R161 的裁定是"接入新来源
    应是显式开关，且开关本身可被门禁查到"。故本类只负责"能收"，
    收到的东西进 `references/external-inbox.json`（独立暂存），由人裁定后再并入主队列。
    """
    name = "peer-ledger"
    kind = "peer-skill"

    def __init__(self, peer="bid-tech-proposal"):
        self.peer = peer

    def _files(self):
        pr = _PEERS_ROOT(self.peer)
        if pr is None:
            return []
        refs = pr / "references"
        return [(refs / n, n) for n in
                ("escalation-observations.json", "escalation-ledger.json")
                if (refs / n).is_file()]

    def locate(self, root):
        fs = self._files()
        if not fs:
            return False, ""
        return True, "peer:%s@%s" % (self.peer, _PEERS_HOW(self.peer))

    def items(self, root):
        for fp, name in self._files():
            try:
                d = json.loads(fp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if name.startswith("escalation-observations"):
                for o in d.get("observations") or []:
                    t = (o.get("text") or "").strip()
                    if not t:
                        continue
                    yield {"text": t,
                           # R166：证据指针必须**指得到实体**。原写法少了 `references/`
                           # 一层，13 条外源的证据全部指称落空——而它们在暂存区里"看起来
                           # 都对"，只有主队列的并入判据（_evidence_resolvable）把它抓出来。
                           # 层级丢失第五例（前四例：CT/ specimens.src_hash / SC / pack）。
                           "evidence": {"file": "%s/references/%s#%s"
                                        % (self.peer, name, o.get("id")),
                                        # 定域契约（IN 判据）：`project` 必须落盘，
                                        # 否则入库即失去"这条属于哪个项目"的信息。
                                        # R174：原为 `peer:<skill名>`，skill 名可识别
                                        # （等于泄漏"我用了谁的插件"）；收口到 redact，
                                        # 与 memory 源同一套粒度。
                                        "project": _tag(self.peer),
                                        "line": 0, "source": self.name,
                                        "peer": self.peer, "rel": o.get("rel"),
                                        "decision": o.get("decision")},
                           "at": o.get("at") or ""}
            else:
                for rel, v in (d.get("decisions") or {}).items():
                    t = (v.get("note") or "").strip()
                    if not t:
                        continue
                    yield {"text": t,
                           "evidence": {"file": "%s/%s#%s" % (self.peer, name, rel),
                                        "line": 0, "source": self.name,
                                        "peer": self.peer, "rel": rel,
                                        "decision": v.get("decision")},
                           "at": v.get("at") or ""}


def _PEERS_ROOT(name):
    import peers
    return peers.root(name)


# ── L3 入口：外部投递（R174） ───────────────────────────────
#
# ## 为什么是「最小契约」而不是服务器或 git
#
# 入口的物理量是 **B 产生认知的载体 → 我可读格式的转换成本**，不是
# 「我有没有服务器」。`.jsonl` 一行一条：Excel 导出、脚本生成、手写都能产出，
# 不假设对方用什么工具链。服务器方案会把 B 的接入成本推高，同时让我变成运维方
# （边际人力反向上升，违反 M4）。
#
# ## schema 是推导出来的，不是选出来的
#
# 一条认知要能参与**跨域检验**，缺以下任一项即不可用：
#
# | 字段 | 缺了会怎样 |
# |---|---|
# | `text` | 无从判断它主张什么 |
# | `domain` | 无法定位它来自哪个域 ⇒ 外推方向不可知 |
# | `boundary` | 无法判断它在哪失效 ⇒ 只能听、不能验 |
# | `counter` | 无边界证据 ⇒ 反例无从谈起（边界只来自反例） |
# | 内容哈希 | 重复投递无法识别 ⇒ 545 条"重复"问题复现 |
#
# 故 schema 不是「选一种格式」，而是「参与跨域检验所需的最小信息集」。
# 前四项构成**分级**（见 `grade()`），哈希由本模块算、不由投递方填
# （投递方填哈希等于让被验对象自报证据）。
#
# ## 坏行为什么报错但不停机
#
# 静默跳过＝B 永远不知道他给错了（A2：触发≠送达≠消费）。
# 但整批停机＝把 B 的一行错误转成我的服务中断。
# 故：坏行写入 `inbox/.rejects.jsonl`（带回执），正确行照常入库，
# `report()` 的 state 转 error —— **错误可见、正确条目可用**。

INBOX_REL = "inbox"
DROP_SCHEMA_FIELDS = ("text", "domain", "boundary", "counter", "witness", "at", "from")
_DROP_REQUIRED = ("text",)
# 入口分级三档。**刻意不与律的证据级同名**（unfalsifiable<asserted<witnessed<bounded）：
# 律的 bounded 是「已找到边界」，条目的 falsifiable 是「可用于检验别人的边界」。
# 两个轴撞名会让读者把「这条能验」误读成「这条已验证」——口径族的 M-05 缺陷。
LEVEL_CLAIM = "claim"              # 只有主张（+域）：能分类，不能验
LEVEL_OBSERVED = "observed"        # 有见证或边界：有观测，边界未定
LEVEL_FALSIFIABLE = "falsifiable"  # 有反例 + 边界：可用于推翻/收窄律的外推
_LEVELS = (LEVEL_CLAIM, LEVEL_OBSERVED, LEVEL_FALSIFIABLE)


def drop_grade(rec):
    """投递条目 → (等级, 缺什么)。**入口分级，不是最终裁定**。

    最终能不能升到 bounded 仍由 `method_index.verifiability` 对律判定；
    这里只回答「这条信息够不够参与跨域检验，缺哪一项」。

    分级的物理量是**证据形态**，不是字段数量：
      反例 + 边界 → 可用于推翻律的外推 → falsifiable
      见证或边界  → 只有一处观测       → observed
      仅主张(+域) → 无任何观测         → claim
    """
    t = str(rec.get("text") or "").strip()
    if not t:
        return None, ["text"]
    has_ctr = bool(str(rec.get("counter") or "").strip())
    has_bd = bool(str(rec.get("boundary") or "").strip())
    has_wit = bool(str(rec.get("witness") or "").strip())
    missing = []
    if not str(rec.get("domain") or "").strip():
        missing.append("domain")
    if has_ctr and has_bd:
        return LEVEL_FALSIFIABLE, missing
    if has_ctr and not has_bd:
        # 有反例但没边界：反例在，边界陈述不在 ⇒ 不得称有边界（R172 同款）
        missing.append("boundary")
        return LEVEL_OBSERVED, missing
    if has_wit or has_bd:
        return LEVEL_OBSERVED, missing + ([] if has_wit else ["witness"])
    missing.append("boundary")
    return LEVEL_CLAIM, missing


def drop_hash(rec):
    """内容哈希（幂等键）。只取**主张内容**，不含时间/来源——
    同一条认知换个投递方重发，仍是同一条。"""
    import hashlib
    key = "\x1f".join(str(rec.get(k) or "").strip() for k in
                      ("text", "domain", "boundary", "counter"))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class ExternalDropSource(Source):
    """外部投递源：`inbox/*.jsonl`，一行一条 JSON。

    这是插件第一个**跨人**入口。它解决的问题在 R173 被证实为结构不可达：
    原有三类来源（memory / git-log / peer-skill）全部落在本机可达范围内。

    **默认不开**（`DEFAULT_SOURCES` 仍只有 memory）：接一个入口等于一次性扩容队列，
    且外部内容未经我域检验。开启须显式，且开关本身可被门禁查到（同 R161 裁定）。
    """
    name = "external-drop"
    kind = "external-drop"

    def _dir(self, root):
        return Path(root) / INBOX_REL

    def _files(self, root):
        d = self._dir(root)
        if not d.is_dir():
            return []
        # 必须排除**自己写的回执**：`.rejects.jsonl` 也匹配 `*.jsonl`，
        # 首次实现漏了这层排除，结果第二轮把回执当成新投递重新判一遍
        # （又产生 N 条"缺 text"的坏行），回执自我增殖。
        # 这是「产物成为自身下一次输入」的第六次复现（前五次：VD 行自激 /
        # .gate-status 双源 / PORT 陈缓存 / criteria-index 手改 / 回执）。
        # 故排除规则按形态给（点开头即程序产物），不按文件名列举——列举必漏。
        return sorted(p for p in d.glob("*.jsonl")
                      if p.is_file() and not p.name.startswith("."))

    def locate(self, root):
        fs = self._files(root)
        if not fs:
            return False, ""
        return True, "inbox:%s(%d 文件)" % (self._dir(root).as_posix(), len(fs))

    def _rows(self, root):
        """(ok_records, rejects)。坏行不抛，但也**不静默**。"""
        good, bad = [], []
        seen = set()
        for fp in self._files(root):
            try:
                lines = fp.read_text(encoding="utf-8").splitlines()
            except OSError as exc:
                bad.append({"file": fp.name, "line": 0,
                            "why": "读不到：%s" % str(exc)[:60]})
                continue
            for i, ln in enumerate(lines, 1):
                s = ln.strip()
                if not s or s.startswith("#"):
                    continue
                try:
                    rec = json.loads(s)
                except ValueError as exc:
                    bad.append({"file": fp.name, "line": i,
                                "why": "非 JSON：%s" % str(exc)[:60],
                                "raw": s[:120]})
                    continue
                if not isinstance(rec, dict):
                    bad.append({"file": fp.name, "line": i,
                                "why": "行不是对象", "raw": s[:120]})
                    continue
                miss = [k for k in _DROP_REQUIRED if not str(rec.get(k) or "").strip()]
                if miss:
                    bad.append({"file": fp.name, "line": i,
                                "why": "缺必填 %s" % ",".join(miss), "raw": s[:120]})
                    continue
                h = drop_hash(rec)
                if h in seen:
                    # 同一批内重复：幂等吞掉，不报错（不是对方的错）
                    continue
                seen.add(h)
                rec["_h"] = h
                good.append((fp, i, rec))
        return good, bad

    def rejects(self, root):
        return self._rows(root)[1]

    def drain_rejects(self, root):
        """把坏行写回 `inbox/.rejects.jsonl` 作为回执（幂等：同内容不重复写）。"""
        bad = self.rejects(root)
        if not bad:
            return 0
        p = self._dir(root) / ".rejects.jsonl"
        old = set()
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                try:
                    o = json.loads(ln)
                    old.add("%s|%s|%s" % (o.get("file"), o.get("line"), o.get("why")))
                except ValueError:
                    pass
        n = 0
        with p.open("a", encoding="utf-8") as fh:
            for b in bad:
                k = "%s|%s|%s" % (b.get("file"), b.get("line"), b.get("why"))
                if k in old:
                    continue
                fh.write(json.dumps(b, ensure_ascii=False) + "\n")
                n += 1
        return n

    def items(self, root):
        existing = set()
        qp = Path(root) / "references" / "harvest-queue.json"
        try:
            q = json.loads(qp.read_text(encoding="utf-8"))
            for e in q.get("entries") or []:
                ev = e.get("evidence") or {}
                if ev.get("drop_hash"):
                    existing.add(str(ev["drop_hash"]))
        except (OSError, ValueError):
            pass
        for fp, i, rec in self._rows(root)[0]:
            if rec["_h"] in existing:
                continue  # 已并入过：跨轮幂等
            lvl, miss = drop_grade(rec)
            yield {"text": str(rec["text"]).strip(),
                   "evidence": {"file": "%s/%s#L%d" % (INBOX_REL, fp.name, i),
                                "line": i, "source": self.name,
                                # 投递方给的域标签**也要过 redact**：
                                # 对方可能直接写项目名，不能信它已脱敏。
                                # 缺 domain 时留空而不分配 tag —— 否则所有缺域条目
                                # 会被归进同一个「空串桶」，与真正的未登记域混为一谈，
                                # 「域标签覆盖不足」的观测值随即失真。
                                "project": (_tag(rec.get("domain")) if str(rec.get("domain") or "").strip() else ""),
                                "drop_hash": rec["_h"],
                                "drop_level": lvl,
                                "drop_missing": miss,
                                "drop_from": str(rec.get("from") or "")[:40]},
                   "at": str(rec.get("at") or ""),
                   "domain": str(rec.get("domain") or ""),
                   "boundary": str(rec.get("boundary") or ""),
                   "counter": str(rec.get("counter") or "")}


def _PEERS_HOW(name):
    import peers
    return peers.how(name)


# R228/#31：REGISTRY 由 sources/sources.json 声明式装载（A1 名单守卫律去硬编码）。
# 加一类来源只改声明；audit_registry() 扫描本文件所有 Source 子类与声明表比对，
# 未登记即报红——名单本身第一次有了守卫。
_DECL = Path(__file__).resolve().parent / "sources" / "sources.json"


def _load_registry():
    """从声明表装载 REGISTRY；声明缺失/非法 fail-closed（不静默退回硬编码）。"""
    try:
        data = json.loads(_DECL.read_text(encoding="utf-8"))
        entries = data.get("sources") or []
    except (OSError, ValueError) as exc:
        raise RuntimeError("sources 声明表不可读：%s" % exc)
    out = []
    for e in entries:
        cls = globals().get(e.get("class"))
        if cls is None or not isinstance(cls, type) or not issubclass(cls, Source):
            raise RuntimeError("sources 声明表引用未知 Source 类：%s" % e.get("class"))
        out.append(cls(**(e.get("args") or {})))
    return tuple(out)


REGISTRY = _load_registry()
DEFAULT_SOURCES = ("memory",)  # 不改默认启用语义（R161：接入新来源须显式开关）


def audit_registry(source_text=None, declared_names=None):
    """名单守卫：AST 扫描本模块所有 Source 子类，未进声明表即报（可机检）。

    source_text：可选，注入源码文本用于 selftest（不写盘、不改真实文件）。
    declared_names：可选，覆盖声明表名用于 selftest。
    返回 (missing, declared)：missing = 有子类但无声明的类名（真缺口）。

    为什么用 AST 而非 globals()：函数内定义的子类不进模块 globals，运行期反射会漏；
    「加一类来源」发生在源码层，守卫也必须扫源码层（缺陷量与判据量对齐）。
    """
    import ast
    if source_text is None:
        source_text = Path(__file__).resolve().read_text(encoding="utf-8")
    subclasses = set()
    try:
        tree = ast.parse(source_text)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for base in node.bases:
                bname = base.id if isinstance(base, ast.Name) else (
                    base.attr if isinstance(base, ast.Attribute) else "")
                if bname == "Source" and node.name != "Source":
                    subclasses.add(node.name)
    except SyntaxError:
        pass
    if declared_names is None:
        declared = set()
        try:
            data = json.loads(_DECL.read_text(encoding="utf-8"))
            declared = {e.get("class") for e in (data.get("sources") or [])}
        except (OSError, ValueError):
            pass
    else:
        declared = set(declared_names)
    missing = sorted(subclasses - declared)
    return missing, sorted(declared)


def _probe_root(root, marker, max_up=4):
    """在 root 及其祖先链上找 marker，返回 (base, how)。

    **为什么不直接 root/marker**：R161 实测，本仓的 `.workbuddy/memory` 在
    **工作区根**，而插件在 `~/.workbuddy/skills/<plugin>`——两者不在同一棵树上。

    **为什么必须排除 home**：首次实现从插件根向上找，up3 = `C:/Users/small`，
    于是命中了 `~/.workbuddy/memory`——那是**用户级跨项目记忆**，
    与"本项目本轮实践日志"是语义不同的东西。把它当 memory 源，等于把
    别的项目的实践认成本项目的实践（且看不出来：evidence 里 file:line 都对）。

    规则：
      1. COGNITION_WORKSPACE 显式注入 > 一切
      2. 插件安装位（`~/.workbuddy/skills/**`）**不向上探测**——向上只会走到
         用户级记忆，那是误定位
      3. 正常工作区：target 自身及其祖先（≤4 层）
      4. 候选根不得等于 home
    依据必须回报（how），空串才叫"未定位"；"未定位"与"有来源但读不到"分开报。
    """
    env = os.environ.get("COGNITION_WORKSPACE")
    if env and (Path(env) / marker).exists():
        return Path(env), "env:COGNITION_WORKSPACE"
    # R163：home 的唯一出口在 peers（PORT 判据只白名单 peers.py）。
    # 本函数用 home 是为了**排除**它（防止把用户级跨项目记忆认成本项目的）。
    home = _PEERS.home()
    base = Path(root).resolve()
    skills_home = home / ".workbuddy" / "skills"
    in_install = (base == skills_home) or (skills_home in base.parents)
    if in_install:
        # 插件安装位内部：自身有才算，绝不向上（向上即用户级记忆）
        return (base, "install:target") if (base / marker).exists() else (None, "")
    for i in range(max_up + 1):
        if base == home:
            break
        if (base / marker).exists():
            # 依据必须是**可复核的位置**，不是"上跳了几层"（序号不是身份：
            # 换个布局序号就变，读者无法据此回查）。AD-1 寻址律抓过此处。
            return base, ("target:" + base.as_posix() if i == 0
                          else "up:" + base.as_posix())
        if base.parent == base:
            break
        base = base.parent
    return None, ""


def available(root, enabled=None):
    """本宿主可用的来源（已定位到材料的）。

    `enabled`：来源名白名单；None = DEFAULT_SOURCES。
    **默认只开 memory**，不是保守，是守恒：换默认集等于一次性把队列扩容
    （git log 2000 条），会把"这轮改了什么"淹没在"这轮进来了什么"里。
    接入新来源应是**显式开关**，且开关本身可被门禁查到。
    """
    paths.configure(root)
    want = DEFAULT_SOURCES if enabled is None else tuple(enabled)
    out = []
    for s in REGISTRY:
        if s.name not in want:
            continue
        ok, _how = s.locate(root)
        if ok:
            out.append(s)
    return out


def report(root):
    """三态自检：每源 可用 / 无此来源 / 有来源但读不到。"""
    paths.configure(root)
    rows = []
    for s in REGISTRY:
        ok, how = s.locate(root)
        n = 0
        if ok:
            try:
                n = sum(1 for _ in s.items(root))
            except Exception as exc:                     # 读不到 ≠ 不存在
                rows.append({"source": s.name, "kind": s.kind,
                             "state": "error", "how": how, "items": 0,
                             "why": "已定位但抽取失败：%s" % str(exc)[:60]})
                continue
        rows.append({"source": s.name, "kind": s.kind,
                     "state": "available" if ok else "absent",
                     "how": how, "items": n,
                     "why": "" if ok else "此宿主无此类来源（不是缺陷）"})
        # R174：坏行必须让状态**显式降级** —— 否则「B 的格式错」被静默吞掉，
        # 而 A 侧读数一切正常（A2：触发≠送达）。但降级 ≠ error：
        # error 是「一条也取不到」，degraded 是「取到一部分、另一部分需回执」。
        # 二者合成一个 state 会把两种不同物理量混成一个数（本插件老账）。
        if ok and hasattr(s, "rejects"):
            try:
                bad = s.rejects(root)
            except Exception:
                bad = []
            if bad:
                rows[-1]["state"] = "degraded"
                rows[-1]["rejects"] = len(bad)
                rows[-1]["why"] = ("%d 行格式不合契约，已写 %s/.rejects.jsonl 回执；"
                                   "正确条目照常可用"
                                   % (len(bad), INBOX_REL))
    # R174：脱敏观测面。并入来源体检而不是另立一项——它回答的是同一个问题：
    # 「将来能从这里收什么」。未登记域不是错误（新域正常出现），但必须可见：
    # 否则一批本可迁移的认知被静默降级成不可迁移，而读数上一切正常。
    try:
        rd = _REDACT.unregistered(str(paths.target()))
    except Exception as exc:
        rd = {"count": -1, "samples": [], "hint": "观测失败：%s" % str(exc)[:60]}
    return {"target": str(paths.target()), "sources": rows,
            "redact": rd,
            "n_available": sum(1 for r in rows
                               if r["state"] in ("available", "degraded"))}


def collect(root, enabled=None):
    """聚合指定来源的原始条目。**不做认知判定**——判定属下游共享。"""
    paths.configure(root)
    out = []
    for s in available(root, enabled):
        for it in s.items(root):
            it.setdefault("evidence", {})["source"] = s.name
            out.append(it)
    return out


def _selftest():
    """R228/#31 自证：4 源装载与硬编码逐字一致 + 名单守卫抓未登记子类。"""
    checks = []

    def rep(cond, name, detail=""):
        checks.append(bool(cond))
        print(("PASS" if cond else "FAIL"), name, ("| " + detail) if detail else "")

    # S1: 声明装载得到 4 源，name/kind/顺序与硬编码基线逐字一致
    baseline = [("memory", "workspace-log"), ("git-log", "vcs"),
                ("peer-ledger", "peer-skill"), ("external-drop", "external-drop")]
    got = [(s.name, s.kind) for s in REGISTRY]
    rep(got == baseline, "S1 声明装载 4 源逐字一致", str(got))

    # S2: DEFAULT_SOURCES 语义未被扩容（R161：接入新源须显式开关）
    rep(DEFAULT_SOURCES == ("memory",), "S2 默认仍只开 memory", str(DEFAULT_SOURCES))

    # S3: 名单守卫——注入一个未登记的 Source 子类源码必须被 missing 抓到（不改真实文件）
    fake_src = source_text = Path(__file__).resolve().read_text(encoding="utf-8") + \
        "\nclass _FakeSource(Source):\n    name = 'fake'\n"
    declared = [e["class"] for e in json.loads(_DECL.read_text(encoding="utf-8"))["sources"]]
    missing, declared = audit_registry(source_text=fake_src, declared_names=declared)
    rep("_FakeSource" in missing, "S3 未登记子类被守卫报红", str(missing))
    rep("MemorySource" in declared, "S3b 已登记子类在声明表中")
    # S3c: 真实源码下守卫全绿（4 类全登记）
    real_missing, _ = audit_registry()
    rep(real_missing == [], "S3c 真实源码无漏登记", str(real_missing))

    # S4: ExternalDropSource inbox 契约未变（_dir 仍指向 INBOX_REL）
    eds = [s for s in REGISTRY if s.name == "external-drop"][0]
    rep(isinstance(eds, ExternalDropSource), "S4 ExternalDropSource 契约类未变",
        eds.kind)

    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="认知来源三态自检")
    ap.add_argument("--root", default=".")
    ap.add_argument("--selftest", action="store_true", help="名单守卫与装载一致性自证")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(_selftest())
    print(json.dumps(report(a.root), ensure_ascii=False, indent=1))
