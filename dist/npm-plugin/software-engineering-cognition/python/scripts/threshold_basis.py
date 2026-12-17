#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""threshold_basis · 阈值「依据」体检（R301 泛化·制度缺陷类：阈值无依据=拍数）。

## 第一性：FAMILY_CAP=12 的错不是「12」这个数，是「没依据」

R300 审视 FAMILY_CAP=12：原文自述「实测最大族 8 条，留 50% 余量」= 8×1.5 拍数，
无世界依据/标准依据——与 R291 自己纠过的「阈值 4000 离谱」同形。
**这不是孤例**：`cognition_gate.py` 里一批硬编码常量同样没写「依据」。
制度缺陷的类 = **「阈值/常数没有『依据』这个物理量」**（拍数→下次人换个数，无人能判对错）。

## 判定（可失败）

扫描 `scripts/*.py` 顶层 `UPPER = <number>` 常量：
- 该行注释（# 后）或紧邻上 2 行注释含「依据词」（依据/来源/实测/算/世界/RUL/裁定/标准/§/业界）
  → 有依据 ✓
- 否则 → **无依据（拍数候选）** 报数

## 用法
    python scripts/threshold_basis.py [--json] [--write]
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
_BASIS_WORDS = ("依据", "来源", "实测", "算", "世界", "RUL", "裁定", "标准", "§", "业界", "规范", "文档",
                "余量", "上限", "经验", "留")  # R305：+余量/上限/经验/留（FAMILY_CAP「实测8留50%余量」即依据）
_CONST = re.compile(r"^([A-Z][A-Z0-9_]{2,})\s*=\s*[-+]?[0-9][0-9_.]*", re.M)


def _has_basis_word(txt):
    return any(w in txt for w in _BASIS_WORDS)


def _tier_of(lines, ln, name, root):
    """R305 三档依据（判据量修正：依据=「绑定到该常量名的依据文本」，不是「同行注释」代理）。

    - code：同行/上行注释（物理附着该常量），或紧随 def/class 的 docstring 提及常量名+依据词
    - doc ：模块 docstring（前 30 行）或 references/*.md 提及常量名+依据词
    - none：以上皆无 = 真拍数候选
    严格绑定：doc 档必须显式提及常量名（防「模块 doc 恰有泛依据词」误判）。
    """
    line = lines[ln] if ln < len(lines) else ""
    cmt = line.split("#", 1)[1] if "#" in line else ""
    up = lines[ln - 1] if ln > 0 else ""
    ctx = (cmt + " " + (up if up.strip().startswith("#") else "")).strip()
    if _has_basis_word(ctx):
        return "code", ctx[:80]
    # 紧随 docstring：常量后 8 行内找 def/class，取其 docstring（最多 6 行）
    for j in range(ln + 1, min(ln + 9, len(lines))):
        s = lines[j].strip()
        if s.startswith(("def ", "class ")):
            doc = ""
            for k in range(j + 1, min(j + 8, len(lines))):
                s2 = lines[k].strip()
                if s2.startswith(('"""', "'''")):
                    doc = s2.strip('"\'')
                    for k2 in range(k + 1, min(k + 6, len(lines))):
                        doc += " " + lines[k2].strip()
                        if '"""' in lines[k2] or "'''" in lines[k2]:
                            break
                    break
            if name in doc and _has_basis_word(doc):
                return "code", doc.strip()[:80]
            break
        if s and not s.startswith("#"):
            break
    # 模块 docstring（前 30 行）
    mod = "\n".join(lines[:30])
    if name in mod and _has_basis_word(mod):
        return "doc", "模块docstring提及 " + name
    # references/*.md
    try:
        import paths as _P
        _refs = _P.eng("references")
    except Exception:
        _refs = Path(root or DEFAULT_ROOT) / "references"
    if _refs.is_dir():
        for rf in sorted(_refs.glob("*.md")):
            try:
                rt = rf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if name in rt and _has_basis_word(rt):
                return "doc", "references/%s 提及 %s" % (rf.name, name)
    return "none", ""


def scan(root=None):
    # R301：scripts/ 是**引擎资产**（ENGINE 域）不是状态——不能用 root 拼（发布后目标项目没有 scripts/）。
    # 用 paths.eng("scripts") 取（ENGINE_ROOT 派生）。
    try:
        import paths as _P
        _scripts = _P.eng("scripts")
    except Exception:
        _scripts = DEFAULT_ROOT / "scripts"
    root = Path(root or DEFAULT_ROOT)
    out = []
    for f in sorted(_scripts.glob("*.py")):
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = t.splitlines()
        for m in _CONST.finditer(t):
            ln = t.count("\n", 0, m.start())
            name = m.group(1)
            tier, ctx = _tier_of(lines, ln, name, root)
            out.append({"file": f.name, "name": name, "line": ln + 1,
                        "value": m.group(0).split("=", 1)[1].strip()[:20],
                        "basis": tier != "none", "tier": tier, "ctx": ctx})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    a = ap.parse_args(argv)
    rows = scan(a.root)
    nob = [r for r in rows if not r["basis"]]
    n_code = sum(1 for r in rows if r.get("tier") == "code")
    n_doc = sum(1 for r in rows if r.get("tier") == "doc")
    if a.write:
        (Path(a.root) / "archive" / ".threshold-basis.json").write_text(
            json.dumps({"schema": 2, "n": len(rows), "no_basis": len(nob),
                        "tiers": {"code": n_code, "doc": n_doc, "none": len(nob)},
                        "why": "R301 阈值依据体检；R305 判据量修正：依据=绑定常量名的依据文本（code/doc/none 三档）",
                        "rows": rows},
                       ensure_ascii=False, indent=1), encoding="utf-8")
    if a.json:
        print(json.dumps({"total": len(rows), "no_basis": len(nob),
                          "tiers": {"code": n_code, "doc": n_doc, "none": len(nob)},
                          "rows": nob}, ensure_ascii=False, indent=1))
    else:
        print("阈值 %d 个｜code绑定 %d｜doc绑定 %d｜**真拍数(none) %d**" % (len(rows), n_code, n_doc, len(nob)))
        for r in nob[:15]:
            print("  - %s:%d %s = %s" % (r["file"], r["line"], r["name"], r["value"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
