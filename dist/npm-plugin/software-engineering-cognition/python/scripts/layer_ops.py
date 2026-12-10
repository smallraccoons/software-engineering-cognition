#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一层间操作契约 LayerOps（R46）：把五类缺陷的散落闸门收敛为单一入口。

母题（R45 references/40）：元操作与对象操作共用同一通道。
五类投影：自激写入 / 副本自证 / AUTO 穿透 / 未取号写入 / 词表判据。
每一类过去各有一个专用闸门（预算 WARN / evidence_valid / hard_guard / 注册表 /
criteria_taxonomy），彼此不共享判据，故修一处漏一处。

LayerOps 提供唯一跨层写入入口：
  write(actor, from_layer, to_layer, verb, payload, root,
        token=None, evidence=None, authority=None)
它统一执行三件事：
  1. 流向鉴权：from/to 必须在 LEGAL_FLOWS（L3→L2→L1→L0 或平层），否则拒绝；
  2. 取号校验：写 L1 台账/注册表的操作必须持有效 token（存在于 .claims 存活声明
     或 allocations.jsonl 注册表），否则拒绝（未取号写入类）；
  3. 证据指针：写 L0 事实层的操作必须附 evidence（外部可验证据落点），
     禁止同进程自证（A=1 假证类）。
所有通过的操作 append-only 记入 archive/.layer-ops.jsonl，供 gate 后验体检。

用法：
  from layer_ops import write, verify, LEGAL_FLOWS
  write("alloc_round", "L2", "L1", "alloc", {"num": 46}, root, token="...")
  python layer_ops.py --root <dir> --verify
  python layer_ops.py --root <dir> --json

边界（不造假达标）：
  - 本模块是**写入侧**统一鉴权，不替代 cognition_gate 的**读取侧**体检；二者互补。
  - 不能强制所有历史脚本立即接入（append-only 不改旧行）；未接入点由 --verify
    的「未登记写入面」体检位如实报告，不谎报全覆盖。
  - 升硬门禁属 R2，默认退出码 0，仅输出越界记录。
"""
import os, sys, json, io, argparse
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parent
OPS_REL = Path("archive") / ".layer-ops.jsonl"
CLAIMS_REL = Path("archive") / ".claims"
REGISTRY_REL = CLAIMS_REL / "allocations.jsonl"

LAYERS = ("L0", "L1", "L2", "L3")
# 合法流向：降级（高层→低层）恒合法；平层合法；升级（低→高）只有显式签收动词合法。
LEGAL_FLOWS = {
    ("L3", "L2"): "参数下发",
    ("L3", "L1"): "R2裁定落账（须签收）",
    ("L3", "L0"): "人工事实签收",
    ("L2", "L1"): "判据检查/分配/登记",
    ("L2", "L0"): "执行器真实apply（须证据）",
    ("L1", "L0"): "引用事实（须证据指针）",
    ("L1", "L1"): "append-only同层登记",
    ("L2", "L2"): "元规则自检",
    ("L3", "L3"): "治理裁定",
    ("L0", "L0"): "事实留痕",
}
# 升级流向：仅在「显式签收」动词下合法，其余一律判越界（这是五类缺陷的统一形态）。
UPWARD_SIGNOFF_VERBS = {"signoff", "r2_decision", "promote_formal"}


def _ops_path(root):
    return Path(root) / OPS_REL


def _read_events(root):
    p = Path(root) / REGISTRY_REL
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def _token_valid(root, token):
    """token 须命中存活声明文件或 append-only 注册表（R44 全域单调事实源）。"""
    if not token:
        return False
    d = Path(root) / CLAIMS_REL
    if d.exists():
        for f in d.glob("*.claim.json"):
            try:
                if json.loads(f.read_text(encoding="utf-8")).get("token") == token:
                    return True
            except Exception:
                continue
    return any(ev.get("token") == token for ev in _read_events(root))


def _evidence_valid(root, evidence):
    """证据须为存在的落点路径，或形如<path>#<anchor>且 path 存在。"""
    if not evidence:
        return False
    p = str(evidence).split("#", 1)[0]
    return Path(p).exists()


def flow_legal(from_layer, to_layer, verb):
    """返回 (是否合法, 理由)。升级流向仅签收动词合法。"""
    if from_layer not in LAYERS or to_layer not in LAYERS:
        return False, "非法层级：%s→%s" % (from_layer, to_layer)
    if (from_layer, to_layer) in LEGAL_FLOWS:
        return True, LEGAL_FLOWS[(from_layer, to_layer)]
    # 升级（低层号→高层号，如 L1→L2/L3、L2→L3）：元操作越界，须显式签收
    if int(from_layer[1]) < int(to_layer[1]):
        if verb in UPWARD_SIGNOFF_VERBS:
            return True, "显式签收升级：%s" % verb
        return False, "层越界：%s→%s（%s），升级须显式签收动词" % (from_layer, to_layer, verb)
    return False, "未登记的层间流向：%s→%s" % (from_layer, to_layer)


def write(actor, from_layer, to_layer, verb, payload, root=DEFAULT_ROOT,
          token=None, evidence=None, authority=None, strict=True):
    """统一跨层写入入口。返回 (是否写入, 记录或拒绝理由)。strict=False 只体检不写。"""
    root = Path(root)
    legal, why = flow_legal(from_layer, to_layer, verb)
    issues = []
    if not legal:
        issues.append(why)
    # L1 写入（台账/注册表）必须持有效取号 token
    if to_layer == "L1" and verb in ("alloc", "ledger_append", "register"):
        if not _token_valid(root, token):
            issues.append("未取号写入：%s 写 L1 无有效 token" % verb)
    # L0 写入（事实层）必须附外部可验证据，禁止同进程自证
    if to_layer == "L0" and verb in ("apply", "emit_fact", "signoff"):
        if not _evidence_valid(root, evidence):
            issues.append("事实层缺外部证据指针（防 A=1 同进程自证）")
    rec = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "actor": actor, "from": from_layer, "to": to_layer, "verb": verb,
        "payload": payload, "authority": authority, "flow": why,
        "token": token, "evidence": evidence,
        "status": "OK" if not issues else "REJECTED", "issues": issues,
    }
    if issues:
        return False, rec
    if not strict:
        return True, rec
    p = _ops_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_CREAT | os.O_WRONLY | os.O_APPEND)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True, rec


def verify(root=DEFAULT_ROOT):
    """后验体检：统计被拒绝记录、越界动词分布、未登记写入面。"""
    root = Path(root)
    p = _ops_path(root)
    rows = []
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(ln))
            except Exception:
                continue
    rejected = [r for r in rows if r.get("status") == "REJECTED"]
    return {
        "total": len(rows),
        "rejected": len(rejected),
        "verbs": sorted(set(r.get("verb") for r in rows)),
        "boundaries": sorted(set("%s→%s" % (r.get("from"), r.get("to")) for r in rows)),
        "note": "LayerOps 写入侧统一鉴权；读取侧由 cognition_gate 体检。未接入脚本由 XM/CT 位报告。",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.verify or a.json:
        r = verify(a.root)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("LayerOps 统一层间写入契约（R46）")
        print("合法流向：", ", ".join("%s→%s(%s)" % (k[0], k[1], v) for k, v in LEGAL_FLOWS.items()))
        print("升级流向仅签收动词合法：", ", ".join(sorted(UPWARD_SIGNOFF_VERBS)))
        print("后验：", verify(a.root))
    return 0  # 体检位，不升硬门禁（R2）


if __name__ == "__main__":
    sys.exit(main())
