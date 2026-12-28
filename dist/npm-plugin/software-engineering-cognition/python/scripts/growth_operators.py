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
  dispatch  单一入口调用任一算子（run）或按动词链组合（chain）
  audit     自反审计——载体可解析吗/消费被声明吗/前提成立吗（纯信号）
  selftest  判别力回测——负例须真开火（死算子/缺载体/无消费/前提断裂）

每个算子的真相源仍是其载体脚本；本模块只登记指针，不复制逻辑，
不引入外部依赖（无 cg/灵枢，仅标准库＋subprocess）。

## 自指（骨架对账律适用于本模块自身）

audit 与 skeleton_reconciliation 面 A 同构轻量探针：载体脚本存在＋语法
可编译；声明了消费而消费脚本缺失＝ERROR，未声明消费＝WARN（死算子风险）。
消费契约与落地债务见 references/128 §六：selftest＝对账环判别面（即刻被
消费）；gate 体检位＋carrier-manifest 护照登记＝声明债务（本轮写范围不含
其文件，不冒充已机制化）。

用法：
  python scripts/growth_operators.py status [--json]     # 族概要
  python scripts/growth_operators.py map [--json]        # 族映射（关联/模式/组合）
  python scripts/growth_operators.py run <op-id> [--flag <flag>]   # 派发到载体
  python scripts/growth_operators.py chain <chain-id>               # 动词链组合
  python scripts/growth_operators.py audit [--json]     # 自反审计（纯信号无写入）
  python scripts/growth_operators.py selftest           # 判别力回测
退出码：0＝无 ERROR；1＝有 ERROR 或执行失败；2＝用法错误（未知算子/链）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent

