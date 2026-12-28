#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""borrowed_from_scan.py — 复盘追加·借源消费扫描（R493·SOP-125 结构化消费判定的机制抓手）

第一性（用户「要从机制和控制点落点上去抓住它·单轮捕获非常困难则实践完追加/多轮复盘追加·
形式上没有≠真的没有」）：真消费高频藏在「登记新认知时 borrowed_from 引用了旧台账认知」里，
但每轮 surfacing 只盯 1 条 CONSUME 候选，这种「被引用」的旧认知消费极易漏捕。
本扫描＝复盘追加的机制抓手：解析台账条目 borrowed_from → 抽出对既有台账认知（N/M/D/C/R 条目式）
的引用 → 对照 reuse-engagement 复用计数 → surface「被引用但复用停滞」候选，供结构化消费判定
（申报＋核查·记/不记）。**只 surface·绝不自动 --record**（gaming 红线·裁定留人）。
非实例修复：一次建好·全量历史＋未来条目的借源消费都可复盘追加，不逐条手查。

与既有机制的关系：
- surfacing（active_cognition_loop）＝每轮前瞻·surface 1 条最可吸收候选（工作上下文感知）。
- 本扫描＝复盘追加·回看历史条目的 borrowed_from 借源·surface 被引用但复用停滞的旧认知。
  两者互补：前瞻盯「下一步最该消费谁」，复盘抓「已经借了源却没记消费」的漏网。
- SOP-125 结构化消费判定＝surface 出来的候选仍须申报＋核查（记/不记），本扫描不替代判定。

实测发现（R493 首次全量扫描·本脚本的第一性价值所在）：629 条借源引用·594 条被引认知复用≤1——
**borrowed_from 是「引用/建基于」字段，不是消费信号**；绝大多数是历史正常引用（C-334→C-333 之类链）。
故本扫描只作**诊断**（呈现引用-消费落差·暴露「重生产·轻消费」存量），**绝不把借源自动当消费计**
（那是通胀·gaming 红线）。真消费捕获无干净自动信号·仍须逐条过 SOP-125 结构化判定——这正是本扫描
surfacing 出来交人裁、而非代裁的原因。

用法：
  python borrowed_from_scan.py                # 扫描·surface 被引用但复用停滞候选（升序）
  python borrowed_from_scan.py --min-reuse 1  # 只列被引认知复用≤N 的候选（缺省 1）
  python borrowed_from_scan.py --selftest     # 自证
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

ROOT = HERE.parent
REUSE_REL = ("archive", "governance", "reuse-engagement.jsonl")
KINDS = ("N", "M", "D", "C", "R")


def _extract_refs(borrowed):
    """从 borrowed_from 文本抽台账认知引用（X-NNN·X∈N/M/D/C/R）。纯串法·无正则反斜杠。

    borrowed_from 形态：「R-412（诚实评估实例）, N-377（④判据级教训）, references/125-…」——
    只取「（」前的 token，且须是 KINDS-数字 才计；references/SOP/脚本名等非条目式引用不计。
    """
    if not borrowed:
        return []
    refs = []
    for part in borrowed.replace("，", ",").split(","):
        token = part.strip().split("（")[0].strip()
        if "-" in token:
            prefix, num = token.split("-", 1)
            if prefix in KINDS and num.isdigit():
                refs.append(prefix + "-" + num)
    return refs


def _extract_borrowed_from(entry_text):
    """从条目全文抽 borrowed_from 行内容；无则空串。"""
    for line in (entry_text or "").splitlines():
        s = line.strip()
        for lead in ("- borrowed_from:", "borrowed_from:"):
            if s.startswith(lead):
                return s.split(":", 1)[1].strip()
    return ""


def _load_reuse_counts(root):
    """{cognition: 复用记录条数}·reuse-engagement.jsonl 缺失/空 → {}（诚实报零不崩）。"""
    p = Path(root).joinpath(*REUSE_REL)
    counts = {}
    if not p.is_file():
        return counts
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return counts
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        c = r.get("cognition")
        if c:
            counts[c] = counts.get(c, 0) + 1
    return counts


def scan(root, entry_texts=None):
    """返回 [{entry, borrowed, borrowed_reuse}]·按被引认知复用计数升序（停滞优先）。

    entry_texts 可注入（自证/测试）；缺省经 active_cognition_loop._entry_texts() 取台账全文。
    自引用（entry==borrowed）不计。
    """
    if entry_texts is None:
        import active_cognition_loop as ACL
        entry_texts = ACL._entry_texts()
    reuse = _load_reuse_counts(root)
    out = []
    for eid, etext in entry_texts.items():
        for ref in _extract_refs(_extract_borrowed_from(etext)):
            if ref == eid:
                continue
            out.append({"entry": eid, "borrowed": ref, "borrowed_reuse": reuse.get(ref, 0)})
    out.sort(key=lambda x: (x["borrowed_reuse"], x["borrowed"], x["entry"]))
    return out


