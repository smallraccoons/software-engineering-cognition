#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""认知自觉性取证器（R100）：把 S0–S3 四档与 AΩ 判据量落成可复算读数。

权威定义源：`bidsale/docs/ops/认知插件闭环与自觉性审视-v1.0.md` §2.4
（S3 自律 / S2 他律闭环 / S1 他律空转 / S0 无触发）——本脚本只做机械取证，
不代判自觉档位（META 属 R2）；AΩ 判据量＝外部同类纠正频率，来自
`references/41` §二：成熟度＝同类外部纠正频率的下降速度。

三层对账（A2 触发≠消费律，物理量对齐）：
  - 触发层：trace 中具名 UserPromptSubmit / Stop 事件数
  - 送达层：trace 中 DELIVERED 且 delivered=true 的条数
  - 消费层：state.effective_turns 增量 + 三本台账最新标题轮次同步
S2 成立须三层皆非空且台账状态与权威账本一致；S3 须另有「无外部提示
仍产生成长」的可观测证据（本脚本不伪造——若无 autonomous 证据即判 S3 未达）。

用法：
  python self_awareness.py --project <workspace> --skill <skill-dir> [--json]
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_paths as lp


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).exists() else {}
    except Exception:
        return {}


def _ledger_titles(root):
    """权威账本最新条目标题轮次：委托 `ledger_paths.latest_titles`（R245 唯一实现）。

    旧实现自建一份正则，JR 只认 `## R<n> / JR-<m>`；本仓实际格式是
    `## JR-<n> · 日期 · R<轮>`，于是同一份文件在这里读到 None。docstring 当时
    已写「与 hook 同口径」，但口径靠人手对齐＝没有口径。
    """
    ttl = lp.latest_titles(root)

    def fmt(n, pre):
        return None if n is None else pre + str(n)

    return {"L": fmt(ttl.get("L"), "R"), "A": fmt(ttl.get("A"), "R"),
            "JR": fmt(ttl.get("JR"), "JR-")}


def _trace_counts(project):
    p = Path(project) / ".workbuddy" / "cognition-hook-trace.jsonl"
    counts = {"UserPromptSubmit": 0, "Stop": 0, "DELIVERED": 0,
              "AUTONOMOUS_CANDIDATE": 0, "unknown": 0}
    if not p.exists():
        return counts
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            ev = rec.get("event")
            if ev in counts:
                counts[ev] += 1
    except Exception:
        pass
    return counts


