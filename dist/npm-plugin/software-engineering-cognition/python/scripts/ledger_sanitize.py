#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ledger_sanitize.py — 机制化脱敏通道（首跑 2026-12-17，用户裁定）

背景与裁定链：
- R195/C-162 隔离原则：个人数据不进共享面（仓内跟踪文件/收割队列/账本/用户级 skill 目录）。
- 隔离越界审计发现共享面承载任务特定案例数据（真实人名）；用户裁定：
  ① skill 面 → 角色占位替换（已单独完成）；② 账本面 → 机制化脱敏通道（本模块）。
- 补充裁定：认知插件本身的审视语境拥有绝对权限（插件域内任何载体的处置权）。

通道纪律（对齐 ledger_append 的链纪律，差异点=唯一授权的原位替换）：
1. 私存规则表（archive/.sanitize-rules.json，gitignored，不进分发包）持
   真名→占位映射；**本模块不含任何真名**——通道自身不得成为新的泄漏面。
2. 前置校验：chain_status 对目标账本无 bad（fail-closed；有 bad 即拒绝执行）。
3. 替换规则为显式清单＋预期命中数；任一规则命中数不符 → 中止，不落盘。
   全量规则先在内存验算通过，才开始任何写盘（两阶段：验算→落盘）。
4. 文末追加更正块（不含真名；记依据、授权、替换范围与链声明）。
5. 写转移链记录 {book, at, prev_len, prev_sha, post_len, post_sha,
   actor=ledger_sanitize}；post_len >= prev_len 由构造保证（占位文本更长＋更正块）。
   链校验器只验每本书末条合格记录（ledger_paths.chain_status），故转移后
   完整性由新末条承接；旧末条的前缀 sha 因原位替换失效一事，由更正块显式声明，
   不冒充链连续。
6. LayerOps.write(L2→L1, verb=ledger_sanitize) 审计留痕，authority 字段携裁定原文。
7. 复验：chain_status PASS ＋ token 全扫描零命中；任一失败 → 报失败，不造假达标。

边界：本模块只处理三本账本。收割队列（harvest-queue.json）与 skill 文件各有
通道：队列属收割流水线暂存面，skill 面本轮已人工占位替换并经用户裁定。
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
DEFAULT_ROOT = SCRIPT_DIR.parent

CORRECTION_HEADER = "## 脱敏更正登记（2026-12-17 · 机制化脱敏通道 · 首跑）"

CORRECTION_BODY = """
本登记为机制化脱敏通道的执行记录，不含任何真实人名。

- 依据：R195/C-162 隔离原则（个人数据不进共享面）。
- 授权：用户裁定 2026-12-17——①skill 面真名→角色占位替换；②账本真名→机制化
  脱敏通道；补充裁定：认知插件本身的审视语境拥有绝对权限。
- 执行内容：对本账本前缀内 R309 人际构局案例条目中的真名引用做原位脱敏替换
  （身份映射全名与案例语境单字姓氏引用 → 角色占位 甲/乙；甲=台前当事人，
  乙=隐身操盘当事人）。案例结构、判据内容与结论演化路径不变。
- 映射表私存于 archive/.sanitize-rules.json（gitignored，不进分发包）；
  共享面真名零残留。
- 链声明：本次执行写转移链记录（actor=ledger_sanitize）。原位替换使 prev_len
  之前的旧链锚前缀 sha 失效，链完整性自本记录起由新链锚承接；旧锚不删除、
  不篡改，其失效性由本块显式声明。
"""


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def load_rules(rules_path):
    p = Path(rules_path)
    if not p.exists():
        return None, ["规则表不存在：%s" % p]
    try:
        cfg = json.loads(io.open(str(p), encoding="utf-8").read())
    except Exception as e:
        return None, ["规则表解析失败：%s" % e]
    for k in ("tokens", "rules"):
        if k not in cfg or not cfg[k]:
            return None, ["规则表缺字段或为空：%s" % k]
    for r in cfg["rules"]:
        for k in ("file", "old", "new", "count"):
            if k not in r:
                return None, ["规则缺字段 %s：%r" % (k, r)]
        if r["old"] == r["new"]:
            return None, ["规则 old==new：%r" % r]
        # 替换产物必须零残留：new 绝不得含任何 token。
        for tk in cfg["tokens"]:
            if tk in r["new"]:
                return None, ["规则 new 含真名 token：%s（替换产物必须零残留）" % tk]
    return cfg, []


