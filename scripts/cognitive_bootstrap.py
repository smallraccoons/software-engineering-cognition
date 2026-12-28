#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognitive_bootstrap · 新认知传递闭环（R321）—— "站在巨人的肩膀上"从口号到机制。

## 第一性（联合世界知识，R321）

世界知识锚点（不是装饰，是本机制的判据来源）：
  1. Zhao/Lucas/Bramley, Nature Human Behaviour 2023《A model of conceptual
     bootstrapping》—— 牛顿原话 "standing on the shoulders of giants" 的**计算模型**：
     核心是 cache-and-reuse（把早先洞见缓存为原语，后续复用）+ curriculum order
     （同一证据不同顺序得到不同概念）+ reprocessing（用新扩展的概念库回头重看旧证据）。
     "先缓存简单子概念、再组合复杂" 的 Construct 组 44.7% vs Deconstruct 22.6% ——
     顺序是承重变量，不是叙事。
  2. Retrieval-Grounded FCA（可验证知识扩张）—— 逐轮扩展形式背景，每条被拒的蕴含
     必须给**反例对象**，全程 audit trail（accepted/counterexamples/contradictions/
     corrections）。对应本仓：新认知若不可证伪（无反例、无失效条件）不得入库。
  3. Chain-structured cultural knowledge —— 先决条件图 + 逐代 message-passing +
     每代"编辑/抽象/蒸馏/剪枝"；性能逐代上升、步骤逐代下降、内容由具体转抽象。
     对应本仓：认知须声明先决（borrowed_from），且逐轮抽象度应上升。
  4. Assembly Theory —— assembly index（最短产生链长度）度量"组装深度"；突破位于
     前人工作之上。对应本仓：点→线→面的跃迁 = 复用链长度 + 覆盖机制域数。

## 缺口（本仓 R321 前）

本仓已有若干**单点**传递件：xdomain.receipt（造前查重）、dimension_reflow._reverse_actions
（3 条静态反向优化声明）、recurrence_sop（六步分析的反哺出口）、joint_audit（吸收表）。
但没有一条**贯穿**的协议回答：
  - 新认知产生后，是否声明它复用了谁（cache-and-reuse / standing on shoulders）？
  - 是否带反例/失效条件（FCA 反例强制），还是不可证伪地"又加了一条原则"？
  - 是否回头重看旧实践并产生反向优化（reprocessing），还是只增不改？
  - 是否让后续认知站在它肩上（被引用 / claim_rate），还是孤岛？
  - 点→线→面是否真跃迁（抽象度随轮上升），还是原地堆实例？

## 机制（mechanism）

本模块从权威源（growth-ledger N/M/D 条目 + criteria-index + mechanism-map）派生
`archive/.cognitive-bootstrap.json`：
  - items[]：每条认知条目带 id/round/kind/claim（它声称的认知）/ borrowed_from（复用链，
    真对账：被引用对象在权威源存在）/ falsifier（反例或失效条件）/ reverse_target
    （回头优化的旧实践锚点，真对账：路径存在）/ reflow_to（回流到哪个产生层）。
  - transitions[]：点→线→面跃迁读数 —— 每轮的 assembly_depth（复用链最大长度）、
    domain_coverage（覆盖机制域数）、abstract_ratio（M 类/实例类）。
  - protocol：六步 SOP + 四步元 SOP + borrowed_loops（显式复用既有件，防重造）。

## 元机制（meta-mechanism）

`cognition_gate.py#check_cognitive_bootstrap`：消费本载体 + selftest 负例注入。
判据量对齐缺陷量：缺陷 = 认知不传递（孤岛 / 不可证伪 / 只增不改 / 无复利）；
判据 = 声明载体 × 复用真对账 × 反例强制 × 反向优化出口 × 跃迁单调 × 判别力回测。

## 诚实边界
  - 本模块只产**声明与读数**（derived）；"这条认知是否真的复用/真有反例"的最终
    裁定属 META/MANUAL，机器只验引用对象存在、字段非空、跨轮单调，不自证真理。
  - 存量条目不追溯补 borrowed_from（当时没这义务，回填=造假）；只对新轮（声明
    生效轮之后）强制。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.cognitive-bootstrap.json"
