#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""减法轮审计：判「减法到底发生了没有」。

为什么需要它（R157 实测，非推断）
--------------------------------
R157 自称做了减法轮：references 189,092→175,213 B。但同一条台账里写着
`"readable_delta": 0`、`"snapshot_reclaimed": 0`——**申报值（13,879 B）与
工具实测值（0）在同一次运行里并存**，两边都没人处理。本轮复查还发现三处
结构伤：§15 同号重节、表格行被切断、冷存内容仍有 9,440 B 留在主文件。

根因不是疏忽，是**判据量的窗口选错了**：
  budget_governor.verify() 量的是 **run 内** payload 差（before/after 同一进程）；
  而人做减法是在**两轮之间**手工编辑文件——run 内差永远看不见它。
于是"实测"必然报 0，"申报"必然无法对账，最后只剩申报值被写进 SKILL。

第一性：窗口必须对齐动作的真实生命周期。动作发生在轮间，量就必须跨轮。
四处判据量，缺一即失效：
  T  跨轮差    相邻两条台账 readable_total 之差（负＝真减）
  D  重复块    主文件与 archive/cold 的段落级重合字节（压缩未删原文＝没减）
  C  知识守恒  机制条目数 / 判据数 / 冷存指针可解析率（降了＝删知识冒充减法）
  L  申报一致  申报字节 vs 跨轮实测字节（偏差>30% 记「预测失真」）
四类判决（不混一档）：
  real     跨轮负增长 ∧ 无重复 ∧ 知识守恒 → 真减法
  migrate  载体分布变了但可读总量守恒 → 迁移（按 MM-05，迁移不计减法）
  unlogged 总量降了但没有 compress/migrate 记账 → 未申报（可能是手滑，也可能是删知识）
  fake     总量降了但重复块>0 或知识量/指针下降 → **压缩未删原文 / 删知识**冒充减法
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import json
import re
import tempfile
from pathlib import Path

LEDGER_REL = "scripts/.budget-ledger.jsonl"
DUP_MIN_BYTES = 300      # 段落重合判定下限：小于此的相同句多为模板话术，不报
PREDICT_TOL = 30.0       # 申报与实测偏差容忍（%）
ACC = {"compress", "reclaim", "migrate"}


def _ledger(root):
    p = Path(root) / LEDGER_REL
    recs = []
    if not p.is_file():
        return recs
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r.get("readable_total"), int):
            recs.append(r)
    return recs


def _blocks(p, min_bytes=DUP_MIN_BYTES):
    try:
        t = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    out = {}
    for b in re.split(r"\n\s*\n", t):
        b = b.strip()
        if len(b.encode()) >= min_bytes:
            out.setdefault(b[:100], []).append(len(b.encode()))
    return out


def _docnum(name):
    m = re.match(r"^(\d+)", name or "")
    return m.group(1) if m else ""


def duplicates(root):
    """主文件与冷存档的重复块。段首 100 字相同即视为同一块（中文段落足够判别）。

    R381：区分“同源回留”与“跨文档重复”。RA 的 fake 判据只问“被压缩/迁出的那一份原文是否
    仍留在其来源主文件”。冷存文件名带来源文档号（`74-…`/`78-…`）；若相同段落在**另一份**
    暖层文档（如 77 引用 78 的 R360 勘误）也出现，那不是本轮迁移没搬走，而是既有跨文档重复，
    单列 cross_* 供人工去重，不冒充“减法造假”。否则任何跨文档引用都会让合法轮转永久失败。
    """
    root = Path(root)
    cold_dir = root / "archive" / "cold"
    if not cold_dir.is_dir():
        return {"bytes": 0, "pairs": [], "cross_bytes": 0, "cross_pairs": [], "note": "无冷存档目录"}
    cold = {}
    for p in cold_dir.glob("*.md"):
        for k, sizes in _blocks(p).items():
            cold.setdefault(k, (p.name, sizes))
    pairs, cross_pairs, total, cross_total = [], [], 0, 0
    for p in (root / "references").glob("*.md"):
        for k, sizes in _blocks(p).items():
            if k in cold:
                cname, csizes = cold[k]
                n = min(len(sizes), len(csizes))
                b = min(sizes[0], csizes[0]) * n
                rec = {"main": p.name, "cold": cname, "bytes": b, "head": k[:40]}
                if _docnum(p.name) and _docnum(p.name) == _docnum(cname):
                    total += b; pairs.append(rec)
                else:
                    cross_total += b; cross_pairs.append(rec)
    return {"bytes": total, "pairs": pairs[:12], "cross_bytes": cross_total,
            "cross_pairs": cross_pairs[:12], "note": ""}


