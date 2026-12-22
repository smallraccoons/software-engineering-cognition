#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""recurrence_sop · 复发错误分析 SOP 与保障元机制（R320，X24）。

## 第一性：为什么"扫描 + waive 挂账"不是处置

既有 error_traverse.py（R302）把 D 条归 5 类并判制度状态；evolution_signal.py
（R51）读 S9/R29 标记；两者都**只读当前快照**。实测 archive/.gate-verdict.json
的 errs + prev.errs：4 类错误在 r318 / r319 连续两轮复发（CAP-SUB 等价表缺格、
MM-13 家族上限、DS 派生过期、NPM 隔离副本过期）。这类"跨轮复发"没有任何机制
召回它——waive 到 2027-03-31 是静默续期，不是处置。

判据量对齐缺陷量：缺陷量是"同一签名跨轮复发且无产生层出口"，不是"错误条数"。
因此本模块读稳定裁定载体 archive/.gate-verdict.json（errs + prev.errs），
归一签名 k，跨轮计数>=2 即复发，强制走六步分析 SOP + 四步元 SOP，
并要求每条复发有**保障出口**（EXIT=1 判据或在册 disposition 且未过期）。

## 六步分析 SOP（症状→类型→制度缺陷→产生层→保障→反向优化）

  S1 detect       从稳定裁定载体读 errs/prev.errs，归一签名计数
  S2 classify     按 error_traverse 5 类根因形态归类（复用，不重造类）
  S3 institution  定位制度缺陷：缺哪条判据 / 哪条 waive 无到期复核
  S4 producer     递归到产生层脚本与行（哪个脚本产生该错误）
  S5 guarantee    保障出口：EXIT=1 判据在册 OR disposition 未过期；否则判红
  S6 reverse      反向优化落点：新认知回流到产生层的真实路径/锚点存在

## 四步元 SOP（SOP 本身不收敛时改 SOP）

  M1 反例定位：哪一步未收敛（无产生层 / 无保障出口 / waive 过期 / 无反向落点）
  M2 接口升级：改产生层接口而非逐实例补（如把归一签名提升为一等字段）
  M3 重放收束：同一裁定载体重跑，旧复发须被消或转成在册出口
  M4 认知回流：改法写回 D/M 账与 references，下一轮换人可复现

## 判据（可失败，非恒真）
  - 复发>=2 且无保障出口 -> ERROR（不得 waive 静默）
  - 复发条目缺六步/元 SOP 任一步 -> ERROR
  - 产生层路径/锚点不存在 -> ERROR
  - disposition 过期未复核 -> ERROR
  - 自证判别力退化（负例未抓出）-> ERROR
  - 只报数不分析（有复发但 analysis 为空）-> ERROR

用法：python recurrence_sop.py [--write|--check|--selftest|--json] [--root ...]
输出：archive/.recurrence-sop.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover
    _P = None

OUT_REL = "archive/.recurrence-sop.json"
HIST_REL = "archive/.recurrence-history.json"
VERDICT_REL = "archive/.gate-verdict.json"
DISPO_REL = "archive/.error-traverse-disposition.json"
IDX_REL = "archive/.criteria-index.json"
REPEAT_MIN = 2

SOP_STEPS = (
    ("S1", "detect", "稳定裁定载体读 errs/prev.errs 归一签名计数"),
    ("S2", "classify", "按 error_traverse 5 类根因形态归类（复用）"),
    ("S3", "institution", "定位制度缺陷：缺判据或 waive 无到期复核"),
    ("S4", "producer", "递归到产生层脚本与锚点"),
    ("S5", "guarantee", "保障出口：EXIT=1 判据或在册未过期 disposition"),
    ("S6", "reverse", "反向优化落点真实存在（回流产生层）"),
)
META_SOP = (
    ("M1", "反例定位：SOP 哪一步未收敛"),
    ("M2", "接口升级：改产生层接口而非逐实例补"),
    ("M3", "重放收束：同裁定载体重跑旧复发被消或转出口"),
    ("M4", "认知回流：改法写回 D/M 账与协议文档"),
)

