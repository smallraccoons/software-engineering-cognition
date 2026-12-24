#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""say_do_alignment · 知行合一对账元机制（R326）。

## 第一性：不是再造一个判据，是把四个碎片的共同母题升抽象层

仓库里已有四个"说↔做对账"的碎片，各守一个对象：
  · absorption_audit  —— 吸收深度 L0-L5（声明锚点 vs 实测级）
  · active_cognition_loop —— 执行收据（DECISION 声明 vs decision_ref 登记 / EXECUTE 有 receipt）
  · docnum —— 文档断言读数 vs 只读命令回源
  · scope_check R6 —— universe.kind 声明 vs 代码实测枚举

它们都正确，但缺一个**横跨所有认知对象**的双向对账：任一"声明"(say) 必须有
对应"执行证据"(do)，任一"执行"(do) 必须有对应"声明登记"(say)。按 R154 判别式，
这对任意认知声明成立（不含具体对象标识），属机制而非实例——故升为元机制，
而不是在四处各打一个补丁。

## 缺陷量（实测，非假设）

1. 吸收史失配：`counterexample_required` 吸收表声明"反例强制已吸收"（say=L5 语义），
   absorption_audit 实测 L3、broke_at=L4、未闭环。但 do 侧机制**真做了**
   （check_cognitive_bootstrap 在 gate 真接入、falsifier 缺失判红、selftest 负例真跑）。
   根因 = L4 锚点字符串写成 selftest 文案 `无反例被抓`，而 L4 判定只搜 gate 文本的
   判据名（sibling 用 `check_cognitive_bootstrap`）。这是"做到位了、审计报低"，
   与"引用冒充吸收"(X28) 反向的 say-do 失配。
2. 执行未登记：active_cognition_loop 有 5 条 ABL DECISION 无 decision_ref（say 缺）。
   按 X19 边界，创作裁定留人——但"留人"是裁定，须登记为显式豁免，不是静默空缺。

## 判据量（量纲对齐缺陷量）

对账方向 = say↔do 双向（这是既有"结构↔内容"之外的第三个对账方向）：
  say→do：声明须有执行证据（gate 接入 + 判据登记 + 负例实证）
  do→say：执行须有声明登记（DECISION 有 ref，或显式豁免）

四类失配（每类可失败，非恒真）：
  SAY_ONLY   声明已吸收但 do 侧未检出（覆盖缺口·检测缺口≠缺席证明）→ ERROR（引用冒充吸收的推广）
  DO_ONLY    执行了却无声明/豁免        → WARN（X19 边界：可豁免须显式）
  SAY_GT_DO  声明达标却未闭环（说高于做证据）→ ERROR（本轮 counterexample_required）
  ANCHOR_WEAK L4 锚点非 gate 真判据名   → ERROR（防改串刷绿，R325 红线）

## 元机制：防"静默改 say 迁就 do"

锚点合法性是元判据：L3 锚点须在 criteria-index 真登记、L4 锚点须在 cognition_gate
真有 check_* 定义。把锚点改成 selftest 文案或不存在的名字让审计变绿 → ANCHOR_WEAK
判红。这保证"补齐"只能是接真判据/真登记，不是字符串游戏。

## SOP S1-S6（机制化，不靠人记得）
  S1 locate   从权威源定位每个 claim 的 say 侧（吸收表/声明文档）与 do 侧（gate/index）
  S2 grade    对 say 侧声明定级，对 do 侧实测定级（复用 absorption_audit 的级）
  S3 reconcile 双向对账，判四类失配
  S4 land     失配落产生层：say>do 且 do 真做了 → 修锚点到真判据；真没做 → 接判据
  S5 verify   判别力自证：注入负例（声明无证据/锚点造假/执行未登记）须判红
  S6 reflow   回流产生层与账本，更新 do 侧读数，闭环

## Loop（回流）
  absorption_audit 产实测级 → say_do_alignment 对账 → 失配回流 absorption_audit 锚点
  / criteria-index / gate → 重跑 absorption_audit → 实测级上升 → 对账收敛。

## 诚实边界
  · 语义真伪属 META/MANUAL：本模块判"声明与执行证据是否对账"，不替人裁定机理真值。
  · X19 创作裁定留人是裁定，机器只要求"显式登记豁免"，不代裁内容。
  · L5 回流 evidence 仍须真实复用后补，不预支（沿用 R325 守夜点）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.say-do-alignment.json"
