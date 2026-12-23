// 软件工程认知 · 工作台（R425）— Client 面（最小可视化，不追求大而全）。
// 形态参照灵枢工作台（知识参考，非复制）：sidebar.panellist 入口 + main 面板。
// 数据通道：宿主 webServer 命名路由 /plugins/sec-cognition/status——与 agent
// 工具共用同一 McpBridge（"一个操作，两个调用者"，dsh-doc user-actions）。
// 纪律：
//   - 工厂无副作用；组件用主题令牌（--dsw-alias-*），不 import 任何 Host Client 包。
//   - 可见文本经 Client locale 服务（secCognition 命名空间），内联字典兜底；Icon 消费 size prop。
//   - 数据不可用时呈现「怎么用」引导，不装懂、不假绿（fail-closed 同源纪律）。
//   - 只读呈现：不写状态、不替代门禁裁决。
//   - 呈现层（R425）：指标条＋可展开卡片＋排版层级；结构化数据 fail-safe（无 data 回落纯文本）。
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
        gate: '健康 · 门禁',
        brief: '当下 · 一屏总情',
        pending: '待办 · 待裁决',
        sectionError: '本段读取失败',
        none: '暂无数据',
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
        metricErr: '错误',
        metricWarn: '警告',
        metricWaived: '已豁免',
        metricPending: '待裁决',
        metricUnavailable: '门禁读数不可用——详见下方卡片',
        verdictAt: '裁定时间',
      },
      en: {
        label: 'Cognition',
        title: 'Software Engineering Cognition · Workbench',
        loading: 'Reading status…',
        refresh: 'Refresh',
        rootLabel: 'State root',
        rootNone: 'Undetermined — use a tool in a session first, or set root in plugin config',
        dataAt: 'data at',
        gate: 'Health · Gate',
        brief: 'Now · One-screen brief',
        pending: 'Todo · Pending rulings',
        sectionError: 'This section failed to load',
        none: 'No data',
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
        metricErr: 'Errors',
        metricWarn: 'Warnings',
        metricWaived: 'Waived',
        metricPending: 'Pending',
        metricUnavailable: 'Gate readings unavailable — see cards below',
        verdictAt: 'verdict at',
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
        borderRadius: 8,
        padding: '10px 12px',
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
        flex: '1 1 90px', minWidth: 84, padding: '10px 12px',
        background: 'var(--dsw-alias-card-fill, transparent)',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
        borderRadius: 8,
      },
      metricNum: { fontSize: 22, fontWeight: 700, lineHeight: 1.15 },
      metricLabel: {
        fontSize: 11, fontWeight: 600, marginTop: 4, letterSpacing: 0.3,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      list: { margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 },
      listItem: { marginBottom: 4, wordBreak: 'break-word' },
      kvRow: { display: 'flex', gap: 10, fontSize: 12.5, lineHeight: 1.55, marginBottom: 4 },
      kvKey: {
        color: 'var(--dsw-alias-label-tertiary, gray)', minWidth: 72, flexShrink: 0,
        fontFamily: 'ui-monospace, Consolas, monospace', fontSize: 11.5,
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

    // R425 呈现层：通用数据渲染——工具输出为 JSON（端点 fail-safe 解析）时按形态
    // 布局：数组→编号列表、对象→键值行、标量→文本；形态漂移不崩溃、不假结构。
    function renderData(data, t, mono) {
      if (data == null) return null;
      if (Array.isArray(data)) {
        if (!data.length) return h('div', { style: TOKEN.label }, t.none);
        return h('ol', { style: TOKEN.list }, data.map(function (item, i) {
          return h('li', { key: i, style: TOKEN.listItem },
            (item && typeof item === 'object') ? JSON.stringify(item).slice(0, 200) : String(item));
        }));
      }
      if (typeof data === 'object') {
        const rows = Object.keys(data).filter(function (k) { return data[k] != null; });
        if (!rows.length) return h('div', { style: TOKEN.label }, t.none);
        return h('div', null, rows.map(function (k) {
          const v = data[k];
          const inner = (v && typeof v === 'object')
            ? h('code', { style: TOKEN.code }, JSON.stringify(v).slice(0, 160))
            : h('span', null, String(v));
          return h('div', { key: k, style: TOKEN.kvRow },
            h('span', { style: TOKEN.kvKey }, k),
            h('span', { style: Object.assign({}, TOKEN.kvVal, mono ? TOKEN.preMono : {}) }, inner));
        }));
      }
      return h('div', { style: Object.assign({}, TOKEN.pre, mono ? TOKEN.preMono : {}) }, String(data));
    }

    // 可展开卡片（「点看得到结构」）：头部常显（chevron＋标题＋徽章），点击/回车
    // 展开体；收起态显示单行预览（首行截断），结构即点即见。
    function SectionCard(props) {
      const t = props.t;
      const section = props.section || {};
      const [open, setOpen] = React.useState(!!props.defaultOpen);
      const text = (section.text && section.text.length) ? section.text : '';
      const lines = text ? text.split('\n').filter(function (l) { return l.trim(); }) : [];
      const preview = section.error
        ? (t.sectionError + ': ' + String(section.error).slice(0, 80))
        : ((lines[0] || '').slice(0, 88) || t.none);
      const rawStyle = Object.assign({}, TOKEN.pre, props.mono ? TOKEN.preMono : {}, {
        marginTop: (section.data != null) ? 8 : 0, fontSize: 11.5, opacity: 0.9,
      });
      return h('div', { key: props.title, style: TOKEN.card },
        h('div', {
          style: TOKEN.sectionHeader,
          onClick: function () { setOpen(!open); },
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); }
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
                : h('div', null,
                    renderData(section.data, t, props.mono),
                    text
                      ? h('pre', { style: rawStyle }, text)
                      : ((section.data == null) ? h('div', { style: TOKEN.label }, t.none) : null)))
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
      // UX 审查（high）×2 修正：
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
      const metrics = [
        { label: t.metricErr, value: gateReadable ? gateDataRaw.n_err : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_err > 0 ? 'err' : 'ok') },
        { label: t.metricWarn, value: gateReadable && typeof gateDataRaw.n_warn === 'number' ? gateDataRaw.n_warn : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_warn > 0 ? 'warn' : 'ok') },
        { label: t.metricWaived, value: gateReadable && typeof gateDataRaw.n_waived === 'number' ? gateDataRaw.n_waived : null, tone: 'neutral' },
        { label: t.metricPending, value: pendingCount, tone: 'neutral' },
      ];
      const metricsRow = h('div', null,
        h('div', { style: TOKEN.metricsRow }, metrics.map(function (m, i) {
          const color = m.tone === 'err' ? 'var(--dsw-alias-state-error-primary, #c0392b)'
            : (m.tone === 'warn' ? 'var(--dsw-alias-state-warn-primary, #bf8700)'
              : 'var(--dsw-alias-label-primary, inherit)');
          return h('div', { key: i, style: TOKEN.metricTile },
            h('div', { style: Object.assign({}, TOKEN.metricNum, { color: color }) },
              (m.value == null) ? '—' : String(m.value)),
            h('div', { style: TOKEN.metricLabel }, m.label));
        })),
        gateReadable
          ? (gateDataRaw.verdict_at
              ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, t.verdictAt + ' ' + String(gateDataRaw.verdict_at))
              : null)
          : h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, t.metricUnavailable));
      const gateBadge = !gateDataRaw
        ? null
        : (!gateReadable
          ? { text: t.badgeUnknown, color: 'var(--dsw-alias-label-tertiary, gray)' }
          : (gateDataRaw.n_err > 0
            ? { text: t.badgeErr, color: 'var(--dsw-alias-state-error-primary, #c0392b)' }
            : (typeof gateDataRaw.n_warn === 'number' && gateDataRaw.n_warn > 0
              ? { text: t.badgeWarn, color: 'var(--dsw-alias-state-warn-primary, #bf8700)' }
              : { text: t.badgeOk, color: 'var(--dsw-alias-state-success-primary, #2da44e)' })));

      const header = h('div', {
        style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
      },
        h('div', { style: { fontSize: 16, fontWeight: 600, color: 'var(--dsw-alias-label-primary, inherit)' } }, t.title),
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8 } },
          h('span', { style: TOKEN.caption },
            t.rootLabel + ': ' + (d.root || t.rootNone)
            // UX 审查（medium）：展示数据时间戳——陈旧时用户可见、可主动刷新，不误读旧况为当下。
            + (d.at ? ' · ' + t.dataAt + ' ' + String(d.at) : '')),
          h('button', {
            type: 'button',
            // UX 审查（low）：loading 期禁用，防快速连点并发 fetch 竞态（旧响应后到覆盖新响应）。
            disabled: state.phase === 'loading',
            style: Object.assign({}, TOKEN.button, state.phase === 'loading' ? { opacity: 0.5, cursor: 'default' } : {}),
            onClick: () => { load(); },
          }, t.refresh)));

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
          h(SectionCard, { t: t, title: t.gate, section: sections.gate, mono: true, badge: gateBadge, defaultOpen: true }),
          h(SectionCard, { t: t, title: t.brief, section: sections.brief }),
          h(SectionCard, { t: t, title: t.pending, section: sections.pending, mono: true }));
      }

      return h('div', {
        style: {
          padding: 16, maxWidth: 880, margin: '0 auto',
          display: 'flex', flexDirection: 'column', gap: 12,
          color: 'var(--dsw-alias-label-primary, inherit)',
        },
      }, header, body, guide);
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
