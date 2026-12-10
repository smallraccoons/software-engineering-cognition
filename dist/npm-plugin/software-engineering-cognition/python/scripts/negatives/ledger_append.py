#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账统一写入口负样本（R48）：验证 token 鉴权与 append-only 语义。"""
import sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))
from layer_ops import write as _seed
import ledger_append as L


def fresh(tag):
    """夹具走真实产生层取号，不用被鉴权操作自证 token（母题 C-50 同族）。

    直接写 R44 定义的存活声明格式（alloc_round 的 token 事实源），令
    layer_ops._token_valid 命中，避免"用 token 写 token"的自证循环。"""
    import json
    d = Path(tempfile.mkdtemp(prefix="wb-ledger-" + tag + "-"))
    (d / "references").mkdir()
    (d / "references" / "growth-ledger.md").write_text("# ledger\n", encoding="utf-8")
    claims = d / "archive" / ".claims"
    claims.mkdir(parents=True)
    (claims / "round-099.claim.json").write_text(
        json.dumps({"kind": "round", "num": 99, "token": "tok-valid"}),
        encoding="utf-8")
    return d


def main():
    r = []
    # N1 无 token → 拒绝且台账未变
    d = fresh("notok")
    before = (d / "references" / "growth-ledger.md").read_text(encoding="utf-8")
    ok, rec = L.append(d, "growth-ledger.md", "## X\n", "")
    n1 = (not ok) and rec.get("status") == "REJECTED" and \
        (d / "references" / "growth-ledger.md").read_text(encoding="utf-8") == before
    print("N1 无token拒写且台账不变   %s" % ("PASS" if n1 else "FAIL"))
    r.append(n1)

    # N2 有效 token → 放行且 append-only（原文保留、新文追加）
    d = fresh("valid")
    text = "\n## R48 测试行（append-only）\n"
    ok, rec = L.append(d, "growth-ledger.md", text, "tok-valid")
    after = (d / "references" / "growth-ledger.md").read_text(encoding="utf-8")
    n2 = ok and after.startswith("# ledger\n") and after.endswith(text)
    print("N2 有效token放行且append   %s" % ("PASS" if n2 else "FAIL"))
    r.append(n2)

    # N3 未知台账 → 拒绝（防止写到容量统计域外的任意文件）
    d = fresh("badbook")
    ok, rec = L.append(d, "evil.md", "## X\n", "tok-valid")
    n3 = (not ok) and not (d / "references" / "evil.md").exists()
    print("N3 未知台账拒写           %s" % ("PASS" if n3 else "FAIL"))
    r.append(n3)

    print("台账写入口负样本：%d/%d" % (sum(r), len(r)))
    return 0 if all(r) else 1


if __name__ == "__main__":
    sys.exit(main())
