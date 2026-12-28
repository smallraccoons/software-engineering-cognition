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
产出统一的「真吸收位置」矩阵。
口径注记（与实测实现对齐）：分母＝reflow_guard 严式 ANCHOR_RE 锚点子集（实测 739 条），
**非**台账全集 1276（差 537）——ANCHOR_RE 未覆盖的列表形态/无轮次形态条目不入分母；
reference_absorption_rate 的分母同为该 739。本模块不声称已把两口径「对齐」到台账全集。

    reflowed ∧ (stage>=2 ∨ gv_practice) = absorbed  真吸收·落地且(复用或实践验证)
    reflowed ∧ stage1    = landed_not_reused 落地未达比较级复用（stage1 含至多 1 次复用；落了地、缺实践验证）
    weak    ∧ 任何        = formal_landing    形式落地·engagement=0（假闭环·判红）
    missing ∧ stage>=2   = reused_not_landed 复用未落地（实践中用了、没沉淀产生层）
    missing ∧ stage1     = dormant            休眠·未落地未复用（存量主体）

判红（engagement=0·假闭环）：formal_landing（有回流文本却零可核引用）。
存量待落地：dormant ∧ stuck（休眠卡住：dormant∧年龄卡住；年龄卡住不论回流态·含已回流）。

只读派生视图：不写任何台账/视图/门禁文件，不改任何既有文件。
口径边界：landing_link 的 H-xxxx 机制位是另一层（harvest-queue 域），不在本模块射程；
本模块只对 growth-ledger 台账认知(N/M/D/C/R)负责。复用缺口（回流侧有、复用表无）
诚实计入 unaligned_reuse 并按 stage1 计，不假装已复用。

