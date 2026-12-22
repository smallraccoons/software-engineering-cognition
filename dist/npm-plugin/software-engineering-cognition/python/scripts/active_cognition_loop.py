#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""active_cognition_loop · 主动认知闭环与执行回流母机制（R318）。

## 第一性：为什么不是再写一份"要执行"的提醒

R316 的 multiround_ablation 能产分层计划，R317 的 cognitive_preflight 能审声明合规，
但二者共同缺口是：**机制产计划/声明，不产生执行收据，也不把执行结果回流成状态互知**。
用户 R318 指出：只有执行层 + 执行层回流才算闭环；机制的价值是让处在不同活动状态的
认知体知道其他状态的发展，从而按第一性推进非实例修复。

本模块补的不是"再判一次过程合规"，而是三件可执行的事：

  A EXEC：把可机械执行的缺口映射到**白名单动作**（不接受 JSON 里的任意命令），
          真跑并写收据（命令、退出码、输出文件前后哈希、源哈希）。
  B REFLOW：执行后重新派生 `.active-cognition-loop.json`，把收据 id 与输出哈希
          回流到条目上，形成"谁执行了、执行到哪个状态"的互知视图。
  C MINE：把矛盾(X)、饥饿(hungry)、多轮计划(ablation)、状态陈旧(stale)作为
          主动挖掘触发器，按 MECHANISM / META_MECHANISM / MOTHER_RULE 三层与
          key/leaf 节点角色产出候选；key 必须有 support>=3 与 basis，否则判红。

## 与裁定权的边界（不造假达标）

  · 本模块只执行白名单机械动作；"删空族/消断链判据/换阈值"等创作裁定仍留人，
    以 DECISION 条目 + 登记号(X/D)闭环，机器不代裁。
  · 本模块不自动重装 DSH/npm、不重启宿主进程；跨宿主的真实同步仍走正规派生链。
    它提供的是状态互知收据，不冒充宿主运行时已更新。

用法：
  python active_cognition_loop.py --write
  python active_cognition_loop.py --execute metabolism_refresh
  python active_cognition_loop.py --execute-all
  python active_cognition_loop.py --check
  python active_cognition_loop.py --selftest
输出：archive/.active-cognition-loop.json、archive/.execution-receipts.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover
    _P = None

OUT_REL = "archive/.active-cognition-loop.json"
RECEIPT_REL = "archive/.execution-receipts.json"
CONTRA_REL = "archive/governance/contradictions.md"
LEDGER_REL = "archive/governance/growth-ledger.md"

MIN_SUPPORT = 3
MAX_ACTIVE = 12  # R319：新增 dimension_reset 动作后 11 条，容量随职责增长显式上调
ACTION_TIMEOUT = 900  # specimens --run 实测可超 300s；超时也写收据，不吞半途状态

