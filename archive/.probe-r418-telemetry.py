# R418 遥测断层探针：只读取证，不写任何状态。判定 c94f87b4 与 453fc21a 的 turn 连续性。
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import token_cost_audit as tca
import attention_telemetry as at

proj = r"C:\Users\small\.dsh\sessions\--D-pythonWorkSpace-software-engineering-cognition--"
files = {
    "c94f87b4(current)": os.path.join(proj, "session-c94f87b4-1700-40c6-ade6-b058724bf351", "session.v4.jsonl.zstd"),
    "453fc21a(pinned)": os.path.join(proj, "session-453fc21a-3077-4125-ab65-a0f657bf4bbb", "session.v4.jsonl.zstd"),
}
for name, p in files.items():
    try:
        events = tca._parse(tca._read_lines(p))
        turns = at.summarize_events(events)
        tnums = [t.get("turn") for t in turns]
        print("== %s ==" % name)
        print("   exists=%s events=%d turns=%d" % (os.path.exists(p), len(events), len(turns)))
        print("   turn_min=%s turn_max=%s" % (min(tnums) if tnums else None, max(tnums) if tnums else None))
        for t in turns[-6:]:
            print("     turn=%s status=%s start=%s" % (t.get("turn"), t.get("status"), str(t.get("started_at"))[:19]))
        # 最早事件时间，用于判断两会话是否时间重叠/续接
        first_ev = events[0] if events else {}
        print("   first_event seq=%s time=%s type=%s" % (first_ev.get("seq"), str(first_ev.get("time"))[:19], first_ev.get("type")))
    except Exception as e:
        print("== %s == ERR %s" % (name, str(e)[:160]))