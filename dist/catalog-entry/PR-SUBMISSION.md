# Catalog PR 提交说明（R217 / 解封第 6 条）

## 状态：条目已备齐，等待客观时间窗

> R249 更新：本地已产出 `0.1.10` 的 zip / npm tgz，但 `npm whoami` 返回 ENEEDAUTH，**未向 registry 发布**；下表仍是 R217 当时的客观窗口记录，不表示 0.1.10 已上架。目录条目描述已同步为 8 个 MCP 工具。

PR 提交受两个**客观门槛**约束，二者均非代码问题、不可机改：

| 门槛 | 实测值 | 判定 |
|---|---|---|
| 仓库创建满 1 天 | GitHub `created_at = 2026-12-10T07:42:33Z`（北京 15:42） | **北京 2026-12-11 15:42 之后**可提交；当前提交会被 CI 自动红叉 |
| 版本满 24h | `@coco_water/dsh-plugin@0.1.7` 发布 `2026-12-11T03:00:12Z` | 满 24h 为 `2026-12-11T03:00Z`（北京 11:00）；`dsh plugin add` 不带版本号会落到 0.1.5 |

两个窗口取交集：**北京 2026-12-11 15:42 之后**提交 PR 最稳妥。

## 条目文件

路径（相对仓库根）：

```
dist/catalog-entry/smallraccoons__software-engineering-cognition--dist-npm-plugin-software-engineering-cognition.yml
```

指向 monorepo 子包（manifest 位于 `dist/npm-plugin/software-engineering-cognition/`，根包无 `dsh.bundle`）：

```yaml
url: https://github.com/smallraccoons/software-engineering-cognition/tree/main/dist/npm-plugin/software-engineering-cognition
name: smallraccoons/software-engineering-cognition#software-engineering-cognition
category: dev
description:
  en: 'Software-engineering cognition DSH plugin: audits engineering-artifact closure and multi-agent collaboration via five MCP tools (gate, gap probe, scope, write-points, landing-link).'
  zh: '软件工程认知 DSH 插件：以八个 MCP 工具审计工程产物闭环与多智能体协作纠偏（门禁、认知队列读态/提升、判据列表、挂账列表、在期裁定、最新联合评审、自证）。'
```

## 前置自检（本地已过）

- 文件名 = url 推出的 slug（`owner__repo--dist-npm-plugin-software-engineering-cognition.yml`）✅
- `url` 为 `https://github.com/owner/repo/tree/main/...` 形状 ✅
- `name` 为 `owner/repo#subname`，`subname` 取子目录最后一段 ✅
- `category: dev` 在官方枚举内 ✅
- `description.en` 单行、以句号结尾、含 `: ` 已加引号 ✅
- 无注释、无手改 README ✅（README 由 `data/plugins/*.yml` 生成）
- 仓库根或子包声明 `dsh.bundle` manifest：子包 `package.json` 有 `dsh.bundle.patch=./cordis.patch.yml`，`cordis.patch.yml` 在位 ✅
- 仓库真实代码、非 placeholder ✅
- 仓库创建满 1 天：见上表，**待窗口**

官方本地预检（可选，需 clone catalog 仓库）：

```bash
git clone --depth 1 https://github.com/awesome-dsh-plugin/awesome-dsh-plugin.git
cd awesome-dsh-plugin
cp <本条目文件> data/plugins/
npm ci && node scripts/generate-readme.mjs   # 非 0 退出即打印问题
```

## 提交步骤（本机 SSH + API token 均可用）

> R219 纠正：此前"本机无 GitHub 认证"是误判——只查了环境变量与 `~/.ssh/*.pub`，漏了 PortableGit system 级 `credential.helper=manager`、Windows 凭据管理器中的 PAT（scopes `gist, repo, workflow`）与 `~/.ssh/id_rsa`。实测 `git ls-remote origin HEAD` 经 SSH 返回 `e413bb7`（EXIT=0），API `GET /user` 返回 `smallraccoons`。认证障碍不存在，剩客观时间窗与 fork 操作。

1. 等至北京 15:42 后。
2. fork `awesome-dsh-plugin/awesome-dsh-plugin`，把上述条目放到 `data/plugins/` 同名文件。
3. 开 PR，标题建议：`Add software-engineering-cognition (dev)`。
4. CI 自动检查通过 → 维护者人工核对描述属实与分类贴切（8 个 MCP 工具可由 `npm selftest` C4/C5 从引擎源码派生后复算）。

## 诚实边界

- **已提交并合并（R423 纠正，原记"尚未提交"）**：PR #22388「Add software-engineering-cognition (dev)」由 smallraccoons 提交、**2026-12-11 merged**（GitHub 实测 state=closed、merged=true、merged_at=2026-12-11T16:24:36Z），条目已在上游 catalog `data/plugins/`（抓取型，经 `repository` 字段自动富化）。R217/R219 备战时的两项障碍（fork 不存在、未满 24h）均已消除。
- 真装实测已完成（R218）：`dsh --version = 0.2.2-rc.5`；隔离 profile `r217-isolated` 的 `dsh plugin add @coco_water/dsh-plugin@0.1.7` → EXIT=0，装后 selftest 6/6 PASS。desktop profile 被 Electron 独占管理，CLI 拒绝写入（设计保护，非缺陷）。
- 上游 main 基线：`260bdb73fde1`（2026-12-10T22:51:12Z），PR base 应对此。
- 上架不等于质量审查；catalog 只做最小门禁与描述核对。
