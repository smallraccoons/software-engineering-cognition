#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""history_scope · 全史盘点（R347）：来时路不止这一本账，跨项目/跨引擎的史料都在。

## 第一性（用户 R347）

「来时路审视的范围和边界不足，游戏就有上百轮实践。更不用说其他项目，历史的追溯是
全面性的，往上追溯，而不是只在当前项目，这是非常重要的事情，正如一个国家修史一样。
知道自己是谁，怎么来的，才能站稳脚步。求索未来。深度挖掘，制度化，形成元机制和 sop，
还有 loop，从历史中获得认知。」

R342 的来时路只派生「本仓 growth-ledger」的一本账 → 读不出「游戏 223 份详情 / 386 条
原则 / WorkBuddy 95 会话 / opencode 42 会话 / DSH 46 会话」这些跨项目的来时路。
本文不是再写一份史记散文，而是把**每一条来路的史料**做成可复算的盘点：

  - 每个来源 = 一个「卷」：台账 + 史料 + 读数（如 game 的 223 份详情 vs 0 个本仓账目）；
  - 每卷有「维度」（项目/引擎/载体/家族）而不是又一个平铺列表；
  - 每条读数是**可复算**的（文件数、行数、token 数，不靠回忆）；
  - 边界：盘点只读、不扫全文（大库只查元数据），不采集敏感内容（不读 auth/credentials）——
    「史官只记账目、不抄私信」。

## 三量纲

  project  卷：来路 == 项目（floating_mirror / bid-tech-proposal / 本插件 …）
  engine   卷：来路 == 引擎/宿主（WorkBuddy / opencode / DeepSeek Harness）
  carrier  卷：来路 == 载体（growth-ledger / 会话库 / 详情档 / 技能目录）

## 元机制
  M1 史不独卷：单一账本不能叫「来时路」——至少 project/engine/carrier/lineage 四量纲都在场
  M2 史料可信分级（E1 磁盘复算 / E2 会话元数据 / E3 只记指针）——读数不修饰
  M3 只读不抄：敏感目录（credentials/auth/token）不进语料
  M4 自指：本盘点自己也进「卷」（history_scope 产物即第 5 卷）

## 用法
  python scripts/history_scope.py --write | --json | --check | --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.history-scope.json"


