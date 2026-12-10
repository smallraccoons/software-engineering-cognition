#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""peers · 同级 skill 探测（R163）。

## 缺陷（实测，非读码）

把整份插件 `cp -r` 到 `/tmp/port_probe/cog` 后跑 self 模式门禁：

    结果：FAIL（1 项缺口）  - 寻址律：2 处按字面形式寻址（…｜../../../../../.workbuddy/skills/bid-tech-proposal/script）

在原位能 PASS，只因为**作者 home 上真有那个 skill**。即：插件的能力长在
作者机器的目录布局上——这不叫插件，叫脚本集合。全仓 8 个文件写死：

    BID = os.path.join(os.path.expanduser('~'), '.workbuddy', 'skills', 'bid-tech-proposal')

## 第一性

peer skill 的"位置"不是一个绝对路径，是**与自身的相对关系**。
同一 skills 根下的同辈，在任何安装位置都保持"同级"这层关系；硬编码 home
只在作者机成立。故：

    peer(name) := 由自身安装位置派生 + 显式注入覆盖 + 宿主根兜底

三态与 sources 同口径：**available / absent / unreadable**。
`absent` 不是缺陷（此宿主没有这个 peer），`unreadable` 是缺陷（有却读不到）。

## 为什么不是"删掉硬编码，改成相对路径字面量"（如 `../../bid-tech-proposal`）

相对字面量只是把"绝对路径"换成"固定层数的相对路径"——换个安装深度就断，
且断得比绝对路径更难发现（报错是"文件不存在"，看不出是寻址错）。
层数就是序号，序号不是身份（AD-1）。本模块用 `Path.parent` 走**真实目录关系**，
层数由文件系统给，不由字符串猜。

## 用法

    import peers
    for p in peers.dirs('bid-tech-proposal', 'scripts'):   # 存在的子目录
        ...
    peers.report(['bid-tech-proposal'])                    # 三态自检，可复核依据
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent

_CACHE = {}


def _name_to_env(name):
    return "COGNITION_PEER_" + name.replace("-", "_").replace(".", "_").upper()


def home():
    """用户家目录——**全仓唯一出口**。

    为什么集中：home 是"探测链最后一环"的位置知识。分散在各文件里各写一句
    `Path.home()`，等于每个文件都自己实现一次探测链，且没有任何一处能回答
    "本插件在多大程度上依赖作者机器的布局"（PORT 判据正是问这个）。
    收敛到本模块后，PORT 可以把 peers.py 作为唯一白名单，
    其余文件出现 home 触达即可判红。
    """
    return Path.home()


def skills_root():
    """宿主 skills 根（`~/.workbuddy/skills`）。同为唯一出口。"""
    return home() / ".workbuddy" / "skills"


def _candidates(name):
    """产出 (path, how) 候选，按可信度降序。

    how 必须是**可复核的位置**而不是"第几个候选"：序号换个布局就变，
    读者无法据此回查（AD-1 寻址律）。
    """
    env = os.environ.get(_name_to_env(name))
    if env:
        yield Path(env).expanduser(), "env:" + _name_to_env(name)
    root_env = os.environ.get("COGNITION_SKILLS_ROOT")
    if root_env:
        yield Path(root_env).expanduser() / name, "env:COGNITION_SKILLS_ROOT"
    # 与自身同辈：这是位置无关的正解——插件搬到哪里，同辈关系跟着搬
    yield SKILL.parent / name, "sibling:" + (SKILL.parent / name).as_posix()
    # 宿主兜底：仅为兼容"插件装在 skills 根、peer 也在 skills 根"的常态布局，
    # 且**只排在自身同辈之后**——同辈优先保证搬动后仍指向搬动后的同辈。
    yield skills_root() / name, "host:" + name


def locate(name):
    """返回 (path|None, how, state)；state ∈ {'available','absent','unreadable'}。"""
    if name in _CACHE:
        return _CACHE[name]
    res = (None, "", "absent")
    tried = []
    for p, how in _candidates(name):
        p = p.resolve() if p.is_absolute() else p
        if not p.is_dir():
            tried.append(how)
            continue
        ok = os.access(str(p), os.R_OK | os.X_OK)
        res = (p, how, "available" if ok else "unreadable")
        break
    if res[0] is None:
        res = (None, "tried:" + ",".join(tried), "absent")
    _CACHE[name] = res
    return res


def root(name):
    """peer 根目录（不可用返回 None）。"""
    return locate(name)[0]


def how(name):
    """可用性依据（可复核位置串）。"""
    return locate(name)[1]


def state(name):
    return locate(name)[2]


def dirs(name, *sub):
    """peer 下存在的子目录（缺则空列表，不抛错——缺源不是异常）。"""
    p = root(name)
    if p is None:
        return []
    out = []
    for s in sub:
        d = p / s
        if d.is_dir():
            out.append(d)
    return out


def add_all(roots, name, *sub):
    """把 peer 下存在的子目录并入一个根列表（调用方最小的改动形态）。"""
    for d in dirs(name, *sub):
        s = str(d)
        if s not in roots:
            roots.append(s)
    return roots


def report(names):
    """每个 peer 的三态 + 依据。分母可见：absent 计入分母、不计入可用。"""
    rows = []
    for n in names:
        p, h, st = locate(n)
        rows.append({"peer": n, "state": st, "how": h,
                     "path": str(p) if p else "",
                     "why": {"available": "", "absent": "此宿主无该 peer（不是缺陷）",
                             "unreadable": "已定位但读不到（是缺陷）"}[st]})
    return rows


def summary(names):
    rows = report(names)
    return {"rows": rows,
            "n_available": sum(1 for r in rows if r["state"] == "available"),
            "n_absent": sum(1 for r in rows if r["state"] == "absent"),
            "n_unreadable": sum(1 for r in rows if r["state"] == "unreadable")}


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="同级 skill 探测（三态）")
    ap.add_argument("names", nargs="*", default=["bid-tech-proposal"])
    args = ap.parse_args()
    print(json.dumps(summary(args.names or ["bid-tech-proposal"]),
                     ensure_ascii=False, indent=1))
