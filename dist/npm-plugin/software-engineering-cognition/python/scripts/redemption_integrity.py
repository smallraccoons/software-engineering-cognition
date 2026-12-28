"""redemption_integrity · 兑现完整性判据（R40）

第一性问题（不是补某 155 条实例）：
  pending-rule: 是对「建律/提级」的**承诺**，币种 = rule:/sample:。
  把它兑换成 doc:/skill:（只是落位）是**币种错配**——欠的是提级，还的是落位。
  waive 理由引用的裁定号必须在权威裁定源存在且格式正确；把轮次号 R174
  当裁定号写进 waive，是**裁定外推**（原文从未授权条目豁免）。
  同一 doc 锚点被 N 条语义各异的认知共用，是**批量套锚点**（语义承载失效）。

可复刻的排查机制（用户 R40 三问的机械化）：
  顿悟 = 量纲分离 + 双源对账 + 语义承载。三条判据都做成纯函数 + 判别力用例，
  未来任何执行器再做「批量套锚点 / 假兑现 / 裁定外推」都会被 fail-closed 抓住。

判据返回 (errors, warnings, rows)，与 cognition_gate 其它 check 同构。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENG = HERE.parent

try:
    import paths as _P
except ImportError:  # pragma: no cover
    _P = None

PENDING = "pending-rule:"
WAIVE = "waive:"
RULING_ID_RE = re.compile(r"\bRUL-\d+\b")          # 权威裁定号格式
# 不能用 \b：中文属 \w，「R174裁定」的 R174 后紧跟中文时 \b 不成立会漏匹配。
# 改为负向前瞻：左侧非字母数字、右侧非数字即可（中文边界允许）。
ROUND_AS_RULING_RE = re.compile(r"(?<![A-Za-z0-9])R\d{2,4}(?!\d)")  # 轮次号被冒充裁定号
ANCHOR_BULK_THRESHOLD = 6                          # 同一锚点 >6 条机器落位 → 批量套锚点


def _anchor_of(val):
    """取落位值的规范锚点（去 @期限，保留 doc 路径#节）。"""
    s = str(val).split("@", 1)[0]
    return s.strip()


def _load_ruling_ids():
    """权威裁定号集合：rulings.json 的 id + 键。"""
    p = (_P.get("archive/.rulings.json") if _P else None) or ENG / "archive" / ".rulings.json"
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    r = d.get("rulings") if isinstance(d, dict) else d
    out = set()
    if isinstance(r, dict):
        out |= {str(k) for k in r}
        for v in r.values():
            if isinstance(v, dict) and v.get("id"):
                out.add(str(v["id"]))
    elif isinstance(r, list):
        for v in r:
            if isinstance(v, dict) and v.get("id"):
                out.add(str(v["id"]))
    return out


def _currency(entry, before=None):
    """承诺币种 vs 兑付币种。返回问题串或 None。

    自足判据（不依赖外部备份）：`machine:rule_redemption` 执行器的契约是
    把 pending-rule（建律承诺）兑现成 rule:/sample:（提级）或 waive:（豁免）。
    任何该执行器产出、status=landed、却只有 doc:/skill: 落位而无 rule:/sample:
    的条目，都是背离契约的币种错配——欠的是提级，还的是落位。
    before 仅用于让诊断信息带出「原承诺」，不参与判定。
    """
    land = entry.get("landing")
    vals = land if isinstance(land, list) else ([land] if land else [])
    vals = [v for v in vals if v]
    if not vals:
        return None
    # 本轮机器兑现的条目才判（存量人工落位不在此判据射程）
    if entry.get("landing_by") != "machine:rule_redemption":
        return None
    if entry.get("status") != "landed":
        return None
    has_promote = any(str(v).startswith("rule:") or str(v).startswith("sample:") for v in vals)
    has_locate = any(str(v).startswith("doc:") or str(v).startswith("skill:") for v in vals)
    if not (has_locate and not has_promote):
        return None
    promise = ""
    if before:
        bl = before.get("landing")
        bvals = bl if isinstance(bl, list) else ([bl] if bl else [])
        for v in bvals:
            if v and str(v).startswith(PENDING):
                promise = str(v)
                break
    return ("币种错配：%s承诺建律%s却兑付为落位(%s)——欠提级还落位"
            % (entry.get("id"), ("(%s)" % promise) if promise else "",
               ",".join(str(v)[:40] for v in vals)))


