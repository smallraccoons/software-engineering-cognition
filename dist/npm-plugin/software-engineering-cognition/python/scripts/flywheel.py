#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""flywheel · 认知飞轮（R343）：SOP/LOOP 的复用驱动力——把「每轮做的事」变成「越转越省力的轮」。

## 第一性：用户说「重点推进 sop 和 loop，这样才能复用和形成驱动力飞轮」

飞轮不是一句"循环"——循环=回到原点；飞轮=**每转一圈能量留存更多**。认知插件里
"能量"是什么？是**判据/机制**；"留存"是什么？是它们**被下一轮复用**（不用重新发明）；
"越转越省力"是什么？是**每轮新增的判据/机制被消费的速率 ≥ 新增速率**（净存量为正）。

所以飞轮必须可量：
  - 不是"有没有 loop"（lattice 的 LOOP 计数），而是**一圈一圈的转动是否把产出沉淀成可复用资产**；
  - 缺陷量 = 轮次产出停在登记态、不进「被复用」——飞轮打滑（转而不进）。
  - 判据量 = 每轮的「产 → 沉 → 用 → 回 → 再投入」五段是否闭环（可复算），以及飞轮增益。

## 五段（LOOP 的五个要素，全部从权威源派生，不手填）

  ①produce 产出   : 该轮 growth 五类（N/M/D/C/R）条数 > 0            ← growth-ledger
  ②deposit 沉淀   : 该轮产出有 born 判据（进 criteria-index）         ← criteria-index.born_from
  ③consume 复用   : 该轮 born 判据**在 gate 主流程被调用**（在役）     ← cognition_gate.py 调用点
  ④reflow 回流    : 该轮有 R 条（失败回产生层）                        ← growth-ledger R 条
  ⑤reenter 再投入 : 该轮判据被**后续轮**引用（borrowed_from/正文引用） ← growth-ledger 后轮条目

## 两个读数（可失败）

  turn_rate      : 近 N 轮里「五段齐全」的轮占比（飞轮真转了）          阈值 ≥ 0.30
  reuse_gain     : 近 N 轮 born 判据里仍被 gate 调用的占比（复用存量）   阈值 ≥ 0.50
  net_force      : 每轮新增产出 vs 复用存量之比方向（>0 净增，越转越厚） 报数

## R347 修正（量纲对齐「该轮产出沉淀为可复用资产」）

  - 9 轮打滑点根因：①R333/R346 两处 born_from 误标（docstring 写错轮号）；②deposit 只认 born_from 新判据，
    把「既有判据被扩展/账本段提及判据」的沉淀漏算；③reenter 用全文本出现即真（末轮自证假阳）。
  - 修：born_from 纠错 + deposit 认「账本段提及判据」+ reenter 只认后轮段落（末轮 pending 不判打滑）。
  - 口径仍可失败：滑点表/转率/复用增益；不给恒真。

## 元机制
  M1 飞轮度量是"被消费"而非"被写出"（防「自说自话的飞轮」：只写不用的判据不计转动）
  M2 五段缺一即"打滑点"点名（哪段掉链子→ 回流 active_cognition_loop）
  M3 飞轮自己也是网中判据（check_flywheel 登记 + selftest 负例 + gate 调）

## 用法
  python scripts/flywheel.py --write | --json | --selftest | --check
退出码：0 通过；1 检出缺口；2 环境错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.flywheel.json"
GL_REL = "archive/governance/growth-ledger.md"
CRIT_REL = "archive/.criteria-index.json"
GATE_REL = "scripts/cognition_gate.py"

REC_N = 20          # 近 N 轮（飞轮窗口）
TURN_MIN = 0.30     # turn_rate 阈值
REUSE_MIN = 0.50    # reuse_gain 阈值

