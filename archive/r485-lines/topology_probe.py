# -*- coding: utf-8 -*-
"""R485续·absorption 拓扑探针（只读）：挖掘 dormant/landed_not_reused/absorbed
各位置的真实结构（anchor 形态·reflow 状态·复用 stage 分布），为「提吸收的真杠杆」取证。
不写盘·不改状态。"""
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
import absorption_engagement as ae

rep = ae.evaluate(os.getcwd())
rows = rep['rows']
print('total=%d  true_absorption_rate=%.1f%%  reference=%.1f%%' % (
    rep['total'], rep['true_absorption_rate'], rep.get('reference_absorption_rate', 0.0)))
print('positions=%s' % rep['positions'])
print('=' * 70)

by_pos = {}
for r in rows:
    by_pos.setdefault(r['position'], []).append(r)

ORDER = ['absorbed', 'formal_landing', 'landed_not_reused', 'reused_not_landed', 'dormant']
for pos in ORDER:
    rs = by_pos.get(pos, [])
    if not rs:
        continue
    print('### %s (%d)' % (pos, len(rs)))
    reflow_c = Counter(r['reflow'] for r in rs)
    stage_c = Counter(r['stage'] for r in rs)
    gv = sum(1 for r in rs if r.get('gv_practice'))
    print('  reflow: %s' % dict(reflow_c))
    print('  stage:  %s   gv_practice=%d' % (dict(stage_c), gv))
    # anchor 形态抽样（看是 growth-ledger 编号还是 references 锚）
    for r in rs[:6]:
        print('    anchor=%-42s reflow=%-9s stage=%s' % (
            str(r['anchor'])[:42], r['reflow'], r['stage']))
    print('-' * 70)

# anchor 前缀分布（判拓扑来源：N/M/D/C/R 台账 vs references vs 其它）
pref = Counter()
for r in rows:
    a = str(r['anchor'])
    pref[a.split(':')[0].split('#')[0][:12]] += 1
print('anchor 前缀分布 top15:')
for k, v in pref.most_common(15):
    print('  %-14s %d' % (k, v))