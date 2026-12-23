# R429 面板信息架构规格 — L0 动作聚合带 ＋ L1 六组功能分组

- 状态：规格定稿（只读研究产出；本文档是本任务唯一允许写的文件）
- 适用对象：`dist/npm-plugin/software-engineering-cognition/client.js`（1345 行，纯 h() 渲染、零构建）
- 证据基线：client.js @ revision ccc8de99（下文行号均指此基线；实施后行号会平移，验收一律用 grep 模式而非行号）
- 纪律：不改端点（ts/index.ts、mcp_server.py）；不动 R428 成果（parseItem / MachineReceipt / dataPreview / 导览行 / renderToolGuide）；磁贴保留不动；零钩子纪律（R427 教训）。

---

## 0. 结论速览

1. 新增 **L0 动作聚合带**（actionBand）：渲染在磁贴区上方，回答用户打开面板的第一问「有什么需要我现在处理的」。有动作信号 → 「N 项待处理」＋可点击 chip（滚动定位到对应卡，复用现有 `focusCard`）；全清 → 正向反馈「一切正常 · 无待处理」；部分读数未知 → 如实显「暂无待处理 · 部分读数不可用」（不假绿）。
2. 新增 **L1 六组功能分组**：8 张平铺 SectionCard 按 R428 `TOOL_GROUPS` 词表（勿新造同义键）分为 方向→队列→健康→台账→实践→元 六组，组头用现有 `TOKEN.eyebrow` ＋ `guideGroup*` 键。
3. 新增 I18N 键 **3 个**（actionBand / allClear / bandPartial，zh/en 对称，§5 给死值）；新增 TOKEN 键 **5 个**（§3.4 / §4.3 给精确样式对象）。
4. 空组处理：**无渲染卡则整组隐藏**；有卡但端点未供数 → 组仍显示（卡内已有「端点暂未供数」态，隐藏组会让用户误以为功能不存在）。
5. 验收 14 条（§6）：grep 静态可验 7 条＋UIA 实点可验 7 条。

---

## 1. 现状审计摘要（client.js @ ccc8de99）

### 1.1 布局链（ready 相位）

```
header（L1228-1257：标题＋通道点＋root＋数据时间＋刷新）
heroLine（L1260）
body（L1279-1305）
 ├─ metricsRow：5 磁贴（L1134-1164：错误/警告/已豁免/待裁决/欠账逾期）
 ├─ nowRow：当下行（L1168-1184：主攻·主约束，brief 供给）
 └─ registry.map → 8 张 SectionCard 平铺（registry L1199-1208，渲染 L1283-1305）
    gate → debts → brief → pending → tasks → [criteria*] → [jr*] → [harvest*]
    （*＝optional：端点供数才出现，L1284）
guide 卡（L1262-1267，含 renderToolGuide 六组工具指南，L921-953）
```

### 1.2 数据推导（已就绪，本规格直接复用）

| 信号 | 推导点 | 语义 |
|------|--------|------|
| `gateReadable` / `gateDataRaw.n_err` | L1085-1088 | `typeof n_err === 'number'` 才可读，否则「未知」（不假绿） |
| `pendingCount` | L1090-1093 | `pending.total` → 回落 `pending[]` 长度 → 皆无则 null（不造假） |
| `debtsOverdue` | L1095-1098 | `debts.overdue`；**端点未供数时恒 null**（预埋位） |
| `briefData` | L1100-1102 | `{available, primary_bet, current_constraint, …}` |
| `tasksData` | L1104-1106 | 端点供数前缺席 |

### 1.3 既有可复用机制（零新造）

