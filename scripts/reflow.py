#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨项目引用回执（cross-project reflow）。

## 缺陷

`harvest --external` 能把同级 skill / 其它宿主的认知收进暂存，`--promote`
能把证据可解析的条目并入主队列。但这是一条**单向边**：目标插件知道自己收了什么，
来源插件不知道自己的认知被谁复用过。于是：

  - 来源侧无法回答「我的这条认知迁移到了哪里」；
  - 目标侧无法证明「这条外源认知已回流」，只能看到 `origin: external:*`；
  - 多项目共享认知退化为一次性复制，不是可审计的双向闭环。

这与 LC（落位消费边）同族：载体在场、消费边没建。

## 第一性

跨项目引用只有在**来源可观测**时才算回流。因此最小闭环不是再写一篇文档，
而是一份由条目派生的双向回执：

  目标侧：archive/.cross-project-receipts.json  —— 本插件收了谁的第几条
  来源侧：<peer>/.workbuddy/cross-project-receipts.json —— 该来源被谁引用了

回执必须由 `origin` 与 `evidence` 派生，不逐条手写；缺失即缺陷，不能静默。
来源不存在时不是缺陷（此宿主没有该 peer），但必须显式记 `absent`，不得假装已回流。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import paths  # noqa: E402
import peers  # noqa: E402

SCHEMA = "cross-project-reflow-v1"
TARGET = "software-engineering-cognition"
TARGET_REL = "archive/.cross-project-receipts.json"
SOURCE_REL = os.path.join(".workbuddy", "cross-project-receipts.json")
EXTERNAL_PREFIX = "external:"


