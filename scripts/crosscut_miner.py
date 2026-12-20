#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""crosscut_miner · 横跨母题挖掘器：点→线→面的跃迁节点寻找（R326 前半 / R329 面跃迁）。

## 第一性：为什么要"主动挖掘"，而不只是"被动校验"

say_do_alignment 是本轮人工发现的横跨元机制——它校验 say↔do 是否对账，
但**谁发现了"say↔do 散在四个判据里"这件事**？是人的 grep，不是机制。
用户指出：真正想要的是能**主动挖掘这类横跨缺陷**的机制——把零散认知做消融和串联，
认知关系由点成线（R326），并由多条线交汇成**面**（R329 用户"我想见证跃迁"）。

- 点 = 单条判据；线 = 同一对账方向、跨 ≥2 族、support≥2 的判据簇（横跨母题碎片）；
  面 = ≥2 条不同方向的线在**共享判据成员**上交汇（同一判据同时承载多个横跨母题）。
- 缺陷量 = 同一对账母题散落在 N 个各自通过的判据里，没有横跨元机制（线缺）；
  或多条线已在共享判据上交汇，却没有面级元机制统一刻画（面缺）。点/线各自全绿，
  面不存在——cognition_graph 的边只从已有 landing_map 派生，发现不了这种交汇。
- 判据量 = 从 criteria-index 全量派生的**多方向签名**聚类 × 跨族性 × 覆盖判定（线）
  × 线间共享成员交汇 × 面覆盖判定（面）。

## R329 面跃迁：从单一方向轴到多方向轴（射程修复，非实例补丁）

旧版 `direction_signature` 硬编码只产 `("say","do")` 一个签名——**判据射程缺陷**：
其他横跨母题（在场↔消费、源↔派生、暴露↔处置、射程↔覆盖、约束↔豁免）全在射程外，
故无论语料如何丰富永远只挖出 1 条线，面无从谈起。修复＝把方向轴从 1 扩到 6（DIRECTION_AXES），
每条判据可对多个轴签名；面从多轴簇的共享成员机械派生——不是手写"哪些判据属于哪个面"。

## 为什么这不是"词表实例集"（用户明确反对的失败形态）

方向轴词族是**对账方向这个抽象维度**的保守代理（同 docnum 的 ASSERT 词表思路），
不是判据名实例集：判定靠结构（跨族/support/线间共享成员/scope 交叉覆盖），不依赖具体判据名。
曾补"判据"入 do 词族使发现数 12→31（恒真退化）已回退；本次扩轴用 A侧 AND B侧 对偶约束，
实测每轴命中 2–10 条（非恒真），且面必须建立在**已收敛的跨族线**之上。词表只发现候选，
漏报只少报候选，不误判覆盖。

## 判据（可失败，非恒真）
  CM1 方向签名可复算（多轴从 criteria-index 全量派生，不是硬编码判据列表）
  CM2 簇必跨族且 support≥2（单点/同族不成"线"）
  CM3 覆盖判定须 scope 交叉真对账（某判据 scope 同时含簇内≥2成员产出物）
  CM4 已知案例自证：say↔do 四碎片簇须被挖出且判 covered（否则挖掘器退化）
  CM5 gap 簇/面须回流 active_cognition_loop（有 triggers 声明且生成候选）
  CM6 面须 ≥2 条不同轴的线在共享成员上交汇（单线/无共享不成面）
  CM7 面覆盖判定须跨轴真对账（某判据 scope 同时含≥2条不同轴线的成员产出物）

## 边界
  · 语义真伪属 META/MANUAL：挖掘器只报"方向同构的线/共享成员交汇的面"，不替人裁定同母题。
  · 只报候选，不自动造族/改判据（创作裁定留人，X19/X20 边界）。
  · 方向轴命中是保守代理：报"疑似横跨线/面"，不冒充"确认同母题"。
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.crosscut-mining.json"
IDX_REL = "archive/.criteria-index.json"
MAP_REL = "archive/.mechanism-map.json"
ACL_REL = "archive/.active-cognition-loop.json"

