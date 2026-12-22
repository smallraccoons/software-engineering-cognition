#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""criteria_admission · 判据入场契约（R174）。

## 解决什么

R173 评估：判据 75 条，元层 72 / 域层 3。结论是「审计弱」。
但**多加 72 条域判据**是实例修复：域判据需要域知识（评标规则、音画同步、信号配时），
内置进插件会随业务腐烂，且对别人无用——那与「认知可迁移」的定位相反。

第一性：插件的定位不是判据的**生产者**，是判据的**守门人**。
故补的是入场契约：一条判据无论谁写的，要计入「受管判据」须答四问。

## 四问的物理量（每一问对应一种已知的失效形态）

| 问 | 缺了会怎样 | 对应律 |
|---|---|---|
| `cell` | 不知道它审哪个对象×哪种关系 ⇒ 与别的判据是否重叠无从判断 | M1 量错位 |
| `method` | 与纵轴脱钩 ⇒ 变成孤立检查规则，无法迁移 | —（纵轴） |
| `neg_example` | 不知道什么情况下它必须报红 ⇒ **它是否还能失败**未知 | 四格/可证伪 |
| `guard` | 报红后无人执行 ⇒ 只有检测器没有负反馈 | A7 |

## 与「存量」的关系（不造假达标）

对新增判据：四问缺一即不得计入受管。
对存量 75 条：**只报分布，不判红**——因为 `guard`/`neg_example` 这两个字段
在 `criteria-index` 里根本不存在（0/75），一次性判红等于宣告整个判据系统不合格，
那是把「载体未建」记成「判据失格」。分布先暴露缺口，字段由 Task #30 补。

实测（R174）：cell 75/75｜method 11/75｜neg_example **0/75**｜guard **0/75**。
这个读数本身说明：现有判据**没有一条声明过「我在什么情况下必须报红」**。
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _pp  # noqa: E402

QUESTIONS = ("cell", "method", "neg_example", "guard")

# R179：判据的处置形态决定「可证伪」长什么样。
#   red  —— 会判红（EXIT=1）。它必须证明「真的会红」⇒ `neg_example` 不可缺。
#   obs  —— 体检位（只 WARN/NOTE）。它本来不红，要求「什么情况下必须报红」只能编，
#           其失效形态是「永远不报出任何东西」⇒ 要 `observable`。
#   unknown —— guard 未声明。按从严处理（同 WO：未声明按真相源从严），要求 neg_example。
# 这一分级的价值不在放宽（只放 3 条），而在把「75 条全缺」这个糊数变成
# 「47 条会判红却没证明过会红」这个可据以行动的清单。
RED, OBS, UNK = "red", "obs", "unknown"


def form_of(entry):
    g = str((entry or {}).get("guard") or "")
    if "EXIT=1" in g:
        return RED
    if "WARN" in g:
        return OBS
    return UNK

# `40` 号文声明的对象类与关系类（唯一真源在此，文档只是投影）。
# 故意写死在这里而**不**从实测派生：若从实测派生，声明就永远等于实测，
# 「声明与实测是否一致」这一问会退化成恒真（R176 实测：`40` 声明 7 类含
# SIGNOFF 不含 ARTIFACT，而实测恰相反——SIGNOFF 零判据、ARTIFACT 五判据）。
#
# R180（RUL-006）：ARTIFACT 补进声明——实测 5 条判据的 cell 首元就是 ARTIFACT，
# 声明漏了它，属声明不全；这不是「声明跟着实测走」，而是实测证明声明有遗漏。
DECLARED_O = ("FACT", "OBJ", "LEDGER", "CAPACITY", "ALLOC", "ARTIFACT",
              "SIGNOFF", "CRITERION")
DECLARED_R = ("REFER", "CONSERVE", "ORDER", "ALIGN", "COVER", "JUDGE", "CONTAIN")

# 休眠声明（RUL-006）：声明了但当前零判据，且**有主人、有期限**的类。
# 与 `harvest` 的 pending-rule 同构：休眠不是达标，逾期即红；
# 没有休眠标记的空头声明才是缺陷（「说了要判」冒充「判了」）。
DORMANT = {"SIGNOFF": "2027-06-30", "ORDER": "2027-06-30"}

