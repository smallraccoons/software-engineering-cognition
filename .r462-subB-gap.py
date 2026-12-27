# -*- coding: utf-8 -*-
"""R462 subB 只读缺口分析：不写任何文件，只读权威源并复算。"""
import json, re, os, sys
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.abspath(__file__))

def load(rel):
    p = os.path.join(ROOT, rel)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

lat = load("archive/.abstraction-lattice.json")
reflow = load("archive/.dimension-reflow.json")
idx = load("archive/.criteria-index.json") or {}

nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
lvl = {nid: n.get("level") for nid, n in nodes.items()}
print("== 基础读数 ==")
print("nodes=%d edges=%d" % (len(nodes), len(edges)))

# --- 1. 复算贯通 ---
adj = defaultdict(set)
for e in edges:
    s, d = e.get("src"), e.get("dst")
    if s in nodes and d in nodes and s != d:
        adj[s].add(d); adj[d].add(s)
mothers = [nid for nid in nodes if lvl[nid] == "MOTHER_RULE"]
reach = set(mothers)
q = deque(mothers)
while q:
    c = q.popleft()
    for nb in adj.get(c, ()):
        if nb not in reach:
            reach.add(nb); q.append(nb)
h_nodes = set()
for e in edges:
    s, d = e.get("src"), e.get("dst")
    if s in nodes and d in nodes and lvl.get(s) and lvl.get(s) == lvl.get(d):
        h_nodes.add(s); h_nodes.add(d)
pen = len(reach & h_nodes) / len(nodes)
print("MOTHER_RULE=%d reach=%d h_nodes=%d penetration=%.3f (存 %s)" % (
    len(mothers), len(reach), len(h_nodes), pen,
    (lat.get("hunger") or {}).get("penetration")))
gap = [nid for nid in nodes if nid not in (reach & h_nodes)]
print("未贯通节点=%d" % len(gap))

def prefix(nid):
    return nid.split(":", 1)[0] if ":" in nid else "(noprefix)"
by_pref = defaultdict(list)
for nid in gap:
    by_pref[prefix(nid)].append(nid)
print("-- 缺口按前缀 --")
for k in sorted(by_pref, key=lambda k: -len(by_pref[k])):
    print("  %-8s %d" % (k, len(by_pref[k])))

# 缺口三分：不可达顶 / 有同层边但不可达 / 可达但无同层边
unreach = [nid for nid in gap if nid not in reach]
reach_noh = [nid for nid in gap if nid in reach]
print("缺口分解: 不可达顶=%d, 可达但无同层边=%d" % (len(unreach), len(reach_noh)))
up = defaultdict(list); rn = defaultdict(list)
for nid in unreach: up[prefix(nid)].append(nid)
for nid in reach_noh: rn[prefix(nid)].append(nid)
print("  不可达顶 by prefix:", {k: len(v) for k, v in sorted(up.items(), key=lambda x: -len(x[1]))})
print("  可达无横边 by prefix:", {k: len(v) for k, v in sorted(rn.items(), key=lambda x: -len(x[1]))})

# --- 2. LEDGER 缺口 → 轮次归属 ---
contain = defaultdict(list)   # ROUND -> LEDGER children
for e in edges:
    if e.get("relation") == "CONTAIN" and str(e.get("src","")).startswith("ROUND:") \
       and str(e.get("dst","")).startswith("LEDGER:"):
        contain[e["src"]].append(e["dst"])
led_gap = sorted(by_pref.get("LEDGER", []))
led_round = defaultdict(list)
for r, kids in contain.items():
    for k in kids:
        led_round[r].append(k)
print("\n== LEDGER 缺口(%d) 轮次归属 ==" % len(led_gap))
led_by_round = defaultdict(int)
for nid in led_gap:
    # find its ROUND parent
    par = None
    for r, kids in contain.items():
        if nid in kids: par = r; break
    led_by_round[par] += 1
for r in sorted(led_by_round, key=lambda x: (x is None, x)):
    print("  %-14s %d 条" % (r, led_by_round[r]))

# --- 3. 连通分量（无向全图） ---
comp = {}
cid = 0
comps = []
for nid in nodes:
    if nid in comp: continue
    stack = [nid]; comp[nid] = cid; members = []
    while stack:
        x = stack.pop(); members.append(x)
        for y in adj.get(x, ()):
            if y not in comp:
                comp[y] = cid; stack.append(y)
    comps.append(members)
    cid += 1
