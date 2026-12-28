#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""格缺候选聚合器：把「12 个空格」从**数字**变成**可签收的裁定队列**。

缺陷（R156/R157 实测，非推断）
----------------------------
`xdomain.cell_gap` 能报「12 个有判据的格无机制条目（32 条判据，59%）」，
然后就没有下文了——缺口只被**测量**，从未被**产出**。
后果：缺口数字每轮原样复现，人既不知道缺的是哪一类，也不知道该从哪起手，
于是"补格"永远排在"再写一条判据"之后。这正是 A2（触发≠消费）在
"缺口→补格"这条边上的复现：量有了，产出边没有。

第一性判断：**候选只能从"多判据同格"里聚，不能从单条判据里造**
----------------------------------------------------------------
一条判据是实例，两条以上同格判据才有资格声称"这里存在一个可迁移机制"
（否则就是"为填格造族"——造出来的族名连自己都不迁移）。
故本模块的判据量与判定分三档，**不得混算**：
  pending  同格 ≥2 条判据，且存在 df≥2 的共现词 → 证据充分，可裁定
  thin     同格 ≥2 条判据，但无共现词 → 机器证据不足，须人读判据原文
  single   同格仅 1 条判据 → **不合成族**；要么显式造一次性机制，要么 waive
裁定动作（人做，机器只记账，不代命名）：
  named    已命名并登记进 .mechanism-map.json；audit 校验族名**真在表里**
  waived   显式放弃，须带理由与到期日（无到期日＝永久豁免，禁止）

机器不做什么
------------
不生成族名、不写 mechanism-map、不把 thin 当 pending 上报。
族名必须人给：机器的产出是「格 + 同格判据清单 + 共现词表 + 命名槽位」，
命名是判断而非计算，交给计算就是造假达标。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402  （引擎资产只在引擎根，不从状态根拼：SS/R164）

IDX_REL = "archive/.criteria-index.json"
QUEUE_REL = "archive/.cell-candidates.json"
CJK = re.compile(r"[\u4e00-\u9fff]+")
# 虚词/助词二字母：出现在 bigram 任一端即丢弃（否则共现词全是"的与和"碎片）
STOP = set("的了是在与和及或不为对须皆均即其该此这那个条项目时后前中上下可请需应"
           "已未很更最并而且但如若则所被把从向于以之者也都很")
MIN_N = 2          # 同格判据数下限：低于此不合成族
TOP_TERMS = 8


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _bigrams(s):
    """2–3 字 n-gram。三元组必须同时取：只取二元会产出「役边」「费守」
    这类跨词碎片（"退役边"被切成"役边"），证据看起来像打字错误，
    人就再也不看队列了——证据的可读性决定它会不会被消费。"""
    out = set()
    for seg in CJK.findall(s or ""):
        for n in (2, 3):
            for i in range(len(seg) - n + 1):
                b = seg[i:i + n]
                if b[0] in STOP or b[-1] in STOP:
                    continue
                if any(ch in STOP for ch in b):
                    continue
                out.add(b)
    return out


def _cells(root):
    """返回 {cell: [{name, desc, scope}]}，只含有判据的格。"""
    idx = _load(Path(root) / IDX_REL, {})
    out = {}
    for name, v in (idx.get("criteria") or {}).items():
        c = v.get("cell") or []
        if len(c) != 2:
            continue
        out.setdefault(tuple(c), []).append(
            {"name": name, "desc": str(v.get("desc") or ""),
             "scope": str(v.get("scope") or ""),
             # 证据载体三处：desc（判什么）/ scope（对谁判）/ quantum（怎么判）。
             # 只读 desc，等于只用三分之一的物理量求和，证据自然永远不足。
             "quantum": str(v.get("quantum") or ""),
             "text": " ".join([str(v.get("desc") or ""),
                               str(v.get("scope") or ""),
                               str(v.get("quantum") or "")])})
    return out, idx


def _mech_cells(root):
    d = _load(Path(root) / "archive/.mechanism-map.json", {})
    return {tuple(e.get("cell") or []) for e in (d.get("entries") or [])}


