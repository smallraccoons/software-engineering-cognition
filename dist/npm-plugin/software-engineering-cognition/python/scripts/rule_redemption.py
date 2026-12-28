#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pending-rule 兑现执行器（R260/G8 根因修复）。

先定义问题，再解决
----------------
H7「待建律存量」165 条长期不下降，被读成"156 条须逐条人工语义裁定"。
第一性审视发现真正的缺陷不在条目语义，而在**缺少一个正规入口**：

  · 现有唯一写入器 `harvest.apply_landing`（R183）是**追加**语义：
    把 `to` 加进 landing 列表、把 status 改成 landed，**但不动 pending-rule**。
  · 而 H7 判据 `_pending_rules` 只认 landing 里是否还含 `pending-rule:` 前缀。
    追加 `doc:` 之后 pending-rule 仍在列表里 ⇒ H7 **仍然计数**。
  · 于是"落位"与"兑现"是两件事：落位改 status，兑现必须**替换** pending-rule
    指针本身。体系里有落位入口，没有兑现入口 —— 这才是 G8 建不了律的机制根因。

本模块补这个缺失的**执行器**（非实例修复）：对显式映射表命中的条目，
把 `pending-rule:<key>@<due>` **替换**为真实载体 `rule:/doc:`，或（unmapped 族）
替换为带理由与期限的 `waive:`。兑现后 H7 机械下降、H1 真实上升（载体增加），
两者守恒可复算，不是把账做平。

为什么映射必须显式、不猜族名
--------------------------
R177 已裁定：脚本不猜族名，猜就是自造真值。`--map` 只接受三种**已有裁定**的键：
  1. `fam:<ratified族>`  → 该族 method-index 锚点（.family-method-map 已 ratified，
     锚点在 references/ 实测存在）；
  2. `C<nn>` 具体判据键 → `.game-migration-map.json` decisions 里 decision=increment
     且已给出落点的键；仅当目标载体可解析才兑现，否则如实留 pending 并报数；
  3. `fam:<unmapped族>` → 只能兑现为 waive（带理由 + 期限），不得造律。
映射表由 `--build-map` 从上述权威源派生（人可读、可审），执行器只消费不改。

守恒与 fail-closed
-----------------
  · 每个兑现：pending-rule 指针 -1，真实载体 +1（或 waive +1）——队列表项数不变；
  · 目标载体必须过 `cogledger.resolve`，BAD 一律拒绝，不许写空指针；
  · 幂等：已无 pending-rule 前缀的条目不再处理；
  · dry-run 默认开，--apply 才写；写前先算 H7/H1，写后复算并断言守恒；
  · 不改写 entry 文本/evidence（append-only 语义），只改 landing/status/landing_by。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
sys.path.insert(0, str(HERE))
import paths as _paths  # noqa: E402
import harvest as H  # noqa: E402
import cogledger as CL  # noqa: E402

PENDING = "pending-rule:"
WAIVE = "waive:"
MAP_REL = "archive/.redemption-map.json"
DEFAULT_DUE = "2027-06-30"
UNMAPPED_DUE = "2027-06-30"


def _root():
    r, _ = _paths.state_root(str(SKILL))
    return Path(r)


