# -*- coding: utf-8 -*-
"""R462 subB 深挖第二轮：出身/严格锚/顶点/META/跨轮引用/实践文档。只读。"""
import json, re, os
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.abspath(__file__))
def load(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

lat = load("archive/.abstraction-lattice.json")
reflow = load("archive/.dimension-reflow.json")
idx = load("archive/.criteria-index.json") or {}
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
lvl = {nid: n.get("level") for nid, n in nodes.items()}
rid = lambda i: int("".join(ch for ch in str(i).split(":",1)[1] if ch.isdigit()) or 0)

# 1. 缺口集复算
adj = defaultdict(set)
for e in edges:
    s, d = e.get("src"), e.get("dst")
    if s in nodes and d in nodes and s != d:
        adj[s].add(d); adj[d].add(s)
mothers = [nid for nid in nodes if lvl[nid] == "MOTHER_RULE"]
mset = set(mothers)
reach = set(mothers); q = deque(mothers)
while q:
    c = q.popleft()
    for nb in adj.get(c, ()):
        if nb not in reach: reach.add(nb); q.append(nb)
h_nodes = set()
for e in edges:
    s, d = e.get("src"), e.get("dst")
    if s in nodes and d in nodes and lvl.get(s) and lvl.get(s) == lvl.get(d):
        h_nodes.add(s); h_nodes.add(d)
gap = set(nid for nid in nodes if nid not in (reach & h_nodes))

# 2. META 缺口 == 顶节点集？
meta_gap = set(n for n in gap if n.startswith("META:"))
dec_gap = set(n for n in gap if n.startswith("DEC:"))
print("META: 缺口=%d, 格中 META: 节点=%d" % (len(meta_gap), sum(1 for n in nodes if n.startswith("META:"))))
print("DEC: 缺口=%d, 格中 DEC: 节点=%d" % (len(dec_gap), sum(1 for n in nodes if n.startswith("DEC:"))))
print("缺口 META 是否==MOTHER_RULE 集:", meta_gap | dec_gap == mset, "| MOTHER_RULE=%d" % len(mset))
print("MOTHER_RULE 节点清单:", sorted(mset))
print("MOTHER_RULE 间同层边:", [ (e['src'],e['dst'],e.get('relation')) for e in edges
      if e.get('src') in mset and e.get('dst') in mset ])

# 3. 缺口节点层级分布
lv = defaultdict(int)
for n in gap: lv[(n.split(":")[0], lvl[n])] += 1
print("缺口(前缀,层级)分布:", dict(sorted(lv.items())))

# 4. FAMILY:MM 节点存在性 + CONTAIN 边
fam_mm = [n for n in nodes if n.startswith("FAMILY:MM")]
print("\nFAMILY:MM* 节点=%d" % len(fam_mm), sorted(fam_mm)[:25])
fam_contain = defaultdict(list)
for e in edges:
    if str(e.get("src","")).startswith("FAMILY:") and e.get("relation") == "CONTAIN":
        fam_contain[e["src"]].append((e["dst"], e.get("evidence")))
for f in sorted(fam_mm):
    kids = fam_contain.get(f, [])
    print("  %s CONTAIN→%d: %s" % (f, len(kids), [k[0] for k in kids][:6]))

# 5. CO_CARRIED / EQUIV 边
eq = [e for e in edges if e.get("relation") == "EQUIV"]
print("\nEQUIV 边=%d" % len(eq))
for e in eq[:15]:
    print("  %s ⇔ %s | %s | ev=%s" % (e["src"], e["dst"],
          json.dumps(e.get("evidence"), ensure_ascii=False)[:80],
          str(e.get("granularity_bridge",""))[:60]))
cc = [e for e in edges if "CO_CARRIED" in json.dumps(e.get("evidence") or {}, ensure_ascii=False) or "CO_CARRIED" in str(e.get("granularity_bridge",""))]
print("CO_CARRIED 痕迹边=%d" % len(cc))

# 6. 8 轮 ROUND 节点出身：严格锚（dimension_reflow 正则）vs h2 标题 vs derived_by 引用
led = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()
anchor_rounds = set()
for kind, num, rnd in re.findall(r"(?m)^\*\*([NMDCR])-(\d+)（R(\d+)）", led):
    anchor_rounds.add(int(rnd))
h2_rounds = set(int(m) for m in re.findall(r"(?m)^##\s*R(\d+)", led))
h3_rounds = set(int(m) for m in re.findall(r"(?m)^###\s*R(\d+)", led))
ref_rounds = set()
for cid_, c in (idx.get("criteria") or {}).items():
    if not isinstance(c, dict): continue
    src = c.get("derived_by")
    if isinstance(src, dict): src = src.get("by") or src.get("round")
    m = re.search(r"R(\d+)", str(src or ""))
    if m: ref_rounds.add(int(m.group(1)))
reflow_rounds = set(int("".join(ch for ch in str(n.get("id","")) .split(":",1)[1] if ch.isdigit()) or 0)
                    for n in (reflow.get("nodes") or []) if str(n.get("id","")).startswith("ROUND:"))

print("\n== 轮次存在形态总表 ==")
print("严格锚轮=%d h2标题轮=%d h3标题轮=%d derived_by引用轮=%d reflow造轮=%d 格ROUND=%d" % (
    len(anchor_rounds), len(h2_rounds), len(h3_rounds), len(ref_rounds), len(reflow_rounds),
    sum(1 for n in nodes if n.startswith("ROUND:"))))
eight = [33, 37, 51, 164, 166, 182, 189, 210]
fifteen = [228,229,230,231,232,233,234,235,256,258,260,261,262,264,330]
print("\n8 被引用轮: 轮 | 严格锚 | h2 | h3 | derived_by引用 | 格节点 | 出身")
for t in eight:
    in_lat = ("ROUND:R%d" % t) in nodes
    origin = "reflow锚" if t in reflow_rounds else ("r458(引用∧h2)" if (t in ref_rounds and t in h2_rounds) else "?")
    print("  R%-4d 锚=%-5s h2=%-5s h3=%-5s 引用=%-5s 节点=%-5s %s" % (
        t, t in anchor_rounds, t in h2_rounds, t in h3_rounds, t in ref_rounds, in_lat, origin))
print("\n15 锚轮: 轮 | 严格锚 | h2 | h3 | derived_by引用 | 格节点")
for t in fifteen:
    print("  R%-4d 锚=%-5s h2=%-5s h3=%-5s 引用=%-5s 节点=%s" % (
        t, t in anchor_rounds, t in h2_rounds, t in h3_rounds, t in ref_rounds,
        ("ROUND:R%d" % t) in nodes))

# 7. 严格锚验证：R156/178/179/180/181/183/184/190/209/211 的锚形态
print("\n== 疑似锚轮的严格锚核查 ==")
for t in [156,178,179,180,181,183,184,190,209,211,236,255,257,259,263,265,329,331,227,225]:
    strict = re.findall(r"(?m)^\*\*([NMDCR])-(\d+)（R%d）" % t, led)
    loose = len(re.findall(r"（R%d）" % t, led))
    print("  R%-4d 严格锚条目=%d 宽松匹配=%d h2=%s h3=%s" % (
        t, len(strict), loose, t in h2_rounds, t in h3_rounds))

# 8. 15 锚轮条目内的显式跨轮引用（严格锚条目内文）
print("\n== 15 锚轮：台账锚条目内文显式提到的其他轮号 ==")
for t in fifteen:
    lines = re.findall(r"(?m)^\*\*[^*\n]*（R%d）[^*\n]*\*\*.*$" % t, led)
    mentions = defaultdict(int)
    for ln in lines:
        for m in re.finditer(r"(?<![R\d])(R\d{1,3})(?!\d)", ln):
            if int(m.group(1)[1:]) != t:
                mentions[m.group(1)] += 1
    if mentions:
        detail = []
        for rn, cnt in sorted(mentions.items(), key=lambda x: int(x[0][1:])):
            has_node = rn in nodes
            detail.append("%s%s" % (rn, "(有节点)" if has_node else ""))
        print("  R%d: %s" % (t, " ".join(detail)))
    else:
        print("  R%d: 无跨轮提及（条目数=%d）" % (t, len(lines)))

# 9. R330 轮 LEDGER 条目内容抽样（找 grounded 关联）
print("\n== R330 条目首行抽样 ==")
for ln in re.findall(r"(?m)^\*\*[^*\n]*（R330）[^*\n]*\*\*.*$", led):
    print("  ", ln[:180])