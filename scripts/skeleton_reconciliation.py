#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skeleton_reconciliation · 框架对账机制（骨架对账律的产生层实现，R443）。

## 第一性：为什么这是机制而不是提醒

骨架对账律（M-278/M-279）：改动须锚定既定骨架并受其真对账；骨架若只声明
而不被对账环（gate/selftest）消费＝死骨架＝等于无骨架。该律此前只存在于认知
登记（growth-ledger M-278/M-279）与模式护照声明（skeleton-reconciliation-v1），
**无独立的可复算检查**——正是「只声明不被消费」的自我违背。本机制把律变成两面
体检，闭合「骨架对账律须被对账环消费」这一元要求：

  面 A PATTERN-CONSUME（死骨架检测）：审模式护照（carrier-manifest.json）每个模式
      是否声明消费载体（consumer 字段）且载体脚本可解析（存在＋语法可编译）。
      声明了 consumer 但脚本缺失/不可编译＝死骨架＝ERROR；未声明＝WARN（死骨架风险）。
      ——这是 essence-contract _law②「每条 E 须有声明＋消费载体，缺任一即 UNPROVEN」
      在模式护照上的同构泛化。
  面 B FRAME-ANCHOR（框架对账声明）：审改动声明的骨架锚定（skeleton_type＋skeleton_id）
      在对应源中实存（真对账非自填）。声明指向不存在的骨架节点＝伪锚定/漂移＝ERROR。
      ——这是「改动前声明目标骨架节点→改动后验父链 ascend 到骨架」的可复算化。
  面 C LAYER-MODEL-ANCHOR（层模型对照锚存活·R451）：审 references/118 层模型映射表
      是否实存、不空心且被 120 生长拓扑 SOP 引用（120 §三声明其为 active 对照锚）。
      锚缺失/空心/孤悬＝声明-消费脱节＝ERROR；源不可读＝不可判＝WARN。
      ——这是面 A 死骨架律在「文档锚」上的同构泛化：声明 active 而不被核验＝仍是死文档。
  面 D SOP-ANCHOR（真验证链 SOP 锚存活·R468）：审 references/122 五段验证链 SOP
      是否实存、不空心且被 growth-ledger reflow_to 引用（防声明回流实死文档）。
      锚缺失/空心/孤悬＝声明-消费脱节＝ERROR；源不可读＝不可判＝WARN。
      ——这是面 C 对照锚律在「SOP 锚」上的同构推广：声明回流而不被核验＝仍是死文档。

四面具同一骨架：**声明(derived) → 真对账(非自填) → 判别力回测(selftest)**。
被 cognition_gate.check_skeleton_reconciliation 消费（与 check_cognitive_preflight 同构）。

## 诚实边界（不造假达标）

  · 本机制不裁定改动对错，只审「骨架锚定是否被声明且可解析」，与 cognitive_preflight
    「不执行检索、只审声明合规」同构；执行属运行时动作，裁定留人。
  · 面 A 轻量探针＝脚本存在＋语法编译（compile），不执行 consumer 的完整 --check
    （那属重验证，另跑，如 R443 对三载体的实跑）；语法可编译≠语义正确，语义留 META。
  · 面 B 声明初始为空＝「尚无框架对账声明」的正常态，报 WARN 不判红；协议骨架须完整。
  · 面 C 只保锚存活（实存＋被引用＋不空心），不裁层模型内容优劣；「新层模型须附投影映射」
    的机制化需层模型注册表（前置未备，登记为欠账·见 120 §八），本机制不冒充已机制化。
  · 面 D 只保 SOP 锚存活（实存＋不空心＋被台账 reflow_to 引用），不裁 SOP 内容优劣；
    「五段自检须过才能登记承重认知」的机制化属登记流程改造（另轮·不冒充已机制化）。

## 改动锚定工作流（面 B 与改动流程的接合）

骨架对账律要求「改动前声明目标骨架节点→改动后验父链 ascend 到骨架」。面 B 把这个
纪律接入改动工作流，使每次改动都有可复算的骨架溯源：
  · 改动前：`--record --kind frame_anchor --spec-json '{"change":"<改动描述>",
    "skeleton_type":"passport_pattern|essence_contract|ledger_entry|criterion","skeleton_id":"<节点 id>"}'`
    ——声明本次改动锚定的骨架节点（写进 archive/.skeleton-reconciliation.json）。
  · 改动后：`--check` 真对账——验声明的骨架节点在源中实存（指向不存在节点＝伪锚定/
    漂移＝ERROR），骨架被对账环消费而非只声明。
  · 约定：每轮实质改动至少一条锚定声明，随改动一起提交；声明构成改动的骨架溯源轨迹，
    gate 的 check_skeleton_reconciliation 每轮复算，防「改动脱离骨架」。

