# 矛盾登记（append-only）

> 规则：新矛盾只能追加，不覆盖历史。每条必须含：编号、双方原文（文件:行号）、归域、归因、消融裁定、落点守卫、复判触发。
> 未登记的口径分歧不得在回复中按自行解释执行——按 `SKILL.md` §矛盾消融四步办。
> 归因限四类：**域混用 / 口径漂移 / 状态轴错位 / 指针断链（环）**。

---

## X1 · "宁可降级待判" vs "执行异常不得降级待判"

- **A 方原文**：`bid-tech-proposal/SKILL.md:312`——"判据的设计取向是'宁可降级为待判，不可直接判红'"。
- **B 方原文**：本 skill `M6 fail-closed 不伪装`——"判据执行异常不得降级为通过/待判"。
- **归域**：不同域。A 管**业务判断的不确定性**；B 管**判据执行失败**（系统状态）。
- **归因**：域混用（表面矛盾，非真冲突）。
- **消融裁定**：二者并存。待判只由五类正常触发条件产生（代理跳数≥2 / 标准未覆盖 / 评价类 / 前提未验证 / KB 候选合法率）；执行异常一律 `block + fail_closed`，TaskRun=`FAILED + failure_code`。禁止用"待判"给执行失败发假证。
- **落点守卫**：本 skill SKILL.md M6「域边界」段；仓库 I7-G6 故障注入断言；SRS §零 0.4 枚举映射。
- **复判触发**：出现任何一条"执行失败被标为 pending"的实测记录；或待判触发类型枚举被扩到含 `execution_error` / `system_error`。

## X2 · "误报率超标（合法率>50%）" vs "合法率>50% 即否决"

- **A 方原文**：本 skill 旧版 M5（R1 创建时）——"误报率超标（合法率 >50%）不得上线"。
- **B 方原文**：`bid-tech-proposal/references/23-零信息句的语法谱系与判据分层.md:229-234`——"人工判 20 条 → 合法率 >50% 即否决"。
- **归域**：同一维度（准入门槛）。
- **归因**：口径漂移（插件复述时把两个量混写；误报率=1−合法率，不可并列当同义）。
- **消融裁定**：以 `23 §9` 为唯一权威：合法率>50% 否决。插件 M5 已回退到权威措辞；`_adjudicate_baseline.py` 继续按权威口径算，双口径都报但只按最不利口径判定。
- **落点守卫**：本 skill M5 原文 + cognition_gate.py 校验 M5 含"合法率 >50% 即否决"；仓库 `evals/baseline/adjudicated.v1.jsonl`。
- **复判触发**：基线的分母口径再次改变（如混淆"含标准编号"与"编号+被规范对象"）；或门槛值被改。

## X3 · MACHINE/MANUAL/META vs E1–E3 / ρ1–ρ5

- **A 方原文**：本 skill `SKILL.md:45-46`——MACHINE/MANUAL/META = 可机器化检测级别。
- **B 方原文**：`bid-tech-proposal/references/20-职责边界与业界对标.md:152-231`——对象层 E 轴、元层 ρ 向量。
- **归域**：不同维度，非竞争。
- **归因**：状态轴错位（插件曾把"脚本查到文档存在"当成"认知已验证"的代理）。
- **消融裁定**：正交并存。每条认知同时带「证据级 E 或状态位 ρ」与「检测级别」；脚本只输出检测级别，E/ρ 结论由人工登记。插件自身 ρ=11110（已闭环/未受控回归），不自评满格。
- **落点守卫**：本 skill §元认知状态轴 + audit-log 每轮 ρ 实判；cognition_gate.py 不输出 E/ρ 结论。
- **复判触发**：出现任何"因脚本 EXIT=0 而宣称认知已验证"的表述；或 ρ 位定义被修改。

## X4 · "19 号三类人工判断"指针环

- **A 方原文**：`bid-tech-proposal/references/20:229,332`、`21:198`、`22:202` 均写"19 号三类人工判断"。
- **B 方原文**：`bid-tech-proposal/references/19 §9`（L343-350）——本文件不管 skill↔harness 边界与认知准入，回指 `20`。
- **权威实际落点**：`bid-tech-proposal/references/18-自动化生成路线与注意事项.md:89`——"保留下来的三类人工判断是——事实、口径、标准适用"。
- **归域**：引用层，非认知内容。
- **归因**：指针断链（环）。
- **消融裁定**：本 skill 直指 `18:89`，不继承断链；源 skill 的环登记为外部缺口，**不修改用户历史文件**，由用户决定何时修。
- **落点守卫**：本 skill §已知缺口；本报告 §二 G9。
- **复判触发**：`18`/`19`/`20` 任一被改写；或用户修复指针环。

## X5 · 用户把 MANUAL 交助手代判 vs 插件"不替取向决策"

- **A 方原文**：用户 R3 指令——"20 条判定确认、10 条确认"。
- **B 方原文**：本 skill §不适用边界 2——"不替用户做取向决策"。
- **归域**：取向层，属复杂域。
- **归因**：域错配（**已消融**）。
- **消融裁定**：用户同时要求"改成可配置、按类型/条线作用域配置"——事情性质由"代判"变为"把隐性取向外化为可审计参数"。按 `20 §3.1` 判断权归属，执行配置化、保留用户签收位；`standard_applicability.json` / `manual_decisions.json` 均标 `user_acknowledged=true / behavior_verified=false / convergence=false`。唯一由助手给的推荐值 `declaration_scope=section_first_mention` 明确标注为推荐而非用户决策。
- **落点守卫**：仓库三份配置 + `docs/ops/标准适用性判定与可配置化-v1.0.md`；本 skill audit-log R3。
- **复判触发**：出现"配置即签收""已确认即行为一致"的说法；或推荐值未经用户签收被当成默认值写进代码。

---

## 汇总（随每轮更新）

| 编号 | 归因 | 状态 | 外部依赖 |
|---|---|---|---|
| X1 | 域混用 | 已消融 | 无 |
| X2 | 口径漂移 | 已消融 | 无 |
| X3 | 状态轴错位 | 已消融 | ρ5 仍缺位 |
| X4 | 指针断链（环） | 已登记，**源 skill 未修** | 用户决定 |
| X5 | 域混用（经 X5-E 更正） | 已消融（保留监控） | 用户签收 |
| X5-E | 域混用 | 已消融 | 无 |
| X6 | 域混用 | 已消融（本条为补登，非新矛盾） | 无 |

---

## X5-E · X5 归因补正（ERRATA · append-only，原文不覆盖）

- **A 方原文**：本文件 X5「- **归因**：域错配（**已消融**）。」——使用了本文件第 5 行规定四类之外的枚举值。
- **B 方原文**：本文件第 5 行「归因限四类：**域混用 / 口径漂移 / 状态轴错位 / 指针断链（环）**」。
- **归域**：规则层（归因枚举），非认知内容层；不是新矛盾，是登记纪律的机械补正。
- **归因**：域混用（「域错配」与「域混用」在本语境同义，但违反枚举纪律；此处按四类归一）。
- **消融裁定**：X5 归因统一更正为「域混用」；X5 原文 append-only 保留不覆盖；后续所有矛盾条目归因只取四类枚举，枚举外值必须附 `Xn-E` 补正条目才算登记完成。
- **落点守卫**：本条 + `cognition_gate.py check_contradictions()` 四类枚举校验（无补正条目即 EXIT=1，已实测）。
- **复判触发**：四类枚举被修改；或再次出现枚举外归因且无 `Xn-E` 补正。

