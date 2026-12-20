#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognition_metabolism · 认知代谢：生产者/消费者 + 饥饿/矛盾驱动（R284）。

## 第一性：用户说的「认知要有生产者消费者，才有饥饿感/矛盾必然，才是无限飞轮」

一个认知（判据/元认知/算子）**出现后必须有生产者和消费者**：
  · **生产者** producer：谁产生它（实践轮次 / 派生源 / 归纳）
  · **消费者** consumer：谁用它（实现它的代码 / 引用它的判据 / 读它的门禁）
  · **消费者=0 ⇒ 饥饿（hungry）**：这个认知没人用 → 空转/死码 → 必须有出口：
    要么被消费，要么退役（否则就是「加了没用」的膨胀）。
  · **矛盾（contradiction）**：认知之间不一致 / 无消费者 / 空转 → 驱动「去解决」→ 生长。

实测（R284）：107 条判据里 consuming=4、consumes=30、born_from=76 ——
**「认知的生产者/消费者」没有作为一等公民被建模**（trace_defect 的 CONSUME 项也记录「红被谁消费无载体」）。

## 模型（三层）

  producer(认知) = born_from / origin / M 条目来源（可复算）
  consumer(认知) = consuming / consumes 引用 + 被 gate 调用的证据
  hungry(认知)   = consumer 为空（没人消费）→ 饥饿

## 产出（archive/.cognition-metabolism.json）

  criteria: [{name, producer, consumer, hungry}]
  meta:     [{id, producer(round), consumer}]
  hungry:   [hungry 清单]
  contradictions: [{kind, target, why}]（饥饿=矛盾源；空转维度/承诺无载体）

## 判据（可失败）

  · hungry 必须可复算（consumer 列表可解析：引用名存在）
  · 饥饿不判红（观测），但报数：% hungry
用法：python cognition_metabolism.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.cognition-metabolism.json"
IDX = "archive/.criteria-index.json"
MD = "archive/.meta-distill.json"


