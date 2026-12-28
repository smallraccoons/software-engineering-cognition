#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落位链接表：把「认知→判据」的锚点从**散文文本**换成**稳定 id 对**。

缺陷（本轮实测，非推断）
------------------------
`index_audit.check_landing_consume` 的判据化判定是：

    hit = [r for r in rule if r in crit_blob]      # r = "rule:" 后面的中文短语

即拿一句散文短语去 grep 判据的描述文本。三个后果同族：
  1) **措辞即契约**：改一个同义词，判据化数就变——判据在测文本相似度，不是测消费；
  2) **锚点不可迁移**：判据改名/搬节，锚点断而链接仍在账上（假账）；
  3) **分母是脏的**：机制位 129 条里 43 条是**记叙句**（"XX 已修/实测 N 处"），
     它们是实例记录不是机制；拿它们做分母，「判据化率」就成了噪声指标。

第一性判断：**锚点必须是 id，不是位置**。凡用"文本在哪"当键的链接，
都会在改写时断；id 不会。这与 MM-03（软引用解耦）是同一母规则：
硬引用（正文位置）→ 软引用（id + 可解析校验）。

本模块给三条边，缺一条就回到原状：
  build    生成链接（rule:/gate: 精确匹配 + 族名→格→同格判据的候选）
  audit    双向对账（认知侧判据化 / 判据侧 consumes）+ 分母清洗（矛盾形态剔除并报数）
  render   把 consumes **反向派生**进 .criteria-index.json（禁手填，避免双源）

人裁定的边界
------------
族名→格的映射表 `archive/.family-cell-map.json` 由本轮**提议**、标 `pending_ratify`；
未裁定的映射只用来产候选，不计入判据化——否则等于机器给自己发合格证。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import peers as _PEERS              # noqa: E402  R163：peer 由自身位置派生
import argparse
import json
import re
from pathlib import Path

QUEUE_REL = "references/harvest-queue.json"
IDX_REL = "archive/.criteria-index.json"


def _is_fresh(root):
    """R492：fresh 探针（懒导入 bootstrap；失败回落 False 不误降级）。"""
    try:
        import bootstrap as _bs
        return _bs.is_fresh(root)
    except Exception:
        return False
MM_REL = "archive/.mechanism-map.json"
MAP_REL = "archive/.landing-map.json"
FCM_REL = "archive/.family-cell-map.json"
RULE_PREFIX = ("rule:", "gate:")


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _dump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")


def _fcm(root, create=True):
    """族名→格坐标映射。不存在时写一份**起草稿**（pending_ratify）。

    为什么必须有它：实测 harvest 的族名（判据形态/自证/作用域/口径/载体/派生）
    与机制等价表的族名（家族上限/分段预算/软引用解耦…）**两套不相通**，
    86 条机制位规范句里 0 条能按族名落到格 → 按格检索、按格链接全都不可用。
    统一语言建了，缺的正是这两套族名之间的一张映射。
    """
    p = Path(root) / FCM_REL
    d = _load(p)
    if d or not create:
        return d or {"maps": []}
    draft = [
        ("作用域", ["CRITERION", "COVER"], "MM-06 射程声明", "作用域漏报＝射程未声明"),
        ("判据形态", ["CRITERION", "JUDGE"], "待命名（格缺）", "判据量/判据的判据"),
        ("自证", ["CRITERION", "COVER"], "MM-06 射程声明", "自证＝判据对自己射程的覆盖声明"),
        ("载体", ["CRITERION", "REFER"], "MM-03 软引用解耦", "载体存在≠被消费"),
        ("派生", ["OBJ", "ALIGN"], "MM-04 生成器派生", "派生层手改/双源漂移"),
        ("口径", ["FACT", "ALIGN"], "MM-07 格坐标检索", "口径不一致＝同一事实两把尺子"),
        ("名词", ["FACT", "ALIGN"], "MM-07 格坐标检索", "命名不统一＝无法按格召回"),
    ]
    out = {"version": 1, "status": "pending_ratify",
           "why": ("harvest 族名与机制族名是两套本体，缺映射则按格检索/按格链接不可用；"
                   "本表为本轮提议，未经裁定前只用于产候选，不计入判据化。"),
           "maps": [{"family": f, "cell": c, "to_mech": m, "why": w}
                    for f, c, m, w in draft]}
    _dump(p, out)
    return out


def _norm(s):
    return re.sub(r"\s+", "", str(s or ""))


def partition(root):
    """分母清洗：机制位 ∩ 规范句＝真分母；机制位 ∩ 记叙句＝形态矛盾，剔出并报数。

    这不是"把不听话的样本剔掉"：记叙句在语法上就不是机制（机制是规则）。
    位给对了、形态不对，说明定性判据用的是**关键词命中数**而不是语法形态——
    实测 `locus_why` 写着「分项 {'mechanism': 3...}，最高=mechanism(3)」，
    即"命中最多的一类"冒充"它属于这一类"。
    """
    q = _load(Path(root) / QUEUE_REL, {}) or {}
    mech = [e for e in (q.get("entries") or []) if e.get("locus") == "mechanism"]
    denom = [e for e in mech if e.get("form") == "normative"]
    contra = [e for e in mech if e.get("form") != "normative"]
    return denom, contra, mech


def _crit_blobs(idx):
    out = {}
    for name, v in (idx.get("criteria") or {}).items():
        out[name] = _norm(" ".join([name, str(v.get("desc") or ""),
                                   str(v.get("scope") or "")]))
    return out


def _cell_of(idx):
    out = {}
    for name, v in (idx.get("criteria") or {}).items():
        c = v.get("cell") or []
        if len(c) == 2:
            out.setdefault(tuple(c), []).append(name)
    return out


