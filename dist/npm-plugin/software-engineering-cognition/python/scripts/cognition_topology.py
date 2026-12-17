#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""认知载体拓扑网络（R230）：从权威源每次重算的派生图，不引入第二真相源。

裁定（第一性，非实例）：
  用户问「是否需要拓扑网络快速检索与可视化 / Obsidian 或知识库能否帮助」。
  取证结论：`.criteria-index.json` 已有 relations/objects/operators 六种**关系类型**，
  `.landing-map.json` 已有 18 条人工裁定 link；但没有任何**实例边**的查询/可视化载体。
  因此缺的不是「图数据库」，而是「边的可复算投影 + 检索 + 可视化出口」。
  再建一份手写图 DB 会制造第二个真相源（违 A1 名单无守卫 / M2 派生手改）；
  Obsidian 只作可选 viewer（导出 wikilink Markdown），核心不依赖它，也不依赖任何 AI 工具。

节点：crit / meth / rul / growth / contr / cog / task / obj / file / round
边：  DERIVED_BY / GUARDED_BY / IMPLEMENTS / SUGGESTS / DECIDES / REVERTS_AT /
      GROWS_IN / REFERENCES / CORRECTS / SUPERSEDES / MERGES_INTO / CITES /
      DEPENDS_ON / EVIDENCES

输出：archive/.cognition-topology.json（派生产物，禁手改；每次 --build 重算）
查询：--stats / --node / --path / --hubs / --clusters / --orphans
可视化：--export mermaid|dot|obsidian（stdout 或 --out；无第三方依赖）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict, deque
from pathlib import Path

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import ENGINE_ROOT as _ENGINE_ROOT  # noqa: E402,F401（SS/R161：引擎资产只从引擎解析）

ENG = _ENGINE_ROOT
OUT = ENG / "archive" / ".cognition-topology.json"

INPUTS = [
    "archive/.criteria-index.json",
    "archive/.method-index.json",
    "archive/.landing-map.json",
    "archive/.rulings.json",
    "archive/governance/growth-ledger.md",
    "archive/governance/contradictions.md",
    "archive/governance/task-queue.json",
    "archive/governance/pr-22388-evidence.json",
]

TOKEN_RE = re.compile(r"\b([NMDCRO])-(\d{2,4})\b")
GROWTH_RE = re.compile(r"\*\*([NMDCRO]-\d{2,4})（R(\d+)）\*\*[^\n]*")
CONTR_RE = re.compile(r"^##\s+(X\d+)\s*·\s*(.+)$", re.M)
ROUND_RE = re.compile(r"^#{2,3}\s*R(\d+)\b", re.M)


def _load_json(rel, default=None):
    p = ENG / rel
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _node(nid, kind, **attrs):
    d = {"id": nid, "kind": kind}
    d.update(attrs)
    return d


def _ref_node(value, add):
    """判据里的 `a:b` 前缀：只有像路径的才是 file:，否则落 anchor:。

    R230 自证发现：把 `gate:errors.extend` / `manual` 当文件会造出 file:gate
    等伪节点并污染母认知入度榜（判据量≠缺陷量）。此处按扩展名/路径分隔收窄。
    """
    head = re.split(r"[:：]", str(value), maxsplit=1)[0].strip()
    if (re.search(r"\.(py|md|json|jsonl|ya?ml|toml|txt)$", head, re.I)
            or "/" in head or "\\" in head):
        return add(_node("file:" + head, "file"))
    slug = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "_", str(value))[:28].strip("_") or "x"
    digest = hashlib.sha1(str(value).encode()).hexdigest()[:6]
    return add(_node("anchor:" + slug + "-" + digest, "anchor", text=str(value)[:200]))


def _edge(src, dst, typ, source_file, note=""):
    return {"src": src, "dst": dst, "type": typ, "source": source_file, "note": note[:300]}


