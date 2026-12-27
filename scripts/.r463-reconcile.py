# -*- coding: utf-8 -*-
"""R463 临时对勘分析：writer 戳/时间不可能判据 → 台账创建轮候选。只读、不写盘。"""
import io, json, re, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "archive", "governance", "growth-ledger.md")
import paths as _P  # 引擎资产用 paths.eng（SS 作用域）
INDEX = str(_P.eng("archive", ".criteria-index.json"))

WRITER_STAMP = re.compile(r"(criteria_sv\.py|scope_check|trace_defect\.py)\s*:?\s*R\d+")
ROUND_RE = re.compile(r"R(\d+)")

ledger = io.open(LEDGER, encoding="utf-8").read()
idx = json.load(io.open(INDEX, encoding="utf-8"))
crit = idx.get("criteria") or {}

# 解析台账条目：锚 **X-nnn（Ryyy）** 起、至下一锚/轮标题止的文本块。
anchor_re = re.compile(r"\*\*([NMDCR])-(\d+)（R(\d+)）\*\*")
anchors = [(m.start(), m.group(1), int(m.group(2)), int(m.group(3))) for m in anchor_re.finditer(ledger)]
blocks = []  # (round, prefix, num, text)
for i, (pos, pfx, num, rnd) in enumerate(anchors):
    end = anchors[i + 1][0] if i + 1 < len(anchors) else len(ledger)
    blocks.append((rnd, pfx, num, ledger[pos:end]))
# 轮标题也记（## R330 ...）作弱候选
for m in re.finditer(r"^#{2,3}\s*R(\d+)\b", ledger, re.M):
    rnd = int(m.group(1))
    end = ledger.find("\n## ", m.end())
    blocks.append((rnd, "H", 0, ledger[m.start():end if end > 0 else len(ledger)]))

def defects():
    out = []
    for name, v in crit.items():
        if not isinstance(v, dict):
            continue
        db = str(v.get("derived_by") or "")
        bf = v.get("born_from")
        def _r(s):
            m = ROUND_RE.search(str(s or "")); return int(m.group(1)) if m else None
        bfr, dbr = _r(bf), _r(db)
        stamped = bool(WRITER_STAMP.search(db))
        impossible = bool(bfr and dbr and dbr < bfr)
        if stamped or impossible:
            out.append((name, db, bf, stamped, impossible))
    return out

def ledger_candidates(name, blocks):
    """判据名（含去 check_ 词干、脚本名）在台账条目中的提及 → 轮候选。"""
    stem = name[6:] if name.startswith("check_") else name
    toks = [name, stem]
    hits = {}
    for rnd, pfx, num, text in blocks:
        for tk in toks:
            if tk and tk in text:
                # 强信号：条目正文明载「新增判据/新增检测判据 name」
                strong = ("新增判据" in text and tk in text) or ("新增检测判据" in text and tk in text)
                hits.setdefault(rnd, []).append((pfx, num, strong, tk))
                break
    return hits

ds = defects()
print("缺陷判据总数（writer戳 ∪ 时间不可能）:", len(ds))
print("=" * 70)
for name, db, bf, stamped, impossible in sorted(ds, key=lambda x: x[0]):
    hits = ledger_candidates(name, blocks)
    cand = sorted(hits.keys())
    strong = sorted([r for r, lst in hits.items() if any(s for _, _, s, _ in lst)])
    tag = "戳" if stamped else ""
    tag += "时" if impossible else ""
    print("%-34s [%s] db=%-26s born=%-6s 台账提及轮=%s 强信号轮=%s"
          % (name, tag, db[:26], bf or "—", cand[:8], strong[:5]))
