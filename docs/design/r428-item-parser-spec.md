# R428 · 工程认知工作台「JSON→人读条目」改造实现规格

- 状态：规格（可直接施工）；作者：spec-parser（只读分析）；日期：2026-12-23
- 唯一施工对象：`dist/npm-plugin/software-engineering-cognition/client.js`（999 行，React 经 `window.__ModuleLoader__` + `h()`，无构建步骤，无新依赖）
- 用户投诉：面板里 JSON 对象/数组被直接 `JSON.stringify` 成原始文本上屏（「只 json，要解析后的条目」）
- 参考模式（灵枢）：`C:/Users/small/.dsh/profiles/desktop/node_modules/@furongjun1999/dsh-memory/lib/client.js`（79 行包装；第 4 行为 154,360 字节单行 `PANEL_HTML` 内联字符串，完整 UI 代码在其中；下列佐证均给出字节偏移）

---

## 0. 审计依据（代码实况，全部逐行读过）

### 0.1 端点供数形态（ts/index.ts）

`registerWorkbenchEndpoint`（ts/index.ts:217-299）注册 `kind:'exact', path:'/plugins/sec-cognition/status'`：

- 每段经 `callSection(toolName)`（ts/index.ts:237-260）：调 MCP 工具 → 取 `content[].text` 拼接 → **`text.slice(0, 6000)`（:248）** → 尝试 `JSON.parse`（:253）→ 成功且为对象才 `data=parsed`（:254-255），否则 `data=null`。
- 因此每段形态恒为：`{ text: string(≤6000), data: object|null }`；工具报错时 `{ error: string(≤300/400) }`。
- **6000 字符硬边界**：工具输出若超 6000 字符被腰斩，JSON 解析必失败 → `data=null` → 客户端走 SectionCard 的 `<pre>text` 回落（client.js:681-685）。本规格只改造「data 为对象」的结构化路径；`data=null` 回落路径**不动**（属既有 fail-safe，不在本期）。
- 顶层 payload（:274-281）：`{ ok, at(ISO), bridgeReady, root, tools[], sections: { gate, brief, pending } }`。
- **端点当前只供三段：gate / brief / pending**（:269-273 `callSection('gate')`、`callSection('executive_brief')`、`callSection('rulings_pending')`）。debts/tasks/criteria/jr/harvest 在客户端注册表中（client.js:850-859）但端点未供数：非 optional 的 debts/tasks 显示「端点暂未供数」caption（missing 路径 :939/:674-675），optional 的 criteria/jr/harvest 整卡不渲染（:939）。本规格对六段全部给出映射（debts/tasks 客户端已预埋 cardBodies :875-876，端点补供数即生效；criteria/jr/harvest 走 renderData 回落，改造后自动受益）。

### 0.2 Python 工具真实返回形态（python/scripts/mcp_server.py，与根 scripts/mcp_server.py 同形——已比对 :367/:484/:529 行号与内容一致）

**gate**（`t_gate` :377-407；默认路径 `_gate_project` :339-374，端点不传 json/refresh）：

```
{ exit_code:int, ok:bool, n_err:int, n_warn:int,
  n_waived?:int, n_observations?:int,          // 源 doc 有键才出现（:358-361）
  errors_top?: string[],                        // :367 [x[:260] for x in et[:lim]]
  warns_top?: string[],                         // :369 同口径
  truncated?: bool,                             // :370-371
  match?: string, matched?: {errs,warns},       // 仅 match 参数（:362-364）
  hint: string,                                 // :372-373
  cached: bool,                                 // :388 / :404
  verdict_at?: str, source_key?: str(12字符),   // 缓存命中时 :389-390
  stderr?: str }                                // :405-406
```

- **errors_top/warns_top 条目是纯字符串**（每条 ≤260 字符；原始 dict 条目经 `_gate_item_text` :248-252 取 `m/msg/k` 转文本）。lim 默认 5（match 时 10），上限 50（:350-355）。
- 失败形态：`{error}`（rc=-1，:395）或 `{exit_code, raw, stderr}`（JSON 解析失败，:400）——gate 段因此还有「降级态」，客户端已有专项处理（renderGateBody :565-582），本期不动。