- `focusCard(key)`（L1120-1131）：展开对应卡＋`document.getElementById('sec-cog-card-' + key)`＋原生 `scrollIntoView({behavior:'smooth', block:'start'})`，DOM 缺席静默。**L0 带的 chip 点击直接复用此函数，不新写滚动实现。**
- `TOKEN.eyebrow`（L476-481）：R428 已为 guide 卡定的 eyebrow 节奏（10px/字距1.7/三级色），L1 组头原样复用。
- `TOOL_GROUPS`（L321-328）：六组词表（health/direction/queue/ledger/practice/meta）＋ `guideGroup*` I18N 键（zh L134-139 / en L279-284）——L1 组头复用，保证面板体与指南卡词表一致。
- R428 成果在位：`parseItem`（L634-672）、`dataPreview`（L964-983）、SectionCard `guide` prop（L1016-1018）、`renderToolGuide`（L921-953）——本规格一律不动。

### 1.4 缺口（本规格要补的）

1. **无动作结论层**：磁贴只回答「有多少」（指标），没有一处在 3 秒内回答「要不要 worry／去做什么」（动作）。用户打开面板的第一问无直接答案。
2. **卡无分组**：8 张卡平铺（仅 optional 缺席机制），无格式塔分组线索——Shneiderman 法则的「分组＋聚合」中间层缺失（overview 有磁贴、details 有下钻，中间断层）。
3. **全清无正反馈**：一切正常时只有中性数字磁贴，没有「一切正常也是信息」的正向确认（Nielsen 系统状态可见性）。

---

## 2. 世界知识映射表

| # | 原理 | 来源 | 现状缺口 | 设计落点 |
|---|------|------|----------|----------|
| 1 | Shneiderman 视觉信息检索法则（overview first, zoom and filter, then details-on-demand，1996） | <https://livebook.manning.com/learn/concepts/visual-information-seeking-mantra--pattern/everyday-data-visualization#1> | overview（磁贴）→ details（下钻）之间缺「分组＋聚合」中间层 | L1 六组＝zoom/filter 层；L0 带＝聚合后的行动化 overview |
| 2 | 3-30-300 法则（3 秒懂总览、30 秒懂结构、300 秒看细节） | <https://www.sqlbi.com/articles/introducing-the-3-30-300-rule-for-better-reports/#1> | 3 秒层无动作结论；30 秒层无结构（8 卡平铺） | L0 带 3 秒答「要处理什么」；L1 组 30 秒给结构；卡＋下钻＝300 秒细节层 |
| 3 | F 型扫描＋关键信息左上（用户不读仪表盘而是扫描） | <https://github.com/Mathews-Tom/armory/blob/main/skills/ux-expert/references/ux-principles.md> | 内容区顶部是数字磁贴而非行动结论；卡序＝注册序非注意力序 | L0 带置于内容区最上方（F 型左上第一落点）；L1 组序＝注意力优先级（§4.2） |
| 4 | 信息气味（information scent：数字预览＋标签匹配用户心智词汇） | <https://raw.githubusercontent.com/Mathews-Tom/armory/refs/heads/main/skills/ux-expert/references/ux-principles.md> | 磁贴只有数字无「要做什么」；卡标题无计数 | L0 带 chip＝「标签＋计数」（如「错误 2」）可直接点击；chip 标签复用 `metricErr`/`metricPending`/`metricDebts`（与磁贴、指南卡同一套用户心智词汇） |
| 5 | 格式塔分组（邻近/相似性） | —（通识） | 8 卡平铺无分组线索 | eyebrow 组头＋组内邻近（`groupBlock` gap 12 与面板外距一致）＋组间留白（eyebrow marginTop 10） |
| 6 | Nielsen「系统状态可见性」（全清时给正向反馈） | —（通识） | 全清态只有中性数字，无确认信息 | allClear 正向反馈（§3.3 状态②）；bandPartial 如实标注未知（fail-closed，与 L1084「不假绿」同源纪律） |

---

## 3. L0 动作聚合带（actionBand）

### 3.1 位置与形态

- **位置**：磁贴区（metricsRow）上方、ready 相位内容区第一元素（F 型扫描左上第一落点）。loading/error 相位不渲染（数据未就绪不造读数）。
- **形态**：一条容器带（TOKEN.actionBand），内含「标题句＋可点击 chip」或单行状态文案。

### 3.2 数据来源（端点真实字段；未供数不造假）

