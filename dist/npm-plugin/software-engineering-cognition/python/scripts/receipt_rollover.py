#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""receipt_rollover · R363 执行收据热/冷分层（P3 archive 净增非实例修复）。

第一性：执行收据是 append-only 证据，但不能每轮把全部历史 JSON 重新缩进写一遍。
缺陷量 = 热文件无限增长 × 每次动作全量重写。修法 = 按条数保留最近 KEEP 条热收据；
超出部分逐字节序列化(gzip)迁入 archive/cold/execution-receipts/，热文件用
嵌套指针 cold{dir, files, rotated, keep_last, total_receipts} 记账；不删除证据、
不改收据内容、不把原始历史塞进模型上下文。热文件原子替换，崩溃不吞半途状态。
"""
from __future__ import annotations
import gzip
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
HOT_REL = "archive/.execution-receipts.json"
COLD_DIR_REL = "archive/cold/execution-receipts"
KEEP_LAST = 500


def _atomic_write(path, data_bytes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def rollover_file(hot_path, cold_dir, keep_last=KEEP_LAST, now=None):
    """热收据文件 > keep_last 时，把最旧 n 条 gzip 到 cold_dir，只保留最近 keep_last。

    返回 summary dict；未超阈值返回 {"rotated":0,...} 且不写任何文件。
    """
    hot_path, cold_dir = Path(hot_path), Path(cold_dir)
    if not hot_path.is_file():
        return {"rotated": 0, "kept": 0, "total": 0, "reason": "no hot file"}
    d = json.loads(hot_path.read_text(encoding="utf-8"))
    recs = d.get("receipts") if isinstance(d, dict) else None
    if not isinstance(recs, list):
        raise ValueError("execution receipts 结构非法（receipts 非 list）")
    if len(recs) <= keep_last:
        return {"rotated": 0, "kept": len(recs), "total": len(recs), "reason": "below threshold"}
    old, keep = recs[:-keep_last], recs[-keep_last:]
    ts = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    raw = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in old).encode("utf-8")
    sha = hashlib.sha256(raw).hexdigest()[:16]
    cold_dir.mkdir(parents=True, exist_ok=True)
    cold = cold_dir / ("receipts-%s-%s.jsonl.gz" % (ts, sha))
    n = 1
    while cold.exists():  # 幂等/重名不覆盖已有冷证据
        cold = cold_dir / ("receipts-%s-%s-%d.jsonl.gz" % (ts, sha, n))
        n += 1
    # gzip mtime=0 让相同内容压缩字节稳定；单文件独立，不 append 旧 gzip member。
    with open(cold, "wb") as fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz:
            gz.write(raw)
    prev = d.get("cold") if isinstance(d.get("cold"), dict) else {}
    files = list(prev.get("files") or [])
    files.append(str(cold.relative_to(hot_path.parent.parent)).replace("\\", "/") if hot_path.parent.parent in cold.parents else str(cold))
    # 全量口径 = max(已记全量, 冷已rotated + 当前热实际条数)：可自愈历史 append 漏计。
    total = max(int(prev.get("total_receipts") or 0), int(prev.get("rotated") or 0) + len(recs))
    d["receipts"] = keep
    d["total_receipts"] = total
    d["cold"] = {"dir": str(prev.get("dir") or COLD_DIR_REL), "files": files,
                 "rotated": int(prev.get("rotated") or 0) + len(old),
                 "keep_last": keep_last, "total_receipts": total,
                 "policy": "hot keep_last receipts; older gzip jsonl in archive/cold/execution-receipts"}
    out = (json.dumps(d, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    _atomic_write(hot_path, out)
    return {"rotated": len(old), "kept": len(keep), "total": total,
            "cold_file": str(cold), "cold_bytes": cold.stat().st_size,
            "hot_bytes": len(out), "raw_bytes": len(raw), "sha": sha}


def rollover(root=None, keep_last=KEEP_LAST, dry=False, now=None):
    root = Path(str(root or ROOT))
    hot = root / HOT_REL
    cold_dir = root / COLD_DIR_REL
    if dry:
        try:
            d = json.loads(hot.read_text(encoding="utf-8"))
            n = len(d.get("receipts") or [])
        except Exception:
            n = 0
        return {"dry": True, "would_rotate": max(0, n - keep_last), "kept": min(n, keep_last), "total": n}
    return rollover_file(hot, cold_dir, keep_last=keep_last, now=now)


def reconcile_self_output(receipts, done, out_rel, sha_fn, receipt_path):
    """R372：执行器收尾自写输出后，仅校准 execute-all 自身 acl_refresh 的最终哈希。

    `execute-all` 末尾 scan(write=True) 会把新回执计入自身输出，导致子进程回执里的
    after 是写回执前的中间态。仅处理 rc=0 的 acl_refresh 其 OUT_REL 输出；其余动作
    的哈希不匹配必须保留为陈旧证据，不能借此掩盖漏依赖。返回被修正的 receipt id。
    """
    fixed = []
    for action, rc, rid in done:
        if action != "acl_refresh" or rc != 0:
            continue
        for rec in reversed(receipts.get("receipts", [])):
            if rec.get("id") == rid:
                final_h = sha_fn(out_rel)
                if (rec.get("after") or {}).get(out_rel) != final_h:
                    rec.setdefault("after", {})[out_rel] = final_h
                    rec["after_finalized_by"] = "execute-all post-scan (own output)"
                    receipt_path = Path(receipt_path)
                    receipt_path.write_text(json.dumps(receipts, ensure_ascii=False, indent=1) + "\n",
                                            encoding="utf-8")
                    fixed.append(rid)
                break
    return fixed


def reconcile_self_output_latest(receipts, out_rel, sha_fn, receipt_path,
                                 marker="--write post-derive (own output)"):
    """R493：裸重派生路径校准——把最后一条 rc=0 acl_refresh 收据的 after 定格到当前视图。

    与 R372 reconcile_self_output 同族语义（执行器自身输出收据的 after 追踪执行器
    终态），扩展到裸 --write 路径。决定性事实：acl_refresh 的 args 就是 ["--write"]
    （acl_actions.py:108）——裸重派生与动作是同一代码路径；源变后裸 --write 改写
    视图，旧收据 after 失配 → 假「缺有效收据」（R493 实测 quirk·恢复只能靠
    --execute acl_refresh）。校准纪律（与 R372 一致）：
    - 只校准 _executed 实检的那一条（action=acl_refresh∧rc=0 的最后一条）；
    - 其余动作的哈希不碰——不匹配必须保留为陈旧证据，不借此掩盖漏依赖；
    - 无此类收据什么都不做（不伪造执行记录·不建文件）；
    - 只重写收据文件、绝不动视图本身——外部篡改不经 --write，收据 after 停在
      最后执行器态，失配仍被 validate 抓出（tamper 检测不受损）。
    返回被修正的 receipt id 列表。
    """
    fixed = []
    latest = None
    for rec in receipts.get("receipts", []):
        if rec.get("action") == "acl_refresh" and rec.get("rc") == 0:
            latest = rec  # 列表序==追加序·最后一条即 _executed 所检（matches[-1]·同纪律）
    if latest is None:
        return fixed
    final_h = sha_fn(out_rel)
    if (latest.get("after") or {}).get(out_rel) != final_h:
        latest.setdefault("after", {})[out_rel] = final_h
        latest["after_finalized_by"] = marker
        _atomic_write(receipt_path,
                      (json.dumps(receipts, ensure_ascii=False, indent=1) + chr(10)).encode("utf-8"))
        fixed.append(latest.get("id"))
    return fixed


def selftest():
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))
    with tempfile.TemporaryDirectory(prefix="rr_test_") as td:
        root = Path(td)
        hot = root / HOT_REL
        recs = [{"id": "EX-x-%04d" % i, "action": "a", "rc": 0, "at": "2026-12-%02dT00:00:00+00:00" % (i % 28 + 1)} for i in range(12)]
        hot.parent.mkdir(parents=True, exist_ok=True)
        hot.write_text(json.dumps({"schema": 1, "receipts": recs}, ensure_ascii=False), encoding="utf-8")
        r1 = rollover(root=root, keep_last=5)
        d1 = json.loads(hot.read_text(encoding="utf-8"))
        rep(r1["rotated"] == 7 and len(d1["receipts"]) == 5 and d1["receipts"] == recs[-5:], "热文件只保最近5条且与原文相同")
        rep(d1.get("total_receipts") == 12 and d1["cold"]["rotated"] == 7, "total/cold.rotated 记账正确")
        cf = Path(r1["cold_file"])
        cold = [json.loads(x) for x in gzip.open(cf, "rt", encoding="utf-8").read().splitlines() if x.strip()]
        rep(cold == recs[:7], "冷存 gzip 完整还原被迁出的7条原文")
        rep(r1["cold_bytes"] < len(json.dumps(recs, ensure_ascii=False).encode()), "冷存压缩后小于原JSON")
        r2 = rollover(root=root, keep_last=5)
        rep(r2["rotated"] == 0 and len(list((root / COLD_DIR_REL).glob("*.gz"))) == 1, "未超阈值幂等：不再迁出、不重复写冷档")
        # 追加最多到阈值以下再看
        rep(d1["cold"]["files"], "cold.files 指针存在")
        # R493 reconcile_self_output_latest：裸 --write 路径校准（R372 同族·合成注入）
        def _final_sha(_p):
            return "FINAL_H"
        rp = root / "receipts_cal.json"
        # 案1：无收据 → 不做事不造假（不建文件）
        r1 = {"receipts": []}
        rep(reconcile_self_output_latest(r1, "view.json", _final_sha, rp) == []
            and not rp.exists(), "无acl收据→不做事（不伪造执行记录·不建文件）")
        # 案2：只校准最后一条 rc=0·更旧/他动作/rc=1 全保持原样
        recs2 = [
            {"id": "EX-acl_refresh-OLD", "action": "acl_refresh", "rc": 0,
             "after": {"view.json": "h_very_old"}},
            {"id": "EX-other-1", "action": "self_health_refresh", "rc": 0,
             "after": {"other.json": "stale_must_keep"}},
            {"id": "EX-acl_refresh-FAIL", "action": "acl_refresh", "rc": 1, "after": {}},
            {"id": "EX-acl_refresh-LATEST", "action": "acl_refresh", "rc": 0,
             "after": {"view.json": "h_old"}},
        ]
        r2 = {"receipts": recs2, "total_receipts": 4}
        fixed2 = reconcile_self_output_latest(r2, "view.json", _final_sha, rp)
        d2 = json.loads(rp.read_text(encoding="utf-8"))
        by_id = {x["id"]: x for x in d2["receipts"]}
        rep(fixed2 == ["EX-acl_refresh-LATEST"], "只校准最后一条rc=0的acl收据（_executed所检者）")
        rep(by_id["EX-acl_refresh-LATEST"]["after"]["view.json"] == "FINAL_H"
            and bool(by_id["EX-acl_refresh-LATEST"].get("after_finalized_by")),
            "after定格且标after_finalized_by（可追溯·非静默）")
        rep(by_id["EX-acl_refresh-OLD"]["after"]["view.json"] == "h_very_old",
            "更旧acl收据不碰")
        rep(by_id["EX-other-1"]["after"]["other.json"] == "stale_must_keep",
            "他动作不匹配保留为陈旧证据（不掩盖漏依赖）")
        rep(d2.get("total_receipts") == 4 and len(d2["receipts"]) == 4,
            "其余收据字段原样保留")
        # 案3：幂等·二次调用不重写
        r2b = json.loads(rp.read_text(encoding="utf-8"))
        rep(reconcile_self_output_latest(r2b, "view.json", _final_sha, rp) == [],
            "已校准→幂等（不重复重写）")
        # 案4：仅失败收据 → 不做事（_executed 不检 rc=1·不伪造校准）
        rp4 = root / "receipts_cal4.json"
        r4 = {"receipts": [{"id": "EX-acl_refresh-F", "action": "acl_refresh", "rc": 1, "after": {}}]}
        rep(reconcile_self_output_latest(r4, "view.json", _final_sha, rp4) == []
            and not rp4.exists(), "仅rc=1收据→不做事（失败收据非_executed所检）")
    ok = all(v for _, v in rows)
    return ok, rows


def main():
    import argparse
    ap = argparse.ArgumentParser(description="执行收据热/冷分层轮转")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--keep-last", type=int, default=KEEP_LAST)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        return 0 if ok else 1
    r = rollover(root=a.root, keep_last=a.keep_last, dry=a.dry)
    print(json.dumps(r, ensure_ascii=False) if a.json else
          "[receipt-rollover] rotated=%s kept=%s total=%s cold_bytes=%s hot_bytes=%s" %
          (r.get("rotated", r.get("would_rotate")), r.get("kept"), r.get("total"), r.get("cold_bytes"), r.get("hot_bytes")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