**pending**（`t_rulings_pending` :529-535 → `rulings.pending()` scripts/rulings.py:570-582）：

```
{ total: int,
  pending: [ { id, obj, why, decide_by, expires, cls, default_at_expiry } ],  // 各键可为 null
  note: string }
```

**debts**（`t_disposition_list` :484-526）：

```
{ total:int, by_class:{class:count}, today:'YYYY-MM-DD', overdue:int, matched:int,
  offset:int, returned:int,
  entries: [ { id, class, match, owner, due, evidence, why } ],  // :506-508 仅保留非 None 键
  hint?: string }                                                // 分页未到时
```

- class 取值域：obs / waived / debt / closed（处置册口径；逾期判定 :496-498 只对 waived/debt 且 due<today）。

**tasks**（`t_practice` action=list :634-640 → `practice_loop.load` → `write_view` :112-140；item 结构 `_fold` :82-104）：

```
{ ok:true, n:int, counts:{status:count},
  closed_with_learning:int, external_acceptance:int, assistant_acceptance:int, reused_decisions:int,
  items: [ { id, title, context, acceptance:[string], source, requester, owner, due, round, project, at,
             status:'open'|'delivered'|'accepted'|'rejected'|…,
             events:[原始事件对象],
             delivery?: { evidence, summary, at, round },
             decision?: { decision, evidence, outcome, observer, cognition_ref,
                          no_new_cognition_reason, lesson, reuse_refs, at, round } } ] }
```

**brief**（`t_executive_brief` :572-593 投影——端点不传 full，拿到的是投影而非 `derive` 全文）：

```
available=true:
{ available:true, src_hash:str, version:str, primary_bet, horizon,
  outcomes: [ { id, name } ],                       // :586
  current_constraint,
  judgments: { summary, cases: [案卷对象] },         // :588；cases 字段见 executive_brief.py:85-95/118：
                                                    //   id, status, owner, review_at, question,
                                                    //   kill_criteria[], strongest_counterargument,
                                                    //   recommendation, chosen_option, decided_by, confidence,
                                                    //   closure_*/review_* 等
  attention: { planned: { n_gaps, by_mode:{}, by_bucket:{}, wip }, actual },  // :589-590
  calibration: { n_predictions, n_calibratable, … },   // executive_brief.py:129-130
  maintenance_signals, text(≤3500), note }
available=false:
{ available:false, reason:str, next:str }             // :578-579
```

**criteria**（`t_criteria_list` :433-481；端点当前未供）：

```
{ total:int, matched:int, offset:int, returned:int,
  criteria: [ { name, cell:[string], role, basis, applies_to, mech_role:'member'|'infra',
                infra_by?, infra_name? } ],            // :438-447
  hint?: string }
```

**jr**（`t_jr_latest` :550-569；端点当前未供）：

```
{ total:int, returned:int, latest: [ { title:'## JR-<n>'块题, body:markdown原文 } ], note }
// 或台账缺失态：{ total:0, returned:0, latest:[], unavailable:str, note }
```

**harvest**（`t_harvest_status` :410-415；端点当前未供）：

```
{ exit_code:int, summary: string[](≤8行) }
```

### 0.3 灵枢参考模式佐证（lib/client.js 第 4 行，字节偏移）

- byte 5169 起 CSS：`.row-item`/`.row-title`/`.row-meta`/`.badge`/`.feed-time` 行式条目骨架；`details{margin-top:18px;…}details summary{cursor:pointer;…}` 原生折叠。
- byte ~93166 起 JS（hex 解码原文）：