# 域类判据的识别面（RUL-007）。机制判据不要求带域量子——本插件是判据的守门人，
# 不是域判据的生产者；要求机制判据都带「噪声/节拍/像素」等于要求尺子带被测物的温度。
# 故量子要求只加在域类上；`DOMAIN_SCOPES` 为空则规则空转，**空转必须写明空转**。
DOMAIN_SCOPES = ("domain", "domain_layer")


def _is_domain_class(entry):
    """域类判据＝scope 声明为域，或 cell 首元不在机制对象枚举里。"""
    e = entry if isinstance(entry, dict) else {}
    if str(e.get("scope") or "").strip().lower() in DOMAIN_SCOPES:
        return True
    c = e.get("cell")
    if isinstance(c, (list, tuple)) and c:
        return str(c[0]).strip().upper() not in DECLARED_O
    return False


def enum_drift(index=None, today=None):
    """声明枚举 ↔ 实测枚举**双向**对账。返回 (vacant, undeclared, used_o, used_r, dormant)。

    - `vacant`      声明了、零判据、且**没有休眠期限**（空头支票，真缺陷）
    - `undeclared`  实测出现但没声明（偷偷扩了类，声明失效）
    - `dormant`     声明了、零判据、但带期限的休眠标记（RUL-006：不算达标，带期限）

    R180 的关键改动：把原来的 `unused` 一分为二。原来「声明了没用」一个桶装两种东西——
    「人已决定暂不启用、给了复查期限」与「当初随手写下的空头承诺」。混在一起，
    前者永远无法从告警里消失，人就学会无视这条告警（告警疲劳本身就是判据失效）。
    分开之后：休眠有主人、有期限；空头没有，且逾期自动滑回 vacant。
    """
    import datetime as _dt
    today = today or _dt.date.today()
    crit = index if index is not None else load_index()
    used_o, used_r = set(), set()
    for v in (crit or {}).values():
        c = v.get("cell")
        if isinstance(c, (list, tuple)) and len(c) >= 2:
            if str(c[0]).strip():
                used_o.add(str(c[0]).strip().upper())
            if str(c[1]).strip():
                used_r.add(str(c[1]).strip().upper())
    miss = sorted(set(DECLARED_O) - used_o) + sorted(set(DECLARED_R) - used_r)
    dormant, vacant = [], []
    for k in miss:
        exp = DORMANT.get(k)
        ok = False
        if exp:
            try:
                ok = _dt.datetime.strptime(exp, "%Y-%m-%d").date() >= today
            except (TypeError, ValueError):
                ok = False
        (dormant if ok else vacant).append(k)
    undeclared = sorted(used_o - set(DECLARED_O)) + sorted(used_r - set(DECLARED_R))
    return vacant, undeclared, sorted(used_o), sorted(used_r), dormant


def _infra_carrier_exists(entry):
    """RUL-023 执行器（R372）：infra 判据的 infra_by 必须指向引擎内真实存在的载体。

    这是 admission 唯一的读盘分支：豁免不是看 mech_role 自称，而是看 infra_by 所指
    载体在场；路径越出引擎根/缺失/为空一律不豁免。member 即使写了 infra_by 也不豁免。
    """
    e = entry if isinstance(entry, dict) else {}
    if str(e.get("mech_role") or "") != "infra":
        return False
    ref = str(e.get("infra_by") or "").strip().split("#", 1)[0].strip()
    if not ref:
        return False
    try:
        root = Path(_pp.ENGINE_ROOT).resolve()
        p = (root / ref).resolve()
        p.relative_to(root)
        return p.is_file()
    except (OSError, ValueError):
        return False


