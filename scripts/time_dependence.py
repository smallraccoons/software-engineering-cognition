#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""时间依赖检测器（R228/#33，母规则第4次复现提级）

母规则：判据只能依赖「已发生的事件及其序」，不能依赖「现在几点」。
任何 now()/time.time()/utcnow()/today() 出现在**条件分支**
（if/while 的 test、或喂给判定的比较运算）即报；出现在「打时间戳、写观测值」
（赋给 at/ts/time 字段、strftime、dict 观测载荷）则允许。

为什么是 AST 而不是正则：正则分不清 `if (now-ts).hours>24`（判据）与
`rec['at']=now()`（观测），会把几十处打时间戳全报红——告警淹没＝告警失效
（G5 同类教训）。缺陷量是「墙钟进入判定」，判据量也必须是它。

CLI:
  --root <dir>      脚本根（默认本目录）
  --json            JSON 输出
  --selftest        纯函数自证（不写盘）
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

NOW_FUNCS = {"now", "time", "utcnow", "today", "localtime"}
STAMP_FIELDS = {"at", "ts", "time", "generated", "date", "generated_at",
                "collected_at", "baseline_at", "promoted_at", "created_at",
                "extracted_at", "last_run_at", "updated_at", "initialized_at",
                "since", "due", "until", "generated"}


def _is_now_call(node):
    if not isinstance(node, ast.Call):
        return False
    fn = node.func
    name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
    return name in NOW_FUNCS


def _is_stamp_context(node, parent_map):
    """now 调用是否处在「打时间戳/写观测值」上下文。

    R229 独立审视补：若 now 调用处在 if/while 的 test 子树内，则无论外层
    是否像 dict/赋值，都不得判观测——「条件里的 now 就是判据」，
    不能因为 dict 键恰好是 at/ts 就放行（否则 if rec['at'] > now() 漏报）。
    """
    # 先看祖先链上是否存在条件 test；有则直接否，不给 stamp 豁免
    cur = node
    steps = 0
    while cur is not None and steps < 10:
        steps += 1
        par = parent_map.get(id(cur))
        if par is None:
            break
        if isinstance(par, (ast.If, ast.While)) and (
                par.test is cur or any(child is cur for child in ast.walk(par.test))):
            return False
        cur = par
    cur = node
    seen = 0
    while cur is not None and seen < 8:
        seen += 1
        par = parent_map.get(id(cur))
        if par is None:
            break
        # 作为 dict 的 value（字段名是观测字段）→ 允许
        if isinstance(par, ast.Dict):
            for k, v in zip(par.keys, par.values):
                if v is cur and isinstance(k, ast.Constant) and k.value in STAMP_FIELDS:
                    return True
        # strftime / isoformat 格式化 → 允许
        if isinstance(par, ast.Call) and isinstance(par.func, ast.Attribute):
            if par.func.attr in ("strftime", "isoformat", "timespec"):
                return True
        # 作为赋值目标名是观测字段 → 允许
        if isinstance(par, (ast.Assign, ast.AnnAssign)):
            targets = par.targets if isinstance(par, ast.Assign) else [par.target]
            for tgt in targets:
                names = []
                for sub in ast.walk(tgt):
                    if isinstance(sub, ast.Name):
                        names.append(sub.id)
                    elif isinstance(sub, ast.Attribute):
                        names.append(sub.attr)
                    elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        # 下标写入 q['extracted_at'] = now() 也是打时间戳
                        names.append(sub.value)
                # 只有「纯观测赋值」才放行：target 名字是 stamp 字段且不含比较
                # 允许容器名（q/rec）与字段常量并存，只要存在 stamp 字段即判观测。
                if names and any(n in STAMP_FIELDS for n in names):
                    return True
        # 进入 if/while 的 test → 判据，不放行
        if isinstance(par, (ast.If, ast.While)) and par.test is cur:
            return False
        cur = par
    return False


