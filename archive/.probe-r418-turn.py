# R418 turn 归属探针：在 c94f87b4 中定位 R418 指令/工作所在 turn。只读取证。
import sys, os, json, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import token_cost_audit as tca
import attention_telemetry as at

proj = r"C:\Users\small\.dsh\sessions\--D-pythonWorkSpace-software-engineering-cognition--"
p = os.path.join(proj, "session-c94f87b4-1700-40c6-ade6-b058724bf351", "session.v4.jsonl.zstd")
events = tca._parse(tca._read_lines(p))
turns = at.summarize_events(events)
print("turns=%d" % len(turns))
print("--- 每 turn 的 seq 区间/状态/时间 ---")
for t in turns:
    print("turn=%s seq[%s..%s] %s %s" % (t.get("turn"), t.get("start_seq"), t.get("last_event_seq"),
          t.get("status"), str(t.get("started_at"))[:19]))

# 关键词定位 R418 工作起点
kws = ["长期治理项", "行为范式", "非实例修复", "轮次记账", "G31"]
def ev_text(ev):
    try:
        return json.dumps(ev, ensure_ascii=False)
    except Exception:
        return ""
for kw in kws:
    seqs = [ev.get("seq") for ev in events if kw in ev_text(ev)]
    print("KW '%s' hits=%d first_seqs=%s" % (kw, len(seqs), seqs[:6]))

# 用 R418 指令的 epoch（记忆里 1797979365）反推时间，对照 turn 时间轴
for ep in (1797977799, 1797979365, 1797981399):
    print("epoch %d -> %s" % (ep, datetime.datetime.fromtimestamp(ep, datetime.timezone.utc).isoformat()))