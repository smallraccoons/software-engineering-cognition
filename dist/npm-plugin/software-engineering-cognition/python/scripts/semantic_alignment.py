#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""semantic_alignment · 结构化认知对齐（R43）非实例修复。

## 第一性问题

养律过去的判据量＝「平铺词表命中数」，缺陷量＝「认知是否与律同源」——
这是 M1 量纲错配：泛词（阈值/对齐/回流/人工）与强特征词等权，换词或拆词后
真同源认知被 weak_hit 全丢（140 条 pending 实测回填 0），放宽阈值又重演
第39轮「噪声命中挤掉正确项」的批量套章。

## 正解：语义不是相似度，是「这条律在什么结构下可被证伪」

把每条律的语义显式化为最小问题基 J=<S,O,R,V>（references/45 第一节）
＋三条组合算子（递归/遍历/循环/复合）＋带角色的强特征词＋判否反例：
  - S 作用域：律管到哪为止；
  - O 对象：被约束的物理量/载体（判据量必须对齐缺陷量）；
  - R 关系：REFER/CONSERVE/ORDER/ALIGN/COVER/JUDGE/CONTAIN 七类之一；
  - V 取值域：可观测的成败量（如「名单外穿透=0」「余量为0只能说未越线」）；
  - operator：把 J 落到执行器的认知算子，不是新维度。

对齐判据因此不是「两个字符串像不像」，而是：
  ① 同律内 O/R/V 三槽各有强特征词落地（J 可投影）——缺一 abstain；
  ② 出现算子线索词且与律声明的算子一致——否则只给弱分；
  ③ 判否反例出现即否决该律（防同形异义）；
  ④ 胜者得分严格高于次名（margin≥1），平局 abstain；
  ⑤ 脚本只产窄候选与可复算证据，语义真伪仍属 MANUAL/R301（E4）。

## 关于 LLM / embedding 的定位（诚实的边界）

向量余弦只测话题邻近，不测「该律是否适用于该缺陷」（M1 同型错误）；
LLM 能做转述召回，但输出不可复算、无权威来源，不能当落位依据。
本模块把二者降为**可选提案器**：若宿主配有 LLM/embedding，只能用它们扩大
候选召回，候选仍须过 ①–⑤ 的确定性核验才可进 evidence；提案本身不写账本、
不判真伪、不绕过 abstain。未配置提案器时机制完整可用（已实测）。

判据三件套：代理跳数=1（结构化签名命中→律锚点）；基线频率=140 条 pending
回填 0；失效条件=签名与源文档脱钩、负例失效、全量命中或全量 abstain（退化）。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import paths as _P
except Exception:  # pragma: no cover
    _P = None

MAP_REL = "archive/.law-semantic-map.json"
COORD_REL = "archive/.coordinate-authority.json"
FALSIFIER_REL = "archive/.law-falsifier-map.json"
LAW_MAP_REL = "archive/.law-cultivation-map.json"
MM_REL = "archive/.mechanism-map.json"
QUEUE_REL = "references/harvest-queue.json"


def _queue_entries(root=None):
    """harvest-queue 读取（R492）：state 缺失（fresh/尚未生成）按空队列计，
    不以裸 OSError 上抛——meta_gap fail-closed 会把「尚未生成」误判成
    「执行失败」判红；JSON 损坏仍上抛（真破损不得静默吞掉）。"""
    qp = _resolve(QUEUE_REL, root)
    if not qp.exists():
        return []
    return json.loads(qp.read_text(encoding="utf-8")).get("entries", [])


def _practice_cite_vacuous(via, root=None):
    """R492：practice 出处引用在本状态不存在 → 出处核验空转（观察项）。

    作者的引擎词表（coordinate-authority / mechanism-map 签名）引作者的
    harvest 历史（practice:H-xxxx）——那是引擎资产；新用户的 harvest-queue
    是本项目流水，永远不会有作者的出处条目。要求用户状态含作者出处＝假红
    （sim5 实测对齐假红×20）。判别力不损失：被引条目存在但不含该词时
    仍判红（真脱钩走原路）。
    """
    v = str(via or "")
    if not v.startswith("practice:"):
        return False
    eid = v.split(":", 1)[1].strip()
    if not eid:
        return False
    return not any(str(e.get("id", "")) == eid for e in _queue_entries(root))


PENDING = "pending-rule:"


def _resolve(rel, root=None):
    if _P:
        try:
            p = Path(_P.get(rel))
            if p.exists():
                return p
        except Exception:
            pass
    base = Path(root) if root else HERE.parent
    return base / rel


def load_map(root=None):
    return json.loads(_resolve(MAP_REL, root).read_text(encoding="utf-8"))


def load_coord(root=None):
    p = _resolve(COORD_REL, root)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def load_reserved(root=None, coord=None):
    """候选律预留：未 R301 裁定的实例不得被坐标注入借既有律强推。"""
    coord = coord if coord is not None else load_coord(root)
    res = (coord.get("candidate_reservation") or {}).get("reserved") or {}
    return {str(k): str(v) for k, v in res.items()}


def load_falsifier(root=None):
    """律的可判否三问权威源；缺失则结构通道整体不可用（fail-closed）。"""
    p = _resolve(FALSIFIER_REL, root)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def struct_project(text, law_id, fmap=None):
    """把文本投影到某条律的可判否三问（换域投影的判据）。

    与词表通道的区别：词表问"用了哪些词"，结构问"三问各自是否成立"。
    O 槽不参与——换域时只换 O，S/R/V 的结构判据不变（references/45 §三）。
    """
    fmap = fmap if fmap is not None else load_falsifier()
    ent = (fmap.get("laws") or {}).get(law_id)
    if not ent:
        return {"law": law_id, "n_q": 0, "hits": [], "questions": [], "score": 0}
    t = str(text or "").lower()
    by_q, hits, core_hits = {}, [], []
    for term in ent.get("terms", []):
        tok = str(term.get("t", "")).lower()
        if tok and tok in t:
            q = int(term.get("q", 0))
            by_q.setdefault(q, []).append(term["t"])
            hits.append({"t": term["t"], "q": q, "core": bool(term.get("core", True)),
                         "derived_from": term.get("derived_from")})
            if term.get("core", True):
                core_hits.append(term["t"])
    n_q = len(by_q)
    must_q = [int(x) for x in (ent.get("must_q") or [])]
    must_core = sorted({h["t"] for h in hits if h["core"] and h["q"] in must_q})
    cues = (load_map().get("operator_cues") or {}).get(ent.get("operator"), [])
    op_hit = any(str(c).lower() in t for c in cues)
    return {"law": law_id, "n_q": n_q, "hits": hits,
            "core_hits": core_hits, "must_core": must_core,
            "questions": {q: sorted(v) for q, v in by_q.items()},
            "operator_hit": op_hit,
            "score": n_q * 2 + (1 if op_hit else 0)}


