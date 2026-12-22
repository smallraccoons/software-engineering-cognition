#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""threshold_basis · 阈值依据体检（R301；R372 逐项证据表 + 到期自动失效 waiver）。

第一性：阈值没有「依据」这个物理量，就只是拍数。R301/R305 用注释词绑定做第一层粗筛；
R372 把粗筛剩下的无依据候选逐个送到人工可核账本 `archive/.threshold-basis-evidence.json`：
  evidence        有可验证证据引用（路径真实存在 + anchor 原文命中），或可复现实测命令
  not_a_threshold 经使用证据确认是 schema/哨兵/预算等非阈值常量（仍进表，不算阈值依据）
  waiver          暂不可补，逐项带 owner + due + action；due 当天仍有效，次日自动失效
  unresolved      未登记 / 字段不全 / 引用假 / 数值漂移 → 继续占告警，不静默消失
关键：waiver 到期不是由读入口手工删——`scan(today=...)` 每次计算 status；逾期即
`expired_waiver`，自动回到未处置集合。value 也校验：常量的数改了，旧依据/waiver 不
自动继承，必须重审。扫描器只管发现与读取；裁定册是人工输入，不被 --write 改写。

用法：python scripts/threshold_basis.py [--json] [--write] [--selftest]
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
registry_name = ".threshold-basis-evidence.json"
_BASIS_WORDS = ("依据", "来源", "实测", "算", "世界", "RUL", "裁定", "标准", "§", "业界", "规范", "文档",
                "余量", "上限", "经验", "留")  # R305：+余量/上限/经验/留（FAMILY_CAP「实测8留50%余量」即依据）
_CONST = re.compile(r"^([A-Z][A-Z0-9_]{2,})\s*=\s*[-+]?[0-9][0-9_.]*", re.M)
open_statuses = ("unresolved", "expired_waiver", "invalid_entry", "value_drift")


def _has_basis_word(txt):
    return any(w in txt for w in _BASIS_WORDS)


def _tier_of(lines, ln, name, root):
    """R305 三档依据（粗筛）：code/doc 绑定仍保留原读数；none 进入逐项证据程序。"""
    line = lines[ln] if ln < len(lines) else ""
    cmt = line.split("#", 1)[1] if "#" in line else ""
    up = lines[ln - 1] if ln > 0 else ""
    ctx = (cmt + " " + (up if up.strip().startswith("#") else "")).strip()
    if _has_basis_word(ctx):
        return "code", ctx[:80]
    for j in range(ln + 1, min(ln + 9, len(lines))):
        s = lines[j].strip()
        if s.startswith(("def ", "class ")):
            doc = ""
            for k in range(j + 1, min(j + 8, len(lines))):
                s2 = lines[k].strip()
                if s2.startswith(('"""', "'''")):
                    doc = s2.strip('"\'')
                    for k2 in range(k + 1, min(k + 6, len(lines))):
                        doc += " " + lines[k2].strip()
                        if '"""' in lines[k2] or "'''" in lines[k2]:
                            break
                    break
            if name in doc and _has_basis_word(doc):
                return "code", doc.strip()[:80]
            break
        if s and not s.startswith("#"):
            break
    mod = "\n".join(lines[:30])
    if name in mod and _has_basis_word(mod):
        return "doc", "模块docstring提及 " + name
    try:
        import paths as _P
        _refs = _P.eng("references")
    except Exception:
        _refs = Path(root or DEFAULT_ROOT) / "references"
    # R372 自指防污染：阈值审计表逐项列举 pending 常量名，若被当依据文档，会造成
    # 「文档提到常量名+依据一词 ⇒ 全部变 doc 绑定」的假绿（实测 none 40→0）。审计表
    # 是待核清单，不是依据来源；只排除这个可再生的审计表，其余 references 保持原判。
    skip_docs = {"91-R372推荐处置落地与阈值证据表.md"}
    if _refs.is_dir():
        for rf in sorted(_refs.glob("*.md")):
            if rf.name in skip_docs:
                continue
            try:
                rt = rf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if name in rt and _has_basis_word(rt):
                return "doc", "references/%s 提及 %s" % (rf.name, name)
    return "none", ""


def _engine_root(root=None):
    try:
        import paths as _P
        return Path(_P.ENGINE_ROOT)
    except Exception:
        return Path(root or DEFAULT_ROOT)


