## 逐条提议

### 1. H-0019（判据形态 · bid:zero-carbon-freight）
- **cog**：五类台账摘要——N-14 图题来源自述属元话语须删／M-09「标来源」层错位／D-12 暗标多余自证／C-18 patterns 补族＋产生层清 88 处／R-17 判据自证闭环(旧版FAIL新版PASS)＋五处产生层回流。
- **建议判据**：check_cognitive_preflight（top，margin=0，机器标判别力不足）；options 另含 lattice / silence_and_fail_open / cognitive_bootstrap / satisfaction_relation / criterion_synth。
- **裁定**：**驳回**（置信度 med）
- **理由**：cog 是投标项目台账摘要，「来源自述清理」物理量无任一 options 消费；R-17「旧版FAIL新版PASS」的天然消费者是 check_legacy_coverage（不在本候选集）。

### 2. H-0039（判据形态 · bid:zero-carbon-freight）
- **cog**：取证定性——629 段 v2 候选被一律重写；合法性判据挂「段级关键词命中」而非「句级信息对象」；分层抽样证实词表双向误判（假阳性/假阴性实证）；定性为判据挂错层。
- **建议判据**：check_growth_loop（top，margin=0，判别力不足）。
- **裁定**：**驳回**（置信度 med）
- **理由**：无 options 校验「判据挂错层/粒度错配」；growth_loop（方向驱动缺口队列）与检测器误判无消费关系。

### 3. H-0052（自证 · CRITERION/COVER · bid:zero-carbon-freight）
- **cog**：收敛——从「每次加词表+写脚本」转为「一收口门+回归自证+前置fail-fast」；不自评满格，如实列缺口（700未达(574)/8万字无源/MANUAL7/10…）；不宣称消灭所有未来自适应新形态。
- **建议判据**：check_cell_gap_queue（top，margin=1）；options 另含 source_coverage / cogledger#check_scope / target_selfproof / cogledger#check_layers。
- **裁定**：**存疑**（置信度 low）
- **理由**：「回归自证」触 target_selfproof、「诚实缺口清单」触 cell_gap_queue「缺口须被产出」，但 cog 是项目收敛状态报告而非可被校验的机制主张，链接对象可疑；请人复核是否应作为链接目标。

### 4. H-0160（作用域 · CRITERION/COVER · bid:zero-carbon-freight）
- **cog**：R 遗留债清单——167 节作用域缝隙；#22 P1 误报 70%；分母反解仍是弱契约（备注文本正则），待改为量自带分母；audit_cardinality_ref 不可移植。
- **建议判据**：target_audit.py#check_target_selfproof（top，margin=2）。
- **裁定**：**存疑**（置信度 low）
- **理由**：selfproof 四用例之①正例不误报（target_audit.py:231）、④分母可见（:291）与债单诉求部分对应；但 cog 是**债清单**而非机制主张，债处置后是否仍需链接属人裁。

### 5. H-0255（判据形态 · bid:zero-carbon-freight）
- **cog**：认知回写待办——overlap 检测器盲区（同一 `<g>` 内 path 压 text）应补为 craft 判据或明确列「必须目检」，避免机械检测假达标。
- **建议判据**：check_multiround_ablation（top，margin=1）。
- **裁定**：**驳回**（置信度 med）
- **理由**：cog 是投标域检测器的待办事项（行动请求），非可被本仓治理判据校验的机制；无 options 消费 SVG 重叠检测物理量。

### 6. H-0265（判据形态 · bid:zero-carbon-freight）
- **cog**：根因(元认知)——V10 把「优先级降低」错执行成删内容；硬规则：压缩只允许改面积/位置/视觉强度，不得删内容；删除必须先请示。
- **建议判据**：check_cognitive_preflight（top，margin=0，判别力不足）。
- **裁定**：**存疑**（置信度 low）
- **理由**：preflight「impact-high 自主决断…判红」与「删除必须先请示」同构，但需一步假设（删除=impact-high）才成立；「不得删内容」半句无消费者；请人复核。

