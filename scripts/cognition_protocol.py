#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognition_protocol.py — 多用户认知共享协议骨架（R223 单机自证 + U2 本地导出载荷）。

## 缺陷与第一性

R222 裁定：多用户共享的四个闭环条件（署名/仲裁/传播/回溯）在单机各有载体
（growth-ledger 署名、裁定记录、catalog PR 先例、host_sync 漂移检测），
但从未串成一条可执行协议——"零件齐、协议缺"。本脚本把四段串成最小闭环：

  ① 贡献 contribute → archive/.contributions.jsonl（append-only，带署名/证据/基线）
  ② 仲裁 merge      → 同 id 冲突报候选 + 依据，人审才落 resolved（不自动 merge 语义）
  ③ 传播 publish    → archive/.contribution-snapshot.json（按条目 hash 的订阅快照）
  ④ 回溯 verify     → 委托 host_sync --verify-hosts（R223 已 fail-closed）
  ⑤ 导出 export     → 本地 PR bundle（人审后手提交的载荷，U2）

## export 的边界（第一性：机制能力 ≠ 裁定 / 外部动作）

- 机制能力：把"已裁定、且全为 L1/L2 可共享"的贡献集，确定性地渲染成四件本地
  载荷（manifest / 分支名 / 提交信息 / PR 正文草稿）。该能力由本节实现并自证。
- 裁定 / 外部动作：是否把它 push 成公开 PR、是否合并、取哪条语义——属影响面决策，
  权留人。本脚本**不做**这些：不联网、不调用 git 写操作、不改动 git 索引/默认归档。
- 结论：export 只是"一个人审核后点提交"的本地载荷生成器，不是自动共享通道；
  公开提交与否由人裁定。generated_ts 不进 bundle_hash，同一贡献集可复算。

## 边界（不做什么）

- 不接外部服务、不联网、不自动向任何宿主写文件——单机骨架，先证明机制成立。
- 不自动合并冲突判据：判断权留人（merge_advisor 同律）。
- 不写贡献者真实身份到公开包；contributor 是声明字段，脱敏由 pack 层负责。
- 所有写默认 dry-run，--apply 才落盘；export --apply 只写 --out 指定目录。

## 用法

  python cognition_protocol.py --selftest
  python cognition_protocol.py contribute --id <criterion-id> --contributor <name> \
      --round <R#> --evidence <path> --baseline <freq> [--apply]
  python cognition_protocol.py merge [--apply]
  python cognition_protocol.py publish [--apply]
  python cognition_protocol.py verify --hosts '<json map>'
  python cognition_protocol.py export [--out <dir>] [--apply]
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTRIB = ROOT / "archive" / ".contributions.jsonl"
SNAPSHOT = ROOT / "archive" / ".contribution-snapshot.json"

# 共享分层：与 R222 L1/L2/L3 对齐。L3 正文禁止进入贡献条目。
LAYERS = {"L1": "mechanism", "L2": "domain-criteria", "L3": "project-content"}
SHAREABLE = {"L1", "L2"}

# export 固定四件产物（顺序即清单顺序，保证确定性）。
BUNDLE_FILES = ("manifest.json", "BRANCH.txt", "COMMIT.txt", "PR-BODY.md")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _load_jsonl(path):
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n", encoding="utf-8")


def _entry_hash(e):
    core = {k: e.get(k) for k in ("id", "contributor", "round", "claim", "layer")}
    return _sha(json.dumps(core, ensure_ascii=False, sort_keys=True))


# ① 贡献 ---------------------------------------------------------------
def contribute(args, apply=False):
    if args.layer not in SHAREABLE:
        return {"ok": False, "error": "layer=%s 不可共享（L3 项目正文默认隔离）" % args.layer}
    if not args.id or not args.contributor or not args.evidence:
        return {"ok": False, "error": "id/contributor/evidence 必填"}
    if not Path(args.evidence).exists() and args.evidence not in ("manual", "declared"):
        return {"ok": False, "error": "证据路径不存在：%s" % args.evidence}
    rows = _load_jsonl(CONTRIB)
    entry = {
        "schema": 1,
        "id": args.id,
        "contributor": args.contributor,
        "round": args.round or "",
        "claim": args.claim or args.id,
        "layer": args.layer,
        "evidence": args.evidence,
        "baseline": args.baseline or "unset",
        "ts": _now(),
        "status": "proposed",
    }
    entry["hash"] = _entry_hash(entry)
    if any(r.get("hash") == entry["hash"] for r in rows):
        return {"ok": True, "action": "noop", "hash": entry["hash"], "note": "同条目已存在，append-only 不重复写"}
    if apply:
        rows.append(entry)
        _write_jsonl(CONTRIB, rows)
    return {"ok": True, "action": "appended" if apply else "dry-run",
            "hash": entry["hash"], "id": args.id, "layer": args.layer}