def _merge(terms):
    """同 df 的重叠 n-gram 合并成最大连续跨度。

    "消费守" 与 "费守卫" df 相同且重叠 2 字 ⇒ 它们的并 "消费守卫" 才是真词。
    只靠"取最长 n-gram"解决不了，因为 4 字组合根本没被枚举；必须按重叠合并。
    """
    out = list(terms)
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                if a in b or b in a:
                    out[i] = a if len(a) >= len(b) else b
                    out.pop(j)
                    changed = True
                    break
                # 前后缀重叠 ≥2 字（连续）→ 合并
                for k in range(min(len(a), len(b)) - 1, 1, -1):
                    if a[-k:] == b[:k]:
                        out[i] = a + b[k:]
                        out.pop(j)
                        changed = True
                        break
                    if b[-k:] == a[:k]:
                        out[i] = b + a[k:]
                        out.pop(j)
                        changed = True
                        break
                if changed:
                    break
            if changed:
                break
    return out


def _terms(members):
    """同格共现词：df≥2 的中文 n-gram，按 df 降序、词长次之。

    两级清洗：① 被同 df 或更高 df 的三元包含的二元＝碎片，丢弃；
    ② 同 df 重叠的三元合并成最长连续跨度（"消费守"+"费守卫"→"消费守卫"）。
    """
    df = {}
    for m in members:
        for b in _bigrams(m.get("text") or m["desc"]):
            df[b] = df.get(b, 0) + 1
    got = [(b, n) for b, n in df.items() if n >= 2]
    longer = [(b, n) for b, n in got if len(b) == 3]
    got = [(b, n) for b, n in got
           if len(b) == 3 or not any(b in lb and ln >= n for lb, ln in longer)]
    by_df = {}
    for b, n in got:
        by_df.setdefault(n, []).append(b)
    merged = []
    for n, bs in by_df.items():
        for span in _merge(bs):
            merged.append((span, n))
    merged.sort(key=lambda x: (-x[1], -len(x[0]), x[0]))
    return [{"term": b, "df": n} for b, n in merged[:TOP_TERMS]]


def _fams(root):
    """已有机制族的族名与别名 → 格坐标。"""
    d = _load(Path(root) / "archive/.mechanism-map.json", {}) or {}
    out = {}
    for e in (d.get("entries") or []):
        cell = tuple(e.get("cell") or [])
        for k in [e.get("family")] + list(e.get("aliases") or []):
            if k:
                out[k] = cell
    return out


def _member_index(root):
    """{criterion: [family]} —— 由 mechanism-map 的 members 反查（唯一权威源）。"""
    d = _load(Path(root) / "archive/.mechanism-map.json", {}) or {}
    out = {}
    for e in (d.get("entries") or []):
        for m in (e.get("members") or []):
            out.setdefault(m, []).append(e.get("family"))
    return out


def classify(root, members, cell):
    """格缺按**判据是否已归属某族**判，不按「表里有没有这个格的条目」判。

    三态（不得混算）：
      covered       格内判据全部已被某族收录 → 不入队（该格已有机制实现）
      partial       部分被收录 → 队列给出**未收录的那几条**，裁定动作是「收成员」
      no_mechanism  一条都没被收录 → 真缺：要么造族（须 ≥2 条同质判据），要么 waive

    为什么不从 desc 猜归属：R159 实测，`check_trigger_receipt` 的 desc 写着
    「同族：软引用解耦的可解析性」，于是整个 CRITERION×JUDGE 格被判成"已有机制"。
    指称（mention）不是归属（membership）；归属只认结构字段 members。
    """
    idx = _member_index(root)
    # R50：infra 判据（mech_role=infra，对象=治理产物，合法不归族）也算「已归属」——
    # 它不是缺口。原实现只看 members，infra 被当 uncovered → CGQ 假积压（实测 9 格 27 条全 infra）。
    ci = ((_load(root / IDX_REL, {}) or {}).get("criteria") or {})
    infra = {n for n, v in ci.items() if (v or {}).get("mech_role") == "infra"}
    cov = [m["name"] for m in members if m["name"] in idx or m["name"] in infra]
    unc = [m["name"] for m in members if m["name"] not in idx and m["name"] not in infra]
    def _by(m):
        # infra 不属于 member_index（无族），covered_by 里记 [infra] 标注
        return idx[m] if m in idx else ["infra"]

    if not unc:
        return "covered", {"covered_by": {m: _by(m) for m in cov}}
    if cov:
        return "partial", {"covered_by": {m: _by(m) for m in cov},
                           "uncovered": unc,
                           "why": "格内 %d 条已被族收录、%d 条未收录：裁定动作是收成员，"
                                  "不是给格起名" % (len(cov), len(unc))}
    return "no_mechanism", {"uncovered": unc,
                            "why": "格内 %d 条判据均未归属任何族" % len(unc)}


