# 软件开发认知插件 · 使用说明（R183）

## 这是什么

一个**认知迁移插件**：把「判据物理量须对齐缺陷物理量 / 派生与创作分离 / 反馈回流产生层 / 边际人力趋零」等元认知，变成可复跑的门禁、执行器与判据索引。它回答的是「同类缺陷为什么反复穿透门禁、该改哪一层」，不是替你写业务代码。

**它不替代**：`bid-tech-proposal`（投标文稿交付）、`prd-closure-audit`（PRD 闭环评分）、`delivery-no-pseudoblock`（交付前 D1–D12 终检）。本插件只吸收四者的**认知机制**，交付动作仍归原 skill。

## 协议（License）

**Apache License 2.0**（2026-12-23／R420 起；见仓库根 `LICENSE` 与 `NOTICE`）。历史版本 npm `@coco_water/dsh-plugin` 0.2.0 / 0.2.1 为 **MIT**。宽松许可：可商用、修改、分发；再分发时保留版权与许可声明；含显式专利授权。

## 30 秒上手

```bash
# 1) 看当前缺口（只读，不改盘）
python scripts/cognition_gate.py
python scripts/harvest.py --project . --dry-run

# 2) 定位「该建哪几条律」
python scripts/harvest.py --project . --dry-run      # H7 = pending-rule 清单

# 3) 把已复现且已有真实判据实现的母题升成母规则
python scripts/motif_mine.py --plan
python scripts/motif_mine.py --materialize MM-01 --rid R-RULE-03   # 演练
python scripts/motif_mine.py --materialize MM-01 --rid R-RULE-03 --apply

# 4) 复算「有形态」与「试过」不是同一个数
python scripts/negderived.py
python scripts/specimens.py --run

# 5) 预算线触发→动作对账（告警不是治理）
python scripts/budget_action.py

# 6) 我替你定了什么、哪些还悬着
python scripts/rulings.py --effective
```

### 新增判据 / 认知实体：走登记入口，不手改 JSON（R189）

`archive/.criteria-index.json` 等是 authoritative 真值源，有 5 个申报写入器。**手工编辑会绕过取号与校验**（R189 实测：手改时写错嵌套层、多留括号，花 4 轮修复）。已声明的唯一入口是 `registry.py`：

```bash
# 新增一条判据（cell 必须是 objects×relations 取值域内的二元组）
python scripts/registry.py --add-criterion check_xxx \
  --cell CRITERION,REFER --desc "它在测什么量" \
  --scope "扫什么全集" --applies-to engine \
  --universe '{"kind":"delegated","role":"required","why":"...","delegated_by":"..."}'
# 登记即派生（R190）：一条命令建骨架 + 自动补可派生字段
python scripts/registry.py --add-criterion check_xxx --cell CRITERION,REFER \
  --desc "..." --scope "..." --derive
# 判据改名（键名即身份，改名走入口，不删了重登）
python scripts/registry.py --add-criterion check_new --rename-from check_old
# 登记真相源角色 / 母规则 / 族
python scripts/registry.py --store archive/x.json --role config --why "..."
python scripts/registry.py --add-rule R-RULE-NN --name "..." --law "..." --impl check_xxx
# 登记写入器（须指向真实存在的 脚本.py#函数，否则入口拒绝"申报空气"）
python scripts/registry.py --add-writer "archive/x.json|scripts/y.py#fn|field1,field2"
```

**字段不是一类，不压成"缺 N 个"一个数（R190）**：`born_from`/`guard`/`method` 有派生源，由 `criteria_meta.py --backfill` 补（`--derive` 已自动接线）；`consumes`/`consumes_by` 由 `landing_link.py --render` 从落位表反向派生；`pre_use`（造前查凭据）与 `neg_example` 的"有人真试过"层机器造不出来，必须人工给输入——**CLI 不伪造已覆盖**。可手动补派生：`python scripts/criteria_meta.py --backfill`（dry-run 加 `--dry`）。

## 我该在什么场景用它

