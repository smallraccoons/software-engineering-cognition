#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""trace_defect · 缺陷反查：给定已观测到的缺陷，问「该拦它的判据为什么没拦住」（R176）。

## 为什么要重做，而不是搬旧树

旧体系 `diagnose_fake_green.py` 的 9 问是**8 个历史案例归纳出来的**，两个后果：
① 同项被拆成多问（Q1 物理量 / Q2 中间产物 / Q3 数据模型 都落在「载体·量纲」一项）；
② 归纳法看不见它没见过的失效形态（旧树没有「红被降级为 WARN」「红不写回源层」两项）。

第一性做法：不看案例，看**判据要拦住缺陷，必须同时成立哪些事**。
判据 P 是一个函数 `P: 世界 → {红, 绿}`。它拦住缺陷 D ⟺ 下面七项**合取**全真：

    EXIST   该 (对象×关系) 上存在判据          —— 没有判据时，「全绿」不是通过，是没查
    SCOPE   D 落在 P 的定义域内                —— 域外的 D 从未被求值，默认绿（默认通过即默许）
    CARRIER P 观测的载体/量 = D 所在的载体/量   —— 否则 P 测的是另一件事
    EXEC    P 在真实通路上被调用               —— 静态存在但从不执行 = 死判据
    BASE    P 的判定依赖 D 的可变部分          —— 循环基线/模板字段下，P(D)=绿 恒成立
    BLOCK   P 的红进入阻断（非仅告警）         —— 只告警 = 只有检测器没有执行器（A7）
    CONSUME P 的红作用于它读取的那一层         —— 报给了派生层而源层没动（M-85）

任一项为假 ⇒ D 穿透。所以反查的输出空间**由合取式结构保证覆盖**，
不依赖「我见过哪些案例」——这是它与旧树的根本差别。

## 三态，不折算

每项判 `ok / broken / unknown / na`：
  · `unknown` 必须原样报出，不得当 ok（未验证不发证，M6）；
  · `na` 表示上游已断、该项无从求值（判据都不存在时，问它射程对不对没有意义）。
把 unknown 折算成 ok，正是本项机制要防的那种假绿——用同一把尺子量自己。

## 与旧树 9 问的映射（证明覆盖，且指出旧树盲区）

| 旧树 | 落到本项 | 说明 |
|---|---|---|
| Q1 判据测的量 | CARRIER | 同项 |
| Q2 查中间产物 | CARRIER | 同项（载体选错） |
| Q3 数据模型不同构 | CARRIER | 同项（载体组织方式不同构） |
| Q4 观测深度≠样本量 | SCOPE | 射程：样本空间不等于全集 |
| Q5 静态判据未进运行时 | EXEC | 同项 |
| Q6 假 selftest | BASE | 判据不能被真实缺陷证伪 |
| Q7 模板字段/循环基线 | BASE | 同项（基准取自被测对象自身） |
| Q8 守门人自身未验 | EXIST | 递归到元层仍是「该格有没有判据」 |
| Q9 假能力边界 | SCOPE | 分类放错域 ⇒ 物理可达但被判成不可达 |
| **（旧树无）** | **BLOCK** | 红被降级为 WARN |
| **（旧树无）** | **CONSUME** | 红报给了派生层，源层没动 |

旧树 9 问 → 7 项：4 个问题落在 CARRIER、2 个落在 BASE（同项被拆成多问，正是归纳法的痕迹）；
而 BLOCK / CONSUME 两项旧树完全没有——因为旧树是从「判据自己写错了」的角度归纳的，
这两项属「判据写对了但没生效」，是系统层而非判据层，归纳法从单判据视角看不见它们。
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _pp  # noqa: E402

OK, BROKEN, UNKNOWN, NA, GRADED = "ok", "broken", "unknown", "na", "graded"

