#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把既有方法论抽进注册表（R171 一次性迁移 + 可重复执行）。

原则：**只填有文本依据的字段，其余留空。**
留空不是偷懒，是 D1/D7/D9 的真实状态——注册表的价值恰恰在于把「哪条律没有
跨域证据、没有反例、没挂任何判据」算成可数的数，而不是靠人回忆。

抽取来源：
  · references/28-通用认知律.md   A1/A2/A3/A6/A7（五字段齐全）
  · SKILL.md                     M1–M7 / M-05（只有「域映射」，无作用域、无失效条件
                                 ⇒ 会被判 unfalsifiable，这本身是缺陷）
  · references/45-最小问题基J…    J（坐标系，唯一跨域的物件）

`cells` 只登记正文里**实际写出的**域实证（E2＝本域、E3＝第二域）；正文没写的
一律不填——不推断、不补全。
"""
from __future__ import annotations

import io
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import method_index as MI  # noqa: E402


def _read(rel):
    try:
        with io.open(os.path.join(os.path.dirname(_HERE), rel), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _field(block, label):
    """取 `**label**：xxx` 的正文（到行尾）。"""
    m = re.search(r"\*\*" + label + r"\*\*[：:]\s*(.+)", block)
    return m.group(1).strip() if m else ""


def _para(block, label):
    """取 `**label**：` 起的整段（到空行或下一个 `**…**：` 为止），折叠为一行。

    R172：谓词与判否示例都要能带说明（"三问/举例"），单行 `_field` 截不住；
    而只截第一行会让谓词变成半句 ⇒ 判据层拿到的是残句却当全文用。
    """
    m = re.search(r"\*\*" + label + r"\*\*[：:][ \t]*(.+?)"
                  r"(?=\n[ \t]*\n|\n\*\*[^*\n]+\*\*[：:]|\Z)", block, re.S)
    if not m:
        return ""
    return re.sub(r"\s*\n\s*", " ", m.group(1)).strip()


_COUNTER_RE = re.compile(r"\*\*反例\s*[（(]\s*TF\s*[）)]\*\*[：:]\s*([A-Za-z]+)\s*[｜|]\s*(.+)")


def _counter(block, anchor):
    """解析 `**反例（TF）**：<域> ｜ <对象与理由>`。

    反例必须由正文声明、由本函数搬进注册表，**不许直接手改 .method-index.json**：
    注册表是派生件（R53 派生与创作显式分离），手改等于绕过生成层，
    下一轮重新迁移即丢。返回 (cell, boundary) 或 (None, None)。
    """
    m = _COUNTER_RE.search(block)
    if not m:
        return None, None
    dom, desc = m.group(1).strip(), m.group(2).strip()
    if not desc:
        return None, None
    cell = {"domain": dom, "cell": MI.CELL_COUNTER, "pointer": desc[:120]}
    # 边界指针指向**律所在小节**：反例写在该节正文里，指针可回查原文。
    return cell, {"from": "counter", "pointer": anchor}


def _split_blocks(text, head_re):
    out = []
    for part in re.split(r"\n(?=" + head_re + ")", text):
        if re.match(head_re, part):
            out.append(part)
    return out


def parse_laws():
    """references/28：A 律，五字段齐全。"""
    text = _read("references/28-通用认知律.md")
    out = {}
    for blk in _split_blocks(text, r"## [A-Z][A-Za-z0-9.\-]* · "):
        head = blk.split("\n")[0].strip()
        m = re.match(r"## ([A-Z][A-Za-z0-9.\-]*) · (.+?)(?:（.*)?$", head)
        if not m:
            continue
        mid, name = m.group(1), m.group(2).strip()
        scope = _field(blk, "有效作用域")
        defn = _field(blk, "抽象定义")
        fail = _field(blk, "失效条件")
        game = _field(blk, "游戏域同类活机制") or _field(blk, "游戏域同类")
        # R172：作用域形态由**正文是否给出谓词 + 判否示例**派生，不再硬编码。
        # 原实现 `"enum" if scope else "enum"` 两支相同＝死代码，任何谓词在
        # 生成层即被抹成枚举，下游 verifiability 永远升不了 bounded。
        pred = _para(blk, "可判否谓词")
        negx = _para(blk, "判否示例")
        cells = []
        # E2＝本域实证（正文有「软件域实证」段落）；E3＝第二域（有游戏域同类段落）
        if "软件域实证" in blk or "本插件" in blk:
            cells.append({"domain": "software", "cell": MI.CELL_WITNESS,
                          "pointer": "references/28#" + mid})
        if game:
            cells.append({"domain": "game", "cell": MI.CELL_WITNESS,
                          "pointer": game[:60]})
        ccell, cbd = _counter(blk, "references/28-通用认知律.md#" + mid)
        # 静默失败守卫（M6 fail-open）：正文写了反例段却没解析出格，说明格式不合规。
        # 若不管，人以为已登记反例、注册表里其实没有 ⇒ 证据被格式静默吞掉。
        if ccell is None and "反例" in blk and "TF" in blk:
            raise ValueError(
                "%s 正文含「反例（TF）」但未能解析；格式须为 "
                "`**反例（TF）**：<域名> ｜ <对象 + 为何 P 真 Q 假>`" % mid)
        if ccell:
            cells.append(ccell)
        pobj = {"text": scope, "kind": "predicate" if (pred and negx) else "enum",
                "checkable": bool(scope)}
        if pred:
            pobj["predicate"] = pred
        if negx:
            pobj["neg_example"] = negx
        out[mid] = {
            "name": name,
            "anchor": "references/28-通用认知律.md#" + mid,
            "P": pobj,
            "Q": {"text": defn, "checkable": bool(defn)},
            "boundary_text": fail,
            "cells": cells,
            "boundary": cbd or {"from": "asserted" if fail else "none",
                                "pointer": ""},
            "probes": [],
            "instances": [],
            "evidence": (["E2"] if cells else []) + (["E3-witness"] if game else [])
                        + (["E3-counter"] if (ccell and ccell["domain"] != "software") else []),
            "note": "",
        }
    return out


def parse_metas():
    """M1–M7 / M-05：R14-C 迁移后权威源是 references/44，SKILL.md 只剩指针。

    R228/#27：原实现读 SKILL.md（指针行）⇒ 解析不到正文 ⇒ 硬写 checkable=False
    使 8 条恒为 unfalsifiable。根因是源指针漂移（内容已下沉，读者未跟），
    不是「M 天生不可判」。改为读权威源并按正文谓词/判否示例派生，与 A 律同构（R172）。
    检测级别（META/MANUAL/MACHINE）仍由正文如实呈现，不靠本函数自评。
    """
    src_rel = "references/44-SKILL载荷下沉存档.md"
    text = _read(src_rel)
    out = {}
    for blk in _split_blocks(text, r"### M[0-9\-]* "):
        head = blk.split("\n")[0].strip()
        m = re.match(r"### (M[0-9\-]*) (.+)", head)
        if not m:
            continue
        mid, name = m.group(1), m.group(2).strip()
        raw = _field(blk, "原始认知")
        mapped = _field(blk, "软件开发域映射")
        scope = _para(blk, "有效作用域")
        pred = _para(blk, "可判否谓词")
        negx = _para(blk, "判否示例")
        level = _field(blk, "检测级别")
        pobj = {"text": scope, "kind": "predicate" if (pred and negx) else "enum",
                "checkable": bool(scope)}
        if pred:
            pobj["predicate"] = pred
        if negx:
            pobj["neg_example"] = negx
        pobj["detection_level"] = level.replace("`", "") if level else ""
        out[mid] = {
            "name": name,
            "anchor": src_rel + "#" + mid,
            "P": pobj,
            "Q": {"text": mapped, "checkable": bool(mapped)},
            "boundary_text": "",
            "cells": ([{"domain": "software", "cell": MI.CELL_WITNESS,
                        "pointer": src_rel + "#" + mid}] if mapped else []),
            "boundary": {"from": "none", "pointer": ""},
            "probes": [],
            "instances": [],
            "evidence": ["E2"] if mapped else [],
            "note": "来源：" + raw[:80] if raw else "",
        }
    return out


def parse_j():
    """references/45：坐标系。唯一跨域物件——它不含域，故可以真的不变。"""
    text = _read("references/45-最小问题基J与六套定义投影表.md")
    if not text:
        return {}
    return {"J": {
        "name": "最小问题基 J（坐标变换）",
        "anchor": "references/45-最小问题基J与六套定义投影表.md#三、坐标变换",
        "P": {"text": "可判定命题空间（不含过程空间、不含归因）",
              "kind": "predicate", "checkable": True,
              "predicate": "x 可写为 ⟨S,O,R,V⟩ 四元组且 R/V 可判定",
              "neg_example": "过程空间（只有动作序列，无判定值）与归因空间"
                             "（'为什么'无唯一判定）写不出 ⟨S,O,R,V⟩ ⇒ P 假"},
        "Q": {"text": "换域只换 O，(S,R,V) 的结构签名不变", "checkable": True},
        "boundary_text": "过程空间/归因空间不可表达；须同时判状态迁移与内容正确性的，"
                         "须拆成两条",
        "cells": [{"domain": "software", "cell": MI.CELL_WITNESS, "pointer": "45#四样例1"},
                  {"domain": "ledger", "cell": MI.CELL_WITNESS, "pointer": "45#三投影表"},
                  {"domain": "freight", "cell": MI.CELL_WITNESS, "pointer": "45#三投影表"},
                  {"domain": "bid", "cell": MI.CELL_WITNESS, "pointer": "45#三投影表"}],
        "boundary": {"from": "asserted", "pointer": ""},
        "probes": [],
        "instances": [],
        "evidence": ["E2", "E3-witness"],
        "note": "四域签名一致性由 method_index.invariant_holds 可机检（R171 补执行器）",
    }}


# 有确凿文本依据的挂接，逐条注明依据；无依据的一律不填。
PROBES = {
    "A3": [("check_skill_exit_conservation",
            "criteria-index 该条 desc 显式引用 A3；判 SKILL 载荷出口是否守恒")],
    "A2": [("check_trigger_receipt",
            "R169 台账落链：凭据须可复算——重放 intent 后 hits 与凭据对得上才算消费")],
}


# R171 新入册的两条。**它们的 P 是谓词**——这是与五条 A 律的关键差别，
# 也是本轮的验证目的：schema 若只能容枚举式作用域，那它就不该存在。
NEW_METHODS = {
    "loop": {
        "name": "loop（螺旋闭环）",
        "anchor": "references/52-方法论loop与写作逻辑链.md#一、loop（螺旋闭环）",
        "P": {"text": "x 存在可分离的四段（产出→观测→归因→回流），每段输出是下段输入，"
                      "归因落在产生层，且至少一段可被机器判定",
              "kind": "predicate", "checkable": True,
              "predicate": "四段闭合(x) ∧ 归因落在产生层(x) ∧ 至少一段可机判(x)",
              "neg_example": "一次性产出且无反馈通道（如只导出一次的报表）："
                             "不存在「观测→归因」段，四段不闭合 ⇒ P 假"},
        "Q": {"text": "下一轮同一缺陷形态复发次数下降，且产生层有实际修改（非仅记待办）",
              "checkable": True},
        "boundary_text": "一次性产出且无反馈通道 / 归因不可得 / 回流成本>重写成本（经济上不成立）",
        "cells": [],
        "boundary": {"from": "asserted",
                     "pointer": "references/52#失效条件（三条，无反例实证）"},
        "probes": [],
        "instances": [],
        "evidence": ["E2"],
        "note": "R171 新增；与 A2/A7/A3 的关系是收束（同一走法的三段视角），不新增维度",
    },
    "writing": {
        "name": "写作逻辑链（论点-论据-反证）",
        "anchor": "references/52-方法论loop与写作逻辑链.md#二、写作逻辑链",
        "P": {"text": "x 的文本主张一个可证伪的判断（存在可想象的观测结果会推翻它）",
              "kind": "predicate", "checkable": True,
              "predicate": "∃观测 o: o ⇒ ¬主张(x)",
              "neg_example": "纯叙事 / 抒情 / 清单（如「今天下雨了」「三条注意事项」）："
                             "不存在可想象的推翻观测 ⇒ P 假"},
        "Q": {"text": "读者可复述主张 ∧ 可说出最强证据 ∧ 可说出失效条件",
              "checkable": True},
        "boundary_text": "纯叙事/抒情/清单不主张可证伪判断时不用；共享前提已显式声明时可省反证段",
        "cells": [],
        "boundary": {"from": "asserted",
                     "pointer": "references/52#失效条件（两类不适用场景）"},
        "probes": [],
        "instances": [],
        "evidence": ["E2"],
        "note": "R171 新增；与 43 证据级同构：论点=母规则、论据=E1-E3、反证=失效条件",
    },
}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="把既有方法论抽进注册表")
    ap.add_argument("--force", action="store_true",
                    help="覆盖已有条目（默认只补缺：已入册的保留原记录，"
                         "避免把人回填的 cells/probes 冲掉）")
    a = ap.parse_args()

    fresh = {}
    fresh.update(parse_laws())
    fresh.update(parse_metas())
    fresh.update(parse_j())
    fresh.update(NEW_METHODS)
    for mid, items in PROBES.items():
        if mid in fresh:
            fresh[mid]["probes"] = [p for p, _ in items]
            fresh[mid]["note"] = (fresh[mid].get("note") or "") + \
                "；probe 依据：" + "；".join("%s（%s）" % it for it in items)

    # R172：合并必须**按字段分层**，不能整条保留旧记录。
    # 原实现 `{**fresh, **old}` 是整行覆盖：源文本（28/SKILL）改了谓词或反例，
    # 注册表仍是旧值，只能靠 --force 全量重刷——而 --force 又会冲掉回填。
    # 这与「派生缓存键须含源内容哈希」同族：改源不生效＝反馈回流失效。
    #   · 派生字段（由源文本算出）：一律以 fresh 为准
    #   · 创作字段（人/流程回填，源文本里没有）：保留旧值，不覆盖
    old = MI.load().get("methods") or {}
    KEEP_ON_MERGE = ("probes", "instances", "note")
    methods = {}
    for mid, row in fresh.items():
        prev = old.get(mid) or {}
        merged = dict(row)
        for k in KEEP_ON_MERGE:
            if prev.get(k):
                if isinstance(prev[k], list) and isinstance(merged.get(k), list):
                    merged[k] = sorted({str(x) for x in list(merged[k]) + list(prev[k]) if x})
                elif not merged.get(k):
                    merged[k] = prev[k]
        methods[mid] = merged
    # 只存在于旧注册表、源文本已删除的条目：保留（删除须显式，不由迁移代劳）
    for mid, row in old.items():
        if mid not in methods:
            methods[mid] = row
    if a.force:
        methods = dict(fresh)
    kept = [k for k in old if not a.force]
    if kept:
        print("保留已入册 %d 条：%s" % (len(kept), ",".join(sorted(kept)[:8])))

    data = {"schema": 1, "updated_at": "", "methods": methods}
    p = MI.save(data)
    print("写入 %s：%d 条方法论" % (p, len(methods)))
    for mid in sorted(methods):
        m = methods[mid]
        lv, why = MI.verifiability(m)
        lk = MI.linkage(m)
        print("  %-8s %-14s probe=%d inst=%d  %s"
              % (mid, lv, lk["probes"], lk["instances"], why[:42]))


if __name__ == "__main__":
    main()
