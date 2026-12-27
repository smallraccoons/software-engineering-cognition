# R485 · 10 个 C 键「increment 待建律」只读取证分析

> 任务：对 H7 裁定「increment 待建律、留 pending」的 10 个 C 键（C29/C59/C62/C64/C65/C66/C67/C68/C69/C70）逐键判定 (a) 可建律 (b) 与既有律冗余 (c) 难机械化/模糊。
> 红线遵守：只读；本报告是唯一写入文件；不做治理决策；每判断引原文，不确定标「存疑」。
> 数据源（均已实读）：`archive/governance/redemption-plan-R39.json`、`archive/.game-migration-map.json`、`archive/.redemption-map.json`、`references/28-通用认知律.md`、`references/44-SKILL载荷下沉存档.md`、`scripts/cognition_gate.py`、`scripts/specimens.py`、`archive/.rules.json`、`archive/.law-cultivation-map.json`、`archive/governance/cognitive-alignment-disposition-R45.json`。

## 0. 总览

| 键 | 律名 | locus（migration-map） | R45 处置态 | 判定 |
|---|---|---|---|---|
| C59 | 元门禁自验律 | undecidable | pending_narrow_question | **已建成（样板）**，非待建；建律轮次归属三源不一致（见 §1） |
| C62 | 派生缓存回滚律 | ledger | pending_narrow_question | **(b) 冗余**于 M-05；src_hash 机制已逐点承载（已核实） |
| C67 | 规则数据化律 | undecidable | pending_narrow_question | **(a) 可建律**——机制已实存且被门禁强制，建律＝为名（C59 同型样板） |
| C29 | 交付四证律 | undecidable | pending_narrow_question | (c) 对象未定义于本插件 |
| C64 | 工具链膨胀律 | undecidable | pending_narrow_question | (c) 分子/分母未操作化 |
| C65 | 声明式量定义律 | mechanism | pending_coordinate_alias (j_incomplete:R,V) | (c) 域术语，无机械谓词 |
| C66 | 载体同构律 | undecidable | pending_narrow_question | (c) 语义判定，无机械检查 |
| C68 | 结构化覆盖率律 | undecidable | pending_coordinate_alias (j_incomplete:V) | (c) 对象未定义 |
| C69 | 定义缺失二分律 | undecidable | pending_narrow_question | (c) 二分须人工语义裁定 |
| C70 | 聚合歧义标注律 | mechanism | pending_narrow_question | (c) 增量部分无载体，对象未定义（存疑，见 §10） |

计数：(a) 可建律 = 1（C67）；(b) 冗余 = 1（C62）；(c) 难机械化/模糊 = 7；已建成样板 = 1（C59）。

---

## 1. C59 · 元门禁自验律 —— 已建成（样板），非待建

**定义原文**（redemption-plan-R39.json:15-21）：「元门禁自验律；判据量=守门层自身是否被独立验证（验证非激活文件不算验守门人）」。

**已建成证据**：
- 律文全文：`references/28-通用认知律.md:172-189`「## C59 · 元门禁自验律（The gate must verify itself）」，含抽象定义/作用域/可判否谓词/判否示例/失效条件/检测级别 E2/复判触发七段。
- 登记：`archive/.rules.json` R-RULE-19「元门禁自验律」status=implemented，impl=`cognition_gate.py#gate_selftest`；`archive/.law-cultivation-map.json:317-334` 同条，note=「R481 建律：C 键迁移 H-0553」。
- 承载机制实存：`scripts/cognition_gate.py:6429` `def gate_selftest()`（「门禁自身必须可判死……自证只测纯函数」），:6985 `return gate_selftest()` 接入 CLI。

**诚实标注（存疑）**：任务背景称「C59 已于 R45 建成」，但三处轮次归属互不一致：
1. R45 处置账 `cognitive-alignment-disposition-R45.json:1269-1279` 中 H-0553 状态为 `pending_narrow_question`（MANUAL 窄问队列），即 R45 当时尚未建律；
2. 律文与 cultivation-map 记「R481 建律」，但 `archive/governance/growth-ledger.md` 中 grep「R481」无实跑登记条目；
3. `.rules.json` 的 impl_by 写「law_cultivation:R41」。
结论：律已建成、承载干净（gate_selftest 真机制，非空挂名）可确认；「R45 建成」不能从台账确认，建律轮次以哪源为准须 root 裁定。此键从 pending 清单中除名时建议顺带核对台账一致性。

