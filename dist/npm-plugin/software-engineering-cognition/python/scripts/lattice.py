#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lattice · 数学闭环三断言（R273）：收敛律 / 复合闭包 / 三值语义格。

## 第一性：为什么这三条补的是「数学缺口的缺口」

R51 辨析（.workbuddy/tmp/r51/R51-理念闭环数学表达辨析.md）把已形式化的部分
列了账：四元组 12 格、μ/ν 算子、cell 坐标、4 不变式、6 关系算子——这些都有载体。
未形式化的三处，每一处都对应一个**判据系统自身**的结构缺口：

  1. **收敛律（CONV-1）**：E2 实践闭环是流程，不是**单调量**。
     「收敛」在数学上须有 f 与度量 d：d(state_{k+1}) ≤ d(state_k)。
     现有只有比率（判据化率/覆盖率）——比率是状态快照，不是守恒/不变式证明。
     → 定义 d = 未处置欠账集（WD debt/waived + 判据缺口 + 候选残留），
       序列取审计账本的轮次 R 序（时间序），判 d 在最近窗内非增。
     **诚实边界**：单调量可以阶段性上升（新缺陷被登记时），故判据判的是
     「债务总量不增」的窗口趋势，不是每步 δ≥0；上升须有 note 合法化（新登记），
     无 note 上升＝收敛破裂（同 traj T2 的判据量）。

  2. **复合闭包（COMP-1）**：6 关系算子各有语义，但「CONTAIN + ALIGN ⇒ ?」
     无推导规则；cell 是坐标，不是推导闭包。复合合法性未定义 ⇒ 算子只是标签。
     → 定义关系算子的**复合残差/合成算子**（每个复合有 cell 结果），
       经 96 条判据的 cell 实测统计每种复合是否存在、是否全空。
     **诚实边界**：复合表里「存在」指 (r1,r2) 作为两跳关系的组合在判据 cell
     中有实例；「空」指该复合无任何判据承载——是**未定义**（未声明），不是缺陷；
     只有**声明了复合却无实例**才判 WARN（声明=空话）。

  3. **三值语义（L3-1）**：判定结果有 sat/unsat/undetermined（criteria_sv），
     但这三值的**逻辑运算**（合取/析取/否定/量词）未定义——单条判据可以三态，
     组合判据（门禁的 errors/warnings 聚合）只做了二值化（有 error 即红）。
     → 定义 Kleene 强三值逻辑 K3（sat=1, unsat=0, undetermined=1/2），
       实现 ¬ ∧ ∨ ∀ ∃，并证明与 fail-closed 聚合一致：
       ∃ 中出现 undetermined 且无 unsat ⇒ 整体 undetermined（不是 sat，不是 unsat）；
       ∧ 中出现 unsat ⇒ unsat；∧ 中全 sat ⇒ sat；∧ 中有 undetermined 无 unsat ⇒ undetermined。
     这正是「不把没看到反例冒充通过」的**运算级**形式化（此前只有单点形式）。

## 判据的物理量（对齐缺陷量）
  CONV-1  d(k+1) ≤ d(k)（or 上升有 note）——读 `.conv-ledger.jsonl` 或审计账本
  COMP-1  复合表：声明复合必须 ≥1 实例，未声明不判缺陷（只报覆盖）
  L3-1    K3 运算 13 条真值表自证 + 与 fail-closed 聚合的一致性 3 条

用法：python lattice.py --check|--json；退出码 0 无缺口 / 1 有缺口。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(_SCRIPT_DIR, ".."))
sys.path.insert(0, _SCRIPT_DIR)
import paths as _P  # noqa: E402


# ============================================================ 三值 Kleene K3
# 值域：UNSAT=0 < UNDET=1/2 < SAT=1（偏序链）。强三值逻辑（Kleene strong 3-valued）。
UNSAT = 0
UNDET = "u"
SAT = 1


