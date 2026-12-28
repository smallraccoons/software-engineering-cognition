#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dep_audit · 依赖边逐条核真假＋环分类＋并行安全审计（只读，不写任何产物）.

对 refresh_all 的依赖图做根因审计：
1. 旧解析（任意 archive/*.json 字面量＝输入）vs 新解析（dep_graph 消费上下文）
   逐边对照：旧边判 TRUE（有读/哈希消费证据）或 FALSE（死常量/文档串/声明表/
   写目标——附证据上下文）。
2. 环分类：旧图 SCC vs 新图 SCC。假环＝旧图有、新图消失的 SCC（假边消除即破）；
   真环＝新图仍存在的 SCC（真循环依赖，须断环或诚实记债务，不得靠不动点遮）。
3. 并行安全审计：多脚本同产物（out 冲突）、写非自身产物目标（跨写风险）。
4. 解析健康：ast_ok 覆盖率、被消费的非视图输入（陈旧性预言须覆盖）。

用法：python scripts/dep_audit.py [--json]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import dep_graph as DG  # noqa: E402

ARCHIVE_JSON_RE = re.compile(r'"(archive/[^"]+\.json)"')


def legacy_scan(path: Path):
    """旧 refresh_all 解析逻辑（dep_graph.legacy_scan，供对照）。"""
    return DG.legacy_scan(path)


def classify_occurrences(path: Path, out_rel: str):
    """对源码中每个旧正则命中的 archive 字面量，给出出现上下文证据。

    上下文：read（读调用子树）/ hash（哈希函数体）/ write（写调用子树）/
    doc（文档串）/ const-def（仅模块常量定义处，无任何消费引用）/ other
    （声明表、示例数据、错误消息等其余出现）。
    """
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(src)
    except (OSError, SyntaxError):
        return {}
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            consts[n.targets[0].id] = n.value.value
    docstrings = DG._docstring_ids(tree)
    lits = set(ARCHIVE_JSON_RE.findall(src))
    occ = {lit: set() for lit in lits}

    def mark(s, ctx):
        if s in occ:
            occ[s].add(ctx)

    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        fname = DG._call_name(n.func)
        if fname is None:
            continue
        if fname == "open" and DG._open_is_write(n):
            if DG._has_path_ctor(n):
                for s in DG._subtree_strings(n, consts):
                    mark(s, "write")
        elif fname in DG.CONSUME_FUNCS:
            for s in DG._subtree_strings(n, consts):
                mark(s, "read")
        elif fname in DG.WRITE_FUNCS:
            ctor = (isinstance(n.func, ast.Attribute) and DG._has_path_ctor(n.func.value)) \
                or any(DG._has_path_ctor(a) for a in n.args) \
                or any(DG._has_path_ctor(k.value) for k in n.keywords)
            if ctor:
                for s in DG._subtree_strings(n, consts):
                    mark(s, "write")
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in DG.HASH_FNS:
            for sub in ast.walk(n):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    if id(sub) in docstrings:
                        mark(sub.value, "doc")
                    else:
                        mark(sub.value, "hash")
                elif isinstance(sub, ast.Name) and sub.id in consts:
                    mark(consts[sub.id], "hash")
    # 文档串出现
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) in docstrings:
            mark(n.value, "doc")
    # 模块常量定义处（仅定义、无消费引用 → const-def）
    const_defs = set()
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) \
                and isinstance(n.value.value, str):
            const_defs.add(n.value.value)
    # 写函数所在函数内经路径构造绑定的字面量（p=_eng(X); p.write_text(...)）
    for n in ast.walk(tree):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        has_write = any(isinstance(c, ast.Call) and DG._call_name(c.func) in DG.WRITE_FUNCS
                        for c in ast.walk(n))
        if not has_write:
            continue
        for c in ast.walk(n):
            if isinstance(c, ast.Call) and DG._call_name(c.func) in DG.PATH_CTOR_FUNCS:
                for s in DG._subtree_strings(c, consts):
                    mark(s, "write")
    for lit, ctxs in occ.items():
        if not ctxs:
            ctxs.add("const-def" if lit in const_defs else "other")
        elif ctxs <= {"const-def"}:
            pass
    # 仅定义处出现且无其他上下文 → const-def（死常量）
    for lit in list(occ):
        if occ[lit] == set():
            occ[lit] = {"const-def"} if lit in const_defs else {"other"}
    return occ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    scripts_dir = DG.Path(str(HERE)) if hasattr(DG, "Path") else Path(str(HERE))
    legacy, precise = {}, {}
    for p in sorted(scripts_dir.glob("*.py")):
        if ".bak" in p.name:
            continue
        li = legacy_scan(p)
        if li:
            legacy[p.name] = li
        pi = DG.scan_script(p)
        if pi:
            precise[p.name] = pi

    # out→script 映射（两套各自建，对照用）
    def out_map(info):
        m = {}
        for name, v in info.items():
            m.setdefault(v["out"], name)
        return m
    l_out, p_out = out_map(legacy), out_map(precise)
    l_deps = {}
    for name, v in legacy.items():
        l_deps[name] = {w for w in (l_out.get(i) for i in v["inputs"]) if w and w != name}
    p_deps = DG.build_deps(precise, p_out)

    report = {"refreshers_legacy": len(legacy), "refreshers_precise": len(precise),
              "ast_ok": sum(1 for v in precise.values() if v.get("ast_ok")),
              "ast_fail": [n for n, v in precise.items() if not v.get("ast_ok")],
              "out_collisions": [], "edge_verdicts": [], "false_edges": [],
              "new_true_edges": [], "legacy_sccs": [], "precise_sccs": [],
              "self_loops": [], "external_writes": [], "nonview_inputs": set()}

    # out 冲突（并行安全前提：每产物唯一产出者）
    seen = {}
    for name, v in precise.items():
        if v["out"] in seen:
            report["out_collisions"].append((v["out"], seen[v["out"]], name))
        else:
            seen[v["out"]] = name

    # 逐边核真假：旧图每条边，取产生者产物字面量，查出现上下文证据
    for name in sorted(legacy):
        v = legacy[name]
        try:
            occ = classify_occurrences(HERE / name, v["out"])
        except Exception:  # noqa: BLE001
            occ = {}
        for inp in sorted(v["inputs"]):
            w = l_out.get(inp)
            if not w or w == name or w not in legacy:
                continue
            ctxs = sorted(occ.get(inp, {"<无出现记录>"}))
            true_ctx = {"read", "hash"} & set(ctxs)
            verdict = "TRUE" if true_ctx else "FALSE"
            rec = {"edge": "%s -> %s" % (name, w), "file": inp, "verdict": verdict,
                   "contexts": ctxs, "evidence": sorted(true_ctx)}
            report["edge_verdicts"].append(rec)
            if verdict == "FALSE":
                report["false_edges"].append(rec)

    # 新图独有边（旧解析漏掉的真边＝欠近似，须曝光）
    l_edge_set = {(n, w) for n, ws in l_deps.items() for w in ws}
    p_edge_set = {(n, w) for n, ws in p_deps.items() for w in ws}
    for n, w in sorted(p_edge_set - l_edge_set):
        report["new_true_edges"].append({"edge": "%s -> %s" % (n, w)})

    # 环分类
    nodes = set(precise)
    for comp in DG.scc(nodes, l_deps):
        if len(comp) > 1:
            report["legacy_sccs"].append(comp)
    for comp in DG.scc(nodes, p_deps):
        if len(comp) > 1:
            report["precise_sccs"].append(comp)

    # 自消费（读自身产物做陈旧检查——非依赖边，记录在案）
    for name, v in precise.items():
        if v["out"] in v.get("inputs_all", set()):
            report["self_loops"].append(name)

    # 并行安全：写非自身产物目标
    for name, v in precise.items():
        for t in sorted(v.get("writes", set())):
            owner = p_out.get(t)
            report["external_writes"].append(
                {"writer": name, "target": t,
                 "kind": "别的视图产物" if owner else "非视图文件",
                 "owner": owner})
        for t in sorted(v.get("inputs_all", set())):
            if not t.endswith(".json") or not ARCHIVE_JSON_RE.match('"%s"' % t):
                report["nonview_inputs"].add("%s: %s" % (name, t))

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1, default=sorted))
        return

    print("== dep_audit · 依赖边逐条核真假 ==")
    print("刷新器：旧解析 %d / 新解析 %d；ast_ok %d%s"
          % (len(legacy), len(precise), report["ast_ok"],
             "" if not report["ast_fail"] else "；解析失败：%s" % report["ast_fail"]))
    print("out 冲突：%d%s" % (len(report["out_collisions"]),
                              "" if not report["out_collisions"] else report["out_collisions"]))
    tv = sum(1 for e in report["edge_verdicts"] if e["verdict"] == "TRUE")
    fv = len(report["false_edges"])
    print("\n-- 旧图依赖边判定（共 %d 条：TRUE %d / FALSE %d）--" % (len(report["edge_verdicts"]), tv, fv))
    for e in report["edge_verdicts"]:
        tag = "✓真" if e["verdict"] == "TRUE" else "✗假"
        print("  %s %-55s %s  证据:%s" % (tag, e["edge"], e["file"], ",".join(e["contexts"])))
    if report["new_true_edges"]:
        print("\n-- 新解析补回的真边（旧解析漏掉）：%d --" % len(report["new_true_edges"]))
        for e in report["new_true_edges"]:
            print("  + %s" % e["edge"])
    print("\n-- 环分类 --")
    print("旧图 SCC（>1）：%d %s" % (len(report["legacy_sccs"]), report["legacy_sccs"]))
    print("新图 SCC（>1）：%d %s" % (len(report["precise_sccs"]), report["precise_sccs"]))
    false_cycles = [c for c in report["legacy_sccs"]
                    if c not in report["precise_sccs"]]
    print("假环（假边消除即破）：%d %s" % (len(false_cycles), false_cycles))
    print("真环（须断环或记债务）：%d %s" % (len(report["precise_sccs"]), report["precise_sccs"]))
    if report["self_loops"]:
        print("\n自消费（读自身产物做陈旧检查，非边）：%d %s"
              % (len(report["self_loops"]), report["self_loops"]))
    ext = [w for w in report["external_writes"] if w["kind"] == "别的视图产物"]
    print("\n-- 并行安全：跨视图写目标（须人工核）：%d --" % len(ext))
    for w in ext:
        print("  ! %s 写 %s（产物属主 %s）" % (w["writer"], w["target"], w["owner"]))
    nonview = sorted(report["nonview_inputs"])
    print("\n被消费的非视图输入（陈旧性预言须覆盖，%d 条）：" % len(nonview))
    for s in nonview[:40]:
        print("  - %s" % s)
    if len(nonview) > 40:
        print("  …共 %d 条" % len(nonview))


if __name__ == "__main__":
    main()
