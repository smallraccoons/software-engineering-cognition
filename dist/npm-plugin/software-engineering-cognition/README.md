# 软件工程认知插件

让 AI 干过的活，变成下次能自动复查的规则。

它不替你写代码，也不替你做决定。它做的是一件更容易被忽略的事：**把"这次为什么错、错在哪一层"记下来，变成下一次能自动检查的规则**，让同类错误不再反复穿透。

**适合你，如果**——同类问题反复出现；多人或多个 AI 协作时互相覆盖；你想知道"检查全绿，为什么交付仍不合格"。

**不适合你，如果**——你只要一个写代码的工具。它不写业务代码，也不替代投标 / PRD / 文档交付类工具。

**它能做的**：跑认知体检并给出缺口清单；列出已登记的判定规则；把反复出现的母题沉淀成新规则（默认只演练，`apply=true` 才写盘）；跨工具逐字同名调用，结果可复核。

**它明确不做的**：不自动替你合并有冲突的判断（判断权留给人）；不把项目真实正文 / 客户数据打包外传；不承诺"自动闭环、自我进化"。

**状态与安装**：

- 以 npm 官方 `@coco_water/dsh-plugin` 的 `dist-tags` 为准，版本与校验值请当场查询，本文件不写死快照数字。
- DeepSeek Harness 内安装：`dsh plugin --profile <档名> add @coco_water/dsh-plugin`，装后调用 `selftest` 确认可调用。
- **Python 开箱即用（0.3.3+）**：插件自动解析解释器（解析链：`config.python` > DSH 自带运行时 `~/.dsh/dsh-runtimes/*/dependencies/python` > 平台默认 `py -3`/`python3`），逐候选健康探测（`import sys` 须 exit 0）。新装 Windows 上 `python` 常为微软商店占位符（exit 9009）——旧版会 bridge 启动失败、工作台只显裸 HTTP 404；0.3.3+ 自动落到可用解释器，全部候选失败时工作台呈现尝试链与修复建议（不再裸 404）。
- **安装态故障排查（0.3.3 三层修复）**：① 工作台「数据通道不可用 / HTTP 404」→ 解释器未就绪致端点未注册（0.3.2 及以前）；0.3.3+ 自动解析解释器，全部候选失败时工作台呈现尝试链与修复建议，不再裸 404。② 「状态根未定」→ 配置 `config.root` 指向状态根；状态根未初始化时运行 `python python/scripts/bootstrap.py --state <工作区>`（工作台报错文案含此指引）。③ 门禁段显「请先运行门禁」但门禁已跑过 → 收据是引擎属性（`verdict.write` 不传 root、落引擎 `archive/`），0.3.3+ 端点自动回落引擎根收据并诚实标注来源（`receipt_from`）；MCP gate 缓存读写同源＋双侧哈希键（引擎＋状态），旧收据 fail-closed、重跑一次即恢复。0.3.4+：收据真缺（首装或插件更新清空引擎根）时，插件在启动与工作台首次打开时自动后台跑一次门禁自举（单飞锁防重复运行、超 30 分钟陈旧锁自动接管），期间工作台诚实显「门禁自举运行中」、1-2 分钟后刷新即见裁定——不再需要带外手动跑门禁。简报收据相反：归属＝状态根（从项目方向契约派生），端点只读状态根、**不打引擎回落**（引擎简报是引擎自述，冒充项目简报＝假绿）；前置＝用户批准方向契约 `archive/.direction.json`（人工闸门，脚本不可代填），生成须带状态根：`executive_brief.py --write --root <状态根>`——裸 `--write` 收据落引擎根、面板永远读不到（0.3.3+ 写侧检测到该陷阱会 stderr 提示）。
- 自证：完整协议自证 `python python/scripts/mcp_server.py --selftest`（S1–S23）；分发包自证 `node scripts/selftest.mjs`（C1–C12）。
- 市场可见性以 catalog 实际收录为准，未收录不影响按包名直装。

---

## 技术附录（面向维护者）

> 以下为机制自证与实现细节，普通用户无需阅读。状态类数字为写作时快照，**以官方源当场复核为准**。

### 它做什么（工具面）

把「软件工程认知」判据体系从"人记得跑脚本"变成"协议保证可调用"。13 个工具：

