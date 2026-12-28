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
// 工作台重构（本次）：恒定框架＋stale-while-revalidate——框架恒在（侧栏/头部/指标条），
//   主区只换内容体；刷新不清屏（reloading 在途位保旧数据；staleError＝刷新失败留旧数据＋横幅）；
//   首载骨架屏（shimmer）替代单行文字；新增三视图：认知网络/固化结构/能力·工具。
// R488 设计收敛：9 视图→6 视图（闭环/方向/实践/认知/治理/能力）；锚点＝archive/工作台前端设计收敛_v1.md。
// R489 神经深挖·形式承直觉：内容形式天然携带其量纲激起的交互（图→点节点查看、指标→拆解来源）；
//   神经须闭环（drill-in 可 drill-out），源数据缺则诚实不显。HubNodeItem＝关系巡迹神经第一实例。
window.__ModuleLoader__.load({
  id: '@coco_water/dsh-plugin',
  factory(require) {
    const React = require('react');
    const h = React.createElement;
    // R491e 长列表分页＋检索：条目超 pageSize 默认收首页，顶部检索框（大小写不敏感
    // 子串·整条 JSON 匹配）＋底部展开/收起。须以 h(LongList, …) 组件引用：含 hooks，
    // 需独立挂载态，不得直接函数调用（否则 hooks 挂到父组件）。
    function LongList(props) {
      const items = Array.isArray(props.items) ? props.items : [];
      const pageSize = props.pageSize || 8;
      const [open, setOpen] = React.useState(false);
      const [q, setQ] = React.useState('');
      const needle = String(q || '').trim().toLowerCase();
      const searching = needle !== '';
      let list = items;
      if (searching) {
        list = items.filter(function (it) {
          try { return JSON.stringify(it).toLowerCase().indexOf(needle) >= 0; }
          catch (e) { return String(it).toLowerCase().indexOf(needle) >= 0; }
        });
      }
      const shown = (searching || open) ? list : list.slice(0, pageSize);
      const footStyle = { display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 };
      const metaStyle = { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)' };
      return h('div', null,
        items.length > pageSize ? h('input', {
          value: q, placeholder: props.searchPh || 'search…',
          onChange: function (e) { setQ(e.target.value); },
          'aria-label': props.searchPh || 'search',
          style: { width: '100%', boxSizing: 'border-box', margin: '2px 0 6px', padding: '3px 8px', fontSize: 11.5, borderRadius: 6, border: '1px solid var(--dsw-alias-border-primary, rgba(128,128,128,0.35))', background: 'transparent', color: 'inherit', outline: 'none' },
        }) : null,
        props.renderList(shown),
        items.length > pageSize ? h('div', { key: 'ft', style: footStyle },
          h('button', {
            onClick: function () { setOpen(!open); },
            style: { fontSize: 11, cursor: 'pointer', border: 'none', background: 'transparent', color: 'var(--dsw-alias-accent, #0a84ff)', padding: 0 },
          }, open ? (props.collapseTxt || 'collapse') : ((props.expandTxt || 'expand all') + ' (' + items.length + ')')),
          h('span', { key: 'mt', style: metaStyle }, searching
            ? ((props.hitTxt || 'hit') + ' ' + list.length + '/' + items.length)
            : ((props.showingTxt || 'showing') + ' ' + shown.length + '/' + items.length))
        ) : null);
    }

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
        consumption: '消费 · 真实落地',
        candidates: '复用候选 · 消费契机',
        candCurrentRound: '当前轮次',
        candAccumulate: '累积·待消费',
        candGeneralize: '泛化·待提炼',
        candDormant: '休眠存量',
        candRounds: '轮',
        criteria: '判据 · 清单',
        jr: '联审 · 最近',
        harvest: '认知队列',
        sectionError: '本段读取失败',
        none: '这里还没有记录。',
        noSection: '端点暂未供数——可在对话里用对应工具查询。',
        guideTools: '工具面：',
        errTitle: '数据通道不可用',
        errHint: '工作台经宿主 webServer 端点只读读数。通道不可用时不装懂——你可以直接在对话中使用工具（说法见下）。',
        errDiag404: '404——端点未注册：插件未加载、DSH 版本过旧，或请求未经过宿主 webServer（如远程中继未转发 /plugins/*）。',
        errDiag401: '401/403——鉴权或权限不足：请以已登录的会话访问宿主 webServer。',
        errDiag5xx: '5xx——宿主侧错误：请查看 DSH 日志；工作台只读、不写入。',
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
        unitItem: '项',
        unitEntry: '条',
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
        noDirWelcome: '第一步：建立你批准的方向契约',
        noDirGuide: '总情简报是你批准的方向契约的派生投影——方向与授权始终由你主掌，脚本不可代填，这是插件的治理底线而非故障。批准方向后，按下方命令生成简报收据，工作台即有数据。',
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
        // R430 富导航：分区导航 aria-label（zh/en 对称，键序与 en 一致）。
        navLabel: '分区导航',
        // R432 灵枢外壳：brand 副题＋sidebar nav caption（zh/en 对称，键序与 en 一致）。
        brandSub: '认知工作台',
        navCaption: '工作空间',
        // R435 闭环重组：五视图标签＋策展定位句＋螺旋总览文案（zh/en 对称，键序与 en 一致）。
        viewSpiral: '螺旋',
        viewPractice: '实践',
        viewCognition: '认知',
        viewGovernance: '治理',
        viewDirection: '方向',
        viewTaglineSpiral: '问渠——真闭环七站生长认知，靠回流闭合；果实挂于四层投影骨架。',
        viewTaglinePractice: '螺旋源头——真实任务流入处；验收即认知回流的入口。',
        viewTaglineCognition: '认知网络与实质——拓扑结构＋学到什么：洞见、教训、五类账与收割队列。',
        viewTaglineGovernance: '螺旋压舱石——内环是否健全：门禁、判据、欠账、联审。',
        viewTaglineDirection: '螺旋方向盘——外环舵：主攻、主约束、待裁定、预测。',
        spiralValueRing: '价值环 · 源头活水',
        spiralGovRing: '治理环 · 压舱石',
        spiralRefine: '提炼',
        spiralFeedback: '回流',
        spiralErrWarn: '错/警',
        spiralOverdue: '逾期',
        spiralCanal: '外环未闭合——真实实践薄，源头活水不足；内环活跃——门禁健全。闭合靠回流，不靠自觉。',
        // R435 认知提炼层卡题（zh/en 对称，键序与 en 一致）。
        insightCards: '洞见',
        lessonCards: '教训',
        insightStatsTitle: '洞见解剖',
        // R436 真闭环螺旋＋认知骨架与果实（zh/en 对称，键序与 en 一致）。
        loopTitle: '真闭环 · 认知生长引擎',
        stageFourStep: '四步闭环',
        stageFiveClass: '五类生长',
        stageVerify: '验证',
        stageSelfAware: '自感知',
        fourStepDesc: '层归因',
        backboneTitle: '骨架 · 四层投影',
        layerMechMap: '语义检索层',
        layerTopology: '治理拓扑层',
        layerLattice: '抽象关系层',
        layerCogGraph: '认知关系层',
        absTitle: '提炼深度 · 观察层次',
        absFruit: '实例果实',
        absCognition: '认知条目',
        absCriterion: '判据',
        absFamily: '机制族',
        absMother: '母规则',
        absMotherNote: '最根本原则 · 抽象前沿',
        absFamLabel: '机制族 · 机制层粒度',
        absLatLabel: '格阵观察层次',
        absInstance: '实例',
        absMech: '机理',
        unitsFamilies: '族',
        unitsSlots: '槽',
        unitsNodes: '节点',
        unitsEdges: '边',

        listSearchPh: '检索…',
        listExpand: '展开全部',
        listCollapse: '收起',
        listShowing: '显示',
        listHit: '命中',
        reconLanded: '落地率',
        reconBearing: '承重族',
        reconConnect: '连通',
        cogMapTitle: '认知骨架与果实',
        growthTitle: '五类生长 · N/M/D/C/R',
        gN: '新增',
        gM: '归并',
        gD: '消融',
        gC: '修正',
        gR: '失败回流',
        familyTitle: '分族横档 · 宽∝计数',
        bearingMark: '承重',
        landedMark: '落地',
        timeTitle: '时间带 · 现在/近期/历史',
        timeNow: '现在 7d',
        timeRecent: '近期 30d',
        timeHistory: '历史',
        roundAxis: '轮次轴',
        granTitle: '粒度与量纲',
        granBuckets: '粒度 · 字',
        dimForm: '形态',
        dimLocus: '落点',
        dimLandRate: '落地率',
        // R437 果实实感样本（zh/en 对称，键序与 en 一致）。
        samplesTitle: '果实实感 · 提炼与生长',
        samplesFruitsLabel: '提炼 · 落地果实',
        samplesGrowthLabel: '生长 · 近期台账',
        // R439 全面呈现：关系网络/骨架深层/果实状态/源与时间跨度（zh/en 对称，键序与 en 一致）。
        netTitle: '关系网络 · 节点与边',
        netKindsLabel: '节点种类 · 宽∝计数',
        netEdgesLabel: '边类型 · 宽∝计数',
        netConnectLabel: '连通性',
        netComponents: '连通分量',
        netIsolated: '孤立节点',
        netKeyNodesLabel: '关键节点 · 枢纽',
        netAssocDeg: '关联',
        netAssocNone: '无邻接条目 · 孤立 hub 或端点未供 assoc',
        netAssocMorePre: '…及其余 ',
        netAssocMorePost: ' 条关联未显（端点截断 · 源可复算）',
        netJumpTo: '横跳至 ',
        skelTitle: '骨架深层 · 层次与承重',
        skelLayersLabel: '四层骨架',
        skelCellsLabel: '顶格 · 判据角色',
        skelMechRoleLabel: '机制角色',
        roleInfra: '基础设施',
        roleMember: '机制族成员',
        skelMethodsLabel: '方法',
        skelFamiliesLabel: '机制族',
        statusTitle: '果实状态 · 分布',
        statusBaseline: '基线',
        statusLanded: '落地',
        statusOpen: '开放',
        statusRetired: '退役',
        statusWaived: '豁免',
        srcTitle: '源与时间跨度',
        srcHarvest: '收割果实',
        srcTopology: '治理拓扑',
        srcGraph: '认知图',
        srcCriteria: '判据',
        timeRounds: '轮次',
        timeLandedRange: '落地时间跨度',
        // —— R429 IA（L0 动作聚合带）：3 键（zh/en 对称，键序与 en 一致）
        actionBand: '{n} 项待处理',
        allClear: '一切正常 · 无待处理',
        bandPartial: '暂无待处理 · 部分读数不可用',
        // R429 侧栏徽标：语言中性标点，zh/en 同值（规格 §4）——键序与 en 一致（紧随 bandPartial）
        badgeSuffix: ' ({n})',
        // —— R428 A线（条目解析规格 §4）：人读条目 22 键（zh/en 对称，键序与 en 一致）
        itemArrayN: '数组 · {n} 条',
        itemObjectN: '对象 · {n} 字段',
        itemEmpty: '（空）',
        fVersion: '版本',
        mId: '编号',
        mStatus: '状态',
        mOwner: '负责',
        mDue: '到期',
        mClass: '分档',
        mProject: '项目',
        mDecideBy: '裁定人',
        mExpires: '失效',
        mCls: '类别',
        mCell: '格位',
        mMechRole: '归属',
        mObj: '对象',
        mWhy: '理由',
        mMatch: '命中',
        mEvidence: '证据',
        mEvents: '事件流',
        mAcceptance: '验收标准',
        mBody: '原文',
        // —— R428 B线（工具指南规格 §6）：组 eyebrow 6＋工具介绍 11＋示例说法 11＋卡导览 8＋回落 1
        guideGroupHealth: '健康',
        guideGroupDirection: '方向',
        guideGroupQueue: '队列',
        guideGroupLedger: '台账',
        guideGroupPractice: '实践',
        guideGroupMeta: '元 · 机制自身',
        guideIntroGate: '一键体检：错误、警告一目了然',
        guideIntroBrief: '一屏看清当下主攻与主要约束',
        guideIntroRoute: '给处境打信号，得守断探用炼建议',
        guideIntroHarvestStatus: '看认知队列：多少待落位、待裁定',
        guideIntroHarvestPromote: '把外源收获并入主队列，先演后并',
        guideIntroCriteria: '查判据清单：名字、格位、作用域',
        guideIntroDisposition: '查欠账处置册：谁欠、何时到期',
        guideIntroRulings: '列待你裁决的事：理由与期限',
        guideIntroJr: '读最近联审：决策差异与收敛判定',
        guideIntroPractice: '登记真实任务，交付、验收、回流',
        guideIntroSelftest: '自检判据本身还抓不抓得住缺陷',
        guideUseGate: '「体检」「跑门禁」',
        guideUseBrief: '「总情」「简报」「现在主攻什么」',
        guideUseRoute: '「这任务该守还是该断」「帮我判个域」',
        guideUseHarvestStatus: '「队列现状」「认知队列」',
        guideUseHarvestPromote: '「收获晋升」「把外源认知并进来」',
        guideUseCriteria: '「判据清单」「有哪些判据」',
        guideUseDisposition: '「欠账」「处置册」「逾期的欠账」',
        guideUseRulings: '「待裁决」「有什么要我定」',
        guideUseJr: '「复盘」「最近联审」',
        guideUsePractice: '「登记任务」「做完验收」',
        guideUseSelftest: '「自检」「判据还灵不灵」',
        cardGuideGate: '门禁体检结果：错误、警告与豁免；交付或收口前先看',
        cardGuideDebts: '欠账处置册：谁欠、到期没有；定期清账时看',
        cardGuideBrief: '当下主攻与主约束；开工或换向前先看',
        cardGuidePending: '待你裁决的事项与期限；被打断或收口时看',
        cardGuideTasks: '实践任务的闭环进度；验收或复盘时看',
        cardGuideConsumption: '真实消费的登记状态（已捕获条数＋最近几笔＋按认知分布）；消费是认知落地的证据，不是认知文本',
        cardGuideCandidates: '复用候选三档显影（累积/泛化/休眠）——该消费什么的直接答案；消费是认知落地的正门，入队≠消费',
        cardGuideCriteria: '已登记判据清单；定规则、查射程时看',
        cardGuideJr: '最近联审的决策差异与收敛；复盘时看',
        cardGuideHarvest: '认知队列待落位情况；收获之后看',
        guideOtherEyebrow: '其他（未分组）',
        viewLoops: '闭环总览',
        viewTaglineLoops: '问渠——骨架为底，十三环靠回流闭合成真闭环；上栏者已上面板可下钻，未上栏者载体存于仓库。',
        loopsSkeletonTitle: '骨架 · 恒久抽象阶梯',
        loopsDashTitle: '闭环仪表盘 · 十三环',
        loopsLayersTitle: '层级速览 · 六套',
        loopsDashNote: '上栏＝有面板载体（可下钻）；未上栏＝载体存于仓库、尚未面板化。读数为线索，缺数显「—」。',
        loopOnPanel: '上栏',
        loopOffPanel: '未上栏',
        loopDrill: '查看',
        loopPractice: '实践闭环',
        loopSpiral: '螺旋闭环',
        loopGovernance: '治理闭环',
        loopHarvest: '采集闭环',
        loopCogGrowth: '认知生长闭环',
        loopLifecycle: '生命周期闭环',
        loopMetaDistill: '元认知提炼闭环',
        loopContradiction: '矛盾消融闭环',
        loopKnowledgeAction: '知行对账闭环',
        loopPatternGov: '模式治理闭环',
        loopCapacityGov: '容量治理闭环',
        loopRecurError: '复发错误闭环',
        loopCogTransfer: '认知传递闭环',
        loopsLaySkeleton: '骨架四层 · L0 事实 / L1 对象 / L2 元规则 / L3 治理',
        loopsLayBackbone: '骨干四层投影 · 机制族 / 拓扑 / 格阵 / 认知图',
        loopsLayLadder: '恒久抽象阶梯 · 果实→认知→判据→机制族→母规则',
        loopsLayObs: '观察层次 · INSTANCE / MECHANISM / FAMILY / MOTHER_RULE',
        loopsLayLifecycle: '生命周期六态 · candidate→evaluation→formal→retired',
        loopsLayFruits: '果实五态 · baseline / landed / open / retired / waived',
        // —— 工作台重构：刷新态文案（stale-while-revalidate）＋三新视图＋cognition_map 工具导览＋视图静态文案。
        // zh/en 对称，键序与 en 一致；列表型文案以 \n 分行，渲染时 split（可见文本全走 I18N）。
        staleWarn: '数据刷新失败，当前显示上次数据',
        cachedWarn: '实时数据未就绪，显示最近一次完整快照',
        reloading: '刷新中',
        viewNetwork: '认知网络',
        viewTaglineNetwork: '认知如何被提取与生长为网络：四层骨干投影＋节点边＋承重流向＋落地率。',
        viewStructure: '固化结构',
        viewTaglineStructure: '沉淀下来的有效认知结构：机制族·判据格阵·五类账·承重族与 SOP 范式。',
        viewCapabilities: '能力·工具',
        viewTaglineCapabilities: '插件能做什么、固化了什么：对话工具面＋记忆机制＋更新机制＋沉淀结构。',
        guideIntroCogMap: '认知地图一屏：骨干四层＋五类账＋果实网络＋落地率',
        guideUseCogMap: '「认知地图」「骨架与果实」',
        netOverviewTitle: '网络总览 · 节点与边',
        netFlowTitle: '提取 → 落地流 · 策展流程',
        netFlowPractice: '实践',
        netFlowDPractice: '真实任务流入，登记＋验收',
        netFlowHarvest: '收割',
        netFlowDHarvest: '队列暂存，外源待裁定',
        netFlowAbsorb: '吸收',
        netFlowDAbsorb: '晋升并入主队列',
        netFlowGeneralize: ' generalize',
        netFlowDGeneralize: '提炼洞见/教训，挂抽象格',
        netFlowSop: 'SOP 化',
        netFlowDSop: '框架·模式·范式固化为 SOP',
        netFlowReflow: '回流',
        netFlowDReflow: '回流产生层，闭合回路',
        structBearingTitle: '承重族 · 成员×边度双前四分位',
        structLatticeTitle: '格阵与格位 · 判据层',
        structSopTitle: 'SOP 范式 · 已固化载体',
        structSopList: '成长拓扑 SOP 化 · references/120\n复发史固化 · references/65 复发错误分析 SOP\n框架·模式·范式 SOP 化 · references/115–117',
        capToolsTitle: '对话工具目录',
        capMemoryTitle: '记忆机制 · 自有基础设施',
        capMemoryList: 'references 判据库——判据登记与射程\ngrowth-ledger 台账——实践记录与认知回流\nabstraction_lattice 抽象格——层级抽象与观察层次\ncognition_topology 拓扑——治理拓扑与判据角色\nharvest-queue 采集队列——外源收获暂存与晋升',
        capMemoryNote: '插件自有记忆基础设施自足——不依赖外部记忆服务。',
        capUpdateTitle: '更新机制',
        capUpdateList: 'execute-all——34 刷新器按拓扑级联（ACTION_SPECS 单一真相源）\nrescan——级联自动重扫，迭代至派生层对齐\nselftest——自检判据本身还抓不抓得住缺陷\n热载——disable→enable 免重启注入',
        capChannelTitle: '数据通道',
        capChannelList: '端点 /plugins/sec-cognition/status——与 agent 工具共用 McpBridge\n每段独立 try/catch——单段失败不塌整板\nroot 解析——状态根未定时如实呈现，不假装有数据',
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
        consumption: 'Consumption · real grounding',
        candidates: 'Reuse Candidates · Opportunities',
        candCurrentRound: 'Current round',
        candAccumulate: 'Accumulate · to consume',
        candGeneralize: 'Generalize · to distill',
        candDormant: 'Dormant stock',
        candRounds: ' rounds',
        criteria: 'Criteria · list',
        jr: 'JR · latest',
        harvest: 'Harvest queue',
        sectionError: 'This section failed to load',
        none: 'Nothing recorded yet.',
        noSection: 'Endpoint does not serve this section yet — ask the matching tool in chat.',
        guideTools: 'Tools: ',
        errTitle: 'Data channel unavailable',
        errHint: 'The workbench reads status through the host webServer endpoint. When unavailable it plays no smart card — use the tools directly in chat (see below).',
        errDiag404: '404 — endpoint not registered: plugin not loaded, DSH too old, or the request does not reach the host webServer (e.g. a remote relay not forwarding /plugins/*).',
        errDiag401: '401/403 — authentication or permission: access the host webServer from a signed-in session.',
        errDiag5xx: '5xx — host-side error: check DSH logs; the workbench is read-only.',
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
        unitItem: '',
        unitEntry: '',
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
        noDirWelcome: 'First step: establish a direction contract you approve',
        noDirGuide: 'The brief is a derived projection of a direction contract you approve — direction and authority always stay with you; scripts never fill them in. That is the governance line, not a malfunction. Once you approve a direction, generate the brief receipt with the command below and the workbench comes alive.',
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
        // R430 rich nav: section nav aria-label (zh/en symmetric, key order matches zh)
        navLabel: 'Sections',
        // R432 Lingshu shell: brand sub + sidebar nav caption (zh/en symmetric)
        brandSub: 'Cognitive Workspace',
        navCaption: 'Workspace',
        // R435 loop reorg: five view labels + curated taglines + spiral copy (zh/en symmetric)
        viewSpiral: 'Spiral',
        viewPractice: 'Practice',
        viewCognition: 'Cognition',
        viewGovernance: 'Governance',
        viewDirection: 'Direction',
        viewTaglineSpiral: 'The canal — a true seven-stage loop grows cognition, closed by feedback; fruits hang on the four-layer backbone.',
        viewTaglinePractice: 'Source of the spiral — where real tasks flow in; acceptance is the entry for feedback.',
        viewTaglineCognition: 'Cognition network and substance — topology, plus what was learned: insights, lessons, five ledgers, harvest.',
        viewTaglineGovernance: 'Ballast of the spiral — is the inner ring sound: gate, criteria, debts, review.',
        viewTaglineDirection: 'Steering of the spiral — outer rudder: main bet, constraint, rulings, predictions.',
        spiralValueRing: 'Value ring · living water',
        spiralGovRing: 'Governance ring · ballast',
        spiralRefine: 'Refine',
        spiralFeedback: 'Feedback',
        spiralErrWarn: 'err/warn',
        spiralOverdue: 'overdue',
        spiralCanal: 'Outer ring not closed — real practice is thin, the living water is short; inner ring active — gate sound. Closes by feedback, not by will.',
        // R435 cognition refinement card titles (zh/en symmetric)
        insightCards: 'Insights',
        lessonCards: 'Lessons',
        insightStatsTitle: 'Insight anatomy',
        // R436 true-loop spiral + cognition skeleton & fruits (zh/en symmetric, key order matches zh)
        loopTitle: 'True loop · cognition growth engine',
        stageFourStep: 'Four-step',
        stageFiveClass: 'Five-class',
        stageVerify: 'Verify',
        stageSelfAware: 'Self-aware',
        fourStepDesc: 'layer attribution',
        backboneTitle: 'Backbone · four projections',
        layerMechMap: 'Semantic layer',
        layerTopology: 'Topology layer',
        layerLattice: 'Lattice layer',
        layerCogGraph: 'Cognition-graph layer',
        absTitle: 'Abstraction depth · observation layers',
        absFruit: 'Fruits',
        absCognition: 'Cognitions',
        absCriterion: 'Criteria',
        absFamily: 'Families',
        absMother: 'Mother rules',
        absMotherNote: 'most fundamental · frontier',
        absFamLabel: 'Mechanism families · mechanism layer',
        absLatLabel: 'Lattice observation levels',
        absInstance: 'Instance',
        absMech: 'Mechanism',
        unitsFamilies: 'fam',
        unitsSlots: 'slot',
        unitsNodes: 'nodes',
        unitsEdges: 'edges',

        listSearchPh: 'search…',
        listExpand: 'show all',
        listCollapse: 'collapse',
        listShowing: 'showing',
        listHit: 'hit',
        reconLanded: 'landed',
        reconBearing: 'bearing fams',
        reconConnect: 'connectivity',
        cogMapTitle: 'Cognition skeleton & fruits',
        growthTitle: 'Five-class growth · N/M/D/C/R',
        gN: 'new',
        gM: 'merge',
        gD: 'ablate',
        gC: 'correct',
        gR: 'fail-reflow',
        familyTitle: 'Families · width ∝ count',
        bearingMark: 'bearing',
        landedMark: 'landed',
        timeTitle: 'Time · now/recent/history',
        timeNow: 'now 7d',
        timeRecent: 'recent 30d',
        timeHistory: 'history',
        roundAxis: 'round axis',
        granTitle: 'Granularity & dimensions',
        granBuckets: 'granularity · chars',
        dimForm: 'form',
        dimLocus: 'locus',
        dimLandRate: 'landed rate',
        // R437 fruit samples (zh/en symmetric, key order matches zh)
        samplesTitle: 'Fruit samples · distilled & grown',
        samplesFruitsLabel: 'Distilled · landed fruits',
        samplesGrowthLabel: 'Grown · recent ledger',
        // R439 comprehensive presentation: network/skeleton-deep/fruit-status/sources-time (zh/en symmetric, key order matches zh)
        netTitle: 'Relational network · nodes & edges',
        netKindsLabel: 'Node kinds · width ∝ count',
        netEdgesLabel: 'Edge types · width ∝ count',
        netConnectLabel: 'Connectivity',
        netComponents: 'components',
        netIsolated: 'isolated',
        netKeyNodesLabel: 'Key nodes · hubs',
        netAssocDeg: 'assoc',
        netAssocNone: 'No adjacency · isolated hub or endpoint supplied none',
        netAssocMorePre: '…and ',
        netAssocMorePost: ' more not shown (endpoint-truncated · recomputable from source)',
        netJumpTo: 'jump to ',
        skelTitle: 'Skeleton deep structure',
        skelLayersLabel: 'Four layers',
        skelCellsLabel: 'Top cells · criterion roles',
        skelMechRoleLabel: 'Mechanism roles',
        roleInfra: 'infra',
        roleMember: 'member',
        skelMethodsLabel: 'methods',
        skelFamiliesLabel: 'families',
        statusTitle: 'Fruit status · distribution',
        statusBaseline: 'baseline',
        statusLanded: 'landed',
        statusOpen: 'open',
        statusRetired: 'retired',
        statusWaived: 'waived',
        srcTitle: 'Sources & time span',
        srcHarvest: 'harvest',
        srcTopology: 'topology',
        srcGraph: 'graph',
        srcCriteria: 'criteria',
        timeRounds: 'rounds',
        timeLandedRange: 'landed range',
        // —— R429 IA (L0 action band): 3 keys, zh/en symmetric
        actionBand: '{n} to handle now',
        allClear: 'All clear · nothing needs you now',
        bandPartial: 'Nothing pending · some readings unavailable',
        // R429 sidebar badge: language-neutral punctuation, zh/en same value (spec §4) — key order matches zh
        badgeSuffix: ' ({n})',
        itemArrayN: 'array · {n} items',
        itemObjectN: 'object · {n} fields',
        itemEmpty: '(empty)',
        fVersion: 'version',
        mId: 'id',
        mStatus: 'status',
        mOwner: 'owner',
        mDue: 'due',
        mClass: 'class',
        mProject: 'project',
        mDecideBy: 'decide by',
        mExpires: 'expires',
        mCls: 'cls',
        mCell: 'cell',
        mMechRole: 'mech role',
        mObj: 'subject',
        mWhy: 'why',
        mMatch: 'match',
        mEvidence: 'evidence',
        mEvents: 'events',
        mAcceptance: 'acceptance',
        mBody: 'body',
        guideGroupHealth: 'Health',
        guideGroupDirection: 'Direction',
        guideGroupQueue: 'Queue',
        guideGroupLedger: 'Ledger',
        guideGroupPractice: 'Practice',
        guideGroupMeta: 'Meta · the machinery itself',
        guideIntroGate: 'One-shot health check: errors and warnings at a glance.',
        guideIntroBrief: 'One-screen view of the current focus and main constraint.',
        guideIntroRoute: 'Feed signals, get a守/断/探/用/炼 routing suggestion.',
        guideIntroHarvestStatus: 'Cognition queue status: unplaced and awaiting items.',
        guideIntroHarvestPromote: 'Merge harvested items into the main queue; dry-run first.',
        guideIntroCriteria: 'List registered criteria: name, cell, scope.',
        guideIntroDisposition: 'Debt disposition ledger: who owes, by when.',
        guideIntroRulings: 'List rulings awaiting your decision, with reasons.',
        guideIntroJr: 'Latest joint review: decision deltas and convergence.',
        guideIntroPractice: 'Real-task loop: intake, deliver, accept, learn.',
        guideIntroSelftest: 'Self-check: do the criteria still catch defects?',
        guideUseGate: '"health check" / "run the gate"',
        guideUseBrief: '"brief" / "what\'s the focus now"',
        guideUseRoute: '"route this task" / "hold or cut?"',
        guideUseHarvestStatus: '"queue status"',
        guideUseHarvestPromote: '"promote the harvest"',
        guideUseCriteria: '"criteria list"',
        guideUseDisposition: '"debts" / "overdue ledger"',
        guideUseRulings: '"pending rulings"',
        guideUseJr: '"retrospect" / "latest JR"',
        guideUsePractice: '"log a task" / "accept it"',
        guideUseSelftest: '"selftest" / "do criteria still work"',
        cardGuideGate: 'Gate verdict: errors and warnings; read before delivery.',
        cardGuideDebts: 'Debt ledger: who owes and when; review periodically.',
        cardGuideBrief: 'Current focus and constraint; read before starting.',
        cardGuidePending: 'Rulings awaiting you; check when pausing or wrapping.',
        cardGuideTasks: 'Practice task loop progress; check at acceptance.',
        cardGuideConsumption: 'Consumption capture state (recorded count + recent entries + by cognition); consumption is evidence of cognition landing, not cognition text',
        cardGuideCandidates: 'Reuse candidate surfacing (accumulate/generalize/dormant) — the direct answer to what to consume; consumption is the front door of cognition landing, enqueue ≠ consume',
        cardGuideCriteria: 'Registered criteria; check when setting rules.',
        cardGuideJr: 'Latest JR decision deltas; read during retrospection.',
        cardGuideHarvest: 'Harvest queue status; check after harvesting.',
        guideOtherEyebrow: 'Other (ungrouped)',
        viewLoops: 'Loops',
        viewTaglineLoops: 'The canal — the skeleton is the base; thirteen loops close into a true loop via feedback. Surfaced loops have a panel to drill into; the rest live in the repo.',
        loopsSkeletonTitle: 'Skeleton · permanent abstraction ladder',
        loopsDashTitle: 'Loop dashboard · thirteen loops',
        loopsLayersTitle: 'Layer quick view · six sets',
        loopsDashNote: 'Surfaced = has a panel carrier (drillable); off-panel = carrier lives in the repo, not yet surfaced. Numbers are clues; missing shows —.',
        loopOnPanel: 'Surfaced',
        loopOffPanel: 'Off-panel',
        loopDrill: 'View',
        loopPractice: 'Practice loop',
        loopSpiral: 'Spiral loop',
        loopGovernance: 'Governance loop',
        loopHarvest: 'Harvest loop',
        loopCogGrowth: 'Cognition-growth loop',
        loopLifecycle: 'Lifecycle loop',
        loopMetaDistill: 'Meta-distill loop',
        loopContradiction: 'Contradiction loop',
        loopKnowledgeAction: 'Know-act loop',
        loopPatternGov: 'Pattern-governance loop',
        loopCapacityGov: 'Capacity-governance loop',
        loopRecurError: 'Recurring-error loop',
        loopCogTransfer: 'Cognition-transfer loop',
        loopsLaySkeleton: 'Skeleton 4 layers · L0 fact / L1 object / L2 meta-rule / L3 governance',
        loopsLayBackbone: 'Backbone 4-layer projection · mech-map / topology / lattice / cog-graph',
        loopsLayLadder: 'Permanent ladder · fruit → cognition → criterion → family → mother-rule',
        loopsLayObs: 'Observation layers · INSTANCE / MECHANISM / FAMILY / MOTHER_RULE',
        loopsLayLifecycle: 'Lifecycle 6 states · candidate → evaluation → formal → retired',
        loopsLayFruits: 'Fruit 5 states · baseline / landed / open / retired / waived',
        // —— Workbench refactor: refresh-state copy (stale-while-revalidate) + three new views + cognition_map tool guide + view static copy.
        // zh/en symmetric, key order matches zh; list copy newline-separated by \n, split at render (all visible text goes through I18N).
        staleWarn: 'Refresh failed — showing last data',
        cachedWarn: 'Live data not ready — showing last complete snapshot',
        reloading: 'Refreshing',
        viewNetwork: 'Cognition network',
        viewTaglineNetwork: 'How cognition is extracted and grows into a network: four-layer backbone projection, nodes & edges, bearing flow, landed rate.',
        viewStructure: 'Solidified structure',
        viewTaglineStructure: 'Solidified effective cognitive structure: mechanism families, criterion lattice, five ledgers, bearing families & SOP paradigms.',
        viewCapabilities: 'Capabilities · tools',
        viewTaglineCapabilities: 'What the plugin can do and has solidified: chat tool surface, memory mechanisms, update mechanisms, solidified structure.',
        guideIntroCogMap: 'One-screen cognition map: four-layer backbone, five ledgers, fruit network, landed rate.',
        guideUseCogMap: '"cognition map" / "skeleton & fruits"',
        netOverviewTitle: 'Network overview · nodes & edges',
        netFlowTitle: 'Extract → land flow · curated pipeline',
        netFlowPractice: 'Practice',
        netFlowDPractice: 'Real tasks flow in; intake + acceptance',
        netFlowHarvest: 'Harvest',
        netFlowDHarvest: 'Queue staging; external items await ruling',
        netFlowAbsorb: 'Absorb',
        netFlowDAbsorb: 'Promote and merge into the main queue',
        netFlowGeneralize: 'Generalize',
        netFlowDGeneralize: 'Distill insights/lessons onto the abstraction lattice',
        netFlowSop: 'SOP-ify',
        netFlowDSop: 'Frameworks, patterns, paradigms solidified as SOP',
        netFlowReflow: 'Reflow',
        netFlowDReflow: 'Reflow to the generation layer; close the loop',
        structBearingTitle: 'Bearing families · members × edge-degree top quartiles',
        structLatticeTitle: 'Lattice & cells · criterion layer',
        structSopTitle: 'SOP paradigms · solidified carriers',
        structSopList: 'Growth-topology SOP · references/120\nRecurrence solidification · references/65 recurrence-error SOP\nFramework / pattern / paradigm → SOP · references/115–117',
        capToolsTitle: 'Chat tool directory',
        capMemoryTitle: 'Memory mechanisms · own infrastructure',
        capMemoryList: 'references criteria library — registered criteria and scope\ngrowth-ledger ledger — practice records and cognition reflow\nabstraction_lattice — layered abstraction and observation levels\ncognition_topology — governance topology and criterion roles\nharvest-queue — external harvest staging and promotion',
        capMemoryNote: 'The plugin\'s own memory infrastructure is self-sufficient — no external memory service.',
        capUpdateTitle: 'Update mechanisms',
        capUpdateList: 'execute-all — 34 refreshers cascade by topology (ACTION_SPECS single source)\nrescan — cascade auto-rescan, iterates until derived layers align\nselftest — check whether criteria still catch defects\nhot reload — disable→enable, injected without restart',
        capChannelTitle: 'Data channel',
        capChannelList: 'Endpoint /plugins/sec-cognition/status — shares McpBridge with agent tools\nEach section try/catch — one section failing does not collapse the board\nRoot resolution — undetermined root is shown honestly, never faked',
      },
    };

    // R442 成果挖掘：《实践—抽象—控制论收束体系》辩证吸收对照映射（R411 映射表／R412 判别式机制化复核）。
    // 此记录此前沉于冷存 references/118、未面板化；此处挖掘呈现到闭环总览主地图（loopsNode 第④段）。
    // 历史记录非活读数：映射即该轮吸收之对照结论；诚实边界——背景机理、源文档外置待内化、不声称全量吸收。
    // 双语常量随 lang 选择（与 I18N 内联字典同基语言）；载体：references/118（cold）＋源文档外置。
    const ABSORPTION_RECORD = {
      title: { zh: '外部理论吸收 · 同构映射', en: 'External-theory absorption · isomorphism map' },
      theory: { zh: '实践—抽象—控制论收束体系', en: 'Practice–Abstraction–Cybernetics Convergence System' },
      rounds: { zh: 'R411 辩证吸收 · R412 判别式机制化复核', en: 'R411 dialectical absorption · R412 mechanization review' },
      depth: { zh: 'L1–2 背景机理 · 裁定不落 L3+ 判据（反吸收通胀）', en: 'L1–2 background mechanism · no L3+ criterion landed (anti-inflation)' },
      mapLabel: { zh: '对照映射 · 文档概念 ↔ 插件既有载体', en: 'Mapping · document concept ↔ plugin carrier' },
      verdictFull: { zh: '同构', en: 'isomorphic' },
      verdictPartial: { zh: '部分同构', en: 'partial' },
      rows: [
        { c: { zh: '四条尺度回路（频率分级：微观高频→元层超低频）', en: 'Four scale loops (frequency-graded: micro-high → meta-ultra-low)' }, k: { zh: '62-ACL 主动闭环 + control_loop_lens', en: '62-ACL active loop + control_loop_lens' }, v: 'partial' },
        { c: { zh: 'L0—L16 抽象主脊', en: 'L0—L16 abstraction spine' }, k: { zh: 'CG 五层 + 63-抽象格 + 76-四层图', en: 'CG 5 layers + 63-abstraction grid + 76-four-layer map' }, v: 'partial' },
        { c: { zh: '四类跨层有限接口', en: 'Four cross-layer finite interfaces' }, k: { zh: '26-联合审查 + 71-知行对账 + 产生层回流', en: '26-joint review + 71-say-do alignment + generation reflow' }, v: 'partial' },
        { c: { zh: '证据分级（经典/同行评议/预印本）', en: 'Evidence grading (classic / peer-review / preprint)' }, k: { zh: '43-证据级分层 + E1/E2/E3', en: '43-evidence tiers + E1/E2/E3' }, v: 'partial' },
        { c: { zh: '残余开环显式保留', en: 'Residual open loops explicitly preserved' }, k: { zh: '31-不适用边界与域诊断 + 声称≠实际', en: '31-N/A boundary & domain diagnosis + claim≠actual' }, v: 'full' },
        { c: { zh: '检验接口（下层回嵌检验上层）', en: 'Verification interface (lower layer embeds checking upper)' }, k: { zh: '否定性断言取证律(R410) + specimens + E1/E2/E3(43)', en: 'Negative-assertion evidence law (R410) + specimens + E1/E2/E3(43)' }, v: 'full' },
        { c: { zh: '禁「根本语法直接解释具体实践」', en: 'No "fundamental grammar directly explains practice"' }, k: { zh: '30-三条非法反向边 + 产生层回流', en: '30-three illegal reverse edges + generation reflow' }, v: 'full' },
        { c: { zh: '数量谬误（实践量≠螺旋闭合）', en: 'Quantity fallacy (practice volume ≠ spiral closure)' }, k: { zh: 'R359 规模红线 + 57-基数读数守卫', en: 'R359 scale redline + 57-cardinality reading guard' }, v: 'full' },
        { c: { zh: '层级塌缩检测', en: 'Hierarchy-collapse detection' }, k: { zh: '41-自我守护律与角色塌缩检测', en: '41-self-guard law & role-collapse detection' }, v: 'full' },
      ],
      incLabel: { zh: '真实增量（文档比插件精细处）', en: 'True increments (where the document is finer)' },
      increments: [
        { zh: '频率分级回路觉知——微观高频→元层超低频，与抽象层级绑定', en: 'Frequency-graded loop awareness — bound to the abstraction level' },
        { zh: '残余开环显式分类学（归纳跳跃/再情境化鸿沟/可观测性边界等 6 类）', en: 'Residual open-loop taxonomy (6 types: induction jump, re-contextualization gap, observability boundary, …)' },
        { zh: '认识论错误检测成套（层级塌缩/跨层短路/过度闭环/数量谬误/元层空转）', en: 'Systematic epistemological-error detection (collapse, cross-layer shortcut, over-closure, quantity fallacy, meta-idling)' },
        { zh: '数学收束装置（伴随函子/层论 sheaves/有限最优递归深度 2-3 层）', en: 'Mathematical convergence devices (adjoint functors, sheaves, finite optimal recursion depth 2–3)' },
      ],
      source: { zh: '载体 references/118（已冷归档）· 源文档外置待内化 · 不声称全量吸收', en: 'Carrier references/118 (cold-archived) · source doc external, pending internalization · not full absorption' },
    };

    // —— R428 工具显示元数据：name 与 mcp_server.py _tools() 注册名逐字一致（唯一真相源）；
    // introKey/useKey 只是呈现层文案的 I18N 键，不承载工具语义（语义真源仍是 _tools() 描述）。
    const TOOL_GROUPS = [
      { key: 'health', labelKey: 'guideGroupHealth' },
      { key: 'direction', labelKey: 'guideGroupDirection' },
      { key: 'queue', labelKey: 'guideGroupQueue' },
      { key: 'ledger', labelKey: 'guideGroupLedger' },
      { key: 'practice', labelKey: 'guideGroupPractice' },
      { key: 'meta', labelKey: 'guideGroupMeta' },
    ];
    // R488 设计收敛：九视图收束为六视图，每视图锚定三问（状态/行动/生长）之一，叙事流收束。
    // 叙事流：闭环（总览）→ 方向（焦点）→ 实践（行动）→ 认知（状态）→ 治理（健康）→ 能力（边界）。
    // 合并：spiral（环）并入 loops＝同环经纬；network（拓扑）并入 cognition＝结构与产出；structure（固化）并入 capabilities＝能力两时间截面。
    // iconKey→SC_ICON_SVG；labelKey/taglineKey→I18N。工具面（TOOL_GROUPS/TOOL_META）与此解耦，原样不动。
    const PANEL_VIEWS = [
      { key: 'loops', labelKey: 'viewLoops', taglineKey: 'viewTaglineLoops', iconKey: 'loops' },
      { key: 'direction', labelKey: 'viewDirection', taglineKey: 'viewTaglineDirection', iconKey: 'direction' },
      { key: 'practice', labelKey: 'viewPractice', taglineKey: 'viewTaglinePractice', iconKey: 'practice' },
      { key: 'cognition', labelKey: 'viewCognition', taglineKey: 'viewTaglineCognition', iconKey: 'cognition' },
      { key: 'governance', labelKey: 'viewGovernance', taglineKey: 'viewTaglineGovernance', iconKey: 'governance' },
      { key: 'capabilities', labelKey: 'viewCapabilities', taglineKey: 'viewTaglineCapabilities', iconKey: 'capabilities' },
    ];
    const PANEL_GROUP_ORDER = PANEL_VIEWS.map(function (v) { return v.key; });
    // 数组序＝_tools() 声明序；组内渲染按组过滤后保持数组序。
    const TOOL_META = [
      { name: 'gate', group: 'health', introKey: 'guideIntroGate', useKey: 'guideUseGate' },
      { name: 'executive_brief', group: 'direction', introKey: 'guideIntroBrief', useKey: 'guideUseBrief' },
      { name: 'route_task', group: 'direction', introKey: 'guideIntroRoute', useKey: 'guideUseRoute' },
      { name: 'harvest_status', group: 'queue', introKey: 'guideIntroHarvestStatus', useKey: 'guideUseHarvestStatus' },
      { name: 'harvest_promote', group: 'queue', introKey: 'guideIntroHarvestPromote', useKey: 'guideUseHarvestPromote' },
      { name: 'criteria_list', group: 'ledger', introKey: 'guideIntroCriteria', useKey: 'guideUseCriteria' },
      // 工作台重构 B3：cognition_map＝第 12 个工具（_tools() 声明序：criteria_list 后）；
      // 此前 TOOL_META 缺位会落「其他」组——补入 meta 组，导览完整。
      { name: 'cognition_map', group: 'meta', introKey: 'guideIntroCogMap', useKey: 'guideUseCogMap' },
      { name: 'disposition_list', group: 'ledger', introKey: 'guideIntroDisposition', useKey: 'guideUseDisposition' },
      { name: 'rulings_pending', group: 'queue', introKey: 'guideIntroRulings', useKey: 'guideUseRulings' },
      { name: 'jr_latest', group: 'meta', introKey: 'guideIntroJr', useKey: 'guideUseJr' },
      { name: 'practice', group: 'practice', introKey: 'guideIntroPractice', useKey: 'guideUsePractice' },
      { name: 'selftest', group: 'meta', introKey: 'guideIntroSelftest', useKey: 'guideUseSelftest' },
    ];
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

    // R433 苹果风格作用域样式：字体栈＋细滚动条＋导航 hover/激活＋卡片/磁贴悬浮＋按压反馈＋焦点环。
    // 悬停/滚动条/焦点环必须走 CSS——内联样式优先级高于类选择器，hover 改不动内联属性；
    // 故 navbtn 底色、card/tile 阴影移交本表，内联只留布局与静态属性。类名前缀 sc- 防泄漏到宿主。
    const SC_CSS = [
      '.sc-root{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","PingFang SC","Helvetica Neue","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased;}',
      '.sc-root ::-webkit-scrollbar{width:11px;height:11px}',
      '.sc-root ::-webkit-scrollbar-thumb{background:rgba(120,120,128,.50);border-radius:8px;border:2px solid transparent;background-clip:padding-box;min-height:28px}',
      '.sc-root ::-webkit-scrollbar-thumb:hover{background:rgba(120,120,128,.66);background-clip:padding-box}',
      '.sc-root ::-webkit-scrollbar-thumb:active{background:rgba(120,120,128,.80);background-clip:padding-box}',
      '.sc-root ::-webkit-scrollbar-track{background:rgba(120,120,128,.10);border-radius:8px}',
      '.sc-navbtn{background:transparent;color:var(--dsw-alias-label-secondary,inherit);transition:background .16s ease,color .16s ease}',
      '.sc-navbtn.sc-on{background:var(--dsw-alias-accent-subtle,rgba(0,113,227,.12));color:var(--dsw-alias-accent,#0071e3);font-weight:600}',
      '.sc-navbtn.sc-on:hover{background:var(--dsw-alias-accent-subtle,rgba(0,113,227,.12))}',
      '.sc-card{box-shadow:0 1px 2px rgba(0,0,0,.045);transition:box-shadow .2s ease}',
      '.sc-card:hover{box-shadow:0 3px 10px rgba(0,0,0,.08)}',
      '.sc-tile{transition:transform .16s ease,box-shadow .2s ease}',
      '.sc-tile:hover{transform:translateY(-1px);box-shadow:0 4px 12px rgba(0,0,0,.08)}',
      '.sc-root button{transition:background .16s ease,opacity .16s ease,transform .1s ease}',
      '.sc-root button:active{transform:scale(.97)}',
      '.sc-root :focus-visible{outline:2px solid var(--dsw-alias-accent,#0071e3);outline-offset:2px}',
      '.sc-crumb{color:var(--dsw-alias-label-tertiary,gray);cursor:pointer;transition:color .16s ease}',
      '.sc-crumb:hover{color:var(--dsw-alias-accent,#0071e3)}',
      // 工作台重构 A3：首载骨架屏 shimmer——尺寸模拟磁贴行＋卡片，避免布局跳变；
      // reduced-motion 下静止（无障碍：动效不是读数的唯一通道）。
      '.sc-skel{background:linear-gradient(90deg,rgba(120,120,128,.10) 25%,rgba(120,120,128,.20) 37%,rgba(120,120,128,.10) 63%);background-size:400% 100%;animation:sc-shimmer 1.4s ease infinite}',
      '@keyframes sc-shimmer{0%{background-position:100% 50%}100%{background-position:0 50%}}',
      '@media (prefers-reduced-motion:reduce){.sc-skel{animation:none}}',
    ].join('\n');

    // R434 侧边栏图标：SF Symbols 风格线性图标（Feather 笔画节奏，24 viewBox，stroke=currentColor 随文字色）。
    // 六视图对应「回答的问题」：方向＝指南针、队列＝清单、健康＝脉搏、台账＝册、实践＝检核、元＝认知回路。
    const SC_ICON_SVG = {
      direction: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
      queue: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
      health: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
      ledger: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
      practice: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
      meta: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>',
    };

    // R435 闭环五视图新增图标（螺旋＝循环箭头、认知＝灯泡、治理＝盾）；实践/方向沿用。旧图标留而不删（无引用，无害）。
    SC_ICON_SVG.spiral = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>';
    SC_ICON_SVG.cognition = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.3h6c0-1 .4-1.8 1-2.3A7 7 0 0 0 12 2z"/></svg>';
    SC_ICON_SVG.governance = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>';

    // R440 闭环总览图标：四格仪表盘（主地图·总览），与螺旋循环箭头区分。
    SC_ICON_SVG.loops = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/></svg>';

    // 工作台重构 B：三新视图图标（SF Symbols 风格线性，24 viewBox、stroke=currentColor、stroke-width 1.8）：
    // network＝节点连线（三角拓扑），structure＝层叠块（三层），capabilities＝扳手（工具面）。
    SC_ICON_SVG.network = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="5" cy="6" r="2.2"/><circle cx="19" cy="6" r="2.2"/><circle cx="12" cy="18" r="2.2"/><path d="M7.2 6 L16.8 6"/><path d="M6.1 7.9 L10.9 16.1"/><path d="M17.9 7.9 L13.1 16.1"/></svg>';
    SC_ICON_SVG.structure = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 L21 7.5 L12 12 L3 7.5 Z"/><path d="M3 12 L12 16.5 L21 12"/><path d="M3 16.5 L12 21 L21 16.5"/></svg>';
    SC_ICON_SVG.capabilities = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>';

    const TOKEN = {
      card: {
        background: 'var(--dsw-alias-card-fill, transparent)',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.16))',
        borderRadius: 12,
        padding: '14px 16px',
      },
      // R435 螺旋总览＋视图定位句样式。
      spiralWrap: { display: 'flex', flexDirection: 'column', gap: 12 },
      spiralRing: { background: 'var(--dsw-alias-card-fill, transparent)', border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.16))', borderRadius: 12, padding: '12px 14px' },
      spiralRingTitle: { fontSize: 12, fontWeight: 600, marginBottom: 8 },
      spiralStages: { display: 'flex', alignItems: 'stretch', gap: 6, flexWrap: 'wrap' },
      spiralStage: { flex: '1 1 0', minWidth: 84, background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.05))', borderRadius: 8, padding: '8px 10px' },
      spiralStageLabel: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', marginBottom: 3 },
      spiralStageValue: { fontSize: 16, fontWeight: 600, fontVariantNumeric: 'tabular-nums', lineHeight: 1.2 },
      spiralStageSub: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', marginTop: 2 },
      spiralArrow: { alignSelf: 'center', color: 'var(--dsw-alias-label-tertiary, gray)', fontSize: 14, flexShrink: 0 },
      spiralCanal: { fontSize: 12, lineHeight: 1.6, color: 'var(--dsw-alias-label-secondary, inherit)', background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.05))', border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.12))', borderRadius: 8, padding: '8px 12px' },
      viewTagline: { fontSize: 12, lineHeight: 1.6, color: 'var(--dsw-alias-label-tertiary, gray)', padding: '0 2px 10px' },
      // R436 真闭环螺旋＋认知骨架与果实（果实挂骨架）样式。
      backboneRow: { display: 'flex', gap: 6, flexWrap: 'wrap' },
      backboneChip: { flex: '1 1 0', minWidth: 96, background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.05))', borderRadius: 8, padding: '8px 10px' },
      backboneChipName: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', marginBottom: 3 },
      backboneChipVal: { fontSize: 13.5, fontWeight: 600, fontVariantNumeric: 'tabular-nums', lineHeight: 1.3 },
      ironNote: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', marginTop: 8, lineHeight: 1.5 },
      bandRow: { display: 'flex', alignItems: 'center', gap: 8, padding: '2.5px 0', fontSize: 12 },
      bandLabel: { flex: '0 0 88px', color: 'var(--dsw-alias-label-secondary, inherit)', fontSize: 11.5, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
      bandTrack: { flex: 1, minWidth: 40, height: 8, background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.10))', borderRadius: 4, overflow: 'hidden' },
      bandFill: { display: 'block', height: '100%', borderRadius: 4, background: 'var(--dsw-alias-accent, #0071e3)' },
      bandCount: { flex: '0 0 auto', fontVariantNumeric: 'tabular-nums', fontWeight: 600, fontSize: 11.5, minWidth: 28, textAlign: 'right' },
      bandSub: { flex: '0 0 auto', fontVariantNumeric: 'tabular-nums', fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', minWidth: 30 },
      badgeRow: { display: 'flex', gap: 6, flexWrap: 'wrap' },
      badge: { display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 999, fontSize: 11, fontWeight: 600, fontVariantNumeric: 'tabular-nums', background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.08))' },
      // R437 果实实感样本行（feed 行：族徽标＋截断短句；生长行＝类徽标＋轮次＋截断短句）。
      sampleRow: { display: 'flex', alignItems: 'flex-start', gap: 8, padding: '4px 0', borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.08))' },
      sampleText: { flex: 1, minWidth: 0, fontSize: 12, lineHeight: 1.5, color: 'var(--dsw-alias-label-secondary, inherit)' },
      timeBand: { display: 'flex', height: 10, borderRadius: 5, overflow: 'hidden', margin: '6px 0' },
      timeLegend: { display: 'flex', gap: 10, fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', flexWrap: 'wrap' },
      // R435 认知提炼卡体样式（洞见/教训列表＋解剖统计行）。
      itemBlock: { padding: '8px 0', borderTop: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.10))' },
      itemTitle: { fontSize: 12.5, fontWeight: 600, marginBottom: 4 },
      itemMeta: { fontSize: 11, color: 'var(--dsw-alias-label-tertiary, gray)', marginTop: 4 },
      statRow: { display: 'flex', justifyContent: 'space-between', gap: 8, padding: '3px 0', fontSize: 12 },
      statKey: { color: 'var(--dsw-alias-label-secondary, inherit)' },
      statVal: { fontVariantNumeric: 'tabular-nums', fontWeight: 600 },
      statSug: { fontSize: 11.5, color: 'var(--dsw-alias-label-secondary, inherit)', marginTop: 4, lineHeight: 1.5 },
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
        borderRadius: 8,
        padding: '4px 12px',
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
        fontSize: 11, fontWeight: 600, padding: '1px 8px', borderRadius: 999,
        border: '1px solid', flexShrink: 0, whiteSpace: 'nowrap',
      },
      preview: {
        fontSize: 12, marginTop: 6,
        color: 'var(--dsw-alias-label-secondary, inherit)',
        whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
      },
      metricsRow: { display: 'flex', gap: 8, flexWrap: 'wrap' },
      metricTile: {
        flex: '1 1 90px', minWidth: 84, padding: '13px 14px',
        background: 'var(--dsw-alias-card-fill, transparent)',
        border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.16))',
        borderRadius: 12,
      },
      // 磁贴升为按钮（H2）：点击/Enter/Space 定位并展开对应卡——加可点手势。
      tileBtn: { cursor: 'pointer' },
      // R426 灵枢骨骼：大数字细字重（stat-value 节奏：30px/400/-1px 的侧栏缩放版）。
      metricNum: { fontSize: 24, fontWeight: 400, lineHeight: 1.1, letterSpacing: -0.5, fontVariantNumeric: 'tabular-nums' },
      metricLabel: {
        fontSize: 11, fontWeight: 600, marginTop: 4, letterSpacing: 0.3,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      // R434 苹果总览 hero：「当下最重要的一件事」（主攻·主约束）＝accent 淡底卡＋较大字号（3-30-300：注意力自左上起）。
      nowRow: {
        fontSize: 13.5, lineHeight: 1.6, marginTop: 8,
        color: 'var(--dsw-alias-label-primary, inherit)',
        background: 'var(--dsw-alias-accent-subtle, rgba(0,113,227,.08))',
        border: '1px solid var(--dsw-alias-accent-subtle, rgba(0,113,227,.16))',
        borderRadius: 12, padding: '10px 14px',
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
      // R428 灵枢骨骼：eyebrow 节奏（借 .eyebrow：10px/字距1.7/三级色；无 textTransform——CJK 无大写）。
      eyebrow: {
        fontSize: 10, fontWeight: 600, letterSpacing: 1.7,
        marginTop: 10, marginBottom: 4,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      // R429 L0 动作聚合带（容器）：磁贴上方一句话结论＋可点击 chip（F 型左上第一落点）。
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
      // 全清态正向反馈（成功色，与 gateBadge 健康色同源）：
      actionClear: {
        fontSize: 12.5, fontWeight: 600, lineHeight: 1.6,
        color: 'var(--dsw-alias-state-success-primary, #2da44e)',
      },
      // L1 组容器（组内卡纵向排布，间距与面板外距 gap 12 一致——格式塔邻近）：
      groupBlock: { display: 'flex', flexDirection: 'column', gap: 12 },
      // R430 富导航：分区导航 rail 按钮（左栏）＋激活态。透明底→激活填充（借 .quick-action 骨）。
      // R433 苹果风格：navbtn 底色/hover/激活态移交作用域 CSS（.sc-navbtn/.sc-on）——
      // 内联样式优先于类选择器，hover 改不动内联底色；此处只留布局与静态属性。
      navBtn: {
        display: 'flex', alignItems: 'center', gap: 9, width: '100%',
        padding: '8px 10px', borderRadius: 8, border: 'none', cursor: 'pointer',
        textAlign: 'left', fontSize: 12.5, lineHeight: 1.4,
      },
      // R432 灵枢外壳：shell grid＋sidebar 索引＋brand＋workspace（借灵枢 .shell/.sidebar/.brand/.workspace 骨）。
      shell: { display: 'grid', gridTemplateColumns: '180px 1fr', gridTemplateRows: 'minmax(0, 1fr)', height: '100%', boxSizing: 'border-box' },
      sidebar: {
        borderRight: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))',
        background: 'var(--dsw-alias-sidebar-fill, rgba(120,120,128,0.05))',
        padding: '16px 10px', display: 'flex', flexDirection: 'column',
        position: 'sticky', top: 0, height: '100%', boxSizing: 'border-box',
        overflowY: 'auto', minWidth: 0,
      },
      brand: { display: 'flex', alignItems: 'center', gap: 10, padding: '2px 6px 6px' },
      // R433 苹果风格：brand 标记＝填充实心圆角方块＋白字（app-icon 节奏），替代描边/衬线。
      mark: {
        width: 32, height: 32, flexShrink: 0,
        background: 'var(--dsw-alias-accent, #0071e3)',
        borderRadius: 8, color: '#fff',
        display: 'grid', placeItems: 'center', fontSize: 15, fontWeight: 600,
      },
      brandText: { display: 'flex', flexDirection: 'column', minWidth: 0 },
      brandName: {
        fontSize: 13.5, fontWeight: 600, lineHeight: 1.25,
        color: 'var(--dsw-alias-label-primary, inherit)',
      },
      brandSub: {
        fontSize: 9.5, letterSpacing: 1, marginTop: 2,
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      navCaption: {
        fontSize: 10, fontWeight: 600, letterSpacing: 1.7, marginTop: 16,
        marginBottom: 6, padding: '0 8px',
        color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      nav: { display: 'flex', flexDirection: 'column', gap: 3 },
      sidebarBottom: {
        marginTop: 'auto', padding: '16px 8px 2px',
        fontSize: 10, color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      workspace: {
        display: 'flex', flexDirection: 'column', minWidth: 0,
        height: '100%', boxSizing: 'border-box',
      },
      wsHeader: {
        display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8,
        padding: '11px 16px', flexShrink: 0,
        borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))',
      },
      breadcrumb: {
        display: 'flex', alignItems: 'center', gap: 6, minWidth: 0,
        fontSize: 11.5, color: 'var(--dsw-alias-label-tertiary, gray)',
      },
      crumbSep: { opacity: 0.4 },
      crumbCurrent: {
        fontWeight: 600, color: 'var(--dsw-alias-label-primary, inherit)',
        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
      },
      headerRight: { display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 },
      strip: {
        display: 'flex', flexDirection: 'column', gap: 10,
        padding: '12px 16px', flexShrink: 0,
        borderBottom: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))',
      },
      main: {
        flex: 1, minHeight: 0, overflowY: 'auto',
        padding: '14px 16px 22px',
        display: 'flex', flexDirection: 'column', gap: 12,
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
    };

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
    // —— R428 人读条目（规格 r428-item-parser-spec §1）：parseItem 纯函数——
    // 零钩子零副作用（R427 教训：被当普通函数调用的帮助函数不得持钩子）。
    // 定形返回 { kind, title（已截断，显式「…」）, titleMono, meta（≤4 chip，label 过 t、
    // 值原样不翻译）, raw（原引用，仅供机器面折叠）}。铁律：人读层零序列化——
    // 原始 JSON 唯一容身处是折叠 <details> 机器面（MachineReceipt）。
    // TITLE_FIELDS 按各分区真实字段排序（§1.1），首个命中即停。
    const TITLE_FIELDS = ['title', 'name', 'question', 'content', 'text', 'goal', 'summary',
      'match', 'obj', 'statement', 'message', 'label', 'reason', 'why',
      'note', 'preview', 'context', 'description', 'plan', 'result', 'outcome'];
    // 容器未知时的通用 metaSpec：取前 4 个存在键（criteria 等回落路径靠 cell/mech_role 出 chip）。
    const GENERIC_META = [
      { key: 'id', labelKey: 'mId' },
      { key: 'status', labelKey: 'mStatus' },
      { key: 'class', labelKey: 'mClass' },
      { key: 'due', labelKey: 'mDue' },
      { key: 'cell', labelKey: 'mCell' },
      { key: 'mech_role', labelKey: 'mMechRole' },
    ];
    // 逐分区 metaSpec（§1.2 表——chip 序按分区，前 4 取）。
    const PENDING_META = [
      { key: 'id', labelKey: 'mId' }, { key: 'cls', labelKey: 'mCls' },
      { key: 'decide_by', labelKey: 'mDecideBy' }, { key: 'expires', labelKey: 'mExpires' },
    ];
    const DEBTS_META = [
      { key: 'id', labelKey: 'mId' }, { key: 'class', labelKey: 'mClass' },
      { key: 'owner', labelKey: 'mOwner' }, { key: 'due', labelKey: 'mDue' },
    ];
    const TASKS_META = [
      { key: 'id', labelKey: 'mId' }, { key: 'status', labelKey: 'mStatus' },
      { key: 'owner', labelKey: 'mOwner' }, { key: 'due', labelKey: 'mDue' },
    ];
    const OUTCOME_META = [{ key: 'id', labelKey: 'mId' }];
    function parseItem(item, t, metaSpec) {
      if (item == null) return { kind: 'null', title: t.itemEmpty, titleMono: false, meta: [], raw: item };
      if (typeof item === 'string') {
        const s = item.replace(/\s+/g, ' ').trim();
        return { kind: 'string', title: s ? cut(s, 160) : t.itemEmpty, titleMono: false, meta: [], raw: item };
      }
      if (typeof item === 'number' || typeof item === 'boolean') {
        return { kind: 'number', title: String(item), titleMono: false, meta: [], raw: item };
      }
      if (Array.isArray(item)) {
        return { kind: 'array', title: t.itemArrayN.replace('{n}', String(item.length)), titleMono: false, meta: [], raw: item };
      }
      // 对象：标题字段优先级 →「对象 · N 字段」→「（空）」。
      // 旧版第 5 级「截断 JSON 兜底（titleMono）」已废——任何对象都有白话标题，
      // 人读层永不 stringify（比规格兜底链更严；titleMono 字段保留仅为渲染兼容）。
      let title = '';
      for (const f of TITLE_FIELDS) {
        const v = item[f];
        if ((typeof v === 'string' || typeof v === 'number') && String(v).trim() !== '') {
          title = cut(String(v).replace(/\s+/g, ' ').trim(), 160);
          break;
        }
      }
      if (!title) {
        const keys = Object.keys(item).filter(function (k) { return item[k] != null; });
        title = keys.length
          ? t.itemObjectN.replace('{n}', String(keys.length))
          : t.itemEmpty;
      }
      const spec = metaSpec || GENERIC_META;
      const meta = [];
      for (const s of spec) {
        const v = item[s.key];
        if (v == null || v === '') continue;
        meta.push({ label: t[s.labelKey] || s.key, value: String(v) });
        if (meta.length >= 4) break;
      }
      return { kind: 'object', title: title, titleMono: false, meta: meta, raw: item };
    }
    // R428：中性 chip（badge 形态、无健康色——健康色只留卡级徽章，chip 不发明第二语义色）。
    function metaChip(c, key) {
      return h('span', {
        key: key,
        style: Object.assign({}, TOKEN.badge, {
          color: 'var(--dsw-alias-label-tertiary, gray)',
          borderColor: 'var(--dsw-alias-border-l1, rgba(128,128,128,0.25))',
          fontWeight: 400, fontSize: 10.5,
        }),
      }, c.label + ': ' + c.value);
    }
    // R428 数组块：条数上限 20＋超出显式 topNote（与 renderObjectBody caps 纪律对齐）；
    // 条目一律经 parseItem 出人读行（对象条目附 ≤3 chip）；limit===null 时不封顶（L3 全文语义）。
    function renderArrayBlock(arr, t, metaSpec, limit) {
      if (!arr.length) return h('div', { style: TOKEN.empty }, t.none);
      const noCap = (limit === null);
      const capped = !noCap && arr.length > 20;
      const view = capped ? arr.slice(0, 20) : arr;
      const rows = view.map(function (item, i) {
        const p = parseItem(item, t, metaSpec);
        const isObj = (item && typeof item === 'object' && !Array.isArray(item));
        return h('li', { key: i, style: TOKEN.listItem },
          h('span', { style: { display: 'inline-flex', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' } },
            p.titleMono ? h('code', { style: TOKEN.code }, p.title) : p.title,
            (isObj ? p.meta.slice(0, 3) : []).map(function (c, j) {
              return metaChip(c, j);
            })));
      });
      const out = [h('ol', { key: 'ol', style: TOKEN.list }, rows)];
      if (capped) out.push(h('div', { key: 'top', style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, t.topNote));
      return h('div', null, out);
    }
    function renderData(data, t, mono, limit) {
      if (data == null) return null;
      if (Array.isArray(data)) return renderArrayBlock(data, t, null, limit);
      if (typeof data === 'object') {
        const rows = Object.keys(data).filter(function (k) { return data[k] != null; });
        if (!rows.length) return h('div', { style: TOKEN.empty }, t.none);
        return h('div', null, rows.map(function (k) {
          const v = data[k];
          let inner;
          if (Array.isArray(v)) {
            // R428：嵌套数组——对象元素走 DrillList（可下钻），标量元素走单行块；内联 stringify 已废。
            inner = (v[0] && typeof v[0] === 'object')
              ? DrillList(v, t, null)
              : renderArrayBlock(v, t, null, limit);
          } else if (v && typeof v === 'object') {
            // R428：嵌套对象 → 递归 kv（只加结构，不造译名——无 labelMap 白名单时键名原样）。
            inner = renderObjectBody(v, t, null, null, null, null);
          } else {
            inner = h('span', null, String(v));
          }
          return kvRow(k, inner, mono);
        }));
      }
      return h('div', { style: Object.assign({}, TOKEN.pre, mono ? TOKEN.preMono : {}) }, String(data));
    }

    // —— L3 单项下钻：列表项＝按钮（role/tabIndex/aria-expanded/Enter/Space），
    // 点击行内展开（再点收起，各项独立状态）；不弹窗、不跳转。
    // R428：drillSummary 废——人读摘要统一由 parseItem 产出（§1 契约）；展开体三段式＝
    // 人读 kv（events cap 5）＋逐项机器面（MachineReceipt＝唯一 stringify 点）；字符串条目
    // 展开即全文 pre（renderObjectBody→renderData 标量分支）。
    // 展开体键名白名单：容器级＋条目级＋R428 新键；未映射键回落原键名（全文面允许残留）。
    function drillItemLabels(t) {
      return {
        total: t.kTotal, by_class: t.dByClass, today: t.todayLabel,
        overdue: t.dOverdue, matched: t.matchedLabel, entries: t.dEntries,
        n: t.tCount, counts: t.tCounts, closed_with_learning: t.tClosedLearning,
        external_acceptance: t.tExternalAcceptance, assistant_acceptance: t.tAssistantAcceptance,
        reused_decisions: t.tReused, items: t.tItems,
        id: t.mId, obj: t.mObj, why: t.mWhy, cls: t.mCls, decide_by: t.mDecideBy, expires: t.mExpires,
        match: t.mMatch, class: t.mClass, owner: t.mOwner, due: t.mDue, evidence: t.mEvidence,
        events: t.mEvents, acceptance: t.mAcceptance, body: t.mBody, status: t.mStatus, project: t.mProject,
        cell: t.mCell, mech_role: t.mMechRole,
      };
    }
    function DrillItem(props) {
      const [open, setOpen] = React.useState(false);
      const item = props.item;
      const p = parseItem(item, props.t, props.metaSpec || null);
      return h('div', { style: TOKEN.drillItem },
        h('div', {
          style: TOKEN.drillHead,
          role: 'button', tabIndex: 0, 'aria-expanded': open ? 'true' : 'false',
          onClick: function () { setOpen(!open); },
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); }
          },
        }, h('span', { style: { display: 'inline-flex', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' } },
            h('span', null, (open ? '▾ ' : '▸ ') + (p.titleMono ? h('code', { style: TOKEN.code }, p.title) : p.title)),
            // R428 验收 A3：行＝标题＋chip（≤4）——chip 序由调用方 metaSpec 定（逐分区死值）。
            p.meta.slice(0, 4).map(function (c, j) { return metaChip(c, j); }))),
        open
          ? h('div', { style: TOKEN.drillBody },
              renderObjectBody(item, props.t, drillItemLabels(props.t), null, { events: 5 }),
              MachineReceipt(item, props.t))
          : null);
    }
    function DrillList(items, t, metaSpec) {
      if (!Array.isArray(items) || !items.length) return h('div', { style: TOKEN.empty }, t.none);
      // R491e 下钻长列表分页＋检索：默认收首页，防单卡无限拉长。
      return h(LongList, {
        items: items, pageSize: 10,
        searchPh: t.listSearchPh, expandTxt: t.listExpand, collapseTxt: t.listCollapse,
        showingTxt: t.listShowing, hitTxt: t.listHit,
        renderList: function (shown) {
          return shown.map(function (item, i) {
            return h(DrillItem, { key: i, item: item, t: t, metaSpec: metaSpec || null });
          });
        },
      });
    }

    // R489 神经深挖·形式承直觉：hub 节点＝可下钻项。图长出节点，人自然想点开查看——
    // 点击展开＝节点全短语；再点收起（各项独立态，键盘 Enter/Space 可达，不弹窗不跳转）。
    // 巡迹之「关联」横跳须端点供 per-node 边数据，现缺→诚实不显（不造假关联）。
    function HubNodeItem(props) {
      const [open, setOpen] = React.useState(false);
      const [openNb, setOpenNb] = React.useState('');
      const t = props.t || {};
      const id = props.id == null ? '' : String(props.id);
      const desc = props.desc == null ? '' : String(props.desc);
      const deg = (props.deg == null || props.deg === '') ? null : props.deg;
      const assoc = Array.isArray(props.assoc) ? props.assoc : [];
      return h('div', { style: TOKEN.drillItem },
        h('div', {
          style: Object.assign({}, TOKEN.drillHead, { display: 'flex', alignItems: 'flex-start', gap: 8 }),
          role: 'button', tabIndex: 0, 'aria-expanded': open ? 'true' : 'false',
          onClick: function () { setOpen(!open); },
          onKeyDown: function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); }
          },
        }, [
          h('span', { key: 'b', style: TOKEN.badge }, id),
          deg != null ? h('span', { key: 'd', style: TOKEN.badge, title: '关联数＝邻接边数（指标）· 展开见其拆解' }, (t.netAssocDeg || '关联') + ' ' + deg) : null,
          h('span', { key: 'x', style: Object.assign({}, TOKEN.sampleText, { flex: 1, minWidth: 0 }) }, (open ? '▾ ' : '▸ ') + cut(desc, 72)),
        ]),
        open ? h('div', { style: TOKEN.drillBody },
          h('div', { style: TOKEN.sampleText }, desc),
          assoc.length
            ? h('div', { style: { marginTop: 8, display: 'flex', flexDirection: 'column', gap: 4 } },
                assoc.map(function (nb, j) {
                  const nbId = nb && nb[0] != null ? String(nb[0]) : '';
                  const nbType = nb && nb[1] != null ? String(nb[1]) : '';
                  const nbText = nb && nb[2] != null ? String(nb[2]) : '';
                  const nbKey = nbId + '#' + j;
                  const nbOpen = openNb === nbKey;
                  return h('div', { key: nbKey },
                    h('div', {
                      style: Object.assign({}, TOKEN.drillHead, { display: 'flex', alignItems: 'flex-start', gap: 6, fontSize: 12 }),
                      role: 'button', tabIndex: 0, 'aria-expanded': nbOpen ? 'true' : 'false',
                      onClick: function () { setOpenNb(nbOpen ? '' : nbKey); },
                      onKeyDown: function (e) {
                        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpenNb(nbOpen ? '' : nbKey); }
                      },
                    }, [
                      nbType ? h('span', { key: 't', style: TOKEN.badge }, nbType) : null,
                      h('span', { key: 'i', style: TOKEN.badge }, nbId),
                      h('span', { key: 'x', style: Object.assign({}, TOKEN.sampleText, { flex: 1, minWidth: 0 }) }, (nbOpen ? '▾ ' : '▸ ') + cut(nbText, 40)),
                    ]),
                    nbOpen ? h('div', { style: Object.assign({}, TOKEN.drillBody, { marginLeft: 12 }) },
                      h('div', { style: TOKEN.sampleText }, nbText || t.none || '—'),
                      h('div', { style: Object.assign({}, TOKEN.machineHead, { marginTop: 4 }) },
                        (nbType ? nbType + ' · ' : '') + (t.netJumpTo || '横跳至 ') + nbId)) : null);
                }))
            : h('div', { style: TOKEN.empty }, t.netAssocNone || '—'),
          deg != null && Number(deg) > assoc.length
            ? h('div', { style: Object.assign({}, TOKEN.machineHead, { marginTop: 6 }) },
                (t.netAssocMorePre || '…') + (Number(deg) - assoc.length) + (t.netAssocMorePost || ''))
            : null)
          : null);
    }

    // 通用对象体：键值行；已知键经 labelMap 白话化（普通层屏蔽原始字段名，
    // 专业层经下钻见原始形态——只加指针，不造第二真相源）；数组→DrillList
    // （对象数组）或 renderData（标量数组）；caps 限制数组展示条数并显式 Top-N 声明。
    // R428：新增第 6 参 metaSpecs（容器键→条目 metaSpec 映射）——pending/debts/tasks/brief
    // 的 DrillList 由此拿到逐分区 chip 序；缺席＝GENERIC_META 兜底。
    function renderObjectBody(data, t, labelMap, skipKeys, caps, metaSpecs) {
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
            inner = DrillList(arr, t, metaSpecs && metaSpecs[k]);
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
    // R427 回归修复：旧版此处用 React.useState，但本函数是被当普通函数调用的
    // （parts.push(MachineReceipt(data, t))，非 h() 渲染的组件）——loading→ready
    // 时 renderGateBody 仅在 gateReadable 为真才调用，Panel 钩子数随相位变化，
    // 触发 hooks 顺序违规 React 抛错，整槽位 blanking（用户实证「控制台什么也
    // 不显示」）。改原生 <details>/<summary>（灵枢 raw 回执即此模式）：零钩子、
    // 零 JS 状态、折叠由浏览器托管——对调用形态免疫。
    function MachineReceipt(data, t) {
      let raw = '';
      try { raw = JSON.stringify(data, null, 2); } catch (e) { raw = String(data); }
      return h('details', { style: { marginTop: 8 } },
        h('summary', { style: TOKEN.machineHead }, t.machineSurface),
        h('pre', { style: Object.assign({}, TOKEN.pre, TOKEN.preMono, { fontSize: 11, marginTop: 4 }) }, raw));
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
        // 首跑 onboarding：「无方向」重构为「第一步」——友好 lead＋治理护栏在前，端点 reason（含精确命令）降为次要技术细节；治理语义不变（方向须人工批准，脚本不代填）。
        const parts = [
          h('div', { style: Object.assign({}, TOKEN.nowRow, { marginBottom: 6, marginTop: 0, fontWeight: 600 }) },
            t.noDirWelcome),
          h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12, lineHeight: 1.7, marginBottom: 6 }) },
            t.noDirGuide),
        ];
        if (data.reason != null) {
          parts.push(h('div', { style: Object.assign({}, TOKEN.caption, { fontSize: 11, lineHeight: 1.6, marginBottom: 4 }) },
            String(data.reason)));
        }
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
        src_hash: t.sourceKey,
        version: t.fVersion,
        note: t.noteLabel,
      };
      return renderObjectBody(data, t, labelMap, ['available', 'text'], null, { outcomes: OUTCOME_META });
    }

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

    // R429 L0 动作聚合带：普通函数、零钩子（R427 钩子顺序教训——见 MachineReceipt 注释）。
    // signals = { err, pending, overdue }——null＝端点未供数/不可读（不造假、不假零）。
    // focusCard＝Panel 传入的现有回调；DOM 缺席时其内部静默。三态：动作／全清（严格判定）／部分未知。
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

    // 可展开卡片（「点看得到结构」）：头部常显（chevron＋标题＋徽章），点击/回车
    // 展开体；收起态显示单行预览（首行截断），结构即点即见。
    // R428：可选 prop guide＝卡头下功能导览行（「这张卡告诉你什么＋什么时候看」）——
    // 收起与展开均可见（导览行是卡的元信息，不依赖供数）；缺席＝null，与旧形态一致。
    // 迭代：open 受控于 Panel（磁贴可定位展开）；missing＝端点未供数（如实标注，
    // 不以「暂无数据」冒充工具空结果）；body＝专项体（缺省回落 renderData）。
    // R428：收起态预览的人读摘要（规格 A 未覆盖的实测泄漏——端点 text 字段是工具
    // 原始 JSON 文本，收起态预览 lines[0] 直显上屏，违背「人读层零原始 JSON」铁律）。
    // 结构化数据可派生摘要时派生（计数/主攻/健康）；不可派生返回 null，调用方回落。
    function dataPreview(section, t) {
      const d = section && section.data;
      if (!d || typeof d !== 'object' || Array.isArray(d)) return null;
      if (typeof d.n_err === 'number' && typeof d.n_warn === 'number') {
        if (d.n_err > 0) return t.metricErr + ' ' + d.n_err;
        if (d.n_warn > 0) return t.metricWarn + ' ' + d.n_warn;
        return t.badgeOk;
      }
      if (typeof d.total === 'number') {
        let s = t.kTotal + ' ' + d.total;
        if (typeof d.overdue === 'number' && d.overdue > 0) s += ' · ' + t.dOverdue + ' ' + d.overdue;
        return s;
      }
      if (typeof d.n === 'number') return t.tCount + ' ' + d.n;
      if (d.available === false) return t.briefNoDir;
      if (typeof d.primary_bet === 'string' && d.primary_bet.trim()) {
        return t.mainBet + ' ' + cut(d.primary_bet.trim(), 40);
      }
      return null;
    }
    function SectionCard(props) {
      const t = props.t;
      const section = props.section || {};
      const open = !!props.open;
      const text = (section.text && section.text.length) ? section.text : '';
      const lines = text ? text.split('\n').filter(function (l) { return l.trim(); }) : [];
      const preview = section.error
        ? (t.sectionError + ': ' + cut(String(section.error), 80))
        : (props.missing
            ? cut(t.noSection, 88)
            // R428：人读摘要优先；text 首行仅在「非 JSON 形态」时可用（/^\s*[{[]/ 即机器面）；
            // 两者皆无 → t.none（不以原始 JSON 冒充预览）。
            : (dataPreview(section, t)
                || ((text && !/^\s*[{[]/.test(text)) ? (cut(lines[0] || '', 88) || t.none) : t.none)));
      return h('div', { id: props.domId, key: props.title, className: 'sc-card', style: TOKEN.card },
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
        props.guide
          ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, props.guide)
          : null,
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

    // —— 工作台重构 A3：首载骨架屏（零钩子普通函数——R427 钩子顺序教训同源：
    // throwing component 会 blank 整个槽位，骨架必须绝对惰性）。shimmer 占位模拟
    // 「磁贴行＋卡片栈」，尺寸贴近真实布局（TOKEN.metricTile/card），避免「一行文字→整板」跳变。
    function skelBar(key, w, hpx, gapTop) {
      return h('div', {
        key: key, className: 'sc-skel',
        style: { width: w, height: hpx, borderRadius: 6, marginTop: gapTop || 0 },
      });
    }
    // 首载主区骨架：三张卡片占位（每卡标题条＋体条，高度贴近真实卡）。
    function skeletonMain(t) {
      const cardLines = [
        [['32%', 13], ['70%', 11], ['48%', 11]],
        [['26%', 13], ['62%', 11], ['55%', 11]],
        [['38%', 13], ['44%', 11]],
      ];
      return h('div', { style: TOKEN.groupBlock, role: 'status', 'aria-busy': 'true', 'aria-label': t.loading },
        cardLines.map(function (lines, ci) {
          return h('div', { key: 'c' + ci, className: 'sc-card', style: TOKEN.card },
            lines.map(function (l, li) {
              return skelBar('b' + ci + '_' + li, l[0], l[1], li > 0 ? 8 : 0);
            }));
        }));
    }
    // 首载指标条骨架：动作带占位＋五磁贴占位（宽度贴近 TOKEN.metricTile）。
    function skeletonStrip(t) {
      return h('div', { style: TOKEN.strip, role: 'status', 'aria-busy': 'true', 'aria-label': t.loading }, [
        skelBar('band', '100%', 38, 0),
        h('div', { key: 'row', style: TOKEN.metricsRow }, [0, 1, 2, 3, 4].map(function (i) {
          return h('div', { key: i, style: TOKEN.metricTile }, [
            skelBar('n' + i, 44, 22, 0),
            skelBar('l' + i, '58%', 10, 6),
          ]);
        })),
      ]);
    }

    function Panel() {
      // 卸载守卫（UX 审查 nit）：fetch 在途时组件卸载 → setState 告警；alive ref 拦截。
      const alive = React.useRef(true);
      React.useEffect(() => () => { alive.current = false; }, []);
      // R491b 滚动健壮（修「视图页无自适应滑动条」· viewport-based）：
      // 宿主容器为 auto 高度（R436 实证），量 parent.clientHeight＝量内容高→no-op，根高仍 100vh、面板矮于视口时溢出被裁。
      // 改用视口基准：可用高＝innerHeight－根顶视口偏移（rect.top）。rect.top 与根高无关→无自激；
      // 根高恒等于「自顶至视口底」的可见空间→主区（flex:1 minHeight:0 overflowY:auto）必得确定高度而内滚。
      // 不依赖父级高度模式（auto/定高皆适用）；window resize＋父级尺寸变化皆重算。
      const rootRef = React.useRef(null);

      React.useEffect(() => {
        const el = rootRef.current;
        if (!el) return undefined;
        let raf = 0;
        const fit = () => {
          if (raf) return;
          raf = requestAnimationFrame(() => {
            raf = 0;
            const top = el.getBoundingClientRect().top;
            const avail = window.innerHeight - top;
            if (avail > 120 && Math.abs(el.offsetHeight - avail) > 1) el.style.height = avail + 'px';

          });
        };
        fit();
        window.addEventListener('resize', fit);
        let ro = null;
        if (typeof ResizeObserver !== 'undefined' && el.parentElement) {
          ro = new ResizeObserver(fit);
          ro.observe(el.parentElement);
        }
        return () => {
          if (raf) cancelAnimationFrame(raf);
          window.removeEventListener('resize', fit);
          if (ro) ro.disconnect();
        };
      }, []);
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
      // 工作台重构 A1：恒定框架＋stale-while-revalidate 状态模型——
      // phase 只描述「首载」（loading＝首载无数据 / ready＝有数据 / error＝无数据失败）；
      // 后台刷新不动 phase，只挂 reloading（在途位，保旧数据）与 staleError（刷新失败但仍有旧数据＋横幅）。
      // 由此消除「刷新即清屏」结构缺陷：旧数据永不丢弃，框架不塌后重建。
      const [state, setState] = React.useState({ phase: 'loading' });

      const load = React.useCallback(async () => {
        // A2 入口：已有数据 → 后台刷新（保旧数据，只挂在途位）；首载 → loading。
        // 函数式更新读最新 state——useCallback 无依赖闭包不会读到陈旧 state。
        setState(function (prev) {
          return (prev && prev.data)
            ? Object.assign({}, prev, { reloading: true, staleError: null })
            : { phase: 'loading' };
        });
        try {
          const r = await fetch('/plugins/sec-cognition/status', {
            credentials: 'same-origin',
            headers: { accept: 'application/json' },
          });
          if (!r.ok) { const he = new Error('HTTP ' + r.status); he.httpStatus = r.status; throw he; }
          const j = await r.json();
          // UX 审查（medium）：端点外层失败是 HTTP 200 + {ok:false,error}——必须走 error 态，
          // 不得显「暂无数据」冒充就绪（违背本面板「不假绿」自身纪律）。
          if (j && j.ok === false) throw new Error(String(j.error || 'endpoint reported failure'));
          if (!alive.current) return;
          setState({ phase: 'ready', data: j, reloading: false, staleError: null });
          updateBadge(j);   // ← R429 侧栏徽标：徽标仓同步（挂载/刷新/retry 三路 load 皆经此；数据回调，非渲染体）
        } catch (e) {
          if (!alive.current) return;
          const msg = String((e && e.message) || e);
          const httpStatus = (e && typeof e.httpStatus === 'number') ? e.httpStatus : null;
          // A2 失败：已有数据 → 保旧数据＋stale 横幅（刷新失败≠整板失败）；首载 → error 态。
          setState(function (prev) {
            return (prev && prev.data)
              ? Object.assign({}, prev, { reloading: false, staleError: msg, httpStatus: httpStatus })
              : { phase: 'error', error: msg, httpStatus: httpStatus };
          });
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
      // R435 认知提炼层三段（端点供数；缺席→optional 卡整卡隐藏，骨架不塌）。
      const insightsData = (sections.insights && sections.insights.data && typeof sections.insights.data === 'object' && !Array.isArray(sections.insights.data))
        ? sections.insights.data : null;
      const lessonsData = (sections.lessons && sections.lessons.data && typeof sections.lessons.data === 'object' && !Array.isArray(sections.lessons.data))
        ? sections.lessons.data : null;
      const statsData = (sections.insightStats && sections.insightStats.data && typeof sections.insightStats.data === 'object' && !Array.isArray(sections.insightStats.data))
        ? sections.insightStats.data : null;
      // R436 认知骨架与果实：cognition_map 聚合段（骨干四层投影＋五类＋分族＋时带＋量纲）；缺席→optional 卡隐藏。
      const cognitionMapData = (sections.cognitionMap && sections.cognitionMap.data && typeof sections.cognitionMap.data === 'object' && !Array.isArray(sections.cognitionMap.data))
        ? sections.cognitionMap.data : null;
      // R487 复用候选三档显影：consume_candidates 聚合段（累积/泛化/休眠）；缺席→optional 卡隐藏。
      const candidatesData = (sections.candidates && sections.candidates.data && typeof sections.candidates.data === 'object' && !Array.isArray(sections.candidates.data))
        ? sections.candidates.data : null;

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
      // R432 灵枢外壳：当前视图分区（sidebar 索引切视图；默认首分区）。
      const [activeView, setActiveView] = React.useState(PANEL_GROUP_ORDER[0]);
      // H2 磁贴/动作带 chip→切到所属分区视图＋展开并定位对应卡（DOM 缺席时静默——不假动作）。
      const focusCard = React.useCallback(function (key) {
        const cg = registry.filter(function (x) { return x.key === key; })[0];
        if (cg) setActiveView(cg.group);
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
        { label: t.metricErr, value: gateReadable ? gateDataRaw.n_err : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_err > 0 ? 'err' : 'ok'), tip: t.tipErr, target: 'gate', unit: t.unitItem },
        { label: t.metricWarn, value: gateReadable && typeof gateDataRaw.n_warn === 'number' ? gateDataRaw.n_warn : null, tone: !gateReadable ? 'neutral' : (gateDataRaw.n_warn > 0 ? 'warn' : 'ok'), tip: t.tipWarn, target: 'gate', unit: t.unitItem },
        { label: t.metricWaived, value: gateReadable && typeof gateDataRaw.n_waived === 'number' ? gateDataRaw.n_waived : null, tone: 'neutral', tip: t.tipWaived, target: 'gate', unit: t.unitItem },
        { label: t.metricPending, value: pendingCount, tone: 'neutral', tip: t.tipPending, target: 'pending', unit: t.unitItem },
        { label: t.metricDebts, value: debtsOverdue, tone: debtsOverdue == null ? 'neutral' : (debtsOverdue > 0 ? 'warn' : 'ok'), tip: t.tipDebts, target: 'debts', unit: t.unitEntry },
      ];
      const metricsRow = h('div', null,
        h('div', { style: TOKEN.metricsRow }, metrics.map(function (m, i) {
          const color = m.tone === 'err' ? 'var(--dsw-alias-state-error-primary, #c0392b)'
            : (m.tone === 'warn' ? 'var(--dsw-alias-state-warn-primary, #bf8700)'
              : 'var(--dsw-alias-label-primary, inherit)');
          return h('div', {
            key: i,
            className: 'sc-tile',
            style: Object.assign({}, TOKEN.metricTile, TOKEN.tileBtn),
            role: 'button', tabIndex: 0, 'aria-label': m.label, title: m.tip,
            onClick: function () { focusCard(m.target); },
            onKeyDown: function (e) {
              if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); focusCard(m.target); }
            },
          },
            h('div', { style: Object.assign({}, TOKEN.metricNum, { color: color }) },
              (m.value == null) ? '—' : String(m.value),
              (m.value != null && m.unit)
                ? h('span', { style: { fontSize: 12, fontWeight: 500, marginLeft: 3, color: 'var(--dsw-alias-label-tertiary, inherit)' } }, m.unit)
                : null),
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
            style: Object.assign({}, TOKEN.nowRow, {
              color: 'var(--dsw-alias-label-tertiary, gray)',
              background: 'var(--dsw-alias-fill-quaternary, rgba(128,128,128,0.05))',
              border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.12))',
            }),
          }, t.noDirWelcome);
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
      // R435 闭环重组：group＝五闭环视图（螺旋为总览无卡）。卡按「属哪环」重映射：
      // 方向＝方向盘（主攻＋待裁定）、实践＝源头、认知＝提炼实质（收割中间产物）、治理＝压舱石（门禁/判据/欠账/联审）。
      // optional＝端点供数才出现（VOI）；空组整组隐藏。focusCard 读 group 切视图，磁贴/chip 导航自动跟随。
      const registry = [
        { key: 'brief', group: 'direction', title: t.brief, mono: false, guideKey: 'cardGuideBrief' },
        { key: 'pending', group: 'direction', title: t.pending, mono: true, guideKey: 'cardGuidePending' },
        { key: 'tasks', group: 'practice', title: t.tasks, mono: false, guideKey: 'cardGuideTasks' },
        { key: 'consumption', group: 'practice', title: t.consumption, mono: false, guideKey: 'cardGuideConsumption' },
        { key: 'candidates', group: 'practice', title: t.candidates, mono: false, optional: true, guideKey: 'cardGuideCandidates' },
        // R436 认知骨架与果实：认知视图主卡——果实挂四层投影骨架（cognition_map 聚合）。
        { key: 'cognitionMap', group: 'cognition', title: t.cogMapTitle, mono: false, optional: true },
        { key: 'harvest', group: 'cognition', title: t.harvest, mono: false, optional: true, guideKey: 'cardGuideHarvest' },
        // R435 认知提炼层三卡（optional＝端点供数才现；认知视图＝螺旋实质之家）。
        { key: 'insights', group: 'cognition', title: t.insightCards, mono: false, optional: true },
        { key: 'lessons', group: 'cognition', title: t.lessonCards, mono: false, optional: true },
        { key: 'insightStats', group: 'cognition', title: t.insightStatsTitle, mono: false, optional: true },
        { key: 'gate', group: 'governance', title: t.gate, mono: true, guideKey: 'cardGuideGate' },
        { key: 'debts', group: 'governance', title: t.debts, mono: false, guideKey: 'cardGuideDebts' },
        { key: 'criteria', group: 'governance', title: t.criteria, mono: false, optional: true, guideKey: 'cardGuideCriteria' },
        { key: 'jr', group: 'governance', title: t.jr, mono: false, optional: true, guideKey: 'cardGuideJr' },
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
      // R491d 最小安全 markdown 渲染：纯 h() 节点（无 innerHTML，文本自动转义），仅解析
      // 标题/无序列表/**粗**/*斜*/`行内代码`/[链接](http(s))；用于洞察 content 与教训 lesson 等 prose 字段。
      function mdInline(text, kb) {
        var out = [];
        var re = /(`([^`]+)`)|(\*\*([^*]+)\*\*)|(\[([^\]]+)\]\((https?:\/\/[^)\s]+)\))|((?<!\*)\*([^*\n]+)\*(?!\*))/g;
        var last = 0, m, i = 0;
        while ((m = re.exec(text)) !== null) {
          if (m.index > last) out.push(h('span', { key: kb + 't' + i }, text.slice(last, m.index)));
          if (m[2] != null) out.push(h('code', { key: kb + 'c' + i, style: { fontFamily: 'ui-monospace, Consolas, monospace', fontSize: '0.92em', background: 'rgba(128,128,128,0.16)', borderRadius: 3, padding: '0 4px' } }, m[2]));
          else if (m[4] != null) out.push(h('strong', { key: kb + 'b' + i }, m[4]));
          else if (m[6] != null) out.push(h('a', { key: kb + 'a' + i, href: m[7], target: '_blank', rel: 'noreferrer', style: { color: 'var(--dsw-alias-accent, #0a84ff)', textDecoration: 'none' } }, m[6]));
          else if (m[9] != null) out.push(h('em', { key: kb + 'i' + i }, m[9]));
          last = re.lastIndex;
          i += 1;
        }
        if (last < text.length) out.push(h('span', { key: kb + 't' + i }, text.slice(last)));
        return out;
      }
      function mdBlock(text, kb) {
        var lines = String(text == null ? '' : text).split(/\r?\n/);
        var nodes = [];
        var list = null;
        function flush() {
          if (list && list.length) {
            var items = list.map(function (item, j) {
              return h('li', { key: kb + 'li' + j, style: { margin: '2px 0' } }, mdInline(item, kb + 'li' + j));
            });
            nodes.push(h('ul', { key: kb + 'ul' + nodes.length, style: { margin: '4px 0', paddingLeft: 18 } }, items));
          }
          list = null;
        }
        lines.forEach(function (line, idx) {
          var k = kb + 'L' + idx;
          var hm = /^(#{1,6})\s+(.*)$/.exec(line);
          var lm = /^\s*[-*+]\s+(.*)$/.exec(line);
          if (hm) {
            flush();
            var lvl = hm[1].length;
            nodes.push(h('div', { key: k, style: { fontWeight: 700, fontSize: lvl <= 2 ? 13 : 12.5, margin: '6px 0 3px' } }, mdInline(hm[2], k)));
          } else if (lm) {
            if (!list) list = [];
            list.push(lm[1]);
          } else {
            flush();
            if (line.trim() === '') nodes.push(h('div', { key: k, style: { height: 4 } }, ''));
            else nodes.push(h('div', { key: k }, mdInline(line, k)));
          }
        });
        flush();
        return nodes;
      }
      // R435 认知提炼卡体渲染器（防御式：无数据/空列表→null，卡自动隐藏）。
      const renderInsightList = function (data) {
        if (!data || !Array.isArray(data.items) || !data.items.length) return null;
        // R491e 分页＋检索：长洞察列表默认收首页。
        return h(LongList, {
          items: data.items, pageSize: 6,
          searchPh: t.listSearchPh, expandTxt: t.listExpand, collapseTxt: t.listCollapse,
          showingTxt: t.listShowing, hitTxt: t.listHit,
          renderList: function (shown) {
            return shown.map(function (it, i) {
              const meta = [it.layer, Array.isArray(it.tags) ? it.tags.slice(0, 3).join('·') : '',
                it.verification_state, it.created_at ? String(it.created_at).slice(0, 10) : ''].filter(Boolean).join(' · ');
              return h('div', { key: it.id || i, style: TOKEN.itemBlock }, [
                h('div', { key: 'c', style: Object.assign({}, TOKEN.pre, { whiteSpace: 'normal' }) }, mdBlock(String(it.content == null ? '' : it.content).slice(0, 600), 'ins' + i)),
                meta ? h('div', { key: 'm', style: TOKEN.itemMeta }, meta) : null,
              ]);
            });
          },
        });
      };
      const renderLessonList = function (data) {
        if (!data || !Array.isArray(data.items) || !data.items.length) return null;
        // R491e 分页＋检索：长教训列表默认收首页。
        return h(LongList, {
          items: data.items, pageSize: 6,
          searchPh: t.listSearchPh, expandTxt: t.listExpand, collapseTxt: t.listCollapse,
          showingTxt: t.listShowing, hitTxt: t.listHit,
          renderList: function (shown) {
            return shown.map(function (it, i) {
              const refs = Array.isArray(it.reuse_refs) ? it.reuse_refs.length : 0;
              const meta = [it.cognition_ref, refs ? 'reuse×' + refs : '', it.outcome,
                it.at ? String(it.at).slice(0, 10) : ''].filter(Boolean).join(' · ');
              return h('div', { key: it.id || i, style: TOKEN.itemBlock }, [
                h('div', { key: 'ti', style: TOKEN.itemTitle }, String(it.title || it.id || '')),
                h('div', { key: 'l', style: Object.assign({}, TOKEN.pre, { whiteSpace: 'normal' }) }, mdBlock(String(it.lesson == null ? '' : it.lesson).slice(0, 400), 'les' + i)),
                meta ? h('div', { key: 'm', style: TOKEN.itemMeta }, meta) : null,
              ]);
            });
          },
        });
      };
      const renderStatsBody = function (data) {
        if (!data || typeof data !== 'object') return null;
        const rows = [];
        const push = function (label, value) {
          if (value == null) return;
          rows.push(h('div', { key: label, style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, String(label)),
            h('span', { key: 'v', style: TOKEN.statVal }, String(value)),
          ]));
        };
        push(t.kTotal, data.total);
        if (data.layers && typeof data.layers === 'object') {
          Object.keys(data.layers).slice(0, 5).forEach(function (k) { push(k, data.layers[k]); });
        }
        push('7d', data.recent7d);
        push('growth 7d', data.growth7d);
        const sug = Array.isArray(data.suggestions) ? data.suggestions : [];
        sug.slice(0, 3).forEach(function (s, i) {
          const txt = (typeof s === 'string') ? s : ((s && (s.text || s.title || s.action)) || '');
          if (txt) rows.push(h('div', { key: 'sug' + i, style: TOKEN.statSug }, '· ' + String(txt).slice(0, 120)));
        });
        return rows.length ? h('div', null, rows) : null;
      };
      // R436 认知骨架与果实：果实挂骨架——骨干四层投影＋五类＋分族横档＋时带＋粒度量纲。
      // 灵枢铁律：零图/SVG，卡＋横档＋徽标；量纲分离（计数＝条/比率＝填充/类别＝徽标/时间＝带）；
      // 数字是线索不是承重证明——缺数显「—」或整段隐藏，不造假、不硬凑。
      const renderCognitionMapBody = function (cm, t) {
        if (!cm || typeof cm !== 'object') return null;
        const bb = cm.backbone || {};
        const sk = cm.skeleton || {};
        const fr = cm.fruits || {};
        const gr = sk.growth_classes || {};
        const ver = cm.verification || {};
        const out = [];
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const pct = function (x) { return isNum(x) ? (x * 100).toFixed(1) + '%' : '—'; };
        // R439 横档助手（零图纪律：标签＋轨道＋填充＋计数，宽∝计数，缺数显「—」）。
        const bar = function (key, name, count, max, color) {
          const w = (isNum(count) && isNum(max) && max > 0) ? Math.max(2, Math.round((count / max) * 100)) : 0;
          return h('div', { key: key, style: TOKEN.bandRow }, [
            h('span', { key: 'l', style: TOKEN.bandLabel, title: name }, name),
            h('span', { key: 't', style: TOKEN.bandTrack }, h('span', { key: 'f', style: Object.assign({}, TOKEN.bandFill, { width: w + '%', background: color || 'var(--dsw-alias-accent, #0071e3)' }) })),
            h('span', { key: 'c', style: TOKEN.bandCount }, isNum(count) ? String(count) : '—'),
          ]);
        };
        // ① 骨干·四层投影（果实挂之处）＋承重对账（机制族 成员×边度 双前四分位）。
        const layerDefs = [
          { name: t.layerMechMap, d: bb.mechanism_map, aKey: 'families', bKey: 'slots', aUnit: t.unitsFamilies, bUnit: t.unitsSlots },
          { name: t.layerTopology, d: bb.topology, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerLattice, d: bb.lattice, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerCogGraph, d: bb.cognition_graph, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
        ];
        const bearing = Array.isArray(sk.families_bearing) ? sk.families_bearing : [];
        out.push(h('div', { key: 'bb', style: { marginBottom: 12 } }, [
          h('div', { key: 'hd', style: TOKEN.label }, t.backboneTitle),
          h('div', { key: 'row', style: TOKEN.backboneRow }, layerDefs.map(function (L, i) {
            const d = L.d || {};
            const a = d[L.aKey], b = d[L.bKey];
            const val = (L.d == null) ? '—'
              : ((isNum(a) ? a + ' ' + L.aUnit : '—') + (isNum(b) ? ' / ' + b + ' ' + L.bUnit : ''));
            return h('div', { key: i, style: TOKEN.backboneChip }, [
              h('div', { key: 'n', style: TOKEN.backboneChipName }, L.name),
              h('div', { key: 'v', style: TOKEN.backboneChipVal }, val),
            ]);
          })),
          bearing.length ? h('div', { key: 'brg', style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) },
            t.reconBearing + ': ' + bearing.map(function (row) {
              return Array.isArray(row) ? (String(row[0]) + ' ' + row[1] + '/' + row[2]) : String(row);
            }).join(' · ')) : null,
          null,
        ]));
        // ② 五类生长（N/M/D/C/R——果实分类学）。
        const gDefs = [
          { k: 'N', label: t.gN, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'M', label: t.gM, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'D', label: t.gD, color: 'var(--dsw-alias-label-secondary, inherit)' },
          { k: 'C', label: t.gC, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'R', label: t.gR, color: 'var(--dsw-alias-negative, #ff453a)' },
        ];
        out.push(h('div', { key: 'gr', style: { marginBottom: 12 } }, [
          h('div', { key: 'hd', style: TOKEN.label }, t.growthTitle),
          h('div', { key: 'row', style: TOKEN.badgeRow }, gDefs.map(function (g, i) {
            const v = gr[g.k];
            return h('span', { key: i, style: Object.assign({}, TOKEN.badge, { color: g.color }) },
              g.label + ' ' + (isNum(v) ? v : '—'));
          })),
        ]));
        // ③ 分族横档（收割族：宽∝计数＋落地数；机制族承重另列于①，两套分类学不混挂）。
        // R439 ③ 修复：by_family_top 实为 [[名,数],…] 二元组列表（此前按 dict 解析致横档全空）。兼容两形状。
        const famRaw = fr.by_family_top;
        const famPairs = Array.isArray(famRaw) ? famRaw
          : (famRaw && typeof famRaw === 'object' ? Object.keys(famRaw).map(function (k) { return [k, famRaw[k]]; }) : []);
        const famEntries = famPairs
          .filter(function (row) { return Array.isArray(row) && isNum(row[1]); })
          .map(function (row) { return { name: String(row[0]), count: row[1] }; })
          .sort(function (a, b) { return b.count - a.count; });
        const maxFam = famEntries.length ? famEntries[0].count : 0;
        const landedRaw = ver.landed_by_family_top;
        const landedFam = {};
        if (Array.isArray(landedRaw)) landedRaw.forEach(function (row) { if (Array.isArray(row) && row[0] != null) landedFam[String(row[0])] = row[1]; });
        else if (landedRaw && typeof landedRaw === 'object') Object.keys(landedRaw).forEach(function (k) { landedFam[k] = landedRaw[k]; });
        if (famEntries.length) {
          out.push(h('div', { key: 'fam', style: { marginBottom: 12 } },
            [h('div', { key: 'hd', style: TOKEN.label }, t.familyTitle)].concat(famEntries.map(function (e, i) {
              const w = maxFam > 0 ? Math.max(2, Math.round((e.count / maxFam) * 100)) : 0;
              const ld = landedFam[e.name];
              return h('div', { key: i, style: TOKEN.bandRow }, [
                h('span', { key: 'l', style: TOKEN.bandLabel, title: e.name }, e.name),
                h('span', { key: 't', style: TOKEN.bandTrack },
                  h('span', { key: 'f', style: Object.assign({}, TOKEN.bandFill, { width: w + '%' }) })),
                h('span', { key: 'c', style: TOKEN.bandCount }, String(e.count)),
                isNum(ld) ? h('span', { key: 's', style: TOKEN.bandSub }, '↓' + ld) : null,
              ]);
            }))));
        }
        // ④ 时间带（现在/近期/历史三段＋轮次轴；harvest 无 intake 时间戳，以 at 为代理）。
        const tm = fr.time || {};
        const tSegs = [
          { v: tm.now, label: t.timeNow, color: 'var(--dsw-alias-accent, #0071e3)' },
          { v: tm.recent, label: t.timeRecent, color: 'var(--dsw-alias-label-secondary, #8e8e93)' },
          { v: tm.history, label: t.timeHistory, color: 'var(--dsw-alias-fill-tertiary, rgba(128,128,128,0.28))' },
        ];
        const tTotal = tSegs.reduce(function (s, x) { return s + (isNum(x.v) ? x.v : 0); }, 0);
        const tmo = cm.time || {};
        if (tTotal > 0) {
          out.push(h('div', { key: 'tm', style: { marginBottom: 12 } }, [
            h('div', { key: 'hd', style: TOKEN.label }, t.timeTitle),
            h('div', { key: 'band', style: TOKEN.timeBand }, tSegs.map(function (s, i) {
              return h('span', { key: i, style: { width: ((isNum(s.v) ? s.v : 0) / tTotal * 100) + '%', background: s.color } });
            })),
            h('div', { key: 'lg', style: TOKEN.timeLegend },
              tSegs.map(function (s, i) {
                return h('span', { key: i }, s.label + ' ' + (isNum(s.v) ? s.v : '—'));
              }).concat([h('span', { key: 'px' }, tm.proxy || '')])),
            (isNum(tmo.rounds) || Array.isArray(tmo.recent_rounds))
              ? h('div', { key: 'ra', style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) },
                t.roundAxis + ': ' + (tmo.round_span || '—') + (Array.isArray(tmo.recent_rounds) && tmo.recent_rounds.length ? ' · ' + tmo.recent_rounds.join(' / ') : ''))
              : null,
          ]));
        }
        // ⑤ 粒度与量纲（粒度桶＋形态＋落点＋落地率）。
        const buckets = (cm.granularity && cm.granularity.text_len_buckets) || {};
        out.push(h('div', { key: 'dim' }, [
          h('div', { key: 'hd', style: TOKEN.label }, t.granTitle),
          Object.keys(buckets).length ? h('div', { key: 'g', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.granBuckets),
            h('span', { key: 'v', style: TOKEN.statVal }, Object.keys(buckets).map(function (k) { return k + ':' + buckets[k]; }).join(' · ')),
          ]) : null,
          (fr.by_form && Object.keys(fr.by_form).length) ? h('div', { key: 'f', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.dimForm),
            h('span', { key: 'v', style: TOKEN.statVal }, Object.keys(fr.by_form).map(function (k) { return k + ' ' + fr.by_form[k]; }).join(' · ')),
          ]) : null,
          (fr.by_locus && Object.keys(fr.by_locus).length) ? h('div', { key: 'lo', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.dimLocus),
            h('span', { key: 'v', style: TOKEN.statVal }, Object.keys(fr.by_locus).map(function (k) { return k + ' ' + fr.by_locus[k]; }).join(' · ')),
          ]) : null,
          h('div', { key: 'lr', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.dimLandRate),
            h('span', { key: 'v', style: TOKEN.statVal }, pct(ver.landed_rate) + ' (' + (isNum(fr.landed) ? fr.landed : '—') + '/' + (isNum(fr.total) ? fr.total : '—') + ')'),
          ]),
        ]));
        // ⑥ 果实实感（提炼＝落地果实样本；生长＝台账近条样本；源缺失即不渲染，不造假）。
        const sp = cm.samples || {};
        const spFruits = Array.isArray(sp.fruits) ? sp.fruits : [];
        const spGrowth = Array.isArray(sp.growth) ? sp.growth : [];
        if (spFruits.length || spGrowth.length) {
          const clsLabel = { N: t.gN, M: t.gM, D: t.gD, C: t.gC, R: t.gR };
          const spKids = [h('div', { key: 'hd', style: TOKEN.label }, t.samplesTitle)];
          if (spFruits.length) {
            spKids.push(h('div', { key: 'fl', style: Object.assign({}, TOKEN.caption, { margin: '8px 0 2px' }) }, t.samplesFruitsLabel));
            spFruits.forEach(function (e, i) {
              spKids.push(h('div', { key: 'f' + i, style: TOKEN.sampleRow }, [
                h('span', { key: 'b', style: TOKEN.badge }, e.family || '—'),
                h('span', { key: 'x', style: TOKEN.sampleText, title: e.text }, e.text || '—'),
              ]));
            });
          }
          if (spGrowth.length) {
            spKids.push(h('div', { key: 'gl', style: Object.assign({}, TOKEN.caption, { margin: '10px 0 2px' }) }, t.samplesGrowthLabel));
            spGrowth.forEach(function (g, i) {
              spKids.push(h('div', { key: 'g' + i, style: TOKEN.sampleRow }, [
                h('span', { key: 'c', style: Object.assign({}, TOKEN.badge, { color: 'var(--dsw-alias-accent, #0071e3)' }) },
                  (clsLabel[g.cls] || g.cls || '—') + (g.round ? ' · ' + g.round : '')),
                h('span', { key: 'x', style: TOKEN.sampleText, title: g.text }, g.text || '—'),
              ]));
            });
          }
          out.push(h('div', { key: 'sp', style: { marginTop: 12 } }, spKids));
        }
        // ⑦ 提炼深度·观察层次（R438）：恒久抽象阶梯（具体实例→最根本原则）＋机制层粒度＋格阵观察层次。
        // 纪律：阶段/层次名恒久（I18N 常量），数字为活占位；缺源显「—」不造假；零图，全卡片＋标签＋KV。
        const ab = cm.abstraction || {};
        const ladder = Array.isArray(ab.ladder) ? ab.ladder : [];
        const abFams = Array.isArray(ab.families) ? ab.families : [];
        const latLv = (ab.lattice_levels && typeof ab.lattice_levels === 'object') ? ab.lattice_levels : null;
        if (ladder.length || abFams.length || latLv) {
          const stName = {
            fruit: t.absFruit, cognition: t.absCognition, criterion: t.absCriterion,
            family: t.absFamily, mother_rule: t.absMother,
          };
          const acc = 'var(--dsw-alias-accent, #0071e3)';
          const kids7 = [h('div', { key: 'hd', style: TOKEN.label }, t.absTitle)];
          if (ladder.length) {
            kids7.push(h('div', { key: 'lad', style: TOKEN.backboneRow }, ladder.map(function (st, i) {
              const isMother = st.stage === 'mother_rule';
              const c = isNum(st.count) ? st.count : null;
              return h('div', {
                key: i,
                style: Object.assign({}, TOKEN.backboneChip, isMother ? { border: '1px solid ' + acc } : null),
              }, [
                h('div', {
                  key: 'n',
                  style: Object.assign({}, TOKEN.backboneChipName, isMother ? { color: acc } : null),
                }, stName[st.stage] || st.stage),
                h('div', {
                  key: 'v',
                  style: Object.assign({}, TOKEN.backboneChipVal, isMother ? { color: acc } : null),
                }, (c == null) ? '—' : String(c)),
                st.stage === 'fruit'
                  ? h('div', { key: 'l', style: Object.assign({}, TOKEN.backboneChipName, { marginTop: 2 }) },
                    (isNum(st.landed) ? t.landedMark + ' ' + st.landed : '—'))
                  : null,
                isMother
                  ? h('div', { key: 'm', style: Object.assign({}, TOKEN.backboneChipName, { marginTop: 2, color: acc }) }, t.absMotherNote)
                  : null,
              ]);
            })));
          }
          if (abFams.length) {
            kids7.push(h('div', { key: 'fl', style: Object.assign({}, TOKEN.caption, { margin: '10px 0 4px' }) }, t.absFamLabel));
            kids7.push(h('div', { key: 'fr', style: TOKEN.badgeRow }, abFams.map(function (f, i) {
              return h('span', { key: i, style: TOKEN.badge, title: f }, f);
            })));
          }
          if (latLv) {
            const latName = { INSTANCE: t.absInstance, MECHANISM: t.absMech, FAMILY: t.absFamily, MOTHER_RULE: t.absMother };
            const parts = ['INSTANCE', 'MECHANISM', 'FAMILY', 'MOTHER_RULE']
              .filter(function (k) { return latLv[k] != null; })
              .map(function (k) { return (latName[k] || k) + ' ' + latLv[k]; });
            if (parts.length) {
              kids7.push(h('div', { key: 'lt', style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) },
                t.absLatLabel + ' · ' + parts.join(' · ')));
            }
          }
          out.push(h('div', { key: 'ab', style: { marginTop: 12 } }, kids7));
        }
        // ⑧ 关系网络（network：节点种类/边类型横档＋连通性＋关键节点；数据驱动，缺数显「—」）。
        const nw = cm.network || {};
        const nwKinds = Array.isArray(nw.kinds_top) ? nw.kinds_top.filter(function (r) { return Array.isArray(r) && isNum(r[1]); }) : [];
        const nwEdges = Array.isArray(nw.edge_types_top) ? nw.edge_types_top.filter(function (r) { return Array.isArray(r) && isNum(r[1]); }) : [];
        const nwKey = Array.isArray(nw.key_nodes) ? nw.key_nodes.filter(function (r) { return Array.isArray(r) && r[0] != null; }) : [];
        if (nwKinds.length || nwEdges.length || nwKey.length || isNum(nw.components) || isNum(nw.isolated)) {
          const nk = [h('div', { key: 'hd', style: TOKEN.label }, t.netTitle)];
          if (nwKinds.length) {
            nk.push(h('div', { key: 'kl', style: Object.assign({}, TOKEN.caption, { margin: '4px 0 2px' }) }, t.netKindsLabel));
            const kindMax = Math.max.apply(null, nwKinds.map(function (r) { return r[1]; }));
            nwKinds.forEach(function (r) { nk.push(bar('nk' + String(r[0]), String(r[0]), r[1], kindMax, 'var(--dsw-alias-accent, #0071e3)')); });
          }
          if (nwEdges.length) {
            nk.push(h('div', { key: 'el', style: Object.assign({}, TOKEN.caption, { margin: '4px 0 2px' }) }, t.netEdgesLabel));
            const edgeMax = Math.max.apply(null, nwEdges.map(function (r) { return r[1]; }));
            nwEdges.forEach(function (r) { nk.push(bar('ne' + String(r[0]), String(r[0]), r[1], edgeMax, 'var(--dsw-alias-state-info-primary, #0969da)')); });
          }
          nk.push(h('div', { key: 'cn', style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) },
            t.netConnectLabel + ': ' + (isNum(nw.components) ? String(nw.components) : '—') + ' ' + t.netComponents + ' · ' + (isNum(nw.isolated) ? String(nw.isolated) : '—') + ' ' + t.netIsolated));
          if (nwKey.length) {
            nk.push(h('div', { key: 'knl', style: Object.assign({}, TOKEN.caption, { margin: '6px 0 2px' }) }, t.netKeyNodesLabel));
            nwKey.forEach(function (r, i) {
              const desc = String(r[1] == null ? '' : r[1]);
              nk.push(h('div', { key: 'kn' + i, style: TOKEN.statRow }, [
                h('span', { key: 'k', style: TOKEN.statKey }, String(r[0])),
                h('span', { key: 'v', style: Object.assign({}, TOKEN.statVal, { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }), title: desc }, desc.length > 72 ? desc.slice(0, 72) + '…' : desc),
              ]));
            });
          }
          out.push(h('div', { key: 'nw', style: { marginTop: 12 } }, nk));
        }
        // ⑨ 骨架深层（skeleton：四层骨架＋顶格＋机制角色＋族/方法数；键数据驱动，Object 遍历勿硬编码）。
        const skLay = (sk.layers && typeof sk.layers === 'object') ? sk.layers : {};
        const skLayKeys = Object.keys(skLay).filter(function (k) { return skLay[k] != null; });
        const skCell = Array.isArray(sk.cells_top) ? sk.cells_top.filter(function (r) { return Array.isArray(r) && isNum(r[1]); }) : [];
        const skMr = (sk.mech_role && typeof sk.mech_role === 'object') ? sk.mech_role : {};
        const skMrKeys = Object.keys(skMr).filter(function (k) { return isNum(skMr[k]); });
        if (skLayKeys.length || skCell.length || skMrKeys.length || isNum(sk.families) || isNum(sk.methods)) {
          const skd = [h('div', { key: 'hd', style: TOKEN.label }, t.skelTitle)];
          if (skLayKeys.length) {
            skd.push(h('div', { key: 'ly', style: TOKEN.badgeRow }, skLayKeys.map(function (lk) {
              return h('span', { key: lk, style: TOKEN.badge, title: String(skLay[lk]) }, String(skLay[lk]));
            })));
          }
          if (skCell.length) {
            skd.push(h('div', { key: 'cl', style: Object.assign({}, TOKEN.caption, { margin: '4px 0 2px' }) }, t.skelCellsLabel));
            const cellMax = Math.max.apply(null, skCell.map(function (r) { return r[1]; }));
            skCell.forEach(function (r) { skd.push(bar('sc' + String(r[0]), String(r[0]), r[1], cellMax, 'var(--dsw-alias-state-success-primary, #2da44e)')); });
          }
          if (skMrKeys.length) {
            const mrLabel = { infra: t.roleInfra, member: t.roleMember };
            skd.push(h('div', { key: 'mr', style: TOKEN.statRow }, [
              h('span', { key: 'k', style: TOKEN.statKey }, t.skelMechRoleLabel),
              h('span', { key: 'v', style: TOKEN.statVal }, skMrKeys.map(function (k) { return (mrLabel[k] || String(k)) + ' ' + skMr[k]; }).join(' · ')),
            ]));
          }
          if (isNum(sk.families) || isNum(sk.methods)) {
            skd.push(h('div', { key: 'fm', style: TOKEN.statRow }, [
              h('span', { key: 'k', style: TOKEN.statKey }, t.skelFamiliesLabel + ' / ' + t.skelMethodsLabel),
              h('span', { key: 'v', style: TOKEN.statVal }, (isNum(sk.families) ? sk.families : '—') + ' / ' + (isNum(sk.methods) ? sk.methods : '—')),
            ]));
          }
          out.push(h('div', { key: 'skd', style: { marginTop: 12 } }, skd));
        }
        // ⑩ 果实状态（fruits.by_status：分布；键数据驱动，标签映射回退原键）。
        const stMap = (fr.by_status && typeof fr.by_status === 'object') ? fr.by_status : {};
        const stKeys = Object.keys(stMap).filter(function (k) { return isNum(stMap[k]); });
        if (stKeys.length) {
          const stLabel = { baseline: t.statusBaseline, landed: t.statusLanded, open: t.statusOpen, retired: t.statusRetired, waived: t.statusWaived };
          const stColor = {
            baseline: 'var(--dsw-alias-label-secondary, inherit)',
            landed: 'var(--dsw-alias-state-success-primary, #2da44e)',
            open: 'var(--dsw-alias-accent, #0071e3)',
            retired: 'var(--dsw-alias-label-tertiary, inherit)',
            waived: 'var(--dsw-alias-warning-primary, #bf8700)',
          };
          stKeys.sort(function (a, b) { return stMap[b] - stMap[a]; });
          const stMaxV = stMap[stKeys[0]];
          const stk = [h('div', { key: 'hd', style: TOKEN.label }, t.statusTitle)];
          stKeys.forEach(function (k) { stk.push(bar('st' + k, stLabel[k] || String(k), stMap[k], stMaxV, stColor[k] || 'var(--dsw-alias-accent, #0071e3)')); });
          out.push(h('div', { key: 'stk', style: { marginTop: 12 } }, stk));
        }
        // ⑪ 源与时间跨度（sources 溯源＋time 轮数/landed_at 跨度；topology/graph 可为 null）。
        const srcD = (cm.sources && typeof cm.sources === 'object') ? cm.sources : {};
        const srcTime = cm.time || {};
        const tlD = (srcTime.landed_at && typeof srcTime.landed_at === 'object') ? srcTime.landed_at : {};
        const srcRows = [];
        if (isNum(srcD.harvest)) srcRows.push([t.srcHarvest, String(srcD.harvest)]);
        if (srcD.topology && typeof srcD.topology === 'object') srcRows.push([t.srcTopology, (isNum(srcD.topology.nodes) ? srcD.topology.nodes : '—') + ' / ' + (isNum(srcD.topology.edges) ? srcD.topology.edges : '—')]);
        if (srcD.graph && typeof srcD.graph === 'object') srcRows.push([t.srcGraph, (isNum(srcD.graph.nodes) ? srcD.graph.nodes : '—') + ' / ' + (isNum(srcD.graph.edges) ? srcD.graph.edges : '—')]);
        if (isNum(srcD.criteria)) srcRows.push([t.srcCriteria, String(srcD.criteria)]);
        if (isNum(srcTime.rounds)) srcRows.push([t.timeRounds, String(srcTime.rounds)]);
        if (tlD.min != null || tlD.max != null) srcRows.push([t.timeLandedRange, (tlD.min != null ? String(tlD.min) : '—') + ' → ' + (tlD.max != null ? String(tlD.max) : '—')]);
        if (srcRows.length) {
          const srk = [h('div', { key: 'hd', style: TOKEN.label }, t.srcTitle)];
          srcRows.forEach(function (row, i) {
            srk.push(h('div', { key: 'sr' + i, style: TOKEN.statRow }, [
              h('span', { key: 'k', style: TOKEN.statKey }, row[0]),
              h('span', { key: 'v', style: TOKEN.statVal }, row[1]),
            ]));
          });
          out.push(h('div', { key: 'srk', style: { marginTop: 12 } }, srk));
        }
        return out.length ? h('div', null, out) : null;
      };
      // R487 复用候选三档显影：累积（待消费）/泛化（待提炼）/休眠（存量）——该消费什么的直接答案。
      // 灵枢铁律：零图；数字是线索不是承重证明；缺数显「—」或整段隐藏，不造假、不硬凑。
      const renderCandidatesBody = function (cd, t) {
        if (!cd || typeof cd !== 'object') return null;
        if (cd.available === false) return null;
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const acc = Array.isArray(cd.accumulate) ? cd.accumulate : [];
        const gen = Array.isArray(cd.generalize) ? cd.generalize : [];
        const out = [];
        // ⓪ 总览：当前轮次＋三档计数。
        out.push(h('div', { key: 'ov', style: { marginBottom: 10 } }, [
          h('div', { key: 'rd', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.candCurrentRound),
            h('span', { key: 'v', style: TOKEN.statVal }, isNum(cd.current_round) ? String(cd.current_round) : '—'),
          ]),
          h('div', { key: 'ac', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.candAccumulate),
            h('span', { key: 'v', style: TOKEN.statVal }, isNum(cd.accumulate_total) ? String(cd.accumulate_total) : '—'),
          ]),
          h('div', { key: 'gn', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.candGeneralize),
            h('span', { key: 'v', style: TOKEN.statVal }, isNum(cd.generalize_total) ? String(cd.generalize_total) : '—'),
          ]),
          h('div', { key: 'dm', style: TOKEN.statRow }, [
            h('span', { key: 'k', style: TOKEN.statKey }, t.candDormant),
            h('span', { key: 'v', style: TOKEN.statVal }, isNum(cd.dormant_total) ? String(cd.dormant_total) : '—'),
          ]),
        ]));
        // ① 累积·待消费（可直接复用消费）。
        if (acc.length) {
          const accKids = [h('div', { key: 'hd', style: TOKEN.label }, t.candAccumulate)];
          acc.slice(0, 10).forEach(function (c, i) {
            accKids.push(h('div', { key: 'a' + i, style: TOKEN.sampleRow }, [
              h('span', { key: 'b', style: Object.assign({}, TOKEN.badge, { color: 'var(--dsw-alias-accent, #0071e3)' }) }, String(c.ref || '—')),
              h('span', { key: 'x', style: TOKEN.sampleText, title: JSON.stringify(c) },
                (isNum(c.stage) ? 'S' + c.stage : '—') + ' · ' + (isNum(c.age_rounds) ? c.age_rounds + (t.candRounds || '') : '—')
                + (c.gv_verified ? ' ✓GV' : '') + (c.gv_practice ? ' ✓P' : '') + (c.stuck ? ' ⚠' : '')),
            ]));
          });
          out.push(h('div', { key: 'acc', style: { marginBottom: 10 } }, accKids));
        }
        // ② 泛化·待提炼（高复用计数，可泛化为判据/模式）。
        if (gen.length) {
          const genKids = [h('div', { key: 'hd', style: TOKEN.label }, t.candGeneralize)];
          gen.slice(0, 10).forEach(function (c, i) {
            genKids.push(h('div', { key: 'g' + i, style: TOKEN.sampleRow }, [
              h('span', { key: 'b', style: Object.assign({}, TOKEN.badge, { color: 'var(--dsw-alias-state-success-primary, #2da44e)' }) }, String(c.ref || '—')),
              h('span', { key: 'x', style: TOKEN.sampleText, title: JSON.stringify(c) },
                (isNum(c.count) ? '×' + c.count : '—') + ' · ' + (isNum(c.stage) ? 'S' + c.stage : '—')
                + (c.gv_verified ? ' ✓GV' : '') + (c.gv_practice ? ' ✓P' : '')),
            ]));
          });
          out.push(h('div', { key: 'gen', style: { marginBottom: 10 } }, genKids));
        }
        // ③ 休眠存量（不逐条列——只报总数）。
        if (isNum(cd.dormant_total) && cd.dormant_total > 0) {
          out.push(h('div', { key: 'dmt', style: TOKEN.ironNote }, t.candDormant + ': ' + cd.dormant_total));
        }
        return out.length ? h('div', null, out) : null;
      };
      const cardBodies = {
        gate: gateReadable ? renderGateBody(gateDataRaw, t) : null,
        brief: briefData ? renderBriefBody(briefData, t) : null,
        pending: (pendingData && typeof pendingData === 'object')
          ? renderObjectBody(pendingData, t, pendingLabels, ['ok'], null, { pending: PENDING_META }) : null,
        debts: debtsData ? renderObjectBody(debtsData, t, debtLabels, ['ok'], { entries: 8 }, { entries: DEBTS_META }) : null,
        tasks: tasksData ? renderObjectBody(tasksData, t, taskLabels, ['ok'], { items: 10 }, { items: TASKS_META }) : null,
        insights: renderInsightList(insightsData),
        lessons: renderLessonList(lessonsData),
        insightStats: renderStatsBody(statsData),
        cognitionMap: cognitionMapData ? renderCognitionMapBody(cognitionMapData, t) : null,
        candidates: candidatesData ? renderCandidatesBody(candidatesData, t) : null,
      };

      // R432 灵枢外壳：sidebar 索引＋点击切视图＋breadcrumb 头（借灵枢 .shell/.sidebar/.brand/.workspace 骨）。
      // 视图切换非分页、非页内滚动——main 只渲染当前分区；指标/动作带为恒显状态条（保 R429 L0 动作层恒显）。
      // R431 自述性元文字排除：hero 副题行＋「怎么用」指南卡已移除——面板呈现数据与导航，不叙述自身。
      // L0 动作带：err/pending/overdue 聚合＋chip 点击切视图定位（恒显状态条顶层）。
      // 工作台重构 A5：gating 改 state.data 真值——ready 或 stale（保旧数据）都渲染；
      // 首载无数据不渲染（strip 走骨架占位，不假带）。
      const bandNode = state.data
        ? renderActionBand(t, {
            err: gateReadable ? gateDataRaw.n_err : null,
            pending: pendingCount,
            overdue: debtsOverdue,
          }, focusCard)
        : null;

      // 分区白话标签＋策展定位句（R435：改读 PANEL_VIEWS，与工具面 TOOL_GROUPS 解耦）。
      const sectionLabel = function (gk) {
        const v = PANEL_VIEWS.filter(function (x) { return x.key === gk; })[0];
        return v ? (t[v.labelKey] || gk) : gk;
      };
      const sectionTagline = function (gk) {
        const v = PANEL_VIEWS.filter(function (x) { return x.key === gk; })[0];
        return (v && v.taglineKey) ? (t[v.taglineKey] || '') : '';
      };

      // sidebar：brand＋nav-caption＋分区索引（点击切视图）＋底部数据时间（新鲜度证据）。
      const sidebar = h('aside', { style: TOKEN.sidebar },
        h('div', { style: TOKEN.brand },
          h('span', { style: TOKEN.mark, 'aria-hidden': true }, '知'),
          h('span', { style: TOKEN.brandText },
            h('span', { style: TOKEN.brandName }, t.label),
            h('small', { style: TOKEN.brandSub }, t.brandSub))),
        h('div', { style: TOKEN.navCaption }, t.navCaption),
        h('nav', { 'aria-label': t.navLabel, style: TOKEN.nav },
          PANEL_VIEWS.map(function (v) {
            const gk = v.key;
            const active = activeView === gk;
            return h('button', {
              key: gk,
              type: 'button',
              'aria-current': active ? 'true' : undefined,
              onClick: function () { setActiveView(gk); },
              className: 'sc-navbtn' + (active ? ' sc-on' : ''),
              style: TOKEN.navBtn,
            }, [
              h('span', {
                key: 'ic', 'aria-hidden': true,
                style: { display: 'flex', alignItems: 'center', flexShrink: 0 },
                dangerouslySetInnerHTML: { __html: SC_ICON_SVG[v.iconKey] || '' },
              }),
              h('span', { key: 'lb' }, sectionLabel(gk)),
            ]);
          })),
        d.at ? h('div', { style: TOKEN.sidebarBottom }, t.dataAt + ' ' + fmtStamp(d.at, t)) : null);

      // workspace 头：breadcrumb（工程认知 / 当前分区）＋通道点＋刷新（借灵枢 header 骨）。
      const wsHeader = h('header', { style: TOKEN.wsHeader },
        h('div', { style: TOKEN.breadcrumb },
          // R441 双向导航：钻入子视图时面包屑头为「← 闭环总览」（点击返回主地图）；在总览时显品牌名。进入（下钻）与返回（面包屑）贯通。
          (activeView !== 'loops')
            ? h('button', {
                type: 'button',
                className: 'sc-crumb',
                onClick: function () { setActiveView('loops'); },
                title: t.viewLoops,
                style: {
                  border: 'none', background: 'transparent', padding: 0,
                  font: 'inherit', fontSize: 'inherit',
                  display: 'inline-flex', alignItems: 'center', gap: 3, flexShrink: 0,
                },
              }, '← ' + (t.viewLoops || ''))
            : h('span', null, t.label),
          h('span', { style: TOKEN.crumbSep, 'aria-hidden': true }, '/'),
          h('span', { style: TOKEN.crumbCurrent }, sectionLabel(activeView))),
        h('div', { style: TOKEN.headerRight },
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
          // 工作台重构 A6：刷新在途指示——按钮旁小 shimmer 点（弱在场、不抢戏；
          // title/aria 与 t.reloading 同源；sc-skel 类借 shimmer 动画，reduced-motion 下静止）。
          state.reloading
            ? h('span', {
                key: 'rl', className: 'sc-skel',
                style: Object.assign({}, TOKEN.dot),
                role: 'img', 'aria-label': t.reloading, title: t.reloading,
              })
            : null,
          h('button', {
            type: 'button',
            // UX 审查（low）：loading 期禁用，防快速连点并发 fetch 竞态（旧响应后到覆盖新响应）。
            // 工作台重构 A6：条件扩为 loading||reloading——后台刷新在途同样禁连点（同根因）。
            disabled: (state.phase === 'loading' || !!state.reloading),
            style: Object.assign({}, TOKEN.button, (state.phase === 'loading' || !!state.reloading) ? { opacity: 0.5, cursor: 'default' } : {}),
            onClick: function () { load(); },
          }, t.refresh)));

      // 工作台重构 A5：恒定框架——state.data 存在即渲染真实 strip（ready 或 stale 都渲染）；
      // 首载无数据 → 骨架占位条（shimmer 磁贴），不塌成 null 致布局跳变。
      const strip = state.data
        ? h('div', { style: TOKEN.strip }, bandNode, metricsRow, nowRow)
        : skeletonStrip(t);

      // R435 视图定位句（策展·显式骨架）：每视图一句，置于主区顶。
      const taglineNode = (function () {
        const tg = sectionTagline(activeView);
        return tg ? h('div', { style: TOKEN.viewTagline }, tg) : null;
      })();

      // R436 螺旋总览＝真闭环：实践→四步→五类→治理→验证→回流→自感知，挂四层投影骨干＋承重对账。
      // 读数由 cognition_map 聚合——缺数显「—」不造假；邻接边≠承重，数字是线索。
      const spiralNode = (function () {
        const cm = cognitionMapData || {};
        const sk = cm.skeleton || {};
        const fr = cm.fruits || {};
        const gr = sk.growth_classes || {};
        const bb = cm.backbone || {};
        const ver = cm.verification || {};
        const net = cm.network || {};
        const src = cm.sources || {};
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const num = function (x) { return isNum(x) ? String(x) : '—'; };
        const pct = function (x) { return isNum(x) ? (x * 100).toFixed(1) + '%' : '—'; };
        const stage = function (label, value, sub) {
          return h('div', { key: label, style: TOKEN.spiralStage }, [
            h('div', { key: 'l', style: TOKEN.spiralStageLabel }, label),
            h('div', { key: 'v', style: TOKEN.spiralStageValue }, value),
            sub ? h('div', { key: 's', style: TOKEN.spiralStageSub }, sub) : null,
          ]);
        };
        const arrow = function (k) {
          return h('span', { key: k, 'aria-hidden': true, style: TOKEN.spiralArrow }, '→');
        };
        const growthTotal = isNum(gr.N) ? (gr.N + (gr.M || 0) + (gr.D || 0) + (gr.C || 0) + (gr.R || 0)) : null;
        const loopStages = [
          stage(t.viewPractice, num(fr.total), null),
          arrow('la1'),
          stage(t.stageFourStep, t.fourStepDesc, null),
          arrow('la2'),
          stage(t.stageFiveClass, num(growthTotal), 'N·M·D·C·R'),
          arrow('la3'),
          stage(t.viewGovernance, num(src.criteria), null),
          arrow('la4'),
          stage(t.stageVerify, pct(ver.landed_rate), isNum(fr.landed) ? (t.landedMark + ' ' + fr.landed) : null),
          arrow('la5'),
          stage(t.spiralFeedback, num(gr.R), t.gR),
          arrow('la6'),
          stage(t.stageSelfAware, 'S0–S3', 'ρ'),
        ];
        const layerDefs = [
          { name: t.layerMechMap, d: bb.mechanism_map, aKey: 'families', bKey: 'slots', aUnit: t.unitsFamilies, bUnit: t.unitsSlots },
          { name: t.layerTopology, d: bb.topology, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerLattice, d: bb.lattice, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerCogGraph, d: bb.cognition_graph, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
        ];
        const backboneChips = layerDefs.map(function (L, i) {
          const d = L.d || {};
          const a = d[L.aKey], b = d[L.bKey];
          const val = (L.d == null) ? '—'
            : ((isNum(a) ? a + ' ' + L.aUnit : '—') + (isNum(b) ? ' / ' + b + ' ' + L.bUnit : ''));
          return h('div', { key: i, style: TOKEN.backboneChip }, [
            h('div', { key: 'n', style: TOKEN.backboneChipName }, L.name),
            h('div', { key: 'v', style: TOKEN.backboneChipVal }, val),
          ]);
        });
        const bearing = Array.isArray(sk.families_bearing) ? sk.families_bearing : [];
        const reconParts = [];
        if (isNum(ver.landed_rate)) reconParts.push(t.reconLanded + ' ' + pct(ver.landed_rate));
        if (bearing.length) reconParts.push(t.reconBearing + ' ' + bearing.length);
        if (isNum(net.components)) reconParts.push(t.reconConnect + ' ' + net.components + ' / ' + (isNum(net.isolated) ? net.isolated : '—'));
        return h('div', { style: TOKEN.spiralWrap }, [
          h('div', { key: 'loop', style: TOKEN.spiralRing }, [
            h('div', { key: 'rt', style: Object.assign({}, TOKEN.spiralRingTitle, { color: 'var(--dsw-alias-accent, #0071e3)' }) }, t.loopTitle),
            h('div', { key: 'rs', style: TOKEN.spiralStages }, loopStages),
          ]),
          h('div', { key: 'bb', style: TOKEN.spiralRing }, [
            h('div', { key: 'rt', style: TOKEN.spiralRingTitle }, t.backboneTitle),
            h('div', { key: 'row', style: TOKEN.backboneRow }, backboneChips),
            null,
          ]),
          h('div', { key: 'recon', style: TOKEN.spiralCanal }, reconParts.length ? reconParts.join(' · ') : '—'),
        ]);
      })();

      // R440 闭环总览：主地图——骨架基座（恒久抽象阶梯）＋十三环仪表盘＋六套层级速览。
      // 纪律：零图，全卡＋徽标＋横档；读数取 cognition_map 聚合，缺数显「—」不造假；
      // 上栏＝有面板载体（registry/视图事实），未上栏＝载体存于仓库尚未面板化；数字是线索不是承重证明。
      const loopsNode = (function () {
        const cm = cognitionMapData || {};
        const sk = cm.skeleton || {};
        const fr = cm.fruits || {};
        const gr = sk.growth_classes || {};
        const bb = cm.backbone || {};
        const ab = cm.abstraction || {};
        const src = cm.sources || {};
        const ver = cm.verification || {};
        const acc = 'var(--dsw-alias-accent, #0071e3)';
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const num = function (x) { return isNum(x) ? String(x) : '—'; };
        const pct = function (x) { return isNum(x) ? (x * 100).toFixed(1) + '%' : '—'; };
        const growthTotal = isNum(gr.N) ? (gr.N + (gr.M || 0) + (gr.D || 0) + (gr.C || 0) + (gr.R || 0)) : null;
        const out = [];
        // ① 骨架基座：恒久抽象阶梯（五段：具体实例→最根本原则）。阶段名恒久（I18N 常量），数字活占位；缺源显「—」。
        const ladder = Array.isArray(ab.ladder) ? ab.ladder : [];
        const stName = {
          fruit: t.absFruit, cognition: t.absCognition, criterion: t.absCriterion,
          family: t.absFamily, mother_rule: t.absMother,
        };
        if (ladder.length) {
          out.push(h('div', { key: 'lad', style: TOKEN.spiralRing }, [
            h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.loopsSkeletonTitle),
            h('div', { key: 'row', style: TOKEN.backboneRow }, ladder.map(function (st, i) {
              const isMother = st.stage === 'mother_rule';
              const c = isNum(st.count) ? st.count : null;
              return h('div', {
                key: i,
                style: Object.assign({}, TOKEN.backboneChip, isMother ? { border: '1px solid ' + acc } : null),
              }, [
                h('div', { key: 'n', style: Object.assign({}, TOKEN.backboneChipName, isMother ? { color: acc } : null) }, stName[st.stage] || st.stage),
                h('div', { key: 'v', style: Object.assign({}, TOKEN.backboneChipVal, isMother ? { color: acc } : null) }, (c == null) ? '—' : String(c)),
                st.stage === 'fruit'
                  ? h('div', { key: 'l', style: Object.assign({}, TOKEN.backboneChipName, { marginTop: 2 }) },
                    (isNum(st.landed) ? t.landedMark + ' ' + st.landed : '—'))
                  : null,
              ]);
            })),
            null,
          ]));
        }
        // ② 闭环仪表盘：十三闭环。每环＝上栏徽标＋环名＋载体＋读数＋下钻（切对应视图）。
        // 上栏＝有面板载体（registry/视图事实）；未上栏＝载体存于仓库尚未面板化。读数取 cognition_map，缺显「—」。
        const loops = [
          { nameKey: 'loopPractice', carrier: 'practice', on: true, drill: 'practice', read: num(fr.total) },
          { nameKey: 'loopSpiral', carrier: 'spiral', on: true, drill: 'loops', read: pct(ver.landed_rate) },
          { nameKey: 'loopGovernance', carrier: 'gate · disposition', on: true, drill: 'governance', read: num(src.criteria) },
          { nameKey: 'loopHarvest', carrier: 'harvest-queue', on: true, drill: 'cognition', read: '—' },
          { nameKey: 'loopCogGrowth', carrier: 'growth-ledger', on: true, drill: 'cognition', read: (growthTotal == null) ? '—' : String(growthTotal) },
          { nameKey: 'loopLifecycle', carrier: 'state.json', on: true, drill: 'cognition', read: '—' },
          { nameKey: 'loopMetaDistill', carrier: 'cognition-graph', on: true, drill: 'cognition', read: num((bb.cognition_graph || {}).nodes) },
          { nameKey: 'loopContradiction', carrier: 'contradictions.md', on: false, drill: null, read: '—' },
          { nameKey: 'loopKnowledgeAction', carrier: 'references/71', on: false, drill: null, read: '—' },
          { nameKey: 'loopPatternGov', carrier: 'references/115–117', on: false, drill: null, read: '—' },
          { nameKey: 'loopCapacityGov', carrier: 'references/100–102', on: false, drill: null, read: '—' },
          { nameKey: 'loopRecurError', carrier: 'references/65', on: false, drill: null, read: '—' },
          { nameKey: 'loopCogTransfer', carrier: 'references/66', on: false, drill: null, read: '—' },
        ];
        const dashKids = [h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.loopsDashTitle)];
        loops.forEach(function (L, i) {
          const rowKids = [
            h('span', {
              key: 'st',
              style: Object.assign({}, TOKEN.badge, L.on
                ? { color: acc, border: '1px solid ' + acc }
                : { color: 'var(--dsw-alias-label-tertiary, gray)', border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.28))' }),
            }, L.on ? t.loopOnPanel : t.loopOffPanel),
            h('span', { key: 'nm', style: Object.assign({}, TOKEN.bandLabel, { flex: '0 0 100px', fontSize: 12 }) }, t[L.nameKey] || L.nameKey),
            h('span', { key: 'cr', style: Object.assign({}, TOKEN.caption, { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }), title: L.carrier }, L.carrier),
            h('span', Object.assign({ key: 'rd', style: Object.assign({}, TOKEN.bandCount, { minWidth: 44 }) }, L.drill ? {
              role: 'button', tabIndex: 0, cursor: 'pointer', textDecoration: 'underline dotted',
              title: t.loopDrill || '',
              onClick: function () { setActiveView(L.drill); },
              onKeyDown: function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setActiveView(L.drill); } },
            } : {}), L.read),
          ];
          if (L.drill) {
            rowKids.push(h('button', {
              key: 'dr',
              type: 'button',
              style: Object.assign({}, TOKEN.button, { padding: '2px 10px', fontSize: 11, flexShrink: 0 }),
              onClick: function () { setActiveView(L.drill); },
            }, t.loopDrill + ' →'));
          }
          dashKids.push(h('div', { key: i, style: TOKEN.bandRow }, rowKids));
        });
        dashKids.push(h('div', { key: 'note', style: Object.assign({}, TOKEN.caption, { marginTop: 8 }) }, t.loopsDashNote));
        out.push(h('div', { key: 'dash', style: TOKEN.spiralRing }, dashKids));
        // ③ 层级速览：六套层级（名＋结构描述）。详情在认知视图（⑦⑨⑩），此处只铺地图。
        const layKeys = ['loopsLaySkeleton', 'loopsLayBackbone', 'loopsLayLadder', 'loopsLayObs', 'loopsLayLifecycle', 'loopsLayFruits'];
        out.push(h('div', { key: 'lays', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.loopsLayersTitle),
          h('div', { key: 'row', style: TOKEN.badgeRow }, layKeys.map(function (k, i) {
            return h('span', { key: i, style: Object.assign({}, TOKEN.badge, { borderRadius: 8, whiteSpace: 'normal', textAlign: 'left', lineHeight: 1.5, padding: '4px 10px', fontWeight: 500 }) }, t[k] || k);
          })),
        ]));
        // ④ 外部理论吸收记录（R442 挖掘）：《实践—抽象—控制论收束体系》对照映射。
        // 历史记录非活读数：映射此前沉于冷存 references/118、未面板化，此处挖掘呈现到主地图。
        // 双语常量随 lang 选择（与 I18N 内联字典同基语言）；诚实边界：背景机理、不声称全量吸收。
        (function () {
          const R = ABSORPTION_RECORD;
          if (!R || !Array.isArray(R.rows)) return;
          const ap = function (x) { return (x && (x[lang] || x.zh)) || ''; };
          const kids = [
            h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, ap(R.title)),
            h('div', { key: 'meta', style: Object.assign({}, TOKEN.caption, { marginBottom: 4 }) }, ap(R.theory) + ' · ' + ap(R.rounds)),
            h('div', { key: 'depth', style: Object.assign({}, TOKEN.caption, { marginBottom: 8 }) }, ap(R.depth)),
            h('div', { key: 'ml', style: Object.assign({}, TOKEN.bandLabel, { margin: '4px 0' }) }, ap(R.mapLabel)),
          ];
          R.rows.forEach(function (row, i) {
            const isFull = row.v === 'full';
            kids.push(h('div', { key: 'r' + i, style: { display: 'flex', alignItems: 'flex-start', gap: 8, padding: '3px 0' } }, [
              h('span', {
                key: 'v',
                style: Object.assign({}, TOKEN.badge, { flexShrink: 0 }, isFull
                  ? { color: acc, border: '1px solid ' + acc }
                  : { color: 'var(--dsw-alias-label-tertiary, gray)', border: '1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.28))' }),
              }, isFull ? ap(R.verdictFull) : ap(R.verdictPartial)),
              h('span', { key: 't', style: { fontSize: 12, lineHeight: 1.55, flex: 1, minWidth: 0 } }, [
                h('span', { key: 'c', style: { fontWeight: 500 } }, ap(row.c)),
                h('span', { key: 'ar', style: { opacity: 0.55, padding: '0 5px' } }, '↔'),
                h('span', { key: 'k', style: { opacity: 0.92 } }, ap(row.k)),
              ]),
            ]));
          });
          kids.push(h('div', { key: 'il', style: Object.assign({}, TOKEN.bandLabel, { margin: '8px 0 4px' }) }, ap(R.incLabel)));
          R.increments.forEach(function (inc, i) {
            kids.push(h('div', { key: 'inc' + i, style: Object.assign({}, TOKEN.caption, { padding: '1px 0', lineHeight: 1.5 }) }, '· ' + ap(inc)));
          });
          kids.push(h('div', { key: 'src', style: Object.assign({}, TOKEN.caption, { marginTop: 8, opacity: 0.72 }) }, ap(R.source)));
          out.push(h('div', { key: 'abs', style: TOKEN.spiralRing }, kids));
        })();
        return out.length ? h('div', { style: TOKEN.spiralWrap }, out) : null;
      })();

      // —— 工作台重构 B1：认知网络视图（零 SVG 铁律：卡＋横档＋徽标＋流程条，
      // 与 renderCognitionMapBody 纪律同源）。数据全取 cognition_map 聚合（cognitionMapData）；
      // 缺数显引导卡，不假绿。字段名对齐端点实况：network 段＝kinds_top/edge_types_top/
      // components/isolated/key_nodes（无节点/边总数字样——节点/边计数取 sources.graph，缺即「—」，不造假）。
      const networkNode = (function () {
        if (!cognitionMapData) {
          return h('div', { className: 'sc-card', style: TOKEN.card },
            h('div', { style: Object.assign({}, TOKEN.caption, { lineHeight: 1.8 }) }, t.noSection));
        }
        const cm = cognitionMapData;
        const bb = cm.backbone || {};
        const nw = cm.network || {};
        const src = cm.sources || {};
        const ver = cm.verification || {};
        const fr = cm.fruits || {};
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const num = function (x) { return isNum(x) ? String(x) : '—'; };
        const pct = function (x) { return isNum(x) ? (x * 100).toFixed(1) + '%' : '—'; };
        const out = [];
        // ① 骨干四层投影（机制族/拓扑/格阵/认知图；缺数显「—」）。
        const layerDefs = [
          { name: t.layerMechMap, d: bb.mechanism_map, aKey: 'families', bKey: 'slots', aUnit: t.unitsFamilies, bUnit: t.unitsSlots },
          { name: t.layerTopology, d: bb.topology, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerLattice, d: bb.lattice, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
          { name: t.layerCogGraph, d: bb.cognition_graph, aKey: 'nodes', bKey: 'edges', aUnit: t.unitsNodes, bUnit: t.unitsEdges },
        ];
        out.push(h('div', { key: 'bb', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.backboneTitle),
          h('div', { key: 'row', style: TOKEN.backboneRow }, layerDefs.map(function (L, i) {
            const ld = L.d || {};
            const a = ld[L.aKey], b = ld[L.bKey];
            const val = (L.d == null) ? '—'
              : ((isNum(a) ? a + ' ' + L.aUnit : '—') + (isNum(b) ? ' / ' + b + ' ' + L.bUnit : ''));
            return h('div', { key: i, style: TOKEN.backboneChip }, [
              h('div', { key: 'n', style: TOKEN.backboneChipName }, L.name),
              h('div', { key: 'v', style: TOKEN.backboneChipVal }, val),
            ]);
          })),
        ]));
        // ② 网络总览：节点/边计数取 sources.graph（认知图）；components/isolated 取 network 段；缺显「—」。
        const gsrc = (src.graph && typeof src.graph === 'object') ? src.graph : {};
        out.push(h('div', { key: 'ov', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.netOverviewTitle),
          h('div', { key: 'row', style: TOKEN.badgeRow }, [
            h('span', { key: 'nd', style: TOKEN.badge }, t.unitsNodes + ' ' + num(gsrc.nodes)),
            h('span', { key: 'ed', style: TOKEN.badge }, t.unitsEdges + ' ' + num(gsrc.edges)),
            h('span', { key: 'cp', style: TOKEN.badge }, t.netComponents + ' ' + num(nw.components)),
            h('span', { key: 'is', style: TOKEN.badge }, t.netIsolated + ' ' + num(nw.isolated)),
          ]),
        ]));
        // ③ hub 短句列表（key_nodes＝[[id, 短句≤60字, deg, assoc],…]；R490 hub 携关联数 deg 与邻接条目 assoc——指标＋拆解，详见 HubNodeItem）。
        const hubs = Array.isArray(nw.key_nodes)
          ? nw.key_nodes.filter(function (r) { return Array.isArray(r) && r[0] != null; })
          : [];
        if (hubs.length) {
          out.push(h('div', { key: 'hubs', style: TOKEN.spiralRing }, [
            h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.netKeyNodesLabel),
            // R489 神经深挖：hub 节点＝可下钻项；R490 喂饱关联横跳＋指标拆解（deg＝关联数指标，assoc＝邻接条目＝指标之源）。
            hubs.map(function (r, i) {
              return h(HubNodeItem, { key: 'h' + i, id: r[0], desc: r[1], deg: r[2], assoc: r[3], t: t });
            }),
          ]));
        }
        // ④ 提取→落地流（策展流程条：实践→收割→吸收→ generalize→SOP 化→回流；
        // 复用 spiralNode stage/arrow 样式骨架；静态策展文案，不造数字）。
        const flowStages = [
          { k: 'f1', label: t.netFlowPractice, desc: t.netFlowDPractice },
          { k: 'f2', label: t.netFlowHarvest, desc: t.netFlowDHarvest },
          { k: 'f3', label: t.netFlowAbsorb, desc: t.netFlowDAbsorb },
          { k: 'f4', label: t.netFlowGeneralize, desc: t.netFlowDGeneralize },
          { k: 'f5', label: t.netFlowSop, desc: t.netFlowDSop },
          { k: 'f6', label: t.netFlowReflow, desc: t.netFlowDReflow },
        ];
        const flowKids = [h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.netFlowTitle)];
        const flowRow = [];
        flowStages.forEach(function (s, i) {
          if (i > 0) flowRow.push(h('span', { key: 'a' + i, 'aria-hidden': true, style: TOKEN.spiralArrow }, '→'));
          flowRow.push(h('div', { key: s.k, style: TOKEN.spiralStage }, [
            h('div', { key: 'l', style: TOKEN.spiralStageLabel }, s.label),
            s.desc ? h('div', { key: 's', style: TOKEN.spiralStageSub }, s.desc) : null,
          ]));
        });
        flowKids.push(h('div', { key: 'rs', style: TOKEN.spiralStages }, flowRow));
        out.push(h('div', { key: 'flow', style: TOKEN.spiralRing }, flowKids));
        // ⑤ 落地率（verification.landed_rate → 百分比；fruits 落地/总数为佐证；
        // 比率缺失不假绿——徽标回落中性色显「—」）。
        out.push(h('div', { key: 'lr', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.dimLandRate),
          h('div', { key: 'row', style: TOKEN.badgeRow }, [
            h('span', {
              key: 'p',
              style: Object.assign({}, TOKEN.badge, isNum(ver.landed_rate)
                ? { color: 'var(--dsw-alias-state-success-primary, #2da44e)' } : {}),
            }, t.reconLanded + ' ' + pct(ver.landed_rate)),
            h('span', { key: 'c', style: TOKEN.badge },
              (isNum(fr.landed) ? fr.landed : '—') + ' / ' + (isNum(fr.total) ? fr.total : '—')),
          ]),
        ]));
        return h('div', { style: TOKEN.spiralWrap }, out);
      })();

      // —— 工作台重构 B2：固化结构视图——沉淀下来的有效认知结构载体：
      // ①五类账 ②承重族 ③格阵与格位（判据层统计）④SOP 范式策展卡
      //（静态 truthful 文案：描述插件已固化的结构载体，不造数字）。cognitionMapData 缺→引导卡。
      const structureNode = (function () {
        if (!cognitionMapData) {
          return h('div', { className: 'sc-card', style: TOKEN.card },
            h('div', { style: Object.assign({}, TOKEN.caption, { lineHeight: 1.8 }) }, t.noSection));
        }
        const cm = cognitionMapData;
        const sk = cm.skeleton || {};
        const bb = cm.backbone || {};
        const gr = sk.growth_classes || {};
        const isNum = function (x) { return (typeof x === 'number' && isFinite(x)); };
        const num = function (x) { return isNum(x) ? String(x) : '—'; };
        const out = [];
        // ① 五类账（N/M/D/C/R——果实分类学；计数，缺显「—」）。
        const gDefs = [
          { k: 'N', label: t.gN, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'M', label: t.gM, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'D', label: t.gD, color: 'var(--dsw-alias-label-secondary, inherit)' },
          { k: 'C', label: t.gC, color: 'var(--dsw-alias-accent, #0071e3)' },
          { k: 'R', label: t.gR, color: 'var(--dsw-alias-negative, #ff453a)' },
        ];
        out.push(h('div', { key: 'gr', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.growthTitle),
          h('div', { key: 'row', style: TOKEN.badgeRow }, gDefs.map(function (g, i) {
            const v = gr[g.k];
            return h('span', { key: i, style: Object.assign({}, TOKEN.badge, { color: g.color }) },
              g.label + ' ' + (isNum(v) ? v : '—'));
          })),
        ]));
        // ② 承重族（families_bearing＝[[名,成员,边度],…]；双前四分位才标——判不出承重显「—」，不造承重）。
        const bearing = Array.isArray(sk.families_bearing) ? sk.families_bearing : [];
        out.push(h('div', { key: 'brg', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.structBearingTitle),
          bearing.length
            ? h('div', { key: 'row', style: TOKEN.badgeRow }, bearing.map(function (row, i) {
                const name = Array.isArray(row) ? String(row[0]) : String(row);
                const sub = (Array.isArray(row) && isNum(row[1]) && isNum(row[2]))
                  ? ' ' + row[1] + '/' + row[2] : '';
                return h('span', { key: i, style: Object.assign({}, TOKEN.badge, { color: 'var(--dsw-alias-accent, #0071e3)' }) },
                  name + sub);
              }))
            : h('div', { key: 'empty', style: TOKEN.bandCount }, '—'),
        ]));
        // ③ 格阵与格位：lattice nodes/edges＋skeleton layers＋顶格＋机制角色＋族/方法计数（判据层统计）。
        const lat = bb.lattice || {};
        const skLay = (sk.layers && typeof sk.layers === 'object') ? sk.layers : {};
        const skLayKeys = Object.keys(skLay).filter(function (k) { return skLay[k] != null; });
        const skCell = Array.isArray(sk.cells_top)
          ? sk.cells_top.filter(function (r) { return Array.isArray(r) && isNum(r[1]); }) : [];
        const skMr = (sk.mech_role && typeof sk.mech_role === 'object') ? sk.mech_role : {};
        const skMrKeys = Object.keys(skMr).filter(function (k) { return isNum(skMr[k]); });
        const mrLabel = { infra: t.roleInfra, member: t.roleMember };
        const latKids = [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.structLatticeTitle),
          h('div', { key: 'row', style: TOKEN.badgeRow }, [
            h('span', { key: 'ln', style: TOKEN.badge }, t.unitsNodes + ' ' + num(lat.nodes)),
            h('span', { key: 'le', style: TOKEN.badge }, t.unitsEdges + ' ' + num(lat.edges)),
            isNum(sk.families) ? h('span', { key: 'lf', style: TOKEN.badge }, t.absFamily + ' ' + sk.families) : null,
            isNum(sk.methods) ? h('span', { key: 'lm', style: TOKEN.badge }, t.skelMethodsLabel + ' ' + sk.methods) : null,
          ]),
        ];
        if (skLayKeys.length) {
          latKids.push(h('div', { key: 'ly', style: Object.assign({}, TOKEN.caption, { margin: '6px 0 2px' }) }, t.skelLayersLabel));
          latKids.push(h('div', { key: 'lyb', style: TOKEN.badgeRow }, skLayKeys.map(function (lk) {
            return h('span', { key: lk, style: TOKEN.badge }, String(lk) + ' ' + skLay[lk]);
          })));
        }
        if (skCell.length) {
          latKids.push(h('div', { key: 'cl', style: Object.assign({}, TOKEN.caption, { margin: '6px 0 2px' }) }, t.skelCellsLabel));
          latKids.push(h('div', { key: 'clb', style: TOKEN.badgeRow }, skCell.map(function (r, i) {
            return h('span', { key: i, style: TOKEN.badge, title: String(r[0]) }, String(r[0]) + ' ' + r[1]);
          })));
        }
        if (skMrKeys.length) {
          latKids.push(h('div', { key: 'mr', style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) },
            t.skelMechRoleLabel + ': ' + skMrKeys.map(function (k) {
              return (mrLabel[k] || String(k)) + ' ' + skMr[k];
            }).join(' · ')));
        }
        out.push(h('div', { key: 'lat', style: TOKEN.spiralRing }, latKids));
        // ④ SOP 范式策展卡（静态 truthful 文案：描述插件已固化的结构载体；不造数字）。
        const sopLines = String(t.structSopList || '').split('\n').filter(function (s) { return s.trim(); });
        out.push(h('div', { key: 'sop', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.structSopTitle),
          sopLines.length
            ? h('div', null, sopLines.map(function (s, i) {
                return h('div', { key: i, style: Object.assign({}, TOKEN.caption, { padding: '2px 0', lineHeight: 1.6 }) }, '· ' + s.trim());
              }))
            : h('div', { key: 'e', style: TOKEN.bandCount }, '—'),
        ]));
        return h('div', { style: TOKEN.spiralWrap }, out);
      })();

      // —— 工作台重构 B3：能力·工具视图——插件能做什么：
      // ①对话工具目录（复用 renderToolGuide；数据＝d.tools 端点供数）
      // ②记忆机制卡 ③更新机制卡 ④数据通道卡（②③④静态 truthful 文案，不造数字）。
      const capabilitiesNode = (function () {
        // 静态列表卡：标题＋I18N 分行行＋可选脚注（可见文本全走 I18N，zh/en 对称）。
        const listCard = function (k, titleKey, listKey, noteKey) {
          const lines = String(t[listKey] || '').split('\n').filter(function (s) { return s.trim(); });
          const kids = [h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t[titleKey])];
          kids.push(lines.length
            ? h('div', { key: 'ls' }, lines.map(function (s, i) {
                return h('div', { key: i, style: Object.assign({}, TOKEN.caption, { padding: '2px 0', lineHeight: 1.6 }) }, '· ' + s.trim());
              }))
            : h('div', { key: 'e', style: TOKEN.bandCount }, '—'));
          if (noteKey && t[noteKey]) {
            kids.push(h('div', { key: 'nt', style: Object.assign({}, TOKEN.caption, { marginTop: 6, opacity: 0.85 }) }, t[noteKey]));
          }
          return h('div', { key: k, style: TOKEN.spiralRing }, kids);
        };
        const out = [];
        // ① 对话工具目录：renderToolGuide(t, d.tools||[])——端点供工具名数组；
        // 未供数时 renderToolGuide 返回 null → 引导文案回落（不造假目录）。
        const guide = renderToolGuide(t, (d && Array.isArray(d.tools)) ? d.tools : []);
        out.push(h('div', { key: 'tools', style: TOKEN.spiralRing }, [
          h('div', { key: 'hd', style: TOKEN.spiralRingTitle }, t.capToolsTitle),
          guide != null ? guide : h('div', { style: Object.assign({}, TOKEN.caption, { lineHeight: 1.7 }) }, t.noSection),
        ]));
        // ② 记忆机制（自有基础设施自足——不依赖外部记忆服务）。
        out.push(listCard('mem', 'capMemoryTitle', 'capMemoryList', 'capMemoryNote'));
        // ③ 更新机制（execute-all / rescan / selftest / 热载）。
        out.push(listCard('upd', 'capUpdateTitle', 'capUpdateList', null));
        // ④ 数据通道（端点＋段级容错＋root 解析）。
        out.push(listCard('chan', 'capChannelTitle', 'capChannelList', null));
        return h('div', { style: TOKEN.spiralWrap }, out);
      })();

      // 工作台重构 A4：渲染门控重写——恒定框架（侧栏/header/指标条恒在，本就在 mainContent 外），
      // 主区只换「内容体」：
      //   首载无数据 → 骨架屏（不再是一行文字）；
      //   首载失败无数据 → 错误卡（errTitle/errHint/retry 文案逐字保留，仍在框架内）；
      //   ready 或 stale 数据 → 内容体；刷新失败但仍有旧数据 → 顶部 stale 横幅（warn 边框＋数据时间＋重试）。
      // 错误面抛光：HTTP 错误按状态码给区分性诊断（不再只显 HTTP xxx）。
      const httpDiag = (function () {
        const s = state.httpStatus;
        if (s == null) return null;
        if (s === 404) return t.errDiag404;
        if (s === 401 || s === 403) return t.errDiag401;
        if (s >= 500) return t.errDiag5xx;
        return null;
      })();
      let mainContent;
      if (!state.data && state.phase === 'loading') {
        mainContent = skeletonMain(t);
      } else if (!state.data && state.phase === 'error') {
        mainContent = h('div', { className: 'sc-card', style: TOKEN.card },
          h('div', { style: Object.assign({}, TOKEN.error, { marginBottom: 6, fontWeight: 600 }) }, t.errTitle),
          h('div', { style: Object.assign({}, TOKEN.pre, { fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6 }) }, t.errHint),
          (httpDiag ? h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4, marginBottom: 2, fontWeight: 600, color: 'var(--dsw-alias-state-warn-primary, #bf8700)' }) }, httpDiag) : null),
          h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 6 }) }, String(state.error || '')),
          h('div', { style: { marginTop: 10 } },
            h('button', { type: 'button', style: TOKEN.button, onClick: function () { load(); } }, t.retry)));
      } else {
        const cards = registry.filter(function (c) {
          return c.group === activeView && !(c.optional && sections[c.key] == null);
        });
        const cardNodes = cards.map(function (c) {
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
            guide: c.guideKey ? (t[c.guideKey] || null) : null,
          });
        });
        // R488 设计收敛：loops＝环（spiral）＋骨架阶梯（loops）两段堆叠；cognition＝拓扑（network）＋卡栈；capabilities＝能力＋固化结构（structure）堆叠。
        // 定位句恒置主区顶（R435/R440 纪律不变）。
        let viewKids;
        if (activeView === 'loops') viewKids = [taglineNode, spiralNode, loopsNode];
        else if (activeView === 'cognition') viewKids = [taglineNode, networkNode].concat(cardNodes.length ? cardNodes : [h('div', { style: TOKEN.empty }, t.none)]);
        else if (activeView === 'capabilities') viewKids = [taglineNode, capabilitiesNode, structureNode];
        else viewKids = [taglineNode].concat(cardNodes.length ? cardNodes : [h('div', { style: TOKEN.empty }, t.none)]);
        // 工作台重构 A4：stale 横幅——刷新失败但仍有旧数据（warn 色边框＋数据时间＋重试；onClick=load）。
        const staleBanner = state.staleError
          ? h('div', {
              className: 'sc-card',
              style: Object.assign({}, TOKEN.card, { borderColor: 'var(--dsw-alias-state-warn-primary, #bf8700)' }),
            },
              h('div', {
                style: Object.assign({}, TOKEN.pre, {
                  fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6, fontWeight: 600,
                  color: 'var(--dsw-alias-state-warn-primary, #bf8700)',
                }),
              }, t.staleWarn + (d.at ? '（' + t.dataAt + ' ' + fmtStamp(d.at, t) + '）' : '')),
              h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, String(state.staleError || '')),
              h('div', { style: { marginTop: 8 } },
                h('button', { type: 'button', style: TOKEN.button, onClick: function () { load(); } }, t.retry)))
          : null;
        // R491 缓存横幅：端点回落磁盘缓存（root 未定/桥未就绪）时诚实标注「显示最近完整快照」＋生成时刻＋原因＋重试。
        // 与 staleBanner 同 warn 色系；缓存数据是补呈现、非假新鲜——时刻与原因皆真实。
        const cachedBanner = (d.cached && d.degraded)
          ? h('div', {
              className: 'sc-card',
              style: Object.assign({}, TOKEN.card, { borderColor: 'var(--dsw-alias-state-warn-primary, #bf8700)' }),
            },
              h('div', {
                style: Object.assign({}, TOKEN.pre, {
                  fontFamily: 'inherit', fontSize: 12, lineHeight: 1.6, fontWeight: 600,
                  color: 'var(--dsw-alias-state-warn-primary, #bf8700)',
                }),
              }, t.cachedWarn + (d.cachedAt ? '（' + t.dataAt + ' ' + fmtStamp(d.cachedAt, t) + '）' : '')),
              h('div', { style: Object.assign({}, TOKEN.caption, { marginTop: 4 }) }, String(d.degraded.reason || '')),
              h('div', { style: { marginTop: 8 } },
                h('button', { type: 'button', style: TOKEN.button, onClick: function () { load(); } }, t.retry)))
          : null;
        const banners = [staleBanner, cachedBanner].filter(Boolean);
        mainContent = h('div', { style: TOKEN.groupBlock },
          banners.length ? banners.concat(viewKids) : viewKids);
      }
      const main = h('main', { style: TOKEN.main }, mainContent);

      // R436 滚动修复：宿主容器若为 auto 高度，height:100% 链塌陷→主区被内容撑开无内滚动。
      // 改 100vh 给确定高度，主区（flex:1 minHeight:0 overflowY:auto）得以内滚动、侧栏恒固定。
      const rootStyle = {
        // R490 滚动健壮：100vh 在「宿主面板矮于视口」时把主区滚动条顶出可视区被裁（展开内容够不着）。
        // maxHeight:100% 令根高被宿主面板封顶（面板有定高→取面板高·面板 auto→不受限仍 100vh），
        // 主区（flex:1 minHeight:0 overflowY:auto）任一情形都内滚、滚动条可见可拖。
        height: '100vh', maxHeight: '100%', boxSizing: 'border-box',
        color: 'var(--dsw-alias-label-primary, inherit)',
        fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'PingFang SC', 'Helvetica Neue', 'Microsoft YaHei', sans-serif",
      };
      // R433 苹果风格：.sc-root 作用域样式（字体栈/细滚动条/悬浮/焦点环）随面板注入；类名前缀防泄漏宿主。
      return h('div', { ref: rootRef, className: 'sc-root', style: rootStyle },
        h('style', { dangerouslySetInnerHTML: { __html: SC_CSS } }),

        h('div', { style: TOKEN.shell },
          sidebar,
          h('div', { style: TOKEN.workspace }, wsHeader, strip, main)));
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
          // R429 侧栏徽标：label thunk 读模块级徽标仓（badgeLabel）——宿主每次投影重读，
          // locale 切换自动刷新；计数>0 →「工程认知 (n)」，否则素签（官方 thunk 语义，零新范式）。
          label: badgeLabel,
        }, Icon));
        // R429 ② 重发布器＋一次性引导读取（规格 §3.3.2/§3.4）：
        if (typeof republishSidebar !== 'function') {
          republishSidebar = function () {
            try {
              // 同 id 重注册＝cell 替换语义，不产生重复 occupant；
              // 目的仅是改变 registration set → 触发 slots/changed → 宿主再投影 → thunk 重读仓。
              ctx.slots.register({
                name: 'sidebar.panellist', id: 'sec-cognition', order: 30,
                label: badgeLabel,
              }, Icon);
            } catch (e) { /* 重注册失败：入口已在位，等自然投影（降级条款 §3.4.4） */ }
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
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main', key: 'sec-cognition',
        }, Panel));
      },
    };
  },
});
