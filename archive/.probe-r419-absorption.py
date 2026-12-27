# R419 探针：摘要吸收实践印证链与范式成熟度的关键读数（只读，不写）
import json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def brief(v, n=160):
    s = json.dumps(v, ensure_ascii=False)
    return s[:n] + ("…" if len(s) > n else "")

print("=" * 30, "absorption-audit", "=" * 30)
aa = load("archive/.absorption-audit.json")
print("top keys:", list(aa.keys()))
for k, v in aa.items():
    if isinstance(v, list):
        print("  %s: list[%d]" % (k, len(v)))
    elif isinstance(v, dict):
        print("  %s: dict keys=%s" % (k, list(v.keys())[:12]))
    else:
        print("  %s: %s" % (k, brief(v)))

print("=" * 30, "growth-verification", "=" * 30)
gv = load("archive/.growth-verification.json")
print("top keys:", list(gv.keys()))
for k, v in gv.items():
    if isinstance(v, list):
        print("  %s: list[%d]" % (k, len(v)))
    elif isinstance(v, dict):
        print("  %s: dict keys=%s" % (k, list(v.keys())[:12]))
    else:
        print("  %s: %s" % (k, brief(v)))

print("=" * 30, "say-do-alignment", "=" * 30)
sd = load("archive/.say-do-alignment.json")
print("top keys:", list(sd.keys()))
for k, v in sd.items():
    if isinstance(v, list):
        print("  %s: list[%d]" % (k, len(v)))
    elif isinstance(v, dict):
        print("  %s: dict keys=%s" % (k, list(v.keys())[:12]))
    else:
        print("  %s: %s" % (k, brief(v)))

print("=" * 30, "pattern-governance(脚本口径行139上下文由人读)", "=" * 30)
pg = load("archive/.pattern-governance.json")
print("top keys:", list(pg.keys()))
for k, v in pg.items():
    if isinstance(v, list):
        print("  %s: list[%d]" % (k, len(v)))
        for it in v[:3]:
            print("    ·", brief(it, 200))
    elif isinstance(v, dict):
        print("  %s: dict keys=%s" % (k, list(v.keys())[:12]))
    else:
        print("  %s: %s" % (k, brief(v)))