### 7. H-0302（判据形态 · bid:zero-carbon-freight）
- **cog**：validator 误把连通细缝网络判成整页空白；根因=用连通域 bbox 判面积；修正为距离变换取内核；可迁移教训=判据的物理量须是缝宽（局部距离），不是连通域外接框。
- **建议判据**：check_cognitive_preflight（top，margin=5，max_overlap=18）。
- **裁定**：**存疑**（置信度 low）
- **理由**：preflight 不消费「物理量选择」教训（文本重叠≠消费）；check_meta_distill 与「可迁移教训」有提炼关系但属聚合非校验；该教训的真消费者（物理量对齐类判据）不在 options。margin=5 高只是词面重叠。

### 8. H-0375（判据形态 · bid:zero-carbon-freight）
- **cog**：M11 未达标项先分诊（R131）——按 C 判据错置→B 缺口径→A 缺载体→D 执行缺口 顺序判定，顺序不可换；D 类如实挂账不得冒充已修。
- **建议判据**：check_motif_carrier（top，margin=1）。
- **裁定**：**驳回**（置信度 med）
- **理由**：motif_carrier 判母题载体有无，不消费分诊顺序；check_curriculum_order 是 construct/deconstruct 登记顺序，物理量不同；无 options 校验「判据错时下游处置全被错判」。

### 9. H-0382（判据形态 · bid:zero-carbon-freight）
- **cog**：坐标是判据的组成部分——统一走 geom_abs.py 的 walk_px（walk_abs 会诱导漏变换）；坐标错＋MIN_PIC 吞组内图会掩盖真缺陷。
- **建议判据**：check_prerequisite（top，margin=1）。
- **裁定**：**驳回**（置信度 med）
- **理由**：prerequisite 是 ACTION_SPECS 依赖 DAG，与坐标无关；坐标口径教训的天然消费者 semantic_alignment.py#check_coordinate_authority **不在本候选 options**（它出现在 H-0417 的 options 里）——建议人评估候选集生成是否应纳入（见「横向发现」）。

### 10. H-0396（判据形态 · bid:zero-carbon-freight）
- **cog**：四粒度——V 律/R 关系（可迁）/Q 量（须重测，齐 physical_quantity+unit+threshold）/N 值（不可迁）/X 伪同构（须显式登记）；落位规则：落 V/R 才进 CU，落 N 直接拒。
- **建议判据**：check_cognition_graph（top，margin=2）。
- **裁定**：**驳回**（置信度 med）
- **理由**：cognition_graph 判关系网边/中心度；judge_quantum 判判据量子声明，对象不同（知识迁移粒度分类 ≠ 判据量子声明）；无 options 消费粒度落位规则。

### 11. H-0401（判据形态 · bid:zero-carbon-freight）
- **cog**：四字段——F1 时间量纲（T/T⁻¹，词表已落）/F2 margin（判据必须输出带符号距边界量）/F3 reversible_by（仅 schema）/F4 frame（已落）。
- **建议判据**：check_motif_carrier（top，margin=1）。
- **裁定**：**驳回**（置信度 med）
- **理由**：字段 schema 清单是实例层规格，无 options 消费；motif_carrier 无关。

### 12. H-0416（判据形态 · bid:zero-carbon-freight）
- **cog**：M11 未达标先分诊（与 H-0375 文本几乎相同）。
- **建议判据**：check_motif_carrier（top，margin=2）。
- **裁定**：**驳回**（置信度 med）
- **理由**：同 H-0375。**另注**：与 H-0375 高度重复，建议人先去重再裁（同一决定裁两遍=把记忆当机制）。

### 13. H-0417（载体 · CRITERION/REFER · bid:zero-carbon-freight）
- **cog**：M2 载体必须覆盖缺陷载体——pixel/geometry/semantics/value 须覆盖缺陷族；PARTIAL/MISMATCH 须声明未覆盖面。
- **建议判据**：check_essence_contract（top，margin=0，判别力不足）。
- **裁定**：**存疑**（置信度 low）
- **理由**：essence_contract 判 E1–E5 载体在场、coordinate_authority 判载体三件套 fail-closed，均触「载体完备」主题，但都不消费「缺陷族覆盖＋未覆盖面声明」物理量；margin=0 佐证判别力不足。

