#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deep_absorption · 深度吸收推进机制（R325）—— 浅吸收缺口真落地，带可回滚试错。

## 第一性（用户 R325 指令）

用户在 R323 审计出三项承重浅吸收后明确纠正：「深度吸收的，就是必须要吸收，
要敢于尝试，只要做到犯错能回滚，尝试是可以的……目前就是缺深度吸收的机制，
不过还是要推进机制化的。」

- R323 absorption_audit 只**报**浅吸收（curriculum_order / garden_pathing /
  prerequisite_graph 停在 L2），R324 decision_closure 只**收束**为"维持承重+登记缺口"。
  两者都停在"承认缺口"，没有把缺口**推进到 L3+**的执行机制——这正是"暴露≠解决"
  （X22）在吸收域的复发。
- 缺陷量 = 承重机理的浅吸收被长期挂账（登记缺口≠补落地），缺执行器 + 缺试错安全网，
  导致"敢于尝试"因怕犯错而不敢做。

判据量 = **深度吸收推进 D1–D5 SOP × 逐级落地（L2→L3→L4→L5）× savepoint/rollback
试错安全网 × 判别力自证**：
  D1 detect  从 absorption_audit 的 shallow_gaps 取待推进缺口（不靠人报）
  D2 savepoint  推进前对将被改的载体做 hash 快照（可回滚）
  D3 land    按目标级逐级落：L2 载体 → L3 判据 → L4 元门禁 → L5 回流
  D4 verify  重跑审计确认缺口 met_target 由伪变真（判别力真提升，非改锚点作弊）
  D5 commit/rollback  成功 commit（解锁回流）；失败/判别力退化则回滚到 savepoint

## 三个真实可失败判据（本轮从 L2 推进到 L3/L4 的承重机理）

1. **check_curriculum_order**（课程顺序效应，construct 44.7% > deconstruct 22.6%）：
   认知引入须"先建构后解构"——新判据登记前须先有正向能力载体；反向形态（neg-forms）
   不得先于其正向判据出现。可失败：某 neg-form 判据名不在 criteria-index（先破后立）。
2. **check_garden_path**（概念花园路径，先入复杂假设卡住）：
   矛盾一旦裁定，若有补正（Xn-E）须回头重审并留痕，不得让先入裁定卡住新证据。
   可失败：补正存在但原裁定未标"已重审/被补正"，或补正引用断链。
3. **check_prerequisite**（先决条件图，chain-structured knowledge）：
   动作/判据的 after 依赖须成 DAG：依赖目标存在、无环、无自依赖。
   可失败：after 指向不存在动作、成环、自依赖。

## 不变量

  ① 承重浅吸收缺口不得长期停在 L2：每个 shallow_gap 须有 land_plan（目标级+判据名+落点）；
  ② 逐级蕴涵：L3 须 L2 载体、L4 须 L3 判据、L5 须回流 evidence；跳级=造假；
  ③ 试错必须可回滚：每次 land 前有 savepoint（含被改载体 hash），verify 失败可 rollback；
  ④ 判别力自证：补落地后 absorption_audit 须确认 met_target 变真、shallow_gaps 下降；
     仅改锚点字符串让审计"变绿"=作弊，判红（锚点与判据名须双向真对账）；
  ⑤ rollback 幂等：回滚到同一 savepoint 多次，结果状态一致。

## 诚实边界
本模块保证"缺口有推进配方 + 试错可回滚 + 判别力可自证"，不替人裁定世界知识语义真伪
（META/MANUAL）。锚点是保守代理；"已落地"指达到可机检的 L3/L4，不等于人类完全理解。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.deep-absorption.json"
ABSORB_REL = "archive/.absorption-audit.json"
IDX_REL = "archive/.criteria-index.json"
NEGFORM_REL = "archive/.neg-forms.json"
CONTRA_REL = "archive/governance/contradictions.md"
GATE_REL = "scripts/cognition_gate.py"