def _unquoted(line):
    """R306：剥掉引文/代码跨度后再判关系类型。

    缺陷量＝「本条自述修正」被误判；判据量原为「同行出现『修正』且 12 字内有目标号」。
    引用他人修正（如 C-246/C-272 写「C-195 明写『修正 C-194』」）词面命中但语义不是本条
    的修正——量纲错位。引文/代码跨度内的词不构成当前条目的关系声明，剥掉后再判。
    """
    return re.sub(r"(「[^」]*」|\"[^\"]*\"|'[^']*'|`[^`]*`)", " ", line)


def _relation_type(line, tok, other):
    """五类生长关系的唯一定型实现（R306：引用剥离后判，不手改派生图）。"""
    s = _unquoted(line)
    if re.search(r"(修正|勘误|更正)\s*[^\n]{0,12}" + re.escape(other), s):
        return "CORRECTS"
    if re.search(r"(消融|推翻|退役)\s*[^\n]{0,12}" + re.escape(other), s):
        return "SUPERSEDES"
    if re.search(r"(归并到|归并为)\s*[^\n]{0,12}" + re.escape(other), s):
        return "MERGES_INTO"
    return "REFERENCES"


def _sources_hash():
    h = hashlib.sha256()
    files = {}
    for rel in INPUTS:
        p = ENG / rel
        if p.exists():
            b = p.read_bytes()
            files[rel] = hashlib.sha256(b).hexdigest()
            h.update(rel.encode("utf-8") + b)
    return h.hexdigest(), files


def build(root=ENG):
    """从权威源重算图：返回 {nodes, edges, sources, source_hash}。"""
    global ENG
    old_root = ENG
    ENG = Path(root).resolve()
    try:
        return _build()
    finally:
        ENG = old_root


