## 十八、R461 structural_penetration 双路源猎皆否·0.667 如实保留（诚实闸门）

### 18.1 双路源猎（横向＋纵向·皆无 grounded 源）
- **横向**：236 PRIME 横向关系集实测仅 ORDER/CONTAIN/EQUIV/FEEDBACK（870 条·无 DEPEND/RECONCILE）；consumes_by/guard_by 皆纵向·同 cell/dimension 皆分类标签非方向性关系。无 grounded 横源·不造边。
- **纵向**：H-only 65（LEDGER 54＋ROUND 11·13 横向分量）三通道全否——① ROUND→CRIT ORDER 须判据 derived_by/origin 真实触及该轮（未达顶 15 轮 criteria-index 0 引用）；② ROUND→ROUND ORDER 链仅连连续轮号（缺号轮真无数据）；③ LEDGER/ROUND→MOTHER_RULE 无 declared 归属。无 grounded 纵源。

### 18.2 达顶机制（path-trace 独立印证）
- 达顶轮靠 ROUND→CRIT 判据派生边通顶（R239 被 check_family_cap 派生·24 引用→ORDER→CRIT→CONTAIN→CELL/FAMILY）。未达顶轮（R228-R235 等）断开是**数据真实状态**（有台账登记·无判据派生·轮号缺档）·非派生遗漏。

### 18.3 本轮读数（真实·格未改动）
- structural_penetration **0.667 如实保留**（618/927·无提升·不粉饰）·maturity 0.913。selftest 15 案全 PASS·--check 0 err/0 warn（节点927/边2283·vert0.92/horiz0.737/both0.667）。

### 18.4 元认知（grounded 源猎诚实闸门）
- **抬指标诱惑是真实风险**·grounded 源猎宁报无源不造边·0.667 如实保留是合格交付·直面自我。时间线推断/文件系统事实/分类标签一律≠lineage。
- cg mem_1798087805366_ed14c7·台账 M-296·回流 commit 1b424bc 已推送 origin/main。

