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
    python alloc_round.py --kind N --receipt-gap 290 \
        --root-cause "..." --fix-reference "..." --evidence "..."  # 开缺口消耗收据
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
    # R493 非实例修复：取号只数条目头身份（行首加粗 X-nnn 形态，与
    # parse_growth_entries/ENTRY_RE 精确同形——实测 1295 条零漏零误），不数
    # 散文引用。旧 pattern（词边界全文匹配）把正文里的边界测试示例（如
    # 「N-99999 仍 False」「N-377 不误配 N-3770」）当已占号，max 被推高，
    # 致跳号（实测 N-100000 事故）。events/claims 仍照计（在途号不回退），无新撞号风险。
    "N": (r"(?m)^[ \t]*(?:[-*][ \t]*)?[*][*]N-([0-9]+)", "references/growth-ledger.md", 0),
    "M": (r"(?m)^[ \t]*(?:[-*][ \t]*)?[*][*]M-([0-9]+)", "references/growth-ledger.md", 0),
    "D": (r"(?m)^[ \t]*(?:[-*][ \t]*)?[*][*]D-([0-9]+)", "references/growth-ledger.md", 0),
    "C": (r"(?m)^[ \t]*(?:[-*][ \t]*)?[*][*]C-([0-9]+)", "references/growth-ledger.md", 0),
    "R": (r"(?m)^[ \t]*(?:[-*][ \t]*)?[*][*]R-([0-9]+)", "references/growth-ledger.md", 0),
    # R493 JR 同族修复（完成 R-413 留尾）：JR 条目为标题形态（## JR-nnn），
    # 旧全文词边界匹配把散文 JR 引用当已占号；改标题式只数 ## JR-nnn 身份。
    # 实测标题 max=259 与全文 max 一致（next 不变）；加粗旧条目 156/157 低于 max 永不重发。
    "JR": (r"(?m)^#{1,6}[ \t]*JR-([0-9]+)", "references/joint-reviews.md", 3),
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


def receipt_gap(root, kind, num, root_cause, fix_reference, evidence,
                session="", domain=DEFAULT_DOMAIN):
    """R306 第一性改造：缺口消耗收据（gap_receipt 事件）。

    条目号前沿缺口是不可逆历史事实：台账已消耗该号，注册表却无 alloc 事件。
    收据诚实记录「发现并处置了该分歧」——不伪造 alloc 历史（伪造即污染唯一
    事实源），也不藏进侧册豁免（R306 用户审视：侧册豁免无结构无代价＝需求
    黑洞；缺口完全可知，属「可判但不可消除」而非「不可知」，不配豁免旗号）。

    R494 扩至轮次标题：round/JR 标题级「未取号写入」（collision_scan 标题体检）
    与条目号前沿同型同处置——台账已消耗该轮号而注册表无 alloc 事件时，唯一
    处置＝本收据（三要素强制照旧）。收据不伪造取号历史、不推进取号前沿
    （fresh_ids 只计 alloc 事件），消费端 collision_scan.split_unregistered
    每轮报数不静默。

    代价结构相对豁免反转（豁免的代价必须高于第一性解决的代价）：
    - 收据是注册表一等公民：root_cause/fix_reference/evidence 三要素强制，缺一 raise；
    - 已 alloc 的号拒绝开收据：已注册号无需收据（防滥用）；
    - 同 (kind,num) 重复收据拒绝：一号一收据，不变量守恒。
    """
    num = int(num)
    for _name, _val in (("root_cause", root_cause), ("fix_reference", fix_reference),
                        ("evidence", evidence)):
        if not (_val and str(_val).strip()):
            raise ValueError("收据三要素不齐：%s 缺失——收据的代价不得低于第一性解决的代价" % _name)
    for ev in read_events(root):
        if ev.get("kind") != kind:
            continue
        try:
            n = int(ev.get("num"))
        except (TypeError, ValueError):
            continue
        if n != num:
            continue
        if ev.get("event") == "alloc":
            raise ValueError("%s-%d 注册表已有 alloc 事件，无需收据（收据专供未注册号）" % (kind, num))
        if ev.get("event") == "gap_receipt":
            raise ValueError("%s-%d 已有 gap_receipt，不得重复开具（一号一收据）" % (kind, num))
    append_event(root, {
        "event": "gap_receipt", "kind": kind, "num": num,
        "domain": domain or DEFAULT_DOMAIN,
        "root_cause": str(root_cause).strip(),
        "fix_reference": str(fix_reference).strip(),
        "evidence": str(evidence).strip(),
        "session": session or os.environ.get("WB_SESSION_ID", ""),
        "ts": time.time(),
        "time": datetime.now().isoformat(timespec="seconds"),
    })
    return True


