# -*- coding: utf-8 -*-
"""R462 subB 第六轮（修正版）：锚格式分布/轮次出身对账。只读。"""
import json, re, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
led = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()
idx = json.load(open(os.path.join(ROOT, "archive/.criteria-index.json"), encoding="utf-8"))
lat = json.load(open(os.path.join(ROOT, "archive/.abstraction-lattice.json"), encoding="utf-8"))
reflow = json.load(open(os.path.join(ROOT, "archive/.dimension-reflow.json"), encoding="utf-8"))
nodes = {n["id"]: n for n in lat["nodes"]}

# 修正：只允许空格/缩进，不允许跨行 \s
strict = set()    # 行首（可带空格缩进）**K-n（Rxxx）**
dash = set()      # - **K-n（Rxxx）** 或 * **K-n（Rxxx）**（列表项）
for m in re.finditer(r"(?m)^([ \t]*)\*\*([NMDCR])-(\d+)（R(\d+)）", led):
    strict.add(int(m.group(4)))
for m in re.finditer(r"(?m)^[ \t]*[-*][ \t]*\*\*([NMDCR])-(\d+)（R(\d+)）", led):
    dash.add(int(m.group(3)))
print("行首锚轮=%d 列表式(-/**前缀)锚轮=%d 交集=%d" % (len(strict), len(dash), len(strict & dash)))
print("仅列表式（reflow 行首正则漏掉）=%d 个:" % len(dash - strict), sorted(dash - strict))
print("仅行首=%d 个（略）" % len(strict - dash))

# derived_by 引用轮
ref_rounds = set()
for cid_, c in (idx.get("criteria") or {}).items():
    if not isinstance(c, dict): continue
    src = c.get("derived_by")
    if isinstance(src, dict): src = src.get("by") or src.get("round")
    m = re.search(r"R(\d+)", str(src or ""))
    if m: ref_rounds.add(int(m.group(1)))
h2 = set(int(m) for m in re.findall(r"(?m)^##\s*R(\d+)", led))

# 仅列表式轮里：被 derived_by 引用的（本可成节点却因格式+无h2而缺）
only_dash = dash - strict
ref_only_dash = sorted(only_dash & ref_rounds)
print("\n仅列表式且被 derived_by 引用（格式致缺节点的候选）=%d: %s" % (len(ref_only_dash), ref_only_dash))
for t in ref_only_dash:
    print("  R%d: h2标题=%s → r458 需要 h2，缺=%s" % (t, t in h2, "是" if t not in h2 else "否(有h2应有节点?)"))

# 对账：格 ROUND 133 = reflow 114 + r458 19？
reflow_rounds = set(int("".join(ch for ch in str(n.get("id","")).split(":",1)[1] if ch.isdigit()) or 0)
                    for n in reflow.get("nodes") or [] if str(n.get("id","")).startswith("ROUND:"))
lat_rounds = set(int("".join(ch for ch in i.split(":",1)[1] if ch.isdigit()) or 0)
                 for i in nodes if i.startswith("ROUND:"))
r458 = lat_rounds - reflow_rounds
print("\n格ROUND=%d reflow轮=%d r458轮=%d 重叠=%d" % (len(lat_rounds), len(reflow_rounds), len(r458), len(lat_rounds & reflow_rounds)))
print("r458 轮清单:", sorted(r458))
# r458 轮是否都满足 引用∧h2
bad = [t for t in r458 if not (t in ref_rounds and t in h2)]
print("r458 轮中不满足 引用∧h2 的:", bad)
# 8 个被引用横向缺口轮是否全在 r458
eight = {33, 37, 51, 164, 166, 182, 189, 210}
print("8 被引用轮 ⊂ r458 轮:", eight <= r458)
# 15 锚轮是否全在 reflow
fifteen = {228,229,230,231,232,233,234,235,256,258,260,261,262,264,330}
print("15 锚轮 ⊂ reflow 轮:", fifteen <= reflow_rounds)

# R226/R227 形态
for t in (225, 226, 227):
    print("R%d: 行首锚=%s 列表锚=%s h2=%s 引用=%s 节点=%s" % (
        t, t in strict, t in dash, t in h2, t in ref_rounds, ("ROUND:R%d" % t) in nodes))