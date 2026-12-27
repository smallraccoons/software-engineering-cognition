import json
from collections import deque, defaultdict
lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = lat["nodes"]; edges = lat["edges"]
nm = {n["id"]: n for n in nodes}
lvl = {k: v.get("level") for k, v in nm.items()}
adj = defaultdict(list)
for e in edges:
    adj[e["src"]].append((e["relation"], e["dst"]))
    adj[e["dst"]].append((e["relation"], e["src"]))
mids = [k for k in nm if lvl.get(k) == "MOTHER_RULE"]
# BFS from all MOTHER_RULE, record parent (predecessor toward apex)
parent = {}
q = deque()
for m in mids:
    parent[m] = None
    q.append(m)
while q:
    c = q.popleft()
    for (r, n) in adj.get(c, []):
        if n not in parent:
            parent[n] = (c, r)
            q.append(n)
def trace(node):
    path = []
    cur = node
    seen = set()
    while cur is not None and cur in parent and parent[cur] is not None and cur not in seen:
        seen.add(cur)
        p, r = parent[cur]
        path.append("%s --%s--> %s [%s]" % (p, r, cur, lvl.get(cur)))
        cur = p
        if len(path) > 14: break
    return path
for target in ["ROUND:R237", "LEDGER:R-203", "ROUND:R228", "LEDGER:N-214"]:
    print("=== %s (in reach: %s) ===" % (target, target in parent))
    if target in parent and parent[target] is not None:
        for line in trace(target):
            print("   ", line)
    elif target in parent:
        print("    (is an apex/MOTHER_RULE node)")
    else:
        print("    NOT in reach set (disconnected from apex)")