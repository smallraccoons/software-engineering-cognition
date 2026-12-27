#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loop_closure.py — 端到端验证链合拢跟踪器（R472）

「认知→可证伪假设→实验→效果观察→合拢环」逐认知五段判定。补 SOP 122 §七最弱级
「验证链登记机制」：给内部验证链以逐认知端到端状态可见性。非新真值源——五段全部
派生自权威源（台账／reuse-engagement／growth-verification／reflow_guard），只读、
不写任何状态、不裁假设语义真伪（属 META/MANUAL）。与 flywheel（轮级产/沉/用/回/
再投入）不同轴：本器是逐认知验证链，互补不冗余。

五段（各自独立可判·不互相推定·诚实默认无证据不声称更高等级·同 R419 分等）：
  ② hypothesis  可证伪假设——台账条目 body 含「证伪」（证伪条件/falsifier）
  ③ applied     实验/应用——reuse-engagement.jsonl 对该认知消费计数 ≥1（真实用于实践）
  ④ observed    效果观察——growth-verification 该认知 evidence 非空（实验取过读数）
  ④' verified   验证——growth-verification 该认知 state=verified（R468 cognitions 映射种子）
  ⑤ reflowed    回流——reflow_guard status=reflowed（≥1 可解析产生层产物引用）
  合拢环 closed_loop = verified ∧ reflowed（验证过＋回流产生层＝端到端合拢）

边界（诚实）：
  - legacy 存量（R<321）缺回流计 ⑤=False（不回填＝Integrity·不造假合拢）。
  - GV cognitions 映射只认 R468 起登记的认知号；未映射 legacy 计 ④=False。
  - observed/verified 取自 GV evidence，无 GV 即不声称（reuse 高不推定已验证）。

用法：
  python scripts/loop_closure.py --report     # 总览＋合拢环清单＋瓶颈分布
  python scripts/loop_closure.py --json       # 机读总览（不含逐认知明细）
  python scripts/loop_closure.py --anchor N-369  # 单认知五段
  python scripts/loop_closure.py --selftest   # 判别案
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 权威源相对路径（与各模块同名常量一致·不另立真值源）
REUSE_REL = "archive/governance/reuse-engagement.jsonl"  # = reuse_engagement.REUSE_LEDGER_REL
GV_REL = "archive/governance/growth-verification.json"    # = growth_verification.REG_REL
IV_REL = "archive/governance/internal-verification.json"  # 验证链登记机制（R473·SOP 122 §七下一步落地）

# 证伪标记：证伪条件/falsifier/证伪：（cognitive_bootstrap REQUIRED falsifier 字段）
FALSIFIER_RE = re.compile(r"证伪|falsifier", re.IGNORECASE)

# 合拢路径 kind（R474 双向生长辨析）：记录型（C/D/R）经登记之家（内部验证链）＋回流通拢；
# 命题型（M/N）经可证伪假设→验证→回流通拢。两路异质，合拢率必须分路辨析，不可混算。
RECORD_KINDS = ("R", "C", "D")
PROP_KINDS = ("M", "N")

_REPO_ROOT = Path(__file__).resolve().parent.parent
# 引擎脚本目录：由本文件位置推断（本文件在 ENG/scripts 内），不依赖状态根——
# 发布形态引擎与状态分离，root/"scripts" 在陌生项目会指向不存在目录（SS 作用域纪律·门禁 PORT P1 实测）。
_ENGINE_SCRIPTS = str(Path(__file__).resolve().parent)


def falsifier_present(body):
    """② 可证伪假设：条目 body 是否含证伪标记（证伪条件/falsifier）。"""
    if not body:
        return False
    text = "\n".join(body) if isinstance(body, (list, tuple)) else str(body)
    return bool(FALSIFIER_RE.search(text))


def load_reuse_counts(root):
    """③ 实验/应用：reuse-engagement.jsonl 逐认知消费计数。缺文件→空 dict（诚实 0）。"""
    p = Path(root) / REUSE_REL
    counts = {}
    if not p.exists():
        return counts
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        cog = ev.get("cognition")
        if isinstance(cog, str) and cog:
            counts[cog] = counts.get(cog, 0) + 1
    return counts


