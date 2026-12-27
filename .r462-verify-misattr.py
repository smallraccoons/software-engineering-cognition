# -*- coding: utf-8 -*-
# R462 核验：4 条疑误归因判据——derived_by 现值 + 台账创建轮记载 + 轮次日期（时间线不可能性）
import json, re

ci = json.load(open('archive/.criteria-index.json', encoding='utf-8'))
crits = ci.get('criteria') or {}

print('=== ① 4 条疑误归因判据的 derived_by 现值 ===')
for t in ['redemption_integrity.py#check_redemption', 'meta_gap.py#check_meta_gap',
          'check_coordinate_authority', 'check_cognition_topology']:
    c = crits.get(t)
    if c is None:
        near = [k for k in crits if t.split('#')[-1] in k]
        print('  [键未精确命中] %-42s 近邻=%s' % (t, near[:3]))
        continue
    print('  %-44s derived_by=%r' % (t, c.get('derived_by')))

print()
print('=== ② 台账「创建轮」明载（逐条原文）===')
ledger = open('archive/governance/growth-ledger.md', encoding='utf-8').read()
lines = ledger.splitlines()
for label, pat in [
    ('check_redemption@R258', 'check_redemption'),
    ('check_meta_gap@R261', 'meta_gap'),
    ('check_coordinate_authority@R264', 'coordinate_authority'),
    ('cognition_topology@R230', 'cognition_topology.py'),
]:
    hits = [(i + 1, l) for i, l in enumerate(lines) if pat in l and ('新增' in l or '登记' in l or '派生' in l)]
    print('  [%s] 命中 %d 行' % (label, len(hits)))
    for ln, l in hits[:2]:
        print('     L%d: %s' % (ln, l.strip()[:110]))

print()
print('=== ③ 关键轮次日期（台账标题·时间线不可能性核验）===')
for rn in ['R44', 'R189', 'R230', 'R256', 'R258', 'R261', 'R264']:
    m = re.search(r'^#+\s*' + rn + r'\b[^\n]*?(\d{4}-\d{2}-\d{2})', ledger, re.M)
    print('  %-5s = %s' % (rn, m.group(1) if m else '（标题未见日期）'))

print()
print('=== ④ R189 簇规模复核（derived_by 含 R189 的判据数）===')
n189 = [k for k, c in crits.items() if isinstance(c, dict) and re.search(r'R189\b', str(c.get('derived_by') or ''))]
print('  derived_by 含 R189 的判据：%d 条' % len(n189))
n44 = [k for k, c in crits.items() if isinstance(c, dict) and re.search(r'\bR44\b', str(c.get('derived_by') or ''))]
print('  derived_by 含 R44 的判据：%d 条 -> %s' % (len(n44), n44[:5]))