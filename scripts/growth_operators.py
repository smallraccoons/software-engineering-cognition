#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""growth_operators · 生长算子统一入口与协同层（R482）.

## 第一性：缺的不是「再写几个算子」，是算子族的单一调用面与自反审计

记忆系统用统一入口（cg ~40 op）把几十种记忆操作收敛到一个调用面，调用者
不必记住「哪个脚本做哪件事」。生长算子族（十个生长动词）面临同一诊断：
载体脚本二十余个、调用面碎片化（M×N 爆炸，references/58 协议层解耦同构）；
算子间关联（谁驱动谁/谁是谁前提/谁是哪个更深模式的实例）只存在于散文；
算子自身是否被消费无人审计——「有算子」不等于「算子被用好」，更不等于
「知道为什么好」。

本模块是协同层，不是再实现：
  registry  算子族映射入库（载体指针/前提/驱动/消费声明/诚实缺口）
  dispatch  单一入口调用任一算子（run）或按动词链组合（chain）；
            drive＝沿 drives 边 BFS 下游闭包真跑（R494 主动驱动，环以
            visited 终止、环边如实报，执行收据与 active_cognition_loop 同族）；
            weave＝多算子协同编织（R495：多种子闭包并＋依赖拓扑织序——
            prereq/drives 同向源先于目标，环回边切割显形为飞轮回合，
            补 drive 诚实边界「BFS 序非拓扑序」）
  audit     自反审计——载体可解析吗/消费被声明吗/前提成立吗（纯信号）
  selftest  判别力回测——负例须真开火（死算子/缺载体/无消费/前提断裂）

每个算子的真相源仍是其载体脚本；本模块只登记指针，不复制逻辑，
不引入外部依赖（无 cg/灵枢，仅标准库＋subprocess）。

## 自指（骨架对账律适用于本模块自身）

audit 与 skeleton_reconciliation 面 A 同构轻量探针：载体脚本存在＋语法
可编译；声明了消费而消费脚本缺失＝ERROR，未声明消费＝WARN（死算子风险）。
消费契约见 references/128 §六：selftest＝对账环判别面（即刻被消费）；
gate 体检位 check_growth_operators＋carrier-manifest 护照登记
growth-operators-entry-v1（R494 落地·R482 声明债务已清偿）。

用法：
  python scripts/growth_operators.py status [--json]     # 族概要
  python scripts/growth_operators.py map [--json]        # 族映射（关联/模式/组合）
  python scripts/growth_operators.py run <op-id> [--flag <flag>]   # 派发到载体
  python scripts/growth_operators.py chain <chain-id>               # 动词链组合
  python scripts/growth_operators.py drive <op-id>                  # 主动驱动：BFS 下游闭包＋收据
  python scripts/growth_operators.py weave <seed|flywheel> [seed2 ...]  # 多算子协同编织：拓扑织序＋飞轮回合＋收据
  python scripts/growth_operators.py audit [--json]     # 自反审计（纯信号无写入）
  python scripts/growth_operators.py selftest           # 判别力回测
退出码：0＝无 ERROR；1＝有 ERROR 或执行失败；2＝用法错误（未知算子/链/种子）。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from growth_operators_registry import (  # R495 规模红线拆分：数据归数据模块（R414 acl_actions 先例）
    OPERATORS, PATTERNS, COMBINATIONS)

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent

# ---------------------------------------------------------------------------
# 探针（与 skeleton_reconciliation 面 A 同构：存在＋语法编译，不执行）
# ---------------------------------------------------------------------------
def _compile_probe(sdir: Path, script_name: str):
    """返回 (ok, why)。脚本不存在/不可编译＝False。"""
    if not script_name:
        return False, "script 名空"
    p = sdir / script_name
    if not p.exists():
        return False, "脚本不存在：%s" % script_name
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
        compile(src, str(p), "exec")
        return True, "ok"
    except SyntaxError as e:
        return False, "语法错误：%s（%s）" % (script_name, e)
    except OSError as e:
        return False, "读取失败：%s（%s）" % (script_name, e)


