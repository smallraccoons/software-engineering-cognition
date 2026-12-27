#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pattern_governance · R396 模式治理评估（manifest 驱动，不逐载体写检查）。

读 archive/governance/carrier-manifest.json（载体声明+模式版本），对照现实现状（RL/CL/PL），
输出 archive/.pattern-governance.json：每载体 adoption 0-5、breadth/depth/freshness/evidence；
gate 经 remaining_work 出 PG row。评估的是“模式是否被采用”而非“有没有这个文件”。
"""
import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_REL = "archive/governance/carrier-manifest.json"
VIEW_REL = "archive/.pattern-governance.json"
FILES = ["archive/.ref-lifecycle.json", "archive/.carrier-lifecycle.json", "archive/.practice-loop.json"]


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load(root, rel):
    try:
        return json.loads((Path(root) / rel).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _sha(root, paths):
    h = hashlib.sha256()
    for rel in paths:
        try:
            h.update((Path(root) / rel).read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:16]


def _substantive_counts(root):
    out = {}
    try:
        for line in (Path(root) / "archive/governance/carrier-lifecycle.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("event") == "review" and not str(e.get("reviewer") or "").startswith("auto:"):
                cid = str(e.get("object") or "").split(":")[0]
                out[cid] = out.get(cid, 0) + 1
    except Exception:
        pass
    return out


def evaluate(root):
    root = Path(root)
    man = _load(root, MANIFEST_REL)
    rl = _load(root, "archive/.ref-lifecycle.json")
    cl = _load(root, "archive/.carrier-lifecycle.json")
    pl = _load(root, "archive/.practice-loop.json")
    rls = rl.get("summary") or {}
    cls = cl.get("summary") or {}
    objs = cl.get("objects") or []
    crits = [o for o in objs if o.get("carrier") == "criteria"]
    docks = [o for o in objs if o.get("carrier") == "docket"]
    reviewed_c = sum(1 for o in crits if o.get("last_reviewed"))
    reviewed_d = sum(1 for o in docks if o.get("last_reviewed"))
    carriers = []
    subcnt = _substantive_counts(root)
    for c in (man.get("carriers") or []):
        cid = c.get("carrier")
        row = {"carrier": cid, "status": c.get("status"), "declared_adoption": c.get("adoption", 0),
               "gate_row": c.get("gate_row") or "", "owner": c.get("owner") or "", "night_watchman": bool(c.get("night_watchman"))}
        if cid == "references":
            row.update({"objects": rls.get("docs", 0), "registered": rls.get("registered", 0),
                        "review_due": rls.get("review_due", 0), "cases": f"promote={rls.get('promoted_blocks',0)},retire={rls.get('retired_cold',0)},access={rls.get('access_records',0)}"})
            evidence = [rls.get("registered", 0) > 0, bool(c.get("gate_row")), (rls.get("promoted_blocks", 0) + rls.get("retired_cold", 0)) > 0, rls.get("access_records", 0) > 0]
        elif cid in ("criteria", "docket", "mechanism", "growth"):
            arr = crits if cid == "criteria" else (docks if cid == "docket" else [o for o in objs if o.get("carrier") == cid])
            n = len(arr); reg = sum(1 for o in arr if o.get("registered")); rev = sum(1 for o in arr if o.get("last_reviewed"))
            row.update({"objects": n, "registered": reg, "review_due": sum(1 for o in arr if o.get("review_due")), "cases": f"reviewed={rev}"})
            evidence = [reg > 0, bool(c.get("gate_row")), rev > 0, False]
        elif cid == "pil":
            row.update({"objects": pl.get("n", 0), "registered": pl.get("n", 0), "review_due": 0,
                        "cases": f"accepted={pl.get('counts',{}).get('accepted',0)},external={pl.get('external_acceptance',0)}"})
            evidence = [pl.get("n", 0) > 0, bool(c.get("gate_row")), (pl.get("counts", {}).get("accepted", 0) > 0), pl.get("external_acceptance", 0) > 0]
        else:
            row.update({"objects": 0, "registered": 0, "review_due": 0, "cases": "not migrated"})
            evidence = [False, bool(c.get("gate_row")), False, False]
        # adoption score: manifest declared 1 + evidence bits (registered/gate/case/use) => 0..5
        auto = 1 if cid == "references" else 0
        row["evidence"] = {"registered": evidence[0], "gate": evidence[1], "case": evidence[2], "use": evidence[3], "auto": bool(auto)}
        row["adoption"] = min(5, (1 if c.get("status") else 0) + sum(1 for x in evidence if x) + auto)
        # R407：程序性 vs 实质吸收拆分。auto:class-rule 批量 keep 不计“实质案例”；实质复审覆盖率<50% 不计实质案例。
        nobj = row.get("objects", 0) or 0
        if cid == "references":
            _actual = (rls.get("promoted_blocks", 0) + rls.get("retired_cold", 0) + rls.get("access_records", 0)) > 0
            row["substantive_reviews"] = 1 if _actual else 0
            row["substantive_coverage"] = 1.0 if _actual else 0.0
            _scase = _actual
        elif cid == "pil":
            _acc = (pl.get("counts") or {}).get("accepted", 0)
            _scase = _acc > 0
            row["substantive_reviews"] = _acc
            row["substantive_coverage"] = 1.0 if _scase else 0.0
        else:
            _sub = subcnt.get(cid, 0)
            row["substantive_reviews"] = _sub
            row["substantive_coverage"] = round(_sub / max(1, nobj), 3)
            _scase = row["substantive_coverage"] >= 0.5
        row["substantive_case"] = bool(_scase)
        _agg = 1 if _scase else 0
        _use_auto = 1 if (evidence[3] or auto or cid == "references") else 0
        row["adoption_substantive"] = min(5, (1 if c.get("status") else 0) + (1 if row.get("registered", 0) > 0 else 0) + (1 if c.get("gate_row") else 0) + _agg + _use_auto)
        row["gap"] = "none" if row["adoption_substantive"] >= 5 else ("use/auto/retire" if cid == "references" else "substantive review coverage/use/retire")
        carriers.append(row)
    n = max(1, len(carriers))
    total = sum(x["adoption"] for x in carriers)
    total_sub = sum(x["adoption_substantive"] for x in carriers)
    breadth = round(sum(1 for x in carriers if x["gate_row"]) / n, 3)
    depth = round(total / (5.0 * n), 3)
    depth_sub = round(total_sub / (5.0 * n), 3)
    golden = sum(1 for x in carriers if x["status"] == "golden-path")
    migrated = sum(1 for x in carriers if x["status"] in ("golden-path", "registered", "task-loop"))
    d = {"schema": 1, "role": "derived", "at": _now(), "version": (man.get("version") or ""),
         "src_hash": _sha(root, [MANIFEST_REL] + FILES),
         "patterns": [p.get("id") for p in (man.get("patterns") or [])],
         "summary": {"carriers": len(carriers), "golden_path": golden, "migrated": migrated,
                     "not_migrated": len(carriers) - migrated, "breadth": breadth, "depth": depth,
                     "depth_substantive": depth_sub, "adoption_avg": round(total / n, 2),
                     "adoption_avg_substantive": round(total_sub / n, 2),
                     "substantive_reviews_total": sum(x.get("substantive_reviews", 0) for x in carriers),
                     "auto_reviews_total": sum(1 for _ in []) if False else None,
                     "patterns": len(man.get("patterns") or [])},
         "evaluation": {"breadth": "有 gate row/声明覆盖的载体占比", "depth": "程序性 adoption/5 均值（声明+登记+gate+案例+use+auto）", "depth_substantive": "实质 adoption_substantive/5 均值（auto:class-rule keep 不计实质案例；实质复审覆盖<50% 不计）",
                        "maturity": "L0 未迁/L1 声明/L2 登记+gate/L3 实审案例/L4 use+跨轮/L5 自动+可恢复+守夜人"},
         "carriers": carriers}
    return d


def write_view(root):
    d = evaluate(root); p = Path(root) / VIEW_REL; p.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if old.get("src_hash") == d["src_hash"] and old.get("carriers") == d["carriers"]:
            return old
    except Exception:
        pass
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"); return d


def check(root):
    root = Path(root); errors, warnings, rows = [], [], []
    manp, viewp = root / MANIFEST_REL, root / VIEW_REL
    if not manp.exists() and not viewp.exists():
        rows.append({"item": "PG", "level": "观测", "doc": "未启用", "guard": "无manifest", "note": "模式治理manifest未建"}); return errors, warnings, rows
    if not manp.exists():
        errors.append("模式治理manifest缺失：archive/governance/carrier-manifest.json")
    try:
        v = json.loads(viewp.read_text(encoding="utf-8"))
    except Exception:
        v = None
    if v is None:
        # R475 非实例修复：「缺失」→「未生成」，对齐其他派生视图措辞（抽象格/认知拓扑网均
        # 报「未生成」）。_derivable 过滤词表只认「未生成」——fresh 包的派生视图未生成属预期
        # （能力不带历史·--write-view 可再生），旧「缺失」措辞漏过滤致 PKA K1 误判真错。
        errors.append("模式治理视图未生成：须 pattern_governance.py --write-view")
    elif v.get("src_hash") != _sha(root, [MANIFEST_REL] + FILES):
        errors.append("模式治理视图陈旧：src_hash!=现行")
    d = evaluate(root); s = d["summary"]
    # manifest 声明 golden-path 但实际未登记 → 错；未迁载体只报数
    for c in d["carriers"]:
        if c["status"] == "golden-path" and c["registered"] < c["objects"]:
            errors.append("模式治理：%s声明golden-path但登记不全(%d/%d)" % (c["carrier"], c["registered"], c["objects"]))
    if s["not_migrated"]:
        warnings.append("模式治理：%d/%d 载体未迁移（%s）；breadth=%.2f depth=%.2f" % (
            s["not_migrated"], s["carriers"], "、".join(c["carrier"] for c in d["carriers"] if c["status"] == "not_migrated"), s["breadth"], s["depth"]))
    rows.append({"item": "PG", "level": "观测", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（manifest/视图缺失或陈旧、golden-path登记不全）；未迁载体WARN",
                 "note": "模式治理：载体%d（golden-path%d/已迁%d/未迁%d）；breadth=%.2f depth_proc=%.2f depth_sub=%.2f adoption_avg=%.2f/%.2f；patterns=%d；程序性≠实质（auto:class-rule keep不计实质案例）" % (
                     s["carriers"], s["golden_path"], s["migrated"], s["not_migrated"], s["breadth"], s["depth"], s["depth_substantive"], s["adoption_avg"], s["adoption_avg_substantive"], s["patterns"])})
    return errors, warnings, rows


def selftest():
    import tempfile
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    tmp = Path(tempfile.mkdtemp(prefix="pattern_governance_selftest_"))
    (tmp / "archive/governance").mkdir(parents=True)
    (tmp / MANIFEST_REL).write_text(json.dumps({"version": "t", "patterns": [{"id": "lifecycle-v1"}], "carriers": [
        {"carrier": "references", "status": "golden-path", "gate_row": "RL", "owner": "a", "adoption": 5},
        {"carrier": "mechanism", "status": "not_migrated", "gate_row": "", "owner": "a", "adoption": 0}]}), encoding="utf-8")
    (tmp / "archive/.ref-lifecycle.json").write_text(json.dumps({"summary": {"docs": 2, "registered": 2, "review_due": 0, "promoted_blocks": 1, "retired_cold": 0, "access_records": 1}}), encoding="utf-8")
    (tmp / "archive/.carrier-lifecycle.json").write_text(json.dumps({"summary": {}, "objects": []}), encoding="utf-8")
    (tmp / "archive/.practice-loop.json").write_text(json.dumps({"n": 0, "counts": {}, "external_acceptance": 0}), encoding="utf-8")
    write_view(tmp); d = evaluate(tmp)
    rep(d["summary"]["carriers"] == 2 and d["summary"]["breadth"] == 0.5, "breadth评估")
    e, w, r = check(tmp)
    rep(not e and any("未迁移" in x for x in w), "未迁载体WARN而非ERROR")
    (tmp / "archive/.ref-lifecycle.json").write_text(json.dumps({"summary": {"docs": 3, "registered": 1, "review_due": 0, "promoted_blocks": 0, "retired_cold": 0, "access_records": 0}}), encoding="utf-8")
    write_view(tmp); e, w, r = check(tmp)
    rep(any("golden-path" in x for x in e), "golden-path登记不全被判错")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R396 模式治理评估（manifest驱动）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write-view", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL"); return 0 if ok else 1
    if a.write_view:
        d = write_view(a.root); print("pattern governance breadth=%.2f depth=%.2f carriers=%d" % (d["summary"]["breadth"], d["summary"]["depth"], d["summary"]["carriers"])); return 0
    print(json.dumps(evaluate(a.root), ensure_ascii=False, indent=1)[:6000]); return 0


if __name__ == "__main__":
    sys.exit(main())
