#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""attention_ledger · R373 P5 粗粒度注意力实账（append-only JSONL）。

单位先量再校准：当前只记“工作项数”（unit=work_item）与状态 done/in_progress/deferred，
不伪造秒数/token占比/ROI。实际桶/模式分布与方向契约的计划视图并列，由总情简报呈现。
deferred 记录被明确延后/不做的原默认工作（units=0），用于验证“方向是否真改变安排”。
"""
from __future__ import annotations
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
default_root = HERE.parent
state_rel = "archive/.attention-ledger.jsonl"
modes = ("观", "守", "用", "断", "探", "炼")
buckets = ("main_bet", "support", "maintenance", "explore")
statuses = ("done", "in_progress", "deferred", "dropped", "stopped", "superseded")
closure_statuses = ("done", "dropped", "stopped", "superseded")


def ledger_path(root=None):
    return Path(root or default_root) / state_rel


def _is_resolution(rec):
    """结构谓词：避免按对象自报标签做判据分派（AD-2）。"""
    return isinstance(rec, dict) and rec.get("kind") in ("resolution",)


def validate_entry(e):
    errs = []
    if not isinstance(e, dict):
        return ["条目非对象"]
    if not str(e.get("id") or "").strip():
        errs.append("缺 id")
    if not re.match(r"^R\d+$", str(e.get("round") or "")):
        errs.append("round须为R号")
    # R376：append-only 生命周期收束事件；不计工作项投入，只把目标的有效状态推进到终态。
    if _is_resolution(e):
        for k in ("target_id", "reason", "evidence"):
            if not str(e.get(k) or "").strip():
                errs.append("resolution 缺 %s" % k)
        if e.get("new_status") not in closure_statuses:
            errs.append("resolution.new_status须在%s" % (closure_statuses,))
        return errs
    if e.get("kind") not in (None, "work_item"):
        errs.append("kind只认 work_item/resolution")
    if e.get("mode") not in modes:
        errs.append("mode须在%s" % (modes,))
    if e.get("bucket") not in buckets:
        errs.append("bucket须在%s" % (buckets,))
    if not str(e.get("title") or "").strip():
        errs.append("缺 title")
    if e.get("status") not in statuses:
        errs.append("status须在%s" % (statuses,))
    u = e.get("units")
    if isinstance(u, bool) or not isinstance(u, int) or u < 0:
        errs.append("units须为非负整数")
    if e.get("status") == "deferred" and u != 0:
        errs.append("deferred 的注意力投入应为0（记录未做的安排）")
    if e.get("status") in ("done", "in_progress") and (not isinstance(u, int) or u < 1):
        errs.append("已做/在做须至少1个工作项")
    if e.get("unit") != "work_item":
        errs.append("当前唯一计量单位=work_item；不得伪称秒/token/ROI")
    if not isinstance(e.get("outcome_refs"), list):
        errs.append("outcome_refs须为列表")
    if e.get("status") == "in_progress" and e.get("mode") == "探":
        if not stop_round(e):
            errs.append("在制探索缺 stop_at_round/kill_or_stop 到期停止条件（防永久在制）")
    elif e.get("stop_at_round") is not None and not re.match(r"^R\d+$", str(e.get("stop_at_round"))):
        errs.append("stop_at_round 须为R号")
    return errs


def stop_round(e):
    """从显式字段或 kill_or_stop 文本取预定停止轮；无则 None。"""
    raw = str((e or {}).get("stop_at_round") or "")
    if raw:
        m = re.match(r"^R(\d+)$", raw)
        return int(m.group(1)) if m else None
    m = re.search(r"R(\d+)", str((e or {}).get("kill_or_stop") or ""))
    return int(m.group(1)) if m else None


def _effective(root=None):
    works, states = {}, {}
    for r in load(root):
        if r.get("kind") == "resolution":
            if r.get("target_id") in works:
                states[r["target_id"]] = r.get("new_status")
        else:
            works[r["id"]] = r
            states[r["id"]] = r.get("status")
    return works, states


def overdue_explores(root=None, rnd=None):
    rnd = int(rnd or 0)
    if rnd <= 0:
        return []
    works, states = _effective(root)
    return [{"id": i, "stop_at_round": "R%d" % sr, "round": r.get("round"),
             "title": r.get("title") or ""}
            for i, r in works.items() if r.get("mode") == "探" and states.get(i) == "in_progress"
            for sr in [stop_round(r)] if sr is not None and rnd >= sr]


def load(root=None):
    p = ledger_path(root)
    if not p.is_file():
        return []
    out = []
    for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if ln.strip():
            d = json.loads(ln)
            d["_line"] = i
            out.append(d)
    return out


def append(root, entry):
    e = dict(entry)
    e.pop("_line", None)
    errs = validate_entry(e)
    rows = load(root)
    if any(r.get("id") == e.get("id") for r in rows):
        errs.append("id重复：%s" % e.get("id"))
    if errs:
        return False, errs
    p = ledger_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    return True, []


def summary(root=None, rnd=None):
    allrows = load(root)
    # 生命周期：先按时间顺序应用 resolution 事件，再统计有效状态；事件本身不是工作项。
    effective = {}
    works = [r for r in allrows if r.get("kind") != "resolution"]
    for r in works:
        effective[r["id"]] = r.get("status")
    resolutions = [r for r in allrows if _is_resolution(r)]
    for ev in resolutions:
        if ev.get("target_id") in effective:
            effective[ev["target_id"]] = ev.get("new_status")
    rows = [r for r in works if (not rnd or r.get("round") == rnd)]
    by_bucket, by_mode, by_status = {}, {}, {}
    for r in rows:
        u = int(r.get("units") or 0)
        st = effective.get(r["id"], r.get("status"))
        if r.get("status") != "deferred":  # 实际投入过的工作项（含已停止/放弃）保留沉没成本，不洗掉
            by_bucket[r["bucket"]] = by_bucket.get(r["bucket"], 0) + u
            by_mode[r["mode"]] = by_mode.get(r["mode"], 0) + u
        by_status[st] = by_status.get(st, 0) + 1
    resolved_targets = {r.get("target_id") for r in resolutions}
    return {"unit": "work_item", "n_entries": len(rows), "n_work_items": len(works), "n_resolution_events": len(resolutions),
            "by_bucket": by_bucket, "by_mode": by_mode,
            "by_status": by_status, "n_deferred": by_status.get("deferred", 0),
            "active_explore": [r["id"] for r in rows if r.get("mode") == "探" and effective.get(r["id"]) == "in_progress"],
            # R379：支撑/守成也有在制计数，供 WIP 上限约束（不能让无上限的桶吞注意力）。
            "active_support": [r["id"] for r in works if r.get("bucket") in ("support", "maintenance") and effective.get(r["id"]) == "in_progress"],
            "in_progress_support": [r["id"] for r in rows if r.get("bucket") in ("support", "maintenance") and effective.get(r["id"]) == "in_progress"],
            "resolved_ids": {k: v for k, v in effective.items() if k in resolved_targets},
            "boundary": "粗粒度工作项计数，不是工时/token/ROI；deferred=原默认安排被明确延后/不做；stopped=按预注册停止条件收束，成本仍计入"}


def validate_ledger(root=None):
    errs, ids, work_ids = [], set(), set()
    try:
        rows = load(root)
    except (OSError, ValueError) as exc:
        return ["注意力实账不可解析：%s" % str(exc)[:80]]
    for r in rows:
        for er in validate_entry(r):
            errs.append("第%s行 %s" % (r.get("_line"), er))
        if r.get("id") in ids:
            errs.append("注意力实账 id重复：%s" % r.get("id"))
        ids.add(r.get("id"))
        if not _is_resolution(r):
            work_ids.add(r.get("id"))
        elif r.get("target_id") not in work_ids:
            errs.append("注意力实账 resolution 指向不存在/后置工作项：%s" % r.get("target_id"))
    return errs


def resolve_work(root, target_id, new_status, reason, evidence, round_id):
    """追加终态事件（不篡改原工作项）：用于到期停止条件/完成复核/放弃，防止WIP僵尸。"""
    for k, v in (("target_id", target_id), ("reason", reason), ("evidence", evidence)):
        if not str(v or "").strip():
            return False, ["%s 不可为空" % k]
    if new_status not in closure_statuses:
        return False, ["new_status 须为 %s" % (closure_statuses,)]
    existing = [r for r in load(root) if r.get("kind") != "resolution"]
    if not any(r.get("id") == target_id for r in existing):
        return False, ["目标工作项不存在：%s" % target_id]
    rec = {"kind": "resolution", "id": "RS-%s-%s" % (round_id, target_id), "round": round_id,
           "target_id": target_id, "new_status": new_status, "reason": str(reason),
           "evidence": str(evidence)}
    return append(root, rec)


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    base = {"id": "AT-T1", "round": "R1", "mode": "断", "bucket": "main_bet", "title": "t", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O1"]}
    exp = {"id": "AT-T0", "round": "R1", "mode": "探", "bucket": "explore", "title": "x", "status": "in_progress", "units": 1, "unit": "work_item", "outcome_refs": ["O1"]}
    rep(validate_entry(exp) != [], "R376负例：在制探索无停止条件被抓")
    rep(validate_entry(dict(exp, stop_at_round="R5")) == [], "正例：在制探索带stop_at_round通过")
    etmp = Path(tempfile.mkdtemp()); (etmp / "archive").mkdir(); append(etmp, dict(exp, stop_at_round="R5"))
    rep(overdue_explores(etmp, 4) == [] and len(overdue_explores(etmp, 5)) == 1, "R376：到stop_at_round自动进入到期探索缺口，未到期不误报")
    append(etmp, dict(base, id="AT-TS", bucket="support", mode="炼", status="in_progress", title="support-in-progress"))
    rep(summary(etmp)["active_support"] == ["AT-TS"], "R379：support 在制可被 WIP 计数（不再无上限隐形吞注意）")
    rep(validate_ledger(etmp) == [] and resolve_work(etmp, "AT-T0", "stopped", "到期", "ev", "R5")[0], "到期纯探针发现并可用append收束")
    rep(len(overdue_explores(etmp, 6)) == 0, "收束后到期探针缺口消失")
    rep(validate_entry(base) == [], "正例：粗粒度工作项通过")
    for name, mut in (("非法模式", lambda e: e.update(mode="乱")), ("deferred却计投入", lambda e: e.update(status="deferred", units=1)), ("伪称秒", lambda e: e.update(unit="seconds")), ("负投入", lambda e: e.update(units=-1))):
        e = dict(base); mut(e); rep(validate_entry(e) != [], "负例：%s被抓" % name)
    tmp = Path(tempfile.mkdtemp()); (tmp / "archive").mkdir()
    ok, _ = append(tmp, base); rep(ok, "append 正例可写")
    rep(append(tmp, base)[0] is False, "负例：重复id被拒")
    append(tmp, dict(base, id="AT-T2", status="deferred", units=0, title="延后默认产出"))
    append(tmp, dict(base, id="AT-T3", mode="探", bucket="explore", status="in_progress", stop_at_round="R2"))
    s = summary(tmp)
    rep(s["by_bucket"].get("main_bet") == 1 and s["n_deferred"] == 1 and s["active_explore"] == ["AT-T3"], "汇总：实际投入与明确延后分开，探索在制可见")
    rep(resolve_work(tmp, "AT-T3", "stopped", "到期停止条件满足", "unit-evidence", "R2")[0], "追加终态事件关闭到期探索（不改原记录）")
    s2 = summary(tmp)
    rep(s2["active_explore"] == [] and s2["by_status"].get("stopped") == 1 and s2["by_bucket"].get("explore") == 1, "收束后WIP释放在制探索，但沉没成本仍如实计入，不洗掉")
    rep(resolve_work(tmp, "NOPE", "done", "r", "e", "R2")[0] is False, "负例：resolution指向不存在工作项被拒")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R373 注意力实账（粗粒度 work_item）")
    ap.add_argument("--root", default=str(default_root)); ap.add_argument("--json", action="store_true"); ap.add_argument("--selftest", action="store_true"); ap.add_argument("--round", default=None)
    ap.add_argument("--resolve-target", default=None); ap.add_argument("--new-status", default="stopped")
    ap.add_argument("--reason", default=""); ap.add_argument("--evidence", default=""); ap.add_argument("--resolve-round", default=None)
    a = ap.parse_args()
    if a.resolve_target:
        ok, errs = resolve_work(a.root, a.resolve_target, a.new_status, a.reason, a.evidence, a.resolve_round or "R376")
        if a.json: print(json.dumps({"ok": ok, "errors": errs}, ensure_ascii=False))
        else: print("resolved %s → %s" % (a.resolve_target, a.new_status) if ok else "; ".join(errs))
        return 0 if ok else 1
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows: print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    errs = validate_ledger(a.root); s = summary(a.root, a.round)
    if a.json: print(json.dumps({"errors": errs, "summary": s}, ensure_ascii=False, indent=1))
    else:
        print("注意力实账：%d项｜桶%s｜模式%s｜延后%d｜在制探索%s" % (s["n_entries"], s["by_bucket"], s["by_mode"], s["n_deferred"], s["active_explore"]))
        for e in errs: print("ERROR", e)
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
