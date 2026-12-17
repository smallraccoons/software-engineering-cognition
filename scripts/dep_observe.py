#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R290 运行时数据依赖观测（dep_observe）—— 替代「正则抓字面量」的静态近似。

第一性（R290）：`_dep_from_func` 用正则从函数体抓 `archive/*.json` 字面量——动态拼路径
（BASE/"x.json"、% 格式化、getattr）就漏 → 「改了它说没受影响」= 假绿。判据**真正依赖**
什么，唯一可靠的观测量是**它运行时真的 open 了什么**。

机制：用 sys.addaudithook 抓 `open` 事件的路径，直调单个 check 函数，得
「判据 → 实际读取的 archive/* + scripts/*」；与静态正则结果对账：
  - 静态有/运行时无 → 可能是假依赖（正则误报）
  - 运行时无/静态有 → 漏（正是 Q3 要找的）
  - 两者都无 → 该判据不读文件（纯算）
产出 archive/.dep-observe.json；门禁 check_dep_observe 校验（观测级，不判红）。
"""
import json
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
OUT = "archive/.dep-observe.json"


def observe(root, fn_name):
    """直调 cognition_gate.fn_name(root)，用 audit hook 记录它 open 的路径。"""
    root = str(Path(root).resolve())
    recs = []

    def _h(ev, args):
        if ev == "open" and args and isinstance(args[0], str):
            recs.append(args[0])

    sys.addaudithook(_h)
    sys.path.insert(0, str(Path(root) / "scripts"))
    try:
        import cognition_gate as _g
        fn = getattr(_g, fn_name, None)
        if fn is None:
            return {"criterion": fn_name, "error": "no such check"}
        # R291：按签名适配参数——有的 check 收 skill_text/text（不是 root），有的 0 参；
        # 直调传 root 会类型错→异常→reads 空（27 个判据曾观测为空=观测器假设同签名的缺陷）。
        try:
            import inspect as _insp
            p = list(_insp.signature(fn).parameters.values())
            args = []
            for q in p:
                nm = q.name
                if nm == "root" or nm == "project":
                    args.append(Path(root))   # R291：传 Path（有的 check 用 root / "x"）
                elif nm in ("skill_text", "text"):
                    try:
                        args.append((Path(root) / "SKILL.md").read_text(encoding="utf-8", errors="ignore"))
                    except Exception:
                        args.append("")
                elif nm == "fresh":
                    args.append(False)
                elif nm == "warns":
                    args.append(None)
                else:
                    args.append(root if q.default is _insp._empty else q.default)
            fn(*args)
        except Exception:
            pass
    finally:
        try:
            sys.path.remove(str(Path(root) / "scripts"))
        except ValueError:
            pass
    rel = set()
    for r in recs:
        try:
            p = Path(r).resolve()
            relp = p.relative_to(root)
            s = str(relp).replace("\\", "/")
            if s.startswith(("archive/", "references/", "scripts/")) and "__pycache__" not in s:
                rel.add(s)
        except Exception:
            continue
    return {"criterion": fn_name, "reads": sorted(rel)}


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    try:
        try:
            import sys as _s
            _s.path.insert(0, str(Path(__file__).resolve().parent))
            import paths as _paths
            _ip = _paths.eng("archive", ".criteria-index.json")
            idx = json.loads(_ip.read_text(encoding="utf-8"))
        except Exception:
            idx = {}
        names = [k for k in (idx.get("criteria") or {}) if k.startswith("check_")]
    except Exception:
        names = []
    out = []
    for n in sorted(names):
        out.append(observe(root, n))
    return {"schema": 1, "n": len(out), "criteria": out}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--one", default=None)
    a = ap.parse_args()
    if a.one:
        print(json.dumps(observe(DEFAULT_ROOT, a.one), ensure_ascii=False, indent=1))
        return
    d = scan(DEFAULT_ROOT)
    if a.write:
        (DEFAULT_ROOT / OUT).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print("observed", d["n"])


if __name__ == "__main__":
    main()