def _build():
    nodes, edges = {}, []

    def add(n):
        if n["id"] not in nodes:
            nodes[n["id"]] = n
        return n["id"]

    def link(s, d, t, src, note=""):
        e = _edge(s, d, t, src, note)
        if e not in edges:
            edges.append(e)

    # 1) 判据 → 产生脚本 / 门禁消费者
    ci = _load_json("archive/.criteria-index.json", {}) or {}
    for name, c in (ci.get("criteria") or {}).items():
        nid = add(_node("crit:" + name, "criterion", desc=c.get("desc", ""), cell=c.get("cell") or []))
        if c.get("derived_by"):
            ref = _ref_node(c["derived_by"], add)
            link(nid, ref, "DERIVED_BY", "archive/.criteria-index.json", str(c["derived_by"]))
        if c.get("guard_by"):
            ref = _ref_node(c["guard_by"], add)
            link(nid, ref, "GUARDED_BY", "archive/.criteria-index.json", str(c["guard_by"]))

    # 2) 方法 → 权威锚 / 算子格
    mi = _load_json("archive/.method-index.json", {}) or {}
    for mid, m in (mi.get("methods") or {}).items():
        anchor = str(m.get("anchor") or "")
        add(_node("meth:" + mid, "method", anchor=anchor,
                  detection=(m.get("P") or {}).get("detection_level")))
        if "#" in anchor:
            f, frag = anchor.split("#", 1)
            add(_node("file:" + f, "file"))
            link("meth:" + mid, "file:" + f, "CITES", "archive/.method-index.json", frag)
        for cell in (m.get("cells") or []):
            if isinstance(cell, dict) and cell.get("cell"):
                add(_node("op:" + cell["cell"], "operator"))
                link("meth:" + mid, "op:" + cell["cell"], "INSTANTIATES", "archive/.method-index.json")

    # 3) 落点图：人工裁定的 cog→criterion 边（suggested 只作候选，不当事实）
    lm = _load_json("archive/.landing-map.json", {}) or {}
    for l in lm.get("links") or []:
        cog, crit = l.get("cog"), l.get("criterion")
        if not (cog and crit):
            continue
        add(_node("cog:" + cog, "cognition", by=l.get("by"), src=l.get("src")))
        if "crit:" + crit not in nodes:
            add(_node("crit:" + crit, "criterion", desc="(landing-map 落点，criteria-index 未登记)"))
        link("cog:" + cog, "crit:" + crit, "IMPLEMENTS", "archive/.landing-map.json", l.get("note", ""))
    for l in lm.get("suggested") or []:
        cog, crit = l.get("cog"), l.get("criterion")
        if cog and crit:
            add(_node("cog:" + cog, "cognition", candidate=True))
            add(_node("crit:" + crit, "criterion", candidate=True))
            link("cog:" + cog, "crit:" + crit, "SUGGESTS", "archive/.landing-map.json", "机器候选，未裁定")

    # 4) 裁定 → 对象 / 回退锚
    rul = _load_json("archive/.rulings.json", {}) or {}
    for rid, r in (rul.get("rulings") or {}).items():
        add(_node("rul:" + rid, "ruling", cls=r.get("cls"), state=r.get("state"),
                  decision=r.get("decision")))
        if r.get("obj"):
            oid = "obj:" + str(r["obj"])
            add(_node(oid, "object"))
            link("rul:" + rid, oid, "DECIDES", "archive/.rulings.json")
        for key, typ in (("revert", "REVERTS_AT"), ("revisit_if", "REVISIT_IF")):
            if r.get(key):
                anchor = str(r[key])
                add(_node("anchor:" + hashlib.sha1(anchor.encode()).hexdigest()[:10],
                          "anchor", text=anchor))
                link("rul:" + rid,
                     "anchor:" + hashlib.sha1(anchor.encode()).hexdigest()[:10],
                     typ, "archive/.rulings.json", anchor)

    # 5) 五类生长 → 轮次 / 相互指回（显式关键词才升类型，否则只 REFERENCES）
    gl = ENG / "archive/governance/growth-ledger.md"
    text = gl.read_text(encoding="utf-8") if gl.exists() else ""
    for m in GROWTH_RE.finditer(text):
        tok, rnd = m.group(1), m.group(2)
        add(_node("growth:" + tok, "growth", round=rnd))
        add(_node("round:R" + rnd, "round"))
        link("growth:" + tok, "round:R" + rnd, "GROWS_IN", "archive/governance/growth-ledger.md")
        line = m.group(0) + " " + text[m.end():text.find("\n", m.end()) if "\n" in text[m.end():] else len(text)]
        for tm in TOKEN_RE.finditer(line):
            other = tm.group(1) + "-" + tm.group(2)
            if other == tok:
                continue
            add(_node("growth:" + other, "growth", inferred=True))
            typ = _relation_type(line, tok, other)
            link("growth:" + tok, "growth:" + other, typ, "archive/governance/growth-ledger.md")

    # 6) 矛盾 → 引用锚
    cd = ENG / "archive/governance/contradictions.md"
    ctext = cd.read_text(encoding="utf-8") if cd.exists() else ""
    for m in CONTR_RE.finditer(ctext):
        xid = m.group(1)
        add(_node("contr:" + xid, "contradiction", title=m.group(2).strip()))
        seg = ctext[m.start():ctext.find("\n## ", m.end()) if "\n## " in ctext[m.end():] else len(ctext)]
        for f in re.findall(r"`([^`\n]+\.(?:md|py|json|jsonl))(?::(\d+))?`", seg):
            path, lineno = f
            add(_node("file:" + path, "file"))
            link("contr:" + xid, "file:" + path, "CITES", "archive/governance/contradictions.md",
                 "line " + (lineno or ""))

    # 7) 任务依赖 + 完成证据
    tq = _load_json("archive/governance/task-queue.json", {}) or {}
    for t in tq.get("tasks") or []:
        tid = "task:" + str(t.get("id"))
        add(_node(tid, "task", subject=t.get("subject", "")))
        for d in t.get("deps") or []:
            add(_node("task:" + str(d), "task", inferred=True))
            link(tid, "task:" + str(d), "DEPENDS_ON", "archive/governance/task-queue.json")
        for ev in t.get("evidence") or []:
            if isinstance(ev, dict) and ev.get("source"):
                h = "anchor:" + hashlib.sha1(str(ev["source"]).encode()).hexdigest()[:10]
                add(_node(h, "anchor", text=str(ev["source"])))
                link(h, tid, "EVIDENCES", "archive/governance/task-queue.json", str(ev["source"]))

    src_hash, src_files = _sources_hash()
    return {
        "schema": 1,
        "role": "派生产物：由权威源重算，禁手改；手改下次 --build 即冲掉",
        "source_hash": src_hash,
        "sources": src_files,
        "nodes": [nodes[k] for k in sorted(nodes)],
        "edges": edges,
    }


