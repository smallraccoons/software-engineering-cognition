#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""进化信号负样本（R51）：双向自证准入闸门与硬边界的可失败性。

正侧：三类信号检出、带指针、去重、未消费判 1。
负侧：① 形式复述不计（旧缺陷）② AUTO→formal 穿透判 2（旧缺陷）
      ③ 缺 evidence 不升候选 ④ 无信号不误报 ⑤ 载体不入容量域
      ⑥ 失误信号只在判红能力缺席时出现（R51 自证修正的假阳性）
      ⑦ gate 环境错误判 2。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
ROOT = SCRIPTS.parent
PY = sys.executable
MOD = SCRIPTS / "evolution_signal.py"


def run(project, extra=(), apply=False, skill_root=None):
    args = [PY, str(MOD), "--project", str(project), "--json"]
    if skill_root:
        args.extend(["--skill-root", str(skill_root)])
    if apply:
        args.append("--apply")
    args.extend(extra)
    p = subprocess.run(args, capture_output=True, text=True)
    try:
        return p.returncode, json.loads(p.stdout)
    except Exception:
        return p.returncode, {"raw": p.stdout[:300], "err": p.stderr[:300]}


def fixture():
    d = Path(tempfile.mkdtemp(prefix="wb-signal-neg-"))
    r = d / "skill"
    shutil.copytree(ROOT, r, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", ".rollback", "archive", "references"))
    # 复制必要真值（gate 需要 references 与 archive）
    shutil.copytree(ROOT / "references", r / "references")
    # R56 P3 长路径修复：archive 内 .rollback 深嵌套在 Windows MAX_PATH 下 copytree 失败，
    # gate 不消费回滚快照（只读治理真值/判据索引），故排除；不降判据、不删真证据。
    shutil.copytree(ROOT / "archive", r / "archive",
                    ignore=shutil.ignore_patterns(".rollback", "__pycache__"))
    proj = d / "project"
    proj.mkdir()
    (proj / ".workbuddy").mkdir()
    return d, r, proj


def case_real_signals():
    """正样本：真实工作区检出带指针信号，未消费判 1，且准入为真。"""
    proj = Path(r"C:/Users/small/WorkBuddy/spaces/2026_11_25_14-26-30")
    code, out = run(proj)
    ok = (code == 1 and out.get("admitted") and out.get("unconsumed")
          and out.get("signal_count", 0) > 0 and out.get("capacity_domain") == "COLD_ONLY")
    print("N1 真实信号检出/未消费判1/冷域载体 %s (code=%d, n=%d)" %
          ("PASS" if ok else "FAIL", code, out.get("signal_count", -1)))
    return ok


def case_formal_repeat():
    """旧缺陷：形式复述不得二次升候选（R29）。"""
    d, r, proj = fixture()
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        st = {"signals": [{"kind": "conflict", "source": "gate.warn", "evidence": "SAME"}]}
        fake = {"errors": [], "warnings": ["张力 SAME"]}
        ok, reasons = m.admission(
            [{"kind": "conflict", "source": "gate.warn", "evidence": "SAME"}], st, fake)
        good = (not ok and any("形式复述" in x for x in reasons))
        print("N2 形式复述不计（旧缺陷）      %s (%s)" % ("PASS" if good else "FAIL", reasons))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_no_evidence():
    """负样本：信号缺 evidence 指针 → 不升候选。"""
    d, r, proj = fixture()
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig2", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        ok, reasons = m.admission([{"kind": "conflict", "source": "x"}], {},
                                  {"errors": [], "warnings": []})
        good = not ok and any("evidence" in x for x in reasons)
        print("N3 缺 evidence 不升候选        %s (%s)" % ("PASS" if good else "FAIL", reasons))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_auto_formal():
    """旧缺陷：AUTO→formal 穿透必须判红（R41 硬护栏）。"""
    d, r, proj = fixture()
    try:
        sp = r / "state.json"
        st = json.loads(sp.read_text(encoding="utf-8"))
        st["transitions"].append({"from": "candidate", "to": "formal_l1", "judge": "AUTO"})
        sp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig3", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        bad = m.check_no_auto_formal(r)
        good = bool(bad)
        print("N4 AUTO穿透formal判红（旧缺陷）%s (%s)" % ("PASS" if good else "FAIL", bad))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_no_signal():
    """负样本：无信号时不误报（空转防线）。"""
    d, r, proj = fixture()
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig4", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        ok, reasons = m.admission([], {}, {"errors": [], "warnings": []})
        good = not ok and reasons == ["无信号"]
        print("N5 无信号不误报                %s (%s)" % ("PASS" if good else "FAIL", reasons))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_apply_clears():
    """R51 修正：apply 后信号入库，再跑不因非空恒报 1（旧缺陷）。"""
    d, r, proj = fixture()
    try:
        # 用真实 gate 读副本（副本含 references/archive）
        c1, o1 = run(proj)
        if o1.get("environment_error"):
            print("N6 apply后不恒报1              FAIL (gate 环境错误)")
            return False
        c2, o2 = run(proj, apply=True)
        c3, o3 = run(proj)
        good = (c3 == 0 and not o3.get("unconsumed"))
        print("N6 apply后不恒报1              %s (code1=%d code2=%d code3=%d)" %
              ("PASS" if good else "FAIL", c1, c2, c3))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_failure_no_false_positive():
    """R51 自证修正：负样本在场不算失误信号（恒真假阳性）。"""
    d, r, proj = fixture()
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig5", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        sig = m.detect_failure({"errors": [], "warnings": []})
        good = len(sig) == 0
        print("N7 负样本在场不算失误信号      %s (n=%d)" % ("PASS" if good else "FAIL", len(sig)))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


def case_env_error():
    """负样本：gate 环境错误判 2（fail-closed 不伪装）。"""
    d, r, proj = fixture()
    try:
        # 移除 gate 制造环境错误
        (r / "scripts" / "cognition_gate.py").unlink()
        import importlib.util
        spec = importlib.util.spec_from_file_location("esig6", str(MOD))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        code, out, _ = m.evaluate(proj, skill_root=r)
        good = code == 2 and bool(out.get("environment_error"))
        print("N8 gate环境错误判2             %s (code=%d)" % ("PASS" if good else "FAIL", code))
        return good
    finally:
        shutil.rmtree(d, ignore_errors=True)


CASES = [
    ("正样本 真实信号", case_real_signals),
    ("旧缺陷 形式复述", case_formal_repeat),
    ("负样本 缺指针", case_no_evidence),
    ("旧缺陷 AUTO穿透", case_auto_formal),
    ("负样本 无信号", case_no_signal),
    ("旧缺陷 apply恒报", case_apply_clears),
    ("旧缺陷 假阳性", case_failure_no_false_positive),
    ("负样本 环境错误", case_env_error),
]


def main():
    res = []
    for name, fn in CASES:
        try:
            res.append(bool(fn()))
        except Exception as e:
            print("%-32s FAIL (异常 %s)" % (name, str(e)[:80]))
            res.append(False)
    print("结果：%d/%d" % (sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