def admission(entry, form=None):
    """单条判据的四问。返回 (ok, missing)。

    R372 执行 active RUL-023：mech_role=infra 且 infra_by 指向真实存在的载体时，
    豁免 member 的 method 族归属要求（载体核验 `_infra_carrier_exists`）。
    member/None、自称 infra 但载体落空者仍须 method。其余判定保持纯函数语义。
    `neg_example` 按形态分流：体检位只 WARN，用 observable 替代不可证的「必须报红」。
    """
    e = entry if isinstance(entry, dict) else {}
    form = form or form_of(e)
    missing = []
    cell = e.get("cell")
    # 必须是「对象 × 关系」两元，且**两元都非空白**。
    # 只查长度会放过 ["", ""]——那是"填了格子没填内容"，与未填等价（M6：未验证不发证）。
    if not (isinstance(cell, (list, tuple)) and len(cell) >= 2
            and all(str(x).strip() for x in list(cell)[:2])):
        missing.append("cell")
    if not (e.get("method") or e.get("methods")) and not _infra_carrier_exists(e):
        missing.append("method")
    # 量子要求只加在域类判据上（RUL-007）。机制判据的「量」是判据量/集合量，
    # 不是噪声/节拍/像素——要求它带域量子，量错了对象。
    if _is_domain_class(e) and not str(e.get("quantum") or "").strip():
        missing.append("quantum")
    _neg = str(e.get("neg_example") or "").strip()
    if form == OBS:
        if not (_neg or str(e.get("observable") or "").strip()):
            missing.append("observable")
    elif not _neg:
        missing.append("neg_example")
    if not str(e.get("guard") or "").strip():
        missing.append("guard")
    return (not missing), missing


def load_index():
    p = _pp.eng("archive", ".criteria-index.json")
    with io.open(p, encoding="utf-8") as fh:
        return (json.load(fh).get("criteria") or {})


def audit(index=None, new_round=None):
    """全量分布。**不报总通过率**——一个数字会把「缺哪一问」压成计数（MT1 被纠过）。

    分两档输出：`missing_by_question`（按问计数）与 `by_form`（按形态分组）。
    后者才是可据以行动的：一条「会判红却没证明过会红」的判据，与一条
    「体检位没写 observable」的判据，处置完全不同，压成一个数就都动不了。

    `new_round`：本轮新判据（`born_from`/`derived_by` == 该轮号）缺任一问即
    进 `new_gap`，由调用方判红。这是 R174「新增缺问不得计受管」第一次可机检——
    此前只能报分布，因为**没有字段能区分新增与存量**（`born_from` 0/75）。
    """
    crit = index if index is not None else load_index()
    per = {q: 0 for q in QUESTIONS + ("observable",)}
    rows = []
    by_form = {RED: {"n": 0, "gap": 0}, OBS: {"n": 0, "gap": 0},
               UNK: {"n": 0, "gap": 0}}
    red_gap = []
    new_gap = []
    for name, v in crit.items():
        f = form_of(v)
        ok, miss = admission(v)
        by_form[f]["n"] += 1
        if not ok:
            by_form[f]["gap"] += 1
            rows.append({"criterion": name, "form": f, "missing": miss})
            if f == RED and "neg_example" in miss:
                red_gap.append(name)
            if new_round and (str(v.get("born_from") or "") == new_round
                              or str(v.get("derived_by") or "") == new_round):
                new_gap.append("%s 缺 %s" % (name, ",".join(miss)))
        for q in miss:
            per[q] = per.get(q, 0) + 1
    return {"total": len(crit), "pass": len(crit) - len(rows),
            "missing_by_question": per, "rows": rows,
            "by_form": by_form, "red_gap": red_gap, "new_gap": new_gap}


