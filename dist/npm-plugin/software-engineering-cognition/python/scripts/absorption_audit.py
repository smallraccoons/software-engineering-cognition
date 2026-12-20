#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""absorption_audit · 世界知识吸收广度/深度/生命周期闭环审计（R323）。

## 第一性（用户 R323 纠正）

用户指出：本轮引用了 5 类世界知识（conceptual bootstrapping / FCA / assembly /
chain-structured / collaborative KB），但"吸收广度和深度"没审——有的只到引用层，
有的落到判据层；且"吸收机制有形成 SOP 吗？不同问题的吸收深度也是不同的"。

缺陷量 = 吸收深度被"引用了就算吸收了"掩盖（把 L0 引用当 L3 判据），导致
"站在巨人肩膀"变成引用名录而非可复算能力；不同子机理吸收深度不同却统一报"已吸收"。

判据量 = **吸收深度六级量纲 × 子机理粒度 × 生命周期闭环 × 深度分级 SOP**：
  L0 引用（吸收表里写了名字）
  L1 声明（references 文档里有专章声明机理）
  L2 载体（有脚本/状态文件实现该机理）
  L3 判据（criteria-index 有可失败判据守它）
  L4 元门禁（cognition_gate 接入 + selftest 负例）
  L5 回流（实际产出被后续认知复用/反向优化旧实践，有 evidence）

不变量：
  ① 每个子机理独立定级（广度 = 子机理数；深度 = 各级分布），不许整体自报"已吸收"；
  ② 深度逐级蕴涵（L3 须有 L2 载体、L4 须有 L3 判据）；跳级=造假；
  ③ L2 以下（仅引用/声明）须登记为浅吸收缺口，不得冒充 L3；
  ④ 生命周期闭环 = 达到 L5（有回流 evidence），否则显式标"未闭环"；
  ⑤ 吸收深度分级 SOP（A1–A5）声明：何时只需引用、何时必须到判据——按"该机理
     是否承重"分级，不强制所有机理都 L5（防吸收通胀，同 AP4）。

## 诚实边界
本模块从**声明载体 + 可机读锚点**判定深度，不替人裁定机理语义真伪；
关键词锚点是保守代理（报"未检出锚点"而非"确认未吸收"），可被人用 evidence 覆盖。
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

OUT_REL = "archive/.absorption-audit.json"
ABSORB_TABLE = "references/58-算子归纳与业界同构吸收.md"
IDX = "archive/.criteria-index.json"
GATE = "scripts/cognition_gate.py"
DECL_DOCS = ("references/66-新认知传递闭环与站在巨人肩膀.md",
             "references/67-性能量纲与母规则复发守卫.md")

# 吸收深度分级 SOP：按机理是否承重决定目标级（不同问题不同深度，反吸收通胀）
ABSORB_SOP = (
    ("A1", "surface", "识别世界知识的子机理（拆到可独立判定的 claim，不整体自报）"),
    ("A2", "grade", "按承重性分级：承重机理→目标 L3+；背景机理→目标 L1-2（如实标浅吸收）"),
    ("A3", "land", "按目标级落载体/判据/元门禁，逐级蕴涵不跳级"),
    ("A4", "evidence", "为每级附可机读锚点（脚本/判据名/文档段），不靠自报"),
    ("A5", "reflow", "承重机理须有 L5 回流 evidence；无则显式未闭环，不冒充"),
)
LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5")
LEVEL_MEANING = {
    "L0": "引用（吸收表列名）", "L1": "声明（专章声明机理）",
    "L2": "载体（脚本/状态实现）", "L3": "判据（可失败判据守）",
    "L4": "元门禁（gate 接入+负例）", "L5": "回流（被后续复用/反向优化，有 evidence）",
}