# ---------------------------------------------------------------------------
# 算子注册表（registry·族映射入库）
# 字段：ord＝任务书序号；layer＝族层；law＝母律；prereq＝前提算子 id；
# drives＝驱动对象；pattern＝所属更深模式 id；carriers＝实现载体（check 为
# 只读探针 flag）；consumers＝消费声明（check 为 gate 体检位名或空＝视图消费）；
# status＝implemented/partial/proposed（诚实）；gap＝诚实缺口。
# 注册表按依赖序排列（基底在前）；展示按 ord。
# ---------------------------------------------------------------------------
OPERATORS = [
    {
        "ord": 7, "id": "topology", "name": "拓扑生长", "layer": "基底",
        "verb": "节点＋六类关系（ORDER/DEPEND/RECONCILE/CONTAIN/EQUIV/FEEDBACK）·纵桥 derived_by·横桥邻轮",
        "law": "生长拓扑（references/120 §二）：认知沿时间（轮次/会话）与空间（层/族）生长，按生长补齐拓扑；饥饿触发指缺、不伪造边",
        "prereq": [], "drives": ["lifecycle", "hunger"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "abstraction_lattice.py", "check": "--check"},
            {"script": "cognition_graph.py", "check": "--selftest"},
            {"script": "cognition_topology.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_abstraction_lattice"},
        ],
        "status": "implemented",
        "gap": "拓扑落后生长（格陈旧实测）；认知级 FEEDBACK 回边稀少（references/120 §八：3 条）",
    },
    {
        "ord": 1, "id": "lifecycle", "name": "生命周期", "layer": "状态",
        "verb": "生→长→审→老→退（register→review→use→pin/promote→retire）",
        "law": "M-273（R392）：生命周期是认知第一性属性，不是 references 附属功能",
        "prereq": ["topology"], "drives": ["producer_consumer"], "pattern": "lifecycle-law",
        "carriers": [
            {"script": "carrier_lifecycle.py", "check": "--selftest"},
            {"script": "ref_lifecycle.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "pattern_governance.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "事件协议已跨载体推广（references/criteria/docket），但台账认知条目（N/M/D/C/R）的老化/退场仍靠人工处置（obs/waived/debt/closed），无独立状态机",
    },
    {
        "ord": 2, "id": "producer_consumer", "name": "生产者-消费者", "layer": "活力",
        "verb": "无消费者＝死（hungry 检测；声明须有消费载体）",
        "law": "essence-contract _law②＋M-278/M-279 骨架对账律：每条认知须同时有声明与消费载体，缺任一即 UNPROVEN",
        "prereq": ["topology"], "drives": ["absorption"], "pattern": "producer-consumer-law",
        "carriers": [
            {"script": "skeleton_reconciliation.py", "check": "--selftest"},
            {"script": "reflow_guard.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_skeleton_reconciliation"},
        ],
        "status": "implemented",
        "gap": "面 A 轻量探针＝存在＋编译，不跑完整 --check；hungry 检测散落多脚本、无统一读数",
    },
    {
        "ord": 3, "id": "hunger", "name": "饥饿检测", "layer": "活力",
        "verb": "空格/无消费/缺边＝饥饿信号（指缺、不伪造边凑全）",
        "law": "饥饿触发指缺（references/63 §5、120 §四）：量纲缺口/孤岛/伪环是补齐目标，诚实登记不造假",
        "prereq": ["producer_consumer", "topology"], "drives": ["capture_gap"], "pattern": "producer-consumer-law",
        "carriers": [
            {"script": "abstraction_lattice.py", "check": "--check"},
            {"script": "gap_probe.py", "check": "--json"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_abstraction_lattice"},
            {"script": "growth_loop.py", "check": "--write"},
        ],
        "status": "implemented",
        "gap": "三类饥饿信号（拓扑饥饿/量纲缺口/伪环）未整合为统一「饥饿读数」；gap_probe 按需注入、非定期探测",
    },
    {
        "ord": 4, "id": "reconcile", "name": "对账/比较", "layer": "验证",
        "verb": "声明→比较→纠偏（say-do 对齐/骨架对账/轮次对账/吸收审计）",
        "law": "reconciliation-triangle-v1 对账三角：期望声明→实际比较→偏差纠正（跨域同构：say-do/规格漂移/DbC/PDCA 之 Check）；偏差腿纪律：代理量不升格为直接量",
        "prereq": ["lifecycle"], "drives": ["non_instance_fix"], "pattern": "reconciliation-triangle",
        "carriers": [
            {"script": "say_do_alignment.py", "check": "--selftest"},
            {"script": "skeleton_reconciliation.py", "check": "--selftest"},
            {"script": "round_alignment.py", "check": "--selftest"},
            {"script": "absorption_audit.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_say_do_alignment"},
            {"script": "cognition_gate.py", "check": "check_skeleton_reconciliation"},
        ],
        "status": "implemented",
        "gap": "对账三角多实例并存但无统一「对账台账」——各实例结果散落各自视图，跨实例对账（谁对了谁的账、偏差是否被纠正）无读数",
    },
    {
        "ord": 5, "id": "absorption", "name": "吸收深度", "layer": "深度",
        "verb": "引用→内化→复用（L1-L5/stage1-3：记下→比较→验证推广）",
        "law": "吸收深度分级（references/68、125）：真吸收＝落地消费∧评价使用∧实践考好；记进台账只是「写下」≠消费",
        "prereq": ["producer_consumer"], "drives": ["reflow"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "absorption_depth.py", "check": "--selftest"},
            {"script": "absorption_engagement.py", "check": "--selftest"},
            {"script": "absorption_audit.py", "check": "--check"},
            {"script": "deep_absorption.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_absorption_audit"},
            {"script": "pattern_governance.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "真吸收率低（references/125 实测 1.1%）——深度追踪在、真实消费稀少；四脚本口径交叠（stage/L 级/位置矩阵），统一读数＝absorption_engagement",
    },
    {
        "ord": 6, "id": "reflow", "name": "回流", "layer": "运动",
        "verb": "洞察回产生层（判据 check_*/元门禁脚本/协议文档/SOP 才算闭环）",
        "law": "产生层回流律（R464 机制③）：认知须回流产生层才算闭环；回流带验证态、落点须被对账环检出（120 §四）",
        "prereq": ["lifecycle"], "drives": ["topology"], "pattern": "growth-verbs",
        "carriers": [
            {"script": "reflow.py", "check": "--selftest"},
            {"script": "practice_reflow.py", "check": "--selftest"},
            {"script": "reflow_guard.py", "check": "--selftest"},
            {"script": "dimension_reflow.py", "check": "--selftest"},
            {"script": "reflow_transport.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_dimension_reflow"},
            {"script": "absorption_engagement.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "回流≠消费（R466 实测 33.3% 死回流）；回流落点真验证靠声明补正逐条打（C-348..364），无自动落点核验",
    },
    {
        "ord": 8, "id": "fixed_point", "name": "不动点/幂等", "layer": "收敛",
        "verb": "派生视图字节级幂等方收敛（拓扑序全刷＋不动点迭代）",
        "law": "C-379：派生视图须字节级幂等方收敛，易变输出（哈希乱序/墙钟）是收敛天敌；不动点只是动态输入的安全网，非依赖图欠账的遮羞布",
        "prereq": ["reconcile", "topology"], "drives": [], "pattern": "reconciliation-triangle",
        "carriers": [
            {"script": "refresh_all.py", "check": "--verify"},
            {"script": "history_scope.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": ""},
        ],
        "status": "implemented",
        "gap": "依赖图假环（解析器过近似）待根因工程；收敛判据只比 src_hash 字段，字节级幂等靠各视图自守",
    },
    {
        "ord": 9, "id": "non_instance_fix", "name": "非实例修复", "layer": "元修复",
        "verb": "修产生层非个例（改判据/机制逻辑本身，惠及所有未来轮）",
        "law": "矛盾消融五步法③（R449）：非实例修复＝改判据逻辑本身；修复须有判别力（selftest 负例真开火，无判别力＝未修）；fail-closed",
        "prereq": ["reconcile"], "drives": [], "pattern": "",
        "carriers": [
            {"script": "remediation_registry.py", "check": "--selftest"},
        ],
        "consumers": [
            {"script": "say_do_alignment.py", "check": "--selftest"},
        ],
        "status": "partial",
        "gap": "无独立载体脚本——是纪律（五步法）＋remediation_registry 编排（warning→类规则→动作→复验）；「修复是否真到产生层」无直接机检，靠 selftest 判别案证明",
    },
    {
        "ord": 10, "id": "capture_gap", "name": "捕获缺口", "layer": "元捕获",
        "verb": "元算子：发现「实践洞察未自动流入吸收」并捕获之",
        "law": "捕获缺口律：实践洞察不自动流入吸收管线（捕获缺口是元缺口）；缺口驱动注入须来自「系统状态 vs 权威源」差异（A0 信息差律，gap_probe）",
        "prereq": ["hunger"], "drives": ["reflow"], "pattern": "",
        "carriers": [
            {"script": "meta_gap.py", "check": "--selftest"},
            {"script": "candidate_feed.py", "check": "--check"},
        ],
        "consumers": [
            {"script": "cognition_gate.py", "check": "check_gap_injection_hard"},
            {"script": "active_cognition_loop.py", "check": ""},
        ],
        "status": "partial",
        "gap": "捕获仍是探针驱动（按需注入/定期扫描），「实践洞察自动流入吸收」未机制化；harvest 外源裁定半开（默认 dry-run）",
    },
]

# 更深模式（同一模式的实例族）——算子不是十个孤立点，是四个模式的实例
PATTERNS = [
    {
        "id": "reconciliation-triangle", "name": "对账三角",
        "law": "reconciliation-triangle-v1：期望声明→实际比较→偏差纠正（跨域同构：say-do/规格漂移/DbC/PDCA 之 Check/outline-first）",
        "members": ["reconcile", "fixed_point"],
        "note": "say_do/skeleton/round/absorption_audit 均为 reconcile 实例；不动点＝重算幂等对账（字节级相同＝声明成立）",
    },
    {
        "id": "producer-consumer-law", "name": "生产者-消费者律",
        "law": "essence-contract _law②＋M-278/M-279：每条认知须有声明＋消费载体，缺任一即 UNPROVEN；无消费者＝死",
        "members": ["producer_consumer", "hunger"],
        "note": "死骨架检测（面 A）与饥饿检测是同一律的两面：前者判「消费不存在」，后者量「饥饿程度」",
    },
    {
        "id": "lifecycle-law", "name": "生命周期律",
        "law": "M-273（R392）：生命周期是认知第一性属性，不是 references 附属功能",
        "members": ["lifecycle"],
        "note": "同一事件协议跨载体推广（references/criteria/docket/mechanism/growth）",
    },
    {
        "id": "growth-verbs", "name": "生长动词链",
        "law": "认知沿拓扑生长（topology），经生命周期-state（lifecycle），被消费（producer_consumer）而深（absorption），回流产生层（reflow）成 FEEDBACK 环",
        "members": ["topology", "lifecycle", "producer_consumer", "absorption", "reflow"],
        "note": "「生长」的完整动词链：生→长→审→老→退 × 消费→内化→回流",
    },
]

# 可执行组合（链）——组合即新算子（元算子），被 selftest 审计
COMBINATIONS = [
    {
        "id": "growth-chain", "name": "生长动词链",
        "desc": "基底→状态→消费→深度→回流（FEEDBACK 回边成环）",
        "ops": ["topology", "lifecycle", "producer_consumer", "absorption", "reflow"],
    },
    {
        "id": "reconcile-triangle", "name": "对账三角＋幂等＋产生层修复",
        "desc": "对账→不动点验证→偏差非实例修复（治理机制的组合）",
        "ops": ["reconcile", "fixed_point", "non_instance_fix"],
    },
    {
        "id": "vitality-audit", "name": "活力审计",
        "desc": "死/活判定→饥饿读数→深度读数",
        "ops": ["producer_consumer", "hunger", "absorption"],
    },
    {
        "id": "meta-repair", "name": "治理元算子",
        "desc": "发现缺（饥饿）→捕获（缺口）→修产生层（非实例）",
        "ops": ["hunger", "capture_gap", "non_instance_fix"],
    },
]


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
                    choices=["status", "list", "map", "run", "chain", "audit", "selftest"])
    ap.add_argument("target", nargs="?", help="run/chain 的算子 id 或链 id")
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

    if args.command == "audit":
        a = audit(root)
        _print_audit(a, args.json)
        return 0 if a["summary"]["errors"] == 0 else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
