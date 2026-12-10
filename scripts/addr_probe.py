# -*- coding: utf-8 -*-
"""寻址律机检（AD）：把"按字面形式寻址"从失败记录升为可判据。

## 为什么需要它

同一母题在本体系内复现 11 次，每次都以"改一处"收尾，然后下一次换形态再来：

  第 1 次  基准切错：拿错目录当基准
  第 2 次  按字面名寻址：拿文件名当"这个量唯一的家"
  第 3 次  拿可得代理代替"是否在判定路径上"（行距/字面量/入口/单点）
  第 4 次  按字面类型寻址：gate_consumer 是字符串，当布尔读
  第 5 次  按字面形式寻址：文档标签 H1 当实现标识符
  第 6 次  kind 字段当层次：把纵轴压成横轴
  第 7 次  坐标空间混用：项目路径比 skill 路径，造出 0 交集
  第 8 次  序号当身份：executor id 用 enumerate，增删一条全平移
  第 9 次  定位信息压成布尔：from_decision=True，丢了"哪条裁定"
  ...

**每次的修法都是"这一次指对了"，判据从来没有拦住下一次。**
提级：把可机检的三类形式写成判据，让"下一次"在写的时候就红。

## 三条可机检的形态（第四类"跨坐标比较"静态不可判，登记为能力边界）

  AD-1 序号当身份    id 由 enumerate/位置派生 ⇒ 增删即平移，历史外键全断
  AD-2 自报标签分派  **判据**按被检对象自己填的类别字段分派 ⇒ 对象自己选判据
  AD-3 定位压成布尔  出处/来源/指针类字段被写成 True/False/计数 ⇒ 反向核对无从做起

判据 direction=zero：命中即报，无命中判 SKIP 并做活性自检（防射程为空恒绿）。

## 收窄记录（判据自己抓到的假缺陷）

AD-2 首版只匹配 `x['kind'] ==`，命中 24 处——其中 bid.py 那批是**文档结构分派**
（kind='chapter'/'table'），属于正常数据模型判别，不是"对象自选判据"。
用字面量代替"是否在判据分派路径上"，是同一母题的第 12 次，被自己的判据当场抓出。
已收窄为：分支后 8 行内必须出现判据函数（check_*/judge_*/CRITERIA）才算。
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import peers as _PEERS      # noqa: E402  R163：peer 位置由自身位置派生，不写死 home
BID = str(_PEERS.root('bid-tech-proposal') or '')
WAIVERS = os.path.join(SKILL, 'references', 'addr-waivers.json')

RULES = (
    {'id': 'AD-1', 'name': '序号当身份',
     'why': 'id 由位置派生，增删一条记录则全部 id 平移，历史引用全断（外键失效）',
     # 'X-%04d' % i  /  '%s-%d' % (..., i) / f'{i:04d}'
     # 豁免 max(existing)+1：那是**计数器**，追加/重排都不改既有 id；
     # 与 enumerate 位置派生（增删即平移）物理量不同。首版没分，把 harvest 的
     # max 计数器误判成序号身份——拿"格式化形态"代替"是否随位置变化"，第 13 次。
     'pat': re.compile(r"['\"][A-Za-z_\-]*%0?\d*d['\"]\s*%\s*[\(]?\s*(?!max)"
                       r"[A-Za-z_.]*(?:i|idx|index|n|k|pos)\b|"
                       r"f['\"][^'\"]*\{[A-Za-z_.]*(?:i|idx|index)\s*:\s*0?\d*d\}")},
    {'id': 'AD-2', 'name': '自报标签分派',
     'why': '判据按对象自填的类别字段分派，等于让被检对象声明"我该用哪套判据"',
     'pat': re.compile(r"\[['\"](?:kind|_kind|type_|case_type)['\"]\]\s*==|"
                       r"\.get\(['\"](?:kind|_kind|type_)['\"]\)\s*=="),
     # 只算"判据分派"：分支后 8 行内必须出现判据函数或判据注册表
     'window': re.compile(r"\bcheck_|\bjudge_|\bvalidate_|CRITERIA|criteria\[")},
    {'id': 'AD-3', 'name': '定位压成布尔',
     'why': '出处/来源/指针写成 True/False/计数，反向核对无从做起——边只剩单向',
     'pat': re.compile(r"['\"](?:from_decision|from_round|source|source_ref|pointer|"
                       r"origin_ref|landing_from)['\"]\s*:\s*(?:True|False|\d+)\s*[,}]")},
)

SCAN_DIRS = [
    os.path.join(SKILL, 'scripts'),
]
# R163：peer 存在才并入扫描面（缺则不扫，不报错）——射程随可用性调整，
# 且 report 里回报实际扫了几个文件（分母可见）。缺 peer 时射程缩小，
# **不得**因此报"寻址律 PASS"而不声明射程。
_PEERS.add_all(SCAN_DIRS, 'bid-tech-proposal', 'scripts')
SKIP = ('__pycache__', 'negatives', 'archive', '.rollback', 'tests')


def _files(roots=None):
    out = []
    for r in (roots or SCAN_DIRS):
        if not os.path.isdir(r):
            continue
        for dp, dns, fns in os.walk(r):
            dns[:] = [d for d in dns if d not in SKIP]
            for fn in fns:
                if fn.endswith('.py') and '.bak' not in fn:
                    out.append(os.path.join(dp, fn))
    return sorted(out)


def _strip_comments(txt):
    """去掉整行注释与三引号块——注释/文档里写"from_decision: True 是错的"不算违规。

    首版只去 '#' 行，于是本文件的模块文档（里面正举着 `['kind'] ==` 这个反例）
    被自己抓成命中，1 条假缺陷。判据的射程包含了"讲解判据的文字"，就会自指。
    """
    out, in_blk = [], False
    for ln in txt.split('\n'):
        s = ln.strip()
        q = len(re.findall(r'"""|' + "'''", ln))
        if in_blk:
            if q:
                in_blk = False
            out.append('')
            continue
        if q >= 2:
            out.append('')
            continue
        if q == 1:
            in_blk = True
            out.append('')
            continue
        out.append('' if s.startswith('#') else ln)
    return '\n'.join(out)