def _order(v):
    """K3 的真值偏序：UNSAT < UNDET < SAT。"""
    return 0 if v == UNSAT else (1 if v == UNDET else 2)


def k_not(v):
    """¬：sat↔unsat，undetermined 自反。"""
    if v == UNSAT:
        return SAT
    if v == SAT:
        return UNSAT
    return UNDET


def k_and(vals):
    """∧：有 UNSAT → UNSAT；否则有 UNDET → UNDET；全 SAT → SAT。空集=SAT。"""
    vals = list(vals)
    if any(v == UNSAT for v in vals):
        return UNSAT
    if any(v == UNDET for v in vals):
        return UNDET
    return SAT


def k_or(vals):
    """∨：有 SAT → SAT；否则有 UNDET → UNDET；全 UNSAT → UNSAT。空集=UNSAT。"""
    vals = list(vals)
    if any(v == SAT for v in vals):
        return SAT
    if any(v == UNDET for v in vals):
        return UNDET
    return UNSAT


def k_forall(preds):
    """∀：对全体谓词取 ∧（空域 SAT，vacuous truth）。"""
    return k_and(preds)


def k_exists(preds):
    """∃：对全体谓词取 ∨（空域 UNSAT）。"""
    return k_or(preds)


def k_satisfies(criterion_value, errors, warns_lax=False):
    """S 满足关系三态：空 errors → SAT；有 errors → UNSAT；判据缺失/异常 →
    UNDET（与 criteria_sv.satisfies 单点定义对齐，但这里是**值域**：三值不是字符串，
    是 K3 元素——可运算）。"""
    if criterion_value == UNDET:
        return UNDET
    if errors:
        return UNSAT
    if warns_lax:
        return UNDET
    return SAT


def selftest_k3():
    """K3 判别力自证：每个运算的边界都必须能翻转。"""
    rows, ok = [], True

    def chk(name, cond):
        nonlocal ok
        rows.append((name, bool(cond)))
        ok = ok and bool(cond)

    chk("¬SAT=UNSAT", k_not(SAT) == UNSAT)
    chk("¬UNSAT=SAT", k_not(UNSAT) == SAT)
    chk("¬UNDET=UNDET", k_not(UNDET) == UNDET)
    chk("∧ 空=SAT", k_and([]) == SAT)
    chk("∧ 含UNSAT=UNSAT", k_and([SAT, UNSAT, UNDET]) == UNSAT)
    chk("∧ 含UNDET无UNSAT=UNDET", k_and([SAT, UNDET]) == UNDET)
    chk("∧ 全SAT=SAT", k_and([SAT, SAT]) == SAT)
    chk("∨ 空=UNSAT", k_or([]) == UNSAT)
    chk("∨ 含SAT=SAT", k_or([UNSAT, SAT, UNDET]) == SAT)
    chk("∨ 含UNDET无SAT=UNDET", k_or([UNSAT, UNDET]) == UNDET)
    chk("∨ 全UNSAT=UNSAT", k_or([UNSAT, UNSAT]) == UNSAT)
    chk("∀ 空=SAT", k_forall([]) == SAT)
    chk("∃ 空=UNSAT", k_exists([]) == UNSAT)
    # fail-closed 聚合一致：errors 有 → UNSAT；无 errors 有 warns → 默认 SAT（宽松档）；
    # 严格档 warns→UNDET（不冒充通过但也不判错）。
    chk("S: 空errors=SAT", k_satisfies(SAT, []) == SAT)
    chk("S: 有errors=UNSAT", k_satisfies(SAT, ["e"]) == UNSAT)
    chk("S: 严格档warns=UNDET", k_satisfies(SAT, [], warns_lax=True) == UNDET)
    return ok, rows


