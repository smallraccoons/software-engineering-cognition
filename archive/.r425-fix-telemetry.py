# -*- coding: utf-8 -*-
# R425 留置物：登记 R425 遥测映射＋归属取证（不入库）
import json, re
from pathlib import Path

p = Path("archive/.direction.json")
raw = p.read_text(encoding="utf-8")
m = re.search(r'\n( +)"', raw)
indent_str = m.group(1) if m else " "

d = json.loads(raw)
d.setdefault("telemetry_round_turns", {})["R425"] = [41, 42, 43]

note_add = (" R425=[41,42,43]（当前轮；上一轮 R424=turn37-40，turn40 于 ~12:59 结束，R424 与 R425 间无其他已登记轮；"
            "R425 取号事件 ts=2026-12-23T13:37:42 落在 turn43（13:28:21 起、in_progress）内，turn41-43 为上一轮之后的当前轮工作跨度，"
            "归属经轮次注册表＋取号事件取证非臆造；轮内多项不精确分摊，turn 边界属近似归因，如实留痕）。")
if "R425=" not in d.get("telemetry_note", ""):
    d["telemetry_note"] = d.get("telemetry_note", "") + note_add

p.write_text(json.dumps(d, ensure_ascii=False, indent=indent_str) + "\n", encoding="utf-8")
print("indent:", repr(indent_str))
print("R425:", d["telemetry_round_turns"]["R425"])
print("all rounds:", sorted(d["telemetry_round_turns"].keys()))
print("note tail:", d["telemetry_note"][-96:])