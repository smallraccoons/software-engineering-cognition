# -*- coding: utf-8 -*-
"""derivation_audit.py — derived_by 出身一致性审计（R463 非实例修复·检测半边）。

背景（R463 第一性收束·项1 真根源）：
  值导出器 criteria_sv.py 在 --emit 时把经手判据的 derived_by（出身字段）覆写为固定戳
  "criteria_sv.py:R151"——把「谁导出了值」混同「判据生于哪轮」。源头已停写（见
  criteria_sv.py R463 注释·与 R159「字段独家」原则同构）。本审计是检测半边，机检三类缺陷：

    A. writer_stamped      derived_by 含写入器脚本戳（criteria_sv/scope_check/trace_defect＋轮号）。
                           写入器是值/审计导出器、非出身记录者；其戳＝出身污染。
    B. born_vs_derived     born_from 轮 ≠ derived_by 轮（双字段俱在）。born_from 是判据真生轮
                           （登记过程所记），derived_by 与之矛盾即至少一字段被污染。
    C. temporal_impossible derived_by 轮 < born_from 轮（先「 derive」后「出生」＝物理不可能）。
                           此即 R462 提案的「时间不可能性检测」，以 born_from 为出生真值落地。

  修复方向（实例级·另裁，非本审计职权）：A 类且有 born_from → derived_by=born_from（grounded
  回修）；无 born_from 者须台账创建记录（**N-xxx（Ryyy）** 锚）另源。本审计只读、不写盘。

  判别力自证（selftest）：正案抓 writer 戳/字段矛盾/时间不可能，负案不误报一致条目与
  author:Rxx 作者注（非写入器戳）。--strict 有疑点 exit 1（可接 gate 体检位·默认 informational）。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 写入器脚本戳：值/审计导出器不是出身记录者。戳＝脚本名＋轮号（格式宽配 .py:R / :R / 空格）。
WRITER_STAMP = re.compile(r"(criteria_sv\.py|scope_check|trace_defect\.py)\s*:?\s*R\d+")
ROUND_RE = re.compile(r"R(\d+)")


def _round_of(s):
    m = ROUND_RE.search(str(s or ""))
    return int(m.group(1)) if m else None


def load_index(root):
    # 引擎资产用 paths.eng（ENGINE_ROOT），不用 root 拼（SS 作用域：发布后陌生项目 root 无 archive/）
    import paths as _P
    p = str(_P.eng("archive", ".criteria-index.json"))
    with io.open(p, encoding="utf-8") as fh:
        return (json.load(fh).get("criteria") or {})


def audit(index):
    """三类出身缺陷。返回 dict（均为列表，元素含判据名＋关键字段）。只读、不判定修复。"""
    writer_stamped = []    # (name, derived_by, born_from)
    mismatch = []          # (name, born_from_round, derived_by_round)
    impossible = []        # (name, born_from_round, derived_by_round)  derived < born
    for name, v in index.items():
        if not isinstance(v, dict):
            continue
        db = str(v.get("derived_by") or "")
        bf = v.get("born_from")
        if WRITER_STAMP.search(db):
            writer_stamped.append((name, db, bf))
        bfr, dbr = _round_of(bf), _round_of(db)
        if bfr and dbr and bfr != dbr:
            mismatch.append((name, bfr, dbr))
            if dbr < bfr:
                impossible.append((name, bfr, dbr))
    return {
        "writer_stamped": writer_stamped,
        "born_vs_derived_mismatch": mismatch,
        "temporal_impossible": impossible,
    }


def selftest():
    errs, cnt = [], [0]

    def rep(ok, msg):
        cnt[0] += 1
        if not ok:
            errs.append(msg)

    idx = {
        # 正案 A：写入器戳（criteria_sv / scope_check）
        "check_a": {"derived_by": "criteria_sv.py:R151", "born_from": "R36"},
        "check_b": {"derived_by": "scope_check:R166 实测（AST 派生位）", "born_from": None},
        # 负案：一致（born==derived 同轮）
        "check_c": {"derived_by": "R230", "born_from": "R230"},
        # 正案 C：时间不可能（derived R189 < born R261）
        "check_d": {"derived_by": "R189", "born_from": "R261"},
        # 负案：author:Rxx 作者注（非写入器戳）·一致
        "check_e": {"derived_by": "author:R37:jr-entry-guard", "born_from": "R37"},
    }
    r = audit(idx)
    rep(len(r["writer_stamped"]) == 2,
        "writer_stamped 应 2（check_a,check_b）实 %d" % len(r["writer_stamped"]))
    rep({n for n, _, _ in r["writer_stamped"]} == {"check_a", "check_b"},
        "writer_stamped 名单应 {check_a,check_b}")
    rep(len(r["born_vs_derived_mismatch"]) == 2,
        "mismatch 应 2（check_a 36≠151、check_d 261≠189）实 %d"
        % len(r["born_vs_derived_mismatch"]))
    rep({n for n, _, _ in r["temporal_impossible"]} == {"check_d"},
        "temporal_impossible 应仅 {check_d}（derived R189 < born R261）")
    rep("check_c" not in [n for n, _, _ in r["born_vs_derived_mismatch"]],
        "check_c 一致不应入 mismatch")
    rep("check_e" not in [n for n, _, _ in r["writer_stamped"]],
        "author:Rxx 作者注不应判为写入器戳")
    rep(not r["temporal_impossible"] or
        all(d < b for _, b, d in r["temporal_impossible"]),
        "temporal_impossible 每条须 derived<born")
    return errs, cnt[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description="derived_by 出身一致性审计（只读）")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="有 writer_stamped 或 temporal_impossible 即 exit 1")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        errs, n = selftest()
        print("derivation_audit selftest: %d/%s %s"
              % (n - len(errs), n, "PASS" if not errs else "FAIL"))
        for e in errs:
            print("  ERR:", e)
        return 1 if errs else 0

    index = load_index(a.root)
    r = audit(index)
    ws, mm, imp = r["writer_stamped"], r["born_vs_derived_mismatch"], r["temporal_impossible"]

    if a.json:
        print(json.dumps({
            "total_criteria": len(index),
            "writer_stamped": [{"name": n, "derived_by": d, "born_from": b} for n, d, b in ws],
            "born_vs_derived_mismatch": [{"name": n, "born_from": b, "derived_by": d} for n, b, d in mm],
            "temporal_impossible": [{"name": n, "born_from": b, "derived_by": d} for n, b, d in imp],
        }, ensure_ascii=False, indent=1))
    else:
        print("derived_by 出身一致性审计（只读）· 判据总数 %d" % len(index))
        print("  A 写入器戳 writer_stamped      : %d" % len(ws))
        for n, d, b in ws[:12]:
            print("      %-34s derived_by=%-28s born_from=%s" % (n, d, b or "—"))
        if len(ws) > 12:
            print("      … 另 %d 条" % (len(ws) - 12))
        print("  B born_from↔derived_by 矛盾    : %d" % len(mm))
        print("  C 时间不可能（derived<born）    : %d" % len(imp))
        for n, b, d in imp[:12]:
            print("      %-34s born=R%d  derived=R%d（先derive后出生）" % (n, b, d))
        # 修复线索
        fixable = [n for n, _, b in ws if b]
        need_ledger = [n for n, _, b in ws if not b]
        print("  修复线索：writer 戳中 born_from 可 grounded 回修 %d 条；无源须台账另源 %d 条"
              % (len(fixable), len(need_ledger)))

    bad = bool(ws or imp)
    return 1 if (a.strict and bad) else 0


if __name__ == "__main__":
    sys.exit(main())