def build(root, by="R158", dry=False):
    """生成链接：① landing 精确匹配 ② 族→格→同格判据（唯一时才成链）。

    有歧义的一律进 candidates 不写链接——"猜一条"会把对账变成自证。
    """
    root = Path(root)
    idx = _load(root / IDX_REL, {}) or {}
    mm = _load(root / MM_REL, {}) or {}
    fcm = _fcm(root)
    blobs = _crit_blobs(idx)
    cells = _cell_of(idx)
    denom, contra, _ = partition(root)
    fam2cell = {}
    for m in (mm.get("entries") or []):
        for k in [m.get("family")] + list(m.get("aliases") or []):
            if k:
                fam2cell[k] = tuple(m.get("cell") or [])
    fmap = {m["family"]: tuple(m["cell"]) for m in (fcm.get("maps") or [])
            if m.get("cell")}

    links, cands, unresolved = [], [], []
    mp0 = _load(root / MAP_REL, {}) or {}
    _rej = {(x.get("cog"), x.get("family")) for x in (mp0.get("rejected") or [])}
    have = {}
    for ln in (_load(root / MAP_REL, {}) or {}).get("links") or []:
        have[(ln.get("cog"), ln.get("criterion"))] = ln
    # 候选队列与正式链必须对账（R160）：已裁定的 (cog, criterion) 不得再出现在候选里，
    # 否则同一条认知每轮都被"重新裁定"一次，候选数永远降不下去——待办队列若含已完成项，
    # 它的长度就不再表示欠账量。这里按 (cog, criterion) 对扣除，不是整条 cog 扣除：
    # 一条认知可同时实现多个判据（H-0101 既有幂等也有消费），只扣已裁的那一对。
    linked_by_cog = {}
    for (c, g) in have:
        linked_by_cog.setdefault(c, set()).add(g)

    for e in denom:
        cid, text = e.get("id"), _norm(e.get("text"))
        vals = e.get("landing")
        vals = vals if isinstance(vals, list) else ([vals] if vals else [])
        rules = [str(v) for v in vals if str(v).startswith(RULE_PREFIX)]
        hit = None
        for r in rules:
            t = _norm(str(r).split(":", 1)[1])
            if not t:
                continue
            exact = [n for n, b in blobs.items() if t == _norm(n)]
            contain = [n for n, b in blobs.items() if t and (t in b or b in t)]
            pick = exact or (contain if len(contain) == 1 else [])
            if pick:
                hit = (pick[0], "rule_exact" if exact else "rule_unique")
                break
            if contain:
                left = [x for x in contain if x not in linked_by_cog.get(cid, set())]
                if left:
                    cands.append({"cog": cid, "src": r, "origin": _origin(e),
                                  "why": "短语命中多条判据，须人裁定",
                                  "options": left[:5]})
        if hit:
            links.append({"cog": cid, "criterion": hit[0], "by": by,
                          "src": hit[1], "note": ""})
            continue
        if rules:
            # R273：rule:<id> 的**规则级消费**边——规则已 implemented 且有 impl 判据
            # 时，消费单位是规则（规则→impl 判据），不是单条判据。原 build 只认
            # cog↔criterion 一条边，把这 24 条「规则已落地且被多判据实现」错报成
            # 判据化 0 的真实样本（层级错配冒充缺口，同 R160 audit 的修正）。
            # 落链：经该规则 impl 的每条判据（非规则本身，因为 links 的锚点是 criterion）。
            _rules = {r.get("id"): r for r in ((_load(root / RULES_REL, {}) or {}).get("rules") or [])}
            _impl_links = []
            for _r in rules:
                _rid = str(_r).split(":", 1)[1].strip()
                _rr = _rules.get(_rid) or {}
                if (_rr.get("impl") or []) and str(_rr.get("status")) == "implemented":
                    for _m in _rr.get("impl") or []:
                        if _m in blobs:
                            _impl_links.append({"cog": cid, "criterion": _m, "by": by,
                                                "src": "rule_impl",
                                                "note": "规则 %s 已实现，消费单位=规则，经 impl 判据落链" % _rid})
            if _impl_links:
                links.extend(_impl_links)
                continue
            unresolved.append({"cog": cid, "landing": rules,
                               "why": "rule:/gate: 落位在判据里找不到对应（判据化 0 的真实样本）"})
            continue
        # 无 rule 落位：走族→格→同格判据。**只产候选，不建链**——
        # R158 首次实跑时"格内唯一判据即视为命中"把 5 条口径类实例链到了
        # check_mechanism_map 上（纯属该格只有 1 条判据），这是**用格的稀疏
        # 冒充语义匹配**，与"唯一命中就算对"同族。链是裁定动作，不是推断结果。
        cell = fam2cell.get(e.get("family")) or fmap.get(e.get("family"))
        if not cell:
            continue
        opts = cells.get(tuple(cell)) or []
        opts = [o for o in opts if o not in linked_by_cog.get(cid, set())]
        if opts and (cid, e.get("family")) not in _rej:
            # R51：候选带可复算 evidence（文本↔判据 desc 的 bigram 重叠），不是无依据的候选。
            _blobs = _crit_blobs(idx)
            _ov = {o: _overlap(text, str(_blobs.get(o) or "")) for o in opts}
            _srt = sorted(_ov.items(), key=lambda kv: (-kv[1], kv[0]))
            _top = _srt[0] if _srt else ("", 0)
            # R277 收束（第一性）：候选的 options 若 = 同格全体（无判别力），它就不是
            # 「待裁语义题」，而是「族→格粗筛」的噪声——原始实现把整格判据全塞进 options，
            # 于是 26 条候选永远挂账（人每轮重读同样的格内全体）。判别力 = 证据是否有区分：
            #   · 若 top 与次优 margin ≥ 1 且 top>0 → 有判别力的候选（保留，可裁）
            #   · 否则（全体 0 或 margin=0）→ **无判别力**：自动裁定 reject(no_discrimination)，
            #     不是待人读，而是无可判信息（可复算、可逆：rejected 带 basis）。
            _second = _srt[1][1] if len(_srt) > 1 else 0
            _margin = _top[1] - _second
            if _top[1] > 0 and _margin >= 1:
                cands.append({"cog": cid, "cell": list(cell), "family": e.get("family"),
                              "origin": _origin(e),
                              "why": "族→格候选判据（有判别力，待裁定）",
                              "evidence": {"max_overlap": _top[1], "top_option": _top[0],
                                           "margin": _margin},
                              "options": [o for o, _ in _srt[:6]]})
            elif _top[1] < 3:
                # 低重叠（<3）：不是待裁题——自动裁定不成立（可复算 basis；不触防滥用门槛）
                _ov_b = _ov
                _rej_list = mp0.setdefault("rejected", [])
                if not any(x.get("cog") == cid and x.get("family") == e.get("family")
                           for x in _rej_list):
                    _rej_list.append({
                        "cog": cid, "family": e.get("family"),
                        "why": "低证据重叠（max_overlap=%d<3）且无区分——机器自动裁定不成立"
                               "（R277 收束：可复算、可逆）" % _top[1],
                        "by": "assistant:landing_link.build", "verdict": "reject",
                        "basis": {"options": opts[:6], "option_overlap": _ov_b,
                                  "max_overlap": _top[1], "margin": _margin,
                                  "auto": "no_discrimination"}})
                _rej.add((cid, e.get("family")))
            else:
                # max_overlap≥3 但 margin=0：证据有重叠却无法区分 → 不是「无判据对应」，
                # 须保留为候选并明确标「判别力不足」（不得硬 reject——防滥用规则）。
                cands.append({"cog": cid, "cell": list(cell), "family": e.get("family"),
                              "origin": _origin(e),
                              "why": "族→格候选判据（证据重叠但无区分 margin=0；判别力不足）",
                              "evidence": {"max_overlap": _top[1], "top_option": _top[0],
                                           "margin": _margin, "discrimination": False},
                              "options": [o for o, _ in _srt[:6]]})

    # 作者声明位：判据在登记时就写 consuming: [cog]（造判据时最清楚它实现哪条认知）。
    # 这是**裁定过的声明**，不是推断，故可入链；与 rule_exact 同属"写过就是说过"。
    for name, v in (idx.get("criteria") or {}).items():
        for cid in (v.get("consuming") or []):
            links.append({"cog": cid, "criterion": name, "by": by,
                          "src": "author_declared", "note": "判据登记时声明它实现此认知"})

    for k, v in have.items():
        if k not in {(l["cog"], l["criterion"]) for l in links}:
            links.append(v)                     # 人已裁定的链接不因重算丢失
    # R273：rule_impl 边（规则级消费）——规则 implemented 且 impl 判据可解析，
    # 是**裁定过的既成事实**（同 author_declared：写过就是说过），直接入 links，
    # 不留在 suggested（suggested 是"未裁定的机器候选"；规则已实现不是候选）。
    have_pairs = {(l["cog"], l["criterion"]) for l in have.values()}
    for l in [x for x in links if x.get("src") == "rule_impl"]:
        if (l["cog"], l["criterion"]) not in have_pairs:
            have[(l["cog"], l["criterion"])] = l
    # build 只产**候选**，不写 links：links 是人的裁定（link() 唯一入口）。
    # 若 build 重写 links，则人裁定的链接会被机器重算覆盖——"机器不代裁定"
    # 这条律在链接上照样成立，与 cell_synth 的命名槽位同一条。
    out = {"version": 1,
           "why": "锚点是 id 对，不是散文位置；links 由人裁定（link 入口），"
                  "suggested 是机器候选；consumes 由 links 反向派生（禁手填）",
            "links": sorted(have.values(), key=lambda x: (x.get("cog"), x.get("criterion"))),
            "suggested": sorted([l for l in links
                                 if (l["cog"], l["criterion"]) not in have],
                                key=lambda x: (x["cog"], x["criterion"])),
           "candidates": cands, "unresolved": unresolved,
           # R50: rejected must survive build (otherwise recompute wipes the verdict = verdict lost)
           "rejected": sorted(mp0.get("rejected") or [],
                              key=lambda x: (x.get("cog") or "", x.get("family") or ""))}
    if not dry:  # dry-run 须真 dry：只算不落盘（build 原无条件 _save_map＝fail-open）
        _save_map(root, out)
    return {"ok": True, "links": len(out["links"]),
            "suggested": len(out["suggested"]), "candidates": len(cands),
            "unresolved": len(unresolved), "denom": len(denom),
            "excluded_narrative": len(contra)}


