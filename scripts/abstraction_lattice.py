#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""abstraction_lattice · 抽象格：SOP/LOOP 的关系量纲 × 粒度 × 层次 × 主次提炼（R319）。

## 第一性：为什么现有 SOP/LOOP 提炼停留在具象层

references/36 是「取数→推荐→副本模拟→裁定→执行→复验」的步骤清单；
references/52 是「产出→观测→归因→回流」的四段文字；references/62 是「复用哪些脚本」的清单。
它们都正确，但都停留在**具象步骤名**：没有声明节点处于哪一层、判定对象粒度是什么、
判据的物理量纲是什么、步骤之间是何种关系。于是：
  · SOP 与 LOOP 无法区分（一串前向步骤被叫作 loop，实际没有回边）；
  · 关键节点靠数量（support）而非拓扑承重（割点/介数/回边控制点）；
  · 跨粒度判定（族层判据管实例层缺陷）无 bridge 声明，量纲错配不可见。

R282 已有 cognition_graph（41 认知节点 / 756 边 / 5 类边），但边只用于统计中心度，
**没有被抽象成 SOP/LOOP 的关系量纲**。本模块不重造图，只做一层抽象接口：
把既有派生边映射为 6 类关系量纲，把既有族/判据/裁定映射为 4 层节点，
再对「层次、主次、粒度、量纲」四个控制维度做可失败判据。

## 四个控制维度（缺一即匿名机制）

  层次 LEVEL      INSTANCE / MECHANISM / FAMILY / MOTHER_RULE
  粒度 GRANULARITY 判定对象的物理量粒度；跨粒度边须声明 bridge 映射规则
  量纲 DIMENSION  ORDER / DEPEND / RECONCILE / CONTAIN / EQUIV / FEEDBACK
  主次 ROLE       key 须有拓扑承重证据（cut / betweenness / 回边）+ support>=3 + basis；
                  纯计数只能报 leaf（基数不能冒充拓扑量纲）

## 判据（可失败，非恒真）

  - 节点四元组（view/level/granularity/dimension）缺项且被标 key → ERROR
  - 边 relation 未定义 / 无 evidence → ERROR
  - 跨粒度边无 bridge 声明 → ERROR
  - 声明为 LOOP 的模板无 FEEDBACK 回边（伪闭环）→ ERROR
  - key 节点只有 support、无拓扑承重依据 → ERROR（基数冒充拓扑）
  - 无既有 loop/SOP 复用清单 → ERROR（防重造，与 ACL 同纪律）
  - 抽象饥饿（具象/抽象比、无量纲边、伪 LOOP）→ WARN 并进入触发器，不静默

用法：python abstraction_lattice.py [--write|--check|--selftest|--json] [--if-stale] [--root ...]
输出：archive/.abstraction-lattice.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from collections import defaultdict, deque
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover
    _P = None

OUT_REL = "archive/.abstraction-lattice.json"
GRAPH_REL = "archive/.cognition-graph.json"
MAP_REL = "archive/.mechanism-map.json"
IDX_REL = "archive/.criteria-index.json"
ACL_REL = "archive/.active-cognition-loop.json"
MRA_REL = "archive/.multiround-ablation.json"
# R452 Gap①：母规则顶层源——carrier-manifest 模式（元机制/模式）＋ essence-contract E1–E5（机制本体）。
CM_REL = "archive/governance/carrier-manifest.json"
EC_REL = "archive/.essence-contract.json"
REBUILD_AUDIT_REL = "archive/.abstraction-lattice-rebuilds.jsonl"

# R320 遍历递归：有界深度，防无源递归无限展开（第一性：递归必须有终止量纲）
MAX_TRAVERSE_DEPTH = 5

LEVELS = ("INSTANCE", "MECHANISM", "FAMILY", "MOTHER_RULE")

# 关系量纲：SOP 是前向边的归纳；LOOP 必须含 FEEDBACK 回边
RELATIONS = {
    "ORDER": "先后/时序：A 必须在 B 之前",
    "DEPEND": "依赖：B 成立以 A 为前提",
    "RECONCILE": "双向对账：结构⇄内容互证",
    "CONTAIN": "射程/包含：A 的对象集合覆盖 B",
    "EQUIV": "同构/等价：同一机理的不同载体",
    "FEEDBACK": "回边：结果回流到产生层（LOOP 的根量纲）",
}

# 复用 cognition_graph 既有边类型，不重新定义图（防第二真相源）
GRAPH_TO_REL = {
    "CO_CARRIED": ("EQUIV", "同一判据承载：可复算共载证据"),
    "SAME_FAMILY": ("CONTAIN", "同一 harvest family：族射程"),
    "SAME_CELL": ("CONTAIN", "同一 (对象,关系) 格坐标"),
    "SAME_ROUND": ("ORDER", "同轮产出：时序量纲"),
    "LEXICAL": ("", "词面共现只作弱证据，不升为关系量纲"),
}

MIN_SUPPORT = 3
MIN_BORROWED = 3


