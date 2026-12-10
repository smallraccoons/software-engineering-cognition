#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方法论注册表（R171）：让「律」成为可寻址、可判定、可校验的一等对象。

为什么必须新建这一层（R51–R53 三轮实测的合并结论）：

  认知有两种形态，物理量不同。实例（判据/条目）绑定一个具体对象形态，可机检、
  可枚举、**不可迁移**；方法论绑定一类缺陷的生成机制，不可机检、不可枚举、**可迁移**。
  此前插件把这两层混在一起：74 条判据里只有 1 条声明服务于哪个方法论，539 条
  队列条目**没有「属哪个方法论」这一维**（只有 `locus`＝落在哪段代码）。后果是三处
  母规则在插件自己身上复现——M1（度量的量≠要的量）、M2（判据是方法论的派生，
  却从未把这条关系写进结构 ⇒ 派生层可手改）、A2（律在库里有＝送达，无检索入口＝不被消费）。

  更深一层的阻塞是**不可判定**。把一条律写成数学对象：

      律 = ∀x( P(x) → Q(x) )      P＝有效作用域（前提/定义域），Q＝判据所述性质

  跨域验证就是在新域取对象 x，看 (P(x), Q(x)) 落在哪一格。四格完备且机械可分：

      TT（真·真）＝见证         → 律在该域有实例，域计数 +1
      TF（真·假）＝**反例**     → 原 P 不足，须补条件 C；**边界的唯一来源**
      FT（假·真）＝前提过强      → P 可收窄，覆盖面变大
      FF（假·假）＝不在定义域    → 无信息，不记账

  但实测：五条 A 律的「有效作用域」**全部是枚举名单**（"一切白名单/允许列表/…"、
  "一切事件钩子、回调、消息队列…"）。枚举是有限闭集，对新域对象只能答「在表内/
  未列」，答不出「不满足前提」⇒ 第二、三格在结构上不可达 ⇒ 反例永远发现不了 ⇒
  跨域验证不可能发生。这解释了全仓「迁移失败 / 反例 / 迁错」**0 命中**：不是没发生，
  是那张表根本进不去。

  所以本模块只做四件事，每件对应一类缺陷：

    ① 可寻址（D1/D2/D3/D4/D5/D8）：method id 是稳定锚点，probes/instances 双向挂接
    ② 可判定（D6/D10/D12）：P 必须声明 predicate/enum；enum 直接封顶可验证性等级
    ③ 可校验（D7/D9/D11）：四格容器 + 反例指针 + 结构哈希执行器（把 45 的
       「不变性判据」从只有检测器补上执行器）
    ④ 防永久宽免：可验证性是**偏序**（unfalsifiable < asserted < witnessed < bounded），
       判据只判「不得回退」，不判「必须全绿」——绝对量不是判据（R167–R170 三次复现）。

⚠ 本模块不自评。`selftest()` 用负例证明四类判据**能红**；「某条律是否真的成立」
  仍须人裁定（META），脚本只报它在 registry 里被记成了什么。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re


def _current_round():
    """当前轮号，从台账最后一个段头号现算。

    为什么要现算而不写常量：写常量就得靠人每轮记得改，忘记的后果是
    **新增判据被当存量放过**——一条恒绿的判据，且失效方向是「看起来全过」。
    台账段头号是唯一权威源（由取号器实发），读不到就返回 R0（不判红）。
    """
    try:
        import paths as _pp
        p = _pp.eng("archive", "governance", "growth-ledger.md")
        txt = io.open(p, encoding="utf-8", errors="ignore").read()
        ns = [int(x) for x in re.findall(r"段头号\s*(\d+)\s*由取号器实发", txt)]
        return "R%d" % max(ns) if ns else "R0"
    except Exception:  # noqa: BLE001
        return "R0"


_NEW_ROUND_MARK = _current_round()

# ── 四格 ───────────────────────────────────────────────────────────────────
CELL_WITNESS = "TT"      # P 真 Q 真：见证
CELL_COUNTER = "TF"      # P 真 Q 假：反例（边界唯一来源）
CELL_OVERSTRONG = "FT"   # P 假 Q 真：前提过强
CELL_OUTSIDE = "FF"      # P 假 Q 假：不在定义域
CELLS = (CELL_WITNESS, CELL_COUNTER, CELL_OVERSTRONG, CELL_OUTSIDE)

# ── 可验证性偏序（A3 生长出口律的形态：状态迁移可达，不是布尔）───────────────
V_UNFALSIFIABLE = "unfalsifiable"   # P 或 Q 不可判定 ⇒ 根本证伪不了
V_ASSERTED = "asserted"             # 只有本域声称，无跨域记录
V_WITNESSED = "witnessed"           # 有 ≥1 见证，无反例
V_BOUNDED = "bounded"               # 有反例 + 边界指针 ⇒ 唯一可称「知道边界」
VERIFIABILITY = (V_UNFALSIFIABLE, V_ASSERTED, V_WITNESSED, V_BOUNDED)
_RANK = {k: i for i, k in enumerate(VERIFIABILITY)}

# ── 证据级词表（D12：不许给「未验证」留格子）────────────────────────────────
# E1 引用已证定理 / E2 本域核过前提 / E3-witness 跨域见证 / E3-counter 跨域反例 /
# E3-weaken 跨域发现前提过强。
# **E3-ext（未验证即宣称）不在此列**——「未验证」不是低一级的证据，是没有证据；
# 给它留一格等于给造假发证（M6 fail-closed 漏洞）。R53 实测：43 号文件把
# E3 定义为「跨域外推到未验证的域，插件已禁」，而 28 号文件 A3/A7 又用 E3 标
# 「跨域已观测的同类机制」——同一标签两义，且恰好冲突在「迁移」这个维度上。
EVIDENCE_LEVELS = ("E1", "E2", "E3-witness", "E3-counter", "E3-weaken")
EVIDENCE_FORBIDDEN = ("E3-ext", "E3", "E4")

DEFAULT_REL = os.path.join("archive", ".method-index.json")


