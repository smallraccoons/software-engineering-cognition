#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预算线消费判据（BAC）——「触发集合 ↔ 动作集合」双向点名对账。

母题（R182）：`rotate_due = ref_total > REF_PREBUDGET_BYTES` 在门禁里只产生一句 WARN，
`budget_governor --dry` 同时给出 `migrate 0 B`。信号存在、消费缺失 ⇒ 每一轮重复
同一句告警；REF-G3 正是这样挂了多轮而没有期限。**告警不是治理，动作才是。**

量纲：触发与动作都是集合。M-87「计数是集合的像，不是集合」——「有 N 条告警」
不能代替「哪条触发没有动作」。故逐条对账，输出四态：

    + 触发无动作        → err（EXIT=1）
    - 动作无触发（空转）→ warn
    ~ 有动作但净增长为正 → warn（事件治不了过程）
    = 双源阈值不一致     → warn（同一物理量两个声明源）

动作有效性分两类，**不得混为一谈**：
    - `ruling`：active 裁定覆盖该 obj，且未过期、revisit_if 可跑（显式决定不处置
      也是一种有效动作，前提是有期限、可复判）
    - `ledger`：治理器最近动作有 reclaim/migrate>0。migrate 是迁移不是减法，
      只能证明"处置过"，不能消除净增长告警——这是 R155「伪减法」的防线。

阈值只从声明源读：cognition_gate 的 REF_* 与 budget_governor 的 policy 各自声明，
本模块**不写第三个数字**；若两源对同一 role 给出不同值，报双源缺口，不擅自选一个。
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

sys.path.insert(0, str(HERE))
try:
    import cognition_gate as G
    import budget_governor as BG
    import rulings as RU
except ImportError as exc:  # pragma: no cover - 环境缺失时显式报，不静默通过
    print("budget_action: 依赖缺失 %s" % exc, file=sys.stderr)
    raise


# 角色名刻意不同：门禁的 hard(fail-closed) 与治理器的 hard(过程报警) 是两种东西，
# 同名会让"两个源不一致"看起来像缺陷，实则只是命名碰撞。这里逐一标出 role。
TRIGGERS = (
    ("references", "prebudget", "REF_PREBUDGET_BYTES", "gate", "gt"),
    ("references", "warn", "REF_WARN_BYTES", "gate", "gt"),
    ("references", "hard", "REF_HARD_BYTES", "gate", "gt"),
    ("skill", "warn", "LOAD_WARN_BYTES", "gate", "gt"),
    ("references", "policy_soft", "soft", "policy", "gt"),
    ("references", "policy_hard", "hard", "policy", "gt"),
    ("scripts", "policy_soft", "soft", "policy", "gt"),
    ("scripts", "policy_hard", "hard", "policy", "gt"),
    ("archive", "policy_soft", "soft", "policy", "gt"),
    ("archive", "policy_hard", "hard", "policy", "gt"),
)

# 反向对账的射程：只有**容量类**裁定才可能是容量动作。若不先筛这一层，
# 任何与本判据无关的裁定（harvest/criteria/landing）都会被报成「空转」——
# 判据读的集合与它要回答的问题不对齐（M-89 同族）。
CAP_PREFIXES = ("capacity", "ref", "references", "script", "archive", "skill", "load")

# 与治理器 policy 中的键对齐：触发对象 → 裁定 obj 的匹配前缀。
# 注意：此处**不能**放通用词 "capacity"——RUL-005 的 obj 就含它，
# 一条 references 裁定会凭这个词覆盖 scripts/archive 的触发（本轮实测第四处射程缺陷）。
OBJ_PREFIX = {
    "references": ("references", "ref"),
    "scripts": ("scripts",),
    "archive": ("archive",),
    "skill": ("skill", "load"),
}


def _line_of(seg, role, source, name, pol):
    """从唯一声明源取阈值；不写第三个数字。"""
    if source == "gate":
        return getattr(G, name, None)
    cur = pol.get("segments", {}).get(seg, {})
    for part in name.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def triggers(root=ROOT, pol=None, measured=None):
    """当前触发集合。每项带 obj/role/阈值/读数/来源，可枚举、可点名。"""
    pol = pol if pol is not None else BG.load_policy(root)
    m = measured if measured is not None else BG.measure(root, pol)
    out = []
    for seg, role, name, source, op in TRIGGERS:
        line = _line_of(seg, role, source, name, pol)
        if not isinstance(line, (int, float)):
            continue
        val = (m.get("segments") or {}).get(seg, {}).get("payload")
        if not isinstance(val, (int, float)):
            continue
        hit = (val > line) if op == "gt" else (val >= line)
        out.append({"id": "%s.%s" % (seg, role), "obj": seg, "role": role,
                    "source": source, "line": line, "value": val,
                    "op": op, "hit": bool(hit)})
    return out