---

## X6（补登）· 自动认知回流 vs 插件不自计时

> 本条为**补登**：D-03 消融裁定早已写在 `growth-ledger.md:41` 与 `SKILL.md:199`，但本注册表原先只有 X1–X5，闸门 `CONTRADICTION_IDS` 也只覆盖 X1–X5，形成「声称已登记、注册表无条目」的指针断链。补登不新造认知、不改原裁定。

- **A 方原文**：`SKILL.md:199`——「自动认知回流=守卫机械检出五类生长并触发登记要求（M4 边际人力趋零）」；`growth-ledger.md:60`——「自动的部分（MACHINE）：cognition_gate.py 守卫五类条目标识……缺则 EXIT=1」。
- **B 方原文**：`SKILL.md:27`——「是被动文档，不能自主触发——触发依赖用户召唤或宿主按触发词路由」；`growth-ledger.md:61`——「不自动的部分：① 插件不自主决定何时启动（被动文档，触发靠用户/宿主）」。
- **归域**：不同域。A 管**检出与登记机制**（守卫做什么）；B 管**启动权与时间权威**（谁在何时让插件运行）。
- **归因**：域混用（表面矛盾，非真冲突）。
- **消融裁定**：二者并存。「自动」=机械守卫检出五类生长并触发登记要求，不是插件自主决定何时启动；「不自计时」=启动权在用户/宿主，插件不自旋。禁止把 WARN / 守卫输出解释为「插件已自律启动」；也禁止用「不自计时」否定机械检出能力。
- **落点守卫**：本条 + `growth-ledger.md` D-03 + `SKILL.md` §五类认知状态生长 + `cognition_gate.py` 的 `check_growth_ledger()`（守卫「不自计时」字段）与 `CONTRADICTION_IDS`（守卫 X6 条目存在）。
- **复判触发**：插件被赋予自主计时/自主启动能力；或守卫不再检查「不自计时」字段；或本 X6 条目从注册表缺失。

---

## X7 · "append-only 日志" vs "认知有计划机制"

- **A 方原文**：本文件第 3 行「新矛盾只能追加，不覆盖历史」；`audit-log.md` 第 3 行「追加规则：每轮在文末新增一条，不覆盖历史」；`growth-ledger.md` 第 10 行「append-only：只追加，不覆盖历史条目」；游戏 `practice_cognition_principles_index.md` R52「历史不可篡改（append-only log，可追加但不能修改历史）」。
- **B 方原文**：游戏 `.opencode/skills/cognition-practice/SKILL.md` §5「认知归档：创建详情文件 → 更新摘要文件 → 更新原则层 → 更新索引」；`docs/practice_cognition_details/archive/v1.2.124.md` L159-176（R263）「每次实践必须完成 L1–L5 五层产出，并在三层文档中同步更新」「实践完成后更新摘要层速览+再实践指引」「候选原则同步更新原则层索引」；本插件 `SKILL.md`「联合审查三档节奏：每轮 / 每 3 轮 / 即时」。
- **归域**：不同维度。A 管**日志层的历史不可篡改**（已发生的事实不可改写）；B 管**认知层的成长调度**（何时提炼、何处固化、何时转正）。游戏 R52 已把「状态不可逆」与「历史不可篡改」分为两种机制，此处同理。
- **归因**：**域混用**（把"留痕纪律"误当"成长机制本身"；与 X6「自动回流 vs 不自计时」同型，但不是同一对）。
- **消融裁定**：二者并存且互补。append-only 是必要非充分：它保证可追溯，不保证认知前进。每轮收敛除追加留痕外，**必须同时产出**：① 编号化再实践指引（下一场景可勾选）；② 产生层固化点（SKILL/规范/判据的实际改动位置）；③ 候选原则复用计数（≥3 次复用才转正，继承游戏螺旋机制）。缺任一项，按 S9 记「原地循环」，不得以"已 append-only 登记"宣称认知已回流。
- **落点守卫**：本条 + `growth-ledger.md`「认知计划机制（继承 R263，不新造定义）」段 + 项目 `00-契约与规划/再实践指引.md`（编号 R12-G1…）；`cognition_gate.py` 不改（避免重复造轮子，计划真伪仍 MANUAL 裁定）。
- **复判触发**：出现某轮只有台账追加、无再实践指引与产生层固化点；或候选原则已复用 ≥3 次却未转正、也未登记挂账理由；或游戏侧 R52/R263 定义被改写。

## X8 · 星号替代数量 6 vs 5（复述漂移）

- **A 方原文**：海南项目 `投标需求梳理与开荒规划-对齐稿-v1.md` 原 §1.2/§2.2/§4.2-B4/§7-Q4、README（2026-11-24 上一轮）——「名称用 `******` 替代」「以 6 个星号替换」（转录自微信截图图7）。
- **B 方原文**：`素材/招标文件/招标文件.pdf` p267——「技术文件中的投标人名称、人员姓名，以及其他任何能体现单位名称的内容和提示性内容均须以“*****”替代。」程序计数 `star runs: [5]`；截图图7 目视复核同为 5 个。
- **归域**：事实层（逐字转录），同一物理量（星号个数）。
- **归因**：**口径漂移**（与 X2「误报率 vs 合法率」同型：复述值未回权威源逐字核对）。
- **消融裁定**：以招标文件 PDF p267 为唯一权威——**5 个星号**。上一轮 6 星为转录错误，已修正对齐稿四处 + README；项目 `project.json` 替代规则按 5 星写入。以后凡"截图 vs PDF"冲突，一律以 PDF 原文为准并在对齐稿留修正记录，不按截图推断。
- **落点守卫**：`bid-tech-proposal/references/24` 格式覆盖表；项目 `02-约束说明/` 暗标红线；正文校验按 5 星。
- **复判触发**：任一项目再次出现逐字数与 PDF 不一致；或"截图与 PDF 冲突时以截图为准"的表述出现。

## 汇总补正（append-only，上文汇总表不覆盖）

| 编号 | 归因 | 状态 | 外部依赖 |
|---|---|---|---|
| X7 | 域混用 | 已消融（执行缺口已登记 R12） | 计划真伪须 MANUAL 裁定 |
| X8 | 口径漂移 | 已消融（已修正项目文档） | 下一项目 validate 复验 |

---

## X12 · 跨权威源口径漂移：招标 vs 施工图对同一投资/工期给不同值