# ② 仲裁 ---------------------------------------------------------------
def merge(args, apply=False):
    rows = _load_jsonl(CONTRIB)
    by_id = {}
    for r in rows:
        by_id.setdefault(r.get("id"), []).append(r)
    conflicts = {k: v for k, v in by_id.items() if len(v) > 1}
    resolved = unresolved = 0
    out = []
    for cid, group in sorted(conflicts.items()):
        hashes = {g.get("hash") for g in group}
        item = {"id": cid, "variants": len(group), "distinct_hashes": len(hashes),
                "contributors": sorted({g.get("contributor", "") for g in group})}
        # 机器只判一致性；语义"取哪条"留人，标 unresolved。
        if args.resolve and args.resolve == cid and args.winner:
            winner = next((g for g in group if g.get("hash") == args.winner), None)
            if winner:
                item["status"] = "resolved"
                item["winner_hash"] = args.winner
                resolved += 1
                out.append(item)
                if apply:
                    for g in group:
                        g["status"] = "resolved" if g.get("hash") == args.winner else "superseded"
                        g["resolved_by"] = "human"
                        g["resolved_ts"] = _now()
                    _write_jsonl(CONTRIB, rows)
                continue
        item["status"] = "unresolved"
        item["note"] = "机器不自动合并判断框架；须人裁定 --resolve <id> --winner <hash>"
        unresolved += 1
        out.append(item)
    return {"ok": True, "conflicts": len(conflicts), "resolved": resolved,
            "unresolved": unresolved, "items": out}


# ③ 传播 ---------------------------------------------------------------
def publish(args, apply=False):
    rows = _load_jsonl(CONTRIB)
    active = [r for r in rows if r.get("status") in ("proposed", "resolved")]
    snap = {
        "schema": 1,
        "generated_ts": _now(),
        "count": len(active),
        "layers": {L: sum(1 for r in active if r.get("layer") == L) for L in LAYERS},
        "entries": [{"id": r.get("id"), "hash": r.get("hash"), "layer": r.get("layer")} for r in active],
    }
    snap["snapshot_hash"] = _sha(json.dumps(snap["entries"], ensure_ascii=False, sort_keys=True))
    if apply:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(snap, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"ok": True, "action": "written" if apply else "dry-run",
            "count": snap["count"], "snapshot_hash": snap["snapshot_hash"], "layers": snap["layers"]}