def _ruling_citation(entry, ruling_ids=None):
    """waive 理由的裁定引用必须权威存在且格式正确。"""
    if entry.get("status") != "waived":
        return None
    land = entry.get("landing")
    vals = land if isinstance(land, list) else ([land] if land else [])
    for v in vals:
        s = str(v)
        if not s.startswith(WAIVE):
            continue
        ids = ROUND_AS_RULING_RE.findall(s)          # R174
        proper = RULING_ID_RE.findall(s)            # RUL-003
        for rid in ids:
            if rid in ruling_ids:
                continue  # 真存在于权威源（罕见但允许）
            return ("裁定外推：waive 引用 %s 作豁免依据，但权威裁定源无此号"
                    "（裁定号格式为 RUL-\\d+，轮次号不能当裁定号）" % rid)
        for rid in proper:
            if rid not in (ruling_ids or set()):
                return "裁定虚构：waive 引用裁定号 %s 不在权威源" % rid
    return None


def _anchor_bulk(entries):
    """同一锚点被 >阈值 条机器落位共用 → 批量套锚点。返回 [(anchor, n, ids)]。"""
    by_anchor = defaultdict(list)
    for e in entries:
        if e.get("landing_by") != "machine:rule_redemption":
            continue
        land = e.get("landing")
        vals = land if isinstance(land, list) else ([land] if land else [])
        for v in vals:
            s = str(v)
            if s.startswith("doc:") or s.startswith("skill:"):
                by_anchor[_anchor_of(s)].append(e.get("id"))
    out = []
    for anchor, ids in by_anchor.items():
        if len(ids) > ANCHOR_BULK_THRESHOLD:
            out.append((anchor, len(ids), ids))
    return out


CULTIVATION_BY = "machine:law_cultivation"
CULTIVATION_BULK_WARN = 8   # 同一律回填 >8 条即强制复核（防新形式批量套章）
BULK_REVIEW_RELS = [
    "archive/governance/cultivation-bulk-review-R44.json",
    "archive/governance/cultivation-bulk-review-R43.json",
]
BULK_REVIEW_REL = BULK_REVIEW_RELS[0]  # 兼容旧引用；执行器遍历全部


def _reviewed_bulk(rid, ids):
    """A7 执行器：哨兵报疑点后，须有可核的逐条复核记录才能降级为观测。

    集合哈希绑定复核当时的完整 id 集；增删任一条即失效并恢复 WARN，
    不能用旧复核给新条目发假证。
    """
    digest = hashlib.sha256(",".join(sorted(ids)).encode("utf-8")).hexdigest()
    for rel in BULK_REVIEW_RELS:
        p = (_P.get(rel) if _P else None) or ENG / rel
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for rv in data.get("reviews", []):
            if rv.get("rule") == rid and rv.get("ids_sha256") == digest:
                return rv
    return None


def _load_rules():
    p = (_P.get("archive/.rules.json") if _P else None) or ENG / "archive" / ".rules.json"
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {r.get("id"): r for r in (d.get("rules") or [])}


