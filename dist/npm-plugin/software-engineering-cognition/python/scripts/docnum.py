"""文档读数守卫：文档里的「当前状态数字」必须能回源，否则一律视为会腐的读数。

## 为什么需要它（R177，本母题第 2 次复现）

`references/55-旧资产迁移与归档.md` 写"旧表 names_index 写 48 个已登记，实测 57 个"，
同一份文件开头又声明"本文件只解释口径，不存读数"——**声明与内容自相矛盾**。
第 1 次是 45 号文的归档字节数，第 2 次是这张表。按"多次错误必须提级"，
不再逐处改数字，而是把这条做成判据：

    文档可以写**历史常量**（旧表当时有 57 个编号——它不再变），
    不得写**当前状态**（本插件现在多少条 / 多少 WARN——它每轮都变），
    确需引用当前状态时，写成 `@reading <只读命令>`，由机检复算。

## 判据的射程（为什么不做成"禁止出现数字"）

"四选一""七项合取式""三档"也是数字，但它们是**协议规格**，不随运行改变；
判红会逼人改文字迁就判据（造假达标）。故只抓"断言词 + 数字"：
实测/当前/累计/合计/总计——这五个词出现即表示"我此刻测到了这个数"。

## 引述不是断言

`写"48 个已登记"` 是**引述旧表的错误读数**，不是本文件的断言。机检分不清，
故给显式出口 `@quote`：引述必须标注，标注即留痕（谁引的、引的是谁的错）。

用法：
    python docnum.py --scan [--strict]      # 列未回源的断言式读数
    python docnum.py --verify               # 对有 @reading 的逐条复算
    python docnum.py --selftest
退出码：0 无未回源读数；1 有（--strict 时）；3 复算不符。
"""
import argparse
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

# 断言词：出现即"我在陈述此刻测到的数"。不含"共/有"——它们太常见于历史叙述。
ASSERT = re.compile(r'(实测|当前有|当前为|现在有|累计|合计|总计)\s*[:：]?\s*\**\s*(\d+)')
# 数字在前的形态（旧表原件："48 个已登记"）。它没有断言词，
# 但"已登记+数字"本身就是当前状态陈述——第 2 次复现的原件正是这一种。
ASSERT_NF = re.compile(r'(\d+)\s*\**\s*(个|条|处|份)\s*已登记')
# 两个出口都必须**带证据**，否则就是万能豁免：
#   @reading <只读命令>  —— 可复算，命令本身是证据
#   @quote R<n>|<日期>    —— 历史观测，时点就是证据（没有时点的"引述"无法证伪）
# 闭合符与尾随标点都不是命令的一部分：原先的 `.*$` 把 `-->，` 塞进 argv，
# 校验用前缀匹配放行、执行用全串切分失败——同一个注记两种解释。
NOTE = re.compile(r'@(reading|quote)\b\s*(.*?)\s*(?:-->|[，。；、,;]?\s*$)')
READING_OK = re.compile(r'^python\s+scripts/[\w]+\.py\s+--(untriaged|verify|list|plan|scan|diff|selftest)\b')
QUOTE_OK = re.compile(r'(R\d+|\d{4}-\d{2}-\d{2})')
# 只读命令白名单：`@reading` 只允许跑这些（不得写数据、不得联网、不得交互）。
ALLOW = re.compile(r'^python\s+scripts/(\w+)\.py\s+(--(untriaged|verify|list|plan|scan|diff|selftest)\b.*)$')


def _docs():
    """只扫**引擎**文档（不接 root 参数）。

    第一性：本判据守的是"本插件的文档里有没有会腐的读数"。若接受 `root`，
    在 mode=target 时 root 指向被审计项目，那里没有 references/ ⇒ 扫到 0 篇
    ⇒ 报"0 处未回源" ⇒ **静默通过**。这不是省事，是把判据的射程偷偷缩成空集。
    故引擎资产只从引擎解析（SKILL 由 __file__ 推出，见模块头）。
    """
    base = SKILL
    out = []
    ref = os.path.join(base, 'references')
    if os.path.isdir(ref):
        for fn in sorted(os.listdir(ref)):
            if fn.endswith('.md'):
                out.append(os.path.join(ref, fn))
    sk = os.path.join(base, 'SKILL.md')
    if os.path.isfile(sk):
        out.append(sk)
    return out


def _find(ln):
    """命中返回 (数字, 匹配串)；不命中返回 None。区间/分数不算读数（见 CASES）。

    排除 `11–128` 与 `0/75`：前者是区间，后者是分数——它们描述的是**结构性
    事实**（跨了多少倍、覆盖了几分之几），不是"此刻的总数"，不会因为多进一条而腐。
    判据的射程越窄越可信：宁可漏掉几处，也不要让"四选一"这种规格数字进射程。
    """
    m = ASSERT.search(ln) or ASSERT_NF.search(ln)
    if not m:
        return None
    tail = ln[m.end():m.end() + 2]
    if tail[:1] in ('-', '–', '~', '/') or ln[max(0, m.start() - 1):m.start()] == '/':
        return None
    g = m.groups()
    num = next((x for x in g if x and str(x).isdigit()), None)
    if num is None:
        return None
    return int(num), m.group(0)


def _valid_note(note):
    """注记是否构成**有效出口**。空注记、无时点的 @quote、非白名单命令都不算。

    这一步是判据的核心：`@quote` 若只要写了就放行，它立刻变成万能豁免——
    与"无期限挂账=永久豁免"同型。故要求时点：没有时点的引述无法被追问"何时测的"。
    """
    m = NOTE.search(note or '')
    if not m:
        return False
    kind, rest = m.group(1), (m.group(2) or '').strip()
    if kind == 'reading':
        return bool(READING_OK.match(rest))
    return bool(QUOTE_OK.search(rest))


