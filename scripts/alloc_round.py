#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R39 并发轮次/编号原子分配器（多会话 append-only 共写守卫）。

问题：R36 由另一会话在本会话写作期间写入，占用同一编号组；append-only 虽未丢行，
但轮次号不再是单会话序列，JR 覆盖检查与引用指向随之漂移（第五次复发）。

判据量对齐：缺陷量＝「两个会话拿到同一个编号」，故守卫必须是**分配动作的原子性**，
不是「写完再检查重复」（检查与写入之间存在竞态窗口）。

实现：在 <root>/archive/.claims/ 下以 os.open(O_CREAT|O_EXCL) 原子创建声明文件；
编号从三本日志的既有最大值 + 声明文件中的预留值取 max。TTL 过期声明可清理
（默认 7200s；长于正常单轮写作，短于异常死锁残留）。

用法：
    python alloc_round.py --kind round            # 下一轮 R<n>（只输出数字）
    python alloc_round.py --kind N                # 下一编号 N-<n>
    python alloc_round.py --kind JR               # 下一编号 JR-<nnn>（补零到 3 位）
    python alloc_round.py --kind round --release 39   # 写完释放声明
    python alloc_round.py --kind round --list      # 列出存活声明
    python alloc_round.py --domain bid-hainan --kind round  # 带领域列的复合索引取号
    python alloc_round.py --index                 # 查 append-only 取号注册表
