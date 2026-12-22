# -*- coding: utf-8 -*-
"""外源暂存/并入（R372 自 harvest.py 拆出）：来源收集与证据可解析性。

边界不变：暂存区只读累积，promote 仅收证据可解析条目，其余留在暂存并报数。
本模块通过已加载的 harvest 模块复用 _norm/_load 等既有实现，不另建真相源。
"""
import io
import json
import os


HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
EXTERNAL = os.path.join(SKILL, "references", "external-inbox.json")


def _h():
    import harvest
    return harvest


def _external_path():
    return os.path.join(_h().SKILL, "references", "external-inbox.json")


def collect_external(project=None, only=None):
    """收非默认源认知到独立暂存区（累积，不动主队列）。"""
    h = _h()
    import sources
    external = EXTERNAL
    prev = {}
    if os.path.exists(external):
        try:
            prev = json.load(io.open(external, encoding="utf-8"))
        except (OSError, ValueError):
            prev = {}
    out = {"version": 1,
           "note": "外源认知暂存：由 harvest --external 写入。这些条目来自本仓之外的"
                   "实践（同级 skill / git log / 其他宿主），尚未被本项目裁定。"
                   "并入主队列须显式 --promote，且须带本项目的落位判定。",
           "collected_at": h.datetime.now().strftime("%Y-%m-%d %H:%M"),
           "sources": dict(prev.get("sources") or {}),
           "entries": list(prev.get("entries") or [])}
    seen = set(h._norm(e.get("text") or "") for e in out["entries"])
    items = sources.collect(project or os.getcwd(), enabled=only)
    iso = h._isolation_tokens()
    blocked = 0
    for it in items:
        if h._has_personal_data(it.get("text") or "", iso):
            blocked += 1
            continue
        k = h._norm(it["text"])
        if k in seen:
            continue
        seen.add(k)
        src = (it.get("evidence") or {}).get("source") or "?"
        out["sources"][src] = out["sources"].get(src, 0) + 1
        out["entries"].append({"text": it["text"],
                               "evidence": it.get("evidence") or {},
                               "at": it.get("at") or ""})
    out["blocked_last_run"] = blocked
    os.makedirs(os.path.dirname(external), exist_ok=True)
    io.open(external, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def _evidence_resolvable(ev, project=None):
    """并入判据：证据须可解析到实体（peer/路径存在），否则留暂存并报数。"""
    ev = ev or {}
    f = (ev.get("file") or "").strip()
    if not f:
        return False, "无 file 字段（证据不可机检）"
    base, _, _anchor = f.partition("#")
    import peers as _P
    peer = (ev.get("peer") or "").strip()
    cands = []
    if peer:
        root, _how, state = _P.locate(peer)
        if state == "available" and root:
            cands.append(str(root / base.split("/", 1)[-1]) if base.startswith(peer + "/")
                         else str(root / base))
    base_peer, _, rest = base.partition("/")
    r2, _h2, s2 = _P.locate(base_peer)
    if s2 == "available" and r2 and rest:
        cands.append(str(r2 / rest))
    cands.append(base if os.path.isabs(base) else os.path.join(project or os.getcwd(), base))
    for c in cands:
        if os.path.exists(c):
            return True, "证据可解析：%s" % c
    return False, "证据指称落空（试过 %d 个位置）" % len(cands)


def promote_external(project=None, only=None, dry=False):
    """显式并入：仅证据可解析者入选；暂存只读，回流回执，不静默丢失。"""
    h = _h()
    external = EXTERNAL
    inbox = {}
    if os.path.exists(external):
        inbox = json.load(io.open(external, encoding="utf-8"))
    entries = inbox.get("entries") or []
    if only:
        only = {x.strip() for x in only.split(",") if x.strip()}
    q = h._load()
    cand, held = [], []
    for it in entries:
        ev = it.get("evidence") or {}
        src = ev.get("source") or "?"
        if only and src not in only and (ev.get("peer") or "") not in only:
            continue
        ok, why = _evidence_resolvable(ev, project)
        if not ok:
            held.append({"source": src, "text": it.get("text", "")[:60], "why": why})
            continue
        rec = dict(it)
        rec["origin"] = "external:%s" % (ev.get("peer") or src)
        rec["promoted_at"] = h.datetime.now().strftime("%Y-%m-%d %H:%M")
        cand.append(rec)
    added, skipped = (0, [])
    reflow_r = None
    if not dry:
        added, skipped = h._append_entries(q, cand, origin="external")
        h._save(q)
        try:
            import reflow as _rf
            reflow_r = _rf.apply(apply_write=True)
        except Exception as _exc:
            reflow_r = {"error": str(_exc)[:160]}
    return {"inbox_total": len(entries), "candidates": len(cand), "added": added,
            "skipped": skipped, "held": held, "queue_total": len(q["entries"]),
            "dry": dry, "reflow": reflow_r}