print("\n== 连通分量：总=%d ==" % len(comps))
# 含缺口节点的独立分量（不含任何可达节点的）
iso_gap_comps = []
for i, mem in enumerate(comps):
    if any(m in set(gap) for m in mem):
        has_reach = any(m in reach for m in mem)
        iso_gap_comps.append((i, mem, has_reach))
print("含缺口节点的分量数=%d" % len(iso_gap_comps))
for i, mem, hr in iso_gap_comps:
    if len(mem) <= 60 or not hr:
        ps = defaultdict(int)
        for m in mem: ps[prefix(m)] += 1
        print("  comp#%d size=%d 达顶=%s 构成=%s" % (i, len(mem), hr, dict(ps)))
        if len(mem) <= 25:
            print("     成员:", sorted(mem))
    else:
        print("  comp#%d size=%d 达顶=%s (大分量,略)" % (i, len(mem), hr))

# 58 LEDGER 是否同一分量？
led_comps = set(comp.get(n) for n in led_gap)
print("LEDGER 缺口所在分量集合:", sorted(led_comps))
for c in sorted(led_comps):
    mem = comps[c]
    rounds_in = sorted(set(m for m in mem if m.startswith("ROUND:")))
    print("  comp#%d: ROUND节点=%s, LEDGER=%d, 其他=%s" % (
        c, rounds_in,
        sum(1 for m in mem if m.startswith("LEDGER:")),
        sorted(set(prefix(m) for m in mem if not m.startswith(("LEDGER:","ROUND:"))))))

# --- 4. ROUND 节点全景：8 个被引用轮 + 15 个未引用轮 ---
rid = lambda i: int("".join(ch for ch in i.split(":",1)[1] if ch.isdigit()) or 0)
rounds = sorted((i for i in nodes if i.startswith("ROUND:")), key=rid)
rset = set(rounds)
print("\n== ROUND 节点全景（%d 个）==" % len(rounds))
print("全部:", [i.split(":")[1] for i in rounds])
# derived_by 引用的轮
ref_rounds = {}
for cid_, c in (idx.get("criteria") or {}).items():
    if not isinstance(c, dict): continue
    src = c.get("derived_by")
    if isinstance(src, dict): src = src.get("by") or src.get("round")
    m = re.search(r"R(\d+)", str(src or ""))
    if m: ref_rounds.setdefault(int(m.group(1)), []).append(cid_)
print("derived_by 引用轮（有格节点的）:", sorted(r for r in ref_rounds if "ROUND:R%d" % r in rset))
print("derived_by 引用轮（无格节点）:", sorted(r for r in ref_rounds if "ROUND:R%d" % r not in rset))

# 8 个被引用却横向缺口的轮：验证邻接断裂
eight = ["R33","R37","R51","R164","R166","R182","R189","R210"]
print("\n== 8 个被引用轮的邻接检查 ==")
for t in eight:
    n = "ROUND:" + t
    num = int(t[1:])
    if n not in nodes:
        print("  %s: 节点不存在!" % t); continue
    # 在 rounds 序列中的前后邻居
    pos = rounds.index(n)
    prev_n = rounds[pos-1] if pos > 0 else None
    next_n = rounds[pos+1] if pos < len(rounds)-1 else None
    # 该节点是否有同层 ORDER 边
    same_lvl = [e for e in edges if lvl.get(e.get("src"))==lvl.get(e.get("dst")) and lvl.get(e.get("src"))=="FAMILY"
                and (e.get("src")==n or e.get("dst")==n)]
    prov = [e for e in edges if e.get("src")==n and e.get("relation")=="ORDER"
            and str(e.get("dst","")).startswith("CRIT:")]
    print("  %s: 在节点序列中的前邻=%s(差%s) 后邻=%s(差%s) 同层边=%d 溯源边(→CRIT)=%d 引用判据=%s" % (
        t, prev_n.split(":")[1] if prev_n else None,
        (rid(prev_n)-num) if prev_n else None,
        next_n.split(":")[1] if next_n else None,
        (rid(next_n)-num) if next_n else None,
        len(same_lvl), len(prov), ref_rounds.get(num, [])[:3]))

