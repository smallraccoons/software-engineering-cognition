# -*- coding: utf-8 -*-
"""R420 台账登记：N-364（实践级印证首次实践消费＋协议切换 Apache-2.0）。
经 ledger_append.append 写入口（LayerOps 鉴权＋号码外键＋自动补 ## R 标题）。
token 取自 R420 round claim（archive/.claims/round-420.claim.json）。
"""
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import ledger_append as LA

TEXT = """**N-364（R420·实践级印证首次实践消费与协议切换 Apache-2.0）** 用户指令「①推进实践级印证——理论强就在实践中印证认知和理论；②检查版本发布情况（npm/github）与插件介绍优化，注意项目协议」。①实践级印证推进（F3 实践信号回流首次真实落地）：R419 诊断 GV 21 条 verified 全为机制级（G2 实践测量分支 0 次被用、L5 锚点全代码复用引用），实践验证过度声称。本轮对 5 条有真实实践证据的 GV 承重条目重裁升等 practice（adjudicate verified→verified＋grade=practice，合并证据保留机制级原裁定）：fault_tolerance、single_source_of_truth、counterexample_required、reprocessing、cache_and_reuse；grade_distribution mechanism=21→mechanism=16/practice=5/external=0。只升真有证据者（specimens 负例回归床当日读数 26/26＋R419 真实轮次产物：门禁实抓 17 个派生视图陈旧缺口、N-363 声明补正走 falsifier 纪律），余 16 条留 mechanism（反通胀）。实践证据源协议固化：specimens --run 读数＋真实轮次门禁收据＝合法 practice 级证据源，每轮真实任务后可登记。②版本发布核查：npm @coco_water/dsh-plugin 已发布至 0.2.1（落后 R419 一个提交周期，是否 bump 0.2.2＋publish 属外向动作待用户裁定）；GitHub 公开仓（smallraccoons/software-engineering-cognition）零 Releases、tag 仅到 v0.2.0；私有目录 game/招投标/bid-tech-proposal 均未被 git 跟踪、npm 包私存/运行态零泄漏复验通过。③协议切换（用户裁定，自下一版本生效）：MIT→Apache-2.0——LICENSE 全文＋NOTICE＋package.json license 字段＋README 协议段四处同步；历史版本 0.2.0/0.2.1 保持 MIT（已发布版本不可追溯改）。④README 介绍优化：修正陈旧事实（latest=0.2.0→0.2.1、「当前硬缺」段改写为当前状态：repository 字段/remote 已具）＋新增协议段。证据级E2

- borrowed_from: N-363, R419
- falsifier: 若 5 条升等后视图 grade_distribution 仍为 mechanism=21/practice=0、或任一升等条目证据缺真实实践证据源（specimens 读数/R419 门禁收据）、或余 16 条被一并升 practice 冒充实践验证，则「实践级印证推进」被证伪；若协议四处（LICENSE/NOTICE/package.json/README）不一致或历史版本被误改 Apache-2.0，则「协议切换」被证伪。
- reverse_target: scripts/growth_verification.py#build, archive/governance/growth-verification.json, LICENSE, NOTICE
- reflow_to: 下一轮候选——①npm 是否 bump 0.2.2 并发布（Apache-2.0 首版）待用户裁定；②GitHub 是否补 tag v0.2.1/0.2.2＋Release 待用户裁定；③余 16 条 mechanism 级条目继续累积实践证据（每轮真实任务门禁收据可登记为实践证据）。
"""

ok, rec = LA.append(Path("."), "growth-ledger.md", TEXT, "f4b4f3d1")
print("ledger_append:", "OK" if ok else "REJECTED")
print("rec:", rec)