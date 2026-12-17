#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meta_distill · 元认知提炼：从「每轮实践认知」自动提炼同构模式并升格候选元认知（R282）。

## 第一性：为什么「实践飞轮」缺一个提炼环节

R272–R281 十轮的实践给了 10 条迁移律（M-176…M-185）。它们都是「一轮一个修复」的产物——
**但同一类「第一性修复」反复出现**（如「重复→对账」出现在 R277/M-175、R281/M-185、R275/M-181）。
若每轮都在重新发明，就是**原地踏步**（用户问的「不要重复周期」）。
第一性：**实践飞轮 = 轮次实践 → 同构模式提炼 → 升格元认知 → 驱动下轮**。
本模块做中间那段（可复算，不写散文）：

  1. **素材**：growth-ledger.md 里 `**M-<n>（R<r>）**：...` 的迁移律条目（每条是一轮提炼）。
  2. **同构模式（pattern）**：用**规则**识别 M 条目里的「同构词簇」——
     · `dup_source`：双源/重复/两处声明 → 必漂 → 对账/共享（R275/R277/R281）
     · `human_residual`：留人裁/必须人/应当人 → 可复算则机制化（R272/R276/R277）
     · `level`：层级/归并/消费边（R273/R278）
     · `carrier`：载体/有无落地（R273/R272）
  3. **覆盖对账**：既有元认知 M1–M7（references/44）的标题/描述词 vs 模式的词——
     已被覆盖（有词命中）→ 该模式有元认知；**未被覆盖 → 候选元认知**（candidate，须人裁升格）。
     这就是「元认知提炼」的第一性产出：**不是编新律，是发现「反复出现却无人升格」的模式**。
  4. **压缩/证据**：模式的支持度 = 命中的 M 条目数（≥2 才算反复出现）；候选带 evidence 清单。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「反复出现的同构修复模式却没有元认知条目覆盖」的个数（候选元认知）。
  判据量 = 模式 × 支持度（M 条目计数）× 覆盖（命中既有 M1–M7 与否）。

## 诚实边界

  - 模式识别是**词簇规则**（可复算），不是「语义理解」——所以候选**必须带 evidence**，
    由人裁定升格（不改 M1–M7 的权威文档，只产候选清单）。
  - 不自动改写 references/44 的 M1–M7（它们是权威元认知，升格须人裁——同 R277 的边界）。

用法：python meta_distill.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.meta-distill.json"
GL = "archive/governance/growth-ledger.md"
META_DOC = "references/44-SKILL载荷下沉存档.md"
L2_DOC = "references/28-通用认知律.md"
HARVEST = "references/harvest-queue.json"

# 同构模式词簇（模式名 → 命中词；可复算的规则，不是语义理解）
PATTERNS = {
    "dup_source": ("双源", "重复", "两处声明", "同一物理量", "必漂", "同一份", "重复 parse", "各 parse"),
    "human_residual": ("留人裁", "人裁", "须人", "由人定", "人定", "人工"),
    "level": ("层级", "归并", "消费边", "错配", "同一母缺陷", "同构"),
    "carrier": ("载体", "落点", "有无场", "在场", "可复算"),
}


def _read(rel):
    try:
        return Path(str(_P.eng(rel))).read_text(encoding="utf-8")
    except OSError:
        return ""


def _m_entries(text):
    """从 growth-ledger 抽 M 条：[(id, round, body)]。"""
    out = []
    for m in re.finditer(r"\*\*M-(\d+)（(R\d+)）\*\*：\s*(.*?)(?=\n\n|\n\*\*|\Z)", text, re.S):
        out.append({"id": "M-" + m.group(1), "round": m.group(2),
                    "body": m.group(3).replace("\n", " ").strip()[:300]})
    return out


def _meta_headings(doc):
    """读既有元认知条目（M1..Mn 标题）→ [(key, title)]。"""
    return [(m.group(1), m.group(2).strip())
            for m in re.finditer(r"^###\s+(M\d+)\s+(.+)$", doc or "", re.M)]


