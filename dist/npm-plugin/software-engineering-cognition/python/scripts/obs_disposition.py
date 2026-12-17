#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R292 观测处置册（obs_disposition）—— 观测读数的生命周期闭环（观测→处置→消解）。

第一性（R292）：用户指出「观测从 63 增到 74，如果没有消减机制，也会陷入另类的不处置」。
仓库已有 `warn-disposition`（warn 类四去向 obs/waived/closed/默认），但**观测类读数**
（dep_observe 观测率/空 16、meta 盲区 bidding:1、J.Phi 缺 1、dimension 候选、剩余工作…）
没有"去向"：只增不减、无 owner/due、无人认领。

观测读数≠缺陷，但**观测读数也要有生命周期**（否则=另一种只增不减的空转）：
  active    观测有效（读数是当前真实状态；有 owner 盯）
  accept    已知且接受（有理由，长期看）——须带 owner + why
  resolve   观测的「空」已判明原因（如 dep_observe 空 16 = 纯签名不读文件）→ 判明即结
  waive     已知暂不可消（带 due）
  close     已消（带 evidence 可核指针）

册子 `.obs-disposition.json`：条目 {id, obs(观测名), class, owner, due, why, evidence}。
门禁 check_obs_disposition：读观测读数台账，报「未处置的观测读数」数（不判红）。
"""
import json
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
BOOK = "archive/.obs-disposition.json"


def _j(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _eng_json(rel):
    """引擎资产（archive/.x.json）：由 paths.eng 定位（不在目标项目里→不 root 拼）。"""
    try:
        import sys as _s
        _s.path.insert(0, str(Path(__file__).resolve().parent))
        import paths as _paths
        return _j(_paths.eng("archive", rel))
    except Exception:
        return _j(DEFAULT_ROOT / "archive" / rel)


def book(root=None):
    root = Path(root or DEFAULT_ROOT)
    return _j(root / BOOK)


def readings(root=None):
    """当前观测读数（可复算的「观测面」清单）：从各派生件实地取值。"""
    root = Path(root or DEFAULT_ROOT)
    out = []
    # dep_observe 观测率
    try:
        d = _eng_json(".dep-observe.json")
        cs = d.get("criteria") or []
        obs = sum(1 for x in cs if x.get("reads"))
        out.append({"obs": "dep_observe", "value": "%d/%d" % (obs, len(cs)),
                    "detail": "%d 判据无实读（纯文本签名/未观测）" % (len(cs) - obs)})
    except Exception:
        pass
    # meta_domain 盲区
    try:
        d = _eng_json(".meta-domain.json")
        blind = d.get("blind_spots") or d.get("blind") or []
        out.append({"obs": "meta_domain", "value": len(blind), "detail": str(blind)[:80]})
    except Exception:
        pass
    # 剩余工作
    try:
        d = _eng_json(".remaining-work.json")
        op = sum(1 for i in (d.get("items") or []) if i.get("status") != "done")
        out.append({"obs": "remaining_work", "value": op, "detail": "open %d" % op})
    except Exception:
        pass
    # scale 进度条
    try:
        d = _eng_json(".scale-waivers.json")
        out.append({"obs": "scale_waivers", "value": len(d.get("waivers") or []),
                    "detail": "白名单文件数"})
    except Exception:
        pass
    return out


def check(root=None):
    root = Path(root or DEFAULT_ROOT)
    if not root:
        return [], [], []
    bk = book(root)
    entries = bk.get("entries") or {}
    rs = readings(root)
    unhandled = [r["obs"] for r in rs if r["obs"] not in entries]
    errors, warnings, rows = [], [], []
    if unhandled:
        warnings.append("观测处置：%d 个观测读数未入册（无 owner/去向）：%s"
                        % (len(unhandled), ", ".join(unhandled[:5])))
    # 逾期
    import datetime
    today = datetime.date.today().isoformat()
    for k, e in entries.items():
        if e.get("due") and e["due"] < today and e.get("class") != "close":
            warnings.append("观测处置：%s 逾期未收（due %s）" % (k, e["due"]))
    rows.append({"item": "OBS", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "WARN（观测未入册/逾期）；不判红",
                 "note": "观测处置册：%d 观测（入册 %d / 未入册 %d）"
                         % (len(rs), len(rs) - len(unhandled), len(unhandled))})
    return errors, warnings, rows


def write(entries=None, root=None):
    """写观测处置册（WO 要求有写入器）。entries 为 {obs: {class,owner,due,why,evidence}}。"""
    root = Path(root or DEFAULT_ROOT)
    b = book(root)
    if entries is not None:
        b["entries"] = entries
    b.setdefault("schema", 1)
    b.setdefault("why", "R292 观测处置册（观测→处置→消解）")
    (root / BOOK).write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    return b


def selftest():
    ok = True
    try:
        import tempfile
        tmp = Path(tempfile.mkdtemp())
        (tmp / "archive").mkdir()
        (tmp / "archive" / ".dep-observe.json").write_text(
            json.dumps({"criteria": [{"criterion": "x", "reads": ["a"]}]}), encoding="utf-8")
        (tmp / "archive" / ".obs-disposition.json").write_text(
            json.dumps({"entries": {}}), encoding="utf-8")
        e, w, r = check(tmp)
        ok = ok and any("观测读数未入册" in x for x in w)
        (tmp / "archive" / ".obs-disposition.json").write_text(
            json.dumps({"entries": {k: {"class": "active", "owner": "assistant", "why": "持续观测"}
                                    for k in ("dep_observe", "meta_domain", "remaining_work",
                                              "scale_waivers")}}), encoding="utf-8")
        e2, w2, r2 = check(tmp)
        ok = ok and not any("未入册" in x for x in w2)
    except Exception:
        ok = False
    return ok, []


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print("selftest", selftest()[0])
    else:
        print(json.dumps({"readings": readings(), "book": list((book().get("entries") or {}).keys())},
                         ensure_ascii=False, indent=1))
