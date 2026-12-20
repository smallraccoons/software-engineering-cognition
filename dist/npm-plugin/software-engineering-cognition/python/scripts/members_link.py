#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""族—判据成员链接：cell 由 members 派生；覆盖与缺口都按判据算，不按格算。

缺陷（R159 实测，两条硬证据）
----------------------------
① **cell 是手填装饰**：7 个机制族里 6 族的 cell 与该族实现判据实际所在的格
   不一致（MM-02 手填 CAPACITY×CONTAIN，实现 check_references_budget 在
   CAPACITY×ALIGN；MM-05 手填 LEDGER×CONSERVE，实现两条都在 CAPACITY×CONSERVE）。
② **格缺这个量建立在错误映射上**：MM-02/MM-04/MM-05 的"格"里一条判据都没有，
   于是「12 个格有判据无机制」既可解读为"机制缺失"，也可解读为"坐标填错"，
   两者都无法从数字里分辨。

第一性判断：判据与族之间**没有边**，所以"覆盖"根本不可判
------------------------------------------------------
`cell_synth` 之前的做法是从判据 desc 里找族名/别名，猜「这条判据属不属于某族」。
实测假阳性：`check_trigger_receipt` 的 desc 写着「同族：软引用解耦的可解析性」，
于是整个 CRITERION×JUDGE 格被判成"已有机制、属登记缺"——而那条判据只是
**引用了**软引用解耦作对照。**指称（mention）不是归属（membership）**，
用散文承载归属必然互相污染。

故归属只认结构字段：`entry.members = [criterion, ...]`。由此三个量都变成可判：
  派生的 cell  —— members 的 criteria.cell 多数票（不一致即"跨格族"，本身合法但要报）
  覆盖率       —— 被任一 members 收录的判据 / 全部判据（分子分母都由结构算）
  未归属队列   —— 未被收录的判据按格聚合，**裁定对象变成"判据→族"**，不是"给格起名"

这一改把 Q2（格缺谁缺谁不缺）、Q3（单例格怎么办）、Q5（判据侧空白）收敛成
同一件事：**缺的是一条边，不是三类任务**。单例格不再需要"造一次性机制"——
只需问那一条判据属不属于某个已存在的族；不属于就不造（一条判据成不了机制）。

判据量（三量分报，不得合成一个数）
--------------------------------
  member_rate    族有 ≥2 成员的占比（族是否真的落到判据上）
  cover_rate     判据被某族收录的占比（沉淀是否被执行）
  cell_drift     派生 cell ≠ 手填 cell 的族数（族坐标是否可信）
