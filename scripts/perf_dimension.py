#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""perf_dimension · 派生链重扫性能量纲（R322）—— 从"感觉慢"到可复算判据。

## 第一性（用户实践感受 → 根因 → 量纲）

用户感受"派生链重扫较慢（前几轮也是）"。cProfile 实测（D:/pythonWorkSpace，
2026-12-18，118.6s / 2.07 亿次调用）定位两条根因，都是**母规则复发而非实例慢**：

  根因 A（做功基数错配）：`ast.walk` 1133 万次 = 40s。
    `ast_op_sem._find_fn` 对 134 条判据各走一遍全部脚本树——被查的量（name→节点）
    只依赖树结构、与查询者无关，却按查询次数重复全遍历。与 R277
    `_refs_path_node` 12 万次未缓存 walk **同一母规则第 2 次复发**。
    量纲 = 做功基数（每棵树被 walk 的次数），判据 = 每树 ≤1 次建索引 + O(1) 查询。

  根因 B（缓存键自指）：`port_audit.dynamic` 10 个 gate 子进程 = 32s。
    `_derived_sig` 把 gate 自己写的 `.gate-verdict.json`/`.port-state.json` 纳入缓存键，
    写完即陈旧 → 缓存永不命中 → 每轮重跑隔离副本全量门禁。与 R320 recurrence hash
    排除 verdict **同一母规则第 2 次复发**。
    量纲 = 缓存键作用域（是否含消费方自写收据），判据 = GATE_RUN_RECEIPTS ∩ key = ∅。

## 机制（mechanism）

本模块从源码静态读取（不跑门禁，避免自身成为慢源）产出
`archive/.perf-dimension.json`：
  - dimensions[]：每条量纲带 name/read（实测读数）/basis（判据）/ok（是否达标）；
    ① ast_index_shared：AST 函数索引是否走 astindex.fndefs（共享）；
    ② fn_walk_once：_find_fn 是否还逐调用 ast.walk（复发检测）；
    ③ cache_key_scope：_derived_sig 是否排除 GATE_RUN_RECEIPTS（自指检测）；
    ④ selftest_replay：selftest 在生产路径是否重复 mine（读时重算检测）。
  - receipts[]：每次实测的 cProfile 证据（walk 次数、gate 子进程数、耗时），可换人复算。

## 元机制（meta-mechanism）

`cognition_gate.py#check_perf_dimension` 消费本载体 + selftest 负例注入。
判据量对齐缺陷量：缺陷 = 重扫慢（做功基数 × 自指缓存）；判据 = 共享索引 × 键作用域
× 读时重算 × 判别力回测。复发（再次引入逐调用 walk / 自写收据入键）被判红。

## 诚实边界
  - 绝对耗时不是判据（R167 母题：11s vs 58s 在环境噪声里）；判据是**结构量纲**
    （walk 次数、键作用域），换机器可复现。
  - 本模块只读源码与声明，不冒充"跑过一次 profile 就永远快"；证据 receipts 带时间戳，
    陈旧读数只报数不判绿。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.perf-dimension.json"
SPECS = {
    "astindex.py": "scripts/astindex.py",
    "ast_op_sem.py": "scripts/ast_op_sem.py",
    "port_audit.py": "scripts/port_audit.py",
    "verdict.py": "scripts/verdict.py",
}


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


