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


## [已归档] R356 编排优化实测（消费层；不改阈值掩盖）

> [已归档] R356 编排优化实测（消费层；不改阈值掩盖） · 1160 B → archive/cold/74-R356-R356-编排优化实测.md

## [已归档] R357 机制/元机制补充（性能与语义第一性）

> [已归档] R357 机制/元机制补充（性能与语义第一性） · 1411 B → archive/cold/74-R357-R357-机制-元机制补充.md

## [已归档] R357 语义治理 SOP（归属三态，防把 infra 当债）

> [已归档] R357 语义治理 SOP（归属三态，防把 infra 当债） · 1390 B → archive/cold/74-R357-R357-语义治理-SOP.md

## [已归档] R358 设计原则补丁（认知插件缺陷补齐，详见 references/77）

> [已归档] R358 设计原则补丁（认知插件缺陷补齐，详见 references/77） · 1436 B → archive/cold/74-R358-R358-设计原则补丁.md

## [已归档] R365 闭环/LOOP/机制协调元认知 SOP（审计见 references/84）

> [已归档] R365 闭环/LOOP/机制协调元认知 SOP（审计见 references/84） · 1407 B → archive/cold/74-R365-R365-闭环-LOOP-机制协调元.md

## [已归档] R368 复用规程（收束 R367 最近10轮显式跨轮复用0的证据链缺口）

> [已归档] R368 复用规程（收束 R367 最近10轮显式跨轮复用0的证据链缺口） · 642 B → archive/cold/74-R368-R368-复用规程.md

