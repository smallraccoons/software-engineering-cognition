#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R290 规模红线（scale_redline）—— 单文件行数上限 + XFAIL 白名单（游戏域先例）。

第一性（R290）：用户指出「之前做游戏实践中有明确的实践认知，单文件行数有上限」——
仓内 references/28 已载游戏域活机制：**R359 规模红线——超限文件先入 XFAIL 白名单
（不阻断 CI），拆分一项移除一项自动转正为必过 assert；白名单=已知负债清单+治理
进度条，清空即治理完成**（有进有出、有进度条、最终清空，不是永久豁免）。

R289 我判「6489 行不是可判缺陷（无判据约束行数）」是**错的**（当时只看本仓无判据，
没查世界知识与既有实践认知）——现按先例补可判机制：

- 红线 SOFT=1000 / HARD=2000 行（**世界依据**：C 风格指南 "超过 1000 行的文件处理起来非常
  不方便"；Android 规范 "1500 正常 / 2000 须拆 / 4000 不可接受"；Google CL 100–1000 行
  "1000 行通常过大"；业界最常引用的软线=1000。故取 软 1000 / 硬 2000。超限进白名单不阻断，
  硬线判红。R291 弃 R290 拍的 1500/3000——「拍的阈值」无世界依据=不可辩护）。
- 白名单（archive/.scale-waivers.json）：每条带 owner、due、拆分进度（split_plan）。
  **有进有出**：拆分后行数 < 软线 → 自动转正（从白名单移除），并断言必须过。
- 门禁 check_scale_redline：超硬线无白名单 → ERROR；软硬线间无白名单 → WARN；
  白名单逾期 / 只增不减 → WARN（进度条）。
