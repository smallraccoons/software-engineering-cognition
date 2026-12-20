#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""history_timeline · 全史时间线（R349，L2 层）：把三编辑器 + 游戏 + 本仓的事件按日期合并成一条时间轴。

## 第一性（用户 R347/R349）
「主要是从这三个编辑器是实践的主要场所，在三个中找到以前事件记录，按照时间线梳理，才算真实
挖掘到来时路。注意任务比较庞大，可能要分层次。」R347 做了 L1 卷盘点（有什么史料）；本模块做
L2 时间线：把各卷的事件（日期×来源×标题×指针）合并排序，得到「何时发生了什么」的可复算年表。

## 源（可复算，不手填）
  1 游戏 floating_mirror：practice_cognition_log*.md 的 `| v1.2.N | YYYY-MM-DD | ...` 行 → 版本事件
  2 本插件：governance/audit-log.md `## Rn · YYYY-MM-DD · 标题` → 轮次事件；
           growth-ledger `## Rn 标题（YYYY-MM-DD）` 兜底
  3 WorkBuddy：~/.workbuddy/workbuddy.db sessions(title, created_at) → 会话事件
  4 opencode：~/.local/share/opencode/opencode.db session(title, time_created) → 会话事件
  5 DeepSeek Harness：~/.dsh/sessions/<ws>/<sid>/ → 无元数据（仅计数），不编标题

## 边界
  · 只读元数据（标题/时间），不抓正文；敏感不触。
  · 时间戳由源数据库给（ms→date）；缺失日期的事件标 date=None 不排序（单独列 unknown）。
  · 同一事件可能跨源（如游戏版本 ↔ 观察轮次）——不去重（不同来源）、不合并语义。
  · 语义主叙事（「这些事件说明了什么」）属 META/MANUAL，本模块只出年表。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

OUT_REL = "archive/.history-timeline.json"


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
    try:
        import peers as _P
        return _P.home()
    except Exception:
        return None


def _ms_date(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return None


def _game_events():
    h = _home()
    import os as _os
    _env = _os.environ.get("COGNITION_FLOATING_MIRROR_DOCS", "")
    cands = [Path(_env)] if _env else []
    # R364：去掉作者机器绝对路径默认值（实例泄漏 H2）。默认只用相对引擎根的兄弟项目
    # 约定 `../projects/floating_mirror/docs`；其它布局由已声明的环境变量 A/B 注入。
    cands.append(Path(__file__).resolve().parent.parent.parent / "projects" / "floating_mirror" / "docs")
    for _var in ("COGNITION_FLOATING_MIRROR_DOCS_A", "COGNITION_FLOATING_MIRROR_DOCS_B"):
        _v = _os.environ.get(_var, "")
        if _v:
            cands.append(Path(_v))
    docs = next((c for c in cands if c and c.is_dir()), None)
    if docs is None:
        return []
    out = []
    seen = set()
    files = list(docs.glob("practice_cognition_log*.md"))
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in re.finditer(r"v1\.2\.(\d+)\s*\|\s*(\d{4}-\d{2}-\d{2})\s*\|([^\n]*)", t):
            ver, day, rest = m.group(1), m.group(2), m.group(3)
            if ver in seen:
                continue
            seen.add(ver)
            title = re.sub(r"[*|]", "", rest).strip()[:80]
            out.append({"date": day, "source": "game:floating_mirror", "kind": "version",
                        "title": "v1.2.%s %s" % (ver, title), "ref": "v1.2.%s" % ver})
    return out


def _plugin_events():
    out = []
    al = _eng("archive/governance/audit-log.md")
    if al.exists():
        for m in re.finditer(r"(?m)^##\s+R(\d+)\s*·\s*(\d{4}-\d{2}-\d{2})\s*·\s*([^\n]*)", al.read_text(encoding="utf-8", errors="ignore")):
            out.append({"date": m.group(2), "source": "plugin:software-engineering-cognition",
                        "kind": "round", "title": "R%s %s" % (m.group(1), m.group(3).strip()[:70]),
                        "ref": "R%s" % m.group(1)})
    gl = _eng("archive/governance/growth-ledger.md")
    have = {e["ref"] for e in out}
    if gl.exists():
        for m in re.finditer(r"(?m)^##\s+R(\d+)[^\n]*?(\d{4}-\d{2}-\d{2})[^\n]*$", gl.read_text(encoding="utf-8", errors="ignore")):
            if ("R" + m.group(1)) in have:
                continue
            out.append({"date": m.group(2), "source": "plugin:software-engineering-cognition",
                        "kind": "round", "title": "R%s" % m.group(1), "ref": "R%s" % m.group(1)})
    return out


def _workbuddy_events():
    h = _home()
    db = (h / ".workbuddy" / "workbuddy.db") if h else None
    if not db or not db.is_file():
        return []
    out = []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True, timeout=3)
        cur = con.cursor()
        cur.execute("select title, created_at from sessions order by created_at")
        for title, ts in cur.fetchall():
            out.append({"date": _ms_date(ts), "source": "engine:workbuddy", "kind": "session",
                        "title": (title or "(无标题)")[:70], "ref": "wb:%s" % ts})
        con.close()
    except Exception as e:  # noqa: BLE001
        out.append({"date": None, "source": "engine:workbuddy", "kind": "error",
                    "title": str(e)[:60], "ref": ""})
    return out


def _opencode_events():
    h = _home()
    db = (h / ".local" / "share" / "opencode" / "opencode.db") if h else None
    if not db or not db.is_file():
        return []
    out = []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True, timeout=5)
        cur = con.cursor()
        cur.execute("select title, time_created from session order by time_created")
        for title, ts in cur.fetchall():
            out.append({"date": _ms_date(ts), "source": "engine:opencode", "kind": "session",
                        "title": (title or "(无标题)")[:70], "ref": "oc:%s" % ts})
        con.close()
    except Exception as e:  # noqa: BLE001
        out.append({"date": None, "source": "engine:opencode", "kind": "error",
                    "title": str(e)[:60], "ref": ""})
    return out


