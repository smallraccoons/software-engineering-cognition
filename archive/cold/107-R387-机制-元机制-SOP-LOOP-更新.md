## 5. 机制/元机制/SOP/LOOP 更新判定（R387）

- **机制**：PIL入口(MCP/CLI)、ledger/view、验收(证据/observer/认知回流)、reuse_refs、外部/内部验收分列、remaining_work计划与状态机已到位；容量/执行/声明机制维持。
- **元机制**：自证负例(11)、视图src_hash+幂等、假引用/假复用拒、自测隔离、拓扑after、done证据告警、observer诚实边界、by_id防文本漂移、外部验收单独计数。
- **SOP**：106（PIL操作+口径对齐+外部验收/复用规则）；remaining_work状态机口径在代码中落。
- **LOOP**：PR-001→PR-002 两条真实用户任务经PIL闭环，且PR-002复用PR-001/C-348（复用链出现）；外部价值LOOP仍**未获外部独立验收**；P5继续关闭。
- **仍缺**：外部observer验收、外部MCP practice调用、跨轮/跨任务真实复用（除本条自引用）、P5价值、5项self-health剩余工作实质清零。

