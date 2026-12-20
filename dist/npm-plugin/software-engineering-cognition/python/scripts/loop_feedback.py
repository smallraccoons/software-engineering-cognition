#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loop_feedback · R366 L4 语义反馈图派生（从 growth-ledger 的显式 borrowed_from 生成打字边）。

边界：只从**显式编号引用** borrowed_from 派生，不猜散文；边表示台账条目的借鉴/修复/落地关系，
是"制度学习"投影，不直接证明下一轮 gate 同签名消失（那是 recurrence/receipt 的实证量）。
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import paths as _P  # noqa: E402

GL_REL = "archive/governance/growth-ledger.md"
OUT_REL = "archive/.loop-feedback.json"
ID_RE = re.compile(r"^##\s*(R\d+)\b|\*\*([NMDCR]-\d+)（R(\d+)")
BLOCK_RE = re.compile(r"^\*\*([NMDCR]-\d+)（R(\d+)[^\n]*\n(.*?)(?=\n\*\*[NMDCR]-\d+（|\n##\s|\Z)", re.M | re.S)
REF_RE = re.compile(r"\b([NMDCR]-\d+)\b")


def _src_hash():
    try:
        return hashlib.sha256(_P.eng(GL_REL).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _rel(src_kind, dst_kind, src, dst):
    if src_kind == "C" and dst_kind == "D":
        return "FIXES"
    if src_kind == "C" and dst_kind == "M":
        return "IMPLEMENTS_META"
    if src_kind == "C" and dst_kind == "N":
        return "GROUNDED_IN"
    if src_kind == "D" and dst_kind == "M":
        return "OPERATIONALIZES_META"
    if src_kind == "D" and dst_kind == "N":
        return "DERIVED_FROM_COGNITION"
    if src_kind == "M" and dst_kind == "N":
        return "GENERALIZES_FROM"
    if src_kind == "R":
        return "REFLOWS_TO"
    return "BORROWED_FROM"


def parse(text):
    entries = {}
    for m in BLOCK_RE.finditer(text):
        eid, rnd, body = m.group(1), int(m.group(2)), m.group(3)
        line = next((ln for ln in body.splitlines() if ln.strip().lower().startswith("- borrowed_from:")), "")
        refs = sorted(set(REF_RE.findall(line.split(":", 1)[1] if ":" in line else "")))
        entries[eid] = {"id": eid, "round": rnd, "refs": refs}
    ids = set(entries)
    edges, seen = [], set()
    for e in entries.values():
        for dst in e["refs"]:
            if dst not in ids or dst == e["id"]:
                continue
            rel = _rel(e["id"][0], dst[0], e["id"], dst)
            k = (e["id"], rel, dst)
            if k in seen:
                continue
            seen.add(k)
            dr = (entries.get(dst) or {}).get("round")
            edges.append({"src": e["id"], "dst": dst, "relation": rel, "round": e["round"],
                          "dst_round": dr, "cross_round": bool(dr is not None and dr < e["round"])})
    by_type = {}
    for x in edges:
        by_type[x["relation"]] = by_type.get(x["relation"], 0) + 1
    return {"entries": list(entries.values()), "edges": edges, "n_entries": len(entries),
            "n_edges": len(edges), "by_type": by_type}


def build(root=None):
    try:
        text = _P.eng(GL_REL).read_text(encoding="utf-8")
    except OSError:
        text = ""
    g = parse(text)
    # R367：L1 真实复用观测——只算显式向更早轮条目的跨轮边（同轮引用不算复用上一轮产物）。
    reuse_by_round = {}
    for e in g["edges"]:
        if e.get("cross_round"):
            rd = e.get("round")
            reuse_by_round[rd] = reuse_by_round.get(rd, 0) + 1
    rounds = sorted({e["round"] for e in g["entries"]})
    last10 = rounds[-10:]
    return {"schema": 1, "role": "derived",
            "why": "L4 语义反馈图：从 growth-ledger 显式 borrowed_from 编号派生打字边；含跨轮真实复用读数",
            "boundary": "只证台账显式借鉴/修复/落地关系；不直接证明下一轮 gate 同签名消失；跨轮复用是可复核引用读数，非疗效",
            "n_entries": g["n_entries"], "n_edges": g["n_edges"], "by_type": g["by_type"],
            "n_cross_round": sum(1 for e in g["edges"] if e.get("cross_round")),
            "n_same_round": sum(1 for e in g["edges"] if not e.get("cross_round")),
            "reuse_by_round": {str(k): v for k, v in sorted(reuse_by_round.items())},
            "reuse_rounds_last10": len([r for r in last10 if reuse_by_round.get(r)]),
            "window_last10": last10,
            "edges": g["edges"], "src_hash": _src_hash()}


def write_feedback(root=None):
    d = build(root)
    p = _P.eng(OUT_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def selftest():
    txt = """
## R1 x
**N-1（R1·认知）** 底座认知
- borrowed_from: none
**D-1（R1·缺陷）** 载体=foo
- borrowed_from: N-1, M-1
**M-1（R1·元）** 机制
- borrowed_from: N-1
**C-1（R1·修复）** done
- borrowed_from: D-1, M-1, N-1
**R-1（R1·回流）** reflow
- borrowed_from: C-1
"""
    g = parse(txt)
    rels = {(e["src"], e["relation"], e["dst"]) for e in g["edges"]}
    rows = [("显式编号成边", g["n_edges"] >= 5),
            ("D→M 操作化", ("D-1", "OPERATIONALIZES_META", "M-1") in rels),
            ("C→D 修复", ("C-1", "FIXES", "D-1") in rels),
            ("C→M 实现元机制", ("C-1", "IMPLEMENTS_META", "M-1") in rels),
            ("R 回流", ("R-1", "REFLOWS_TO", "C-1") in rels),
            ("未知引用不入边", all(e["dst"] in {x["id"] for x in g["entries"]} for e in g["edges"]))]
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="L4 semantic feedback typed edges")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows:
            print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    d = write_feedback() if a.write else build()
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("loop-feedback entries=%d edges=%d cross_round=%d reuse_rounds_last10=%s by_type=%s" %
              (d["n_entries"], d["n_edges"], d.get("n_cross_round", 0),
               d.get("reuse_rounds_last10"), d["by_type"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
