#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""install_receipt · 载荷落地与安装回执（R240）。

## 缺陷（为什么需要它）

R239 收口时实测三个宿主，只有一个是"最新"：

    WorkBuddy  ~/.workbuddy/skills/...   524 文件   它就是开发源本身
    opencode   ~/.agents/skills/...      328 文件   手工镜像的旧快照，drift 73
    DSH        <ws>/.agents/skills/...   118 文件   适配器自算闭包，无 archive/

三者的差别不是"谁同步得晚"，而是**根本没有同一种安装动作**：
没有一处留下"我装的是哪个产物"的凭据，于是只能事后逐文件猜，
而"猜"用的还是有第三份定义的闭包规则。

## 第一性

一致性只有一个可判量：

    宿主持有的 artifact_hash == 当前载荷的 artifact_hash

文件数、时间戳、SKILL.md 单文件哈希都只是它的劣质代理（R198 已实测：
单文件哈希相同而知识闭包陈旧）。故本模块只做三件事：

  1. 载荷从 `pack.payload()` 取——**唯一**定义，zip 与安装点同源；
  2. 安装时写回执：`artifact_hash` + 逐文件哈希 + 应用的 transform；
  3. 对账比回执，而不是重新猜"应该有哪些文件"。

## 四态（禁止把"没检"记成"已同步"）

    in-sync  回执产物=当前载荷，且落地文件与回执逐一致
    drifted  落地文件被改 / 缺失（派生层禁手改）
    stale    回执产物≠当前载荷（源已前进，安装点过期）
    absent   无回执（从未按本机制装过，不得计为一致）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack  # noqa: E402

RECEIPT = ".install-receipt.json"
SCHEMA = 1


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def read(target):
    """读回执；不存在或损坏返回 None（损坏不得当空的"已同步"）。"""
    p = Path(target) / RECEIPT
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("artifact_hash") else None


def install(target, mode="mirror", transforms=None, prune=True):
    """把载荷落地到 target 并写回执。transforms: {rel: bytes}。

    只覆盖/删除**载荷登记过的文件**；宿主自长的状态（`.workbuddy/`、
    `archive/governance/`、`state.json` 等）一律不碰——它们是项目自己的记忆，
    不是插件的一部分（同 pack 的 engine/state 判据）。
    """
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    ents = pack.payload()
    ah, _ = pack.artifact_hash(ents)
    transforms = transforms or {}
    written, changed = {}, 0
    for rel, data in ents:
        data = transforms.get(rel, data)
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.is_file() or p.read_bytes() != data:
            p.write_bytes(data)
            changed += 1
        written[rel] = _sha(data)
    pruned = []
    old = read(target)
    if prune and old:
        for rel in sorted(set(old.get("files") or {}) - set(written)):
            p = target / rel
            if p.is_file():
                p.unlink()
                pruned.append(rel)
    rec = {"schema": SCHEMA, "artifact_hash": ah, "files": written,
           "mode": mode, "at": _now(), "source_root": str(pack.ENG),
           "transforms": {k: _sha(v) for k, v in transforms.items()},
           "installer": "install_receipt.py R240"}
    (target / RECEIPT).write_text(
        json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"target": str(target), "mode": mode, "files": len(written),
            "changed": changed, "pruned": pruned, "artifact_hash": ah}


def _extras(target, known):
    """安装点里**不属于载荷**的文件（回执与解释器缓存除外）。

    R245：安装点的声明包络是「载荷 + 回执」（C-212 ③），但四态只比回执内的
    文件，于是杂质从来不可见——实测 opencode 安装点 240 文件（载荷 168）
    仍报 in-sync，其中含 dist zip、`.workbuddy/` 运行态与改造前的旧资产。
    「一致性」与「包络是否干净」是两个量问，拆开报告，不合并成一个状态。
    """
    skip = ("__pycache__", ".git")
    out = []
    for p in target.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(target).as_posix()
        if rel == RECEIPT or rel in known:
            continue
        if any(part in skip for part in p.relative_to(target).parts):
            continue
        out.append(rel)
    return out