### 14. H-0422（判据形态 · bid:zero-carbon-freight）
- **cog**：坐标是判据的组成部分（同 H-0382 族）——组变换须按 chOff/chExt 求缩放 k（只加偏移会掩盖真缺陷）；像素判据取成品可见像素、先施 a:srcRect；同 sha ≠ 同图。
- **建议判据**：check_ast_op_sem（top，margin=0，判别力不足）。
- **裁定**：**驳回**（置信度 med）
- **理由**：ast_op_sem 判实现体行为签名与 cell 对账，不消费坐标变换；天然消费者 check_coordinate_authority 不在 options（同 H-0382 注）。

### 15. H-0473（作用域 · CRITERION/COVER · traffic:1）
- **cog**：可用性三量实测——①结构五要素齐 7 条②可召回率 14/15=93.3%（真值集 .mechanism-cases.json，真值不得自拟）③**格覆盖缺口 12/16 格、32 条判据(59%)无机制条目→按格检索必然返空**④造前查复用 0/22＝通道建了触发点没接。
- **建议判据**：check_cell_gap_queue（top，margin=7，max_overlap=25，有判别力）。
- **裁定**：**确认 → check_cell_gap_queue**（置信度 med）
- **理由**：③的格缺口正是该判据的消费对象——「缺口必须被产出而非只被测量；每格须进候选队列」（index desc 原文）；②「真值不得自拟」与「假裁定判红」呼应；margin=7 为全组最高判别力。**注**：④「查了不用＝白查」与 check_trigger_receipt desc 呼应，但该判据不在本候选 options。

### 16. H-0478（判据形态 · traffic:1）
- **cog**：量纲错误第二次复现→提级母规则——凡增长/抑制类判断一律用可读载荷（缺陷所在量），全量载荷只作资产参考；同类第 2 次复现必须升抽象层。
- **建议判据**：check_dimension_reflow（top，margin=0，判别力不足，max_overlap=20）。
- **裁定**：**驳回**（置信度 med）
- **理由**：dimension_reflow 处置量纲边派生（ORDER/DEPEND/RECONCILE），不消费「载荷选择」规则本体；check_meta_distill 触「复发→提炼」机制但不消费规则本体；max_overlap=20 是词面重叠（「量纲」「复现」）非消费。

### 17. H-0495（作用域 · CRITERION/COVER · traffic:1）
- **cog**：正解——判据须回答「审的是谁」（applies_to=engine/state/target）；**未声明＝不适用于被审计项目**（保守），不是「未声明＝更严格地判」；**空集判红**（什么都不判却 PASS 比报错更坏）；PASS 带射程声明。
- **建议判据**：check_cell_gap_queue（top，margin=1）。
- **裁定**：**确认 → 改议 cogledger.py#check_scope**（置信度 high）
- **理由**：「未声明＝不适用」↔ check_scope「判据的域由声明推导，不由判据自己的过滤条件推导」（cogledger.py:1013）；「空集判红」↔「域为空必须单列 SKIP，不并入 PASS——射程为空而报通过，是恒绿判据」（cogledger.py:919）。两点逐句对应。建议 top（cell_gap_queue）不成立——格缺队列不消费 applies_to 纪律。

### 18. H-0523（作用域 · CRITERION/COVER · traffic:1）
- **cog**：母题沉淀——「识别机制比代码短一层」（R163 位置当身份/R164 提及冒充承载/R166 只认 import 不认委托）复现；凡「看不见的枚举」必使声明失真，失真声明在报告上与真声明一样绿；故**判据的射程须自证，且自证须含负样本**。
- **建议判据**：check_source_coverage（top，margin=0，判别力不足）。
- **裁定**：**确认 → 改议 cogledger.py#check_scope**（置信度 med）
- **理由**：「射程须自证」正是 check_scope L6 的字面主题——「每个判据自报 (扫到, 全集)；差集非空 ⇒ SKIP 而非 PASS」（cogledger.py:65）、「射程不自证，全绿无意义」（:68）与「失真声明与真声明一样绿」对应。**注**：「自证须含负样本」半句由 target_selfproof（②负例双抓）消费，建议人考虑同时落位；source_coverage（top）只测来源分布，不消费。