def _rejected_issues(root, mp, idx):
    """R51：rejected（裁定=否）的**可复算依据 + 防滥用**。

    第一性：裁定=否与裁定=是同等对待——都要「有理有据」且「有成本」。
      ① basis.option_overlap 可重算（文本↔判据 desc 的 bigram 重叠），与记录不符 = 虚假依据；
      ② basis.max_overlap < 3（阈值）：高重叠仍否决 = 滥用（把有理据的候选当垃圾）；
      ③ basis.options 须非空（没有候选的否决 = 空拒）。
    重算用的文本从 harvest-queue 取（if exists），desc 从 criteria-index 取。
    返回 [issue,...]；空即合规。
    """
    issues = []
    try:
        q = _load(Path(root) / "references" / "harvest-queue.json", {}) or {}
        qmap = {e.get("id"): e for e in (q.get("entries") or [])}
    except Exception:
        qmap = {}
    crit = (idx.get("criteria") or {})
    for x in (mp.get("rejected") or []):
        cog, fam = x.get("cog"), x.get("family")
        b = x.get("basis") or {}
        opts = b.get("options") or []
        if not opts:
            issues.append("rejected %s×%s 无 options 依据（空拒）" % (cog, fam))
            continue
        text = str((qmap.get(cog) or {}).get("text") or "")
        ov = {o: _overlap(text, (crit.get(o) or {}).get("desc") or "") for o in opts}
        rec = b.get("option_overlap") or {}
        bad = [o for o in opts if rec.get(o) != ov.get(o)]
        if bad:
            issues.append("rejected %s×%s basis.option_overlap 不可复算（%s）→ 虚假依据"
                          % (cog, fam, bad[:3]))
        if (b.get("max_overlap") or 0) >= 3:
            issues.append("rejected %s×%s max_overlap=%s≥3 仍否决 → 误否决/滥用（高重叠须待裁）"
                          % (cog, fam, b.get("max_overlap")))
    return issues


def audit(root):
    """双向对账：认知侧（机制位是否被判据消费）/ 判据侧（判据是否消费任何认知）。

    两个方向缺一即漏：
      只查认知侧 → 「凭空造的判据」（谁都不消费）全绿；
      只查判据侧 → 「沉淀了没人执行」全绿。
    """
    root = Path(root)
    idx = _load(root / IDX_REL, {}) or {}
    mp = _load(root / MAP_REL, None)
    denom, contra, mech = partition(root)
    if mp is None:
        return {"ok": False, "readable": False, "fresh": _is_fresh(root),
                "why": "落位链接表缺失：%s（LC 只能回落散文匹配＝措辞即契约）" % MAP_REL,
                "denom": len(denom), "excluded": len(contra)}
    links = mp.get("links") or []
    crit = set((idx.get("criteria") or {}).keys())
    cog = {e.get("id") for e in mech}
    dangling = [l for l in links
                if l.get("criterion") not in crit or l.get("cog") not in cog]
    valid = [l for l in links if l not in dangling]
    linked = {l["cog"] for l in valid}
    cons = {}
    for l in valid:
        cons.setdefault(l["criterion"], []).append(l["cog"])
    unconsumed = [n for n in crit if not cons.get(n)]
    claimed_denom = [e for e in denom if e.get("id") in linked]
    rate = 100.0 * len(claimed_denom) / max(1, len(denom))
    # 判据化 0 的真实样本：落了 rule:/gate: 但**没有任何消费载体**。
    # R160 修正：rule:<id> 的消费单位是**规则**，不是单条判据——R-RULE-01 的 impl 是
    # 4 条判据函数，若只承认 cog↔criterion 一条边，则"规则已落地且被 4 条判据实现"
    # 会被记成"判据化 0"。载体层级不同不等于没有消费（层级错配冒充缺口）。
    rules = {r.get("id"): r for r in ((_load(root / RULES_REL, {}) or {}).get("rules") or [])}
    orphan_rule = []
    for e in denom:
        lg = e.get("landing")
        if not (lg and not isinstance(lg, (list, dict)) and str(lg).startswith(RULE_PREFIX)):
            continue
        if e.get("id") in linked:
            continue
        rid = str(lg).split(":", 1)[1].strip()
        r = rules.get(rid) or {}
        if (r.get("impl") or []) and str(r.get("status")) == "implemented":
            continue                          # 规则级消费成立（规则→实现判据），非缺口
        orphan_rule.append(e.get("id"))
    why = []
    if dangling:
        why.append("悬空链接 %d 条：%s" % (len(dangling), dangling[:3]))
    return {"ok": not dangling, "readable": True, "why": why,
            "denom": len(denom), "linked": len(claimed_denom), "rate": round(rate, 1),
            "excluded_narrative": len(contra),
            "contra_sample": [e.get("id") for e in contra[:6]],
            "unconsumed_criteria": unconsumed, "n_criteria": len(crit),
            "orphan_rule": orphan_rule, "candidates": len(mp.get("candidates") or []),
            "links": len(links), "dangling": dangling,
            # R51：否决态须有可复算依据（basis 重算一致 + max_overlap<阈值），否则=假处置
            "rejected": _rejected_issues(root, mp, idx)}



RULES_REL = "archive/.rules.json"
QUEUE_REL = "references/harvest-queue.json"
SPEC_REL = "archive/.specimens.json"
# 合法落位形态（全部要求可解析）。散文锚点不在其中——散文没有 id，改名即断。
# R178：形态枚举改为**单源**（cogledger.LANDING_FORMS）。此前本文件自带一份，
# 与 resolve() 的 if 分支各自维护；加 `pending-rule` 时只改了后者，
# 门禁当场把 10 条迁移条目判成"散文锚点"——新形态被判成非法。
import cogledger as _ck

KINDS = _ck.LANDING_PREFIXES


def _read_first_existing(cands):
    """读候选路径中第一个存在文件的内容；都不可读时返回空串。"""
    for c in cands:
        try:
            return Path(c).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return ""


