#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据解释器 v0（影子模式）：把「判据声明」当规格，与「实现事实」对账并产出调度计划。

建设必要性（先判再建，R156）：
  1) 手写调度点已 51 处（gate 主流程里 `_x_err, _x_warn, _x_rows = check_x(...)`），
     每加一条判据要改三处：主流程 + .criteria-index.json + scope_check 射程声明。
     三处手改 = 三处可漂移 = 判据系统自身的在场依赖。
  2) 项目实践已给出同向结论（《人物志》C-TOOLBLOAT：工具链膨胀 = 规则被写成代码，
     解法是声明式判据引擎）。此处不重复造轮子，按同一结论落地。
  3) 消费者真实存在且不止一处：CT 声明↔实现对账、SC 射程自检、gate 调度、文档矩阵生成。

不建什么（防过度设计，也防「解释器变成新膨胀源」）：
  - 不建通用执行 DSL：判据逻辑仍是 Python 函数，解释器只负责「按声明调度 + 校验量纲」。
  - 不在本版改动 gate 行为：**影子模式**只对账、出计划，不改调度顺序。
    切主调度需连续 3 轮影子对账一致（UNPROVEN 不冒充已通），属 R2 裁定。

对账三类（缺陷量各不相同，分开报，不合并计数）：
  A ORPHAN_DECL      声明有、gate 无调用点 -> 判据「写着但没跑」
  B UNREGISTERED_IMPL 实现有、索引无声明   -> 判据「跑着但不可追溯」
  C DIM_INCOMPLETE   cell/scope/universe 缺 -> 五量纲不全，作用域无从判

用法：
    python criteria_interp.py --root <skill> --audit [--json]
    python criteria_interp.py --root <skill> --schedule
"""
import argparse
import ast
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = "archive/.criteria-index.json"
GATE = "scripts/cognition_gate.py"
REQUIRED = ("cell", "scope", "universe", "desc")


def load_index(root):
    p = Path(root) / INDEX
    d = json.loads(p.read_text(encoding="utf-8"))
    return d, p


def callsites(gate_py):
    """AST 抽 gate 的判据调用点：主流程里对 check_* 的调用（含脚本 module#fn 形式不在此列）。"""
    src = gate_py.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(src)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id.startswith("check_"):
                names.add(f.id)
    return names, src


def audit(root):
    d, p = load_index(root)
    crit = d.get("criteria", {})
    site, src = callsites(Path(root) / GATE)

    decl_gate = {k.split("#")[-1] for k in crit if "#" not in k}
    orphan = sorted(decl_gate - site)
    unreg = sorted(site - decl_gate)

    # 取值域必须由索引**声明**；未声明时不得由解释器自定一套（那就是用词表冒充规则，
    # 也正是本判据要防的缺陷）。未声明只报 1 条「取值域缺失」，不逐条判 39 条非法。
    domain = d.get("universe_domain") or {}
    role_enum, kind_enum = domain.get("role"), domain.get("kind")
    observed = {"role": {}, "kind": {}}
    for v in crit.values():
        uni = v.get("universe") or {}
        for f in ("role", "kind"):
            observed[f][str(uni.get(f))] = observed[f].get(str(uni.get(f)), 0) + 1

    dim_bad = []
    for k, v in crit.items():
        miss = [x for x in REQUIRED if not v.get(x)]
        cell = v.get("cell") or []
        if not (isinstance(cell, list) and len(cell) == 2
                and cell[0] in d.get("objects", [])
                and cell[1] in d.get("relations", [])):
            miss.append("cell∉对象×关系取值域")
        uni = v.get("universe") or {}
        if role_enum and uni.get("role") not in role_enum:
            miss.append("universe.role∉已声明取值域")
        if kind_enum and uni.get("kind") not in kind_enum:
            miss.append("universe.kind∉已声明取值域")
        if miss:
            dim_bad.append({"id": k, "missing": miss})

    # 调度计划：按 (对象×关系) 载体格分组。这是格，不是机制族；
    # R356 已撤除族成员数上限，这里只报分布，不得再拿 12 当阈值。
    cells = {}
    for k, v in crit.items():
        c = v.get("cell") or ["?", "?"]
        cells.setdefault("%s×%s" % (c[0], c[1]), []).append(k.split("#")[-1])

    return {
        "index": str(p), "criteria": len(crit), "callsites": len(site),
        "orphan_decl": orphan, "unregistered_impl": unreg,
        "dim_incomplete": dim_bad,
        "universe_domain_declared": bool(role_enum or kind_enum),
        "universe_observed": observed,
        "cell_groups": {k: sorted(v) for k, v in sorted(cells.items())},
        "cell_sizes": {k: len(v) for k, v in sorted(cells.items())},
        "verdict": ("PASS" if not orphan and not unreg and not dim_bad
                    and (role_enum or kind_enum) else "GAP"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(HERE.parent))
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--schedule", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = audit(Path(a.root).resolve())
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["verdict"] == "PASS" else 1
    if a.schedule:
        for cell, names in r["cell_groups"].items():
            print("%-22s %2d  %s" % (cell, len(names), " ".join(n[:26] for n in names)))
        return 0
    print("[CI] 声明 %d / 调用点 %d / verdict=%s" % (
        r["criteria"], r["callsites"], r["verdict"]))
    if r["orphan_decl"]:
        print("  A 孤儿声明（写着没跑）：%s" % ", ".join(r["orphan_decl"]))
    if r["unregistered_impl"]:
        print("  B 未登记实现（跑着不可追溯）：%s" % ", ".join(r["unregistered_impl"]))
    if not r["universe_domain_declared"]:
        print("  D 取值域未声明：索引未给 universe_domain{role,kind}，"
              "解释器不得自定取值域；观测分布 role=%s kind=%s"
              % (r["universe_observed"]["role"], r["universe_observed"]["kind"]))
    if r["dim_incomplete"]:
        print("  C 五量纲不全 %d 条：" % len(r["dim_incomplete"]))
        for x in r["dim_incomplete"][:8]:
            print("     - %-46s %s" % (x["id"][:46], ",".join(x["missing"])))
    sizes = r["cell_sizes"]
    largest = max(sizes.items(), key=lambda kv: kv[1]) if sizes else ("-", 0)
    print("  载体格 %d，最大格 %s=%d（纯分布；无成员数上限）" % (
        len(sizes), largest[0], largest[1]))
    return 0 if r["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