- **A 方原文**：招标文件 PDF p2/p225——「项目总投资约 17202.76 万元」「服务周期 1160 日历天，其中建设开发期 430 日历天、保修期 730 日历天」。
- **B 方原文**：施工图 SI-1 p8（说明书5页）——「总投资额 19586.4 万元」「项目周期为 2025 年 8 月至 2028 年 8 月」；p10（说明书7页）——「项目概算总投资约 17263.46 万元」。
- **归域**：事实层（同一物理量/同一量纲，不同阶段口径）。
- **归因**：**口径漂移**（与 X8 同型，但 X8 是"截图 vs PDF 逐字"，本条是"两份正式权威源对同一量阶段口径不同"——可研概算 vs 招标控制，非转录错误）。
- **消融裁定**：以招标文件 p2/p225 为投标正文唯一权威——投资 17202.76 万、工期 1160 日历天（430+730）；施工图 19586.4/17263.46/36 个月系早期口径，禁入正文。落点：项目 `03-参考资料/权威源/数值口径裁定.md`。
- **落点守卫**：`project.json` numbers/evidence 按招标值；G18 数值审计兜底；写后复核。
- **复判触发**：正文出现三值中任一非招标值；或新增权威源给出第四值且未裁定。
- **编号说明**：X9–X11 在本项目大纲中曾拟登记但前提撤回（未正式落条），故从 X12 起编，保持 append-only 不回填。

## X13 · doctor 覆盖盲区：SKILL.md 引用的脚本未落盘

- **A 方原文**：`bid-tech-proposal/SKILL.md` S5b——「`md2docx.py add` → `check.py`（含表格落盘）+ `fmtcheck.py`」。
- **B 方原文**：`bid-tech-proposal/scripts/` 实际无 `md2docx.py`、无 `check.py`；`bid.py doctor` 脚本存在性硬编码名单仅 8 个（scan/probe/revlib/scope/req/editlib/tone/imgfix），不含二者。
- **归域**：机制层（文档声明与实现的一致性）。
- **归因**：**指针断链**（与 X6「contradictions 缺 X6 条目」同型：文档声称存在，实现缺失）。
- **消融裁定**：本轮如实登记为 skill 缺陷，**不擅自补脚本、不改 doctor**（超用户授权，影响面大）；本轮用临时探针 `.workbuddy/md2docx_probe.py` 验证 docx 管线，探针不写回 skill。待用户裁定是否补脚本入 skill。
- **落点守卫**：本条 + audit-log R14。
- **复判触发**：用户裁定补脚本后复跑 doctor 并扩脚本名单；或下一项目 S5b 再次找不到 md2docx.py。

## 汇总补正（append-only，上文汇总表不覆盖）

| 编号 | 归因 | 状态 | 外部依赖 |
|---|---|---|---|
| X9–X11 | — | 未正式落条（前提撤回，编号保留） | — |
| X12 | 口径漂移（跨权威源） | 已消融（裁定表已建） | 全稿 G18 复验待整册完成 |
| X13 | 指针断链 | 已登记（未修，超授权） | 须用户裁定是否补脚本入 skill |

### X13 处置补正（2026-11-24 用户裁定后 · append 不覆盖上文）

- **用户裁定**：补脚本入 skill（第三轮 AskUserQuestion 选"补脚本入skill(推荐)"）。
- **执行**：新建 `scripts/md2docx.py`（build/add 两模式，继承基线样式/sectPr，标题编号由 numPr 生成）+ `scripts/check.py`（voicecheck --docx + probe --health 双查编排）；`bid.py doctor` 脚本名单由 8 扩至 10（含二者）；SKILL.md 脚本清单表补两行。
- **验证**：md2docx build 实测（标题 6/正文 12）、check.py PASS（voicecheck=0/probe=0）、doctor 两脚本 OK 闭环成立。
- **状态**：X13 由"已登记未修"→**已消融**（脚本已落盘、doctor 名单已扩）。复判触发：下一项目 S5b 再次找不到脚本（不应发生）。

## X14 · check.py 功能缺失：文档声称"含表格落盘"但实现只有双查

- **A 方原文**：`bid-tech-proposal/SKILL.md` S5b——「`md2docx.py add` → `check.py`（含表格落盘）+ `fmtcheck.py`」。
- **B 方原文**：`scripts/check.py` 实际只编排 `voicecheck --docx` + `probe --health`；`scripts/inslib.py` 只统计 `!表` 数量做自检，不落盘表格；`scripts/editlib.py` 的 `set_table_before_res` 是编程式局部改写，不接受 md 表格输入。全 scripts 目录仅 inslib.py 出现 `!表` 字样，无 md→docx 表格落盘实现。
- **归域**：机制层（文档声明 vs 实现能力）。
- **归因**：指针断链（X13 同型，但 X13 是"脚本不存在"，本条是"脚本存在但缺声明的功能"）。
- **消融裁定**：登记为 skill 能力缺口，**不擅自扩展 check.py**（加表格落盘+题注域化属影响面大的功能改动，超授权）。影响：60万字目标中"用表格承载施工图事实提速"路径暂不可用，只能文字精写+人工补表。
- **复判触发**：用户裁定补 check.py 表格落盘能力；或下一项目依赖!表落盘时发现。
- **与 X13 关系**：X13 补了脚本"存在性"，X14 暴露补的脚本"功能不完整"——两者是同一断链的两层，append 保留不覆盖 X13。

## X15 · R301 阶段 FAIL 处置：权威源文本 vs 唯一先例

- **A 方原文**：`references/29-候选原则生命周期.md` §一.3「转正式须过 R301 三阶段……任一阶段失败退回候选」。
- **B 方原文**：`references/28-通用认知律.md` M-05 转正流程「阶段②深度初判 FAIL（编号三义漂移）→ C 修正统一定义为单一律；阶段③全链路初判 FAIL（无消费层守卫）→ gate 补 M-05 存在性检查。修正后复判 PASS」——FAIL 后未退回候选，而是在转正式评估态内修正并复判。
- **归域**：协议层（状态机迁移函数的定义冲突）。
- **归因**：口径漂移（跨权威源，X12 同型；但 X12 是跨 skill 域，本条是同一插件内 29 协议 vs 28 实例）。
- **影响**：直接决定 A4/A6/A7 R301 阶段②/③ FAIL 后的处置——退回候选（计数清零重头）还是在评估态内修正复判（保留计数）。两套处置不可同时执行。
- **消融裁定**：登记为 CONFLICT_PENDING_R2，不擅自选边、不修改任一权威源文本；state.json transition_fail_policy 记录双文本与状态。脚本只登冲突（X15 入必检名单），不代判（M7/X7）。
- **复判触发**：用户 R2 裁定统一口径后，更新 29 §一.3 或 28 M-05 流程之一（append 补正，不覆盖），并同步 state.json 的 transition_fail_policy.status。

### X15 消融登记（R29 · 2026-11-25 · 用户 R2 裁定）

- **裁定**：采 B 方（M-05 口径）——任一阶段 FAIL → 评估态内修正 → 复判，计数保留；A 方 29 §一.3「退回候选」判为误迁。
- **落点**：29 §四 补正-1（append，原句保留不删）；`state.json transition_fail_policy.status = RESOLVED_R2_B`；transitions 中 `evaluation→candidate` 迁移标注废止。
- **同批裁定**：§一.4「计数不变」→「无有效复用 + 决策差异指针」（补正-2）；基线 63.6% > 50% 通过；A4 据 B 方复判 stage2→PASS；A6/A7 R2 签字转正。
- **不复判触发**：X15 已消融。若 29 补正节被覆盖或 state 状态回退为 CONFLICT_PENDING_R2，则本消融失效、重开 X15。