# 复发错误 → 根因类 / 产生层 / 保障出口候选（复用 error_traverse 5 类）
_KNOWN = [
    {"match": "等价表无格坐标", "class": "A", "producer": "scripts/cell_synth.py",
     "anchor": "等价表", "criterion": "check_cell_gap_queue",
     "why": "判据已实现但等价表缺格坐标＝生成器派生未覆盖；硬判据 check_cell_gap_queue 在册（EXIT=1 部分），保障出口＝补等价表条目使 CRITERION×ALIGN 可召回"},
    {"match": "自身健康视图陈旧", "class": "B", "producer": "scripts/self_health.py",
     "anchor": "--write", "criterion": "check_self_health",
     "why": "自身健康视图 src_hash 陈旧＝派生链未刷新，需 self_health --write 出口"},
    {"match": "家族上限", "class": "A", "producer": "scripts/cognition_gate.py",
     "anchor": "check_family_cap", "criterion": "check_family_cap",
     "why": "历史错类：R356 起 FAMILY_CAP=12 可从两个产生层撤除，规模只作纯观测；"
            "旧复发签名仍留在 append-only 历史中，但不再要求一个已被撤除的判据判红",
     "retired": "R356：FAMILY_CAP 数值上限撤除（不是 waive/降级）；check_family_cap 仅观测"},
    {"match": "知识态已过期", "class": "B", "producer": "scripts/dsh_skill_adapter.py",
     "anchor": "install", "criterion": "check_npm_install_freshness",
     "why": "源前进派生未跟＝数据-派生不同步，需重装出口"},
    {"match": "回退副本判据过期", "class": "B", "producer": "scripts/install_hosts.py",
     "anchor": "--apply", "criterion": "check_npm_install_freshness",
     "why": "执行载体滞后＝数据-派生不同步，需 remove+add/重装出口"},
    {"match": "PKA K", "class": "A", "producer": "scripts/cell_synth.py",
     "anchor": "等价表", "criterion": "check_cell_gap_queue",
     "why": "PKA 初始化缺口＝上游 CAP-SUB 缺格的派生错误，同根于等价表覆盖"},
    {"match": "清单陈旧", "class": "B", "producer": "scripts/rescan.py",
     "anchor": "--auto", "criterion": "check_self_outputs",
     "why": "src_hash 不等于现行语料＝派生链未刷新"},
    {"match": "隔离副本另有", "class": "B", "producer": "scripts/rescan.py",
     "anchor": "--auto", "criterion": "check_self_outputs",
     "why": "PORT 隔离副本汇总缺口＝其下 PORT 子项的报数聚合，根因同源于派生链未刷新；保障出口＝刷新派生后重跑隔离副本门禁"},
    {"match": "单探针失败不得支撑全称否定", "class": "A", "producer": "scripts/cognitive_preflight.py",
     "anchor": "--record", "criterion": "check_cognitive_preflight",
     "why": "否定性断言取证不足（R410 立律）：由单一探针失败推出全称否定＝证据量与断言量错配；"
            "复发史：npm whoami 镜像 ENEEDAUTH 判『无凭证』于 R200(D-95)/R249/R250/R268(C-235) 反复，"
            "R369 被 scope 路由+显式 --registry 实证推翻，R410 用户指令立律并编码为 CPF probe 面"},
    {"match": "无真目标阳性探针", "class": "A", "producer": "scripts/cognitive_preflight.py",
     "anchor": "--record", "criterion": "check_cognitive_preflight",
     "why": "否定性断言取证不足同族签名：探针路径未证明可达即断言对象不存在，『不可达』与『不存在』不可分；"
            "与『单探针』签名同根（证据面<2 或无阳性探针），保障出口＝CPF probe 面校验（R410）"},
]
_CLASS_STATE = {"A": "判据量错配", "B": "数据-派生不同步", "C": "口径不一致",
                "D": "发现被动", "E": "硬编码/拍数"}


