# -*- coding: utf-8 -*-
"""断言-载体绑定（R138）：文档里每一条"已验证"的声称，必须有可核的载体。

## 为什么需要这个判据

R137 发现 A7（反馈执行器律）在 refs/28 两处声称"**六负样本判红**"，
而 `scripts/negatives/` 里 rotate_archive 相关负样本 **0 个**。
一条已转正 formal_l2、经用户签收的通用律，其核心证据不存在。

根因不是"当年写错了"，而是**文档可以自由声称任何事，没有任何机制要求它绑定载体**。
断言是文本，载体是文件，两者之间没有外键——于是"声称已通过"成了最廉价的
达标方式。这与"填错载体造假缺陷"（第 26 条）是同一母题：
**只在文本侧比对，从不证明文本说的东西在载体侧存在。**

## 判据设计（只判可机检的客观声称，不判叙述性表述）

    A-1 数量断言   "xxx.py … N 负样本"  ⇒ negatives/ 下有该对象的负样本脚本
    A-2 自证断言   "`xxx` 自证/--selftest … n/m"  ⇒ 脚本存在且含自证入口

**A-1 只硬判"零载体"，不硬判数量**：一个负样本文件是**含多个 case 的脚本**
（如 a4_consumer_guard.py 内 mutate 出多种断链场景），所以"文件数"不等于
"负样本数"。拿文件数去比声称数，是拿可得代理代替真实量——本轮第 2 次犯的同一个错。
数量是否对得上，只能靠运行该脚本，那是 mutate/regression 侧的职责，不是本判据的。
本判据只回答一个问题：**文档声称的那个东西，在载体侧存在吗**。

只查"带具体数字"的声称，因为数字是可核对的客观量。叙述性表述（"已充分验证"）
不入判据——它会大量误报，而误报会让人不再看判据（告警疲劳）。

## 能力边界（不粉饰）

- 覆盖 2 类断言形态，不是"所有断言"。新增形态须扩 RULES，且必须有自证用例。
- 检查的是"载体数量"，不是"载体质量"——6 个负样本能不能真判红，靠 mutate 侧的变异测试。
- 中文数字只支持一到十与阿拉伯数字；"十余个""数十条"不入判据（模糊量不可核）。

用法：
    python assert_bind.py [--root ..] [--json out.json]
    python assert_bind.py --selftest
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import peers as _PEERS              # noqa: E402  R163：peer 由自身位置派生
import io
import json
import os
import re
import sys
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NEG = os.path.join(HERE, 'negatives')
CN = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}


def _num(s):
    s = (s or '').strip()
    if s.isdigit():
        return int(s)
    n = 0
    for ch in s:
        if ch in CN:
            n += CN[ch]
        else:
            return None
    return n or None


def _norm(s):
    return re.sub(r'[_\-]', '', s).lower()


def _neg_count(base):
    """negatives/ 下与该脚本同名前缀的负样本数。"""
    if not os.path.isdir(NEG):
        return 0
    k = _norm(base)
    return sum(1 for x in os.listdir(NEG)
               if x.endswith('.py') and _norm(os.path.splitext(x)[0]).startswith(k))


# 断言形态。每条都必须能被 selftest 里的假断言触发，否则不算判据。
RULES = (
    {'id': 'A-1', 'kind': '负样本数量',
     'pat': re.compile(r'([\w./\-]+\.py)[^\n。]{0,40}?'
                       r'([一二三四五六七八九十]|\d{1,2})\s*(?:条|个)?负样本')},
    {'id': 'A-2', 'kind': '自证分母',
     'pat': re.compile(r'`([\w\-]+)`\s*(?:自证|--selftest)[^\n。]{0,24}?'
                       r'(\d+)\s*/\s*(\d+)')},
)


def scan(paths=None):
    """返回 {checked:[...], gaps:[...], rules:[{id,kind,hits}]}。"""
    if paths:
        files = paths
    else:
        # R163：这里原本是 `glob.glob(os.path.join(ROOT,'references','*.md'))`，
        # R161 的 AST 迁移器把整个 join 表达式换成了 `glob.glob(ENG)`——
        # **迁移器切坏了表达式**：ENG 是引擎根目录，glob 不带通配符返回目录本身，
        # 于是 files=[目录]，scan 打开目录 → Permission denied。
        # 该错一直被 `paths or (...)` 的短路掩盖（调用方非空即不执行），
        # 也就是说 AB 判据**在这个形态下从未真正执行过**。
        # 恢复语义：自身 SKILL.md + references/*.md。
        files = sorted(glob.glob(os.path.join(str(ENG), '*.md')))
        files += sorted(glob.glob(os.path.join(str(ENG), 'references', '*.md')))
        # R163：peer 的 references 若存在才并入（缺则只扫自身，射程缩小且回报）。
        _pr = _PEERS.root('bid-tech-proposal')
        if _pr:
            files += sorted(glob.glob(os.path.join(str(_pr), 'references', '*.md')))
    checked, gaps, hits = [], [], {r['id']: 0 for r in RULES}
    for f in files:
        try:
            txt = io.open(f, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        rel = os.path.basename(f)
        for rule in RULES:
            for m in rule['pat'].finditer(txt):
                hits[rule['id']] += 1
                if rule['id'] == 'A-1':
                    base = os.path.splitext(os.path.basename(m.group(1)))[0]
                    need = _num(m.group(2))
                    if not need:
                        continue
                    nfiles = _neg_count(base)
                    checked.append({'rule': rule['id'], 'file': rel, 'subject': base,
                                    'claimed': need, 'neg_files': nfiles})
                    if nfiles == 0:
                        # 零载体＝断言完全没有落脚点。这是"声称有、实际没有"。
                        gaps.append('%s：%s 声称 %d 个负样本，negatives/ 无该对象的任何脚本'
                                    % (rel, base, need))
                    # 有脚本但文件数 < 声称数：文件含多 case 时这是正常形态，
                    # 不硬判（否则误报）。数量核对归 mutate/regression。
                else:
                    name, a, b = m.group(1), m.group(2), m.group(3)
                    sp = os.path.join(HERE, name + '.py')
                    exists = os.path.exists(sp)
                    checked.append({'rule': rule['id'], 'file': rel, 'subject': name,
                                    'claimed': '%s/%s' % (a, b), 'have': 'exists' if exists else 0})
                    if not exists:
                        gaps.append('%s：`%s` 声称自证 %s/%s，脚本不存在' % (rel, name, a, b))
                    elif a != b:
                        # 不完整自证不是错，但必须显式是"部分"而非"通过"
                        pass
    return {'checked': checked, 'gaps': gaps,
            'rules': [{'id': r['id'], 'kind': r['kind'], 'hits': hits[r['id']]}
                      for r in RULES]}


def selftest():
    """造假断言必须被抓；真实断言必须放行。"""
    import tempfile
    tmp = tempfile.mkdtemp()
    bad = 0
    f1 = os.path.join(tmp, 'fake.md')
    io.open(f1, 'w', encoding='utf-8').write(
        '- A7 消费层＝`scripts/no_such_exec.py` 轮转执行器，六负样本判红。\n')
    r = scan([f1])
    if r['gaps']:
        print('  %-20s → 拦截 OK  %s' % ('假负样本断言', r['gaps'][0][:52]))
    else:
        print('  %-20s → FAIL(漏报)' % '假负样本断言')
        bad += 1
    f2 = os.path.join(tmp, 'real.md')
    io.open(f2, 'w', encoding='utf-8').write(
        '- A4 消费层＝`scripts/a4_consumer_guard.py` 三负样本判红。\n')
    r2 = scan([f2])
    if r2['checked'] and not r2['gaps']:
        print('  %-20s → 放行 OK（有载体，文件含多 case 不误判）' % '真负样本断言')
    else:
        print('  %-20s → FAIL(未命中或误报 %s)' % ('真负样本断言', (r2['gaps'] or ['未命中'])[0][:40]))
        bad += 1
    f3 = os.path.join(tmp, 'ghost.md')
    io.open(f3, 'w', encoding='utf-8').write(
        '- 该模块 `ghost_mod` 自证 8/8 通过。\n')
    r3 = scan([f3])
    if r3['gaps']:
        print('  %-20s → 拦截 OK' % '幽灵自证')
    else:
        print('  %-20s → FAIL(漏报)' % '幽灵自证')
        bad += 1
    f4 = os.path.join(tmp, 'narr.md')
    io.open(f4, 'w', encoding='utf-8').write(
        '- 该机制已充分验证，运行良好，未见异常。\n')
    r4 = scan([f4])
    if not r4['checked']:
        print('  %-20s → 不误判 OK（叙述性表述不入判据）' % '叙述性表述')
    else:
        print('  %-20s → FAIL(误报 %d 条)' % ('叙述性表述', len(r4['checked'])))
        bad += 1
    print('结论：%s' % ('PASS 断言-载体绑定有判别力' if bad == 0 else 'FAIL %d 项' % bad))
    return 0 if bad == 0 else 1


def probe_alive():
    """判据活性自检：注入一条假断言，必须被抓到。

    零命中时必须问一句"是文档真没断言，还是判据死了"。不答这一问，
    零命中就会显示成 PASS——射程为空的判据永远绿，这正是 L6 要抓的形态。
    """
    import tempfile
    tmp = tempfile.mkdtemp()
    f = os.path.join(tmp, '_probe.md')
    io.open(f, 'w', encoding='utf-8').write(
        '- 探针：`scripts/__probe_ghost__.py` 十一负样本判红。\n')
    try:
        r = scan([f])
        return bool(r['gaps'])
    except Exception:
        return False


def main(argv):
    if '--selftest' in argv:
        return selftest()
    r = scan()
    out = None
    for i, a in enumerate(argv):
        if a == '--json' and i + 1 < len(argv):
            out = argv[i + 1]
    if out:
        io.open(out, 'w', encoding='utf-8').write(json.dumps(r, ensure_ascii=False, indent=1))
    print('== 断言-载体绑定 ==')
    for x in r['rules']:
        print('  %s %-8s 命中 %d' % (x['id'], x['kind'], x['hits']))
    if r['gaps']:
        print('\n载体缺失 %d（声称有、实际没有）：' % len(r['gaps']))
        for g in r['gaps']:
            print('  ' + g)
    total = sum(x['hits'] for x in r['rules'])
    if not total:
        alive = probe_alive()
        print('\n结论：SKIP 射程为空（未命中任何断言形态）；判据活性 %s'
              % ('正常（假断言可被抓）' if alive else 'FAIL 判据已死'))
        return 0 if alive else 1
    print('\n结论：%s' % ('PASS 断言均有载体' if not r['gaps'] else 'FAIL %d 条断言无载体'
                         % len(r['gaps'])))
    return 0 if not r['gaps'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
