# -*- coding: utf-8 -*-
# R462 边级核验：4 条新溯源边落对轮 + 旧误归边已除 + R44 虚假节点已消失
import json

lat = json.load(open('archive/.abstraction-lattice.json', encoding='utf-8'))
edges = lat['edges']
nodes = {n['id'] for n in lat['nodes']}
have = {}
for e in edges:
    have.setdefault((e['src'], e['dst']), e.get('relation'))

print('=== ① 4 条新溯源边（应存在·relation=ORDER）===')
new_edges = [
    ('ROUND:R230', 'CRIT:check_cognition_topology'),
    ('ROUND:R258', 'CRIT:redemption_integrity.py#check_redemption'),
    ('ROUND:R261', 'CRIT:meta_gap.py#check_meta_gap'),
    ('ROUND:R264', 'CRIT:semantic_alignment.py#check_coordinate_authority'),
]
for s, d in new_edges:
    print('  %-14s -> %-46s %s' % (s, d, have.get((s, d), '✗ MISSING')))

print('=== ② 旧误归边（应已消失）===')
old_edges = [
    ('ROUND:R189', 'CRIT:check_cognition_topology'),
    ('ROUND:R189', 'CRIT:redemption_integrity.py#check_redemption'),
    ('ROUND:R189', 'CRIT:meta_gap.py#check_meta_gap'),
    ('ROUND:R44', 'CRIT:semantic_alignment.py#check_coordinate_authority'),
]
for s, d in old_edges:
    r = have.get((s, d))
    print('  %-14s -> %-46s %s' % (s, d, ('仍在! ' + str(r)) if r else '✓ 已除'))

print('=== ③ R44 虚假节点 + R189 保留 ===')
print('  ROUND:R44 在格中？', 'ROUND:R44' in nodes, '（应 False·_r458 虚假节点已随引用消失）')
print('  ROUND:R189 在格中？', 'ROUND:R189' in nodes, '（应 True·reflow 条目锚造·仍达顶）')
n189 = sum(1 for (s, d), r in have.items() if s == 'ROUND:R189' and r == 'ORDER' and d.startswith('CRIT:'))
print('  ROUND:R189 现有溯源出边：%d 条（原 20·应 17）' % n189)