def _correction_frequency(root):
    """AΩ 判据量代理：从 growth-ledger 的 R 类失败回流条目统计
    「同类纠正主题」跨轮复发次数（如 复述/状态/清单/自证 等词族）。

    诚实边界：这是文本代理，不是"外部纠正"真值；机器只报频率与趋势，
    是否同一类纠正属 MANUAL/JR 裁定。频率不下降即 AΩ 未达，不造假达标。
    """
    p = lp.resolve(root, "growth-ledger.md")
    try:
        txt = p.read_text(encoding="utf-8")
    except Exception:
        # 机制修复：不可用分支须与可用分支同 schema。原返回缺 trend/recent_ge_95/
        # prior_80_94/equal_window，三个消费者(cognition_gate/gap_probe/main)读
        # ["trend"] 直接 KeyError 崩——台账缺失本应 fail-closed 报"不可判"，
        # 不是让健康监测器自己挂掉。补齐全键 + trend=INSUFFICIENT_BASELINE(不可判，
        # 非 DOWN，不造假达标)，history 观测键给 0 并显式标 available=False。
        return {"available": False, "families": {}, "recent": 0, "prior": 0,
                "recent_ge_95": 0, "prior_80_94": 0, "prior_covered": False,
                "equal_window": {"width": 0, "recent": 0, "prior": 0,
                                 "recent_range": [], "prior_range": [], "covered": False},
                "trend": "INSUFFICIENT_BASELINE",
                "note": "账本不可读→趋势不可判(非 DOWN)，fail-closed 不造假达标"}
    families = {
        "复述/权威源": ("复述", "权威源", "M-05", "漂移"),
        "状态/台账": ("假状态", "状态", "台账", "同步"),
        "清单/不变量": ("清单", "不变量", "打勾", "覆盖"),
        "自证/独立校验": ("自证", "独立校验", "verifier"),
        "回流/产生层": ("回流", "产生层", "复验"),
    }
    hits = {k: [] for k in families}
    seen_rounds = []          # R133：台账实际覆盖的轮次（不只是命中轮次）
    for m in re.finditer(r"^##\s*R(\d+)[^\n]*\n(.*?)(?=^##\s|\Z)", txt, re.M | re.S):
        rnd, body = int(m.group(1)), m.group(2)
        seen_rounds.append(rnd)
        rseg = re.search(r"\*\*R [^*]*\*\*[：:]?(.{0,600})", body, re.S)
        seg = rseg.group(1) if rseg else body[:600]
        for fam, words in families.items():
            if any(w in seg for w in words):
                hits[fam].append(rnd)
    count = {k: len(v) for k, v in hits.items()}
    rounds = sorted({r for v in hits.values() for r in v})
    recent = sum(1 for v in hits.values() for r in v if r >= 95)
    prior = sum(1 for v in hits.values() for r in v if 80 <= r < 95)
    # R133：prior=0 有两种含义，必须分开——
    #   (a) 80–94 轮在台账里、同类纠正恰好为 0 → 这是**真实的零**，可判趋势（prior 为 0
    #       时 recent<prior 永不成立，故判 NOT_DOWN 是正确的告警，不是缺基线）；
    #   (b) 80–94 轮不在台账里（轮转迁走 / 从未记录）→ **未观测**，不可判。
    # 原实现把两者都判成 INSUFFICIENT_BASELINE，于是"纠正变多"被静默成"基线不足"——
    # 与 G5 修的那条"null 压成 0"是同一个根，只是方向相反（这次是 0 被当成 null）。
    prior_covered = any(80 <= r < 95 for r in seen_rounds)

    # R211 第一性修复：等长窗口比较。旧实现的 recent 覆盖 R95–今（实测 112 轮），
    # prior 只覆盖 R80–94（实测台账里只有 92/93/94 三轮有记录），拿 112 轮的累计量
    # 跟 15 轮窗口的累计量直接比大小，窗口长度差 7 倍——NOT_DOWN 是判据结构的必然
    # 产物，不是"纠正真的没下降"。量纲不对齐（S/V 错配同族）。
    # 修法：滑动等长窗口 W，recent_w = 最近 W 轮的纠正数，prior_w = 其前 W 轮，
    # 两个窗口轮数相同 ⇒ 可直接比。W 由可见轮次跨度决定，默认 15（与旧 prior 口径
    # 的名义宽度一致），跨度不足 2W 时取 span//2，仍不足则报基线不足。
    W = 15
    span = (max(seen_rounds) - min(seen_rounds) + 1) if seen_rounds else 0
    if span < 2 * W:
        W = span // 2
    top = max(seen_rounds) if seen_rounds else 0
    recent_w = sum(1 for v in hits.values() for r in v if top - W < r <= top)
    prior_w = sum(1 for v in hits.values() for r in v if top - 2 * W < r <= top - W)
    # 等长窗口是否可判：较早窗口的起点须落在台账覆盖范围（首个 R 段落）之后。
    # 台账轮次未必连续（R42..R210，中间有缺号），故起点 >= 首轮-W 即视为覆盖。
    win_covered = W >= 3 and bool(seen_rounds) and (top - 2 * W >= min(seen_rounds) - W)
    if win_covered:
        trend = "DOWN" if recent_w < prior_w else "NOT_DOWN"
    elif prior_covered:
        # 等长窗口不可判但旧 prior 口径可判：保守沿用旧口径，不造假达标。
        trend = "DOWN" if recent < prior else "NOT_DOWN"
    else:
        trend = "INSUFFICIENT_BASELINE"
    return {
        "available": True,
        "families": count,
        "family_rounds": {k: sorted(set(v)) for k, v in hits.items()},
        "recent_ge_95": recent,
        "prior_80_94": prior,
        "prior_covered": prior_covered,
        "equal_window": {"width": W, "recent": recent_w, "prior": prior_w,
                         "recent_range": [top - W + 1, top],
                         "prior_range": [top - 2 * W + 1, top - W],
                         "covered": win_covered},
        "trend": trend,
        "note": "外部纠正频率文本代理；同类判定属 MANUAL/JR，机器不代判。"
                "R211：trend 改由等长滚动窗口 W 判定（recent_w vs prior_w），"
                "不再拿 112 轮累计量比 15 轮累计量；原 recent_ge_95/prior_80_94 "
                "保留为累计观测，不参与判趋势。窗口不可判时回退旧口径，不造假达标",
    }