def _report(rows, min_reuse):
    stalled = [r for r in rows if r["borrowed_reuse"] <= min_reuse]
    print("借源消费复盘扫描·borrowed_from → reuse-engagement 对照（只 surface·不自动 --record）")
    print("=" * 66)
    print("借源引用总数 %d · 其中被引认知复用≤%d（停滞·潜在漏捕候选）%d 条" % (len(rows), min_reuse, len(stalled)))
    print("-" * 66)
    for r in stalled[:40]:
        print("  %s 借源 %s（该认知复用记录=%d）" % (r["entry"], r["borrowed"], r["borrowed_reuse"]))
    if len(stalled) > 40:
        print("  …另 %d 条（复用停滞候选·按升序截断）" % (len(stalled) - 40))
    print("-" * 66)
    print("裁定留人：候选须过 SOP-125 结构化消费判定（申报＋核查）才记/不记；本扫描不代裁、不自动 --record。")
    print("unknown 复用（=0）≠ 未消费·可能只是登记通道没捕获——正是本扫描要 surfaced 的漏网。")
    return stalled


def selftest():
    ok = True
    def rep(label, cond):
        nonlocal ok
        print("  %s %s" % ("PASS" if cond else "FAIL", label))
        ok = ok and cond

    # 1) 引用抽取：条目式计·非条目式（references/SOP/脚本）不计
    refs = _extract_refs("R-412（诚实评估实例）, N-377（④判据级教训）, references/125-R474-真实认知消费落地SOP.md, SOP 131§九#6, scripts/foo.py")
    rep("抽条目式引用·非条目式不计", refs == ["R-412", "N-377"])
    # 2) 中文逗号＋全角括号混排
    rep("中文逗号/全角括号兼容", _extract_refs("N-1（甲），M-2（乙）") == ["N-1", "M-2"])
    # 3) 非法形态不计（N- 无数字 / X-9 / 小写）
    rep("非法形态不计", _extract_refs("N-（空）, X-9, n-5, 123") == [])
    # 4) borrowed_from 行抽取
    rep("borrowed_from 行抽取", _extract_borrowed_from("头部\n- borrowed_from: N-9（x）, C-8（y）\n- falsifier: z") == "N-9（x）, C-8（y）")
    rep("无 borrowed_from → 空", _extract_borrowed_from("头部\n- falsifier: z") == "")
    # 5) scan：注入 texts·复用计数对照·自引用剔除·升序
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        gov = root / "archive" / "governance"
        gov.mkdir(parents=True)
        (gov / "reuse-engagement.jsonl").write_text(
            json.dumps({"cognition": "N-5"}) + "\n" + json.dumps({"cognition": "N-5"}) + "\n",
            encoding="utf-8")
        texts = {
            "E-1": "- borrowed_from: N-5（甲）, C-3（乙）\n",   # N-5 reuse=2, C-3 reuse=0
            "E-2": "- borrowed_from: E-1（自引用应剔）\n",        # E-1 非 KINDS·不计
            "E-3": "无 borrowed_from\n",
        }
        rows = scan(root, entry_texts=texts)
        rep("scan 剔除非条目式/自引用", all(r["entry"] != "E-2" and r["entry"] != "E-3" for r in rows))
        rep("scan 复用计数对照", any(r["entry"] == "E-1" and r["borrowed"] == "N-5" and r["borrowed_reuse"] == 2 for r in rows))
        rep("scan 升序（复用低在前）", rows and rows[0]["borrowed_reuse"] <= rows[-1]["borrowed_reuse"])
        rep("scan C-3 复用=0（unknown≠未消费）", any(r["borrowed"] == "C-3" and r["borrowed_reuse"] == 0 for r in rows))
    # 6) reuse 文件缺失 → 诚实报零不崩
    import tempfile as _tf
    with _tf.TemporaryDirectory() as td2:
        rep("reuse 缺失 → 全 0 不崩", scan(Path(td2), entry_texts={"E": "- borrowed_from: N-1（x）\n"})[0]["borrowed_reuse"] == 0)

    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    min_reuse = 1
    if "--min-reuse" in argv:
        try:
            min_reuse = int(argv[argv.index("--min-reuse") + 1])
        except (ValueError, IndexError):
            print("--min-reuse 需整数")
            return 2
    rows = scan(ROOT)
    _report(rows, min_reuse)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))