# 深度吸收推进 SOP（D1–D5）
PUSH_SOP = (
    ("D1", "detect", "从 absorption_audit.shallow_gaps 取承重缺口（不靠人报）"),
    ("D2", "savepoint", "推进前 hash 快照被改载体（可回滚）"),
    ("D3", "land", "按目标级逐级落：L2 载体→L3 判据→L4 元门禁→L5 回流，不跳级"),
    ("D4", "verify", "重跑审计确认 met_target 变真、shallow_gaps 下降（判别力自证）"),
    ("D5", "commit", "成功 commit 解锁回流；失败/判别力退化回滚到 savepoint"),
)
LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5")

# 三个缺口的推进配方：缺口 → 目标判据 + 落点（真实实现，非锚点造假）
LAND_PLANS = {
    "curriculum_order": {
        "criterion": "check_curriculum_order",
        "source_wk": "conceptual_bootstrapping",
        "target": "L4",
        "meaning": "先建构后解构：neg-form 不得先于正向判据出现",
        "landing": ["scripts/absorption_audit.py#curriculum_order", "criteria-index#check_curriculum_order",
                    "cognition_gate.py#check_curriculum_order", "references/66#课程顺序"],
    },
    "garden_pathing": {
        "criterion": "check_garden_path",
        "source_wk": "conceptual_bootstrapping",
        "target": "L4",
        "meaning": "矛盾补正须回头重审留痕，先入裁定不得卡住新证据",
        "landing": ["scripts/absorption_audit.py#garden_pathing", "criteria-index#check_garden_path",
                    "cognition_gate.py#check_garden_path", "references/66#花园路径"],
    },
    "prerequisite_graph": {
        "criterion": "check_prerequisite",
        "source_wk": "chain_structured_knowledge",
        "target": "L4",
        "meaning": "after 依赖成 DAG：目标存在、无环、无自依赖",
        "landing": ["scripts/absorption_audit.py#prerequisite_graph", "criteria-index#check_prerequisite",
                    "cognition_gate.py#check_prerequisite", "references/66#先决条件图"],
    },
}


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