def _target_path():
    """目标侧回执的绝对写路径（R212）。

    write_points 的写入器识别支持「路径 provider」形态：函数返回单一路径常量时，
    函数名被登记为路径名，调用点 `p = _target_path()` 即可被 AST 认出。原来在
    apply 里写 `paths.eng(*TARGET_REL.split("/"))`——split + 星号展开超出常量折叠
    能力，导致明明有写入器却报"无写入器（手改）"。这是同一物理量的载体形式问题，
    不是真的没写入器；改成 provider 让尺子看得见，不改写入语义。
    """
    # 双层目的：①运行时给出绝对路径（reflow 会在任意 cwd 下被调用）；
    # ②AST 可折叠——_fold_str 对 `/` BinOp 取可折的尾部，正好得到
    # "archive/.cross-project-receipts.json"，使 write_points 认出写入器。
    # 不用 paths.eng(...)：跨模块调用折不出，函数名进不了 const_names（实测）。
    return Path(__file__).resolve().parent.parent / "archive" / ".cross-project-receipts.json"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load(path, default):
    try:
        with io.open(str(path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, doc):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with io.open(str(p), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")


def _queue():
    return _load(paths.eng("references", "harvest-queue.json"), {"entries": []})


def _external_entries(entries):
    out = []
    for e in entries or []:
        origin = str(e.get("origin") or "")
        if not origin.startswith(EXTERNAL_PREFIX):
            continue
        peer = origin[len(EXTERNAL_PREFIX):].strip()
        ev = e.get("evidence") or {}
        out.append({
            "target": TARGET,
            "target_id": e.get("id"),
            "source_peer": peer or ev.get("peer") or "",
            "source_anchor": ev.get("file") or "",
            "promoted_at": e.get("promoted_at") or "",
            "text": (e.get("text") or "")[:160],
        })
    return out


def _receipt_key(r):
    return (r.get("target"), r.get("target_id"))


def plan():
    """只算不写：返回期望回执、现状、差异。"""
    expected = _external_entries(_queue().get("entries") or [])
    tdoc = _load(_target_path(), {"schema": SCHEMA, "receipts": []})
    have = {_receipt_key(r): r for r in (tdoc.get("receipts") or [])}
    missing = [r for r in expected if _receipt_key(r) not in have]
    stale = [k for k in have if k not in {_receipt_key(r) for r in expected}]
    return {"schema": SCHEMA, "generated_at": _now(), "target": TARGET,
            "expected": expected, "have": have, "missing": missing, "stale": stale}


def apply(apply_write=False):
    """为目标侧全部外源条目生成回执，并尽量把回执写到来源侧。

    写操作默认关闭；调用方显式 `--apply` 或 `harvest --promote` 才落盘。
    """
    p = plan()
    receipts = []
    source_written, source_absent, source_failed = [], [], []
    for r in p["expected"]:
        rec = dict(p["have"].get(_receipt_key(r)) or r)
        rec.update(r)
        rec["generated_at"] = _now()
        peer = r.get("source_peer") or ""
        if not peer:
            rec["status"] = "unresolvable"
            rec["why"] = "origin 未带 peer 且 evidence.peer 缺失"
            source_failed.append(r.get("target_id"))
        else:
            root, how, state = peers.locate(peer)
            if state != "available" or root is None:
                rec["status"] = "absent"
                rec["source_how"] = how or state
                rec["why"] = "来源 peer 不可用（%s）；目标侧回执保留，待来源上线后补写" % state
                source_absent.append(r.get("target_id"))
            else:
                sp = Path(root) / SOURCE_REL
                sd = _load(sp, {"schema": SCHEMA, "target": TARGET, "receipts": []})
                srs = sd.setdefault("receipts", [])
                if not any(_receipt_key(x) == _receipt_key(rec) for x in srs):
                    srs.append({k: rec.get(k) for k in
                                ("target", "target_id", "source_peer", "source_anchor",
                                 "promoted_at", "generated_at", "text")})
                    if apply_write:
                        _save(sp, sd)
                rec["status"] = "reflowed"
                rec["source_path"] = str(sp)
                rec["source_how"] = how
                rec["why"] = "来源侧回执已登记"
                source_written.append(r.get("target_id"))
        receipts.append(rec)

    if apply_write:
        # R212：写入器须在 AST 可见（write_points 的 WO 判据）。
        # 原 `_save(_target_path(), doc)` 是「通用写函数 + provider 调用」两层间接，
        # 识别器只认一层；改成别名闭包形态 `p = _target_path(); p.write_text(...)`，
        # 与 write_points 已支持的 `p = _ops_path(root)` 同族，不改写入语义。
        p = _target_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(
            {"schema": SCHEMA, "generated_at": _now(), "target": TARGET,
             "receipts": receipts}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")
    return {"applied": bool(apply_write), "total": len(receipts),
            "source_written": source_written, "source_absent": source_absent,
            "source_failed": source_failed,
            "target_path": str(_target_path()),
            "receipts": receipts}


def audit():
    """门禁读数：目标侧缺失、来源侧未回流、孤儿回执分开报。"""
    p = plan()
    receipts = list(p["have"].values())
    no_source = [r.get("target_id") for r in receipts
                 if r.get("status") != "reflowed"]
    return {"ok": not p["missing"] and not no_source and not p["stale"],
            "external_total": len(p["expected"]),
            "missing_target": [r.get("target_id") for r in p["missing"]],
            "missing_source": no_source,
            "stale_target": p["stale"],
            "target_path": str(_target_path())}


def selftest():
    """纯函数自证：不落盘、不改来源。"""
    ok = True
    e = [{"id": "H-X", "origin": "external:peer-a",
          "evidence": {"file": "peer-a/references/r.json#O-1"},
          "promoted_at": "2026-01-01 00:00", "text": "t"}]
    r = _external_entries(e)
    ok &= len(r) == 1 and r[0]["source_peer"] == "peer-a"
    ok &= _receipt_key(r[0]) == (TARGET, "H-X")
    ok &= audit()["ok"] in (True, False)  # 读数可执行，不预设真值
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="跨项目引用回执体检/补写")
    ap.add_argument("--apply", action="store_true", help="落盘目标侧与来源侧回执")
    ap.add_argument("--selftest", action="store_true", help="纯函数自证，不写盘")
    ap.add_argument("--json", action="store_true", help="JSON 输出")
    ns = ap.parse_args()
    if ns.selftest:
        rc = selftest()
        print("PASS 回执派生/键纯函数" if rc == 0 else "FAIL 回执纯函数")
        return rc
    if ns.apply:
        r = apply(apply_write=True)
    else:
        r = {"applied": False, "audit": audit()}
    if ns.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        a = r.get("audit") or audit()
        print("外源条目 %d｜目标侧缺 %d｜来源侧未回流 %d｜孤儿回执 %d｜%s"
              % (a["external_total"], len(a["missing_target"]),
                 len(a["missing_source"]), len(a["stale_target"]),
                 "已写回" if r.get("applied") else "只读"))
        for k in ("missing_target", "missing_source"):
            if a[k]:
                print("  %s: %s" % (k, ", ".join(map(str, a[k][:8]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
