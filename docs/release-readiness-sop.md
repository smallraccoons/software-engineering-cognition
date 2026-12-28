# 发行就绪 SOP（发行前核查表）

来源：R498 三层故障＋brief 归属修复（2026-12-28，.126 测试机实证）。
目标：把「落点错位／引导吞前置／本地补丁依赖」这一类问题在发行时消除——
该类问题在本仓已复现三次（gate 收据、brief 收据、_gate_cached），共同形状是
**写入器在、读取器在，但两者不指同一处**；write_points.py 三件套（写入器＋schema＋
门禁读）只问「义务有没有挂载」，不问「落点同不同」——落点对称是第四件，本 SOP 补上。

## 0. 类定义（本 SOP 防什么）

| 子类 | 形状 | R498 实证 |
|---|---|---|
| C1 落点错位 | 写入器落点根 ≠ 读取器解析根；单体布局（引擎==状态）掩盖，安装态必然分离 | gate 收据（verdict.write→引擎根；TS 端点/_gate_cached/spiral_run 读状态根）；brief 收据（CLI 默认→引擎根；面板读状态根） |
| C2 引导吞前置/缺落点参数 | 引导文案推荐命令但漏人工前置或落点参数（--root/--state），用户照做得落错处 | 「运行 executive_brief.py --write」漏 --root、漏「用户先批准方向契约」 |
| C3 缓存键窄于对象（R210） | 缓存键只覆盖影响缓存答案的部分输入，缓存吃掉修复 | _gate_cached 引擎哈希单侧 vs 安装态裁定亦依赖状态侧输入 |
| C4 本地补丁依赖 | 修复只活在安装副本（cordis.patch.yml 注释），升级即覆盖、重装即丢 | .126 TS 回落补丁＋mcp_server next 补丁 |

判别问句（每修一处必问）：**这个产物换个根读，写入与读取还指同一处吗？
引导照做，落点对吗？缓存键覆盖了全部输入吗？这个修复活得过升级吗？**

## 1. 核查表（按序执行，任一 FAIL 停发）

### R1 落点对称（三件套＋落点对称）
判据：每个有写入器又有读取器的产物，写入落点根 == 读取解析根，或有显式回落链＋诚实来源标注。
机检：audit_tarball.py A6（引擎载荷 R498 修复集双条件）；§3 落点对称矩阵为回归基线。
人工：新增产物即在 §3 矩阵登记（写入器/读取器/回落/判定）。
教训来源：C1。现状：gate/brief/workbench-cache/consumption/init 标记 ✓；spiral_run.py:60 ✗（§4）。

### R2 引导三要素齐全
判据：每条推荐命令的用户可见引导/报错文案，须含 ①前置条件（人工闸门）②落点参数（--root/--state）③产物落点说明（收据落哪、谁读）。
机检：audit_tarball.py A5（锚点＋窗口：G1 TS 端点面／G2 mcp_server next／G3 executive_brief check()）。
人工：新增引导文案按三要素逐条过；A5 锚点清单（§5）变动＝判据契约变更，须人工复核。
教训来源：C2。现状：TS 端点／mcp_server next／executive_brief check() 4 处 ✓（本轮）；治理脚本 40+ 处 --write 引导属单体上下文，见 §4。

### R3 缓存键覆盖（R210）
判据：缓存键须覆盖影响缓存答案的全部输入。安装态「引擎语料哈希」须配「状态侧语料哈希」（state_source_hash）。
机检：mcp_server.py --selftest S23（七态决策表：旧收据缺字段→fail-closed 不可缓存，重跑一次恢复）。
教训来源：C3。现状：_gate_cached ✓（引擎根优先读＋引擎/状态双哈希校）。

### R4 修复-判据配对
判据：每条非实例修复必须有自证/判据条目；无判据的修复会回归。发行 diff 中新增修复数 == 新增自证条目数（同批）。
机检：node scripts/selftest.mjs（C1–C12）＋ python scripts/mcp_server.py --selftest（S1–S23）＋ verdict.py --selftest（18 断言）。
教训来源：本会话 C12a–g／S23 与修复同批新增。现状：✓。

### R5 本地补丁零依赖
判据：发行前，每个已知实例修复（现场诊断／cordis.patch.yml 注释清单）必须二态之一：已 promoted 到真源（ts/ 或 scripts/ 且进 tarball），或已挂账（owner＋due＋evidence，处置册）。发行不得依赖任何安装副本的本地态。
机检：现场机 cordis.patch.yml 注释清单 vs tarball 内容逐条对照（人工；.126 本机不可达，标「待现场复核」）。
教训来源：C4。现状：补丁① TS 回落→已进 0.3.3 tarball ✓（装 0.3.3 后补丁注释可作废）；补丁② mcp_server next→已进仓根真源，随裁定 A 进包（此前 .126 须保留补丁）。

### R6 引擎载荷范围裁定
判据：包 python/ 与仓根 scripts/ 的漂移须显式裁定（A 全量 build_plugin／B 中间态照发／C 回退 0.3.2），漂移清单逐项过目。发行不得带未裁定漂移。
机检：python build_plugin.py --check（漂移清单）；audit_tarball.py A6（R498 修复集双条件——中间态判红）。
教训来源：ENGINE-SCOPE 挂起（12 项漂移）。现状：待裁定。