用法：
  python skeleton_reconciliation.py --write       # 生成/刷新协议骨架
  python skeleton_reconciliation.py --check       # 体检（死骨架检测＋声明对账＋对照锚存活）
  python skeleton_reconciliation.py --selftest    # 判别力回测
  python skeleton_reconciliation.py --record --kind frame_anchor --spec-json '{...}'
  python skeleton_reconciliation.py --json        # 打印全量
输出 archive/.skeleton-reconciliation.json（可复算、hash 封存）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)

OUT_REL = "archive/.skeleton-reconciliation.json"
MANIFEST_REL = "archive/governance/carrier-manifest.json"
CONTRACT_REL = "archive/.essence-contract.json"
LEDGER_REL = "archive/governance/growth-ledger.md"
CRITERIA_REL = "archive/.criteria-index.json"
SCRIPTS_DIR = "scripts"

# ---- 协议骨架（唯一真相源；换人按此执行结果一致）----------------------------
PROTOCOL = {
    "version": "R451",
    "faces": {
        "pattern_consume": {
            "desc": "死骨架检测：模式须声明消费载体且载体脚本可解析",
            "consumer_field": "consumer",
            "consumer_keys": ["script", "check"],
        },
        "frame_anchor": {
            "desc": "框架对账声明：改动锚定的骨架节点须在源中实存（真对账非自填）",
        },
        "layer_model_anchor": {
            "desc": "层模型对照锚存活：118 映射表须实存、含映射内容且被 120 声明面引用（防声明active实死文档）",
        },
    },
}

# 面 B 支持的骨架类型 → 源
SKELETON_TYPES = ("passport_pattern", "essence_contract", "ledger_entry", "criterion")


