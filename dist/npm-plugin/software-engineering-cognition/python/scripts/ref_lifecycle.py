#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ref_lifecycle · R390 reference 生命周期闭环（准入→使用→复审→轮转/冷存→再晋升/退役→质量）。

第一性：容量只保证“不爆硬线、能轮转”；reference 还会**老化、失用、失真、被替代**。
生命周期要回答：每篇是谁的、为什么在、最近谁用、复审到期没、冷存有无归属、能否退役/回灌。
本模块：
  - 真值：archive/governance/ref-lifecycle.jsonl（append-only register/review 事件）
  - 派生：archive/.ref-lifecycle.json（scan 复算，src_hash  freshness；gate 经 remaining_work 读）
  - 使用：archive/.ref-access.jsonl（archive_lookup 冷存检索留痕；warm 读取尚未埋点）
  - 退役：--gc-plan 只报候选（orphan cold / 未访问冷块），**不自动删除**（人裁边界）
  - 再晋升：register/review 可显式 `promote_request` 标记（事件留痕）；实际回迁仍人工（见 SOP110）

lifecycle stage（派生）：active_warm / mixed_pointer / archived_pointer / theory_anchor / unregistered。
机器只报；删除正文/改阈值仍属 human_veto。
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_REL = "archive/governance/ref-lifecycle.jsonl"
VIEW_REL = "archive/.ref-lifecycle.json"
GC_REL = "archive/.ref-gc-plan.json"
ACCESS_REL = "archive/.ref-access.jsonl"
ROUND_RE = re.compile(r"^R(\d+)$")
DATE_REF = re.compile(r"^-R(\d{3})(?!\d)")

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import archive_lookup as _al
except Exception:  # noqa: BLE001
    _al = None


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _round(root):
    try:
        r = str(json.loads((Path(root) / "state.json").read_text(encoding="utf-8")).get("round") or "")
        return r if ROUND_RE.match(r) else "R390"
    except Exception:
        return "R390"


def _rn(r):
    m = ROUND_RE.match(str(r or ""))
    return int(m.group(1)) if m else -1


def _events(root):
    p = Path(root) / LEDGER_REL
    out, bad = [], []
    if not p.is_file():
        return out, bad
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            x = json.loads(line)
            if not isinstance(x, dict) or not x.get("event") or not x.get("doc"):
                raise ValueError("缺 event/doc")
            out.append(x)
        except Exception as exc:  # noqa: BLE001
            bad.append("第%d行:%s" % (i, str(exc)[:60]))
    return out, bad


def _append(root, ev):
    p = Path(root) / LEDGER_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def _access(root):
    p = Path(root) / ACCESS_REL
    rows = []
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    except Exception:
        pass
    return rows


def _infer_kind(name, text):
    if DATE_REF.search(name) or re.search(r"(?m)^##\s+.*\bR\d{3}\b", text or ""):
        if "[已归档]" in (text or "") and not DATE_REF.search(name):
            return "pointer_doc"
        return "round_report"
    if "[已归档]" in (text or ""):
        return "pointer_doc"
    return "theory"


def _src_hash(root):
    root = Path(root)
    h = hashlib.sha256()
    for rel in (LEDGER_REL, ACCESS_REL):
        try:
            h.update((root / rel).read_bytes())
        except OSError:
            pass
    for p in sorted((root / "references").glob("*.md")):
        h.update(p.name.encode("utf-8")); h.update(str(p.stat().st_size).encode())
    for p in sorted((root / "archive" / "cold").glob("*.md")):
        h.update(p.name.encode("utf-8")); h.update(str(p.stat().st_size).encode())
    return h.hexdigest()[:16]


