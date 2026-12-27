# 修复轨迹证据索引（repair-history · R482）

> 配套 `references/126-R482-修复轨迹史.md` 的证据索引：本卷引用的 growth-ledger 条目号逐条对照。行格式：条目号 | 轮次 | 类 | 摘要 | 模式族 | 落点/载体。台账为真值源，本表仅汇拢，不另立真值。
> 类：N=新增 M=归并 D=裁定 C=修正 R=失败回流。模式族：①易变输出破对账 ②锚定非位置 ③不动点兜动态输入 ④非实例修复 ⑤捕获缺口。

## 一、条目对照表

| 条目号 | 轮次 | 类 | 摘要 | 族 | 落点/载体 |
|---|---|---|---|---|---|
| N-01..N-04 | R1–R10 | N | 元认知 M1–M7+门禁 G1–G6、signoffs 外环、门禁维度对照表、五类台账机制 | — | SKILL.md / docs/signoffs/ / growth-ledger.md |
| M-01/M-02 | R10 | M | 回流类认知归并为 P 类单一指针；双触发节奏归并 | — | growth-ledger.md |
| D-01..D-03 | R5–R9 | D | 域错配/状态轴错位/「自动回流 vs 不自计时」域混用裁定（X6） | — | contradictions.md / cognition_gate.py |
| C-01..C-04 | R5–R10 | C | TIMEOUT 终态修正、否决登记正名、D1 验收口径规格修正 | — | SRS v0.3→v0.4 / 23 §9 |
| R-01..R-04 | R5–R10 | R | 无签收标可交付→外环；签收位寄生派生→产生层外置；门禁只查存在→补 [G] 段；规格矛盾回流 SRS | ④ | docs/signoffs/ / _adjudicate_baseline.py |
| N-371 | R71 | N | 题注空行致表格残留——转换器空行鲁棒＋残留 0 机检立场 | — | archive/2026-11-27-R71 档 |
| N-372 | R73 | N | 素材池口径错层——口径厘清后合法率 87.5% | — | archive/2026-11-27-R73 档 |
| N-82/C-94/R-84 | R145 | N/C/R | 六族机制重切；符号多义根因；修正落机制组织方式不堆实例 | ④ | growth-ledger / references 25–42 |
| N-83/C-95/R-85 | R146 | N/C/R | 最小问题原子 J=⟨S,O,R,V⟩；未走向有序 5 根因；原子/算子分层 | ④⑤ | growth-ledger；harvest 460 条实测 |
| N-114/C-119/C-120/C-121 | R165 | N/C | 载荷解析层唯一化；内容/形态判据分读；守卫改「迁后可解析」；共享一把尺子 | ② | scripts/payload.py |
| R-106/R-107 | R165 | R | A6 出口冻结第二次发作；新代码 root/"SKILL.md" 4 处→paths.eng() | ② | sink_skill_payload.classify / payload.py |
| N-115/N-116/M-79/C-122..C-125/R-108..R-110 | R166 | N/M/C/R | MCP 单端口（状态根是参数不猜 home）；射程在场依赖识别缺口 9→0 | ②⑤ | scripts/mcp_server.py / scope_check |
| R-112/C-126/N-117/M-80 | R167 | R/C/N/M | 时间判据相对化 max(180s,4×冷跑基线)；缓存键含全维度＋常量表迭代到不动点；尺子自证含反事实；尺子≠载体 | ①③ | specimens.py / write_points / formclass |
| （R168 节）C-376 | R168 | C | 五态归因 fail-closed；裁定对象是映射不是实例（原号 C-127 被 R169 占用，另发新号） | ④ | references/44 / scripts/registry.py |
| N-118..N-124/M-81/C-127/C-128/R-113/R-114 | R169 | N/M/C/R | 身份从「位置/文件名」改为「声明了什么」；冷存指针三形态；守恒按字节 | ②④ | rotate_archive / archive_lookup / .rotate-policy.json |
| N-125/N-126/N-128/C-129/C-130/C-131/R-115/R-116/R-117 | R170 | N/C/R | 裁定收据；A0 七例注册表；ENGINE_ROOT 单一真相源；VD 行不回显当前裁定；hook 零 spawn；STALE 首报次静默；引擎资产不得 root 拼 | ①② | verdict.py / .adjudication-receipts.json / verdict_selfcheck.py |
| N-146/N-150/M-85/R-123 | R175 | N/M/R | 机制存在≠机制运行；报告层动作回读它的层；报告层动作属读的层不属写的层 | ⑤ | report_ledger / cognition_ledger / audit_log |
| N-153 | R177 | N | H6 认知性分拣（考卷→认知性判据） | ⑤ | harvest.py |
| N-157 | R178 | N | H5 分类器棘轮＋family 回填 | ⑤ | harvest.py |
| N-167/D-79 | R181 | N/D | 跨轮 motif 挖掘升为独立判据；裁定登记 | ⑤ | motif 机制 |
| C-147 | R182 | C | 归属裁定修正 | ⑤ | harvest/landing |
| N-171 | R183 | N | motif_mine 跨轮反复出现的模式 | ⑤ | motif_mine |
| N-199/D-108/C-181 | R213 | N/D/C | 「异常被吞」与「缺陷从视野消失」是两个量，缺留痕才构成后者；错误路径返回体同构；不得塞字符串刷绿 | ⑤④ | cognition_gate._swallow_trace |
| N-273/M-192/D-180/C-254/R-263 | R288 | N/M/D/C/R | specimens 增量（受影响=criterion 文件∪import 模块）；迁移律「重跑循环=粒度全量」；SELF_OUTPUTS 漏 10→check_self_outputs；动态 _mod 可能漏（诚实记债） | ③⑤ | specimens.py / verdict.SELF_OUTPUTS / port_audit |
| N-329/M-246/D-230/C-309/R-320 | R350 | N/M/D/C/R | 时延第一性修复（路径少一级→115s→3.6s，32×）；遍历范围须断言对象类目；观测面要能被下一轮看见 | ① | history_scope.py / cognition_gate.py |
| D-232（补记） | R350 补记 | D | IDEMPOTENT 三根因；「自产写回是幂等的敌人」——每跑必变者归 snapshot 不归 payload | ① | redact.py / verdict.py / budget_governor.py |
| N-333/M-249/M-250/M-251 | R353 | N/M | 按需回归＋三元机制落账；成本守恒；调度 SOP；缓存键含源内容哈希 | ①③ | references/74 / specimens.py --if-stale |
| C-346/R-356 | R384 | C/R | 自动轮转超时半提交；IDEMPOTENT 假失败（.pyc 入样本）——判据依赖调用环境即不稳定判据；「看得见≠进计划」 | ①⑤ | budget_governor / specimens / remaining_work |
| C-347/R-357 | R385 | C/R | 900s 自动轮转验证；「内部治理 LOOP 活跃，外部价值 LOOP 未闭合」 | ⑤ | self_health coupling / active_cognition_loop |
| C-348/R-358 | R386 | C/R | PIL 实践入口：intake→deliver→decide；cognition_ref 须台账已存在编号；reuse_refs 不存在即拒 | ⑤ | scripts/practice_loop.py / archive/.practice-intake.json |
| C-349/R-385 | R387 | C/R | 表述对齐＋PIL 元机制补齐＋remaining_work 状态机 | ⑤ | practice_loop / remaining_work |
| C-350/R-386 | R388 | C/R | 耦合量具纠偏；PIL project 与跨轮复用 | ⑤ | coupling profile / practice_loop |
| C-351/R-387 | R389 | C/R | reference 生命周期审视；「可检索≠被使用」；冷存只进不出 | ⑤ | ref_lifecycle / access log |
| C-360/R-397（R399） | R398–R399 | C/R | manifest 内核同构辨析；growth 迁移诚实不假绿→breadth1.00/depth0.833 | ④⑤ | carrier-manifest.json / pattern_governance.py |
| C-362/R-398 | R400 | C/R | 到期债排程 SOP 重构：错峰 reschedule 不假 keep；修排程优于逐条复审 | ④ | carrier_lifecycle.py / ref_lifecycle.py --stagger-overdue |
| C-363/R-399 | R401 | C/R | 飞轮 reuse_gain 空集口径（分母空集误判→存量 gate 复用率） | ④ | flywheel.py |
| C-364/R-400 | R402 | C/R | IDEMPOTENT 自指消除（journey _src_hash 含 gate-verdict）；SELF_OUTPUTS 扩面 | ① | journey / verdict.SELF_OUTPUTS |
| R-402/C-365/R-401 | R405–R406 | R/C/R | 补正回流；自动推进收尾 0 warning | ④ | ledger / PR 补齐 |
| N-355/M-276/D-255/C-366/R-404 | R407 | N/M/D/C/R | 单点体检≠闭环（gate PASS 而 spiral 4 err）；双根差集取证；拓扑断链产生层修复 | ④⑤ | spiral_run / topology / absorption-audit |
| N-356..N-361 | R411–R415 | N | 吸收审计 L0–L5；growth_verification G1–G6 可证伪假设；元认知消费者闭环（consumer 从 method 派生） | ⑤ | absorption_audit / growth_verification.py |
| N-362 | R418 | N | 轮次记账分叉三点修复：ITEM_ROUND 正则失配→自动补标题停摆 R326、state.json 停 R408、门禁全绿不察 | ⑤ | ledger_append.py / gap_probe G10 |
| N-363 | R419 | N | 证据分等 mechanism\|practice\|external；F1 未分等/F2 证伪零兑现/F3 实践信号不回流；存量诚实归等 | ⑤ | growth_verification evidence_grade |
| N-364 | R420 | N | 实践级印证首次消费（5 条升 practice，反通胀）；Apache-2.0 | ⑤ | growth_verification adjudicate |
| C-368/M-278 | R424 | C/M | GV 二次升等；骨架对账律：登账锚=编号线、消费锚=工作轮线；cognition↔script 双向对账 | ②⑤ | say_do_alignment / skeleton_reconciliation |
| M-279/N-365/D-257 | R425 | M/N/D | 元骨架抽象格（判据→族→格→载体）；链锚防漂移 | ② | abstraction_lattice_meta.json |
| M-280 | R426 | M | manifest 驱动内核，gate 第一个消费者 | — | manifest / cognition_gate |
| M-281/N-367/M-282/D-258/C-369/R-406 | R427 | M/N/D/C/R | 判据消解债→lag（「缺口=0」是假绿）；自动归并是静默降格；矛盾消融五步法 | ③④ | round_alignment.py / cognition_gate:7324 |
| M-283 | R428 | M | 矛盾消融五步法 SOP 化；偏差腿纪律跨实例同构 | ④ | say_do_alignment / skeleton_reconciliation / carrier_kernel / budget_action |
| M-284 | R450 | M | 生长拓扑 SOP；抽象格 876→882 节点（生长即重建） | ③ | references/120 / abstraction_lattice.py |
| M-285 | R451 | M | 三候选收束：--if-stale 重建决策与文件重写解耦；纯派生件 stale 即重算 | ③ | abstraction_lattice.py --if-stale |
| M-286/D-259/C-370/R-407/M-287 | R452 | M/D/C/R/N | 自动归并静默降格；陈旧快照根因=build 不自动执行；规范入口复算＋新鲜度 WARN；回流三态 WARN | ③④ | cognition_topology --build / reflow_transport 接线 |
| M-288 | R453 | M | 横纵轴贯通度量＋格搜索原语（非实例·产生层修复） | ④ | abstraction_lattice |
| M-305 | R460 | M | 落真 CONTAIN 治理边；topdown_guidance 0.611→1.0；最弱维 0.667 如实保留 | ④ | abstraction_lattice._r460_consumer_nodes |
| C-377 | R461 | C | 诚实闸门立场：双路源猎皆否宁报无不伪造（数据面结论后被 R462 部分推翻） | ④ | archive/cold/120-R461 |
| M-306 | R462 | M | derived_by 归因链断裂：15 缺口轮五面证据俱全；旧判误因正则漏配 ### 标题；4 条重归因 | ④⑤ | .criteria-index.json |
| M-298 | R463 | M | 出身伪戳清除（改源不改派生，28 伪戳→null）＋台账引用挖掘 18 DEPEND 边 | ④ | criteria_sv.py:278 停写 / abstraction_lattice |
| M-307 | R464 | M | 编号两线分叉根因修（取号器正则）＋11 轮幂等补录；三机制落地 | ④ | absorption_depth / cognitive_preflight / reflow_guard / alloc_round |
| C-371 | R467 | C | 真验证链：reflow_to 代理被证伪（漏真＋虚真）；「验证而非声明」律 | ⑤ | references/122 / reuse_engagement.py |
| C-372 | R468 | C | 真回流成熟度五级；死回流 33.3%；absorption 经 cognitions 映射消费 GV | ⑤ | absorption_depth.py |
| C-373 | R469 | C | reflow_transport 死骨架接线＋practice_reflow 双通道；reflowed 40.3%→58.5% | ⑤ | reflow_transport.py --sync / practice_reflow.py |
| C-374 | R470 | C | engagement 消费 GV；消费三通道同源并计；true_absorption_rate 1.1% 诚实基线 | ⑤ | absorption_engagement.py |
| N-369 | R471 | N | record-exempt：回流发生但未记录是普遍现象；--sync 一次性不保证后续 | ⑤ | practice_reflow / loop_closure.py |
| N-370 | R472 | N | loop_closure --recompute --apply 回填 practice_ledger（absorbed 29→32） | ⑤ | loop_closure.py |
| M-299..M-303 | R474 | M | BM3 覆写式补正＋check_anchor_format fail-closed；自反闭环三态审计；「实践记录→台账→脚本」链路从未打通=1025 STUCK 根因；DECISION 饥饿 | ④⑤ | ledger_append / reflexivity_closure / practice_reflow / active_cognition_loop |
| 声明补正 C-349/C-350/C-355 | R476 | 补正 | 回流落点补齐（原条目正文不动） | ⑤ | practice_loop / ref_lifecycle 等 |
| 声明补正 N-279/M-280 | R477 | 补正 | 账实对齐 | ⑤ | archive/.dsh-status.json 等 |
| 声明补正 M-281/M-283/M-284 | R478 | 补正 | 账实对齐（可核文件落点登记） | ⑤ | scripts 四件 / references/120 |
| 声明补正 N-282/M-201 | R479 | 补正 | 安装状态全链路核查；mcp-calls per-cwd 迁移律 | ⑤ | archive/.dsh-status.json |
| 声明补正 D-165 | R480 | 补正 | 否决须带可复算依据＋防滥用（空拒/虚假依据/高重叠误否决判红） | — | landing_link.py:304 |
| 声明补正 C-348/C-352..C-364（12 条） | R481 | 补正 | 复用层攻坚：落点磁盘实存逐一核验后如实补正 | ⑤ | practice_loop / ref_lifecycle / carrier_lifecycle / pattern_governance / flywheel / journey_review |
| C-378 | R480 | C | 真吸收率分母口径：误锁严式锚点子集→全集 population | ⑤ | 吸收率分母口径 |
| C-379 | R480 | C | 级联刷新幂等收敛：拓扑序全刷＋不动点迭代；PYTHONHASHSEED=0/src_hash 闸门/paths.eng 锚定 | ①②③ | refresh_all.py（新建）/ history_scope.py |
| R-408 | R167 | R | 时间判据预算相对化补登（诚实边界：旧号 R-112 系幻影号） | ① | specimens.py |

