# R419 探针2：生长验证 21 条 verified 的证据成色＋吸收审计分级分布＋知行失配明细（只读）
import json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def brief(v, n=300):
    s = json.dumps(v, ensure_ascii=False)
    return s[:n] + ("…" if len(s) > n else "")

gv = load("archive/.growth-verification.json")
print("=" * 25, "GV protocol", "=" * 25)
print(brief(gv.get("protocol"), 900))
print()
print("=" * 25, "GV verified 21 条明细", "=" * 25)
for i, e in enumerate(gv.get("verified", [])):
    if isinstance(e, dict):
        name = e.get("sub") or e.get("gap") or e.get("name") or e.get("id") or "?"
        print("[%02d] %s" % (i, name))
        for k, v in e.items():
            if k in ("sub", "gap", "name", "id"):
                continue
            print("     %s: %s" % (k, brief(v, 260)))
    else:
        print("[%02d] %s" % (i, brief(e, 300)))
print()
print("=" * 25, "GV coverage", "=" * 25)
print(brief(gv.get("coverage"), 400))

aa = load("archive/.absorption-audit.json")
print()
print("=" * 25, "absorption-audit 9 系统分级分布", "=" * 25)
from collections import Counter
tot = Counter()
for s in aa.get("systems", []):
    name = s.get("system") or s.get("name") or "?"
    subs = s.get("subs") or s.get("sub_mechanisms") or s.get("children") or []
    lv = Counter()
    bearing_met = 0
    bearing_all = 0
    for c in subs:
        l = c.get("level")
        lv[l] += 1
        tot[l] += 1
        if c.get("bearing"):
            bearing_all += 1
            if c.get("met_target"):
                bearing_met += 1
    print("%-34s subs=%-3d 级分布=%s 承重=%d/%d达标" % (
        name, len(subs), dict(sorted(lv.items(), key=lambda x: str(x[0]))), bearing_met, bearing_all))
    for k in ("shallow_gaps", "unclosed", "l5_reflow", "gap"):
        if k in s and s[k]:
            print("     %s: %s" % (k, brief(s[k], 260)))
print("全局级分布:", dict(sorted(tot.items(), key=lambda x: str(x[0]))))
for k in ("shallow_gaps", "unclosed"):
    if k in aa:
        print("audit.%s: %s" % (k, brief(aa[k], 400)))

sd = load("archive/.say-do-alignment.json")
print()
print("=" * 25, "say-do gap_counts + 失配单元", "=" * 25)
print("gap_counts:", brief(sd.get("gap_counts"), 300))
for u in sd.get("units", []):
    if isinstance(u, dict):
        st = u.get("status") or u.get("verdict") or u.get("alignment")
        if st and st not in ("ALIGNED", "aligned", "OK", "ok", "MATCH"):
            print("  ·", brief(u, 320))