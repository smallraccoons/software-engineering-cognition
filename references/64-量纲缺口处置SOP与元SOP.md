# 量纲缺口处置 SOP 与元 SOP（R319 补充）

> 权威载体：`scripts/dimension_reflow.py`（SOP 执行器）+ `abstraction_lattice.py#validate`（元门禁消费）+ 本文（声明载体）。
> 状态载体：`archive/.dimension-reflow.json`、`archive/.abstraction-lattice.json`。

## 1. 用户纠正：暴露问题 ≠ 处置问题

R319 初版把 ORDER/DEPEND/RECONCILE 的缺口报成 WARN + 饥饿触发，用户指出这只相当于暴露问题，
处置流程、回流、元 SOP 与新认知对原有实践的反向优化均缺失，属于"陷入不可知、害怕解决问题"。
本轮按用户要求从**最小问题**入手：三类量纲的权威源其实都现成存在，缺口是提取器没接上，
不是"不可解"。规模控制住（纯派生、不造族、不改宿主），在实践里继续发现新问题。

## 2. 三类缺口的最小处置（真实来源，不伪造边）

| 量纲 | 权威源 | 实测派生 | 原缺口根因 |
|---|---|---|---|
| ORDER | `growth-ledger.md` 195 个 `## Rnnn` / 405 条 `**K-num（Rnnn）**` | 315 条同轮相邻边 | `cognition_graph.py#L177` 因 H-* 无轮号而跳过；台账轮号锚未被抽象层消费 |
| DEPEND | `.criteria-index.json` 的 `consumes`（58 条） | 101 条载体→判据边 | 原提取器按"判据 id"正则匹配，而真实值是 H-id / references/N / 路径 / 列表字面量（口径错配） |
| RECONCILE | `.mechanism-map.json` 的 MM-13 双表征互证成员 | 13 条族→成员边 | 成员只用于族容量统计，未升为结构⇄内容对账边 |

处置后 AL 的量纲缺口 WARN 消失；`check_dimension_reflow` 报 ORDER 315 / DEPEND 101 / RECONCILE 13，0 err。

## 3. 处置 SOP 六步（每步可复算）

- **D1 detect**：从权威源读缺口与规模，不拿上一轮 WARN 自证。
- **D2 locate**：为每类缺口定位唯一权威源；无源即判红，不以"WARN 挂起"冒充处置。
- **D3 construct**：派生带 `evidence` 与 `source` 的边候选；只产声明，不写 AL 状态（单一写入器纪律）。
- **D4 verify**：候选先做正例自验，非法量纲 / 空证据判红。
- **D5 reflow**：AL 合并重算，缺口 WARN 必须下降；不下降即未闭环。
- **D6 reverse**：反向优化原有实践，并检查落点路径与锚点**真实存在**（空宣称判红）。

## 4. 元 SOP 四步（改 SOP 的 SOP）

- **M1 反例定位**：定位 SOP 哪一步未收敛（无源 / 验证失败 / 缺口未降 / 反向落点悬空）。
- **M2 接口升级**：改产生层接口而非逐实例补边。本轮实例：DEPEND 提取口径从"判据 id"改为
  `consumes` 的真实四种形态；台账条目粒度从 INSTANCE 归位为 MECHANISM，并加 ROUND 层次商。
- **M3 重放收束**：同一组权威源重跑，确认旧缺口消失且不产生恒真（负例仍被抓出）。
- **M4 认知回流**：改法写回 D/M 账与本文，换人可复现。

## 5. 反向优化原有实践（新认知→旧实践）

| 落点 | 反优化内容 | 真对账 |
|---|---|---|
| `references/36-容量轮转SOP.md` | 步骤补 ORDER 关系量纲与轮号锚 | 路径存在 + 含"复验"锚点 |
| `references/52-方法论loop与写作逻辑链.md` | 四段 loop 的 ORDER 前向边与 FEEDBACK 回边分列 | 路径存在 + 含"回流"锚点 |
| `scripts/cognition_graph.py` | 保留不造 H-* 轮号的边界；ORDER 由台账轮次在抽象层派生 | 路径存在 + 含 SAME_ROUND 锚点 |

## 6. 新实践中继续发现的问题（如实保留，不伪装）

- 合并后具象/抽象比一度 18.84（台账条目原标 INSTANCE）→ 已按 M2 归位为 MECHANISM 并加 ROUND 层次商，WARN 消失。
- 剩余孤岛 14 个：其中可归位（格坐标已有族却未挂接）判红；格空缺导致的真孤岛只报数，
  **不为凑格造族/造边**（与用户硬边界一致），留作下一个最小问题的候补。
- `active_cognition_loop.py` 新增动作曾在 `mine()` 硬编码 support 字典上 KeyError → 已把 support 移入 `ACTION_SPECS` 并由 selftest 守护（产生层修复，非实例补丁）。

## 7. 运行入口

```bash
python scripts/dimension_reflow.py --write
python scripts/dimension_reflow.py --check
python scripts/abstraction_lattice.py --write
python active_cognition_loop.py --execute dimension_reset --execute lattice_refresh
python cognition_gate.py --json | jq '.rows[] | select(.item=="DR" or .item=="AL")'
```