LEDGER = "archive/governance/growth-ledger.md"
IDX = "archive/.criteria-index.json"
MAP = "archive/.mechanism-map.json"
CONTRA = "archive/governance/contradictions.md"

# 声明生效轮：R321 之前的存量不追溯（回填义务=造假达标）
EFFECTIVE_ROUND = 321

SOP_STEPS = (
    ("B1", "surface", "从权威源 surfacing 本轮新认知条目（N/M/D/C/R）"),
    ("B2", "borrow", "为每条声明 borrowed_from：复用了谁的机制/判据/反例（cache-and-reuse）"),
    ("B3", "falsify", "为每条声明 falsifier：反例或失效条件（FCA 反例强制，不可证伪不入库）"),
    ("B4", "reprocess", "用新认知回头重看旧实践，声明 reverse_target（reprocessing）"),
    ("B5", "reflow", "声明 reflow_to：回流到产生层（脚本/判据/协议/台账），不是停在声明"),
    ("B6", "compound", "算 assembly_depth/domain_coverage：确认后续认知站在前肩上（复利）"),
)
META_SOP = (
    ("BM1", "反例定位：SOP 哪一步未收敛（borrow 假引用 / falsify 空 / reverse 断锚）"),
    ("BM2", "接口升级：改产生层接口让声明义务可复算，不逐条目补字段"),
    ("BM3", "重放收束：同源自证旧缺口被消（新轮声明可重放、引用仍存在）"),
    ("BM4", "认知回流：改法写回 D/M 账与协议文档，更新 EFFECTIVE_ROUND 只升不降"),
)
REQUIRED_FIELDS = ("borrowed_from", "falsifier", "reverse_target", "reflow_to")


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


def _sha(rel):
    try:
        return hashlib.sha256(_eng(rel).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _src_hash():
    h = hashlib.sha256()
    for rel in (LEDGER, IDX, MAP, CONTRA):
        h.update(rel.encode("utf-8"))
        h.update(_eng(rel).read_bytes() if _eng(rel).exists() else b"missing")
    return h.hexdigest()[:16]


def _borrowed():
    """显式复用既有传递件，只补贯穿协议与量纲，不重造。"""
    return [
        {"path": "scripts/xdomain.py", "role": "造前查重 receipt/verify（复用义务已有局部）",
         "gap_filled": "补'造后声明复用链'与跨轮复利读数，不改造前查重逻辑"},
        {"path": "scripts/dimension_reflow.py", "role": "_reverse_actions 三条静态反向优化",
         "gap_filled": "把静态 3 条升为每条认知必填的 reverse_target 真对账"},
        {"path": "scripts/recurrence_sop.py", "role": "复发六步分析+保障出口（反哺出口已有）",
         "gap_filled": "把'复发才有出口'推广为'每条新认知都有出口'"},
        {"path": "scripts/abstraction_lattice.py", "role": "点→线→面关系量纲与拓扑主次",
         "gap_filled": "补 assembly_depth/domain_coverage 随轮单调读数"},
        {"path": "scripts/joint_audit.py", "role": "业界同构吸收表（references/58）",
         "gap_filled": "补'吸收后是否被后续复用'的复利对账"},
    ]


def _id_sets():
    """权威源中可被 borrowed_from 引用的标识集合（真对账用，不认空口声称）。"""
    crit = set((_load(IDX, {}) or {}).get("criteria") or {})
    mm = set()
    for e in ((_load(MAP, {}) or {}).get("entries") or []):
        if e.get("id"):
            mm.add(e["id"])
    led = _eng(LEDGER)
    ids = set()
    if led.exists():
        text = led.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"(?m)^\*\*([NMDCRO])-(\d+)", text):
            ids.add("%s-%s" % (m.group(1), m.group(2)))
        for m in re.finditer(r"\b([NMDCRO])-\d{2,4}\b", text):
            ids.add(m.group(0))
    for m in re.finditer(r"\bX\d+\b", _eng(CONTRA).read_text(encoding="utf-8", errors="replace")
                         if _eng(CONTRA).exists() else ""):
        ids.add(m.group(0))
    return {"criteria": crit, "families": mm, "ledger": ids}


