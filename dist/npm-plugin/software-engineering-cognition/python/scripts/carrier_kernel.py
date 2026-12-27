#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""carrier_kernel · manifest 驱动载体内核 v1（元机制 SOP · R446）。

## 第一性：为什么这是元机制

R395 元 SOP（模式治理内核 / Meta-SOP）：好机制应成为载体默认继承的契约——
新载体只填描述符，不再逐载体写脚本、逐项检查。但「manifest 驱动内核」——
一条通用检查读载体护照（carrier-manifest.json）对每载体统一体检、而非每载体
各写一行护栏——长期未实现（R395 原文：「目前只做到手写实例 RL/CL，manifest
驱动内核尚未实现——这是下一期真正的元机制落地」）。本机制是该内核的首个可
复算实现：读 manifest 的 carriers 数组，对每载体做三面无差别检查，全部由
manifest 驱动（零逐载体硬编码）：

  面① DESCRIPTOR（描述符完备 / 黄金路径）：循 R395 黄金路径模板，每载体须填
       对象源、审阅周期、使用信号、退场/备份四项（＋治理字段 owner/gate_row/
       status/adoption/night_watchman）。缺字段＝登记不完备＝WARN。
  面② OBJECT-SOURCE（对象源可解析）：object_source 须为实存文件或 glob 命中≥1。
       不可解析＝描述符漂移（路径过期/目标缺失/未实体化）＝WARN，并注 retire_policy
       语境供人裁定（not migrated 载体的路径过期 vs 活跃载体的目标缺失）。
  面③ FIELD-VALID（字段有效）：review_interval 正整数、adoption 非负整数、
       status ∈ 有效集（golden-path/registered/task-loop）、night_watchman 布尔。
       非法＝WARN。

三面具同一骨架：声明(manifest) → 真对账(文件系统真相) → 判别力回测(selftest)。
与 round_alignment / skeleton_reconciliation 同构，皆「对账三角」实例：
manifest 声明（期望）→ 文件系统实况（实际）→ 漂移（偏差）。

## 诚实边界（不造假达标）

  · 本机制只审「描述符是否完备、对象源是否可解析、字段是否有效」，不审载体内容
    质量（那属各载体自己的 consumer，如 pattern_governance 适应度函数），不裁定
    载体退场（那属人/守夜人），不改 manifest（只测量报出，漂移纠正另走治理增量）。
  · 门禁已接入（R447）：cognition_gate.check_carrier_kernel 消费本体检（循
    check_round_alignment 模式：定义＋聚合两点），元机制被门禁消费防死机制；
    「把 RL/CL 统一下来」由 manifest 驱动统一体检完成，不再逐载体手写门禁行。
  · glob 用 stdlib 非递归匹配；object_source 空串计为不可解析（不豁免——空声明
    本身就是登记不完备）。

用法：
  python carrier_kernel.py --check     # manifest 驱动载体体检（默认）
  python carrier_kernel.py --selftest  # 判别力回测
  python carrier_kernel.py --json      # 打印全量结果
