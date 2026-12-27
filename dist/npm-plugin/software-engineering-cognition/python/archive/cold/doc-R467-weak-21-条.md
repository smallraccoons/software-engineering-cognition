## 二、weak 21 条（有文本但 0 可识别引用）

### M-272（R384·母规则归并：判据根/哈希源闭合）
- **认知摘要**：R161 三根分离＋R245 state_root 单点权威＋R352 gate-verdict 稳定字段归并为母规则——任何执行/哈希判据必须同时声明根的来源与是否受自身输出影响；作用域错配与自指污染是同一闭合缺陷两面。
- **现 reflow_to**：「母规则回流新判据登记：根来源与哈希源；执行根集中 spiral_run._exec_root，哈希源字段集中 journey_review._stable（S23/S6/S7 守）」——`spiral_run._exec_root`/`journey_review._stable` 因「.」粘连不构成可识别 token；且 `_stable` 符号不存在（实核：journey_review.py 哈希源符号为 `_src_hash`）。
- **提议 reflow_to**：`check_scope_split + check_self_outputs + scripts/spiral_run.py#_exec_root + scripts/journey_review.py#_src_hash`
- **理由**：母规则两面的现成产生层消费点——「根来源声明」面＝check_scope_split（R161 作用域分档·判据实存·MM-06 成员）；「自指污染」面＝check_self_outputs（R288 derived 排除出 impl_hash·判据实存）；执行根集中点 spiral_run.py `_exec_root` 实核在场；哈希源集中点 journey_review.py 实核为 `_src_hash`（**纠正原 _stable 误记**·符号在场）。四 token 模拟全可解析。
- **置信度**：高（含一处对现文本的事实纠正）
- **是否宜落地**：是

### M-273（R392·母认知：生命周期是认知第一性属性）
- **认知摘要**：任何认知载体都有生命周期（birth→use→review→archive/retire 全段）；缺任一段则认知腐化而不自知；生命周期是跨载体第一性属性。
- **现 reflow_to**：「通用生命周期事件协议：object/kind/owner/review_at/use/pin/retire/supersede/evidence/backup；先criteria第二载体，再机制族/growth」——纯协议描述·零可识别 token。
- **提议 reflow_to**：`scripts/carrier_lifecycle.py + archive/governance/carrier-lifecycle.jsonl`
- **理由**：生命周期事件协议的机制化载体＝carrier_lifecycle.py（实存·`review_at/supersede/retire` 符号实核在场）；事件台账＝archive/governance/carrier-lifecycle.jsonl（实存）。references/112 为轮次记录（含已归档段·可作补充参考非主落点）。
- **置信度**：高
- **是否宜落地**：是

### M-274（R393·母认知：吸收深度＝内化×推广×自动化×可恢复×跨轮证据）
- **认知摘要**：认知真正吸收＝同一生命周期协议跨载体推广且五维（机制内化/推广广度/自动化深度/可恢复深度/跨轮证据）缺一不可；criteria/docket 是第二/三载体。
- **现 reflow_to**：「同一事件协议推广criteria/docket→mechanism/growth/PIL；每载体一案例(复审/退役)+gate row+selftest+可恢复」——零可识别 token。
- **提议 reflow_to**：`scripts/absorption_depth.py + references/113`
- **理由**：吸收深度五维的机制化载体＝absorption_depth.py（实存·「内化/推广/自动化/可恢复/跨轮」关键词实核在场）；references/113（R393 跨载体生命周期推广：criteria+docket 第二三载体与吸收深度分层）实存非下沉 stub。
- **置信度**：高
- **是否宜落地**：是