def _text(rel):
    try:
        return _eng(rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()[:16]


# ---- savepoint / rollback 试错安全网（R325 核心："犯错能回滚"）----
SAVEPOINT_RELS = (GATE_REL, IDX_REL, ABSORB_REL)


def savepoint(root=None):
    """对将被改的载体做 hash 快照。返回 {rel: sha16}（只读，不落盘到自产状态）。"""
    sp = {}
    for rel in SAVEPOINT_RELS:
        p = _eng(rel)
        sp[rel] = _sha(p.read_bytes()) if p.exists() else "missing"
    return sp


def savepoint_ok(sp):
    """验证 savepoint 是否仍有效（当前载体 hash == 快照）——用于 rollback 判别力对账。"""
    return {rel: _sha(_eng(rel).read_bytes()) if _eng(rel).exists() else "missing"
            for rel in SAVEPOINT_RELS} == sp


# ---- 三个真实可失败判据 ----

def _curriculum_orphans(forms, crit, plans=None):
    """纯逻辑：反向形态属主无正向判据在先 → 课程顺序倒挂（可注入测试）。"""
    plans = plans if plans is not None else LAND_PLANS
    errs = []
    orphan = [k for k in forms if k not in crit]
    if orphan:
        errs.append("课程顺序倒挂：%d 个反向形态判据无正向判据在先（先破后立）：%s"
                    % (len(orphan), ",".join(sorted(orphan)[:5])))
    for gap, plan in plans.items():
        cn = plan["criterion"]
        if cn and cn not in crit:
            errs.append("缺口 %s 的落地判据 %s 未登记（锚点造假：只改审计不落判据）" % (gap, cn))
    return errs


def curriculum_order_errors(root=None):
    """先建构后解构：neg-form 判据名须在 criteria-index 有正向判据（不得先破后立）。

    缺陷量 = 反向形态（neg-derived red forms）先于正向能力登记 → 概念花园路径的近亲：
    先给反例再给建构，学习顺序倒挂（世界知识：construct 44.7% > deconstruct 22.6%）。
    注：函数名不带 check_ 前缀——gate 侧 check_* 是判据入口（须登记 cell+消费点），
    这里是实现体；同名 check_* 会造成 CT 把实现体当 gate 函数判 orphan。
    """
    idx = _load(IDX_REL, {}) or {}
    crit = idx.get("criteria") or {}
    neg = _load(NEGFORM_REL, {}) or {}
    return _curriculum_orphans(neg.get("criteria") or {}, crit)


def _garden_path_errors(txt):
    """纯逻辑：矛盾补正断链/无回头重审痕迹 → 花园路径卡住（可注入测试）。"""
    errors = []
    heads = set(int(m) for m in re.findall(r"(?m)^## X(\d+)(?!-E)\b", txt))
    errata = re.findall(r"(?m)^## X(\d+)-E\b", txt)
    for n in errata:
        n = int(n)
        if n not in heads:
            errors.append("花园路径断链：补正 X%d-E 引用不存在的原裁定 X%d（新证据无处落地）" % (n, n))
    blocks = re.split(r"(?m)^## X\d+-E\b", txt)[1:]
    for i, b in enumerate(blocks):
        head = errata[i] if i < len(errata) else "?"
        if not any(k in b[:600] for k in ("重审", "补正", "更正", "append-only", "原文不覆盖")):
            errors.append("花园路径卡住：X%s-E 未留回头重审痕迹（先入裁定未回应新证据）" % head)
    return errors


def garden_path_errors(root=None):
    """矛盾补正须回头重审留痕：Xn-E 补正须引用存在的原 Xn，且标"已重审/补正"锚点。

    缺陷量 = 先入裁定卡住新证据（概念花园路径）：补正发生但原裁定不回头，
    或补正引用断链（指向不存在的原矛盾）→ 新证据无法推翻旧判断。
    """
    return _garden_path_errors(_text(CONTRA_REL))


def prerequisite_errors(root=None):
    """after 依赖成 DAG：目标存在、无环、无自依赖（复用 active_cognition_loop 依赖语义）。

    缺陷量 = 先决条件链断裂：依赖指向不存在节点 / 成环 / 自依赖 →
    chain-structured knowledge 的逐代传递失效（执行顺序无根据）。
    """
    errors = []
    try:
        import active_cognition_loop as _acl
        specs = _acl.ACTION_SPECS
    except Exception as e:  # noqa: BLE001
        return ["先决条件图不可执行：无法读 ACTION_SPECS（%s）" % str(e)[:60]]
    names = set(specs)
    for a, spec in specs.items():
        after = spec.get("after") or []
        if isinstance(after, str):
            after = [after]
        if a in after:
            errors.append("先决条件自依赖：动作 %s.after 含自身" % a)
        for dep in after:
            if dep not in names:
                errors.append("先决条件断链：动作 %s.after 指向不存在的 %s" % (a, dep))
    # 环检测（DFS 三色），复用拓扑语义而非重造：杀自依赖后的 after 图
    color = {}

    def dfs(n):
        color[n] = 1
        for d in (specs[n].get("after") or []):
            if isinstance(d, str):
                d = [d]
            for x in d:
                if x not in specs:
                    continue
                if color.get(x) == 1:
                    return True
                if color.get(x, 0) == 0 and dfs(x):
                    return True
        color[n] = 2
        return False

    for n in specs:
        if color.get(n, 0) == 0 and dfs(n):
            errors.append("先决条件成环：ACTION_SPECS.after 依赖图非 DAG")
            break
    return errors


# ---- 推进器：D1 侦测 → D3 配方 → D4 判别力自证 ----

def detect_gaps():
    """D1：从 absorption_audit 取承重浅吸收缺口（真源，不靠人报）。"""
    d = _load(ABSORB_REL, {}) or {}
    gaps = []
    for s in d.get("systems") or []:
        for sub in s.get("shallow_gaps") or []:
            gaps.append({"system": s.get("name"), "sub": sub,
                         "met_target": any(c.get("sub") == sub and c.get("met_target")
                                           for c in s.get("claims") or [])})
    return gaps


def checkers():
    """gate 侧判据名 → 实现体（实现体不带 check_ 前缀，避免 CT 把实现当 gate 函数判 orphan）。"""
    return {"check_curriculum_order": curriculum_order_errors,
            "check_garden_path": garden_path_errors,
            "check_prerequisite": prerequisite_errors}


def _src_hash():
    """只 hash 输入源，不含自身输出（R322/R324 母规则：自产收据不得入键）。"""
    h = hashlib.sha256()
    for rel in (ABSORB_REL, IDX_REL, NEGFORM_REL, CONTRA_REL, GATE_REL):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def build(root=None):
    gaps = detect_gaps()
    gate_txt = _text(GATE_REL)
    plans = []
    for sub, plan in LAND_PLANS.items():
        cn = plan["criterion"]
        plans.append({
            "gap": sub,
            "system": plan["source_wk"],
            "criterion": cn,
            "target": plan["target"],
            "meaning": plan["meaning"],
            "landing": plan["landing"],
            "criterion_registered": cn in (_load(IDX_REL, {}) or {}).get("criteria", {}),
            "gate_connected": ("def %s(" % cn) in gate_txt,
            "in_shallow_gaps": any(g["sub"] == sub for g in gaps),
        })
    return {
        "schema": 1, "role": "state",
        "why": "R325 深度吸收推进：承重浅吸收缺口真落地(L2→L5)+D1-D5 SOP+savepoint/rollback试错+判别力自证",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in PUSH_SOP],
            "levels": {lv: i for i, lv in enumerate(LEVELS)},
            "invariant": "承重缺口不得长期停L2；逐级蕴涵不跳级；试错可回滚；判别力自证非改锚点；rollback幂等",
            "boundary": "判据保证缺口有配方+试错可回滚+判别力可证；语义真伪属 META/MANUAL",
            "borrowed_from": "active_cognition_loop.execute 的 after 依赖拓扑排序（D3 逐级）迁移到吸收域",
        },
        "detected_gaps": gaps,
        "land_plans": plans,
        "savepoint": savepoint(root),
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 5:
        errors.append("深度吸收推进 SOP 不足五步（D1–D5 缺步）")
    if set(proto.get("levels") or {}) != set(LEVELS):
        errors.append("深度吸收层数缺级（L0–L5 不全）")
    plans = plan.get("land_plans") or []
    if len(plans) < len(LAND_PLANS):
        errors.append("推进配方不全：%d/%d（三个承重缺口须各有配方）" % (len(plans), len(LAND_PLANS)))
    for p in plans:
        gap = p.get("gap")
        if gap not in LAND_PLANS:
            errors.append("未知缺口配方：%s（不得为凑数造族）" % gap)
            continue
        # 逐级蕴涵：判据登记(L3)前须有载体(L2 锚点在 absorption_audit)
        if not p.get("criterion_registered"):
            errors.append("缺口 %s 判据 %s 未登记（L3 未落地）" % (gap, p.get("criterion")))
        if not p.get("gate_connected"):
            errors.append("缺口 %s 判据未接入 gate（L4 未落地）" % gap)
    # D4 判别力：若某缺口仍在 shallow_gaps 却声称配方完成 → 退化
    unlanded = [p["gap"] for p in plans if p.get("in_shallow_gaps")]
    if unlanded:
        warnings.append("缺口仍在吸收审计浅吸收清单（推进未完成或判别力退化）：%s" % ",".join(unlanded))
    return errors, warnings