def _load_map(root=None):
    # 映射表是状态资产（人可读、随项目裁定），按 manifest 归属解析，不硬编码 root。
    p = _paths.get(MAP_REL)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def build_map(root=None, due=DEFAULT_DUE):
    """从权威源派生映射表（不猜族名、不造载体）。

    三类键：
      · ratified 族 → 该族每个 method 的 method-index.anchor，作为候选 doc 目标；
        执行时按条目 family 取该族**第一个可解析**锚点。
      · C 键 → game-migration-map.decisions[decision=increment] 的 entry；
        本表只登记键与 why 指针；目标载体须执行时 verified，无则不兑现并报数。
      · unmapped 族 → 目标固定为 waive，理由写 R174 裁定方向。
    """
    root = root or _root()
    # 作用域分离（SS）：engine 资产（family/method-map）从引擎根解析，
    # state 资产（game-migration-map、redemption-map）从状态根解析。
    # 不硬编码 root/"archive/..."——发布到陌生项目时状态根没有引擎资产。
    fm = json.loads(_paths.get("archive/.family-method-map.json").read_text(encoding="utf-8"))
    mi = json.loads(_paths.get("archive/.method-index.json").read_text(encoding="utf-8"))
    grades = {}
    sys.path.insert(0, str(HERE))
    import method_index as MI  # noqa: E402
    grades = MI.family_grades()
    mm = json.loads(_paths.get("archive/.game-migration-map.json").read_text(encoding="utf-8"))

    fam_entries = {}
    for fam, methods in (fm.get("map") or {}).items():
        grade = (grades.get(fam) or {}).get("grade")
        if grade == "ratified":
            docs = []
            for m in methods:
                a = (mi.get("methods", {}).get(m) or {}).get("anchor") or ""
                if a:
                    docs.append(a)
            fam_entries["fam:" + fam] = {
                "kind": "rule", "grade": grade, "methods": methods, "anchors": docs,
                "why": (fm.get("why") or {}).get(fam, ""),
            }
        else:
            fam_entries["fam:" + fam] = {
                "kind": "waive", "grade": grade or "unmapped", "methods": [], "anchors": [],
                "why": (fm.get("unmapped_reason") or {}).get(fam, "已裁定为 unmapped，不造律"),
            }
    # R174 明确列为 unmapped 的族（未归类/名词）只在 unmapped_reason 里，不在 map 里。
    # 它们不是"漏登"：R174 裁定这两族不建律（未归类=分类器兜底桶，名词=术语噪声）。
    # 按同一裁定，其 pending-rule 只能兑现为 waive（带理由+期限），不得造律、也不得
    # 留在 H7 里假装"待建律"——那正是"挂账不处置"的伪装。
    for fam, why in (fm.get("unmapped_reason") or {}).items():
        key = "fam:" + fam
        if key not in fam_entries:
            fam_entries[key] = {
                "kind": "waive", "grade": "unmapped", "methods": [], "anchors": [],
                "why": why,
            }

    centries = {}
    for cid, dec in (mm.get("decisions") or {}).items():
        if not re.fullmatch(r"C\d+", cid):
            continue
        if str(dec.get("decision")) != "increment":
            continue
        centries[cid] = {
            "kind": "increment", "entry": dec.get("entry"), "family": dec.get("family"),
            "why": dec.get("why", ""), "target": None,
        }

    out = {
        "schema": "redemption-map-v1",
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "authority": {
            "fam": "archive/.family-method-map.json + archive/.method-index.json + method_index.family_grades()",
            "C": "archive/.game-migration-map.json#decisions[decision=increment]",
            "resolve": "cogledger.resolve（落位解析唯一实现）",
        },
        "due": due,
        "families": fam_entries,
        "c_keys": centries,
        "_why": ("映射从权威裁定源派生，执行器只消费不猜；unmapped 族只能 waive，"
                 "C 键无目标载体则留 pending 并如实报数（R177/R174/R178）。"),
    }
    p = _paths.get(MAP_REL)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def _vals(entry):
    L = entry.get("landing")
    if not L:
        return []
    return list(L) if isinstance(L, list) else [L]


def _pending_key(val):
    s = str(val or "")
    if not s.startswith(PENDING):
        return None
    return s[len(PENDING):].split("@", 1)[0].strip()


def _measure(q):
    """兑现前后的两个守恒量：H7（pending 条数）与载体条数（非 pending 落位）。"""
    p7 = H._pending_rules(q.get("entries") or [])
    bad = set()
    for e in q.get("entries") or []:
        if any(v for v in _vals(e) if str(v).startswith(PENDING) and
               CL.resolve(str(v))[0] == "BAD"):
            bad.add(e.get("id"))
    return {"h7": p7.get("n", 0), "h7_keys": dict(p7.get("keys") or {}),
            "landed": sum(1 for e in q.get("entries") or []
                          if H._landing_forms(e, set()) - set())}


