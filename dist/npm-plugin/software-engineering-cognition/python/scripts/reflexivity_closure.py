#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reflexivity_closure.py — 自反闭环审计（R474 非实例修复 · R474 口径修复）

第一性根因（双向认知网络上行回流入口不对称不闭环）：
  真实任务（PIL/PR-xxx）有强制认知回流——decide 须 cognition_ref 或
  no_new_cognition_reason；轮次工作（Rxxx 治理/维护）却无强制：认知记录全靠
  智能体自觉。而 active_cognition_loop.mine() 五源（ablation/gate_gap/
  contradiction/crosscut/metabolism）全是机制层源，「轮次工作产生的可推广认知」
  这个实践层源不在挖掘面。→ 实践认知只能自觉「漏进」台账，漏了则自反性失守。
  这是结构盲区，非个体疏忽（R474 批量修复方法认知未回流即实证）。

修复（把 PIL 的强制纪律推广到轮次工作·非实例·改机制惠及所有未来轮）：
  自反闭环不变量——每轮工作必须闭合认知环，三态之一：
    reflowed  有 C/M/D/N/R 锚点条目（认知已落台账一等公民）
    declared  显式声明「无新认知：<理由>」（对齐 PIL no_new_cognition_reason）
    gap       两者皆无（自反缺口·候选：须补认知或补声明）
  审计报闭合率＋近期缺口候选，接入螺旋每轮被消费（脱死骨架）。

R474 口径修复（用户批准「完整消解」·修读侧口径·不动 reflow_guard 共享解析）：
  ① 宽容识别：原 parse_entries 只认严格格式锚点（粗体内括号轮号），漏掉
    C1b/C1c/C1d/C2 等变体写法 → 闭合率被低估（实测 0.535·真账 297 轮仅认 159）。
    本模块在 evaluate_text 内做宽容识别（reflow_guard.parse_entries 不动·那是
    严格回流守卫用·职责不同），认三类信号：
    - 编号锚点：[NMDCR]-nnn 在剥前导（bullet/粗体/标题/引用/声明补正·）后居行首；
      轮号只取结构位置——（Rnnn 括号以 R 开头／·Rnnn 标题式／编号紧跟 Rnnn，
      排除描述内引用（「与 R167 同族」「同源：R167」）防假归属（R167 实证）；
      无结构轮号则归所在节（## Rnnn）。
    - 类目标题锚点（C2·无编号）：[NMDCR]＋（括注）/新增/修正/… 类目题归所在节。
    - 无新认知声明扩展（A 型）：显式记零成长/本轮无认知成长/无认知成长 等语义声明。
    已核验：宽容轮集 ⊇ 严格 parse_entries 轮集（真账 184⊆304·零丢失·不造假）。
  ② 归档指针：已归档轮（## Rnnn（已归档，见 X.md））认知在冷存层·台账只留指针。
    审计循指针验证目标文件实存（archive/ 下）→ 判 reflowed（内容不搬回台账·
    R49 字节守恒）。异质归档结构（轮转文件/独立文件）不逐一解析·以指针＋实存为准。

