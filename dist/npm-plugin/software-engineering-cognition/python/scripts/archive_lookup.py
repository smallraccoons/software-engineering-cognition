#!/usr/bin/env python3
"""archive_lookup.py — 冷存块唯一定位检索器（R32 检索优化）

背景：R24 幂等修复前，冷存中同一编号出现多次（R12×4、R15×2），
索引也曾重复登记。仅按「轮号」检索有歧义（实测 R12 4 个候选）。
本检索器按「编号 + 温层指针记录的字节数」二元组唯一定位，实测
29/29 指针零歧义。温层指针形如：

    ## R12（已归档，见 2026-11-25-日志轮转.md）

    > 原文 2820 B 已完整迁入 2026-11-25-日志轮转.md，本处留索引指针。

用法：
    python archive_lookup.py --check              # 全量校验：指针→冷存唯一定位
    python archive_lookup.py --id R12 --bytes 2820  # 精确取回某块原文
"""
import argparse
import io
import os
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent  # 默认；R34 支持 --root 覆盖以做副本负样本

PTR_RE = re.compile(
    r"^##\s*((?:JR-\d+|R\d+))（已归档，见 ([^）]+)）\s*\n\s*\n"
    r"> 原文 (\d+) B 已完整迁入", re.M)
HEAD_RE = re.compile(r"^##\s*((?:JR-\d+|R\d+))\b[^\n]*\n", re.M)

# R169：冷存指针的第二种载体——知识卷的**轮次节**。账本类块的标题以 R<n> 开头
# （`## R12`），知识卷的轮次节标题是「## 八、R151 实测回填…」（轮号在中段）。
# 原检索器只认前一种 ⇒ 45/47 这类卷迁出去的块，指针在暖层、检索器看不见，
# P（冷层可解析率）分母里根本没有它们 ⇒ 迁了也等于没迁（无消费判据）。
# **尺子必须与载体同宽**：指针的物理量是"指向某块原文"，不是"属于哪个账本"。
PTR_RE_ANY = re.compile(r"^> \[已归档\] (.+?) · (\d+) B → (\S+)\s*$", re.M)
HEAD_ANY = re.compile(r"^## (.+)$", re.M)
# R169：冷存指针的**第三种**载体——R157 的「压缩态」减法档：
#   > **压缩态**（R157）。全文逐字见 `archive/cold/45-附录….md` §13。
# 它没有字节数（正文被压缩成摘要，不是整块迁出），身份是"冷存文件 + 小节号"。
# 原检索器只认账本式指针（`## R12（已归档，见 …）` + 字节数）⇒ 这 5 条指针
# 在 P 的分母里**根本不存在**，冷存也就没有消费判据（产出了没人核）。
PTR_RE_CAP = re.compile(
    r"见\s*`(archive/cold/[^`]+\.md)`\s*(?:§\s*([\d.]+))?", re.M)
HEAD_ANY = re.compile(r"^## (.+)$", re.M)


def _is_archive_head(line):
    return "[已归档]" in line


def cold_blocks(path):
    text = io.open(path, encoding="utf-8").read()
    # R169：先按通用标题切（知识卷的冷存块标题不是 R<n> 开头），
    # 每块同时给出两种身份：`id`（账本类＝轮号，其余＝标题）与 `title`（标题原文）。
    # 身份多给一种，不是放宽匹配——`resolve` 仍要求"编号**或**标题"唯一命中。
    marks = list(HEAD_ANY.finditer(text))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        seg = text[m.start():end]
        title = m.group(1).strip()
        rm = re.match(r"((?:JR-\d+|R\d+))\b", title)
        out.append({"id": rm.group(1) if rm else title,
                    "title": title,
                    "round": int(re.search(r"\bR(\d+)\b", title).group(1))
                             if re.search(r"\bR(\d+)\b", title) else None,
                    "bytes": len(seg.encode("utf-8")),
                    "text": seg})
    return out


def warm_pointers(root=None):
    root = Path(root).resolve() if root else ROOT
    refs = root / "references"
    ptrs = []
    # R169：指针的射程＝**全部** references/*.md，不是三本账本。
    # 原实现只扫账本 ⇒ 知识卷迁出的块没有指针登记，P 的分母里看不见它们。
    for p in sorted(refs.glob("*.md")):
        t = io.open(p, encoding="utf-8").read()
        for m in PTR_RE.finditer(t):
            ptrs.append({"from": p.name, "id": m.group(1),
                         "cold": m.group(2), "bytes": int(m.group(3)),
                         "form": "ledger"})
        for m in PTR_RE_ANY.finditer(t):
            cold = m.group(3)
            if cold.startswith("archive/"):
                cold = cold[len("archive/"):]
            ptrs.append({"from": p.name, "id": m.group(1).strip(),
                         "cold": cold, "bytes": int(m.group(2)),
                         "form": "section"})
        for m in PTR_RE_CAP.finditer(t):
            cold = m.group(1)[len("archive/"):]
            ptrs.append({"from": p.name, "id": (m.group(2) or "").strip() or None,
                         "cold": cold, "bytes": None,
                         "form": "compressed"})
    return ptrs