# 对账方向词族：say 侧（陈述/声称/计划/登记） × do 侧（实测/执行/回源/落地）。
SAY_FAMILIES = {
    "声明": ("声明", "声称", "宣称", "断言", "口径", "断言"),
    "计划": ("计划", "规划", "提议", "预案"),
    "登记": ("登记", "记录", "台账", "声明载体"),
    "引用": ("引用", "引用冒充", "名", "规格"),
}
DO_FAMILIES = {
    "执行": ("执行", "真跑", "receipt", "收据"),
    "实测": ("实测", "实证", "复算", "实测级"),
    "回源": ("回源", "真对账", "落地", "可复算", "回流", "闭环"),
    "实现": ("实现", "行为", "实现体"),
}

# R329 多方向轴：每条轴 = (A侧词, B侧词)，判据须同句命中两侧才签名（AND，防恒真）。
# say_do 沿用旧词族（保已知案例自证不退化），其余轴为新增射程。
DIRECTION_AXES = {
    "say_do": (
        tuple(w for ws in SAY_FAMILIES.values() for w in ws),
        tuple(w for ws in DO_FAMILIES.values() for w in ws),
    ),
    "presence_consume": (
        ("在场", "载体", "落盘", "存在"),
        ("消费", "守卫", "援引", "读取", "门禁"),
    ),
    "source_derived": (
        ("源", "权威", "真源", "上游"),
        ("派生", "副本", "投影", "复制", "同步", "镜像"),
    ),
    "trigger_dispose": (
        ("WARN", "暴露", "告警", "报数", "登记"),
        ("处置", "消除", "出口", "收束", "解决"),
    ),
    "scope_cover": (
        ("射程", "域", "全集", "范围"),
        ("覆盖", "抽样", "单点", "完备"),
    ),
    "constrain_free": (
        ("禁", "拒", "判红", "硬", "失败"),
        ("豁免", "降级", "宽", "允许", "软"),
    ),
}


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def direction_signature(desc):
    """旧接口：say-do 方向签名（保留供已知案例自证与 selftest）。"""
    if not desc:
        return None
    say_fams = sorted(f for f, ws in SAY_FAMILIES.items() if any(w in desc for w in ws))
    do_fams = sorted(f for f, ws in DO_FAMILIES.items() if any(w in desc for w in ws))
    if not say_fams or not do_fams:
        return None
    return (("say", "do"),)


def axis_signatures(desc):
    """R329：返回命中的方向轴名列表（A侧 AND B侧 对偶约束）。"""
    if not desc:
        return []
    out = []
    for axis, (a_words, b_words) in DIRECTION_AXES.items():
        if any(w in desc for w in a_words) and any(w in desc for w in b_words):
            out.append(axis)
    return out


def criteria_families():
    """判据名 → MM 族 id（无族返回 None）。"""
    fam = _load(MAP_REL, {})
    out = {}
    for e in fam.get("entries") or []:
        for m in e.get("members") or []:
            out[m] = e.get("id")
    return out


def scope_outputs(criterion, idx):
    """判据 scope 里引用的产出物路径集合（archive/*.json / scripts/*.py）。"""
    c = (idx.get("criteria") or {}).get(criterion) or {}
    scope = str(c.get("scope") or "")
    return set(re.findall(r"(?:archive|scripts)/[\w.\-/]+\.(?:json|py|md)", scope))


def _covering(names, idx):
    """某判据 scope 交叉覆盖簇内 ≥2 成员产出物 → covering 列表。"""
    crit = idx.get("criteria") or {}
    covering = []
    for cand, c in crit.items():
        so = scope_outputs(cand, idx)
        covered = []
        for mname in names:
            if cand == mname:
                continue  # 自己不算覆盖自己（防自证恒真）
            if so & scope_outputs(mname, idx):
                covered.append(mname)
        if len(covered) >= 2:
            covering.append({"criterion": cand, "covers": covered})
    return covering