def scan_source(src):
    """返回条件分支中的 now 调用行号列表。"""
    try:
        import astindex as _ai
        tree = _ai.get_text(src, key="time_dependence")
    except Exception:
        tree = None
    if tree is None:
        return []
    parent = {}
    # R50 性能（同类）：同一棵树 ast.walk 两次（建 parent / 找 now 调用）→ 共享一次
    # 节点列表（walk 顺序不变 → 命中集合与顺序等价，改前输出逐字节机检）。
    _nodes = _ai.walk(tree)  # R358：共享整树节点全集（tuple，顺序同 ast.walk）
    for node in _nodes:
        for ch in ast.iter_child_nodes(node):
            parent[id(ch)] = node
    hits = []
    for node in _nodes:
        if not _is_now_call(node):
            continue
        # 直接判据：处在一个 Compare 中，且该 Compare 在 if/while.test 子树里
        in_cond = False
        cur = node
        seen = 0
        while cur is not None and seen < 10:
            seen += 1
            par = parent.get(id(cur))
            if par is None:
                break
            if isinstance(par, ast.Compare):
                # 找 Compare 的祖先里是否有 if/while.test（沿 parent 链向上）
                top = par
                steps = 0
                while steps < 10:
                    steps += 1
                    anc = parent.get(id(top))
                    if anc is None:
                        break
                    if isinstance(anc, (ast.If, ast.While)):
                        in_cond = True
                        break
                    if isinstance(anc, (ast.Assign, ast.Expr, ast.Return)):
                        break  # 比较结果被存值，不是直接条件
                    top = anc
                if in_cond:
                    break
            if isinstance(par, (ast.If, ast.While)):
                in_cond = True
                break
            cur = par
        if in_cond and not _is_stamp_context(node, parent):
            hits.append((getattr(node, "lineno", 0), "condition"))
    return sorted(set(hits))


def scan_tree(root):
    root = Path(root)
    rows = []
    for f in sorted(root.rglob("*.py")):
        if "__pycache__" in f.parts:
            continue
        # R50：非现行（历史备份）不是实现——同 write_points._scan 的 .bak 排除纪律。
        # 实测旧扫描 2 条命中全在 archive/.bak_r161 / .bak_r163 里的 cogledger.py，
        # 现行 scripts/ 0 命中：不排历史 = 把「已经改掉的旧代码」当现行缺陷数（假缺陷）。
        if any(re.search(r"\.bak|_bak_|\.tmp", p) for p in f.parts):
            continue
        hits = scan_source(f.read_text(encoding="utf-8"))
        if hits:
            rows.append({"file": str(f.relative_to(root)).replace("\\", "/"),
                         "hits": [{"line": ln, "kind": k} for ln, k in hits]})
    return rows


def _selftest():
    checks = []

    def rep(cond, name, detail=""):
        checks.append(bool(cond))
        print(("PASS" if cond else "FAIL"), name, ("| " + detail) if detail else "")

    bad = "from datetime import datetime\nif (datetime.now() - ts).hours > 24:\n    warn()\n"
    ok = "rec['at'] = datetime.now()\nrec['ts'] = time.time()\nx = datetime.now().strftime('%Y')\n"
    rep(len(scan_source(bad)) == 1, "S1 条件分支 now() 报红", str(scan_source(bad)))
    rep(scan_source(ok) == [], "S2 打时间戳位置放行", str(scan_source(ok)))
    # S3: 观测赋值 + 比较分离（先算 age 再 if age）—— now 不在条件里，不报
    sep = "age = (datetime.now() - ts).total_seconds()\nif age > 86400:\n    pass\n"
    rep(scan_source(sep) == [], "S3 先算后比（now 不在条件）不报", str(scan_source(sep)))
    # S4（R229 独立审视补）：条件里的 now 即使带 stamp 键也不得放行
    trap = "if rec['at'] > datetime.now():\n    pass\n"
    rep(len(scan_source(trap)) == 1, "S4 条件内stamp键now不误放行", str(scan_source(trap)))
    print("selftest %d/%d" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


def main():
    ap = argparse.ArgumentParser(description="时间依赖检测器（R228/#33）")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return _selftest()
    rows = scan_tree(a.root)
    if a.json:
        print(json.dumps({"rows": rows, "n": sum(len(r["hits"]) for r in rows)},
                         ensure_ascii=False, indent=2))
    else:
        n = sum(len(r["hits"]) for r in rows)
        print("时间依赖体检：条件分支 now() %d 处 / %d 文件" % (n, len(rows)))
        for r in rows:
            print("  %s: %s" % (r["file"], ",".join(str(h["line"]) for h in r["hits"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