### 19. H-0532（判据形态 · traffic:1）
- **cog**：判据口径——config（人设计、程序只读）与 manual（人工权威）无写入器是**正确态**；原口径一律算欠账＝把设计判成缺陷。
- **建议判据**：check_judge_quantum（top，margin=0，判别力不足）。
- **裁定**：**驳回**（置信度 med）
- **理由**：本 cog 自身就是一条口径**裁定**（裁定内容已定，无需判据再校验）；judge_quantum 判量子声明在场，不消费「正确态」判定；无 options 对应。

### 20. H-0537（判据形态 · traffic:1）
- **cog**：新入口 `landing_link --link-group FAMILY CELL CRITERION [--dry-run]`——一次裁定、批量落位，且校验判据须在该组候选集内（不许绕过候选直插链）；裁定权不转移。
- **建议判据**：check_cognition_graph（top，margin=1，max_overlap=20）。
- **裁定**：**驳回**（置信度 med）
- **理由**：cognition_graph 判关系网，不消费 CLI 入口行为；satisfaction_relation「未登记判据不得冒充满足」与「不许绕过候选集直插链」不是同一物理量。**注**：本 cog 主题即 landing_link 机制本身，天然消费者 check_landing_link（H-0165 已人工链接）不在候选集——建议人评估候选集生成是否纳入（同 H-0521 人工链接注「候选算法未含 infra 判据」现象）。

### 21. H-0549（作用域 · CRITERION/COVER · traffic:1）
- **cog**：分母是判据的一部分——报分母的模块必须报「被排除多少、为什么排除」，否则射程外全绿。
- **建议判据**：check_cell_gap_queue（top，margin=0，判别力不足）。
- **裁定**：**确认 → 改议 cogledger.py#check_scope**（置信度 med）
- **理由**：「否则射程外全绿」↔「射程不自证，全绿无意义」（cogledger.py:68）；「必须报被排除多少」↔ L6「每个判据自报 (扫到, 全集)；差集非空 ⇒ SKIP 而非 PASS」（:65）。**注**：target_selfproof ④「分母可见：适用与不适用同时>0」亦触，但 check_scope 对应更强；cell_gap_queue（top）不消费分母纪律。

### 22. H-0639（作用域 · CRITERION/COVER · x-2b0d8f91:1）
- **cog**：自证射程——阳性对照若与被测对象共享关键输入假设（如同一 salt 位置），只证明实现正确、不证明假设正确——是循环论证；自证必须换掉一个前提才有独立价值。
- **建议判据**：check_cell_gap_queue（top，margin=0，判别力不足）。
- **裁定**：**存疑**（置信度 low）
- **理由**：target_selfproof 四用例（子进程跑真门禁、正例/负例独立，target_audit.py:231-232）与「自证须换前提」同构，但其 desc 未明言「独立前提」纪律；天然消费者 check_legacy_coverage（反向自证：旧缺陷须能被新判据抓出）不在 options。请人复核。

### 23. H-0675（作用域 · CRITERION/COVER · x-06dca756:1）
- **cog**：真实缺口——memory_source_bridge.py 把「外部记忆层射程对账」方法锁在个人工具（不可移植）；_conv_tool_evidenced() docstring 写「不得恒真」却结尾 return True 并用注释自开豁免——典型 D11 自拟豁免+恒真判据，且把 L4 存在性焊死本宿主。
- **建议判据**：check_source_coverage（top，margin=14，max_overlap=27）。
- **裁定**：**驳回**（置信度 med）
- **理由**：source_coverage 测来源分布，不消费恒真判定；margin=14 全组最高但属词面重叠（「缺口」「来源」「宿主」）非消费。「恒真 fail-open」教训的真消费者是 check_silence_and_fail_open（N2 fail-open/N3 吞成通过）——**不在 options**；「真实缺口」半句若为凑 cell_gap_queue 而链接，会使格缺队列变成「凡描述缺口的 cog 都入链」的万能汇（禁止）。建议人评估把 check_silence_and_fail_open 纳入候选集。