def struct_align(text, sigs, fmap=None):
    """换域结构择胜：三问中 >=2 问命中，负例否决，须严格大于次名。"""
    fmap = fmap if fmap is not None else load_falsifier()
    if not fmap.get("laws"):
        return {"ok": False, "winner": None, "reason": "falsifier_unavailable", "rows": []}
    t = str(text or "").lower()
    rows = []
    for sig in sigs:
        sp = struct_project(text, sig["id"], fmap)
        # 三问中 >=2 问命中，且至少一个判别性词命中——
        # 否则「清单/全部/失败/率」这类泛词同现就能冒充该律（R45 实测四例假阳性）。
        if sp["n_q"] < 2 or not sp["core_hits"] or not sp["must_core"]:
            continue
        ent = fmap["laws"].get(sig["id"]) or {}
        neg = [n for n in (ent.get("negative") or []) if str(n).lower() in t]
        neg += [n for n in (sig.get("negative_terms") or []) if str(n).lower() in t]
        if neg:
            continue
        sp["id"] = sig["id"]
        sp["negatives"] = sorted(set(neg))
        rows.append(sp)
    if not rows:
        return {"ok": False, "winner": None, "reason": "no_struct_hit", "rows": []}
    ranked = sorted(rows, key=lambda r: (-r["score"], r["id"]))
    top, second = ranked[0], (ranked[1]["score"] if len(ranked) > 1 else 0)
    margin = top["score"] - second
    if margin < 1:
        return {"ok": False, "winner": None,
                "reason": "struct_ambiguous:" + ",".join(r["id"] for r in ranked if r["score"] == top["score"]),
                "rows": rows, "margin": margin}
    return {"ok": True, "winner": top["id"], "rows": rows, "margin": margin,
            "reason": "struct_aligned",
            "evidence": {"rule": top["id"], "n_q": top["n_q"], "margin": margin,
                         "questions": top["questions"], "core_hits": top["core_hits"],
                         "must_core": top["must_core"],
                         "hits": [h["t"] for h in top["hits"]],
                         "operator_hit": top["operator_hit"],
                         "via": "struct_predicate",
                         "runner_up": ranked[1]["id"] if len(ranked) > 1 else "-"}}


def _source_text(sig, root=None):
    p = _resolve(sig.get("source_doc", ""), root)
    if not p.exists():
        return None
    return p.read_text(encoding="utf-8")


def validate_signatures(root=None, mp=None, law_map=None, mm=None, qtext=None,
                        vac_out=None):
    """fail-closed：签名与权威律/源文档/别名出处脱钩即拒，不允许带病对齐。

    返回 (ok, rejects)。只校验声明一致性，不代判语义真伪。
    vac_out：可选 list，收集「practice 出处引用在本状态不存在」的空转项
    （R492：引擎词表引作者历史，用户状态无从核验＝观察项，不判红）。
    """
    mp = mp or load_map(root)
    law_map = law_map or json.loads(_resolve(LAW_MAP_REL, root).read_text(encoding="utf-8"))
    laws = {L["id"]: L for L in law_map.get("laws", [])}
    rejects = []
    seen = set()
    vocab_r = set(mp.get("relation_vocab", []))
    vocab_o = set(mp.get("operator_vocab", []))
    vocab_role = set(mp.get("role_vocab", []))
    for sig in mp.get("signatures", []):
        sid = sig.get("id")
        if sid in seen:
            rejects.append({"id": sid, "why": "重复签名"})
            continue
        seen.add(sid)
        if sid not in laws:
            rejects.append({"id": sid, "why": "律载体不存在（.law-cultivation-map.json 无此 id）"})
            continue
        L = laws[sid]
        if sig.get("source_doc", L.get("source_doc", "references/28-通用认知律.md")) != \
                L.get("source_doc", "references/28-通用认知律.md"):
            rejects.append({"id": sid, "why": "source_doc 与律载体不一致"})
            continue
        anchor = sig.get("source_anchor") or L.get("source_anchor")
        text = _source_text(dict(sig, source_anchor=anchor), root)
        if text is None:
            rejects.append({"id": sid, "why": "源文档不存在"})
            continue
        if anchor not in text:
            rejects.append({"id": sid, "why": "源文档无锚点：" + str(anchor)})
            continue
        if sig.get("relation") not in vocab_r:
            rejects.append({"id": sid, "why": "R 不在关系词表"})
            continue
        if sig.get("operator") not in vocab_o:
            rejects.append({"id": sid, "why": "算子不在算子词表"})
            continue
        roles = [t.get("role") for t in sig.get("strong_terms", [])]
        if any(r not in vocab_role for r in roles):
            rejects.append({"id": sid, "why": "term role 越界"})
            continue
        required = set(mp.get("required_roles", ["O", "R", "V"]))
        if not required.issubset(set(roles)):
            rejects.append({"id": sid, "why": "强特征词未覆盖全部必需角色 %s" % sorted(required)})
            continue
        clean = text.replace("**", "").lower()
        bad = [t["t"] for t in sig.get("strong_terms", []) if str(t["t"]).lower() not in clean]
        if bad:
            rejects.append({"id": sid, "why": "强特征词与源文档脱钩：%s" % bad})
            continue
        # 别名必须有出处（机制族 alias 或实践认知原文），不许凭空扩词表。
        mm = mm or json.loads(_resolve(MM_REL, root).read_text(encoding="utf-8"))
        qtext = qtext if qtext is not None else " ".join(
            str(e.get("text", "")) for e in _queue_entries(root))
        for al in sig.get("aliases", []):
            term, via = str(al.get("t", "")).lower(), str(al.get("via", ""))
            if via.startswith("mechanism:MM-"):
                fid = via.split(":", 1)[1]
                hit = any(e.get("id") == fid and term in " ".join(
                    [str(e.get("family", "")), str(e.get("desc", ""))] +
                    [str(a) for a in (e.get("aliases") or [])]).lower()
                    for e in mm.get("entries", []))
                if not hit:
                    rejects.append({"id": sid, "why": "别名无机制出处：%s@%s" % (al.get("t"), via)})
            elif via.startswith("practice:"):
                if _practice_cite_vacuous(via, root):
                    if vac_out is not None:
                        vac_out.append("%s:%s" % (sid, term))
                elif term not in qtext.lower():
                    rejects.append({"id": sid, "why": "别名无实践认知出处：%s" % al.get("t")})
            else:
                rejects.append({"id": sid, "why": "别名出处类型未知：%s" % via})
    return (not rejects), rejects


