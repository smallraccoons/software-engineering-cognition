# -*- coding: utf-8 -*-
"""R485续·验证 M-227 真实消费的吸收位移（实跑复核·不声称）。"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
import absorption_engagement as ae
import reuse_engagement as RE

counts = RE.count_engagement(os.getcwd())
print('M-227 reuse count (去重后) =', counts.get('M-227'))

rep = ae.evaluate(os.getcwd())
print('true_absorption_rate =', rep['true_absorption_rate'])
print('positions =', rep['positions'])

for r in rep['rows']:
    if r['anchor'] == 'M-227':
        print('M-227 row:', r)

print('absorbed 列表含 M-227 ?', 'M-227' in rep['absorbed'])
print('absorbed 全量 (%d):' % len(rep['absorbed']), rep['absorbed'])