def _dsh_events():
    h = _home()
    sd = (h / ".dsh" / "sessions") if h else None
    if not sd or not sd.is_dir():
        return []
    out = []
    try:
        for d in sorted(sd.iterdir()):
            if not d.is_dir():
                continue
            n = len([x for x in d.iterdir() if x.is_dir()])
            out.append({"date": None, "source": "engine:deepseek-harness", "kind": "workspace",
                        "title": "%s（%d 会话，无元数据）" % (d.name[:50], n), "ref": "dsh:%s" % d.name[:40]})
    except Exception:
        pass
    return out


def build(root=None):
    events = _game_events() + _plugin_events() + _workbuddy_events() + _opencode_events() + _dsh_events()
    dated = sorted([e for e in events if e.get("date")], key=lambda x: (x["date"], x["source"]))
    undated = [e for e in events if not e.get("date")]
    by_src = {}
    for e in events:
        by_src.setdefault(e["source"], 0)
        by_src[e["source"]] += 1
    dates = [e["date"] for e in dated]
    # 按月桶
    by_month = {}
    for e in dated:
        m = e["date"][:7]
        by_month[m] = by_month.get(m, 0) + 1
    return {
        "schema": 1, "role": "derived",
        "why": "R349 L2 时间线：三编辑器会话 + 游戏版本 + 本插件轮次，按日期合并成一条可复算年表",
        "protocol": {
            "layer": "L2 时间线（L1 卷盘点见 history_scope；L3 母认知提炼待续）",
            "sources": ["game:floating_mirror", "plugin:software-engineering-cognition",
                        "engine:workbuddy", "engine:opencode", "engine:deepseek-harness"],
            "boundary": "只读元数据（标题/时间），不抓正文；同事件跨源不去重；语义主叙事属 META/MANUAL",
        },
        "events": dated,
        "n_events": len(dated),
        "n_undated": len(undated),
        "by_source": by_src,
        "by_month": dict(sorted(by_month.items())),
        "first": dates[0] if dates else None,
        "last": dates[-1] if dates else None,
        "undated": undated[:20],
        "src_hash": _sha("archive/governance/audit-log.md") + _sha("archive/governance/growth-ledger.md"),
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def validate(plan):
    errors, warnings = [], []
    if (plan.get("n_events") or 0) < 10:
        errors.append("时间线事件不足 10（三编辑器/游戏/插件事件未汇齐）")
    srcs = set(plan.get("by_source") or {})
    for need in ("engine:workbuddy", "engine:opencode", "engine:deepseek-harness",
                 "game:floating_mirror", "plugin:software-engineering-cognition"):
        if need not in srcs:
            warnings.append("时间线缺源：%s" % need)
    if not plan.get("first") or not plan.get("last"):
        errors.append("时间线首/末日期为空")
    return errors, warnings


def selftest():
    rows = []

    def rep(ok, m):
        rows.append((m, bool(ok)))

    # R364：自证的合成正例不得依赖宿主外部语料（隔离副本无 floating_mirror docs →
    # build() 事件不足10 → 正例失败被误报「负例未抓出」）。用 validate 的最小 I/O 纯样本。
    good = {"n_events": 12, "first": "2026-01-01", "last": "2026-12-19",
            "by_source": {k: 1 for k in ("engine:workbuddy", "engine:opencode",
                                          "engine:deepseek-harness", "game:floating_mirror",
                                          "plugin:software-engineering-cognition")}}
    e, _ = validate(good)
    rep(len(e) == 0, "正例：时间线通过（%d err, %d events）" % (len(e), good["n_events"]))
    bad = json.loads(json.dumps(good)); bad["n_events"] = 3
    e1, _ = validate(bad)
    rep(any("不足 10" in x for x in e1), "负例：事件不足10被抓")
    bad2 = json.loads(json.dumps(good)); bad2["first"] = None
    e2, _ = validate(bad2)
    rep(any("首/末日期" in x for x in e2), "负例：无日期被抓")
    # 负例：缺源 WARN
    bad3 = json.loads(json.dumps(good)); bad3["by_source"].pop("engine:opencode", None)
    _, w3 = validate(bad3)
    rep(any("engine:opencode" in x for x in w3), "负例：缺源 WARN 点名")
    ok = all(c for _, c in rows)
    return ok, rows


def check(root=None):
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL, None)
    if cur is None:
        warnings.append("全史时间线未生成：须 python scripts/history_timeline.py --write")
        return errors, warnings, rows
    e, w = validate(cur)
    errors.extend(e); warnings.extend(w)
    try:
        ok_s, _ = selftest()
    except Exception as ex:  # noqa: BLE001
        ok_s = False
        errors.append("全史时间线自证不可执行：%s" % str(ex)[:80])
    if not ok_s:
        errors.append("全史时间线判别力退化：负例未被抓出")
    rows.append({"item": "TLN", "level": "体检位", "doc": "通过" if not errors else "未通过",
                 "guard": "ERROR（事件<10·无日期·自证退化）；缺源 WARN",
                 "note": "事件 %d（undated %d）｜源 %s｜首末 %s → %s｜月桶 %d"
                         % (cur.get("n_events", 0), cur.get("n_undated", 0),
                            json.dumps(cur.get("by_source") or {}, ensure_ascii=False),
                            cur.get("first"), cur.get("last"), len(cur.get("by_month") or {}))})
    return errors, warnings, rows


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
    d = build()
    if a.write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print("written", p)
        return 0
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
