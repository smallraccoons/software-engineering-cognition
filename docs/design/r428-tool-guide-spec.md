# R428 工具指南规格 — guide 区分组改版＋每卡导览行＋侧栏审计

- 状态：规格定稿（只读分析产出；本文档是唯一允许写的文件）
- 适用对象：`dist/npm-plugin/software-engineering-cognition/client.js`（999 行，React 经 h() 渲染，无构建步骤）
- 证据基线：`python/scripts/mcp_server.py`（工具注册真源）、`ts/index.ts`（三段式注册＋工作台端点）、`locale/*.json`（仅插件 meta）、灵枢 `@furongjun1999/dsh-memory/lib/client.js`（借骨参考）
- 纪律：本规格不触碰 ts/index.ts、mcp_server.py、locale/*.json；全部改动收敛在 client.js 呈现层。

---

## 0. 结论速览

1. 工具真源＝`mcp_server.py::_tools()`（L107-226），共 **11 个**（与 package.json「11 个对话工具」、DETAIL.md 一致）；`tools/list` 原样返回 `_tools()`（handle() L707-708）。
2. guide 区现状＝标题＋一段 guideSay＋工具名 chips（client.js L913-922）；改为 **6 组 eyebrow 小节＋每工具一行（名称徽章＋介绍＋示例说法）**，未知工具回落 chips。
3. 渲染契约＝**新普通函数 `renderToolGuide(t, toolNames)`，非组件、零钩子**（R427 钩子顺序教训，见 client.js L548-553 MachineReceipt 注释）；在 guide 卡构建处替换 L916-921 chips 块。
4. 每卡导览行＝SectionCard 新增可选 prop `guide`，渲染在卡头下、预览行/体之上，收起与展开态均可见。
5. 新增 I18N 键 **37 个**（zh/en 对称，§6 全量给死）；`locale/*.json` 只含插件 meta，UI 键全部走 client.js 内联字典＋locale 服务运行时注册，**无需改 locale 文件**。
6. 侧栏入口（Icon＋label thunk＋slots.inject）**健康，不改**；动态标签（显待裁决数）**不做**，理由见 §7。

---

## 1. 工具清单（11 个，代码实况）

注册链（三段式）：
- **段0·声明即契约**：`mcp_server.py::_tools()`（L107-226）唯一决定名字/描述/参数；`TOOLS` 字典（L653-657）同名映射执行函数；`handle()` 的 `tools/list` 直接返回 `_tools()`（L707-708）。
- **段1·宿主注册**：`ts/index.ts::boot()`（L355-458）`bridge.listTools()` → 逐工具 `defineTool` 三段尝试（rc.7 options 形 L406-419 → 旧两参形 L420-427 → 空参降级 L428-439）→ `ctx.tools.register(def)`（L445）。逐工具隔离，单个失败不连坐。`config.tools` 白名单可筛（L376-378）。
- **段2·工作台端点**：`registerWorkbenchEndpoint`（L217-299）注册 `/plugins/sec-cognition/status`（exact），返回 `{ok, at, bridgeReady, root, tools: tools.map(name), sections:{gate, brief, pending}}`（L274-281）。**注意：端点 `tools` 数组＝bridge 全量名单（未经 config.tools 过滤），与实际注册集可能不一致——客户端必须对未知名字回落（§4.3）。**

| # | 名称 | 现有描述原文（mcp_server.py `_tools()`） | 关键参数 | 用途归类 |
|---|------|------------------------------------------|----------|----------|
| 1 | `gate` | 跑认知插件门禁（cognition_gate），这是唯一的总体裁定入口。默认返回计数+前 N 条告警（可用 match 子串过滤），不倾倒全矩阵；json=true 才返回完整矩阵。 | root, json, match, limit, refresh | 健康 |
| 2 | `executive_brief` | R373 P5 一屏总情简报（只读）：当前主攻/结果/主约束、在押判断与待校准预测、计划vs实际注意力/WIP、维护读数。先读它再决定当下该守/断/探/用/炼；fresh无方向时返回available=false而非崩溃。 | root, full | 方向 |
| 3 | `route_task` | 判域建议模板v1（R379正名；显式信号驱动的可解释规则查表，不自动抽取信号/不是黑箱终裁）：调用者须给出处境signals，返回守/用/断/探/炼、注意力桶、理由与下一步；缺信号默认审慎断。高风险/价值取舍由有权者裁定。 | root, signals | 方向 |
| 4 | `harvest_status` | 认知队列现状：总条目、未落位、可定域/不可判、外源待裁定。 | root | 队列 |
| 5 | `harvest_promote` | 把外源暂存并入主队列。默认 dry-run；apply=true 才落盘，且并入前逐条校验证据可解析。 | root, apply, only | 队列 |
| 6 | `criteria_list` | 列出已登记判据（名、格位、射程依据、作用域）。默认只回前 40 条+total，可按 query/cell 过滤；需要全量时显式传 limit。 | root, query, cell, mech_role, limit, offset | 台账 |
| 7 | `disposition_list` | 欠账处置册现状：按 obs/waived/debt/closed 分档统计，可按 class 过滤列明细（含 owner/due/evidence）。只读；默认只回前 30 条+总数，全量显式传 limit。 | class, overdue_only, limit, offset（**无 root 参数**——端点 takesRoot 会跳过它，L230-236） | 台账 |
| 8 | `rulings_pending` | 显式未决裁定清单（不再用问句把活推回去）：id/对象/理由/裁定期限/默认动作。只读，不代裁。 | （无参数，properties 空） | 队列 |
| 9 | `jr_latest` | 最近一条联合审查（JR）的螺旋三问与螺旋/收敛判定原文。认知轨迹的正确载体——决策差异，不是思维流水。只读。 | n, root | 元 |
| 10 | `practice` | R386 真实实践入口与验收闭环（写入口）：action=intake登记真实任务+可验收标准；deliver提交可核证据；decide验收并强制认知回流（cognition_ref 或 no_new_cognition_reason）；list只读。只用于真实用户/外部任务，禁止自测样例入真实台账。 | action(必选 enum intake/deliver/decide/list), id, title, context, acceptance, source, project, requester, owner, due, evidence, summary, decision, outcome, observer, cognition_ref, no_new_cognition_reason, reuse_refs, lesson, round, root | 实践 |
| 11 | `selftest` | 跑判据自身的反向自证（SC 5 项），返回是否仍抓得住缺陷。 | root | 元 |

语义佐证（执行层，防编造）：t_gate 跑 `cognition_gate.py --state root --json`＋收据缓存（L377-407）；t_executive_brief 复用 `direction_contract.load`＋`executive_brief.derive`（L572-593）；t_route_task 复用 `mode_router.route`（L596-602）；t_harvest_* 跑 `harvest.py --project/--promote`（L410-430）；t_criteria_list 读 `archive/.criteria-index.json`（L433-481）；t_disposition_list 读 `archive/.warn-disposition.json`，逾期口径 due<today（L484-526）；t_rulings_pending 复用 `rulings.pending()`（L529-535）；t_jr_latest 读状态根 `joint-reviews.md`，unavailable 是合法环境态（L550-569）；t_practice 走 `practice_loop` 四动作（L605-643）；t_selftest 跑 `scope_check.py --selftest`（L646-650）。

---

## 2. 现状审计

### 2.1 guide 段（client.js L913-922）

```
guide 卡（TOKEN.card）
 ├─ label：t.guideTitle「怎么用」（L914）
 ├─ pre 段：t.guideSay 一句话示例（L915）
 └─ 若 Array.isArray(d.tools) && d.tools.length（L916）
     ├─ label：t.guideTools「工具面：」（L918）
     └─ d.tools.map → span.chip × N，仅名字、无介绍、无分组（L919-921）
```

- guide 卡在面板最末（L968：`header, heroLine, body, guide`），**所有相位都渲染**；loading/error 相 d.tools 缺席 → 只剩标题＋guideSay（此行为保留）。
- 问题：11 个工具名平铺 chips，无分组、无介绍、无「说什么能触发」——用户要求「工具要分组、要有介绍、要可扫读」正对此处。

### 2.2 SectionCard / registry 段（client.js L643-687、L850-859、L938-959）

- `SectionCard(props)`：props＝`{t, section, open, onToggle, title, badge, mono, domId, missing, body}`。结构＝外层 div（TOKEN.card，id=domId）→ 卡头（chevron＋标题 label 样式＋badge，role=button/Enter/Space 可展开，L653-669）→ 展开体（body 优先，否则 renderData(section.data)/pre/empty，L670-685）或收起预览行（首行截断 88，L686）。
- `registry`（L850-859）：8 卡数组驱动——gate/debts/brief/pending/tasks 常驻，criteria/jr/harvest `optional:true`（端点供数才出现，L939）。序＝注意力优先级（L848 注释：A 健康→B 方向→C 队列→D 台账）。
- 端点当前只供 `sections:{gate, brief, pending}`（ts/index.ts L280）——debts/tasks 恒显「端点暂未供数」（noSection），criteria/jr/harvest 恒缺席。**改版不改变此供数格局**；每卡导览行恰好补上「这张卡本来是什么」的说明。
- 卡头只有标题＋badge，没有「这张卡告诉你什么」的一行——导览行插此处（§5）。

### 2.3 侧栏入口（client.js L361-382、L987-995）

- `Icon(props)`（L361-382）：闭环箭头＋勾 SVG，viewBox 36×36；**消费 `props.size`**（侧栏方形边长，缺省 20），`active` 不用（宿主自绘选中底）；`aria-hidden`、`pointerEvents:'none'`、扁平品牌蓝 #247bbf、无背景片。槽位契约（ownerProps={size, active}）已对齐——注释自述为 cordis_inspect 实证。
- 注入（L987-992）：`ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({name:'sidebar.panellist', id:'sec-cognition', order:30, label: () => makeT().label}, Icon))`。label 为 thunk（槽位契约 string | (() => string)），宿主每次投影重读 → locale 切换自动刷新，无需重注册。
- main 槽（L993-995）：`{name:'main', key:'sec-cognition'}` + Panel。
- 上轮 UIA 实证（继承证据，本轮未复跑）：入口已固定、可取消固定，行为正常。

**审计结论：健康，不改。** 理由：① Icon 消费 size 契约正确、无背景片符合 Plugin Manager 自绘底的约定；② label thunk 是官方语义且 fail-safe（makeT 回落内联字典，绝不 blanking 槽位）；③ order=30 与既有插件序兼容；④ 无全局副作用（工厂无副作用纪律，L6）。

---

## 3. 功能分组定义（6 组）

分组原则：按「用户什么时候会想起它」聚类，并与面板注意力序（registry L848 注释：健康→方向→队列→台账）同构延伸。

| 组 key | eyebrow（zh） | eyebrow（en） | 成员 | 划定理由 |
|--------|---------------|---------------|------|----------|
| health | 健康 | Health | gate | 总体裁定入口——「身体好不好」先看它。 |
| direction | 方向 | Direction | executive_brief, route_task | 行动前读数：brief 给当下主攻/约束，route_task 给守/断/探/用/炼判域建议——都是「做决定前看一眼」。 |
| queue | 队列 | Queue | harvest_status, harvest_promote, rulings_pending | 待处理的条目流：认知收获待落位/待晋升、裁定待决——有「流」的性质。 |
| ledger | 台账 | Ledger | criteria_list, disposition_list | 备查登记册：判据清单、欠账处置册——查账性质，不驱动即时行动。 |
| practice | 实践 | Practice | practice | 真实任务 intake→deliver→decide 闭环，唯一的「写入口」单独成组。 |
| meta | 元 · 机制自身 | Meta · the machinery itself | jr_latest, selftest | 看机制自己：联审轨迹（决策差异）＋判据自证——对象是认知体系本身。 |

组间显示顺序＝上表行序（与面板卡序同构：健康→方向→队列→台账→实践→元）。
组内显示顺序＝`_tools()` 声明序（L109-226 的数组顺序）：队列组内为 harvest_status→harvest_promote→rulings_pending（声明序 4/5/8），台账组内为 criteria_list→disposition_list（声明序 6/7）。
全局显示顺序（1-11）：gate(1) → executive_brief(2) → route_task(3) → harvest_status(4) → harvest_promote(5) → criteria_list(6) → disposition_list(7) → rulings_pending(8) → jr_latest(9) → practice(10) → selftest(11)。

---

## 4. guide 区改版布局规格

### 4.1 目标布局

```
guide 卡（TOKEN.card，位置不变：面板最末）
 ├─ label：t.guideTitle「怎么用」（不变）
 ├─ pre 段：t.guideSay（不变——一句总览仍成立，且新行结构已覆盖其内容）
 └─ renderToolGuide(t, d.tools)（替换原 chips 块 L916-921）
     ├─ 组小节 ×6（仅渲染 d.tools 中实际存在的组；组空则整节跳过）
     │   ├─ eyebrow：组名（10px/字距1.7/三级色——灵枢 .eyebrow 骨）
     │   └─ 工具行 ×N：[名称 chip 徽章] [介绍 flex:1] [示例说法 三级色 nowrap]
     │       行间发丝分隔线（末行无线）——灵枢 .row-item/.quick-action 骨
     └─ 未知工具回落：eyebrow「其他（未分组）」＋既有 span.chip 行（仅当存在未知名）
```

d.tools 缺席/非数组/空 → renderToolGuide 返回 null，guide 卡只剩标题＋guideSay（＝现行为，error/loading 相不受影响）。

### 4.2 渲染契约（给死）

- **新普通函数 `renderToolGuide(t, toolNames)`，不是 React 组件、零钩子**，返回 vnode 或 null。
  理由（定死）：client.js 已有 R427 教训——「被当普通函数调用的组件用 useState → 钩子顺序违规 → 槽位 blanking」（L548-553 MachineReceipt 注释）。零钩子纯函数对调用形态免疫，且与既有 renderData/renderGateBody/renderBriefBody 的 helper 风格一致。
- 调用点唯一：guide 卡构建处（L913-922），替换 L916-921 的 `Array.isArray(d.tools)…chips` 块为 `renderToolGuide(t, d.tools)`。h() 子节点允许 null，无需条件包裹。
- `t.guideTools` 键**保留注册、停止渲染**（避免 locale 字典键 churn；下个发布周期再清理）。
- 数据源唯一：`d.tools`（端点名单）；介绍/示例文案是 client.js 呈现层知识（§6 键），**不是工具语义第二真相源**——语义真源仍是 `_tools()` 描述，本规格 §1 已逐字对齐。

### 4.3 未知工具回落（给死）

- `toolNames` 中不在 `TOOL_META` 的名字 → 归入「其他（未分组）」eyebrow 下，按原样渲染既有 `span.chip`（名字即全部内容，不编造介绍）。
- 已知但本次 d.tools 缺席的工具**不渲染**（从 d.tools 出发过滤，不反向遍历 TOOL_META）——端点经 config.tools 过滤或工具注册失败时不显示幽灵行。
- 触发场景真实存在：端点 `tools` 是 bridge 全量名单（ts/index.ts L279，未经 config.tools 过滤），与注册集可能不一致；未来 `_tools()` 增删工具时旧客户端也不会崩——未知名走 chips。

### 4.4 新增 TOKEN（插入位置：TOKEN.chip 块之后，L330 后）

```js
// R428 灵枢骨骼：eyebrow 节奏（借 .eyebrow：10px/字距1.7/三级色；无 textTransform——CJK 无大写且 en 保持原样）。
eyebrow: {
  fontSize: 10, fontWeight: 600, letterSpacing: 1.7,
  marginTop: 10, marginBottom: 4,
  color: 'var(--dsw-alias-label-tertiary, gray)',
},
// guide 卡工具行：借 .row-item/.quick-action 骨（发丝分隔＋基线对齐）。
guideToolRow: {
  display: 'flex', alignItems: 'baseline', gap: 8,
  padding: '6px 0',
  borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))',
},
guideIntro: {
  flex: 1, fontSize: 12, lineHeight: 1.6,
  color: 'var(--dsw-alias-label-secondary, inherit)',
},
guideUse: {
  flexShrink: 0, fontSize: 11.5, whiteSpace: 'nowrap',
  color: 'var(--dsw-alias-label-tertiary, gray)',
},
```

### 4.5 新增常量 TOOL_GROUPS / TOOL_META（插入位置：I18N 字典之后、`const lang` 之前，L197/L198 之间）

```js
// —— R428 工具显示元数据：name 与 mcp_server.py _tools() 注册名逐字一致（唯一真相源）；
// introKey/useKey 只是呈现层文案的 I18N 键（§6），不承载工具语义。
const TOOL_GROUPS = [
  { key: 'health', labelKey: 'guideGroupHealth' },
  { key: 'direction', labelKey: 'guideGroupDirection' },
  { key: 'queue', labelKey: 'guideGroupQueue' },
  { key: 'ledger', labelKey: 'guideGroupLedger' },
  { key: 'practice', labelKey: 'guideGroupPractice' },
  { key: 'meta', labelKey: 'guideGroupMeta' },
];
const TOOL_META = [
  { name: 'gate', group: 'health', introKey: 'guideIntroGate', useKey: 'guideUseGate' },
  { name: 'executive_brief', group: 'direction', introKey: 'guideIntroBrief', useKey: 'guideUseBrief' },
  { name: 'route_task', group: 'direction', introKey: 'guideIntroRoute', useKey: 'guideUseRoute' },
  { name: 'harvest_status', group: 'queue', introKey: 'guideIntroHarvestStatus', useKey: 'guideUseHarvestStatus' },
  { name: 'harvest_promote', group: 'queue', introKey: 'guideIntroHarvestPromote', useKey: 'guideUseHarvestPromote' },
  { name: 'criteria_list', group: 'ledger', introKey: 'guideIntroCriteria', useKey: 'guideUseCriteria' },
  { name: 'disposition_list', group: 'ledger', introKey: 'guideIntroDisposition', useKey: 'guideUseDisposition' },
  { name: 'rulings_pending', group: 'queue', introKey: 'guideIntroRulings', useKey: 'guideUseRulings' },
  { name: 'jr_latest', group: 'meta', introKey: 'guideIntroJr', useKey: 'guideUseJr' },
  { name: 'practice', group: 'practice', introKey: 'guideIntroPractice', useKey: 'guideUsePractice' },
  { name: 'selftest', group: 'meta', introKey: 'guideIntroSelftest', useKey: 'guideUseSelftest' },
];
```

（TOOL_META 数组序＝`_tools()` 声明序；组内渲染按组过滤后保持数组序。）

### 4.6 renderToolGuide 全量代码（插入位置：renderBriefBody 之后、SectionCard 注释之前，L637/L639 之间）

```js
// —— R428 guide 卡工具面：分组 eyebrow＋每工具一行（名称徽章＋介绍＋示例说法）。
// 契约：普通函数、零钩子（R427 钩子顺序教训——见 MachineReceipt 注释），返回 vnode 或 null。
// toolNames＝端点 d.tools（string[]）；非非空数组 → null（卡回落标题＋guideSay）。
// 已知工具按 TOOL_GROUPS 序渲染（组内保持 TOOL_META 序）；未知名回落「其他」eyebrow 下的 chips。
function renderToolGuide(t, toolNames) {
  if (!Array.isArray(toolNames) || !toolNames.length) return null;
  const metaOf = {};
  for (const m of TOOL_META) metaOf[m.name] = m;
  const known = toolNames.filter(function (n) { return !!metaOf[n]; });
  const unknown = toolNames.filter(function (n) { return !metaOf[n]; });
  const parts = [];
  for (const g of TOOL_GROUPS) {
    const inGroup = known.filter(function (n) { return metaOf[n].group === g.key; });
    if (!inGroup.length) continue;
    parts.push(h('div', { key: g.key },
      h('div', { style: TOKEN.eyebrow }, t[g.labelKey] || g.key),
      inGroup.map(function (n, i) {
        const m = metaOf[n];
        const last = (i === inGroup.length - 1);
        return h('div', {
          key: n,
          style: Object.assign({}, TOKEN.guideToolRow, last ? { borderBottom: 'none' } : {}),
        },
          h('span', { style: TOKEN.chip }, n),
          h('span', { style: TOKEN.guideIntro }, t[m.introKey] || ''),
          h('span', { style: TOKEN.guideUse }, t[m.useKey] || ''));
      })));
  }
  if (unknown.length) {
    parts.push(h('div', { key: '__other' },
      h('div', { style: TOKEN.eyebrow }, t.guideOtherEyebrow),
      h('div', null, unknown.map(function (n, i) {
        return h('span', { key: i, style: TOKEN.chip }, n);
      }))));
  }
  return h('div', { style: { marginTop: 8 } }, parts);
}
```

### 4.7 guide 卡构建处替换（L913-922 → 如下）

```js
const guide = h('div', { style: TOKEN.card },
  h('div', { style: TOKEN.label }, t.guideTitle),
  h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6 }) }, t.guideSay),
  renderToolGuide(t, d.tools));
```

---

## 5. 每卡功能导览行规格

### 5.1 导览行文案（8 卡 × zh/en，给死）

口径：「这张卡告诉你什么＋什么时候看它」。zh ≤30 字；en 按工具表同惯例 ≤60 字符（en 30 字符无法承载双语义，取 60 为界并在此声明）。

| 卡（registry key） | zh（≤30 字） | 字数 | en（≤60 字符） |
|--------------------|--------------|------|----------------|
| gate | 门禁体检结果：错误、警告与豁免；交付或收口前先看 | 24 | Gate verdict: errors and warnings; read before delivery. |
| debts | 欠账处置册：谁欠、到期没有；定期清账时看 | 21 | Debt ledger: who owes and when; review periodically. |
| brief | 当下主攻与主约束；开工或换向前先看 | 17 | Current focus and constraint; read before starting. |
| pending | 待你裁决的事项与期限；被打断或收口时看 | 19 | Rulings awaiting you; check when pausing or wrapping. |
| tasks | 实践任务的闭环进度；验收或复盘时看 | 17 | Practice task loop progress; check at acceptance. |
| criteria | 已登记判据清单；定规则、查射程时看 | 17 | Registered criteria; check when setting rules. |
| jr | 最近联审的决策差异与收敛；复盘时看 | 17 | Latest JR decision deltas; read during retrospection. |
| harvest | 认知队列待落位情况；收获之后看 | 15 | Harvest queue status; check after harvesting. |

### 5.2 插入位置契约（给死）

- **SectionCard 新增可选 prop `guide`（string）**；渲染位置＝卡头 div 之后、展开体/预览行之上——即外层 div 的第二个子节点。收起态与展开态**均可见**（导览行讲「卡是什么」，与数据无关，收起时更需）。
- 实现（L669 卡头 `)` 之后、L670 `open ?` 之前插入）：

```js
props.guide
  ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, props.guide)
  : null,
```

- `guide` 缺席（旧调用形态）→ null，行为与现版完全一致（后向兼容）。
- registry（L850-859）每卡加 `guideKey`：

```js
const registry = [
  { key: 'gate', title: t.gate, mono: true, guideKey: 'cardGuideGate' },
  { key: 'debts', title: t.debts, mono: false, guideKey: 'cardGuideDebts' },
  { key: 'brief', title: t.brief, mono: false, guideKey: 'cardGuideBrief' },
  { key: 'pending', title: t.pending, mono: true, guideKey: 'cardGuidePending' },
  { key: 'tasks', title: t.tasks, mono: false, guideKey: 'cardGuideTasks' },
  { key: 'criteria', title: t.criteria, mono: false, optional: true, guideKey: 'cardGuideCriteria' },
  { key: 'jr', title: t.jr, mono: false, optional: true, guideKey: 'cardGuideJr' },
  { key: 'harvest', title: t.harvest, mono: false, optional: true, guideKey: 'cardGuideHarvest' },
];
```

- SectionCard 调用处（L946-958）props 追加一行：`guide: c.guideKey ? (t[c.guideKey] || null) : null,`。
- makeT() 无需改动：它遍历 `Object.keys(I18N[lang])` 生成键访问对象（L220-224），新键自动纳入；locale 服务解析失败逐键回落内联值（L223）。
- error/missing 卡的导览行照显（导览行是卡的元信息，不依赖供数）。

---

## 6. 新增 I18N 键清单（37 键，zh/en 对称，全量给死）

插入位置：`I18N.zh` 与 `I18N.en` 各自字典末尾（`heroSub` 之后，L109/L195 后），**两语键序保持一致**。locale/*.json 不改（仅插件 meta）；运行时经 `svc.registerAll({secCognition:{zh,en}})`（L979）自动注册新键。

### 6.1 组 eyebrow（6 键）

| 键 | zh | en |
|----|----|----|
| guideGroupHealth | 健康 | Health |
| guideGroupDirection | 方向 | Direction |
| guideGroupQueue | 队列 | Queue |
| guideGroupLedger | 台账 | Ledger |
| guideGroupPractice | 实践 | Practice |
| guideGroupMeta | 元 · 机制自身 | Meta · the machinery itself |

### 6.2 工具介绍（11 键；zh ≤24 字，普通用户视角；en ≤60 字符）

| 键 | zh | en |
|----|----|----|
| guideIntroGate | 一键体检：错误、警告一目了然 | One-shot health check: errors and warnings at a glance. |
| guideIntroBrief | 一屏看清当下主攻与主要约束 | One-screen view of the current focus and main constraint. |
| guideIntroRoute | 给处境打信号，得守断探用炼建议 | Feed signals, get a守/断/探/用/炼 routing suggestion. |
| guideIntroHarvestStatus | 看认知队列：多少待落位、待裁定 | Cognition queue status: unplaced and awaiting items. |
| guideIntroHarvestPromote | 把外源收获并入主队列，先演后并 | Merge harvested items into the main queue; dry-run first. |
| guideIntroCriteria | 查判据清单：名字、格位、作用域 | List registered criteria: name, cell, scope. |
| guideIntroDisposition | 查欠账处置册：谁欠、何时到期 | Debt disposition ledger: who owes, by when. |
| guideIntroRulings | 列待你裁决的事：理由与期限 | List rulings awaiting your decision, with reasons. |
| guideIntroJr | 读最近联审：决策差异与收敛判定 | Latest joint review: decision deltas and convergence. |
| guideIntroPractice | 登记真实任务，交付、验收、回流 | Real-task loop: intake, deliver, accept, learn. |
| guideIntroSelftest | 自检判据本身还抓不抓得住缺陷 | Self-check: do the criteria still catch defects? |

### 6.3 示例说法（11 键；用户在对话里说什么能触发——以真实工具语义为准；zh 值自带「」，渲染不再加引号）

| 键 | zh | en |
|----|----|----|
| guideUseGate | 「体检」「跑门禁」 | "health check" / "run the gate" |
| guideUseBrief | 「总情」「简报」「现在主攻什么」 | "brief" / "what's the focus now" |
| guideUseRoute | 「这任务该守还是该断」「帮我判个域」 | "route this task" / "hold or cut?" |
| guideUseHarvestStatus | 「队列现状」「认知队列」 | "queue status" |
| guideUseHarvestPromote | 「收获晋升」「把外源认知并进来」 | "promote the harvest" |
| guideUseCriteria | 「判据清单」「有哪些判据」 | "criteria list" |
| guideUseDisposition | 「欠账」「处置册」「逾期的欠账」 | "debts" / "overdue ledger" |
| guideUseRulings | 「待裁决」「有什么要我定」 | "pending rulings" |
| guideUseJr | 「复盘」「最近联审」 | "retrospect" / "latest JR" |
| guideUsePractice | 「登记任务」「做完验收」 | "log a task" / "accept it" |
| guideUseSelftest | 「自检」「判据还灵不灵」 | "selftest" / "do criteria still work" |

（说法依据：guideSay 既有口径「体检/总情/复盘/判据清单/待裁决」＋各工具描述语义——practice 的 intake/decide、jr_latest 的复盘轨迹、route_task 的守断探用炼、selftest 的反向自证。）

### 6.4 每卡导览行（8 键）

| 键 | zh | en |
|----|----|----|
| cardGuideGate | 门禁体检结果：错误、警告与豁免；交付或收口前先看 | Gate verdict: errors and warnings; read before delivery. |
| cardGuideDebts | 欠账处置册：谁欠、到期没有；定期清账时看 | Debt ledger: who owes and when; review periodically. |
| cardGuideBrief | 当下主攻与主约束；开工或换向前先看 | Current focus and constraint; read before starting. |
| cardGuidePending | 待你裁决的事项与期限；被打断或收口时看 | Rulings awaiting you; check when pausing or wrapping. |
| cardGuideTasks | 实践任务的闭环进度；验收或复盘时看 | Practice task loop progress; check at acceptance. |
| cardGuideCriteria | 已登记判据清单；定规则、查射程时看 | Registered criteria; check when setting rules. |
| cardGuideJr | 最近联审的决策差异与收敛；复盘时看 | Latest JR decision deltas; read during retrospection. |
| cardGuideHarvest | 认知队列待落位情况；收获之后看 | Harvest queue status; check after harvesting. |

### 6.5 回落 eyebrow（1 键）

| 键 | zh | en |
|----|----|----|
| guideOtherEyebrow | 其他（未分组） | Other (ungrouped) |

### 6.6 既有键处置

- `guideSay`：不改（一句总览仍成立）。
- `guideTools`：保留注册、停止渲染（§4.2）。
- 其余全部既有键：不动。

---

## 7. 侧栏入口审计结论

**结论：健康，不改。**

- Icon：消费 size 契约正确（缺省 20）、aria-hidden、无背景片（宿主自绘选中底）、闭环几何与插件命题一致——无改动理由。
- label thunk `() => makeT().label`：官方槽位语义（宿主投影时重读），locale 切换自动生效；makeT fail-safe（服务缺失/异常回落内联字典），不会 blanking 槽位。
- `slots.inject('sidebar.panellist', order 30)`：标准注入，与 main 槽注册并列，无全局副作用。
- 上轮 UIA 实证（继承）：入口已固定、可取消固定——宿主 panellist 行为正常，插件侧无对抗代码。

**动态标签（如显待裁决数）可行性——一句话：不做。** 理由：label thunk 是被动拉取（宿主仅在投影时机重读，客户端无主动刷新信号），且唯一数据源在 Panel 内（面板未打开时不挂载，侧栏入口闭着时没有数）；为侧栏加常驻 fetch 既违背本面板「只读呈现、不假绿」纪律，又会引入陈旧计数风险——保持静态标签。

---

## 8. 施工清单（改动全部在 client.js）

| # | 位置（现行号） | 动作 |
|---|----------------|------|
| 1 | L197/L198 之间 | 插入 TOOL_GROUPS / TOOL_META（§4.5 全量代码） |
| 2 | L109 后（zh 字典）、L195 后（en 字典） | 各插入 37 个新键（§6，两语键序一致） |
| 3 | L330 后（TOKEN.chip 之后） | 插入 4 个新 TOKEN（§4.4 全量代码） |
| 4 | L637/L639 之间 | 插入 renderToolGuide（§4.6 全量代码） |
| 5 | L669 后（SectionCard 卡头之后） | 插入 guide 行渲染（§5.2 代码） |
| 6 | L850-859 | registry 各项加 guideKey（§5.2 全量代码） |
| 7 | L913-922 | guide 卡构建替换 chips 块（§4.7 全量代码） |
| 8 | L946-958 | SectionCard props 追加 `guide: c.guideKey ? (t[c.guideKey] || null) : null,` |

**不改**：ts/index.ts、mcp_server.py、locale/*.json、package.json、SKILL.md、docs/DETAIL.md；Panel 的 fetch/相位/磁贴/registry 卡序；Icon 与侧栏注入。

## 9. 验收判据

1. d.tools 为 11 工具名单时：guide 卡出现 6 个组 eyebrow（健康/方向/队列/台账/实践/元），11 工具各一行＝名称 chip＋zh/en 介绍＋示例说法；组内序＝§3 声明序；行末无多余分隔线。
2. d.tools 含 TOOL_META 之外的名字 → 该行落入「其他（未分组）」eyebrow 下 chips，不编造介绍。
3. loading/error 相（d.tools 缺席）→ guide 卡仅标题＋guideSay，与现行为一致；无 undefined、无 blanking。
4. 8 张卡（含 optional 卡供数时）卡头下均显导览行，收起态亦可见；guide 缺席的旧形态不报错。
5. 浏览器 zh/en 切换（或 locale 服务切换）→ 37 个新键全部随语言；makeT 路径无 undefined。
6. 无新增钩子进入普通函数调用路径；槽位不 blanking；侧栏入口与改版前逐像素一致（Icon/label 未动）。
7. 文案核对：介绍与 §1 描述原文语义一致（无超卖，如 harvest_promote 必含「先演后并/dry-run」语义、route_task 必含「建议非终裁」语义）。

## 10. 边界与诚实声明

- 工具介绍是呈现层手写文案，与 `_tools()` 描述存在漂移可能；缓解＝本规格 §1 逐字对齐＋验收判据 7。未来若需零漂移，可由端点供 meta（超出 R428 范围，不在本规格内）。
- 端点 `tools` 未经 config.tools 过滤（ts/index.ts L279）——guide 展示的是「工具面全量」，与「实际注册集」可能不同；这是既有行为，本规格沿用并以后回落兜底。
- 本轮为只读分析：未运行 UIA、未启动宿主、未改任何代码；侧栏「已固定/可取消固定」为上轮实证继承。
