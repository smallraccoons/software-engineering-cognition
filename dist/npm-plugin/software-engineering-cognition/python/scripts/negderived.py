#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""negderived · 判据「红形态」的派生器（R180）。

## 第一性：为什么「47 条待写负例」是个假任务

R179 末的账：52 条判据会判红（guard=EXIT=1），只有 10 条写了 `neg_example`。
直觉处置：请人逐条写 47 条负例。先问一句——**负例真的不存在吗？**

一条判据的每个错误出口（`err.append("…")` / `err(...)`）都长在某个 `if <守卫>:` 之下。
那个守卫**就是**「什么输入会让它红」的机读形态。所以：

    负例不是缺失的数据，是**没有从判据体里读出来的数据**。

人写的中文负例有它的价值（人能想到的输入比守卫表达式更宽），但它不是必需品；
必需品是「这条判据确实存在红形态，且形态与源码同步」。前者可从 AST 派生，
后者可被哈希守住。

## 三个判据（各自对应一种失效形态）

| 判据 | 物理量 | 抓什么 |
|---|---|---|
| NF1 | 会判红的判据须有 ≥1 条派生红形态 | `guard=EXIT=1` 而函数体里没有任何错误出口 ⇒ **guard 字段在说谎** |
| NF2 | 派生清单须与源码同源（`src_hash`） | 改了判据不重扫 ⇒ 清单仍显示「有形态」，实际早已失效（派生层双真相） |
| NF3 | 红形态按判据计数、按判据汇报 | 用总数汇报会掩盖「17 条集中在一条判据上」 |

## 与 neg_example 的关系（不互相冒充）

`neg_forms` 是**机器派生的形态清单**（守卫表达式），`neg_example` 是**人写的样例**（具体输入）。
前者能证明「它有红形态」；后者能证明「它被人真的试过」。两者不可互换：
把派生形态写进 `neg_example` 字段，就是用「有守卫」冒充「试过」——那是造假达标。
故本模块只写 `neg_forms`（另立字段），绝不填 `neg_example`。
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _pp  # noqa: E402
# R409 非实例修复：源哈希/形态扫描基准与隔离副本剔除面同谓词（单一真相源=layout_hygiene）。
from layout_hygiene import is_backup_shape  # noqa: E402

SCRIPTS = _pp.ENGINE_ROOT / "scripts"
INDEX = _pp.eng("archive", ".criteria-index.json")
OUT = ".neg-forms.json"

# 错误出口的接收者名。只认这些——「随便一个 append」不是判红。
# R305：加 issues——已核查全仓 issues.append/extend 全为红语义（拒绝/违规/
# 重号/跳号消息，ledger_append/landing_link/layer_ops），非红不判。
# check_attribution/check_numbers 曾因 issues 不在册被误判「无红形态」。
_SINK_ATTR = {"errors", "errs", "bad", "fails", "msgs", "problems", "viol", "err",
              "issues"}
_SINK_FN = {"err", "bad", "fail", "fail_", "red"}

# R305：return 式判决的红判常量（判决元组首元素）。只认「已证伪」判决：
# UNPROVEN 不计——不可证≠已证伪（M1），计入会把「未证明」冒充「已证伪」。
_RED_VERDICTS = {"BAD", "ERROR", "FAIL", "REJECT", "REJECTED", "MISS"}


def _srcs():
    out = {}
    for n in sorted(os.listdir(SCRIPTS)):
        if n.endswith(".py"):
            # R409 非实例修复：备份形态文件（.bak/.orig/_bak_）不入源基准。
            # 根因：隔离副本剔除面（port_audit._copy_plugin 剔 *.bak/.bak*）不含备份，
            # 而本函数（os.listdir + .py 后缀，点开头文件也命中）在主仓把它们计入——
            # 同一份清单主仓算 H(含备份)、副本算 H(不含)，永不相等 → PORT 永判
            # 「红形态清单陈旧」（实测差值恰为 scripts/.bak-cogtopo-1222-RC1.py 一个文件：
            # 2ef7b0c7 vs 2c0f87e0）。哈希基准必须=分发面，备份不是判据源。
            if is_backup_shape(n):
                continue
            try:
                out[n] = io.open(SCRIPTS / n, encoding="utf-8",
                                 errors="replace").read()
            except OSError:
                continue
    return out


def src_hash(srcs=None):
    """源内容哈希。**派生缓存的键必须含源内容**（文件名+尺寸不够：
    改一行判定条件尺寸可能不变，清单就会静默陈旧——与「派生层双真相」同族）。"""
    srcs = srcs if srcs is not None else _srcs()
    h = hashlib.sha256()
    for n in sorted(srcs):
        h.update(n.encode("utf-8"))
        h.update(srcs[n].encode("utf-8"))
    try:
        h.update(io.open(INDEX, "rb").read())
    except OSError:
        h.update(b"?")
    return h.hexdigest()[:16]