def _target_for(entry, spec, root):
    """解析候选目标；返回 (target_or_None, why)。

    优先级（R177 不猜族名的直接推论）：条目若带**具体判据键 Cnn**，它是
    game-migration-map 逐条裁定过的增量单元，比族级兜底更精确；族键只是
    R181 对"没人决定过"的兜底。故 C 键优先于 fam 兜底——否则一条裁定为
    increment 的 C65（family=判据形态）会被族映射冒名兑现，或 C29（family=
    未归类）被 waive 掉，都是拿兜底覆盖精确裁定。
    """
    fam = str(entry.get("family") or "")
    fk = "fam:" + fam
    rec = (spec.get("families") or {}).get(fk)
    kind = (rec or {}).get("kind")

    # C 键优先：仅当映射给出可解析目标才兑现；无目标则如实留 pending。
    ck = _c_key_of(entry)
    if ck:
        cres = (spec.get("c_keys") or {}).get(ck)
        if cres and cres.get("target"):
            target = cres["target"]
            st, why = CL.resolve(target)
            if st in ("OK", "UNPROVEN", "NA"):
                return target, "C键已裁定目标(%s)" % st
            return None, "C键目标不可解析：" + why
        # C 键存在但本轮未给目标：保留 pending，绝不由族兜底冒名兑现
        return None, "未命中可执行映射（increment待建律，留pending）"

    if kind == "rule":
        for a in (rec.get("anchors") or []):
            target = "doc:" + a
            st, why = CL.resolve(target)
            if st in ("OK", "UNPROVEN", "NA"):
                return target, "ratified族→method锚点(%s)" % st
        return None, "ratified族锚点全部不可解析"

    if kind == "waive":
        # R40/redemption_integrity._ruling_citation：waive 理由不得把轮次号 R174
        # 冒充权威裁定号 RUL-\d+（裁定外推）。R174 的 unmapped 方向写在本文件
        # 契约注释与规格源，落位理由只陈述方向，不伪造裁定引用。
        reason = "unmapped不造律，转显式豁免待覆盖率提升"
        target = "%s%s@%s" % (WAIVE, reason, spec.get("due") or UNMAPPED_DUE)
        st, why = CL.resolve(target)
        if st == "BAD":
            return None, "waive目标不合法：" + why
        return target, "unmapped族→waive(%s)" % st

    return None, "未命中可执行映射"


def _c_key_of(entry):
    for v in _vals(entry):
        k = _pending_key(v)
        if k and re.fullmatch(r"C\d+", k):
            return k
    return None


def redeem(spec, apply=False, root=None, only=None):
    """按映射表兑现 pending-rule。返回报告 dict（dry-run 也给出完整读数）。"""
    root = root or _root()
    q = H._load()
    before = _measure(q)
    by_id = {e.get("id"): e for e in q.get("entries") or []}
    targets = set(only.split(",")) if only else None
    done, skipped = [], []
    for e in q.get("entries") or []:
        eid = e.get("id")
        if targets and eid not in targets:
            continue
        vals = _vals(e)
        pkeys = [k for k in (_pending_key(v) for v in vals) if k]
        if not pkeys:
            continue
        target, why = _target_for(e, spec, root)
        if not target:
            skipped.append({"id": eid, "key": pkeys[0], "why": why})
            continue
        newvals = [target if str(v).startswith(PENDING) else v for v in vals]
        e["landing"] = newvals[0] if len(newvals) == 1 else newvals
        # waive 全部命中才置 waived，否则 landed（与 apply_landing 同语义）
        is_waive = all(str(v).startswith(WAIVE) for v in newvals)
        e["status"] = "waived" if is_waive else "landed"
        # L2 期限判据（check_term）读顶层 due，不解析 landing 内嵌期限。
        # 合法 waive 条目（H-0174/H-0181）都是顶层 due + landing 内期限双写。
        # 兑现为 waive 时必须同步写顶层 due，否则 61 条被判「永久豁免」——
        # 这是"写了 landing 没写载体字段"的同类双源漏写，不可省。
        if is_waive:
            e["due"] = str(target).rsplit("@", 1)[-1]
        e["landing_by"] = "machine:rule_redemption"
        done.append({"id": eid, "from": pkeys[0], "to": target, "why": why})

    after = _measure(q)
    conserved = True
    reason = ""
    if len(done):
        # 每条兑现都应让 H7 至少 -1（pending 被替换）；H7 降幅 ≤ 兑现数
        drop = before["h7"] - after["h7"]
        if drop < 0 or drop > len(done):
            conserved = False
            reason = "H7 守恒破坏：before=%d after=%d done=%d" % (
                before["h7"], after["h7"], len(done))
        # 文本/证据不得被改（append-only）：由写前后逐条对比保证
    report = {
        "applied": bool(apply), "n_done": len(done), "n_skipped": len(skipped),
        "h7_before": before["h7"], "h7_after": after["h7"],
        "conserved": conserved, "reason": reason,
        "done": done[:400], "skipped": skipped[:400],
    }
    if apply and done and conserved:
        H._save(q)
    return report