### 24. H-0698（作用域 · CRITERION/COVER · x-06dca756:1）
- **cog**：LLM/embedding 定位——只做提案/召回，不做权威；向量余弦不测可证伪性，LLM 无来源不可复算；权威核验必须是离线可复算结构证据（与 cognition_topology 的 L1 窄候选纪律一致）。
- **建议判据**：check_cell_gap_queue（top，margin=4）。
- **裁定**：**驳回**（置信度 med）
- **理由**：无 options 消费「权威核验纪律」；cog 自己点名的 cognition_topology（L1 窄候选纪律）**不在 options**。margin=4 不构成消费证据。

### 25. H-0728（判据形态 · cognition:1）
- **cog**：用户指令——SOP/LOOP 提炼停留具象层，缺数学/拓扑原理、层次性主次性、切分粒度与量纲；要元思考与机制/元机制。随后纠正：「缺口报 WARN+触发只是暴露问题」，必须补处置 SOP、元 SOP、回流、新认知反向优化旧实践。
- **建议判据**：check_abstraction_lattice（top，margin=0，机器标判别力不足）。
- **裁定**：**确认 → check_abstraction_lattice**（置信度 high）
- **理由**：判据 desc 与 cog 文本高度同构——「SOP/LOOP 关系量纲×粒度×层次×拓扑主次四控制维度，防具象停留、量纲缺失与基数冒充主次」（abstraction_lattice.py:3/18）直接逐点对应 cog 首句（具象停留/层次主次/粒度/量纲）；模块第一性段（:5-13「为什么现有 SOP/LOOP 提炼停留在具象层」）实质是本 cog 的展开。**注**：margin=0 是因为 check_dimension_reflow 同时命中 cog 后半句（「缺口 WARN 不得冒充闭环」↔「禁止 WARN 挂起冒充闭环」），非前半不成立；后半可由 dimension_reflow 消费，建议人考虑是否同时落位。

### 26. H-0746（判据形态 · cognition:1）
- **cog**：教训——「判据量对齐缺陷量」实例：缺陷是「after 会漏」，判据量必须是「after 是否覆盖真实 _src_hash 依赖」，不是再补一条 after。
- **建议判据**：check_neg_forms（top，margin=2）。
- **裁定**：**驳回**（置信度 med）
- **理由**：neg_forms 判「红形态能否说出且与源码同源（src_hash）」，不判「判据量对齐缺陷量」；其余 options 亦无。**注**：本仓主题「物理量对齐」缺专门判据，建议人评估判据合成（criterion_synth 领域）而非强行链接。

### 27. H-0750（作用域 · CRITERION/COVER · cognition:1）
- **cog**：教训（再次印证）——①判据的语料不得含审计器自身文本（自指恒真）；②正则只认单参调用形是射程缺陷；③账本字段必须写纯 ID/纯路径。
- **建议判据**：check_source_coverage（top，margin=1）。
- **裁定**：**确认 → 改议 cogledger.py#check_scope**（置信度 low）
- **理由**：仅②可消费——「正则只认单参调用形＝射程缺陷」↔ check_scope「域…不由判据自己的过滤条件推导」（cogledger.py:1013）：判据自带过滤器（正则）收窄射程正是该判据点名的缺陷。**但**①（自指恒真）的天然消费者 check_self_outputs / perf_dimension「缓存键排除 gate 自写收据」不在 options，③（纯 ID）的 check_landing_forms 不在 options——链接只覆盖三条教训之一，故置信度 low，请人确认覆盖面对否再落。