def _coord_via_ok(via, term, root=None, mp=None, mm=None, qtext=None, law_map=None):
    """坐标归一化的出处核验：mechanism/practice/law 三类，无源即拒。"""
    via, term = str(via or ""), str(term or "").lower()
    mp = mp or load_map(root)
    if via.startswith("mechanism:MM-"):
        fid = via.split(":", 1)[1]
        for e in (mm or json.loads(_resolve(MM_REL, root).read_text(encoding="utf-8"))).get("entries", []):
            if e.get("id") == fid:
                pool = " ".join([str(e.get("family", "")), str(e.get("problem", "")),
                                 " ".join(map(str, e.get("aliases") or []))]).lower()
                return term in pool
        return False
    if via.startswith("practice:H-"):
        qt = qtext if qtext is not None else " ".join(
            str(x.get("text", "")) for x in _queue_entries(root))
        return term in qt.lower()
    if via.startswith("law:R-RULE-"):
        rid = via.split(":", 1)[1]
        laws = law_map or json.loads(_resolve(LAW_MAP_REL, root).read_text(encoding="utf-8"))
        src = next((s.get("source_doc") for s in mp.get("signatures", []) if s.get("id") == rid), None)
        if not src and rid in {L.get("id") for L in laws.get("laws", [])}:
            src = next(L.get("source_doc") for L in laws["laws"] if L.get("id") == rid)
        p = _resolve(src or "", root)
        return bool(src and p.exists() and term in p.read_text(encoding="utf-8").lower())
    return False


def validate_coord(root=None, coord=None, mp=None, mm=None, qtext=None, law_map=None,
                   vac_out=None):
    """fail-closed：坐标权威源的每条归一化都须有出处、限定律射程、不越预算。

    vac_out：可选 list，收集 practice 出处空转项（同 validate_signatures，R492）。
    """
    coord = coord if coord is not None else load_coord(root)
    if not coord:
        return False, [{"why": "坐标权威源缺失"}]
    mp = mp or load_map(root)
    rejects, seen = [], Counter()
    vac = []
    sig_ids = {s["id"] for s in mp.get("signatures", [])}
    vocab_r = set(mp.get("relation_vocab", []))
    vocab_o = set(mp.get("operator_vocab", []))
    vocab_role = set(mp.get("role_vocab", []))
    forbid = set(coord.get("limits", {}).get("forbid_global_terms", []))
    max_per_term = int(coord.get("limits", {}).get("max_rules_per_term", 3))
    max_per_canon = int(coord.get("limits", {}).get("max_rules_per_canonical", 4))
    canon_count = Counter()
    for group in ("role_disambiguation", "relation_synonyms", "operator_cues_ext"):
        for r in coord.get(group, []):
            term = str(r.get("cue") if group == "operator_cues_ext" else r.get("term", ""))
            seen[term] += 1
            if seen[term] > max_per_term:
                rejects.append({"why": "%s 同词规则超预算：%s" % (group, term)})
            if _practice_cite_vacuous(r.get("via"), root):
                vac.append("%s:%s" % (group, term))
            elif not _coord_via_ok(r.get("via"), term, root, mp, mm, qtext, law_map):
                rejects.append({"why": "%s 无出处或出处不含该词：%s / %s" % (group, term, r.get("via"))})
            if group == "role_disambiguation":
                ls = r.get("law_ids") or []
                if not ls or not set(ls).issubset(sig_ids):
                    rejects.append({"why": "角色消歧律射程无效：%s" % term})
                if r.get("resolved_role") not in vocab_role or not r.get("cues"):
                    rejects.append({"why": "角色消歧缺目标槽或语境：%s" % term})
                if term in forbid and len(ls) > 2:
                    rejects.append({"why": "泛词消歧射程过宽：%s" % term})
            elif group == "relation_synonyms":
                ls = r.get("law_ids") or []
                canon_count[r.get("canonical_R")] += 1
                if not ls or not set(ls).issubset(sig_ids):
                    rejects.append({"why": "关系同义律射程无效：%s" % term})
                if r.get("canonical_R") not in vocab_r or r.get("role") not in vocab_role:
                    rejects.append({"why": "关系同义目标不在词表：%s" % term})
                if term in forbid and len(ls) > 2:
                    rejects.append({"why": "泛词关系同义射程过宽：%s" % term})
            else:
                if r.get("op") not in vocab_o or not term:
                    rejects.append({"why": "算子线索目标无效：%s" % term})
    for canon, n in canon_count.items():
        if n > max_per_canon:
            rejects.append({"why": "规范关系 %s 同义词超预算 %d" % (canon, n)})
    for d in coord.get("domains", []):
        if not d.get("signals") or not d.get("via"):
            rejects.append({"why": "域声明缺信号或出处：%s" % d.get("id")})
        elif _practice_cite_vacuous(d["via"], root):
            vac.append("domain:%s" % d.get("id"))
        elif not _coord_via_ok(d["via"], d["signals"][0], root, mp, mm, qtext, law_map):
            rejects.append({"why": "域信号无出处：%s" % d.get("id")})
        if d.get("id") != "plugin" and d.get("route_backlog") in (None, "-", ""):
            rejects.append({"why": "外域无路由队列：%s" % d.get("id")})
    for g in coord.get("granularity_rules", []):
        if _practice_cite_vacuous(g.get("via"), root):
            vac.append("granularity:%s" % g.get("pattern"))
        elif not _coord_via_ok(g.get("via"), g.get("pattern", ""), root, mp, mm, qtext, law_map):
            rejects.append({"why": "粒度规则无出处：%s" % g.get("pattern")})
    res = coord.get("candidate_reservation") or {}
    if res and not res.get("reserved"):
        rejects.append({"why": "候选律预留表为空（换皮套章防护未载体化）"})
    for b in coord.get("basis", []):
        src = str(b.get("src", ""))
        if "#" in src:
            head = src.split("#", 1)[0]
            if head.endswith(".md") and not _resolve(head, root).exists():
                rejects.append({"why": "依据文档不存在：" + head})
    if vac_out is not None:
        vac_out.extend(vac)
    return not rejects, rejects


