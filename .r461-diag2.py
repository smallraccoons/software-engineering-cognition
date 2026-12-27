import json
from collections import Counter

lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
lvl = {k: v.get("level") for k, v in nodes.items()}

same = [e for e in edges if lvl.get(e["src"]) and lvl.get(e["src"]) == lvl.get(e["dst"])]
print("same-layer(lateral) edges:", len(same))
print("  relation types:", Counter(e.get("relation") for e in same).most_common(15))
print("  level pairs:", Counter((lvl.get(e["src"]), lvl.get(e["dst"])) for e in same).most_common(8))

print("all relations:", Counter(e.get("relation") for e in edges).most_common(25))

crit = [k for k in nodes if k.startswith("CRIT:check_")]
print("CRIT:check_* count:", len(crit))
if crit:
    k0 = crit[0]
    print("  sample node", k0, "keys:", list(nodes[k0].keys()))
    print("  sample full:", json.dumps(nodes[k0], ensure_ascii=False)[:500])
    inc = [e for e in edges if e["src"] == k0 or e["dst"] == k0]
    print("  incident edges:", [(e.get("relation"), e["src"], e["dst"]) for e in inc])

# topology_basis distribution across CRIT nodes (does any carry lateral hint?)
tb_keys = Counter()
for k in crit:
    nd = nodes[k]
    tb = nd.get("topology_basis") or {}
    if isinstance(tb, dict):
        for kk in tb.keys():
            tb_keys[kk] += 1
print("CRIT topology_basis keys:", tb_keys.most_common(10))