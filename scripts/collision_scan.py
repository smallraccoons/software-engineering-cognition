#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轮次号碰撞机检（R41）：判据量＝「同一轮次号对应多个不同主题的独立块」。

排除合法同号：
  - "（已归档...）" 指针占位（R12×4 等）——内容相同，非独立主题；
  - 带 -A/-B/-C 后缀的批次（R40-A 是同轮分批，语义上属 R40 子块）。

判红：同一裸号 R<n> / JR-<nnn> 出现 >=2 个主题不同的独立块 => 并发碰撞
（两个会话各写独立主题却拿到同一号，append-only 未丢行但"轮次号=唯一定位"语义失效）。

用法：python collision_scan.py [--root <dir>] [--json] [--selftest]
R44 增补：再查 append-only 取号注册表（领域+号码复合索引）——注册启用后的号码若未经
alloc_round 取号直接写台账，记「未取号写入」；同一 (kind,num) 被两次不同 token 分配记
「注册表单号重复」。退出码：0 无异常；1 检出（只报告，G31 硬门禁待 R2 故仅 WARN 级消费）。
R306 增补：条目号前沿对账——台账 N/M/D/C/R 条目号（锚行首，单源于 ledger_append）
> 注册表该 kind 最大已注册号且无 alloc 事件且无 gap_receipt => 「前沿缺口」。口径辨析：
naive floor 口径实测误伤 141 个历史未注册号（注册纪律后期才严，历史 append-only 不
追溯），不可行；前沿口径实测恰圈 R305 五号零误伤。R306 用户审视改造：条目号缺口无
侧册豁免通道（侧册豁免无结构无代价＝需求黑洞；缺口完全可知，属「可判但不可消除」
而非「不可知」）——唯一处置是开注册表 gap_receipt（root_cause/fix_reference/evidence
三要素强制，见 alloc_round.receipt_gap），收据每轮报数不许静默放行，且不推进前沿。
"""
import os, re, sys, json, io, argparse
from collections import defaultdict
from pathlib import Path

DEFAULT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
LEDGERS = ("audit-log.md", "growth-ledger.md", "joint-reviews.md")
# R50 外置后读治理账本真值，暖层指针不含轮次标题（读暖层会假绿）。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger_paths as _lp  # noqa: E402
# R306 前沿对账：条目号正则单源于 ledger_append（D-148 模式：委托单一真源，零双源——
# 本扫描器与写入器外键读同一正则，不再各读各的）。ledger_append 模块级仅 stdlib
# 导入（alloc_round/cognition_gate 均函数内惰性导入），无环。
import ledger_append as _la  # noqa: E402

# R306：前沿对账射程＝条目号五 kind（round/JR 由标题级 unregistered 体检管，不重复扫）。
ITEM_KINDS = ('N', 'M', 'D', 'C', 'R')
# 轮次标题：num = R99 / JR-021；suffix = -A/-B 分批（R40-A 合法）。
# 注意 '-A' 用显式连字符捕获，不能靠 \b（数字与 '-' 之间也成边界，会漏掉后缀）。
HDR = re.compile(r'^##\s*((?:JR-)?R\d+)(?:-([A-Z]))?(?=\s|[·:：]|$)[^\n]*$', re.M)


WAIVE_REL = os.path.join('archive', '.round-collisions-waived.json')


def load_waivers(root):
    """已人工确认的碰撞豁免。返回 {(round, file): why}。

    R239：机器能判「同号对应多个主题块」，判不了「是否同一会话续写」——
    后者是不可机判的语义边界。把界限诚实地放在数据里（逐条写理由+证据），
    比让扫描器猜（猜错就把真碰撞放走）或永久 WARN（WARN 等于没人看）都好。
    豁免**每轮报数**（waived_n），不许静默放行。
    """
    p = os.path.join(root, WAIVE_REL)
    try:
        d = json.load(io.open(p, encoding='utf-8')) or {}
    except (OSError, ValueError):
        return {}
    out = {}
    for w in d.get('waivers') or []:
        r, f = str(w.get('round') or ''), str(w.get('file') or '')
        if r and f:
            out[(r, f)] = str(w.get('why') or '')
    return out


def compute_item_gaps(ledger_texts, allocs, receipts):
    """R306 前沿对账（纯函数，可注入自证——M-159 模式）：
    台账条目号 > 注册表该 kind 最大已注册号，且无 alloc 事件，且无 gap_receipt
    => 前沿缺口。

    不变量（第一性）：台账每个条目号⇄注册表一条 alloc 事件（复式记账：每一边的
    引用都必须可核）。写入时预防＝ledger_append.check_numbers 外键（R305 已修窄正则）；
    本函数是事后检测层，抓「绕过写入器直接写台账」与「外键失效期」的分歧。

    口径辨析（2026-12-17 实测）：
    - naive floor 口径（>= min 已注册）会扫出 141 个历史未注册号——条目号注册纪律
      R44 后才严，历史行 append-only 不追溯改写，全量口径必 noisy，不可行；
    - 前沿口径（> max 已注册）实测恰圈 R305 五号（N-290/M-209/D-197/C-271/R-280），
      零历史误伤；
    - R306 用户审视改造：缺口处置从侧册豁免改为注册表 gap_receipt 消耗收据——
      缺口完全可知（根因已定位/修复已完成），属「可判但不可消除」而非「不可知」；
      侧册豁免无结构无代价＝需求黑洞，故豁免通道取消。收据是注册表永久记录（三
      要素强制），且**不推进前沿**（reg_max 只从 alloc 来）：开收据后新未注册号
      仍报缺口，收据本身每轮报数（即使前沿前进吞没该号，收据仍可见）。

    参数：ledger_texts {fname: text}；allocs {(kind, str(num)): (domain, token)}（来自
    registry_index）；receipts {(kind, int(num))}（来自 registry_index 的 gap_receipt
    收集）。返回 (gaps, receipted)，元素含 kind/num/id。
    """
    led = defaultdict(set)
    for _fname, text in ledger_texts.items():
        for m in _la.NUM_RE_ITEM.finditer(text):
            led[m.group(1)].add(int(m.group(2)))
    reg_max = {}
    for (kind, num) in allocs:
        if kind not in ITEM_KINDS:
            continue
        try:
            n = int(num)
        except (TypeError, ValueError):
            continue
        reg_max[kind] = max(reg_max.get(kind, 0), n)
    gaps, receipted = [], []
    for kind in ITEM_KINDS:
        rmax = reg_max.get(kind)
        if rmax is None:
            continue  # 该 kind 注册表无基线：不对账（防无基线全量历史误伤）
        for n in sorted(led.get(kind, ())):
            entry = {'kind': kind, 'num': n, 'id': '%s-%d' % (kind, n)}
            if (kind, n) in receipts:
                receipted.append(entry)  # 收据每轮报数：前沿前进吞没后仍可见，不静默
            elif n <= rmax or (kind, str(n)) in allocs:
                continue
            else:
                gaps.append(entry)
    return gaps, receipted


def topic_of(line):
    """取标题里的主题描述：去掉轮次号/日期/append-only 标记后的关键词，用于判异。"""
    t = line.lstrip('#').strip()
    t = re.sub(r'^(?:JR-)?R\d+[A-Z]?\s*[·:：]?\s*', '', t)
    t = re.sub(r'\d{4}-\d{2}-\d{2}', '', t)
    t = re.sub(r'（?append-only）?', '', t)
    t = re.sub(r'实跑登记|联合审|·', '', t)
    return re.sub(r'\s+', '', t).strip()


def registry_index(root):
    """读 append-only 取号注册表，形成 (域, 号码) 复合索引、重复分配体检与
    gap_receipt 收集（R306：收据是注册表永久记录，前沿对账消费）。"""
    p = os.path.join(root, 'archive', '.claims', 'allocations.jsonl')
    allocs, dup, receipts = {}, [], set()
    if not os.path.exists(p):
        return allocs, dup, receipts
    for ln in io.open(p, encoding='utf-8').read().splitlines():
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        if ev.get('event') == 'alloc':
            key = (ev.get('kind'), str(ev.get('num')))
            if key in allocs:
                if allocs[key] != (ev.get('domain'), ev.get('token')):
                    dup.append({'kind': ev.get('kind'), 'num': ev.get('num')})
                continue
            allocs[key] = (ev.get('domain'), ev.get('token'))
        elif ev.get('event') == 'gap_receipt':
            try:
                receipts.add((ev.get('kind'), int(ev.get('num'))))
            except (TypeError, ValueError):
                continue
    return allocs, dup, receipts


def scan(root):
    collisions = []
    # 判据量＝"同一台账文件内，同一轮次号出现多个不同主题的独立块"。
    # 跨台账同号是正常的（每本台账都记该轮），不算碰撞——M1 维度对齐。
    seen = defaultdict(list)  # (fname, num) -> [(topic, line)]
    allocs, index_dup, _receipts = registry_index(root)
    # 只对注册表启用之后的号码做"必须先取号"体检；历史行 append-only 不追溯改写。
    floor = {}
    for (kind, num) in allocs:
        try:
            n = int(num)
        except Exception:
            continue
        floor[kind] = min(floor.get(kind, n), n)
    unregistered = []
    for fname in LEDGERS:
        p = str(_lp.resolve(Path(root), fname))
        if not os.path.exists(p):
            continue
        kind = 'JR' if fname == 'joint-reviews.md' else 'round'
        for m in HDR.finditer(io.open(p, encoding='utf-8').read()):
            raw, suffix = m.group(1), m.group(2)
            line = m.group(0)
            if suffix:  # R40-A 分批后缀：合法
                continue
            if '已归档' in line or '轮转' in line:  # 归档指针占位：合法
                continue
            if raw.startswith('JR-'):
                kind, num = 'JR', str(int(raw[3:]))
            else:
                kind, num = 'round', str(int(raw[1:]))
            seen[(fname, raw)].append((topic_of(line), line[:90]))
            if kind in floor and int(num) >= floor[kind] and (kind, num) not in allocs:
                unregistered.append({'round': raw, 'file': fname, 'line': line[:90]})
    for (fname, num), entries in seen.items():
        topics = set(e[0] for e in entries)
        if len(entries) >= 2 and len(topics) >= 2:
            collisions.append({'round': num, 'file': fname, 'count': len(entries),
                               'topics': sorted(topics)[:4]})
    # R306 前沿对账：条目号（N/M/D/C/R）vs 注册表 alloc 事件（复用同一 allocs 索引）；
    # 处置通道＝注册表 gap_receipt 收据（无侧册豁免——R306 用户审视改造）。
    _texts = {}
    for fname in LEDGERS:
        p = str(_lp.resolve(Path(root), fname))
        if os.path.exists(p):
            _texts[fname] = io.open(p, encoding='utf-8').read()
    item_gaps, item_receipted = compute_item_gaps(_texts, allocs, _receipts)
    _wv = load_waivers(root)
    _hit = [{'round': c['round'], 'file': c['file']} for c in collisions
            if (c['round'], c['file']) in _wv]
    collisions = [c for c in collisions
                  if (c['round'], c['file']) not in _wv]
    return {'collisions': collisions, 'waived': _hit, 'waived_n': len(_hit),
            'unregistered': unregistered,
            'index_duplicates': index_dup, 'ledgers_scanned': list(LEDGERS),
            'item_gaps': item_gaps, 'item_receipted': item_receipted,
            'item_receipted_n': len(item_receipted)}


def selftest():
    """R306 注入自证（A3 模式：注入→必须报红；收据→归零且报数；收据不推进前沿）。

    四组断言：①前沿缺口必报（注入 N-4/M-7/R-9，注册 max 分别为 3/5/8）；
    ②正文中段交叉引用与已注册号不误抓（锚行首口径）；
    ③开收据后归零且报数（收据是注册表永久记录，三要素强制在开具端）；
    ④收据不推进前沿：开收据后新未注册号（N-5 > max=3）仍报缺口。
    """
    texts = {'growth-ledger.md': '**N-3（R100）**\n**N-4（R101）**\n**M-7（R101）**\n参见 N-2 的处置。\n',
             'audit-log.md': '**R-9（R101）**\n'}
    allocs = {('N', '3'): ('d', 't1'), ('N', '2'): ('d', 't0'),
              ('M', '5'): ('d', 't2'), ('R', '8'): ('d', 't3')}
    gaps, _receipted = compute_item_gaps(texts, allocs, set())
    got = sorted(g['id'] for g in gaps)
    assert got == ['M-7', 'N-4', 'R-9'], ('前沿缺口注入未报红', got)
    receipts = {('N', 4), ('M', 7), ('R', 9)}
    gaps2, receipted2 = compute_item_gaps(texts, allocs, receipts)
    assert gaps2 == [] and len(receipted2) == 3, ('收据后应归零且报数', gaps2, receipted2)
    texts2 = dict(texts)
    texts2['growth-ledger.md'] = texts['growth-ledger.md'] + '**N-5（R102）**\n'
    gaps3, _r3 = compute_item_gaps(texts2, allocs, receipts)
    assert [g['id'] for g in gaps3] == ['N-5'], ('收据不得推进前沿吞新缺口', gaps3)
    print('selftest: PASS — 注入报红 %s；收据后归零且报数 3；收据不推进前沿（N-5 仍报）；正文 N-2 与已注册 N-3 未误抓'
          % ','.join(got))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=DEFAULT_ROOT)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--selftest', action='store_true',
                    help='注入自证前沿对账逻辑（不读真实台账）')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    r = scan(os.path.normpath(a.root))
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print('轮次号碰撞扫描：%d 处；未取号写入：%d 处；注册表单号重复：%d 处；条目号前沿缺口：%d 处（收据 %d 处）'
              % (len(r['collisions']), len(r['unregistered']), len(r['index_duplicates']),
                 len(r['item_gaps']), r['item_receipted_n']))
        for c in r['collisions']:
            print('  %s ×%d [%s] 主题：%s' % (c['round'], c['count'], c['file'], ' / '.join(c['topics'])))
        for c in r['unregistered'][:10]:
            print('  未取号：%s [%s] %s' % (c['round'], c['file'], c['line'][:60]))
        for g in r['item_gaps'][:10]:
            print('  前沿缺口：%s 台账有而注册表无 alloc 事件（唯一处置＝开收据 alloc_round --receipt-gap）' % g['id'])
        for w in r['item_receipted'][:10]:
            print('  前沿收据：%s（三要素见注册表 gap_receipt 事件）' % w['id'])
    bad = (r['collisions'] or r['unregistered'] or r['index_duplicates']
           or r['item_gaps'])
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
