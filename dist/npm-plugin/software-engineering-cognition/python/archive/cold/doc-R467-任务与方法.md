## 1. 任务与方法（含对照实验）

任务：①列 weak 中含 cg-mem 引用的条目；②核验节点实存性与内容对应性；③写本诊断＋提议；④不实存/不对应须诚实指出。

方法（全程只读）：
1. `reflow_guard.scan()`（经 ledger_paths 解析到 `archive/governance/growth-ledger.md`）取全部 718 条的回流分类与 reflow_to 原文；
2. `absorption_engagement.evaluate()` 取位置矩阵（formal_landing=weak=21）；
3. `cg op=status node_id=<id>` 逐节点核验（5＋2 个）；
4. **对照实验**：`cg op=status node_id=mem_0000000000000_deadbeef` → `{"ok": false, "error": "node_not_found"}`。
   证明 status 对不存在节点会明确报错，**不是对任意 id 都回显 active**——②的「实存」读数因此有判别力；
5. 盘上直读节点文件全文（`C:\Users\small\.dsh\.dsh-memory\data\mdcg\contextual\<id>.md`）核对内容；
6. 时间线核对：节点 created_at（毫秒时间戳）换算日历时间，与台账「取号轮/工作轮」两线对照（§4.3）。