def _covers(obj, prefixes):
    s = str(obj or "").lower()
    return any(str(p).lower() in s for p in prefixes)


def actions(root=ROOT, doc=None, ledger=None):
    """动作集合：显式裁定 + 治理器已执行动作。两类分列，不合并成一个布尔。"""
    doc = doc if doc is not None else RU.load()
    ledger = ledger if ledger is not None else BG.read_ledger(root)
    # 「不允许悬而未决」：未到期 pending 若有 default_at_expiry，语义上已有生效值，
    # 算动作，但 src 如实写成 pending→default——不得冒充人已确认（R180 机制）。
    today = str(RU._today())
    ruled = []
    for rid, r in sorted(((doc or {}).get("rulings") or {}).items()):
        if not isinstance(r, dict):
            continue
        st = str(r.get("state") or "active")
        if st == "active":
            src = "active"
        elif st == "pending" and r.get("default_at_expiry") \
                and str(r.get("expires") or "9999") >= today:
            src = "pending→default"
        else:
            continue
        ruled.append({"id": rid, "obj": r.get("obj"),
                      "decision": r.get("default_at_expiry") if src != "active"
                                  else r.get("decision"),
                      "src": src, "expires": r.get("expires")})
    done = []
    for row in ledger[-12:]:
        if not isinstance(row, dict):
            continue
        done.append({"at": row.get("at") or row.get("ts"),
                     "dry": bool(row.get("dry")),
                     "reclaim": int(row.get("reclaim_bytes") or 0),
                     "migrate": int(row.get("migrate_bytes") or 0),
                     "actions": row.get("actions") or []})
    return {"rulings": ruled, "ledger": done}


def payload_deltas(root=ROOT, msegs=None, ledger=None):
    """相邻两轮**实测**载荷差。判据量是差，不是"处置过"（R183）。

    `.budget-ledger.jsonl` 每行 `after.<seg>.payload` 是治理器当时的真实测量；
    取最后一条非 dry 的行作前一轮，与当前 measure 相减。没有两轮就返回 None
    （无证据），不得拿 reclaim/migrate 的字节数冒充净减。
    """
    ledger = ledger if ledger is not None else BG.read_ledger(root)
    out = {}
    for seg in ("references", "archive", "scripts", "skill"):
        cur = ((msegs or {}).get(seg) or {}).get("payload")
        prev, at = None, None
        for row in reversed(ledger or []):
            if not isinstance(row, dict) or row.get("dry"):
                continue
            v = (((row.get("after") or {}).get(seg)) or {}).get("payload")
            if isinstance(v, (int, float)):
                prev, at = v, row.get("ts")
                break
        out[seg] = {"delta": (cur - prev) if isinstance(cur, (int, float))
                    and prev is not None else None,
                    "prev": prev, "cur": cur, "at": at,
                    "why": "相邻两轮治理器实测 payload 差（后一轮为当前 measure）"}
    return out


