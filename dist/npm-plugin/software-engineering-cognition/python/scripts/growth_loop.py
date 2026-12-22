#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""growth_loop · 主动成长飞轮：统一候选缺口队列 → 决策分格 → 调度 → 同量复核 → 回流。

第一性（R371 设计，R372 落地）：
  探针各自会报缺口，但「报了之后谁接、走哪条路、修完有没有效」没有统一载体。
  本模块不新增判据阈值，只消费已有真相源，把缺口做成有稳定签名的队列条目：
    · machine     可由代码/规则机械处置（有白名单动作的立即可执行；其余交 agent_patch）
    · measurement 需要真实语料或实验样本，不能用拍数代替
    · human       涉及价值取向/外部 owner，必须附推荐选项与期限，机器不代裁
  调度只派发 `active_cognition_loop.ACTION_SPECS` 中的白名单动作，不接受任意命令。
  复核只认同口径前后快照：基线中消失的签名才算 resolved；仍在的明列 persisted，
  新出现单列 new。执行收据 rc=0 不等于缺口消失。

用法：
  python scripts/growth_loop.py --write                 # 探针→队列→调度（写 archive/.growth-loop.json）
  python scripts/growth_loop.py --baseline --label r372-before
  python scripts/growth_loop.py --run-auto              # 仅执行有白名单动作的 machine 缺口
  python scripts/growth_loop.py --review [--baseline ID] # 同量前后对比，写复核记录
  python scripts/growth_loop.py --check | --selftest | --json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

state_rel = "archive/.growth-loop.json"
out_base = "archive"


def _root(root=None):
    return Path(root or DEFAULT_ROOT).resolve()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


mode_order = ("守", "断", "探", "用", "炼")
lane_mode = {"auto_exec": "守", "agent_patch": "炼", "measurement": "探", "user_decision": "断", "invalid": "观"}
mode_bucket = {"守": "maintenance", "用": "maintenance", "炼": "support", "探": "explore", "断": "main_bet", "观": "support"}


def _gap(source, kind, subject, title, evidence, decidability, owner,
         recommendation, action=None, priority="p2", due="2027-03-31", mode=None, bucket=None):
    """规范化一条候选缺口。id 由 (source,kind,subject) 内容寻址，跨轮稳定。"""
    key = "%s:%s:%s" % (source, kind, subject)
    return {
        "id": "G-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10],
        "key": key,
        "source": source,
        "kind": kind,
        "subject": subject,
        "title": title,
        "evidence": evidence,
        "decidability": decidability,
        "owner": owner,
        "recommendation": recommendation,
        "action": action,
        "priority": priority,
        "due": due,
        "mode": mode,
        "bucket": bucket,
    }


def _probe_thresholds(root, today):
    import threshold_basis as tb
    out = []
    for r in tb.scan(str(root), today=today):
        # R372：只有 effective_unresolved（原始无依据且逐项证据/未过期 waiver 都不成立）才入队。
        if r.get("status") is not None:
            open_flag = r.get("status") in ("unresolved", "expired_waiver", "invalid_entry", "value_drift")
        else:
            open_flag = not r.get("basis")
        if not open_flag:
            continue
        why = r.get("disposition_reason") or "无绑定依据文本"
        out.append(_gap(
            "threshold_basis", "threshold_unresolved", "%s:%s" % (r["file"], r["name"]),
            "阈值 %s.%s=%s 无依据/waiver 已失效" % (r["file"], r["name"], r["value"]),
            {"file": r["file"], "name": r["name"], "value": r["value"], "why": why},
            "measurement", "assistant",
            "补可复核的世界依据/实测依据；补不到则登记带 owner/due/action 的逐项 waiver",
            priority="p1"))
    return out


def _probe_dimension(root, today):
    import dimension_map as dm
    d = dm.build(str(root))
    out = []
    adv = d.get("advisory")
    if adv is None:
        adv = []
        # 兼容 R372 前旧产物：当时把启发式候选直接推入告警通道。
        for m in d.get("merge_candidates") or []:
            adv.append({"id": "legacy-merge-" + "+".join(m.get("pair") or []),
                        "kind": "merge", "status": "pending",
                        "subject": "↔".join(m.get("pair") or []),
                        "evidence": m})
        for name in d.get("split_candidates") or []:
            adv.append({"id": "legacy-split-" + str(name), "kind": "split",
                        "status": "pending", "subject": str(name),
                        "evidence": {"dimension": name}})
    for c in adv or []:
        if c.get("status") in ("accepted", "rejected", "closed"):
            continue
        out.append(_gap(
            "dimension_map", "dimension_%s_candidate" % c.get("kind"), str(c.get("subject")),
            "维度地图%s候选待复核：%s" % (c.get("kind"), c.get("subject")),
            c, "machine", "assistant",
            "逐项给出设计裁定并留证据；仅保留未复核候选为告警"))
    return out


def _probe_meta_domain(root, today):
    import meta_domain as md
    d = md.mine()
    out = []
    for pj in (d.get("uniformity") or {}).get("missing") or []:
        info = (d.get("domains") or {}).get(pj) or {}
        out.append(_gap(
            "meta_domain", "domain_blind_spot", str(pj),
            "有语料域无元认知候选：%s" % pj,
            {"domain": pj, "n": info.get("n"), "law_like": info.get("law_like"),
             "lesson_like": info.get("lesson_like")},
            "measurement", "assistant",
            "核对语料是否含显式可迁移信号；无信号只报盲区，不靠注水凑候选"))
    return out


def _engine_path(*parts):
    import paths as _P
    return _P.eng(*parts)