def synth(root):
    """生成/更新裁定队列。已裁定的状态**保留**（append-only 语义）。"""
    root = Path(root)
    cells, idx = _cells(root)
    have = _mech_cells(root)
    old = _load(root / QUEUE_REL, {}) or {}
    keep = {tuple(c.get("cell") or []): c for c in (old.get("cells") or [])}

    out, stat = [], {"pending": 0, "thin": 0, "single": 0, "named": 0, "waived": 0}
    for cell, members in sorted(cells.items(), key=lambda x: -len(x[1])):
        kind0, _k0 = classify(root, members, cell)
        if kind0 == "covered":
            continue                      # 格内判据已被族覆盖：该格不缺机制
        prev = keep.get(cell) or {}
        terms = _terms(members) if len(members) >= MIN_N else []
        kind, kins = classify(root, members, cell)
        if len(members) < MIN_N:
            state = "single"
        elif kind == "partial":
            # R50：格内判据**部分已被族收录**（kind=partial）时，裁定动作是「收成员」
            # （members_link.adopt），不是「给格起名」——原实现只看 len/terms，
            # 把 partial 也当 pending 待命名（假缺口）。
            state = "partial"
        elif terms:
            state = "pending"
        else:
            state = "thin"
        # 只有**裁定态**可保留；pending/thin/single 是机器测量的当下事实，
        # 若一并保留，新判据加进格内后状态仍停在旧档（R158 实测：CAPACITY×CONSERVE
        # 已有 2 条判据却一直显示 single，因为上轮测出 single 后被锁死）。
        # 机器档与裁定档混用一个字段，等于让「测量结果」获得「结论」的豁免权。
        if prev.get("state") in ("named", "waived", "merged"):
            state = prev["state"]
        rec = {
            "cell": list(cell),
            "n_criteria": len(members),
            "evidence": [m["name"] for m in members],
            "evidence_desc": [{"criterion": m["name"], "desc": m["desc"]} for m in members],
            "cooccur": terms,
            "kind": kind,
            "kind_detail": kins,
            "state": state,
            # 命名槽位：机器只搭结构，值由人给
            "family": prev.get("family"),
            "naming_slot": {
                "invariant": "凡 <对象:%s> 处于 <关系:%s> 时，必须 <不变量>" % cell,
                "aliases": "至少 2 个别名，覆盖其他域的叫法（如本域外怎么称这件事）",
                "transfer": "写清可迁移/不可迁移各一条，否则等于匿名机制",
                "case": "登记时同步加 1 条真值 case（只加别名＝字典自证）",
            } if state in ("pending", "thin", "single") else None,
            "waive": prev.get("waive"),
            "merge": prev.get("merge"),
            "note": prev.get("note") or "",
        }
        if state == "named" and not rec["family"]:
            rec["state"] = state = "pending"      # 假裁定：named 必须有族名
        stat[state] = stat.get(state, 0) + 1
        out.append(rec)

    data = {"version": 1, "cells": out,
            "why": ("缺口只被测量、从未被产出（A2 在『缺口→补格』这条边上的复现）。"
                    "本队列给出：格 + 同格判据清单 + 共现词 + 命名槽位；族名由人给。"),
            "thresholds": {"min_criteria": MIN_N, "top_terms": TOP_TERMS}}
    (root / QUEUE_REL).write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"ok": True, "n_gap_cells": len(out), **stat, "path": QUEUE_REL}


def _is_fresh(root):
    """R492：fresh 探针（懒导入 bootstrap；失败回落 False 不误降级）。"""
    try:
        import bootstrap as _bs
        return _bs.is_fresh(root)
    except Exception:
        return False