### M-275（R395·母认知：好模式推广＝模式语言/黄金路径/护栏即代码）
- **认知摘要**：Meta-SOP＝Carrier Manifest＋Lifecycle Contract＋Guardrail-as-Code＋Fitness Functions＋Conformance Receipt；新载体＝加一条声明继承内核，非逐载体写脚本；当时 manifest 内核未代码化。
- **现 reflow_to**：「manifest内核→criteria/docket并入→mechanism/growth迁移→RL到期/flywheel口径修复」——零可识别 token。
- **提议 reflow_to**：`check_carrier_kernel + scripts/carrier_kernel.py + archive/governance/carrier-manifest.json`
- **理由**：manifest 内核已被 M-280 条目证实为「R395 元 SOP 的首个可复算实现」——carrier_kernel.py 实存（三面无差别体检·selftest 8 案）；check_carrier_kernel 判据实存于 .criteria-index.json（R447 门禁消费）；载体护照 archive/governance/carrier-manifest.json 实存（含 contradiction-dissolution-sop-v1/round-alignment-v1/growth-topology-sop-v1 等模式）。references/115 为轮次文档（补充）。
- **置信度**：高
- **是否宜落地**：是

### N-359（R414·生长验证全覆盖＋ACL 规模拆分）
- **认知摘要**：17 条缺登承重吸收四线补齐 17/17 verified·生长验证 21/21 全覆盖；ACL 1009→707 行拆分（ACTION_SPECS 迁出 acl_actions.py·import 再导出保契约）。
- **现 reflow_to**：「growth_verification 契约——候选后续：①双实验床…②scope_split…③acl_actions 两段白名单…」——三候选问句·零可识别 token（且模块名未带 scripts/ 前缀或 CJK 紧邻）。
- **提议 reflow_to**：`scripts/acl_actions.py + check_growth_verification`
- **理由**：ACL 拆分落点 acl_actions.py 实存（EXTRA_ACTIONS 符号在场·43 动作契约完好）；生长验证 21/21 的追踪契约＝check_growth_verification 判据（实存·R413 生长验证契约）。其候选①（双实验床入契约 docstring）已由 N-360 落地（见下条）。
- **置信度**：高
- **是否宜落地**：是

### N-360（R415·推荐顺序三项第一性裁定）
- **认知摘要**：①双实验床方法论（负例注入判红＋真实数据消费 0 error）写入 growth_verification.py docstring「实验方法」节；②scope_split 临时文件审计面裁定「无缺口不改」（反通胀）；③acl_actions 两段白名单裁定「维持现状」（R361 有意扩展点设计）。
- **现 reflow_to**：「下一轮候选——①…abstract_ratio 归因…②双实验床提示是否入 --add CLI…」——纯候选叙事·零可识别 token。
- **提议 reflow_to**：`scripts/growth_verification.py + scripts/acl_actions.py`
- **理由**：裁定①的落地物＝growth_verification.py docstring「实验方法」节（实核「实验方法/双实验床/负例注入」关键词在场）；裁定③的分工契约文档化处＝acl_actions.py（EXTRA_ACTIONS 在场·docstring 载明 R361 扩展点设计）。裁定②「无缺口不改」为非改动裁定·无产物落点（不硬凑）。
- **置信度**：高（①③）；②无落点属裁定性质
- **是否宜落地**：是

### N-362（R418·行为范式审视与轮次记账分叉三点修复）
- **认知摘要**：轮次记账分叉根因＝ledger_append ITEM_ROUND 正则不匹配实际条目格式致自动补标题自 R326 停摆；修复＝正则放宽＋保鲜机制全信号派生＋G10 同口径；state.json R408→R416 恢复。
- **现 reflow_to**：「观察下一轮登记是否自动补 ## 标题…备份目录清理待用户裁定…」——观察/待裁叙事·零可识别 token。
- **提议 reflow_to**：`scripts/ledger_append.py#ITEM_ROUND`
- **理由**：根因修复点＝ledger_append.py ITEM_ROUND 正则（符号实核在场）；state.json 恢复与保鲜机制为其消费面。条目现 reflow 全为「观察下一轮/待裁定」——提议落点取已实存的修复载体本身。
- **置信度**：高
- **是否宜落地**：是