def _autonomous_ledger_marks(skill):
    """R101：统计三本账本中显式标注 autonomous 的条目数。

    严格口径：只认 `AUTONOMOUS:` 显式标记（自主触发且无外部 prompt 要求），
    不把普通 N/M/D/C/R 条目误计为自主成长——否则等于把「有台账」当「已自律」。
    """
    n = 0
    for book in ("growth-ledger.md", "audit-log.md", "joint-reviews.md"):
        try:
            txt = lp.resolve(skill, book).read_text(encoding="utf-8")
        except Exception:
            continue
        n += len(re.findall(r"AUTONOMOUS\s*:", txt, re.I))
    return n


def audit(project, skill):
    project, skill = Path(project), Path(skill)
    state = _read_json(project / ".workbuddy" / "cognition-hook-state.json")
    trace = _trace_counts(project)
    titles = _ledger_titles(skill)
    skill_state = _read_json(skill / ".workbuddy" / "cognition-hook-state.json")
    corr = _correction_frequency(skill)

    # 三层对账
    trigger_ok = trace["UserPromptSubmit"] > 0 and trace["Stop"] > 0
    delivery_ok = trace["DELIVERED"] > 0
    consumption_ok = bool(state.get("effective_turns", 0) > 0) and all(titles.values())
    # 同步判据只用可复算事实：state 有真实时间戳 + 三本权威账本标题齐全。
    # 不硬编码日期阈值——否则随时间推移会把"曾同步"误报为"当前同步"（造假达标）。
    sync_ok = all(titles.values()) and bool(state.get("last_prompt"))

    # R101 授权启用：S3 判据从「读 state 布尔（自证）」升级为跨源对账。
    # 三源缺一不可：①trace 自主候选事件（宿主侧观测）；②台账 R 条目显式
    # 自主成长声明（产生层登记）；③AΩ 频率趋势 DOWN（独立结果量）。
    # state.autonomous_growth 布尔仅作提示，永不单独判 S3——那是自证塌缩。
    auton_events = trace["AUTONOMOUS_CANDIDATE"]
    auton_ledger = _autonomous_ledger_marks(skill)
    auton_enabled = bool(state.get("autonomous_growth_enabled"))
    auton_claim = bool(state.get("autonomous_growth"))  # 自述，不采信单独
    # R210：mechanism_enabled 原本只被报告、不被消费——于是机制未授权时仍可能
    # 被读成 S3（三源齐但开关关）。开关是第四道闸：未授权即不得判自主档，
    # 这是 fail-closed，不是再补一条自证。
    s3_cross_ok = bool(auton_events > 0 and auton_ledger > 0
                       and corr["trend"] == "DOWN" and auton_enabled)
    level_evidence = {
        "S0_passive": "SKILL.md 自承被动文档（既有审视报告 §2.4）",
        "S1_trigger": trigger_ok,
        "S2_delivery_and_consumption": bool(trigger_ok and delivery_ok and consumption_ok and sync_ok),
        "S3_autonomous_cross_source": s3_cross_ok,
        "S3_sources": {
            "trace_autonomous_candidates": auton_events,
            "ledger_autonomous_marks": auton_ledger,
            "correction_trend": corr["trend"],
            "mechanism_enabled": auton_enabled,
            "self_claim_not_trusted": auton_claim,
        },
    }
    # 取得分档：只认最高有证据档；三源缺一即钉 S2。
    level = "S0"
    if trigger_ok:
        level = "S1"
    if trigger_ok and delivery_ok and consumption_ok and sync_ok:
        level = "S2"
    if s3_cross_ok:
        level = "S3"

    return {
        "schema": "self-awareness-evidence-v1",
        "authority": "bidsale/docs/ops/认知插件闭环与自觉性审视-v1.0.md §2.4 + references/41 §二",
        "project": str(project),
        "skill": str(skill),
        "state": {
            "turns": state.get("turns"),
            "effective_turns": state.get("effective_turns"),
            "last_prompt": state.get("last_prompt"),
            "skill_state_turns": skill_state.get("turns"),
            "dual_state_divergence": (state.get("turns") != skill_state.get("turns")),
        },
        "trace": trace,
        "ledger_titles": titles,
        "three_layers": {
            "trigger": trigger_ok, "delivery": delivery_ok,
            "consumption": consumption_ok, "sync": sync_ok,
        },
        "correction_frequency": corr,
        "level_evidence": level_evidence,
        "level_machine_read": level,
        "boundary": "机器只读证据不代判档位；R101 授权启用的是机制（三源对账能力），"
                    "非宣告 S3；S3 须 trace自主候选>0 且 台账AUTONOMOUS标记>0 且 频率DOWN，缺一不达",
    }


