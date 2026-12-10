# ρ5 脚本化自检 · 跨项目/跨轮回归台账（R40）

> ρ5 定义（`SKILL.md` 状态轴）：脚本化自检且跨轮实跑。自评上限纪律：**本 skill 不自判 ρ5 满格**，须人工裁定。本台账只记录可复现样本，不替用户翻位。

| 样本 | 域/项目 | 载体 | 实测 | 判定 |
|---|---|---|---|---|
| S1 | 标书工程 `bidsale`（2026-11-24） | 冷存 R7/R11：宜昌大桥 + 海南路网两项目联合审计 | 跨项目样本真实，但 gate 未在第二个项目完整跑通 | 进行中，非满格 |
| S2 | 游戏 `floating_mirror`（2026-11-25） | `docs/practice_cognition_principles_index.md`（R1–R386）+ `meta_cognition_analysis_v1.2.311.md` | 实读 7 源交叉，本轮 6 项母题全部继承而非重造；**未在该项目运行本插件 gate** | E1 继承证据，非 ρ5 门禁回归 |
| S3 | 软件插件自身跨轮（R33→R40） | gate / hook_failopen / self_guard / watchdog_lock / concurrent_alloc | 每轮全量复跑，负样本 4+7+3+3 判红；同一母题（作用域错位）跨 4 轮复发 | 跨轮实跑成立，跨项目仍缺 |
| S4 | 跨 skill 语义扫描（R40） | `cognition-infra/mechanism_scan.py --check` | 21 skill 扫描、声明 1/成对 1/缺口 0、4/4 负样本判红 | 跨 skill 非跨项目，作 E2 旁证 |

| S5 | 游戏 `floating_mirror` 项目内实跑（2026-11-25 19:45–19:5x） | P2 副本 `D:/pythonWorkSpace/projects/floating_mirror/.workbuddy/skills/software-engineering-cognition` + 真实事件 `docs/practice_cognition_log.md#v1.2.321`；域 `game-floating-mirror`，round-54 / token=7b00b6c7 | ① 载体：`--skill-dir` 可移植，补 archive 权威源+state+rollback 快照后独立可执行；② 判真：gate 同一样本复跑 EXIT 1→0（errors 33→0，未降阈值，根因=副本缺 archive 权威源/快照，非工具缺陷）；终态 EXIT=0、errors=0、3 WARN；collision_scan EXIT=1 为历史 R40 同号（如实）；全量负例 16 组全绿（hook_failopen 4/4、watchdog 3/3、concurrent 3/3、self_guard 8/8、a4 5/5 等）；③ 复现：命令+双输出+负例输出落 `docs/rho5-evidence/` | **E2 跨项目代理**：三条件（可移植/可判真/可复现）机械成立；阶段③人工核验与翻位待 R2，本行不写 E3、不翻 ρ5 位 |

**用户裁定（2026-11-25 15:25:15）**：接受 E2 代理、**不标满格**。严格口径仍记为未正式。

**用户 R2 签收（2026-11-25 · R55）**：「全部签收」裁定覆盖 `R2-待签-S2S3取证包.md#待签项2`——S5 的 E2 跨项目代理由用户正式签收，AI 按裁定把 `SKILL.md` ρ5 位从 `✗` 翻为「E2 代理（P2 S5，用户 R2 已签收，未正式）」。签收边界：仅 P2 `floating_mirror`、仅 S5 本次证据，不外推到其它项目，不写 E3、不自评满格；严格口径仍非 ρ5 满格（第五位仍 0）。签收人＝用户（R2 终判），录入人＝AI（只执行裁定字面，不代判可推翻观测）。

**当前 ρ5 = ✗（严格未达）**：跨轮脚本化实跑成立（S3），但**没有第二个真实项目上完整跑通本 gate**（S2 只做认知继承）。按 R301 三阶段，ρ5 须阶段③全链路人工核验才能翻位。

**推荐处置（须 R2）**：① 若接受「跨 skill 语义扫描 + 游戏域继承」作 cross-context 代理，可把 ρ5 从 ✗ 升为「E2 代理、未正式」；② 若坚持严格跨项目，须在第二个项目实际部署 `cognition_gate.py` 并留 EXIT 记录。本轮不代判、不自评满格。

| S6 | 标书工程 `bidsale`（江西水路，2026-11-25 · R56） | P3 副本 `D:/纵横天下-A0C964/华为家庭存储/My_Document/05-工作文件/电科智能-工作文件夹/04-临时任务/2026-11-4-江西水路数字化转型投标/bidsale/.workbuddy/skills/software-engineering-cognition` + 真实事件 `docs/ops/认知插件演进方向审视...R30-v1.0.md`；域 `bid-jiangxi`，副本内独立取 round-58 / JR-055（非复制主插件号） | ① 可移植：副本在 P3 项目根 `--skill-dir` 独立执行，gate EXIT=0；② 可判真：三本台账真实五类（非复制），全量 17/17 负例全绿；**同一样本判真注入**：注入未取号写入→gate EXIT=1（G31 R56 硬判红）→移除注入→EXIT=0，落 `docs/rho5-evidence/rho5-P3-fix-DEFECT.txt|REPAIRED.txt`；③ 可复现：gate R1/R2 双输出 JSON+txt、17 组负例逐类输出、collision JSON 均落盘 | **E2 跨项目第二样本（阶段①②完成）**：阶段③人工核验与翻位待 R2；本行不写 E3、不翻 ρ5 满格（第五位仍 0） |

**R44 落地预案（阶段①②已执行，阶段③待 R2）**：`references/38-rho5跨项目回归预案.md` 固定了 P2=`floating_mirror` / P3=`bidsale` 的前置核验、三阶段步骤、最小证据包字段与失败回滚。S5（P2）已按预案完成阶段①载体部署（副本 `D:/pythonWorkSpace/projects/floating_mirror/.workbuddy/skills/software-engineering-cognition`，域 `game-floating-mirror`，round-54）+ 阶段②实跑取证（`docs/rho5-evidence/`），三条件机械成立、E2 代理；**阶段③人工核验与翻位未做**，用户 R2 签收前本台账保持「严格 ✗ + E2 代理、不标满格」。P3=`bidsale` 未推进。
