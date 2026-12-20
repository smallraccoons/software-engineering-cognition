# 65 · 复发错误分析 SOP 与保障元机制（R320 / X24）

## 一、第一性：为什么"扫描 + waive 挂账"不算处置

`error_traverse.py`（R302）把 D 条归 5 类并判制度状态；`evolution_signal.py`（R51）读
S9/R29 标记；D/E 两类 disposition=waived 到 2027-03-31。它们都只**扫描/分类/挂账**，
没有任何一个环节回答"这个错误为什么第 N 次出现、产生层在哪、保障出口是什么"。

实测（8 份历史裁定 JSON + 稳定载体 `archive/.gate-verdict.json`）发现 **14 项复发签名**
跨 r318/r319 重现：等价表缺格坐标、MM-13 超限、DS/NPM 载体 stale、认知关系网/
多域元认知清单 stale 及其 PORT/PKA 派生项。这正是"暴露≠处置"在**重复错误域**的复现。

## 二、产生层接口缺口（根因）

`verdict.py#write`（L356–386）只把上一张裁定收据压成 `prev`，且**只归档 warns 清单**，
`errs` 签名从不落历史 ⇒ 复发无法跨轮检出。只读 `prev.errs` 检出为 0（prev 里没有 errs）。

修法不是逐实例补，而是补一个 append-only 错误签名历史载体
`archive/.recurrence-history.json`（`recurrence_sop.py#append_history`）：
- 每轮把当前裁定的 errs 签名 `{h,k,m,src,at}` 追加，按 `(h,src)` 去重；
- 复发检测按 `src` 分组，同一签名 `k` 跨 ≥2 个 `src` 即复发（`REPEAT_MIN=2`）；
- 历史导入用 `--seed-history`，把取证得到的历史裁定 JSON 签名固化到载体，
  导入后不再依赖 Temp 临时路径（符合"提取类中间产物须有消费判据"）。

## 三、六步分析 SOP（S1–S6，症状→产生层）

| 步 | 名称 | 含义 | 产物 |
|----|------|------|------|
| S1 | detect | 稳定载体读签名，跨 src 计数 | 复发判定 |
| S2 | classify | 复用 error_traverse 5 类根因形态 | 根因类 |
| S3 | institution | 定位制度缺陷（缺判据/waive 无复核） | 缺陷描述 |
| S4 | producer | 递归到产生层脚本与锚点 | 产生层路径 |
| S5 | guarantee | 保障出口：EXIT=1 判据或在册未过期 disposition | 出口标识 |
| S6 | reverse | 反向优化落点真实存在 | 回流锚点 |

无保障出口、无产生层锚点、S3 空 ⇒ 判红，不得 waive 静默续期（X24）。

## 四、四步元 SOP（M1–M4，改 SOP 的 SOP）

- **M1 反例定位**：哪一步未收敛（无产生层 / 无出口 / waive 过期 / 无反向落点）。
- **M2 接口升级**：改产生层接口而非逐实例补。本轮两次实际生效：
  ① 补 append-only 签名历史载体（verdict.write 只留 warns 的接口缺口）；
  ② 复发签名前缀（PORT/PKA）归一化后按根因而非症状前缀归类。
- **M3 重放收束**：同一裁定载体重跑，旧复发须被消或转成在册出口。
- **M4 认知回流**：改法写回 X24、D/M 账与本文档，下一轮换人可复现。

## 五、与既有机制的边界（防重造）

- 复用 `error_traverse.py` 5 类根因 + 7 态生命周期（cogledger），不重造分类；
- 复用 `evolution_signal.py` 三类信号（conflict/repeat/failure），不重造信号源；
- 复用 `.error-traverse-disposition.json` 的 waiver 登记，复发出口直接读它；
- 本模块只增"跨轮复发检出 + 分析链 + 保障出口对账"这一缺口层。

## 六、门禁与自检

- gate 体检位 `RS` = `check_recurrence_sop`；判据 `check_recurrence_sop` 入 MM-19
  （问题发现探针族，与 AL/ACL 同格）。
- `recurrence_sop.py --selftest` 6 项：正例 + 注入无元SOP/无保障出口/无产生层/
  无分析链/不查既有机制，全部被抓出才过。
- 只读稳定载体，不自动 waive 静默续期；创作裁定（是否补等价表条目、是否重装宿主）
  仍留人，机制只保证"复发必被发现、必附分析链与出口"。
