#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""infra_index · 基础设施判据的第二检索面（R362）。

第一性：语义检索层不是只有机制族。criteria-index 的归属三态 member/infra/orphan 中，
infra 的对象是治理产物自身，不能塞进可迁移机制族；但它们仍必须可被「治理产物」
和「infra 类别」检索。旧状态只有 MCP 动态过滤（criteria_list mech_role=infra），
没有持久派生视图。本模块从唯一权威 archive/.criteria-index.json 派生：

    by_artifact: infra_by -> [criterion]
    by_name:     infra_name -> [criterion]
    by_role:     mech_role -> [criterion]（这里只收 infra；orphan 单列）
    orphans:     mech_role 既非 member 也无 infra 的判据（真欠账）
    invalid:     infra 却缺 infra_by 的条目（fail-closed 报数，不冒充可检索）

派生件不手改；源内容哈希 src_hash 变即旧。写入口唯一：write_index()。
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import paths as _P  # noqa: E402

IDX_REL = "archive/.criteria-index.json"
OUT_REL = "archive/.infra-index.json"


def _src_hash():
    try:
        return hashlib.sha256(_P.eng(IDX_REL).read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def index_from(criteria):
    """纯函数：由 criteria dict 构造分组（便于 selftest，不读盘）。"""
    by_artifact, by_name, by_role = defaultdict(list), defaultdict(list), defaultdict(list)
    orphans, invalid = [], []
    for name in sorted(criteria):
        c = criteria.get(name) or {}
        role = c.get("mech_role")
        if role == "infra":
            by = str(c.get("infra_by") or "").strip()
            nm = str(c.get("infra_name") or "").strip()
            if not by:
                invalid.append(name)
                continue
            by_artifact[by].append(name)
            by_name[nm or "UNNAMED"].append(name)
            by_role["infra"].append(name)
        elif role != "member":
            orphans.append(name)
    out = {"by_artifact": {k: v for k, v in sorted(by_artifact.items())},
           "by_name": {k: v for k, v in sorted(by_name.items())},
           "by_role": dict(by_role), "orphans": sorted(orphans),
           "invalid": sorted(invalid)}
    out["count"] = len(by_role.get("infra", []))
    return out


def build(root=None):
    idx = json.loads(_P.eng(IDX_REL).read_text(encoding="utf-8"))
    criteria = idx.get("criteria") or {}
    out = {"schema": 1, "role": "derived",
           "why": "infra 判据第二检索面：按 infra_by 治理产物 / infra_name 类别索引；不混入机制族",
           "source": IDX_REL, **index_from(criteria), "src_hash": _src_hash()}
    return out


def write_index(root=None):
    """唯一写入口：重算并落 archive/.infra-index.json。返回派生 dict。"""
    out = build(root)
    p = _P.eng(OUT_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def check(root=None):
    errors, warnings = [], []
    try:
        cur = json.loads(_P.eng(OUT_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["infra-index 缺失或不可读：须运行 scripts/infra_index.py --write"], []
    if cur.get("src_hash") != _src_hash():
        errors.append("infra-index 陈旧：src_hash 不等于现行 criteria-index")
    if len(cur.get("by_role", {}).get("infra", [])) != cur.get("count"):
        errors.append("infra-index 自相矛盾：count 与 by_role.infra 不等")
    if cur.get("invalid"):
        errors.append("infra 判据缺 infra_by：%s" % ",".join(cur["invalid"][:4]))
    return errors, warnings


def selftest():
    rows = []
    c = {"a": {"mech_role": "infra", "infra_by": "scripts/x.py", "infra_name": "INV_SCRIPT"},
         "b": {"mech_role": "infra", "infra_by": "scripts/x.py", "infra_name": "INV_SCRIPT"},
         "c": {"mech_role": "infra", "infra_by": "archive/y.json", "infra_name": "INV_INDEX"},
         "m": {"mech_role": "member"}, "o": {"mech_role": None},
         "bad": {"mech_role": "infra"}}
    d = index_from(c)
    rows.append(("按治理产物分组正确", d["by_artifact"]["scripts/x.py"] == ["a", "b"]))
    rows.append(("按 infra_name 分组正确", d["by_name"]["INV_INDEX"] == ["c"]))
    rows.append(("count 只数与 infra", d["count"] == 3))
    rows.append(("orphan 与 invalid 分列且不混入 infra", d["orphans"] == ["o"] and d["invalid"] == ["bad"]))
    rows.append(("member 不进 infra 索引", "m" not in d["by_role"].get("infra", [])))
    ok = all(v for _, v in rows)
    return ok, rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="infra 判据第二检索面派生器")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        return 0 if ok else 1
    if a.check:
        e, w = check()
        print(json.dumps({"errors": e, "warnings": w}, ensure_ascii=False))
        return 1 if e else 0
    d = write_index() if a.write else build()
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("infra-index：%d 条｜治理产物 %d 组｜类别 %d｜orphan %d｜invalid %d" %
              (d["count"], len(d["by_artifact"]), len(d["by_name"]), len(d["orphans"]), len(d["invalid"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
