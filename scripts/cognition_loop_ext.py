# -*- coding: utf-8 -*-
"""cognition_loop_ext · R360/R361 常规动作扩展（从 active_cognition_loop 抽出的外围控制器）。

被主模块在 ACTION_SPECS 定义后 update 进白名单；动作仍走同一校验/鉴权/收据/拓扑链。
抽出动机：加两个闭环动作后 active_cognition_loop.py 越过 1000 行软线；扩充点应按
职责（外围治理控制器）独立成模块，而不是继续膨胀主调度器或删注释凑行数。
"""
EXTRA_ACTIONS = {
    # R360：容量治理必须按轮进入常规动作链，否则台账只在人手跑时更新（R359仍落后16轮）。
    # --auto dry=False 才记账；策略治理，R359实跑 reclaim_bytes=0/migrate_bytes=0。
    "budget_refresh": {
        "script": "scripts/budget_governor.py",
        "args": ["--root", ".", "--auto", "--note", "regular-round-capacity-observation"],
        "outputs": ["scripts/.budget-ledger.jsonl"],
        "support": 2,
        "trigger": "容量治理台账落后当前轮：budget_governor --auto 按轮记账（只治理预算策略允许项，dry=False）",
    },
    # R360：飞轮指针依赖 growth-ledger/criteria-index/gate 源码，刷新器不在动作链必 stale。
    "flywheel_refresh": {
        "script": "scripts/flywheel.py",
        "args": ["--write"],
        "outputs": ["archive/.flywheel.json"],
        "support": 2,
        "trigger": "飞轮指针源哈希与现行源不等：按 growth-ledger/criteria-index/gate 重派生",
    },
    # R362：dist 构建 + 本地 r217-isolated 回退快照同步（不publish；不存在profile则SKIP）。
    "dist_snapshot_refresh": {
        "script": "scripts/dist_snapshot_sync.py",
        "args": ["--json"],
        "outputs": ["dist/npm-plugin/software-engineering-cognition/package.json"],
        "support": 2,
        "trigger": "r217-isolated 分发快照缺判据本体/滞后：每轮从当前源重建 dist 并同步本地回退安装点",
    },
    # R366：L4 语义反馈图：growth-ledger 显式 borrowed_from 编号→打字边。
    "loop_feedback_refresh": {
        "script": "scripts/loop_feedback.py",
        "args": ["--write"],
        "outputs": ["archive/.loop-feedback.json"],
        "support": 2,
        "trigger": "L4语义反馈图 stale：按 growth-ledger 的显式编号引用重派生借力/修复/落地边",
    },
    # R362：infra 判据第二检索面持久派生（criteria-index 为源，非机制族成员）。
    "infra_index_refresh": {
        "script": "scripts/infra_index.py",
        "args": ["--write"],
        "outputs": ["archive/.infra-index.json"],
        "support": 2,
        "trigger": "infra 判据第二检索面派生视图按 criteria-index 的 infra_by/infra_name 重建",
    },
}