def check_coordinate_authority(root=None):
    """坐标口径载体体检（A7：检测器必须有执行器）：供判据登记与 gate 调用。"""
    errors, warnings = [], []
    coord = load_coord(root)
    vac = []
    ok, rejects = validate_coord(root, coord, vac_out=vac)
    for r in rejects:
        errors.append("坐标口径·权威源失效：%s" % r["why"])
    if vac:
        warnings.append("坐标口径·出处核验空转 %d 处：practice 出处引自作者历史"
                        "（引擎词表资产），本状态 harvest-queue 无被引条目，无从核验"
                        "——观察项非缺陷；被引条目落地后自动恢复硬判" % len(vac))
    if not ok:
        return errors, warnings, [{"kind": "coordinate_reject", "rows": rejects}]
    mmeta = coord.get("meta_mechanism") or {}
    if not (mmeta.get("id") and len(mmeta.get("aliases") or []) >= 2 and
            mmeta.get("transfer", {}).get("可迁移") and mmeta.get("transfer", {}).get("不可迁移")):
        errors.append("坐标口径·元机制登记缺 id/别名/迁移边界")
    rows = [{"kind": "coordinate_authority", "domains": len(coord.get("domains", [])),
             "role_rules": len(coord.get("role_disambiguation", [])),
             "relation_rules": len(coord.get("relation_synonyms", [])),
             "operator_rules": len(coord.get("operator_cues_ext", []))}]
    return errors, warnings, rows


def check_struct_alignment(root=None):
    """律的可判否三问结构判据（A7 执行器）：谓词源可核 + 判别力固定回放。

    校验：①有效签名的每条律都有谓词条目；②predicate 逐字见于源文档/律原文；
    ③三问 ≥2；④must_q 指向 core 判别问；⑤每个结构词有派生出处。
    并回放正/负固定用例，确认「n_q≥2 + core + must_q + O 槽换域豁免」仍然成立。
    """
    errors, warnings = [], []
    fmap = load_falsifier(root)
    laws = fmap.get("laws") or {}
    if not laws:
        return ["结构通道·可判否谓词源缺失或为空：archive/.law-falsifier-map.json"], warnings, [
            {"kind": "falsifier_missing"}]
    mp = load_map(root)
    sigs = {s["id"]: s for s in mp.get("signatures", [])}
    try:
        rules = {r["id"]: r for r in json.loads(
            _resolve("archive/.rules.json", root).read_text(encoding="utf-8")).get("rules", [])}
    except Exception as exc:
        return ["结构通道·律载体不可读：%s" % str(exc)[:80]], warnings, [{"kind": "falsifier_reject"}]
    for lid, ent in laws.items():
        if lid not in sigs:
            errors.append("结构通道·谓词条目无对应签名：%s" % lid)
            continue
        doc = ent.get("source_doc")
        try:
            if doc:
                src = _resolve(doc, root).read_text(encoding="utf-8")
            else:
                src = rules[lid]["law"]
        except Exception as exc:
            errors.append("结构通道·%s 源文档不可核：%s" % (lid, str(exc)[:60]))
            continue
        pred = ent.get("predicate") or ""
        if not pred or pred not in src:
            errors.append("结构通道·%s predicate 未逐字见于源" % lid)
        qs = ent.get("questions") or []
        if len(qs) < 2:
            errors.append("结构通道·%s 三问不足（%d）" % (lid, len(qs)))
        must_q = {int(x) for x in (ent.get("must_q") or [])}
        core_q = {int(t.get("q", 0)) for t in (ent.get("terms") or []) if t.get("core")}
        if not must_q or not (must_q & core_q):
            errors.append("结构通道·%s must_q 未指向任何 core 判别问" % lid)
        for t in ent.get("terms") or []:
            df = t.get("derived_from") or ""
            if not df or not any(df in s0 for s0 in [pred] + qs + [src]):
                errors.append("结构通道·%s 词「%s」无派生出处" % (lid, t.get("t")))
    for sid in sigs:
        if sid not in laws:
            errors.append("结构通道·有效律缺可判否谓词：%s" % sid)
    # 判别力固定回放（不依赖当前 pending 分布）
    pos = ("迭代教训：①只替换para0会留旧分点→必须text_frame.text整框覆盖")
    got = struct_align(pos, mp.get("signatures", []), fmap)
    if not (got["ok"] and got["winner"] == "R-RULE-04"):
        errors.append("结构通道·判别力退化：正例未判 R-RULE-04（got=%s/%s）"
                      % (got.get("winner"), got.get("reason")))
    neg = struct_align("阈值与对齐都需要关注", mp.get("signatures", []), fmap)
    if neg["ok"]:
        errors.append("结构通道·泛词假阳性：负例被判 %s" % neg.get("winner"))
    rows = [{"kind": "struct_alignment", "laws": len(laws), "sigs": len(sigs),
             "terms": sum(len(v.get("terms") or []) for v in laws.values()),
             "replay": {"pos": got.get("winner"), "neg_ok": neg["ok"]}}]
    return errors, warnings, rows


def classify_domain(text, coord=None):
    """先声明域坐标，再投影；无信号不硬判外域（保守留在插件域待窄问）。"""
    coord = coord if coord is not None else load_coord()
    t = str(text or "").lower()
    best, score = "plugin", 0
    for d in coord.get("domains", []):
        api = [s for s in d.get("api_signals", []) if str(s).lower() in t]
        strong = [s for s in d.get("strong_signals", []) if str(s).lower() in t]
        weak = [s for s in d.get("signals", []) if str(s).lower() in t]
        # API 结构词权重 3、内容词 2、泛词 1；非 plugin 域须至少 1 个结构词。
        # R44 实测：H-0220 既含 text_frame（PPT API）又含「解读」（政策内容词），
        # 靠权重+出现序让 API 信号胜出，否则整句被内容词带跑到报告域。
        n = 3 * len(api) + 2 * len(strong) + len(weak)
        if d.get("id") != "plugin" and not (api or strong):
            continue
        if n > score:
            best, score = d.get("id"), n
    return best