| 信号 | 来源 | 已知条件 | chip 目标卡 |
|------|------|----------|------------|
| 错误 | `gateDataRaw.n_err` | `gateReadable === true`（L1088） | `sec-cog-card-gate` |
| 待裁决 | `pendingCount`（total → pending[] 长度） | 非 null（L1090-1093） | `sec-cog-card-pending` |
| 逾期 | `debtsOverdue`（debts.overdue） | 非 null；**当前端点未供数 → 恒 null → chip 缺席，不显假 0** | `sec-cog-card-debts` |

n＝已知正信号之和（err＋pending＋overdue，仅计已知且 >0 的项）。

### 3.3 状态机（三态）

**① 动作态**（err>0 或 pending>0 或 overdue>0，任一已知信号为正）：
- 文案：`t.actionBand.replace('{n}', String(n))` → 「3 项待处理」（zh 死值 '{n} 项待处理'）。
- 随后渲染 chip（每项）：`t.metricErr + ' ' + n` 等——标签复用磁贴键（信息气味：用户心智词汇＋数字预览）。
- 每个 chip＝按钮（role='button'、tabIndex=0、aria-label、title、Enter/Space 键盘支持，与磁贴 L1146-1153 同契约）；点击/键盘 → `focusCard(target)`：展开对应卡＋原生 scrollIntoView 定位（复用 L1120-1131，零新实现）。

**② 全清态**（三信号**全部已知**且均为 0：`gateReadable && n_err===0 && pendingCount===0 && debtsOverdue===0`）：
- 单行正向反馈：`'✓ ' + t.allClear` → 「✓ 一切正常 · 无待处理」，成功色（TOKEN.actionClear）。
- **严格判定的理由**：debts 端点未供数时 overdue 未知，「一切正常」会是假绿——违背本面板自身纪律（L1084 注释、metricUnavailable 键）。因此当前端点形态下全清态自动落状态③；debts 端点供数后状态②自动点亮，**无需再改代码**。这是有意的 fail-closed，不是死代码。

**③ 部分未知态**（无正信号，但至少一个信号未知——当前端点下的「全零」即此态）：
- 单行：`t.bandPartial` → 「暂无待处理 · 部分读数不可用」，中性二级色（TOKEN.actionBandText）。如实标注未知，与磁贴「—」占位（L1156）同一纪律。

### 3.4 样式（TOKEN 新键，精确样式对象；全部复用现有 --dsw-alias-* 变量）

插入位置：TOKEN 对象内 `eyebrow` 块（L481）之后、`guideToolRow`（L482）之前。

```js
// R429 L0 动作聚合带（容器）：
actionBand: {
  padding: '10px 14px',
  borderRadius: 8,
  border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
  background: 'var(--dsw-alias-card-fill, transparent)',
  display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap',
},
// 动作态标题句／部分未知态文案：
actionBandText: {
  fontSize: 12.5, lineHeight: 1.6,
  color: 'var(--dsw-alias-label-secondary, inherit)',
},
// 动作态可点击段（chip 按钮；借 TOKEN.button 骨，圆角加大成胶囊）：
actionChip: {
  border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
  background: 'transparent',
  borderRadius: 10, padding: '2px 10px',
  fontSize: 12, whiteSpace: 'nowrap', cursor: 'pointer',
  color: 'var(--dsw-alias-label-secondary, inherit)',
},
// 全清态正向反馈（成功色，与 gateBadge 健康色同源 L1194）：
actionClear: {
  fontSize: 12.5, fontWeight: 600, lineHeight: 1.6,
  color: 'var(--dsw-alias-state-success-primary, #2da44e)',
},
// L1 组容器（组内卡纵向排布，间距与面板外距 gap 12 一致——格式塔邻近）：
groupBlock: { display: 'flex', flexDirection: 'column', gap: 12 },
```

### 3.5 实现契约（零钩子，R427 教训）

新普通函数（非组件、零钩子、零副作用），插入位置：`renderToolGuide` 结束（L953）之后。签名与逻辑（死码级）：

