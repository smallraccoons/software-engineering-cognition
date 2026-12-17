#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""元机制扫描器（R42）：把"发现缺失机制"从偶发顿悟变成可复算的定期扫描。

## 第一性辨析：认知机制 vs 认知机制的元机制

- **认知机制**（mechanism）＝解决某类问题的可迁移方法，载体是 mechanism-map 的
  MM-NN 族。它们回答"遇到 X 类问题用什么方法"（如 MM-17 补正覆盖）。
- **认知机制的元机制**（meta-mechanism）＝检测"体系里哪些实践认知还没长成
  可检索机制"。它不解决具体问题，它检测"解决过的问题有没有被沉淀"。

R38–R41 四轮，每次关键认知都靠人质疑才浮出（合法闭环匿名/缺兑现执行器/
假兑现/停在人判边界），没有任何扫描器事前报"这里有认知无机制承接"。根因：
机制生产（写执行器/判据）与机制登记（mechanism-map 检索承接）之间没有门禁。

## 与既有门禁的边界（不重复造轮子）
- XD 触发凭据管"造新东西前是否检索"；ML 管"判据是否归族"；xdomain --audit
  管"机制表五要素/真值召回率"。三者都不管**新实践认知是否被机制承接**这一 meta 层。

## 两条可复算判据

1. **匿名认知信号**：R38–R41 靠人顿悟发现的认知词（真值来自审视文档/memory），
   逐条实跑 xdomain 检索，mode∈{heuristic,none} 或 0 hit → WARN + 期望族在场标志。
2. **回测判别力**：断言扫描器能区分"已沉淀"(R38–R40)与"未沉淀"(R41)；若退化
   （该召回的召回不了 / 该报缺的报不出）→ ERROR，防止恒真/恒假摆设。

## 边界（诚实）
- 只做 MACHINE 级召回对账，不代判"某认知是否够格升格为机制"（那是 R2 人判）。
- "检索 0 命中" ≠ "机制不存在"：可能只是别名缺失，故报 WARN 不报 ERROR。
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import paths as _P
except Exception:  # pragma: no cover
    _P = None
try:
    import xdomain as _X
except Exception:  # pragma: no cover
    _X = None
try:
    import semantic_alignment as _SA
except Exception:  # pragma: no cover
    _SA = None

MM_REL = "archive/.mechanism-map.json"

# 历史顿悟真值：q 来自 R38–R41 审视文档/memory 的真实认知说法，非自拟。
# expect_any = "该认知应被哪个族承接"的人判基准；settled = 该轮是否已沉淀成族。
REPLAY_CASES = [
    {"q": "append-only 历史块缺陷怎么合法闭环 补正覆盖",
     "expect_any": ["MM-17"], "turn": "R38", "settled": True},
    {"q": "pending-rule 兑现 替换 批量建律 声明未执行",
     "expect_any": ["MM-10"], "turn": "R39", "settled": True},
    {"q": "假兑现 币种错配 落位降级 守恒对账",
     "expect_any": ["MM-14"], "turn": "R40", "settled": True},
    # R42：已补 MM-10 别名（收束未知/具象化未知/把未知变队列），该认知由既有族承接 → settled 翻正。
    {"q": "停在人判边界 收束未知 具象化把未知变队列",
     "expect_any": ["MM-10"], "turn": "R41", "settled": True,
     "settled_by": "R42 registry add_aliases→MM-10（声明未执行同构族）"},
]


def _resolve(rel, root=None):
    if _P:
        try:
            p = _P.get(rel)
            if p and Path(p).exists():
                return Path(p)
        except Exception:
            pass
    base = Path(root) if root else HERE.parent
    return base / rel


def _load_mm(root=None):
    return json.loads(_resolve(MM_REL, root).read_text(encoding="utf-8"))


def _skill_root(root=None):
    return str(_resolve(MM_REL, root).parent.parent)


def _family_present(fid, mm):
    """显式族 id/别名存在（用整词，不用单字噪声——xdomain R160 教训）。"""
    for e in mm.get("entries", []):
        if e.get("id") == fid:
            return True
        blob = " ".join([str(e.get("family") or "")] + [str(a) for a in (e.get("aliases") or [])])
        if fid in blob:
            return True
    return False


def _lookup(root, q):
    """调 xdomain.lookup；兼容不同签名。"""
    if not _X:
        return {"mode": "none", "hits": []}
    try:
        return _X.lookup(_skill_root(root), text=q)
    except TypeError:
        return _X.lookup(text=q, root=_skill_root(root))


