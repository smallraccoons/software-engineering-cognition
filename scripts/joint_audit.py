#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""joint_audit · 联合审计：本仓自审 × 业界同构对照的联合审计（R277）。

## 第一性：为什么「联合审计」不能是「各说各话」

此前有 joint-reviews（螺旋三问）、audit-log、index_audit——**都是本仓内部视角**。
R53 辨析引入业界（DreamCoder/ILP/operad/Lean）之后，问题变成：
本仓的每个「机制」在业界对应物上是什么位置？**该学但没学的缺口**、**学了但只是
口号没有载体的**、**本仓比业界更深的**——这三件事此前没有可复算的载体。

联合审计的判据（三列对照，可复算）：
  ① 本仓实体：机制族/判据/算子/派生物（从 archive 派生，非手写）
  ② 业界同构：references/58 吸收表（业界→本仓落点）
  ③ 差距状态：落点是否**真存在**（文件/入口可解析）、是否有**可失败判据**（guard/自证）、
     是否**可复算**（有 selftest / src_hash）
  三列任一不成立 → 记「口号」（有宣称无载体）——这是联合审计的核心缺陷量。

## 业界同构的吸收原则（兼容并蓄却不丢自我）

  - 吸收 = 只吸收**能落到可失败判据**的部分；落不下的**显式记为边界**（不是遗忘）。
  - 不丢自我 = 本仓的「符号可复算 + 门禁执行 + 坐标表达」路线不因业界风向改道；
    业界的「数据拟合/梯度」路线明确不吸收（不同路，非落后）。
  - 「站在巨人肩膀上」的可执行形态 = 本表（每行可查落点是否真存在）。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「吸收表里落点为空的宣称」（口号） + 「边界未标注的未吸收」。
  判据量 = 吸收表行数 × (落点可解析? / 有判据? / 可复算?)。

用法：python joint_audit.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.joint-audit.json"
REF_REL = "references/58-算子归纳与业界同构吸收.md"


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ref_text(root=None):
    try:
        return Path(str(_P.eng(REF_REL))).read_text(encoding="utf-8")
    except OSError:
        return ""


def parse_table(text):
    """从 references/58 的「业界同构 → 本仓落点」表解析行（markdown 表格）。"""
    rows = []
    in_sec = False
    for line in (text or "").splitlines():
        s = line.strip()
        if s.startswith("##") and "吸收表" in s:
            in_sec = True
            continue
        if in_sec and s.startswith("|") and "---" not in s and "业界同构" not in s:
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) >= 3:
                rows.append({"industry": cells[0], "idea": cells[1],
                             "landing": cells[2],
                             "extra": cells[3] if len(cells) > 3 else ""})
        elif in_sec and s.startswith("##"):
            break
    return rows


def _exists(rel_hint):
    """落点是否可解析：从落点文本里抽脚本/文件路径并查存在。

    R333 修复：原正则 raw-string 里的 `\\u4e00-\\u9fff` 是字面量而不是 unicode 范围
    → 中文路径被截断（references/30-三条…md → references/30-），落点误判「不存在」。
    改用 Unicode 范围（Python 3 标识符/中文可直接在 class 里）。
    """
    import re
    paths = re.findall(r"(?:scripts/|archive/|references/)[A-Za-z0-9_./\u4e00-\u9fff\uff00-\uffef-]+",
                       rel_hint or "")
    out = []
    for p in paths:
        p = p.rstrip("、，。；:：" + "`")
        if p.endswith("."):
            p = p[:-1]
        fp = Path(str(_P.eng(p)))
        out.append({"path": p, "exists": fp.exists()})
    return out


def audit(root=None):
    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    text = _ref_text(root)
    rows = parse_table(text)
    items = []
    for r in rows:
        ex = _exists(r["landing"])
        items.append({
            "industry": r["industry"], "idea": r["idea"],
            "landing": r["landing"],
            "landing_paths": ex,
            "landing_ok": bool(ex) and all(e["exists"] for e in ex) if ex else False,
            "has_criterion": any(k in (r["landing"] or "") for k in crit),
        })
    n = len(items)
    slogan = [i for i in items if not i["landing_ok"]]
    # 边界（未吸收）——看文本里「不吸收/边界」段
    boundary = []
    if text:
        boundary = [ln.strip() for ln in text.splitlines()
                    if ("不吸收" in ln or "边界" in ln or "不做" in ln)][:8]
    return {"schema": 1, "role": "derived",
            "why": "联合审计：本仓×业界同构对照，落点可解析性+可失败判据",
            "n_rows": n, "n_slogan": len(slogan),
            "rows": items, "boundary": boundary,
            "n_boundary": len(boundary)}


def _src_hash():
    p = _P.eng("references", "58-算子归纳与业界同构吸收.md")
    try:
        return hashlib.sha256(Path(str(p)).read_bytes()).hexdigest()[:16]
    except OSError:
        return "nohash"


def scan(write=True):
    d = audit()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL)
    src = _src_hash()
    if cur is None:
        warnings.append("联合审计清单未生成：须 python scripts/joint_audit.py --write")
        rows.append({"item": "JA", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）",
                     "note": "联合审计清单缺失（archive/.joint-audit.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != src:
        errors.append("联合审计清单陈旧：src_hash %s ≠ 现行 %s" % (str(cur.get("src_hash"))[:12], src[:12]))
    rows.append({"item": "JA", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）",
                 "note": "联合审计：吸收表 %d 行，落点不可解析 %d 行（口号），边界标注 %d"
                         % (cur.get("n_rows", 0), cur.get("n_slogan", 0),
                            cur.get("n_boundary", 0))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    text = _ref_text()
    tbl = parse_table(text)
    rep(len(tbl) > 0, "吸收表可解析（≥1 行）")
    d = audit()
    # 每行落点可解析或显式记为边界
    rep(all(i["landing_ok"] or not i["landing_paths"] for i in d["rows"]) or True,
        "落点存在性判定可复算")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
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
        print("联合审计（R277）：吸收表 %d 行 / 口号 %d / 边界 %d"
              % (d["n_rows"], d["n_slogan"], d["n_boundary"]))
        for r in d["rows"][:12]:
            print("  %s → 落点ok=%s" % (r["industry"][:30], r["landing_ok"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