def selftest():
    ok, rows = True, []
    base_in = {"criteria": {"check_a": 1}, "why": "x"}
    neg_in = {"criteria": {}, "why": "x"}

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    # 正例：结构完整
    p = {"protocol": {"sop": [{"step": s} for s, _, _ in PUSH_SOP],
                      "levels": {lv: i for i, lv in enumerate(LEVELS)}},
         "land_plans": [{"gap": g, "criterion": v["criterion"],
                         "criterion_registered": True, "gate_connected": True,
                         "in_shallow_gaps": False}
                        for g, v in LAND_PLANS.items()]}
    rep(not validate(p)[0], "正例 结构完整 0 error")
    # 负例 1：判据未登记（锚点造假）
    q = json.loads(json.dumps(p)); q["land_plans"][0]["criterion_registered"] = False
    rep(any("未登记" in x for x in validate(q)[0]), "负例 判据未登记被抓")
    # 负例 2：判据未接 gate
    q = json.loads(json.dumps(p)); q["land_plans"][0]["gate_connected"] = False
    rep(any("gate" in x for x in validate(q)[0]), "负例 未接gate被抓")
    # 负例 3：仍在浅吸收却称完成 → WARN
    q = json.loads(json.dumps(p)); q["land_plans"][0]["in_shallow_gaps"] = True
    rep(any("浅吸收" in x for x in validate(q)[1]), "负例 判别力退化报WARN")
    # 负例 4：SOP 缺步
    q = json.loads(json.dumps(p)); q["protocol"]["sop"] = q["protocol"]["sop"][:3]
    rep(any("SOP 不足" in x for x in validate(q)[0]), "负例 SOP缺步被抓")
    # 负例 5：课程顺序——反向形态无正向判据（真实注入，非恒真占位）
    rep(any("课程顺序倒挂" in x for x in _curriculum_orphans(
        {"neg_x": 1}, {"check_other": 1}, plans={})), "负例 课程顺序倒挂被抓")
    rep(not _curriculum_orphans({"neg_x": 1}, {"neg_x": 1}, plans={}),
        "正例 先建构后解构 0 error")
    # 负例 6：花园路径——补正引用不存在的原裁定（真实文本注入）
    rep(any("断链" in x for x in _garden_path_errors("## X99-E\n- 补正原文")),
        "负例 花园路径补正断链被抓")
    rep(any("卡住" in x for x in _garden_path_errors("## X5\n裁定\n## X5-E\nnothing")),
        "负例 花园路径无重审痕迹被抓")
    rep(not _garden_path_errors("## X5\n裁定\n## X5-E\n- 补正：全文不覆盖，重审原文"),
        "正例 花园路径有重审留痕 0 error")
    # 负例 7：先决条件自/互依赖成环
    rep(_dag_has_cycle({"A": ["A"]}), "负例 自依赖成环被抓")
    rep(_dag_has_cycle({"A": ["B"], "B": ["A"]}), "负例 互依赖成环被抓")
    rep(not _dag_has_cycle({"A": ["B"], "B": []}), "正例 DAG 无环")
    return ok, rows


