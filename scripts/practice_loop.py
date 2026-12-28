#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""practice_loop · R386 真实实践入口与验收闭环（Practice Intake Loop）。

第一性：认知插件如果只吸收自觉/自测，就只是在镜子里长肌肉。要“问渠那得清如许”，
必须有外部真实任务源源不断进入，并把“任务→交付→验收→认知/教训”走完：

    intake（真实来源+可验收标准） → deliver（可核证据） → decide（accepted/rejected
    + observer + outcome + cognition_ref 或 no_new_cognition_reason） → 认知飞轮

本模块是**唯一写入口**：所有事件 append-only 到 archive/governance/practice-loop.jsonl；
archive/.practice-loop.json 是派生视图（可复算/可陈旧/可被 gate 发现）。自测一律用临时根，
绝不往真实 ledger 写入自测样例（R378 的教训：自测污染采用证据）。

状态：open → delivered → accepted | rejected。未交付/未验收/已验收无认知回流都会被 check 抓出。
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_REL = "archive/governance/practice-loop.jsonl"
VIEW_REL = "archive/.practice-loop.json"
GROWTH_REL = "archive/governance/growth-ledger.md"
# 条目头形态单源（R493·失败回流）：R469 修了 absorption_depth.ENTRY_RE 的列表前缀
# 容忍，但 _ref_exists 自带 ^\*\* 形态漏列表形态条目（N-376/N-377 实测·阻断消费
# 登记）——形态枚举双源漂移（R469/N-158 同族）。形态单源于此（与 GROWTH_REL 同
# 居），absorption_depth.ENTRY_RE 改读本常量再导出；_ref_exists 复用 ENTRY_HEAD。
ENTRY_HEAD = r"(?:[-*][ \t]+)?\*\*"  # 可选列表前缀 + **（R469 容忍）
ENTRY_RE = re.compile(r"(?m)^" + ENTRY_HEAD + r"([NMDCR])-(\d+)([^）)\n]*)")
ID_RE = re.compile(r"^PR-(\d{3})$")
REF_RE = re.compile(r"^(N|M|D|C|R)-\d+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today():
    return datetime.date.today().isoformat()


def _round(root):
    try:
        d = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        return str(d.get("round") or "")
    except Exception:
        return ""


def _p(root, rel):
    return Path(root) / rel


def _events(root):
    p = _p(root, LEDGER_REL)
    out, bad = [], []
    if not p.is_file():
        return out, bad
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            x = json.loads(line)
            if not isinstance(x, dict) or not x.get("event") or not x.get("id"):
                raise ValueError("缺 event/id")
            out.append(x)
        except Exception as exc:  # noqa: BLE001
            bad.append("第%d行：%s" % (i, str(exc)[:80]))
    return out, bad


def _append(root, ev):
    p = _p(root, LEDGER_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
    write_view(root)
    return ev


def _fold(events):
    items = {}
    for e in events:
        t, pid = e.get("event"), e.get("id")
        if t == "intake":
            it = {k: e.get(k) for k in ("id", "title", "context", "acceptance", "source",
                                         "requester", "owner", "due", "round", "project", "at")}
            it["project"] = e.get("project") or "unassigned"  # R388：旧记录缺失时兼容，不篡改历史
            it["status"] = "open"
            it["events"] = [e]
            items[pid] = it
        elif t in ("delivery", "decision") and pid in items:
            items[pid]["events"].append(e)
            if t == "delivery":
                items[pid]["delivery"] = {k: e.get(k) for k in ("evidence", "summary", "at", "round")}
                items[pid]["status"] = "delivered"
            else:
                items[pid]["decision"] = {k: e.get(k) for k in
                                          ("decision", "evidence", "outcome", "observer",
                                           "cognition_ref", "no_new_cognition_reason",
                                           "lesson", "reuse_refs", "at", "round")}
                items[pid]["status"] = e.get("decision") or "decided"
    return [items[k] for k in sorted(items)]


def _learning_ok(d):
    return bool((d.get("cognition_ref") or "").strip()
                or (d.get("no_new_cognition_reason") or "").strip())


def write_view(root):
    root = Path(root)
    events, bad = _events(root)
    items = _fold(events)
    counts = {}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    closed = [it for it in items if it["status"] in ("accepted", "rejected")]
    looped = [it for it in closed if it.get("decision") and _learning_ok(it["decision"])]
    # R387：验收独立性/复用可见——assistant自验收不是外部独立验收；不得混报。
    ext_acc = [it for it in closed if it.get("decision")
               and str(it["decision"].get("observer") or "").strip().lower()
               not in ("assistant", "self", "internal", "")]
    asst_acc = [it for it in closed if it not in ext_acc]
    reused = [it for it in closed if it.get("decision")
              and _clean_list(it["decision"].get("reuse_refs"))]
    overdue = [it["id"] for it in items if it["status"] in ("open", "delivered")
               and it.get("due") and it["due"] < _today()]
    projects = {}
    for it in items:
        pj = it.get("project") or "unassigned"
        projects[pj] = projects.get(pj, 0) + 1
    view = {"schema": 1, "role": "derived",
            "why": "R386/R387 PIL（Practice Intake Loop）：intake→deliver→decide→认知/教训；PIL台账登记≠首次实践（R1起所有轮次/产物本就是实践）；append-only ledger的派生视图，不手改",
            "at": _now(), "src_hash": _src_hash(root), "n": len(items),
            "counts": counts, "projects": projects, "closed": len(closed), "closed_with_learning": len(looped),
            "external_acceptance": len(ext_acc), "assistant_acceptance": len(asst_acc),
            "reused_decisions": len(reused),
            "overdue": overdue, "bad_lines": bad, "items": items}
    p = _p(root, VIEW_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    # R386：视图幂等——ledger未变时保留旧字节/at，避免每次execute-all刷新at把
    # verdict.impl_hash 扰动→specimens 状态每轮被判陈旧（实测 changed=.practice-loop.json）。
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if (old.get("src_hash") == view["src_hash"] and old.get("items") == view["items"]
                and old.get("bad_lines") == view["bad_lines"]):
            return old
    except Exception:
        pass
    p.write_text(json.dumps(view, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return view


def _src_hash(root):
    h = hashlib.sha256()
    p = _p(root, LEDGER_REL)
    try:
        h.update(p.read_bytes())
    except OSError:
        pass
    return h.hexdigest()[:16]


def load(root):
    return json.loads(_p(root, VIEW_REL).read_text(encoding="utf-8"))


def _ref_exists(root, ref):
    try:
        t = _p(root, GROWTH_REL).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    # R493 修复：复用 ENTRY_HEAD（R469 列表前缀容忍·形态单源）＋编号边界（防
    # N-377 误配 N-3770 前缀）。旧 ^\*\* 形态漏列表形态条目（N-376/N-377 实测）。
    return bool(re.search(r"(?m)^" + ENTRY_HEAD + re.escape(ref) + r"(?![0-9])[（(]?", t))


def _clean_list(v):
    if isinstance(v, str):
        v = [x.strip() for x in re.split(r"[；;\n]+", v) if x.strip()]
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def intake(root, title, context, acceptance, source="mcp", requester="", owner="assistant",
           due=None, round=None, project="unassigned"):
    root = Path(root)
    project = str(project or "unassigned").strip() or "unassigned"
    title, context = str(title or "").strip(), str(context or "").strip()
    acceptance = _clean_list(acceptance)
    source, requester = str(source or "").strip(), str(requester or "").strip()
    owner = str(owner or "").strip()
    due = str(due or "").strip()
    if not title or not context:
        raise ValueError("intake 需要 title 与 context（真实任务是什么、为何而来）")
    if not acceptance:
        raise ValueError("intake 需要至少一条可验收标准 acceptance（无标准=不可验收）")
    if not source or not requester:
        raise ValueError("intake 需要 source 与 requester（真实来源必须可追溯；禁止自测样例）")
    if not owner or not _DATE_RE.match(due):
        raise ValueError("intake 需要 owner 与 YYYY-MM-DD 的 due（未规划不得入队）")
    evs, _bad = _events(root)
    ids = [int(m.group(1)) for e in evs if e.get("event") == "intake"
           for m in [ID_RE.match(str(e.get("id")))] if m]
    pid = "PR-%03d" % ((max(ids) if ids else 0) + 1)
    ev = {"event": "intake", "id": pid, "at": _now(), "round": round or _round(root),
          "title": title, "context": context, "acceptance": acceptance, "project": project,
          "source": source, "requester": requester, "owner": owner, "due": due}
    return _append(root, ev)


def _latest(root, pid):
    items = {it["id"]: it for it in _fold(_events(root)[0])}
    if pid not in items:
        raise ValueError("未知实践任务 %s" % pid)
    return items[pid]


def deliver(root, pid, evidence, summary="", round=None):
    root = Path(root)
    it = _latest(root, pid)
    if it["status"] != "open":
        raise ValueError("%s 当前状态=%s，只有 open 才能交付" % (pid, it["status"]))
    evidence = _clean_list(evidence)
    if not evidence:
        raise ValueError("deliver 需要可核证据 evidence（交付必须有证据）")
    ev = {"event": "delivery", "id": pid, "at": _now(), "round": round or _round(root),
          "evidence": evidence, "summary": str(summary or "").strip()}
    return _append(root, ev)


def decide(root, pid, decision, evidence, outcome, observer,
           cognition_ref="", no_new_cognition_reason="", lesson="", round=None,
           reuse_refs=None):
    root = Path(root)
    it = _latest(root, pid)
    if it["status"] != "delivered":
        raise ValueError("%s 当前状态=%s，须先 deliver 再验收" % (pid, it["status"]))
    decision = str(decision or "").strip()
    if decision not in ("accepted", "rejected"):
        raise ValueError("decision 只能是 accepted/rejected")
    evidence = _clean_list(evidence)
    outcome, observer = str(outcome or "").strip(), str(observer or "").strip()
    ref = str(cognition_ref or "").strip()
    reason = str(no_new_cognition_reason or "").strip()
    if not evidence or not outcome or not observer:
        raise ValueError("decide 需要 evidence/outcome/observer（谁验收、结果是什么、证据在哪）")
    if not (ref or reason):
        raise ValueError("验收必须沉淀认知：cognition_ref（N/M/D/C/R）或 no_new_cognition_reason 二选一")
    if ref:
        if not REF_RE.match(ref):
            raise ValueError("cognition_ref 格式应为 N/M/D/C/R-<数字>")
        if not _ref_exists(root, ref):
            raise ValueError("cognition_ref=%s 不在 growth-ledger：不得引用不存在的认知" % ref)
    # R387：reuse_refs 可显式引用既有认知或已验收PIL任务（跨任务复用证据）；不存在即拒。
    reuse = _clean_list(reuse_refs)
    evs_now = _events(root)[0]
    prior_pids = {str(x.get("id")) for x in _fold(evs_now)
                  if x.get("status") in ("accepted", "rejected") and x.get("id") != pid}
    for rr in reuse:
        if REF_RE.match(rr):
            if not _ref_exists(root, rr):
                raise ValueError("reuse_refs 引用 %s 不在 growth-ledger" % rr)
        elif ID_RE.match(rr):
            if rr not in prior_pids:
                raise ValueError("reuse_refs 引用 %s 不是已验收PIL任务" % rr)
        else:
            raise ValueError("reuse_refs 元素须为 N/M/D/C/R-编号或已验收PR-编号：%s" % rr)
    ev = {"event": "decision", "id": pid, "at": _now(), "round": round or _round(root),
          "decision": decision, "evidence": evidence, "outcome": outcome,
          "observer": observer, "cognition_ref": ref,
          "no_new_cognition_reason": reason, "lesson": str(lesson or "").strip(),
          "reuse_refs": reuse}
    return _append(root, ev)


def check(root):
    """门禁侧：视图新鲜 + 事件结构/闭环完整性；WARN 仅逾期。"""
    root = Path(root)
    errors, warnings, rows = [], [], []
    led, viewp = _p(root, LEDGER_REL), _p(root, VIEW_REL)
    if not led.exists() and not viewp.exists():
        rows.append({"item": "PL", "level": "体检位", "doc": "通过",
                     "guard": "未启用（无实践台账）", "note": "实践闭环未启用（0真实任务）"})
        return errors, warnings, rows
    events, bad = _events(root)
    if bad:
        errors.append("实践闭环台账有坏行：%s" % "；".join(bad[:3]))
    try:
        cur = json.loads(viewp.read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        errors.append("实践闭环视图缺失：须跑 practice_loop.py --write-view")
    elif cur.get("src_hash") != _src_hash(root):
        errors.append("实践闭环视图陈旧：src_hash != 现行台账（须 --write-view）")
    seen, delivered, decided = {}, set(), set()
    for e in events:
        t, pid = e.get("event"), str(e.get("id") or "")
        if t == "intake":
            if pid in seen:
                errors.append("实践任务重号：%s" % pid)
            seen[pid] = e
            for k in ("title", "context", "source", "requester", "owner", "due"):
                if not str(e.get(k) or "").strip():
                    errors.append("实践任务 %s intake缺%s" % (pid, k))
            if not _clean_list(e.get("acceptance")):
                errors.append("实践任务 %s 无可验收标准 acceptance" % pid)
            if e.get("due") and not _DATE_RE.match(str(e.get("due"))):
                errors.append("实践任务 %s due 非YYYY-MM-DD" % pid)
        elif t == "delivery":
            if pid not in seen: errors.append("实践任务 %s 未intake先delivery" % pid)
            if pid in delivered: errors.append("实践任务 %s 重复delivery" % pid)
            delivered.add(pid)
            if not _clean_list(e.get("evidence")):
                errors.append("实践任务 %s delivery无可核evidence" % pid)
        elif t == "decision":
            if pid not in seen: errors.append("实践任务 %s 未intake先decision" % pid)
            if pid not in delivered: errors.append("实践任务 %s 未delivery先decision" % pid)
            if pid in decided: errors.append("实践任务 %s 已decision不可重复验收" % pid)
            decided.add(pid)
            if e.get("decision") not in ("accepted", "rejected"):
                errors.append("实践任务 %s decision非法：%s" % (pid, e.get("decision")))
            for k in ("evidence", "outcome", "observer"):
                if k == "evidence":
                    if not _clean_list(e.get(k)):
                        errors.append("实践任务 %s decision无evidence" % pid)
                elif not str(e.get(k) or "").strip():
                    errors.append("实践任务 %s decision缺%s" % (pid, k))
            ref = str(e.get("cognition_ref") or "").strip()
            reason = str(e.get("no_new_cognition_reason") or "").strip()
            if not (ref or reason):
                errors.append("实践任务 %s 验收未沉淀认知（缺cognition_ref且无no_new_cognition_reason）" % pid)
            if ref:
                if not REF_RE.match(ref):
                    errors.append("实践任务 %s cognition_ref格式非法：%s" % (pid, ref))
                elif not _ref_exists(root, ref):
                    errors.append("实践任务 %s cognition_ref=%s 不在growth-ledger" % (pid, ref))
            # R387：reuse_refs 校验（只允许既有认知或已验收PIL任务，防“假复用”）
            rrefs = _clean_list(e.get("reuse_refs"))
            for rr in rrefs:
                if REF_RE.match(rr):
                    if not _ref_exists(root, rr):
                        errors.append("实践任务 %s reuse_refs=%s 不在growth-ledger" % (pid, rr))
                elif ID_RE.match(rr):
                    if rr == pid or not any(x.get("id") == rr and x.get("event") == "decision"
                                            and x.get("decision") in ("accepted", "rejected")
                                            for x in events if x.get("id") != pid):
                        errors.append("实践任务 %s reuse_refs=%s 不是已验收PIL任务" % (pid, rr))
                else:
                    errors.append("实践任务 %s reuse_refs元素非法：%s" % (pid, rr))
    items = _fold(events)
    today = _today()
    od = [it["id"] for it in items if it["status"] in ("open", "delivered")
          and it.get("due") and it["due"] < today]
    if od:
        warnings.append("实践任务逾期未验收：%s" % "、".join(od[:5]))
    cnt = {}
    for it in items:
        cnt[it["status"]] = cnt.get(it["status"], 0) + 1
    looped = sum(1 for it in items if it["status"] in ("accepted", "rejected")
                 and it.get("decision") and _learning_ok(it["decision"]))
    ext = sum(1 for it in items if it["status"] in ("accepted", "rejected")
              and str((it.get("decision") or {}).get("observer") or "").strip().lower()
              not in ("assistant", "self", "internal", ""))
    reused = sum(1 for it in items if it["status"] in ("accepted", "rejected")
                 and _clean_list((it.get("decision") or {}).get("reuse_refs")))
    rows.append({"item": "PL", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（视图陈旧/未交付先验收/验收无证据/无认知回流/假引用/假复用/坏行）；逾期WARN；open报数",
                 "note": "PIL登记任务 %d（open %d / delivered %d / accepted %d / rejected %d）；projects %d；验收含认知回流 %d；外部observer验收 %d（assistant内部验收 %d）；含复用声明 %d；逾期 %d"
                         % (len(items), cnt.get("open", 0), cnt.get("delivered", 0),
                            cnt.get("accepted", 0), cnt.get("rejected", 0),
                            len({(it.get("project") or "unassigned") for it in items}), looped,
                            ext, len([it for it in items if it["status"] in ("accepted", "rejected")]) - ext,
                            reused, len(od))})
    return errors, warnings, rows


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    tmp = Path(tempfile.mkdtemp(prefix="practice_selftest_"))
    (tmp / "archive" / "governance").mkdir(parents=True)
    (tmp / "state.json").write_text('{"round":"R386"}', encoding="utf-8")
    (tmp / "archive/governance/growth-ledger.md").write_text("**C-1（R386）** 测试认知\n", encoding="utf-8")
    # ① 正常闭环：intake→deliver→decide accepted 引 C-1
    a = intake(tmp, "SELFTEST-DO-NOT-POLLUTE", "来自用户/外部会话的真实请求", ["可核验收1"], source="user",
               requester="user", due="2099-01-01")
    rep(a["id"] == "PR-001", "PR-001 自动编号")
    deliver(tmp, "PR-001", ["证据：diff/命令输出"], "已交付")
    decide(tmp, "PR-001", "accepted", ["验收命令 exit=0"], "达到验收标准", "assistant", cognition_ref="C-1")
    v = load(tmp)
    rep(v["n"] == 1 and v["counts"].get("accepted") == 1 and v["closed_with_learning"] == 1
        and v.get("projects", {}).get("unassigned") == 1,
        "正常闭环：accepted且有认知回流/project默认unassigned可计数")
    e, w, r = check(tmp)
    rep(e == [], "正常闭环 gate check 0 error")
    # ② 未交付先验收 → 拒
    intake(tmp, "任务B", "ctx", ["a"], source="user", requester="user", due="2099-01-01")
    try:
        decide(tmp, "PR-002", "accepted", ["ev"], "ok", "assistant", no_new_cognition_reason="已有X覆盖")
    except ValueError as exc:
        rep("先 deliver" in str(exc) or "须先 deliver" in str(exc), "未交付先验收被拒")
    else:
        rep(False, "未交付先验收应被拒")
    # ③ 验收无认知/无理由 → 拒
    deliver(tmp, "PR-002", ["ev"])
    try:
        decide(tmp, "PR-002", "accepted", ["ev"], "ok", "assistant")
    except ValueError as exc:
        rep("沉淀认知" in str(exc), "验收无认知回流被拒")
    else:
        rep(False, "验收无认知回流应被拒")
    # ④ 引用不存在认知 → 拒
    try:
        decide(tmp, "PR-002", "accepted", ["ev"], "ok", "assistant", cognition_ref="C-999")
    except ValueError as exc:
        rep("不在 growth-ledger" in str(exc), "引用不存在认知被拒")
    else:
        rep(False, "引用不存在认知应被拒")
    # ④b 引用不存在复用/未验收任务 → 拒
    try:
        decide(tmp, "PR-002", "accepted", ["ev"], "ok", "assistant",
               no_new_cognition_reason="已有覆盖", reuse_refs=["PR-404"])
    except ValueError as exc:
        rep("reuse_refs" in str(exc), "假复用（未验收PIL任务）被拒")
    else:
        rep(False, "假复用应被拒")
    # ④c 合法复用声明 + 无新认知理由 → 通过
    decide(tmp, "PR-002", "accepted", ["ev"], "ok", "assistant",
           no_new_cognition_reason="已有C-1覆盖，无新认知", reuse_refs=["C-1", "PR-001"])
    v2 = load(tmp)
    rep(v2["n"] == 2 and v2["reused_decisions"] == 1 and v2["external_acceptance"] == 0
        and v2["assistant_acceptance"] == 2,
        "跨任务复用计数/外部observer=0与assistant内验计数分离")
    e2, w2, r2 = check(tmp)
    rep(e2 == [], "复用声明通过gate check")
    # ⑤ 无验收标准 intake → 拒
    try:
        intake(tmp, "任务C", "ctx", [], source="user", requester="user", due="2099-01-01")
    except ValueError as exc:
        rep("验收标准" in str(exc), "无验收标准 intake 被拒")
    else:
        rep(False, "无验收标准 intake 应被拒")
    # ⑥ 自测绝不写真实台账（唯一标题哨兵）
    rp = Path(DEFAULT_ROOT) / LEDGER_REL
    rep((not rp.exists()) or "SELFTEST-DO-NOT-POLLUTE" not in rp.read_text(encoding="utf-8", errors="replace"),
        "自测只写临时根（不污染真实ledger）")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R386 真实实践入口与验收闭环")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--intake", action="store_true")
    ap.add_argument("--deliver", default="")
    ap.add_argument("--decide", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--context", default="")
    ap.add_argument("--acceptance", action="append", default=[])
    ap.add_argument("--source", default="cli")
    ap.add_argument("--requester", default="")
    ap.add_argument("--project", default="unassigned")
    ap.add_argument("--owner", default="assistant")
    ap.add_argument("--due", default="")
    ap.add_argument("--summary", default="")
    ap.add_argument("--evidence", action="append", default=[])
    ap.add_argument("--decision", default="")
    ap.add_argument("--outcome", default="")
    ap.add_argument("--observer", default="")
    ap.add_argument("--cognition-ref", default="")
    ap.add_argument("--no-new-cognition-reason", default="")
    ap.add_argument("--lesson", default="")
    ap.add_argument("--reuse-ref", action="append", default=[])
    ap.add_argument("--round", default="")
    ap.add_argument("--write-view", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        return 0 if ok else 1
    root = Path(a.root)
    try:
        if a.intake:
            rec = intake(root, a.title, a.context, a.acceptance, a.source, a.requester,
                         a.owner, a.due, a.round or None, project=a.project)
            print(json.dumps(rec, ensure_ascii=False, indent=1)); return 0
        if a.deliver:
            rec = deliver(root, a.deliver, a.evidence, a.summary, a.round or None)
            print(json.dumps(rec, ensure_ascii=False, indent=1)); return 0
        if a.decide:
            rec = decide(root, a.decide, a.decision, a.evidence, a.outcome, a.observer,
                         a.cognition_ref, a.no_new_cognition_reason, a.lesson, a.round or None,
                         reuse_refs=a.reuse_ref)
            print(json.dumps(rec, ensure_ascii=False, indent=1)); return 0
        if a.write_view:
            v = write_view(root); print("practice view written n=%d" % v["n"]); return 0
        v = load(root)
        print(json.dumps(v, ensure_ascii=False, indent=1)[:6000]); return 0
    except Exception as exc:  # noqa: BLE001
        print("practice_loop: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
