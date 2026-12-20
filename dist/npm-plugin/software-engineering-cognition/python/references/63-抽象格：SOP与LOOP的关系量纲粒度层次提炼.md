# 抽象格：SOP 与 LOOP 的关系量纲 / 粒度 / 层次 / 主次提炼（R319）

> 权威载体：`scripts/abstraction_lattice.py`（机制）+ `cognition_gate.py#check_abstraction_lattice`（元门禁）+ 本文（声明载体）。
> 状态载体：`archive/.abstraction-lattice.json`。

## 1. 缺陷量与判据量

- **缺陷量**：既有 SOP/LOOP 提炼停留在具象层——`references/36` 是步骤名，`references/62` 是脚本名，
  `references/52` 是四段文字。`cognition_graph` 已有 41 节点 / 756 边，但边只用于统计中心度，
  没有上升为可复算的关系量纲；关键节点靠数量，缺少"拓扑承重"判据；跨层判定（族层判据管实例层缺陷）
  没有 bridge 声明，量纲错配不可见；前向步骤串常被叫作 loop，实际没有回边。
- **判据量**：节点四元组（视角 / 层次 / 粒度 / 量纲）完整；边有 6 类关系量纲与复算 evidence；
  key 节点同时满足拓扑承重（割点或介数）+ support≥3 + basis 非空；跨粒度边有 bridge 映射；
  LOOP 必须有 FEEDBACK 回边；量纲缺口与孤岛作为饥饿触发，不伪造边凑全。

## 2. 四个控制维度（从具象升到结构）

| 维度 | 数学 / 拓扑含义 | 在本插件的落点 | 缺失后果 |
|---|---|---|---|
| 层次 LEVEL | 偏序商：INSTANCE < MECHANISM < FAMILY < MOTHER_RULE | 认知节点 / 判据 / 19 族 / X-D 裁定 | 把执行层与创作裁定混为一谈 |
| 粒度 GRANULARITY | 判定对象的物理量粒度；跨层边须给出映射规则 | 节点声明 + 边 `granularity_bridge` | 族层判据测实例层缺陷，量纲错配 |
| 量纲 DIMENSION | 边的类型代数：ORDER/DEPEND/RECONCILE/CONTAIN/EQUIV/FEEDBACK | 由 `cognition_graph` 既有边类型映射 | 无法区分 SOP 与 LOOP，关系不可归纳 |
| 主次 ROLE | 图的结构承重：割点 / 介数 / 回边控制点，而非出现次数 | `topology_basis` + support + basis | 计数冒充提纲，关键节点退化为标签 |

**核心推论**：support 是**基数**，割点/介数是**拓扑量纲**，两者不可互替。
上一轮 `active_cognition_loop` 只用 `support≥3` 作 key 判据，能防"无依据"，但不能防"无骨架"；
本轮补拓扑承重，是对同一母规则（判据量对齐缺陷量）的**量纲升级**，不是加严阈值。

**SOP 与 LOOP 的根区别**：
- SOP = 前向边（ORDER/DEPEND/CONTAIN/EQUIV）的归纳，是路径；
- LOOP = 含 FEEDBACK 回边的连通分量，是环；
- 纯前向却自称 loop = 伪闭环，判红（与 R318 "产计划不等于执行"同构）。

## 3. 复用既有 loop / SOP（防重造）

| 既有载体 | 复用什么 | 本机制只补什么 |
|---|---|---|
| `scripts/cognition_graph.py` | 41 节点 / 756 边 / 5 类可复算边 + 中心度 | 把边类型映射为关系量纲，不改图、不手填边 |
| `archive/.mechanism-map.json` | 19 族格坐标与别名检索（MM 命名律） | 用格坐标作族层 dimension，不另造族 |
| `references/36-容量轮转SOP.md` | 取数→推荐→副本模拟→裁定→执行→复验 | 补步间关系量纲与粒度 bridge |
| `references/52-方法论loop与写作逻辑链.md` | 产出→观测→归因→回流 四段 loop | 以 FEEDBACK 回边区分真 LOOP / 伪 LOOP |
| `scripts/active_cognition_loop.py` | EXECUTE / REFLOW / DECISION 执行收据 | 加抽象饥饿触发，不重复执行器 |

`validate()` 对复用清单判红：路径不存在、缺 role/gap_filled、条目数<3 均不通过。

## 4. 元思考：对"思考"本身的结构化声明

每个 key 节点必须声明四元组：`view`（观察视角：执行/消费/治理/元）× `level`（层次）
× `granularity`（判定对象粒度）× `dimension`（关系量纲）。
这是把"元思考"从形容词变成**可机检的声明载体**：缺任一项即"匿名提纲节点"，判红。

**主动提炼的保障机制（元机制）**：把三类饥饿接入 `active_cognition_loop` 的触发器——
`abstraction_starvation`（具象/抽象比>3）、`relation_dimension_gap`（≥2 类量纲无可复算来源）、
`pseudo_loop`（声明回环但无 FEEDBACK）。触发后走既有出口纪律：消费 / 退役 / waive 三态，
无出口候选不进权威层（吸收游戏实践 AP4 防原则通胀）。

## 5. 实测提示（不造假）

构建时（R319）观测 199 节点 / 555 边 / 46 key / 34 SOP / 1 LOOP<!-- @quote R319 -->；
边量纲只覆盖 `CONTAIN / EQUIV / FEEDBACK`，`ORDER / DEPEND / RECONCILE` 在现有语料中
**没有可复算来源**。因此不伪造边凑全量纲，而是登记为 WARN + 饥饿触发；
这本身是"量纲缺失"的量化证据，后续若补足证据载体，由派生链自动重算，改源不改派生件。

## 6. 运行入口

```bash
python scripts/abstraction_lattice.py --selftest
python scripts/abstraction_lattice.py --write
python scripts/abstraction_lattice.py --check
python active_cognition_loop.py --execute lattice_refresh
python cognition_gate.py --json | jq '.rows[] | select(.item=="AL")'
```

## 7. 诚实边界

- 本机制只补抽象接口，不替 `cognition_graph` 造图、不替 `active_cognition_loop` 执行；
  主次裁定是**拓扑结构判定**，不是价值裁定；删族/改阈值等创作裁定仍留人走 D 账。
- 介数用有界采样（前 60 节点）计算，避免大图 O(n³)；这是**近似量纲**，
  报告中不得冒充精确 betweenness。割点判定是精确的。
- 量纲缺口与孤岛是 WARN，不会被伪造成 ERROR 消失；是否补足证据须走产生层。
