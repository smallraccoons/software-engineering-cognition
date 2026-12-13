#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""candidate_feed · 候选律的消费点派生（R242）

## 判据量

一条候选律"是否已被判据援引"。可核来源只有一个：`.criteria-index.json` 的
`criteria[*].method`——判据自报实现了哪几条律（该字段由 cell→族映射产出，
不是描述性标签）。有援引＝有实现声明；没有援引＝没有消费点。

## 它不做什么

- 不猜消费者：没有援引就返回空，绝不写"看起来像"的判据名；
- 不创造边：写回的只是已存在的援引关系，把 state.json 的 `gate_consumer`
  派生出来（此前全靠人手填，A8/A11 各填过一次）；
- 不判晋级：晋级仍须 count>=3 + R301 + R2 签核，本工具只管"字段有没有"。

## 为什么需要它

R242 前 `gate_consumer` 没有生成路径，gate 的 TR 位只能对所有候选喊
"条件字段未生成"，把"候选尚未实现"（存量）与"消费边断"（缺陷）混成一个数
（WD-27）。派生器把两者分开：

    判据已援引但字段未写/不一致 → feeder 滞后（真缺陷，跑 --apply）
    判据未援引                  → 候选存量（须由在期欠账承接，见 pending_ref）

用法：
    python candidate_feed.py --check    # 派生 vs 存储，只报不写
    python candidate_feed.py --apply    # 把派生结果写回 state.json
    python candidate_feed.py --json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

IDX_REL = "archive/.criteria-index.json"
STATE_REL = "state.json"
FED_BY = "candidate_feed:criteria.method"


def _load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def derive(root):
    """{律id: [判据名...]}——只来自 criteria[*].method，无援引即不在表内。"""
    root = Path(root)
    crit = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    out = {}
    for name, c in crit.items():
        for m in (c.get("method") or []):
            m = str(m or "").strip()
            if m:
                out.setdefault(m, set()).add(str(name))
    return {k: sorted(v) for k, v in out.items()}


def _stored_set(v):
    return {x.strip() for x in str(v or "").split("|") if x.strip()}


def audit(root):
    """逐候选对账：cited-missing / cited-mismatch / fed / no-citation。"""
    root = Path(root)
    st = _load(root / STATE_REL, {}) or {}
    der = derive(root)
    rows = []
    for o in st.get("objects", []):
        if o.get("state") != "candidate":
            continue
        oid = str(o.get("id") or "")
        want = der.get(oid) or []
        have = _stored_set(o.get("gate_consumer"))
        if want and not have:
            state = "cited-missing"
        elif want and not set(want) <= have:
            state = "cited-mismatch"
        elif have:
            state = "fed"
        else:
            state = "no-citation"
        rows.append({"id": oid, "state": state, "derived": want,
                     "stored": sorted(have),
                     "pending_ref": o.get("pending_ref")})
    return rows


def apply(root):
    """把派生到的援引写回 state.json；返回实际改动的候选 id。"""
    root = Path(root)
    p = root / STATE_REL
    st = _load(p, None)
    if not st:
        raise SystemExit("state.json 不可读：%s" % p)
    der = derive(root)
    changed = []
    for o in st.get("objects", []):
        if o.get("state") != "candidate":
            continue
        want = der.get(str(o.get("id") or "")) or []
        have = _stored_set(o.get("gate_consumer"))
        if not want or set(want) <= have:
            continue
        full = sorted(have | set(want))
        o["gate_consumer"] = "|".join(full)
        # 判据名本身就是索引里的可解析键（`file#fn` 或 gate 内裸名），
        # 不再拼出第二个路径；锚点即键名，可在 .criteria-index.json 直接查。
        o["gate_consumer_ref"] = "|".join(full)
        o["gate_consumer_ref_by"] = FED_BY
        o["fed_by"] = FED_BY
        o["fed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        changed.append(o.get("id"))
    if changed:
        p.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    return changed


def report(root):
    rows = audit(root)
    by = {}
    for r in rows:
        by[r["state"]] = by.get(r["state"], 0) + 1
    return {"root": str(root), "rows": rows, "counts": by}


def main(argv=None):
    ap = argparse.ArgumentParser(description="候选律消费点派生（criteria.method → gate_consumer）")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--check", action="store_true", help="只对账不写")
    ap.add_argument("--apply", action="store_true", help="写回 state.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if a.apply:
        changed = apply(root)
        rep = report(root)
        rep["changed"] = changed
        if a.json:
            print(json.dumps(rep, ensure_ascii=False, indent=1))
        else:
            print("写回 %d 条：%s" % (len(changed), "、".join(changed) or "无"))
            print("对账：%s" % json.dumps(rep["counts"], ensure_ascii=False))
        return 0
    rep = report(root)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print("对账：%s" % json.dumps(rep["counts"], ensure_ascii=False))
        for r in rep["rows"]:
            if r["state"] in ("cited-missing", "cited-mismatch"):
                print("  %-6s %-14s derived=%s stored=%s" %
                      (r["id"], r["state"], r["derived"], r["stored"]))
            elif r["state"] == "no-citation":
                print("  %-6s 无援引（存量，承接=%s）" % (r["id"], r["pending_ref"]))
    # 滞后即非零退出：让"忘了刷新"在脚本层面也可见
    lag = [r for r in rep["rows"] if r["state"] in ("cited-missing", "cited-mismatch")]
    return 1 if lag else 0


if __name__ == "__main__":
    sys.exit(main())
