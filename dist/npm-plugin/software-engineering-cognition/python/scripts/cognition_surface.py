#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognition_surface · 认知面回流门禁（R498 · H-0784 机制化 · SURFACE-ROUTE）

## 第一性：为什么需要这个机制

H-0784 立了插件自有记忆与智能体记忆的边界：插件自有认知宿主无关、落工作区
（practice-log/ 为正源），智能体记忆宿主特定（灵枢/dsh-memory）且插件不得写入。
实测 2026-12-28：该律同日两次被违反——插件发布机制认知（新鲜度门禁/描述治理）
被智能体写进灵枢（智能体记忆），工作区零留痕。既有机制拦不住：H-0784 是判据
（门禁审工作区产物，误写发生在智能体侧、插件不可见）；R497 governance_trigger
审载体在场×14 天新鲜度，practice-log 新鲜即通过（误写不会让载体变陈旧）。
纪律（记得落正源）无负反馈＝必然穿透（AΩ：外部纠正频率不降＝缺陷证据）。

本检位把 H-0784 从纪律变成机检触发器：审边界违反的**工作区侧必然后果**——
插件治理工作（scripts/docs/插件包用户可见面）须伴随认知回流落 practice-log/。
误写（只写智能体记忆）在工作区不留痕 ⇒ 回流滞后于工作 ⇒ 报红。
这是「边界违反」第一次有了负反馈。

## 诚实边界（不声称做不到的）

插件不可见智能体记忆 store（灵枢是外部插件，reflow_guard 亦不触外部 store），
故本判据**不直接检测「写进了灵枢」**；它审工作区侧的必然后果（回流缺席/滞后）
——与 R497 同构的架构选择（守可见真源），非缺陷。滞后是欠账上界非欠账本身
（round_alignment 同口径）：无认知价值的工作（纯错别字修正）也会致滞后，
故阈值吸收正常间歇（WARN>3 天 / ERROR>14 天），不做同日误报。

## 四问（R174 入场契约）

- cell: [LEDGER, COVER] —— 审「认知回流」×「边界载体在场」（与 GOV-TRIGGER 同族）
- method: 纵轴＝认知面路由层；横轴＝治理工作新鲜度×回流新鲜度的滞后量
- neg_example: 回流滞后 5 天必须 WARN；滞后 20 天必须 ERROR；同日回流/正常间歇/无工作/无载体不得误报（见 selftest 六判别案）
- guard: EXIT=1；报红后由 cognition_gate 聚合，active_cognition_loop 回流

用法：python cognition_surface.py --check | --selftest
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))

# 阈值：回流滞后 > WARN_DAYS ⇒ WARN（欠账上界）；> ERR_DAYS ⇒ ERROR（回流确定停摆）。
# ERR 与 R497 的 14 天同尺度；WARN=3 天吸收「连续多日工作、里程碑回流」的正常间歇。
WARN_DAYS = float(os.environ.get("SURFACE_WARN_DAYS", "3"))
ERR_DAYS = float(os.environ.get("SURFACE_ERR_DAYS", "14"))

# 插件治理工作面（root 相对）：引擎脚本、设计/SOP 文档、插件包用户可见面与 TS 源。
# 排除：practice-log/（回流面自身）、archive/（治理输出）、references/（台账域）、
# dist/…/python/ 与 src/（生成产物——prepack/build 重建会造成 mtime 自 churn）。
WORK_GLOBS = (
    "scripts/*.py",
    "docs/**/*.md",
    "dist/npm-plugin/software-engineering-cognition/package.json",
    "dist/npm-plugin/software-engineering-cognition/client.js",
    "dist/npm-plugin/software-engineering-cognition/CHANGELOG.md",
    "dist/npm-plugin/software-engineering-cognition/README.md",
    "dist/npm-plugin/software-engineering-cognition/locale/*.json",
    "dist/npm-plugin/software-engineering-cognition/docs/*.md",
    "dist/npm-plugin/software-engineering-cognition/ts/*.ts",
)

# 判别规则（H-0784）：插件自有认知（机制/律/发布/判据）→ 工作区 practice-log/（正源）；
# 智能体会话级学习（环境陷阱/会话上下文）→ 灵枢（便利镜像·宿主特定）。
_RULE = ("H-0784：插件自有认知落工作区 practice-log/（正源）；"
         "智能体会话级学习可落灵枢（镜像）")


def _work_max(root):
    """治理工作面最新 mtime。返回 (mtime, 相对路径)；无工作面返回 (0, None)。"""
    newest, newest_p = 0.0, None
    base = Path(root)
    for pat in WORK_GLOBS:
        for p in base.glob(pat):
            try:
                m = p.stat().st_mtime
            except OSError:
                continue
            if m > newest:
                newest, newest_p = m, str(p)
    return newest, newest_p


def _log_max(root):
    """practice-log/ 最新回流 mtime；目录缺或空返回 None。"""
    d = Path(root) / "practice-log"
    if not d.is_dir():
        return None
    newest = 0.0
    for p in d.glob("*.md"):
        try:
            m = p.stat().st_mtime
        except OSError:
            continue
        if m > newest:
            newest = m
    return newest or None


