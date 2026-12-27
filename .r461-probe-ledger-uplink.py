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
ledger = [k for k in nm if k.startswith("LEDGER:")]
lr = [k for k in ledger if k in reach]
lnr = [k for k in ledger if k not in reach]
print("reach-top LEDGER=%d notreach=%d" % (len(lr), len(lnr)))
print("=== reach-top LEDGER full edges (find the top-linking edge) ===")
for k in lr[:6]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print("  ", k, "dim=", nm[k].get("dimension"), "all=", al[:8])
print("=== notreach LEDGER full edges ===")
for k in lnr[:6]:
    al = [(r, d, lvl.get(d)) for (r, d) in inc.get(k, [])]
    print("  ", k, "dim=", nm[k].get("dimension"), "all=", al[:8])
# 达顶 LEDGER 是否靠 derived_by / 判据边通顶？统计它们的非-CONTAIN/ORDER 边
print("=== reach-top LEDGER edge-relation histogram ===")
from collections import Counter
relc = Counter()
for k in lr:
    for (r, d) in inc.get(k, []):
        relc[r] += 1
print(dict(relc))
print("=== notreach LEDGER edge-relation histogram ===")
relc2 = Counter()
for k in lnr:
    for (r, d) in inc.get(k, []):
        relc2[r] += 1
print(dict(relc2))