# ---------- 查询与原语（纯函数，可独立自证） ----------

def adjacency(graph):
    out, inn = defaultdict(set), defaultdict(set)
    for e in graph["edges"]:
        out[e["src"]].add(e["dst"])
        inn[e["dst"]].add(e["src"])
    return out, inn


def bfs(graph, start, goal):
    out, _ = adjacency(graph)
    if start not in {n["id"] for n in graph["nodes"]} or goal not in {n["id"] for n in graph["nodes"]}:
        return None
    q, prev = deque([start]), {start: None}
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for nxt in sorted(out.get(cur, ())):
            if nxt not in prev:
                prev[nxt] = cur
                q.append(nxt)
    if goal not in prev:
        return None
    path = []
    cur = goal
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return list(reversed(path))


def metrics(graph):
    out, inn = adjacency(graph)
    ids = {n["id"] for n in graph["nodes"]}
    stale = [e for e in graph["edges"] if e["src"] not in ids or e["dst"] not in ids]
    keys = {(e["src"], e["dst"], e["type"]) for e in graph["edges"]}
    dup = len(graph["edges"]) - len(keys)
    # 孤儿＝出度与入度都为 0；写成「节点不在自己的邻居集里」会恒真（S4 回归）。
    orphans = sorted(i for i in ids if not out.get(i) and not inn.get(i))
    # 母认知候选按「指向它的载体种类数」排序，不是裸入度。
    # 反例：47 条判据共用同一段 guard 文本 ⇒ 裸入度 47，但载体种类=1（样板边），不是母认知。
    carrier = {"criterion", "method", "ruling", "growth", "contradiction",
               "cognition", "task", "object", "operator"}
    kinds = {n["id"]: n["kind"] for n in graph["nodes"]}
    hub_rows = []
    for i in ids:
        srcs = inn.get(i, set())
        ks = {kinds[s] for s in srcs if kinds.get(s) in carrier}
        if ks:
            hub_rows.append((i, len(ks), len(srcs)))
    # 样板边（如 47 条判据共用同一 guard 文本）载体种类=1，不得冒充母认知候选；
    # 单列 boilerplate_hubs 保留可见性，避免"排除即消失"（R154 报数纪律）。
    boilerplate = sorted([r for r in hub_rows if r[1] == 1], key=lambda r: (-r[2], r[0]))[:8]
    hubs = sorted([r for r in hub_rows if r[1] >= 2],
                  key=lambda r: (-r[1], -r[2], r[0]))[:10]
    # 连通分量（无向）
    seen, comps = set(), []
    for i in sorted(ids):
        if i in seen:
            continue
        comp, q = set(), deque([i])
        while q:
            cur = q.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            comp.add(cur)
            for nxt in out.get(cur, set()) | inn.get(cur, set()):
                if nxt not in seen:
                    q.append(nxt)
        comps.append(comp)
    cross = [c for c in comps if len(c) >= 3 and
             len({kinds[x] for x in c if kinds.get(x) in carrier}) >= 2]
    return {
        "n_nodes": len(ids), "n_edges": len(graph["edges"]),
        "n_stale": len(stale), "n_duplicate": dup,
        "orphans": orphans, "hubs": hubs, "boilerplate_hubs": boilerplate,
        "n_components": len(comps), "cross_domain_clusters": sorted(map(sorted, cross), key=len, reverse=True)[:8],
    }


