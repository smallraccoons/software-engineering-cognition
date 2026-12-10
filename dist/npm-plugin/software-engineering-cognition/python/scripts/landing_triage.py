#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""落位的结构化定性：四合法位 + 可机检性（自动化的前提）。

问题定义（先定义，再解决）
------------------------
R155 建 LC 判据时说「落位判据化率 0%」，R156 复查仍是断的：
470 条 harvest 条目里 412 条 `landing=null`；58 条已落位中
`skill:` 45 / `doc:` 7 / `rule:` **5** / `waive:` 2。

只骂「判据化率低」是错的——因为**分母从来没定义过**：
  · 用全集 470 做分母 → 率 1%，永远红，告警被当噪声忽略；
  · 用已落位 58 做分母 → 率 8.6%，但 skill:/doc: 本就是散文沉淀，
    它们不该被要求判据化（R154 四合法位：机制/配置/样本/台账）。
缺的不是判据，是**「这条认知属于哪个位、本能否机检」这个字段**。

四合法位的判定依据（可机判，不靠逐条人填）
  mechanism  对任意对象成立的不变量 → 必须落 `rule:`（进判据）
  config     阈值/参数/开关 → 可注入，须回报依据，不强制进判据
  sample     具体项目/轮次/一次的观测 → 只自证，不被引用
  ledger     历史留痕/签收/台账 → append-only
  undecidable 特征不足 → 须留理由，不计入分母（不得当通过）

判据量声明：本模块给的是**位**与**置信**，不判认知对错；机判必错一部分，
故每条都记 `locus_by`（machine / manual / backfill），人工可覆盖且覆盖即留痕。
"""
import json
import re
from pathlib import Path

QUEUE_REL = "references/harvest-queue.json"
LOCI = ("mechanism", "config", "sample", "ledger", "undecidable")

# 信号词按「句式」而非「词表实例」组织：实例集永远追不上新形态，
# 母规则是——机制位讲「对所有 x 成立」，样本位讲「这一次 x 如此」。
MECH = [
    (r"不得|禁止|一律|绝不|永不", 3),
    (r"凡是|凡\s|任意|任何|所有|每条|每一|统一|通用|机制", 3),
    (r"须|必须|应当|应\b", 1),
    (r"不变量|判据量|物理量|对齐|正交|完备|闭包|全集", 3),
    (r"若.*则|一旦.*就|总是", 2),
]
CONF = [
    (r"阈值|上限|下限|百分比|%|字节|\d+\s*(B|KB|MB|条|次|轮)", 3),
    (r"设为|改为|调为|配为|默认|policy|配置层|defaults", 2),
]
SAMPLE = [
    (r"本轮|这次|该项目|本项目|实测|当日|今天|当场", 3),
    (r"v\d\.\d|R\d{2,}|H-\d{3,}|20\d\d-\d\d-\d\d", 2),
    (r"素材/|references/|scripts/|\.md|\.json|\.py", 2),
]
LEDGER = [
    (r"签收|留痕|台账|append|历史|已退役|已归档|记录在案", 3),
    (r"基准|baseline|快照|回滚", 2),
]


def _score(text, table):
    s = 0
    for pat, w in table:
        if re.search(pat, text):
            s += w
    return s


def classify(entry):
    """返回 {locus, conf, why}。置信＝最高分/总分；全 0 或并列 → undecidable。"""
    t = " ".join(str(entry.get(k) or "") for k in ("text", "family", "form"))
    sc = {"mechanism": _score(t, MECH), "config": _score(t, CONF),
          "sample": _score(t, SAMPLE), "ledger": _score(t, LEDGER)}
    top = max(sc.values())
    if top <= 0:
        return {"locus": "undecidable", "conf": 0.0,
                "why": "无任何位特征（既无普适量词、也无实例/配置/台账线索）"}
    wins = [k for k, v in sc.items() if v == top]
    if len(wins) > 1:
        return {"locus": "undecidable", "conf": 0.0,
                "why": "位特征并列 %s（不得靠猜，须人工定）" % wins}
    tot = sum(sc.values()) or 1
    return {"locus": wins[0], "conf": round(top / tot, 2),
            "why": "分项 %s，最高=%s(%d)" % (sc, wins[0], top)}


def falsifiable(locus):
    """该位是否**本可机检** → 决定它进不进「判据化率」分母。"""
    return {"mechanism": True, "config": True, "sample": False,
            "ledger": False, "undecidable": None}[locus]


def _load(root):
    p = Path(root) / QUEUE_REL
    try:
        return json.loads(p.read_text(encoding="utf-8")), None
    except (OSError, ValueError) as exc:
        return None, str(exc)


def triage(root, dry=True, only_missing=True):
    """给条目定 locus/falsifiable；only_missing=True 时只补没有 locus 的。"""
    d, err = _load(root)
    if err:
        return {"ok": False, "why": "harvest-queue 不可读：%s" % err}
    ents = d.get("entries") or []
    out, changed = {"mechanism": 0, "config": 0, "sample": 0,
                    "ledger": 0, "undecidable": 0}, 0
    low = []
    for e in ents:
        if only_missing and e.get("locus") in LOCI:
            out[e["locus"]] += 1
            continue
        r = classify(e)
        out[r["locus"]] += 1
        if r["locus"] == "undecidable" or r["conf"] < 0.5:
            low.append({"id": e.get("id"), "locus": r["locus"],
                        "conf": r["conf"], "why": r["why"]})
        if not dry:
            e["locus"] = r["locus"]
            e["falsifiable"] = falsifiable(r["locus"])
            e["locus_by"] = "machine:R156"
            e["locus_why"] = r["why"]
            changed += 1
    if not dry:
        (Path(root) / QUEUE_REL).write_text(
            json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "changed": changed, "counts": out,
            "n": len(ents), "low_conf": low[:12], "low_conf_n": len(low)}


def set_locus(root, ids, locus, why, by="manual:R158"):
    """人裁定入口：显式把条目定到某一位。

    为什么必须有：locus 是**判断**（机判必错一部分），而此前人裁定没有载体入口，
    只能直接改 harvest-queue.json——那正是「派生层手改」，与 MM-04 冲突。
    给入口＝把裁定变成留痕动作（locus_by=manual），并保留理由供复核。
    """
    if locus not in LOCI:
        return {"ok": False, "why": "位不在取值域：%s（不得自定一位）" % locus}
    d, err = _load(root)
    if err:
        return {"ok": False, "why": err}
    want, hit = set(ids), []
    for e in d.get("entries") or []:
        if e.get("id") in want:
            e["locus"] = locus
            e["falsifiable"] = falsifiable(locus)
            e["locus_by"] = by
            e["locus_why"] = why or "人工裁定（未写理由＝不可复核）"
            hit.append(e["id"])
    miss = sorted(want - set(hit))
    (Path(root) / QUEUE_REL).write_text(
        json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": bool(hit), "set": hit, "missing": miss, "locus": locus}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--set", help="人工裁定：逗号分隔的条目 id")
    ap.add_argument("--locus", help="机制/配置/样本/台账/不可判")
    ap.add_argument("--why", default="")
    a = ap.parse_args()
    if a.set:
        print(json.dumps(set_locus(a.root, [x.strip() for x in a.set.split(",")],
                                   a.locus or "", a.why), ensure_ascii=False, indent=1))
        raise SystemExit(0)
    r = triage(a.root, dry=not a.apply)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:1800])
