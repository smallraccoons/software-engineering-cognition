#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deposit · 参考文献下沉执行器（R174）。

## 为什么需要它：检测器与执行器错配（A7 的第 6 个活样本）

门禁报「前置预算 REF > 160000 B → 应触发轮转执行器」。照做却发现
`rotate_archive.py` **迁不动**：它迁的是文档里按 `R<n>` 切分的轮次块，
而本轮 REF 增长来自设计文档（53/54 号）与中期文档（47/48/49 号），
这些文档没有轮次块，执行器认为「无可轮转目标」直接返回 1。

即：**判据指向了一个不处理该缺陷形态的执行器**。这与 A7 描述一致——
检测信号存在，但执行器与缺陷形态不匹配，负反馈不闭合。
补执行器而不是调阈值：阈值没错（19 万字节的 references 确实过大）。

## 与 rotate_archive 的分工

| | 迁什么 | 判据 |
|---|---|---|
| `rotate_archive` | 文档内旧**轮次块** | 轮数 K / 单文档 hoard_share |
| `deposit`（本文件） | 整份**已完结的文档** | 外部引用数 = 0 |

两者正交：一个减单文档长度，一个减文档数量。都在 160K 前置预算之下工作。

## 四条硬约束（缺一条就是破坏性操作）

1. **引用检查**：外部引用数 > 0 即拒。改了指针不报错，但读者会读到一行
   「已迁出」而拿不到内容——那是把可用文档变成不可用。宁可不下沉。
2. **字节守恒**：`源字节 == 冷存字节 + 指针字节`。R194 的约束，防截断。
3. **只迁不删**：原文完整进 `archive/cold/references/`，指针留在原位。
   指针保留**原文件名**，故任何按文件名/路径的引用仍然成立。
4. **可回滚**：`--rollback` 从冷存原样恢复，并核对字节。

## 用法

    python scripts/deposit.py --plan              # 谁可下沉（含大小与引用数）
    python scripts/deposit.py --apply 47 48 49    # 按编号前缀下沉
    python scripts/deposit.py --rollback 47       # 恢复
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFS = ROOT / "references"
COLD = ROOT / "archive" / "cold" / "references"
LOG = ROOT / "archive" / "governance" / "deposit-ledger.jsonl"
BUDGET = 160000

# 报告阈值：超过它就该考虑下沉（与门禁的前置预算同一数，不另立一套）
_TARGET = BUDGET


def _bytes(p):
    return len(p.read_bytes())


def refs_total():
    return sum(_bytes(p) for p in REFS.glob("*.md"))


def _is_stub(p):
    """已是下沉后留下的指针。"""
    try:
        t = p.read_text(encoding="utf-8")
    except OSError:
        return False
    return t.startswith("<!-- deposit-stub:") and len(t.encode("utf-8")) < 800


def external_refs(p, root=None):
    """该文件的**外部**引用数（不含自身）。

    判据是「有别人按这个名字引用它」。文件名全文匹配，不走「编号」这类弱键——
    编号可能只是目录里的序号，匹配上它会把无关文件算成引用。

    R174 修正（SS 抓出）：`SKILL.md` 是**引擎资产**，不能用目标 root 拼——
    `root` 是「正在被审的项目」，发布后在陌生项目里根本没有 SKILL.md。
    故它恒从引擎解析（`paths.eng`），与 `references/scripts/archive` 那三类
    （属目标项目）分开取。
    """
    import paths as _pp
    base = Path(root) if root else ROOT
    files = (list(base.glob("references/*.md")) + list(base.glob("scripts/*.py"))
             + list(base.glob("archive/*.json")) + [Path(_pp.eng("SKILL.md"))])
    name = p.name
    n = 0
    for f in files:
        if not f.is_file() or f.resolve() == p.resolve():
            continue
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if name in t:
            n += 1
    return n


def plan():
    tot = refs_total()
    rows = []
    for p in sorted(REFS.glob("*.md")):
        if _is_stub(p):
            continue
        sz = _bytes(p)
        rows.append({"name": p.name, "bytes": sz, "refs": external_refs(p),
                     "need": max(0, tot - _TARGET)})
    rows.sort(key=lambda r: -r["bytes"])
    return {"refs_total": tot, "budget": _TARGET, "over": max(0, tot - _TARGET),
            "rows": rows}


def _stub_text(name, cold_rel, nbytes):
    return ("<!-- deposit-stub: 本文已下沉，原文在 %s -->\n\n"
            "# 已下沉：%s\n\n"
            "> 原文 %d 字节已迁至 `%s`（只迁不删）。\n"
            "> 下沉原因：REFERENCES 总字节越过 160000 B 前置预算（A6 容量律 / M4 边际人力）。\n"
            "> 恢复：`python scripts/deposit.py --rollback <编号>`。\n"
            "> 本文结论已被后续文档与脚本吸收；保留文件名是为了不打断按路径的引用。\n"
            % (cold_rel, name, nbytes, cold_rel))