# 强语义边类型：由同行关键词（修正/消融/归并）派生，语义真伪脚本不可自裁，
# 只作为窄候选交 L1 外部审视（R233 审视：样板边/file路径/空note 三类不造，避免假阳性）。
STRONG_SEMANTIC = ("CORRECTS", "SUPERSEDES", "MERGES_INTO")


def semantic_edge_candidates(graph, state_root=ENG):
    """纯函数：从派生图取强语义边，产出供 L1 证伪的窄候选。
    不联网、不 import AI、不改派生图；每条 id 用 src->dst:type 的 sha1 稳定复算。
    真相源仍是 _build():201-209 的同行关键词规则——本函数只重述，不新增判定。"""
    state_root = Path(state_root)
    out = []
    for e in (graph or {}).get("edges") or []:
        if e.get("type") not in STRONG_SEMANTIC:
            continue
        src, dst, typ = e.get("src"), e.get("dst"), e.get("type")
        stem = "%s->%s:%s" % (src, dst, typ)
        eid = "RV-T1:" + hashlib.sha1(stem.encode("utf-8")).hexdigest()[:10]
        # 复算原文行（同一 wiki 锚点规则），供外部审视者逐字核对
        tok = str(src).split(":", 1)[-1]
        clause = ""
        gd = state_root / "archive" / "governance" / "growth-ledger.md"
        if gd.exists():
            for line in gd.read_text(encoding="utf-8", errors="replace").splitlines():
                # 真实账本格式为 **C-195（R226）**：修正 R225 C-194 中…（编号后夹轮号括号），
                # 不能用 \*\*TOK\*\* 紧闭匹配（会恒空转）——R234 独立审视抓出的空转缺陷。
                if re.search(r"\*\*" + re.escape(tok) + r"（R\d+）", line):
                    clause = line.strip()[:120]
                    break
        out.append({"id": eid, "level": "observe",
                    "claim": "强语义边由同行关键词派生，语义真伪待外部证伪",
                    "evidence": "edge=%s->%s type=%s src=%s | %s" % (src, dst, typ, e.get("source", ""), clause),
                    "action": "外部判 TRUE/FALSE；FALSE 则改 cognition_topology.py:201-209 关键词射程，禁手改派生图"})
    return out