## X16 · 跨律共享手法词冲突：同一词在不同律签名落不同槽

- **A 方原文**：`archive/.law-semantic-map.json`——R-RULE-04 别名「分母对全集」role=S，R-RULE-14 别名「分母对全集」role=O；「门禁」在 R-RULE-13 为 R、在 R-RULE-16 为 O；「待判」在 R-RULE-15 为 V、在 R-RULE-16 为 O；另有「逐条处置/显式豁免/射程外通过」跨律同槽复制（6 个词均标 `layer=craft`，5 个以 `via=mechanism:MM-09/MM-06` 锚到机制族）。
- **B 方原文**：`references/45-最小问题基J与六套定义投影表.md` §三——换域只换 O，S/R/V 结构判据不随域变；同一词在不同律坐标系必须按该律声明的 J 槽取值，不得一处命中多律冒充同源证据。
- **归域**：机制层（律签名与坐标口径的跨权威源冲突，非纯词表问题）。
- **归因**：口径漂移（跨权威源：同一手法词在律签名与坐标权威源落不同角色槽）。
- **消融裁定**：R45 不改计算、不删词：6 个共享手法词标 `layer=craft` 作观测面；异槽冲突（分母对全集 S/O、门禁 R/O、待判 V/O）由 R44 `role_disambiguation` 按语境消解、无语境即撤词，禁止跨槽计分；同槽共享（逐条处置/显式豁免/射程外通过）保留观测。另将同义重复的 R-RULE-01 并入 R-RULE-10、R-RULE-02 并入 R-RULE-16，`.rules.json` 为 append-only 保留原条目，由 `.law-semantic-map.json#merged` 指针机检（语义有效律 17→15）。
- **落点守卫**：`scripts/semantic_alignment.py#project`（坐标归一化 + 同词消歧）与 `#selftest`；`archive/.coordinate-authority.json#role_disambiguation`；`archive/.law-semantic-map.json#craft_note`。
- **复判触发**：任一 craft 词在新签名中出现异槽冲突却无 `role_disambiguation` 条目；或共享手法词被单次命中直接兑现（绕过 J 三角色/结构三问）即重开本条。

## X17 · 指令辩证执行："明显差距与我确认" vs "守夜人不是效率阻碍者"

- **A 方原文**：用户本轮指令 2——"先梳理和闭环补充、矛盾消融，然后显式化说出变化，给出出现明显的差距与我确认"。
- **B 方原文**：用户既定原则——"遇到人判断先推进未知拆分约束，按第一性和世界知识联合审计，而不是停下来，人是为了做守夜人，而不是做你的效率阻碍者"；长期记忆"影响面大的决策先请示，修 bug/补判据可自主"。
- **归域**：协议层（皆为"何时把控制权交还给人"的触发条件，A 设"明显差距"、B 设"非自主可消解"，边界未对齐）。
- **归因**：口径漂移（同一"确认触发"在两条指令中粒度不同，非真对立）。
- **消融裁定**：分级合取——技术性闭环缺陷、可用第一性＋世界知识消解者归 autonomous，自主补齐并显式化 delta；仅价值取舍/影响面大/指令真矛盾无法自主裁定者归 confirm，显式列出请人确认。默认自主推进；"确认"是明显差距的窄通道，不得泛化为事事请示。
- **落点守卫**：`scripts/cognitive_preflight.py#_validate_intake`（impact=high 必 confirm、impact=low 禁 confirm）+ 协议 `intake.gap_grade/watchman`；元门禁 `cognition_gate.py#check_cognitive_preflight`。
- **复判触发**：出现 impact=high 却自主决断、impact=low 却请示、或某 gap 无法归级（两可）即重开本条。

## X18 · 检索射程："覆盖全射程" vs conversation_search 物理锁近七天

- **A 方原文**：用户本轮指令 1——"历史检索须覆盖全射程，不能只看近七天；并行搜历史对话、内部资料与本地项目文件"。
- **B 方原文**：实测 `conversation_search`——传早日期 start_date（2026-01-01）两次均 HTTP 400；不传参返回 time_range=2026-12-11→12-18（近七天）。即该工具射程物理上不可达全历史。
- **归域**：能力层（指令目标"全射程"与工具实际射程的落差，不是态度问题）。
- **归因**：口径漂移（"历史对话"在用户语义＝全部历史；在工具语义＝近七天窗口）。
- **消融裁定**：不否定指令方向，改载体——全射程由跨会话本地 transcript(jsonl，实测 7 文件跨 12-12→18)＋内部资料(library_search)＋本地项目文件(Grep)三源承担；conversation_search 仅作近期旁证，不得单独支撑全称否定断言。"历史无 X"须三源齐全且逐源留 evidence，否则降级为"某源窗口内无命中"。
- **落点守卫**：`scripts/cognitive_preflight.py#_validate_recall`（否定断言无全射程/缺源/自填证据/空规则全判红）+ 协议 `recall.seven_day_trap/full_range_rule/negative_claim_guard`。
- **复判触发**：conversation_search 恢复全射程能力、或出现未经三源的全称否定断言即重开本条。

## X19 · 执行闭环："裁定权留人" vs "执行层与执行回流才算闭环"

- **A 方原文**：上一轮结论——"实际消融动作未执行：机制产计划不执行，消掉某个空族/断链判据属创作裁定，留人 + 走 growth-ledger D 消融类；DSH 运行时 8 进程未重启；机制只验证过程合规，不裁定消融对错——裁定权留给你。"
- **B 方原文**：用户 R318——"要能做到执行层，以及执行层的回流，才能算闭环，一个机制最大的价值，就是让处在每个活动状态的认知体能知晓其他状态的发展，自然而然地按照第一性原理推进非实例修复。"
- **归域**：接口层（A 说裁定权归属，B 说机械执行与状态互知；二者被压进同一个"留人"动作，导致执行收据与回流接口缺失）。
- **归因**：域混用（创作裁定＝价值取舍；执行/回流＝机械动作。把后者一并挂起，使计划无收据、状态间无互知）。
- **消融裁定**：拆成两层——创作裁定（删空族/消断链判据/改语义/重启宿主）仍留人并走 D 账；机械动作（白名单脚本实跑、输出哈希前后对账、收据回流到条目、跨状态视图刷新）由 `scripts/active_cognition_loop.py` 自主执行。机器不代裁，但不得再以"留人"为名省掉执行层。
- **落点守卫**：`active_cognition_loop.py#validate/execute/_executed` + `cognition_gate.py#check_active_cognition_loop`：EXECUTE 项无有效收据/输出陈旧判红；DECISION 项须 X/D 登记号真对账；任意命令拒绝。
- **复判触发**：出现 EXECUTE 项 rc≠0 却标已执行、收据输出哈希与当前文件不符、或 DECISION 项无登记号即重开本条。

## X20 · 主动挖掘："机制主动提炼元机制" vs "不加约束会原则通胀"