def domains():
    """多域语料的元认知产出统计（R284）：按 harvest project 分域数条目 + L2 通用律数。

    第一性：元认知产出不均匀（R283 反思）——软件域有 M1–M11，游戏/标书域呢？
    先把「各域有多少素材」量出来，再决定能否从各域提炼。
    """
    out = {"domains": {}, "l2_laws": 0}
    try:
        q = json.loads(_read(HARVEST) or "{}")
        from collections import Counter
        c = Counter()
        for e in (q.get("entries") or []):
            pj = str(((e.get("evidence") or {}).get("project") or "?"))
            c[pj] += 1
        out["domains"] = dict(c)
    except Exception:
        pass
    try:
        t = _read(L2_DOC)
        out["l2_laws"] = len(re.findall(r"^##\s+[AM]\d+", t or "", re.M))
    except Exception:
        pass
    return out


def mine():
    text = _read(GL)
    ms = _m_entries(text)
    doc = _read(META_DOC)
    meta = _meta_headings(doc)
    meta_blob = " ".join(k + " " + t for k, t in meta)
    pats = {}
    for name, cues in PATTERNS.items():
        hits = [m for m in ms if any(c in m["body"] for c in cues)]
        covered = any(c in meta_blob for c in cues)
        pats[name] = {"n": len(hits), "cues": list(cues),
                      "evidence": [{"id": h["id"], "round": h["round"]} for h in hits[-6:]],
                      "covered_by_meta": covered}
    candidates = [{"pattern": k, "support": v["n"], "evidence": v["evidence"],
                   "why": "同构模式「%s」反复出现（%d 条 M 迁移律）而元认知未覆盖 → 候选元认知"
                          % (k, v["n"])}
                  for k, v in pats.items() if v["n"] >= 2 and not v["covered_by_meta"]]
    return {"schema": 1, "role": "derived",
            "why": "元认知提炼：M 迁移律里反复出现的同构模式 → 覆盖对账 → 候选元认知",
            "n_m": len(ms), "n_meta": len(meta),
            "domains": domains(),
            "meta_headings": meta,
            "patterns": pats, "candidates": candidates}


STATE_REL = "archive/.meta-distill-state.json"


def _load_state():
    try:
        return json.loads(Path(str(_P.eng(STATE_REL))).read_text(encoding="utf-8"))
    except Exception:
        return {"schema": 1, "items": {}}


def _save_state(st):
    p = Path(str(_P.eng(STATE_REL)))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _pattern_hits(pattern, idx, mm):
    """可复算：该模式词簇是否在判据/机制族里出现（有承载）。"""
    cues = PATTERNS.get(pattern, ())
    blob = json.dumps(idx.get("criteria") or {}, ensure_ascii=False) + " " + json.dumps(mm, ensure_ascii=False)
    return sum(1 for c in cues if c in blob)


def dispose(action="status", patterns=None, root=None):
    """候选元认知的处置机（候选→试用→转正/退役）——不让候选挂起来（R283）。

    第一性：候选不是终态。候选若只有「等」这一态，就等于永远挂账（把裁定悬置）。
    沿用既有先例（motif_mine.materialize 的四条件放行；negderived.trial_evidence 的
    「试过=机器实跑」）给元认知候选一条可执行的处置路径：
      proposed --(--trial)--> trial --(--ratify)--> ratified（写 references/44 M8+ 段）
      trial --(--retire)--> retired（观测不达标）
    放行条件（缺一不得转正，fail-closed）：
      ① support ≥ 2（反复出现）② 未被 M1–M7 覆盖 ③ 判据/机制族里有承载（可复算 hits>0）
    action ∈ status|trial|ratify|retire。
    """
    st = _load_state()
    items = st.setdefault("items", {})
    d = mine()
    cand = {c["pattern"]: c for c in (d.get("candidates") or [])}
    # 既有状态：先补未处置候选为 proposed
    for k, c in cand.items():
        if k not in items:
            items[k] = {"status": "proposed", "support": c["support"],
                        "evidence": c.get("evidence"), "since": "R283"}
        else:
            items[k]["support"] = c["support"]
    idx = {}
    mm = {}
    try:
        import json as _j
        idx = _j.loads(Path(str(_P.eng("archive", ".criteria-index.json"))).read_text(encoding="utf-8"))
        mm = _j.loads(Path(str(_P.eng("archive", ".mechanism-map.json"))).read_text(encoding="utf-8"))
    except Exception:
        pass
    todo = patterns or list(items)
    out = {"action": action, "changed": [], "refused": []}
    for k in todo:
        it = items.get(k)
        if it is None:
            out["refused"].append({"pattern": k, "why": "无此候选"})
            continue
        if action == "status":
            continue
        if action == "trial":
            if it["status"] == "proposed":
                it["status"] = "trial"; it["since"] = "R283"
                out["changed"].append({"pattern": k, "to": "trial"})
            else:
                out["refused"].append({"pattern": k, "why": "非 proposed 态：%s" % it["status"]})
        elif action == "ratify":
            if it["status"] != "trial":
                out["refused"].append({"pattern": k, "why": "须先 trial"})
                continue
            hits = _pattern_hits(k, idx, mm)
            if hits <= 0:
                out["refused"].append({"pattern": k, "why": "判据/机制族无承载（hits=0）"})
                continue
            if it.get("support", 0) < 2:
                out["refused"].append({"pattern": k, "why": "support<2"})
                continue
            it["status"] = "ratified"; it["since"] = "R283"; it["hits"] = hits
            out["changed"].append({"pattern": k, "to": "ratified", "hits": hits})
        elif action == "retire":
            if it["status"] in ("trial", "proposed"):
                it["status"] = "retired"; it["since"] = "R283"
                out["changed"].append({"pattern": k, "to": "retired"})
            else:
                out["refused"].append({"pattern": k, "why": "非 trial/proposed 态"})
    if action != "status":
        _save_state(st)
    out["status"] = {k: v.get("status") for k, v in items.items()}
    return out


