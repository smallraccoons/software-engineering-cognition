#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dep_graph · 视图刷新依赖图精确推导（AST 消费上下文识别，产生层非实例修复）.

## 第一性

视图 V 依赖 W ⇔ V 生成产物时**实际读取** W 的产物文件。「读没读」不能从
「源码里有没有这个字符串」推断：旧解析器（refresh_all 的 ARCHIVE_JSON_RE）把
源码中任何 ``"archive/x.json"`` 字面量都当输入——死常量、文档串、after 声明表、
示例数据一并计入，产生假边。实测例：crosscut_miner 的
``ACL_REL = "archive/.active-cognition-loop.json"`` 定义后从未被消费
（R330 已把 ACL 从 src_hash 剔除，源码仅剩注释提及），却与
active_cognition_loop 构成假环。假环迫使图退化为「环成员置末尾＋不动点全刷」，
不动点安全网由此变成图欠账的遮羞布。

## 消费上下文识别（仅 stdlib ast，零私有状态依赖）

字符串字面量计入 V 的输入，当且仅当出现于以下消费上下文之一：

1. **读调用**：字面量（或经模块常量表解析的 Name 引用）出现在文件消费调用
   （``_load`` / ``load`` / ``open`` / ``.read_text`` / ``.read_bytes``）的参数
   或接收者子树内。``open`` 的写模式（w/a/+）不计。``_eng(x).read_text()``
   这类「路径构造＋链式读」经接收者子树覆盖。
2. **哈希函数体**：名为 ``_src_hash`` / ``_source_hash`` / ``_sources_hash``
   的函数体内出现的字面量与常量表 Name——这类函数体常以 for 元组形式枚举
   真实输入（字面量不是任何调用的参数），是 src_hash 的第一手证据。

明确不计（旧解析器的假边来源）：文档串（AST 中是 Expr 常量语句）、注释
（AST 中不存在）、模块常量定义处本身（定义≠消费；常量被消费才计入）、
after/outputs 声明表与示例数据（不在上述两种上下文）。

## 导出