### N-364（R420·实践级印证首次实践消费与协议切换 Apache-2.0）
- **认知摘要**：①5 条 GV 承重条目重裁升等 practice（grade_distribution mechanism=21→16/practice=5）；②npm 0.2.1 已发·bump 待用户裁定；③MIT→Apache-2.0 四处同步（LICENSE/NOTICE/package.json/README）；④README 陈旧事实修正。
- **现 reflow_to**：「下一轮候选——①npm bump…②GitHub tag…③余 16 条累积实践证据…」——纯候选叙事·零可识别 token。
- **提议 reflow_to**：`archive/governance/growth-verification.json + check_growth_verification`
- **理由**：①实践升等的落点＝growth-verification.json grade 字段（实核「practice」在场·grade_distribution 实存于该文件）；check_growth_verification 判据实存（生长验证契约追踪）。诚实边界：③④协议切换落 LICENSE/NOTICE/README **根文件**——reflow_guard 无根文件可识别 token 形态（arch token 仅覆盖 archive/），**不宜以 reflow 形式落地**；②npm bump/GitHub Release 属外向动作待用户裁定·无仓库产物·不宜落地。
- **置信度**：中高（主落点实存；外向/根文件部分诚实排除）
- **是否宜落地**：是（①部分）；②③④不宜

### C-368（R424·GV 实践证据升等：5 条 mechanism→practice）
- **认知摘要**：二次升等裁定——亲验出处后升 5 条 practice（loop_stability/controllability/separation_of_concerns/protocol_decoupling/critique_evidence_binding）·留 11 条 mechanism（反通胀）；两处主动纠正（feedback_loop/domain_overlap_arbitration 留 mechanism·防双重计算）。
- **现 reflow_to**：「下一轮候选——①余 11 条累积实践证据②feedback_loop 再议③controllability 升强制再评估」——纯候选叙事·零可识别 token。
- **提议 reflow_to**：`archive/governance/growth-verification.json`
- **理由**：本条裁定的直接落点＝growth-verification.json（grade_distribution mechanism=11/practice=10 终态实存于该文件·arch token 可解析）。候选①②③全为未来时·无当前产物·不硬凑。
- **置信度**：中（裁定落点实存；候选部分不宜）
- **是否宜落地**：是（裁定落点）；候选项不宜

### D-257（R425·台账就地编辑截断信号）【待cg词表核验】
- **认知摘要**：append-only 纪律下台账就地编辑无论多小都是截断信号；链锚「末条前缀 sha＋长度」检查永久可检；更正通道唯一＝追加更正记录而非改写（N-98 同族原则）。
- **现 reflow_to**：「cg structural 节点（链锚更正通道）；下一轮候选——①就地编辑防护②解析器容缺持保留…」——cg 节点无 reflow_guard token 形态→0 可识别。
- **提议 reflow_to**：**待cg词表核验**（cg structural 节点由另一智能体核验词表中）；仓库侧补充落点：`scripts/ledger_append.py + scripts/cognition_gate.py`
- **理由**：仓库侧两落点实存——ledger_append.py 为追加式更正唯一正门（本条修复即经其落地·链锚符号在场）；cognition_gate.py 实核含链锚检查且亲验注释「＋链锚，D-257 教训」在场（教训已被门禁消费）。cg 侧词表核验结论出后以核验者结论为准。
- **置信度**：中（仓库侧实存；cg 侧待核验）
- **是否宜落地**：是（仓库侧）；cg 侧待核验

### M-280（R426·元机制 SOP 化与 manifest 驱动载体内核门禁集成）【待cg词表核验】
- **认知摘要**：carrier_kernel.py v1 读载体护照做三面无差别体检（selftest 8 案·首查即发现 growth 载体对象源漂移）；check_carrier_kernel 接入 cognition_gate 聚合（元机制被门禁消费防死机制）；护照 round-alignment-v1 登记。
- **现 reflow_to**：「cg contextual 节点 mem_1798040984497_c0ffe5（…）；下一轮候选——①RL/CL 手写门禁行统一进 manifest②…③两线分叉结构性消解…」——cg mem_ token 不可识别→weak。
- **提议 reflow_to**：**待cg词表核验**（mem_1798040984497_c0ffe5）；仓库侧补充落点：`check_carrier_kernel + scripts/carrier_kernel.py`
- **理由**：本条核心增量（manifest 驱动统一体检＋门禁消费）的实存载体＝carrier_kernel.py（实存）＋check_carrier_kernel 判据（实存·R447 门禁消费·desc 实核）。候选③由 M-281 实现（见下条）·不重复落地。
- **置信度**：高（仓库侧）；cg 侧待核验
- **是否宜落地**：是（仓库侧）；cg 侧待核验