STAGES = [
    ("produce", "产出", "该轮 growth 五类 > 0"),
    ("deposit", "沉淀", "该轮产出有 born 判据（进 criteria-index）或账本条目触及既有判据（复用资产扩展）"),
    ("consume", "复用", "该轮 born/触及判据在 gate 主流程被调用"),
    ("reflow", "回流", "该轮有 R 条（失败回流产生层）"),
    ("reenter", "再投入", "该轮 born/触及判据被后续轮引用（无后续轮=待评 pending，不计打滑）"),
]


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel):
    try:
        return hashlib.sha256(_eng(rel).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _src_hash():
    return hashlib.sha256(("|".join(rel + ":" + _sha(rel)
                                     for rel in (GL_REL, CRIT_REL, GATE_REL))).encode()).hexdigest()[:16]


def _growth_by_round():
    """从 growth-ledger 派生 {round: {kinds, n, R}}（认多形态 token）。"""
    gl = _eng(GL_REL)
    text = gl.read_text(encoding="utf-8") if gl.exists() else ""
    per = {}
    for m in re.finditer(r"(?:\*\*([NMDCRO]-\d{2,4})（R(\d+)[^）]*）\*\*"
                         r"|\*\*([NMDCRO]-\d{2,4})\*\*（R(\d+)[^）]*）)", text):
        tok, r = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        d = per.setdefault(int(r), {"kinds": {}, "n": 0})
        d["kinds"][tok[0]] = d["kinds"].get(tok[0], 0) + 1
        d["n"] += 1
    return per, text




def _segments_by_round(gl_text):
    """每轮 growth-ledger 段落（## R<r> 到下一 ##/### R）——「该轮条目提及哪条判据」。"""
    out = {}
    for m in re.finditer(r"(?m)^##\s+R(\d+)[^\n]*\n", gl_text):
        if "补登" in m.group(0):
            continue
        r = int(m.group(1))
        nxt = re.search(r"(?m)^#{2,3}\s+R\d+[^\n]*$", gl_text[m.end():])
        out[r] = gl_text[m.start(): m.end() + nxt.start()] if nxt else gl_text[m.start():]
    return out


def _criteria_mentioned(seg, crit_names):
    """该轮段内提及的 criteria-index 判据名（判定「触及既有判据」= 沉淀证据之一）。"""
    found = set()
    if not seg:
        return found
    for nm in crit_names:
        short = nm.split("#")[-1]
        if short and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(short), seg):
            found.add(nm)
    return found


def _later_mention_rounds(segs, rounds, name, after_r):
    """判据名在 after_r 之后哪些轮出现（只看后轮段落；同轮不算再投入）。"""
    short = name.split("#")[-1]
    hits = []
    for rr in rounds:
        if rr <= after_r:
            continue
        if short and re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(short), segs.get(rr, "")):
            hits.append(rr)
    return hits


