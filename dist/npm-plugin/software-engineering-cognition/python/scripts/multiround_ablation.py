#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""multiround_ablation · 多轮认知消融（MRA，R316）。

## 第一性：为什么单轮消融不够

  cognition_ablation（R277）是**单轮静态开关**：一次平行关掉所有维度、量 drop。
  它能报「哪个维度在承重」，但答不了三个问题：
    ① 一次性把全部空转/断链/未决项清掉 = 大规模认知冲突（改判据、改族、改台账同时发生）；
    ② 没有层次：事实债、判据债、机制债、元机制债混在一张清单里，无法分批推进；
    ③ 没有回退纪律：本轮消掉的东西下轮可能因新判据重新承重，却没有复判触发。

  **多轮认知消融** = 把认知债务按层拆开、逐轮清理、每轮容量受限、跨轮单调、
  每轮带判别力回测 + 复判触发。这是游戏实践「多轮融合」（practice-records，
  改编自 floating_mirror R103-R116）的制度化：
    M1 每轮三连（必生成/必归并/必反哺）→ 每轮 produced/merged_to/feedforward
    M3 递归核验（每轮抽查历史认知）→ 每轮 replay 上一轮消融对象
    M6 积压回收（每轮从积压取 ≥1）→ 未决对象进 backlog、每轮至少回收 1
    M7 上轮指引核验 → 每轮 prev_guide_check
    M8 周期自评（每 5 轮）→ 周期 self_assess

## 判据的物理量（对齐缺陷量）

  缺陷量 = 一次性大规模消融引发的认知冲突（跨层同时改、无回测、无回退）。
  判据量 = 分层（每层一轮）× 容量（每轮 ≤ CAP 对象）× 单调（remaining 只减不增）
           × 判别力回测（消融不伤承重判据）× 复判触发（每对象有 revisit_if）
           × 方法轴齐备（M1/M3/M6/M7 每轮 + M8 周期）。

## 诚实边界

  · 只登记**可机读的结构债务**（空族/dormant/空量子/来源断链）——它们是判据的
    结构缺口，可复算；"未决矛盾"若台账是纯散文指针，则如实记 0 并声明不机读。
  · 承重判据（no_provenance 那类）标 `repair_only`：补来源，不删判据——没有
    "删掉以减少冲突"这种造假达标。
  · 本模块产**计划**（derived），不执行消融；执行属创作/裁定，留人 + 走台账。

用法：python multiround_ablation.py [--json] [--write] [--selftest]
输出 archive/.multiround-ablation.json（可复算、hash 封存）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.multiround-ablation.json"
CAP_PER_ROUND = 10          # 每轮对象数上限——防一次性大规模消融冲突
SELF_ASSESS_EVERY = 5       # M8 周期自评轮次

LAYERS = [
    ("family", "empty_family", "机制族层", "0 成员空族——声明无承载，可消融"),
    ("operator", "dormant_operator", "算子类层", "声明但 0 判据承载，可消融"),
    ("quantum", "empty_quantum", "量子类层", "量子类 0 判据，可消融"),
    ("provenance", "broken_provenance", "来源层", "born_from 断链——repair_only，补来源不删判据"),
]


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _source_hash():
    h = hashlib.sha256()
    for rel in ("archive/.cognition-ablation.json",
                "archive/.criteria-index.json",
                "archive/.mechanism-map.json"):
        try:
            h.update(Path(str(_P.eng(rel))).read_bytes())
        except OSError:
            h.update(b"<missing>")
    return h.hexdigest()[:16]


def _chunks(seq, cap):
    for i in range(0, len(seq), cap):
        yield seq[i:i + cap]


def _objects():
    """从实体派生各层可消融对象；返回 (layers_meta, objects_by_layer)。"""
    idx = _load("archive/.criteria-index.json") or {}
    ab = _load("archive/.cognition-ablation.json") or {}
    crit = idx.get("criteria") or {}
    idle = ab.get("idle") or []
    n = len(crit) or 1

    empty_fams = [{"name": i["name"], "impact": 0, "repair_only": False,
                   "revisit_if": "该族新增 member（重新承重）"}
                  for i in idle if i.get("dim") == "family"]
    dormant = [{"name": i["name"], "impact": 0, "repair_only": False,
                "revisit_if": "该算子新增判据承载"}
               for i in idle if i.get("dim") == "operator"]
    empty_q = [{"name": i["name"], "impact": 0, "repair_only": False,
                "revisit_if": "该量子类新增判据"}
               for i in idle if i.get("dim") == "quantum"]
    no_born = [k for k, v in crit.items() if not (v or {}).get("born_from")]
    broken = [{"name": k, "impact": 1, "repair_only": True,
               "revisit_if": "补 born_from 后从积压移除"}
              for k in no_born]

    by = {"empty_family": empty_fams, "dormant_operator": dormant,
          "empty_quantum": empty_q, "broken_provenance": broken}
    meta = {key: {"label": label, "note": note, "n": len(by[key])}
            for _dim, key, label, note in LAYERS}
    return meta, by, n