```js
// R429 L0 动作聚合带：普通函数、零钩子（R427 钩子顺序教训——见 MachineReceipt 注释 L823-828）。
// signals = { err, pending, overdue }——null＝端点未供数/不可读（不造假、不假零）。
// focusCard＝Panel 传入的现有回调（L1120-1131）；DOM 缺席时其内部静默。
function renderActionBand(t, signals, focusCard) {
  const chips = [];
  let n = 0;
  if (typeof signals.err === 'number' && signals.err > 0) { n += signals.err; chips.push({ label: t.metricErr, value: signals.err, target: 'gate' }); }
  if (typeof signals.pending === 'number' && signals.pending > 0) { n += signals.pending; chips.push({ label: t.metricPending, value: signals.pending, target: 'pending' }); }
  if (typeof signals.overdue === 'number' && signals.overdue > 0) { n += signals.overdue; chips.push({ label: t.metricDebts, value: signals.overdue, target: 'debts' }); }
  const allKnown = typeof signals.err === 'number' && typeof signals.pending === 'number' && typeof signals.overdue === 'number';
  if (n === 0 && allKnown) {
    return h('div', { style: TOKEN.actionBand },
      h('span', { style: TOKEN.actionClear }, '✓ ' + t.allClear));
  }
  if (n === 0) {
    return h('div', { style: TOKEN.actionBand },
      h('span', { style: TOKEN.actionBandText }, t.bandPartial));
  }
  return h('div', { style: TOKEN.actionBand },
    h('span', { style: TOKEN.actionBandText }, t.actionBand.replace('{n}', String(n))),
    chips.map(function (c, i) {
      return h('span', {
        key: i, style: TOKEN.actionChip,
        role: 'button', tabIndex: 0,
        'aria-label': c.label + ' ' + c.value, title: c.label + ' ' + c.value,
        onClick: function () { focusCard(c.target); },
        onKeyDown: function (e) {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); focusCard(c.target); }
        },
      }, c.label + ' ' + c.value);
    }));
}
```

Panel 调用点（ready 分支，`body = h(React.Fragment, null, …)` 内、metricsRow 之前）：

```js
const actionBand = renderActionBand(t, {
  err: gateReadable ? gateDataRaw.n_err : null,   // L1085-1088 既有推导
  pending: pendingCount,                           // L1090-1093 既有推导
  overdue: debtsOverdue,                           // L1095-1098 既有推导（未供数恒 null）
}, focusCard);
// body 变为：h(React.Fragment, null, actionBand, metricsRow, nowRow, <L1 组循环>)
```

### 3.6 与磁贴的分工论证（不得信息冗余）

- **磁贴＝指标层**：回答「有多少」——5 个固定指标的静态计数，含警告、已豁免两个**非动作**指标（警告是提醒、豁免是已处置，均不构成「现在要处理」）。
- **聚合带＝动作层**：回答「要不要 worry／去做什么」——只聚合三类**动作信号**（错误/待裁决/逾期），跨三个数据源汇成一句话＋可跳转 chip。
- **不冗余的边界**：带与磁贴数字同源（同一推导变量），但语义角色不同——磁贴是「点看分布」，带是「一句话结论＋直达」。警告/已豁免**永不进带**（非动作），避免与磁贴重复计数同一信息。带全清时磁贴仍在（指标层保留），两者互为「结论 vs 证据」。

---

## 4. L1 六组功能分组

### 4.1 映射（复用 R428 TOOL_GROUPS 词表，勿新造同义键）

| 组 key | 组头 I18N 键（已存在） | 纳入卡 |
|--------|------------------------|--------|
| direction | `guideGroupDirection`「方向」 | brief |
| queue | `guideGroupQueue`「队列」 | pending |
| health | `guideGroupHealth`「健康」 | gate |
| ledger | `guideGroupLedger`「台账」 | debts ＋ criteria（optional） |
| practice | `guideGroupPractice`「实践」 | tasks |
| meta | `guideGroupMeta`「元 · 机制自身」 | jr ＋ harvest（均 optional） |

