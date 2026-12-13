#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""install_hosts · 一次载荷，N 处安装（R240）。

## 为什么需要它

R239 实测：三个宿主只有 WorkBuddy 是最新的。原因不是"忘了同步"，而是
**没有同一种安装动作**——WorkBuddy 直接就是开发目录，opencode 靠手工镜像，
DSH 靠适配器自算闭包（而且那份闭包连 `archive/` 都没有）。
每多一个宿主就多一条手写路径，多一处必漂。

## 第一性

安装 = 把 `pack.payload()` 落盘 + 写回执；宿主之间只允许**声明式差异**
（frontmatter 键），差异哈希进回执。于是：

    "哪个宿主最新"  ⇔  ".install-receipt.json#artifact_hash 是否等于当前载荷"

不再靠时间戳、文件数或 SKILL.md 单文件哈希（R198 已证伪：单文件哈希相同
而闭包陈旧）。

## 用法

    python install_hosts.py --hosts '{"opencode":"<abs>","deepseek-harness":"<abs>"}' --apply
    python install_hosts.py --hosts '<同上>' --verify
    python install_hosts.py --hosts '<同上>' --verify --json

模式由 `archive/.host-capability.json#hosts.<name>.load` 决定（不猜）：
    native-skill-dir  → mirror（原样载荷）
    derived-skill-dir → derive（SKILL.md 补调用策略键，其余同载荷）
    目标 == 引擎根     → self（开发源本身，不写、不判）

路径必须显式注入（R154）：本工具向别的目录写文件，猜错路径的代价高于报错。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P          # noqa: E402
import install_receipt as IR  # noqa: E402
import pack                 # noqa: E402

CAP = _P.ENGINE_ROOT / "archive" / ".host-capability.json"
MODES = {"native-skill-dir": "mirror", "derived-skill-dir": "derive"}
# 安装点里由插件管理的顶层目录。之外的（dist/、别的项目目录）一律不碰。
MANAGED_ROOTS = ("scripts", "references", "archive", "inbox")


def clean_state(dst, dry_run=True):
    """迁移用：删掉安装点里**不属于载荷**的文件。

    判据（R246 改写）不是"看着像状态"，而是**两问**：
      1. 它在载荷里吗？在 → 不动（载荷是引擎真值，任何 scope 判断都不得推翻它）。
      2. 它所在目录是**本安装点的状态根**吗？

    第 2 问是 R246 修的口径缺口。旧实现用 `paths.scope_of(rel) == "state"` 决定
    删不删，而 scope_of 是**按路径模式**判归属的：
      · `scripts/.gate-status.json` 这类运行产物在 scripts/ 下 → 被判 engine → 永不删；
      · `scripts/*.bak-*`、`scripts/<项目>/archive/*` 同理；
      · 反过来，`archive/` 下任何东西都判 state，若安装点本身就是状态根，会连用户
        台账一起删。
    同一份文件因此得到「引擎资产 / 状态」两个答案（与 pack.payload 的 9 处冲突
    就是它的实测），而**归属不能靠猜目录名**（AD-1）。

    正确的不变量只有一条：**一个安装点 = 载荷 + 回执**。状态允许存在，但只允许
    存在于**声明的状态根**（`paths.state_root`，回执的 `source_root` 或自身）。
    于是：
      · state_root(dst) == dst        → 本目录就是状态根，无法区分「用户台账」与
        「运行残渣」，一律保留（宁可留脏，不可误删）。
      · state_root(dst) != dst        → 本目录只是安装点，载荷外的一律是带过来的
        作者私有物，删之（隐私边界，不是整理癖）。
    """
    dst = Path(dst)
    pay = {rel for rel, _ in pack.payload()}
    sr, _basis = _P.state_root(dst)
    is_state_root = sr.resolve() == dst.resolve()
    victims = []
    for root, dirnames, filenames in os.walk(dst):
        dirnames[:] = [d for d in dirnames
                       if d not in ("__pycache__", ".git", ".workbuddy")]
        for fn in filenames:
            rel = Path(os.path.relpath(os.path.join(root, fn), dst)).as_posix()
            if rel in pay or rel.split("/")[0] not in MANAGED_ROOTS:
                continue
            if is_state_root:
                continue
            victims.append(rel)
    if not dry_run:
        for rel in victims:
            try:
                (dst / rel).unlink()
            except OSError:
                pass
    return victims


