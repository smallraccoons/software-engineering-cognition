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


def stats():
    return dict(_STATS)


def clear():
    with _LOCK:
        _CACHE.clear()
        _STATS["hit"] = _STATS["miss"] = 0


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