def reconcile(hit, ac, msegs, tr=None, deltas=None):
    """纯对账：触发清单 × 动作清单 → 四态清单。可注入负例，不碰真盘。

    把这一层从 audit 里抽出来，是为了让「无关裁定不得报空转」这类射程缺陷
    能被直接构造输入测出来——否则只能靠读真盘碰运气（本轮实测误报 9 条）。
    """
    tr = tr if tr is not None else hit
    segs = sorted({t["obj"] for t in hit})
    errs, warns = [], []

    # 反向：只查容量类裁定是否空转——先把射程收窄到 CAP_PREFIXES。
    for r in ac["rulings"]:
        if not _covers(r["obj"], CAP_PREFIXES):
            continue
        if not any(_covers(r["obj"], OBJ_PREFIX.get(s, ())) for s in segs):
            warns.append("裁定空转：%s（obj=%s）当前无对应触发——"
                         "阈值已失效或对象写错，须复判" % (r["id"], r["obj"]))

    for s in segs:
        rows = [t for t in hit if t["obj"] == s]
        cov = [r for r in ac["rulings"]
               if _covers(r["obj"], OBJ_PREFIX.get(s, ()))]
        # 动作必须按段匹配：拿 references 的回收去覆盖 archive 的触发，
        # 等于「别处干过活」冒充「这里干过活」——集合的像再次顶替集合本身。
        def _acts_for(d):
            return [x for x in (d.get("actions") or [])
                    if isinstance(x, dict) and s.lower() in json.dumps(
                        x, ensure_ascii=False).lower()
                    and int(x.get("bytes") or 0) > 0]
        recent = [d for d in ac["ledger"] if not d["dry"] and _acts_for(d)]
        if not cov and not recent:
            errs.append("触发无动作：%s 越线 %s——%s；"
                        "无 active 裁定覆盖，治理器最近无实际动作。"
                        "告警不是治理，须有带期限的显式决定或一次真实回收。"
                        % (s,
                           "、".join("%s=%s>%s" % (t["role"], t["value"], t["line"])
                                     for t in rows[:2]),
                           "、".join(t["id"] for t in rows[:3])))
        # 迁移不是减法：recent 里有动作也只证明处置过，不证明停止增长。
        cur = (msegs or {}).get(s, {}).get("payload", 0)
        prior = 0
        for d in reversed(ac["ledger"]):
            if d["dry"]:
                continue
            prior = sum(int(x.get("bytes") or 0) for x in _acts_for(d))
            break
        if prior and cur:
            d = (deltas or {}).get(s) or {}
            if d.get("delta") is None:
                warns.append("净增长未证：%s 当前 %s B，最近动作 reclaim/migrate>0 "
                             "只能证明处置过；须用相邻两轮 payload 差证明净减少"
                             % (s, cur))
            elif d["delta"] > 0:
                warns.append("净增长为正：%s 相邻两轮 %+d B（%s 实测 %s → 当前 %s）"
                             "——单次处置治不了增长过程，须改产生层"
                             % (s, d["delta"], d.get("at") or "无时点",
                                d.get("prev"), cur))
            # delta <= 0：相邻两轮实测未增长，不再以「未证」空转告警

    # 同一 role 两个源不一致（例：门禁 hard 与治理器 hard 同名不同值）——
    # 不擅自选一个，登记为双源缺口。
    for seg, role, _n, _s, _op in TRIGGERS:
        vals = [(t["source"], t["line"]) for t in tr
                if t["obj"] == seg and t["role"] == role]
        if len(vals) > 1 and len({v for _src, v in vals}) > 1:
            warns.append("双源阈值：%s.%s = %s —— 须裁定唯一真源，"
                         "不得由脚本挑选" % (seg, role,
                                             " / ".join("%s:%s" % x for x in vals)))
    return errs, warns


def audit(root=ROOT, today=None, doc=None):
    """四态对账。返回 errs/warns 均为**清单**，不是计数。"""
    pol = BG.load_policy(root)
    m = BG.measure(root, pol)
    tr = triggers(root, pol, m)
    ac = actions(root, doc=doc)
    hit = [t for t in tr if t["hit"]]
    dl = payload_deltas(root, m.get("segments") or {})
    errs, warns = reconcile(hit, ac, m.get("segments") or {}, tr, dl)
    return {"triggers": tr, "hit": hit, "actions": ac, "errs": errs, "warns": warns}


