#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R34 四类 + R36 三类（JR 归档冷存校验/回滚安全）自反守卫负样本。

每类在临时 skill 副本上注入单一破坏，验证判据确实判红；不动真实目录。
运行：python self_guard.py   全四类判红 → EXIT=0；任一漏判 → EXIT=1
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PY = sys.executable
GATE = ROOT / "scripts" / "cognition_gate.py"
LOOK = ROOT / "scripts" / "archive_lookup.py"
ROTATE = ROOT / "scripts" / "rotate_archive.py"


def run(script, root, extra=None):
    cmd = [PY, str(script), "--root", str(root)]
    if extra:
        cmd += extra
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    return r.returncode, r.stdout + r.stderr


def fresh(name):
    d = Path(tempfile.mkdtemp(prefix="wb-neg-" + name + "-"))
    dst = d / "skill"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("__pycache__", ".rollback"))
    # R50 源已外置：副本还原到迁移前，才能继续自证 R32/R34/R36 历史归档判据（防回退）。
    # 外置后的新判据由 governance_migration.py / review_carrier.py 各自负样本覆盖。
    if (ROOT / "archive" / "governance").exists():
        snaps = sorted((ROOT / "archive" / ".rollback").glob("manual-R50-governance-*"))
        if snaps:
            for b in ("audit-log.md", "growth-ledger.md", "joint-reviews.md"):
                s = snaps[-1] / b
                if s.exists():
                    (dst / "references" / b).write_bytes(s.read_bytes())
        shutil.rmtree(dst / "archive" / "governance", ignore_errors=True)
    return d, dst