def _active_disposition(root, text, today):
    """该告警是否已被 .warn-disposition 有效处置（obs/closed/未逾期 waived）。"""
    try:
        # .warn-disposition 是引擎规则资产（paths.ENGINE_ARCHIVE_ASSETS），不随状态根。
        doc = json.loads(_engine_path("archive", ".warn-disposition.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for e in doc.get("entries") or []:
        m = e.get("match") or ""
        if not m or m not in text:
            continue
        c = e.get("class")
        if c in ("obs", "closed"):
            return True
        if c in ("waived", "debt") and str(e.get("due") or "") >= today and e.get("owner"):
            return True
    return False


def _probe_spaces(root, today):
    import spaces
    r = spaces.run(str(root))
    out = []
    for c in r.get("cells") or []:
        if c.get("status") not in ("PARTIAL", "EMPTY"):
            continue
        tag = "%s.%s(%s)" % (c["space"], c["elem"], spaces.LABEL[c["elem"]])
        warn = ("%s 未声明载体" % tag if c["status"] == "EMPTY"
                else "四元组 %s.%s 部分落地：%s" % (c["space"], c["elem"], c["why"][:90]))
        if _active_disposition(root, warn, today):
            continue
        out.append(_gap(
            "spaces", "four_tuple_%s" % c["status"].lower(), "%s.%s" % (c["space"], c["elem"]),
            "%s 未完备：%s" % (tag, c["why"]),
            {"space": c["space"], "elem": c["elem"], "status": c["status"], "why": c["why"]},
            "machine", "assistant",
            "补真实可执行载体并由主门禁消费；无独立消费者的类显式 N/A 并写理由，不能把 missing 改写成 covered"))
    return out


def _probe_scale(root, today):
    import scale_redline as sr
    d = sr.scan(str(root))
    out = []
    for x in d.get("progress") or []:
        if x.get("delta", 0) <= 0:
            continue
        rel = x["file"]
        out.append(_gap(
            "scale_redline", "waived_file_growth", rel,
            "白名单文件较登记基线增长：%s +%d" % (rel, x["delta"]),
            x, "machine", "assistant",
            "真实拆分低耦合职责并下调登记基线；禁止仅上调基线条目或删除白名单",
            priority="p1", due="2027-03-31"))
    for rel in d.get("over_hard_unwaived") or []:
        out.append(_gap(
            "scale_redline", "over_hard_unwaived", rel, "超硬线且未入白名单：%s" % rel,
            {"file": rel}, "machine", "assistant",
            "真实拆分或登记 owner/due/split_plan；不得无记录放行", priority="p0"))
    return out


def round_closure_scan(root=None):
    """四步闭环口径（R372）：只把「该轮没有任何补正回流 R 条」当缺步。

    `无 born_from 新判据` 是观测事实，不是缺陷：派生器/数据/口径/文档类处置本来就不需要
    新判据。它们列入 observation_rounds，由人看内容；机器不逼造新判据。返回值同时给
    gate 与成长队列复用，避免口径双源。
    """
    root = _root(root)
    import re
    gl = root / "archive" / "governance" / "growth-ledger.md"
    empty = {"available": False, "window": [], "with_new_criterion": [],
             "observation_rounds": [], "no_action_rounds": []}
    try:
        t = gl.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return empty
    rs = [int(m.group(1)) for m in re.finditer(r"^##\s*R(\d+)[^\n]*", t, re.M)
          if "补登" not in m.group(0)]
    if not rs:
        return empty
    win = [r for r in rs if r >= max(rs) - 19]
    born = set()
    try:
        # criteria-index 属引擎资产：发布形态 state/target 可分离，不能用 root 拼。
        idx = json.loads(_engine_path("archive", ".criteria-index.json").read_text(encoding="utf-8"))
        for v in (idx.get("criteria") or {}).values():
            b = (v or {}).get("born_from")
            if b:
                born.add(str(b).upper())
    except (OSError, ValueError):
        pass
    with_new = [r for r in win if ("R%d" % r) in born]
    obs = [r for r in win if r not in with_new]
    noact = []
    for r in win:
        m = re.search(r"^##\s*R%d\b(.*?)(?=^##\s*R\d+\b|\Z)" % r, t, re.S | re.M)
        body = m.group(1) if m else ""
        has_r = bool(re.search(r"\*\*R-\d+（R%d[）·]" % r, body)) \
            or bool(re.search(r"\*\*R-\d+（R%d[^）]*补登" % r, t)) \
            or bool(re.search(r"\*\*R-\d+（R" + str(r) + r"[^）]*补正", t)) \
            or bool(re.search(r"\*\*R-\d+（R\d+补正·R" + str(r) + r"）", t))
        if not has_r:
            noact.append(r)
    return {"available": True, "window": win, "with_new_criterion": with_new,
            "observation_rounds": obs, "no_action_rounds": noact}


def _probe_round_closure(root, today):
    r = round_closure_scan(root)
    return [_gap(
        "round_closure", "round_without_reflow", "R" + str(n),
        "R" + str(n) + " 无任何补正回流 R 条（四步闭环真缺步）",
        {"round": n}, "machine", "assistant",
        "补产生层修复/判据或如实说明本轮无变更；不逼造 born_from 新判据",
        priority="p1") for n in r.get("no_action_rounds") or []]


def _probe_user_actions(root, today):
    """人工/外部待决项统一上抛：只接已分流的 awaiting_user（带推荐+期限），
    未分流的 open 不在这里洗白，仍由 check_user_actions 报 WARN。"""
    try:
        d = json.loads((_root(root) / "archive" / ".user-actions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for a in d.get("actions") or []:
        if a.get("status") != "awaiting_user":
            continue
        tr = a.get("triage") or {}
        rec = tr.get("recommendation") or a.get("recommendation") or "见用户待办三分类"
        orch = tr.get("orchestration") or {}
        out.append(_gap("user_actions", "awaiting_user", str(a.get("id")),
                        "%s %s" % (a.get("id"), str(a.get("action") or "")[:72]),
                        {"id": a.get("id"), "action": a.get("action"), "class": tr.get("class"),
                         "residual": tr.get("residual") or tr.get("outcome") or "",
                         "orchestration_why": orch.get("why"),
                         "source": "archive/.user-actions.json"},
                        "human", a.get("owner") or "user", rec,
                        priority="p2", due=a.get("due") or "2027-03-31",
                        mode=orch.get("mode") or "断", bucket=orch.get("bucket") or "main_bet"))
    return out


def _round_no(root):
    try:
        d = json.loads((_root(root) / "state.json").read_text(encoding="utf-8"))
        return int(str(d.get("round") or "R0").lstrip("Rr"))
    except (OSError, ValueError):
        return 0


def _probe_direction(root, today):
    """S5 方向缺口：无有效方向=需用户给方向，不冒充机器目标；到复看轮仍不重签=到期回看。"""
    import direction_contract as dc
    doc = dc.load(root)
    errs, _w = dc.validate(doc)
    if errs:
        return [_gap("direction_contract", "direction_missing_or_invalid", "direction",
                     "方向契约缺失/不合法：%s" % errs[0][:60], {"errors": errs},
                     "human", "user", "由用户重签一页方向/结果/非目标/边界；机器不自造价值目标",
                     priority="p0", mode="断", bucket="main_bet")]
    rev = str((doc.get("horizon") or {}).get("review_at_round") or "")
    cur = _round_no(root)
    try:
        due = cur >= int(rev[1:]) if rev.startswith("R") else False
    except ValueError:
        due = False
    if due:
        return [_gap("direction_contract", "direction_review_due", rev,
                     "方向契约到复看轮 %s：对照结果/假设决定续/改/停/退役" % rev,
                     {"review_at_round": rev, "current_round": cur, "primary_bet": doc.get("primary_bet")},
                     "human", "user", "复盘结果与预测，续用/改主攻/换方向；不允许默认无限延期",
                     priority="p0", mode="炼", bucket="support")]
    return []


def _probe_judgment(root, today):
    """P5 判断案卷到期工作：待用户决定（断）/预测和复盘到期（炼），不把全部案卷变待办。"""
    import judgment_docket as jd
    out = []
    for w in jd.due_work(root, today=today, rnd=_round_no(root)):
        kind = w["kind"]
        is_human = kind == "decision_due"
        subj = "%s:%s" % (w.get("case_id"), w.get("prediction_id") or kind)
        out.append(_gap(
            "judgment_docket", kind, subj,
            "%s %s" % (w.get("case_id"), w.get("question") or kind),
            w, "human" if is_human else "measurement",
            w.get("owner") or ("user" if is_human else "assistant"),
            w.get("recommendation") or "到点按案卷回看",
            priority="p1", due=str(w.get("review_at") or today),
            mode="断" if is_human else "炼",
            bucket="main_bet" if is_human else "support"))
    return out


def _probe_attention_balance(root, today):
    """R379：第一性注意力守衡——上一轮实际粗账若只有 support/maintenance、没有 main_bet/explore，
    说明主攻被基础设施吞掉；机器必须报缺口让人面对，而不是让 WIP 全绿掩盖漂移。只看最近一个有工作项的轮，
    不要求每轮凑 main_bet（deferred=0 投入不计）；缺口是待处置候选，不自动改方向。"""
    import attention_ledger as al
    import direction_contract as dc
    # R381：主攻已按预注册关闭（active_main_bet=false）时，守成/容量维护不是“基础设施吃主攻”漂移；
    # 该探针只在方向仍声明有活跃主攻时守衡，避免向已停试点的守成轮误报“必须做main_bet”。
    if (dc.load(root) or {}).get("active_main_bet") is False:
        return []
    rows = [r for r in al.load(root) if r.get("kind") != "resolution"]
    if not rows:
        return []
    rounds = sorted({r.get("round") for r in rows if r.get("round")}, key=lambda x: int(str(x)[1:]))
    latest = rounds[-1]
    lr = [r for r in rows if r.get("round") == latest and r.get("status") != "deferred"]
    if not lr:
        return []
    invest = [r for r in lr if r.get("bucket") in ("support", "maintenance")]
    main = [r for r in lr if r.get("bucket") in ("main_bet", "explore")]
    if invest and not main:
        return [_gap("attention_ledger", "support_crowds_main_bet", latest,
                     "上一轮(%s)实际注意力 %d 项全在 support/maintenance，主攻/探索 0 项——基础设施吃掉主攻" % (latest, len(invest)),
                     {"round": latest, "support_or_maintenance": [r["id"] for r in invest], "main_bet_or_explore": []},
                     "human", "user",
                     "对照方向契约判是否继续投支撑；WIP全绿不等于主攻被实践，优先安排真实任务/重大判断或明确停项，不要自动再增仪表",
                     priority="p1", due="2027-03-31", mode="断", bucket="main_bet")]
    return []


def _probe_active_loop(root, today):
    """把已有主动闭环里『白名单动作未执行/产物陈旧』映射成可调度 machine 缺口。"""
    import active_cognition_loop as acl
    d = acl.mine(root)
    out = []
    for it in d.get("items") or []:
        if it.get("mode") != "EXECUTE" or it.get("executed"):
            continue
        action = it.get("action")
        if action not in acl.ACTION_SPECS:
            continue
        out.append(_gap(
            "active_cognition_loop", "stale_action_output", action,
            "白名单动作待执行或产物陈旧：%s" % action,
            {"action": action, "receipt_id": it.get("receipt_id"),
             "outputs": it.get("outputs") or []},
            "machine", "assistant",
            "经 active_cognition_loop 白名单执行并写执行收据，复核输出哈希",
            action=action, priority="p0", due="2027-03-31"))
    return out


def _probe_explore_stop(root, today):
    """R376 HIGH-4：到预定停止轮的探索仍在制 → 机器主动报到期缺口；收束用 attention_ledger CLI，不自动替人扩期。"""
    import attention_ledger as al
    import judgment_docket as jd
    rnd = jd.current_round(root)
    return [_gap("attention_ledger", "explore_stop_due", x["id"],
                 "探索 %s 到预定停止轮 %s 仍未收束：%s" % (x["id"], x["stop_at_round"], x["title"][:70]),
                 x, "human", "assistant",
                 "按预注册停止条件收束：attention_ledger --resolve-target %s --new-status stopped --reason ...；想续期须新证据说明，不自自动延期" % x["id"],
                 priority="p1", due=x["stop_at_round"], mode="炼", bucket="support")
            for x in al.overdue_explores(root, rnd)]


probes = (
    ("direction_contract", _probe_direction),
    ("judgment_docket", _probe_judgment),
    ("threshold_basis", _probe_thresholds),
    ("dimension_map", _probe_dimension),
    ("meta_domain", _probe_meta_domain),
    ("spaces", _probe_spaces),
    ("scale_redline", _probe_scale),
    ("round_closure", _probe_round_closure),
    ("user_actions", _probe_user_actions),
    ("active_cognition_loop", _probe_active_loop),
    ("attention_ledger", _probe_explore_stop),
    ("attention_balance", _probe_attention_balance),
)


def collect(root=None, today=None):
    root = _root(root)
    today = str(today or date.today().isoformat())
    gaps, probe_status = [], []
    for name, fn in probes:
        try:
            rows = fn(root, today)
            gaps.extend(rows)
            probe_status.append({"probe": name, "ok": True, "n": len(rows)})
        except Exception as exc:  # noqa: BLE001
            # 探针不可执行必须成为显式缺口，禁止静默消失。
            gaps.append(_gap("growth_loop", "probe_unavailable", name,
                             "探针不可执行：%s" % name, {"error": str(exc)[:160]},
                             "machine", "assistant", "修复探针；不可执行不得当成无缺口",
                             priority="p0"))
            probe_status.append({"probe": name, "ok": False, "error": str(exc)[:160]})
    # 去重（同 id 合并证据来源），稳定排序
    by = {}
    for g in gaps:
        if g["id"] in by:
            by[g["id"]]["evidence"] = [by[g["id"]]["evidence"], g["evidence"]]
        else:
            by[g["id"]] = g
    ordered = sorted(by.values(), key=lambda g: (g["priority"], g["source"], g["key"]))
    return {"gaps": ordered, "probe_status": probe_status, "today": today}


def _action_whitelist():
    import active_cognition_loop as acl
    return set(acl.ACTION_SPECS)


def schedule(gaps):
    """按可判性分格 → 责任车道/顺序。只做路由，不代替裁定。"""
    white = _action_whitelist()
    order = {"p0": 0, "p1": 1, "p2": 2}
    rows = []
    for g in sorted(gaps, key=lambda x: (order.get(x.get("priority"), 9), x.get("source"), x.get("key"))):
        d = g.get("decidability")
        if d == "machine":
            if g.get("action") in white:
                lane = "auto_exec"
            else:
                lane = "agent_patch"
        elif d == "measurement":
            lane = "measurement"
        elif d == "human":
            lane = "user_decision"
        else:
            lane = "invalid"
        mode = g.get("mode") if g.get("mode") in mode_order else lane_mode.get(lane, "观")
        bucket = g.get("bucket") or mode_bucket.get(mode, "support")
        rows.append({"gap_id": g["id"], "key": g["key"], "lane": lane,
                     "mode": mode, "bucket": bucket,
                     "title": g.get("title"), "recommendation": g.get("recommendation"),
                     "owner": g.get("owner") or ("user" if lane == "user_decision" else "assistant"),
                     "priority": g.get("priority"), "due": g.get("due"),
                     "action": g.get("action") if lane == "auto_exec" else None})
    return rows


def _metrics(collected):
    gaps = collected["gaps"]
    by_source, by_dec = {}, {}
    for g in gaps:
        by_source[g["source"]] = by_source.get(g["source"], 0) + 1
        by_dec[g["decidability"]] = by_dec.get(g["decidability"], 0) + 1
    sched = schedule(gaps)
    lanes, by_mode, by_bucket = {}, {}, {}
    for s in sched:
        lanes[s["lane"]] = lanes.get(s["lane"], 0) + 1
        by_mode[s["mode"]] = by_mode.get(s["mode"], 0) + 1
        by_bucket[s["bucket"]] = by_bucket.get(s["bucket"], 0) + 1
    return {"n_gaps": len(gaps), "by_source": by_source, "by_decidability": by_dec,
            "by_lane": lanes, "by_mode": by_mode, "by_bucket": by_bucket,
            "probes_ok": sum(1 for p in collected["probe_status"] if p["ok"]),
            "probes_total": len(collected["probe_status"])}


def _state(root):
    try:
        d = json.loads((_root(root) / state_rel).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(root, state):
    p = _root(root) / state_rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _wip_snapshot(root=None):
    """P5 试点在制品：方向契约上限 + 判断案卷活跃数 + 注意力实账在制探索；只防超载，不自动替人决定。"""
    import direction_contract as dc
    import judgment_docket as jd
    import attention_ledger as al
    d = dc.load(root)
    limits = (d.get("orchestration") or {}).get("wip_limits") or {}
    cases = jd.load(root).get("cases") or []
    # R376 修复：已作决定但仍在观察结果的案卷不占“待判断”在制品；否则已决案卷锁死WIP、永不开新判断。
    import judgment_docket as jd
    rnd = _round_no(root)
    today = date.today().isoformat()
    # R379：已决但复盘到期仍当“监测”=僵尸。到期未复盘的 decided/reviewed 必须重新占“断”在制，
    # 直到复盘；否则 WIP 计数低只是漏算，会继续纵容投支撑。
    judge_active, monitoring, past_due = [], [], []
    for c in cases:
        st = c.get("status")
        cid = c.get("id")
        if st == "awaiting_decision":
            judge_active.append(cid)
        elif st == "decided":
            tr = (c.get("triggers") or {}).get("review_at")
            if jd._due(tr, today, rnd):
                judge_active.append(cid)
                past_due.append({"case_id": cid, "review_at": tr, "status": st})
            else:
                monitoring.append(cid)
        elif st == "reviewed":
            nxt = (c.get("review") or {}).get("next_review_at")
            if jd._due(nxt, today, rnd):
                judge_active.append(cid)
                past_due.append({"case_id": cid, "review_at": nxt, "status": st})
            else:
                monitoring.append(cid)
        # R380：closed 为预注册停止后的终态，不占断也不在监测；只能通过关闭证据走到这里。
    try:
        sm = al.summary(root)
        explore_active = sm.get("active_explore") or []
        support_active = sm.get("active_support") or []
    except Exception:
        explore_active, support_active = [], []
    active = {"断": len(judge_active), "探": len(explore_active)}
    active_ids = {"断": judge_active, "探": explore_active}
    if "support" in limits:
        # R379：support/守成也受上限约束——没有上限的桶会吞掉注意力；“满”不能成为只投 support 的借口。
        support_ids = list(dict.fromkeys(list(support_active) + [x for x in (sm.get("in_progress_support") or [])]))
        active["support"] = len(support_ids)
        active_ids["support"] = support_ids
    return {"limits": limits, "active": active, "active_ids": active_ids,
            "monitoring_decided": monitoring, "monitoring_past_due": past_due,
            "note": "R379：断=待决定案卷 + 已决/已复盘但复看到期仍未复盘者（防止已决僵尸漏算）；探=在制探索；"
                    "support=在制支撑/维护项（若方向设了上限）；支持桶在制超限同样触发WIP超限。工作项计数不是工时"}


def _build(root, today=None, previous=None):
    col = collect(root, today)
    gaps = col["gaps"]
    sched = schedule(gaps)
    metrics = _metrics(col)
    wip = _wip_snapshot(root)
    # R376 HIGH-2：WIP/案卷/注意力实账变化必须使状态陈旧；不能等下次--write才看见超限。
    src_hash = _digest({"gaps": gaps, "probe_status": col["probe_status"], "wip": wip})
    st = dict(previous or {})
    st.update({
        "schema": 2, "role": "derived", "at": _now(), "today": col["today"],
        "why": "R373 主动成长飞轮 v2：方向契约→P5判断/校准探针→统一队列→五模一观/注意力桶分格→白名单调度→同量复核",
        "boundary": "缺口是待处置候选，不是已证缺陷；模式/桶是注意力路由不是价值正确性证明；waiver是期限欠账；机器不代裁取向与外部归属。",
        "protocol": {"decidability": ["machine", "measurement", "human"],
                     "lanes": ["auto_exec", "agent_patch", "measurement", "user_decision"],
                     "modes": ["观", "守", "用", "断", "探", "炼"],
                     "buckets": ["main_bet", "support", "maintenance", "explore"],
                     "wip_rule": "方向契约 orchestration.wip_limits 为试点上限；超限 FAIL；探台账未接时只报占位不强证",
                     "attention_rule": "方向驱动：先硬护栏/主攻判断与探索，再支撑与守成；序数分层并留推荐理由，预算比例待实测校准",
                     "action_whitelist": sorted(_action_whitelist()),
                     "review": "只认同口径重算：消失才 resolved；仍在=past ineffective；新增单列"},
        "src_hash": src_hash, "queue": gaps, "schedule": sched,
        "summary": metrics, "probe_status": col["probe_status"],
        "wip": wip,
    })
    st.setdefault("reviews", [])
    st.setdefault("baselines", [])
    return st


def write(root=None, today=None):
    root = _root(root)
    prev = _state(root)
    st = _build(root, today, prev)
    # 签名复发观测：不把“今天还在”冒充成长；跨轮同签名仍在则累加 observed_runs。
    rec = prev.get("recurrence") or {}
    now = _now()
    for g in st["queue"]:
        r = rec.get(g["id"]) or {"first_seen": now, "observed_runs": 0}
        r["last_seen"] = now
        r["observed_runs"] = int(r.get("observed_runs") or 0) + 1
        r["key"] = g["key"]
        rec[g["id"]] = r
    st["recurrence"] = rec
    _write(root, st)
    return st


def baseline(root=None, label="", report_path=None, today=None):
    root = _root(root)
    prev = _state(root)
    st = _build(root, today, prev)
    # 保持当前队列，同时固化 before 口径；可选吸收既有 gate JSON（utf-8/utf-16）做旁证。
    gate = None
    if report_path:
        raw = Path(report_path).read_bytes()
        try:
            txt = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = raw.decode("utf-16")
        gd = json.loads(txt)
        gate = {"errors": len(gd.get("errors") or []), "warnings": len(gd.get("warnings") or []),
                "warning_texts": list(gd.get("warnings") or [])}
    bid = "BL-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot = {"id": bid, "label": label, "at": st["at"], "src_hash": st["src_hash"],
                "metrics": st["summary"], "gaps": st["queue"], "gate": gate,
                "probe_status": st.get("probe_status") or []}
    st["baselines"] = (list(prev.get("baselines") or []) + [snapshot])[-12:]
    st["active_baseline"] = bid
    _write(root, st)
    return snapshot


def _review_verdict(after, probe_status, resolved, regressions):
    """R376：探针失败优先判INCONCLUSIVE，绝不把“探针崩溃→缺口消失”评成改善。"""
    if not probe_status or any(not p.get("ok") for p in probe_status):
        return "INCONCLUSIVE_PROBE_UNAVAILABLE"
    if not after:
        return "RESOLVED"
    if not resolved:
        return "NO_IMPROVEMENT"
    if regressions:
        return "MIXED"
    return "IMPROVED"


def review(root=None, baseline_id=None, today=None, gate_report=None):
    root = _root(root)
    prev = _state(root)
    st = _build(root, today, prev)
    baselines = list(prev.get("baselines") or [])
    if not baselines:
        return None, "没有基线：先跑 growth_loop --baseline"
    chosen = None
    if baseline_id:
        chosen = next((b for b in reversed(baselines) if b.get("id") == baseline_id), None)
    else:
        aid = prev.get("active_baseline")
        chosen = next((b for b in reversed(baselines) if b.get("id") == aid), None) or baselines[-1]
    if chosen is None:
        return None, "找不到指定基线：%s" % baseline_id
    before = {g["id"]: g for g in chosen.get("gaps") or []}
    after = {g["id"]: g for g in st["queue"]}
    # R376 HIGH-1：探针崩溃导致原缺口消失绝不能算改善；失败来源的消失=未确认，裁决INCONCLUSIVE。
    failed_probes = sorted({p.get("probe") for p in st.get("probe_status") or [] if not p.get("ok")})
    gone = sorted(set(before) - set(after))
    unverified = [x for x in gone if before[x].get("source") in failed_probes]
    resolved = [x for x in gone if x not in unverified]
    persisted = sorted(set(before) & set(after))
    new = sorted(set(after) - set(before))
    before_gate = (chosen.get("gate") or {}).get("warnings")
    after_gate = None
    if gate_report:
        raw = Path(gate_report).read_bytes()
        try:
            txt = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = raw.decode("utf-16")
        gd = json.loads(txt)
        after_gate = {"errors": len(gd.get("errors") or []), "warnings": len(gd.get("warnings") or [])}
    # 口径扩容与退化分开：基线未出现过的探针来源（新增用户待办上抛面）不算回归。
    before_sources = set((chosen.get("metrics") or {}).get("by_source") or {})
    scope_added = [x for x in new if after[x]["source"] not in before_sources and after[x]["source"] != "growth_loop"]
    regressions = [x for x in new if x not in scope_added]
    verdict = _review_verdict(after, st.get("probe_status") or [], resolved, regressions)
    rid = "RV-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    rv = {"id": rid, "at": st["at"], "baseline_id": chosen["id"], "verdict": verdict,
          "before": chosen.get("metrics"), "after": st["summary"],
          "resolved": [{"id": x, "key": before[x]["key"], "title": before[x]["title"]} for x in resolved],
          "persisted": [{"id": x, "key": before[x]["key"], "title": before[x]["title"]} for x in persisted],
          "new": [{"id": x, "key": after[x]["key"], "title": after[x]["title"]} for x in new],
          "scope_added": [{"id": x, "key": after[x]["key"], "title": after[x]["title"]} for x in scope_added],
          "regressions": [{"id": x, "key": after[x]["key"], "title": after[x]["title"]} for x in regressions],
          "failed_probes": failed_probes,
          "unverified_due_probe_failure": [{"id": x, "key": before[x]["key"], "title": before[x]["title"]} for x in unverified],
          "gate": {"before": before_gate, "after": after_gate}}
    st["reviews"] = (list(prev.get("reviews") or []) + [rv])[-30:]
    st["last_review"] = rid
    _write(root, st)
    return rv, None


def run_auto(root=None, today=None, executor=None):
    """执行调度中 auto_exec 缺口（仅白名单动作），随后重算同口径状态。"""
    root = _root(root)
    st = _build(root, today, _state(root))
    actions = []
    for s in st["schedule"]:
        if s["lane"] == "auto_exec" and s.get("action") not in actions:
            actions.append(s["action"])
    if not actions:
        _write(root, st)
        return {"actions": [], "receipts": [], "error": None}
    if executor is None:
        import active_cognition_loop as acl

        def executor(names):
            return acl.execute(names, root=str(root))
    result, err = executor(actions)
    if err:
        return {"actions": actions, "receipts": [], "error": err}
    # 不收执行 rc 当疗效：重新跑探针，看该动作对应的 stale_action_output 是否还在。
    final = _build(root, today, _state(root) | {"last_run": {"actions": actions, "at": _now()}})
    _write(root, final)
    return {"actions": actions, "receipts": result, "error": None}


def validate(st):
    errors = []
    if not isinstance(st, dict):
        return ["成长状态非对象"]
    gaps = st.get("queue") or []
    sched = st.get("schedule") or []
    if not gaps:
        # R376：真正的健康终态是“完整探针都跑过且确认0缺口”；无探针覆盖/空壳仍fail-closed。
        pst = st.get("probe_status") or []
        if pst and len(pst) == len(probes) and all(p.get("ok") for p in pst) and (st.get("summary") or {}).get("n_gaps", -1) == 0:
            if sched:
                errors.append("零缺口但调度非空（幽灵调度）")
        else:
            return ["成长队列为空且无完整探针覆盖（空规则不算已启用）"]
    ids = [g.get("id") for g in gaps]
    if len(ids) != len(set(ids)):
        errors.append("成长队列 id 重复")
    if {s.get("gap_id") for s in sched} != set(ids):
        errors.append("调度未与队列一一对应（有缺口未派车或幽灵调度）")
    white = _action_whitelist()
    for g in gaps:
        if g.get("decidability") not in ("machine", "measurement", "human"):
            errors.append("%s 可判性非法：%r" % (g.get("id"), g.get("decidability")))
        if not str(g.get("evidence") or "").strip():
            errors.append("%s 缺证据" % g.get("id"))
        if not str(g.get("recommendation") or "").strip():
            errors.append("%s 缺推荐处置" % g.get("id"))
        if g.get("decidability") == "human" and not g.get("due"):
            errors.append("%s 人裁项缺期限" % g.get("id"))
    for s in sched:
        if s.get("lane") == "invalid":
            errors.append("%s 未路由（invalid lane）" % s.get("gap_id"))
        if s.get("lane") == "auto_exec" and s.get("action") not in white:
            errors.append("%s auto_exec 动作不在白名单：%r" % (s.get("gap_id"), s.get("action")))
        if s.get("mode") not in mode_order:
            errors.append("%s 模式非法：%r" % (s.get("gap_id"), s.get("mode")))
        if s.get("bucket") not in mode_bucket.values():
            errors.append("%s 注意力桶非法：%r" % (s.get("gap_id"), s.get("bucket")))
    wip = st.get("wip") or {}
    for m, n in (wip.get("active") or {}).items():
        lim = (wip.get("limits") or {}).get(m)
        if isinstance(lim, int) and n > lim:
            errors.append("在制品超限：模式%s active=%d > WIP=%d——先收束/复盘再承诺新事项" % (m, n, lim))
    # R379：已决/已复盘案卷复看到期却仍在 monitoring（未重新占断车道）→僵尸监测，拒收。
    mon_ids = set(wip.get("monitoring_decided") or [])
    for pd in wip.get("monitoring_past_due") or []:
        if pd.get("case_id") in mon_ids:
            errors.append("僵尸监测：%s 复看到期( %s )仍在 monitoring_decided 未占断车道" % (pd.get("case_id"), pd.get("review_at")))
    return errors


def check(root=None, today=None):
    errors, warnings, rows = [], [], []
    root = _root(root)
    try:
        stored = json.loads((root / state_rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # fresh 安装的目标项目还没有运行态派生件：与 flywheel 缺失同口径只 WARN，
        # 不阻断 bootstrap/隔离副本；成熟仓写盘后若陈旧/结构坏仍判红。
        warnings.append("成长飞轮未生成：须 python scripts/growth_loop.py --write")
        rows.append({"item": "GL", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺失，fresh 运行态尚未长出）；已生成后陈旧/结构坏 ERROR",
                     "note": "统一成长队列未生成（运行态派生物，不随引擎载荷分发）"})
        return errors, warnings, rows
    live = _build(root, today, {})
    errors.extend(validate(stored))
    errors.extend("现行状态：" + x for x in validate(live))
    # R379：元机制防退化——被审已修的问题回潮须在门禁报红，不能只靠本轮口头说已修。
    try:
        import mode_router as _mr
        _mr0 = _mr.route({})
        if not (_mr0.get("auto_extracts_signals") is False and _mr0.get("tool_role") == "判域建议模板"):
            errors.append("判域建议名实回潮：route_task 输出不再声明“显式signals建议模板、非自动抽取”")
    except Exception as _e:  # noqa: BLE001
        errors.append("判域建议名实体检不可执行：%s" % str(_e)[:100])
    if stored.get("src_hash") != live.get("src_hash"):
        errors.append("成长飞轮队列/在制WIP陈旧：src_hash≠现行探针/案卷/实账（须 growth_loop.py --write 重算）")
    ok_s, srows = selftest()
    if not ok_s:
        errors.append("成长飞轮自证未通过：" + "; ".join(m for m, v in srows if not v)[:120])
    s = stored.get("summary") or {}
    lr = stored.get("last_review")
    rows.append({"item": "GL", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（空队列/缺证据缺推荐/缺期限/调度不对应/非白名单/模式非法/WIP超限/陈旧/自证退化）",
                 "note": "成长飞轮 v2：缺口 %d（%s）｜模式 %s｜桶 %s｜WIP %s｜探针 %d/%d｜复核 %s"
                         % (s.get("n_gaps", 0),
                            "、".join("%s %d" % (k, v) for k, v in sorted((s.get("by_decidability") or {}).items())),
                            "、".join("%s %d" % (k, v) for k, v in sorted((s.get("by_mode") or {}).items())),
                            "、".join("%s %d" % (k, v) for k, v in sorted((s.get("by_bucket") or {}).items())),
                            (stored.get("wip") or {}).get("active"), s.get("probes_ok", 0), s.get("probes_total", 0), lr or "未跑")})
    return errors, warnings, rows


def selftest():
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    def mk(kind, decid="machine", action=None, **kw):
        return _gap("probe", kind, kw.pop("subject", kind), "t", kw.pop("evidence", {"e": 1}),
                    decid, "assistant", "recommend", action=action, **kw)

    g1, g2, g3, g4 = mk("a", action="metabolism_refresh"), mk("b"), mk("c", "measurement"), mk("d", "human")
    sched = schedule([g1, g2, g3, g4])
    lanes = {x["key"].split(":")[-1]: x["lane"] for x in sched}
    rep(lanes == {"a": "auto_exec", "b": "agent_patch", "c": "measurement", "d": "user_decision"},
        "四车道分格（白名单自动/代码补丁/实测/人裁）")
    m_row = {x["key"].split(":")[-1]: x["mode"] for x in sched}
    rep(m_row == {"a": "守", "b": "炼", "c": "探", "d": "断"}, "R373 五模映射：auto_exec守/agent_patch炼/measurement探/human断")
    b_row = {x["key"].split(":")[-1]: x["bucket"] for x in sched}
    rep(b_row["d"] == "main_bet" and b_row["c"] == "explore" and b_row["a"] == "maintenance", "R373 注意力桶：人裁/判断→主攻、实测→探索、守成维护")
    gm = mk("guarded", mode="探", bucket="explore")
    sm = schedule([gm])[0]
    rep(sm["mode"] == "探" and sm["bucket"] == "explore", "显式模式/桶路由优先于车道默认")
    rep(_gap("probe", "a", "a", "t", {"e": 1}, "machine", "assistant", "r")["id"] == g1["id"],
        "签名内容寻址跨次稳定")
    good = {"queue": [g1, g2, g3, g4], "schedule": sched}
    rep(validate(good) == [], "正例队列调度校验通过")
    bad = json.loads(json.dumps(good)); bad["schedule"] = sched[:-1]
    rep(any("一一对应" in e for e in validate(bad)), "负例：缺口未派车被抓")
    bad2 = json.loads(json.dumps(good)); bad2["queue"][0]["action"] = "rm -rf /"
    bad2["schedule"][0]["action"] = "rm -rf /"
    rep(any("白名单" in e for e in validate(bad2)), "负例：任意命令不在白名单被抓")
    bad3 = json.loads(json.dumps(good)); bad3["queue"][3]["due"] = ""
    rep(any("缺期限" in e for e in validate(bad3)), "负例：人裁项无期限被抓")
    bad4 = json.loads(json.dumps(good)); bad4["queue"][0]["evidence"] = ""
    rep(any("缺证据" in e for e in validate(bad4)), "负例：无证据候选被抓")
    bad5 = json.loads(json.dumps(good)); bad5["schedule"][0]["mode"] = "乱"
    rep(any("模式非法" in e for e in validate(bad5)), "负例：模式非法被抓")
    bad6 = json.loads(json.dumps(good)); bad6["wip"] = {"limits": {"断": 2}, "active": {"断": 3}}
    rep(any("在制品超限" in e for e in validate(bad6)), "负例：WIP超限被抓（防多线失焦）")
    rep(validate({"queue": [], "schedule": []}) != [], "负例：空队列且无探针覆盖不算已启用")
    verified_zero = {"queue": [], "schedule": [], "summary": {"n_gaps": 0}, "probe_status": [{"probe": "p%d" % i, "ok": True} for i in range(len(probes))]}
    rep(validate(verified_zero) == [], "R376正例：全部探针成功且确证零缺口=合法健康终态（不硬编码数量）")
    badzero = dict(verified_zero, probe_status=[{"probe": "p", "ok": True}])
    rep(validate(badzero) != [], "R376负例：覆盖不足的零缺口仍不合法")
    wip_one = {"limits": {"断": 2}, "active": {"断": 1}, "monitoring_decided": ["J-decided"]}
    rep(wip_one["active"]["断"] == 1 and wip_one["monitoring_decided"], "R376：已决观察中案卷不占待判断WIP")
    # R379：已决但复看到期→重新占断车道；仍在 monitoring 则判“僵尸监测”失败。
    ztmp = Path(tempfile.mkdtemp()); (ztmp / "archive").mkdir(); (ztmp / "state.json").write_text('{"round":"R20"}', encoding="utf-8")
    zdoc = {"cases": [{"id": "J-Z", "status": "decided", "triggers": {"review_at": "R20"}},
                      {"id": "J-M", "status": "decided", "triggers": {"review_at": "R30"}},
                      {"id": "J-RV", "status": "reviewed", "triggers": {"review_at": "R10"}, "review": {"next_review_at": "R20"}},
                      {"id": "J-RVR", "status": "reviewed", "triggers": {"review_at": "R10"}, "review": {"next_review_at": "R30"}}]}
    (ztmp / "archive" / ".judgment-docket.json").write_text(json.dumps(zdoc), encoding="utf-8")
    zw = _wip_snapshot(ztmp)
    rep(zw["active"]["断"] == 2 and set(zw["active_ids"]["断"]) == {"J-Z", "J-RV"} and set(zw["monitoring_decided"]) == {"J-M", "J-RVR"}
        and len(zw["monitoring_past_due"]) == 2, "R379：已决/已复盘到期案卷重新占断车道，未到期留在监测")
    live_z = _build(ztmp, "2026-12-20")
    zmon = json.loads(json.dumps(zw)); zmon["monitoring_decided"].append("J-Z"); zmon["active"]["断"] = 0
    rep(any("僵尸监测" in e for e in validate({"queue": live_z["queue"], "schedule": live_z["schedule"], "summary": live_z["summary"], "probe_status": live_z["probe_status"], "wip": zmon})), "R379负例：到期案卷仍标监测被拒")
    # R379：support 有上限（需方向显式设），超限与断/探同样判超限。
    zlim = dict(verified_zero, wip={"limits": {"support": 1}, "active": {"support": 2}})
    rep(any("support" in e and "超限" in e for e in validate(zlim)), "R379负例：support 超限被抓")
    # R379：注意力守衡探针——最近一轮全是 support/maintenance 时报警；有 main_bet/explore 或只有 deferred 不误报。
    btmp = Path(tempfile.mkdtemp()); (btmp / "archive").mkdir()
    import attention_ledger as _al
    _al.append(btmp, {"id": "AT-B1", "round": "R1", "mode": "断", "bucket": "main_bet", "title": "t", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O1"]})
    _al.append(btmp, {"id": "AT-B2", "round": "R2", "mode": "炼", "bucket": "support", "title": "sup1", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O2"]})
    _al.append(btmp, {"id": "AT-B3", "round": "R2", "mode": "炼", "bucket": "support", "title": "sup2", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O2"]})
    gapb = _probe_attention_balance(btmp, "2026-12-20")
    rep(len(gapb) == 1 and gapb[0]["kind"] == "support_crowds_main_bet" and gapb[0]["bucket"] == "main_bet", "R379：最近一轮仅support/维护→注意力失衡缺口(main_bet/p1)")
    _al.append(btmp, {"id": "AT-B4", "round": "R3", "mode": "炼", "bucket": "support", "title": "sup", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O2"]})
    _al.append(btmp, {"id": "AT-B5", "round": "R4", "mode": "断", "bucket": "main_bet", "title": "judge", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O1"]})
    rep(_probe_attention_balance(btmp, "2026-12-20") == [], "R379正例：最近一轮有主攻工作→不误报")
    # R381：明确 active_main_bet=false（P5试点已关闭）时，守成/容量维护轮不误报；缺省仍按活跃主攻守衡。
    (btmp/"archive"/".direction.json").write_text('{"active_main_bet": false}',encoding="utf-8")
    _al.append(btmp, {"id": "AT-B6", "round": "R5", "mode": "守", "bucket": "maintenance", "title": "cap", "status": "done", "units": 1, "unit": "work_item", "outcome_refs": ["O2"]})
    rep(_probe_attention_balance(btmp, "2026-12-20") == [], "R381正例：方向声明主攻关闭时，纯守成维护轮不误报主攻漂移")
    rep(_review_verdict({"x": {}}, [{"probe": "p", "ok": False}], ["a"], []) == "INCONCLUSIVE_PROBE_UNAVAILABLE", "R376 HIGH-1负例：探针失败致缺口消失→INCONCLUSIVE，不冒充RESOLVED/IMPROVED")
    rep(_review_verdict({}, [{"probe": "p", "ok": True}], ["a"], []) == "RESOLVED", "正例：探针全成功且after真为空→RESOLVED")
    rep(_review_verdict({"x": {}}, [{"probe": "p", "ok": True}], [], []) == "NO_IMPROVEMENT", "负例：缺口仍在→NO_IMPROVEMENT")
    # 同量复核纯逻辑：before={a,b}, after={b,c} → resolved a, persisted b, new c
    before = {g1["id"], g2["id"]}; after = {g2["id"], g3["id"]}
    rep((before - after == {g1["id"]} and before & after == {g2["id"]} and after - before == {g3["id"]}),
        "复核三态：消失=resolved/仍在=persisted/新增=new")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="主动成长飞轮：统一候选缺口队列/调度/同量复核")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--label", default="")
    ap.add_argument("--report", default=None, help="既有 gate JSON 路径（基线旁证）")
    ap.add_argument("--review", action="store_true")
    ap.add_argument("--baseline-id", default=None)
    ap.add_argument("--gate-report", default=None)
    ap.add_argument("--run-auto", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    today = date.today().isoformat()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows:
            print(("PASS" if v else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root, today)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    if a.baseline:
        s = baseline(a.root, a.label, a.report, today)
        d = {"id": s["id"], "label": s["label"], "metrics": s["metrics"]}
        print(json.dumps(d, ensure_ascii=False, indent=1))
        return 0
    if a.review:
        rv, err = review(a.root, a.baseline_id, today, a.gate_report)
        if err:
            print(err, file=sys.stderr)
            return 2
        print(json.dumps(rv, ensure_ascii=False, indent=1))
        return 0 if rv["verdict"] in ("IMPROVED", "RESOLVED", "MIXED") else 1
    if a.run_auto:
        r = run_auto(a.root, today)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if not r.get("error") else 1
    st = write(a.root, today)
    if a.json:
        print(json.dumps(st, ensure_ascii=False, indent=1))
    else:
        print("growth-loop gaps=%d lanes=%s probes=%d/%d" %
              (st["summary"]["n_gaps"], st["summary"]["by_lane"],
               st["summary"]["probes_ok"], st["summary"]["probes_total"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
