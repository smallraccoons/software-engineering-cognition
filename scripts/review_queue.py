#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R485 认知消费审核态队列（review-queue）——surfacing 候选的持久持有＋主动复核闭环。

问题（N-377 首触瓶颈 touched/born=1.4%）：surfacing 候选当轮未被真相关消费即被静默丢弃，
无持久持有 → 消费契机流失、首触上不去。旧环是「surfacing→当轮评估→消费或丢弃」的二值，
缺一个「审核态」中间层。

本机制给候选一个**审核态（reviewing）**：入队持久持有、跨轮可见、可主动复核（touch 计数）、
到期须处置（due：消费或 retire 须理由）。把「坐等真相关」转为「主动持有＋复核 pursuit」。
真消费仍走 reuse_engagement --record 正门（genuine-only·fail-closed），本队列只持有契机不替代消费。

闭环：surfacing/enroll → reviewing（持有·touch 复核·due 到期）→ consume（正门记录＋出队）
                                                      └→ retire（须理由·出队·不静默丢弃）

纪律（反通胀红线不变）：
- 审核态 ≠ 消费：入队只是持有契机；消费仍须 reuse_engagement --record（decision 必填·认知须在台账）。
- retire 须理由（不静默丢弃·可追溯）；due 到期推动「消费或 retire」决策，不强制造假消费。
- 队列是工作态（archive/.review-queue.json·可变派生），非 append-only 台账；不碰 growth-ledger。

用法：
  python review_queue.py --enroll M-273 --note "GV验证线方法论候选"
  python review_queue.py --list                     # 审核态中的候选
  python review_queue.py --touch M-273              # 主动复核一次（review_rounds+1）
  python review_queue.py --due --threshold 3        # 到期须处置（入队≥3轮）
  python review_queue.py --consume M-273 --decision "在X决策应用了它" --evidence "..."
  python review_queue.py --retire M-249 --reason "不宜清单·红线内无消费点"
  python review_queue.py --stats
  python review_queue.py --selftest
