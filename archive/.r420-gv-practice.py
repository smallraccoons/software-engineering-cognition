# -*- coding: utf-8 -*-
"""R420 实践级印证：对 5 条有真实实践证据的 GV 承重条目重裁升等 mechanism→practice。

升等路径＝adjudicate 重裁（state 仍 verified）＋合并证据（机制级原证据＋R420 实践级
强化＋真实轮次产物引用）＋grade=practice。只升真有证据的，其余 16 条留 mechanism。
实践证据源：①specimens 负例回归床读数（archive/.specimens-state.json，当日 09:12 26/26）；
②R419 真实轮次产物（提交 814a229：门禁实抓 17 缺口、N-363 声明补正走 falsifier 纪律）。
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, "scripts")
import growth_verification as gv

ROOT = Path(".")

UPGRADES = [
    ("engineering_cybernetics_qian", "fault_tolerance",
     "机制级（R414 原裁定保留）：ACL selftest 8/8 PASS＋AL selftest 12/12 PASS，假 LOOP 注入／无回执／未对账全被抓出（fail-closed＋回执强制）。"
     "实践级（R420 印证强化）：①specimens 负例回归床在真实树上全量故障注入 26/26 全被抓出而非静默通过（R420 当日 09:12 读数，archive/.specimens-state.json，src_hash f14e7329）；"
     "②R419 真实轮次门禁未静默放行——EXIT=1 强制收敛，实抓 17 个真实派生视图陈旧缺口（提交 814a229）。fail-closed 在真实故障注入与真实轮次双重承压。"),

    ("software_architecture", "single_source_of_truth",
     "机制级（R414 原裁定保留）：verdict --selftest 16 断言 0 失败，RC=0。"
     "实践级（R420 印证强化）：R419 真实轮次门禁陈旧检查（源哈希比对）实抓 17 个真实『平行第二真值源』漂移（派生视图滞后于源：acl 源哈希 6f4bb41≠ec1c004、growth_loop/self_health 陈旧），并以 execute-all 拓扑强制收敛（提交 814a229）。单一真值源对账在真实轮次承压，非仅合成 selftest。"),

    ("retrieval_grounded_fca", "counterexample_required",
     "机制级（R413 原裁定保留）：cognitive_bootstrap --selftest 全 PASS，不可证伪负例／空修正块被拒，RC=0。"
     "实践级（R420 印证强化）：R419 真实轮次中，存量 N-363 条目被 validate 以缺 falsifier（ERROR 规则）／缺 reverse_target 点名，申报补正强制补齐 FCA 四要素（ledger_append 追加式，archive/governance/growth-ledger.md）。证伪纪律在真实轮次抓住真实缺口并强制补正，非仅合成负例通过。"),

    ("conceptual_bootstrapping", "reprocessing",
     "机制级（R414 原裁定保留）：selftest 12/12（断链逆向优化注入被拒）＋--check errors=0＋新轮 M/N 95 条 reverse_target 声明 95／锚可达 95（100%）。"
     "实践级（R420 印证强化）：R419 真实轮次 N-363 申报补正的 reverse_target（scripts/growth_verification.py#build、archive/governance/r419-audit/_r419_absorption_practice.json）双锚 exists=True 通过可达对账——『用新认知回看旧实践』在真实轮次有可达锚。"),

    ("conceptual_bootstrapping", "cache_and_reuse",
     "机制级（R414 原裁定保留）：selftest 12/12（假复用被拒）＋--check errors=0＋新轮 M/N 95 条 borrowed_from 假引用 0。"
     "实践级（R420 印证强化）：R419 真实轮次 N-363 申报补正的 borrowed_from（check_cognitive_bootstrap、R413、R418）通过权威源存在对账（真实轮次、真实引用，archive/governance/growth-ledger.md）；assembly_depth 逐轮可复算。复用链在真实轮次承压。"),
]

fails = []
for system, sub, ev in UPGRADES:
    ok, msg = gv.adjudicate(ROOT, system, sub, "verified", ev, "practice")
    print(("OK  " if ok else "FAIL"), system + "/" + sub, "->", msg)
    if not ok:
        fails.append(system + "/" + sub)

if fails:
    print("ABORT: 升等失败条目:", fails)
    raise SystemExit(1)

# 重建 GV 视图（grade_distribution 应现 practice=5）
d = gv.build(ROOT)
p = gv._eng(ROOT, gv.VIEW_REL)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
gd = d.get("grade_distribution") or {}
print("GV 视图重建完成; grade_distribution:", "/".join("%s=%d" % (g, gd.get(g, 0)) for g in gv.GRADES))
print("bearing_total=%d verified=%d" % (d.get("bearing_total", 0), d.get("coverage", {}).get("verified", 0)))