def _proto_hash():
    blob = json.dumps(PROTOCOL, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _load_state(root=None):
    root = root or DEFAULT_ROOT
    p = os.path.join(root, OUT_REL.replace("/", os.sep))
    # R449 修复（缺陷③）：损坏不再静默回空（fail-open），显式返回三态——
    # 调用方须区分『无声明（正常态）』与『状态损坏（对账不可判）』，不得把损坏当空声明报正常态。
    if not os.path.exists(p):
        return {"protocol_hash": _proto_hash(), "declarations": []}, "absent"
    try:
        return json.loads(Path(p).read_text(encoding="utf-8")), "ok"
    except Exception:
        return {"protocol_hash": _proto_hash(), "declarations": []}, "corrupt"


def _save_state(state, root=None):
    root = root or DEFAULT_ROOT
    p = os.path.join(root, OUT_REL.replace("/", os.sep))
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def _is_fresh(root):
    """R492：fresh 探针（懒导入 bootstrap；失败回落 False 不误降级）。"""
    try:
        import bootstrap as _bs
        return _bs.is_fresh(root)
    except Exception:
        return False


def _load_manifest(root):
    p = os.path.join(root, MANIFEST_REL.replace("/", os.sep))
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def _script_resolves(root, script):
    """consumer 脚本轻量探针：存在＋语法可编译（不执行）。返回 (ok, why)。"""
    if not script:
        return False, "consumer.script 空"
    p = os.path.join(root, SCRIPTS_DIR, script)
    if not os.path.exists(p):
        return False, "脚本不存在 scripts/%s" % script
    try:
        src = Path(p).read_text(encoding="utf-8", errors="ignore")
        compile(src, script, "exec")  # 仅语法编译，不执行
        return True, "ok"
    except Exception as e:
        return False, "脚本语法不可编译：%s" % str(e)[:80]


# ---- 面 A：死骨架检测 --------------------------------------------------------
def check_pattern_consume(root):
    """返回 (errors, warnings, rows)。声明了 consumer 但不可解析＝死骨架＝ERROR。"""
    errors, warnings, rows = [], [], []
    man = _load_manifest(root)
    if man is None:
        # R492：护照「尚未生成」（fresh 且文件不在）＝观察项；在场但不可解析仍硬判。
        _mp = Path(root) / MANIFEST_REL.replace("/", os.sep)
        if not _mp.exists() and _is_fresh(root):
            warnings.append("模式护照尚未生成（fresh 观察项）：%s" % MANIFEST_REL)
            rows.append({"item": "SR-PC", "level": "体检位", "doc": "未生成",
                         "guard": "WARN（fresh 观察）", "note": MANIFEST_REL})
            return errors, warnings, rows
        errors.append("模式护照不可解析：%s" % MANIFEST_REL)
        rows.append({"item": "SR-PC", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（护照不可解析）", "note": MANIFEST_REL})
        return errors, warnings, rows
    patterns = man.get("patterns", [])
    declared = dead = 0
    undeclared = []
    for pat in patterns:
        pid = pat.get("id", "?")
        consumer = pat.get("consumer")
        if not consumer:
            undeclared.append(pid)
            continue
        declared += 1
        script = consumer.get("script", "") if isinstance(consumer, dict) else ""
        ok, why = _script_resolves(root, script)
        if not ok:
            dead += 1
            errors.append("死骨架：模式 %s 声明消费载体 %s 但解析失败（%s）" % (pid, script, why))
    if undeclared:
        warnings.append("%d 个模式未声明消费载体（死骨架风险，宜逐步补 consumer 字段）：%s"
                        % (len(undeclared), "、".join(undeclared)))
    rows.append({
        "item": "SR-PC", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（声明 consumer 但脚本缺失/不可编译＝死骨架）；WARN（未声明 consumer）",
        "note": "%d 模式 / %d 声明消费载体 / %d 死骨架 / %d 未声明"
                % (len(patterns), declared, dead, len(undeclared)),
    })
    return errors, warnings, rows


# ---- 面 B：框架对账声明对账 --------------------------------------------------
def _skeleton_node_exists(root, stype, sid):
    """真对账（非自填）：骨架节点在对应源中实存。返回 (status, why)。

    R449 修复（缺陷①②）：status 三态 {exists, absent, undetermined}——
    原返回 bool，把『源不可解析』（测量失败）与『节点真不在』（声明违规）同返 False，
    check_frame_anchor 一律报『伪锚定』，测量失败被升格为声明违规（类别错误）。现三态分离，
    保留偏差认知地位。ledger_entry 改条目头结构匹配（**M-xxx（：子串会前缀误配（M-27 命中
    M-279）且误计引用提及（borrowed_from），降为诚实的『文本命中非条目本体』。"""
    if stype == "passport_pattern":
        man = _load_manifest(root)
        if man is None:
            return "undetermined", "护照不可解析"
        ids = {p.get("id") for p in man.get("patterns", [])}
        return ("exists", "") if sid in ids else ("absent", "模式 %s 不在护照" % sid)
    if stype == "essence_contract":
        p = os.path.join(root, CONTRACT_REL.replace("/", os.sep))
        try:
            c = json.loads(Path(p).read_text(encoding="utf-8"))
            ess = c.get("essence", {})
            return ("exists", "") if sid in ess else ("absent", "%s 不在本质契约" % sid)
        except Exception as e:
            return "undetermined", "本质契约不可解析：%s" % str(e)[:60]
    if stype == "ledger_entry":
        p = os.path.join(root, LEDGER_REL.replace("/", os.sep))
        try:
            txt = Path(p).read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            return "undetermined", "台账不可解析：%s" % str(e)[:60]
        if re.search(r"\*\*\s*" + re.escape(sid) + r"\s*[（(]", txt):
            return "exists", ""
        if sid in txt:
            return "absent", "%s 仅文本命中非条目本体（出现于引用/正文，非 **%s（ 条目头）" % (sid, sid)
        return "absent", "%s 不在台账" % sid
    if stype == "criterion":
        p = os.path.join(root, CRITERIA_REL.replace("/", os.sep))
        try:
            c = json.loads(Path(p).read_text(encoding="utf-8"))
            crit = c.get("criteria", {})
            return ("exists", "") if sid in crit else ("absent", "%s 不在判据索引" % sid)
        except Exception as e:
            return "undetermined", "判据索引不可解析：%s" % str(e)[:60]
    return "absent", "未知 skeleton_type：%s" % stype


def check_frame_anchor(root):
    """返回 (errors, warnings, rows)。声明指向不存在骨架节点＝伪锚定＝ERROR。

    R449 修复（缺陷①③）：三态分离——absent（声明违规）＝ERROR 伪锚定；undetermined（源
    不可解析）＝WARN 不可判；状态损坏＝WARN 不可判。测量失败不得报成声明违规。"""
    errors, warnings, rows = [], [], []
    state, sst = _load_state(root)
    decls = state.get("declarations", [])
    if sst == "corrupt":
        warnings.append("框架对账不可判：状态文件损坏（archive/.skeleton-reconciliation.json 不可解析）——不得当『无声明正常态』（fail-closed）")
        rows.append({"item": "SR-FA", "level": "体检位", "doc": "不可判",
                     "guard": "WARN（状态损坏，对账不可判）", "note": "状态文件损坏，0 声明可核"})
        return errors, warnings, rows
    if not decls:
        warnings.append("无框架对账声明（正常态：尚未发生改动锚定声明）")
    bad = 0
    undet = 0
    for d in decls:
        stype = d.get("skeleton_type", "")
        sid = d.get("skeleton_id", "")
        if stype not in SKELETON_TYPES:
            errors.append("框架对账声明 skeleton_type 未知：%s" % stype)
            bad += 1
            continue
        status, why = _skeleton_node_exists(root, stype, sid)
        if status == "absent":
            errors.append("框架对账伪锚定：声明指向不存在骨架节点（%s/%s：%s）" % (stype, sid, why))
            bad += 1
        elif status == "undetermined":
            warnings.append("框架对账不可判：源不可解析，无法判定声明指向（%s/%s：%s）——测量失败≠声明违规" % (stype, sid, why))
            undet += 1
    rows.append({
        "item": "SR-FA", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（声明指向不存在骨架节点＝伪锚定/漂移）；WARN（源不可解析＝不可判，非违规）",
        "note": "%d 框架对账声明 / %d 伪锚定 / %d 不可判" % (len(decls), bad, undet),
    })
    return errors, warnings, rows


# ---- 面 C：层模型对照锚存活（R451）--------------------------------------------
ANCHOR_PREFIX = "118"  # references/118-R411-实践抽象控制论收束体系对照映射.md（层模型对照锚）
SOP_PREFIX = "120"     # references/120-R450-实践认知生长拓扑SOP.md（§三声明锚为 active）


def check_layer_model_anchor(root):
    """返回 (errors, warnings, rows)。面 C（R451）：层模型对照锚须存活——防「声明 active 实为死文档」。

    第一性：120 §三声明 references/118 映射表为「active 对照锚」（层模型单一真值源对照面），
    但若无机制核验其存在与被引用，声明-消费脱节会静默复发（与面 A 死骨架同族）。
    三态分离（承 R449 纪律）：锚缺失/空心/孤悬＝声明违规＝ERROR；源不可读＝不可判＝WARN。
    「新层模型须附投影映射」的机制化需层模型注册表（前置未备，登记为欠账）——本检只保锚存活。
    """
    errors, warnings, rows = [], [], []
    ref_dir = os.path.join(root, "references")
    try:
        names = os.listdir(ref_dir)
    except OSError as e:
        warnings.append("层模型对照锚不可判：references/ 目录不可读（%s）——测量失败≠声明违规" % str(e)[:60])
        rows.append({"item": "SR-LMA", "level": "体检位", "doc": "不可判",
                     "guard": "WARN（源不可读＝不可判，非违规）", "note": "references/ 目录不可读"})
        return errors, warnings, rows
    anchor = next((n for n in names if n.startswith(ANCHOR_PREFIX) and n.endswith(".md")), None)
    sop = next((n for n in names if n.startswith(SOP_PREFIX) and n.endswith(".md")), None)
    # 1) 锚文件实存（声明 active 而不存在＝死锚＝声明违规）
    if anchor is None:
        errors.append("死对照锚：120 §三声明 %s* 映射表为 active 对照锚，但文件不存在（声明-消费脱节）" % ANCHOR_PREFIX)
    else:
        # 2) 锚不空心（内容不可读＝不可判已 WARN；内容无「映射」＝对照职能被掏空）
        try:
            txt = Path(os.path.join(ref_dir, anchor)).read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            warnings.append("层模型对照锚不可判：%s 不可读（%s）" % (anchor, str(e)[:60]))
            txt = ""
        if txt and "映射" not in txt:
            errors.append("空心对照锚：%s 内容无「映射」（映射表被掏空＝对照职能丧失）" % anchor)
    # 3) 声明面（120）须指向锚（孤悬锚＝声明面断链＝死锚同族）
    if sop is None:
        errors.append("死对照锚：生长拓扑 SOP（%s* 映射表声明面）不存在" % SOP_PREFIX)
    else:
        try:
            sop_txt = Path(os.path.join(ref_dir, sop)).read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            warnings.append("层模型对照锚不可判：%s 不可读（%s）" % (sop, str(e)[:60]))
            sop_txt = ""
        if sop_txt and ANCHOR_PREFIX not in sop_txt:
            errors.append("孤悬对照锚：%s 未引用 %s 映射表（声明面断链＝对照锚死）" % (sop, ANCHOR_PREFIX))
    rows.append({
        "item": "SR-LMA", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（死锚/空心锚/孤悬锚＝声明-消费脱节）；WARN（源不可读＝不可判，非违规）",
        "note": "对照锚 %s / 声明面 %s / %d 违规" % (anchor or "缺失", sop or "缺失", len(errors)),
    })
    return errors, warnings, rows


# ---- 面 D：真验证链 SOP 锚存活（R468）------------------------------------------
SOP_ANCHOR_PREFIX = "122"  # references/122-R467-真验证链闭环SOP.md（真验证链 SOP 锚）
SOP_ANCHOR_KEYWORD = "五段"  # 不空心判别：五段真验证链（假设→应用→观察→验证→反馈）是锚的核心职能
LEDGER_CANDIDATES = (os.path.join("archive", "governance", "growth-ledger.md"),
                     os.path.join("archive", "growth-ledger.md"))


def check_sop_anchor(root):
    """返回 (errors, warnings, rows)。面 D（R468）：真验证链 SOP 锚须存活——防「声明回流实死文档」。

    第一性：台账 C-371/C-372 的 reflow_to 声明 references/122 为真验证链 SOP 落点
    （SOP §六自声明消费载体），但若无机制核验其实存/不空心/被引用，声明-消费脱节
    会静默复发（与面 C 死锚同族·骨架对账律：不被对账环消费的声明＝死声明）。
    三态分离（承 R449/R451 纪律）：锚缺失/空心/孤悬＝声明违规＝ERROR；源不可读＝不可判＝WARN。
    本检只保锚存活与声明-消费链通，不裁 SOP 内容语义优劣（同面 C 边界）。
    """
    errors, warnings, rows = [], [], []
    ref_dir = os.path.join(root, "references")
    try:
        names = os.listdir(ref_dir)
    except OSError as e:
        warnings.append("SOP锚不可判：references/ 目录不可读（%s）——测量失败≠声明违规" % str(e)[:60])
        rows.append({"item": "SR-SOP-A", "level": "体检位", "doc": "不可判",
                     "guard": "WARN（源不可读＝不可判，非违规）", "note": "references/ 目录不可读"})
        return errors, warnings, rows
    anchor = next((n for n in names if n.startswith(SOP_ANCHOR_PREFIX + "-")
                   and n.endswith(".md")), None)
    # 1) 锚文件实存（声明回流落点而不存在＝死锚＝声明违规）
    if anchor is None:
        errors.append("死SOP锚：台账 reflow_to 声明 %s-R* 为真验证链 SOP 落点，但文件不存在（声明-消费脱节）" % SOP_ANCHOR_PREFIX)
    else:
        # 2) 锚不空心（内容不可读＝不可判已 WARN；内容无「五段」＝验证链职能被掏空）
        try:
            txt = Path(os.path.join(ref_dir, anchor)).read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            warnings.append("SOP锚不可判：%s 不可读（%s）" % (anchor, str(e)[:60]))
            txt = ""
        if txt and SOP_ANCHOR_KEYWORD not in txt:
            errors.append("空心SOP锚：%s 内容无「五段」（五段验证链被掏空＝SOP 职能丧失）" % anchor)
    # 3) 声明面（growth-ledger 的 reflow_to）须指向锚（孤悬锚＝声明面断链＝死锚同族）
    ledger_txt, ledger_p = None, None
    for rel in LEDGER_CANDIDATES:
        cand = os.path.join(root, rel)
        if os.path.exists(cand):
            ledger_p = cand
            break
    if ledger_p is None:
        warnings.append("SOP锚不可判：growth-ledger 缺失/不可读——声明面不可判（非违规）")
    else:
        try:
            ledger_txt = Path(ledger_p).read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            warnings.append("SOP锚不可判：%s 不可读（%s）" % (ledger_p, str(e)[:60]))
    if ledger_txt is not None and (SOP_ANCHOR_PREFIX + "-R") not in ledger_txt:
        # R475 非实例修复：包内 bootstrap 生成的台账骨架只含格式/五类定义/空表头，零记录
        # （零 [CNMDR]-数字 条目）——「能力不带历史」（bootstrap.py:50 刻意不伪造记录）。
        # 空骨架无声明面可言，SOP 锚引用缺席是预期观察态而非声明-消费脱节；判其「孤悬」会让
        # 包安装必红（PKA K1 恒红，同 bootstrap.py:57「新装必全红→用户学会忽略门禁」之病）。
        # 故仅当台账真有记录条目（声明面已生长）却缺 122-R 引用才判「孤悬」；空骨架降为观察项。
        _ledger_has_records = bool(re.search(r"[CNMDR]-\d", ledger_txt))
        if _ledger_has_records:
            errors.append("孤悬SOP锚：growth-ledger 无 reflow_to 引用 %s-R*（声明面断链＝锚死）" % SOP_ANCHOR_PREFIX)
        else:
            warnings.append("SOP锚观察项：台账为空骨架（仅格式无记录/能力不带历史），SOP 锚引用尚未生长（非声明违规）")
    rows.append({
        "item": "SR-SOP-A", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（死锚/空心锚/孤悬锚＝声明-消费脱节）；WARN（源不可读＝不可判，非违规）",
        "note": "SOP锚 %s / 声明面 %s / %d 违规" % (anchor or "缺失",
                                          "growth-ledger" if ledger_txt is not None else "缺失",
                                          len(errors)),
    })
    return errors, warnings, rows


# ---- 体检位（被 gate 消费）---------------------------------------------------
def check(root=None):
    """体检位：死骨架检测＋框架对账声明对账＋层模型对照锚存活＋SOP锚存活。返回 (errors, warnings, rows)。"""
    root = root or DEFAULT_ROOT
    errors, warnings, rows = [], [], []
    e, w, r = check_pattern_consume(root)
    errors.extend(e); warnings.extend(w); rows.extend(r)
    e, w, r = check_frame_anchor(root)
    errors.extend(e); warnings.extend(w); rows.extend(r)
    e, w, r = check_layer_model_anchor(root)
    errors.extend(e); warnings.extend(w); rows.extend(r)
    e, w, r = check_sop_anchor(root)
    errors.extend(e); warnings.extend(w); rows.extend(r)
    return errors, warnings, rows


def record(kind, spec, root=None):
    """记录框架对账声明（面 B）。返回 (decl, msg)。"""
    root = root or DEFAULT_ROOT
    state, sst = _load_state(root)
    if sst == "corrupt":
        return None, "状态文件损坏：须先修复 archive/.skeleton-reconciliation.json 再 record（不得静默覆盖损坏状态）"
    if state.get("protocol_hash") != _proto_hash():
        return None, "协议已变更：须先 --write 刷新骨架再 --record"
    if kind != "frame_anchor":
        return None, "未知 record kind：%s（支持 frame_anchor）" % kind
    stype = spec.get("skeleton_type", "")
    sid = spec.get("skeleton_id", "")
    if stype not in SKELETON_TYPES:
        return None, "未知 skeleton_type：%s（支持 %s）" % (stype, "/".join(SKELETON_TYPES))
    if not sid:
        return None, "skeleton_id 不可空"
    decl = {"change": spec.get("change", ""), "skeleton_type": stype,
            "skeleton_id": sid, "ts": time.time()}
    state.setdefault("declarations", []).append(decl)
    state["protocol_hash"] = _proto_hash()
    _save_state(state, root)
    return decl, "已记录框架对账声明：%s/%s" % (stype, sid)


def selftest():
    """判别力回测：注入坏样本须被抓住。返回 (ok, rows)。"""
    import tempfile
    results = []
    ok_all = True

    def _mk_manifest(td, patterns):
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        os.makedirs(os.path.join(td, "scripts"), exist_ok=True)
        man = {"schema": 1, "version": "test", "patterns": patterns, "carriers": []}
        Path(os.path.join(td, "archive", "governance", "carrier-manifest.json")).write_text(
            json.dumps(man, ensure_ascii=False), encoding="utf-8")

    # 负例1：死骨架（声明 consumer 但脚本不存在）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        _mk_manifest(td, [{"id": "test-dead", "desc": "t", "version": "v1",
                           "consumer": {"script": "nonexistent_xyz.py", "check": "--check"}}])
        e, w, r = check_pattern_consume(td)
        caught = any("死骨架" in x for x in e)
        results.append(("负例1 死骨架检测", caught)); ok_all = ok_all and caught

    # 负例2：框架对账伪锚定（声明指向不存在模式）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        _mk_manifest(td, [{"id": "real-pattern", "desc": "t", "version": "v1",
                           "consumer": {"script": "essence_contract.py", "check": "--audit"}}])
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "passport_pattern",
             "skeleton_id": "nonexistent-pattern", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        caught = any("伪锚定" in x for x in e)
        results.append(("负例2 伪锚定检测", caught)); ok_all = ok_all and caught

    # 正例：真骨架节点（声明指向实存模式）→ 须通过
    with tempfile.TemporaryDirectory() as td:
        _mk_manifest(td, [{"id": "real-pattern", "desc": "t", "version": "v1",
                           "consumer": {"script": "essence_contract.py", "check": "--audit"}}])
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "passport_pattern",
             "skeleton_id": "real-pattern", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        passed = not e
        results.append(("正例 真骨架节点通过", passed)); ok_all = ok_all and passed

    # 正例2：criterion 真节点（声明指向判据索引实存判据）→ 须通过
    with tempfile.TemporaryDirectory() as td:
        _mk_manifest(td, [{"id": "real-pattern", "desc": "t", "version": "v1",
                           "consumer": {"script": "essence_contract.py", "check": "--audit"}}])
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        Path(os.path.join(td, "archive", ".criteria-index.json")).write_text(
            json.dumps({"criteria": {"test-criterion": {"cell": ["CRITERION", "JUDGE"], "desc": "t"}}},
                       ensure_ascii=False), encoding="utf-8")
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "criterion",
             "skeleton_id": "test-criterion", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        passed = not e
        results.append(("正例2 criterion真节点通过", passed)); ok_all = ok_all and passed

    # 负例3：criterion 伪锚定（声明指向不存在判据）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        _mk_manifest(td, [{"id": "real-pattern", "desc": "t", "version": "v1",
                           "consumer": {"script": "essence_contract.py", "check": "--audit"}}])
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        Path(os.path.join(td, "archive", ".criteria-index.json")).write_text(
            json.dumps({"criteria": {"test-criterion": {"cell": ["CRITERION", "JUDGE"], "desc": "t"}}},
                       ensure_ascii=False), encoding="utf-8")
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "criterion",
             "skeleton_id": "nonexistent-criterion", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        caught = any("伪锚定" in x for x in e)
        results.append(("负例3 criterion伪锚定", caught)); ok_all = ok_all and caught

    # 负例4（R449 缺陷①判别）：源不可解析（护照损坏）→ 判『不可判』非『伪锚定』
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        Path(os.path.join(td, "archive", "governance", "carrier-manifest.json")).write_text("{invalid", encoding="utf-8")
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "passport_pattern", "skeleton_id": "any", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        caught = (not any("伪锚定" in x for x in e)) and any("不可判" in x for x in w)
        results.append(("负例4 不可判不判伪锚定", caught)); ok_all = ok_all and caught

    # 负例5（R449 缺陷③判别）：状态文件损坏 → 判『不可判』非『无声明正常态』
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text("{corrupt", encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        caught = any("损坏" in x for x in w)
        results.append(("负例5 状态损坏判不可判", caught)); ok_all = ok_all and caught

    # 负例6（R449 缺陷②判别）：台账 id 仅文本命中（引用）非条目头 → 判伪锚定；条目头 → 不误伤
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        Path(os.path.join(td, "archive", "governance", "growth-ledger.md")).write_text(
            "- borrowed_from: M-999\n\n**M-888（R1·test）**：正文\n", encoding="utf-8")
        os.makedirs(os.path.join(td, "archive"), exist_ok=True)
        state = {"protocol_hash": _proto_hash(), "declarations": [
            {"change": "t", "skeleton_type": "ledger_entry", "skeleton_id": "M-999", "ts": time.time()},
            {"change": "t", "skeleton_type": "ledger_entry", "skeleton_id": "M-888", "ts": time.time()}]}
        Path(os.path.join(td, "archive", ".skeleton-reconciliation.json")).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
        e, w, r = check_frame_anchor(td)
        caught = any("M-999" in x for x in e) and not any("M-888" in x for x in e)
        results.append(("负例6 台账引用非条目判伪锚定", caught)); ok_all = ok_all and caught

    # 负例7（R451 面C 判别）：死对照锚（120 声明 active 但 118 不存在）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "120-R450-test.md")).write_text(
            "# 120\n对照锚见 references/118 映射表", encoding="utf-8")
        e, w, r = check_layer_model_anchor(td)
        caught = any("死对照锚" in x for x in e)
        results.append(("负例7 死对照锚", caught)); ok_all = ok_all and caught

    # 负例8（R451 面C 判别）：孤悬锚（118 实存但 120 未引用）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "118-R411-test.md")).write_text(
            "# 118 对照映射\n映射表正文", encoding="utf-8")
        Path(os.path.join(td, "references", "120-R450-test.md")).write_text(
            "# 120\n层模型投影表（未引用映射表）", encoding="utf-8")
        e, w, r = check_layer_model_anchor(td)
        caught = any("孤悬对照锚" in x for x in e)
        results.append(("负例8 孤悬对照锚", caught)); ok_all = ok_all and caught

    # 负例9（R451 面C 判别）：空心锚（118 实存但内容无「映射」）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "118-R411-test.md")).write_text(
            "# 118\n目录页（正文被掏空）", encoding="utf-8")
        Path(os.path.join(td, "references", "120-R450-test.md")).write_text(
            "# 120\n见 references/118", encoding="utf-8")
        e, w, r = check_layer_model_anchor(td)
        caught = any("空心对照锚" in x for x in e)
        results.append(("负例9 空心对照锚", caught)); ok_all = ok_all and caught

    # 正例3（R451 面C）：锚存活（118 实存含映射＋120 引用）→ 须通过
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "118-R411-test.md")).write_text(
            "# 118 对照映射\n映射表正文", encoding="utf-8")
        Path(os.path.join(td, "references", "120-R450-test.md")).write_text(
            "# 120\n对照锚见 references/118 映射表", encoding="utf-8")
        e, w, r = check_layer_model_anchor(td)
        passed = not e
        results.append(("正例3 对照锚存活通过", passed)); ok_all = ok_all and passed

    # 负例10（R468 面D 判别）：死 SOP 锚（台账 reflow_to 声明 122 但文件不存在）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "archive", "governance", "growth-ledger.md")).write_text(
            "**C-371（R467）**：正文\n- reflow_to: references/122-R467-真验证链闭环SOP.md\n",
            encoding="utf-8")
        e, w, r = check_sop_anchor(td)
        caught = any("死SOP锚" in x for x in e)
        results.append(("负例10 死SOP锚", caught)); ok_all = ok_all and caught

    # 负例11（R468 面D 判别）：孤悬锚（122 实存但台账 reflow_to 未引用）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "122-R467-test.md")).write_text(
            "# 122\n五段真验证链正文", encoding="utf-8")
        Path(os.path.join(td, "archive", "governance", "growth-ledger.md")).write_text(
            "**C-370（R466）**：正文（无 reflow_to）\n", encoding="utf-8")
        e, w, r = check_sop_anchor(td)
        caught = any("孤悬SOP锚" in x for x in e)
        results.append(("负例11 孤悬SOP锚", caught)); ok_all = ok_all and caught

    # 负例12（R468 面D 判别）：空心锚（122 实存但内容无「五段」）→ 须抓
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "122-R467-test.md")).write_text(
            "# 122\n目录页（正文被掏空）", encoding="utf-8")
        Path(os.path.join(td, "archive", "governance", "growth-ledger.md")).write_text(
            "**C-371（R467）**：正文\n- reflow_to: references/122-R467-test.md\n", encoding="utf-8")
        e, w, r = check_sop_anchor(td)
        caught = any("空心SOP锚" in x for x in e)
        results.append(("负例12 空心SOP锚", caught)); ok_all = ok_all and caught

    # 正例4（R468 面D）：锚存活（122 实存含五段＋台账 reflow_to 引用）→ 须通过
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "archive", "governance"), exist_ok=True)
        os.makedirs(os.path.join(td, "references"), exist_ok=True)
        Path(os.path.join(td, "references", "122-R467-test.md")).write_text(
            "# 122\n五段真验证链闭环SOP正文", encoding="utf-8")
        Path(os.path.join(td, "archive", "governance", "growth-ledger.md")).write_text(
            "**C-371（R467）**：正文\n- reflow_to: references/122-R467-真验证链闭环SOP.md\n",
            encoding="utf-8")
        e, w, r = check_sop_anchor(td)
        passed = not e
        results.append(("正例4 SOP锚存活通过", passed)); ok_all = ok_all and passed

    rows = [{"item": "SR-selftest", "level": "回测", "doc": "PASS" if ok_all else "FAIL",
             "note": "；".join("%s=%s" % (n, "抓住" if c else "未抓住") for n, c in results)}]
    return ok_all, rows