| 场景 | 先跑哪条 | 它给什么 |
|---|---|---|
| 门禁全绿但缺陷还在 | `trace_defect.py --cell 对象,关系` | 反查判据断在哪一环 |
| 同一组数几轮不变，说不清是不是同一批 | `verdict.py --diff` / `harvest.py --untriaged` / `docnum.py --scan` | 把集合拿回来，不只看计数 |
| 「请你裁定」又来了 | `rulings.py --mine` / `--pending` / `--effective` | 已定/未定/按默认生效，逐条带期限与回退 |
| 负例说不清是没写还是没从源码读出 | `negderived.py` | 派生红形态与人给输入、机器实跑三者分列 |
| 母题第 2 次复现 | `motif_mine.py --materialize ... --apply` | 建一条母规则并整组落位，不逐条补丁 |

完整入口索引见 `references/35-何时使用.md`；外部认知投递契约见 `inbox/README.md`。

## 典型场景的实测提升（2026-12-09，R183）

1. **未落位条目不是只能等逐条人审**：MM-01 有 3 个成员、有真实判据实现，按四个硬条件建 `R-RULE-03` 并整组落位。H1 从 125 降到 122，重跑幂等。（@reading cmd: `python scripts/harvest.py --project . --dry-run`）
2. **「试过」不是只能用 `neg_example` 字段数**：回归样本定义+执行状态一直是现成载体，此前没有消费边。接上后，会判红的 55 条里，"人写样例"8 条、"机器实跑覆盖"12 条、并集 19 条；仍不宣称 55 条都被试过。（@reading cmd: `python scripts/negderived.py`）
3. **"净增长未证"不是只能继续挂账**：相邻两轮治理器实测差已接入，告警改为有符号读数（archive +21711019 B、references +38506 B），并明确"单次处置治不了增长过程"。（@reading cmd: `python scripts/budget_action.py`）
4. **旧插件没被真正替掉**：宿主曾把同名 R151 冻结快照当成现行插件加载；现已改 `name` 并加 `DEPRECATED.md`，现行目录唯一。（@reading file: `_cog_backup_r151/DEPRECATED.md`）

## 跨宿主安装（R192 更新 · WorkBuddy/OpenCode 已实测，DSH 走适配器）

分发包 `dist/cognition-plugin-YYYYMMDD.zip` 解包后是 `cognition/` 目录。把该层剥掉，使 `SKILL.md` 直接落在 `<skill 发现路径>/software-engineering-cognition/` 下。`SKILL.md` frontmatter 只用开放标准字段（`name` 为 kebab-case、与目录名一致，`description` 282 字符），不含 `allowed-tools`/`context:fork` 等非通用字段。

| 宿主 | 放置路径 | 实测状态（R192） | 接线方式（R197 · `claim`） |
|---|---|---|---|
| WorkBuddy | `~/.workbuddy/skills/software-engineering-cognition/` | ✅ **实测加载**（当前会话）。 | **auto**：5 个 hook（SessionStart/UserPromptSubmit/PreToolUse/PostToolUse/Stop）调 `hook_adapter.py`，会话开始自动注入。 |
| OpenCode | `~/.agents/skills/software-engineering-cognition/`（配置 `skills.paths`，也认 `~/.claude/skills`、`.opencode/skills`） | ✅ **实测通过**：`opencode api skill.list` 从 8→9 发现本插件，`name`/`description`(282 字符)/`content` 全部正确解析，SKILL.md 路径正确。 | **passive**：**无 hook 自动注入**——`~/.config/opencode/` 无对应 plugin，只有模型主动 `skill()` 才装载。**"列得出"≠"会自动生效"**。 |
| DeepSeek Harness | `<workspace>/.agents/skills/software-engineering-cognition/` | ⚠️ **不可裸拷**：走 `install_hosts.py`（derive 模式）。R240 实测旧适配器闭包 118 文件缺 `archive/`，装完门禁 `exit=2`；统一载荷 168 文件装完可判。 | **adapter**：经派生器改写 frontmatter，非原生拷贝；无 hook。 |
| Claude Code | `~/.claude/skills/software-engineering-cognition/` 或项目 `.claude/skills/` | 规范符合（agentskills.io 标准），本机未装 CLI，未实测。 | 未声明（无本机证据，不臆断）。 |

