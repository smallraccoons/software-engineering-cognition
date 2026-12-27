#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reuse_engagement · 复用参与机制（真吸收「复用段」非实例修复 · R467）。

第一性根因（实测·非推断）
--------------------------
真吸收率 absorbed=0。深度辨析发现：复用**确实在发生**——16 条认知（C-348~C-364）
在 19 个 PIL decision 中各被引用恰好 1 次（reuse=1·stage1），但**零条达 reuse≥2**。
复用段（案例→比较→推广→转正）结构性死锁。二因：

  ① 广度·消费记录通道窄：仅 practice_loop（PIL 实践任务）的 reuse_refs 记消费；
     治理/认知轮（主决策面）的真实消费**无记录通道**，702/718 认知从未被引用。
  ② 深度·无复用候选surfacing：一次性用过的认知**不被 surfaced 为复用候选**，
     reuse=1 永不被推向 ≥2（比较）→≥3（推广），停在「一」（案例＝未内化）。

第一性
------
真吸收 = 落地消费 ∧ 评价使用 ∧ 实践考好（复用）。本模块闭合「实践考好」段：
让认知**可被检索（--candidates）、可被再应用并记录消费（--record）**，
驱动 案例→比较→推广→转正。不新造竞争系统：消费计数由 absorption_depth.scan
并入复用计数（与 PIL reuse_refs 同源同口径），候选 surfacing 复用 absorption_depth 行。

纪律（反通胀·fail-closed）
--------------------------
  - --record 是唯一写入口（append-only reuse-engagement.jsonl）；认知必须在
    growth-ledger 存在、decision 非空——不记假复用（与 practice_loop R387 同硬线）。
  - 计数按 (认知, decision) 去重：同一决策应用同一认知＝一次接触，防刷数。
  - 只读视图不写门禁文件；候选 surfacing 诚实（dormant 主体如实报，不假装可复用）。

用法：
    python reuse_engagement.py --record --cognition M-xxx --decision "在哪个决策应用了它" \
            [--round Rxxx] [--evidence "可核证据"] [--observer assistant]
    python reuse_engagement.py --candidates            # 复用候选surfacing（推复用段）
    python reuse_engagement.py --selftest              # 判别案（临时根·不碰真实台账）
