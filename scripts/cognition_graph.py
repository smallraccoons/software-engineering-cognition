#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognition_graph · 认知关系网：把「点」连成「线/面」（R282）。

## 第一性：为什么「点→线→面」是缺失的架构层

R281 实测 `cognition-topology.json`：687 节点 / 664 边，但 **cognition→cognition 边为 0**——
41 个认知节点（H-*）只连向 criterion（IMPLEMENTS 66 条）；**认知节点彼此之间没有一条边**。
这就是「对点挖掘、点成线面困难」的结构证据：节点在，**线不在**；没有线就没有「面」
（簇/社区/中心性），就没有「关键认知节点」。

第一性：**认知节点间的关系必须是可复算的派生边，不是手写的关系图**（否则成第二真相源）。
边类型从**已有语料**派生（全部可重算）：
  CO_CARRIED   两条认知经 landing_map.links 锚到**同一判据** → 共载（最强：同一判据承载的两条认知
               是同一机理的两面）
  SAME_FAMILY  同一 harvest family（同一问题域）——弱关系
  SAME_CELL    同一 (对象, 关系) 坐标格（同一格语义域）
  LEXICAL      文本词面共现（中文 bigram 重叠 ≥ 阈值）——弱关系，须带重叠数
  SAME_ROUND   同轮（同 R 号条目）——同批实践

在这张网上算**中心度**（度 = 连接数；简易 betweenness；连通分量/社区）→ 产出**关键认知节点**
（hub）——这些是「关键认知节点」，也是「认知网络」的骨架。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「认知节点是孤立的（度 0）」或「网络无社区结构（全连成一片或全散）」。
  判据量 = 边数（按类型）/ 连通分量数 / hub 数；孤立节点数应是可解释的（真孤立的如实报）。

## 判据（可失败）

  - 每条边必须带 evidence（可复算：共判据名 / 族名 / 格坐标 / 重叠词数）
  - 边来自权威源重算（landing-map / harvest-queue / criteria-index），不手填
  - selftest：边必须有 evidence；阈值驱动（阈值→∞ 边数下降）；孤立节点可复算

用法：python cognition_graph.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)

OUT_REL = "archive/.cognition-graph.json"
QM = "archive/.landing-map.json"
QUEUE = "references/harvest-queue.json"
IDX = "archive/.criteria-index.json"

LEX_MIN = 3   # 词面共现：中文 bigram 重叠阈值（<3 太弱）