### 28. H-0756（判据形态 · cognition:1）
- **cog**：元机制——CTOP 门禁调 topology selftest()（退化判红——负例实测：破坏 selftest→CTOP err）；健康判据自身节点须在网且非孤立（自指断链检查）；归因类复发无守卫 WARN。
- **建议判据**：check_cognitive_preflight（top，margin=3）。
- **裁定**：**存疑**（置信度 low）
- **理由**：「selftest 退化判红」在 check_multiround_ablation 判红清单（「selftest 判别力退化」）内；「自身节点在网非孤立」触 check_cognition_topology（CONTR_RE 全量入网/漏消费）；top 的 preflight 仅弱相关（其 selftest 提及属判别力退化子句）。请人复核应落 multiround_ablation 还是 cognition_topology。

### 29. H-0759（判据形态 · cognition:1）
- **cog**：教训——①closure 浅是度量量纲错不是「做得少」，窗口/口径必须先对齐缺陷量；②「缺口」要先问是「不可追溯」还是「账本没条」；③**FEEDBACK 边静默丢弃＝飞轮没环（LOOP=0 长期没人发现）**。
- **建议判据**：check_growth_loop（top，margin=1）。
- **裁定**：**确认 → 改议 check_flywheel**（置信度 med）
- **理由**：③被 check_flywheel 直接消费——五段「④reflow 回流：该轮有 R 条（失败回产生层）」（flywheel.py:21/74）＋「五段缺一即打滑点点名」（:39）＋「打滑结构可枚举」（:333）：回流段缺失正是「飞轮没环」，且该判据明言「口径仍可失败…不给恒真」（:35）。**注**：①②在 options 内无消费者；growth_loop（top）不消费三条中任何一条。

### 30. H-0766（作用域 · CRITERION/COVER · x-06dca756:1）
- **cog**：根因定位——与「自述去除」同一母规则第二次换形态：手改派生件不回流产生层＋判据射程外；用户明确升级要求：机制（判据）有、元机制（判据演化认知）有，还必须有 SOP（换人可复现）。
- **建议判据**：check_cell_gap_queue（top，margin=1）。
- **裁定**：**驳回**（置信度 low）
- **理由**：回流教训的天然消费者 check_dimension_reflow（反向优化落点真对账）/check_self_outputs（derived 排除）**不在 options**；根因描述中「判据射程外」片段不构成对 check_scope 的消费（非 cog 主张本体）；「SOP 三层」要求无 options 校验。

### 31. H-0767（作用域 · CRITERION/COVER · x-06dca756:1）
- **cog**：关键辨析——正文段后距此前是 WPS 自动加、生成器从未设；只把表内归零不算「区分」，必须正文侧显式落盘（200twip）＋表内侧显式归零（0）＋标题已归零（0），三角色各就各位；「母规则按作用域分别声明、分别落盘」。
- **建议判据**：check_cell_gap_queue（top，margin=1）。
- **裁定**：**驳回**（置信度 low）
- **理由**：cog 是 docx 段距的实例层规格，无 options 消费其物理量；与 check_scope「域由声明推导」只有结构类比（母规则按作用域分别声明），类比不是消费关系——不硬确认。

### 32. H-0771（判据形态 · x-4ee685b0:1）
- **cog**：回流——判据从「删明显自述句」升为「按信息对象三问扫全载体（含独立声明框/表格单元格/图注/交付说明）」，脚本落本工作区作为**产生层门禁原型**；后续新建/改稿须在交付前全包扫描自述家族词表，不得只做逐句补丁。
- **建议判据**：check_absorption_audit（top，margin=2）。
- **裁定**：**存疑**（置信度 low）
- **理由**：absorption_audit（top）六级含「回流」但对象是世界知识吸收（引用/声明/载体/判据/元门禁/回流），域不对；check_cognitive_bootstrap 的「回流产生层」与 cog 中心主张（升级须落产生层门禁）有对应，但那是传递链检查、非校验「本升级已落成门禁」。请人复核。

---

