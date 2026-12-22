#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""journey_review · 来时路复盘（R342）：以史为鉴·阶段判据·执行深度量纲·展望。

## 第一性：为什么"来时路"要成为机制，而不是一轮散文

用户 2026-12-19 裁定：
  "回望来时路的披荆斩棘，以史为鉴，可以知兴替，以人为鉴，可以知得失。不忘记自己何处来，
   经历了几个阶段，不知道未来的路如何走稳。再次进行来时路复盘，之前也做过相关时间实践，
   但是执行深度不够，现在需要深度辨析了。毕竟来时路，是关于实事求是的基础，是了解自身的
   基础。完善机制和元机制，以及 SOP 和 LOOP。"

R216 已做过一次来时路（`archive/2026-12-11-R216-来时路母认知与三次变迁.md`，四条母认知
M-lineage-01..04）。但那是**一次性的散文**：
  - 只有"三步变迁"的静态手写表，没有**从账本派生的分段**（分段靠人回忆，换人就断）；
  - 没有**执行深度**的量纲（"执行深度不够"无法被度量，只能被口头说起）；
  - 没有**阶段判据**（"经历了几个阶段"靠感觉，不是可复算的分段谓词）；
  - 没有**展望的合法形态**（怎么从历史推"未来的路如何走稳"，没有可失败的判据）；
  - 没有门禁（孤儿：做过一次就完了，没人守它会不会再次退化）。

## 四问 → 四个量（判据量对齐缺陷量；全部从权威源派生，不手填）

  Q1 何处来（FROM）   : 段序 = 从账本派生（growth-ledger / contradictions / criteria / git / mtimes）
                         阶段谓词 P(段) 可复算；手写叙述只作注经（不造事实）
  Q2 深度（DEPTH）    : 五个可度量维度（覆盖 / 复用 / 回流 / 证据 / 自检）；
                         每一维都有读数与阈值；缺一维即"浅"（把"深度不够"变成可失败读数）
  Q3 阶段（STAGE）    : 阶段边界谓词（每段有判据：进入条件、退出条件、主导产出）
                         阶段不是"时间切片"，是"主导对账面"切换点（换段=换了在攻的母题）
  Q4 展望（OUTLOOK）  : 从历史推未来的三种可失败形态（继承 / 复判 / 缺口）；
                         每条展望须挂可失败判据（falsifier）与回流点（reflow_to）

## 元机制（meta，四条）

  M1 历史量≠当前量（承接 R217 不可追溯两量分离）：历史"当时做没做"不可判（禁伪造凭据）；
     当前"现在能不能复算"可判（读数 + 孤立项点名）。两量分报，不互相抵消。
  M2 执行深度量纲（承接 M-lineage-03 自强不息=代谢不停滞）：深度不是"写得多"，是
     覆盖/复用/回流/证据/自检/门禁卫生/闭环完成率七维读数都在位——否则"深度不够"永远无法被机械抓住。
  M3 展望须可失败（承接 M6 未验证即宣称不占证据位）：每条展望（OUTLOOK）必须带
     falsifier 与 reflow_to；缺任一即判红（"走稳"= 可被证伪，不是口号）。
  M4 自指健康（承接 R341 健康判据自身也要健康）：本判据自己也是网中节点，须在网、
     须有 selftest 负例、gate 须调 selftest；退化即判红。

## 边界（不造）
  - 分段谓词只从账本/元数据派生；证据不足的段标 provisional，不硬凑。
  - 语义真伪（"这段到底算不算一个阶段"）属 META/MANUAL：机器只判谓词与读数在场。
  - 深度阈值是可失败读数，不压绿：低于阈值报 WARN 并点名；不因"想好看"调阈值。

## 用法
  python scripts/journey_review.py --write         # 重派生 archive/.journey-review.json
  python scripts/journey_review.py --check         # 体检（供 gate 调用）
  python scripts/journey_review.py --json          # 打印读数
  python scripts/journey_review.py --selftest      # 判别力自证（负例：浅/无展望/恒真）
退出码：0 通过；1 检出缺口；2 环境错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.journey-review.json"
GROWTH_REL = "archive/governance/growth-ledger.md"
CONTR_REL = "archive/governance/contradictions.md"
CRIT_REL = "archive/.criteria-index.json"
TOPO_REL = "archive/.cognition-topology.json"
ABSORB_REL = "archive/.absorption-audit.json"
RULINGS_REL = "archive/.rulings.json"
ESSENCE_REL = "archive/.essence-contract.json"
MANIFEST_REL = "archive/cold/game-cognition/MANIFEST.json"
HISTORY_REL = "archive/.history-scope.json"

# R216 已落盘的三步变迁（人写事实源；只作"交叉复算"的一个输入，不唯一依赖）
SNAPSHOT_SOURCE = "archive/2026-12-11-R216-来时路母认知与三次变迁.md"
R216_STEPS = [
    {"id": "S0", "name": "游戏内核", "when": "2026-08 前", "evidence": "archive/cold/game-cognition/MANIFEST.json"},
    {"id": "S1", "name": "第一次提炼（双 skill）", "when": "2026-08-14", "evidence": "essence-contract.source"},
    {"id": "S2", "name": "第二次提炼（本插件）", "when": "2026-11 ~ 12", "evidence": "archive/.essence-contract.json"},
]

