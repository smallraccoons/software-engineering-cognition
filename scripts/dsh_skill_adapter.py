#!/usr/bin/env python
"""DSH skill 知识态适配产生层（R60）。

职责：把本插件（权威源）派生为 deepseek-harness 的**完整** skill 目录包。
R60 修正：R59 只派生 SKILL.md，导致 SKILL.md 里 24 处 `references/...` 调用契约在目标端
          全部悬空——技能被调用时读不到任何引用文件，等于空转。根因不是漏拷文件，而是
          适配器把「知识态」误定义为「单个 SKILL.md」。现在派生**知识闭包**：
            SKILL.md + references/ 全树 + SKILL.md 引用脚本的 import 闭包
          并写 `.dsh-sync.json`（逐文件 sha256），使「源改了但没重新派生」可机器判定。

DSH 规范（docs/subsystems/skills.zh.md §本地提供方）：
  - kebab-case 目录 <name>/SKILL.md
  - YAML frontmatter 必须有 name + description
  - 调用策略键 user-invocable / disable-model-invocation（boolean）
知识态边界：只搬运知识与只读脚本闭包；不写 Cordis 插件代码、不注册事件、不自动行动。

用法：
  python dsh_skill_adapter.py                 # 派生（覆盖目标，按 manifest 清理陈旧件）
  python dsh_skill_adapter.py --verify-only   # 只校验：frontmatter + 引用可解析 + 哈希无漂移
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_SOURCE = Path(__file__).resolve().parents[1] / "SKILL.md"


def _default_target():
    """同步目标的解析（R154）：不把宿主位置写成字面量。

    原实现是 `Path("D:/pythonWorkSpace/deepseek-harness/.agents/skills/...")`——
    指向另一台机器布局里的一个具体目录。缺陷量不是"路径写错了"，而是：
    这个工具**向另一个项目写文件**，一旦猜错就把文件写到用户盘的无关目录，
    而且猜错不会报错（Path 不校验存在性时）。
    故解析顺序为「显式注入 > 兄弟布局 > **无默认**」，无默认是刻意的：
    没有一个可推的关系时，宁可让命令行报"必须指定 --target"，也不猜一个像样的绝对路径。
    """
    for var in ("DSH_SKILLS_DIR", "DSH_SKILLS_ROOT"):
        v = os.environ.get(var)
        if v:
            return Path(v) / "software-engineering-cognition"
    sib = Path(__file__).resolve().parents[2] / "deepseek-harness" / ".agents" / "skills"
    if (sib / "software-engineering-cognition").is_dir():
        return sib / "software-engineering-cognition"
    return None


DEFAULT_TARGET = _default_target()

FRONTMATTER_KEYS = {"name", "description", "agent_created",
                    "user-invocable", "disable-model-invocation"}

# 不搬运：备份、回滚归档、缓存。references/ 下的 .bak* 与 archive/ 不是知识本体。
SKIP_DIR_PARTS = {".rollback", "archive", "__pycache__", ".git"}
MANIFEST = ".dsh-sync.json"

REF_RE = re.compile(r"(?:[\w.-]+/)*references/[^\s`\"')），。]+")
SCRIPT_RE = re.compile(r"scripts/([A-Za-z_][\w]*)\.py")
# 入口脚本：无条件进入派生闭包。判据是"有人要跑它"，不是"文档提到它"。
# 缺了它们，派生件只是能看的说明书，不是能用的工具（R161 实测 gate 缺失）。
ENTRY_SCRIPTS = ("cognition_gate", "bootstrap", "harvest", "paths", "sources",
                 "hook_adapter")
IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)", re.M)
# 动态导入：gate 用 `_mod("name")` 按名加载同目录脚本，静态 import 扫描看不见。
# 不补这一条，闭包会漏掉所有经 `_mod` 加载的判据模块（R161 实测漏 scope_split）。
# 用**模式**而非清单：新增 `_mod("x")` 自动纳入，不需要人记得同步。
MOD_RE = re.compile(r"""_mod\(\s*["']([A-Za-z_]\w*)["']""")


def parse_frontmatter(text):
    """返回 (frontmatter dict, body)；无 frontmatter 抛 ValueError。"""
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", text, re.S)
    if not m:
        raise ValueError("源 SKILL.md 缺 YAML frontmatter")
    fm = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        fm[k.strip()] = v.strip()
    return fm, m.group(2)


def sha256(path):
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def is_skipped(rel):
    if any(part in SKIP_DIR_PARTS for part in rel.parts):
        return True
    return ".bak" in rel.name or rel.name.endswith("~") or rel.name == ".DS_Store"


def iter_tree(root, sub):
    base = root / sub
    if not base.exists():
        return []
    out = []
    for p in sorted(base.rglob("*")):
        if p.is_file() and not is_skipped(p.relative_to(root)):
            out.append(p)
    return out


def resolve_ref(token, root):
    """把 SKILL.md 里的引用 token 解析成本地文件；解析不到返回 None。

    规则（按优先级）：
      1. 去掉 #锚点 后按字面路径查找；
      2. 裸编号 `references/28` 按前缀匹配 `references/28-*.md`；
      3. 其余视为外部依赖（如 bid-tech-proposal/references/20），由 manifest 记录，不判失败。
    """
    path = token.split("#")[0]
    p = root / path
    if p.exists():
        return p
    m = re.fullmatch(r"references/(\d+)", path)
    if m:
        hits = sorted((root / "references").glob("%s-*.md" % m.group(1)))
        if hits:
            return hits[0]
    return None


def script_closure(root, seeds):
    """收集脚本闭包。种子 = SKILL.md 引用的脚本 ∪ **入口脚本**。

    R161 实测缺陷：原种子只取 SKILL.md 引用的脚本名，于是派生副本里
    **`cognition_gate.py` 根本不在了**——陌生人拿到派生件无法跑门禁。
    根因是派生集的判据选错了：文档提到谁 ≠ 能跑起来需要谁。
       · 文档引用 → 可发现性
       · import 闭包 + 入口 → **可运行性**
    普通人拿到的是"能看的说明书"而不是"能用的工具"，且他不会知道缺了什么
    （缺的东西从没出现在他的视野里）。
    故入口脚本必须无条件入种子，它们的存在理由是"有人要跑"，不是"文档提到"。
    """
    sc = ENG / "scripts"
    base = [s for s in seeds if (sc / (s + ".py")).exists()]
    stack = list(set(base) | {e for e in ENTRY_SCRIPTS if (sc / (e + ".py")).exists()})
    seen = set()
    while stack:
        mod = stack.pop()
        if mod in seen:
            continue
        f = sc / (mod + ".py")
        if not f.exists():
            continue
        seen.add(mod)
        text = f.read_text(encoding="utf-8", errors="ignore")
        deps = {m.group(1).split(".")[0] for m in IMPORT_RE.finditer(text)}
        deps |= set(MOD_RE.findall(text))
        for dep in deps:
            if (sc / (dep + ".py")).exists() and dep not in seen:
                stack.append(dep)
    return seen


def derive(source, target):
    root = source.parent
    text = source.read_text(encoding="utf-8")
    fm, body = parse_frontmatter(text)
    if fm.get("name") != "software-engineering-cognition" or not fm.get("description"):
        raise ValueError("源 frontmatter 缺合法 name/description，拒绝派生")

    # 1) SKILL.md：保留权威源全部 frontmatter 键，补 DSH 调用策略
    lines = ["---"]
    for k, v in fm.items():
        lines.append("%s: %s" % (k, v))
    if "user-invocable" not in fm:
        lines.append("user-invocable: true")
    if "disable-model-invocation" not in fm:
        lines.append("disable-model-invocation: false")
    lines.append("---")
    out = "\n".join(lines) + "\n\n" + body.lstrip("\n")

    target.mkdir(parents=True, exist_ok=True)
    dest = target / "SKILL.md"
    dest.write_text(out, encoding="utf-8")

    # 派生文件守恒校验：正文逐字等于权威源正文（frontmatter 只增策略键）
    derived_fm, derived_body = parse_frontmatter(dest.read_text(encoding="utf-8"))
    assert derived_body.strip() == body.strip(), "派生正文与权威源不一致"
    for k, v in fm.items():
        assert derived_fm.get(k) == v, "派生 frontmatter 篡改权威键 %s" % k

    # 2) 知识闭包：references/ 全树 + 引用脚本的 import 闭包
    files = {"SKILL.md": sha256(dest)}
    # 源侧哈希（R160）：manifest 原来只记**目标端**哈希，于是 verify 只能判"派生物被人
    # 改过"，判不了它自己声称的那件事——"源改了但没重新派生"。实测：源端 12-07、
    # 目标端 12-02（SKILL 20054B vs 18140B、references 30 vs 45），verify 仍报 PASS。
    # 双表征互证（MM-13）：两侧都要取哈希，只测一侧等于没对账。
    src_sha = {"SKILL.md": sha256(ENG / "SKILL.md")}
    for p in iter_tree(root, "references"):
        rel = p.relative_to(root)
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        files[rel.as_posix()] = sha256(p)
        src_sha[rel.as_posix()] = sha256(p)

    seeds = sorted(set(SCRIPT_RE.findall(text)))
    mods = script_closure(root, seeds)
    for mod in sorted(mods):
        p = ENG / "scripts" / (mod + ".py")
        dst = target / "scripts" / (mod + ".py")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        files["scripts/%s.py" % mod] = sha256(p)
        src_sha["scripts/%s.py" % mod] = sha256(p)

    # 3) 清理陈旧派生件（仅限上一份 manifest 记录过、本次不再产出的文件）
    old = target / MANIFEST
    if old.exists():
        try:
            prev = json.loads(old.read_text(encoding="utf-8")).get("files", {})
        except Exception:
            prev = {}
        for rel in set(prev) - set(files):
            stale = target / rel
            if stale.exists() and stale.is_file():
                stale.unlink()
                print("pruned stale: %s" % rel)

    # 4) 引用完整性：源里可解析的引用，目标必须全部存在
    tokens = sorted(set(REF_RE.findall(text)))
    unresolved, resolved = [], 0
    for tok in tokens:
        src_file = resolve_ref(tok, root)
        if src_file is None:
            unresolved.append(tok)
            continue
        rel = src_file.relative_to(root).as_posix()
        if not (target / rel).exists():
            raise AssertionError("引用未搬运：%s -> %s" % (tok, rel))
        resolved += 1

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": str(source),
        "source_root": str(root),
        "files": files,
        "source_sha": src_sha,
        "refs": {"total": len(tokens), "resolved": resolved, "external": unresolved},
    }
    old.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    print("derived: %s" % dest)
    print("files: %d (refs %d, scripts %d)" % (len(files), resolved, len(mods)))
    if unresolved:
        print("external refs (not shipped, by design): %s" % ", ".join(unresolved))
    return dest, files


def verify(target):
    skill = target / "SKILL.md"
    if not skill.exists():
        raise SystemExit("verify FAIL: 目标缺 SKILL.md")
    fm, body = parse_frontmatter(skill.read_text(encoding="utf-8"))
    problems = []
    if fm.get("name") != "software-engineering-cognition":
        problems.append("frontmatter name 非法: %r" % fm.get("name"))
    if not fm.get("description"):
        problems.append("frontmatter 缺 description")
    for key in ("user-invocable", "disable-model-invocation"):
        if key not in fm:
            problems.append("缺调用策略键 %s" % key)

    man_path = target / MANIFEST
    if not man_path.exists():
        problems.append("缺 %s（未派生或派生件被手工修改）" % MANIFEST)
        man = {"files": {}, "refs": {}}
    else:
        man = json.loads(man_path.read_text(encoding="utf-8"))
        for rel, want in man.get("files", {}).items():
            p = target / rel
            if not p.exists():
                problems.append("manifest 记录但缺失: %s" % rel)
            elif sha256(p) != want:
                problems.append("哈希漂移: %s" % rel)

    text = skill.read_text(encoding="utf-8")
    # 源侧对账（R160）：没有这一段，manifest 只证明"派生物没被人改"，
    # 证明不了它自己声称的"源改了没重新派生"。两件事必须分开判：
    #   dest 漂移  → 派生物被手改（派生层禁手改）
    #   source 漂移 → 源已前进、派生物过期（知识态已陈旧，但不是造假）
    src_map = man.get("source_sha") or {}
    stale = []
    if not src_map:
        problems.append("manifest 无 source_sha：只能判目标是否被改，判不了源是否已变"
                        "（半量对账——须重新派生一次以补录源哈希）")
    else:
        sroot = Path(man.get("source_root") or Path(man.get("source") or "").parent)
        for rel, want in src_map.items():
            p = sroot / rel
            if not p.exists():
                stale.append("源文件消失: %s" % rel)
            elif sha256(p) != want:
                stale.append("源已变更未重新派生: %s" % rel)
    if stale:
        print("verify STALE（源已前进，派生件过期 %d 项）" % len(stale))
        for s in stale[:8]:
            print("  - " + s)
        print("  → 执行 python dsh_skill_adapter.py 重新派生")
        return 2
    for tok in sorted(set(REF_RE.findall(text))):
        if tok in set(man.get("refs", {}).get("external", [])):
            continue
        if resolve_ref(tok, target) is None:
            problems.append("引用不可解析: %s" % tok)

    if problems:
        print("verify FAIL (%d)" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("verify PASS: name=%s files=%d refs=%d/%d external=%d"
          % (fm.get("name"), len(man.get("files", {})),
             man.get("refs", {}).get("resolved", 0),
             man.get("refs", {}).get("total", 0),
             len(man.get("refs", {}).get("external", []))))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET,
                    help="目标 skill 目录；未指定且无法从 $DSH_SKILLS_DIR/兄弟布局推出时报错，"
                         "不猜绝对路径（R154）")
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args()
    if a.target is None:
        ap.error("无法解析 --target：请显式指定，或设 $DSH_SKILLS_DIR。"
                 "本工具向另一项目写入，猜错路径的代价高于报错（fail-closed）。")
    if a.verify_only:
        sys.exit(verify(a.target))
    derive(a.source, a.target)


if __name__ == "__main__":
    main()