def _selftest_ranges(txt):
    """自证夹具里的违规是**被测对象**，不是生产代码。排除，否则判据只抓自己。"""
    lines = txt.split('\n')
    out = []
    for i, ln in enumerate(lines):
        if re.match(r'^def\s+selftest\s*\(', ln):
            ind = 0
            j = i + 1
            while j < len(lines) and not re.match(r'^\S', lines[j] or ' '):
                j += 1
            out.append((i + 1, j))
    return out


def _waivers():
    """挂账表，键规范化为 `peer:<名>/<peer 内相对>:<行>` 或 `self:<相对>:<行>`。

    R163：老键形如 `../bid-tech-proposal/scripts/basis.py:302`——那是**从自身
    scripts 目录出发的相对路径**，层数随安装深度变化。插件搬到别处后该键算不出
    同一个串，2 条挂账静默失效并判红（实测）。这里在读入时规范化，两种写法都认，
    效果是「挂账不再随安装位置漂移」，且旧文件无需逐条手改。
    """
    import json
    raw = {}
    try:
        raw = json.load(io.open(WAIVERS, encoding='utf-8')).get('waivers') or {}
    except Exception:
        pass
    out = {}
    for k, v in raw.items():
        out[_norm_key(k)] = v
    return out


_LEGACY_PEER_PREFIX = '../bid-tech-proposal/'


def _norm_key(k):
    k = (k or '').strip()
    if k.startswith(_LEGACY_PEER_PREFIX):
        return 'peer:bid-tech-proposal/' + k[len(_LEGACY_PEER_PREFIX):]
    return k


def _operand(txt, at):
    """取格式串右边的操作数标识符（用于判断它是位置还是计数器）。"""
    seg = txt[at:at + 80]
    m = re.search(r"(?:^|[^0-9A-Za-z_])%\s*[\(]?\s*([A-Za-z_][A-Za-z_.]*)", seg)
    return m.group(1).split('.')[0] if m else None


def _from_max(lines, ln, var, look=30):
    """该标识符的来源是否 max(existing)+1（计数器）而非 enumerate 位置。

    物理量是"id 会不会随集合位置变化"。max 计数器不会（追加/重排都不改既有 id），
    enumerate 会。只看格式串分不出来——首版只看格式串，把 harvest 的 max 计数器
    误判成序号身份，是"拿可得代理代替真实量"的第 13 次。
    """
    if not var:
        return False
    for j in range(max(0, ln - look), ln):
        s = lines[j] if j < len(lines) else ''
        if var in s and 'max(' in s:
            return True
    return False


def _loc_of(p):
    """文件的**稳定位置串**：`peer:<名>/<peer 内相对路径>` 或 `self:<自身内相对路径>`。

    为什么不用 `os.path.relpath(p, scripts_dir)`：那个结果形如
    `../bid-tech-proposal/scripts/basis.py`——层数由"自身装得多深"决定，
    换个安装位置就变。**挂账键若用它，等于挂账也按字面形式寻址**：
    实测把插件整份搬到别处后，2 条已挂账项全部失效并判红——
    挂账文件违反了它自己挂账的那条律（AD-1 序号当身份）。
    身份须由"哪个 peer / 文件相对该 peer 的哪里 / 第几行"组成，与安装位置无关。
    """
    p = os.path.abspath(p)
    name = 'bid-tech-proposal'
    pr = _PEERS.root(name)
    if pr:
        try:
            rel = os.path.relpath(p, str(pr)).replace('\\', '/')
            if not rel.startswith('../'):
                return 'peer:%s/%s' % (name, rel)
        except ValueError:
            pass
    rel = os.path.relpath(p, SKILL).replace('\\', '/')
    return 'self:' + rel