> **能力边界真相源（R197）**：上表 `claim` 列的唯一权威源是 `archive/.host-capability.json`（config 角色，人写禁程序改），体检 `python scripts/host_capability.py`，自证 `python scripts/host_capability.py --selftest`（4 负例）。它只判"声明与证据结构自洽"，**不判运行时是否真生效**——opencode/DSH 的模型触发仍属 `unverified`，如实挂账。此表的散文是渲染态；改能力事实须走 config 源，不得只改这张表。

**多宿主安装与对账（R240）**：三处 skill 目录是**独立拷贝、非链接**——改真相源不会自动传播。R240 起统一为一个动作：

```bash
# 推荐：宿主映射写进 JSON 文件（Windows shell 会吞掉 --hosts 里的引号）
python scripts/install_hosts.py --hosts-file hosts.local.json --apply
python scripts/install_hosts.py --hosts-file hosts.local.json --verify

# 也支持内联 JSON（POSIX shell）
python scripts/install_hosts.py --hosts '{"opencode":"<abs>","deepseek-harness":"<abs>"}' --apply
```

- **载荷唯一**：`pack.payload()`（engine 文件 + 知识投影，169 文件）是 zip 与所有安装点的同一份定义。旧 DSH 适配器自算闭包（118 文件、不含 `archive/`）与它并存过，实测装完门禁 `exit=2「状态根未初始化」`——那是「装什么」有两个答案，不是同步晚了。
- **回执即身份**：每个安装点写 `.install-receipt.json`（`artifact_hash` + 逐文件哈希 + 应用的 transform）。`--verify` 四态：`in-sync / drifted / stale / absent`；"没有回执"不等于"已同步"。
- **宿主差异声明化**：模式由 `archive/.host-capability.json#hosts.<name>.load` 决定（`native-skill-dir→mirror`、`derived-skill-dir→derive`）。derive 只改 SKILL.md frontmatter（补 `user-invocable`/`disable-model-invocation`），差异哈希进回执。
- **迁移**：`--prune-state` 按 `paths.scope_of` 删除安装点里非载荷的状态/历史（作者私有别名表、旧台账、签收记录、运行缓存）。它只对"曾经是作者仓镜像"的旧副本用，装完就别再带。
- **路径必须显式注入**（R154）：本工具向别的目录写文件，不猜绝对路径；无 `--hosts`/`--hosts-file` 不动作。映射里 `_` 开头的键是注释（如 `_note`），不当作宿主名。
- **门禁怎么知道装到哪**（R241）：DS 判据按 `$DSH_SKILLS_DIR` → `$COGNITION_HOSTS_FILE` → `<engine>/.workbuddy/hosts.local.json` 的顺序解析派发目标；都缺才报「未部署」。装完却报未部署，是判定入口没接线，不是没装。

**只读对账仍保留**：`python scripts/host_sync.py --verify-hosts --hosts '<json map>'`（`claim=passive` 读回执、`claim=adapter` 委托 DSH 校验器、`claim=auto` 报 self）。`--verify-source` 验源侧闭包完整性，进全量门禁。关键口径不变：只看 `SKILL.md` 单文件哈希会把陈旧快照误判为已同步（R198 实测），必须逐文件比。

**DSH 专用入口**：`python scripts/dsh_skill_adapter.py --target <DSH skill 目录>`。R240 起它只是 `install_hosts` 的 derive 模式实现：载荷同源，只多 frontmatter 补键；`--verify-only` 三态（stale/drifted/absent）。**裸分发包缺调用策略键，不能直接用**；旧 `.dsh-sync.json` 已废弃，重装时自动删除。

**DSH 现状（R297 实测·纠正 R296）**：npm-plugin 形态**已装好且被使用**——desktop profile 的 `dsh.profile.bundles` 含 `@coco_water/dsh-plugin`、`node_modules` 有 0.1.11 完整包（src/index.js + cordis.patch.yml + python/scripts/mcp_server.py）、`dsh-market` 未 disabled、与 dist 版本一致、`mcp_server.py --selftest` PASS(10/10)；DSH 在认知仓目录的会话（`~/.dsh/sessions/--D-pythonWorkSpace-software-engineering-cognition--`）里**调用认知插件工具 114 次**（criteria_list 28 / jr_latest 27 / disposition_list 26 / rulings_pending 26 / gate 4）。R296 说「未被使用」是**看错了目录**（只看了 deepseek-harness 目录的 session，那里只有 1 条 selftest）。详见 `archive/.dsh-status.json`。

