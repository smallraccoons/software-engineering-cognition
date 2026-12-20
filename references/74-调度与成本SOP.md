# 74 · 调度与成本 SOP（M-250 / M-249）

> R352–R353：用户指出「反复读取已经完成却挂起的任务」。这是**执行纪律**问题，不是系统缺陷；
> 纪律须落成可查条文（不可只口头承诺）。

## SOP（每轮调度）
- **S1 只读并行**：read/grep/glob/stat 等只读探测，一次消息里多个独立调用并行提交。
- **S2 写串行**：写文件 / 账本 / 门禁 / 派生 → 串行；且「先派生后复验」（execute-all 拓扑 after 顺序）。
- **S3 不取长输出**：后台任务只取**唯一一次、未被覆盖**的结果；只读 tail/摘要；**已完成且被覆盖的旧任务绝不重取**（本轮复发点，记为 D-235）。
- **S4 长任务只提交一次**：execute-all / specimens / 门禁 → 后台提交一次；短探测（<5s）前台。
- **S5 成本守恒（观测面）**：单轮成本 = 工具返回字节 + 后台等待时长；超阈值报「本轮成本超标」（观测，不判红）。
- **S6 输出预算与 JSON 读取**：命令/工具输出默认 ≤200 行且 ≤20KB；大结果先落临时文件，只打印计数/Top-N/摘要。**禁止**在 Windows PowerShell 5.1 对 UTF-8 大 JSON 用 `Get-Content -Raw | ConvertFrom-Json`：GBK 解码失败会把整份原文写进错误消息（实测 12 条工具结果 343KB 纯浪费）；统一用 Python `json.load` 只取字段。 @quote R356
- **S7 token 异常先归因再修**：`python scripts/token_cost_audit.py --top 8`（DSH 默认取当前 `DSH_SESSION_ID`；WorkBuddy 会话显式传 `.jsonl`）量化 tool result 总字节、Top-N、`ConvertFrom-Json` 错误转储、compaction shadowed tokens、assistant reasoning 字符数与 usage 累计。先修编排/输出卫生，再谈压缩；不得把自造巨量输出归咎于系统。

## 成本异常处置 SOP（T1–T6，机制消费）

- **T1 detect**：每轮收尾或会话结束运行 `python scripts/token_cost_audit.py --check`；阈值见下，任一超限退出码 3。无会话（非 DSH）时显式传 JSONL 路径，**不得把“未取证”当“无异常”**。
- **T2 locate**：用 Top-N 工具结果与分类计数定位来源：`json_error_dumps`（整份 JSON 错误转储）、`big_tool_results`（>20KB）、`compaction/prune shadowed_tokens`、`assistant_reasoning_chars`。先定位“哪类调用”，不改阈值掩盖。
- **T3 fix process**：错误类别按 S6 立即修（禁 PowerShell UTF-8 大 JSON、大输出落盘、限行、只读并行）；错误原因必须回到产生层，不以“多压缩一次”冒充修复。
- **T4 fix mechanism**：若审计漏抓或阈值失真，改 `scripts/token_cost_audit.py` 的检测/阈值/自证或 gate 消费面；禁止手工清空报告/伪造干净读数。阈值调整须附实测依据与 owner。
- **T5 verify**：重跑 `--selftest`（干净不误报、坏样本全抓、输出自限）与 `--check`；残留超阈值须写明残余量与原因，未消失不得称关闭。
- **T6 reflow**：把新复发模式写入本 SOP 的反例/阈值/自证负样本，并在下一轮门禁中复核；模式跨轮复发按欠账登记，不静默。

## 元 SOP（MT1–MT4，改 SOP/审计器本身的 SOP）

- **MT1 误报/漏报定位**：先区分“真实成本异常”与“检测器误报/漏报”；干净会话 selftest 与坏会话注入是两边锚点。
- **MT2 接口升级**：成本审计要能被门禁/CI/hook 单次调用；不在多个脚本各写一份阈值或解析（单一机制面）。
- **MT3 重放收束**：每次改审计器/阈值/自证，重放合成坏会话；把被删检测、提阈值、漏记压缩等变异注入必须仍判红（判别力不降）。
- **MT4 回流自守**：审计器自身输出也受 S6 限制（≤20KB）；机制失效/规则缺失由 `check_token_cost_governance` 门禁判红，不靠人记得。

