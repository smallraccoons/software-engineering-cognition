# 软件工程认知 · DSH plugin

工程产物闭环审计与多智能体协作纠偏，作为 DeepSeek Harness plugin 暴露 5 个 MCP 工具。

> 状态：**0.1.7 已构建并通过打包自证**（R216：write_points 识别层两处非实例修复——`str()` 恒等包装纳入路径折叠、`no_gate` 报数口径与角色判定对齐，WO 存量无写入器 2→0、无门禁读 11→0；来时路母认知三次变迁落盘 `archive/2026-12-11-R216-来时路母认知与三次变迁.md`；全量门禁 0 ERR / 53 WARN，回归 26/26，收据 PASS@4b44cd3e；逐条处置表见 archive/governance/warn-disposition-R213.md）；npm 可见版本以官方 dist-tags 为准。尚未在无 dsh CLI 的本机环境真装实测，未上架 dsh-market。详见文末诚实边界。

## 它做什么

把「软件工程认知」判据体系从"人记得跑脚本"变成"协议保证可调用"。5 个工具：

| 工具 | 作用 | 副作用 |
|---|---|---|
| `gate` | 跑全量认知门禁，返回退出码 / 缺口 / 容量余量 | 只读 |
| `harvest_status` | 认知队列现状（未落位、可定域 / 不可判） | 只读 |
| `harvest_promote` | 并入外源暂存（默认 dry-run，`apply=true` 才写盘） | 写（显式） |
| `criteria_list` | 列出已登记判据（名 / 格位 / 射程 / 作用域） | 只读 |
| `selftest` | 跑判据反向自证（SC 5 项） | 只读 |

工具名遵循**唯一口径**：所有宿主逐字同名，server 名不作前缀（吸收灵枢 toolPrefix 事故的教训）。包内 `scripts/selftest.mjs` 的 C5 位守这条。

## 架构

```
DSH (cordis)  →  src/index.js   ← ts/index.ts  插件入口（tsc 编译，注入 tools 服务）
                  src/bridge.js  ← ts/bridge.ts MCP stdio 桥（零依赖，2024-11-05 协议子集）
                  python/        引擎子目录（pack.py 产出的脱敏引擎包 + mcp_server.py）
                       └─ scripts/mcp_server.py   5 工具 + S6 工具名口径自证
```

- **TS 是官方范式**：DSH 自身 packages 全是 `src/*.ts → lib/*.js`，本插件用 `tsconfig.json`（NodeNext + strict）+ `tsc` 编译，与灵枢一致。类型约束来自 `@types/node`；optional peer（cordis/dsh-tools）用惰性导入 + 结构类型，干净安装缺 peer 不报错。
- **单一真源**：`ts/*.ts` 是手写真源，`src/*.js` 是 tsc 派生（禁手改）；`audit_tarball.py` 的 A3 位在解包后用 tsc 重编译比对哈希，手改 JS 判红。
- **物理基底**是 Python 脚本，不是 TS 重写的判据——判据体系只有一个真源，TS 侧只做注册与进程生命周期。
- `python/` 由 `build_plugin.py` 复用本仓 `pack.py` 的引擎清单与脱敏投影构建，零重造文件清单。
- **跨项目回执 RF**：`python/scripts/reflow.py` 从 `origin`/`evidence` 派生双向回执；目标侧 `python/archive/.cross-project-receipts.json`，来源侧 `<peer>/.workbuddy/cross-project-receipts.json`。`harvest --promote` 自动写回，`harvest --reflow` 补存量；来源不可用时记 `absent`，不伪造 `reflowed`。

## 安装

```bash
# 发布后（npm）
dsh plugin --profile web add @coco_water/dsh-plugin

# 本地调试（symlink，参照本机 coco-compaction bundle）
ln -s <本目录> ~/.dsh/profiles/web/node_modules/@coco_water/dsh-plugin
# 再把 cordis.patch.yml 的 insert 合并进 <profile>/cordis.patch.yml
```

配置见 `cordis.yml.example`。状态根不写死，跟随会话 cwd。

## 自证

```bash
npm run build                    # tsc 编译 TS 真源 → src/*.js（strict 零错误）
python build_plugin.py --check   # 引擎哈希一致 + 私存零泄漏
node scripts/selftest.mjs        # 结构 / 协议链 / 工具名 / 真实调用 六项
npm pack                         # 出 tarball
python audit_tarball.py <tgz>    # 解包审计：文件齐 / 私存零泄漏 / JS 可从 TS 复现
```

## 诚实边界

- **未真装 DSH 实测**：本机 dsh CLI 不在 PATH（GUI 应用），cordis/dsh-tools peer 包不在 profile 顶层。已实测的是 tsc 编译、npm pack / 解包审计、bridge→mcp_server 协议链、tools/list/call 协议面——不是 DSH 内的加载与模型触发。TypeScript 已按用户要求本地安装（tsc 5.9.3 + @types/node 22），严格模式编译零错误。
- **私存零泄漏**：引擎子目录继承 pack.py 脱敏（alias 表、迁移映射不进包），`build_plugin.py --check` 机检。
- **仓库认知仍挂账**：全量门禁 0 ERR / 53 WARN（R211 基线 95 → R212 71 → R213 59 → R213-b 57 → R214/R215 55 → R216 53；OI 无出处 41→19、WO 无写入器 2→0 与无门禁读 11→0 均为读者/报数口径修复，非补造数据）；约 40 条真实存量（JQ 量纲/MM 未验证/XD 无凭据/ML 格漂移/域分布/G 门禁执行点在流水线/HC 双宿主未实测）、19 条仍无出处的判据、信号 L3/L4 消费边（R76 护栏约束，须人工裁定）、H1=128 外域存量、G5 等长窗口 NOT_DOWN 如实存在，不因打包而清零；逐条处置见 warn-disposition-R213.md；MANUAL/META 项不自评已守。
- **AΩ 机制开关**：`mechanism_enabled=false` 时不产生自主候选，S3 跨源判据为 false；是否授权启用属人裁定，包内不自置 true。
- **上架**：dsh-market 是抓取型 catalog，非上传投稿。0.1.5/0.1.6 已 publish 到 npm 官方源；本版 0.1.7 的发布状态以官方 `dist-tags.latest` 为准（发布后复验）；catalog 条目 PR 与 DSH 真装均未完成，不宣称市场可见。
- **R211 修复边界**：H1 的 128 条外域存量认知改为带期限的可观测存量（新增/到期才判红），G5 纠正趋势改等长窗口 W=15 判定；两者都是判据形态修复，**存量未清零、G5 实测仍 NOT_DOWN**，如实保留交人工归纳，不伪造达标。

MIT · 承袭 `software-engineering-cognition` 认知底座契约 E1–E5。