ABS_REL = "archive/.absorption-audit.json"
IDX_REL = "archive/.criteria-index.json"
GATE_REL = "scripts/cognition_gate.py"
ACL_REL = "archive/.active-cognition-loop.json"
ABS_TABLE = "references/58-算子归纳与业界同构吸收.md"

# do 侧判据名 → 它守的 claim（真对账：判据须真在 gate/index 存在）
DO_GUARDS = {
    "check_cognitive_bootstrap": ["cache_and_reuse", "reprocessing", "counterexample_required",
                                  "assembly_index", "concrete_to_abstract"],
    "check_curriculum_order": ["curriculum_order"],
    "check_garden_path": ["garden_pathing"],
    "check_prerequisite": ["prerequisite_graph"],
    "check_fca_audit": ["audit_trail_accepted", "audit_trail_counterexample_log",
                        "audit_trail_contradiction_log", "audit_trail_correction"],
    "check_contradictions": ["audit_trail_contradiction_log"],
    "check_perspective": ["multi_perspective", "perspective_compare"],
    "check_convergence": ["convergence"],
    "check_shared_inherit": ["shared_to_individual"],
    "check_reformalize": ["reformalize_to_community"],
    "check_assembly_dynamics": ["assembly_dynamics"],
    "check_distill": ["iterated_editing_distill"],
    "check_steps_converge": ["performance_up_steps_down"],
    # R328（第9轮）：LSP/MCP 与 Adversarial Review 吸收新增承重 claim。
    # 判据事实上在守这些 claim（host_capability 检查宿主 load/hook/claim 三态证据对账
    # ＝协议解耦与重叠域仲裁；mech_attribution 检查归因四要素＝评审意见证据绑定），
    # 此前缺席映射表导致 SAY_ONLY/ANCHOR_WEAK 误报。回流产生层补全，非改串刷绿。
    "check_host_capability": ["protocol_decoupling", "domain_overlap_arbitration",
                              "capability_negotiation", "information_sync"],
    "check_host_sync": ["information_sync"],
    # critique_evidence_binding 真守者是 say_do_alignment 自身（ANCHOR_WEAK）；
    # 不挂在 check_mech_attribution（那是判据归属态，与评审意见证据绑定不同量纲）。
    "check_say_do_alignment": ["critique_evidence_binding", "over_editing_guard", "feedback_loop"],
    # R331 深度吸收（工程控制论 + 软件架构）：新 claim 的 do 侧真守者。
    # 不写空映射——每条都对应 gate 里真守该 claim 的判据。
    "check_active_cognition_loop": ["loop_stability"],   # 它守 _topo_complete_errors
    "check_silence_and_fail_open": ["fault_tolerance"],  # 它守 fail-closed/不静默
    "check_scope_split": ["separation_of_concerns"],     # 它守 作用域分档
    "check_skill_distribution": ["single_source_of_truth"],  # 它守 两侧哈希对账
    # R356：check_family_cap 已改为纯规模观测（无上限），不再谎称它守 module_cohesion；
    # do 侧真守者是 check_family_split（按 cell 组成给混格/拆分复核候选，不按数量）。
    "check_family_split": ["module_cohesion"],
    "check_generated_block": ["dependency_direction"],   # 它守 派生层禁手改(D→C)
    # R332 深度把握工程控制论：新增三承重 claim 的 do 侧真守者 = control_loop_lens
    # （把 6 条横跨轴串成控制回路，observe/actuate/回路闭合 各为一段）。
    "check_control_loop_lens": ["observability", "controllability", "control_loop_closure"],
}

SOP = (
    ("S1", "locate", "定位每个 claim 的 say 侧（声明文档）与 do 侧（gate/index/收据）"),
    ("S2", "grade", "say 定声明级、do 定实测级（复用 absorption_audit 六级量纲）"),
    ("S3", "reconcile", "双向对账，判 SAY_ONLY/DO_ONLY/SAY_GT_DO/ANCHOR_WEAK"),
    ("S4", "land", "失配落产生层：锚点造假→接真判据；真没做→接判据登记；留人裁定→显式豁免"),
    ("S5", "verify", "判别力自证：注入负例须判红，防恒真"),
    ("S6", "reflow", "回流产生层与账本，重跑实测使对账收敛"),
)
META_SOP = (
    ("M1", "anchor-legality", "L3 锚点须在 criteria-index 真登记；L4 锚点须是 gate 真 check_* ——防改串刷绿"),
    ("M2", "direction", "say→do 与 do→say 都须扫；只扫一向漏报反向失配"),
    ("M3", "boundary", "X19 裁定留人非静默空缺，须显式登记豁免，机器不代裁"),
    ("M4", "reflow-source", "失配修复回流产生层（吸收表/判据/gate），不手改派生审计结论"),
)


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


