#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""absorption_depth · R464 机制① 吸收深度追踪（1-2-3 渐进吸收）。

认知原理（道生一，一生二三，三生万物）——认知吸收的三阶段：

    一＝案例    一次实践产一个认知候选（分辨·必生成）   复用 0-1 → stage1
    二＝比较    两次实践比较异同（统合·必归并）         复用 2   → stage2
    三＝验证推广 三次实践验证可复现（演绎 generalize·必反哺） 复用 ≥3  → stage3
                （≥3 触发 R301 三阶段转正验证）

真缺口（R464 勘察确认）：既有机制只有**事后复用计数**——
cogledger.from_decisions（"at 是复用计数 3/3"）与 practice_loop.decide()
的 reuse_refs（跨任务复用证据）——**没有过程向阶段追踪**，
更没有「停在案例阶段＝未内化」检测。本模块补这个缺口，不新造竞争系统：
复用事件直接复用 practice_loop 的台账读取（_events/_clean_list），
认知全集直接取 growth-ledger 行首条目（与 practice_loop._ref_exists 同源格式）。

本模块是**只读派生视图**：不写任何台账/视图/门禁文件，不改任何既有文件。

术语域前缀：本模块凡「吸收/复用/stage」＝台账认知吸收（stage 域），与
absorption_audit 的「世界知识吸收 L0-L5」（机理定级域）相别；「承重」指
absorption_audit 的 bearing 旗标，非拓扑承重。

判定口径（fail-closed·不伪造·反通胀）：
  - 复用计数 = decision 事件 reuse_refs 中出现该认知引用的**事件数**
    （同一事件内去重，防单事件刷数）；accepted/rejected 都算（都是真实实践接触）。
  - cognition_ref 是认知的**出生事件**（一＝案例的"产"），不是复用，不计入。
  - reuse_refs 中的 PR-编号是跨任务复用，不是认知引用，单列参考、不计阶段。
  - 引用了但 growth-ledger 里不存在的编号（假/漂移引用）：诚实列 dangling，不计入吸收。
  - 年龄判定：growth-ledger 条目轮号 Ryyy 与当前轮（state.json.round）之差；
    轮号解析不了（如「补记/补正」条目无轮号）→ age=unknown，**不硬报**。
  - 卡住 WARN（不是 ERROR——生长性维度不冒充全覆盖·反通胀）：
    stage1 且复用计数仍为 0 且年龄 ≥ STALE_ROUNDS(20) 轮。
    新近记录（<20 轮）stage1 是正常的（案例刚生，尚未到比较期），不报。
    stuck 范围限定：年龄卡住——不论回流态（含已回流）；与 absorption_engagement
    的 red_dormant_stuck（休眠卡住＝dormant∧年龄卡住）是更窄子集，同名不同口径。

用法：
    python absorption_depth.py --view [--root DIR]   # 吸收深度总览（每认知一行＋汇总）
    python absorption_depth.py --view --json         # 机器可读
    python absorption_depth.py --selftest            # 判别案（内存假数据，不碰真实台账）
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import practice_loop as PL  # noqa: E402  复用 _events/_clean_list/_round，不重复造轮子

GROWTH_REL = PL.GROWTH_REL  # archive/governance/growth-ledger.md（与 practice_loop 同源）

# 行首认知条目：兼容三种实测形态——
#   **N-214（R228）**：…      **R-219**（R246）：…      **M-153（R245 补记）**：…
# 第3组贪婪到第一个右括号前，再在其中搜 R\d+；搜不到＝轮号 unknown（不硬报）。
# R469 覆盖修复：容忍 `- `/`* ` 列表前缀（529 条早期列表形态条目此前不可见；
# 「- 见 **X-nnn**」类引用行与非条目缩进仍不匹配，防过配）。
# R493 单源化：形态常量迁 practice_loop（与 GROWTH_REL 同居·_ref_exists 共用），
# 此处再导出——防形态枚举双源漂移（_ref_exists 旧 ^\*\* 形态漏列表条目之前科）。
ENTRY_RE = PL.ENTRY_RE
ROUND_IN_TAIL_RE = re.compile(r"R(\d+)")
REF_RE = re.compile(r"^(?:N|M|D|C|R)-\d+$")
PR_RE = re.compile(r"^PR-\d+$")

STALE_ROUNDS = 20  # 条目轮号早于当前轮 ≥20 轮仍零复用 → 卡住候选（WARN）


# ---------------- 纯函数（selftest 用内存假数据直接打） ----------------

