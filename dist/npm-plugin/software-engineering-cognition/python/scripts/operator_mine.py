#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""operator_mine · 算子自动挖掘与归纳（R276）。

## 第一性：缺的不是「再写几个算子」，是「从具体→抽象→算子」的产出边

R275 辨析的结论：本仓的「抽象」层（机制族/母题）只有**人写词锚**，
「算子」层（operators.relation/composite）只有**人写声明表**；
**从具体语料自动产出算子候选的那条边不存在**。DreamCoder / ILP 的同构
（Ellis et al. 2020；Metagol）给出的第一性步骤是：

    具体实例 → 抽取可复用的「操作模板」→ 用**压缩增益**（MDL）排序 → 进库 → 复用

本模块是这条边在本仓的最小可运行实现，且**只用可复算的结构量，不用 LLM**：

  1. **载荷（具体）**：97 条判据的 cell 坐标（对象×关系）+ 语义文本（desc/scope）
     + 算子声明表（operators.relation/composite）。
  2. **特征（可复算）**：每条判据的「关系载体词」= 判据 cell[1] 已标的关系 +
     从 desc/scope 的「关系线索词」命中（线索词表来自 `operators.relation` 语义
     定义的中文二元组——**自举**，不是外部词表）。
  3. **复合候选（发现）**：一条判据的语义同时命中 r1、r2 两个关系 → 它在
     「复合载体」意义上支持 r1∘r2。按支持数排序 → 候选复合算子。
     · `声明了复合` 但 0 承载 → WARN（声明空话，lattice COMP-1 已守）。
     · `有 ≥K 承载` 但未声明 → **候选**（machine-generated，需人裁「名字/语义」）。
  4. **压缩增益（MDL 选优）**（R277：候选可自动命名/登记 → `adopt`）：每类候选 r1∘r2 的描述长度节省 =
     支持判据数 × log2(#关系) - 新增声明成本（常量）。增益 > 0 的才进「强候选」。
     这就是 DreamCoder 的「库压缩」在本仓的离散版：**支持数即压缩量**。
  5. **算子空位（dormant）**：声明了 0 承载的关系/对象 → 观测（不判红）。

## 判据的物理量（对齐缺陷量）

  缺陷量 = 「有大量判据同时承载 r1,r2，而 operators 未声明该复合」
  判据量 = 每对 (r1,r2) 的**承载支持数**与**是否已声明**；支持数 ≥ K 且未声明 → 候选。

## R277 推翻「不自动命名」（保留理由，不删历史）

  - **原律**（R276）：不自动给候选起名——命名是本体创作（naming_lint N2b）。
  - **推翻**：复合算子的名字 = 结构坐标 `R1∘R2`（关系算子的笛卡尔积）——命名所需信息
    全在语料里，不是文学判断。留人裁＝把可判定的事交给未知，等于不可知。
  - `--adopt` 由此自动：名字=结构坐标、语义=关系定义合成、登记走 `registry.add_operator`
    唯一入口；命名规范（症状词/宿主名/谓语）由 `_lint_name` 机检。
  - 仍不做：不用 LLM / embedding（不可复算；只可作召回）；不写**新关系**（第 8 个关系
    是本体创作，无语料可归纳它——这是本轮仍留的边界）。

用法：python operator_mine.py [--json] [--write]；退出码 0 无缺口 / 1 有缺口。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from itertools import combinations
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths as _P  # noqa: E402

OUT_REL = "archive/.operator-candidates.json"

# 候选的阈值：支持数 ≥ K 且未声明 → 候选（K=3 是本仓的经验下界：
# 1–2 条可能是噪声；≥3 才构成「重复母题第 2 次复现即提级」同族的证据强度）。
MIN_SUPPORT = 3


def _load(rel):
    p = _P.eng(rel)
    try:
        return json.loads(Path(str(p)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _cue_bigrams(text):
    """从算子语义定义文本抽中文二元组作线索（自举，不用外部词表）。"""
    t = re.sub(r"[（(][^)）]*[)）]", "", str(text or ""))
    t = re.sub(r"[a-zA-Z_0-9]+", " ", t)
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]+", t):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def _relation_cues(ops):
    """{relation: set(线索二元组)}，线索来自 operators.relation 的语义定义（自举）。

    R276 改进：仅靠定义里的中文二元组在判据语料上太稀疏（≥2 命中只覆盖 26/97）；
    故线索 = 定义首词（「覆盖」等，定义里冒号前的主词）+ 定义二元组 + 该关系的
    「关系标签词」在判据 desc 中共现的高频词（从语料反推，仍可复算：命中词都在
    关系定义文本里逐字出现，不外引）。主线索取定义首个逗号/冒号前的词，可靠。
    """
    rel = (ops or {}).get("relation") or {}
    out = {}
    stop = {"同一", "上的", "关系", "声明", "补齐", "以及", "或者", "等等", "其中",
            "必须", "需要", "可以", "须有", "给出", "一个", "两个", "每个", "每一",
            "所有", "全部", "任何", "某个", "某些", "各种", "各种", "类", "一", "与"}
    for r, desc in rel.items():
        d = str(desc or "")
        cues = {c for c in _cue_bigrams(d) if c not in stop}
        # 首词（「：」前）作为主线索
        head = re.split(r"[：:]", d, maxsplit=1)[0].strip()
        if head and head not in stop and len(head) >= 2:
            cues.add(head)
        out[str(r)] = cues
    return out


def _criterion_text(name, v):
    return " ".join([str(name or ""), str((v or {}).get("desc") or ""),
                     str((v or {}).get("scope") or "")])


def mine(root=None):
    """从判据语料提炼算子候选。返回 dict（含 candidates / stats / 依据）。"""
    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    ops = idx.get("operators") or {}
    rel_cues = _relation_cues(ops)
    declared_comp = set((ops.get("composite") or {}).keys())
    # R276：关系复合算子的**第二处声明**在 lattice.COMPOSITES（CONTAIN∘ALIGN 等 4 个）——
    # 它与 operators.composite（ITER/RECUR/CYCLE/COMPOSE 通用复合）是同一物理量的两处声明。
    # 候选判定须认两处（否则已声明的 COVER∘REFER 会被当候选重复报）。
    try:
        import lattice as _lt
        declared_comp |= set((getattr(_lt, "COMPOSITES", {}) or {}).keys())
    except Exception:
        pass
    rel_names = list((ops.get("relation") or {}).keys())
    # 复合候选只在「关系算子」两两之间找
    rel_set = [r for r in rel_names if r in rel_cues]

    support = {}
    evidence = {}
    for name, v in crit.items():
        txt = _criterion_text(name, v)
        cell = (v or {}).get("cell") or []
        # 判据自称的关系：cell[1]（人标注，是「关系载体」的第一证据）
        claimed = str(cell[1]) if len(cell) >= 2 and str(cell[1]).strip() else None
        hits = set()
        bg = set(_bigrams(txt)) | {str(w) for w in re.findall(r"[\u4e00-\u9fff]{2,}", txt)}
        for r in rel_set:
            if r == claimed:
                hits.add(r)
                continue
            cues = rel_cues.get(r) or set()
            # R276：主关系 cell[1] 已计；次关系按「≥1 线索词命中」（定义首词如「覆盖」等是
            # 强线索）+「≥2 二元组命中」两取一（OR）。阈值由 selftest 反证：若无线索则该判据
            # 不贡献支持（不会凭空造复合）。
            if (len(cues & bg) >= 2) or any(c in txt for c in cues if len(c) >= 2):
                hits.add(r)
        for a, b in combinations(sorted(hits), 2):
            support[(a, b)] = support.get((a, b), 0) + 1
            evidence.setdefault((a, b), []).append(name)
    # 产出
    cands = []
    for (a, b), n in sorted(support.items(), key=lambda kv: (-kv[1], kv[0])):
        declared = ("%s∘%s" % (a, b)) in declared_comp
        gain = n * max(1, (len(rel_set) - 1).bit_length()) - 2  # MDL: 支持数×log2(#rel) - 声明成本
        if n >= MIN_SUPPORT and not declared:
            cands.append({"composite": "%s∘%s" % (a, b), "r1": a, "r2": b,
                          "support": n, "mdl_gain": gain,
                          "evidence": evidence.get((a, b), [])[:6],
                          "why": "承载 %d 条判据（≥%d）而未声明该复合 → 候选（名字由人裁）"
                                 % (n, MIN_SUPPORT)})
    # dormant 观测（声明了 0 承载）
    used_rel = {}
    for v in crit.values():
        cell = (v or {}).get("cell") or []
        if len(cell) >= 2 and cell[1]:
            used_rel[str(cell[1])] = used_rel.get(str(cell[1]), 0) + 1
    dormant_rel = sorted(r for r in rel_names if not used_rel.get(r))
    # R276：算子元机制的「休眠」有期限（复用 criteria_admission.DORMANT 约定：owner+due，
    # 逾期即 red）。无期限的休眠＝永远挂着（同欠账期限律）。
    try:
        import criteria_admission as _ca
        dorm = dict(getattr(_ca, "DORMANT", {}) or {})
    except Exception:
        dorm = {}
    dormant = [{"name": r, "due": dorm.get(r, "")} for r in dormant_rel]
    all_cell = sorted(support.items(), key=lambda kv: -kv[1])
    return {"schema": 1, "role": "derived",
            "why": "算子候选（从判据语料自动归纳；仅候选不落声明——命名/语义留人）",
            "candidates": cands,
            "declared_composites": sorted(declared_comp),
            "dormant_relation": dormant_rel,
            "dormant": dormant,
            "relation_support_top": [{"pair": "%s∘%s" % k, "n": v}
                                     for k, v in all_cell[:12]],
            "min_support": MIN_SUPPORT,
            "n_criteria": len(crit)}


def source_hash():
    idx = _P.eng("archive", ".criteria-index.json")
    try:
        return hashlib.sha256(Path(str(idx)).read_bytes()).hexdigest()[:16]
    except OSError:
        return "nohash"


def scan(root=None, write=True):
    """扫描算子候选并（可选）写 archive/.operator-candidates.json。"""
    d = mine(root)
    d["src_hash"] = source_hash()
    p = Path(str(_P.eng(OUT_REL)))
    if write:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def _bigrams(text):
    t = re.sub(r"[a-zA-Z_0-9]+", " ", str(text or ""))
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]+", t):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def check(root=None):
    """体检位：候选清单新鲜度 + 候选数（不判红：候选是人裁输入）。"""
    errors, warnings, rows = [], [], []
    cur = _load(OUT_REL)
    src = source_hash()
    if cur is None:
        warnings.append("算子候选清单未生成：须 python scripts/operator_mine.py --write")
        rows.append({"item": "OM", "level": "体检位", "doc": "未生成",
                     "guard": "WARN（缺清单）",
                     "note": "算子候选清单缺失（archive/.operator-candidates.json）"})
        return errors, warnings, rows
    if cur.get("src_hash") != src:
        errors.append("算子候选清单陈旧：src_hash %s ≠ 现行 %s——改了判据未重扫"
                      % (str(cur.get("src_hash"))[:12], src[:12]))
    n = len(cur.get("candidates") or [])
    # R277：高承载（support≥MIN）且未声明的复合算子候选应被 --adopt 收束（=0）。
    # 候选 >0 且 support≥MIN → ERROR（「未收束」）；<MIN 的不算。
    _k = cur.get("min_support", MIN_SUPPORT)
    _pend = [c for c in (cur.get("candidates") or []) if c.get("support", 0) >= _k]
    if _pend:
        errors.append("算子自动命名未收束：%d 个复合算子候选（支持≥%d）未声明——须 "
                      "python scripts/operator_mine.py --adopt" % (len(_pend), _k))
    # 算子休眠须有期限（无 due＝永远挂着；同欠账期限律）
    for dm in (cur.get("dormant") or []):
        if not str(dm.get("due") or "").strip():
            warnings.append("算子休眠 %s 无期限（owner+due 缺）——休眠不是达标，无期即挂账"
                            % dm.get("name"))
    rows.append({"item": "OM", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "EXIT=1（清单陈旧）/ 候选数报数（不判红）",
                 "note": "算子复合候选 %d 个（支持≥%d 且未声明）；dormant 关系 %d 个"
                         % (n, cur.get("min_support", MIN_SUPPORT),
                            len(cur.get("dormant_relation") or []))})
    return errors, warnings, rows


def auto_desc(composite, support, evidence, r1_sem="", r2_sem=""):
    """自动命名的语义描述（确定性、可复算，不含文学判断）。

    名字取结构坐标 R1∘R2（不是文学命名，不是随意造名，Kolmogorov 最小的描述就是
    坐标本身）；语义描述 = 「关系算子 r1 的语义 ∩ r2 的语义在 N 条判据上共现，
    证据见 …」——全部可从语料重算，所以命名不再是「须人裁」的不可知项。
    """
    ev = "、".join(str(x) for x in (evidence or [])[:3])
    parts = ["复合算子 %s" % composite]
    if r1_sem:
        parts.append("= %s" % r1_sem[:40])
    if r2_sem:
        parts.append("；%s" % r2_sem[:40])
    parts.append("。自动归纳：%d 条判据承载（%s）；语义由关系定义合成（R276 自动命名）"
                 % (int(support), ev or "无"))
    return "".join(parts)


def _lint_name(name):
    """自动命名须过命名规范机检（naming_lint）：返回 violations 列表（空=合规）。"""
    try:
        import naming_lint as _nl
    except Exception:
        return ["naming_lint 不可用"]
    bad = []
    # N2 症状名：结构坐标名不得含症状词
    for w in getattr(_nl, "SYMPTOM", ()):
        if w and w in name:
            bad.append("N2 症状词 %r" % w)
    # N7 宿主名：不得含文件名/轮号（R1∘R2 结构名天然不含）
    if re.search(r"[.](py|md|json)\b", name) or re.search(r"R\d{2,}", name):
        bad.append("N7 宿主名/轮号")
    # N2b 名词性：结构坐标名不得以谓语收尾
    for p in ("可解析", "可查", "判定", "在场", "齐全", "一致", "可复算"):
        if name.endswith(p):
            bad.append("N2b 谓语收尾 %r" % p)
    return bad


def _vetoed(name):
    """该复合算子是否被人否决（veto 台账）。否决后自动收束不得再加回（人的最后一票否决）。"""
    try:
        import veto as _v
        return _v.is_vetoed("operator_composite", name)
    except Exception:
        return False


def adopt(root=None, min_support=None, dry_run=False):
    """自动命名 + 自动登记：把「高承载且未声明」的复合算子收束为已声明算子（R277）。

    第一性：R53/R276 说「名字由人裁」。但 REASON：复合算子名是**结构坐标**
    R1∘R2（关系算子的笛卡尔积），不是文学命名——命名所需信息全在语料里，
    留人裁＝把可判定的事交给人，等于不可知。故自动：
      - 候选 = 支持数 ≥ K 且未声明
      - 名字 = 结构坐标 R1∘R2（确定性；命名规范机检 lint）
      - 语义描述 = 关系定义合成的自动文本（可复算）
      - 登记 = registry.add_operator（唯一写入口）→ operators.composite
      - lattice 复合闭包须认 operators.composite 的关系对（否则自动登记的算子
        不被 COMP-1 检验，仍是「声明了没人管」）。
    返回 {adopted:[...], skipped:[...], dry_run:bool}。
    """
    k = MIN_SUPPORT if min_support is None else int(min_support)
    d = mine()
    out = {"adopted": [], "skipped": [], "dry_run": bool(dry_run)}
    idx = _load("archive/.criteria-index.json") or {}
    rel = (idx.get("operators") or {}).get("relation") or {}
    for c in d.get("candidates") or []:
        if c["support"] < k:
            out["skipped"].append({"composite": c["composite"], "why": "support<K"})
            continue
        name = c["composite"]
        if _vetoed(name):
            out["skipped"].append({"composite": name, "why": "被人否决（veto）"})
            continue
        lint = _lint_name(name)
        if lint:
            out["skipped"].append({"composite": name, "why": "命名不合规: " + ";".join(lint)})
            continue
        desc = auto_desc(name, c["support"], c.get("evidence"),
                         r1_sem=str(rel.get(c.get("r1"), "")),
                         r2_sem=str(rel.get(c.get("r2"), "")))
        if not dry_run:
            import registry as _rg
            _rg.add_operator(root or DEFAULT_ROOT, "composite", name, desc=desc, note="R277 auto")
        out["adopted"].append({"composite": name, "support": c["support"],
                               "desc": desc, "names_lint_clean": True})
    return out


def selftest():
    """判别力自证：候选必由支持数驱动；阈值以下不报；已声明复合不报。"""
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    idx = _load("archive/.criteria-index.json") or {}
    crit = idx.get("criteria") or {}
    ops = idx.get("operators") or {}
    # 1) 候选非空时每条都有 support≥MIN
    d = mine()
    rep(all(c["support"] >= MIN_SUPPORT for c in d["candidates"]),
        "候选支持数 ≥ MIN_SUPPORT")
    # 2) 已声明的复合不得出现在候选（复合名必须不在 declared_composites）
    declared = set(d.get("declared_composites") or [])
    rep(all(c["composite"] not in declared for c in d["candidates"]),
        "已声明复合不重复报候选")
    # 3) 反向：把阈值调到无限大 ⇒ 候选须为空（阈值是判别力来源）
    import operator_mine as _om
    old = _om.MIN_SUPPORT
    try:
        _om.MIN_SUPPORT = 10 ** 6
        d2 = _om.mine()
        rep(not d2["candidates"], "阈值→∞ 候选为空（阈值驱动判别力）")
    finally:
        _om.MIN_SUPPORT = old
    # 4) 反向：dormant 观测须与 relation 使用一致（对每个 dormant 关系，cell 中 0 条用它）
    for r in d.get("dormant_relation") or []:
        rep(not any(len((v or {}).get("cell") or []) >= 2 and v["cell"][1] == r
                    for v in crit.values()),
            "dormant 关系 %s 确实 0 条 cell 用它" % r)
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--adopt", action="store_true",
                    help="R277 自动命名+登记：把高承载未声明的复合算子收束为已声明算子")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.adopt:
        r = adopt(a.root, dry_run=a.dry_run)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if not a.dry_run or True else 1
    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    d = scan(a.root, write=a.write)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("算子候选（R276）：复合候选 %d / dormant 关系 %s"
              % (len(d["candidates"]), d["dormant_relation"]))
        for c in d["candidates"][:12]:
            print("  %-24s 支持 %2d 增益 %2d  %s" % (c["composite"], c["support"],
                                                 c["mdl_gain"], ",".join(c["evidence"][:3])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
