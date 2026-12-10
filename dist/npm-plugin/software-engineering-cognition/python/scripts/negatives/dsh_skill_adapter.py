"""R59 DSH skill 知识态适配负例：验证产生层不造假、派生件不篡改、边界如实。"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from dsh_skill_adapter import derive, parse_frontmatter  # noqa: E402


def case_derive_body_conserved():
    """派生正文逐字守恒，无手改。"""
    d = Path(tempfile.mkdtemp(prefix="dsh-adapt-"))
    src = d / "src.md"
    src.write_text("---\nname: software-engineering-cognition\ndescription: test\nagent_created: true\n---\n\n# 标题\n正文原文\n", encoding="utf-8")
    dest, _ = derive(src, d / "target")
    sfm, sbody = parse_frontmatter(src.read_text(encoding="utf-8"))
    dfm, dbody = parse_frontmatter(dest.read_text(encoding="utf-8"))
    return sbody.strip() == dbody.strip() and dfm["description"] == sfm["description"]


def case_invalid_name_rejected():
    """源 name 非法 → 拒绝派生，不产出假 skill。"""
    d = Path(tempfile.mkdtemp(prefix="dsh-adapt-"))
    src = d / "src.md"
    src.write_text("---\nname: wrong-name\ndescription: test\n---\n\n# X\n", encoding="utf-8")
    try:
        derive(src, d / "target")
    except ValueError:
        return not (d / "target" / "SKILL.md").exists()
    return False


def case_missing_frontmatter_rejected():
    """源无 frontmatter → 拒绝。"""
    d = Path(tempfile.mkdtemp(prefix="dsh-adapt-"))
    src = d / "src.md"
    src.write_text("# 无frontmatter\n", encoding="utf-8")
    try:
        derive(src, d / "target")
    except ValueError:
        return True
    return False


def case_dsh_policy_keys_added():
    """派生件补 DSH 调用策略键，使模型可调用+用户可召唤。"""
    d = Path(tempfile.mkdtemp(prefix="dsh-adapt-"))
    src = d / "src.md"
    src.write_text("---\nname: software-engineering-cognition\ndescription: t\n---\n\n# X\n", encoding="utf-8")
    dest, _ = derive(src, d / "target")
    fm, _ = parse_frontmatter(dest.read_text(encoding="utf-8"))
    return (fm.get("user-invocable") == "true"
            and fm.get("disable-model-invocation") == "false")


def case_real_artifact_conserved():
    """真实产物：DSH 目标 SKILL.md 正文与权威源逐字一致。"""
    target = Path("D:/pythonWorkSpace/deepseek-harness/.agents/skills/software-engineering-cognition/SKILL.md")
    if not target.exists():
        return False
    _, sbody = parse_frontmatter((ROOT / "SKILL.md").read_text(encoding="utf-8"))
    _, dbody = parse_frontmatter(target.read_text(encoding="utf-8"))
    return sbody.strip() == dbody.strip()


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_")]

if __name__ == "__main__":
    passed = 0
    for c in CASES:
        ok = c()
        print("%-38s %s" % (c.__name__, "PASS" if ok else "FAIL"))
        passed += int(ok)
    print("dsh_skill_adapter %d/%d" % (passed, len(CASES)))
    sys.exit(0 if passed == len(CASES) else 1)