def _is_sink(call):
    if not isinstance(call, ast.Call):
        return False
    f = call.func
    if isinstance(f, ast.Attribute) and f.attr in ("append", "extend", "+=".strip()):
        return isinstance(f.value, ast.Name) and f.value.id in _SINK_ATTR
    if isinstance(f, ast.Name) and f.id in _SINK_FN:
        return True
    return False


def _compact(s, n=120):
    try:
        return " ".join(str(s).split())[:n]
    except (AttributeError, ValueError):
        return "?"


def _red_const(e):
    """表达式是否为红判常量：_RED_VERDICTS 内字符串判决，或 False。"""
    if not isinstance(e, ast.Constant):
        return False
    if isinstance(e.value, str):
        return e.value.strip().upper() in _RED_VERDICTS
    return e.value is False


def _return_red_forms(stmt):
    """Return 出口承载的红形态：[(kind, guard), …]，空列表=非红出口。

    R305 非实例修复：红判决不一定长在本体 sink 上，可长在 return 出口。
    四族（此前全部被误判「无红形态/guard 说谎」）：
      a) 判决元组常量  return ('BAD'|'ERROR'|'FAIL'|'REJECT'|'REJECTED'|'MISS', …)
      b) 失败出口      return False, …
      c) 反守卫族      return (not issues), … —— issues 非空即红
      d) fail-closed 字面  return [红_msg, …], …（模块不可加载/判据不可执行即红）
         及其 IfExp 变体  return ([] if ok else [红_msg], …) —— ok 假即红
    透传 return（return errors, warnings, rows）**不是**形态：errors 变量可为空，
    计入等于「凡返回 errors 变量的函数」都有红形态——判据量丢失。
    """
    if not isinstance(stmt, ast.Return) or stmt.value is None:
        return []
    v = stmt.value
    if _red_const(v):
        return [("verdict", "return %s" % _compact(ast.unparse(v)))]
    elts = list(v.elts) if isinstance(v, ast.Tuple) else [v]
    first = elts[0] if elts else None
    if first is not None:
        if _red_const(first):
            return [("verdict", "return %s" % _compact(ast.unparse(v)))]
        if isinstance(first, ast.UnaryOp) and isinstance(first.op, ast.Not):
            op = _compact(ast.unparse(first.operand))
            return [("verdict", "return (not %s), …：%s 非空即红" % (op, op))]
        if isinstance(first, ast.List) and first.elts:
            return [("verdict", "return %s" % _compact(ast.unparse(v)))]
    # IfExp 承载判红（单独或在元组元素里）：test 假且 else 支非空即红
    for e in ([v] if isinstance(v, ast.IfExp) else elts):
        if (isinstance(e, ast.IfExp) and isinstance(e.orelse, ast.List)
                and e.orelse.elts):
            return [("cond", "IfExp：%s 假即红" % _compact(ast.unparse(e.test)))]
    return []


def _exc_name(h):
    """except 子句的异常名（fail-closed 形态的隐式守卫）。"""
    t = getattr(h, "type", None)
    if t is None:
        return "Exception"
    if isinstance(t, ast.Name):
        return t.id
    if isinstance(t, ast.Tuple):
        names = [x.id for x in t.elts if isinstance(x, ast.Name)]
        if names:
            return "/".join(names)
    try:
        return _compact(ast.unparse(t), 40)
    except (AttributeError, ValueError):
        return "Exception"


def _has_sink(stmts, depth=3):
    """块内是否有错误出口（含 return 式红判决；下钻到 depth 层，
    覆盖 for/if/with/try 的嵌套）。"""
    if depth <= 0:
        return False
    for st in stmts:
        for sub in ast.walk(st):
            if _is_sink(sub):
                return True
            if isinstance(sub, ast.Return) and _return_red_forms(sub):
                return True
        if isinstance(st, (ast.For, ast.While, ast.If, ast.With, ast.Try)):
            for blk in ("body", "orelse", "finalbody"):
                if _has_sink(list(getattr(st, blk, []) or []), depth - 1):
                    return True
    return False


def _emit_if(test, sub):
    try:
        g = ast.unparse(test)
    except (AttributeError, ValueError):
        g = "?"
    return " ".join(g.split())[:160], int(getattr(sub, "lineno", 0))


def _direct_if_with_sink(stmts):
    for st in stmts:
        if isinstance(st, ast.If) and _has_sink(list(st.body)):
            return True
    return False


def _find_elif_sink(stmts, depth=4):
    """elif 链中第一个带红出口的 If：返回 (条件表达式, 行号)，否则 None。

    R305：`if A: …(无红出口) elif B: errors.append(…)` 的红守卫是 B——
    既有 suppressed 纪律把 orelse 整链压掉，这类判据（check_reduce_audit）
    形态恒空。只探「本体无红出口」的 elif（调用方保证），不动 else 裸支。
    """
    if depth <= 0:
        return None
    for st in stmts:
        if not isinstance(st, ast.If):
            continue
        if _has_sink(list(st.body)):
            try:
                return " ".join(ast.unparse(st.test).split())[:160], int(st.lineno)
            except (AttributeError, ValueError):
                return "?", int(getattr(st, "lineno", 0))
        got = _find_elif_sink(list(st.orelse), depth - 1)
        if got:
            return got
    return None