### M-281（R427·判据消解：对账偏差腿代理认知地位）【待cg词表核验】
- **认知摘要**：round_alignment reconcile 将「缺口>0 判 debt」为类别错误（两独立计数器之差只是覆盖缺口/欠账上界非欠账本身）；修复＝debt→lag＋note 诚实框定「上界」＋selftest 判别案 5b；偏差腿纪律入 reconciliation-triangle-v1 模式层。
- **现 reflow_to**：「cg contextual 节点 mem_1798074169754_6cf6ef（…问题侧 mem_1798073624765_5420cf）；下一轮候选——①真欠账测量②proxy-status-v1③其他对账实例…」——cg mem_ 不可识别。
- **提议 reflow_to**：**待cg词表核验**（mem_1798074169754_6cf6ef 及问题侧节点）；仓库侧补充落点：`check_round_alignment + scripts/round_alignment.py`
- **理由**：修复后语义的实存载体＝round_alignment.py（实核「lag/上界」符号在场）＋check_round_alignment 判据（实存·desc 实核已为修复后语义「偏差>0 报登记滞后（欠账上界，非必欠账）」）。
- **置信度**：高（仓库侧）；cg 侧待核验
- **是否宜落地**：是（仓库侧）；cg 侧待核验

### D-258（R427·缺陷：新机制接入绕过既有元契约出口）
- **认知摘要**：R443–R447 新机制接入未消费既有元契约——覆盖矩阵异 schema 明细触发 R46 出口守卫硬红；6 条孤儿判据；D-257→N-98 误升 CORRECTS。根因＝产生层集成未消费元契约。
- **现 reflow_to**：「产生层三处修复＋双根字节回流（备份…）；正规入口重跑 negderived --scan / specimens --run / cognition_topology --build」——备份路径与入口名均非可识别 token 形态。
- **提议 reflow_to**：`scripts/cognition_gate.py#check_carrier_kernel + scripts/cognition_topology.py#_relation_type + scripts/registry.py`
- **理由**：条目自述「产生层三处修复」全部实存——①cognition_gate.py check_carrier_kernel 改 R46 四元组（判据键实存于 .criteria-index.json）；②cognition_topology.py `_relation_type` 语境排除（`def _relation_type`/`_unquoted` 实核在场）；③registry.py `def add_criterion` 唯一写入口实核在场（补登 6 判据之处）。备份件（.bak-spiral-*）为回退证据非消费落点·不入提议。
- **置信度**：高
- **是否宜落地**：是

### C-369（R427·自动体检语义审视结论与诚实边界）
- **认知摘要**：observe 7 条候选逐条独立证伪——RV-M1  receipt FAIL 证实为真缺口；RV-M4 fam:MM-16 孤儿为「零成员族节点有意无边」有意表示（R357 D-239/C-318 判例）；RV-T1 D-257→N-98 经原文证伪并回流产生层。
- **现 reflow_to**：「机械审视候选→宿主语义证伪→产生层修复→正规入口派生重建→重跑 observe 对齐收据…」——纯过程记叙·零可识别 token。
- **提议 reflow_to**：`scripts/cognition_topology.py#_relation_type`
- **理由**：本条最硬结论（RV-T1：D-257→N-98 系引用语境非自述修正·「N-98 同族原则」证伪）条目自述「证伪并回流产生层」——其产生层落点＝cognition_topology.py `_relation_type` 的 `_unquoted` 语境排除（M-282 产生层修复·符号实核在场·D-259 条目追认「M-282 已在产生层 _relation_type 以 _unquoted 排除」）。诚实边界：本条为 C 类审视记录·若严格从类属论可标「不宜独立落地」（结论经 D-258/R-406/D-259 同族条目消费）；此处取条目自述的消费链为落点·置信度降为中。
- **置信度**：中
- **是否宜落地**：是（弱-中·经消费链）；标为审视记录亦可