"""
import argparse
import json
from collections import Counter
from pathlib import Path

MAP_REL = "archive/.mechanism-map.json"
IDX_REL = "archive/.criteria-index.json"
MIN_MEMBERS = 2


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def derive(root):
    """派生每族的 cell（members 多数票），并报 drift / 缺成员 / 悬空成员。"""
    root = Path(root)
    idx = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    mm = _load(root / MAP_REL, {}) or {}
    ents = mm.get("entries") or []
    owner, rows, drift, thin, dangling = {}, [], [], [], []
    majority_diff = []
    for e in ents:
        mem = [m for m in (e.get("members") or []) if m]
        cells = []
        for m in mem:
            if m not in idx:
                dangling.append({"family": e.get("family"), "member": m,
                                 "why": "members 指向不存在的判据"})
                continue
            c = tuple(idx[m].get("cell") or [])
            if len(c) == 2:
                cells.append(c)
            owner.setdefault(m, []).append(e.get("family"))
        cnt = Counter(cells)
        der = list(cnt.most_common(1)[0][0]) if cnt else []
        decl = e.get("cell_declared") or e.get("cell") or []
        cellset = set(cells)
        # 跨格族：成员落在多个格。合法（机制本来就跨对象），但必须报出来——
        # 它是"格坐标分歧"的机器可判形态，也是本族与邻族分化的证据。
        cross = [list(c) for c in cnt] if len(cnt) > 1 else []
        # 漂移的物理量＝「族坐标与实现是否有关」，不是「是否等于多数票」(R160 修正)。
        # declared 落在成员实际格集合内 → 坐标可信，哪怕不是多数票；
        # 落在集合外 → 坐标是手填装饰，这才是缺陷。
        # 原判据用 `der != decl` 会把 MM-10 这类「核心实现落在更一般对象 OBJ×REFER、
        # 外围实现落在 CRITERION×REFER」的合法跨格族判红——而那个分布恰恰是
        # "机制作用于更一般的对象"的正确形态，多数票在这里反而被具体对象带偏。
        d = bool(cells and decl and tuple(decl) not in cellset)
        maj = bool(cells and decl and tuple(decl) in cellset and der != decl)
        if d:
            drift.append({"family": e.get("family"), "declared": decl,
                          "derived": der, "members": mem, "n": len(mem)})
        if maj:
            majority_diff.append({"family": e.get("family"), "declared": decl,
                                  "derived": der, "n": len(mem)})
        if len(mem) < MIN_MEMBERS:
            thin.append({"family": e.get("family"), "n": len(mem),
                         "why": "成员 %d 条（< %d）：族未真正落到判据上，"
                                "「有机制」只是表的自述" % (len(mem), MIN_MEMBERS)})
        rows.append({"family": e.get("family"), "id": e.get("id"),
                     "declared": decl, "derived": der, "cross_cell": cross,
                     "members": mem, "n": len(mem), "drift": d,
                     "majority_diff": maj})
    total = len(idx)
    # R238：覆盖率的分母不含 infra。判据有两种合法身份（R160）：member 是
    # 可迁移机制的实例，infra 的对象是治理产物自身（台账/索引/收据）。
    # 分母里混进 infra，就把"基础设施没有族"算成"族库覆盖不足"——那是量纲错配，
    # 也正是持续挂着 WARN 的原因：它唯一能导向的动作是"把 infra 硬塞进族"（造假）。
    # 判据量是「机制类判据有没有族」，故分母＝total − infra。
    infra = [n for n, v in idx.items() if (v or {}).get("mech_role") == "infra"]
    cov = [n for n in idx if n in owner]
    judged = max(0, total - len(infra))
    _univ = {n: v for n, v in idx.items() if n not in set(infra)}
    return {"ok": not thin and not dangling,
            "families": len(ents), "n_criteria": total, "n_infra": len(infra),
            "member_rate": round(len([r for r in rows if not r["drift"] and r["n"] >= MIN_MEMBERS])
                                 * 100.0 / len(ents), 1) if ents else 0.0,
            "cover_rate": round(len(cov) * 100.0 / judged, 1) if judged else 0.0,
            "covered": len(cov), "uncovered": max(0, judged - len(cov)),
            "drift": drift, "thin": thin, "dangling": dangling,
            "majority_diff": majority_diff,
            "rows": rows,
            "uncovered_by_cell": _by_cell(_univ, owner),
            "multi_owner": {k: v for k, v in owner.items() if len(v) > 1}}


def _by_cell(idx, owner):
    """未归属判据按格聚合 —— 这是新的裁定队列的原料。"""
    out = {}
    for n, v in idx.items():
        if n in owner:
            continue
        c = v.get("cell") or []
        key = "×".join(c) if len(c) == 2 else "UNCATED"
        out.setdefault(key, []).append(n)
    return dict(sorted(out.items(), key=lambda x: -len(x[1])))


def adopt(root, criterion, family, note=""):
    """把一条判据收进某族（唯一写入口）。族与判据都须存在。"""
    root = Path(root)
    idx = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    mm = _load(root / MAP_REL, {}) or {}
    if criterion not in idx:
        raise SystemExit("判据不存在：%s（归属不能指向空气）" % criterion)
    tgt = None
    for e in mm.get("entries") or []:
        if family in (e.get("family"), e.get("id")):
            tgt = e
    if tgt is None:
        raise SystemExit("族不存在：%s（先命名并登记族，再收成员）" % family)
    mem = tgt.setdefault("members", [])
    if criterion not in mem:
        mem.append(criterion)
        tgt["members_by"] = (tgt.get("members_by") or "") + " +%s" % (note or "cli")
        (root / MAP_REL).write_text(
            json.dumps(mm, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    r = derive(root)
    row = [x for x in r["rows"] if x["family"] == tgt["family"]][0]
    print("已收 %s → %s；该族派生格 %s（手填 %s）%s"
          % (criterion, tgt["family"], row["derived"], row["declared"],
             "⚠ 漂移" if row["drift"] else ""))


def rehome(root, criterion, from_family, to_family, note=""):
    """R357：按共享失败机理把判据从一族迁到另一族（唯一迁移写入口，保留举证）。

    第一性：多归属/错归属要能修，但修不能是手改 JSON 丢证据。迁移是**归属决策**：
    必须带 why；源族 member_moves 留 {member,from,to,why,by}，源/目标 members_by
    同步追加轨迹。数量不参与任何条件——R356 已撤 FAMILY_CAP。
    """
    root = Path(root)
    idx = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    mm = _load(root / MAP_REL, {}) or {}
    if criterion not in idx:
        raise SystemExit("判据不存在：%s（归属不能指向空气）" % criterion)
    why = str(note or "").strip()
    if not why:
        raise SystemExit("迁族必须带 --note（共享失败机理的举证；无理由不得挪人）")
    ents = mm.get("entries") or []
    src = tgt = None
    for e in ents:
        if from_family in (e.get("family"), e.get("id")):
            src = e
        if to_family in (e.get("family"), e.get("id")):
            tgt = e
    if src is None or tgt is None:
        raise SystemExit("源族或目标族不存在：%s → %s" % (from_family, to_family))
    if src is tgt:
        raise SystemExit("源族与目标族相同：%s" % from_family)
    if criterion not in (src.get("members") or []):
        raise SystemExit("判据 %s 不在源族 %s 的 members（拒绝凭声明迁移）"
                         % (criterion, src.get("family")))
    if criterion in (tgt.get("members") or []):
        raise SystemExit("判据 %s 已在目标族 %s（多归属请走 --adopt，不冒充迁移）"
                         % (criterion, tgt.get("family")))
    src["members"] = [m for m in src["members"] if m != criterion]
    tgt.setdefault("members", []).append(criterion)
    src.setdefault("member_moves", []).append({
        "member": criterion, "from": src.get("id"), "to": tgt.get("id"),
        "why": why, "by": "R357"})
    tgt["members_by"] = (tgt.get("members_by") or "") + " +R357：%s（%s）" % (why, criterion)
    src["members_by"] = (src.get("members_by") or "") + " −R357：%s 迁出→%s（%s）" % (
        criterion, tgt.get("family"), why)
    (root / MAP_REL).write_text(
        json.dumps(mm, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    r = derive(root)
    row = [x for x in r["rows"] if x["family"] == tgt["family"]][0]
    return {"moved": criterion, "from": src["family"], "to": tgt["family"],
            "target_n": row.get("n"), "target_cell": row.get("derived")}


def _cli():
    ap = argparse.ArgumentParser(description="族—判据成员链接（cell 派生 + 覆盖）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--adopt", help="收判据进族：criterion 名")
    ap.add_argument("--family", help="目标族名或 id")
    ap.add_argument("--note", default="")
    ap.add_argument("--rehome", help="R357：按共享失败机理迁族：criterion 名")
    ap.add_argument("--from-family", help="rehome 源族名或 id")
    ap.add_argument("--to-family", help="rehome 目标族名或 id")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.rehome:
        if not (a.from_family and a.to_family):
            raise SystemExit("--rehome 须配 --from-family 与 --to-family")
        r = rehome(a.root, a.rehome, a.from_family, a.to_family, a.note)
        print(json.dumps(r, ensure_ascii=False))
        return
    if a.adopt:
        if not a.family:
            raise SystemExit("--adopt 须配 --family")
        adopt(a.root, a.adopt, a.family, a.note)
        return
    r = derive(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    print("族 %d｜有成员率的族 %.1f%%｜判据覆盖 %d/%d＝%.1f%%｜格漂移 %d 族"
          % (r["families"], r["member_rate"], r["covered"], r["n_criteria"],
             r["cover_rate"], len(r["drift"])))
    for x in r["drift"]:
        print("  ⚠ 格漂移 %-8s 手填 %s → 派生 %s"
              % (x["family"], "×".join(x["declared"]), "×".join(x["derived"])))
    for x in r["thin"]:
        print("  ✗ 成员不足 %-8s %d 条" % (x["family"], x["n"]))
    print("  未归属 %d 条，按格 Top5：%s" % (r["uncovered"],
          [(k, len(v)) for k, v in list(r["uncovered_by_cell"].items())[:5]]))


if __name__ == "__main__":
    _cli()
