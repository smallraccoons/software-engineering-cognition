#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""absorption_engagement · 内化评价元机制（真吸收/engagement 统一评价）.

缺陷（本轮实测，非推断）
------------------------
「认知是否真被消费吸收」的评价断成三截、口径互不对齐，没有一个统一的
「这条认知真被消费吸收了吗」读数——评价使用这把尺子是断的：

  - absorption_depth 量「实践复用」(stage1/2/3)，但量不到「机制级消费」，
    且把 stage 当唯一内化信号——落地成机制却没被 PR 复用的认知被误判「没内化」；
  - landing_link 量「判据化落地」，但量的是 harvest-queue 机制位(H-xxxx)，
    根本没覆盖 growth-ledger 台账认知(N/M/D/C/R)——mined 认知没有判据化度量；
  - reflow_guard 量「回流」(reflowed/weak/missing)，但 reflow_to 是自由文本，
    「填了」≠「真消费」：weak（有文本、零可核引用）就是形式回流＝engagement=0。

第一性
------
真吸收 = 落地消费(回流到真实产生层) ∧ 评价使用(可判别真消费 vs 形式回流) ∧ 实践考好(复用 ∨ 实践验证).
R470 接环：GV 验证环经 absorption_depth 的 gv_practice 标记接入——实践验证是「实践考好」
的强证据（强于复用计数）；reflowed ∧ gv_practice 即真吸收，即使复用为 0。断环实证：
reflowed 集∩reused 集＝0，旧口径真吸收率恒 0；接环后诚实反映验证环。
本模块**不新造真值源**：复用 reflow_guard 的回流分类 + absorption_depth 的复用计数，
把两个口径对齐到 growth-ledger 台账认知(N/M/D/C/R)，产出统一的「真吸收位置」矩阵：

    reflowed ∧ (stage>=2 ∨ gv_practice) = absorbed  真吸收·落地且(复用或实践验证)
    reflowed ∧ stage1    = landed_not_reused 落地未复用（落了地、缺实践验证）
    weak    ∧ 任何        = formal_landing    形式落地·engagement=0（假闭环·判红）
    missing ∧ stage>=2   = reused_not_landed 复用未落地（实践中用了、没沉淀产生层）
    missing ∧ stage1     = dormant            休眠·未落地未复用（存量主体）

判红（engagement=0·假闭环）：formal_landing（有回流文本却零可核引用）。
存量待落地：dormant ∧ stuck。

