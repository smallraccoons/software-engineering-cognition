#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R50 治理账本真实外置执行器（可回滚 / 逐本字节守恒 / 不藏字节）。

三本台账原文从 references/ 搬到 archive/governance/；暖层只留一行指针。
- --apply  真实执行（先写回滚快照）
- --check  守恒校验（不写盘）
- --rollback <快照目录名>  从快照恢复原文

反造假：moved_bytes 与 per_book 逐本取自迁移前真实字节，迁移后逐本复算；
任一不符即判失败，不谎报守恒（R49 副本 A=1 假证教训）。
"""
import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import ledger_paths as lp  # noqa: E402

POINTER = ("> [治理账本] 原文 {n} B 已完整迁入 archive/governance/{book}；"
           "本文件仅保留指针。写入须经 scripts/ledger_append.py（取号+LayerOps 鉴权），"
           "不得直接追加本指针文件。\n")


def snapshot():
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = ROOT / "archive" / ".rollback" / ("manual-R50-governance-" + ts)
    d.mkdir(parents=True, exist_ok=False)
    for b in lp.LEDGERS:
        src = ROOT / "references" / b
        if src.exists():
            shutil.copy2(src, d / b)
    return d


def _already(b, gov):
    """已迁移判定：冷存有本、且暖层已是指针（≤1024 B）——**幂等的物理量**。

    R164 修：原 apply() 对全部账本一视同仁地"读暖层→写冷存→写指针"。首次迁移后
    暖层只剩 214 B 指针，再跑一次就把 per_book 基线改写成 214，守恒式随之失真，
    且"合法追加"会被读成"藏字节"。**修复器必须幂等**：已迁移的书不得再迁。
    """
    cold = gov / b
    if not cold.exists():
        return False
    warm = ROOT / "references" / b
    if not warm.exists():
        return True
    return len(warm.read_bytes()) <= 1024 and cold.stat().st_size > 1024


def _prior_state(gov):
    st = gov / ".governance-state.json"
    if not st.exists():
        return {}
    try:
        return json.loads(st.read_text(encoding="utf-8"))
    except Exception:
        return {}


def apply():
    snap = snapshot()
    gov = lp.gov_dir(ROOT)
    gov.mkdir(parents=True, exist_ok=True)
    prior = _prior_state(gov)
    per = dict(prior.get("per_book") or {})
    per_sha = dict(prior.get("per_book_sha256") or {})
    details, skipped = [], []
    for b in lp.LEDGERS:
        if _already(b, gov):
            skipped.append("%s(已是存量 %d B)" % (b, int(per.get(b, 0))))
            continue
        src = ROOT / "references" / b
        if not src.exists():
            return 1, "暖层缺文件：" + str(src)
        raw = src.read_bytes()
        per[b] = len(raw)
        per_sha[b] = hashlib.sha256(raw).hexdigest()
        (gov / b).write_bytes(raw)
        src.write_text(POINTER.format(n=len(raw), book=b), encoding="utf-8", newline="\n")
        details.append("%s %d B" % (b, len(raw)))
    state = {
        "moved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "moved_bytes": sum(int(v) for v in per.values()),
        "per_book": per,
        "per_book_sha256": per_sha,
        "rollback_from": str(snap.relative_to(ROOT)),
        "note": "R50 真实外置；暖层仅指针，真值在 archive/governance/（R164 起幂等增量迁移）",
    }
    (gov / ".governance-state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    w, c, ok, detail = lp.conservation(ROOT)
    print("迁移：%s；回滚快照：%s" % ("；".join(details) or "无（全部已迁移）", snap.name))
    if skipped:
        print("幂等跳过：%s" % "；".join(skipped))
    print("守恒：%s（%s）" % ("PASS" if ok else "FAIL", detail))
    return (0 if ok else 1), detail


def check():
    w, c, ok, detail = lp.conservation(ROOT)
    print("暖层 %s B / 治理账本 %s B / 守恒=%s / %s" % (w, c, ok, detail))
    return 0 if ok else 1


def rollback(name):
    d = ROOT / "archive" / ".rollback" / name
    if not d.is_dir():
        print("快照不存在：" + str(d))
        return 1
    for b in lp.LEDGERS:
        src = d / b
        if src.exists():
            (ROOT / "references" / b).write_bytes(src.read_bytes())
    shutil.rmtree(lp.gov_dir(ROOT), ignore_errors=True)
    print("已从 %s 恢复三本暖层台账，治理目录已移除。" % name)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--rollback", metavar="SNAPSHOT")
    a = ap.parse_args()
    if a.rollback:
        return rollback(a.rollback)
    if a.apply:
        return apply()[0]
    return check()


if __name__ == "__main__":
    sys.exit(main())