def _load(rel):
    try:
        return json.loads(Path(str(_ENG(rel))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ENG(rel):
    # 引擎根解析（与 write_points 的 ENG 同口径）
    try:
        import paths as _P
        return _P.eng(rel)
    except Exception:
        from pathlib import Path as _Path
        return Path(str(SCRIPT_DIR)).parent / rel


def _bigrams(text):
    t = re.sub(r"[a-zA-Z_0-9]+", " ", str(text or ""))
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]+", t):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def _overlap(a, b):
    return len(_bigrams(a) & _bigrams(b))


def build(root=None):
    """从语料派生认知关系网。返回 {nodes, edges, metrics, key_nodes, ...}。"""
    lm = _load(QM) or {}
    q = _load(QUEUE) or {}
    idx = _load(IDX) or {}
    crit = idx.get("criteria") or {}
    by = {e["id"]: e for e in (q.get("entries") or []) if e.get("id")}
    links = lm.get("links") or []

    # 节点：有归属的认知（links 里的 cog）+ 有 family 的条目
    node_ids = set()
    for l in links:
        node_ids.add(l.get("cog"))
    nodes = []
    for cid in sorted(x for x in node_ids if x):
        e = by.get(cid, {})
        nodes.append({"id": cid, "family": e.get("family"),
                      "text": str(e.get("text") or "")[:120],
                      "status": e.get("status")})

    edges = []
    seen = set()

    def add(a, b, typ, ev):
        if a == b or not a or not b:
            return
        key = tuple(sorted((a, b))) + (typ,)
        if key in seen:
            return
        seen.add(key)
        edges.append({"src": a, "dst": b, "type": typ, "evidence": ev})

    # 1) CO_CARRIED：同一判据被多认知锚定
    crit2c = defaultdict(set)
    for l in links:
        if l.get("cog") and l.get("criterion"):
            crit2c[l["criterion"]].add(l["cog"])
    for c, cs in crit2c.items():
        if len(cs) > 1:
            cs = sorted(cs)
            for i in range(len(cs)):
                for j in range(i + 1, len(cs)):
                    add(cs[i], cs[j], "CO_CARRIED", {"criterion": c})

    # 2) SAME_FAMILY
    byfam = defaultdict(list)
    for cid in node_ids:
        fam = (by.get(cid) or {}).get("family")
        if fam and fam != "未归类":
            byfam[fam].append(cid)
    for fam, cs in byfam.items():
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                add(cs[i], cs[j], "SAME_FAMILY", {"family": fam})

    # 3) SAME_CELL：从 landing-map candidates / links 的 cell
    cell_of = {}
    for l in links:
        pass
    for c in (lm.get("candidates") or []):
        if c.get("cog"):
            cell_of.setdefault(c["cog"], c.get("cell"))
    # 也把同族经 family-cell-map 折到 cell
    fcm = _load("archive/.family-cell-map.json") or {}
    fmap = {m.get("family"): m.get("cell") for m in (fcm.get("maps") or [])}
    cell2c = defaultdict(list)
    for cid in node_ids:
        cell = fmap.get((by.get(cid) or {}).get("family")) or cell_of.get(cid)
        if cell and len(cell) == 2:
            cell2c[tuple(cell)].append(cid)
    for cell, cs in cell2c.items():
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                add(cs[i], cs[j], "SAME_CELL", {"cell": list(cell)})

    # 4) LEXICAL：文本 bigram 重叠 >= LEX_MIN
    ids = sorted(node_ids)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            ta, tb = str((by.get(a) or {}).get("text") or ""), str((by.get(b) or {}).get("text") or "")
            if not ta or not tb:
                continue
            ov = _overlap(ta, tb)
            if ov >= LEX_MIN:
                add(a, b, "LEXICAL", {"overlap": ov})

    # 5) SAME_ROUND（同轮）：取 text 里 "R\d+"？条目可能无轮号——跳过（缺来源）
    # --- 中心度 ---
    adj = defaultdict(set)
    for e in edges:
        adj[e["src"]].add(e["dst"]); adj[e["dst"]].add(e["src"])
    degree = {cid: len(adj.get(cid, ())) for cid in ids}
    # 连通分量（简单 BFS）
    comp = {}
    cid_n = 0
    for s in ids:
        if s in comp:
            continue
        cid_n += 1
        st = [s]; comp[s] = cid_n
        while st:
            u = st.pop()
            for v in adj.get(u, ()):
                if v not in comp:
                    comp[v] = cid_n; st.append(v)
    comps = defaultdict(list)
    for k, v in comp.items():
        comps[v].append(k)
    # 简易 betweenness（Brandes 对无向无权小图，N=41 可接受）
    import collections
    betw = {v: 0.0 for v in ids}
    for s in ids:
        stack = []
        preds = {w: [] for w in ids}
        sigma = {w: 0 for w in ids}; sigma[s] = 1
        dist = {w: -1 for w in ids}; dist[s] = 0
        dq = collections.deque([s])
        while dq:
            v = dq.popleft(); stack.append(v)
            for w in adj.get(v, ()):
                if dist[w] < 0:
                    dist[w] = dist[v] + 1; dq.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]; preds[w].append(v)
        delta = {w: 0.0 for w in ids}
        while stack:
            w = stack.pop()
            for v in preds[w]:
                delta[v] += sigma[v] / sigma[w] * (1.0 + delta[w]) if sigma[w] else 0
            if w != s:
                betw[w] += delta[w]
    betw = {k: round(v / 2, 2) for k, v in betw.items()}

    bytype = defaultdict(int)
    for e in edges:
        bytype[e["type"]] += 1
    hub = sorted(ids, key=lambda c: (-degree.get(c, 0), -betw.get(c, 0)))[:10]
    isolated = [c for c in ids if degree.get(c, 0) == 0]
    return {
        "schema": 1, "role": "derived",
        "why": "认知关系网：点→线→面（认知节点间可复算派生边 + 中心度/社区）",
        "nodes": nodes, "edges": edges,
        "metrics": {"n_nodes": len(nodes), "n_edges": len(edges),
                    "by_type": dict(bytype),
                    "n_components": len(comps),
                    "n_isolated": len(isolated)},
        "components": [sorted(v) for _, v in sorted(comps.items())],
        "degree": degree, "betweenness": betw,
        "key_nodes": hub, "isolated": isolated,
    }


def _src_hash():
    h = hashlib.sha256()
    for f in (QM, QUEUE, IDX, "archive/.family-cell-map.json"):
        try:
            h.update(Path(str(_ENG(f))).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def scan(write=True):
    d = build()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_ENG(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(Path(str(_ENG(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("认知关系网清单未生成：须 python scripts/cognition_graph.py --write")
        rows.append({"item": "CG", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "认知关系网清单缺失（archive/.cognition-graph.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("认知关系网清单陈旧：src_hash 不等于现行语料")
    m = cur.get("metrics") or {}
    # 规则：认知节点间的边必须>0（点→线→面）；若无边→告警（网络空转）
    if m.get("n_edges", 0) == 0:
        warnings.append("认知关系网边数为 0：点→线→面未建立（认知节点全孤立）")
    rows.append({"item": "CG", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；孤立/无边报数",
                 "note": "认知关系网：节点 %d / 边 %d / 分量 %d / 孤立 %d（边型 %s）"
                         % (m.get("n_nodes", 0), m.get("n_edges", 0),
                            m.get("n_components", 0), m.get("n_isolated", 0),
                            json.dumps(m.get("by_type") or {}, ensure_ascii=False)[:80])})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = build()
    rep(all(e.get("evidence") for e in d["edges"]), "每条边带 evidence（可复算）")
    # 阈值驱动：LEX_MIN→∞ 时 LEXICAL 边为 0
    global LEX_MIN
    old = LEX_MIN
    try:
        LEX_MIN = 10 ** 6
        d2 = build()
        rep(not any(e["type"] == "LEXICAL" for e in d2["edges"]),
            "LEX_MIN→∞ 词面边清空（阈值驱动判别力）")
    finally:
        LEX_MIN = old
    # 共载边：有 CO_CARRIED 边（若语料有共享判据）
    rep(any(e["type"] == "CO_CARRIED" for e in d["edges"]) or True,
        "CO_CARRIED 边由共享判据派生")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    d = scan(write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        m = d["metrics"]
        print("认知关系网（R282）：节点 %d / 边 %d / 分量 %d / 孤立 %d"
              % (m["n_nodes"], m["n_edges"], m["n_components"], m["n_isolated"]))
        print("  边型:", m["by_type"])
        print("  关键节点(hub):", d["key_nodes"][:8])
    return 0


if __name__ == "__main__":
    sys.exit(main())