def forms_of(node):
    """派生出该函数的红形态。守卫形态**六族**，不能只认 if：

    - `cond`：`if <守卫>: err.append(...)` / `if <守卫>: return ('BAD',…)` —— 红在条件成立时
    - `nonempty`：`for x in <集合>: err.append(...)` / `errors.extend(r[…])` —— 红在集合非空时
    - `comp`：`errs = [ … for x in <集合> if c ]` —— 红在推导式产出非空
    - `verdict`：return 式判决（判决元组常量/False/(not X)/fail-closed 字面/except 异常路径）
    - `cond`（IfExp 变体）：`return ([] if ok else [红_msg], …)` —— test 假即红

    第二形态是被首版漏掉的一整个家族：`for x in r.get("prose") or []: errors.append(...)`
    里根本没有 `if`，判红的物理量是「集合非空」。只认 if 会把 17 条集合型判据
    误判成「guard 字段在说谎」——那是派生器自己的射程缺陷，不是判据的缺陷。
    R305 同理：委托 gate 函数（return 式判决）与独立执行器（verdict 元组）曾被
    整个家族漏掉，17 条 neg_example 缺口全部源于此——修派生器射程，不逐条补数据。
    """
    out, seen = [], set()

    def rec(stmts, suppressed=False):
        for st in stmts:
            if isinstance(st, ast.If):
                if not suppressed and _has_sink(list(st.body)):
                    g, ln = _emit_if(st.test, st)
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": "cond", "line": ln, "guard": g})
                elif not suppressed:
                    # R305：本体无红出口而 elif 链有——红守卫是 elif 条件
                    # （外层 test 之否定是隐式守卫；「elif 」前缀标明链位）。
                    got = _find_elif_sink(list(st.orelse))
                    if got:
                        g = ("elif " + got[0])[:160]
                        if g not in seen:
                            seen.add(g)
                            out.append({"kind": "cond", "line": got[1], "guard": g})
                rec(list(st.body), True)
                rec(list(st.orelse), True)
            elif isinstance(st, (ast.For, ast.AsyncFor, ast.While)):
                emit_loop = (not suppressed) and _has_sink(list(st.body)) \
                    and not _direct_if_with_sink(list(st.body))
                if emit_loop:
                    try:
                        it = ast.unparse(st.iter if hasattr(st, "iter") else st.test)
                        tg = ast.unparse(st.target) if hasattr(st, "target") else "?"
                    except (AttributeError, ValueError):
                        it, tg = "?", "?"
                    g = ("for %s in %s" % (tg, " ".join(it.split())))[:160]
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": "nonempty",
                                    "line": int(getattr(st, "lineno", 0)), "guard": g})
                # 没发循环形态时，红在**循环体内的 if** 上——不能把内层守卫也压掉，
                # 否则 `for …: if …: err.append` 会一条形态都不剩（自证抓到的第二条）。
                rec(list(st.body), emit_loop or suppressed)
                rec(list(st.orelse), True)
            elif isinstance(st, ast.Assign) or isinstance(st, ast.AugAssign):
                tgts = st.targets if isinstance(st, ast.Assign) else [st.target]
                names = [t.id for t in tgts if isinstance(t, ast.Name)]
                if not any(n in _SINK_ATTR for n in names):
                    continue
                # 第五形态：`errs = [] if ok else ["…"]` —— 三元式承载判红
                if isinstance(st.value, ast.IfExp):
                    g, ln = _emit_if(st.value.test, st)
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": "cond", "line": ln, "guard": g})
                    continue
                # 第三形态：判红由**推导式**产出
                #   `errs = ["…" % k for k in bad]` / `errors = [x for x in xs if c(x)]`
                # 这里连 append 都没有，红在「推导式产出非空」。漏掉它，
                # 就会把 check_rulings 这类判据误判成「没有红形态」。
                for t in st.targets if isinstance(st, ast.Assign) else []:
                    if not (isinstance(t, ast.Name) and t.id in _SINK_ATTR):
                        continue
                    v = st.value
                    if not isinstance(v, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
                        continue
                    g0 = v.generators[0] if v.generators else None
                    if g0 is None:
                        continue
                    try:
                        sg = "for %s in %s" % (ast.unparse(g0.target),
                                               " ".join(ast.unparse(g0.iter).split()))
                        if g0.ifs:
                            sg += " if " + " and ".join(ast.unparse(i) for i in g0.ifs)
                    except (AttributeError, ValueError):
                        sg = "?"
                    g = ("%s = [ … %s ]" % (t.id, sg))[:160]
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": "comp",
                                    "line": int(getattr(st, "lineno", 0)), "guard": g})
            elif isinstance(st, ast.Expr) and _is_sink(st.value):
                # 第四形态：无条件 `errors.extend([ … for x in <集合> if c ])`。
                # 没有 if 也没有 for 语句，红在**被 extend 的集合非空**。
                got_comp = False
                for a in (st.value.args or []):
                    if not isinstance(a, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
                        continue
                    got_comp = True
                    g0 = a.generators[0] if a.generators else None
                    if g0 is None:
                        continue
                    try:
                        sg = "for %s in %s" % (ast.unparse(g0.target),
                                               " ".join(ast.unparse(g0.iter).split()))
                        if g0.ifs:
                            sg += " if " + " and ".join(ast.unparse(i) for i in g0.ifs)
                    except (AttributeError, ValueError):
                        sg = "?"
                    g = ("extend([ … %s ])" % sg)[:160]
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": "comp",
                                    "line": int(getattr(st, "lineno", 0)), "guard": g})
                if not got_comp:
                    # R305：裸 extend 下游结果 `errors.extend(r["errors"])` —— 透传族，
                    # 本体无守卫，红在被扩集合非空。**只认 extend**：裸 append 仍不造形
                    # （无条件 append 是「恒红」，没有「什么输入会红」的条件量）。
                    f = st.value.func
                    if isinstance(f, ast.Attribute) and f.attr == "extend":
                        for a in (st.value.args or []):
                            if isinstance(a, ast.List) and not a.elts:
                                continue  # 扩空字面不判红
                            g = ("extend(%s) 非空即红"
                                 % _compact(ast.unparse(a)))[:160]
                            if g not in seen:
                                seen.add(g)
                                out.append({"kind": "nonempty",
                                            "line": int(getattr(st, "lineno", 0)),
                                            "guard": g})
                            break
            elif isinstance(st, ast.Return) and not suppressed:
                # R305 第六族：return 式红判决（判决元组/False/(not X)/
                # fail-closed 字面/IfExp）。被 if 守卫的 return 走上面 If 分支
                # （_has_sink 已探红出口），此处只发**裸**红出口，避免双计。
                for kind, g in _return_red_forms(st):
                    if g not in seen:
                        seen.add(g)
                        out.append({"kind": kind,
                                    "line": int(getattr(st, "lineno", 0)), "guard": g})
            elif isinstance(st, ast.Try):
                rec(list(st.body), suppressed)
                for h in st.handlers:
                    hb = list(h.body)
                    # R305：fail-closed 异常路径也是红形态——「判据不可执行→红」，
                    # 隐式守卫是异常本身。handler 内已有直接 if 带出口时不重复发
                    # （if 守卫更具体；handler 内层守卫维持既有 suppressed 纪律）。
                    if (not suppressed and not _direct_if_with_sink(hb)
                            and _has_sink(hb)):
                        g = ("except %s: fail-closed——判据不可执行即红"
                             % _exc_name(h))[:160]
                        if g not in seen:
                            seen.add(g)
                            out.append({"kind": "verdict",
                                        "line": int(getattr(h, "lineno", 0)),
                                        "guard": g})
                    rec(hb, True)
                rec(list(st.finalbody), True)
            elif isinstance(st, (ast.With, ast.AsyncWith)):
                rec(list(st.body), suppressed)

    if node is None:
        return []
    rec(list(node.body))
    out.sort(key=lambda d: d["line"])
    return out


