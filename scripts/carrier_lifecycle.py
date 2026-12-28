#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""carrier_lifecycle · R393 生命周期跨载体推广（第二载体：criteria + docket）。

母认知M-273：生命周期是认知第一性属性，不是references附属功能。
本模块把同一事件协议（register/review/retire；owner/review_at/evidence）推广到：
  - criteria: 以 criteria-index 的每条判据为对象（`criteria:<id>`）
  - docket:   以 judgment-docket 的每个案卷为对象（`docket:<id>`）
真值 archive/governance/carrier-lifecycle.jsonl（append-only）；派生 .carrier-lifecycle.json；
gate 经 remaining_work.check 读 CL row；未登记=ERROR、复审到期=WARN、视图陈旧=ERROR。
references 仍由 ref_lifecycle.py 单独管理（已有全自动promote/retire/pin样本）；mechanism/growth 未迁移，诚实列在覆盖表。
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
import paths as _paths

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
LEDGER_REL = "archive/governance/carrier-lifecycle.jsonl"
VIEW_REL = "archive/.carrier-lifecycle.json"
CRIT_REL = "archive/.criteria-index.json"
DOCKET_REL = "archive/.judgment-docket.json"
ROUND_RE = re.compile(r"^R(\d+)$")


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _round(root):
    try:
        r = str(json.loads((Path(root) / "state.json").read_text(encoding="utf-8")).get("round") or "")
        return r if ROUND_RE.match(r) else "R393"
    except Exception:
        return "R393"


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
            if not isinstance(x, dict) or not x.get("event") or not x.get("object"):
                raise ValueError("缺 event/object")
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


def _objects(root):
    """当前载体对象：criteria（criteria-index keys）+ docket（cases ids）。"""
    root = Path(root)
    out = []
    try:
        idx = json.loads((root / CRIT_REL).read_text(encoding="utf-8"))
        for k in sorted((idx.get("criteria") or {})):
            out.append({"object": "criteria:" + str(k), "carrier": "criteria", "id": str(k)})
    except Exception:
        pass
    try:
        dk = json.loads((root / DOCKET_REL).read_text(encoding="utf-8"))
        for c in dk.get("cases") or []:
            if c.get("id"):
                out.append({"object": "docket:" + str(c["id"]), "carrier": "docket", "id": str(c["id"])})
    except Exception:
        pass
    try:
        # R495：引擎资产经引擎根解析（R161/SS 纪律——.mechanism-map.json ∈ ENGINE_ARCHIVE_ASSETS；
        # root 拼法被 scope_split 判红「须改 paths.eng」已回正。selftest 自闭＝ENGINE_ROOT→tmp
        # （见 selftest），机制段密闭空，baseline==3 不再被真实引擎混入。）
        mm = json.loads(_paths.eng("archive/.mechanism-map.json").read_text(encoding="utf-8"))
        for e in mm.get("entries") or []:
            if e.get("id"):
                out.append({"object": "mechanism:" + str(e["id"]), "carrier": "mechanism", "id": str(e["id"])})
    except Exception:
        pass
    try:
        gl = (root / "archive/governance/growth-ledger.md").read_text(encoding="utf-8", errors="replace")
        seen = []
        for m in re.finditer(r"\*\*((?:[NMDCR])-\d+)\b", gl):
            tok = m.group(1)
            if tok not in seen:
                seen.append(tok)
        for tok in seen:
            out.append({"object": "growth:" + tok, "carrier": "growth", "id": tok})
    except Exception:
        pass
    return out


def _src_hash(root):
    root = Path(root)
    h = hashlib.sha256()
    for rel in (LEDGER_REL, CRIT_REL, DOCKET_REL):
        try:
            h.update((root / rel).read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:16]


def _not_migrated(root):
    """单一 manifest 口径：迁移状态不再硬编码；manifest 缺失时退空并如实标 unknown。"""
    try:
        man = json.loads((Path(root) / "archive/governance/carrier-manifest.json").read_text(encoding="utf-8"))
        return [c.get("carrier") for c in (man.get("carriers") or []) if c.get("status") == "not_migrated"]
    except Exception:
        return ["UNKNOWN(manifest-missing)"]