"""
from __future__ import annotations

import argparse
import glob as _globmod
import json
import os
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
MANIFEST_REL = "archive/governance/carrier-manifest.json"

# R395 黄金路径模板四项＋治理字段（描述符完备必需字段）
REQUIRED_FIELDS = ("object_source", "review_interval", "use_signals",
                   "retire_policy", "backup_policy", "owner", "gate_row",
                   "status", "adoption")
VALID_STATUS = ("golden-path", "registered", "task-loop")


def _load_manifest(root):
    """读载体护照。返回 (manifest, status)：status ∈ {ok, absent, corrupt}。
    R449 修复：解析失败不再静默返 {}（fail-open），显式标 corrupt——check 须
    区分『无载体（正常态）』与『护照损坏（对账不可判）』，不得把损坏报成『无 carriers 数组』。"""
    p = os.path.join(root, MANIFEST_REL.replace("/", os.sep))
    if not os.path.exists(p):
        return {}, "absent"
    try:
        return json.loads(Path(p).read_text(encoding="utf-8")), "ok"
    except Exception:
        return {}, "corrupt"


def _resolve_object_source(obj, root):
    """对象源解析：glob（含 *?[]）命中≥1，或文件/目录实存。
    返回 (resolvable: bool, detail)。空串＝False（空声明即不完备，不豁免）。"""
    if obj is None or not str(obj).strip():
        return False, "object_source 为空"
    obj = str(obj).strip()
    full = os.path.join(root, obj.replace("/", os.sep))
    if any(ch in obj for ch in "*?["):
        try:
            n = len(_globmod.glob(full, recursive=False))
        except Exception as e:  # noqa: BLE001
            return False, "glob 异常：%s" % str(e)[:40]
        return (n >= 1), ("glob %d 命中" % n if n >= 1 else "glob 0 命中")
    exists = os.path.exists(full)
    return exists, ("实存" if exists else "路径不存在")


def check_carrier(carrier, root):
    """单载体三面无差别检查。返回 (issues, info)。"""
    issues = []
    cid = str(carrier.get("carrier", "?"))
    # 面① 描述符完备（黄金路径）
    missing = [k for k in REQUIRED_FIELDS if k not in carrier or carrier[k] is None]
    if missing:
        issues.append("描述符缺字段：%s" % ",".join(missing))
    # 面③ 字段有效
    ri = carrier.get("review_interval")
    if ri is not None and (isinstance(ri, bool) or not isinstance(ri, int) or ri <= 0):
        issues.append("审阅周期非法（应正整数）：%r" % ri)
    ad = carrier.get("adoption")
    if ad is not None and (isinstance(ad, bool) or not isinstance(ad, int) or ad < 0):
        issues.append("采用数非法（应非负整数）：%r" % ad)
    st = carrier.get("status")
    if st is not None and st not in VALID_STATUS:
        issues.append("状态值非法：%r（有效：%s）" % (st, "/".join(VALID_STATUS)))
    if "night_watchman" in carrier and not isinstance(carrier["night_watchman"], bool):
        issues.append("守夜人标记非布尔：%r" % carrier["night_watchman"])
    # 面② 对象源可解析
    obj = carrier.get("object_source")
    res, detail = _resolve_object_source(obj, root)
    if not res:
        retire = str(carrier.get("retire_policy", ""))
        ctx = "（not migrated 载体，路径可能过期）" if "not migrated" in retire else ""
        issues.append("对象源不可解析：%s — %s%s" % (obj, detail, ctx))
    info = {"carrier": cid, "object_source": obj, "resolvable": res, "detail": detail}
    return issues, info


def check(root):
    """manifest 驱动载体体检。返回 (errors, warnings, rows)。"""
    errors, warnings, rows = [], [], []
    manifest, mstatus = _load_manifest(root)
    if mstatus == "corrupt":
        errors.append("载体内核对账不可判：护照文件损坏（%s 不可解析）——不得当『无载体正常态』（fail-closed）" % MANIFEST_REL)
        return errors, warnings, rows
    carriers = manifest.get("carriers")
    if not isinstance(carriers, list) or not carriers:
        if mstatus == "absent":
            warnings.append("载体内核不可判：护照不存在（%s）——正常态：尚未登记载体" % MANIFEST_REL)
        else:
            warnings.append("载体内核不可判：manifest 无 carriers 数组（%s）——正常态：尚未登记载体" % MANIFEST_REL)
        return errors, warnings, rows
    n_res, n_bad = 0, 0
    for c in carriers:
        if not isinstance(c, dict):
            warnings.append("载体内核：非对象载体条目，已跳过")
            continue
        issues, info = check_carrier(c, root)
        for iss in issues:
            warnings.append("载体[%s] %s" % (info["carrier"], iss))
        if issues:
            n_bad += 1
        if info["resolvable"]:
            n_res += 1
        rows.append(info)
    rows.append({"carrier": "__summary__", "object_source": "",
                 "resolvable": None,
                 "detail": "%d 载体 / %d 对象源可解析 / %d 有议题"
                           % (len(carriers), n_res, n_bad)})
    return errors, warnings, rows


def selftest():
    """判别力回测：临时目录文件系统案＋纯逻辑案。全过返回 (True, '')。"""
    fails = []
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "sub"), exist_ok=True)
        Path(os.path.join(td, "real.md")).write_text("x", encoding="utf-8")

        base = {"owner": "assistant", "review_interval": 3, "use_signals": ["s"],
                "retire_policy": "event", "backup_policy": "event",
                "gate_row": "CL", "status": "registered", "adoption": 2,
                "night_watchman": True}

        # 案1 正例：描述符完备＋对象源实存 → 0 议题
        i1, _ = check_carrier(dict(base, carrier="ok", object_source="real.md"), td)
        if i1:
            fails.append("案1 完备载体应 0 议题，实得：%s" % i1)

        # 案2 正例：glob 命中
        i2, inf2 = check_carrier(dict(base, carrier="g", object_source="*.md"), td)
        if i2 or not inf2["resolvable"]:
            fails.append("案2 glob 应命中 real.md")

        # 案3 负例：缺字段 → 报描述符缺
        c3 = dict(base, carrier="miss", object_source="real.md")
        del c3["review_interval"]
        i3, _ = check_carrier(c3, td)
        if not any("描述符缺" in x for x in i3):
            fails.append("案3 应报描述符缺字段")

        # 案4 负例：活跃载体对象源不存在 → 报不可解析（漂移）
        i4, _ = check_carrier(dict(base, carrier="drift", object_source="nope.md"), td)
        if not any("对象源不可解析" in x for x in i4):
            fails.append("案4 应报对象源不可解析")

        # 案5 语境：not migrated 载体对象源不存在 → 报但注语境
        i5, _ = check_carrier(dict(base, carrier="nm", object_source="nope2.md",
                                   retire_policy="not migrated"), td)
        if not any("not migrated" in x for x in i5):
            fails.append("案5 not migrated 应注语境")

        # 案6 负例：review_interval 非法（0）
        i6, _ = check_carrier(dict(base, carrier="ri", object_source="real.md",
                                   review_interval=0), td)
        if not any("审阅周期非法" in x for x in i6):
            fails.append("案6 review_interval=0 应报非法")

        # 案7 负例：status 非法
        i7, _ = check_carrier(dict(base, carrier="st", object_source="real.md",
                                   status="bogus"), td)
        if not any("状态值非法" in x for x in i7):
            fails.append("案7 status=bogus 应报非法")

        # 案8 负例：空 object_source → 不可解析（不豁免）
        i8, _ = check_carrier(dict(base, carrier="empty", object_source=""), td)
        if not any("对象源不可解析" in x for x in i8):
            fails.append("案8 空 object_source 应报不可解析")

    # 案9（R449 缺陷②判别）：护照损坏 → check 报 ERROR 不可判（fail-closed，非「无载体」WARN）
    with tempfile.TemporaryDirectory() as td9:
        os.makedirs(os.path.join(td9, "archive", "governance"), exist_ok=True)
        Path(os.path.join(td9, "archive", "governance", "carrier-manifest.json")).write_text("{invalid", encoding="utf-8")
        e9, w9, _ = check(td9)
        if not any("损坏" in x for x in e9) or any("无 carriers" in x for x in w9):
            fails.append("案9 护照损坏应报 ERROR 不可判，非 WARN 无载体")

    # 案10（R449 缺陷②判别）：护照不存在 → WARN 不存在（非 ERROR，与损坏区分）
    with tempfile.TemporaryDirectory() as td10:
        e10, w10, _ = check(td10)
        if any("损坏" in x for x in e10) or not any("不存在" in x for x in w10):
            fails.append("案10 护照缺对应报 WARN 不存在，非 ERROR 损坏")

    # 案11（R449 缺陷②判别）：护照正常含 carriers → check 进入载体对账（不提前返回）
    with tempfile.TemporaryDirectory() as td11:
        os.makedirs(os.path.join(td11, "archive", "governance"), exist_ok=True)
        Path(os.path.join(td11, "real.md")).write_text("x", encoding="utf-8")
        man = {"carriers": [{"carrier": "c1", "object_source": "real.md", "owner": "a",
                             "review_interval": 3, "use_signals": ["s"], "retire_policy": "e",
                             "backup_policy": "e", "gate_row": "CL", "status": "registered", "adoption": 1}]}
        Path(os.path.join(td11, "archive", "governance", "carrier-manifest.json")).write_text(
            json.dumps(man, ensure_ascii=False), encoding="utf-8")
        e11, w11, r11 = check(td11)
        if e11 or not any(r.get("carrier") == "c1" for r in r11):
            fails.append("案11 正常护照应进入载体对账")

    if fails:
        return False, "；".join(fails)
    return True, ""


def main(argv):
    ap = argparse.ArgumentParser(description="manifest 驱动载体内核 v1")
    ap.add_argument("--check", action="store_true", help="载体体检（默认）")
    ap.add_argument("--selftest", action="store_true", help="判别力回测")
    ap.add_argument("--json", action="store_true", help="打印全量 JSON")
    ap.add_argument("--root", default=DEFAULT_ROOT, help="状态根")
    a = ap.parse_args(argv)

    if a.selftest:
        ok, msg = selftest()
        print("selftest:", "PASS" if ok else "FAIL", msg)
        return 0 if ok else 1

    errors, warnings, rows = check(a.root)
    if a.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "rows": rows},
                         ensure_ascii=False, indent=1))
        return 0 if not errors else 1

    for r in rows:
        if r.get("carrier") == "__summary__":
            print("[CK]", r["detail"])
        else:
            print("  %-12s → %s | %s" % (r["carrier"], r.get("object_source"),
                                          r.get("detail")))
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print("check: %d errors / %d warnings" % (len(errors), len(warnings)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