def verify(target):
    """返回 {state, artifact_hash, drift[], extras[], note}。四态见模块 docstring。

    `extras` 不改变 state（杂质不是漂移），但必须可见：包里没有的文件被
    写在安装点里，等于让「副本内容」按安装历史分叉。
    """
    target = Path(target)
    old = read(target)
    if old is None:
        return {"state": "absent", "drift": [], "extras": [], "n_extras": 0,
                "envelope": "clean",
                "note": "无回执（从未按本机制安装）"}
    cur, _ = pack.artifact_hash()
    known = set(old.get("files") or {})
    extras = _extras(target, known)
    # R246：包络是**独立量**——「一致」（回执内文件对得上）与「干净」（没有
    # 载荷外文件）必须分开报。此前 extras 只进 note，调用方拿到 in-sync 就
    # 收工，安装点的合法包络（载荷 + 回执）无人裁。现给出可机判字段。
    envelope = "clean" if not extras else "extra"
    ex_note = ("；另含 %d 个非载荷文件（%s%s）" % (
        len(extras), ", ".join(extras[:3]), " …" if len(extras) > 3 else "")
        if extras else "")
    drift = []
    for rel, want in (old.get("files") or {}).items():
        p = target / rel
        if not p.is_file():
            drift.append("缺失 %s" % rel)
        elif _sha(p.read_bytes()) != want:
            drift.append("哈希漂移 %s" % rel)
    if drift:
        return {"state": "drifted", "artifact_hash": old["artifact_hash"],
                "drift": drift, "extras": extras,
                "n_extras": len(extras), "envelope": envelope,
                "note": "落地文件与回执不一致（派生层禁手改）" + ex_note}
    if old["artifact_hash"] != cur:
        return {"state": "stale", "artifact_hash": old["artifact_hash"],
                "current": cur, "drift": [], "extras": extras,
                "n_extras": len(extras), "envelope": envelope,
                "note": "回执产物 %s ≠ 当前载荷 %s（源已前进）"
                        % (old["artifact_hash"][:12], cur[:12]) + ex_note}
    return {"state": "in-sync", "artifact_hash": cur, "drift": [],
            "files": len(known), "extras": extras,
            "n_extras": len(extras), "envelope": envelope,
            "mode": old.get("mode"), "at": old.get("at"),
            "note": "一致" + ex_note}


def selftest():
    """四个可复算用例：新装自洽 / 杂质可见但不改态 / 手改判漂移 / 回执坏判 absent。

    R246：`extras` 从「note 里的一句话」升为可机判字段，就必须有负例——
    没有负例的判据只是「当前这个安装点恰好干净」的观测。
    """
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="receipt_self_"))
    checks = []
    try:
        host = tmp / "host"
        install(host)
        r = verify(host)
        checks.append(("S1 新装 in-sync", r["state"] == "in-sync"))
        checks.append(("S1 包络 clean", r["envelope"] == "clean"
                       and r["n_extras"] == 0))
        (host / "stray.txt").write_text("x", encoding="utf-8")
        r = verify(host)
        checks.append(("S2 杂质可见且不改一致态",
                       r["state"] == "in-sync" and r["envelope"] == "extra"
                       and "stray.txt" in r["extras"]))
        files = sorted((read(host) or {}).get("files") or {})
        victim = host / files[0]
        victim.write_bytes(victim.read_bytes() + b"\n")
        r = verify(host)
        checks.append(("S3 手改 = drifted", r["state"] == "drifted"))
        (host / RECEIPT).write_text("{bad", encoding="utf-8")
        checks.append(("S4 回执损坏 = absent",
                       verify(host)["state"] == "absent"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    n_ok = sum(1 for _, ok in checks if ok)
    print("回执自检：%d/%d" % (n_ok, len(checks)))
    return 0 if n_ok == len(checks) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="载荷落地 / 安装回执对账（R240）")
    ap.add_argument("--target", default="", help="安装点路径")
    ap.add_argument("--mode", default="mirror")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.target:
        ap.error("除 --selftest 外须给 --target")
    if a.verify:
        r = verify(a.target)
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print("%s %s  %s" % (r["state"], a.target, r.get("note") or ""))
            for d in r["drift"][:10]:
                print("  - " + d)
        return 0 if r["state"] == "in-sync" else 1
    r = install(a.target, mode=a.mode)
    print("installed %s files=%d changed=%d pruned=%d artifact=%s"
          % (r["target"], r["files"], r["changed"], len(r["pruned"]),
             r["artifact_hash"][:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
