#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R161 一次性迁移器：把「引擎归属」的 root 拼接改成 ENG（不碰状态归属）。

为什么用 AST 逐 token 改而不做文本替换：
  `root / "scripts" / ".budget-ledger.jsonl"` 是**状态**（运行时账本），
  `root / "scripts" / "x.py"` 是**引擎**。二者前缀文本完全相同，只有完整
  相对路径能区分归属。文本替换必然把账本也改成引擎路径——那会把账本写到
  只读的引擎目录里，比原来的缺陷更难发现。故归属判断只能走 paths.scope_of。
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import scope_split as ss  # noqa: E402

SKIP = {"paths.py", "scope_split.py", "_r161_migrate.py"}


def _leftmost(node):
    """root / 'a' / 'b' → 最左的 root 节点；Path(root) → 该 Call。"""
    cur = node
    while True:
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
            cur = cur.left
        elif (isinstance(cur, ast.Call) and isinstance(cur.func, ast.Name)
              and cur.func.id == "Path" and len(cur.args) == 1
              and ss._root_name(cur.args[0])):
            return cur
        else:
            return cur


def migrate(eng: Path, dry=True) -> dict:
    changed = {}
    for py in sorted((eng / "scripts").glob("*.py")):
        if py.name in SKIP or py.name.startswith("_") or ".bak" in py.name:
            continue
        src = py.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        lines = src.splitlines(keepends=True)
        edits = []  # (lineno, start_col, end_col, new_text)
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp):
                rel = ss._join_parts(node)
            elif isinstance(node, ast.Call):
                rel = ss._join_call(node)
            else:
                rel = None
            if not rel or paths.scope_of(rel) != "engine":
                continue
            lm = _leftmost(node)
            if isinstance(lm, ast.Call):
                edits.append((lm.lineno, lm.col_offset, lm.end_col_offset, "ENG"))
            elif isinstance(lm, ast.Name) and lm.id in ("root", "ROOT"):
                edits.append((lm.lineno, lm.col_offset, lm.end_col_offset, "ENG"))
        if not edits:
            continue
        # 同一行可能多处；按列从右到左应用，避免偏移失效
        for ln, c0, c1, new in sorted(edits, key=lambda e: (e[0], -e[1])):
            i = ln - 1
            lines[i] = lines[i][:c0] + new + lines[i][c1:]
        changed[py.name] = len(edits)
        if not dry:
            py.write_text("".join(lines), encoding="utf-8")
    return changed


def add_eng_import(eng: Path, dry=True) -> list:
    """给「用了 ENG 但没定义」的文件补唯一入口。

    插入位置：模块 docstring 之后、首个其余语句之前。用 AST 取行号而非
    按行号猜——docstring 长度会变，猜必错。
    """
    need = []
    stamp = (
        "# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。\n"
        "import os as _os, sys as _sys\n"
        "_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))\n"
        "from paths import ENGINE_ROOT as ENG  # noqa: E402,F401\n"
    )
    for py in sorted((eng / "scripts").glob("*.py")):
        if py.name in SKIP or py.name.startswith("_") or ".bak" in py.name:
            continue
        t = py.read_text(encoding="utf-8")
        if "ENG" not in t:
            continue
        if "import paths as _P" in t or "from paths import" in t or "ENG =" in t:
            continue
        try:
            tree = ast.parse(t)
        except SyntaxError:
            continue
        at = 0
        body = tree.body
        if body and isinstance(body[0], ast.Expr) and isinstance(
                getattr(body[0], "value", None), ast.Constant):
            at = body[0].end_lineno or 0
        lines = t.splitlines(keepends=True)
        lines.insert(at, stamp)
        need.append(py.name)
        if not dry:
            py.write_text("".join(lines), encoding="utf-8")
    return need


if __name__ == "__main__":
    dry = "--apply" not in sys.argv
    eng = Path(__file__).resolve().parent.parent
    paths.configure(eng)
    ch = migrate(eng, dry)
    print("%s：%d 个文件 / %d 处" % ("DRY" if dry else "APPLIED",
                                    len(ch), sum(ch.values())))
    for k, v in sorted(ch.items(), key=lambda x: -x[1]):
        print("  %-32s %d" % (k, v))
    ne = add_eng_import(eng, dry)
    if ne:
        print("仍需补 ENG 取用：", ne)