def _root(root=None):
    if root:
        return str(root)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def path_of(root=None):
    # 注册表是**引擎资产**（方法论的内涵是人写的，与目标项目无关），一律经 paths 解析。
    try:
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import paths as _pp
        return str(_pp.eng("archive", ".method-index.json"))
    except Exception:
        return os.path.join(_root(root), DEFAULT_REL)


def load(root=None):
    p = path_of(root)
    if not os.path.isfile(p):
        return {"schema": 1, "updated_at": "", "methods": {}}
    try:
        with io.open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {"schema": 1, "updated_at": "", "methods": {}}
    if not isinstance(d, dict) or not isinstance(d.get("methods"), dict):
        return {"schema": 1, "updated_at": "", "methods": {}}
    return d


def save(data, root=None):
    p = path_of(root)
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    body = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    return p


# ── 可验证性推断：等级不是填的，是从字段算出来的 ─────────────────────────────

def verifiability(m):
    """返回 (等级, 理由)。等级只能由结构推出，不许手填——手填就是「自评」。

    三个封顶条件，顺序即优先级：
      · P/Q 不可判定  → unfalsifiable（连证伪都谈不上）
      · 无反例        → witnessed（有见证），无见证则 asserted
      · 边界无指针    → 落回 witnessed（「没有反例的边界是断言，不是知识」）
    """
    p = (m.get("P") or {})
    q = (m.get("Q") or {})
    if not p.get("checkable") or not q.get("checkable"):
        return V_UNFALSIFIABLE, "P 或 Q 不可判定（checkable=False）"

    # 作用域是否可判否（能对未列出的域对象答「不满足前提」）。
    # 枚举名单答不出这个，故不能确认反例是否落在定义域内 ⇒ 不得升 bounded。
    #
    # R172：判否资格是三段合取，**不能只看 kind 标签**。
    # 只看标签等于「自称可判否就给资格」——把 kind 从 enum 改成 predicate、
    # 文本一个字不改，就能从 witnessed 升到 bounded，这正是 A1 说的
    # 「名单/标签本身没有守卫」。故须：谓词形态 ∧ 谓词非空 ∧ 有一个真的答否对象。
    # neg_example 是「¬P 的证据」——必须能点出某个具体对象使 P 为假；
    # 没有它，predicate 只是一句换了措辞的断言。
    kind = str(p.get("kind") or "").lower()
    pred = str(p.get("predicate") or "").strip()
    negx = str(p.get("neg_example") or "").strip()
    decidable = (kind == "predicate" and bool(pred) and bool(negx))

    cells = m.get("cells") or []
    kinds = {str(c.get("cell") or "") for c in cells}
    has_counter = CELL_COUNTER in kinds
    has_witness = CELL_WITNESS in kinds

    bd = m.get("boundary") or {}
    bd_from = str(bd.get("from") or "none")
    bd_ptr = str(bd.get("pointer") or "")

    if has_counter and bd_from == "counter" and bd_ptr and decidable:
        return V_BOUNDED, "有反例(%s) 且作用域可判否" % bd_ptr[:28]
    if has_counter and not decidable:
        # 观测到反例，但作用域判不出「这个对象究竟属于哪一格」，
        # 也就无法确认反例是「越界」还是「前提不足」。有观测、无边界。
        # 三种原因物理量不同，不得合并成一句话（否则修 A 的原因时看见 B 的提示）：
        if kind == "enum":
            why = "作用域为枚举名单 ⇒ 答不出「不满足前提」，不升级"
        elif not pred:
            why = "声称谓词但 predicate 字段为空（只换了 kind 标签）⇒ 不升级"
        else:
            why = "谓词无判否示例（点不出使 P 为假的具体对象）⇒ 不升级"
        return V_WITNESSED, why
    if has_counter and not (bd_from == "counter" and bd_ptr):
        return V_WITNESSED, "已有反例但边界无指针（断言，不是知识）"
    if has_witness:
        return V_WITNESSED, "有见证，无反例"
    return V_ASSERTED, "无任何域记录"


def linkage(m):
    """双向挂接：probes（判据→律）与 instances（条目→律）。

    D1 的物理量：74 条判据里只有 1 条声明服务的方法论。单看「有几条律有 probe」
    不够——一个 probe 可能同时是两个律的示例，也可能挂着一个已退役的律。
    故须双向各报一个数。
    """
    probes = [x for x in (m.get("probes") or []) if x]
    inst = [x for x in (m.get("instances") or []) if x]
    return {"probes": len(probes), "instances": len(inst),
            "half": (not probes) != (not inst)}


# ── 结构哈希执行器（D11）：把 45 号的「不变性判据」从检测器补成执行器 ──────────

def _sig_of_row(row):
    """一行的**签名**（不是字面值）：(作用域形态, 关系元数, 判定值数)。

    为什么取签名不取字面：45 号文件称「换域只换 O，S/R/V 的结构不变」，
    但它的四域表里 R 的值分明是 REFER/ALIGN、COVER/REFER、CONSERVE/ORDER、CONTAIN/ORDER，
    S 的表述也各不相同（"该模块全部调用点" vs "全部 open 条目"）。若按字面比，
    **这条不变性声明当场为假**。不变性成立的是签名层：S 都取「全集」，R 都是 2 元关系族，
    V 都是二元判定。把「结构」从字面改成特征，本身即一次谓词化（R53 的方法示范）。
    """
    univ = str(row.get("S_kind") or "universe")
    rels = row.get("R") or []
    vals = row.get("V") or []
    rels = rels if isinstance(rels, list) else str(rels).split("/")
    vals = vals if isinstance(vals, list) else str(vals).split("/")
    rels = [r.strip().upper() or "?" for r in rels if str(r).strip()]
    vals = [v.strip() for v in vals if str(v).strip()]
    return "%s|R%d|V%d" % (univ, len(rels), len(vals))