def project(text, sig, mp=None, entry_id=None, coord=None):
    """把认知文本投影到 J：返回逐角色命中、算子线索与负例否决。

    R44：先过坐标归一化层——同词角色消歧、关系同义（须与律关系同坐标）、
    算子线索扩展（须与律算子同坐标）。所有注入带 via；via 指向自身条目即拒。
    """
    t = str(text or "").lower()
    mp = mp or load_map()
    coord = coord if coord is not None else load_coord()
    hits, roles, coord_rules = [], defaultdict(list), []

    def add(tok, role, via, kind="base"):
        hits.append({"t": tok, "role": role, "via": via})
        roles[role].append(tok)
        if kind != "base":
            coord_rules.append({"t": tok, "role": role, "via": via, "kind": kind})

    for st in sig.get("strong_terms", []):
        tok = str(st.get("t", "")).lower()
        if tok and tok in t:
            add(st["t"], st["role"], "law_source")
    for st in sig.get("aliases", []):
        tok = str(st.get("t", "")).lower()
        via = str(st.get("via", ""))
        # 自证循环防护：用某条实践认知自己给自己的别名背书不算证据。
        if entry_id and via == "practice:" + entry_id:
            continue
        if tok and tok in t:
            add(st["t"], st["role"], via)

    # R44 坐标归一化层：①同词多角色先按语境消歧，错槽命中直接剔除；
    # ②关系同义须与律的关系坐标一致；③算子线索须与律算子一致。
    for r in coord.get("role_disambiguation", []):
        term = str(r.get("term", "")).lower()
        if sig.get("id") not in (r.get("law_ids") or []) or term not in t:
            continue
        via = str(r.get("via", ""))
        if entry_id and via == "practice:" + entry_id:
            continue
        if any(str(c).lower() in t for c in r.get("cues", [])):
            for h in [x for x in hits if x["t"].lower() == term]:
                if h["role"] != r.get("resolved_role"):
                    old = h["role"]
                    h["role"] = r["resolved_role"]
                    h["via"] = via
                    coord_rules.append({"t": h["t"], "from": old, "role": h["role"],
                                        "via": via, "kind": "role_disambiguation"})
        else:
            # 语境不符即撤掉该词的跨槽命中，防「分母对全集」一处命中两律。
            hits = [x for x in hits if x["t"].lower() != term]
    roles = defaultdict(list)
    for h in hits:
        roles[h["role"]].append(h["t"])

    for r in coord.get("relation_synonyms", []):
        term, via = str(r.get("term", "")).lower(), str(r.get("via", ""))
        if (sig.get("id") in (r.get("law_ids") or []) and r.get("canonical_R") == sig.get("relation")
                and term in t and not (entry_id and via == "practice:" + entry_id)
                and not any(h["t"].lower() == term for h in hits)):
            add(r["term"], r.get("role"), via, "relation_synonym")

    cues = list((mp.get("operator_cues") or {}).get(sig.get("operator"), []))
    for r in coord.get("operator_cues_ext", []):
        if r.get("op") == sig.get("operator") and r.get("cue"):
            cues.append(r["cue"])
    operator_hit = any(str(c).lower() in t for c in cues)
    negatives = [n for n in sig.get("negative_terms", []) if str(n).lower() in t]
    required = set(mp.get("required_roles", ["O", "R", "V"]))
    return {
        "hits": hits,
        "roles": {k: sorted(set(v)) for k, v in roles.items()},
        "n_roles": len(required.intersection(roles.keys())),
        "j_complete": required.issubset(roles.keys()),
        "operator_hit": operator_hit,
        "negatives": negatives,
        "coord_rules": coord_rules,
        "score": len(required.intersection(roles.keys())) + (1 if operator_hit else 0),
    }


def align(text, sigs, mp=None, entry_id=None, coord=None, fmap=None, allow_struct=None):
    """结构化择胜。返回 {'ok':bool,'winner':...,'rows':...,'reason':...}。

    两条通道：
    ① 词表通道（插件域）：O/R/V 齐备 + 算子线索 + 负例否决，胜者须严格大于次名。
    ② 结构通道（换域）：只在外域条目启用，按可判否三问命中判定，O 槽不参与——
       换域只换 O（references/45 §三），S/R/V 的结构判据不随域变。
    """
    mp = mp or load_map()
    coord = coord if coord is not None else load_coord()
    reserved = load_reserved(coord=coord)
    if entry_id and entry_id in reserved:
        return {"ok": False, "winner": None, "rows": [],
                "reason": "candidate_law_reserved:" + reserved[entry_id], "margin": 0}
    rows = []
    for sig in sigs:
        p = project(text, sig, mp, entry_id, coord)
        if not p["hits"]:
            continue
        p["id"] = sig["id"]
        rows.append(p)
    eligible = [r for r in rows if r["j_complete"] and not r["negatives"]]
    ranked = sorted(eligible, key=lambda r: (-r["score"], r["id"]))
    if ranked:
        top = ranked[0]
        second = ranked[1]["score"] if len(ranked) > 1 else 0
        margin = top["score"] - second
        if margin >= int(mp.get("min_margin", 1)):
            return {"ok": True, "winner": top["id"], "rows": rows,
                    "reason": "aligned", "margin": margin,
                    "evidence": {"rule": top["id"], "score": top["score"], "margin": margin,
                                 "roles": top["roles"], "operator": next(
                                     s.get("operator") for s in sigs if s["id"] == top["id"]),
                                 "hits": [h["t"] for h in top["hits"]],
                                 "coord_rules": top.get("coord_rules", []),
                                 "runner_up": ranked[1]["id"] if len(ranked) > 1 else "-"}}
        reason = "ambiguous:" + ",".join(r["id"] for r in ranked if r["score"] == top["score"])
    elif rows and all(r["negatives"] for r in rows):
        reason = "negative_veto:" + ",".join(sorted({n for r in rows for n in r["negatives"]})[:3])
    elif rows:
        missing = sorted(set(mp.get("required_roles", ["O", "R", "V"])) -
                         set().union(*[set(r["roles"]) for r in rows]))
        reason = "j_incomplete:" + ",".join(missing)
    else:
        reason = "no_strong_hit"

    # 结构通道：仅换域条目启用，插件域内不放宽（防为降数字造假阳性）。
    dom = classify_domain(text, coord) if coord else "plugin"
    if allow_struct is None:
        allow_struct = dom != "plugin"
    if allow_struct:
        s = struct_align(text, sigs, fmap)
        if s["ok"]:
            ev = dict(s["evidence"])
            ev["domain"] = dom
            return {"ok": True, "winner": s["winner"], "rows": s["rows"],
                    "reason": "struct_aligned:" + dom, "margin": s["margin"], "evidence": ev}
        reason = reason + "|struct:" + s["reason"]
    return {"ok": False, "winner": None, "rows": rows, "reason": reason, "margin": 0}


