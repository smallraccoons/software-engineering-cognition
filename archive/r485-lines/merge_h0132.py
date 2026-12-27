# -*- coding: utf-8 -*-
"""R485·H-0132 并条入 H-0131（用户裁定：同源重复·避免双计虚增 absorption）。

机制：沿用 cogledger.sweep 既有约定 status='retired' + retired_by（不造新机制）。
先读两条原文留痕（verify-claims），断言并条目标 H-0131 已 landed 才动手。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
import harvest

q = harvest._load()
by = {e['id']: e for e in q['entries']}
h131, h132 = by['H-0131'], by['H-0132']
print('H-0131 status=%s landing=%s' % (h131.get('status'), h131.get('landing')))
print('  text=%r' % (h131.get('text') or '')[:90])
print('H-0132 status=%s landing=%s' % (h132.get('status'), h132.get('landing')))
print('  text=%r' % (h132.get('text') or '')[:90])
assert h131.get('status') == 'landed', 'merge target H-0131 not landed: %s' % h131.get('status')
assert h132.get('status') == 'open', 'H-0132 not open: %s' % h132.get('status')

h132['status'] = 'retired'
h132['retired_by'] = '同源重复（M11分诊近重复对H-0131）·并条入H-0131·R485用户裁定'
harvest._save(q)

q2 = harvest._load()
b2 = {e['id']: e for e in q2['entries']}
print('AFTER H-0132 status=%s retired_by=%s' % (
    b2['H-0132'].get('status'), b2['H-0132'].get('retired_by')))
print('DONE')