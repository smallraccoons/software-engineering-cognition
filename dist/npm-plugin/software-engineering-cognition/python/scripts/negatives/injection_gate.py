"""R58 注入侧负例：验证「发言轮次 ≠ 有效认知轮次」三态判据可判红/判绿。

判据量对齐缺陷量：缺陷是「PASS 无增量仍每轮说话」，故判据必须区分
发言轮次(turns)与有效轮次(effective_turns)，且 PASS 无增量时静默。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from hook_adapter import injection_decision  # noqa: E402


def case_old_defect_rejected():
    """旧缺陷复现：26 次发言、0 有效增量、PASS → 必须静默。"""
    level, reason = injection_decision(26, 0, "PASS")
    return level == "silent" and "effective=0" in reason


def case_gap_injects():
    """缺口必注入：gate FAIL 时即使 0 有效增量也必须注入。"""
    level, reason = injection_decision(1, 0, "FAIL")
    return level == "gap" and "FAIL" in reason


def case_delta_injects():
    """真实增量注入：PASS 但有效轮次>0 必须注入。"""
    level, reason = injection_decision(27, 1, "PASS")
    return level == "delta" and "effective=1" in reason


def case_untested_injects():
    """未测状态保守注入（fail-closed on injection，非阻断）。"""
    level, _ = injection_decision(1, 0, "未测")
    return level == "gap"


def case_silent_json_contract():
    """静默路径的 JSON 契约：_out(ctx=None) 不得带 additionalContext。"""
    import json
    import subprocess
    code = (
        "import sys;sys.path.insert(0,r'%s');"
        "import hook_adapter as h;h._out(event='UserPromptSubmit')" % (ROOT / "scripts")
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    try:
        payload = json.loads(r.stdout)
    except Exception:
        return False
    return (payload.get("continue") is True
            and "additionalContext" not in payload
            and "hookSpecificOutput" not in payload)


def case_ctx_template_no_format_crash():
    """集成缺陷回归：ctx 含「合法率>50%」时 % 格式化曾崩溃，改用 .format 须通过。

    用隔离临时 project 避免污染插件真实 hook-state；显式把缓存写 FAIL 保证走注入分支。
    """
    import json
    import subprocess
    import tempfile
    d = tempfile.mkdtemp(prefix="inj-ctx-")
    code = (
        "import sys;sys.path.insert(0,r'%s');"
        "import hook_adapter as h;h._gate_cache_write('FAIL');"
        "h._user_prompt(__import__('pathlib').Path(r'%s'),{'cwd':r'%s'})"
        % (ROOT / "scripts", d, d)
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT),
                       capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
    except Exception:
        return False
    return (r.returncode == 0
            and "additionalContext" in out.get("hookSpecificOutput", {})
            and "每轮" in out["hookSpecificOutput"]["additionalContext"])


def case_silent_refuted_by_fake_effective():
    """反证：把有效轮次误当发言轮次（effective=turns=26）会注入——负例须能抓出。"""
    level, _ = injection_decision(26, 26, "PASS")
    return level == "delta"  # 证明若错用发言轮次，判据会亮，故分离是必要的


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_")]

if __name__ == "__main__":
    passed = 0
    for c in CASES:
        ok = c()
        print("%-38s %s" % (c.__name__, "PASS" if ok else "FAIL"))
        passed += int(ok)
    print("injection_gate %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)
