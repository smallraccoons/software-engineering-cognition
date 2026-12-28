#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tarball 解包审计（R194 阶段3）。

真解包 npm tarball，检查六件事（不是看 npm notice 自报）：
  A1 包内文件齐：package.json / cordis.patch.yml / src/*.js / ts/*.ts / python 引擎
  A2 私存零泄漏：alias 表 / 迁移映射 / node_modules / 台账真值不进包
  A3 单一真源：ts/ 在场且 src/*.js 可由 tsc 从 ts/ 复现（哈希一致）
  A4 入口可解析：package.json main/exports 指向的文件在包内存在
  A5 引导三要素（R498）：推荐命令的用户可见引导须带落点参数（--root/--state）；
     brief 读取器不得打引擎回落（归属纪律）。锚点+窗口判定，fail-closed。
  A6 引擎载荷内部一致（R498）：R498 修复集四标记全有或全无——中间态漂移判红，
     强制显式裁定引擎范围（A 全量/B 中间/C 回退）或补全（build_plugin.py）。

用法：python audit_plugin_tarball.py <tarball>
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(p):
    h = hashlib.sha256()
    with open(str(p), "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()


def audit(tgz):
    tmp = Path(tempfile.mkdtemp(prefix="secpkg_"))
    problems, checks = [], []
    try:
        with __import__("tarfile").open(str(tgz)) as t:
            t.extractall(str(tmp))
        root = tmp / "package"
        files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}

        def has(rel): return rel in files

        # A1 入口与结构齐全
        need = ["package.json", "cordis.patch.yml", "cordis.yml.example",
                "README.md", "src/index.js", "src/bridge.js", "ts/index.ts",
                "ts/bridge.ts", "tsconfig.json", "python/scripts/mcp_server.py",
                "python/.engine-manifest.json"]
        miss = [n for n in need if not has(n)]
        checks.append(("A1 关键文件齐全", not miss, "缺: %s" % ",".join(miss) if miss else "%d 关键件在场" % len(need)))

        # A2 私存零泄漏（继承 pack.py 脱敏契约）
        leaks = [p for p in files if ".project-alias" in p or ".game-migration-map" in p
                 or "node_modules" in p or "governance/growth-ledger" in p
                 or ".bak" in p]
        checks.append(("A2 私存/备份零泄漏", not leaks,
                       "泄漏: %s" % leaks[:3] if leaks else "私存/备份/台账零泄漏"))

        # A3 TS 真源与 JS 投影可复现：用本机 tsc 对解包目录的 ts/ 重编译，
        # 比对 src/bridge.js 哈希。node_modules/.bin/tsc 在 Windows 是 shim
        # （非 exe），故经 node 调 typescript/bin/tsc 本体，跨平台可靠。
        tsc_js = HERE / "node_modules" / "typescript" / "bin" / "tsc"
        topkg = root / "tsconfig.json"
        jsrepro = False
        if tsc_js.exists():
            before = sha(root / "src" / "bridge.js")
            r = subprocess.run(["node", str(tsc_js), "-p", str(topkg)],
                               cwd=str(root), capture_output=True, timeout=120)
            after = sha(root / "src" / "bridge.js")
            jsrepro = (r.returncode == 0 and before == after)
            if not jsrepro:
                print("       (tsc rc=%s %s)" % (r.returncode, (r.stderr or b"")[:120]))
        checks.append(("A3 JS 可由 TS 复现", jsrepro,
                       "tsc 重编译哈希一致" if jsrepro else "tsc 不可用或哈希漂移"))

        # A4 入口可解析
        pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
        main_ok = has(pkg.get("main", "").lstrip("./"))
        checks.append(("A4 package main 可解析", main_ok, "main=%s" % pkg.get("main")))

        # A5 引导三要素（R498 教训：引导吞前置条件/缺落点参数＝同源缺陷，
        #    .126 实测「运行 executive_brief.py --write」裸引导把收据写进引擎根）。
        #    锚点+窗口判定：锚点是跨新旧版本稳定的短语（改锚点＝改判据契约，须人工复核）。
        def _read(rel):
            p = root / rel
            return p.read_text(encoding="utf-8") if p.is_file() else ""

        def _window(txt, anchor, span=220):
            i = txt.find(anchor)
            return txt[i:i + span] if i >= 0 else None

        g_problems = []
        idx_txt = _read("src/index.js")
        # G1 TS 端点面：brief 引导须带 --write --root；readBriefSnapshot 不得调
        #    resolveReceiptPath（brief 归属＝状态根，不打引擎回落——用户裁定）。
        if "--write --root" not in idx_txt:
            g_problems.append("src/index.js: brief 引导缺 --write --root")
        m_brief = re.search(r"function readBriefSnapshot[\s\S]{0,3000}?\n}", idx_txt)
        if not m_brief:
            g_problems.append("src/index.js: readBriefSnapshot 函数体不可抽取（锚点失效，须人工复核）")
        elif "resolveReceiptPath" in m_brief.group(0):
            g_problems.append("src/index.js: readBriefSnapshot 调用 resolveReceiptPath（brief 不应打引擎回落）")
        # G2 mcp_server next 字段：「由用户批准」锚点窗口须含 --root。
        mcp_txt = _read("python/scripts/mcp_server.py")
        w = _window(mcp_txt, "由用户批准")
        if w is None:
            g_problems.append("python/scripts/mcp_server.py: 锚点「由用户批准」缺失（须人工复核）")
        elif "--root" not in w:
            g_problems.append("python/scripts/mcp_server.py: next 引导缺 --root")
        # G3 executive_brief check() 引导：两处锚点窗口须含 --root。
        eb_txt = _read("python/scripts/executive_brief.py")
        for anchor in ("定义方向后运行", "总情简报缺失"):
            w = _window(eb_txt, anchor, 160)
            if w is None:
                g_problems.append("python/scripts/executive_brief.py: 锚点「%s」缺失（须人工复核）" % anchor)
            elif "--root" not in w:
                g_problems.append("python/scripts/executive_brief.py: 「%s」引导缺 --root" % anchor)
        checks.append(("A5 引导三要素（落点参数齐全）", not g_problems,
                       "；".join(g_problems) if g_problems
                       else "引导落点参数齐全（TS/mcp_server/executive_brief）"))

        # A6 引擎载荷内部一致（R498 修复集双条件）：四标记全有或全无。
        #    全无＝R498 前引擎（裁定 C 合法）；全有＝全量同步（裁定 A）；
        #    部分有＝中间态漂移（裁定 B 风险）→ 判红，强制显式裁定或 build_plugin.py 补全。
        markers = (
            ("verdict.state_root", "python/scripts/verdict.py", "state_root"),
            ("mcp_server.state_source_hash", "python/scripts/mcp_server.py", "state_source_hash"),
            ("gate.state_root传递", "python/scripts/cognition_gate.py", "state_root=str(root)"),
            ("brief.写侧nudge", "python/scripts/executive_brief.py", "收据归属＝派生源"),
        )
        present = {name: (marker in _read(rel)) for name, rel, marker in markers}
        n_on = sum(1 for v in present.values() if v)
        a6_ok = n_on in (0, len(markers))
        checks.append(("A6 引擎载荷内部一致（R498 修复集双条件）", a6_ok,
                       ("全 %d 标记一致（%s）" % (len(markers), "全量同步" if n_on else "R498 前引擎"))
                       if a6_ok else
                       "中间态漂移：%d/%d 标记在场（%s）——build_plugin.py 补全或显式裁定引擎范围"
                       % (n_on, len(markers), ",".join(k for k, v in present.items() if v) or "无")))

        ok = True
        for tag, cond, why in checks:
            print("  %s %s — %s" % ("PASS" if cond else "FAIL", tag, why))
            ok = ok and cond
        print("tarball 审计：%s（%d 项）" % ("PASS" if ok else "FAIL", len(checks)))
        return 0 if ok else 1
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("用法: python audit_tarball.py <tarball>")
    sys.exit(audit(Path(sys.argv[1])))
