#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LayerOps 负样本（R46）：五类历史缺陷各注入一例，验证统一契约全部判红。

五类投影 → 一处鉴权：
  1 自激写入      L3→L1 台账 append 无 token（治理直写对象层）
  2 A=1 假证      L2→L0 apply 无 evidence（同进程自证）
  3 AUTO 穿透     L2→L3 promote 非签收动词（元规则层代判治理）
  4 未取号写入    L2→L1 alloc 无 token
  5 词表判据      L1→L2 反向升级且动词非签收（实例冒充规则）
正样本：L2→L1 alloc 持有效 token；L2→L0 apply 附存在 evidence；L3→L3 裁定。
"""
import sys, json, tempfile, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import layer_ops as L


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-layerops-" + tag + "-"))
    for rel in ("references", "archive/.claims"):
        (d / rel).mkdir(parents=True, exist_ok=True)
    (d / "references" / "evidence.md").write_text("外部证据落点", encoding="utf-8")
    (d / "archive" / ".claims" / "allocations.jsonl").write_text(
        json.dumps({"event": "alloc", "kind": "round", "num": 46,
                    "token": "valid-token", "domain": "cognition-core"}) + "\n",
        encoding="utf-8")
    return d


def expect_reject(tag, actor, frm, to, verb, payload, **kw):
    d = fresh(tag)
    ok, rec = L.write(actor, frm, to, verb, payload, root=d, strict=False, **kw)
    shutil.rmtree(d, ignore_errors=True)
    return (not ok) and rec.get("status") == "REJECTED"


def case_selfexc():
    return expect_reject("selfexc", "governance", "L3", "L1", "ledger_append",
                         {"line": "## R99 未取号"}, token=None)


def case_false_evidence():
    return expect_reject("evidence", "rotate_archive", "L2", "L0", "apply",
                         {"moved": 1}, evidence=None)


def case_auto_penetrate():
    return expect_reject("penetrate", "gate", "L2", "L3", "promote_formal_auto",
                         {"to": "formal_l2"})


def case_no_take():
    return expect_reject("notake", "writer", "L2", "L1", "alloc",
                         {"num": 99}, token=None)


def case_wordlist():
    return expect_reject("wordlist", "instance", "L1", "L2", "criterion",
                         {"token": "spiral"})


def case_positive():
    d = fresh("positive")
    ok1, r1 = L.write("alloc_round", "L2", "L1", "alloc", {"num": 46},
                      root=d, token="valid-token")
    ok2, r2 = L.write("rotate_archive", "L2", "L0", "apply", {"moved": 36537},
                      root=d, evidence=str(d / "references" / "evidence.md"))
    ok3, r3 = L.write("user", "L3", "L3", "r2_decision", {"decision": "ACCEPT"}, root=d)
    v = L.verify(d)
    shutil.rmtree(d, ignore_errors=True)
    return ok1 and ok2 and ok3 and v["total"] == 3 and v["rejected"] == 0


CASES = [
    ("正样本：三类合法流向放行且留痕", case_positive),
    ("自激写入：L3→L1 无 token 判红", case_selfexc),
    ("A=1 假证：L2→L0 无 evidence 判红", case_false_evidence),
    ("AUTO 穿透：L2→L3 非签收动词判红", case_auto_penetrate),
    ("未取号写入：L2→L1 alloc 无 token 判红", case_no_take),
    ("词表判据：L1→L2 反向升级判红", case_wordlist),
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
    print("LayerOps 五类统一判红：%d/%d" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