# ---------------------------------------------------------------------------
# audit（自反审计·纯信号无写入）
# ---------------------------------------------------------------------------
def audit(root=None, registry=None, sdir=None):
    """对每个算子审：载体可解析/消费被声明且可解析/前提成立。
    ERROR：无载体（死算子）、载体缺失或不可编译、前提断裂。
    WARN：消费未声明或消费脚本不可解析（死算子风险）。"""
    root = Path(root or DEFAULT_ROOT)
    registry = OPERATORS if registry is None else registry
    # SS 作用域：载体/消费是引擎脚本，缺省从引擎根（paths.eng）解析，不用 root 拼
    # （发布后陌生项目 root 无 scripts/，root 拼会假报「载体缺失」）。
    # sdir 由调用方显式传入时从其言（selftest 注入合成载体目录）。
    if sdir is None:
        try:
            import paths as _paths
            sdir = _paths.eng("scripts")
        except Exception:
            sdir = HERE
    by_id = {op["id"]: op for op in registry}
    errors, warnings, rows = [], [], []

    # 第一遍：载体可解析性
    resolved = {}
    for op in registry:
        carr = op.get("carriers", [])
        if not carr:
            resolved[op["id"]] = False
            continue
        oks = []
        for c in carr:
            ok, why = _compile_probe(sdir, c.get("script", ""))
            oks.append((ok, why))
        resolved[op["id"]] = all(ok for ok, _ in oks) if oks else False
        op["_carr_detail"] = oks

    # 第二遍：前提（依赖第一遍结果）＋消费＋行
    for op in registry:
        oid = op["id"]
        carr = op.get("carriers", [])
        cons = op.get("consumers", [])
        prereq = op.get("prereq", [])

        row = {"id": oid, "name": op.get("name", ""), "status": op.get("status", ""),
               "carriers": len(carr), "consumers": len(cons), "prereq": prereq}

        if not carr:
            errors.append("死算子（无载体）：%s——算子只声明而不被实现/消费＝等于无算子" % oid)
            row["maturity"] = "declared"
        elif not resolved[oid]:
            whys = [w for ok, w in op.get("_carr_detail", []) if not ok]
            errors.append("载体缺失/不可编译：%s（%s）" % (oid, "；".join(whys)))
            row["maturity"] = "declared"
        else:
            # 载体齐——再看消费
            if not cons:
                warnings.append("死算子风险（消费未声明）：%s——产出无人消费＝死骨架同构" % oid)
                row["maturity"] = "implemented"
            else:
                cons_bad = []
                for c in cons:
                    ok, why = _compile_probe(sdir, c.get("script", ""))
                    if not ok:
                        cons_bad.append(why)
                if cons_bad:
                    warnings.append("消费声明不可解析：%s（%s）" % (oid, "；".join(cons_bad)))
                    row["maturity"] = "implemented"
                else:
                    row["maturity"] = "consumed"

        # 前提
        prereq_missing = []
        for p in prereq:
            if p not in by_id:
                prereq_missing.append("%s（未登记）" % p)
            elif not resolved.get(p, False):
                prereq_missing.append("%s（载体不可解析）" % p)
        if prereq_missing:
            errors.append("前提断裂：%s 依赖 %s" % (oid, "、".join(prereq_missing)))
        row["prereqs_ok"] = not prereq_missing
        rows.append(row)

    n = len(registry)
    implemented = sum(1 for r in rows if r["maturity"] in ("implemented", "consumed"))
    consumed = sum(1 for r in rows if r["maturity"] == "consumed")
    summary = {
        "operators": n,
        "by_status": {s: sum(1 for op in registry if op.get("status") == s)
                      for s in sorted({op.get("status", "") for op in registry})},
        "implemented": implemented, "consumed": consumed,
        "errors": len(errors), "warnings": len(warnings),
        "note": "maturity 三态：declared（仅登记）/implemented（载体可解析）/consumed（消费声明且可解析）；消费声明是声明的消费契约，存在＋编译探针不证明消费真读它",
    }
    return {"errors": errors, "warnings": warnings, "rows": rows, "summary": summary}


# ---------------------------------------------------------------------------
# dispatch（单一入口调用）
# ---------------------------------------------------------------------------
def _run_one(root: Path, script_name: str, flag: str, timeout: int = 180):
    script = Path(root) / "scripts" / script_name
    cmd = [sys.executable, str(script)] + ([flag] if flag else [])
    try:
        proc = subprocess.run(cmd, cwd=str(Path(root) / "scripts"),
                              capture_output=True, text=True,
                              timeout=timeout, encoding="utf-8", errors="replace")
        return {"script": script_name, "flag": flag, "rc": proc.returncode,
                "stdout_tail": (proc.stdout or "")[-1500:],
                "stderr_tail": (proc.stderr or "")[-1500:]}
    except subprocess.TimeoutExpired:
        return {"script": script_name, "flag": flag, "rc": -1,
                "stdout_tail": "", "stderr_tail": "timeout（%ds）" % timeout}
    except OSError as e:
        return {"script": script_name, "flag": flag, "rc": -1,
                "stdout_tail": "", "stderr_tail": str(e)}


def dispatch_run(root, op_id, flag=None, registry=None, timeout=180):
    """派发到算子的全部载体。返回 (results, ok)；未知算子抛 KeyError。"""
    registry = OPERATORS if registry is None else registry
    by_id = {op["id"]: op for op in registry}
    if op_id not in by_id:
        raise KeyError("未知算子 id：%s（可用：%s）" % (op_id, ", ".join(by_id)))
    op = by_id[op_id]
    results = []
    for c in op.get("carriers", []):
        f = flag if flag is not None else c.get("check", "")
        results.append(_run_one(root, c.get("script", ""), f, timeout))
    ok = bool(results) and all(r["rc"] == 0 for r in results)
    return results, ok


def dispatch_chain(root, chain_id, flag=None, registry=None, timeout=180):
    """按链序执行各算子的首载体（主探针）。返回 (per_op, ok)；未知链抛 KeyError。"""
    registry = OPERATORS if registry is None else registry
    chains = {c["id"]: c for c in COMBINATIONS}
    if chain_id not in chains:
        raise KeyError("未知链 id：%s（可用：%s）" % (chain_id, ", ".join(chains)))
    chain = chains[chain_id]
    by_id = {op["id"]: op for op in registry}
    per_op = []
    for oid in chain["ops"]:
        if oid not in by_id:
            per_op.append({"op": oid, "results": [], "ok": False, "error": "未登记"})
            continue
        op = by_id[oid]
        carr = op.get("carriers", [])
        if not carr:
            per_op.append({"op": oid, "results": [], "ok": False, "error": "死算子（无载体）"})
            continue
        c = carr[0]
        f = flag if flag is not None else c.get("check", "")
        r = _run_one(root, c.get("script", ""), f, timeout)
        per_op.append({"op": oid, "results": [r], "ok": r["rc"] == 0})
    ok = all(p["ok"] for p in per_op) and bool(per_op)
    return per_op, ok


# ---------------------------------------------------------------------------
# drive（算子主动驱动·R494）
# ---------------------------------------------------------------------------
# 第一性：drives 边是「谁驱动谁」的声明（topology drives lifecycle/hunger…），
# 但声明此前只存在于注册表数据里——没有动词执行它。drive＝沿 drives 边把种子
# 算子的下游闭包真跑一遍：一个动词传播整条驱动链，而不是逐算子手跑十次。
# drives 图有环是设计事实（FEEDBACK 回边：reflow→topology→lifecycle→…→reflow），
# BFS 以 visited 防环终止，环边如实进 cycles（拓扑性质显形，不隐藏也不死循环）。
RECEIPT_REL = "archive/.execution-receipts.json"


def _eng(rel):
    """引擎根解析（与 active_cognition_loop._eng 同构）：收据落点不随状态根漂移。"""
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return DEFAULT_ROOT / rel