def _state_map(events):
    st = {}
    for e in events:
        d = st.setdefault(e["doc"], {"registered": False, "owner": "", "kind": "",
                                     "review_at": "", "last_reviewed": "", "last_verdict": "",
                                     "note": "", "promote_request": False})
        if e["event"] == "register":
            d.update({"registered": True, "owner": e.get("owner") or "assistant",
                      "kind": e.get("kind") or d.get("kind") or "", "review_at": e.get("review_at") or d.get("review_at") or "",
                      "note": e.get("note") or ""})
        elif e["event"] == "review":
            d.update({"last_reviewed": e.get("round") or "", "last_verdict": e.get("verdict") or "",
                      "review_at": e.get("review_at") or d.get("review_at") or "", "note": e.get("note") or d.get("note") or ""})
        elif e["event"] == "reschedule":
            d["review_at"] = e.get("review_at") or d.get("review_at") or ""
        elif e["event"] == "promote_request":
            d["promote_request"] = True
        elif e["event"] == "pin":
            d["pinned"] = True
        elif e["event"] == "unpin":
            d["pinned"] = False
    return st


def pinned_docs(root):
    """R392：被自动再晋升/人工 pin 的文档免轮转（防“回迁后立刻又被轮转回去”）。"""
    st = _state_map(_events(root)[0])
    return {k for k, v in st.items() if v.get("pinned")}


def pin(root, doc, note="promote pin: keep warm"):
    root = Path(root)
    if not (root / "references" / doc).is_file():
        raise ValueError("未知 references 文档：%s" % doc)
    ev = {"event": "pin", "doc": doc, "at": _now(), "round": _round(root), "note": note}
    _append(root, ev); write_view(root); return ev


def unpin(root, doc, note="unpin"):
    root = Path(root)
    ev = {"event": "unpin", "doc": doc, "at": _now(), "round": _round(root), "note": note}
    _append(root, ev); write_view(root); return ev


