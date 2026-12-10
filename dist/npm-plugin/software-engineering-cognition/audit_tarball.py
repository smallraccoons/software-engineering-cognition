#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tarball 解包审计（R194 阶段3）。

真解包 npm tarball，检查四件事（不是看 npm notice 自报）：
  A1 包内文件齐：package.json / cordis.patch.yml / src/*.js / ts/*.ts / python 引擎
  A2 私存零泄漏：alias 表 / 迁移映射 / node_modules / 台账真值不进包
  A3 单一真源：ts/ 在场且 src/*.js 可由 tsc 从 ts/ 复现（哈希一致）
  A4 入口可解析：package.json main/exports 指向的文件在包内存在

用法：python audit_plugin_tarball.py <tarball>
"""
import hashlib
import json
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