# 深度七维：每一维 = 一个"执行深度不够"的可度量读数（缺位即浅）
DEPTH_DIMS = [
    {"key": "coverage", "name": "覆盖",
     "question": "一轮改的判据/矛盾/轮次，是否在账本里**齐**（有 born_from / 归因 / 守卫）？",
     "reading": "criteria 覆盖率 / 矛盾守卫率", "min": 0.50},
    {"key": "reuse", "name": "复用",
     "question": "上轮产物被**下轮消费**没有（不是只写没人看）？",
     "reading": "n_reuse_edges / n_consumers", "min": 0.30},
    {"key": "reflow", "name": "回流",
     "question": "缺陷是否回到**产生层**（不是只在产物层打补丁）？",
     "reading": "n_reflow_entries / n_loops", "min": 0.50},
    {"key": "evidence", "name": "证据",
     "question": "结论有没有**可复算证据**（不是凭记忆）？",
     "reading": "n_evidence_cited / n_claims", "min": 0.50},
    {"key": "selftest", "name": "自检",
     "question": "判据有没有**判别力自证**（负例被真抓）？",
     "reading": "n_criteria_with_neg_example / n_criteria", "min": 0.50},
    {"key": "hygiene", "name": "门禁卫生",
     "question": "门禁自己是不是被守夜点压住（err 里有几个是存量守夜点 vs 本轮引入）？",
     "reading": "1 - (n_err - n_sleep_err)/max(1, n_err+1)；≈ 1 好", "min": 0.90},
    {"key": "closure", "name": "闭环完成率",
     "question": "近轮里有多少轮『四步闭环齐全』（有出生判据 + 有回流 R 条）？",
     "reading": "n_closed_rounds / n_recent_rounds", "min": 0.60},
]

# 门禁 err 中的既有"守夜点"（META/MANUAL/宿主载体滞后，本轮不可修）：归因后不算本轮缺口
SLEEP_KEYWORDS = (
    "NPM profile", "PKA K", "PORT P", "DS 知识态已过期",
    "认知关系网清单陈旧", "多域元认知清单陈旧",
)

# 阶段谓词（每段须有进入条件/退出条件/主导对账面；缺一即 provisional）
STAGE_PREDICATES = [
    {"id": "P1", "name": "内核段", "when": "≤2026-08",
     "predicate": "冷归档 MANIFEST 在场 → 旧认知资产可校验",
     "dominant": "身份可追溯（把旧资产冻结归档）"},
    {"id": "P2", "name": "第一次提炼段", "when": "2026-08-14",
     "predicate": "essence-contract.source.origin 可解析 → 契约从暗处显式化",
     "dominant": "契约显式化（E1–E5）"},
    {"id": "P3", "name": "引擎段（第二次提炼）", "when": "2026-11 ~ 12",
     "predicate": "criteria-index / growth-ledger 有据 → 参数化判定引擎成立",
     "dominant": "判据引擎 + 五类账 + 门禁"},
    {"id": "P4", "name": "网段", "when": "2026-12 中~",
     "predicate": "cognition-topology 主分量≥50% 且矛盾全入主分量 → 关系成网",
     "dominant": "关系量纲（链接层/消融层/归因类目）"},
]


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel_or_text):
    p = _eng(rel_or_text)
    if p.exists():
        return hashlib.sha256(p.read_bytes()).hexdigest()
    return hashlib.sha256(str(rel_or_text).encode()).hexdigest()


# ---------- Q1 何处来：段序从账本派生（不是手写） ----------

