#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R290 级联自动重扫（rescan）—— 治「改一处→多派生陈旧→人记顺序手扫」的循环。

第一性（R290）：用户问的循环根因不是「判据变了要重扫」（那是设计），而是
**「级联失效 → 手工按顺序重扫」**：改 criteria-index 一处 → 14 个派生件 src_hash 失效
→ 我要凭记忆按依赖顺序逐个 `--write`（顺序错了 self_health 又 stale）→ specimens 又变。

第一性方案：**失效判据已在门禁里可复算（「XX 清单陈旧：src_hash a ≠ 现行 b」），
那就「谁 stale 就重扫谁」迭代到收敛**——依赖拓扑隐含在收敛迭代里，不由人记顺序。
（图不显式建：A 依赖 B 时，只有 B 扫完 A 才不 stale，迭代自然按序。）

机制：
  rescan.py --auto [--round N]
    loop ≤ N 次:
      跑 gate --json（或在进程内调 check 函数）→ 抓「陈旧」类错误 → 映射到脚本
      → 跑该脚本 --write → 再判；无陈旧则停
  映射表 STALE_TO_SCRIPT：按错误文本关键词映射到重扫脚本（可复算、README 化）。

元认知（M-194）：**「级联失效的修复不必人记顺序——失效判据可复算就能迭代收敛」**。
"""
import argparse
import json
import re
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# R291 自动推导（取代 R290 的手写关键词表）：**报「陈旧」文本的脚本 = 要做重扫的脚本**。
# 推导：每条 stale 错误文本取「：」前的短语 → 扫 scripts/*.py 找包含该短语的文件 → 该文件。
# 特例（gate 报的红色形态，源自 negderived）：'红形态清单陈旧' → negderived.py。
# 「SELF_OUTPUTS 漏登记」非派生陈旧（是名单漏）→ 不做重扫（需人工加名单）。
SPECIAL = {"红形态清单陈旧": "negderived.py"}
_PHRASE_RE = re.compile(r"([\"'])((?:(?!\1).)*陈旧(?:(?!\1).)*)\1")


def _script_index(root=None):
    """{短语: 脚本名}：扫 scripts/*.py 的「陈旧」短语→文件（可复算，每次现算）。"""
    root = root or ROOT
    import re as _re
    out = {}
    for p in sorted((Path(root) / "scripts").glob("*.py")):
        if p.name == "rescan.py" or ".bak" in p.name:
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in _re.finditer(_PHRASE_RE, t):
            phrase = m.group(2).split("：")[0].strip()
            if len(phrase) >= 4 and "陈旧" in phrase:
                out.setdefault(phrase, p.name)
    out.update(SPECIAL)
    return out


def map_scripts(errs, root=None):
    """stale 错误文本 → 重扫脚本（自动推导：报该文本的脚本）。"""
    idx = _script_index(root)
    hit = []
    for e in errs:
        if "SELF_OUTPUTS" in e:
            continue
        for phrase, sc in idx.items():
            if phrase and phrase in e[:len(phrase) + 8]:
                hit.append(sc)
                break
    seen, out = set(), []
    for s in hit:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _stale_errors(out_json):
    try:
        d = json.loads(out_json)
    except Exception:
        return []
    errs = []
    for e in d.get("errors") or []:
        s = str(e)
        if "陈旧" in s or "陈旧" in s or "src_hash" in s:
            errs.append(s)
    return errs


def run_gate(timeout=900):
    import paths as _paths
    p = subprocess.run([sys.executable, str(_paths.eng("scripts", "cognition_gate.py")), "--json"],
                       cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return p.returncode, p.stdout or ""


def rescan_once(scripts):
    outs = []
    for s in scripts:
        import paths as _paths2
        p = subprocess.run([sys.executable, str(_paths2.eng("scripts", s)), "--write"],
                           cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600)
        outs.append((s, p.returncode))
    return outs


def auto(max_rounds=4):
    log = []
    for r in range(1, max_rounds + 1):
        rc, out = run_gate()
        errs = _stale_errors(out)
        if not errs:
            log.append({"round": r, "stale": 0})
            break
        scripts = map_scripts(errs)
        if not scripts:
            log.append({"round": r, "stale": len(errs), "unmapped": errs[:3]})
            break
        log.append({"round": r, "stale": len(errs), "rescan": scripts})
        rescan_once(scripts)
    return {"log": log}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--max-rounds", type=int, default=4)
    a = ap.parse_args()
    if a.auto:
        r = auto(a.max_rounds)
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        rc, out = run_gate()
        errs = _stale_errors(out)
        print(json.dumps({"stale": len(errs), "scripts": map_scripts(errs),
                          "errors": errs[:5]}, ensure_ascii=False, indent=1))