def _read_registry(root=None):
    try:
        import paths as _P
        p = _P.eng("archive", registry_name)
    except Exception:
        p = Path(root or DEFAULT_ROOT) / "archive" / registry_name
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return (d.get("entries") or {}) if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _evidence_problems(ev, engine_root):
    """证据不是一句自述：design/code/doc/test 须路径存在且 anchor 原文命中；
    measurement 须有可复跑 command 与已记录 result（本轮未实跑的不冒充已实测）。"""
    if not isinstance(ev, list) or not ev:
        return ["evidence 缺失/为空"]
    bad = []
    for i, e in enumerate(ev):
        if not isinstance(e, dict):
            bad.append("evidence[%d] 非对象" % i); continue
        kind = str(e.get("kind") or "")
        if kind == "measurement":
            if not str(e.get("command") or "").strip() or not str(e.get("result") or "").strip():
                bad.append("measurement[%d] 缺 command/result" % i)
            continue
        rel = str(e.get("path") or "").strip()
        anchor = str(e.get("anchor") or "").strip()
        if not rel or not anchor:
            bad.append("evidence[%d] 缺 path/anchor" % i); continue
        p = (Path(engine_root) / rel).resolve()
        try:
            p.relative_to(Path(engine_root).resolve())
        except ValueError:
            bad.append("evidence[%d] 越出引擎根" % i); continue
        if not p.is_file():
            bad.append("evidence[%d] 路径不存在 %s" % (i, rel)); continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            bad.append("evidence[%d] 不可读 %s" % (i, rel)); continue
        if not any(ch.isalnum() for ch in anchor) or anchor not in txt:
            bad.append("evidence[%d] anchor 未在 %s 命中" % (i, rel))
    return bad


def evaluate_row(row, entries, today, engine_root=None):
    """纯判定（可注入 today 做到期自证）：把登记册逐项投影到扫描行。"""
    engine_root = Path(engine_root or _engine_root())
    r = dict(row)
    if r.get("basis"):
        r.update({"status": "comment_basis", "disposition": "comment_" + str(r.get("tier")),
                  "basis_type": "comment_heuristic",
                  "disposition_reason": "原有 code/doc 注释绑定（粗筛已过）"})
        return r
    entry = entries.get("%s::%s" % (r["file"], r["name"])) if isinstance(entries, dict) else None
    if not entry:
        r.update({"status": "unresolved", "disposition": None,
                  "disposition_reason": "尚无逐项证据或 waiver 登记"})
        return r
    r.update({"owner": entry.get("owner"), "due": entry.get("due"), "action": entry.get("action"),
              "why": entry.get("why"), "basis_type": entry.get("basis_type"),
              "constant_role": entry.get("constant_role")})
    expected = entry.get("value")
    if expected is not None and str(expected) != str(r.get("value")):
        r.update({"status": "value_drift", "disposition": entry.get("disposition"),
                  "disposition_reason": "值已变（登记 %s ≠ 现行 %s），旧依据/waiver 不自动继承" %
                                        (expected, r.get("value"))})
        return r
    disp = entry.get("disposition")
    if disp in ("evidence", "not_a_threshold"):
        bad = _evidence_problems(entry.get("evidence"), engine_root)
        if bad:
            r.update({"status": "invalid_entry", "disposition": disp,
                      "disposition_reason": "; ".join(bad)[:180], "evidence": entry.get("evidence")})
        else:
            r.update({"status": "evidence" if disp == "evidence" else "not_a_threshold",
                      "disposition": disp, "evidence": entry.get("evidence"),
                      "disposition_reason": entry.get("why") or "证据引用可核"})
        return r
    if disp == "waiver":
        owner, due, action = (str(entry.get(k) or "").strip() for k in ("owner", "due", "action"))
        if not owner or len(due) != 10 or not action:
            r.update({"status": "invalid_entry", "disposition": "waiver",
                      "disposition_reason": "waiver 必须带 owner+due+action（挂账不是处置）"})
        elif due < str(today):
            r.update({"status": "expired_waiver", "disposition": "waiver",
                      "disposition_reason": "waiver 已于 %s 到期，自动失效并回到未处置" % due})
        else:
            r.update({"status": "waived", "disposition": "waiver",
                      "disposition_reason": "在期 waiver 至 %s：%s" % (due, entry.get("why") or "")})
        return r
    r.update({"status": "invalid_entry", "disposition": disp,
              "disposition_reason": "未知 disposition=%r（只认 evidence/not_a_threshold/waiver）" % disp})
    return r


def summarize(rows):
    counts = {}
    for r in rows:
        counts[r.get("status") or "raw"] = counts.get(r.get("status") or "raw", 0) + 1
    raw_none = [r for r in rows if not r.get("basis")]
    opens = [r for r in rows if r.get("status") in open_statuses]
    return {"total": len(rows), "raw_none": len(raw_none), "triaged_none": len(raw_none) - len(opens),
            "effective_unresolved": len(opens), "counts": counts,
            "tiers": {"code": sum(1 for r in rows if r.get("tier") == "code"),
                      "doc": sum(1 for r in rows if r.get("tier") == "doc"),
                      "none": len(raw_none)},
            "status": "PASS" if not opens else "WARN"}


