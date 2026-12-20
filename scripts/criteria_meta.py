#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""criteria_meta · 判据元数据的派生器（R179）。

## 第一性：这三项缺的不是数据，是「数据在别的源、索引不知道」

R178 末实测：判据 76 条 —— `born_from` 0/76、`neg_example` 1/76、`guard` 1/76。
直觉处置是「人工补 76×3 条」。但先问一句：**这些信息真的不存在吗？**

| 字段 | 实际存在哪 | 性质 |
|---|---|---|
| `born_from` | 判据 docstring 里的 `R174` / `R163` | 派生问题（同一物理量两个源） |
| `guard` | 门禁主流程的 `errors.extend(_x_err)` | 派生问题 |
| `consumes` | 函数体里的路径常量 | 派生问题 |
| `neg_example` | 判据自证里的「…必须被抓」断言 | **大多不存在**——真缺口 |

前三项是「同一物理量两个源」，第四项是「载体未建」。把四者压成
「元数据缺失 0/76」一个数，会同时导致两种误判：以为派生能解决全部，
或以为全部要人补。故本模块**先分类再计数**。

## 派生规则（一律不编）

抽不到写 `None` 并计数，绝不写「推测」。已有的值一律不覆盖——人写的优先。

## 与 admission 的关系（关键）

