import json
lat = json.load(open("archive/.abstraction-lattice.json", encoding="utf-8"))
nodes = lat["nodes"]
nm = {n["id"]: n for n in nodes} if isinstance(nodes, list) else (nodes or {})
file_ids = [k for k in nm if k.startswith("FILE:") and nm[k].get("level") == "INSTANCE"]
print("FILE INSTANCE nodes:", len(file_ids))
for k in file_ids[:6]:
    print("===", k)
    print(json.dumps(nm[k], ensure_ascii=False)[:380])
round_ids = [k for k in nm if k.startswith("ROUND:")]
print("\nROUND nodes:", len(round_ids))
for k in round_ids[:3]:
    print("===", k)
    print(json.dumps(nm[k], ensure_ascii=False)[:380])
# check: do FILE/ROUND nodes have ANY incident edges at all (vert or lateral)?
edges = lat["edges"]
inc = {}
for e in edges:
    inc.setdefault(e["src"], []).append((e["relation"], e["dst"]))
    inc.setdefault(e["dst"], []).append((e["relation"], e["src"]))
print("\n=== incident edges for sample FILE/ROUND/CRIT prime ===")
for k in ["FILE:archive/", "FILE:.rules.json", "ROUND:R189", "CRIT:check_metacognitions"]:
    print(k, "->", inc.get(k, "(none)"))