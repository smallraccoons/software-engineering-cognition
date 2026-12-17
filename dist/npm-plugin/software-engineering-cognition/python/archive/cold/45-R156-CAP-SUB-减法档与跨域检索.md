## 15. CAP-SUB 减法档与跨域检索（R156 / R157）

> **压缩态**（R157）。全文逐字见 `archive/cold/45-附录-实例机制_决策参照物_减法档.md` §15。判据：CAP / GEN / MM / REF / G2。

| 机制 | 落点 | 判据 |
|---|---|---|
| 家族上限 | 单族 ≤12；CRITERION×CONTAIN 实测 16 | G2 / CT |
| 压缩态主文件 | 主文件只留「判什么」，细节移出 | REF / CAP |
| 生成器派生 | `gate_spec.py` → `skill_gen.py` → GEN 区块，禁手改 | GEN（EXIT=1） |
| 分卷冷存 | 历史/详情进 archive，主文件留可解析指针 | REF / A3 |

协同链：**上限触发归并 → 压缩态 → 生成器派生 → 超阈值分卷冷存 → 指针可解析 → 全程记账**。

- **为什么第一次检索不到（三层）**：①检索量错位——拿症状词匹配解法命名，词表交集为空；②统一语言（J 与 O×R 格）建了只用于分类登记、未接检索边；③沉淀缺格坐标，只能回落词匹配。
- **MM 机制命名律**：可迁移机制须有 ①族名 ②格坐标 ③别名集 ④迁移边界；缺一＝**匿名机制**（实例泄漏的镜像：一个绑死宿主，一个各域各起一名）。表 `archive/.mechanism-map.json`，检索 `scripts/xdomain.py`（格优先，词/启发式为降级且须声明）。
- **假绿机制化**：判据须声明 `quantum`（existence/coverage/conserve/consume/structure/unknown）；存在性类须说明 `why_existence_ok`，否则「存在性冒充结构完整性」会复发（G1–G6 零执行器仍报通过即实例）。
- **减法识别律**：可读载荷下降却无 `compress/migrate/reclaim` 记账 → WARN；手工减法须 `--note` 申报，字节数由台账前后差**实测**，不由申报人自报。
- **归并建议器**（`scripts/merge_advisor.py`）：体量集中度 / 累积节（节内轮次标记 ≥3）/ 引用度（0 引用）三量**分报**，给候选与预估回收字节，不代判；接 CAP 出口（`rotate_no_target` 时给可压 Top3）。R157：45 号 §13–15 压缩态化 + 分卷冷存 → references 189,092→175,213 B（余 10.81%→17.35%）。**R158 复查更正**：13,879 B 是**申报值**，同次运行的 `readable_delta` 为 0（工具量 run 内差，看不见轮间手改）；且压缩后原文仍在主文件——主文件与冷存档重复 9,440 B，§15 同号重节、表格行被切断。故 R158 删残留原文 −10,931 B，并把审计量改成**跨轮差 + 重复块 + 知识守恒**（`reduce_audit.py`）。
- **判据输入软引用化**：`spec`（`.gate-spec.json`）→ `inline`（报硬引用）→ `none`（jud undefined）；门禁按消费强度 `active`/`delegated`/`declared_only`→UNPROVEN。