**诚实边界**：本轮实测到"列得出、字段解析正确"这一层；**"模型实际按 name 触发并正确执行脚本"** 只在 WorkBuddy 有完整闭环证据，opencode/DSH 的模型触发属浅层验证。规范出处见 `agentskills.io/specification`、`opencode.ai/docs/skills`、DSH `docs/subsystems/skills.zh.md`。

**"市场已安装"为什么看不到本插件（R200）**：DSH profile 的已安装列表读 `~/.dsh/profiles/<p>/pnpm-lock.yaml` 的 `importers..dependencies` + `node_modules/@<scope>/` 包。本插件当时（R200）只以 **skill 目录投影**位于另一项目的 `.agents/skills/`，由 `dsh_skill_adapter.py` 派生，从不进 lock、也不在 node_modules——所以市场列表看不到是**必然**，不是安装失败。**skill 投影 ≠ npm plugin 安装**：要在市场"已安装"里可见，须走 npm plugin 装载（`npm publish` 后 `dsh plugin --profile web add @scope/name`）。（R409 现状更新·R420 复核：本包已以 `@coco_water/dsh-plugin` 发布 npm（latest=0.2.1；协议现为 Apache-2.0，历史 0.2.0/0.2.1 为 MIT），desktop profile 以 `file:` 依赖装载并经 plugin_manager 热重载，市场"已安装"列表已可见。）

## DSH npm plugin（R194 · 目标 B）

除 skill 形态外，另备 npm plugin 包：`dist/npm-plugin/software-engineering-cognition/`。这是与"裸拷 skill"不同的**能力型分发**—— cordis 插件注册 11 个 MCP 工具（TS 层通用注册：工具面动态取自 `mcp_server.py` 的 `tools/list`，声明与实现同源），物理基底复用 `scripts/mcp_server.py`。

- **结构**：`ts/*.ts`（TS 真源，NodeNext+strict）→ `tsc` → `src/*.js`；`python/` 引擎子目录由 `build_plugin.py` 复用 `pack.py` 清单与脱敏投影构建（文件数见包内 `python/.engine-manifest.json`，零重造）。
- **TS 决策**：DSH 官方 packages 全 TS 优先，本包对齐之；tsc 5.9.3 + @types/node 本机已装，strict 编译零错误。`src/*.js` 是派生、禁手改，`audit_tarball.py# A3` 用 tsc 重编译比对哈希守单一真源。
- **工具名口径**：逐字同源、禁宿主前缀（吸收灵枢 toolPrefix 事故），`mcp_server.py# S6` + `negatives/mcp_tool_prefix.py` 4/4 负例自证。
- **本机 DSH 接入（2026-12-16，DSH 0.3.0-rc.2 / desktop profile）**：profile 以 `file:D:/pythonWorkSpace/software-engineering-cognition/dist/npm-plugin/software-engineering-cognition` 依赖本包，条目 `include:software-engineering-cognition` 为 active，11 工具可调。会话根经 `ctx.get('workingDirectory').ensure(exec.agent, exec.signal)` 解析（旧宿主回退 header cwd），不再用宿主进程 cwd；`gate` 将 root 显式落到 `--state`、`json=true` 落到 `--json`（旧实现只 chdir 不传参，安装态恒报状态根未初始化）。改开发根后须 `npm run build` + `python build_plugin.py` + `python build_plugin.py --check` + `node scripts/selftest.mjs`，再用 `dsh plugin --profile desktop remove @coco_water/dsh-plugin` + `add file:<本地包路径>` 刷新 `file:` 依赖（实测仅 install/重复 add 不重导入目录内容），之后以 `plugin_manager set_plugin`（`enabled=true`）热重载或重启 DSH。包自证 C1–C9（含 MCP 协议 S1–S21）通过；tarball 解包审计仍按 `audit_tarball.py` 复跑。已知遗留：部分衍生地图检查仍按引擎根解析（安装态会多出该类 WARN，不改 PASS/FAIL），属引擎/状态分离的独立遗留。详见 `dist/npm-plugin/software-engineering-cognition/README.md`。

