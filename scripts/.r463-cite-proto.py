# -*- coding: utf-8 -*-
"""R463 推荐2原型：台账引用挖掘可行性（只读·不写盘）。
路① borrowed_from 显式依赖字段（条目→被引条目→轮·最硬）。
路② 散文回指轮号（Ryyy<xxx·带引用标记·目标 ROUND 节点实存）。
验：能否干净挖出 C-294(R330)→R300 级真边？噪声几何？"""
import io, re, os, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
led = io.open(os.path.join(ROOT, "archive", "governance", "growth-ledger.md"), encoding="utf-8").read()
lat = json.load(io.open(os.path.join(ROOT, "archive", ".abstraction-lattice.json"), encoding="utf-8"))
nodes = lat.get("nodes")
round_nodes = ({k for k in nodes if k.startswith("ROUND:R")} if isinstance(nodes, dict)
               else {e["id"] for e in (nodes or []) if str(e.get("id", "")).startswith("ROUND:R")})
print("格中 ROUND 节点数:", len(round_nodes))

anchor_re = re.compile(r"\*\*([NMDCR])-(\d+)（R(\d+)）\*\*")
anchors = [(m.start(), m.group(1) + "-" + m.group(2), int(m.group(3))) for m in anchor_re.finditer(led)]
blocks = []
for i, (pos, eid, rnd) in enumerate(anchors):
    end = anchors[i + 1][0] if i + 1 < len(anchors) else len(led)
    blocks.append((rnd, eid, led[pos:end]))
eid2round = {eid: rnd for _, eid, rnd in anchors}
print("台账锚条目数:", len(blocks))

print("=" * 72)
print("路① borrowed_from 显式依赖（被引轮<本条轮·两端 ROUND 节点实存）:")
n_bf = 0
for rnd, eid, text in blocks:
    for m in re.finditer(r"borrowed_from:\s*([^\n]+)", text):
        for it in re.findall(r"[NMDCR]-\d+", m.group(1)):
            r2 = eid2round.get(it)
            if r2 and r2 < rnd and ("ROUND:R%d" % rnd) in round_nodes and ("ROUND:R%d" % r2) in round_nodes:
                print("   ROUND:R%d → ROUND:R%d   (borrowed_from %s)" % (rnd, r2, it))
                n_bf += 1
print("   小计:", n_bf)

print("=" * 72)
print("路② 散文回指轮号（Ryyy<xxx·带引用标记·目标节点实存）:")
cite_pats = [
    ("反引号物证", re.compile(r"R(\d{2,3})\s+`[^`]+`")),
    ("引用动词", re.compile(r"(?:见|引|基于|参照|沿用|依据)\s*R(\d{2,3})")),
    ("已论证", re.compile(r"R(\d{2,3})[^。\n]{0,12}已论证")),
]
n_pr, seen = 0, set()
for rnd, eid, text in blocks:
    cited = {}
    for tag, pat in cite_pats:
        for m in pat.finditer(text):
            r2 = int(m.group(1))
            if r2 < rnd:
                cited.setdefault(r2, tag)
    for r2 in sorted(cited):
        if ("ROUND:R%d" % rnd) in round_nodes and ("ROUND:R%d" % r2) in round_nodes and (rnd, r2) not in seen:
            seen.add((rnd, r2))
            print("   ROUND:R%d → ROUND:R%d   (%s·%s)" % (rnd, r2, eid, cited[r2]))
            n_pr += 1
print("   小计:", n_pr)
print("=" * 72)
print("判定：路①最硬（显式声明）·路②需逐条核（散文标记·防假阳性）")