# 15 个未引用轮（LEDGER 锚轮，排除已在主分量的 R371）
unref = sorted(led_by_round.keys(), key=rid)
print("\n== LEDGER 锚轮（%d 个）邻接检查 ==" % len(unref))
for n in sorted(unref, key=rid):
    num = rid(n)
    pos = rounds.index(n)
    prev_n = rounds[pos-1] if pos > 0 else None
    next_n = rounds[pos+1] if pos < len(rounds)-1 else None
    same_lvl = [e for e in edges if lvl.get(e.get("src"))==lvl.get(e.get("dst"))=="FAMILY"
                and (e.get("src")==n or e.get("dst")==n)]
    prov = [e for e in edges if e.get("src")==n and e.get("relation")=="ORDER"
            and str(e.get("dst","")).startswith("CRIT:")]
    print("  %s: 前邻=%s(差%s) 后邻=%s(差%s) 同层ORDER边=%d 溯源边=%d" % (
        n, prev_n.split(":")[1] if prev_n else None,
        (rid(prev_n)-num) if prev_n else None,
        next_n.split(":")[1] if next_n else None,
        (rid(next_n)-num) if next_n else None,
        len(same_lvl), len(prov)))

# --- 5. CRIT 横向：格中是否已有 CRIT-CRIT 边 ---
cc = [e for e in edges if str(e.get("src","")).startswith("CRIT:") and str(e.get("dst","")).startswith("CRIT:")]
print("\n== 格中 CRIT→CRIT 边（全部关系）=%d ==" % len(cc))
for e in cc[:20]:
    print("  %s -%s-> %s | ev=%s" % (e["src"], e.get("relation"), e["dst"],
          json.dumps(e.get("evidence"), ensure_ascii=False)[:100]))

# --- 6. criteria-index 字段全景（找 grounded 横向源）---
crit = idx.get("criteria") or {}
print("\n== criteria-index：判据数=%d ==" % len(crit))
field_count = defaultdict(int)
sample = {}
for cid_, c in crit.items():
    if not isinstance(c, dict): continue
    for k in c:
        field_count[k] += 1
        if k not in sample: sample[k] = (cid_, c[k])
print("字段频次:", dict(sorted(field_count.items(), key=lambda x:-x[1])))
for k, (cid_, v) in sorted(sample.items()):
    print("  样例 %s[%s] = %s" % (k, cid_, json.dumps(v, ensure_ascii=False)[:160]))

# --- 7. reflow 中 LEDGER 节点的 ORDER 边（同轮内）---
led_order = [e for e in edges if str(e.get("src","")).startswith("LEDGER:") and str(e.get("dst","")).startswith("LEDGER:")]
print("\n== LEDGER→LEDGER ORDER 边=%d（同轮内时序）==" % len(led_order))
# 每轮 LEDGER 数
print("reflow ORDER source:", json.dumps((reflow.get("sources") or {}).get("ORDER"), ensure_ascii=False))

# --- 8. CRIT 全景与 165 缺口的边清单 ---
crit_all = [nid for nid in nodes if nid.startswith("CRIT:")]
crit_gap = set(by_pref.get("CRIT", []))
crit_h = [nid for nid in crit_all if nid in h_nodes]
print("\n== CRIT 全景：总数=%d 有同层边=%d 缺口=%d ==" % (len(crit_all), len(crit_h), len(crit_gap)))
print("有同层边的 CRIT 样例:", crit_h[:10])
# 165 缺口 CRIT 的边类型盘点
ecount = defaultdict(int)
for nid in list(crit_gap)[:999]:
    for e in edges:
        if e.get("src") == nid or e.get("dst") == nid:
            ecount[e.get("relation")] += 1
print("165 缺口 CRIT 的所有边按关系:", dict(ecount))
# 抽样：缺口 CRIT 的边端点形态
deg0 = [nid for nid in crit_gap if nid not in adj]
print("完全无边度的缺口 CRIT:", len(deg0), deg0[:10])

# --- 9. criteria-index 字段全景 ---
crit_idx = idx.get("criteria") or {}
print("\n== criteria-index：判据数=%d ==" % len(crit_idx))
field_count = defaultdict(int)
sample = {}
for cid_, c in crit_idx.items():
    if not isinstance(c, dict): continue
    for k in c:
        field_count[k] += 1
        if k not in sample: sample[k] = (cid_, c[k])
print("字段频次:", dict(sorted(field_count.items(), key=lambda x: -x[1])))
for k, (cid_, v) in sorted(sample.items()):
    print("  样例 %s[%s] = %s" % (k, cid_, json.dumps(v, ensure_ascii=False)[:200]))