## 阈值（`token_cost_audit.py --check` 默认）

`json_error_dumps > 0`、`big_tool_results > 8`、`tool_result_bytes > 1,500,000`、`shadowed_tokens > 80,000`、`assistant_reasoning_chars > 300,000`。阈值是机制配置，调整按 T4/MT3，不在调用处私改。

## 反例（实测）
- R350：多个已完成且被覆盖的旧后台任务被再次 TaskOutput 拉取 → 纯浪费、进上下文并被压缩。
- R352：等待一个长任务时反复 `block=true` 轮询同一任务，口头承诺未变机制。
- R353：注册后再次重复——纪律须**机制化**（本文件 + M 条目 + 账本 D 记录），由人查而非自报。


## R356 编排优化实测（消费层；不改阈值掩盖）
- 真实归因（上一会话 0192319e，`token_cost_audit.py`）：tool_result 1,895,702 B / 516 条，其中 pwsh 1,265,616 B、read 434,078 B；cognition MCP 读态回包合计不足 3KB。compaction shadowed_tokens 184,295，assistant reasoning 1,106,570 chars。**主浪费是 agent 编排（巨量 shell/整文件 read 回灌），不是工具 schema 本身**。
- MCP 工具编排（R356 实改 mcp_server.py）：gate 先跑一次 --json，默认只投影计数+Top-N 告警，支持 match/limit=0，json=true 才回全矩阵；criteria_list 支持 query/cell/offset，默认 40 条（实测回包 19,821→5,353 B，−73%；query=family 580 B）；disposition_list 默认 30 条+统计（19,244→10,084 B，−47.6%）。tools/list 一次增 626 B（3,003→3,629 B）换每次调用显著收敛。
- 纪律：先取 gate 摘要/match，别为一条告警拉全矩阵；读态先过滤/分页再取；禁止整段 dump 源码/JSON 再在模型里切片（用脚本只输出计数字段/Top-N）。薄 MCP 只减少回包，**真正的 token 大头在 agent 自己的调用方式**。


## R357 机制/元机制补充（性能与语义第一性）

- **S8 同源收据增量**：`gate` 默认先验 `verdict`：仅 `PASS/0 err + source_hash == 现行认知源哈希 + 告警不含 freshness（陈旧/失效/过期/滞后/未复跑/stale）` 才命中复用（~47ms，不启子进程）。原因：source_hash 排除自产派生件以防自指，源同源≠派生态同源；重派生可清除/新增 freshness 告警（R357 实测）。源不匹配/缺失/损坏/FAIL/含时效告警/请求 json/refresh → 回退完整门禁；键是内容哈希不是时间。
- **S9 回包预算在边界**：所有 `tools/call` 结果统一过 `_bound_response`，物理上限 16000B；超限只截列表型载荷，保留 total/统计，必须带 `budget_truncated` 与 hint。新工具不能因忘记设 limit 而把上下文灌爆；调用方见截断须过滤/分页，不得当全量。
- **T7 性能先量后改**：`GATE_TRACE=1` 看分段+判据 Top（`sum_check_ms` 对 total 的缺口也是观测债），`cProfile -o .tmp_perf/...` 看自时/累计。判据是「同一不可变输入的纯计算是否按调用者重复 N 次」；修法＝共享索引/按内容哈希缓存/去掉确定无效扫描，并用负例/原语义回归自证，不以本机绝对秒数或改阈值冒充优化。当前已做 `xdomain._frags` lru_cache+提前 break；下一批仍待做者如实列在 references/76。

## R357 语义治理 SOP（归属三态，防把 infra 当债）

- **G-SEM-1 先判角色再谈归属**：member＝共享可迁移失败机理；infra＝对象是治理产物自身（须 `infra_by` 可解析+`infra_name` 与路径前缀一致）；orphan＝两者皆无才是债。不得把 infra 塞进机制族凑覆盖，也不得把 orphan 改叫 gap/infra 藏债。
- **G-SEM-2 scope 必须带可解析治理产物指针**：`scripts/xxx.py#fn` 或 `archive/...json` 等；`auto_adjudge` 只认显式路径。自然语言描述不能作为 infra 裁定依据。
- **G-SEM-3 迁族有据可查**：只走 `members_link.rehome`；强制 why 非空、源族确含、目标族不含。源族 `member_moves` 留 {member,from,to,why,by}，两侧 `members_by` 留痕。数量不参与归属；共享失败机理才是判据。多归属走 adopt 保留并标主副，不冒充迁移。
- **G-SEM-4 零成员≠可硬塞**：族是检索词表时可以零成员（保留别名作召回），但不得计入承重；不造假成员。
- **G-SEM-5 层间图用共享实体 id 对账**：语义→拓扑判据152/152、族修后20/20（零成员族也须有节点，节点存在性不得依赖有边）；认知图778边里687条是相似性/同格邻接，不得当承重；直接实证仅覆盖10判据而抽象层DEPEND覆盖32，两投影不一致须收束，不拿总度数冒充证据。


