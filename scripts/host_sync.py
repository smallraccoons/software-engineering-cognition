#!/usr/bin/env python3
"""host_sync - 多宿主认知状态统一对账执行器（R198）。

## 缺口（为什么需要它）
R195 设计"唯一真相源 + N 投影 + 哈希守一致"，R197 落地了
声明层（host-capability.json + host_capability.py 探针），但执行层缺失：
  - 改了真相源后，WorkBuddy / opencode / DSH 三处投影不会自动更新；
  - opencode 是原生拷贝，却没有对账器（DSH 至少有 dsh_skill_adapter --verify-only）；
  - 没有"一次验三处"的统一入口，漂移只能人肉发现。
R198 取证：opencode 安装点 149 文件是旧快照，源已 1043 文件，SKILL.md
哈希却同为 c40065a3——只看单文件哈希会把"知识闭包已陈旧"误判为"已同步"。

## 第一性量纲
"认知同步"判的是**知识闭包逐文件哈希 + 引用可解析**，不是 SKILL.md 单文件哈希。
两个量纲严格分开（ plugins 自己的量纲对齐律）：
  - 源侧闭包完整性（--verify-source）：断言源自身可被投影——被引用文件在场、
    入口脚本在场、SKILL.md frontmatter 合法。可在任何副本跑，接进 gate。
  - 宿主对账（--verify-hosts）：断言各安装点与源一致。依赖真机安装点路径，
    只能在真机跑，不进 gate（隔离副本里没有其它宿主）。
三态：in-sync / drifted / absent / unverified；不把"没检"伪装成"已同步"。

## 纪律（复用 plugins 既有件，不重造）
- sha256 / REF_RE / resolve_ref 复用 dsh_skill_adapter，单一真相源。
- 宿主路径不写死（R154）：由 --hosts 显式注入 JSON，或读 .host-capability.json
  的 verify_cmd；无安装点即报 absent，不猜一个像样的绝对路径。
- claim 分流（R197）：passive 宿主比逐文件哈希；adapter 宿主委托其
  --verify-only；auto 宿主即源自身，报 self。

用法：
  python scripts/host_sync.py --verify-source          # 源侧闭包完整性（gate 体检位）
  python scripts/host_sync.py --verify-source --json
  python scripts/host_sync.py --verify-hosts --hosts '<json map>'
      # hosts map: {"opencode":"/abs/path", "deepseek-harness":"/abs/path"}
  python scripts/host_sync.py --selftest                 # 自带负例
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import paths as _paths  # noqa: E402

SOURCE_SKILL = "SKILL.md"
# 入口脚本：闭包里必须有这些，否则投影只是"能看的说明书"（R161 教训）
ENTRY_SCRIPTS = ("cognition_gate", "harvest", "paths", "hook_adapter", "mcp_server")
# 源侧必须存在的 config 真相源（R189/R197）
SOURCE_CONFIGS = (
    "archive/.essence-contract.json",
    "archive/.criteria-index.json",
    "archive/.host-capability.json",
    "archive/governance/growth-ledger.md",
)
REF_RE = re.compile(r"(?:[\w.-]+/)*references/[^\s`\"')），。]+")


def _sha(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _is_external(tok):
    """非引擎知识的引用不判悬空——与 pack 投影排除口径一致。

    两类：
    1. 外部 peer 依赖（bid-tech-proposal/references/*）：别的 skill 的知识；
    2. 台账签收留痕（references/signoffs/*）：project 态、pack 投影时排除，
       隔离副本里必然不在场；它不是「引擎知识闭包」的一部分，判悬空会
       在 PKA 隔离副本误报（R198 实测：pack 排除 signoffs 后 PKA K1 判红）。
    """
    p = tok.split("#")[0]
    if p.startswith("references/signoffs/"):
        return True
    return "/" in p and not p.startswith("references/")


def _resolve_ref(tok, root):
    """复用 dsh 派生器 resolve_ref：裸编号按前缀匹配 references/28-*.md。"""
    try:
        import dsh_skill_adapter as D
        from pathlib import Path
        return D.resolve_ref(tok, Path(root)) is not None
    except Exception:
        # 兜底：字面 + 前缀匹配（不复用失败时仍不误报）
        p = tok.split("#")[0]
        if os.path.isfile(os.path.join(root, *p.split("/"))):
            return True
        m = re.fullmatch(r"references/(\d+)", p)
        if m:
            import glob
            return bool(glob.glob(os.path.join(root, "references", m.group(1) + "-*")))
        return False


def _source_root():
    return str(_paths.ENGINE_ROOT)


def source_closure_audit(root=None):
    """源侧知识闭包完整性。判据：可被投影的知识必须自洽在场。"""
    root = root or _source_root()
    errors, warns, rows = [], [], []
    skill = os.path.join(root, SOURCE_SKILL)
    if not os.path.isfile(skill):
        errors.append("SYNC-SRC：源缺 SKILL.md（无可投影的知识入口）")
        return {"errors": errors, "warns": warns, "rows": rows, "refs": 0}

    text = open(skill, encoding="utf-8", errors="replace").read()
    # 1) frontmatter合法（与 dsh 派生器同口径）
    if not text.startswith("---"):
        errors.append("SYNC-SRC：SKILL.md 无 YAML frontmatter")
    else:
        fm = text.split("---", 2)[1] if text.count("---") >= 2 else ""
        if not re.search(r"^name:\s*\S+", fm, re.M):
            errors.append("SYNC-SRC：frontmatter 缺 name")
        if not re.search(r"^description:\s*\S+", fm, re.M):
            errors.append("SYNC-SRC：frontmatter 缺 description")

    # 2) 引用可解析：SKILL.md 提到的 references/ 文件必须都在
    all_refs = sorted(set(tok.split("#")[0] for tok in REF_RE.findall(text)))
    refs = [r for r in all_refs if not _is_external(r)]  # 外部 peer 依赖不判悬空
    dangling = [r for r in refs if not _resolve_ref(r, root)]
    for r in dangling[:10]:
        errors.append("SYNC-SRC：SKILL.md 引用不可解析 %s" % r)
    if len(dangling) > 10:
        errors.append("SYNC-SRC：另有 %d 处引用不可解析" % (len(dangling) - 10))

    # 3) 入口脚本在场
    for s in ENTRY_SCRIPTS:
        if not os.path.isfile(os.path.join(root, "scripts", s + ".py")):
            errors.append("SYNC-SRC：入口脚本缺失 scripts/%s.py" % s)

    # 4) config 真相源在场
    for c in SOURCE_CONFIGS:
        if not os.path.isfile(os.path.join(root, *c.split("/"))):
            errors.append("SYNC-SRC：config 真相源缺失 %s" % c)

    rows.append({"item": "source-closure", "refs": len(refs),
                 "dangling": len(dangling), "status": "闭合" if not errors else "缺口"})
    return {"errors": errors, "warns": warns, "rows": rows, "refs": len(refs)}


def host_audit(hosts_map, source=None):
    """宿主对账（真机）。hosts_map: name -> abs path（由调用方显式注入）。"""
    source = source or _source_root()
    rows, errors, warns = [], [], []
    cap_path = os.path.join(source, "archive", ".host-capability.json")
    cap = {}
    if os.path.isfile(cap_path):
        cap = json.load(open(cap_path, encoding="utf-8")).get("hosts", {})

    for name, dst in sorted(hosts_map.items()):
        claim = (cap.get(name) or {}).get("claim", "unknown")
        if not dst or not os.path.isdir(dst):
            rows.append({"host": name, "claim": claim, "status": "absent",
                         "note": "安装点不存在或未注入；不猜路径"})
            # R223 fail-closed：声明了宿主却无安装点＝不一致，判红而非 WARN。
            errors.append("SYNC %s：安装点未在场（%s）" % (name, dst or "未注入"))
            continue
        if not os.path.isfile(os.path.join(dst, SOURCE_SKILL)):
            rows.append({"host": name, "claim": claim, "status": "absent",
                         "note": "安装点缺 SKILL.md"})
            errors.append("SYNC %s：安装点缺 SKILL.md" % name)
            continue
        if claim == "auto":
            rows.append({"host": name, "claim": claim, "status": "self",
                         "note": "claim=auto 宿主即真相源，无投影可对账"})
            continue
        if claim == "adapter":
            # 委托 DSH 专用校验器：它懂 frontmatter 派生 + manifest + 源漂移
            rc = _delegate_dsh(dst)
            status = "in-sync" if rc == 0 else ("stale" if rc == 2 else "drifted")
            rows.append({"host": name, "claim": claim, "status": status,
                         "note": "dsh_skill_adapter --verify-only rc=%d" % rc})
            if rc == 2:
                # R223 fail-closed：派生件过期＝源已前进但投影未跟上，判红。
                errors.append("SYNC %s：派生件过期（源已前进），须重新派生" % name)
            elif rc == 1:
                errors.append("SYNC %s：派生件漂移/被手改" % name)
            continue
        # passive / 其它：先看安装回执（R240 唯一载荷定义），再退回闭包比对
        try:
            import install_receipt as _IR
            rv = _IR.verify(dst)
        except Exception as exc:  # noqa: BLE001
            rv = {"state": "absent", "note": "回执读取失败：%s" % str(exc)[:60]}
        if rv.get("state") in ("in-sync", "stale", "drifted"):
            st = rv["state"]
            rows.append({"host": name, "claim": claim, "status": st,
                         "artifact_hash": str(rv.get("artifact_hash"))[:12],
                         "note": rv.get("note") or ""})
            if st == "stale":
                errors.append("SYNC %s：安装点产物陈旧（%s），须重装"
                              % (name, rv.get("note")))
            elif st == "drifted":
                errors.append("SYNC %s：落地文件与回执不一致 %d 处（派生层禁手改）"
                              % (name, len(rv.get("drift") or [])))
                for d in (rv.get("drift") or [])[:6]:
                    warns.append("SYNC %s 漂移：%s" % (name, d))
            continue
        # 无回执的旧副本：只能按闭包比对（兼容期），诚实标注"不是同一产物的证明"
        drift, checked = _compare_closure(source, dst)
        status = "in-sync" if not drift else "drifted"
        rows.append({"host": name, "claim": claim, "status": status,
                     "checked": checked, "drift_n": len(drift),
                     "note": "无安装回执：仅闭包比对，不构成同产物证据"})
        if drift:
            # R223 fail-closed：任一漂移即判红，不以 WARN 蒙混成 PASS。
            errors.append("SYNC %s：知识闭包漂移 %d 处，须重派生" % (name, len(drift)))
        else:
            warns.append("SYNC %s：无安装回执，仅闭包比对判『一致』"
                         "（不等于同一产物，建议跑 install_hosts --apply）" % name)
        for d in drift[:8]:
            warns.append("SYNC %s 漂移：%s" % (name, d))
        if len(drift) > 8:
            warns.append("SYNC %s：另有 %d 处漂移" % (name, len(drift) - 8))
    return {"errors": errors, "warns": warns, "rows": rows,
            "hosts": len(hosts_map)}


def _compare_closure(source, dst):
    """比知识闭包：SKILL.md + references/ 全树 + 入口脚本。逐文件哈希。"""
    drift = []
    pairs = [(SOURCE_SKILL, SOURCE_SKILL)]
    for sub in ("references", "scripts", "archive"):
        sdir = os.path.join(source, sub)
        if os.path.isdir(sdir):
            for dirpath, _, files in os.walk(sdir):
                parts = dirpath.split(os.sep)
                if any(x in parts for x in ("__pycache__", ".git")):
                    continue
                # R223：备份目录整支不进投影——与同步器的 .bak 排除口径对齐。
                # 原判据只跳文件名含 .bak 的文件，漏了路径中的 .bak* 目录
                # （archive/.bak_r160 等），导致已同步宿主仍报 99 处假漂移。
                if any(p.startswith(".bak") for p in parts):
                    continue
                for fn in files:
                    if ".bak" in fn or fn.endswith("~"):
                        continue
                    rel = os.path.relpath(os.path.join(dirpath, fn), source)
                    pairs.append((rel, rel))
    checked = 0
    for srel, drel in pairs:
        sp = os.path.join(source, *srel.split("/"))
        dp = os.path.join(dst, *drel.split("/"))
        if not os.path.isfile(sp):
            continue
        checked += 1
        if not os.path.isfile(dp):
            drift.append("缺失 %s" % drel)
        elif _sha(sp) != _sha(dp):
            drift.append("哈希不同 %s" % drel)
    return drift, checked


def _delegate_dsh(dst):
    script = os.path.join(_source_root(), "scripts", "dsh_skill_adapter.py")
    if not os.path.isfile(script):
        return 1
    import subprocess
    r = subprocess.run([sys.executable, script, "--target", dst, "--verify-only"],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode == 0:
        return 0
    if "STALE" in (r.stdout or ""):
        return 2
    return 1


def selftest():
    """负例必须被抓：引用悬空、入口脚本缺、config 缺。"""
    ok = True

    def expect_bad(root, label):
        nonlocal ok
        r = source_closure_audit(root)
        hit = bool(r["errors"])
        print("  %s：%s" % (label, "抓得住" if hit else "漏检（FAIL）"))
        ok = ok and hit

    import shutil
    import tempfile
    src = _source_root()
    # 正例：现行源闭包闭合
    good = source_closure_audit(src)
    print("  正例 现行源闭包：%s（refs=%d）"
          % ("闭合" if not good["errors"] else "FAIL", good["refs"]))
    ok = ok and not good["errors"]

    tmp = tempfile.mkdtemp(prefix="host_sync_selftest_")
    try:
        shutil.copytree(src, os.path.join(tmp, "cog"),
                        ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
        cog = os.path.join(tmp, "cog")
        # 负例1：删一个被引用文件（取内部引用，前缀匹配到真实文件）
        victim = None
        for tok in sorted(set(REF_RE.findall(open(os.path.join(cog, SOURCE_SKILL),
                                                   encoding="utf-8", errors="replace").read()))):
            if _is_external(tok):
                continue
            try:
                import dsh_skill_adapter as D
                from pathlib import Path
                hit = D.resolve_ref(tok, Path(cog))
                if hit:
                    victim = str(hit)
                    break
            except Exception:
                continue
        if victim and os.path.isfile(victim):
            os.remove(victim)
            expect_bad(cog, "负例1 引用文件被删")
        else:
            print("  负例1 引用文件被删：跳过（无内部可解析引用）")
            ok = ok and False
        # 负例2：删入口脚本（重建干净副本）
        shutil.rmtree(cog)
        shutil.copytree(src, cog,
                        ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
        os.remove(os.path.join(cog, "scripts", ENTRY_SCRIPTS[0] + ".py"))
        expect_bad(cog, "负例2 入口脚本缺失")
        # 负例3：删 config 真相源
        shutil.rmtree(cog)
        shutil.copytree(src, cog,
                        ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
        os.remove(os.path.join(cog, *SOURCE_CONFIGS[2].split("/")))
        expect_bad(cog, "负例3 config 真相源缺失")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest：%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-source", action="store_true")
    ap.add_argument("--verify-hosts", action="store_true")
    ap.add_argument("--hosts", default="", help='宿主安装点 JSON map，如 {"opencode":"/abs/path"}')
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if a.verify_hosts:
        try:
            hm = json.loads(a.hosts) if a.hosts.strip() else {}
        except json.JSONDecodeError as e:
            print("--hosts 不是合法 JSON：%s" % e)
            return 2
        if not hm:
            print("无宿主安装点注入（--hosts 为空）——拒绝以零条目判通过")
            return 2
        r = host_audit(hm)
    else:
        r = source_closure_audit()

    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        for row in r["rows"]:
            print("  %s" % row)
        for w in r["warns"]:
            print("  WARN %s" % w)
        for e in r["errors"]:
            print("  ERR  %s" % e)
        print("对账：%s" % ("FAIL" if r["errors"] else "PASS"))
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