def precheck_chain(root, books):
    from ledger_paths import chain_status
    ok, st = chain_status(root)
    issues = []
    if ok is None:
        issues.append("无链锚（账本未接入链），拒绝执行：%s" % st.get("note"))
        return issues, st
    if not ok:
        issues.extend(["链前置校验失败：%s" % b for b in (st.get("bad") or [])])
    for b in books:
        if b not in (st.get("books") or []):
            issues.append("链中无账本记录：%s" % b)
    return issues, st


def compute_edits(root, cfg):
    """全量规则内存验算（不写盘）。同一文件多条规则按序叠加。
    返回 (edits, issues)：edits={relpath: (orig_bytes, new_text)}。"""
    edits = {}
    issues = []
    texts = {}
    for r in cfg["rules"]:
        rel = r["file"]
        fp = Path(root) / rel
        if not fp.exists():
            issues.append("目标文件不存在：%s" % rel)
            continue
        if rel not in texts:
            # newline='' 保留原始行尾（账本为 100% CRLF；文本模式读取会规范化
            # 成 LF，写回即整本缩水——链锚按字节校验，缩水即判截断）
            texts[rel] = io.open(str(fp), encoding="utf-8", newline="").read()
            edits[rel] = (fp.read_bytes(), None)
        text = texts[rel]
        n = text.count(r["old"])
        if n != r["count"]:
            issues.append("规则命中数不符：%s 条目 %s 预期 %d 实际 %d"
                          % (rel, r.get("entry", "?"), r["count"], n))
            continue
        texts[rel] = text.replace(r["old"], r["new"])
        edits[rel] = (edits[rel][0], texts[rel])
        print("  [替换] %s · %s · %d 处" % (rel, r.get("entry", "?"), n))
    # 有规则未达命中数的文件不得进入落盘阶段（fail-closed）
    failed = set()
    for i in issues:
        if "命中数不符" in i or "不存在" in i:
            failed.add(i.split("：")[1].split(" ")[0])
    for rel in failed:
        edits.pop(rel, None)
    return edits, issues


def build_final(root, rel, new_text):
    """替换文本＋更正块 → (target_path, pre_bytes, post_bytes, chain_rec)。"""
    from ledger_paths import resolve
    book = rel.split("/")[-1]
    target = resolve(root, book)
    pre = target.read_bytes()
    # 行尾约定跟随原文件：CRLF 主导则更正块与分隔符同用 CRLF（账本为 100% CRLF）
    nl = "\r\n" if b"\r\n" in pre[:4096] else "\n"
    tail = pre[-8:] if pre else b""
    if tail.endswith((nl + nl).encode("utf-8")):
        sep = ""
    elif tail.endswith(nl.encode("utf-8")):
        sep = nl
    else:
        sep = nl + nl
    block_text = (CORRECTION_HEADER + "\n" + CORRECTION_BODY).replace("\n", nl)
    block = block_text.encode("utf-8")
    # post 的基是替换后新文本＋更正块；pre（链锚 prev）是替换前字节
    post_full = new_text.encode("utf-8") + sep.encode("utf-8") + block
    rec = {"book": book,
           "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "prev_len": len(pre), "prev_sha": _sha(pre),
           "post_len": len(post_full), "post_sha": _sha(post_full),
           "actor": "ledger_sanitize"}
    return target, pre, post_full, rec


def append_chain(root, rec):
    from ledger_paths import resolve
    # 链文件与被改账本同目录（与 ledger_append 同口径：target.parent/.append-chain.jsonl）
    chain = Path(root) / "archive" / "governance" / ".append-chain.jsonl"
    with io.open(str(chain), "a", encoding="utf-8") as ch:
        ch.write(json.dumps(rec, ensure_ascii=False) + "\n")


def log_ops(root, authority, payload):
    try:
        from layer_ops import write as _write
        return _write("ledger_sanitize", "L2", "L1", "ledger_sanitize",
                      payload, root=root, authority=authority)
    except Exception as e:
        return False, {"issues": ["LayerOps 留痕异常：%s" % e]}


