import json
from collections import Counter, deque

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
h = set()
for e in edges:
    if lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"]):
        h.add(e["src"]); h.add(e["dst"])
prime = [k for k in nm if k not in h and k in reach]
def pfx(k): return k.split(":", 1)[0] if ":" in k else "(none)"
print("PRIME total:", len(prime))
print("by level:", Counter(lvl.get(k) for k in prime).most_common())
print("by prefix:", Counter(pfx(k) for k in prime).most_common(25))
for L in ["INSTANCE", "FAMILY"]:
    sub = [k for k in prime if lvl.get(k) == L]
    print("=== PRIME level %s (%d) ===" % (L, len(sub)))
    for k in sub[:30]:
        nd = nm.get(k, {})
        d = (nd.get("desc") or nd.get("description") or nd.get("basis") or nd.get("title") or "")[:72]
        print("  ", k, "|", pfx(k), "|", d)
# CRIT prime: show source field (grounded origin) for a sample
crit = [k for k in prime if k.startswith("CRIT:")]
print("=== CRIT prime sample (source/basis) ===")
for k in crit[:12]:
    nd = nm.get(k, {})
    print("  ", k, "| src=", nd.get("source"), "| dim=", nd.get("dimension"), "| basis=", (nd.get("basis") or "")[:40])