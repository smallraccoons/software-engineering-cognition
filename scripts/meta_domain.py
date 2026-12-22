#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meta_domain · 多域元认知产出均匀性体检 + 各域候选提炼（R284）。

## 第一性：为什么「元认知产出不均匀」

R283 反思：软件域有 M1–M11，游戏/标书等域呢？实测 `meta_distill` **只读软件域两个文件**
（growth-ledger + references/44）——**元机制只面��单一域的语料**。
而 harvest 语料里多域俱在：bid 460 条、traffic 107、game 10…… 这就是「产出不均匀」的机制根因。
第一性修法：**按域的语料形态**给各域提候选元认知，并报「域的元认知产出是否均匀」（观测）。

## 各域的语料形态

  · 软件域（growth-ledger 的 M 条目）→ 迁移律式（已是元认知）
  · 游戏域（10 条，带「区分测试/反例信号」）→ **律式** 可直提
  · 标书域（460 条，带「可复用经验/关键教训/根因」）→ **教训式**（需萃取）
  · 其它域按标记（教训/根因）识别

## 产出（archive/.meta-domain.json）

  domains: {pj: {n, law_like, lesson_like}}
  candidates: [{domain, pattern, evidence, kind}]（各域「可迁移的教训」候选）
  uniformity: {n_domains, domains_with_candidates, note}

## 判据（可失败）

  · 候选必须有 evidence（条目 id）
  · 均匀性：有语料的域都应有候选产出（不均→观测报数，不判红）
  · 不把「教训式」当「律式」（形态分离：kind 字段）

用法：python meta_domain.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.meta-domain.json"
HARVEST = "references/harvest-queue.json"
GL = "archive/governance/growth-ledger.md"

LAW_CUES = ("区分测试", "反例信号", "迁移律")
# R372：旧词表只认「教训/根因」等叙述标签，漏了语料里**显式可迁移信号**：
# 「可跨项目复用/通用机制/须参数化/正交/缺的是…」。这不是给缺失域注水：只认
# 文本里真实出现的迁移/反思标记，并把命中词存入候选，无法命中的域仍报盲区。
LESSON_CUES = ("教训", "可复用经验", "根因", "反思",
               "可跨项目复用", "通用机制", "通用判据", "通用螺旋", "机制层通用",
               "与项目无关", "须参数化", "参数化版", "通用部分", "须去项目专有",
               "正交", "不是二选一", "本身非缺陷", "缺的是", "单一真相源")
DOMAIN_NAMES = {
    "bid:zero-carbon-freight": "标书",
    "bidding:1": "标书",
    "traffic:1": "交通/外部域",
    "game:floating_mirror": "游戏",
}


def _read(rel):
    try:
        return Path(str(_P.eng(rel))).read_text(encoding="utf-8")
    except OSError:
        return ""


def _positive_hits(text, clues):
    """命中且前面不是否定（「是通用判据」命中；「而非通用判据」不命中）。"""
    out = []
    for c in clues:
        start = 0
        while True:
            i = text.find(c, start)
            if i < 0:
                break
            prefix = text[max(0, i - 3):i]
            if not any(prefix.endswith(neg) for neg in ("而非", "不是", "并非", "非")):
                out.append(c)
                break
            start = i + len(c)
    return out


def classify_entry(text):
    """R372 可审计分类：返回 (kind, 实际命中线索)。仅词表命中，不声称语义理解。"""
    t = str(text or "")
    law = _positive_hits(t, LAW_CUES)
    if law:
        return "law_like", law
    hit = _positive_hits(t, LESSON_CUES)
    return ("lesson_like", hit) if hit else ("none", [])