"""
from __future__ import annotations

import sys
import re
import json
import argparse
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import practice_loop as PL  # noqa: E402  复用 _ref_exists/_round，不重复造轮子

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
REUSE_LEDGER_REL = "archive/governance/reuse-engagement.jsonl"

REF_RE = re.compile(r"^[NMDCR]-\d+$")


def _now():
    try:
        return PL._now()
    except Exception:  # noqa: BLE001
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()


def _ledger_path(root):
    return Path(root) / REUSE_LEDGER_REL


def _load_events(root):
    p = _ledger_path(root)
    events = []
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return events
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # fail-closed：坏行跳过不中断（与台账同纪律）
    return events


def record(root, cognition, decision, round_=None, evidence="", observer="assistant"):
    """消费记录入口（超越 PIL·治理/认知轮等广义决策面）。

    fail-closed：认知必须在 growth-ledger 存在、decision 非空——不记假复用。
    返回写入的事件 dict。
    """
    root = Path(root)
    cog = str(cognition or "").strip()
    if not REF_RE.match(cog):
        raise ValueError("cognition=%s 非法：须为 N/M/D/C/R-编号" % (cognition,))
    if not PL._ref_exists(root, cog):
        raise ValueError("cognition=%s 不在 growth-ledger：不得记录不存在认知的消费" % (cog,))
    dec = str(decision or "").strip()
    if not dec:
        raise ValueError("decision 不得为空：消费记录须写明在哪个决策应用了它（反假复用）")
    ev = {"event": "reuse_engagement", "cognition": cog, "decision": dec,
          "round": round_ if round_ else PL._round(root),
          "evidence": str(evidence or "").strip(),
          "observer": str(observer or "").strip(), "at": _now()}
    p = _ledger_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def count_engagement(root):
    """reuse-engagement 事件流 → {认知: 消费计数}。

    按 (认知, decision) 去重：同一决策应用同一认知＝一次接触（防单决策刷数）。
    """
    seen = set()
    counts = {}
    for e in _load_events(root):
        if e.get("event") != "reuse_engagement":
            continue
        cog = e.get("cognition")
        dec = str(e.get("decision") or "").strip()
        if not isinstance(cog, str) or not REF_RE.match(cog):
            continue
        key = (cog, dec)
        if key in seen:
            continue
        seen.add(key)
        counts[cog] = counts.get(cog, 0) + 1
    return counts


def _rank_candidates(rows, limit=40):
    """复用候选排序（纯函数·不触盘）。复用 absorption_depth 行（含并入后消费计数）。

    accumulate：reuse=1 → 推 ≥2（stage2·比较）——距真吸收最近，按年龄降序（等复用最久优先）。
    generalize：reuse≥2 → 推 ≥3（stage3·转正/推广）——按复用次数降序。
    dormant：reuse=0（主体·诚实报数，不假装可复用）。
    """
    accumulate = [r for r in rows if int(r.get("count", 0)) == 1]
    generalize = [r for r in rows if int(r.get("count", 0)) >= 2]
    dormant = [r for r in rows if int(r.get("count", 0)) == 0]
    accumulate.sort(key=lambda r: -(r.get("age_rounds") if r.get("age_rounds") is not None else -1))
    generalize.sort(key=lambda r: -int(r.get("count", 0)))
    return {"accumulate": accumulate[:limit], "accumulate_total": len(accumulate),
            "generalize": generalize[:limit], "generalize_total": len(generalize),
            "dormant_total": len(dormant)}


def candidates(root, limit=40):
    """复用候选surfacing（推复用段）。复用 absorption_depth.scan（已并入 engagement 消费）。"""
    import absorption_depth as AD  #  lazy import 避免循环依赖（AD.scan 亦 lazy import 本模块）
    rep = AD.scan(root)
    c = _rank_candidates(rep.get("rows", []), limit)
    c["current_round"] = (rep.get("summary") or {}).get("current_round")
    return c


def format_candidates(c):
    out = []
    out.append("复用候选（推复用段 · 案例→比较→推广→转正 · R467 复用参与机制）")
    cr = c.get("current_round")
    out.append("当前轮：%s" % (("R%d" % cr) if cr is not None else "unknown"))
    out.append("")
    out.append("[accumulate] reuse=1 → 推 ≥2（stage2·比较）— %d 条：" % c["accumulate_total"])
    for r in c["accumulate"]:
        age = r.get("age_rounds")
        er = r.get("entry_round")
        out.append("  %-8s 生R%-5s 龄%s轮" % (r.get("ref"), er if er is not None else "?",
                                              age if age is not None else "?"))
    out.append("")
    out.append("[generalize] reuse≥2 → 推 ≥3（stage3·转正）— %d 条：" % c["generalize_total"])
    for r in c["generalize"]:
        out.append("  %-8s 复用 %d 次" % (r.get("ref"), int(r.get("count", 0))))
    out.append("")
    out.append("[dormant] 未复用（reuse=0）— %d 条（主体·详见 absorption_depth --view）"
               % c["dormant_total"])
    return "\n".join(out)


def selftest():
    rows = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        gov = root / "archive" / "governance"
        gov.mkdir(parents=True)
        (gov / "growth-ledger.md").write_text(
            "**M-900（R100）**：测试认知甲\n\n**C-901（R120）**：测试认知乙\n",
            encoding="utf-8")
        # ① 合法消费记录成功
        try:
            ev = record(root, "M-900", "在决策X中应用", round_="R130")
            rows.append(("合法消费记录成功", ev.get("cognition") == "M-900" and ev.get("round") == "R130"))
        except Exception:  # noqa: BLE001
            rows.append(("合法消费记录成功", False))
        # ② 不存在认知被拒（fail-closed）
        try:
            record(root, "M-999", "某决策")
            rows.append(("不存在认知被拒", False))
        except ValueError:
            rows.append(("不存在认知被拒", True))
        # ③ 空 decision 被拒（反假复用）
        try:
            record(root, "M-900", "   ")
            rows.append(("空decision被拒", False))
        except ValueError:
            rows.append(("空decision被拒", True))
        # ④ 非法编号被拒
        try:
            record(root, "XX-1", "某决策")
            rows.append(("非法编号被拒", False))
        except ValueError:
            rows.append(("非法编号被拒", True))
        # ⑤ 按 (认知,decision) 去重：X + Y + Y(重) = 2
        record(root, "M-900", "决策Y", round_="R131")
        record(root, "M-900", "决策Y", round_="R131")
        c = count_engagement(root)
        rows.append(("(认知,decision)去重·M-900=2", c.get("M-900") == 2 and "C-901" not in c))
        # ⑥ 候选排序（纯函数·假行）
        fake = [
            {"ref": "M-1", "count": 1, "age_rounds": 50, "entry_round": 80},
            {"ref": "M-2", "count": 1, "age_rounds": 10, "entry_round": 120},
            {"ref": "C-3", "count": 2, "age_rounds": 5, "entry_round": 125},
            {"ref": "C-4", "count": 0, "age_rounds": 30, "entry_round": 100},
        ]
        rc = _rank_candidates(fake)
        rows.append(("accumulate按龄降序[M-1,M-2]", [r["ref"] for r in rc["accumulate"]] == ["M-1", "M-2"]))
        rows.append(("generalize surfacing[C-3]", [r["ref"] for r in rc["generalize"]] == ["C-3"]))
        rows.append(("dormant计数=1", rc["dormant_total"] == 1))
    ok = all(c for _, c in rows)
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description="R467 复用参与机制（真吸收复用段非实例修复）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--record", action="store_true", help="记录一次真实消费（fail-closed）")
    ap.add_argument("--cognition", default="", help="被消费的认知编号（N/M/D/C/R）")
    ap.add_argument("--decision", default="", help="在哪个决策/任务中应用了它")
    ap.add_argument("--round", default="", help="轮号（缺省取 state.json.round）")
    ap.add_argument("--evidence", default="", help="可核证据")
    ap.add_argument("--observer", default="assistant", help="观察者")
    ap.add_argument("--candidates", action="store_true", help="复用候选surfacing（推复用段）")
    ap.add_argument("--selftest", action="store_true", help="判别案（临时根·不碰真实台账）")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        return 0 if ok else 1
    if a.record:
        ev = record(a.root, a.cognition, a.decision, round_=(a.round or None),
                    evidence=a.evidence, observer=a.observer)
        print(json.dumps(ev, ensure_ascii=False, indent=1))
        return 0
    if a.candidates:
        print(format_candidates(candidates(a.root)))
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())