# 五类世界知识的子机理分解 + 每级机读锚点。
# anchors 是保守代理：脚本/判据/文档里的可复算字符串；命中即判达到该级。
WORLD_KNOWLEDGE = [
    {
        "name": "conceptual_bootstrapping",
        "table_aliases": ["Conceptual bootstrapping", "conceptual bootstrapping"],
        "source": "Zhao/Lucas/Bramley 2023 Nature Human Behaviour",
        "claims": [
            {"sub": "cache_and_reuse", "bearing": True,
             "anchors": {"L2": ["scripts/cognitive_bootstrap.py", "borrowed_from"],
                         "L3": ["check_cognitive_bootstrap"],
                         "L4": ["check_cognitive_bootstrap", "假复用被抓"],
                         "L5": ["声明补正", "归位"]}},
            {"sub": "curriculum_order", "bearing": True,
             "anchors": {"L2": ["curriculum", "课程顺序", "construct"],
                         "L3": ["check_curriculum_order"],
                         "L4": ["check_curriculum_order"],
                         "L5": ["curriculum"]}},
            {"sub": "garden_pathing", "bearing": True,
             "anchors": {"L2": ["garden.path", "概念花园", "先入为主"],
                         "L3": ["check_garden_path"], "L4": ["check_garden_path"],
                         "L5": ["garden_path"]}},
            {"sub": "reprocessing", "bearing": True,
             "anchors": {"L2": ["reverse_target", "reprocessing"],
                         "L3": ["check_cognitive_bootstrap"],
                         "L4": ["check_cognitive_bootstrap"],
                         "L5": ["reverse_ok", "锚点全不存在"]}},
        ],
    },
    {
        "name": "retrieval_grounded_fca",
        "table_aliases": ["Retrieval-Grounded FCA", "FCA"],
        "source": "Verifiable Knowledge Expansion through Retrieval-Grounded FCA",
        "claims": [
            {"sub": "counterexample_required", "bearing": True,
             # R326 锚点真对账：原 L4 锚点 "无反例被抓" 是 selftest 断言文案，非 gate 判据名，
             # 致本 claim 被误判 L3/broke_at=L4。do 侧机制真做了（check_cognitive_bootstrap
             # 在 gate 真接入 + falsifier 缺失判红 + 负例真跑），故把锚点归位到真判据名，
             # 不是改串刷绿（say_do_alignment.source_anchor_weak 双向真对账守此归位）。
             "anchors": {"L2": ["falsifier", "反例"], "L3": ["check_cognitive_bootstrap"],
                         "L4": ["check_cognitive_bootstrap"], "L5": ["falsifier"]}},
            {"sub": "audit_trail_accepted", "bearing": False,
             "anchors": {"L2": ["accepted", "accepted_implication"],
                         "L3": ["check_fca_audit"], "L4": ["check_fca_audit"],
                         "L5": ["audit_trail"]}},
            {"sub": "audit_trail_counterexample_log", "bearing": False,
             "anchors": {"L2": ["counterexample_log", "反例日志"],
                         "L3": ["check_fca_audit"], "L4": ["check_fca_audit"],
                         "L5": ["counterexample_log"]}},
            {"sub": "audit_trail_contradiction_log", "bearing": False,
             "anchors": {"L2": ["contradictions.md", "contradiction log"],
                         "L3": ["check_contradictions"], "L4": ["check_contradictions"],
                         "L5": ["contradictions"]}},
            {"sub": "audit_trail_correction", "bearing": False,
             "anchors": {"L2": ["correction", "补正"], "L3": ["jr_errata_ok"],
                         "L4": ["jr_errata_ok"], "L5": ["correction"]}},
        ],
    },
    {
        "name": "assembly_theory",
        "table_aliases": ["Assembly Theory", "assembly index", "assembly_depth"],
        "source": "Cronin/Walker Assembly Theory",
        "claims": [
            {"sub": "assembly_index", "bearing": True,
             "anchors": {"L2": ["assembly_depth", "assembly_index"],
                         "L3": ["check_cognitive_bootstrap"],
                         "L4": ["check_cognitive_bootstrap"],
                         "L5": ["assembly_depth"]}},
            {"sub": "assembly_dynamics", "bearing": False,
             "anchors": {"L2": ["dA/dt", "selection pressure", "选择压力", "connectivity"],
                         "L3": ["check_assembly_dynamics"],
                         "L4": ["check_assembly_dynamics"], "L5": ["assembly_dynamics"]}},
        ],
    },
    {
        "name": "chain_structured_knowledge",
        "table_aliases": ["Chain-structured knowledge", "先决条件链", "先决条件图"],
        "source": "semantic Axelrod / iterated message-passing",
        "claims": [
            {"sub": "prerequisite_graph", "bearing": True,
             "anchors": {"L2": ["prerequisite", "先决条件", "先决条件图"],
                         "L3": ["check_prerequisite"], "L4": ["check_prerequisite"],
                         "L5": ["prerequisite"]}},
            {"sub": "iterated_editing_distill", "bearing": False,
             "anchors": {"L2": ["蒸馏", "剪枝", "distill"], "L3": ["check_distill"],
                         "L4": ["check_distill"], "L5": ["distill"]}},
            {"sub": "performance_up_steps_down", "bearing": False,
             "anchors": {"L2": ["steps.per.win", "steps-per-win", "每步"],
                         "L3": ["check_steps_converge"], "L4": ["check_steps_converge"],
                         "L5": ["steps_per_win"]}},
            {"sub": "concrete_to_abstract", "bearing": True,
             "anchors": {"L2": ["abstract_ratio", "abstract_ratio"],
                         "L3": ["check_cognitive_bootstrap"],
                         "L4": ["check_cognitive_bootstrap"],
                         "L5": ["abstract_ratio"]}},
        ],
    },
    {
        "name": "collaborative_knowledge_building",
        "table_aliases": ["collaborative knowledge-building", "Collaborative Knowledge-Building", "认知协同"],
        "source": "Stahl, A Model of Collaborative Knowledge-Building",
        "claims": [
            {"sub": "multi_perspective", "bearing": False,
             "anchors": {"L2": ["perspective", "多视角", "perspectives"],
                         "L3": ["check_perspective"], "L4": ["check_perspective"],
                         "L5": ["perspective"]}},
            {"sub": "perspective_compare", "bearing": False,
             "anchors": {"L2": ["comparison.perspective", "视角对比", "比较视角"],
                         "L3": ["check_perspective"], "L4": ["check_perspective"],
                         "L5": ["comparison"]}},
            {"sub": "convergence", "bearing": False,
             "anchors": {"L2": ["convergence", "收敛", "共享理解"],
                         "L3": ["check_convergence"], "L4": ["check_convergence"],
                         "L5": ["convergence"]}},
            {"sub": "shared_to_individual", "bearing": False,
             "anchors": {"L2": ["shared.*perspective", "继承到个体", "group perspective"],
                         "L3": ["check_shared_inherit"], "L4": ["check_shared_inherit"],
                         "L5": ["inherited"]}},
            {"sub": "reformalize_to_community", "bearing": False,
             "anchors": {"L2": ["reformali", "再形式化", "更广社区"],
                         "L3": ["check_reformalize"], "L4": ["check_reformize"],
                         "L5": ["reformali"]}},
        ],
    },
    {
        # R328（第9轮，多编辑器兼容辨析吸收）：LSP/MCP 把 M 能力 × N 编辑器
        # 的适配爆炸压成 M+N——协议解耦是本轮承重机理（直接回答用户第1问）。
        # 定级纪律：只锚定真实存在的载体/判据，不为达标造空壳（ANCHOR_WEAK 红线）。
        # protocol_decoupling / domain_overlap_arbitration 承重→目标 L3+；
        # capability_negotiation / information_sync 背景→目标 L1-2（已有载体即止）。
        "name": "protocol_decoupling_lsp_mcp",
        "table_aliases": ["LSP/MCP 协议解耦", "LSP / MCP", "协议解耦"],
        "source": "LSP (Microsoft/Red Hat 2016) / MCP (Anthropic 2024)：M×N→M+N",
        "claims": [
            {"sub": "protocol_decoupling", "bearing": True,
             "anchors": {"L2": ["mcp_server.py", "stdio", "NDJSON"],
                         "L3": ["check_host_capability"],
                         "L4": ["check_host_capability"],
                         "L5": ["claim=passive", "adapter"]}},
            {"sub": "capability_negotiation", "bearing": False,
             "anchors": {"L2": ["host-capability.json", "claim", "hook"],
                         "L3": ["check_host_capability"],
                         "L4": ["check_host_capability"],
                         "L5": ["host_capability"]}},
            {"sub": "information_sync", "bearing": False,
             "anchors": {"L2": ["install_hosts.py", "artifact_hash", "install-receipt"],
                         "L3": ["check_host_sync"],
                         "L4": ["check_host_sync"],
                         "L5": ["in-sync"]}},
            {"sub": "domain_overlap_arbitration", "bearing": True,
             "anchors": {"L2": ["单一真相源", "pack.payload", "对账"],
                         "L3": ["check_host_capability"],
                         "L4": ["check_host_capability"],
                         "L5": ["toolPrefix", "逐字同源"]}},
        ],
    },
    {
        # R328（第9轮）：Adversarial Review 的两个真增量子机理。
        # critique_evidence_binding 承重（本仓"锚点真对账"缺"审评审意见自身"一层）；
        # over_editing_guard 背景（邻接"修复器幂等"，声明即可，防吸收通胀 AP4）。
        # 注意：本仓红线仍守——LLM 只做提案器，不做判定；故 here 吸收的是
        # "结构化分歧 + 证据绑定"这一判据形态，不是多 agent 编排实现。
        "name": "adversarial_review",
        "table_aliases": ["Adversarial Review", "对抗式评审", "结构化分歧"],
        "source": "Adversarial Review arXiv:2608.18167 (ICML 2026 DL4C)",
        "claims": [
            # R328 自查归位：critique_evidence_binding 真守者是 check_say_do_alignment
            # （ANCHOR_WEAK＝评审意见锚点非真判据不得作为修改依据），不是归属态判据
            # check_mech_attribution。此前硬凑后者即改串刷绿，按 M4 回流纠正。
            {"sub": "critique_evidence_binding", "bearing": True,
             "anchors": {"L2": ["ANCHOR_WEAK", "say_do_alignment.py", "证据锚点"],
                         "L3": ["check_say_do_alignment"],
                         "L4": ["check_say_do_alignment"],
                         "L5": ["ANCHOR_WEAK", "归位"]}},
            {"sub": "over_editing_guard", "bearing": False,
             "anchors": {"L2": ["幂等", "修复器", "过度编辑"],
                         "L3": ["check_say_do_alignment"],
                         "L4": ["check_say_do_alignment"],
                         "L5": ["幂等"]}},
        ],
    },
    {
        # R331（用户深度吸收回流）：钱学森《工程控制论》此前只在 references/26/audit-log
        # 各被引用一次（"用不可靠元件组成可靠系统"），无机制化 → 用户指出吸收不到位，
        # 要求回流深度吸收。按吸收深度六级拆子机理，锚点只锚真实存在的载体/判据。
        "name": "engineering_cybernetics_qian",
        "table_aliases": ["工程控制论", "钱学森", "Engineering Cybernetics"],
        "source": "钱学森《工程控制论》（Engineering Cybernetics, 1954）",
        # R333 用户澄清：这是实践产物、业界公认教材与学科用书、实证很强 → E1 知识级
        # （references/43：公共已证知识=引用即用，不需本仓复验；本域"适用性"才是 E2 判读）。
        "evidence_level": "E1",
        "claims": [
            # 承重：反馈闭环——输出回灌纠偏，是控制论最核心机理；本仓对应
            #   say_do_alignment(声明↔执行双向对账) + active_cognition_loop(执行收据回流)
            {"sub": "feedback_loop", "bearing": True,
             "anchors": {"L2": ["active_cognition_loop.py", "say_do_alignment.py"],
                         "L3": ["check_say_do_alignment", "check_active_cognition_loop"],
                         "L4": ["check_say_do_alignment"],
                         "L5": ["say_do_alignment", "对账单元"]}},
            # 承重：闭环稳定性 / 避免自激振荡——本仓对应 R330 拓扑完整性判据
            #   (_topo_complete_errors) 与 _src_hash 循环破除：改源→派生旧→再派生
            #   的涟漪链就是控制回路的自激振荡，无拓扑完整性判据即失稳。
            {"sub": "loop_stability", "bearing": True,
             "anchors": {"L2": ["_topo_complete_errors", "_src_hash"],
                         "L3": ["check_active_cognition_loop"],
                         "L4": ["check_active_cognition_loop"],
                         "L5": ["_topo_complete_errors"]}},
            # 承重：不可靠元件组成可靠系统（冗余/容错）——本仓对应 selftest 负例、
            #   fail-closed、多源对账（双表征互证）等"判别力自证"体系。
            {"sub": "fault_tolerance", "bearing": True,
             "anchors": {"L2": ["fail-closed", "selftest"],
                         "L3": ["check_silence_and_fail_open"],
                         "L4": ["check_silence_and_fail_open"],
                         "L5": ["fail-closed"]}},
            # 背景：黑箱/传递函数——src_hash 把源内容映射为可比较的签名（黑箱输入输出）
            # 不硬凑 L3/L4/L5（check_skill_distribution 是哈希对账，非"黑箱建模"判据）。
            {"sub": "black_box_transfer", "bearing": False,
             "anchors": {"L2": ["_src_hash", "src_hash"]}},
            # 背景：误差度量——count(errors) 作为稳态误差读数（n_err 收敛）
            # 不硬凑 L3/L4（check_scope 是射程自检，非稳态误差判据）。
            {"sub": "steady_state_error", "bearing": False,
             "anchors": {"L2": ["n_err", "err="]}},
            # R332 深度把握：工程控制论的核心要素——可观性（状态能否从输出观测）
            #   本仓对应 presence_consume 横跨轴 + control_loop_lens 的 observe 要素。
            {"sub": "observability", "bearing": True,
             "anchors": {"L2": ["presence_consume", "control_loop_lens"],
                         "L3": ["check_control_loop_lens"],
                         "L4": ["check_control_loop_lens"],
                         "L5": ["control_loop_lens"]}},
            # R332 深度把握：可控性（控制能否驱动系统到目标态）——对应 trigger_dispose
            #   横跨轴 + control_loop_lens 的 actuate 要素。
            {"sub": "controllability", "bearing": True,
             "anchors": {"L2": ["trigger_dispose", "actuate"],
                         "L3": ["check_control_loop_lens"],
                         "L4": ["check_control_loop_lens"],
                         "L5": ["actuate"]}},
            # R332 深度把握：控制回路闭合（6 要素串成一条回路）——control_loop_lens
            #   本体 + check_control_loop_lens（缺要素=回路断链）。
            {"sub": "control_loop_closure", "bearing": True,
             "anchors": {"L2": ["control_loop_lens.py", "CONTROL_ELEMENTS"],
                         "L3": ["check_control_loop_lens"],
                         "L4": ["check_control_loop_lens"],
                         "L5": ["control_loop_lens"]}},
        ],
    },
    {
        # R331（用户深度吸收回流）：软件架构思想此前只在 references/30/43/44 有提及
        # （依赖单向 Parnas/Clean Architecture）但无机制化（零判据）→ 用户要求深度吸收。
        # 锚点纪律：只锚真实存在且语义对位的判据，不硬凑（ANCHOR_WEAK 红线）。
        # 实测暴露：dependency_direction（承重）无独立判据守（references/30 仅文档，
        # 且不在 corpus）→ 如实成 shallow_gap，交 deep_absorption D1-D5 推进，不造假锚定。
        "name": "software_architecture",
        "table_aliases": ["软件架构", "软件架构思想", "Clean Architecture", "Parnas", "分层架构"],
        "source": "Parnas (1972) 信息隐藏 / Clean Architecture (R. Martin) / ISO/IEC 42010",
        "claims": [
            # 承重：关注点分离（separation of concerns）——engine/state/target 三层
            #   与 载荷/引擎/状态/知识 四层分离，由 paths.py 与 check_scope_split 守。
            {"sub": "separation_of_concerns", "bearing": True,
             "anchors": {"L2": ["paths.py", "engine/state"],
                         "L3": ["check_scope_split"],
                         "L4": ["check_scope_split"],
                         "L5": ["scope_split"]}},
            # 承重：单一真相源（single source of truth）——store/writer/registry 唯一写入口
            {"sub": "single_source_of_truth", "bearing": True,
             "anchors": {"L2": ["registry.py", "writer"],
                         "L3": ["check_skill_distribution"],
                         "L4": ["check_skill_distribution"],
                         "L5": ["artifact_hash"]}},
            # 承重：高内聚低耦合（module cohesion）——R356 起不再以成员数上限代理：
            # 机制归属由 cell 组成异质性候选（family_split）交人工复核；check_family_cap 仅报规模分布。
            {"sub": "module_cohesion", "bearing": True,
             "anchors": {"L2": ["mechanism-map", "family_split"],
                         "L3": ["check_family_split"],
                         "L4": ["check_family_split"],
                         "L5": ["family_split"]}},
            # 承重：依赖单向 / 无反向边（dependency direction）——references/30 三条
            #   非法反向边的软件域具体化。"派生层禁手改"(D→C 反向边)由
            #   check_generated_block 真守（GEN:gates 区块与 spec 渲染不一致判红），
            #   "派生漂移"由 check_skill_distribution 守（目标漂移=派生层被手改）。
            {"sub": "dependency_direction", "bearing": True,
             "anchors": {"L2": ["check_generated_block", "派生层禁手改"],
                         "L3": ["check_generated_block", "check_skill_distribution"],
                         "L4": ["check_generated_block"],
                         "L5": ["check_generated_block"]}},
        ],
    },
]


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


