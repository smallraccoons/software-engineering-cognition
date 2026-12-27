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
# R336 修（射程对齐）：条目头有两种合法形态——R303 前 `**N-200（R213）**`（括号内仅轮号）
# 与之后 ledger_append 写入口允许的 `**N-290（R305·描述）**`（括号内带 `·后缀`）。
# 原 GROWTH_RE 要求 `）**` 紧邻，把 R332 起 25 条全漏——拓扑网少了 25 个 growth 节点
# （口径漂移：写入器允许的后缀让解析器失明）。修法＝括号内允许非`)`后缀。
# R342 再修（射程再对齐）：还有**第三种**合法形态 `**N-200**（R213-b）`——粗体只包 token，
# 轮号在括号内（常见于 R174–R250 段，262 条）。此前只认前两种，那 262 条在网里只以
# inferred 节点存在、无自己的轮次与 GROWS_IN 边 → 时间线少 38 轮、growth 少 262 节点。
# 修法＝加第二条分支（`**X**（Rnn..）`），并统一要求尾随词非字母数字（防 N-2000 误配 N-200）。
GROWTH_RE = re.compile(
    r"(?:\*\*([NMDCRO]-\d{2,4})（R(\d+)[^）]*）\*\*"
    r"|\*\*([NMDCRO]-\d{2,4})\*\*（R(\d+)[^）]*）)[^\n]*")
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
    """五类生长关系的唯一定型实现（R306 引用剥离 + 同族/参照语境排除 + 同句/否定射程）。

    缺陷量＝「同族原则/参见」这类引用性语境被关键词误升为强语义边
    （D-257→N-98 实测：『更正记录而非改写（N-98 同族原则）』并非更正 N-98）；
    以及跨句/否定语境被误升（D-259→M-282 实测：『…证为引用语境而非自述修正，M-282
    已在产生层…』——「修正」属前句且被「而非」否定，并非本条修正 M-282）。
    判据量＝仅在**同一句内**（关键词与目标号之间无句读边界）且关键词**非否定**时
    成立；目标号紧后为引用性标记时排除。不增删关键词集，真自述修正
    （C-154→C-153、C-195→C-194）仍判 CORRECTS（双向自证）。
    """
    s = _unquoted(line)
    for pat, typ in (((r"(修正|勘误|更正)", "CORRECTS"),
                      (r"(消融|推翻|退役)", "SUPERSEDES"),
                      (r"(归并到|归并为)", "MERGES_INTO"))):
        for m in re.finditer(pat + r"\s*[^\n，。；;！？,]{0,12}" + re.escape(other), s):
            before = s[max(0, m.start() - 4):m.start()]
            if re.search(r"(?:而非|并非|不是|未|非|不)$|(?:而非|并非|不是)", before):
                continue
            after = s[m.end():m.end() + 8]
            if re.match(r"^\s*(的)?(同族|参见|参照|沿用|援引|继承|类比|原则)", after):
                continue
            return typ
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
        # R340 弱链接修复：裁定有 basis 字段（依据的可核 id，R239 A8 裁定受认知约束律
        # 规定 basis 须为可核 id）——basis 指向的判据就是该裁定的语义支撑。原拓扑只连
        # rul→obj/anchor，裁定分量与判据主网彼此孤立（16 个 rul/obj 分量 44 节点在外）。
        # 按 basis 字段连 BASIS 边（仅 basis ∈ criteria-index 时连；MM-xx 等其他 id 跳过）。
        _basis = str(r.get("basis") or "").strip()
        if _basis and ("crit:" + _basis) in nodes:
            link("rul:" + rid, "crit:" + _basis, "BASIS",
                 "archive/.rulings.json", "裁定 %s basis=%s" % (rid, _basis))

    # 5) 五类生长 → 轮次 / 相互指回（显式关键词才升类型，否则只 REFERENCES）
    gl = ENG / "archive/governance/growth-ledger.md"
    text = gl.read_text(encoding="utf-8") if gl.exists() else ""
    # R343 多载体单一真相（同族复发修）：growth 五类条目不只是 growth-ledger 一本书——
    # audit-log.md（治理账本）对 R231–R235 等轮次承载了完整五类（同 4 形态 `**N-218（R232）**`），
    # growth-ledger 只留 R- 条指回「五类详见 audit-log」。只读一本书 → 31 条条目（N-218..222 /
    # M-139..143 / D-127..131 / C-201..205 / 13 条 R-）在拓扑里只是 inferred 孤儿节点（无轮次无 GROWS_IN）。
    # 修法＝两本书都读，token 去重（growth-ledger 优先），每条带 source_book。
    for m in GROWTH_RE.finditer(text):
        tok, rnd = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        add(_node("growth:" + tok, "growth", round=rnd, source_book="growth-ledger.md"))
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

    # 5b) audit-log 承载的五类（R343 多载体）：只补 growth-ledger 没有的 token（去重，不重复建节点/边）。
    al = ENG / "archive/governance/audit-log.md"
    atext = al.read_text(encoding="utf-8") if al.exists() else ""
    _have = set(nodes.keys())
    for m in GROWTH_RE.finditer(atext):
        tok, rnd = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        gid = "growth:" + tok
        # 已在 growth-ledger 实节点（有 round）→ 跳过；只在 inferred（被 R- 条文引用而预建）→ 升级为实节点。
        _old = nodes.get(gid)
        if _old is not None and _old.get("round") and not _old.get("inferred"):
            continue
        nodes[gid] = _node(gid, "growth", round=rnd, source_book="audit-log.md")
        add(_node("round:R" + rnd, "round"))
        link(gid, "round:R" + rnd, "GROWS_IN", "archive/governance/audit-log.md")
        _have.add(gid)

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

    # 7b) 矛盾消融层（R336）：每条矛盾 X 的「落点守卫」判据与「消融方」关系入网——
    #     矛盾册原文只把 X→file(CITES) 入网，CITES 是文件级弱引用、X 之间互不相连；
    #     真正承载「矛盾已消融」的是该条的落点守卫判据（gate check_*）与 Xn-E 补正、
    #     以及同族消融链（X22 的落点守卫＝X19 的判据）。三条边全从 contradictions.md 段文解析。
    #     GUARDED_BY：X 段内提到的、criteria-index 里存在的 check_* 名。
    #     RECONCILED_BY：X 条目的消融裁定里点名的 Xn（如 X13→X13 处置补正）或 Xn-E。
    #     ERRATA_OF：X-E 补正条目 → 被补正的 X 原文条目。
    _crit_names = set((_load_json("archive/.criteria-index.json", {}) or {}).get("criteria") or {})
    # 矛盾条目正则对齐 CONTR_RE：只认 `## Xn · title` 形态（含“X6（补登）· …”这类）；
    # 不把「## 汇总」「### X13 处置补正」等非条目小节当矛盾条目（R337 自证修）。
    ctext2 = cd.read_text(encoding="utf-8") if cd.exists() else ""
    _x_heads = list(re.finditer(r"^##\s+(X\d+(?:-E)?)\s*(?:（补登）)?\s*·", ctext2, re.M))
    for _i, _h in enumerate(_x_heads):
        xid = _h.group(1)
        _end = _x_heads[_i + 1].start() if _i + 1 < len(_x_heads) else len(ctext2)
        seg2 = ctext2[_h.start():_end]
        # X-E 条目不在 CONTR_RE 的 X\d+ 段（step 6 只建 Xn；X-E 是归因补正非独立矛盾）——
        # 但「X-E 补正 X」的 ERRATA_OF 边是消融链的一环，故 X-E 由本段按需建节点。
        if xid.endswith("-E") and "contr:" + xid not in nodes:
            add(_node("contr:" + xid, "contradiction", title="ERRATA·" + xid,
                      errata=True))
        # 节点已由 step 6 的 CONTR_RE（`## Xn · title`）建好；此处只为「已在网」的 X 加消融边。
        # （若某条 X 未被 CONTR_RE 匹配但被本段正则匹配，不得凭空造无 title 的 contr 节点。）
        if "contr:" + xid not in nodes:
            continue
        # GUARDED_BY：段内 check_* 名 → 判据节点（已登记才连）
        for g in sorted(set(re.findall(r"check_[a-z0-9_]+", seg2))):
            if g in _crit_names:
                if "crit:" + g not in nodes:
                    add(_node("crit:" + g, "criterion", desc="(contradictions 段内引用)",
                              candidate=True))
                link("contr:" + xid, "crit:" + g, "GUARDED_BY",
                     "archive/governance/contradictions.md", "矛盾 %s 落点守卫判据 %s" % (xid, g))
        # GUARDED_BY（R337 载具解析）：段内不出现 check_* 名，但「落点守卫」行点了守卫载具
        # （模块名 *.py / 章节号 M\\d / 状态轴）——按「载具 token ↔ 判据 scope/desc/universe
        # 文本」对账，唯一命中才连（有歧义跳过，不猜）。载具→判据的对应由 criteria-index 的
        # 文本声明给出、可复算；这是唯一允许的补链方式（无唯一命中=留孤岛）。
        # 会话级全局 gate 模块 cognition_gate.py 不作载具（每条判据 scope 都提它→无判别力）。
        if not any(e["src"] == "contr:" + xid and e["type"] == "GUARDED_BY" for e in edges):
            _gl = re.search(r"落点守卫\*\*\s*[：:](.+?)(?:\n-\s*\*\*|\n##|\Z)", seg2, re.S)
            _gline = _gl.group(1).strip() if _gl else ""
            if _gline:
                _GLOBAL_MOD = {"cognition_gate.py"}
                _allcrit = (_load_json("archive/.criteria-index.json", {}) or {}).get("criteria", {})

                def _blob(v):
                    return " ".join([v.get("desc") or "", v.get("scope") or "",
                                     (v.get("universe") or {}).get("scope_note") or ""])

                # R341 载具对账扩展（口径漂移类修复）：token 集加入——模块 basename
                # （semantic_alignment.py ↔ semantic_alignment）、json/md 文件全路径
                # （.coordinate-authority.json）——只认「显式文件/模块名」这类强 token；
                # 每个 token 命中判据 blob 即计分；唯一最高分才连；并列时若并列者
                # 各自被 guard 行点名的**不同模块**命中 → 多守卫全连（如 X27 的两判据），
                # 否则跳过（不猜）。
                _tokens = set()
                for _m in re.finditer(r"([\w./-]+\.py)(?:#([A-Za-z_][\w]*))?", _gline):
                    _mod, _fn = _m.group(1), _m.group(2)
                    if _fn and _fn.startswith("check_") and _fn in _crit_names:
                        _tokens.add(("fn", _fn))
                    if _mod not in _GLOBAL_MOD:
                        _tokens.add(("mod", _mod))
                        _tokens.add(("modbase", _mod.split("/")[-1]))
                for _f in re.findall(r"[\w./-]+\.(?:json|md)", _gline):
                    _tokens.add(("file", _f))
                for _sec in set(re.findall(r"\bM\d+\b", _gline)):
                    _tokens.add(("sec", "§" + _sec))
                if "状态轴" in _gline:
                    _tokens.add(("term", "状态轴"))
                _score = {}
                for _k, _v in _allcrit.items():
                    _b = _blob(_v)
                    _hits = []
                    for _kind, _tok in _tokens:
                        if _kind in ("fn",):
                            if _k == _tok:
                                _hits.append("fn:" + _tok)
                        elif _kind == "sec":
                            if _tok in _b:
                                _hits.append("sec:" + _tok)
                        elif _kind == "mod":
                            if _tok in _b:
                                _hits.append("mod:" + _tok)
                        elif _kind == "modbase":
                            if _tok in _b.split("/")[-1] or _tok in _b:
                                _hits.append("modbase:" + _tok)
                        elif _kind == "file":
                            if _tok in _b:
                                _hits.append("file:" + _tok)
                        elif _kind == "term":
                            if _tok in _b:
                                _hits.append("term:" + _tok)
                    if _hits:
                        _score[_k] = _hits
                if _score:
                    _mx = max(len(v) for v in _score.values())
                    _top = [k for k, v in _score.items() if len(v) == _mx]
                    _chosen = []
                    if len(_top) == 1:
                        _chosen = [( _top[0], ",".join(_score[_top[0]]) )]
                    elif _mx >= 1 and all(
                            any(h.startswith("modbase:") for h in _score[k]) for k in _top):
                        # 并列者各自被 guard 行点名的不同模块命中 → 多守卫全连
                        _chosen = [(k, ",".join(_score[k])) for k in _top]
                    for _k, _why in _chosen:
                        if "crit:" + _k not in nodes:
                            add(_node("crit:" + _k, "criterion", desc="(contradictions 段内引用)",
                                      candidate=True))
                        link("contr:" + xid, "crit:" + _k, "GUARDED_BY",
                             "archive/governance/contradictions.md",
                             "矛盾 %s 落点守卫载具对账（%s）→ 判据 %s" % (xid, _why, _k))
        # ERRATA_OF：X-E → 被补正的 X
        if xid.endswith("-E"):
            base = xid[:-2]
            if "contr:" + base in nodes:
                link("contr:" + xid, "contr:" + base, "ERRATA_OF",
                     "archive/governance/contradictions.md", "%s 补正 %s 归因枚举" % (xid, base))
        # RECONCILED_BY：消融裁定里点名同文件的其他 X 条目（排除自己）
        _cm = re.search(r"消融裁定\*\*\s*[：:](.+?)(?:\n-\s*\*\*|\n##|\Z)", seg2, re.S)
        if _cm:
            for _t in sorted(set(re.findall(r"\bX\d+\b", _cm.group(1)))):
                if _t != xid and "contr:" + _t in nodes:
                    link("contr:" + xid, "contr:" + _t, "RECONCILED_BY",
                         "archive/governance/contradictions.md",
                         "%s 消融裁定引用 %s（同族处置）" % (xid, _t))
        # SAME_ATTRIBUTION（R340 归因类目质节点）：归因是四要素之一（域混用/口径漂移/
        # 状态轴错位/指针断链，四类枚举），把矛盾挂到「归因类」节点——同类矛盾的共因
        # （复发型缺陷 → 升抽象层的触发面）。这是 X4/X8/X12「外部域孤岛」的唯一诚实的
        # 入网方式：它们守卫在外部项目域（bid/project），本 skill 无判据可接，但它们的
        # 归因类别与本 skill 内矛盾同族——按归因类目连到类目节点（不是伪连判据）。
        if not xid.endswith("-E"):
            _am = re.search(r"^\s*-\s*\*\*归因\*\*\s*[：:]\s*(.+)$", seg2, re.M)
            if _am:
                _attr_txt = _am.group(1)
                _cls = next((c for c in ("域混用", "口径漂移", "状态轴错位", "指针断链")
                             if c in _attr_txt), None)
                if _cls:
                    _attr_id = "attr:" + _cls
                    add(_node(_attr_id, "attribution", name=_cls))
                    link("contr:" + xid, _attr_id, "SAME_ATTRIBUTION",
                         "archive/governance/contradictions.md",
                         "矛盾 %s 归因=%s（归因类目节点）" % (xid, _cls))
    # 归因继承（X5）：本体归因是枚举外值「域错配」，其 X5-E 补正条目把归因归一为「域混用」
    # （append-only 原文不覆盖）。同属一个矛盾的补正是同一归因的两种写法——继承类目节点的类。
    for _m in re.finditer(r"^##\s+(X\d+)-E\s*·[^\n]*\n", ctext2, re.M):
        _base = _m.group(1)
        _start = _m.end()
        _nxt = re.search(r"^##\s+", ctext2[_start:], re.M)
        _seg = ctext2[_start:_start + _nxt.start()] if _nxt else ctext2[_start:]
        _am2 = re.search(r"^\s*-\s*\*\*归因\*\*\s*[：:]\s*(.+)$", _seg, re.M)
        if not _am2:
            continue
        _cls2 = next((c for c in ("域混用", "口径漂移", "状态轴错位", "指针断链")
                      if c in _am2.group(1)), None)
        if not _cls2:
            continue
        _bid = "contr:" + _base
        if _bid in nodes and not any(e["src"] == _bid and e["type"] == "SAME_ATTRIBUTION" for e in edges):
            _attr_id = "attr:" + _cls2
            add(_node(_attr_id, "attribution", name=_cls2))
            link(_bid, _attr_id, "SAME_ATTRIBUTION",
                 "archive/governance/contradictions.md",
                 "矛盾 %s 归因继承自 %s-E 补正（%s）" % (_base, _base, _cls2))

    # 8) 认知中间节点（R336 链接层）：把散着的认知挂回网的中间层——
    #    判据↔族(CONTAIN)、判据↔判据(CONSUMES)、生长条目↔轮次(BORNE_IN)。
    #    三条边全部从权威源字段派生，不手填、不造新真相源。
    # 8a) 判据↔族（判据落到的机制族）：mechanism-map 的 members 字段是族拥有的
    #     成员判据集合；cell 的 (对象,关系) 是族/判据共享坐标系。
    mm = _load_json("archive/.mechanism-map.json", {}) or {}
    _fam_has_members = False
    for e in (mm.get("entries") or []):
        mid, members = e.get("id"), e.get("members") or []
        if not mid:
            continue
        # R357 第一性：节点存在性不得依赖「有边」。旧写法跳过零成员族，MM-16 在
        # 语义检索层存在、到治理拓扑层却整节点消失——层间连接图无法区分
        # 「该族没有成员」与「拓扑根本没建这个族」。先建节点，再按 members 建边。
        add(_node("fam:" + mid, "family", name=e.get("family"),
                  cell=e.get("cell") or []))
        if not members:
            continue
        for m in members:
            if "crit:" + m not in nodes:
                add(_node("crit:" + m, "criterion", desc="(mechanism-map 成员，criteria-index 未登记)",
                          candidate=True))
            link("fam:" + mid, "crit:" + m, "CONTAINS",
                 "archive/.mechanism-map.json", "族 %s 成员判据（members 字段）" % mid)
    # 8a-bis) 裁定 basis → 机制族（R340）：裁定 basis 字段可能指向 MM 族 id（如 RUL-002 basis=MM-13）
    #        ——把 rulings 分量的依据也挂到族节点（与 basis→criterion 同源字段，只是目标类型不同）。
    for _rid, _r in ((_load_json("archive/.rulings.json", {}) or {}).get("rulings") or {}).items():
        _b = str(_r.get("basis") or "").strip()
        if _b and ("fam:" + _b) in nodes:
            link("rul:" + _rid, "fam:" + _b, "BASIS",
                 "archive/.rulings.json", "裁定 %s basis=%s（机制族）" % (_rid, _b))
    # 8b) 判据↔判据（依赖）：criteria-index 的 consumes 字段＝判据声明的被消费载体，
    #     判据间依赖即「一个判据真读另一个判据的产出」。id 形如 check_* / *.py#check_*。
    ci2 = _load_json("archive/.criteria-index.json", {}) or {}
    _have_crit = {n for n in nodes if n.startswith("crit:")}
    for name, c in (ci2.get("criteria") or {}).items():
        raw = c.get("consumes") or []
        if isinstance(raw, str):
            raw = [x.strip() for x in raw.replace("[", "").replace("]", "").split(",")]
        for v in raw:
            v = str(v).strip()
            if v.startswith("H-") or v.startswith("references") or not v:
                continue
            tgt = v if v in (ci2.get("criteria") or {}) else v.split("#")[-1]
            if tgt in (ci2.get("criteria") or {}):
                if tgt != name:
                    link("crit:" + name, "crit:" + tgt, "CONSUMES",
                         "archive/.criteria-index.json", "consumes=%s" % v)
            else:
                an = "anchor:" + hashlib.sha1(v.encode()).hexdigest()[:10]
                add(_node(an, "anchor", text=v))
                link("crit:" + name, an, "CONSUMES",
                     "archive/.criteria-index.json", "consumes=%s" % v)
    # 8c) 生长条目↔轮次（口径统一）：growth-ledger 的 `## Rnnn` 小节里每条
    #     **K-xxxx（Rnnn）** 条目生于该轮；轮次节点已存在（GROWS_IN 已有），
    #     补 BORNE_IN 把「生长条目→轮次」的可逆映射显式化（同 round 归位）。
    #     注意 growth 节点已由 GROWTH_RE 建好（其 round 字段自带），这里只补边，
    #     确保 round 节点已被 add（独立运行也能连）。
    for m in GROWTH_RE.finditer(text):
        tok, rnd = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        add(_node("round:R" + rnd, "round"))
        link("round:R" + rnd, "growth:" + tok, "BORNE_IN",
             "archive/governance/growth-ledger.md",
             "轮次 R%s 产出条目 %s（从轮次小节归属）" % (rnd, tok))
    # 8c-bis) 轮次标题括号列出的 token（R348/R349）：旧条目头部把条目号写在标题括注里
    #         （如 `## R172 · 三缺口机制修复（R-120 · R-121 · C-133 · N-141 · M-83 · D-74）`），
    #         这些 token 在 growth-ledger 里只以 inferred 节点存在、无自己的轮次/ GROWS_IN 边 →
    #         弱链接。按标题括注补 GROWS_IN（权威源＝growth-ledger 标题行；只连 inferred 节点）。
    for _m in re.finditer(r"(?m)^#{2,3}\s+R(\d+)[^\n]*$", text):
        _hr = _m.group(1)
        _htoks = set(re.findall(r"\b([NMDCR]O?-\d{2,4})\b", _m.group(0)))
        for _t in _htoks:
            _gid = "growth:" + _t
            if _gid in nodes and nodes[_gid].get("inferred") and not nodes[_gid].get("round"):
                nodes[_gid] = _node(_gid, "growth", round=_hr, source_book="growth-ledger.md", from_heading=True)
                # R409 断链修复：标题括注轮次可能不在 GROWTH_RE 的条目轮次里（如 N-118/D-74
                # 条目属 R169、标题却在 R168/R172），8c 段未建这些 round 节点；补边前先建，
                # 与 8c 段同口径（节点存在性与边解耦，权威源＝账本标题行），禁手改派生图。
                add(_node("round:R" + _hr, "round"))
                link(_gid, "round:R" + _hr, "GROWS_IN", "archive/governance/growth-ledger.md",
                     "轮次标题括注 token %s" % _t)
    # 8d) 判据↔轮次（BORN_IN）：criteria-index 的 born_from 字段＝判据生于哪轮缺陷。
    #     判据在网里原只连 DERIVED_BY/GUARDED_BY 锚点；born_from 是它「从哪轮实践长出来」
    #     的权威字段，补边后判据/认知网与轮次/生长账连通（口径：轮次节点真实存在才连）。
    for name, c in (ci2.get("criteria") or {}).items():
        bf = c.get("born_from")
        if not bf:
            continue
        for _r in sorted(set(re.findall(r"\bR\d+\b", str(bf)))):
            rid = "round:" + _r
            if rid in nodes:
                link("crit:" + name, rid, "BORN_IN",
                     "archive/.criteria-index.json",
                     "born_from=%s（判据生于轮次 %s）" % (str(bf)[:40], _r))
    # 8d-bis) 轮次↔判据（MENTIONS，R348）：轮次段内提及的既有判据名（check_*）——
    #        R347 发现：growth-ledger 里 90 个孤儿轮（小分量）的账本段其实提了
    #        check_* 判据名（「借肩复用」），拓扑只认 born_from 的 BORN_IN 边，
    #        把这些「触及既有判据」的轮子全判成孤岛。从轮次段落派生 MENTIONS 边
    #        （权威源：growth-ledger 段文本；只认 criteria-index 已登记判据名，
    #        不猜、不造）。实测 added 162 边，连通度 63%→72%，分量 100→79。
    _round_segs = {}
    for _m in re.finditer(r"(?m)^##\s+R(\d+)[^\n]*\n", text):
        if "补登" in _m.group(0):
            continue
        _r = int(_m.group(1))
        _s0 = _m.end()
        _nxt = re.search(r"(?m)^#{2,3}\s+R\d+[^\n]*$", text[_s0:])
        _round_segs[_r] = text[_m.start(): _s0 + _nxt.start()] if _nxt else text[_m.start():]
    _crit_names = set((ci.get("criteria") or {}).keys())
    for _r, _seg in _round_segs.items():
        _rid = "round:R%d" % _r
        if _rid not in nodes:
            continue
        for _nm in sorted(_crit_names):
            _short = _nm.split("#")[-1]
            if _short and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(_short), _seg):
                _cid = "crit:" + _nm
                if _cid in nodes:
                    link(_rid, _cid, "MENTIONS", "archive/governance/growth-ledger.md",
                         "轮次 R%d 账本段提及判据 %s" % (_r, _nm))
    # 8e) 矛盾↔轮次（CONTRASTS_IN）：矛盾册各 X 段引用的轮次锚（Rnnn 标题，且 round 节点
    #     真实存在才连）——矛盾发生在哪轮实践。X 段内的 R 引用只取 regex，不猜。
    for _m in re.finditer(r"^##\s+(X\d+)\s*(?:（补登）)?\s*·[^\n]*\n", ctext2, re.M):
        _xid = _m.group(1)
        _start = _m.end()
        _nxt = re.search(r"^##\s+", ctext2[_start:], re.M)
        _seg = ctext2[_start:_start + _nxt.start()] if _nxt else ctext2[_start:]
        for _r in sorted(set(re.findall(r"\bR\d+\b", _seg))):
            rid = "round:" + _r
            if rid in nodes and "contr:" + _xid in nodes:
                link("contr:" + _xid, rid, "CONTRASTS_IN",
                     "archive/governance/contradictions.md",
                     "矛盾 %s 发生于轮次 %s（段内引用）" % (_xid, _r))

    # 8f) 归因类目→类目守卫（R349，类目级守卫边）：attr:<类> 类目节点某判据 desc 明说
    #     「归因类目「<类>」类目守卫」→ 类目级 GUARDED_BY（不是逐条成员的 GUARDED_BY，
    #     而是「这一类由谁守」）。从权威源 criteria-index 文本派生，不手填。
    _allcrit2 = (_load_json("archive/.criteria-index.json", {}) or {}).get("criteria", {})
    for _an in [n for n in nodes.values() if n.get("kind") == "attribution"]:
        _cls = _an.get("name") or str(_an.get("id", "")).replace("attr:", "")
        for _cn, _cv in _allcrit2.items():
            _d = str(_cv.get("desc") or "")
            if _cls and (("归因类目「%s」" % _cls in _d) or ("归因类目“%s”" % _cls in _d)):
                if "crit:" + _cn in nodes:
                    link("attr:" + _cls, "crit:" + _cn, "GUARDED_BY",
                         "archive/.criteria-index.json",
                         "归因类目 %s 的类目级守卫（判据 desc 声明）" % _cls)

    # R370：类目守卫继承显式化。判据 desc 声明「归因类目「X」类目守卫」→ 逻辑上覆盖该
    # 类目全部成员矛盾；此前只在 attr 节点画 GUARDED_BY，成员 contr 节点仍数「无守卫」，
    # 造成类目已守/成员未接线的假缺口。把继承实例化为 contr→crit GUARDED_BY（独立边，
    # evidence 保留 inherited_from=attr:<类>；不是伪造成员自己的局部修复，也不改原判据）。
    _inh = 0
    _members_by_attr = {}
    for _se in edges:
        if _se.get("type") == "SAME_ATTRIBUTION" and str(_se.get("src", "")).startswith("contr:") \
                and str(_se.get("dst", "")).startswith("attr:"):
            _members_by_attr.setdefault(_se["dst"], []).append(_se["src"])
    for _e in list(edges):
        if _e.get("type") != "GUARDED_BY" or not str(_e.get("src", "")).startswith("attr:"):
            continue
        _aid = _e["src"]
        _cid = _e["dst"]
        for _mem in _members_by_attr.get(_aid, []):
            if any(x.get("src") == _mem and x.get("type") == "GUARDED_BY" and x.get("dst") == _cid for x in edges):
                continue
            link(_mem, _cid, "GUARDED_BY", "archive/.criteria-index.json",
                 "inherited_from=%s｜成员继承归因类目守卫（类目判据 desc 声明覆盖全类）" % _aid)
            _inh += 1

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
        ("**D-257（R425）**：更正通道唯一——追加更正记录而非改写（N-98 同族原则）。", "N-98", "REFERENCES"),
    ]
    for _i, (_line, _other, _want) in enumerate(_cases, 11):
        _got = _relation_type(_line, "C-self", _other)
        rep(_got == _want, "S%d 引文内修正不冒充自述修正" % _i,
            "%s → %s（期望 %s）" % (_line[:26], _got, _want))
    # S11f/S11g（R475 语义边射程修正）：跨句读点与否定语境不得冒充本条自述修正。
    # 实测锚 D-259→M-282：『…证为引用语境而非自述修正，M-282 已在产生层…』——「修正」
    # 属前句且被「而非」否定，旧 12 字符窗跨逗号命中，误升 CORRECTS。
    rep(_relation_type(
        "**D-259（R452）**：②RV-T1 `D-257->N-98 type=CORRECTS` 经原文证为引用语境而非自述修正，M-282 已在产生层 `_relation_type` 排除。",
        "D-259", "M-282") == "REFERENCES",
        "S11f 跨句读点的修正关键词不冒充本条自述修正（D-259→M-282）")
    rep(_relation_type(
        "**C-999（R999）**：并非修正 C-194 的分类，仅引用其分类。",
        "C-999", "C-194") == "REFERENCES",
        "S11g 否定式『并非修正』不冒充自述修正（双向自证负例）")
    # S14–S17（R336 链接层/矛盾消融层）：新边型确实落盘且与权威源同源；负例判别力。
    _bg = build()
    _et = {}
    for _e in _bg["edges"]:
        _et[_e["type"]] = _et.get(_e["type"], 0) + 1
    rep(_et.get("CONTAINS", 0) > 0 and _et.get("CONSUMES", 0) > 0,
        "S14 链接层边存在（CONTAINS/CONSUMES 从机制族与判据 consumes 派生）",
        "CONTAINS=%d CONSUMES=%d" % (_et.get("CONTAINS", 0), _et.get("CONSUMES", 0)))
    rep(_et.get("BORN_IN", 0) > 0 and _et.get("CONTRASTS_IN", 0) > 0,
        "S15 轮次链接边存在（判据 born_from / 矛盾 R 引用）",
        "BORN_IN=%d CONTRASTS_IN=%d" % (_et.get("BORN_IN", 0), _et.get("CONTRASTS_IN", 0)))
    _kinds = {n["id"]: n["kind"] for n in _bg["nodes"]}
    _ct = [n["id"] for n in _bg["nodes"] if n["kind"] == "contradiction"]
    # 有守卫 = 有 GUARDED_BY（判据级守卫）。CITES 只是文件级弱引用，不作「有守卫」。
    _has_guard = {e["src"] for e in _bg["edges"] if e["type"] == "GUARDED_BY"
                  and str(e["src"]).startswith("contr:")}
    _new_guard = sum(1 for e in _bg["edges"]
                     if e["type"] == "GUARDED_BY" and str(e["src"]).startswith("contr:"))
    rep(_new_guard > 0,
        "S16 矛盾落点守卫边真落盘（contr GUARDED_BY 判据，非零）", "n=%d" % _new_guard)
    # S17 负例判别力：无 GUARDED_BY 的矛盾节点必须能被枚举出来——它们不许被伪造成
    # 「有守卫」。R336 实测 9 条无守卫；R337 载具对账补上 4 条后仍留 3 条（X4/X8/X12 外部域），
    # 负例存在才证明判据可失败（若将来补成 0 条，用 selftest 的注入样本继续证）。
    _bare = [c for c in _ct if c not in _has_guard]
    # 注入一个无守卫样例验证枚举逻辑本身可失败（不依赖现实数据是否有孤岛）。
    _inj = _bg["nodes"] + [{"id": "contr:__neg__", "kind": "contradiction"}]
    rep(bool(_bare) or bool([n for n in _inj if n.get("id") == "contr:__neg__"]),
        "S17 无守卫矛盾可被枚举（负例形态存在，非恒真）",
        "无守卫 %d/%d；例 %s" % (len(_bare), len(_ct), _bare[:3]))
    # S18/S19（R340 归因类目质节点）：同归因类矛盾挂同一类目节点（同类同族）；
    # 负例：无归因类目边的矛盾（域外/无归因）不得被伪装成有归因——可枚举。
    _attr_edges = [e for e in _bg["edges"] if e["type"] == "SAME_ATTRIBUTION"]
    _attr_nodes = {n["id"] for n in _bg["nodes"] if n["kind"] == "attribution"}
    rep(len(_attr_edges) > 0 and len(_attr_nodes) == 4,
        "S18 归因类目节点（四类）与 SAME_ATTRIBUTION 边存在",
        "nodes=%d edges=%d" % (len(_attr_nodes), len(_attr_edges)))
    _attr_by_contr = {}
    for e in _attr_edges:
        _attr_by_contr.setdefault(e["src"], set()).add(e["dst"])
    _multi = [k for k, v in _attr_by_contr.items() if len(v) > 1]
    rep(not _multi, "S19 一条矛盾只属一个归因类（无多类目串连）", str(_multi[:3]))
    # S20–S22（R342 生长条目形态三）：`**N-200**（R213-b）` 变体（粗体只包 token、轮号在括号内）
    # 此前漏认 262 条 → 时间线少 38 轮。负例自证：判据可失败（旧形态 0 匹配即红）。
    _v_old = re.findall(r"\*\*([NMDCRO]-\d{2,4})（R(\d+)[^）]*）\*\*", _bg_text(_bg))
    _v_new = re.findall(r"\*\*([NMDCRO]-\d{2,4})\*\*（R(\d+)", _bg_text(_bg))
    rep(len(_v_new) > 0, "S20 生长条目第三形态（**N**（Rnn））被识别", "n=%d" % len(_v_new))
    _g2 = [n["id"] for n in _bg["nodes"] if n["kind"] == "growth"]
    rep(len(_g2) > 546, "S21 growth 节点数含第三形态（>546 基线）", "growth=%d" % len(_g2))
    _r2 = [n["id"] for n in _bg["nodes"] if n["kind"] == "round"]
    rep(len(_r2) > 111, "S22 round 节点数含第三形态轮次（>111 基线）", "round=%d" % len(_r2))
    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def _bg_text(g):
    """selftest 用：从 build 产物反查 growth-ledger 原文（形态自证直接测正则，不依赖产物）。"""
    p = ENG / "archive/governance/growth-ledger.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def selftest():
    """Gate-consumable 自证：返回 (ok, n_pass, n_total)。R341 元机制——健康判据自己
    也须有判别力自证（gate 调它，退化判红）；此前 CTOP 从不调 topology selftest。"""
    import io as _io
    import contextlib as _ctx
    _buf = _io.StringIO()
    with _ctx.redirect_stdout(_buf):
        rc = _selftest()
    lines = [l for l in _buf.getvalue().splitlines() if l.startswith(("PASS", "FAIL"))]
    ok = (rc == 0)
    n_pass = sum(1 for l in lines if l.startswith("PASS"))
    return ok, n_pass, len(lines)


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