def knowledge(root):
    """知识守恒量：机制条目、判据、冷存指针可解析率。"""
    root = Path(root)
    mm = _safe(paths.eng("archive", ".mechanism-map.json"), {})
    idx = _safe(paths.eng("archive", ".criteria-index.json"), {})
    ptrs = 0
    ok = 0
    for p in (root / "references").glob("*.md"):
        try:
            t = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        # R492: char class adds U+00B7 (middle dot) - same family gap as paths.py; dotted cold filenames were invisible to this observation metric.
        for m in re.finditer(r"archive/cold/([0-9A-Za-z\-_.\u00b7\u4e00-\u9fff]+\.md)", t):
            ptrs += 1
            if (root / "archive" / "cold" / m.group(1)).is_file():
                ok += 1
    return {"mechanisms": len(mm.get("entries") or []),
            "criteria": len(idx.get("criteria") or {}),
            "cold_pointers": ptrs, "resolvable": ok,
            "resolvable_rate": round(100.0 * ok / max(1, ptrs), 1)}


def _safe(p, d):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def readable_now(root):
    """当前可读载荷＝SKILL.md + references/*.md 的磁盘字节。

    **必须量磁盘，不是量台账**：台账最后一条只记到"上次治理运行那一刻"，
    其后的手工编辑它不知道；拿台账末条当"现在"，等于每轮都缺掉本轮的减法。
    """
    root = Path(root)
    n = (ENG / "SKILL.md").stat().st_size if (ENG / "SKILL.md").is_file() else 0
    for p in (root / "references").glob("*.md"):
        n += p.stat().st_size
    return n


def audit(root):
    root = Path(root)
    recs = _ledger(root)
    if len(recs) < 1:
        return {"ok": False, "readable": False,
                "why": "台账为空：跨轮差不可测（run 内差看不见手工编辑，"
                       "用它会得出 readable_delta=0 的假结论）",
                "verdict": "unmeasurable"}
    a = recs[-2] if len(recs) >= 2 else recs[-1]
    b = recs[-1]
    now = readable_now(root)
    # 跨轮差＝**磁盘现值 − 上一条台账**（台账末条之后的编辑才算本轮动作）
    t = now - b["readable_total"]
    # 轮窗差＝磁盘现值 − 再上一条台账。为什么需要两个量：
    # 治理器自己会写一条台账，它跑完之后的本轮编辑只是"轮内补记"；
    # 只看 t 会把"跑了压缩 + 随后补文档"判成持平，本轮的真减被吞掉。
    span = now - a["readable_total"] if len(recs) >= 2 else t
    eff = min(t, span)
    dup = duplicates(root)
    kn = knowledge(root)
    # 申报：最近一条台账里 compress/migrate/reclaim 的字节（actions 里人填的 note 值）
    decl = sum(int(x.get("bytes") or 0) for x in (b.get("actions") or [])
               if x.get("kind") in ACC)
    logged = any(x.get("kind") in ACC for x in (b.get("actions") or []))
    # 偏差只在"确实在减"时才有意义：总量上涨时算偏差＝拿错基准做除法
    dev = (abs(decl - abs(eff)) / float(abs(eff)) * 100.0) if eff < 0 else None
    band = max(2, int(0.005 * a["readable_total"]))
    if eff < -band and dup["bytes"] <= DUP_MIN_BYTES and kn["resolvable_rate"] >= 99.0:
        verdict = "real"
    elif eff < -band and (dup["bytes"] > DUP_MIN_BYTES or kn["resolvable_rate"] < 99.0):
        verdict = "fake"
    elif abs(eff) <= band:
        verdict = "migrate" if logged else "flat"
    else:
        verdict = "grow"
    why = []
    if verdict == "fake":
        if dup["bytes"] > DUP_MIN_BYTES:
            why.append("重复块 %d B 仍在主文件：压缩只写了压缩态，原文没移出"
                       "（主文件与 archive/cold 内容并存＝净效果是复制一份）" % dup["bytes"])
        if kn["resolvable_rate"] < 99.0:
            why.append("冷存指针可解析率 %.1f%% < 99%%：知识移走了但拿不回来" % kn["resolvable_rate"])
    if verdict == "fake" and not logged:
        why.append("且台账无 compress/migrate 记账——删知识冒充减法在台账上无痕（减法识别律失效）")
    if decl and dev is not None and dev > PREDICT_TOL:
        why.append("申报 %d B vs 跨轮实测 %d B，偏差 %.0f%% > %.0f%%（预测失真）"
                   % (decl, abs(t), dev, PREDICT_TOL))
    return {"ok": verdict == "real", "readable": True, "why": why, "verdict": verdict,
            "round_delta": t, "span_delta": span,
            "prev": b["readable_total"], "span_prev": a["readable_total"], "now": now,
            "prev_ts": b.get("ts"), "now_ts": "disk",
            "declared_bytes": decl,
            "deviation_pct": None if dev is None else round(dev, 1),
            "dup_bytes": dup["bytes"], "dup_pairs": dup["pairs"],
            "cross_dup_bytes": dup.get("cross_bytes", 0), "cross_dup_pairs": dup.get("cross_pairs", []),
            "knowledge": kn,
            "logged": logged,
            "ledger_delta_field": (b.get("verify") or {}).get("readable_delta")}