def _anchor_resolves_to_heading(text, anchor, cold_root=None):
    """锚点能否在文本中解析为真实标题（位置引用，非散文）。

    复核修复（实践是检验真理的唯一标准）：旧检查以 len>24/含标点为「散文」代理，
    实测把合法章节标题（H-0575→57-集合量与基数.md:201、H-0757→121-R466报告.md:116）
    误判为散文——标题是位置引用，不是说明文字。改为测真实属性：锚点以标题形态
    出现于目标文本即非散文；解析不到标题者仍判散文（判别力不变，只去假阳性）。

    R475：轮转把整节（含标题）迁入 `archive/cold/`，暖层只留 `## [已归档] …` +
    `> [已归档] … → archive/cold/…` 桩。标题锚点的物理量是「它是某节的原标题」，
    不是「它必须留在暖层」；只查暖层文字 ⇒ 迁出节的合法标题锚点被判散文，与
    R169 锚点-轮转互斥同源。跟随冷存桩到真实存在的冷存原文查标题行；冷存缺失
    或不含该标题仍判 False（判别力不降）。
    """
    if not anchor or not text:
        return False

    def _in_heads(t):
        for line in (t or "").splitlines():
            s = line.strip()
            if s.startswith("#"):
                h = s.lstrip("#").strip()
                if h and anchor in h:
                    return True
        return False

    if _in_heads(text):
        return True
    try:
        import payload as _PL
        import re as _re

        def _follow(rel):
            rel = rel.strip()
            # R492：本模块 os 以 _os 导入（顶部 import os as _os），裸 os 在此
            # NameError 会被下方 except 吞掉——致 R475 冷存链与 R492 整卷桩跟桩
            # 双双失效。箭头正案 selftest 靠暖层标题含锚点子串在 _in_heads 短路，
            # 从未进此分支，故该 NameError 长期潜伏。
            if _os.path.isabs(rel):
                q = Path(rel)
            elif cold_root:
                q = Path(cold_root) / rel
            else:
                return False
            return q.is_file() and _in_heads(
                q.read_text(encoding="utf-8", errors="replace"))

        for _m in _PL._ARCH_RE.finditer(text):
            if _follow(_m.group(1)):
                return True
        # R492：整卷冷迁桩的第二载体——「全文逐字见 `archive/cold/X.md`」
        # （无 → 箭头，_ARCH_RE 匹配不到；该形态在 archive_lookup 走 PTR_RE_CAP
        # 存在性声称通道）。H-0575→57 整卷冷迁实测中招：锚点标题在冷存原文里，
        # 跟桩不到即被判散文。跟桩逻辑同上，判别力不变（冷存缺失/不含标题仍 False）。
        for _m in _re.finditer(r"(archive/cold/[^\s`]+\.md)", text):
            if _follow(_m.group(1)):
                return True
    except Exception:
        pass
    return False


def _anchor_cold_selftest():
    """R475 冷存链自证：迁出节标题锚点跟冷存桩可解析；冷存不含该标题仍判散文。"""
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    (tmp / "archive" / "cold").mkdir(parents=True)
    (tmp / "references").mkdir()
    (tmp / "archive" / "cold" / "x.md").write_text(
        "## 16. 锚点示例（原标题）\n\n正文\n", encoding="utf-8")
    warm = ("## [已归档] 16. 锚点示例（原标题）\n\n"
            "> [已归档] 16. 锚点示例（原标题） · 30 B → archive/cold/x.md\n")
    _NL = chr(10)
    warm_whole = ("## [已归档] 57 · 集合量与基数" + _NL + _NL +
                  "> [已归档] 全文逐字见 `archive/cold/x.md`。" + _NL)
    cases = (
        (_anchor_resolves_to_heading(warm, "16. 锚点示例（原标题）", tmp), True,
         "迁出节标题锚点跟冷存链可解析"),
        (_anchor_resolves_to_heading(warm, "20. 不存在的标题：伪锚点", tmp), False,
         "冷存无该标题仍判散文（不放水）"),
        (_anchor_resolves_to_heading(warm_whole, "16. 锚点示例（原标题）", tmp), True,
         "R492：整卷冷迁桩（无→箭头）锚点跟冷存可解析"),
        (_anchor_resolves_to_heading(warm_whole, "20. 不存在的标题：伪锚点", tmp), False,
         "R492：整卷冷迁桩冷存不含该标题仍判散文（不放水）"),
    )
    ok = all(c[0] == c[1] for c in cases)
    return {"ok": ok, "n": len(cases),
            "passed": sum(1 for c in cases if c[0] == c[1]),
            "checks": [(c[0] == c[1], c[2]) for c in cases]}


def _skill_anchor_selftest():
    """R494 skill: 分支锚点复核修复自证（与 doc: 分支同型·消同量两实现两读数）：
    标题锚点（含「## 」前缀形态）不判散文（去假阳性）；真散文锚点仍判散文
    （判别力不变）。注入假 peer——自证不依赖真实 peer 在场（SS 作用域）。"""
    global _PEERS
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="landing_skill_selftest_"))
    peer = tmp / "peer"
    (peer / "references").mkdir(parents=True)
    (peer / "references" / "x.md").write_text(
        "## 6. 构建管线模式（build.py 的可复用骨架）\n\n正文散文。\n",
        encoding="utf-8")
    (tmp / "references").mkdir()
    entries = [
        {"id": "T-1", "landing":
         "skill:fakepeer/references/x.md## 6. 构建管线模式（build.py 的可复用骨架）"},
        {"id": "T-2", "landing":
         "skill:fakepeer/references/x.md#6. 构建管线模式（build.py 的可复用骨架）"},
        {"id": "T-3", "landing":
         "skill:fakepeer/references/x.md#自然词靠**用法分布**归类，术语靠**声明位置**归类"},
    ]
    (tmp / "references" / "harvest-queue.json").write_text(
        json.dumps({"entries": entries}, ensure_ascii=False), encoding="utf-8")
    real = _PEERS

    class _FakePeers:
        def root(self, name):
            return peer if name == "fakepeer" else None

    _PEERS = _FakePeers()
    try:
        r = landing_forms(tmp)
    finally:
        _PEERS = real
    prose_ids = {x["id"] for x in r.get("prose") or []}
    checks = [
        ("T-1" not in prose_ids,
         "「## 」前缀标题锚点不判散文（len>24 假阳性去除）"),
        ("T-2" not in prose_ids,
         "裸标题锚点不判散文（真实属性：解析到标题即非散文）"),
        ("T-3" in prose_ids,
         "真散文锚点仍判散文（判别力不变·不放水）"),
    ]
    return {"ok": all(c for c, _ in checks), "n": len(checks),
            "passed": sum(1 for c, _ in checks if c),
            "checks": [(c, m) for c, m in checks]}


def _doc_peer_selftest():
    """R496 doc: 分支跨 skill peer 解析自证（与 skill: 分支同型·消同量两实现两读数）：
    doc:fakepeer/... 经 peer 解析；peer 不存在进 na（不判悬空·R163 同型）；本地
    doc:references/... 仍按 root 解析（回归不破·判别力不变）。注入假 peer——自证
    不依赖真实 peer 在场（SS 作用域）。"""
    global _PEERS
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="landing_doc_selftest_"))
    peer = tmp / "peer"
    (peer / "references").mkdir(parents=True)
    (peer / "references" / "x.md").write_text("## 4.2 标题\n正文。\n", encoding="utf-8")
    (tmp / "references").mkdir()
    (tmp / "references" / "local.md").write_text("## 本地\n正文。\n", encoding="utf-8")
    entries = [
        {"id": "D-1", "landing": "doc:fakepeer/references/x.md#4.2"},
        {"id": "D-2", "landing": "doc:nosuchpeer/references/x.md"},
        {"id": "D-3", "landing": "doc:references/local.md"},
    ]
    (tmp / "references" / "harvest-queue.json").write_text(
        json.dumps({"entries": entries}, ensure_ascii=False), encoding="utf-8")
    real = _PEERS

    class _FakePeers:
        def root(self, name):
            return peer if name == "fakepeer" else None

    _PEERS = _FakePeers()
    try:
        r = landing_forms(tmp)
    finally:
        _PEERS = real
    unres_ids = {x["id"] for x in r.get("unresolvable") or []}
    na_ids = {x["id"] for x in r.get("not_applicable") or []}
    checks = [
        ("D-1" not in unres_ids, "doc:fakepeer/... 跨 skill 指针经 peer 解析（R496 修复）"),
        ("D-2" in na_ids and "D-2" not in unres_ids, "peer 不存在进 na 不判悬空（R163 同型）"),
        ("D-3" not in unres_ids, "本地 doc:references/... 仍按 root 解析（回归不破）"),
    ]
    return {"ok": all(c for c, _ in checks), "n": len(checks),
            "passed": sum(1 for c, _ in checks if c),
            "checks": [(c, m) for c, m in checks]}


