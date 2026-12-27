# -*- coding: utf-8 -*-
"""R462 subB 第三轮：标题实况/全字段跨判据/carrier-manifest/8轮h2段落。只读。"""
import json, re, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
def load(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None

lat = load("archive/.abstraction-lattice.json")
idx = load("archive/.criteria-index.json") or {}
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
led = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()

# 1. R227→R237 区间的标题实况（行号+标题）
lines = led.split("\n")
print("== 台账 2415-2510 行间的标题行 ==")
for i, ln in enumerate(lines[2414:2510], start=2415):
    if re.match(r"^#{2,4}\s", ln):
        print("  L%d: %s" % (i, ln[:90]))
print("== 台账 2750-2840 行间的标题行（R256-R264 区）==")
for i, ln in enumerate(lines[2749:2840], start=2750):
    if re.match(r"^#{2,4}\s", ln):
        print("  L%d: %s" % (i, ln[:90]))

# 2. 全字段跨判据引用扫描（含别名）
crit_idx = idx.get("criteria") or {}
ids = list(crit_idx.keys())
alias_map = {}
for cid_, c in crit_idx.items():
    if isinstance(c, dict):
        a = c.get("alias")
        if a: alias_map[str(a)] = cid_
print("\n== 全字段跨判据扫描（字段值命中其他判据 id 或别名）==")
hits = []
for cid_, c in crit_idx.items():
    if not isinstance(c, dict): continue
    for k, v in c.items():
        if k in ("cell", "cell_declared"): continue
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        for other in ids:
            if other == cid_: continue
            if re.search(r"(?<![A-Za-z0-9_.#])" + re.escape(other) + r"(?![A-Za-z0-9_.#])", s):
                hits.append((cid_, k, other, "id"))
        for al, oid in alias_map.items():
            if oid == cid_: continue
            if len(al) >= 6 and al in s:
                hits.append((cid_, k, oid, "alias:%s" % al))
seen = set()
for h in hits:
    key = (h[0], h[2])
    if key in seen: continue
    seen.add(key)
    print("  %s --[%s]--> %s (%s)" % h)
print("去重后跨判据对=%d" % len(seen))

# 2b. check_operator_adopt / check_operator_mine 条目原文
print("\n== check_operator_adopt 与 check_operator_mine 条目 ==")
for cid_ in ("check_operator_adopt", "check_operator_mine"):
    c = crit_idx.get(cid_)
    if c:
        print(" %s:" % cid_)
        for k in ("desc", "guard", "guard_by", "consumes", "method", "method_by", "mech_role", "cell", "derived_by", "born_from"):
            if k in c:
                print("   %s = %s" % (k, json.dumps(c[k], ensure_ascii=False)[:220]))

# 3. carrier-manifest：MOTHER_RULE 模式间有无显式横向声明
cm = load("archive/.carrier-manifest.json")
if cm is None:
    for cand in ("archive/.carrier-manifest.json", "archive/governance/.carrier-manifest.json"):
        cm = load(cand)
        if cm: break
print("\n== carrier-manifest ==")
if cm:
    pats = cm.get("patterns") or []
    print("patterns=%d" % len(pats))
    keyset = set()
    for p in pats:
        if isinstance(p, dict): keyset.update(p.keys())
    print("pattern 字段:", sorted(keyset))
    # 横向线索字段
    for p in pats:
        if not isinstance(p, dict): continue
        for k in ("related", "predecessor", "supersedes", "depends_on", "precondition", "successor", "lineage", "derives_from"):
            if p.get(k):
                print("  %s.%s = %s" % (p.get("id"), k, json.dumps(p[k], ensure_ascii=False)[:120]))
else:
    print("未找到 carrier-manifest")

# 4. 8 轮的 h2 段落文本（## Rxx 到下一个 ## 之间）内的跨轮提及
print("\n== 8 轮 h2 段落内文跨轮提及 ==")
sections = re.split(r"(?m)^(?=## R\d)", led)
for sec in sections:
    m = re.match(r"## R(\d+)", sec)
    if not m: continue
    num = int(m.group(1))
    if num in (33, 37, 51, 164, 166, 182, 189, 210):
        mentions = defaultdict(int)
        for mm in re.finditer(r"(?<![R\d])(R\d{1,3})(?!\d)", sec):
            if int(mm.group(1)[1:]) != num:
                mentions[mm.group(1)] += 1
        body_len = len(sec)
        print("  R%d: 段长=%d 内文轮号提及=%s" % (num, body_len,
              sorted(mentions.items(), key=lambda x: int(x[0][1:]))[:15]))
        # 打印含 R 号提及的行（最多3行）
        shown = 0
        for ln in sec.split("\n"):
            if re.search(r"(?<![R\d])R\d{1,3}(?!\d)", ln) and shown < 3:
                print("     | %s" % ln[:150]); shown += 1

# 5. R371 的唯一 LEDGER 子节点 + R300 的出身
print("\n== R371/R300 细节 ==")
for e in edges:
    if e.get("src") == "ROUND:R371" and e.get("dst", "").startswith("LEDGER:"):
        print("  ROUND:R371 CONTAIN→", e["dst"], e.get("evidence"))
for e in edges:
    if e.get("src") == "ROUND:R300" and e.get("relation") == "ORDER" and str(e.get("dst","")).startswith("CRIT:"):
        print("  ROUND:R300 ORDER→", e["dst"], json.dumps(e.get("evidence"), ensure_ascii=False)[:80])
# R330 条目里 R300/R326/R329 的上下文
print("\n== R330 内文 R300/R326/R329 上下文 ==")
for ln in re.findall(r"(?m)^\*\*[^*\n]*（R330）[^*\n]*\*\*.*$", led):
    for tok in ("R300", "R326", "R329"):
        if tok in ln:
            i = ln.find(tok)
            print("  %s: …%s…" % (tok, ln[max(0,i-60):i+80]))

# 6. .family-cap-review 实存性（C-294 证据）
print("\n== 证据文件实存 ==")
for rel in ("archive/governance/.family-cap-review", "archive/.family-cap-review",
            "archive/governance/family-cap-review-R300.json", "references/64"):
    p = os.path.join(ROOT, rel)
    print("  %s: %s" % (rel, os.path.exists(p)))
# 搜 family-cap-review 实际路径
import glob
g = glob.glob(os.path.join(ROOT, "**", "*family-cap*"), recursive=True)
print("  glob *family-cap*:", [os.path.relpath(x, ROOT) for x in g][:8])
g2 = glob.glob(os.path.join(ROOT, "archive", "*R228*")) + glob.glob(os.path.join(ROOT, "archive", "*R230*"))
print("  R228/R230 实践文档:", [os.path.relpath(x, ROOT) for x in g2][:8])