### R-406（R427·失败回流：新机制接入绕过元契约）
- **认知摘要**：失败回流三处修复——①cognition_gate.py#check_carrier_kernel 改 R46 四元组；②cognition_topology.py#_relation_type 语境排除＋selftest S18；③registry.add_criterion 补登 6 判据（CT orphan/consumerless/stale→0/0/0）；双根字节一致·备份可回退。
- **现 reflow_to**：「产生层已落盘并双根同步；下一轮候选——把 R46/R160/R306 三条元契约收进新判据接入 SOP…」——落盘描述＋未来候选·零可识别 token。
- **提议 reflow_to**：`scripts/cognition_gate.py#check_carrier_kernel + scripts/cognition_topology.py#_relation_type + scripts/registry.py`
- **理由**：与 D-258 同族同源（D-258 记缺陷·R-406 记修复回流）——三处修复载体全实存（核验同上条）。候选「三元契约收进新判据接入 SOP」为未来动作·无当前产物·不硬凑。
- **置信度**：高
- **是否宜落地**：是

### M-283（R428·矛盾深度消解与SOP抽取——五步法）【待cg词表核验】
- **认知摘要**：多智能体审计 6 对账脚本偏差腿纪律＋root 收口非实例修复（say_do_alignment/skeleton_reconciliation/carrier_kernel/budget_action 四脚本修复·两脚本净负结论诚实记录）；五步法（第一性诊断→类别错误定位→非实例修复→判别案锚定→声明同步）登记为 contradiction-dissolution-sop-v1 模式。
- **现 reflow_to**：「cg contextual 节点 mem_1798075783310_3528d1（矛盾消融五步法…）；下一轮候选——①proxy-status-v1②collision_scan/gap_probe 共用③真欠账测量…」——cg mem_ 不可识别。
- **提议 reflow_to**：**待cg词表核验**（mem_1798075783310_3528d1）；仓库侧补充落点：`archive/governance/carrier-manifest.json + scripts/say_do_alignment.py`
- **理由**：五步法 SOP 的模式登记处＝carrier-manifest.json（实核 contradiction-dissolution-sop-v1 在场·consumer 绑定 say_do_alignment.py --selftest 防死骨架）；四脚本修复载体全实存（say_do_alignment.py/skeleton_reconciliation.py/carrier_kernel.py/budget_action.py 逐一 exists 核验）。
- **置信度**：高（仓库侧）；cg 侧待核验
- **是否宜落地**：是（仓库侧）；cg 侧待核验

### M-284（R450·生长拓扑SOP化）【待cg词表核验】
- **认知摘要**：认知是生长出来的拓扑（六类关系量纲·拓扑先后）；references/120 统一 SOP 收束两指令＋五套层模型降为粒度投影＋补齐纪律；协同范式＝联邦式多层网络（协同维度代码落地＝已设计待落地）；抽象格重建补齐拓扑（876→882 节点）。
- **现 reflow_to**：「cg contextual 节点 mem_1798076930214_951e03（生长拓扑 SOP…ACCEPT 无冲突）；下一轮候选——①协同维度落面B②118 升 active③生长即重建机制化…」——cg mem_ 不可识别。
- **提议 reflow_to**：**待cg词表核验**（mem_1798076930214_951e03）；仓库侧补充落点：`references/120 + archive/governance/carrier-manifest.json`
- **理由**：生长拓扑 SOP 的唯一收束文档＝references/120（实存·非 stub·§五协同设计/§八欠账/§九纵轴均在场）；护照模式 growth-topology-sop-v1 实核于 carrier-manifest.json 在场（consumer＝abstraction_lattice --check）。候选①②③分别由 M-285 处置（协同设计固化/面C/生长即重建）·不重复落地。
- **置信度**：高（仓库侧）；cg 侧待核验
- **是否宜落地**：是（仓库侧）；cg 侧待核验