def _selftest():
    checks = []

    def rep(cond, name, detail=""):
        checks.append(bool(cond))
        print(("PASS" if cond else "FAIL"), name, ("| " + detail) if detail else "")

    g = {"nodes": [{"id": x, "kind": "x"} for x in ("a", "b", "c", "z")],
         "edges": [{"src": "a", "dst": "b", "type": "T1", "source": "s"},
                   {"src": "b", "dst": "c", "type": "T2", "source": "s"},
                   {"src": "a", "dst": "b", "type": "T1", "source": "s"}]}
    rep(bfs(g, "a", "c") == ["a", "b", "c"], "S1 路径可复算", str(bfs(g, "a", "c")))
    rep(bfs(g, "a", "z") is None, "S2 不连通返回None")
    m = metrics(g)
    rep(m["n_duplicate"] == 1 and m["n_stale"] == 0, "S3 重复边计数", str((m["n_duplicate"], m["n_stale"])))
    rep(m["orphans"] == ["z"], "S4 孤儿节点", str(m["orphans"]))
    gm = dict((n["id"], n["kind"]) for n in g["nodes"])
    gm.update({"a": "criterion", "b": "method", "c": "ruling"})
    m2 = metrics({"nodes": [{"id": i, "kind": gm[i]} for i in ("a", "b", "c", "z")],
                  "edges": g["edges"] + [
                      {"src": "c", "dst": "b", "type": "T3", "source": "s"}]})
    rep(m2["hubs"][0][0] == "b", "S5 hub按载体种类数（非裸入度）", str(m2["hubs"][:2]))
    bad = {"nodes": g["nodes"], "edges": g["edges"] + [
        {"src": "a", "dst": "ghost", "type": "T", "source": "s"}]}
    rep(metrics(bad)["n_stale"] == 1, "S6 断链边判红量可观测")
    rep(build()["source_hash"] == build()["source_hash"], "S7 同一源哈希稳定")
    # S8/S9（R234 拓扑边语义证伪）：窄候选只取强语义边，不误报样板/file/空note。
    _gg = {"edges": [{"src": "growth:C-195", "dst": "growth:C-194", "type": "CORRECTS",
                      "source": "archive/governance/growth-ledger.md"},
                     {"src": "a", "dst": "b", "type": "REFERENCES"}]}
    _sec = semantic_edge_candidates(_gg, str(ENG))
    rep(len(_sec) == 1 and _sec[0]["id"].startswith("RV-T1:") and "C-195" in _sec[0]["evidence"],
        "S8 强语义边产窄候选", str(_sec[:1]))
    _sec2 = semantic_edge_candidates({"edges": [{"src": "a", "dst": "b", "type": "REFERENCES"}]}, str(ENG))
    rep(_sec2 == [], "S9 非强语义边不误报（无假阳性）")
    # S10（R234 独立审视修复）：evidence 尾部须带逐字原文行，不得空转。
    _gd = ENG / "archive" / "governance" / "growth-ledger.md"
    if _sec and _gd.exists():
        _clause = _sec[0]["evidence"].split(" | ", 1)[-1].strip()
        rep(bool(_clause) and "C-195" in _clause and "修正" in _clause,
            "S10 强语义边evidence带逐字原文（非空转）", _clause[:50])
    # S11–S13（R306 语义边量纲对齐）：自述修正判红、引用他人修正不得冒充自述。
    _cases = [
        ("- **C-195（R226）**：修正 R225 C-194 中「外部理论只作交叉验证」", "C-194", "CORRECTS"),
        ("**C-246（R278）**：②诚实缺口（C-195 明写\"修正 C-194\"）", "C-194", "REFERENCES"),
        ("**C-272（R306）**：`growth:C-195->growth:C-194 type=CORRECTS`；明写「修正 R225 C-194」", "C-194", "REFERENCES"),
    ]
    for _i, (_line, _other, _want) in enumerate(_cases, 11):
        _got = _relation_type(_line, "C-self", _other)
        rep(_got == _want, "S%d 引文内修正不冒充自述修正" % _i,
            "%s → %s（期望 %s）" % (_line[:26], _got, _want))
    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def _export(graph, fmt, limit):
    m = metrics(graph)
    ids = {n["id"] for n in graph["nodes"]}
    deg = defaultdict(int)
    for e in graph["edges"]:
        deg[e["src"]] += 1
        deg[e["dst"]] += 1
    keep = set(sorted(ids, key=lambda i: (-deg[i], i))[:limit])
    if fmt == "mermaid":
        lines = ["graph LR"]
        for i in sorted(keep):
            lines.append('  %s["%s"]' % (re.sub(r"[^A-Za-z0-9_]", "_", i), i))
        for e in graph["edges"]:
            if e["src"] in keep and e["dst"] in keep:
                a = re.sub(r"[^A-Za-z0-9_]", "_", e["src"])
                b = re.sub(r"[^A-Za-z0-9_]", "_", e["dst"])
                lines.append("  %s -- %s --> %s" % (a, e["type"], b))
        return "\n".join(lines)
    if fmt == "dot":
        lines = ["digraph cognition {", "  rankdir=LR;"]
        for i in sorted(keep):
            lines.append('  "%s";' % i)
        for e in graph["edges"]:
            if e["src"] in keep and e["dst"] in keep:
                lines.append('  "%s" -> "%s" [label="%s"];' % (e["src"], e["dst"], e["type"]))
        return "\n".join(lines + ["}"])
    if fmt == "obsidian":
        by = defaultdict(list)
        for n in graph["nodes"]:
            if n["id"] in keep:
                by[n["kind"]].append(n["id"])
        lines = ["# 认知载体拓扑（派生视图）", "",
                 "> 由 `cognition_topology.py --export obsidian` 生成；不是真相源，禁手改。", ""]
        for kind in sorted(by):
            lines.append("## " + kind)
            for i in sorted(by[kind]):
                lines.append("- [[%s]]" % i)
            lines.append("")
        return "\n".join(lines)
    raise ValueError("未知导出格式：%s" % fmt)