```js
arr.slice(0,30).map(it=>{
  const core=String(it?.content??it?.text??it?.goal??it?.preview??'').replace(/\s+/g,' ').trim().slice(0,200)
  const layer=layers[it?.layer]||it?.layer||''
  return `<div class="row-item"><span class="feed-time">${esc(time(it?.t||it?.ts||it?.created_at))}</span><div class="row-content"><div class="row-title">${esc(core||'（空）')}</div><div class="row-meta">${layer?`<span class="badge">${esc(layer)}</span>`:''}${it?.pid?`<span>${esc(String(it.pid).slice(0,14))}</span>`:''}</div></div></div>`
}).join('')
```

- 分组：`plainFeed(items)` 按会话 `Map` 分组（`sessOf(it)`），每组 `<section class="panel"><div class="panel-head"><h3>${esc(day)}</h3><span class="count">${list.length} 条</span></div>…`——**按天/会话分组＋条数徽章**。
- 机器面：locale 字典含 `'原始回执（机器面，未改写）': 'Raw receipt (machine-facing, unmodified)'`，原文只进 `<details>`。
- 结论四要点（本规格全部采纳其骨架）：①core 字段优先级抽取＋空白归一＋200 字符截断；②meta 徽章（layer/pid/时间）；③原文只进折叠机器面；④分组带条数。

---

## 1. parseItem(item, t, metaSpec) 契约

纯函数（无钩子、无副作用），返回**定形对象**：

```
{ kind: 'string'|'number'|'boolean'|'array'|'object',
  title: string,          // 已按预算截断（含显式「…」），渲染层不再截
  titleMono: boolean,     // true＝标题是等宽残形（仅未知形态兜底）
  meta: Array<{ label: string, value: string }>,  // ≤4 枚 chip，label 已过 t
  raw: any }              // 原引用，供机器面折叠使用，不参与人读渲染
```

### 1.1 标题字段优先级（死值，有序；首个命中即停）

`TITLE_FIELDS`（按序扫描对象自身键，命中条件：值为 string|number 且 `String(v).trim() !== ''`）：

```
['title', 'name', 'question', 'content', 'text', 'goal', 'summary',
 'match', 'obj', 'statement', 'message', 'label', 'reason', 'why',
 'note', 'preview', 'context', 'description', 'plan', 'result', 'outcome']
```

排序依据（各分区真实字段，见 §0.2）：
- tasks.items 有 `title` → 第 1 位；
- brief.outcomes 有 `name`、jr.latest 有 `title` → name/title 前置；
- brief.judgments.cases 案卷有 `question`（executive_brief.py:191-192 render_text 即取 question 做人读行）→ 第 3 位；
- pending 行有 `obj`（被裁对象，如 `H5.judge_source`）优于 `why`（理由长文）→ obj 在 why 前；
- debts 条目有 `match`（命中描述）优于 `why` → match 在 why 前；
- `note` 靠后（brief/pending 的 note 是免责声明长文，只作末位候补）；`context` 再后（tasks 长上下文，仅 title 缺失时启用）。

标题值处理：`String(v).trim()` 后 `replace(/\s+/g,' ').trim()`（灵枢 core 同款空白归一，防多行文本撑破行），再 `cut(title, 160)`。

### 1.2 meta 字段选择规则（chip；死值）

- **chip 上限 4 枚/行**（超出截断 chip 序列，显式弃余——不造假全量）；样式复用 `TOKEN.badge`（去色，中性；健康色只留在卡级徽章，chip 不发明第二语义色）。
- **chip 值一律原样（不翻译数据值）**——与灵枢「不翻机器回执」同纪律；翻译只发生在 label 与卡头。
- 各分区 metaSpec（`{key, labelKey}` 序列，按序取前 4）：

| 分区条目 | metaSpec（序） |
|---|---|
| gate errors_top/warns_top | 无（纯字符串条目） |
| pending.pending[] | id→mId, cls→mCls, decide_by→mDecideBy, expires→mExpires |
| debts.entries[] | id→mId, class→mClass, owner→mOwner, due→mDue |
| tasks.items[] | id→mId, status→mStatus, owner→mOwner, due→mDue |
| brief.outcomes[] | id→mId |
| criteria.criteria[] | cell→mCell（`join('/')`）, mech_role→mMechRole |
| jr.latest[] | 无（title 即块题；body 进展开体） |
| harvest.summary | 无（字符串条目） |