def drive_closure(registry, seed_id):
    """纯函数：种子算子沿 drives 边 BFS 下游闭包。返回 (order, cycles)。

    order＝[seed, …BFS 序]（含种子：drive＝执行本算子并传播到它所驱动的一切）。
    visited 防环；环边（back edge）与未登记驱动目标如实进 cycles——环是拓扑的
    物理性质，BFS 终止是遍历纪律，两量分开。未知种子抛 KeyError；未登记目标
    不静默丢（进 cycles 可见）。
    顺序边界（诚实）：BFS 序是 drives 语义传播序，非 after 依赖拓扑序——
    闭包若含互为陈旧输入的写算子，后写者胜、中间态可能即刻陈旧；修复＝复跑
    execute-all（拓扑序）。全量顺序安全刷新仍属 execute-all 射程，drive 不替代。"""
    by_id = {op["id"]: op for op in registry}
    if seed_id not in by_id:
        raise KeyError("未知算子 id：%s（可用：%s）" % (seed_id, ", ".join(by_id)))
    order, visited, cycles = [seed_id], {seed_id}, []
    queue = [seed_id]
    while queue:
        cur = queue.pop(0)
        for d in by_id[cur].get("drives", []):
            if d not in by_id:
                cycles.append({"from": cur, "to": d, "why": "未登记"})
                continue
            if d in visited:
                cycles.append({"from": cur, "to": d, "why": "回边"})
                continue
            visited.add(d)
            order.append(d)
            queue.append(d)
    return order, cycles


def dispatch_drive(root, seed_id, registry=None, timeout=180,
                   receipt_path=None, write_receipt=True):
    """drive＝种子＋BFS 下游闭包，按 BFS 序派发各算子载体，写执行收据。

    返回 {"order", "cycles", "results", "ok"}。死算子（无载体）成员如实报
    （rc=None + skipped）且 ok=False——drive 不是洗白器：驱动链断在死算子上
    就是断（fail-closed，audit 已把死算子判 ERROR，此处不重复判但如实显形）。
    收据写入 fail-safe：失败不阻断执行结果，stderr 留痕。receipt_path 注入时
    只写该路径不做 rollover（自证隔离，不碰真实热收据）。"""
    registry = OPERATORS if registry is None else registry
    root = Path(root)
    order, cycles = drive_closure(registry, seed_id)
    by_id = {op["id"]: op for op in registry}
    results = []
    for oid in order:
        carr = by_id[oid].get("carriers", [])
        if not carr:
            results.append({"op": oid, "script": None, "flag": None,
                            "rc": None, "skipped": "死算子（无载体）"})
            continue
        for c in carr:
            r = _run_one(root, c.get("script", ""), c.get("check", ""), timeout)
            results.append({"op": oid, "script": c.get("script", ""),
                            "flag": c.get("check", ""), "rc": r["rc"],
                            "stdout_tail": r.get("stdout_tail", ""),
                            "stderr_tail": r.get("stderr_tail", "")})
    executed = [r for r in results if r.get("rc") is not None]
    dead = [r for r in results if r.get("rc") is None]
    ok = bool(executed) and all(r["rc"] == 0 for r in executed) and not dead
    if write_receipt:
        try:
            _append_receipt(seed_id, order, cycles, results, ok, receipt_path)
        except Exception as e:
            print("drive 收据写入失败（不阻断执行结果）：%s" % e, file=sys.stderr)
    return {"order": order, "cycles": cycles, "results": results, "ok": ok}


