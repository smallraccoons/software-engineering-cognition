#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R41 自动晋级守卫负样本：验证 cognition_gate 能拦住四类缺陷。

缺陷量＝「不满足条件却自动晋级 or 穿透 formal or 缺签收」；
判据量＝check_state 的 errors/warnings。四判据维度对齐（M1）。

运行：python auto_promote.py   全四类判红 → EXIT=0；任一漏判 → EXIT=1
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cognition_gate as cg  # noqa: E402

DIFFS3 = [
    {"type": "拦下缺陷", "evidence": "负样本判红", "pointer": "scripts/negatives/auto_promote.py#case_x"},
    {"type": "修正判据", "evidence": "覆盖率1.0", "pointer": "scripts/manual_criteria.py#coverage"},
    {"type": "改写判据", "evidence": "守恒等式成立", "pointer": "scripts/rotate_archive.py#verify"},
]


def base_state():
    return {
        "schema": "cognition-state-v1",
        "states": {"candidate": "c", "evaluation": "e", "formal_l1": "f", "formal_l2": "f2"},
        "transitions": [],
        "objects": [{
            "id": "X-TEST", "state": "evaluation", "count": "3/3",
            "authority_ref": "references/growth-ledger.md",
            "gate_consumer": "budget.headroom", "decision_diffs": DIFFS3,
            # evaluation 态结构完整性（gate 既有约束）；转正仍须实测 R301，此处仅占位
            "r301": {"stage1": "PENDING", "stage2": "PENDING", "stage3": "PENDING"},
            "auto_promotion": {"judge": "AUTO", "promoted_to": "evaluation"},
        }],
        "policy": {"auto_promotion_R41": {"applies_to": "candidate→evaluation ONLY"}},
    }


def fresh(name, state, with_signoff=True):
    d = Path(tempfile.mkdtemp(prefix="wb-auto-" + name + "-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(".rollback", "__pycache__"))
    (r / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    signoff = r / "references" / "signoffs" / "AUTO-自动晋级签收台账.md"
    signoff.write_text("| X-TEST | R41 | evaluation | ... | 人工 | 2026-11-25 | 已签收 |\n"
                       if with_signoff else "# 空台账\n", encoding="utf-8")
    return d, r


def check(r):
    e, w, _ = cg.check_state(r)
    return e, w


def case_penetrate_formal():
    """缺陷1：AUTO 穿透到 formal → 必须判红。"""
    s = base_state()
    s["objects"][0]["state"] = "formal_l1"
    s["objects"][0]["auto_promotion"]["promoted_to"] = "formal_l1"
    d, r = fresh("formal", s)
    e, _ = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return any("穿透到 formal" in x for x in e)


def case_under_three_rounds():
    """缺陷2：未满三轮却自动晋级 → 必须判红。"""
    s = base_state()
    s["objects"][0]["count"] = "2/3"
    d, r = fresh("rounds", s)
    e, _ = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return any("<3" in x and "三轮" not in x or "未满三轮" in x for x in e)


def case_no_mechanism():
    """缺陷3：无 gate_consumer（机制不满足）却自动晋级 → 必须判红。"""
    s = base_state()
    s["objects"][0]["gate_consumer"] = None
    d, r = fresh("mech", s)
    e, _ = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return any("无 gate_consumer" in x for x in e)


def case_insufficient_diffs():
    """缺陷4：决策差异不足三条 → 必须判红。"""
    s = base_state()
    s["objects"][0]["decision_diffs"] = DIFFS3[:2]
    d, r = fresh("diffs", s)
    e, _ = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return any("<3 条" in x for x in e)


def case_missing_signoff():
    """缺陷5：缺签收标注 → 必须 WARN（签收属 MANUAL，不硬判红）。"""
    s = base_state()
    d, r = fresh("signoff", s, with_signoff=False)
    _, w = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return any("签收标注" in x for x in w)


def case_valid_pass():
    """正样本：四条件齐 + 已签收 → 无 error、无签收 WARN。"""
    s = base_state()
    d, r = fresh("valid", s)
    e, w = check(r)
    shutil.rmtree(d, ignore_errors=True)
    return not e and not any("签收标注" in x for x in w)


def main():
    cases = [
        ("AUTO穿透formal", case_penetrate_formal),
        ("未满三轮", case_under_three_rounds),
        ("机制不满足", case_no_mechanism),
        ("差异不足3条", case_insufficient_diffs),
        ("缺签收WARN", case_missing_signoff),
        ("四条件齐放行", case_valid_pass),
    ]
    results = []
    for name, fn in cases:
        try:
            ok = bool(fn())
        except Exception as exc:
            ok = False
            name += "（异常 %s）" % str(exc)[:40]
        print("%-16s %s" % (name, "判红/符合 PASS" if ok else "漏判 FAIL"))
        results.append(ok)
    print("\n自动晋级守卫 %d/%d 判红。" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
