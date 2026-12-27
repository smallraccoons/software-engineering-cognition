## 3. 节点实存性核验（5/5 实存）

- cg store 根（`cg op=status` 全库摘要自报）：`C:\Users\small\.dsh\.dsh-memory\data\mdcg`，nodes=270，dangling=0。
- 5 个节点 `cg op=status node_id=…` 全部 `ok:true`，`lifecycle_state=active`，`protected:true`
  （protection_reason：importance 0.70–0.85 ≥ 0.7）。
- 盘上文件全部实存：`…\mdcg\contextual\mem_1798040984497_c0ffe5.md` 等 5 件。
- 对照实验（§1 第 4 步）：伪造 id → `node_not_found`，排除「status 无差别回显」的假阳性路径。
- mtime 说明（防误读）：5 件文件 mtime 均为 2026-12-24 12:31:04（同一秒批量触碰，应为维护/重要性重算批处理），
  frontmatter `created_at` 保持原值不变；mtime 晚于 created_at **不构成**内容被改的证据，内容以 CCG 六要素原文为准（§4）。

