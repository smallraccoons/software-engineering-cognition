## 3. 生命周期推广：reference 全自动样本 + 广度和深度

| 载体 | 已存在的生命周期机制/信号 | 缺口 | 当前深度 |
|---|---|---|---|
| **references（样本）** | 准入 register/baseline；use `.ref-access.jsonl`；review verdict/review_at；rotate/cold；promote auto；retire auto；quality docnum/锚点 | warm读取未埋点；语义老化未自动；review R395未到期 | **全链自动可逆/可审计**（首个完整样本） |
| docket（案卷） | open→decided→reviewed→closed（R380 close_case）；到期队列/WIP；预测结算 | 无统一 lifecycle ledger/复审期自动提醒（有到期队列） | **中**（状态机已有） |
| criteria（判据） | born_from（124/153）、ablation idle、hungry、merge候选 | 无准入/复审/退役/替代登记；无使用次数 | **低~中**（多散点信号） |
| growth C/N/D/R | append-only 出生/修正/失败回流；borrowed_from | 无 review/retire/superseded_by；条目永久 | **低**（静态账本） |
| 机制族/矩阵 | 族成员/覆盖/合并候选 | 无生命周期事件 | **低** |
| 经验/PIL台账 | intake→deliver→decide→closed；reuse_refs | 无复审/退役；外部observer0 | **中**（任务级闭环） |

- 结论：**reference 生命周期闭环样本已成立并自动化**；“所有认知都有生命周期”目前是**协议已打样、推广起步**，不能称全认知已落地。
- 推广路线（下一期）：抽通用生命周期协议/事件模型（`register/review/use/promote/retire/supersede`，同一格式：state/owner/review_at/use_count/backup/evidence）；先选 **criteria** 做第二载体（born_from 已有，补 register/review/retire overlay 与 gate row），再推广到机制族/growth 条目；每加一载体必须配 selftest+gate+可恢复，不以“有字段”冒充生命周期。