def load_gv_map(root):
    """④ observed/verified：growth-verification.json cognitions→GV 映射（R468 种子）。

    返回 {cognition: {state, evidence, evidence_grade, system, sub}}；同号多 GV 时
    verified 优先（不被 pending 覆盖）。"""
    p = Path(root) / GV_REL
    if not p.exists():
        return {}
    try:
        reg = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    gmap = {}
    for e in (reg.get("entries") or []):
        for cog in (e.get("cognitions") or []):
            if not isinstance(cog, str) or not cog:
                continue
            cur = {"state": e.get("state") or "pending",
                   "evidence": e.get("evidence") or "",
                   "evidence_grade": e.get("evidence_grade") or "mechanism",
                   "system": e.get("system"), "sub": e.get("sub")}
            prev = gmap.get(cog)
            if prev is None or (prev.get("state") != "verified"
                                and cur["state"] == "verified"):
                gmap[cog] = cur
    return gmap


def load_internal_verification(root):
    """④ 验证链登记机制（R473 建·SOP 122 §七下一步落地）：内部验证链的机器可读登记之家。

    内部验证链＝洞察 embodiment 型验证（R469 定位：C-351 类·洞察已 embodiment 进产生层
    且真跑通·处 GV 承重世界知识吸收域外·强入 GV＝schema 违规＋孤儿判红）。rigorous 门：
    consumption_evidence＋effect_evidence＋falsifier 三件皆非空才计 verified；证据不全
    不计（诚实·防登记机制沦为造假后门）。返回 {anchor: entry}。"""
    p = Path(root) / IV_REL
    if not p.exists():
        return {}
    try:
        reg = json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    out = {}
    for e in (reg.get("entries") or []):
        anchor = e.get("anchor")
        if not isinstance(anchor, str) or not anchor:
            continue
        if all(isinstance(e.get(k), str) and e.get(k).strip()
               for k in ("consumption_evidence", "effect_evidence", "falsifier")):
            out[anchor] = e
    return out


def stage_flags(body, reuse_count, gv, reflow_status, registry_verified=False):
    """纯函数：五段判定（selftest 锚此·无文件依赖·可判别案全覆盖）。

    registry_verified（R473 验证链登记机制）：内部验证链（洞察 embodiment 型·GV 承重域外·
    R469 定位 C-351 类）经机器可读登记且 rigorous 证据齐→等价计入 observed/verified。
    证据不全不登记（load_internal_verification 硬门·防造假后门）。"""
    hypothesis = falsifier_present(body)
    applied = reuse_count >= 1
    observed = bool(gv and (gv.get("evidence") or "").strip()) or bool(registry_verified)
    verified = bool(gv and gv.get("state") == "verified") or bool(registry_verified)
    reflowed = reflow_status == "reflowed"
    closed = verified and reflowed
    return {"hypothesis": hypothesis, "applied": applied, "observed": observed,
            "verified": verified, "reflowed": reflowed, "closed_loop": closed}


def _furthest(flags):
    """链条最深处达段（瓶颈分布用）。"""
    if flags["closed_loop"]:
        return "M4-合拢环"
    if flags["verified"]:
        return "M3-验证未回流"
    if flags["observed"]:
        return "M2-效果观察"
    if flags["applied"]:
        return "M1-实验应用"
    if flags["hypothesis"]:
        return "M0-仅假设"
    return "未立假设"


def evaluate(root):
    """逐认知五段评价。import reflow_guard 复用 parse/scan（不重造回流逻辑）。"""
    root = Path(root)
    if _ENGINE_SCRIPTS not in sys.path:
        sys.path.insert(0, _ENGINE_SCRIPTS)
    import reflow_guard as RG
    text, _path = RG.load_ledger_text(root)
    entries = RG.parse_entries(text)
    results, _ = RG.scan(root)
    status_by_anchor = {r["anchor"]: r.get("status") for r in results}
    reuse_counts = load_reuse_counts(root)
    gv_map = load_gv_map(root)
    iv_map = load_internal_verification(root)

    per = []
    stage_counts = {"hypothesis": 0, "applied": 0, "observed": 0,
                    "verified": 0, "reflowed": 0, "closed_loop": 0}
    frontier = {}
    closed_anchors = []
    for e in entries:
        anchor = e["anchor"]
        flags = stage_flags(e.get("body"), reuse_counts.get(anchor, 0),
                            gv_map.get(anchor), status_by_anchor.get(anchor),
                            anchor in iv_map)
        fr = _furthest(flags)
        per.append({"anchor": anchor, "kind": e.get("kind"),
                    "round": e.get("round"), "frontier": fr, **flags})
        for k in stage_counts:
            if flags[k]:
                stage_counts[k] += 1
        frontier[fr] = frontier.get(fr, 0) + 1
        if flags["closed_loop"]:
            closed_anchors.append(anchor)
    return {"ok": True, "total": len(entries), "stage_counts": stage_counts,
            "closed_loop_count": len(closed_anchors),
            "closed_loop_anchors": closed_anchors,
            "frontier_distribution": frontier, "per_cognition": per}


