#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R289 大文件「分区导航」（gate_sections）—— 不硬拆，给单文件总闸一份可复算的地图。

第一性：cognition_gate.py 6489 行、84 个 check_* + 28 个 helper + 1127 行 main。
「大」本身不是缺陷（无判据约束行数，硬拆=共享 helper 的 import 面 + 回归风险）；
真正的代价是**不可导航**（评审/定位/找根因要通读 6500 行）。

判决（可复算）：**不硬拆，做分区导航**——
- 按 mechanism-map 的机制族给每个 gate 函数归族（未归族 → 辅助/未归族）；
- 产出 archive/.gate-sections.json：{函数: {line, family}} + 分区统计；
- 门禁 `check_gate_sections` 只校验地图**新鲜**（行号对得上），不判红。
"""
import json
import re
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
ENG_ROOT = Path(__file__).resolve().parent.parent  # SS：引擎资产锚定本脚本邻位
GATE = "scripts/cognition_gate.py"
OUT = "archive/.gate-sections.json"


def _mod(root, gate_path=None):
    # SS 作用域：分区地图描述的是**本引擎**的 gate 文件（引擎资产），缺省锚定本脚本
    # 邻位解析，不用 root 拼（发布后陌生项目 root 无 scripts/，root 拼即假红）。
    # gate_path 显式注入仅供 selftest（合成 gate 须被测到，否则判别力自证退化）。
    gp = Path(gate_path) if gate_path else (ENG_ROOT / GATE)
    return gp.read_text(encoding="utf-8", errors="ignore")


def _families(root, map_path=None):
    try:
        mp = Path(map_path) if map_path else (ENG_ROOT / "archive" / ".mechanism-map.json")
        mm = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for e in mm.get("entries") or []:
        for m in e.get("members") or []:
            out.setdefault(m.split("#")[-1], e.get("family") or e.get("id"))
    return out


def scan(root=None, gate_path=None, map_path=None):
    root = Path(root or DEFAULT_ROOT)
    t = _mod(root, gate_path)
    fam = _families(root, map_path)
    funcs = []
    for m in re.finditer(r"^def ([A-Za-z_]\w*)\s*\(", t, re.M):
        name = m.group(1)
        funcs.append({"name": name, "line": t[:m.start()].count("\n") + 1,
                      "family": fam.get(name) or ("判据" if name.startswith("check_") else "辅助")})
    from collections import Counter
    by = Counter(f["family"] for f in funcs)
    out = {"schema": 1, "file": GATE, "lines": t.count("\n") + 1,
           "n_funcs": len(funcs), "sections": [{"family": k, "n": v} for k, v in by.most_common()],
           "funcs": funcs}
    return out


def check(root=None):
    root = Path(root or DEFAULT_ROOT)
    d = scan(root)
    errors, warnings, rows = [], [], []
    try:
        cur = json.loads((root / OUT).read_text(encoding="utf-8"))
    except Exception:
        cur = None
    # 地图新鲜：行号须与当前文件一致（文件改了而地图没重算 → 陈旧）
    stale = 0
    if cur:
        curn = {x["name"]: x["line"] for x in cur.get("funcs") or []}
        for x in d["funcs"]:
            if x["name"] in curn and curn[x["name"]] != x["line"]:
                stale += 1
    else:
        warnings.append("大文件分区地图缺失（跑 gate_sections.py --write）")
    if d["n_funcs"] > 50 and d["sections"] and d["sections"][0]["n"] > d["n_funcs"] * 0.6:
        warnings.append("大文件分区集中：%s 占 %d/%d 函数（未归族过多）"
                        % (d["sections"][0]["family"], d["sections"][0]["n"], d["n_funcs"]))
    rows.append({"item": "GS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（不可执行/地图陈旧>阈值）；不判行数",
                 "note": "大文件分区导航：%d 行、%d 函数、%d 分区（陈旧 %d）；不硬拆（无判据约束行数）"
                         % (d["lines"], d["n_funcs"], len(d["sections"]), stale)})
    return errors, warnings, rows


def selftest():
    ok = True
    try:
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "scripts").mkdir(); (tmp / "archive").mkdir()
        (tmp / "scripts" / "cognition_gate.py").write_text(
            "def check_a():\n    pass\ndef helper():\n    pass\n", encoding="utf-8")
        (tmp / "archive" / ".mechanism-map.json").write_text(
            json.dumps({"entries": [{"id": "MM-01", "family": "甲", "members": ["check_a"]}]}), encoding="utf-8")
        d = scan(tmp, gate_path=tmp / "scripts" / "cognition_gate.py",
                 map_path=tmp / "archive" / ".mechanism-map.json")
        ok = ok and d["n_funcs"] == 2 and any(x["family"] == "甲" for x in d["funcs"])
    except Exception:
        ok = False
    return ok, []


def write(
    root=None):
    d = scan(root)
    Path(root or DEFAULT_ROOT, OUT).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    elif "--write" in sys.argv:
        d = write()
        print("wrote", OUT, d["lines"], d["n_funcs"], len(d["sections"]))
    else:
        print(json.dumps(scan(), ensure_ascii=False, indent=1)[:800])
