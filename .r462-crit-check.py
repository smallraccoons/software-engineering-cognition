# -*- coding: utf-8 -*-
# R462 关键核查：缺口轮产出的判据在 criteria-index 里吗？derived_by 指向哪？
import json, re
from collections import defaultdict

ci = json.load(open('archive/.criteria-index.json', encoding='utf-8'))
crits = ci.get('criteria') or {}
print('total criteria:', len(crits))

round_crits = defaultdict(list)
for cid, c in crits.items():
    if not isinstance(c, dict):
        continue
    s = c.get('derived_by')
    if isinstance(s, dict):
        s = s.get('by') or s.get('round')
    m = re.search(r'R(\d+)', str(s or ''))
    round_crits[int(m.group(1)) if m else None].append(cid)

ref_rounds = sorted(r for r in round_crits if r is not None)
print('derived_by 引用轮 (%d):' % len(ref_rounds), ref_rounds)
print('无 derived_by 的判据数:', len(round_crits.get(None, [])))
print()

# 缺口轮产出的判据是否在册
for key in ['redemption', 'cultivation', 'rule_red']:
    hits = [(cid, c) for cid, c in crits.items()
            if isinstance(c, dict) and key in json.dumps(c, ensure_ascii=False).lower()]
    print('--- 含 %r 的判据: %d ---' % (key, len(hits)))
    for cid, c in hits[:12]:
        print('   %s | derived_by=%s' % (cid, json.dumps(c.get('derived_by'), ensure_ascii=False)[:110]))
print()

# 缺口轮在 derived_by 里的引用情况
gap = [228, 229, 230, 231, 232, 233, 234, 235, 256, 258, 260, 261, 262, 264, 330]
print('--- 缺口轮被 derived_by 引用情况 ---')
for g in gap:
    cs = round_crits.get(g, [])
    print('   R%d: %s' % (g, cs if cs else '（无引用）'))
print()

# 对照：被引用轮里，离缺口轮最近的有哪些（看归因是否偏移）
near = [r for r in ref_rounds if any(abs(r - g) <= 3 for g in gap)]
print('被引用轮中靠近缺口轮的（±3）:', sorted(near))