def format_view(rep):
    if not rep.get("ok"):
        return "loop_closure: 评价失败 %s" % rep.get("error")
    sc = rep["stage_counts"]
    tot = max(rep["total"], 1)
    lines = []
    lines.append("端到端验证链合拢（R472）· 认知总 %d" % rep["total"])
    lines.append("  ② 可证伪假设 %d ｜ ③ 实验/应用 %d ｜ ④ 效果观察 %d ｜ 验证 %d ｜ ⑤ 回流 %d"
                 % (sc["hypothesis"], sc["applied"], sc["observed"],
                    sc["verified"], sc["reflowed"]))
    lines.append("  合拢环（验证∧回流）%d · 占比 %.1f%%"
                 % (rep["closed_loop_count"], 100.0 * rep["closed_loop_count"] / tot))
    lines.append("  瓶颈分布（最深处达段）：")
    for f, n in sorted(rep["frontier_distribution"].items(), key=lambda x: -x[1]):
        lines.append("    %-18s %d" % (f, n))
    if rep["closed_loop_anchors"]:
        show = ", ".join(rep["closed_loop_anchors"][:50])
        lines.append("  合拢环认知：%s%s" % (show, " …" if len(rep["closed_loop_anchors"]) > 50 else ""))
    return "\n".join(lines)


def path_analysis(rep):
    """双向生长路径辨析（R474）：按合拢路径分路，报各路径瓶颈＋可操作候选池（只 surface 不造假）。

    记录型（C/D/R）：经登记之家（内部验证链：消费＋效果＋证伪）＋回流而合拢。
    命题型（M/N）：经可证伪假设→验证→回流而合拢。
    候选池（只 surface，不造假）：登记之家候选池＝已回流未验证的记录型；
    待立假设池＝无证伪标记的命题型；待验证池＝有假设未应用的命题型。
    """
    per = rep.get("per_cognition") or []
    rec = [r for r in per if r.get("kind") in RECORD_KINDS]
    prop = [r for r in per if r.get("kind") in PROP_KINDS]

    def cnt(rows, key):
        return sum(1 for r in rows if r.get(key))

    rec_reflowed = [r for r in rec if r.get("reflowed")]
    rec_cand = [r for r in rec_reflowed if not r.get("verified")]
    prop_hyp = [r for r in prop if r.get("hypothesis")]
    prop_no_hyp = [r for r in prop if not r.get("hypothesis")]
    prop_untested = [r for r in prop_hyp if not r.get("applied")]
    return {
        "record_path": {
            "total": len(rec), "reflowed": len(rec_reflowed),
            "verified": cnt(rec, "verified"), "closed": cnt(rec, "closed_loop"),
            "registration_home_candidates": [r["anchor"] for r in rec_cand],
        },
        "proposition_path": {
            "total": len(prop), "hypothesis": len(prop_hyp),
            "verified": cnt(prop, "verified"), "closed": cnt(prop, "closed_loop"),
            "no_hypothesis_pool": [r["anchor"] for r in prop_no_hyp],
            "hypothesis_untested_pool": [r["anchor"] for r in prop_untested],
        },
    }


