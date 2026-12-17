# UA-02 人裁决策单 · 49 条缺 method 判据的族归属
> 生成依据：archive/.criteria-index.json（127 条）× archive/.mechanism-map.json（19 族）。
> 硬边界：RUL-009 明定族命名不可机械派生，族归属属人裁。本单只做**收敛与备料**，不代判。
## 一、现状
| 量 | 值 |
|---|---|
| 判据总数 | 127 |
| 四问齐全（含 method） | 78 |
| 缺 method | 49 |
| 缺 method 按 cell 聚类 | 15 个 cell |
| 载体 family_map 状态 | absent（缺口分类载体未建，与本单同根） |
## 二、收敛：49 条 → 15 个 cell
按 cell（对象×关系）聚类，同格判据大概率同族，人裁规模从 49 压到 15。
| # | cell | 条数 | member | infra | None | 判据 |
|---|---|---|---|---|---|---|
| 1 | CRITERION×CONTAIN | 14 | 8 | 6 | 0 | check_metacognitions, check_process_gates, check_status_axis, check_cognition_ledger, check_assert_bind, check_addr_law, check_spaces, check_hardcode, cogledger.py#check_term, cogledger.py#check_exit, index_audit.py#check_operators, evolution_signal.py#check_no_auto_formal, check_family_cap, check_family_exclusive |
| 2 | LEDGER×COVER | 7 | 4 | 3 | 0 | check_joint_reviews, check_contradictions, check_growth_ledger, check_audit_log, check_cases, ledger_append.py#check_jr_blocks, redemption_integrity.py#check_redemption |
| 3 | CRITERION×ALIGN | 5 | 3 | 2 | 0 | check_semantic_drift, cogledger.py#check_cross, index_audit.py#check_domain_meta_ratio, check_skill_distribution, semantic_alignment.py#check_struct_alignment |
| 4 | LEDGER×CONTAIN | 3 | 2 | 1 | 0 | check_intake_carrier, ledger_append.py#check_attribution, ledger_paths.py#check_ledger_class |
| 5 | CRITERION×COVER | 3 | 3 | 0 | 0 | cogledger.py#check_layers, cogledger.py#check_scope, check_source_coverage |
| 6 | CAPACITY×CONSERVE | 3 | 3 | 0 | 0 | check_capacity_governance, check_reduce_audit, check_capacity_rate |
| 7 | ARTIFACT×CONTAIN | 3 | 1 | 1 | 1 | port_audit.py#check_port, check_mcp_dispatch, check_layout_hygiene |
| 8 | OBJ×REFER | 2 | 2 | 0 | 0 | check_state, check_a4_self_audit |
| 9 | LEDGER×JUDGE | 2 | 1 | 1 | 0 | check_review_carrier, method_index.py#check_methods |
| 10 | CRITERION×CONSERVE | 2 | 2 | 0 | 0 | check_skill_exit_conservation, cogledger.py#check_source_scope |
| 11 | CAPACITY×ALIGN | 1 | 1 | 0 | 0 | check_references_budget |
| 12 | ALLOC×JUDGE | 1 | 1 | 0 | 0 | check_layer_ops_hard |
| 13 | OBJ×JUDGE | 1 | 1 | 0 | 0 | check_transition_edges |
| 14 | ARTIFACT×ALIGN | 1 | 1 | 0 | 0 | target_audit.py#check_target_contract |
| 15 | ARTIFACT×COVER | 1 | 0 | 1 | 0 | pack_audit.py#check_pack |

## 三、关键设计杠杆：infra 判据是否豁免族归属？
49 条中 **member 33 / infra 15 / None 1**。15 条 infra 判据**全部带 infra_by**（指向其权威源）。
既有律「有 infra_by 即合法」意味着：infra 判据的合法性来自 infra_by 指向，未必需要族归属。
但 criteria_admission.py L150-151 对 method 是**纯字段判定，不区分 infra/member**——故门禁口径下 49 条全红。
| 处置 | 真实人裁集 | 说明 |
|---|---|---|
| A. infra 豁免（改 admission 判据） | **34**（33 member + 1 None） | 需改 criteria_admission.py，属高影响设计决策，须你裁定 |
| B. infra 不豁免（维持现状） | 49 | 15 条 infra 仍需归族或显式标注豁免 |

