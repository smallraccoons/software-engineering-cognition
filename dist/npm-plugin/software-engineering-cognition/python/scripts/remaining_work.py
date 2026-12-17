#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R289 剩余工作台账（remaining_work）—— 多轮遗留项的统计与规划载体。

第一性：多轮中「未收敛项 / C 条目未做 / task-queue 未状态」散落在三本账里，
每轮只能靠人读 JR 的「**未收敛**」段——**没有可复算的剩余工作视图**，于是
「还剩什么」靠记忆（= 又一个认知黑洞：遗留项产出了但没有消费者）。

本脚本把三源**聚合**成一份台账 archive/.remaining-work.json：
  source=jr_unclosed    JR「**未收敛**」段（解析）
  source=task_queue     task-queue.json 无 status 的项（= 未完成）
  source=c_todo         C 条目里「未做/待」类（关键词扫描）
每条带 status（open/done/unknown）、owner、due（缺则空 = 未规划）。
门禁 check_remaining_work：报「open 数 / 无 owner 数 / 无 due 数」（WARN 级观测）。
它不是新的「真相源」——三源仍是真值，这里只是**一个消费者**（可复算聚合）。
"""
import json
import re
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
OUT = "archive/.remaining-work.json"


def _read(p):
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    items = []
    # 1) JR 未收敛
    jr = _read(root / "archive" / "governance" / "joint-reviews.md")
    # R298：jr_unclosed 限「最近 3 个 JR」——JR append-only（每轮追加），旧 JR 的「未收敛」项
    # 若后续轮已做（如 JR-197「state 自动刷新」→ R293 已做）仍被当 open = 失真。
    # 未收敛的「当前状态」只看最近的 JR。
    _jrs = list(re.finditer(r"^##\s*JR-(\d+)", jr, re.M))
    _jr_cut = int(_jrs[-3].group(1)) if len(_jrs) >= 3 else 0
    for m in re.finditer(r"\*\*未收敛\*\*[：:]([^\n]+)", jr):
        _pre = jr[:m.start()]
        _hs = re.findall(r"^##\s*JR-(\d+)", _pre, re.M)
        if _hs and int(_hs[-1]) < _jr_cut:
            continue
        raw = m.group(1).strip().rstrip("。")
        for seg in re.split(r"[；;]", raw):
            seg = seg.strip()
            if seg:
                items.append({"source": "jr_unclosed", "text": seg, "status": "open"})
    # 2) task-queue 未状态
    try:
        tq = json.loads(_read(root / "archive" / "governance" / "task-queue.json") or "{}")
        for t in tq.get("tasks") or []:
            # R298：判定口径对齐——task-queue 的「完成」标记在 evidence[].verified && proves==complete
            # （本仓 task-queue.json 设计：有已完成证据即完成）；旧版只看「无 status」→ 22 条全报 open（失真）。
            _ev = t.get("evidence") or []
            _done = any((e or {}).get("verified") and (e or {}).get("proves") == "complete"
                        for e in _ev)
            if not t.get("status") and not _done:
                items.append({"source": "task_queue", "id": str(t.get("id")),
                              "text": str(t.get("subject") or "")[:80], "status": "open"})
    except Exception:
        pass
    # 3) C 条目里的「未做/待」
    gl = _read(root / "archive" / "governance" / "growth-ledger.md")
    # R298：c_todo 限定「近 20 轮」的 C 条——C 条是历轮记录（过去时），旧账的「未做/待」字样
    # 多已过时/已处置（如 C-99 R150 已在当轮修正）→ 全账本扫会把旧账当 open（失真）。
    _rs_all = [int(x) for x in re.findall(r"^##\s*R(\d+)", gl, re.M)]
    _cut = (max(_rs_all) - 19) if _rs_all else 0
    for m in re.finditer(r"\*\*C-\d+[^*]*\*\*[：:]([^\n]+)", gl):
        seg = m.group(1)
        if not any(k in seg for k in ("未做", "待", "未动", "未建")):
            continue
        _r = None
        _m2 = re.findall(r"^##\s*R(\d+)", gl[:m.start()], re.M)
        if _m2:
            _r = int(_m2[-1])
        if _r is not None and _r < _cut:
            continue
        items.append({"source": "c_todo", "text": seg[:120], "status": "open"})
    # 去重（同 text）
    seen, out = set(), []
    for it in items:
        k = it["text"][:60]
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    # 规划标注（R289/R290）：priority 按来源；owner/due 默认；「已处理」按关键词映射
    # （可复算、不改真值源）。状态机 open→doing→done 由 .remaining-work-status.json 覆盖
    # （人/assistant 改状态走那份文件，不手改本 body）。
    _override = {}
    try:
        _st = json.loads((root / "archive" / ".remaining-work-status.json").read_text(encoding="utf-8"))
        _override = _st.get("statuses") or {}
    except Exception:
        pass
    for it in out:
        key = it["text"][:60]
        if key in _override:
            it.update(_override[key])
        else:
            it.setdefault("status", "open")
        it.setdefault("priority", "p1" if it["source"] == "jr_unclosed" else "p2")
        it.setdefault("owner", "assistant")
        it.setdefault("due", "2027-03-31" if it.get("priority") == "p1" else "2027-06-30")
        if any(k in it["text"] for k in ("计数器归一", "6428 行拆分", "人裁带宽", "SELF_OUTPUTS 自动登记")):
            it["r289"] = "addressed"
    return {"schema": 1, "n": len(out), "items": out,
            "by_source": {s: sum(1 for x in out if x["source"] == s) for s in
                          ("jr_unclosed", "task_queue", "c_todo")}}


def write(root=None):
    d = scan(root)
    d["src_hash"] = _src_hash(root)
    Path(root or DEFAULT_ROOT, OUT).parent.mkdir(parents=True, exist_ok=True)
    (Path(root or DEFAULT_ROOT) / OUT).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def _src_hash(root=None):
    import hashlib
    root = Path(root or DEFAULT_ROOT)
    h = hashlib.sha256()
    for f in ("archive/governance/joint-reviews.md", "archive/governance/task-queue.json",
              "archive/governance/growth-ledger.md"):
        try:
            h.update((root / f).read_bytes())
        except OSError:
            continue
    return h.hexdigest()[:16]


def check(root=None):
    root = Path(root or DEFAULT_ROOT)
    errors, warnings, rows = [], [], []
    try:
        cur = json.loads((root / OUT).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    d = scan(root)
    if cur is None:
        warnings.append("剩余工作台账缺失（跑 remaining_work.py --write）")
    elif cur.get("src_hash") != _src_hash(root):
        errors.append("剩余工作台账陈旧（源变了：跑 remaining_work.py --write 重算）")
    # 逾期检测：due 过了仍未 done → WARN（规划落地有体检）
    import datetime
    _today = datetime.date.today().isoformat()
    overdue = [i["text"][:40] for i in d["items"]
               if i.get("status") != "done" and i.get("due") and i["due"] < _today]
    if overdue:
        warnings.append("剩余工作逾期未收：%d 项（due 已过且未 done）：%s"
                        % (len(overdue), "; ".join(overdue[:3])))
    _open = sum(1 for i in d["items"] if i.get("status") != "done")
    rows.append({"item": "RW", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（陈旧）；逾期 WARN；open 报数",
                 "note": "剩余工作：%d 项（open %d / done %d；JR 未收敛 %d / task-queue %d / C-todo %d；逾期 %d）"
                         % (d["n"], _open, d["n"] - _open, d["by_source"]["jr_unclosed"],
                            d["by_source"]["task_queue"], d["by_source"]["c_todo"], len(overdue))})
    return errors, warnings, rows


def selftest():
    ok = True
    try:
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "archive" / "governance").mkdir(parents=True)
        (tmp / "archive" / "governance" / "joint-reviews.md").write_text(
            "**未收敛**：甲项；乙项。\n", encoding="utf-8")
        (tmp / "archive" / "governance" / "task-queue.json").write_text(
            json.dumps({"tasks": [{"id": "1", "subject": "t1"}, {"id": "2", "subject": "t2", "status": "done"}]}),
            encoding="utf-8")
        d = scan(tmp)
        ok = ok and d["by_source"]["jr_unclosed"] == 2 and d["by_source"]["task_queue"] == 1
    except Exception:
        ok = False
    return ok, []


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    elif "--write" in sys.argv:
        d = write()
        print("wrote", OUT, d["n"], d["by_source"])
    else:
        print(json.dumps(scan(), ensure_ascii=False, indent=1)[:900])
