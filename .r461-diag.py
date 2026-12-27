import json
from collections import deque, Counter

lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
print("TOP KEYS:", list(lat.keys()))
nodes = lat.get("nodes")
edges = lat.get("edges")
print("nodes:", type(nodes).__name__, "edges:", type(edges).__name__, "elen:", len(edges) if edges else 0)

if isinstance(nodes, list):
    nm = {n["id"]: n for n in nodes}
else:
    nm = nodes or {}

def lv(k):
    v = nm.get(k)
    return v.get("level") if isinstance(v, dict) else None

lvl = {k: lv(k) for k in nm}
mids = [k for k in nm if lvl.get(k) == "MOTHER_RULE"]

adj = {}
for e in edges:
    adj.setdefault(e["src"], set()).add(e["dst"])
    adj.setdefault(e["dst"], set()).add(e["src"])

reach = set(mids)
pq = deque(mids)
while pq:
    c = pq.popleft()
    for n in adj.get(c, ()):
        if n not in reach:
            reach.add(n)
            pq.append(n)

h = set()
for e in edges:
    if lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"]):
        h.add(e["src"])
        h.add(e["dst"])

N = len(nm)
na = [k for k in nm if lvl.get(k) != "MOTHER_RULE"]
vp = len(reach & set(na)) / len(na) if na else 0
hp = len(h) / N if N else 0
pen = len(reach & h) / N if N else 0
print(f"N={N} mother={len(mids)} vert={vp:.3f} horiz={hp:.3f} both={pen:.3f}")

gh = [k for k in nm if k not in h]
gh_reach = [k for k in gh if k in reach]
print(f"horizontal-gap={len(gh)} (reach-top among them={len(gh_reach)})")
print("  gap by level:", Counter(lvl.get(k) for k in gh).most_common(8))

gv = [k for k in na if k not in reach]
print(f"vertical-gap={len(gv)}")
print("  vgap by level:", Counter(lvl.get(k) for k in gv).most_common(8))

# PRIME targets: reach top but NO lateral edge -> adding a real lateral edge lifts both
prime = gh_reach
print(f"PRIME (reach-top, no lateral) = {len(prime)}  <- each lateral edge here lifts 'both' directly")
print("  prime by level:", Counter(lvl.get(k) for k in prime).most_common(8))
for k in prime[:20]:
    nd = nm.get(k)
    role = nd.get("role") if isinstance(nd, dict) else "?"
    desc = (nd.get("desc") or nd.get("description") or "")[:70] if isinstance(nd, dict) else ""
    print("   ", k, "| lvl=", lvl.get(k), "| role=", role, "|", desc)