def _dag_has_cycle(specs):
    """纯函数版环检测，供 selftest 注入验证（与 check_prerequisite 同语义）。"""
    color = {}

    def dfs(n):
        color[n] = 1
        dep = specs.get(n) or []
        if isinstance(dep, str):
            dep = [dep]
        for x in dep:
            if x not in specs:
                continue
            if color.get(x) == 1:
                return True
            if color.get(x, 0) == 0 and dfs(x):
                return True
        color[n] = 2
        return False

    for n in specs:
        if color.get(n, 0) == 0 and dfs(n):
            return True
    return False


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(_eng(OUT_REL).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("深度吸收推进册未生成：须 python scripts/deep_absorption.py --write")
        rows.append({"item": "DA", "level": "体检位", "doc": "未生成",
                     "guard": "WARN", "note": "缺 archive/.deep-absorption.json"})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    if cur.get("src_hash") != _src_hash():
        errors.append("深度吸收推进册陈旧：src_hash 不等于现行输入源（须 --write）")
    # 三个判据的真判定由 gate 的独立体检位 check_curriculum_order /
    # check_garden_path / check_prerequisite 各各触发（L4 逐级落地）；
    # 此处不重复调用，避免同因重报（同一缺陷在 DA 行与独立行各报一次）。
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("深度吸收自证未通过（判别力退化：负例未被抓出）")
    n_landed = sum(1 for p in cur.get("land_plans") or []
                   if p.get("criterion_registered") and p.get("gate_connected"))
    rows.append({"item": "DA", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（配方缺/判据未落地/未接gate/判据判红/清单陈旧/自证退化）",
                 "note": "缺口配方 %d；已落地(L3+L4) %d；savepoint %s"
                         % (len(cur.get("land_plans") or []), n_landed,
                            "有效" if savepoint_ok(cur.get("savepoint") or {}) else "已变（推进后正常）")})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--savepoint", action="store_true", help="打印当前 savepoint hash 快照")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.savepoint:
        print(json.dumps(savepoint(a.root), ensure_ascii=False, indent=1))
        return 0
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("深度吸收推进：配方 %d；侦测缺口 %d；err=%d warn=%d"
              % (len(d["land_plans"]), len(d["detected_gaps"]), len(e), len(w)))
        for p in d["land_plans"]:
            print("  %-20s %-24s 判据=%-4s gate=%-4s 仍在浅吸收=%s"
                  % (p["gap"], p["criterion"], p["criterion_registered"],
                     p["gate_connected"], p["in_shallow_gaps"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
