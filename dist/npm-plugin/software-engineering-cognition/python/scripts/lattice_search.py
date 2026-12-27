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


def _pagerank(plan, damping=0.85, tol=1e-7, max_iter=100):
    """R456 PageRank（世界知识·随机冲浪者模型·幂迭代）：增益探索＝重要性传播。
    深度同构：幂迭代收敛＝不动点螺旋——与「螺旋上升」同一收敛结构（迭代至 delta→0）。
    立足自身：纯函数于格邻接（无向·dangling 均匀回退·概率和守恒），不触格生产层。
    返回 (pr_dict, 收敛 delta, 迭代数)。"""
    nodes, _, adj, _ = _index(plan)
    ids = sorted(nodes)
    n = len(ids)
    if n == 0:
        return {}, 0.0, 0
    pr = {i: 1.0 / n for i in ids}
    delta = 1.0
    it = 0
    for it in range(1, max_iter + 1):
        hang = sum(pr[i] for i in ids if not adj.get(i))
        base = (1.0 - damping) / n + damping * hang / n
        new = {}
        for i in ids:
            s = 0.0
            for j in adj.get(i, ()):
                deg = len(adj.get(j, ()))
                if deg:
                    s += pr[j] / deg
            new[i] = base + damping * s
        delta = max(abs(new[i] - pr[i]) for i in ids)
        pr = new
        if delta < tol:
            break
    return pr, delta, it


def _pr_entropy(pr):
    """PageRank 分布归一化熵（0..1）：高＝重要性均匀分布（整合好），低＝集中（枢纽主导）。"""
    import math
    tot = sum(pr.values())
    n = len(pr)
    if tot <= 0 or n <= 1:
        return 0.0
    h = 0.0
    for v in pr.values():
        p = v / tot
        if p > 0:
            h -= p * math.log(p)
    return h / math.log(n)


def pagerank_top(plan, k=10):
    """增益探索：top-K 最整合节点（PageRank 中心性）＋螺旋收敛读数。"""
    pr, delta, it = _pagerank(plan)
    top = sorted(pr.items(), key=lambda x: (-x[1], x[0]))[:k]
    return {"top": [{"id": i, "pagerank": round(v, 6)} for i, v in top],
            "convergence_delta": round(delta, 9), "iterations": it,
            "entropy": round(_pr_entropy(pr), 4)}


def maturity(plan):
    """R456 自身成熟度自评（元认知闭环·优秀认知能做到的闭环）：
    多维真实读数合成（非单一黑箱）——结构贯通×自顶向下指导×假设验证×螺旋收敛×整合度。
    最弱维＝下一螺旋改进方向（指路·非粉饰）。"""
    nodes, _, adj, _ = _index(plan)
    hunger = plan.get("hunger") or {}
    pr, delta, it = _pagerank(plan)
    hyp = hunger.get("hypotheses") or {}
    tested = hyp.get("tested") or 0
    conf = hyp.get("confirmed") or 0
    seen = set()
    ncomp = 0
    for nid in nodes:
        if nid in seen:
            continue
        ncomp += 1
        st = [nid]
        seen.add(nid)
        while st:
            x = st.pop()
            for y in adj.get(x, ()):
                if y not in seen:
                    seen.add(y)
                    st.append(y)
    n = max(1, len(nodes))
    subs = {
        "structural_penetration": hunger.get("penetration"),
        "topdown_guidance": hunger.get("guidance_coverage"),
        "hypothesis_verification": round(conf / tested, 3) if tested else None,
        "spiral_convergence": round(1.0 - min(delta, 1.0), 3),
        "integration_entropy": round(_pr_entropy(pr), 3),
        "integration_components": round(1.0 - min(ncomp / n, 1.0), 3),
    }
    avail = [v for v in subs.values() if v is not None]
    composite = round(sum(avail) / len(avail), 3) if avail else None
    weakest = min(((k, v) for k, v in subs.items() if v is not None),
                  key=lambda x: x[1], default=(None, None))
    return {"maturity": composite, "dimensions": subs,
            "weakest_dimension": weakest[0], "weakest_value": weakest[1],
            "pagerank_iterations": it, "pagerank_delta": round(delta, 9),
            "components": ncomp,
            "note": "成熟度＝多维真实读数合成；最弱维指下一螺旋改进方向（诚实·不粉饰）"}

_WEAKEST_ACTION = {
    "hypothesis_verification": "补真实源提假设确认率（找更多可验证的源→目标边·减 falsified）",
    "topdown_guidance": "补母规则下降指导边（更深 CONTAIN 下降·现指导深度浅）",
    "structural_penetration": "补贯通真实源边（提 vertical/horizontal·源阻塞处找真源）",
    "spiral_convergence": "检查幂迭代收敛（delta 应→0·不收敛＝图或实现异常）",
    "integration_entropy": "收束碎片分量（提整合熵·components 收束）",
    "integration_components": "收束连通分量（补真实源边并碎片）",
}