- 值为 null/undefined/空串的键**跳过不占 chip 位**；日期类（due/expires/at）原样显 ISO 串（chip 内不做时区换算——展开体才做本地化，避免双份真相）。
- 展开体（DrillItem 展开）kv 行的键名白话化沿用既有 labelMap 机制（§3.2），chip 与 kv 不重复同一键（metaSpec 已占的键，展开体仍全量显示——展开体是全文面，允许重复）。

### 1.3 截断预算（死值）

| 位置 | 预算 | 规则 |
|---|---|---|
| 行标题（一切列表条目，含 gate 字符串条目） | **160** | `cut(s, 160)`——超限必带显式「…」（既有 cut :386-390 语义）；替换现 drillSummary 的 90/96 |
| renderData 数组分支单行 | 160 | 同上行预算；数组本身条数上限 20＋`t.topNote`（§2.2） |
| SectionCard 收起态预览 | 88（不变） | 既有 :650-651 不动 |
| 未知形态兜底标题 | 160 | 等宽样式 `TOKEN.code`，见 §1.4 |

### 1.4 未知形态回落（死值链，逐级判定）

1. 对象且 `TITLE_FIELDS` 命中 → §1.1 标题。
2. 对象无命中但有键 → 标题＝`t.itemObjectN.replace('{n}', String(Object.keys(item).length))`（「对象 · N 字段」）；`meta=[]`；`titleMono=false`。
3. 数组作为条目出现（DrillItem 的 item 本身是数组）→ 标题＝`t.itemArrayN.replace('{n}', String(item.length))`（「数组 · N 条」）；**绝不** stringify。
4. 空对象 `{}`/空串 → `t.itemEmpty`（「（空）」）。
5. 兜底（理论上 JSON 数据不可达，保留为安全网）：`titleMono=true`，`title=cut(JSON.stringify(item), 160)`——且该行展开体**必须**含原生 `<details>` 机器面（§2.3）承载全量 JSON。

**铁律：任何 `JSON.stringify` 输出不得出现在人读层（行标题、kv 值、chip）；原始 JSON 唯一容身处是折叠 `<details>` 机器面。**

---

## 2. 渲染契约（与现有 h() 模式兼容）

### 2.1 总约束

- 只用 `window.__ModuleLoader__` 已加载的 `React.createElement`（`h`）；**不引新依赖、不加构建步骤**。
- **被当普通函数调用的帮助函数（`parts.push(Xxx(data, t))` 形态）禁止使用 `React.useState/useRef`**——R427 blanking 回归教训（client.js:548-553 注释在案）：此类函数的钩子数随相位变化即整槽位崩。新增 `parseItem`/`renderItemRow`/`renderItemsBlock` 一律纯函数返回 h() 树。
- 需要开合状态的折叠**只用原生 `<details>/<summary>`**（浏览器托管、零钩子、对调用形态免疫）——MachineReceipt（:554-560）即范式，逐项机器面照此复制。
- `DrillItem`（:483-498）保持 React 组件身份（经 `h(DrillItem, …)` 渲染，`useState` 合法），仅改内部：头部文案由 `drillSummary` 换成 `parseItem(item, t, metaSpec).title`（＋`titleMono` 时套 `TOKEN.code`），展开体改造见 §2.3。
- 列表 key：沿用 `key: i`（端点数组序稳定，无重排风险——不引入内容哈希 key 的新复杂度）。

### 2.2 renderData 改造（client.js:437-461）

- **数组分支**（现 :440-448）：
  - 空数组 → `t.none`（不变）。
  - 条数上限 **20**；超出截断并追加 `t.topNote` caption（与 renderObjectBody 的 caps 行为对齐）。
  - 对象条目 → 单行人读条：`▸ title ＋ ≤3 chip`（chip 复用 `TOKEN.badge`，label 取 metaSpec 的 t 值）；**不再** `cut(JSON.stringify(item), 200)`。字符串/标量条目 → `String(item)` 经 `cut(s, 160)`（原无预算，现统一）。
  - 本分支无展开交互（renderData 无状态上下文；要展开走 DrillList）。