def _gate_check_names():
    p = _eng(GATE_REL)
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return set()
    return set(re.findall(r"(?m)^def (check_\w+)\s*\(", txt))


def _gate_called_checks():
    """gate 主流程真接入的 check_*（非仅定义）——按 `x = check_y(root)` 调用点。"""
    p = _eng(GATE_REL)
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return set()
    # R331 射程修复：原正则只认单参 `check_y(root)` 调用形，漏了多参调用
    # （如 `check_generated_block(root, skill)` 在 gate 真被调用却 do=false →
    #  dependency_direction 误报 SAY_ONLY）。改为匹配任意参数表。
    return set(re.findall(r"=\s*(check_\w+)\s*\(", txt))


def _index_criteria():
    idx = _load(IDX_REL, {})
    return set((idx.get("criteria") or {}).keys())


def _claim_guards(sub):
    """claim → 守它的判据名集合（DO_GUARDS 是 guard→claims，这里反向查）。"""
    return {g for g, subs in DO_GUARDS.items() if sub in subs}


def do_guard_status(claim_sub, gate_defs, gate_called, idx):
    """返回该 claim 的 do 侧证据：[(guard, where)]。真对账，认 gate/index 真对象。"""
    out = []
    for guard in sorted(_claim_guards(claim_sub)):
        if guard in idx:
            out.append((guard, "criteria-index"))
        if guard in gate_defs and guard in gate_called:
            out.append((guard, "gate-called"))
    return out


def source_anchor_weak(sub, anchors, gate_called, idx):
    """L4 锚点合法性元判据（审源定义，非审产出 evidence）。

    射程理由：弱锚点恰恰导致审计 evidence 缺失（counterexample_required 因弱锚点
    停在 L3、L4 evidence 为空），若从产出 evidence 判就会漏掉根因。故直接读
    absorption_audit.WORLD_KNOWLEDGE 的源 anchors。

    合法 L4 锚点须满足：是 check_* 名 ∧ 真在 gate 主流程接入 ∧ 真守该 sub（DO_GUARDS）。
    把锚点改成 selftest 文案或不守该 claim 的真判据名刷绿 → 判弱。
    """
    l4 = list(anchors.get("L4") or [])
    if not l4:
        return False
    guards = _claim_guards(sub)
    for a in l4:
        s = str(a)
        name = s.split(":", 1)[1] if s.startswith("gate:") else s
        if not name.startswith("check_"):
            continue  # 文案锚点，继续看有没有别的真判据
        if name in gate_called and name in guards:
            return False  # 至少一个真判据名且真守此 claim → 锚点合法
    # 有 L4 锚点但无一个真判据名 → 弱锚点（文案冒充判据 / 判据不守此 claim）
    return True


