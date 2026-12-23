# 软件开发认知插件

**让 AI 和你干过的活，变成下次能自动复查的规则。**

> 检查全绿，为什么交付仍不合格？同类缺陷为什么反复穿透门禁？
> 这个插件把"这次为什么错、错在哪一层"沉淀成可复跑的门禁与判据索引，让同类错误不再重复发生。**它不替你写业务代码。**

## 这是什么

一个**认知迁移插件**，提供两种形态：DeepSeek Harness 插件（npm `@coco_water/dsh-plugin`）与 Agent Skill。它把软件工程中的判定规则（判据）从"人记得跑脚本"变成"协议保证可调用、结果可复核"，回答两个问题：

- **同类缺陷为什么反复穿透门禁？** → 反查判据断在哪一环。
- **该改哪一层？** → 把归因落到产生层（需求 / 设计 / 契约 / 判据 / 门禁），而不是只在产物层打补丁。

**它不替代**交付类工具——投标文稿（`bid-tech-proposal`）、PRD 闭环评分（`prd-closure-audit`）、交付前终检（`delivery-no-pseudoblock`）。它只吸收它们的认知机制，交付动作仍归原工具。

## 适合你，如果

- 同类问题反复出现，每次都在"打补丁"而没回到产生层；
- 多人或多个 AI 协作时互相覆盖，判断没有沉淀下来；
- 你想回答"检查全绿，为什么交付仍不合格"。

**不适合你，如果**——你只要一个写代码的工具。它不写业务代码，也不替代投标 / PRD / 文档交付类工具。

## 快速上手

**作为 DSH 插件安装**（推荐）：

```bash
dsh plugin --profile <档名> add @coco_water/dsh-plugin
# 装后自证可调用：工具 selftest，或 python python/scripts/mcp_server.py --selftest
```

版本与校验值以 npm 官方 `dist-tags` 为准，本文件不写死快照数字。