# ④ 回溯（委托已落地的 fail-closed host_sync） -------------------------
def verify(args):
    hosts = {}
    try:
        hosts = json.loads(args.hosts) if args.hosts else {}
    except json.JSONDecodeError as e:
        return {"ok": False, "error": "--hosts 非法 JSON: %s" % e}
    if not hosts:
        return {"ok": False, "error": "无宿主注入，拒绝以零条目判通过"}
    import subprocess
    r = subprocess.run([sys.executable, str(HERE / "host_sync.py"),
                        "--verify-hosts", "--hosts", json.dumps(hosts)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(ROOT))
    return {"ok": r.returncode == 0, "exit": r.returncode,
            "tail": [l for l in r.stdout.splitlines() if "对账：" in l or "ERR" in l][:6]}


# ⑤ 外部传输载荷 -------------------------------------------------------
# 第一性区分：
#   - 机制能力 = 把已裁定、可共享的贡献集渲染成本地 bundle（本节 + _render_bundle 实现）。
#   - 裁定/外部动作 = 是否 push 成 PR、是否合并、取哪条语义，权留人，不在本节射程。
# 因此本节只生成"人审后手提交"的载荷：不联网、不碰 git 索引、不写默认 archive；
# --apply 仅在 --out 目录落四件本地文件，供人审核后自行决定提交与否。
def _render_bundle(entries, snapshot_hash, bundle_hash, active, conflict_note):
    manifest = {
        "schema": 1,
        "generated_ts": _now(),
        "snapshot_hash": snapshot_hash,
        "entries": [dict(e) for e in entries],
        "bundle_hash": bundle_hash,
        "human_review_required": True,
    }
    branch = "cognition/contrib-%s" % bundle_hash
    commit = (
        "cognition: import shared contribution payload\n\n"
        "snapshot_hash: %s\n"
        "generated by cognition_protocol export, human review required\n"
    ) % snapshot_hash
    lines = [
        "# 认知共享贡献包（本地载荷，待本人审核）",
        "",
        "> 本文件由 cognition_protocol export 生成，仅作为人审后手动提交的载荷草稿。",
        "> 公开提交与否由本人裁定；本工具不联网、不改动 git 状态。",
        "",
        "## 贡献条目",
        "",
        "| id | layer | hash | contributor | claim |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in active:
        lines.append("| %s | %s | %s | %s | %s |" % (
            r.get("id", ""), r.get("layer", ""), r.get("hash", ""),
            r.get("contributor", ""), r.get("claim", "")))
    lines += ["", "## 证据路径", ""]
    for r in active:
        lines.append("- %s：%s" % (r.get("id", ""), r.get("evidence", "")))
    lines += [
        "",
        "## 隔离声明",
        "",
        "本包仅纳入 L1/L2 可共享条目；项目正文层（L3）一律隔离，不进入公开载荷。",
        "若贡献集含不可共享层条目，导出前置门禁直接拒绝，不产出泄漏包或空包。",
        "",
        "## 冲突处理状态",
        "",
        conflict_note,
        "机器不自动合并语义判断；未裁定项必须经人裁定后方可导出。",
        "",
        "## 提交提示",
        "",
        "仅本人审核后手动提交。本工具不执行 push / PR 提交，也不修改默认归档。",
        "",
    ]
    return {
        "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        "BRANCH.txt": branch + "\n",
        "COMMIT.txt": commit,
        "PR-BODY.md": "\n".join(lines),
    }


def export(args, apply=False):
    out = Path(args.out) if getattr(args, "out", None) else (ROOT / "archive" / ".pr-bundle")

    # 门禁 1：merge() 报未裁定冲突 → 拒绝（已由人落盘裁定的组不计入未裁定）。
    merge_state = merge(argparse.Namespace(resolve=None, winner=None))
    rows = _load_jsonl(CONTRIB)
    by_id = {}
    for r in rows:
        by_id.setdefault(r.get("id"), []).append(r)
    human_ids = {cid for cid, g in by_id.items()
                 if any(x.get("resolved_by") == "human" for x in g)}
    items = merge_state.get("items", [])
    pending = [it for it in items
               if it.get("status") == "unresolved" and it.get("id") not in human_ids]
    if pending:
        return {"ok": False,
                "error": "须人裁定冲突后导出：仍有 %d 组未裁定冲突（%s）" %
                         (len(pending), ",".join(it.get("id", "") for it in pending))}

    # 门禁 2：零贡献不生成空 PR。
    active = [r for r in rows if r.get("status") in ("proposed", "resolved")]
    if not active:
        return {"ok": False, "error": "零贡献不生成空 PR"}

    # 门禁 3：任一 active 条目 layer 不在 SHAREABLE → L3 禁止进公开包。
    bad = sorted({r.get("layer") for r in active if r.get("layer") not in SHAREABLE})
    if bad:
        return {"ok": False,
                "error": "L3 禁止进公开包：检测到不可共享 layer=%s" % ",".join(str(b) for b in bad)}

    # 快照 hash 来自 publish()，但 dry-run 不落盘、不写默认归档。
    p = publish(argparse.Namespace(), apply=False)
    snapshot_hash = p["snapshot_hash"]
    entries = [{"id": r.get("id"), "hash": r.get("hash"), "layer": r.get("layer")} for r in active]
    # bundle_hash 仅对 entries + snapshot_hash 取确定性 sha256 前16位；generated_ts 不参与。
    bundle_hash = _sha(json.dumps({"entries": entries, "snapshot_hash": snapshot_hash},
                                  ensure_ascii=False, sort_keys=True))

    resolved_n = sum(1 for it in items if it.get("id") in human_ids)
    conflict_note = "同 id 冲突组 %d，其中已人工裁定 %d，未裁定 %d。" % (
        len(items), resolved_n, len(pending))
    files = _render_bundle(entries, snapshot_hash, bundle_hash, active, conflict_note)
    result = {
        "ok": True,
        "action": "written" if apply else "dry-run",
        "out": str(out),
        "bundle_hash": bundle_hash,
        "snapshot_hash": snapshot_hash,
        "files": [str(out / n) for n in BUNDLE_FILES],
        "count": len(active),
    }
    if apply:
        out.mkdir(parents=True, exist_ok=True)
        for name in BUNDLE_FILES:
            (out / name).write_text(files[name], encoding="utf-8")
    return result


def selftest():
    import tempfile
    global CONTRIB, SNAPSHOT
    orig_c, orig_s = CONTRIB, SNAPSHOT
    ok = True
    tally = {"n": 0, "pass": 0}
    def check(label, cond):
        nonlocal ok
        tally["n"] += 1
        if cond:
            tally["pass"] += 1
        print("  %s %s" % ("PASS" if cond else "FAIL", label))
        ok = ok and cond
    def empty_or_missing(d):
        return (not d.exists()) or (not any(d.iterdir()))
    try:
        with tempfile.TemporaryDirectory() as td:
            CONTRIB = Path(td) / ".contributions.jsonl"
            SNAPSHOT = Path(td) / ".snapshot.json"
            base = argparse.Namespace(id="crit-A", contributor="alice", round="R223",
                                      claim="判据A", layer="L1", evidence="manual", baseline="0.7")
            r1 = contribute(base, apply=True)
            check("贡献落盘", r1.get("action") == "appended")
            r2 = contribute(base, apply=True)
            check("append-only 幂等", r2.get("action") == "noop")
            bad = argparse.Namespace(id="x", contributor="bob", round="", claim="", layer="L3",
                                     evidence="manual", baseline="")
            check("L3 禁止共享", contribute(bad).get("ok") is False)
            # 制造同 id 冲突
            alt = argparse.Namespace(id="crit-A", contributor="bob", round="R224",
                                     claim="判据A-异", layer="L1", evidence="manual", baseline="0.5")
            contribute(alt, apply=True)
            m = merge(argparse.Namespace(resolve=None, winner=None))
            check("冲突检出且不自动合并", m.get("conflicts") == 1 and m.get("unresolved") == 1)

            # E1 未裁定冲突 → export 拒绝、目录无文件。
            e1out = Path(td) / "bundle-e1"
            e1 = export(argparse.Namespace(out=str(e1out)), apply=True)
            check("E1 未裁定冲突拒绝导出",
                  e1.get("ok") is False and "须人裁定" in e1.get("error", ""))
            check("E1 目录无文件", empty_or_missing(e1out))

            winner = r1["hash"]
            m2 = merge(argparse.Namespace(resolve="crit-A", winner=winner), apply=True)
            check("人裁定后可 resolved", m2.get("resolved") == 1)
            p = publish(argparse.Namespace(), apply=True)
            # 人裁定后败者标 superseded，只传播 proposed/resolved 两条中的胜出者 → count=1
            check("传播快照生成（败者不传播）", p.get("count") == 1 and len(p.get("snapshot_hash", "")) == 16)
            p2 = publish(argparse.Namespace())
            check("快照确定性", p2.get("snapshot_hash") == p.get("snapshot_hash"))

            # E2 人裁定后 → 导出成功，四件产物齐、manifest.bundle_hash 长度 16。
            e2out = Path(td) / "bundle-e2"
            e2 = export(argparse.Namespace(out=str(e2out)), apply=True)
            check("E2 导出成功", e2.get("ok") is True)
            check("E2 四件产物齐", all((e2out / f).is_file() for f in BUNDLE_FILES))
            man = json.loads((e2out / "manifest.json").read_text(encoding="utf-8"))
            check("E2 bundle_hash 长度16", len(man.get("bundle_hash", "")) == 16)
            check("E2 人审标记", man.get("human_review_required") is True)
            check("E2 提交模板含 human review",
                  "generated by cognition_protocol export, human review required"
                  in (e2out / "COMMIT.txt").read_text(encoding="utf-8"))

            # E3 dry-run → 目录不存在/空；apply → 四件齐。
            e3out = Path(td) / "bundle-e3"
            e3 = export(argparse.Namespace(out=str(e3out)), apply=False)
            check("E3 dry-run 返回清单",
                  e3.get("ok") is True and e3.get("action") == "dry-run"
                  and len(e3.get("files", [])) == 4)
            check("E3 dry-run 目录无文件", empty_or_missing(e3out))
            e3a = export(argparse.Namespace(out=str(e3out)), apply=True)
            check("E3 apply 四件齐",
                  e3a.get("ok") is True and all((e3out / f).is_file() for f in BUNDLE_FILES))

            # E4 确定性：两次 bundle_hash 相等；且条目表无 L3 泄漏。
            e4a = Path(td) / "bundle-e4a"
            e4b = Path(td) / "bundle-e4b"
            export(argparse.Namespace(out=str(e4a)), apply=True)
            export(argparse.Namespace(out=str(e4b)), apply=True)
            ma = json.loads((e4a / "manifest.json").read_text(encoding="utf-8"))
            mb = json.loads((e4b / "manifest.json").read_text(encoding="utf-8"))
            check("E4 两次 bundle_hash 相等", ma.get("bundle_hash") == mb.get("bundle_hash"))
            body = (e4a / "PR-BODY.md").read_text(encoding="utf-8")
            table_rows = [l for l in body.splitlines()
                          if l.startswith("| ") and "---" not in l]
            check("E4 条目表无 L3 条目泄漏", all("| L3 |" not in l for l in table_rows))
            # 若条目含 L3 则被前置拒绝，用该路径验证防泄漏。
            l3row = {"schema": 1, "id": "secret", "contributor": "bob", "round": "",
                     "claim": "项目正文", "layer": "L3", "evidence": "manual",
                     "baseline": "unset", "ts": _now(), "status": "proposed"}
            l3row["hash"] = _entry_hash(l3row)
            _write_jsonl(CONTRIB, [l3row])
            e4c = Path(td) / "bundle-e4c"
            ex = export(argparse.Namespace(out=str(e4c)), apply=True)
            check("E4 L3 条目被前置拒绝",
                  ex.get("ok") is False and "L3" in ex.get("error", ""))
            check("E4 L3 拒绝不写盘", empty_or_missing(e4c))
    finally:
        CONTRIB, SNAPSHOT = orig_c, orig_s
    print("selftest：%s（%d/%d）" % ("PASS" if ok else "FAIL", tally["pass"], tally["n"]))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="多用户认知共享协议骨架（R223 单机自证 + U2 导出）")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("contribute")
    for k in ("id", "contributor", "round", "claim", "layer", "evidence", "baseline"):
        c.add_argument("--" + k)
    c.add_argument("--apply", action="store_true")
    m = sub.add_parser("merge")
    m.add_argument("--resolve", help="人裁定的冲突 id")
    m.add_argument("--winner", help="胜出条目 hash")
    m.add_argument("--apply", action="store_true")
    p = sub.add_parser("publish")
    p.add_argument("--apply", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--hosts", default="")
    e = sub.add_parser("export", help="生成人审后手提交的本地 PR bundle")
    e.add_argument("--out", default="", help="输出目录，默认 <root>/archive/.pr-bundle/")
    e.add_argument("--apply", action="store_true", help="落盘；默认 dry-run 零写入")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if a.cmd == "contribute":
        r = contribute(a, a.apply)
    elif a.cmd == "merge":
        r = merge(a, a.apply)
    elif a.cmd == "publish":
        r = publish(a, a.apply)
    elif a.cmd == "verify":
        r = verify(a)
    elif a.cmd == "export":
        r = export(a, a.apply)
    else:
        ap.print_help()
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
