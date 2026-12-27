# -*- coding: utf-8 -*-
# R462 subA 只读调查脚本：15 个未引用轮的实践痕迹挖掘
# 铁律：只读，不改任何文件。
import json, re, os, subprocess, sys, io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

TARGETS = ["R228","R229","R230","R231","R232","R233","R234","R235",
           "R256","R258","R260","R261","R262","R264","R330"]

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

print("="*70)
print("面1: criteria-index.json — derived_by 引用全景")
print("="*70)
ci = load("archive/.criteria-index.json")
crits = ci.get("criteria", {})
print(f"判据总数: {len(crits)}")

# 收集所有 derived_by 类字段与 origin.round / origin.at 中出现的轮号
round_pat = re.compile(r"R(\d{2,3})\b")
derived_rounds = {}   # round -> [criterion names]
for name, c in crits.items():
    hits = set()
    def scan(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                scan(v, path + "." + k)
        elif isinstance(obj, list):
            for v in obj:
                scan(v, path + "[]")
        elif isinstance(obj, str):
            for m in round_pat.finditer(obj):
                hits.add("R" + m.group(1))
    scan(c)
    for r in hits:
        derived_rounds.setdefault(r, []).append(name)

# 但上面扫了所有字段；重点看 derived_by 与 origin 字段
db_rounds = {}
origin_rounds = {}
for name, c in crits.items():
    db = c.get("derived_by")
    if isinstance(db, str):
        for m in round_pat.finditer(db):
            db_rounds.setdefault("R"+m.group(1), []).append(f"{name}(derived_by={db})")
    org = c.get("origin")
    if isinstance(org, dict):
        for fld in ("round", "at"):
            v = org.get(fld)
            if isinstance(v, str):
                for m in round_pat.finditer(v):
                    origin_rounds.setdefault("R"+m.group(1), []).append(f"{name}(origin.{fld}={v})")

all_ref_rounds = sorted(set(list(db_rounds) + list(origin_rounds)),
                        key=lambda r: int(r[1:]))
print(f"\n被 criteria-index 引用的轮（derived_by 或 origin）共 {len(all_ref_rounds)} 个:")
print("  " + ", ".join(all_ref_rounds))
print("\n逐轮对照（目标 15 轮是否在其中）:")
for t in TARGETS:
    in_db = db_rounds.get(t, [])
    in_org = origin_rounds.get(t, [])
    print(f"  {t}: derived_by引用={len(in_db)}  origin引用={len(in_org)}"
          + (f"  明细={in_db+in_org}" if (in_db or in_org) else ""))

print("\n被引用轮的判据示例（对照，前 40 条引用关系）:")
cnt = 0
for r in all_ref_rounds:
    for src in db_rounds.get(r, []) + origin_rounds.get(r, []):
        print(f"  {r} <- {src}")
        cnt += 1
        if cnt >= 40:
            break
    if cnt >= 40:
        break

print()
print("="*70)
print("面2: dimension-reflow.json — 这 15 轮锚了什么")
print("="*70)
dr = load("archive/.dimension-reflow.json")
dr_text = json.dumps(dr, ensure_ascii=False)
for t in TARGETS:
    # 找包含该轮号的片段
    idxs = [m.start() for m in re.finditer(t, dr_text)]
    if not idxs:
        print(f"  {t}: 未出现")
    else:
        print(f"  {t}: 出现 {len(idxs)} 次")
        for i in idxs[:4]:
            snippet = dr_text[max(0,i-120):i+160].replace("\n"," ")
            print(f"      …{snippet}…")

print()
print("="*70)
print("面3: abstraction-lattice.json — LEDGER 节点 basis 含这些轮")
print("="*70)
al = load("archive/.abstraction-lattice.json")

def walk_nodes(obj, path="root"):
    """递归找所有 dict，凡含 id 或 basis/source 字段的节点都检查。"""
    results = []
    def rec(o, p):
        if isinstance(o, dict):
            yield o, p
            for k, v in o.items():
                yield from rec(v, p + "." + k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                yield from rec(v, p + f"[{i}]")
    for o, p in rec(obj, path):
        results.append((o, p))
    return results

all_nodes = walk_nodes(al)
print(f"格 JSON 递归对象总数: {len(all_nodes)}")

# 先看节点结构样例
sample = None
for o, p in all_nodes:
    if isinstance(o.get("id"), str) and ("LEDGER" in str(o.get("cell","")) or "LEDGER" in str(o.get("type","")) or str(o.get("id","")).startswith("LEDGER")):
        sample = (o, p); break
if sample:
    print("LEDGER 节点样例:", json.dumps(sample[0], ensure_ascii=False)[:500], "@", sample[1])

ledger_hits = {}
for t in TARGETS:
    hits = []
    for o, p in all_nodes:
        s = json.dumps(o, ensure_ascii=False)
        # 只在 basis / source / evidence 字段里找轮号，避免 id 误报
        for fld in ("basis","source","evidence","desc","note","why"):
            v = o.get(fld)
            if isinstance(v, str) and re.search(r"\b"+t+r"\b", v):
                hits.append((o.get("id") or p, fld, v[:200]))
                break
    ledger_hits[t] = hits
    if hits:
        print(f"  {t}: {len(hits)} 个节点字段命中")
        for hid, fld, v in hits[:6]:
            print(f"      id={hid} [{fld}] {v}")
    else:
        print(f"  {t}: 无命中")

print()
print("="*70)
print("面4: growth-ledger.md — 轮号搜索")
print("="*70)
gl_path = "archive/governance/growth-ledger.md"
with open(gl_path, encoding="utf-8") as f:
    gl_lines = f.readlines()
print(f"growth-ledger.md 总行数: {len(gl_lines)}")
for t in TARGETS:
    hits = [(i+1, l.rstrip()) for i, l in enumerate(gl_lines) if re.search(r"\b"+t+r"\b", l)]
    print(f"  {t}: {len(hits)} 行命中")
    for ln, txt in hits[:8]:
        print(f"      L{ln}: {txt[:220]}")

print()
print("="*70)
print("面5: git log — 提交提及这些轮号")
print("="*70)
for t in TARGETS:
    try:
        out = subprocess.run(["git","log","--all","--oneline","--grep="+t,
                              "-i","--max-count","10"],
                             capture_output=True, text=True, timeout=60,
                             encoding="utf-8", errors="replace")
        lines = [l for l in out.stdout.strip().splitlines() if l.strip()]
        if lines:
            print(f"  {t}: {len(lines)} 条提交")
            for l in lines[:6]:
                print(f"      {l}")
        else:
            print(f"  {t}: 无提交提及")
    except Exception as e:
        print(f"  {t}: git 查询失败 {e}")

print("\n完成。")