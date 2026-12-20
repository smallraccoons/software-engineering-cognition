#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""astindex · 进程级 AST 共享索引（R278 架构级第一性修复）。

## 第一性：为什么「共享一份 AST」是架构问题，不是优化技巧

R278 实测：一次 `cognition_gate.py` 全流程里 `ast.parse` 被调用 **674 次**
（unique 源 128）——六个「AST 消费者」各自扫一遍 `scripts/*.py` 并 parse：

    time_dependence 121 · scope_check 101 · write_points 100
    harden_probe 100 · port_audit 99 · scope_split 98   （+ 其它零散）

而全量 parse 一次只需 **0.44 s / 100 文件**。也就是说 90% 的 parse 是**同一批
源被反复 parse**——与 R277 查出的「`_refs_path_node` 12 万次未缓存 `ast.walk`」
**同源**（重复对同一棵树做功）；R277 修了树内重复，本轮修树间重复（同一树干
被多个消费者各 parse 一遍）。这不是某条判据的实例缺陷，而是**缺一个共享索引**。

第一性判据（反例法）：一份 `scripts/x.py` 在一次门禁内应当最多被 parse 一次。
消费者需要的是「树」，不是「自己那把 parse 的树」。故：

    astindex.get(path) / get_text(src, key)   —— 按 (路径, size, mtime_ns) 或文本
                                               内容哈希 缓存；进程内共享；同签名复用。

## 纪律（与既有缓存同律，不破判据）

  1. **键必须含签名**：文件用 (size, mtime_ns) + 内容哈希才能跨进程安全；进程内
     以 (size, mtime_ns) 即可（门禁期间源不改写，R169 已立「缓存键须含源内容哈希」
     对跨进程；进程内生命期＝一次运行）。
  2. **不得共享可变结果**：只共享**树**（AST 节点只读，消费者自己 walk）。
     共享可变中间结果（如某判据的 pin）会引入跨判据污染——本模块不做。
  3. **失败缓存**：parse 失败（SyntaxError）也记 None，避免重复尝试。
  4. **可清空**：`clear()` 给自证实跑（同一次进程内改文件）用。

## 用法（消费者改造）

    import astindex
    tree = astindex.get(path)          # 替代 ast.parse(path.read_text(...))
    tree = astindex.get_text(src)      # 替代 ast.parse(src)（selftest 的 dedent 串）