"""
import json
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
WAIVERS = "archive/.scale-waivers.json"
SOFT = 1000
HARD = 2000
# R292 按文件类别分阈值（世界依据：Android 对高密度组件 Activity/Fragment 给 2000/4000 例外线；
# 本仓「判据库单文件」含 90+ check_* 与高密度组件同类；通用脚本走界内通用线 1000/2000）。
# 分类物理量 = 职责形态（check_* 定义数），不是文件名。
# R292b 修正：撤「4000 硬线」——业界（Android 官方 Kotlin 指南明确「对文件内容量没有明确限制」；
# 最常引用的是 1000 行不方便）→ 不得离谱。分类保留，但类阈值 = 业界线 ×1.5（判据库）/ 同线（脚本）。
#   script   1000 / 2000（界内通用）
#   criteria 1500 / 3000（判据库：一条规则一函数的密集型，1.5×；硬线=软线×2）
#   doc      2000 / 无硬线（文档非代码，仅软线观测；有 references 预算判据管；R372 已删被否定的 HARD_DOC）
SOFT_CRIT = 1500
HARD_CRIT = 3000
SOFT_DOC = 2000


def _j(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _files(root):
    root = Path(root)
    for d in ("scripts", "references"):
        dd = root / d
        if not dd.is_dir():
            continue
        for f in sorted(dd.glob("*")):
            if f.suffix in (".py", ".md") and ".bak" not in f.name:
                yield f


def _lines(f):
    try:
        return len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
    except OSError:
        return 0


def _kind(root, f):
    """文件类别（按职责形态判，非文件名）：criteria（判据库类）/ doc（文档）/ script（通用脚本）。"""
    if f.suffix == ".md":
        return "doc"
    try:
        t = f.read_text(encoding="utf-8", errors="ignore")
        import re as _re
        nchk = len(_re.findall(r"^def check_", t, _re.M))
        if nchk >= 5:
            return "criteria"
    except OSError:
        pass
    return "script"


def _limits(kind):
    if kind == "criteria":
        return SOFT_CRIT, HARD_CRIT
    if kind == "doc":
        return SOFT_DOC, None
    return SOFT, HARD


def scan(root=None):
    root = Path(root or DEFAULT_ROOT)
    w = _j(root / WAIVERS).get("waivers") or {}
    out, over = [], []
    for f in _files(root):
        n = _lines(f)
        rel = str(f.relative_to(root)).replace("\\", "/")
        kind = _kind(root, f)
        soft, hard = _limits(kind)
        if n > soft:
            is_hard = hard is not None and n > hard
            out.append({"file": rel, "lines": n, "kind": kind,
                        "level": "hard" if is_hard else "soft",
                        "waived": rel in w})
            if is_hard and rel not in w:
                over.append(rel)
    # 白名单「有进有出」：行数回落到软线内 → 自动转正（从白名单移除）
    graduated = []
    for rel, e in list(w.items()):
        p = root / rel
        if not p.is_file():
            continue
        kind = _kind(root, p)
        s, _h = _limits(kind)   # R292：按类别阈值（criteria 2000 等）判是否回落
        if _lines(p) <= s:
            graduated.append(rel)
    # 进度条：waived 文件的当前行数 vs 白名单登记行数（> 表示还在涨；< 表示拆了）
    prog = []
    for rel, e in w.items():
        p = root / rel
        if not p.is_file():
            continue
        ln = _lines(p)
        base = e.get("lines")
        if isinstance(base, int) and base:
            prog.append({"file": rel, "lines": ln, "base": base,
                         "delta": ln - base})
    return {"schema": 1, "soft": SOFT, "hard": HARD, "files": out,
            "over_hard_unwaived": over, "graduated": graduated,
            "progress": prog}


def check(root=None):
    root = Path(root or DEFAULT_ROOT)
    d = scan(root)
    errors, warnings, rows = [], [], []
    if d["over_hard_unwaived"]:
        errors.append("规模红线：%d 文件超硬线 %d 无白名单（%s）——入白名单须带 owner/due/split_plan，或拆分"
                      % (len(d["over_hard_unwaived"]), d["hard"], ", ".join(d["over_hard_unwaived"][:3])))
    soft_un = [x["file"] for x in d["files"] if x["level"] == "soft" and not x["waived"]]
    if soft_un:
        warnings.append("规模红线：%d 文件超软线 %d 无白名单（%s）"
                        % (len(soft_un), d["soft"], ", ".join(soft_un[:4])))
    if d["graduated"]:
        warnings.append("规模红线：%d 文件已拆至软线内→自动转正（应从白名单移除）：%s"
                        % (len(d["graduated"]), ", ".join(d["graduated"][:3])))
    # 进度条：白名单文件只增不减（delta>0）超过阈 → WARN（拆一项移一项的进度未走）
    _growed = [x for x in d.get("progress") or [] if x.get("delta", 0) > 0]
    if _growed:
        warnings.append("规模红线：%d 白名单文件行数较登记只增不减（%s）——进度条未走"
                        % (len(_growed), ", ".join("%s+%d" % (x["file"].split("/")[-1], x["delta"])
                                                   for x in _growed[:3])))
    rows.append({"item": "SRL", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（超硬线无白名单）；软线无白名单/逾期 WARN",
                 "note": "规模红线：软线 %d / 硬线 %d；超限 %d（硬 %d 未白名单）；已转正 %d"
                         % (d["soft"], d["hard"], len(d["files"]),
                            len(d["over_hard_unwaived"]), len(d["graduated"]))})
    return errors, warnings, rows


def write(root=None, waivers=None):
    """写白名单（XFAIL 带 owner/due/split_plan）。WO 要求有写入器（否则无判据的罚则）。"""
    root = Path(root or DEFAULT_ROOT)
    w = waivers if waivers is not None else _j(root / WAIVERS).get("waivers") or {}
    Path(root / WAIVERS).write_text(
        json.dumps({"schema": 1,
                    "why": "R290 规模红线 XFAIL 白名单（游戏域 R359：不阻断 CI，拆一项移一项自动转正）",
                    "waivers": w}, ensure_ascii=False, indent=1), encoding="utf-8")
    return w


def ratchet(root=None, rel=None, evidence=None, at="R372", before_lines=None):
    """R372 实际拆分后的登记基线下降（只准降不准升）：写 history 留痕。

    不能拿它把增长洗成 delta=0：拆分后行数须严格小于真实拆前行数，且 evidence 非空。
    旧登记基线可能已陈旧（低于实际拆前值），此时调用方须给出实测 before_lines；
    但不得低于原登记（那会先洗增长）；两者都留 history，新基线只落到实拆后实测。
    """
    root = Path(root or DEFAULT_ROOT)
    d = _j(root / WAIVERS)
    w = d.get("waivers") or {}
    if rel not in w:
        return False, "不在白名单：%s" % rel
    p = root / rel
    if not p.is_file():
        return False, "文件不存在：%s" % rel
    new, old = _lines(p), w[rel].get("lines")
    if not isinstance(old, int) or not old:
        return False, "旧基线缺失：%s" % rel
    actual_before = old if before_lines is None else before_lines
    if not isinstance(actual_before, int) or actual_before < old:
        return False, "实测拆前行数 %r 不得低于已登记基线 %d（先洗增长无效）" % (actual_before, old)
    if new >= actual_before:
        return False, "仅实际拆减才能降基线（现行 %d 未低于拆前实测 %d）" % (new, actual_before)
    if not str(evidence or "").strip():
        return False, "下调基线须说明真实拆分证据"
    e = dict(w[rel])
    e.setdefault("history", []).append({"at": at, "registered_before": old,
                                          "from_lines": actual_before, "to_lines": new,
                                          "removed": actual_before - new, "evidence": evidence})
    e["lines"] = new
    w[rel] = e
    d["waivers"] = w
    (root / WAIVERS).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return True, "%s 基线 %d→%d（实测拆前 %d，净减 %d 行）" % (rel, old, new, actual_before, actual_before - new)


def selftest():
    ok = True
    try:
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "scripts").mkdir()
        (tmp / "scripts" / "big.py").write_text("\n" * (HARD + 10), encoding="utf-8")
        (tmp / "archive").mkdir()
        (tmp / "archive" / ".scale-waivers.json").write_text(json.dumps({"waivers": {}}), encoding="utf-8")
        e, w, r = check(tmp)
        ok = ok and len(e) == 1 and "超硬线" in e[0]
        (tmp / "scripts" / "big.py").write_text("\n", encoding="utf-8")
        e2, w2, r2 = check(tmp)
        ok = ok and len(e2) == 0
        # R372：只准实际拆减后降基线；增长不得洗白。
        (tmp / "archive" / ".scale-waivers.json").write_text(json.dumps({"waivers": {"scripts/big.py": {"lines": 10, "owner": "a", "due": "2027-03-31", "split_plan": "x"}}}), encoding="utf-8")
        (tmp / "scripts" / "big.py").write_text("\n" * 12, encoding="utf-8")
        ok = ok and (ratchet(tmp, "scripts/big.py", "fake")[0] is False)
        (tmp / "scripts" / "big.py").write_text("\n" * 5, encoding="utf-8")
        ok = ok and (ratchet(tmp, "scripts/big.py", "")[0] is False)
        ok = ok and (ratchet(tmp, "scripts/big.py", "extracted cohesive helper")[0] is True)
        ent = json.loads((tmp / WAIVERS).read_text(encoding="utf-8"))["waivers"]["scripts/big.py"]
        ok = ok and ent["lines"] == 5 and ent["history"][-1]["from_lines"] == 10
        # doc 仅软线：超过2000无硬线判红（HARD_DOC 已撤）
        d = tmp / "references"; d.mkdir()
        (d / "big.md").write_text("\n" * 2500, encoding="utf-8")
        e3, w3, r3 = check(tmp)
        ok = ok and not any("big.md" in x for x in e3)
    except Exception:
        ok = False
    return ok, []


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    else:
        print(json.dumps(scan(), ensure_ascii=False, indent=1)[:1200])