def selftest():
    """负例自证：账本缺失时故障不崩、schema 齐全、trend 不可判且非 DOWN。
    质量管理体系本身须能被证伪——健康监测器自己挂掉是最隐蔽的 fail-open。"""
    import tempfile
    checks = {}
    with tempfile.TemporaryDirectory() as td:
        # 账本不存在（skill 目录为空）→ 不可用分支
        r = _correction_frequency(Path(td))
        checks["N1_缺账本不崩"] = (r.get("available") is False)
        checks["N2_schema齐全"] = all(k in r for k in
                                    ("trend", "recent_ge_95", "prior_80_94", "equal_window"))
        checks["N3_不可判非DOWN"] = (r.get("trend") == "INSUFFICIENT_BASELINE")
        # 全链：audit 在账本缺失时也要能产出完整报告（原在此 KeyError 崩）
        try:
            d = audit(Path(td), Path(td))
            checks["N4_audit全链不崩"] = ("trend" in d.get("correction_frequency", {}))
        except Exception:
            checks["N4_audit全链不崩"] = False
    # 正例：真实账本可用时 trend 是可判枚举之一（非恒假）。
    # 机制修复 H1：原写死宿主绝对路径作位置起点——换宿主即失效且失效形态
    # 与"机制未实现"不可区分。改用 ledger_paths 解析层（与 produce 侧同源），
    # 由 STATE_ROOT 可注入；解析不到则显式标 UNRESOLVED，不造假 P1 通过。
    import os
    root = Path(os.environ.get("WB_COGNITION_STATE_ROOT", "")) if os.environ.get(
        "WB_COGNITION_STATE_ROOT") else None
    if root is None:
        try:
            _here = Path(__file__).resolve().parent
            _resolved = lp.resolve(_here.parent, "growth-ledger.md")
            if _resolved and _resolved.exists():
                root = _here.parent
        except Exception:
            root = None
    if root is None:
        checks["P1_真实账本可读"] = "SKIP_UNRESOLVED"  # 未定位≠缺件；显式不可判
    else:
        real = _correction_frequency(root)
        checks["P1_真实账本可读"] = (real.get("available") is True and
                                    real.get("trend") in
                                    ("DOWN", "NOT_DOWN", "INSUFFICIENT_BASELINE"))
    # skip 态不冒充通过也不冒充失败：pass 只对布尔项负责，skip 显式回报
    boolean_vals = [v for v in checks.values() if isinstance(v, bool)]
    return {"checks": checks, "pass": all(boolean_vals) and len(boolean_vals) >= 4,
            "skipped": [k for k, v in checks.items() if isinstance(v, str)]}


def main():
    ap = argparse.ArgumentParser(description="认知自觉性取证器（R100）")
    ap.add_argument("--project", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--json", dest="json_out")
    ap.add_argument("--selftest", action="store_true", help="负例自证：账本缺失不崩+schema齐全")
    a = ap.parse_args()
    if a.selftest:
        r = selftest()
        for k, v in r["checks"].items():
            tag = "[SKIP] " if isinstance(v, str) else ("[PASS] " if v else "[FAIL] ")
            print(tag + k + ((" :: " + v) if isinstance(v, str) else ""))
        nb = sum(1 for v in r["checks"].values() if isinstance(v, bool))
        npass = sum(1 for v in r["checks"].values() if v is True)
        print("SUMMARY: %d/%d passed, %d skipped" % (
            npass, nb, len(r.get("skipped", []))))
        return 0 if r["pass"] else 1
    d = audit(a.project, a.skill)
    if a.json_out:
        Path(a.json_out).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    print("自觉性机读档位:", d["level_machine_read"],
          "| 三层:", d["three_layers"],
          "| 纠正频率趋势:", d["correction_frequency"]["trend"])
    print("台账标题:", d["ledger_titles"], "| 双源分离:", d["state"]["dual_state_divergence"])
    print("边界:", d["boundary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