def _funcs(srcs):
    out = {}
    for n, s in srcs.items():
        try:
            tree = ast.parse(s)
        except SyntaxError:
            continue
        for nd in tree.body:
            if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.setdefault(nd.name, []).append((n, nd))
    return out


def _resolve(name, funcs, exclude_files=None):
    """判据名 → (文件, 函数节点)。与 criteria_meta 同规则：唯一命中才采用。

    R236/#44 消歧：索引里 `cogledger.py#check_scope` 这类带前缀条目，已声明该文件
    的同名函数归它所有。裸名 `check_scope` 再解析时应**排除**这些被占用的文件，
    否则两个候选并存 → 返回 None → 真判据被误记「guard 说谎」。这是索引自身
    提供的消歧证据，不是猜测：前缀条目存在即证明裸名指的是另一个函数。
    """
    key = name.split("#")[-1]
    fname = name.split("#")[0] if "#" in name else None
    cands = funcs.get(key) or []
    if fname:
        cands = [(f, nd) for f, nd in cands if f == fname]
    elif exclude_files:
        cands = [(f, nd) for f, nd in cands if f not in exclude_files]
    return cands[0] if len(cands) == 1 else (None, None)


_DELEG = ("_mod(", ".get('errors')", '.get("errors")', ".get('err')",
          '.get("err")', "importlib", "subprocess",
          ".run(", ".audit(", ".verify(", ".scan(", ".drift(", ".validate(")


