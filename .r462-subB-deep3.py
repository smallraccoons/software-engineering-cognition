# -*- coding: utf-8 -*-
"""R462 subB 第四轮：顶层横向候选/别名EQUIV/上下文/CELL-FILE层。只读。"""
import json, re, os, glob
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
def load(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

lat = load("archive/.abstraction-lattice.json")
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
led = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()

# 1. carrier-manifest / essence 文件定位
src = open(os.path.join(ROOT, "scripts/abstraction_lattice.py"), encoding="utf-8", errors="replace").read()
for m in re.finditer(r'(CM_REL|EC_REL|GRAPH_REL|MAP_REL|IDX_REL|ACL_REL|MRA_REL)\s*=\s*"([^"]+)"', src):
    print("常量 %s = %s" % (m.group(1), m.group(2)))

# 2. 别名 EQUIV 候选：两 id 是否都在格中
print("\n== 别名对双端实存 ==")
for a, b in (("cogledger.py#check_scope", "check_scope"),
             ("cogledger.py#check_cross", "check_cross"),
             ("ledger_append.py#check_numbers", "check_numbers")):
    print("  CRIT:%s 在格=%s | CRIT:%s 在格=%s" % (a, ("CRIT:"+a) in nodes, b, ("CRIT:"+b) in nodes))

# 3. 同层边存在性：CELL/FILE/REF/COG 层
lvl = {nid: n.get("level") for nid, n in nodes.items()}
same_lv = defaultdict(list)
for e in edges:
    s, d = e.get("src"), e.get("dst")
    if s in nodes and d in nodes and lvl.get(s) and lvl.get(s) == lvl.get(d):
        same_lv[lvl[s]].append((s, d, e.get("relation")))
for k in sorted(same_lv):
    pref = defaultdict(int)
    for s, d, r in same_lv[k]:
        pref[s.split(":")[0] + "->" + d.split(":")[0]] += 1
    print("层级 %s 同层边=%d 构成=%s" % (k, len(same_lv[k]), dict(pref)))

# 4. CELL 缺口节点的边形态
print("\n== CELL 缺口节点边形态 ==")
for nid in sorted(n for n in nodes if n.startswith("CELL:") and n not in
                  set(x for lst in same_lv.values() for x in [(a, b) for a, b, r in lst])):
    es = [(e.get("relation"), e.get("src"), e.get("dst")) for e in edges
          if e.get("src") == nid or e.get("dst") == nid]
    print("  %s: %s" % (nid, es[:4]))

# 5. R189 段内 R45/R146/R159/R184 上下文；R166 段内 R163 上下文
print("\n== R189/R166 段内跨轮引用上下文 ==")
sections = re.split(r"(?m)^(?=## R\d)", led)
for sec in sections:
    m = re.match(r"## R(\d+)", sec)
    if not m: continue
    num = int(m.group(1))
    if num == 189:
        for tok in ("R45", "R146", "R159", "R184"):
            for ln in sec.split("\n"):
                if tok in ln:
                    i = ln.find(tok)
                    print("  R189 %s: …%s…" % (tok, ln[max(0, i-70):i+90]))
                    break
    if num == 166:
        for ln in sec.split("\n"):
            if "R163" in ln:
                i = ln.find("R163")
                print("  R166 R163: …%s…" % ln[max(0, i-70):i+90])

# 6. R300 台账段（family-cap-review 自证）
print("\n== R300 台账段（搜 family-cap / 计数）==")
for sec in sections:
    m = re.match(r"## R(\d+)", sec)
    if m and int(m.group(1)) == 300:
        for ln in sec.split("\n"):
            if "family" in ln.lower() or "计数" in ln or "cap" in ln.lower():
                print("  | %s" % ln[:200])

# 7. carrier-manifest patterns 字段与横向线索
for cand in glob.glob(os.path.join(ROOT, "archive", "**", "*carrier*"), recursive=True):
    print("\ncandidate:", os.path.relpath(cand, ROOT))
cm = None
for cand in ("archive/.carrier-manifest.json",):
    cm = load(cand)
if cm is None:
    g = glob.glob(os.path.join(ROOT, "**", "*carrier-manifest*"), recursive=True)
    print("glob carrier-manifest:", [os.path.relpath(x, ROOT) for x in g][:5])
    if g: cm = load(os.path.relpath(g[0], ROOT))
if cm:
    pats = cm.get("patterns") or []
    print("patterns=%d 字段=%s" % (len(pats), sorted(set(k for p in pats if isinstance(p, dict) for k in p))))
    lat_hints = 0
    for p in pats:
        if not isinstance(p, dict): continue
        for k in ("related", "predecessor", "supersedes", "depends_on", "precondition",
                  "successor", "lineage", "derives_from", "extends", "replaces"):
            if p.get(k):
                lat_hints += 1
                print("  横向线索 %s.%s = %s" % (p.get("id"), k, json.dumps(p[k], ensure_ascii=False)[:120]))
    print("顶层模式横向线索数=%d" % lat_hints)

# 8. essence E1-E5 文件横向声明
ec = load("archive/.essence-contracts.json")
if ec is None:
    g = glob.glob(os.path.join(ROOT, "archive", "*essence*"))
    print("\nessence 文件:", [os.path.relpath(x, ROOT) for x in g][:5])
    if g: ec = load(os.path.relpath(g[0], ROOT))
if ec:
    ess = ec.get("essence") or {}
    print("essence 条目=%d" % len(ess))
    for eid, ev in ess.items():
        if isinstance(ev, dict):
            print("  %s 字段=%s" % (eid, sorted(ev.keys())))
            for k in ("related", "depends_on", "precondition", "lineage", "contract"):
                if ev.get(k):
                    print("     %s = %s" % (k, json.dumps(ev[k], ensure_ascii=False)[:140]))