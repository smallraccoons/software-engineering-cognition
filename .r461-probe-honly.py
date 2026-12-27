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
h = set(); lat_adj = defaultdict(set)
for e in edges:
    if lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"]):
        h.add(e["src"]); h.add(e["dst"])
        lat_adj[e["src"]].add(e["dst"]); lat_adj[e["dst"]].add(e["src"])
honly = [k for k in h if k not in reach]
def pfx(k): return k.split(":", 1)[0] if ":" in k else "(none)"
print("H-only (lateral, not reach-top):", len(honly))
print("by level:", Counter(lvl.get(k) for k in honly).most_common())
print("by prefix:", Counter(pfx(k) for k in honly).most_common(20))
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
print("lateral components among H-only:", len(comps), "sizes:", [len(c) for c in comps[:10]])
for ci, comp in enumerate(comps[:3]):
    print("=== component %d (size %d) ===" % (ci, len(comp)))
    for k in sorted(comp)[:25]:
        nd = nm.get(k, {})
        print("  ", k, "| lvl=", lvl.get(k), "| src=", nd.get("source"), "| dim=", nd.get("dimension"), "| basis=", (nd.get("basis") or "")[:34])