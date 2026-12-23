// 软件工程认知 · 工作台（R425）— Client 面（最小可视化，不追求大而全）。
// 形态参照灵枢工作台（知识参考，非复制）：sidebar.panellist 入口 + main 面板。
// 数据通道：宿主 webServer 命名路由 /plugins/sec-cognition/status——与 agent
// 工具共用同一 McpBridge（"一个操作，两个调用者"，dsh-doc user-actions）。
// 纪律：
//   - 工厂无副作用；组件用主题令牌（--dsw-alias-*），不 import 任何 Host Client 包。
//   - 可见文本经 Client locale 服务（secCognition 命名空间），内联字典兜底；Icon 消费 size prop。
//   - 数据不可用时呈现「怎么用」引导，不装懂、不假绿（fail-closed 同源纪律）。
//   - 只读呈现：不写状态、不替代门禁裁决。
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
    const makeT = () => {
      if (LOCALE_SVC) {
        try {
          const tr = LOCALE_SVC.bind(NS);
          const probe = tr('title');
          if (typeof probe === 'string' && probe && probe !== 'title') {
            return (key) => {
              try {
                const v = tr(key);
                if (typeof v === 'string' && v && v !== key) return v;
              } catch (e) { /* 单键解析失败回落内联 */ }
              return I18N[lang][key] || key;
            };
          }
        } catch (e) { /* 服务异常回落内联 */ }
      }
      return (key) => I18N[lang][key] || key;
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

    function SectionCard(props) {
      const t = props.t;
      const section = props.section || {};
      return h('div', { key: props.title, style: TOKEN.card },
        h('div', { style: TOKEN.label }, props.title),
        section.error
          ? h('div', { style: TOKEN.error }, t.sectionError + ': ' + section.error)
          : h('pre', Object.assign({ style: TOKEN.pre }, props.mono ? { style: Object.assign({}, TOKEN.pre, TOKEN.preMono) } : null),
            (section.text && section.text.length) ? section.text : t.none));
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

      const header = h('div', {
        style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
      },
        h('div', { style: { fontSize: 15, fontWeight: 600, color: 'var(--dsw-alias-label-primary, inherit)' } }, t.title),
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8 } },
          h('span', { style: TOKEN.caption },
            t.rootLabel + ': ' + (d.root || t.rootNone)
            // UX 审查（medium）：展示数据时间戳——陈旧时用户可见、可主动刷新，不误读旧况为当下。
            + (d.at ? ' · ' + t.dataAt + ' ' + String(d.at) : '')),
          h('button', {
            type: 'button', style: TOKEN.button, onClick: () => { load(); },
          }, t.refresh)));

      const guide = h('div', { style: TOKEN.card },
        h('div', { style: TOKEN.label }, t.guideTitle),
        h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12 }) }, t.guideSay),
        Array.isArray(d.tools) && d.tools.length
          ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, t.guideTools + d.tools.join(', '))
          : null);

      let body;
      if (state.phase === 'loading') {
        body = h('div', { style: Object.assign({}, TOKEN.pre, { color: 'var(--dsw-alias-label-secondary, inherit)' }) }, t.loading);
      } else if (state.phase === 'error') {
        body = h('div', { style: TOKEN.card },
          h('div', { style: Object.assign({}, TOKEN.error, { marginBottom: 6, fontWeight: 600 }) }, t.errTitle),
          h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12 }) }, t.errHint),
          h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, state.error));
      } else {
        body = h(React.Fragment, null,
          h(SectionCard, { t: t, title: t.gate, section: sections.gate, mono: true }),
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
          label: () => makeT()('label'),
        }, Icon));
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main', key: 'sec-cognition',
        }, Panel));
      },
    };
  },
});