def case_leave_out():
    """漏迁：删冷存一个已归档块，温层指针仍在 → P 可解析率应下降。"""
    d, r = fresh("omit")
    cold = r / "archive" / "2026-11-25-日志轮转.md"
    text = cold.read_text(encoding="utf-8")
    m = re.search(r"^##\s*(R\d+)\b", text, re.M)
    if not m:
        return False, "冷存无块"
    nxt = re.search(r"^##\s", text[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    cold.write_text(text[:m.start()] + text[end:], encoding="utf-8")
    code, out = run(LOOK, r, ["--check"])
    red = code != 0 and "歧义或缺失" in out and "0" not in out.split("歧义或缺失")[-1][:2]
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[:2]


def case_byte_loss():
    """丢字节：冷存块内容被截断 → 指针字节不匹配 → 唯一定位失败。"""
    d, r = fresh("bytes")
    cold = r / "archive" / "2026-11-25-日志轮转.md"
    text = cold.read_text(encoding="utf-8")
    m = re.search(r"^##\s*(R\d+)\b", text, re.M)
    if not m:
        return False, "冷存无块"
    cold.write_text(text[:m.end()] + "\n[截断]", encoding="utf-8")
    code, out = run(LOOK, r, ["--check"])
    red = code != 0
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[:2]


def case_unauthorized_delete():
    """越权删除：从温层删 growth-ledger 结构块 → gate 五类检查应判红。"""
    d, r = fresh("delete")
    p = r / "references" / "growth-ledger.md"
    text = p.read_text(encoding="utf-8")
    p.write_text(text.replace("### N 新增", "### X 新增", 1), encoding="utf-8")
    code, out = run(GATE, r)
    red = code != 0 and "五类" in out
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[-3:]


def case_broken_pointer():
    """指针断链：温层指针指向不存在的冷存文件 → 检索器应判红。"""
    d, r = fresh("pointer")
    p = r / "references" / "growth-ledger.md"
    text = p.read_text(encoding="utf-8")
    text2 = re.sub(r"(##\s*(?:JR-\d+|R\d+)（已归档，见 )[^）]+(）)",
                   r"\g<1>NOT-EXIST.md\g<2>", text, count=1)
    if text2 == text:
        return False, "未找到可改指针"
    p.write_text(text2, encoding="utf-8")
    code, out = run(LOOK, r, ["--check"])
    red = code != 0 and "不存在" in out
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[:2]


def _rotated_copy(name):
    """在副本上真正执行一次轮转（JR 摘要机制启用），返回 (tmpdir, root, cold_path)。

    R56：R36 历史夹具假设「迁移前 gate 放行」，而 G31/CT 新硬门禁会让带历史同号
    的基线 EXIT=1，rotate_archive 的兜底复跑据此拒绝执行。这里关闭的是**夹具基线**
    的两个新开关（与本用例要测的 JR 冷存判据正交），不关闭被测判据、不改真实 state。
    """
    d, r = fresh(name)
    sp = r / "state.json"
    try:
        s = json.loads(sp.read_text(encoding="utf-8"))
        s.setdefault("policy", {}).update(
            {"g31_unregistered_hard": False, "ct_taxonomy_hard": False,
             "self_reference_hard": False})
        sp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    code, out = run(r / "scripts" / "rotate_archive.py", r, ["--keep", "5", "--apply"])
    if code != 0 or "轮转提交" not in out:
        shutil.rmtree(d, ignore_errors=True)
        return None, None, "模拟轮转未成功: " + out[-200:]
    cold = r / "archive" / "2026-11-日志轮转.md"
    return d, r, cold


def case_jr_cold_missing():
    """R36 归档 JR 冷存缺失：暖层短指针仍在，gate 须判红（不得假证放行）。"""
    d, r, cold = _rotated_copy("jrcold")
    if d is None:
        return False, cold
    cold.unlink()
    code, out = run(GATE, r)
    red = code != 0 and "归档块冷存校验失败" in out and "冷存文件不存在" in out
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[-2:]


def case_jr_token_stripped():
    """R36 归档 JR 冷存丢三问：指针可解析但原文不完整，gate 须判红。"""
    d, r, cold = _rotated_copy("jrtoken")
    if d is None:
        return False, cold
    text = cold.read_text(encoding="utf-8")
    assert "螺旋三问" in text
    cold.write_text(text.replace("螺旋三问", "螺旋转问", 1), encoding="utf-8")  # 同字节数，只换 token
    code, out = run(GATE, r)
    red = code != 0 and "归档块冷存校验失败" in out and "冷存块缺" in out
    shutil.rmtree(d, ignore_errors=True)
    return red, out.strip().splitlines()[-2:]


def case_rollback_preserves_cold():
    """R36 失败回滚：post-gate 判红时须恢复既有冷存，不得 unlink() 删历史。"""
    d, r = fresh("rollback")
    cold = r / "archive" / "2026-11-25-日志轮转.md"
    before = cold.read_bytes()
    marker = r / "scripts" / ".gate_call_marker"
    gate = r / "scripts" / "cognition_gate.py"
    gate.write_text('''#!/usr/bin/env python3
import sys
from pathlib import Path
p = Path(r"%s")
n = int(p.read_text()) if p.exists() else 0
p.write_text(str(n + 1))
print('{"ok": true}')
sys.exit(0 if n == 0 else 1)
''' % str(marker).replace("\\", "/"), encoding="utf-8")
    code, out = run(r / "scripts" / "rotate_archive.py", r, ["--keep", "5", "--apply"])
    after = cold.read_bytes() if cold.exists() else b""
    red = code == 4 and after == before and len(before) > 0
    shutil.rmtree(d, ignore_errors=True)
    return red, ("回滚退出码 %s / 冷存 %d→%d B" % (code, len(before), len(after)))



def case_fake_a_evidence():
    """R40 假证：rotate-state 标 evidence_valid=false 时 gate 的 A 活性须判 0。"""
    d, r = fresh("fakea")
    st = r / "archive" / ".rotate-state.json"
    data = json.loads(st.read_text(encoding="utf-8")) if st.exists() else {
        "last_apply": "probe", "moved_bytes": 9999, "conserved": True, "gate_after": 0}
    data["evidence_valid"] = False
    st.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    code, out = run(GATE, r, ["--json"])
    try:
        a = json.loads(out)["budget"]["capacity_4d"]["A_active"]
    except Exception:
        a = None
    red = a == 0
    shutil.rmtree(d, ignore_errors=True)
    return red, ("A_active=%s（须 0）" % a)


def main():
    cases = [("漏迁", case_leave_out), ("丢字节", case_byte_loss),
             ("越权删除", case_unauthorized_delete), ("指针断链", case_broken_pointer),
             ("JR冷存缺失", case_jr_cold_missing), ("JR丢三问", case_jr_token_stripped),
             ("回滚保冷存", case_rollback_preserves_cold),
             ("A证据假证", case_fake_a_evidence)]
    results = []
    for name, fn in cases:
        try:
            red, detail = fn()
        except Exception as exc:
            red, detail = False, "异常：" + str(exc)[:100]
        print("%-10s %s  %s" % (name, "判红 PASS" if red else "漏判 FAIL", detail))
        results.append(red)
    print("\n自反守卫 %d/%d 判红。" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
