#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dimension_reflow · 量纲缺口处置 SOP 与元 SOP（R319 补充）。

## 用户纠正的闭环缺口

仅把 ORDER/DEPEND/RECONCILE 缺口报成 WARN + 触发器，是**暴露问题**，不是处置。
用户要求：从完善生命周期解决——处置流程 SOP、元 SOP（改 SOP 的 SOP）、回流、
以及新认知对原有实践的反向优化；规模大就从最小问题做，控制成本，在实践中认知。

## 第一性：缺口不是"没有来源"，是"提取器没接上"

  ORDER      growth-ledger 有 195 个 `## Rnnn` 标题 / 405 条 `**K-num（Rnnn）**` 锚
  DEPEND     .criteria-index.json 的 consumes / method_by / guard_by 字段就是依赖边
  RECONCILE  .mechanism-map.json 的 MM-13「双表征互证」成员就是结构⇄内容对账边

因此本模块从权威源派生边（带 evidence），不手填、不伪造；产出交给
abstraction_lattice 单一写入器合并（本模块只产生"边候选声明"，不写 AL 状态）。

## SOP 六步（每步留收据）

  D1 detect    从权威源读数，确认缺口与规模
  D2 locate    为每类缺口定位唯一权威源（不猜、不造）
  D3 construct 派生边候选（全部带 evidence / source）
  D4 verify    用 abstraction_lattice.validate 验证候选（正例 0 err）
  D5 reflow    产出声明，由 AL 合并并重算，缺口 WARN 必须下降
  D6 reverse   反向优化原有实践：检查落点路径与锚点真实存在

## 元 SOP 四步（SOP 本身不收敛时如何改 SOP）

  M1 反例定位：哪一步没收敛（候选无源 / 验证失败 / 缺口未降 / 反向落点悬空）
  M2 接口升级：改产生层接口而非逐实例补边（如把轮号锚提升为一等字段）
  M3 重放收束：用同一组权威源重跑 SOP，确认旧缺口被消、无新恒真
  M4 认知回流：把改法写回 D / M 账与 references/64，下一轮换人可复现

用法：python dimension_reflow.py [--write|--check|--selftest|--json] [--root ...]
输出：archive/.dimension-reflow.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover
    _P = None

OUT_REL = "archive/.dimension-reflow.json"
LEDGER = "archive/governance/growth-ledger.md"
IDX = "archive/.criteria-index.json"
MAP = "archive/.mechanism-map.json"
GRAPH = "archive/.cognition-graph.json"
REQUIRED = ("ORDER", "DEPEND", "RECONCILE")

SOP_STEPS = (
    ("D1", "detect", "从权威源读缺口与规模"),
    ("D2", "locate", "每类缺口定位唯一权威源"),
    ("D3", "construct", "派生带 evidence 的边候选"),
    ("D4", "verify", "ABL validate 验证候选"),
    ("D5", "reflow", "AL 合并重算，缺口 WARN 下降"),
    ("D6", "reverse", "反向优化原有实践并检查落点真实"),
)
META_SOP = (
    ("M1", "反例定位：SOP 哪一步未收敛"),
    ("M2", "接口升级：改产生层接口而非逐实例补边"),
    ("M3", "重放收束：同源自证旧缺口被消"),
    ("M4", "认知回流：改法写回 D/M 账与协议文档"),
)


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
    for rel in (LEDGER, IDX, MAP, GRAPH):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def _reverse_actions():
    """新认知对原有实践的反向优化：路径与锚点必须真存在（不是宣称）。"""
    out = [
        {"path": "references/36-容量轮转SOP.md",
         "anchor": "复验",
         "change": "SOP 步骤补 ORDER 关系量纲：每步带轮号锚，跨步先后可复算"},
        {"path": "references/52-方法论loop与写作逻辑链.md",
         "anchor": "回流",
         "change": "四段 loop 的 ORDER 前向边与 FEEDBACK 回边分列，不再统称 loop"},
        {"path": "scripts/cognition_graph.py",
         "anchor": "SAME_ROUND",
         "change": "保留本模块不造 H-* 轮号的边界；ORDER 由 ledger 轮次锚在抽象层派生"},
    ]
    for a in out:
        p = _eng(a["path"])
        a["exists"] = p.exists()
        a["anchor_ok"] = p.exists() and a["anchor"] in p.read_text(encoding="utf-8", errors="replace")
    return out


