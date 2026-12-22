## 2. PIL project 字段与跨轮复用

- intake 新增 `project`（旧记录默认 `unassigned` 兼容，不回改历史）；view 增 `projects` 计数；PL row 增 `projects` 数；MCP/CLI 同步。
- **PR-003**（source=user，requester=user R388，**project=software-engineering-cognition**）：用户本轮任务；5条验收；intake→deliver→decide accepted；observer=assistant；cognition_ref=C-350；**reuse_refs=[C-349, PR-002]**（跨轮复用首例：引用上一轮认知与已验收任务）。
- 视图：n=3，accepted=3，closed_with_learning=3；projects={unassigned:2, software-engineering-cognition:1}；**external_acceptance=0，assistant_acceptance=3，reused_decisions=2**；overdue=[]。<!-- @quote R388 -->
- 边界：PR-003为真实用户指令任务，但observer=assistant；外部独立验收仍0，外部MCP practice调用仍0；reuse只证明跨轮引用链，不是价值证明。