def stage_of(count):
    """复用计数 → 吸收阶段：0-1=案例(stage1)，2=比较(stage2)，≥3=验证推广(stage3)。"""
    count = int(count)
    if count >= 3:
        return 3
    if count == 2:
        return 2
    return 1


def parse_round(s):
    """'R452'/'452' → 452；解析不了 → None（不伪造当前轮）。"""
    m = re.search(r"(\d+)", str(s or ""))
    return int(m.group(1)) if m else None


def parse_growth_entries(text):
    """growth-ledger 文本 → {ref: 轮号int 或 None}。行首 **X-nnn 条目才算全集
    （R469：容忍 `- `/`* ` 列表前缀；`- borrowed_from:` 等引用行与
    `- 见 **X-nnn**` 类非条目行不算）。重复编号取首次出现（实测无重复，有也不编）。"""
    entries = {}
    for m in ENTRY_RE.finditer(text or ""):
        ref = "%s-%s" % (m.group(1), m.group(2))
        if ref in entries:
            continue
        rm = ROUND_IN_TAIL_RE.search(m.group(3))
        entries[ref] = int(rm.group(1)) if rm else None
    return entries


def count_reuse(events):
    """decision 事件流 → (认知引用计数, PR引用计数, 非法元素)。
    同一事件内同一引用去重（一个实践事件=一次复用接触）。"""
    counts, pr_counts, bad = {}, {}, []
    for e in events:
        if e.get("event") != "decision":
            continue
        seen = set()
        for rr in PL._clean_list(e.get("reuse_refs")):
            if rr in seen:
                continue
            seen.add(rr)
            if REF_RE.match(rr):
                counts[rr] = counts.get(rr, 0) + 1
            elif PR_RE.match(rr):
                pr_counts[rr] = pr_counts.get(rr, 0) + 1
            else:
                bad.append({"event_id": e.get("id"), "ref": rr})
    return counts, pr_counts, bad


def compute_absorption(entries, reuse_counts, current_round, stale_rounds=STALE_ROUNDS,
                       gv_map=None):
    """认知全集 × 复用计数 → 每认知吸收行 + 汇总。纯函数，不触盘。

    entries: {ref: 轮号int|None}（growth-ledger 全集）
    reuse_counts: {ref: 计数}（只含全集内引用；调用方负责剔除 dangling）
    gv_map: {ref: {"grades": […], "refs": […]}}（R468 认知→GV 映射·验证环消费；
        None＝不消费，gv 读数诚实报 0——验证站结论进吸收度量，脱钩修复）。
    卡住（WARN 候选）＝ stage1 且复用计数==0 且年龄已知且 ≥ stale_rounds。
    年龄判不了（条目无轮号 / 当前轮未知）→ age_state=unknown，不报卡住。
    """
    rows = []
    for ref in sorted(entries):
        entry_round = entries[ref]
        count = int(reuse_counts.get(ref, 0))
        stage = stage_of(count)
        if entry_round is None or current_round is None:
            age, age_state = None, "unknown"
        else:
            age = current_round - entry_round
            age_state = "stale" if age >= stale_rounds else ("fresh" if age >= 0 else "future")
        stuck = (stage == 1 and count == 0 and age_state == "stale")  # 年龄卡住（不论回流态·含已回流）
        gv = (gv_map or {}).get(ref) or {}
        grades = gv.get("grades") or []
        rows.append({"ref": ref, "entry_round": entry_round, "count": count,
                     "stage": stage, "age_rounds": age, "age_state": age_state,
                     "stuck": stuck,
                     "gv_verified": bool(gv), "gv_practice": "practice" in grades})
    summary = {
        "refs_total": len(rows),
        "refs_with_reuse": sum(1 for r in rows if r["count"] > 0),
        "stage_counts": {str(s): sum(1 for r in rows if r["stage"] == s) for s in (1, 2, 3)},
        "stuck_warn": sum(1 for r in rows if r["stuck"]),
        # 参考信息：stage1 但已有 1 次复用（按任务口径不 WARN，但如实报数）
        "stage1_with_one_reuse_stale": sum(
            1 for r in rows if r["stage"] == 1 and r["count"] == 1 and r["age_state"] == "stale"),
        "age_known": sum(1 for r in rows if r["age_state"] != "unknown"),
        "age_unknown": sum(1 for r in rows if r["age_state"] == "unknown"),
        "current_round": current_round,
        # R468 验证环消费：GV 验证结果进吸收读数（认知→GV 映射·脱钩修复）
        "gv_verified_refs": sum(1 for r in rows if r["gv_verified"]),
        "gv_practice_refs": sum(1 for r in rows if r["gv_practice"]),
        "gv_dangling": {cid: info for cid, info in sorted((gv_map or {}).items())
                        if cid not in entries},
    }
    return rows, summary


