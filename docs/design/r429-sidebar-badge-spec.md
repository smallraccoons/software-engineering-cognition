# R429 侧边栏数字预览徽标规格 — 「工程认知 (n)」入口即状态

- 状态：规格定稿（只读研究产出；本文档是本轮唯一允许写的文件，未改任何代码）
- 适用对象：`dist/npm-plugin/software-engineering-cognition/client.js`（React 经 h() 渲染，无构建步骤）
- 证据基线：client.js revision `3482ac64d09d…`（1432 行；**注意**：本轮会话开始时为 1345 行，期间并行的 R429 L0「动作聚合带」（renderActionBand）落盘，行数漂移——本规格一律以**代码文本锚点**定位，行号仅作参考）；`ts/index.ts` L262-291（工作台端点）；cordis_inspect 活体槽位契约（本轮实查）；Client Event 目录（本轮实查）；`docs/design/r428-tool-guide-spec.md` §7（上轮对动态标签的否决及理由）。
- 世界知识：① armory ux-expert「Information Scent」（本轮抓取成功，HTTP 200）；② huggingface nextrade commit a8aa01ae（侧栏徽标聚合模式）——**本轮不可达**（huggingface.co 连接超时 ×2），按委派转述吸收并标注未验证；③ Nielsen「系统状态可见性」（启发式 #1，经 armory 参考间接引用 NN/g 研究）。
- 纪律：本规格不触碰 ts/index.ts、mcp_server.py、locale/*.json；不改侧栏结构、不改面板渲染体、不动 R428 成果与 R429 L0 动作带；端点未供数的项不造假计数。

---

## 0. 结论速览

1. **宿主拥有侧栏按钮**——活体槽位契约（cordis_inspect，本轮）：`sidebar.panellist` 注册字段仅 `{id(必), order, label(string|thunk)}`，目录原文「**the sidebar owns the button** and resolves its label from list metadata」。委派假设「侧栏按钮是我们注入的 DOM」**不成立**——我们注入的只有 label 字符串（thunk）与 Icon 组件；按钮 DOM/ARIA/CSS 归宿主。本规格据此选型。
2. **选型＝括号式文字后缀**：label thunk 在计数 >0 时返回「工程认知 (n)」，否则「工程认知」。角标 span 方案（按钮右上角）被否——契约无徽标字段、Icon 为 aria-hidden（角标对读屏不可见，仍须 label 带计数）、宿主按钮 DOM 未验证（溢出/居中风险）。两案对比见 §3.3.1。
3. **口径＝动作信号数**：`n = max(0, gate.n_err) + max(0, pending.total) + max(0, debts.overdue)`，各项不可读/未供数＝null 不参与（debts 端点未供数→自动缺席，不造假）。与 R429 L0 动作带（renderActionBand L996-1024）**同式同源**——侧栏与面板数字必须一致，否则信任崩塌。论证见 §3.1。
4. **显示规则＝单态**：n>0 显后缀；n=0（无论全清还是部分未知）与无数据一律素签。不做红/中性两态——字符串表面承载不了颜色（契约先决），且严重度语义已在面板卡徽章（gateBadge/debts 徽章）内建。论证见 §3.2。
5. **实现＝零钩子模块级徽标仓**：`BADGE` 普通对象＋`badgeLabel` thunk＋`updateBadge` 数据回调；**既不用原生 DOM textContent 也不用 React state**——徽标是官方 thunk 字符串投影，由宿主渲染。按钮在宿主层，不在注入层也不在 Panel 层。代码给死见 §3.3.2。
6. **更新时机**：apply() 一次性引导 fetch（非常驻轮询）＋ Panel load() 成功路径单行挂接（挂载/刷新/重试皆经此）；可见态变化才重发布（`ctx.slots.register` 同 id 重注册→`slots/changed`→宿主再投影）；宿主不响应重注册时降级为自然投影（locale/面板切换/会话事件），陈旧有界。见 §3.4。
7. **可访问性**：计数经 label 进入按钮可及名（宿主从 list metadata 解析 label）；Icon 保持 aria-hidden；「工程认知，2 项待处理」整句式 aria 在当前槽位契约下**不可达**（无 aria 字段），记为宿主侧特性请求；若 UIA/SR 实证「(2)」不被朗读，缓解＝badgeSuffix 值改「 · {n} 项待处理」（一行值变更，结构不动）。见 §3.5。
8. **新增 I18N 键仅 1 个**：`badgeSuffix`（zh/en 同值 `' ({n})'`，语言中性）。ariaWithCount 不设键——无消费面，死键即负债。见 §4。
9. **验收**：UIA 实点（按钮名含计数/0 无后缀/数据变化后更新/结构不变）＋ grep（键对称/挂接点/零新钩子/Icon 未动）＋ cordis_inspect（重注册后 occupants 仍唯一、order 30、active）。见 §5。

---

## 1. 现状审计（侧栏注入机制实读结论）

### 1.1 注入点（代码实况）

client.js 现行 L1420-1425（锚点文本 `ctx.slots.inject('sidebar.panellist'`）：

```js
ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
  name: 'sidebar.panellist', id: 'sec-cognition', order: 30,
  // thunk label（槽位契约：string | (() => string)）：宿主每次投影重读——
  // locale 切换自动刷新侧栏入口，无需重注册（官方 thunk 语义）。
  label: () => makeT().label,
}, Icon));
```

- 委派消息估「约 L980-1000 区段、全文件约 1310 行」——**均已过时**：r428 规格落盘后文件曾为 999 行→本轮会话开始 1345 行→并行 L0 落盘后 1432 行；注入现居 L1420。行号不可作锚，本规格全部给代码文本锚点。
- Icon 组件（锚点 `function Icon(props)`，现行 L564）：闭环箭头＋勾 SVG，消费 `props.size`（缺省 20），`active` 不用，`aria-hidden: true`、`pointerEvents: 'none'`、扁平品牌蓝 #247bbf、无背景片（宿主自绘选中底）。**本轮不改**。

### 1.2 宿主槽位契约（cordis_inspect 活体实查，本轮）

`Slots.listSubTree(root='sidebar.panellist')` 返回：

- **注册 schema**：`id: string（必填，"Your cell key…reusing a shipped id puts you in THAT cell and replaces it"）`、`order: number（可选，升序）`、`label: string | (() => string)（可选）`。**无 badge/count/aria 字段**——注册面能承载的只有这三个字段。
- **目录原文**：「Global panel icons. Each list id addresses the matching main panel; **the sidebar owns the button and resolves its label from list metadata**.」label 描述：「Display text where the owner projects one (nav rows, tabs). **A thunk is re-read on every projection**, so localized text follows the active locale without re-registering.」
- **ownerProps**（Icon 消费）：`{size: number（方形边长 px）, active: boolean（本面板是否选中）}`。
- **occupants**（活体 7 条）：plugins(0)/dsh-market(1)/schedules(10)/lingshu(20)/forge-review(20)/**sec-cognition(30, active:true)**。同 id 重注册＝替换语义（cell key），不产生重复 occupant。

**审计结论①**：按钮由宿主绘制与命名；插件可控表面＝label 字符串（经 thunk 在每次投影重读）＋ Icon 渲染树。「给按钮加 span 徽标」在契约上**无正规入口**——除非借 Icon 组件内部渲染（§3.3.1 方案 B，被否）。

**审计结论②**：label thunk 是宿主拉取模型（「re-read on every projection」）。活体 Client Event 目录（本轮实查）提供四个事件：`slots/changed`（「An ordinary Slot declaration or entry registration set changed」）、`locale/change`、`theme/change`、`connection/reset`。其中 **slots/changed 是插件侧唯一可主动触发的再投影杠杆**（同 id 重注册即改变 registration set）——R428 §7「客户端无主动刷新信号」的论断在本轮有了反证候选（重注册路径），其宿主响应行为未验证，列入验收 #7 与降级条款（§3.4.4）。

### 1.3 Panel 数据流与派生读数（锚点实读）

- 加载：`load`（React.useCallback，锚点 `const r = await fetch('/plugins/sec-cognition/status'`）——`setState({phase:'loading'})` → fetch（credentials same-origin，accept json）→ `!r.ok` 抛错 → `j.ok === false` 抛错（外层失败不得冒充就绪）→ `alive` 卸载守卫 → `setState({ phase: 'ready', data: j })`（现行 L1139）。挂载自动 load（useEffect [load]）；刷新按钮与 error 相 retry 均调 load()。
- 派生（现行 L1155-1169 区段）：
  - `gateReadable = !!(gateDataRaw && typeof gateDataRaw.n_err === 'number')`——gate 降级形态（{error}/{raw,stderr}）下 n_err 缺，不得假绿；
  - `pendingCount`：`pendingData.total`（number）→ 回落 `pendingData.pending` 数组长度 → 皆无则 null（rulings_pending 恒回 {total,pending,note} 三键，数键恒 3 是假读数——R425 UX 审查修正，原样保留）；
  - `debtsOverdue`：`sections.debts.data.overdue`（number）否则 null——**端点当前未供 debts**（ts/index.ts L280 `sections:{gate, brief, pending}`），恒 null，预埋不造假。
- R429 L0 动作带（并行落盘，锚点 `function renderActionBand`，L996-1024）：`signals = {err, pending, overdue}`（null＝未供数/不可读）；`n` 只累加 `typeof === 'number' && > 0` 的项（负数/零不计——数据异常防护）；三态＝动作（n>0）／全清（n=0 且三项皆 known）／部分未知（n=0 但有一项不可读）。调用处（L1354-1358）传 `{err: gateReadable ? gateDataRaw.n_err : null, pending: pendingCount, overdue: debtsOverdue}`。

**审计结论③**：侧栏徽标的口径、null 语义、正项累加规则必须与 renderActionBand **逐字同式**——同一份端点数据，侧栏说「有 2 项」而面板带说「一切正常」即自相矛盾。本规格因此定义独立同式实现（`actionSignals`＋`deriveBadgeN`，§3.3.2）而非重构 L0 调用处（边界：不改面板体）；两处以注释互引，L0 若日后抽出共享 helper 可切换（协调注记见 §6.4）。

### 1.4 上轮否决记录（r428-tool-guide-spec.md §7）与本轮应答

R428 对「动态标签（显待裁决数）」的否决理由三条，逐条应答：

| # | R428 §7 原文理由 | 本轮应答 |
|---|------------------|----------|
| 1 | 「label thunk 是被动拉取（宿主仅在投影时机重读，客户端无主动刷新信号）」 | 活体 Event 目录实证 `slots/changed` 存在；同 id 重注册＝改变 registration set＝应触发该事件→宿主再投影。作为主路径写入设计（§3.4.3），宿主响应行为未验证→验收 #7 实证＋降级条款兜底（§3.4.4）。 |
| 2 | 「唯一数据源在 Panel 内（面板未打开时不挂载，侧栏入口闭着时没有数）」 | apply() 一次性引导 fetch（§3.4.1）：侧栏不再依赖 Panel 挂载——入口自身就是状态（Nielsen #1）。 |
| 3 | 「为侧栏加常驻 fetch 既违背『只读呈现、不假绿』纪律，又会引入陈旧计数风险」 | 引导 fetch 是**每页加载一次**的一次性只读调用（非常驻轮询），与面板打开时同一端点同一纪律；陈旧风险由「可见态变化才重注册＋每次 load 同步仓」压制（§3.4.2-3），且明确拒绝 localStorage 持久化（陈旧数＝造假，§6.3）。 |

### 1.5 本轮未能实证的宿主细节（诚实声明）

宿主按钮的 DOM 细节（label 是可见文字还是仅 title/tooltip、按钮 CSS 是否 position:relative/overflow）本轮**未能直接观察**：Electron 渲染层 a11y 树未展开（仅 14 节点）、截图受模型图像输入限制、app.asar 成员不可读、GUI HTTP 入口 401（需连接令牌）。槽位目录「Display text where the owner projects one (**nav rows**, tabs)」提示存在文字投影面，但不足以定论。**影响**：方案 A 的「点开前可见性」最终取决于宿主投影行为——验收 #2 设 UIA 实证点；若实证 label 仅悬停可见，信息气味降级为「悬停预览」（仍优于无），方案 B 为备选（§3.3.1、§3.6.3）。

---

## 2. 世界知识映射（来源→原理→本规格落点）

### 2.1 信息气味（information scent）

- **来源**：armory ux-expert《UX Design Principles》（本轮抓取，HTTP 200）：https://raw.githubusercontent.com/Mathews-Tom/armory/refs/heads/main/skills/ux-expert/references/ux-principles.md
- **原文**：Strong scent signals 明列「**Numeric previews in navigation items ("Alerts (3)" not just "Alerts")**」；Weak scent signals 明列「Collapsed sections with no preview of what's inside」与「Unlabeled icons」。
- **落点**：现状入口是「光秃秃『工程认知』＋无文字图标」——正属 weak signal（未标图标仅当普遍隐喻时可接受，闭环箭头不是普遍隐喻）。本规格把入口升为「工程认知 (2)」——数字预览即强气味信号；用户点开前即可判断「里面有没有我要的事」，减少无效开合（气味弱→放弃探索/盲目点击）。格式逐字对齐原文示例「Alerts (3)」。

### 2.2 侧栏徽标聚合模式（真实工程实践）

- **来源**：huggingface.co/spaces/ismail91/nextrade-ai commit `a8aa01ae94d66ee78fc0c8b5f45ec626c10239b7`（侧栏徽标＋顶栏红点与「未读状态」同步，localStorage＋实时事件）。**本轮不可达**（连接超时 ×2）——按委派转述吸收，标注未验证；若需逐字引用，施工轮复取。
- **落点（吸收模式）**：「导航项徽标＝后端状态的聚合投影，数据回来即同步」——本规格的 BADGE 仓＋updateBadge 挂接即此模式。
- **落点（有意偏离，须论证）**：该模式用 localStorage 持久化未读态。本规格**拒绝**持久化：① 状态徽标≠未读计数器——本面板无「已读/未读」状态可同步，计数是**当下状态**而非累积量；② 持久化会把上个会话的陈旧数当新数显示＝造假（违背「不假绿」自身纪律，也正是 R428 §7 否决理由③的「陈旧计数风险」）；③ 「实时事件」半边映射为 slots/changed 重发布＋自然投影（§3.4），无 WebSocket 推送面——端点是拉取模型，如实呈现拉取模型的有界新鲜度。

### 2.3 Nielsen「系统状态可见性」（启发式 #1）＋ 渐进披露

- **来源**：Nielsen《10 Usability Heuristics》#1「Visibility of system status」；armory 参考引 Shneiderman (1996)「Overview first, zoom and filter, then details on demand」，其 Layer 1 明列「**Status summary badges (e.g., "3 alerts", "2 pending approvals")** … visible without any interaction」。
- **落点**：入口即状态——不点开也知道「系统健康／有待办」。徽标是面板的 Layer-1 概览投影：侧栏回答「有没有事」（presence），面板回答「什么事、多严重」（severity：L0 带动作/全清/部分未知三态＋卡徽章错误/警告色）。两层分工即渐进披露：Tier 1 零交互可读，Tier 2 一跳可达（点开面板看分解）。另采同参考「Change blindness」条：「Do not use color alone to indicate state changes…Use color + icon + text」——本徽标以**文字数字**为信号（非纯颜色），合规；其「脉冲/闪烁徽标」建议**有意不采**（§3.2.3）。

---

## 3. 徽标设计

### 3.1 数据口径：动作信号数

**公式（与 renderActionBand L998-1002 逐字同式）**：

```
err     = sections.gate.data.n_err    （typeof number 否则 null；gate 降级形态 {error}/{raw,stderr} → null）
pending = sections.pending.data.total （number；回落 .pending 数组长度；皆无 → null；sections.pending 为数组 → 其长度）
overdue = sections.debts.data.overdue （number 否则 null；**端点未供 debts → 恒 null**）

n = Σ(仅累加 typeof === 'number' 且 > 0 的项)     // 负数/零不计——数据异常防护，同 L0
known = (err、pending、overdue 三者皆 number)
```

**显示判定**：`n > 0` → 显后缀；`n = 0`（无论 known 与否）或无数据/通道失败 → 素签。内部保留 known 位（与 L0 三态对齐），但侧栏不渲染三态（§3.2.2）。

**debts 未供数→缺席不造假**：当前端点（ts/index.ts L280）只供 gate/brief/pending——overdue 恒 null，徽标实际＝n_err＋pending.total；**将来端点供 debts 后，actionSignals 自动纳入 overdue，零改动**。任何一项不可读时：该项不计入和（不假零），known=false（内部位），徽标行为与 n=0 一致（素签）——「不知道」与「没有」在侧栏同为静默，但在面板 L0 带分显「部分未知」与「全清」（分工见 §3.2.2）。

**为什么是「动作信号数」而非「卡片数」或「错误数」**：

1. **vs 卡片数**：gate 卡 0 错误时照样存在——卡片数恒为 ~3（gate/brief/pending 恒供数），**常数＝零信息**（ux-principles：数字须可行动，常数即噪音）；且卡片含只读参考卡（brief/criteria/jr）——把「读」与「做」混进一个数，用户无法从数字判断「点了有没有事要做」。
2. **vs 错误数（仅 n_err）**：待裁决（pending）与逾期欠账（overdue）同为动作信号——前者要用户裁决、后者要用户清账；只显错误会在「有 2 项待你裁决而门禁全绿」时显 0，**恰恰在需要行动时气味失效**。且与 L0 带口径（三项求和）不一致——侧栏与面板数字打架＝信任崩塌。
3. **动作信号数**：每一项都对应「有人得做点什么」——徽标精确回答气味之问「点开会不会有事找我」；分解数字（错误几、待裁决几、逾期几）一跳可达（L0 带 chips 可点定位），侧栏只承载一个数＝一个组块（Miller：7±2 之「1」，导航面不超载）。
4. **与 L0 同式**：同一份端点数据两处呈现，公式必须同一——这是本口径的工程硬约束（§1.3 审计结论③），非可选偏好。

### 3.2 显示规则

#### 3.2.1 计数＝0 → 隐藏徽标（素签）

- **噪音规避**：常驻「(0)」是负信息——占用与真信号同一视觉位却说「没有事」；侧栏是扫视面（ux-principles F-pattern/视觉权重预算），每个像素都在与其它导航项竞争注意力。
- **惯例对齐**：徽标＝presence 信号（§2.2 HF 红点仅未读时显；§2.3 Nielsen 概览徽标「3 alerts」——从无一产品介绍显「0 alerts」徽标）。
- **狼来了效应**：若 0 也显，用户学会忽略徽标——真信号出现时同样被忽略（badge fatigue）。静默是徽标的可信度基础。
- **自身纪律一致**：「不装懂、不假绿」——显 0 不是假，但常驻 0 制造「永远有事/永远没事」的恒定幻觉，与「入口即状态」的本意（状态**变化**才可读）相悖。

#### 3.2.2 单态决定（不做 err>0 红 / 其余中性的两态）

**决定：统一一态（素色文字后缀），不做两态。** 三条理由，按决定性排序：

1. **契约先决（决定性）**：label 是 `string | (() => string)`——纯字符串表面**承载不了颜色**。两态必须借 DOM 注入（方案 B 的 span），而方案 B 已被 §3.3.1 否掉。契约把选择权收走了——这不是偏好，是硬约束。
2. **语义分工**：严重度已在面板内建——gateBadge（健康/有告警/有错误，错误色/警告色，L1372 区段）、debts 卡「有逾期」警告徽章、L0 带动作/全清/部分未知三态。侧栏回答「有没有事」，面板回答「多严重」——两态徽标是把面板语义压扁进导航面，违反 §2.3 的两层分工。
3. **颜色词汇总量克制**：ux-principles「Use one accent color for critical/actionable items. **Reserve red for genuine alerts**」——侧栏徽标是 presence 信号不是告警；真正的告警面（gate 卡徽章）已有红色。侧栏再引入「有时红有时灰」会制造第二套颜色词汇总量，用户须先学「红＝有错误」才能读——导航面不应要求学习成本。

**两态何时值得重启**：仅当方案 B 被激活（宿主按钮 DOM 验证通过、span 可注入）且用户实证「扫一眼分不清有无错误」时——届时 err>0 → `var(--dsw-alias-state-error-primary, #c0392b)`、其余 → `var(--dsw-alias-label-tertiary)`（值已备于 §3.6.3，当前不启用）。

#### 3.2.3 无动画、无脉冲

ux-principles「Change blindness」条称「徽标变化后脉冲 2-3 秒非噱头」——**有意不采**：侧栏徽标是常驻导航面的恒定元素，脉冲会把扫视面变成闪烁源（注意力干扰＞变化提示收益）；数字的出现/消失本身已是可见变化，导航面不需要额外的前注意属性。克制即纪律。

### 3.3 实现点

#### 3.3.1 两案对比与选型（按钮右上角角标 vs 文字后括号式）

| 维度 | 方案 A：label 文字后缀「工程认知 (2)」 | 方案 B：Icon 内注入右上角角标 span |
|------|--------------------------------------|-----------------------------------|
| 契约支持 | **正规字段**——label 是注册 schema 明文（string\|thunk），宿主「resolves its label from list metadata」 | 注册 schema **无徽标字段**；唯一 DOM 入口是 Icon 组件渲染树（借宿主按钮内部空间） |
| 可访问性 | 计数进入按钮可及名/tooltip（宿主从 label 解析）——**读屏天然可得** | Icon 为 aria-hidden（L531）→ 角标对读屏**不可见**；仍须 label 带计数——A 不可省，B 只是叠加 |
| 布局风险 | 零——不触按钮 DOM，文字随宿主 label 样式流式排布 | 未验证：宿主按钮是否 overflow:hidden（角标出血会被裁）、flex 居中是否被 wrapper 破坏、20px 图标上 13px 角标比例 cramped；「无背景片」约定可能冲突 |
| 点开前可见性 | 取决于宿主 label 投影面（nav rows 显文字；若仅 tooltip 则降级为悬停预览——§1.5 未实证） | 图标角上常驻可见——前注意属性（颜色＋位置），可见性最强 |
| 更新机制 | 同一投影瓶颈（thunk 重读）——无差异 | 同一投影瓶颈（Icon 重渲染）——无差异 |
| 实现成本 | 一个 thunk 改引用＋仓/helper | wrapper 重构 Icon 渲染树＋仓＋样式＋DOM 验证前置 |

**选型：方案 A。** 决定性理由：① A 是契约正规面，B 是借宿主 DOM 空间的越界操作（本插件 R427 教训——DOM/组件形态误用曾致整槽 blanking，对不可控表面保持克制是存活纪律）；② B 的可访问性缺口使 A 无论如何都要做——B 的净增量只剩「角上可见」，而其代价是未验证的布局风险；③ A 的格式逐字对齐 §2.1 参考示例「Alerts (3)」。B 留作备选：仅当验收 #2 实证宿主 label 完全不投影（连 tooltip 都无）且先行 DOM 验证通过时激活（§3.6.3 预案）。

#### 3.3.2 精确改法（代码给死；锚点＋全量代码）

**按钮在哪一层**（委派问「注入层还是 Panel 组件层」）：**都不是——宿主层。** 按钮由宿主依 list metadata 绘制（§1.2 目录原文）；注入层（apply）提供 label thunk 与 Icon；Panel 组件层只提供数据。因此徽标的「更新」不是改 DOM 也不是改组件 state，而是**改模块级仓＋触发宿主再投影**。

**零钩子纪律判定**（委派问「textContent 还是 React state」）：**两者皆否。**
- 不用原生 DOM textContent：按钮 DOM 归宿主（§1.2），插件直接改写宿主元素＝越界（与「无对抗代码」审计结论冲突），且宿主重渲染会覆盖手改——脆弱的影子 DOM 操作。
- 不用 React state：徽标读数发生在**宿主**的渲染里（thunk 被宿主调用），不在任何插件组件的 render 里——插件侧没有可挂 state 的组件；给宿主渲染路径塞 state 等于给 thunk 加副作用（渲染期副作用，反模式）。
- **正解**：模块级普通对象 `BADGE`（零钩子，与 R427「被当普通函数调用的组件不得用 useState」教训同源——仓是纯数据，读取发生在 thunk 调用时，写入发生在数据回调里，两端都不在 render 期）。badgeLabel 在每次宿主投影时重读仓——与既有 `() => makeT().label` 的调用形态完全同构（makeT 同样读模块级 LOCALE_SVC），无新范式。

**新增模块级代码**（插入位置：TOKEN 对象定义之后、`function Icon(props)` 之前——R429 徽标段整块＋注释；全部为工厂闭包内普通声明，工厂仍无副作用，副作用全部收敛在 apply()）：

```js
// —— R429 侧栏徽标：模块级徽标仓（零钩子——纯对象；读取在宿主投影的 thunk 调用时，
// 写入在数据回调里；两端均不在任何 render 期。与 R427 钩子教训同源：普通数据不走 state）。
// 口径与 renderActionBand（R429 L0 动作聚合带）逐字同式——侧栏与面板数字必须一致；
// 两式分离是边界使然（不改面板体），L0 若抽出共享 helper 应切换为共用（见设计文档 §6.4）。
const BADGE = { n: null, known: false };   // n：动作信号数；null＝尚无数据/未知（不假零）
let republishSidebar = null;               // apply() 内设置：同 id 重注册→slots/changed→宿主再投影

// 从端点 payload 的 sections 派生三信号——语义逐行对齐 Panel 内 gateReadable/pendingCount/
// debtsOverdue（含 pending 的 total→数组长度回落；debts 未供数→null 不造假）。
function actionSignals(data) {
  const sections = (data && typeof data === 'object' && data.sections && typeof data.sections === 'object')
    ? data.sections : {};
  const gd = sections.gate;
  const gateData = (gd && gd.data && typeof gd.data === 'object' && !Array.isArray(gd.data)) ? gd.data : null;
  const err = (gateData && typeof gateData.n_err === 'number') ? gateData.n_err : null;
  const pd = sections.pending ? sections.pending.data : null;
  let pending = null;
  if (pd && typeof pd === 'object' && !Array.isArray(pd)) {
    pending = (typeof pd.total === 'number') ? pd.total
      : (Array.isArray(pd.pending) ? pd.pending.length : null);
  } else if (Array.isArray(pd)) {
    pending = pd.length;
  }
  const dd = sections.debts;
  const debtsData = (dd && dd.data && typeof dd.data === 'object' && !Array.isArray(dd.data)) ? dd.data : null;
  const overdue = (debtsData && typeof debtsData.overdue === 'number') ? debtsData.overdue : null;
  return { err: err, pending: pending, overdue: overdue };
}

// 累加规则与 renderActionBand 同式：仅计 typeof number 且 >0 的项；known＝三项皆 number。
function deriveBadgeN(sig) {
  let n = 0;
  if (typeof sig.err === 'number' && sig.err > 0) n += sig.err;
  if (typeof sig.pending === 'number' && sig.pending > 0) n += sig.pending;
  if (typeof sig.overdue === 'number' && sig.overdue > 0) n += sig.overdue;
  const known = (typeof sig.err === 'number') && (typeof sig.pending === 'number')
    && (typeof sig.overdue === 'number');
  return { n: n, known: known };
}

// 徽标 label（thunk 体）：n>0 → 「工程认知 (n)」；否则素签。fail-safe：字典异常
// （suffix 缺 {n} 占位）回落素签——绝不渲染出「({n})」字面量。
function badgeLabel() {
  const t = makeT();
  const n = BADGE.n;
  if (typeof n !== 'number' || !(n > 0)) return t.label;
  const suffix = String(t.badgeSuffix || '').replace('{n}', String(n));
  if (suffix.indexOf('{n}') >= 0) return t.label;
  return t.label + suffix;
}

// 可见态签名：0 与 null 同为「无徽标」——只有可见态变化才值得重发布（去重，防事件风暴）。
function badgeVisibleN() {
  return (typeof BADGE.n === 'number' && BADGE.n > 0) ? BADGE.n : 0;
}

// 数据回调（apply 引导 fetch 与 Panel load() 成功路径共用）：ok:false/空 payload 不动仓
// （保留前值或未知——通道失败不造假、不清已有真读数）；可见态变化才重发布。
function updateBadge(data) {
  try {
    if (!data || data.ok === false) return;
    const prevVis = badgeVisibleN();
    const d = deriveBadgeN(actionSignals(data));
    BADGE.n = d.n;
    BADGE.known = d.known;
    if (badgeVisibleN() !== prevVis && typeof republishSidebar === 'function') {
      republishSidebar();
    }
  } catch (e) { /* fail-safe：徽标失败不影响主流程（入口已素签在位） */ }
}
```

**apply() 改动**（锚点 `ctx.slots.inject('sidebar.panellist'`，现行 L1420-1425 及其后）：

```js
// ① 既有 inject 注册：label 由 `() => makeT().label` 改为 badgeLabel（唯一改动行）——
ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
  name: 'sidebar.panellist', id: 'sec-cognition', order: 30,
  label: badgeLabel,
}, Icon));
// ② 新增（紧随其后）：重发布器＋一次性引导读取。
if (typeof republishSidebar !== 'function') {
  republishSidebar = function () {
    try {
      // 同 id 重注册＝cell 替换语义（槽位目录原文），不产生重复 occupant；
      // 目的仅是改变 registration set → 触发 slots/changed → 宿主再投影 → thunk 重读仓。
      // 固定/取消固定态由宿主按 id 持有，重注册不改 id，钉住状态应不受影响（验收 #7 实证）。
      ctx.slots.register({
        name: 'sidebar.panellist', id: 'sec-cognition', order: 30,
        label: badgeLabel,
      }, Icon);
    } catch (e) { /* 重注册失败：入口已在位，等自然投影（降级条款，设计文档 §3.4.4） */ }
  };
}
// 一次性引导读取（每页加载至多一次；fire-and-forget；不 await、不轮询）：
// 侧栏入口不再依赖 Panel 挂载——入口自身即状态（Nielsen #1）。通道不可用→仓保持未知→素签。
try {
  fetch('/plugins/sec-cognition/status', {
    credentials: 'same-origin',
    headers: { accept: 'application/json' },
  })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (j) { updateBadge(j); })
    .catch(function () { /* 通道不可用：素签，不装懂 */ });
} catch (e) { /* fail-safe */ }
```

**Panel load() 挂接**（与面板体的唯一接触点——数据回调一行，非渲染体；锚点 `setState({ phase: 'ready', data: j });`，现行 L1139，**其后**插入）：

```js
if (!alive.current) return;
setState({ phase: 'ready', data: j });
updateBadge(j);   // ← R429 唯一新增行：徽标仓同步（挂载/刷新/retry 三路 load 皆经此）
```

**为何这一行不违反「不改面板体」**：它位于 load() 的数据成功路径（setState 之后），不触碰任何渲染结构（header/body/卡序/磁贴/L0 带全部原样）；行为对面板自身零影响（updateBadge 只写模块仓，仓只被侧栏 thunk 读）。若边界严格到「load() 也不许碰」，降级模式＝仅引导 fetch 供数（徽标在页面加载时定格，面板刷新不续新）——不推荐，但可接受；本规格按推荐案执行。

**Icon：不动**（aria-hidden/size 消费/无背景片全部原样——方案 B 未激活，Icon 无徽标职责）。

### 3.4 更新时机

1. **首次加载（引导）**：apply() 的 fire-and-forget fetch（§3.3.2 ②）→ updateBadge → 可见态 0→n 变化 → republishSidebar → `slots/changed` → 宿主再投影 → badgeLabel 重读仓 → 徽标出现。预期时延＝端点响应（gate 首跑较慢、收据缓存后加快）＋一次投影。引导 fetch 每页加载至多一次（非常驻）——成本＝端点一次（三个只读工具，与面板打开时同量）；这是「入口即状态」的代价，明示接受。
2. **每次 refresh**：Panel load() 成功路径 `updateBadge(j)`（挂载自动 load／刷新按钮／error 相 retry 三路皆经此）→ 仓更新 → 可见态变化才重发布。**去重**：数据未变的重复刷新（如连点刷新）可见态签名不变→不重注册→无事件风暴、无投影 churn。
3. **重发布机制（主路径）**：`ctx.slots.register` 同 id 重注册改变 registration set → 活体 Event 目录的 `slots/changed`（「entry registration set changed」）应被触发 → 宿主再投影 sidebar.panellist → thunk 重读。**宿主响应行为本轮未实证**（§1.5）——验收 #7 以 cordis_inspect（occupants 唯一性）＋UIA（按钮名更新）实证。
4. **降级（兜底，明示接受）**：若宿主对重注册不投影，徽标退化为**自然投影驱动**——`locale/change`（切语言）、面板切换（ownerProps.active 变→侧栏重渲染）、会话/工作区事件、`theme/change`、`connection/reset`（活体 Event 目录，本轮实查）。陈旧度以用户/宿主活动为界，**永不劣于现状**（现状＝静态标签，永不变）。
5. **不做的事**：不轮询、不设定时器（timer 服务存在但拒用——端点每次调三个工具，轮询＝无谓成本＋「伪实时」观感）；不监听 fetch 之外的数据面（无 WebSocket 推送面，如实呈现拉取模型的有界新鲜度）；不做 localStorage 持久化（§2.2 偏离论证）。

### 3.5 可访问性

1. **按钮可及名含计数**：宿主「resolves its label from list metadata」——label 字符串即按钮的命名/tooltip 来源（宿主行为；title 与 aria-label 是否双投影未实证，§1.5）。计数 >0 时按钮可及名＝「工程认知 (2)」／「Cognition (2)」——**验收 #2 UIA 实点**读按钮名核对。若宿主命名不含 label（极端情形），计数至少经 tooltip 可达（悬停可读），并记宿主侧缺陷上报。
2. **整句式 aria（「工程认知，2 项待处理」）当前不可达**：注册 schema 无 aria 字段，插件无法单独设置按钮 aria-label——**不造假**（不借 Icon 内部塞 aria 节点制造双重朗读）。记为宿主侧特性请求（slot 注册增 ariaLabel 字段）。**机制内缓解**：若验收实证「(2)」不被读屏朗读（部分 SR 对括号数字处理不一），将 badgeSuffix 值由 `' ({n})'` 改为 `' · {n} 项待处理'`——一行值变更，label 变为自描述句「工程认知 · 2 项待处理」，可及名与视觉同步升级（代价：导航面文字变长——以实证证据决定，不预先牺牲扫视简洁性）。
3. **Icon 处理**：保持 `aria-hidden: true`（L531 原样）——徽标不在 Icon 内（方案 A），不存在「计数被 aria-hidden 吞掉」问题；计数唯一存在于 label（按钮名），**无双重朗读**。
4. **键盘/焦点**：零改动——按钮语义归宿主，本规格不触其 DOM。
5. **对比度/动效**：徽标文字继承宿主 label 样式（不引入新对比度面）；无动画（§3.2.3）。

### 3.6 样式

#### 3.6.1 本方案不新增 TOKEN（决定）

徽标是 label 字符串的一部分，样式由**宿主按钮文本样式**托管（插件不 import 宿主 Client 包、不触宿主 DOM——L6 纪律）。尺寸/圆角/位置三问在方案 A 下的答案：**位置＝文字内联后缀**（紧跟 label 文本，「工程认知 (2)」）；**尺寸/圆角＝继承宿主 label 样式**（不可亦不应覆盖——覆盖宿主样式＝越界）。

- `TOKEN.badge`（现行 L422 区段：fontSize 11/padding '1px 8px'/borderRadius 10/border '1px solid'）是**面板内卡头徽章**样式——表面不同（卡内 span vs 宿主 label 文本），**不复用、不冲突、不改**。
- 复用现有变量的情形只存在于方案 B 预案（§3.6.3）——当前不落地。

#### 3.6.2 与方案 B 的视觉对比结论（存档）

角标方案（右上角 13px 圆点数字）前注意属性最强（颜色＋位置＋尺寸），但：宿主按钮 DOM 未验证（溢出裁剪/居中破坏风险）、Icon aria-hidden 致读屏缺口（A 仍须做）、20px 图标上角标比例局促。**A 的「悬停/投影可见」弱于 B 的「常驻角上可见」，但 A 的契约安全＋可访问性免费＋零布局风险胜出**——导航面徽标的第一属性是「不破坏宿主导航」，第二才是「最强可见」。

#### 3.6.3 方案 B 预案（不落地，仅存档；激活前置＝§1.5 DOM 验证通过）

若未来激活（验收 #2 失败＋DOM 验证通过），TOKEN 新键给死（复用现有变量，宿主按钮需 position:relative——验证项）：

```js
sideBadge: {
  position: 'absolute', top: 0, right: 0,
  minWidth: 13, height: 13, padding: '0 3px',
  fontSize: 9, fontWeight: 700, lineHeight: '13px', textAlign: 'center',
  borderRadius: 7, whiteSpace: 'nowrap', pointerEvents: 'none',
  background: 'var(--dsw-alias-state-error-primary, #c0392b)',
  color: 'var(--dsw-alias-label-primary-inverse, #fff)',
  border: '1px solid var(--dsw-alias-card-fill, #fff)',
},
```

两态色值（若届时论证重启，§3.2.2）：err>0 → `var(--dsw-alias-state-error-primary, #c0392b)`；否则 → `var(--dsw-alias-label-tertiary, gray)` 底＋`var(--dsw-alias-label-primary, inherit)` 字。当前均不启用。

---

## 4. I18N 键（zh/en 给死，对称）

**新增仅 1 键**：

| 键 | zh | en | 说明 |
|----|----|----|------|
| badgeSuffix | `' ({n})'` | `' ({n})'` | 前导空格＋半角括号（对齐任务示例「工程认知 (2)」与参考「Alerts (3)」）；两语**同值**——语言中性标点，键存在两字典为对称与未来分化留位 |

- **插入位置**：zh 字典 `bandPartial: '暂无待处理 · 部分读数不可用',`（现行 L113）之后；en 字典 `bandPartial: 'Nothing pending · some readings unavailable',`（现行 L264）之后——与 R429 L0 动作带键（actionBand/allClear/bandPartial）同族相邻，**两语键序保持一致**（r428 规格 §6 惯例）。
- **{n} 占位惯例**：沿用既有消费模式 `t.itemArrayN.replace('{n}', String(item.length))`（L682）与 `t.actionBand.replace('{n}', String(n))`（L1012）——badgeLabel 同式（§3.3.2），无新范式。
- **locale/*.json 不改**：仅插件 meta；新键经 `svc.registerAll({secCognition:{zh,en}})`（apply 内，现行 L1412）自动注册；服务缺失/键未解析→makeT 逐键回落内联（fail-safe）。
- **ariaWithCount 不设键（决定）**：当前槽位契约无 aria 面（§3.5.2），无消费面的键＝死键负债。整句式的未来落点是 badgeSuffix 值变更（' · {n} 项待处理'），非新键。
- **既有键处置**：label/title/badgeOk 等全部不动；badgeOk/badgeWarn/badgeErr（面板卡徽章文案）与侧栏徽标无关，不混用。

---

## 5. 验收标准（UIA 实点可验＋grep 可验）

**前置**：施工后加载插件，端点 /plugins/sec-cognition/status 可达；UIA 指 Windows UI Automation 读侧栏按钮。

1. **grep·键对称**：`badgeSuffix` 在 zh/en 字典各 1 处（共 2 命中），值均为 `' ({n})'`；两字典键序一致（badgeSuffix 紧随 bandPartial）。
2. **UIA·计数>0**：端点供数使 n>0（如 gate.n_err=2）→ 引导 fetch 后任一再投影（切语言再切回、或切换面板）→ 侧栏按钮可及名＝「工程认知 (2)」（zh）/「Cognition (2)」（en）——**名含数字且与面板 L0 带数字一致**（同 fetch 同口径；面板打开时核对带显「2 项待处理」）。
3. **UIA·计数=0 无徽标**：三项皆 known 且全 0 → 按钮名＝素「工程认知」，无后缀、**无「(0)」**；部分未知（debts 未供→overdue null）且 n=0 → 同为素签（内部 known 位不渲染）。
4. **UIA·更新**：改变数据后点面板「刷新」→ 按钮名在再投影后更新为新计数；**数据未变的重复刷新→无 slots/changed 风暴**（去重：连续刷新后 cordis_inspect occupants 无 churn、无可见抖动）。
5. **UIA·通道失败**：端点不可达（或 ok:false）→ 入口不 blanking、按钮仍在可点、名无「NaN/undefined/( {n} )」字面量；引导 fetch 失败后仓保持未知→素签。
6. **grep·零钩子与边界**：badge 段代码无 `React.useState/useEffect/useCallback/useRef`（仓为普通对象）；`function Icon(props)` 函数体逐字未变；`renderActionBand` 及其调用处未变；`badgeLabel` 同时被 inject 注册与 republishSidebar 引用（2 命中）。
7. **cordis_inspect·重注册安全**：republishSidebar 触发后 `Slots.listSubTree('sidebar.panellist')` occupants 中 sec-cognition **仍唯一**、order=30、active 不变；用户钉住/取消固定态不受重注册影响（若已钉住）。
8. **UIA·读屏**：Icon 仍 aria-hidden（按钮内无额外文本节点）；按钮名含计数即 SR 可得计数（「(2)」朗读实证——NVDA/JAWS 任一；若「(2)」不被朗读→执行 §3.5.2 缓解（badgeSuffix 值改 ' · {n} 项待处理'）后复验）。
9. **grep·R428/L0 成果未动**：guide 区（renderToolGuide/TOOL_META/37 键）diff 为空；actionBand/allClear/bandPartial 键与 renderActionBand 逐字未变；ts/index.ts、mcp_server.py、locale/*.json 零改动。
10. **debts 缺席不造假**：当前端点（无 debts 段）下，n 恒等于 n_err＋pending.total（人工核对：构造 gate.n_err=1＋pending.total=2 → 徽标「(3)」，无第四项来源）；端点未来供 debts.overdue 后无需改码即纳入（actionSignals 已读 sections.debts——代码审阅确认）。

---

## 6. 边界与诚实声明

### 6.1 结构边界

- **不改侧栏结构**：只给入口 label 加文字后缀；按钮 DOM/Icon/钉住行为/宿主投影逻辑零改动——无 span 注入、无宿主 DOM 触碰。
- **不改面板体**：渲染体（header/heroLine/body/L0 带/磁贴/卡序/guide）零改动；唯一接触点＝load() 成功路径一行 `updateBadge(j);`（数据回调，论证见 §3.3.2 末）——若边界裁定连此行也不许，降级模式见同节（不推荐）。
- **不动 R428 成果**：guide 区分组改版、37 键、TOOL_META、SectionCard.guide prop 全部原样。
- **不动 R429 L0 动作带**：renderActionBand 与调用处原样；徽标为同式独立实现＋注释互引（§1.3 结论③）。
- **不动端点**：ts/index.ts/mcp_server.py 零改动——debts/tasks 仍未供数，口径经 actionSignals 预埋自动适配（供数即纳入，不造假）。

### 6.2 数据诚实

- 端点未供数的项（debts/tasks）不造假计数：overdue 恒 null→不计入和；任何一项不可读→该项不计（不假零）、known=false（内部位）。
- 通道失败不动仓（保留前值或未知）——不假绿、不假零、不造假。
- 侧栏 n 与面板 L0 带 n 同式同源——两数必须一致（验收 #2 核对）；不一致即缺陷。

### 6.3 有意偏离参考模式（存档）

- **拒绝 localStorage 持久化**（§2.2）：状态徽标≠未读计数器；陈旧数＝造假；每页加载重新引导取数，无历史残留。
- **拒绝轮询/定时器**（§3.4.5）：拉取模型如实呈现，新鲜度以「引导＋每次 load＋自然投影」为界。
- **拒绝脉冲动画**（§3.2.3）：常驻导航面克制优先。

### 6.4 协调注记（致 lead）

- **并行 L0**：本规格与 R429 L0 动作带共享口径但各自实现（边界所限）。L0 稳定后若其 owner 将派生抽出为共享 `actionSignals(sections)` helper，徽标段应切换为共用（删重复派生，注释互引改单源）——一行级改动，不迟。
- **HF 引用**：本轮不可达（超时 ×2），§2.2 按委派转述吸收并标注未验证；施工轮若需逐字引用请复取或换源。
- **UIA 未跑**：本轮为只读研究，未运行 UIA、未启动宿主、未改任何代码；侧栏「已固定/可取消固定」为上轮实证继承；宿主按钮 DOM 细节未实证（§1.5）——验收 #2/#7/#8 是施工轮的实证点，方案 B 激活判据亦系于此。
- **行号漂移**：本规格行号基于 revision `3482ac64…`（1432 行）；施工时以代码文本锚点为准（锚点全部给出原文）。

### 6.5 本轮研究动作清单（可复核）

读 client.js（1345→1432 行两版）、ts/index.ts L200-309、r428 两份规格全文；cordis_inspect 活体查 sidebar.panellist 槽位契约/occupants/ownerProps 与 Client Service/Event 目录；抓取 armory ux-principles（成功）与 HF commit（超时 ×2）；观察 DeepSeek Harness 桌面窗口 a11y 树（渲染层未展开）；探测 GUI HTTP 入口（401）。未写任何文件（本文档除外）、未改任何代码、未发任何输入到用户窗口。