#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""归并建议器：**报候选与依据，不代判**。

为什么需要它（R157）
------------------
上一轮的判定是「归并这一环仍是人工，协同链不全闭环」。但「人工」不等于
「凭空」——人工缺的是**盘点**：27 个 references 文件里哪个是同一族、
哪个是累积节（可压成压缩态）、哪个已被零引用（可冷存）。没有盘点清单，
人工归并就只能靠翻文件，必然拖延，于是又退回"加而不减"。

判据量（对齐缺陷的物理量）
------------------------
缺陷＝「只加不减」。故三个量必须**分别量**，不得混成一个"该压缩"：
  1) 体量集中度：单文件占比（一文件 >30% 即家族上限该管的对象）
  2) 累积节：节内轮次标记（R\\d+）≥3 的节＝按轮追加的化石层，压缩态候选
  3) 引用度：被 SKILL/其他 references 引用的次数；0 引用＝冷存候选
预计回收字节必须给出，执行后由 budget_governor 台账**实测对账**——
预测与实测偏差 >30% 记为「预测失真」，防"估个数就当年纪"。

边界（不做什么）
---------------
不自动改文件、不自动改节号、不自动判定"这两篇是同一族"。
同族判定须给出**可复核依据**（标题族名交集），由人裁定。
"""
import argparse
import json
import re
from pathlib import Path

R_REF = re.compile(r"references/([0-9A-Za-z\-]+)[^\s`」』]*")
HEAD = re.compile(r"^#{2,3}\s+(.+)$", re.M)
ROUND = re.compile(r"\bR\d{2,3}\b")
# 家族上限阈值：单文件占 references 载荷的比例（超过即"一家独大"，压缩首选）
FAMILY_SHARE_PCT = 25.0
# 累积节阈值：节内出现 ≥N 个轮次标记即视为"按轮追加的化石层"
ACCUM_ROUNDS = 3
ACCUM_BYTES = 800


def _text(p):
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _sections(text):
    """按 ## 切节，返回 [(title, body)]。"""
    idx = [(m.start(), m.group(1).strip()) for m in HEAD.finditer(text)
           if m.group(0).startswith("## ")]
    out = []
    for i, (pos, title) in enumerate(idx):
        end = idx[i + 1][0] if i + 1 < len(idx) else len(text)
        out.append((title, text[pos:end]))
    return out


def refs_index(root):
    """谁被引用：SKILL + references + scripts 里出现 `references/NN` 的次数。"""
    root = Path(root)
    cnt = {}
    for base in ("SKILL.md",):
        t = _text(root / base)
        for m in R_REF.finditer(t):
            cnt[m.group(1)] = cnt.get(m.group(1), 0) + 1
    for sub in ("references", "scripts"):
        d = root / sub
        if not d.is_dir():
            continue
        for p in d.iterdir():
            if p.suffix not in (".md", ".py"):
                continue
            for m in R_REF.finditer(_text(p)):
                cnt[m.group(1)] = cnt.get(m.group(1), 0) + 1
    return cnt


def advise(root):
    root = Path(root)
    d = root / "references"
    files = sorted(d.glob("*.md")) if d.is_dir() else []
    total = sum(p.stat().st_size for p in files)
    idx = refs_index(root)
    items = []
    for p in files:
        size = p.stat().st_size
        t = _text(p)
        share = 100.0 * size / max(1, total)
        refs = idx.get(p.stem.split("-")[0], 0)
        secs = _sections(t)
        accum = []
        for title, body in secs:
            nr = len(set(ROUND.findall(body)))
            nb = len(body.encode())
            if nr >= ACCUM_ROUNDS and nb >= ACCUM_BYTES:
                accum.append({"title": title, "rounds": nr, "bytes": nb})
        accum_bytes = sum(a["bytes"] for a in accum)
        verdict = []
        if share >= FAMILY_SHARE_PCT:
            verdict.append("compress:单文件占 %.0f%%（家族上限该管）" % share)
        if accum:
            verdict.append("compress:%d 个累积节（%d B）可压成压缩态" % (len(accum), accum_bytes))
        if refs == 0:
            verdict.append("cooldown:零引用（冷存候选，迁移须留指针）")
        items.append({"file": p.name, "bytes": size, "share_pct": round(share, 1),
                      "refs": refs, "sections": len(secs),
                      "accum_sections": accum, "accum_bytes": accum_bytes,
                      "verdict": verdict,
                      "est_reclaim": (accum_bytes // 2 if accum else 0)})

    # 同族候选：标题族名有交集（去掉"与/和/及"等连接词后比较关键词）
    def keys(name):
        s = re.sub(r"^[0-9]+[A-Za-z]?[-_]", "", name.replace(".md", ""))
        s = re.sub(r"[（(].*?[）)]", "", s)
        parts = re.split(r"[与和的及·、\-—/]+", s)
        return {x for x in parts if len(x) >= 2}

    fam = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            ka, kb = keys(a["file"]), keys(b["file"])
            common = ka & kb
            if common:
                fam.append({"a": a["file"], "b": b["file"],
                            "common": sorted(common),
                            "bytes": a["bytes"] + b["bytes"],
                            "why": "标题族名交集 %s（人裁定是否同族）" % sorted(common)})
    return {"total_bytes": total, "n_files": len(files),
            "share_threshold_pct": FAMILY_SHARE_PCT,
            "items": sorted(items, key=lambda x: -x["bytes"]),
            "family_candidates": fam,
            "note": ("建议仅供参考：同族判定与压缩幅度须人裁定；"
                     "执行后 budget_governor 台账会实测对账，预测偏差 >30%% 记预测失真。")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = advise(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    print("references %d 文件 %d B（阈值：单文件占比 >=%.0f%% 即压缩首选）"
          % (r["n_files"], r["total_bytes"], r["share_threshold_pct"]))
    for it in r["items"]:
        if not it["verdict"]:
            continue
        print("\n%-42s %7d B (%4.1f%%) 引用 %d" %
              (it["file"], it["bytes"], it["share_pct"], it["refs"]))
        for v in it["verdict"]:
            print("   - " + v)
        for a_s in it["accum_sections"][:6]:
            print("       · %s（%d 轮 / %d B）" % (a_s["title"][:46], a_s["rounds"], a_s["bytes"]))
    if r["family_candidates"]:
        print("\n-- 同族候选（人裁定）--")
        for f in r["family_candidates"]:
            print("  %s + %s  [%s]" % (f["a"], f["b"], ",".join(f["common"])))
    print("\n" + r["note"])


if __name__ == "__main__":
    main()