def _eng(rel):
    if _P is not None:
        return Path(str(_P.eng(rel)))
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
    # R452 Gap①：carrier-manifest/essence-contract 是稳定治理件（非每轮追加），
    # 整文件入 hash 不引入派生链反馈环（与 ACL 收据每轮追加须只取 DECISION 项不同）→ 纳入陈旧判定。
    for rel in (GRAPH_REL, MAP_REL, IDX_REL, MRA_REL, CM_REL, EC_REL,
                "archive/.dimension-reflow.json"):
        h.update(rel.encode("utf-8"))
        h.update(_eng(rel).read_bytes() if _eng(rel).exists() else b"missing")
    # R320 第一性：AL 只用 ACL 的 DECISION 项构建母规则节点，故 hash 也只取
    # DECISION 项的结构化内容（id/decision_ref/basis/level），而非整个 ACL 文件。
    # ACL 收据每轮追加会整体改文件，若整文件入 hash 则"execute→收据变→AL 陈旧"
    # 形成派生链循环；DECISION 项在 execute 前后稳定，是正确的作用域。
    acl = _load(ACL_REL, {}) or {}
    dec = [x for x in (acl.get("items") or []) if x.get("mode") == "DECISION"]
    h.update(ACL_REL.encode("utf-8"))
    h.update(json.dumps([{k: x.get(k) for k in ("id", "decision_ref", "basis", "level")}
                         for x in dec], ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return h.hexdigest()[:16]


def _rebuild_decision(cur, cur_hash):
    """R451 生长即重建：纯判定函数（与磁盘 IO 分离，selftest 可直测）。

    返回 (needs, trigger)：missing=格不存在；stale=源已变；None=无需重建。
    第一性：格是纯派生件，「陈旧」恒意味着「从源重算」——不存在需人工裁决的第三态；
    判定与写盘分离才能让「按需重建」既免手动滞后、又不无谓改写新鲜工件。
    """
    if cur is None:
        return True, "missing"
    if cur.get("src_hash") != cur_hash:
        return True, "stale"
    return False, None


def _rebuild_audit_rec(old_plan, new_plan, trigger):
    """R451 审计记录（纯函数）：保「生长→重建」信号——新旧 hash＋节点/边增量。"""
    om = (old_plan or {}).get("metrics") or {}
    nm = (new_plan or {}).get("metrics") or {}
    return {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "trigger": trigger,
        "old_src_hash": (old_plan or {}).get("src_hash"),
        "new_src_hash": new_plan.get("src_hash"),
        "n_nodes": nm.get("n_nodes"), "n_edges": nm.get("n_edges"),
        "d_nodes": (nm.get("n_nodes") or 0) - (om.get("n_nodes") or 0),
        "d_edges": (nm.get("n_edges") or 0) - (om.get("n_edges") or 0),
    }


def _append_rebuild_audit(path, rec):
    """R451 审计落盘：append-only JSONL。该文件不入 _src_hash（无派生链反馈环）。"""
    p = Path(str(path))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _borrowed():
    """显式复用既有 loop/SOP 载体，只补抽象量纲接口，不整轮重造。"""
    return [
        {"path": "scripts/cognition_graph.py",
         "role": "点→线→面派生边与中心度（41 节点/756 边）",
         "gap_filled": "把既有边类型映射为 6 类关系量纲，不改图本身"},
        {"path": "references/36-容量轮转SOP.md",
         "role": "取数→推荐→副本模拟→裁定→执行→复验 六步 SOP",
         "gap_filled": "补步间关系量纲与粒度 bridge 声明"},
        {"path": "references/52-方法论loop与写作逻辑链.md",
         "role": "产出→观测→归因→回流 四段 loop",
         "gap_filled": "以 FEEDBACK 回边区分真 LOOP 与伪 LOOP"},
        {"path": "scripts/active_cognition_loop.py",
         "role": "EXECUTE/REFLOW/DECISION 执行收据与状态互知",
         "gap_filled": "补抽象饥饿触发器，不重复执行器"},
        {"path": "archive/.mechanism-map.json",
         "role": "19 族的格坐标与别名检索（MM 命名律）",
         "gap_filled": "复用格坐标作为族层 dimension，不另造族"},
    ]


def _r454_pattern_crit_edges(cm, nodes, seen, edges):
    """R454 V1：pattern→判据上升边（carrier-manifest consumer 脚本 <base>.py → CRIT:check_<base>）。
    构建时验证目标存在才落 CONTAIN 边（复用 R452 权威源派生模式）；无目标不落（不伪造）。"""
    n = 0
    for p in (cm.get("patterns") or []):
        pid = str(p.get("id") or "")
        msrc = "META:pattern:" + pid
        if not pid or msrc not in nodes:
            continue
        script = str((p.get("consumer") or {}).get("script") or "")
        base = script[:-3] if script.endswith(".py") else script
        if not base:
            continue
        cand = "CRIT:check_" + base
        if cand in nodes and (msrc, cand, "CONTAIN") not in seen:
            seen.add((msrc, cand, "CONTAIN"))
            edges.append({"src": msrc, "dst": cand, "relation": "CONTAIN",
                          "evidence": {"pattern": pid, "consumer_script": script},
                          "granularity_bridge": "模式（元）→判据（机制）：consumer 脚本映射"})
            n += 1
    return n


def _r454_family_cell_edges(mm, nodes, seen, edges):
    """R454 H2：族→cell SAME_CELL 横向边（MM cell[obj,rel] → CELL:obj/rel·真实格坐标）。
    构建时验证 CELL 节点存在才落（SAME_CELL 量纲·映射 CONTAIN）；不存在不落。"""
    n = 0
    for e in (mm.get("entries") or []):
        fid = e.get("id")
        cell = e.get("cell") or []
        if not fid or len(cell) < 2:
            continue
        msrc = "FAMILY:" + str(fid)
        cn = "CELL:" + "/".join(str(x) for x in cell[:2])
        if msrc in nodes and cn in nodes and (msrc, cn, "CONTAIN") not in seen:
            seen.add((msrc, cn, "CONTAIN"))
            edges.append({"src": msrc, "dst": cn, "relation": "CONTAIN",
                          "evidence": {"family": fid, "cell": cell[:2], "via": "SAME_CELL"},
                          "granularity_bridge": "族↔cell：真实格坐标 SAME_CELL"})
            n += 1
    return n


def _r454_round_order_edges(nodes, seen, edges):
    """R454 H3：ROUND 时序链（连续轮号都存在 → ORDER 边·真实时序·碎片收束）。
    号断＝非相邻轮，不落边（不伪造）。"""
    def _rid(i):
        digits = "".join(ch for ch in i.split(":", 1)[1] if ch.isdigit())
        return int(digits) if digits else 0
    rounds = sorted((i for i in nodes if i.startswith("ROUND:")), key=_rid)
    n = 0
    for a, b in zip(rounds, rounds[1:]):
        na, nb = _rid(a), _rid(b)
        if nb != na + 1:
            continue
        if (a, b, "ORDER") not in seen:
            seen.add((a, b, "ORDER"))
            edges.append({"src": a, "dst": b, "relation": "ORDER",
                          "evidence": {"round_from": na, "round_to": nb},
                          "granularity_bridge": "轮次时序链：连续轮号＝真实时序顺序"})
            n += 1
    return n

def _r455_provenance_edges(idx, nodes, seen, edges):
    """R455 联动·溯源边：判据 derived_by/origin 轮号 → ROUND 节点（真实出处·ORDER 时序）。
    构建时验证 ROUND 节点存在才落；无则不落（假设被证伪·诚实）。"""
    n = 0
    for cid, c in (idx.get("criteria") or {}).items():
        if not isinstance(c, dict):
            continue
        src_ref = c.get("derived_by")
        if isinstance(src_ref, dict):
            src_ref = src_ref.get("by") or src_ref.get("round")
        m = re.search(r"R(\d+)", str(src_ref or ""))
        if not m:
            org = c.get("origin")
            if isinstance(org, dict):
                m = re.search(r"R(\d+)", str(org.get("at") or org.get("round") or ""))
        if not m:
            continue
        rid = "ROUND:R" + m.group(1)
        dst = "CRIT:" + str(cid)
        if rid in nodes and dst in nodes and (rid, dst, "ORDER") not in seen:
            seen.add((rid, dst, "ORDER"))
            edges.append({"src": rid, "dst": dst, "relation": "ORDER",
                          "evidence": {"derived_by": str(src_ref)},
                          "granularity_bridge": "轮次→判据：derived_by 真实出处时序"})
            n += 1
    return n


def _r455_guidance(nodes, edges):
    """R455 自顶向下指导：母规则经 CONTAIN 下降指导的覆盖率＋最大深度。
    联动≠指导——母规则须真正向下指导（有下降）才算指导；测的好须可判别。"""
    cadj = defaultdict(set)
    for e in edges:
        if e.get("relation") == "CONTAIN":
            cadj[e["src"]].add(e["dst"])
    mothers = [i for i in nodes if nodes[i]["level"] == "MOTHER_RULE"]
    guided = 0
    max_depth = 0
    for m in mothers:
        seen_m = {m}
        stack = [(m, 0)]
        d = 0
        while stack:
            x, dd = stack.pop()
            d = max(d, dd)
            for y in cadj.get(x, ()):
                if y not in seen_m:
                    seen_m.add(y)
                    stack.append((y, dd + 1))
        if len(seen_m) > 1:
            guided += 1
        max_depth = max(max_depth, d)
    cov = round(guided / len(mothers), 3) if mothers else None
    return cov, max_depth


def _r455_hypotheses(cm, mm, idx, nodes, edges):
    """R455 假设验证登记：联动候选＝假设（源→目标）；构建时验证＝实验；
    confirmed＝边实落（假设成立）；falsified＝目标不存在（假设被证伪·不伪造）。"""
    eset = {(e["src"], e["dst"], e["relation"]) for e in edges}
    tested = confirmed = falsified = 0
    for p in (cm.get("patterns") or []):
        pid = str(p.get("id") or "")
        msrc = "META:pattern:" + pid
        if not pid or msrc not in nodes:
            continue
        script = str((p.get("consumer") or {}).get("script") or "")
        base = script[:-3] if script.endswith(".py") else script
        tested += 1
        if base and (msrc, "CRIT:check_" + base, "CONTAIN") in eset:
            confirmed += 1
        else:
            falsified += 1
    for e in (mm.get("entries") or []):
        fid = e.get("id")
        cell = e.get("cell") or []
        if not fid or len(cell) < 2:
            continue
        msrc = "FAMILY:" + str(fid)
        if msrc not in nodes:
            continue
        tested += 1
        cn = "CELL:" + "/".join(str(x) for x in cell[:2])
        if (msrc, cn, "CONTAIN") in eset:
            confirmed += 1
        else:
            falsified += 1
    for cid, c in (idx.get("criteria") or {}).items():
        if not isinstance(c, dict):
            continue
        src_ref = c.get("derived_by")
        m = re.search(r"R(\d+)", str(src_ref or "")) if src_ref else None
        if not m:
            continue
        tested += 1
        rid = "ROUND:R" + m.group(1)
        if (rid, "CRIT:" + str(cid), "ORDER") in eset:
            confirmed += 1
        else:
            falsified += 1
    return {"tested": tested, "confirmed": confirmed, "falsified": falsified}

_R458_NODE_RE = re.compile(r"\b((?:META|ROUND|RECEIPT|FAMILY|CELL|CRIT|LEDGER|COG|FILE|REF):[A-Za-z0-9_./-]+)")


def _r458_scan_citations(text, nodes):
    """R458 纯：扫文本中引用且目标节点实存的格节点 ID（验证不伪造·模式示例如 Rxxx/<base> 不入）。"""
    cited = set()
    for m in _R458_NODE_RE.finditer(text):
        tok = m.group(1).rstrip(".,;:)）】、，。")
        if tok in nodes:
            cited.add(tok)
    return cited


def _r458_reference_carriers(nodes, seen, edges):
    """R458 下一螺旋·从过往实践挖真实源：扫 references/*.md 对格节点 ID 的引用，
    目标节点存在才落 REF→节点 DEPEND 边（机器派生·改源不改派生·验证不伪造）。
    从实践中来（references 实践文档）到实践中去（连入格·可导航）。"""
    ref_dir = _eng("references")
    if not ref_dir or not ref_dir.exists():
        return 0
    n = 0
    for f in sorted(ref_dir.glob("*.md")):
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        cited = _r458_scan_citations(text, nodes)
        if not cited:
            continue
        ref_id = "REF:references/" + f.name
        if ref_id not in nodes:
            nodes[ref_id] = {
                "id": ref_id, "level": "INSTANCE", "granularity": "实践文档",
                "dimension": "ORDER",
                "basis": "references 实践文档引用格节点（R458 挖过往实践真实源）",
                "view_by": "derived:level", "view": "执行",
                "source": "r458-reference-carriers",
            }
        for tok in sorted(cited):
            if (ref_id, tok, "DEPEND") not in seen:
                seen.add((ref_id, tok, "DEPEND"))
                edges.append({
                    "src": ref_id, "dst": tok, "relation": "DEPEND",
                    "evidence": {"cited_in": f.name, "node_id": tok},
                    "granularity_bridge": "实践文档→格节点：reference 引用节点（验证存在·不伪造）",
                })
                n += 1
    return n


def _r458_ledger_round_nodes(idx, nodes):
    """R458 下一螺旋·补真实源提假设验证：从台账过往实践挖轮号，为「判据 derived_by 引用
    且台账有实践证据（## Rxxx 标题）但格中缺 ROUND 节点」的轮补 ROUND 节点（机器派生·验证不伪造）。
    补上后 _r455_provenance 自动确认溯源边→假设验证维提升。从实践中来（台账）到实践中去（confirmed）。"""
    ref_rounds = set()
    for cid, c in (idx.get("criteria") or {}).items():
        if not isinstance(c, dict):
            continue
        src = c.get("derived_by")
        if isinstance(src, dict):
            src = src.get("by") or src.get("round")
        m = re.search(r"R(\d+)", str(src or ""))
        if m:
            ref_rounds.add(int(m.group(1)))
    ledger_rounds = set()
    try:
        led = _eng("archive/governance/growth-ledger.md").read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^##\s*R(\d+)", led):
            ledger_rounds.add(int(m.group(1)))
    except OSError:
        return 0
    n = 0
    for rn in sorted(ref_rounds & ledger_rounds):
        rid = "ROUND:R" + str(rn)
        if rid not in nodes:
            nodes[rid] = {
                "id": rid, "level": "FAMILY", "granularity": "轮次",
                "dimension": "ORDER",
                "basis": "台账实践轮次锚 R%d（R458 挖过往实践补真实源·判据 derived_by 实证）" % rn,
                "view_by": "derived:level", "view": "治理",
                "source": "r458-ledger-rounds",
            }
            n += 1
    return n


def _r463_ledger_dependency_edges(nodes, seen, edges, led_text=None):
    """R463 推荐2·台账引用挖掘：从台账过往实践挖 ROUND→ROUND DEPEND 依赖边（验证不伪造）。
    两路（均回指·源/目标 ROUND 节点实存才落边）：
      ① borrowed_from 显式依赖：条目「borrowed_from: C-294,…」→ 解析被引条目锚轮（eid→round）→ 被引轮<本条轮 → DEPEND。
      ② 散文回指（严标记·防假阳性）：引用动词「见/引/基于/参照/沿用/依据 Ryyy」或反引号物证「Ryyy `物证`」→ 被引轮<本条轮 → DEPEND。先剥条目自身锚（自家轮号不作候选·防桥接误捕）。
    前向引用不落（依赖指向既往工作）·节点不实存不落边（不伪造）·borrowed_from 仅解析条目引用（判据名等不落）。
    从实践中来（台账显式引用）到实践中去（连入格·可导航依赖）。改源不改派生：重派格即得。"""
    if led_text is None:
        try:
            led_text = _eng("archive/governance/growth-ledger.md").read_text(encoding="utf-8")
        except OSError:
            return 0
    anchor_re = re.compile(r"\*\*([NMDCR])-(\d+)（R(\d+)）\*\*")
    anchors = [(m.start(), m.group(1) + "-" + m.group(2), int(m.group(3))) for m in anchor_re.finditer(led_text)]
    if not anchors:
        return 0
    eid2round = {eid: rnd for _, eid, rnd in anchors}
    anchor_head_re = re.compile(r"^\*\*[NMDCR]-\d+（R\d+）\*\*")
    blocks = []
    for i, (pos, eid, rnd) in enumerate(anchors):
        end = anchors[i + 1][0] if i + 1 < len(anchors) else len(led_text)
        # 剥掉条目自身锚：自家轮号（**N-301（R30）** 之 R30）不得作散文引用候选·防桥接误捕
        blocks.append((rnd, eid, anchor_head_re.sub("", led_text[pos:end], count=1)))
    cite_pats = [
        re.compile(r"(?:见|引|基于|参照|沿用|依据)\s*R(\d{2,3})"),  # 引用动词＋轮号（沿用 R45）
        re.compile(r"R(\d{2,3})\s+`[^`]+`"),                        # 轮号＋反引号物证（R300 `.family-cap-review`）
    ]
    n = 0
    for rnd, eid, text in blocks:
        src_id = "ROUND:R%d" % rnd
        if src_id not in nodes:
            continue
        cited = set()
        for m in re.finditer(r"borrowed_from:\s*([^\n]+)", text):
            for it in re.findall(r"[NMDCR]-\d+", m.group(1)):
                r2 = eid2round.get(it)
                if r2 is not None and r2 < rnd:
                    cited.add(r2)
        for pat in cite_pats:
            for m in pat.finditer(text):
                r2 = int(m.group(1))
                if r2 < rnd:
                    cited.add(r2)
        for r2 in sorted(cited):
            dst_id = "ROUND:R%d" % r2
            if dst_id in nodes and (src_id, dst_id, "DEPEND") not in seen:
                seen.add((src_id, dst_id, "DEPEND"))
                edges.append({
                    "src": src_id, "dst": dst_id, "relation": "DEPEND",
                    "evidence": {"ledger_entry": eid, "cited_round": "R%d" % r2, "mined_by": "r463-ledger-deps"},
                    "granularity_bridge": "台账引用→轮次依赖：borrowed_from 显式／散文回指标记（验证存在·不伪造）",
                })
                n += 1
    return n


def _r460_consumer_nodes(cm, nodes, script_exists):
    """R460 产生层派生规则·登记 consumer 机制判据节点：为 carrier-manifest 中未获向下指导的母规则
    （META:pattern:*）补建其 consumer 脚本对应判据节点 CRIT:check_<base>，使既有 _r454_pattern_crit_edges
    自动落母→consumer CONTAIN 治理边（topdown_guidance↑·_r455_hypotheses confirmed↑）。

    从实践中来：节点 grounded in carrier-manifest desc（机制真实声明）＋consumer 脚本磁盘实存验证；
    到实践中去：补入格·母规则获得向下指导。验证不伪造三保险＝脚本存在验证＋desc 逐字 basis＋source
    出身声明（carrier-manifest·不冒充 criteria-index）。前向兼容：criteria-index 注册真判据后权威版
    自动胜出（nid 已存在即跳过·本规则变 no-op）。改源不改派生：规则在源·格重派即得。
    """
    n = 0
    for p in (cm.get("patterns") or []):
        pid = str(p.get("id") or "")
        if not pid:
            continue
        msrc = "META:pattern:" + pid
        if msrc not in nodes:
            continue
        script = str((p.get("consumer") or {}).get("script") or "")
        if not script.endswith(".py"):
            continue
        base = script[:-3]
        if not script_exists(script):  # 磁盘实存验证（不伪造：consumer 脚本须真实）
            continue
        nid = "CRIT:check_" + base
        if nid in nodes:
            continue  # criteria-index 权威优先·不覆盖（前向兼容）
        desc = str(p.get("desc") or "")[:200]
        if not desc:
            continue
        nodes[nid] = {
            "id": nid, "level": "MECHANISM", "granularity": "判据",
            "dimension": "CONTAIN", "basis": desc,
            "view_by": "derived:level", "view": "消费",
            "source": "carrier-manifest:" + pid + "·consumer-verified",
        }
        n += 1
    return n


def _is_leaf_candidate(it):
    """R-UNCAT 活动环 leaf 候选判定：role=leaf ∧ 非阻断 ∧ 无 decision_ref 权威源。
    第一性非实例修复（120-R450 §六）：这类 DECISION 项由 active_cognition_loop 设计为
    「报数不判红·留人裁定」（CROSSCUT 横跨跃迁候选／CONSUME 消费候选），非可归位孤岛——
    格遍历计为 candidates（诚实报数），不误判为须接回的缺陷。真裁定（role=key 或有
    decision_ref 权威源）非候选，未解析仍判红（保留判别力·§六.4）。"""
    return (str(it.get("role") or "") == "leaf"
            and not it.get("blocking")
            and not str(it.get("decision_ref") or ""))


def build(root=None):
    """从既有权威派生件构建抽象格；所有节点/边可复算，不手填。"""
    g = _load(GRAPH_REL, {}) or {}
    mm = _load(MAP_REL, {}) or {}
    idx = _load(IDX_REL, {}) or {}
    acl = _load(ACL_REL, {}) or {}
    mra = _load(MRA_REL, {}) or {}

    # R320 递归解析器：决策节点 basis 空时，从其决策号递归到权威源（MRA 轮次 /
    # contradictions.md）补 basis 与 dimension；有界深度，无源则记录未解析，不伪造。
    def resolve_decision(item, depth=0):
        ref = str(item.get("decision_ref") or "")
        nid = str(item.get("id") or "")
        basis = str(item.get("basis") or "")
        dim = ref
        if basis and dim:
            return basis, dim, "acl"
        if depth >= MAX_TRAVERSE_DEPTH:
            return basis, dim, "depth_limit"
        # 从 MRA 轮次递归：ABL-R1-MM-16 → round 1 的 layer_note/replay.verdict
        m = re.match(r"ABL-R(\d+)-(.+)", nid)
        if m and not basis:
            rnd = int(m.group(1))
            for r in (mra.get("rounds") or []):
                if r.get("round") == rnd:
                    parts = [str(r.get("layer_label") or r.get("layer") or ""),
                             str(r.get("layer_note") or ""),
                             "replay=" + str((r.get("replay") or {}).get("verdict") or "")]
                    return " / ".join(p for p in parts if p and p != "None"), str(r.get("layer") or "ORDER"), "mra:round%d" % rnd
        # 从 contradictions.md 递归：CONTRA-X19 → X 条目的消融裁定
        if ref.startswith("X") and not basis:
            try:
                ct = _eng("archive/governance/contradictions.md").read_text(encoding="utf-8")
                m2 = re.search(r"(?m)^## " + re.escape(ref) + r"\b[^\n]*\n(.+?)(?=\n## |\Z)", ct, re.S)
                if m2:
                    line = next((l for l in m2.group(1).splitlines() if "消融裁定" in l), "")
                    if line:
                        return line.strip("- **消融裁定**：")[:200], ref, "contradictions.md#" + ref
            except OSError:
                pass
        return basis, dim, "unresolved"

    nodes = {}

    def node(nid, level, granularity, dimension, basis, source):
        if nid in nodes:
            return
        nodes[nid] = {
            "id": nid, "level": level, "granularity": granularity,
            "dimension": dimension or "UNDECLARED", "basis": str(basis or "")[:200],
            "view_by": "derived:level", "view": {
                "INSTANCE": "执行", "MECHANISM": "消费",
                "FAMILY": "治理", "MOTHER_RULE": "元",
            }.get(level, "未判定"),
            "source": source,
        }

    # 族层：格坐标就是 dimension（复用 MM 命名律，不新造坐标）
    for e in (mm.get("entries") or []):
        fid = e.get("id")
        if not fid:
            continue
        cell = e.get("cell") or []
        node("FAMILY:" + fid, "FAMILY", "族", "/".join(str(x) for x in cell),
             e.get("_law") or e.get("family") or e.get("why"), "mechanism-map")

    # 机制层：判据的 cell[1] 是关系量纲，quantum 是物理量纲
    crit = idx.get("criteria") or {}
    for cid, c in crit.items():
        if not isinstance(c, dict):
            continue
        cell = c.get("cell") or []
        node("CRIT:" + cid, "MECHANISM", "判据",
             str(cell[1]) if len(cell) > 1 else (c.get("quantum") or ""),
             c.get("desc") or c.get("scope"), "criteria-index")

    # 实例层：认知图节点，粒度＝条目
    for n in (g.get("nodes") or []):
        nid = n.get("id")
        if not nid:
            continue
        node("COG:" + nid, "INSTANCE", "认知条目",
             str(n.get("family") or ""), n.get("text"), "cognition-graph")

    # 母规则层候选：主动闭环的 DECISION 项（有 X/D 登记号才是真裁定）。
    # R320：basis 空时递归到权威源补齐，不再让空 basis 节点入格制造伪孤岛。
    traverse = {"visited": 0, "resolved": 0, "candidates": 0, "unresolved": [], "max_depth": MAX_TRAVERSE_DEPTH}
    for it in (acl.get("items") or []):
        if it.get("mode") == "DECISION":
            basis, dim, origin = resolve_decision(it)
            traverse["visited"] += 1
            if origin == "unresolved" or origin == "depth_limit":
                # R-UNCAT：递归解析不了的 leaf 候选计 candidates（报数不判红·留人），
                # 不入 unresolved 免误判；有权威源的真裁定解析不了仍入 unresolved 判红。
                if _is_leaf_candidate(it):
                    traverse["candidates"] += 1
                else:
                    traverse["unresolved"].append(str(it.get("id")))
            else:
                traverse["resolved"] += 1
            node("DEC:" + str(it.get("id")), "MOTHER_RULE", "裁定",
                 dim or "ORDER", basis, "active-loop-decision:" + origin)

    # R452 Gap① 母规则顶层源：顶层死锁根因＝生产器只门控 ACL mode=DECISION
    # （实测 12 项全 EXECUTE、0 DECISION → MOTHER_RULE=0，生长路径在 FAMILY 断）。
    # 第一性修复：母规则不是手填，是已登记元认知，从两个真实权威源派生（非伪造）：
    #   · carrier-manifest 模式（元机制/模式/范式·各带真实 consumer，scripts/ 口径 13/13 可解析）
    #   · essence-contract E1–E5（机制本体·各带真实 criterion·E2=Practice loop 是认知环母规则声明）
    cm = _load(CM_REL, {}) or {}
    for p in (cm.get("patterns") or []):
        pid = p.get("id")
        if not pid:
            continue
        cons = p.get("consumer") or {}
        node("META:pattern:" + str(pid), "MOTHER_RULE", "元机制/模式",
             "META", str(p.get("desc") or "")[:200],
             "carrier-manifest:" + str(cons.get("script") or "unknown"))
    ec = _load(EC_REL, {}) or {}
    for eid, ev in (ec.get("essence") or {}).items():
        if not isinstance(ev, dict):
            continue
        node("META:essence:" + str(eid), "MOTHER_RULE", "本质契约",
             "META", str(ev.get("definition") or ev.get("name") or "")[:200],
             "essence-contract:" + str(ev.get("criterion") or "")[:40])

    # 边：由 cognition_graph 既有边映射，evidence 原样保留（真对账）
    edges = []
    seen = set()
    for e in (g.get("edges") or []):
        src, dst = "COG:" + str(e.get("src") or ""), "COG:" + str(e.get("dst") or "")
        if src not in nodes or dst not in nodes:
            continue
        rel, why = GRAPH_TO_REL.get(e.get("type") or "", ("", "未映射边类型"))
        key = (src, dst, rel)
        if not rel or key in seen:
            continue
        seen.add(key)
        edges.append({
            "src": src, "dst": dst, "relation": rel,
            "evidence": (e.get("evidence") or why),
            "granularity_bridge": "same:认知条目",
        })

    # 跨层边：族 → 其格坐标承载的判据（CONTAIN 射程量纲）
    for cid, c in crit.items():
        if not isinstance(c, dict):
            continue
        cell = c.get("cell") or []
        if len(cell) < 2:
            continue
        for e in (mm.get("entries") or []):
            if list(e.get("cell") or []) != list(cell):
                continue
            src, dst = "FAMILY:" + str(e.get("id")), "CRIT:" + str(cid)
            if src in nodes and dst in nodes and (src, dst, "CONTAIN") not in seen:
                seen.add((src, dst, "CONTAIN"))
                edges.append({
                    "src": src, "dst": dst, "relation": "CONTAIN",
                    "evidence": {"cell": list(cell)},
                    "granularity_bridge": "族层判据承载机制层判据：cell 相等即映射规则",
                })

    # FEEDBACK 回边：执行收据回流到产生它的决策（真 LOOP 的根量纲）
    receipts = (_load("archive/.execution-receipts.json", {}) or {}).get("receipts") or acl.get("receipts") or []
    # R343 第一性修（LOOP=0 根因）：原实现只在存在 DEC: 节点时才落 FEEDBACK 边——而 ACL 只有
    # EXECUTE 项（无 DECISION 项）→ DEC 节点 0 个 → 所有回边被 `if not decs: continue` 丢掉 →
    # 抽象格 metrics.n_loop=0、hunger.missing_relations=['FEEDBACK']（飞轮没有环、转不起来）。
    # 修法＝回边的「产生层目标」必须是**执行项本身**（EXEC:<id> 一等节点），不再依赖恰好有 DEC 节点：
    #   · 该执行项若没有 EXEC 节点 → 建节点（MECHANISM 层「执行项」），证明它是产生层对象；
    #   · 回边即 收据 → 执行项（执行了就有回边，LOOP 才成立）。
    for it in (acl.get("items") or []):
        if it.get("mode") != "EXECUTE" or not it.get("executed"):
            continue
        # R358 第一性：节点 id 的前缀是它的类型声明。执行收据不是判据（不在
        # criteria-index），旧的 "CRIT:receipt" 让 CRIT 节点数 153≠152 登记判据。
        # 用独立命名空间 RECEIPT:execution；FEEDBACK 语义不变、只让身份名实相符。
        src = "RECEIPT:execution"
        _exid = "EXEC:" + str(it.get("id"))
        if _exid not in nodes:
            node(_exid, "MECHANISM", "执行项", "EXECUTE",
                 str(it.get("trigger") or it.get("action") or "")[:80],
                 "active-cognition-loop:" + str(it.get("action") or ""))
        dst = _exid
        if src not in nodes:
            node(src, "MECHANISM", "执行收据", "FEEDBACK",
                 "执行收据回流：%d 条" % len(receipts), "execution-receipts")
        edges.append({
            "src": src, "dst": dst, "relation": "FEEDBACK",
            "evidence": {"receipts": len(receipts), "executed": it.get("id")},
            "granularity_bridge": "执行收据→执行项：同源（active_cognition_loop items）回流",
        })

    # R320 遍历补齐①：格坐标作一等抽象节点（X23 可归位支）。
    # 判据的 cell=(对象,关系) 是权威格坐标；即使 19 族无承载族，坐标本身
    # 也应作为 CONTAIN 边把判据接入格，而不是让判据当孤儿挂起。
    for cid, c in crit.items():
        if not isinstance(c, dict):
            continue
        cell = tuple(c.get("cell") or [])
        if not cell:
            continue
        cn = "CELL:" + "/".join(str(x) for x in cell)
        node(cn, "FAMILY", "格坐标", "/".join(str(x) for x in cell),
             "格坐标一等节点：判据 %s 的权威坐标" % cid, "criteria-index#cell")
        src = "CRIT:" + cid
        if src in nodes and (cn, src, "CONTAIN") not in seen:
            seen.add((cn, src, "CONTAIN"))
            edges.append({
                "src": cn, "dst": src, "relation": "CONTAIN",
                "evidence": {"cell": list(cell), "criterion": cid},
                "granularity_bridge": "格坐标(FAMILY)→判据(MECHANISM)：cell 字段映射",
            })

    # R320 遍历补齐②：ablation 决策按 MRA 轮次 feedforward 串为 ORDER 承重链。
    # 每条边来自 rounds[i].feedforward/produced 的真实字段，不编造裁定。
    rounds = sorted((mra.get("rounds") or []), key=lambda r: r.get("round", 0))
    dec_by_round = {}
    for it in (acl.get("items") or []):
        if it.get("mode") != "DECISION":
            continue
        mm0 = re.match(r"ABL-R(\d+)-", str(it.get("id") or ""))
        if mm0:
            dec_by_round.setdefault(int(mm0.group(1)), []).append("DEC:" + str(it.get("id")))
    prev_decs = []
    for r in rounds:
        rn = r.get("round")
        cur = dec_by_round.get(rn, [])
        ff = r.get("feedforward") or {}
        for a in prev_decs:
            for b in cur:
                if a in nodes and b in nodes and (a, b, "ORDER") not in seen:
                    seen.add((a, b, "ORDER"))
                    edges.append({
                        "src": a, "dst": b, "relation": "ORDER",
                        "evidence": {"from_round": rn - 1, "to_round": rn,
                                     "feedforward": str(ff.get("note") or ff.get("next_layer") or "")[:120]},
                        "granularity_bridge": "同粒度：MRA 裁定链前后轮次",
                    })
        if cur:
            prev_decs = cur

    # R319 补充：合并量纲处置候选（ORDER/DEPEND/RECONCILE）。
    # 处置器只产"带 evidence 的边候选"，本模块仍是 AL 状态的唯一写入器。
    reflow = _load("archive/.dimension-reflow.json", {}) or {}
    reflow_edges = reflow.get("edges") or []
    for n in (reflow.get("nodes") or []):
        node(str(n.get("id")), n.get("level") or "INSTANCE",
             n.get("granularity") or "被消费载体", n.get("dimension") or "",
             n.get("basis") or n.get("source"), "dimension-reflow")
    for e in reflow_edges:
        if e.get("relation") in RELATIONS and e.get("evidence"):
            edges.append({
                "src": e.get("src"), "dst": e.get("dst"),
                "relation": e.get("relation"), "evidence": e.get("evidence"),
                "granularity_bridge": e.get("granularity_bridge") or "",
            })

    # R452 Gap② 上升边：自底向上抽象须有真实证据。essence criterion 指向判据，
    # 构建时验证目标节点存在才落 CONTAIN 边（母规则对象集覆盖判据）——无目标不落（不伪造）。
    # 切分口径含全角括号（E4 check_neg_forms 后紧跟全角括注，不切则假阴性）。
    # FAMILY→MOTHER_RULE「治理」射程映射无机器可读源 → 登记 hunger.ascent_gap，不伪造边。
    ec_a = _load(EC_REL, {}) or {}
    for eid, ev in (ec_a.get("essence") or {}).items():
        if not isinstance(ev, dict):
            continue
        msrc = "META:essence:" + str(eid)
        if msrc not in nodes:
            continue
        for tok in re.split(r"[/\s、,，（）]+", str(ev.get("criterion") or "")):
            tok = tok.strip()
            if not tok:
                continue
            cand = "CRIT:" + tok
            if cand in nodes and (msrc, cand, "CONTAIN") not in seen:
                seen.add((msrc, cand, "CONTAIN"))
                edges.append({
                    "src": msrc, "dst": cand, "relation": "CONTAIN",
                    "evidence": {"essence": eid, "criterion_token": tok},
                    "granularity_bridge": "母规则（元）→判据（机制）：criterion 字段映射",
                })
            # R460: .py token → check_<stem> 归一候选（essence criterion 指向脚本判据·与 _r454 同一映射约定·
            # 目标节点实存守卫·不伪造）。E1–E4 用裸 check_* token 已命中，不受影响；E5 之 self_awareness.py 由此归一。
            if tok.endswith(".py"):
                cand2 = "CRIT:check_" + tok[:-3]
                if cand2 in nodes and (msrc, cand2, "CONTAIN") not in seen:
                    seen.add((msrc, cand2, "CONTAIN"))
                    edges.append({
                        "src": msrc, "dst": cand2, "relation": "CONTAIN",
                        "evidence": {"essence": eid, "criterion_token": tok, "normalized": True},
                        "granularity_bridge": "母规则（元）→判据（机制）：criterion 字段映射",
                    })

    # R454 贯通加速：三真实源边（构建时验证·不伪造）。复用 R452 权威源派生模式。
    _r458_reference_carriers(nodes, seen, edges)
    _r458_ledger_round_nodes(idx, nodes)
    # R460 产生层派生：consumer 机制判据节点补建（grounded carrier-manifest·脚本实存验证·不伪造）。
    _r460_consumer_nodes(cm, nodes, lambda s: _eng("scripts/" + s).exists())
    _r454_pattern_crit_edges(cm, nodes, seen, edges)
    _r454_family_cell_edges(mm, nodes, seen, edges)
    _r454_round_order_edges(nodes, seen, edges)
    _r455_provenance_edges(idx, nodes, seen, edges)
    # R463 推荐2·台账引用挖掘：ROUND→ROUND DEPEND 依赖边（borrowed_from 显式＋散文回指·验证不伪造）。
    _r463_ledger_dependency_edges(nodes, seen, edges)
    # 拓扑主次量纲：度数、割点、介数（不把 support 计数当主次）
    adj = defaultdict(set)
    for e in edges:
        adj[e["src"]].add(e["dst"])
        adj[e["dst"]].add(e["src"])

    def bcc_cut(vertex_set):
        """Tarjan 割点：删除后连通分量增加的节点＝结构承重节点。"""
        disc, low, cut, timer = {}, {}, set(), [0]

        def dfs(u, parent):
            disc[u] = low[u] = timer[0]
            timer[0] += 1
            children = 0
            for v in vertex_set.get(u, ()):
                if v not in disc:
                    children += 1
                    dfs(v, u)
                    low[u] = min(low[u], low[v])
                    if parent is not None and low[v] >= disc[u]:
                        cut.add(u)
                elif v != parent:
                    low[u] = min(low[u], disc[v])
            if parent is None and children > 1:
                cut.add(u)

        for u in list(vertex_set):
            if u not in disc:
                dfs(u, None)
        return cut

    cut = bcc_cut(adj)
    betw = defaultdict(int)
    for s in list(adj)[:60]:  # 有界采样，避免大图 O(n^3)
        q = deque([s])
        prev = defaultdict(list)
        seen_b = {s}
        dist = {s: 0}
        while q:
            u = q.popleft()
            for v in adj[u]:
                if v not in seen_b:
                    seen_b.add(v)
                    dist[v] = dist[u] + 1
                    q.append(v)
                if dist.get(v) == dist.get(u, 0) + 1:
                    prev[v].append(u)
        for t in seen_b:
            if t == s:
                continue
            stack, path = [(t, list(prev[t]))], []
            while stack:
                x, ps = stack.pop()
                path.append(x)
                for p in ps:
                    stack.append((p, list(prev[p])))
            for x in set(path):
                if x != s:
                    betw[x] += 1

    # key 判定：拓扑承重 + 支撑数 + basis 三者合取
    for nid, n in nodes.items():
        refs = len(adj.get(nid) or ())
        n["support"] = refs
        topo = bool(nid in cut or betw.get(nid, 0) >= 2)
        n["topology_basis"] = {
            "cut_vertex": nid in cut,
            "betweenness_sample": betw.get(nid, 0),
            "degree": refs,
        }
        complete = all(n.get(k) not in ("", "UNDECLARED", None)
                       for k in ("view", "level", "granularity", "dimension"))
        n["role"] = "key" if (topo and refs >= MIN_SUPPORT and n["basis"]
                              and complete) else "leaf"

    # SOP / LOOP 归纳：前向路径＝SOP；含 FEEDBACK 回边才算 LOOP
    comps, unseen = [], set(nodes)
    while unseen:
        start = sorted(unseen)[0]
        stack, comp = [start], set()
        while stack:
            u = stack.pop()
            if u in comp:
                continue
            comp.add(u)
            unseen.discard(u)
            stack.extend(adj[u] - comp)
        comps.append(comp)
    templates = []
    for comp in comps:
        rels = sorted({e["relation"] for e in edges if e["src"] in comp})
        fwd = [r for r in rels if r != "FEEDBACK"]
        has_back = "FEEDBACK" in rels
        templates.append({
            "nodes": len(comp),
            "forward_relations": fwd,
            "has_feedback": has_back,
            "kind": "LOOP" if has_back else "SOP",
        })

    inst = sum(1 for n in nodes.values() if n["level"] == "INSTANCE")
    abstract = sum(1 for n in nodes.values() if n["level"] in ("FAMILY", "MOTHER_RULE"))
    used_rels = {e["relation"] for e in edges}
    missing_rels = sorted(set(RELATIONS) - used_rels)
    # R320 遍历递归补齐（X23）：孤岛分两支——
    #   可归位支：判据已有格坐标、决策有权威源、FEEDBACK 端点，三者都必须接回，
    #             残留即判红（不是"报数即闭环"）；
    #   真空缺支：格坐标在 19 族全集里确无承载，只报数，不造族凑边（硬边界保留）。
    # FEEDBACK 端点 R319 被误判为孤岛（穿线时排除了 FEEDBACK），本轮计为已关联。
    used_cells = {tuple(e.get("cell") or []) for e in (mm.get("entries") or [])}
    related = set()
    for e in edges:
        # 所有关系量纲都算关联，含 FEEDBACK 回边（回边是 LOOP 的承重量纲，不是孤儿）
        related.add(e["src"])
        related.add(e["dst"])
    # R452 Gap④：顶层 MOTHER_RULE 悬空由 ascent_coverage 精专测量（治理射程映射
    # 尚不存在，属登记缺口），不计入通用孤儿指标——避免「格空缺」判据术语误标顶层。
    isolated_ids = [nid for nid in nodes if nid not in related
                    and nodes[nid]["level"] != "MOTHER_RULE"]
    # 可归位判据：有格坐标（cell 非空），无论该坐标当前是否有族承载——
    # 格坐标本身是一等抽象节点，缺族不等于缺边，应作为 CELL 节点接入而非当孤岛挂起。
    actionable_iso = [nid for nid in isolated_ids
                      if nid.startswith("CRIT:")
                      and tuple(crit.get(nid[5:], {}).get("cell") or [])]
    # R452 Gap③④ 纵轴测量：认知环（前向链＝认知→抽象 COG 真实边，
    # 回向链＝抽象→实践 reverse_actions 真实记录）＋顶层存活＋上升覆盖。
    ra_real = [ra for ra in (reflow.get("reverse_actions") or [])
               if ra.get("exists") and ra.get("anchor_ok")]
    exec_fb = sum(1 for e in edges if e.get("relation") == "FEEDBACK"
                  and str(e.get("src", "")).startswith("RECEIPT:"))
    cog_linked = sum(1 for e in edges
                     if str(e.get("src", "")).startswith("COG:")
                     or str(e.get("dst", "")).startswith("COG:"))
    mother_ids = [nid for nid, n in nodes.items() if n["level"] == "MOTHER_RULE"]
    mother_set = set(mother_ids)
    linked_mothers = set()
    for e in edges:
        for endp in (str(e.get("src", "")), str(e.get("dst", ""))):
            if endp in mother_set:
                linked_mothers.add(endp)
    ascent_cov = (round(len(linked_mothers) / len(mother_ids), 3)
                  if mother_ids else None)
    # R453 横纵轴贯通（非实例·产生层从真实边计算）：纵向＝顶达率（非顶层节点经无向
    # 路径上达 MOTHER_RULE 顶的比例·抽象 lineage 可追溯性）；横向＝lateral 率（有同层边
    # src.level==dst.level 的节点比例）；贯通＝纵横皆满足。缺口诚实报·不伪造。
    _pen_adj = {}
    for e in edges:
        _pen_adj.setdefault(e["src"], set()).add(e["dst"])
        _pen_adj.setdefault(e["dst"], set()).add(e["src"])
    _reach = set(mother_ids)
    _pq = deque(mother_ids)
    while _pq:
        _c = _pq.popleft()
        for _n in _pen_adj.get(_c, ()):
            if _n not in _reach:
                _reach.add(_n)
                _pq.append(_n)
    _non_apex = [nid for nid in nodes if nodes[nid]["level"] != "MOTHER_RULE"]
    vertical_penetration = (round(len(_reach & set(_non_apex)) / len(_non_apex), 3)
                            if _non_apex else None)
    _lvl = {nid: n["level"] for nid, n in nodes.items()}
    _h_nodes = set()
    for e in edges:
        if _lvl.get(e["src"]) and _lvl.get(e["src"]) == _lvl.get(e["dst"]):
            _h_nodes.add(e["src"])
            _h_nodes.add(e["dst"])
    horizontal_penetration = round(len(_h_nodes) / len(nodes), 3) if nodes else None
    penetration = round(len(_reach & _h_nodes) / len(nodes), 3) if nodes else None
    _g_cov, _g_depth = _r455_guidance(nodes, edges)
    _hyp = _r455_hypotheses(cm, mm, idx, nodes, edges)
    hunger = {
        "concrete_per_abstract": round(inst / max(1, abstract), 2),
        "abstract_starvation": inst > 3 * max(1, abstract),
        "untyped_edges": sum(1 for e in edges if not e.get("relation")),
        "missing_relations": missing_rels,
        "isolated_components": len(isolated_ids),
        "actionable_isolated": actionable_iso,
        "cell_gap_isolated": len(isolated_ids) - len(actionable_iso),
        "key_without_topology": [n["id"] for n in nodes.values()
                                 if n["role"] == "key" and not any(n["topology_basis"].values())],
        "traverse": traverse,
        # R452 Gap④ 纵轴三态读数（堵「0E/0W 全绿掩盖路径不完整」盲点）：
        "mother_rule_count": len(mother_ids),
        "apex_survival": bool(mother_ids),
        "ascent_coverage": ascent_cov,
        "guidance_coverage": _g_cov,
        "guidance_depth": _g_depth,
        "hypotheses": _hyp,
        "cognitive_feedback": {
            "cog_linked_edges": cog_linked,
            "reverse_actions": len(ra_real),
            "execution_feedback": exec_fb,
            "essence_loop_declaration": "META:essence:E2",
            "note": "认知环＝前向链（认知→抽象，COG 真实边）＋回向链（抽象→实践，reverse_actions 真实记录；端点为实践文件，计证据不造边）；E2 为母规则声明",
        },
        "ascent_gap": "FAMILY→MOTHER_RULE 射程映射无机器可读源；law-semantic-map 有 13 条 R-RULE→MM 亲缘链接（亲缘≠射程，不据此造边）；上升覆盖被测量、缺口诚实登记（不伪造）",
        # R453 横纵轴贯通读数（纵向顶达／横向 lateral／贯通＝皆满足）：
        "vertical_penetration": vertical_penetration,
        "horizontal_penetration": horizontal_penetration,
        "penetration": penetration,
        "penetration_note": "纵向＝非顶层节点经无向路径上达 MOTHER_RULE 顶的比例（抽象 lineage 可追溯）；横向＝有同层边节点的比例（lateral 连接）；贯通＝纵横皆满足。产生层从真实边计算·缺口诚实报；格搜索原语见 lattice_search.py",
    }

    return {
        "schema": 1, "role": "derived",
        "why": "抽象格：SOP/LOOP 的关系量纲×粒度×层次×主次提炼（R319）",
        "protocol": {
            "dimensions": ["LEVEL", "GRANULARITY", "DIMENSION", "ROLE"],
            "levels": list(LEVELS),
            "relations": RELATIONS,
            "graph_to_relation": GRAPH_TO_REL,
            "key_rule": "拓扑承重(cut/betweenness) × support>=3 × basis 非空 × 四元组完整",
            "loop_rule": "含 FEEDBACK 回边才是 LOOP；纯前向边只归纳为 SOP",
            "borrowed_loops": _borrowed(),
            "boundary": "不重造 cognition_graph / mechanism-map；只补抽象量纲接口",
            "reflow_sop": "D1 detect→D2 locate→D3 construct→D4 verify→D5 reflow→D6 reverse（见 references/64）",
            "reflow_meta_sop": "M1 反例定位→M2 接口升级→M3 重放收束→M4 认知回流",
            "reflow_state": "archive/.dimension-reflow.json",
            "traverse_rule": "R320：格坐标/决策/回边端点皆一等节点；决策 basis 递归到 MRA/contradictions，有界深度 %d；可归位孤岛残留判红，真空缺与 leaf 候选（报数不判红·留人）只报数" % MAX_TRAVERSE_DEPTH,
            "traverse": traverse,
        },
        "nodes": list(nodes.values()),
        "edges": edges,
        "templates": templates,
        "hunger": hunger,
        "metrics": {
            "n_nodes": len(nodes), "n_edges": len(edges),
            "n_key": sum(1 for n in nodes.values() if n["role"] == "key"),
            "n_sop": sum(1 for t in templates if t["kind"] == "SOP"),
            "n_loop": sum(1 for t in templates if t["kind"] == "LOOP"),
        },
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    nodes = plan.get("nodes") or []
    edges = plan.get("edges") or []
    proto = plan.get("protocol") or {}
    if not nodes:
        errors.append("抽象格无节点（空规则不算机制）")
        return errors, warnings
    borrowed = proto.get("borrowed_loops") or []
    if len(borrowed) < MIN_BORROWED:
        errors.append("抽象格缺既有 loop/SOP 复用清单（%d<%d，防重造守卫）"
                      % (len(borrowed), MIN_BORROWED))
    # R355：合成正例（selftest base()）在无 state 的分发包里也须自足——plan 可自带
    # `_reflow` 态；缺该字段时才读磁盘存档（对真实实例仍判「未走处置 SOP」）。
    reflow = plan.get("_reflow") if isinstance(plan, dict) else None
    reflow = reflow if reflow is not None else (_load("archive/.dimension-reflow.json", {}) or {})
    if not reflow:
        errors.append("量纲缺口未走处置 SOP：缺 archive/.dimension-reflow.json（WARN 挂起不算处置）")
    else:
        rp = reflow.get("protocol") or {}
        if len(rp.get("sop") or []) < 6 or len(rp.get("meta_sop") or []) < 4:
            errors.append("量纲处置缺 SOP 六步或元 SOP 四步（无处置/改 SOP 的 SOP）")
        if not (reflow.get("verify") or {}).get("ok"):
            errors.append("量纲处置候选正例自验未过")
        for k in ("ORDER", "DEPEND", "RECONCILE"):
            s = (reflow.get("sources") or {}).get(k) or {}
            if not s.get("edges"):
                errors.append("量纲 %s 未从权威源派生出边（不得以缺口 WARN 冒充闭环）" % k)
    for b in borrowed:
        rel = str(b.get("path") or "")
        if not rel or not _eng(rel).exists():
            errors.append("抽象格复用清单路径不存在：%s" % rel)
        if not b.get("role") or not b.get("gap_filled"):
            errors.append("抽象格复用清单 %s 缺 role/gap_filled" % rel)

    ids = {n.get("id") for n in nodes}
    for n in nodes:
        if n.get("level") not in LEVELS:
            errors.append("抽象节点 %s 层次非法：%s" % (n.get("id"), n.get("level")))
        if n.get("role") == "key":
            for k in ("view", "level", "granularity", "dimension"):
                if n.get(k) in ("", "UNDECLARED", None):
                    errors.append("key 节点 %s 缺四元组 %s（匿名提纲节点）" % (n.get("id"), k))
            if not n.get("basis"):
                errors.append("key 节点 %s 缺 basis" % n.get("id"))
            tb = n.get("topology_basis") or {}
            if not (tb.get("cut_vertex") or tb.get("betweenness_sample", 0) >= 2):
                errors.append("key 节点 %s 无拓扑承重依据（基数冒充主次量纲）" % n.get("id"))
            if n.get("support", 0) < MIN_SUPPORT:
                errors.append("key 节点 %s support=%d<%d" % (n.get("id"), n.get("support", 0), MIN_SUPPORT))

    rels = set(RELATIONS)
    for e in edges:
        if e.get("relation") not in rels:
            errors.append("抽象边 %s→%s 关系量纲非法：%s"
                          % (e.get("src"), e.get("dst"), e.get("relation")))
        if not e.get("evidence"):
            errors.append("抽象边 %s→%s 无 evidence（不可复算）" % (e.get("src"), e.get("dst")))
        if e.get("src") not in ids or e.get("dst") not in ids:
            errors.append("抽象边端点不在节点集：%s→%s" % (e.get("src"), e.get("dst")))
        src_level = next((n.get("level") for n in nodes if n.get("id") == e.get("src")), None)
        dst_level = next((n.get("level") for n in nodes if n.get("id") == e.get("dst")), None)
        if src_level and dst_level and src_level != dst_level and not e.get("granularity_bridge"):
            errors.append("跨粒度边 %s→%s 无 bridge 声明" % (e.get("src"), e.get("dst")))

    for t in (plan.get("templates") or []):
        if t.get("kind") == "LOOP" and not t.get("has_feedback"):
            errors.append("伪 LOOP：声明为回环但无 FEEDBACK 边")
    h = plan.get("hunger") or {}
    if h.get("key_without_topology"):
        errors.append("抽象饥饿：key 节点无拓扑依据 %s" % h["key_without_topology"][:3])
    if h.get("abstract_starvation"):
        warnings.append("抽象饥饿：具象/抽象比 %s（>3 触发主动提炼）" % h.get("concrete_per_abstract"))
    missing = h.get("missing_relations") or []
    if len(missing) >= 2:
        warnings.append("量纲缺口：关系量纲 %s 在现有语料无可复算来源（不伪造边，登记为主动提炼触发）"
                        % "/".join(missing))
    if h.get("actionable_isolated"):
        errors.append("可归位孤岛未归位（格坐标一等节点/决策递归/回边端点未接）：%s"
                      % h["actionable_isolated"][:3])
    tv = h.get("traverse") or {}
    if tv.get("unresolved"):
        errors.append("递归补齐未解析的决策节点（basis 空且无权威源）：%s"
                      % tv["unresolved"][:3])
    if (tv.get("resolved", 0) + len(tv.get("unresolved") or [])
            + tv.get("candidates", 0) != tv.get("visited", 0)):
        errors.append("遍历对账不平：resolved+unresolved+candidates≠visited")
    if h.get("isolated_components", 0) > 10:
        warnings.append("抽象饥饿：孤岛 %d 个，其中格空缺 %d 个（观测，不造族凑边；可归位未归位已判红）"
                        % (h["isolated_components"], h.get("cell_gap_isolated", 0)))
    # R452 Gap④ 纵轴三态（承 R449 测量失败≠声明违规）：真实损坏＝ERROR／真实缺席＝WARN 饥饿／不可判＝跳过。
    # 全用 .get 守卫——hunger 缺纵轴读数（合成正例/分发包）时整体跳过，不误报。
    if h.get("mother_rule_count") == 0:
        warnings.append("纵轴饥饿：MOTHER_RULE 顶层 0 节点（生长路径在 FAMILY 断；查母规则源接入 carrier-manifest/essence）")
    _gc = h.get("guidance_coverage")
    if h.get("mother_rule_count", 0) > 0 and _gc is not None and _gc < 0.5:
        warnings.append("自顶向下指导缺口：母规则联动但指导覆盖 <0.5（联动≠指导·测得好须母规则真正向下指导）")
    _ac = h.get("ascent_coverage")
    if h.get("mother_rule_count", 0) > 0 and _ac == 0:
        warnings.append("纵轴饥饿：上升覆盖 0（顶层节点全悬空；登记治理映射缺口，勿伪造边）")
    _cf = h.get("cognitive_feedback") or {}
    if _cf and _cf.get("reverse_actions", 0) == 0 and _cf.get("execution_feedback", 0) == 0:
        warnings.append("纵轴饥饿：认知/执行级 FEEDBACK 回边皆 0（LOOP 无环）")
    # R453 横纵轴贯通三态（承 R452 测量失败≠声明违规）：真实缺口才报，读数缺（合成正例/分发包）跳过不误报。
    _vp = h.get("vertical_penetration")
    if h.get("mother_rule_count", 0) > 0 and _vp is not None and _vp < 0.5:
        warnings.append("横纵轴贯通不足：纵向顶达率 %s（<0.5；多节点上不达顶层；查上升边与 FAMILY→MOTHER_RULE 映射缺口）" % _vp)
    _hp = h.get("horizontal_penetration")
    if _hp is not None and _hp < 0.3:
        warnings.append("横轴贯通不足：lateral 连接率 %s（<0.3；多节点缺同层邻居，横轴未贯通）" % _hp)
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    def base():
        return {
            # R355：合成正例自足态（无 state 的分发包里 selftest 不依赖磁盘 dimension-reflow）
            "_reflow": {"protocol": {"sop": [{"step": "S%d" % k} for k in range(1, 7)],
                                     "meta_sop": [{"step": "M%d" % k} for k in range(1, 5)]},
                        "verify": {"ok": True},
                        "sources": {k: {"edges": [{"relation": k, "evidence": True}]}
                                    for k in ("ORDER", "DEPEND", "RECONCILE")}},
            "protocol": {"borrowed_loops": [
                {"path": "scripts/cognition_graph.py", "role": "图", "gap_filled": "量纲"},
                {"path": "references/36-容量轮转SOP.md", "role": "SOP", "gap_filled": "bridge"},
                {"path": "references/52-方法论loop与写作逻辑链.md", "role": "loop", "gap_filled": "回边"},
            ]},
            "nodes": [{
                "id": "N1", "level": "MOTHER_RULE", "granularity": "裁定",
                "dimension": "RECONCILE", "view": "元", "basis": "X19 真对账",
                "role": "key", "support": 3,
                "topology_basis": {"cut_vertex": True, "betweenness_sample": 4},
            }],
            "edges": [{"src": "N1", "dst": "N1", "relation": "FEEDBACK",
                       "evidence": "收据", "granularity_bridge": "same"}],
            "templates": [{"kind": "LOOP", "has_feedback": True, "forward_relations": ["ORDER"]}],
            "hunger": {},
        }

    e, _ = validate(base())
    rep(not e, "正例通过（四元组+拓扑+回边+复用清单齐全）")
    b = base(); b["nodes"][0]["dimension"] = "UNDECLARED"
    e, _ = validate(b)
    rep(any("四元组" in x for x in e), "注入 key 无量纲被抓出")
    b = base(); b["nodes"][0]["topology_basis"] = {"cut_vertex": False, "betweenness_sample": 0}
    e, _ = validate(b)
    rep(any("拓扑承重" in x for x in e), "注入基数冒充主次被抓出")
    b = base(); b["edges"][0]["relation"] = "WHATEVER"
    e, _ = validate(b)
    rep(any("关系量纲非法" in x for x in e), "注入非法关系量纲被抓出")
    b = base()
    b["nodes"].append({"id": "N2", "level": "INSTANCE", "granularity": "认知条目",
                       "dimension": "INSTANCE", "view": "执行", "basis": "样本",
                       "role": "leaf", "support": 1, "topology_basis": {}})
    b["edges"][0]["dst"] = "N2"
    b["edges"][0]["granularity_bridge"] = ""
    e, _ = validate(b)
    rep(any("bridge" in x for x in e), "注入跨粒度无 bridge 被抓出")
    b = base(); b["templates"][0]["has_feedback"] = False
    e, _ = validate(b)
    rep(any("伪 LOOP" in x for x in e), "注入伪 LOOP 被抓出")
    b = base(); b["protocol"]["borrowed_loops"] = []
    e, _ = validate(b)
    rep(any("防重造守卫" in x for x in e), "注入不查既有 loop/SOP 被抓出")
    b = base(); b["edges"][0]["evidence"] = ""
    e, _ = validate(b)
    rep(any("evidence" in x for x in e), "注入无边证据被抓出")
    b = base(); b["hunger"] = {"missing_relations": ["ORDER", "DEPEND", "RECONCILE"]}
    _, w = validate(b)
    rep(any("量纲缺口" in x for x in w), "注入量纲缺口被抓出（不伪造边）")
    b = base(); b["hunger"] = {"actionable_isolated": ["CRIT:has_cell_no_edge"]}
    e, _ = validate(b)
    rep(any("可归位孤岛" in x for x in e), "注入可归位孤岛未接被抓出")
    b = base(); b["hunger"] = {"traverse": {"visited": 3, "resolved": 2, "unresolved": ["D1"], "max_depth": 5}}
    e, _ = validate(b)
    rep(any("未解析" in x for x in e), "注入递归未解析节点被抓出")
    b = base(); b["hunger"] = {"traverse": {"visited": 3, "resolved": 1, "unresolved": [], "max_depth": 5}}
    e, _ = validate(b)
    rep(any("遍历对账不平" in x for x in e), "注入遍历对账不平被抓出")
    # R-UNCAT 第一性非实例修复判别案：leaf 候选（报数不判红）vs 真裁定（未解析判红），§六.4 判别力锚定。
    rep(_is_leaf_candidate({"role": "leaf", "blocking": False, "decision_ref": ""}) is True,
        "leaf候选判定：CROSSCUT/CONSUME型（leaf·非阻断·无ref）→候选（报数不判红）")
    rep(_is_leaf_candidate({"role": "key", "blocking": True, "decision_ref": "X19"}) is False,
        "真裁定判定：key＋权威源ref→非候选（未解析仍判红）")
    rep(_is_leaf_candidate({"role": "leaf", "blocking": True, "decision_ref": ""}) is False,
        "leaf但阻断→非候选（阻断裁定须接回）")
    b = base(); b["hunger"] = {"traverse": {"visited": 5, "resolved": 3, "candidates": 2, "unresolved": [], "max_depth": 5}}
    e, _ = validate(b)
    rep(not any("未解析" in x or "遍历对账不平" in x for x in e),
        "leaf候选计入（resolved3+candidates2=visited5）：不误判红·对账平")
    b = base(); b["hunger"] = {"traverse": {"visited": 5, "resolved": 3, "candidates": 1, "unresolved": [], "max_depth": 5}}
    e, _ = validate(b)
    rep(any("遍历对账不平" in x for x in e), "candidates未计入对账（3+1≠5）被抓出")
    # R451 生长即重建机制化判别案：判定/审计记录/审计落盘（不触真实工件）
    needs, trig = _rebuild_decision(None, "h1")
    rep(needs and trig == "missing", "重建判定：格缺失→须重建（missing）")
    needs, trig = _rebuild_decision({"src_hash": "old"}, "new")
    rep(needs and trig == "stale", "重建判定：src_hash 不等→须重建（stale）")
    needs, trig = _rebuild_decision({"src_hash": "same"}, "same")
    rep(not needs and trig is None, "重建判定：新鲜→跳过（免改写防 churn）")
    rec = _rebuild_audit_rec({"src_hash": "old", "metrics": {"n_nodes": 876, "n_edges": 1988}},
                             {"src_hash": "new", "metrics": {"n_nodes": 882, "n_edges": 1999}}, "stale")
    rep(rec.get("trigger") == "stale" and rec.get("d_nodes") == 6 and rec.get("d_edges") == 11
        and rec.get("old_src_hash") == "old" and rec.get("new_src_hash") == "new",
        "审计记录：新旧 hash 与节点/边增量齐（生长信号不被吞）")
    with tempfile.TemporaryDirectory() as td:
        _append_rebuild_audit(Path(td) / "audit.jsonl", rec)
        _append_rebuild_audit(Path(td) / "audit.jsonl", rec)
        lines_t = (Path(td) / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    rep(len(lines_t) == 2 and all(json.loads(x).get("trigger") == "stale" for x in lines_t),
        "审计落盘：append-only JSONL 逐行可解析")
    # R452 纵轴三态判别案：母规则顶层存活/上升覆盖/认知反馈（合成 hunger，不触真实工件、不依赖磁盘）。
    b = base(); b["hunger"] = {"mother_rule_count": 0}
    _, w = validate(b)
    rep(any("纵轴饥饿" in x and "顶层 0" in x for x in w), "注入顶层 0 节点被抓出（纵轴饥饿 WARN）")
    b = base(); b["hunger"] = {"mother_rule_count": 5, "ascent_coverage": 0}
    _, w = validate(b)
    rep(any("上升覆盖 0" in x for x in w), "注入顶层全悬空被抓出（上升覆盖 0 WARN）")
    b = base(); b["hunger"] = {"cognitive_feedback": {"reverse_actions": 0, "execution_feedback": 0}}
    _, w = validate(b)
    rep(any("LOOP 无环" in x for x in w), "注入 FEEDBACK 回边皆 0 被抓出（LOOP 无环 WARN）")
    b = base(); b["hunger"] = {"mother_rule_count": 18, "ascent_coverage": 0.22,
                               "cognitive_feedback": {"reverse_actions": 3, "execution_feedback": 12}}
    e, w = validate(b)
    rep(not e and not any("纵轴饥饿" in x for x in w), "真实纵轴读数（顶层有/覆盖>0/反馈有）不误报")
    # R454 贯通加速三边派生判别案（合成·不触真实工件）。
    seen_t, edges_t = set(), []
    nodes_t = {"META:pattern:p1": {}, "META:pattern:p2": {}, "CRIT:check_foo": {}, "CRIT:check_bar": {}}
    cm_t = {"patterns": [{"id": "p1", "consumer": {"script": "foo.py"}},
                         {"id": "p2", "consumer": {"script": "bar.py"}}]}
    _r454_pattern_crit_edges(cm_t, nodes_t, seen_t, edges_t)
    rep(len(edges_t) == 2 and {e["dst"] for e in edges_t} == {"CRIT:check_foo", "CRIT:check_bar"},
        "V1 正案：consumer 脚本映射到存在 CRIT → 落上升边")
    seen_t2, edges_t2 = set(), []
    nodes_t2 = {"META:pattern:p1": {}, "CRIT:check_foo": {}}
    cm_t2 = {"patterns": [{"id": "p1", "consumer": {"script": "missing.py"}}]}
    _r454_pattern_crit_edges(cm_t2, nodes_t2, seen_t2, edges_t2)
    rep(not edges_t2, "V1 负案：consumer 脚本无对应 CRIT → 不落边（不伪造）")
    seen_h, edges_h = set(), []
    nodes_h = {"FAMILY:MM-01": {}, "CELL:A/B": {}}
    mm_h = {"entries": [{"id": "MM-01", "cell": ["A", "B"]}, {"id": "MM-09", "cell": ["A", "Z"]}]}
    _r454_family_cell_edges(mm_h, nodes_h, seen_h, edges_h)
    rep(len(edges_h) == 1 and edges_h[0]["dst"] == "CELL:A/B",
        "H2 正案：MM cell 映射到存在 CELL → 落横向边；负案：CELL 不存在不落")
    seen_r, edges_r = set(), []
    nodes_r = {"ROUND:R1": {}, "ROUND:R2": {}, "ROUND:R4": {}}
    _r454_round_order_edges(nodes_r, seen_r, edges_r)
    rep(len(edges_r) == 1 and edges_r[0]["src"] == "ROUND:R1" and edges_r[0]["dst"] == "ROUND:R2",
        "H3 正案：连续轮号落 ORDER；负案：号断（R2→R4）不落")
    # R455 联动溯源＋自顶向下指导＋假设验证判别案（合成·不触真实工件）。
    seen_p, edges_p = set(), []
    idx_p = {"criteria": {"check_x": {"derived_by": "R5"}, "check_y": {"derived_by": "R9"}}}
    nodes_p = {"ROUND:R5": {}, "CRIT:check_x": {}, "CRIT:check_y": {}}
    _r455_provenance_edges(idx_p, nodes_p, seen_p, edges_p)
    rep(len(edges_p) == 1 and edges_p[0]["src"] == "ROUND:R5" and edges_p[0]["dst"] == "CRIT:check_x",
        "溯源正案：derived_by 轮号有 ROUND 节点→落 ORDER；负案：无 ROUND 节点不落")
    nodes_g = {"M1": {"level": "MOTHER_RULE"}, "M2": {"level": "MOTHER_RULE"},
               "C1": {"level": "MECHANISM"}}
    edges_g = [{"src": "M1", "dst": "C1", "relation": "CONTAIN"}]
    cov_g, dep_g = _r455_guidance(nodes_g, edges_g)
    rep(cov_g == 0.5 and dep_g == 1, "指导正案：M1 有下降 M2 无→coverage 0.5·depth 1（联动≠指导可判别）")
    cm_h = {"patterns": [{"id": "p1", "consumer": {"script": "foo.py"}}]}
    mm_h = {"entries": []}
    idx_h = {"criteria": {}}
    nodes_h2 = {"META:pattern:p1": {}, "CRIT:check_foo": {}}
    edges_h2 = [{"src": "META:pattern:p1", "dst": "CRIT:check_foo", "relation": "CONTAIN"}]
    hyp = _r455_hypotheses(cm_h, mm_h, idx_h, nodes_h2, edges_h2)
    rep(hyp == {"tested": 1, "confirmed": 1, "falsified": 0}, "假设验证正案：consumer 映射实落→confirmed（负案见 R454 V1 负案）")
    # R458 从过往实践挖真实源·判别案（验证不伪造·不凑数）
    _n458 = {"FAMILY:MM-13": {}, "RECEIPT:execution": {}, "CELL:CRITERION/JUDGE": {}}
    _c458 = _r458_scan_citations("引用 FAMILY:MM-13 与 RECEIPT:execution 与 CELL:CRITERION/JUDGE 与 FAMILY:MM-99（不存在）", _n458)
    rep("FAMILY:MM-13" in _c458 and "RECEIPT:execution" in _c458 and "CELL:CRITERION/JUDGE" in _c458 and "FAMILY:MM-99" not in _c458,
        "R458 扫描正案：引用且实存节点入·不存在节点不入（验证不伪造）")
    rep(len(_r458_scan_citations("无任何节点引用", _n458)) == 0, "R458 扫描负案：无引用则空")
    _idx458 = {"criteria": {"check_x": {"derived_by": "R999999"}, "check_y": {"derived_by": "R888888"}}}
    _nodes458 = {}
    _r458_ledger_round_nodes(_idx458, _nodes458)
    rep(len(_nodes458) == 0, "R458 ledger-round 负案：derived_by 轮号无台账实践证据→不补节点（不凑数）")
    # R463 台账引用挖掘判别案（合成台账·不触真实工件·验证不伪造）。
    _n463 = {"ROUND:R10": {}, "ROUND:R20": {}, "ROUND:R30": {}}
    _seen463, _edges463 = set(), []
    _synth463 = ("**N-101（R10）** 基础条目\n"
                 "**N-201（R20）** ①borrowed_from: N-101, check_foo 显式依赖\n"
                 "**N-301（R30）** ②见 R20 已论证·沿用 R10 分类\n")
    _r463_ledger_dependency_edges(_n463, _seen463, _edges463, led_text=_synth463)
    rep(len(_edges463) == 3 and all(e["relation"] == "DEPEND" for e in _edges463),
        "R463 挖掘正案：borrowed_from 显式＋散文回指（见/沿用）→ 3 DEPEND 边")
    rep(("ROUND:R20", "ROUND:R10", "DEPEND") in _seen463 and ("ROUND:R30", "ROUND:R20", "DEPEND") in _seen463,
        "R463 正案细查：R20→R10（borrowed_from）·R30→R20（见/已论证）落边")
    _n463b, _seen463b, _edges463b = {"ROUND:R20": {}}, set(), []
    _r463_ledger_dependency_edges(_n463b, _seen463b, _edges463b,
                                  led_text="**N-201（R20）** borrowed_from: N-999")
    rep(len(_edges463b) == 0, "R463 挖掘负案：目标 ROUND 节点不实存→不落边（不伪造）")
    _n463c, _seen463c, _edges463c = {"ROUND:R10": {}, "ROUND:R20": {}}, set(), []
    _r463_ledger_dependency_edges(_n463c, _seen463c, _edges463c,
                                  led_text="**N-101（R10）** 见 R20 未来轮\n**N-201（R20）** 基础")
    rep(len(_edges463c) == 0, "R463 挖掘负案：前向引用（R10 见 R20）不落·依赖只指向既往")
    # R460 consumer 机制判据节点派生判别案（合成·不触真实工件·存在性谓词注入·验证不伪造）。
    _cm460 = {"patterns": [
        {"id": "p1", "desc": "机制一", "consumer": {"script": "foo.py"}},
        {"id": "p2", "desc": "机制二", "consumer": {"script": "missing.py"}},
        {"id": "p3", "desc": "机制三", "consumer": {"script": "bar.py"}}]}
    _nodes460 = {"META:pattern:p1": {}, "META:pattern:p2": {}, "META:pattern:p3": {},
                 "CRIT:check_bar": {"source": "criteria-index"}}
    _n460 = _r460_consumer_nodes(_cm460, _nodes460, lambda s: s in ("foo.py", "bar.py"))
    rep(_n460 == 1 and "CRIT:check_foo" in _nodes460 and "CRIT:check_missing" not in _nodes460
        and _nodes460["CRIT:check_foo"]["source"] == "carrier-manifest:p1·consumer-verified",
        "R460 正案：consumer 脚本实存→建 CRIT:check_foo（source 诚实标 carrier-manifest）；负案：missing.py 不实存→不建（不伪造）")
    rep(_nodes460["CRIT:check_bar"]["source"] == "criteria-index",
        "R460 前向兼容案：CRIT:check_bar 已存在（criteria-index 权威）→不覆盖·source 保持 criteria-index")

    return ok, rows


def check(root):
    cur = _load(OUT_REL, None)
    errors, warnings = [], []
    rows = []
    if cur is None:
        errors.append("抽象格未生成：须 python scripts/abstraction_lattice.py --write")
        rows.append({"item": "AL", "level": "体检位", "doc": "未生成",
                     "guard": "ERROR（未生成/源陈旧/四元组缺/伪LOOP/跨粒度无bridge/基数冒充拓扑）",
                     "note": "抽象格清单缺失（%s）" % OUT_REL})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("抽象格清单陈旧：src_hash 不等于现行语料")
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("抽象格自证未通过（判别力退化：注入坏样本未被抓出）")
    m = cur.get("metrics") or {}
    # R452 Gap④ 纵轴读数（堵「全绿掩盖路径不完整」盲点）：顶层/上升/认知反馈。
    hg = cur.get("hunger") or {}
    cf = hg.get("cognitive_feedback") or {}
    vnote = " | 纵轴 mother=%s apex=%s ascent=%s cog_fb(cog=%s,ra=%s,exec=%s)" % (
        hg.get("mother_rule_count"), hg.get("apex_survival"), hg.get("ascent_coverage"),
        cf.get("cog_linked_edges"), cf.get("reverse_actions"), cf.get("execution_feedback"))
    vnote += " | 贯通 vert=%s horiz=%s both=%s" % (
        hg.get("vertical_penetration"), hg.get("horizontal_penetration"), hg.get("penetration"))
    rows.append({
        "item": "AL", "level": "体检位",
        "doc": "通过" if not (errors or w) else ("未通过" if errors else "观测"),
        "guard": "ERROR（源陈旧/key 四元组缺/关系量纲非法/跨粒度无 bridge/伪 LOOP/基数冒充拓扑/自证退化）",
        "note": "抽象格：节点 %d / 边 %d / key %d / SOP %d / LOOP %d，实跑 %d err / %d warn"
                % (m.get("n_nodes", 0), m.get("n_edges", 0), m.get("n_key", 0),
                   m.get("n_sop", 0), m.get("n_loop", 0), len(e), len(w)) + vnote,
    })
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--if-stale", action="store_true",
                    help="配合 --write：仅当格缺失或 src_hash 陈旧时重建（审计留痕），新鲜则跳过")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for msg, passed in rows:
            print(("PASS " if passed else "FAIL ") + msg)
        return 0 if ok else 1
    if a.write:
        cur = _load(OUT_REL, None)
        needs, trigger = _rebuild_decision(cur, _src_hash())
        if a.if_stale and not needs:
            # R451 生长即重建：新鲜则跳过改写（免 churn）；--check 仍是纯信号面
            print("write --if-stale: 格新鲜（src_hash 等于现行语料），跳过重建")
            e_v, _w_v = validate(cur) if cur else ([], [])
            for x in e_v:
                print("ERR", x)
            return 1 if e_v else 0
        plan = build(a.root)
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        # R451 审计留痕：格文件变更⟺有审计记录——「生长→重建」信号落盘，不被自动重建吞掉
        aud = trigger if needs else "force"
        _append_rebuild_audit(_eng(REBUILD_AUDIT_REL), _rebuild_audit_rec(cur, plan, aud))
        e, w = validate(plan)
        print("write %s [%s]: nodes=%d edges=%d key=%d err=%d warn=%d"
              % (OUT_REL, aud, plan["metrics"]["n_nodes"], plan["metrics"]["n_edges"],
                 plan["metrics"]["n_key"], len(e), len(w)))
        for x in e:
            print("ERR", x)
        return 1 if e else 0
    if a.check:
        e, w, rows = check(a.root)
        if a.json:
            print(json.dumps({"errors": e, "warnings": w, "rows": rows}, ensure_ascii=False))
        else:
            for x in e:
                print("ERR", x)
            for x in w:
                print("WARN", x)
            for r in rows:
                print("ROW", r["item"], r["doc"], r["note"])
        return 1 if e else 0
    plan = build(a.root)
    print(json.dumps(plan, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