# 9b. 显式跨判据引用扫描：consumes/method_by/guard_by/related 值里命中其他判据 id
cross = []
for cid_, c in crit_idx.items():
    if not isinstance(c, dict): continue
    for fld in ("consumes", "method_by", "guard_by", "related", "related_criteria", "cross", "links"):
        v = c.get(fld)
        if v is None: continue
        s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
        for other in crit_idx:
            if other != cid_ and re.search(r"(?<![A-Za-z0-9_])" + re.escape(other) + r"(?![A-Za-z0-9_])", s):
                cross.append((cid_, fld, other))
print("显式跨判据引用（字段值命中其他判据 id）=%d" % len(cross))
for row in cross[:30]:
    print("  ", row)

# --- 10. mechanism-map：族成员共现 ---
mm = load("archive/.mechanism-map.json") or {}
print("\n== mechanism-map 条目=%d ==" % len(mm.get("entries") or []))
for e in (mm.get("entries") or []):
    mem = [m for m in (e.get("members") or []) if ("CRIT:" + str(m)) in nodes]
    if len(mem) >= 2:
        print("  %s family=%s 成员在格中=%s" % (e.get("id"), str(e.get("family"))[:30], mem))

# --- 11. 台账文本挖掘：8 轮的显式跨轮引用 ---
led_text = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()
print("\n== 台账显式跨轮引用（8 轮条目内文提到的其他轮号）==")
for t in eight:
    num = t[1:]
    # 抓该轮所有锚条目行
    pat = r"(?m)^\*\*[^*\n]*（R%s）[^*\n]*\*\*.*$" % num
    lines = re.findall(pat, led_text)
    mentions = set()
    for ln in lines:
        for m in re.finditer(r"(?<![R\d])(R\d{1,3})(?!\d)", ln):
            if m.group(1) != "R" + num:
                mentions.add(m.group(1))
    print("  %s: 条目数=%d 内文显式提到轮号=%s" % (t, len(lines), sorted(mentions, key=lambda x: int(x[1:]))[:12]))

# 11b. 相邻轮在台账中的存在形态：锚/标题
print("\n== 8 轮的数值相邻轮在台账中的形态 ==")
for t in eight:
    num = int(t[1:])
    for nb in (num - 1, num + 1):
        nb_s = "R%d" % nb
        has_anchor = bool(re.search(r"（%s）" % nb_s, led_text))
        has_h2 = bool(re.search(r"(?m)^##\s*%s\b" % nb_s, led_text))
        has_h3 = bool(re.search(r"(?m)^###\s*%s\b" % nb_s, led_text))
        in_lat = ("ROUND:" + nb_s) in nodes
        if has_anchor or has_h2 or has_h3 or in_lat:
            print("  %s±1=%s: 锚=%s h2标题=%s h3标题=%s 格节点=%s" % (t, nb_s, has_anchor, has_h2, has_h3, in_lat))

# --- 12. 11 个被引用但无格节点的轮：为何无节点 ---
print("\n== 被 derived_by 引用但无格节点的轮 ==")
nodeless = [156, 158, 159, 160, 163, 178, 179, 180, 184, 413, 448]
for rn in nodeless:
    has_anchor = bool(re.search(r"（R%d）" % rn, led_text))
    has_h2 = bool(re.search(r"(?m)^##\s*R%d\b" % rn, led_text))
    has_h3 = bool(re.search(r"(?m)^###\s*R%d\b" % rn, led_text))
    print("  R%d: 锚=%s h2=%s h3=%s 被引用判据=%s" % (rn, has_anchor, has_h2, has_h3,
          ref_rounds.get(rn, [])[:4]))

# --- 13. 8 轮与 15 锚轮的 ROUND 节点出身（reflow vs r458 判据）---
print("\n== ROUND 节点出身核查 ==")
reflow_rounds = set(n["id"] for n in (reflow.get("nodes") or []) if str(n.get("id","")).startswith("ROUND:"))
print("reflow 产 ROUND 节点数=%d; 格中 ROUND=%d; r458 补的=%s" % (
    len(reflow_rounds), len(rounds),
    sorted(set(r.split(":")[1] for r in rounds if r.split(":")[1] not in reflow_rounds), key=rid)))
# 8 轮中哪些有台账锚（reflow 路径）
for t in eight:
    num = t[1:]
    has_anchor = bool(re.search(r"（R%s）" % num, led_text))
    has_h2 = bool(re.search(r"(?m)^##\s*%s\b" % t, led_text))
    print("  %s: 台账锚=%s h2标题=%s → 出身=%s" % (
        t, has_anchor, has_h2,
        "reflow(锚)" if has_anchor else ("r458(引用+h2)" if (has_h2 and int(num) in ref_rounds) else "??")))