def landing_forms(root):
    """落位串的形态与可解析性。

    缺陷：`landing: "rule:载体不变性"` 把**规则名当 id**。规则名一改即断，
    且无法判「这条规则有没有实现」——H-0177 被判「落了 rule 但判据集合无实现」，
    而规则集合根本不存在，故该结论本身不可机检。修法不是给 H-0177 补实现，
    是给规则建 id（.rules.json），并要求 landing 指向 id。
    """
    root = Path(root)
    q = _load(root / QUEUE_REL, {}) or {}
    rules = {r.get("id"): r for r in ((_load(root / RULES_REL, {}) or {}).get("rules") or [])}
    crit = set(((_load(root / IDX_REL, {}) or {}).get("criteria") or {}).keys())
    spec = {x.get("id") for x in ((_load(root / SPEC_REL, {}) or {}).get("specimens") or [])}
    skill = ""
    sp = ENG / "SKILL.md"
    if sp.exists():
        skill = sp.read_text(encoding="utf-8", errors="ignore")
    by_kind, prose, unres = {}, [], []
    na = []          # R163：peer 缺失导致本机无从核对的指针（不适用 ≠ 不可解析）
    landed = 0
    for e in (q.get("entries") or []):
        l = e.get("landing")
        vals = l if isinstance(l, list) else ([l] if l else [])
        if vals:
            landed += 1
        for v in vals:
            v = str(v)
            head = next((k for k in KINDS if v.startswith(k)), None)
            if head is None:
                if any("\u4e00" <= ch <= "\u9fff" for ch in v) or ":" in v:
                    prose.append({"id": e.get("id"), "landing": v,
                                  "why": "落位无合法形态前缀（须 %s 之一）" % "/".join(KINDS)})
                continue
            by_kind[head] = by_kind.get(head, 0) + 1
            ok = True
            if head == "rule:":
                rid = v[5:].strip()
                ok = rid in rules
                if ok and not (rules[rid].get("impl") or []):
                    unres.append({"id": e.get("id"), "landing": v,
                                  "why": "规则 %s「%s」无实现判据（母规则空转）"
                                         % (rid, rules[rid].get("name"))})
                    continue
            elif head == "criterion:":
                ok = v[10:].strip() in crit
            elif head == "sample:":
                ok = v[7:].strip() in spec
            elif head == "skill:":
                body = v[6:].strip()
                path, _, anchor = body.partition("#")
                pr = relp = None
                if "/" in path:
                    # 跨 skill 指针：skill:<name>/<relpath>。按**实际文件**判，
                    # 不按本 SKILL.md 判——按本 skill 判会把所有跨 skill 指针报成悬空。
                    # R163：peer 位置由自身位置派生（原先硬编码 Path.home()，
                    # 整份插件搬到别处即全判悬空 46 项）。peer absent ⇒ 该指针
                    # **本机无从核对**，进 na 列表可见，不进 unres（非缺陷）。
                    pname, _, relp = path.partition("/")
                    pr = (_PEERS.root(pname)
                          if pname not in ("scripts", "references", "") else None)
                    if pname not in ("scripts", "references", "") and pr is None:
                        na.append({"id": e.get("id"), "landing": v,
                                   "why": "peer %s absent（本机无从核对）" % pname})
                        continue
                    ok = bool(pr and relp and (Path(str(pr)) / relp).exists()) \
                        or (root.parent / path).exists()
                else:
                    ok = bool(path) and path in skill
                # 锚点位置禁散文：`#更坏——静默读到同名文件，产出假绿` 是说明，
                # 不是锚点。散文进锚点位，等于让「改这条注释」变成「断这个链接」。
                # R494 复核修复（与 doc: 分支同型——消除「同量两实现两读数」）：
                # len/标点启发式把合法章节标题误判为散文（H-0506 实测：
                # 「## 6. 构建管线模式（build.py 的可复用骨架）」是 17 卷真实
                # 标题，被 len>24 代理误报）。改测真实属性：锚点能解析到目标
                # 文档标题即非散文；解析不到标题才判散文。判别力不变（真散文
                # 仍判），只去假阳性。「## 标题」前缀形态先归一为标题文本再
                # 解析——_anchor_resolves_to_heading 是子串匹配，带前缀必漏。
                if ok and anchor and (len(anchor) > 24 or any(
                        c in anchor for c in "—－，,；;。…")):
                    _cands = []
                    if "/" in path and pr is not None and relp:
                        _cands.append(Path(str(pr)) / relp)
                    _cands.append(root.parent / path)
                    _doc = next((c for c in _cands if c.exists()), None)
                    _a = anchor.lstrip("#").strip() or anchor
                    if not _anchor_resolves_to_heading(
                            _read_first_existing(_cands), _a,
                            (_doc.parent.parent if _doc else root)):
                        prose.append({"id": e.get("id"), "landing": v,
                                      "why": "锚点位置是散文叙述（%r），不是可解析锚点"
                                             % anchor[:18]})
                        continue
            elif head == "doc:":
                body = v[4:].strip()
                path, _, anchor = body.partition("#")
                # 允许 <skillname>/references/... 前缀：同一个物理量（references 下的文件）
                # 有两种合法写法，只认一种会把另一类全判悬空。
                cands = [root / path]
                pref = path.split("/", 1)
                if len(pref) == 2:
                    cands.append(root / pref[1])
                    # R496：跨 skill doc: 指针的 peer 解析（与 skill: 分支同型——先前
                    # doc: 缺这一步，致 doc:ppt-craft/references/... 跨 skill 引用必判悬空；
                    # H-0234/0817/0818/0819 实测目标文件在 peer 中存在却被误判）。前缀为
                    # 已知 peer skill 名（非本仓 scripts/references）时经 _PEERS.root 解析；
                    # peer 不存在进 na（本机无从核对≠悬空，R163 与 skill: 分支一致）。
                    pname = pref[0]
                    if pname not in ("scripts", "references", ""):
                        pr = _PEERS.root(pname)
                        if pr is None:
                            na.append({"id": e.get("id"), "landing": v,
                                       "why": "peer %s absent（本机无从核对）" % pname})
                            continue
                        cands.append(Path(str(pr)) / pref[1])
                ok = any(c.exists() for c in cands)
                # 复核修复（实践是检验真理的唯一标准）：len/标点启发式把合法章节
                # 锚点误判为散文——H-0575/H-0757 实测为真实章节标题（位置引用）。
                # 改测真实属性：锚点能解析到目标文档标题即非散文；解析不到标题
                # 才判散文。非实例修复：惠及全部 doc 锚点，非逐条补丁。
                _doc = next((c for c in cands if c.exists()), None)
                if ok and anchor and (len(anchor) > 24 or any(
                        c in anchor for c in "—－，,；;。…")) \
                        and not _anchor_resolves_to_heading(
                            _read_first_existing(cands), anchor,
                            (_doc.parent.parent if _doc else root)):
                    prose.append({"id": e.get("id"), "landing": v,
                                  "why": "锚点位置是散文叙述（%r）" % anchor[:18]})
                    continue
            if not ok:
                unres.append({"id": e.get("id"), "landing": v,
                              "why": "落位不可解析（%s 后指向的对象不存在）" % head})
    return {"landed": landed, "by_kind": by_kind, "prose": prose,
            "unresolvable": unres, "not_applicable": na,
            "ok": not prose and not unres}


# provenance（出处）与 consumption（消费）是两个量，不得合成一个
RE_ROUND = re.compile(r"(?:^|[^A-Za-z])(R\d{2,3}|L\d|A\d)(?=[：:\s]|$)")


