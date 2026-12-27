#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""attention_telemetry · R375 逐轮真实注意力成本遥测（DSH会话只读快照）。

补 R373/R374 粗粒度 work_item 的缺口：从 DSH session 事件读取每个用户轮次的 assistant usage
与墙钟时长，得到可复算的真实成本向量；不读取/输出对话正文，不猜价格或 ROI。
粒度边界：自然单位是“一个用户轮次”（当前=一轮R）；轮内多个工作项无法可靠分摊，保留轮级，
不伪造逐项精确值。ROI=benefit/cost：benefit无实际结果收益证据，故 R376 收束为
closed_not_estimable_no_benefit_data，保留真实成本分项，不用 token 量冒充价值。
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
default_root = HERE.parent
state_rel = "archive/.attention-telemetry.json"


def _int(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def summarize_events(events):
    turns = []
    starts = [i for i, d in enumerate(events) if isinstance(d, dict) and d.get("type") == "turn/start"]
    for j, a in enumerate(starts):
        b = starts[j + 1] if j + 1 < len(starts) else len(events)
        chunk = events[a:b]
        msgs = [d for d in chunk if isinstance(d, dict) and d.get("type") == "assistant/message"]
        usages = [((d.get("data") or {}).get("usage") or {}) for d in msgs]
        tin = sum(_int(u.get("inputTokens")) for u in usages)
        tout = sum(_int(u.get("outputTokens")) for u in usages)
        creat = sum(_int(u.get("cacheReadTokens")) for u in usages)
        cwrite = sum(_int(u.get("cacheWriteTokens")) for u in usages)
        t0 = _int(events[a].get("time"))
        # R376 MEDIUM-2：优先用 turn/end 真实收尾时间；无 turn/end 才回退最后事件，不丢长尾。
        end_ev = next((d for d in chunk if isinstance(d, dict) and d.get("type") == "turn/end"), None)
        times = [_int(d.get("time")) for d in chunk if isinstance(d, dict) and _int(d.get("time")) > 0]
        t1 = _int(end_ev.get("time")) if end_ev is not None and _int(end_ev.get("time")) > 0 else (max(times) if times else t0)
        reason = ((end_ev or {}).get("data") or {}).get("reason") or {}
        if end_ev is not None:
            kind = str(reason.get("kind") or "unknown")
            status = "completed" if kind == "completed" else ("aborted" if kind in ("cancelled", "canceled", "error", "failed", "aborted", "interrupted") else "ended_other")
        else:
            # 无 turn/end：末轮若仍在增长则进行中；若新 turn/start 已开则上一轮失败/中断（非完成）。
            status = "in_progress" if j + 1 == len(starts) else "aborted"
        local = dt.datetime.fromtimestamp(t0 / 1000, dt.timezone.utc).astimezone().isoformat(timespec="seconds") if t0 else ""
        turns.append({"turn": j + 1, "start_seq": _int(events[a].get("seq")), "started_at": local,
                      "last_event_seq": _int(events[b - 1].get("seq")),
                      "status": status, "end_reason": str(reason.get("kind") or "") if isinstance(reason, dict) else "",
                      "wall_ms": max(0, t1 - t0), "wall_seconds": round(max(0, t1 - t0) / 1000.0, 1),
                      "assistant_messages": len(msgs),
                      "input_tokens_uncached": tin, "output_tokens": tout,
                      "cache_read_tokens": creat, "cache_write_tokens": cwrite,
                      "total_observed_tokens": tin + tout + creat + cwrite})
    return turns


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def _direction(root):
    try:
        return json.loads((Path(root) / "archive" / ".direction.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _round_map(root):
    return _direction(root).get("telemetry_round_turns") or {}


def build(root=None, session_path=None):
    root = Path(root or default_root)
    import token_cost_audit as tca
    # R376：防止子会话/其他会话误覆盖主仓遥测。方向契约可钉住主会话；env不一致即拒绝。
    pinned = _direction(root).get("telemetry_session_id")
    if pinned and not session_path:
        cur = os.environ.get("DSH_SESSION_ID") or ""
        if cur and cur != pinned:
            return None, "当前DSH_SESSION_ID=%s 非方向契约钉住的主会话 %s；拒绝覆盖主仓遥测（不冒充主轮成本）" % (cur[:14], str(pinned)[:14])
    paths = [session_path] if session_path else tca._default_dsh_sessions()
    if not paths:
        return None, "未找到当前DSH会话（需要DSH_SESSION_ID/DSH_HOME或显式session路径）；不可用不等于零成本"
    try:
        events = tca._parse(tca._read_lines(paths[0]))
    except Exception as exc:
        return None, "会话遥测不可读：%s" % str(exc)[:120]
    turns = summarize_events(events)
    if not turns:
        return None, "会话里没有turn/start事件，无法按轮计量"
    mapping = _round_map(root)
    round_costs = {}
    for rnd, tn in mapping.items():
        # R377：一轮可跨多个用户turn（如R376配额中止后用户说继续）——支持 int 或 int列表。
        tns = tn if isinstance(tn, list) else [tn]
        recs = [dict(x) for x in turns if x.get("turn") in tns]
        if len(recs) != len(tns):
            continue
        if len(recs) == 1:
            round_costs[str(rnd)] = recs[0]
        else:
            last = recs[-1]
            states = [r.get("status") for r in recs]
            status = ("completed_after_abort" if states[-1] == "completed" and any(x == "aborted" for x in states)
                      else "completed" if all(x == "completed" for x in states)
                      else "in_progress" if states[-1] == "in_progress" else states[-1])
            keys = ("wall_ms", "wall_seconds", "assistant_messages", "input_tokens_uncached", "output_tokens",
                    "cache_read_tokens", "cache_write_tokens", "total_observed_tokens")
            merged = {k: sum(_int(r.get(k)) if k != "wall_seconds" else r.get(k, 0.0) for r in recs) for k in keys}
            merged.update({"turn": tns if len(tns) > 1 else recs[0].get("turn"), "turns": tns,
                           "start_seq": recs[0].get("start_seq"), "last_event_seq": last.get("last_event_seq"),
                           "started_at": recs[0].get("started_at"), "status": status,
                           "end_reason": "+".join(str(r.get("end_reason") or r.get("status")) for r in recs),
                           "constituent_statuses": states, "constituent_turns": recs})
            round_costs[str(rnd)] = merged
    body = {"schema": 1, "role": "derived", "captured_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "session": {"id": os.environ.get("DSH_SESSION_ID") or "", "file": Path(paths[0]).name,
                        "events_scanned": len(events), "last_seq": _int(events[-1].get("seq"))},
            "unit": "assistant_user_turn（一轮=R；轮内多项不精确分摊）",
            "turns": turns, "round_costs": round_costs,
            "cost_dimensions": ["wall_seconds", "assistant_messages", "input_tokens_uncached", "output_tokens", "cache_read_tokens", "cache_write_tokens"],
            "roi_status": "closed_not_estimable_no_benefit_data",
            "roi_decision": "R376收束：不把单标量ROI/权重比例作为本horizon持续欠项；保留真实成本分项，待有结果收益证据且可归因时重开（direction.closed_questions Q-ROI/Q-PERITEM）。",
            "boundary": "真实usage/墙钟只读快照，不是货币成本；cache_read是重复上下文读取，不能直接等同有效思考；禁止用token量冒充价值。"}
    body["src_hash"] = _digest({"session": body["session"]["id"], "turns": turns})
    return body, None


def write(root=None, session_path=None):
    d, err = build(root, session_path)
    if err:
        return None, err
    p = Path(root or default_root) / state_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d, None


def check(root=None):
    errors, rows = [], []
    p = Path(root or default_root) / state_rel
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], [{"item": "AT", "level": "实测遥测", "doc": "未生成", "guard": "WARN（缺少快照；不从缺失推断成本为0）", "note": "注意力成本遥测尚未采集/环境无DSH会话"}]
    if d.get("role") != "derived" or not isinstance(d.get("turns"), list) or not d.get("turns"):
        errors.append("注意力遥测结构无效（角色/轮次缺失）")
    numeric = ("wall_seconds", "assistant_messages", "input_tokens_uncached", "output_tokens", "cache_read_tokens", "cache_write_tokens")
    for t in d.get("turns") or []:
        for k in ("turn", "start_seq", "status") + numeric:
            if k not in t:
                errors.append("注意力遥测第%s轮缺 %s" % (t.get("turn"), k))
        if t.get("status") not in ("completed", "completed_after_abort", "in_progress", "aborted", "ended_other"):
            errors.append("注意力遥测第%s轮 status 非法：%r" % (t.get("turn"), t.get("status")))
        if any(not isinstance(t.get(k), (int, float)) or isinstance(t.get(k), bool) or t.get(k, -1) < 0 for k in numeric):
            errors.append("注意力遥测第%s轮度量非法/为负" % t.get("turn"))
        if t.get("total_observed_tokens") != sum(t.get(k, 0) for k in ("input_tokens_uncached", "output_tokens", "cache_read_tokens", "cache_write_tokens")):
            errors.append("注意力遥测第%s轮 total_observed_tokens 不等于各分项和（不得混加/丢项）" % t.get("turn"))
    if d.get("roi_status") not in ("pending_outcome_benefit", "closed_not_estimable_no_benefit_data") and not d.get("roi_evidence"):
        errors.append("ROI 标为已得但无收益证据（成本不能自证ROI）")
    direction = _direction(root)
    pinned = direction.get("telemetry_session_id")
    if pinned and (d.get("session") or {}).get("id") != pinned:
        errors.append("注意力遥测 session.id 与方向契约钉住的主会话不一致（不得用子会话快照冒充）")
    mapping = _round_map(root)
    mapped = d.get("round_costs") or {}
    turns_by_id = {t.get("turn"): t for t in d.get("turns") or []}
    for rnd, tn in mapping.items():
        tns = tn if isinstance(tn, list) else [tn]
        for one in tns:
            if one not in turns_by_id:
                errors.append("注意力遥测映射轮 %s→turn%s 未解析（不得静默丢弃映射）" % (rnd, one))
                break
        else:
            if rnd not in mapped:
                errors.append("注意力遥测映射轮 %s 未写入 round_costs（快照不完整）" % rnd)
    # 当前状态轮若已映射而快照没覆盖，陈旧；由 verdict/刷新链在源变时重算，这里补明确 freshness。
    try:
        cur = json.loads((Path(root or default_root) / "state.json").read_text(encoding="utf-8")).get("round")
    except (OSError, ValueError):
        cur = None
    if mapping and cur:
        try:
            cur_n = int(str(cur)[1:]) if str(cur).startswith("R") else 0
            first_n = min(int(str(r)[1:]) for r in mapping)
        except ValueError:
            cur_n, first_n = 0, 0
        # 复核修复（实践是检验真理的唯一标准）：writer-backfill 轮是 ledger_append
        # 的兜底补录（note 显式标记、session=""、非正常轮开取号、无 DSH turn 可
        # 映射）。「当前轮需映射」对它是逻辑不可能——属对非工作轮的过度适用，非真
        # 缺口（R474 即此例：手写标题 ## R474 被兜底补录 alloc）。判别力不变：真
        # 实工作轮（非 writer-backfill）仍须映射；检测失败时 wb_rounds 空＝不豁免
        # ＝不弱化（fail-safe）。
        wb_rounds = set()
        try:
            import alloc_round as _ar
            for _ev in _ar.read_events(root or default_root):
                if (_ev.get("event") == "alloc" and _ev.get("kind") == "round"
                        and _ev.get("note") == "writer-backfill"):
                    try:
                        wb_rounds.add("R%d" % int(_ev["num"]))
                    except (TypeError, ValueError):
                        pass
        except Exception:
            pass
        if cur_n >= first_n and cur not in mapping and cur not in wb_rounds:
            errors.append("当前轮 %s 未登记 telemetry_round_turns 映射（无法确认本轮成本）" % cur)
        elif cur in mapping and cur not in mapped:
            errors.append("注意力遥测缺少当前轮 %s 的成本（快照陈旧/轮次未映射）" % cur)
    rows.append({"item": "AT", "level": "实测遥测", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（结构非法/状态非法/度量负值/总量不等于分项/映射或当前轮缺失/无证据自称ROI）；缺失快照WARN",
                 "note": "DSH会话逐轮遥测：扫描%d轮｜已映射轮%s｜当前轮%s｜roi=%s｜单位assistant_user_turn" % (len(d.get("turns") or []), ",".join(sorted(mapped.keys())), cur, d.get("roi_status"))})
    return errors, rows


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    ev = [{"type": "turn/start", "seq": 1, "time": 1000},
          {"type": "assistant/message", "seq": 2, "time": 3000, "data": {"usage": {"inputTokens": 100, "outputTokens": 40, "cacheReadTokens": 900, "cacheWriteTokens": 0}}},
          {"type": "assistant/message", "seq": 3, "time": 5000, "data": {"usage": {"inputTokens": 50, "outputTokens": 20, "cacheReadTokens": 100, "cacheWriteTokens": 10}}},
          {"type": "turn/end", "seq": 3, "time": 7000, "data": {"reason": {"kind": "completed"}}},
          {"type": "turn/start", "seq": 4, "time": 8000},
          {"type": "assistant/message", "seq": 5, "time": 9500, "data": {"usage": {"inputTokens": 7, "outputTokens": 3, "cacheReadTokens": 13, "cacheWriteTokens": 0}}}]
    ts = summarize_events(ev)
    rep(len(ts) == 2, "按turn/start切分两个用户轮次")
    a = ts[0]
    rep(a["wall_seconds"] == 6.0 and a["assistant_messages"] == 2, "首轮墙钟取turn/end（含assistant结束后的长尾）与消息数实测")
    rep(a["input_tokens_uncached"] == 150 and a["output_tokens"] == 60 and a["cache_read_tokens"] == 1000 and a["cache_write_tokens"] == 10, "首轮usage四项分别求和")
    rep(a["total_observed_tokens"] == 1220 and a["status"] == "completed", "总观测token等于分项和；前轮由turn/end标completed")
    rep(ts[1]["status"] == "in_progress" and ts[1]["total_observed_tokens"] == 23, "当前末轮标in_progress，不冒充已完成成本")
    rep("wall_ms" in a and "input_tokens_uncached" in a, "保留分项不合成伪货币成本")
    ab = [{"type": "turn/start", "time": 1000}, {"type": "turn/end", "time": 2500, "data": {"reason": {"kind": "cancelled"}}}]
    rep(summarize_events(ab)[0]["status"] == "aborted" and summarize_events(ab)[0]["wall_seconds"] == 1.5, "负例：取消轮标aborted且墙钟来自turn/end")
    next_start = summarize_events([{"type": "turn/start", "seq": 1, "time": 1000}, {"type": "turn/start", "seq": 2, "time": 4000}])
    rep(next_start[0]["status"] == "aborted", "负例：无turn/end但新轮已开→上轮标aborted而非completed/in_progress")
    # R377：一轮可跨多用户turn（中止+用户继续）；合并后分项求和，不把分段成本漏计或冒充单turn完成。
    tmp = Path(tempfile.mkdtemp()); (tmp / "archive").mkdir(); (tmp / "state.json").write_text('{"round":"R20"}', encoding="utf-8")
    (tmp / "archive" / ".direction.json").write_text(json.dumps({"telemetry_round_turns": {"R20": [1, 2]}}), encoding="utf-8")
    sess = tmp / "s.jsonl"
    sess.write_text("\n".join(json.dumps(x) for x in [
        {"type": "turn/start", "seq": 1, "time": 1000},
        {"type": "assistant/message", "seq": 2, "time": 2000, "data": {"usage": {"inputTokens": 10, "outputTokens": 2, "cacheReadTokens": 1, "cacheWriteTokens": 0}}},
        {"type": "turn/end", "seq": 3, "time": 3000, "data": {"reason": {"kind": "error"}}},
        {"type": "turn/start", "seq": 4, "time": 4000},
        {"type": "assistant/message", "seq": 5, "time": 5000, "data": {"usage": {"inputTokens": 20, "outputTokens": 3, "cacheReadTokens": 4, "cacheWriteTokens": 5}}},
        {"type": "turn/end", "seq": 6, "time": 6000, "data": {"reason": {"kind": "completed"}}}]) + "\n", encoding="utf-8")
    md, me = build(tmp, session_path=str(sess))
    m = (md or {}).get("round_costs", {}).get("R20", {})
    rep(not me and m.get("status") == "completed_after_abort" and m.get("turns") == [1, 2]
        and m.get("total_observed_tokens") == 45 and m.get("wall_seconds") == 4.0 and m.get("assistant_messages") == 2,
        "R377：跨turn合并一轮（中止后继续）分项求和/状态显式")
    b, err = build(Path(tempfile.mkdtemp()))
    # build无会话时返回错误而非0成本；当前环境有会话才验证roi收束状态。
    if b is None:
        rep(bool(err) and "不可用不等于零成本" in err or "没有turn" in err, "无会话返回不可用而非零成本")
    else:
        rep(b.get("roi_status") == "closed_not_estimable_no_benefit_data", "R376：ROI不可估计已明确收束，不长期挂pending")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R375 DSH逐轮注意力遥测（只读会话→派生快照）")
    ap.add_argument("--root", default=str(default_root)); ap.add_argument("--session", default=None); ap.add_argument("--write", action="store_true"); ap.add_argument("--json", action="store_true"); ap.add_argument("--check", action="store_true"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows: print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    if a.check:
        e, r = check(a.root)
        if a.json: print(json.dumps({"errors": e, "rows": r}, ensure_ascii=False, indent=1))
        else:
            for x in r: print("[%s] %s" % (x["doc"], x["note"]))
            for x in e: print("ERROR", x)
        return 1 if e else 0
    if a.write:
        d, err = write(a.root, a.session)
        if err: print(err); return 2
        print("written %s turns=%d mapped=%s roi=%s" % (state_rel, len(d["turns"]), sorted(d["round_costs"]), d["roi_status"]))
        return 0
    d, err = build(a.root, a.session)
    if err: print(err); return 2
    print(json.dumps(d, ensure_ascii=False, indent=1)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