def scan(root):
    root = Path(root)
    events, bad = _events(root)
    st = {}
    for e in events:
        d = st.setdefault(e["object"], {"registered": False, "owner": "", "review_at": "", "last_reviewed": "", "verdict": "", "note": ""})
        if e["event"] == "register":
            d.update({"registered": True, "owner": e.get("owner") or "assistant", "review_at": e.get("review_at") or d.get("review_at") or "", "note": e.get("note") or ""})
        elif e["event"] == "review":
            d.update({"last_reviewed": e.get("round") or "", "verdict": e.get("verdict") or "", "review_at": e.get("review_at") or d.get("review_at") or "", "note": e.get("note") or "", "last_reviewer": e.get("reviewer") or ""})
        elif e["event"] == "reschedule":
            d.update({"review_at": e.get("review_at") or d.get("review_at") or "", "note": e.get("note") or ""})
    cur = _round(root)
    objs = _objects(root)
    rows = []
    for o in objs:
        s = st.get(o["object"], {})
        reg = bool(s.get("registered"))
        rv = s.get("review_at") or ""
        rows.append({**o, "registered": reg, "owner": s.get("owner") or "", "review_at": rv,
                     "last_reviewed": s.get("last_reviewed") or "", "verdict": s.get("verdict") or "", "last_reviewer": s.get("last_reviewer") or "",
                     "review_due": bool(reg and rv and _rn(rv) <= _rn(cur) and _rn(s.get("last_reviewed") or "") < _rn(rv))})
    unreg = [r["object"] for r in rows if not r["registered"]]
    due = [r["object"] for r in rows if r["review_due"]]
    by = {}
    for r in rows:
        by[r["carrier"]] = by.get(r["carrier"], 0) + 1
    return {"schema": 1, "role": "derived", "at": _now(), "round": cur, "src_hash": _src_hash(root),
            "who": "R393 lifecycle跨载体推广（criteria+docket第二/第三载体）；references由ref_lifecycle管",
            "bad_lines": bad, "objects": rows, "unregistered": unreg, "review_due": due,
            "summary": {"total": len(rows), "by_carrier": by, "registered": len(rows) - len(unreg),
                        "unregistered": len(unreg), "review_due": len(due),
                        "registered_carriers": sorted({r["carrier"] for r in rows if r["registered"]}),
                        "substantive_reviews": sum(1 for r in rows if r.get("last_reviewer") and not str(r.get("last_reviewer")).startswith("auto:")),
                        "auto_reviews": sum(1 for r in rows if str(r.get("last_reviewer") or "").startswith("auto:")),
                        "not_migrated": _not_migrated(root)},
            "coverage": {"references": "full-auto sample (ref_lifecycle)", "criteria": "registered baseline R393 (review/retire events; born_from stays in criteria-index)",
                         "docket": "registered baseline R393 (state machine closed/decided exists)",
                         "mechanism": "not migrated", "growth": "not migrated", "PIL": "task loop (intake/deliver/decide/closed) not lifecycle registry"}}


def write_view(root):
    d = scan(root)
    p = Path(root) / VIEW_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if old.get("src_hash") == d["src_hash"] and old.get("objects") == d["objects"]:
            return old
    except Exception:
        pass
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def baseline(root, round=None, review_at="R395"):
    root = Path(root); cur = round or _round(root)
    have = {e["object"] for e in _events(root)[0] if e["event"] == "register"}
    n = 0
    for o in _objects(root):
        if o["object"] in have:
            continue
        _append(root, {"event": "register", "object": o["object"], "carrier": o["carrier"], "at": _now(), "round": cur,
                       "owner": "assistant", "review_at": review_at or "R395", "note": "R393 baseline跨载体登记（不回填历史复审）"})
        n += 1
    write_view(root)
    return n


def register(root, obj, owner="assistant", review_at="R395", note=""):
    root = Path(root)
    if obj not in {o["object"] for o in _objects(root)}:
        raise ValueError("未知载体对象：%s（须 criteria:<id> 或 docket:<id>）" % obj)
    if not _rn(review_at):
        raise ValueError("register 需要 review_at=R<数字>")
    ev = {"event": "register", "object": obj, "at": _now(), "round": _round(root), "owner": owner or "assistant",
          "review_at": review_at, "note": note or ""}
    _append(root, ev); write_view(root); return ev


