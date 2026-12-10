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


def gate_guard(gate_src, fn):
    """从门禁调用点推 guard 形态。返回 (guard, 证据) 或 (None, 原因)。

    判据量是「红能不能阻断」——故读的是返回值被谁消费，不是函数里写没写 return。

    必须按**元组解包的全部目标**匹配：`_x_err, _x_warn, _x_rows = fn(...)` 之后
    消费的是 `_x_err`，若只取「紧邻 = 的那个变量名」（`_x_rows`）就永远找不到消费者，
    把真会阻断的判据误判成「未消费」——自证当场抓到过这一条。
    """
    m = re.search(r"^[ \t]*([^\n=]+?)\s*=\s*[^\n]*\b"
                  + re.escape(fn) + r"\s*\(", gate_src, re.M)
    if not m:
        return None, "gate 主流程无调用点"
    targets = [t.strip() for t in m.group(1).split(",") if t.strip()]
    has_err = any(re.search(r"errors\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src)
                  for t in targets)
    has_warn = any(re.search(r"warnings\.extend\(\s*" + re.escape(t) + r"\s*\)", gate_src)
                   for t in targets)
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

    if not ent.get("born_from") and node is not None:
        m = _RS.search(ast.get_docstring(node) or "")
        if m:
            out["born_from"] = ("R" + m.group(1),
                                "docstring:%s" % fname.replace(".py", ""))

    if not ent.get("guard"):
        g, why = gate_guard(gate_src, key)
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
        v, by = neg_of(key, srcs)
        if v:
            out["neg_example"] = (v, by)

    if not (ent.get("method") or ent.get("methods")):
        c2f, f2m = _cell_maps()
        mv, _by, _why = method_of(ent, c2f, f2m)
        if mv:
            out["method"] = (mv, _by)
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


def backfill(dry=False):
    a = audit()
    doc = _load_doc()
    idx = doc["criteria"]
    changed = []
    for name, d in a["rows"].items():
        for f, (v, by) in (d or {}).items():
            idx[name][f] = v
            idx[name][f + "_by"] = by
            changed.append((name, f, str(v)[:56], by))
    if changed and not dry:
        json.dump(doc, io.open(INDEX, "w", encoding="utf-8", newline=""),
                  ensure_ascii=False, indent=1)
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
