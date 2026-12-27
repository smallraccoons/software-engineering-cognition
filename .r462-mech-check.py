# -*- coding: utf-8 -*-
# R462 拼图核查：缺口轮产出的机制/判据在 criteria-index 里吗？
import json

ci = json.load(open('archive/.criteria-index.json', encoding='utf-8'))
crits = ci.get('criteria') or {}

# R228-R235 / R256-R264 台账明载产出的机制与判据
mechs = ['task_priority', 'cognition_topology', 'spiral_run', 'decision_scope',
         'law_cultivation', 'rule_redemption', 'redemption_integrity',
         'time_dependence', 'audit_registry', 'budget_governor', 'migrate_methods',
         'rule_redemption.py', 'gap_probe', 'authorize_profile']
print('=== 缺口轮产出物在 criteria-index 的登记情况 ===')
for m in mechs:
    hits = [cid for cid, c in crits.items()
            if isinstance(c, dict) and m.lower() in json.dumps(c, ensure_ascii=False).lower()]
    flag = 'IN ' if hits else 'OUT'
    print('  [%s] %-22s -> %s' % (flag, m, hits[:3] if hits else '（未登记）'))

print()
# 对照：criteria-index 里判据 id 的命名形态（看是否只收 check_* / 脚本#check_*）
import collections
形态 = collections.Counter()
for cid in crits:
    if '#' in cid:
        形态['脚本#check_*'] += 1
    elif cid.startswith('check_'):
        形态['check_*'] += 1
    else:
        形态['其他:' + cid.split(':')[0][:20]] += 1
print('=== criteria-index 判据 id 命名形态 ===')
for k, v in 形态.most_common():
    print('  %-24s %d' % (k, v))

print()
# R189 到底引用了哪些判据（理解 check_redemption 归因 R189 是否合理）
import re
print('=== derived_by=R189 的判据 ===')
for cid, c in crits.items():
    if not isinstance(c, dict):
        continue
    s = c.get('derived_by')
    if isinstance(s, dict):
        s = s.get('by') or s.get('round')
    if re.search(r'R189\b', str(s or '')):
        print('  ', cid, '| derived_by=', json.dumps(c.get('derived_by'), ensure_ascii=False)[:90])