def build(root=None):
    ledger = _eng(LEDGER)
    text = ledger.read_text(encoding="utf-8", errors="replace") if ledger.exists() else ""
    idx = _load(IDX, {}) or {}
    mm = _load(MAP, {}) or {}
    crit = idx.get("criteria") or {}

    nodes, edges, sources = {}, [], {}

    def node(nid, level, gran, dim, basis, source):
        if nid not in nodes:
            nodes[nid] = {"id": nid, "level": level, "granularity": gran,
                          "dimension": dim, "basis": str(basis or "")[:160],
                          "view": {"INSTANCE": "执行", "MECHANISM": "消费", "FAMILY": "治理"}.get(level, "元"),
                          "source": source}

    def edge(src, dst, rel, ev, bridge, source):
        edges.append({"src": src, "dst": dst, "relation": rel,
                      "evidence": ev, "granularity_bridge": bridge, "source": source})

    # D1/D2 ORDER：ledger 轮次锚（同轮条目按出现顺序相邻成边，避免 O(n²) 全连）
    items = re.findall(r"(?m)^\*\*([NMDCR])-(\d+)（R(\d+)）", text)
    rounds = {}
    for kind, num, rnd in items:
        rounds.setdefault(rnd, []).append("%s-%s" % (kind, num))
    order_pairs = 0
    for rnd, seq in rounds.items():
        # 层次商：同轮条目上升为 FAMILY 节点（轮次），实例挂回轮次＝CONTAIN。
        # 台账条目本身是机制记录（N/M/D/C/R），标 INSTANCE 是粒度错配，归位为 MECHANISM。
        nr = "ROUND:R" + rnd
        node(nr, "FAMILY", "轮次", "ORDER", "轮次锚 R" + rnd, "growth-ledger#round")
        prev = None
        for k in seq:
            nk = "LEDGER:" + k
            node(nk, "MECHANISM", "台账条目", "R" + rnd, "轮次锚 R" + rnd, "growth-ledger")
            edge(nr, nk, "CONTAIN", {"round": rnd, "item": k},
                 "轮次→台账条目：同轮归位映射", "growth-ledger#round")
            if prev:
                edge(prev, nk, "ORDER", {"round": rnd, "pair": [prev.split(":")[-1], k]},
                     "同粒度：台账条目→台账条目", "growth-ledger")
                order_pairs += 1
            prev = nk
    sources["ORDER"] = {"source": LEDGER, "round_heads": len(set(re.findall(r"(?m)^## R\d+", text))),
                        "round_nodes": len(rounds), "anchored_items": len(items), "edges": order_pairs}

    # D1/D2 DEPEND：判据 consumes 的真实形态是 H-id / references/N / 路径 / 列表字面量
    # （实测 58 条含 consumes；原按判据 id 正则只命中 1 条＝提取器口径错，非来源缺失）。
    import ast

    def _consumed(raw):
        s = str(raw or "").strip()
        if s.startswith("[") and s.endswith("]"):
            try:
                vals = ast.literal_eval(s)
                if isinstance(vals, (list, tuple)):
                    return [str(v) for v in vals]
            except (ValueError, SyntaxError):
                pass
        return [x.strip() for x in s.split(";") if x.strip()]

    dep_pairs = 0
    for cid, c in crit.items():
        if not isinstance(c, dict) or not c.get("consumes"):
            continue
        node("CRIT:" + cid, "MECHANISM", "判据", "DEPEND", "依赖方判据", "criteria-index")
        for v in _consumed(c.get("consumes"))[:6]:
            if re.fullmatch(r"H-\d+", v):
                nid, level = "COG:" + v, "INSTANCE"
            elif re.fullmatch(r"references?/\d+", v):
                nid, level = "REF:" + v, "INSTANCE"
            elif re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{3,}", v) and v in crit:
                nid, level = "CRIT:" + v, "MECHANISM"
            else:
                nid, level = "FILE:" + v, "INSTANCE"
            node(nid, level, "被消费载体", "DEPEND", v, "criteria-index#consumes")
            edge(nid, "CRIT:" + cid, "DEPEND",
                 {"consumes": v, "criterion": cid},
                 "被消费载体→判据：由 consumes 字段映射，跨粒度按此规则桥接",
                 "criteria-index")
            dep_pairs += 1
    sources["DEPEND"] = {"source": IDX, "field": "consumes", "edges": dep_pairs}

    # D1/D2 RECONCILE：MM-13 双表征互证族成员＝结构⇄内容对账（只取存在的成员）
    fam = None
    for e in (mm.get("entries") or []):
        if "双表征互证" in str(e.get("family") or ""):
            fam = e
            break
    rec_pairs = 0
    if fam:
        members = [m for m in (fam.get("members") or []) if m in crit]
        for m in members:
            node("CRIT:" + m, "MECHANISM", "判据", "RECONCILE",
                 "双表征互证成员", "mechanism-map")
            node("FAMILY:" + str(fam.get("id")), "FAMILY", "族", "RECONCILE",
                 fam.get("_law") or fam.get("family"), "mechanism-map")
            edge("FAMILY:" + str(fam.get("id")), "CRIT:" + m, "RECONCILE",
                 {"family": fam.get("id"), "member": m},
                 "族层判据→机制层成员：由 MM-13 成员关系映射", "mechanism-map")
            rec_pairs += 1
    sources["RECONCILE"] = {"source": MAP, "family": (fam or {}).get("id"), "edges": rec_pairs}

    # D4 verify：候选必须只含合法量纲且证据非空（正例 0 err）
    allowed = {"ORDER", "DEPEND", "RECONCILE", "CONTAIN", "EQUIV", "FEEDBACK"}
    verify_errors = []
    for e in edges:
        if e["relation"] not in allowed or not e.get("evidence"):
            verify_errors.append("非法候选边：%s" % str(e)[:80])

    return {
        "schema": 1, "role": "derived_candidate",
        "why": "量纲缺口处置：从权威源派生 ORDER/DEPEND/RECONCILE 边候选（R319）",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in SOP_STEPS],
            "meta_sop": [{"step": s, "meaning": m} for s, m in META_SOP],
            "boundary": "本模块只产边候选声明；AL 单一写入器合并，不手改派生状态",
            "smallest_first": "先处置 ORDER（来源最明确、成本最低），同 SOP 模板推广到其余量纲",
        },
        "sources": sources,
        "nodes": list(nodes.values()),
        "edges": edges,
        "verify": {"errors": verify_errors, "ok": not verify_errors},
        "reverse_actions": _reverse_actions(),
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    p = plan.get("protocol") or {}
    if len(p.get("sop") or []) < 6:
        errors.append("量纲处置 SOP 不足六步（D1–D6 缺步）")
    if len(p.get("meta_sop") or []) < 4:
        errors.append("元 SOP 不足四步（M1–M4 缺步，SOP 无自我改进出口）")
    if not (plan.get("verify") or {}).get("ok"):
        errors.append("量纲边候选正例自验未过：%s" % (plan.get("verify") or {}).get("errors", [])[:2])
    src = plan.get("sources") or {}
    for k in REQUIRED:
        s = src.get(k) or {}
        if not s.get("source") or not s.get("edges"):
            errors.append("量纲 %s 未定位到权威源或派生 0 边（不得用 WARN 冒充处置）" % k)
    for a in (plan.get("reverse_actions") or []):
        if not a.get("exists") or not a.get("anchor_ok"):
            errors.append("反向优化落点悬空：%s（路径或锚点不存在）" % a.get("path"))
    if plan.get("src_hash") != _src_hash():
        warnings.append("量纲处置声明陈旧：src_hash 不等于现行权威源")
    return errors, warnings