- **A 方原文**：用户 R318——"思考机制本身的主动提炼和元机制挖掘，还有母规则、元机制的挖掘，机制本身和元机制可能也是多层次的，分侧重点的……起到提纲挈领的作用。思考针对这些需求，主动挖掘的保障机制？能做到主动性，结合之前在游戏实践以及后续实践中提到的矛盾驱动、饥饿驱动……"
- **B 方原文**：既有约束——游戏 practice-records AP4 防原则通胀；本插件 `cognition_metabolism` hungry 必须有消费/退役/waive 出口；gate 观测 `MS` 1 个 0-member 族、`MDM` 1 个无候选域、`MM` 召回缺口仍报数。
- **归域**：生长层（A 要求主动从矛盾/饥饿/跨态差中提炼；B 约束无消费者的认知不得膨胀，二者不是对立，是"触发×出口"的合取）。
- **归因**：口径漂移（"主动"被听成"多造机制"，实际应为"多触发候选、少无出口产出"）。
- **消融裁定**：主动挖掘采用触发×出口合取——trigger 来自矛盾(X)、饥饿(hungry)、gate_gap、ablation_plan；候选按 MECHANISM/META_MECHANISM/MOTHER_RULE 分层，key 节点须 support≥3 且 basis 非空，leaf 仅报数；每个候选须有 consumer 或退役/waive 出口。无出口候选不得进权威层。
- **落点守卫**：`active_cognition_loop.py#mine/validate/selftest` + 元门禁 `check_active_cognition_loop`；与 `cognition_metabolism.py#hungry_disposition`、`meta_survey.py`、`motif_mine.py` 对齐，不重造轮子。
- **复判触发**：key 节点 support<3 或 basis 空、候选无出口却进权威层、或主动挖掘候选数增长而消费数不增长即重开本条。

## X21 · 抽象层次："SOP/LOOP 提炼不够深" vs "已有 41 节点/756 边拓扑与容量 SOP"

- **A 方原文**：用户 R319——"在抽象的节点和流程上的 SOP 和 LOOP 的提炼好像不够深刻，针对认知的停留在具象层……限制了从数学、拓扑原理的深层次原理解析关系……认知的层次性和主次性没有得到很深挖掘，或者说很多问题的解决切分粒度缺少控制这个维度，也或者量纲缺失。思考元思考。"
- **B 方原文**：既有基础——`cognition_graph.py` 派生 41 认知节点 / 756 边（CO_CARRIED/SAME_FAMILY/SAME_CELL/SAME_ROUND/LEXICAL）+ 中心度 / 割点；`references/36` 容量轮转六步 SOP；`references/52` 四段 loop；`references/62` 九项 loop/SOP 复用清单。
- **归域**：层次层（A 要求把节点/流程升到关系量纲与拓扑主次；B 提供的是具象步骤与统计中心度，二者不在同一层，不是"有没有"的对立）。
- **归因**：粒度错配 + 量纲缺失（现有机制测"步骤是否齐全/节点连接数"，未测"步间是何种关系、判定对象粒度、关键节点是否结构承重"，故具象层全绿也不能证明抽象层成立）。
- **消融裁定**：不重造图，加一层抽象接口 `scripts/abstraction_lattice.py`——四控制维度（层次/粒度/量纲/主次）：节点须声明 view/level/granularity/dimension 四元组；边由既有边类型映射为 6 类关系量纲；key 须拓扑承重（割点/介数）且 support≥3、basis 非空；LOOP 须含 FEEDBACK 回边，纯前向只归纳为 SOP；跨粒度边须 bridge 声明。实测 3 类量纲（DEPEND/ORDER/RECONCILE）无可复算来源，登记 WARN + 饥饿触发，不伪造边凑全。
- **落点守卫**：`abstraction_lattice.py#validate/selftest/check` + 元门禁 `cognition_gate.py#check_abstraction_lattice`；抽象饥饿三触发接入 `active_cognition_loop.py#protocol.triggers`；复用 cognition_graph/mechanism-map/references/36/52/ACL，防重造清单进 validate。
- **复判触发**：key 仅靠计数无拓扑依据、跨粒度边无 bridge、伪 LOOP（自称回环无 FEEDBACK）、或把 WARN 量纲缺口伪造成 ERROR 消失即重开本条。

## X22 · 处置深度："暴露缺口 + 挂饥饿触发" vs "不完善生命周期就不算闭环"

- **A 方原文**：上一轮结论——"我把缺失量纲做成饥饿触发器与 WARN，而不是伪造边去凑全……这本身是量纲缺失的量化证据"。
- **B 方原文**：用户补充——"你这个属于分析但没解决问题……当前问题的机制和处置以及回流均缺失，更不用说形成新认知到新认知对原有实践的反向优化。这并不闭环，SOP 处置流程以及元 SOP 缺失……问题规模大，那就从最小问题解决，生长出解决方案……只要能控制住小规模成本，就是可以的，在实践的过程又能认知到问题。"
- **归域**：生命周期层（A 停在"发现+挂起"，B 要求"发现→定位权威源→处置→回流→反向优化旧实践"全链；不是要不要报缺口，而是报完是否真的处置）。
- **归因**：把"不伪造"误用为"不处置"——诚实边界与行动边界混同；同时缺 SOP 与元 SOP，导致遇到规模就退回到"不可知/害怕解决"。
- **消融裁定**：缺口必须走到处置链才算闭环：D1–D6 六步 SOP（detect/locate/construct/verify/reflow/reverse）+ M1–M4 元 SOP（反例定位/接口升级/重放收束/认知回流）；三类量纲从权威源派生非零边（ORDER 315 / DEPEND 101 / RECONCILE 13），并以反向优化落点真存在为出口。规模大就从最小问题做，成本受控即可实践；不造族凑边、不伪造证据的硬边界保留，但不等于挂起。
- **落点守卫**：`dimension_reflow.py#validate/selftest` + `cognition_gate.py#check_dimension_reflow`；AL validate 检查 `.dimension-reflow.json` SOP 六步/元 SOP 四步/三类非零边，零边伪处置判红。
- **复判触发**：任一量纲派生 0 边却仍报 WARN 为闭环、SOP 或元 SOP 缺步、反向优化落点路径/锚点悬空、或新认知未回流到产生层即重开本条。

## X21-E · X21 归因补正（ERRATA · append-only，原文不覆盖）

- **A 方原文**：本文件 X21「- **归因**：粒度错配 + 量纲缺失（……）」——使用四类枚举外的值。
- **B 方原文**：本文件第 5 行「归因限四类：域混用 / 口径漂移 / 状态轴错位 / 指针断链（环）」。
- **归域**：规则层（归因枚举），非认知内容层；不是新矛盾，是登记纪律的机械补正。
- **归因**：口径漂移（"抽象提炼"在用户语义＝关系量纲/拓扑主次，在既有实现语义＝步骤齐全/连接计数；粒度错配与量纲缺失是该漂移的具体表现，归一入四类）。
- **消融裁定**：X21 归因统一更正为「口径漂移」；X21 原文 append-only 保留不覆盖；细节继续留在 X21 正文。
- **落点守卫**：本条 + `cognition_gate.py#check_contradictions` 四类枚举校验。
- **复判触发**：四类枚举被修改，或再次出现枚举外归因且无 `Xn-E` 补正。

## X23 · 补齐边界："格空缺孤岛只报数不造族" vs "补齐要遍历、递归、收集材料"