# ---------------- 真实数据扫描（只读） ----------------

def scan(root):
    root = Path(root)
    growth_p = root / GROWTH_REL
    try:
        text = growth_p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""  # fail-closed：台账缺失→全集为空，诚实报 0，不编造
    entries = parse_growth_entries(text)
    events, bad_lines = PL._events(root)
    counts, pr_counts, bad_refs = count_reuse(events)
    # R467 复用参与：并入 reuse_engagement 消费（广义决策面·超越 PIL 窄通道）
    try:
        import reuse_engagement as RE
        eng_counts = RE.count_engagement(root)
    except Exception:  # noqa: BLE001
        eng_counts = {}
    combined = dict(counts)
    for ref, n in eng_counts.items():
        combined[ref] = combined.get(ref, 0) + n
    # R468 验证环合拢：吸收度量消费 growth_verification 验证结果（认知→GV 映射）
    try:
        import growth_verification as GV
        gv_map = GV.cognition_map(root)
    except Exception:  # noqa: BLE001
        gv_map = {}
    # 假/漂移引用：reuse_refs 里出现但 growth-ledger 全集中没有 → 不计入吸收，诚实列出
    dangling = {r: c for r, c in sorted(combined.items()) if r not in entries}
    counts_in = {r: c for r, c in combined.items() if r in entries}
    current_round = parse_round(PL._round(root))  # state.json.round；缺/坏→None→年龄全 unknown
    rows, summary = compute_absorption(entries, counts_in, current_round, gv_map=gv_map)
    return {"root": str(root), "rows": rows, "summary": summary,
            "dangling_refs": dangling, "pr_reuse": pr_counts,
            "bad_ref_elements": bad_refs, "bad_ledger_lines": bad_lines,
            "engagement_reuse": eng_counts, "gv_map": gv_map,
            "growth_ledger_present": bool(text)}


# ---------------- 输出 ----------------

def format_view(rep):
    s = rep["summary"]
    out = []
    out.append("吸收深度总览（1-2-3 渐进吸收 · R464 机制① · 只读派生）")
    out.append("当前轮：%s%s" % (
        ("R%d" % s["current_round"]) if s["current_round"] is not None else "unknown（state.json 缺/坏）",
        "" if rep["growth_ledger_present"] else "  ⚠ growth-ledger 缺失→全集空"))
    out.append("认知全集 %d 条｜有复用 %d 条｜stage1=%d stage2=%d stage3=%d｜年龄卡住WARN(含已回流)=%d"
               % (s["refs_total"], s["refs_with_reuse"],
                  s["stage_counts"]["1"], s["stage_counts"]["2"], s["stage_counts"]["3"],
                  s["stuck_warn"]))
    out.append("年龄判定：已知 %d / unknown %d｜stage1且已1次复用(陈旧,参考不WARN)=%d"
               % (s["age_known"], s["age_unknown"], s["stage1_with_one_reuse_stale"]))
    out.append("GV验证消费（R468·认知→GV映射·验证环合拢）：verified=%d｜practice级=%d｜dangling=%d"
               % (s.get("gv_verified_refs", 0), s.get("gv_practice_refs", 0),
                  len(s.get("gv_dangling") or {})))
    if rep["dangling_refs"]:
        out.append("dangling 引用（不在 growth-ledger，不计入）：%s"
                   % json.dumps(rep["dangling_refs"], ensure_ascii=False))
    if rep["pr_reuse"]:
        out.append("PR 跨任务复用（参考信息，不计认知阶段）：%d 个任务被引用"
                   % len(rep["pr_reuse"]))
    out.append("")
    out.append("%-10s %-8s %-6s %-7s %-8s %s" % ("ref", "entry_R", "count", "stage", "age", "state"))
    # 明细：有复用或卡住的在前，其余按年龄降序（全量列出，不截断——全集就是全集）
    rows = sorted(rep["rows"], key=lambda r: (-r["count"], -r["stuck"],
                                              -(r["age_rounds"] if r["age_rounds"] is not None else -1)))
    for r in rows:
        state_cell = r["age_state"]
        if r.get("gv_practice"):
            state_cell += "·GV-practice"
        elif r.get("gv_verified"):
            state_cell += "·GV"
        out.append("%-10s %-8s %-6d %-7d %-8s %s%s" % (
            r["ref"],
            ("R%d" % r["entry_round"]) if r["entry_round"] is not None else "unknown",
            r["count"], r["stage"],
            ("%d轮" % r["age_rounds"]) if r["age_rounds"] is not None else "unknown",
            "STUCK-WARN " if r["stuck"] else "",
            state_cell))
    return "\n".join(out)