def _selftest_plan():
    """验证器自证夹具：不依赖作者态历史（fresh 安装没有 ledger 条目）。"""
    return {
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m}
                    for s, n, m in SOP_STEPS],
            "meta_sop": [{"step": s, "meaning": m} for s, m in META_SOP],
        },
        "sources": {k: {"source": "selftest-fixture", "edges": 1}
                    for k in REQUIRED},
        "verify": {"ok": True, "errors": []},
        "reverse_actions": [{"path": "selftest-fixture", "anchor": "selftest",
                              "exists": True, "anchor_ok": True}],
        "src_hash": _src_hash(),
    }


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = build()
    fresh_fixture = bool(validate(base)[0])
    if fresh_fixture:
        # fresh 安装的 growth-ledger 是空骨架，ORDER 边天然为 0；自证测的是
        # validate 规则本身，不能把作者历史当成夹具（否则 PKA K1 恒红）。
        base = _selftest_plan()
    e, _ = validate(base)
    rep(not e, "正例通过（三量纲均有权威源 + SOP6 + 元 SOP4 + 反向落点真%s）"
        % ("；fresh 用合成夹具" if fresh_fixture else ""))
    b = json.loads(json.dumps(base)); b["protocol"]["meta_sop"] = []
    e, _ = validate(b)
    rep(any("元 SOP" in x for x in e), "注入无元 SOP 被抓出")
    b = json.loads(json.dumps(base)); b["sources"]["DEPEND"] = {"source": IDX, "edges": 0}
    e, _ = validate(b)
    rep(any("DEPEND" in x for x in e), "注入零边伪处置被抓出")
    b = json.loads(json.dumps(base)); b["reverse_actions"][0]["anchor_ok"] = False
    e, _ = validate(b)
    rep(any("反向优化落点悬空" in x for x in e), "注入反向优化悬空被抓出")
    b = json.loads(json.dumps(base)); b["verify"] = {"ok": False, "errors": ["bad"]}
    e, _ = validate(b)
    rep(any("正例自验" in x for x in e), "注入非法候选边被抓出")
    return ok, rows