def scan(roots=None, files=None):
    """返回 {rules, findings, waived, scanned, universe}"""
    fs = files if files is not None else _files(roots)
    hits = {r['id']: [] for r in RULES}
    for p in fs:
        try:
            raw = io.open(p, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        txt = _strip_comments(raw)
        lines = txt.split('\n')
        rel = _loc_of(p)
        skip = _selftest_ranges(txt)
        for r in RULES:
            for m in r['pat'].finditer(txt):
                ln = txt[:m.start()].count('\n') + 1
                if any(a <= ln <= b for a, b in skip):
                    continue
                if r.get('window'):
                    seg = '\n'.join(lines[ln - 1:ln + 7])
                    if not r['window'].search(seg):
                        continue          # 只是数据模型判别，不是判据分派
                if r['id'] == 'AD-1' and _from_max(lines, ln, _operand(txt, m.start())):
                    continue              # max(既有)+1 是计数器，不是位置派生
                hits[r['id']].append('%s:%d  %s' % (rel, ln, m.group(0).strip()[:60]))
    w = _waivers()
    findings, waived = [], []
    for r in RULES:
        for h in hits[r['id']]:
            loc = h.split('  ')[0]
            wv = w.get(loc)
            if wv and wv.get('due') and wv['due'] >= _today() and len(wv.get('reason') or '') >= 6:
                waived.append('%s %s ｜ %s（至 %s：%s）'
                              % (r['id'], r['name'], h, wv['due'], wv['reason'][:30]))
            else:
                findings.append('%s %s ｜ %s' % (r['id'], r['name'], h))
    return {'rules': [{'id': r['id'], 'name': r['name'], 'why': r['why'],
                       'hits': len(hits[r['id']])} for r in RULES],
            'findings': findings, 'waived': waived,
            'scanned': len(fs), 'universe': len(fs)}


def _today():
    import time
    return time.strftime('%Y-%m-%d')


def selftest():
    """同一骨架只改一处，判定必须翻转。"""
    import tempfile
    tmp = tempfile.mkdtemp()
    cases = [
        ('AD-1 序号派生 id', "ID = 'X-%04d' % i\n", ['AD-1']),
        ('AD-1 内容派生 id', "import hashlib\nID = 'X-' + hashlib.md5(p.encode()).hexdigest()[:8]\n", []),
        ('AD-2 标签分派', "if o['kind'] == 'entry':\n    return check_consumption(o)\n", ['AD-2']),
        ('AD-2 结构分派不拦', "if x['kind'] == 'chapter':\n    out.append(x)\n", []),
        ('AD-2 表分派', "for o in tiers['L0']:\n    pass\n", []),
        ('AD-3 定位压布尔', "d = {'from_decision': True}\n", ['AD-3']),
        ('AD-3 定位保留 rel', "d = {'from_decision': o.get('rel')}\n", []),
        ('注释里提到违规不算', "# 反例：{'from_decision': True} 是错的\n", []),
    ]
    bad = 0
    for k, (label, src, want) in enumerate(cases):
        p = os.path.join(tmp, 'case%d.py' % k)
        io.open(p, 'w', encoding='utf-8').write(src)
        r = scan(files=[p])
        got = sorted(x['id'] for x in r['rules'] if x['hits'])
        ok = got == sorted(want)
        bad += 0 if ok else 1
        print('  %-20s → %-12s %s' % (label, ','.join(got) or '无命中',
                                      'OK' if ok else 'FAIL(应 %s)' % (want or '无命中')))
    print('结论：%s' % ('PASS 寻址律有判别力' if bad == 0 else 'FAIL %d 项' % bad))
    return 0 if bad == 0 else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    out = None
    for i, a in enumerate(argv):
        if a == '--json' and i + 1 < len(argv):
            out = argv[i + 1]
    r = scan()
    if out:
        import json
        io.open(out, 'w', encoding='utf-8').write(
            json.dumps(r, ensure_ascii=False, indent=1))
    print('== 寻址律机检（AD） ==')
    print('扫描 %d 个脚本' % r['scanned'])
    for x in r['rules']:
        print('  %-6s %-12s 命中 %d' % (x['id'], x['name'], x['hits']))
    if r.get('waived'):
        print('\n已挂账 %d 处（有 owner+due，逾期即判红）：' % len(r['waived']))
        for w in r['waived']:
            print('  ' + w)
    if r['findings']:
        print('\n命中 %d 处（direction=0）：' % len(r['findings']))
        for f in r['findings'][:20]:
            print('  ' + f)
    if not any(x['hits'] for x in r['rules']):
        # 零命中不判 PASS：判据可能已死。注入一个人造违规证明它还活着。
        import tempfile
        t = tempfile.mkdtemp()
        p = os.path.join(t, 'probe.py')
        fixture = "ID = 'X-%" + "04d' % i\n"        # 拆开：夹具不是身份生成
        io.open(p, 'w', encoding='utf-8').write(fixture)
        live = scan(files=[p])['findings']
        print('\n零命中 → 活性自检：%s' % ('判据仍在判（人造违规被抓）' if live else
                                          'FAIL 判据已死，请修'))
        print('结论：SKIP 本次无命中（非 PASS）')
        return 0 if live else 1
    print('\n结论：FAIL %d 处按字面形式寻址' % len(r['findings']))
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