"""
import argparse
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

# R50 治理账本外置：取号须读真值（治理账本），不能读暖层指针而假绿。
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ledger_paths as _lp  # noqa: E402

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
# R44 复合索引：号码仍是全域单调（共享台账不能按域各自重启，否则裸号必然再碰撞），
# domain 只作为第二个索引列写入声明/注册表，供跨项目回归与定位查询。
DEFAULT_DOMAIN = "cognition-core"
REGISTRY_REL = Path("archive") / ".claims" / "allocations.jsonl"
KIND_PATTERNS = {
    # R224 非实例修复：账本自 R214 起用三级标题 `### R###` 分轮，原正则只认 `##`，
    # 于是取号器看不见 R214–R223，把已占用的 R215 当下一个号发出去（撞号）。
    # 缺陷量是「标题层级形态」而非某个具体轮号，故在正则这一产生层一次收口。
    "round": (r"^#{2,3}\s*R(\d+)\b", "references/growth-ledger.md", 0),
    "N": (r"\bN-(\d+)\b", "references/growth-ledger.md", 0),
    "M": (r"\bM-(\d+)\b", "references/growth-ledger.md", 0),
    "D": (r"\bD-(\d+)\b", "references/growth-ledger.md", 0),
    "C": (r"\bC-(\d+)\b", "references/growth-ledger.md", 0),
    "R": (r"\bR-(\d+)\b", "references/growth-ledger.md", 0),
    "JR": (r"\bJR-(\d+)\b", "references/joint-reviews.md", 3),
}


def claims_dir(root):
    d = root / "archive" / ".claims"
    d.mkdir(parents=True, exist_ok=True)
    return d


def registry_path(root):
    return root / REGISTRY_REL


def append_event(root, event):
    """append-only 取号事件；O_APPEND 单行写入，供复合索引与后验体检消费。"""
    p = registry_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False) + "\n"
    fd = os.open(str(p), os.O_CREAT | os.O_WRONLY | os.O_APPEND)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(line)


def read_events(root):
    p = registry_path(root)
    if not p.exists():
        return []
    rows = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(ln))
        except Exception:
            continue
    return rows


def fresh_ids(root, kind, ttl):
    pat, rel, width = KIND_PATTERNS[kind]
    ids = set()
    p = _lp.resolve(root, Path(rel).name)
    if p.exists():
        try:
            # R224 补根因：带 `^` 的正则必须 re.M，否则只匹配文件首行——
            # 这就是「改了标题层级正则仍发出旧号」的第二层原因（两个缺陷同族同处）。
            ids |= {int(x) for x in re.findall(pat, p.read_text(encoding="utf-8"), re.M)}
        except Exception:
            pass
    if kind == "round":
        # R38 等轮次也可能只在 audit-log 中出现，取并集防止两边不同步
        a = _lp.resolve(root, "audit-log.md")
        if a.exists():
            try:
                ids |= {int(x) for x in re.findall(r"^#{2,3}\s*R(\d+)\b", a.read_text(encoding="utf-8"), re.M)}
            except Exception:
                pass
    # 注册表是永久事实源：已分配过的号不得因声明释放/TTL 回收而重新出现。
    for ev in read_events(root):
        if ev.get("event") == "alloc" and ev.get("kind") == kind:
            try:
                ids.add(int(ev["num"]))
            except Exception:
                continue
    d = claims_dir(root)
    now = time.time()
    for f in d.glob("*.json"):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
            if rec.get("kind") != kind:
                continue
            age = now - float(rec.get("ts", 0))
            if age > ttl:
                f.unlink(missing_ok=True)   # TTL 回收死锁残留
                continue
            ids.add(int(rec["num"]))
        except Exception:
            continue
    return ids, width


def alloc(root, kind, ttl, session="", domain=DEFAULT_DOMAIN):
    ids, width = fresh_ids(root, kind, ttl)
    n = max(ids, default=0) + 1
    d = claims_dir(root)
    rec = {
        "kind": kind,
        "num": n,
        "domain": domain or DEFAULT_DOMAIN,
        "ts": time.time(),
        "time": datetime.now().isoformat(timespec="seconds"),
        "session": session or os.environ.get("WB_SESSION_ID", ""),
        "pid": os.getpid(),
        "token": uuid.uuid4().hex[:8],
    }
    while True:
        f = d / ("%s-%s.claim.json" % (kind, str(n).zfill(width or 1)))
        try:
            fd = os.open(str(f), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            # 竞态：另一会话刚占了这个号，重新读全集并后移
            ids, _ = fresh_ids(root, kind, ttl)
            if n not in ids:
                ids.add(n)
            n = max(ids) + 1
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False)
        # R46 统一层间操作契约：L2→L1 分配写入经 LayerOps 鉴权留痕。
        # 此时 claim 文件已落盘（token 生效），token 校验可命中。
        # 优雅降级：新机制叠加不破坏既有并发原子性；失败只输出不阻断（读取侧 gate 体检）。
        try:
            from layer_ops import write as _layer_write
            _layer_write("alloc_round", "L2", "L1", "alloc",
                         {"kind": kind, "num": n, "domain": rec["domain"]},
                         root=root, token=rec["token"],
                         authority="alloc_round.alloc R46")
        except Exception as _le:
            print("WARN LayerOps 留痕失败（不阻断分配）：%s" % _le, file=sys.stderr)
        ev = dict(rec)
        ev["event"] = "alloc"
        append_event(root, ev)
        return n, width


def release(root, kind, num, width=0):
    f = claims_dir(root) / ("%s-%s.claim.json" % (kind, str(num).zfill(width or 1)))
    if not f.exists():
        return False
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        rec = {}
    f.unlink()
    append_event(root, {
        "event": "release", "kind": kind, "num": num,
        "domain": rec.get("domain", DEFAULT_DOMAIN), "token": rec.get("token", ""),
        "ts": time.time(), "time": datetime.now().isoformat(timespec="seconds"),
    })
    return True


def main():
    ap = argparse.ArgumentParser(description="多会话并发轮次/编号原子分配")
    ap.add_argument("--kind", choices=sorted(KIND_PATTERNS), default="round")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--ttl", type=int, default=7200, help="声明文件过期秒数（默认 7200）")
    ap.add_argument("--session", default="", help="会话标识（写进声明，便于溯源）")
    ap.add_argument("--domain", default=os.environ.get("WB_COGNITION_DOMAIN", DEFAULT_DOMAIN),
                    help="域列（复合索引第 1 列；号码仍全域单调，不按域重启）")
    ap.add_argument("--release", type=int, help="释放指定编号的声明")
    ap.add_argument("--list", action="store_true", help="列出存活声明")
    ap.add_argument("--index", action="store_true", help="输出 append-only 取号注册表（领域+号码复合索引）")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    width = KIND_PATTERNS[args.kind][2]
    if args.index:
        rows = [e for e in read_events(root) if not args.kind or e.get("kind") == args.kind]
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    if args.list:
        d = claims_dir(root)
        rows = []
        for f in sorted(d.glob("*.json")):
            try:
                rows.append(json.loads(f.read_text(encoding="utf-8")))
            except Exception:
                pass
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if args.release is not None:
        ok = release(root, args.kind, args.release, width)
        print("RELEASED" if ok else "NOT_FOUND")
        return 0 if ok else 1
    n, w = alloc(root, args.kind, args.ttl, args.session, args.domain)
    print("%s-%s" % (args.kind, str(n).zfill(w)) if args.kind != "round" else str(n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