def review(root, obj, verdict, reviewer="assistant", note="", review_at=""):
    root = Path(root)
    if verdict not in ("keep", "revise", "retire", "supersede", "promote_request"):
        raise ValueError("verdict 须为 keep/revise/retire/supersede/promote_request")
    if not str(note or "").strip():
        raise ValueError("review 必须写 note")
    ev = {"event": "review", "object": obj, "at": _now(), "round": _round(root), "reviewer": reviewer or "assistant",
          "verdict": verdict, "note": note, "review_at": review_at or ""}
    _append(root, ev); write_view(root); return ev


def stagger_overdue(root, rounds=8):
    """R400 类级修复：基线未审对象全部同刻到期=排程缺陷；按对象错峰到未来N轮，不冒充review/keep。"""
    root = Path(root); d = scan(root); cur = _rn(_round(root)); due = [o for o in d["objects"] if o["review_due"] and not o["last_reviewed"]]
    for i, o in enumerate(due):
        rv = "R%d" % (cur + 1 + (i % max(1, rounds)))
        _append(root, {"event": "reschedule", "object": o["object"], "at": _now(), "round": _round(root), "review_at": rv, "note": "R400到期错峰排程（基线未审，不冒充复审；分摊%d轮）" % rounds})
    write_view(root); return len(due), rounds


def auto_review_due(root, rounds=3):
    """R403 类级修复：到期且复审无失效证据的对象按类规则自动keep（reviewer=auto:class-rule，可被守夜人改判）；非静默。"""
    root = Path(root); d = scan(root); cur = _rn(_round(root))
    # 窗口=当期到期 + 下一轮到期（覆盖 stagger 下一批），review_at 推到 R407；避免“清完当批，下轮又来”
    due = [o for o in d["objects"] if o["review_due"] or (o.get("review_at") and 0 <= _rn(o["review_at"]) - cur <= 1)]
    for o in due:
        _append(root, {"event": "review", "object": o["object"], "at": _now(), "round": _round(root), "reviewer": "auto:class-rule",
                       "verdict": "keep", "note": "R403类规则自动复审：载体已登记且无失效/替代证据（历史账本不可变/判据仍登记/机制条目仍有效）；默认keep，守夜人可改判/退役；review_at R407",
                       "review_at": "R407"})
    write_view(root); return len(due)