def _eng(rel):
    if _P is not None:
        return Path(str(_P.eng(rel)))
    return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel):
    try:
        return hashlib.sha256(_eng(rel).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _src_hash():
    h = hashlib.sha256()
    # R320 第一性：复发声明的真相源是 append-only 签名历史（HIST），不是当前裁定
    # 快照（VERDICT）。gate 每次跑都重写 .gate-verdict.json，若把它计入 hash，
    # 则"重算 RS→跑 gate→verdict 变→RS 陈旧"形成派生链循环。VERDICT 只在
    # append_history 时读取一次，不作为 RS 声明的稳定性基准。
    for rel in (HIST_REL, DISPO_REL, IDX_REL):
        h.update(rel.encode("utf-8"))
        h.update(_eng(rel).read_bytes() if _eng(rel).exists() else b"missing")
    return h.hexdigest()[:16]


def _collect_signatures(verdict):
    """从稳定裁定载体当前轮 + prev 轮收集 (签名, 原文)。"""
    out = []
    for label, obj in (("current", verdict), ("prev", verdict.get("prev") or {})):
        for e in (obj.get("errs") or []):
            k = str(e.get("k") or "")
            if k:
                out.append({"sig": k, "msg": str(e.get("m") or k), "round": label})
    return out


def append_history(root=None):
    """把当前裁定 errs 追加到 append-only 历史载体（去重 h+轮次）。

    这是 X24 的产生层接口缺口：verdict.write 只把上一张压成 prev 且仅留 warns，
    errs 签名从不归档 ⇒ 复发无法跨轮检出。本函数建立稳定的错误签名历史，
    复发检测只读它，不再依赖 Temp 临时 JSON。
    """
    verdict = _load(VERDICT_REL, {}) or {}
    hist = _load(HIST_REL, {"schema": 1, "entries": []}) or {"schema": 1, "entries": []}
    entries = hist.setdefault("entries", [])
    seen = {(x.get("h"), x.get("src")) for x in entries}
    added = 0
    src = str(verdict.get("source_hash") or "")[:16]
    at = str(verdict.get("at") or "")
    for e in (verdict.get("errs") or []):
        h = str(e.get("h") or "")
        if not h or (h, src) in seen:
            continue
        entries.append({"h": h, "k": str(e.get("k") or ""), "m": str(e.get("m") or ""),
                        "src": src, "at": at})
        seen.add((h, src))
        added += 1
    hist["why"] = "R320：错误签名跨轮归档（append-only），供复发 SOP 读；补 verdict.write 只留 warns 的接口缺口"
    p = _eng(HIST_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(hist, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return added, len(entries)


def seed_history(root=None, seed_glob=None):
    """从历史裁定 JSON 归档导入签名（取证固化，导入后不再依赖源路径）。"""
    import glob
    hist = _load(HIST_REL, {"schema": 1, "entries": []}) or {"schema": 1, "entries": []}
    entries = hist.setdefault("entries", [])
    seen = {(x.get("h"), x.get("src")) for x in entries}
    added, files = 0, 0
    for f in sorted(glob.glob(seed_glob or "")):
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        files += 1
        src = "seed:" + Path(f).name
        for e in (d.get("errors") or []):
            k = re.sub(r"\d+", "#", str(e))[:160]
            h = hashlib.sha256(k.encode("utf-8")).hexdigest()[:12]
            if (h, src) in seen:
                continue
            entries.append({"h": h, "k": k, "m": str(e)[:200], "src": src,
                            "at": "imported", "imported_from": Path(f).name})
            seen.add((h, src))
            added += 1
    p = _eng(HIST_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(hist, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return files, added, len(entries)


def _known_for(msg):
    # 前缀（PORT P# / PKA K# 等）是对同一根因的派生转述，先剥离再匹配，
    # 避免"PORT ... 自身健康"漏配成 A 类默认（第一性：按根因而非症状前缀归类）。
    core = re.sub(r"^(PORT\s+P\d+\s+隔离副本门禁未通过[:：]\s*|PKA\s+K\d+\s+初始化后仍有缺口[:：]\s*)", "", msg)
    for k in _KNOWN:
        if k["match"] in core or k["match"] in msg:
            return k
    return None


def build(root=None):
    verdict = _load(VERDICT_REL, {}) or {}
    dispo = (_load(DISPO_REL, {}) or {}).get("dispositions") or {}
    idx = _load(IDX_REL, {}) or {}
    crit = idx.get("criteria") or {}
    # R320：从 append-only 历史载体按 src 分组计复发（不再依赖 current/prev 单层）。
    # 历史载体缺席时退回稳定裁定载体的 current+prev（可判但覆盖有限）。
    hist = _load(HIST_REL, {}) or {}
    hist_entries = hist.get("entries") or []
    if hist_entries:
        sigs = [{"sig": str(x.get("k") or ""), "msg": str(x.get("m") or ""),
                 "round": str(x.get("src") or "")} for x in hist_entries if x.get("k")]
    else:
        sigs = _collect_signatures(verdict)
    bysig = {}
    for s in sigs:
        bysig.setdefault(s["sig"], []).append(s)
    recurring = [v for v in bysig.values()
                 if len({x["round"] for x in v}) >= REPEAT_MIN]

    analyses = []
    for group in recurring:
        msg = group[0]["msg"]
        k = _known_for(msg)
        cls = k["class"] if k else "A"
        producer = (k or {}).get("producer") or ""
        anchor = (k or {}).get("anchor") or ""
        criterion = (k or {}).get("criterion") or ""
        # 保障出口：判据 guard 判红 OR 在册 disposition 且未过期 OR 错类已随产生层撤除。
        # R356：历史复发签名不能因为判据已按第一性撤除而永判「无出口」——retired 是
        # 比 hard/disposition 更彻底的出口（不再有该缺陷量），但只在产生层真删净时成立。
        retired = str((k or {}).get("retired") or "").strip()
        cg = (crit.get(criterion) or {}).get("guard") or ""
        hard = any(x in cg for x in ("EXIT=1", "ERROR"))
        d = dispo.get(cls) or {}
        due = str(d.get("due") or "")
        disp_ok = bool(due) and due >= "2026-12-18" and bool(d.get("action"))
        guarantee = ("retired:" + retired if retired else
                     ("hard-criterion:" + criterion if hard else
                      ("disposition:" + cls if disp_ok else "NONE")))
        p = _eng(producer) if producer else None
        producer_ok = bool(producer) and bool(p and p.exists()) and (
            not anchor or anchor in p.read_text(encoding="utf-8", errors="replace"))
        analyses.append({
            "sig": group[0]["sig"][:160],
            "msg": msg[:200],
            "rounds": sorted({x["round"] for x in group}),
            "n": len(group),
            "analysis": [
                {"step": s, "name": n, "meaning": m,
                 "value": {
                     "S1": "跨%d轮" % len({x["round"] for x in group}),
                     "S2": cls + ":" + _CLASS_STATE.get(cls, ""),
                     "S3": (k or {}).get("why") or "制度缺陷待定位（未知复发签名）",
                     "S4": producer + ("#" + anchor if anchor else ""),
                     "S5": guarantee,
                     "S6": producer if producer_ok else "",
                 }.get(s, "")}
                for s, n, m in SOP_STEPS
            ],
            "class": cls,
            "producer_ok": producer_ok,
            "guarantee": guarantee,
            "hard": hard,
            "retired": bool(retired),
            "disposition": d,
        })

    return {
        "schema": 1, "role": "derived",
        "why": "R320 复发错误分析 SOP：跨轮复发判红 + 六步分析 + 四步元 SOP + 保障出口",
        "protocol": {
            "sop": [{"step": s, "name": n, "meaning": m} for s, n, m in SOP_STEPS],
            "meta_sop": [{"step": s, "meaning": m} for s, m in META_SOP],
            "repeat_min": REPEAT_MIN,
            "source": HIST_REL + " (append-only) ← " + VERDICT_REL,
            "boundary": "读 append-only 错误签名历史（跨 src 计复发）；不依赖 Temp；不自动 waive 静默续期",
            "reuse": ["scripts/error_traverse.py", "scripts/evolution_signal.py",
                      "archive/.error-traverse-disposition.json"],
        },
        "n_signatures": len(bysig),
        "n_recurring": len(analyses),
        "analyses": analyses,
        "src_hash": _src_hash(),
    }


def validate(plan):
    errors, warnings = [], []
    p = plan.get("protocol") or {}
    if len(p.get("sop") or []) < 6:
        errors.append("复发分析 SOP 不足六步（S1–S6 缺步）")
    if len(p.get("meta_sop") or []) < 4:
        errors.append("元 SOP 不足四步（M1–M4 缺步，SOP 无自我改进出口）")
    if len(p.get("reuse") or []) < 2:
        errors.append("复发机制缺既有 loop/SOP 复用清单（防重造守卫）")
    for a in (plan.get("analyses") or []):
        sig = str(a.get("sig") or "")[:40]
        if len(a.get("analysis") or []) < 6:
            errors.append("复发 %s 缺六步分析链" % sig)
        if not a.get("producer_ok"):
            errors.append("复发 %s 无产生层路径/锚点（症状无法回流产生层）" % sig)
        if a.get("guarantee") == "NONE" and not a.get("retired"):
            errors.append("复发 %s 无保障出口（无 EXIT=1 判据且 disposition 缺失/过期）" % sig)
        vals = {x.get("step"): x.get("value") for x in (a.get("analysis") or [])}
        if not vals.get("S3"):
            errors.append("复发 %s 未定位制度缺陷（S3 空）" % sig)
    return errors, warnings


def selftest():
    ok, rows = True, []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = {
        "protocol": {"sop": [{"step": s} for s, _, _ in SOP_STEPS],
                     "meta_sop": [{"step": s} for s, _ in META_SOP],
                     "reuse": ["scripts/error_traverse.py", "scripts/evolution_signal.py"]},
        "analyses": [{
            "sig": "X", "analysis": [{"step": s, "value": "v"} for s, _, _ in SOP_STEPS],
            "producer_ok": True, "guarantee": "hard-criterion:c",
        }],
    }
    e, _ = validate(base)
    rep(not e, "正例通过（六步+元SOP+复用+产生层+保障出口）")
    b = json.loads(json.dumps(base)); b["protocol"]["meta_sop"] = []
    e, _ = validate(b)
    rep(any("元 SOP" in x for x in e), "注入无元 SOP 被抓出")
    b = json.loads(json.dumps(base)); b["analyses"][0]["guarantee"] = "NONE"
    e, _ = validate(b)
    rep(any("保障出口" in x for x in e), "注入无保障出口被抓出")
    b = json.loads(json.dumps(base)); b["analyses"][0]["producer_ok"] = False
    e, _ = validate(b)
    rep(any("产生层" in x for x in e), "注入无产生层被抓出")
    b = json.loads(json.dumps(base)); b["analyses"][0]["analysis"] = []
    e, _ = validate(b)
    rep(any("六步分析" in x for x in e), "注入无分析链被抓出")
    b = json.loads(json.dumps(base)); b["protocol"]["reuse"] = []
    e, _ = validate(b)
    rep(any("防重造" in x for x in e), "注入不查既有机制被抓出")
    return ok, rows


def check(root=None):
    cur = _load(OUT_REL, None)
    errors, warnings, rows = [], [], []
    if cur is None:
        errors.append("复发分析未生成：须 python scripts/recurrence_sop.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e)
    warnings.extend(w)
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("复发分析自证未通过（判别力退化：负例未抓出）")
    if cur.get("src_hash") != _src_hash():
        errors.append("复发分析声明陈旧：src_hash 不等于现行裁定载体")
    rows.append({
        "item": "RS", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（复发≥2无出口/缺六步或元SOP/无产生层/waive过期/自证退化/声明陈旧）",
        "note": "复发分析：签名 %d / 复发 %d，实跑 %d err / %d warn"
                % (cur.get("n_signatures", 0), cur.get("n_recurring", 0), len(e), len(w)),
    })
    return errors, warnings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--append-history", action="store_true",
                    help="把当前裁定 errs 追加到 append-only 历史载体")
    ap.add_argument("--seed-history", default="",
                    help="从历史裁定 JSON glob 导入签名（取证固化）")
    a = ap.parse_args()
    if a.append_history:
        added, total = append_history(a.root)
        print("append-history: +%d entries, total=%d" % (added, total))
        return 0
    if a.seed_history:
        files, added, total = seed_history(a.root, a.seed_history)
        print("seed-history: %d files, +%d entries, total=%d" % (files, added, total))
        return 0
    if a.selftest:
        ok, rows = selftest()
        for msg, passed in rows:
            print(("PASS " if passed else "FAIL ") + msg)
        return 0 if ok else 1
    if a.write:
        plan = build(a.root)
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        e, w = validate(plan)
        print("write %s: signatures=%d recurring=%d err=%d warn=%d"
              % (OUT_REL, plan["n_signatures"], plan["n_recurring"], len(e), len(w)))
        for x in e:
            print("ERR", x)
        return 1 if e else 0
    if a.check:
        e, w, rows = check(a.root)
        if a.json:
            print(json.dumps({"errors": e, "warnings": w, "rows": rows}, ensure_ascii=False))
        else:
            for x in e:
                print("ERR", x)
            for r in rows:
                print("ROW", r["item"], r["doc"], r["note"])
        return 1 if e else 0
    print(json.dumps(build(a.root), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