def scan_anon_signals(root=None, cases=None, mm=None):
    """判据1：历史顿悟真值问法回测，0强命中→匿名认知（WARN + 候选族）。

    返回 (warnings, rows)。不硬判红——"没检索到"不等于"没做"，只报候选。
    """
    cases = cases or REPLAY_CASES
    mm = mm or _load_mm(root)
    warnings, rows = [], []
    for c in cases:
        expected_present = any(_family_present(f, mm) for f in c.get("expect_any", []))
        res = _lookup(root, c["q"])
        mode = res.get("mode", "none")
        hits = [h.get("id") for h in (res.get("hits") or [])]
        strong = mode in ("cell", "alias") and bool(hits)
        if not strong:
            warnings.append(
                "元机制·匿名认知[%s]「%s」检索=%s 0强命中；期望族在场=%s。"
                "该类实践认知靠别名召回不到——若反复出现，应补机制族/别名（meta 层缺口）"
                % (c["turn"], c["q"], mode, expected_present))
        rows.append({"turn": c["turn"], "q": c["q"], "mode": mode, "hits": hits,
                     "expected_present": expected_present, "settled_flag": c.get("settled")})
    return warnings, rows


def replay_discrimination(rows=None, root=None):
    """判据2：断言扫描器输出对已沉淀/未沉淀有区分度（防恒真/恒假摆设）。

    判据量不是"族在不在场"（通用族如 MM-10 永远在场，会把未沉淀误判为已沉淀），
    而是**扫描器实际召回结果**：settled 的强命中、unsettled 的弱命中，才算有判别力。
    """
    if rows is None:
        _warns, rows = scan_anon_signals(root=root)
    settled_total = sum(1 for r in rows if r.get("settled_flag"))
    unsettled_total = sum(1 for r in rows if not r.get("settled_flag"))
    settled_ok = unsettled_anon = 0
    for r in rows:
        strong = r.get("mode") in ("cell", "alias") and bool(r.get("hits"))
        if r.get("settled_flag") and strong:
            settled_ok += 1
        if not r.get("settled_flag") and not strong:
            unsettled_anon += 1
    # 判别力：已沉淀的必须全部能召回（防退化）；未沉淀的若有则须报缺，
    # 若无（全部已沉淀）则 vacuous true——"无未沉淀项"不是判别力退化。
    discriminative = (bool(rows) and settled_ok == settled_total
                      and unsettled_anon == unsettled_total)
    return {
        "settled_total": settled_total, "settled_recalled": settled_ok,
        "unsettled_total": unsettled_total, "unsettled_detected": unsettled_anon,
        "discriminative": discriminative,
    }


def check_meta_gap(root=None):
    """gate 同构入口：返回 (errors, warnings, matrix_rows, detail_rows)。

    R46 契约修复（矩阵行与证据明细行分列返回，同 redemption_integrity 理由）：
    recall 行与对齐审计行都是**证据明细**，不是覆盖矩阵行——此前它们被 gate
    主流程直接 extend 进矩阵，导致 print_matrix KeyError 与 JSON matrix 污染。
    判别力回测只用 recall 行：对齐明细行无 settled_flag/mode，混入会污染
    已沉淀/未沉淀计数（缺陷量＝计数被无关行稀释，与「扫描器退化」不同量纲）。
    """
    errors, warnings, matrix_rows, detail_rows = [], [], [], []
    mm = _load_mm(root)
    w, recall_rows = scan_anon_signals(root, mm=mm)
    warnings.extend(w)
    detail_rows.extend(recall_rows)
    # 判别力自检：若扫描器退化（该召回的召回不了），判红——防止恒真/恒假摆设
    disc = replay_discrimination(recall_rows)
    if not disc["discriminative"]:
        errors.append("元机制·判别力退化：已沉淀召回 %d/%d、未沉淀检出 %d/%d——"
                      "扫描器不再能区分沉淀状态，判据失效"
                      % (disc["settled_recalled"], disc["settled_total"],
                         disc["unsettled_detected"], disc["unsettled_total"]))
    if not detail_rows:
        detail_rows.append({"turn": "-", "kind": "clean", "detail": "无匿名认知信号"})
    # R43：元机制扩到「认知对齐器本身是否退化」——签名脱钩/判别力退化/证据不可复算
    # 均在本层判红；语义真伪仍不代判（只做可复算结构核验）。
    if _SA:
        try:
            ae, aw, ar = _SA.audit_alignment(root)
            errors.extend(x if x.startswith("认知对齐·") else "认知对齐·" + x for x in ae)
            warnings.extend(x if x.startswith("认知对齐·") else "认知对齐·" + x for x in aw)
            for item in ar:
                detail_rows.append(dict(item, turn="R43", kind="alignment"))
        except Exception as exc:  # 执行失败不得降级为通过（G6）
            errors.append("认知对齐·执行失败（fail-closed）：%s" % exc)
    matrix_rows.append({
        "item": "MG", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "匿名认知信号扫描/判别力回测/认知对齐审计（退化→EXIT=1）",
        "note": "证据明细 %d 条（走 evidence 出口，不入矩阵）" % len(detail_rows)})
    return errors, warnings, matrix_rows, detail_rows