def scan():
    """返回 [{file, line, num, snippet, note, cmd}]。note 非空表示已声明出口。"""
    hits = []
    for p in _docs():
        try:
            lines = io.open(p, encoding='utf-8', errors='ignore').read().splitlines()
        except OSError:
            continue
        for i, ln in enumerate(lines):
            f = _find(ln)
            if not f:
                continue
            # 注记可以写在本行尾，也可以写在上一行（跨行描述时更自然）。
            note_raw = ''
            for cand in (ln, lines[i - 1] if i else ''):
                nm = NOTE.search(cand)
                if nm:
                    note_raw = nm.group(0).strip()
                    break
            note = note_raw if _valid_note(note_raw) else ''
            cm = NOTE.search(note) if note else None
            # HTML 注释闭合符不是命令参数：校验用前缀匹配（READING_OK.match），
            # 执行却把全串切分，两边不一致会让 --verify 拿 "-->" 去问 argparse。
            cmd = (cm.group(2).strip() if cm and cm.group(1) == 'reading' else '')
            cmd = re.sub(r'\s*-->\s*$', '', cmd).strip()
            hits.append({'file': os.path.relpath(p, SKILL).replace('\\', '/'),
                         'line': i + 1, 'num': f[0],
                         'snippet': ln.strip()[:100], 'note': note,
                         'note_raw': note_raw,
                         'cmd': cmd})
    return hits


def verify():
    """对带 `@reading` 的命中跑命令复算。返回 (ok, rows)。"""
    rows, ok = [], True
    for h in scan():
        if not h['cmd']:
            continue
        m = ALLOW.match(h['cmd'])
        if not m:
            rows.append((h, 'FAIL', '命令不在只读白名单（只允许 python scripts/<name>.py '
                                    '--untriaged/--verify/--list/--plan/--scan/--diff/--selftest）'))
            ok = False
            continue
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, m.group(1) + '.py')]
                               + h['cmd'].split()[2:],
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, cwd=HERE)
        except Exception as exc:  # noqa: BLE001
            rows.append((h, 'FAIL', '复算未执行：%s' % str(exc)[:60]))
            ok = False
            continue
        nums = re.findall(r'\d+', (r.stdout or '') + (r.stderr or ''))
        hit = str(h['num']) in nums
        rows.append((h, 'PASS' if hit else 'FAIL',
                     '命令输出含 %s' % h['num'] if hit
                     else '命令输出无 %s（前 60 字：%s）' % (h['num'], (r.stdout or '')[:60])))
        ok = ok and hit
    return ok, rows


CASES = [
    # (行文本, 上一行, 期望是否报)
    ('旧表实测 57 个编号', '', True),
    ('结论：实测 57 个编号  <!-- @reading python scripts/migrate_from_game.py --verify -->',
     '', False),
    ('names_index 写"48 个已登记"  <!-- @quote R174 names_index 原话 -->', '', False),
    ('names_index 写"48 个已登记"  <!-- @quote names_index 原话 -->', '', True),
    ('names_index 写"48 个已登记"', '', True),
    ('四选一、七项合取式、三档同报', '', False),
    ('墙钟实测 11–128 s', '', False),
    ('实测 0/75 有 neg_example', '', False),
    ('实测 57 个  <!-- @reading rm -rf / -->', '', True),
]


def selftest():
    bad = 0
    for i, (ln, prev, want) in enumerate(CASES):
        f = _find(ln)
        note = ''
        for cand in (ln, prev):
            nm = NOTE.search(cand)
            if nm:
                note = nm.group(0)
                break
        got = bool(f) and not _valid_note(note)
        ok = got == want
        print('  %s  用例%d %-46s → %s' % ('PASS' if ok else 'FAIL', i + 1,
                                          ln[:44], '报' if got else '放行'))
        bad += 0 if ok else 1
    # 负例：校验放行 ≠ 命令可执行。闭合符若混进 argv，--verify 必失败。
    nm = NOTE.search('@reading python scripts/motif_mine.py --plan -->，')
    rest = nm.group(2).strip() if nm else ''
    cleaned = re.sub(r'\s*-->\s*$', '', rest).strip()
    ok2 = cleaned == 'python scripts/motif_mine.py --plan' and '-->' not in cleaned
    print('  %s  用例%d %-46s → %s' % ('PASS' if ok2 else 'FAIL', len(CASES),
                                       '闭合符不得进 argv', '剥净' if ok2 else '混入'))
    bad += 0 if ok2 else 1
    print('结论：%s（%d 条断言，失败 %d）' % ('PASS' if not bad else 'FAIL', len(CASES) + 1, bad))
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser(description='文档读数守卫')
    ap.add_argument('--scan', action='store_true')
    ap.add_argument('--strict', action='store_true', help='未回源即退出码 1')
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.verify:
        ok, rows = verify()
        for h, st, why in rows:
            print('%s %s:%d %s' % (st, h['file'], h['line'], why))
        print('复算 %d 处：%s' % (len(rows), 'PASS' if ok else 'FAIL'))
        return 0 if ok else 3
    hits = scan()
    bad = [h for h in hits if not h['note']]
    print('断言式读数 %d 处，未回源 %d 处' % (len(hits), len(bad)))
    for h in bad:
        print('  %s:%d  %s' % (h['file'], h['line'], h['snippet']))
    for h in (h for h in hits if h['note']):
        print('  （已声明）%s:%d  %s' % (h['file'], h['line'], h['note'][:60]))
    return 1 if (bad and a.strict) else 0


if __name__ == '__main__':
    raise SystemExit(main())