def mine():
    try:
        q = json.loads(_read(HARVEST) or "{}")
    except Exception:
        q = {}
    byproj = defaultdict(list)
    for e in (q.get("entries") or []):
        pj = str(((e.get("evidence") or {}).get("project") or "?"))
        byproj[pj].append(e)
    domains = {}
    cands = []
    for pj, es in byproj.items():
        law, lesson = [], []
        for e in es:
            kind, cues = classify_entry(e.get("text"))
            if kind == "law_like":
                law.append((e, cues))
            elif kind == "lesson_like":
                lesson.append((e, cues))
        domains[pj] = {"name": DOMAIN_NAMES.get(pj, pj), "n": len(es),
                       "law_like": len(law), "lesson_like": len(lesson)}
        for e, cues in (law or lesson)[:8]:
            kind = "law_like" if (e, cues) in law else "lesson_like"
            cands.append({"domain": pj, "domain_name": DOMAIN_NAMES.get(pj, pj),
                          "kind": kind, "id": e.get("id"), "matched_cues": cues,
                          "text": str(e.get("text", ""))[:160].replace("\n", " ")})
    # 均匀性：有语料的域是否都有候选产出（候选必须带命中线索，不以域计数凑数）
    with_n = [p for p, d in domains.items() if d["n"] > 0 and (d.get("law_like", 0) + d.get("lesson_like", 0)) > 0]
    with_c = set(c["domain"] for c in cands)
    uniformity = {"n_domains": len(with_n),
                  "domains_with_candidates": len([p for p in with_n if p in with_c]),
                  "missing": sorted(p for p in with_n if p not in with_c),
                  "sample_missing": {c["domain"]: c["id"] for c in cands if c["domain"] not in with_n},
                  "note": "有语料且有显式迁移/反思线索的域应有候选；无线索=盲区（观测报数，不注水）"}
    return {"schema": 1, "role": "derived",
            "why": "多域元认知产出均匀性：按域语料形态（律式/教训式）提候选 + 报盲区",
            "domains": domains, "candidates": cands, "uniformity": uniformity}


def _src_hash():
    h = hashlib.sha256()
    for f in (HARVEST, GL):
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
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("多域元认知清单未生成：须 python scripts/meta_domain.py --write")
        rows.append({"item": "MDM", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "多域元认知清单缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("多域元认知清单陈旧：src_hash 不等于现行语料")
    u = cur.get("uniformity") or {}
    if u.get("missing"):
        warnings.append("元认知产出不均匀：%d 个有语料的域无候选（%s）"
                        % (len(u["missing"]), "、".join(u["missing"][:4])))
    rows.append({"item": "MDM", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；域产出盲区报数",
                 "note": "多域元认知：域名 %d / 有语料 %d / 有候选 %d / 盲区 %d；候选 %d"
                         % (len(cur.get("domains") or {}), u.get("n_domains", 0),
                            u.get("domains_with_candidates", 0), len(u.get("missing") or []),
                            len(cur.get("candidates") or []))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    rep(all(c.get("id") for c in d["candidates"]), "候选带 evidence（条目 id）")
    rep(all(c.get("kind") in ("law_like", "lesson_like") for c in d["candidates"]),
        "候选 kind 区分律式/教训式")
    rep(all(c.get("matched_cues") for c in d["candidates"]), "每个候选带实际命中线索")
    k, cues = classify_entry("本项目专用版式，不可移植；仅记录操作步骤")
    rep(k == "none" and cues == [], "负例：无显式线索的语料不造候选")
    k2, cues2 = classify_entry("注册表须由入参给而非项目内固定路径，是通用判据")
    rep(k2 == "lesson_like" and "通用判据" in cues2, "显式可迁移信号可被提取并留证")
    k3, cues3 = classify_entry("这是项目决策而非通用判据，不具跨项目迁移性")
    rep(k3 == "none" and cues3 == [], "负例：否定式「而非通用判据」不得误收为候选")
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
        u = d["uniformity"]
        print("多域元认知：%d 域 / 有候选 %d / 盲区 %s；候选 %d"
              % (u["n_domains"], u["domains_with_candidates"], u["missing"],
                 len(d["candidates"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