def selftest():
    errs, cnt = [], [0]

    def rep(ok, msg):
        cnt[0] += 1
        if not ok:
            errs.append(msg)

    full = {"cell": ["CRITERION", "CONTAIN"], "method": "A1",
            "neg_example": "把一个未登记的判据函数名放进去，本判据必须报红",
            "guard": "check_methods → MT9 报 EXIT=1"}
    rep(admission(full) == (True, []), "四问齐全应通过")
    for q in QUESTIONS:
        e = dict(full)
        e.pop(q)
        ok, miss = admission(e)
        rep(not ok and q in miss, "缺 %s 必须被抓" % q)
    # 空 cell / 单元素 cell 都算缺（"对象×关系"必须是两元）
    e = dict(full, cell=["CRITERION"])
    rep(admission(e)[0] is False, "cell 单元素不算声明（必须对象×关系两元）")
    e = dict(full, cell=["", ""])
    rep(admission(e)[0] is False, "空串 cell 不算声明")
    # 空白 neg_example 不算（防止用空格骗过）
    e = dict(full, neg_example="   ")
    rep(admission(e)[0] is False, "纯空白 neg_example 必须算缺")
    # methods 复数形式也认（判据可守多条律）
    e = dict(full)
    e.pop("method")
    e["methods"] = ["A1", "A2"]
    rep(admission(e)[0] is True, "methods 复数形式应等价于 method")
    # 分布必须按问分开计数，不得合并成一个总数
    a = audit({"x": {"cell": ["A", "B"], "method": "M1",
                     "neg_example": "n", "guard": "g"},
               "y": {"cell": ["A", "B"]}})
    rep(a["missing_by_question"]["neg_example"] == 1
        and a["missing_by_question"]["guard"] == 1
        and a["missing_by_question"]["cell"] == 0,
        "分布须按问分开计数，实得 %s" % a["missing_by_question"])

    # R179：形态分流。体检位不红，要求「必须报红」只能编 ⇒ 用 observable 替代。
    obs = {"cell": ["ARTIFACT", "ALIGN"], "method": ["M1"], "guard": "WARN（只报）"}
    rep(admission(obs)[0] is False and "observable" in admission(obs)[1],
        "体检位缺 observable 须被抓（而不是要求 neg_example）")
    rep("neg_example" not in admission(obs)[1],
        "体检位不应被要求 neg_example（它不会红）")
    rep(admission(dict(obs, observable="每轮打印条数"))[0] is True,
        "体检位有 observable 应通过")
    red = {"cell": ["ARTIFACT", "ALIGN"], "method": ["M1"], "guard": "EXIT=1 硬门禁"}
    rep("neg_example" in admission(red)[1],
        "会判红的判据缺负例须被抓（它声称会红，必须能证明）")
    # R372 执行 RUL-023：infra + infra_by 指向真实在场载体才豁免 method。
    infra = {"cell": ["ARTIFACT", "ALIGN"], "mech_role": "infra", "infra_by": "scripts/spaces.py",
             "guard": "WARN（只报）", "observable": "每轮打印条数"}
    rep(admission(infra)[0] is True, "RUL-023：infra 的 infra_by 真载体豁免 method")
    rep("method" in admission(dict(infra, infra_by="scripts/not-exist-xyz.py"))[1],
        "RUL-023 负例：infra 自称但载体不存在，仍缺 method")
    rep("method" in admission(dict(infra, infra_by="../outside.py"))[1],
        "RUL-023 负例：infra_by 越出引擎根，不豁免")
    rep("method" in admission(dict(infra, infra_by=""))[1], "RUL-023 负例：infra 无 infra_by 不豁免")
    rep("method" in admission(dict(infra, mech_role="member"))[1],
        "RUL-023 负例：member 写 infra_by 也不豁免")
    rep(admission(dict(red, observable="x"))[0] is False,
        "会判红型不得用 observable 顶替 neg_example")
    # guard 未声明 ⇒ 按从严处理，不得因「不知道形态」而免检
    unk = {"cell": ["ARTIFACT", "ALIGN"], "method": ["M1"]}
    rep("neg_example" in admission(unk)[1], "guard 未声明须按从严要求 neg_example")
    # 分组统计须能指出「会判红却无负例」的清单
    b = audit({"r": dict(red), "o": dict(obs)})
    rep(b["red_gap"] == ["r"] and b["by_form"][RED]["n"] == 1,
        "red_gap 须点名会判红而无负例的判据，实得 %s" % b["red_gap"])
    return errs, cnt[0]


