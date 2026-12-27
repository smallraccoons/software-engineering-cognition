# -*- coding: utf-8 -*-
# R462 只读缺口分析：量化 structural_penetration 缺口节点＋根源线索（不写格·不造边）
import json, re, io
from collections import defaultdict, deque

def load(p):
    with io.open(p, encoding='utf-8') as f:
        return json.load(f)

d = load('archive/.abstraction-lattice.json')
nodes_list = d['nodes']
edges = d['edges']
nodes = {n['id']: n for n in nodes_list}
lvl = {nid: n.get('level') for nid, n in nodes.items()}

# id 前缀分布（节点类型）
pref = defaultdict(int)
for nid in nodes:
    pref[nid.split(':', 1)[0] if ':' in nid else '(noprefix)'] += 1
print("id prefix dist:", dict(sorted(pref.items(), key=lambda x: -x[1])))
print("level dist:", dict(sorted((( k, sum(1 for v in lvl.values() if v==k)) for k in set(lvl.values())), key=lambda x:-x[1])))
print()

adj = defaultdict(set)
for e in edges:
    adj[e['src']].add(e['dst'])
    adj[e['dst']].add(e['src'])

mother_ids = [nid for nid in nodes if lvl[nid] == 'MOTHER_RULE']
reach = set(mother_ids)
pq = deque(mother_ids)
while pq:
    c = pq.popleft()
    for nb in adj.get(c, ()):
        if nb not in reach:
            reach.add(nb); pq.append(nb)

non_apex = [nid for nid in nodes if lvl[nid] != 'MOTHER_RULE']
vert_gap = [nid for nid in non_apex if nid not in reach]

h_nodes = set()
for e in edges:
    if lvl.get(e['src']) and lvl.get(e['src']) == lvl.get(e['dst']):
        h_nodes.add(e['src']); h_nodes.add(e['dst'])
horiz_gap = [nid for nid in nodes if nid not in h_nodes]

pen = reach & h_nodes
pen_gap = [nid for nid in nodes if nid not in pen]

def by_level(ids):
    g = defaultdict(int)
    for nid in ids:
        g[lvl[nid]] += 1
    return dict(sorted(g.items(), key=lambda x: -x[1]))

def by_prefix(ids):
    g = defaultdict(int)
    for nid in ids:
        g[nid.split(':', 1)[0] if ':' in nid else '(noprefix)'] += 1
    return dict(sorted(g.items(), key=lambda x: -x[1]))

print("nodes=%d edges=%d mothers=%d" % (len(nodes), len(edges), len(mother_ids)))
print("vertical=%.3f horizontal=%.3f penetration=%.3f" % (
    len(reach & set(non_apex))/len(non_apex), len(h_nodes)/len(nodes), len(pen)/len(nodes)))
print()
print("VERT gap by level:", by_level(vert_gap), "total", len(vert_gap))
print("VERT gap by prefix:", by_prefix(vert_gap))
print("HORZ gap by level:", by_level(horiz_gap), "total", len(horiz_gap))
print("HORZ gap by prefix:", by_prefix(horiz_gap))
print("PEN gap by level:", by_level(pen_gap), "total", len(pen_gap))
print("PEN gap by prefix:", by_prefix(pen_gap))
print()

def rnum(nid):
    return int(''.join(ch for ch in nid if ch.isdigit()) or 0)

round_gap = sorted([nid for nid in pen_gap if nid.startswith('ROUND:')], key=rnum)
print("ROUND pen_gap (%d):" % len(round_gap), [r.split(':', 1)[1] for r in round_gap])

# 交叉核对 1：criteria-index derived_by
try:
    ci = load('archive/.criteria-index.json')
    crits = ci.get('criteria') or {}
    ref_rounds = set()
    for cid, c in crits.items():
        if not isinstance(c, dict):
            continue
        src = c.get('derived_by')
        if isinstance(src, dict):
            src = src.get('by') or src.get('round')
        m = re.search(r'R(\d+)', str(src or ''))
        if m:
            ref_rounds.add(int(m.group(1)))
    gap_nums = set(rnum(r) for r in round_gap)
    print("criteria-index: %d criteria · %d distinct derived_by rounds" % (len(crits), len(ref_rounds)))
    print("  gap rounds REFERENCED by derived_by:", sorted(gap_nums & ref_rounds))
    print("  gap rounds NOT referenced:", sorted(gap_nums - ref_rounds))
except Exception as ex:
    print("criteria-index failed:", ex)

# 交叉核对 2：台账 ## Rxxx 标题
try:
    with io.open('archive/governance/growth-ledger.md', encoding='utf-8') as f:
        led = f.read()
    ledger_rounds = set(int(m.group(1)) for m in re.finditer(r'(?m)^##\s*R(\d+)', led))
    gap_nums = set(rnum(r) for r in round_gap)
    print("ledger: %d Rxxx headings" % len(ledger_rounds))
    print("  gap rounds WITH ledger heading:", sorted(gap_nums & ledger_rounds))
    print("  gap rounds WITHOUT ledger heading:", sorted(gap_nums - ledger_rounds))
except Exception as ex:
    print("ledger failed:", ex)

# 交叉核对 3：缺口 LEDGER/其他节点是否有横向边（为何 H-only）
print()
print("=== sample pen_gap nodes (first 15) with level+source ===")
for nid in pen_gap[:15]:
    n = nodes[nid]
    print("  %s | level=%s | src=%s" % (nid, n.get('level'), str(n.get('source'))[:60]))