import io, sys, json
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
p = Path("archive/.direction.json")
raw = p.read_text(encoding="utf-8")
i = raw.find('"telemetry_round_turns"')
j = raw.find('telemetry_round_turns_archive')
print("REGION REPR:")
print(repr(raw[i:j]))
print("CRLF:", raw.count("\r\n"), "LF:", raw.count("\n"))
# Detect indent: second line's leading spaces
lines = raw.split("\n")
print("line2 repr:", repr(lines[1][:20]))