def check(root=DEFAULT_ROOT):
    """检测认知回流滞后（H-0784 工作区侧必然后果）。返回 (errors, warnings, rows)。"""
    errors, warnings, rows = [], [], []
    work_max, work_p = _work_max(root)
    log_max = _log_max(root)
    if log_max is None:
        # 无回流载体：载体在场性由 GOV-TRIGGER 守（R497），本检位不重复判红。
        rows.append({"item": "SURFACE-ROUTE", "level": "OK",
                     "doc": "practice-log/ 缺席", "guard": "-",
                     "note": "载体在场性由 GOV-TRIGGER 守，不重复判"})
        return errors, warnings, rows
    if work_max <= 0:
        rows.append({"item": "SURFACE-ROUTE", "level": "OK",
                     "doc": "无治理工作面变更", "guard": "-",
                     "note": "无工作可回流，不判"})
        return errors, warnings, rows
    lag_days = (work_max - log_max) / 86400.0
    if lag_days > ERR_DAYS:
        errors.append(
            "认知回流停摆：插件治理工作（%s）比最新回流新 %d 天——回流缺席或误写至"
            "智能体记忆（%s）" % (work_p, int(lag_days), _RULE))
        rows.append({"item": "SURFACE-ROUTE", "level": "ERROR",
                     "doc": "回流滞后 %d 天（> %d）" % (int(lag_days), int(ERR_DAYS)),
                     "guard": "EXIT=1", "note": "回流停摆·疑误写智能体记忆"})
    elif lag_days > WARN_DAYS:
        warnings.append(
            "认知回流滞后：插件治理工作（%s）比最新回流新 %.1f 天——欠账上界"
            "（round_alignment 口径），核对插件机制认知是否落正源（%s）"
            % (work_p, lag_days, _RULE))
        rows.append({"item": "SURFACE-ROUTE", "level": "WARN",
                     "doc": "回流滞后 %.1f 天（> %d）" % (lag_days, int(WARN_DAYS)),
                     "guard": "obs", "note": "回流滞后·欠账上界"})
    else:
        rows.append({"item": "SURFACE-ROUTE", "level": "OK",
                     "doc": "回流滞后 %.1f 天" % lag_days, "guard": "-",
                     "note": "回流与工作同步"})
    return errors, warnings, rows


def selftest():
    """证伪（R174 neg_example）：坏样本必须报红，好样本不得误报。六判别案。"""
    ok = True
    rows = []
    tmp = tempfile.mkdtemp(prefix="cogsurf_")
    try:
        base = Path(tmp)
        (base / "practice-log").mkdir()
        (base / "scripts").mkdir()
        work = base / "scripts" / "x.py"
        work.write_text("# work", encoding="utf-8")
        log = base / "practice-log" / "2026-12-28.md"
        log.write_text("# log", encoding="utf-8")
        now = time.time()

        def set_mtimes(work_age_days, log_age_days):
            os.utime(str(work), (now - work_age_days * 86400,) * 2)
            os.utime(str(log), (now - log_age_days * 86400,) * 2)

        # 坏样本 1：回流滞后 5 天（> WARN 3）⇒ 必须 WARN
        set_mtimes(0, 5)
        e, w, r = check(tmp)
        if w and not e:
            rows.append("PASS 滞后5天报WARN")
        else:
            ok = False
            rows.append("FAIL 滞后5天未报WARN（判别力缺失）")

        # 坏样本 2：回流滞后 20 天（> ERR 14）⇒ 必须 ERROR
        set_mtimes(0, 20)
        e, w, r = check(tmp)
        if e:
            rows.append("PASS 滞后20天报ERROR")
        else:
            ok = False
            rows.append("FAIL 滞后20天未报ERROR（判别力缺失）")

        # 好样本 1：同日回流（log 新于 work）⇒ 不得误报
        set_mtimes(1, 0)
        e, w, r = check(tmp)
        if not e and not w:
            rows.append("PASS 同日回流不误报")
        else:
            ok = False
            rows.append("FAIL 同日回流误报")

        # 好样本 2：正常间歇（滞后 2 天 < WARN 3）⇒ 不得误报
        set_mtimes(2, 0)
        e, w, r = check(tmp)
        if not e and not w:
            rows.append("PASS 正常间歇不误报")
        else:
            ok = False
            rows.append("FAIL 正常间歇误报")

        # 好样本 3：无工作面变更 ⇒ 不判（无工作可回流）
        shutil.rmtree(str(base / "scripts"))
        e, w, r = check(tmp)
        if not e and not w:
            rows.append("PASS 无工作不误报")
        else:
            ok = False
            rows.append("FAIL 无工作误报")

        # 好样本 4：无回流载体 ⇒ 委托 GOV-TRIGGER（R497），不重复判红
        shutil.rmtree(str(base / "practice-log"))
        (base / "scripts").mkdir()
        (base / "scripts" / "x.py").write_text("# work", encoding="utf-8")
        e, w, r = check(tmp)
        if not e and not w:
            rows.append("PASS 无载体委托GOV-TRIGGER不重复判")
        else:
            ok = False
            rows.append("FAIL 无载体时重复判红（应委托 GOV-TRIGGER）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description="认知面回流门禁（R498 · H-0784 机制化）")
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
        print("%-14s %-6s %s | %s" % (r.get("item"), r.get("level"), r.get("doc"), r.get("note")))
    for x in w:
        print("WARN:", x)
    if e:
        for x in e:
            print("ERROR:", x)
        sys.exit(1)
    print("OK：认知回流与工作同步")
    sys.exit(0)


if __name__ == "__main__":
    main()