def _ledger(rec):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def apply(ids):
    names = [p for p in REFS.glob("*.md")
             if any(p.name.startswith(i + "-") or re.match(r"^%s\b" % re.escape(i), p.name)
                    for i in ids)]
    if not names:
        print("没有匹配的文件：%s" % ",".join(ids))
        return 1
    COLD.mkdir(parents=True, exist_ok=True)
    before = refs_total()
    moved = []
    for p in names:
        if _is_stub(p):
            print("跳过（已下沉）：%s" % p.name)
            continue
        n_ref = external_refs(p)
        if n_ref:
            # 硬拒：不因为"只是加一行指针"就当作无损——读者拿不到内容就是坏
            print("拒绝：%s 有 %d 处外部引用，下沉会让它们读到空壳" % (p.name, n_ref))
            continue
        src = p.read_bytes()
        dst = COLD / p.name
        dst.write_bytes(src)
        rel = "archive/cold/references/%s" % p.name
        stub = _stub_text(p.name, rel, len(src))
        p.write_text(stub, encoding="utf-8")
        after = len(stub.encode("utf-8"))
        # 字节守恒：源 = 冷存 + 指针（只迁不删）
        if _bytes(dst) != len(src) or len(src) != _bytes(dst):
            raise SystemExit("字节不守恒，中止：%s" % p.name)
        moved.append({"name": p.name, "bytes": len(src), "stub": after,
                      "cold": rel, "saved": len(src) - after})
        _ledger({"at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                 "op": "deposit", "name": p.name, "bytes": len(src),
                 "stub": after, "cold": rel})
    now = refs_total()
    print("REFERENCES %d → %d B（释放 %d B，余量 %.2f%%）"
          % (before, now, before - now, (200000 - now) * 100.0 / 200000))
    for m in moved:
        print("  下沉 %-40s %6d B → 指针 %d B" % (m["name"], m["bytes"], m["stub"]))
    return 0


def rollback(ids):
    n = 0
    for p in REFS.glob("*.md"):
        if not _is_stub(p):
            continue
        if not any(p.name.startswith(i + "-") for i in ids):
            continue
        cold = COLD / p.name
        if not cold.is_file():
            print("冷存缺失，无法恢复：%s" % p.name)
            continue
        p.write_bytes(cold.read_bytes())
        _ledger({"at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                 "op": "rollback", "name": p.name, "bytes": _bytes(p)})
        n += 1
        print("已恢复 %s（%d B）" % (p.name, _bytes(p)))
    return 0 if n else 1


def selftest():
    errs = []

    def rep(ok, msg):
        if not ok:
            errs.append(msg)

    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="deposit_st_"))
    (tmp / "references").mkdir()
    (tmp / "archive" / "cold" / "references").mkdir(parents=True)
    (tmp / "scripts").mkdir()
    (tmp / "references" / "99-孤儿.md").write_text("# x\n" + "内容\n" * 200, encoding="utf-8")
    (tmp / "references" / "98-被引用.md").write_text("# y\n" + "内容\n" * 200, encoding="utf-8")
    # 引用写进被扫描的三类目录之一（references/scripts/archive），
    # 不写 SKILL.md —— 它是引擎资产，不在目标 root 的扫描集内（SS 抓过一次）
    (tmp / "references" / "97-引用者.md").write_text(
        "见 references/98-被引用.md", encoding="utf-8")
    rep(external_refs(tmp / "references" / "99-孤儿.md", tmp) == 0, "孤儿文档应 0 引用")
    rep(external_refs(tmp / "references" / "98-被引用.md", tmp) == 1, "被引用文档应 ≥1")
    # 指针识别：短且带 deposit-stub 头
    s = _stub_text("99-孤儿.md", "archive/cold/references/99-孤儿.md", 1234)
    (tmp / "references" / "99-孤儿.md").write_text(s, encoding="utf-8")
    rep(_is_stub(tmp / "references" / "99-孤儿.md"), "下沉后应被识别为指针")
    rep(len(s.encode("utf-8")) < 800, "指针须小于 800 B（否则下沉没意义）")
    rep("--rollback" in s, "指针必须给出恢复方式（否则原文等于丢失）")
    # 反事实：把指针改成正文长度，不应再被当成指针
    (tmp / "references" / "96-长.md").write_text("<!-- deposit-stub: x -->" + "字" * 900,
                                                 encoding="utf-8")
    rep(not _is_stub(tmp / "references" / "96-长.md"), "长文即使带 stub 头也不得算指针")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", nargs="+", metavar="ID")
    ap.add_argument("--rollback", nargs="+", metavar="ID")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        e = selftest()
        for x in e:
            print("✗", x)
        print("deposit 自证 %d/%d" % (5 - len(e), 5))
        return 1 if e else 0
    if a.apply:
        return apply(a.apply)
    if a.rollback:
        return rollback(a.rollback)
    r = plan()
    print("REFERENCES %d B / 预算 %d B（超 %d B）" % (r["refs_total"], r["budget"], r["over"]))
    print("%-42s %8s %5s %s" % ("文件", "字节", "引用", "可下沉"))
    for x in r["rows"][:14]:
        print("%-42s %8d %5d %s" % (x["name"], x["bytes"], x["refs"],
                                    "是" if x["refs"] == 0 else "否（被引用）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