def _src_hash():
    h = hashlib.sha256()
    for f in (GL, META_DOC):
        try:
            h.update(Path(str(_P.eng(f))).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def scan(write=True):
    d = mine()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("元认知提炼清单未生成：须 python scripts/meta_distill.py --write")
        rows.append({"item": "MD", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "元认知提炼清单缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("元认知提炼清单陈旧：src_hash 不等于现行账本")
    rows.append({"item": "MD", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；候选元认知报数",
                 "note": "元认知提炼：M 条 %d / 元认知 %d / 候选元认知 %d（%s）"
                         % (cur.get("n_m", 0), cur.get("n_meta", 0),
                            len(cur.get("candidates") or []),
                            "、".join(c["pattern"] for c in (cur.get("candidates") or [])))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    # 边界：语料缺失或只有 bootstrap 模板（无 M 条目）时无可提炼——合法边界，不判退化。
    # 判据＝「可解析出 M 条目」而非「文件非空」：bootstrap 会建 419B 的 growth-ledger 模板
    # （非空但无 M）——以「非空」为界会在隔离副本里误判退化（R282 实测踩到）。
    has_m = any(("M-" in ln and "（R" in ln) for ln in _read(GL).splitlines())
    has_doc = bool(_read(META_DOC).strip()) and ("### M1" in _read(META_DOC))
    rep((d["n_m"] > 0) if has_m else True, "M 迁移律可解析（>0）")
    rep((d["n_meta"] > 0) if has_doc else True, "既有元认知条目可解析（>0）")
    rep(all(c["support"] >= 2 for c in d["candidates"]),
        "候选元认知有支持度（≥2 条 M）")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--status", action="store_true", help="看候选元认知的处置状态")
    ap.add_argument("--trial", nargs="*", help="候选→试用（不写则全部候选）")
    ap.add_argument("--ratify", nargs="*", help="试用→转正（须满足放行条件）")
    ap.add_argument("--retire", nargs="*", help="试用/候选→退役")
    a = ap.parse_args()
    if a.status or a.trial is not None or a.ratify is not None or a.retire is not None:
        if a.trial is not None:
            r = dispose("trial", a.trial or None)
        elif a.ratify is not None:
            r = dispose("ratify", a.ratify or None)
        elif a.retire is not None:
            r = dispose("retire", a.retire or None)
        else:
            r = dispose("status")
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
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
        print("元认知提炼（R282）：M %d 条 / 元认知 %d 条 / 候选元认知 %d"
              % (d["n_m"], d["n_meta"], len(d["candidates"])))
        for c in d["candidates"]:
            print("  [%s] 支持 %d：%s" % (c["pattern"], c["support"], c["why"][:70]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
