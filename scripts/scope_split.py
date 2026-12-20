#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SS · 作用域分档判据（R161）。

## 缺陷的物理量

R161 实测的缺陷是：`--root` 指向陌生项目时 gate 崩溃，
因为 `root / "SKILL.md"` 把引擎资产当目标文件读。

但「root 拼接」本身不是缺陷——自用形态下 root 就是引擎目录。
真正的物理量是**拼接目标的作用域是否等于 root 的作用域**：

| 拼接目标归属 | root 的语义 | 结论 |
|---|---|---|
| target（被审计代码） | target | 合法 |
| state | state | 合法（自用形态重合；分离形态须走 st()） |
| engine | 任意 | **必崩**——引擎资产永远不在目标项目里 |

故分两档（量纲对齐：崩 vs 静默找错）：
- `error`：root 拼接 engine 资产（SKILL.md / references/*.md / scripts/*.py）
- 只报数（不判）：root 拼接 state 资产

## 为什么 state 档不判 warn（R161 二次修正）

首版把「root 拼 state 资产」判 warn，理由是"STATE≠TARGET 时会去目标项目找状态"。
实测 41 条 warn，但它**判的不是缺陷**：main() 已把 root 的语义定为**状态根**
（`root = --state or --target`，自用形态即引擎目录），故 `root / "archive/…"`
正是合法写法。判 warn 会产出 41 条永久噪声——而"全绿 + 满屏噪声"与
"全绿 + 假达标"同质，都是让读者学会忽略输出。

保留为 row 的理由：分母须可见。若将来有人复用 root 去指 target，这条会立刻
从 0 跳变——那时它才成为缺陷的入场券。

## 为什么用 AST 不用正则

正则会被字符串内容骗：`"root / 'SKILL.md'"` 写在注释或文档字符串里也会命中。
更关键的是要取到**拼接的右操作数**，正则做不可靠。AST 只认真实表达式。
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

SELF = "scripts/paths.py"
# 射程＝全部运行时脚本。R161 负例自证抓出：首版跳过所有 `_` 前缀文件，
# 于是把探针写成 `_zz_ss_probe.py` 时判据报 0 命中——**缺陷可以藏在被跳过的名字里**。
# "以 _ 开头"是按命名猜意图，不是判据；只有备份与一次性迁移器可排除（显式列举）。
SKIP_NAMES = {"paths.py", "scope_split.py", "_r161_migrate.py"}


def _str_lit(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _root_name(node):
    """识别 root 的合法别名：root / a.root / self.root / 形参。"""
    if isinstance(node, ast.Name):
        return node.id in ("root", "ROOT")
    if isinstance(node, ast.Attribute):
        return node.attr == "root"
    return False


def _join_parts(node):
    """把 root / "a" / "b" 折成相对路径；非纯字符串段则返回 None（不可判）。"""
    parts = []
    cur = node
    while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
        p = _str_lit(cur.right)
        if p is None:
            return None
        parts.append(p)
        cur = cur.left
    if _root_name(cur):
        return "/".join(reversed(parts)) if parts else ""
    return None


def _join_call(node):
    """os.path.join(root, "a", "b") → "a/b"。"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "join"):
        return None
    args = node.args
    if len(args) < 2 or not _root_name(args[0]):
        return None
    parts = [_str_lit(a) for a in args[1:]]
    if any(p is None for p in parts):
        return None
    return "/".join(parts)


def audit(root=".") -> dict:
    paths.configure(root)
    eng = paths.eng()
    errors, warns, rows = [], [], []
    scanned = 0
    for py in sorted((eng / "scripts").glob("*.py")):
        rel_self = "scripts/" + py.name
        if py.name in SKIP_NAMES or ".bak" in py.name:
            continue
        try:
            import astindex as _ai
            tree = _ai.get(str(py))
        except Exception:
            tree = None
        if tree is None:
            warns.append("SS 无法解析 %s：%s（作用域不可判，不计通过）"
                         % (rel_self, "parse 失败"))
            continue
        scanned += 1
        for node in _ai.walk(tree):  # R358：同一棵共享树的节点全集只遍历一次
            rel = _join_parts(node) if isinstance(node, ast.BinOp) else None
            if rel is None and isinstance(node, ast.Call):
                rel = _join_call(node)
            if not rel:
                continue
            sc = paths.scope_of(rel)
            if sc == "target":
                continue
            line = getattr(node, "lineno", 0)
            rec = {"file": rel_self, "line": line, "rel": rel, "scope": sc}
            rows.append(rec)
            if sc == "engine":
                errors.append(
                    "SS 作用域错配：%s:%d 用 root 拼引擎资产 %r——引擎资产不在目标项目里，"
                    "发布后在陌生项目必崩（实测 UnboundLocalError: skill）。"
                    "须改 ENG / paths.eng(%r)" % (rel_self, line, rel, rel))
            # state 档只入 rows 不判 warn：root 的语义已定为状态根，属合法写法。
            # 详见模块 docstring「为什么 state 档不判 warn」。
    mailbox_err, mailbox_ok, mailbox_dead = _io_closure(eng, scanned)
    return {
        "scanned": scanned,
        "engine_hits": sum(1 for r in rows if r["scope"] == "engine"),
        "state_hits": sum(1 for r in rows if r["scope"] == "state"),
        "errors": errors, "warns": warns, "rows": rows,
        "io_closure": {"err": mailbox_err, "ok": mailbox_ok, "dead": mailbox_dead},
    }


def _io_closure(eng, scanned):
    """本文件建了 configure()，须有消费边——否则就是「载体已建、触发边未接」。

    反向核验：有没有脚本真的拿到并使用了三根之一？

    口径（R161 二次修正）：首版只认 `import paths`，而迁移器插入的是
    `from paths import ENGINE_ROOT as ENG`，于是「调用 paths 的脚本」误报成 1 个——
    **判据的口径比缺陷窄，就会把已修的东西报成没修**。两种导入形态都算，
    但必须真有取用（只 import 不取用＝为了骗判据）。
    """
    used = 0
    for py in sorted((eng / "scripts").glob("*.py")):
        if py.name in SKIP_NAMES or ".bak" in py.name:
            continue
        try:
            txt = py.read_text(encoding="utf-8")
        except OSError:
            continue
        imported = ("import paths" in txt) or ("from paths import" in txt)
        consumed = any(k in txt for k in (
            "paths.get(", "paths.eng(", "paths.st(", "paths.tgt(",
            "paths.configure(", "ENG /", "ENG/", "ENG.joinpath"))
        if imported and consumed:
            used += 1
    if used == 0:
        return (["SS 载体未接消费：paths.py 已建但 0 个脚本调用——"
                 "「载体已建、触发边未接」在本判据自身复现"], 0, 0)
    return ([], used, 0)


if __name__ == "__main__":
    import json
    r = audit(sys.argv[1] if len(sys.argv) > 1 else ".")
    out = dict(r)
    out["rows"] = r["rows"][:10]
    print(json.dumps(out, ensure_ascii=False, indent=1))