def _write_receipt(rec, receipt_path=None):
    """收据落盘单一面（drive/weave 共享）：原子替换（同 receipt_rollover.
    _atomic_write 纪律）；rollover 仅在真实路径时跑（注入路径＝自证隔离，
    不碰真实热收据）。"""
    p = Path(receipt_path) if receipt_path else _eng(RECEIPT_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    d = {}
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            d = {}
    recs = d.get("receipts") if isinstance(d.get("receipts"), list) else []
    recs.append(rec)
    d["receipts"] = recs
    if d.get("cold") is not None:
        d["total_receipts"] = int(d.get("total_receipts") or (len(recs) - 1)) + 1
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    os.replace(tmp, p)
    if receipt_path is None:
        try:
            import receipt_rollover as _rr
            _rr.rollover()
        except Exception:
            pass


def _append_receipt(seed_id, order, cycles, results, ok, receipt_path=None):
    """执行收据：与 active_cognition_loop 同文件同 schema 族（单一事实源，
    不开第二套收据格式）。action=drive-<seed>；闭包/环边/逐载体 rc 进 drive
    字段。src_hash 不填——未计算就不声称。"""
    import hashlib
    from datetime import datetime, timezone
    rid = "DRV-%s-%s" % (seed_id,
                         datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    blob = "\n".join(str(r.get("stdout_tail") or "") for r in results)
    _write_receipt({
        "id": rid,
        "action": "drive-%s" % seed_id,
        "cmd": ["growth_operators.py", "drive", seed_id],
        "rc": 0 if ok else 1,
        "stdout_sha": hashlib.sha256(
            blob.encode("utf-8", "replace")).hexdigest()[:16],
        "stderr_tail": "",
        "before": {},
        "after": {},
        "at": datetime.now(timezone.utc).isoformat(),
        "drive": {"seed": seed_id, "order": order, "cycles": cycles,
                  "results": [{k: r.get(k) for k in
                               ("op", "script", "flag", "rc", "skipped")}
                              for r in results]},
    }, receipt_path)


# ---------------------------------------------------------------------------
# weave（多算子协同编织 · R495）
# ---------------------------------------------------------------------------
# 第一性：drive（R494）回答「单算子驱动什么」——单种子 BFS 语义传播，且自陈
# 两条边界：①BFS 序非依赖拓扑序（互为陈旧输入的写算子→后写者胜、中间态即刻
# 陈旧）；②单种子无法多算子协同。weave＝多种子闭包并＋依赖拓扑织序：prereq
# 与 drives 同向（源先于目标），DFS 后序＋反转得拓扑序；环以回边切割显形为
# feedback（飞轮回合）——不隐藏不死循环，切割边即环闭合边（数学性质：非
# feedback 边必满足序、feedback 边必违序——selftest 判别面）。
# flywheel 别名→growth-verbs 模式成员（数据锚；PATTERNS 缺失即 fail-closed）。
# 边界：种子是算子 id 或 flywheel；动词链固定清单仍走 chain（首载体语义不同）；
# 织序只覆盖节点集内边（集外 prereq 源假定已由既有状态满足）；gate 不跑重
# 执行（与 drive 同纪律，执行证据走收据面）。
FLYWHEEL_PATTERN = "growth-verbs"


def _topo_weave(by_id, nodes):
    """DFS 后序＋反转＝依赖拓扑织序；环回边（灰节点再遇）切割进 feedback。

    确定性：邻接表按注册表字段声明序构建、根迭代按 nodes 输入序——同输入
    必同输出（收据可复算）。返回 (order, feedback)。"""
    node_set = set(nodes)
    adj = {n: [] for n in nodes}
    for n in nodes:
        op = by_id[n]
        for d in op.get("drives", []):
            if d in node_set and d not in adj[n]:
                adj[n].append(d)
        for p in op.get("prereq", []):
            if p in node_set and p != n and n not in adj[p]:
                adj[p].append(n)
    state = {}
    order, feedback = [], []

    def _visit(n):
        state[n] = 1
        for m in adj[n]:
            st = state.get(m, 0)
            if st == 1:
                feedback.append({"from": n, "to": m, "why": "回边"})
            elif st == 0:
                _visit(m)
        state[n] = 2
        order.append(n)

    for n in nodes:
        if state.get(n, 0) == 0:
            _visit(n)
    order.reverse()
    return order, feedback


def weave_closure(registry, seeds, patterns=None):
    """纯函数：多算子协同编织计划。返回 {"order","feedback","unknown","resolved"}。

    order＝依赖拓扑织序（prereq/drives 同向：源先于目标）；feedback＝环回边
    切割显形（飞轮回合——拓扑物理性质，不隐藏不死循环）；unknown＝未登记驱动
    目标/模式成员（如实报不静默丢）；resolved＝{种子: 直接成员列}（flywheel→
    growth-verbs 模式成员）。未知种子抛 KeyError；flywheel 别名不可解析亦抛
    KeyError（fail-closed）。空 seeds 返回空计划（CLI 层拦用法错误，退出码 2）。"""
    patterns = PATTERNS if patterns is None else patterns
    by_id = {op["id"]: op for op in registry}
    nodes, visited = [], set()
    unknown, resolved = [], {}
    for s in seeds:
        if s == "flywheel":
            pat = next((p for p in patterns
                        if p.get("id") == FLYWHEEL_PATTERN), None)
            if pat is None:
                raise KeyError("flywheel 别名不可解析：patterns 无 %s"
                               % FLYWHEEL_PATTERN)
            members = [m for m in pat.get("members", []) if m in by_id]
            for m in pat.get("members", []):
                if m not in by_id:
                    unknown.append({"from": "flywheel", "to": m,
                                    "why": "模式成员未登记"})
        else:
            if s not in by_id:
                raise KeyError("未知算子 id：%s（可用：%s）"
                               % (s, ", ".join(by_id)))
            members = [s]
        resolved[s] = members
        for m in members:
            order_m, cycles_m = drive_closure(registry, m)
            for oid in order_m:
                if oid not in visited:
                    visited.add(oid)
                    nodes.append(oid)
            for c in cycles_m:
                if c.get("why") == "未登记":
                    unknown.append(c)
    seen_u, unk = set(), []
    for u in unknown:
        k = (u.get("from"), u.get("to"))
        if k not in seen_u:
            seen_u.add(k)
            unk.append(u)
    order, feedback = _topo_weave(by_id, nodes)
    return {"order": order, "feedback": feedback, "unknown": unk,
            "resolved": resolved}


def dispatch_weave(root, seeds, registry=None, timeout=180,
                   receipt_path=None, write_receipt=True):
    """weave＝多种子闭包并，按依赖拓扑织序派发各算子全部载体，写执行收据。

    返回 {"plan","results","ok"}。死算子成员如实报（rc=None + skipped）且
    ok=False——编织不是洗白器：织中断就是断（fail-closed，与 drive 同纪律）。
    收据写入 fail-safe：失败不阻断执行结果，stderr 留痕。receipt_path 注入时
    只写该路径不做 rollover（自证隔离，不碰真实热收据）。"""
    registry = OPERATORS if registry is None else registry
    root = Path(root)
    plan = weave_closure(registry, seeds)
    by_id = {op["id"]: op for op in registry}
    results = []
    for oid in plan["order"]:
        carr = by_id[oid].get("carriers", [])
        if not carr:
            results.append({"op": oid, "script": None, "flag": None,
                            "rc": None, "skipped": "死算子（无载体）"})
            continue
        for c in carr:
            r = _run_one(root, c.get("script", ""), c.get("check", ""), timeout)
            results.append({"op": oid, "script": c.get("script", ""),
                            "flag": c.get("check", ""), "rc": r["rc"],
                            "stdout_tail": r.get("stdout_tail", ""),
                            "stderr_tail": r.get("stderr_tail", "")})
    executed = [r for r in results if r.get("rc") is not None]
    dead = [r for r in results if r.get("rc") is None]
    ok = bool(executed) and all(r["rc"] == 0 for r in executed) and not dead
    if write_receipt:
        try:
            _append_weave_receipt(seeds, plan, results, ok, receipt_path)
        except Exception as e:
            print("weave 收据写入失败（不阻断执行结果）：%s" % e,
                  file=sys.stderr)
    return {"plan": plan, "results": results, "ok": ok}


def _append_weave_receipt(seeds, plan, results, ok, receipt_path=None):
    """weave 收据：与 drive 同族同文件（action=weave-<种子连写>）；织序/回合
    切割/未登记目标/逐载体 rc 进 weave 字段。落盘走 _write_receipt 单一面。"""
    import hashlib
    import re as _re
    from datetime import datetime, timezone
    slug = _re.sub(r"[^0-9A-Za-z_-]+", "_",
                   "+".join(str(s) for s in seeds))[:40] or "empty"
    rid = "WEV-%s-%s" % (slug,
                         datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    blob = "\n".join(str(r.get("stdout_tail") or "") for r in results)
    _write_receipt({
        "id": rid,
        "action": "weave-%s" % slug,
        "cmd": ["growth_operators.py", "weave"] + [str(s) for s in seeds],
        "rc": 0 if ok else 1,
        "stdout_sha": hashlib.sha256(
            blob.encode("utf-8", "replace")).hexdigest()[:16],
        "stderr_tail": "",
        "before": {},
        "after": {},
        "at": datetime.now(timezone.utc).isoformat(),
        "weave": {"seeds": [str(s) for s in seeds],
                  "order": plan["order"], "feedback": plan["feedback"],
                  "unknown": plan["unknown"],
                  "results": [{k: r.get(k) for k in
                               ("op", "script", "flag", "rc", "skipped")}
                              for r in results]},
    }, receipt_path)


# ---------------------------------------------------------------------------
# 族映射
# ---------------------------------------------------------------------------
def family_map(registry=None):
    registry = OPERATORS if registry is None else registry
    by_id = {op["id"]: op for op in registry}
    prereq_edges = [{"from": op["id"], "prereq": p}
                    for op in registry for p in op.get("prereq", [])]
    drives_edges = [{"from": op["id"], "drives": d}
                    for op in registry for d in op.get("drives", [])]
    patterns = []
    for pat in PATTERNS:
        members = [m for m in pat["members"] if m in by_id]
        patterns.append({"id": pat["id"], "name": pat["name"], "law": pat["law"],
                         "members": members, "note": pat["note"]})
    combinations = [{"id": c["id"], "name": c["name"], "desc": c["desc"], "ops": c["ops"]}
                    for c in COMBINATIONS]
    ops = sorted(registry, key=lambda o: o.get("ord", 99))
    return {
        "operators": [{"ord": o.get("ord"), "id": o["id"], "name": o.get("name", ""),
                       "layer": o.get("layer", ""), "verb": o.get("verb", ""),
                       "law": o.get("law", ""), "prereq": o.get("prereq", []),
                       "drives": o.get("drives", []), "pattern": o.get("pattern", ""),
                       "status": o.get("status", ""), "gap": o.get("gap", "")}
                      for o in ops],
        "prereq_edges": prereq_edges,
        "drives_edges": drives_edges,
        "patterns": patterns,
        "combinations": combinations,
    }


def _render_map(fm):
    lines = []
    lines.append("== 算子族（按任务书序号）==")
    for o in fm["operators"]:
        lines.append("  %s %-18s [%s] %s" % (o["id"], o["name"], o["layer"], o["verb"]))
        lines.append("     律：%s" % o["law"])
        lines.append("     前提：%s  驱动：%s  模式：%s  状态：%s" % (
            ", ".join(o["prereq"]) or "—", ", ".join(o["drives"]) or "—",
            o["pattern"] or "—", o["status"]))
        lines.append("     缺口：%s" % o["gap"])
    lines.append("")
    lines.append("== 更深模式（实例族）==")
    for p in fm["patterns"]:
        lines.append("  %s（%s）：%s" % (p["name"], p["id"], ", ".join(p["members"])))
        lines.append("     %s" % p["law"])
        lines.append("     %s" % p["note"])
    lines.append("")
    lines.append("== 可执行组合（链）==")
    for c in fm["combinations"]:
        lines.append("  %s（%s）：%s" % (c["name"], c["id"], " → ".join(c["ops"])))
        lines.append("     %s" % c["desc"])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# selftest（判别力回测·负例须真开火）
# ---------------------------------------------------------------------------
def selftest():
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    tmp = Path(tempfile.mkdtemp(prefix="growth_operators_selftest_"))
    (tmp / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp / "scripts" / "ok_probe.py").write_text("print('ok')\n", encoding="utf-8")

    # 负例1：死算子（无载体）→ ERROR
    reg = [{"ord": 1, "id": "x_dead", "name": "死算子", "layer": "test", "verb": "",
            "law": "", "prereq": [], "drives": [], "pattern": "",
            "carriers": [], "consumers": [], "status": "proposed", "gap": ""}]
    a = audit(tmp, reg, sdir=tmp / "scripts")
    rep(any("死算子" in e for e in a["errors"]), "负例1：无载体算子被判 ERROR（死算子）")

    # 负例2：有载体但无消费声明 → WARN（死算子风险）
    reg = [{"ord": 1, "id": "x_nocons", "name": "无消费", "layer": "test", "verb": "",
            "law": "", "prereq": [], "drives": [], "pattern": "",
            "carriers": [{"script": "ok_probe.py", "check": "--selftest"}],
            "consumers": [], "status": "implemented", "gap": ""}]
    a = audit(tmp, reg, sdir=tmp / "scripts")
    rep(not a["errors"] and any("消费未声明" in w for w in a["warnings"]),
        "负例2：消费未声明被判 WARN（死算子风险）而非静默通过")

    # 负例3：载体脚本缺失 → ERROR
    reg = [{"ord": 1, "id": "x_missing", "name": "缺载体", "layer": "test", "verb": "",
            "law": "", "prereq": [], "drives": [], "pattern": "",
            "carriers": [{"script": "no_such_script_xyz.py", "check": "--check"}],
            "consumers": [{"script": "ok_probe.py", "check": ""}],
            "status": "implemented", "gap": ""}]
    a = audit(tmp, reg, sdir=tmp / "scripts")
    rep(any("载体缺失" in e for e in a["errors"]), "负例3：载体脚本缺失被判 ERROR")

    # 负例4：前提断裂（前提算子未登记）→ ERROR
    reg = [{"ord": 1, "id": "x_orphan", "name": "前提断裂", "layer": "test", "verb": "",
            "law": "", "prereq": ["ghost_op"], "drives": [], "pattern": "",
            "carriers": [{"script": "ok_probe.py", "check": "--selftest"}],
            "consumers": [{"script": "ok_probe.py", "check": ""}],
            "status": "implemented", "gap": ""}]
    a = audit(tmp, reg, sdir=tmp / "scripts")
    rep(any("前提断裂" in e for e in a["errors"]), "负例4：前提算子未登记被判 ERROR")

    # 负例5：未知算子派发 → KeyError
    try:
        dispatch_run(tmp, "no_such_op", registry=reg)
        rep(False, "负例5：未知算子应抛 KeyError")
    except KeyError:
        rep(True, "负例5：未知算子派发被拒（KeyError）")

    # 负例6：未知链 → KeyError
    try:
        dispatch_chain(tmp, "no_such_chain", registry=reg)
        rep(False, "负例6：未知链应抛 KeyError")
    except KeyError:
        rep(True, "负例6：未知链派发被拒（KeyError）")

    # 正控7：真实注册表 audit 无 ERROR（全部载体存在＋可编译＋前提成立）
    a_real = audit(DEFAULT_ROOT)
    rep(a_real["summary"]["errors"] == 0,
        "正控7：真实注册表 audit 无 ERROR（%d 算子全载体可解析）" % a_real["summary"]["operators"])
    rep(a_real["summary"]["implemented"] == a_real["summary"]["operators"],
        "正控7b：真实注册表全算子载体可解析（implemented）")

    # 正控8：链/模式成员全在注册表
    fm = family_map()
    ids = {o["id"] for o in fm["operators"]}
    rep(all(c["ops"] and all(o in ids for o in c["ops"]) for c in fm["combinations"]),
        "正控8：全部链的算子成员在注册表")
    rep(all(p["members"] and all(m in ids for m in p["members"]) for p in fm["patterns"]),
        "正控8b：全部模式的成员在注册表")

    # 正控9：dispatch 端到端（真跑 ok_probe.py，rc=0）
    reg = [{"ord": 1, "id": "x_run", "name": "可跑", "layer": "test", "verb": "",
            "law": "", "prereq": [], "drives": [], "pattern": "",
            "carriers": [{"script": "ok_probe.py", "check": ""}],
            "consumers": [], "status": "implemented", "gap": ""}]
    results, ok = dispatch_run(tmp, "x_run", registry=reg)
    rep(ok and results and results[0]["rc"] == 0, "正控9：dispatch 端到端真跑载体 rc=0")

    # R494 drive 自证：环图终止（visited 防环）＋环边如实＋未知种子拒＋
    # 死算子成员 fail-closed＋收据 schema（注入临时路径，不碰真实热收据）。
    # 负例判别：无 visited 的 BFS 在环图上死循环——本组通过即防环生效。
    _mk = lambda oid, drives, carr: {
        "ord": 1, "id": oid, "name": oid, "layer": "test", "verb": "",
        "law": "", "prereq": [], "drives": drives, "pattern": "",
        "carriers": carr, "consumers": [], "status": "implemented", "gap": ""}
    _probe = [{"script": "ok_probe.py", "check": ""}]
    reg = [_mk("cyc_a", ["cyc_b"], _probe), _mk("cyc_b", ["cyc_c"], _probe),
           _mk("cyc_c", ["cyc_a", "ghost_op"], _probe)]
    order, cycles = drive_closure(reg, "cyc_a")
    rep(order == ["cyc_a", "cyc_b", "cyc_c"],
        "drive 闭包：环图 BFS 终止（visited 防环·死循环负例）")
    rep(len(cycles) == 2 and {c["to"] for c in cycles} == {"cyc_a", "ghost_op"}
        and {c["why"] for c in cycles} == {"回边", "未登记"},
        "drive 闭包：回边＋未登记目标如实报（不隐藏不静默丢）")
    try:
        drive_closure(reg, "no_such_seed")
        rep(False, "drive 未知种子应抛 KeyError")
    except KeyError:
        rep(True, "drive 未知种子被拒（KeyError·退出码 2 通道）")
    r = dispatch_drive(tmp, "cyc_a", registry=reg,
                       receipt_path=tmp / "receipts.json")
    rep(r["ok"] and len(r["results"]) == 3,
        "drive 端到端：3 算子闭包真跑载体 rc=0")
    rd = json.loads((tmp / "receipts.json").read_text(encoding="utf-8"))
    rec = rd["receipts"][-1]
    rep(rec["id"].startswith("DRV-cyc_a-") and rec["action"] == "drive-cyc_a"
        and rec["rc"] == 0
        and rec["drive"]["order"] == ["cyc_a", "cyc_b", "cyc_c"],
        "drive 收据 schema：id/action/rc/drive 闭包完整（acl 收据同族）")
    reg_dead = [_mk("drv_seed", ["drv_dead"], _probe), _mk("drv_dead", [], [])]
    r2 = dispatch_drive(tmp, "drv_seed", registry=reg_dead,
                        receipt_path=tmp / "r2.json")
    rep(not r2["ok"] and any(x.get("rc") is None for x in r2["results"]),
        "drive 死算子成员→ok=False（fail-closed·驱动链断即报·不洗白）")
    order_real, cycles_real = drive_closure(OPERATORS, "topology")
    rep(len(order_real) >= 5 and any(c["why"] == "回边" for c in cycles_real),
        "drive 真实注册表：topology 闭包 ≥5 算子且 FEEDBACK 回边显形（%d 算子）"
        % len(order_real))

    # R495 weave 自证：多种子并＋依赖拓扑织序（prereq/drives 同向源先于目标）
    # ＋环回边切割显形为飞轮回合＋死算子 fail-closed＋收据 schema。
    # 判别负例：无回边切割的 DFS 在环图上死循环（本组通过＝切割纪律生效）；
    # 拓扑性质＝非 feedback 边必满足源先于目标、feedback 边必违序（环闭合边）
    # ——随机序/BFS 序必在某处违反，性质断言有判别力。
    def _weave_order_ok(plan, reg):
        by_id_w = {o["id"]: o for o in reg}
        idx = {oid: i for i, oid in enumerate(plan["order"])}
        fb = {(f["from"], f["to"]) for f in plan["feedback"]}
        nset = set(plan["order"])
        for n in nset:
            op = by_id_w[n]
            for d in op.get("drives", []):
                if d in nset and (n, d) not in fb and idx[n] > idx[d]:
                    return False
            for p in op.get("prereq", []):
                if p in nset and (p, n) not in fb and idx[p] > idx[n]:
                    return False
        return True

    reg_w = [_mk("w_a", ["w_b"], _probe), _mk("w_b", ["w_c"], _probe),
             _mk("w_c", ["w_a", "ghost_w"], _probe)]
    plan_w = weave_closure(reg_w, ["w_a"])
    rep(plan_w["order"] == ["w_a", "w_b", "w_c"]
        and plan_w["feedback"] == [{"from": "w_c", "to": "w_a", "why": "回边"}]
        and plan_w["unknown"] == [{"from": "w_c", "to": "ghost_w",
                                   "why": "未登记"}],
        "weave 织序：环图 DFS 终止＋回边切割显形＋未登记如实报（无切割负例）")
    idx_w = {o: i for i, o in enumerate(plan_w["order"])}
    rep(_weave_order_ok(plan_w, reg_w)
        and all(idx_w[f["from"]] > idx_w[f["to"]] for f in plan_w["feedback"])
        and all(plan_w["order"].count(o) == 1
                for o in ("w_a", "w_b", "w_c")),
        "weave 拓扑纪律：非 feedback 边全满足源先于目标·feedback 边必违序·节点恰一次")
    reg_w2 = reg_w + [_mk("w_x", ["w_y"], _probe), _mk("w_y", [], _probe)]
    plan_m = weave_closure(reg_w2, ["w_a", "w_x"])
    rep(sorted(plan_m["order"]) == ["w_a", "w_b", "w_c", "w_x", "w_y"]
        and len(plan_m["order"]) == len(set(plan_m["order"]))
        and _weave_order_ok(plan_m, reg_w2)
        and plan_m["feedback"] == [{"from": "w_c", "to": "w_a", "why": "回边"}],
        "weave 多种子：闭包并无重复＋拓扑纪律多种子下不变")
    try:
        weave_closure(reg_w, ["no_such_seed"])
        rep(False, "weave 未知种子应抛 KeyError")
    except KeyError:
        rep(True, "weave 未知种子被拒（KeyError·退出码 2 通道）")
    try:
        weave_closure(reg_w, ["flywheel"], patterns=[])
        rep(False, "weave flywheel 别名不可解析应抛 KeyError")
    except KeyError:
        rep(True, "weave flywheel 别名 fail-closed（PATTERNS 缺 growth-verbs 即拒）")
    reg_wd = [_mk("w_seed", ["w_dead"], _probe), _mk("w_dead", [], [])]
    r_wd = dispatch_weave(tmp, ["w_seed"], registry=reg_wd,
                          receipt_path=tmp / "weave_dead.json")
    rep(not r_wd["ok"] and any(x.get("rc") is None for x in r_wd["results"]),
        "weave 死算子成员→ok=False（fail-closed·织中断即断·与 drive 同纪律）")
    r_we = dispatch_weave(tmp, ["w_a"], registry=reg_w,
                          receipt_path=tmp / "weave_receipts.json")
    rep(r_we["ok"] and len(r_we["results"]) == 3,
        "weave 端到端：3 算子织序真跑全载体 rc=0")
    rdw = json.loads((tmp / "weave_receipts.json").read_text(encoding="utf-8"))
    recw = rdw["receipts"][-1]
    rep(recw["id"].startswith("WEV-w_a-") and recw["action"] == "weave-w_a"
        and recw["rc"] == 0
        and recw["weave"]["order"] == ["w_a", "w_b", "w_c"]
        and recw["weave"]["feedback"] == [{"from": "w_c", "to": "w_a",
                                           "why": "回边"}],
        "weave 收据 schema：id/action/rc/weave 织序＋回合完整（acl 收据同族）")
    _gw_pat = next((p for p in PATTERNS if p.get("id") == "growth-verbs"), None)
    gw = _gw_pat.get("members", []) if _gw_pat else []
    plan_f = weave_closure(OPERATORS, ["flywheel"])
    rep(bool(gw) and all(m in plan_f["order"] for m in gw)
        and plan_f["resolved"].get("flywheel") == gw
        and len(plan_f["order"]) == len(set(plan_f["order"]))
        and _weave_order_ok(plan_f, OPERATORS) and plan_f["feedback"],
        "weave 真实注册表：flywheel→growth-verbs 全成员入织＋拓扑纪律＋回合显形（%d 算子·%d 切割）"
        % (len(plan_f["order"]), len(plan_f["feedback"])))
    plan_mr = weave_closure(OPERATORS, ["flywheel", "reconcile"])
    rep("reconcile" in plan_mr["order"]
        and len(plan_mr["order"]) == len(set(plan_mr["order"]))
        and _weave_order_ok(plan_mr, OPERATORS),
        "weave 真实注册表：flywheel+reconcile 多种子并（治理股入织）拓扑纪律不变")

    ok_all = all(v for _, v in rows)
    return ok_all, rows


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _print_audit(a, as_json):
    if as_json:
        print(json.dumps(a, ensure_ascii=False, indent=1))
        return
    for r in a["rows"]:
        print("%-18s %-8s carriers=%d consumers=%d prereq=%s maturity=%s" % (
            r["id"], r["status"], r["carriers"], r["consumers"],
            ",".join(r["prereq"]) or "—", r["maturity"]))
    for e in a["errors"]:
        print("ERROR", e)
    for w in a["warnings"]:
        print("WARN ", w)
    s = a["summary"]
    print("audit：算子%d（implemented %d / consumed %d）；ERROR %d · WARN %d" % (
        s["operators"], s["implemented"], s["consumed"], s["errors"], s["warnings"]))


def main():
    ap = argparse.ArgumentParser(description="生长算子统一入口与协同层（R482）")
    ap.add_argument("command", nargs="?", default="status",
                    choices=["status", "list", "map", "run", "chain", "drive",
                             "weave", "audit", "selftest"])
    ap.add_argument("target", nargs="?",
                    help="run/chain/drive 的算子 id 或链 id；weave 第一种子（或 flywheel）")
    ap.add_argument("seeds", nargs="*",
                    help="weave 的追加种子（与 target 合并为多种子协同编织）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--flag", default=None, help="run/chain 时覆盖载体缺省 check flag")
    args = ap.parse_args()
    root = Path(args.root)

    if args.command == "selftest":
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL")
        return 0 if ok else 1

    if args.command in ("status", "list"):
        fm = family_map()
        if args.json:
            print(json.dumps({"summary": {
                "operators": len(fm["operators"]),
                "by_status": {s: sum(1 for o in fm["operators"] if o["status"] == s)
                              for s in sorted({o["status"] for o in fm["operators"]})},
                "patterns": len(fm["patterns"]),
                "combinations": len(fm["combinations"]),
                "carriers_total": sum(len(o.get("carriers", [])) for o in OPERATORS),
            }}, ensure_ascii=False, indent=1))
            return 0
        by_status = {}
        for o in fm["operators"]:
            by_status[o["status"]] = by_status.get(o["status"], 0) + 1
        print("生长算子族：%d 算子（%s）· %d 模式 · %d 组合 · %d 载体指针" % (
            len(fm["operators"]),
            " ".join("%s=%d" % (k, v) for k, v in sorted(by_status.items())),
            len(fm["patterns"]), len(fm["combinations"]),
            sum(len(o.get("carriers", [])) for o in OPERATORS)))
        print("入口：map（族映射）/ run <op>（派发）/ chain <链>（组合）/ audit（自反审计）/ selftest（判别力）")
        return 0

    if args.command == "map":
        fm = family_map()
        if args.json:
            print(json.dumps(fm, ensure_ascii=False, indent=1))
        else:
            print(_render_map(fm))
        return 0

    if args.command == "run":
        if not args.target:
            print("用法：growth_operators.py run <op-id>", file=sys.stderr)
            return 2
        try:
            results, ok = dispatch_run(root, args.target, args.flag)
        except KeyError as e:
            print("ERROR", e.args[0] if e.args else e, file=sys.stderr)
            return 2
        for r in results:
            print("[%s%s] rc=%d" % (r["script"], (" " + r["flag"]) if r["flag"] else "", r["rc"]))
            tail = (r["stderr_tail"] or r["stdout_tail"] or "").strip()
            if tail:
                print("  " + tail.splitlines()[-1][:200])
        print("run %s：%s" % (args.target, "OK" if ok else "FAIL"))
        return 0 if ok else 1

    if args.command == "chain":
        if not args.target:
            print("用法：growth_operators.py chain <chain-id>", file=sys.stderr)
            return 2
        try:
            per_op, ok = dispatch_chain(root, args.target, args.flag)
        except KeyError as e:
            print("ERROR", e.args[0] if e.args else e, file=sys.stderr)
            return 2
        for p in per_op:
            r = p["results"][0] if p["results"] else None
            print("[%s] %s" % (p["op"], "OK" if p["ok"] else "FAIL"),
                  ("rc=%d" % r["rc"]) if r else p.get("error", ""))
        print("chain %s：%s" % (args.target, "OK" if ok else "FAIL"))
        return 0 if ok else 1

    if args.command == "drive":
        if not args.target:
            print("用法：growth_operators.py drive <op-id>", file=sys.stderr)
            return 2
        try:
            r = dispatch_drive(root, args.target)
        except KeyError as e:
            print("ERROR", e.args[0] if e.args else e, file=sys.stderr)
            return 2
        for c in r["cycles"]:
            print("环边 %s→%s（%s）——BFS 以 visited 终止；环是拓扑物理性质（FEEDBACK 回边）"
                  % (c["from"], c["to"], c["why"]))
        for oid in r["order"]:
            rs = [x for x in r["results"] if x["op"] == oid]
            print("[%s] 载体 rc=%s" % (oid, ",".join(str(x["rc"]) for x in rs) or "无载体"))
        print("drive %s：%s（闭包 %d 算子；收据已写入 %s）"
              % (args.target, "OK" if r["ok"] else "FAIL",
                 len(r["order"]), RECEIPT_REL))
        return 0 if r["ok"] else 1

    if args.command == "weave":
        seeds = ([args.target] if args.target else []) + list(args.seeds or [])
        if not seeds:
            print("用法：growth_operators.py weave <seed-op-id|flywheel> [seed2 ...]",
                  file=sys.stderr)
            return 2
        try:
            r = dispatch_weave(root, seeds)
        except KeyError as e:
            print("ERROR", e.args[0] if e.args else e, file=sys.stderr)
            return 2
        for f in r["plan"]["feedback"]:
            print("飞轮回合切割 %s→%s（%s）——回边切割显形；织序以拓扑纪律终止，环不隐藏"
                  % (f["from"], f["to"], f["why"]))
        for u in r["plan"]["unknown"]:
            print("未登记驱动目标 %s→%s（如实报不静默丢）" % (u["from"], u["to"]))
        for oid in r["plan"]["order"]:
            rs = [x for x in r["results"] if x["op"] == oid]
            print("[%s] 载体 rc=%s" % (oid, ",".join(str(x["rc"]) for x in rs) or "无载体"))
        print("weave %s：%s（织 %d 算子 · %d 飞轮回合切割；收据已写入 %s）"
              % ("+".join(seeds), "OK" if r["ok"] else "FAIL",
                 len(r["plan"]["order"]), len(r["plan"]["feedback"]),
                 RECEIPT_REL))
        return 0 if r["ok"] else 1

    if args.command == "audit":
        a = audit(root)
        _print_audit(a, args.json)
        return 0 if a["summary"]["errors"] == 0 else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