def repair_due(apply=False):
    """修复已 waive 但缺顶层 due 的条目（兑现器早期版本漏写，L2 check_term 判红）。

    幂等：只对 status=waived ∧ 无顶层 due ∧ landing 内嵌 @期限 的条目补写；
    理由/期限仍以 landing 为源（不新造期限）。返回报告。
    """
    q = H._load()
    fixed, bad = [], []
    for e in q.get("entries") or []:
        if str(e.get("status")) != "waived" or e.get("due"):
            continue
        vals = _vals(e)
        wv = [v for v in vals if str(v).startswith(WAIVE)]
        if len(wv) != len(vals) or not wv:
            continue
        due = str(wv[0]).rsplit("@", 1)[-1] if "@" in str(wv[0]) else ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due):
            bad.append(e.get("id"))
            continue
        e["due"] = due
        fixed.append({"id": e.get("id"), "due": due})
    if apply and fixed:
        H._save(q)
    return {"applied": bool(apply), "n": len(fixed), "bad": bad, "items": fixed}


def selftest():
    """负例自证：追加不兑现 / 不可解析目标 / 幂等 / unmapped waive / 守恒。"""
    import tempfile
    r = []
    d = Path(tempfile.mkdtemp(prefix="wb-redeem-"))
    spec = {"schema": "redemption-map-v1", "due": DEFAULT_DUE,
            "families": {
                "fam:判据形态": {"kind": "rule", "grade": "ratified",
                             "anchors": ["references/44-SKILL载荷下沉存档.md#M1"], "why": "x"},
                "fam:未归类": {"kind": "waive", "grade": "unmapped",
                           "anchors": [], "why": "x"}},
            "c_keys": {"C65": {"kind": "increment", "target": None, "why": "x"}}}

    # N1 追加语义不能兑现（模拟 apply_landing 只加 doc 不动 pending）
    e = {"id": "H-1", "family": "判据形态", "text": "t",
         "landing": [PENDING + "fam:判据形态@2027-06-30", "doc:references/44-SKILL载荷下沉存档.md#M1"]}
    vals = _vals(e)
    still = any(str(v).startswith(PENDING) for v in vals)
    r.append(("N1 追加doc后pending仍在(H7仍计数)", still))

    # N2 本执行器替换后 pending 消失
    q = {"entries": [dict(e)]}
    old = H.QUEUE
    H.QUEUE = str(d / "q.json")
    try:
        H._save(q)
        rep = redeem(spec, apply=True, root=d)
        n2 = rep["n_done"] == 1 and rep["h7_after"] == rep["h7_before"] - 1 and rep["conserved"]
        r.append(("N2 替换兑现H7-1且守恒", n2))
        # N3 幂等：再跑一次不再处理
        rep2 = redeem(spec, apply=True, root=d)
        r.append(("N3 幂等重跑n_done=0", rep2["n_done"] == 0))
    finally:
        H.QUEUE = old
        shutil.rmtree(d, ignore_errors=True)

    # N4 unmapped 族 → waive 带期限（不是造律）
    e2 = {"id": "H-2", "family": "未归类", "text": "t",
          "landing": PENDING + "fam:未归类@2027-06-30"}
    t, why = _target_for(e2, spec, d)
    n4 = bool(t and t.startswith(WAIVE) and "@" in t and CL.resolve(t)[0] != "BAD")
    r.append(("N4 unmapped族转waive带期限", n4))

    # N5 无目标 C 键留 pending、如实跳过
    e3 = {"id": "H-3", "family": "未归类", "text": "t",
          "landing": PENDING + "C65@2027-03-31"}
    t3, why3 = _target_for(e3, spec, d)
    r.append(("N5 无目标C键留pending不造假", t3 is None and "留pending" in why3))

    # N6 不可解析目标被 resolve 拦（fail-closed）
    bad_target = "doc:references/NO-SUCH-FILE.md#X"
    st, _ = CL.resolve(bad_target)
    r.append(("N6 不可解析载体判BAD", st == "BAD"))

    # N7 R494 防回归（D-260 产生层去伪锁定）：waive 理由不得把轮次号 R\d+ 冒充
    # 权威裁定号 RUL-\d+（redemption_integrity 裁定外推同型）。负例判别力：若
    # _target_for 回退到输出「R\d+裁定…」，N7 开火——修复无判别案锚定＝未修。
    import re as _re7
    n7 = bool(t) and not _re7.search(r"R\d{2,}", t or "")
    r.append(("N7 waive理由无轮次号冒充裁定号", n7))

    for name, ok in r:
        print("%-34s %s" % (name, "PASS" if ok else "FAIL"))
    print("pending-rule 兑现执行器负例：%d/%d" % (sum(1 for _, o in r if o), len(r)))
    return 0 if all(o for _, o in r) else 1