# R459 螺旋推进方法（修正「价值取舍＝硬人裁边界」之不可知论·用户裁：价值取舍可从过往实践经假设验证收束）：
# derivation＝机械真实源派生（台账/references 派生规则）；hypothesis＝价值取舍·经假设验证（提假设→演绎→检验→修正/推翻）从过往实践收束；diagnostic＝诊断非改进。
# 界＝「过往实践有根据＋可回退可控」，非「停人裁」。有根据＋可回退即大胆尝试；无根据＝诚实缺口（待更多实践供源），非不可知·非不可收束。
_ADVANCE_METHOD = {
    "hypothesis_verification": ("derivation", "补真实源（台账/references 派生规则可挖·R458 ledger-round 已证）"),
    "integration_components": ("derivation", "补真实源边并碎片（派生规则可挖权威源）"),
    "spiral_convergence": ("diagnostic", "检查幂迭代收敛（诊断非改进·不属推进）"),
    "topdown_guidance": ("hypothesis", "母→子指导关系属价值取舍·经假设验证从过往实践收束（carrier-manifest desc＋consumer 脚本＋台账）·非不可知·可回退即尝试"),
    "structural_penetration": ("hypothesis", "贯通方向经假设验证从过往实践收束（源阻塞处找真源）"),
    "integration_entropy": ("hypothesis", "收束方向经假设验证从过往实践收束（哪些分量该并·实践证据判别）"),
}


def self_awareness(plan):
    """R457 自觉性（螺旋闭环·从认知成熟到自觉）：成熟读数→最弱维→自觉行动。
    成熟＝测得自身（maturity）；自觉＝依自身读数自 directed 行动（补差/增益）。
    螺旋闭环：度量→识别最弱→自觉行动→重测（成熟→自觉→再成熟）。"""
    mat = maturity(plan)
    weak = mat.get("weakest_dimension")
    action = _WEAKEST_ACTION.get(weak)
    return {"spiral_stage": "成熟→自觉",
            "maturity": mat.get("maturity"),
            "weakest_dimension": weak,
            "weakest_value": mat.get("weakest_value"),
            "self_directed_action": action,
            "loop": ["度量(maturity)", "识别最弱维", "自觉行动(补差/增益)", "重测(再成熟)"],
            "note": "自觉性＝依自身成熟读数自 directed 补差/增益·螺旋闭环从成熟到自觉"}


def observe(plan):
    """R457 可观测（标准化·准确性）：外部与认知插件对话的标准化自述面。
    固定 schema（版本/成熟度/维/最弱/自觉行动/模式目录）→ 他人对话标准化＋准确（非黑箱）。"""
    mat = maturity(plan)
    sa = self_awareness(plan)
    return {"schema": "cognition-observability-v1",
            "sop": "references/120·growth-topology-sop-v1",
            "maturity": mat.get("maturity"),
            "dimensions": mat.get("dimensions"),
            "weakest": {"dim": mat.get("weakest_dimension"), "value": mat.get("weakest_value")},
            "self_awareness_action": sa.get("self_directed_action"),
            "pattern_catalog": ["权威源派生", "构建时验证", "三态测量", "诚实登记",
                                "搜索原语", "贯通收束加速环", "世界知识深度吸收", "成熟度自评"],
            "components": mat.get("components"),
            "note": "标准化自述面：外部消费者读此得准确一致的插件状态（非黑箱）"}