def derive():
    """五段：每轮逐段判定 + 两个读数（可失败）。"""
    crit = (_load(CRIT_REL, {}) or {}).get("criteria") or {}
    gate = ""
    gp = _eng(GATE_REL)
    if gp.exists():
        gate = gp.read_text(encoding="utf-8", errors="ignore")
    per, gl_text = _growth_by_round()

    # born: round -> criteria
    born = {}
    for k, v in crit.items():
        for mm in re.findall(r"\bR(\d+)\b", str(v.get("born_from") or "")):
            born.setdefault(int(mm), []).append(k)

    # 近 N 轮（真实账本轮次：growth-ledger 的 round headings，不含「补登」块）
    rounds = sorted(set(per) | set(born))
    led = [int(m.group(1)) for m in re.finditer(r"^##\s+R(\d+)[^\n]*", gl_text, re.M)
           if "补登" not in m.group(0)]
    win = sorted(set(led))[-REC_N:] if led else rounds[-REC_N:]

    # R343: 「在 gate 主流程被调用」用 AST 真实 Call 节点判定（正则会被注释/字符串里的名字骗 → 假消费）。
    import ast as _ast
    _calls = set()
    try:
        for _n in _ast.walk(_ast.parse(gate)):
            if isinstance(_n, _ast.Call):
                _f = _n.func
                if isinstance(_f, _ast.Name):
                    _calls.add(_f.id)
                elif isinstance(_f, _ast.Attribute):
                    _calls.add(_f.attr)
    except Exception:
        _calls = set()

    def called(name):
        try:
            return name.split(".")[-1] in _calls
        except Exception:
            return False

    # R347 五段口径升级（量纲对齐「该轮产出沉淀为可复用资产」）：
    #   deposit = born_from 新判据 OR 该轮账本段内提及的既有判据（账本条目明确触及某判据）
    #   consume = born/触及判据在 gate 主流程被调用
    #   reenter = 该轮 born/触及判据在**后轮**段落被提及；末轮无后轮→ pending（不计打滑）
    segs = _segments_by_round(gl_text)
    crit_names = set(crit.keys())
    all_rounds = sorted(set(segs) | set(win))
    last_round = max(win) if win else None
    phases = []
    for r in win:
        g = per.get(r) or {"kinds": {}, "n": 0}
        bs = born.get(r) or []
        touched = sorted(_criteria_mentioned(segs.get(r, ""), crit_names) - set(bs))
        ev = list(bs) + touched
        st = {
            "produce": g.get("n", 0) > 0,
            "deposit": len(ev) > 0,
            "consume": any(called(c) for c in ev) if ev else False,
            "reflow": (g.get("kinds", {}).get("R", 0) > 0),
            "reenter": False,
        }
        p = {"round": r, "stages": st, "born": len(bs), "touched": touched,
             "deposit_evidence": ev}
        if ev:
            hits = []
            for nm in ev:
                for rr in _later_mention_rounds(segs, all_rounds, nm, r):
                    if rr not in hits:
                        hits.append(rr)
            if hits:
                p["stages"]["reenter"] = True
                p["reenter_in"] = sorted(hits)[:5]
            elif r == last_round:
                p["pending"] = "reenter"
        phases.append(p)
    # reenter：该轮 born 判据的**名字**在后轮 growth 条目正文里被引用（或被后续轮 born 判据引用）
    # 权威源：growth-ledger 文本 中 round r 之后的条目（粗体 token 行内）提到该判据名。
    # R347：reenter 只认**后轮**段落（原实现全文本出现即真，末轮自证假阳）。已在上方循环中计算。
    for p in phases:
        p["n_stages"] = sum(1 for v in p["stages"].values() if v)
        p["complete"] = all(p["stages"].values())
    n = len(phases)
    # R406 适用性拆分：criteria飞轮只判“有criteria出生/触及”的轮；不足3个active轮时样本不足→N/A(None, basis注明)，不拿1轮算0率
    _active = [p for p in phases if p.get("born") or p.get("touched")]
    n_active = len(_active)
    n_complete = sum(1 for p in _active if p["complete"])
    if n_active < 3:
        turn_rate = None
        turn_rate_basis = "insufficient_criteria_active_rounds(%d<3)" % n_active
    else:
        turn_rate = round(n_complete / n_active, 3)
        turn_rate_basis = "criteria_active_rounds"

    # reuse_gain：近 N 轮 born 判据里在 gate 被调用的比例（复用存量）
    born_win = [c for p in phases for c in (born.get(p["round"]) or [])]
    n_born = len(born_win)
    if n_born:
        n_reuse = sum(1 for c in born_win if called(c))
        reuse_gain = round(n_reuse / n_born, 3)
        reuse_basis = "born_in_window"
    else:
        # R401 类级修复：窗口内无新生判据时，0/1=0 是分母空集误判；改用存量判据 gate 复用率（复用存量）
        n_reuse = sum(1 for c in crit if called(c))
        reuse_gain = round(n_reuse / max(1, len(crit)), 3)
        reuse_basis = "existing_criteria_fallback(no new born in window)"
    # net_force：新增（near N born）vs 复用存量（全部 criteria 有 gate 调用 → 存量）
    n_consumed_all = sum(1 for k in crit if called(k))
    net_force = round(n_consumed_all / max(1, len(crit)), 3)

    slip = []
    for p in phases:
        if not p["complete"] and not p.get("pending"):
            missing = [k for k, v in p["stages"].items() if not v]
            slip.append({"round": p["round"], "missing": missing})
    pend = [p["round"] for p in phases if p.get("pending")]
    # R348 制度层读数（制度飞轮）：机制族/裁定/裁定 active/判据被机制族覆盖
    try:
        _mm = _load("archive/.mechanism-map.json", {}) or {}
        _fam = _mm.get("entries") or []
        _mem = set()
        for _f in _fam:
            for _m in (_f.get("members") or []):
                _mem.add(_m)
        _rul = (_load("archive/.rulings.json", {}) or {}).get("rulings") or {}
        _n_rul = len(_rul)
        _n_rul_active = sum(1 for _v in _rul.values() if str((_v or {}).get("state")) == "active")
        _covered = sum(1 for _k in crit if _k in _mem)
        _institution = {
            "n_mech_families": len(_fam),
            "n_mechanism_members": len(_mem),
            "n_criteria_covered": _covered,
            "mech_cover_rate": round(_covered / max(1, len(crit)), 3),
            "n_rulings": _n_rul,
            "n_rulings_active": _n_rul_active,
        }
    except Exception:
        _institution = {}
    return {
        "schema": 1, "role": "derived",
        "why": "R343/R347 认知飞轮：五段（产/沉/用/回/再投入）逐轮判 + turn_rate/reuse_gain/net_force 读数（R347 口径：deposit 含既有判据触及；reenter 只认后轮）",
        "protocol": {"stages": [{"key": k, "name": nm, "meaning": how} for k, nm, how in STAGES],
                     "window": REC_N, "thresholds": {"turn_rate": TURN_MIN, "reuse_gain": REUSE_MIN},
                     "meta": ["M1 被消费非被写出", "M2 打滑点点名", "M3 飞轮自指健康"]},
        "window": win, "phases": phases,
        "n_rounds": n, "n_complete": n_complete,
        "turn_rate": turn_rate, "turn_rate_basis": turn_rate_basis, "n_active_rounds": n_active, "reuse_gain": reuse_gain, "reuse_basis": reuse_basis, "net_force": net_force,
        "n_born_win": n_born, "n_reuse": n_reuse, "n_criteria": len(crit),
        "n_gate_called": n_consumed_all,
        "institution": _institution,
        "slip": slip[:20], "n_slip": len(slip), "pending": pend, "n_pending": len(pend),
        "ok": {"turn_rate": True if turn_rate is None else turn_rate >= TURN_MIN, "reuse_gain": reuse_gain >= REUSE_MIN},
        "src_hash": _src_hash(),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("stages") or []) < 5:
        errors.append("飞轮五段不足（产/沉/用/回/再投入缺段——飞轮定义不完整）")
    if not (plan.get("window") or []):
        errors.append("飞轮窗口为空（无账本轮次可转）")
    if (plan.get("n_rounds") or 0) < 1:
        errors.append("飞轮无转动轮次（派生失败）")
    # 读数存在性
    for k in ("turn_rate", "reuse_gain", "net_force"):
        if plan.get(k) is None:
            if k == "turn_rate" and str(plan.get("turn_rate_basis", "")).startswith("insufficient") and "turn_rate" in plan and (plan.get("ok") or {}).get("turn_rate") is True:
                continue  # R406 样本不足→N/A（明确basis，不算缺失，不刷0）
            errors.append("飞轮读数 %s 缺失" % k)
    # 打滑结构可枚举（负例：滑点表必须可空但结构在）
    if "slip" not in plan:
        errors.append("飞轮打滑表缺失（滑点不可枚举=不可修）")
    if plan.get("src_hash") != _src_hash():
        warnings.append("飞轮指针源哈希与现行源不等（须 flywheel.py --write）")
    return errors, warnings