def selftest():
    """R382：防“为了通过轮转而把 RA 判据改软”——同源回留仍必须算 dup；只有跨文档重复单列。"""
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    def mkroot():
        root = Path(tempfile.mkdtemp(prefix="ra_selftest_"))
        (root / "references").mkdir(); (root / "archive" / "cold").mkdir(parents=True)
        return root
    para = "同源回留必须仍抓：" + ("这一段是跨文档重复的相同段落内容。" * 18)
    body = "## R100 试验节\n\n" + para + "\n"
    # ① 同源：cold/74-… 与 references/74-… 同段 → dup_bytes>0、cross=0
    r1 = mkroot(); (r1 / "archive/cold/74-R100-试验.md").write_text(body, encoding="utf-8")
    (r1 / "references/74-试验.md").write_text(body, encoding="utf-8")
    d1 = duplicates(r1)
    rep(d1["bytes"] >= DUP_MIN_BYTES and d1.get("cross_bytes", 0) == 0, "RA自证：同源暖/冷重复仍计入dup（fake判据未被改软）")
    # ② 跨文档：cold/74 与 references/77 同段 → dup_bytes=0、cross_bytes>0
    r2 = mkroot(); (r2 / "archive/cold/74-R100-试验.md").write_text(body, encoding="utf-8")
    (r2 / "references/77-引用.md").write_text(body, encoding="utf-8")
    d2 = duplicates(r2)
    rep(d2["bytes"] == 0 and d2.get("cross_bytes", 0) >= DUP_MIN_BYTES and d2.get("cross_pairs"), "RA自证：跨文档重复只记cross不冒充同源回留")
    # ③ 不同内容：不误报
    r3 = mkroot(); (r3 / "archive/cold/74-R100-试验.md").write_text(body, encoding="utf-8")
    (r3 / "references/74-试验.md").write_text("## R100 试验节\n\n" + ("完全不同内容。" * 40) + "\n", encoding="utf-8")
    d3 = duplicates(r3)
    rep(d3["bytes"] == 0 and d3.get("cross_bytes", 0) == 0, "RA自证：不同内容不误报重复")
    return all(v for _, v in rows), rows


def _cli():
    ap = argparse.ArgumentParser(description="减法轮审计：跨轮差 + 重复块 + 知识守恒 + 申报一致")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows:
            print(("PASS" if v else "FAIL"), m)
        raise SystemExit(0 if ok else 1)
    r = audit(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    if not r.get("readable"):
        print("不可测：" + r["why"])
        return
    print("判决：%s（本轮窗 %+d B：%d → %d；其中末段 %+d B）"
          % (r["verdict"], r["span_delta"], r["span_prev"], r["now"],
             r["round_delta"]))
    print("重复块 %d B / 冷存指针可解析 %.1f%% / 申报 %d B（偏差 %s）"
          % (r["dup_bytes"], r["knowledge"]["resolvable_rate"],
             r["declared_bytes"],
             "n/a" if r["deviation_pct"] is None else "%.1f%%" % r["deviation_pct"]))
    print("机制 %d 条 / 判据 %d 条" % (r["knowledge"]["mechanisms"], r["knowledge"]["criteria"]))
    for w in r["why"]:
        print("  ! " + w)
    for p in r["dup_pairs"][:5]:
        print("  · 重复 %5d B  %s ↔ %s  「%s」" % (p["bytes"], p["main"], p["cold"], p["head"]))


if __name__ == "__main__":
    _cli()