def selftest():
    """断言数由执行流计，不写字面量（C-133）。含负例：触发无动作必须红。"""
    n, fails = [0], []

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            fails.append(msg)

    root = ROOT
    pol = BG.load_policy(root)
    m = BG.measure(root, pol)
    tr = triggers(root, pol, m)
    rep(bool(tr), "触发集合不得为空（空集合会让对账恒真）")
    rep(all(set(t) >= {"id", "obj", "role", "line", "value", "hit"} for t in tr),
        "触发项须可点名（obj/role/读数/阈值齐）")

    # 纯函数四态：不碰真盘
    T = [{"id": "references.warn", "obj": "references", "role": "warn",
          "value": 199258, "line": 200000, "hit": True,
          "source": "gate"}]
    A = {"rulings": [{"id": "RUL-005", "obj": "references.capacity.budget",
                      "decision": "observe_only", "src": "active",
                      "expires": "2027-03-31"}], "ledger": []}

    MSEG = {"references": {"payload": 199258}}

    def judge(hit, ac, msegs=MSEG, tr=None):
        return reconcile(hit, ac, msegs, tr)

    e, _w = judge(T, {"rulings": [], "ledger": []})
    rep(any("触发无动作" in x for x in e), "负例：触发无动作必须红")
    e, _w = judge(T, A)
    rep(not e, "正例：active 裁定覆盖应放行")
    e, w = judge([], {"rulings": [], "ledger": []})
    rep(not e and not w, "无触发不得误报")
    rep(_covers("references.capacity.budget", OBJ_PREFIX["references"]),
        "裁定 obj 前缀匹配须覆盖带后缀的对象名")
    rep(not _covers("harvest.placement", OBJ_PREFIX["references"]),
        "无关裁定不得冒充容量动作")
    # 负例：非容量裁定即使无触发也不得报「空转」（本轮实测误报 9 条的形态）。
    off = {"rulings": [
        {"id": "RUL-001", "obj": "harvest.H5.judge_source", "src": "active"},
        {"id": "RUL-005", "obj": "references.capacity.budget", "src": "active"}],
        "ledger": []}
    _e, w = judge([], off)
    rep(any("裁定空转" in x and "RUL-005" in x for x in w)
        and not any("裁定空转" in x and "RUL-001" in x for x in w),
        "空转只对容量裁定报；harvest 类裁定不在射程内")
    # 负例：有动作但净增长未证不得报通过（伪减法防线）。
    acted = {"rulings": [], "ledger": [
        {"at": "2026-12-08", "dry": False, "reclaim": 0, "migrate": 371300,
         "actions": [{"kind": "migrate", "target": "references/57.md", "bytes": 371300}]}]}
    _e, w = judge(T, acted)
    rep(any("净增长未证" in x for x in w),
        "migrate 是迁移不是减法，不得消除净增长告警")
    # R183：相邻两轮实测差消费后，「未证」须变成有符号实测；负增长不再空转报。
    _e, w = reconcile(T, acted, MSEG, deltas={
        "references": {"delta": 40094, "prev": 159303, "cur": 199397, "at": "T0"}})
    rep(any("净增长为正" in x and "+40094" in x for x in w)
        and not any("净增长未证" in x for x in w),
        "有相邻差须报实测正增长，不得继续报「未证」")
    _e, w = reconcile(T, acted, MSEG, deltas={
        "references": {"delta": -1200, "prev": 200458, "cur": 199258, "at": "T0"}})
    rep(not any("净增长" in x for x in w),
        "相邻差为负时不得仍报净增长告警（补了消费边就要消费）")
    rep(payload_deltas(ledger=[{"ts": "T", "dry": True,
                                "after": {"references": {"payload": 1}}}],
                       msegs={"references": {"payload": 2}}
                       )["references"]["delta"] is None,
        "dry-run 行不是实测动作，不得充当相邻轮证据")
    # 负例：一条段的 active 裁定不得凭通用词覆盖别的段。
    cross = {"rulings": [dict(A["rulings"][0])], "ledger": []}
    e, _w = reconcile([dict(T[0], obj="scripts")], cross, {"scripts": {"payload": 1}})
    rep(any("触发无动作" in x and "scripts" in x for x in e),
        "references 裁定不得覆盖 scripts 触发")
    # 负例：拿别段的动作覆盖本段触发，必须仍红。
    offseg = {"rulings": [], "ledger": [
        {"at": "2026-12-08", "dry": False, "reclaim": 371300, "migrate": 0,
         "actions": [{"kind": "reclaim", "target": "archive/rollback", "bytes": 371300}]}]}
    e, _w = judge(T, offseg)
    rep(any("触发无动作" in x for x in e),
        "archive 的回收不得充当 references 触发的动作（跨段覆盖须红）")
    # 负例：双源阈值不一致必须报，不擅自选一个。
    dual = [dict(T[0]), dict(T[0], source="policy", line=212000)]
    _e, w = judge(T, A, tr=dual)
    rep(any("双源阈值" in x for x in w),
        "两个声明源给出不同阈值须报缺口，不得由脚本挑选")
    real = audit(root)
    rep(any(t["source"] == "policy" for t in real["triggers"]),
        "policy 阈值须进入触发集合（路径解析失败会让 6 项触发静默消失）")
    rep(isinstance(real["errs"], list) and isinstance(real["warns"], list),
        "对账输出必须是逐条清单")
    print("budget_action 自证：PASS（%d 条断言，失败 %d：%s）"
          % (n[0], len(fails), ",".join(fails) or "-"))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    r = audit()
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    print("预算线消费对账：触发 %d 项，其中越线 %d 项"
          % (len(r["triggers"]), len(r["hit"])))
    for t in r["hit"]:
        print("  ! %-24s %s %s %s（源 %s）"
              % (t["id"], t["value"], t["op"], t["line"], t["source"]))
    print("  动作：裁定 %d / 治理记录 %d"
          % (len(r["actions"]["rulings"]), len(r["actions"]["ledger"])))
    for e in r["errs"]:
        print("  ✗ " + e)
    for w in r["warns"]:
        print("  - " + w)
    if not r["errs"] and not r["warns"]:
        print("  触发与动作逐条相符，无未决净增长告警（体检测「无告警」代理，不直接证净增长）。")
    return 1 if r["errs"] else 0


if __name__ == "__main__":
    sys.exit(main())
