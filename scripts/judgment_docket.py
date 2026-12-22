#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""judgment_docket · R373 判断案卷与轻量预测校准（P5 第一阶段，选择性用于重大判断）。

不是把每个任务写成八股：只有重大/不确定/难逆/价值冲突的判断才立卷（方向契约 WIP≤2）。
字段强制的是“判断质量的最小结构”：备选≥2、假设、反证/红队、可证伪预测、决策权限、复看/kill。
预测评分只在有明确概率且到期有二元结果时计算 Brier；无结果只报 pending，绝不冒充已验证。
"""
from __future__ import annotations
import argparse
import copy
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

state_rel = "archive/.judgment-docket.json"
default_root = Path(__file__).resolve().parent.parent
statuses = {"awaiting_decision", "decided", "reviewed", "dropped", "closed"}
assumption_states = {"untested", "supported", "falsified", "retired"}


def load(root=None):
    try:
        return json.loads((Path(root or default_root) / state_rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(root, doc):
    p = Path(root) / state_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _nonempty_list(v):
    return isinstance(v, list) and any(str(x).strip() for x in v)


def validate(doc):
    errors, warnings = [], []
    if not isinstance(doc, dict) or not isinstance(doc.get("cases"), list):
        return ["判断案卷缺失或 cases 非列表"], []
    cases = doc.get("cases") or []
    ids, pids = set(), set()
    for idx, c in enumerate(cases):
        cid = str((c or {}).get("id") or "") or "case[%d]" % idx
        if not (c or {}).get("id") or cid in ids:
            errors.append("案卷 id 缺失或重复：%s" % cid)
        ids.add(cid)
        for k in ("question", "owner", "created_at", "stakes", "reversibility", "novelty", "uncertainty"):
            if not (c or {}).get(k):
                errors.append("%s 缺 %s" % (cid, k))
        st = (c or {}).get("status")
        if st not in statuses:
            errors.append("%s status 非法：%r" % (cid, st))
        opts = (c or {}).get("options") or []
        if not isinstance(opts, list) or len(opts) < 2:
            errors.append("%s 备选方案少于2（含不做/等待/小实验也算；单方案=假选择）" % cid)
        oids = []
        for i, o in enumerate(opts or []):
            for k in ("id", "label", "description", "pros", "cons"):
                if not o.get(k):
                    errors.append("%s 选项[%d] 缺 %s" % (cid, i, k))
            oids.append(str((o or {}).get("id") or ""))
        if len(oids) != len(set(oids)):
            errors.append("%s 选项 id 重复" % cid)
        ass = (c or {}).get("assumptions") or []
        if not isinstance(ass, list) or len(ass) < 2:
            errors.append("%s 关键假设少于2（至少一个可被现实打脸）" % cid)
        for j, a in enumerate(ass or []):
            if not str((a or {}).get("id") or "").strip() or not str((a or {}).get("text") or "").strip():
                errors.append("%s 假设[%d] 缺 id/text" % (cid, j))
            if (a or {}).get("status") not in assumption_states:
                errors.append("%s 假设[%d] status 非法" % (cid, j))
            conf = (a or {}).get("confidence")
            if conf is not None and (isinstance(conf, bool) or not isinstance(conf, (int, float)) or not 0 <= conf <= 1):
                errors.append("%s 假设[%d] confidence 须在[0,1]" % (cid, j))
        ev = (c or {}).get("evidence") or {}
        if not isinstance(ev, dict) or not isinstance(ev.get("for"), list) or not isinstance(ev.get("against"), list):
            errors.append("%s evidence 缺 for/against 列表（允许空列表，但必须显式）" % cid)
        missing = (c or {}).get("missing_information")
        if not isinstance(missing, list):
            errors.append("%s missing_information 须为列表（允许空但显式未知）" % cid)
        rt = (c or {}).get("red_team")
        if not isinstance(rt, dict) or not all(str(rt.get(k) or "").strip() for k in ("strongest_counterargument", "failure_mode")):
            errors.append("%s red_team 缺 strongest_counterargument/failure_mode" % cid)
        tr = (c or {}).get("triggers") or {}
        if not str(tr.get("review_at") or "").strip():
            errors.append("%s 缺复看日/轮 triggers.review_at" % cid)
        if st in ("decided", "reviewed", "closed"):
            dec = (c or {}).get("decision") or {}
            if dec.get("chosen_option") not in oids or not dec.get("chosen_option"):
                errors.append("%s 决定未指向合法选项" % cid)
            for k in ("rationale", "decided_by", "authority", "date"):
                if not str(dec.get(k) or "").strip():
                    errors.append("%s decision 缺 %s（谁有权/何时/为何）" % (cid, k))
            if (c or {}).get("owner") == "user":
                basis = dec.get("closure_basis")
                if basis not in ("user_confirmation", "default_under_uncertainty"):
                    errors.append("%s 人类owner决定缺 closure_basis（须区分用户确认/不确定默认）" % cid)
                if basis == "default_under_uncertainty" and not str(dec.get("user_authorization_ref") or "").strip():
                    errors.append("%s 默认收束缺 user_authorization_ref（不得冒充用户已选方案）" % cid)
            if not _nonempty_list(tr.get("kill_criteria")):
                errors.append("%s 已决案卷缺 kill_criteria（何时判定错）" % cid)
            if not _nonempty_list((c or {}).get("evidence", {}).get("for")):
                errors.append("%s 已决案卷至少列一条支持证据/理由" % cid)
            if not isinstance(dec.get("confidence"), (int, float)) or isinstance(dec.get("confidence"), bool) or not 0 <= dec.get("confidence", -1) <= 1:
                errors.append("%s decision.confidence 须在[0,1]" % cid)
        for p in (c or {}).get("predictions") or []:
            pid = str((p or {}).get("id") or "")
            if not pid or pid in pids:
                errors.append("%s prediction id 缺失或重复：%s" % (cid, pid))
            pids.add(pid)
            if not str((p or {}).get("statement") or "").strip():
                errors.append("%s 预测缺 statement" % pid)
            if not str((p or {}).get("resolution_at") or "").strip():
                errors.append("%s 预测缺 resolution_at" % pid)
            if "calibration_eligible" in (p or {}) and not isinstance(p.get("calibration_eligible"), bool):
                errors.append("%s calibration_eligible 须为bool" % pid)
            if p.get("calibration_role") not in (None, "calibration", "process_check", "guardrail"):
                errors.append("%s calibration_role 只认 calibration/process_check/guardrail" % pid)
            kind = (p or {}).get("kind")
            # R379 元机制：不得靠沉默成为“可校准”。进 Brier/覆盖的预测须显式声明 calibration
            # 且给出非空的预注册 resolution_spec（口径+证据要求）；缺声明默认只是内部记账，不进分。
            _rs = (p or {}).get("resolution_spec")
            _declared_cal = (p.get("calibration_role") == "calibration" and p.get("calibration_eligible") is True)
            if _declared_cal:
                if not isinstance(_rs, dict) or not all(str(_rs.get(k) or "").strip() for k in ("rule", "evidence_required", "observer")):
                    errors.append("%s 声明为可校准预测须有 resolution_spec.rule/evidence_required/observer（无预注册口径/证据/观察者不进Brier）" % pid)
            if p.get("calibration_eligible") is True and p.get("calibration_role") != "calibration":
                errors.append("%s calibration_eligible=true 须同时声明 calibration_role=calibration" % pid)
            if p.get("calibration_role") == "calibration" and p.get("calibration_eligible") is not True:
                errors.append("%s calibration_role=calibration 须显式 calibration_eligible=true" % pid)
            if kind == "probability":
                pr = (p or {}).get("probability")
                if isinstance(pr, bool) or not isinstance(pr, (int, float)) or not 0 <= pr <= 1:
                    errors.append("%s probability 须在[0,1]" % pid)
            elif kind == "interval":
                lo, hi = (p or {}).get("lower"), (p or {}).get("upper")
                if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lo, hi)) or lo > hi:
                    errors.append("%s interval 须有数值 lower≤upper" % pid)
            elif kind == "qualitative":
                if not _nonempty_list((p or {}).get("scenarios")):
                    errors.append("%s 定性预测须列 scenarios" % pid)
            else:
                errors.append("%s 预测 kind 只认 probability/interval/qualitative" % pid)
            out = (p or {}).get("outcome")
            if out is not None:
                if kind == "probability" and out.get("binary") not in (0, 1):
                    errors.append("%s 已回填概率预测 outcome.binary 须为0/1" % pid)
                if kind == "interval":
                    ov = out.get("observed")
                    if isinstance(ov, bool) or not isinstance(ov, (int, float)):
                        errors.append("%s 已回填区间预测 outcome.observed 须为数值" % pid)
                if kind == "qualitative" and not str(out.get("observed_note") or "").strip():
                    errors.append("%s 已回填定性预测缺 outcome.observed_note" % pid)
                if not str(out.get("observed_at") or "").strip() or not str(out.get("evidence") or "").strip():
                    errors.append("%s 已回填结果缺 observed_at/evidence" % pid)
        if st == "reviewed":
            if not str((c or {}).get("lesson") or "").strip():
                errors.append("%s 已复盘但无 lesson（复盘不能空）" % cid)
            rv = (c or {}).get("review") or {}
            for k in ("at_round", "verdict", "next_review_at"):
                if not str(rv.get(k) or "").strip():
                    errors.append("%s 已复盘 review 缺 %s" % (cid, k))
            if not _nonempty_list(rv.get("evidence")):
                errors.append("%s 已复盘 review 缺证据" % cid)
            for a in ass or []:
                if not str((a or {}).get("review_note") or "").strip():
                    errors.append("%s 假设 %s 复盘缺 review_note" % (cid, (a or {}).get("id")))
        if st == "closed":
            # R380：预注册停止/终止后的封闭终态——必须写清何时/凭何/从何状态关闭，不能静默消失。
            cl = (c or {}).get("closure") or {}
            for k in ("at_round", "reason", "of_status"):
                if not str(cl.get(k) or "").strip():
                    errors.append("%s 已关闭但 closure 缺 %s" % (cid, k))
            if not _nonempty_list(cl.get("evidence")):
                errors.append("%s 已关闭但 closure 缺证据" % cid)
            if not str((c or {}).get("lesson") or "").strip():
                errors.append("%s 已关闭但无 lesson/终止说明" % cid)
    return errors, warnings


def brier(p, y):
    """单条概率预测的 Brier：p∈[0,1], y∈{0,1}，越小越好。"""
    if isinstance(p, bool) or isinstance(y, bool) or not isinstance(p, (int, float)) or y not in (0, 1) or not 0 <= p <= 1:
        raise ValueError("invalid brier input")
    return round((float(p) - float(y)) ** 2, 6)


def summary(doc):
    cases = (doc or {}).get("cases") or []
    preds = [p for c in cases for p in (c.get("predictions") or [])]
    probs = [p for p in preds if p.get("kind") == "probability"]
    # R379：可校准=显式声明 calibration + eligible=true + 非空 resolution_spec；默认沉默不进分。
    def _cal_ok(p):
        rs = p.get("resolution_spec")
        return (p.get("calibration_role") == "calibration" and p.get("calibration_eligible") is True
                and isinstance(rs, dict) and all(str(rs.get(k) or "").strip() for k in ("rule", "evidence_required", "observer")))
    eligible = [p for p in probs if _cal_ok(p)]
    noncal = [p for p in probs if not _cal_ok(p)]
    intervals = [p for p in preds if p.get("kind") == "interval" and _cal_ok(p)]
    quals = [p for p in preds if p.get("kind") == "qualitative"]
    resolved = [p for p in eligible if isinstance(p.get("outcome"), dict)]
    scored = [brier(p["probability"], p["outcome"]["binary"]) for p in resolved]
    iv_res = [p for p in intervals if isinstance(p.get("outcome"), dict)]
    iv_hits = [1 if p["lower"] <= p["outcome"]["observed"] <= p["upper"] else 0 for p in iv_res]
    unresolved = [{"id": p.get("id"), "case_id": c.get("id"), "statement": p.get("statement"),
                   "probability": p.get("probability"), "resolution_at": p.get("resolution_at"),
                   "resolution_spec": p.get("resolution_spec")}
                  for c in cases for p in (c.get("predictions") or [])
                  if p.get("kind") == "probability" and _cal_ok(p) and not isinstance(p.get("outcome"), dict)]
    # R377：已结算的校准预测单列原始分与证据，样本小不排名。
    resolved_rows = []
    for c in cases:
        for p in c.get("predictions") or []:
            if p.get("kind") == "probability" and _cal_ok(p) and isinstance(p.get("outcome"), dict):
                o = p["outcome"]
                resolved_rows.append({"id": p.get("id"), "case_id": c.get("id"), "statement": p.get("statement"),
                                      "probability": p.get("probability"), "binary": o.get("binary"),
                                      "brier": brier(p["probability"], o["binary"]), "observed_at": o.get("observed_at"),
                                      "resolved_round": o.get("resolved_round"), "evidence": o.get("evidence"),
                                      "resolution_spec_rule": p["resolution_spec"]["rule"]})
    by_status = {}
    for c in cases:
        by_status[c.get("status")] = by_status.get(c.get("status"), 0) + 1
    closures = [{"case_id": c.get("id"), "owner": c.get("owner"), "basis": (c.get("decision") or {}).get("closure_basis"),
                 "decided_by": (c.get("decision") or {}).get("decided_by"),
                 "user_authorization_ref": (c.get("decision") or {}).get("user_authorization_ref")}
                for c in cases if c.get("status") in ("decided", "reviewed") and (c.get("decision") or {}).get("closure_basis")]
    return {"n_cases": len(cases), "by_status": by_status,
            "n_major_decided": sum(1 for c in cases if c.get("status") == "decided"),
            "n_reviewed": sum(1 for c in cases if c.get("status") == "reviewed"),
            "n_closed": sum(1 for c in cases if c.get("status") == "closed"),
            "closed_cases": [{"case_id": c.get("id"), **(c.get("closure") or {}),
                              "lesson": c.get("lesson") or ""} for c in cases if c.get("status") == "closed"],
            "reviews": [{"case_id": c.get("id"), **(c.get("review") or {})} for c in cases if c.get("status") in ("reviewed", "closed") and c.get("review")],
            "n_awaiting_decision": sum(1 for c in cases if c.get("status") == "awaiting_decision"),
            "n_default_closures": sum(1 for x in closures if x.get("basis") == "default_under_uncertainty"),
            "closures": closures,
            "n_predictions": len(probs), "n_calibratable": len(eligible), "n_noncalibration_prob": len(noncal),
            "n_resolved": len(resolved), "n_unresolved": len(unresolved),
            "resolved": resolved_rows,
            "noncalibration": [{"id": p.get("id"), "role": p.get("calibration_role"), "why": p.get("noncalibration_why") or "未显式声明为可校准；不入Brier"} for p in noncal],
            "mean_brier": (round(sum(scored) / len(scored), 6) if scored else None),
            "brier_note": "Brier=(p-y)^2，0完美/1最坏；n<5只报原始分与样本数，不排等级、不当能力结论",
            "n_intervals": len(intervals), "n_intervals_resolved": len(iv_res),
            "interval_hits": sum(iv_hits),
            "interval_coverage": (round(sum(iv_hits) / len(iv_hits), 3) if iv_hits else None),
            "interval_note": "区间覆盖率=到期实测值落[lower,upper]的比例；样本少只报命中/总数，不冒充可靠性校准",
            "n_qualitative": len(quals),
            "n_qualitative_reviewed": sum(1 for p in quals if isinstance(p.get("outcome"), dict)),
            "unresolved": unresolved}


def current_round(root):
    try:
        st = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        m = re.match(r"R(\d+)$", str(st.get("round") or ""))
        if m:
            n = int(m.group(1))
        else:
            return 0
    except (OSError, ValueError):
        return 0
    try:
        j = json.loads((Path(root) / "archive" / ".journey-review.json").read_text(encoding="utf-8"))
        import re as _re
        txt = json.dumps(j, ensure_ascii=False)
        # journey 的 at/当前段未必带轮，仅用 state 轮号作保守口径；明确不解析散文当前轮。
    except Exception:
        pass
    return n


def _due(ref, today, rnd):
    s = str(ref or "").strip()
    if re.match(r"^R\d+$", s):
        return rnd > 0 and rnd >= int(s[1:])
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return s <= str(today)
    return False


def due_work(root=None, today=None, rnd=None):
    """到期/待决事项 → 成长队列候选。只报真正到期或需要有权者决定的，不把全部案卷变待办。"""
    root = Path(root or default_root)
    today = str(today or dt.date.today().isoformat())
    rnd = current_round(root) if rnd is None else rnd
    doc = load(root)
    out = []
    for c in doc.get("cases") or []:
        cid = c.get("id")
        tr = c.get("triggers") or {}
        if c.get("status") == "awaiting_decision" and _due(tr.get("review_at"), today, rnd):
            out.append({"kind": "decision_due", "case_id": cid, "review_at": tr.get("review_at"),
                        "question": c.get("question"), "owner": c.get("owner") or "user",
                        "recommendation": c.get("recommendation") or "见案卷选项/反方/触发"})
        if c.get("status") == "decided" and _due(tr.get("review_at"), today, rnd):
            out.append({"kind": "decision_review_due", "case_id": cid, "review_at": tr.get("review_at"),
                        "question": c.get("question"), "owner": "assistant",
                        "recommendation": "对照 decision 的预测/假设与结果，写 lesson 并更新模型/方向"})
        if c.get("status") == "reviewed":
            # R377：复盘过的案卷下次复看也必须再到期提醒，不能写到 next_review_at 就沉底。
            nxt = (c.get("review") or {}).get("next_review_at")
            if _due(nxt, today, rnd):
                out.append({"kind": "decision_rereview_due", "case_id": cid, "review_at": nxt,
                            "question": c.get("question"), "owner": "assistant",
                            "recommendation": "上次复盘后的新假设/结果到期：复看 lesson 是否仍成立，必要时重开新案卷或调整方向"})
        for p in c.get("predictions") or []:
            if isinstance(p.get("outcome"), dict) or not _due(p.get("resolution_at"), today, rnd):
                continue
            if p.get("kind") in ("probability", "interval") and not (
                    p.get("calibration_role") == "calibration" and p.get("calibration_eligible") is True):
                continue  # R379：未显式声明可校准的概率/区间不进到期复看（内部记账不得混入校准队列）
            if p.get("kind") == "probability":
                out.append({"kind": "prediction_due", "case_id": cid, "prediction_id": p.get("id"),
                            "review_at": p.get("resolution_at"), "question": p.get("statement"),
                            "owner": "assistant", "recommendation": "按到期口径观察二元结果并记录证据，用Brier回填；结果未知保持pending"})
            elif p.get("kind") == "interval":
                out.append({"kind": "interval_due", "case_id": cid, "prediction_id": p.get("id"),
                            "review_at": p.get("resolution_at"), "question": p.get("statement"),
                            "owner": "assistant", "recommendation": "按到期口径实测并证据回填 observed；看是否落入[lower,upper]，未知保持pending"})
            elif p.get("kind") == "qualitative":
                out.append({"kind": "qualitative_review_due", "case_id": cid, "prediction_id": p.get("id"),
                            "review_at": p.get("resolution_at"), "question": p.get("statement"),
                            "owner": "assistant", "recommendation": "对照到期观察写 observed_note+证据；不计Brier，交复盘更新模型"})
    return out


def _claim_date(root=None, observed_at=None):
    """母规则：判据/回填只认显式观测日期，不在条件分支里偷偷读 now()（时间依赖体检抓出）。
    CLI 可传 --observed-at YYYY-MM-DD；调用方必须显式给日期，未给即拒绝。"""
    if not str(observed_at or "").strip():
        return None
    return str(observed_at)


def resolve_prediction(root, prediction_id, binary, evidence, observed_at=None):
    """唯一结果回填入口：必须证据非空；不删除预测、不改题面；只填 outcome 并保留时间。"""
    doc = load(root)
    hit = None
    for c in doc.get("cases") or []:
        for p in c.get("predictions") or []:
            if p.get("id") == prediction_id:
                if hit is not None:
                    return False, "预测 id 跨案卷重复：%s" % prediction_id
                hit = p
    if hit is None:
        return False, "未找到预测 %s" % prediction_id
    if hit.get("kind") != "probability":
        return False, "只支持回填 probability 预测的二元结果"
    if not (hit.get("calibration_role") == "calibration" and hit.get("calibration_eligible") is True):
        return False, "%s 非校准预测（%s），不计Brier；只可作过程观察记录" % (prediction_id, hit.get("calibration_role"))
    rs = hit.get("resolution_spec")
    if not isinstance(rs, dict) or not all(str(rs.get(k) or "").strip() for k in ("rule", "evidence_required", "observer")):
        return False, "%s 可校准预测缺 resolution_spec（口径/证据要求/观察者），拒绝回填入Brier" % prediction_id
    if isinstance(binary, bool) or binary not in (0, 1):
        return False, "binary 须为0或1"
    if not str(evidence or "").strip():
        return False, "回填结果须给可核证据（不接受无证据自称已验）"
    if isinstance(hit.get("outcome"), dict):
        return False, "预测已有结果，禁止覆盖/改分；如需更正另立勘误预测"
    rnd = current_round(root)
    given = _claim_date(root, observed_at)
    if not _due(hit.get("resolution_at"), given, rnd):
        return False, "预测未到期（%s；当前轮R%d，观测日%s），禁止提前结算" % (hit.get("resolution_at"), rnd, given)
    hit["outcome"] = {"binary": int(binary), "observed_at": str(given),
                      "resolved_round": "R%d" % rnd, "evidence": str(evidence)}
    save(root, doc)
    return True, "resolved %s → Brier %.6f" % (prediction_id, brier(hit["probability"], binary))


def _find_prediction(doc, prediction_id):
    hit = None
    for c in doc.get("cases") or []:
        for p in c.get("predictions") or []:
            if p.get("id") == prediction_id:
                if hit is not None:
                    return None, "预测 id 跨案卷重复：%s" % prediction_id
                hit = p
    return hit, (None if hit is not None else "未找到预测 %s" % prediction_id)


def resolve_interval(root, prediction_id, observed, evidence, observed_at=None):
    """区间预测到期回填实测值（数值，有证据）；覆盖率不冒充可靠性校准。"""
    doc = load(root); hit, err = _find_prediction(doc, prediction_id)
    if err: return False, err
    if hit.get("kind") != "interval": return False, "只支持回填 interval 预测的数值 observed"
    rs = hit.get("resolution_spec")
    if not (hit.get("calibration_role") == "calibration" and hit.get("calibration_eligible") is True
            and isinstance(rs, dict) and all(str(rs.get(k) or "").strip() for k in ("rule", "evidence_required", "observer"))):
        return False, "区间预测未显式声明可校准或缺 resolution_spec，不得计入覆盖率"
    if isinstance(observed, bool) or not isinstance(observed, (int, float)): return False, "observed 须为数值"
    if not str(evidence or "").strip(): return False, "回填须给可核证据"
    if isinstance(hit.get("outcome"), dict): return False, "区间预测已有结果，禁止覆盖"
    rnd = current_round(root); given = _claim_date(root, observed_at)
    if not _due(hit.get("resolution_at"), given, rnd): return False, "区间预测未到期或未给观测日，禁止提前结算"
    hit["outcome"] = {"observed": observed, "observed_at": str(given), "resolved_round": "R%d" % rnd, "evidence": str(evidence)}
    save(root, doc)
    hitok = hit["lower"] <= observed <= hit["upper"]
    return True, "resolved %s → interval %s（observed=%s）" % (prediction_id, "hit" if hitok else "miss", observed)


def resolve_qualitative(root, prediction_id, outcome_note, evidence, observed_at=None):
    """定性情景到期复盘：写观察结论文本+证据，不计Brier，保持形态分离。"""
    doc = load(root); hit, err = _find_prediction(doc, prediction_id)
    if err: return False, err
    if hit.get("kind") != "qualitative": return False, "只支持回填 qualitative 情景的 observed_note"
    if not str(outcome_note or "").strip(): return False, "observed_note 不可为空"
    if not str(evidence or "").strip(): return False, "回填须给可核证据"
    if isinstance(hit.get("outcome"), dict): return False, "定性预测已有复盘，禁止覆盖"
    rnd = current_round(root); given = _claim_date(root, observed_at)
    if not _due(hit.get("resolution_at"), given, rnd): return False, "定性预测未到期或未给观测日，禁止提前复盘"
    hit["outcome"] = {"observed_note": str(outcome_note), "observed_at": str(given), "resolved_round": "R%d" % rnd, "evidence": str(evidence)}
    save(root, doc)
    return True, "qualitative reviewed %s（不计Brier）" % prediction_id


def apply_review(root, case_id, at_round, verdict, lesson, evidence, assumption_updates=None, next_review_at=""):
    """R377 到期复盘唯一入口：decided→reviewed，必须录 lesson/证据/各假设说明；不改原决定/预测。"""
    if verdict not in ("confirmed", "partially_supported", "falsified", "inconclusive"):
        return False, "verdict 只认 confirmed/partially_supported/falsified/inconclusive"
    if not str(lesson or "").strip():
        return False, "复盘须写 lesson"
    if not _nonempty_list(evidence):
        return False, "复盘须给证据"
    if not str(next_review_at or "").strip():
        return False, "复盘须写下次复看（不得无限期）"
    doc = load(root); hit = None
    for c in doc.get("cases") or []:
        if c.get("id") == case_id:
            hit = c; break
    if hit is None:
        return False, "未找到案卷 %s" % case_id
    if hit.get("status") != "decided":
        return False, "只有 decided 可复盘（当前 %s）" % hit.get("status")
    due = str((hit.get("triggers") or {}).get("review_at") or "")
    if not (re.match(r"^R\d+$", due) and re.match(r"^R\d+$", str(at_round)) and int(str(at_round)[1:]) >= int(due[1:])):
        return False, "未到期不得复盘（review_at=%s at=%s）" % (due, at_round)
    updates = assumption_updates or {}
    for a in hit.get("assumptions") or []:
        u = updates.get(a.get("id")) or {}
        st = u.get("status", a.get("status"))
        if st not in assumption_states or not str(u.get("review_note") or "").strip():
            return False, "假设 %s 复盘须给合法状态和 review_note" % a.get("id")
        a["status"] = st
        a["review_note"] = str(u["review_note"])
        if "confidence" in u:
            conf = u["confidence"]
            if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not 0 <= conf <= 1:
                return False, "假设 %s confidence 须在[0,1]" % a.get("id")
            a["confidence"] = conf
    hit["status"] = "reviewed"
    hit["lesson"] = str(lesson)
    hit["review"] = {"at_round": str(at_round), "verdict": verdict, "evidence": [str(x) for x in evidence],
                     "next_review_at": str(next_review_at)}
    errs, _w = validate(doc)
    if errs:
        return False, "; ".join(errs)[:240]
    save(root, doc)
    return True, "reviewed %s at %s verdict=%s" % (case_id, at_round, verdict)


def close_case(root, case_id, at_round, reason, evidence, lesson_update=""):
    """R380 预注册停止/终止唯一入口：reviewed/decided → closed（终态）。

    须到复看时点（reviewed 看 next_review_at；decided 看 triggers.review_at），须写原因+证据；
    不改原决定/预测/lesson 历史（可由 lesson_update 追加终止说明）。closed 不再进到期队列、不占 WIP。
    """
    if not str(reason or "").strip():
        return False, "关闭须写原因"
    if not _nonempty_list(evidence):
        return False, "关闭须给证据"
    doc = load(root); hit = None
    for c in doc.get("cases") or []:
        if c.get("id") == case_id:
            hit = c; break
    if hit is None:
        return False, "未找到案卷 %s" % case_id
    prev = hit.get("status")
    if prev not in ("reviewed", "decided"):
        return False, "只有 reviewed/decided 可关闭（当前 %s）" % prev
    due = ((hit.get("review") or {}).get("next_review_at") if prev == "reviewed"
           else (hit.get("triggers") or {}).get("review_at"))
    if not (re.match(r"^R\d+$", str(due or "")) and re.match(r"^R\d+$", str(at_round)) and int(str(at_round)[1:]) >= int(str(due)[1:])):
        return False, "未到复看/关闭时点不得关闭（due=%s at=%s）" % (due, at_round)
    hit["status"] = "closed"
    hit["closure"] = {"at_round": str(at_round), "reason": str(reason), "evidence": [str(x) for x in evidence],
                      "of_status": prev, "at": str(at_round)}
    if str(lesson_update or "").strip():
        old = str(hit.get("lesson") or "").strip()
        hit["lesson"] = (old + "；" if old else "") + str(lesson_update).strip()
    errs, _w = validate(doc)
    if errs:
        return False, "; ".join(errs)[:240]
    save(root, doc)
    return True, "closed %s at %s (of_status=%s)" % (case_id, at_round, prev)


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    good = {"cases": [{"id": "J-T", "question": "q", "owner": "user", "created_at": "R1", "status": "decided",
                       "stakes": "high", "reversibility": "hard", "novelty": "high", "uncertainty": "high",
                       "options": [{"id": "A", "label": "a", "description": "d", "pros": ["p"], "cons": ["c"]},
                                   {"id": "B", "label": "b", "description": "d", "pros": ["p"], "cons": ["c"]}],
                       "assumptions": [{"id": "A1", "text": "x", "status": "untested", "confidence": 0.6},
                                       {"id": "A2", "text": "y", "status": "untested", "confidence": 0.4}],
                       "evidence": {"for": ["理由/证据"], "against": []}, "missing_information": [],
                       "red_team": {"strongest_counterargument": "反方", "failure_mode": "失败方式"},
                       "decision": {"chosen_option": "A", "rationale": "r", "decided_by": "user", "authority": "R1", "date": "2026-01-01", "confidence": 0.7, "closure_basis": "user_confirmation", "user_authorization_ref": "unit-test explicit user"},
                       "triggers": {"review_at": "R20", "kill_criteria": ["观察信号"]},
                       "predictions": [{"id": "PD-T", "kind": "probability", "statement": "p", "probability": 0.8, "resolution_at": "R9", "outcome": None, "calibration_role": "calibration", "calibration_eligible": True, "resolution_spec": {"rule": "binary=1 iff external observable X", "evidence_required": "independent record", "observer": "external log/user confirmation"}}]}]}
    rep(validate(good)[0] == [], "正例：完整已决案卷通过（备选/假设/反证/kill/预测）")
    for name, mut in (
        ("少一个备选", lambda c: c.update(options=c["options"][:1])),
        ("缺最强反方", lambda c: c["red_team"].pop("strongest_counterargument")),
        ("缺kill criteria", lambda c: c["triggers"].pop("kill_criteria")),
        ("决定指向不存在选项", lambda c: c["decision"].update(chosen_option="Z")),
        ("概率越界", lambda c: c["predictions"][0].update(probability=1.2)),
        ("缺复看", lambda c: c["triggers"].pop("review_at")),
        ("人类owner决定缺closure_basis", lambda c: c["decision"].pop("closure_basis")),
        ("默认收束缺用户授权ref", lambda c: (c["decision"].update(closure_basis="default_under_uncertainty"), c["decision"].pop("user_authorization_ref"))),
    ):
        d = copy.deepcopy(good); mut(d["cases"][0]); rep(validate(d)[0] != [], "负例：%s被抓" % name)
    rep(brier(0.8, 1) == 0.04 and brier(0.3, 0) == 0.09, "Brier 手算：0.8→1 得 .04；0.3→0 得 .09")
    d = copy.deepcopy(good); d["cases"][0]["status"] = "awaiting_decision"; d["cases"][0].pop("decision")
    rep(validate(d)[0] == [], "等待决定的正例通过（不强迫先有决定）")
    d2 = copy.deepcopy(good); d2["cases"][0]["predictions"][0]["outcome"] = {"binary": 1, "observed_at": "R9", "evidence": "receipt#1"}
    s = summary(d2); rep(s["n_resolved"] == 1 and s["mean_brier"] == 0.04, "预测结果回填后按 Brier 计分")
    d3 = copy.deepcopy(good); s3 = summary(d3); rep(s3["mean_brier"] is None and s3["n_unresolved"] == 1, "未到期预测保持 pending，不冒充已校准")
    tmp = Path(tempfile.mkdtemp()); (tmp / "archive").mkdir(); (tmp / "state.json").write_text('{"round":"R10"}', encoding="utf-8")
    save(tmp, copy.deepcopy(good)); rep(any(x["kind"] == "prediction_due" and x.get("prediction_id") == "PD-T" for x in due_work(tmp, rnd=10)), "预测到期未回填→进入待复看队列（不静默）")
    ok, _ = resolve_prediction(tmp, "PD-T", 1, "unit-evidence", observed_at="2027-01-01")
    rep(ok and summary(load(tmp))["n_resolved"] == 1 and due_work(tmp, rnd=10) == [], "到期已回填（显式观测日）→退出待复看队列")
    rep(resolve_prediction(tmp, "PD-T", 0, "rewrite-evidence", observed_at="2027-01-02")[0] is False and load(tmp)["cases"][0]["predictions"][0]["outcome"]["binary"] == 1, "负例：已回填预测禁止覆盖/改分")
    early = Path(tempfile.mkdtemp()); (early / "archive").mkdir(); (early / "state.json").write_text('{"round":"R8"}', encoding="utf-8"); save(early, copy.deepcopy(good))
    rep(resolve_prediction(early, "PD-T", 1, "unit-evidence", observed_at="2027-01-01")[0] is False and load(early)["cases"][0]["predictions"][0]["outcome"] is None, "负例：未到期预测禁止提前结算")
    rep(resolve_prediction(tmp, "PD-T2", 1, "x", observed_at="2027-01-01")[0] is False, "负例：无该预测被拒")
    nc = copy.deepcopy(good); nc["cases"][0]["predictions"][0].update(calibration_eligible=False, calibration_role="guardrail", noncalibration_why="unit-test")
    rep(summary(nc)["n_calibratable"] == 0 and summary(nc)["mean_brier"] is None and resolve_prediction(tmp, "PD-T", 1, "x")[0] is False, "非校准/护栏预测不计Brier、不得伪装成校准分")
    # R379：沉默不是可校准。缺显式 calibration_role/eligible/spec 一律不入Brier。
    silent = copy.deepcopy(good); silent["cases"][0]["predictions"][0].pop("calibration_role"); silent["cases"][0]["predictions"][0].pop("calibration_eligible"); silent["cases"][0]["predictions"][0].pop("resolution_spec")
    silent["cases"][0]["predictions"][0]["outcome"] = {"binary": 1, "observed_at": "2027-01-01", "evidence": "unit-evidence"}
    ss = summary(silent); rep(validate(silent)[0] == [] and ss["n_calibratable"] == 0 and ss["n_resolved"] == 0 and ss["mean_brier"] is None, "R379负例：未显式声明可校准（沉默）不进Brier，即使已有结果")
    nospec = copy.deepcopy(good); nospec["cases"][0]["predictions"][0].pop("resolution_spec")
    rep(any("resolution_spec" in e for e in validate(nospec)[0]) and summary(nospec)["n_calibratable"] == 0, "R379负例：声明calibration但缺预注册口径/证据要求→校验报红且不计分")
    noobs = copy.deepcopy(good); noobs["cases"][0]["predictions"][0]["resolution_spec"].pop("observer")
    rep(any("observer" in e for e in validate(noobs)[0]) and summary(noobs)["n_calibratable"] == 0, "R379负例：缺预注册观察者(observer)不进Brier")
    mism = copy.deepcopy(good); mism["cases"][0]["predictions"][0]["calibration_role"] = "process_check"
    rep(any("calibration_role=calibration" in e for e in validate(mism)[0]) and summary(mism)["n_calibratable"] == 0, "R379负例：eligible=true但role非calibration被拒")
    rep(summary(copy.deepcopy(good))["n_calibratable"] == 1, "R379正例：显式calibration+eligible+resolution_spec才可校准")
    tmpnc = Path(tempfile.mkdtemp()); (tmpnc/"archive").mkdir(); (tmpnc/"state.json").write_text('{"round":"R10"}',encoding="utf-8"); save(tmpnc,nc)
    rep("非校准预测" in resolve_prediction(tmpnc, "PD-T", 1, "x")[1], "负例：非校准概率预测拒绝进入Brier结算")
    badroot = Path(tempfile.mkdtemp()); (badroot / "archive").mkdir(); save(badroot, copy.deepcopy(good))
    rep(resolve_prediction(badroot, "PD-T", 1, "")[0] is False, "负例：无证据回填结果被拒")
    # R375：区间预测需数值下上界；到期实测回填后报命中/覆盖；定性复盘不计Brier。
    ivdoc = copy.deepcopy(good); ivdoc["cases"][0]["predictions"] = copy.deepcopy(good["cases"][0]["predictions"]) + [
        {"id": "IV-T", "kind": "interval", "statement": "duration", "lower": 20, "upper": 80, "unit": "s", "resolution_at": "R20", "outcome": None, "calibration_role": "calibration", "calibration_eligible": True, "resolution_spec": {"rule": "measured duration within [20,80] seconds", "evidence_required": "independent measurement log", "observer": "external timer"}},
        {"id": "QL-T", "kind": "qualitative", "statement": "situation", "scenarios": ["a", "b"], "resolution_at": "R20"}]
    rep(validate(ivdoc)[0] == [], "正例：区间与定性预测结构通过")
    badiv = copy.deepcopy(ivdoc); badiv["cases"][0]["predictions"][1]["lower"] = 90
    rep(validate(badiv)[0] != [], "负例：区间 lower>upper 被抓")
    ivroot = Path(tempfile.mkdtemp()); (ivroot / "archive").mkdir(); (ivroot / "state.json").write_text('{"round":"R20"}', encoding="utf-8"); save(ivroot, copy.deepcopy(ivdoc))
    rep(any(x["kind"] == "interval_due" for x in due_work(ivroot, rnd=20)) and any(x["kind"] == "qualitative_review_due" for x in due_work(ivroot, rnd=20)), "到期未回填：区间/定性分别进入复看队列")
    ok, _ = resolve_interval(ivroot, "IV-T", 55, "measurement#42", observed_at="2027-01-01")
    s2 = summary(load(ivroot)); rep(ok and s2["n_intervals_resolved"] == 1 and s2["interval_coverage"] == 1.0 and s2["mean_brier"] is None and s2["n_resolved"] == 0, "区间观测落入[20,80]→hit；概率仍pending故Brier保持None，不混加")
    ok, _ = resolve_qualitative(ivroot, "QL-T", "情景a出现，b被证伪", "review-note#1", observed_at="2027-01-01")
    s3 = summary(load(ivroot)); rep(ok and s3["n_qualitative_reviewed"] == 1 and s3["n_intervals"] == 1, "定性复盘回填只计 reviewed，不混入概率/区间评分")
    rep(resolve_interval(ivroot, "IV-T", 55, "")[0] is False, "负例：区间回填无证据被拒")
    # R377：到期复盘入口（不改原决定/预测，必须lesson/证据/各假设说明）。
    rv = {"cases": [{"id": "J-R", "question": "q", "owner": "user", "created_at": "R1", "status": "decided",
                     "stakes": "high", "reversibility": "hard", "novelty": "high", "uncertainty": "high",
                     "options": [{"id": "A", "label": "a", "description": "d", "pros": ["p"], "cons": ["c"]},
                                 {"id": "B", "label": "b", "description": "d", "pros": ["p"], "cons": ["c"]}],
                     "assumptions": [{"id": "A1", "text": "x", "status": "untested", "confidence": 0.5},
                                     {"id": "A2", "text": "y", "status": "untested", "confidence": 0.5}],
                     "evidence": {"for": ["e"], "against": []}, "missing_information": [],
                     "red_team": {"strongest_counterargument": "r", "failure_mode": "f"},
                     "decision": {"chosen_option": "A", "rationale": "r", "decided_by": "user", "authority": "a", "date": "2026-01-01", "confidence": 0.5, "closure_basis": "user_confirmation"},
                     "triggers": {"review_at": "R5", "kill_criteria": ["k"]}, "predictions": [],
                     "lesson": ""}]}
    rr = Path(tempfile.mkdtemp()); (rr / "archive").mkdir(); save(rr, copy.deepcopy(rv))
    up = {"A1": {"status": "supported", "review_note": "实测支持"}, "A2": {"status": "falsified", "review_note": "被现实打脸"}}
    rep(apply_review(rr, "J-R", "R4", "falsified", "lesson", ["ev"], up, "R8")[0] is False, "负例：未到期不得提前复盘")
    rep(apply_review(rr, "J-R", "R5", "falsified", "", ["ev"], up, "R8")[0] is False, "负例：复盘无 lesson 被拒")
    okr, _ = apply_review(rr, "J-R", "R5", "falsified", "操作化收益未出现，缩范围", ["ev#1"], up, "R8")
    after = load(rr); c = after["cases"][0]
    rep(okr and c["status"] == "reviewed" and c["assumptions"][1]["status"] == "falsified" and c["lesson"], "正例：到期复盘落盘 reviewed+假设状态+lesson")
    rep(c["decision"]["chosen_option"] == "A" and validate(after)[0] == [] and summary(after)["n_reviewed"] == 1, "复盘不改原决定且校验/汇总通过")
    rep(apply_review(rr, "J-R", "R6", "falsified", "x", ["ev"], up, "R8")[0] is False, "负例：已复盘不可重复回填")
    rep(any(x["kind"] == "decision_rereview_due" and x["case_id"] == "J-R" for x in due_work(rr, rnd=8)), "R377：已复盘案卷到 next_review_at 重新进到期队列，不沉底")
    rep(not any(x["case_id"] == "J-R" for x in due_work(rr, rnd=7)), "R377：未到下次复看不误报")
    # R380：预注册停止/终止封闭终态——到点/有证据才可 closed；closed 不再到期、不再可复盘。
    rep(close_case(rr, "J-R", "R7", "预注册停止条件达成", ["ev#1"])[0] is False, "R380负例：未到 next_review_at 不得提前关闭")
    rep(close_case(rr, "J-R", "R8", "预注册停止条件达成", [])[0] is False, "R380负例：关闭无证据被拒")
    rep(close_case(rr, "J-R", "R8", "", ["ev#1"])[0] is False, "R380负例：关闭无原因被拒")
    okc, _ = close_case(rr, "J-R", "R8", "预注册停止条件达成：无外部使用证据", ["mcp log: 0 real calls"], "R380终止：冻结试点，不代选新方向")
    cf = load(rr); cc = cf["cases"][0]; sc = summary(cf)
    rep(okc and cc["status"] == "closed" and cc["closure"]["of_status"] == "reviewed"
        and cc["decision"]["chosen_option"] == "A" and validate(cf)[0] == [], "R380正例：到期按证据关闭，原决定保留，校验通过")
    rep(sc["n_closed"] == 1 and sc["n_reviewed"] == 0 and due_work(rr, rnd=8) == [] and due_work(rr, rnd=99) == [],
        "R380：closed 不再进到期队列（即使到下一轮）")
    rep(close_case(rr, "J-R", "R9", "改主意", ["ev"])[0] is False and apply_review(rr, "J-R", "R9", "falsified", "x", ["ev"], up, "R10")[0] is False,
        "R380负例：closed 为终态，不可重关/重复复盘")
    badcl = copy.deepcopy(cf); badcl["cases"][0]["closure"]["evidence"] = []
    rep(any("closure 缺证据" in e for e in validate(badcl)[0]),
        "R380负例：手改 closed 缺 closure 证据被 validate 抓")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R373 判断案卷/预测校准")
    ap.add_argument("--root", default=str(default_root)); ap.add_argument("--json", action="store_true"); ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--resolve-prediction", default=None); ap.add_argument("--binary", type=int, default=None); ap.add_argument("--evidence", default=""); ap.add_argument("--observed-at", default=None)
    ap.add_argument("--resolve-interval", default=None); ap.add_argument("--observed-value", type=float, default=None)
    ap.add_argument("--resolve-qualitative", default=None); ap.add_argument("--observed-note", default="")
    ap.add_argument("--apply-review", default=None); ap.add_argument("--at-round", default="")
    ap.add_argument("--verdict", default=""); ap.add_argument("--lesson", default=""); ap.add_argument("--review-evidence", action="append", default=[])
    ap.add_argument("--assumption-updates-json", default="{}"); ap.add_argument("--next-review-at", default="")
    ap.add_argument("--close-case", default=None); ap.add_argument("--close-reason", default="")
    ap.add_argument("--close-evidence", action="append", default=[]); ap.add_argument("--close-lesson-update", default="")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows: print(("PASS" if v else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    if a.resolve_prediction:
        ok, msg = resolve_prediction(a.root, a.resolve_prediction, a.binary, a.evidence, a.observed_at)
        print(msg); return 0 if ok else 1
    if a.resolve_interval:
        ok, msg = resolve_interval(a.root, a.resolve_interval, a.observed_value, a.evidence, a.observed_at)
        print(msg); return 0 if ok else 1
    if a.resolve_qualitative:
        ok, msg = resolve_qualitative(a.root, a.resolve_qualitative, a.observed_note, a.evidence, a.observed_at)
        print(msg); return 0 if ok else 1
    if a.apply_review:
        try: ups = json.loads(a.assumption_updates_json)
        except ValueError: print("assumption-updates-json 非法"); return 2
        ok, msg = apply_review(a.root, a.apply_review, a.at_round, a.verdict, a.lesson, a.review_evidence, ups, a.next_review_at)
        print(msg); return 0 if ok else 1
    if a.close_case:
        ok, msg = close_case(a.root, a.close_case, a.at_round, a.close_reason, a.close_evidence, a.close_lesson_update)
        print(msg); return 0 if ok else 1
    doc = load(a.root); e, w = validate(doc); s = summary(doc); out = {"errors": e, "warnings": w, "summary": s}
    if a.json: print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print("判断案卷 %d 件｜状态 %s｜预测 %d（已结算 %d / 待到期 %d）｜平均Brier %s" %
              (s["n_cases"], s["by_status"], s["n_predictions"], s["n_resolved"], s["n_unresolved"], s["mean_brier"]))
        for x in e: print("ERROR", x)
        for x in w: print("WARN", x)
    return 1 if e else 0


if __name__ == "__main__":
    raise SystemExit(main())