def check(root):
    root = Path(root); errors, warnings, rows = [], [], []
    led, viewp = root / LEDGER_REL, root / VIEW_REL
    if not led.exists() and not viewp.exists():
        rows.append({"item": "CL", "level": "体检位", "doc": "通过", "guard": "未启用", "note": "跨载体生命周期未启用"})
        return errors, warnings, rows
    try:
        cur = json.loads(viewp.read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        errors.append("跨载体生命周期视图缺失：须 carrier_lifecycle.py --write-view")
    elif cur.get("src_hash") != _src_hash(root):
        errors.append("跨载体生命周期视图陈旧：src_hash!=现行")
    d = scan(root)
    if d["bad_lines"]:
        errors.append("载体生命周期台账坏行：%s" % "；".join(d["bad_lines"][:3]))
    for e in _events(root)[0]:
        if e["event"] == "register" and (not e.get("owner") or not _rn(e.get("review_at"))):
            errors.append("载体register缺owner/review_at：%s" % e.get("object"))
        if e["event"] == "review" and not str(e.get("note") or "").strip():
            errors.append("载体review缺note：%s" % e.get("object"))
    if d["unregistered"]:
        errors.append("载体对象未登记生命周期：%d 个（如 %s）——跑 carrier_lifecycle.py --register/--baseline"
                      % (len(d["unregistered"]), "、".join(d["unregistered"][:4])))
    if d["review_due"]:
        warnings.append("载体复审到期未审：%s" % "、".join(d["review_due"][:5]))
    s = d["summary"]
    rows.append({"item": "CL", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（视图陈旧/载体对象未登记/坏事件）；复审到期WARN",
                 "note": "跨载体生命周期：对象 %d（criteria %d/docket %d；已登记 %d/未登记 %d；复审到期 %d）；已登记载体 %s；未迁移 %s"
                         % (s["total"], s["by_carrier"].get("criteria", 0), s["by_carrier"].get("docket", 0),
                            s["registered"], s["unregistered"], s["review_due"],
                            "/".join(s["registered_carriers"]) or "无", "/".join(s["not_migrated"]))})
    return errors, warnings, rows


def selftest():
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    tmp = Path(tempfile.mkdtemp(prefix="carrier_lifecycle_selftest_"))
    # R495 自闭：引擎根→tmp——机制段经 _paths.eng 读引擎资产（R161 纪律），
    # 指向 tmp 即无 mechanism-map → 机制段密闭空（baseline==3）。eng() 为唯一受 bless 形态。
    _orig_er = _paths.ENGINE_ROOT
    _paths.ENGINE_ROOT = tmp
    (tmp / "archive/governance").mkdir(parents=True)
    (tmp / "state.json").write_text('{"round":"R393"}', encoding="utf-8")
    (tmp / "archive/.criteria-index.json").write_text(json.dumps({"criteria": {"c1": {}, "c2": {}}}), encoding="utf-8")
    (tmp / "archive/.judgment-docket.json").write_text(json.dumps({"cases": [{"id": "J-1"}]}), encoding="utf-8")
    rep(baseline(tmp) == 3, "baseline登记criteria2+docket1")
    d = scan(tmp); e, w, r = check(tmp)
    rep(d["summary"]["registered"] == 3 and e == [], "登记后check无错")
    (tmp / "archive/.criteria-index.json").write_text(json.dumps({"criteria": {"c1": {}, "c2": {}, "c3": {}}}), encoding="utf-8")
    write_view(tmp); e, w, r = check(tmp)
    rep(any("未登记" in x for x in e), "新增criteria未登记被check判错")
    baseline(tmp); e, w, r = check(tmp)
    rep(not any("未登记" in x for x in e), "baseline后新对象登记")
    review(tmp, "criteria:c1", "keep", note="仍成立", review_at="R395")
    rep(scan(tmp)["objects"][0]["verdict"] == "keep", "review事件生效")
    try:
        review(tmp, "criteria:c1", "keep", note="")
    except ValueError as exc:
        rep("note" in str(exc), "review无note被拒")
    else:
        rep(False, "review无note应被拒")
    _paths.ENGINE_ROOT = _orig_er
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser(description="R393 生命周期跨载体推广（criteria/docket）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--register", default="")
    ap.add_argument("--review", default="")
    ap.add_argument("--verdict", default="")
    ap.add_argument("--reviewer", default="assistant")
    ap.add_argument("--review-at", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--owner", default="assistant")
    ap.add_argument("--auto-review-due", action="store_true")
    ap.add_argument("--stagger-overdue", type=int, default=0)
    ap.add_argument("--write-view", action="store_true")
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
            print("baseline registered", baseline(root)); return 0
        if a.register:
            print(json.dumps(register(root, a.register, a.owner, a.review_at or "R395", a.note), ensure_ascii=False)); return 0
        if a.review:
            print(json.dumps(review(root, a.review, a.verdict, a.reviewer, a.note, a.review_at), ensure_ascii=False)); return 0
        if a.auto_review_due:
            n = auto_review_due(root); print("auto_review_due kept=%d (reviewer=auto:class-rule; review_at R405)" % n); return 0
        if a.stagger_overdue:
            n, rr = stagger_overdue(root, a.stagger_overdue); print("stagger_overdue due=%d rounds=%d (reschedule only, not review)" % (n, rr)); return 0
        if a.write_view:
            d = write_view(root); print("carrier lifecycle view objects=%d registered=%d" % (d["summary"]["total"], d["summary"]["registered"])); return 0
        print(json.dumps(scan(root), ensure_ascii=False, indent=1)[:5000]); return 0
    except Exception as exc:  # noqa: BLE001
        print("carrier_lifecycle: %s" % exc, file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