# ============================================================ COMP-1 复合闭包
# 关系算子的合法复合：一个复合 (r1 ∘ r2) 的语义＝先 r1 后 r2 的**承载一致性**。
# 复合表是**声明**：只有声明了的复合才判「声明须有实例」；未声明的复合不判缺陷
# （只报覆盖）——「未定义」与「定义了却空」是两种缺陷量，不得合并。
# 语义（关系对的合取）：r1∘r2 的承载 = 同时以 r1 为主关系、r2 为次级承载的判据。
# 这不是随意拼：r1,r2 是 cell 的两维（对象×关系）与判据消费的复合视角，
# 复合的存在性 = 该 (r1,r2) 组合在判据集合里是否有承载。
COMPOSITES = {
    "CONTAIN∘ALIGN": ("CONTAIN", "ALIGN"),
    "ALIGN∘JUDGE": ("ALIGN", "JUDGE"),
    "COVER∘REFER": ("COVER", "REFER"),
    "CONSERVE∘CONTAIN": ("CONSERVE", "CONTAIN"),
}


def _tokens_of(v):
    """一个判据条目的「算子承载词集」：cell + quantum + desc（可机读的语义指纹）。

    复合承载的判据量不是「cell 同时含两个关系」——cell 只有 (对象, 关系) 两格，
    关系维只能放一个算子；复合的承载在判据的**语义描述**里（desc/scope）：
    一条判据若同时以 r1 与 r2 为算子语义（如「判据覆盖全集×消费边」就是
    COVER+REFER 复合），才是该复合的实例。
    """
    parts = []
    cell = (v or {}).get("cell") or []
    parts.extend(str(x) for x in cell)
    for f in ("desc", "scope", "quantum"):
        if (v or {}).get(f):
            parts.append(str(v.get(f)))
    return " ".join(parts)


def _rel_terms(r):
    """关系算子 → 判据语义词（中文/英文对照；可机读、可复算）。"""
    return {
        "CONTAIN": ("包含", "集内", "⊆", "须在", "必须在", "齐备", "CONTAIN"),
        "ALIGN": ("对齐", "一致", "对账", "口径", "双源", "同一", "ALIGN"),
        "CONSERVE": ("守恒", "等量", "字节", "不变", "不增", "CONSERVE"),
        "COVER": ("覆盖", "全集", "漏一", "覆盖率", "遍历全", "COVER"),
        "REFER": ("指称", "锚点", "指针", "可解析", "消费边", "引用", "REFER"),
        "JUDGE": ("判定", "判红", "判据", "JUDGE"),
    }.get(r, (r,))


def _declared_composites(root=None):
    """声明的复合算子全集 = 模块 COMPOSITES ∪ operators.composite 中形如 R1∘R2 的键。

    R277：自动登记（operator_mine.adopt → registry.add_operator）的复合算子写进
    criteria-index.operators.composite。若 COMP-1 只认模块常量，自动登记的算子
    不被检验＝「声明了没人管」。故复合闭包须认 operators.composite 的**关系对**。
    """
    out = dict(COMPOSITES)
    try:
        idx = json.loads((Path(str(_P.eng("archive", ".criteria-index.json")))).read_text(encoding="utf-8"))
        ops = (idx.get("operators") or {}).get("composite") or {}
        rels = set((idx.get("operators") or {}).get("relation") or {})
        for name in ops:
            parts = re.split(r"[∘×xX]", str(name))
            if len(parts) == 2:
                a, b = parts[0].strip(), parts[1].strip()
                if a in rels and b in rels:
                    out.setdefault(str(name), (a, b))
    except Exception:
        pass
    return out