def _validate(plan):
    """纯函数校验计划——check 与 selftest 共用；返回 (errors, warnings)。"""
    errors, warnings = [], []
    rounds = plan.get("rounds") or []
    if not rounds:
        return ["多轮消融计划无轮次（空规则不算已启用）"], warnings

    prev_remaining = None
    prev_actual = None
    backlog_total = 0
    for i, r in enumerate(rounds, 1):
        objs = r.get("objects") or []
        # 容量：防一次性大规模消融冲突
        if len(objs) > CAP_PER_ROUND:
            errors.append("第%d轮对象数 %d > 上限 %d（大规模消融冲突风险）"
                          % (i, len(objs), CAP_PER_ROUND))
        # 单调：remaining 只减不增（已消融不回退）
        rem = r.get("remaining_after")
        if not isinstance(rem, int):
            errors.append("第%d轮缺判别力基线 remaining_after" % i)
        elif prev_remaining is not None and rem > prev_remaining:
            errors.append("第%d轮 remaining %d > 上轮 %d（单调破坏，已消融回退）"
                          % (i, rem, prev_remaining))
        if isinstance(rem, int):
            prev_remaining = rem
        prev_actual = rem  # 供下一轮 M3 真对账用（本轮真实基线）
        # 判别力回测：每轮必须有回测且声明承重不被删
        replay = r.get("replay") or {}
        if not replay:
            errors.append("第%d轮缺判别力回测 replay" % i)
        else:
            deleted_bearing = [o["name"] for o in objs
                               if not o.get("repair_only") and o.get("impact", 0) > 0]
            if deleted_bearing:
                errors.append("第%d轮回测失败：删承重判据 %s（须标 repair_only 补来源）"
                              % (i, deleted_bearing[:3]))
            if replay.get("remaining_after") != rem:
                errors.append("第%d轮回测 remaining 与轮次基线不一致" % i)
            # M3 真对账：replay.prev_remaining 须等于上一轮真实 remaining（不是自填）
            if i > 1 and replay.get("prev_remaining") != prev_actual:
                errors.append("第%d轮 M3 回测对账失败：replay.prev_remaining=%s ≠ 上轮真实 %s"
                              % (i, replay.get("prev_remaining"), prev_actual))
        # 复判触发：每对象须有 revisit_if
        no_rt = [o.get("name") for o in objs if not o.get("revisit_if")]
        if no_rt:
            errors.append("第%d轮有对象缺复判触发 revisit_if：%s" % (i, no_rt[:3]))
        # 方法轴（游戏实践）：M1 三连 / M3 replay / M6 积压 / M7 上轮指引
        for axis in ("produced", "merged_to", "feedforward", "prev_guide_check"):
            if not r.get(axis):
                errors.append("第%d轮缺方法轴 %s（游戏实践多轮融合）" % (i, axis))
        # M7 真对账：prev_guide_check 须是结构化判定，match 由上轮 feedforward 实算
        pgc = r.get("prev_guide_check")
        if not isinstance(pgc, dict) or "match" not in pgc:
            errors.append("第%d轮 M7 prev_guide_check 非结构化（自填文本不算核验）" % i)
        elif i > 1 and not pgc.get("match"):
            errors.append("第%d轮 M7 上轮指引断裂：上轮 feedforward 指向 %s，本轮实为 %s"
                          % (i, pgc.get("expect"), r.get("layer")))
        # M6 真对账：backlog_recovered 须为对象名列表；empty 须显式声明本层无积压
        br = r.get("backlog_recovered")
        if not isinstance(br, list):
            errors.append("第%d轮 M6 backlog_recovered 非列表（自填不算）" % i)
        elif i > 1 and not br:
            errors.append("第%d轮 M6 积压回收为空且未显式声明" % i)
        backlog_total += sum(1 for o in objs if o.get("repair_only"))

    # M8 周期自评：每 SELF_ASSESS_EVERY 轮一次
    for i, r in enumerate(rounds, 1):
        if i % SELF_ASSESS_EVERY == 0 and not r.get("self_assess"):
            errors.append("第%d轮应做 M8 周期自评（每 %d 轮）"
                          % (i, SELF_ASSESS_EVERY))
    if backlog_total and not any(r.get("backlog_recovered") for r in rounds):
        warnings.append("存在 %d 条 repair_only 积压但全程无回收登记（M6 未行使）"
                        % backlog_total)
    return errors, warnings


