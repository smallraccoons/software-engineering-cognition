# -*- coding: utf-8 -*-
# R462 round-trip 保真测试：json.loads→dumps(indent=1) 能否字节级还原 criteria-index
import json

path = 'archive/.criteria-index.json'
raw = open(path, encoding='utf-8').read()
ci = json.loads(raw)

out = json.dumps(ci, indent=1, ensure_ascii=False)
cands = {'原样': out, '加尾换行': out + '\n', '去尾换行': out.rstrip('\n')}
for name, cand in cands.items():
    if cand == raw:
        print('✓ round-trip 字节级还原（%s）' % name)
        break
else:
    print('✗ 非字节级还原·定位首个差异：')
    n = min(len(raw), len(out))
    for i in range(n):
        if raw[i] != out[i]:
            print('  首差 @%d' % i)
            print('   raw: %r' % raw[max(0, i - 40):i + 40])
            print('   out: %r' % out[max(0, i - 40):i + 40])
            break
    else:
        print('  仅长度差：raw 尾=%r out 尾=%r' % (raw[n:n + 40], out[n:n + 40]))

# 顺带确认 criteria 键的缩进层级
import re
m = re.search(r'^(\s*)"check_cognition_topology":\s*\{', raw, re.M)
print('check_cognition_topology 键缩进 =', repr(m.group(1)) if m else '未找到')
m2 = re.search(r'^(\s*)"criteria":\s*\{', raw, re.M)
print('criteria 键缩进 =', repr(m2.group(1)) if m2 else '（无 criteria 顶层键？）')