def composite_closure(criteria, declared_extra=None):
    """实测每种声明复合的承载实例数；返回 (rows, declared, 未声明覆盖)。

    承载判定（可复算）：判据条目的语义文本（cell+desc+scope+quantum）同时命中
    复合两算子 r1、r2 的语义词组 → 记为实例。**声明了复合却 0 实例**＝声明空话
    （WARN）；**未声明的复合只报覆盖**（观测面，不判缺陷）。
    """
    rows = []
    crit = criteria or {}
    _comp = dict(COMPOSITES)
    if declared_extra:
        _comp.update(declared_extra)
    for name, (r1, r2) in _comp.items():
        t1, t2 = _rel_terms(r1), _rel_terms(r2)
        hit = []
        for k, v in crit.items():
            blob = _tokens_of(v)
            if any(t in blob for t in t1) and any(t in blob for t in t2):
                hit.append(k)
        rows.append({"composite": name, "r1": r1, "r2": r2,
                     "instances": len(hit), "sample": hit[:3]})
    declared = set(_comp)
    implied = set()
    allrels = ("CONTAIN", "ALIGN", "CONSERVE", "COVER", "REFER", "JUDGE")
    for a in allrels:
        for b in allrels:
            if a != b:
                implied.add("%s∘%s" % (a, b))
    uncovered = sorted(implied - declared)
    return rows, sorted(declared), uncovered[:24]


# ============================================================ CONV-1 收敛律
def debt_series(root):
    """债务量 d 的时间序列 + 当前快照。

    第一性：收敛律需要**可比序列**（f: 轮 → 债务量）。本仓现有的可比序列是
    轨迹 `.traj.jsonl` 的 m.warn（门禁告警数；同一 sig 内可比），它天然是
    「未处置告警」的代理度量，且每轮记录（变化点序列）。
    当前快照 = `.warn-disposition.json` 中 debt+waived 条数（未处置欠账）。
    两者**同量纲**（都是「待处置的量」），但口径不同，故分别报出：
      - series（traj warn 序列）用于判趋势
      - current（WD debt+waived 快照）用于报现况
    读不到序列时如实返回单点 → 判 UNPROVEN（不冒充收敛）。
    """
    root = Path(root)
    wd_p = Path(str(_P.eng("archive", ".warn-disposition.json")))
    wd = json.loads(wd_p.read_text(encoding="utf-8")) if wd_p.is_file() else {}
    ents = wd.get("entries") or []
    d = sum(1 for e in ents if e.get("class") in ("debt", "waived"))

    seq = []
    # 历史序列：优先读 .conv-ledger.jsonl 的 {round, d, note} 行（R273 起由
    # lattice.record 每轮追加：d=WD debt+waived 快照，口径单一、跨轮可比）。
    # 其次退回 .traj.jsonl 的同 host/sig 段 warn 序列（跨 sig 不可比，双尺子）。
    rho = Path(str(_P.eng("archive", ".conv-ledger.jsonl")))
    if rho.is_file():
        try:
            for ln in rho.read_text(encoding="utf-8").splitlines():
                try:
                    o = json.loads(ln)
                except ValueError:
                    continue
                if "d" in o and isinstance(o.get("d"), (int, float)):
                    seq.append({"round": o.get("round"), "d": int(o["d"]),
                                "note": o.get("note") or ""})
        except OSError:
            pass
    if not seq:
        tp = Path(str(_P.eng("archive", ".traj.jsonl")))
        if tp.is_file():
            try:
                seg, cur = [], None
                for ln in tp.read_text(encoding="utf-8").splitlines():
                    try:
                        o = json.loads(ln)
                    except ValueError:
                        continue
                    m = o.get("m") or {}
                    w = m.get("warn")
                    if not isinstance(w, (int, float)):
                        continue
                    key = (o.get("host"), o.get("sig"))
                    if key != cur:
                        seg, cur = [], key
                    seg.append({"t": o.get("t"), "d": int(w),
                                "cri": m.get("cri"), "note": o.get("note") or "",
                                "sig": o.get("sig")})
                seq = seg
            except OSError:
                pass
    if not seq:
        seq = [{"round": None, "d": d, "note": "当前快照"}]
    return {"current": d, "series": seq}