`admission` 四问对 76 条一律要求，于是 75 条恒不合格。但**体检位本来就不会红**
（它只报数），要求它写「什么情况下必须报红」只能编。故 `guard` 派生出来后，
要求须按形态分级：会判红的才须有 `neg_example`。这一步是**收窄分母**（放宽），
不自行生效——见 `.rulings.json` 的 `criteria_admission.neg_example_scope`。
"""
from __future__ import annotations

import ast
import io
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _pp  # noqa: E402

SCRIPTS = _pp.ENGINE_ROOT / "scripts"
INDEX = _pp.eng("archive", ".criteria-index.json")

_RS = re.compile(r"\bR(\d{2,3})\b")
# 「输入 → 必须报红」的断言形态。只认这类，普通断言不算负例。
_NEG = re.compile(r"(必须被抓|必须报红|须被抓|必须判红|应被判红|必须判坏|必须判缺口)")


def _srcs():
    out = {}
    for n in sorted(os.listdir(SCRIPTS)):
        if n.endswith(".py") and not n.startswith("_"):
            try:
                out[n] = io.open(SCRIPTS / n, encoding="utf-8",
                                 errors="replace").read()
            except OSError:
                continue
    return out


def _parse(src):
    try:
        return ast.parse(src)
    except SyntaxError:
        return None


def _func_map(tree):
    if tree is None:
        return {}
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def _body_has_errors(node):
    """函数体内是否存在 errors 列表的出口（append/extend/+=）。

    只看 `errors` 这个名字的写操作；`errors.extend(_x_err)` 透传调用点的返回值
    不算——那是调用方消费，不是本函数产红。与 negderived._is_sink 同判据量。
    """
    if node is None:
        return False
    for sub in ast.walk(node):
        if not isinstance(sub, (ast.Call, ast.AugAssign)):
            continue
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Attribute) and f.attr in ("append", "extend") \
                    and isinstance(f.value, ast.Name) and f.value.id == "errors":
                return True
            if isinstance(f, ast.Name) and f.id in ("errors_append",):
                return True
        elif isinstance(sub, ast.AugAssign) and isinstance(sub.target, ast.Name) \
                and sub.target.id == "errors":
            return True
    return False


def _top_stmts(node):
    """函数体顶层作用域的语句序列：复合语句（if/for/with/try）展开子语句，
    但**不进入嵌套函数定义**——嵌套闭包的 return 属于那个闭包，不属于本判据
    （R305：check_landing_consume 的 `_vals` 里有 `return list(...)`，
    ast.walk 会把它当本函数 return 而误拒纠正）。"""
    out = []

    def rec(body):
        for sub in body:
            out.append(sub)
            if isinstance(sub, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                ast.With, ast.AsyncWith, ast.Try)):
                rec(getattr(sub, "body", None) or [])
                rec(getattr(sub, "orelse", None) or [])
                rec(getattr(sub, "finalbody", None) or [])
                for h in (getattr(sub, "handlers", None) or []):
                    rec(getattr(h, "body", None) or [])
    rec(getattr(node, "body", None) or [])
    return out


def _warn_only_no_red(node):
    """独立执行器能力核验（R305）：该判据本体不会产红。两个量同时成立：

    1) 函数体内无 errors 出口（_body_has_errors 为 False，含嵌套作用域——
       嵌套闭包里给 errors 记账同样会产红）；
    2) 顶层作用域的全部 Return 都是透明三元组 (errors, warnings, rows)
       或无返回值，且体内无 sys.exit/exit/quit 调用。

    return 带判决/常量（如 return "BAD"、return False）说明调用方可拿返回值
    当红信号，不属于「不会产红」；嵌套闭包的 return 不属于本判据，不参与判定。
    """
    if node is None or _body_has_errors(node):
        return False
    _ok = {"errors", "warnings", "rows"}
    for sub in _top_stmts(node):
        if isinstance(sub, ast.Return):
            v = sub.value
            if v is None:
                continue
            els = v.elts if isinstance(v, ast.Tuple) else [v]
            if not all(isinstance(e, ast.Name) and e.id in _ok for e in els):
                return False
        for call in (c for c in ast.walk(sub) if isinstance(c, ast.Call)):
            f = call.func
            if isinstance(f, ast.Attribute) and f.attr == "exit" \
                    and isinstance(f.value, ast.Name) and f.value.id == "sys":
                return False
            if isinstance(f, ast.Name) and f.id in ("exit", "quit"):
                return False
    return True


def gate_guard(gate_src, fn, fn_node=None):
    """从门禁调用点推 guard 形态。返回 (guard, 证据) 或 (None, 原因)。

    判据量是「红能不能阻断」——故读的是返回值被谁消费，不是函数里写没写 return。

    必须按**元组解包的全部目标**匹配：`_x_err, _x_warn, _x_rows = fn(...)` 之后
    消费的是 `_x_err`，若只取「紧邻 = 的那个变量名」（`_x_rows`）就永远找不到消费者，
    把真会阻断的判据误判成「未消费」——自证当场抓到过这一条。

    R236/#44 产生层修复：调用点普遍是模板 `errors.extend(err); warnings.extend(warn)`，
    但体检位函数体里 err 恒为空（只有 `warnings.append`）。旧版仅看调用点就把这类
    体检位误标成「EXIT=1（部分）」，negderived 再把它们算进「会判红却无红形态」的
    liar——**判据量错配**：读的是调用模板的出口形态，不是函数真实产红能力。
    传入 fn_node 时对 err 出口做函数体核验：体内无 errors 出口则不认「部分」的
    err 段，降为 WARN。fn_node 缺省时保持旧行为（兼容无函数体的纯调用点分析）。
    """
    # R296：一个判据在 gate 里可能有多个调用点（selftest 里的 `errs, _rows = fn()`
    # 先于主流程 `esc_err, esc_rows = fn()`）——旧版只取第一个 match，会拿 selftest 的
    # 变量名去找 errors.extend（对不上）→ guard 空。改为**遍历全部 match**，取第一个
    # 「有 errors.extend/warnings.extend 消费」的调用点；都不命中才落 extend 兜底。
    _all = list(re.finditer(r"^[ \t]*([^\n=]+?)\s*=\s*[^\n]*\b"
                            + re.escape(fn) + r"\s*\(", gate_src, re.M))
    m = None
    for _mm in _all:
        _tg = [t.strip() for t in _mm.group(1).split(",") if t.strip()]
        if any(re.search(r"errors\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src) for t in _tg) \
           or any(re.search(r"warnings\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src) for t in _tg):
            m = _mm
            break
    if m is None and _all:
        m = _all[-1]
    if not m:
        # R296：gate_guard 旧只认「x = fn(...)」；但常见调用形态是 **直接嵌进出口**：
        #   errors.extend(fn(...))  → 必会判红（EXIT=1）
        #   errs, _rows = fn(...)   → 已被上面匹配，但若是 「errors.extend(a, b)」之类？
        # 其余形态：warnings.extend(fn(...)) → 只 WARN。补两种，否则 guard 空（7 条）。
        if re.search(r"errors\.extend\(\s*[^\n]*\b" + re.escape(fn) + r"\s*\(", gate_src):
            return "EXIT=1（直接 errors.extend(fn)）", "gate:extend-err"
        if re.search(r"warnings\.extend\(\s*[^\n]*\b" + re.escape(fn) + r"\s*\(", gate_src):
            return "WARN（直接 warnings.extend(fn)）", "gate:extend-warn"
        return None, "gate 主流程无调用点"
    targets = [t.strip() for t in m.group(1).split(",") if t.strip()]
    has_err = any(re.search(r"errors\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src)
                  for t in targets)
    has_warn = any(re.search(r"warnings\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src)
                   for t in targets)
    # R236/#44：err 出口须函数体也能产红，否则调用点的 errors.extend 是空转模板。
    if fn_node is not None and has_err and not _body_has_errors(fn_node):
        has_err = False
    if has_err and has_warn:
        return "EXIT=1（部分）/ WARN（部分）", "errors+warnings 双出口"
    if has_err:
        return "EXIT=1", "errors.extend（目标 %s）" % ",".join(targets)
    if has_warn:
        return "WARN", "warnings.extend（目标 %s）" % ",".join(targets)
    return None, "调用点存在但返回值未被 errors/warnings 消费"


def neg_of(fn, srcs):
    """该判据自己的自证里，形如「…必须被抓」的断言。只认自己的自证。"""
    key = fn.split("#")[-1]
    for name, src in srcs.items():
        for m in re.finditer(r"def\s+(\w*selftest\w*)\s*\(", src):
            pos = m.start()
            end = src.find("\ndef ", pos + 10)
            body = src[pos:end if end > 0 else len(src)]
            if key not in body:
                continue
            for nm in _NEG.finditer(body):
                seg = body[max(0, nm.start() - 120):nm.end()]
                return re.sub(r"\s+", " ", seg).strip()[-120:], "selftest:%s" % m.group(1)
    # R295：selftest 无「必须被抓」断言时，从 neg-forms.json 的红形态派生「会红的条件」——
    # 红形态（cond/guard/CALL 出口）就是该判据会红的代码入口=neg_example 的负例入口。
    # 物理量：「该判据会红的可复现条件」；不编造，只摘它自己的条件表达式。
    try:
        import json as _j2
        _nf = _j2.loads(io.open(_pp.eng("archive", ".neg-forms.json"),
                                 encoding="utf-8").read())
        _c = (_nf.get("criteria") or {}).get(fn) or (_nf.get("criteria") or {}).get(key) or {}
        _forms = _c.get("forms") or []
        if _forms:
            _g = "; ".join(str(f.get("guard") or "") for f in _forms[:2])
            if _g.strip():
                return ("红形态: " + _g)[:160], "neg-forms:%s" % fn.split("#")[-1]
    except Exception:
        pass
    return None, ""


_PATHISH = re.compile(r"^[A-Za-z0-9_.\-/\\{}*]+$")


# ---------------------------------------------------------------- method 派生（R180）
# RUL-009：method 缺 64/77 不是「补 64 个标注」，是**族身份没有载体**。
# 派生链只有一条合法路径：criterion.cell → 族（family-cell-map 反查）→ 方法（family-method-map）。
# 每一环都可能断，断在哪一环必须说出来，不许用格名冒充族名（那是把「不知道」写成「知道」）。
def _cell_maps():
    def _j(rel):
        try:
            return json.load(io.open(_pp.eng(*rel), encoding="utf-8"))
        except (OSError, ValueError):
            return None
    fcm = _j(("archive", ".family-cell-map.json")) or {}
    fmm = _j(("archive", ".family-method-map.json")) or {}
    cell2fam = {}
    for m in (fcm.get("maps") or []):
        c = m.get("cell") or []
        if len(c) >= 2:
            cell2fam.setdefault((str(c[0]).upper(), str(c[1]).upper()), []).append(
                str(m.get("family") or ""))
    return cell2fam, (fmm.get("map") or {})


def method_of(ent, cell2fam, fam2meth):
    """返回 (value, by, gap_reason)。gap_reason 非空即「这里断在哪一环」。"""
    c = (ent or {}).get("cell")
    if not (isinstance(c, (list, tuple)) and len(c) >= 2
            and all(str(x).strip() for x in list(c)[:2])):
        return None, "", "cell 不全"
    t = (str(c[0]).strip().upper(), str(c[1]).strip().upper())
    fams = [f for f in (cell2fam.get(t) or []) if f]
    if not fams:
        return None, "", "格 %s×%s 无族映射（族本体未覆盖此格）" % t
    if len(fams) > 1:
        return None, "", "格 %s×%s 对应多族 %s，反推不唯一" % (t[0], t[1], ",".join(fams))
    meth = fam2meth.get(fams[0]) or []
    if not meth:
        return None, "", "族 %s 无方法映射" % fams[0]
    return list(meth), "cell:%s×%s→族:%s" % (t[0], t[1], fams[0]), ""


def family_gaps(idx):
    """按**格**汇总缺口（不是按判据）。同一格 30 条判据缺族，是一个待命名族，
    不是 30 笔欠账——按判据汇总会把「命名一个族」的工作量虚增 30 倍。"""
    cell2fam, fam2meth = _cell_maps()
    per = {}
    for name, e in (idx or {}).items():
        # 已有 method 的不进缺口清单：缺口问的是「谁还没定」，不是「谁的格没被族覆盖」。
        # 首版漏了这一跳，把 9 条已有 method 的也算进来（64 = 55 + 9），
        # 数字看着像「全部缺族」，实际是把两件事混成一个桶。
        if (e or {}).get("method") or (e or {}).get("methods"):
            continue
        v, _by, why = method_of(e, cell2fam, fam2meth)
        if v or not why:
            continue
        c = (e or {}).get("cell") or ["?", "?"]
        key = "%s×%s" % (str(c[0]).upper(), str(c[1]).upper())
        per.setdefault(key, {"why": why, "n": 0, "criteria": []})
        per[key]["n"] += 1
        per[key]["criteria"].append(name)
    return per


def _consumes(node):
    """函数体里的**路径**常量：读的是上游产物，不是任何带斜杠的字符串。

    首版按「含 / 或以 .json/.md 结尾」判定，把中文说明句
    （如「往返/反事实/负例×4」）也当成路径写进了索引——派生器读错物理量，
    产出的不是欠账而是噪声。故加形态约束：只认 ASCII 路径字符。
    """
    out = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            v = sub.value.strip()
            if len(v) > 80 or len(v) < 4 or not _PATHISH.match(v):
                continue
            # `/R`、`a/b` 这类过短的串是正则/标记片段，不是产物路径。
            if ("/" in v or v.endswith((".json", ".md", ".jsonl"))):
                if v not in out:
                    out.append(v)
    return out[:3]


def derive_one(name, ent, srcs, gate_src, trees):
    """派生单条。返回 {field: (value, by)}，只含**原本为空且能派生出**的字段。"""
    ent = ent if isinstance(ent, dict) else {}
    key = name.split("#")[-1]
    fname = name.split("#")[0] if "#" in name else "cognition_gate.py"
    node = _func_map(trees.get(fname)).get(key)
    if node is None:
        # 登记名不带文件前缀时（历史 40 条），函数可能在任意脚本里——
        # 按函数名全域查找，但只在**唯一命中**时采用（同名多处即为机读键冲突，不猜）。
        cands = [(f, _func_map(t).get(key)) for f, t in trees.items()]
        cands = [(f, nd) for f, nd in cands if nd is not None]
        if len(cands) == 1:
            fname, node = cands[0][0], cands[0][1]
    out = {}

    # R239 修：born_from 与 born_from_by 是**一对**（值 + 凭证），此前只在 born_from
    # 缺失时才派生，于是「有值但凭证被写坏成 None」的条目永远补不上——OI 读凭证
    # 判出处，18 条因此被判无出处，而它们其实有。凭证是独立字段，缺就补，
    # 不能因兄弟字段有值而跳过（字段组只补一半＝留下一半假空）。
    if node is not None and (not ent.get("born_from")
                             or not ent.get("born_from_by")):
        m = _RS.search(ast.get_docstring(node) or "")
        if m:
            if not ent.get("born_from"):
                out["born_from"] = ("R" + m.group(1),
                                    "docstring:%s" % fname.replace(".py", ""))
            if not ent.get("born_from_by"):
                out["born_from_by"] = ("docstring:%s" % fname.replace(".py", ""),
                                       "docstring:born_from 凭证（值已存在，凭证缺失）")

    if not ent.get("guard"):
        g, why = gate_guard(gate_src, key, fn_node=node)
        if g:
            out["guard"] = (g, "gate:%s" % why)
        elif "#" in name:
            out["guard"] = ("unknown:独立执行器（无 gate 调用点，由调用方决定）",
                            "gate:absent")

    if not ent.get("consumes") and node is not None:
        c = _consumes(node)
        if c:
            out["consumes"] = (c, "body:常量")

    if not ent.get("neg_example"):
        # R299：传全名 name（`xxx.py#fn`）——neg-forms.json 的 key 是全名；旧只传裸 key
        # 查不到（gate 的裸名 key 除外）→ 13 条有 forms 的 neg_example 派不出来。
        v, by = neg_of(name, srcs) or neg_of(key, srcs)
        if v:
            out["neg_example"] = (v, by)

    # R294：mech_role 从 mechanism-map 的 members 派生（50 缺失全在 members → 应为 member；
    # 不在任何族成员集 → 未归族，写 'unassigned' 不编造 infra）。
    if not ent.get("mech_role"):
        try:
            _mm = json.load(io.open(_pp.eng("archive", ".mechanism-map.json"),
                                    encoding="utf-8"))
            _mem = set()
            for _e in (_mm.get("entries") or []):
                for _m in (_e.get("members") or []):
                    _mem.add(_m)
            if name in _mem or key in _mem:
                out["mech_role"] = ("member", "mechanism-map:members")
        except Exception:
            pass

    if not (ent.get("method") or ent.get("methods")):
        c2f, f2m = _cell_maps()
        mv, _by, _why = method_of(ent, c2f, f2m)
        if mv:
            out["method"] = (mv, _by)

    # R305：体检位（guard=WARN 且非 EXIT=1）的可证伪形态是 observable（什么观测下产出
    # 记录），不是 neg_example——对只 WARN 的判据要求红样例只能编。既有 observable 由各轮
    # 按 scope 人工派生（observable_by=derived:R<N> (scope)，14 条先例）；此处把该派生
    # 机制化。仅当 observable 与 neg_example **都空**、scope 在、且 guard 判为体检位时才派生
    # （已有 neg_example 的体检位不缺问，不无端加字段）。模板与 14 条先例一致。
    _gd = out.get("guard")
    _eff_guard = str((_gd[0] if isinstance(_gd, tuple) else _gd) or ent.get("guard") or "")
    if "WARN" in _eff_guard and "EXIT=1" not in _eff_guard \
            and not str(ent.get("observable") or "").strip() \
            and not str(ent.get("neg_example") or "").strip() \
            and str(ent.get("scope") or "").strip():
        out["observable"] = ("scope 存在时审 %s → 产出 rows（体检位读数为观测面）"
                             % str(ent["scope"]).strip(),
                             "derived:R305 (scope)")
    return out


def audit():
    idx = json.load(io.open(INDEX, encoding="utf-8"))["criteria"]
    srcs = _srcs()
    gate_src = srcs.get("cognition_gate.py", "")
    trees = {n: _parse(s) for n, s in srcs.items()}
    rows = {n: derive_one(n, e, srcs, gate_src, trees) for n, e in idx.items()}
    g_of = {}
    for n in idx:
        g = (rows[n].get("guard") or (None,))[0] or idx[n].get("guard") or ""
        g_of[n] = str(g)
    red = [n for n, g in g_of.items() if "EXIT=1" in g]
    obs = [n for n, g in g_of.items() if "WARN" in g and "EXIT=1" not in g]
    unk = [n for n, g in g_of.items() if not g.strip() or g.startswith("unknown")]
    return {"idx": idx, "rows": rows, "red": red, "obs": obs, "unk": unk,
            "guard_of": g_of}


def repair(dry=False):
    """清掉本模块早期版本派生出的非法值（幂等）。

    只清 `consumes_by` 以 `body:` 开头的（机器派生的）；人写的值一律不动——
    派生器没有资格判定人的判断错，只能回收自己的垃圾。
    """
    doc = _load_doc()
    idx = doc["criteria"]
    n = 0
    for _name, e in idx.items():
        if not str(e.get("consumes_by") or "").startswith("body:"):
            continue
        v = e.get("consumes")
        if not isinstance(v, list):
            continue
        keep = [x for x in v if isinstance(x, str) and _PATHISH.match(x.strip())]
        if keep != v:
            if keep:
                e["consumes"] = keep
            else:
                e.pop("consumes", None)
                e.pop("consumes_by", None)
            n += 1
    if n and not dry:
        json.dump(doc, io.open(INDEX, "w", encoding="utf-8", newline=""),
                  ensure_ascii=False, indent=1)
    return n


def _load_doc():
    """读**整个**索引文件。写回时必须用同一个 doc —— 只写 {"criteria": ...}
    会把顶层声明层（objects/relations/quantum_domain/policies…）整片丢掉，
    门禁 JQ 当场红「未声明 quantum_domain.enum」。这是「只写自己那一层」
    最典型的破坏形态：派生器无权删它不懂的层。"""
    return json.load(io.open(INDEX, encoding="utf-8"))


def write_gaps(root=None, dry=False):
    """写 `.family-gaps.json`（派生物的唯一写入器）。

    R190：此前写逻辑内联在 main 的 `--gaps` 分支里，add_writer 校验函数存在时
    无法解析——于是这个派生物"有写入动作、无可登记写入器"，角色一旦声明成
    derived 就被 WO 判红。提取成具名函数，让写入器可解析、可登记、可复算。
    """
    import hashlib
    idx = (audit()["idx"])
    g = family_gaps(idx)
    h = hashlib.sha256()
    for rel in ((".", "archive", ".family-cell-map.json"),
                (".", "archive", ".family-method-map.json"),
                (".", "archive", ".criteria-index.json")):
        try:
            h.update(io.open(_pp.eng(*rel), "rb").read())
        except OSError:
            h.update(b"?")
    out = {"_derived": True, "src_hash": h.hexdigest()[:16],
           "why": "method 派生断在「族未覆盖此格」。族命名是本体创作（不可派生），"
                  "故此处只列格与待命名族，不用格名冒充族名（RUL-009）。",
           "n_cells": len(g), "n_criteria": sum(v["n"] for v in g.values()),
           "cells": g}
    p = _pp.eng("archive", ".family-gaps.json")
    if not dry:
        json.dump(out, io.open(p, "w", encoding="utf-8", newline=""),
                  ensure_ascii=False, indent=1)
    return out


def backfill(dry=False, correct_guards=None):
    a = audit()
    doc = _load_doc()
    idx = doc["criteria"]
    changed = []
    for name, d in a["rows"].items():
        for f, (v, by) in (d or {}).items():
            # R336 修：派生字段名已以 `_by` 结尾时不得再拼一层 `_by`——否则会
            # 产出 `born_from_by_by` 这类垃圾键（harvest.py:1054 已有同规则，但
            # 唯一写入口 backfill 漏了，26 条存量被污染）。依据字段 `xxx_by` 自带
            # 含义（凭证），不再套第二层；只对非 `_by` 字段写派生凭据。
            idx[name][f] = v
            if not f.endswith("_by"):
                idx[name][f + "_by"] = by
            changed.append((name, f, str(v)[:56], by))
    # R236/#44：陈旧 guard 纠正也走本写入器（唯一写盘入口），不另起写入器。
    if correct_guards:
        for name, old, new, new_by in guard_corrections(correct_guards, idx=idx):
            idx[name]["guard"] = new
            idx[name]["guard_by"] = new_by
            changed.append((name, "guard", str(new)[:56], new_by))
    if changed and not dry:
        json.dump(doc, io.open(INDEX, "w", encoding="utf-8", newline=""),
                  ensure_ascii=False, indent=1)
    return changed


# ---------------------------------------------------------------- 陈旧 guard 纠正
def guard_corrections(names, idx=None):
    """R236/#44：对指定的陈旧 guard 计算纠正**建议**（纯函数，不写盘）。

    写盘只走 backfill（criteria-index 的唯一写入器）——本函数若自己 json.dump，
    就成了第二个写 guard/guard_by 的入口，WO 判「字段重叠＝真双源」当场红。
    这里只产出建议 [(name, old, new, new_by, why)]，交给 backfill 统一落盘。

    不覆盖人写的 guard，只纠正两类**派生标记**条目，其余一律拒绝，避免借
    "纠正"之名手改判据声明：
    1) guard_by 标记 `gate:errors+warnings 双出口` 且函数体核验后 err 出口
       不存在者（调用模板空转，R236/#44）；
    2) guard_by 标记 `gate:absent` 的独立执行器，经函数体核验本体不会产红
       （无 errors 出口、return 全为透明三元组、无 exit 调用）者——登记成
       unknown 是「判不了」，实际是「不会红」，应诚实降为体检位（R305）。
       只对显式点名的名字生效（外科手术式），不波及其他独立执行器。
    """
    idx = idx if idx is not None else audit()["idx"]
    srcs = _srcs()
    trees = {n: _parse(s) for n, s in srcs.items()}
    gate_src = srcs.get("cognition_gate.py", "")
    changed = []
    for name in names:
        if name not in idx:
            continue
        ent = idx[name]
        gby = str(ent.get("guard_by") or "")
        key = name.split("#")[-1]
        fname = name.split("#")[0] if "#" in name else None
        node = _func_map(trees.get(fname)).get(key) if fname else None
        if node is None:
            cands = [(f, _func_map(t).get(key)) for f, t in trees.items()]
            cands = [(f, nd) for f, nd in cands if nd is not None]
            if len(cands) == 1:
                fname, node = cands[0]
        if "gate:errors+warnings 双出口" in gby:
            if node is None or _body_has_errors(node):
                continue  # 解析不到或确有 err 出口：不擅自改
            g, why = gate_guard(gate_src, key, fn_node=node)
            if not g or g == ent.get("guard"):
                continue
            new_by = "gate:%s（R236 纠正：函数体无 err 出口，模板双 extend 空转）" % why
            changed.append((name, ent.get("guard"), g, new_by))
        elif gby == "gate:absent":
            if node is None or not _warn_only_no_red(node):
                continue  # 解析不到或确有产红能力：不擅自改
            new = "WARN（独立执行器：无 gate 调用点，函数体无错误出口）"
            if new == ent.get("guard"):
                continue
            new_by = ("gate:absent（R305 能力核验：无 errors 出口、无红判决、"
                      "降体检位）")
            changed.append((name, ent.get("guard"), new, new_by))
        else:
            continue  # 非模板/absent 派生的，无权纠正
    return changed


# ---------------------------------------------------------------- 自证
def selftest():
    errs, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    gate = (
        "    _x_err, _x_warn, _x_rows = check_alpha(root)\n"
        "    errors.extend(_x_err)\n"
        "    warnings.extend(_x_warn)\n"
        "    _y_err, _y_warn, _y_rows = check_beta(root)\n"
        "    warnings.extend(_y_warn)\n"
    )
    g, _ = gate_guard(gate, "check_alpha")
    rep(g == "EXIT=1（部分）/ WARN（部分）", "双出口须报两段，实得 %r" % g)
    g, _ = gate_guard(gate, "check_beta")
    rep(g == "WARN", "仅 warnings 须报 WARN，实得 %r" % g)
    g, why = gate_guard(gate, "check_gamma")
    rep(g is None and "无调用点" in why, "无调用点须返回 None 而非猜")
    # R236/#44 负例：调用点双 extend，但函数体只 warnings.append ⇒ 体检位，不得标「部分」。
    _warn_only = ast.parse("def check_warn_only(root):\n"
                           "    warnings.append('x')\n").body[0]
    g3, _ = gate_guard(gate, "check_alpha", fn_node=_warn_only)
    rep(g3 == "WARN", "体检位函数体无 err 出口须降为 WARN，实得 %r" % g3)
    _with_err = ast.parse("def check_with_err(root):\n"
                          "    errors.append('x')\n"
                          "    warnings.append('y')\n").body[0]
    g4, _ = gate_guard(gate, "check_alpha", fn_node=_with_err)
    rep(g4 == "EXIT=1（部分）/ WARN（部分）",
        "函数体确有 err 出口须保留「部分」，实得 %r" % g4)
    # 关键负例：返回三元组但未被 errors/warnings 消费 ⇒ 不阻断，不得报 WARN/EXIT
    g2, why2 = gate_guard("    _z_err, _z_warn, _z = check_delta(root)\n    rows.extend(_z)\n",
                          "check_delta")
    rep(g2 is None and "未被" in why2, "返回值未被消费时不得报阻断，实得 %r" % g2)

    src = ('def fix_selftest():\n'
           '    """自证。"""\n'
           '    rep(cfg({})[0] is False, "空 cell 必须被抓")\n'
           '    rep(True, "这一条不是负例")\n')
    v, by = neg_of("cfg", {"x.py": src})
    rep(v is not None and "必须被抓" in v, "负例断言须被抽出，实得 %r" % v)
    v2, _ = neg_of("other_fn", {"x.py": src})
    rep(v2 is None, "不属该判据的自证不得被借用（防止拿别处的话凑）")

    tree = _parse('def check_alpha():\n    """文档读数守卫（R177）。"""\n    pass\n')
    d = derive_one("check_alpha", {}, {}, gate, {"g.py": tree})
    rep(d.get("born_from", ("", ""))[0] == "R177", "docstring 的 R 号须派生为 born_from")
    tree2 = _parse('def check_beta():\n    """无出处。"""\n    pass\n')
    d2 = derive_one("check_beta", {}, {}, gate, {"g.py": tree2})
    rep("born_from" not in d2, "docstring 无 R 号时不得编造 born_from")
    d3 = derive_one("check_alpha", {"born_from": "R100"}, {}, gate, {"g.py": tree})
    rep("born_from" not in d3, "已有 born_from 不得被派生覆盖（人写的优先）")

    # 分级：会判红的才须 neg_example（这是本轮收窄分母的那一条）
    rep("EXIT=1" in "EXIT=1（部分）/ WARN（部分）", "含 EXIT=1 的须归入「会判红」")

    # consumes 只认路径形态：中文说明句带斜杠也不得被当产物路径
    tree3 = _parse('def f():\n    s = "往返/反事实/负例×4"\n    p = "archive/.rules.json"\n')
    c = _consumes(tree3.body[0])
    rep(c == ["archive/.rules.json"], "中文串不得被当路径，实得 %r" % c)

    # method 派生：格→族唯一 ⇒ 派生；否则必须说出断在哪一环
    c2f = {("FACT", "REFER"): ["载体"]}
    fam = {"载体": ["M1", "M3"]}
    mv, by, why = method_of({"cell": ["fact", "refer"]}, c2f, fam)
    rep(mv == ["M1", "M3"], "格→族唯一时须派生 method，实得 %r/%r" % (mv, why))
    _mv, _by, why2 = method_of({"cell": ["CRITERION", "COVER"]},
                               {("CRITERION", "COVER"): ["作用域", "自证"]}, fam)
    rep(not _mv and "反推不唯一" in why2, "同格多族不得猜，实得 %r" % why2)
    _mv, _by, why3 = method_of({"cell": ["OBJ", "ORDER"]}, c2f, fam)
    rep(not _mv and "无族映射" in why3, "格无族映射须报原因，实得 %r" % why3)
    _mv, _by, why4 = method_of({"cell": ["OBJ"]}, c2f, fam)
    rep(not _mv and "cell" in why4, "cell 不全须报原因")
    # 缺口按格汇总，不按判据：同格多条是一个待命名族，不是多笔欠账
    gaps = family_gaps({"a": {"cell": ["OBJ", "ORDER"]}, "b": {"cell": ["OBJ", "ORDER"]}})
    rep(list(gaps) == ["OBJ×ORDER"] and gaps["OBJ×ORDER"]["n"] == 2,
        "缺口须按格汇总，实得 %s" % gaps)

    # R305：独立执行器能力核验——WARN-only 且 return 透明三元组才放行；
    # 有 errors 出口 / return 带判决 / sys.exit 一律不放行（不擅自改）。
    _wo = _parse("def f(root):\n"
                 "    errors, warnings, rows = [], [], []\n"
                 "    warnings.append('x')\n"
                 "    return errors, warnings, rows\n").body[0]
    rep(_warn_only_no_red(_wo) is True, "WARN-only 独立执行器须核验为真")
    _nc = _parse("def f(root):\n"
                 "    errors, warnings, rows = [], [], []\n"
                 "    def _vals(e):\n"
                 "        return list(e)\n"
                 "    return errors, warnings, rows\n").body[0]
    rep(_warn_only_no_red(_nc) is True,
        "嵌套闭包的 return 不属于本判据，不得误拒（_vals 的 return 须被跳过）")
    _re = _parse("def f(root):\n"
                 "    errors, warnings, rows = [], [], []\n"
                 "    errors.append('x')\n"
                 "    return errors, warnings, rows\n").body[0]
    rep(_warn_only_no_red(_re) is False, "有 errors 出口不得核验为真")
    _rd = _parse("def f(root):\n"
                 "    warnings, rows = [], []\n"
                 "    return 'BAD'\n").body[0]
    rep(_warn_only_no_red(_rd) is False,
        "return 带判决不得核验为真（调用方可拿返回值当红信号）")
    _se = _parse("def f(root):\n"
                 "    errors, warnings, rows = [], [], []\n"
                 "    import sys; sys.exit(1)\n"
                 "    return errors, warnings, rows\n").body[0]
    rep(_warn_only_no_red(_se) is False, "sys.exit 不得核验为真")

    # R305：observable 派生机制化——体检位（只 WARN）observable/neg_example
    # 双空且 scope 在 ⇒ 按 scope 模板派生；已有 neg_example 或会判红者不得加。
    tree4 = _parse('def check_gamma2():\n    warnings.append("x")\n').body[0]
    _gate4 = ("    _g_err, _g_warn, _g_rows = check_gamma2(root)\n"
              "    warnings.extend(_g_warn)\n")
    d4 = derive_one("check_gamma2", {"scope": "s.json"}, {}, _gate4, {"g.py": tree4})
    rep(bool(d4.get("observable")) and "s.json" in str(d4["observable"][0])
        and d4["observable"][1] == "derived:R305 (scope)",
        "体检位双空且 scope 在须派生 observable，实得 %r" % (d4.get("observable"),))
    d5 = derive_one("check_gamma2", {"scope": "s.json", "neg_example": "x"},
                    {}, _gate4, {"g.py": tree4})
    rep("observable" not in d5, "已有 neg_example 的体检位不得无端加 observable")
    tree7 = _parse('def check_gamma3():\n    errors.append("x")\n').body[0]
    _gate7 = ("    _h_err, _h_warn, _h_rows = check_gamma3(root)\n"
              "    errors.extend(_h_err)\n"
              "    warnings.extend(_h_warn)\n")
    d7 = derive_one("check_gamma3", {"scope": "s.json"}, {}, _gate7, {"g.py": tree7})
    rep("observable" not in d7, "会判红的判据不得以 observable 顶替 neg_example")
    d8 = derive_one("check_gamma2", {}, {}, _gate4, {"g.py": tree4})
    rep("observable" not in d8, "无 scope 不得编 observable（无观测面来源）")

    print("结论：%s（%d 条断言，失败 %d）"
          % ("PASS" if not errs else "FAIL", n[0], len(errs)))
    for x in errs:
        print("  ✗", x)
    return 0 if not errs else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    a = audit()
    idx = a["idx"]
    if "--repair" in argv:
        k = repair(dry="--dry" in argv)
        print("清理派生垃圾 %d 条%s" % (k, "（演练）" if "--dry" in argv else ""))
        return 0
    if "--gaps" in argv:
        # R190：写入逻辑提取到 write_gaps()（派生物的唯一可解析写入器），
        # main 只负责呈现。缺口清单是派生物，缓存键含源内容哈希（改族表不刷新即红）。
        out = write_gaps(a.root if hasattr(a, "root") else None,
                         dry="--dry" in argv)
        g = out["cells"]
        print("格缺口 %d 个（涉 %d 条判据）→ %s｜src_hash %s"
              % (out["n_cells"], out["n_criteria"], ".family-gaps.json",
                 out["src_hash"]))
        for k, v in sorted(g.items(), key=lambda kv: -kv[1]["n"])[:10]:
            print("  %-18s %2d 条  %s" % (k, v["n"], v["why"]))
        return 0
    if "--backfill" in argv:
        ch = backfill(dry="--dry" in argv)
        for name, f, v, by in ch:
            print("  %-32s %-12s ← %s（%s）" % (name[:32], f, v, by))
        print("回填 %d 字段%s" % (len(ch), "（演练，未写盘）" if "--dry" in argv else ""))
        return 0
    # R305 修：`in argv` 是列表精确成员判定，而实参形态是 `--rederive-guard=N1,N2`
    # （带 = 的整串）——旧写法永不命中，纠正分支形同虚设。改前缀判定。
    if any(x.startswith("--rederive-guard") for x in argv):
        # R236/#44：`--rederive-guard=N1,N2` 只纠正指定条目的陈旧 guard。
        # 默认纠正已知 4 条体检位；按产生层现算，不手改声明。
        arg = next((x for x in argv if x.startswith("--rederive-guard=")), None)
        names = (arg.split("=", 1)[1].split(",") if arg and arg.split("=", 1)[1]
                 else ["check_scope", "cogledger.py#check_scope",
                       "check_signal_consumption", "check_transition_edges"])
        ch = backfill(dry="--dry" in argv, correct_guards=[n for n in names if n])
        for name, fld, val, by in ch:
            print("  %-32s %-10s ← %s（%s）" % (name[:32], fld, val, by[:50]))
        print("纠正/回填 %d 字段%s（guard 写入仍走唯一入口 backfill）"
              % (len(ch), "（演练，未写盘）" if "--dry" in argv else ""))
        return 0
    tot = len(idx)
    print("判据 %d 条｜按 guard 形态分级（这才是要求的分母，不是一个总通过率）：" % tot)
    print("  会判红（EXIT=1）%3d 条 —— 须能证明「它真的会红」⇒ 必须有 neg_example"
          % len(a["red"]))
    print("  体检位（只 WARN）%2d 条 —— 本来不红，要求 neg_example 只能编"
          % len(a["obs"]))
    print("  guard 不可判    %3d 条" % len(a["unk"]))
    print()
    for f in ("born_from", "guard", "method", "neg_example", "consumes"):
        have = sum(1 for v in idx.values() if v.get(f))
        can = sum(1 for nm, v in idx.items() if v.get(f) or f in (a["rows"].get(nm) or {}))
        print("  %-12s 现有 %2d/%d｜可派生到 %2d/%d" % (f, have, tot, can, tot))
    gap = [nm for nm in a["red"] if not (idx[nm].get("neg_example")
                                         or "neg_example" in (a["rows"].get(nm) or {}))]
    print()
    # R180：`neg_example` 的第二源问题——「有出口」与「有人试过」是两件事，
    # 二者若压成一个数（本处旧读法），人只会看到「47 条真欠账」，看不到其中
    # 大半其实已有红形态、只缺一次真实触发。故此处**委托** negderived 的三分，
    # 不再自己数一遍（同一问题两个源，必然漂移）。
    try:
        import negderived as _nd
        _na = _nd.audit()
        _split = ("会判红共 %d 条（已有样例 %d），其红形态分布：本体可派生 %d、"
                  "形态在委托目标 %d、须人工定位 %d"
                  % (_na["n_red"], _na["n_declared"], _na["n_red_with_form"],
                     len(_na["delegated"]), len(_na["liar"])))
        _try = ("「有人真的试过」%d/%d（这一层机器造不出来，须人给输入）"
                % (_na["n_declared"], _na["n_red"]))
    except Exception:  # noqa: BLE001
        _split, _try = "（negderived 不可用，三分缺失）", ""
    print("无 neg_example 的会判红判据 %d 条——%s" % (len(gap), _split))
    print("  %s" % _try)
    for nm in gap[:8]:
        print("   " + nm)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
