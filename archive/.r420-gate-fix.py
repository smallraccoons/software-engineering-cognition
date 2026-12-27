# -*- coding: utf-8 -*-
"""R420 门禁缺口修复：①telemetry 登记 R420 turn 映射；②carrier 登记 growth:N-364 生命周期。
均为 R420 变更（新台账载体 N-364＋新轮次 R420）引入的登记义务，门禁 fail-closed 实抓。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts")

# ① telemetry：R419=[30]，本会话已 33 turns，R420 占 31/32/33（33 为当前 in-progress turn）
dp = Path("archive/.direction.json")
d = json.loads(dp.read_text(encoding="utf-8"))
m = d.setdefault("telemetry_round_turns", {})
m["R420"] = [31, 32, 33]
dp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("telemetry: telemetry_round_turns['R420'] =", m["R420"])

# ② carrier：登记 growth:N-364 生命周期（review_at 取未来轮 R428，避免引入 review_due WARN）
import carrier_lifecycle as CL
ev = CL.register(Path("."), "growth:N-364", owner="assistant", review_at="R428",
                 note="R420 实践级印证轮：N-364 台账载体生命周期登记")
print("carrier: registered", ev.get("object"), "review_at", ev.get("review_at"), "owner", ev.get("owner"))