CONJ = (
    ("EXIST", "判据存在", "该 (对象×关系) 上有受管判据", ("M7",)),
    ("SCOPE", "缺陷在射程内", "缺陷实例集 ⊆ 判据的 universe（且 universe 非枚举名单）", ("A1",)),
    ("CARRIER", "载体与量一致", "判据观测的 quantum/载体 = 缺陷所在的", ("M1",)),
    ("EXEC", "接入真实通路", "判据函数在门禁调用链上（不是静态存在）", ("A2",)),
    ("BASE", "基准独立", "判据的判定依赖缺陷的可变部分（非被测对象自身当基准）", ("M6",)),
    ("BLOCK", "红能阻断", "判据的红进入阻断（errors），不是只 append 到 warns", ("A7",)),
    ("CONSUME", "结果被消费", "红的作用层 = 它读的那一层", ()),
)
CONJ_IDS = tuple(c[0] for c in CONJ)


def _same_cell(a, b):
    """(对象, 关系) 两元比较；只比前两元，大小写不敏感。"""
    if not (isinstance(a, (list, tuple)) and isinstance(b, (list, tuple))):
        return False
    if len(a) < 2 or len(b) < 2:
        return False
    return (str(a[0]).strip().upper(), str(a[1]).strip().upper()) == \
           (str(b[0]).strip().upper(), str(b[1]).strip().upper())


