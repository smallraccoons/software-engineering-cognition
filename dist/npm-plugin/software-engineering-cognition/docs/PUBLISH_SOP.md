# 发布 SOP

`@coco_water/dsh-plugin`（软件工程认知插件）的发布流程。一句话目标：**每次发布，都确保被发布物与当前源一致、用户可见文案与当前能力一致、市场显示是新的。**

## 前置

- 位于插件包目录（含 `package.json` 的目录），且引擎源树可用——包内 `python/` 引擎由 `build_plugin.py` 从引擎源树生成（复用 `pack.py` 的清单与脱敏投影）。
- npm 已登录，对 `@coco_water/dsh-plugin` 有发布权限。

## 1 · 发布前体检（代码与引擎）

```bash
npm run preflight
```

即 `python build_plugin.py --check`（引擎逐文件对账源）＋ `npm run build`（tsc）＋ `node scripts/selftest.mjs`（C1–C12 自证）。

- `--check` 报「哈希漂移」→ 引擎源树已变而 `python/` 未跟上：跑 `python build_plugin.py` 重建，再 re-check。
- selftest 不过 → 先修，勿往下走。

## 2 · 用户可见元数据审查（逐条核对，凡与当前能力不符即改）

- [ ] `description`（package.json）：写价值主张，不写功能清单；**不写易腐计数**（如「N 个工具」——每增删一次工具就过时一次）。
- [ ] `locale/zh.json` · `locale/en.json` 的 `meta.title` / `meta.description`：与 description 一致，双语同步。
- [ ] `README.md`：安装、故障排查、能力描述与当前版本相符。
- [ ] `CHANGELOG.md`：为本次版本补一条（用户可读；写事实与价值）。
- [ ] `version`（package.json）：按 SemVer 递增——破坏→major，功能→minor，修复→patch。

## 3 · 打包验证

```bash
npm run pack:check
```

即 build ＋ selftest ＋ `npm pack --dry-run`。dry-run 会触发 `prepack`（强制引擎从当前源重建），故打包到的引擎始终新鲜。核对 contents 清单：client.js、python/、locale/、CHANGELOG.md、README 俱在。

## 4 · 发布

```bash
npm publish
```

`prepack` 自动执行。确认以正确的 npm 账号登录。

## 5 · 发布后验证（勿跳过）

- [ ] npm：`npm view @coco_water/dsh-plugin version` / `description` 回新值。
- [ ] dsh-market：插件卡的描述与版本已更新、可搜到（描述源头＝npm 包元数据；市场若缓存旧快照，按其更新机制重新捕获）。
- [ ] 新装冒烟：干净环境装新版 → 工作台正常打开（无 404）；未建方向契约时显「第一步」引导（非技术文本墙）。

## 为什么是这些门禁

- **`prepack` ＋ `--check`**：被发布物（`python/` 引擎）会与引擎源树漂移。门禁强制「打包前重建＋逐文件对账」，结构性杜绝「过期引擎被发布」。
- **每次发布审查元数据**：用户可见文案（description/README）不逐次对账就会与当前能力漂移。「工具计数清单」式描述（5→8→11→13）随版本腐化、市场缓存旧快照即显古早——逐次审查是这类问题的对账机制。