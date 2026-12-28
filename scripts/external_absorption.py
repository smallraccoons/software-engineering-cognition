#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""external_absorption.py — R493 跨设备认知回流飞轮·桥接视图（吸收半环通电）。

## 缺陷与第一性

131 SOP §三④ 确诊：cognition_protocol 的 import/sync-from 把跨节点认知汇入
archive/.contributions.jsonl（status=proposed·带 imported_from 溯源），但**无任何
桥接进吸收管线**——growth-ledger/absorption_depth/reflow_guard 只读自有认知，外部
认知永远进不了吸收阶段追踪。飞轮吸收半环由此断（传输半环已通·131§六实测）。

本模块补这个桥：**只读派生视图**，把贡献台账里「导入的」认知（带 imported_from）
surface 为「外部吸收候选」，带溯源（源节点 node_id/contributor/round）＋签名态＋
对齐态（§十）。**不写任何台账/视图/门禁文件**——只 surface 候选；是否内化（升
growth-ledger）属人裁（R301+R2·§十一不自裁·机制能力≠裁定）。

## 判别（imported_from 是唯一干净信号·非猜 node_id）

- contribute（自有）：不设 imported_from（cognition_protocol.py:228-239）。
- import_ledger（导入）：设 imported_from=str(src)（:375），保留源 node_id+sig（:378-381）。
故：有 imported_from ＝ 外部吸收候选；无 ＝ 自有贡献。与自有/导入的 status 皆
proposed 无关（status 不是判据）。

## 对齐态（§十·第三安全属性·验签证真不证新）

条目若带 epoch 戳 {plugin_version,round,criteria_registry_hash} 则比对当期注册表
指纹 → aligned/drifted；**无戳（当前现实·epoch 戳尚未进协议）→ unknown-epoch**
（保守·须复验后才吸收）。注册表指纹口径＝state.json objects 的
(id,state,gate_consumer) 排序哈希（与未来 contribute 所戳同口径）。

## 边界（不做什么）

- 只读：不写贡献台账/growth-ledger/任何门禁文件（与 absorption_depth 同纪律）。
- 不裁定：只 surface 候选；转正属人裁（R301+R2），本视图不自动晋级（§十一）。
- 不重验签：完整验签在 sync-from 时发生（用对端 node.json 公钥）；本视图只报
  签名态在场（signed true/false），不重复验签（避免第二真相源）。

## 用法
    python external_absorption.py --view [--root DIR]   # 外部吸收候选视图（默认）
    python external_absorption.py --view --json         # 机器可读
    python external_absorption.py --selftest            # 判别案（内存假数据·不触盘）
