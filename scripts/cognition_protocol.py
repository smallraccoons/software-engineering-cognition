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

# R493 节点白名单（共享安全 P1·SOP 131§二）：sync-from 只吸收白名单内节点。
# 白名单文件：archive/.node-allowlist.json（node_id＋pubkey＋授权层＋裁定人）。
# 向后兼容：文件不存在或空→允许所有节点（现状行为）；文件存在且有条目→只允许白名单内节点。
ALLOWLIST_REL = "archive/.node-allowlist.json"

def _load_allowlist(root=None):
    """加载节点白名单。返回 {node_id: {"pubkey": ..., "layers": [...], "adjudicator": ...}} 或 None（文件不存在/空）。"""
    if root is None:
        root = Path(__file__).resolve().parent.parent
    af = Path(root) / ALLOWLIST_REL
    if not af.is_file():
        return None  # 文件不存在→允许所有（向后兼容）
    try:
        # R493：用 utf-8-sig 兼容 BOM（PowerShell Out-File 默认加 BOM）
        data = json.loads(af.read_text(encoding="utf-8-sig"))
        nodes = data.get("nodes", [])
        if not nodes:
            return None  # 空列表→允许所有
        return {n["node_id"]: n for n in nodes if "node_id" in n}
    except Exception:
        return None  # 解析失败→允许所有（fail-open·不阻断共享·但日志应记录）

def _is_node_allowed(node_id, allowlist):
    """检查节点是否在白名单内。allowlist=None→允许所有（向后兼容）。"""
    if allowlist is None:
        return True
    return node_id in allowlist

# export 固定四件产物（顺序即清单顺序，保证确定性）。
BUNDLE_FILES = ("manifest.json", "BRANCH.txt", "COMMIT.txt", "PR-BODY.md")


# --- R48 节点身份体系（Ed25519，openssl 实现） ------------------------------
# 缺陷：R223/R47 的 contributor 是「自声明字符串」——谁都能写别人名字，
# 署名不可验证（"署名是仲裁与归属的唯一依据"却没有身份凭据）。
# 第一性：身份 = 一把密钥持有者。贡献绑定到「能签出这个 hash 的私钥」，
# 而非一个字符串名。验签不需要信任任何中心——公钥即身份（指纹即 node_id）。
# 实现走 openssl（stdlib 无 Ed25519；本机/ubuntu 均带 openssl）：
#   node init  → ~/.cognition/node.key (Ed25519 私钥) + node_id=fingerprint(pub)
#   contribute --sign → 条目带 node_id + sig(Ed25519(hash|id|contributor))
#   verify     → 用节点公钥验签；无 sig 的旧条目仍可读（向后兼容，标 unsigned）
import subprocess as _sp
import shutil as _shutil

def _node_home():
    """节点目录的根：经 peers.home()（全仓唯一 home 出口，PORT 律），不自己触达 home。"""
    import peers as _peers
    return _peers.home()


NODE_DIR = _node_home() / ".cognition"
NODE_KEY = NODE_DIR / "node.key"


def _openssl():
    return _shutil.which("openssl")