def scan(entries, sigs=None, mp=None, root=None, coord=None):
    """纯计算：逐条产窄候选/abstain 原因，不写账本、不改 status。"""
    mp = mp or load_map(root)
    coord = coord if coord is not None else load_coord(root)
    ok, rejects = validate_signatures(root, mp)
    ck, crej = validate_coord(root, coord, mp)
    if not ok:
        return {"ok": False, "rejects": rejects, "rows": []}
    if not ck:
        return {"ok": False, "rejects": crej, "rows": []}
    sigs = sigs or mp.get("signatures", [])
    rows = []
    for e in entries or []:
        land = e.get("landing")
        vals = land if isinstance(land, list) else ([land] if land else [])
        if e.get("status") != "open" or not any(str(v).startswith(PENDING) for v in vals):
            continue
        a = align(e.get("text"), sigs, mp, e.get("id"), coord)
        rows.append({"id": e.get("id"), "ok": a["ok"], "candidate": a["winner"],
                     "reason": a["reason"], "margin": a.get("margin", 0),
                     "evidence": a.get("evidence")})
    return {"ok": True, "rejects": [], "rows": rows}


# 判别力回测真值：固定用例，不随「本轮已兑现几条」漂移。
# R43 实测教训：不能用当前 pending 分布判退化——兑现后剩余 pending 按定义全是
# abstain，用当前分母会把成功兑现误报成对齐器退化（gate 首跑真实抓到）。
REPLAY_ALIGN_CASES = [
    {"text": "白名单守卫必须遍历实际全集，名单外元素穿透必须报错，名单本身要有独立守卫",
     "expect": "R-RULE-04"},
    {"text": "判据作用域反思：缺陷物理量错位，判据的物理量必须对齐缺陷量",
     "expect": "R-RULE-10"},
    {"text": "阈值设置得太低", "expect": None},
    # R44 坐标口径固定真值：3 正（救回原本 abstain 的缺一角色）+ 3 负（防狂扩/自证循环）
    {"text": "判据作用域下的同一物理量不可测不等于不达标，坐标退化报错而非失败",
     "expect": "R-RULE-10"},
    {"text": "同类判据多次复发，必须分区取证，参考值来自权威标准",
     "expect": "R-RULE-13"},
    {"text": "判据三件套：样本、自证、负例齐备，合法率误报要否决",
     "expect": "R-RULE-14"},
    {"text": "pptx text_frame 整框覆盖 shape run，页眉字号版式", "expect": None},
    {"text": "阈值与对齐都需要关注", "expect": None},
    {"text": "物理量 判据作用域 不可测", "expect": None, "entry_id": "H-0408"},
]


def audit_alignment(root=None, mp=None, entries=None):
    """gate 同构入口（不叫 check_*，避免 CT 分类误扫）：返回 (errors, warnings, evidence_rows)。

    判据：① 签名脱钩判红；② 固定真值回测判别力退化判红；
    ③ 单条 evidence 与投影不符判红；④ 分布只报观测，不代判语义真伪。

    R46 契约显式化：第三个返回值是**证据明细**（分布汇总行 + 至多 12 条逐条
    对齐行），不是覆盖矩阵行——矩阵行由调用方（meta_gap）以 5 字段 schema
    汇总产出。此前调用方把本函数返回值直接当矩阵行注入，导致 gate 矩阵被
    异 schema 行污染（print_matrix KeyError、specimens 坍缩 None 键）。
    """
    errors, warnings = [], []
    mp = mp or load_map(root)
    coord = load_coord(root)
    ce, cw, cr = check_coordinate_authority(root)
    errors.extend("认知对齐·" + x for x in ce)
    warnings.extend(cw)
    vac = []
    ok, rejects = validate_signatures(root, mp, vac_out=vac)
    if vac:
        warnings.append("认知对齐·签名出处核验空转 %d 处：practice 别名引自作者历史，"
                        "本状态无从核验——观察项非缺陷" % len(vac))
    if not ok:
        for r in rejects:
            errors.append("认知对齐·签名脱钩[%s] %s" % (r["id"], r["why"]))
        return errors, warnings, [{"kind": "signature_reject", "rows": rejects}]
    if entries is None:
        entries = _queue_entries(root)
    res = scan(entries, mp=mp, root=root, coord=coord)
    rows = res["rows"]
    eligible = [r for r in rows if r["ok"]]
    pending = len(rows)
    # 判别力用固定真值回测，不能用当前 pending 分布——兑现后剩余 pending
    # 按定义全是 abstain，若拿它判退化会把成功兑现误判成机制失效。
    replay = []
    for c in REPLAY_ALIGN_CASES:
        got = align(c["text"], mp.get("signatures", []), mp, c.get("entry_id"), coord)
        hit = (got["ok"] and got["winner"] == c["expect"]) if c["expect"] else (not got["ok"])
        replay.append({"text": c["text"][:24], "expect": c["expect"],
                       "winner": got["winner"], "reason": got["reason"], "ok": bool(hit)})
    if not all(r["ok"] for r in replay):
        errors.append("认知对齐·判别力退化：固定真值回测 %d/%d 通过——"
                      "对齐器不再区分强弱证据"
                      % (sum(1 for r in replay if r["ok"]), len(replay)))
    fmap = load_falsifier(root)
    texts = {e.get("id"): e.get("text") for e in entries}
    for r in rows:
        ev = r.get("evidence") or {}
        if not r["ok"]:
            continue
        text = texts.get(r["id"], "")
        # R45：证据复算必须走产出它的同一通道（词表 / 结构三问）；
        # 用词表 project 复算结构通道证据会把真对齐误报成「不可复算」。
        if ev.get("via") == "struct_predicate":
            sa = struct_align(text, mp["signatures"], fmap)
            bad = (ev.get("rule") != r["candidate"] or not sa["ok"] or sa["winner"] != r["candidate"]
                   or set(sa["evidence"]["hits"]) != set(ev.get("hits") or [])
                   or sa["evidence"]["must_core"] != ev.get("must_core")
                   or sa["evidence"]["n_q"] != ev.get("n_q")
                   or sa["evidence"]["margin"] != ev.get("margin"))
        else:
            got = align(text, mp["signatures"], mp, r["id"], coord, allow_struct=False)
            bad = (ev.get("rule") != r["candidate"] or not got["ok"] or got["winner"] != r["candidate"]
                   or set((got.get("evidence") or {}).get("hits") or []) != set(ev.get("hits") or []))
        if bad:
            errors.append("认知对齐·证据不可复算[%s] %s" % (r["id"], r["candidate"]))
    dist = Counter(r["reason"].split(":")[0] for r in rows)
    detail = {"kind": "alignment_distribution", "pending": pending,
              "aligned": len(eligible), "reasons": dict(dist),
              "by_rule": dict(Counter(r["candidate"] for r in eligible)),
              "coord_authority": cr[:1], "replay": replay}
    if pending and len(eligible) / pending > 0.8:
        warnings.append("认知对齐·命中率 %.0f%% 偏高，须复核是否放宽过度（第39轮套章复发风险）"
                        % (100.0 * len(eligible) / pending))
    return errors, warnings, [detail] + rows[:12]