def audit(root):
    """判据量：裁定积压 + 假裁定（named 但表里没有）+ waive 无到期日。

    不把积压判红：命名是人的判断，判红只会逼出批量假族名。
    但**假裁定与无期限 waive 判红**——它们不是"还没做"，是"宣称做了"。
    """
    root = Path(root)
    q = _load(root / QUEUE_REL, None)
    if q is None:
        return {"ok": False, "fresh": _is_fresh(root),
                "why": "裁定队列缺失：%s（缺口只能被测量，无产出边）" % QUEUE_REL,
                "backlog": 0, "cells": 0, "fake": [], "open_waive": []}
    mm = _load(paths.eng("archive", ".mechanism-map.json"), {})
    fams = {e.get("family") for e in (mm.get("entries") or [])}
    cells = q.get("cells") or []
    fake, open_waive, backlog = [], [], 0
    for c in cells:
        st = c.get("state")
        if st in ("pending", "thin", "single"):
            backlog += 1
        elif st == "named":
            if c.get("family") not in fams:
                fake.append({"cell": c.get("cell"), "family": c.get("family"),
                             "why": "标为已裁定，但等价表无此族名（假裁定）"})
        elif st == "merged":
            mg = c.get("merge") or {}
            if not mg.get("into"):
                fake.append({"cell": c.get("cell"), "family": None,
                             "why": "标为已并入邻格，但没记去向（等于悄悄删格）"})
        elif st == "waived":
            if not (c.get("waive") or {}).get("due"):
                open_waive.append({"cell": c.get("cell"),
                                   "why": "waive 无到期日＝永久豁免，等于删掉缺口"})
    why = []
    if fake:
        why.append("假裁定 %d 条：named 的族名必须真在 .mechanism-map.json 里" % len(fake))
    if open_waive:
        why.append("无期限 waive %d 条：放弃也必须带到期日，否则缺口被永久删除" % len(open_waive))
    return {"ok": not fake and not open_waive, "why": why, "cells": len(cells),
            "backlog": backlog,
            "pending": sum(1 for c in cells if c.get("state") == "pending"),
            "thin": sum(1 for c in cells if c.get("state") == "thin"),
            "single": sum(1 for c in cells if c.get("state") == "single"),
            "merged": sum(1 for c in cells if c.get("state") == "merged"),
            "kind_no_mechanism": sum(1 for c in cells if c.get("kind") == "no_mechanism"),
            "kind_covered": sum(1 for c in cells if c.get("kind") == "covered"),
            "kind_partial": sum(1 for c in cells if c.get("kind") == "partial"),
            "kind_belongs": sum(1 for c in cells if c.get("kind") == "belongs"),
            "kind_refers": sum(1 for c in cells if c.get("kind") == "refers"),
            "named": sum(1 for c in cells if c.get("state") == "named"),
            "waived": sum(1 for c in cells if c.get("state") == "waived"),
            "fake": fake, "open_waive": open_waive}


def _set(root, cell, **kw):
    root = Path(root)
    q = _load(root / QUEUE_REL, None)
    if not q:
        raise SystemExit("队列不存在，先跑 --synth")
    key = [x.strip() for x in cell.split(",") if x.strip()]
    for c in q.get("cells") or []:
        if c.get("cell") == key:
            c.update(kw)
            (root / QUEUE_REL).write_text(
                json.dumps(q, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print("已登记 %s → %s" % (key, {k: v for k, v in kw.items() if k != "note"}))
            return
    raise SystemExit("队列里没有此格：%s" % key)


def _cli():
    ap = argparse.ArgumentParser(description="格缺候选聚合（机器给候选，人裁定命名）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--synth", action="store_true", help="重算候选（保留已裁定状态）")
    ap.add_argument("--accept", help="裁定：CELL，如 CRITERION,JUDGE")
    ap.add_argument("--family", help="族名（人给）")
    ap.add_argument("--merge", help="并入邻格：CELL（须配 --into）")
    ap.add_argument("--into", help="并入目标格：OBJ,REL")
    ap.add_argument("--waive", help="放弃该格：CELL")
    ap.add_argument("--reason", default="")
    ap.add_argument("--due", default="", help="waive 到期日 YYYY-MM-DD（必填）")
    a = ap.parse_args()
    if a.accept:
        if not a.family:
            raise SystemExit("--accept 必须同时给 --family（机器不代命名）")
        _set(a.root, a.accept, state="named", family=a.family)
    elif a.merge:
        # 并入邻格：单例格的第三种合法处置。须记录去向，否则等于悄悄删格
        if not a.into:
            raise SystemExit("--merge 必须给 --into（并到哪一格）")
        _set(a.root, a.merge, state="merged",
             merge={"into": [x.strip() for x in a.into.split(",") if x.strip()],
                    "why": a.reason})
    elif a.waive:
        if not a.due:
            raise SystemExit("--waive 必须给 --due（放弃也要有到期日）")
        _set(a.root, a.waive, state="waived",
             waive={"reason": a.reason, "due": a.due})
    elif a.synth:
        print(json.dumps(synth(a.root), ensure_ascii=False, indent=1))
    else:
        r = audit(a.root)
        print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    _cli()
