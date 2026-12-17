"""undo_redemption · 撤销第39轮形式兑现（R40 诚实回退）

第39轮把 155 条 pending-rule 批量兑付为 doc: 泛化锚点 / R174 虚构 waive，
H1/H7 数字下降靠的是改 status + 套锚点，不是认知真被提炼成律
（promoted 8→8、H2 欠账 5→5 未动）。本程序精确逆操作：

  · 只动 landing_by == machine:rule_redemption 的条目（精确作用域）
  · 从兑现前备份恢复 landing / status / due
  · 删除 landing_by 标记（本轮机器兑现的痕迹）
  · 不碰 C 键 10 条（其 pending 是真边界，本就没被兑现）
  · 不碰存量合法落位（H-0173 等，landing_by 为空）
  · 幂等：第二次运行 n=0

守恒：撤销后 H7 应回到 165、H1 应回到 158（第39轮前真实读数）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENG = HERE.parent
QUEUE = ENG / "references" / "harvest-queue.json"
MARK = "machine:rule_redemption"


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def undo(backup_path, apply=False, root=None):
    q = _load(QUEUE)
    bak = _load(backup_path)
    before = {e.get("id"): e for e in bak.get("entries", [])}
    changed, missing = [], []
    for e in q.get("entries", []):
        if e.get("landing_by") != MARK:
            continue
        eid = e.get("id")
        orig = before.get(eid)
        if not orig:
            missing.append(eid)
            continue
        # 精确恢复三个字段
        e["landing"] = orig.get("landing")
        e["status"] = orig.get("status")
        if orig.get("due") is None:
            e.pop("due", None)
        else:
            e["due"] = orig["due"]
        e.pop("landing_by", None)  # 撤销机器兑现标记
        changed.append(eid)
    if apply and changed:
        QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"n": len(changed), "missing": missing, "ids": changed}


def selftest(verbose=True):
    fails, n = [], [0]

    def rep(ok, name, note=""):
        n[0] += 1
        if verbose:
            print("  %s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
        if not ok:
            fails.append(name)

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cur = {"entries": [
            {"id": "A", "landing": "doc:x#M1", "status": "landed", "landing_by": MARK},
            {"id": "B", "landing": "pending-rule:C29@2027-03-31", "status": "open"},  # C键真边界
            {"id": "C", "landing": "doc:real.md#sec", "status": "landed"},  # 存量合法
        ]}
        bak = {"entries": [
            {"id": "A", "landing": "pending-rule:fam:判据形态@2027-06-30", "status": "open"},
            {"id": "B", "landing": "pending-rule:C29@2027-03-31", "status": "open"},
            {"id": "C", "landing": "doc:real.md#sec", "status": "landed"},
        ]}
        cp, bp = td / "cur.json", td / "bak.json"
        cp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
        bp.write_text(json.dumps(bak, ensure_ascii=False), encoding="utf-8")
        global QUEUE
        old = QUEUE
        QUEUE = cp
        try:
            r = undo(bp, apply=True)
            rep(r["n"] == 1 and r["ids"] == ["A"], "只撤销机器兑现条目", str(r)[:60])
            after = _load(cp)
            a = after["entries"][0]
            rep(a["landing"].startswith("pending-rule:") and a["status"] == "open"
                and "landing_by" not in a,
                "精确恢复landing/status/去标记", str(a)[:80])
            b, c = after["entries"][1], after["entries"][2]
            rep(b["landing"].startswith("pending-rule:C29") and "landing_by" not in b,
                "C键真边界未动")
            rep(c["landing"] == "doc:real.md#sec" and "landing_by" not in c,
                "存量合法落位未动")
            r2 = undo(bp, apply=True)
            rep(r2["n"] == 0, "幂等（第二次n=0）", str(r2)[:50])
        finally:
            QUEUE = old
    if verbose:
        print("结论：%s（%d 条断言，失败 %d：%s）"
              % ("PASS" if not fails else "FAIL", n[0], len(fails),
                 ",".join(fails) or "-"))
    return 0 if not fails else 1


def main(argv=None):
    argv = argv or sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if "--apply" in argv:
        bak = next((a for a in argv if a.endswith(".json")), None)
        if not bak:
            print("需给出兑现前备份路径：--apply <backup.json>", file=sys.stderr)
            return 2
        r = undo(bak, apply=True)
        print(json.dumps(r, ensure_ascii=False)[:400])
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
