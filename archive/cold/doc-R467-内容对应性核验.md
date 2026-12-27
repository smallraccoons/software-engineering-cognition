## 4. 内容对应性核验（5/5 对应）

### 4.1 逐节点对应表

| 台账（取号轮） | 节点 | 节点功能名（盘上原文摘） | 对应判定 |
|---|---|---|---|
| M-280（R426） | `mem_…c0ffe5` | 「manifest 驱动载体内核 carrier_kernel（元机制 SOP·R446·R395『manifest 驱动内核尚未实现——下一期真正的元机制落地』的首个可复算实现）」 | ✓ 与 reflow_to「manifest 驱动载体内核 carrier_kernel，CCG 六要素」逐字对应；六要素（功能名/生效条件/子功能/执行/验证方式/不适用条件）完整 |
| M-281（R427） | `mem_…6cf6ef` | 「对账偏差腿代理认知地位纪律（round_alignment 判据消解——计数差代理量不得升格为欠账数）」 | ✓ 对应「判据消解·对账偏差腿代理认知地位」；tags 含 round-alignment/判据消解/reconciliation-triangle |
| M-281 问题侧（R427） | `mem_…5420cf` | 「growth 台账闭环回流正门路径——alloc_round 取号 token → ledger_append…及取号轮与工作轮两线分叉的结构性认知」 | ✓ 对应「两线分叉结构认知」 |
| M-283（R428） | `mem_…3528d1` | 「矛盾消融五步法（contradiction-dissolution-sop-v1·元机制·reconciliation-triangle-v1 上一层级）」 | ✓ 与 reflow_to「矛盾消融五步法」逐字对应；护照名 contradiction-dissolution-sop-v1 一致 |
| M-284（R450） | `mem_…951e03` | 「实践认知生长拓扑 SOP（R450·两指令统一收束·references/120·护照 growth-topology-sop-v1）」 | ✓ 对应「生长拓扑 SOP」；tags 含 R450/growth-topology-sop-v1，与台账轮号、护照名双重一致 |

### 4.2 内容侧独立佐证（非仅标题）

节点内容引用的 scripts/护照与台账条目所述**同一批产物**：c0ffe5→`scripts/carrier_kernel.py` selftest 8 案；
6cf6ef→`scripts/round_alignment.py` reconcile debt→lag＋selftest 案5b＋护照 version R446→R448；
5420cf→`scripts/alloc_round.py`/`ledger_append.py` 正门四关；3528d1→五步法＋`say_do_alignment.py` 17 案；
951e03→`references/120` SOP＋`abstraction_lattice --write` 876→882 节点。与台账 M-280/281/283/284 正文所述机制一一对得上。

### 4.3 时间线一致性（重要，防误读为「内容篡改/张冠李戴」）

节点 created_at 换算：c0ffe5→2026-12-23 23:49:44；5420cf→12-24 08:53:44；6cf6ef→12-24 09:02:49；
3528d1→12-24 09:29:43；951e03→12-24 09:48:50。这些时刻对应 **git 工作轮 R446–R450**；
台账条目登记于**取号轮 R426–R428/R450**（取号器连续下一号）。两线分叉＝round_alignment 所测「覆盖缺口」本身，
且 M-280 正文明说「本条登记于取号轮 R426…内容对应工作轮线 R446–R447；两线分叉（取号轮滞于 R425 × 工作轮已达
R447）即 round_alignment 所测回流欠账」，M-281 整条即消解此类别错误。节点内容中出现的 R446/R448/R449 字样
正是台账条目所述的工作轮号/护照版本——**两线互证，非时间矛盾**。

