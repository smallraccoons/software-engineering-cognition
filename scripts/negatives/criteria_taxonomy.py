#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判据分类学体检器负样本（R45）：注入四类抽象缺陷，验证机检确实判红。

正样本（真实目录）预期：orphan=0 stale=0 consumerless=0 cross_layer=0 invalid_cell=0，
self_ref=0（R50 治理外置守恒）、tension=0（R49 作用域正名）。
"""
import os, sys, json, re, shutil, tempfile, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "criteria_taxonomy.py"
PY = sys.executable


def fresh(tag):
    d = Path(tempfile.mkdtemp(prefix="wb-taxonomy-" + tag + "-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".rollback", "__pycache__"))
    # 源已 R50 外置时，副本先还原到迁移前，保证"外置前后"负样本仍可对照。
    if (ROOT / "archive" / "governance").exists():
        snaps = sorted((ROOT / "archive" / ".rollback").glob("manual-R50-governance-*"))
        if snaps:
            for b in ("audit-log.md", "growth-ledger.md", "joint-reviews.md"):
                s = snaps[-1] / b
                if s.exists():
                    (r / "references" / b).write_bytes(s.read_bytes())
        shutil.rmtree(r / "archive" / "governance", ignore_errors=True)
    return d, r


def run(root):
    p = subprocess.run([PY, str(SCRIPT), "--root", str(root), "--json"],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, json.loads(p.stdout) if p.stdout.strip() else {}


def case_orphan_function():
    d, r = fresh("orphan")
    gate = r / "scripts" / "cognition_gate.py"
    gate.write_text(gate.read_text(encoding="utf-8") + "\n\ndef check_undeclared_new_rule(text):\n    return []\n", encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 0 and any(x["name"] == "check_undeclared_new_rule" for x in f["orphan"])


def case_consumerless():
    """S0：登记的判据删掉 gate 调用点仍保留 def → consumerless 判红。"""
    d, r = fresh("consumerless")
    idx_p = r / "archive" / ".criteria-index.json"
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    idx["criteria"]["check_cases"] = {"cell": ["LEDGER", "COVER"], "desc": "注入无消费者判据"}
    idx_p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    gate = r / "scripts" / "cognition_gate.py"
    src = gate.read_text(encoding="utf-8")
    # 把主流程调用点改名，保留 def 定义 → orphan/stale 都不触发，只有 consumerless 抓得住
    src = re.sub(r"(?<!def )\bcheck_cases\s*\(", "_disabled_check_cases(", src)
    gate.write_text(src, encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    hit = any(x["name"] == "check_cases" for x in f.get("consumerless", []))
    no_orphan = not any("check_cases" in str(x) for x in f.get("orphan", []))
    return hit and no_orphan


def case_stale_index():
    d, r = fresh("stale")
    gate = r / "scripts" / "cognition_gate.py"
    src = gate.read_text(encoding="utf-8")
    src = src.replace("def check_cases(", "def _renamed_check_cases(")
    gate.write_text(src, encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 0 and any(x["name"] == "check_cases" for x in f["stale"])


def case_auto_formal():
    d, r = fresh("penetrate")
    sp = r / "state.json"
    s = json.loads(sp.read_text(encoding="utf-8"))
    s["transitions"].append({"from": "evaluation", "to": "formal_l2", "judge": "AUTO",
                             "trigger": "count>=3", "note": "INJECTED violation"})
    sp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 1 and len(f["cross_layer"]) >= 1


def case_invalid_cell():
    d, r = fresh("cell")
    ip = r / "archive" / ".criteria-index.json"
    idx = json.loads(ip.read_text(encoding="utf-8"))
    idx["criteria"]["check_state"]["cell"] = ["NOT_AN_OBJECT", "REFER"]
    ip.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 1 and len(f["invalid_cell"]) >= 1


def case_positive():
    code, f = run(ROOT)
    # R50：tension 已正名、治理账本真实外置守恒 → 两者均应为 0
    return (code == 0 and not f["orphan"] and not f["stale"]
            and not f["cross_layer"] and not f["invalid_cell"]
            and len(f["self_ref"]) == 0 and len(f["tension"]) == 0)


def case_tension_unscoped():
    """R49 新负样本：抹掉 no_auto_promote 的作用域标注 → tension 必须判红。"""
    d, r = fresh("tension")
    sp = r / "state.json"
    s = json.loads(sp.read_text(encoding="utf-8"))
    s["policy"]["no_auto_promote"] = "脚本不代判"  # 去掉 formal 作用域
    sp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 0 and len(f["tension"]) >= 1


def case_selfref_externalized():
    """R49 新负样本：治理账本已守恒外置 → self_ref WARN 应消失（实测驱动）。"""
    d, r = fresh("externalized")
    gov = r / "archive" / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    per = {}
    for b in ("audit-log.md", "growth-ledger.md", "joint-reviews.md"):
        data = (r / "references" / b).read_bytes()
        (gov / b).write_bytes(data)
        per[b] = len(data)
    (gov / ".governance-state.json").write_text(
        json.dumps({"moved_bytes": sum(per.values()), "per_book": per}),
        encoding="utf-8")
    code, f = run(r)
    shutil.rmtree(d, ignore_errors=True)
    return code == 0 and len(f["self_ref"]) == 0


CASES = [
    ("正样本：真实目录（tension正名/self_ref外置守恒）", case_positive),
    ("消费层(S0)：登记判据无 gate 调用点被判红", case_consumerless),
    ("孤儿判据：未登记 check_* 被判红", case_orphan_function),
    ("复述漂移：索引残留已改名函数被判红", case_stale_index),
    ("层越界：AUTO 达 formal 硬判红(EXIT=1)", case_auto_formal),
    ("非法单元：cell 越出 O×R 硬判红(EXIT=1)", case_invalid_cell),
    ("语义张力：抹掉作用域标注被判红(R49)", case_tension_unscoped),
    ("自激根因：治理守恒外置后 WARN 消失(R49)", case_selfref_externalized),
]


def main():
    ok = 0
    for name, fn in CASES:
        try:
            passed = fn()
        except Exception as e:
            passed = False
            print("  EXC", type(e).__name__, str(e)[:120])
        print(("  PASS  " if passed else "  FAIL  ") + name)
        ok += int(passed)
    print("判据分类学负样本：%d/%d" % (ok, len(CASES)))
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