def selftest(verbose=True):
    fails, n = [], [0]

    def rep(ok, name, note=""):
        n[0] += 1
        if verbose:
            print("  %s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
        if not ok:
            fails.append(name)

    mp = load_map()
    coord = load_coord()
    ok, rejects = validate_signatures(mp=mp)
    rep(ok, "全部签名与源文档/律载体对账", str(rejects[:2]))
    ck, crej = validate_coord(mp=mp, coord=coord)
    rep(ck, "坐标权威源出处/射程/预算对账", str(crej[:2]))
    ce, _, cr = check_coordinate_authority()
    rep(not ce, "坐标元机制载体体检", str(ce[:1]))
    sigs = mp["signatures"]

    # 1. 强命中：A1 三角色齐备 + 遍历算子
    a = align("白名单守卫必须遍历实际全集，名单外元素穿透必须报错，名单本身要有独立守卫",
              sigs, mp, None, coord)
    rep(a["ok"] and a["winner"] == "R-RULE-04", "三角色+算子择胜", str(a["winner"]))

    # 2. 泛词单词命中 abstain（第39轮噪声挤掉正确项）
    b = align("阈值设置得太低", sigs, mp, None, coord)
    rep(not b["ok"] and b["reason"].startswith("j_incomplete"), "泛词单词 abstain", b["reason"])

    # 3. 判否反例否决：A2 同进程直接 return 不在射程
    c = align("触发送达消费三层同进程内直接 return", sigs, mp, None, coord)
    rep(any(r.get("negatives") for r in c["rows"] if r["id"] == "R-RULE-05"),
        "判否反例否决该律", str([r.get("negatives") for r in c["rows"]]))

    # 4. 平局 abstain：两条律都 O/R/V 齐备且同分
    fake = [
        {"id": "X1", "operator": "遍历", "strong_terms": [
            {"t": "甲", "role": "O"}, {"t": "乙", "role": "R"}, {"t": "丙", "role": "V"}]},
        {"id": "X2", "operator": "遍历", "strong_terms": [
            {"t": "甲", "role": "O"}, {"t": "乙", "role": "R"}, {"t": "丙", "role": "V"}]},
    ]
    mp2 = dict(mp, required_roles=["O", "R", "V"], min_margin=1,
               operator_cues=dict(mp["operator_cues"], **{"遍历": ["遍历"]}))
    d = align("甲乙丙遍历", fake, mp2, None, coord)
    rep(not d["ok"] and d["reason"].startswith("ambiguous"), "平局 abstain", d["reason"])

    # 5. 强证据胜过弱证据：O/R/V 齐备 vs 仅 O
    e = align("甲乙丙遍历", [fake[0], {"id": "X2", "operator": "遍历",
        "strong_terms": [{"t": "甲", "role": "O"}]}], mp2, None, coord)
    rep(e["ok"] and e["winner"] == "X1" and e["margin"] >= 1, "强证据择胜", str(e["margin"]))

    # 6. 可复算：evidence.hits 必在原文
    text = "判据量与缺陷量量纲对齐，错位必须改成可比，否则量纲不可比"
    f = align(text, sigs, mp, None, coord)
    if f["ok"]:
        hit_ok = all(h.lower() in text.lower() for h in f["evidence"]["hits"])
    else:
        hit_ok = False
    rep(f["ok"] and f["winner"] == "R-RULE-10" and hit_ok, "证据逐词可复算", str(f.get("evidence")))

    # 7. 判别力：固定真值回测（兑现后剩余 pending 按定义全是 abstain，
    # 不能拿当前分布判退化——gate 首跑真实抓到的错误判据）。
    replay = [(align(c["text"], sigs, mp, c.get("entry_id"), coord)["winner"] == c["expect"]) if c["expect"]
              else (not align(c["text"], sigs, mp, c.get("entry_id"), coord)["ok"]) for c in REPLAY_ALIGN_CASES]
    rep(all(replay), "固定真值回测有判别力", str(replay))

    # 8. 幂等/纯函数：同输入同输出，且不落盘
    q = json.loads(_resolve(QUEUE_REL).read_text(encoding="utf-8"))
    snap = _resolve(QUEUE_REL).read_text(encoding="utf-8")
    r1 = scan(q.get("entries", []), mp=mp)
    r2 = scan(q.get("entries", []), mp=mp)
    rep(r1 == r2 and _resolve(QUEUE_REL).read_text(encoding="utf-8") == snap,
        "纯函数幂等不落盘")

    # 9–14. R44 坐标口径：3 正（原本 abstain 被救回）+ 3 负（外域/泛词/自证循环不救）
    cp = [
        ("判据作用域下的同一物理量不可测不等于不达标，坐标退化报错而非失败", "R-RULE-10", None),
        ("同类判据多次复发，必须分区取证，参考值来自权威标准", "R-RULE-13", None),
        ("判据三件套：样本、自证、负例齐备，合法率误报要否决", "R-RULE-14", None),
    ]
    for txt, want, eid in cp:
        g = align(txt, sigs, mp, eid, coord)
        rep(g["ok"] and g["winner"] == want and any(
            x.get("kind") for x in (g.get("evidence") or {}).get("coord_rules", [])),
            "坐标归一救回：" + want, str(g.get("winner")))
    cn = [
        ("pptx text_frame 整框覆盖 shape run，页眉字号版式", None),
        ("阈值与对齐都需要关注", None),
        ("物理量 判据作用域 不可测", "H-0408"),
    ]
    for txt, eid in cn:
        g = align(txt, sigs, mp, eid, coord)
        rep(not g["ok"], "坐标归一不越界：" + str(eid or txt[:8]), g["reason"])
    # 同词跨律角色冲突：带合法率语境时只落 O，不得同时冒充 R-RULE-04 的 S
    amb = project("判据三件套分母对全集，合法率误报须否决",
                  next(s for s in sigs if s["id"] == "R-RULE-14"), mp, None, coord)
    rep(all(h["role"] == "O" for h in amb["hits"] if h["t"] == "分母对全集"),
        "同词跨律角色消歧", str(amb["roles"]))
    # 候选律预留：≥3 次复现的实例未裁定前，坐标注入不得借既有律换皮套章。
    hold = align("判据的阳性对照与被测共享同一个关键假设，属循环自证",
                 sigs, mp, "H-0626", coord)
    rep(not hold["ok"] and hold["reason"].startswith("candidate_law_reserved:"),
        "候选律预留阻止换皮套章", hold["reason"])
    # 域坐标权重：PPT API 词胜过政策内容词；政策内容词无 API 时仍归政策域。
    rep(classify_domain("text_frame 整框覆盖，政策名+文号，文号下移解读", coord) == "ppt",
        "域坐标API权重胜出", classify_domain("text_frame 整框覆盖，政策名+文号，文号下移解读", coord))
    rep(classify_domain("官方答复对实施方案的落地解读，五部门分列", coord) == "policy",
        "政策域无API词仍归类", classify_domain("官方答复对实施方案的落地解读，五部门分列", coord))

    # 15–21. R45 可判否三问：换域投影（只换 O，S/R/V 结构不变）
    fmap = load_falsifier()
    rep(len(fmap.get("laws", {})) >= 15, "可判否谓词源覆盖全部有谓词的律",
        "laws=%d" % len(fmap.get("laws", {})))
    # 谓词逐字可核：每条 predicate 必须仍在源文档中
    miss = []
    for lid, ent in fmap.get("laws", {}).items():
        doc = ent.get("source_doc")
        if doc:
            pth = _resolve(doc)
            if pth.exists() and ent["predicate"] not in pth.read_text(encoding="utf-8"):
                miss.append(lid)
    rep(not miss, "谓词与源文档逐字对账", ",".join(miss))
    # 3 正：外域文本，O 是外域名，S/R/V 与律同构
    sp_cases = [
        ("只替换para0会留旧分点，text_frame 必须整框覆盖", "R-RULE-04", "ppt"),
        ("V15 PPTX 内嵌图密度恒 1.00x，根因在产生层，非单页补丁", "R-RULE-12", "ppt"),
        ("kind 可机检必须派生，role 才是人工裁定", "R-RULE-11", "crypto"),
    ]
    for txt, want, dom in sp_cases:
        g = align(txt, sigs, mp, None, coord, fmap)
        rep(g["ok"] and g["winner"] == want and (g.get("evidence") or {}).get("via") == "struct_predicate",
            "换域投影救回：" + want, str(g.get("winner")) + "/" + g.get("reason", "")[:40])
    # 3 负：域规范 / 纯泛词 / 非律文本，不得被结构通道收编
    for txt in ["行内红线分红两色，红色删除线＝一般删改，紫红加粗删除线＝硬性要求被删",
                "全部清单都要核对，失败要记录",
                "阈值与对齐都需要关注"]:
        g = align(txt, sigs, mp, None, coord, fmap)
        rep(not g["ok"], "结构通道不越界：" + txt[:10], str(g.get("winner")) + "/" + g.get("reason", "")[:50])
    # core 门槛：泛词同现（全部+清单）不得冒充名单守卫
    w = struct_project("全部清单都要核对", "R-RULE-04", fmap)
    rep(w["n_q"] >= 2 and not w["core_hits"], "泛词命中但无判别词不算命中", str(w["core_hits"]))
    # 插件域不走结构通道：同一句在插件域内仍按词表通道判，via 不是 struct_predicate
    plug = align("白名单守卫必须遍历实际全集，名单外元素穿透必须报错，名单本身要有独立守卫",
                 sigs, mp, None, coord, fmap)
    rep(plug["ok"] and (plug.get("evidence") or {}).get("via") != "struct_predicate",
        "插件域不被结构通道替代", str((plug.get("evidence") or {}).get("via")))

    print("SEMANTIC-ALIGNMENT selftest %d/%d" % (n[0] - len(fails), n[0]))
    return 0 if not fails else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="结构化认知对齐：J 投影 + 算子 + 强证据择胜")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--validate", action="store_true", help="只校验签名与源文档对账")
    ap.add_argument("--audit", action="store_true", help="对真实 pending 台账做对齐分布审计")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.validate:
        ok, rejects = validate_signatures()
        data = {"ok": ok, "rejects": rejects}
    else:
        e, w, r = audit_alignment()
        data = {"ok": not e, "errors": e, "warnings": w, "rows": r}
    if a.json:
        Path(a.json).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False)[:2500])
    return 0 if data["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