def _node_pub_pem():
    """从私钥导出公钥 PEM（openssl pkey -pubout）。"""
    r = _sp.run([_openssl(), "pkey", "-in", str(NODE_KEY), "-pubout"],
                capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def node_id_of():
    """node_id = 公钥 DER 的 sha256 前 16 hex（公钥即身份）。"""
    r = _sp.run([_openssl(), "pkey", "-in", str(NODE_KEY), "-pubout", "-outform", "DER"],
                capture_output=True)
    if r.returncode != 0:
        return ""
    return hashlib.sha256(r.stdout).hexdigest()[:16]


def node_init(force=False):
    """生成节点 Ed25519 密钥对（幂等；已存在且非 force 则只读回 id）。"""
    NODE_DIR.mkdir(parents=True, exist_ok=True)
    if NODE_KEY.is_file() and not force:
        return {"ok": True, "node_id": node_id_of(), "action": "exists"}
    r = _sp.run([_openssl(), "genpkey", "-algorithm", "ed25519", "-out", str(NODE_KEY)],
                capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "error": "openssl genpkey 失败：%s" % r.stderr[:100]}
    try:
        NODE_KEY.chmod(0o600)
    except OSError:
        pass
    return {"ok": True, "node_id": node_id_of(), "action": "generated"}


def node_sign(message):
    """用节点私钥对 message 做 Ed25519 签名，返回 hex。"""
    if not NODE_KEY.is_file():
        return ""
    import tempfile
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write(message)
        mp = f.name
    with tempfile.NamedTemporaryFile(delete=False) as f2:
        sp = f2.name
    try:
        r = _sp.run([_openssl(), "pkeyutl", "-sign", "-inkey", str(NODE_KEY),
                     "-rawin", "-in", mp, "-out", sp], capture_output=True, text=True)
        if r.returncode != 0:
            return ""
        return Path(sp).read_bytes().hex()
    finally:
        for x in (mp, sp):
            try:
                Path(x).unlink()
            except OSError:
                pass


def node_verify(message, sig_hex, pub_pem=None):
    """验签：用公钥（默认本节点）验 message。"""
    if not sig_hex:
        return False
    import tempfile
    pub = pub_pem or _node_pub_pem()
    if not pub:
        return False
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write(message)
        mp = f.name
    with tempfile.NamedTemporaryFile(delete=False) as f2:
        f2.write(bytes.fromhex(sig_hex))
        sp = f2.name
    with tempfile.NamedTemporaryFile("w", delete=False) as f3:
        f3.write(pub)
        pp = f3.name
    try:
        r = _sp.run([_openssl(), "pkeyutl", "-verify", "-pubin", "-inkey", pp,
                     "-rawin", "-in", mp, "-sigfile", sp],
                    capture_output=True, text=True)
        return r.returncode == 0
    finally:
        for x in (mp, sp, pp):
            try:
                Path(x).unlink()
            except OSError:
                pass


def _signable(e):
    """签名覆盖的范围：id|contributor|hash（不覆盖 ts 等可变字段）。"""
    return "%s|%s|%s" % (e.get("id", ""), e.get("contributor", ""), e.get("hash", ""))


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _registry_fingerprint(root=None):
    """当期判据注册表指纹：state.json objects 的 (id,state,gate_consumer) 排序哈希前16位。

    单源定义——external_absorption.py 复用本函数，保证「源端 contribute 打戳」与
    「吸收端比对」用同一指纹，防两处实现漂移（SOP 131§十 吸收半环通电前提·R493）。
    state.json 缺/空/不可读 → None（吸收端对齐降级 stamp-present-registry-unavailable）。
    """
    sp = Path(root if root is not None else ROOT) / "state.json"
    if not sp.is_file():
        return None
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    objs = st.get("objects") or []
    core = sorted(
        (o.get("id"), o.get("state"), o.get("gate_consumer"))
        for o in objs if isinstance(o, dict)
    )
    if not core:
        return None
    return _sha(json.dumps(core, ensure_ascii=False))


def _plugin_version():
    """尽力读取插件版本（dist package.json 的 version 字段）；不可得 → "unknown"。

    仅溯源用——吸收端对齐检只用 epoch.criteria_registry_hash，不依赖本值。
    """
    p = ROOT / "dist" / "npm-plugin" / "software-engineering-cognition" / "package.json"
    if p.is_file():
        try:
            v = json.loads(p.read_text(encoding="utf-8")).get("version")
            if v:
                return str(v)
        except (json.JSONDecodeError, OSError):
            pass
    return "unknown"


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
        # R493 epoch 戳（吸收半环通电前提·SOP 131§十）：源端打版本/轮次/注册表指纹，
        # 使吸收端 external_absorption.alignment_state 能判 aligned/drifted（否则恒 unknown-epoch）。
        # 仅溯源·不入 _entry_hash（dedup 不变）·不入 _signable（签名仍只覆盖内容身份）。
        "epoch": {
            "plugin_version": _plugin_version(),
            "round": args.round or "",
            "criteria_registry_hash": _registry_fingerprint(),
        },
    }
    entry["hash"] = _entry_hash(entry)
    # R48：节点身份签名（有 ~/.cognition/node.key 或 --sign 时签）
    if getattr(args, "sign", False) or NODE_KEY.is_file():
        nid = node_id_of()
        if nid:
            sig = node_sign(_signable(entry))
            if sig:
                entry["node_id"] = nid
                entry["sig"] = sig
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