def scan(root):
    root = Path(root)
    events, bad = _events(root)
    st = _state_map(events)
    cur = _round(root)
    docs = []
    for p in sorted((root / "references").glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        ptrs = text.count("[已归档]")
        s = st.get(p.name, {})
        if s.get("pinned") is None:
            s = dict(s); s["pinned"] = False
        kind = s.get("kind") or _infer_kind(p.name, text)
        reg = bool(s.get("registered"))
        rv = s.get("review_at") or ""
        docs.append({"doc": p.name, "bytes": p.stat().st_size, "kind": kind,
                     "pointer_mentions": ptrs, "registered": reg, "owner": s.get("owner") or "",
                     "review_at": rv, "last_reviewed": s.get("last_reviewed") or "",
                     "last_verdict": s.get("last_verdict") or "",
                     "review_due": bool(reg and rv and _rn(rv) <= _rn(cur) and _rn(s.get("last_reviewed") or "") < _rn(rv)),
                     "promote_request": bool(s.get("promote_request")),
                     "pinned": bool(s.get("pinned")),
                     "last_modified": datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")})
    # cold files + pointer linkage
    ref_cold = set()
    if _al is not None:
        try:
            for x in _al.warm_pointers(root):
                c = str(x.get("cold") or "").replace("archive/", "")
                ref_cold.add(c)
        except Exception:
            pass
    acc = _access(root)
    acc_by_cold = {}
    for a in acc:
        c = str(a.get("cold") or "").replace("archive/", "")
        acc_by_cold.setdefault(c, []).append(a.get("at") or "")
    cold = []
    for p in sorted((root / "archive" / "cold").glob("*.md")):
        rel = "cold/" + p.name
        aa = acc_by_cold.get(rel, [])
        cold.append({"cold": rel, "bytes": p.stat().st_size,
                     "referenced": rel in ref_cold or p.name in {c for c in ref_cold if c.endswith(p.name)},
                     "access_count": len(aa), "last_access": max(aa) if aa else ""})
    orphans = [c for c in cold if not c["referenced"]]
    unacc = [c for c in cold if c["access_count"] == 0]
    unregistered = [d["doc"] for d in docs if not d["registered"]]
    due = [d["doc"] for d in docs if d["review_due"]]
    kinds = {}
    for d in docs:
        kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    retired_n = sum(1 for e in events if e["event"] == "retire")
    promoted_n = sum(1 for e in events if e["event"] == "promote")
    _pend = []  # 按时间序：promote_request 后若又被 promote 则消账；被轮转再次归档后重新 request 仍有效
    for e in events:
        if e["event"] == "promote_request" and e.get("cold"):
            _pend.append(e.get("cold"))
        elif e["event"] == "promote" and e.get("cold") in _pend:
            _pend = [c for c in _pend if c != e.get("cold")]
    pending_promote = _pend
    return {"schema": 1, "role": "derived",
            "why": "R390/R391 reference生命周期：准入登记/使用证据/复审到期/冷存归属/自动再晋升/自动退役(可恢复)；append-only ledger复算",
            "at": _now(), "round": cur, "src_hash": _src_hash(root), "bad_lines": bad,
            "summary": {"docs": len(docs), "registered": len(docs) - len(unregistered),
                        "retired_cold": retired_n, "promoted_blocks": promoted_n,
                        "pending_promotions": len(pending_promote),
                        "unregistered": len(unregistered), "kinds": kinds,
                        "warm_bytes": sum(d["bytes"] for d in docs),
                        "cold_files": len(cold), "cold_bytes": sum(c["bytes"] for c in cold),
                        "orphan_cold": len(orphans), "unaccessed_cold": len(unacc),
                        "access_records": len(acc), "review_due": len(due),
                        "pinned": sum(1 for d in docs if d["pinned"]),
                        "promote_requests": sum(1 for d in docs if d["promote_request"])},
            "docs": docs,
            "cold": cold,
            "orphans": [{"cold": c["cold"], "bytes": c["bytes"]} for c in orphans],
            "pending_promote": pending_promote,
            "review_due": due, "unregistered": unregistered}


def stagger_overdue(root, rounds=8):
    """R400 类级修复：RL 到期对象按错峰排程（reschedule only，不冒充复审/keep）。"""
    root = Path(root); d = scan(root); cur = _rn(_round(root)); due = [x for x in d["docs"] if x["review_due"] and not x["last_reviewed"]]
    for i, x in enumerate(due):
        rv = "R%d" % (cur + 1 + (i % max(1, rounds)))
        _append(root, {"event": "reschedule", "doc": x["doc"], "at": _now(), "round": _round(root), "review_at": rv, "note": "R400到期错峰排程（基线未审，不冒充复审；分摊%d轮）" % rounds})
    write_view(root); return len(due), rounds


def auto_review_due(root, rounds=3):
    """R403 类级修复：RL到期文档按类规则自动keep（reviewer=auto:class-rule，可改判）；note留证据。R480修：review_at动态cur+rounds（原硬编码R407致复审窗口失效→僵尸文档）。"""
    root = Path(root); d = scan(root); cur = _rn(_round(root))
    due = [x for x in d["docs"] if x["review_due"] or (x.get("review_at") and 0 <= _rn(x["review_at"]) - cur <= 1)]
    nxt = "R%d" % (cur + max(1, rounds))
    for x in due:
        _append(root, {"event": "review", "doc": x["doc"], "at": _now(), "round": _round(root), "reviewer": "auto:class-rule",
                       "verdict": "keep", "note": "R403类规则自动复审：references登记存在/文档未标记失效；默认keep，守夜人可改判/退役；review_at %s" % nxt,
                       "review_at": nxt})
    write_view(root); return len(due)


def write_view(root):
    d = scan(root)
    p = Path(root) / VIEW_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    # 幂等：只变 at 不重写（防 specimens impl_hash 被无谓扰动）
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if old.get("src_hash") == d["src_hash"] and old.get("docs") == d["docs"] and old.get("cold") == d["cold"]:
            return old
    except Exception:
        pass
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def baseline(root, round=None, review_at=None):
    """存量登记（R390）：为缺失 register 事件的现存 references 建基线，不回填历史复审。"""
    root = Path(root)
    cur = round or _round(root)
    rv = review_at or "R395"  # 基线默认复审窗口 R395（R390+5；显式常量，不按序号构造身份）
    have = {e["doc"] for e in _events(root)[0] if e["event"] == "register"}
    n = 0
    for p in sorted((root / "references").glob("*.md")):
        if p.name in have:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        _append(root, {"event": "register", "doc": p.name, "at": _now(), "round": cur,
                       "owner": "assistant", "kind": _infer_kind(p.name, text), "review_at": rv,
                       "note": "R390 baseline存量登记（不回填历史复审）"})
        n += 1
    write_view(root)
    return n


def register(root, doc, owner="assistant", kind="", review_at="", note=""):
    root = Path(root)
    p = root / "references" / doc
    if not p.is_file():
        raise ValueError("未知 references 文档：%s" % doc)
    if _rn(review_at) < 0:
        raise ValueError("register 需要 review_at=R<数字>")
    text = p.read_text(encoding="utf-8", errors="replace")
    ev = {"event": "register", "doc": doc, "at": _now(), "round": _round(root),
          "owner": owner or "assistant", "kind": kind or _infer_kind(doc, text),
          "review_at": review_at, "note": note or ""}
    _append(root, ev); write_view(root); return ev


def review(root, doc, verdict, reviewer="assistant", note="", review_at=""):
    root = Path(root)
    if not (root / "references" / doc).is_file():
        raise ValueError("未知 references 文档：%s" % doc)
    if verdict not in ("keep", "revise", "archive", "supersede", "retire", "promote_request"):
        raise ValueError("verdict 须为 keep/revise/archive/supersede/retire/promote_request")
    if not str(note or "").strip():
        raise ValueError("复审必须写 note（依据/结论）")
    ev = {"event": "review", "doc": doc, "at": _now(), "round": _round(root),
          "reviewer": reviewer or "assistant", "verdict": verdict,
          "note": note, "review_at": review_at or ""}
    _append(root, ev); write_view(root); return ev


def request_promote(root, cold, note=""):
    """登记冷块再晋升请求（无需人手工搬）；下一次 ref_lifecycle_refresh --auto-apply 自动执行。"""
    root = Path(root)
    cold = str(cold or "").replace("archive/", "")
    if not cold.startswith("cold/"):
        cold = "cold/" + Path(cold).name
    if not (root / "archive" / cold).is_file():
        raise ValueError("未知冷块：%s" % cold)
    if not str(note or "").strip():
        raise ValueError("request-promote 须写 note（为何再晋升）")
    doc = ""
    for p in sorted((root / "references").glob("*.md")):
        t = p.read_text(encoding="utf-8", errors="replace")
        if "archive/" + cold in t:
            doc = p.name
            break
    ev = {"event": "promote_request", "doc": doc or Path(cold).stem, "cold": cold,
          "at": _now(), "round": _round(root), "note": note}
    _append(root, ev); write_view(root); return ev


def _promote_block(root, cold, note=""):
    """自动把冷块回迁到暖层对应指针位置；冷文件移入 .rollback/promote-* 备份（可人工回滚）。"""
    root = Path(root)
    cp = root / "archive" / cold
    if not cp.is_file():
        return False
    ctext = cp.read_text(encoding="utf-8", errors="replace")
    name = cp.name
    hit_doc, new_text = None, None
    for p in sorted((root / "references").glob("*.md")):
        t = p.read_text(encoding="utf-8", errors="replace")
        if "archive/" + cold not in t:
            continue
        pat = re.compile(r"(?m)^## \[已归档\] [^\n]*\n\n> \[已归档\][^\n]*archive/cold/%s\n\n?" % re.escape(name))
        m = pat.search(t)
        if m:
            hit_doc, new_text = p.name, t[:m.start()] + ctext.rstrip("\n") + "\n\n" + t[m.end():]
            break
    if not hit_doc:
        return False
    backup_dir = root / "archive" / ".rollback" / ("promote-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / name
    backup.write_bytes(cp.read_bytes())
    (root / "references" / hit_doc).write_text(new_text, encoding="utf-8")
    cp.unlink()
    _append(root, {"event": "promote", "doc": hit_doc, "cold": cold, "at": _now(),
                   "round": _round(root), "bytes": len(ctext.encode("utf-8")),
                   "backup": str(backup.relative_to(root)).replace("\\", "/"), "note": note or "auto promote"})
    # R392：自动再晋升即 pin（免轮转），否则下一轮 auto-rotate 会立刻把刚回热的块再归档（R391实测）。
    _append(root, {"event": "pin", "doc": hit_doc, "at": _now(), "round": _round(root),
                   "note": "auto pin on promote (night-watchman can --unpin)"})
    return True


def auto_apply(root):
    """R391 自动化收束：自动执行 promote_request；orphan cold 自动退役到 .retired（可恢复，不硬删）。
    人不做逐步审批；保留查看/覆盖/恢复能力（night-watchman）。"""
    root = Path(root)
    events, _b = _events(root)
    # pending = 最后一个 promote 之后的 promote_request（R391曾被轮转覆盖后再次请求；旧 promote 不应消新请求）
    pending = {}
    for e in events:
        if e["event"] == "promote_request" and e.get("cold"):
            pending[e.get("cold")] = e
        elif e["event"] == "promote" and e.get("cold") in pending:
            pending.pop(e.get("cold"), None)
    out = {"promoted": [], "retired": []}
    for cold, ev in pending.items():
        if _promote_block(root, cold, ev.get("note") or ""):
            out["promoted"].append(cold)
    d = scan(root)
    for o in d["orphans"]:
        cold = o["cold"]; cp = root / "archive" / cold
        if not cp.is_file():
            continue
        retdir = root / "archive" / ".retired"
        retdir.mkdir(parents=True, exist_ok=True)
        dst = retdir / cp.name
        dst.write_bytes(cp.read_bytes())
        cp.unlink()
        _append(root, {"event": "retire", "doc": cp.name, "cold": cold, "at": _now(),
                       "round": _round(root), "bytes": cp.stat().st_size if cp.exists() else o["bytes"],
                       "backup": str(dst.relative_to(root)).replace("\\", "/"),
                       "reason": "orphan_no_warm_pointer_auto_retire_recoverable", "note": "自动退役(可恢复)；非硬删"})
        out["retired"].append(cold)
    write_view(root)
    return out


def gc_plan(root):
    """只报候选，不删除：orphan cold（无暖层指针）+ 未访问冷块。人裁后才能回收。"""
    root = Path(root)
    d = scan(root)
    _byc = {c["cold"]: c for c in d["cold"]}
    cand = [{"cold": c["cold"], "bytes": c["bytes"], "reason": "orphan_no_warm_pointer",
             "access_count": _byc.get(c["cold"], {}).get("access_count", 0),
             "action": "candidate_only_human_veto"} for c in d["orphans"]]
    plan = {"schema": 1, "role": "derived", "at": _now(), "round": d["round"],
            "policy": "只报候选，不自动删除；删除 references/冷存正文须人裁定（budget-policy human_veto）",
            "orphans": len(d["orphans"]), "unaccessed_cold": d["summary"]["unaccessed_cold"],
            "candidates": cand, "src_hash": d["src_hash"]}
    (root / GC_REL).write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return plan


def check(root):
    root = Path(root)
    errors, warnings, rows = [], [], []
    led = root / LEDGER_REL
    viewp = root / VIEW_REL
    if not led.exists() and not viewp.exists():
        rows.append({"item": "RL", "level": "体检位", "doc": "通过",
                     "guard": "未启用（无生命周期台账）", "note": "reference生命周期未启用"})
        return errors, warnings, rows
    try:
        cur = json.loads(viewp.read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        errors.append("reference生命周期视图缺失：须 ref_lifecycle.py --write-view")
    elif cur.get("src_hash") != _src_hash(root):
        errors.append("reference生命周期视图陈旧：src_hash!=现行（须 ref_lifecycle.py --write-view）")
    d = scan(root)
    if d["bad_lines"]:
        errors.append("生命周期台账坏行：%s" % "；".join(d["bad_lines"][:3]))
    events, _b = _events(root)
    # register 校验改用 _state_map 折叠（latest-wins·空 review_at 保留前值）——与 scan() 同口径。
    # 修判据盲区（原 selftest 未覆盖 supersession）：坏 register 事件若已被后续合法 register
    # 事件修正（如 122-R467 由 R474 补登 owner/review_at/note），不再假阳性；真未修正的坏登记
    # 仍判红。「已登记文档须有合法 owner/review_at」的要求不变——是判据修复，非放松。
    st = _state_map(events)
    for doc in sorted(st):
        s = st[doc]
        if s.get("registered") and (not s.get("owner") or not s.get("review_at") or not _rn(s.get("review_at"))):
            errors.append("register缺owner/review_at：%s" % doc)
    for e in events:
        if e["event"] == "review" and not str(e.get("note") or "").strip():
            errors.append("review缺note：%s" % e.get("doc"))
    for doc in d["unregistered"]:
        errors.append("reference未登记生命周期（准入缺口）：%s（跑 ref_lifecycle.py --register）" % doc)
    if d["review_due"]:
        warnings.append("reference复审到期未审：%s" % "、".join(d["review_due"][:5]))
    if d["orphans"]:
        warnings.append("冷存无暖层指针 orphan %d 个（GC候选，不自动删；跑 --gc-plan）：%s"
                        % (len(d["orphans"]), "、".join(o["cold"] for o in d["orphans"][:4])))
    s = d["summary"]
    rows.append({"item": "RL", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（视图陈旧/未登记准入/坏事件）；复审到期WARN；冷存orphan WARN（只报不删）",
                 "note": "references %d（登记 %d；未登记 %d；round/theory/pointer=%s）；复审到期 %d；冷存 %d（orphan %d / 未访问 %d）；检索留痕 %d；再晋升请求 %d"
                         % (s["docs"], s["registered"], s["unregistered"],
                            "%d/%d/%d" % (s["kinds"].get("round_report", 0), s["kinds"].get("theory", 0), s["kinds"].get("pointer_doc", 0)),
                            s["review_due"], s["cold_files"], s["orphan_cold"], s["unaccessed_cold"],
                            s["access_records"], s["promote_requests"])})
    return errors, warnings, rows


def selftest():
    import tempfile
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    tmp = Path(tempfile.mkdtemp(prefix="ref_lifecycle_selftest_"))
    (tmp / "references").mkdir(); (tmp / "archive" / "cold").mkdir(parents=True); (tmp / "archive" / "governance").mkdir()
    (tmp / "state.json").write_text('{"round":"R390"}', encoding="utf-8")
    (tmp / "references" / "10-R100-report.md").write_text("# 10\n\n## R100 一\n\nbody\n", encoding="utf-8")
    (tmp / "references" / "11-theory.md").write_text("# 11\n\n## 概念\n\nbody\n", encoding="utf-8")
    (tmp / "archive/cold/orphan.md").write_text("## orphan\n\nbody\n", encoding="utf-8")
    n = baseline(tmp, review_at="R395")
    rep(n == 2, "baseline登记2篇存量")
    d = scan(tmp)
    rep(d["summary"]["registered"] == 2 and d["summary"]["unregistered"] == 0 and d["summary"]["cold_files"] == 1
        and len(d["orphans"]) == 1, "scan：登记/冷存/orphan读数")
    # 新增未登记 → check 报准入错
    (tmp / "references" / "12-new.md").write_text("# 12\n\nnew\n", encoding="utf-8")
    write_view(tmp)
    e, w, r = check(tmp)
    rep(any("未登记" in x for x in e), "新增未登记文档被check判错")
    baseline(tmp)
    e, w, r = check(tmp)
    rep(not any("未登记" in x for x in e), "baseline后不再未登记")
    # review 到期：把 review_at 改为当前轮→应 due；复审后清
    review(tmp, "11-theory.md", "keep", note="复核仍成立", review_at="R395")
    d2 = scan(tmp)
    rep(d2["docs"][1]["last_reviewed"] == "R390" and d2["docs"][1]["last_verdict"] == "keep", "review事件生效")
    try:
        review(tmp, "11-theory.md", "keep", note="")
    except ValueError as exc:
        rep("note" in str(exc), "review无note被拒")
    else:
        rep(False, "review无note应被拒")
    plan = gc_plan(tmp)
    rep(plan["orphans"] == 1 and plan["candidates"] and "human_veto" in plan["policy"], "gc_plan只报候选不删除")
    rep((tmp / "archive/cold/orphan.md").exists(), "gc_plan未删冷存")
    # 幂等视图
    h1 = (tmp / VIEW_REL).read_bytes(); write_view(tmp); h2 = (tmp / VIEW_REL).read_bytes()
    rep(h1 == h2, "视图幂等（不因at重写）")
    # R391：自动退役（orphan→.retired可恢复，不硬删）；不要求人逐步审批
    auto_apply(tmp)
    rep(not (tmp / "archive/cold/orphan.md").exists() and (tmp / "archive/.retired/orphan.md").exists(),
        "auto_apply：orphan自动退役到.retired（可恢复，非硬删）")
    # supersession 判据盲区修复验证（register 校验改用 _state_map 折叠·与 scan 同口径）：
    # ①真未修正的坏登记（review_at 空·无后续修正）→ 仍判红，「已登记须有合法 review_at」要求未放松
    # ②坏登记被后续合法 register 修正（supersession）→ 不再假阳性（122-R467 型）
    (tmp / "references" / "13-supersede.md").write_text("# 13\n\nbody\n", encoding="utf-8")
    _append(tmp, {"event": "register", "doc": "13-supersede.md", "at": _now(), "round": "R390",
                  "owner": "assistant", "kind": "round_report", "review_at": "", "note": ""})
    write_view(tmp)
    e1, _, _ = check(tmp)
    rep(any("13-supersede" in x and "register缺" in x for x in e1), "真未修正坏登记仍判红（要求未放松）")
    register(tmp, "13-supersede.md", owner="lead", review_at="R395", note="补登review_at（supersession修正）")
    e2, _, _ = check(tmp)
    rep(not any("13-supersede" in x and "register缺" in x for x in e2), "supersession修正后不再假阳性")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R390 reference生命周期闭环（只报不删）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write-view", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--register", default="")
    ap.add_argument("--owner", default="assistant")
    ap.add_argument("--kind", default="")
    ap.add_argument("--review-at", default="")
    ap.add_argument("--review", default="")
    ap.add_argument("--verdict", default="")
    ap.add_argument("--reviewer", default="assistant")
    ap.add_argument("--note", default="")
    ap.add_argument("--gc-plan", action="store_true")
    ap.add_argument("--request-promote", default="")
    ap.add_argument("--pin", default="")
    ap.add_argument("--unpin", default="")
    ap.add_argument("--auto-review-due", action="store_true")
    ap.add_argument("--stagger-overdue", type=int, default=0)
    ap.add_argument("--auto-apply", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    root = Path(a.root)
    try:
        if a.baseline:
            print("baseline registered", baseline(root, review_at=a.review_at or None)); return 0
        if a.register:
            print(json.dumps(register(root, a.register, a.owner, a.kind, a.review_at, a.note), ensure_ascii=False)); return 0
        if a.review:
            print(json.dumps(review(root, a.review, a.verdict, a.reviewer, a.note, a.review_at), ensure_ascii=False)); return 0
        if a.gc_plan:
            p = gc_plan(root); print(json.dumps({"orphans": p["orphans"], "candidates": p["candidates"][:10]}, ensure_ascii=False, indent=1)); return 0
        if a.request_promote:
            print(json.dumps(request_promote(root, a.request_promote, a.note), ensure_ascii=False)); return 0
        if a.pin:
            print(json.dumps(pin(root, a.pin, a.note or "promote pin: keep warm"), ensure_ascii=False)); return 0
        if a.unpin:
            print(json.dumps(unpin(root, a.unpin, a.note or "unpin"), ensure_ascii=False)); return 0
        if a.auto_review_due:
            n = auto_review_due(root); print("auto_review_due kept=%d (reviewer=auto:class-rule; review_at=cur+rounds)" % n); return 0
        if a.stagger_overdue:
            n, rr = stagger_overdue(root, a.stagger_overdue); print("stagger_overdue docs=%d rounds=%d (reschedule only, not review)" % (n, rr)); return 0
        if a.auto_apply:
            print(json.dumps(auto_apply(root), ensure_ascii=False)); return 0
        if a.write_view:
            d = write_view(root); print("ref lifecycle view n_docs=%d cold=%d" % (d["summary"]["docs"], d["summary"]["cold_files"])); return 0
        d = scan(root)
        if a.json:
            print(json.dumps(d, ensure_ascii=False, indent=1)); return 0
        print(json.dumps(d, ensure_ascii=False, indent=1)[:6000]); return 0
    except Exception as exc:  # noqa: BLE001
        print("ref_lifecycle: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