def spiral_advance_audit(plan, threshold=0.9):
    """R459 螺旋自动推进审计（修正·答「能自动推进多次螺旋吗」）：
    螺旋＝度量→识别最弱→定推进方法（derivation/hypothesis/diagnostic）→有过往实践根据＋可回退即自动推进→重测。
    关键修正：价值取舍非「硬人裁边界」（那是不可知论）——可从过往实践经假设验证（提假设→演绎→检验→修正/推翻）收束。
    故螺旋可自动推进多次：机械维走派生规则·价值维走假设验证·皆以「过往实践有根据＋可回退可控」为界。
    无过往实践根据＝诚实缺口（待更多实践供源），非「不可收束」·非停人裁。多轮 chaining 由调用者循环驱动（每轮重测·防无限）。"""
    mat = maturity(plan)
    weak = mat.get("weakest_dimension")
    val = mat.get("weakest_value")
    method, reason = _ADVANCE_METHOD.get(weak, ("hypothesis", "未分类维·尝试假设验证从过往实践收束·无根据则诚实缺口"))
    if val is not None and val >= threshold:
        stage, advancable, stop = "收敛", False, "converged（最弱维≥阈值·螺旋收束）"
    elif method == "diagnostic":
        stage, advancable, stop = "诊断段", False, "diagnostic（检查非改进·不属螺旋推进）"
    elif method == "derivation":
        stage, advancable, stop = "机械派生段·可自动推进", True, None
    else:
        stage, advancable, stop = "假设验证段·可自动推进", True, None
    return {"spiral_stage": stage,
            "maturity": mat.get("maturity"),
            "weakest": {"dim": weak, "value": val},
            "advance_method": method,
            "auto_advancable": advancable,
            "self_directed_action": _WEAKEST_ACTION.get(weak),
            "boundary": "过往实践有根据＋可回退可控（非停人裁·非不可知·无根据则诚实缺口）",
            "method_reason": reason,
            "stop": stop,
            "loop": ["度量(maturity)", "识别最弱维", "定推进方法(derivation/hypothesis/diagnostic)", "有根据＋可回退→自动推进(派生/假设验证)", "重测(再成熟)"],
            "note": "螺旋可自动推进多次：机械维派生规则·价值维假设验证从过往实践收束·界＝有根据＋可回退·非硬人裁边界"}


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
    # R456 PageRank＋成熟度判别案（合成·不触真实工件）。
    pr_r, delta_r, it_r = _pagerank(plan)
    rep(abs(sum(pr_r.values()) - 1.0) < 1e-6, "PageRank 正案：概率和归一≈1（随机冲浪者守恒）")
    rep(delta_r < 1e-6 and it_r >= 1, "PageRank 正案：幂迭代收敛 delta→0（不动点螺旋·螺旋上升同构）")
    rep(pr_r["B"] > pr_r["C"], "PageRank 判别：B（度3·多入链）中心性 > C（度1 叶）")
    pr_top = pagerank_top(plan, k=2)
    rep(len(pr_top["top"]) == 2 and pr_top["top"][0]["id"] == "B", "pagerank_top：top-K 最整合节点（B 居首）")
    mat = maturity(plan)
    rep(mat["maturity"] is not None and mat["dimensions"]["spiral_convergence"] is not None,
        "成熟度正案：多维合成返回＋螺旋收敛维（合成格无 hunger→部分维 None 诚实）")
    rep(mat["weakest_dimension"] is not None, "成熟度判别：最弱维可指路（下一螺旋方向）")
    # R457 自觉性＋可观测判别案（合成·不触真实工件）。
    sa = self_awareness(plan)
    rep(sa["spiral_stage"] == "成熟→自觉" and sa["maturity"] is not None,
        "自觉性正案：成熟→自觉螺旋阶段＋成熟读数（螺旋闭环从成熟到自觉）")
    rep(sa["self_directed_action"] is not None, "自觉性判别：最弱维有自觉行动映射（补差/增益指路）")
    ob = observe(plan)
    rep(ob["schema"] == "cognition-observability-v1" and len(ob["pattern_catalog"]) == 8,
        "可观测正案：标准化 schema＋八模式目录（外部对话标准化＋准确）")
    # R459 螺旋自动推进判别案（修正「价值取舍＝硬人裁边界」之不可知论·用户裁：价值取舍可从过往实践经假设验证收束）。
    sp = spiral_advance_audit(plan)
    rep(sp["advance_method"] in ("derivation", "hypothesis", "diagnostic"),
        "螺旋推进正案：最弱维定推进方法（derivation/hypothesis/diagnostic·非停人裁）")
    rep(("可自动推进" in sp["spiral_stage"]) or (sp["stop"] is not None),
        "螺旋推进判别：有根据＋可回退即自动推进（派生/假设验证段）或收束/诊断停（界＝可回退可控）")
    rep(_ADVANCE_METHOD.get("topdown_guidance", ("?",))[0] == "hypothesis",
        "螺旋推进修正：topdown_guidance 价值取舍→假设验证段（从过往实践收束·非硬人裁边界）")
    rep(_ADVANCE_METHOD.get("hypothesis_verification", ("?",))[0] == "derivation",
        "螺旋推进修正：hypothesis_verification 机械真实源→派生段（R458 ledger-round 已证）")
    rep(sp["boundary"].startswith("过往实践有根据"),
        "螺旋推进判别：界＝过往实践有根据＋可回退可控（非「停人裁」·非不可知·无根据则诚实缺口）")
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
    ap.add_argument("--pagerank", type=int, default=0, metavar="K", help="增益探索：top-K 最整合节点（PageRank）＋螺旋收敛")
    ap.add_argument("--maturity", action="store_true", help="自身成熟度自评（多维合成·元认知闭环）")
    ap.add_argument("--self-awareness", action="store_true", help="自觉性：成熟→自觉螺旋闭环（最弱维→自觉行动）")
    ap.add_argument("--observe", action="store_true", help="可观测：标准化自述面（外部对话标准化＋准确）")
    ap.add_argument("--spiral-advance", action="store_true", help="螺旋自动推进审计（度量→最弱维→推进方法→有过往实践根据＋可回退即自动推进·修正非硬人裁边界）")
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
    if a.pagerank:
        print(json.dumps({"pagerank": pagerank_top(plan, a.pagerank)}, ensure_ascii=False))
        return 0
    if a.maturity:
        print(json.dumps({"maturity": maturity(plan)}, ensure_ascii=False))
        return 0
    if a.self_awareness:
        print(json.dumps({"self_awareness": self_awareness(plan)}, ensure_ascii=False))
        return 0
    if a.observe:
        print(json.dumps({"observe": observe(plan)}, ensure_ascii=False))
        return 0
    if a.spiral_advance:
        print(json.dumps({"spiral_advance": spiral_advance_audit(plan)}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps({"overview": {"components": components(plan), "hubs": hubs(plan, 5)}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())