def format_path_view_lines(pa):
    """人读双向生长路径辨析（返回行列表，免 join 转义）。"""
    rp = pa["record_path"]
    pp = pa["proposition_path"]
    lines = []
    lines.append("双向生长路径辨析（R474）· 合拢率分路不混算")
    lines.append("  记录路径（C/D/R·登记之家＋回流）：总 %d｜已回流 %d｜验证 %d｜合拢 %d"
                 % (rp["total"], rp["reflowed"], rp["verified"], rp["closed"]))
    cand = rp["registration_home_candidates"]
    lines.append("    → 登记之家候选池（已回流未验证）%d 条：%s"
                 % (len(cand), ", ".join(cand[:25]) or "无"))
    lines.append("  命题路径（M/N·假设→验证→回流）：总 %d｜有假设 %d｜验证 %d｜合拢 %d"
                 % (pp["total"], pp["hypothesis"], pp["verified"], pp["closed"]))
    lines.append("    → 待立假设池 %d 条｜假设未验证池 %d 条"
                 % (len(pp["no_hypothesis_pool"]), len(pp["hypothesis_untested_pool"])))
    return lines


def untested_disposition(rep, stale_before=450, disp_rel=None):
    """「假设→应用」反馈通道处置位（R475）：有假设未应用的陈旧认知须有处置。

    送断最具体形态：认知产出时带了可证伪假设，却长期不被应用/验证——假设躺台账、
    消费永远没跟上（实证 R475：96 条 R321-399 陈旧命题搁置 75-150+ 轮）。本位把
    path_analysis 已 surface 的 hypothesis_untested_pool 从「只报数」升为「进处置队列」：
    陈旧档（round < stale_before）无处置者列 unhandled，进下轮强制处置。

    处置三态（循 hungry_disposition 纪律·不新造真值源）：
      apply   进下轮强制应用/验证队列（可逆——默认动作）
      waive   挂账（owner+due 期限）
      retire  退役（外向不可逆——本位只登记不代删，实际退役须人裁）

    边界（诚实）：新近档（round >= stale_before）是正常时序不立位；登记文件缺失=空处置
    不悬空；记录型（C/D/R）走登记之家路径不在此位；不裁假设语义真伪（属 META/MANUAL）。
    """
    per = rep.get("per_cognition") or []
    stale = []
    for r in per:
        if r.get("kind") not in PROP_KINDS:
            continue
        if not r.get("hypothesis") or r.get("applied"):
            continue
        try:
            rd = int(r.get("round"))
        except (TypeError, ValueError):
            continue
        if rd and rd < stale_before:
            stale.append(r["anchor"])
    disp = {}
    if disp_rel:
        try:
            disp = json.loads(Path(str(disp_rel)).read_text(encoding="utf-8")).get("dispositions") or {}
        except Exception:
            disp = {}
    dispositions, unhandled = {}, []
    for a in stale:
        e = disp.get(a)
        if e and e.get("disposition") in ("apply", "waive", "retire"):
            dispositions[a] = e
        else:
            unhandled.append(a)
    return {"stale_untested": len(stale), "stale_threshold": stale_before,
            "dispositions": dispositions, "unhandled": unhandled}


def _anchor_view(rep, anchor):
    for r in rep["per_cognition"]:
        if r["anchor"] == anchor:
            return ("%s（%s·R%s）五段：假设=%s 应用=%s 观察=%s 验证=%s 回流=%s → %s"
                    % (anchor, r.get("kind"), r.get("round"),
                       r["hypothesis"], r["applied"], r["observed"],
                       r["verified"], r["reflowed"], r["frontier"]))
    return "%s 不在台账认知集" % anchor