**作为 Agent Skill / 维护者运行脚本**：见下方[维护者附录](#维护者附录内部机制与脚本工作流)。仓库根目录的脚本（`cognition_gate.py`、`harvest.py`、`registry.py` 等）构成完整工作流。

## 它能做什么

- **跑认知体检**，给出缺口清单（`gate`）；
- **列出已登记的判定规则**（`criteria_list`）；
- **把反复出现的母题沉淀成新规则**——默认只演练，`apply=true` 才写盘；
- **跨工具逐字同名调用**（11 个 MCP 工具），结果可复核；
- **裁定挂账**：已定 / 未定 / 按默认生效，逐条带期限与回退（`rulings_pending`）。

## 它明确不做的

- 不自动替你合并有冲突的判断——**判断权留给人**；
- 不把项目真实正文 / 客户数据打包外传（脱敏后才进包）；
- 不承诺"自动闭环、自我进化"——判据与具体项目绑定，换域须重新校准。

## 我该在什么场景用它

| 场景 | 入口 | 它给什么 |
|---|---|---|
| 门禁全绿但缺陷还在 | `trace_defect.py --cell 对象,关系` | 反查判据断在哪一环 |
| 同一组数几轮不变，说不清是不是同一批 | `verdict.py --diff` / `harvest.py --untriaged` | 把集合拿回来，不只看计数 |
| "请你裁定"又来了 | `rulings.py --mine / --pending / --effective` | 已定/未定/按默认生效，逐条带期限与回退 |
| 负例说不清是没写还是没从源码读出 | `negderived.py` | 派生红形态 / 人给输入 / 机器实跑三者分列 |
| 母题第 2 次复现 | `motif_mine.py --materialize … --apply` | 建一条母规则并整组落位，不逐条补丁 |

## 协议

**Apache License 2.0**（2026-12-23 起；见仓库根 `LICENSE` 与 `NOTICE`）。历史版本 npm `@coco_water/dsh-plugin` 0.2.0 / 0.2.1 为 **MIT**。宽松许可：可商用、修改、分发；再分发时保留版权与许可声明；含显式专利授权。

## 了解更多

- npm 插件页 `@coco_water/dsh-plugin`：工具清单、架构、诚实边界；
- 使用入口索引：`references/35-何时使用.md`；
- 外部认知投递契约：`inbox/README.md`。

---

## 维护者附录（内部机制与脚本工作流）

> 以下面向维护者 / 贡献者，普通使用者无需阅读。能力事实的唯一权威源是 `archive/` 下的 config 真值源（如 `.host-capability.json`），本文是渲染态，改事实须走真值源。

### 30 秒上手（脚本工作流）

```bash
# 1) 看当前缺口（只读，不改盘）
python scripts/cognition_gate.py
python scripts/harvest.py --project . --dry-run

# 2) 把已复现且已有真实判据实现的母题升成母规则
python scripts/motif_mine.py --plan
python scripts/motif_mine.py --materialize MM-01 --rid R-RULE-03 --apply

# 3) 复算「有形态」与「试过」不是同一个数
python scripts/negderived.py
python scripts/specimens.py --run

# 4) 预算线触发→动作对账（告警不是治理）
python scripts/budget_action.py

# 5) 我替你定了什么、哪些还悬着
python scripts/rulings.py --effective
```

### 新增判据 / 认知实体：走登记入口，不手改 JSON

`archive/.criteria-index.json` 等是 authoritative 真值源，有 5 个申报写入器。**手工编辑会绕过取号与校验**（曾实测手改写错嵌套层、多留括号，需多轮修复）。唯一入口是 `registry.py`：

```bash
# 新增一条判据（cell 必须是 objects×relations 取值域内的二元组）
python scripts/registry.py --add-criterion check_xxx \
  --cell CRITERION,REFER --desc "它在测什么量" \
  --scope "扫什么全集" --applies-to engine \
  --universe '{"kind":"delegated","role":"required","why":"...","delegated_by":"..."}'
# 登记即派生：一条命令建骨架 + 自动补可派生字段
python scripts/registry.py --add-criterion check_xxx --cell CRITERION,REFER \
  --desc "..." --scope "..." --derive
# 判据改名（键名即身份，改名走入口，不删了重登）
python scripts/registry.py --add-criterion check_new --rename-from check_old
# 登记真相源角色 / 母规则 / 族 / 写入器
python scripts/registry.py --store archive/x.json --role config --why "..."
python scripts/registry.py --add-rule R-RULE-NN --name "..." --law "..." --impl check_xxx
python scripts/registry.py --add-writer "archive/x.json|scripts/y.py#fn|field1,field2"
```

**字段不是一类，不压成"缺 N 个"一个数**：`born_from`/`guard`/`method` 有派生源，由 `criteria_meta.py --backfill` 补（`--derive` 已自动接线）；`consumes`/`consumes_by` 由 `landing_link.py --render` 从落位表反向派生；`pre_use` 与 `neg_example` 的"有人真试过"层机器造不出来，必须人工给输入——**CLI 不伪造已覆盖**。

### 跨宿主安装

分发包解包后是 `cognition/` 目录，剥掉该层使 `SKILL.md` 落在 `<skill 发现路径>/software-engineering-cognition/` 下。`SKILL.md` frontmatter 只用开放标准字段。各宿主的放置路径与接线方式（auto / passive / adapter）以 `archive/.host-capability.json` 为准，体检 `python scripts/host_capability.py`。**注意**：宿主能力"列得出"≠"会自动生效"——模型实际触发属各宿主自己的验证面，如实挂账。

统一安装动作（三处 skill 目录是独立拷贝、非链接）：

```bash
python scripts/install_hosts.py --hosts-file hosts.local.json --apply
python scripts/install_hosts.py --hosts-file hosts.local.json --verify
```

- **载荷唯一**：`pack.payload()` 是 zip 与所有安装点的同一份定义；
- **回执即身份**：每个安装点写 `.install-receipt.json`；`--verify` 四态 `in-sync / drifted / stale / absent`，"没有回执"不等于"已同步"；
- **路径必须显式注入**：本工具向别的目录写文件，不猜绝对路径；无 `--hosts`/`--hosts-file` 不动作。

只读对账：`python scripts/host_sync.py --verify-hosts --hosts '<json>'`（`claim=passive` 读回执、`claim=adapter` 委托宿主校验器、`claim=auto` 报 self）。只看 `SKILL.md` 单文件哈希会把陈旧快照误判为已同步，必须逐文件比。

### DSH npm plugin（能力型分发）

`dist/npm-plugin/software-engineering-cognition/` 是与"裸拷 skill"不同的能力型分发：cordis 插件注册 11 个 MCP 工具（声明与实现同源，逐字禁宿主前缀），物理基底复用 `scripts/mcp_server.py`。

- `ts/*.ts` 是手写真源 → `tsc` → `src/*.js`（派生、禁手改）；`audit_tarball.py` 用 tsc 重编译比对哈希守单一真源；
- `python/` 引擎子目录由 `build_plugin.py` 复用 `pack.py` 清单与脱敏投影构建，零重造；
- 改开发根后：`npm run build` + `python build_plugin.py` + `python build_plugin.py --check` + `node scripts/selftest.mjs`，再 `dsh plugin remove` + `add file:<本地包路径>` 刷新依赖，最后热重载或重启 DSH。

详见 `dist/npm-plugin/software-engineering-cognition/README.md`。

### 发布条件（诚实标注）

- ✅ 可复算：门禁、回归样本、自证、包审计均有命令出口；
- ✅ 分发包不带私存：脱敏别名表、治理台账、个人数据不进包（双路机检）；
- ⚠️ 门禁 PASS 不等于完备：仍有 WARN，须按 `rulings.py --pending` 逐条处置；
- ⚠️ 是否对外发布属取向决策，由人裁定。

旧能力映射与冻结口径见 `references/55-旧资产迁移与归档.md`。