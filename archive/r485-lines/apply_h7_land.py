# -*- coding: utf-8 -*-
"""R485 H7 收敛·受控落地脚本（用户裁定：apply 37 = 39  LAND 扣 H-0038/H-0132）。

机制：harvest.apply_landing（落位唯一写入实现 R183·append-dedupe·幂等）→ harvest._save。
绕过 run() 的重扫日志＋全套检查，只落批准清单。git 即 undo；幂等可重跑。
自校验门：先单条写盘＋重载验证，通过才批量；批量后再重载逐条验证。
"""
import json
import io
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
import harvest  # noqa: E402

QPATH = harvest.QUEUE
assert QPATH.endswith(os.path.join('references', 'harvest-queue.json')), 'wrong queue: %s' % QPATH
assert os.path.exists(QPATH), 'queue missing: %s' % QPATH
print('QUEUE =', QPATH)

with io.open('archive/r485-lines/dryrun-h7-landing.json', encoding='utf-8') as f:
    dry = json.load(f)

land = dry['land']
EXCLUDE = {'H-0038', 'H-0132'}  # 用户裁定：H-0038 扣下待 A11 转正；H-0132 并条入 H-0131
to_apply = [e for e in land if e['id'] not in EXCLUDE]
print('land=%d to_apply=%d excluded=%s' % (len(land), len(to_apply), sorted(EXCLUDE)))
assert len(to_apply) == 37, 'expected 37 to_apply, got %d' % len(to_apply)

# 校验所有 proposed_landing 形式合法（rule:/doc:/skill:/gate:/sample:/waive:）
VALID = ('rule:', 'doc:', 'skill:', 'gate:', 'sample:', 'waive:')
for e in to_apply:
    pl = e['proposed_landing']
    assert pl.startswith(VALID), 'bad landing form: %s -> %s' % (e['id'], pl)
print('all proposed_landing forms valid')


def _lv(e):
    v = e.get('landing')
    return v if isinstance(v, list) else ([v] if v else [])


def entry(q, eid):
    return {x['id']: x for x in q['entries']}[eid]


q = harvest._load()

# ── Phase 1：单条写盘测试 ──
t = to_apply[0]
landed, added = harvest.apply_landing(q, t['id'], t['proposed_landing'])
harvest._save(q)
q = harvest._load()  # 从磁盘重载，验真写盘
e = entry(q, t['id'])
print('TEST %s -> %s | landed=%s added=%d | status=%s landing=%s' % (
    t['id'], t['proposed_landing'], landed, added, e.get('status'), e.get('landing')))
assert e.get('status') == 'landed', 'TEST fail: status != landed'
assert t['proposed_landing'] in _lv(e), 'TEST fail: landing not added'
print('TEST OK -> proceed batch')

# ── Phase 2：批量（幂等；H-0014 已落，重落为 no-op）──
q = harvest._load()
total_added = 0
for e2 in to_apply:
    _landed, a = harvest.apply_landing(q, e2['id'], e2['proposed_landing'])
    total_added += a
harvest._save(q)

# ── Phase 3：重载逐条验证 ──
q = harvest._load()
ok, bad = 0, []
for e2 in to_apply:
    x = entry(q, e2['id'])
    if x.get('status') == 'landed' and e2['proposed_landing'] in _lv(x):
        ok += 1
    else:
        bad.append((e2['id'], x.get('status'), x.get('landing')))
print('VERIFY ok=%d/%d bad=%d added_this_run=%d' % (ok, len(to_apply), len(bad), total_added))
for b in bad[:12]:
    print('  BAD:', b)

# ── 确认扣下两条未被误落 ──
for hid in sorted(EXCLUDE):
    x = entry(q, hid)
    print('HELD %s status=%s landing=%s' % (hid, x.get('status'), x.get('landing')))
print('DONE' if (ok == len(to_apply) and not bad) else 'CHECK-FAILED')