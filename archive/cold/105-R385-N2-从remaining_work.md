## 2. N2：从remaining_work选1项——coupling“未建观测”→已建

- 修改 [self_health.py](<D:\pythonWorkSpace\software-engineering-cognition\scripts\self_health.py>)：新增 `_coupling_profile()`，从`scripts/*.py` AST 的本地模块import图计算：
  - 模块数/边数、fan-in最大、fan-out最大、Tarjan SCC循环依赖组；`_src_hash`纳入scripts源码（源码变→耦合读数须重算）。
- 实测：**160模块 / 345条本地依赖边**；fan-in最高 `paths=102`，fan-out最高 `cognition_gate=89`；**循环依赖4组**：9模块大SCC（active_cognition_loop/budget_action/cognition_gate/cognition_loop_ext/collision_scan/deep_absorption/growth_loop/ledger_append/spaces）、harvest↔harvest_external、install_receipt↔pack、ledger_paths↔paths。<!-- @quote R385 -->
- self_health：10维 **ok5 / warn5 / crit0 / unknown0**，`missing_world_dims=[]`（原4 warn+1 unknown）。coupling状态=warn（4组循环）并重新进入remaining_work；`self_health --selftest` 4 PASS。
- 意义：**“缺观测”已补**（从unknown变为有读数可失败）；但**“观测到4组循环”是新的已知缺口**，进入队列，下一期再选1项有界处置。不在本轮顺手改import循环（大手术，需单独设计+回归）。