def main():
    ap = argparse.ArgumentParser(description="认知载体拓扑网络：派生图 + 检索 + 可视化（无第三方依赖）")
    ap.add_argument("--build", action="store_true", help="从权威源重算并写 archive/.cognition-topology.json")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--node", help="查某节点的入/出边")
    ap.add_argument("--path", nargs=2, metavar=("FROM", "TO"))
    ap.add_argument("--hubs", action="store_true", help="母认知候选：按入度排序")
    ap.add_argument("--clusters", action="store_true", help="元认知候选：跨域连通分量")
    ap.add_argument("--orphans", action="store_true")
    ap.add_argument("--export", choices=("mermaid", "dot", "obsidian"))
    ap.add_argument("--limit", type=int, default=250)
    ap.add_argument("--out", help="导出写文件路径（缺省 stdout）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()

    if a.build:
        g = build()
        OUT.write_text(json.dumps(g, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("built %s: %d nodes / %d edges / src=%s" %
              (OUT, len(g["nodes"]), len(g["edges"]), g["source_hash"][:12]))
        if not (a.stats or a.node or a.path or a.hubs or a.clusters or a.orphans or a.export):
            return 0
    else:
        g = _load_json("archive/.cognition-topology.json")
        if not g:
            print("拓扑索引不存在，先跑 --build", file=__import__("sys").stderr)
            return 2
        cur = _sources_hash()[0]
        if cur != g.get("source_hash"):
            print("提醒：权威源已变（%s→%s），当前图为旧快照；请 --build" %
                  (g.get("source_hash", "")[:12], cur[:12]))

    if a.node:
        out, inn = adjacency(g)
        print(json.dumps({"node": a.node, "out": sorted(out.get(a.node, ())),
                          "in": sorted(inn.get(a.node, ()))}, ensure_ascii=False, indent=2))
    if a.path:
        print(json.dumps(bfs(g, a.path[0], a.path[1]), ensure_ascii=False))
    if a.hubs or a.clusters or a.orphans or a.stats:
        m = metrics(g)
        if a.stats:
            view = {k: v for k, v in m.items() if k not in ("cross_domain_clusters",)}
            view["n_cross_clusters"] = len(m["cross_domain_clusters"])
            view["source_hash"] = g.get("source_hash")
            print(json.dumps(view, ensure_ascii=False, indent=2))
        if a.hubs:
            print("母认知候选（载体种类数 / 入边数）：")
            names = {n["id"]: (n.get("text") or n.get("desc") or "")[:40]
                     for n in g["nodes"]}
            for h, k, d in m["hubs"]:
                print("  %2d种/%3d边  %s  %s" % (k, d, h, names.get(h, "")))
        if a.clusters:
            print("元认知候选（跨域连通分量≥3）：")
            for c in m["cross_domain_clusters"]:
                print("  [%d] %s" % (len(c), ", ".join(c[:8])))
        if a.orphans:
            print("孤儿载体：%d" % len(m["orphans"]))
            for i in m["orphans"][:60]:
                print("  " + i)
    if a.export:
        s = _export(g, a.export, a.limit)
        if a.out:
            Path(a.out).write_text(s, encoding="utf-8")
            print("exported %s -> %s" % (a.export, a.out))
        else:
            print(s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