## 发布条件（诚实标注，不冒充已可发布）

- ✅ 可复算：门禁、回归样本、自证、包审计均有命令出口。
- ✅ 分发包不带私存：脱敏别名表、治理台账、个人数据不进包（skill zip 与 npm plugin 双路均机检）。
- ⚠️ 门禁 PASS 不等于完备：仍有 WARN（负例覆盖、族命名本体创作、容量净增长等），须按 `rulings.py --pending` 逐条处置。
- ⚠️ MANUAL/META 项不自评已守；是否对外发布属取向决策，由人裁定。
- 旧能力映射与冻结口径见 `references/55-旧资产迁移与归档.md`。

### 多宿主对账（R198–R199，只读）

`python scripts/host_sync.py --verify-source` 检源侧闭包（可进门禁）；`--verify-hosts --hosts '<json>'` 真机对账三宿主投影，**只读、不自动改写别宿主目录**。claim 分流：auto=self / passive=逐文件哈希 / adapter=委托该宿主派生器。R199 三宿主真机实测：

| 宿主 | claim | 真机状态 | 证据 |
|---|---|---|---|
| WorkBuddy | auto | `self` | 即真相源 |
| opencode | passive | `drifted` | checked=426，drift_n=286（SKILL.md 单哈希同源但知识闭包陈旧） |
| DeepSeek Harness | adapter | `stale` | 委托 `dsh_skill_adapter --verify-only` rc=2，派生器自报源已前进 4 项 |

STALE（源前进、派生物过期）与 drifted（派生物被手改）是正交量纲，不可互相冒充；对账器 rc=0 只表示"对账完成"，不等于"已同步"。

### 跨项目引用回执 RF（R210）

外源认知并入主队列只是"收进来了"，不是"共享闭环"：来源侧若不知道自己的认知被谁复用，多项目共享就退化成一次性复制。`scripts/reflow.py` 从 `origin`/`evidence` 派生双向回执：

- 目标侧：`archive/.cross-project-receipts.json`（本插件收了谁的第几条）；
- 来源侧：`<peer>/.workbuddy/cross-project-receipts.json`（该来源被谁引用）；
- `harvest --promote` 自动写回，`harvest --reflow` 补存量，`--dry-run` 只读预演；
- 门禁 `RF` 体检位分报"目标侧缺失 / 来源侧未回流 / 孤儿回执"。来源 peer 不可用时记 `absent`，不伪造 `reflowed`。

### 发布到 dsh 市场：路径与缺口（R199，取证非实施）

本机 catalog 实读结论：**市场是抓取型 catalog，不是投稿上传**。链路＝GitHub 源仓（含 `repository` 字段）→ `npm publish` 到 registry → awesome-dsh-plugin 抓 GitHub 元数据生成 catalog 条目（`install: dsh plugin --profile web add <name>`）→ 用户侧 pnpm-lock 钉版本。因此"上架"须两段外部动作：

1. `npm publish` 包（`dist/npm-plugin/software-engineering-cognition/` 已具 publishConfig public + registry.npmjs.org、peerDependencies、cordis patch；本轮 `npm pack --dry-run` 165 文件、私存/运行态零泄漏已复验）。
2. 在 `github.com/awesome-dsh-plugin/awesome-dsh-plugin` 提条目 PR（catalog `count=15274`、条目标签如 `agi`）。

**当前状态（R423 复核，纠正 R420 过时记录）**：`package.json` 已具 `repository` 字段、本地仓已绑 `origin` remote（github.com/smallraccoons/software-engineering-cognition，public）；npm 已发布至 0.2.2（Apache-2.0，registry latest）。**市场投稿已完成**——awesome-dsh-plugin catalog PR #22388 于 2026-12-11 merged，条目已在 catalog `data/plugins/`（抓取型目录，经 `repository` 字段自动富化 npm/version/install，`dsh plugin --profile web add @coco_water/dsh-plugin` 可装）。GitHub Releases v0.2.1 / v0.2.2 已建、tag 已到 v0.2.2。尚余一项：当前 0.2.x 的真机 `dsh plugin add` 装包实测未重跑（R218 曾对 0.1.7 于隔离 profile 实测 EXIT=0、selftest PASS）。