术语域前缀：本模块凡「吸收/落地」＝台账认知吸收（stage/位置矩阵域），与
absorption_audit 的「世界知识吸收 L0-L5」（机理定级域）相别；「承重」指
absorption_audit 的 bearing 旗标，非拓扑承重。
"""

from __future__ import annotations

import sys
import json
import argparse
import datetime
import re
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
    "landed_not_reused": "落地未达比较级复用（含至多1次）",
    "formal_landing": "形式落地·engagement=0",
    "reused_not_landed": "复用未落地",
    "dormant": "休眠·未落地未复用",
}

# 复用主动挖掘分档（R482·按距吸收远近分档·M-227 引用≠吸收·承重性分级·不 lump）
REUSE_TIERS = ("one_step", "landed_need_two", "generalize", "dormant_ocean")
TIER_LABEL = {
    "one_step": "一步即吸收（reflowed∧reuse=1·再真消费一次→stage2→absorbed·最可挖）",
    "landed_need_two": "落地需二（reflowed∧reuse=0·需 2 个不同真决策→absorbed）",
    "generalize": "推广段（reuse≥2·未回流·复用梯真·须回流方计 absorbed）",
    "dormant_ocean": "休眠海洋（reuse=0∧未回流·诚实报数·不假装即可复用）",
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
        # stage1（含 count=1·已复用一次）→ 落地未达比较级复用（stage≥2），并非「从未复用」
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
    # 休眠卡住（dormant∧年龄卡住；年龄卡住不论回流态·含已回流——与 depth 侧全集 stuck 口径区分）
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
        "red_dormant_stuck": dormant_stuck,    # 存量待落地·休眠卡住（dormant∧年龄卡住）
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
    print("存量·休眠卡住(dormant∧年龄卡住·待落地)：%d 条" % len(rep["red_dormant_stuck"]))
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


# ── R482 复用漏斗与主动挖掘（回流→复用 半环瓶颈量测·只读派生）──────────────
# 前半环（实践→抽象→回流）机器已熟，后半环（回流→复用→真改变下一次决策）是瓶颈。
# 位置矩阵答「每条认知在哪」；漏斗答「复用梯哪一级转化最低」（瓶颈量测·仓内此前
# 无此度量）；挖掘答「下一条最该消费谁·怎么消费」（主动挖掘·非被动登记）。两者皆
# 位置矩阵 rows 的纯函数（M-226 处置形态：复用权威位置矩阵·不重 implement 位置判定·
# 不触盘·不写任何台账/视图/门禁文件）。

def reuse_funnel(rep):
    """纯函数：真吸收位置矩阵 rows → 复用梯漏斗＋转化率＋瓶颈判定（不触盘）。

    漏斗四级（复用梯·逐级子集·按复用计数）：
      born        台账认知全集（reflow 索引锚点·分母）
      touched     reuse≥1（曾被真消费至少一次·案例）
      compared    reuse≥2（stage2·两个不同真决策·比较）
      generalized reuse≥3（stage3·验证推广）
    合轴（吸收条件 reflowed·与复用梯相交不嵌套·单列不混算）：
      reflowed          reflow_status=reflowed（落地产生层）
      reflowed_touched  reflowed∧reuse≥1（雕像中已被复用者）
      absorbed          reflowed∧(stage≥2 ∨ gv_practice)（真吸收·合拢）
    转化率（瓶颈量测·诚实报数不假装）：
      first_touch       touched/born            —— 全集里曾真消费过的比例
      statue_conversion (reflowed∧touched)/reflowed —— 雕像里被复用比例
      comparison        compared/touched        —— 消费过一次者达比较级比例
      generalization    generalized/compared    —— 比较级者达推广比例
    瓶颈判定＝转化率最低的级即复用半环当前瓶颈（最低级·不假装全知）。
    """
    rows = rep.get("rows") or []

    def _c(r):
        return int(r.get("count", 0) or 0)

    born = len(rows)
    touched = [r for r in rows if _c(r) >= 1]
    compared = [r for r in rows if _c(r) >= 2]
    generalized = [r for r in rows if _c(r) >= 3]
    reflowed = [r for r in rows if r.get("reflow") == "reflowed"]
    reflowed_touched = [r for r in reflowed if _c(r) >= 1]
    absorbed = [r for r in rows if r.get("position") == "absorbed"]

    def _rate(a, b):
        return round(100.0 * a / b, 1) if b else 0.0

    conv = {
        "first_touch": _rate(len(touched), born),
        "statue_conversion": _rate(len(reflowed_touched), len(reflowed)),
        "comparison": _rate(len(compared), len(touched)),
        "generalization": _rate(len(generalized), len(compared)),
    }
    bottleneck = min(conv, key=lambda k: conv[k]) if born else None
    return {
        "born": born,
        "touched": len(touched),
        "compared": len(compared),
        "generalized": len(generalized),
        "reflowed": len(reflowed),
        "reflowed_touched": len(reflowed_touched),
        "absorbed": len(absorbed),
        "conversions": conv,
        "bottleneck": bottleneck,
    }


def mine_candidates(rep, limit=12):
    """纯函数：位置矩阵 rows → 主动挖掘复用候选清单（不触盘·非被动登记）。

    按距吸收远近分档（M-227 引用≠吸收·承重性分级·不 lump）：
      one_step        reflowed∧count==1 → 再真消费一次→absorbed（最接近·优先挖）
      landed_need_two reflowed∧count==0 → 需 2 个不同真决策→absorbed
      generalize      未回流∧count≥2    → 推 stage3（复用梯真·须回流方计 absorbed）
      dormant_ocean   其余（reuse=0∧未回流·诚实报数·不假装即可复用）
    absorbed（已真吸收）与 formal_landing（weak·缺回流·属杠杆A回流修复非复用挖掘）
    不入挖掘对象。档内按 count 降序·anchor 升序（稳定确定·本模块 rows 无年龄·不假装知龄）。
    返回 {candidates:[{anchor,position,count,tier,why,how_to_consume}], bucket_counts, limit}。
    """
    rows = rep.get("rows") or []

    def _c(r):
        return int(r.get("count", 0) or 0)

    buckets = {t: [] for t in REUSE_TIERS}
    for r in rows:
        if r.get("position") in ("absorbed", "formal_landing"):
            continue  # 已真吸收／形式落地（缺回流·杠杆A）·非复用挖掘对象
        c, reflowed = _c(r), r.get("reflow") == "reflowed"
        if reflowed and c == 1:
            buckets["one_step"].append(r)
        elif reflowed and c == 0:
            buckets["landed_need_two"].append(r)
        elif (not reflowed) and c >= 2:
            buckets["generalize"].append(r)
        else:
            buckets["dormant_ocean"].append(r)

    def _sort_key(r):
        return (-_c(r), r.get("anchor", ""))

    cands = []
    for tier in ("one_step", "landed_need_two", "generalize"):
        for r in sorted(buckets[tier], key=_sort_key):
            anchor = r.get("anchor")
            cands.append({
                "anchor": anchor,
                "position": r.get("position"),
                "count": _c(r),
                "tier": tier,
                "why": TIER_LABEL[tier],
                "how_to_consume": (
                    "读台账条目→在本轮一个真实决策中应用它→真用后记录："
                    "reuse_engagement.py --record --cognition %s "
                    "--decision \"在哪个决策应用了它\" --evidence \"可核证据\""
                    "（genuine-only·同决策去重·不刷数）" % anchor),
            })
            if len(cands) >= limit:
                break
        if len(cands) >= limit:
            break
    return {
        "candidates": cands,
        "bucket_counts": {t: len(v) for t, v in buckets.items()},
        "limit": limit,
    }


def format_funnel(f):
    print("复用漏斗·复用梯转化（回流→复用 半环瓶颈量测·R482）")
    print("=" * 66)
    print("复用梯：born(全集) %d → touched(reuse≥1) %d → compared(reuse≥2) %d "
          "→ generalized(reuse≥3) %d"
          % (f["born"], f["touched"], f["compared"], f["generalized"]))
    print("合轴：reflowed(落地) %d · 其中已复用 %d · 真吸收 absorbed %d"
          % (f["reflowed"], f["reflowed_touched"], f["absorbed"]))
    print("-" * 66)
    for k, label in (("first_touch", "首触率 touched/born"),
                     ("statue_conversion", "雕像转化率 (reflowed∧touched)/reflowed"),
                     ("comparison", "比较率 compared/touched"),
                     ("generalization", "推广率 generalized/compared")):
        mark = "  ←瓶颈" if f["bottleneck"] == k else ""
        print("  %-34s %5.1f%%%s" % (label, f["conversions"][k], mark))
    print("=" * 66)


def format_mining(m):
    print("复用主动挖掘·最可吸收候选（读→真应用于本轮决策→--record·R482）")
    print("=" * 66)
    bc = m["bucket_counts"]
    print("分档：一步即吸收=%d · 落地需二=%d · 推广段=%d · 休眠海洋=%d"
          % (bc["one_step"], bc["landed_need_two"], bc["generalize"], bc["dormant_ocean"]))
    print("-" * 66)
    if not m["candidates"]:
        print("  （无可立即挖掘候选·休眠海洋 %d 条诚实报数·不假装可复用）"
              % bc["dormant_ocean"])
    for c in m["candidates"]:
        print("  [%s] %s（reuse=%d·%s）" % (c["tier"], c["anchor"], c["count"], c["position"]))
        print("      %s" % c["why"])
        print("      消费：%s" % c["how_to_consume"])
    print("=" * 66)


# ── R483 真消费台账读数（reuse-engagement.jsonl·只读派生·SOP-127 第5步追踪）──────
# 位置矩阵/漏斗答「每条认知在哪、复用梯哪级转化低」；本视图答「真消费本身的发生
# 形态」——按轮/认知/观察者分解 reuse-engagement.jsonl 实录，让「消费是否常态化」
# 可见（突发 vs 每轮）。不新造真值源：只读 append-only 消费实录本身（与 absorption_depth
# 的 channel② 同源），不重 implement 消费判定、不触盘写任何台账/视图/门禁文件。

def consumption_report(records):
    """纯函数：真消费实录列表 → 消费发生形态读数（不触盘·可注入合成数据测试）。

    读数（诚实报数·不假装常态化）：
      records        消费实录总数（append-only·每条＝一次真实消费决策）
      unique         被真消费的唯一认知数（首触的台账侧ground truth）
      by_round       按轮分解（消费发生形态：突发收口 vs 每轮常态·瓶颈诊断用）
      top_cognitions 消费次数降序的认知 top12（谁被反复消费·承重性旁证）
      by_observer    按观察者分解（谁在消费·责任面可见）
      latest_at      最近一次消费时间戳（无实录则 None·不假造）
    """
    records = records or []
    by_round = {}
    by_cognition = {}
    by_observer = {}
    latest_at = None
    for r in records:
        rnd = str(r.get("round") or "?")
        by_round[rnd] = by_round.get(rnd, 0) + 1
        cog = r.get("cognition")
        if cog:
            by_cognition[cog] = by_cognition.get(cog, 0) + 1
        obs = r.get("observer")
        if obs:
            by_observer[obs] = by_observer.get(obs, 0) + 1
        at = r.get("at")
        if at and (latest_at is None or str(at) > str(latest_at)):
            latest_at = at
    top = sorted(by_cognition.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    return {
        "records": len(records),
        "unique": len(by_cognition),
        "by_round": dict(sorted(by_round.items())),
        "top_cognitions": top,
        "by_observer": dict(sorted(by_observer.items(), key=lambda kv: (-kv[1], kv[0]))),
        "latest_at": latest_at,
    }


def load_consumption_records(root):
    """从 root 读 archive/governance/reuse-engagement.jsonl 真消费实录（只读·fail-closed）。

    文件缺失/不可读/空行/坏行诚实降级为空列表（不假造消费·不阻断派生）。
    """
    p = Path(root) / "archive" / "governance" / "reuse-engagement.jsonl"
    recs = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                recs.append(json.loads(line))
            except ValueError:
                continue  # 坏行诚实跳过·不假造
    except OSError:
        return []
    return recs


def format_consumption(rep):
    print("真消费台账读数·reuse-engagement.jsonl（SOP-127 第5步追踪·只读派生·R483）")
    print("=" * 66)
    print("消费实录 %d 条 · 唯一认知 %d 条（首触 ground truth）"
          % (rep["records"], rep["unique"]))
    if rep["latest_at"]:
        print("最近消费：%s" % rep["latest_at"])
    print("-" * 66)
    if not rep["records"]:
        print("  （无消费实录·首触尚未发生·--record 通道待真相关消费）")
    else:
        print("按轮分布（消费发生形态·突发收口 vs 每轮常态）：")
        for rnd, n in rep["by_round"].items():
            print("    %-8s %d 条" % (rnd, n))
        print("-" * 66)
        print("消费次数 top（承重性旁证·谁被反复消费）：")
        for cog, n in rep["top_cognitions"]:
            print("    %-10s %d 次" % (cog, n))
        print("-" * 66)
        print("按观察者（谁在消费·责任面）：")
        for obs, n in rep["by_observer"].items():
            print("    %-40s %d 条" % (obs, n))
    print("=" * 66)


# ---------------------------------------------------------------------------
# R484 surfacing→消费转化追踪（B 机制补强 · 用户裁定 2026-12-27）
# ---------------------------------------------------------------------------
# 补轮转指针缺失的 surfacing 记忆：每 surface 一条 CONSUME 候选记一笔（append-only·同轮去重·
# fail-safe 唯一写入口 record_surfacing），与消费台账对账得转化率 + stale 清单。不写既有台账·不阻断主循环·不假造。

SURFACING_LEDGER_REL = "archive/governance/surfacing-engagement.jsonl"


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _current_round(root):
    """读 state.json 当前轮号（fail-closed 返 '?'·不假造轮号）。"""
    try:
        st = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        r = str(st.get("round") or "")
        return r if re.match(r"^R\d+$", r) else "?"
    except Exception:
        return "?"


def load_surfacing_records(root):
    """读 surfacing-engagement.jsonl surfacing 史（只读·fail-closed·缺/坏行诚实降级为空表）。"""
    p = Path(root) / SURFACING_LEDGER_REL
    recs = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                recs.append(json.loads(line))
            except ValueError:
                continue  # 坏行诚实跳过·不假造
    except OSError:
        return []
    return recs


def record_surfacing(anchor, kind, root="."):
    """append 一条 surfacing 事件（append-only·同 anchor+round 去重·fail-safe 永不抛）。

    B 机制唯一写入口：主循环 mine() surface 一条 CONSUME 候选后调用。同轮去重保证
    同轮多次 mine() 不重复计；写失败返 False（诚实降级·不阻断主循环·不假造 surfacing 史）。
    """
    if not anchor:
        return False
    rnd = _current_round(root)
    try:
        for e in load_surfacing_records(root):
            if e.get("anchor") == anchor and str(e.get("round") or "?") == rnd:
                return True  # 同轮同锚已记·幂等跳过
    except Exception:
        pass
    ev = {"anchor": str(anchor), "kind": str(kind or ""), "round": rnd, "at": _now()}
    try:
        p = Path(root) / SURFACING_LEDGER_REL
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def surfacing_conversion_report(surf_records, consume_records):
    """纯函数：surfacing 台账 × 消费台账 → 转化读数（不触盘·可注入合成数据·诚实报不正规化）。

    返回：surfaced_unique/surfaced_events（surfacing 规模）、converted/conversion_rate（真消费命中·无 surfacing 时 0·不假造）、
    stale（surfaced>=3 且未消费→retire/waive 候选·仅建议不强制作）、per_candidate（逐候选次数/状态·次数降序）。
    """
    surf_records = surf_records or []
    consume_records = consume_records or []
    surfaced = {}
    for s in surf_records:
        a = s.get("anchor")
        if not a:
            continue
        e = surfaced.setdefault(a, {"count": 0, "rounds": [], "kinds": set(), "last_at": None})
        e["count"] += 1
        e["rounds"].append(str(s.get("round") or "?"))
        if s.get("kind"):
            e["kinds"].add(str(s["kind"]))
        at = s.get("at")
        if at and (e["last_at"] is None or str(at) > str(e["last_at"])):
            e["last_at"] = at
    consumed = set()
    for c in consume_records:
        cog = c.get("cognition")
        if cog:
            consumed.add(cog)
    per = []
    for a, e in surfaced.items():
        per.append({
            "anchor": a,
            "surfaced_count": e["count"],
            "surfaced_rounds": sorted(set(e["rounds"])),
            "kinds": sorted(e["kinds"]),
            "consumed": a in consumed,
            "last_surfaced": e["last_at"],
        })
    per.sort(key=lambda x: (-x["surfaced_count"], x["anchor"]))
    stale = [pc for pc in per if pc["surfaced_count"] >= 3 and not pc["consumed"]]
    converted = [pc for pc in per if pc["consumed"]]
    return {
        "surfaced_unique": len(surfaced),
        "surfaced_events": len(surf_records),
        "converted": len(converted),
        "conversion_rate": round(100.0 * len(converted) / len(surfaced), 1) if surfaced else 0.0,
        "stale": stale,
        "per_candidate": per,
    }


def format_conversion(rep):
    print("surfacing→消费转化读数 · surfacing-engagement.jsonl × reuse-engagement.jsonl（R484·B 机制·只读派生）")
    print("=" * 66)
    print("surfaced 唯一认知 %d · surfacing 事件 %d · 真消费 %d · 转化率 %s%%"
          % (rep["surfaced_unique"], rep["surfaced_events"], rep["converted"], rep["conversion_rate"]))
    print("-" * 66)
    if not rep["surfaced_unique"]:
        print("  （无 surfacing 史·surfacing 台账刚建立·主循环 mine() surface 候选后开始积累）")
    else:
        print("逐候选 surfacing 次数（降序·✓=真消费）：")
        for pc in rep["per_candidate"][:15]:
            print("    %-10s surfaced %d 轮 [%s]  %s"
                  % (pc["anchor"], pc["surfaced_count"],
                     ",".join(pc["surfaced_rounds"][:6]),
                     "✓consumed" if pc["consumed"] else ""))
        print("-" * 66)
        if rep["stale"]:
            print("stale 候选（surfaced>=3 轮且未真消费·C 处置面·retire/waive 建议·不强制作）：")
            for pc in rep["stale"]:
                print("    %-10s surfaced %d 轮 · 轮 %s"
                      % (pc["anchor"], pc["surfaced_count"], ",".join(pc["surfaced_rounds"][:8])))
        else:
            print("stale 候选：无（无 surfaced>=3 轮且未消费候选·轮转健康或史短）")
    print("=" * 66)


# ---------------------------------------------------------------------------
# R484 C 机制：retire/waive 处置（surfacing 卫生 · 用户裁定 2026-12-27）
# ---------------------------------------------------------------------------
# C 只释放轮转槽（_pick_consume 排除），不改真吸收率分母（append-only 台账）；动率公式需另裁（gaming 护栏）。
# 公平护栏：只有曾 surfaced 的候选可处置，从未 surface 的 dormant 不退役。

SURFACE_DISPOSITION_REL = "archive/governance/surfacing-disposition.jsonl"


def load_disposition(root):
    """读 retire/waive 处置史 → 应排除出轮转的锚点集（只读·fail-closed）。

    只影响 _pick_consume 的候选选择；不动任何率分母（append-only 台账不变）。
    """
    p = Path(root) / SURFACE_DISPOSITION_REL
    excluded = set()
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            a = e.get("anchor")
            if a and e.get("decision") in ("retire", "waive"):
                excluded.add(a)
    except OSError:
        return set()
    return excluded


def record_disposition(anchor, decision, root=".", reason=""):
    """记一条 retire/waive 处置（append-only·fail-safe·公平护栏）。返 (ok, msg)。

    C 机制唯一写入口。公平护栏：anchor 必须曾在 surfacing 台账出现过（被 surface
    过），否则拒绝——防止退役从未 surface 的 dormant（不公平）。
    """
    if decision not in ("retire", "waive"):
        return False, "decision 须为 retire/waive"
    if not anchor:
        return False, "anchor 为空·不记"
    surfaced = {s.get("anchor") for s in load_surfacing_records(root) if s.get("anchor")}
    if anchor not in surfaced:
        return False, ("%s 从未被 surface 过（休眠/未知）·拒绝处置（公平护栏·不退役从未 surfaced 者）" % anchor)
    ev = {"anchor": str(anchor), "decision": decision, "round": _current_round(root),
          "at": _now(), "reason": str(reason or "")}
    try:
        p = Path(root) / SURFACE_DISPOSITION_REL
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return True, "已记 %s→%s（轮转槽释放·率分母不变）" % (anchor, decision)
    except OSError as e:
        return False, "写失败：%s" % str(e)[:80]


def disposition_report(root):
    """只读派生：处置史摘要（事件数·排除锚点·retire/waive 分档）。"""
    p = Path(root) / SURFACE_DISPOSITION_REL
    events = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        events = []
    excluded = sorted({e.get("anchor") for e in events if e.get("anchor")})
    return {"events": len(events), "excluded": excluded,
            "by_decision": {d: sum(1 for e in events if e.get("decision") == d)
                            for d in ("retire", "waive")}}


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

    # 3) R482 复用漏斗＋主动挖掘：合成位置矩阵 rows（不触盘）
    synth_rows = [
        {"anchor": "S-1", "reflow": "reflowed", "stage": 1, "stuck": False,
         "count": 1, "gv_practice": False, "position": "landed_not_reused"},
        {"anchor": "S-2", "reflow": "reflowed", "stage": 1, "stuck": False,
         "count": 0, "gv_practice": False, "position": "landed_not_reused"},
        {"anchor": "S-3", "reflow": "missing", "stage": 2, "stuck": False,
         "count": 2, "gv_practice": False, "position": "reused_not_landed"},
        {"anchor": "S-4", "reflow": "missing", "stage": 1, "stuck": False,
         "count": 0, "gv_practice": False, "position": "dormant"},
        {"anchor": "S-5", "reflow": "reflowed", "stage": 2, "stuck": False,
         "count": 2, "gv_practice": False, "position": "absorbed"},
        {"anchor": "S-6", "reflow": "weak", "stage": 1, "stuck": False,
         "count": 0, "gv_practice": False, "position": "formal_landing"},
    ]
    f = reuse_funnel({"rows": synth_rows})
    funnel_checks = [
        (f["born"] == 6, "funnel born==6"),
        (f["touched"] == 3, "funnel touched==3 (S-1,S-3,S-5)"),
        (f["compared"] == 2, "funnel compared==2 (S-3,S-5)"),
        (f["generalized"] == 0, "funnel generalized==0"),
        (f["reflowed"] == 3, "funnel reflowed==3 (S-1,S-2,S-5)"),
        (f["reflowed_touched"] == 2, "funnel reflowed_touched==2 (S-1,S-5)"),
        (f["absorbed"] == 1, "funnel absorbed==1 (S-5)"),
        (f["conversions"]["first_touch"] == round(100.0 * 3 / 6, 1), "first_touch==3/6"),
        (f["conversions"]["statue_conversion"] == round(100.0 * 2 / 3, 1), "statue_conversion==2/3"),
        (f["conversions"]["comparison"] == round(100.0 * 2 / 3, 1), "comparison==2/3"),
        (f["bottleneck"] in ("first_touch", "statue_conversion", "comparison", "generalization"),
         "bottleneck 为合法级"),
    ]
    for ok, name in funnel_checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    m = mine_candidates({"rows": synth_rows}, limit=10)
    bc = m["bucket_counts"]
    mining_checks = [
        (bc["one_step"] == 1, "mine one_step==1 (S-1)"),
        (bc["landed_need_two"] == 1, "mine landed_need_two==1 (S-2)"),
        (bc["generalize"] == 1, "mine generalize==1 (S-3)"),
        (bc["dormant_ocean"] == 1, "mine dormant_ocean==1 (S-4)"),
        (len(m["candidates"]) == 3, "mine 候选==3（absorbed S-5/formal S-6 不入挖掘）"),
        (m["candidates"][0]["anchor"] == "S-1", "mine 首候选==S-1（一步即吸收最优先）"),
        (all(c["tier"] != "dormant_ocean" for c in m["candidates"]), "mine 休眠海洋不入候选清单"),
        (all("how_to_consume" in c and "reuse_engagement.py --record" in c["how_to_consume"]
             for c in m["candidates"]), "mine 每候选带消费指引（--record 通道）"),
    ]
    for ok, name in mining_checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    # 4) R483 真消费台账读数：合成实录（不触盘·验证消费发生形态量测）
    synth_recs = [
        {"round": "R480", "cognition": "M-227", "observer": "assistant", "at": "2026-12-20T10:00:00"},
        {"round": "R480", "cognition": "M-227", "observer": "assistant", "at": "2026-12-20T11:00:00"},
        {"round": "R480", "cognition": "C-349", "observer": "root", "at": "2026-12-20T12:00:00"},
        {"round": "R474", "cognition": "C-350", "observer": "reflow-reuse", "at": "2026-12-18T09:00:00"},
    ]
    cr = consumption_report(synth_recs)
    consumption_checks = [
        (cr["records"] == 4, "consumption records==4"),
        (cr["unique"] == 3, "consumption unique==3 (M-227,C-349,C-350)"),
        (cr["by_round"].get("R480") == 3, "by_round R480==3（突发收口可见）"),
        (cr["by_round"].get("R474") == 1, "by_round R474==1"),
        (cr["top_cognitions"][0] == ("M-227", 2), "top_cognitions 首==M-227×2"),
        (cr["by_observer"].get("assistant") == 2, "by_observer assistant==2"),
        (cr["latest_at"] == "2026-12-20T12:00:00", "latest_at==最晚消费时间戳"),
        (consumption_report([])["records"] == 0, "空实录 records==0"),
        (consumption_report([])["latest_at"] is None, "空实录 latest_at is None（不假造）"),
    ]
    for ok, name in consumption_checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    # 5) R484 surfacing→消费转化：合成 surfacing 台账 × 消费台账（不触盘·验证转化/stale 量测）
    synth_surf = [
        {"anchor": "M-10", "kind": "one_step", "round": "R481", "at": "2026-12-21T10:00:00"},
        {"anchor": "M-10", "kind": "one_step", "round": "R482", "at": "2026-12-22T10:00:00"},
        {"anchor": "M-10", "kind": "one_step", "round": "R483", "at": "2026-12-23T10:00:00"},
        {"anchor": "N-20", "kind": "land0", "round": "R481", "at": "2026-12-21T11:00:00"},
        {"anchor": "N-20", "kind": "land0", "round": "R482", "at": "2026-12-22T11:00:00"},
        {"anchor": "C-30", "kind": "generalize", "round": "R483", "at": "2026-12-23T12:00:00"},
    ]
    synth_consume2 = [
        {"round": "R482", "cognition": "N-20", "observer": "assistant", "at": "2026-12-22T11:30:00"},
    ]
    sc = surfacing_conversion_report(synth_surf, synth_consume2)
    surf_checks = [
        (sc["surfaced_unique"] == 3, "surfacing surfaced_unique==3 (M-10,N-20,C-30)"),
        (sc["surfaced_events"] == 6, "surfacing surfaced_events==6"),
        (sc["converted"] == 1, "surfacing converted==1 (N-20 已消费)"),
        (sc["conversion_rate"] == round(100.0 * 1 / 3, 1), "surfacing conversion_rate==1/3"),
        (len(sc["stale"]) == 1 and sc["stale"][0]["anchor"] == "M-10",
         "surfacing stale==[M-10]（surfaced 3 轮未消费）"),
        (next(pc for pc in sc["per_candidate"] if pc["anchor"] == "M-10")["surfaced_count"] == 3,
         "M-10 surfaced_count==3"),
        (next(pc for pc in sc["per_candidate"] if pc["anchor"] == "N-20")["consumed"] is True,
         "N-20 consumed==True（消费台账命中）"),
        (surfacing_conversion_report([], [])["surfaced_unique"] == 0, "空 surfacing surfaced_unique==0"),
        (surfacing_conversion_report([], [])["conversion_rate"] == 0.0, "空 surfacing conversion_rate==0.0（不假造）"),
    ]
    for ok, name in surf_checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    # 5b) record_surfacing/load_surfacing_records 落盘 I/O：临时目录·同轮去重·fail-closed（不触真实台账）
    import tempfile
    import shutil
    _tmp = tempfile.mkdtemp(prefix="ae-surf-")
    try:
        _w1 = record_surfacing("T-1", "one_step", _tmp)
        _w2 = record_surfacing("T-1", "one_step", _tmp)  # 同轮（无 state.json→'?'）同锚 → 去重
        _w3 = record_surfacing("T-2", "land0", _tmp)
        _io_recs = load_surfacing_records(_tmp)
        # R484 回归护栏：有效轮号必须可读（防 import 缺失 NameError 被 fail-closed 吞成 '?'）
        (Path(_tmp) / "state.json").write_text(json.dumps({"round": "R999"}), encoding="utf-8")
        _cr_ok = _current_round(_tmp) == "R999"
        surf_io_checks = [
            (_w1 is True and _w2 is True and _w3 is True, "record_surfacing 返 True"),
            (len(_io_recs) == 2, "同轮同锚去重 → 2 事件（T-1×1,T-2×1）"),
            (load_surfacing_records(str(Path(_tmp) / "nope")) == [], "缺目录 → 空表（fail-closed）"),
            (record_surfacing("", "x", _tmp) is False, "空锚 → False（不假造）"),
            (_cr_ok, "state.json 有效轮号→_current_round 读 R999（回归·import re）"),
        ]
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)
    for ok, name in surf_io_checks:
        fails += 0 if ok else 1
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    # 6) R484 C 机制处置存储：公平护栏 + fail-safe（临时目录·不触真实台账）
    import tempfile
    import shutil
    _tmp2 = tempfile.mkdtemp(prefix="ae-disp-")
    try:
        _rej_ok, _rej_msg = record_disposition("NEVER", "retire", _tmp2)   # 从未 surfaced → 拒绝
        record_surfacing("T-9", "one_step", _tmp2)                         # 让 T-9 具备处置资格
        _ret_ok, _ = record_disposition("T-9", "retire", _tmp2, reason="多轮非真相关")
        record_disposition("T-9", "waive", _tmp2)                          # 再处置（append·幂等集）
        _disp = load_disposition(_tmp2)
        _dr = disposition_report(_tmp2)
        disp_checks = [
            (_rej_ok is False and "从未" in _rej_msg, "从未 surfaced 锚 → 拒绝（公平护栏）"),
            (_ret_ok is True, "surfaced 候选 retire → 成功"),
            (_disp == {"T-9"}, "load_disposition == {T-9}"),
            (_dr["events"] == 2 and _dr["by_decision"]["retire"] == 1
             and _dr["by_decision"]["waive"] == 1, "disposition_report 事件==2（retire1+waive1）"),
            (load_disposition(str(Path(_tmp2) / "nope")) == set(), "缺目录 → 空集（fail-closed）"),
            (record_disposition("T-9", "bogus", _tmp2)[0] is False, "非法 decision → 拒绝"),
            (record_disposition("", "retire", _tmp2)[0] is False, "空锚 → 拒绝"),
        ]
    finally:
        shutil.rmtree(_tmp2, ignore_errors=True)
    for ok, name in disp_checks:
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
    ap.add_argument("--funnel", action="store_true",
                    help="复用梯漏斗·转化率·瓶颈判定（R482·只读派生）")
    ap.add_argument("--mine", action="store_true",
                    help="复用主动挖掘·最可吸收候选清单（R482·只读派生）")
    ap.add_argument("--consumption", action="store_true",
                    help="真消费台账读数·消费发生形态（R483·只读派生·SOP-127 第5步追踪）")
    ap.add_argument("--conversion", action="store_true",
                    help="surfacing→消费转化读数（R484·B机制·只读派生·轮转记忆）")
    ap.add_argument("--disposition-list", action="store_true",
                    help="surfacing 处置史读数（R484·C机制·只读派生）")
    ap.add_argument("--retire", default="", metavar="ANCHOR",
                    help="标记候选 retire（C机制·公平护栏：仅限曾 surfaced 候选）")
    ap.add_argument("--waive", default="", metavar="ANCHOR",
                    help="标记候选 waive（C机制·公平护栏：仅限曾 surfaced 候选）")
    ap.add_argument("--limit", type=int, default=12, help="--mine 候选上限（缺省 12）")
    args = ap.parse_args()

    if args.selftest:
        ok = selftest()
        sys.exit(0 if ok else 1)

    if args.funnel:
        format_funnel(reuse_funnel(evaluate(args.root)))
        return
    if args.mine:
        format_mining(mine_candidates(evaluate(args.root), limit=args.limit))
        return
    if args.consumption:
        format_consumption(consumption_report(load_consumption_records(args.root)))
        return
    if args.conversion:
        format_conversion(surfacing_conversion_report(
            load_surfacing_records(args.root), load_consumption_records(args.root)))
        return
    if args.retire or args.waive:
        _anchor = args.retire or args.waive
        _dec = "retire" if args.retire else "waive"
        _ok, _msg = record_disposition(_anchor, _dec, args.root)
        print(("[OK] " if _ok else "[REJECT] ") + _msg)
        return
    if args.disposition_list:
        _dr = disposition_report(args.root)
        print("surfacing 处置史 · surfacing-disposition.jsonl（R484·C机制·只读派生·不改率分母）")
        print("=" * 66)
        print("处置事件 %d · 排除锚点 %d（retire %d · waive %d）"
              % (_dr["events"], len(_dr["excluded"]),
                 _dr["by_decision"]["retire"], _dr["by_decision"]["waive"]))
        if _dr["excluded"]:
            print("已排除（不再占轮转槽）：%s" % ", ".join(_dr["excluded"]))
        else:
            print("（无处置史·尚无任何候选被 retire/waive）")
        print("=" * 66)
        return

    rep = evaluate(args.root)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        format_view(rep)


if __name__ == "__main__":
    main()
