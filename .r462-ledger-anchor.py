# -*- coding: utf-8 -*-
# R462 决定性验证：LEDGER 纵向缺口是否＝锚轮未被 derived_by 引用（证实根源链）
import json, re
from collections import defaultdict, deque

d = json.load(open('archive/.abstraction-lattice.json', encoding='utf-8'))
nodes = {n['id']: n for n in d['nodes']}
edges = d['edges']
lvl = {i: n.get('level') for i, n in nodes.items()}

adj = defaultdict(set)
for e in edges:
    adj[e['src']].add(e['dst']); adj[e['dst']].add(e['src'])
mothers = [i for i in nodes if lvl[i] == 'MOTHER_RULE']
reach = set(mothers); pq = deque(mothers)
while pq:
    c = pq.popleft()
    for nb in adj.get(c, ()):
        if nb not in reach:
            reach.add(nb); pq.append(nb)

# criteria-index derived_by 引用轮
ci = json.load(open('archive/.criteria-index.json', encoding='utf-8'))
ref = set()
for cid, c in (ci.get('criteria') or {}).items():
    if isinstance(c, dict):
        s = c.get('derived_by')
        if isinstance(s, dict):
            s = s.get('by') or s.get('round')
        m = re.search(r'R(\d+)', str(s or ''))
        if m:
            ref.add(int(m.group(1)))

def anchor(nid):
    m = re.search(r'R(\d+)', str(nodes[nid].get('basis', '')))
    return int(m.group(1)) if m else None

ledger = [i for i in nodes if i.startswith('LEDGER:')]
led_gap = [i for i in ledger if i not in reach]
led_ok = [i for i in ledger if i in reach]

def adist(ids):
    g = defaultdict(int)
    for i in ids:
        a = anchor(i)
        g[a] += 1
    return dict(sorted(g.items(), key=lambda x: (x[0] is None, x[0])))

print("LEDGER total=%d reach=%d vert_gap=%d" % (len(ledger), len(led_ok), len(led_gap)))
print()
print("== 达顶 LEDGER 的锚轮分布（应多为被引用轮）==")
ok_dist = adist(led_ok)
print("  锚轮数:", len(ok_dist), "| 被derived_by引用的锚轮占比:",
      sum(v for k, v in ok_dist.items() if k in ref), "/", len(led_ok))
print("  top锚轮:", dict(list(ok_dist.items())[:12]))
print()
print("== 未达顶 LEDGER 的锚轮分布（预期＝未被引用轮）==")
gap_dist = adist(led_gap)
print("  锚轮:", gap_dist)
gap_rounds = set(k for k in gap_dist if k is not None)
print("  这些锚轮被derived_by引用的:", sorted(gap_rounds & ref))
print("  这些锚轮未被引用的:", sorted(gap_rounds - ref))
print()
print("== 锚轮对应 ROUND 节点的达顶状态 ==")
for rn in sorted(gap_rounds):
    rid = 'ROUND:R%d' % rn
    print("  ROUND:R%d  exists=%s  reaches_apex=%s  referenced_by_derived_by=%s"
          % (rn, rid in nodes, rid in reach, rn in ref))
print()
# 反例检查：有没有「锚轮被引用、但 LEDGER 仍不达顶」的（若有＝另有断点）
orphan = [i for i in led_gap if anchor(i) in ref]
print("反例（锚轮被引用却仍不达顶的 LEDGER）:", len(orphan), orphan[:10])