- **对象分支**（现 :449-459）：键值行骨架不变；嵌套值改造：
  - 嵌套数组 → 元素为对象时走 `DrillList`（复用 :499-504），元素为标量时走数组分支同款单行渲染；**删除** `cut(JSON.stringify(v), 160)`（:455）。
  - 嵌套对象 → 递归 `renderObjectBody(v, t, null, null, null)`（无 labelMap 白名单，键名原样——只加结构，不造译名）。
  - 标量 → `String(v)`（不变）。
- 标量分支（:460）不变。

### 2.3 DrillItem/DrillList 改造（client.js:465-504）

- `drillSummary` 整体由 `parseItem` 取代（:465-482 删除；:469/:475 两处 stringify 随之消灭）。
- DrillItem 头部：`(open?'▾ ':'▸ ') + title`；`titleMono` 时标题 span 套 `Object.assign({}, TOKEN.drillHead, TOKEN.code)`。
- DrillItem 展开体（:495-497）三段式：
  1. **人读 kv 区**：`renderObjectBody(item, t, itemLabelMap(§3.2), null, { events: 5 })`——events 数组 cap 5（原始事件流是机器残形，人读层只示前几条）；
  2. **逐项机器面**：`<details>`（原生，零钩子）＋`<summary style=TOKEN.machineHead>`＝`t.machineSurface`（复用既有键，不新造词）＋`<pre>`＝`JSON.stringify(item, null, 2)`——这是 parseItem 链路上唯一允许的 stringify 点；
  3. 展开体不再调 `renderData(item, …, null)`（其对象分支旧行为已废）。
- DrillList（:499-504）结构不变；每行 metaSpec 由调用方经新增可选 prop `metaSpec` 传入（gate 传 null，debts 传 debtsMetaSpec，……见 §3），缺省 null＝§1.2 表按容器推断。

### 2.4 renderObjectBody（client.js:509-544）

- 数组值分支（:519-536）不动骨架：对象数组仍 DrillList（caps 生效：debts.entries=8、tasks.items=10，:875-876 在案）；标量数组改走 renderData 新数组分支（单行 160）。
- 对象值分支（:537-538）`renderData(v, t, false)` 即 §2.2 改造后的递归——brief 的 `judgments.cases`/`attention.planned.by_mode`/`attention.actual`、tasks 的 `counts`、debts 的 `by_class` 全部受益，**无一处再内联 JSON**。
- caps 截断后的 `t.topNote` 声明（:533-536）保留。

### 2.5 SectionCard（client.js:643-687）

- 骨架、磁贴定位、badge、missing 语义全部不变。
- 仅回落路径受益：optional 分区（criteria/jr/harvest）供数后 `renderData(section.data, …)` 自动走新数组/对象分支——criteria 的 `criteria[]` 数组、jr 的 `latest[]` 数组从 stringify 变为条目行。

---

## 3. 逐分区映射表

### 3.1 容器级

| 分区 | 端点现状 | 数据容器 | 条目容器 | 改造点 |
|---|---|---|---|---|
| gate | 供数 | `errors_top`/`warns_top`（string[]，≤260字符/条） | DrillList（:586/:593） | 仅截断预算 90→160；字符串条目无人读化需求（服务端已 `_gate_item_text` 抽取） |
| pending | 供数 | `pending[]`（对象） | renderObjectBody→DrillList（:873-874） | metaSpec＝id/cls/decide_by/expires；标题＝obj |
| debts | 未供（cardBody 已预埋 :875） | `entries[]`（对象） | renderObjectBody→DrillList，cap 8 | metaSpec＝id/class/owner/due；标题＝match→why |
| brief | 供数 | `outcomes[]`＋嵌套 `judgments.cases[]`/`attention.*` | renderBriefBody→renderObjectBody→DrillList（:636） | outcomes metaSpec＝id；cases 走 renderData 新数组分支（标题＝question）；labelMap 补 src_hash/version/note（§3.2） |
| tasks | 未供（cardBody 已预埋 :876） | `items[]`（对象） | renderObjectBody→DrillList，cap 10 | metaSpec＝id/status/owner/due；标题＝title→context |
| criteria | 未供（optional） | `criteria[]` | SectionCard 回落 renderData | 对象分支新数组渲染；标题＝name；chip＝cell/mech_role |
| jr | 未供（optional） | `latest[]`（{title, body}） | 同上 | 标题＝title；body 进展开体（pre 截 500＋「…」）＋机器面 |
| harvest | 未供（optional） | `summary`（string[]） | 同上 | 字符串条目，预算 160 |

