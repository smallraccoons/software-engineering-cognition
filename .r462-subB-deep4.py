# -*- coding: utf-8 -*-
"""R462 subB 第五轮：格式敏感性/点文件/单条目轮。只读。"""
import json, re, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
led = open(os.path.join(ROOT, "archive/governance/growth-ledger.md"), encoding="utf-8", errors="replace").read()

# 1. 两种锚格式的轮次集
strict = set()   # 行首 **K-n（Rxxx）**
listed = set()   # - **K-n（Rxxx）** 或 * **K-n（Rxxx）**
for m in re.finditer(r"(?m)^(\s*)\*\*([NMDCR])-(\d+)（R(\d+)）", led):
    indent = m.group(1)
    rnd = int(m.group(4))
    if indent == "":
        strict.add(rnd)
    else:
        listed.add(rnd)
both = strict & listed
only_listed = listed - strict
print("行首锚轮=%d 列表式锚轮(带缩进/连字符前缀)=%d 两者兼有=%d 仅列表式=%d" % (
    len(strict), len(listed), len(both), len(only_listed)))
print("仅列表式锚的轮（reflow 漏掉的轮）:", sorted(only_listed))

# 这些轮里，紧邻孤立块的：R226/R227 是否在 only_listed？
for t in (225, 226, 227, 228, 236, 237):
    print("  R%d: 行首锚=%s 列表锚=%s" % (t, t in strict, t in listed))

# 2. R227 区块原文格式确认
i = led.find("**N-213（R227）**")
print("\nR227 首条目原文前 60 字符:", repr(led[i-8:i+52]))
i = led.find("**N-214（R228）**")
print("R228 首条目原文前 60 字符:", repr(led[i-8:i+52]))

# 3. 点文件实存（glob 的 * 不匹配点文件，用 os.path）
for rel in ("archive/.family-cap-review.json", "archive/.essence-contract.json",
            "archive/governance/carrier-manifest.json"):
    p = os.path.join(ROOT, rel)
    print("\n%s 实存=%s" % (rel, os.path.exists(p)))
    if os.path.exists(p) and rel.endswith(".essence-contract.json"):
        ec = json.load(open(p, encoding="utf-8"))
        ess = ec.get("essence") or {}
        print("  essence 条目=%d" % len(ess))
        for eid, ev in ess.items():
            if isinstance(ev, dict):
                print("   %s 字段=%s" % (eid, sorted(ev.keys())))
                for k in ("related", "depends_on", "precondition", "lineage", "allies", "contract_peers"):
                    if ev.get(k):
                        print("      %s=%s" % (k, json.dumps(ev[k], ensure_ascii=False)[:120]))

# 4. 单条目轮统计（reflow 里每轮 LEDGER 数）
reflow = json.load(open(os.path.join(ROOT, "archive/.dimension-reflow.json"), encoding="utf-8"))
per_round = defaultdict(int)
for n in reflow.get("nodes") or []:
    nid = str(n.get("id", ""))
    if nid.startswith("LEDGER:"):
        pass
# 从边取 CONTAIN 轮→条目
contain = defaultdict(int)
for e in reflow.get("edges") or []:
    if e.get("relation") == "CONTAIN" and str(e.get("src","")).startswith("ROUND:"):
        contain[e["src"]] += 1
single = [r for r, c in contain.items() if c == 1]
print("\nreflow CONTAIN 轮数=%d 单条目轮=%d: %s" % (len(contain), len(single), sorted(single)))
multi_order = {r: c-1 for r, c in contain.items() if c >= 2}
print("多条目轮（有轮内 ORDER 边）=%d" % len(multi_order))

# 5. 孤立块内 LEDGER 的同层边核验：R228-235 每轮条目数
lat = json.load(open(os.path.join(ROOT, "archive/.abstraction-lattice.json"), encoding="utf-8"))
nodes = {n["id"]: n for n in lat["nodes"]}
edges = lat["edges"]
lvl = {nid: n.get("level") for nid, n in nodes.items()}
led_edges = defaultdict(int)
for e in edges:
    if str(e.get("src","")).startswith("LEDGER:") and str(e.get("dst","")).startswith("LEDGER:"):
        led_edges[e["src"]] += 1
        led_edges[e["dst"]] += 1
for t in (228, 231, 256, 260, 330, 371):
    kids = [e["dst"] for e in edges if e.get("src") == "ROUND:R%d" % t and e.get("relation") == "CONTAIN"]
    deg = {k: led_edges.get(k, 0) for k in kids}
    print("R%d LEDGER 子节点同层度: %s" % (t, deg))