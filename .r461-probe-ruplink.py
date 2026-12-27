import json
from collections import deque, defaultdict
lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = lat["nodes"]; edges = lat["edges"]
nm = {n["id"]: n for n in nodes}
lvl = {k: v.get("level") for k, v in nm.items()}
inc = defaultdict(list)
for e in edges:
    inc[e["src"]].append((e["relation"], e["dst"]))
    inc[e["dst"]].append((e["relation"], e["src"]))
mids = [k for k in nm if lvl.get(k) == "MOTHER_RULE"]
adj = defaultdict(set)
for e in edges:
    adj[e["src"]].add(e["dst"]); adj[e["dst"]].add(e["src"])
reach = set(mids); pq = deque(mids)
while pq:
    c = pq.popleft()
    for n in adj.get(c, ()):
        if n not in reach: reach.add(n); pq.append(n)
rnd = [k for k in nm if k.startswith("ROUND:")]
rr = [k for k in rnd if k in reach]
nr = [k for k in rnd if k not in reach]
print("reach-top ROUND count=%d  notreach=%d" % (len(rr), len(nr)))
print("=== reach-top ROUND vertical edges (how they uplink to apex) ===")
for k in rr[:8]:
    vert = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, []) if lvl.get(d) != lvl.get(k)]
    print("  ", k, "dim=", nm[k].get("dimension"), "vert=", vert[:5])
print("=== notreach ROUND all edges ===")
for k in nr[:4]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print("  ", k, "dim=", nm[k].get("dimension"), "all=", al[:6])
# 关键：达顶 ROUND 是否靠 ORDER→CRIT（轮次产出判据）通顶？
print("=== reach-top ROUND edges to CRIT/MECHANISM (ORDER?) ===")
for k in rr[:6]:
    crit = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, []) if d.startswith("CRIT:") or lvl.get(d) in ("MECHANISM",)]
    print("  ", k, "crit/ech=", crit[:5])