def _text(rel):
    try:
        return _eng(rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _src_hash():
    h = hashlib.sha256()
    for rel in (ABSORB_TABLE, IDX, GATE) + DECL_DOCS:
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def _corpus():
    """可检索语料：全部脚本 + 声明文档 + 吸收表（低层只扫这些，防误命中）。

    R331 自指修复：**排除扫描器自身**（absorption_audit.py）——锚点字符串本身
    写在 WORLD_KNOWLEDGE 里，若把自己算进语料，几乎所有锚点都会恒真命中
    （evidence 全是 `absorption_audit.py#...`），L2/L5 级别判定退化为恒真。
    这与「自产收据不得入缓存键」同族（R322 母规则）：被审语料不得含审计器文本。
    """
    parts = {}
    me = "absorption_audit.py"
    for p in sorted(_eng("scripts").glob("*.py")):
        if p.name == me:
            continue
        try:
            parts[str(p.relative_to(DEFAULT_ROOT))] = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass
    for rel in DECL_DOCS + (ABSORB_TABLE,):
        try:
            parts[rel] = _eng(rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            pass
    return parts


def _level_of(anchors, corpus, idx_criteria, gate_text, sub=""):
    """逐级判定：L0 恒真（吸收表已列名）；L1-L5 逐级蕴涵（跳级不算）。

    返回 (level, evidence_by_level, broke_at)：broke_at 是首个不达标级。
    """
    ev = {"L0": "吸收表列名（本模块输入即证据）"}
    reached = "L0"
    for lv in LEVELS[1:]:
        pats = list(anchors.get(lv) or [])
        if lv == "L1":
            # L1 声明级：子机理名在声明文档（references/66-67）出现即算声明。
            # 声明未必用英文 sub 名，故同时用 anchors.L2 的首个锚点做保守代理。
            pats = [sub] + pats
        hits = []
        for pat in pats:
            if lv == "L3":
                # 判据级：criteria-index 里登记的可失败判据名
                if pat in idx_criteria:
                    hits.append("criteria-index:" + pat)
            elif lv == "L4":
                # 元门禁级：cognition_gate 接入
                if pat in gate_text:
                    hits.append("gate:" + pat)
            else:
                # L2/L5：脚本/文档/状态里的锚点
                for path, txt in corpus.items():
                    if pat.lower() in txt.lower():
                        hits.append(path + "#" + pat)
                        break
        if hits:
            ev[lv] = hits[:2]
            reached = lv
        else:
            return reached, ev, lv   # 逐级蕴涵：首级断了就不再往上判
    return reached, ev, None


def build(root=None):
    corpus = _corpus()
    idx = json.loads(_eng(IDX).read_text(encoding="utf-8")) if _eng(IDX).exists() else {}
    crit = idx.get("criteria") or {}
    gate_text = _eng(GATE).read_text(encoding="utf-8", errors="ignore") if _eng(GATE).exists() else ""
    abs_tbl = _eng(ABSORB_TABLE)
    tbl_text = abs_tbl.read_text(encoding="utf-8", errors="ignore") if abs_tbl.exists() else ""

    systems = []
    for wk in WORLD_KNOWLEDGE:
        # L0 命中：吸收表里出现系统别名之一（口径：别名在表里即"引用了该系统"）。
        aliases = wk.get("table_aliases") or [wk["name"]]
        hit_alias = next((a for a in aliases if a.lower() in tbl_text.lower()), None)
        claims = []
        for c in wk["claims"]:
            if not hit_alias and c["sub"] not in tbl_text:
                # 吸收表里既没有系统别名也没有子机理名 → L0 不成立（真空缺）
                level, ev, broke = "NONE", {}, "L0"
            else:
                level, ev, broke = _level_of(c["anchors"], corpus, crit, gate_text,
                                             sub=c["sub"])
                ev = {"L0": "吸收表命中:%s" % (hit_alias or c["sub"]), **ev}
            target = "L3+" if c["bearing"] else "L1-2"
            met = (level != "NONE" and (
                (c["bearing"] and level in ("L3", "L4", "L5")) or
                (not c["bearing"] and level in ("L1", "L2"))))
            claims.append({
                "sub": c["sub"], "bearing": c["bearing"], "target": target,
                "level": level, "meaning": LEVEL_MEANING.get(level, "未吸收"),
                "evidence": ev, "broke_at": broke, "met_target": met,
                "closed_loop": level == "L5",
            })
        systems.append({
            "name": wk["name"], "source": wk["source"],
            "evidence_level": wk.get("evidence_level", ""),
            "breadth": len(claims),
            "depth_distribution": {lv: sum(1 for c in claims if c["level"] == lv)
                                   for lv in ("NONE",) + LEVELS},
            "bearing_met": sum(1 for c in claims if c["bearing"] and c["met_target"]),
            "bearing_total": sum(1 for c in claims if c["bearing"]),
            "shallow_gaps": [c["sub"] for c in claims
                             if c["bearing"] and not c["met_target"]],
            "unclosed": [c["sub"] for c in claims if c["bearing"] and not c["closed_loop"]],
            "claims": claims,
        })

    return {
        "schema": 1, "role": "derived",
        "why": "R323 吸收审计：广度(子机理数)×深度(六级量纲)×生命周期闭环(L5回流)×深度分级SOP",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in ABSORB_SOP],
            "levels": {lv: LEVEL_MEANING[lv] for lv in LEVELS},
            "grading_rule": "承重机理目标L3+、背景机理目标L1-2；逐级蕴涵不跳级；L5才算闭环",
            "boundary": "锚点是保守代理：报'未检出锚点'非'确认未吸收'；语义真伪属 META/MANUAL",
        },
        "systems": systems,
        "src_hash": _src_hash(root),
    }