def mine(root=None):
    meta, by, n = _objects()
    rounds = []
    remaining = n
    prev_names = []
    prev_actual = None          # 上一轮真实 remaining_after（M3 对账基准）
    prev_ff_target = None       # 上一轮 feedforward 声明的下一层（M7 对账基准）
    layer_keys = [l[1] for l in LAYERS]
    for _dim, key, label, note in LAYERS:
        objs = by[key]
        for ci, chunk in enumerate(_chunks(objs, CAP_PER_ROUND), 1):
            rn = len(rounds) + 1
            impact = sum(o.get("impact", 0) for o in chunk
                         if not o.get("repair_only"))
            remaining -= impact  # 单调：只减不增；可消融项 impact=0
            rep_only = [o["name"] for o in chunk if o.get("repair_only")]

            # M7 真对账：本轮 layer 是否命中上轮 feedforward 声明的目标层
            if prev_ff_target is None:
                guide_check = {"verdict": "首轮无上轮指引", "expect": None,
                               "actual": key, "match": None}
            else:
                hit = (key == prev_ff_target)
                guide_check = {"verdict": "命中" if hit else "断裂",
                               "expect": prev_ff_target, "actual": key,
                               "match": hit}

            # feedforward：真实指向下一轮 layer。
            # 同层分片（如 broken_provenance 28 对象拆 3 轮）时下一轮仍是本层，
            # 不能因"末层"就写 None——否则 M7 真对账会把合法分片误判为指引断裂。
            li = layer_keys.index(key)
            remaining_in_layer = len(by[key]) - ci * CAP_PER_ROUND
            if remaining_in_layer > 0:
                ff_target = key  # 同层还有分片
                ff_note = "本层继续分片（余 %d 对象）" % remaining_in_layer
            elif li + 1 < len(layer_keys):
                ff_target = layer_keys[li + 1]
                ff_note = "下一轮处理 %s" % LAYERS[li + 1][2]
            else:
                ff_target = None
                ff_note = "全层完成→复判窗口"
            feedforward = {"next_layer": ff_target, "note": ff_note}

            rounds.append({
                "round": rn,
                "layer": key,
                "layer_label": label,
                "layer_note": note,
                "chunk": ci,
                "objects": chunk,
                "remaining_after": remaining,
                "replay": {"prev_round": rn - 1,
                           "prev_objects": prev_names[:CAP_PER_ROUND],
                           "prev_remaining": prev_actual,
                           "remaining_after": remaining,
                           "verdict": "no_bearing_deleted"
                           if impact == 0 else "bearing_impact"},
                # 游戏实践方法轴（真派生，非自填）
                "produced": [o["name"] for o in chunk],
                "merged_to": ("repair_only:补来源" if rep_only
                              else "消融:结构债清理"),
                "feedforward": feedforward,
                "prev_guide_check": guide_check,
                "backlog_recovered": (rep_only if rep_only
                                      else ["empty:本轮无 repair_only 积压"]),
                "self_assess": ("L2 自觉：分层按册推进、每轮回测"
                                if rn % SELF_ASSESS_EVERY == 0 else None),
            })
            prev_names = [o["name"] for o in chunk]
            prev_actual = remaining
            prev_ff_target = ff_target

    plan = {
        "schema": 1,
        "role": "derived",
        "why": "多轮认知消融：分层逐轮、容量受限、跨轮单调、判别力回测、复判触发（吸收游戏实践多轮融合）",
        "n_criteria": n,
        "cap_per_round": CAP_PER_ROUND,
        "self_assess_every": SELF_ASSESS_EVERY,
        "layers": meta,
        "n_rounds": len(rounds),
        "rounds": rounds,
        "game_practice_axes": ["M1 三连(produced/merged_to/feedforward)",
                               "M3 递归核验(replay)", "M6 积压回收(backlog_recovered)",
                               "M7 上轮指引核验(prev_guide_check)", "M8 周期自评(self_assess)"],
        "verbatim": "只登记可机读结构债务；未决矛盾台账若为散文指针则记 0 不机读",
    }
    errs, warns = _validate(plan)
    plan["validation"] = {"errors": errs, "warnings": warns}
    return plan