# 白名单：动作名 → (脚本相对路径, 参数, 输出文件, 触发理由)
ACTION_SPECS = {
    "metabolism_refresh": {
        "script": "scripts/cognition_metabolism.py",
        "args": ["--write"],
        "outputs": ["archive/.cognition-metabolism.json"],
        "support": 3,
        "trigger": "MET 体检位不可执行 + 饥饿/矛盾驱动无出口",
        # R330 拓扑完整性：_src_hash 含 archive/.meta-distill.json（MD）→ after meta_distill。
        "after": ["meta_distill_refresh"],
    },
    "specimens_refresh": {
        "script": "scripts/specimens.py",
        "args": ["--run", "--if-stale"],
        "outputs": ["archive/.specimens-state.json"],
        "support": 2,
        "trigger": "回归集状态失效（判据源已变而样本未复跑）；R352 按需触发：判据实现未变则沿用（不每轮重跑）",
    },
    "meta_survey_refresh": {
        "script": "scripts/meta_survey.py",
        "args": ["--write"],
        "outputs": ["archive/.meta-survey.json"],
        "support": 2,
        "trigger": "元机制普查地图过期 + 主动挖掘缺盲区读数",
    },
    "dimension_reset": {
        "script": "scripts/dimension_reflow.py",
        "args": ["--write"],
        "outputs": ["archive/.dimension-reflow.json"],
        "support": 3,
        "trigger": "量纲缺口：按 D1–D6 处置 SOP 从权威源重建 ORDER/DEPEND/RECONCILE 边",
        # R330 拓扑完整性：_src_hash 含 cognition-graph / mechanism-map → after 两者。
        "after": ["cognition_graph_refresh", "mechanism_map_refresh"],
    },
    "lattice_refresh": {
        "script": "scripts/abstraction_lattice.py",
        "args": ["--write"],
        "outputs": ["archive/.abstraction-lattice.json"],
        "support": 3,
        "trigger": "抽象饥饿/关系量纲缺口/伪 LOOP：重建 SOP-LOOP 抽象格",
        # R320 顺序依赖：AL 的 src_hash 含 .dimension-reflow.json，故 dimension_reset
        # 必须先于 lattice_refresh，否则 execute-all 写完 AL 又改其输入→收据即刻陈旧。
        # R329：AL 的 src_hash 还含 GRAPH_REL(.cognition-graph.json)，故 cognition_graph
        # 必须在 lattice 之前写完；否则 lattice 写完 cog_graph 又改→陈旧（环）。
        # R329续：AL 的 src_hash 也含 MRA_REL(.multiround-ablation.json)，
        # 故 multiround_ablation 必须先于 lattice，否则写完又被改→陈旧。
        # R330 拓扑完整性：AL 还含 ACL(DECISION 项)、mechanism-map → after 两者。
        "after": ["dimension_reset", "cognition_graph_refresh",
                  "multiround_ablation_refresh", "acl_refresh", "mechanism_map_refresh"],
    },
    # R329 白名单射程修复（非实例补丁）：此前 11 处 src_hash 陈旧中，
    # cognition_graph/meta_domain/self_health/remaining_work/ACL 自身/crosscut
    # 都不在白名单内，--execute-all 跑完它们仍陈旧——正是"逐一手改无底洞"的根因。
    # 修复=扩白名单覆盖全部派生清单，并按 src_hash 输入依赖声明拓扑序。
    "cognition_graph_refresh": {
        "script": "scripts/cognition_graph.py",
        "args": ["--write"],
        "outputs": ["archive/.cognition-graph.json"],
        "support": 2,
        "trigger": "点→线→面关系网陈旧：src_hash 不等于现行语料",
        # R329 修正：cognition_graph 只消费 QM/QUEUE/IDX/family-cell-map，
        # 不消费 abstraction-lattice；原 after 含 lattice_refresh 是错声明且与
        # abstraction_lattice._src_hash 含 GRAPH_REL 构成环。正确方向：
        # cognition_graph 先写，abstraction_lattice 后写（由 lattice 的 after 声明）。
        # R330 拓扑完整性：推导 deps=[]（不消费任何动作产物）→ after 清空，
        # 否则 dimension_reset(依赖cog_graph) 与它成环。
        "after": [],
    },
    "meta_domain_refresh": {
        "script": "scripts/meta_domain.py",
        "args": ["--write"],
        "outputs": ["archive/.meta-domain.json"],
        "support": 2,
        "trigger": "多域元认知清单陈旧：src_hash 不等于现行语料",
        "after": ["dimension_reset", "lattice_refresh"],
    },
    "crosscut_refresh": {
        "script": "scripts/crosscut_miner.py",
        "args": ["--write"],
        "outputs": ["archive/.crosscut-mining.json"],
        "support": 2,
        "trigger": "横跨线/面挖掘清单陈旧：判据源已变须重挖",
        # R330 拓扑完整性：crosscut._src_hash 含 mechanism-map（+ criteria-index 源）。
        "after": ["meta_survey_refresh", "mechanism_map_refresh"],
    },
    "acl_refresh": {
        "script": "scripts/active_cognition_loop.py",
        "args": ["--write"],
        "outputs": ["archive/.active-cognition-loop.json"],
        "support": 2,
        "trigger": "主动闭环源哈希陈旧：须 --write 重派生（消费 crosscut 线/面候选）",
        # R330 拓扑完整性判据（check_action_topo_complete）从 _src_hash 输入推出：
        # acl 的 _source_hash 含 .multiround-ablation.json + .meta-survey.json，
        # 故须 after 这两个动作，否则拓扑跑完 ACL 又陈旧的漏声明会复现。
        "after": ["crosscut_refresh", "metabolism_refresh",
                  "meta_survey_refresh", "multiround_ablation_refresh"],
    },
    "self_health_refresh": {
        "script": "scripts/self_health.py",
        "args": ["--write"],
        "outputs": ["archive/.self-health.json"],
        "support": 2,
        "trigger": "自身健康视图陈旧：src_hash 不等于现行读数（消费 specimens/metabolism）",
        # R329续：self_health._src_hash 含 .family-split.json，故 family_split 必须先于它。
        # R332：self_health._src_hash 还含 cognition-ablation/criterion-candidates → after 两者。
        "after": ["specimens_refresh", "metabolism_refresh", "family_split_refresh",
                  "cognition_ablation_refresh", "criterion_synth_refresh"],
    },
    "remaining_work_refresh": {
        "script": "scripts/remaining_work.py",
        "args": ["--write"],
        "outputs": ["archive/.remaining-work.json"],
        "support": 2,
        "trigger": "剩余工作台账陈旧：源变了须重算（消费 joint-reviews/task-queue/self-health）",
        "after": ["acl_refresh", "self_health_refresh", "practice_refresh"],  # R384自检、R386实践视图→_src_hash先刷新
    },
    "neg_forms_refresh": {
        "script": "scripts/negderived.py",
        "args": ["--scan"],
        "outputs": ["archive/.neg-forms.json"],
        "support": 2,
        "trigger": "红形态清单陈旧：判据/源码变了须重扫（否则清单成第二真相）",
        # negderived 读判据本体（不在白名单，属源），无动作依赖；置前避免被 after 牵动。
    },
    "mechanism_map_refresh": {
        "script": "scripts/xdomain.py",
        "args": ["--write"],
        "outputs": ["archive/.mechanism-map.json"],
        "support": 2,
        "trigger": "机制等价表派生值陈旧：cell 落盘≠members 重算 derived（stale/uncovered，须刷新派生值非手补格）",
        # xdomain --write 读 members（判据本体，属源），无动作依赖。
        "after": ["neg_forms_refresh"],
    },
    "say_do_refresh": {
        "script": "scripts/say_do_alignment.py",
        "args": ["--write"],
        "outputs": ["archive/.say-do-alignment.json"],
        "support": 2,
        "trigger": "知行对账清单陈旧：gate/index/吸收表变了须重写",
        # R330 拓扑完整性：_src_hash 含 absorption-audit（+ACL 的 DECISION 项）。
        "after": ["neg_forms_refresh", "absorption_audit_refresh", "acl_refresh"],
    },
    "growth_verification_refresh": {
        "script": "scripts/growth_verification.py",
        "args": ["--write"],
        "outputs": ["archive/.growth-verification.json"],
        "support": 2,
        "trigger": "生长验证视图陈旧：承重清单（absorption-audit）或生长验证注册表变了须重写",
        # R413 拓扑完整性：_src_hash 含 absorption-audit ＋ growth-verification 注册表。
        "after": ["absorption_audit_refresh"],
    },
    "deep_absorption_refresh": {
        "script": "scripts/deep_absorption.py",
        "args": ["--write"],
        "outputs": ["archive/.deep-absorption.json"],
        "support": 2,
        "trigger": "深度吸收推进册陈旧：src_hash 不等于现行输入源（消费 absorption/neg-forms）",
        # R330 拓扑完整性：_src_hash 含 absorption-audit（ABSORB_REL）。
        "after": ["neg_forms_refresh", "absorption_audit_refresh"],
    },
    "multiround_ablation_refresh": {
        "script": "scripts/multiround_ablation.py",
        "args": ["--write"],
        "outputs": ["archive/.multiround-ablation.json"],
        "support": 2,
        "trigger": "多轮消融计划陈旧：src_hash 因 cognition-ablation/criteria-index/mechanism-map 变而陈旧",
        # R332：multiround_ablation._src_hash 含 .cognition-ablation.json → after cognition_ablation_refresh。
        "after": ["mechanism_map_refresh", "cognition_ablation_refresh"],
    },
    "cognitive_bootstrap_refresh": {
        "script": "scripts/cognitive_bootstrap.py",
        "args": ["--write"],
        "outputs": ["archive/.cognitive-bootstrap.json"],
        "support": 2,
        "trigger": "新认知传递清单陈旧：src_hash 因 ledger/index/mechanism-map/contra 变而陈旧",
        "after": ["mechanism_map_refresh"],
    },
    "family_split_refresh": {
        "script": "scripts/family_split.py",
        "args": ["--write"],
        "outputs": ["archive/.family-split.json"],
        "support": 2,
        "trigger": "家族分流清单陈旧：src_hash 因 index/mechanism-map 变而陈旧",
        "after": ["mechanism_map_refresh"],
    },
    "absorption_audit_refresh": {
        "script": "scripts/absorption_audit.py",
        "args": ["--write"],
        "outputs": ["archive/.absorption-audit.json"],
        "support": 2,
        "trigger": "吸收深度审计清单陈旧：src_hash 因吸收表/索引/gate/声明文档变而陈旧",
        # 输入全是源（references/58、criteria-index、cognition_gate、references/66 等），
        # 无动作产物依赖 → 无 after。
    },
    "decision_closure_refresh": {
        "script": "scripts/decision_closure.py",
        "args": ["--write"],
        "outputs": ["archive/.decision-closure.json"],
        "support": 2,
        "trigger": "决策收束册陈旧：src_hash 因吸收审计/回归集/量纲文档变而陈旧",
        # _src_hash 含 archive/.absorption-audit.json → 必须 after absorption_audit_refresh。
        "after": ["absorption_audit_refresh"],
    },
    "meta_distill_refresh": {
        "script": "scripts/meta_distill.py",
        "args": ["--write"],
        "outputs": ["archive/.meta-distill.json"],
        "support": 2,
        "trigger": "元认知提炼清单陈旧：src_hash 因账本/元认知文档变而陈旧",
        # 输入为 growth-ledger 与元认知文档（均源，无动作写）→ 无 after。
    },
    "joint_audit_refresh": {
        "script": "scripts/joint_audit.py",
        "args": ["--write"],
        "outputs": ["archive/.joint-audit.json"],
        "support": 2,
        "trigger": "联合审计清单陈旧：src_hash = references/58 吸收表 hash（吸收表变即陈旧）",
        # _src_hash 只读 references/58（源，非动作产物）→ 无 after。
    },
    "control_loop_lens_refresh": {
        "script": "scripts/control_loop_lens.py",
        "args": ["--write"],
        "outputs": ["archive/.control-loop-lens.json"],
        "support": 2,
        "trigger": "控制论透镜陈旧：src_hash 因 crosscut 线/面或 criteria-index 变而陈旧",
        # _src_hash 读 crosscut-mining + criteria-index → 须在 crosscut_refresh 之后。
        "after": ["crosscut_refresh"],
    },
    # R332 射程修复：改 criteria-index 后这些 src_hash 陈旧清单无白名单入口 →
    # 补入（均只读 criteria-index 源，无动作产物依赖 → 无 after）。
    "operator_mine_refresh": {
        "script": "scripts/operator_mine.py",
        "args": ["--write"],
        "outputs": ["archive/.operator-candidates.json"],
        "support": 2,
        "trigger": "算子候选清单陈旧：src_hash 因 criteria-index 变而陈旧",
    },
    "criterion_synth_refresh": {
        "script": "scripts/criterion_synth.py",
        "args": ["--write"],
        "outputs": ["archive/.criterion-candidates.json"],
        "support": 2,
        "trigger": "判据合成清单陈旧：src_hash 因 criteria-index 变而陈旧",
    },
    "cognition_ablation_refresh": {
        "script": "scripts/cognition_ablation.py",
        "args": ["--write"],
        "outputs": ["archive/.cognition-ablation.json"],
        "support": 2,
        "trigger": "认知消融清单陈旧：src_hash 因 criteria-index 变而陈旧",
    },
    "recurrence_sop_refresh": {
        "script": "scripts/recurrence_sop.py",
        "args": ["--write"],
        "outputs": ["archive/.recurrence-sop.json"],
        "support": 2,
        "trigger": "复发分析声明陈旧：src_hash 因 criteria-index 变而陈旧",
    },
    "ast_op_sem_refresh": {
        "script": "scripts/ast_op_sem.py",
        "args": ["--write"],
        "outputs": ["archive/.ast-op-sem.json"],
        "support": 2,
        "trigger": "AST 算子语义清单陈旧：src_hash 因 criteria-index 变而陈旧",
    },
    "perf_dimension_refresh": {
        "script": "scripts/perf_dimension.py",
        "args": ["--write"],
        "outputs": ["archive/.perf-dimension.json"],
        "support": 2,
        "trigger": "性能量纲清单陈旧：src_hash 因 astindex/ast_op_sem/port_audit/verdict 源码变而陈旧",
        # 输入为脚本源码（源，非动作产物）→ 无 after。
    },
    "topology_refresh": {
        "script": "scripts/cognition_topology.py",
        "args": ["--build"],
        "outputs": ["archive/.cognition-topology.json"],
        "support": 2,
        "trigger": "认知拓扑网陈旧：source_hash 因 criteria-index/method-index/landing-map/rulings/growth-ledger/contradictions/... 变而陈旧（此前无人管，陈旧无人发现：12≠28 矛盾）",
        # INPUTS 是 8 个源文件（含 contradictions.md），无动作产物依赖 → 无 after。
    },
    # R342 来时路复盘：派生自 growth-ledger/criteria/topology/essence/rulings；消费 .cognition-topology.json
    # → after 声明 topology_refresh（_src_hash 含 TOPO_REL，_topo_complete_errors 会对账）。
    "journey_refresh": {
        "script": "scripts/journey_review.py",
        "args": ["--write"],
        "outputs": ["archive/.journey-review.json"],
        "support": 2,
        "trigger": "来时路复盘陈旧：src_hash 因 growth-ledger/criteria-index/cognition-topology/essence/rulings 变而陈旧（来时路=实事求是的基础，段序/深度/阶段/展望须随账本重派生）",
        "after": ["topology_refresh"],
    },
    "theory_lens_refresh": {
        "script": "scripts/theory_lens.py",
        "args": ["--write"],
        "outputs": ["archive/.theory-lens.json"],
        "support": 2,
        "trigger": "理论框架透镜陈旧：src_hash 因 criteria-index / gate 变而陈旧（R348 多理论框架要素承载）",
    },
    "history_timeline_refresh": {
        "script": "scripts/history_timeline.py",
        "args": ["--write"],
        "outputs": ["archive/.history-timeline.json"],
        "support": 2,
        "trigger": "全史时间线陈旧：事件源（audit-log/growth-ledger）变而陈旧（R349 L2 时间线）",
    },
}