def _cultivation(entries, rules=None):
    """养律完整性（R41）：防 rule 空壳 / 伪造证据 / 批量回填。

    三判据：
      C1 rule 载体在场：landing=rule:<id> 且 landing_by=machine:law_cultivation
         的条目，id 须在 .rules.json 存在（空壳律即造假）。
      C2 证据可复算：evidence.law_cultivation.hits 须全部真出现在该条 text，
         且命中数≥2（与 law_cultivation._assign 的 min_hits 同口径）。
      C3 批量哨兵：同一 rule id 养律回填数 >阈值 → WARN 强制复核。
    返回 (errors, warnings, rows)。
    """
    errors, warnings, rows = [], [], []
    rules = rules if rules is not None else _load_rules()
    by_rule = defaultdict(list)
    for e in entries:
        if e.get("landing_by") != CULTIVATION_BY:
            continue
        L = e.get("landing")
        vals = L if isinstance(L, list) else ([L] if L else [])
        rid = ""
        for v in vals:
            s = str(v)
            if s.startswith("rule:"):
                rid = s.split(":", 1)[1]
                break
        if not rid:
            errors.append("养律完整性·币种[%s] landing_by=cultivation 却无 rule: 落位" % e.get("id"))
            rows.append({"id": e.get("id"), "kind": "cult_currency", "detail": "无rule落位"})
            continue
        if rid not in rules:
            errors.append("养律完整性·空壳律[%s] rule:%s 不在 .rules.json" % (e.get("id"), rid))
            rows.append({"id": e.get("id"), "kind": "cult_shell", "detail": rid})
        ev = (e.get("evidence") or {}).get("law_cultivation") or {}
        hits = ev.get("hits") or []
        by_rule[rid].append({"id": e.get("id"), "hits": set(str(h).lower() for h in hits),
                             "margin": ev.get("margin")})
        text = str(e.get("text") or "")
        if ev.get("rule") != rid:
            errors.append("养律完整性·证据错配[%s] evidence.rule=%s ≠ landing=%s"
                          % (e.get("id"), ev.get("rule"), rid))
            rows.append({"id": e.get("id"), "kind": "cult_evidence", "detail": "rule不一致"})
        bad_hits = [h for h in hits if str(h).lower() not in text.lower()]
        if len(hits) < 2 or bad_hits:
            errors.append("养律完整性·伪证据[%s] hits=%s（真命中不足2或词不在文本，伪词=%s）"
                          % (e.get("id"), hits, bad_hits))
            rows.append({"id": e.get("id"), "kind": "cult_hits", "detail": str(hits)})
    for rid, recs in by_rule.items():
        n = len(recs)
        if n <= CULTIVATION_BULK_WARN:
            continue
        # R42 精化：数量只是疑点，同质性才是判据。第39轮"套章"=同一锚点套异质认知；
        # 真母规则多实例=同一组强特征词反复命中且 margin≥1（如 M1 对齐/物理量）。
        # 同质→记观测不报 WARN；异质→强制复核（原行为）。
        core = set.intersection(*[r["hits"] for r in recs]) if recs else set()
        margins = [r.get("margin") for r in recs]
        homogeneous = bool(core) and all(m is not None and m >= 1 for m in margins)
        ids = [r["id"] for r in recs]
        if homogeneous:
            rows.append({"id": rid, "kind": "cult_bulk_homogeneous", "n": n,
                         "core": sorted(core), "ids": ids,
                         "note": "同一组强特征词命中且margin≥1，属母规则多实例覆盖，非套章"})
        else:
            review = _reviewed_bulk(rid, ids)
            if review:
                rows.append({"id": rid, "kind": "cult_bulk_reviewed", "n": n, "ids": ids,
                             "core": sorted(core), "finding": review.get("finding", ""),
                             "note": "已逐条复核并绑定集合哈希，降级为观测；集合变化即恢复WARN"})
            else:
                warnings.append(
                    "养律完整性·批量哨兵：rule:%s 回填 %d 条 >%d，且证据异质/缺margin，"
                    "须复核是否批量套章：%s" % (rid, n, CULTIVATION_BULK_WARN, ",".join(ids[:8])))
                rows.append({"id": rid, "kind": "cult_bulk", "n": n, "ids": ids,
                             "core": sorted(core)})
    return errors, warnings, rows


