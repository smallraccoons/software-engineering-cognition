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
    target.mkdir(parents=True, exist_ok=True)
    # R249：不再 shutil.rmtree 整棵 python/。整目录删除既触发批量删除保护，
    # 也让"构建"变成不可逆动作；发布物只需要与当前载荷逐文件收敛：
    # 载荷覆盖写，载荷外的历史文件逐个剔除（数量与清单都可见）。
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        kept = set()
        for entry in names:
            if not entry.startswith("cognition/"):
                continue
            rel = entry[len("cognition/"):]
            if not rel:
                continue
            kept.add(rel)
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, io.open(str(dest), "wb") as out:
                shutil.copyfileobj(src, out)
    for p in sorted(target.rglob("*")):
        if p.is_file() and p.name != ".engine-manifest.json" \
                and p.relative_to(target).as_posix() not in kept:
            p.unlink()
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
    """校验 python/ 是否等于**当前源包**，而不只是等于上次 manifest。

    R249：旧实现只把 python/ 与自身 manifest 对账，于是 12-11 的旧引擎副本
    在 12-13 仍报 check PASS——内部自洽但外部过期。发布物的"新鲜度"必须
    由当前 pack.payload() 逐文件定，不能由上次构建留下的清单自证。
    """
    if not MANIFEST.exists():
        print("check FAIL: 缺 %s（先跑 build）" % MANIFEST)
        return 1
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected = {}
    for rel, data in _PACK.payload():
        expected[rel] = hashlib.sha256(data).hexdigest()
    want_name = "cognition-plugin-%s.zip" % _PACK._version()
    problems = []
    if man.get("source_package") != want_name:
        problems.append("源包过期: manifest=%s，当前=%s"
                        % (man.get("source_package"), want_name))
    if man.get("pack_files") != len(expected):
        problems.append("载荷数不符: manifest=%s，当前=%s"
                        % (man.get("pack_files"), len(expected)))
    actual = {}
    for p in sorted((HERE / "python").rglob("*")):
        if p.is_file() and p.name != ".engine-manifest.json":
            actual[p.relative_to(HERE / "python").as_posix()] = _sha(p)
    for rel, want in expected.items():
        if rel not in actual:
            problems.append("缺失: %s" % rel)
        elif actual[rel] != want:
            problems.append("哈希漂移: %s" % rel)
    for rel in sorted(set(actual) - set(expected)):
        problems.append("多余文件: %s" % rel)
    # 私存不可泄漏（继承 pack.py 的脱敏契约）
    for bad in (".project-alias.json", ".game-migration-map.json"):
        if (HERE / "python" / "archive" / bad).exists():
            problems.append("私存泄漏: %s" % bad)
    if problems:
        print("check FAIL (%d)" % len(problems))
        for x in problems[:12]:
            print("  - " + x)
        return 1
    print("check PASS: %d 文件与当前源包逐字节一致（%s），私存零泄漏"
          % (len(expected), want_name))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    return check() if a.check else build()


if __name__ == "__main__":
    sys.exit(main())