def _delegated(node):
    """红形态是否长在**被委托的模块**里。

    判据自己不装配错误、只把下游返回的 errors 列表透传出去时，本体里根本没有守卫；
    形态在模块里。这一类不该记「guard 在说谎」，该记「须到委托目标派生」——
    两类混在一起报，人会以为 12 条判据都在撒谎，然后就不看了。

    R305 强化：委托标记 alone 不足以洗白，须「红确实被委托」——本体把下游
    errors 转发到红出口（errors 族 sink / 红 return / 承载红的推导式或三元赋值）。
    教训（check_mu_nu，R305 实测）：它把下游 errors 全部转进 warnings（全 WARN、
    不可证伪），本体不转发任何红，索引却登记 EXIT=1；`.run(` 委托标记把
    「形态在委托目标」洗白成「它会判红」，lie 就此隐身。现在：有标记而不转发红
    ⇒ 非 delegated ⇒ NF1 照实报「guard 在说谎」。
    """
    if node is None:
        return False
    try:
        s = ast.unparse(node)
    except (AttributeError, ValueError):
        return False
    if not any(k in s for k in _DELEG):
        return False
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and _is_sink(sub):
            return True
        if isinstance(sub, ast.Return) and _return_red_forms(sub):
            return True
        if isinstance(sub, (ast.Assign, ast.AugAssign)):
            tgts = sub.targets if isinstance(sub, ast.Assign) else [sub.target]
            if (any(isinstance(t, ast.Name) and t.id in _SINK_ATTR for t in tgts)
                    and isinstance(sub.value, (ast.ListComp, ast.SetComp,
                                               ast.GeneratorExp, ast.IfExp))):
                return True
    return False


def scan(write=True):
    srcs = _srcs()
    funcs = _funcs(srcs)
    try:
        idx = json.load(io.open(INDEX, encoding="utf-8"))["criteria"]
    except (OSError, ValueError):
        idx = {}
    # R236/#44：带前缀条目占用的文件，裸名解析时排除（同名不同物的消歧证据来自索引本身）。
    occupied = {n.split("#", 1)[0] for n in idx if "#" in n}
    crit = {}
    for name in sorted(idx):
        f, nd = _resolve(name, funcs, exclude_files=occupied)
        fs = forms_of(nd) if nd is not None else []
        crit[name] = {"file": f, "forms": fs, "delegated": _delegated(nd)}
    doc = {"_derived": True,
           "why": "判据红形态的派生清单。守卫表达式即「什么输入会让它红」的机读形态。"
                  "本文件不得手改：改判据 → 重扫；清单与源码不同源即失效。",
           "src_hash": src_hash(srcs),
           "n_criteria": len(crit),
           "n_forms": sum(len(v["forms"]) for v in crit.values()),
           "criteria": crit}
    if write:
        p = _pp.eng("archive", OUT)
        json.dump(doc, io.open(p, "w", encoding="utf-8", newline=""),
                  ensure_ascii=False, indent=1)
    return doc