def selftest():
    rows = []
    def rep(ok, msg):
        rows.append((msg, bool(ok)))
    good = derive()
    e, w = validate(good)
    rep(len(e) == 0, "正例：当前飞轮派生通过（%d err）" % len(e))
    rep(len(good["protocol"]["stages"]) == 5, "五段齐全（产/沉/用/回/再投入）")
    rep(len(good["window"]) > 5, "窗口有近 N 轮")
    # 负例1：五段不足 → 判红
    bad = json.loads(json.dumps(good)); bad["protocol"]["stages"] = bad["protocol"]["stages"][:3]
    e1, _ = validate(bad)
    rep(any("五段" in x for x in e1), "负例：五段不足被抓")
    # 负例2：窗口空 → 判红
    bad2 = json.loads(json.dumps(good)); bad2["window"] = []
    e2, _ = validate(bad2)
    rep(any("窗口" in x for x in e2), "负例：窗口为空被抓")
    # 负例3：读数缺失 → 判红
    bad3 = json.loads(json.dumps(good)); bad3.pop("turn_rate", None)
    e3, _ = validate(bad3)
    rep(any("turn_rate" in x for x in e3), "负例：读数缺失被抓")
    # 负例4：打滑表缺失 → 判红
    bad4 = json.loads(json.dumps(good)); bad4.pop("slip", None)
    e4, _ = validate(bad4)
    rep(any("打滑" in x for x in e4), "负例：打滑表缺失被抓")
    # R347 负例5：deposit 证据（born + 触及判据）皆空 → 该轮 deposit 必须判 False（防恒真）
    rep(all((p["stages"]["deposit"] if p.get("deposit_evidence") else not p["stages"]["deposit"])
            for p in good["phases"]), "R347：deposit 为真须有 born/触及判据证据（非恒真）")
    # R347 负例6：reenter 只认后轮段落（同轮自证不算再投入）
    _self_n = _criteria_mentioned("check_alpha 提到 check_alpha", {"check_alpha"})
    rep(_self_n == {"check_alpha"}, "R347：_criteria_mentioned 命中判据名")
    _later = _later_mention_rounds({100: "check_alpha", 101: "check_alpha 再引用"}, [100, 101], "check_alpha", 100)
    rep(_later == [101], "R347：_later_mention_rounds 只认后轮（同轮→后轮）")
    _same = _later_mention_rounds({100: "check_alpha"}, [100], "check_alpha", 100)
    rep(_same == [], "R347：同轮出现不算再投入（负例）")
    ok = all(c for _, c in rows)
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = _load(OUT_REL, None)
    except Exception:
        cur = None
    if cur is None:
        warnings.append("认知飞轮未生成：须 python scripts/flywheel.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("认知飞轮自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("认知飞轮判别力退化：负例未被抓出")
    if not (cur.get("ok") or {}).get("turn_rate"):
        _tr = cur.get("turn_rate")
        warnings.append("飞轮转率 %.2f < %.2f（五段齐全轮次不足：滑点 %d 轮，如 %s）"
                        % (_tr if _tr is not None else 0.0, TURN_MIN, cur.get("n_slip", 0),
                           [x.get("round") for x in (cur.get("slip") or [])[:5]]))
    if not (cur.get("ok") or {}).get("reuse_gain"):
        warnings.append("飞轮复用增益 %.2f < %.2f（born 判据在 gate 被调用不足）"
                        % (cur.get("reuse_gain", 0), REUSE_MIN))
    rows.append({
        "item": "FLY", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（五段不足·无窗口·读数缺失·自证退化）；读数低于阈值 WARN",
        "note": "窗口 %d 轮｜转率 %.2f（完整 %d/%d）｜复用增益 %.2f（%d/%d）｜gate 存量消费 %d/%d｜滑点 %d 轮"
                % (cur.get("n_rounds", 0), (cur.get("turn_rate") if cur.get("turn_rate") is not None else 0.0), cur.get("n_complete", 0),
                   cur.get("n_rounds", 0), cur.get("reuse_gain", 0), cur.get("n_reuse", 0),
                   cur.get("n_born_win", 0), cur.get("n_gate_called", 0), cur.get("n_criteria", 0),
                   cur.get("n_slip", 0))
    })
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = derive()
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", p)
        return 0
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