def provenance_selftest():
    """出处读者自证：守住「by_round 不入、docstring born_from 入」的边界。

    这条规则上一版漏读了 docstring 派生的 born_from（41 条误报无出处），
    自证把边界钉死，防后人「顺手把 by_round 也读进来」制造恒真出处。
    """
    checks, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        checks.append((bool(ok), msg))

    # by_round 是登记轮：即便存在也绝不能当出处（恒真 = 没有量）。
    rep(_docstring_born_from({"born_from": "R100", "by_round": "R100"}) == "",
        "无 docstring 标记的 born_from 不得当出处（防 by_round 冒充）")
    rep(_docstring_born_from({"born_from": "R100", "born_from_by": "manual"}) == "",
        "人工手填的 born_from 无出处凭证，不读")
    rep(_docstring_born_from({"born_from": "R156",
                              "born_from_by": "docstring:cognition_gate"}) == "R156",
        "docstring 派生的 born_from 必须读出")
    rep(_docstring_born_from({}) == "", "空条目不得产出出处")
    ok = all(c for c, _ in checks)
    return {"ok": ok, "n": n[0], "passed": sum(1 for c, _ in checks if c),
            "checks": checks}


def _docstring_born_from(entry):
    """判据函数 docstring 派生的 born_from——**出处**，不是登记轮。

    第一性：by_round 与 born_from 数值上都形如 R1xx，但物理意义相反——
      by_round  这条判据哪一轮被写进表（登记轮，恒有 ⇒ 拿它当出处恒真）
      born_from 这条判据因哪一轮的缺陷而存在（criteria_meta 从函数 docstring
                 派生，born_from_by = "docstring:<file>" ⇒ 它就是「为什么存在」）
    OI 拒读 by_round 是对的；但此前把 docstring 派生的 born_from 一并漏掉，
    是**读者缺口**（同一物理量在权威源里有，索引读者没去看），不是内容欠账。
    只认带 docstring 派生标记的 born_from：人手填、来源不明的 R 号不冒充出处。
    """
    e = entry if isinstance(entry, dict) else {}
    by = str(e.get("born_from_by") or "")
    if not by.startswith("docstring:"):
        return ""
    return str(e.get("born_from") or "").strip()


def _defect_declared(text, desc=""):
    """origin.defect 是否**真的说了一个缺陷**，而不是同义反复。

    第一版用缺陷词表（误/漏/坏…）判，实测把三条真声明拒了——它们的说法是
    「而没进判据」「而无动作」「未声明」，都不含词表里的字。**用词表猜语义必然
    漏判**（与 R239 RV10 第一版同型错误）。

    改用结构化比较：同义反复的形态是**复述判据目标**，即 defect 与 desc 互相
    包含（「因为需要检查 X」＝desc 的复制）。故只判两件事：够长（≥10 字，一句话
    说得清失效形态）＋ 不是 desc 的复制。语义对不对由人审——机器只挡显然的空话。
    """
    t = str(text or "").strip()
    if len(t) < 10:
        return False
    d = str(desc or "").strip()
    if d and (t in d or d in t):
        return False
    return True


def provenance(root):
    """判据的**出处**：它源于哪一轮的哪次缺陷。

    为什么不能拿 by_round 当出处：by_round 是**登记轮**（这条判据哪一轮被写进表），
    出处是它**为什么存在**。二者在数值上都形如 R1xx，混用则「所有判据都有出处」
    恒真——一个恒真的量等于没有量。故不读 by_round。

    为什么仍读 docstring 派生的 born_from：它与 desc/scope 里的 R 号是**同一
    物理量的两个源**（criteria_meta.py 明示），且由判据函数自身 docstring 派生，
    正是「为什么存在」。两源冲突时以 desc/scope 为先（避免双源漂移）；desc/scope
    没有 R 号时回退到 born_from。这是读者修复，不是把「无出处」改判为有。

    为什么 provenance 不能拿 members 代替：members 是 consumption（判据落到哪个
    机制族），provenance 是「谁生出了它」。consumption 防「沉淀无人执行」，
    provenance 防「凭空造判据」——两个方向缺一即漏，且不可互为替代。
    """
    root = Path(root)
    crit = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    have, none = [], []
    for n, v in crit.items():
        blob = " ".join(str(v.get(k) or "") for k in ("desc", "scope"))
        m = RE_ROUND.findall(blob)
        via = "desc/scope"
        if not m:
            bf = _docstring_born_from(v)
            if bf:
                m, via = [bf], "docstring:born_from"
        # R239：出处只有一个载体（docstring 的 R 号）时，引入轮次早于可追溯提交粒度
        # 的判据永远被判『无出处』——那不是它们没问题，是**载体只建了一个**。
        # 加第二载体 origin.defect：声明「它防什么缺陷」并明写轮次不可复算。
        # 防同义反复：defect 必须含具体缺陷词，写「因为需要判X」不算出处。
        if not m:
            og = v.get("origin")
            if isinstance(og, dict) and _defect_declared(
                    og.get("defect"), v.get("desc")):
                m, via = [str(og.get("round") or "unrecoverable")], "origin:defect"
        if m:
            have.append({"criterion": n, "origin": m[0],
                         "all": sorted(set(m)), "via": via})
        else:
            none.append(n)
    total = len(crit)
    return {"total": total, "with_origin": len(have),
            "rate": round(len(have) * 100.0 / total, 1) if total else 0.0,
            "no_origin": none,
            "rounds": have,
            "by_via": {s: sum(1 for r in have if r["via"] == s)
                       for s in sorted({r["via"] for r in have})},
            "ok": not none}


def render(root):
    """把 consumes 反向派生成判据索引字段（派生层，禁手填）。

    为什么派生而不手填：手填必然与链接表**双源**，双源必然漂移；
    MM-04 的处置是同一个——真相源一个，另一份由渲染产生。

    派生权边界（2026-12-24 修复）：「真相源一个」只指本渲染器自己派生的字段——
    仅当判据在落位表有链接、且 consumes_by 以 landing_link.render 开头时才覆写；
    无链接/异源（body:/人写）的 consumes 原样保留。对齐 criteria_meta.py repair()
    原则：「只清机器派生值，人写的一律不动——派生器没有资格判定人的判断错」。
    教训（2026-12-24 18:03 实测）：旧版无条件全量覆盖，把 38 条锚点型载体声明
    （state.json/*.md/mechanism_registry.json 等）压成 H- 挂载/空列 → 拓扑
    CONSUMES=0 → cognition_topology selftest S14 判红（门禁「自证退化」抓的真实回归）。
    """
    root = Path(root)
    idx = _load(root / IDX_REL, None)
    mp = _load(root / MAP_REL, None)
    if idx is None or mp is None:
        raise SystemExit("索引或链接表缺失，不能 render")
    cons = {}
    for l in mp.get("links") or []:
        cons.setdefault(l["criterion"], []).append(l["cog"])
    # R173：同一次 render 派生 method（判据→律）。**不能另写一个写入器**：
    # 判据索引的真相源只允许一个（WO 判据会把第二个写入者判为多写入器）。
    # 链路：判据 --links--> 条目 --family--> 族 --family-method-map--> 律。
    # 只出**候选**：method_by 标 derived，族未映射（如「名词」）时留空并写明原因，
    # 不拿「最像的那条律」顶上去（现象→机制是归因，猜出来的挂接比没有更坏）。
    fammap, fammap_status = {}, "absent"
    try:
        import method_index as _MI
        fammap = (_MI.load_family_map(root) or {}).get("map") or {}
        fammap_status = str((_MI.load_family_map(root) or {}).get("status") or "absent")
    except Exception:
        pass
    fam_of = {}
    try:
        import io as _io
        _q = json.loads((root / "references/harvest-queue.json").read_text(encoding="utf-8"))
        fam_of = {e.get("id"): str(e.get("family") or "").strip()
                  for e in (_q.get("entries") or [])}
    except (OSError, ValueError):
        pass
    n_method = 0
    for name, v in (idx.get("criteria") or {}).items():
        cogs = cons.get(name) or []
        votes = {}
        for c in cogs:
            f = fam_of.get(c) or ""
            if f in fammap and fammap[f]:
                votes[f] = votes.get(f, 0) + 1
        if votes:
            top = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            got_m = sorted(fammap[top]) if isinstance(fammap[top], (list, tuple)) else [fammap[top]]
            v["method"] = got_m
            v["method_by"] = "landing_link.render:R173:derived(family=%s)" % top
            v["method_candidates"] = sorted(fammap)
            n_method += 1
        elif cogs:
            v["method"] = []
            v["method_by"] = "landing_link.render:R173:unmapped(%s)" % (
                ",".join(sorted({fam_of.get(c) or "?" for c in cogs}))[:40])
    n = 0
    for name, v in (idx.get("criteria") or {}).items():
        # 仅当同时满足两条才覆写：①判据在落位表有链接（cons 有该判据）；
        # ②现 consumes_by 以 landing_link.render 开头（该字段由本渲染器派生）。
        # 无链接、或 consumes_by 为异源（body:/人写/author: 等）的判据一律不动——
        # 见 render docstring「派生权边界」。双物理量（消费载体 vs 认知挂载）
        # 不得被单一渲染器压平（trace_defect.py:300-307 同型警告）。
        if name not in cons:
            continue
        if not str(v.get("consumes_by") or "").startswith("landing_link.render"):
            continue
        got = sorted(cons[name])
        if v.get("consumes") != got:
            v["consumes"] = got
            v["consumes_by"] = "landing_link.render:R158"
            n += 1
    idx["landing_map"] = {"path": MAP_REL, "links": len(mp.get("links") or []),
                          "render_at": "R158",
                          "method_derived": n_method,
                          "family_map_status": fammap_status}
    _dump(root / IDX_REL, idx)
    return {"ok": True, "criteria_updated": n,
            "criteria_with_method": n_method,
            "family_map_status": fammap_status,
            "criteria_with_consumes": sum(1 for v in (idx.get("criteria") or {}).values()
                                          if v.get("consumes"))}


