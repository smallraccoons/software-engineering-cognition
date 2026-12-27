import json
from collections import Counter

lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
lvl = {k: v.get("level") for k, v in nodes.items()}

print("EDGE KEYS:", list(edges[0].keys()))
print("sample edge:", json.dumps(edges[0], ensure_ascii=False)[:300])

def mcat(k):
    if k.startswith("META:pattern:"): return "META:pattern"
    if k.startswith("META:essence:"): return "META:essence"
    if k.startswith("DEC:"): return "DEC"
    return k.split(":")[0]

mothers = [k for k in nodes if lvl.get(k) == "MOTHER_RULE"]
print("MOTHER_RULE:", len(mothers), Counter(mcat(k) for k in mothers).most_common())
mp = [k for k in mothers if k.startswith("META:pattern:")]
print("META:pattern sample:", mp[:6])

def same(e):
    return lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"])

for rel in ("EQUIV", "ORDER", "CONTAIN", "FEEDBACK"):
    sub = [e for e in edges if same(e) and e.get("relation") == rel]
    print(f"--- lateral {rel}: {len(sub)}")
    for e in sub[:4]:
        print("   ", e["src"], "->", e["dst"], "|", {k: e.get(k) for k in ("source", "why", "basis") if e.get(k)})

crit = [k for k in nodes if k.startswith("CRIT:")]
print("CRIT by dimension:", Counter(nodes[k].get("dimension") for k in crit).most_common(12))