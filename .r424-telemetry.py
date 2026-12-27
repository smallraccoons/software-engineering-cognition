# -*- coding: utf-8 -*-
"""R424 遥测登记：把 R424 轮次→turn 映射写入 archive/.direction.json 的 telemetry_round_turns。

归因依据（git 提交时间戳 × 会话 turn started_at 关联，turn 总数 40、当前 turn 40 in_progress）：
  R420 commit 10:30 落在 turn 33（09:57-10:40）——与既有 R420=[31,32,33] 一致；
  R421 commit 10:45 → turn 34（10:40-11:05）；
  R422 commit 11:11 → turn 35（11:05-11:21）；
  R423 commit 11:34 与 R424 元文字 commit（2cfa53b）11:38 同落 turn 37（11:30-11:59）；
  R424 GV 实践证据工作 → turn 38、39、40。
故 R424＝[37,38,39,40]（元文字提交＋GV 全程）。R421-R423 系从未取轮号的纯 git 标签轮，
不取轮号即无遥测登记义务，其 turn 保持未映射（与 R419/R420 之前历史轮同样处理）。
本脚本系留置物（.r424-*），不提交。
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

dp = Path("archive/.direction.json")
d = json.loads(dp.read_text(encoding="utf-8"))
m = d.setdefault("telemetry_round_turns", {})
m["R424"] = [37, 38, 39, 40]
dp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("telemetry: telemetry_round_turns['R424'] =", m["R424"])
print("all mapped rounds =", sorted(m.keys()))