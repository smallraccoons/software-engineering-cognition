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

def rid(x):
    return int("".join(ch for ch in x.split(":")[1] if ch.isdigit()) or 0)

rnd = sorted([k for k in nm if k.startswith("ROUND:")], key=rid)
round_order = defaultdict(set)
for e in edges:
    if e["relation"] == "ORDER" and e["src"].startswith("ROUND:") and e["dst"].startswith("ROUND:"):
        round_order[e["src"]].add(e["dst"]); round_order[e["dst"]].add(e["src"])
seen = set(); comps = []
for k in rnd:
    if k in seen: continue
    comp = set(); stack = [k]
    while stack:
        c = stack.pop()
        if c in seen: continue
        seen.add(c); comp.add(c)
        for nb in round_order.get(c, ()):
            if nb not in seen: stack.append(nb)
    comps.append(comp)
comps.sort(key=len, reverse=True)
print("total ROUND:", len(rnd), "| ROUND ORDER components:", len(comps))
for ci, comp in enumerate(comps):
    rr = [x for x in comp if x in reach]
    ids = sorted(rid(x) for x in comp)
    print("  comp%-2d sz=%-2d reach=%d/%d  R%d-R%d  %s" % (ci, len(comp), len(rr), len(comp), ids[0], ids[-1], "REACH" if rr else "ISOLATED"))

# 判据 derived_by 轮号全集（哪些轮真有机据派生→有 ROUND→CRIT 上联资格）
import re
idx = json.load(open("archive/.criteria-index.json", encoding="utf-8"))
derived_rounds = set()
for cid, c in (idx.get("criteria") or {}).items():
    if not isinstance(c, dict): continue
    for fld in ("derived_by", "origin"):
        v = c.get(fld)
        if isinstance(v, dict): v = v.get("by") or v.get("round") or v.get("at")
        m = re.search(r"R(\d+)", str(v or ""))
        if m: derived_rounds.add(int(m.group(1)))
print("\n判据 derived_by/origin 触及的轮号 (%d 个):" % len(derived_rounds), sorted(derived_rounds))
notreach_round = sorted(rid(k) for k in rnd if k not in reach)
print("未达顶 ROUND 轮号:", notreach_round)
print("未达顶轮中有判据派生的:", sorted(set(notreach_round) & derived_rounds) or "无")