### 3.2 labelMap 增补（白话键名，全部复用既有 I18N 键或 §4 新键）

- brief（renderBriefBody :626-636 的 labelMap）追加：`src_hash→t.sourceKey`（既有「源哈希」）、`version→t.fVersion`（新键）、`note→t.noteLabel`（既有「备注」）。
- 展开体 itemLabelMap（§2.3 第 1 段）：合并既有 pendingLabels/debtLabels/taskLabels（:860-869）＋新键 `mObj→t.mObj`（新键，「对象/裁定对象」）、`mWhy→t.mWhy`（「理由」）、`mMatch→t.mMatch`（「命中」）、`mEvidence→t.mEvidence`（「证据」）、`mEvents→t.mEvents`（「事件流」）、`mAcceptance→t.mAcceptance`（「验收标准」）、`mBody→t.mBody`（「原文」）。
- 原则：**只加指针（键名→白话），不造第二真相源**——值恒为端点原文。

---

## 4. 新增 I18N 键清单（zh/en 对称；注册进 I18N 字面量 :24-197，registerAll 自动带出）

| 键 | zh | en |
|---|---|---|
| itemArrayN | 数组 · {n} 条 | array · {n} items |
| itemObjectN | 对象 · {n} 字段 | object · {n} fields |
| itemEmpty | （空） | (empty) |
| fVersion | 版本 | version |
| mId | 编号 | id |
| mStatus | 状态 | status |
| mOwner | 负责 | owner |
| mDue | 到期 | due |
| mClass | 分档 | class |
| mProject | 项目 | project |
| mDecideBy | 裁定人 | decide by |
| mExpires | 失效 | expires |
| mCls | 类别 | cls |
| mCell | 格位 | cell |
| mMechRole | 归属 | mech role |
| mObj | 对象 | subject |
| mWhy | 理由 | why |
| mMatch | 命中 | match |
| mEvidence | 证据 | evidence |
| mEvents | 事件流 | events |
| mAcceptance | 验收标准 | acceptance |
| mBody | 原文 | body |

- 占位符约定：`{n}` 用 `String(n)` 直接 `replace`（不引模板库）；缺译回落内联字典（makeT 既有语义 :212-230）。
- **复用既有键，不新造**：机器面标题＝`machineSurface`（:108/:194）；Top-N 声明＝`topNote`（:80/:166）；空态＝`none`；源哈希＝`sourceKey`；备注＝`noteLabel`。
- 对称性判据：zh 与 en 字典键集合必须逐键相等（施工后自查项 A8）。

---

## 5. 泄漏点处置清单（client.js 全部 `JSON.stringify`，共 5 处；其余文件 6 处为传输层）