词表真源＝`TOOL_GROUPS`（L321-328），与 guide 卡 `renderToolGuide` 共用——面板体与指南卡的组名恒一致，用户只需记一套词。

### 4.2 组顺序与论证

**采用：方向 → 队列 → 健康 → 台账 → 实践 → 元。**

理由（F 型左上＝最重要＝用户最先要看的「做什么」与「裁什么」）：
1. **方向（brief）第一**：用户打开面板的第二问（第一问由 L0 带答）是「我现在在做什么/主攻什么」——这是行动的锚点，brief 卡是当下行（nowRow）的同源详情。
2. **队列（pending）第二**：待裁决是**用户自己的动作义务**（只有用户能裁），行动属性强于任何查阅类内容。
3. **健康（gate）第三**：推翻原 registry 注释「A 健康（坏消息先见）」（L1197）的置顶理由——R429 后「坏消息先见」已由 L0 带动（err>0 时带在最上方、chip 直达 gate 卡），且错误/警告在磁贴＋gateBadge（L1186-1194）已有两处曝光；健康组再置顶＝同一信号三处重复，违背 §3.6 不冗余原则。gate 多为绿（正常态），绿卡不占注意力黄金位（VOI，与 L1198 optional 纪律同源）。
4. **台账（debts/criteria）、实践（tasks）、元（jr/harvest）靠后**：查阅/复盘类，低频、非当下动作。
5. 与指南卡组序（health 开头，=工具声明序）的差异是**有意的**：指南卡是工具目录（按 _tools() 声明序），面板体是注意力序——词表同、序不同，各自服务各自任务。

### 4.3 eyebrow 与组容器样式

- 组头：`h('div', { style: TOKEN.eyebrow }, t[g.labelKey] || gk)`——TOKEN.eyebrow（L476-481）原样复用，不覆盖、不新造样式；labelKey 取 `TOOL_GROUPS` 中同 key 项的 `labelKey`（已存在键，勿新造同义键）。
- 组容器：`TOKEN.groupBlock`（§3.4 第 5 键）——组内卡间距 12 与面板外距（L1311 `gap: 12`）一致（格式塔邻近：组内紧、组间松，eyebrow marginTop 10 提供组间留白）。
- 组 key 作为 React key 与（可选）锚点 id；本规格不加新 id 约定（卡级 domId 不变）。

### 4.4 空组处理（决定＋理由）

**决定：组内无任何「将渲染的卡」→ 整组隐藏（eyebrow 也不渲染）；有卡但端点未供数 → 组仍显示。**

理由：
- 隐藏条件＝optional 卡且 `sections[key] == null`（沿用 L1284 判定，只是上移进组过滤器）。此时组内零卡，渲染空 eyebrow＝给空气贴标签（VOI：不携带信息不占注意力）。
- 非 optional 卡（gate/debts/brief/pending/tasks）恒渲染——端点未供数时 SectionCard 已有 `missing` 态如实显「端点暂未供数」（L1023-1024）。**隐藏这种组会让用户以为该功能不存在**，与 missing 态的诚实纪律冲突；卡内已标注，组保留作为定位锚点。
- 推论（当前端点形态）：ledger 组恒显（debts 非 optional，即使未供数）；meta 组在 jr/harvest 双缺席时整组隐藏；六组 eyebrow 在 DOM 中实际出现数 ∈ [4, 6]（验收按「≤6 且顺序正确且无空组」判，见 A12/A13）。

### 4.5 registry 改动点（精确到基线行号区间）

1. **L1199-1208（registry 数组）**：重排＋每项加 `group` 字段。新数组（8 项，组归属见 §4.1）：