只读派生视图：不写任何台账/视图/门禁文件，不改任何既有文件。
口径边界：landing_link 的 H-xxxx 机制位是另一层（harvest-queue 域），不在本模块射程；
本模块只对 growth-ledger 台账认知(N/M/D/C/R)负责。复用缺口（回流侧有、复用表无）
诚实计入 unaligned_reuse 并按 stage1 计，不假装已复用。
"""

from __future__ import annotations

import sys
import json
import argparse
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import reflow_guard as rg          # noqa: E402
import absorption_depth as ad      # noqa: E402

# 真吸收位置（顺序即呈现优先级）
POSITIONS = ("absorbed", "landed_not_reused", "formal_landing",
             "reused_not_landed", "dormant")

POSITION_LABEL = {
    "absorbed": "真吸收·落地且(复用或实践验证)",
    "landed_not_reused": "落地未复用",
    "formal_landing": "形式落地·engagement=0",
    "reused_not_landed": "复用未落地",
    "dormant": "休眠·未落地未复用",
}


def position(reflow_status, stage, gv_practice=False):
    """纯函数：回流态 × 复用阶段 × 实践验证 → 真吸收位置。判红=formal_landing。

    R470 接环：gv_practice（实践验证）并入「真消费」信号——reflowed ∧ (stage>=2 ∨
    gv_practice) = absorbed。weak 仍无论验证/复用多少都判红：形式回流（零可核引用）
    是落地缺陷，GV 验证的是认知内容而非回流落点质量，不能洗白形式落地。
    """
    if reflow_status == "reflowed":
        if stage >= 2 or gv_practice:
            return "absorbed"
        return "landed_not_reused"
    if reflow_status == "weak":
        return "formal_landing"
    # missing
    if stage >= 2:
        return "reused_not_landed"
    return "dormant"


def _index_reflow(root):
    """{anchor: 完整回流结果}，来自 reflow_guard.scan（含 status/round/kind 供边界分诊）。"""
    results, _path = rg.scan(root)
    return {r["anchor"]: r for r in results}, results


def _index_absorption(root):
    """{ref: (stage, stuck, count, gv_practice)}，来自 absorption_depth.scan。
    R470：携带 gv_practice（实践验证标记）供 position() 接环。"""
    rep = ad.scan(root)
    return {row["ref"]: (row.get("stage", 1), bool(row.get("stuck")),
                         row.get("count", 0), bool(row.get("gv_practice")))
            for row in rep.get("rows", [])}


def _evaluate_from_indices(reflow_idx, absorb_idx):
    """纯函数：回流索引 × 复用索引 → 真吸收报告。可注入合成数据测试（不读盘）。"""
    anchors = list(reflow_idx.keys())
    positions = {p: 0 for p in POSITIONS}
    rows = []
    unaligned_reuse = 0
    absorbed_practice = []        # R470：absorbed ∧ 实践验证
    gv_verified_not_landed = []   # R470：实践验证但未落地→可操作·需落地
    for a in anchors:
        rstatus = reflow_idx[a].get("status", "missing")
        if a in absorb_idx:
            stage, stuck, count, gv_practice = absorb_idx[a]
        else:
            stage, stuck, count, gv_practice = 1, False, 0, False   # 复用表无此认知：诚实按 stage1，不假装复用
            unaligned_reuse += 1
        pos = position(rstatus, stage, gv_practice)
        positions[pos] += 1
        rows.append({"anchor": a, "reflow": rstatus, "stage": stage,
                     "stuck": stuck, "count": count, "gv_practice": gv_practice,
                     "position": pos})
        if pos == "absorbed" and gv_practice:
            absorbed_practice.append(a)
        if rstatus == "missing" and gv_practice:
            gv_verified_not_landed.append(a)

    total = len(anchors)
    absorbed = [r["anchor"] for r in rows if r["position"] == "absorbed"]
    formal = [r["anchor"] for r in rows if r["position"] == "formal_landing"]
    dormant_stuck = [r["anchor"] for r in rows
                     if r["position"] == "dormant" and r["stuck"]]
    rate = (100.0 * positions["absorbed"] / total) if total else 0.0
    # R475 参照吸收第二轴：真实消费达比较级（stage≥2）但未落地（missing 回流）。与
    # true_absorption_rate 互斥（⊂reflowed vs ⊂missing）不混淆；让记录类消费可见（豁免讨论缺口）。
    # 处置形态（M-226）：复用权威位置矩阵已算 rows 派生，不新写扫描/计数逻辑。
    reference = [r["anchor"] for r in rows if r["position"] == "reused_not_landed"]
    ref_rate = (100.0 * len(reference) / total) if total else 0.0

    return {
        "total": total,
        "positions": positions,
        "position_label": POSITION_LABEL,
        "true_absorption_rate": round(rate, 1),
        "reference_absorption_rate": round(ref_rate, 1),
        "reference_absorption": reference,
        "absorbed": absorbed,
        "absorbed_practice_verified": absorbed_practice,    # R470
        "gv_verified_not_landed": gv_verified_not_landed,    # R470·可操作
        "red_formal_landing": formal,          # engagement=0·假闭环·判红
        "red_dormant_stuck": dormant_stuck,    # 存量待落地
        "unaligned_reuse": unaligned_reuse,    # 回流有、复用表无（按 stage1 计）
        "rows": rows,
    }


def evaluate(root):
    """统一真吸收评价：对齐回流×复用 → 位置矩阵 + 判红 + 真吸收率 + 回流边界分诊。"""
    reflow_idx, reflow_results = _index_reflow(root)
    absorb_idx = _index_absorption(root)
    rep = _evaluate_from_indices(reflow_idx, absorb_idx)
    # 回流总览＋边界分诊（legacy/record-exempt/true-debt）作为上下文，供存量处置(m3)用
    try:
        rep["reflow_context"] = rg.summarize(reflow_results)
    except Exception:  # noqa: BLE001
        rep["reflow_context"] = None
    return rep


def format_view(rep):
    p = rep["positions"]
    print("内化评价·真吸收位置矩阵（growth-ledger 台账认知 N/M/D/C/R）")
    print("=" * 66)
    print("总认知 %d 条 · 真吸收率 %.1f%%（落地且复用或实践验证）"
          % (rep["total"], rep["true_absorption_rate"]))
    print("参照吸收率 %.1f%%（真实消费达比较级·未落地·R475 第二轴·与落地吸收互斥）"
          % rep.get("reference_absorption_rate", 0.0))
    print("-" * 66)
    for pos in POSITIONS:
        print("  %-18s %-24s %4d" % (pos, POSITION_LABEL[pos], p[pos]))
    print("-" * 66)
    print("判红·形式落地(engagement=0·假闭环)：%d 条" % len(rep["red_formal_landing"]))
    for a in rep["red_formal_landing"][:10]:
        print("    %s" % a)
    if len(rep["red_formal_landing"]) > 10:
        print("    …另 %d 条" % (len(rep["red_formal_landing"]) - 10))
    print("存量·休眠卡住(待落地)：%d 条" % len(rep["red_dormant_stuck"]))
    for a in rep["red_dormant_stuck"][:10]:
        print("    %s" % a)
    if len(rep["red_dormant_stuck"]) > 10:
        print("    …另 %d 条" % (len(rep["red_dormant_stuck"]) - 10))
    if rep["absorbed"]:
        print("真吸收·落地且(复用或实践验证)：%s" % ", ".join(rep["absorbed"][:12]))
    apv = rep.get("absorbed_practice_verified") or []
    if apv:
        print("  其中实践验证驱动（R470 接环）：%s" % ", ".join(apv[:12]))
    gvn = rep.get("gv_verified_not_landed") or []
    if gvn:
        print("实践验证·未落地（可操作·需落地）：%d 条：%s" % (len(gvn), ", ".join(gvn[:12])))
    rc = rep.get("reflow_context")
    if rc:
        print("-" * 66)
        print("回流边界分诊：legacy %d · record-exempt %d · true-debt %d"
              % (rc.get("missing_legacy", 0), rc.get("missing_record_exempt", 0),
                 rc.get("missing_true_debt", 0)))
    if rep["unaligned_reuse"]:
        print("复用表未对齐（按 stage1 计）：%d 条" % rep["unaligned_reuse"])
    print("=" * 66)


def selftest():
    """判别案：位置矩阵边界 + 合成报告不变量。全 PASS 返 True。"""
    fails = 0

    # 1) position() 纯函数判别案
    cases = [
        ("reflowed", 3, False, "absorbed"),
        ("reflowed", 2, False, "absorbed"),
        ("reflowed", 1, False, "landed_not_reused"),
        ("reflowed", 1, True, "absorbed"),    # R470：实践验证·未复用 → 真吸收
        ("reflowed", 2, True, "absorbed"),
        ("weak", 3, True, "formal_landing"),   # 形式回流：验证/复用再多仍判红
        ("weak", 1, False, "formal_landing"),
        ("missing", 2, False, "reused_not_landed"),
        ("missing", 1, True, "dormant"),       # R470：验证未落地 → 仍 dormant（矩阵二维）
        ("missing", 1, False, "dormant"),
    ]
    for rstatus, stage, gvp, want in cases:
        got = position(rstatus, stage, gvp)
        ok = (got == want)
        fails += 0 if ok else 1
        print("  [%s] position(%s,stage%d,gv=%s)=%s want=%s"
              % ("PASS" if ok else "FAIL", rstatus, stage, gvp, got, want))

    # 2) _evaluate_from_indices 合成案：覆盖五位置 + 未对齐 + 不变量
    reflow_idx = {
        "A-1": {"status": "reflowed", "round": 400, "kind": "M"},
        "B-1": {"status": "weak", "round": 400, "kind": "M"},
        "C-1": {"status": "missing", "round": 300, "kind": "C"},
        "D-1": {"status": "reflowed", "round": 400, "kind": "N"},
        "E-1": {"status": "missing", "round": 400, "kind": "M"},
        "F-1": {"status": "missing", "round": 300, "kind": "R"},
        "G-1": {"status": "reflowed", "round": 400, "kind": "N"},   # R470：reflowed∧gv∧stage1
        "H-1": {"status": "missing", "round": 400, "kind": "C"},    # R470：missing∧gv
    }
    absorb_idx = {
        "A-1": (3, False, 3, False),
        "B-1": (2, False, 2, False),
        "C-1": (1, True, 0, False),
        "D-1": (1, False, 0, False),
        "E-1": (2, False, 2, False),
        "G-1": (1, False, 0, True),    # 实践验证·未复用·已落地 → absorbed
        "H-1": (1, False, 0, True),    # 实践验证·未落地 → dormant + gv_verified_not_landed
        # F-1 故意不在复用表 → 测 unaligned
    }
    rep = _evaluate_from_indices(reflow_idx, absorb_idx)
    checks = [
        (rep["total"] == 8, "total==8"),
        (rep["positions"]["absorbed"] == 2, "absorbed==2 (A复用,G实践验证)"),
        (rep["positions"]["formal_landing"] == 1, "formal_landing==1 (B)"),
        (rep["positions"]["dormant"] == 3, "dormant==3 (C,F,H)"),
        (rep["positions"]["landed_not_reused"] == 1, "landed_not_reused==1 (D)"),
        (rep["positions"]["reused_not_landed"] == 1, "reused_not_landed==1 (E)"),
        (rep["red_formal_landing"] == ["B-1"], "red_formal==[B-1]"),
        (rep["red_dormant_stuck"] == ["C-1"], "red_dormant_stuck==[C-1] (F/H 不 stuck)"),
        (rep["unaligned_reuse"] == 1, "unaligned==1 (F)"),
        (sum(rep["positions"].values()) == rep["total"], "位置之和==总数"),
        (rep["true_absorption_rate"] == round(100.0 * 2 / 8, 1), "真吸收率==2/8"),
        (rep["absorbed_practice_verified"] == ["G-1"], "absorbed_practice_verified==[G-1]"),
        (rep["gv_verified_not_landed"] == ["H-1"], "gv_verified_not_landed==[H-1]"),
        (rep["reference_absorption"] == ["E-1"], "reference_absorption==[E-1]（missing∧stage2）"),
        (rep["reference_absorption_rate"] == round(100.0 * 1 / 8, 1), "参照吸收率==1/8"),
        (not (set(rep["absorbed"]) & set(rep["reference_absorption"])), "两轴互斥（不混淆）"),
    ]
    for ok, name in checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    print("selftest: %d fail(s)" % fails)
    return fails == 0


def main():
    ap = argparse.ArgumentParser(
        description="内化评价元机制·真吸收/engagement 统一评价（只读派生视图）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON（含 rows）")
    ap.add_argument("--selftest", action="store_true", help="跑判别案")
    args = ap.parse_args()

    if args.selftest:
        ok = selftest()
        sys.exit(0 if ok else 1)

    rep = evaluate(args.root)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        format_view(rep)


if __name__ == "__main__":
    main()