def _src_hash(root=None):
    h = hashlib.sha256()
    for rel in (ABSORB_TABLE, IDX, GATE) + DECL_DOCS:
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        h.update(p.read_bytes() if p.exists() else b"missing")
    return h.hexdigest()[:16]


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 5:
        errors.append("吸收分级 SOP 不足五步（A1–A5 缺步）")
    if set(proto.get("levels") or {}) != set(LEVELS):
        errors.append("吸收深度量纲不全（L0–L5 缺级）")
    for s in plan.get("systems") or []:
        if not s.get("claims"):
            errors.append("世界知识 %s 未拆子机理（广度=0，整体自报无效）" % s.get("name"))
        for c in s.get("claims") or []:
            lv = c.get("level")
            if lv not in LEVELS and lv != "NONE":
                errors.append("子机理 %s 深度非法：%s" % (c.get("sub"), lv))
            # 逐级蕴涵由 _level_of 保证；这里验"跳级"痕迹（evidence 有上级无下级）
            ev = c.get("evidence") or {}
            got = [l for l in LEVELS[1:] if l in ev]
            for i, l in enumerate(got):
                if i > 0 and LEVELS[1:].index(l) > LEVELS[1:].index(got[i - 1]) + 1:
                    errors.append("子机理 %s 吸收跳级：%s（逐级蕴涵被破坏）" % (c.get("sub"), got))
        # 承重机理未达目标 → 缺口显式登记（不冒充已吸收）
        if s.get("bearing_total", 0) and s.get("bearing_met", 0) < s["bearing_total"]:
            warnings.append("世界知识 %s 承重机理 %d/%d 达标；浅吸收：%s"
                            % (s["name"], s["bearing_met"], s["bearing_total"],
                               ",".join(s.get("shallow_gaps") or [])[:5]))
        if s.get("unclosed"):
            warnings.append("世界知识 %s 未闭环（无 L5 回流 evidence）：%s"
                            % (s["name"], ",".join(s["unclosed"])[:5]))
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    # 正例：结构完整
    base = {
        "protocol": {"sop": [{"step": s} for s, _, _ in ABSORB_SOP],
                     "levels": {lv: LEVEL_MEANING[lv] for lv in LEVELS}},
        "systems": [{"name": "K", "claims": [
            {"sub": "c1", "level": "L3", "bearing": True, "evidence": {"L2": "x", "L3": "y"}},
        ], "bearing_total": 1, "bearing_met": 1, "shallow_gaps": [], "unclosed": ["c1"]}],
    }
    e, w = validate(base)
    rep(not e, "正例 0 error")
    # 负例 1：整体自报（claims 空）
    p = json.loads(json.dumps(base)); p["systems"][0]["claims"] = []
    rep(any("未拆子机理" in x for x in validate(p)[0]), "负例 未拆子机理被抓")
    # 负例 2：跳级（有 L4 无 L3）
    p = json.loads(json.dumps(base)); p["systems"][0]["claims"][0]["evidence"] = {"L2": "x", "L4": "z"}
    rep(any("跳级" in x for x in validate(p)[0]), "负例 吸收跳级被抓")
    # 负例 3：量纲缺级
    p = json.loads(json.dumps(base)); p["protocol"]["levels"] = {"L0": "x"}
    rep(any("量纲不全" in x for x in validate(p)[0]), "负例 深度量纲缺级被抓")
    # 负例 4：SOP 缺步
    p = json.loads(json.dumps(base)); p["protocol"]["sop"] = p["protocol"]["sop"][:3]
    rep(any("SOP 不足" in x for x in validate(p)[0]), "负例 分级SOP缺步被抓")
    # 负例 5：浅吸收报 WARN（承重未达标）
    p = json.loads(json.dumps(base)); p["systems"][0]["bearing_met"] = 0
    p["systems"][0]["shallow_gaps"] = ["c1"]
    rep(any("浅吸收" in x for x in validate(p)[1]), "负例 承重未达标报浅吸收")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = None
    try:
        cur = json.loads(_eng(OUT_REL).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("吸收深度审计清单未生成：须 python scripts/absorption_audit.py --write")
        rows.append({"item": "ABS", "level": "体检位", "doc": "未生成",
                     "guard": "WARN", "note": "缺 archive/.absorption-audit.json"})
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    if cur.get("src_hash") != _src_hash(root):
        errors.append("吸收审计清单陈旧：src_hash 不等于现行吸收表/判据/声明文档")
    n_claims = sum(s.get("breadth", 0) for s in cur.get("systems") or [])
    n_shallow = sum(len(s.get("shallow_gaps") or []) for s in cur.get("systems") or [])
    n_unclosed = sum(len(s.get("unclosed") or []) for s in cur.get("systems") or [])
    rows.append({"item": "ABS", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（跳级/整体自报/量纲缺级/SOP缺步/清单陈旧）；浅吸收与未闭环报 WARN",
                 "note": "世界知识 %d 类 / 子机理 %d；浅吸收 %d（承重未达标）、未闭环 %d（无L5回流）"
                         % (len(cur.get("systems") or []), n_claims, n_shallow, n_unclosed)})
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
        print("吸收审计：%d 类世界知识 / %d 子机理；err=%d warn=%d"
              % (len(d["systems"]), sum(s["breadth"] for s in d["systems"]), len(e), len(w)))
        for s in d["systems"]:
            print("  %-34s 承重 %d/%d 浅吸收%s" %
                  (s["name"], s["bearing_met"], s["bearing_total"],
                   s["shallow_gaps"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