- **A 方原文**：R319 守夜点——"格空缺真孤岛 14 个如实报数，不为凑格造族/造边"。
- **B 方原文**：用户 R320——"补齐要遍历、递归，收集相关的材料……按第一性原理的非实例修复……形成闭环"。
- **归域**：边界层（A 说的是"真空缺不造族"这一硬边界，B 说的是"可归位源未接"这一处置义务；二者对象不同，不是对立）。
- **归因**：域混用（把"不造族凑边的诚实边界"误用到"可归位的权威源未接"上，导致 15 个孤岛里 7 个判据格坐标无族、7 个决策 basis 空、1 个 FEEDBACK 端点误判被一并挂为观测）。
- **消融裁定**：遍历递归分两支——可归位支（判据 cell 已有坐标但未入格→判红并接权威源；决策 basis 空→从 multiround_ablation 递归补；FEEDBACK 端点→计为已关联）必须处置；真空缺支（格坐标本身无承载族）仍只报数不造族。判据量＝可归位孤岛归零且格空缺数如实保留，不伪造边。
- **落点守卫**：`abstraction_lattice.py#build/validate/selftest` + `cognition_gate.py#check_abstraction_lattice`；复用 dimension_reflow 的 SOP/元 SOP 接口，不重造。
- **复判触发**：可归位孤岛仍>0 却报观测、或为凑格造族/造边、或格空缺数被伪装下降即重开本条。

## X24 · 复发处置："重复错误只扫描+挂账" vs "要有分析SOP、保障机制与元机制"

- **A 方原文**：既有 `error_traverse.py`（R302）只把 D 条归 5 类并判制度状态，`evolution_signal.py`（R51）只读 S9/R29 标记；D/E 两类 disposition=waived 到 2027-03-31。
- **B 方原文**：用户 R320——"针对之前实践中发现的问题和重复出现的错误，需要有分析SOP和保障机制，以及元机制，确保推进非实例修复"。
- **归域**：生命周期层（A 停在"发现/分类/挂账"，B 要求"复发检出→症状→类型→制度缺陷→产生层→出口→反向优化"；与 X22 同族但对象是跨轮复发错误，不是量纲缺口）。
- **归因**：状态轴错位（把"已分类/已 waive"当成"已处置"，复发错误缺分析链与保障出口，waive 无到期复核证据即静默续期）。
- **消融裁定**：新增 `recurrence_sop.py` 遍历历史裁定 JSON，归一签名后跨轮复发≥2 判红；每条复发给六步分析 SOP（detect→classify→institution→producer→guarantee→reverse）+ 元 SOP 四步；保障出口须是 EXIT=1 判据或在册 disposition 且未过期；缺出口判红而非 waive 静默。复发检测读稳定裁定载体 `archive/.gate-verdict.json` 归档，不依赖临时 Temp 路径。
- **落点守卫**：`recurrence_sop.py#validate/selftest` + `cognition_gate.py#check_recurrence_sop`；与 error_traverse 的 7 态生命周期、evolution_signal 三类信号对齐，不重造。
- **复判触发**：复发≥2 仍只报数无分析链、保障出口悬空、waive 过期未复核、或元 SOP 缺步即重开本条。

## X22-E · X22 归因补正（ERRATA · append-only，原文不覆盖）

- **A 方原文**：本文件 X22「- **归因**：把『不伪造』误用为『不处置』——诚实边界与行动边界混同；……」——使用四类枚举外的值。
- **B 方原文**：本文件第 5 行「归因限四类：域混用 / 口径漂移 / 状态轴错位 / 指针断链（环）」。
- **归域**：规则层（归因枚举），非认知内容层；不是新矛盾，是登记纪律的机械补正。
- **归因**：状态轴错位（"发现/声明"状态轴被当成"处置/回流"状态轴；诚实边界与行动边界混同是该错位的具体表现）。
- **消融裁定**：X22 归因统一更正为「状态轴错位」；X22 原文 append-only 保留不覆盖。
- **落点守卫**：本条 + `cognition_gate.py#check_contradictions` 四类枚举校验。
- **复判触发**：四类枚举被修改，或再次出现枚举外归因且无 `Xn-E` 补正。

## X25 · 认知传递："站在巨人的肩膀上（复用）" vs "造前查重防重造（不复用）"

- **A 方原文**：用户多轮——"要站在巨人的肩膀上……新认知传递机制缺失，既没有闭环SOP机制，也未能落到各个机制中，成为触发生命周期以及机制自身的审视"（R321）。
- **B 方原文**：既有 `xdomain.receipt`（造前查重，verdict=reuse/gap/new）+ 多条守夜点"修复前先查既有 loop/SOP 防重造"。
- **归域**：生命周期层（A 要求新认知产生后必须声明复用链并反向优化旧实践、被后续复用；B 是造之前查是否已存在；二者是同一复用义务的前后两段，不是对立）。
- **归因**：状态轴错位（"造前查重通过"被当成"复用义务已完成"——查重只保证没重造，不保证新认知声明了借谁肩膀、可证伪、回头改了旧实践、回流产生层）。
- **消融裁定**：新增 `cognitive_bootstrap.py` 贯穿协议——造前查重（xdomain.receipt）保留不动；造后新认知命题（M/N，R321+）强制声明 borrowed_from（复用链真对账）/falsifier（反例强制）/reverse_target（reprocessing 锚点真存在）/reflow_to（回流产生层），D/C/R 不强制（判据量对齐缺陷量）。世界知识锚点：Conceptual bootstrapping（Nature Human Behaviour 2023）+ FCA 反例强制 + assembly index。存量不追溯（回填义务=造假）。
- **落点守卫**：`cognitive_bootstrap.py#build/validate/selftest` + `cognition_gate.py#check_cognitive_bootstrap` + `references/66`；复用 xdomain/dimension_reflow/recurrence_sop/joint_audit，不重造。
- **复判触发**：新轮 M/N 认知缺四类声明、复用引用假对账、反例空、反向优化断锚、或"造前查重"被冒充为传递完成即重开本条。

## X26 · 性能处置："逐处优化让重扫快" vs "母规则复发须升抽象层"

- **A 方原文**：用户 R322——"派生链重扫较慢（前几轮也是）……推进性能检查和优化，找出拖慢性能的根本原因，挖掘量纲……当前缺少元机制和机制"。
- **B 方原文**：既有 R277（ast.walk 缓存）、R320（recurrence hash 排除 verdict）已各自修过同类问题；本轮 cProfile 又见 ast.walk 1133 万次/40s + port 的 10 个 gate 子进程/32s。
- **归域**：规则层（A 是"让它快"的性能诉求，B 揭示这是两条已提炼母规则的第 2 次复发；处置形态应是升抽象层 + 元门禁，不是再逐处 lru_cache）。
- **归因**：口径漂移（把"性能慢"归为实例优化问题，未识别成"母规则复发"——判据该盯的是做功基数与缓存键作用域两个量纲，不是墙钟秒数）。
- **消融裁定**：按用户级规则"第 2 次复发即升抽象层"：① astindex.fndefs 共享函数索引，_find_fn 改走共享接口（逐字等价，4.30s→1.84s）；② verdict.GATE_RUN_RECEIPTS 精确子集，_derived_sig 排除 gate 自写收据（双向对账：自写收据变→dsig 不变，真派生变→dsig 变）；③ 新增 perf_dimension.py 量纲读数 + gate 元门禁 + selftest 六负例，防两条母规则再次复发。绝对耗时不作判据（R167），结构量纲才是。
- **落点守卫**：`perf_dimension.py#build/validate/selftest` + `cognition_gate.py#check_perf_dimension` + `references/67`。
- **复判触发**：新增 AST 消费者自建 walk、新增 gate 自写文件未入 GATE_RUN_RECEIPTS、或 perf 量纲任一负例未被抓出即重开本条。

