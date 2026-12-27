---
name: software-engineering-cognition
version: 0.2.0
description: 软件开发认知与工程产物闭环审计。当用户提到「软件开发认知、工程产物判据、需求闭环、多智能体协作审计、判据物理量对齐、自动闭环、根因回流、派生层手改、契约一致性、过程产物门禁、fail-closed、判据三件套、反馈回流产生层」，或同一软件缺陷跨模块反复出现、门禁全绿却交付不合格、多个智能体并行时职责越界时使用；也用于把其他域（游戏/叙事、投标、内容生产）的实践认知迁入并检索（跨域实践认知迁移、旧认知资产归档、按项目域查历史条目）。把跨产品实测与系统审视形成的元认知迁移到软件开发域，提供元认知七条、软件开发四步闭环、过程产物门禁六条、非法反向边检测与递归检视。
agent_created: true
---

# 软件开发认知：工程产物闭环与多智能体协作纠偏

> **身份摘要（R189）**：本目录在宿主（WorkBuddy/Claude Code/OpenCode）语义上**就是一个 skill**（编译/装载单元），但本体是**认知底座契约 E1–E5 的一个装载形态**，不是完成具体任务的普通技能。两层同时为真：不因在 `skills/` 下就当成普通 skill，也不因是"认知插件"就否认宿主按 skill 装载。机制本体（essence）＝E1 渐进披露 / E2 实践闭环 / E3 认知治理 / E4 诚实验证 / E5 自我感知；形态（form）＝本 skill 目录，可适配宿主；内容（content）＝项目实践认知，不预置。唯一显式源 `archive/.essence-contract.json`（config，人写禁程序改）；8 月 `cognition-bootstrap`/`practice-cognition` 的机制已登记映射吸收。体检 `python scripts/essence_contract.py --audit`。承载语义真伪属 META/MANUAL，不由此摘要自证。
> 完整内容见 `references/44-SKILL载荷下沉存档.md`#身份与底座契约（R14-C 层级迁移外置，内容未改；A3 出口 · 2026-12-10 09:16）。

> 完整内容见 `references/44-SKILL载荷下沉存档.md`#元认知七条（R14-C 层级迁移外置，内容未改；A3 出口 · 2026-12-10 16:53）。

## 过程产物门禁六条（映射到本轮 I7）

报告 I7 指出：原判据只针对标书文稿，缺「追踪矩阵完整性 / API 契约一致性 / 数据库迁移正确性」。六条把判据扩展到工程产物。

<!-- GEN:gates BEGIN 由 scripts/skill_gen.py 从 archive/.gate-spec.json 渲染；禁手改，改 spec 后跑 skill_gen.py -->
| # | 门禁 | 判什么（压缩态，详情见 spec） |
|---|---|---|
| G1 | **契约一致性** | 生产/消费两侧 schema·字段名·错误码·幂等键对账 |
| G2 | **迁移检查** | 迁移可逆；枚举与数据字典一致；主/外键·乐观锁·软删·审计齐 |
| G3 | **追踪矩阵** | G→FR→实体→接口→用例 双向全量；判据列不得删 |
| G4 | **判据三件套** | 每条判据带代理跳数/基线频率/失效条件；合法率>50% 否决 |
| G5 | **构建签名** | 产物签名·依赖锁定·可复现构建；模板与实例不互相覆盖 |
| G6 | **fail-closed** | CI 失败不标绿；异常降级为待判而非通过；空规则不算已启用 |
<!-- GEN:gates END -->

> **判据输入＝`archive/.gate-spec.json`**（单一真相源，本表由它渲染）。每条的消费强度按 `active`（执行器符号可解析）/ `delegated`（委托目标+锚点可解析）/ `declared_only`（仅声明）三态判：**仅声明者报 UNPROVEN，不得计入通过**——存在性不是结构完整性。
> **G0 存在性前置**：该类工程产物在本项目不存在（如无数据库）时，留「已判不存在」的阻断记录，不为跑门禁而假设前提成立。

---

> 完整内容见 `references/44-SKILL载荷下沉存档.md`#记忆触发纪律（R14-C 层级迁移外置，内容未改；A3 出口 · 2026-12-25 15:35）。

### 认知→SOP 指针索引（复用接线层 · Wave 2）

> 每行＝一条认知的 reflow 落点。读到此节命中相关主题时，顺指针加载 SOP 并复用该认知（2026-12-26 · w2-landing 方案 · root 执行）。

