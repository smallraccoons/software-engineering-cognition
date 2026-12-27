# -*- coding: utf-8 -*-
# R425 留置物：经 ledger_append 正门写入 M-279 元骨架条目（不入库）
import sys, io, json
sys.path.insert(0, "scripts")
import ledger_append as LA

t = io.open("archive/.r425-meta-skeleton-entry.txt", encoding="utf-8").read()
ok, rec = LA.append(str(LA.DEFAULT_ROOT), "growth-ledger.md", t, "9c5e254f")
print("WRITE:", "OK" if ok else "REJECT")
print(json.dumps(rec, ensure_ascii=False, default=str))
sys.exit(0 if ok else 2)