def link(root, cog, criterion, by="manual", note=""):
    root = Path(root)
    mp = _load(root / MAP_REL, {}) or {"version": 1, "links": [], "candidates": []}
    idx = _load(root / IDX_REL, {}) or {}
    if criterion not in (idx.get("criteria") or {}):
        raise SystemExit("判据不存在：%s" % criterion)
    for l in mp["links"]:
        if l["cog"] == cog and l["criterion"] == criterion:
            print("已存在")
            return
    mp["links"].append({"cog": cog, "criterion": criterion, "by": by, "src": "manual",
                        "note": note})
    _save_map(root, mp)
    print("已链接 %s → %s（跑 --render 派生 consumes）" % (cog, criterion))


def _origin(entry):
    """条目的**出处域**（`evidence.project`）。缺失即不可定域，不得当作待裁定。

    为什么单列：R152 才把 `evidence.project` 写进契约，存量条目（2026-11 那批）
    老 schema 只存 `file:line`，且 file 是相对路径——**项目名在生产时就被压掉了**，
    事后无法从 `.workbuddy/memory/2026-11-25.md` 反推它是哪个项目的日志。
    这类条目**不是"待人裁定"，是"无从裁定"**：给它一个 link 只能靠猜，
    而猜出来的链会让「判据化率」变成伪指标（分母本身不可定义）。
    故：它们单列 `needs_origin`，不进待裁定分母；生产层修复后新条目自然带域。
    """
    ev = entry.get("evidence") or {}
    return ev.get("project") or None


def group_of(root):
    """把候选按 **(族, 格)** 归并（R168）。裁定对象是**映射**，不是实例。

    实测：56 条候选只落在 6 个 (族,格) 组合上（判据形态/CRITERION-JUDGE 33 条、
    自证/CRITERION-COVER 8、作用域/CRITERION-COVER 6、口径/FACT-ALIGN 5、
    载体/CRITERION-REFER 3、名词/FACT-ALIGN 1）。若逐条裁定，就是同一决定做 56 遍，
    且第 2 遍起不再有判断，只有抄写——这与"判据按信息对象归类而非实例集"同构。
    """
    mp = _load(Path(root) / MAP_REL, {}) or {}
    g = {}
    for c in mp.get("candidates") or []:
        k = (c.get("family"), tuple(c.get("cell") or []))
        g.setdefault(k, {"n": 0, "cogs": [], "options": set(), "no_origin": []})
        g[k]["n"] += 1
        g[k]["cogs"].append(c.get("cog"))
        g[k]["options"] |= set(c.get("options") or [])
        if not c.get("origin"):
            g[k]["no_origin"].append(c.get("cog"))
    return {k: {"n": v["n"] - len(v["no_origin"]), "cogs": sorted(v["cogs"]),
                "options": sorted(v["options"]),
                "no_origin": sorted(v["no_origin"]),
                "n_all": v["n"]} for k, v in g.items()}


def link_group(root, family, cell, criterion, by="manual", note="", dry=False):
    """**一次裁定、批量落位**：给定 (族, 格) → 判据，把该组全部候选一次链接。

    裁定权不转移：仍是人给出 `(族,格) → 判据` 这一个决定；机器只负责把它应用
    到同组全部实例，并在 note 里记录依据。这样 56 条不再是 56 个决定，
    而是 6 个决定 + 6 次批量应用——**边际人力趋零**的形态。
    """
    root = Path(root)
    cell = list(cell)
    g = group_of(root)
    key = (family, tuple(cell))
    if key not in g:
        raise SystemExit("该 (族,格) 无候选：%s×%s（现有：%s）"
                         % (family, cell, sorted("%s×%s" % (k[0], list(k[1])) for k in g)))
    idx = _load(root / IDX_REL, {}) or {}
    if criterion not in (idx.get("criteria") or {}):
        raise SystemExit("判据不存在：%s" % criterion)
    if criterion not in g[key]["options"]:
        raise SystemExit("判据 %s 不在该组候选集内（%s）——落位须来自候选，"
                         "否则是绕过候选而是直接插链" % (criterion, g[key]["options"]))
    mp = _load(root / MAP_REL, {}) or {}
    todo = [c for c in mp.get("candidates") or []
            if (c.get("family"), tuple(c.get("cell") or [])) == key]
    if dry:
        return {"group": [family, cell], "criterion": criterion,
                "would_link": len(todo), "cogs": [c["cog"] for c in todo]}
    n = 0
    for c in todo:
        if not any(l["cog"] == c["cog"] and l["criterion"] == criterion
                   for l in mp.get("links") or []):
            mp.setdefault("links", []).append(
                {"cog": c["cog"], "criterion": criterion, "by": by, "src": "manual",
                 "note": note or "族→格裁定：%s×%s" % (family, cell)})
            n += 1
    done = {c["cog"] for c in todo}
    mp["candidates"] = [c for c in (mp.get("candidates") or [])
                        if c.get("cog") not in done]
    _save_map(root, mp)
    print("族→格裁定 %s×%s → %s：落位 %d 条（余候选 %d）"
          % (family, cell, criterion, n, len(mp["candidates"])))
    return {"group": [family, cell], "criterion": criterion, "linked": n,
            "candidates_left": len(mp["candidates"])}


_STOP = set("的了是在和与及或对中为把被从到按其这那些个所") 


def _bags(s):
    import re as _re
    s = _re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", (s or "").lower())
    return set(s[i:i + 2] for i in range(len(s) - 1))


def _overlap(a, b):
    """bigram 重叠数：文本与候选判据 desc 的语义邻近度（可复算，供 rejected 的依据）。"""
    return len(_bags(a) & _bags(b))