# R361：常规动作表拆分——核心只保主链，外围控制器（预算治理/飞轮刷新）由扩展模块
# 登记后并入同一白名单；不是删注释凑行数，而是让 active loop 文件不再承载外围控制器细节。
from cognition_loop_ext import EXTRA_ACTIONS  # noqa: E402
ACTION_SPECS.update(EXTRA_ACTIONS)


def _eng(rel):
    if _P is not None:
        return Path(str(_P.eng(rel)))
    return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel):
    p = _eng(rel)
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _source_hash():
    h = hashlib.sha256()
    for rel in (
        "archive/.multiround-ablation.json",
        "archive/.cognition-metabolism.json",
        "archive/.cognitive-preflight.json",
        "archive/.meta-survey.json",
        CONTRA_REL,
    ):
        try:
            h.update(rel.encode("utf-8"))
            h.update(_eng(rel).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def _registered_ids(root=None):
    ids = set()
    for rel in (CONTRA_REL, LEDGER_REL):
        try:
            txt = _eng(rel).read_text(encoding="utf-8")
        except OSError:
            continue
        ids.update(re.findall(r"(?m)^#{2,3}\s*(X\d+(?:-[A-Z0-9]+)?)", txt))
        ids.update(re.findall(r"\*\*D-(\d+)（R\d+）", txt))
    return ids


def _receipts():
    d = _load(RECEIPT_REL, {})
    if not isinstance(d, dict):
        return {"schema": 1, "receipts": []}
    d.setdefault("receipts", [])
    return d


def _executed(item, receipts):
    action = item.get("action")
    if not action:
        return False
    matches = [r for r in receipts.get("receipts", [])
               if r.get("action") == action and r.get("rc") == 0]
    if not matches:
        return False
    r = matches[-1]
    for rel in item.get("outputs") or []:
        if r.get("after", {}).get(rel) != _sha(rel):
            return False
    item["receipt_id"] = r.get("id")
    item["executed_at"] = r.get("at")
    return True


def mine(root=None):
    receipts = _receipts()
    items = []

    # A. 多轮消融计划：创作裁定留人，不冒充已执行；但进入互知视图。
    abl = _load("archive/.multiround-ablation.json", {})
    for rd in abl.get("rounds") or []:
        for obj in rd.get("objects") or []:
            item = {
                "id": "ABL-R%s-%s" % (rd.get("round"), obj.get("name")),
                "source": "multiround_ablation",
                "trigger": "ablation_plan",
                "object": obj.get("name"),
                "mode": "DECISION",
                "decision_required": True,
                "blocking": False,  # 创作裁定不阻断机械执行闭环；但不能静默消失
                "decision_ref": "",
                "level": "MECHANISM",
                "role": "leaf",
                "basis": "",
                "support": 1,
                "action": None,
                "outputs": [],
                "note": obj.get("revisit_if") or "",
            }
            items.append(item)

    # B. 三类机械动作：真跑 + 收据 + 回流；这是执行层本体。
    for action, spec in ACTION_SPECS.items():
        # R319：support 随动作规格走，禁止另设硬编码字典——新增动作不再 KeyError。
        support = int(spec.get("support", 1))
        items.append({
            "id": "EXEC-" + action,
            "source": "gate_gap",
            "trigger": spec["trigger"],
            "object": action,
            "mode": "EXECUTE",
            "decision_required": False,
            "blocking": True,
            "decision_ref": "",
            "level": "META_MECHANISM" if support >= MIN_SUPPORT else "MECHANISM",
            "role": "key" if support >= MIN_SUPPORT else "leaf",
            "basis": "M-26 机制生效三层（执行/消费/治理）+ 本轮 gate 实测缺口" if support >= MIN_SUPPORT else "",
            "support": support,
            "action": action,
            "outputs": list(spec["outputs"]),
            "note": "白名单机械动作；不裁定业务取舍",
        })

    # C. 矛盾驱动：X19/X20 是本轮新增的显式矛盾，作为关键节点进入图。
    for xid, title, support, basis in (
        ("X19", "执行层/回流 vs 裁定权留人", 3,
         "用户R318指令 + multiround_ablation计划无收据 + M-26三层验证"),
        ("X20", "主动挖掘 vs 原则通胀/容量约束", 3,
         "用户R318指令 + meta-survey盲区/过期 + 游戏AP4防通胀"),
    ):
        items.append({
            "id": "CONTRA-" + xid,
            "source": "contradiction",
            "trigger": "contradiction_driven",
            "object": xid,
            "mode": "DECISION",
            "decision_required": True,
            "blocking": True,
            "decision_ref": xid,
            "level": "META_MECHANISM",
            "role": "key",
            "basis": basis,
            "support": support,
            "action": None,
            "outputs": [],
            "note": title,
        })

    # R326 横跨母题挖掘：gap 簇 = 点成线的跃迁节点候选，进 MINE 视图（不自动造族）。
    cross = _load("archive/.crosscut-mining.json", {})
    for i, leap in enumerate(cross.get("leap_candidates") or []):
        sig = "×".join("-".join(s) for s in (leap.get("signature") or []))
        # 寻址律 AD-1：身份须稳定内容寻址，不用序号（序号随候选增减漂移）。
        import hashlib as _hl
        stable = _hl.sha256(sig.encode("utf-8")).hexdigest()[:8]
        items.append({
            "id": "CROSSCUT-" + stable,
            "source": "crosscut_miner",
            "trigger": "crosscut_leap",
            "object": sig or ("sha256:" + stable),
            "mode": "DECISION",
            "decision_required": True,
            "blocking": False,  # 跃迁节点是创作裁定候选，不阻断机械闭环
            "decision_ref": "",
            "level": "META_MECHANISM",
            "role": "leaf",  # 单簇候选，报数不判红；须人判断是否升横跨元机制
            "basis": "support=%d 跨族=%s；缺横跨元机制覆盖"
                     % (leap.get("support", 0), ",".join(leap.get("families") or [])),
            "support": min(leap.get("support", 1), 3),
            "action": None,
            "outputs": [],
            "note": "跃迁节点候选：零散同构判据缺横跨抽象，点成线；造族/改判据留人",
        })

    # 饥饿/盲区作为 leaf 候选：有饥饿才提请消费/退役，不凭空造机制。
    met = _load("archive/.cognition-metabolism.json", {})
    for h in (met.get("hungry") or [])[:3]:
        items.append({
            "id": "HUNGRY-" + str(h),
            "source": "cognition_metabolism",
            "trigger": "hunger_driven",
            "object": h,
            "mode": "DECISION",
            "decision_required": True,
            "blocking": False,
            "decision_ref": "",
            "level": "MECHANISM",
            "role": "leaf",
            "basis": "",
            "support": 1,
            "action": None,
            "outputs": [],
            "note": "饥饿候选：须消费/退役/waive 三态之一",
        })

    # 稳定排序 + 容量上限（先执行层，再关键决策，再普通决策）。
    order = {"EXECUTE": 0, "DECISION": 1}
    items.sort(key=lambda x: (order.get(x.get("mode"), 9),
                              0 if x.get("role") == "key" else 1,
                              x.get("id", "")))
    items = items[:MAX_ACTIVE]
    for it in items:
        if it.get("mode") == "EXECUTE":
            it["executed"] = _executed(it, receipts)
        else:
            it["executed"] = None

    plan = {
        "schema": 1,
        "role": "derived",
        "why": "主动认知闭环：执行收据×执行回流×矛盾/饥饿/跨态驱动的分层元机制挖掘",
        "protocol": {
            "mechanical": "白名单动作 → rc=0 + 输出哈希前后对账 → 收据回流",
            "decision": "创作裁定留人：DECISION 条目须有 X/D 登记号；不冒充机器已裁",
            "mining_levels": ["MECHANISM", "META_MECHANISM", "MOTHER_RULE"],
            "node_roles": {"key": "support>=3 且 basis 非空", "leaf": "单源候选，报数不判红"},
            "triggers": ["contradiction", "hunger", "gate_gap", "ablation_plan",
                         "abstraction_starvation", "relation_dimension_gap", "pseudo_loop",
                         "crosscut_leap"],
            "boundary": "不自动重装/重启宿主；跨宿主同步走正规派生链",
            # R318 用户补充：修复前先查既有 loop/SOP，避免重造轮子。
            # 每一项都写明"复用什么 + 本机制只补什么缺口"，由 validate 真对账。
            "borrowed_loops": [
                {"path": "references/52-方法论loop与写作逻辑链.md",
                 "role": "产出→观测→归因→回流 四段通用 loop",
                 "gap_filled": "补执行收据作为第四段的机器可复算证据"},
                {"path": "references/36-容量轮转SOP.md",
                 "role": "取数→推荐→副本模拟→裁定→执行→复验 六步 SOP",
                 "gap_filled": "补状态互知视图，使各活动状态读到同一执行前沿"},
                {"path": "references/26-联合审查与递归检视协议.md",
                 "role": "每轮 JR 三问 + 每 3 轮联合审查",
                 "gap_filled": "补执行/决策条目的机器判红，不替人工裁定"},
                {"path": "references/44-SKILL载荷下沉存档.md",
                 "role": "四步闭环 + 五类账 + M3 回流产生层",
                 "gap_filled": "补执行层到治理层之间的收据回流接口"},
                {"path": "scripts/budget_governor.py",
                 "role": "gc→sink→rotate 自动处置链 + verify 守恒",
                 "gap_filled": "只复用其执行器纪律，不重复容量控制"},
                {"path": "scripts/reflow.py",
                 "role": "跨项目双向回执（目标侧/来源侧）",
                 "gap_filled": "把回执思想内化为状态间执行收据消费"},
                {"path": "scripts/install_hosts.py",
                 "role": "安装回执四态 in-sync/drifted/stale/absent",
                 "gap_filled": "不冒充宿主同步，只消费其回执作为互知输入"},
                {"path": "scripts/cognitive_preflight.py",
                 "role": "RECALL/INTAKE 声明 + 真对账 + 判别力回测",
                 "gap_filled": "把声明合规推进到机械执行与状态回流"},
                {"path": "scripts/multiround_ablation.py",
                 "role": "分层逐轮 + 容量受限 + 复判触发",
                 "gap_filled": "给计划条目补执行收据和关键节点提炼"},
                {"path": "scripts/abstraction_lattice.py",
                 "role": "SOP/LOOP 关系量纲×粒度×层次×主次抽象格",
                 "gap_filled": "抽象饥饿/量纲缺口触发主动提炼，不重造 cognition_graph"},
            ],
        },
        "src_hash": _source_hash(),
        "items": items,
        "n_items": len(items),
        "n_exec": sum(1 for x in items if x.get("mode") == "EXECUTE"),
        "n_executed": sum(1 for x in items if x.get("mode") == "EXECUTE" and x.get("executed")),
        "n_decision": sum(1 for x in items if x.get("mode") == "DECISION"),
        "n_key": sum(1 for x in items if x.get("role") == "key"),
    }
    return plan


def validate(plan, registered_ids=None):
    errors, warnings = [], []
    reg = registered_ids if registered_ids is not None else set()
    items = plan.get("items") or []
    if not items:
        errors.append("主动闭环无 active items（空规则不算已启用）")
        return errors, warnings
    if len(items) > MAX_ACTIVE:
        errors.append("主动闭环条目 %d > 容量上限 %d" % (len(items), MAX_ACTIVE))

    # R318 补充守卫：先复用既有 loop/SOP，禁止以"新机制"名义重造轮子。
    borrowed = ((plan.get("protocol") or {}).get("borrowed_loops") or [])
    if len(borrowed) < 3:
        errors.append("主动闭环缺既有 loop/SOP 复用清单（%d<3，防重造守卫）" % len(borrowed))
    for b in borrowed:
        rel = str(b.get("path") or "")
        if not rel or not _eng(rel).exists():
            errors.append("复用清单路径不存在：%s（不得宣称复用空气）" % rel)
        if not b.get("role") or not b.get("gap_filled"):
            errors.append("复用清单 %s 缺 role/gap_filled（只补缺口，不整轮重造）" % rel)

    ids = [x.get("id") for x in items]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        errors.append("主动闭环 id 重复：%s" % dup)

    for x in items:
        iid = x.get("id") or "?"
        if x.get("role") == "key":
            if (x.get("support") or 0) < MIN_SUPPORT:
                errors.append("%s 声称 key 节点但 support=%s < %d"
                              % (iid, x.get("support"), MIN_SUPPORT))
            if not x.get("basis"):
                errors.append("%s 声称 key 节点但无 basis（提纲节点须声明依据）" % iid)
        if x.get("level") in ("META_MECHANISM", "MOTHER_RULE") and not x.get("basis"):
            errors.append("%s level=%s 但无 basis（层级不是自称）"
                          % (iid, x.get("level")))
        if x.get("mode") == "EXECUTE":
            if x.get("action") not in ACTION_SPECS:
                errors.append("%s action=%r 不在白名单（拒接任意命令）"
                              % (iid, x.get("action")))
            if x.get("blocking") and not x.get("executed"):
                errors.append("%s 执行层缺有效收据或输出已陈旧" % iid)
        elif x.get("mode") == "DECISION":
            if x.get("decision_required") and x.get("blocking"):
                ref = str(x.get("decision_ref") or "")
                if not ref or ref not in reg:
                    errors.append("%s 需裁定但登记号 %r 不存在（真对账非自填）"
                                  % (iid, ref))
            if x.get("decision_required") and not x.get("decision_ref"):
                warnings.append("%s 创作裁定未登记（非阻断，但不得冒充已闭环）" % iid)
        else:
            errors.append("%s mode=%r 越界" % (iid, x.get("mode")))
    return errors, warnings


def scan(write=False, root=None):
    d = mine(root)
    e, w = validate(d, _registered_ids(root))
    d["validation"] = {"errors": e, "warnings": w}
    if write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def execute(actions, root=None, execute_all=False):
    targets = list(ACTION_SPECS) if execute_all else list(actions)
    unknown = [a for a in targets if a not in ACTION_SPECS]
    if unknown:
        return None, "未知动作 %s；只允许白名单：%s" % (unknown, sorted(ACTION_SPECS))
    # R320：按 after 依赖做稳定拓扑排序（声明依赖必须真生效，不做摆设字段）。例：
    # lattice_refresh.after=[dimension_reset] ⇒ 先重建 dimension-reflow 再建 AL，否则后写依赖会让先落收据即刻陈旧。
    ordered, target_set = [], set(targets)
    remaining = list(targets)
    while remaining:
        ready = [a for a in remaining
                 if all(dep not in target_set or dep in ordered
                        for dep in (ACTION_SPECS[a].get("after") or []))]
        if not ready:  # 循环依赖：fail-closed，不静默按原序
            return None, "动作依赖成环，无法拓扑排序：%s" % remaining
        for a in ready:
            ordered.append(a)
            remaining.remove(a)
    targets = ([a for a in ordered if a != "budget_refresh"] + ["budget_refresh"]) if execute_all and "budget_refresh" in ordered else ordered  # R382预算写层轮转最后执行，等全部派生刷新后再跑；否则中间态pre-gate必红，自动轮转形同虚设
    # R363 P3：执行前先把超窗的旧收据压缩迁入冷层（不删证据），热文件只留最近K条，
    # 防止每次动作全量重写无限增长的历史 JSON。失败不静默：降级为保持原热文件并留 stderr。
    try:
        import receipt_rollover as _rr
        _rr.rollover(root=None, keep_last=_rr.KEEP_LAST)
    except Exception as _re:
        print("receipt rollover 失败（保留原热收据继续）：%s" % str(_re)[:160], file=sys.stderr)
    receipts = _receipts()
    done = []
    receipt_path = _eng(RECEIPT_REL)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    for action in targets:
        if action == "budget_refresh" and execute_all: __import__("cognition_loop_ext").pre_budget_refresh(root, execute_all)  # R382: rotate pre-gate need P5 derived + DS fresh
        spec = ACTION_SPECS[action]
        before = {rel: _sha(rel) for rel in spec["outputs"]}
        cmd = [sys.executable, str(_eng(spec["script"]))] + spec["args"]
        rc, stdout, stderr = 124, "", "TIMEOUT after %ss" % ACTION_TIMEOUT
        # Windows 控制台默认 GBK：子脚本 print ↔/✓ 会 UnicodeEncodeError，成功写盘仍 rc=1（实测）；子进程统一
        # UTF-8 编码/解码，成功与失败不再取决于终端代码页。
        child_env = dict(os.environ)
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            p = subprocess.run(cmd, cwd=str(_eng(".")), text=True,
                               encoding="utf-8", errors="replace",
                               env=child_env, capture_output=True,
                               timeout=ACTION_TIMEOUT)
            rc, stdout, stderr = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as ex:
            stdout = (ex.stdout or "") if isinstance(ex.stdout, str) else ""
            stderr = (ex.stderr or "") if isinstance(ex.stderr, str) else ""
            stderr = ("TIMEOUT after %ss\n" % ACTION_TIMEOUT) + stderr
        if action == "budget_refresh" and execute_all: receipts = __import__("cognition_loop_ext").reload_receipts(receipt_path, receipts)
        after = {rel: _sha(rel) for rel in spec["outputs"]}
        rid = "EX-%s-%s" % (action, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        receipts["receipts"].append({
            "id": rid,
            "action": action,
            "cmd": [spec["script"]] + spec["args"],
            "rc": rc,
            "stdout_sha": hashlib.sha256(stdout.encode("utf-8", "replace")).hexdigest()[:16],
            "stderr_tail": stderr[-500:],
            "before": before,
            "after": after,
            "src_hash": _source_hash(),
            "at": datetime.now(timezone.utc).isoformat(),
        })
        # R363：total=热+冷全量，每追加+1（否则轮转后停在旧值）；receipt每动作即落盘。
        if receipts.get("cold") is not None:
            receipts["total_receipts"] = receipts["cold"]["total_receipts"] = int(receipts.get("total_receipts") or (len(receipts["receipts"]) - 1)) + 1
        receipt_path.write_text(json.dumps(receipts, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8")
        done.append((action, rc, rid))
    d = scan(write=True, root=root)
    # R372：收尾 scan 自写 OUT_REL 后，只校准执行器自身 acl_refresh 的最终哈希（见 receipt_rollover）。
    import receipt_rollover as _rr2; _rr2.reconcile_self_output(receipts, done, OUT_REL, _sha, receipt_path)
    d = scan(write=False, root=root)
    # R375：execute-all在收据终态对账之后自动刷新 growth_loop/attention_telemetry/executive_brief。
    import cognition_loop_ext as _ce; post = _ce.post_execute(root, execute_all)
    # R320：不再收尾重算AL；R372补执行器自身输出收据对账；R375 post自动刷新P5派生层。
    return {"done": done, "validation": d["validation"], "post_execute": post}, None

def _declared_output_deps():
    """从各动作脚本的 _src_hash 真实输入推导「该动作消费了谁的产物」。

    返回 {action: {dep_action, ...}}。只做静态解析（AST 读字符串常量），
    不执行脚本——避免副作用。
    """
    import ast as _ast
    out_idx = {}
    for k, v in ACTION_SPECS.items():
        for o in (v.get("outputs") or []):
            out_idx[o] = k
    deps = {}
    for k, v in ACTION_SPECS.items():
        script = v.get("script")
        try:
            txt = Path(str(_eng(script))).read_text(encoding="utf-8")
            tree = _ast.parse(txt)
        except Exception:
            deps[k] = set()
            continue
        # 模块级字符串常量表（IDX = "archive/.criteria-index.json" 等）——
        # _src_hash 常写成 for f in (IDX, MD) 用 Name 引用而非字面量，
        # 只看 Constant 会漏（R330 实测 metabolism 依赖 meta-distill 被漏）。
        consts = {}
        for n in tree.body:
            if isinstance(n, _ast.Assign):
                for tg in n.targets:
                    if isinstance(tg, _ast.Name) and isinstance(n.value, _ast.Constant) \
                            and isinstance(n.value.value, str):
                        consts[tg.id] = n.value.value
        strs = []
        for n in _ast.walk(tree):
            if isinstance(n, _ast.FunctionDef) and n.name in (
                    "_src_hash", "_source_hash", "_sources_hash"):
                for c in _ast.walk(n):
                    if isinstance(c, _ast.Constant) and isinstance(c.value, str):
                        strs.append(c.value)
                    elif isinstance(c, _ast.Name) and c.id in consts:
                        strs.append(consts[c.id])
        d = set()
        for s in strs:
            if s in out_idx and out_idx[s] != k:
                d.add(out_idx[s])
        deps[k] = d
    return deps


def _topo_complete_errors():
    """R330 拓扑依赖完整性：after 声明须覆盖 _src_hash 真实输入依赖。

    第一性：用户指出「改源→派生旧→再派生→又改源」的涟漪链，正确解法是
    严格按拓扑顺序一次跑完 execute-all，而非手动逐个补。但 after 声明
    是手写的、会漏——R329 实测 cognition_graph/multiround_ablation 两次
    漏声明、acl_refresh 依赖 multiround_ablation 也被漏。本判据从各脚本
    _src_hash 的输入自动推导真实依赖，与 after 声明对账：漏声明判红。
    这不是「再补一条 after」，是把「after 会漏」变成可机检。
    """
    errors = []
    deps = _declared_output_deps()
    for k, d in deps.items():
        if not d:
            continue
        declared = set(ACTION_SPECS[k].get("after") or [])
        missing = d - declared
        if missing:
            errors.append(
                "ACTION 拓扑不完整：%s 的 _src_hash 依赖 %s 的产物，但 after 未声明"
                "（漏声明→按拓扑跑完仍陈旧、手动逐个补无底洞）"
                % (k, ", ".join(sorted(missing))))
    return errors


def check(root=None):
    errors, warnings, rows = [], [], []
    errors.extend(_topo_complete_errors())
    cur = _load(OUT_REL)
    if cur is None:
        errors.append("主动闭环载体未生成：须 python active_cognition_loop.py --write")
        rows.append({"item": "ACL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": "载体缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _source_hash():
        errors.append("主动闭环源哈希陈旧：%s ≠ %s（须 --write 重派生）"
                      % (str(cur.get("src_hash"))[:12], _source_hash()))
    e, w = validate(cur, _registered_ids(root))
    errors.extend(e)
    warnings.extend(w)
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("主动闭环自证未通过（判别力退化：坏样本未被抓出）")
    rows.append({
        "item": "ACL", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（无执行收据/收据陈旧/任意命令/裁定无登记/key 无 support 或 basis/自证退化）",
        "note": "主动闭环：%d 条（执行 %d/%d 已回执，决策 %d，key %d），实跑 %d err / %d warn"
                % (cur.get("n_items", 0), cur.get("n_executed", 0), cur.get("n_exec", 0),
                   cur.get("n_decision", 0), cur.get("n_key", 0), len(e), len(w)),
    })
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = {
        "protocol": {"borrowed_loops": [
            {"path": "references/52-方法论loop与写作逻辑链.md",
             "role": "四段 loop", "gap_filled": "执行收据"},
            {"path": "references/36-容量轮转SOP.md",
             "role": "六步 SOP", "gap_filled": "状态互知"},
            {"path": "scripts/reflow.py",
             "role": "双向回执", "gap_filled": "执行收据消费"},
        ]},
        "items": [
            {"id": "E1", "mode": "EXECUTE", "action": "metabolism_refresh",
             "blocking": True, "executed": True, "role": "leaf", "level": "MECHANISM"},
            {"id": "D1", "mode": "DECISION", "decision_required": True,
             "blocking": True, "decision_ref": "X19", "role": "key", "support": 3,
             "basis": "用户指令+gate FAIL+多轮计划", "level": "META_MECHANISM"},
        ]
    }
    reg = {"X19"}
    e0, _ = validate(base, reg)
    rep(not e0, "正例无误报（%d err）" % len(e0))

    b1 = json.loads(json.dumps(base))
    b1["items"][0]["executed"] = False
    e1, _ = validate(b1, reg)
    rep(any("缺有效收据" in x for x in e1), "注入未执行被抓出")

    b2 = json.loads(json.dumps(base))
    b2["items"][1]["decision_ref"] = "X999-NOTEXIST"
    e2, _ = validate(b2, reg)
    rep(any("登记号" in x for x in e2), "注入裁定断链被抓出")

    b3 = json.loads(json.dumps(base))
    b3["items"][1]["support"] = 2
    e3, _ = validate(b3, reg)
    rep(any("support" in x for x in e3), "注入无支撑 key 节点被抓出")

    b4 = json.loads(json.dumps(base))
    b4["items"][0]["action"] = "rm -rf /"
    e4, _ = validate(b4, reg)
    rep(any("白名单" in x for x in e4), "注入任意命令被拒绝")

    b5 = json.loads(json.dumps(base))
    b5["items"][1]["basis"] = ""
    e5, _ = validate(b5, reg)
    rep(any("basis" in x for x in e5), "注入元层无依据被抓出")

    b6 = json.loads(json.dumps(base))
    b6["protocol"]["borrowed_loops"] = []
    e6, _ = validate(b6, reg)
    rep(any("防重造守卫" in x for x in e6), "注入不查既有 loop/SOP 被抓出")
    rep(all(int(s.get("support", 0)) >= 1 for s in ACTION_SPECS.values()),
        "动作规格自带 support（新增动作不再触发硬编码 KeyError）")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--execute", action="append", default=[])
    ap.add_argument("--execute-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.execute or a.execute_all:
        out, err = execute(a.execute, a.root, a.execute_all)
        if err:
            print("execute 拒绝：%s" % err, file=sys.stderr)
            return 2
        print("executed %s；validation %d err / %d warn；P5 post=%s"
              % (out["done"], len(out["validation"]["errors"]),
                 len(out["validation"]["warnings"]), out.get("post_execute") or "未触发（单项execute）"))
        return 1 if out["validation"]["errors"] else 0
    if a.check:
        e, w, rows = check(a.root)
        for r in rows:
            print("[%s] %s｜%s" % (r["doc"], r["guard"], r["note"]))
        for x in e:
            print("ERROR", x)
        for x in w:
            print("WARN", x)
        return 1 if e else 0
    d = scan(write=a.write, root=a.root)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("主动认知闭环：%d 条（执行 %d/%d，决策 %d，key %d）｜validation %d err / %d warn"
              % (d["n_items"], d["n_executed"], d["n_exec"], d["n_decision"],
                 d["n_key"], len(d["validation"]["errors"]),
                 len(d["validation"]["warnings"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