- ``scan_script(path)`` → ``{out, flag, inputs, inputs_all, occ, ast_ok}``
  （inputs＝被消费的 archive/*.json；inputs_all＝被消费的一切路径字面量，
  供陈旧性 mtime 预言；occ＝字面量→消费上下文，供审计）
- ``build_deps(refreshers, out_to_script)`` → ``deps``（V→{W}）
- ``scc(nodes, deps)`` → 强连通分量（迭代 Tarjan）
- ``topo_layers(refreshers, deps)`` → ``(layers, cycle_members)``
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

OUT_CONST_RE = re.compile(
    r'^(?:OUT_REL|OUT|state_rel|STATE_REL|OUT_PATH|VIEW_REL|VIEW)\s*=\s*"([^"]+\.json)"',
    re.M)

# 文件消费调用：参数/接收者里出现的路径字面量＝真输入。
CONSUME_FUNCS = {"_load", "load", "open", "read_text", "read_bytes", "read"}
# 写调用（审计并行安全用：非自身产物的写目标须人工核）。
WRITE_FUNCS = {"write_text", "write_bytes", "dump", "save"}
# src_hash 族函数名（仓内约定；AL 的 _declared_output_deps 同款名单）。
HASH_FNS = {"_src_hash", "_source_hash", "_sources_hash"}
# 路径构造函数（本身不消费；其参数经外层读/写调用或哈希函数体间接计入）。
PATH_CTOR_FUNCS = {"_eng", "eng", "st", "get", "Path", "os_path_join"}

ARCHIVE_JSON_RE = re.compile(r'^archive/.*\.json$')
ANY_ARCHIVE_JSON_RE = re.compile(r'"(archive/[^"]+\.json)"')
_WRITE_MODE_RE = re.compile(r'^[wax+]')


def detect_flag(src: str):
    """刷新 flag：--write-view 优先于 --write；兼容 argparse 与 sys.argv 两种写法。"""
    if '"--write-view"' in src:
        return "--write-view"
    if '"--write"' in src:
        return "--write"
    return None


def legacy_scan(path: Path):
    """旧 refresh_all 解析逻辑（原样保留，仅供 dep_audit 对照假边消除）：
    任意 archive/*.json 字面量＝输入。产生层已被 scan_script 取代——此函数
    存在的唯一意义是让「旧图 vs 新图」的差可机检，防止假边修复退化为实例补丁。"""
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    flag = detect_flag(src)
    if not flag:
        return None
    m = OUT_CONST_RE.search(src)
    if not m:
        return None
    out_rel = m.group(1)
    inputs = {f for f in ANY_ARCHIVE_JSON_RE.findall(src) if f != out_rel}
    return {"out": out_rel, "inputs": inputs, "flag": flag}


def _call_name(func_node):
    """调用目标的可读名：Name.id 或 Attribute.attr（json.load→load）。"""
    if isinstance(func_node, ast.Name):
        return func_node.id
    if isinstance(func_node, ast.Attribute):
        return func_node.attr
    return None


def _open_is_write(call_node):
    """open() 是否写模式：mode 位置参数或 mode= 关键字为 w/a/x/+ 开头。"""
    mode = None
    if len(call_node.args) >= 2 and isinstance(call_node.args[1], ast.Constant) \
            and isinstance(call_node.args[1].value, str):
        mode = call_node.args[1].value
    for kw in call_node.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant) \
                and isinstance(kw.value.value, str):
            mode = kw.value.value
    return bool(mode) and bool(_WRITE_MODE_RE.match(mode))


def _subtree_strings(node, consts):
    """子树内全部字符串常量＋Name 经模块常量表解析出的字符串。"""
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.append(n.value)
        elif isinstance(n, ast.Name) and n.id in consts:
            out.append(consts[n.id])
    return out


def _has_path_ctor(node):
    """子树内是否含路径构造调用（_eng/eng/st/get/Path/os.path.join）。
    写目标审计用：经构造器锚定真实 ROOT 的写才是仓内写；
    ``tmp / "archive/x"`` 这类临时夹具写（无构造器）不计。"""
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and _call_name(n.func) in PATH_CTOR_FUNCS:
            return True
    return False


def _docstring_ids(tree):
    """收集文档串常量节点 id（Module/Class/Function 首条 Expr 常量语句）。"""
    ids = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(n, "body", None)
            if body and len(body) >= 1 and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _enclosing_func(tree, target):
    """target 节点所在的最内层 FunctionDef 名（模块级返 "<module>"）。"""
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for sub in ast.walk(n):
                if sub is target:
                    return n.name
    return "<module>"


def scan_script(path: Path):
    """AST 精确扫描：返回 {out, flag, inputs, inputs_all, occ, writes, ast_ok}；
    非视图刷新器（无 flag 或无 OUT 常量）返 None。ast 解析失败时 ast_ok=False，
    inputs 退空（宁缺毋滥：假边比漏边更坏——漏边有不动点安全网与门禁陈旧计数兜底）。
    """
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    flag = detect_flag(src)
    if not flag:
        return None
    m = OUT_CONST_RE.search(src)
    if not m:
        return None
    out_rel = m.group(1)

    result = {"out": out_rel, "flag": flag, "inputs": set(), "inputs_all": set(),
              "occ": {}, "writes": {}, "ast_ok": False}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return result

    result["ast_ok"] = True

    # 模块级字符串常量表（Name → 值）：哈希函数体与读调用常以 Name 引用路径常量。
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            consts[n.targets[0].id] = n.value.value

    docstrings = _docstring_ids(tree)
    consumed = set()   # 消费上下文字面量
    writes = set()     # 写调用子树字面量（并行安全审计）

    # 规则 1：读调用子树（含 open 写模式排除）。
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        fname = _call_name(n.func)
        if fname is None:
            continue
        if fname == "open" and _open_is_write(n):
            if _has_path_ctor(n):
                writes.update(_subtree_strings(n, consts))
            continue
        if fname in CONSUME_FUNCS:
            consumed.update(_subtree_strings(n, consts))
        elif fname in WRITE_FUNCS:
            ctor = (isinstance(n.func, ast.Attribute) and _has_path_ctor(n.func.value)) \
                or any(_has_path_ctor(a) for a in n.args) \
                or any(_has_path_ctor(k.value) for k in n.keywords)
            if ctor:
                writes.update(_subtree_strings(n, consts))

    # 规则 2：哈希函数体内全部字面量＋常量 Name（for 元组枚举形态）。
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in HASH_FNS:
            for sub in ast.walk(n):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str) \
                        and id(sub) not in docstrings:
                    consumed.add(sub.value)
                elif isinstance(sub, ast.Name) and sub.id in consts:
                    consumed.add(consts[sub.id])

    # 写目标审计补充：函数内含写调用、且经路径构造绑定的字面量（p=_eng(X); p.write_text）。
    for n in ast.walk(tree):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        has_write = any(isinstance(c, ast.Call) and _call_name(c.func) in WRITE_FUNCS
                        for c in ast.walk(n))
        if not has_write:
            continue
        for c in ast.walk(n):
            if isinstance(c, ast.Call) and _call_name(c.func) in PATH_CTOR_FUNCS:
                for s in _subtree_strings(c, consts):
                    writes.add(s)

    # 归类：消费字面量去掉自身产物与文档串误纳。
    inputs_all = {s for s in consumed if s != out_rel and "/" in s}
    inputs = {s for s in inputs_all if ARCHIVE_JSON_RE.match(s)}
    result["inputs"] = inputs
    result["inputs_all"] = inputs_all
    for s in sorted(consumed):
        if s == out_rel:
            continue
        ctx = []
        if s in consumed:
            ctx.append("consume")
        result["occ"][s] = ctx
    # 写目标（非自身产物）单列，供并行安全审计。
    result["writes"] = {s for s in writes if s != out_rel and "/" in s}
    return result


def build_deps(refreshers, out_to_script):
    """deps[V] = {W}：V 的被消费输入中，某文件是 W 的产物 ⇒ V 依赖 W。"""
    deps = {}
    for name, info in refreshers.items():
        d = set()
        for inp in info.get("inputs", ()):
            w = out_to_script.get(inp)
            if w and w != name and w in refreshers:
                d.add(w)
        deps[name] = d
    return deps


def scc(nodes, deps):
    """迭代 Tarjan 强连通分量。返回成员列表的列表（仅含节点）。"""
    index = {}
    low = {}
    on_stack = set()
    stack = []
    result = []
    counter = [0]
    for root in sorted(nodes):
        if root in index:
            continue
        work = [(root, iter(sorted(deps.get(root, ()))))]
        while work:
            node, it = work[-1]
            if node not in index:
                index[node] = low[node] = counter[0]
                counter[0] += 1
                stack.append(node)
                on_stack.add(node)
            recurse = False
            for dep in it:
                if dep not in deps or dep not in nodes:
                    continue
                if dep not in index:
                    work.append((dep, iter(sorted(deps.get(dep, ())))))
                    recurse = True
                    break
                if dep in on_stack:
                    low[node] = min(low[node], index[dep])
            if recurse:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    top = stack.pop()
                    on_stack.discard(top)
                    comp.append(top)
                    if top == node:
                        break
                result.append(sorted(comp))
    return result


def topo_layers(refreshers, deps):
    """Kahn 分层：layers[0]＝无依赖者，逐层剥离。环成员不入层（置末尾）。
    返回 (layers, cycle_members)。"""
    indeg = {n: 0 for n in refreshers}
    adj = {n: set() for n in refreshers}
    for n, ds in deps.items():
        for d in ds:
            if d in adj and d != n and n not in adj[d]:
                adj[d].add(n)
                indeg[n] += 1
    layers = []
    frontier = sorted(n for n in refreshers if indeg[n] == 0)
    while frontier:
        layers.append(frontier)
        nxt = []
        for n in frontier:
            for m in sorted(adj[n]):
                indeg[m] -= 1
                if indeg[m] == 0:
                    nxt.append(m)
        frontier = sorted(nxt)
    cycle_members = [n for n in refreshers if not any(n in lay for lay in layers)]
    return layers, cycle_members