- C-326 五层闭环栈（L0-L4）实测判定 → references/84-认知闭环与机制协调元认知审计.md + references/74-调度与成本SOP.md
- C-327 判据 consumer 标签（M4-M11）与 method_by → references/85-R366元认知消费者闭环与L4语义反馈图.md
- C-329 R368 复用规程（显式复用编号/第二观测面/复用非疗效） → references/87-R368复用SOP补强与v0.1.13新版本发布评估.md + references/74-调度与成本SOP.md
- C-371 真验证链固化（五段闭环·C-351 模板） → references/122-R467-真验证链闭环SOP.md
- C-372 真回流成熟度五级模型（M0-M4 实测读数） → references/122-R467-真验证链闭环SOP.md
- C-373 absorption 覆盖修复（ENTRY_RE 容忍列表前缀） → references/122-R467-真验证链闭环SOP.md
- C-374 engagement-GV 接环（真吸收评价原） → references/122-R467-真验证链闭环SOP.md
- C-376 五态归因（归因状态显式声明） → references/44-SKILL载荷下沉存档.md
- D-238 删不彻底的阈值（四处） → references/74-调度与成本SOP.md + references/75-认知网络骨干与语义梳理.md
- D-239 跨层/性能结构性缺陷（四处） → references/74-调度与成本SOP.md + references/75-认知网络骨干与语义梳理.md + references/76-四层图与语义债第一性治理.md
- D-240 产生层设计缺陷（AST 共享深度不足） → references/76-四层图与语义债第一性治理.md + references/77-认知插件设计缺陷补齐与R358收口.md + references/74-调度与成本SOP.md
- D-241 R358 AST 深度不足（scope_check 内层重复） → references/78-R359深度清偿记录.md + references/77-认知插件设计缺陷补齐与R358收口.md
- D-242 budget_governor 机制未闭环（不在 ACL） → references/79-R360机制闭环与量纲纠偏.md + references/77-认知插件设计缺陷补齐与R358收口.md
- D-243 性能实测凭证层缺失（cProfile 收据未入册） → references/80-R361实测收据与闭环补强.md + references/79-R360机制闭环与量纲纠偏.md
- D-247 设计闭环缺口（L3 无 consumer 四处） → references/74-调度与成本SOP.md + references/84-认知闭环与机制协调元认知审计.md
- D-248 R365 审计闭环缺口（meta_hungry 无 consumer） → references/85-R366元认知消费者闭环与L4语义反馈图.md + references/84-认知闭环与机制协调元认知审计.md
- D-249 L1 复用观测缺口（cross-round 边缺失） → references/86-R367闭环复用实测与协调审计后续.md + references/74-调度与成本SOP.md
- D-250 R367 证据链缺口＋发布评估未结 → references/87-R368复用SOP补强与v0.1.13新版本发布评估.md + references/74-调度与成本SOP.md
- M-261 欠账三种量（布局位置非字节存在） → references/74-调度与成本SOP.md + references/81-R362剩余欠账清偿与多智能体审计.md
- M-264 闭环五段（Trigger→Actuator→Observable→Decision→Termination） → references/74-调度与成本SOP.md + references/84-认知闭环与机制协调元认知审计.md
- M-267 发布前四要素（版本可区分/构建可追溯/包源一致/零私存泄漏） → references/87-R368复用SOP补强与v0.1.13新版本发布评估.md + references/74-调度与成本SOP.md
- M-268 发布闭环三量（功能质量/发布流程/在线可用性） → references/88-R369-v0.2.0发布回执.md + references/74-调度与成本SOP.md
- N-311 深度吸收推进机制（D1-D5 真落地＋savepoint） → references/70-深度吸收推进机制与可回滚试错.md
- N-338 实测先量后改（GATE_TRACE 暖态 78.6s） → references/74-调度与成本SOP.md + references/76-四层图与语义债第一性治理.md
- N-339 R357 欠账四类推进（ast.walk 483 万次收敛） → references/74-调度与成本SOP.md
- N-346 审计结论@quote R365（L0 强/L3 弱） → references/74-调度与成本SOP.md + references/84-认知闭环与机制协调元认知审计.md
- N-347 L3 meta_hungry7 consumer 归因（按实际守护行为） → references/85-R366元认知消费者闭环与L4语义反馈图.md
- N-349 跨轮复用 0／R368 可执行规程（R1-R3） → references/74-调度与成本SOP.md + references/87-R368复用SOP补强与v0.1.13新版本发布评估.md
- N-356 认知留痕收口（L1-2）／理论对照同构 → references/118-R411-实践抽象控制论收束体系对照映射.md
- N-357 判别式机制化（68 律逐项复核） → references/118-R411-实践抽象控制论收束体系对照映射.md
- N-370 验证链登记机制（逐认知端到端可见） → references/122-R467-真验证链闭环SOP.md

### 孤儿文档索引（加载链接线 · Wave 2）

> 下列 SOP 文档零引用链（或仅弱引用）——索引进加载面，使认知可经文档被检索复用（2026-12-26）。

- references/78-R359深度清偿记录.md — R359 深度清偿（astindex 缓存/scope_check subtree 收敛）；落点：C-320／N-340
- references/80-R361实测收据与闭环补强.md — R361 实测收据入册与闭环补强；落点：C-322／N-342
- references/81-R362剩余欠账清偿与多智能体审计.md — R362 剩余欠账清偿与多智能体审计；落点：D-244／C-323／N-343
- references/82-R363执行收据冷热分层与archive净增产生层修复.md — R363 执行收据热/冷分层；落点：D-245／C-324／N-344
- references/83-R364WARN第一性消融.md — R364 WARN 第一性消融；落点：C-325／D-246／M-263／N-345
- references/86-R367闭环复用实测与协调审计后续.md — R367 闭环复用实测与协调审计后续；落点：C-328／N-348
- references/88-R369-v0.2.0发布回执.md — R369 v0.2.0 发布回执；落点：C-330／D-251／N-350
- references/89-R370观测与归因WARN收束.md — R370 观测/归因 WARN 收束；落点：C-331／D-252／M-269／N-351
- references/90-R371策略A落地与自动成长飞轮设计.md — R371 策略A落地与自动成长飞轮；落点：C-332／N-352
- references/91-R372推荐处置落地与阈值证据表.md — R372 推荐处置落地与阈值证据表；落点：M-271／N-353
- references/93-R373-P5试点落地：方向、判断案卷、总情简报与注意力编排.md — R373 P5 试点落地；落点：C-334（注②）