## X27 · 补齐边界："抽象格要贯彻到各领域" vs "真空缺只报数不造族"

- **A 方原文**：用户 R321——"抽象格的缺失属于重大问题……要真正的落实到认知机制的各个领域……整体认知协同性存在较大短板，没有点突破带来线进步、甚至到面的飞跃……未能做到侧重点识别和主次矛盾把握，协调机制也不明显"。
- **B 方原文**：R319/R320 守夜点——"格空缺真孤岛如实报数，不为凑格造族/造边"。
- **归域**：边界层（A 要求关系量纲/点线面跃迁/主次矛盾贯彻到各机制域；B 是"无权威源不造边"的诚实边界。X23 已裁可归位支必须处置、真空缺支只报数；本条对象是"新认知的传递量纲未纳入抽象格"，非重复）。
- **归因**：域混用（把传递量纲——复用链/复利/点线面跃迁——误当作抽象格之外的独立事，未接到既有 6 类关系量纲与 assembly_depth 读数上，导致"认知协同短板"无判据载体）。
- **消融裁定**：cognitive_bootstrap 的 borrowed_from→DEPEND（复用依赖）、reverse_target/reflow_to→FEEDBACK（回边）、assembly_depth/domain_coverage→点线面跃迁量纲，均复用 abstraction_lattice 既有 6 类关系与拓扑主次口径，不新造族；真空缺仍只报数。主次矛盾识别沿用 key 节点割点/介数+support+basis，不新造"主次"判据。
- **落点守卫**：`cognitive_bootstrap.py#transitions` 与 `abstraction_lattice.py` 的 assembly/FEEDBACK 口径对齐；`references/66`§三、`references/67`§三。
- **复判触发**：传递量纲自称独立于抽象格 6 类关系、为"协同"造无源族/边、或点线面跃迁无 assembly_depth 读数即重开本条。

## X28 · 吸收深度："引用了世界知识" vs "真的吸收落地了"

- **A 方原文**：本轮 R321/R322 吸收表 references/58 新增 5 类世界知识行（bootstrapping/FCA/assembly/chain/KB），多处写"已吸收落点"。
- **B 方原文**：用户 R323——"审计你思考中提到的内容的吸收广度和深度，以及生命周期闭环情况。关于吸收机制有形成SOP吗？毕竟不同问题的吸收深度也是不同的"。
- **归域**：边界层（A 把"引用进吸收表"当"已吸收"，B 要求按深度分级、按承重性定目标级、看 L5 回流闭环；不是对立，是同一吸收义务的深度量纲缺失）。
- **归因**：状态轴错位（把"引用/声明"状态轴当成"载体/判据/回流"状态轴；5 类世界知识里 curriculum_order/garden_pathing/prerequisite_graph 只到 L2、collaborative KB 五段全背景级，却统一报"已吸收"）。
- **消融裁定**：新增 `absorption_audit.py` 六级深度量纲 L0-L5（引用→声明→载体→判据→元门禁→回流），子机理独立定级、逐级蕴涵不跳级；承重机理目标 L3+、背景机理 L1-2（按承重性分级，反吸收通胀=A2）；L5 才算闭环；分级 SOP A1-A5。审计结论诚实：承重 7 项中 4 项达标、3 项浅吸收登记缺口，不伪装达标；collaborative KB 五段明示未落地。
- **落点守卫**：`absorption_audit.py#build/validate/selftest` + `cognition_gate.py#check_absorption_audit` + `references/68`。
- **复判触发**：引用冒充吸收、吸收跳级、承重浅吸收未登记、或分级 SOP 缺步即重开本条。

## X29 · 决策处置："影响面大须请示" vs "要收束，人只核查不决策"

- **A 方原文**：本轮 R322——"specimens 全量 gate 收窄涉及设计取舍，属影响面大的决策，按规则须先请示，不能自主降级"。
- **B 方原文**：用户 R324——"你要收束，而不是什么都不做。澄清：任何需要人决定的，都要收束，要机制化，目的是人最多起到核查，不干涉决策"。
- **归域**：规则层（A 把"须请示"当处置终点=挂起，B 要求把决策本身机制化：默认安全行为+可复算判定+核查点；是同一决策义务的不同处置形态）。
- **归因**：口径漂移（把"请示"理解为"停下来等人拍板"，而非"给出默认+证据+核查点让人验证"；噬失了"不请示也能动"的默认安全行为，形成伪阻断）。
- **消融裁定**：新增 `decision_closure.py` 决策收束六要素 C1-C6：每个待决须有默认安全行为（fail-safe，不请示也能动）、可复算判定、核查点（人验证据真伪非做决策）、升级触发、收束态；缺默认行为判红。specimens 项收束为"保持全量（不降级）+判别力回测证据+人只核查证据"，并派生 guard_scope_evidence（24 样本/19 判据/0 未声明）作可核查输入。复用 obs_disposition 五态生命周期，不重造。
- **落点守卫**：`decision_closure.py#build/validate/selftest` + `cognition_gate.py#check_decision_closure` + `references/69`。
- **复判触发**：待决缺默认行为、核查点退化成"要不要做"的决策、escalated 裸抛给人、或默认行为悄悄降级判据强度即重开本条。

## X30 · 缺口处置："审计报了/收束了缺口" vs "缺口必须真落地且可回滚试错"

- **A 方原文**：R323 `absorption_audit` 报三项承重浅吸收（curriculum_order/garden_pathing/prerequisite_graph 停 L2）；R324 `decision_closure` 收束为"维持承重+登记缺口，人只核查分级"。
- **B 方原文**：用户 R325——"深度吸收的，就是必须要吸收，要敢于尝试，只要做到犯错能回滚，尝试是可以的……目前就是缺深度吸收的机制，不过还是要推进机制化的"。
- **归域**：生命周期层（A 停在"承认缺口"的审计/收束态，B 要求推进到"缺口消失"的落地态并配试错安全网；是 X22「暴露≠处置」在吸收域的复发，非重复——X22 在缺陷域，本条对象是承重机理的吸收落地）。
- **归因**：状态轴错位（把"缺口已登记/已收束"状态轴当成"缺口已落地"状态轴；审计 WARN 与收束册 resolved 都不改变 L2→L3/L4 的实际深度）。
- **消融裁定**：新增 `deep_absorption.py` D1–D5 推进 SOP（detect→savepoint→land→verify→commit/rollback）：承重缺口从 shallow_gaps 真源侦测，逐级 L2→L3/L4 落地三判据（课程顺序/花园路径回头重审/先决依赖 DAG），savepoint/rollback 提供试错安全网，判别力自证防"改锚点作弊"。实测：三判据登记+gate 接入后 absorption_audit 承重 4/4、2/2 达标、shallow_gaps=0（判据真落地使缺口下降，非改锚点）；rollback 三向对账（注入断链判红→回滚判绿→hash 幂等）通过。
- **落点守卫**：`deep_absorption.py#build/validate/selftest/check` + `cognition_gate.py#check_deep_absorption + check_curriculum_order/check_garden_path/check_prerequisite` + `references/70`。
- **复判触发**：承重浅吸收长期停在 L2、只改锚点不改判据却报缺口消失、land 前无 savepoint、rollback 非幂等、或三判据任一负例未被抓出即重开本条。

