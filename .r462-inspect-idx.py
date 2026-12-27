# -*- coding: utf-8 -*-
# R462 只读检视：criteria-index JSON 格式 + 4 条判据精确现值（为安全手术准备）
import json, re

raw = open('archive/.criteria-index.json', encoding='utf-8').read()
print('=== 文件格式探测 ===')
print('  总行数:', raw.count('\n') + 1, '| 总字节:', len(raw.encode('utf-8')))
m = re.search(r'\n( +)"', raw)
print('  缩进样本:', repr(m.group(1)) if m else '（未检测到多行缩进·可能单行）')
print('  前 3 行:')
for l in raw.splitlines()[:3]:
    print('    ', l[:90])

ci = json.loads(raw)
crits = ci['criteria']
print()
print('=== 4 条判据精确现值 ===')
for t in ['redemption_integrity.py#check_redemption', 'meta_gap.py#check_meta_gap',
          'semantic_alignment.py#check_coordinate_authority', 'check_cognition_topology']:
    c = crits.get(t)
    print('--- %s' % t)
    if c is None:
        print('    [键未命中]')
        continue
    print('    derived_by = %r' % (c.get('derived_by'),))
    print('    字段键 = %s' % list(c.keys()))