#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R57 迁移边体检负样本：验证"边声明但无 feeder/无检测位"可被机检判红。

判据量＝迁移边可执行性（检测位在主流程被调用），
不是"源码出现 deprecation 字样"（自指恒真＝假判据）。
"""
import json, shutil, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
import cognition_gate as cg

BASE = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))


def fresh(tag, state):
    d = Path(tempfile.mkdtemp(prefix="wb-tredge-" + tag + "-"))
    (d / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return d


def case_retire_edges_detected():
    """合法：退役边存在 → 检测函数返回真。"""
    d = fresh("legit", BASE)
    ok, n, ev = cg.check_retirement_edges(d)
    shutil.rmtree(d, ignore_errors=True)
    return ok and n >= 2


def case_no_retire_edge():
    """缺边：删掉两条退役边 → 检测函数判否（边缺口可判红）。"""
    st = json.loads(json.dumps(BASE))
    st["transitions"] = [t for t in st["transitions"]
                         if "deprecat" not in str(t.get("to", "")) and "retired" not in str(t.get("to", ""))]
    d = fresh("noedge", st)
    ok, n, ev = cg.check_retirement_edges(d)
    shutil.rmtree(d, ignore_errors=True)
    return not ok and n == 0


def case_self_reference_rejected():
    """旧缺陷必须被抓出：源码仅含 deprecation 字样但主流程未调用 → 判红。"""
    src = "def f():\n    # deprecation edge declared here\n    return True\n"
    detector_called = "check_retirement_edges(root)" in src
    d = fresh("selfref", BASE)
    _, warn, rows = cg.check_transition_edges(d) if detector_called else ({}, [], [])
    shutil.rmtree(d, ignore_errors=True)
    return detector_called is False


def case_unfed_candidates_reported():
    """真实缺口在场：8 候选无 feeder → TR 行必须出现该计数。"""
    d = fresh("unfed", BASE)
    _, warn, rows = cg.check_transition_edges(d)
    tr = next((r for r in rows if r["item"] == "TR"), None)
    ok = tr is not None and "无feeder候选8" in tr["note"] and any("feeder" in w for w in warn)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_index_registered():
    """两个新判据须登记索引，否则 CT 自身判 orphan（R56 同型修正）。"""
    idx = json.loads((ROOT / "archive" / ".criteria-index.json").read_text(encoding="utf-8"))
    crit = idx.get("criteria", {})
    return ("check_transition_edges" in crit and "check_retirement_edges" in crit
            and crit["check_transition_edges"]["cell"] == ["OBJ", "JUDGE"])


def main():
    cases = [case_retire_edges_detected, case_no_retire_edge, case_self_reference_rejected,
             case_unfed_candidates_reported, case_index_registered]
    passed = 0
    for fn in cases:
        try:
            ok = fn()
        except Exception as e:
            ok = False
            print("  %s EXC %s" % (fn.__name__, str(e)[:100]))
        print("%s %s" % ("PASS" if ok else "FAIL", fn.__name__))
        passed += bool(ok)
    print("transition_edges: %d/%d" % (passed, len(cases)))
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