def build(root=None):
    abs_data = _load(ABS_REL, {})
    gate_defs = _gate_check_names()
    gate_called = _gate_called_checks()
    idx = _index_criteria()
    acl = _load(ACL_REL, {})
    tbl = _eng(ABS_TABLE)
    tbl_txt = tbl.read_text(encoding="utf-8", errors="ignore") if tbl.exists() else ""

    # say 侧源定义：absorption_audit.WORLD_KNOWLEDGE 的 anchors（判弱锚点须审源）
    src_anchors = {}
    try:
        import absorption_audit as _aa
        for wk in _aa.WORLD_KNOWLEDGE:
            for c in wk["claims"]:
                src_anchors[c["sub"]] = c.get("anchors") or {}
    except Exception:  # noqa: BLE001
        pass

    units = []
    for sysx in abs_data.get("systems") or []:
        for c in sysx.get("claims") or []:
            sub = c.get("sub")
            level = c.get("level")
            bearing = bool(c.get("bearing"))
            guards = do_guard_status(sub, gate_defs, gate_called, idx)
            declared_level = level
            # say 侧：吸收表/声明文档里出现该子机理名即"声明已吸收"
            say = sub.lower() in tbl_txt.lower() or any(
                sub.lower() in str(a).lower() for a in (c.get("evidence") or {}).values())
            # do 侧：有 gate 真接入的判据
            do = any(w == "gate-called" for _, w in guards)
            kinds = []
            # SAY_ONLY：承重 claim 声明已吸收但 do 侧未检出（覆盖缺口——检测缺口非缺席证明）
            # R449 非实例修复：原 `sub not in DO_GUARDS` 恒真（DO_GUARDS 键是 check_* 判据名、
            # sub 是 claim 名永不相等）已删；do 侧检测只认赋值形调用（extend/if/return 形盲区），
            # 未检出≠不存在，判词同步降格为覆盖缺口（偏差腿纪律·代理量不升格为直接量）。
            if bearing and say and not do:
                kinds.append("SAY_ONLY")
            if do and not say:
                kinds.append("DO_ONLY")
            # 锚点合法性只审承重 claim：背景机理目标 L1-2（R323 分级 SOP），
            # L4 锚点写法不承载"吸收造假"缺陷量——否则 12 个背景机理被误伤（射程过宽）。
            lvl_n = {"L0": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5, "NONE": -1}
            weak = bearing and source_anchor_weak(sub, src_anchors.get(sub, {}), gate_called, idx)
            # SAY_GT_DO：承重 claim 声明达标却实测未闭环，say 语义高于 do 实证
            # 弱锚点单独记 ANCHOR_WEAK，避免重复报同一根因。
            if bearing and c.get("met_target") and not c.get("closed_loop") \
                    and lvl_n.get(declared_level, 0) >= 3 and not weak:
                kinds.append("SAY_GT_DO")
            if weak:
                kinds.append("ANCHOR_WEAK")
            units.append({
                "sub": sub, "system": sysx.get("name"), "bearing": bearing,
                "declared_level": declared_level, "do_level": level,
                "met_target": bool(c.get("met_target")), "closed_loop": bool(c.get("closed_loop")),
                "say": say, "do": do, "guards": [g for g, _ in guards],
                "anchor_weak": weak, "kinds": kinds,
            })

    # 执行未登记（do→say 反向）：DECISION 项 blocking 且无 ref、无显式豁免
    dec_only = []
    for it in acl.get("items") or []:
        if it.get("mode") == "DECISION" and not (it.get("decision_ref") or "").strip():
            note = str(it.get("note") or "")
            exempt = "豁免" in note or "X19" in note or "留人" in note
            dec_only.append({"id": it.get("id"), "exempt": exempt})

    return {
        "schema": 1, "role": "derived",
        "why": "R326 知行合一对账元机制：say↔do 双向 × 四类失配 × 锚点合法性元判据",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in SOP],
            "meta_sop": [{"step": s, "name": n, "meaning": m} for s, n, m in META_SOP],
            "directions": ["say→do（声明须执行证据）", "do→say（执行须声明/豁免）"],
            "kinds": ["SAY_ONLY", "DO_ONLY", "SAY_GT_DO", "ANCHOR_WEAK"],
            "boundary": "语义真伪属 META/MANUAL；X19 裁定留人须显式豁免；L5 回流不预支",
        },
        "units": units,
        "decision_gaps": dec_only,
        "gap_counts": {k: sum(1 for u in units if k in u["kinds"]) for k in
                       ("SAY_ONLY", "DO_ONLY", "SAY_GT_DO", "ANCHOR_WEAK")},
        "n_units": len(units),
        "src_hash": _src_hash(root),
    }


def _src_hash(root=None):
    import hashlib
    h = hashlib.sha256()
    for rel in (ABS_REL, IDX_REL, GATE_REL, ABS_TABLE):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        try:
            h.update(p.read_bytes())
        except OSError:
            h.update(b"missing")
    # R320/R329 作用域收窄：ACL 每轮 execute 追加收据、整文件必变，若整文件入 hash
    # 则"execute→收据变→say_do 陈旧"形成派生链循环（与 abstraction_lattice 同族）。
    # 只取 DECISION 项的结构化内容（execute 前后稳定）。
    try:
        acl = _load(ACL_REL, {}) or {}
        dec = [x for x in (acl.get("items") or []) if x.get("mode") == "DECISION"]
        h.update(ACL_REL.encode("utf-8"))
        h.update(json.dumps([{k: x.get(k) for k in ("id", "decision_ref", "basis", "level")}
                             for x in dec], ensure_ascii=False, sort_keys=True).encode("utf-8"))
    except Exception:
        h.update(b"acl-missing")
    return h.hexdigest()[:16]