## R358 设计原则补丁（认知插件缺陷补齐，详见 references/77）

- **D1 命名空间即类型**：节点 id 前缀是类型声明；合成/执行/收据节点不得借用 CRIT: 被判据索引认领。执行收据改为 `RECEIPT:execution`。
- **D2 角色决定检索入口**：member→机制族别名/格；infra→`mech_role=infra` + `infra_by/infra_name`（criteria_list 已支持，S18）；orphan→修复队列。三态各有出口，互不冒充。
- **D3 共享不可变中间量**：`astindex.walk(tree)` 共享整树 tuple（只缓存整树，不缓存子树防 O(n²)）；消费者 scope_check/harden_probe/time_dependence/scope_split 不再各走一遍；只读、可 clear、有 stats/selftest。
- **D4 缓存键=影响答案的全部输入**：源哈希是第一键； freshness 告警是第二键；PASS/0err/同源/无时效告警才命中，否则回退完整门禁。
- **D5 警告有出口才保留**：备份在 TTL 内（7 天，保最新锚）不是缺陷，提前删或缩 TTL 求绿禁止；到期未回收再查 gc 实效。infra 是第二分类不是无族欠账；零成员族不造假填充。
- R358 仍未决算：P1 子树重复 ast.walk/criteria_sv/write_points、P3 archive 净增、capacity ledger 未接按轮、r217 发布快照、CO_CARRIED(10判据) vs DEPEND(32判据) 投影不一致、6 条双归属主副声明、.infra-index 持久视图；不得声称已全部关闭。


## R365 闭环/LOOP/机制协调元认知 SOP（审计见 references/84）

- **C1 闭环五要件**：Trigger/Actuator/Observable/Decision/Termination 缺一不叫LOOP；存在判据≠运转≠有效。
- **C2 三层证据分列**：存在性（表/判据）＜运转性（收据/命中）＜有效性（同量前后改善）；结构代理（turn_rate/reuse_gain/net_force可达性）不得冒充疗效。
- **C3 元认知必须有消费者**：11条元认知逐条列 consumer+失效观测；当前 meta_hungry=7（M4/M5/M6/M8/M9/M10/M11）未闭环，不得以已登记=已闭环。
- **C4 成员级守卫优先**：归因类类目守卫是兜底，不等于每成员已接线；未接成员入协调队列。
- **C5 反馈成图**：L0执行回执(RECEIPT→EXEC)与L4制度反馈分开；语义反馈边须带 from失败签名/to规则或判据/decision/evidence，可复算。
- **K1 协调键单一**：criterion name / family id / infra_by infra_name / H-id / 台账编号；散文引用不成边。
- **K2 主副明确**：多归属 primary∈owned 且 secondary 精确覆盖其余；缺或半填仍WARN。
- **K3 变更路由**：实例层WARN不得只改文案/阈值；回产生层→改机制/SOP→重跑同量；修不了/人裁挂owner/due。
- **K4 预算守恒**：新增条款/判据/元机制必须有消费者、可失效观测和成本；超软线先拆职责，不靠删注释。


## R368 复用规程（收束 R367 最近10轮显式跨轮复用0的证据链缺口）
- **R1 显式复用编号**：C/M/D/R 条目的 borrowed_from 除判据名外，若消费更早轮沉淀，必须列前轮条目号（N-/C-/M-/D-/R-）；无显式复用写 `none（本轮新造）`，不得只写判据名冒充跨轮复用。
- **R2 第二观测面分列**：criteria 名引用另算，不跟编号 cross_round 合成一个 reuse 分数。
- **R3 复用非疗效**：cross_round≥1 只证显式引用，不证产物有效或带来改善；疗效须同量前后改善。历史台账 append-only 不改写，从 R368 起新条目执行。
