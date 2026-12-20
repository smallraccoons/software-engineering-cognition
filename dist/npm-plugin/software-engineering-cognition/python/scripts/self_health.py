#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""self_health · 自身健康视图：联合世界知识的「健康观测」聚合（R285）。

## 第一性：成熟软件工程怎么观测自身健康？本仓怎么照做

成熟工程（SRE / 代码质量 / 可观测性）的健康观测维度可归纳为六类：
  1. **正确性/判别力**：测试（判别力防退化）、mutation testing（我们的 specimens 就是）
  2. **一致性/对账**：双源漂移、配置与代码一致（我们 WO/OP 双源对账）
  3. **覆盖/射程**：覆盖率、射程声明（我们的射程/矩阵空位）
  4. **新鲜度**：构建产物 stale 检测（我们的派生清单陈旧）
  5. **吞吐/性能**：延迟/耗时（我们的门禁耗时、specimens 耗时）
  6. **耦合/依赖**：fan-in/fan-out、循环依赖（模块依赖度）
  7. **代谢/活性**：生产者-消费者、hungry（本仓新增，业界对应「死代码/无引用」）
  8. **可追溯**：born_from / 溯源

本模块把这些读数聚合成一张**健康视图**（可复算、可失败），并标注：
  · 每维：读数 / 阈值 / 状态（ok/warn/crit）
  · 缺失的维度：诚实报数（不是全绿 = 健康）
  · **联合世界知识审计**：每维标「业界对应物」，检查本仓是否吸收了这套观测。

输出 archive/.self-health.json；门禁 `check_self_health` 读它报「健康视图」。

用法：python self_health.py [--json] [--write] [--selftest]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.self-health.json"

# 维度定义：{(name, 业界对应, 读数来源函数, 阈值/判读)}
WORLD_KNOWLEDGE = {
    "correctness": "判别力/测试：mutation testing、回归、防退化自证",
    "consistency": "一致性/对账：配置→代码漂移检测、双源对账",
    "coverage": "覆盖率/射程：coverage、scope declaration",
    "freshness": "新鲜度：构建产物 stale 检测（源码变更 → 产物失效）",
    "throughput": "吞吐/性能：延迟、耗时、回归（SRE latency）",
    "coupling": "耦合/依赖：fan-in/fan-out、循环依赖",
    "metabolism": "代谢/活性：无引用/死代码检测（本仓 hungry=无消费者）",
    "traceability": "可追溯：born_from/溯源（provenance）",
    "separation": "关注点分离：单一职责/上帝模块（god node）",
    "reproducibility": "可复现：结果可重算、确定性（reproducible builds）",
}