## X31 · 知行合一："四个碎片各有 say-do 对账" vs "跨认知对象须有统一双向对账元机制"

- **A 方原文**：仓库既有 absorption_audit(L0-L5) / active_cognition_loop(执行收据) / docnum(读数回源) / scope_check R6(声明 vs 实测枚举) 四个判据，各自已守 say↔do 的一侧。
- **B 方原文**：用户 R326——「审视说和做的一致性，当前认知插件的知行合一不足，需要深度审视辨析，通过 SOP、Loop 和机制、元机制保障」。
- **归域**：机制层（四个碎片判据在同一母题上各自为政 = 同一机理四处各自表述；缺横跨所有认知对象的双向对账与共享锚点判据，属 M-87/M-88 双源同族在 say-do 域的复发，非重复——既有碎片守具体对象，本条守跨对象对账母题）。
- **归因**：域混用（把「某个对象的 say-do 对账」当成「所有认知对象的 say-do 对账」；各自正确不等于整体有统一守卫，缺抽象层）。
- **消融裁定**：按 R154 判别式（「对任意认知声明 c 须有对应执行证据 e」不含具体标识、对任意结构化认知成立）升为机制：新增 `say_do_alignment.py`，四类失配 SAY_ONLY/DO_ONLY/SAY_GT_DO/ANCHOR_WEAK × 双向对账 × 源锚点合法性元判据（L3 须 criteria-index 真登记、L4 须 gate 真 check_* 且守该 claim）；不是四处各打补丁（防双实现漂移）。SOP S1-S6 + Loop + 元 SOP M1-M4。
- **落点守卫**：`say_do_alignment.py#build/validate/selftest/check` + `cognition_gate.py#check_say_do_alignment` + `references/71` + 判据入 MM-20。
- **复判触发**：四类失配任一可失败条件被绕过、锚点合法性只审产出不审源、只扫 say→do 不扫 do→say、或 X19 裁定留人被静默当空缺即重开本条。

## X32 · 吸收史 say-do 失配："counterexample_required 实测 L3 未闭环" vs "反例强制机制真在 gate 接入且负例真跑"

- **A 方原文**：R323/R325 absorption_audit 记 counterexample_required 停 L3、broke_at=L4、未闭环 WARN 保留。
- **B 方原文**：本轮三源取证——`cognition_gate.py#check_cognitive_bootstrap` 在主流程真接入、falsifier 缺失判红、selftest「无反例被抓」负例真跑；do 侧机制完整到位。
- **归域**：状态轴错位（say 侧审计的 L4 锚点写成 selftest 断言文案「无反例被抓」，而 L4 判定只搜 gate 文本的判据名；把「锚点文案搜索」状态轴当成「判据真接入」状态轴，导致做到位却报低，与 X28「引用冒充吸收」反向）。
- **归因**：状态轴错位（锚点代理的字符串形态与实际判据接入形态错配）。
- **消融裁定**：锚点归位到真判据名 check_cognitive_bootstrap，非改串刷绿——三向真对账证明：①真锚点放行/注入文案锚点判红；②do 侧判据真在 criteria-index + gate 双接入；③重跑 absorption_audit 后 L3→L5、closed_loop=True、未闭环 WARN 消失。元判据 source_anchor_weak 直接审源定义（弱锚点恰导致 evidence 缺失，审产出会漏根因）。
- **落点守卫**：`say_do_alignment.py#source_anchor_weak` + `absorption_audit.py` 锚点归位 + `references/71` §六 + savepoint `.rollback/saydo-fix-20261218-150711`。
- **复判触发**：锚点改回文案、挂不守该 claim 的判据名、或改锚点却无 do 侧 gate/index 真接入即重开本条。


## X33 · 理论框架家族重复：工程控制论 6 要素 vs 系统工程 5 要素（同一钱学森体系被拆成两个框架）

- **A 方原文**：`scripts/theory_lens.py` FRAMEWORKS["engineering_cybernetics"]（钱学森《工程控制论》6 要素：observability / error_detection / actuation / feedback_path / coverage / gain_limit）与 FRAMEWORKS["systems_engineering"]（钱学森《系统工程》/系统科学 5 要素：whole / hierarchy / openness / feedback / evolution）并列登记为两个独立框架。
- **B 方原文**：用户 R349 追问——「'工程控制论（6）/ 系统工程·钱学森（5）'这不是一个吗？？？你都没做矛盾消融吧」；且两者同属钱学森系统科学体系（《工程控制论》1954 与《系统工程》同源：系统整体/层次/开放性/反馈/演化是同一体系在不同层级/维度的投影）。
- **归域**：认知组织层（框架注册表），不是语义内容层；同一世界知识源被拆成两个框架＝「同一物理量两个源」的范畴错误（同 R174「同一物理量两个源」母题）。
- **归因**：口径漂移（把同一体系的不同表述/维度当作两个独立框架，未先做消融/归并）。
- **消融裁定**：**归并为一个框架 family**——钱学森系统科学体系（qian_systems），其下两「视角」：`engineering_cybernetics`（控制回路 6 段：观测/比较/控制/反馈/射程/增益）与 `systems_science`（系统属性 5 维：整体/层次/开放/反馈/演化）；二者是**同一体系的两个投影面**，不是两个独立理论。FRAMEWORKS 中改为一个 `qian_systems` 框架，两视角作为 `lens`/`views` 挂在框架下（要素以 view 维度分别统计承载）。其余独立理论（一般系统论 Bertalanffy、二阶控制论）保持独立并注明与钱学森体系的关系（不同学派/不同层次）。消融后的框架数与要素数为：1 个钱学森体系 family（2 views，11 要素）+ general_system_theory（4）+ second_order_cybernetics（3）= **3 个理论（来源）**，不再把同一体系的 6+5 当 2 个。
- **落点守卫**：`scripts/theory_lens.py`（FRAMEWORKS 重构 + `views` 字段 + 负例「同源拆两框架」）、`check_theory_lens`（THRY 体检位）、`references/58` 吸收表条目与 `archive/.absorption-audit.json` 的 evidence_level 说明；`cognition_gate.py` THRY 调用。
- **复判触发**：若本仓再把「钱学森《工程控制论》」与「钱学森《系统工程》」当作两个独立 framework 登记（family 数虚增）；或 theory_lens 的 views/框架承载率对账与 criteria-index 不一致，则重开本条。
- **编号说明**：X33 紧随 X32（append-only；X9–X11 未落条按原说明略）。