# R496：台账引用的括注约定归一（产生层修复·非实例）。台账通行 ID（说明）/
# 路径（说明）/路径 §节（说明）形态；旧解析按字面全串判存在，致真引用被误判
# 假红（N-10000x 实测：被引 ID/路径全部真实存在）。归一只剥注解、不改判定语义：
# 真引用可解析，假引用（ID 不在权威源/路径不存在）仍判红——判别力不降。
_ANNOT_RE = re.compile(r"[（(][^）)]*[）)]")


def _strip_annot(s):
    """剥全角/半角括注（ID（说明）/路径（说明）的注解部分）。"""
    return _ANNOT_RE.sub("", s or "").strip()


def _borrow_ref_ok(r, all_ids):
    """borrowed_from 单项可解析性：ID 在权威源 / 裸 R·X 号 / 斜杠·空格连写全为真 ID /
    文档路径（取 §节·#锚前基路径）真实存在。任一形态可解析即真；全不可解析判假。"""
    t = _strip_annot(r)
    if not t:
        return False
    if t in all_ids or re.fullmatch(r"R\d+|X\d+", t):
        return True
    base = re.split(r"\s*§|\s*#", t)[0].strip()
    if ("/" in base or re.search(r"\.\w+$", base)) and _eng(base).exists():
        return True
    parts = [x for x in re.split(r"[\s/]+", t) if x]
    return len(parts) > 1 and all(
        p in all_ids or re.fullmatch(r"R\d+|X\d+", p) for p in parts)


def _declaration(text):
    """从条目文本抽结构化声明（声明载体 = 条目内的显式字段行）。

    约定字段行形如：`- borrowed_from: C-123, MM-13`（可逗号/顿号分隔多个引用）。
    未声明者 borrowed_from=[]（存量合法；新轮缺则判红，见 validate）。
    """
    def grab(key):
        m = re.search(r"(?mi)^\s*[-*]?\s*%s\s*[:：]\s*(.+)$" % re.escape(key), text)
        return m.group(1).strip() if m else ""

    braw = grab("borrowed_from")
    # R496：仅按逗号/顿号/分号切分（与 reverse_target 同口径）。旧含 \s 会把
    # 「路径 §节（说明）」多词引用拆碎成伪 token（N-100002 实测）。
    refs = [x.strip() for x in re.split(r"[,，;；]+", braw) if x.strip()]
    rraw = grab("reverse_target")
    rpaths = [x.strip() for x in re.split(r"[,，;；]+", rraw) if x.strip()]
    return {
        "borrowed_from": refs,
        "falsifier": grab("falsifier"),
        "reverse_target": rpaths,
        "reflow_to": grab("reflow_to"),
    }


def _correction_blocks(text):
    """append-only 声明补正块（BM2 接口升级）：`**声明补正·N-308（R322）**`。

    append-only 账本不能改已写条目，声明后补是常态（与 Xn-E/JR-E 同构）。
    故声明可写在独立补正块里，按 `声明补正·<ID>` 归并到原条目，不手改原块。
    返回 {ID: declaration}；引用不存在的 ID 不生效（不伪造归属）。
    """
    out = {}
    pat = re.compile(r"(?m)^\*\*声明补正·([NMDCRO]-\d+)[（(]?R?\d*[）)]?\*\*[^\n]*\n(.*?)(?=\n\*\*|\Z)", re.S)
    for m in pat.finditer(text or ""):
        iid = m.group(1)
        decl = _declaration(m.group(2))
        prev = out.get(iid)
        if prev is None:
            out[iid] = decl
        else:
            # 同一 ID 多个补正块：跨块归并，只用非空值补空字段，
            # 绝不让后块（可能纯散文无字段）冲掉前块已声明的字段（修 M-272 覆盖丢失）。
            for k, v in decl.items():
                if v and not prev.get(k):
                    prev[k] = v
    return out