def selftest():
    rows = []

    def rep(ok, label):
        rows.append((bool(ok), label))

    # 1 全链 → 合拢环
    f = stage_flags(["证伪条件：若 X 则 Y"], 3,
                    {"state": "verified", "evidence": "RC=0", "evidence_grade": "practice"},
                    "reflowed")
    rep(f["closed_loop"] and f["hypothesis"] and f["applied"] and f["observed"]
        and f["verified"] and f["reflowed"], "全链六态全真→合拢环")
    # 2 仅假设
    f = stage_flags(["证伪条件：X"], 0, None, "missing")
    rep(f["hypothesis"] and not f["applied"] and not f["closed_loop"], "仅假设→未合拢")
    # 3 应用＋回流但未验证 → 未合拢（合拢＝验证∧回流）
    f = stage_flags(["证伪条件：X"], 1, None, "reflowed")
    rep(f["applied"] and f["reflowed"] and not f["verified"] and not f["closed_loop"],
        "回流但未验证→未合拢环")
    # 4 验证但未回流 → 未合拢
    f = stage_flags(["证伪条件：X"], 0, {"state": "verified", "evidence": "RC=0"}, "missing")
    rep(f["verified"] and not f["reflowed"] and not f["closed_loop"], "验证但未回流→未合拢环")
    # 5 无证伪标记 → 无假设
    f = stage_flags(["这是一条普通记录"], 0, None, "missing")
    rep(not f["hypothesis"], "无证伪标记→无可证伪假设")
    # 6 无 GV → observed/verified 诚实 False（reuse 高不推定验证）
    f = stage_flags(["证伪条件：X"], 5, None, "reflowed")
    rep(f["applied"] and not f["observed"] and not f["verified"],
        "无GV→观察/验证诚实False（高复用不推定已验证）")
    # 7 falsifier 大小写/中英兼容
    rep(falsifier_present(["Falsifier: X"]) and falsifier_present(["证伪：X"])
        and not falsifier_present(["普通文本"]), "证伪标记中英大小写兼容")
    # 8 loader：reuse 计数聚合＋GV verified 优先（合成临时文件）
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        troot = Path(td)
        (troot / "archive" / "governance").mkdir(parents=True)
        (troot / REUSE_REL).write_text(
            json.dumps({"cognition": "M-1"}) + "\n"
            + json.dumps({"cognition": "M-1"}) + "\n"
            + json.dumps({"cognition": "N-2"}) + "\n", encoding="utf-8")
        c = load_reuse_counts(troot)
        rep(c.get("M-1") == 2 and c.get("N-2") == 1, "reuse 计数聚合正确")
        (troot / GV_REL).write_text(json.dumps({"entries": [
            {"system": "s", "sub": "a", "state": "pending", "evidence": "",
             "cognitions": ["M-9"]},
            {"system": "s", "sub": "b", "state": "verified", "evidence": "RC=0",
             "evidence_grade": "practice", "cognitions": ["M-9"]},
        ]}), encoding="utf-8")
        g = load_gv_map(troot)
        rep(g.get("M-9", {}).get("state") == "verified", "同号多GV取verified优先")
    # 9 瓶颈判段
    rep(_furthest(stage_flags(["证伪条件：X"], 0, None, "missing")) == "M0-仅假设",
        "瓶颈判段·仅假设")
    rep(_furthest(stage_flags(["证伪条件：X"], 1, None, "missing")) == "M1-实验应用",
        "瓶颈判段·实验应用")
    rep(_furthest(stage_flags(["证伪条件：X"], 0,
                              {"state": "verified", "evidence": "e"}, "reflowed"))
        == "M4-合拢环", "瓶颈判段·合拢环")
    # 10 验证链登记机制（R473）：rigorous 登记→等价计 verified＋可合拢；未登记诚实 False
    fr = stage_flags(["证伪条件：X"], 0, None, "missing", True)
    rep(fr["verified"] and fr["observed"] and not fr["closed_loop"],
        "registry-verified（rigorous 登记）→观察/验证等价计·未回流仍不合拢")
    rep(_furthest(stage_flags(["证伪条件：X"], 1, None, "reflowed", True)) == "M4-合拢环",
        "registry-verified＋回流→合拢环（内部验证链可端到端合拢）")
    rep(not stage_flags(["证伪条件：X"], 0, None, "missing", False)["verified"],
        "registry 未登记＋无 GV→验证诚实 False（不推定）")
    # 11 loader rigorous 门：三件齐→计；缺件→不计（防造假后门）
    with tempfile.TemporaryDirectory() as td:
        troot = Path(td)
        (troot / "archive" / "governance").mkdir(parents=True)
        (troot / IV_REL).write_text(json.dumps({"entries": [
            {"anchor": "C-351", "consumption_evidence": "reuse=1",
             "effect_evidence": ".ref-access.jsonl", "falsifier": "X"},
            {"anchor": "C-999", "consumption_evidence": "",
             "effect_evidence": "e", "falsifier": "f"},
        ]}), encoding="utf-8")
        iv = load_internal_verification(troot)
        rep("C-351" in iv and "C-999" not in iv,
            "登记机制 rigorous 门：三件齐计·证据缺件不计（防造假）")

    # 12 双向生长路径辨析（R474）：记录/命题分路＋候选池（只 surface 不造假）
    fake_rep = {"per_cognition": [
        {"anchor": "C-1", "kind": "C", "reflowed": True, "verified": False, "closed_loop": False, "hypothesis": False, "applied": False},
        {"anchor": "D-2", "kind": "D", "reflowed": True, "verified": True, "closed_loop": True, "hypothesis": False, "applied": False},
        {"anchor": "N-3", "kind": "N", "reflowed": False, "verified": False, "closed_loop": False, "hypothesis": False, "applied": False},
        {"anchor": "M-4", "kind": "M", "reflowed": False, "verified": False, "closed_loop": False, "hypothesis": True, "applied": False},
    ]}
    pa = path_analysis(fake_rep)
    rep(pa["record_path"]["total"] == 2 and pa["proposition_path"]["total"] == 2,
        "路径辨析：记录型（C/D）与命题型（M/N）正确分路")
    rep("C-1" in pa["record_path"]["registration_home_candidates"]
        and "D-2" not in pa["record_path"]["registration_home_candidates"],
        "登记之家候选池＝已回流未验证记录型（C-1 进池·D-2 已验证不进）")
    rep("N-3" in pa["proposition_path"]["no_hypothesis_pool"]
        and "M-4" in pa["proposition_path"]["hypothesis_untested_pool"],
        "命题池：N-3 无假设→待立假设池·M-4 有假设未应用→待验证池")

    # 13 「假设→应用」处置位（R475）：陈旧有假设未应用→unhandled；新近/已应用/记录型不立位
    fake_rep2 = {"per_cognition": [
        {"anchor": "M-10", "kind": "M", "round": 330, "hypothesis": True, "applied": False},
        {"anchor": "N-20", "kind": "N", "round": 460, "hypothesis": True, "applied": False},
        {"anchor": "M-30", "kind": "M", "round": 340, "hypothesis": True, "applied": True},
        {"anchor": "C-40", "kind": "C", "round": 335, "hypothesis": True, "applied": False},
    ]}
    ud = untested_disposition(fake_rep2, stale_before=450)
    rep(ud["stale_untested"] == 1 and ud["unhandled"] == ["M-10"],
        "处置位：陈旧命题(M-10 R330)有假设未应用→unhandled；新近(N-20 R460)/已应用(M-30)/记录型(C-40)不立位")

    npass = sum(1 for ok, _ in rows if ok)
    for ok, label in rows:
        print(("PASS" if ok else "FAIL"), label)
    print("loop_closure selftest: %d/%d %s"
          % (npass, len(rows), "ALL PASS" if npass == len(rows) else "HAS FAIL"))
    return npass == len(rows)