def host_mode(name):
    """从宿主能力声明读安装模式；未声明时按 mirror（不猜派生差异）。"""
    try:
        d = json.loads(CAP.read_text(encoding="utf-8"))
        load = ((d.get("hosts") or {}).get(name) or {}).get("load")
    except (OSError, ValueError):
        load = None
    return MODES.get(load, "mirror")


def _derive_transform():
    """DSH 侧唯一的宿主差异：SKILL.md 补调用策略键。"""
    import dsh_skill_adapter as D
    text = (_P.ENGINE_ROOT / "SKILL.md").read_text(encoding="utf-8")
    out, _, _ = D._skill_text(text)
    return {"SKILL.md": out.encode("utf-8")}


def apply(hosts, prune_state=False, dry_run=False):
    rows = []
    for name, dst in sorted(hosts.items()):
        dst = Path(dst)
        if dst.resolve() == _P.ENGINE_ROOT.resolve():
            rows.append({"host": name, "mode": "source", "state": "self",
                         "note": "目标即引擎根（开发源），不写"})
            continue
        leftovers = []
        if prune_state:
            leftovers = clean_state(dst, dry_run=dry_run)
        mode = host_mode(name)
        tr = _derive_transform() if mode == "derive" else {}
        if dry_run:
            rows.append({"host": name, "mode": mode, "state": "dry-run",
                         "prune_state": leftovers})
            continue
        r = IR.install(dst, mode=mode, transforms=tr)
        rows.append({"host": name, "mode": mode, "state": "installed",
                     "files": r["files"], "changed": r["changed"],
                     "pruned": r["pruned"], "pruned_state": leftovers,
                     "artifact": r["artifact_hash"][:12]})
    return rows, []


def verify(hosts):
    rows, errs = [], []
    for name, dst in sorted(hosts.items()):
        dst = Path(dst)
        if dst.resolve() == _P.ENGINE_ROOT.resolve():
            rows.append({"host": name, "mode": "source", "state": "self",
                         "note": "目标即引擎根（开发源）"})
            continue
        r = IR.verify(dst)
        rows.append({"host": name, "mode": r.get("mode") or host_mode(name),
                     "state": r["state"],
                     "artifact": str(r.get("artifact_hash") or "")[:12],
                     "envelope": r.get("envelope"),
                     "n_extras": r.get("n_extras") or 0,
                     "extras": r.get("extras") or [],
                     "note": r.get("note") or ""})
        if r["state"] != "in-sync":
            errs.append("%s：%s（%s）" % (name, r["state"], r.get("note") or ""))
            for d in (r.get("drift") or [])[:5]:
                errs.append("  - " + d)
        # R246：包络是安装器的责任，故由安装器 fail-closed。此前 extras 只在
        # note 里出现、rc 仍为 0——「可见」不等于「可判」，安装点照旧带杂质上岸。
        if r.get("extras"):
            errs.append("%s：包络不干净，含 %d 个非载荷文件（%s%s）"
                        % (name, len(r["extras"]), ", ".join(r["extras"][:5]),
                           " …" if len(r["extras"]) > 5 else ""))
    return rows, errs