def postcheck(root, cfg):
    issues = []
    from ledger_paths import chain_status
    ok, st = chain_status(root)
    bad = st.get("bad") or []
    if not ok:
        issues.extend(["链复验失败：%s" % b for b in bad])
    # token 全扫描：三本账本＋收割队列零命中（仓内共享面）
    gov = Path(root) / "archive" / "governance"
    scan_files = [gov / b for b in ("growth-ledger.md", "audit-log.md", "joint-reviews.md")]
    q = Path(root) / "references" / "harvest-queue.json"
    if q.exists():
        scan_files.append(q)
    for fp in scan_files:
        if not fp.exists():
            continue
        t = io.open(str(fp), encoding="utf-8", errors="replace").read()
        for tk in cfg["tokens"]:
            if tk in t:
                issues.append("token 残留：%s 含 %s" % (fp.name, tk))
    return issues, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--rules", default=str(DEFAULT_ROOT / "archive" / ".sanitize-rules.json"))
    ap.add_argument("--dry-run", action="store_true", help="只校验与预演，不落盘")
    ap.add_argument("--confirm", action="store_true", help="实跑必须显式携带")
    a = ap.parse_args()
    root = Path(a.root)

    cfg, issues = load_rules(a.rules)
    if issues:
        print("ledger_sanitize: REJECTED（规则表）")
        for i in issues:
            print("  -", i)
        return 2

    books = sorted(set(r["file"].split("/")[-1] for r in cfg["rules"]))
    pre_issues, _ = precheck_chain(root, books)
    if pre_issues:
        print("ledger_sanitize: REJECTED（链前置校验）")
        for i in pre_issues:
            print("  -", i)
        return 2
    print("ledger_sanitize: 前置校验 PASS（链无 bad；规则表 %d 条，账本 %s）"
          % (len(cfg["rules"]), ",".join(books)))

    edits, rissues = compute_edits(root, cfg)
    if rissues:
        print("ledger_sanitize: REJECTED（规则命中验算）")
        for i in rissues:
            print("  -", i)
        return 2

    if a.dry_run:
        print("ledger_sanitize: DRY-RUN 通过（未落盘）。实跑需 --confirm")
        for rel in sorted(edits):
            ob, nt = edits[rel]
            print("  [预演] %s: %d → 替换后 %d 字节（另加更正块；post_len>=prev_len 构造成立）"
                  % (rel, len(ob), len(nt.encode("utf-8"))))
        return 0

    if not a.confirm:
        print("ledger_sanitize: REJECTED（实跑须显式 --confirm）")
        return 2

    # 阶段二：备份（每轮备份纪律；archive/.bak_* 已 gitignore）
    ts = time.strftime("%Y%m%d-%H%M%S")
    bakdir = Path(root) / "archive" / (".bak_sanitize_" + ts)
    bakdir.mkdir(parents=True, exist_ok=True)
    for rel in sorted(edits):
        shutil.copy2(str(Path(root) / rel), str(bakdir / Path(rel).name))
    shutil.copy2(str(Path(root) / "archive" / "governance" / ".append-chain.jsonl"),
                 str(bakdir / ".append-chain.jsonl"))
    print("  [备份] %s" % bakdir)

    # 落盘：逐文件写替换文本 → 追加更正块 → 写转移链记录
    recs = []
    for rel in sorted(edits):
        ob, nt = edits[rel]
        fp = Path(root) / rel
        if fp.read_bytes() != ob:
            print("ledger_sanitize: FAILED（预演后文件被并发修改：%s）" % rel)
            return 3
        target, pre, post_full, rec = build_final(root, rel, nt)
        assert pre == ob, "链锚基线与预演字节不一致：%s" % rel
        fd = os.open(str(target), os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
        with os.fdopen(fd, "wb") as fh:
            fh.write(post_full)
        recs.append(rec)
        print("  [落盘+链锚] %s: prev %d → post %d 字节（+%d）"
              % (rec["book"], rec["prev_len"], rec["post_len"],
                 rec["post_len"] - rec["prev_len"]))
    for rec in recs:
        append_chain(root, rec)

    # 审计留痕（LayerOps L2→L1，verb=ledger_sanitize）
    authority = "用户裁定 2026-12-17：机制化脱敏通道；认知插件审视语境绝对权限"
    ok_ops, ops_rec = log_ops(root, authority,
                              {"files": sorted(edits), "books": books,
                               "rules": len(cfg["rules"]),
                               "chain_recs": [r["book"] for r in recs]})
    print("  [LayerOps] %s" % ("OK" if ok_ops else "REJECTED: %s" % ops_rec.get("issues")))

    # 复验：链＋token 全扫描
    pissues, st = postcheck(root, cfg)
    gaps = st.get("history_gaps") or []
    if gaps:
        print("  [链] history_gaps（R179 既有口径，仅报告）：%d 条" % len(gaps))
    if pissues:
        print("ledger_sanitize: FAILED（复验未过，如实报告）")
        for i in pissues:
            print("  -", i)
        return 3
    print("ledger_sanitize: PASS（链复验 OK；token 全扫描零残留；LayerOps %s）"
          % ("留痕 OK" if ok_ops else "留痕失败-见上"))
    return 0


if __name__ == "__main__":
    sys.exit(main())