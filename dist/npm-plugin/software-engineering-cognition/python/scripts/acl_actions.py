#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""execute-all 动作白名单（ACTION_SPECS）：动作名 → (脚本, args, outputs, support, trigger, after 拓扑) 的单一真相源。

R414 从 active_cognition_loop.py 迁出（纯数据块 ~305 行，零 ACL 内部引用）。
为什么拆（第一性·世界依据）：
- 规模红线软线 1000 行（scale_redline.py：C 风格指南/Android 规范/Google CL 常引软线）；
  ACL 按 splitlines 口径 1009 行，其中本白名单块占 ~305 行——文件因承载白名单而拥堵。
- R361 已立「常规动作表拆分」先例（外围控制器归 cognition_loop_ext）；本轮延续：白名单是数据，
  数据归数据模块，active loop 只承载执行逻辑。
- 块内全部为字符串/列表/整数字面量＋注释 → 可整体迁出，无循环依赖。

契约：active_cognition_loop 以 `from acl_actions import ACTION_SPECS` 再导出——
外部消费者（deep_absorption/growth_loop/rescan/cognition_loop_ext）均经 acl.ACTION_SPECS 读取，
模块属性不变；EXTRA_ACTIONS.update 仍在 ACL 内执行（同一 dict 对象就地更新，各读取方可见）。
"""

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
        # R451 生长即重建机制化：--if-stale 仅在缺失/陈旧时改写（审计留痕 rebuilds.jsonl），
        # 新鲜则跳过防 churn；与 specimens --run --if-stale 同语。execute-all 终态不变
        # （上游刷新必使 AL 输入变陈旧→仍重建）。
        "args": ["--write", "--if-stale"],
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
    # R494 DS 知识态一等动作（用户质询「怎么还有很久前的记忆」驱动的诊断）：DS 陈旧此前
    # 只是 post_execute/_run_ds_adapter 的副作用——失败 print 进无人持久化的 stdout、post 抛错
    # 即被跳过且无痕迹、仓库内零记账，且 DS 陈旧双向阻塞轮转预检/回滚（rotate selftest:795,808
    # 实证非尺寸族）。升格为表内动作：收据走既有机制；--ledger 写仓库内诚实账本（安装事实哈希，
    # 新鲜度由消费方重算比对——两量不合成）；--if-stale 目标 in-sync 时秒退（消解轮转双跑第二遍）。
    # cognition_loop_ext 的副作用路径同轮退役（_run_ds_adapter 删除）。
    "ds_refresh": {
        "script": "scripts/dsh_skill_adapter.py",
        "args": ["--if-stale", "--ledger", "archive/.ds-refresh.json"],
        "outputs": ["archive/.ds-refresh.json"],
        "support": 2,
        "trigger": "DS 知识态过期＝门禁 check_skill_distribution ERROR（rc=2）且阻塞轮转（非尺寸族）；源前进后须有白名单内自愈出口，不再靠副作用手跑",
        # 载荷含 archive/.mechanism-map.json（ENGINE_ARCHIVE_ASSETS 中唯一动作产物）；
        # 该产物变→载荷哈希变→after 声明。
        "after": ["mechanism_map_refresh"],
    },
}
