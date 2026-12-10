# Skill 深审矩阵与边界（R44）

> 用户口径里的「23 个 skill」在本机实测为 **24 个目录 = 21 活 skill + 3 个 `.bak-*`**；bak 单列，不算活体。
> 本文只做**结构级复核 + R42 深审结论指针**，不宣称本次重新完成 21 份语义深审，也不把「有脚本」等同「判据转正」。

## 一、计数口径

- 目录：`C:/Users/small/.workbuddy/skills/` 下 24 个（2026-11-25 15:58 实测）。
- 活体：21；bak：3（`collab-topology-audit.bak-20261117-1340`、`...bak-20261117-1415`、`proposal-first-draft.bak-20261118-1416`）。
- R42 已做逐一深审（认知型 5 + 工具型 16 + 3 bak 单列）；R44 只复核载体与分类边界，防止复述漂移（M-05）。

## 二、矩阵（结构级事实为本次实测；分级沿用 R42）

| # | Skill 目录 | SKILL.md | 脚本数 | references | R42 分级 | 本轮边界 |
|---|---|---|---|---|---|---|
| 1 | baoyu-wechat-summary | Y | 0 | Y | 内容生成（R42 撤回「认知型」误报） | 不补判据 |
| 2 | bid-tech-proposal | Y | 22 | Y | 认知判据型：三件套+M5+回流齐 | 成熟；本轮改 `seqcheck2.py`/`23 §6.6` |
| 3 | collab-topology-audit | Y | 2 | Y | 回流齐，缺三件套/M5 | R41 已补 MANUAL 载体；行为位仍 false |
| 4 | collab-topology-audit.bak-20261117-1340 | Y | 1 | Y | bak 单列 | 不计活体 |
| 5 | collab-topology-audit.bak-20261117-1415 | Y | 1 | Y | bak 单列 | 不计活体 |
| 6 | delivery-no-pseudoblock | Y | 0 | N | 工具型 | 结构级通过 |
| 7 | docx | Y | 2 | Y | 工具型 | 结构级通过 |
| 8 | pdf | Y | 11 | N | 工具型 | 结构级通过 |
| 9 | ppt-craft | Y | 12 | Y | 回流齐，缺三件套/M5 | 版面余量是排版留白，R37 误报已撤回 |
| 10 | ppt-master | Y | 81 | Y | 工具型 | 结构级通过 |
| 11 | ppt-to-plan-docx | Y | 0 | N | 工具型 | 结构级通过 |
| 12 | pptx | Y | 15 | Y | 工具型 | 结构级通过 |
| 13 | prd-closure-audit | Y | 0 | N | 工具型 | 结构级通过 |
| 14 | proposal-first-draft | Y | 1 | Y | 三件套+回流齐，缺 M5 | 不代判转正 |
| 15 | proposal-first-draft.bak-20261118-1416 | Y | 1 | Y | bak 单列 | 不计活体 |
| 16 | season-wx-cli__skillhub | Y | 0 | Y | 工具型 | 结构级通过 |
| 17 | software-engineering-cognition | Y | 6 | Y | 认知判据型：三件套+M5+回流齐 | 成熟；本轮改取号/碰撞/预案 |
| 18 | wechat-cli__skillhub | Y | 5 | Y | 工具型 | 结构级通过 |
| 19 | wechat-cli__user_514405d2__skillhub | Y | 7 | Y | 工具型 | 结构级通过 |
| 20 | wechat-public-cli__skillhub | Y | 0 | N | 工具型 | 结构级通过 |
| 21 | wechat-wcdb-local-extract | Y | 4 | N | 工具型 | 结构级通过 |
| 22 | weixin-mcp__skillhub | Y | 0 | N | 工具型 | 结构级通过 |
| 23 | weixin__skillhub | Y | 1 | N | 工具型 | 结构级通过 |
| 24 | wx-cli-win | Y | 0 | Y | 工具型 | 结构级通过 |

## 三、边界与不代判项

1. **深审 ≠ 判据转正**：认知型 5 个中只有 2 个三件套+M5+回流齐；其余缺项须 R2 裁定是否补，不因「逐一深审」自动齐备。
2. **不给无辜 skill 补机制**：`baoyu-wechat-summary` 因含「螺旋」被初判认知型，R42 已撤回；本轮维持撤回。
3. **载体 ≠ 行为**：`collab-topology-audit` 的 MANUAL 判据载体在 R41 恢复，但 R3/R7 行为位仍 false（R8 裁定）；本轮不翻位。
4. **bak 不参与活体统计**：3 个 `.bak-*` 保留冷存，不作为迁移模板，也不计入「21 skill 语义扫描」分母。
5. **结构级通过的边界**：脚本数只证明载体存在，不证明脚本在该 skill 的任务中被消费；参数消费对账由各 skill 自己的 doctor 类校验负责。

## 四、复判触发

- 用户点名某个工具型 skill 要升为判据型；
- 新增/删除 skill 导致 21/24 计数变化；
- 某 skill 的判据出现合法率>50% 实测；
- bak 目录被误当活体或活体被误当 bak。
