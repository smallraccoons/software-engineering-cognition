# -*- coding: utf-8 -*-
"""R463 实例级回修：清除 28 条 writer 伪戳（derived_by→null）。

四件套（R462 grounded 修正四件套·mem_1798089407160）：
  ① 字节级保真 round-trip（dumps+\\n == raw·不保真即中止不写盘）
  ② 断言保护（逐条确认原值确为伪戳·不符即中止）
  ③ 写盘（同序列化器·LF·尾换行）
  ④ 重派格＋四点核验（外部：selftest 判别案／--check 0E0W／边级落轮／读数变化）

依据（四源勘尽·mem「溯源归因链断裂律」来时路）：
  - born_from：21/21 系 docstring:cognition_gate 解析噪声；台账「新增判据」硬证据仅 1/28
    （check_joint_reviews R254·且与 born_from R36 矛盾·未核条目语境）→ 不可用。
  - git：伪戳「criteria_sv.py:R151」首现即该文件最早 commit ca675d3（P0/R196），盖戳前
    真值从未入库 → 不可回修。
  - 台账硬证据：仅 1/28 且存疑 → 非批量源。
  - 判据其它字段：quantum_by＝量子测量轮（machine:R156）、universe＝声明轮（manual:R153），
    皆非出身 → 无接地 origin。
  真值不可恢复 → 宁报无不强归因：清除伪戳＝诚实「出身未登记」（derived_by→null）。
  源头已修（criteria_sv.py:278 R463 停写）·本脚本为一次性存量清理·伪戳再现有 derivation_audit 机检。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import paths as _P  # 引擎资产用 paths.eng（SS 作用域）
IDX = str(_P.eng("archive", ".criteria-index.json"))
WS = re.compile(r"(criteria_sv\.py|scope_check|trace_defect\.py)\s*:?\s*R\d+")

raw = io.open(IDX, encoding="utf-8", newline="").read()
idx = json.loads(raw)
crit = idx["criteria"]

# ① 字节级保真 round-trip（先测还原）
reser = json.dumps(idx, ensure_ascii=False, indent=1) + "\n"
if reser != raw:
    print("ABORT ①: round-trip 不保真（dumps+\\n != raw），拒绝写盘")
    print("   len(raw)=%d len(reser)=%d" % (len(raw), len(reser)))
    sys.exit(2)
print("① round-trip 字节级保真 OK (len=%d)" % len(raw))

stamped = [k for k, v in crit.items()
           if isinstance(v, dict) and WS.search(str(v.get("derived_by") or ""))]
print("   writer 伪戳判据: %d 条" % len(stamped))

# ② 断言保护（原值不符即中止）
for k in stamped:
    db = str(crit[k].get("derived_by") or "")
    if not WS.search(db):
        print("ABORT ②: 断言失败 %s derived_by=%r 非伪戳" % (k, db))
        sys.exit(3)
print("② 断言保护通过（%d 条原值均为伪戳）" % len(stamped))

# ③ 清除伪戳 → null（诚实「出身未登记」）＋写盘
for k in stamped:
    crit[k]["derived_by"] = None
out = json.dumps(idx, ensure_ascii=False, indent=1) + "\n"
io.open(IDX, "w", encoding="utf-8", newline="").write(out)
print("③ 已写盘：清除 %d 条伪戳（derived_by→null）·真值未恢复（四源不可恢复·宁报无）" % len(stamped))
print("   注：born_from 保留（docstring 噪声·另案·非本脚本职权）；check_joint_reviews R254 台账候选待核")
