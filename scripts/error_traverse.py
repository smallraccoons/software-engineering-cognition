#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""error_traverse · 历史错误类型遍历器（R302：错误类型→制度性缺陷→源机制）。

## 第一性：为什么要「遍历错误」

R216–R301 共 72 条 D 条（缺陷），写法各异（症状层）——但**没有「错误类型」这个载体**：
每轮修完就忘，下一轮再犯同一类（R291「阈值无依据」→ R301「阈值无依据 41/49」就是同一类两次）。
把「错误」从「逐条症状」升成「类型」，才能**批量找制度性缺陷**（不是每轮逐条碰运气）。

## 遍历链（三层）

1. **错误类型**：从 growth-ledger 的 D 条抽根因形态（按关键词簇归到 5 类）：
   A 判据量错配（代理量当物理量） / B 数据-派生不同步 / C 口径不一致 / D 发现被动 / E 硬编码拍数
2. **制度性缺陷**：每类对应「哪种制度缺失」——由「有没有防复发判据（guard=EXIT=1 才是真防复发）」
   判定：有 EXIT=1 判据 = 制度已补；只有 WARN/无 = **制度性缺口**
3. **源机制**：同一类的「源」（为什么会反复）——如「阈值没有『依据』这个物理量」→ 源机制=依据体检；
   「判据量/物理量无对应」→ 源机制=量纲声明对账。

## 判据（可失败）
- 每类错误必须指明「防复发判据」；无 = 制度性缺口（报 WARN）
- 【只报数不编造】类型/判据的对应是**可复算的**（读 criteria-index 的 guard 字段）

## 用法
    python scripts/error_traverse.py [--json] [--write]
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

# R304：**复用 cogledger 的 7 态生命周期**（不新造轮子）——基线=STATES。
try:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cogledger import STATES as _STATES
except Exception:
    _STATES = ("baseline", "open", "adjudicated", "landed", "verified", "waived", "retired")

# 5 类（根因形态）→ 关键词簇 + 候选防复发判据（来自 criteria-index 的 guard）
_CLASSES = [
    {"id": "A", "name": "判据量错配（代理量当物理量）",
     "keys": ("错配", "代理量", "判据量", "量纲"),
     "guards": ("check_judge_quantum", "check_threshold_basis", "check_round_closure")},
    {"id": "B", "name": "数据-派生不同步（漏登记/漏刷新/全量）",
     "keys": ("漏登记", "SELF_OUTPUTS", "派生", "不同步", "刷新", "全量"),
     "guards": ("check_self_outputs", "check_dep_observe")},
    {"id": "C", "name": "口径不一致（同一物两个尺子）",
     "keys": ("口径", "两个尺子", "混为一谈", "手刷"),
     "guards": ("check_members_basis", "check_counter_map")},
    {"id": "D", "name": "发现被动（缺批量发现）",
     "keys": ("被动", "看错目录", "误记", "未验证", "推测"),
     "guards": ("check_meta_probe", "check_round_closure")},
    {"id": "E", "name": "硬编码/拍数（无依据）",
     "keys": ("无依据", "拍数", "硬编码", "阈值"),
     "guards": ("check_threshold_basis",)},
]


def _load(root):
    # R302：archive/.criteria-index.json 是**引擎资产**（ENGINE 域）不是状态——不能用 root 拼（SS 作用域错配）。
    try:
        import paths as _P
        return json.loads(_P.eng("archive", ".criteria-index.json").read_text(encoding="utf-8")).get("criteria") or {}
    except Exception:
        return {}


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    t = (root / "archive" / "governance" / "growth-ledger.md").read_text(encoding="utf-8", errors="ignore") if (root / "archive" / "governance" / "growth-ledger.md").is_file() else ""
    crit = _load(root)
    # R303：生命周期处置登记（.error-traverse-disposition.json）；无 = 全 open
    _dispositions = {}
    try:
        import paths as _P2
        _dispositions = (json.loads(_P2.eng("archive", ".error-traverse-disposition.json").read_text(encoding="utf-8")) or {}).get("dispositions") or {}
    except Exception:
        _dispositions = {}
    # 1) D 条（缺陷）
    d_rows = re.findall(r"\*\*D-(\d+)（R(\d+)）\*\*[：:]([^\n]{0,200})", t)
    # 2) 按类归类
    classes = []
    for c in _CLASSES:
        hits = []
        for did, rr, body in d_rows:
            if any(k in body for k in c["keys"]):
                hits.append({"d": did, "round": rr})
        # 3) 该类的防复发判据（guard 是否 EXIT=1）
        gs = []
        for g in c["guards"]:
            v = crit.get(g) or {}
            gs.append({"criterion": g, "guard": str(v.get("guard") or "")[:50],
                       "exists": g in crit,
                       # R302：guard「会判红」= EXIT=1 / ERROR（两种写法都有，只认 EXIT=1 会误判）
                       "hard": any(k in str(v.get("guard") or "") for k in ("EXIT=1", "ERROR"))})
        has_hard = any(g["hard"] for g in gs)
        # R302：源机制（为什么会反复）——每类一句
        _SRC = {
            "A": "判据量↔物理量 无声明对账（量纲）",
            "B": "派生链对账不自动（源→派生 的对应没机检）",
            "C": "同一物两个尺子（口径声明无权威）",
            "D": "发现机制只在被动触发（探针不提前）",
            "E": "阈值无依据载体（阈值↔依据 的对应没机检）",
        }
        _has_any = any(g["exists"] for g in gs)
        _state = "已补(判红)" if has_hard else ("观测面(只WARN)" if _has_any else "缺口(无判据)")
        # R304：**复用 cogledger 的 7 态生命周期**（不新造三态 closed/waived/open）——
        #   STATES = baseline|open|adjudicated|landed|verified|waived|retired
        #   A/B/C 有 EXIT=1/ERROR 判据 → landed（已落位/有防复发）
        #   D/E waive 登记 → waived（挂账带 due）
        #   无处置 → open；已退役 → retired
        _disp = _dispositions.get(c["id"]) or {}
        _d = _disp.get("disposition")
        if _d == "retired":
            _life = "retired"
        elif has_hard:
            _life = "landed"
        elif _d in ("waive", "waived"):
            _life = "waived"
        elif _d == "adjudicated":
            _life = "adjudicated"
        else:
            _life = "open"
        classes.append({"class": c["id"], "name": c["name"], "n_defects": len(hits),
                        "defects": hits[:8], "guards": gs,
                        "源机制": _SRC.get(c["id"], ""),
                        "制度状态": _state,
                        "lifecycle": _life,
                        "disposition": _disp,
                        "制度已补": has_hard})
    return {"n_d": len(d_rows), "classes": classes}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    a = ap.parse_args(argv)
    r = scan(a.root)
    if a.write:
        (Path(a.root) / "archive" / ".error-traverse.json").write_text(
            json.dumps({"schema": 1, "why": "R302 错误类型遍历：错误类型→制度性缺陷→防复发状态", **r},
                       ensure_ascii=False, indent=1), encoding="utf-8")
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("D 条 %d｜错误类型 %d 类" % (r["n_d"], len(r["classes"])))
        for c in r["classes"]:
            print("  [%s] %s｜缺陷 %d 条｜%s" % (c["class"], c["name"], c["n_defects"], c.get("制度状态", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
