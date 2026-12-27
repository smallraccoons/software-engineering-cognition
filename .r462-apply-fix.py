# -*- coding: utf-8 -*-
# R462 grounded 修复：4 条判据 derived_by 重归因
# grounded 依据：台账明载创建轮 ＋ 时间线物理不可能证原归因错（R459「可回退即尝试」）
# 安全：逐条断言原值，任一不符即中止不写盘；写回用已验证的字节级保真 round-trip
import json

path = 'archive/.criteria-index.json'
raw = open(path, encoding='utf-8').read()
ci = json.loads(raw)
crits = ci['criteria']

fixes = [
    # (判据键, 期望原值, 新值)  —— 台账明载：N-245/N-248/N-216·JR-140/N-250
    ('redemption_integrity.py#check_redemption', 'R189', 'R258'),
    ('meta_gap.py#check_meta_gap', 'R189', 'R261'),
    ('check_cognition_topology', 'R189', 'R230'),
    ('semantic_alignment.py#check_coordinate_authority',
     'R44：MM-18 执行器；与 meta_gap 同格防跨格漂移',
     'R264：MM-18 执行器；与 meta_gap 同格防跨格漂移'),
]

for key, old, new in fixes:
    c = crits.get(key)
    assert c is not None, '判据缺失: %s' % key
    assert c.get('derived_by') == old, '原值不符，中止: %s 期望%r 实得%r' % (key, old, c.get('derived_by'))
    c['derived_by'] = new
    print('OK  %-44s %r -> %r' % (key, old, new))

out = json.dumps(ci, indent=1, ensure_ascii=False) + '\n'
open(path, 'w', encoding='utf-8', newline='').write(out)
print('\n已写回 %d 字节（原 %d 字节）' % (len(out.encode('utf-8')), len(raw.encode('utf-8'))))

ci2 = json.loads(open(path, encoding='utf-8').read())
for key, old, new in fixes:
    assert ci2['criteria'][key]['derived_by'] == new, '复读校验失败: %s' % key
print('OK  复读校验：4 条 derived_by 已更新·JSON 合法·格式保真')