def selftest(verbose=True):
    rep = []
    def ok(cond, name, extra=""):
        rep.append(bool(cond))
        if verbose:
            print(("  PASS " if cond else "  FAIL ") + name + (" | " + str(extra) if extra else ""))

    # 合成机制表：MM-17/MM-10/MM-14 在场（已沉淀），收束未知无族（未沉淀）
    mm = {"entries": [
        {"id": "MM-17", "family": "补正覆盖", "aliases": ["显式覆盖", "补正块"]},
        {"id": "MM-10", "family": "消费守卫", "aliases": ["声明未执行", "兑现"]},
        {"id": "MM-14", "family": "守恒对账", "aliases": ["守恒式", "差额为零"]},
    ]}
    ok(_family_present("MM-17", mm) and _family_present("MM-10", mm) and _family_present("MM-14", mm),
       "已沉淀族判别在场")
    ok(not _family_present("MM-99", mm), "不存在族不误判在场")
    # 判别力：注入合成扫描输出（3 settled 强命中 + 1 unsettled 弱命中）→ 有区分度
    synth = [{"turn": "R38", "settled_flag": True, "mode": "alias", "hits": ["MM-17"]},
             {"turn": "R39", "settled_flag": True, "mode": "alias", "hits": ["MM-10"]},
             {"turn": "R40", "settled_flag": True, "mode": "alias", "hits": ["MM-14"]},
             {"turn": "R41", "settled_flag": False, "mode": "heuristic", "hits": []}]
    d = replay_discrimination(rows=synth)
    ok(d["discriminative"], "判别力区分已/未沉淀", str(d))
    # 恒真摆设：全部强命中（连未沉淀也召回）→ 判别力退化
    allstrong = [dict(r) for r in synth]
    allstrong[3] = {"turn": "R41", "settled_flag": False, "mode": "alias", "hits": ["MM-07"]}
    ok(not replay_discrimination(rows=allstrong)["discriminative"], "恒真摆设判为退化")
    # 恒假摆设：全部弱命中（连已沉淀也召回不到）→ 判别力退化
    allweak = [dict(r) for r in synth]
    for i in range(3):
        allweak[i] = {"turn": synth[i]["turn"], "settled_flag": True, "mode": "heuristic", "hits": []}
    ok(not replay_discrimination(rows=allweak)["discriminative"], "恒假摆设判为退化")
    ok(len(REPLAY_CASES) >= 4 and all(c.get("turn") and "settled" in c for c in REPLAY_CASES),
       "真值集4条带轮次+沉淀标志")
    # 匿名扫描在无 xdomain 时不崩：注入空 _X
    global _X
    saved = _X
    _X = None
    try:
        w, r = scan_anon_signals(mm=mm)
        ok(len(r) == len(REPLAY_CASES) and all(x["mode"] == "none" for x in r),
           "无检索器时降级为none不崩", str(len(r)))
    finally:
        _X = saved
    passed = sum(rep)
    if verbose:
        print("META-GAP selftest %d/%d" % (passed, len(rep)))
    return passed == len(rep)


def main(argv=None):
    ap = argparse.ArgumentParser(description="元机制扫描器：匿名认知/判别力回测")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--audit", action="store_true", help="对真实状态扫描")
    ap.add_argument("--replay", action="store_true", help="回测判别力")
    ap.add_argument("--json", default=None)
    ns = ap.parse_args(argv)
    if ns.selftest:
        return 0 if selftest() else 1
    if ns.replay:
        data = replay_discrimination()
    else:
        e, w, matrix, detail = check_meta_gap()
        data = {"ok": not e, "errors": e, "warnings": w,
                "matrix": matrix, "rows": detail}
    if ns.json:
        Path(ns.json).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False)[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
