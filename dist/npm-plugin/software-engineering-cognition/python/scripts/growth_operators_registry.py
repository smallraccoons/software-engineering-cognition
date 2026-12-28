#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""growth_operators_registry · 生长算子族注册表数据（R495 规模红线拆分）.

纯数据块从 growth_operators.py 迁出（OPERATORS/PATTERNS/COMBINATIONS）——「数据归数据
模块」（R414 acl_actions 先例）：SOFT=1000 行软线，growth_operators 拆分前 1204 行。
逻辑（registry 消费/dispatch/audit/selftest/CLI）留在 growth_operators.py；本模块
零逻辑零依赖（纯字面量），真相源仍是各算子载体脚本。
"""

# ---------------------------------------------------------------------------
# 算子注册表（registry·族映射入库）
# 字段：ord＝任务书序号；layer＝族层；law＝母律；prereq＝前提算子 id；
# drives＝驱动对象；pattern＝所属更深模式 id；carriers＝实现载体（check 为
# 只读探针 flag）；consumers＝消费声明（check 为 gate 体检位名或空＝视图消费）；
# status＝implemented/partial/proposed（诚实）；gap＝诚实缺口。
# 注册表按依赖序排列（基底在前）；展示按 ord。
# ---------------------------------------------------------------------------
OPERATORS = [
    {
        "ord": 7, "id": "topology", "name": "拓扑生长", "layer": "基底",
        "verb": "节点＋六类关系（ORDER/DEPEND/RECONCILE/CONTAIN/EQUIV/FEEDBACK）·纵桥 derived_by·横桥邻轮",
        "law": "生长拓扑（references/120 §二）：认知沿时间（轮次/会话）与空间（层/族）生长，按生长补齐拓扑；饥饿触发指缺、不伪造边",
        "prereq": [], "drives": ["lifecycle", "hunger"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "abstraction_lattice.py", "check": "--check"},
            {"script": "cognition_graph.py", "check": "--selftest"},
            {"script": "cognition_topology.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_abstraction_lattice"},
        ],
        "status": "implemented",
        "gap": "拓扑落后生长（格陈旧实测）；认知级 FEEDBACK 回边稀少（references/120 §八：3 条）",
    },
    {
        "ord": 1, "id": "lifecycle", "name": "生命周期", "layer": "状态",
        "verb": "生→长→审→老→退（register→review→use→pin/promote→retire）",
        "law": "M-273（R392）：生命周期是认知第一性属性，不是 references 附属功能",
        "prereq": ["topology"], "drives": ["producer_consumer"], "pattern": "lifecycle-law",
        "carriers": [
            {"script": "carrier_lifecycle.py", "check": "--selftest"},
            {"script": "ref_lifecycle.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "pattern_governance.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "事件协议已跨载体推广（references/criteria/docket），但台账认知条目（N/M/D/C/R）的老化/退场仍靠人工处置（obs/waived/debt/closed），无独立状态机",
    },
    {
        "ord": 2, "id": "producer_consumer", "name": "生产者-消费者", "layer": "活力",
        "verb": "无消费者＝死（hungry 检测；声明须有消费载体）",
        "law": "essence-contract _law②＋M-278/M-279 骨架对账律：每条认知须同时有声明与消费载体，缺任一即 UNPROVEN",
        "prereq": ["topology"], "drives": ["absorption"], "pattern": "producer-consumer-law",
        "carriers": [
            {"script": "skeleton_reconciliation.py", "check": "--selftest"},
            {"script": "reflow_guard.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_skeleton_reconciliation"},
        ],
        "status": "implemented",
        "gap": "面 A 轻量探针＝存在＋编译，不跑完整 --check；hungry 检测散落多脚本、无统一读数",
    },
    {
        "ord": 3, "id": "hunger", "name": "饥饿检测", "layer": "活力",
        "verb": "空格/无消费/缺边＝饥饿信号（指缺、不伪造边凑全）",
        "law": "饥饿触发指缺（references/63 §5、120 §四）：量纲缺口/孤岛/伪环是补齐目标，诚实登记不造假",
        "prereq": ["producer_consumer", "topology"], "drives": ["capture_gap"], "pattern": "producer-consumer-law",
        "carriers": [
            {"script": "abstraction_lattice.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_abstraction_lattice"},
            {"script": "growth_loop.py", "check": "--write"},
        ],
        "status": "implemented",
        "gap": "三类饥饿信号（拓扑饥饿/量纲缺口/伪环）未整合为统一「饥饿读数」；gap_probe 按需注入、非定期探测（R495 载体指针摘除：--project/--skill required 且 --json 带值，不可作无状态探针载体——weave 首跑显形 rc=2）",
    },
    {
        "ord": 4, "id": "reconcile", "name": "对账/比较", "layer": "验证",
        "verb": "声明→比较→纠偏（say-do 对齐/骨架对账/轮次对账/吸收审计）",
        "law": "reconciliation-triangle-v1 对账三角：期望声明→实际比较→偏差纠正（跨域同构：say-do/规格漂移/DbC/PDCA 之 Check）；偏差腿纪律：代理量不升格为直接量",
        "prereq": ["lifecycle"], "drives": ["non_instance_fix"], "pattern": "reconciliation-triangle",
        "carriers": [
            {"script": "say_do_alignment.py", "check": "--selftest"},
            {"script": "skeleton_reconciliation.py", "check": "--selftest"},
            {"script": "round_alignment.py", "check": "--selftest"},
            {"script": "absorption_audit.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_say_do_alignment"},
            {"script": "cognition_gate.py", "check": "check_skeleton_reconciliation"},
        ],
        "status": "implemented",
        "gap": "对账三角多实例并存但无统一「对账台账」——各实例结果散落各自视图，跨实例对账（谁对了谁的账、偏差是否被纠正）无读数",
    },
    {
        "ord": 5, "id": "absorption", "name": "吸收深度", "layer": "深度",
        "verb": "引用→内化→复用（L1-L5/stage1-3：记下→比较→验证推广）",
        "law": "吸收深度分级（references/68、125）：真吸收＝落地消费∧评价使用∧实践考好；记进台账只是「写下」≠消费",
        "prereq": ["producer_consumer"], "drives": ["reflow"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "absorption_depth.py", "check": "--selftest"},
            {"script": "absorption_engagement.py", "check": "--selftest"},
            {"script": "absorption_audit.py", "check": "--check"},
            {"script": "deep_absorption.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_absorption_audit"},
            {"script": "pattern_governance.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "真吸收率低（references/125 实测 1.1%）——深度追踪在、真实消费稀少；四脚本口径交叠（stage/L 级/位置矩阵），统一读数＝absorption_engagement",
    },
    {
        "ord": 6, "id": "reflow", "name": "回流", "layer": "运动",
        "verb": "洞察回产生层（判据 check_*/元门禁脚本/协议文档/SOP 才算闭环）",
        "law": "产生层回流律（R464 机制③）：认知须回流产生层才算闭环；回流带验证态、落点须被对账环检出（120 §四）",
        "prereq": ["lifecycle"], "drives": ["topology"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "reflow.py", "check": "--selftest"},
            {"script": "practice_reflow.py", "check": "--selftest"},
            {"script": "reflow_guard.py", "check": "--selftest"},
            {"script": "dimension_reflow.py", "check": "--selftest"},
            {"script": "reflow_transport.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_dimension_reflow"},
            {"script": "absorption_engagement.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "回流≠消费（R466 实测 33.3% 死回流）；回流落点真验证靠声明补正逐条打（C-348..364），无自动落点核验",
    },
    {
        "ord": 8, "id": "fixed_point", "name": "不动点/幂等", "layer": "收敛",
        "verb": "派生视图字节级幂等方收敛（拓扑序全刷＋不动点迭代）",
        "law": "C-379：派生视图须字节级幂等方收敛，易变输出（哈希乱序/墙钟）是收敛天敌；不动点只是动态输入的安全网，非依赖图欠账的遮羞布",
        "prereq": ["reconcile", "topology"], "drives": [], "pattern": "reconciliation-triangle",
        "carriers": [
            {"script": "refresh_all.py", "check": "--verify"},
            {"script": "history_scope.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "依赖图假环（解析器过近似）待根因工程；收敛判据只比 src_hash 字段，字节级幂等靠各视图自守",
    },
    {
        "ord": 9, "id": "non_instance_fix", "name": "非实例修复", "layer": "元修复",
        "verb": "修产生层非个例（改判据/机制逻辑本身，惠及所有未来轮）",
        "law": "矛盾消融五步法③（R449）：非实例修复＝改判据逻辑本身；修复须有判别力（selftest 负例真开火，无判别力＝未修）；fail-closed",
        "prereq": ["reconcile"], "drives": [], "pattern": "",
        "carriers": [
            {"script": "remediation_registry.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "say_do_alignment.py", "check": "--selftest"},
        ],
        "status": "partial",
        "gap": "无独立载体脚本——是纪律（五步法）＋remediation_registry 编排（warning→类规则→动作→复验）；「修复是否真到产生层」无直接机检，靠 selftest 判别案证明",
    },
    {
        "ord": 10, "id": "capture_gap", "name": "捕获缺口", "layer": "元捕获",
        "verb": "元算子：发现「实践洞察未自动流入吸收」并捕获之",
        "law": "捕获缺口律：实践洞察不自动流入吸收管线（捕获缺口是元缺口）；缺口驱动注入须来自「系统状态 vs 权威源」差异（A0 信息差律，gap_probe）",
        "prereq": ["hunger"], "drives": ["reflow"], "pattern": "",
        "carriers": [
            {"script": "meta_gap.py", "check": "--selftest"},
            {"script": "candidate_feed.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_gap_injection_hard"},
            {"script": "active_cognition_loop.py", "check": ""},
        ],
        "status": "partial",
        "gap": "捕获仍是探针驱动（按需注入/定期扫描），「实践洞察自动流入吸收」未机制化；harvest 外源裁定半开（默认 dry-run）",
    },
]

# 更深模式（同一模式的实例族）——算子不是十个孤立点，是四个模式的实例
PATTERNS = [
    {
        "id": "reconciliation-triangle", "name": "对账三角",
        "law": "reconciliation-triangle-v1：期望声明→实际比较→偏差纠正（跨域同构：say-do/规格漂移/DbC/PDCA 之 Check/outline-first）",
        "members": ["reconcile", "fixed_point"],
        "note": "say_do/skeleton/round/absorption_audit 均为 reconcile 实例；不动点＝重算幂等对账（字节级相同＝声明成立）",
    },
    {
        "id": "producer-consumer-law", "name": "生产者-消费者律",
        "law": "essence-contract _law②＋M-278/M-279：每条认知须有声明＋消费载体，缺任一即 UNPROVEN；无消费者＝死",
        "members": ["producer_consumer", "hunger"],
        "note": "死骨架检测（面 A）与饥饿检测是同一律的两面：前者判「消费不存在」，后者量「饥饿程度」",
    },
    {
        "id": "lifecycle-law", "name": "生命周期律",
        "law": "M-273（R392）：生命周期是认知第一性属性，不是 references 附属功能",
        "members": ["lifecycle"],
        "note": "同一事件协议跨载体推广（references/criteria/docket/mechanism/growth）",
    },
    {
        "id": "growth-verbs", "name": "生长动词链",
        "law": "认知沿拓扑生长（topology），经生命周期-state（lifecycle），被消费（producer_consumer）而深（absorption），回流产生层（reflow）成 FEEDBACK 环",
        "members": ["topology", "lifecycle", "producer_consumer", "absorption", "reflow"],
        "note": "「生长」的完整动词链：生→长→审→老→退 × 消费→内化→回流",
    },
]

# 可执行组合（链）——组合即新算子（元算子），被 selftest 审计
COMBINATIONS = [
    {
        "id": "growth-chain", "name": "生长动词链",
        "desc": "基底→状态→消费→深度→回流（FEEDBACK 回边成环）",
        "ops": ["topology", "lifecycle", "producer_consumer", "absorption", "reflow"],
    },
    {
        "id": "reconcile-triangle", "name": "对账三角＋幂等＋产生层修复",
        "desc": "对账→不动点验证→偏差非实例修复（治理机制的组合）",
        "ops": ["reconcile", "fixed_point", "non_instance_fix"],
    },
    {
        "id": "vitality-audit", "name": "活力审计",
        "desc": "死/活判定→饥饿读数→深度读数",
        "ops": ["producer_consumer", "hunger", "absorption"],
    },
    {
        "id": "meta-repair", "name": "治理元算子",
        "desc": "发现缺（饥饿）→捕获（缺口）→修产生层（非实例）",
        "ops": ["hunger", "capture_gap", "non_instance_fix"],
    },
]