def scan(root=None, today=None):
    try:
        import paths as _P
        _scripts = _P.eng("scripts")
        _engine = Path(_P.ENGINE_ROOT)
    except Exception:
        _scripts = DEFAULT_ROOT / "scripts"
        _engine = DEFAULT_ROOT
    root = Path(root or DEFAULT_ROOT)
    day = str(today or datetime.date.today().isoformat())
    entries = _read_registry(root)
    out = []
    for f in sorted(_scripts.glob("*.py")):
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = t.splitlines()
        for m in _CONST.finditer(t):
            ln = t.count("\n", 0, m.start())
            name = m.group(1)
            tier, ctx = _tier_of(lines, ln, name, root)
            row = {"file": f.name, "name": name, "line": ln + 1,
                   "value": m.group(0).split("=", 1)[1].strip()[:20],
                   "basis": tier != "none", "tier": tier, "ctx": ctx}
            out.append(evaluate_row(row, entries, day, _engine))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--today", default=None, help="覆盖判定日（只用于复核/自证，不落盘冒充今天）")
    a = ap.parse_args(argv)
    if a.selftest:
        ok, rows = selftest()
        for m, v in rows:
            print(("PASS" if v else "FAIL"), m)
        print("selftest", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    rows = scan(a.root, today=a.today)
    summary = summarize(rows)
    nob = [r for r in rows if r.get("status") in open_statuses]
    n_code = sum(1 for r in rows if r.get("tier") == "code")
    n_doc = sum(1 for r in rows if r.get("tier") == "doc")
    if a.write:
        payload = {"schema": 3, "role": "derived",
                   "why": "R301/R305 粗筛 + R372 逐项证据表/到期 waiver 读取；本文件只读登记册重算",
                   "day": a.today or datetime.date.today().isoformat(),
                   "n": len(rows), "no_basis": summary["raw_none"],
                   "tiers": {"code": n_code, "doc": n_doc, "none": summary["raw_none"]},
                   "summary": summary, "rows": rows}
        (Path(a.root) / "archive" / ".threshold-basis.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(dict({"total": len(rows), "no_basis": summary["raw_none"],
                               "tiers": {"code": n_code, "doc": n_doc, "none": summary["raw_none"]},
                               "summary": summary, "rows": nob}, ensure_ascii=False, indent=1)))
    else:
        print("阈值 %d 个｜粗筛 code绑定 %d / doc绑定 %d / 待逐项 %d｜逐项后：有效未处置 %d｜%s"
              % (len(rows), n_code, n_doc, summary["raw_none"], len(nob),
                 json.dumps(summary["counts"], ensure_ascii=False)))
        for r in nob[:20]:
            print("  - %s:%d %s = %s [%s] %s" % (r["file"], r["line"], r["name"], r["value"],
                                                r["status"], r.get("disposition_reason", "")))
    return 0


def selftest():
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    runtime = Path(__file__).resolve()
    eng = runtime.parent.parent
    base = {"file": "x.py", "name": "N", "value": "5", "basis": False, "tier": "none"}
    ev = [{"kind": "design", "path": "scripts/threshold_basis.py", "anchor": "def evaluate_row"}]
    a = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "waiver", "owner": "assistant",
                                        "due": "2027-03-31", "action": "补实测"}}, "2027-03-31", eng)
    rep(a["status"] == "waived", "在期 waiver（含到期当日）→ waived，不计未处置")
    b = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "waiver", "owner": "assistant",
                                        "due": "2027-03-31", "action": "补实测"}}, "2027-04-01", eng)
    rep(b["status"] == "expired_waiver", "到期次日自动失效→expired_waiver，无需手删")
    c = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "waiver", "owner": "",
                                        "due": "2027-03-31", "action": "x"}}, "2026-12-20", eng)
    rep(c["status"] == "invalid_entry", "waiver 缺 owner 无效")
    d = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "evidence",
                                        "evidence": ev}}, "2026-12-20", eng)
    rep(d["status"] == "evidence", "证据路径存在且 anchor 原文命中→evidence")
    e = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "evidence",
                                        "evidence": [{"kind": "design", "path": "scripts/x.py", "anchor": "nope"}]}}, "2026-12-20", eng)
    rep(e["status"] == "invalid_entry", "负例：证据路径/锚点落空→invalid_entry")
    f = evaluate_row(base, {"x.py::N": {"value": "6", "disposition": "waiver", "owner": "assistant",
                                        "due": "2099-01-01", "action": "x"}}, "2026-12-20", eng)
    rep(f["status"] == "value_drift", "值变了旧 waiver 不继承→value_drift")
    g = evaluate_row(base, {"x.py::N": {"value": "5", "disposition": "not_a_threshold",
                                        "evidence": ev}}, "2026-12-20", eng)
    rep(g["status"] == "not_a_threshold", "有证据的非阈值常量单独归类，不冒充阈值依据")
    h = evaluate_row({"file": "x.py", "name": "N", "value": "5", "basis": True, "tier": "code"},
                     {}, "2026-12-20", eng)
    rep(h["status"] == "comment_basis", "原粗筛已绑定的 code/doc 仍保留")
    return all(v for _, v in rows), rows


if __name__ == "__main__":
    sys.exit(main())