def build(root=None):
    idx = _load(IDX_REL, {})
    crit = idx.get("criteria") or {}
    fam_of = criteria_families()

    # A 发现层：全量判据 × 多方向轴抽签名（可复算）
    discovered = []
    for name, c in crit.items():
        desc = c.get("desc") or ""
        for axis in axis_signatures(desc):
            discovered.append({"criterion": name, "axis": axis,
                               "signature": [axis], "family": fam_of.get(name)})

    # B 收敛层：按轴成簇；跨族≥2 且 support≥2 才算"横跨线"
    by_axis = {}
    for d in discovered:
        by_axis.setdefault(d["axis"], []).append(d)
    axis_clusters = []
    for axis, members in by_axis.items():
        fams = {m["family"] for m in members if m["family"]}
        names = sorted({m["criterion"] for m in members})
        if len(fams) < 2 or len(names) < 2:
            continue  # 单点/同族不成线
        covering = _covering(names, idx)
        axis_clusters.append({
            "axis": axis, "signature": [[axis]], "members": names,
            "families": sorted(fams), "support": len(names), "crosscut": True,
            "covered": bool(covering), "covered_by": covering,
            "status": "covered" if covering else "gap",
        })
    axis_clusters.sort(key=lambda x: (-x["support"], x["axis"]))
    # 兼容旧字段：clusters 仍为 say_do 主簇（已知案例 CM4 依赖）
    clusters = [c for c in axis_clusters if c["axis"] == "say_do"]

    # C 面层：≥2 条不同轴的线在共享成员判据上交汇（点→线→面的"面"）
    surfaces = []
    for c1, c2 in itertools.combinations(axis_clusters, 2):
        shared = sorted(set(c1["members"]) & set(c2["members"]))
        if len(shared) < 1:
            continue  # 无共享成员 = 两条平行线，不成面
        axes = sorted({c1["axis"], c2["axis"]})
        union_members = sorted(set(c1["members"]) | set(c2["members"]))
        fams = sorted(set(c1["families"]) | set(c2["families"]))
        # 面覆盖判定（CM7）：某判据 scope 同时含 ≥2 条不同轴线的成员产出物
        crit = idx.get("criteria") or {}
        face_covering = []
        for cand, cc in crit.items():
            so = scope_outputs(cand, idx)
            hit_axes = set()
            for ax in axes:
                ax_members = next(x["members"] for x in (c1, c2) if x["axis"] == ax)
                if any(so & scope_outputs(mm, idx) for mm in ax_members if mm != cand):
                    hit_axes.add(ax)
            if len(hit_axes) >= 2:
                face_covering.append({"criterion": cand, "axes": sorted(hit_axes)})
        surfaces.append({
            "axes": axes, "shared_members": shared, "members": union_members,
            "families": fams, "line_support": [c1["support"], c2["support"]],
            "crosscut": True,
            "covered": bool(face_covering), "covered_by": face_covering,
            "status": "covered" if face_covering else "gap",
        })
    surfaces.sort(key=lambda x: (-len(x["members"]), x["axes"]))

    # D 回流：gap 线 + gap 面都作跃迁节点候选
    leaps = []
    for c in axis_clusters:
        if c["status"] == "gap":
            leaps.append({"kind": "line", "axis": c["axis"],
                          "signature": c["signature"], "support": c["support"],
                          "members": c["members"], "families": c["families"],
                          "why": "横跨线无元机制覆盖——点成线的跃迁节点候选"})
    for s in surfaces:
        if s["status"] == "gap":
            leaps.append({"kind": "surface", "axes": s["axes"],
                          "signature": [[a] for a in s["axes"]],
                          "support": len(s["shared_members"]),
                          "shared_members": s["shared_members"],
                          "members": s["members"], "families": s["families"],
                          "why": "多线在共享判据上交汇却无面级元机制——线成面的跃迁节点候选"})

    # CM4 已知案例自证：say-do 簇被挖出且 covered by say_do_alignment
    known_ok = any(
        c["axis"] == "say_do" and c["covered"]
        and any("say_do_alignment" in (by.get("criterion") or "")
                for by in c.get("covered_by", []))
        for c in axis_clusters
    )
    return {
        "schema": 2, "role": "derived",
        "why": "R329 点→线→面：多方向轴全量发现→跨族成线→线间共享成员交汇成面→覆盖判定→跃迁候选",
        "protocol": {
            "sop": [
                {"step": "X1", "meaning": "发现：全量判据抽多方向轴对偶签名（A侧 AND B侧）"},
                {"step": "X2", "meaning": "收敛：同轴跨≥2族且support≥2 成横跨线"},
                {"step": "X3", "meaning": "判定：scope交叉覆盖≥2成员→线covered/gap"},
                {"step": "X4", "meaning": "交汇：≥2不同轴线共享判据成员→面；跨轴覆盖→面covered/gap"},
                {"step": "X5", "meaning": "回流：gap线/面作跃迁节点候选进active_cognition_loop MINE"},
            ],
            "meta": ["方向轴是对账方向维度的保守代理、非判据名实例集",
                     "面须建立在已收敛的跨族线之上（单线平行线不成面）",
                     "只报候选不自动造族/改判据（创作裁定留人）",
                     "语义真伪属META/MANUAL"],
            "direction_axes": sorted(DIRECTION_AXES),
            "boundary": "报疑似横跨线/面，不冒充确认同母题；漏报只少报候选不误判覆盖",
        },
        "discovered": discovered,
        "clusters": clusters,            # 兼容：say_do 主簇
        "axis_clusters": axis_clusters,  # R329：全部线的簇
        "surfaces": surfaces,            # R329：面（线间交汇）
        "leap_candidates": leaps,
        "known_case_covered": known_ok,
        "src_hash": _src_hash(root),
    }