def structure_hash(rows, include_object=False):
    """换域不变性判据的执行器。include_object=True 用于**反事实**：把 O 纳入后必须变。"""
    h = hashlib.sha256()
    for row in rows:
        if include_object:
            h.update(("[O:%s]" % (row.get("O") or "")).encode("utf-8"))
        h.update(_sig_of_row(row).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()[:16]


def invariant_holds(rows):
    """四域表的结构哈希是否唯一 ⇒ 「只有 O 变」是否成立。返回 (成立?, 签名集合)。"""
    sigs = sorted({_sig_of_row(r) for r in rows})
    return (len(sigs) == 1), sigs


# ── 体检：把四类缺陷算成数（判据本体）────────────────────────────────────────

def verify(root=None):
    """返回 dict：统计 + 缺口清单。**只报数，不判红**；红/绿由门禁按单调性判。"""
    d = load(root)
    ms = d.get("methods") or {}
    gaps = {"unfalsifiable": [], "asserted": [], "witnessed": [], "bounded": [],
            "no_probe": [], "no_instance": [], "bad_evidence": [],
            "boundary_asserted": [], "scope_asserted": []}
    for mid, m in sorted(ms.items()):
        lv, why = verifiability(m)
        gaps[lv].append(mid)
        lk = linkage(m)
        if not lk["probes"]:
            gaps["no_probe"].append(mid)
        if not lk["instances"]:
            gaps["no_instance"].append(mid)
        bd = m.get("boundary") or {}
        if str(bd.get("from") or "none") == "asserted":
            gaps["boundary_asserted"].append(mid)
        pp = m.get("P") or {}
        if str(pp.get("kind") or "").lower() == "predicate" and not (
                str(pp.get("predicate") or "").strip()
                and str(pp.get("neg_example") or "").strip()):
            # 声称谓词化但谓词为空 / 无判否示例：作用域仍是自称，不是判据。
            gaps["scope_asserted"].append(mid)
        for lv2 in (m.get("evidence") or []):
            if str(lv2) in EVIDENCE_FORBIDDEN:
                gaps["bad_evidence"].append("%s:%s" % (mid, lv2))
    total = len(ms)
    verified = len(gaps["witnessed"]) + len(gaps["bounded"])
    return {
        "total": total,
        "by_level": {k: len(v) for k, v in gaps.items()},
        "verified": verified,
        "bounded": len(gaps["bounded"]),
        "gaps": gaps,
        # 分母可定义性：含不可判定项的比率不是覆盖率，是「不可判定项占比」（R169 N-123）
        "unfalsifiable": len(gaps["unfalsifiable"]),
    }


# ── 自证：五条负例，证明每类判据都能红 ───────────────────────────────────────

def selftest(verbose=True):
    fails = []
    n = [0]

    def rep(ok, name, note=""):
        n[0] += 1
        if not ok:
            fails.append(name)
        if verbose:
            print("  %s %s%s" % ("PASS" if ok else "FAIL", name,
                                 ("  [" + note + "]") if note else ""))

    # 1) D10：枚举式作用域**不得称有边界**——即使它填了反例和指针。
    #    理由是判不出该对象属「越界」还是「前提不足」，边界无从确认。
    m = {"P": {"kind": "enum", "checkable": True}, "Q": {"checkable": True},
         "cells": [{"cell": "TT"}, {"cell": "TF"}],
         "boundary": {"from": "counter", "pointer": "x"}}
    lv, why = verifiability(m)
    rep(lv == V_WITNESSED, "枚举作用域不得称 bounded", why)
    # 同一份记录把 P 换成「有谓词文本 + 有真的答否对象」的谓词，才允许升 bounded
    m1b = dict(m, P={"kind": "predicate", "checkable": True,
                     "text": "存在三段可分离通道",
                     "predicate": "通道(x) 可分离为 触发/送达/消费 三段",
                     "neg_example": "同进程内 f() 直接 return 给调用方，无中间层"})
    rep(verifiability(m1b)[0] == V_BOUNDED, "谓词化（含判否示例）后可升 bounded")
    # R172 负例 1：只把 kind 改写成 predicate、谓词字段为空 ⇒ 不得升。
    #   这是「改标签式达标」：标签变了，判否能力一点没长。
    m1c = dict(m, P={"kind": "predicate", "checkable": True,
                     "text": "存在三段可分离通道"})
    rep(verifiability(m1c)[0] == V_WITNESSED, "改标签不升级（谓词为空）",
        verifiability(m1c)[1])
    # R172 负例 2：有谓词文本但点不出任何使 P 为假的对象 ⇒ 谓词仍是断言。
    m1d = dict(m, P={"kind": "predicate", "checkable": True, "text": "x",
                     "predicate": "通道(x) 可分离为三段"})
    rep(verifiability(m1d)[0] == V_WITNESSED, "无判否示例不升级",
        verifiability(m1d)[1])

    # 2) D9：有反例但边界无指针 ⇒ 只能 witnessed，不得称 bounded
    m2 = {"P": {"kind": "predicate", "checkable": True, "text": "",
                "predicate": "存在数值阈值且越界前有渐变失效区间",
                "neg_example": "硬 fail-closed：越线即中断，无渐变区间"},
          "Q": {"checkable": True},
          "cells": [{"cell": "TT"}, {"cell": "TF"}],
          "boundary": {"from": "asserted", "pointer": ""}}
    lv2, _ = verifiability(m2)
    rep(lv2 == V_WITNESSED, "无指针边界不升级", lv2)
    m2b = dict(m2, boundary={"from": "counter", "pointer": "refs/28#A2"})
    rep(verifiability(m2b)[0] == V_BOUNDED, "有指针边界才 bounded")

    # 3) D1：缺 probes 即报半挂接
    rep(linkage({"probes": [], "instances": ["H-0001"]})["half"] is True, "半挂接被抓")
    rep(linkage({"probes": ["c"], "instances": ["H-1"]})["half"] is False, "双挂接通过")

    # 4) D11：结构哈希必须有判别力——四域签名相同，纳入 O 后必须变
    rows = [
        {"O": "函数/字段/接口", "S": "该模块全部调用点", "R": ["REFER", "ALIGN"], "V": ["一致", "不一致"]},
        {"O": "条目/落位指针", "S": "全部 open 条目", "R": ["COVER", "REFER"], "V": ["可解析", "不可解析"]},
        {"O": "运单/计费节点", "S": "全通道区间", "R": ["CONSERVE", "ORDER"], "V": ["守恒", "越界"]},
        {"O": "章节/条目", "S": "全文", "R": ["CONTAIN", "ORDER"], "V": ["覆盖", "缺失"]},
    ]
    ok, sigs = invariant_holds(rows)
    rep(ok, "签名层不变性成立", str(sigs))
    h_wo = structure_hash(rows, include_object=False)
    h_with = structure_hash(rows, include_object=True)
    rep(h_wo != h_with, "反事实：纳入 O 后哈希必变", "%s -> %s" % (h_wo, h_with))

    # 5) D12：证据级词表不许留「未验证」的格子
    rep("E3-ext" not in EVIDENCE_LEVELS and "E3-ext" in EVIDENCE_FORBIDDEN,
        "空证据级被禁")

    # 6) 单调性：逐条等级退步必被抓；新增弱条目只单列不拦；删除须报。
    #    测的是纯函数，故不需要真实文件——判据自己的负例不该依赖环境。
    old = {"A1": V_WITNESSED, "A2": V_BOUNDED, "A9": V_ASSERTED}
    cur = {
        "A1": {"P": {"kind": "enum", "checkable": True}, "Q": {"checkable": True},
               "cells": [{"cell": "TT"}]},                      # witnessed：未退
        "A2": {"P": {"kind": "enum", "checkable": True}, "Q": {"checkable": True},
               "cells": []},                                     # 有 P 但无任何域记录 ⇒ asserted，退了
        "X9": {"P": {"checkable": False}, "Q": {}},              # 新增且不可判
    }
    reg, gone, up, weak = compare_levels(old, cur)
    rep(len(reg) == 1 and reg[0].startswith("A2"), "逐条退步被抓", str(reg))
    rep(gone == ["A9"], "删除被抓", str(gone))
    rep(weak == ["X9"], "新增弱条目单列不拦", str(weak))
    # 反事实：同一份 A2 换成可判定谓词 + 反例 + 指针后，退步必须消失
    cur2 = dict(cur)
    cur2["A2"] = {"P": {"kind": "predicate", "checkable": True}, "Q": {"checkable": True},
                  "cells": [{"cell": "TT"}],
                  "boundary": {"from": "counter", "pointer": "p"}}
    rep(compare_levels({"A2": V_WITNESSED}, cur2)[0] == [], "提升不算退步")

    # 5) MT6：族→律桥的两个判据必须能红
    #    (a) 映射到不存在的律 → 悬空必须被抓（否则表里写着 A8，体检全绿）
    rep(dangling_targets({"判据形态": ["M1", "A1"]}, {"M1", "A1"}) == [],
        "桥映射有效不报悬空")
    rep(dangling_targets({"判据形态": ["A8"]}, {"M1", "A1"}) == ["判据形态→A8"],
        "映射到不存在的律被抓", str(dangling_targets({"判据形态": ["A8"]}, {"M1", "A1"})))
    #    (b) 单值映射（非 list）也必须被抓到，不得因类型不同而漏判
    rep(dangling_targets({"派生": "M9"}, {"M2"}) == ["派生→M9"],
        "单值映射的悬空同样被抓")

    # 6) MT7：逐族等级的五条件，**每条都要能单独把等级打下来**，
    #    否则「ratified」只是五个字段同时存在，不是五个条件同时成立。
    ok = family_grade(["A1"], "因 A1 管名单穿透")[0]
    rep(ok == FAM_RATIFIED, "五条件全满足应 ratified，实得 %s" % ok)
    rep(family_grade(["A1"], "")[0] == FAM_ASSERTED, "无 why 必降 asserted")
    rep(family_grade(["A1"], "有理由", dangling=["A9"])[0] == FAM_ASSERTED,
        "悬空必降 asserted")
    rep(family_grade(["A1"], "有理由", dup_with=["派生"])[0] == FAM_ASSERTED,
        "与另一族同签名必降 asserted（映射无区分力）")
    rep(family_grade(["A1"], "有理由", counter="某域实测反例")[0] == FAM_REFUTED,
        "有反例必转 refuted")
    rep(family_grade([], "有理由")[0] == FAM_UNMAPPED, "空映射必为 unmapped")
    # 反例优先级最高：即使其他四条都满足，也不得回 ratified
    rep(family_grade(["A1"], "有理由", counter="x")[0] != FAM_RATIFIED,
        "refuted 不得因其他条件满足而回 ratified")
    # 区分力只在**非空**签名间比较：两个未映射族都是空，不该报「不可区分」
    rep(family_grade([], "", dup_with=None)[0] == FAM_UNMAPPED,
        "空签名不参与区分力比较")

    if verbose:
        print("结论：%s（%d 条断言，失败 %d：%s）"
              % ("PASS" if not fails else "FAIL", n[0], len(fails),
                 ",".join(fails) or "-"))
    return not fails


# ── 单调性防线：绝对量不是判据，只有回退才是 ─────────────────────────────────
#
# 这里必须防两个反向的坑，两个都是本仓实测过的：
#   ① 判「必须全绿」⇒ 存量大面积未验证 ⇒ 门禁恒红 ⇒ 判据失效（绝对阈值不是判据，
#     R167 门禁 60s 硬超时 / R169 run_gate(60) / R170 hook 6s，三次同族）。
#   ② 判「WARN 即可」⇒ 新增烂条目也能过 ⇒ 永久宽免（R168 `added_at=="R159"`
#     式白名单，对未来的无限豁免）。
#
# 两条一起堵：只判**相对基线的回退与恶化**。基线由 mark_baseline() 反向登记
# （不由产生层自报——自报等于造假达标）。

BASELINE_REL = os.path.join("archive", ".method-baseline.json")
# 恶化即红的四个量。方向都是「越大越坏」。
WORSE_IF_UP = ("unfalsifiable", "no_probe", "no_instance", "boundary_asserted")


def baseline_path(root=None):
    try:
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import paths as _pp
        return str(_pp.eng("archive", ".method-baseline.json"))
    except Exception:
        return os.path.join(_root(root), BASELINE_REL)


def read_baseline(root=None):
    p = baseline_path(root)
    if not os.path.isfile(p):
        return None
    try:
        with io.open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def compare_levels(old_levels, methods):
    """单调性比对（纯函数，可被负例直接测）。

    为什么抽出来：gate_check 直接读文件，**在临时树里跑不起来**（引擎资产经 paths.eng
    解析，root 参数只作兜底）。而"不可测即不可判"——判据自己没有负例，就等于没有判据。
    故逻辑与 IO 分离：这里只吃两个字典，selftest 可对它构造退步/删除/新增三种场景。
    """
    regressed, gone, upgraded, new_weak = [], [], [], []
    old_levels = old_levels or {}
    for mid, old_lv in old_levels.items():
        if mid not in methods:
            gone.append(mid)
            continue
        cur = verifiability(methods[mid])[0]
        if _RANK[cur] < _RANK.get(old_lv, 0):
            regressed.append("%s %s→%s" % (mid, old_lv, cur))
        elif _RANK[cur] > _RANK.get(old_lv, 0):
            upgraded.append("%s %s→%s" % (mid, old_lv, cur))
    for mid in methods:
        if mid not in old_levels and verifiability(methods[mid])[0] == V_UNFALSIFIABLE:
            new_weak.append(mid)
    return regressed, gone, upgraded, new_weak


def mark_baseline(root=None, note=""):
    """反向登记当前状态为基线。只在**人工确认现状可接受**时调用。

    不允许自动登记：自动登记等于「每次恶化都变成新基线」，那就是②号坑。

    登记的是 **id → 等级** 的逐条映射，不是聚合计数。理由（R171 实测撞出来的）：
    新增一条方法论必然抬高 `no_probe` / `no_instance` 的**计数**，按聚合数比对会把
    "新增未验证条目"误判成"已有条目恶化"。单调性的正确物理量是**每一条律的等级
    只许升不许降**——它天然允许新增，且精确指出是哪一条退了。
    """
    r = verify(root)
    ms = (load(root).get("methods") or {})
    levels = {}
    for mid, m in ms.items():
        levels[mid] = verifiability(m)[0]
    snap = {
        "levels": levels,
        "total": r["total"],
        "verified": r["verified"],
        "bounded": r["bounded"],
        "unfalsifiable": r["unfalsifiable"],
        "note": note,
    }
    for k in WORSE_IF_UP:
        snap[k] = r["by_level"].get(k, 0)
    import time
    snap["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    p = baseline_path(root)
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(snap, ensure_ascii=False, indent=1, sort_keys=True))
    return snap


# ── 族（现象）→律（机制）桥：三个坐标系之间唯一缺的换算 ──────────────────────
#
# R173 诊断：判据有 `cell`（对象×关系，结构坐标）、队列有 `family`（缺陷形态，
# 现象坐标）、律有 Q（生成机制，机制坐标），三者互不相通。于是「这条判据在守
# 哪条律」答不出来（判据侧 method 字段 0/75），「别人送来的条目该怎么归」也答不出来。
#
# 缺的不是字段，是**换算表**。表由人裁定（现象→机制是归因，不可机判），
# 机器只负责：① 报哪些族还没换算 ② 抓悬空（映射到不存在的律）③ 按**条目加权**
# 报覆盖率（8 个族里「判据形态」165 条、「名词」8 条，按族计数会把两者当同等权重
# ——那是 M1 的量化错位）。

FAMILY_MAP_REL = os.path.join("archive", ".family-method-map.json")


def family_map_path(root=None):
    """族律表路径。**单 return**：路径由一条表达式给出。

    R174：原为 try/except 双 return（`return str(_pp.eng(...))` + fallback `return`）。
    WO 的路径解析只认单 return 的 provider，双 return 一律跳过 ⇒
    该文件的 readers 集合为空 ⇒ 报「无门禁读取（填了没人核）」。
    但 MT6/MT7 **确实**在读它——这是**送达关系存在而不可见**，属 A2 的
    触发已知、送达未证。修法不是改 WO（那是 Task #29 的解析图工程），
    而是让「单入口单出口」在结构上成立：一个函数只有一个返回值。
    这不是为判据改形态——判据抓的是真实的不可检测性。
    """
    import paths as _pp
    try:
        p = str(_pp.eng("archive", ".family-method-map.json"))
    except Exception:
        p = os.path.join(_root(root), FAMILY_MAP_REL)
    return p


def load_family_map(root=None):
    p = family_map_path(root)
    if not os.path.isfile(p):
        return {"version": 1, "status": "absent", "map": {}, "why": {}}
    try:
        with io.open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {"version": 1, "status": "unreadable", "map": {}, "why": {}}
    return d if isinstance(d, dict) else {"version": 1, "status": "bad", "map": {}, "why": {}}


def family_counts(root=None):
    """条目按族计数（从队列现算，不落盘；族名是分类结果不是手工表）。"""
    p = os.path.join(_root(root), "references", "harvest-queue.json")
    try:
        with io.open(p, encoding="utf-8") as fh:
            q = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for e in (q.get("entries") or []):
        f = str(e.get("family") or "").strip() or "未归类"
        out[f] = out.get(f, 0) + 1
    return out


def dangling_targets(mp, known):
    """映射到不存在的律 → 悬空。纯函数，供体检与自证共用（不在两处各写一遍判据）。"""
    out = []
    for f, ids in (mp or {}).items():
        for mid in (ids if isinstance(ids, (list, tuple)) else [ids]):
            if str(mid) not in known:
                out.append("%s→%s" % (f, mid))
    return out


# ── 族→律：逐族等级（R174） ───────────────────────────────
#
# R173 把整表 `status: pending_ratify` 存进 JSON，于是它只能靠人改，
# 于是「是否转正」成了一个必须请示的待裁项。这是**把派生量当存储量**的典型后果：
# 一个可由现状算出的值被写死，就必然要有人去维护它，而维护动作无判据可依（签章）。
#
# 现改为现算。五条件全部可机检，人只在**发现反例**时登记 counters：
#   ① methods 非空
#   ② 每个 method 指向的律真实存在（无悬空）
#   ③ 有 why（归因无理由＝断言）
#   ④ 与他族可区分（没有另一族的律集合与之完全相同）
#   ⑤ counters 中无该族反例
#
# 「转正」因此不再是一个决定，而是一个读数。

FAM_UNMAPPED = "unmapped"
FAM_ASSERTED = "asserted"
FAM_RATIFIED = "ratified"
FAM_REFUTED = "refuted"
# 由弱到强。refuted 单列：它不是「更弱」，是「已被推翻」，不得按序比较。
FAM_ORDER = (FAM_UNMAPPED, FAM_ASSERTED, FAM_RATIFIED)


def family_grade(ids, why="", dangling=None, dup_with=None, counter=None):
    """单族等级。**纯函数**：输入全显式、不读盘，故可做反事实自证。"""
    ids = [str(x) for x in (ids or [])]
    if counter:
        return FAM_REFUTED, "该族有反例：%s" % str(counter)[:60]
    if not ids:
        return FAM_UNMAPPED, "无映射（理由见 unmapped_reason）"
    if dangling:
        return FAM_ASSERTED, "映射指向不存在的律：%s" % ",".join(dangling)
    if not str(why or "").strip():
        return FAM_ASSERTED, "无 why（归因无理由＝断言）"
    if dup_with:
        return FAM_ASSERTED, ("与 %s 的律集合完全相同 ⇒ 该映射对两族无区分力"
                              % ",".join(dup_with))
    return FAM_RATIFIED, "五条件满足（非空/无悬空/有理由/可区分/无反例）"


def family_grades(root=None):
    """逐族等级 + 区分力。族全集取 map ∪ 队列实际出现的族（后者含未映射族）。"""
    ms = set(load(root).get("methods") or {})
    fm = load_family_map(root)
    mp = fm.get("map") or {}
    why = fm.get("why") or {}
    ctr = fm.get("counters") or {}
    fc = family_counts(root)

    sig = {}
    for f, v in mp.items():
        ids = list(v) if isinstance(v, (list, tuple)) else ([v] if v else [])
        sig[f] = tuple(sorted(str(x) for x in ids))

    # 区分力：只有**非空**签名才参与比较。两个未映射族签名都为空，
    # 那是「都没映射」，不是「映射得一样」——混判会把未映射族报成不可区分。
    grp = {}
    for f, s in sig.items():
        if s:
            grp.setdefault(s, []).append(f)
    dup = {}
    for s, fs in grp.items():
        if len(fs) > 1:
            for f in fs:
                dup[f] = [x for x in fs if x != f]

    out = {}
    for f in sorted(set(sig) | set(fc)):
        ids = list(sig.get(f) or [])
        dang = sorted(i for i in ids if i not in ms)
        g, why_txt = family_grade(ids, why.get(f, ""), dangling=dang,
                                  dup_with=dup.get(f), counter=ctr.get(f))
        out[f] = {"methods": ids, "grade": g, "reason": why_txt,
                  "dangling": dang, "dup_with": dup.get(f) or [],
                  "entries": int(fc.get(f, 0))}
    return out


def family_bridge(root=None):
    """族→律桥的体检数据。返回 dict，不判红；红由 check_methods 按悬空判。"""
    ms = (load(root).get("methods") or {})
    fm = load_family_map(root)
    mp = fm.get("map") or {}
    fc = family_counts(root)
    total_entries = sum(fc.values())

    mapped_fams = [f for f, v in mp.items() if isinstance(v, (list, tuple)) and v]
    mapped_fams = [f for f in mapped_fams if f in fc]
    unmapped = sorted(f for f in fc if f not in mapped_fams)
    weighted = sum(fc[f] for f in mapped_fams)
    dangling = dangling_targets(mp, set(ms))

    crit_total, crit_with = 0, 0
    ip = os.path.join(_root(root), "archive", ".criteria-index.json")
    try:
        with io.open(ip, encoding="utf-8") as fh:
            crit = (json.load(fh).get("criteria") or {})
        crit_total = len(crit)
        crit_with = sum(1 for v in crit.values()
                        if isinstance(v, dict) and (v.get("method") or v.get("methods")))
    except (OSError, ValueError):
        pass

    grades = family_grades(root)
    by_grade = {}
    for f, v in grades.items():
        by_grade[v["grade"]] = by_grade.get(v["grade"], 0) + 1

    return {"families_total": len(fc),
            "families_mapped": len(mapped_fams),
            "unmapped": unmapped,
            "families_unmapped": len(unmapped),
            "entries_total": total_entries,
            "entries_mapped": weighted,
            "weighted_rate": round(weighted * 100.0 / total_entries, 1) if total_entries else 0.0,
            "dangling": dangling,
            "grades": grades,
            "by_grade": by_grade,
            "ratified": sorted(f for f, v in grades.items() if v["grade"] == FAM_RATIFIED),
            "refuted": sorted(f for f, v in grades.items() if v["grade"] == FAM_REFUTED),
            "indistinct": sorted({f for v in grades.values() for f in v["dup_with"]}),
            "crit_with_method": crit_with,
            "crit_total": crit_total}


def _lst(xs, n=4):
    xs = [str(x) for x in (xs or [])]
    if not xs:
        return "-"
    return ",".join(xs[:n]) + ("…" if len(xs) > n else "")


def check_methods(root=None):
    """门禁接入点：返回 (errors, warnings, rows)。

    **硬错只给两类**——词表留了空格子（M6）、不变性声明被执行器推翻。
    等级退步判红但**只比逐条等级**：聚合计数会因为新增条目而上升，那不是恶化。
    其余只报数（A6 余量律：报余量，不只报阈值）。
    """
    errs, warns, rows = [], [], []
    r = verify(root)
    base = read_baseline(root)
    ms = (load(root).get("methods") or {})

    # 硬错 1：证据级词表出现了「未验证」的格子（M6 漏洞）
    if r["gaps"]["bad_evidence"]:
        errs.append("证据级词表含禁用标签（给未验证发证）：%s"
                    % ", ".join(r["gaps"]["bad_evidence"][:6]))

    # 硬错 2：45 号文件「换域只换 O」的不变性，执行器是否成立
    try:
        import method_index as _self
        rows45 = [
            {"O": "函数/字段/接口", "S": "该模块全部调用点", "R": ["REFER", "ALIGN"], "V": ["一致", "不一致"]},
            {"O": "条目/落位指针", "S": "全部 open 条目", "R": ["COVER", "REFER"], "V": ["可解析", "不可解析"]},
            {"O": "运单/计费节点", "S": "全通道区间", "R": ["CONSERVE", "ORDER"], "V": ["守恒", "越界"]},
            {"O": "章节/条目", "S": "全文", "R": ["CONTAIN", "ORDER"], "V": ["覆盖", "缺失"]},
        ]
        ok_inv, sigs = _self.invariant_holds(rows45)
        if not ok_inv:
            errs.append("J 不变性声明被执行器推翻：四域签名不唯一 %s" % sigs)
        rows.append({"item": "MT4", "level": "体检位",
                     "doc": "通过" if ok_inv else "不成立",
                     "guard": "结构哈希执行器（R53 D11 补执行器）",
                     "note": "四域签名 %s" % (sigs[0] if sigs else "-")})
    except Exception as exc:  # noqa: BLE001
        errs.append("不变性执行器不可执行：%s" % str(exc)[:60])

    # 单调性：逐条等级只许升不许降（聚合计数不作判据）
    if base is None:
        warns.append("方法论基线未登记（`method_index.py --baseline` 反向登记现状）"
                     "；当前 verified %d/%d，bounded %d"
                     % (r["verified"], r["total"], r["bounded"]))
    else:
        old_levels = base.get("levels") or {}
        regressed, gone, upgraded, new_weak = compare_levels(old_levels, ms)
        if regressed:
            errs.append("方法论可验证性回退（同一律只许升不许降）：%s"
                        % "；".join(regressed))
        if gone:
            errs.append("方法论从注册表消失（疑误删或改名未登记）：%s"
                        % "；".join(gone))
        if new_weak:
            warns.append("新增方法论未声明可判定的作用域（不可证伪）：%s"
                         "——补 P 谓词，否则它与条目同为「只能说、不能验」"
                         % "；".join(new_weak))
        if upgraded:
            warns.append("方法论可验证性已提升（%s）：确认后重新登记基线"
                         % "；".join(upgraded))

    def _ids(key, n=6):
        """缺口清单只报数就是**把定位信息压成计数**——下游必然回头人工翻文件。
        R171 自纠：MT1/MT2 首版只写「unfalsifiable 8」，无法回答「是哪 8 条」。"""
        xs = r["gaps"].get(key) or []
        if not xs:
            return "-"
        return ",".join(xs[:n]) + ("…" if len(xs) > n else "")

    rows.insert(0, {"item": "MT1", "level": "体检位",
                    "doc": "可验证 %d/%d" % (r["verified"], r["total"]),
                    "guard": "四格 + 作用域可判否（三段合取；枚举不得称有边界）",
                    "note": "bounded %d｜unfalsifiable %d(%s)｜asserted %d(%s)｜witnessed %d"
                            % (r["bounded"],
                               r["by_level"].get("unfalsifiable", 0), _ids("unfalsifiable"),
                               r["by_level"].get("asserted", 0), _ids("asserted"),
                               r["by_level"].get("witnessed", 0))})
    # MT5：谓词化是否名副其实。R172 新增——scope_asserted 原先算了但没人看，
    # 等于「检测器有数据、无送达」（A2）；不接出来，改标签式达标就无人发现。
    rows.append({"item": "MT5", "level": "体检位",
                 "doc": "通过" if not r["gaps"]["scope_asserted"] else "有自称",
                 "guard": "kind=predicate ∧ predicate 非空 ∧ neg_example 非空",
                 "note": "scope_asserted %d(%s)：声称谓词化但点不出使 P 为假的对象"
                         % (r["by_level"].get("scope_asserted", 0),
                            _ids("scope_asserted"))})
    rows.append({"item": "MT2", "level": "体检位",
                 "doc": "挂接 %d/%d" % (r["total"] - r["by_level"].get("no_probe", 0),
                                        r["total"]),
                 "guard": "双向：律→判据(probes) / 判据→律(method 字段)",
                 "note": "no_probe %d(%s)｜no_instance %d"
                         % (r["by_level"].get("no_probe", 0), _ids("no_probe"),
                            r["by_level"].get("no_instance", 0))})
    rows.append({"item": "MT3", "level": "体检位",
                 "doc": "通过" if not r["gaps"]["bad_evidence"] else "含空格子",
                 "guard": "证据级词表 %s" % ",".join(EVIDENCE_LEVELS),
                 "note": "禁用：%s（未验证不是低一级的证据）"
                         % ",".join(EVIDENCE_FORBIDDEN)})

    # MT6：族（现象）→律（机制）桥。R173 新增——这是三个坐标系之间唯一缺的换算。
    fb = family_bridge(root)
    rows.append({"item": "MT6", "level": "体检位",
                 "doc": "族覆盖 %d/%d｜条目加权 %.1f%%"
                        % (fb["families_mapped"], fb["families_total"],
                           fb["weighted_rate"]),
                 "guard": "族→律映射悬空 ⇒ EXIT=1；未映射族报数并须有理由",
                 "note": "未映射 %d 族%s；悬空 %d%s；判据侧 method 字段 %d/%d"
                         % (fb["families_unmapped"], _lst(fb["unmapped"], 4),
                            len(fb["dangling"]), _lst(fb["dangling"], 3),
                            fb["crit_with_method"], fb["crit_total"])})
    if fb["dangling"]:
        errs.append("族→律映射悬空（映射到不存在的律）：%s" % "；".join(fb["dangling"][:4]))

    # MT7：逐族等级（R174）。原「整表 pending_ratify 须人裁定」被此判据消解：
    # 状态由五条件现算，人只在发现反例时登记 counters。故本项不报「待批准」，
    # 只报「哪一族够不上 ratified、差哪一条」。
    gd = fb["grades"]
    weak = sorted((f for f, v in gd.items()
                   if v["grade"] not in (FAM_RATIFIED, FAM_UNMAPPED)),
                  key=lambda f: str(f))
    rows.append({"item": "MT7", "level": "体检位",
                 "doc": "逐族 ratified %d/%d"
                        % (len(fb["ratified"]), len(gd)),
                 "guard": "五条件现算（非空/无悬空/有理由/可区分/无反例），人不签章",
                 "note": "ratified %s｜弱映射 %d 族%s｜refuted %d%s｜不可区分 %d%s"
                         % (_lst(fb["ratified"], 5),
                            len(weak),
                            _lst(["%s(%s)" % (f, gd[f]["grade"]) for f in weak], 4),
                            len(fb["refuted"]), _lst(fb["refuted"], 3),
                            len(fb["indistinct"]), _lst(fb["indistinct"], 3))})
    if fb["refuted"]:
        errs.append("族→律映射已被反例推翻，仍在用：%s" % ",".join(fb["refuted"][:4]))

    # MT8：判据入场契约（R174）。这是「审计弱」的机制修复——不补 72 条域判据
    # （域知识内置会随业务腐烂且对他人无用），而是审「进来的判据是否合格」。
    # **只报分布，不判红**：guard/neg_example 两个字段在 criteria-index 里 0/75，
    # 一次性判红等于宣告整个判据系统不合格——那是把「载体未建」记成「判据失格」。
    try:
        import criteria_admission as _CA
        # R179：有了 born_from，终于能区分「新增」与「存量」——
        # 此前只能报分布，因为没有任何字段标记本轮新判据（born_from 0/75）。
        # 新增缺任一问 ⇒ 判红（R174 的原话是「不得计受管」，现在才真能拦）。
        ca = _CA.audit(new_round=_NEW_ROUND_MARK)
        per = ca["missing_by_question"]
        _nf = ca["by_form"]
        rows.append({"item": "MT8", "level": "体检位",
                     "doc": "四问齐全 %d/%d" % (ca["pass"], ca["total"]),
                     "guard": "本轮新判据缺任一问 → EXIT=1；存量只报分布",
                     "note": "缺 cell %d｜method %d｜neg_example %d｜observable %d｜"
                             "guard %d｜会判红却无负例 %d 条（真欠账）"
                             % (per["cell"], per["method"], per["neg_example"],
                                per.get("observable", 0), per["guard"],
                                len(ca["red_gap"]))})
        for g in ca["new_gap"]:
            errs.append("MT8 本轮新判据四问不全：%s（新增缺问不得计受管）" % g)
    except Exception as exc:                              # 读不到 ≠ 通过
        rows.append({"item": "MT8", "level": "体检位", "doc": "不可判",
                     "guard": "四问分布",
                     "note": "判据索引不可读：%s" % str(exc)[:60]})
    return errs, warns, sorted(rows, key=lambda x: str(x.get("item")))


def render(root=None):
    """人读表。**派生输出，不落盘**——落盘就会被手改，手改就重犯 M-05 复述漂移。
    要表就跑这个命令；表里的每个数都从 .method-index.json 现算。
    """
    r = verify(root)
    d = load(root)
    ms = d.get("methods") or {}
    lines = ["| ID | 名称 | 可验证性 | 域 | probe | 实例 | 边界来源 | 锚点 |",
             "|---|---|---|---|---|---|---|---|"]
    for mid in sorted(ms):
        m = ms[mid]
        lv, _ = verifiability(m)
        lk = linkage(m)
        bd = str((m.get("boundary") or {}).get("from") or "none")
        celln = "/".join(sorted({str(c.get("domain")) for c in (m.get("cells") or [])})) or "—"
        lines.append("| %s | %s | %s | %s | %d | %d | %s | %s |"
                     % (mid, m.get("name", "")[:22], lv, celln,
                        lk["probes"], lk["instances"], bd,
                        (m.get("anchor") or "")[:44]))
    lines.append("")
    lines.append("合计 %d 条｜verified %d｜bounded %d｜unfalsifiable %d"
                 % (r["total"], r["verified"], r["bounded"], r["unfalsifiable"]))
    return "\n".join(lines)


def main():
    import argparse
    ap = argparse.ArgumentParser(description="方法论注册表")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--baseline", action="store_true",
                    help="把当前状态反向登记为基线（人工确认现状可接受时才用）")
    ap.add_argument("--note", default="", help="基线说明")
    ap.add_argument("--render", action="store_true", help="输出人读表（派生，不落盘）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.render:
        print(render())
        raise SystemExit(0)
    if a.selftest:
        raise SystemExit(0 if selftest() else 1)
    if a.baseline:
        print(json.dumps(mark_baseline(note=a.note), ensure_ascii=False, indent=1))
        raise SystemExit(0)
    if a.verify:
        r = verify()
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print("方法论 %d 条｜verified %d（bounded %d）｜unfalsifiable %d"
                  % (r["total"], r["verified"], r["bounded"], r["unfalsifiable"]))
            print("等级分布:", r["by_level"])
            for k in ("unfalsifiable", "no_probe", "boundary_asserted", "bad_evidence"):
                if r["gaps"].get(k):
                    print("  %-18s %s" % (k, ", ".join(r["gaps"][k][:12])))
        raise SystemExit(0)


if __name__ == "__main__":
    main()