def selftest():
    """三例：非载荷残渣删 / 载荷不删 / 状态根自身不删。

    R246：`clean_state` 从「看目录名猜归属」改为「安装点 = 载荷 + 回执」，
    这条改写必须带负例——否则"删得对"只是"这台机器恰好没有台账"的观测。
    """
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="hosts_self_"))
    checks = []
    try:
        host = tmp / "host"
        IR.install(host)
        (host / "scripts" / "__residue__.json").write_text("{}", encoding="utf-8")
        (host / "notes").mkdir()
        (host / "notes" / "top.txt").write_text("x", encoding="utf-8")
        dry = clean_state(host, dry_run=True)
        checks.append(("S1 dry-run 只报不删",
                       "scripts/__residue__.json" in dry
                       and (host / "scripts" / "__residue__.json").is_file()))
        v = clean_state(host, dry_run=False)
        checks.append(("S2 非载荷残渣被删",
                       "scripts/__residue__.json" in v
                       and not (host / "scripts" / "__residue__.json").exists()))
        checks.append(("S3 载荷文件不动",
                       (host / "scripts" / "paths.py").is_file()
                       and "scripts/paths.py" not in v))
        checks.append(("S4 managed roots 之外不碰",
                       (host / "notes" / "top.txt").is_file()))
        # 状态根自身：无回执 ⇒ state_root(dst)==dst，一律保留（宁可留脏不可误删）
        own = tmp / "own"
        (own / "scripts").mkdir(parents=True)
        (own / "scripts" / "paths.py").write_text("#", encoding="utf-8")
        (own / "scripts" / "private.json").write_text("{}", encoding="utf-8")
        v2 = clean_state(own, dry_run=False)
        checks.append(("S5 状态根自身不删", v2 == []
                       and (own / "scripts" / "private.json").is_file()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    n_ok = sum(1 for _, ok in checks if ok)
    print("安装器自检：%d/%d" % (n_ok, len(checks)))
    return 0 if n_ok == len(checks) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="一次载荷，N 处安装（R240）")
    ap.add_argument("--hosts", default="",
                    help='JSON 映射 {"host":"<abs path>"}；路径必须显式注入')
    ap.add_argument("--hosts-file", default="",
                    help="从 JSON 文件读宿主映射（Windows 传引号易被 shell 吞掉）")
    ap.add_argument("--apply", action="store_true", help="执行安装")
    ap.add_argument("--verify", action="store_true", help="只对账")
    ap.add_argument("--prune-state", action="store_true",
                    help="迁移：删除安装点里非载荷文件（判据：不在 pack.payload 且"
                         "安装点不是状态根）")
    ap.add_argument("--dry-run", action="store_true", help="只列出将发生什么")
    ap.add_argument("--selftest", action="store_true", help="删/留三例自检")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.hosts_file:
        try:
            hosts = json.loads(Path(a.hosts_file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            ap.error("--hosts-file 读取失败：%s" % exc)
    elif a.hosts:
        try:
            hosts = json.loads(a.hosts)
        except ValueError as exc:
            ap.error("--hosts 不是合法 JSON：%s（Windows 建议改用 --hosts-file）" % exc)
    else:
        ap.error("须给 --hosts 或 --hosts-file")
    # `_` 前缀是注释键（如 `_note`），不是宿主名——否则会照注释文本建目录。
    hosts = {k: v for k, v in hosts.items() if not str(k).startswith("_")}
    if not isinstance(hosts, dict) or not hosts:
        ap.error("--hosts 必须是非空 JSON 对象")
    if not a.apply and not a.verify:
        ap.error("须显式给 --apply 或 --verify（不默认写盘）")
    if a.apply:
        rows, errs = apply(hosts, prune_state=a.prune_state, dry_run=a.dry_run)
    else:
        rows, errs = verify(hosts)
    cur, _ = pack.artifact_hash()
    if a.json:
        print(json.dumps({"command": "apply" if a.apply else "verify",
                          "artifact_hash": cur, "rows": rows,
                          "errors": errs}, ensure_ascii=False, indent=1))
    else:
        print("当前载荷 artifact=%s（%d 文件）" % (cur[:12], len(pack.payload())))
        for r in rows:
            print("  %-18s %-8s %-10s %s" % (r["host"], r["mode"], r["state"],
                                             r.get("note") or ""))
            for rel in (r.get("prune_state") or [])[:12]:
                print("      - prune state: %s" % rel)
            if len(r.get("prune_state") or []) > 12:
                print("      - … 另有 %d 件" % (len(r["prune_state"]) - 12))
            ex = r.get("extras") or []
            if ex:
                print("      - 非载荷 %d 件：%s%s" % (
                    len(ex), ", ".join(ex[:5]), " …" if len(ex) > 5 else ""))
        for e in errs:
            print("  ! " + e)
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