def _src_hash(root=None):
    import hashlib
    h = hashlib.sha256()
    # R330 循环破除：ACL_REL 从 src_hash 去掉——crosscut 并不消费 ACL 内容
    # （只在旧 src_hash 里引用它），而 ACL 每轮 execute 追加收据必变，整文件入
    # hash 与 acl_refresh.after 含 crosscut_refresh 构成伪循环（同 R320 AL 先例）。
    for rel in (IDX_REL, MAP_REL):
        p = _eng(rel)
        h.update(rel.encode("utf-8"))
        try:
            h.update(p.read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def validate(plan):
    errors, warnings = [], []
    proto = plan.get("protocol") or {}
    if len(proto.get("sop") or []) < 5:
        errors.append("横跨挖掘 SOP 不足五步（X1–X5 缺步，面跃迁未落地）")
    if len(proto.get("meta") or []) < 4:
        errors.append("挖掘元判据不足四条（防词表实例集/面须建在线上/创作留人/语义边界）")
    if len(proto.get("direction_axes") or []) < 2:
        errors.append("方向轴 <2（射程缺陷：只扫单一母题，面无从谈起）")
    for c in plan.get("axis_clusters") or []:
        if not c.get("crosscut"):
            errors.append("线 %s 未标横跨即入册" % str(c.get("axis")))
        if len(c.get("families") or []) < 2 or c.get("support", 0) < 2:
            errors.append("线 %s 跨族/support 不足却判横跨（收敛失效）" % str(c.get("axis")))
        if c.get("status") == "covered" and not c.get("covered_by"):
            errors.append("线 %s 判 covered 却无 scope 交叉真对账" % str(c.get("axis")))
    for s in plan.get("surfaces") or []:
        axes = s.get("axes") or []
        if len(axes) < 2 or len(set(axes)) < 2:
            errors.append("面 %s 非≥2不同轴交汇（单线/同线重复不成面）" % str(axes))
        if not s.get("shared_members"):
            errors.append("面 %s 无共享成员（平行线冒充面）" % str(axes))
        if s.get("status") == "covered" and not s.get("covered_by"):
            errors.append("面 %s 判 covered 却无跨轴真对账" % str(axes))
    # CM4 已知案例自证
    if not plan.get("known_case_covered"):
        errors.append("已知案例自证失败：say-do 横跨线未被挖出或未判覆盖（挖掘器退化）")
    # CM5 gap 须回流
    if any(c.get("status") == "gap" for c in (plan.get("axis_clusters") or [])) \
            or any(s.get("status") == "gap" for s in (plan.get("surfaces") or [])):
        if not plan.get("leap_candidates"):
            errors.append("存在 gap 线/面却无跃迁节点候选（回流断链）")
    if plan.get("src_hash") != _src_hash():
        warnings.append("横跨挖掘清单 src_hash 与现行源不等（须 --write 重挖）")
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    # 正例：say×do 方向签名可抽
    rep(bool(direction_signature("执行层收据×执行回流，防产计划不执行")),
        "正例 say-do 方向签名可抽")
    # 负例：无对偶词不签名
    rep(direction_signature("集合的并交差与基数运算") is None, "负例 无对偶词不签名")
    # 负例：只有 say 侧不签名
    rep(direction_signature("声明了一个新判据") is None, "负例 单侧词不签名")
    # R329 正例：多轴命中（在场×消费）
    rep("presence_consume" in axis_signatures("声明载体在场，消费守卫须落盘"),
        "正例 多轴 presence_consume 命中")
    # R329 负例：只有 A 侧不构成对偶轴
    rep("source_derived" not in axis_signatures("源与权威源登记"),
        "负例 单侧轴不签名（A侧 AND B侧）")
    # 正例：scope 交叉覆盖判定
    idx = {"criteria": {
        "A": {"scope": "archive/.a.json × scripts/a.py"},
        "B": {"scope": "archive/.b.json × scripts/b.py"},
        "M": {"scope": "archive/.a.json × archive/.b.json × scripts/m.py"},
    }}
    rep(bool(_covering(["A", "B"], idx)), "正例 scope 交叉覆盖真对账")
    # 负例：收敛失效——同族单点不成簇
    plan = {"protocol": {"sop": [{"step": s} for s in ("X1", "X2", "X3", "X4", "X5")],
                         "meta": ["a", "b", "c", "d"], "direction_axes": ["say_do", "source_derived"]},
            "axis_clusters": [{"axis": "say_do", "crosscut": True,
                               "families": ["MM-1"], "support": 1, "status": "gap"}],
            "surfaces": [], "leap_candidates": [], "known_case_covered": True, "src_hash": _src_hash()}
    rep(any("收敛失效" in e for e in validate(plan)[0]), "负例 同族单点线被抓")
    # 负例：covered 无真对账
    p2 = json.loads(json.dumps(plan)); p2["axis_clusters"] = [
        {"axis": "say_do", "crosscut": True, "families": ["MM-1", "MM-2"],
         "support": 2, "status": "covered", "covered_by": []}]
    rep(any("scope 交叉真对账" in e for e in validate(p2)[0]), "负例 covered无对账被抓")
    # 负例：已知案例退化
    p3 = json.loads(json.dumps(plan)); p3["known_case_covered"] = False
    rep(any("已知案例" in e for e in validate(p3)[0]), "负例 已知案例退化被抓")
    # 负例：gap 无回流
    p4 = json.loads(json.dumps(plan)); p4["axis_clusters"] = [
        {"axis": "say_do", "crosscut": True, "families": ["MM-1", "MM-2"],
         "support": 2, "status": "gap", "covered_by": []}]
    rep(any("回流断链" in e for e in validate(p4)[0]), "负例 gap无回流被抓")
    # 负例：SOP 缺步
    p5 = json.loads(json.dumps(plan)); p5["protocol"]["sop"] = p5["protocol"]["sop"][:2]
    rep(any("SOP 不足" in e for e in validate(p5)[0]), "负例 SOP缺步被抓")
    # R329 负例：单线不成面
    p6 = json.loads(json.dumps(plan)); p6["surfaces"] = [
        {"axes": ["say_do"], "shared_members": ["X"], "status": "gap", "covered_by": []}]
    rep(any("非≥2不同轴" in e for e in validate(p6)[0]), "负例 单线冒充面被抓")
    # R329 负例：平行线无共享成员不成面
    p7 = json.loads(json.dumps(plan)); p7["surfaces"] = [
        {"axes": ["say_do", "source_derived"], "shared_members": [], "status": "gap", "covered_by": []}]
    rep(any("平行线冒充面" in e for e in validate(p7)[0]), "负例 平行线冒充面被抓")
    # R329 负例：面 covered 无跨轴真对账
    p8 = json.loads(json.dumps(plan)); p8["surfaces"] = [
        {"axes": ["say_do", "source_derived"], "shared_members": ["X"],
         "status": "covered", "covered_by": []}]
    rep(any("跨轴真对账" in e for e in validate(p8)[0]), "负例 面covered无对账被抓")
    # R329 负例：方向轴 <2（射程缺陷）
    p9 = json.loads(json.dumps(plan)); p9["protocol"]["direction_axes"] = ["say_do"]
    rep(any("方向轴 <2" in e for e in validate(p9)[0]), "负例 单轴射程缺陷被抓")
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = _load(OUT_REL, None)
    except Exception:
        cur = None
    if cur is None:
        warnings.append("横跨挖掘清单未生成：须 python scripts/crosscut_miner.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("横跨挖掘自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("横跨挖掘判别力退化：负例未被抓出")
    rows.append({"item": "CM", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（同族单点/无共享成员面/covered无对账/已知案例退化/gap无回流/单轴射程）；src_hash陈旧 WARN",
                 "note": "轴 %d / 线 %d（covered %d gap %d）/ 面 %d（covered %d gap %d）；已知say-do覆盖=%s"
                         % (len((cur.get("protocol") or {}).get("direction_axes") or []),
                            len(cur.get("axis_clusters") or []),
                            sum(1 for c in cur.get("axis_clusters") or [] if c.get("status") == "covered"),
                            sum(1 for c in cur.get("axis_clusters") or [] if c.get("status") == "gap"),
                            len(cur.get("surfaces") or []),
                            sum(1 for s in cur.get("surfaces") or [] if s.get("status") == "covered"),
                            sum(1 for s in cur.get("surfaces") or [] if s.get("status") == "gap"),
                            cur.get("known_case_covered"))})
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = build(a.root)
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        e, w = validate(d)
        print("横跨挖掘：轴 %d / 判据命中 %d / 线 %d / 面 %d / 跃迁候选 %d；err=%d warn=%d；已知say-do覆盖=%s"
              % (len(d["protocol"]["direction_axes"]), len(d["discovered"]),
                 len(d["axis_clusters"]), len(d["surfaces"]), len(d["leap_candidates"]),
                 len(e), len(w), d["known_case_covered"]))
        for c in d["axis_clusters"]:
            print("  [线 %-7s] support=%d fams=%s axis=%s"
                  % (c["status"], c["support"], ",".join(c["families"]), c["axis"]))
        for s in d["surfaces"]:
            print("  [面 %-7s] 轴=%s 共享=%s 成员=%d covered_by=%s"
                  % (s["status"], "+".join(s["axes"]), ",".join(s["shared_members"]),
                     len(s["members"]), len(s["covered_by"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