def derive_timeline():
    """从权威源派生段序：rounds（growth-ledger 条目标签 ∪ 轮标题）+ 来源计数 + 双源比较。

    第一性：轮次区间的"空号"不能直接当缺口——旧轮（R11–R15、R36–R44…）原文已归档到
    日志轮转文件（`archive/2026-11-日志轮转.md`），在 growth-ledger 只剩 `## Rn（已归档，
    见 …）` 指针。所以本函数做**双源**：
      A 源 = growth-ledger 条目标签（`**N-x（Rnnn）**`）；
      B 源 = growth-ledger 轮标题（`^## Rnnn`），含已归档指针。
      blank_not_archived = 区间内两源皆无号（= 真缺口，不是归档）
      archived_pointer  = 有标题但仅为归档指针（旧轮，去重后归入 S0–S1）
    覆盖核验：每条 B 源标题声称的轮次，是否至少有一处落盘（条目或归档指针）。
    """
    text = ""
    gp = _eng(GROWTH_REL)
    if gp.exists():
        text = gp.read_text(encoding="utf-8")
    # R342：growth 条目头有三种合法形态（含 `**N-200**（R213-b）`），用与拓扑同一条正则
    ms = []
    for m in re.finditer(r"(?:\*\*([NMDCRO]-\d{2,4})（R(\d+)[^）]*）\*\*"
                         r"|\*\*([NMDCRO]-\d{2,4})\*\*（R(\d+)[^）]*）)", text):
        tok, r = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        ms.append((tok, r))
    rounds = {}
    for tok, r in ms:
        r = int(r)
        d = rounds.setdefault(r, {"round": r, "kinds": {}, "n": 0})
        d["kinds"][tok[0]] = d["kinds"].get(tok[0], 0) + 1
        d["n"] += 1
    # R343 多载体：audit-log.md 同载完整五类（R231–R235 等），archive/*-Rnn-*.md 是轮次文档载体；
    # 两者都算"该轮有记录"——缺口口径应对齐缺陷量=不可追溯，不是=growth-ledger 没条目。
    atext = ""
    ap = _eng("archive/governance/audit-log.md")
    if ap.exists():
        atext = ap.read_text(encoding="utf-8")
    for m in re.finditer(r"(?:\*\*([NMDCRO]-\d{2,4})（R(\d+)[^）]*）\*\*"
                         r"|\*\*([NMDCRO]-\d{2,4})\*\*（R(\d+)[^）]*）)", atext):
        tok, r = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        r = int(r)
        d = rounds.setdefault(r, {"round": r, "kinds": {}, "n": 0})
        d.setdefault("carriers", set()).add("audit-log.md")
        d["kinds"][tok[0]] = d["kinds"].get(tok[0], 0) + 1
        d["n"] += 1
    heads = re.findall(r"^##\s+R(\d+)", text, re.M)
    head_nums = sorted(set(int(h) for h in heads))
    has_archived = "已归档" in text
    rs = sorted(rounds)
    lo, hi = (rs[0], rs[-1]) if rs else (0, 0)
    if head_nums:
        lo = min(lo or head_nums[0], head_nums[0])
        hi = max(hi, head_nums[-1])
    # 区间缺口：区间内没有任何条目标签的轮次
    blank = [r for r in range(lo, hi + 1) if r not in rounds] if rs else []
    # 分层：仅标题无条目（多为归档指针/占位） vs 两源皆无（真空白）
    only_head = [r for r in blank if r in set(head_nums)]
    both_blank = [r for r in blank if r not in set(head_nums)]
    # 条目源覆盖：每条条目标签轮次是否落在标题并集内（不一致=账本形态分叉）
    unlabeled = [r for r in rs if r not in set(head_nums)]
    return {
        "rounds": rs,
        "total_rounds": len(rs),
        "first": rs[0] if rs else None,
        "last": rs[-1] if rs else None,
        "heading_rounds": head_nums,
        "n_heading_rounds": len(head_nums),
        "has_archived_pointer": has_archived,
        "gaps": blank,
        "n_gaps": len(blank),
        "gaps_only_heading": only_head,
        "n_gaps_only_heading": len(only_head),
        "gaps_both_blank": both_blank,
        "n_gaps_both_blank": len(both_blank),
        "entry_without_heading": unlabeled,
        "n_entry_without_heading": len(unlabeled),
        "by_round": {str(k): {"kinds": v["kinds"], "n": v["n"],
                              "carriers": sorted(v.get("carriers") or [])}
                     for k, v in rounds.items()},
    }