def _body_of(gate_src, func):
    """取函数体文本（从 def 到下一个顶格 def）。取不到返回 ""。"""
    if not gate_src or not func:
        return ""
    m = re.search(r"^def\s+%s\s*\(" % re.escape(func), gate_src, re.M)
    if not m:
        return ""
    rest = gate_src[m.end():]
    nxt = re.search(r"^def\s+\w+\s*\(", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _func_of(entry, name=""):
    """判据条目 → 执行体函数名。

    执行体是**键名**（`a.py#f` → f；`f` → f），不是 `derived_by`。

    踩过的坑，写下来防止再犯：`derived_by` 在全库上是 `criteria_sv.py:R151` /
    `legacy:R155:backfill` / `manual:R153` 这类值——那是「**这个索引字段由谁派生**」，
    不是「谁执行这条判据」。把它当执行体会让 EXEC 全库误判（实测踩过，与 CONSUME
    误用 `consumes_by` 是同一母规则：**字段名相同不等于物理量相同**，域混用的第 2 例）。
    """
    return str(name or "").split("#")[-1].strip()


def _return_acc(body):
    """取函数体 `return X, ...` 第一元。返回 (kind, name)：

    ("name", "err")  第一元是一个累加器变量 → 看它有没有 append/extend
    ("empty", "")    第一元是字面空列表 `[]` → 永不返回错误 ⇒ 不阻断
    ("other", val)   第一元是字面标量（True/False/数字）→ **不是门禁判据形态**
                     （如 `check_retirement_edges` 返回 `(bool, int, int)` 的布尔谓词），
                     「红能否阻断」对它不适用
    (None, None)     解析不出

    门禁的汇总形态是 `errors.extend(返回值[0])`，所以「红会不会阻断」
    取决于返回第一元是哪个累加器，与它的变量名无关。
    """
    if re.search(r"^\s+return\s+\[\s*\]\s*,", body, re.M):
        return "empty", ""
    rets = re.findall(r"^\s+return\s+([A-Za-z_]\w*)\s*,", body, re.M)
    if rets:
        last = rets[-1]
        if last in ("True", "False", "None"):
            return "other", last
        return "name", last
    one = re.findall(r"^\s+return\s+([A-Za-z_]\w*)\s*$", body, re.M)
    if one:
        v = one[-1]
        if v in ("True", "False", "None"):
            return "other", v
        return "name", v
    return None, None


def trace(defect, index, gate_src="", per_entry=False):
    """反查。返回 (rows, first_break, undecided)。

    defect: {cell:[O,R], quantum:str, instances:list, note:str}
    index : {判据名: 条目}
    rows  : 每项 {id, name, state, why, hits}
    """
    cell = (defect or {}).get("cell")
    q = str((defect or {}).get("quantum") or "").strip().lower()
    hits = [(k, v) for k, v in (index or {}).items() if _same_cell(v.get("cell"), cell)]
    rows = []

    # ---- EXIST ----------------------------------------------------------
    if not hits:
        rows.append({"id": "EXIST", "name": "判据存在", "state": BROKEN, "hits": [],
                     "why": "该 (对象×关系) 上没有任何受管判据：全绿不是通过，是没查"})
        for cid, name, _, _law in CONJ[1:]:
            rows.append({"id": cid, "name": name, "state": NA, "hits": [],
                         "why": "上游 EXIST 已断，无从求值"})
        return rows, "EXIST", []
    rows.append({"id": "EXIST", "name": "判据存在", "state": OK,
                 "hits": [k for k, _ in hits],
                 "why": "%d 条判据落在该格：%s" % (len(hits), "、".join(k for k, _ in hits[:3]))})

    # ---- SCOPE ----------------------------------------------------------
    st, why = OK, []
    for k, v in hits:
        un = v.get("universe") or {}
        kind = str(un.get("kind") or "").strip().lower()
        if kind == "derived":
            continue
        if kind == "enum":
            st = BROKEN
            why.append("%s：universe 为枚举名单 ⇒ 名单外的缺陷永不求值" % k)
        elif kind in ("declared", "delegated", "param"):
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：universe.kind=%s（射程由外部给定，是否覆盖本缺陷实例须验实例）" % (k, kind))
        else:
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：universe 未声明" % k)
    rows.append({"id": "SCOPE", "name": "缺陷在射程内", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "全部 universe 为现算全集"})

    # ---- CARRIER --------------------------------------------------------
    st, why = OK, []
    for k, v in hits:
        qq = str(v.get("quantum") or "").strip().lower()
        if not qq or qq == "unknown":
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：quantum 未定，无法确认它测的是缺陷所在的量" % k)
        elif q and qq != q:
            st = BROKEN
            why.append("%s：quantum=%s ≠ 缺陷的 %s" % (k, qq, q))
        elif not q:
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：缺陷未声明 quantum，无从比对（不给默认值）" % k)
    rows.append({"id": "CARRIER", "name": "载体与量一致", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "quantum 与缺陷一致"})

    # ---- EXEC -----------------------------------------------------------
    st, why = OK, []
    for k, v in hits:
        fn = _func_of(v, k)
        if not fn:
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：键名取不出执行体" % k)
            continue
        body = _body_of(gate_src, fn)
        if body:
            continue
        if re.search(r"\b%s\b" % re.escape(fn), gate_src or ""):
            continue
        if st != BROKEN:
            st = UNKNOWN
        why.append("%s：函数 %s 不在门禁源码中（可能是独立执行器，须确认谁调用它）" % (k, fn))
    rows.append({"id": "EXEC", "name": "接入真实通路", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "执行函数在门禁源码内"})

    # ---- BASE -----------------------------------------------------------
    # 可机检的只有一半：判据有没有声明「什么情况下必须报红」。
    # 没有 neg_example ⇒ 无法判断它能否被真实缺陷证伪 ⇒ unknown，不当 ok。
    st, why = OK, []
    for k, v in hits:
        if not str(v.get("neg_example") or "").strip():
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：未声明 neg_example ⇒ 无法确认它在缺陷存在时会变红" % k)
    rows.append({"id": "BASE", "name": "基准独立", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "全部声明了 neg_example"})

    # ---- BLOCK ----------------------------------------------------------
    # 物理量：判据的红会不会进入门禁的 errors（进而 EXIT=1）。
    # 门禁的汇总形态是 `errors.extend(返回值[0])`，所以「会不会阻断」取决于
    # **返回元组第一元所指的那个累加器**有没有被 append/extend——不是变量名叫什么。
    # 踩过的坑：早先只匹配字面量 `errors.append`，把 `err.append(...) / return err`
    # 的 check_skill_exit_conservation 误判为「只告警」——那是探针的射程问题，
    # 不是判据的缺陷（判据量没对齐缺陷量，在我自己的探针上复现）。
    #
    # 另一条：**声明过分级不算缺陷**。check_origin 明确写「不判红（存量出处可追）」，
    # 那是有意的体检位；没声明却只 WARN 才是「只有检测器没有执行器」。所以先看
    # 是否声明，再判写入点。
    st, why = OK, []
    for k, v in hits:
        fn = _func_of(v, k)
        body = _body_of(gate_src, fn)
        if not body:
            if fn and re.search(r"\b%s\b" % re.escape(fn), gate_src or ""):
                if st != BROKEN:
                    st = UNKNOWN
                why.append("%s：函数名在源码中但取不到函数体，判定去向不明" % k)
            else:
                if st == OK:
                    st = NA
                why.append("%s：执行体不在门禁源码（独立执行器），阻断与否由该执行器决定" % k)
            continue
        kind, acc = _return_acc(body)
        if kind is None:
            if st != BROKEN:
                st = UNKNOWN
            why.append("%s：无法解析返回值第一元，判定去向不明" % k)
            continue
        graded = bool(re.search(r"不判红|只\s*WARN|仅\s*WARN|不硬阻断|体检位", body))
        if kind == "other":
            # 返回布尔/计数元组 ⇒ 它是被别的判据调用的谓词，不是门禁判据本身，
            # 「红能否阻断」不适用（阻断由调用它的那条判据负责）
            if st == OK:
                st = NA
            why.append("%s：返回标量元组（非 errors 形态），是谓词不是门禁判据，阻断由调用方决定" % k)
            continue
        if kind == "empty":
            # 第一元恒为空列表 ⇒ 这条判据在结构上永不阻断
            if graded:
                if st == OK:
                    st = GRADED
                why.append("%s：声明为分级体检位，且返回值第一元恒空（有意不阻断）" % k)
            else:
                st = BROKEN
                why.append("%s：返回值第一元恒为空列表且未声明分级 ⇒ 结构上永不阻断" % k)
            continue
        written = bool(re.search(r"\b%s\s*\.\s*(append|extend)" % re.escape(acc), body))
        if written:
            continue
        if graded:
            if st == OK:
                st = GRADED
            why.append("%s：声明为分级体检位（红不阻断有意为之）" % k)
        else:
            st = BROKEN
            why.append("%s：返回累加器 %s 无写入点且未声明分级 ⇒ 只告警不阻断" % (k, acc))
    rows.append({"id": "BLOCK", "name": "红能阻断", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "红的写入点是 errors（进退出码）"})

    # ---- CONSUME --------------------------------------------------------
    # 这里踩过一个坑，写下来防止再犯：
    # `consumes_by` 在全库 75 条上都是同一个值 `landing_link.render:R158`——那是
    # 「**该字段由谁派生**」的元数据，不是「谁消费这条判据的红」。把它当消费关系，
    # 会让本项假绿 75/75（实测踩过）。同名字段承载两个语义，与 D-74（两个 bounded）
    # 同型。`consuming`/`consumes` 的物理量是「这条判据兑现了哪些认知条目 H-xxxx」，
    # 是判据→认知的纵向挂载，也不是「红被谁消费」。
    # ⇒ 本项在现有索引里**无载体**，只能判 unknown。这不是判据写错了，是缺口本身。
    st, why = OK, []
    for k, v in hits:
        if v.get("consumed_by_rules") or v.get("red_consumer"):
            continue
        st = UNKNOWN
        why.append("%s：索引无「红被谁消费」的载体（consumes_by 是字段派生者，"
                   "consuming 是判据→认知挂载，均非本项物理量）" % k)
    rows.append({"id": "CONSUME", "name": "结果被消费", "state": st, "hits": [k for k, _ in hits],
                 "why": "；".join(why) or "已声明红的消费者"})

    # 首个断点：broken 才算断。但**unknown 不能被折叠成通过**——
    # 踩过的坑：早先只返回 broken，于是「七项全 unknown」被读成「缺陷不应穿透」，
    # 而 R-123（sweep 报退役 11 条而源层没动）正是从 CONSUME 的 unknown 里穿透的。
    # 未知不等于通过，这是本机制存在的理由，它自己不能犯。
    undecided = [r["id"] for r in rows if r["state"] == UNKNOWN]
    first = next((r["id"] for r in rows if r["state"] == BROKEN), None)
    return rows, first, undecided


def audit(index, gate_src=""):
    """全库逐条跑一遍，得七项的四态分布。**分母是判据条目数，不是格数。**"""
    per = {cid: {OK: 0, BROKEN: 0, UNKNOWN: 0, NA: 0, GRADED: 0} for cid in CONJ_IDS}
    firsts = {}
    for name, v in (index or {}).items():
        rows, first, _ud = trace({"cell": v.get("cell"), "quantum": v.get("quantum")}, {name: v}, gate_src)
        for r in rows:
            per[r["id"]][r["state"]] += 1
        if first:
            firsts.setdefault(first, []).append(name)
    return {"total": len(index or {}), "per_item": per, "first_break": firsts}


def _load_gate():
    p = _pp.eng("scripts", "cognition_gate.py")
    try:
        with io.open(p, encoding="utf-8") as fh:
            return fh.read()
    except Exception:
        return ""


def _load_index():
    p = _pp.eng("archive", ".criteria-index.json")
    with io.open(p, encoding="utf-8") as fh:
        return (json.load(fh).get("criteria") or {})


# ---------------------------------------------------------------- selftest
def selftest():
    errs = []
    n = [0]  # 断言总数**计数得出**，不写死：写死的分母会随新增断言而腐（C-133 同型）

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    gate = (
        "def good_check(root):\n"
        "    errors = []\n"
        "    errors.append('x')\n"
        "    return errors, [], []\n\n"
        "def warn_only_check(root):\n"
        "    warns = []\n"
        "    warns.append('x')\n"
        "    return [], [], warns\n\n"
        "def alt_name_check(root):\n"
        "    err = []\n"
        "    err.append('x')\n"
        "    return err\n\n"
        "def graded_check(root):\n"
        "    \"\"\"体检位：存量违反不判红（有意分级）。\"\"\"\n"
        "    errors, warns = [], []\n"
        "    warns.append('x')\n"
        "    return errors, [], warns\n"
    )
    base = {"cell": ["ARTIFACT", "ALIGN"], "quantum": "pixel", "derived_by": "criteria_sv.py:R151",
            "universe": {"kind": "derived"}, "neg_example": "帧与音轨偏移 > 80ms 时必须报红",
            "red_consumer": "gate 汇总 errors → EXIT=1"}
    d = {"cell": ["ARTIFACT", "ALIGN"], "quantum": "pixel"}

    # 正例：七项全真
    rows, first, undec = trace(d, {"good_check": base}, gate)
    rep([r["state"] for r in rows] == [OK] * 7, "七项全真应全 ok，实得 %s"
        % [(r["id"], r["state"]) for r in rows])
    rep(first is None, "全 ok 时 first_break 应为 None")

    # 七个负例：每个只让一项变红/变 unknown，其余保持 ok（互斥性）
    negatives = {
        "EXIST": ({}, gate, [NA] * 6),
        "SCOPE": (dict(base, universe={"kind": "enum"}), gate, None),
        "CARRIER": (dict(base, quantum="structure"), gate, None),
        "EXEC": (dict(base, _fn="ghost_fn"), gate, None),
        "BASE": (dict({k: v for k, v in base.items() if k != "neg_example"}), gate, None),
        "BLOCK": (dict(base, _fn="warn_only_check"), gate, None),
        "CONSUME": (dict({k: v for k, v in base.items()
                          if k not in ("consuming", "consumes", "consumes_by",
                                       "red_consumer", "consumed_by_rules")}), gate, None),
    }
    # 反例：把派生元数据当消费关系必须判 unknown，不得假绿
    fake = dict({k: v for k, v in base.items() if k != "red_consumer"},
                consumes_by="landing_link.render:R158", consuming=["H-0001"], consumes=["H-0001"])
    rows, _f, _u = trace(d, {"good_check": fake}, gate)
    rep({r["id"]: r["state"] for r in rows}["CONSUME"] == UNKNOWN,
        "consumes_by/consuming 不得被当作红的消费者（实测踩过的假绿）")
    for cid, (ent, g, tail) in negatives.items():
        rows, first, _u = trace(d, {ent.pop("_fn", "good_check"): ent}, g)
        st = {r["id"]: r["state"] for r in rows}
        # broken 的负例必须是 broken，不接受「unknown 也算」——那是放宽断言。
        # 只有本来就只能判 unknown 的项（缺字段、无从求值）才允许 unknown。
        want_broken = {"SCOPE", "BLOCK"}
        if cid in want_broken:
            rep(st[cid] == BROKEN, "负例 %s 必须判 broken（不得退成 unknown），实得 %s"
                % (cid, st[cid]))
        else:
            rep(st[cid] in (BROKEN, UNKNOWN), "负例 %s 必须被判非 ok，实得 %s" % (cid, st[cid]))
        others = [k for k in CONJ_IDS if k != cid]
        bad = [(k, st[k]) for k in others if st[k] not in (OK, NA, GRADED)]
        rep(not bad, "负例 %s 不应污染其它项（互斥性），污染了 %s" % (cid, bad))
        if tail:
            rep([st[k] for k in others] == tail, "EXIST 断时其余应为 na，实得 %s" % [st[k] for k in others])

    # 负例 S2：变量名不叫 errors（err.append / return err）必须仍判阻断 ok
    rows, _f, _u = trace(d, {"alt_name_check": dict(base)}, gate)
    rep({r["id"]: r["state"] for r in rows}["BLOCK"] == OK,
        "累加器改名（err.append/return err）不得被误判为不阻断")

    # 负例 S3：声明过分级（只 WARN）应判 graded，不是 broken 也不是 ok
    rows, _f, _u = trace(d, {"graded_check": dict(base)}, gate)
    rep({r["id"]: r["state"] for r in rows}["BLOCK"] == GRADED,
        "声明过分级的只 WARN 判据应判 graded（留痕），实得 %s"
        % {r["id"]: r["state"] for r in rows}["BLOCK"])

    # 三态不折算：unknown 不得被折叠成通过。
    # 这条是本机制自己的死穴：R-123（sweep 报退役 11 条而源层没动）就是从
    # CONSUME 的 unknown 里穿透的，若 first_break 只认 broken，它会被报成
    # 「七项均未断，缺陷不应穿透」——用同一把尺子量自己，必须量出这一条。
    rows, first, undec = trace(d, {"good_check": dict(base, universe={"kind": "delegated"})}, gate)
    rep({r["id"]: r["state"] for r in rows}["SCOPE"] == UNKNOWN,
        "delegated universe 应为 unknown（不当 ok）")
    rep("SCOPE" in undec and first is None,
        "unknown 必须进 undecided（不得因无 broken 就报「缺陷不应穿透」）")

    # 复现 R-123 的真实形态：七项里只有 unknown、无 broken，仍须报「不可判」
    rows, first, undec = trace(d, {"good_check": dict(base, neg_example="")}, gate)
    rep(first is None and undec == ["BASE"],
        "仅 BASE unknown 时应 first=None 但 undecided=['BASE']，实得 %s / %s" % (first, undec))

    # 缺 quantum 不得给默认值
    rows, _f, _u = trace({"cell": ["ARTIFACT", "ALIGN"]}, {"good_check": base}, gate)
    rep({r["id"]: r["state"] for r in rows}["CARRIER"] == UNKNOWN,
        "缺陷未声明 quantum 应为 unknown（不猜默认量）")

    # 空 cell / 无判据 → EXIST 断，其余 na
    rows, first, _u = trace({"cell": ["NOPE", "NOPE"]}, {"good_check": base}, gate)
    rep(first == "EXIST", "该格无判据时 first_break 应为 EXIST")
    rep([r["state"] for r in rows[1:]] == [NA] * 6, "EXIST 断后其余六项应为 na")

    # 合取式完备：七项各被判恰好一次（键集合相等且不重复）
    rep(tuple(r["id"] for r in rows) == CONJ_IDS, "输出项序必须与 CONJ 一致且不重不漏")

    # 判据条目的 cell 顺序不同但语义相同 → 仍命中（防大小写/顺序脆性）
    rows, _f, _u = trace({"cell": ["artifact", "align"], "quantum": "pixel"},
                    {"good_check": dict(base, cell=["ARTIFACT", "ALIGN"])}, gate)
    rep({r["id"]: r["state"] for r in rows}["EXIST"] == OK, "cell 大小写不应影响命中")

    return errs, n[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description="缺陷反查：该拦它的判据为什么没拦住")
    ap.add_argument("--cell", default=None, help="缺陷坐标 对象,关系 如 ARTIFACT,ALIGN")
    ap.add_argument("--quantum", default=None, help="缺陷所在的量，如 pixel / structure")
    ap.add_argument("--audit", action="store_true", help="全库七项四态分布")
    ap.add_argument("--selftest", action="store_true")
    ns = ap.parse_args(argv)

    if ns.selftest:
        e, total = selftest()
        for x in e:
            print("✗", x)
        print("trace_defect 自证 %d/%d" % (total - len(e), total))
        return 1 if e else 0

    idx = _load_index()
    gate = _load_gate()

    if ns.audit:
        r = audit(idx, gate)
        print("判据 %d 条｜七项四态分布（ok / broken / unknown / na）：" % r["total"])
        for cid, name, _d, _law in CONJ:
            c = r["per_item"][cid]
            laws = ("→" + "/".join(_law)) if _law else "（无对应律）"
            print("  %-8s %-10s ok %3d  broken %3d  unknown %3d  na %3d  graded %3d  %s"
                  % (cid, name, c[OK], c[BROKEN], c[UNKNOWN], c[NA], c[GRADED], laws))
        print("首个断点分布（每条判据只记最先断的一项）：")
        for cid in CONJ_IDS:
            n = len(r["first_break"].get(cid) or [])
            if n:
                print("  %-8s %d 条" % (cid, n))
        return 0

    if not ns.cell or "," not in ns.cell:
        print("须给 --cell 对象,关系（如 ARTIFACT,ALIGN），或 --audit 看全库")
        return 2
    o, rel = [x.strip() for x in ns.cell.split(",", 1)]
    rows, first, undec = trace({"cell": [o, rel], "quantum": ns.quantum}, idx, gate)
    print("缺陷坐标 (%s, %s)｜quantum=%s" % (o, rel, ns.quantum or "未给"))
    for r in rows:
        print("  %-8s %-12s %-8s %s" % (r["id"], r["name"], r["state"], r["why"][:96]))
    print("首个断点：%s" % (first or "无 broken"))
    if first:
        law = dict((c[0], c[3]) for c in CONJ).get(first) or ()
        if law:
            print("命中律：%s（该断点对应的机制，去 method_index --render 看它的边界）"
                  % "/".join(law))
    if undec:
        print("无法判定（unknown，不得当通过）：%s" % "、".join(undec))
        print("  ⇒ 缺陷可能从这些项穿透；本工具只能指出「该验而未验」，不能替你判它合格。")
    if first is None and not undec:
        print("七项均判为 ok 且无 unknown：该缺陷不应从这条路径穿透。")
    return 0 if (first is None and not undec) else 1


if __name__ == "__main__":
    sys.exit(main())
