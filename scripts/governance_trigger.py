#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""governance_trigger · 治理触发固化机制（R497 非实例深度修复）

## 第一性：为什么需要这个机制

固化闭环（实践→提炼→harvest→台账→判据）的价值已由 R318 active_cognition_loop
等机制确立，但「何时启动固化」一直靠智能体自觉（纪律），无常态触发器。
后果实测（2026-12-28）：智能体在外部项目连续产出认知（拓扑 SOP/插件本体分析），
却未触发固化闭环，需用户提醒才补——这正是 AΩ 自我守护律的缺陷证据
（外部纠正频率不降＝系统未把纠正内化为机检触发器），也是 ref129
「好实践未机制化＝会失效」与 adjudicate R52「须人裁＝缺机制」的又一实例。

本机制把「收工必固化」从纪律变成机检触发器：检测固化载体（practice-log/）的
在场性与新鲜度。载体缺位／停摆 ⇒ 报红，使「未固化」第一次有了负反馈。

## 诚实边界（不声称做不到的）

插件不可见智能体在外部项目的工作，故本判据**不直接检测「外部工作发生」**；
它检测「固化载体是否在维护」——这是插件可见的真源。外部工作→固化的连接
仍由 practice 正门（intake→deliver→decide，ref44）承担；本判据守其载体不荒废。
这是有意的架构选择（守可见真源），非缺陷。

## 四问（R174 入场契约）

- cell: [GOVERNANCE, TRIGGER] —— 审「治理闭环」×「触发载体在场」
- method: 纵轴＝固化闭环载体层；横轴＝practice-log 产物在场性×新鲜度
- neg_example: 空 practice-log／停摆固化两个坏样本必须报红（见 selftest）
- guard: EXIT=1；报红后由 cognition_gate 聚合，active_cognition_loop 回流

用法：python governance_trigger.py --check | --selftest
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))

# 固化节奏：practice-log 应有近期固化记录。超过此天数无产物＝固化停摆。
# 取 14 天：覆盖「连续多日无固化」而不误伤正常间歇；可经环境变量覆核。
STALE_DAYS = int(os.environ.get("GOV_TRIGGER_STALE_DAYS", "14"))


def _practice_logs(root):
    d = Path(root) / "practice-log"
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.md"))


def check(root=DEFAULT_ROOT, today=None):
    """检测固化载体在场性×新鲜度。返回 (errors, warnings, rows)。"""
    errors, warnings, rows = [], [], []
    logs = _practice_logs(root)
    if not logs:
        errors.append(
            "固化载体缺位：practice-log/ 无任何固化记录——固化闭环未启动，"
            "或固化未落插件自有位（违 H-0782：实践日志须落 practice-log/）")
        rows.append({"item": "GOV-TRIGGER", "level": "ERROR",
                     "doc": "practice-log/ 空或缺失",
                     "guard": "EXIT=1", "note": "固化闭环无载体"})
        return errors, warnings, rows

    newest_name = logs[-1].stem  # 期望 YYYY-MM-DD
    try:
        newest_date = datetime.strptime(newest_name, "%Y-%m-%d")
    except ValueError:
        warnings.append("practice-log/ 最新文件名非 YYYY-MM-DD，无法判新鲜度：%s" % newest_name)
        rows.append({"item": "GOV-TRIGGER", "level": "WARN", "doc": newest_name,
                     "guard": "obs", "note": "命名异常，新鲜度不可判"})
        return errors, warnings, rows

    ref = today or datetime.now()
    age = (ref - newest_date).days
    if age > STALE_DAYS:
        errors.append(
            "固化停摆：practice-log/ 最近固化记录距今 %d 天（> %d）——"
            "固化闭环未常态触发，收工未固化在穿透" % (age, STALE_DAYS))
        rows.append({"item": "GOV-TRIGGER", "level": "ERROR",
                     "doc": "%s（%d 天前）" % (newest_name, age),
                     "guard": "EXIT=1", "note": "固化停摆"})
    else:
        rows.append({"item": "GOV-TRIGGER", "level": "OK",
                     "doc": "%s（%d 天前，共 %d 条）" % (newest_name, age, len(logs)),
                     "guard": "-", "note": "固化载体在场且新鲜"})
    return errors, warnings, rows


def selftest():
    """证伪（R174 neg_example）：坏样本必须报红，好样本不得误报。"""
    ok = True
    rows = []
    tmp = tempfile.mkdtemp(prefix="govtrig_")
    try:
        # 坏样本 1：practice-log 缺失/空 ⇒ 必须报红
        e, w, r = check(tmp, today=datetime(2026, 12, 28))
        if e:
            rows.append("PASS 空载体报红：%s" % e[0][:40])
        else:
            ok = False
            rows.append("FAIL 空载体未报红（判别力缺失）")

        # 坏样本 2：固化停摆（最近记录距今 > STALE_DAYS）⇒ 必须报红
        os.makedirs(os.path.join(tmp, "practice-log"), exist_ok=True)
        Path(tmp, "practice-log", "2026-11-01.md").write_text("# old", encoding="utf-8")
        e, w, r = check(tmp, today=datetime(2026, 12, 28))
        if e:
            rows.append("PASS 停摆报红：%s" % e[0][:40])
        else:
            ok = False
            rows.append("FAIL 停摆未报红（判别力缺失）")

        # 好样本：新鲜记录 ⇒ 不得报红
        Path(tmp, "practice-log", "2026-12-27.md").write_text("# fresh", encoding="utf-8")
        e, w, r = check(tmp, today=datetime(2026, 12, 28))
        if not e:
            rows.append("PASS 新鲜固化不误报")
        else:
            ok = False
            rows.append("FAIL 新鲜固化误报红：%s" % e[0][:40])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description="治理触发固化机制（R497）")
    ap.add_argument("--check", action="store_true", help="对当前根跑检测")
    ap.add_argument("--selftest", action="store_true", help="跑证伪自证")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    a = ap.parse_args()

    if a.selftest:
        ok, rows = selftest()
        for r in rows:
            print(r)
        print("SELFTEST:", "PASS" if ok else "FAIL")
        sys.exit(0 if ok else 1)

    e, w, rows = check(a.root)
    for r in rows:
        print("%-12s %-6s %s | %s" % (r.get("item"), r.get("level"), r.get("doc"), r.get("note")))
    for x in w:
        print("WARN:", x)
    if e:
        for x in e:
            print("ERROR:", x)
        sys.exit(1)
    print("OK：固化载体在场且新鲜")
    sys.exit(0)


if __name__ == "__main__":
    main()