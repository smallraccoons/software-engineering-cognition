import json
from collections import Counter, deque, defaultdict

lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = lat["nodes"]; edges = lat["edges"]
nm = {n["id"]: n for n in nodes} if isinstance(nodes, list) else (nodes or {})
lvl = {k: (v.get("level") if isinstance(v, dict) else None) for k, v in nm.items()}
mids = [k for k in nm if lvl.get(k) == "MOTHER_RULE"]
adj = {}
for e in edges:
    adj.setdefault(e["src"], set()).add(e["dst"])
    adj.setdefault(e["dst"], set()).add(e["src"])
reach = set(mids); pq = deque(mids)
while pq:
    c = pq.popleft()
    for n in adj.get(c, ()):
        if n not in reach:
            reach.add(n); pq.append(n)
inc = defaultdict(list)
for e in edges:
    inc[e["src"]].append((e["relation"], e["dst"]))
    inc[e["dst"]].append((e["relation"], e["src"]))

rnd = [k for k in nm if k.startswith("ROUND:")]
rr = [k for k in rnd if k in reach]; rn = [k for k in rnd if k not in reach]
print("reach ROUND (%d) sources:" % len(rr), Counter(nm[k].get("source") for k in rr).most_common())
print("notreach ROUND (%d) sources:" % len(rn), Counter(nm[k].get("source") for k in rn).most_common())
print("notreach ROUND ids:", sorted(rn))

# how do reach-top ROUND anchors connect to apex?
print("\n=== reach-top ROUND anchors: non-LEDGER edges (uplink) ===")
for k in rr[:8]:
    nonled = [(r, d, lvl.get(d), (nm.get(d, {}).get("source") or "")[:20]) for (r, d) in inc.get(k, []) if not d.startswith("LEDGER:")]
    print(" ", k, "| src=", nm[k].get("source"), "| nonLEDGER-edges=", nonled[:4])

# not-reach ROUND anchors: all edges
print("\n=== not-reach ROUND anchors: all edges ===")
for k in rn[:6]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print(" ", k, "| src=", nm[k].get("source"), "| edges=", al[:6])