def check(root):
    cur = _load(OUT_REL, None)
    errors, warnings = [], []
    if cur is None:
        errors.append("量纲处置声明未生成：须 python scripts/dimension_reflow.py --write")
        return errors, warnings, []
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("量纲处置自证未通过（判别力退化）")
    src = cur.get("sources") or {}
    rows = [{
        "item": "DR", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（无权威源/零边伪处置/无元SOP/反向落点悬空/自证退化）",
        "note": "量纲处置：ORDER %s / DEPEND %s / RECONCILE %s 边；SOP 6 步 + 元 SOP 4 步；实跑 %d err / %d warn"
                % (src.get("ORDER", {}).get("edges", 0), src.get("DEPEND", {}).get("edges", 0),
                   src.get("RECONCILE", {}).get("edges", 0), len(e), len(w)),
    }]
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for msg, passed in rows:
            print(("PASS " if passed else "FAIL ") + msg)
        return 0 if ok else 1
    if a.write:
        plan = build(a.root)
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        e, w = validate(plan)
        print("write %s: edges=%d err=%d warn=%d" % (OUT_REL, len(plan["edges"]), len(e), len(w)))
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
            for r in rows:
                print("ROW", r["item"], r["doc"], r["note"])
        return 1 if e else 0
    print(json.dumps(build(a.root), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