| 工具 | 作用 | 副作用 |
|---|---|---|
| `gate` | 跑全量认知门禁，返回退出码 / 缺口 / 容量余量 | 只读 |
| `harvest_status` | 认知队列现状（未落位、可定域 / 不可判） | 只读 |
| `harvest_promote` | 并入外源暂存（默认 dry-run，`apply=true` 才写盘） | 写（显式） |
| `criteria_list` | 列出已登记判据（名 / 格位 / 射程 / 作用域） | 只读 |
| `disposition_list` | 列出挂账四态与证据锚点（obs/waived/debt/closed） | 只读 |
| `rulings_pending` | 列出在期裁定与 `observe_only` 状态 | 只读 |
| `jr_latest` | 读最新联合评审三问与收敛判定（无台账时返回 unavailable） | 只读 |
| `executive_brief` | P5 一屏总情简报：主攻/结果/主约束、在押判断与待校准预测、维护读数 | 只读 |
| `route_task` | 判域建议模板 v1：仅对显式 signals 做可解释规则查表，不自动抽取、不自动终裁 | 只读 |
| `practice` | 真实实践闭环 intake/deliver/decide/list：登记须带来源/请求人/验收标准/owner/due | 写（显式） |
| `selftest` | 跑 scope_check 反向自证（5 项）；工具名同源由 mcp_server --selftest 的 S6 守 | 只读 |
| `cognition_map` | 认知语料多维聚合（骨架四层投影/判据格位/果实/网络/时间，只读） | 只读 |
| `consume_candidates` | CONSUME 候选 surfacing（accumulate/generalize/dormant 三档，只读） | 只读 |

工具名遵循**唯一口径**：所有宿主逐字同名，server 名不作前缀。包内 `scripts/selftest.mjs` 的 C5 位守这条。

### 架构

```
DSH (cordis)  →  src/index.js   ← ts/index.ts  插件入口（tsc 编译，注入 tools 服务）
                  src/bridge.js  ← ts/bridge.ts MCP stdio 桥（零依赖，2024-11-05 协议子集）
                  python/        引擎子目录（pack.py 产出的脱敏引擎包 + mcp_server.py）
                       └─ scripts/mcp_server.py   11 工具 + S6 工具名口径自证
```

- **TS 是官方范式**：DSH 自身 packages 全是 `src/*.ts → lib/*.js`，本插件用 `tsconfig.json`（NodeNext + strict）+ `tsc` 编译。类型约束来自 `@types/node`；peerDependencies（cordis / dsh-tools / schemastery）由宿主提供——其中 `@deepseek-ai/schemastery` 是必需 peer：cordis 4.1.0 的 `resolveConfig` 读 `Config["~standard"].validate`，`Config` 必须是 schemastery schema（0.1.8 修复点）。
- **单一真源**：`ts/*.ts` 是手写真源，`src/*.js` 是 tsc 派生（禁手改）；`audit_tarball.py` 的 A3 位在解包后用 tsc 重编译比对哈希，手改 JS 判红。
- **物理基底**是 Python 脚本，不是 TS 重写的判据——判据体系只有一个真源，TS 侧只做注册与进程生命周期。
- `python/` 由 `build_plugin.py` 复用本仓 `pack.py` 的引擎清单与脱敏投影构建，零重造文件清单。
- **跨项目回执 RF**：`python/scripts/reflow.py` 从 `origin`/`evidence` 派生双向回执；目标侧 `python/archive/.cross-project-receipts.json`，来源侧 `<peer>/.workbuddy/cross-project-receipts.json`。`harvest --promote` 自动写回，`harvest --reflow` 补存量；来源不可用时记 `absent`，不伪造 `reflowed`。

### 安装与自证

```bash
dsh plugin --profile <档名> add @coco_water/dsh-plugin   # 具体版本以官方 dist-tags 为准

npm run build                    # tsc 编译 TS 真源 → src/*.js（strict 零错误）
python build_plugin.py --check   # 引擎哈希一致 + 私存零泄漏
node scripts/selftest.mjs        # 结构 / 协议链 / 工具名 / 真实调用 / 协议自证 / 会话根接线（C1–C9）
npm pack                         # 出 tarball
python audit_tarball.py <tgz>    # 解包审计：文件齐 / 私存零泄漏 / JS 可从 TS 复现
```

### 在 DSH 中使用（0.3+ 会话根）