```js
// R429 L1：组序＝注意力优先级（§4.2 论证）；词表复用 TOOL_GROUPS（§4.1）。
const registry = [
  { key: 'brief', group: 'direction', title: t.brief, mono: false, guideKey: 'cardGuideBrief' },
  { key: 'pending', group: 'queue', title: t.pending, mono: true, guideKey: 'cardGuidePending' },
  { key: 'gate', group: 'health', title: t.gate, mono: true, guideKey: 'cardGuideGate' },
  { key: 'debts', group: 'ledger', title: t.debts, mono: false, guideKey: 'cardGuideDebts' },
  { key: 'criteria', group: 'ledger', title: t.criteria, mono: false, optional: true, guideKey: 'cardGuideCriteria' },
  { key: 'tasks', group: 'practice', title: t.tasks, mono: false, guideKey: 'cardGuideTasks' },
  { key: 'jr', group: 'meta', title: t.jr, mono: false, optional: true, guideKey: 'cardGuideJr' },
  { key: 'harvest', group: 'meta', title: t.harvest, mono: false, optional: true, guideKey: 'cardGuideHarvest' },
];
```

2. **L328 之后（TOOL_GROUPS 数组结束处）**：新增组序常量：

```js
// R429 L1：面板体组序（注意力序）——与 guide 卡（工具声明序）词表同、序不同（§4.2）。
const PANEL_GROUP_ORDER = ['direction', 'queue', 'health', 'ledger', 'practice', 'meta'];
```

3. **L1283-1305（ready 分支 registry.map 渲染块）**：替换为组循环（SectionCard 构造体 L1291-1304 原样搬入组内，仅外层包裹变化）：

```js
PANEL_GROUP_ORDER.map(function (gk) {
  const cards = registry.filter(function (c) {
    return c.group === gk && !(c.optional && sections[c.key] == null);
  });
  if (!cards.length) return null;                       // 空组隐藏（§4.4）
  const g = TOOL_GROUPS.filter(function (x) { return x.key === gk; })[0];
  const label = g ? (t[g.labelKey] || gk) : gk;          // eyebrow 复用既有键
  return h('div', { key: gk, style: TOKEN.groupBlock },
    h('div', { style: TOKEN.eyebrow }, label),
    cards.map(function (c) { /* …SectionCard 构造，同基线 L1291-1304… */ }));
});
```

4. **L1281（metricsRow 之前）**：插入 `actionBand`（§3.5 调用点）。
5. **不动**：openMap 初值（L1109-1111，`gate: true` 保留——gate 移至第三组位不改变默认展开语义，磁贴/带定位行为不变）；cardBodies（L1219-1226）；badge 逻辑（L1286-1290，随卡搬入组内原样保留）。

---

## 5. I18N 新键清单（zh/en 死值，对称；键序一致）

仅 3 键（L0 带）；L1 组头**零新键**（复用 guideGroup*，§4.1）。插入位置：zh 字典 `heroSub` 行（L109）之后、R428 A线注释（L110）之前；en 字典对应 `heroSub` 行（L256）之后——两字典同相对位置，保持键序对称。

```js
// zh（L109 后插入）：
        // —— R429 IA（L0 动作聚合带）：3 键（zh/en 对称，键序与 en 一致）
        actionBand: '{n} 项待处理',
        allClear: '一切正常 · 无待处理',
        bandPartial: '暂无待处理 · 部分读数不可用',

// en（L256 后插入）：
        // —— R429 IA (L0 action band): 3 keys, zh/en symmetric
        actionBand: '{n} to handle now',
        allClear: 'All clear · nothing needs you now',
        bandPartial: 'Nothing pending · some readings unavailable',
```

说明：`{n}` 由 `renderActionBand` 以 `.replace('{n}', String(n))` 注入（与 itemArrayN/itemObjectN 既有模式一致，L111-112）；chip 文案复用既有键 metricErr/metricPending/metricDebts（不新造）。

---

## 6. 验收标准（A1-A14）

### grep 静态可验