性能：实测把 6 个消费者的 674 次 → ~130 次 parse，门禁总时耗下降（见 R278 报告）。
"""
from __future__ import annotations

import ast
import hashlib
import os
import threading
from pathlib import Path

_CACHE = {}        # key -> tree | None（失败也缓存）
_LOCK = threading.Lock()
_STATS = {"hit": 0, "miss": 0}

# R322 母规则推广：树内「按名找节点」的重复 walk 是 R277 已提炼母规则的复发
# （_refs_path_node 12 万次 → 这次 ast_op_sem._find_fn 134×全树 ≈ 1133 万次）。
# 同一棵树里 name→FunctionDef 的映射只依赖树结构、与哪个判据在查无关，故随树一次建好、
# 所有消费者共享。键用 id(tree)（树由 _CACHE 持有、生命周期内 id 稳定），避免对
# 不可哈希的 AST 节点做键。这是接口级修复：任何"按函数名定位"的消费者都改走这里，
# 不再逐个 re-walk——复发第 2 次按规则升母规则，禁止逐实例打补丁。
_FNIDX = {}        # id(tree) -> {fn_name: [FunctionDef/AsyncFunctionDef, ...]}
_FNIDX_STATS = {"built": 0, "reuse": 0}
# R358：树内「节点全集」也是只依赖树结构的不变量。R357 cProfile 仍见
# ast.walk 483 万次/17.35s（iter_child_nodes 13.28s）——各消费者拿到同一棵共享树却
# 各自重新走。walk(tree) 把一次 traversal 的 tuple 按 id(tree) 缓存（强引用防 id 复用），
# 只给模块级全树用；子树 ast.walk(fn) 不在此缓存，避免 O(n²) 内存。
_WALK = {}         # id(tree) -> (tree, tuple(nodes))
_WALK_STATS = {"built": 0, "reuse": 0}
# R359：scope_check/criteria_sv/harden_probe 对每个 FunctionDef 再 ast.walk(fn)。
# 同一函数节点的子树只依赖树结构；按节点身份缓存（强引用防 id 复用）。顶层函数子树
# 基本互不相交，总量≈整树；嵌套函数才有重叠，只缓存实际被查询的节点，不预建全表。
_SUBTREE = {}      # id(node) -> (node, tuple(subtree nodes))
_UNPARSE = {}      # id(node) -> (node, source str)
_SUBTREE_STATS = {"built": 0, "reuse": 0}


def _sig(path):
    try:
        st = os.stat(str(path))
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def get(path, *, encoding="utf-8", errors="strict"):
    """按 (path, size, mtime_ns) 取共享 AST 树；失败返回 None（也缓存）。"""
    p = str(Path(path))
    sig = _sig(p)
    if sig is None:
        return None
    key = ("f", p, sig)
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None or key in _CACHE:
            _STATS["hit"] += 1
            return hit[1] if isinstance(hit, tuple) else hit
        _STATS["miss"] += 1
    try:
        src = Path(p).read_text(encoding=encoding, errors=errors)
        tree = ast.parse(src)
    except (OSError, SyntaxError, UnicodeDecodeError):
        tree = None
    with _LOCK:
        _CACHE[key] = (tree is not None, tree)
    return tree


def get_text(src, key=None, *, encoding=None):
    """按文本内容哈希取共享 AST 树（selftest 的 dedent 串 / 内存源用）。"""
    h = hashlib.sha256(src.encode("utf-8", "replace")).hexdigest()
    k = ("s", key or "", h)
    with _LOCK:
        hit = _CACHE.get(k)
        if hit is not None or k in _CACHE:
            _STATS["hit"] += 1
            return hit[1] if isinstance(hit, tuple) else hit
        _STATS["miss"] += 1
    try:
        tree = ast.parse(src)
    except SyntaxError:
        tree = None
    with _LOCK:
        _CACHE[k] = (tree is not None, tree)
    return tree


def fndefs(tree):
    """按函数名索引一棵树的函数定义节点（一次 walk，进程内共享）。

    第一性（R322）：调用方要的是「某个名字的函数节点」，不是「自己再走一遍这棵树」。
    与 R277 `_call_names` 缓存同律——被索引的量只依赖树结构，不依赖查询者。
    返回 {name: list[node]}；同名（重载/嵌套）保留全部，由调用方按其规则消歧，
    索引层不替调用方做语义判断（保持只读、无跨判据污染）。
    """
    if tree is None:
        return {}
    k = id(tree)
    hit = _FNIDX.get(k)
    if hit is not None:
        _FNIDX_STATS["reuse"] += 1
        return hit
    idx = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            idx.setdefault(n.name, []).append(n)
    _FNIDX[k] = idx
    _FNIDX_STATS["built"] += 1
    return idx


def find_fn(tree, name):
    """fndefs 之上的便捷查询：返回首个同名函数节点（保持既有 _find_fn 语义）。"""
    return (fndefs(tree).get(name) or [None])[0]


def walk(tree):
    """R358：共享「整棵树的节点全集」只遍历一次；顺序与 ast.walk(tree) 逐项相同。

    返回不可变 tuple（调用方只读迭代）。键用 id(tree) 且缓存同时强引用 tree，
    防 GC 后 id 复用；clear() 同时清空。None → ()（与失败缓存不抛一致）。
    """
    if tree is None:
        return ()
    k = id(tree)
    hit = _WALK.get(k)
    if hit is not None and hit[0] is tree:
        _WALK_STATS["reuse"] += 1
        return hit[1]
    nodes = tuple(ast.walk(tree))
    _WALK[k] = (tree, nodes)
    _WALK_STATS["built"] += 1
    return nodes


def subtree(node):
    """R359：函数/任意 AST 节点的子树节点 tuple 只 walk 一次；None → ()。"""
    if node is None:
        return ()
    k = id(node)
    hit = _SUBTREE.get(k)
    if hit is not None and hit[0] is node:
        _SUBTREE_STATS["reuse"] += 1
        return hit[1]
    nodes = tuple(ast.walk(node))
    _SUBTREE[k] = (node, nodes)
    _SUBTREE_STATS["built"] += 1
    return nodes


def unparse(node):
    """R359：ast.unparse 是纯函数（同一节点只依赖树结构），按身份缓存源码文本。"""
    if node is None:
        return ""
    k = id(node)
    hit = _UNPARSE.get(k)
    if hit is not None and hit[0] is node:
        return hit[1]
    v = ast.unparse(node)
    _UNPARSE[k] = (node, v)
    return v


def stats():
    d = dict(_STATS)
    d["fnidx"] = dict(_FNIDX_STATS)
    d["walk"] = dict(_WALK_STATS)
    d["subtree"] = dict(_SUBTREE_STATS)
    return d


def clear():
    with _LOCK:
        _CACHE.clear()
        _FNIDX.clear()
        _WALK.clear()
        _SUBTREE.clear()
        _UNPARSE.clear()
        _STATS["hit"] = _STATS["miss"] = 0
        _FNIDX_STATS["built"] = _FNIDX_STATS["reuse"] = 0
        _WALK_STATS["built"] = _WALK_STATS["reuse"] = 0
        _SUBTREE_STATS["built"] = _SUBTREE_STATS["reuse"] = 0


def selftest():
    """自证：同一文件 get 两次→同一对象；改文件签名变化→重新 parse；失败缓存。"""
    import tempfile

    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    clear()
    td = tempfile.mkdtemp(prefix="astindex_")
    try:
        p = os.path.join(td, "a.py")
        with open(p, "w", encoding="utf-8") as f:
            f.write("x = 1\n")
        t1 = get(p)
        t2 = get(p)
        rep(t1 is t2 and t1 is not None, "同文件两次 get → 同一棵树（命中缓存）")
        st = stats()
        rep(st["hit"] >= 1, "缓存命中被计数")
        w1 = walk(t1)
        w2 = walk(t1)
        rep(w1 is w2 and w1 == tuple(ast.walk(t1)),
            "walk(tree) 共享同一 tuple 且节点/顺序等于 ast.walk(tree)")
        rep(stats()["walk"]["reuse"] >= 1, "walk 复用被计数")
        fn = t1.body[0] if t1 is not None and t1.body else t1
        s1, s2 = subtree(fn), subtree(fn)
        rep(s1 is s2 and s1 == tuple(ast.walk(fn)), "subtree 同 tuple、等值同序于 ast.walk(node)")
        rep(unparse(fn) == ast.unparse(fn) and unparse(fn) == unparse(fn), "unparse 缓存等值于 ast.unparse")
        # 改文件 → 签名变化 → 新树
        import time
        time.sleep(0.02)
        with open(p, "w", encoding="utf-8") as f:
            f.write("x = 2\ny = 3\n")
        os.utime(p, None)
        t3 = get(p)
        rep(t3 is not t1, "改文件后签名变 → 重新 parse（不是旧树）")
        # 语法错误 → None 且不抛
        p2 = os.path.join(td, "bad.py")
        with open(p2, "w", encoding="utf-8") as f:
            f.write("def (:\n")
        rep(get(p2) is None, "语法错误 → 返回 None（失败缓存不抛）")
        rep(get(os.path.join(td, "missing.py")) is None, "不存在文件 → None")
    finally:
        import shutil
        shutil.rmtree(td, ignore_errors=True)
    clear()
    return ok, rows


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