def record(root, round_no=None, note=""):
    """每轮追加一个债务量点（append-only）：{round, d, note}。

    这是 CONV-1 的**载体产生端**——没有生产者，收敛律永远 UNPROVEN。
    只在轮末（登账后）调用，d = 该轮收口后的 WD debt+waived 快照。
    """
    root = Path(root)
    wd_p = Path(str(_P.eng("archive", ".warn-disposition.json")))
    wd = json.loads(wd_p.read_text(encoding="utf-8")) if wd_p.is_file() else {}
    ents = wd.get("entries") or []
    d = sum(1 for e in ents if e.get("class") in ("debt", "waived"))
    rho = Path(str(_P.eng("archive", ".conv-ledger.jsonl")))
    rec = {"round": round_no, "d": d, "note": note}
    existing = []
    if rho.is_file():
        for ln in rho.read_text(encoding="utf-8").splitlines():
            try:
                o = json.loads(ln)
            except ValueError:
                continue
            if "round" in o:
                existing.append(o)
    if round_no is not None and any(o.get("round") == round_no for o in existing):
        return {"ok": True, "appended": False, "why": "该轮已有点（幂等）", "d": d}
    with rho.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "appended": True, "d": d, "round": round_no}


def convergence(seq):
    """判定「债务量」在序列上是否收敛。

    收敛律（第一性）：
      - 尾部**连续不动** ≥2 轮（末段平台）⇒ 已到不动点 ⇒ CONVERGED（最强形态：有界）
      - 全程非增（每步 d(k+1) ≤ d(k)）⇒ MONOTONE（单调收敛）
      - 存在上升但上升点都有 note 合法化且**最后一次变化是下降** ⇒ OSCILLATING_LEGAL
        （振荡但收束，不判破裂；note 是新登记的合法化理由）
      - 无 note 的上升 ⇒ BROKEN（收敛破裂）
      - 点数 < 2 ⇒ UNPROVEN（不冒充收敛）

    为什么要分「不动点平台」与「单调」：μ/ν 的不动点语义里，收敛的终态是
    「再迭代一步集合不变」。d 的尾部连续相等就是 d 上的不动点——比「非增」
    更强（单调只是不减，可能还在缓慢下降；平台说明已经停住）。
    """
    pts = [p for p in (seq or []) if p.get("d") is not None]
    if len(pts) < 2:
        return {"verdict": "UNPROVEN", "why": "序列点 <2，不足以判趋势（不得冒充收敛）",
                "points": pts}
    ds = [p["d"] for p in pts]
    ups, no_note = [], []
    for i in range(1, len(pts)):
        if ds[i] > ds[i - 1]:
            ups.append({"from": pts[i - 1], "to": pts[i]})
            if not str(pts[i].get("note") or "").strip():
                no_note.append(pts[i])
    # 尾部平台：末尾连续相等
    tail_eq = 1
    for i in range(len(ds) - 1, 0, -1):
        if ds[i] == ds[i - 1]:
            tail_eq += 1
        else:
            break
    noninc = all(ds[i] <= ds[i - 1] for i in range(1, len(ds)))
    if noninc:
        return {"verdict": "CONVERGED" if tail_eq >= 2 else "MONOTONE",
                "tail_eq": tail_eq, "ups": ups, "no_note": no_note, "points": pts}
    if no_note:
        return {"verdict": "BROKEN", "ups": ups, "no_note": no_note, "points": pts}
    # 有合法化上升，看最后一次变化是否为下降
    last_dir = ds[-1] - ds[-2]
    return {"verdict": "OSCILLATING_LEGAL" if last_dir <= 0 else "BROKEN",
            "ups": ups, "no_note": no_note, "points": pts}