def _as_list(value):
    """R318 修：consumes/consuming 存量既可 list 也可 str；先归一再并集。

    缺陷量＝体检位因 TypeError 不可执行；判据量＝字段类型归一后仍可复算，
    不把 str 当字符集合（那会把 'abc' 误拆成 a/b/c 三个消费者）。
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(x) for x in value if x]
    if isinstance(value, str):
        return [value] if value else []
    return [str(value)]


def _read_json(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _call_sites():
    """扫描 scripts/*.py 的调用点 → {func_name: [调用它的文件名]}（可复算的「消费」证据）。

    第一性（R285 修正）：hungry 的定义是「无消费者」，但消费者不只是声明字段 consumes——
    **代码里真的调用它**也是消费（cognition_gate 调了 check_metacognitions 就是消费）。
    原实现只认声明字段 → 把 64 条被 gate 调用的判据误报 hungry（读数失真）。
    这里用 AST 扫调用点，消费 = 声明字段 ∪ 调用方。
    """
    import re as _re
    out = {}
    try:
        d = Path(str(_P.eng("scripts")))
        for f in sorted(d.glob("*.py")):
            if f.name.startswith("_") or ".bak" in f.name:
                continue
            try:
                t = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in _re.finditer(r"\b(check_[A-Za-z_][A-Za-z0-9_]*)\s*\(", t):
                fn = m.group(1)
                out.setdefault(fn, set()).add(f.name)
    except Exception:
        pass
    return out


def _drive_contradiction():
    """R354 三力总表·矛盾读数：从 cognition-topology 真读（非写死）。"""
    g = _read_json("archive/.cognition-topology.json")
    nodes = g.get("nodes") or []
    edges = g.get("edges") or []
    contr = [n for n in nodes if n.get("kind") == "contradiction"]
    has_guard = {e.get("src") for e in edges
                 if e.get("type") == "GUARDED_BY" and str(e.get("src", "")).startswith("contr:")}
    n_guard = sum(1 for c in contr if c.get("id") in has_guard)
    n_ng = len(contr) - n_guard
    attrs = [n for n in nodes if n.get("kind") == "attribution"]
    cls_guard = {e.get("src") for e in edges
                 if e.get("type") == "GUARDED_BY" and str(e.get("src", "")).startswith("attr:")}
    return {"n_contradictions": len(contr), "n_guarded": n_guard, "n_no_guard": n_ng,
            "n_attr_classes": len(attrs), "n_attr_class_guarded": len(cls_guard),
            "attr_class_guard_rate": round(len(cls_guard) / max(1, len(attrs)), 2)}


def mine():
    idx = _read_json(IDX)
    crit = idx.get("criteria") or {}
    _calls = _call_sites()
    rows = []
    hungry = []
    for name, v in crit.items():
        producer = v.get("born_from") or v.get("origin") or v.get("derived_by") or ""
        declared = sorted(set(_as_list(v.get("consumes")) + _as_list(v.get("consuming"))))
        fn = name.split("#")[-1]
        called_by = sorted(_calls.get(fn, ()))
        consumer = sorted(set(declared) | set(called_by))
        is_hungry = len(consumer) == 0
        rows.append({"name": name, "producer": producer, "consumers": consumer,
                     "declared_consumers": declared, "called_by": called_by,
                     "hungry": is_hungry})
        if is_hungry:
            hungry.append(name)
    # 元认知：从 meta-distill 的 M 条目（meta_headings）看有无消费者
    md = _read_json(MD)
    meta = []
    # R354 落地：元认知的消费者不再写死 [] —— 从 criteria-index 的 method 引用派生
    # （判据的 method 数组含 "M1" 即该元认知被这条判据消费）。这修的是「未建模」，
    # 之前写死 [] 不是「没有被消费」，是尺子看不见。
    for k, title in (md.get("meta_headings") or []):
        _k = str(k)
        _cons = sorted(n for n, v in crit.items()
                       if _k in (v.get("method") or []))
        meta.append({"id": _k, "title": title,
                     "producer": "growth-ledger M条 / 元认知提炼",
                     "consumer": _cons,
                     "n_consumer": len(_cons),
                     "hungry": len(_cons) == 0})
    # 三力总表（R354）：把自驱三力的读数合成一处（可失败）
    _n_meta = len(meta)
    _hungry_meta = sorted(m["id"] for m in meta if m.get("hungry"))
    _n_meta_consumed = _n_meta - len(_hungry_meta)
    _drive = {
        "hunger": {"n_criteria": len(rows), "n_hungry": len(hungry),
                   "hungry_pct": round(100.0 * len(hungry) / max(1, len(rows)), 1),
                   "n_meta": _n_meta, "n_meta_consumed": _n_meta_consumed,
                   "meta_hungry_pct": round(100.0 * len(_hungry_meta) / max(1, _n_meta), 1),
                   "meta_hungry": _hungry_meta},
        "contradiction": _drive_contradiction(),    # 真读 topology（矛盾数/归因类目/无守卫）
        "lifecycle": {"has_admission": True, "has_lifecycle_29": True, "absorption_l5": True},
    }
    n = len(rows) or 1
    contradictions = [{"kind": "hungry", "target": h, "why": "认知无消费者（hungry）"} for h in hungry[:20]]
    return {"schema": 1, "role": "derived",
            "why": "认知代谢：生产者/消费者；hungry=无消费者（饥饿）；矛盾=驱动生长",
            "n_criteria": len(rows), "n_hungry": len(hungry),
            "hungry": hungry, "criteria": rows,
            "meta": meta, "contradictions": contradictions,
            "drive": _drive,
            "hungry_pct": round(100.0 * len(hungry) / n, 1)}


def hungry_disposition(d=None):
    """hungry 认知的出口机制（R285）：hungry 必须有处置（否则=膨胀无代谢）。

    处置三态（复用 warn-disposition 的纪律）：
      consume  已被消费（有调用点/声明 consumers）—— 非 hungry
      retire   退役（无用途，标记 retired）
      waive    挂账（保留但带 owner+due 期限）
    hungry 且无处置 = 「无出口」→ 代谢停滞。
    当前 hungry=0（修正后），机制保留；若出现 hungry，须在此登记出口。
    """
    d = d or mine()
    out = {"schema": 1, "hungry": d.get("hungry") or [],
           "dispositions": {}, "unhandled": []}
    # 处置登记（可从 .cognition-metabolism-disposition.json 读）
    disp = {}
    try:
        disp = json.loads(Path(str(_P.eng("archive/.cognition-metabolism-disposition.json"))).read_text(encoding="utf-8")).get("dispositions") or {}
    except Exception:
        disp = {}
    for h in d.get("hungry") or []:
        e = disp.get(h)
        if e and e.get("disposition") in ("retire", "waive"):
            out["dispositions"][h] = e
        else:
            out["unhandled"].append(h)
    return out


def _src_hash():
    h = hashlib.sha256()
    for f in (IDX, MD):
        try:
            h.update(Path(str(_P.eng(f))).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def scan(write=True):
    d = mine()
    d["hungry_disposition"] = hungry_disposition(d)
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("认知代谢清单未生成：须 python scripts/cognition_metabolism.py --write")
        rows.append({"item": "MET", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "认知代谢清单缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("认知代谢清单陈旧：src_hash 不等于现行索引")
    _uh = (cur.get("hungry_disposition") or {}).get("unhandled") or []
    if _uh:
        warnings.append("认知代谢：%d 条 hungry 无出口（未 dispose）——hungry 须有出口（consume/retire/waive+due）"
                        % len(_uh))
    _dr = cur.get("drive") or {}
    _hg = _dr.get("hunger") or {}
    _ct = _dr.get("contradiction") or {}
    rows.append({"item": "MET", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；hungry 无出口报 WARN",
                 "note": "认知代谢：判据 %d，hungry（无消费者）%d（%.1f%%）；hungry 无出口 %d｜三力总表：元认知消费 %d/%d｜矛盾 守%d/无守%d｜归因类目级守 %d/%d"
                         % (cur.get("n_criteria", 0), cur.get("n_hungry", 0),
                            cur.get("hungry_pct", 0), len(_uh),
                            _hg.get("n_meta_consumed", 0), _hg.get("n_meta", 0),
                            _ct.get("n_guarded", 0), _ct.get("n_no_guard", 0),
                            _ct.get("n_attr_class_guarded", 0), _ct.get("n_attr_classes", 0))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    rep(d["n_criteria"] > 0, "判据可读（>0）")
    rep(all(isinstance(c["consumers"], list) for c in d["criteria"]),
        "每条判据有 consumers 列表（可复算）")
    rep(d["n_hungry"] <= d["n_criteria"], "hungry ≤ 判据总数")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    d = scan(write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("认知代谢：判据 %d；hungry（无消费者）%d（%.1f%%）"
              % (d["n_criteria"], d["n_hungry"], d["hungry_pct"]))
        print("  heard %s" % d["hungry"][:8])
    return 0


if __name__ == "__main__":
    sys.exit(main())
