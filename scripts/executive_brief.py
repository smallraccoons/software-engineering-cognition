#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""executive_brief · R373 P5 一屏总情简报（S4 的最小可用投影）。

从方向契约、判断案卷、成长飞轮 v2、飞轮读数派生；不另造平行真相源、不写战略叙事当事实。
一屏回答：追什么结果/主攻什么→主约束与变化→在押判断/待预测→注意力计划/WIP→护栏。
源变化而简报陈旧 ERROR；fresh 安装尚无方向/运行态时只 WARN，不阻断 bootstrap。
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
default_root = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import direction_contract as dc
import judgment_docket as jd
import attention_ledger as al
import attention_telemetry as at

state_rel = "archive/.executive-brief.json"


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def _load(root, rel, default=None):
    try:
        return json.loads((Path(root) / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _telemetry_projection(tel):
    """AT 快照 → 简报消费的稳定成本投影（不含易变 captured_at/session file）。"""
    rounds = [{"round": k, "turn": v.get("turn"), "status": v.get("status"),
               "wall_seconds": v.get("wall_seconds"), "assistant_messages": v.get("assistant_messages"),
               "input_tokens_uncached": v.get("input_tokens_uncached"), "output_tokens": v.get("output_tokens"),
               "cache_read_tokens": v.get("cache_read_tokens"), "cache_write_tokens": v.get("cache_write_tokens"),
               "total_observed_tokens": v.get("total_observed_tokens")}
              for k, v in (tel.get("round_costs") or {}).items()]
    return {"rounds": rounds, "roi_status": tel.get("roi_status"), "unit": tel.get("unit")}


def _body(root):
    direction = dc.load(root)
    docket = jd.load(root)
    growth = _load(root, "archive/.growth-loop.json", {}) or {}
    fly = _load(root, "archive/.flywheel.json", {}) or {}
    js = jd.summary(docket)
    sched = growth.get("schedule") or []
    queued = [{"mode": s.get("mode"), "bucket": s.get("bucket"), "priority": s.get("priority"),
               "owner": s.get("owner"), "due": s.get("due"), "title": s.get("title"),
               "recommendation": s.get("recommendation")}
              for s in sched[:8]]
    # R379：简报不再只列案卷摘要——补齐待决预测原文、kill条件、反方/失败方式、各预测类型与到期待办，
    # 让“一屏”能用于复核而不是复制方向输入；字段全部来自案卷/成长队列真相源，不另造叙事。
    cases = [{"id": c.get("id"), "question": c.get("question"), "status": c.get("status"),
              "owner": c.get("owner"), "review_at": (c.get("triggers") or {}).get("review_at"),
              "recommendation": c.get("recommendation"),
              "chosen_option": (c.get("decision") or {}).get("chosen_option"),
              "decided_by": (c.get("decision") or {}).get("decided_by"),
              "confidence": (c.get("decision") or {}).get("confidence"),
              "review_verdict": (c.get("review") or {}).get("verdict"),
              "review_at_round": (c.get("review") or {}).get("at_round"),
              "next_review_at": (c.get("review") or {}).get("next_review_at"),
              "lesson": c.get("lesson") or "",
              "closure_reason": (c.get("closure") or {}).get("reason") or "",
              "closure_at_round": (c.get("closure") or {}).get("at_round") or "",
              "closure_of_status": (c.get("closure") or {}).get("of_status") or "",
              "kill_criteria": (c.get("triggers") or {}).get("kill_criteria") or [],
              "strongest_counterargument": (c.get("red_team") or {}).get("strongest_counterargument") or "",
              "failure_mode": (c.get("red_team") or {}).get("failure_mode") or "",
              "assumptions": [{"id": a.get("id"), "status": a.get("status"), "text": a.get("text"),
                               "confidence": a.get("confidence")} for a in c.get("assumptions") or []],
              "pending_predictions": [p for p in c.get("predictions") or [] if not isinstance(p.get("outcome"), dict)],
              "predictions": [{"id": p.get("id"), "kind": p.get("kind"), "calibration_role": p.get("calibration_role"),
                               "calibration_eligible": p.get("calibration_eligible"),
                               "statement": p.get("statement"), "probability": p.get("probability"),
                               "lower": p.get("lower"), "upper": p.get("upper"),
                               "resolution_at": p.get("resolution_at"),
                               "resolution_rule": (p.get("resolution_spec") or {}).get("rule"),
                               "resolved": isinstance(p.get("outcome"), dict)} for p in c.get("predictions") or []]}
             for c in docket.get("cases") or []]
    pending = [{"case_id": c.get("id"), "id": p.get("id"), "kind": p.get("kind"), "probability": p.get("probability"),
                "statement": p.get("statement"), "resolution_at": p.get("resolution_at"),
                "resolution_rule": (p.get("resolution_spec") or {}).get("rule")}
               for c in docket.get("cases") or [] for p in c.get("predictions") or []
               if not isinstance(p.get("outcome"), dict) and p.get("calibration_role") == "calibration"]
    # R379：真实成本向量进简报投影（此前 AT 只在独立快照，简报不消费）。只取快照稳定字段，不带易变 captured_at。
    tel = _load(root, "archive/.attention-telemetry.json", {}) or {}
    tproj = _telemetry_projection(tel) if tel else {"rounds": [], "roi_status": None, "unit": None}
    telemetry = {"available": bool(tel), "rounds": tproj["rounds"],
                 "roi_status": tel.get("roi_status"), "unit": tel.get("unit"),
                 "note": "实测逐轮usage/墙钟，仅成本向量非货币非ROI；rounds为快照，R当前轮可能in_progress；不混入易变会话元数据（session/captured_at）以保哈希稳定；session等见AT快照。"}
    telemetry_hash = _digest(tproj) if tel else ""
    ca = direction.get("current_assessment") or {}
    return {
        "version": "R380-P5-pilot-closed",
        "mission": direction.get("mission"),
        "authority": direction.get("authority"),
        "direction_status": direction.get("status"),
        "horizon": direction.get("horizon"),
        "primary_bet": direction.get("primary_bet"),
        "outcomes": direction.get("outcomes") or [],
        "non_goals": direction.get("non_goals") or [],
        "boundaries": direction.get("boundaries") or [],
        "assessment": {"as_of": ca.get("as_of"), "current_constraint": ca.get("current_constraint"),
                       "observed_changes": ca.get("observed_changes") or [],
                       "latest_change": (ca.get("observed_changes") or [""])[-1],
                       "hypothesis_status": ca.get("hypothesis_status")},
        "judgments": {"summary": js, "cases": cases, "pending_calibration_predictions": pending},
        "default_closures": [{"case_id": x.get("case_id"), "basis": x.get("basis"),
                              "decided_by": x.get("decided_by"), "authorization": x.get("user_authorization_ref")}
                             for x in js.get("closures") or [] if x.get("basis") == "default_under_uncertainty"],
        "attention": {"n_gaps": (growth.get("summary") or {}).get("n_gaps", 0),
                      "by_mode": (growth.get("summary") or {}).get("by_mode") or {},
                      "by_bucket": (growth.get("summary") or {}).get("by_bucket") or {},
                      "wip": growth.get("wip") or {}, "queue": queued,
                      "actual": al.summary(root),
                      "comparison_boundary": "计划/gap视图=当前成长队列快照（单位gap）；实际=历史累计work_item粗账（单位工作项，非工时/成本/ROI）。两者宇宙不同，不可直接计算份额偏差或ROI。",
                      "rule": (growth.get("protocol") or {}).get("attention_rule")},
        "calibration": {"n_predictions": js["n_predictions"], "n_calibratable": js["n_calibratable"],
                        "n_noncalibration_prob": js["n_noncalibration_prob"], "noncalibration": js["noncalibration"],
                        "unresolved": js["unresolved"], "resolved": js.get("resolved") or [],
                        "n_resolved": js["n_resolved"], "n_unresolved": js["n_unresolved"], "mean_brier": js["mean_brier"],
                        "n_intervals": js["n_intervals"], "n_intervals_resolved": js["n_intervals_resolved"],
                        "interval_coverage": js["interval_coverage"], "n_qualitative": js["n_qualitative"],
                        "n_qualitative_reviewed": js["n_qualitative_reviewed"], "note": js["brier_note"]},
        "maintenance_signals": {"turn_rate": fly.get("turn_rate"), "reuse_gain": fly.get("reuse_gain"),
                                "n_born_win": fly.get("n_born_win"), "n_slip": fly.get("n_slip")},
        "telemetry": telemetry, "telemetry_hash": telemetry_hash,
    }


def derive(root=None):
    root = Path(root or default_root)
    b = _body(root)
    out = dict(b)
    out["schema"] = 1
    out["role"] = "derived"
    out["generated_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    out["src_hash"] = _digest(b)
    out["note"] = "总情简报是方向/案卷/成长队列的只读投影，不是新真相源；不用于替代证据或确定性门禁。"
    return out


def render_text(d):
    L = []
    L.append("总情简报 %s｜方向[%s]｜主攻：%s" % (d.get("version"), d.get("direction_status"), str(d.get("primary_bet") or "")[:92]))
    L.append("使命：" + str(d.get("mission") or ""))
    L.append("要的结果：" + "；".join("%s %s" % (o.get("id"), o.get("name")) for o in d.get("outcomes") or []))
    a = d.get("assessment") or {}
    L.append("当前主约束（假设，%s）：%s" % (a.get("as_of"), a.get("current_constraint")))
    if a.get("latest_change"):
        L.append("本轮增量（%s）：%s" % (a.get("as_of"), str(a.get("latest_change"))[:260]))
    for x in (a.get("observed_changes") or [])[:-1]:
        L.append("  历史变化：" + str(x)[:160])
    L.append("不做/非目标：" + "；".join(str(x).rstrip("。；;") for x in (d.get("non_goals") or [])[:3]))
    js = d.get("judgments") or {}
    s = js.get("summary") or {}
    L.append("在押判断：案卷%d｜已决%d｜已复盘%d｜已关闭%d｜待用户决%d｜概率总数%d（可校准%d，已结算%d/待到期%d；过程/护栏非校准%d）｜平均Brier=%s｜区间%d(覆盖%s)｜定性%d(复盘%d)" %
             (s.get("n_cases", 0), s.get("by_status", {}).get("decided", 0), s.get("by_status", {}).get("reviewed", 0), s.get("n_closed", 0), s.get("n_awaiting_decision", 0),
              s.get("n_predictions", 0), s.get("n_calibratable", 0), s.get("n_resolved", 0), s.get("n_unresolved", 0),
              s.get("n_noncalibration_prob", 0), s.get("mean_brier"), s.get("n_intervals", 0), s.get("interval_coverage"), s.get("n_qualitative", 0), s.get("n_qualitative_reviewed", 0)))
    for rv in (d.get("calibration") or {}).get("resolved") or []:
        L.append("  已结算校准 %s p=%s → %s Brier=%.4f @%s：%s" % (rv.get("id"), rv.get("probability"), rv.get("binary"),
                 rv.get("brier", 0.0), rv.get("observed_at"), str(rv.get("statement") or "")[:100]))
    for u in s.get("unresolved") or []:
        L.append("  可校准待到期 %s p=%s @%s：%s" % (u.get("id"), u.get("probability"), u.get("resolution_at"), str(u.get("statement") or "")[:110]))
    for nc in s.get("noncalibration") or []:
        L.append("  非校准(%s) %s：只作过程/护栏观测，不进Brier" % (nc.get("role"), nc.get("id")))
    for cl in d.get("default_closures") or []:
        L.append("  默认收束（非用户实选）%s basis=%s 授权=%s——须重开证据，不计校准" % (cl.get("case_id"), cl.get("basis"), str(cl.get("authorization") or "")[:50]))
    for c in js.get("cases") or []:
        if c.get("status") == "closed":
            tail = "｜已关闭 @%s（原%s）：%s" % (c.get("closure_at_round"), c.get("closure_of_status"), str(c.get("closure_reason") or "")[:140])
        elif c.get("status") == "reviewed":
            tail = "｜复盘=%s @%s 下次=%s｜lesson：%s" % (c.get("review_verdict"), c.get("review_at_round"),
                                                     c.get("next_review_at"), str(c.get("lesson") or "")[:110])
        elif c.get("status") == "decided":
            tail = "｜已决=%s by=%s conf=%s" % (c.get("chosen_option"), c.get("decided_by"), c.get("confidence"))
        else:
            tail = ("｜推荐：" + str(c.get("recommendation") or "")[:100]) if c.get("recommendation") else ""
        L.append("  %s [%s owner=%s 复看%s] %s%s" % (c.get("id"), c.get("status"), c.get("owner"), c.get("review_at"),
                                                 str(c.get("question") or "")[:80], tail))
        for kc in (c.get("kill_criteria") or [])[:3]:
            L.append("    kill条件：" + str(kc)[:130])
        if c.get("strongest_counterargument"):
            L.append("    最强反方：" + str(c.get("strongest_counterargument"))[:120])
        if c.get("failure_mode"):
            L.append("    失败方式：" + str(c.get("failure_mode"))[:120])
        for p in (c.get("pending_predictions") or [])[:6]:
            L.append("    待决预测 %s [%s role=%s] p=%s 到期%s：%s" % (p.get("id"), p.get("kind"), p.get("calibration_role"),
                     p.get("probability"), p.get("resolution_at"), str(p.get("statement") or "")[:110]))
            if p.get("resolution_spec"):
                L.append("      口径：" + str((p.get("resolution_spec") or {}).get("rule") or "")[:130])
    pc = (d.get("judgments") or {}).get("pending_calibration_predictions") or []
    if pc:
        L.append("可校准待决预测原文（共%d）：" % len(pc))
        for p in pc:
            L.append("  %s/%s p=%s @%s：%s" % (p.get("case_id"), p.get("id"), p.get("probability"), p.get("resolution_at"), str(p.get("statement") or "")[:110]))
            if p.get("resolution_rule"):
                L.append("    口径：" + str(p.get("resolution_rule"))[:140])
    at = d.get("attention") or {}
    act = at.get("actual") or {}
    L.append("注意力·缺口调度视图（当前队列，单位gap）：缺口%d｜模式%s｜桶%s｜WIP %s（已决监测%s）" %
             (at.get("n_gaps", 0), at.get("by_mode"), at.get("by_bucket"), (at.get("wip") or {}).get("active"), (at.get("wip") or {}).get("monitoring_decided")))
    L.append("  单位边界：" + str(at.get("comparison_boundary") or ""))
    L.append("注意力·历史实际粗账（累计work_item，非工时/token/ROI，与上方gap不同单位不可直接比份额）：项%s｜桶%s｜模式%s｜明确延后%d｜在制探索%s｜有效状态%s" %
             (act.get("n_entries"), act.get("by_bucket"), act.get("by_mode"), act.get("n_deferred", 0), act.get("active_explore"), act.get("by_status")))
    for q in at.get("queue") or []:
        L.append("  [%s/%s %s owner=%s] %s" % (q.get("mode"), q.get("bucket"), q.get("priority"), q.get("owner"), str(q.get("title") or "")[:95]))
    for p in at.get("wip", {}).get("monitoring_past_due") or []:
        L.append("  已决监测到期未复盘：%s @%s（禁止僵尸监测）" % (p.get("case_id"), p.get("review_at")))
    tel = d.get("telemetry") or {}
    if tel.get("available"):
        L.append("真实成本遥测（逐轮usage/墙钟，非货币非ROI；roi=%s）：" % tel.get("roi_status"))
        for r in (tel.get("rounds") or [])[-6:]:
            L.append("  %s turn=%s [%s] %ss/msg%s：in=%s out=%s cache读=%s cache写=%s 总观测=%s" % (
                r.get("round"), r.get("turn"), r.get("status"), r.get("wall_seconds"), r.get("assistant_messages"),
                r.get("input_tokens_uncached"), r.get("output_tokens"), r.get("cache_read_tokens"),
                r.get("cache_write_tokens"), r.get("total_observed_tokens")))
    else:
        L.append("真实成本遥测：快照不可用（缺失不等于零成本）")
    ms = d.get("maintenance_signals") or {}
    L.append("护栏/维护：边界见方向契约；飞轮 turn=%s reuse=%s(分母%s) slip=%s——仅结构读数，不当判断疗效。" %
             (ms.get("turn_rate"), ms.get("reuse_gain"), ms.get("n_born_win"), ms.get("n_slip")))
    L.append("复核边界：成本遥测已投影进本简报（rounds/roi_status），但 AT 独立快照仍为成本真相源；主哈希不混入易变会话字段，telemetry_hash 单独标识遥测投影；预测未到期保持pending，到期/复盘由 judgment_docket 探针上报。")
    return "\n".join(L)


def write(root=None):
    d = derive(root)
    p = Path(root or default_root) / state_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    root = Path(root or default_root)
    direction = dc.load(root)
    if not direction and not (root / state_rel).is_file():
        warnings.append("总情简报/方向契约未生成（fresh运行态）：按 R373 定义方向后运行 "
                        "executive_brief.py --write --root <状态根>（收据归属＝状态根，裸写落引擎根面板读不到）")
        rows.append({"item": "EB", "level": "人工方向投影", "doc": "未生成", "guard": "WARN（fresh）；成熟仓陈旧/无效 ERROR", "note": "P5方向/总情简报尚未建立"})
        return errors, warnings, rows
    de, dw = dc.validate(direction)
    doc = jd.load(root)
    je, jw = jd.validate(doc)
    errors.extend("方向契约：" + x for x in de)
    errors.extend("判断案卷：" + x for x in je)
    errors.extend("注意力实账：" + x for x in al.validate_ledger(root))
    te, tr = at.check(root)
    errors.extend("注意力遥测：" + x for x in te); rows.extend(tr)
    okt, _rt = at.selftest()
    if not okt:
        errors.append("注意力遥测自证退化")
    warnings.extend(dw); warnings.extend(jw)
    try:
        stored = json.loads((root / state_rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = None
        errors.append("总情简报缺失：python scripts/executive_brief.py --write --root <状态根>")
    if stored is not None and stored.get("src_hash") != _digest(_body(root)):
        errors.append("总情简报陈旧：src_hash≠方向/案卷/成长队列/飞轮现行投影（--write --root <状态根> 重算）")
    ok1, r1 = dc.selftest(); ok2, r2 = jd.selftest(); ok3, r3 = al.selftest()
    if not ok1: errors.append("方向契约自证退化")
    if not ok2: errors.append("判断案卷自证退化")
    if not ok3: errors.append("注意力实账自证退化")
    js = jd.summary(doc)
    if js.get("n_resolved") == 0 and js.get("mean_brier") is not None:
        errors.append("预测校准口径错误：无已结算预测却报告Brier均值")
    if js.get("n_resolved", 0) > 0:
        vals = [r.get("brier") for r in js.get("resolved") or []]
        if not vals or js.get("mean_brier") != round(sum(vals) / len(vals), 6):
            errors.append("预测校准口径错误：均值Brier与已结算预测单条原始分不一致")
    # R379：简报必须真实消费四类信息——待决预测原文、kill条件/反方、轮次增量、真实遥测；缺任一即陈旧/退化 ERROR，
    # 防止“一屏简报”退回复制方向输入或与遥测脱节（源存在时不得空口）。
    if stored is not None:
        sj = (stored.get("judgments") or {})
        cases_s = sj.get("cases") or []
        if any(not (c.get("kill_criteria") or []) or not (c.get("strongest_counterargument") or "") for c in cases_s):
            errors.append("总情简报缺案卷kill条件/最强反方（不得只列摘要）")
        if js.get("n_unresolved", 0) > 0 and not sj.get("pending_calibration_predictions"):
            errors.append("总情简报缺待决预测原文（pending_calibration_predictions为空）")
        if not [x for x in (stored.get("assessment") or {}).get("observed_changes") or []] or not str((stored.get("assessment") or {}).get("latest_change") or "").strip():
            errors.append("总情简报缺轮次增量 observed_changes/latest_change")
        if not (stored.get("attention") or {}).get("comparison_boundary"):
            errors.append("总情简报缺gap与work_item不可比边界说明")
        tel_live = _load(root, "archive/.attention-telemetry.json", {}) or {}
        stel = stored.get("telemetry") or {}
        if tel_live and (not stel.get("available") or not stel.get("rounds")):
            errors.append("总情简报未消费真实遥测（telemetry.rounds为空）")
        live_tel_hash = _digest(_telemetry_projection(tel_live)) if tel_live else ""
        if live_tel_hash != stored.get("telemetry_hash"):
            errors.append("总情简报遥测投影陈旧：telemetry_hash≠AT快照现行成本向量（--write --root <状态根> 重算）")
        # 若项目有遥测而无 growth-loop/AT 对应轮，可能是陈旧；只是提醒，不误红。
        if tel_live and not (stel.get("rounds") or []):
            errors.append("总情简报遥测rounds为空（有AT快照却无投影）")
    rows.append({"item": "EB", "level": "人工方向投影", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（方向/案卷结构无效、简报陈旧/校准口径错、自证退化）；fresh缺失只WARN",
                 "note": "总情简报：方向%s｜主攻%s｜案卷%d(已决%d/待决%d)｜预测%d(已结算%d)｜成长缺口%d" %
                         (direction.get("status", "?"), str(direction.get("primary_bet") or "")[:28],
                          js["n_cases"], js["by_status"].get("decided", 0), js["n_awaiting_decision"],
                          js["n_predictions"], js["n_resolved"], (_load(root, "archive/.growth-loop.json", {}) or {}).get("summary", {}).get("n_gaps", 0))})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser(description="R373 P5 一屏总情简报")
    ap.add_argument("--root", default=str(default_root)); ap.add_argument("--write", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    d = write(a.root) if a.write else derive(a.root)
    # R498 写侧落点陷阱提示（非实例·fail-soft 不阻断）：裸 --write 收据落引擎根
    # （default_root=HERE.parent）。单体布局（引擎==状态）无碍；安装态状态根在别处，
    # 面板读状态根 → 引擎根收据永远看不见。引擎根下无方向契约＝安装态陷阱的充分信号。
    if (a.write and str(Path(a.root).resolve()) == str(Path(default_root).resolve())
            and not dc.load(a.root)):
        print("提示：引擎根下未见方向契约——安装态状态根通常在别处；面板读状态根，"
              "请带 --root <状态根> 重跑 executive_brief.py --write（收据归属＝派生源，"
              "引擎根收据面板不可见）。", file=sys.stderr)
    if a.json: print(json.dumps(d, ensure_ascii=False, indent=1))
    else: print(render_text(d))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