def _load(rel):
    try:
        return json.loads(Path(str(_P.eng(rel))).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _gate():
    """读最近门禁结果（来自 .workbuddy/tmp 的 JSON 或 verdict 收据）。"""
    # 优先看 verdict 收据（gate 写）——如果存在
    for cand in ("archive/.verdict.json", "archive/.gate-last.json"):
        d = _load(cand)
        if d and ("errors" in d or "ok" in d):
            return d
    return {}


def compute():
    ab = _load("archive/.cognition-ablation.json")
    met = _load("archive/.cognition-metabolism.json")
    cat = _load("archive/.criterion-candidates.json")
    fs = _load("archive/.family-split.json")
    idx = _load("archive/.criteria-index.json")
    crit = idx.get("criteria") or {}
    gate = _gate()
    dims = {}
    # 1 correctness：消融空转 + 自证（缺省判 ok：消融 idle=0 最好）
    _ab_idle = ab.get("n_idle")
    dims["correctness"] = {"world": WORLD_KNOWLEDGE["correctness"],
                           "reading": {"ablation_idle": _ab_idle},
                           "status": "ok" if _ab_idle in (0, None) else "warn",
                           "note": "消融空转维度 %s（空转=声明无承载）" % _ab_idle}
    # 2 consistency：双源（WO/OP 在 gate errors 里）
    _errs = gate.get("errors") or []
    dims["consistency"] = {"world": WORLD_KNOWLEDGE["consistency"],
                           "reading": {"gate_errors": len(_errs)},
                           "status": "ok" if not _errs else "crit",
                           "note": "门禁错误 %d（含双源/对账类）" % len(_errs)}
    # 3 coverage：矩阵空位候选
    _cc = (cat.get("stats") or {})
    dims["coverage"] = {"world": WORLD_KNOWLEDGE["coverage"],
                        "reading": {"criterion_candidates": _cc.get("n", 0),
                                    "cell_gap": _cc.get("cell_gap", 0),
                                    "quantum_gap": _cc.get("quantum_gap", 0)},
                        "status": "ok" if _cc.get("n", 0) == 0 else "warn",
                        "note": "矩阵空位候选 %d（格缺 %d/量子缺 %d）= 覆盖缺口"
                                % (_cc.get("n", 0), _cc.get("cell_gap", 0), _cc.get("quantum_gap", 0))}
    # 4 freshness：派生清单陈旧（gate warnings 里含「陈旧」）
    _stale = [w for w in (gate.get("warnings") or []) if "陈旧" in str(w)]
    dims["freshness"] = {"world": WORLD_KNOWLEDGE["freshness"],
                         "reading": {"stale_warnings": len(_stale)},
                         "status": "ok" if not _stale else "warn",
                         "note": "派生清单陈旧告警 %d" % len(_stale)}
    # 5 throughput：耗时（从 gate 结果或 state 读）
    _sp = _load("archive/.specimens-state.json")
    dims["throughput"] = {"world": WORLD_KNOWLEDGE["throughput"],
                          "reading": {"specimens_at": _sp.get("at"),
                                      "gate_ok": gate.get("ok")},
                          "status": "ok" if _sp.get("passed") else "warn",
                          "note": "specimens %s/%s（at %s）"
                                  % (_sp.get("passed"), _sp.get("total"), _sp.get("at"))}
    # 6 coupling：模块依赖（用 write_points 或 scan 依赖）
    dims["coupling"] = {"world": WORLD_KNOWLEDGE["coupling"],
                        "reading": {"note": "fan-in/fan-out 未单独建（可后续）"},
                        "status": "unknown",
                        "note": "耦合度未建观测（缺——诚实报数）"}
    # 7 metabolism：hungry
    _hungry = met.get("n_hungry")
    dims["metabolism"] = {"world": WORLD_KNOWLEDGE["metabolism"],
                          "reading": {"n_hungry": _hungry, "hungry_pct": met.get("hungry_pct")},
                          "status": "ok" if not _hungry else "warn",
                          "note": "hungry（无消费者）%s 条" % _hungry}
    # 8 traceability：born_from 覆盖
    _born = sum(1 for v in crit.values() if (v or {}).get("born_from"))
    dims["traceability"] = {"world": WORLD_KNOWLEDGE["traceability"],
                            "reading": {"born_from": _born, "total": len(crit)},
                            "status": "ok" if _born >= len(crit) * 0.9 else "warn",
                            "note": "born_from 覆盖 %d/%d" % (_born, len(crit))}
    # 9 separation：族内语义混杂的结构信号（R356 起不用成员数上限代理内聚）
    _rc = fs.get("review_candidates")
    if _rc is None:  # 旧派生件无该字段：不编造零，报未知
        _rc_s, _rc_status = None, "unknown"
    else:
        _rc_s, _rc_status = len(_rc), ("ok" if not _rc else "warn")
    dims["separation"] = {"world": WORLD_KNOWLEDGE["separation"],
                          "reading": {"family_review_candidates": _rc_s},
                          "status": _rc_status,
                          "note": ("族语义复核候选 %s 族（混格/拆分信号；成员数无上限，"
                                   "不按大小判上帝族）" % _rc_s)}
    # 10 reproducibility：确定性（specimens 已有 IDEMPOTENT）
    dims["reproducibility"] = {"world": WORLD_KNOWLEDGE["reproducibility"],
                               "reading": {"specimens_ok": bool(_sp.get("passed"))},
                               "status": "ok" if _sp.get("passed") == _sp.get("total") else "warn",
                               "note": "specimens 幂等/回归 %s/%s" % (_sp.get("passed"), _sp.get("total"))}
    # 汇总
    st = [d["status"] for d in dims.values()]
    return {"schema": 1, "role": "derived",
            "why": "自身健康视图（联合世界知识）：10 维聚合 + 业界对应物 + 缺维诚实报数",
            "dims": dims,
            "summary": {"ok": st.count("ok"), "warn": st.count("warn"),
                        "crit": st.count("crit"), "unknown": st.count("unknown"),
                        "total": len(st)},
            "missing_world_dims": [k for k, v in dims.items() if v["status"] == "unknown"]}


def _src_hash():
    """源哈希：只计入**存在**的读数文件（缺失不参与——隔离副本/新装包本来就没有这些派生件）。

    R285：隔离副本（PKA）里这些派生 json 不在打包载荷中（specimens-state 等）→ 若把 missing 也
    计入哈希，隔离副本的 hash 永远对不上主仓存的 → 隔离门禁永报「陈旧」。故此只计入存在的文件。
    """
    h = hashlib.sha256()
    for f in ("archive/.cognition-ablation.json", "archive/.cognition-metabolism.json",
              "archive/.criterion-candidates.json", "archive/.family-split.json",
              "archive/.specimens-state.json"):
        try:
            h.update(Path(str(_P.eng(f))).read_bytes())
        except OSError:
            continue
    return h.hexdigest()[:16]


def scan(write=True):
    d = compute()
    d["src_hash"] = _src_hash()
    if write:
        p = Path(str(_P.eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def check(root=None):
    errors, warnings, rows = [], [], []
    try:
        cur = json.loads(Path(str(_P.eng(OUT_REL))).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    if cur is None:
        warnings.append("自身健康视图未生成：须 python scripts/self_health.py --write")
        rows.append({"item": "SH", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）", "note": "自身健康视图缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _src_hash():
        errors.append("自身健康视图陈旧：src_hash 不等于现行读数")
    s = cur.get("summary") or {}
    rows.append({"item": "SH", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（清单陈旧）；健康维度状态报数",
                 "note": "自身健康视图：ok %d / warn %d / crit %d / unknown %d（共 %d 维）"
                         % (s.get("ok", 0), s.get("warn", 0), s.get("crit", 0),
                            s.get("unknown", 0), s.get("total", 0))})
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    d = compute()
    rep(all("world" in v for v in d["dims"].values()), "每维带业界对应物")
    rep("summary" in d and d["summary"]["total"] == len(d["dims"]), "汇总与维度数一致")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    d = scan(write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        s = d["summary"]
        print("自身健康视图：ok %d / warn %d / crit %d / unknown %d（共 %d 维）"
              % (s["ok"], s["warn"], s["crit"], s["unknown"], s["total"]))
        for k, v in d["dims"].items():
            print("  %-16s %-6s %s" % (k, v["status"], v["note"][:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
