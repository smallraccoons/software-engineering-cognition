# -*- coding: utf-8 -*-
# R462 subA 第二轮只读调查：判据名反查 / audit-log / git 全文 / archive 轮文件
import json, re, os, subprocess, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

TARGETS = ["R228","R229","R230","R231","R232","R233","R234","R235",
           "R256","R258","R260","R261","R262","R264","R330"]

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

print("="*70)
print("A. criteria-index 全字段扫描：15 轮是否在任何字段被提及（含 desc）")
print("="*70)
ci = load("archive/.criteria-index.json")
crits = ci.get("criteria", {})
pat = re.compile(r"\b(R(?:228|229|230|231|232|233|234|235|256|258|260|261|262|264|330))\b")
for name, c in crits.items():
    s = json.dumps(c, ensure_ascii=False)
    hits = sorted(set(pat.findall(s)))
    if hits:
        print(f"  {name}: 提及 {hits}")
        for h in hits:
            # 打印含该轮号的字段片段
            for m in re.finditer(re.escape(h), s):
                frag = s[max(0,m.start()-100):m.start()+120]
                print(f"      …{frag}…")
                break

print()
print("="*70)
print("B. criteria-index 中这些轮产出的判据是否存在（按名字反查）")
print("="*70)
names_probe = ["redemption","rule_redemption","law_cultivation","meta_gap",
               "semantic_alignment","coordinate","topo","cultivation","integrity"]
for nm in names_probe:
    found = [k for k in crits if nm in k.lower()]
    print(f"  含 '{nm}' 的判据名: {found if found else '无'}")
    for k in found:
        c = crits[k]
        print(f"      {k}: derived_by={c.get('derived_by')!r} origin={json.dumps(c.get('origin'), ensure_ascii=False)[:200]}")

print()
print("="*70)
print("C. audit-log.md 中 R231-R235 / R228-R230 段")
print("="*70)
al_path = "archive/governance/audit-log.md"
if os.path.exists(al_path):
    with open(al_path, encoding="utf-8") as f:
        lines = f.readlines()
    print(f"audit-log.md 行数: {len(lines)}")
    for t in TARGETS:
        hits = [(i+1, l.rstrip()) for i, l in enumerate(lines) if re.search(r"\b"+t+r"\b", l)]
        print(f"  {t}: {len(hits)} 行")
        for ln, txt in hits[:5]:
            print(f"      L{ln}: {txt[:200]}")
else:
    print("  audit-log.md 不存在")

print()
print("="*70)
print("D. joint-reviews.md / spiral-last-run.json 中轮号")
print("="*70)
for p in ["archive/governance/joint-reviews.md", "archive/governance/spiral-last-run.json",
          "archive/governance/practice-loop.jsonl", "archive/governance/deposit-ledger.jsonl",
          "archive/governance/carrier-lifecycle.jsonl"]:
    if not os.path.exists(p):
        print(f"  {p}: 不存在"); continue
    with open(p, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    row = []
    for t in TARGETS:
        n = len(re.findall(r"\b"+t+r"\b", txt))
        if n: row.append(f"{t}×{n}")
    print(f"  {p}: {', '.join(row) if row else '15 轮均未出现'}")

print()
print("="*70)
print("E. git：R330 命中提交的完整信息 + 2026-12-12 前后提交 + 总提交数")
print("="*70)
def git(*args):
    r = subprocess.run(["git"]+list(args), capture_output=True, text=True,
                       timeout=120, encoding="utf-8", errors="replace")
    return r.stdout
print("--- git log --all --oneline | wc:")
out = git("log","--all","--oneline")
print(f"  总提交数: {len(out.strip().splitlines())}")
print("--- 8a81d2c 完整信息:")
print(git("show","--stat","--no-patch","8a81d2c")[:1500])
print("--- 含 R228-R235 任一轮号的提交（--grep 多模式）:")
out2 = git("log","--all","--oneline","--grep=R23","--grep=R22","--grep=R25","--grep=R26","--grep=R330","-i","--max-count","30")
print(out2 if out2.strip() else "  无")
print("--- 2026-12-12 至 2026-12-19 的提交:")
out3 = git("log","--all","--oneline","--since=2026-12-11","--until=2026-12-20","--max-count","40")
print(out3 if out3.strip() else "  无")

print()
print("="*70)
print("F. archive 轮文件内容摘要（R228/R230 三个文件 + 找 R229/R231-R235/R256+ 文件）")
print("="*70)
for fn in ["archive/2026-12-12-R228-A2三域四格最小实验.md",
           "archive/2026-12-12-R228-认知成长自动常态机制.md",
           "archive/2026-12-12-R230-认知载体生长·授权触发·决策收束.md"]:
    if os.path.exists(fn):
        with open(fn, encoding="utf-8", errors="replace") as f:
            head = f.read(600)
        print(f"--- {fn} (前600字):")
        print(head.replace("\n"," ")[:600])
        print()

print()
print("="*70)
print("G. dimension-reflow：每轮锚定的 LEDGER 节点完整清单（去重）")
print("="*70)
dr = load("archive/.dimension-reflow.json")
def find_nodes(o):
    res = []
    def rec(x):
        if isinstance(x, dict):
            if str(x.get("id","")).startswith("LEDGER:") or str(x.get("id","")).startswith("ROUND:"):
                res.append(x)
            for v in x.values(): rec(v)
        elif isinstance(x, list):
            for v in x: rec(v)
    rec(o)
    return res
nodes = find_nodes(dr)
seen = set()
for t in TARGETS:
    anchors = []
    for n in nodes:
        if n.get("id") in seen: continue
        if n.get("dimension") == t or (n.get("basis","") == f"轮次锚 {t}"):
            seen.add(n.get("id"))
            anchors.append(n["id"])
    print(f"  {t}: 锚定节点 = {anchors}")

print("\n完成。")