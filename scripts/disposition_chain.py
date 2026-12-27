# -*- coding: utf-8 -*-
"""存量处置链判据（R466·把 R-132→M-225 处置方法论链落实成真被消费的机制）。

母规则溯源（上下求索·非新造）：
  R-132（R178）：凡"修写入点"的改动，必须同时给一条存量搬运路径，搬运源须是原裁定表（不猜）。
  M-224（R319）：处置闭环＝缺口定位到权威源×SOP六步×元SOP四步×反向优化落点真对账；WARN挂起≠处置。
  M-225（R320）：复发处置闭环＝…×保障出口(EXIT=1判据或在册disposition)×元SOP改接口；
                **只扫描/只报数/只waive挂账均不闭环**。
  N-291（R306）：收据三要素 root_cause / fix_reference / evidence，一号一收据。
  M-165/C-227（R258）：假闭环检测——承诺与兑付同币种、依据权威、落点真承载；数字下降须与提级同币种。

本判据锚定的活体缺陷（R466 实测·非假想）：
  budget_governor 每轮把 references 观测为 observed_level=EXCEEDED，却把 actions 标成
  {kind:compress, target:manual, bytes:0, reason:regular-round-capacity-observation}、
  migrate_bytes=0——「观测到越线」却「零处置」。于是 references 从 R424 的 405063 B 一路裸涨到
  R466 的 522559 B（越硬线 500000），42 轮无一次成功轮转。这就是 M-225 所说的
  「只报数/只waive挂账不闭环」＝假闭环：感知环在转，处置环断。

检测口径（机械可判·不靠记忆）：
  对 .budget-ledger.jsonl 每条治理记录，凡某段 observed_level=EXCEEDED（或 level=EXCEEDED），
  该条却无任何真实处置字节（migrate_bytes/reclaim_bytes 均 0 且 actions 无字节>0 的非观测动作）
  ⇒ 记一次「观测越线而无处置」假闭环。按段聚合：持续假闭环＝越线被反复看见却反复不处置。

四出口（M-225·处置须落其一，观测/报数/waive 不算）：
  absorb 吸收 / migrate 搬运 / receipt 收据 / abandon 放弃。
  真实处置的机械代理＝migrate_bytes>0 或 reclaim_bytes>0 或 actions 含 bytes>0 的非观测动作。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# 四出口（M-225）。处置须落其一；纯观测/报数/waive挂账不在其列。
EXITS = ("absorb", "migrate", "receipt", "abandon")

# 观测型动作标记：reason 含其一且 bytes==0 ⇒ 只看不治（waive挂账/纯观测），不构成处置出口。
_OBSERVE_MARKERS = ("observation", "observe", "regular-round", "manual")

_LEDGER_REL = "scripts/.budget-ledger.jsonl"


def _load_ledger(root="."):
    """读治理台账（append-only jsonl）。容错：坏行跳过，不造假。"""
    p = Path(root) / _LEDGER_REL
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _segments_over(entry):
    """返回该条治理记录中越线的段名列表（observed_level 或 level == EXCEEDED）。"""
    over = []
    before = entry.get("before") or {}
    if not isinstance(before, dict):
        return over
    for seg, info in before.items():
        if not isinstance(info, dict):
            continue
        if info.get("observed_level") == "EXCEEDED" or info.get("level") == "EXCEEDED":
            over.append(seg)
    return over


def _real_disposition(entry):
    """机械代理：该条是否对越线段采取了真实处置（有处置字节，或非观测动作有字节）。

    真实处置 ⇒ 返回 True。只观测/只报数/waive挂账（字节全 0）⇒ False（假闭环）。
    """
    mig = entry.get("migrate_bytes") or 0
    rec = entry.get("reclaim_bytes") or 0
    try:
        if int(mig) > 0 or int(rec) > 0:
            return True
    except (TypeError, ValueError):
        pass
    for a in entry.get("actions") or []:
        if not isinstance(a, dict):
            continue
        reason = str(a.get("reason", ""))
        if any(m in reason for m in _OBSERVE_MARKERS):
            continue
        try:
            if int(a.get("bytes") or 0) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def check_dispositions(root=".", entries=None):
    """检测假闭环：越线被观测却无真实处置的记录。

    返回 [{round, segment, observed_level, migrate_bytes, reclaim_bytes}]。
    entries 可注入（selftest/外部对账用）；缺省从 root 读台账。
    """
    if entries is None:
        entries = _load_ledger(root)
    violations = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        rnd = e.get("round")
        real = _real_disposition(e)
        before = e.get("before") or {}
        for seg in _segments_over(e):
            if real:
                continue
            info = before.get(seg) if isinstance(before, dict) else {}
            violations.append({
                "round": rnd,
                "segment": seg,
                "observed_level": (info or {}).get("observed_level"),
                "migrate_bytes": e.get("migrate_bytes") or 0,
                "reclaim_bytes": e.get("reclaim_bytes") or 0,
            })
    return violations


def summarize(violations):
    """按段聚合：哪一段在多少轮被观测越线却反复无处置（持续假闭环）。"""
    agg = {}
    for v in violations:
        seg = v["segment"]
        d = agg.setdefault(seg, {"rounds": 0, "first": v["round"], "last": v["round"]})
        d["rounds"] += 1
        if v["round"] is not None:
            if d["first"] is None or v["round"] < d["first"]:
                d["first"] = v["round"]
            if d["last"] is None or v["round"] > d["last"]:
                d["last"] = v["round"]
    return agg


def selftest(verbose=True):
    """判别力自证：假闭环要抓住，真处置/未越线/观测但未越线不能误报。"""
    _ok = 0
    _fail = 0

    def case(name, got, want):
        nonlocal _ok, _fail
        if got == want:
            _ok += 1
            if verbose:
                print("  PASS", name)
        else:
            _fail += 1
            if verbose:
                print("  FAIL", name, "got", got, "want", want)

    # 案1·假闭环活体：references 观测 EXCEEDED 却 manual/0B（R466 实测形态）→ 必须抓。
    fake = {
        "round": 424,
        "before": {"references": {"observed_level": "EXCEEDED", "level": "OBSERVE"}},
        "actions": [{"kind": "compress", "target": "manual", "bytes": 0,
                     "reason": "regular-round-capacity-observation"}],
        "migrate_bytes": 0, "reclaim_bytes": 0,
    }
    v = check_dispositions(entries=[fake])
    case("假闭环(观测越线·0B)被检出", len(v), 1)
    case("假闭环段名=references", v[0]["segment"] if v else None, "references")

    # 案2·真实处置：越线但有搬运字节 → 不算假闭环。
    real = {
        "round": 466,
        "before": {"references": {"observed_level": "EXCEEDED", "level": "OBSERVE"}},
        "actions": [{"kind": "migrate", "target": "cold", "bytes": 39785, "reason": "rotate"}],
        "migrate_bytes": 39785, "reclaim_bytes": 0,
    }
    case("真处置(搬运字节>0)不误报", len(check_dispositions(entries=[real])), 0)

    # 案3·未越线：段 OK → 不报。
    okc = {
        "round": 466,
        "before": {"skill": {"observed_level": "OK", "level": "OK"}},
        "actions": [], "migrate_bytes": 0, "reclaim_bytes": 0,
    }
    case("未越线不报", len(check_dispositions(entries=[okc])), 0)

    # 案4·判别负例：观测动作但段未越线 → 不报（防把常态观测当缺陷）。
    obs_no_over = {
        "round": 466,
        "before": {"skill": {"observed_level": "OK", "level": "OK"}},
        "actions": [{"kind": "compress", "target": "manual", "bytes": 0,
                     "reason": "regular-round-capacity-observation"}],
        "migrate_bytes": 0, "reclaim_bytes": 0,
    }
    case("观测但未越线不误报", len(check_dispositions(entries=[obs_no_over])), 0)

    # 案5·聚合：同段多轮假闭环 → rounds 累加。
    multi = [dict(fake, round=r) for r in (424, 425, 426)]
    agg = summarize(check_dispositions(entries=multi))
    case("聚合·references 3轮假闭环", agg.get("references", {}).get("rounds"), 3)

    # 案6·四出口常量自洽（M-225）。
    case("四出口含 absorb/migrate/receipt/abandon",
         set(EXITS), {"absorb", "migrate", "receipt", "abandon"})

    if verbose:
        print("disposition_chain selftest: %d PASS / %d FAIL" % (_ok, _fail))
    return _fail == 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return 0 if selftest() else 1
    root = "."
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 < len(argv):
            root = argv[i + 1]
    v = check_dispositions(root)
    agg = summarize(v)
    print("存量处置链假闭环检测（M-225 只报数不闭环）")
    print("=" * 60)
    if not v:
        print("无假闭环：越线段均有真实处置字节，或无越线。")
        return 0
    print("假闭环记录 %d 条，按段聚合：" % len(v))
    for seg, d in sorted(agg.items(), key=lambda kv: -kv[1]["rounds"]):
        print("  - %-12s 观测越线无处置 %d 次（round %s..%s）"
              % (seg, d["rounds"], d["first"], d["last"]))
    print("\n处置出口须落四者之一：%s（观测/报数/waive挂账不闭环·R-132 修写入点须给存量搬运路径）"
          % "/".join(EXITS))
    return 2  # 有假闭环 → 非零（判红信号，供消费点读取）


if __name__ == "__main__":
    sys.exit(main())