### M-286（R452·自动体检：门禁 ERR 按产生载体归并为三族）
- **认知摘要**：35 ERR/28 WARN 按载体层归并三族（宿主授权边界族/派生视图陈旧族/检视载体缺位族）；归并判据量＝载体层归属×修复通道（非计数）；派生件可由源码重算·授权边界项不越权。
- **现 reflow_to**：「后续自动体检沿用载体族归并口径，先跑正规入口再判残留真错。」——面向未来轮次的口径声明·零可识别 token。
- **提议 reflow_to**：（无）
- **理由**：**不宜落地**——本条为体检轮记叙＋对未来轮次的口径声明（C/M 类中属叙事性最强者），无当前实存产生层产物消费「载体族归并口径」这一命题；其所名正规入口（negderived --scan/specimens --run/cognition_topology --build）是修复通道而非本口径的承载者，硬指即凑数。若未来须机制化（如体检收据登记归并族），需新建「体检归并口径」承载（需新建·当前不建议）。
- **置信度**：高（对「不宜落地」判断本身）
- **是否宜落地**：否（记叙/口径叙事·无当前消费点）

### D-259（R452·自动体检：孤儿与假语义边消融）
- **认知摘要**：RV-M4 fam:MM-16 孤儿按判例消融（零成员族节点有意无边·不凑图造边）；RV-T1 D-257→N-98 假边经 cognition_topology.py --build 重建消失（候选 3→2）；缺陷载体＝旧派生物理量（source_hash 落后）。
- **现 reflow_to**：「语义证伪结论回流派生链重建，不改派生图字节。」——过程描述·零可识别 token。
- **提议 reflow_to**：`scripts/cognition_topology.py#_relation_type`
- **理由**：修复算子＝按正规入口 cognition_topology.py --build 重算派生图（脚本实存）＋延续 M-282 产生层 `_relation_type` `_unquoted` 语境排除（符号实核在场）——消融的执行者与假边的产生层根治处均在 cognition_topology.py。派生图本体（.cognition-graph.json）为派生结果非消费落点。
- **置信度**：中高
- **是否宜落地**：是

### C-370（R452·自动体检：双根执行根读数量纲修正与镜像字节回流）
- **认知摘要**：镜像 ENG 根 16 ERR/51 WARN vs 权威 STATE 根 35 ERR/28 WARN——两者作用域不同·禁止跨根比数值；镜像 11 落后脚本按既有回执字节回流；G10_STATE_STALE 经机制自动派生非手改。
- **现 reflow_to**：「后续体检一律以 STATE 执行根为权威读数，镜像仅做字节同步。」——口径声明·零可识别 token。
- **提议 reflow_to**：（无）
- **理由**：**不宜独立落地**——本条为双根读数的口径纠正叙事（C 类记录），其命题「STATE 执行根为权威读数」属执行根声明纪律·与 M-272 母规则同族且已由 M-272 落点（check_scope_split/spiral_run.py#_exec_root）机制化承载，无需也不应重复落地；镜像字节同步属一次性动作（已落盘·备份在 .workbuddy/）。若未来要独立机制化「体检读数根声明」需新建判据（需新建·当前不建议）。
- **置信度**：高（对「不宜落地」判断本身）
- **是否宜落地**：否（口径叙事·纪律已由 M-272 落点承载）

### R-407（R452·失败回流：SP-RA-DUP 门禁假回退收敛层破裂）
- **认知摘要**：门禁「回归集失败：SP-RA-DUP」系 .specimens-state.json 状态陈旧（src_hash 落后）触发·非判据回退；按正规入口 specimens.py --run 实测 26/26 PASS（SP-RA-DUP 命中/exit=1）·状态文件 src_hash 更新；不改产生层判据、不手改状态文件。
- **现 reflow_to**：「派生链重建后重开全量门禁收据，不预称全绿。」——过程描述·零可识别 token。
- **提议 reflow_to**：`scripts/specimens.py + archive/.specimens-state.json`
- **理由**：修复算子的两载体全实存——正规入口 specimens.py（实存·--run 重放回归集之处）；收敛层收据 .specimens-state.json（实存·src_hash 更新即本条修复产物·arch token 可解析）。「不预称全绿」之诚实纪律由 check_specimens 判据族承载（判据实存·不另列）。
- **置信度**：高
- **是否宜落地**：是

---