# ============================================================ check root
def check(root=None, emit=False):
    """跑三断言：返回 {errors, warnings, rows, metrics}。"""
    root = Path(root or DEFAULT_ROOT)
    errors, warnings, rows = [], [], []

    # --- L3-1 ---
    ok_k3, k3_rows = selftest_k3()
    if not ok_k3:
        bad = [n for n, c in k3_rows if not c]
        errors.append("L3-1 三值语义格：K3 真值表自证失败（%s）" % ", ".join(bad[:6]))
    rows.append({"item": "L3", "level": "体检位",
                 "doc": "通过" if ok_k3 else "未通过",
                 "guard": "ERROR（K3 运算真值表/一致性自证）",
                 "note": "三值语义格 K3：¬∧∨∀∃ %d 条真值表自证 %s；与 fail-closed 聚合一致"
                         % (len(k3_rows), "通过" if ok_k3 else "失败")})

    # --- COMP-1 ---
    try:
        idx = json.loads((Path(_P.eng("archive", ".criteria-index.json"))).read_text(encoding="utf-8"))
        crit = idx.get("criteria") or {}
        comp_rows, declared, uncovered = composite_closure(crit, _declared_composites())
        empty = [r for r in comp_rows if r["instances"] == 0]
        for r in comp_rows:
            if r["instances"] == 0:
                warnings.append("COMP-1 复合闭包：声明复合 %s 无承载实例（声明=空话）"
                                % r["composite"])
        rows.append({"item": "CMP", "level": "体检位",
                     "doc": "通过" if not empty else "有缺口",
                     "guard": "WARN（声明的复合无实例）；未声明复合只报覆盖不判缺陷",
                     "note": "复合 %d 声明，%d 有实例；未声明覆盖 %d（观测面）"
                             % (len(comp_rows), len(comp_rows) - len(empty),
                                len(uncovered))})
    except Exception as exc:  # noqa: BLE001
        errors.append("COMP-1 复合闭包体检不可执行：%s" % str(exc)[:80])
        rows.append({"item": "CMP", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(exc)[:80]})

    # --- CONV-1 ---
    try:
        ser = debt_series(root)
        conv = convergence(ser["series"])
        rows.append({"item": "CONV", "level": "体检位",
                     "doc": "通过" if conv["verdict"] in ("CONVERGED","MONOTONE") else "有缺口",
                     "guard": "ERROR（连续上升无 note）/ WARN（UNPROVEN）",
                     "note": "债务量 d=%d；序列 %d 点；裁定 %s"
                             % (ser["current"], len(ser["series"]), conv["verdict"])})
        if conv["verdict"] == "BROKEN":
            errors.append("CONV-1 收敛律：债务连续上升且无 note —— %s"
                          % json.dumps(conv["broken"], ensure_ascii=False)[:120])
        elif conv["verdict"] == "UNPROVEN":
            warnings.append("CONV-1 收敛律：%s" % conv["why"])
    except Exception as exc:  # noqa: BLE001
        errors.append("CONV-1 收敛律体检不可执行：%s" % str(exc)[:80])
        rows.append({"item": "CONV", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(exc)[:80]})

    return {"errors": errors, "warnings": warnings, "rows": rows,
            "l3": {"ok": ok_k3, "rows": k3_rows}}


def coverage(root=None):
    """三断言的覆盖读数（供 spaces.py 四元组格与 gate 汇总用）。"""
    r = check(root)
    return {
        "CONV-1": r["rows"][2]["note"],
        "COMP-1": r["rows"][1]["note"],
        "L3-1": r["rows"][0]["note"],
        "errors": r["errors"], "warnings": r["warnings"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--record", type=int, default=None,
                    help="追加债务量点（轮号；d=WD debt+waived 快照）")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.record is not None:
        rec = record(a.root, a.record, a.note or "R273 收口：d=WD debt+waived 快照")
        if a.json:
            print(json.dumps(rec, ensure_ascii=False))
        else:
            print("CONV 点：%s" % rec)
        return 0
    r = check(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("数学闭环三断言（R273）：")
        for row in r["rows"]:
            print("  %-4s %s | %s" % (row["item"], row["doc"], row["note"]))
        for w in r["warnings"]:
            print("  ~ " + w)
        for e in r["errors"]:
            print("  ! " + e)
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
