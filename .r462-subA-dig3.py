# -*- coding: utf-8 -*-
# R462 subA 第三轮只读调查：归属冲突核验 / git 时间线 / 格 CRIT / 脚本实存 / JR 上下文
import json, re, os, subprocess, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

TARGETS = ["R228","R229","R230","R231","R232","R233","R234","R235",
           "R256","R258","R260","R261","R262","R264","R330"]

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def git(*args):
    r = subprocess.run(["git"]+list(args), capture_output=True, text=True,
                       timeout=120, encoding="utf-8", errors="replace")
    return r.stdout

print("="*70)
print("H. growth-ledger：R189/R44/R45 段首行 + 五个争议判据名的台账记载")
print("="*70)
with open("archive/governance/growth-ledger.md", encoding="utf-8") as f:
    gl = f.read()
gl_lines = gl.splitlines()
for t in ["R189","R44","R45"]:
    hits = [(i+1,l) for i,l in enumerate(gl_lines) if re.match(r"^#{2,3}\s*"+t, l)]
    print(f"  轮标题 {t}: {hits if hits else '无轮标题'}")
    for ln, l in hits[:2]:
        print(f"      L{ln}: {l[:180]}")
print()
for probe in ["check_cognition_topology","cognition_topology","check_redemption",
              "redemption_integrity","check_meta_gap","meta_gap",
              "check_coordinate_authority","check_struct_alignment","semantic_alignment",
              "rule_redemption","law_cultivation","task_priority","spiral_run"]:
    hits = [(i+1, l.strip()[:200]) for i, l in enumerate(gl_lines) if probe in l]
    print(f"  growth-ledger 含 '{probe}': {len(hits)} 行")
    for ln, txt in hits[:4]:
        print(f"      L{ln}: {txt}")

print()
print("="*70)
print("I. audit-log.md 同样探针")
print("="*70)
with open("archive/governance/audit-log.md", encoding="utf-8") as f:
    al_lines = f.read().splitlines()
for probe in ["check_cognition_topology","cognition_topology","check_redemption",
              "check_meta_gap","check_coordinate_authority","check_struct_alignment",
              "rule_redemption","law_cultivation"]:
    hits = [(i+1, l.strip()[:180]) for i, l in enumerate(al_lines) if probe in l]
    print(f"  audit-log 含 '{probe}': {len(hits)} 行")
    for ln, txt in hits[:3]:
        print(f"      L{ln}: {txt}")

print()
print("="*70)
print("J. git 时间线：首末提交 / R241-R246 日期 / 2026-12-12 当日提交")
print("="*70)
out = git("log","--all","reverse","--format=%h|%ad|%s","--date=short")
lines = out.strip().splitlines()
print(f"  总提交 {len(lines)}；首3条:")
for l in lines[:3]: print("    ", l[:130])
print("  末3条:")
for l in lines[-3:]: print("    ", l[:130])
print("  R241-R246 提交日期:")
for l in lines:
    if re.search(r"R24[1-6]", l):
        print("    ", l[:130])
print("  2026-12-12 当日提交（--since/--until 精确日）:")
out2 = git("log","--all","--format=%h|%ad|%s","--date=iso","--since=2026-12-12T00:00:00","--until=2026-12-12T23:59:59")
print(out2 if out2.strip() else "    无")
print("  2026-12-13 至 2026-12-18:")
out3 = git("log","--all","--format=%h|%ad|%s","--date=iso","--since=2026-12-13T00:00:00","--until=2026-12-18T23:59:59","--max-count","30")
print(out3 if out3.strip() else "    无")

print()
print("="*70)
print("K. 格中 CRIT 节点：是否有锚这 15 轮的（应 0）；ROUND 节点出边概况")
print("="*70)
al = load("archive/.abstraction-lattice.json")
def find_all(o):
    res = []
    def rec(x):
        if isinstance(x, dict):
            res.append(x)
            for v in x.values(): rec(v)
        elif isinstance(x, list):
            for v in x: rec(v)
    rec(o)
    return res
objs = find_all(al)
crit_nodes = [o for o in objs if str(o.get("id","")).startswith("CRIT:")]
print(f"  CRIT 节点总数: {len(crit_nodes)}")
hits15 = [o for o in crit_nodes if any(re.search(r"\b"+t+r"\b", json.dumps(o, ensure_ascii=False)) for t in TARGETS)]
print(f"  其中提及 15 轮的: {len(hits15)}")
for o in hits15[:10]:
    print("    ", json.dumps(o, ensure_ascii=False)[:220])
# CRIT 节点的 derived/来源字段样例
if crit_nodes:
    print("  CRIT 样例:", json.dumps(crit_nodes[0], ensure_ascii=False)[:300])
# ROUND 节点与其边
edges = [o for o in objs if "from" in o and "to" in o] or [o for o in objs if "src" in o and "dst" in o]
print(f"  边对象数（from/to 或 src/dst 形态）: {len(edges)}")
if edges:
    print("  边样例:", json.dumps(edges[0], ensure_ascii=False)[:220])
    # 找 ROUND:R228 相关边
    for t in ["R228","R256","R330"]:
        e = [x for x in edges if t in json.dumps(x, ensure_ascii=False)]
        print(f"  含 {t} 的边: {len(e)}")
        for x in e[:5]:
            print("     ", json.dumps(x, ensure_ascii=False)[:200])

print()
print("="*70)
print("L. scripts/ 实存核验（这些轮声称产出的脚本）")
print("="*70)
for s in ["task_priority.py","time_dependence.py","cognition_topology.py","spiral_run.py",
          "rule_redemption.py","redemption_integrity.py","law_cultivation.py",
          "meta_gap.py","semantic_alignment.py","active_cognition_loop.py"]:
    p = os.path.join("scripts", s)
    print(f"  scripts/{s}: {'存在' if os.path.exists(p) else '不存在'}"
          + (f" ({os.path.getsize(p)} bytes)" if os.path.exists(p) else ""))
for a in ["archive/.law-semantic-map.json","archive/.coordinate-authority.json",
          "archive/.law-cultivation-map.json","archive/.cognition-topology.json",
          "archive/governance/spiral-authorization.json"]:
    print(f"  {a}: {'存在' if os.path.exists(a) else '不存在'}")

print()
print("="*70)
print("M. joint-reviews.md 中 15 轮的上下文（每处 1 行）")
print("="*70)
with open("archive/governance/joint-reviews.md", encoding="utf-8") as f:
    jr_lines = f.read().splitlines()
for t in TARGETS:
    hits = [(i+1, l.strip()[:200]) for i, l in enumerate(jr_lines) if re.search(r"\b"+t+r"\b", l)]
    print(f"  {t}: {len(hits)} 行")
    for ln, txt in hits[:3]:
        print(f"      L{ln}: {txt}")

print()
print("="*70)
print("N. growth-ledger 15 轮的轮标题行（### / ## 形态）")
print("="*70)
for t in TARGETS:
    hits = [(i+1, l.strip()[:160]) for i, l in enumerate(gl_lines)
            if re.match(r"^#{2,4}\s*"+t+r"\b", l) or re.match(r"^#{2,4}.*\b"+t+r"\b", l)]
    print(f"  {t}: {hits if hits else '无标题行'}")

print("\n完成。")