## 2. C62 · 派生缓存回滚律 —— (b) 冗余于 M-05（核实结论）

**定义原文**（redemption-plan-R39.json:23-29）：「判据量=修复后稍后复坏是否命中下游陈旧缓存；缓存键须含源内容哈希」。

**核实结论：背景初判成立——与 M-05 冗余，且 src_hash 机制已逐点承载。**

律层冗余：M-05「复述回权威源」（`references/28-通用认知律.md:82-91`：「一切从文档/日志复述而来的值……必须以权威源的最新实测为唯一依据，不得沿用上一文档或旧轮次段落」；`references/44:219-225` 软件域映射同文）。陈旧缓存＝复述值未回权威源的最新实测，同族。代码侧亦明示归属：`scripts/cognition_gate.py:3015` 注释「哈希由**生产者**（specimens.src_hash）提供，消费方不得另写一份（M-05）」。

机制层已承载（陈旧检查三处，均实读）：
- `scripts/specimens.py:231` `def src_hash(root)`（生产者口径唯一）；
- `scripts/cognition_gate.py:1454`（check_neg_forms：「EXIT=1 的触发条件只有一个：清单的 src_hash ≠ 现行源码哈希」，:1472 报错文案「红形态清单陈旧」）；
- `:1535` `if cached and cached.get("src_hash") != a["src_hash"]`（缓存失效）；
- `:3015-3022`（L3 回归集状态新鲜度：源哈希不符 ⇒ WARN「判据源已变而样本未复跑」）。

**诚实残余（不隐瞒）**：M-05 检测级别为 MANUAL，「gate 只查该条款在 L1 存在，不报已守」（references/28:90）；src_hash 检查是**逐缓存点**的实例化，不是对新派生缓存的通用强制。若 root 要收口，诚实选项是「并入 M-05 族＋登记残余缺口」，而非新建一条与 M-05 抢命中的律（R45 处置律归并先例：R-RULE-01 并入 R-RULE-10 的理由即「独立成律会与 R10 抢命中」，cognitive-alignment-disposition-R45.json:42-45）。

## 3. C67 · 规则数据化律 —— (a) 可建律（设计草图）

**定义原文**（redemption-plan-R39.json:55-61）：「结构相同仅规则不同时，规则是否外提为数据」。

**判定 (a)：机制已实存且被门禁强制，建律＝为既有机制命名**——与 C59 样板同型（律锚定真实承载机制）。

证据（规则即数据在本插件是现行纪律）：
- SKILL 文首门禁表注明「由 scripts/skill_gen.py 从 archive/.gate-spec.json 渲染；禁手改，改 spec 后跑 skill_gen.py」；
- `references/44:241`「声明位＝`.gate-spec.json`（general_layer），与 ref28 双向对账；本节是呈现位」；
- 漂移强制：`scripts/cognition_gate.py:1727-1743`「改 spec → 跑 skill_gen.py；改 SKILL → 回滚并改 spec」，派生层漂移判红（:1743「派生层漂移：……处置：改 spec 后跑 scripts/skill_gen.py」）；
- 同族纪律 M2「派生与创作显式分离，派生件不得手改」（references/44 §M2；.redemption-map.json fam:派生）。

**设计草图**（参照 C59 样板：律文七段＋impl 指向真实机制）：
- 律名：规则数据化律；抽象定义：结构相同、仅规则不同的重复体，规则须外提为数据（单一真相源），呈现位由生成器渲染且不得手改。
- 承载（impl）：`archive/.gate-spec.json`（单一真相源）＋ `scripts/skill_gen.py`（渲染器）＋ `cognition_gate.py:1727-1743` 派生层漂移检查（既有强制，零新代码）。
- 可判否谓词草拟：① 该规则是否存在唯一数据声明位？② 呈现文本是否由生成器渲染（含 GEN 标记）？③ 手改呈现位是否被漂移检查判红？任一答否即 ¬P。
- 检测级别：E2（漂移检查可机查；「结构相同仅规则不同」的识别须 MANUAL）。
- 诚实边界：漂移检查现仅覆盖 skill_gen 渲染这一处；「任何规则都应外提」的普适扫描不存在，律文射程须如实限定，不冒充已机制化（承 references/120:99「测量失败≠声明违规」纪律）。
- 程序约束：建律仍须走候选律管线（R45 next_action 口径：MANUAL 窄问＋累计≥3 独立复现才提候选律；R301 三阶段验证），本键在 R45 为 no_strong_hit，复现计数不足是建律的程序性前置，root 收口时须明示豁免或补足。

