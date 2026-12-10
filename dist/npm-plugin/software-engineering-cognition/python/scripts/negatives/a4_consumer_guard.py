#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S1b A4 消费守卫负样本：验证"消费边断/证据断链/穿透 formal"均可判红，
合法消费不误判；且守卫不代判 R301 真伪、不自动升 formal。
"""
import json, shutil, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
import cognition_gate as cg

BASE = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))


def fresh(tag, mutate):
    d = Path(tempfile.mkdtemp(prefix="wb-a4guard-" + tag + "-"))
    s = json.loads(json.dumps(BASE, ensure_ascii=False))
    mutate(s)
    (d / "state.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    nd = d / "scripts" / "negatives"
    nd.mkdir(parents=True)
    for i in range(3):
        (nd / ("case%d.py" % i)).write_text("# stub\n", encoding="utf-8")
    return d


def a4_of(s):
    return next(o for o in s["objects"] if o["id"] == "A4")


def case_no_consumer():
    def m(s):
        a4_of(s)["gate_consumer"] = None
    d = fresh("nocons", m)
    err, warn, rows = cg.check_a4_self_audit(d)
    ok = any("gate_consumer" in e for e in err)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_broken_pointer():
    def m(s):
        for dd in a4_of(s)["decision_diffs"]:
            dd["pointer"] = "archive/no-such-evidence.md#C-1"
    d = fresh("brokenptr", m)
    err, warn, rows = cg.check_a4_self_audit(d)
    ok = any("断链" in e for e in err)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_formal_without_r2():
    def m(s):
        o = a4_of(s)
        o["state"] = "formal_l1"
        o.pop("r2_signoff", None)
    d = fresh("penetrate", m)
    err, warn, rows = cg.check_a4_self_audit(d)
    ok = any("R2" in e for e in err)
    shutil.rmtree(d, ignore_errors=True)
    return ok


def case_legitimate():
    """合法消费：签收前 evaluation（有消费边、无 signoff 不判红）与
    签收后 formal_l1（有 signoff）都必须判绿——判据量是「消费边在场 +
    formal 必有 R2 签收」，不是某个固定 state 字面（R55 签收后 state 升级）。"""
    def good_eval(s):
        o = a4_of(s)
        o["state"] = "evaluation"
        o.pop("r2_signoff", None)
    outcomes = []
    for tag, mutate in (("eval", good_eval), ("formal", lambda s: None)):
        d = fresh("good-" + tag, mutate)
        err, warn, rows = cg.check_a4_self_audit(d)
        outcomes.append(not err and rows and rows[0]["doc"] == "通过"
                        and ("evaluation" in rows[0]["note"]
                             or "formal_l1" in rows[0]["note"]))
        shutil.rmtree(d, ignore_errors=True)
    return all(outcomes)


def case_no_auto_promote():
    """旧缺陷仍被抓出：AUTO→formal 迁移判红。"""
    d = fresh("auto", lambda s: s.setdefault("transitions", []).append(
        {"from": "evaluation", "to": "formal_l1", "judge": "AUTO"}))
    from evolution_signal import check_no_auto_formal
    ok = bool(check_no_auto_formal(d))
    shutil.rmtree(d, ignore_errors=True)
    return ok


CASES = [
    ("消费边断：gate_consumer 清空判红", case_no_consumer),
    ("证据断链：决策差异指针失效判红", case_broken_pointer),
    ("穿透：A4 formal 无 R2 签收判红", case_formal_without_r2),
    ("合法消费：守卫在场且保持 evaluation", case_legitimate),
    ("旧缺陷仍判红：AUTO→formal 迁移", case_no_auto_promote),
]


def main():
    ok = 0
    for name, fn in CASES:
        try:
            passed = fn()
        except Exception as e:
            passed = False
            print("  EXC", type(e).__name__, str(e)[:100])
        print(("  PASS  " if passed else "  FAIL  ") + name)
        ok += int(passed)
    print("A4 消费守卫负样本：%d/%d" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
