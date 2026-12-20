#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dist_snapshot_sync · R362 把 dist 回退快照重建 + 同步做成常规动作。

第一性：发布快照滞后不是「忘了跑」，而是刷新器不在每轮动作链。此脚本：
  1) 调 dist/npm-plugin/software-engineering-cognition/build_plugin.py 从当前源重建 dist；
  2) 若本机存在 r217-isolated 回退安装点（由 DSH_HOME 或 peers.home 推导，不硬编码用户目录），
     把 dist python payload 覆盖同步到该安装点的 @coco_water/dsh-plugin/python。
只处理本地回退快照，**不执行 npm publish / registry / desktop 直连配置改动**。
找不到 profile 时如实 SKIP（新建项目/别的机器），不报错也不冒充已同步。
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import paths as _P  # noqa: E402

BUILD_REL = "dist/npm-plugin/software-engineering-cognition/build_plugin.py"
PAYLOAD_REL = "dist/npm-plugin/software-engineering-cognition/python"


def _dsh_home():
    v = os.environ.get("DSH_HOME")
    if v:
        return Path(v)
    try:
        import peers
        return Path(str(peers.home())) / ".dsh"
    except Exception:
        return None


def sync(dry=False):
    root = Path(str(_P.eng("")))
    build = root / BUILD_REL
    payload = root / PAYLOAD_REL
    out = {"built": False, "profile": None, "synced": False, "files": 0, "note": ""}
    if not build.is_file() or not payload.is_dir():
        out["note"] = "dist 构建器/载荷缺失，未同步（不冒充发布）"
        return out
    if not dry:
        p = subprocess.run([sys.executable, str(build)], cwd=str(root),
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=180)
        out["built"] = p.returncode == 0
        out["build_tail"] = (p.stdout or "").strip().splitlines()[-1:] + (p.stderr or "").strip().splitlines()[-1:]
        if p.returncode != 0:
            out["note"] = "build_plugin 失败，未同步"
            return out
    home = _dsh_home()
    if home is None:
        out["note"] = "无 DSH_HOME/peers.home，无法定位回退安装点 → SKIP"
        return out
    tgt = home / "profiles" / "r217-isolated" / "node_modules" / "@coco_water" / "dsh-plugin" / "python"
    out["profile"] = str(tgt)
    if not tgt.is_dir():
        out["note"] = "本机无 r217-isolated 回退安装点 → SKIP（不冒充已同步）"
        return out
    if dry:
        out["note"] = "dry：将覆盖同步 dist python payload"
        return out
    shutil.copytree(payload, tgt, dirs_exist_ok=True)
    out["synced"] = True
    out["files"] = sum(1 for x in tgt.rglob("*") if x.is_file())
    out["note"] = "dist 已重建并同步本地 r217-isolated 回退快照；未做 npm publish"
    return out


def main():
    ap = __import__("argparse").ArgumentParser(description="dist 回退快照重建同步（本地，不publish）")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = sync(dry=a.dry)
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        print("[DIST-SYNC] built=%s synced=%s files=%s %s" %
              (r["built"], r["synced"], r["files"], r["note"]))
    return 0 if (r["synced"] or not r["profile"] or not Path(r["profile"]).is_dir()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
