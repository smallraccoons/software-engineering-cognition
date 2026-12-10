# -*- coding: utf-8 -*-
"""旧判据活性体检（R138）：合一后"保留"的 11 项旧判据，是否还真的在判。

## 为什么需要这个

R137 做三轨合一时，判据覆盖矩阵显示新判据只覆盖旧判据 3/11，于是裁定
"四判据不取代旧判据，11 项全部保留在原脚本"。但这个"保留"**从未被机检**——
它是一句人工结论，而人工结论会腐：函数被改名、被注释、被调用点删除，
矩阵不会自己更新，于是"保留"变成"曾经存在"。

这正是 R136 那条"样本侧从未查判别力"的同一形态，换到判据侧：
**声明保留了，但没有任何东西盯着它是否还在。**

## 判据设计：两级，且如实标注能力边界

    E（存在）  标识符在声明文件里出现，且有调用点（不只是 def 一行）
    C（覆盖）  该判据有无自证/变异用例覆盖其判别力

**E 不等于 C**。函数存在只证明"没被删"，不证明"还在判"。
后者需要变异测试（mutate.py），而 mutate 当前只覆盖 deliverable_rules 的
26 条母规则，**不覆盖 harvest H1–H5、escalate 的 5 项**。
所以本脚本的结论只能读作"未丢失"，不能读作"仍有效"。不粉饰。

用法：
    python legacy_probe.py [--json out.json]
    python legacy_probe.py --selftest
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
# R163：HOME 常量已无消费方（peer 改由 peers 解析），删掉以免被 PORT 判为 home 依赖。
C = os.path.join(SKILL, 'scripts')
# R163：peer 由自身位置派生；缺则 B 为空串，_scan 跳过（不报错）。
# 11 项旧判据的"旧"指的是 peer skill 里的历史判据，peer 不存在时这 11 项
# 无从比对——报「不适用」而不是「全缺」。
sys.path.insert(0, HERE)
import peers as _PEERS      # noqa: E402
# 注意 B 是 peer 的 **scripts 子目录**（不是 peer 根）——原实现即如此，
# 改成 peer 根会让 5 项旧判据（X1–X5）"凭空丢失"。判据抓过此处。
_B = _PEERS.root('bid-tech-proposal')
B = str(_B / 'scripts') if _B else ''

# 11 项旧判据：id、所属脚本、判定标识符、有无变异/自证覆盖。
# sym 必须是**判据的实现出口**（输出键或函数名），不能是文档里的小节标签：
# H1/H2 是小节标题（大写），实现出口是 r['open'] / escalation_debt。
# 用标签当 sym 会判"不存在"——按字面形式寻址，本轮第 3 次。
LEGACY = (
    {'id': 'H1', 'script': 'harvest.py', 'sym': "r['open']", 'desc': '未落位增量'},
    {'id': 'H2', 'script': 'harvest.py', 'sym': 'escalation_debt', 'desc': '同族提级欠账'},
    {'id': 'H3', 'script': 'harvest.py', 'sym': 'bad_ptr', 'desc': '落位指针不可解析'},
    {'id': 'H4', 'script': 'harvest.py', 'sym': 'h4', 'desc': '改文件未提炼（召回）'},
    {'id': 'H5', 'script': 'harvest.py', 'sym': 'baseline_unclassified_rate',
     'desc': '分类器棘轮'},
    {'id': 'X1', 'script': 'escalate.py', 'sym': 'def scan',
     'desc': '未裁定候选扫描'},
    {'id': 'X2', 'script': 'escalate.py', 'sym': 'overdue', 'desc': 'refactor 定期逾期'},
    {'id': 'X3', 'script': 'escalate.py', 'sym': 'bad_ptr', 'desc': '指针 skill 侧不存在'},
    {'id': 'X4', 'script': 'escalate.py', 'sym': 'is_pointer', 'desc': '指针项目侧已退化'},
    {'id': 'X5', 'script': 'escalate.py', 'sym': 'def twins', 'desc': '孪生双轨检测'},
    {'id': 'G1', 'script': 'cognition_gate.py', 'sym': 'def check_a4_self_audit',
     'desc': 'AUTO 穿透 formal 护栏'},
)

# 判别力覆盖**不由人填布尔**，而由可核的用例指针声明：
#   {'H5': 'harvest.py::family_selftest'}
# 指针必须解析到真实文件、真实标识符，且该文件有自证入口。
# 首版用「cov: True/False」手填，既不可核也是错的（H5 明明有 FAM_CASES 自证却标 False）——
# 自报字段当证据，是第 27 条在判据注册表上的投影，同一毛病第 4 次。
CASES = os.path.join(SKILL, 'references', 'legacy-coverage-cases.json')


def _cases():
    try:
        return json.load(io.open(CASES, encoding='utf-8')).get('cases') or {}
    except Exception:
        return {}


def _case_ok(spec):
    """用例指针是否可核：文件在、标识符在、文件有自证入口。"""
    if not spec or '::' not in spec:
        return False, '未声明用例'
    fn, ident = spec.split('::', 1)
    for d in (C, B):
        p = os.path.join(d, fn)
        if not os.path.exists(p):
            continue
        t = _read(p)
        if ident not in t:
            return False, '用例标识符 %s 不在 %s 中' % (ident, fn)
        if 'selftest' not in t and '__main__' not in t:
            return False, '%s 无自证入口，用例不成立' % fn
        return True, 'case=%s' % spec
    return False, '用例文件不存在：%s' % fn


def _read(p):
    try:
        return io.open(p, encoding='utf-8', errors='replace').read()
    except Exception:
        return ''


def _live(txt, sym):
    """标识符是否"活着"：出现且至少有一处不在注释行里。"""
    if not txt:
        return False, '文件不可读'
    hits = [ln for ln in txt.split('\n') if sym in ln]
    if not hits:
        return False, '标识符不存在'
    code = [ln for ln in hits if not ln.strip().startswith('#')]
    if not code:
        return False, '仅出现在注释中'
    return True, '%d 处（代码 %d）' % (len(hits), len(code))


def probe():
    rows = []
    for item in LEGACY:
        in_self = os.path.exists(os.path.join(C, item['script']))
        # R163：B 为空串时 `os.path.join('', name)` 会退化成**相对当前工作目录**
        # 的路径——于是 cwd 下的同名文件被当成 peer 的文件读。
        # 空串不是路径。缺 peer 时该条**不适用**，不计入 exists/covered 分子，
        # 但计入分母（分母可见）。
        if in_self:
            d = C
        elif B:
            d = B
        else:
            rows.append({'id': item['id'], 'desc': item['desc'], 'script': item['script'],
                         'sym': item['sym'], 'exists': False, 'covered': False,
                         'note': 'peer absent：此条不适用（不是缺失）',
                         'case': _cases().get(item['id']), 'cov_note': '',
                         'not_applicable': True})
            continue
        p = os.path.join(d, item['script'])
        ok, why = _live(_read(p), item['sym'])
        spec = _cases().get(item['id'])
        cov, cwhy = _case_ok(spec)
        rows.append({'id': item['id'], 'desc': item['desc'], 'script': item['script'],
                     'sym': item['sym'], 'exists': ok, 'note': why,
                     'covered': cov, 'case': spec, 'cov_note': cwhy,
                     'not_applicable': False})
    na = [r['id'] for r in rows if r.get('not_applicable')]
    n_exist = sum(1 for r in rows if r['exists'])
    n_cov = sum(1 for r in rows if r['covered'])
    # 无判别力用例 = 欠账，不是"能力边界注脚"。存在只能证明没被删，
    # 证明不了还在判；把这件事写成一行说明，等于允许它永远如此。
    debts = ['%s(%s) 存在但无判别力用例：改了实现不会有任何判据变红'
             % (r['id'], r['desc']) for r in rows
             if r['exists'] and not r['covered'] and not r.get('not_applicable')]
    return {'rows': rows, 'total': len(rows), 'exists': n_exist, 'covered': n_cov,
            'debts': debts, 'not_applicable': na,
            'missing': [r['id'] for r in rows
                        if not r['exists'] and not r.get('not_applicable')]}


COVER = os.path.join(SKILL, 'references', 'legacy-coverage.json')


def selftest():
    """假标识符必须判缺失；真标识符必须判存在。"""
    bad = 0
    ok, why = _live('def run():\n    h1 = 0\n    return h1\n', 'h1')
    if ok:
        print('  %-16s → 判活 OK' % '代码中存在')
    else:
        print('  %-16s → FAIL(%s)' % ('代码中存在', why))
        bad += 1
    ok, why = _live('# h1 未落位增量\n\ndef run():\n    pass\n', 'h1')
    if not ok:
        print('  %-16s → 判死 OK（仅注释）' % '只在注释中')
    else:
        print('  %-16s → FAIL(把注释当活)' % '只在注释中')
        bad += 1
    ok, why = _live('def run():\n    pass\n', 'h1')
    if not ok:
        print('  %-16s → 判死 OK（已删）' % '不存在')
    else:
        print('  %-16s → FAIL(幻觉存在)' % '不存在')
        bad += 1
    print('结论：%s' % ('PASS 存在性判据有判别力' if bad == 0 else 'FAIL %d 项' % bad))
    return 0 if bad == 0 else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    r = probe()
    out = None
    for i, a in enumerate(argv):
        if a == '--json' and i + 1 < len(argv):
            out = argv[i + 1]
    if out:
        io.open(out, 'w', encoding='utf-8').write(json.dumps(r, ensure_ascii=False, indent=1))
    print('== 旧判据活性（存在性，非判别力）==')
    for x in r['rows']:
        print('  %-3s %-22s %-20s %-5s %-14s 覆盖=%s'
              % (x['id'], x['desc'], x['script'], '在' if x['exists'] else '缺',
                 x['note'][:14], 'Y' if x['covered'] else 'N'))
    print('\n存在 %d/%d；有判别力用例覆盖 %d/%d' % (r['exists'], r['total'],
                                                r['covered'], r['total']))
    miss = [x for x in r['rows'] if not x['exists']]
    if miss:
        print('\n丢失 %d 项：%s' % (len(miss), '、'.join(x['id'] for x in miss)))
    if r['debts']:
        print('\n无判别力覆盖 %d 项（欠账，非豁免）：' % len(r['debts']))
        for d in r['debts']:
            print('  ' + d)
    # 落盘给门禁消费：这份清单由机制生成，不手填
    import time
    due = time.strftime('%Y-%m-%d', time.localtime(time.time() + 90 * 86400))
    io.open(COVER, 'w', encoding='utf-8').write(json.dumps(
        {'about': '旧判据判别力覆盖快照（legacy_probe 机制生成，勿手改）',
         'at': time.strftime('%Y-%m-%d'), 'debts': r['debts'], 'due': due},
        ensure_ascii=False, indent=1))
    print('\n能力边界：本脚本证"未丢失"；"仍在判"需要突变测试覆盖，'
          '未覆盖项已落盘 %s（期限 %s）' % (os.path.basename(COVER), due))
    if '--strict' in argv:
        return 1 if (r['missing'] or r['debts']) else 0
    print('结论：%s' % ('PASS 旧判据未丢失' if not miss else 'FAIL 有判据丢失'))
    return 0 if not miss else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