def write(root=None):
    """生成/刷新协议骨架。"""
    root = root or DEFAULT_ROOT
    state, _sst = _load_state(root)
    state["protocol_hash"] = _proto_hash()
    state.setdefault("declarations", [])
    _save_state(state, root)
    return state


def main():
    ap = argparse.ArgumentParser(description="框架对账机制（骨架对账律产生层实现）")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--kind", choices=("frame_anchor",))
    ap.add_argument("--spec-json", default=None)
    a = ap.parse_args()
    root = a.root

    if a.write:
        write(root)
        print("协议骨架已刷新：%s（protocol_hash=%s）" % (OUT_REL, _proto_hash()))
        return
    if a.record:
        spec = json.loads(a.spec_json) if a.spec_json else {}
        _decl, msg = record(a.kind, spec, root)
        print(msg)
        return
    if a.selftest:
        ok, rows = selftest()
        for r in rows:
            print("%s %s" % ("PASS" if ok else "FAIL", r.get("note", "")))
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        sys.exit(0 if ok else 1)
    if a.json:
        print(json.dumps(_load_state(root)[0], ensure_ascii=False, indent=1))
        return

    # 默认／--check：体检
    errors, warnings, rows = check(root)
    for r in rows:
        print("[%s] %s：%s — %s" % (r["item"], r["level"], r["doc"], r["note"]))
    for w in warnings:
        print("WARN: %s" % w)
    for e in errors:
        print("ERROR: %s" % e)
    print("check: %d errors / %d warnings" % (len(errors), len(warnings)))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
