#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R290 运行时数据依赖观测（dep_observe）—— 替代「正则抓字面量」的静态近似。

第一性（R290）：`_dep_from_func` 用正则从函数体抓 `archive/*.json` 字面量——动态拼路径
（BASE/"x.json"、% 格式化、getattr）就漏 → 「改了它说没受影响」= 假绿。判据**真正依赖**
什么，唯一可靠的观测量是**它运行时真的 open 了什么**。

机制：用 sys.addaudithook 抓 `open` 事件的路径，直调单个 check 函数，得
「判据 → 实际读取的 archive/* + scripts/*」；与静态正则结果对账：
  - 静态有/运行时无 → 可能是假依赖（正则误报）
  - 运行时无/静态有 → 漏（正是 Q3 要找的）
  - 两者都无 → 该判据不读文件（纯算）
产出 archive/.dep-observe.json；门禁 check_dep_observe 校验（观测级，不判红）。
"""
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
OUT = "archive/.dep-observe.json"
FP = "archive/.dep-observe.fingerprint"
_CACHE_ARTIFACTS = (OUT, FP)


# R483 性能根因修复：审计钩子不可移除——旧 observe() 每判据 addaudithook 一次（共 131），
# 第 k 个判据运行时已有 k 个钩子并存，每个 open 事件触发全部 k 个＝二次扇出（75s 全扫主因之一）。
# 改单一分发钩子（仅注册一次）＋当前记录器指针：observe 期间指向本次 recs、空时置 None（钩子空转），
# 消除随判据数增长的钩子累积。输出语义不变（仍记录判据运行时真实 open 的 archive/references/scripts 路径）。
_current_recs = None
_hook_installed = False


def _audit_dispatch(ev, args):
    if _current_recs is not None and ev == "open" and args and isinstance(args[0], str):
        _current_recs.append(args[0])


def _install_hook():
    global _hook_installed
    if not _hook_installed:
        sys.addaudithook(_audit_dispatch)
        _hook_installed = True


def observe(root, fn_name):
    """直调 cognition_gate.fn_name(root)，用 audit hook 记录它 open 的路径。"""
    global _current_recs
    root = str(Path(root).resolve())
    recs = []
    _current_recs = recs
    _install_hook()
    sys.path.insert(0, str(Path(root) / "scripts"))
    try:
        import cognition_gate as _g
        fn = getattr(_g, fn_name, None)
        if fn is None:
            return {"criterion": fn_name, "error": "no such check"}
        # R291：按签名适配参数——有的 check 收 skill_text/text（不是 root），有的 0 参；
        # 直调传 root 会类型错→异常→reads 空（27 个判据曾观测为空=观测器假设同签名的缺陷）。
        try:
            import inspect as _insp
            p = list(_insp.signature(fn).parameters.values())
            args = []
            for q in p:
                nm = q.name
                if nm == "root" or nm == "project":
                    args.append(Path(root))   # R291：传 Path（有的 check 用 root / "x"）
                elif nm in ("skill_text", "text"):
                    try:
                        args.append((Path(root) / "SKILL.md").read_text(encoding="utf-8", errors="ignore"))
                    except Exception:
                        args.append("")
                elif nm == "fresh":
                    args.append(False)
                elif nm == "warns":
                    args.append(None)
                else:
                    args.append(root if q.default is _insp._empty else q.default)
            fn(*args)
        except Exception:
            pass
    finally:
        _current_recs = None
        try:
            sys.path.remove(str(Path(root) / "scripts"))
        except ValueError:
            pass
    rel = set()
    for r in recs:
        try:
            p = Path(r).resolve()
            relp = p.relative_to(root)
            s = str(relp).replace("\\", "/")
            if s.startswith(("archive/", "references/", "scripts/")) and "__pycache__" not in s:
                rel.add(s)
        except Exception:
            continue
    return {"criterion": fn_name, "reads": sorted(rel)}


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    try:
        try:
            import sys as _s
            _s.path.insert(0, str(Path(__file__).resolve().parent))
            import paths as _paths
            _ip = _paths.eng("archive", ".criteria-index.json")
            idx = json.loads(_ip.read_text(encoding="utf-8"))
        except Exception:
            idx = {}
        names = [k for k in (idx.get("criteria") or {}) if k.startswith("check_")]
    except Exception:
        names = []
    out = []
    for n in sorted(names):
        out.append(observe(root, n))
    return {"schema": 1, "n": len(out), "criteria": out}


def _fingerprint(root):
    """R483 代码库指纹＝关键文件内容哈希（判据逻辑 cognition_gate／判据清单 .criteria-index）
    ＋全观测面（路径,大小,mtime_ns）。观测面＝observe() 可记录的读取面（scripts/ archive/
    references/ ＋ SKILL.md）；缓存产物排除防自指。指纹一致＝输入未变＝观测为纯函数可复用，
    无需重跑 131 判据。关键文件用内容哈希（免疫 mtime 伪同），其余用 mtime+size（项目既定 oracle）。"""
    root = Path(root)
    h = hashlib.sha256()
    for rel in ("scripts/cognition_gate.py", "archive/.criteria-index.json"):
        try:
            h.update(("#C#" + rel).encode("utf-8"))
            h.update(hashlib.sha256((root / rel).read_bytes()).digest())
        except Exception:
            h.update(("#X#" + rel).encode("utf-8"))
    surface = []
    for d in ("scripts", "archive", "references"):
        base = root / d
        if not base.is_dir():
            continue
        for f in base.rglob("*"):
            if not f.is_file():
                continue
            rel = str(f.relative_to(root)).replace("\\", "/")
            if "__pycache__" in rel or rel in _CACHE_ARTIFACTS:
                continue
            try:
                st = f.stat()
                surface.append("%s:%d:%d;" % (rel, st.st_size, st.st_mtime_ns))
            except Exception:
                surface.append("%s:?;" % rel)
    skill = Path(root) / "SKILL.md"  # 目标代码库的 SKILL.md（与 observe() 读目标 SKILL.md 同式；指纹锚定被观测 root）
    if skill.is_file():
        try:
            surface.append("SKILL.md:%d:%d;" % (skill.stat().st_size, skill.stat().st_mtime_ns))
        except Exception:
            surface.append("SKILL.md:?;")
    h.update(("|".join(sorted(surface))).encode("utf-8"))
    return h.hexdigest()


def _cache_valid(root):
    fp, out = Path(root) / FP, Path(root) / OUT
    if not fp.is_file() or not out.is_file():
        return False
    try:
        return fp.read_text(encoding="utf-8").strip() == _fingerprint(root)
    except Exception:
        return False


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--one", default=None)
    ap.add_argument("--force", action="store_true",
                    help="忽略指纹缓存强制全扫（缺省：指纹一致即复用上轮观测）")
    a = ap.parse_args()
    if a.one:
        print(json.dumps(observe(DEFAULT_ROOT, a.one), ensure_ascii=False, indent=1))
        return
    # R483 指纹缓存：观测＝代码库纯函数，输入未变即复用上轮 .dep-observe.json，跳过 131 判据执行。
    if not a.force and _cache_valid(DEFAULT_ROOT):
        try:
            d = json.loads((DEFAULT_ROOT / OUT).read_text(encoding="utf-8"))
            print("observed", d.get("n", 0),
                  "(cached: fingerprint match, inputs unchanged; --force forces rescan)")
            return
        except Exception:
            pass
    d = scan(DEFAULT_ROOT)
    if a.write:
        (DEFAULT_ROOT / OUT).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        (DEFAULT_ROOT / FP).write_text(_fingerprint(DEFAULT_ROOT), encoding="utf-8")
    print("observed", d["n"])


if __name__ == "__main__":
    main()