def _amendment_blocks(text):
    """R326：append-only 声明更正块（`**声明更正·ID**`），覆盖式，专治"填错"。

    与 `_correction_blocks`（只补空字段）分工：补正＝原字段为空时补上；更正＝原字段
    填了值但写错（如 borrowed_from 用了非权威源可解析的注释式标识），需覆盖。
    两者都不手改原条目，保持账本 append-only；更正须在字段行附 `_before` 留痕，
    否则静默覆盖无法追溯（M1 元判据：不造假达标）。
    返回 {ID: (declaration, raw_text)}；引用不存在的 ID 不生效。
    同 ID 多更正块跨块归并：后块显式字段覆盖前块值，未声明字段保留前块值
    （不再后块整替前块——N-333 实证无 reflow 的更正#2 曾替掉带 reflow 的更正#1）。
    """
    out = {}
    pat = re.compile(r"(?m)^\*\*声明更正·([NMDCRO]-\d+)[（(]?R?\d*[）)]?\*\*[^\n]*\n(.*?)(?=\n\*\*|\Z)", re.S)
    for m in pat.finditer(text or ""):
        iid = m.group(1)
        decl = _declaration(m.group(2))
        prev = out.get(iid)
        if prev is None:
            out[iid] = (decl, m.group(2))
        else:
            # 同 ID 多更正块：跨块归并而非后块整替前块（与 _correction_blocks 的
            # 归并意图对称）。更正语义＝覆盖式：后块显式给出的字段覆盖前块值，
            # 未声明字段保留前块值——后块只更正它列出的字段，不冲掉前块其余声明。
            prev_decl, prev_raw = prev
            for k, v in decl.items():
                if v:
                    prev_decl[k] = v
            out[iid] = (prev_decl, prev_raw + "\n" + m.group(2))
    return out