def base_status(plan):
    """对账基底可判性（fail-closed·R449）：units=0 即基底缺失（源失效），不得当『无失配通过』。"""
    n = plan.get("n_units")
    if n is None:
        n = len(plan.get("units") or [])
    return "ok" if (n or 0) > 0 else "base_missing"


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 6:
        errors.append("对账 SOP 不足六步（S1–S6 缺步）")
    if len(proto.get("meta_sop") or []) < 4:
        errors.append("元 SOP 不足四步（M1–M4 缺步）")
    if set(proto.get("kinds") or []) != {"SAY_ONLY", "DO_ONLY", "SAY_GT_DO", "ANCHOR_WEAK"}:
        errors.append("对账方向量纲不全（四类失配缺类）")
    cnt = plan.get("gap_counts") or {}
    for u in plan.get("units") or []:
        if "SAY_ONLY" in (u.get("kinds") or []):
            errors.append("知行失配 SAY_ONLY（覆盖缺口）：%s 声明已吸收但 do 侧未检出——检测缺口≠缺席证明，真『无执行证据』须穷尽核验 gate 调用点（含 extend/if/return 形）" % u.get("sub"))
        if "SAY_GT_DO" in (u.get("kinds") or []):
            errors.append("知行失配 SAY_GT_DO：%s 声明达标却未闭环（说高于做）" % u.get("sub"))
        if "ANCHOR_WEAK" in (u.get("kinds") or []):
            errors.append("锚点合法性缺口 ANCHOR_WEAK：%s 的 L4 锚点非 gate 真判据名（结构失配；是否造假/改串刷绿属动机·语义域 MANUAL，此处不断言）" % u.get("sub"))
        if "DO_ONLY" in (u.get("kinds") or []):
            warnings.append("知行失配 DO_ONLY：%s 已接判据但文档未声明" % u.get("sub"))
    for g in plan.get("decision_gaps") or []:
        if not g.get("exempt"):
            warnings.append("执行未登记：%s 创作裁定无 decision_ref 且无显式豁免（X19）" % g.get("id"))
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    gdef = {"check_cognitive_bootstrap", "check_fca_audit"}
    gcall = {"check_cognitive_bootstrap", "check_fca_audit"}
    idx = {"check_cognitive_bootstrap", "check_fca_audit"}

    # 正例：真证据
    d = do_guard_status("counterexample_required", gdef, gcall, idx)
    rep(any(w == "gate-called" for _, w in d), "正例 真 gate 判据被认")
    # 负例 1：do 侧无 gate 接入 → SAY_ONLY
    d2 = do_guard_status("counterexample_required", set(), set(), idx)
    rep(not any(w == "gate-called" for _, w in d2), "负例 gate 未接入被抓")
    # 负例 2：弱锚点（selftest 文案冒充 gate 判据名）被抓
    rep(source_anchor_weak("counterexample_required", {"L4": ["无反例被抓"]}, gcall, idx),
        "负例 selftest 文案锚点被抓")
    rep(source_anchor_weak("counterexample_required", {"L4": ["gate:假复用被抓"]}, gcall, idx),
        "负例 断言文案锚点被抓")
    # 负例 2b：真判据名但不守该 claim → 仍判弱（防挂错判据刷绿）
    rep(source_anchor_weak("counterexample_required", {"L4": ["check_prerequisite"]}, gcall, idx),
        "负例 判据不守该claim被抓")
    # 正例：真判据名且真守该 claim → 放行
    rep(not source_anchor_weak("counterexample_required", {"L4": ["check_cognitive_bootstrap"]}, gcall, idx),
        "正例 真判据名锚点放行")
    def base_plan(units):
        return {"protocol": {"sop": [{"step": s} for s, _, _ in SOP],
                             "meta_sop": [{"step": s} for s, _, _ in META_SOP],
                             "kinds": ["SAY_ONLY", "DO_ONLY", "SAY_GT_DO", "ANCHOR_WEAK"]},
                "units": units, "decision_gaps": [], "gap_counts": {}}

    clean = base_plan([{"sub": "x", "kinds": []}])
    # 负例 3：SAY_GT_DO / ANCHOR_WEAK / SAY_ONLY 分别判红
    rep(any("SAY_GT_DO" in e for e in validate(base_plan([{"sub": "x", "kinds": ["SAY_GT_DO"]}]))[0]),
        "负例 说高于做判红")
    rep(any("ANCHOR_WEAK" in e for e in validate(base_plan([{"sub": "x", "kinds": ["ANCHOR_WEAK"]}]))[0]),
        "负例 锚点造假判红")
    rep(any("SAY_ONLY" in e for e in validate(base_plan([{"sub": "x", "kinds": ["SAY_ONLY"]}]))[0]),
        "负例 声明无执行判红")
    # 负例 4：元 SOP 缺步
    p2 = json.loads(json.dumps(clean)); p2["protocol"]["meta_sop"] = p2["protocol"]["meta_sop"][:2]
    rep(any("元 SOP" in e for e in validate(p2)[0]), "负例 元SOP缺步被抓")
    # 负例 5：执行未登记无豁免 WARN
    p3 = json.loads(json.dumps(clean)); p3["decision_gaps"] = [{"id": "X", "exempt": False}]
    rep(any("执行未登记" in w for w in validate(p3)[1]), "负例 无豁免裁定报 WARN")
    # 正例：完整对象不误伤；DO_ONLY 只 WARN 不判红
    rep(not validate(clean)[0], "正例 完整对象 0 error")
    rep(not validate(base_plan([{"sub": "x", "kinds": ["DO_ONLY"]}]))[0], "正例 DO_ONLY只WARN不判红")
    # R449 判别案（SOP 判别案锚定·抓类别错误回归）：
    _so = [e for e in validate(base_plan([{"sub": "x", "kinds": ["SAY_ONLY"]}]))[0] if "SAY_ONLY" in e]
    rep(bool(_so) and ("覆盖缺口" in _so[0] or "检测缺口" in _so[0]), "负例 SAY_ONLY 框为覆盖缺口（不断言缺席）")
    _aw = [e for e in validate(base_plan([{"sub": "x", "kinds": ["ANCHOR_WEAK"]}]))[0] if "ANCHOR_WEAK" in e]
    rep(bool(_aw) and ("结构失配" in _aw[0] or "MANUAL" in _aw[0] or "不断言" in _aw[0]), "负例 ANCHOR_WEAK 框为结构失配·不断言动机")
    rep(base_status({"units": [], "n_units": 0}) == "base_missing", "负例 基底缺失判不可判（fail-closed）")
    rep(base_status({"units": [{"sub": "x"}], "n_units": 1}) == "ok", "正例 有单元判可判")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = _load(OUT_REL, None)
    except Exception:
        cur = None
    if cur is None:
        warnings.append("知行对账清单未生成：须 python scripts/say_do_alignment.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    if base_status(cur) == "base_missing":
        errors.append("知行对账不可判：对账基底缺失（吸收审计空/units=0）——源失效不得当『无失配通过』（fail-closed）")
    if cur.get("src_hash") != _src_hash(root):
        errors.append("知行对账清单陈旧：src_hash 不等于现行 gate/index/吸收表")
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("知行对账自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("知行对账判别力退化：负例未被抓出")
    gc = cur.get("gap_counts") or {}
    rows.append({"item": "SDA", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（SAY_ONLY/SAY_GT_DO/ANCHOR_WEAK/清单陈旧/自证退化）；DO_ONLY与无豁免裁定 WARN",
                 "note": "%d 对账单元；失配 SAY_ONLY=%d SAY_GT_DO=%d ANCHOR_WEAK=%d DO_ONLY=%d"
                         % (cur.get("n_units", 0), gc.get("SAY_ONLY", 0), gc.get("SAY_GT_DO", 0),
                            gc.get("ANCHOR_WEAK", 0), gc.get("DO_ONLY", 0))})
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
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("知行对账：%d 单元；err=%d warn=%d；失配 %s" %
              (d["n_units"], len(e), len(w), d["gap_counts"]))
        for u in d["units"]:
            if u["kinds"]:
                print("  %-32s say=%-5s do=%-5s 实测L%-2s kinds=%s" %
                      (u["sub"], u["say"], u["do"], u["do_level"], u["kinds"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