| # | 位置 | 现状 | 处置 | 理由 |
|---|---|---|---|---|
| 1 | client.js:445（renderData 数组分支，对象条目 `cut(JSON.stringify(item), 200)`） | 用户投诉主泄漏点之一：optional 分区回落时对象数组整条 stringify 上屏 | **替换** | 改 §2.2：条目→parseItem 单行（标题＋chip）；全量 JSON 仅经逐项机器面 `<details>` 可达 |
| 2 | client.js:455（renderData 对象分支，嵌套值 `cut(JSON.stringify(v), 160)`） | brief 的 cases/attention、tasks 展开体的 delivery/decision/events 全在此泄漏 | **替换** | 改 §2.2：嵌套数组→DrillList/单行、嵌套对象→递归 kv；stringify 从该路径删除 |
| 3 | client.js:469（drillSummary 数组分支 `cut(JSON.stringify(item), 90)`） | DrillItem 头部残形 | **替换** | 改 §1.4 链第 3 级：「数组 · N 条」；drillSummary 整体被 parseItem 取代 |
| 4 | client.js:475（drillSummary 无标量对象 `cut(JSON.stringify(item), 90)`） | 同上 | **替换** | 改 §1.4 链第 2/5 级：「对象 · N 字段」优先；JSON 兜底仅 titleMono 残形且必配机器面 |
| 5 | client.js:556（MachineReceipt `JSON.stringify(data, null, 2)`） | 已是折叠＋标注的机器面 | **保留** | 灵枢同款模式（§0.3）；是原始 JSON 的唯一合法容身位；改造后逐项机器面复用此实现 |
| 6 | ts/index.ts:289 / src/index.js:234（`res.end(JSON.stringify(payload))`） | HTTP 响应序列化 | **保留** | 传输编码，非 UI 呈现 |
| 7 | src/bridge.js:74 / ts/bridge.ts:98（stdin `JSON.stringify(msg)`） | MCP stdio 帧 | **保留** | 传输协议 |
| 8 | scripts/mcp-bridge-cli.mjs:21,26（console.log） | CLI 调试输出 | **保留** | 非面板 UI |

---

## 6. 验收判据（施工后逐条可验）

- **A1**：`ops_grep JSON.stringify client.js` 仅余 1 处（MachineReceipt :556 或其后继机器面函数）；人读路径零命中。
- **A2**：gate 段错误/警告行标题 ≤160 字符＋显式「…」；展开体见全文（字符串原样 pre）。
- **A3**：pending 行＝obj 标题＋id/cls/decide_by/expires chip（≤4）；展开体含原生 details 机器面。
- **A4**：debts 条目（端点供数后）＝match 标题＋id/class/owner/due chip；cap 8＋topNote 不变。
- **A5**：tasks 条目＝title 标题＋id/status/owner/due chip；events cap 5；cap 10＋topNote 不变。
- **A6**：brief 的 outcomes（name 标题＋id chip）与 judgments.cases（question 标题）为人读行，屏上无任何 `{`/`[` 开头的内联 JSON。
- **A7**：`parts.push(…)`/直接调用形态的函数体内无 `React.use` 调用（grep 核对 MachineReceipt 及全部新帮助函数）；页面 loading→ready 相位切换无 blanking（R427 回归不复现）。
- **A8**：I18N.zh 与 I18N.en 键集合逐键相等（新增 22 键齐备）。
- **A9**：无新增 import/依赖；文件仍为单 client.js 经 `__ModuleLoader__.load` 注册。
- **A10**：构造无标题字段的对象条目（如 `{a:{b:1}}`）→ 显「对象 · N 字段」，全量 JSON 仅在展开的机器面内。
- **A11**：`data=null` 段（6000 字符腰斩场景）仍走既有 `<pre>text` 回落，不崩、不假结构（回归保护）。

---

## 7. 边界与不做

- 不改端点（ts/index.ts）与 python 工具：6000 字符腰斩→data=null 是既有边界，§6-A11 保护现状；若未来要消灭该边界，属「端点先 parse 后 slice」的独立改动，不在本期。
- 不做分组（灵枢的按天/会话分组）：现端点数据无会话维度字段（tasks.at 是 intake 时刻、gate 无逐条时间），造分组即造假结构——留待端点供数形态演进。
- 不翻译数据值（status/class/cls 等枚举原样显）：避免译名成为第二真相源；卡级健康色语义不扩散到 chip。
- 不动 renderGateBody 降级态（:565-582）与 SectionCard 骨架：本期只改「对象/数组→条目」通路。