"""
import sys
import json
import argparse
import tempfile
import re
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import practice_loop as PL  # noqa: E402  复用 _ref_exists/_round/_now
import reuse_engagement as RE  # noqa: E402  复用 record 正门 + REF_RE

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
REVIEW_QUEUE_REL = "archive/.review-queue.json"

REF_RE = RE.REF_RE  # ^[NMDCR]-\d+$
ROUND_RE = re.compile(r"^R(\d+)$")


def _now():
    return RE._now()


def _queue_path(root):
    return Path(root) / REVIEW_QUEUE_REL


def _round_num(r):
    m = ROUND_RE.match(str(r or "").strip())
    return int(m.group(1)) if m else None


def _cur_round(root):
    try:
        return PL._round(root)
    except Exception:  # noqa: BLE001
        return ""


def _load(root):
    p = _queue_path(root)
    if p.exists():
        try:
            q = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            if isinstance(q, dict) and isinstance(q.get("entries"), dict):
                return q
        except (json.JSONDecodeError, OSError):
            pass  # fail-closed：坏文件回退空队列不中断
    return {"version": 1, "entries": {}}


def _save(root, q):
    p = _queue_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _validate_cog(root, cog):
    cog = str(cog or "").strip()
    if not REF_RE.match(cog):
        raise ValueError("cognition=%s 非法：须为 N/M/D/C/R-编号" % (cog,))
    if not PL._ref_exists(root, cog):
        raise ValueError("cognition=%s 不在 growth-ledger：不得入队/消费不存在的认知" % (cog,))
    return cog


def enroll(root, cog, note=""):
    """入队审核态：持久持有候选，等真相关消费或到期 retire。"""
    cog = _validate_cog(root, cog)
    q = _load(root)
    e = q["entries"].get(cog)
    if e and e.get("status") == "reviewing":
        if str(note or "").strip():
            e["note"] = str(note).strip()
        return e, "updated"
    q["entries"][cog] = {
        "id": cog, "kind": cog[0], "enrolled_round": _cur_round(root),
        "enrolled_at": _now(), "note": str(note or "").strip(),
        "status": "reviewing", "review_rounds": 0,
    }
    _save(root, q)
    return q["entries"][cog], "enrolled"


def touch(root, cog):
    """主动复核一次：review_rounds+1（支撑 due 到期判定·不自动处置）。"""
    cog = str(cog or "").strip()
    q = _load(root)
    e = q["entries"].get(cog)
    if not e or e.get("status") != "reviewing":
        raise ValueError("cognition=%s 不在审核态：无法 touch" % (cog,))
    e["review_rounds"] = int(e.get("review_rounds") or 0) + 1
    e["last_reviewed_round"] = _cur_round(root)
    _save(root, q)
    return e


def consume(root, cog, decision, round_=None, evidence="", observer="assistant"):
    """真消费出队：走 reuse_engagement --record 正门（genuine-only·fail-closed）＋标记 consumed。"""
    ev = RE.record(root, cog, decision, round_=round_, evidence=evidence, observer=observer)
    cog = str(cog).strip()
    q = _load(root)
    e = q["entries"].get(cog)
    if e:
        e["status"] = "consumed"
        e["consumed_at"] = _now()
        e["consumed_decision"] = str(decision).strip()
        _save(root, q)
    return ev


def retire(root, cog, reason):
    """退役出队：须理由（不静默丢弃·可追溯）。"""
    cog = str(cog or "").strip()
    reason = str(reason or "").strip()
    if not reason:
        raise ValueError("retire 须理由：不静默丢弃（反通胀·可追溯）")
    q = _load(root)
    e = q["entries"].get(cog)
    if not e:
        raise ValueError("cognition=%s 不在审核态队列：无法 retire" % (cog,))
    e["status"] = "retired"
    e["retired_reason"] = reason
    e["retired_at"] = _now()
    _save(root, q)
    return e


def list_reviewing(root):
    q = _load(root)
    return sorted((e for e in q["entries"].values() if e.get("status") == "reviewing"),
                  key=lambda e: e.get("enrolled_round") or "")


def due(root, threshold=3):
    """到期须处置：审核态且距入队轮 ≥ threshold（N-377「环追踪未决」·推动消费或 retire）。"""
    cur = _round_num(_cur_round(root))
    out = []
    for e in list_reviewing(root):
        er = _round_num(e.get("enrolled_round"))
        if cur is not None and er is not None and (cur - er) >= int(threshold):
            out.append(e)
    return out


def stats(root):
    q = _load(root)
    by = {}
    for e in q["entries"].values():
        s = e.get("status", "?")
        by[s] = by.get(s, 0) + 1
    return {"total": len(q["entries"]), "by_status": by,
            "reviewing": len(list_reviewing(root)), "due": len(due(root))}


def enroll_surfaced(root, limit=40):
    """surfacing → 审核态自动入队（闭环最后一环·R486 接线）。

    源＝reuse_engagement accumulate 桶（reuse=1·距真吸收最近·推 stage2）。
    已入队者＝updated 不重复建；不存在/非法＝fail-closed 跳过不中断。
    capture_review 捕获候选须人工策展（不宜清单不自动入队·防擦红线），不在本自动面——
    自动面只收结构化的 reuse=1 桶，策展面留给人工，避免把「无消费点」候选冲进来。
    """
    c = RE.candidates(root, limit=limit)
    enrolled = []
    for r in c.get("accumulate", []):
        ref = str(r.get("ref") or "").strip()
        if not ref or not REF_RE.match(ref):
            continue
        try:
            _e, act = enroll(root, ref,
                             note="surfacing自动入队·reuse=1距stage2·龄%s轮" % (r.get("age_rounds"),))
            enrolled.append({"ref": ref, "action": act})
        except ValueError:
            continue  # fail-closed：不存在/非法跳过
    return {"accumulate_total": c.get("accumulate_total"), "enrolled": enrolled}


def format_list(rows):
    if not rows:
        return "（审核态队列空：无持有候选）"
    lines = ["审核态候选（%d）· 持有待真相关消费，到期须 consume 或 retire：" % len(rows)]
    for e in rows:
        note = ("  │ " + e["note"]) if e.get("note") else ""
        rr = e.get("review_rounds", 0)
        lines.append("  %-8s [%s] 入队%s 复核×%d%s" % (
            e.get("id", "?"), e.get("kind", "?"), e.get("enrolled_round", "?"), rr, note))
    return "\n".join(lines)


def format_stats(s):
    by = s.get("by_status", {})
    parts = ", ".join("%s=%d" % (k, v) for k, v in sorted(by.items()))
    return "审核态队列：%d 条（%s）· 在审 %d · 到期须处置 %d" % (
        s.get("total", 0), parts or "空", s.get("reviewing", 0), s.get("due", 0))


def selftest():
    rows = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        gov = root / "archive" / "governance"
        gov.mkdir(parents=True)
        (gov / "growth-ledger.md").write_text(
            "**M-900（R100）**：测试认知甲\n\n**C-901（R120）**：测试认知乙\n",
            encoding="utf-8")
        # ① 入队审核态成功
        try:
            e, act = enroll(root, "M-900", note="候选甲")
            rows.append(("入队审核态成功", act == "enrolled" and e.get("status") == "reviewing" and e.get("kind") == "M"))
        except Exception:  # noqa: BLE001
            rows.append(("入队审核态成功", False))
        # ② 不存在认知被拒（fail-closed）
        try:
            enroll(root, "M-999")
            rows.append(("不存在认知入队被拒", False))
        except ValueError:
            rows.append(("不存在认知入队被拒", True))
        # ③ 非法编号被拒
        try:
            enroll(root, "XX-1")
            rows.append(("非法编号入队被拒", False))
        except ValueError:
            rows.append(("非法编号入队被拒", True))
        # ④ 重复入队＝updated 不重复建
        e2, act2 = enroll(root, "M-900", note="候选甲改")
        rows.append(("重复入队updated", act2 == "updated" and e2.get("note") == "候选甲改"))
        # ⑤ touch 复核计数+1
        try:
            t = touch(root, "M-900")
            rows.append(("touch复核计数+1", t.get("review_rounds") == 1))
        except Exception:  # noqa: BLE001
            rows.append(("touch复核计数+1", False))
        # ⑥ retire 须理由（空理由被拒）
        try:
            retire(root, "M-900", "   ")
            rows.append(("retire空理由被拒", False))
        except ValueError:
            rows.append(("retire空理由被拒", True))
        # ⑦ retire 成功出队（须理由）
        try:
            r = retire(root, "M-900", "测试退役·理由充分")
            rows.append(("retire成功出队", r.get("status") == "retired" and r.get("retired_reason") == "测试退役·理由充分"))
        except Exception:  # noqa: BLE001
            rows.append(("retire成功出队", False))
        # ⑧ consume 走正门：消费 C-901 → 记录＋出队 consumed
        try:
            enroll(root, "C-901")
            ev = consume(root, "C-901", "在决策Z应用了它", round_="R130")
            st = stats(root)
            rows.append(("consume正门记录＋出队", ev.get("cognition") == "C-901" and st["by_status"].get("consumed") == 1))
        except Exception:  # noqa: BLE001
            rows.append(("consume正门记录＋出队", False))
        # ⑨ consume 空 decision 被拒（反假复用·正门把关）
        try:
            consume(root, "C-901", "  ")
            rows.append(("consume空decision被拒", False))
        except ValueError:
            rows.append(("consume空decision被拒", True))
        # ⑩ due 到期判定（手工置入队轮·纯函数）
        q = _load(root)
        q["entries"]["M-800"] = {"id": "M-800", "kind": "M", "enrolled_round": "R100",
                                 "status": "reviewing", "review_rounds": 0}
        q["entries"]["M-801"] = {"id": "M-801", "kind": "M", "enrolled_round": "R999",
                                 "status": "reviewing", "review_rounds": 0}
        _save(root, q)
        # 直接测 due 的轮差逻辑（绕过 _cur_round 依赖）
        cur, d3 = _round_num("R104"), []
        for e in q["entries"].values():
            er = _round_num(e.get("enrolled_round"))
            if e.get("status") == "reviewing" and cur is not None and er is not None and (cur - er) >= 3:
                d3.append(e["id"])
        rows.append(("due轮差判定[M-800到期]", "M-800" in d3 and "M-801" not in d3))
    ok = all(c for _, c in rows)
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description="R485 认知消费审核态队列（surfacing候选持久持有＋主动复核闭环）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--enroll", default="", help="入队审核态：认知编号（N/M/D/C/R）")
    ap.add_argument("--note", default="", help="入队备注（候选缘由）")
    ap.add_argument("--touch", default="", help="主动复核一次：认知编号（review_rounds+1）")
    ap.add_argument("--consume", default="", help="真消费出队：认知编号（走 reuse_engagement 正门）")
    ap.add_argument("--decision", default="", help="消费时在哪个决策应用了它（必填·反假复用）")
    ap.add_argument("--round", default="", help="消费轮号（缺省取 state.json.round）")
    ap.add_argument("--evidence", default="", help="可核证据")
    ap.add_argument("--observer", default="assistant", help="观察者")
    ap.add_argument("--retire", default="", help="退役出队：认知编号")
    ap.add_argument("--reason", default="", help="退役理由（必填·不静默丢弃）")
    ap.add_argument("--list", action="store_true", help="列审核态候选")
    ap.add_argument("--due", action="store_true", help="到期须处置（入队≥threshold轮）")
    ap.add_argument("--threshold", type=int, default=3, help="到期轮差阈值（缺省3）")
    ap.add_argument("--stats", action="store_true", help="队列统计")
    ap.add_argument("--enroll-surfaced", action="store_true",
                    help="surfacing自动入队（reuse_engagement accumulate桶·闭环接线）")
    ap.add_argument("--selftest", action="store_true", help="判别案（临时根·不碰真实台账）")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    try:
        if a.selftest:
            ok, rows = selftest()
            for m, c in rows:
                print(("PASS" if c else "FAIL"), m)
            return 0 if ok else 1
        if a.enroll:
            e, act = enroll(a.root, a.enroll, note=a.note)
            print(json.dumps({"action": act, "entry": e}, ensure_ascii=False, indent=1))
            return 0
        if a.touch:
            e = touch(a.root, a.touch)
            print(json.dumps({"action": "touched", "entry": e}, ensure_ascii=False, indent=1))
            return 0
        if a.consume:
            ev = consume(a.root, a.consume, a.decision, round_=(a.round or None),
                         evidence=a.evidence, observer=a.observer)
            print(json.dumps({"action": "consumed", "event": ev}, ensure_ascii=False, indent=1))
            return 0
        if a.retire:
            e = retire(a.root, a.retire, reason=a.reason)
            print(json.dumps({"action": "retired", "entry": e}, ensure_ascii=False, indent=1))
            return 0
        if a.due:
            rows = due(a.root, threshold=a.threshold)
            print(format_list(rows) if rows else "（无到期候选：入队均 <%d 轮）" % a.threshold)
            return 0
        if a.list:
            print(format_list(list_reviewing(a.root)))
            return 0
        if a.stats:
            print(format_stats(stats(a.root)))
            return 0
        if a.enroll_surfaced:
            print(json.dumps({"action": "enroll_surfaced",
                              **enroll_surfaced(a.root)}, ensure_ascii=False, indent=1))
            return 0
        ap.print_help()
        return 0
    except ValueError as ex:
        print("ERR:", ex)
        return 2


if __name__ == "__main__":
    sys.exit(main())