def check_redemption(root=None, entries=None, before_entries=None):
    """gate 同构入口：返回 (errors, warnings, matrix_rows, detail_rows)。

    R46 契约修复（矩阵行与证据明细行分列返回）：此前 rows 混装异 schema 证据
    明细（kind∈currency/ruling/bulk_anchor/cult_*，缺 item/level/doc/guard/note），
    gate 主流程直接 extend 进覆盖矩阵，导致 print_matrix KeyError:'item' 崩溃、
    JSON matrix 被污染、specimens.py 按 item 建索引时坍缩为 None 键。现在：
    - matrix_rows：5 字段 schema {item,level,doc,guard,note}，仅一行体检位汇总；
    - detail_rows：原证据明细（可复算证据，走 gate 的 evidence 出口，不再冒充矩阵行）。
    缺陷量＝「异 schema 行混入矩阵」这一契约违例，不是「矩阵行数多少」。
    """
    errors, warnings, matrix_rows, detail_rows = [], [], [], []
    if entries is None:
        # SS 作用域＋fresh（R492 sim4 教训）：harvest-queue 是 state（项目流水），
        # 只认 state 根；**缺省不得回落引擎内置副本**——那是作者的历史队列，
        # 拷给新用户＝把作者的 71 条处置当他的数据判（sim4 实测 71 假红）。
        # state 缺＝「尚未生成」≠缺陷：按空队列计并记 fresh 观察项；
        # ENG 回落仅在 _P 未配置（旧形态）时生效。
        qp = None
        if _P:
            try:
                cand = _P.get("references/harvest-queue.json")
                if cand and Path(cand).exists():
                    qp = Path(cand)
            except Exception:
                qp = None
            if qp is None:
                entries = []
                warnings.append("兑现完整性：harvest-queue 尚未生成（按空队列计；"
                                "fresh 观察项，写首条即消失）")
                qp = None
        if qp is None and not _P:
            cand = ENG / "references" / "harvest-queue.json"
            qp = cand if cand.exists() else None
        if qp is not None:
            entries = json.loads(Path(qp).read_text(encoding="utf-8")).get("entries", [])
    before = {}
    if before_entries:
        before = {e.get("id"): e for e in before_entries}

    ruling_ids = _load_ruling_ids()
    for e in entries:
        cur = _currency(e, before.get(e.get("id")))
        if cur:
            errors.append("兑现完整性·币种[%s] %s" % (e.get("id"), cur))
            detail_rows.append({"id": e.get("id"), "kind": "currency", "detail": cur})
        ref = _ruling_citation(e, ruling_ids)
        if ref:
            errors.append("兑现完整性·裁定[%s] %s" % (e.get("id"), ref))
            detail_rows.append({"id": e.get("id"), "kind": "ruling", "detail": ref})

    bulk = _anchor_bulk(entries)
    for anchor, n, ids in bulk:
        errors.append("兑现完整性·批量锚点：锚点 %s 被 %d 条机器落位共用（阈值 %d）：%s"
                      % (anchor, n, ANCHOR_BULK_THRESHOLD, ",".join(ids[:8])))
        detail_rows.append({"id": anchor, "kind": "bulk_anchor", "n": n, "ids": ids})

    # R41 养律完整性：空壳律 / 伪证据 / 批量回填
    c_err, c_warn, c_rows = _cultivation(entries)
    errors.extend(c_err)
    warnings.extend(c_warn)
    detail_rows.extend(c_rows)

    if not detail_rows:
        detail_rows.append({"id": "-", "kind": "clean", "detail": "无假兑现/裁定外推/批量套锚点"})
    matrix_rows.append({
        "item": "RI", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "币种错配/裁定外推/批量套锚点/养律完整性（空壳律·伪证据·批量哨兵）→EXIT=1",
        "note": "证据明细 %d 条（走 evidence 出口，不入矩阵）" % len(detail_rows)})
    return errors, warnings, matrix_rows, detail_rows


