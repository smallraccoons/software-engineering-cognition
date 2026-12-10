#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CAP-SUB(2) 生成器派生：SKILL 压缩态区块由 spec 渲染，禁手改。

为什么必须由生成器出，而不是手写压缩态
--------------------------------------
压缩态本身也是会漂移的：spec 改了、SKILL 里的表没改，于是「判据输入的真源」
和「人读的呈现」分成两份真相，下一次判据与文档对不上时，人只会去改文档
（派生层手改），反馈回流失效。既有命题：**派生文件不得手改，反馈必须回流到
产生它的那一层**。故 SKILL 的 GEN 区块只允许本脚本写，gate 判其漂移即红。

幂等：区块内容归一化（压空白）后比较，二次运行无变化、不写盘。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import json
import re
import sys
from pathlib import Path

BEGIN = "<!-- GEN:gates BEGIN"
END = "<!-- GEN:gates END -->"
HEAD = ("<!-- GEN:gates BEGIN 由 scripts/skill_gen.py 从 archive/.gate-spec.json 渲染；"
        "禁手改，改 spec 后跑 skill_gen.py -->")


def _gs(root):
    try:
        import gate_spec as m
        return m
    except ImportError:
        import importlib.util as iu
        fp = Path(__file__).resolve().parent / "gate_spec.py"
        sp = iu.spec_from_file_location("gate_spec", fp)
        mod = iu.module_from_spec(sp)
        sp.loader.exec_module(mod)
        return mod


def find_block(text):
    """返回 (start, end, body)。start/end 是整行边界，body 含首尾标记行。"""
    i = text.find(BEGIN)
    j = text.find(END)
    if i < 0 or j < 0 or j < i:
        return None, None, None
    si = text.rfind("\n", 0, i) + 1
    ej = text.find("\n", j)
    ej = len(text) if ej < 0 else ej
    return si, ej, text[si:ej]


def render(root):
    spec = _gs(root).load(root)["spec"]
    if not spec:
        return None
    body = _gs(root).render_gates_block(spec)
    return HEAD + "\n" + body + "\n" + END


def _norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def drift(root):
    """供 gate 消费：GEN 区块与 spec 渲染结果是否一致。"""
    root = Path(root)
    want = render(root)
    sp = ENG / "SKILL.md"
    if want is None:
        return {"ok": False, "why": "gate-spec 不可读，渲染源缺失（派生层无从校验）"}
    if not sp.is_file():
        return {"ok": False, "why": "SKILL.md 不可读"}
    text = sp.read_text(encoding="utf-8")
    si, ej, cur = find_block(text)
    if cur is None:
        return {"ok": False, "why": "GEN:gates 区块缺失（渲染目标不存在，生成器无从写回）"}
    if _norm(cur) == _norm(want):
        return {"ok": True, "why": ""}
    a = _norm(cur).split(" | ")
    b = _norm(want).split(" | ")
    diff = ["- " + x for x in a if x not in b][:6] + ["+ " + x for x in b if x not in a][:6]
    return {"ok": False, "why": "GEN 区块与 spec 不一致（派生层手改或 spec 改后未重渲染）",
            "diff": diff}


def apply(root, dry=False):
    root = Path(root)
    want = render(root)
    if want is None:
        return {"ok": False, "why": "gate-spec 不可读"}
    sp = ENG / "SKILL.md"
    text = sp.read_text(encoding="utf-8")
    si, ej, cur = find_block(text)
    if cur is None:
        return {"ok": False, "why": "GEN:gates 区块缺失"}
    if _norm(cur) == _norm(want):
        return {"ok": True, "changed": False, "bytes": 0}
    new = text[:si] + want + text[ej:]
    if not dry:
        sp.write_text(new, encoding="utf-8")
    return {"ok": True, "changed": True,
            "delta": len(want.encode()) - len(cur.encode())}


if __name__ == "__main__":
    ap_ok = "--root" in sys.argv
    root = "."
    for i, a in enumerate(sys.argv):
        if a == "--root" and i + 1 < len(sys.argv):
            root = sys.argv[i + 1]
    dry = "--dry" in sys.argv
    r = drift(root)
    print("drift:", json.dumps(r, ensure_ascii=False))
    if not r["ok"] and not dry:
        print("apply:", json.dumps(apply(root, dry=False), ensure_ascii=False))
    _ = ap_ok