"""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import cognition_protocol as CP  # noqa: E402  复用 _load_jsonl 读取器（不重复造轮子）

DEFAULT_ROOT = _HERE.parent
CONTRIB_REL = ("archive", ".contributions.jsonl")


def _registry_fingerprint(root):
    """当期判据注册表指纹：state.json objects 的 (id,state,gate_consumer) 排序哈希。
    state.json 缺/空 → None（对齐降级 stamp-present-registry-unavailable）。"""
    sp = Path(root) / "state.json"
    if not sp.is_file():
        return None
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    objs = st.get("objects") or []
    core = sorted(
        (o.get("id"), o.get("state"), o.get("gate_consumer"))
        for o in objs if isinstance(o, dict)
    )
    if not core:
        return None
    blob = json.dumps(core, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def alignment_state(entry, current_fp):
    """§十 三态对齐（纯函数）：有 epoch 戳→比对指纹；无戳→unknown-epoch。"""
    epoch = entry.get("epoch") or {}
    stamp = epoch.get("criteria_registry_hash")
    if not stamp:
        return "unknown-epoch"
    if current_fp is None:
        return "stamp-present-registry-unavailable"
    return "aligned" if stamp == current_fp else "drifted"


def classify(rows):
    """分流（纯函数）：外部吸收候选（有 imported_from）vs 自有贡献。"""
    external, own = [], []
    for r in rows:
        if not isinstance(r, dict):
            continue
        (external if r.get("imported_from") else own).append(r)
    return external, own


def candidate_view(entry, current_fp):
    """单个外部吸收候选的呈现（溯源＋签名态＋对齐态·纯函数）。"""
    return {
        "id": entry.get("id"),
        "contributor": entry.get("contributor"),
        "source_node": entry.get("node_id") or "(unsigned)",
        "imported_from": entry.get("imported_from"),
        "round": entry.get("round", ""),
        "layer": entry.get("layer"),
        "claim": entry.get("claim", entry.get("id")),
        "signed": bool(entry.get("sig")),
        "status": entry.get("status", "proposed"),
        "alignment": alignment_state(entry, current_fp),
        "internalized": False,  # 外部候选尚未升 growth-ledger；转正属人裁
    }


def build_view(root):
    """读贡献台账→分流→surface 外部吸收候选。只读，零写入。"""
    contrib = Path(root).joinpath(*CONTRIB_REL)
    rows = CP._load_jsonl(contrib) if contrib.is_file() else []
    current_fp = _registry_fingerprint(root)
    external, own = classify(rows)
    cands = [candidate_view(e, current_fp) for e in external]
    by_node, by_layer, by_align = {}, {}, {}
    for c in cands:
        by_node[c["source_node"]] = by_node.get(c["source_node"], 0) + 1
        by_layer[c["layer"]] = by_layer.get(c["layer"], 0) + 1
        by_align[c["alignment"]] = by_align.get(c["alignment"], 0) + 1
    return {
        "schema": "external-absorption-v1",
        "ledger": str(contrib),
        "ledger_exists": contrib.is_file(),
        "total_contributions": len(rows),
        "own_contributions": len(own),
        "external_candidates": len(cands),
        "by_source_node": by_node,
        "by_layer": by_layer,
        "by_alignment": by_align,
        "candidates": cands,
        "note": "外部吸收候选＝导入认知（imported_from）尚未升 growth-ledger；"
                "转正属人裁（R301+R2），本视图不自动晋级。对齐 unknown-epoch＝epoch 戳未进协议。",
    }


def format_view(v):
    lines = []
    lines.append("外部吸收候选视图（external_absorption·只读）")
    lines.append("  台账：%s%s" % (v["ledger"], "" if v["ledger_exists"] else "（不存在）"))
    lines.append("  贡献总数 %d ＝ 自有 %d ＋ 外部吸收候选 %d"
                 % (v["total_contributions"], v["own_contributions"], v["external_candidates"]))
    if v["external_candidates"] == 0:
        lines.append("  外部吸收候选：0（贡献台账无导入条目·桥接通但暂无燃料——"
                     "待对端 publish-node＋sync-from 后有真实导入认知）")
        return "\n".join(lines)
    lines.append("  按源节点：%s" % json.dumps(v["by_source_node"], ensure_ascii=False))
    lines.append("  按层：%s" % json.dumps(v["by_layer"], ensure_ascii=False))
    lines.append("  按对齐态：%s" % json.dumps(v["by_alignment"], ensure_ascii=False))
    lines.append("  候选明细（转正属人裁·不自动晋级）：")
    for c in v["candidates"]:
        lines.append("    - [%s|%s] %s ← %s（%s·签名:%s·对齐:%s）"
                     % (c["layer"], c["status"], c["id"], c["source_node"],
                        c["round"] or "轮未知", "有" if c["signed"] else "无", c["alignment"]))
    return "\n".join(lines)


# ---------------- selftest（内存假数据·不触真实台账） ----------------

def _rep(store, ok, label, detail=""):
    store.append((ok, label, detail))


def selftest():
    out = []
    # 1) classify：imported_from 判别外部 vs 自有
    rows = [
        {"id": "A", "imported_from": "/x/contrib.jsonl", "node_id": "peer1", "sig": "s", "layer": "L2"},
        {"id": "B", "layer": "L1"},  # 自有（无 imported_from）
        {"id": "C", "imported_from": "/y/contrib.jsonl", "layer": "L2"},  # 外部未签名
        "non-dict",
    ]
    ext, own = classify(rows)
    _rep(out, len(ext) == 2 and len(own) == 1, "classify 外部2/自有1",
         "ext=%d own=%d" % (len(ext), len(own)))
    _rep(out, all(r.get("imported_from") for r in ext), "外部皆带 imported_from")

    # 2) alignment_state 三态（纯函数）
    fp = "abc123"
    _rep(out, alignment_state({"epoch": {"criteria_registry_hash": "abc123"}}, fp) == "aligned",
         "对齐 aligned（戳==当期指纹）")
    _rep(out, alignment_state({"epoch": {"criteria_registry_hash": "zzz"}}, fp) == "drifted",
         "对齐 drifted（戳≠当期指纹）")
    _rep(out, alignment_state({"id": "no-stamp"}, fp) == "unknown-epoch",
         "对齐 unknown-epoch（无戳·当前现实）")
    _rep(out, alignment_state({"epoch": {"criteria_registry_hash": "abc"}}, None)
         == "stamp-present-registry-unavailable", "对齐 戳在但注册表不可用")

    # 3) candidate_view 字段齐＋internalized=False（不冒充已内化）
    cv = candidate_view(rows[0], fp)
    _rep(out, cv["source_node"] == "peer1" and cv["signed"] is True
         and cv["internalized"] is False and cv["layer"] == "L2",
         "candidate_view 溯源/签名/未内化齐", json.dumps(cv, ensure_ascii=False))

    # 4) build_view 集成（临时台账·含 state.json 指纹）
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "archive").mkdir()
        ledger = root / "archive" / ".contributions.jsonl"
        ledger.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows[:3]) + "\n",
                          encoding="utf-8")
        (root / "state.json").write_text(json.dumps({"objects": [
            {"id": "M-05", "state": "formal_l1", "gate_consumer": "check_promoted_principles"}]}),
            encoding="utf-8")
        v = build_view(root)
        _rep(out, v["external_candidates"] == 2 and v["own_contributions"] == 1,
             "build_view 外部2/自有1", "ext=%d" % v["external_candidates"])
        _rep(out, v["ledger_exists"] is True and v["total_contributions"] == 3,
             "build_view 台账在场/总数3")
        # 空台账诚实报零（不崩）
        empty_root = Path(td) / "empty"
        (empty_root / "archive").mkdir(parents=True)
        v2 = build_view(empty_root)
        _rep(out, v2["external_candidates"] == 0 and v2["ledger_exists"] is False,
             "空/缺台账诚实报零不崩")

    # 5) format_view 不崩＋关键读数在场
    txt = format_view(v)
    _rep(out, "外部吸收候选 2" in txt and "人裁" in txt, "format_view 读数＋人裁提示在场")

    npass = sum(1 for ok, _, _ in out if ok)
    for ok, label, detail in out:
        print("%s %s%s" % ("PASS" if ok else "FAIL", label, ("  | " + detail) if detail else ""))
    print("selftest: %d/%d PASS" % (npass, len(out)))
    return 0 if npass == len(out) else 1


def main():
    ap = argparse.ArgumentParser(description="跨设备认知回流飞轮·外部吸收候选桥接视图（只读）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--view", action="store_true", help="默认动作")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    v = build_view(a.root)
    print(json.dumps(v, ensure_ascii=False, indent=1) if a.json else format_view(v))
    return 0


if __name__ == "__main__":
    sys.exit(main())