复用 reflow_guard.load_ledger_text（唯一台账路径源·不双源）。
fail-safe：台账不可读/解析异常诚实标 ok=False，不假称已审计。
纯函数 evaluate_text 可单测；判别案锚定「记下却未回流/未声明」＋口径修复回归。
"""
import json
import os
import re
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
_ENG = _SCRIPTS.parent

# 轮次标题：## Rnnn（行首·与 ledger_append.HEAD_R 同形）
ROUND_RE = re.compile(r"^##\s*R(\d+)\b")
# 无新认知声明（扩展·对齐 PIL no_new_cognition_reason＋中文语义声明变体·A 型）
NO_NEW_EXT = re.compile(
    r"无新认知|no[_\s]?new[_\s]?cognition|显式记零成长|本轮无认知成长|无认知成长",
    re.IGNORECASE)
# 归档指针：## Rnnn（已归档，见 X.md）——循指针读冷存层（口径修复②）
_ARCHIVE_POINTER_RE = re.compile(
    r"^##\s*R(\d+)[^\n]*已归档[，,]\s*见\s*(\S+?\.md)", re.MULTILINE)

# ---- 宽容识别（口径修复①·锚点变体）----
_PREFIX_STRIP = re.compile(r"^[\s>*#\-]+")
_CORRECTION_PREFIX = re.compile(r"^(?:声明补正·|声明更正·)")
_KIND_HEAD = re.compile(r"[NMDCR]-\d+(?![0-9])")   # 编号锚点（剥前导后居行首）
# 类目标题（C2·无编号）：[NMDCR]＋（括注）/新增/修正/更正/删除/回流/矛盾/判据
_C2_HEAD = re.compile(r"[NMDCR]\s*(?:（[^）]*）|新增|修正|更正|删除|回流|矛盾|判据)")
_ROUND_PAREN = re.compile(r"（\s*R(\d+)")            # （Rnnn·V0/V3 括号轮号
_ROUND_DOT = re.compile(r"·\s*R(\d+)")               # ·Rnnn·C1d 标题式
_ROUND_AFTER_KN = re.compile(r"[NMDCR]-\d+\s+R(\d+)")  # 编号紧跟 Rnnn·C1c 散文式


def _import_rg():
    """复用 reflow_guard（台账路径唯一源）。"""
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    import reflow_guard as RG
    return RG


def load_text(root=None):
    """读台账文本（经 reflow_guard.load_ledger_text·唯一配置源·fail-closed）。"""
    RG = _import_rg()
    root = str(root) if root else str(_ENG)
    text, _path = RG.load_ledger_text(root)
    return text


def _strip_prefix(s):
    """剥 bullet/粗体/标题/引用前导＋声明补正前缀（供锚点判别·行首位置要求）。"""
    s = _PREFIX_STRIP.sub("", s)
    return _CORRECTION_PREFIX.sub("", s)


def _extract_round(st):
    """锚点自身轮号——仅结构位置（防描述内引用「与 R167 同族」假归属）：
    (a)（R\\d+ 头段子句（首个：前）内以 R 开头的括号；(c) ·R\\d+（C1d）；
    (b) 编号紧跟 \\s+R\\d+（C1c）。均不中→None→归所在节。"""
    header = st.split("：")[0]
    m = _ROUND_PAREN.search(header)
    if m:
        return int(m.group(1))
    m = _ROUND_DOT.search(header)
    if m:
        return int(m.group(1))
    m = _ROUND_AFTER_KN.match(st)
    if m:
        return int(m.group(1))
    return None


def _lenient_cognition_rounds(text):
    """宽容识别：返回有认知锚点的轮号集合（编号变体＋C2 类目标题）。
    已核验 ⊇ reflow_guard.parse_entries 轮集（真账零丢失）。"""
    cog = set()
    cur = None
    for line in text.splitlines():
        rm = ROUND_RE.match(line)
        if rm:
            cur = int(rm.group(1))
            continue
        if cur is None:
            continue
        st = _strip_prefix(line)
        if _KIND_HEAD.match(st):
            r = _extract_round(st)
            cog.add(r if r is not None else cur)
        elif _C2_HEAD.match(st):
            cog.add(cur)
    return cog


def _classify(all_rounds, cog, declared):
    """三态分类：reflowed（有锚点）/declared（显式无新认知）/gap＋闭合率。"""
    reflowed = [r for r in all_rounds if r in cog]
    decl = [r for r in all_rounds if r not in cog and r in declared]
    gaps = [r for r in all_rounds if r not in cog and r not in declared]
    total = len(all_rounds)
    closed = len(reflowed) + len(decl)
    return reflowed, decl, gaps, (round(closed / total, 3) if total else 0.0)


def evaluate_text(text):
    """纯函数：台账文本 → 自反闭环审计（可单测·判别案锚定·不依赖文件系统）。

    三态：reflowed（有认知锚点·宽容识别）/ declared（显式无新认知）/ gap（皆无）。
    返回 rounds_total/reflowed/declared/gaps/closure_rate/gap_rounds
    ＋all_rounds/declared_rounds/rounds_with_cognition（供 evaluate 归档扩展·附加不破）。
    """
    cog = _lenient_cognition_rounds(text)

    # 逐行扫描：跟踪当前轮（## Rnnn 标题）＋收集「无新认知」声明轮。
    all_rounds = []
    seen = set()
    declared = set()
    cur = None
    for line in text.splitlines():
        m = ROUND_RE.match(line)
        if m:
            cur = int(m.group(1))
            if cur not in seen:
                seen.add(cur)
                all_rounds.append(cur)
            continue
        if cur is not None and NO_NEW_EXT.search(line):
            declared.add(cur)
    all_rounds.sort()

    reflowed, decl, gaps, closure = _classify(all_rounds, cog, declared)
    return {
        "rounds_total": len(all_rounds),
        "reflowed": len(reflowed),
        "declared": len(decl),
        "gaps": len(gaps),
        "closure_rate": closure,
        "gap_rounds": gaps,
        # 供 evaluate() 归档指针扩展（附加键·不破坏既有消费方）：
        "all_rounds": all_rounds,
        "declared_rounds": sorted(declared),
        "rounds_with_cognition": sorted(cog),
    }


def _resolve_archive(root, filename):
    """归档指针文件名 → 实存非空文件路径（依次试 archive/、archive/governance/、根）。"""
    root = str(root)
    for cand in (os.path.join(root, "archive", filename),
                 os.path.join(root, "archive", "governance", filename),
                 os.path.join(root, filename)):
        if os.path.isfile(cand) and os.path.getsize(cand) > 0:
            return cand
    return None


def evaluate(root=None, recent_window=10):
    """审计入口：读台账 → evaluate_text → 归档指针扩展 → 附近期缺口候选。fail-safe。"""
    try:
        text = load_text(root)
    except Exception as exc:
        return {"ok": False, "error": repr(exc)[:160]}
    try:
        rep = evaluate_text(text)
    except Exception as exc:
        return {"ok": False, "error": repr(exc)[:160]}

    # 口径修复②：归档指针扩展——循「已归档，见 X.md」指针验证目标实存→reflowed。
    root = str(root) if root else str(_ENG)
    cog = set(rep.get("rounds_with_cognition") or [])
    archived = []
    for m in _ARCHIVE_POINTER_RE.finditer(text):
        rn = int(m.group(1))
        if rn in cog:
            continue
        if _resolve_archive(root, m.group(2)):
            cog.add(rn)
            archived.append(rn)
    archived.sort()
    if archived:
        reflowed, decl, gaps, closure = _classify(
            rep["all_rounds"], cog, set(rep.get("declared_rounds") or []))
        rep["reflowed"] = len(reflowed)
        rep["declared"] = len(decl)
        rep["gaps"] = len(gaps)
        rep["closure_rate"] = closure
        rep["gap_rounds"] = gaps
        rep["rounds_with_cognition"] = sorted(cog)
    rep["archived_rounds"] = archived

    rep["ok"] = True
    gaps = rep.get("gap_rounds") or []
    rep["recent_gaps"] = gaps[-recent_window:] if gaps else []
    return rep


def format_view(rep):
    """人读视图。"""
    if not rep.get("ok"):
        return "自反闭环审计：不可用（%s）" % rep.get("error")
    lines = [
        "自反闭环审计（reflexivity_closure）",
        "  轮次总数：%d" % rep["rounds_total"],
        "  已回流（有认知锚点·宽容识别）：%d" % rep["reflowed"],
        "  已声明（无新认知）：%d" % rep["declared"],
        "  自反缺口（待补认知或声明）：%d" % rep["gaps"],
        "  闭合率：%.1f%%" % (rep["closure_rate"] * 100),
    ]
    if rep.get("archived_rounds"):
        lines.append("  归档指针解析（冷存层·目标实存核验）：%d 轮 %s…"
                     % (len(rep["archived_rounds"]), rep["archived_rounds"][:8]))
    if rep.get("recent_gaps"):
        lines.append("  近期缺口轮（候选·须补认知或声明无新认知）：%s"
                     % rep["recent_gaps"])
    return "\n".join(lines)


def selftest():
    """判别案：锚定「记下却未回流/未声明」回归＋R474 口径修复回归（无判别力＝未修）。"""
    results = []

    def check(cond, msg):
        results.append((bool(cond), msg))

    # 案1：有认知锚点的轮 → reflowed（正例·不误报·V0 严格格式）
    t1 = "## R100 测试轮\n\n**C-1（R100 测试）**\n- 内容\n"
    r1 = evaluate_text(t1)
    check(r1["reflowed"] == 1 and r1["gaps"] == 0,
          "有认知锚点轮判 reflowed·不误报")

    # 案2：无认知但有「无新认知」声明 → declared（豁免路径有效）
    t2 = "## R101 测试轮\n\n- 本轮纯执行\n- 无新认知：无一般化产出\n"
    r2 = evaluate_text(t2)
    check(r2["declared"] == 1 and r2["gaps"] == 0,
          "显式无新认知声明判 declared·豁免路径有效")

    # 案3（判别力核心）：无认知无声明 → gap（抓「做了工作却静默漏掉认知」）
    t3 = "## R102 测试轮\n\n- 做了些工作\n- 改了脚本\n"
    r3 = evaluate_text(t3)
    check(r3["gaps"] == 1 and r3["closure_rate"] == 0.0,
          "无认知无声明判 gap·判别力核心（静默漏掉必被抓）")

    # 案4：混合三轮 → 分类＋闭合率正确
    r4 = evaluate_text(t1 + "\n" + t2 + "\n" + t3)
    check(r4["rounds_total"] == 3 and r4["reflowed"] == 1
          and r4["declared"] == 1 and r4["gaps"] == 1,
          "混合三轮 reflowed/declared/gap 分类正确")
    check(abs(r4["closure_rate"] - 2.0 / 3.0) < 0.01,
          "闭合率＝已闭合/总数（2/3）")

    # 案5：无轮次文本 → 不崩·闭合率 0（边界·fail-safe）
    r5 = evaluate_text("没有轮次标题的文本\n")
    check(r5["rounds_total"] == 0 and r5["closure_rate"] == 0.0,
          "无轮次文本不崩·闭合率 0")

    # 案6：声明含英文 no_new_cognition（对齐 PIL 字段名）→ declared
    t6 = "## R103 测试轮\n\n- no_new_cognition: pure execution\n"
    r6 = evaluate_text(t6)
    check(r6["declared"] == 1, "英文 no_new_cognition 声明亦判 declared")

    # ---- R474 口径修复回归判别案（锚点变体·防假归属·防漏认）----

    # 案7（C1b 散文编号·无括号无轮号）：节归属→reflowed
    t7 = "## R200 测试轮\n\n- N-69 权威源错层——锚点以散文写出\n- 修正落点略\n"
    r7 = evaluate_text(t7)
    check(r7["reflowed"] == 1 and r7["gaps"] == 0,
          "C1b 散文编号锚点（无括号）节归属→reflowed")

    # 案8（C1c 编号紧跟轮号）：显式轮号优先于节（M-289 R201→R201 非节 R200）
    t8 = "## R200 测试轮\n\nM-289 R201 贯通收束加速环……\n"
    r8 = evaluate_text(t8)
    check(201 in r8["rounds_with_cognition"]
          and 200 not in r8["rounds_with_cognition"],
          "C1c 编号紧跟轮号（M-289 R201）显式归属 R201·非所在节 R200")

    # 案9（C1d 标题式 ## M-288 · R453）：·后轮号归属（ROUND_RE 不匹配 ## M）
    t9 = "## R452 测试轮\n\n## M-288 · R453 横纵轴贯通度量\n- 内容\n"
    r9 = evaluate_text(t9)
    check(453 in r9["rounds_with_cognition"],
          "C1d 标题式（## M-288 · R453）归属 R453·不误作轮次标题")

    # 案10（C2 类目标题·无编号）：节归属→reflowed
    t10 = "## R202 测试轮\n\n### N 新增\n\n- 某条新认知内容\n"
    r10 = evaluate_text(t10)
    check(r10["reflowed"] == 1 and r10["gaps"] == 0,
          "C2 类目标题（N 新增·无编号）节归属→reflowed")

    # 案11（描述内引用负例·防 R167 式假归属）：「与 R167 同族」不归属 167
    t11 = ("## R169 测试轮\n\n"
           "- **M-81 轮转执行器收口**（与 R167 样本预算同族）：内容\n\n"
           "## R167 测试轮\n\n- R167 正文无任何锚点\n")
    r11 = evaluate_text(t11)
    check(169 in r11["rounds_with_cognition"]
          and 167 not in r11["rounds_with_cognition"],
          "描述内引用（与 R167 同族）不假归属·M-81 归所在节 R169")
    check(167 in r11["gap_rounds"],
          "R167（无锚点·仅描述引用）判 gap·防假归属判别力")

    # 案12（A 型扩展声明·显式记零成长）：declared
    t12 = "## R140 测试轮\n\n- 本轮显式记零成长·未产生新认知\n"
    r12 = evaluate_text(t12)
    check(r12["declared"] == 1 and r12["gaps"] == 0,
          "扩展声明（显式记零成长）判 declared·A 型口径有效")

    # 案13（跨节显式轮号·R186 式）：节内锚点（R183）优先归 R183 非节 R186
    t13 = "## R186 测试轮\n\n- **N-171 跨节条目**（R183）：内容\n"
    r13 = evaluate_text(t13)
    check(183 in r13["rounds_with_cognition"]
          and 186 not in r13["rounds_with_cognition"],
          "跨节显式轮号（R183）优先·归 R183 非所在节 R186")

    # 案14（归档指针正则·多行·^ 须行首匹配防位置0假阳）：提取轮号＋目标文件名
    _nl = chr(10)
    m = _ARCHIVE_POINTER_RE.search(
        "## R10 前一行" + _nl + _nl
        + "## R11（已归档，见 2026-11-25-日志轮转.md）" + _nl + "尾行" + _nl)
    check(m is not None and m.group(1) == "11"
          and m.group(2) == "2026-11-25-日志轮转.md",
          "归档指针正则（多行·^ 行首）正确提取轮号＋目标文件名")

    n_pass = sum(1 for c, _ in results if c)
    for c, msg in results:
        print(("PASS" if c else "FAIL"), msg)
    print("reflexivity_closure selftest: %d/%d %s"
          % (n_pass, len(results), "ALL PASS" if n_pass == len(results) else "FAIL"))
    return n_pass == len(results)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="自反闭环审计（轮次工作认知回流强制）")
    ap.add_argument("--root", default=None, help="状态根（缺省引擎目录）")
    ap.add_argument("--json", action="store_true", help="机读输出")
    ap.add_argument("--selftest", action="store_true", help="判别案")
    ap.add_argument("--window", type=int, default=10, help="近期缺口窗口")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    rep = evaluate(a.root, recent_window=a.window)
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print(format_view(rep))


if __name__ == "__main__":
    main()