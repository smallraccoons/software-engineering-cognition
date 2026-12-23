// 软件工程认知 · 工作台（R425＋骨架迭代）— Client 面（只读呈现，不追求大而全）。
// 形态参照灵枢工作台（知识参考，非复制）：sidebar.panellist 入口 + main 面板。
// 数据通道：宿主 webServer 命名路由 /plugins/sec-cognition/status——与 agent
// 工具共用同一 McpBridge（"一个操作，两个调用者"，dsh-doc user-actions）。
// 纪律：
//   - 工厂无副作用；组件用主题令牌（--dsw-alias-*），不 import 任何 Host Client 包。
//   - 可见文本经 Client locale 服务（secCognition 命名空间），内联字典兜底；Icon 消费 size prop。
//   - 数据不可用时呈现「怎么用」引导，不装懂、不假绿（fail-closed 同源纪律）。
//   - 只读呈现：不写状态、不替代门禁裁决。
// 分层骨架（L1/L2/L3，借骨不借结论——渐进披露/对账三角只取结构不变量）：
//   L1 一屏总览：5 磁贴（错误/警告/已豁免/待裁决/欠账逾期）＋当下行（主攻·主约束）；
//      磁贴为按钮——点击定位并展开对应 L2 卡。
//   L2 分区详情：分区注册表数组驱动 SectionCard 栈（gate→debts→brief→pending→tasks；
//      台账二期卡 optional——端点供数才出现，避免空卡占注意力）。卡头展开/收起契约不变。
//   L3 单项下钻：列表项行内展开字段 kv（不弹窗、不跳转）；形态漂移回落 renderData。
//   量纲修正：数据时间本地时区化＋相对时间；verdict_at 相对化＋缓存命中标注；
//   截断一律显式「…／Top-N」声明，字符预算不冒充数据完整。
window.__ModuleLoader__.load({
  id: '@coco_water/dsh-plugin',
  factory(require) {
    const React = require('react');
    const h = React.createElement;

    const I18N = {
      zh: {
        label: '工程认知',
        title: '软件工程认知 · 工作台',
        loading: '正在读取状态…',
        refresh: '刷新',
        rootLabel: '状态根',
        rootNone: '未确定——先在会话中使用工具，或在插件配置里设 root',
        dataAt: '数据时间',
        gate: '门禁 · 错误/警告',
        debts: '欠账 · 处置册',
        brief: '当下 · 总情（含目标）',
        pending: '待办 · 待裁决',
        tasks: '任务 · 实践闭环',
        criteria: '判据 · 清单',
        jr: '联审 · 最近',
        harvest: '认知队列',
        sectionError: '本段读取失败',
        none: '这里还没有记录。',
        noSection: '端点暂未供数——可在对话里用对应工具查询。',
        guideTitle: '怎么用',
        guideSay: '在对话里说：「体检」跑门禁、「总情/简报」看一屏总情、「复盘」沉淀认知、「判据清单」「待裁决」看队列。',
        guideTools: '工具面：',
        errTitle: '数据通道不可用',
        errHint: '工作台经宿主 webServer 端点只读读数。通道不可用时不装懂——你可以直接在对话中使用工具（说法见下）。',
        retry: '重试',
        badgeOk: '健康',
        badgeWarn: '有告警',
        badgeErr: '有错误',
        badgeUnknown: '未知',
        badgeOverdue: '有逾期',
        metricErr: '错误',
        metricWarn: '警告',
        metricWaived: '已豁免',
        metricPending: '待裁决',
        metricDebts: '欠账逾期',
        metricUnavailable: '门禁读数不可用——详见下方卡片',
        verdictAt: '裁定时间',
        tipErr: '门禁错误条数',
        tipWarn: '门禁警告条数',
        tipWaived: '已豁免条数',
        tipPending: '待裁决条数',
        tipDebts: '逾期欠账条数（口径：due < today）',
        mainBet: '主攻',
        mainConstraint: '主约束',
        briefNoDir: '当下无在押方向',
        fNext: '下一步',
        fHorizon: '视野',
        fJudgments: '在押判断',
        fAttention: '注意力',
        fCalibration: '校准',
        fMaintenanceSignals: '维护信号',
        fOutcomes: '目标',
        errorsTop: '错误 Top',
        warnsTop: '警告 Top',
        fullListHint: '列表为 Top-N 截断；全量请在对话里用 gate（json=true 或 match）取全。',
        topNote: '仅示前几条（Top-N）；全量请在对话里用对应工具查询。',
        hintLabel: '提示',
        sourceKey: '源哈希',
        kCached: '缓存',
        cachedYes: '命中 · 复用收据',
        cachedNo: '未命中 · 本次实算',
        kTotal: '总数',
        pendingQueue: '待裁决清单',
        noteLabel: '备注',
        dByClass: '分档',
        dOverdue: '逾期',
        dEntries: '条目',
        todayLabel: '今日',
        matchedLabel: '命中',
        tCount: '记录数',
        tCounts: '分档计数',
        tClosedLearning: '带认知回流闭环',
        tExternalAcceptance: '外部验收',
        tAssistantAcceptance: '助手验收',
        tReused: '复用裁定',
        tItems: '任务记录',
        relJust: '刚刚',
        relMin: '分钟前',
        relHour: '小时前',
        relDay: '天前',
        timeLocal: '本地',
        channelOk: '通道就绪',
        channelBad: '通道未就绪',
        machineSurface: '原始回执（机器面，未改写）',
        heroSub: '让工程认知，有迹可循。',
      },
      en: {
        label: 'Cognition',
        title: 'Software Engineering Cognition · Workbench',
        loading: 'Reading status…',
        refresh: 'Refresh',
        rootLabel: 'State root',
        rootNone: 'Undetermined — use a tool in a session first, or set root in plugin config',
        dataAt: 'data at',
        gate: 'Gate · errors & warnings',
        debts: 'Debts · disposition ledger',
        brief: 'Now · brief (incl. goals)',
        pending: 'Todo · pending rulings',
        tasks: 'Tasks · practice loop',
        criteria: 'Criteria · list',
        jr: 'JR · latest',
        harvest: 'Harvest queue',
        sectionError: 'This section failed to load',
        none: 'Nothing recorded yet.',
        noSection: 'Endpoint does not serve this section yet — ask the matching tool in chat.',
        guideTitle: 'How to use',
        guideSay: 'In chat, ask the agent: "体检" (health check) to run the gate, "总情" (brief) for the one-screen summary, "复盘" (retrospective) to distill cognition, "待裁决" (pending rulings) for the queue. The agent understands both languages.',
        guideTools: 'Tools: ',
        errTitle: 'Data channel unavailable',
        errHint: 'The workbench reads status through the host webServer endpoint. When unavailable it plays no smart card — use the tools directly in chat (see below).',
        retry: 'Retry',
        badgeOk: 'Healthy',
        badgeWarn: 'Warnings',
        badgeErr: 'Errors',
        badgeUnknown: 'Unknown',
        badgeOverdue: 'overdue',
        metricErr: 'Errors',
        metricWarn: 'Warnings',
        metricWaived: 'Waived',
        metricPending: 'Pending',
        metricDebts: 'Overdue',
        metricUnavailable: 'Gate readings unavailable — see cards below',
        verdictAt: 'verdict at',
        tipErr: 'gate error count',
        tipWarn: 'gate warning count',
        tipWaived: 'waived count',
        tipPending: 'pending rulings count',
        tipDebts: 'overdue debts (due < today)',
        mainBet: 'Main bet',
        mainConstraint: 'Main constraint',
        briefNoDir: 'No active direction',
        fNext: 'next',
        fHorizon: 'horizon',
        fJudgments: 'judgments',
        fAttention: 'attention',
        fCalibration: 'calibration',
        fMaintenanceSignals: 'maintenance signals',
        fOutcomes: 'outcomes',
        errorsTop: 'Errors top',
        warnsTop: 'Warnings top',
        fullListHint: 'List is Top-N truncated — get the full set in chat via gate (json=true or match).',
        topNote: 'Showing only the top items — query the full set with the matching tool in chat.',
        hintLabel: 'hint',
        sourceKey: 'source hash',
        kCached: 'cached',
        cachedYes: 'hit · reused receipt',
        cachedNo: 'miss · computed fresh',
        kTotal: 'total',
        pendingQueue: 'ruling queue',
        noteLabel: 'note',
        dByClass: 'by class',
        dOverdue: 'overdue',
        dEntries: 'entries',
        todayLabel: 'today',
        matchedLabel: 'matched',
        tCount: 'records',
        tCounts: 'by status',
        tClosedLearning: 'closed with learning',
        tExternalAcceptance: 'external acceptance',
        tAssistantAcceptance: 'assistant acceptance',
        tReused: 'reused decisions',
        tItems: 'task records',
        relJust: 'just now',
        relMin: 'min ago',
        relHour: 'h ago',
        relDay: 'd ago',
        timeLocal: 'local',
        channelOk: 'channel ready',
        channelBad: 'channel not ready',
        machineSurface: 'Raw receipt (machine surface, unmodified)',
        heroSub: 'Making engineering cognition traceable.',
      },
    };
    const lang = (typeof navigator !== 'undefined'
      && String(navigator.language || '').toLowerCase().indexOf('zh') === 0) ? 'zh' : 'en';

    // R425 官方纪律（ui-plugin.md/practices.md）：可见 UI 文本经 Client locale 服务路由——
    // apply 内 registerAll 注册 secCognition 命名空间（zh/en 字典）；渲染时优先服务字典
    // （跟随用户 DSH locale 偏好，而非仅浏览器语言）；服务缺失/键未解析/异常时回落内联
    // 字典——fail-safe，绝不抛出blanking槽位（官方：throwing component blanks your slot entry）。
    const NS = 'secCognition';
    let LOCALE_SVC = null;
    // R425 修复（用户实证「undefined」）：makeT 第一版返回翻译函数 (key)=>string，
    // 但全部消费点做属性访问（t.title/t.rootLabel…）——函数无这些属性，字符串拼接处
    // 渲染出 "undefined: undefined"。教训：返回值形态必须与消费点形态一致。
    // 现返回键访问对象（与 I18N[lang] 同形）：值优先经 locale 服务解析，
    // 单键失败回落内联；对象形态保证 t.xxx 属性访问恒命中。
    const makeT = () => {
      const base = I18N[lang];
      if (LOCALE_SVC) {
        try {
          const tr = LOCALE_SVC.bind(NS);
          const probe = tr('title');
          if (typeof probe === 'string' && probe && probe !== 'title') {
            const out = {};
            for (const k of Object.keys(base)) {
              let v = null;
              try { v = tr(k); } catch (e) { v = null; }
              out[k] = (typeof v === 'string' && v && v !== k) ? v : base[k];
            }
            return out;
          }
        } catch (e) { /* 服务异常回落内联 */ }
      }
      return base;
    };

    const TOKEN = {
      card: {
        background: 'var(--dsw-alias-card-fill, transparent)',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
        borderRadius: 9,
        padding: '12px 14px',
      },
      label: {
        fontSize: 12,
        color: 'var(--dsw-alias-label-tertiary, gray)',
        marginBottom: 6,
        fontWeight: 600,
      },
      pre: {
        margin: 0,
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-word',
        fontSize: 12,
        lineHeight: 1.6,
        color: 'var(--dsw-alias-label-primary, inherit)',
      },
      preMono: {
        fontFamily: 'ui-monospace, Consolas, "Courier New", monospace',
        fontSize: 11.5,
      },
      caption: {
        fontSize: 11.5,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      button: {
        border: '1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.35))',
        background: 'transparent',
        color: 'var(--dsw-alias-label-secondary, inherit)',
        borderRadius: 6,
        padding: '3px 10px',
        fontSize: 12,
        cursor: 'pointer',
      },
      sectionHeader: {
        display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', userSelect: 'none',
      },
      chevron: {
        fontSize: 10, width: 12, flexShrink: 0,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      badge: {
        fontSize: 11, fontWeight: 600, padding: '1px 8px', borderRadius: 10,
        border: '1px solid', flexShrink: 0, whiteSpace: 'nowrap',
      },
      preview: {
        fontSize: 12, marginTop: 6,
        color: 'var(--dsw-alias-label-secondary, inherit)',
        whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
      },
      metricsRow: { display: 'flex', gap: 8, flexWrap: 'wrap' },
      metricTile: {
        flex: '1 1 90px', minWidth: 84, padding: '12px 14px',
        background: 'var(--dsw-alias-card-fill, transparent)',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
        borderRadius: 8,
      },
      // 磁贴升为按钮（H2）：点击/Enter/Space 定位并展开对应卡——加可点手势。
      tileBtn: { cursor: 'pointer' },
      // R426 灵枢骨骼：大数字细字重（stat-value 节奏：30px/400/-1px 的侧栏缩放版）。
      metricNum: { fontSize: 24, fontWeight: 400, lineHeight: 1.1, letterSpacing: -0.5 },
      metricLabel: {
        fontSize: 11, fontWeight: 600, marginTop: 4, letterSpacing: 0.3,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      // L1 当下行（主攻·主约束）：一行白话读数。
      nowRow: {
        fontSize: 12.5, lineHeight: 1.6, marginTop: 8,
        color: 'var(--dsw-alias-label-secondary, inherit)',
      },
      list: { margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 },
      listItem: { marginBottom: 4, wordBreak: 'break-word' },
      // R426 灵枢骨骼：status-line 节奏（两端对齐＋发丝分隔线＋11-12px）；
      // kvKey 去等宽——键已是白话译名，等宽字族是原始字段名的视觉残留。
      kvRow: {
        display: 'flex', justifyContent: 'space-between', gap: 12, fontSize: 12, lineHeight: 1.55,
        padding: '7px 0', borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))',
      },
      kvKey: {
        color: 'var(--dsw-alias-label-tertiary, gray)', minWidth: 84, flexShrink: 0,
        fontSize: 11.5, letterSpacing: 0.3,
      },
      kvVal: { wordBreak: 'break-word', flex: 1 },
      code: {
        fontFamily: 'ui-monospace, Consolas, monospace', fontSize: 11.5,
        wordBreak: 'break-all',
      },
      chip: {
        display: 'inline-block', fontSize: 11, padding: '2px 8px',
        marginRight: 6, marginBottom: 6, borderRadius: 10,
        background: 'var(--dsw-alias-card-fill, rgba(128,128,128,0.12))',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
        color: 'var(--dsw-alias-label-secondary, inherit)',
        fontFamily: 'ui-monospace, Consolas, monospace',
      },
      error: { color: 'var(--dsw-alias-state-error-primary, #c0392b)', fontSize: 12 },
      // L3 单项下钻：行首摘要（可点）＋展开体字段 kv。
      drillItem: { marginBottom: 6 },
      drillHead: {
        cursor: 'pointer', userSelect: 'none', fontSize: 12.5, lineHeight: 1.55,
        wordBreak: 'break-word', color: 'var(--dsw-alias-label-primary, inherit)',
      },
      drillBody: {
        margin: '4px 0 6px 16px', padding: '6px 8px', fontSize: 12.5,
        borderLeft: '2px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
      },
      // 页眉通道点（bridgeReady）：通道健康与状态健康分离呈现。
      dot: { width: 8, height: 8, borderRadius: 8, flexShrink: 0 },
      // R426 灵枢骨骼：机器面回执折叠头／友好空状态／hero 副题行。
      machineHead: {
        fontSize: 11, cursor: 'pointer', userSelect: 'none', marginTop: 8,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      empty: {
        padding: '26px 16px', textAlign: 'center', fontSize: 12, lineHeight: 1.8,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      heroSub: {
        fontSize: 11.5, marginTop: -6,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
    };

    // 侧栏入口图标：闭环（圆环箭头）＋勾——「错误→规则→自动检查」的闭环验证。
    // 原创几何，扁平单色系（对齐宿主品牌蓝），36×36，无背景片（Plugin Manager 自绘底）。
    function Icon(props) {
      // 槽位契约（cordis_inspect 实证）：ownerProps = {size, active}——size 为侧栏请求的
      // 方形边长 px，须消费；active 不用（闭环图标不区分选中态，宿主自绘选中底）。
      const size = (props && typeof props.size === 'number' && props.size > 0) ? Math.round(props.size) : 20;
      return h('svg', {
        viewBox: '0 0 36 36', width: size, height: size, 'aria-hidden': true,
        style: { display: 'block', pointerEvents: 'none' },
      },
        h('path', {
          d: 'M 29.28 13.9 A 12 12 0 1 1 22.1 6.72',
          fill: 'none', stroke: '#247bbf', strokeWidth: 3, strokeLinecap: 'round',
        }),
        h('path', {
          d: 'M 21.2 3.6 L 25.9 6.1 L 21.6 9.4 Z',
          fill: '#247bbf', stroke: 'none',
        }),
        h('path', {
          d: 'M 12.2 18.3 L 16.4 22.5 L 24.2 13.2',
          fill: 'none', stroke: '#247bbf', strokeWidth: 3,
          strokeLinecap: 'round', strokeLinejoin: 'round',
        }));
    }

    // —— 量纲工具：截断显式化（字符预算不冒充数据完整）＋时间本地化。
    // cut：n 为 null 时不截断（下钻全文）；截断必带「…」——静默切片是误读源。
    function cut(s, n) {
      const str = String(s);
      if (n == null) return str;
      return (str.length > n) ? (str.slice(0, n) + '…') : str;
    }
    function pad2(n) { return (n < 10 ? '0' : '') + n; }
    function fmtLocal(dt) {
      return dt.getFullYear() + '-' + pad2(dt.getMonth() + 1) + '-' + pad2(dt.getDate())
        + ' ' + pad2(dt.getHours()) + ':' + pad2(dt.getMinutes());
    }
    // 相对时间：刚刚/N 分钟前/N 小时前/N 天前；未来时刻不标注（不造负余量）。
    function relFromNow(dt, t) {
      const diff = Date.now() - dt.getTime();
      if (!(diff >= 0)) return '';
      const min = Math.floor(diff / 60000);
      if (min < 1) return t.relJust;
      if (min < 60) return min + ' ' + t.relMin;
      const hour = Math.floor(min / 60);
      if (hour < 24) return hour + ' ' + t.relHour;
      return Math.floor(hour / 24) + ' ' + t.relDay;
    }
    // d.at（端点生成时刻，UTC ISO）→ 本地时刻＋相对时间——消除「UTC 串被按本地误读」。
    function fmtStamp(iso, t) {
      const dt = new Date(String(iso));
      if (isNaN(dt.getTime())) return String(iso);
      const rel = relFromNow(dt, t);
      return fmtLocal(dt) + '（' + t.timeLocal + (rel ? ' · ' + rel : '') + '）';
    }
    // verdict_at（裁定时刻，服务端本地 naive 串）→ 本地解析＋相对化；
    // cached=true 时显式「复用收据」——旧裁定不与当刻数据时间并置误读。
    function fmtVerdict(v, cached, t) {
      const s = String(v);
      let out = s;
      const dt = new Date(s.indexOf('T') >= 0 ? s : s.replace(' ', 'T'));
      if (!isNaN(dt.getTime())) {
        const rel = relFromNow(dt, t);
        out = fmtLocal(dt) + '（' + t.timeLocal + (rel ? ' · ' + rel : '') + '）';
      }
      if (cached === true) out += ' · ' + t.cachedYes;
      return out;
    }

    function kvRow(key, valNode, mono) {
      return h('div', { style: TOKEN.kvRow },
        h('span', { style: TOKEN.kvKey }, key),
        h('span', { style: Object.assign({}, TOKEN.kvVal, mono ? TOKEN.preMono : {}) }, valNode));
    }

    // R425 呈现层：通用数据渲染——工具输出为 JSON（端点 fail-safe 解析）时按形态
    // 布局：数组→编号列表、对象→键值行、标量→文本；形态漂移不崩溃、不假结构。
    // limit：undefined＝默认截断（arr 200 / obj 160，带「…」）；null＝不截断（L3 全文）。
    function renderData(data, t, mono, limit) {
      if (data == null) return null;
      const lim = (limit === undefined) ? { arr: 200, obj: 160 } : limit;
      if (Array.isArray(data)) {
        if (!data.length) return h('div', { style: TOKEN.empty }, t.none);
        return h('ol', { style: TOKEN.list }, data.map(function (item, i) {
          return h('li', { key: i, style: TOKEN.listItem },
            (item && typeof item === 'object')
              ? cut(JSON.stringify(item), lim ? lim.arr : null)
              : String(item));
        }));
      }
      if (typeof data === 'object') {
        const rows = Object.keys(data).filter(function (k) { return data[k] != null; });
        if (!rows.length) return h('div', { style: TOKEN.empty }, t.none);
        return h('div', null, rows.map(function (k) {
          const v = data[k];
          const inner = (v && typeof v === 'object')
            ? h('code', { style: TOKEN.code }, cut(JSON.stringify(v), lim ? lim.obj : null))
            : h('span', null, String(v));
          return kvRow(k, inner, mono);
        }));
      }
      return h('div', { style: Object.assign({}, TOKEN.pre, mono ? TOKEN.preMono : {}) }, String(data));
    }

    // —— L3 单项下钻：列表项＝按钮（role/tabIndex/aria-expanded/Enter/Space），
    // 点击行内展开该项字段 kv（再点收起，各项独立状态）；不弹窗、不跳转。
    function drillSummary(item) {
      if (item == null) return '—';
      if (typeof item === 'string') return cut(item, 90);
      if (typeof item === 'number' || typeof item === 'boolean') return String(item);
      if (Array.isArray(item)) return cut(JSON.stringify(item), 90);
      if (typeof item === 'object') {
        const scalars = Object.keys(item).filter(function (k) {
          const v = item[k];
          return v != null && (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean');
        });
        if (!scalars.length) return cut(JSON.stringify(item), 90);
        const head = (scalars.indexOf('id') >= 0) ? String(item.id) : '';
        const rest = scalars.filter(function (k) { return k !== 'id'; }).slice(0, 2)
          .map(function (k) { return k + '=' + String(item[k]); });
        return cut([head].concat(rest).filter(Boolean).join(' · '), 96);
      }
      return String(item);
    }
    function DrillItem(props) {
      const [open, setOpen] = React.useState(false);
      const item = props.item;
      return h('div', { style: TOKEN.drillItem },
        h('div', {
          style: TOKEN.drillHead,
          role: 'button', tabIndex: 0, 'aria-expanded': open ? 'true' : 'false',
          onClick: function () { setOpen(!open); },
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); }
          },
        }, (open ? '▾ ' : '▸ ') + drillSummary(item)),
        open
          ? h('div', { style: TOKEN.drillBody }, renderData(item, props.t, false, null))
          : null);
    }
    function DrillList(items, t) {
      if (!Array.isArray(items) || !items.length) return h('div', { style: TOKEN.empty }, t.none);
      return h('div', null, items.map(function (item, i) {
        return h(DrillItem, { key: i, item: item, t: t });
      }));
    }

    // 通用对象体：键值行；已知键经 labelMap 白话化（普通层屏蔽原始字段名，
    // 专业层经下钻见原始形态——只加指针，不造第二真相源）；数组→DrillList
    // （对象数组）或 renderData（标量数组）；caps 限制数组展示条数并显式 Top-N 声明。
    function renderObjectBody(data, t, labelMap, skipKeys, caps) {
      if (!data || typeof data !== 'object' || Array.isArray(data)) return renderData(data, t, false);
      const keys = Object.keys(data).filter(function (k) {
        return data[k] != null && !(skipKeys && skipKeys.indexOf(k) >= 0);
      });
      if (!keys.length) return h('div', { style: TOKEN.label }, t.none);
      return h('div', null, keys.map(function (k) {
        const v = data[k];
        const label = (labelMap && labelMap[k]) || k;
        let inner;
        if (Array.isArray(v)) {
          let arr = v;
          let capped = false;
          if (caps && typeof caps[k] === 'number' && arr.length > caps[k]) {
            arr = arr.slice(0, caps[k]);
            capped = true;
          }
          if (!arr.length) {
            inner = h('div', { style: TOKEN.label }, t.none);
          } else if (arr[0] && typeof arr[0] === 'object') {
            inner = DrillList(arr, t);
          } else {
            inner = renderData(arr, t, false);
          }
          if (capped) {
            inner = h('div', null, inner,
              h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, t.topNote));
          }
        } else if (v && typeof v === 'object') {
          inner = renderData(v, t, false);
        } else {
          inner = h('span', null, String(v));
        }
        return kvRow(label, inner);
      }));
    }

    // 机器面回执（灵枢骨骼）：原始 JSON 折叠进「原始回执（机器面，未改写）」——
    // 普通层只见白话；专业层展开见原文（只加指针，不改写数据）。
    function MachineReceipt(data, t) {
      const [open, setOpen] = React.useState(false);
      let raw = '';
      try { raw = JSON.stringify(data, null, 2); } catch (e) { raw = String(data); }
      return h('div', null,
        h('div', {
          style: TOKEN.machineHead,
          role: 'button', tabIndex: 0, 'aria-expanded': open ? 'true' : 'false',
          onClick: function () { setOpen(!open); },
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); }
          },
        }, (open ? '▾ ' : '▸ ') + t.machineSurface),
        open
          ? h('pre', { style: Object.assign({}, TOKEN.pre, TOKEN.preMono, { fontSize: 11, marginTop: 4 }) }, raw)
          : null);
    }

    // gate 专项体（L2）：errors_top/warns_top 可下钻列表＋裁定时间/缓存/源哈希/提示。
    // 健康/降级态（无 arrays）：白话 kv 行——不再回落原始字段（R426 修正：旧版
    // 此处回落 renderData，把 exit_code/ok/n_err 直显上屏，经用户实证指出）。
    function renderGateBody(data, t) {
      const hasErrors = Array.isArray(data.errors_top);
      const hasWarns = Array.isArray(data.warns_top);
      if (!hasErrors && !hasWarns) {
        const rows = [];
        if (typeof data.n_err === 'number') rows.push(kvRow(t.metricErr, h('span', null, String(data.n_err))));
        if (typeof data.n_warn === 'number') rows.push(kvRow(t.metricWarn, h('span', null, String(data.n_warn))));
        if (typeof data.n_waived === 'number') rows.push(kvRow(t.metricWaived, h('span', null, String(data.n_waived))));
        if (data.verdict_at != null) rows.push(kvRow(t.verdictAt, h('span', null, fmtVerdict(data.verdict_at, data.cached, t))));
        if (typeof data.cached === 'boolean') rows.push(kvRow(t.kCached, h('span', null, data.cached ? t.cachedYes : t.cachedNo)));
        if (data.source_key != null) rows.push(kvRow(t.sourceKey, h('code', { style: TOKEN.code }, String(data.source_key))));
        if (data.hint != null) rows.push(kvRow(t.hintLabel, h('span', null, String(data.hint))));
        const parts = [];
        if (rows.length) parts.push(h('div', null, rows));
        else parts.push(h('div', { style: TOKEN.empty }, t.none));
        parts.push(MachineReceipt(data, t));
        return h('div', null, parts);
      }
      const parts = [];
      if (hasErrors && data.errors_top.length) {
        parts.push(h('div', { style: Object.assign({}, TOKEN.label, { marginTop: 2 }) }, t.errorsTop));
        parts.push(DrillList(data.errors_top, t));
        if (typeof data.n_err === 'number' && data.errors_top.length < data.n_err) {
          parts.push(h('div', { style: Object.assign({}, TOKEN.caption, { margin: '2px 0 8px' }) }, t.fullListHint));
        }
      }
      if (hasWarns && data.warns_top.length) {
        parts.push(h('div', { style: Object.assign({}, TOKEN.label, { marginTop: 2 }) }, t.warnsTop));
        parts.push(DrillList(data.warns_top, t));
        if (typeof data.n_warn === 'number' && data.warns_top.length < data.n_warn) {
          parts.push(h('div', { style: Object.assign({}, TOKEN.caption, { margin: '2px 0 8px' }) }, t.fullListHint));
        }
      }
      const meta = [];
      if (data.verdict_at != null) {
        meta.push(kvRow(t.verdictAt, h('span', null, fmtVerdict(data.verdict_at, data.cached, t))));
      }
      if (typeof data.cached === 'boolean') {
        meta.push(kvRow(t.kCached, h('span', null, data.cached ? t.cachedYes : t.cachedNo)));
      }
      if (data.source_key != null) {
        meta.push(kvRow(t.sourceKey, h('code', { style: TOKEN.code }, String(data.source_key))));
      }
      if (data.hint != null) {
        meta.push(kvRow(t.hintLabel, h('span', null, String(data.hint))));
      }
      if (meta.length) parts.push(h('div', { style: { marginTop: 8 } }, meta));
      parts.push(MachineReceipt(data, t));
      return h('div', null, parts);
    }

    // brief 专项体（L2）：available=false 如实显 reason（不假装有方向）；
    // 有数据时已知字段白话标签＋outcomes 下钻（目标并入本卡，不另立卡）。
    function renderBriefBody(data, t) {
      if (!data || typeof data !== 'object' || Array.isArray(data)) return renderData(data, t, false);
      if (data.available === false) {
        const parts = [h('div', { style: Object.assign({}, TOKEN.nowRow, { marginBottom: 4, marginTop: 0 }) },
          t.briefNoDir + (data.reason != null ? '：' + String(data.reason) : ''))];
        if (data.next != null) parts.push(kvRow(t.fNext, h('span', null, String(data.next))));
        return h('div', null, parts);
      }
      const labelMap = {
        primary_bet: t.mainBet,
        horizon: t.fHorizon,
        current_constraint: t.mainConstraint,
        judgments: t.fJudgments,
        attention: t.fAttention,
        calibration: t.fCalibration,
        maintenance_signals: t.fMaintenanceSignals,
        outcomes: t.fOutcomes,
      };
      return renderObjectBody(data, t, labelMap, ['available', 'text'], null);
    }

    // 可展开卡片（「点看得到结构」）：头部常显（chevron＋标题＋徽章），点击/回车
    // 展开体；收起态显示单行预览（首行截断），结构即点即见。
    // 迭代：open 受控于 Panel（磁贴可定位展开）；missing＝端点未供数（如实标注，
    // 不以「暂无数据」冒充工具空结果）；body＝专项体（缺省回落 renderData）。
    function SectionCard(props) {
      const t = props.t;
      const section = props.section || {};
      const open = !!props.open;
      const text = (section.text && section.text.length) ? section.text : '';
      const lines = text ? text.split('\n').filter(function (l) { return l.trim(); }) : [];
      const preview = section.error
        ? (t.sectionError + ': ' + cut(String(section.error), 80))
        : (props.missing ? cut(t.noSection, 88) : (cut(lines[0] || '', 88) || t.none));
      return h('div', { id: props.domId, key: props.title, style: TOKEN.card },
        h('div', {
          style: TOKEN.sectionHeader,
          onClick: props.onToggle,
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); props.onToggle(); }
          },
          role: 'button', tabIndex: 0, 'aria-expanded': open ? 'true' : 'false',
        },
          h('span', { style: TOKEN.chevron, 'aria-hidden': true }, open ? '▾' : '▸'),
          h('span', { style: Object.assign({}, TOKEN.label, { marginBottom: 0, flex: 1 }) }, props.title),
          props.badge
            ? h('span', {
                style: Object.assign({}, TOKEN.badge, {
                  color: props.badge.color, borderColor: props.badge.color,
                }),
              }, props.badge.text)
            : null),
        open
          ? h('div', { style: { marginTop: 8 } },
              section.error
                ? h('div', { style: TOKEN.error }, t.sectionError + ': ' + section.error)
                : props.missing
                  ? h('div', { style: TOKEN.caption }, t.noSection)
                  : h('div', null,
                      props.body != null
                        ? props.body
                        : ((section.data != null)
                            ? renderData(section.data, t, props.mono)
                            : (text
                                ? h('pre', {
                                    style: Object.assign({}, TOKEN.pre, props.mono ? TOKEN.preMono : {}, { fontSize: 11.5, opacity: 0.9 }),
                                  }, text)
                                : h('div', { style: TOKEN.empty }, t.none)))))
          : h('div', { style: TOKEN.preview }, preview));
    }

    function Panel() {
      // 卸载守卫（UX 审查 nit）：fetch 在途时组件卸载 → setState 告警；alive ref 拦截。
      const alive = React.useRef(true);
      React.useEffect(() => () => { alive.current = false; }, []);
      // locale 响应性：订阅 locale 服务（切换语言/字典注册即通知），卸载清理——
      // verification.md：验证所添资源的 disposal。服务缺失时不订阅（内联字典静态）。
      const [, bumpLocale] = React.useState(0);
      React.useEffect(() => {
        if (!LOCALE_SVC || typeof LOCALE_SVC.subscribe !== 'function') return undefined;
        let live = true;
        let unsub = null;
        try { unsub = LOCALE_SVC.subscribe(() => { if (live) bumpLocale((n) => n + 1); }); } catch (e) { /* 订阅失败不影响主流程 */ }
        return () => { live = false; if (typeof unsub === 'function') { try { unsub(); } catch (e) { /* 幂等 */ } } };
      }, []);
      const t = makeT();
      const [state, setState] = React.useState({ phase: 'loading' });

      const load = React.useCallback(async () => {
        setState({ phase: 'loading' });
        try {
          const r = await fetch('/plugins/sec-cognition/status', {
            credentials: 'same-origin',
            headers: { accept: 'application/json' },
          });
          if (!r.ok) throw new Error('HTTP ' + r.status);
          const j = await r.json();
          // UX 审查（medium）：端点外层失败是 HTTP 200 + {ok:false,error}——必须走 error 态，
          // 不得显「暂无数据」冒充就绪（违背本面板「不假绿」自身纪律）。
          if (j && j.ok === false) throw new Error(String(j.error || 'endpoint reported failure'));
          if (!alive.current) return;
          setState({ phase: 'ready', data: j });
        } catch (e) {
          if (!alive.current) return;
          setState({ phase: 'error', error: String((e && e.message) || e) });
        }
      }, []);

      React.useEffect(() => { load(); }, [load]);

      const d = state.data || {};
      const sections = d.sections || {};
      // R425 呈现层：指标条常渲染（消除布局跳变）；读数来自 gate 段 JSON 数据。
      // UX 审查（high）×2 修正（原样保留）：
      //   ① rulings_pending 返回 {total, pending, note}——数键恒得 3（假读数），
      //      改读 total 字段、回落 pending 数组长度，皆无则 null（不造假）。
      //   ② gate 返回 {error}/{raw,stderr} 形态时 data 在而 n_err 缺——健康判定
      //      须 typeof n_err === 'number'；否则徽章显「未知」（灰）、磁贴中性，不假绿。
      const gateSec = sections.gate || {};
      const gateDataRaw = (gateSec.data && typeof gateSec.data === 'object' && !Array.isArray(gateSec.data))
        ? gateSec.data : null;
      const gateReadable = !!(gateDataRaw && typeof gateDataRaw.n_err === 'number');
      const pendingData = sections.pending ? sections.pending.data : null;
      const pendingCount = (pendingData && typeof pendingData === 'object' && !Array.isArray(pendingData))
        ? (typeof pendingData.total === 'number' ? pendingData.total
          : (Array.isArray(pendingData.pending) ? pendingData.pending.length : null))
        : (Array.isArray(pendingData) ? pendingData.length : null);
      // 欠账（disposition_list）：端点供数前 sections.debts 缺席——null 不假零。
      const debtsSec = sections.debts;
      const debtsData = (debtsSec && debtsSec.data && typeof debtsSec.data === 'object' && !Array.isArray(debtsSec.data))
        ? debtsSec.data : null;
      const debtsOverdue = (debtsData && typeof debtsData.overdue === 'number') ? debtsData.overdue : null;
      // 总情（executive_brief）：L1 当下行与 brief 卡同源供给。
      const briefSec = sections.brief || {};
      const briefData = (briefSec.data && typeof briefSec.data === 'object' && !Array.isArray(briefSec.data))
        ? briefSec.data : null;
      // 任务（practice list）：端点供数前缺席——立卡待数。
      const tasksSec = sections.tasks;
      const tasksData = (tasksSec && tasksSec.data && typeof tasksSec.data === 'object' && !Array.isArray(tasksSec.data))
        ? tasksSec.data : null;

      // L2 卡展开态受控（磁贴点击→展开并定位）。
      const [openMap, setOpenMap] = React.useState({
        gate: true, debts: false, brief: false, pending: false, tasks: false,
      });
      const toggleCard = React.useCallback(function (key) {
        setOpenMap(function (m) {
          const n = Object.assign({}, m);
          n[key] = !n[key];
          return n;
        });
      }, []);
      // H2 磁贴→定位并展开对应卡（滚动定位；DOM 缺席时静默——不假动作）。
      const focusCard = React.useCallback(function (key) {
        setOpenMap(function (m) {
          const n = Object.assign({}, m);
          n[key] = true;
          return n;
        });
        setTimeout(function () {
          if (typeof document === 'undefined') return;
          const el = document.getElementById('sec-cog-card-' + key);
          if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 60);
      }, []);

      // L1 指标条（5 磁贴）：错误/警告/已豁免/待裁决/欠账逾期；升为按钮（定位展开）。
      const metrics = [
        { label: t.metricErr, value: gateReadable ? gateDataRaw.n_err : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_err > 0 ? 'err' : 'ok'), tip: t.tipErr, target: 'gate' },
        { label: t.metricWarn, value: gateReadable && typeof gateDataRaw.n_warn === 'number' ? gateDataRaw.n_warn : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_warn > 0 ? 'warn' : 'ok'), tip: t.tipWarn, target: 'gate' },
        { label: t.metricWaived, value: gateReadable && typeof gateDataRaw.n_waived === 'number' ? gateDataRaw.n_waived : null, tone: 'neutral', tip: t.tipWaived, target: 'gate' },
        { label: t.metricPending, value: pendingCount, tone: 'neutral', tip: t.tipPending, target: 'pending' },
        { label: t.metricDebts, value: debtsOverdue, tone: debtsOverdue == null ? 'neutral' : (debtsOverdue > 0 ? 'warn' : 'ok'), tip: t.tipDebts, target: 'debts' },
      ];
      const metricsRow = h('div', null,
        h('div', { style: TOKEN.metricsRow }, metrics.map(function (m, i) {
          const color = m.tone === 'err' ? 'var(--dsw-alias-state-error-primary, #c0392b)'
            : (m.tone === 'warn' ? 'var(--dsw-alias-state-warn-primary, #bf8700)'
              : 'var(--dsw-alias-label-primary, inherit)');
          return h('div', {
            key: i,
            style: Object.assign({}, TOKEN.metricTile, TOKEN.tileBtn),
            role: 'button', tabIndex: 0, 'aria-label': m.label, title: m.tip,
            onClick: function () { focusCard(m.target); },
            onKeyDown: function (e) {
              if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); focusCard(m.target); }
            },
          },
            h('div', { style: Object.assign({}, TOKEN.metricNum, { color: color }) },
              (m.value == null) ? '—' : String(m.value)),
            h('div', { style: TOKEN.metricLabel }, m.label));
        })),
        gateReadable
          ? (gateDataRaw.verdict_at
              ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) },
                  t.verdictAt + ' ' + fmtVerdict(gateDataRaw.verdict_at, gateDataRaw.cached, t))
              : null)
          : h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, t.metricUnavailable));

      // L1 当下行：主攻·主约束（brief 供给）；available=false 显 reason——不假装有方向；
      // brief 段缺席（端点未供数）整行隐去。
      let nowRow = null;
      if (briefData) {
        if (briefData.available === false) {
          nowRow = h('div', {
            style: Object.assign({}, TOKEN.nowRow, { color: 'var(--dsw-alias-label-tertiary, gray)' }),
          }, t.briefNoDir + (briefData.reason != null ? '：' + String(briefData.reason) : ''));
        } else {
          const bet = (briefData.primary_bet != null) ? String(briefData.primary_bet) : '';
          const con = (briefData.current_constraint != null) ? String(briefData.current_constraint) : '';
          if (bet || con) {
            nowRow = h('div', { style: TOKEN.nowRow },
              (bet ? t.mainBet + '：' + bet : '')
              + ((bet && con) ? ' · ' : '')
              + (con ? t.mainConstraint + '：' + con : ''));
          }
        }
      }

      const gateBadge = !gateDataRaw
        ? null
        : (!gateReadable
          ? { text: t.badgeUnknown, color: 'var(--dsw-alias-label-tertiary, gray)' }
          : (gateDataRaw.n_err > 0
            ? { text: t.badgeErr, color: 'var(--dsw-alias-state-error-primary, #c0392b)' }
            : (typeof gateDataRaw.n_warn === 'number' && gateDataRaw.n_warn > 0
              ? { text: t.badgeWarn, color: 'var(--dsw-alias-state-warn-primary, #bf8700)' }
              : { text: t.badgeOk, color: 'var(--dsw-alias-state-success-primary, #2da44e)' })));

      // 分区注册表（唯一的结构性重构：数组驱动卡片栈——新卡＝数组加项，DOM 形态不变）。
      // 序＝注意力优先级：A 健康（坏消息先见）→ B 方向 → C 队列 → D 台账（备查）。
      // optional＝二期台账组：先立组位，端点供数才出现（VOI：不改变行动的空卡不占注意力）。
      const registry = [
        { key: 'gate', title: t.gate, mono: true },
        { key: 'debts', title: t.debts, mono: false },
        { key: 'brief', title: t.brief, mono: false },
        { key: 'pending', title: t.pending, mono: true },
        { key: 'tasks', title: t.tasks, mono: false },
        { key: 'criteria', title: t.criteria, mono: false, optional: true },
        { key: 'jr', title: t.jr, mono: false, optional: true },
        { key: 'harvest', title: t.harvest, mono: false, optional: true },
      ];
      const debtLabels = {
        total: t.kTotal, by_class: t.dByClass, today: t.todayLabel,
        overdue: t.dOverdue, matched: t.matchedLabel, entries: t.dEntries,
      };
      const pendingLabels = { total: t.kTotal, pending: t.pendingQueue, note: t.noteLabel };
      const taskLabels = {
        n: t.tCount, counts: t.tCounts, closed_with_learning: t.tClosedLearning,
        external_acceptance: t.tExternalAcceptance, assistant_acceptance: t.tAssistantAcceptance,
        reused_decisions: t.tReused, items: t.tItems,
      };
      const cardBodies = {
        gate: gateReadable ? renderGateBody(gateDataRaw, t) : null,
        brief: briefData ? renderBriefBody(briefData, t) : null,
        pending: (pendingData && typeof pendingData === 'object')
          ? renderObjectBody(pendingData, t, pendingLabels, ['ok'], null) : null,
        debts: debtsData ? renderObjectBody(debtsData, t, debtLabels, ['ok'], { entries: 8 }) : null,
        tasks: tasksData ? renderObjectBody(tasksData, t, taskLabels, ['ok'], { items: 10 }) : null,
      };

      const header = h('div', {
        style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
      },
        h('div', { style: { fontSize: 16, fontWeight: 600, color: 'var(--dsw-alias-label-primary, inherit)' } }, t.title),
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8 } },
          // 通道点（bridgeReady）：通道健康与状态健康分离呈现——端点是通道不是认知分区。
          (typeof d.bridgeReady === 'boolean')
            ? h('span', {
                style: Object.assign({}, TOKEN.dot, {
                  background: d.bridgeReady
                    ? 'var(--dsw-alias-state-success-primary, #2da44e)'
                    : 'var(--dsw-alias-state-warn-primary, #bf8700)',
                }),
                role: 'img',
                'aria-label': d.bridgeReady ? t.channelOk : t.channelBad,
                title: d.bridgeReady ? t.channelOk : t.channelBad,
              })
            : null,
          h('span', { style: TOKEN.caption },
            t.rootLabel + ': ' + (d.root || t.rootNone)
            // UX 审查（medium）：展示数据时间戳——陈旧时用户可见、可主动刷新，不误读旧况为当下。
            // 量纲修正：UTC ISO 本地时区化＋相对时间（消除时区误读）。
            + (d.at ? ' · ' + t.dataAt + ' ' + fmtStamp(d.at, t) : '')),
          h('button', {
            type: 'button',
            // UX 审查（low）：loading 期禁用，防快速连点并发 fetch 竞态（旧响应后到覆盖新响应）。
            disabled: state.phase === 'loading',
            style: Object.assign({}, TOKEN.button, state.phase === 'loading' ? { opacity: 0.5, cursor: 'default' } : {}),
            onClick: () => { load(); },
          }, t.refresh)));

      // R426 灵枢骨骼：hero 副题行（标题区节奏——借骨不借结论）。
      const heroLine = h('div', { style: TOKEN.heroSub }, t.heroSub);

      const guide = h('div', { style: TOKEN.card },
        h('div', { style: TOKEN.label }, t.guideTitle),
        h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6 }) }, t.guideSay),
        Array.isArray(d.tools) && d.tools.length
          ? h('div', { style: { marginTop: 8 } },
              h('div', { style: Object.assign({}, TOKEN.label, { marginBottom: 4 }) }, t.guideTools),
              h('div', null, d.tools.map(function (name, i) {
                return h('span', { key: i, style: TOKEN.chip }, name);
              })))
          : null);

      let body;
      if (state.phase === 'loading') {
        body = h('div', { style: Object.assign({}, TOKEN.pre, { color: 'var(--dsw-alias-label-secondary, inherit)' }) }, t.loading);
      } else if (state.phase === 'error') {
        body = h('div', { style: TOKEN.card },
          h('div', { style: Object.assign({}, TOKEN.error, { marginBottom: 6, fontWeight: 600 }) }, t.errTitle),
          h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6 }) }, t.errHint),
          h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, String(state.error || '')),
          h('div', { style: { marginTop: 10 } },
            h('button', { type: 'button', style: TOKEN.button, onClick: function () { load(); } }, t.retry)));
      } else {
        body = h(React.Fragment, null,
          metricsRow,
          nowRow,
          registry.map(function (c) {
            if (c.optional && sections[c.key] == null) return null;
            const sec = sections[c.key];
            const badge = (c.key === 'gate')
              ? gateBadge
              : ((c.key === 'debts' && debtsOverdue != null && debtsOverdue > 0)
                ? { text: t.badgeOverdue, color: 'var(--dsw-alias-state-warn-primary, #bf8700)' }
                : null);
            return h(SectionCard, {
              key: c.key,
              t: t,
              title: c.title,
              section: sec || {},
              mono: !!c.mono,
              badge: badge,
              domId: 'sec-cog-card-' + c.key,
              open: !!openMap[c.key],
              onToggle: function () { toggleCard(c.key); },
              missing: (sec == null),
              body: (cardBodies[c.key] != null) ? cardBodies[c.key] : null,
            });
          }));
      }

      return h('div', {
        style: {
          padding: 16, maxWidth: 880, margin: '0 auto',
          display: 'flex', flexDirection: 'column', gap: 12,
          color: 'var(--dsw-alias-label-primary, inherit)',
        },
      }, header, heroLine, body, guide);
    }

    return {
      inject: ['slots'],
      apply(ctx) {
        // locale 字典注册（可选服务，fail-safe）：registerAll 一次注册 zh/en；
        // 旧宿主无 registerAll 时退回逐键 register；全失败 → LOCALE_SVC 保持 null → 内联字典。
        try {
          const svc = (ctx && typeof ctx.get === 'function') ? ctx.get('locale') : (ctx && ctx.locale);
          if (svc && typeof svc.registerAll === 'function') {
            svc.registerAll({ [NS]: { zh: I18N.zh, en: I18N.en } });
            LOCALE_SVC = svc;
          } else if (svc && typeof svc.register === 'function') {
            svc.register(NS, 'zh', I18N.zh);
            svc.register(NS, 'en', I18N.en);
            LOCALE_SVC = svc;
          }
        } catch (e) { LOCALE_SVC = null; /* 注册失败 → 内联字典 */ }
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
          name: 'sidebar.panellist', id: 'sec-cognition', order: 30,
          // thunk label（槽位契约：string | (() => string)）：宿主每次投影重读——
          // locale 切换自动刷新侧栏入口，无需重注册（官方 thunk 语义）。
          label: () => makeT().label,
        }, Icon));
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main', key: 'sec-cognition',
        }, Panel));
      },
    };
  },
});