- 工具调用的状态根按优先级取：**显式 `root` 参数** → **插件配置 `config.root`** → **DSH 会话当前工作目录**。会话根经 `ctx.get('workingDirectory').ensure(exec.agent, exec.signal)` 解析（0.3+ 的权威来源；旧宿主回退到 `exec.agent.session.header.cwd`），不再使用宿主进程的 `process.cwd()`。
- `gate` 把解析后的根显式传给门禁 `--state <root>`，`json=true` 时同时传 `--json`。旧实现只改子进程 cwd 不传参数，门禁回退到引擎根，安装态（引擎在 `node_modules`）恒报「状态根未初始化」。
- 从开发根改代码后，在包目录依次跑：`npm run build` → `python build_plugin.py` → `python build_plugin.py --check` → `node scripts/selftest.mjs`，然后让宿主重装/重载：实测 `dsh plugin --profile <档名> install` 或重复 `add` 同版本 `file:` 依赖不会重导入目录内容，须 `dsh plugin --profile <档名> remove @coco_water/dsh-plugin` 再 `dsh plugin --profile <档名> add file:<本地包路径>`；之后用 `plugin_manager set_plugin` 对 `include:software-engineering-cognition` 传 `enabled=true` 触发热重载（或重启 DSH）。
- 配置键见 `cordis.yml.example`：`python`（留空按平台选 python/python3）、`script`（相对包根或绝对；留空用默认 `python/scripts/mcp_server.py`）、`root`（留空跟随会话）、`tools`、`enabled`。
- 工具名与计数见上表；`cordis.patch.yml` 的条目 id 为 `software-engineering-cognition`。
- **已知遗留（引擎/状态分离）**：引擎在 npm 包内、状态在项目根时，`gate` 的阻断项已对齐（GI 伪造镜像用例与 cogledger 状态根改走显式状态根）；但若若干**衍生地图**检查仍按引擎根解析（`.meta-survey.json`、`.neg-forms.json` 等），安装态会多出该类 WARN（不改 PASS/FAIL）。这是引擎/状态分离的独立遗留，不是本次 DSH 接线修复的未验证项。

### 诚实边界

- **分层可见面**：机制本体随包分发（文件数以 `python/.engine-manifest.json` 为准，含登记判据与 16 份被暖层指针消费的 cold 知识正文）；项目历史正文（旧轮全文、历史副本、客户数据）属状态根，不进包。冷知识按“暖层是否真引用”裁定归属，不按目录名一刀切——发布态 K5 判据守住悬空指针。
- **私存零泄漏**：引擎子目录继承 pack.py 脱敏（alias 表、迁移映射不进包）；`build_plugin.py --check` 既核本地哈希，也核与当前源包载荷一致。
- **多宿主由安装器守，不由文档声明守**：`install_hosts.py --apply/--verify` 对三宿主逐字节对账并核包络干净；`host_sync.py` 的跨宿主语义映射仍属观测面，不宣称自动同步。发布版 `INSTALLED` 不可自检——这是声明的边界，不是已验证能力。
- **多用户共享是设计，非能力**：署名 / 仲裁 / 回溯 / 脱敏四条件在单机各有载体，跨用户协议层（贡献者身份、判据订阅合并、冲突仲裁流程）尚未建立。
- **AΩ 机制开关**：`mechanism_enabled=false` 时不产生自主候选，S3 跨源判据为 false；是否授权启用属人裁定，包内不自置 true。
- **仓库挂账按四态处置**：全量门禁处置后 0 ERR / 0 WARN；逐条状态（obs / waived / debt / closed）与证据锚点见 `archive/.warn-disposition.json`。仍有在期 human-judgment 项保持 debt，不以改标签冒充闭环。

### 关于「认知 harness」的说明

我们把重复的判定规则固化成可执行夹具（skill / 判据脚本），让**同类检查过程**在不同主体间可复现、判据可共享——这是我们对「认知 harness」的实际含义。四点成立边界须与这项能力一并阅读：

1. **可复现的是过程，不是判断力**：夹具传递判据与方法，判据基线和失效条件与具体项目绑定，换域须重新校准。不宣称「自动闭环 / 复制判断力 / 一次配置到处生效」。
2. **判据带来源与失效条件**：每条判据记录出处、基线频率与失效条件；换项目须重新校准后复用。不宣称「判据普适」。
3. **一致是收敛，不是等同**：夹具让输出向同一判据收敛、降低漂移，但不保证跨主体完全一致；语义真伪属不可完全固化的部分。不宣称「审美等同 / 输出完全一致」。
4. **判断权与签收权留人**：机器只判一致性与可解析性，冲突由人裁定并签收；人从重复执行移到裁定环节。不宣称「无需人工 / 机器自动裁定」。

上述能力边界属我们的**归纳（本域适配级）**，不是普适定理；下列是磁盘可复核的事实，不是能力宣称：`host_sync.py --verify-hosts`、`host_sync --selftest`、`cognition_protocol.py --selftest` 等命令存在且可复跑。多宿主一致性与多用户共享的现状见上方「诚实边界」——按该节原样为准，本节不抬高其结论。

Apache-2.0。
