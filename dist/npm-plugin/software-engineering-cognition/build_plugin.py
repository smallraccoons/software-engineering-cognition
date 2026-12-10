#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 npm plugin 的 python/ 引擎子目录（R194）。

## 为什么不重造文件清单

pack.py 已经有成熟引擎清单 ENGINE_FILES + 脱敏投影（私存 alias / 迁移表不进包）。
npm plugin 的 Python 物理基底必须复用它，否则就犯了 R162「规则推导归属被证伪」
与 R174「把作者私存一起发出去」两个已修过的错。本脚本只做一件事：
    调 pack.build() → 解包 cognition/ → 落到本包的 python/
清单、脱敏、投影全部继承 pack.py，零重复定义。

## 用法
    python build_plugin.py            # 构建（覆盖 python/）
    python build_plugin.py --check    # 只校验：python/ 是否在场且与源包一致
"""
import argparse
import hashlib
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENG = HERE.parents[2]          # .../software-engineering-cognition（引擎根）
sys.path.insert(0, str(ENG / "scripts"))
import pack as _PACK  # noqa: E402

MANIFEST = HERE / "python" / ".engine-manifest.json"


def _sha(p):
    h = hashlib.sha256()
    with io.open(str(p), "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build():
    zp, n, size, skipped, proj = _PACK.build(out_dir=str(HERE / "_build"))
    target = HERE / "python"
    if target.exists():
        shutil.rmtree(str(target))
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        for entry in names:
            if not entry.startswith("cognition/"):
                continue
            rel = entry[len("cognition/"):]
            if not rel:
                continue
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, io.open(str(dest), "wb") as out:
                shutil.copyfileobj(src, out)
    files = {}
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.name != ".engine-manifest.json":
            files[p.relative_to(target).as_posix()] = _sha(p)
    man = {
        "schema": "npm-plugin-engine/v1",
        "source_package": zp.name,
        "pack_files": n,
        "pack_bytes": size,
        "projections": proj,
        "skipped_state": skipped,
        "files": files,
    }
    MANIFEST.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print("构建完成：%d 文件，源包 %s，跳过状态 %d 项" % (len(files), zp.name, len(skipped)))
    return 0


def check():
    if not MANIFEST.exists():
        print("check FAIL: 缺 %s（先跑 build）" % MANIFEST)
        return 1
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    problems = []
    for rel, want in man.get("files", {}).items():
        p = HERE / "python" / rel
        if not p.exists():
            problems.append("缺失: %s" % rel)
        elif _sha(p) != want:
            problems.append("哈希漂移: %s" % rel)
    # 私存不可泄漏（继承 pack.py 的脱敏契约）
    for bad in (".project-alias.json", ".game-migration-map.json"):
        if (HERE / "python" / "archive" / bad).exists():
            problems.append("私存泄漏: %s" % bad)
    if problems:
        print("check FAIL (%d)" % len(problems))
        for x in problems[:10]:
            print("  - " + x)
        return 1
    print("check PASS: %d 文件哈希一致，私存零泄漏" % len(man.get("files", {})))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    return check() if a.check else build()


if __name__ == "__main__":
    sys.exit(main())
