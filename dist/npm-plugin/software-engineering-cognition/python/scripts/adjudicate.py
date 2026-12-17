#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""adjudicate · 裁定收束机制（R50）。

第一性
------
「须人裁」不是终点，是「缺机制」的别名。判定的物理形态是：
  (1) 有可复算判定函数（依据可核、结果可重现）
  (2) 判定结果可逆（revert）+ 有失效观测（revisit_if）+ 有期限（expires）
  两者齐备 ⇔ 机器可裁（写 ruling，by=assistant，cls=derivable/measurable）。
  没有判定函数 ⇒ 不是「人裁」，是「还没把判定的依据收束到可判」⇒ 产「收束步骤」。

本模块给三类结债（CGQ/MA/LL）做「可裁性评估」，只在能机裁处落 ruling，
余下给「收束步骤」（逐条：可得什么证据、怎么判），把待裁规模压到最小。
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def _load(rel):
    try:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except Exception:
        return None


def assess():
    """输出各债务对象的可裁性：{id, kind, can_judge, why, action}。"""
    out = []
    # 1) CGQ 格缺（cell-candidates）: partial → 收成员/判 infra（结构可判）；pending/thin → 需共现证据
    cc = _load("archive/.cell-candidates.json") or {}
    for c in cc.get("cells") or []:
        st = c.get("state")
        kind = c.get("kind")
        if st == "partial" or kind == "partial":
            unc = (c.get("kind_detail") or {}).get("uncovered") or []
            out.append({"id": "CGQ:" + "x".join(c.get("cell") or []), "kind": "cell",
                        "can_judge": True,
                        "why": "partial: %d 条未收录判据可逐条判 infra/归族" % len(unc),
                        "action": "逐条走 MA 三态（member/infra/orphan）；infra 判据有 infra_by 即合法"})
        elif st in ("pending", "thin"):
            out.append({"id": "CGQ:" + "x".join(c.get("cell") or []), "kind": "cell",
                        "can_judge": False,
                        "why": "待命名：共现词不足，需先收束（造族/并入邻格）",
                        "action": "收束：造族需 ≥2 判据同质 + naming_lint N1-N8 机检过"})
    # 2) MA orphan（判据归属三态）
    mi = _load("archive/.mechanism-criteria.json") if False else None
    idx = (_load("archive/.criteria-index.json") or {}).get("criteria") or {}
    mm = (_load("archive/.mechanism-map.json") or {}).get("entries") or []
    owned = {}
    for e in mm:
        for m in e.get("members") or []:
            owned.setdefault(m, []).append(e.get("family"))
    for n, v in idx.items():
        role = v.get("mech_role")
        if n not in owned and role != "infra":
            out.append({"id": "MA:" + n, "kind": "criterion", "can_judge": True,
                        "why": "orphan：未归任何族、也未判 infra；可用 scope 判「对象是否治理产物」",
                        "action": "判 infra（对象=治理产物）或 归族（members_link.adopt）"})
    # 3) LL 候选链接：有候选 options 但无判定函数 → 需收束（先定族→格→判据的语义），
    #   现阶按「同格同族候选唯一性」判可裁性
    ll = _load("archive/.landing-map.json") or {}
    for c in ll.get("candidates") or []:
        opts = c.get("options") or []
        out.append({"id": "LL:%s->%s" % (c.get("cog"), c.get("family")),
                    "kind": "link", "can_judge": len(opts) == 1,
                    "why": "候选 %d 个；唯一候选可机裁，多候选需收束" % len(opts),
                    "action": "多候选：按判据语义收束（或并入同族）；唯一候选：link"})
    return out


GOV_PAT = ("archive/", "references/", "SKILL.md", "scripts/")


def _is_gov_scope(scope):
    s = str(scope or "")
    return any(s.startswith(x) or (x in s) for x in GOV_PAT)


def auto_adjudge(root=None, apply=False):
    """MA orphan 的**常态机裁**（R52）：scope 指向治理产物 → 判 infra（可复算规则）。

    第一性：orphan（无族、非 infra）的处置原属「人裁」；但「对象是否治理产物」可由
    判据自身的 scope 字段复核（scope 指向 archive/. / references/ / SKILL.md / scripts/
    = 治理产物）。规则可复算——不是人看。可复算 = 常态机制。
    写盘：criteria-index 的 mech_role/infra_by/infra_name（声明 writer: adjudicate.py#auto_adjudge）。
    """
    import json as _j
    from pathlib import Path
    # 引擎资产用 paths.eng（ENG），不用 root 拼（SS 作用域：发布后 stranger 项目 root 无 archive/）
    import paths as _P
    ip = _P.eng("archive", ".criteria-index.json")
    d = _j.loads(Path(ip).read_text(encoding="utf-8"))
    ci = d.get("criteria") or {}
    _mm_p = _P.eng("archive", ".mechanism-map.json")
    mm = _j.loads(Path(_mm_p).read_text(encoding="utf-8")) if Path(_mm_p).is_file() else {}
    owned = set()
    for e in (mm.get("entries") or []):
        owned.update(e.get("members") or [])
    acts = []
    for name, v in ci.items():
        if (v or {}).get("mech_role") in ("member", "infra"):
            if name in owned and v.get("mech_role") == "infra":
                pass
            continue
        if name in owned:
            continue
        sc = (v or {}).get("scope")
        if not _is_gov_scope(sc):
            continue
        by = str(sc).split()[0] if sc else ""
        # 取 scope 里的治理产物路径（去掉描述尾巴）
        import re as _re
        m = _re.search(r"((?:archive|references|scripts)/[\w./\-]+\.(?:json|jsonl|md|py)|SKILL\.md)", str(sc))
        by = m.group(1) if m else by
        nm = ("INV_SKILL" if by.startswith("SKILL.md") else
              "INV_REF" if by.startswith("references/") else
              "INV_LEDGER" if by.startswith("archive/governance/") else
              "INV_INDEX" if by.startswith("archive/") else
              "INV_SCRIPT" if by.startswith("scripts") else "INV_OTHER")
        v["mech_role"] = "infra"
        v["infra_by"] = by
        v["infra_name"] = nm
        acts.append((name, by, nm))
    if apply and acts:
        Path(ip).write_text(_j.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return acts


def main():
    ap = argparse.ArgumentParser(description="裁定收束机制（R50）")
    ap.add_argument("--assess", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = assess()
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        cj = sum(1 for r in rows if r["can_judge"])
        print("可机裁 %d / %d（其余=收束步骤）" % (cj, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
