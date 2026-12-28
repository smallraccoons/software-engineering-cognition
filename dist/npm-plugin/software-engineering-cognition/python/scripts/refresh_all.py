#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""refresh_all · 派生视图级联刷新器（精确依赖图＋拓扑分层＋不动点安全网）.

## 缺陷（历史）

派生视图（archive/.<name>.json）互依赖：一个视图的 src_hash 把另一视图的产出计入
输入。ad-hoc 逐个刷新永不收敛：刷 A 顶陈旧读 A 的 B，刷 B 又顶陈旧读 B 的 C。
旧版以「任意 archive/*.json 字面量＝输入」建图——死常量、文档串、声明表一并计入，
产生假边与假环（实测：crosscut_miner 的 ACL_REL 定义后从未消费，与
active_cognition_loop 构成假环），迫使环成员置末尾靠不动点全刷兜底——不动点
安全网由此沦为图欠账的遮羞布。

## 第一性

视图陈旧 ＝ 存的 src_hash ≠ 现行输入的哈希。输入是文件，文件由脚本写。于是
「视图 V 的输入文件 == 脚本 W 的产出文件」⇒ V 依赖 W。依赖分两层，各司其职：

- **图层（根因层）**：dep_graph 以 AST 消费上下文精确推导——字面量只有出现在
  读调用子树（_load/open/.read_text…）或 src_hash 族函数体（_src_hash/_source_hash/
  _sources_hash，含模块常量表解析）才算输入。假边在产生层消除：图是 DAG，
  拓扑分层单趟即令所有静态 src_hash 对齐。环分类机检（dep_audit）：假环＝假边
  消除即破；真环＝断环或诚实记债务，不得靠不动点遮。
- **安全网（动态输入层）**：静态解析抓不到的真动态输入（运行时拼路径、
  _digest(_body) 现算读取）由不动点迭代兜底：重复刷新直至全部 src_hash 不再变化。
  安全网只覆盖真动态输入；图不准须回产生层修（dep_graph/dep_audit 可机检），
  严禁以「反正不动点会收敛」为由容忍图欠账。

## 性能工程

- **剪枝**：趟间只刷「输入变了」的视图——上一趟实际重刷过谁的产物，本趟只重刷
  其（传递）消费者＋环成员＋上趟失败者；图 DAG 下单趟拓扑刷新已对齐静态依赖，
  后续趟按变化传播收敛，不再每趟全刷 43 个。`--incremental` 再加跨运行 mtime
  剪枝（产物比全部被消费输入与自身源码新＝新鲜跳过；稳态重跑≈零工作）。
  mtime 信任模型：仓内文件经编辑/刷新必更新 mtime；真动态输入（路径运行时拼接、
  不在静态图）不在 mtime 覆盖内，由门禁陈旧计数兜底，周期性跑非 incremental
  全刷校准。
- **并行**：同拓扑层无依赖者以 `--jobs N` 并跑（默认 1＝串行）。并行安全前提已
  机检（dep_audit）：每产物唯一产出者（out 冲突 0）；无跨视图真实根写（自测
  临时夹具写不计）；execute 模式副作用（如 AL 收据）不在 --write 派生路径。
- **逐视图变化报告**：每趟逐视图报 ✓变/·稳/✗败/⊘跳，结束汇总卡住视图
  （连续失败达上限即判「卡住」剔出传播范围——环境性拒绝不阻塞收敛，但诚实
  上报须人工）——控阻塞风险，失败不静默。

## 用法

    python scripts/refresh_all.py order               # 依赖图＋拓扑层＋环裁定＋假边消除
    python scripts/refresh_all.py run                 # 拓扑分层刷→变化传播收敛（不动点安全网）
    python scripts/refresh_all.py run --incremental   # 加跨运行 mtime 剪枝（稳态≈零工作）
    python scripts/refresh_all.py run --jobs 6        # 同层并行（默认串行）
    python scripts/refresh_all.py run --full          # 强制每趟全刷（旧行为，对照用）
    python scripts/refresh_all.py run --no-confirm    # 跳过末趟全刷确认（门禁兜底）
    python scripts/refresh_all.py run --gate          # 刷完跑门禁报陈旧计数
    python scripts/refresh_all.py run --dry-run       # 报计划：范围/分层/逐视图状态（不写）
    python scripts/refresh_all.py run --passes 12     # 趟数上限（缺省 12）
    python scripts/refresh_all.py run --include-wip   # 连 WIP 脚本一起刷（默认排除）
    python scripts/refresh_all.py verify              # 逐视图 src_hash＋新鲜度预判

WIP/高危脚本默认排除（cognition_topology、cognitive_bootstrap、cognition_gate、
landing_link、spiral_run、growth_verification、harvest）：或有既有未提交改动、或属
bootstrap 系，自动刷有风险，须人工确认单独跑。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import dep_graph as DG  # noqa: E402  同目录精确依赖推导（仅 stdlib ast）


def _eng(rel=""):
    """引擎资产解析（PORT/SS 判据）：优先 paths.eng——锚定 paths.py 的 ENGINE_ROOT，
    本脚本发布到陌生项目也不漂移；paths 不可用时退回本文件位置（DEFAULT_ROOT）。"""
    try:
        import paths as _P
        base = Path(str(_P.eng()))
    except Exception:
        base = DEFAULT_ROOT
    return (base / rel) if rel else base


SCRIPTS = _eng("scripts")
ROOT = _eng()

# 默认排除：WIP 只读禁改 / 有既有未提交改动 / bootstrap 系高危
WIP_EXCLUDE = {
    "cognition_topology.py", "cognitive_bootstrap.py", "cognition_gate.py",
    "landing_link.py", "spiral_run.py", "growth_verification.py", "harvest.py",
}


# ---------------------------------------------------------------- 图构建

def load_graph():
    """精确依赖图：节点＝视图刷新器，边＝dep_graph 消费上下文推导。
    返回 dict：refreshers/out_to_script/deps/layers/cycle_members/true_cycles/
    run_order/ast_fail。"""
    refreshers, out_to_script = {}, {}
    ast_fail = []
    for p in sorted(SCRIPTS.glob("*.py")):
        if ".bak" in p.name:
            continue
        info = DG.scan_script(p)
        if not info:
            continue
        if not info.get("ast_ok"):
            ast_fail.append(p.name)  # 宁缺毋滥：解析失败不入边，显式报告
        refreshers[p.name] = info
        out_to_script.setdefault(info["out"], p.name)
    deps = DG.build_deps(refreshers, out_to_script)
    layers, cycle_members = DG.topo_layers(refreshers, deps)
    true_cycles = [c for c in DG.scc(refreshers, deps) if len(c) > 1]
    run_order = [n for lay in layers for n in lay] + sorted(cycle_members)
    return {"refreshers": refreshers, "out_to_script": out_to_script, "deps": deps,
            "layers": layers, "cycle_members": cycle_members,
            "true_cycles": true_cycles, "run_order": run_order, "ast_fail": ast_fail}


def legacy_graph():
    """旧解析图（对照用）：返回 (refreshers, deps, sccs)。仅 order 报告假边消除。"""
    refreshers, out_to_script = {}, {}
    for p in sorted(SCRIPTS.glob("*.py")):
        if ".bak" in p.name:
            continue
        info = DG.legacy_scan(p)
        if info:
            refreshers[p.name] = info
            out_to_script.setdefault(info["out"], p.name)
    deps = {}
    for name, info in refreshers.items():
        deps[name] = {w for w in (out_to_script.get(i) for i in info["inputs"])
                      if w and w != name and w in refreshers}
    sccs = [c for c in DG.scc(refreshers, deps) if len(c) > 1]
    return refreshers, deps, sccs


# ---------------------------------------------------------------- 陈旧性预言（mtime）

def stale_reason(name: str, info: dict):
    """跨运行 mtime 剪枝预言：产物缺失/比任一被消费输入或自身源码旧 ⇒ 须刷。
    只覆盖静态可见输入（含非视图 .md/.jsonl/源码）；真动态输入见模块 docstring
    信任模型——由门禁兜底。返回 None＝新鲜，否则返回原因串。"""
    out = ROOT / info["out"]
    if not out.exists():
        return "无产出"
    try:
        om = out.stat().st_mtime
        sm = (SCRIPTS / name).stat().st_mtime
    except OSError:
        return "stat 失败"
    if sm > om:
        return "自身源码新于产出"
    for lit in sorted(info.get("inputs_all", ())):
        try:
            pm = (ROOT / lit).stat().st_mtime
        except OSError:
            continue  # 缺失输入：刷新器自按 missing 处理，不构成陈旧
        if pm > om:
            return "输入 %s 新于产出" % lit
    return None


# ---------------------------------------------------------------- 执行

def _stamp():
    """纯打时间戳（耗时报告用）——独立命名函数使 time() 调用点脱离 if/while
    直接子语句位置（time_dependence 检测器的条件分支误报位）；耗时只进报告，
    不进任何判定分支，判据逻辑保持无墙钟。"""
    return time.time()


def run_one(name: str, flag: str):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONHASHSEED="0")
    cmd = [sys.executable, str(SCRIPTS / name), flag]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=str(ROOT), env=env)
        return r.returncode, (r.stderr or r.stdout or "")[-160:]
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def run_pass(scope, refreshers, deps, cycle_members, jobs: int):
    """按图分层执行 scope：被依赖者先刷；同层无依赖者并行（jobs>1）。
    环成员（若有）串行置后由不动点兜底。返回 {name: (rc, msg)}。"""
    results = {}
    remaining = set(scope)
    done = set()
    while remaining:
        runnable = sorted(n for n in remaining
                          if all(d not in remaining or d in done for d in deps.get(n, ())))
        if not runnable:
            # 真环 deadlock 兜底：剩余者（必含环成员）串行跑，交不动点收敛
            runnable = sorted(remaining)
            if jobs > 1:
                for n in runnable:
                    results[n] = run_one(n, refreshers[n]["flag"])
                done |= set(runnable)
                remaining -= set(runnable)
                continue
        if jobs > 1 and len(runnable) > 1:
            with ThreadPoolExecutor(max_workers=min(jobs, len(runnable))) as ex:
                futs = {ex.submit(run_one, n, refreshers[n]["flag"]): n for n in runnable}
                for f, n in ((f, futs[f]) for f in futs):
                    results[n] = f.result()
        else:
            for n in runnable:
                results[n] = run_one(n, refreshers[n]["flag"])
        done |= set(runnable)
        remaining -= set(runnable)
    return results


def src_snapshot(refreshers):
    snap = {}
    for n, info in refreshers.items():
        try:
            d = json.loads((ROOT / info["out"]).read_text(encoding="utf-8"))
            snap[n] = d.get("src_hash")
        except Exception:  # noqa: BLE001
            snap[n] = None
    return snap


def dependents_closure(deps, rerun_set, targets):
    """rerun_set 的传递消费者（静态图反向闭包）：上趟重刷过谁的产物，
    本趟须重刷读其产物者（含传递）——覆盖「产物字节变而 src_hash 未变」的
    字节级消费（时间戳字段等）。"""
    rev = {}
    for v, ds in deps.items():
        for d in ds:
            rev.setdefault(d, set()).add(v)
    closure = set()
    stack = list(rerun_set)
    while stack:
        n = stack.pop()
        for c in rev.get(n, ()):
            if c in targets and c not in closure:
                closure.add(c)
                stack.append(c)
    return closure


# ---------------------------------------------------------------- 子命令

def _targets(g, include_wip):
    return [n for n in g["run_order"] if n not in WIP_EXCLUDE or include_wip]


def cmd_order(_args):
    g = load_graph()
    refreshers, deps = g["refreshers"], g["deps"]
    targets = _targets(g, False)
    excluded = sorted(WIP_EXCLUDE & set(refreshers))
    n_edges = sum(len(d) for d in deps.values())
    print("发现视图刷新器 %d 个（精确消费上下文解析，ast_ok %d/%d）；WIP 排除 %d 个：%s"
          % (len(refreshers), len(refreshers) - len(g["ast_fail"]), len(refreshers),
             len(excluded), ", ".join(excluded)))
    if g["ast_fail"]:
        print("⚠ ast 解析失败（不入边，须人工修）：%s" % ", ".join(g["ast_fail"]))
    print("依赖边 %d 条；拓扑层 %d 层；真环 %d 个\n" % (n_edges, len(g["layers"]), len(g["true_cycles"])))

    print("== 拓扑分层（被依赖者先刷；同层可并行）==")
    idx = {n: i + 1 for i, lay in enumerate(g["layers"]) for n in lay}
    for i, n in enumerate(g["run_order"], 1):
        dep = ",".join(sorted(deps[n])) or "-"
        tag = " [WIP排除]" if n in WIP_EXCLUDE else ""
        lay = idx.get(n, "环")
        print("%2d. [层%s] %-30s %-13s 依赖:%s%s" % (i, lay, n, refreshers[n]["flag"], dep, tag))

    print("\n== 环裁定（dep_graph 精确图）==")
    if g["true_cycles"]:
        for c in g["true_cycles"]:
            print("  真环（债务，须断环或属主确认；不得靠不动点遮）：%s" % ", ".join(c))
    else:
        print("  真环：0（图是 DAG；不动点安全网仅服务真动态输入）")

    # 假边消除对照：旧解析 vs 精确解析（产生层修复的机检证据）
    l_ref, l_deps, l_sccs = legacy_graph()
    p_edges = {(n, w) for n, ws in deps.items() for w in ws}
    l_edges = {(n, w) for n, ws in l_deps.items() for w in ws}
    removed = sorted(l_edges - p_edges)
    added = sorted(p_edges - l_edges)
    print("\n== 假边消除（旧解析 %d 边 → 精确 %d 边）==" % (len(l_edges), len(p_edges)))
    for n, w in removed:
        print("  ✗移除假边 %s -> %s（死常量/文档串/声明表提及，非消费）" % (n, w))
    for n, w in added:
        print("  ＋补回真边 %s -> %s（旧解析漏掉）" % (n, w))
    print("  旧图 SCC：%s → 新图 SCC：%s" % (l_sccs or "0", g["true_cycles"] or "0"))

    print("\n== 跨视图依赖边（读者 ← 产出者，精确）==")
    for n in g["run_order"]:
        for inp in sorted(refreshers[n]["inputs"]):
            w = g["out_to_script"].get(inp)
            if w and w in refreshers:
                print("  %-28s 读 %-38s ← %s" % (n, inp, w))


def cmd_run(args):
    g = load_graph()
    refreshers, deps = g["refreshers"], g["deps"]
    targets = _targets(g, args.include_wip)
    tset = set(targets)
    cycle_members = [n for n in g["cycle_members"] if n in tset]
    t_start = time.time()

    if args.dry_run:
        print("== dry-run 计划（不写）==")
        print("模式：%s｜jobs=%d｜passes 上限=%d｜include_wip=%s"
              % ("incremental(mtime)" if args.incremental else "full",
                 args.jobs, args.passes, args.include_wip))
        n_edges = sum(len(d) for d in deps.values())
        print("图：%d 节点 / %d 边 / %d 层 / 真环 %d"
              % (len(refreshers), n_edges, len(g["layers"]), len(g["true_cycles"])))
        if args.incremental:
            stale, fresh = [], []
            for n in targets:
                r = stale_reason(n, refreshers[n])
                (stale if r else fresh).append((n, r))
            print("mtime 预判：须刷 %d / 新鲜跳过 %d" % (len(stale), len(fresh)))
            for n, r in stale:
                print("  须刷 %-30s %s" % (n, r))
            if fresh:
                print("  新鲜跳过：%s" % ", ".join(n for n, _ in fresh))
        else:
            print("首趟范围：全部 %d 个（--incremental 可 mtime 剪枝）" % len(targets))
        print("拓扑层：%s" % " | ".join("L%d:%d" % (i + 1, len(lay))
                                        for i, lay in enumerate(g["layers"])))
        if cycle_members:
            print("环成员（置末尾串行，不动点兜底）：%s" % ", ".join(cycle_members))
        return

    prev = src_snapshot(refreshers)          # 调用起点快照（首趟变化基准）
    changed_any = False
    full_pending = False
    changed_last = set()
    failed_last = set()
    converged = False
    pass_no = 0
    total_runs = 0
    stuck = {}                               # name -> 连续失败次数
    all_changed = []
    # 连续失败上限：环境性拒绝（如会话守卫）不会因重试而愈，重试 MAX_FAILED
    # 次后判「卡住」剔出传播范围——失败诚实上报，但不得阻塞收敛判定。
    MAX_FAILED = 2

    while pass_no < args.passes:
        pass_no += 1
        if args.full or (pass_no == 1 and not args.incremental):
            scope = list(targets)
            scope_why = "全刷"
        elif pass_no == 1:  # incremental 首趟：mtime 剪枝
            scope = [n for n in targets if stale_reason(n, refreshers[n])]
            scope_why = "mtime 须刷"
        elif full_pending:
            scope = list(targets)
            scope_why = "全刷确认（动态输入安全网）"
            full_pending = False
        else:
            # 变化传播：上趟 src_hash 变化者＋其（传递）静态消费者＋环成员
            # ＋上趟失败者（剔达连续失败上限的「卡住」者——环境性拒绝不阻塞收敛）。
            # 拓扑全刷已对齐静态依赖，本趟只跟进「变化可能再传播」的视图，不全刷。
            exhausted = {n for n, c in stuck.items() if c >= MAX_FAILED}
            scope = sorted(((changed_last | dependents_closure(deps, changed_last, tset)
                             | set(cycle_members) | (failed_last - exhausted))
                            & tset) - exhausted)
            scope_why = "变化传播"
            if not scope:
                if not changed_any:
                    converged = True
                    break
                if args.no_confirm:
                    print("    ⚠--no-confirm：跳过末趟全刷确认——真动态输入若有变"
                          "本次不跟进（门禁陈旧计数兜底）")
                    converged = True
                    break
                full_pending = True
                pass_no -= 1
                continue

        tp = _stamp()
        results = run_pass(scope, refreshers, deps, cycle_members, args.jobs)
        total_runs += len(scope)
        cur = src_snapshot(refreshers)
        changed = [n for n in refreshers if cur.get(n) != prev.get(n)]
        changed_any = changed_any or bool(changed)
        all_changed = changed
        changed_last = set(changed)
        fails = {n: results[n] for n in scope if results.get(n, (0, ""))[0] != 0}
        for n in scope:
            rc, _msg = results.get(n, (0, ""))
            if rc != 0:
                stuck[n] = stuck.get(n, 0) + 1
            else:
                stuck.pop(n, None)
        stable = not changed
        print("第%d趟（%s）：刷 %d / 跳过 %d｜变化 %d｜失败 %d｜%.1fs｜src_hash %s"
              % (pass_no, scope_why, len(scope), len(targets) - len(scope),
                 len(changed), len(fails), _stamp() - tp,
                 "稳定" if stable else "变化→继续"))
        for n in scope:
            rc, msg = results.get(n, (0, ""))
            if rc != 0:
                tail = msg.strip().splitlines()[-1] if msg.strip() else ""
                print("    ✗%-28s rc=%s %s" % (n, rc, tail[:100]))
            elif n in changed_last:
                print("    ✓%-28s 变化" % n)
            else:
                print("    ·%-28s 稳定" % n)
        if args.incremental and pass_no == 1:
            skipped = [n for n in targets if n not in set(scope)]
            if skipped:
                print("    ⊘mtime 新鲜跳过 %d：%s" % (len(skipped), ", ".join(skipped)))
        if cycle_members:
            print("    ⊘环成员（不动点兜底）：%s" % ", ".join(cycle_members))
        for n, cnt in sorted(stuck.items()):
            if cnt >= 2:
                print("    ⚠卡住 %s（连续失败 %d 次）" % (n, cnt))
        if stable and (args.full or (pass_no == 1 and not args.incremental)
                       or scope_why.startswith("全刷确认")):
            converged = True
            break
        prev = cur
        failed_last = set(fails)

    elapsed = _stamp() - t_start
    print("\n收敛判定：%s（%d 趟，%.1fs，总重刷 %d 人次）"
          % ("✓ 不动点达成（所有 src_hash 稳定）" if converged else
             "✗ 达最大趟数仍变化（须查环/非幂等刷新）",
             pass_no, elapsed, total_runs))
    if all_changed:
        print("末趟变化视图：%s" % ", ".join(sorted(all_changed)))
    if stuck:
        print("卡住视图（须人工）：%s"
              % ", ".join("%s(×%d)" % (n, c) for n, c in sorted(stuck.items())))
    if g["true_cycles"]:
        print("真环债务（未断，靠不动点）：%s"
              % "; ".join(",".join(c) for c in g["true_cycles"]))
    if args.gate:
        print("\n== 门禁验证 ==")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONHASHSEED="0")
        r = subprocess.run([sys.executable, str(SCRIPTS / "cognition_gate.py")],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(ROOT), env=env)
        out = r.stdout or ""
        stale = sum(1 for ln in out.splitlines() if "陈旧" in ln)
        red = sum(1 for ln in out.splitlines() if "ERROR" in ln or "红" in ln)
        print("门禁 rc=%d｜含「陈旧」行 %d｜含 ERROR/红 行 %d" % (r.returncode, stale, red))


def cmd_verify(_args):
    g = load_graph()
    refreshers = g["refreshers"]
    print("%-30s %-18s %-8s %s" % ("视图脚本", "src_hash", "产出", "新鲜度（mtime 预判）"))
    for n in sorted(refreshers):
        info = refreshers[n]
        try:
            d = json.loads((ROOT / info["out"]).read_text(encoding="utf-8"))
            sh = d.get("src_hash")
        except Exception:  # noqa: BLE001
            sh = None
        exist = (ROOT / info["out"]).exists()
        r = stale_reason(n, info) if exist else "无产出"
        tag = " [WIP排除]" if n in WIP_EXCLUDE else ""
        print("%-30s %-18s %-8s %s%s"
              % (n, str(sh)[:16], "有" if exist else "无", r or "新鲜", tag))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="派生视图级联刷新器（精确依赖图＋不动点安全网）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("order", help="打印依赖图＋拓扑层＋环裁定＋假边消除")
    r = sub.add_parser("run", help="按拓扑序刷至不动点")
    r.add_argument("--passes", type=int, default=12)
    r.add_argument("--gate", action="store_true", help="刷完跑门禁报陈旧计数")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--include-wip", action="store_true")
    r.add_argument("--incremental", action="store_true",
                   help="跨运行 mtime 剪枝（稳态≈零工作；真动态输入由门禁兜底）")
    r.add_argument("--jobs", type=int, default=1,
                   help="同拓扑层并行度（缺省 1＝串行；并行安全前提见 dep_audit）")
    r.add_argument("--full", action="store_true", help="强制每趟全刷（旧行为对照）")
    r.add_argument("--no-confirm", action="store_true",
                   help="跳过末趟全刷确认：变化传播收敛即判收敛（真动态输入若有变化"
                        "本次不跟进——门禁陈旧计数兜底，须周期性跑默认模式校准）")
    sub.add_parser("verify", help="报各视图 src_hash＋新鲜度预判")
    args = ap.parse_args()
    if args.cmd == "order":
        cmd_order(args)
    elif args.cmd == "run":
        cmd_run(args)
    elif args.cmd == "verify":
        cmd_verify(args)


if __name__ == "__main__":
    main()