| # | 项 | 判据 |
|---|----|------|
| A1 | TOKEN 新键在位 | `actionBand`/`actionBandText`/`actionChip`/`actionClear`/`groupBlock` 各 ≥2 处（1 定义＋≥1 使用），且全部引用 `--dsw-alias-*` 变量或既有字面量回落 |
| A2 | 组序常量 | `PANEL_GROUP_ORDER` 定义存在，含且仅含 direction,queue,health,ledger,practice,meta 六键、序如 §4.2 |
| A3 | I18N 对称＋不造同义键 | `actionBand`/`allClear`/`bandPartial` 在 client.js 中各恰出现 2 次（zh＋en 各一）；`guideGroup` 总出现次数维持 12（6 键×2 字典）不变；zh/en 字典键集相等（可脚本 diff） |
| A4 | 零钩子纪律 | `renderActionBand` 函数体内无 `React.use`/`useState`/`useEffect`/`useRef`（R427 教训：普通函数路径禁 React.use） |
| A5 | registry 分组完整 | `group:` 字段出现 8 次；组归属与 §4.1 映射表逐项一致 |
| A6 | 定位机制复用不新造 | `sec-cog-card-` domId 构造（基线 L1298）与 `focusCard` 的 `scrollIntoView` 实现（L1120-1131）逐字未变；renderActionBand 内无自有滚动/DOM 查询代码 |
| A7 | R428 成果不动 | `parseItem`（L634-672）、`MachineReceipt`（L829-835）、`dataPreview`（L964-983）、`renderToolGuide`（L921-953）、SectionCard `guide` prop（L1016-1018）diff 为零 |

### UIA 实点可验

| # | 项 | 判据 |
|---|----|------|
| A8 | 带的位置与动作态文案 | 内容区第一元素为聚合带（位于磁贴上方）；有信号时文本含「N 项待处理」且 N＝已知正信号之和；chip 文本＝「错误 n」/「待裁决 n」/「欠账逾期 n」形态 |
| A9 | chip 实点滚动 | 点击「错误 n」chip → gate 卡 `aria-expanded` 变 true 且卡片顶进入视口（scrollIntoView block:start 生效）；键盘 Enter/Space 同效 |
| A10 | debts 未供数不造假 | 当前端点（sections.debts 缺席）下带内**无**「欠账逾期」chip、无假 0 数字；带文案不含逾期项 |
| A11 | 正反馈/未知态 | 当前端点全零时带显「暂无待处理 · 部分读数不可用」（bandPartial）；构造三信号全已知且全零（debts 供数）时显「✓ 一切正常 · 无待处理」且为成功色 |
| A12 | 六组 eyebrow | DOM 中出现组头 eyebrow，序＝方向→队列→健康→台账→实践→元（zh locale；en 为 Direction→…）；组头文本与指南卡同词 |
| A13 | 空组隐藏 | jr 与 harvest 双缺席时 DOM 中无「元 · 机制自身」eyebrow；debts 缺席但 ledger 组仍显（debts 卡 missing 态在位） |
| A14 | 既有形态不回归 | 5 磁贴仍在且可点击定位；nowRow、guide 卡在底部、卡导览行（guide prop）、收起态 dataPreview 摘要均如基线；磁贴文案/计数不变 |

---

## 7. 边界（不得越界）

1. **不改端点**：ts/index.ts、mcp_server.py、`/plugins/sec-cognition/status` 返回结构一律不动；debts/tasks 仍按「端点未供数」形态处理（缺席不造假）。
2. **不动 R428 成果**：parseItem、MachineReceipt、dataPreview、renderToolGuide、SectionCard 导览行（guide prop）零改动。
3. **磁贴保留不动**：5 磁贴（L1134-1164）、nowRow（L1168-1184）、header/heroLine/guide 卡（L1228-1267、L1314）均不改；L0 带只增不替。
4. **零钩子纪律**（R427 教训）：renderActionBand 为普通函数、零钩子、零副作用；钩子只存在于 Panel 组件既有位置；滚动一律复用 focusCard 的原生 `scrollIntoView`，不引入新 React API、不新写 DOM 查询。
5. **fail-closed 同源**：未知≠清零；allClear 严格判定（§3.3 状态②）；bandPartial 如实标注（状态③）；空组隐藏不等于藏卡（§4.4）。
6. **写权限**：本任务只写 `docs/design/r429-panel-ia-spec.md` 一个文件；实施（改 client.js）是后续独立任务。