def scan(write=True):
    d = mine()
    d["src_hash"] = _source_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    """体检位：计划新鲜度 + 结构校验（errors 判红，warnings 报数）。"""
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL)
    src = _source_hash()
    if cur is None:
        warnings.append("多轮消融计划未生成：须 python scripts/multiround_ablation.py --write")
        rows.append({"item": "MRA", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺计划）",
                     "note": "多轮消融计划缺失（archive/.multiround-ablation.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != src:
        errors.append("多轮消融计划陈旧：src_hash %s ≠ 现行 %s"
                      % (str(cur.get("src_hash"))[:12], src[:12]))
    e, w = _validate(cur)
    errors.extend(e)
    warnings.extend(w)
    rows.append({"item": "MRA", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（计划陈旧/单调破坏/缺回测/超容量/方法轴缺/删承重）",
                 "note": "多轮消融：%d 轮 × %d 层，容量≤%d，承重判据 %d（repair_only），实跑校验 %d err"
                         % (cur.get("n_rounds", 0), len(cur.get("layers") or {}),
                            cur.get("cap_per_round", CAP_PER_ROUND),
                            sum(o.get("impact", 0) for r in (cur.get("rounds") or [])
                                for o in (r.get("objects") or []) if o.get("repair_only")),
                            len(e))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = mine()
    rounds = d["rounds"]
    rep(bool(rounds), "计划有轮次")
    rep(all(len(r["objects"]) <= CAP_PER_ROUND for r in rounds), "每轮容量 ≤ CAP")

    # 负例1：破坏单调（remaining 上升）→ 必须被抓
    bad = json.loads(json.dumps(d))
    if len(bad["rounds"]) >= 2:
        bad["rounds"][1]["remaining_after"] = bad["rounds"][0]["remaining_after"] + 5
        bad["rounds"][1]["replay"]["remaining_after"] = bad["rounds"][1]["remaining_after"]
        e1, _ = _validate(bad)
        rep(any("单调破坏" in x for x in e1), "注入单调破坏被抓出")
    # 负例2：超容量 → 必须被抓
    bad2 = json.loads(json.dumps(d))
    bad2["rounds"][0]["objects"] = [{"name": "x%d" % i, "impact": 0,
                                     "revisit_if": "r", "repair_only": False}
                                    for i in range(CAP_PER_ROUND + 3)]
    e2, _ = _validate(bad2)
    rep(any("大规模消融冲突风险" in x for x in e2), "注入超容量被抓出")
    # 负例3：删承重判据（impact>0 未标 repair_only）→ 必须被抓
    bad3 = json.loads(json.dumps(d))
    bad3["rounds"][0]["objects"] = [{"name": "bearing", "impact": 1,
                                     "revisit_if": "r", "repair_only": False}]
    e3, _ = _validate(bad3)
    rep(any("删承重判据" in x for x in e3), "注入删承重判据被抓出")
    # 负例4：缺方法轴 → 必须被抓
    bad4 = json.loads(json.dumps(d))
    bad4["rounds"][0].pop("prev_guide_check", None)
    e4, _ = _validate(bad4)
    rep(any("方法轴 prev_guide_check" in x for x in e4), "注入缺方法轴被抓出")
    # 负例5：M7 上轮指引断裂（伪造 match=False）→ 必须被抓（真对账非自填）
    bad5 = json.loads(json.dumps(d))
    if len(bad5["rounds"]) >= 2:
        bad5["rounds"][1]["prev_guide_check"]["match"] = False
        bad5["rounds"][1]["prev_guide_check"]["verdict"] = "断裂"
        e5, _ = _validate(bad5)
        rep(any("M7 上轮指引断裂" in x for x in e5), "注入 M7 指引断裂被抓出")
    # 负例6：M3 对账造假（prev_remaining 篡改）→ 必须被抓
    bad6 = json.loads(json.dumps(d))
    if len(bad6["rounds"]) >= 2:
        bad6["rounds"][1]["replay"]["prev_remaining"] = -999
        e6, _ = _validate(bad6)
        rep(any("M3 回测对账失败" in x for x in e6), "注入 M3 对账造假被抓出")
    # 正例：本体无误报
    e0, _ = _validate(d)
    rep(not e0, "正例无误报（%d err）" % len(e0))
    # 幂等：两次 mine 结构一致
    rep(json.dumps(mine()["rounds"], ensure_ascii=False, sort_keys=True) ==
        json.dumps(rounds, ensure_ascii=False, sort_keys=True), "mine 幂等")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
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
        print("多轮认知消融（R316）：%d 轮 / %d 层 / 容量≤%d"
              % (d["n_rounds"], len(d["layers"]), d["cap_per_round"]))
        for r in d["rounds"]:
            print("  R%d [%s] %d 对象 remaining=%d 回测=%s"
                  % (r["round"], r["layer_label"], len(r["objects"]),
                     r["remaining_after"], r["replay"]["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