def selftest_enum():
    """枚举双向对账的自证。**独立计数**，不与四问混算。"""
    errs, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    idx = {"a": {"cell": ["FACT", "REFER"]}, "b": {"cell": ["OBJ", "ALIGN"]}}
    vacant, undecl, uo, ur, dorm = enum_drift(idx)
    rep("LEDGER" in vacant, "声明了但没用到的类必须进 vacant（无休眠期限）")
    rep("ORDER" in dorm, "ORDER 带休眠期限且未过期，须进 dormant 而不是 vacant")
    rep("ORDER" not in vacant, "休眠未过期的类不得计入空头（否则告警永不消失）")
    rep("ARTIFACT" not in undecl, "已声明的类不得进 undeclared")
    # 未声明的类必须被抓
    idx2 = dict(idx, c={"cell": ["UNKNOWN_CLASS", "COVER"]})
    _v, undecl2, _uo, _ur, _d = enum_drift(idx2)
    rep("UNKNOWN_CLASS" in undecl2, "实测出现但未声明的类必须进 undeclared")
    # 空索引：声明全部 vacant，undeclared 为空（不得反过来报）
    v3, d3, _a, _b, dm3 = enum_drift({})
    rep(len(v3) + len(dm3) == len(DECLARED_O) + len(DECLARED_R) and d3 == [],
        "空索引应为「全部声明未用、无未声明」，实得 vacant=%d dormant=%d undecl=%s"
        % (len(v3), len(dm3), d3))
    rep("SIGNOFF" in dm3, "空索引时 SIGNOFF 亦只能落休眠（未过期），不得落空头")
    # 休眠期限过期 ⇒ 滑回空头（「休眠」不是永久豁免）
    import datetime as _dt
    v4, _d4, _a, _b, dm4 = enum_drift(idx, today=_dt.date(2099, 1, 1))
    rep("SIGNOFF" in v4 and not dm4,
        "休眠过期后必须滑回 vacant，实得 vacant=%s dormant=%s" % (v4, dm4))
    # 大小写与空白不得影响判定
    v5, d5, _a, _b, _dm = enum_drift({"x": {"cell": [" fact ", "refer"]}})
    rep("FACT" not in v5 and "REFER" not in v5 and d5 == [],
        "大小写/空白不应造成假漂移")
    # 域类判据须带量子；机制判据不得被要求（RUL-007）
    dom = {"cell": ["SEGMENT", "JUDGE"], "method": ["M1"], "guard": "EXIT=1"}
    rep("quantum" in admission(dom)[1], "域类判据缺量子须被抓")
    rep("quantum" not in admission(dict(dom, cell=["CRITERION", "JUDGE"]))[1],
        "机制判据不得被要求量子（那会要求尺子带被测物的温度）")
    rep("quantum" not in admission(dict(dom, quantum="配时周期 120s"))[1],
        "域类判据带量子应通过")
    return errs, n[0]


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        e, n1 = selftest()
        e2, n2 = selftest_enum()
        e = e + e2
        for x in e:
            print("✗", x)
        # 分母由执行流计数，不写字面量（C-133 同型已复现 3 次：
        # 写死分母的自证会在加断言后静默失真，且方向是「看起来全过」）。
        print("admission 自证 %d/%d（四问形态 %d + 枚举对账 %d）"
              % (n1 + n2 - len(e), n1 + n2, n1, n2))
        sys.exit(1 if e else 0)
    r = audit()
    print("判据 %d 条｜四问齐全 %d｜缺项分布（按问分开报）："
          % (r["total"], r["pass"]))
    for q in QUESTIONS:
        print("  %-12s 缺 %d/%d" % (q, r["missing_by_question"][q], r["total"]))
    vacant, undecl, uo, ur, dorm = enum_drift()
    print("枚举双向对账（声明 ↔ 实测）：")
    print("  对象类实测 %s" % uo)
    print("  关系类实测 %s" % ur)
    print("  声明了但零判据（空头，无期限）：%s" % (vacant or "无"))
    print("  休眠中（有期限，不算达标）：%s"
          % (", ".join("%s→%s" % (k, DORMANT.get(k)) for k in dorm) or "无"))
    print("  实测有但未声明：%s" % (undecl or "无"))
    if undecl:
        print("  ⇒ 声明漏了实测存在的类：须回 40 号文补声明（不得反之让声明跟实测走）")
    if vacant:
        print("  ⇒ 空头声明 %d 处：须补判据、标休眠（带期限）或删声明" % len(vacant))
    dom = [k for k, v in (load_index() or {}).items() if _is_domain_class(v)]
    print("  域类判据：%d 条 —— 量子要求仅对域类生效；%s"
          % (len(dom), "当前 0 条，该规则空转（定位边界，非欠账，不得当作达标）"
             if not dom else "逐条见 admission"))
    sys.exit(0)