## 二、编号占撞与幻影号登记（台账已录事实）

- C-127/R-113/N-118 同时出现于 R168 与 R169 两节标题；R169 正文正式占用（N-118=容量分层、C-127=cold_blocks 身份单值）；R168 的五态归因裁定另发 C-376 补登（C-376 诚实边界明载「旧号 C-127 已被 R169 正式占用…本条避撞另发新号」）。
- R-112（R167 正文出现）被 R-408 诚实边界记为「纯幻影（仅轮内出现·无正式条目）」，时间判据相对化认知另发 R-408 补登。
- C-377（R461）诚实边界明载：其「真无数据」数据面结论后被 R462 推翻，本条仅登记诚实闸门立场本身、不作终局数据认知。
- 工作轮线（R423/R424/R449/R450…）与台账轮线（R424/R425/R427…）两线并行（M-278 骨架对账律），条目号与实际工作轮存在系统性偏移；本索引以台账条目号为锚。

## 三、未逐条展开的轮次段（诚实标注）

R11–R41（原文迁日志轮转，台账留指针）、R92–R113（标题级引用）、R177–R183（标题＋个别正文）、R224–R250（标题级＋C-368 转证）、R266–R287（标题级）、R328–R341（标题级）、R355–R383（标题级＋R384–R389 正文）。上述段落未作条目级展开，兴替叙事依标题、交叉引用与相邻正文组织。