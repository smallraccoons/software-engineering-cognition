"""law_cultivation · 养律执行器（R41）

第一性问题（不是补某 165 条实例）：
  H1=158 ⊂ H7=165 全是 pending-rule（承诺建律）。第39轮把 155 条批量套到泛化
  doc 锚点造假兑现，第40轮回退到诚实起点。用户 R41 指出：回退后停在"人判边界"
  是抗拒未知，要用收束把未知具象化。

  真正缺的机制：插件有落位、有兑现执行器、有真律（R-RULE-01..03），但没有
  **把已提炼好的律登记成 rule 载体、再把同源认知回填** 的"养律"能力。
  references/28-通用认知律.md 里 A1/A2/A3/A6/A7/M-05 已完整提炼（抽象定义+
  作用域+可判否谓词+反例+失效条件）却没进 .rules.json、没被认知回填。

非实例修复（三条防线，缺一即不做）：
  1. law 不自己编：逐条固化在 .law-cultivation-map.json 并记 source_anchor，
     执行时校验源文档确实含该律标题+law 首句——law 与源脱钩即拒（fail-closed）。
  2. impl 不虚报：委托 registry.add_rule 的既有校验（impl 须在 criteria-index
     存在或是 scripts/*.py#fn）——空壳律进不来。
  3. 回填不猜：认知文本须命中该律 keywords 且**唯一命中**才回填；命中 0 或多个
     一律保留 pending 并计 skip，逐条记命中词可复算。禁止第39轮按族批量套锚点。

R43 升级：词表命中降级为 fallback，主判据改为结构化认知对齐（J=<S,O,R,V>＋
算子＋带出处别名＋负例否决＋强度择胜，见 semantic_alignment.py）。签名与源文档/
机制出处脱钩即整批 fail-closed；语义证据落在 evidence.semantic_alignment 可复算。

守恒：promoted 上升量 == 真回填量；每条回填 rule id 可解析(cogledger.resolve=OK)；
不改 status 字段造假(landing 从 pending-rule 换成 rule:，status open→landed 是
兑现的自然结果，但必须附着同源证据，空证据即拒)。幂等；支持 --dry-run。

判据三件套：代理跳数=1(keyword命中→rule锚点)；基线频率=H7=165；失效条件=
律源文档被删/law改写、impl被退役、关键词表失真、批量命中同一律。

用法：
  python scripts/law_cultivation.py --selftest        # 判别力自证
  python scripts/law_cultivation.py --dry-run --json P # 只报告不落盘
  python scripts/law_cultivation.py --apply --json P   # 正式登记律 + 回填
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENG = HERE.parent

try:
    import paths as _P
except ImportError:  # pragma: no cover
    _P = None

MAP_REL = "archive/.law-cultivation-map.json"
QUEUE_REL = "references/harvest-queue.json"
RULES_REL = "archive/.rules.json"
PENDING = "pending-rule:"


def _asset(rel):
    if _P:
        return Path(_P.get(rel))
    return ENG / rel


def _load_map():
    return json.loads(_asset(MAP_REL).read_text(encoding="utf-8"))


def _load_queue():
    return json.loads(_asset(QUEUE_REL).read_text(encoding="utf-8"))


def _law_source_ok(law):
    """law 与源文档对账：标题锚点 + law 首句须同时在源文档出现。"""
    src = _asset(law.get("source_doc", "references/28-通用认知律.md"))
    if not src.exists():
        return False, "源文档不存在：%s" % src
    text = src.read_text(encoding="utf-8")
    anchor = law.get("source_anchor") or ""
    if anchor and anchor not in text:
        return False, "源文档无标题锚点：%s" % anchor
    # 去 markdown 标记后对账首 12 字；避免 [:24] 截在 ** 中间造成假脱钩。
    clean_law = law.get("law", "").replace("**", "")
    clean_src = text.replace("**", "")
    first = clean_law[:12]
    if first and first not in clean_src:
        return False, "源文档无 law 首句：%s" % first
    return True, "law 与源对账通过"


def _impl_exists(impl):
    """impl 全部指向 criteria-index 真实判据或 scripts/*.py#fn（与 registry 同口径）。"""
    crit = json.loads(_asset("archive/.criteria-index.json").read_text(encoding="utf-8"))["criteria"]
    bad = []
    for x in impl or []:
        if x in crit:
            continue
        if ".py#" in x and (ENG / "scripts" / x.split("#")[0]).exists():
            continue
        bad.append(x)
    return (not bad), bad


def _hits(text, keywords):
    """逐条可复算归属：返回命中的关键词列表。"""
    t = str(text)
    return [k for k in keywords if k.lower() in t.lower()]


def _assign(entry, laws, min_hits=2):
    """返回 (law_id, hits, margin) 或 (None, reason)。按命中强度择胜，平局不归属。

    第39轮教训：单命中词(如「余」「实测」)属通用词，据此回填＝批量套章的变体。
    第42轮修正：原实现"任一歧义即跳过"产生假阴性——认知 H-0419 命中 M1
    「对齐+物理量」2词，却因同时提到「阈值」「fail-closed」各1词被判 ambiguous
    跳过。这与 xdomain R160「噪声命中挤掉正确项」同型。正解是按命中数择胜：
      ① 胜者须 ≥min_hits 个强特征词；
      ② 胜者命中数须严格大于次高（margin≥1），平局视为证据不足不回填；
    evidence（胜出的具体词 + margin）逐条可复算，防套章约束不放松。
    """
    hits = {L["id"]: _hits(entry.get("text"), L["keywords"]) for L in laws}
    ranked = sorted(((len(hs), lid, hs) for lid, hs in hits.items() if hs), reverse=True)
    if not ranked:
        return None, "no_hit", 0
    top_n, lid, hs = ranked[0]
    if top_n < min_hits:
        return None, "weak_hit", 0
    second_n = ranked[1][0] if len(ranked) > 1 else 0
    margin = top_n - second_n
    if margin < 1:  # 平局＝多律同强度命中，证据不足以择一
        return None, "ambiguous:" + ",".join(r[1] for r in ranked if r[0] == top_n), 0
    return lid, hs, margin


def _assign_semantic(entry, laws, sigs, mp, min_hits=2):
    """R43：结构化认知对齐优先，词表命中降级为 fallback（兼容无签名的律）。

    返回 (law_id, hits, margin, alignment_evidence | None) 或 (None, reason, 0, None)。
    语义不是「词像不像」，而是 J=<S,O,R,V> 三角色齐备＋算子一致＋负例否决＋
    强度择胜。证据逐词可复算，仍由 redemption_integrity 的 C1/C2/C3 守门。
    """
    try:
        import semantic_alignment as SA
    except ImportError:  # pragma: no cover
        SA = None
    if SA is not None and sigs:
        a = SA.align(entry.get("text"), sigs, mp, entry.get("id"))
        if a["ok"] and any(L["id"] == a["winner"] for L in laws):
            ev = dict(a["evidence"])
            ev["by"] = "machine:semantic_alignment"
            return a["winner"], ev["hits"], a["margin"], ev
        # R45：已有签名的律只认结构化 J 对齐；abstain 就保持 pending，
        # 不得回退关键词表绕开三角色/算子/负例闸门（H-0380 实测：仅两个 O 槽词
        # 就被旧词表回填）。fallback 仅留给尚未建签名的存量律。
        signed = {s.get("id") for s in sigs}
        laws = [L for L in laws if L["id"] not in signed]
        if not laws:
            return None, a.get("reason") or "no_strong_hit", 0, None
    lid, hits, margin = _assign(entry, laws, min_hits)
    if lid:
        return lid, hits, margin, None
    return None, hits, 0, None


def _is_pending(e):
    L = e.get("landing")
    vals = L if isinstance(L, list) else ([L] if L else [])
    return any(str(v).startswith(PENDING) for v in vals)


def _is_already_rule(e):
    L = e.get("landing")
    vals = L if isinstance(L, list) else ([L] if L else [])
    return any(str(v).startswith("rule:") for v in vals)


def _measure(queue, laws, mp=None):
    """纯计算：返回要登记的律(源对账+impl通过) + 回填计划 + skip 统计。

    R43：签名与源/机制出处脱钩即 fail-closed（一条都不回填）；
    合法签名下改用结构化对齐择胜，弱词命中仅作 fallback。
    """
    entries = queue.get("entries") or []
    actionable, law_rejects, skip = [], [], Counter()
    for L in laws:
        ok, why = _law_source_ok(L)
        if not ok:
            law_rejects.append({"id": L["id"], "why": why})
            continue
        iok, bad = _impl_exists(L.get("impl"))
        if not iok:
            law_rejects.append({"id": L["id"], "why": "impl 不存在：%s" % bad})
            continue
        actionable.append(L)

    # 认知签名 fail-closed：脱钩/无出处即拒绝整批回填，不许退回词表蒙混过关。
    try:
        import semantic_alignment as SA
        mp = mp or SA.load_map()
        sig_ok, sig_rejects = SA.validate_signatures(mp=mp)
    except (ImportError, OSError, ValueError) as exc:
        sig_ok, sig_rejects, SA = False, [{"id": "-", "why": "签名模块不可用：%s" % exc}], None
    if not sig_ok:
        law_rejects.extend(sig_rejects)
        return actionable, law_rejects, [], dict(skip)

    plan, skip = [], Counter()
    min_hits = _load_map().get("min_hits", 2)
    sigs = mp.get("signatures", [])
    for e in entries:
        if e.get("status") != "open" or not _is_pending(e) or _is_already_rule(e):
            skip["not_pending"] += 1
            continue
        lid, hits, margin, alignment = _assign_semantic(e, actionable, sigs, mp, min_hits)
        if lid is None:
            skip[hits.split(":")[0] if isinstance(hits, str) and hits.startswith("ambiguous") else str(hits)] += 1
            continue
        plan.append({"id": e["id"], "rule": lid, "hits": hits, "margin": margin,
                     "alignment": alignment,
                     "from": str(e.get("landing"))[:60]})
    return actionable, law_rejects, plan, dict(skip)


def _register_laws(laws, apply):
    """委托 registry.add_rule 登记律（唯一写入口，不手改 .rules.json）。"""
    import registry as R
    out = []
    for L in laws:
        rid = L["id"]
        if apply:
            R.add_rule(str(_asset(RULES_REL).parent.parent), rid, L["name"],
                       L["law"], L["impl"],
                       note="law_cultivation:R41(src=%s)" % L["source_anchor"])
        out.append({"id": rid, "name": L["name"], "impl": L["impl"]})
    return out


def _apply_backfill(queue, laws, plan, apply):
    """把 pending-rule 换成 rule:<id>，挂可复算 evidence；status 随兑现转 landed。"""
    byid = {e["id"]: e for e in queue.get("entries") or []}
    laww = {L["id"]: L for L in laws}
    changed = []
    for p in plan:
        e = byid[p["id"]]
        if not apply:
            changed.append(p)
            continue
        L = laww[p["rule"]]
        ev = dict(e.get("evidence") or {})
        ev["law_cultivation"] = {
            "rule": p["rule"],
            "law_src": L["source_anchor"],
            "hits": p["hits"],
            # R42: margin 是"为何归这条律"的可复算依据（胜出词数−次高词数），
            # 养律完整性批量哨兵据此区分「同源强命中」与「批量套章」——必须落盘。
            "margin": p.get("margin"),
            "by": "machine:law_cultivation",
        }
        if p.get("alignment"):
            # R43：同源强结构证据（J 三角色 + 算子 + 出处别名），逐词可复算；
            # 与 R42 的 hits/margin 并存，不覆盖旧证据字段。
            ev["semantic_alignment"] = p["alignment"]
        e["evidence"] = ev
        e["landing"] = "rule:" + p["rule"]
        e["landing_by"] = "machine:law_cultivation"
        e["status"] = "landed"
        changed.append(p)
    return changed


def run(apply=False, json_path=None):
    laws = _load_map()["laws"]
    q = _load_queue()
    actionable, law_rejects, plan, skip = _measure(q, laws)
    if law_rejects:
        # law 源对账/impl 失败 = fail-closed，一条都不回填
        res = {"ok": False, "why": "law 载体不合规，拒绝回填", "law_rejects": law_rejects}
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 2
    registered = _register_laws(actionable, apply)
    changed = _apply_backfill(q, actionable, plan, apply)
    if apply:
        _asset(QUEUE_REL).write_text(
            json.dumps(q, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    res = {
        "ok": True, "apply": apply,
        "laws_registered": registered,
        "backfill_n": len(changed),
        "rule_distribution": dict(Counter(p["rule"] for p in changed)),
        "skip": skip,
        "samples": changed[:6],
    }
    if json_path:
        Path(json_path).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n",
                                   encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def selftest(verbose=True):
    """判别力用例：law脱钩/impl虚构/命中0/命中歧义/幂等/守恒。"""
    fails, n = [], [0]

    def rep(ok, name, note=""):
        n[0] += 1
        if verbose:
            print("  %s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
        if not ok:
            fails.append(name)

    L = {"id": "R-RULE-X", "source_anchor": "## A1 · 名单守卫律",
         "law": "任何以「枚举名单 / 白名单 / 硬编码清单」实现的守卫，其名单本身必须有独立守卫机制",
         "impl": ["check_promoted_principles"],
         "keywords": ["白名单", "名单", "全集"]}
    # 1. law 与源对账：真律通过
    ok, why = _law_source_ok(L)
    rep(ok, "真law源对账通过", why)
    # 2. law 脱钩（锚点错）须拒
    bad = dict(L, source_anchor="## 不存在的律")
    ok2, _ = _law_source_ok(bad)
    rep(not ok2, "law脱钩须拒")
    # 3. impl 虚构须拒
    iok, ibad = _impl_exists(["check_不存在_x"])
    rep(not iok, "impl虚构须拒", str(ibad))
    # 4. impl 真实通过
    rep(_impl_exists(["check_promoted_principles"])[0], "真impl通过")
    # 5. 命中 0 不回填
    rep(_assign({"text": "无关叙述"}, [L], 1)[0] is None, "命中0不回填")
    # 6a. 平局歧义不回填（两个律命中数相等）——防套章底线不放松
    L2 = dict(L, id="R-RULE-Y", keywords=["白名单", "名单"])
    rep(_assign({"text": "白名单名单守卫"}, [L, L2], 1)[0] is None, "平局歧义不回填")
    # 6b. R42 强度择胜：一律2词、另一律1词 → 判给2词者（margin≥1），消假阴性
    L3 = dict(L, id="R-RULE-Y", keywords=["白名单"])
    lid_w, hits_w, margin_w = _assign({"text": "白名单名单守卫全集"}, [L, L3], 2)
    rep(lid_w == "R-RULE-X" and margin_w >= 1, "强度择胜消假阴性", str((lid_w, margin_w)))
    # 7. 唯一命中回填正确 + 证据可复算
    lid, hits, margin = _assign({"text": "白名单名单必须守卫全集"}, [L], 2)
    rep(lid == "R-RULE-X" and "白名单" in hits, "唯一命中回填正确", str(hits))
    # 8. 幂等：已 rule: 的不再 pending
    e = {"status": "landed", "landing": "rule:R-RULE-01"}
    rep(not _is_pending(e) and _is_already_rule(e), "已rule幂等跳过")
    # 9. 守恒：回填量 == plan 量
    q = {"entries": [
        {"id": "p1", "status": "open", "landing": "pending-rule:fam:判据形态@2027-06-30",
         "text": "白名单名单必须有守卫全集"},
        {"id": "p2", "status": "open", "landing": "pending-rule:fam:未归类@2027-06-30",
         "text": "完全无关的排版细节"},
    ]}
    ac, lr, plan, sk = _measure(q, [L])
    ch = _apply_backfill(q, ac, plan, True)
    rep(len(ch) == len(plan) == 1 and q["entries"][0]["landing"] == "rule:R-RULE-X"
        and q["entries"][1]["landing"].startswith(PENDING),
        "守恒:回填=plan且只动命中条", "plan=%d ch=%d" % (len(plan), len(ch)))
    # 10. 证据可复算
    ev = q["entries"][0].get("evidence", {}).get("law_cultivation", {})
    rep(ev.get("rule") == "R-RULE-X" and ev.get("hits"), "证据带rule+hits可复算", str(ev))
    # 11. R43 结构化对齐：真认知用 J 三角色+机制别名命中，泛词仍 abstain
    try:
        import semantic_alignment as SA
        mp = SA.load_map()
        sigs = mp["signatures"]
        laws_real = _load_map()["laws"]
        r10 = next(L for L in laws_real if L["id"] == "R-RULE-10")
        e_good = {"id": "SELTEST-H0595", "text": "判据作用域反思：缺陷物理量可能是3+ bit，必须区分判据的物理量与缺陷量，错位即失效"}
        lid_s, hits_s, margin_s, al = _assign_semantic(e_good, [r10], sigs, mp, 2)
        rep(lid_s == "R-RULE-10" and bool(al) and margin_s >= 1 and
            set(al["roles"]) >= {"O", "R", "V"}, "R43强结构证据择胜",
            str((lid_s, margin_s, al and al.get("roles"))))
        e_weak = {"id": "SELTEST-WEAK", "text": "阈值设置得太低"}
        lid_w2, _, _, _ = _assign_semantic(e_weak, laws_real, sigs, mp, 2)
        rep(lid_w2 is None, "R43泛词单词仍abstain")
        # R45：已签名律不得回退词表——只命中两个关键词、J 槽不全的认知须 abstain
        r04 = next(L for L in laws_real if L["id"] == "R-RULE-04")
        e_wordonly = {"id": "SELFTEST-SIGNED-FALLBACK", "text": "白名单与名单守卫要核对"}
        lid_w3, why_w3, _, al3 = _assign_semantic(e_wordonly, [r04], sigs, mp, 2)
        rep(lid_w3 is None and al3 is None, "R45已签名律禁回退词表",
            str((lid_w3, why_w3)))
    except Exception as exc:  # pragma: no cover
        rep(False, "R43对齐自证异常", str(exc))

    if verbose:
        print("结论：%s（%d 条断言，失败 %d：%s）"
              % ("PASS" if not fails else "FAIL", n[0], len(fails), ",".join(fails) or "-"))
    return 0 if not fails else 1


def repair_evidence_margin(apply=False):
    """幂等补写既有养律回填的 evidence.margin（R42）。

    只对 landing_by=machine:law_cultivation 且 evidence.law_cultivation 有 hits
    但缺 margin 的条目，用当前 map 对该认知文本重算 margin（与 _assign 同逻辑）。
    不碰其它字段、不改落位——这是证据完整性修订，不是重新养律。
    """
    q = _load_queue()
    es = q.get("entries", [])
    mp = _load_map()
    laws = {L["id"]: L for L in mp["laws"]}
    fixed = 0
    for e in es:
        if e.get("landing_by") != "machine:law_cultivation":
            continue
        ev = (e.get("evidence") or {}).get("law_cultivation")
        if not ev or ev.get("margin") is not None:
            continue
        rid = ev.get("rule")
        L = laws.get(rid)
        if not L:
            continue
        # 重算：胜者命中词数 - 次高命中词数（复用与 _assign 相同的 _hits）
        scores = sorted((len(_hits(e.get("text"), x["keywords"])), lid)
                        for lid, x in laws.items())
        top = [s for s in scores if s[1] == rid]
        if not top or top[0][0] < 2:
            continue  # 无法复算则不动（诚实：不猜）
        margin = top[0][0] - max((s[0] for s in scores if s[1] != rid), default=0)
        ev["margin"] = margin
        fixed += 1
    if apply and fixed:
        _asset(QUEUE_REL).write_text(
            json.dumps(q, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return fixed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--repair-evidence", action="store_true",
                    help="幂等补写既有养律回填的 evidence.margin（需配合 --apply）")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.repair_evidence:
        n = repair_evidence_margin(apply=a.apply)
        print("evidence.margin 补写 %d 条%s" % (n, "" if a.apply else "（dry-run，未落盘）"))
        return 0
    if a.dry_run:
        return run(False, a.json)
    if a.apply:
        return run(True, a.json)
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
