#!/usr/bin/env python
"""DSH skill 适配产生层（R60；R240 收口到统一载荷）。

职责：把本插件（权威源）派生为 deepseek-harness 的**完整** skill 目录包。
R60 修正：R59 只派生 SKILL.md，导致 24 处 `references/...` 契约在目标端悬空。
          全部悬空——技能被调用时读不到任何引用文件，等于空转。R240 修正：
          适配器不再自算闭包。旧实现只搬 SKILL.md + references 全树 + 脚本
          import 闭包（118 文件，不含 `archive/` 引擎资产），而 `pack` 的载荷是
          164+2 文件——同一物理量两个答案。实测后果：DSH 装上后门禁直接
          exit=2「状态根未初始化」，它拿到的不是能跑的最小集。
          现在载荷只从 `pack.payload()` 取，本模块只负责**宿主差异**：
          frontmatter 补 `user-invocable` / `disable-model-invocation`，
          差异哈希写进 `.install-receipt.json#transforms`（可复核）。

DSH 规范（docs/subsystems/skills.zh.md §本地提供方）：
  - kebab-case 目录 <name>/SKILL.md
  - YAML frontmatter 必须有 name + description
  - 调用策略键 user-invocable / disable-model-invocation（boolean）
知识态边界：只搬运知识与只读脚本闭包；不写 Cordis 插件代码、不注册事件、不自动行动。

用法：
  python dsh_skill_adapter.py                 # 安装（按载荷覆盖，按回执清理陈旧件）
  python dsh_skill_adapter.py --verify-only   # 只校验：frontmatter + 引用 + 回执三态
  python dsh_skill_adapter.py --if-stale --ledger archive/.ds-refresh.json
                                              # R494：先校验，in-sync 秒退；否则派生并写
                                              # 仓库内诚实账本（安装事实哈希+现算哈希+状态）
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import os
import re
import sys
from pathlib import Path

import install_receipt as IR  # noqa: E402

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

# 旧清单名（R240 起废弃）：重装时删除，回执是唯一凭据。
MANIFEST = ".dsh-sync.json"

REF_RE = re.compile(r"(?:[\w.-]+/)*references/[^\s`\"')），。]+")
# R240：删掉 SCRIPT_RE/IMPORT_RE/MOD_RE/ENTRY_SCRIPTS 与 script_closure——
# 那是第二份「知识闭包」定义（只搬文档提到的脚本 + import 闭包），与
# pack.payload() 给出两个答案，且漏 archive 引擎资产。载荷定义只准有一份；
# 留着这段死代码，下一个人会把它当备用真值再接回来。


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


def _skill_text(text):
    """权威源正文 + DSH 调用策略键。返回 (新文本, frontmatter, body)。"""
    fm, body = parse_frontmatter(text)
    if fm.get("name") != "software-engineering-cognition" or not fm.get("description"):
        raise ValueError("源 frontmatter 缺合法 name/description，拒绝派生")
    lines = ["---"]
    for k, v in fm.items():
        lines.append("%s: %s" % (k, v))
    if "user-invocable" not in fm:
        lines.append("user-invocable: true")
    if "disable-model-invocation" not in fm:
        lines.append("disable-model-invocation: false")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.lstrip("\n"), fm, body


def derive(source, target):
    """安装 = 统一载荷落地 + 声明式 transform（R240）。

    旧实现自算闭包（SKILL + references 全树 + 脚本 import 闭包），与
    `pack.manifest()` 是两个答案：它不含 `archive/` 引擎资产，装完后门禁
    直接 exit=2「状态根未初始化」——装了个跑不起来的说明书。
    现在载荷只从 `pack.payload()` 取，本模块只负责宿主差异（frontmatter 键），
    差异哈希写进回执 `transforms`，可复核。守恒校验保留：正文逐字不变，
    权威键不被篡改。
    """
    text = source.read_text(encoding="utf-8")
    out, fm, body = _skill_text(text)
    target = Path(target)
    res = IR.install(target, mode="derive",
                     transforms={"SKILL.md": out.encode("utf-8")})

    dest = target / "SKILL.md"
    derived_fm, derived_body = parse_frontmatter(dest.read_text(encoding="utf-8"))
    assert derived_body.strip() == body.strip(), "派生正文与权威源不一致"
    for k, v in fm.items():
        assert derived_fm.get(k) == v, "派生 frontmatter 篡改权威键 %s" % k

    # 迁移：旧 manifest 不是第二凭据，回执是唯一的
    legacy = target / MANIFEST
    if legacy.exists():
        legacy.unlink()
        print("migrated: 删除旧 %s（回执已接管）" % MANIFEST)

    # 引用完整性：源里可解析的引用，目标必须全部存在
    tokens = sorted(set(REF_RE.findall(text)))
    unresolved, resolved = [], 0
    for tok in tokens:
        src_file = resolve_ref(tok, source.parent)
        if src_file is None:
            unresolved.append(tok)
            continue
        rel = src_file.relative_to(source.parent).as_posix()
        if not (target / rel).exists():
            raise AssertionError("引用未搬运：%s -> %s" % (tok, rel))
        resolved += 1

    print("derived: %s" % dest)
    print("files: %d (artifact %s, refs %d/%d, external %d, changed %d)"
          % (res["files"], res["artifact_hash"][:12], resolved, len(tokens),
             len(unresolved), res["changed"]))
    if unresolved:
        print("external refs (not shipped, by design): %s" % ", ".join(unresolved))
    return dest, res["files"]


def verify(target):
    """三态 + 引用可解析：回执陈旧/漂移/缺失分别报出，不合并成一个 FAIL。"""
    target = Path(target)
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

    r = IR.verify(target)
    if r["state"] == "stale":
        print("verify STALE（%s）" % r["note"])
        print("  → 执行 python dsh_skill_adapter.py 重新安装")
        return 2
    if r["state"] == "absent":
        problems.append("无 %s：未按 R240 机制安装（旧 %s 不算凭据）"
                        % (IR.RECEIPT, MANIFEST))
    elif r["state"] == "drifted":
        problems.extend("回执漂移：" + d for d in r["drift"][:10])

    text = skill.read_text(encoding="utf-8")
    rec = IR.read(target) or {}
    src_root = Path(rec.get("source_root") or ENG)
    ext = 0
    for tok in sorted(set(REF_RE.findall(text))):
        if resolve_ref(tok, src_root) is None:
            ext += 1          # 源里也解析不到 = 外部依赖，不判失败
            continue
        if resolve_ref(tok, target) is None:
            problems.append("引用不可解析: %s" % tok)

    if problems:
        print("verify FAIL (%d)" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("verify PASS: name=%s files=%s artifact=%s external_refs=%d"
          % (fm.get("name"), r.get("files"), str(r.get("artifact_hash"))[:12], ext))
    return 0


def _write_ledger(ledger_path, target, verify_rc=None, n_files=None, error=None):
    """R494 仓库内诚实账本：记**安装事实**（装了哪个哈希/现算哈希是什么/verify 态）。

    新鲜度由任何消费方重算 pack.artifact_hash() 比对得出——账本不自证新鲜，只证
    「这次刷新执行过、当时态是什么」（与执行收据同构：before/after 是事实，对账在
    消费方；收据 after 哈希==当前文件哈希只证账本没被碰过，不证 DS 新鲜——两量分开
    陈述不合成）。失败也落账本（state=failed＋error 尾）——fail-visible，取代旧
    post_execute 副作用路径的「print 进虚空」（失败不可见正是 R494 诊断的机制成因）。
    """
    if ledger_path is None:
        return None
    try:
        import json as _json
        from datetime import datetime as _dt, timezone as _tz
        rec, cur, state = {}, None, None
        try:
            rec = IR.read(Path(target)) or {}
        except Exception:
            rec = {}
        try:
            r = IR.verify(Path(target))
            cur = r.get("artifact_hash")
            state = r.get("state")
        except Exception:
            pass
        if error:
            state = "failed"
        elif state is None:
            state = "unknown"
        doc = {"schema": 1,
               "at": _dt.now(_tz.utc).isoformat(),
               "target": str(target),
               "artifact_hash": rec.get("artifact_hash"),
               "current_artifact_hash": cur,
               "state": state,
               "n_files": n_files,
               "verify_rc": verify_rc,
               "source_root": str(ENG)}
        if error:
            doc["error"] = str(error)[:300]
        p = Path(ledger_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(doc, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8")
        return doc
    except Exception as e:
        print("ledger 写入失败（不阻断安装事实）：%s" % str(e)[:160], file=sys.stderr)
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--target", type=Path, default=DEFAULT_TARGET,
                    help="目标 skill 目录；未指定且无法从 $DSH_SKILLS_DIR/兄弟布局推出时报错，"
                         "不猜绝对路径（R154）")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--ledger", type=Path, default=None,
                    help="R494：安装/校验后写仓库内诚实账本（安装事实哈希＋现算哈希＋状态）；"
                         "新鲜度由消费方重算比对，账本不自证新鲜")
    ap.add_argument("--if-stale", action="store_true",
                    help="R494：先校验——目标 in-sync 则秒退（rc=0，账本记 in-sync），"
                         "stale/absent/drifted 才派生")
    a = ap.parse_args()
    if a.target is None:
        ap.error("无法解析 --target：请显式指定，或设 $DSH_SKILLS_DIR。"
                 "本工具向另一项目写入，猜错路径的代价高于报错（fail-closed）。")
    if a.verify_only:
        sys.exit(verify(a.target))
    if a.if_stale:
        try:
            r = IR.verify(a.target)
        except Exception:
            r = {}
        if r.get("state") == "in-sync":
            print("if-stale: 目标 in-sync（artifact %s），跳过派生"
                  % str(r.get("artifact_hash"))[:12])
            _write_ledger(a.ledger, a.target, verify_rc=0)
            sys.exit(0)
    try:
        dest, n_files = derive(a.source, a.target)
    except Exception as e:
        _write_ledger(a.ledger, a.target, error=e)  # fail-visible：失败也落账本
        raise
    vrc = verify(a.target)
    _write_ledger(a.ledger, a.target, verify_rc=vrc, n_files=n_files)
    sys.exit(vrc)


if __name__ == "__main__":
    main()
