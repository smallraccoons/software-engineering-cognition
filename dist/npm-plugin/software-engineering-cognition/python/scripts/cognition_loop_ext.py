# -*- coding: utf-8 -*-
"""cognition_loop_ext · R360/R361 常规动作扩展（从 active_cognition_loop 抽出的外围控制器）。

被主模块在 ACTION_SPECS 定义后 update 进白名单；动作仍走同一校验/鉴权/收据/拓扑链。
抽出动机：加两个闭环动作后 active_cognition_loop.py 越过 1000 行软线；扩充点应按
职责（外围治理控制器）独立成模块，而不是继续膨胀主调度器或删注释凑行数。
"""
EXTRA_ACTIONS = {
    "carrier_lifecycle_refresh": {
        "script": "scripts/carrier_lifecycle.py",
        "args": ["--write-view", "--auto-review-due"],
        "outputs": ["archive/.carrier-lifecycle.json"],
        "support": 2,
        "trigger": "R393跨载体生命周期视图陈旧：criteria/docket生命周期ledger或index变；gate经remaining_work读CL",
    },
    # R386：真实实践入口视图（intake→deliver→decide→认知回流）的派生刷新；gate 经 remaining_work.check 读。
    "practice_refresh": {
        "script": "scripts/practice_loop.py",
        "args": ["--write-view"],
        "outputs": ["archive/.practice-loop.json"],
        "support": 2,
        "trigger": "实践闭环视图陈旧：practice-loop.jsonl 变而 view 未重派生（真实实践入口/验收）",
    },
    # R390：reference生命周期派生视图（准入登记/复审到期/冷存orphan/使用证据）刷新；gate经remaining_work读。
    "ref_lifecycle_refresh": {
        "script": "scripts/ref_lifecycle.py",
        "args": ["--write-view", "--auto-apply", "--auto-review-due"],
        "outputs": ["archive/.ref-lifecycle.json"],
        "support": 2,
        "trigger": "reference生命周期视图陈旧：refs/cold/ref-lifecycle.jsonl 变而 view 未重派生；自动执行promote_request与orphan退役(可恢复)",
    },
    # R360：容量治理必须按轮进入常规动作链，否则台账只在人手跑时更新（R359仍落后16轮）。
    # --auto dry=False 才记账；策略治理，R359实跑 reclaim_bytes=0/migrate_bytes=0。
    "pattern_governance_refresh": {
        "script": "scripts/pattern_governance.py",
        "args": ["--write-view"],
        "outputs": ["archive/.pattern-governance.json"],
        "support": 2,
        "trigger": "R396模式治理manifest/视图陈旧；gate经remaining_work读PG评估breadth/depth/adoption",
    },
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


def _run_ds_adapter(root=None):
    """R382：把 DS 知识态刷新并入 execute-all 收口，门禁的 DS 检查不再依赖外部手跑。"""
    import os
    import subprocess
    import sys
    from pathlib import Path
    here = Path(__file__).resolve().parent
    adapter = here / "dsh_skill_adapter.py"
    if not adapter.is_file():
        return None
    base = Path(root).resolve() if root else here.parent
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(adapter)], cwd=str(base),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180, env=env)
    if r.returncode != 0:
        print("ds adapter rc=%s %s" % (r.returncode, (r.stderr or r.stdout or "")[-200:]))
    return r.returncode


def reload_receipts(path, current):
    """R382：budget_refresh 内 rotate 的嵌套 execute-all 已写新收据；重载避免外层旧内存覆盖。"""
    try:
        import json
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("receipts") is not None else current
    except Exception:
        return current


def pre_budget_refresh(root=None, execute_all=False):
    """R382：budget_refresh 是写层轮转的最后动作；它内部的 rotate 会跑全量门禁做前置校验。
    execute-all 到此时尚无 P5 post（growth/brief/telemetry）与 DS 知识态刷新——中间态必红，
    自动轮转永不触发。故执行 budget_refresh 前先用正规 writer/post 刷新这两项，让
    “感知→门禁→写层轮转→派生刷新”在同一个 execute-all 内闭合。"""
    post_execute(root, execute_all)


def post_execute(root=None, execute_all=False):
    """R375：execute-all完成收据终态对账后，自动刷新P5派生层（仍走正规writer，不手改）。

    顺序：growth_loop.write（含方向/案卷探针/计划/WIP）→attention_telemetry.write（环境有DSH会话）
    →executive_brief.write（读新成长状态）。仅execute-all触发；单项execute保持按需。
    返回写入摘要；成长状态校验fail-closed抛错，由active主入口非零退出。
    """
    if not execute_all:
        return {}
    import growth_loop
    import attention_telemetry
    import executive_brief
    g = growth_loop.write(root)
    errs = growth_loop.validate(g)
    if errs:
        raise RuntimeError("P5 post_execute成长层无效：" + "; ".join(errs)[:200])
    tele = {"written": False}
    try:
        td, terr = attention_telemetry.write(root)
        tele = {"written": bool(td), "error": terr}
    except Exception as exc:  # 遥测失败不阻断已成立的认知派生，但返回明确错误
        tele = {"written": False, "error": str(exc)[:120]}
    b = executive_brief.write(root)
    # R376 MEDIUM-4：post 写入后实际核验 brief 与遥测（不只吞错误）；不合法即 fail-closed。
    be, bw, _br = executive_brief.check(root)
    if be:
        raise RuntimeError("P5 post_execute brief/telemetry 无效：" + "; ".join(be)[:260])
    import os
    if not os.environ.get("COGNITION_ROTATE_ACTIVE"):
        _run_ds_adapter(root)  # 外层 execute-all 收口；嵌套 execute-all 由 rotate._refresh_after_move 显式跑
    return {"growth_src": g.get("src_hash"), "brief_src": b.get("src_hash"),
            "gaps": (g.get("summary") or {}).get("n_gaps"), "telemetry": tele,
            "brief_errors": be, "brief_warnings": bw}
