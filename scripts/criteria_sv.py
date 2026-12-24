#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据 S/V 两维导出器 + 复合保型归一函子（R151 P1-a / P1-c）。

**为什么不是人工填表**：S（作用域）必然出现在判据的遍历源里，V（值域）必然出现在
它的返回结构/判红路径里——两者都是可从代码静态唯一定位的量。人工填 = 在场依赖，
换人执行结果不同；静态导出 = 换人执行结果一样（presence decoupling 第三等价位）。

设计要点（第一性原理）：
  1. **不猜维**：导出不到 S 的条目报 `undetermined` 并计入缺口，不以空串冒充齐全（fail-closed）。
  2. **保型在复合层强制，不在叶子**：GoF Composite 正解——叶子可多样，组合节点负责归一。
     故本脚本提供唯一归一函子 N，把任意返回型映射到 (errors, warns)；
     判据体一行不改。
  3. **N 的正确性判据 = 幂等（N∘N = N）**。幂等是 μ 性质（不动点），本插件 μ=0/29，
     故这里只能用**有限样本枚举**代替真不动点——如实标注为 E2 抽样，不宣称已证。

用法：
  python criteria_sv.py --emit        # 导出 S/V 并回填 archive/.criteria-index.json
  python criteria_sv.py --check       # 只体检：S/V 缺失 + 归一幂等样本自检
  python criteria_sv.py --json        # 机读输出
退出码：0 全齐；1 有 undetermined（缺口，须人工裁定，非静默通过）。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
import astindex as _ai  # noqa: E402  R359：共享 AST 子树/unparse，避免逐函数重复 ast.walk/unparse
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import os, re, sys, ast, json, io, argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
IDX_P = str(paths.eng("archive", ".criteria-index.json"))
# R249：ENG 是引擎**根**目录；这里要解析的是写有 check_* 函数的门禁源码。
# 旧代码 io.open(ENG) 把目录当文件读，criteria_sv --check 从来跑不起来
# （只在门禁里作为"存在"被引用，没被真调用），属于典型的声明≠执行。
GATE_PY = os.path.join(SCRIPT_DIR, "cognition_gate.py")