### R7 tarball 审计全绿
判据：audit_tarball.py A1–A6 全 PASS。A5/A6 为 R498 新增——当前 tarball（引擎未裁定）A5 必 FAIL，这恰是 SOP 生效：它告诉你「发行需裁定 A 或显式豁免」。
机检：npm pack && python audit_tarball.py <tgz>。
现状（2026-12-28）：A1–A4 PASS；A5 FAIL（G2/G3 引擎引导旧）；A6 PASS（四标记全缺＝R498 前引擎，基线一致）。→ 发行阻断，需裁定 A。

### R8 同类扫查矩阵归档
判据：修 C1 类缺陷必须扫查全部 writer/reader 对同形状（本会话：修 gate/brief，查出 spiral_run.py:60）。扫查矩阵随发行说明归档于本 SOP §3，每对给判定。
现状：§3 矩阵（2026-12-28 审计）。

### R9 版本/changelog/README 一致
判据：package.json 版本、README 排查条目、本轮修复说明同源；README 三层排查条目与修复同批更新。
机检：人工（版本号无机源）。现状：README ③ 含 brief 纪律 ✓。

### R10 递归复检（M3）
判据：每轮验证至少抽查一条历史声称，记录是否仍成立；不成立的声称降级/改写（verify-claims）。
本轮抽查：「verdict.write 恒写引擎根」——代码复核（cognition_gate.py:8227 注释＋verdict.py 实现）✓ 成立；「S23/S19 通过」——本轮 fresh 跑复核 ✓。

## 2. 发行执行序（裁定 A 后）

1. `python build_plugin.py`（引擎全量同步，消 12 项漂移）
2. 全套自证：verdict 18 断言／mcp_server S1–S23／包 C1–C12／`build_plugin.py --check`
3. `npm pack` → `python audit_tarball.py <tgz>` A1–A6 全绿
4. R5 本地补丁对账（现场机 cordis.patch.yml 清单 vs tarball）
5. R8 扫查矩阵归档＋R9 一致性＋R10 递归复检
6. 发布（NPM_TOKEN/GH_TOKEN；用户显式闸门，暂不发布）

## 3. 写入器/读取器落点对称矩阵（R8 基线 · 2026-12-28 审计）

| 产物 | 写入器落点 | 读取器解析 | 判定 |
|---|---|---|---|
| gate 收据 .gate-verdict.json | 引擎根（verdict.write 不传 root） | TS 端点：三级回落 ✓／_gate_cached：引擎优先＋状态回落 ✓／journey_review：引擎根 ✓／spiral_run.py:60：状态根 ✗ | 部分 ✓（spiral_run 待裁定） |
| brief 收据 .executive-brief.json | CLI 默认引擎根（陷阱；写侧 nudge 已发） | TS 端点：状态根 only（用户裁定：不打引擎回落）✓／引导：两形态＋--root ✓ | ✓ |
| 方向契约 .direction.json | 人工写（状态根） | derive/mcp_server 读状态根 ✓ | ✓ |
| workbench-cache | 状态根 | 状态根 ✓ | ✓ |
| consumption 登记流 reuse-engagement.jsonl | 状态根（append-only） | 状态根 ✓ | ✓ |
| init 标记 .cognition-init.json | bootstrap（状态根） | TS 端点三级③ ✓ | ✓ |
| state.json／.sink-ledger.json | bootstrap（状态根） | gate 读状态根 ✓ | ✓ |

## 4. 已知问题清单（已上报·待裁定·不越权修）

1. **spiral_run.py:60** `VERDICT = STATE/archive/.gate-verdict.json` 从状态根读判定，
   而 gate 写引擎根→镜像安装态同类错位（R245 注释示此家族有先例）。仓治理脚本、
   非 DSH 插件路径。**已上报，是否修待用户裁定。**
2. **治理脚本 40+ 处 --write 引导**（flywheel/growth_loop/journey_review 等
   「须 python scripts/X.py --write」）：单体上下文（引擎==状态）无错位；
   安装态使用则属 C2 同类陷阱。本轮不扫查（影响面裁定留人）；若治理脚本进插件面，须过 R2。
3. **.126 现场态**：cordis.patch.yml 两处本地补丁＋方向契约草案（attention_rule 为
   占位「…」）——本机不可达，标「待现场复核」（verify-claims guard：reported ≠ verified）。

## 5. A5 锚点契约（判据维护）

A5 锚点是跨新旧版本稳定的短语；**改锚点＝改判据契约，须人工复核并同批更新本节**：
- G1：`--write --root`（src/index.js 全文）＋`function readBriefSnapshot`（函数体抽取锚）
- G2：`由用户批准`（mcp_server.py，220 字符窗口）
- G3：`定义方向后运行`／`总情简报缺失`（executive_brief.py，160 字符窗口）

A6 标记：`state_root`（verdict.py）／`state_source_hash`（mcp_server.py）／
`state_root=str(root)`（cognition_gate.py）／`收据归属＝派生源`（executive_brief.py nudge）。