def main():
    ap = argparse.ArgumentParser(description="端到端验证链合拢跟踪器（R472·只读）")
    ap.add_argument("--root", help="状态根（缺省仓库根）")
    ap.add_argument("--json", action="store_true", help="机读总览（不含逐认知明细）")
    ap.add_argument("--anchor", help="单认知五段（如 N-369）")
    ap.add_argument("--report", action="store_true", help="人读总览")
    ap.add_argument("--paths", action="store_true", help="双向生长路径辨析（记录/命题分路＋候选池）")
    ap.add_argument("--disposition", action="store_true", help="「假设→应用」处置位（陈旧有假设未应用→处置队列）")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    root = Path(a.root) if a.root else _REPO_ROOT
    rep = evaluate(root)
    if a.anchor:
        print(_anchor_view(rep, a.anchor))
        return
    if a.paths:
        for line in format_path_view_lines(path_analysis(rep)):
            print(line)
        return
    if a.disposition:
        ud = untested_disposition(rep, disp_rel=_REPO_ROOT / "archive" / ".loop-untested-disposition.json")
        print("「假设→应用」处置位（R475）· 陈旧档 round<%d" % ud["stale_threshold"])
        print("  陈旧有假设未应用: %d 条" % ud["stale_untested"])
        print("  已处置: %d 条" % len(ud["dispositions"]))
        print("  未处置(unhandled)→进下轮强制队列: %d 条" % len(ud["unhandled"]))
        if ud["unhandled"]:
            print("  unhandled 样例: %s" % ", ".join(ud["unhandled"][:25]))
        return
    if a.json:
        out = {k: v for k, v in rep.items() if k != "per_cognition"}
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print(format_view(rep))


if __name__ == "__main__":
    main()