## 4. C29 · 交付四证律 —— (c) 难机械化/模糊

**定义原文**（redemption-plan-R39.json:7-13）：「交付物是否同时具备 索引/时序/同源/存活 四证；缺任一即红」；why_src 称「本插件的 PKA 体检只覆盖其中一部分，缺『时序』与『存活』」。

判定 (c) 理由：
- 「交付素材/交付物」在本插件无对应对象——四证是游戏域交付管线术语（floating_mirror 来源，.game-migration-map.json src 字段）；本插件的交付概念是 practice intake/deliver 证据，形态不同。
- PKA 实为「分发包可用性」审计（cognition_gate.py:7276-7287，R163「分发包可用性（PKA）：PORT 搬的是作者仓全量」），与「交付素材四证」不是同一对象——why_src 的「PKA 只覆盖一部分」表述与本插件 PKA 实况不完全对得上（存疑）。
- 邻接机制各覆盖一角但无统一载体：同源≈M-05 回权威源（references/28:82）；存活≈skeleton_reconciliation 锚存活检查（references/120:37 SR-LMA「实存＋内容不空心＋被引用」，但对象是 SOP 锚非交付物）；索引≈37-同号复合索引；时序≈stg timeline（无对应门禁检查）。
- 若 root 欲建：须先定义本插件域内「交付物」对象并累计≥3 复现（R45 next_action），否则建成即无对象可判。

## 5. C64 · 工具链膨胀律 —— (c) 难机械化/模糊

**定义原文**（redemption-plan-R39.json:31-37）：「工具链行数/产品代码行数比值超阈值即红」。

判定 (c) 理由：
- 分子/分母在本插件未操作化：本插件全部是工具/治理代码（scripts/ 60+ 脚本），「产品代码」指什么（references？判据库？）无定义；阈值亦未给。
- 邻接机制存在但不同量：R290 规模红线 `check_scale_redline`（cognition_gate.py:5091-5092，单文件行数上限软 1500/硬 3000）管单文件规模，不管比值；容量轮转 SOP（references/36）管文档容量；budget_governor/budget_action 管净增长欠账（growth-ledger.md M-98 条）。无一测量「工具链/产品」比值。
- 物理量（比值）本身可机算，但定义域（哪些文件算哪边）须先人工裁定，属「判据量未定」而非「不可算」——归 (c) 模糊。

## 6. C65 · 声明式量定义律 —— (c) 难机械化/模糊

**定义原文**（redemption-plan-R39.json:39-45）：「业务物理量是否有声明式定义（仅 clamp 不算定义）」；why_src 自述「与 M1 相邻但不同——M1 管判据与缺陷同维，这条管『量本身有没有定义』」。

判定 (c) 理由：
- 「业务物理量」「clamp」是游戏/数值域术语；本插件判据的物理量定义散布于 .gate-spec.json/criteria 登记（G4 判据三件套：每条判据带代理跳数/基线频率/失效条件，SKILL 门禁表 G4 行），已有「判据须带定义要素」的机制，但「量本身有没有声明式定义」与 G4 的区分须逐例语义裁定。
- 不判冗余：M1（判据物理量对齐缺陷物理量，references/44 §M1）管的是维度对齐，确与本键不同——why_src 的区分成立；但本键缺可判否谓词（什么算「声明式定义」无判据）。
- R45 处置（cognitive-alignment-disposition-R45.json:1304-1315）：j_incomplete:R,V，队列 coordinate-alias-backlog——治理管线自身也认为它缺坐标证据。
- 建议：若 root 认为有真增量，走 MANUAL 窄问补 O/R/V 结构证据（R45 next_action 原文），不宜直接建律。

## 7. C66 · 载体同构律 —— (c) 难机械化/模糊

**定义原文**（redemption-plan-R39.json:47-53）：「确定性契约是否被概率载体承载（同构性）」。

判定 (c) 理由：
- 「确定性契约」与「概率载体」的识别本身是语义判断：本插件的契约（schema、.rules.json、门禁表）确由确定性文件承载，但「哪些文本属概率载体（LLM 生成散文）且承载了契约义务」无机械判据。
- family=载体已映射 A2/A7（.redemption-map.json fam:载体：A2 声明有而载体无＝送达层缺失；A7 只有检测器无执行器），但 A2/A7 管「载体在不在/执行器有没有」，与本键「载体性质是否同构（确定 vs 概率）」不同——不判冗余，但也找不到既有承载。
- locus=undecidable（migration-map），R45 no_strong_hit。无设计草图可给：谓词三问写不出可判否形式（存疑：若 root 能给出「确定性契约」的枚举名单，可转 A1 名单守卫形态再议）。