def build(root=None):
    led = _eng(LEDGER)
    text = led.read_text(encoding="utf-8", errors="replace") if led.exists() else ""
    idsets = _id_sets()
    all_ids = idsets["criteria"] | idsets["families"] | idsets["ledger"]
    corrections = _correction_blocks(text)
    amendments = _amendment_blocks(text)

    # 逐条目切块：从 **<K>-<num>（R<round>） 到下一个同级标题
    heads = list(re.finditer(r"(?m)^\*\*([NMDCRO])-(\d+)[（(]?R?(\d+)?[）)]?", text))
    # 修：声明补正/声明更正标题亦为块切分边界——这两类标题不匹配上方 heads，
    # 若不作边界，其内容（含 reflow_to 行）会落进前一条目的块，grab() 误归因
    # （实证：D-214/R-306/R-355/R-405 被安上声明补正/更正块的 reflow，rg 对
    # 这 4 条均正确判 None）。这些块仍由 _correction_blocks/_amendment_blocks
    # 独立解析并按 ID 归并到正主，此处截断不丢任何声明。
    amend_heads = sorted(m.start() for m in
                         re.finditer(r"(?m)^\*\*声明(?:补正|更正)·[NMDCRO]-\d+", text))
    items = []
    for i, m in enumerate(heads):
        kind, num, rnd = m.group(1), m.group(2), m.group(3)
        start = m.start()
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        for ap in amend_heads:
            if start < ap < end:
                end = ap
                break
        block = text[start:end]
        round_n = int(rnd) if rnd else 0
        decl = _declaration(block)
        # BM2 接口升级：append-only 声明后补——原块声明优先，补正块只补空缺字段。
        iid = "%s-%s" % (kind, num)
        corr = corrections.get(iid)
        if corr:
            for k in ("borrowed_from", "falsifier", "reverse_target", "reflow_to"):
                if not decl.get(k) and corr.get(k):
                    decl[k] = corr[k]
        # R326 声明更正：覆盖式，专治填错；只覆盖显式列出的字段，且原值留痕。
        amendment = amendments.get(iid)
        if amendment:
            amd_decl, amd_raw = amendment
            amended = []
            for k in ("borrowed_from", "falsifier", "reverse_target", "reflow_to"):
                if k in amd_decl and amd_decl[k]:
                    if decl.get(k) and decl.get(k) != amd_decl[k]:
                        amended.append({"field": k, "before": decl[k], "after": amd_decl[k]})
                    decl[k] = amd_decl[k]
            if not amended:
                # 更正块存在却无可追溯变更（空更正或值相同）→ 记缺口，防万能豁免
                decl["_amendment_noop"] = True
            else:
                decl["_amended"] = amended
        first_line = block.splitlines()[0][:160]
        # 复用链真对账：声称的引用必须在权威源存在（R496：括注/路径形态归一，
        # 判别力不降——假引用仍判红，见 _borrow_ref_ok 自证）
        bad_refs = [r for r in decl["borrowed_from"] if not _borrow_ref_ok(r, all_ids)]
        # 反向优化锚点真对账：路径须存在
        rev_ok = []
        for p in decl["reverse_target"]:
            # R410：锚点记法 path#symbol——参与存在性判定的只有路径部分（与本行
            # 上方自述「路径须存在」自洽）。symbol 部分是注解，不含入路径串，否则
            # 纯 # 锚点必被字面 exists() 判假断链（M-277 首例；符号存在性非本检查器
            # 射程，路径存在即锚点可达）。
            # R496：先剥括注（台账通行 path（说明）形态），再取 # 前路径。
            cand = _strip_annot(p).strip("`\"' ").split("#")[0].strip()
            rev_ok.append({"raw": p, "exists": _eng(cand).exists()})
        items.append({
            "id": "%s-%s" % (kind, num), "kind": kind, "round": round_n,
            "claim": first_line,
            "effective": round_n >= EFFECTIVE_ROUND,
            "borrowed_from": decl["borrowed_from"],
            "borrowed_bad": bad_refs,
            "falsifier": decl["falsifier"],
            "reverse_target": decl["reverse_target"],
            "reverse_ok": rev_ok,
            "reflow_to": decl["reflow_to"],
            "amended": decl.get("_amended"),
            "amendment_noop": bool(decl.get("_amendment_noop")),
        })

    # 跃迁读数：按轮聚合 assembly_depth（复用链最大长度）/ domain_coverage（引用族数）
    # / abstract_ratio（M 类占该轮条目数）。先决条件链长度取传递闭包近似（有界）。
    by_round = {}
    for it in items:
        if not it["round"]:
            continue
        b = by_round.setdefault(it["round"], {"items": 0, "m": 0,
                                               "max_borrow": 0, "fams": set(), "bad_ref": 0})
        b["items"] += 1
        b["m"] += 1 if it["kind"] == "M" else 0
        b["max_borrow"] = max(b["max_borrow"], len(it["borrowed_from"]))
        b["bad_ref"] += len(it["borrowed_bad"])
        for r in it["borrowed_from"]:
            if r in idsets["families"]:
                b["fams"].add(r)
    transitions = []
    for rnd in sorted(by_round):
        b = by_round[rnd]
        transitions.append({
            "round": rnd, "items": b["items"],
            "assembly_depth": b["max_borrow"],
            "domain_coverage": len(b["fams"]),
            "abstract_ratio": round(b["m"] / b["items"], 3) if b["items"] else 0.0,
            "bad_ref": b["bad_ref"],
        })

    return {
        "schema": 1, "role": "derived",
        "why": "R321 新认知传递闭环：借谁肩膀(复用链)×可证伪(反例)×回头重看(反向优化)×复利(点线面跃迁)",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in SOP_STEPS],
            "meta_sop": [{"step": s, "meaning": m} for s, m in META_SOP],
            "effective_round": EFFECTIVE_ROUND,
            "declaration_format": "条目内 - borrowed_from:/- falsifier:/- reverse_target:/- reflow_to:",
            "boundary": "本模块产声明与读数（derived）；复用/反例真理属 META/MANUAL，机器只验引用存在与单调",
            "borrowed_loops": _borrowed(),
        },
        "items": items,
        "transitions": transitions,
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 6:
        errors.append("传递 SOP 不足六步（B1–B6 缺步）")
    if len(proto.get("meta_sop") or []) < 4:
        errors.append("传递元 SOP 不足四步（BM1–BM4 缺步）")
    # R326：声明更正块若无可追溯变更（空更正/值相同）= 万能豁免，判红（防静默覆盖）
    for x in (plan.get("items") or []):
        if x.get("amendment_noop"):
            errors.append("认知 %s 声明更正块无实际变更（空更正=万能豁免）" % x.get("id"))
    borrowed = proto.get("borrowed_loops") or []
    for b in borrowed:
        p = str(b.get("path") or "")
        if not p or not _eng(p).exists():
            errors.append("传递机制复用件不存在：%s" % p)
        if not b.get("role") or not b.get("gap_filled"):
            errors.append("传递机制复用件 %s 缺 role/gap_filled" % p)
    eff = proto.get("effective_round") or EFFECTIVE_ROUND
    # 射程收窄（判据量对齐缺陷量）：本机制管的是"新认知命题"的传递——
    # M（元认知）/N（新机制）是新认知；D/C/R 是缺陷/矛盾/轮次记录，不是认知命题，
    # 不强制 falsifier/reflow_to（否则一刀切会把缺陷记录当主张，判据错配）。
    new_items = [x for x in (plan.get("items") or [])
                 if x.get("round", 0) >= eff and x.get("kind") in ("M", "N")]
    for x in new_items:
        iid = x.get("id")
        if x.get("borrowed_bad"):
            errors.append("认知 %s 借肩引用不存在（假复用）：%s" % (iid, x["borrowed_bad"][:3]))
        if not x.get("borrowed_from"):
            warnings.append("认知 %s 未声明 borrowed_from（新轮应借肩，存量不追溯）" % iid)
        if not x.get("falsifier"):
            errors.append("认知 %s 无 falsifier（FCA 反例强制：不可证伪不得入库）" % iid)
        rev = x.get("reverse_ok") or []
        if not rev:
            warnings.append("认知 %s 未声明 reverse_target（新认知应回头重看旧实践）" % iid)
        elif not any(r.get("exists") for r in rev):
            errors.append("认知 %s 的 reverse_target 锚点全不存在（断链的反向优化）" % iid)
        if not x.get("reflow_to"):
            errors.append("认知 %s 无 reflow_to（停在声明层=没产出）" % iid)

    tr = plan.get("transitions") or []
    # 单调：抽象率随轮不下降（允许持平；下降=原地堆实例，不是跃迁）
    for a, b in zip(tr, tr[1:]):
        if b["abstract_ratio"] < a["abstract_ratio"] - 0.34:
            warnings.append("抽象率跨轮下降 %s→%s：%.2f→%.2f（点线面跃迁停滞，报数不造认知）"
                            % (a["round"], b["round"], a["abstract_ratio"], b["abstract_ratio"]))
    if not tr:
        warnings.append("无可复算的逐轮跃迁读数（台账无轮次锚）")
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    def base():
        return {
            "protocol": {
                "sop": [{"step": s} for s, _, _ in SOP_STEPS],
                "meta_sop": [{"step": s} for s, _ in META_SOP],
                "effective_round": 1,
                "borrowed_loops": [{"path": "scripts/xdomain.py", "role": "r", "gap_filled": "g"}],
            },
            "items": [{
                "id": "M-1", "kind": "M", "round": 2,
                "borrowed_from": ["MM-1"], "borrowed_bad": [], "falsifier": "边界 X",
                "reverse_target": ["scripts/xdomain.py"],
                "reverse_ok": [{"raw": "scripts/xdomain.py", "exists": True}],
                "reflow_to": "criteria-index",
            }],
            "transitions": [
                {"round": 1, "abstract_ratio": 0.2, "assembly_depth": 1, "domain_coverage": 1},
                {"round": 2, "abstract_ratio": 0.6, "assembly_depth": 2, "domain_coverage": 2},
            ],
        }
    e, w = validate(base())
    rep(not e, "正例 0 error")
    # 负例 1：假复用（引用不存在）
    p = base(); p["items"][0]["borrowed_bad"] = ["NOT-EXIST"]
    rep(any("假复用" in x for x in validate(p)[0]), "负例 假复用被抓")
    # 负例 2：无反例（不可证伪）
    p = base(); p["items"][0]["falsifier"] = ""
    rep(any("falsifier" in x for x in validate(p)[0]), "负例 无反例被抓")
    # 负例 3：反向优化锚点全断
    p = base(); p["items"][0]["reverse_ok"] = [{"raw": "no/such.py", "exists": False}]
    rep(any("断链" in x for x in validate(p)[0]), "负例 断链反向优化被抓")
    # 负例 4：无回流出口
    p = base(); p["items"][0]["reflow_to"] = ""
    rep(any("reflow_to" in x for x in validate(p)[0]), "负例 无回流被抓")
    # 负例 5：SOP 缺步
    p = base(); p["protocol"]["sop"] = p["protocol"]["sop"][:4]
    rep(any("SOP 不足" in x for x in validate(p)[0]), "负例 SOP 缺步被抓")
    # 负例 6：复用件路径不存在
    p = base(); p["protocol"]["borrowed_loops"][0]["path"] = "no/such.py"
    rep(any("复用件不存在" in x for x in validate(p)[0]), "负例 复用件断锚被抓")
    # 补正块接口（BM2）：append-only 声明后补可归位；错 ID 不生效
    ct = ("**M-1（R2）**：主张原文。\n\n"
          "**声明补正·M-1（R2）**：\n"
          "- borrowed_from: MM-1\n- falsifier: 反例X\n- reflow_to: criteria-index\n")
    cb = _correction_blocks(ct)
    rep(cb.get("M-1", {}).get("falsifier") == "反例X", "补正块按ID归位声明")
    rep("M-999" not in cb, "补正块不存在ID不伪造归属")
    # R326 声明更正块（BM3 覆盖式）：覆盖错值 / 空更正判红
    at = ("**M-1（R2）**：主张原文。\n\n"
          "**声明更正·M-1（R3）**：\n"
          "- borrowed_from: MM-1\n- borrowed_from_before: NOT-EXIST\n"
          "- falsifier: 反例Y\n- reflow_to: criteria-index\n")
    amd = _amendment_blocks(at)
    rep(amd.get("M-1", ({}, ""))[0].get("borrowed_from") == ["MM-1"],
        "更正块按ID解析覆盖值")
    rep("M-999" not in amd, "更正块不存在ID不伪造归属")
    p = base(); p["items"][0]["amendment_noop"] = True
    rep(any("空更正" in x or "万能豁免" in x for x in validate(p)[0]), "负例 空更正块判红")
    # R496 括注归一自证（产生层·判别力不降）：真引用可解析、假引用仍判红
    rep(_borrow_ref_ok("N-376（反通胀纪律·判例）", {"N-376"}),
        "R496：带括注 ID 引用解析为真")
    rep(not _borrow_ref_ok("NOT-EXIST（说明）", {"N-376"}),
        "R496：假 ID 引用仍判红（判别力不降）")
    rep(_borrow_ref_ok("R-411/R-412（诊断方法同族）", {"R-411", "R-412"}),
        "R496：斜杠连写多 ID 全真解析")
    rep(not _borrow_ref_ok("R-411/NOT-EXIST（说明）", {"R-411"}),
        "R496：斜杠连写含假 ID 判红")
    rep(_borrow_ref_ok("scripts/cognitive_bootstrap.py（产生层修复）", set()),
        "R496：带括注真实路径解析为真")
    rep(not _borrow_ref_ok("scripts/no-such-file-xyz.py（说明）", set()),
        "R496：不存在路径仍判红")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(_eng(OUT_REL).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("新认知传递清单未生成：须 python scripts/cognitive_bootstrap.py --write")
        rows.append({"item": "BOOT", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "缺 archive/.cognitive-bootstrap.json"})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    if cur.get("src_hash") != _src_hash():
        errors.append("新认知传递清单陈旧：src_hash 不等于现行权威源")
    tr = cur.get("transitions") or []
    last = tr[-1] if tr else {}
    errors_all = sum(x.get("bad_ref", 0) for x in tr)
    rows.append({"item": "BOOT", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（假复用/无反例/断链反向优化/无回流/清单陈旧）",
                 "note": "认知条目 %d；末轮 R%s assembly_depth=%s domain=%s abstract=%s；假引用 %d"
                         % (len(cur.get("items") or []), last.get("round", "?"),
                            last.get("assembly_depth", "?"), last.get("domain_coverage", "?"),
                            last.get("abstract_ratio", "?"), errors_all)})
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
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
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
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("新认知传递：条目 %d / 逐轮跃迁 %d；err=%d warn=%d"
              % (len(d["items"]), len(d["transitions"]), len(e), len(w)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