def reject(root, cog, family, why="", by="assistant", basis=None):
    """候选链接的**否决态**（R50）：裁定=否——有了否定态，候选才能归零。

    验收：候选链接「族→格→同格判据」是粗筛；多数与认知语义无关。原实现只有
    「link」与「一直待裁」两态 → 40 条候选永远挂着＝把裁定悬置。裁定有否，
    否决即从候选池剔除（可逆：从 rejected 删除即回到候选）。

    R51：rejected 必须带**可复算依据**（basis）+ 防滥用：若任一候选判据与认知文本
    的重叠超过阈值（max_overlap>=4），否决须写明 why 且 basis.max_overlap 可复算；
    依据由 _overlap 在写时算，并在 audit/审计时可复算（不一致=虚假依据）。
    """
    root = Path(root)
    mp = _load(root / MAP_REL, {}) or {"version": 1, "links": [], "candidates": []}
    idx = _load(root / IDX_REL, {}) or {}
    crit = idx.get("criteria") or {}
    cand = next((c for c in (mp.get("candidates") or [])
                 if c.get("cog") == cog and c.get("family") == family), None)
    opts = (cand or {}).get("options") or []
    text = ""
    try:
        q = _load(root / "references" / "harvest-queue.json", {}) or {}
        e2 = next((e for e in (q.get("entries") or []) if e.get("id") == cog), None)
        text = str((e2 or {}).get("text") or "")
    except Exception:
        text = ""
    ov = {o: _overlap(text, (crit.get(o) or {}).get("desc") or "") for o in opts}
    b = dict(basis or {})
    b.setdefault("options", opts)
    b.setdefault("option_overlap", ov)
    b.setdefault("max_overlap", max(ov.values()) if ov else 0)
    rej = mp.setdefault("rejected", [])
    rej = [x for x in rej if not (x.get("cog") == cog and x.get("family") == family)]
    rej.append({"cog": cog, "family": family, "why": why, "by": by,
                "basis": b, "verdict": "reject"})
    mp["rejected"] = rej
    _save_map(root, mp)
    print("已否决候选 %s × %s（剩余候选 %d，max_overlap=%s）"
          % (cog, family, len(mp.get("candidates") or []), b.get("max_overlap")))


def _save_map(root, mp):
    """`.landing-map.json` 的**唯一落盘入口**（R168）。

    为什么收敛：build / link / link_group 三个语义入口此前各自 `_dump`，
    于是同两个字段（links、candidates）被三条路径改写，WO 判"字段重叠＝双源必漂"。
    这不是判据过敏：谁最后写谁生效，`link_group` 一次批量落位可能覆盖
    `build` 刚算出的候选集。语义可分化（构建/单链/批量），**落盘不可分化**。

    R169：在**唯一落盘点**上加固一条不变量——**已裁定的候选不得留在候选池**。
    实测：56 条候选里有 16 条早在 links 里（H-0054 等 R160 就裁过），`link()`
    只追加链、不消解候选，于是「待裁定 56 条」这个数每轮都被重复计一遍：
    同一决定被反复请示，等于要求人记住"这条我裁过"，是把**记忆**当机制。
    候选本就是派生量（未链接 ∧ 有族 ∧ 有格），派生物不得与真值并存于同一文件
    而无对账——故在落盘点剔除，任何写入路径都不可能留下矛盾状态。
    """
    linked = {l.get("cog") for l in (mp.get("links") or [])}
    _rej = {(x.get("cog"), x.get("family")) for x in (mp.get("rejected") or [])}
    before = len(mp.get("candidates") or [])
    mp["candidates"] = [c for c in (mp.get("candidates") or [])
                        if c.get("cog") not in linked
                        and (c.get("cog"), c.get("family")) not in _rej]
    if before != len(mp["candidates"]):
        mp["pruned_stale"] = before - len(mp["candidates"])
    _dump(Path(root) / MAP_REL, mp)
    return mp


def _load_map(root):
    return _load(Path(root) / MAP_REL, {}) or {"version": 1, "links": [], "candidates": []}


def _cli():
    ap = argparse.ArgumentParser(description="落位链接表（id 锚点 + 双向对账）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--selftest", action="store_true", help="出处读者边界自证")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--link", nargs=2, metavar=("COG", "CRITERION"))
    ap.add_argument("--group", action="store_true", help="按 (族,格) 归并列出候选")
    ap.add_argument("--link-group", nargs=3, metavar=("FAMILY", "CELL", "CRITERION"),
                    help="一次裁定、批量落位（CELL 形如 ORDER-CONTAIN）")
    ap.add_argument("--reject", nargs=2, metavar=("COG", "FAMILY"),
                    help="否决候选链接（裁定=否，从候选池剔除；R50）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.selftest:
        r = provenance_selftest()
        print("出处读者自证 %d/%d %s" %
              (r["passed"], r["n"], "PASS" if r["ok"] else "FAIL"))
        for ok, msg in r["checks"]:
            print("  %s %s" % ("✓" if ok else "✗", msg))
        c = _anchor_cold_selftest()
        print("冷存链自证 %d/%d %s" %
              (c["passed"], c["n"], "PASS" if c["ok"] else "FAIL"))
        for ok, msg in c["checks"]:
            print("  %s %s" % ("✓" if ok else "✗", msg))
        s = _skill_anchor_selftest()
        print("skill 锚点自证 %d/%d %s" %
              (s["passed"], s["n"], "PASS" if s["ok"] else "FAIL"))
        for ok, msg in s["checks"]:
            print("  %s %s" % ("✓" if ok else "✗", msg))
        dp = _doc_peer_selftest()
        print("doc peer 解析自证 %d/%d %s" %
              (dp["passed"], dp["n"], "PASS" if dp["ok"] else "FAIL"))
        for ok, msg in dp["checks"]:
            print("  %s %s" % ("✓" if ok else "✗", msg))
        return 0 if (r["ok"] and c["ok"] and s["ok"] and dp["ok"]) else 1
    if a.build:
        print(json.dumps(build(a.root, dry=a.dry_run), ensure_ascii=False, indent=1))
    elif a.render:
        print(json.dumps(render(a.root), ensure_ascii=False, indent=1))
    elif a.group:
        g = group_of(a.root)
        # R217 非实例修复：`n` 是「有来源条数」(total - no_origin)，用它当候选总数
        # 会把最需要裁定的无来源条目减成 0——CLI 显示"候选 0 条"却列 5 组，自相矛盾，
        # 且恰好把来源缺口藏起来（用户第 1 条"查清来源"被这层显示口径挡住）。
        # 三量分开报：total（待裁定全集）/ 有来源 / 无来源，不以相减冒充报数。
        total = sum(v.get("n_all", v["n"]) for v in g.values())
        with_origin = sum(v["n"] for v in g.values())
        no_origin = sum(len(v.get("no_origin") or []) for v in g.values())
        print("候选 %d 条（有来源 %d / 无来源 %d），归并为 %d 个 (族,格) 组："
              % (total, with_origin, no_origin, len(g)))
        for k, v in sorted(g.items(), key=lambda kv: -kv[1].get("n_all", kv[1]["n"])):
            print("  %-10s %-18s %2d 条（无来源 %d）  候选判据 %d 个"
                  % (k[0], "-".join(k[1]), v.get("n_all", v["n"]),
                     len(v.get("no_origin") or []), len(v["options"])))
    elif a.link_group:
        print(json.dumps(link_group(a.root, a.link_group[0], a.link_group[1].split("-"),
                                    a.link_group[2], note=a.note, dry=a.dry_run),
                         ensure_ascii=False, indent=1))
    elif a.link:
        link(a.root, a.link[0], a.link[1], note=a.note)
    elif a.reject:
        reject(a.root, a.reject[0], a.reject[1], why=a.note)
    else:
        print(json.dumps(audit(a.root), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    _cli()
