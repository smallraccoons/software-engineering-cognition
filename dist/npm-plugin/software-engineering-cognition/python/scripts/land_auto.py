#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落位自动化：机制位认知 → 判据候选（**只出建议，默认不写**）。

先定义问题，再解决
----------------
"落位"＝把一条认知映射到承载它的判据。定义清楚需要三件：
  ① 认知侧：locus=mechanism（不变量）才有资格要求判据化（landing_triage 给）
  ② 判据侧：判据须有可比较的语义面（criteria-index 的 desc/cell 已有）
  ③ 匹配侧：可机算的相似度 + **置信门槛** + 无把握即交人工（不得靠猜）

自动化率必须如实报：能自动的条数 / 须人工的条数。若宣称"已自动化"而实际
只覆盖 10%，那与"判据化率 0% 却报通过"是同一类造假。

本模块**不改判据**、不新增判据，只给候选；写回也只在 `--apply` 且
置信达标时进行，且记 `landing_by=machine:land_auto`，人工可推翻并留痕。
"""
import json
import re
from pathlib import Path

QUEUE_REL = "references/harvest-queue.json"
IDX_REL = "archive/.criteria-index.json"


def _bigrams(s):
    s = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", s or "")
    if len(s) < 2:
        return set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def score(entry, crit):
    """条目对判据的覆盖度：条目 2-gram 落在判据语义面里的比例。

    只算**召回**不算精确率：机制位条目通常比判据 desc 长，
    精确率会系统性地惩罚长条目（那是长度差异，不是语义差异）。
    """
    eb = _bigrams(" ".join([str(entry.get("text") or ""),
                            str(entry.get("family") or "")]))
    if not eb:
        return 0.0
    best = 0.0
    for _name, v in crit.items():
        cb = _bigrams(" ".join([_name, str(v.get("desc") or ""),
                               " ".join(map(str, v.get("cell") or []))]))
        if not cb:
            continue
        best = max(best, len(eb & cb) / len(eb))
    return best


def suggest(root, min_conf=0.12, margin=1.6, topk=3):
    """出落位候选。**分母＝未落位全集（status=open）**，不是本模块能处理的那一支。

    R173 修（原实现三处射程缺陷，同一母规则：分母静默缩水）：
      1) 原分母把 status≠open（baseline/landed/waived）也算了进去 —— 已处置的条目
         不该占未落位的分母，否则「落位率」被系统性地低估或高估。
      2) 原实现对 `locus != mechanism` 一律 `continue`，**既不报数也不报原因**。
         实测 open 316 条里 mechanism 仅 73，其余 undecidable 68 / sample 50 /
         config 46 / ledger 8 / None 71 全部静默消失 —— 射程外不报缺陷、只报通过。
      3) `locus=None` 是**定域失败**（不是「无候选」），必须单列并计入缺口（M6）：
         拿「没跑定域」当「没有可落位之处」，等于给失败发合格证。

    输出三支之外必须带 `skipped`（按 locus 分部的**条数 + id 样例**）与
    `undetermined`（None 的 id），下游才有定位能力，不必回头翻队列。
    """
    q = _load(Path(root) / QUEUE_REL)
    idx = _load(Path(root) / IDX_REL)
    if not q or not idx:
        return {"ok": False, "why": "队列或索引不可读"}
    crit = idx.get("criteria") or {}
    hit, human, none = [], [], []
    skipped = {}        # locus -> [id]（非 mechanism：本模块不处理，但必须报数）
    undetermined = []   # locus 缺失：定域失败
    n_open = 0
    for e in q.get("entries") or []:
        if str(e.get("status") or "open") != "open":
            continue
        n_open += 1
        loc = str(e.get("locus") or "").strip()
        if not loc:
            undetermined.append(e.get("id"))
            continue
        if loc != "mechanism":
            skipped.setdefault(loc, []).append(e.get("id"))
            continue
        vals = e.get("landing")
        vals = (vals if isinstance(vals, list) else [vals]) if vals else []
        if any(str(x).startswith(("rule:", "gate:")) for x in vals):
            continue  # 已落判据
        scored = []
        eb = _bigrams(" ".join([str(e.get("text") or ""), str(e.get("family") or "")]))
        for name, v in crit.items():
            cb = _bigrams(" ".join([name, str(v.get("desc") or ""),
                                   " ".join(map(str, v.get("cell") or []))]))
            if eb and cb:
                scored.append((len(eb & cb) / len(eb), name))
        scored.sort(reverse=True)
        scored = scored[:topk]
        if not scored or scored[0][0] < min_conf:
            none.append({"id": e.get("id"), "best": scored[0] if scored else None})
            continue
        top = scored[0]
        second = scored[1][0] if len(scored) > 1 else 0.0
        if second and top[0] / max(second, 1e-9) < margin:
            human.append({"id": e.get("id"), "top": scored,
                          "why": "top1/top2 差距不足 %.1f 倍，语义歧义" % margin})
            continue
        hit.append({"id": e.get("id"), "pick": top[1], "conf": round(top[0], 3),
                    "runners": [(round(s, 3), n) for s, n in scored[1:]]})

    handled = len(hit) + len(human) + len(none)
    skipped_n = sum(len(v) for v in skipped.values())
    # 分母守恒：open = 本模块三支 + 他 locus + 定域失败（不守恒即报错，不静默）
    balanced = (handled + skipped_n + len(undetermined) == n_open)
    return {"ok": True, "auto": hit, "need_human": human, "no_match": none,
            "counts": {"auto": len(hit), "human": len(human), "none": len(none),
                       "open_total": n_open,
                       "skipped_by_locus": {k: len(v) for k, v in sorted(skipped.items())},
                       "skipped": skipped_n,
                       "undetermined": len(undetermined),
                       "denominator": handled,
                       "balanced": balanced},
            "undetermined_ids": undetermined[:20],
            "skipped_sample": {k: v[:5] for k, v in sorted(skipped.items())}}


def apply(root, picks):
    """写回 landing=rule:<name>（附 landing_by 留痕）。只接受已确认的 picks。"""
    p = Path(root) / QUEUE_REL
    q = _load(p)
    by = {x["id"]: x["pick"] for x in picks}
    n = 0
    for e in q.get("entries") or []:
        if e.get("id") in by:
            e["landing"] = "rule:" + by[e["id"]]
            e["landing_by"] = "machine:land_auto"
            n += 1
    if n:
        p.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--min-conf", type=float, default=0.12)
    a = ap.parse_args()
    r = suggest(a.root, min_conf=a.min_conf)
    c = r.get("counts") or {}
    # 一行口径自述：未落位全集必须逐支列全，任何一支缺了就说明分母又缩水了。
    print("未落位 %d = 本模块可处理 %d（auto %d / human %d / none %d）"
          " + 他 locus %d %s + 定域失败 %d%s"
          % (c.get("open_total", 0), c.get("denominator", 0),
             c.get("auto", 0), c.get("human", 0), c.get("none", 0),
             c.get("skipped", 0), c.get("skipped_by_locus") or {},
             c.get("undetermined", 0),
             "" if c.get("balanced") else "  ← 分母不守恒（BLOCKED）"))
    if c.get("undetermined"):
        print("定域失败（locus 缺失，不是「无候选」）：%d 条，例 %s"
              % (c["undetermined"], (r.get("undetermined_ids") or [])[:5]))
    print(json.dumps({k: (v if k != "auto" else v[:5]) for k, v in r.items()
                      if k != "need_human" and k != "no_match"},
                     ensure_ascii=False, indent=1)[:1500])
    print("counts:", json.dumps(c, ensure_ascii=False))
    if a.apply and r.get("auto"):
        print("applied:", apply(a.root, r["auto"]))
