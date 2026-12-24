# -*- coding: utf-8 -*-
"""格搜索算法（R453·横纵轴贯通搜索原语）

非实例修复：纯函数搜索原语（加载抽象格 JSON·可独立自证），不触碰格生产层。
引入算法：纵向深度（ascend_path 上达顶）／横向广度（lateral_bfs 同层 BFS）／
最短路（shortest_path）／度中心性（hubs）／连通分量（components）。
贯通＝纵向可上达顶 ∧ 横向有 lateral 邻居；搜索原语让「贯通」可被导航与验证。

用法：python lattice_search.py --ascend NODE | --bfs NODE | --path A B | --hubs K
      | --components | --selftest | --overview
输出：JSON（路径/层分布/枢纽/分量）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict, deque

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
LATTICE_REL = "archive/.abstraction-lattice.json"
APEX = "MOTHER_RULE"


def _load(root):
    p = os.path.join(root, LATTICE_REL)
    if not os.path.exists(p):
        raise SystemExit("抽象格未生成：%s（先 python scripts/abstraction_lattice.py --write）" % LATTICE_REL)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _index(plan):
    """返回 (nodes_by_id, levels, 无向全量邻接 adj, 同层横向邻接 lat)。
    横轴＝同层边（src.level==dst.level）；纵轴＝跨层/上达顶。跳过悬空端点（不造假边）。"""
    nodes = {n["id"]: n for n in (plan.get("nodes") or [])}
    levels = {nid: n.get("level") for nid, n in nodes.items()}
    adj = defaultdict(set)
    lat = defaultdict(set)
    for e in (plan.get("edges") or []):
        s, d = e.get("src"), e.get("dst")
        if s not in nodes or d not in nodes or s == d:
            continue
        adj[s].add(d)
        adj[d].add(s)
        lv = levels.get(s)
        if lv and lv == levels.get(d):
            lat[s].add(d)
            lat[d].add(s)
    return nodes, levels, adj, lat


def ascend_path(plan, start):
    """纵向/深度搜索：BFS 自 start 上达最近 MOTHER_RULE 顶，返回抽象 lineage 路径
    （start→…→顶）。不可达顶返回 None（诚实·不伪造路径）。顶自身返回 [start]。"""
    nodes, levels, adj, _ = _index(plan)
    if start not in nodes:
        return None
    if levels.get(start) == APEX:
        return [start]
    prev = {start: None}
    q = deque([start])
    goal = None
    while q:
        cur = q.popleft()
        for nxt in sorted(adj.get(cur, ())):
            if nxt not in prev:
                prev[nxt] = cur
                q.append(nxt)
                if levels.get(nxt) == APEX:
                    goal = nxt
                    break
        if goal is not None:
            break
    if goal is None:
        return None
    path = []
    cur = goal
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return list(reversed(path))


def lateral_bfs(plan, start, max_depth=2):
    """横向/广度搜索：沿同层边 BFS，返回 {深度: [节点]} 层分布（横轴 navigation）。"""
    nodes, levels, _, lat = _index(plan)
    if start not in nodes:
        return None
    seen = {start}
    q = deque([(start, 0)])
    layers = defaultdict(list)
    while q:
        cur, d = q.popleft()
        if d >= max_depth:
            continue
        for nxt in sorted(lat.get(cur, ())):
            if nxt not in seen:
                seen.add(nxt)
                layers[d + 1].append(nxt)
                q.append((nxt, d + 1))
    return {k: v for k, v in sorted(layers.items())}


def shortest_path(plan, src, dst):
    """最短路（无向全量·BFS）：src→dst 最少边路径。不可达返回 None。"""
    nodes, levels, adj, _ = _index(plan)
    if src not in nodes or dst not in nodes:
        return None
    if src == dst:
        return [src]
    prev = {src: None}
    q = deque([src])
    while q:
        cur = q.popleft()
        for nxt in sorted(adj.get(cur, ())):
            if nxt not in prev:
                prev[nxt] = cur
                q.append(nxt)
    if dst not in prev:
        return None
    path = []
    cur = dst
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return list(reversed(path))


def hubs(plan, k=10):
    """度中心性：无向全量度 top-K 枢纽节点（横纵皆连的承重点）。"""
    nodes, levels, adj, _ = _index(plan)
    deg = [(len(adj.get(nid, ())), nid, levels.get(nid)) for nid in nodes]
    deg.sort(key=lambda x: (-x[0], x[1]))
    return [{"id": nid, "degree": d, "level": lv} for d, nid, lv in deg[:k]]


def components(plan):
    """连通分量（无向全量）：分量数＋最大分量＋孤节点数（贯通盲区定位）。"""
    nodes, levels, adj, _ = _index(plan)
    seen = set()
    comps = []
    for nid in nodes:
        if nid in seen:
            continue
        comp = []
        q = deque([nid])
        seen.add(nid)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nxt in adj.get(cur, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    isolated = sum(1 for c in comps if len(c) == 1)
    return {"count": len(comps), "largest": len(comps[0]) if comps else 0,
            "isolated": isolated, "top5_sizes": [len(c) for c in comps[:5]]}


def selftest():
    """判别案：注入合成格＋坏样本，验证搜索原语可抓回归（无判别力＝未修）。
    合成格：A(顶)→B→C 纵链；B—D 同层 lateral；E 孤岛。"""
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    plan = {
        "nodes": [
            {"id": "A", "level": "MOTHER_RULE"}, {"id": "B", "level": "MECHANISM"},
            {"id": "C", "level": "INSTANCE"}, {"id": "D", "level": "MECHANISM"},
            {"id": "E", "level": "INSTANCE"},
        ],
        "edges": [
            {"src": "A", "dst": "B", "relation": "CONTAIN"},
            {"src": "B", "dst": "C", "relation": "CONTAIN"},
            {"src": "B", "dst": "D", "relation": "EQUIV"},
        ],
    }
    rep(ascend_path(plan, "C") == ["C", "B", "A"], "ascend 纵 reachable：C→B→A lineage 正确")
    rep(ascend_path(plan, "A") == ["A"], "ascend 顶自身返回自身")
    rep(ascend_path(plan, "E") is None, "ascend 不可达顶返回 None（诚实·不伪造）")
    rep(ascend_path(plan, "ZZZ") is None, "ascend 悬空节点返回 None")
    lb = lateral_bfs(plan, "B", max_depth=1)
    rep(lb.get(1) == ["D"], "lateral_bfs 横 reachable：B 同层邻居 D")
    rep(lateral_bfs(plan, "E") == {}, "lateral_bfs 孤岛 E 无横向邻居")
    rep(shortest_path(plan, "C", "D") == ["C", "B", "D"], "shortest_path C→D 最短路正确")
    rep(shortest_path(plan, "E", "A") is None, "shortest_path 不可达返回 None")
    h = hubs(plan, k=1)
    rep(h and h[0]["id"] == "B", "hubs 度中心性：B（度3）为枢纽")
    c = components(plan)
    rep(c["count"] == 2, "components 连通分量：2（{A,B,C,D}＋{E}）")
    rep(c["isolated"] == 1 and c["largest"] == 4, "components 孤岛1＋最大分量4")
    ok = all(p for _, p in rows)
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--ascend", metavar="NODE", help="纵向/深度：NODE 上达顶的抽象 lineage 路径")
    ap.add_argument("--bfs", metavar="NODE", help="横向/广度：NODE 同层 BFS 层分布")
    ap.add_argument("--path", nargs=2, metavar=("A", "B"), help="最短路：A→B")
    ap.add_argument("--hubs", type=int, default=0, metavar="K", help="度中心性：top-K 枢纽")
    ap.add_argument("--components", action="store_true", help="连通分量")
    ap.add_argument("--overview", action="store_true", help="总览：分量＋top5 枢纽")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for msg, passed in rows:
            print(("PASS " if passed else "FAIL ") + msg)
        return 0 if ok else 1
    plan = _load(a.root)
    if a.ascend:
        p = ascend_path(plan, a.ascend)
        print(json.dumps({"ascend": a.ascend, "path": p, "reached_apex": p is not None},
                         ensure_ascii=False))
        return 0
    if a.bfs:
        print(json.dumps({"bfs": a.bfs, "layers": lateral_bfs(plan, a.bfs)}, ensure_ascii=False))
        return 0
    if a.path:
        p = shortest_path(plan, a.path[0], a.path[1])
        print(json.dumps({"path": {"src": a.path[0], "dst": a.path[1], "route": p}},
                         ensure_ascii=False))
        return 0
    if a.hubs:
        print(json.dumps({"hubs": hubs(plan, a.hubs)}, ensure_ascii=False))
        return 0
    if a.components:
        print(json.dumps({"components": components(plan)}, ensure_ascii=False))
        return 0
    print(json.dumps({"overview": {"components": components(plan), "hubs": hubs(plan, 5)}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())