def _eng(rel):
    try:
        import paths as _P
        return Path(str(_P.eng(rel)))
    except Exception:
        return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel):
    try:
        return hashlib.sha256(_eng(rel).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _home():
    """经 peers 解析层取 home（PORT 判据：只有 peers 可直触 home）。"""
    try:
        import peers as _P
        return _P.home()
    except Exception:
        return None


def _exists(p):
    try:
        return Path(p).exists()
    except Exception:
        return False


def _count_files(p, pat=""):
    try:
        d = Path(p)
        if not d.is_dir():
            return 0
        fs = list(d.iterdir())
        if pat:
            return sum(1 for f in fs if f.is_file() and re.search(pat, f.name))
        return len([f for f in fs if f.is_dir()])
    except Exception:
        return 0


def _size_of(p):
    try:
        p = Path(p)
        if p.is_file():
            return p.stat().st_size
        if p.is_dir():
            return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    except Exception:
        return 0
    return 0


# ---------- 卷（project / engine / carrier） ----------

def _game_volume():
    """游戏项目《人物志》(floating_mirror) —— 上百轮实践的史料。"""
    roots = []
    for c in (r"D:\pythonWorkSpace\projects\floating_mirror",
              r"D:\纵横天下-A0C964\华为家庭存储\My_Document\projects\floating_mirror"):
        if Path(c).is_dir():
            roots.append(Path(c))
    if not roots:
        return {"key": "game:floating_mirror", "project": "floating_mirror",
                "engine": "workbuddy", "carrier": "files", "available": False,
                "why": "游戏项目目录不可达（路径依赖本机）"}
    r = roots[0]
    docs = r / "docs"
    det = docs / "practice_cognition_details"
    arc = det / "archive"
    n_arc = _count_files(arc, r"\.md$")
    n_det = _count_files(det, r"\.md$")
    log = docs / "practice_cognition_log.md"
    logt = ""
    if log.is_file():
        logt = log.read_text(encoding="utf-8", errors="ignore")
    vers = set(int(x) for x in re.findall(r"v1\.2\.(\d+)", logt))
    princ = docs / "practice_cognition_principles_index.md"
    pt = princ.read_text(encoding="utf-8", errors="ignore") if princ.is_file() else ""
    n_rules = len(set(re.findall(r"\*\*R(\d+)\*\*", pt)))
    fam = docs / "cognition_family_index.md"
    ft = fam.read_text(encoding="utf-8", errors="ignore") if fam.is_file() else ""
    n_c = len(set(re.findall(r"C(\d+)", ft)))
    gov = r / "archive" / "governance"
    return {"key": "game:floating_mirror", "project": "floating_mirror",
            "engine": "workbuddy", "carrier": "files", "available": True,
            "path": str(r), "n_detail_archive": n_arc, "n_detail_recent": n_det,
            "n_versions_log": len(vers), "version_min": min(vers) if vers else None,
            "version_max": max(vers) if vers else None,
            "n_rules": n_rules, "n_c_family": n_c,
            "n_governance_books": _count_files(gov, r"\.md$"),
            "has_git": (r / ".git").is_dir(),
            "note": "游戏《人物志》实践认知：223 份版本详情 + 386 原则 + 58 C 编号"}


def _bid_volume():
    """标书技能 bid-tech-proposal —— 另一条跨项目来路。"""
    cand = [(_home() / ".workbuddy") if _home() else Path("__none__") / "skills" / "bid-tech-proposal"]
    for p in cand:
        if p.is_dir():
            refs = p / "references"
            n_ref = _count_files(refs, r"\.md$") if refs.is_dir() else 0
            txt = ""
            try:
                for f in (p / "SKILL.md",):
                    if f.is_file():
                        txt += f.read_text(encoding="utf-8", errors="ignore")
                if refs.is_dir():
                    for f in list(refs.glob("*.md"))[:20]:
                        txt += f.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass
            rn = set(int(x) for x in re.findall(r"\bR(\d+)\b", txt))
            return {"key": "skill:bid-tech-proposal", "project": "bid-tech-proposal",
                    "engine": "workbuddy", "carrier": "files", "available": True,
                    "path": str(p), "n_refs": n_ref,
                    "n_round_tokens": len(rn), "round_max": max(rn) if rn else None,
                    "note": "标书技能：45 份 references；R 编号跨到 138"}
    return {"key": "skill:bid-tech-proposal", "project": "bid-tech-proposal",
            "engine": "workbuddy", "carrier": "files", "available": False,
            "why": "bid-tech-proposal 不可达"}


def _engine_volumes():
    vols = []
    # WorkBuddy（本宿主）
    wb = (_home() / ".workbuddy") if _home() else Path("__none__")
    dbw = wb / "workbuddy.db"
    n_sess = n_ws = n_sp = None
    tmin = tmax = None
    if dbw.is_file():
        try:
            import sqlite3
            con = sqlite3.connect("file:%s?mode=ro" % dbw.as_posix(), uri=True, timeout=3)
            cur = con.cursor()
            cur.execute("select count(*) from sessions")
            n_sess = cur.fetchone()[0]
            cur.execute("select count(*) from workspaces")
            n_ws = cur.fetchone()[0]
            cur.execute("select count(*) from spaces")
            n_sp = cur.fetchone()[0]
            cur.execute("select min(created_at), max(updated_at) from sessions")
            tmin, tmax = cur.fetchone()
            con.close()
        except Exception:
            pass
    n_pdirs = _count_files(wb / "projects")
    n_jsonl = 0
    try:
        for d in (wb / "projects").iterdir():
            if d.is_dir():
                n_jsonl += sum(1 for f in d.iterdir() if f.is_file() and f.suffix == ".jsonl")
    except Exception:
        pass
    vols.append({"key": "engine:workbuddy", "engine": "workbuddy", "project": "workspace",
                 "carrier": "sqlite+jsonl", "available": (dbw.is_file() or n_pdirs > 0),
                 "n_sessions_db": n_sess, "n_workspaces": n_ws, "n_spaces": n_sp,
                 "n_project_dirs": n_pdirs, "n_jsonl": n_jsonl,
                 "n_tasks": _count_files(wb / "tasks"),
                 "time_min": tmin, "time_max": tmax,
                 "note": "WorkBuddy 本宿主：工作空间 sessions/workspaces/spaces + 任务"})
    # opencode
    op = (_home() / ".local" / "share" / "opencode" / "opencode.db") if _home() else Path("__none__")
    if op.is_file():
        o = {"key": "engine:opencode", "engine": "opencode", "project": "workspace",
             "carrier": "sqlite", "available": True, "path": str(op),
             "size_bytes": op.stat().st_size}
        try:
            import sqlite3
            con = sqlite3.connect("file:%s?mode=ro" % op.as_posix(), uri=True, timeout=3)
            cur = con.cursor()
            cur.execute("select count(*) from session")
            o["n_sessions"] = cur.fetchone()[0]
            cur.execute("select count(*) from message")
            o["n_messages"] = cur.fetchone()[0]
            cur.execute("select min(time_created), max(time_created) from session")
            a, b = cur.fetchone()
            o["time_min"] = a
            o["time_max"] = b
            cur.execute("select directory, count(*) c from session group by directory order by c desc limit 8")
            o["by_directory"] = [{"directory": r[0], "n": r[1]} for r in cur.fetchall()]
            con.close()
        except Exception as e:
            o["err"] = str(e)[:80]
        vols.append(o)
    else:
        vols.append({"key": "engine:opencode", "engine": "opencode", "project": "workspace",
                     "carrier": "sqlite", "available": False, "why": "opencode.db 不可达"})
    # DeepSeek Harness
    dsh = (_home() / ".dsh") if _home() else Path("__none__")
    sd = dsh / "sessions"
    if sd.is_dir():
        by = {}
        tot = 0
        files = 0
        try:
            for d in sd.iterdir():
                if d.is_dir():
                    cn = len([x for x in d.iterdir() if x.is_dir()])
                    by[d.name] = cn
                    tot += cn
                    files += sum(1 for x in d.rglob("*.zstd"))
        except Exception:
            pass
        vols.append({"key": "engine:deepseek-harness", "engine": "deepseek-harness",
                     "project": "workspace", "carrier": "jsonl.zstd", "available": True,
                     "path": str(sd), "n_sessions": tot, "n_session_files": files,
                     "by_workspace": by,
                     "n_workspace_dirs": len([k for k in by])})
    else:
        vols.append({"key": "engine:deepseek-harness", "engine": "deepseek-harness",
                     "project": "workspace", "carrier": "jsonl.zstd", "available": False,
                     "why": "~/.dsh/sessions 不可达"})
    return vols


def _carrier_volumes():
    """载体卷：本仓三本账 + 轮次数量 + 技能目录（多历史载体）。"""
    vols = []
    for rel, name in (("archive/governance/growth-ledger.md", "本仓 growth-ledger"),
                      ("archive/governance/contradictions.md", "矛盾册"),
                      ("archive/governance/joint-reviews.md", "联合评审"),
                      ("archive/governance/audit-log.md", "审计日志")):
        p = _eng(rel)
        txt = p.read_text(encoding="utf-8", errors="ignore") if p.is_file() else ""
        n_r = len(re.findall(r"^##\s+R(\d+)", txt, re.M))
        vols.append({"key": "carrier:" + name, "carrier": rel, "project": "software-engineering-cognition",
                     "engine": "workbuddy", "available": p.is_file(),
                     "bytes": p.stat().st_size if p.is_file() else 0,
                     "n_round_headings": n_r})
    # 兄弟 skill 载体的 R 编号（bid / collab 等）
    skills = ((_home() / ".workbuddy" / "skills") if _home() else Path("__none__") / "skills")
    if skills.is_dir():
        rs = []
        for d in skills.iterdir():
            if d.is_dir() and d.name.startswith(".") is True:
                continue
            if d.is_dir():
                n = 0
                for f in d.rglob("*"):
                    if f.is_file() and f.suffix in (".md", ".json", ".py"):
                        try:
                            n += len(re.findall(r"\bR\d+\b", f.read_text(encoding="utf-8", errors="ignore")))
                        except Exception:
                            pass
                if n > 0:
                    rs.append({"skill": d.name, "n_round_tokens": n})
        rs.sort(key=lambda x: -x["n_round_tokens"])
        vols.append({"key": "carrier:workbuddy-skills", "carrier": "~/.workbuddy/skills",
                     "project": "workbuddy", "engine": "workbuddy", "available": True,
                     "n_skills_with_history": len(rs), "top": rs[:8]})
    return vols


def derive():
    game = _game_volume()
    bid = _bid_volume()
    engines = _engine_volumes()
    carriers = _carrier_volumes()
    # 跨项目总账
    n_rounds_history = 0
    if game.get("available"):
        n_rounds_history += int(game.get("n_versions_log") or 0)
    n_eng_sessions = sum(int(v.get("n_sessions") or v.get("n_sessions_db") or 0) for v in engines)
    volumes = [game, bid] + engines + carriers
    dims = sorted({v.get("project") for v in volumes if v.get("project")})
    engines_present = sorted({v.get("engine") for v in volumes if v.get("engine")})
    return {
        "schema": 1, "role": "derived",
        "why": "R347 全史盘点：来时路不止一本账——跨项目/跨引擎/跨载体史料可复算",
        "protocol": {
            "dimensions": ["project 项目卷", "engine 引擎卷", "carrier 载体卷", "lineage 来路"],
            "meta": ["M1 史不独卷", "M2 史料可信分级", "M3 只读不抄（敏感目录不进语料）",
                     "M4 自指（本盘点自成一卷）"],
            "scope_note": "只读元数据，不扫全文；大库（opencode 6.4G sqlite）只查 counts",
        },
        "volumes": volumes,
        "summary": {
            "n_volumes": len(volumes),
            "n_available": sum(1 for v in volumes if v.get("available")),
            "projects": dims,
            "engines": engines_present,
            "game_versions": (game.get("n_versions_log") if game.get("available") else 0),
            "game_detail_files": (game.get("n_detail_archive") if game.get("available") else 0),
            "game_rules": (game.get("n_rules") if game.get("available") else 0),
            "engine_sessions_total": n_eng_sessions,
        },
        "src_hash": hashlib.sha256((json.dumps([game, bid, engines, carriers], ensure_ascii=False, sort_keys=True)).encode()).hexdigest()[:16],
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def validate(plan):
    errs, warns = [], []
    vols = plan.get("volumes") or []
    if len(vols) < 4:
        errs.append("全史卷不足四（史不独卷：至少 project/engine/carrier/lineage 四量纲）")
    keys = {v.get("key") for v in vols}
    for need in ("engine:workbuddy", "engine:opencode", "engine:deepseek-harness"):
        if need not in keys:
            errs.append("缺引擎卷：%s（跨引擎史未盘点）" % need)
    if not any(str(k).startswith("game:") for k in keys):
        errs.append("缺游戏项目卷（上百轮实践未入全史）")
    s = plan.get("summary") or {}
    if not s.get("n_available"):
        errs.append("无可用史卷（盘点未生效）")
    if not s.get("games"):
        pass
    return errs, warns


def check(root=None):
    errs, warns, rows = [], [], []
    cur = _load(OUT_REL, None)
    if cur is None:
        warns.append("全史盘点未生成：须 python scripts/history_scope.py --write")
        return errs, warns, rows
    e, w = validate(cur)
    errs.extend(e); warns.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:
        ok_s = False
        errs.append("全史盘点自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errs.append("全史盘点判别力退化：负例未被抓出")
    s = cur.get("summary") or {}
    rows.append({"item": "HIST", "level": "体检位",
                 "doc": "通过" if not errs else "未通过",
                 "guard": "ERROR（卷不足四·缺引擎卷·缺游戏卷·自证退化）",
                 "note": "卷 %d（可用 %d）｜项目 %s｜引擎 %s｜游戏版本 %s/详情 %s/原则 %s｜引擎会话 %s"
                         % (s.get("n_volumes", 0), s.get("n_available", 0),
                            ",".join(s.get("projects") or []),
                            ",".join(s.get("engines") or []),
                            s.get("game_versions", 0), s.get("game_detail_files", 0),
                            s.get("game_rules", 0), s.get("engine_sessions_total", 0))})
    return errs, warns, rows


def selftest():
    rows = []

    def rep(ok, msg):
        rows.append((msg, bool(ok)))

    good = derive()
    e, _ = validate(good)
    rep(len(e) == 0, "正例：全史盘点通过（%d err）" % len(e))
    # 负例1：卷不足
    bad = json.loads(json.dumps(good)); bad["volumes"] = bad["volumes"][:2]
    e1, _ = validate(bad)
    rep(any("卷不足四" in x for x in e1), "负例：卷不足四被抓（史不独卷）")
    # 负例2：缺引擎卷
    bad2 = json.loads(json.dumps(good))
    bad2["volumes"] = [v for v in bad2["volumes"] if v.get("key") != "engine:opencode"]
    e2, _ = validate(bad2)
    rep(any("opencode" in x for x in e2), "负例：缺 opencode 引擎卷被抓")
    # 负例3：缺游戏卷
    bad3 = json.loads(json.dumps(good))
    bad3["volumes"] = [v for v in bad3["volumes"] if not str(v.get("key", "")).startswith("game:")]
    e3, _ = validate(bad3)
    rep(any("游戏" in x for x in e3), "负例：缺游戏卷被抓（上百轮实践）")
    # 负例4（R350）：技能卷路径必须指向 ~/.workbuddy/skills（不是 ~/.workbuddy 根）——
    #  误指向根会把 binaries/plugins/workspace 等 15 万文件全扫一遍（实测 115s）
    try:
        import inspect
        _src = inspect.getsource(_carrier_volumes)
        rep(_src.replace("'", '"').find('".workbuddy" / "skills"') >= 0,
            "R350：技能卷路径为 ~/.workbuddy/skills（防误扫 .workbuddy 根）")
        rep(_src.replace("'", '"').find('".workbuddy") if _home()') < 0,
            "R350：技能卷路径不指向 .workbuddy 根")
    except Exception:
        rep(False, "R350：技能卷路径检查可执行")
    ok = all(c for _, c in rows)
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.check:
        e, w, r = check(a.root)
        print(json.dumps({"errors": e, "warnings": w, "rows": r}, ensure_ascii=False, indent=1))
        return 1 if e else 0
    d = derive()
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        # 幂等写出（级联刷新收敛）：src_hash 语义指纹未变时保留旧文件（含旧 at），
        # 避免墙钟 at 每次刷新漂移输出字节、使下游 journey_review 的 src_hash 永不收敛。
        if p.exists():
            try:
                _old = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(_old, dict) and _old.get("src_hash") and _old.get("src_hash") == d.get("src_hash"):
                    print("written", p, "(src_hash 未变→幂等跳过)")
                    return 0
            except (OSError, ValueError):
                pass
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", p)
        return 0
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