def selftest():
    """R493 取号 header-only 回归自证：散文引用不抬号、条目头（含列表/缩进/tab）
    计入、events/claims 仍计入（在途号不回退）。旧 bug：全文词边界匹配把散文里的
    边界示例（N-99999/N-3770）当已占号，max 被推高，致跳号（N-100000 事故）。"""
    import tempfile
    rows = []

    def rep(cond, msg):
        rows.append((msg, bool(cond)))

    NL = chr(10)
    TAB = chr(9)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        gov = root / "archive" / "governance"
        gov.mkdir(parents=True)
        ledger = NL.join([
            "## 轮次",
            "**N-1（R1·a）** body",
            "**N-2（R1·b）** body",
            "- **N-3（R1·c）** list form",
            "  **N-4（R1·d）** indented",
            "- " + TAB + "**N-5（R1·e）** tab after bullet",
            "**N-6（R1·f）** prose mentions N-99999 still False and N-3770 not matched",
        ]) + NL
        (gov / "growth-ledger.md").write_text(ledger, encoding="utf-8")
        ids, _ = fresh_ids(root, "N", ttl=7200)
        rep(ids == {1, 2, 3, 4, 5, 6}, "条目头全计入（含列表/缩进/tab 形态）")
        rep(99999 not in ids and 3770 not in ids,
            "散文边界示例 N-99999/N-3770 不计为已占号（旧 bug 会 max=99999）")
        rep(max(ids) + 1 == 7, "下一号=7（散文不抬号·不跳号）")
        append_event(root, {"event": "alloc", "kind": "N", "num": 9})
        ids2, _ = fresh_ids(root, "N", ttl=7200)
        rep(9 in ids2 and max(ids2) + 1 == 10, "alloc 事件仍计入（在途号不回退）")
        cd = claims_dir(root)
        (cd / "N-11.claim.json").write_text(
            json.dumps({"kind": "N", "num": 11, "ts": time.time()}), encoding="utf-8")
        ids3, _ = fresh_ids(root, "N", ttl=7200)
        rep(11 in ids3, "claim 文件仍计入")
        # JR 同族（R-414）：标题形态计入，散文 JR 引用不计
        jr = gov / "joint-reviews.md"
        jr.write_text(NL.join([
            "## 联合审查",
            "## JR-001（已归档）",
            "## JR-002（活跃）",
            "正文提到 JR-300 不存在、JR-157 是旧加粗形态",
        ]) + NL, encoding="utf-8")
        jids, jw = fresh_ids(root, "JR", ttl=7200)
        rep(jids == {1, 2} and jw == 3, "JR 标题形态计入（## JR-nnn·width=3）")
        rep(300 not in jids and 157 not in jids, "JR 散文引用不计为已占号（旧 bug 会 max=300）")
        rep(max(jids) + 1 == 3, "JR 下一号=3（散文不抬号）")
        # R494 轮次标题收据通道（与 R306 条目同型）：receipt_gap 不分 kind，
        # 三要素强制/已取号拒/一号一收据/收据不推进前沿对 round 同样生效。
        append_event(root, {"event": "alloc", "kind": "round", "num": 493})
        try:
            receipt_gap(root, "round", 493, "rc", "fx", "ev")
            rep(False, "已取号轮次号开收据须拒（防收据洗号通道）")
        except ValueError:
            rep(True, "已取号轮次号开收据须拒（防收据洗号通道）")
        try:
            receipt_gap(root, "round", 496, "", "fx", "ev")
            rep(False, "三要素不齐须拒（round 同受强制）")
        except ValueError:
            rep(True, "三要素不齐须拒（round 同受强制）")
        receipt_gap(root, "round", 492, "R492 审计标题未先取号即写入",
                    "collision_scan.split_unregistered 消费 gap_receipt（R494）",
                    "audit-log.md 标题行＋commit f60a288 证明轮次真实发生")
        rep(any(e.get("event") == "gap_receipt" and e.get("kind") == "round"
                and e.get("num") == 492 for e in read_events(root)),
            "未取号轮次号收据落注册表（R492 同型处置通道）")
        try:
            receipt_gap(root, "round", 492, "rc", "fx", "ev")
            rep(False, "同轮次号重复收据须拒（一号一收据）")
        except ValueError:
            rep(True, "同轮次号重复收据须拒（一号一收据）")
        ids4, _w4 = fresh_ids(root, "round", ttl=7200)
        rep(492 not in ids4, "收据不推进取号前沿（fresh_ids 只计 alloc 事件）")
    ok = all(v for _, v in rows)
    return ok, rows


def main():
    ap = argparse.ArgumentParser(description="多会话并发轮次/编号原子分配")
    ap.add_argument("--kind", choices=sorted(KIND_PATTERNS), default="round")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--ttl", type=int, default=7200, help="声明文件过期秒数（默认 7200）")
    ap.add_argument("--session", default="", help="会话标识（写进声明，便于溯源）")
    ap.add_argument("--domain", default=os.environ.get("WB_COGNITION_DOMAIN", DEFAULT_DOMAIN),
                    help="域列（复合索引第 1 列；号码仍全域单调，不按域重启）")
    ap.add_argument("--selftest", action="store_true",
                    help="R493 取号 header-only 回归自证（散文不抬号/条目头计入/事件声明仍计）")
    ap.add_argument("--release", type=int, help="释放指定编号的声明")
    ap.add_argument("--list", action="store_true", help="列出存活声明")
    ap.add_argument("--index", action="store_true", help="输出 append-only 取号注册表（领域+号码复合索引）")
    ap.add_argument("--receipt-gap", type=int, metavar="NUM",
                    help="对指定编号开缺口消耗收据（R306：条目号前沿缺口的唯一处置通道；"
                         "R494 扩至轮次标题未取号写入；三要素强制）")
    ap.add_argument("--root-cause", default="", help="收据三要素①：根因（为什么会发生）")
    ap.add_argument("--fix-reference", default="", help="收据三要素②：修复引用（哪个机制变更防再犯）")
    ap.add_argument("--evidence", default="", help="收据三要素③：证据（可核查的实测/核查记录）")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    width = KIND_PATTERNS[args.kind][2]
    if args.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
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
    if args.receipt_gap is not None:
        try:
            receipt_gap(root, args.kind, args.receipt_gap, args.root_cause,
                        args.fix_reference, args.evidence, args.session, args.domain)
        except ValueError as e:
            print("RECEIPT_REFUSED: %s" % e, file=sys.stderr)
            return 2
        print("RECEIPTED %s-%d" % (args.kind, args.receipt_gap))
        return 0
    n, w = alloc(root, args.kind, args.ttl, args.session, args.domain)
    print("%s-%s" % (args.kind, str(n).zfill(w)) if args.kind != "round" else str(n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