def resolve(ptr, blocks, tol=3):
    """按 (身份, 字节数) 唯一定位；tol 容忍轮转器的指针换行开销。

    R169：身份三形态——
      · 账本块：轮号 + 字节数（`R12` / 2820 B）；
      · 知识卷块：标题 + 字节数（同一轮可有多节，轮号不唯一）；
      · 压缩态：冷存文件 + 小节号（无字节数，正文被压缩成摘要）。
    无字节数时不得退回"文件存在即通过"：必须命中**唯一**小节，
    否则"指向某节"退化成"指向某文件"，指针失去判别力。
    """
    if ptr.get("bytes") is None:
        ident = ptr.get("id")
        if not ident:
            # 整文件指针（`全文逐字见 archive/cold/X.md`，无 §）：它声称的是
            # "全文在这个文件里"，物理量是**文件而非某块**，故只须文件存在且有内容。
            # 这不是放水：声称的力就是存在性；伪造它的方式是文件被删或成空，
            # 两种都会红。指向某节的指针则不适用本条（须唯一命中，见下）。
            return blocks[0] if blocks else None
        cand = [b for b in blocks
                if b["id"] == ident or b["title"].startswith(ident)
                or b["title"].startswith(ident + ".")]
        return cand[0] if len(cand) == 1 else None
    cand = [b for b in blocks
            if (b["id"] == ptr["id"] or b["title"] == ptr["id"])
            and abs(b["bytes"] - ptr["bytes"]) <= tol]
    return cand[0] if len(cand) == 1 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="全量校验所有温层指针")
    ap.add_argument("--id", help="按编号精确取回（须配 --bytes）")
    ap.add_argument("--bytes", type=int, help="温层指针记录的字节数")
    ap.add_argument("--root", default=str(ROOT), help="skill 根目录（R34：副本负样本用）")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    archive = root / "archive"
    if not (args.check or args.id):
        ap.error("须指定 --check 或 --id/--bytes")

    if args.id:
        if args.bytes is None:
            ap.error("--id 须配 --bytes（编号在冷存中可能重复）")
        ptr = {"id": args.id, "bytes": args.bytes}
        # R33：兼容历史按日命名与七要素月度归档两种冷层文件名
        # R169：知识卷的块按块成文件（archive/cold/*.md），同属冷层
        files = [archive / f for f in os.listdir(archive)
                 if f.endswith("日志轮转.md")]
        cold_dir = archive / "cold"
        if cold_dir.is_dir():
            files += sorted(cold_dir.glob("*.md"))
        hit = []
        for f in files:
            for b in cold_blocks(f):
                if b["id"] == ptr["id"] and abs(b["bytes"] - ptr["bytes"]) <= 3:
                    b = dict(b)
                    b["_cold"] = str(f.relative_to(archive)).replace("\\", "/")
                    hit.append(b)
        if len(hit) != 1:
            print("定位失败：候选数=%d（编号+字节须唯一）" % len(hit))
            return 2
        # R389：冷存检索留痕（use 侧证据）——此前只有“能取回”，没有“是否被取用过”的读数。
        try:
            import datetime as _dt
            import json as _json
            rec = {"at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "op": "retrieve",
                   "id": args.id, "bytes": args.bytes, "cold": hit[0].get("_cold", "")}
            with open(archive / ".ref-access.jsonl", "a", encoding="utf-8") as fh:
                fh.write(_json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass
        sys.stdout.write(hit[0]["text"])
        return 0

    ptrs = warm_pointers(root)
    by_cold = {}
    for p in ptrs:
        by_cold.setdefault(p["cold"], []).append(p)
    ok, bad = 0, []
    for cold, group in by_cold.items():
        path = archive / cold
        if not path.exists():
            bad += [(p["id"], "冷存文件不存在：" + cold) for p in group]
            continue
        blocks = cold_blocks(path)
        for p in group:
            if resolve(p, blocks):
                ok += 1
            else:
                cand = [b["bytes"] for b in blocks if b["id"] == p["id"]]
                bad.append((p["id"] or p["cold"],
                            "指针%s B；冷存同编号字节=%s" % (p["bytes"], cand)))
    print("指针总数 %d / 唯一定位 %d / 歧义或缺失 %d" %
          (len(ptrs), ok, len(bad)))
    for bid, why in bad[:10]:
        print("  %s: %s" % (bid, why))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