## 8. C68 · 结构化覆盖率律 —— (c) 难机械化/模糊

**定义原文**（redemption-plan-R39.json:63-69）：「覆盖率低是否源于每例手写造数；须从结构解决」；why_src 自认「本插件仅有现象记录，无律」。

判定 (c) 理由：
- 「覆盖率」「手写造数」是测试域概念；本插件无测试覆盖率度量（specimens 回归集是判据样本回归，不是覆盖率；growth-ledger.md:5509 附近 covered_ratio 是 cognition_graph 节点覆盖，异对象）。
- 现象记录（why_src 自认）＝复现不足，未达「累计≥3 独立复现才提候选律」的管线门槛（R45 处置：j_incomplete:V，coordinate-alias-backlog）。
- 「从结构解决」是方向性陈述，非可判否谓词。无设计草图。

## 9. C69 · 定义缺失二分律 —— (c) 难机械化/模糊（可附检测辅助）

**定义原文**（redemption-plan-R39.json:71-77）：「区分真空缺与散落别处（后者更危险）」。

判定 (c) 理由：
- 二分的核心是「散落别处的文本是否构成同一定义」——纯语义裁定，机械检索只能给候选，不能判是。
- 本插件已有同族纪律承载其精神：fam:名词 waive 理由（.redemption-map.json:107「为了覆盖率 9/9 而造一条『命名律』，等于把现象冒充机制——那是造假达标」）与 X23「可归位孤岛必须归位，真空缺才报数」（growth-ledger.md R320 条）。即「先穷检索再判真空缺」已是现行纪律，本键的增量只剩「二分标注」这一动作形态。
- 可附的半机械辅助（非建律，仅供 root 参考）：对任何「无定义」声明先跑全仓 grep 候选扫描（archive_lookup.py 类机制可复用），扫描结果作 MANUAL 裁定输入。此为检测辅助建议，不是律。

## 10. C70 · 聚合歧义标注律 —— (c) 难机械化/模糊（存疑：邻接 M-05，增量部分无载体）

**定义原文**（redemption-plan-R39.json:79-85）：「聚合结果能否被唯一上游确定；不能则须标歧义」。

判定 (c) 理由：
- 邻接覆盖：M-05 已含「汇总数须由程序对逐项明细求和，不得复制历史汇总值」（references/28:86；references/44:223 可判否谓词「汇总值=明细求和」）。「聚合可被唯一上游确定」与「回权威源明细求和」高度相邻——但 M-05 管的是「值须回源」，本键增量是「上游不唯一时须**标歧义**」，此增量确无既有承载。
- 增量部分不可机械化：「能否被唯一上游确定」在本插件无登记载体——哪些聚合值在册（台账汇总？state.json 派生？轮次读数？）未定义，「歧义标注」字段无处落。R45 no_strong_hit，manual-narrow-question 队列。
- 存疑标注：若 root 先定义聚合值登记册（例如 growth-ledger 汇总行或 state.json 派生字段），可设计小检查（聚合条目缺上游指针⇒WARN；上游多候选⇒须歧义旗标）——但这是**先建对象再谈律**的顺序，当前证据不足以直接建律。不假装可建。

---

## 11. 局限（诚实报告）

1. 本分析是静态只读取证：未跑 gate/specimens 实测量（只读约束＋时间预算），机制「实存」以源码文本为证，未验其当前判别力（如需可另跑 selftest，属写操作外的只读执行，root 可指示）。
2. C59 建律轮次三源不一致（R45/R481/R41）未能裁决——growth-ledger 无 R481 条目是实查结果，不是推断。
3. 「冗余」判定基于律文语义比对＋代码注释自证（:3015 明引 M-05），最终冗余裁定权属 root（治理决策），本报告只供证据。
4. (a) 类建议（C67）均受管线前置约束（≥3 复现、R301 三阶段），本报告不建议绕过；也不建议 fam→doc 批量兑现（红线③遵守）。
5. 未读 C 键原始游戏域全文（floating_mirror 仓不在本工作区），域术语解读以本插件内迁移表与处置账的转述为准。