def selftest(verbose=True):
    """判别力用例：必须抓出三类坏样本，且不误报合法样本。"""
    fails, n = [], [0]

    def rep(ok, name, note=""):
        n[0] += 1
        if verbose:
            print("  %s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
        if not ok:
            fails.append(name)

    # 坏例1：承诺建律却兑付 doc:
    bad1 = {"id": "X1", "status": "landed", "landing": "doc:a.md#M1",
            "landing_by": "machine:rule_redemption"}
    before1 = {"id": "X1", "landing": "pending-rule:fam:判据形态@2027-06-30"}
    rep(bool(_currency(bad1, before1)), "币种错配须判红",
        str(_currency(bad1, before1))[:60])

    # 好例1：承诺建律且兑付 rule: —— 合法
    good1 = {"id": "X2", "status": "landed", "landing": "rule:R-RULE-01",
             "landing_by": "machine:rule_redemption"}
    before2 = {"id": "X2", "landing": "pending-rule:C29@2027-06-30"}
    rep(_currency(good1, before2) is None, "rule兑付不误报")

    # 坏例2：waive 引用轮次号 R174 当裁定号
    bad2 = {"id": "X3", "status": "waived",
            "landing": "waive:R174裁定unmapped不造律@2027-06-30"}
    rep(bool(_ruling_citation(bad2, {"RUL-003"})), "裁定外推须判红",
        str(_ruling_citation(bad2, {"RUL-003"}))[:60])

    # 好例2：waive 不引用裁定号（存量合法形态）
    good2 = {"id": "X4", "status": "waived",
             "landing": "waive:实测数字是观测值不作判据@2027-03-01"}
    rep(_ruling_citation(good2, set()) is None, "合法waive不误报")

    # 坏例3：同一锚点被 >6 条机器落位共用
    bulk = [{"id": "B%d" % i, "landing": "doc:a.md#M1",
             "landing_by": "machine:rule_redemption"} for i in range(8)]
    rep(len(_anchor_bulk(bulk)) == 1, "批量套锚点须判红",
        str(_anchor_bulk(bulk))[:60])

    # 好例3：存量人工落位（无 landing_by）不进批量判据
    natural = [{"id": "N%d" % i, "landing": "doc:a.md#M1"} for i in range(8)]
    rep(_anchor_bulk(natural) == [], "存量落位不误报")

    # R41 养律判据（C1空壳律/C2伪证据/C3批量哨兵）
    rules = {"R-RULE-10": {"id": "R-RULE-10"}}
    def cult_e(eid, rid, text, hits, rule=None):
        return {"id": eid, "status": "landed", "landing": "rule:" + rid,
                "landing_by": CULTIVATION_BY, "text": text,
                "evidence": {"law_cultivation": {"rule": rule or rid, "hits": hits}}}
    # 好例4：真养律（律在场+证据真命中2词）放行
    ok4 = [cult_e("C-ok", "R-RULE-10", "判据量与缺陷量量纲对齐错配", ["判据量", "量纲"])]
    e4, w4, _ = _cultivation(ok4, rules)
    rep(not e4 and not w4, "真养律放行", str(e4))
    # 坏例4：空壳律（rule 不在真源）须判红
    bad4 = [cult_e("C-shell", "R-RULE-99", "判据量与缺陷量对齐", ["判据量", "量纲"])]
    e5, _, _ = _cultivation(bad4, rules)
    rep(bool(e5) and "空壳律" in e5[0], "空壳律须判红", str(e5[:1]))
    # 坏例5：伪证据（hits 词不在 text / 命中<2）须判红
    bad5 = [cult_e("C-fake", "R-RULE-10", "无关叙述", ["判据量", "量纲"])]
    e6, _, _ = _cultivation(bad5, rules)
    rep(bool(e6), "伪证据须判红", str(e6[:1]))
    # 坏例6：批量回填 >阈值 须 WARN
    bulk6 = [cult_e("C%d" % i, "R-RULE-10", "判据量与缺陷量量纲对齐", ["判据量", "量纲"])
             for i in range(CULTIVATION_BULK_WARN + 1)]
    _, w7, _ = _cultivation(bulk6, rules)
    rep(any("批量哨兵" in x for x in w7), "批量回填须WARN", str(w7[:1]))
    # R43：异质批量复核执行器（A7 补执行器）——有集合哈希绑定的复核记录
    # 才降级为观测；撤销记录即恢复 WARN。用注入函数隔离真实账本。
    saved_review = _reviewed_bulk
    try:
        globals()["_reviewed_bulk"] = lambda rid, ids: (
            {"finding": "selftest"} if rid == "R-RULE-10" else None)
        _, wa, ra = _cultivation(bulk6, rules)
        rep(not any("批量哨兵" in x for x in wa)
            and any(x.get("kind") == "cult_bulk_reviewed" for x in ra),
            "复核记录使异质批量降级观测", str(wa[:1]))
        globals()["_reviewed_bulk"] = lambda rid, ids: None
        _, wb, rb = _cultivation(bulk6, rules)
        rep(any("批量哨兵" in x for x in wb)
            and any(x.get("kind") == "cult_bulk" for x in rb),
            "无复核记录哨兵恢复判红", str(wb[:1]))
    finally:
        globals()["_reviewed_bulk"] = saved_review
    # 好例5(R42)：>阈值但证据同质(margin≥1、同一组核心词)=母规则多实例，不报WARN
    def cult_e_m(eid, hits, margin):
        x = cult_e(eid, "R-RULE-10", "判据量与缺陷量量纲对齐错配", hits)
        x["evidence"]["law_cultivation"]["margin"] = margin
        return x
    homo = [cult_e_m("H%d" % i, ["判据量", "量纲"], 1)
            for i in range(CULTIVATION_BULK_WARN + 1)]
    _, w8, r8 = _cultivation(homo, rules)
    rep(not any("批量哨兵" in x for x in w8)
        and any(x.get("kind") == "cult_bulk_homogeneous" for x in r8),
        "同质多实例不误报套章", str(w8[:1]))

    if verbose:
        print("结论：%s（%d 条断言，失败 %d：%s）"
              % ("PASS" if not fails else "FAIL", n[0], len(fails),
                 ",".join(fails) or "-"))
    return 0 if not fails else 1


def main(argv=None):
    argv = argv or sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    if "--audit" in argv:
        errs, warns, matrix, detail = check_redemption()
        print(json.dumps({"errors": errs, "warnings": warns,
                          "matrix": matrix, "rows": detail},
                         ensure_ascii=False, indent=1))
        return 1 if errs else 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