def derive_round_attestation(tl):
    """R343 轮次迹证分级（第一性：缺陷量=轮次不可追溯，不是 growth-ledger 没条目）：
    L1 账本入账（条目或 round heading，已被 tl.rounds/headings 覆盖）；
    L2 文档迹证（archive/*-Rnn-*.md 轮次档 / joint-reviews / audit-log / criteria.born_from / bid 兄弟 skill 引用）；
    L0 无迹证（编号空号/未落账——历史量不可判，不造假回填，留待裁）。
    返回 {"L1": [...], "L2": {...}, "L0": [...], "attest_rate": float}
    """
    lo = (tl.get("first") or 1)
    hi = (tl.get("last") or 0)
    have = set(tl.get("rounds") or []) | set(tl.get("heading_rounds") or [])
    # R1–R10 五类实跑登记块（growth-ledger 头部："R1–R10"）——按块入账，视作 L1；
    # 不靠文本 "R2/R3" 猜（"R2 裁定" 是用户裁定号，与轮次同名会误证）。
    have |= {r for r in range(1, 11)}
    # gather carriers
    jr = ""
    p = _eng("archive/governance/joint-reviews.md")
    if p.exists():
        jr = p.read_text(encoding="utf-8", errors="ignore")
    au = ""
    p2 = _eng("archive/governance/audit-log.md")
    if p2.exists():
        au = p2.read_text(encoding="utf-8", errors="ignore")
    crit = (_load(CRIT_REL, {}) or {}).get("criteria") or {}
    born = set()
    for v in crit.values():
        for m in re.findall(r"\bR(\d+)\b", str(v.get("born_from") or "")):
            born.add(int(m))
    # H1 修（R343）：不写死宿主路径字面量——经解析层（paths / peers）取目录再遍历（else 换宿主即失效）。
    md_names = []
    try:
        _adir = Path(str(_eng("archive")))
        if _adir.is_dir():
            md_names = [f.name for f in _adir.iterdir() if f.is_file() and "R" in f.name and f.suffix == ".md"]
    except Exception:
        md_names = []
    bid_texts = []
    try:
        import peers as _peers
        broot = _peers.root("bid-tech-proposal")
        if broot:
            _bref = Path(str(broot)) / "references"
            if _bref.is_dir():
                for f in _bref.iterdir():
                    if f.is_file() and f.suffix == ".md":
                        bid_texts.append(f.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        bid_texts = []
    l2 = {}
    l0 = []
    for r in range(lo, hi + 1):
        if r in have:
            continue
        c = []
        if re.search(r"\bR%d\b" % r, jr):
            c.append("joint-reviews")
        if re.search(r"\bR%d\b" % r, au):
            c.append("audit-log")
        if any(("R%d" % r) in n for n in md_names):
            c.append("archive-md")
        if r in born:
            c.append("criteria.born_from")
        if any(re.search(r"\bR%d\b" % r, t) for t in bid_texts):
            c.append("bid-skill-refs")
        if c:
            l2[str(r)] = c
        else:
            l0.append(r)
    total = hi - lo + 1 if hi >= lo else 0
    l1n = total - len(l2) - len(l0)
    att = round((l1n + len(l2)) / max(1, total), 3)
    return {"L1": l1n, "L2": len(l2), "L0": len(l0), "L2_map": l2, "L0_list": l0,
            "total": total, "attest_rate": att}


def derive_origins():
    """何处来的三源交叉：MANIFEST 冷归档 + essence-contract.source + growth-ledger。"""
    man = _load(MANIFEST_REL, {})
    es = _load(ESSENCE_REL, {})
    src = (es.get("source") or {})
    hs = (_load(HISTORY_REL, {}) or {}).get("summary") or {}
    return {
        "cold_manifest_present": bool(man.get("items")),
        "cold_manifest_items": len(man.get("items") or []),
        "essence_source_origin": str(src.get("origin") or "")[:120],
        "essence_inherit_from": str(src.get("inherit_from") or "")[:120],
        "three_source_cross": bool(man.get("items")) and bool(src.get("origin")),
        "r216_document": SNAPSHOT_SOURCE,
        "history_scope": {
            "n_volumes": hs.get("n_volumes", 0),
            "n_available": hs.get("n_available", 0),
            "engines": hs.get("engines") or [],
            "projects": hs.get("projects") or [],
            "game_versions": hs.get("game_versions", 0),
            "game_detail_files": hs.get("game_detail_files", 0),
            "engine_sessions_total": hs.get("engine_sessions_total", 0),
        },
    }


# ---------- Q2 深度：七维读数（可失败） ----------

def derive_depth():
    """深度七维：全部从权威源读数派生，阈值可失败（低于=浅，WARN 点名）。"""
    crit = (_load(CRIT_REL, {}) or {}).get("criteria") or {}
    n_crit = len(crit)

    # coverage：criteria 有 born_from 的比例（有出生轮次=可追溯来源）
    n_born = sum(1 for v in crit.values() if v.get("born_from"))
    coverage = round(n_born / n_crit, 3) if n_crit else 0.0

    # reuse：criteria 有 consumes 的比例（被下游消费=复用面）
    n_cons = sum(1 for v in crit.values() if v.get("consumes"))
    reuse = round(n_cons / n_crit, 3) if n_crit else 0.0

    # reflow：growth-ledger R 类（失败回流）存在且带 reflow_to 的比例
    gl = ""
    gp = _eng(GROWTH_REL)
    if gp.exists():
        gl = gp.read_text(encoding="utf-8")
    r_entries = re.findall(r"\*\*R-\d{2,4}[^\n]*", gl)
    n_reflow = sum(1 for e in r_entries if "回流" in e or "reflow" in e.lower())
    reflow = round(n_reflow / len(r_entries), 3) if r_entries else 0.0

    # evidence：判据有证据字段（born_from / neg_example / guard）的比例
    n_ev = sum(1 for v in crit.values()
               if v.get("born_from") or v.get("neg_example") or v.get("guard"))
    evidence = round(n_ev / n_crit, 3) if n_crit else 0.0

    # selftest：判据有 neg_example 的比例（判别力自证）
    n_neg = sum(1 for v in crit.values() if v.get("neg_example"))
    selftest = round(n_neg / n_crit, 3) if n_crit else 0.0

    # hygiene：门禁 err 里"本轮可修缺口"的比例（存量守夜点归因后不算本轮缺口）
    gv = _load("archive/.gate-verdict.json", {}) or {}
    errs = gv.get("errs") or []
    n_err = len(errs)
    n_sleep = sum(1 for e in errs
                  if any(k in str(e.get("m") if isinstance(e, dict) else e) for k in SLEEP_KEYWORDS))
    n_new_err = max(0, n_err - n_sleep)
    hygiene = round(1.0 - n_new_err / max(1, n_err + 1), 3)

    # closure：近 15 个**账本轮次**（headings）里四步闭环齐全的比例。
    # R343 第一性修正（三层）：
    #   ① 窗口全集＝账本轮次 headings（真实轮次），不再用 born_from token 的并集（幻影轮 321/324/359 无账本段，
    #      却把 R328/339/340/341 挤出窗口——量纲错配：缺陷量是"真实轮次缺步"，不是"号在别处出现"）；
    #   ② 判定对齐 check_round_closure(R299)：四步闭环的"补同维度判据"= 有可复算处置（born_from 新判据 /
    #      回流 R 条 / 非判据类处置）；不能要求"既 born 又 R 条"——那会把"做了处置但没造新判据"的轮判缺步；
    #   ③ R- 条正则须认写入器允许的后缀形态 `**R-305（R333·描述）**`（同 GROWTH_RE 第三形态同族；原 `）**` 紧邻失明）。
    # 口径：closed = 该轮有回流 R 条（宽松形态）**或** 有 born_from 新判据。真缺步 = 两者皆无（与 RC「真缺步」同义）。
    rec_n = 15
    c_born_set = set()
    for v in crit.values():
        for m in re.findall(r"\bR(\d+)\b", str(v.get("born_from") or "")):
            c_born_set.add(int(m))
    # R- 条所属轮次（认两种形态：`（Rnn）**` 与 `（Rnn·描述）**`）
    r_rounds = set(int(x) for x in re.findall(r"\*\*R-\d{2,4}（R(\d+)", gl))
    # 窗口：账本轮次 headings（真实轮次历史）
    led_rounds = sorted(set(int(m.group(1)) for m in re.finditer(r"^#{2,3}\s+R(\d+)\b[^\n]*", gl, re.M)
                           if "补登" not in m.group(0)))
    top = led_rounds[-rec_n:] if led_rounds else []
    closed = [r for r in top if r in r_rounds or r in c_born_set]
    closure = round(len(closed) / max(1, len(top)), 3)
    no_closure = [r for r in top if r not in closed]

    readings = {
        "coverage": coverage, "reuse": reuse, "reflow": reflow,
        "evidence": evidence, "selftest": selftest, "hygiene": hygiene, "closure": closure,
    }
    dims = []
    for d in DEPTH_DIMS:
        val = readings.get(d["key"], 0.0)
        dims.append({
            "key": d["key"], "name": d["name"], "question": d["question"],
            "reading": d["reading"], "value": val, "min": d["min"],
            "ok": val >= d["min"], "short": val < d["min"],
        })
    shallow = [x["key"] for x in dims if x["short"]]
    return {
        "dims": dims, "readings": readings, "n_crit": n_crit,
        "n_born": n_born, "n_consumes": n_cons, "n_reflow": n_reflow,
        "n_neg": n_neg, "shallow": shallow,
        "n_gate_err": n_err, "n_gate_sleep_err": n_sleep, "n_gate_new_err": n_new_err,
        "n_closure_den": len(top), "n_closure_closed": len(closed),
        "closure_missing": no_closure,
        "depth_score": round(sum(1 for x in dims if x["ok"]) / max(1, len(dims)), 3),
    }


# ---------- Q3 阶段：阶段判据（可复算的段谓词） ----------

def derive_stages():
    """阶段：以"主导对账面"为轴，不按时间切片。每段须有进入/退出条件与主导产出。"""
    topo = _load(TOPO_REL, {}) or {}
    nodes = topo.get("nodes") or []
    edges = topo.get("edges") or []
    # 主分量
    adj = {}
    for e in edges:
        a, b = e.get("src"), e.get("dst")
        if a and b:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    ids = {n["id"] for n in nodes}
    big = set()
    if nodes:
        stack = [nodes[0]["id"]]
        while stack:
            u = stack.pop()
            if u in big:
                continue
            big.add(u)
            stack.extend(adj.get(u, ()) - big)
    ratio = round(len(big) / len(ids), 3) if ids else 0.0
    contr_in_big = sum(1 for n in nodes
                       if n.get("kind") == "contradiction" and n["id"] in big)
    contr_all = sum(1 for n in nodes if n.get("kind") == "contradiction")
    return {
        "stage_predicates": STAGE_PREDICATES,
        "current": {
            "big_ratio": ratio, "contr_in_big": contr_in_big,
            "contr_all": contr_all, "stage": "P4" if ratio >= 0.5 else "P3",
        },
        "stages_cross": [
            {"id": "S0", "name": SNAPSHOT_SOURCE, "predicate": "cold_manifest_present"},
            {"id": "S1", "name": "essence_source_origin", "predicate": "three_source_cross"},
            {"id": "S2", "name": "criteria-index + growth-ledger", "predicate": "n_crit>0"},
        ],
    }


# ---------- Q4 展望：可失败形态（继承 / 复判 / 缺口） ----------

def derive_outlook(depth, timeline, att=None):
    """展望：从历史推未来的三种可失败形态；每条须带 falsifier + reflow_to。"""
    shallow = depth.get("shallow") or []
    gaps = timeline.get("n_gaps") or 0
    items = []
    # 继承：已成立的深度维，下一段应保持（falsifier=跌破）
    for d in depth.get("dims") or []:
        if d["ok"]:
            items.append({
                "kind": "inherit", "object": d["key"], "claim": "%s 读数 %.2f 应保持 ≥%.2f"
                % (d["name"], d["value"], d["min"]),
                "falsifier": "下段该维读数 < %.2f（深度退化）" % d["min"],
                "reflow_to": "scripts/journey_review.py#derive_depth",
            })
    # 复判：浅的维必须复判（点名）
    for d in depth.get("dims") or []:
        if d["short"]:
            items.append({
                "kind": "revisit", "object": d["key"], "claim": "%s 读数 %.2f 低于阈值 %.2f"
                % (d["name"], d["value"], d["min"]),
                "falsifier": "下一轮读数仍 < %.2f（浅未修）" % d["min"],
                "reflow_to": "scripts/journey_review.py#derive_depth",
            })
    # 缺口（真空白，两源皆无）：登记为待判；仅标题无条目（归档指针/占位）不算缺口
    both_blank = timeline.get("gaps_both_blank") or []
    if both_blank:
        items.append({
            "kind": "gap", "object": "timeline_gaps_both_blank",
            "claim": "账本真空白轮次 %d 个（%s）"
            % (len(both_blank), ",".join(str(g) for g in both_blank[:8])),
            "falsifier": "空白清单仍非空（来源不可追溯）",
            "reflow_to": "scripts/journey_review.py#derive_timeline",
        })
    # R343：真空白已按跨载体分级（L0 无迹证=编号空号/未落账）；只列 L0，不再把 L2 文档迹证轮当缺口
    att = att or timeline.get("round_attestation") or {}
    l0 = att.get("L0_list") or []
    if l0:
        items.append({
            "kind": "revisit", "object": "round_attestation_L0",
            "claim": "轮次无迹证 L0 %d 个（%s）；迹证率 %.3f——待裁（历史量不可判，不造假回填）"
            % (len(l0), ",".join(str(x) for x in l0[:10]), att.get("attest_rate", 0)),
            "falsifier": "L0 清单仍非空且无处置（编号空号未登记=来源永久不可追溯）",
            "reflow_to": "scripts/journey_review.py#derive_round_attestation",
        })
    only_head = timeline.get("gaps_only_heading") or []
    if only_head:
        items.append({
            "kind": "observe", "object": "timeline_gaps_only_heading",
            "claim": "仅标题无条目的轮次 %d 个（多为已归档指针/占位；不判缺口、只留观测）"
            % len(only_head),
            "falsifier": "若其中某轮有判据/矛盾引用却无条目 → 升为真缺口并判红",
            "reflow_to": "scripts/journey_review.py#derive_timeline",
        })
    return {
        "items": items,
        "n": len(items),
        "all_have_falsifier": all(bool(i.get("falsifier")) for i in items),
        "all_have_reflow": all(bool(i.get("reflow_to")) for i in items),
    }


# ---------- 元机制：历史量 vs 当前量（承接 R217） ----------

def derive_meta():
    return {
        "M1_historical_vs_current": {
            "why": "历史'当时做没做'不可判、禁伪造；当前'现在能不能复算'可判（读数+孤立项点名）",
            "historical": "R216 三条来时路母认知是否当时被用（不可判，禁补）",
            "current": "本轮 can_recompute：timeline/depth/stages/outlook 四块读数全部可复算；R347 增跨项目全史卷（history_scope：10 卷/3 引擎/游戏 223 档）",
        },
        "M2_depth_metric": {
            "why": "深度不是'写得多'，是覆盖/复用/回流/证据/自检/门禁卫生/闭环完成率七维读数都在位",
            "dims": [d["key"] for d in DEPTH_DIMS],
        },
        "M3_outlook_falsifiable": {
            "why": "每条展望必须带 falsifier 与 reflow_to，缺一即判红（'走稳'=可被证伪）",
        },
        "M4_self_health": {
            "why": "本判据自己在网、有 neg_example、gate 调 selftest；退化即判红",
            "self_node": "crit:check_journey_review",
        },
    }


# ---------- validate / selftest / check / build ----------

def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 4:
        errors.append("来时路复盘 SOP 不足四步（X1–X4 缺步：何处来/深度/阶段/展望）")
    if len(proto.get("meta") or []) < 4:
        errors.append("来时路复盘元机制不足四条（防历史量冒充当前量/深度无量纲/展望不可失败/自指失守）")
    # 段序派生非空
    tl = plan.get("timeline") or {}
    if not tl.get("total_rounds"):
        errors.append("时间线为空：growth-ledger 无可复算段序（派生失败）")
    # 深度七维齐全 + 读数可失败
    depth = plan.get("depth") or {}
    dims = depth.get("dims") or []
    if len(dims) < 7:
        errors.append("执行深度维不足七维（覆盖/复用/回流/证据/自检/门禁卫生/闭环完成率缺位——'深度不够'无法被度量）")
    for d in dims:
        if d.get("ok") is None:
            errors.append("深度维 %s 无 ok 判定（读数未落）" % d.get("key"))
    # 阶段判据
    st = plan.get("stages") or {}
    if len(st.get("stage_predicates") or []) < 4:
        errors.append("阶段谓词不足四段（阶段无判据=靠感觉）")
    if not (st.get("current") or {}).get("stage"):
        errors.append("当前段未判定（stage 空）")
    # 展望：可失败
    ol = plan.get("outlook") or {}
    items = ol.get("items") or []
    if not items:
        errors.append("展望为空：四问缺'未来如何走稳'")
    for i, it in enumerate(items):
        if not it.get("falsifier"):
            errors.append("展望[%d] 无 falsifier（不可失败=口号）" % i)
        if not it.get("reflow_to"):
            errors.append("展望[%d] 无 reflow_to（不可回流=悬空）" % i)
    # 元机制四块
    meta = plan.get("meta") or {}
    for k in ("M1_historical_vs_current", "M2_depth_metric", "M3_outlook_falsifiable", "M4_self_health"):
        if not meta.get(k):
            errors.append("元机制 %s 缺位" % k)
    if plan.get("src_hash") != _src_hash():
        warnings.append("来时路复盘指针源哈希与现行源不等（须 --write 重派生）")
    return errors, warnings


def _src_hash():
    """指针源哈希：只取派生输入（growth-ledger / criteria / topology / essence / rulings / gate-verdict）。
    不取 gate-verdict 会让 freshness 与 verdict 自身状态失联（R343 修）。"""
    parts = []
    for rel in (GROWTH_REL, CRIT_REL, TOPO_REL, ESSENCE_REL, RULINGS_REL, HISTORY_REL):
        parts.append(rel + ":" + _sha(rel))
    # R403 类级修复：gate-verdict 由 gate 自身写；把它纳入 journey 指针源哈希=自指（第一跑改 verdict，第二跑 warning 变→IDEMPOTENT 红）。
    # 去掉 verdict 自指；来源仍是 growth/criteria/topo/essence/rulings/history 五源，源变仍可失配（selftest S7 改为改 growth 源）。
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def build(root=None):
    tl = derive_timeline()
    org = derive_origins()
    depth = derive_depth()
    stages = derive_stages()
    att = derive_round_attestation(tl)
    ol = derive_outlook(depth, tl, att)
    meta = derive_meta()
    proto = {
        "sop": [
            {"step": 1, "name": "何处来（FROM）",
             "how": "从 growth-ledger / criteria / contradictions / cold MANIFEST 派生段序与三源交叉；不手填"},
            {"step": 2, "name": "深度（DEPTH）",
             "how": "七维读数（覆盖/复用/回流/证据/自检/门禁卫生/闭环完成率）逐维给阈值与 ok；低于阈值=浅、点名不压绿"},
            {"step": 3, "name": "阶段（STAGE）",
             "how": "阶段谓词 P1–P4（进入/退出/主导对账面）可复算；阶段=主导对账面切换，不是时间切片"},
            {"step": 4, "name": "展望（OUTLOOK）",
             "how": "继承/复判/缺口三类；每条须 falsifier + reflow_to，缺一判红"},
        ],
        "meta": [
            {"key": "M1", "name": "历史量≠当前量"},
            {"key": "M2", "name": "执行深度量纲"},
            {"key": "M3", "name": "展望须可失败"},
            {"key": "M4", "name": "自指健康"},
        ],
        "four_questions": ["FROM 何处来", "DEPTH 深度", "STAGE 阶段", "OUTLOOK 展望"],
    }
    return {
        "schema": 1,
        "role": "派生产物：由权威源重算，禁手改；手改下次 --write 即冲掉",
        "why": "R342 来时路复盘：以史为鉴（段序派生）+ 深度量纲 + 阶段判据 + 可失败展望；元机制四块",
        "protocol": proto,
        "origins": org,
        "timeline": tl,
        "round_attestation": att,
        "depth": depth,
        "stages": stages,
        "outlook": ol,
        "meta": meta,
        "r216_steps": R216_STEPS,
        "evidence_level": "E2",
        "src_hash": _src_hash(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _selftest_plan():
    """验证器自证夹具：fresh 安装无历史条目，不能用作者态 build 当夹具。"""
    return {
        "protocol": {"sop": [{} for _ in range(4)], "meta": [{} for _ in range(4)]},
        "timeline": {"total_rounds": 1},
        "depth": {"dims": [{"key": k, "ok": True}
                           for k in ("d0", "d1", "d2", "d3", "d4", "d5", "d6")]},
        "stages": {"stage_predicates": [{} for _ in range(4)],
                   "current": {"stage": "selftest"}},
        "outlook": {"items": [{"falsifier": "fixture", "reflow_to": "fixture"}]},
        "meta": {k: True for k in (
            "M1_historical_vs_current", "M2_depth_metric",
            "M3_outlook_falsifiable", "M4_self_health")},
        "src_hash": _src_hash(),
    }


def selftest():
    """判别力自证：负例必须被 validate 抓出（非恒真）。"""
    rows = []

    def rep(ok, msg):
        rows.append((msg, bool(ok)))

    good = build()
    e, w = validate(good)
    fresh_fixture = bool(e)
    if fresh_fixture:
        good = _selftest_plan()
        e, w = validate(good)
    rep(len(e) == 0, "正例：%s通过（%d err %d warn）"
        % ("fresh 夹具" if fresh_fixture else "当前派生", len(e), len(w)))
    rep(len(good["depth"]["dims"]) == 7, "深度七维齐全（覆盖/复用/回流/证据/自检/门禁卫生/闭环完成率）")
    rep(len(good["outlook"]["items"]) > 0, "展望非空")
    rep(good["timeline"]["total_rounds"] > 0, "时间线从账本派生非空")

    # 负例1：展望无 falsifier → 判红
    bad = json.loads(json.dumps(good))
    for it in bad["outlook"]["items"]:
        it.pop("falsifier", None)
    e1, _ = validate(bad)
    rep(any("falsifier" in x for x in e1), "负例：展望无 falsifier 被抓（不可失败=口号）")

    # 负例2：深度维不足 → 判红
    bad2 = json.loads(json.dumps(good))
    bad2["depth"]["dims"] = bad2["depth"]["dims"][:3]
    e2, _ = validate(bad2)
    rep(any("七维" in x for x in e2), "负例：深度维不足七维被抓（'深度不够'无法度量）")

    # 负例3：阶段谓词不足 → 判红
    bad3 = json.loads(json.dumps(good))
    bad3["stages"]["stage_predicates"] = []
    e3, _ = validate(bad3)
    rep(any("阶段谓词" in x for x in e3), "负例：阶段谓词不足被抓（靠感觉）")

    # 负例4：元机制缺位 → 判红
    bad4 = json.loads(json.dumps(good))
    bad4["meta"].pop("M3_outlook_falsifiable", None)
    e4, _ = validate(bad4)
    rep(any("M3_outlook_falsifiable" in x for x in e4), "负例：元机制缺位被抓")

    # 负例5：展望无 reflow_to → 判红
    bad5 = json.loads(json.dumps(good))
    for it in bad5["outlook"]["items"]:
        it.pop("reflow_to", None)
    e5, _ = validate(bad5)
    rep(any("reflow_to" in x for x in e5), "负例：展望无回流点被抓（悬空）")

    # S6/S7（R403 去除gate-verdict自指）：verdict的n_warn/n_err都不入哈希；来源五源之一变化仍改变哈希（判据可失败）。
    _h0 = _src_hash()
    _orig_sha = globals()["_sha"]
    try:
        globals()["_sha"] = lambda rel: ("changed" if rel == GROWTH_REL else _orig_sha(rel))
        rep(_src_hash() != _h0, "S7 growth 源变化仍使哈希源改变（判据可失败）")
    finally:
        globals()["_sha"] = _orig_sha
    _gv_path = "archive/.gate-verdict.json"
    _orig_load = globals()["_load"]
    _base_gv = dict(_orig_load(_gv_path, {}) or {})
    try:
        globals()["_load"] = lambda rel, default=None: (
            dict(_base_gv, n_err=(_base_gv.get("n_err") or 0) + 1, n_warn=(_base_gv.get("n_warn") or 0) + 7)
            if rel == _gv_path else _orig_load(rel, default))
        rep(_src_hash() == _h0, "S6 gate-verdict n_warn/n_err 不污染哈希源（去除自指）")
    finally:
        globals()["_load"] = _orig_load

    ok = all(c for _, c in rows)
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = _load(OUT_REL, None)
    except Exception:
        cur = None
    if cur is None:
        warnings.append("来时路复盘未生成：须 python scripts/journey_review.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("来时路复盘自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("来时路复盘判别力退化：负例未被抓出")
    # 浅维仅 WARN（可失败读数，不压绿；点名不造假）
    depth = cur.get("depth") or {}
    for d in depth.get("dims") or []:
        if d.get("short"):
            warnings.append("执行深度浅：%s=%.2f < %.2f（%s）"
                            % (d.get("key"), d.get("value", 0), d.get("min", 0), d.get("name")))
    rows.append({
        "item": "JOURNEY", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（SOP/元机制缺位·深度维不足·阶段谓词不足·展望不可失败·自证退化）；浅维 WARN",
        "note": "段 %d / 轮次 %d（缺口 %d）/ 深度 %s / 当前段 %s / 展望 %d / 浅维 %s"
                % (len(cur.get("stages", {}).get("stage_predicates") or []),
                   (cur.get("timeline") or {}).get("total_rounds", 0),
                   (cur.get("timeline") or {}).get("n_gaps", 0),
                   json.dumps(depth.get("readings") or {}, ensure_ascii=False),
                   (cur.get("stages") or {}).get("current", {}).get("stage", ""),
                   len((cur.get("outlook") or {}).get("items") or []),
                   ",".join(depth.get("shallow") or []) or "无")
    })
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for msg, c in rows:
            print(("PASS" if c else "FAIL"), msg)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", p)
        return 0
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