# ④b 跨节点汇聚（R47 多用户测试基座）：把另一节点导出的 ledger 汇入本节点
def import_ledger(args, apply=False):
    """把另一节点的贡献账（JSONL）汇入本节点 CONTRIB。

    多用户共享的最小闭环需要"两个节点各有一份账"——但 R223 骨架只做了单机
    读写。跨节点时，节点 B 的 ledger 必须能汇入节点 A（反之亦然），且：
      - 按条目的 (id, contributor, hash) 幂等去重（同一物理量不写两次）；
      - 保留 contributor 署名（署名是仲裁与归属的唯一依据，不得丢）；
      - L3 条目拒收（共享层边界与 contribute 同口径，L3 绝不跨节点）；
      - 只写 proposed 状态（未裁定条目跨节点导入仍是 proposed，不冒充 resolved）；
      - 默认 dry-run，--apply 才写盘（与其它子命令同纪律）；
      - 机器不判冲突（导入只搬运，merge 才报冲突、人裁定）。
    """
    src = Path(args.from_path)
    if not src.is_file():
        return {"ok": False, "error": "源 ledger 不存在：%s" % src}
    rows_in = _load_jsonl(src)
    if not rows_in:
        return {"ok": False, "error": "源 ledger 为空：%s" % src}
    rows = _load_jsonl(CONTRIB)
    existing = {r.get("hash") for r in rows}
    added, skipped_dup, skipped_l3, bad = [], 0, 0, []
    for r in rows_in:
        if not isinstance(r, dict):
            bad.append("non-dict")
            continue
        if r.get("layer") not in SHAREABLE:
            skipped_l3 += 1
            continue
        h = r.get("hash") or _entry_hash(r)
        if h in existing:
            skipped_dup += 1
            continue
        item = {
            "schema": 1,
            "id": r.get("id"),
            "contributor": r.get("contributor"),
            "round": r.get("round", ""),
            "claim": r.get("claim", r.get("id")),
            "layer": r.get("layer"),
            "evidence": r.get("evidence", "imported"),
            "baseline": r.get("baseline", "unset"),
            "ts": r.get("ts") or _now(),
            "status": "proposed",
            "imported_from": str(src),
        }
        # R48：保留签名（跨节点验签的唯一依据；丢了等于把签名作废）
        if r.get("sig"):
            item["sig"] = r["sig"]
        if r.get("node_id"):
            item["node_id"] = r["node_id"]
        item["hash"] = h
        rows.append(item)
        existing.add(h)
        added.append(item["hash"])
    if apply and added:
        _write_jsonl(CONTRIB, rows)
    # R48：验签统计（有 sig 的条目用 import 的 --pub 公钥验；无 sig 标 unsigned）
    verified = unverified = unsigned = 0
    for h in added:
        it = next((x for x in rows if x.get("hash") == h), None)
        if not it:
            continue
        if it.get("sig"):
            if node_verify(_signable(it), it["sig"], getattr(args, "pub", None)):
                verified += 1
            else:
                unverified += 1
        else:
            unsigned += 1
    return {"ok": True, "action": "written" if (apply and added) else "dry-run",
            "source": str(src), "total_in_source": len(rows_in),
            "added": len(added), "skipped_dup": skipped_dup,
            "skipped_l3": skipped_l3, "bad": len(bad),
            "verified_sig": verified, "unverified_sig": unverified,
            "unsigned": unsigned,
            "hashes": added[:20]}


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

            # R493 epoch 戳（吸收半环通电前提·源端打戳·单源指纹）——不重置 CONTRIB·按 id 取 crit-E
            ep = argparse.Namespace(id="crit-E", contributor="alice", round="R493",
                                    claim="epoch 戳条目", layer="L1", evidence="manual", baseline="0.7")
            contribute(ep, apply=True)
            row_e = next((r for r in _load_jsonl(CONTRIB) if r.get("id") == "crit-E"), None)
            epoch = row_e.get("epoch") if row_e else None
            check("epoch 戳落盘（三件齐）",
                  bool(epoch) and all(k in epoch for k in ("plugin_version", "round", "criteria_registry_hash")))
            check("epoch.criteria_registry_hash 与单源指纹一致",
                  bool(epoch) and epoch.get("criteria_registry_hash") == _registry_fingerprint())
            check("epoch.round 跟随贡献轮", bool(epoch) and epoch.get("round") == "R493")
            check("epoch 不入 _entry_hash（dedup/签名不受 epoch 影响）",
                  bool(row_e) and _entry_hash({k: v for k, v in row_e.items() if k != "epoch"}) == row_e.get("hash"))
            check("_registry_fingerprint 缺 state.json → None",
                  _registry_fingerprint(Path(td) / "no-such-root") is None)
            fake_root = Path(td) / "fp-root"
            fake_root.mkdir(parents=True, exist_ok=True)
            (fake_root / "state.json").write_text(
                json.dumps({"objects": [{"id": "c1", "state": "active", "gate_consumer": "g"}]}),
                encoding="utf-8")
            _fp1 = _registry_fingerprint(fake_root)
            _fp2 = _registry_fingerprint(fake_root)
            check("_registry_fingerprint 确定性（同输入同指纹·非空）", _fp1 == _fp2 and bool(_fp1))
            # 清理 crit-E·恢复 CONTRIB 至本块前状态（否则 crit-E 计入后续 publish 快照→破坏「败者不传播」count==1）
            _write_jsonl(CONTRIB, [r for r in _load_jsonl(CONTRIB) if r.get("id") != "crit-E"])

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

            # E5（R47 跨节点汇聚）：import 把另一节点 ledger 汇入，幂等去重 /
            #   L3 拒收 / 署名保留 / dry-run 不写盘。
            _write_jsonl(CONTRIB, [])
            peer = Path(td) / "peer-ledger.jsonl"
            peer_rows = [
                {"schema": 1, "id": "crit-B", "contributor": "nodeB", "round": "R47",
                 "claim": "判据B", "layer": "L1", "evidence": "manual",
                 "baseline": "0.6", "ts": _now(), "status": "proposed"},
                {"schema": 1, "id": "crit-secret", "contributor": "nodeB", "round": "R47",
                 "claim": "L3 正文", "layer": "L3", "evidence": "manual",
                 "baseline": "unset", "ts": _now(), "status": "proposed"},
            ]
            for pr in peer_rows:
                pr["hash"] = _entry_hash(pr)
            _write_jsonl(peer, peer_rows)
            im1 = import_ledger(argparse.Namespace(from_path=str(peer)), apply=False)
            check("E5 import dry-run 不写盘",
                  im1.get("ok") and im1.get("added") == 1 and im1.get("skipped_l3") == 1
                  and len(_load_jsonl(CONTRIB)) == 0)
            im2 = import_ledger(argparse.Namespace(from_path=str(peer)), apply=True)
            check("E5 import 落盘且 L3 拒收",
                  im2.get("added") == 1 and im2.get("skipped_l3") == 1)
            imported = _load_jsonl(CONTRIB)
            check("E5 署名保留", imported and imported[0].get("contributor") == "nodeB")
            im3 = import_ledger(argparse.Namespace(from_path=str(peer)), apply=True)
            check("E5 import 幂等去重", im3.get("added") == 0 and im3.get("skipped_dup") == 1)
            check("E5 无 L3 落盘", all(r.get("layer") != "L3" for r in imported))

            # E6（R48 节点身份 + 共享通道）：Ed25519 签名/验签；publish-node/sync-from
            global NODE_KEY, NODE_DIR
            orig_k, orig_d = NODE_KEY, NODE_DIR
            NODE_DIR = Path(td) / ".cognition"
            NODE_KEY = NODE_DIR / "node.key"
            ni = node_init(force=True)
            check("E6 node init 生成密钥", ni.get("ok") and len(ni.get("node_id") or "") == 16)
            msg = "crit-x|alice|abcd1234"
            check("E6 Ed25519 签验一致", node_verify(msg, node_sign(msg)) is True)
            check("E6 篡改消息验签失败", node_verify(msg + "!", node_sign(msg)) is False)
            _write_jsonl(CONTRIB, [])
            sc = argparse.Namespace(id="crit-S", contributor="alice", round="R48",
                                    claim="签验条目", layer="L1", evidence="manual",
                                    baseline="0.7", sign=True)
            rs = contribute(sc, apply=True)
            rows_s = _load_jsonl(CONTRIB)
            check("E6 contribute 带 sig 落盘", bool(rows_s and rows_s[0].get("sig") and rows_s[0].get("node_id")))
            # 共享目录 publish-node + 另一节点 sync-from
            shared = Path(td) / "shared"
            pn = publish_node(shared, apply=True)
            check("E6 publish-node 写共享目录", pn.get("ok") and Path(pn.get("dest", "")).is_file())
            _write_jsonl(CONTRIB, [])
            # 模拟「另一节点」：把共享目录里的本节点副本名改掉（sync_from 跳过本节点）
            peer_dir = shared / "peer-node"
            peer_dir.mkdir(parents=True, exist_ok=True)
            (peer_dir / "contrib.jsonl").write_text((shared / pn["node_id"] / "contrib.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
            sy = sync_from(shared, apply=True)
            check("E6 sync-from 汇入且验签计数", sy.get("ok") and sy.get("results") and sy["results"][0].get("verified", 0) >= 1)
            NODE_KEY, NODE_DIR = orig_k, orig_d
    finally:
        CONTRIB, SNAPSHOT = orig_c, orig_s
    print("selftest：%s（%d/%d）" % ("PASS" if ok else "FAIL", tally["pass"], tally["n"]))
    return 0 if ok else 1


# --- R48 节点间共享目录（pull 式订阅/推送，无网络依赖） -------------------
# 缺陷：R47 跨节点靠人工 scp（无自动订阅/推送通道）。
# 第一性：共享通道 = 一个「共享目录」作为汇点——每个节点把自己的 ledger
# 快照写到 `<shared>/<node_id>/contrib.jsonl`（push），别的节点
# `sync-from <shared>` 扫描该目录把各节点 ledger 汇入本节点（pull）。
# 不联网、不依赖服务端；目录可放共享盘/同步盘/NFS。幂等复用 import_ledger。

DEFAULT_SHARED = NODE_DIR / "shared"


def publish_node(shared=None, apply=False):
    """把本节点 ledger 快照写到共享目录（push）。返回 {ok,path,count}。"""
    sd = Path(shared) if shared else DEFAULT_SHARED
    rows = _load_jsonl(CONTRIB)
    nid = node_id_of() or "unnamed-node"
    dest = sd / nid / "contrib.jsonl"
    if not apply:
        return {"ok": True, "action": "dry-run", "dest": str(dest), "count": len(rows)}
    dest.parent.mkdir(parents=True, exist_ok=True)
    _write_jsonl(dest, rows)
    # 写节点元信息（node_id + 公钥）
    meta = {"schema": 1, "node_id": nid, "at": _now(), "count": len(rows)}
    try:
        meta["pubkey"] = _node_pub_pem()
    except Exception:
        pass
    (dest.parent / "node.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "action": "written", "dest": str(dest), "count": len(rows), "node_id": nid}


def sync_from(shared=None, apply=False):
    """扫描共享目录，把其他节点的 ledger 汇入本节点（pull）。"""
    sd = Path(shared) if shared else DEFAULT_SHARED
    if not sd.is_dir():
        return {"ok": False, "error": "共享目录不存在：%s" % sd}
    nid = node_id_of()
    # R493 节点白名单过滤（共享安全 P1·SOP 131§二）
    allowlist = _load_allowlist()
    found, results, skipped = [], [], []
    for d in sorted(sd.iterdir()):
        if not d.is_dir() or d.name == nid:
            continue
        f = d / "contrib.jsonl"
        if not f.is_file():
            continue
        # R493：白名单过滤（文件不存在或空→允许所有·向后兼容）
        if not _is_node_allowed(d.name, allowlist):
            skipped.append(d.name)
            continue
        found.append(d.name)
        # R48：用节点自己的公钥（node.json 内 pubkey）验签——不是本节点公钥
        pub = None
        mj = d / "node.json"
        if mj.is_file():
            try:
                pub = json.loads(mj.read_text(encoding="utf-8")).get("pubkey")
            except Exception:
                pub = None
        ns = argparse.Namespace(from_path=str(f), pub=pub)
        r = import_ledger(ns, apply=apply)
        results.append({"node": d.name, "added": r.get("added"), "dup": r.get("skipped_dup"),
                        "verified": r.get("verified_sig"), "unsigned": r.get("unsigned")})
    return {"ok": True, "action": "written" if apply else "dry-run",
            "shared": str(sd), "nodes_found": found, "results": results,
            "skipped_not_in_allowlist": skipped if skipped else None}


def main():
    ap = argparse.ArgumentParser(description="多用户认知共享协议骨架（R223 单机自证 + U2 导出）")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("contribute")
    for k in ("id", "contributor", "round", "claim", "layer", "evidence", "baseline"):
        c.add_argument("--" + k)
    c.add_argument("--apply", action="store_true")
    c.add_argument("--sign", action="store_true", help="用节点私钥签名（Ed25519）")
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
    im = sub.add_parser("import", help="把另一节点的贡献账（JSONL）汇入本节点（R47）")
    im.add_argument("--from", dest="from_path", required=True,
                    help="外部 ledger 文件路径（另一节点的 .contributions.jsonl）")
    im.add_argument("--pub", default=None, help="验签用公钥 PEM（不传用本节点公钥）")
    im.add_argument("--apply", action="store_true", help="落盘；默认 dry-run 零写入")
    nd = sub.add_parser("node", help="节点身份（Ed25519 密钥；R48）")
    nd.add_argument("action", choices=["init", "id"])
    nd.add_argument("--force", action="store_true")
    pb = sub.add_parser("publish-node", help="把本节点 ledger 快照写到共享目录（push，R48）")
    pb.add_argument("--shared", default=None)
    pb.add_argument("--apply", action="store_true")
    sy = sub.add_parser("sync-from", help="扫描共享目录汇入其他节点 ledger（pull，R48）")
    sy.add_argument("--shared", default=None)
    sy.add_argument("--apply", action="store_true")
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
    elif a.cmd == "import":
        r = import_ledger(a, a.apply)
    elif a.cmd == "node":
        r = node_init(a.force) if a.action == "init" else {"ok": True, "node_id": node_id_of()}
    elif a.cmd == "publish-node":
        r = publish_node(a.shared, a.apply)
    elif a.cmd == "sync-from":
        r = sync_from(a.shared, a.apply)
    else:
        ap.print_help()
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