> None 1 条＝check_layout_hygiene（R311 刚做包络治理的 LH 判据），需单独定归属或豁免。
## 四、19 个候选族（参照系，含现有成员数）
| 成员数 | 族 |
|---|---|
| 12 | 判据自指体检 |
| 12 | 全集对账 |
| 10 | 消费守卫 |
| 10 | 双表征互证 |
| 7 | 迁移边闭合 |
| 7 | 入口落盘 |
| 6 | 射程声明 |
| 6 | 守恒对账 |
| 6 | 问题发现探针 |
| 5 | 软引用解耦 |
| 5 | 生成器派生 |
| 4 | 格坐标检索 |
| 4 | 家族上限 |
| 3 | 冷热分层 |
| 2 | 分段预算 |
| 2 | 补正覆盖 |
| 2 | 坐标口径声明 |
| 1 | 读者分层交付 |
| 0 | 方法论逆向归因 |

## 五、建议裁决路径（供你选择，不代判）
1. **先裁 infra 杠杆**（A/B）：定 15 条 infra 是否豁免族归属。若选 A，需我改 criteria_admission.py 并补判据自证。
2. **再按 cell 裁 member**：33 条 member 按 15 cell 逐格归族（同格可整格同族，实际决策格数更少）。
3. **check_layout_hygiene 单独定**（None）。
4. 归族后 family_map 载体方可建（当前 absent）——载体建设是归族的下游，不宜先行。

---

## 六、裁定落地（R312 · 2026-12-17 · 按第一性原理和制度推进）

> 用户裁定：infra 豁免「有实践基础，重大影响遵守机制设定」；归族「按第一性原理和制度推进」。
> 制度＝裁定载体（rulings，derivable 当场派生＋一行回退）＋ family-cell-map 的 pending_ratify 机制。

**参照系纠正（第一性原理）**：第四节 19 族是 `.mechanism-map.json` 的**机制族**（缺陷生成机制本体），
不进 method 派生链。真实派生链是 `cell → family-cell-map 的族 → family-method-map 的方法`
（`criteria_meta.py:249`、RUL-009 `cell_unique_only`），用的是 **8 个 harvest 族**（有 method 映射）：
作用域／判据形态／自证／载体／派生／口径／名词／在场。故归族参照系以 8 族为准，19 族仅作机制侧参照。

**两条裁定（已登记 `.rulings.json`，审计 24 条缺口 0、双源 0）**：

| 裁定 | obj | decision | 依据 | 回退 |
|---|---|---|---|---|
| RUL-023 | criteria.method.infra_exemption | exempt_infra_with_real_infra_by | R-204 先例；15/15 infra 的 infra_by 指向真实载体 | `criteria_admission.py:def admission(` |
| RUL-024 | criteria.method.family_attribution_path | via_family_cell_map_pending_ratify | 派生链 cell→族→method；RUL-009 族名不派生；15 格 14 无映射/1 多族 | `.family-cell-map.json:maps` |

**落地边界（如实标注，不造假达标）**：
- 两条裁定是 derivable、由 assistant 按制度派生并登记，**可一行回退**（`rulings.py --mine` 可枚举）——
  符合「重大影响遵守机制设定」：改判据的影响面被载体的 revert/revisit_if/basis/expiry 约束，不是口头决定。
- RUL-023 豁免仅覆盖「带真实 infra_by 的 infra 判据」（实测 15/15 满足）；member 33＋None 1 仍须归族。
- RUL-024 的路径是补候选映射、**保持 status=pending_ratify**（未经裁定只产候选、不计判据化），
  多族歧义格（CRITERION×COVER）不强行归族——遵守 RUL-009「不用格名冒充族名」。
- 本轮只登记裁定与纠正参照系，未改 `criteria_admission.py` 判据本体、未回填 method 字段——
  改判据本体是高影响动作，裁定已就位、回退路径已备，后续按裁定执行时逐条验证。