# ---------------- 自测（判别案；临时根/内存假数据，绝不碰真实台账） ----------------

def selftest():
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    # ① 阶段判别（内存假数据）
    rep(stage_of(0) == 1 and stage_of(1) == 1, "复用0-1→stage1（案例）")
    rep(stage_of(2) == 2, "复用2→stage2（比较）")
    rep(stage_of(3) == 3 and stage_of(7) == 3, "复用≥3→stage3（验证推广/转正触发）")

    # ② 卡住判别（内存假数据，当前轮 R452）
    fake_entries = {
        "C-100": 400,   # 陈旧·零复用 → 应 WARN
        "C-101": 450,   # 新近·零复用 → 不应 WARN（正常案例期）
        "C-102": None,  # 轮号判不了 → unknown，不硬报
        "C-103": 390,   # 陈旧·1次复用 → stage1，按口径不 WARN（参考报数）
    }
    fake_counts = {"C-103": 1, "C-999": 5}  # C-999 全集外（假引用）→ 不计入
    r, s = compute_absorption(fake_entries, {k: v for k, v in fake_counts.items()
                                             if k in fake_entries}, 452)
    by = {x["ref"]: x for x in r}
    rep(by["C-100"]["stage"] == 1 and by["C-100"]["stuck"] is True, "陈旧stage1(复用0)→WARN")
    rep(by["C-101"]["stage"] == 1 and by["C-101"]["stuck"] is False, "新近stage1→不WARN")
    rep(by["C-102"]["age_state"] == "unknown" and by["C-102"]["stuck"] is False,
        "年龄判不了→unknown不硬报")
    rep(by["C-103"]["stuck"] is False and s["stage1_with_one_reuse_stale"] == 1,
        "陈旧stage1但已1次复用→不WARN（参考报数）")
    rep("C-999" not in by, "假引用（全集外）不计入吸收")
    rep(s["stuck_warn"] == 1, "汇总卡住WARN计数=1")

    # ②b R468 GV 验证消费判别（内存假数据·认知→GV 映射·验证环合拢）
    fake_gv = {"C-100": {"grades": ["practice"], "refs": ["S/s1"]},
               "C-103": {"grades": ["mechanism"], "refs": ["S/s2"]},
               "C-999": {"grades": ["practice"], "refs": ["S/s3"]}}  # 全集外→dangling
    r_gv, s_gv = compute_absorption(fake_entries, {}, 452, gv_map=fake_gv)
    by_gv = {x["ref"]: x for x in r_gv}
    rep(by_gv["C-100"]["gv_verified"] is True and by_gv["C-100"]["gv_practice"] is True,
        "GV映射practice级→行标记gv_practice")
    rep(by_gv["C-103"]["gv_verified"] is True and by_gv["C-103"]["gv_practice"] is False,
        "GV映射mechanism级→verified但非practice（分等诚实）")
    rep(by_gv["C-101"]["gv_verified"] is False, "无映射→未验证（不冒充）")
    rep(s_gv["gv_verified_refs"] == 2 and s_gv["gv_practice_refs"] == 1,
        "汇总GV消费计数（全集外不计入行）")
    rep("C-999" in (s_gv.get("gv_dangling") or {}), "GV映射dangling诚实列出")
    r_nogv, s_nogv = compute_absorption(fake_entries, {}, 452)
    rep(s_nogv["gv_verified_refs"] == 0 and not (s_nogv.get("gv_dangling") or {}),
        "无gv_map→诚实报0（不冒充消费）")

    # ②c R469 列表前缀覆盖判别（内存文本·parse_growth_entries 直打）
    _txt = ("**C-372（R468）**：粗体形态条目\n"
            "- **C-01**（R5）：列表前缀条目\n"
            "* **N-09**（R7）：星号弹头条目\n"
            "- borrowed_from: C-372, C-01\n"
            "- 见 **N-99** 详解（非条目行）\n"
            "  **M-77**（R8）：缩进粗体（不容忍）\n")
    _pe = parse_growth_entries(_txt)
    rep(_pe.get("C-372") == 468, "粗体形态条目解析（旧契约不变）")
    rep(_pe.get("C-01") == 5, "列表前缀（- ）条目解析（R469 覆盖修复）")
    rep(_pe.get("N-09") == 7, "星号弹头（* ）条目解析")
    rep("N-99" not in _pe, "列表引用行不算条目（防过配）")
    rep("M-77" not in _pe, "缩进粗体不容忍（保守·与旧契约一致）")
    rep(len(_pe) == 3, "borrowed_from 引用行不入全集（全集＝3 条）")

    # ③ 端到端接线（临时假根：假 growth-ledger + 假 practice-loop.jsonl + state.json）
    tmp = Path(tempfile.mkdtemp(prefix="absorption_selftest_"))
    (tmp / "archive" / "governance").mkdir(parents=True)
    (tmp / "state.json").write_text('{"round": "R452"}', encoding="utf-8")
    (tmp / "archive/governance/growth-ledger.md").write_text(
        "**C-100（R400）** 陈旧认知·已1次复用\n"
        "**C-101**（R450）：新近认知\n"
        "**M-153（R245 补记）**：无标准轮号形态\n"
        "**N-200（R300）** 陈旧·零复用（应WARN）\n"
        "- borrowed_from: C-100, C-101\n", encoding="utf-8")
    events = [
        {"event": "decision", "id": "PR-001", "reuse_refs": ["C-100", "C-100", "PR-009"],
         "decision": "accepted"},
        {"event": "decision", "id": "PR-002", "reuse_refs": ["C-999", "ZZ-1"],
         "decision": "accepted"},
    ]
    (tmp / "archive/governance/practice-loop.jsonl").write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")
    rep2 = scan(tmp)
    s2 = rep2["summary"]
    rep(s2["refs_total"] == 4, "全集=行首条目4条（borrowed_from 引用行不算条目）")
    rep(s2["refs_with_reuse"] == 1, "仅 C-100 有复用（全集内）")
    rep(rep2["dangling_refs"] == {"C-999": 1}, "假引用 C-999 列 dangling 不计入")
    rep(len(rep2["bad_ref_elements"]) == 1
        and rep2["bad_ref_elements"][0]["ref"] == "ZZ-1", "非法元素如实列出")
    rep(rep2["pr_reuse"] == {"PR-009": 1}, "PR 引用单列参考不计阶段")
    by2 = {x["ref"]: x for x in rep2["rows"]}
    rep(by2["C-100"]["count"] == 1 and by2["C-100"]["stage"] == 1,
        "同事件内去重：C-100 计 1 次")
    rep(by2["M-153"]["entry_round"] == 245, "「（R245 补记）」形态轮号可解析")
    rep(by2["C-101"]["entry_round"] == 450, "**X**（Ryyy）变体可解析")
    rep(by2["N-200"]["stuck"] is True and s2["stuck_warn"] == 2,
        "端到端：陈旧零复用→WARN（N-200 与 M-153 共2条，计数正确）")
    rep(by2["C-100"]["stuck"] is False, "端到端：已1次复用不判卡住（口径=复用仍0）")
    rep(rep2.get("gv_map") == {}, "端到端：无 GV 注册表→映射空（诚实不冒充消费）")
    # ④ 自测绝不写真实台账（唯一标题哨兵，同 practice_loop 纪律）
    rp = Path(DEFAULT_ROOT) / PL.LEDGER_REL
    rep((not rp.exists()) or "absorption_selftest" not in rp.read_text(encoding="utf-8", errors="replace"),
        "自测只写临时根（不污染真实ledger）")
    return all(v for _, v in rows), rows


# ---------------- CLI ----------------

def main():
    ap = argparse.ArgumentParser(description="R464 机制① 吸收深度追踪（1-2-3 渐进吸收·只读）")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--view", action="store_true", help="吸收深度总览")
    ap.add_argument("--json", action="store_true", help="机器可读输出（配合 --view）")
    ap.add_argument("--selftest", action="store_true", help="判别案（不碰真实台账）")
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
    rep = scan(Path(a.root))
    if a.json:
        print(json.dumps({"summary": rep["summary"], "dangling_refs": rep["dangling_refs"],
                          "pr_reuse": rep["pr_reuse"], "bad_ref_elements": rep["bad_ref_elements"],
                          "rows": rep["rows"]}, ensure_ascii=False, indent=1))
    else:
        print(format_view(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