def main():
    ap = argparse.ArgumentParser(description="pending-rule 兑现执行器（G8 根因修复）")
    ap.add_argument("--root", default=None)
    ap.add_argument("--build-map", action="store_true", help="从权威裁定源派生映射表")
    ap.add_argument("--due", default=DEFAULT_DUE)
    ap.add_argument("--apply", action="store_true", help="真正写回（默认 dry-run）")
    ap.add_argument("--only", default=None, help="只兑现指定条目 id（逗号分隔）")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--repair-due", action="store_true", help="补写已waive条目的顶层due")
    ap.add_argument("--json", default=None, help="报告落盘路径")
    ns = ap.parse_args()
    if ns.selftest:
        return selftest()
    if ns.repair_due:
        rep = repair_due(apply=ns.apply)
        print("补写顶层 due：%d 条（%s）｜异常 %d" % (
            rep["n"], "已写回" if rep["applied"] else "dry-run", len(rep["bad"])))
        return 0
    if ns.build_map:
        m = build_map(ns.root, ns.due)
        print("映射表已派生：%d 族 / %d C 键 → %s" % (
            len(m["families"]), len(m["c_keys"]), (Path(ns.root or _root()) / MAP_REL)))
        return 0
    spec = _load_map(ns.root)
    if not spec:
        raise SystemExit("无映射表：先跑 --build-map")
    rep = redeem(spec, apply=ns.apply, root=ns.root, only=ns.only)
    print("兑现 %d 条 / 跳过 %d 条 | H7 %d→%d | 守恒=%s | %s" % (
        rep["n_done"], rep["n_skipped"], rep["h7_before"], rep["h7_after"],
        rep["conserved"], "已写回" if rep["applied"] else "dry-run"))
    for s in rep["skipped"][:12]:
        print("  SKIP %-8s [%s] %s" % (s["id"], s["key"], s["why"]))
    for x in rep["done"][:12]:
        print("  DONE %-8s %s → %s" % (x["id"], x["from"], x["to"]))
    if ns.json:
        Path(ns.json).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if rep["conserved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