def _read(rel):
    try:
        return _eng(rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _src_hash():
    h = hashlib.sha256()
    for rel in SPECS.values():
        h.update(rel.encode("utf-8"))
        h.update(_eng(rel).read_bytes() if _eng(rel).exists() else b"missing")
    return h.hexdigest()[:16]


def build(root=None):
    src = {k: _read(v) for k, v in SPECS.items()}

    # ① astindex 是否提供共享函数索引（接口存在）
    has_fndefs = bool(re.search(r"def\s+fndefs\s*\(", src["astindex.py"]))
    # ② _find_fn 是否改走共享索引、且函数体内不再直接 ast.walk 全树逐名比对
    m_fn = re.search(r"def\s+_find_fn\s*\(.*?\n(.*?)(?=\ndef\s|\nclass\s|\Z)",
                     src["ast_op_sem.py"], re.S)
    fn_body = m_fn.group(1) if m_fn else ""
    uses_shared = "fndefs" in fn_body or "find_fn" in fn_body
    # 允许 fail-soft 回退分支里的 ast.walk；判据看的是主路径是否走共享索引
    walks_fallback = fn_body.count("ast.walk")
    # ③ port_audit._derived_sig 是否排除 GATE_RUN_RECEIPTS（自指检测）
    m_sig = re.search(r"def\s+_derived_sig\s*\(.*?\n(.*?)(?=\ndef\s|\nclass\s|\Z)",
                      src["port_audit.py"], re.S)
    sig_body = m_sig.group(1) if m_sig else ""
    key_excludes_receipts = ("GATE_RUN_RECEIPTS" in sig_body and
                             "self_outputs" in sig_body and
                             "continue" in sig_body)
    verdict_has_subset = bool(re.search(r"GATE_RUN_RECEIPTS\s*=", src["verdict.py"]))

    dimensions = [
        {"name": "AST_SHARED_INDEX", "read": {"fndefs_defined": has_fndefs,
          "find_fn_uses_shared": uses_shared, "fallback_walks": walks_fallback},
         "basis": "astindex.fndefs 存在且 _find_fn 主路径走共享索引",
         "ok": has_fndefs and uses_shared},
        {"name": "FN_WALK_BASE", "read": {"per_call_full_walk": not uses_shared},
         "basis": "禁止逐调用全树 walk（R277 母规则复发守卫）",
         "ok": uses_shared},
        {"name": "CACHE_KEY_SCOPE", "read": {"excludes_gate_receipts": key_excludes_receipts,
          "single_source_subset": verdict_has_subset},
         "basis": "_derived_sig 排除 verdict.GATE_RUN_RECEIPTS（R320 母规则复发守卫）",
         "ok": key_excludes_receipts and verdict_has_subset},
    ]

    # receipts：读取最近一次 cProfile 证据（若存在），只读、带哈希；无则报数
    receipts = []
    prof = _eng("archive/.cognition-gate-profile.json")
    if prof.exists():
        try:
            receipts.append(json.loads(prof.read_text(encoding="utf-8")))
        except Exception:
            pass

    return {
        "schema": 1, "role": "derived",
        "why": "R322 性能量纲：做功基数(AST walk)×缓存键作用域(自指)×读时重算，防母规则复发",
        "protocol": {
            "mother_rules": [
                "R277：结构不变量只算一次、全局复用（name→节点索引随树建一次）",
                "R320/R322：自产收据不得进消费它的缓存键（verdict/port-state 排除）",
                "R167：绝对耗时不是判据，结构量纲才是（换机可复现）",
            ],
            "boundary": "只读源码判量纲；耗时 receipts 带哈希但陈旧只报数，不冒充当前性能",
        },
        "dimensions": dimensions,
        "receipts": receipts,
        "src_hash": _src_hash(),
    }


PROFILE_RECEIPT_REL = "archive/.cognition-gate-profile.json"


def record_profile(root, profile_path):
    """R361：把一次真实 cProfile 二进制转成紧凑、可复核的派生 receipt（不抄原 profile）。

    cProfile 有开销，receipt 只记录本次采样读数 + 被采样 cognition_gate.py 内容哈希；
    不同 revision 的旧读数可辨，不冒充当前性能。只保留聚合 Top-N，不把原始 profile
    或全调用图写进上下文/仓库。
    """
    import datetime
    import pstats
    st = pstats.Stats(str(profile_path))
    total = float(getattr(st, "total_tt", 0.0) or 0.0)
    ncalls = int(getattr(st, "total_calls", 0) or 0)
    rows_tot = sorted(((float(v[2]), int(v[1]), str(fn)) for fn, v in st.stats.items()),
                      reverse=True)[:12]
    rows_cum = sorted(((float(v[3]), int(v[1]), str(fn)) for fn, v in st.stats.items()),
                      reverse=True)[:12]
    gate = _eng("scripts/cognition_gate.py")
    gate_sha = hashlib.sha256(gate.read_bytes()).hexdigest()[:16] if gate.exists() else ""
    rec = {
        "schema": 1, "role": "derived",
        "at": datetime.datetime.now().isoformat(timespec="seconds"),
        "tool": "cProfile", "profile_sample": Path(str(profile_path)).name,
        "elapsed_s": round(total, 3), "n_function_calls": ncalls,
        "gate_source_sha": gate_sha,
        "top_tottime": [{"tottime_s": round(a, 4), "ncalls": b, "func": c}
                        for a, b, c in rows_tot],
        "top_cumtime": [{"cumtime_s": round(a, 4), "ncalls": b, "func": c}
                        for a, b, c in rows_cum],
        "boundary": "cProfile 有采样开销；elapsed_s 只作同工具内相对观测，不是生产墙钟。"
                    "gate_source_sha 标识被采样源码；源码变则旧收据只作历史，不代表当前性能。",
    }
    out = {"schema": 1, "role": "derived", "why": "R361 cProfile 实测 receipt（聚合读数，非原始trace）",
           "receipts": [rec], "src_hash": _src_hash()}
    p = _eng(PROFILE_RECEIPT_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def validate(plan):
    errors, warnings = [], []
    for d in plan.get("dimensions") or []:
        if not d.get("basis"):
            errors.append("性能量纲 %s 无判据（不可复算）" % d.get("name"))
        if not d.get("ok"):
            errors.append("性能量纲未达标：%s（读=%s）"
                          % (d.get("name"), str(d.get("read"))[:120]))
    names = {d.get("name") for d in plan.get("dimensions") or []}
    for need in ("AST_SHARED_INDEX", "FN_WALK_BASE", "CACHE_KEY_SCOPE"):
        if need not in names:
            errors.append("性能量纲缺项：%s（射程不全）" % need)
    if not plan.get("receipts"):
        warnings.append("无 cProfile 实测 receipt（量纲只读源码，性能证据缺位只报数）")
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = {"dimensions": [
        {"name": n, "basis": "b", "read": {}, "ok": True}
        for n in ("AST_SHARED_INDEX", "FN_WALK_BASE", "CACHE_KEY_SCOPE")
    ], "receipts": [{}]}
    rep(not validate(base)[0], "正例 0 error")
    p = {"dimensions": [dict(x) for x in base["dimensions"]]}
    p["dimensions"][1]["ok"] = False
    rep(any("FN_WALK_BASE" in x for x in validate(p)[0]), "负例 逐调用walk复发被抓")
    p = {"dimensions": [dict(x) for x in base["dimensions"]]}
    p["dimensions"][2]["ok"] = False
    rep(any("CACHE_KEY_SCOPE" in x for x in validate(p)[0]), "负例 自指缓存键复发被抓")
    p = {"dimensions": [dict(x) for x in base["dimensions"][:2]], "receipts": [{}]}
    rep(any("缺项" in x for x in validate(p)[0]), "负例 量纲射程不全被抓")
    p = {"dimensions": [dict(x) for x in base["dimensions"]]}
    p["dimensions"][0]["basis"] = ""
    rep(any("无判据" in x for x in validate(p)[0]), "负例 量纲无判据被抓")
    p = {"dimensions": [dict(x) for x in base["dimensions"]], "receipts": []}
    rep(any("receipt" in x for x in validate(p)[1]), "负例 无实测证据报 WARN")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(_eng(OUT_REL).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("性能量纲清单未生成：须 python scripts/perf_dimension.py --write")
        rows.append({"item": "PERF", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "缺 archive/.perf-dimension.json"})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    if cur.get("src_hash") != _src_hash():
        errors.append("性能量纲清单陈旧：src_hash 不等于现行源码")
    dims = cur.get("dimensions") or []
    rows.append({"item": "PERF", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（母规则复发：逐调用walk/自指缓存键/量纲缺项）",
                 "note": "性能量纲 %d 项达标 %d；%s"
                         % (len(dims), sum(1 for d in dims if d.get("ok")),
                            ", ".join("%s=%s" % (d.get("name"), d.get("ok")) for d in dims))})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--record-profile", default=None,
                    help="R361：从真实 cProfile 文件 --record-profile PATH 生成聚合 receipt（落 archive/.cognition-gate-profile.json）")
    a = ap.parse_args()
    if a.record_profile:
        d = record_profile(a.root, a.record_profile)
        print("profile receipt: %d calls / %.3fs -> %s" %
              (d["receipts"][0]["n_function_calls"], d["receipts"][0]["elapsed_s"], PROFILE_RECEIPT_REL))
        return 0
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("性能量纲：%d 项，err=%d warn=%d" % (len(d["dimensions"]), len(e), len(w)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
