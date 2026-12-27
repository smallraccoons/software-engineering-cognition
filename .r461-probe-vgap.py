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

# 1) all 13 H-only components: what round anchors them
h = set(); lat_adj = defaultdict(set)
for e in edges:
    if lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"]):
        h.add(e["src"]); h.add(e["dst"])
        lat_adj[e["src"]].add(e["dst"]); lat_adj[e["dst"]].add(e["src"])
honly = [k for k in h if k not in reach]
seen = set(); comps = []
for k in honly:
    if k in seen: continue
    comp = set(); stack = [k]
    while stack:
        c = stack.pop()
        if c in seen: continue
        seen.add(c); comp.add(c)
        for nb in lat_adj.get(c, ()):
            if nb not in seen: stack.append(nb)
    comps.append(comp)
comps.sort(key=len, reverse=True)
print("H-only components:", len(comps))
for ci, comp in enumerate(comps):
    pref = Counter(k.split(":", 1)[0] for k in comp)
    basises = sorted(set((nm.get(k, {}).get("basis") or "")[:24] for k in comp))
    print("  comp%d sz=%d %s basis=%s" % (ci, len(comp), dict(pref), basises[:2]))

# 2) reach-top LEDGER: how do they uplink to apex?
ledger = [k for k in nm if k.startswith("LEDGER:")]
lr = [k for k in ledger if k in reach]
print("\nLEDGER total=%d reach=%d notreach=%d" % (len(ledger), len(lr), len(ledger) - len(lr)))
print("=== reach-top LEDGER vertical edges (uplink pattern) ===")
for k in lr[:6]:
    vert = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, []) if lvl.get(d) != lvl.get(k)]
    print(" ", k, "| dim=", nm[k].get("dimension"), "| src=", nm[k].get("source"), "| vert=", vert[:3])

# 3) not-reach LEDGER: their edges (why disconnected)
lnr = [k for k in ledger if k not in reach]
print("\n=== not-reach LEDGER edges ===")
for k in lnr[:6]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print(" ", k, "| dim=", nm[k].get("dimension"), "| edges=", al[:4])

# 4) ROUND nodes: reach vs not, and their edges
rnd = [k for k in nm if k.startswith("ROUND:")]
rr = [k for k in rnd if k in reach]
print("\nROUND total=%d reach=%d notreach=%d" % (len(rnd), len(rr), len(rnd) - len(rr)))
for k in [x for x in rnd if x not in reach][:4]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print("  notreach", k, "| src=", nm[k].get("source"), "| edges=", al[:4])