def load():
    try:
        d = json.load(io.open(_pp.eng("archive", OUT), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and isinstance(d.get("criteria"), dict) else None


def form_of(entry):
    g = str((entry or {}).get("guard") or "")
    if "EXIT=1" in g:
        return "red"
    if "WARN" in g:
        return "obs"
    return "unknown"


def audit(doc=None):
    """NF1/NF2/NF3。返回 {stale, ...}。

    清单是**派生缓存**，不是真相源。缺失时不判「数据缺失」，也不放行：
    现算一份（不写盘）继续判，并把 `missing_cache` 如实报出来——新项目本来就没有缓存，
    把「没有缓存」判成「有缺陷」会把每次初始化都判红（PKA 实测）。
    判据要回答的是「它能不能被抓红」，不是「这个文件在不在」。
    """
    raw = doc if isinstance(doc, dict) else load()
    missing = not raw
    if missing:
        raw = scan(write=False)
    cur = src_hash()
    stale = (not missing) and (raw.get("src_hash") != cur)
    try:
        idx = json.load(io.open(INDEX, encoding="utf-8"))["criteria"]
    except (OSError, ValueError):
        idx = {}
    C = raw.get("criteria") or {}
    red = [n for n in idx if form_of(idx[n]) == "red"]
    no_form = [n for n in red if not ((C.get(n) or {}).get("forms") or [])]
    deleg = [n for n in no_form if (C.get(n) or {}).get("delegated")]
    liar = [n for n in no_form if n not in deleg]
    with_form = len(red) - len(no_form)
    declared = [n for n in red if str((idx[n] or {}).get("neg_example") or "").strip()]
    tv = trial_evidence()
    tried = [n for n in tv["tried"] if n in red]
    return {"trials": tv, "n_tried": len(tried), "tried": tried,
            "n_tried_union": len(set(declared) | set(tried)),
            "missing": False, "missing_cache": missing, "stale": stale,
            "cur": cur, "doc_hash": raw.get("src_hash"),
            "n_red": len(red), "n_red_with_form": with_form,
            "delegated": sorted(deleg), "liar": sorted(liar),
            "red_without_forms": sorted(no_form),
            "n_declared": len(declared), "declared": sorted(declared),
            "n_forms": raw.get("n_forms") or 0}


SPEC = _pp.eng("archive", ".specimens.json")
SPEC_STATE = _pp.eng("archive", ".specimens-state.json")


def trials_from_specimens(specimens, state, idx, fresh=True):
    """把**人给输入、机器实跑**的回归样本消费成「试过」证据（R183）。

    为什么此前只数 `neg_example`：那条字段是「试过」的一种载体，但不是唯一载体。
    `.specimens.json` 里每条样本都有注入输入与期望红，`specimens --run` 实跑后把
    通过与否写进 `.specimens-state.json`。载体一直在，缺的是消费边（A2 触发≠消费）。
    这里只认三件事：样本通过、未退役、判据在索引里；状态哈希陈旧时**一条都不算**，
    因为时间戳只能证明跑过，不能证明跑的是现在这版判据。
    """
    if not fresh or not isinstance(state, dict) or "ids" not in state:
        return {"tried": [], "at": None, "stale": True,
                "why": "回归状态缺失或陈旧：不能把旧版判据的通过算作本版试过"}
    ok = set(state.get("ids") or []) - set(state.get("failed") or [])
    tried = set()
    for s in (specimens or {}).get("specimens") or []:
        if not isinstance(s, dict) or s.get("id") not in ok or s.get("retired"):
            continue
        c = s.get("criterion")
        if c and c in idx:
            tried.add(c)
    return {"tried": sorted(tried), "at": state.get("at"), "stale": False,
            "why": "人给输入、机器实跑（specimens --run）；退役样本不计"}


def trial_evidence():
    def load(p):
        try:
            return json.load(io.open(p, encoding="utf-8"))
        except (OSError, ValueError):
            return None
    spec, state = load(SPEC), load(SPEC_STATE)
    try:
        fresh = bool(state) and state.get("src_hash") == __import__(
            "verdict").impl_hash(_pp.ENGINE_ROOT)
    except Exception:
        fresh = False  # fail-closed：拿不到统一哈希定义时不得拿旧状态冒充
    idx = {}
    try:
        idx = json.load(io.open(INDEX, encoding="utf-8"))["criteria"]
    except (OSError, ValueError, KeyError):
        pass
    return trials_from_specimens(spec, state, idx, fresh)


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if "--scan" in argv:
        d = scan()
        print("派生 %d 条判据的红形态，共 %d 条（src_hash %s）→ archive/%s"
              % (d["n_criteria"], d["n_forms"], d["src_hash"], OUT))
        return 0
    a = audit()
    if a.get("missing"):
        print("红形态清单缺失——判据「能否被抓红」无从判定，须先 --scan")
        return 1
    if a["stale"]:
        print("红形态清单已陈旧：清单 src_hash %s ≠ 现行 %s（改了判据未重扫）"
              % (a["doc_hash"], a["cur"]))
    print("会判红 %d 条｜本体有派生形态 %d｜红形态共 %d 条"
          % (a["n_red"], a["n_red_with_form"], a["n_forms"]))
    print("人写 neg_example %d 条；机器实跑回归覆盖 %d 条（状态 %s）；二者并集 %d/%d 条"
          "——「有形态」与「试过」仍不可互换"
          % (a["n_declared"], a["n_tried"], a["trials"].get("at") or "无",
             a["n_tried_union"], a["n_red"]))
    if a["trials"].get("stale"):
        print("  注：%s（须先跑 scripts/specimens.py --run）" % a["trials"]["why"])
    if a["delegated"]:
        print("形态在委托目标里 %d 条（本体只透传下游 errors，须到模块内派生）："
              % len(a["delegated"]))
        for n in a["delegated"]:
            print("   " + n)
    if a["liar"]:
        print("声称会判红、本体却无守卫也无委托 %d 条（guard 字段在说谎）："
              % len(a["liar"]))
        for n in a["liar"]:
            print("   " + n)
    return 1 if (a["stale"] or a["liar"]) else 0


# ---------------------------------------------------------------- 自证
def selftest():
    errs, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    # R236/#44：同名消歧——带前缀条目占用的文件须被裸名排除。
    _fn = ast.parse("def ck(x):\n    return x\n").body[0]
    _funcs = {"ck": [("a.py", _fn), ("b.py", _fn)]}
    rep(_resolve("ck", _funcs) == (None, None), "重名无排除时须拒绝猜测")
    rep(_resolve("ck", _funcs, exclude_files={"a.py"})[0] == "b.py",
        "排除被占用文件后须唯一命中")

    t = ast.parse(
        'def ck(x):\n'
        '    err = []\n'
        '    if not x.get("a"):\n'
        '        err.append("缺 a")\n'
        '    for i in x.get("b") or []:\n'
        '        if i < 0:\n'
        '            err.append("负数")\n'
        '    if x.get("c"):\n'
        '        y = 1\n'
        '    return err\n')
    f = forms_of(t.body[0])
    rep(len(f) == 2, "两条 if→err 须派生出两条形态，实得 %d：%s" % (len(f), f))
    rep(any("not x.get" in x["guard"] for x in f), "守卫表达式须原样保留")
    repl = ast.parse(
        'def ck(x):\n'
        '    out = []\n'
        '    out.append("这是正常输出，不是判红")\n'
        '    if x:\n'
        '        out.append("也正常")\n'
        '    return out\n')
    rep(forms_of(repl.body[0]) == [],
        "普通 append 不得被当成错误出口（否则每条判据都有「红形态」）")
    noif = ast.parse('def ck(x):\n    err = []\n    err.append("无条件报红")\n    return err\n')
    rep(forms_of(noif.body[0]) == [],
        "无守卫的 err 不是「什么输入会红」，不得造形态")
    # 集合型守卫：`for x in <集合>: err.append(...)` —— 没有 if，红在集合非空
    loop = ast.parse(
        'def ck(r):\n'
        '    err = []\n'
        '    for x in r.get("prose") or []:\n'
        '        err.append("散文锚点")\n'
        '    return err\n')
    lf = forms_of(loop.body[0])
    rep(len(lf) == 1 and lf[0]["kind"] == "nonempty",
        "for-集合 错误出口须派生为 nonempty 形态，实得 %s" % lf)
    # for 里若已有 if 守卫，守卫是 if 而不是循环（否则形态指错位置）
    both = ast.parse(
        'def ck(r):\n'
        '    err = []\n'
        '    for x in r or []:\n'
        '        if not x:\n'
        '            err.append("空项")\n'
        '    return err\n')
    bf = forms_of(both.body[0])
    rep(len(bf) == 1 and bf[0]["kind"] == "cond",
        "for 内含 if 守卫时只认 if（形态须指红在哪），实得 %s" % bf)
    # 推导式形态：连 append 都没有，红在「推导式产出非空」
    comp = ast.parse('def ck(r):\n    errs = ["x" for k in r if k]\n    return errs\n')
    cf = forms_of(comp.body[0])
    rep(len(cf) == 1 and cf[0]["kind"] == "comp",
        "推导式产出错误须派生为 comp 形态，实得 %s" % cf)
    # 普通赋值不得被当成错误出口
    plain = ast.parse('def ck(r):\n    rows = [x for x in r]\n    return rows\n')
    rep(forms_of(plain.body[0]) == [], "非错误变量的推导式不得被当成红形态")
    # 去重：同一守卫写两遍只算一条
    dup = ast.parse('def ck(x):\n    err = []\n    if x:\n        err.append("a")\n'
                    '    if x:\n        err.append("b")\n    return err\n')
    rep(len(forms_of(dup.body[0])) == 1, "同守卫重复须去重")
    # ---- R305：return 式判决（第六族）+ fail-closed + issues sink ----
    vd = ast.parse('def ck(x):\n    if x:\n'
                   '        return ("BAD", "双轨")\n    return None\n')
    vf = forms_of(vd.body[0])
    rep(len(vf) == 1 and vf[0]["kind"] == "cond",
        "if 守卫判决元组须派生 cond 形态，实得 %s" % vf)
    vp = ast.parse('def ck(x):\n    if x:\n'
                   '        return ("UNPROVEN", "不可证")\n    return None\n')
    rep(forms_of(vp.body[0]) == [],
        "UNPROVEN 不得当已证伪（不可证≠已证伪，M1）")
    vt = ast.parse('def ck(issues):\n    return (not issues), issues\n')
    tf = forms_of(vt.body[0])
    rep(len(tf) == 1 and tf[0]["kind"] == "verdict" and "issues" in tf[0]["guard"],
        "(not X), X 族须派生 verdict 形态，实得 %s" % tf)
    vfb = ast.parse('def ck(x):\n    if x:\n'
                    '        return False, ["违规"]\n    return True, []\n')
    rep(len(forms_of(vfb.body[0])) == 1,
        "(False, …) 失败出口须派生形态，实得 %s" % forms_of(vfb.body[0]))
    vx = ast.parse('def ck(root):\n    errors = []\n    try:\n'
                   '        import reflow\n    except Exception as exc:\n'
                   '        errors.append("不可执行 %s" % exc)\n'
                   '        return errors, [], []\n    return errors, [], []\n')
    xf = forms_of(vx.body[0])
    rep(any("fail-closed" in f["guard"] for f in xf),
        "fail-closed 异常路径须派生形态，实得 %s" % xf)
    ve = ast.parse('def ck(r):\n    errors = []\n'
                   '    errors.extend(r["errors"])\n    return errors, [], []\n')
    ef = forms_of(ve.body[0])
    rep(len(ef) == 1 and ef[0]["kind"] == "nonempty",
        "裸 extend 下游结果须派生 nonempty，实得 %s" % ef)
    vpt = ast.parse('def ck():\n    errors, warnings, rows = [], [], []\n'
                    '    return errors, warnings, rows\n')
    rep(forms_of(vpt.body[0]) == [],
        "透传 return 不得当红出口（否则凡返回 errors 变量的函数都有红形态）")
    vi = ast.parse('def ck(d):\n'
                   '    return ([] if d["ok"] else ["漂移"], [], [])\n')
    inf = forms_of(vi.body[0])
    rep(len(inf) == 1 and inf[0]["kind"] == "cond",
        "IfExp 承载判红 return 须派生 cond，实得 %s" % inf)
    vis = ast.parse('def ck(x):\n    issues = []\n    if x:\n'
                    '        issues.append("重号")\n    return (not issues), issues\n')
    rep(len(forms_of(vis.body[0])) >= 1,
        "issues sink 须被识别（check_attribution 族）")
    # 委托洗白强化：有委托标记而不转发红 ⇒ 非 delegated（check_mu_nu 教训）
    dn1 = ast.parse('def ck(root):\n    import mu_nu as _mn\n'
                    '    r = _mn.run(root)\n    warnings = []\n'
                    '    for w in r.get("errors"):\n'
                    '        warnings.append(w)\n    return [], [], warnings\n')
    rep(_delegated(dn1.body[0]) is False,
        "委托标记不得洗白不转发红的函数（check_mu_nu 教训）")
    dn2 = ast.parse('def ck(root):\n    ss = _mod("x")\n    errors = []\n'
                    '    errors.extend(ss.audit(root))\n    return errors, [], []\n')
    rep(_delegated(dn2.body[0]) is True, "转发红到 sink 须认委托")
    # elif 链：本体无红出口、elif 有——红守卫是 elif 条件（check_reduce_audit 族）
    el = ast.parse('def ck(r):\n'
                   '    if not r.get("readable"):\n'
                   '        warns = 1\n'
                   '    elif r["verdict"] == "fake":\n'
                   '        errors.append("造假")\n'
                   '    return [], [], []\n')
    elf = forms_of(el.body[0])
    rep(len(elf) == 1 and elf[0]["kind"] == "cond"
        and "fake" in elf[0]["guard"],
        "elif 链红出口须派生形态，实得 %s" % elf)
    el2 = ast.parse('def ck(r):\n'
                    '    if r:\n'
                    '        errors.append("a")\n'
                    '    elif r == 2:\n'
                    '        errors.append("b")\n'
                    '    return [], [], []\n')
    rep(len(forms_of(el2.body[0])) == 1,
        "本体已有红出口时 elif 不得重复发形态，实得 %s" % forms_of(el2.body[0]))
    # 哈希须随源码变化
    h1 = src_hash({"a.py": "x=1"})
    h2 = src_hash({"a.py": "x=2"})
    rep(h1 != h2, "源内容变化后哈希必须变（缓存键含源内容）")
    rep(src_hash({"a.py": "x=1"}) == h1, "同内容须同哈希（不得引入时间戳）")
    # 形态分级
    rep(form_of({"guard": "EXIT=1"}) == "red", "EXIT=1 须判为会判红")
    rep(form_of({"guard": "WARN（只报）"}) == "obs", "WARN 须判为体检位")
    rep(form_of({}) == "unknown", "缺 guard 须判为不可判")
    # R183 「试过」消费边：人给输入+机器实跑，状态陈旧/退役样本不得计入。
    SP = {"specimens": [
        {"id": "S1", "criterion": "ck_a"},
        {"id": "S2", "criterion": "ck_b", "retired": {"why": "载体失效"}},
        {"id": "S3", "criterion": "ck_c"},
        {"id": "S4", "criterion": "no_such"}]}
    ST = {"ids": ["S1", "S2", "S3", "S4"], "failed": ["S3"], "at": "T"}
    IX = {"ck_a": {}, "ck_b": {}, "ck_c": {}}
    tv = trials_from_specimens(SP, ST, IX, fresh=True)
    rep(tv["tried"] == ["ck_a"], "只有通过且未退役且判据在索引的样本算「试过」")
    rep(trials_from_specimens(SP, ST, IX, fresh=False)["tried"] == [],
        "回归状态陈旧时一条「试过」都不许算（时间戳证明不了同版判据）")
    rep(trials_from_specimens(SP, {}, IX, fresh=True)["stale"],
        "状态缺失须标陈旧，不得静默当成空集")

    print("结论：%s（%d 条断言，失败 %d）"
          % ("PASS" if not errs else "FAIL", n[0], len(errs)))
    for x in errs:
        print("  ✗", x)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