SITER = (ast.For, ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
# 读取源：open(...) / read_text(...) / glob(...) / .get(...) —— 也是作用域来源
READ_ATTR = {"read_text", "read", "glob", "get", "items", "values", "keys"}


def _iters(node):
    """取一个遍历节点的迭代源表达式文本。"""
    if isinstance(node, SITER):
        its = [node.iter] if hasattr(node, "iter") else [g.iter for g in getattr(node, "generators", [])]
        return [ast.unparse(it) for it in its]
    return []


def _shape(fn):
    """返回型：tuple2 / tuple3 / bare / other。"""
    arity, bare = set(), False
    for n in _ai.subtree(fn):
        if not isinstance(n, ast.Return):
            continue
        v = n.value
        if v is None:
            continue
        if isinstance(v, ast.Tuple):
            arity.add(len(v.elts))
        elif isinstance(v, (ast.List, ast.Name)):
            t = ast.unparse(v)
            if re.match(r"^(\[\]|errors|errs|out|res|findings)$", t):
                bare = True
    if arity:
        return "tuple%d" % max(arity) if len(arity) == 1 else "mixed"
    return "bare" if bare else "other"


def _hard(fn):
    """是否走硬判红路径（决定 V 是否含 fail 档）。"""
    s = _ai.unparse(fn)
    return bool(re.search(r"EXIT|exit|hard|gap_hard|return\s*1|\.append\(\s*\[", s))


def extract(root):
    """S 按三级来源取，越靠前越本质：
         1) read 源：open/read_text/glob 的目标 —— 判据读了什么，才可能管什么（最本质）
         2) 遍历源：容器型 for/comp 的 iter —— 外延型作用域
         3) 入参：既不读也不遍历，则作用域来自调用方传入（param）
       都取不到则 undetermined（fail-closed，不以空串冒充齐全）。
       关键词字面量元组**不算** S：它是判定依据（属 R 的实现），不是被判定对象。
    """
    src = io.open(GATE_PY, encoding="utf-8").read()
    tree = _ai.get_text(src, key="criteria_sv")  # R359：与其它消费者共享同一棵 parse 树
    if tree is None:
        raise SystemExit("criteria_sv: gate 源解析失败（不得返回空导出冒充齐全）")
    out = {}
    for fn in [n for n in _ai.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("check_")]:
        reads, iters = [], []
        # R249：函数可用 docstring 的 `SCOPE:` 行声明自己扫什么（单一真相源在
        # 判据本体，不在索引里另填一份）。此前 10 条判据只靠调用方入参，
        # S 维导出一律记 param → 报"射程=全集无载体"的弱档告警；
        # 声明后由本处读取并消费，不是拿注释充数。
        doc = ast.get_docstring(fn) or ""
        dm = re.search(r"^\s*SCOPE:\s*(.+?)\s*$", doc, re.M)
        for n in _ai.subtree(fn):
            if isinstance(n, ast.Call):
                f = ast.unparse(n.func)
                if re.search(r"read_text|read_bytes|^open$|\.open$|glob$|iterdir$", f) and n.args:
                    reads.append(ast.unparse(n.args[0]))
            for t in _iters(n):
                if t and t not in iters:
                    iters.append(t.strip())
        container = [t for t in iters if not re.match(r"^\(.*\)$", t)]
        # 委托型：本函数体内 import 兄弟模块并调用其函数 → 作用域在外模块，本处不可静态定
        deleg = None
        for n in _ai.subtree(fn):
            if isinstance(n, ast.Import):
                for al in n.names:
                    mod = al.asname or al.name
                    if re.search(r"\b" + re.escape(mod) + r"\.\w+\(", _ai.unparse(fn)):
                        deleg = mod
                        break
        if dm:
            S, frm = dm.group(1).strip(), "ast:declared"
        elif reads:
            S, frm = reads[0], "ast:read"
        elif container:
            S, frm = container[0], "ast:iter"
        elif deleg:
            S, frm = "delegate:" + deleg, "ast:delegate"
        elif fn.args.args:
            S, frm = "param:" + fn.args.args[0].arg, "ast:param"
        else:
            S, frm = None, "undetermined"
        out[fn.name] = {
            "scope": S,
            "scope_from": frm,
            "value": _shape(fn),
            "hard": _hard(fn),
            "n_iter": len(iters),
            "n_read": len(reads),
        }
    return out


# ---------------- 归一函子 N（复合层保型） ----------------
def normalize(ret):
    """把任意判据返回型归一到 (errors, warns)。幂等：N(N(x)) == N(x)。"""
    if ret is None:
        return ([], [])
    if isinstance(ret, tuple):
        if len(ret) == 0:
            return ([], [])
        if len(ret) == 1:
            return normalize(ret[0])
        # 约定前两元为 (errors, warns)，其余元并入 warns 的细节，不丢信息
        e = ret[0] if ret[0] is not None else []
        w = ret[1] if ret[1] is not None else []
        e = list(e) if isinstance(e, (list, tuple)) else ([e] if e else [])
        w = list(w) if isinstance(w, (list, tuple)) else ([w] if w else [])
        for extra in ret[2:]:
            if extra:
                w.append(extra)
        return (e, w)
    if isinstance(ret, list):
        return (list(ret), [])
    if isinstance(ret, bool):
        return ([] if ret else ["失败"], [])
    return ([str(ret)], [])


def selftest_normalize():
    """幂等样本自检（E2 抽样：覆盖 4 种实际返回型，非全空间证明）。"""
    samples = [None, [], ["e1"], (["e"], ["w"]), (["e"], ["w"], {"x": 1}),
               (True, ["w"]), False, "str"]
    rows = []
    ok = True
    for s in samples:
        n1 = normalize(s)
        n2 = normalize(n1)
        good = n1 == n2
        ok = ok and good
        rows.append({"in": repr(s)[:40], "n(x)": repr(n1)[:60], "idempotent": good})
    return ok, rows


# ---------------- 满足关系 S：实例 × 判据 → 三态 ----------------
# R249 / WD-38：此前这里只有 V（返回型形状）的归一函子 N，
# 没有定义「这个实例是否满足这条判据」。只有 error 列表时，
# 空列表既可以表示"满足"也可以表示"判据没跑"——两者必须分开。
# 三态是 fail-closed 的最小形态：sat 须有归一后的空 errors；
# 异常对象与未登记判据一律 undetermined，不得靠"没看到反例"冒充通过。
SAT = "sat"
UNSAT = "unsat"
UNDETERMINED = "undetermined"


def satisfies(criterion, observed, strict_warn=False, index=None):
    """实例满足关系。返回 {value, errors, warns[, why, by]}。

    criterion：索引里的判据 id（或含 id 的 dict）；observed：判据在该实例上的
    原始返回。strict_warn=True 时把 warns 也计为不满足（用于硬判档，不默认开启）。
    判据未登记 / 观测为异常对象 → undetermined，且给出 why，不静默降级为 sat。
    """
    if isinstance(observed, BaseException):
        return {"value": UNDETERMINED, "why": "观测为异常对象，不吞异常冒充通过",
                "errors": [str(observed)], "warns": [], "by": "criteria_sv.py:satisfies"}
    if index is None:
        try:
            index = json.load(io.open(IDX_P, encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {"value": UNDETERMINED, "why": "判据索引不可读：%s" % exc,
                    "errors": [], "warns": [], "by": "criteria_sv.py:satisfies"}
    cid = criterion if isinstance(criterion, str) else (criterion or {}).get("id")
    if not cid or cid not in (index.get("criteria") or {}):
        return {"value": UNDETERMINED, "why": "判据未登记：%s" % cid,
                "errors": [], "warns": [], "by": "criteria_sv.py:satisfies"}
    e, w = normalize(observed)
    e, w = list(e), list(w)
    bad = e + (w if strict_warn else [])
    return {"value": UNSAT if bad else SAT, "errors": e, "warns": w,
            "by": "criteria_sv.py:satisfies"}


def selftest_satisfies(index=None):
    """满足关系的判别力自检：sat / unsat / 异常 / 未登记 / 严格档五例。"""
    idx = index or {"criteria": {"check_probe": {}}}
    cases = [
        ("check_probe", ([], []), False, SAT),
        ("check_probe", (["e1"], ["w1"]), False, UNSAT),
        ("check_probe", RuntimeError("boom"), False, UNDETERMINED),
        ("check_not_registered", [], False, UNDETERMINED),
        ("check_probe", ([], ["w1"]), True, UNSAT),
    ]
    rows, ok = [], True
    for cid, observed, strict, want in cases:
        got = satisfies(cid, observed, strict_warn=strict, index=idx)["value"]
        good = got == want
        ok = ok and good
        rows.append({"criterion": cid, "observed": repr(observed)[:36],
                     "strict": strict, "want": want, "got": got, "pass": good})
    return ok, rows


def check(root, data=None, emit=False):
    d = data or extract(root)
    idx_p = IDX_P
    idx = json.load(io.open(idx_p, encoding="utf-8"))
    und = [k for k, v in d.items() if not v["scope"]]
    deleg = [k for k, v in d.items() if v["scope_from"] == "ast:delegate"]
    by_src = {}
    for v in d.values():
        by_src[v["scope_from"]] = by_src.get(v["scope_from"], 0) + 1
    shapes = {}
    for v in d.values():
        shapes[v["value"]] = shapes.get(v["value"], 0) + 1
    okn, rows = selftest_normalize()
    # 合成用例用自带的小索引（真实索引里没有 check_probe 这个探针 id）；
    # 真实索引的覆盖由下面的 live_sat/live_unsat 逐条实跑负责。
    oks, srows = selftest_satisfies()
    # 对索引里每条已登记判据实跑两态，而不是只跑合成样本：
    # 空 errors 须判 sat，一条 error 须判 unsat，不许把二者合并成"读过返回型"。
    live_sat = sum(1 for cid in (idx.get("criteria") or {})
                   if satisfies(cid, ([], []), index=idx)["value"] == SAT)
    live_unsat = sum(1 for cid in (idx.get("criteria") or {})
                     if satisfies(cid, (["e"], []), index=idx)["value"] == UNSAT)
    res = {"criteria": len(d), "undetermined_S": und, "delegate_S": deleg,
           "scope_from_dist": by_src,
           "shape_dist": shapes, "normalize_idempotent": okn,
           "normalize_samples": rows,
           "satisfaction_ok": oks and live_sat == len(idx.get("criteria") or {})
                              and live_unsat == live_sat and live_sat > 0,
           "satisfaction_samples": srows,
           "satisfaction_live": {"sat": live_sat, "unsat": live_unsat,
                                 "registered": len(idx.get("criteria") or {})},
           "sv_registered_before": sum(1 for v in idx["criteria"].values()
                                       if isinstance(v, dict) and "scope" in v)}
    if emit:
        for name, v in d.items():
            if name in idx["criteria"] and isinstance(idx["criteria"][name], dict):
                # R159：不再写 scope——scope 归 scope_check 独家（两个写入器写同一字段
                # 才是双源；写入器数量本身不是危害，字段重叠才是）。
                idx["criteria"][name]["value"] = v["value"]
                # R463 非实例修复（产生层停写污染源）：不再覆写 derived_by。
                # derived_by 是判据「出身」字段、归登记过程独家；本导出器只产 value（S/V 维）。
                # 覆写出身＝把「谁导出了值」混同「判据生于哪轮」——与上方 R159「字段独家、两个
                # 写入器写同一字段才是双源」原则同构（R159 修了 scope、此处是 derived_by 漏网者）。
                # 实测污染：28 条真生轮各异（born_from=R25/R36/R156/R301/R359…）的判据被 stamped
                # 成 "criteria_sv.py:R151"，格 R455 规则 re.search(r"R(\d+)") 据此抽出 R151，造成
                # ROUND:R151 发出 31 条 ORDER 边（30 指向判据）同指一轮、扭曲 vertical_penetration。
                # 收束＝停写（本修复·防未来）＋ born_from↔derived_by 一致性审计（derivation_audit
                # ·机检存量）双管；存量 28 条按 born_from（grounded·21 条有源）回修属实例级、另裁。
        idx["schema"] = "criteria-taxonomy-v2-sv"
        json.dump(idx, io.open(idx_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        res["emitted"] = len([k for k in d if k in idx["criteria"]])
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--emit", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = check(a.root, emit=a.emit)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("判据 S/V 两维导出（R151）：")
        print("  判据 %d 条；返回型分布 %s" % (r["criteria"], r["shape_dist"]))
        print("  归一函子 N 幂等(样本): %s" % ("成立" if r["normalize_idempotent"] else "不成立"))
        print("  满足关系 S(三态/实跑): %s｜%s" %
              ("成立" if r["satisfaction_ok"] else "不成立",
               r["satisfaction_live"]))
        print("  S 未定: %d 条 %s" % (len(r["undetermined_S"]), r["undetermined_S"][:6]))
        if a.emit:
            print("  已回填 %d 条 scope/value" % r.get("emitted", 0))
    return 0 if not r["undetermined_S"] else 1


if __name__ == "__main__":
    sys.exit(main())
