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
    """已人工确认的碰撞豁免。返回 {(round, file): {why, evidence, at, kind, review_at}}。

    R239：机器能判「同号对应多个主题块」，判不了「是否同一会话续写」——
    后者是不可机判的语义边界。把界限诚实地放在数据里（逐条写理由+证据），
    比让扫描器猜（猜错就把真碰撞放走）或永久 WARN（WARN 等于没人看）都好。
    豁免**每轮报数**（waived_n），不许静默放行。

    R494 豁免生命周期（用户审视「豁免不轻易」）：条目携带 review_at（应审
    轮次）——到期由 scan 计算 waived_review_due 交 gate 每轮报数（复审 keep
    顺延或撤销，撤销＝删条目、信号回归报数）；三要素（why/evidence/at）不全
    的条目由 scan 计算 waived_incomplete 单列（无结构无代价＝需求黑洞）。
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
            out[(r, f)] = {'why': str(w.get('why') or ''),
                           'evidence': str(w.get('evidence') or ''),
                           'at': str(w.get('at') or ''),
                           'kind': str(w.get('kind') or ''),
                           'review_at': str(w.get('review_at') or '')}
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


# R494 非实例修复（轮次标题收据消费）：与 R306 条目前沿同一哲学——未取号写入是
# 不可逆历史事实（标题已存在，append-only）：不伪造 alloc 历史（伪造即污染唯一
# 事实源），也不藏进侧册豁免（无结构无代价＝需求黑洞）；唯一处置＝注册表
# gap_receipt（三要素强制）。收据按 (kind,num) 匹配：JR- 前缀走 JR 族，裸号走
# round 族；畸形号留在未收据列（fail-closed，不吞进收据）。
def split_unregistered(unregistered, receipts):
    """纯函数：未取号轮次标题按收据分列。返回 (未收据, 已收据)。"""
    keep, receipted = [], []
    for u in unregistered or []:
        raw = str(u.get('round') or '')
        try:
            kind, num = ('JR', int(raw[3:])) if raw.startswith('JR-') else ('round', int(raw[1:]))
        except ValueError:
            keep.append(u)
            continue
        (receipted if (kind, num) in receipts else keep).append(u)
    return keep, receipted


def review_due(waivers, cur_round):
    """纯函数：豁免复审逾期判定（R494 豁免生命周期）。

    review_at 轮次 <= 当前轮 → 逾期（gate 每轮报数：复审 keep 顺延或撤销）。
    cur_round<=0（当前轮不可读）或 review_at 缺失/畸形 → 不判逾期（不造假
    结论；scan 返回 current_round=0，gate 可见「未算复审」的边界）。
    """
    if cur_round <= 0:
        return []
    due = []
    for (r, f), w in (waivers or {}).items():
        ra = str((w or {}).get('review_at') or '')
        try:
            n = int(ra.lstrip('Rr'))
        except ValueError:
            continue
        if n > 0 and n <= cur_round:
            due.append({'round': r, 'file': f, 'review_at': ra,
                        'current': 'R%d' % cur_round})
    return due


def topic_of(line):
    """取标题里的主题描述：去掉轮次号/日期/append-only 标记后的关键词，用于判异。"""
    t = line.lstrip('#').strip()
    t = re.sub(r'^(?:JR-)?R\d+[A-Z]?\s*[·:：]?\s*', '', t)
    t = re.sub(r'\d{4}-\d{2}-\d{2}', '', t)
    t = re.sub(r'（?append-only）?', '', t)
    t = re.sub(r'实跑登记|联合审|·', '', t)
    return re.sub(r'\s+', '', t).strip()


def index_events(events):
    """纯函数：取号事件流 → (复合索引, 重复分配, 缺口收据, alloc 痕迹)。

    R494 alloc 痕迹：每 (kind,num) 的 alloc 事件条数与是否全为 writer-backfill
    ——把「分配层抢号可见性」变成机检信号。结构论证：零取号被取号体检
    （unregistered，G31 硬判红）抓、多号异 token 被重复分配（index_dup，硬判红）
    抓，故存活的碰撞 WARN 必然对应单条注册形态；痕迹附在碰撞信号上，
    使豁免与复审可审计可复算，不再依赖叙事自证。
    """
    allocs, dup, receipts, trace = {}, [], set(), {}
    for ev in events:
        if ev.get('event') == 'alloc':
            key = (ev.get('kind'), str(ev.get('num')))
            t = trace.setdefault(key, {'n': 0, 'backfilled': True})
            t['n'] += 1
            if ev.get('note') != 'writer-backfill':
                t['backfilled'] = False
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
    return allocs, dup, receipts, trace


def registry_index(root):
    """读 append-only 取号注册表，形成 (域, 号码) 复合索引、重复分配体检、
    gap_receipt 收集（R306：收据是注册表永久记录，前沿对账消费）与 alloc
    痕迹（R494：见 index_events）。"""
    p = os.path.join(root, 'archive', '.claims', 'allocations.jsonl')
    if not os.path.exists(p):
        return {}, [], set(), {}
    events = []
    for ln in io.open(p, encoding='utf-8').read().splitlines():
        try:
            events.append(json.loads(ln))
        except Exception:
            continue
    return index_events(events)


def scan(root):
    collisions = []
    # 判据量＝"同一台账文件内，同一轮次号出现多个不同主题的独立块"。
    # 跨台账同号是正常的（每本台账都记该轮），不算碰撞——M1 维度对齐。
    seen = defaultdict(list)  # (fname, num) -> [(topic, line)]
    allocs, index_dup, _receipts, _trace = registry_index(root)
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
            # R494：碰撞信号附 alloc 痕迹（抢号可见性机检化，见 index_events）。
            try:
                _k, _n = ('JR', num[3:]) if num.startswith('JR-') else ('round', num[1:])
                _tr = _trace.get((_k, str(int(_n)))) or {'n': 0, 'backfilled': False}
            except ValueError:
                _tr = {'n': 0, 'backfilled': False}
            collisions.append({'round': num, 'file': fname, 'count': len(entries),
                               'topics': sorted(topics)[:4],
                               'alloc_events_n': _tr['n'],
                               'alloc_backfilled': _tr['backfilled']})
    # R306 前沿对账：条目号（N/M/D/C/R）vs 注册表 alloc 事件（复用同一 allocs 索引）；
    # 处置通道＝注册表 gap_receipt 收据（无侧册豁免——R306 用户审视改造）。
    _texts = {}
    for fname in LEDGERS:
        p = str(_lp.resolve(Path(root), fname))
        if os.path.exists(p):
            _texts[fname] = io.open(p, encoding='utf-8').read()
    item_gaps, item_receipted = compute_item_gaps(_texts, allocs, _receipts)
    # R494：轮次标题未取号按收据分列——收据过的不判红但每轮报数（同 item 族），
    # 未收据的留在 unregistered 受 G31 硬判红。收据不推进取号前沿：fresh_ids 只计
    # alloc 事件（alloc_round.selftest R494 案锁定），收据号不影响后续取号。
    unregistered, unreg_receipted = split_unregistered(unregistered, _receipts)
    _wv = load_waivers(root)
    _hit = []
    for c in collisions:
        _w = _wv.get((c['round'], c['file']))
        if _w:
            _hit.append({'round': c['round'], 'file': c['file'],
                         'review_at': _w.get('review_at', ''),
                         'at': _w.get('at', '')})
    collisions = [c for c in collisions
                  if (c['round'], c['file']) not in _wv]
    # R494 豁免生命周期与完整性：复审到期每轮报数（豁免不轻易：keep 或撤销）；
    # 三要素（why/evidence/at）不全单列（无结构无代价＝需求黑洞）。当前轮读
    # state.json（rotate_archive 同款读法）；不可读→current_round=0 不判逾期。
    _cur = 0
    try:
        _st = json.loads(io.open(os.path.join(str(root), 'state.json'),
                                 encoding='utf-8').read())
        _cur = int(str(_st.get('round') or '').lstrip('Rr') or 0)
    except Exception:
        _cur = 0
    _due = review_due(_wv, _cur)
    _incomplete = [{'round': r, 'file': f,
                    'missing': [k for k in ('why', 'evidence', 'at')
                                if not (w or {}).get(k)]}
                   for (r, f), w in _wv.items()
                   if any(not (w or {}).get(k) for k in ('why', 'evidence', 'at'))]
    return {'collisions': collisions, 'waived': _hit, 'waived_n': len(_hit),
            'waived_review_due': _due, 'waived_review_due_n': len(_due),
            'waived_incomplete': _incomplete, 'current_round': _cur,
            'unregistered': unregistered,
            'unreg_receipted': unreg_receipted,
            'unreg_receipted_n': len(unreg_receipted),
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
    # R494 轮次标题收据消费自证（与条目同型）：未收据必报；收据后移入已收据列且报数；
    # JR 族同形匹配；畸形号不吞进收据（fail-closed）。
    _unreg = [{'round': 'R492', 'file': 'audit-log.md', 'line': '## R492 审计'},
              {'round': 'R495', 'file': 'audit-log.md', 'line': '## R495 审计'},
              {'round': 'JR-260', 'file': 'joint-reviews.md', 'line': '## JR-260'},
              {'round': 'Rxyz', 'file': 'audit-log.md', 'line': '## Rxyz 坏号'}]
    keep1, rcpt1 = split_unregistered(_unreg, {('round', 492)})
    assert [u['round'] for u in rcpt1] == ['R492'], ('收据分列须命中 round-492', rcpt1)
    assert [u['round'] for u in keep1] == ['R495', 'JR-260', 'Rxyz'], ('未收据列须守恒且畸形号留在判红列', keep1)
    keep2, rcpt2 = split_unregistered(_unreg, set())
    assert len(keep2) == 4 and not rcpt2, ('无收据须全留判红列（不静默）', keep2, rcpt2)
    keep3, rcpt3 = split_unregistered(_unreg, {('round', 495), ('JR', 260)})
    assert [u['round'] for u in rcpt3] == ['R495', 'JR-260'], ('JR 族收据同形匹配', rcpt3)
    assert [u['round'] for u in keep3] == ['R492', 'Rxyz'], ('已收据一号一号，不吞其他号', keep3)
    # R494 豁免生命周期自证：alloc 痕迹（抢号可见性机检化）＋复审逾期判定＋
    # 三要素完整性。负例真开火：未到期不报；当前轮不可读不判逾期；缺要素单列。
    _evs = [{"event": "alloc", "kind": "round", "num": 493, "note": "writer-backfill"},
            {"event": "alloc", "kind": "round", "num": 494, "token": "t1", "domain": "d"},
            {"event": "alloc", "kind": "round", "num": 494, "token": "t2", "domain": "d"},
            {"event": "gap_receipt", "kind": "round", "num": 492}]
    _a, _dup, _rc, _tr = index_events(_evs)
    assert _tr[('round', '493')] == {'n': 1, 'backfilled': True}, ('单条补录痕迹识别', _tr)
    assert _tr[('round', '494')] == {'n': 2, 'backfilled': False}, ('多事件痕迹识别', _tr)
    assert len(_dup) == 1 and _dup[0]['num'] == 494, ('多号异token→重复分配', _dup)
    assert ('round', 492) in _rc, ('gap_receipt 收集不受重构影响', _rc)
    _wv2 = {('R493', 'growth-ledger.md'): {'review_at': 'R504', 'why': 'w', 'evidence': 'e', 'at': 'R494'},
            ('R40', 'audit-log.md'): {'review_at': 'R504', 'why': 'w', 'evidence': 'e', 'at': 'R239'},
            ('R151', 'growth-ledger.md'): {'why': 'w', 'evidence': 'e', 'at': 'R239'}}
    assert sorted(x['round'] for x in review_due(_wv2, 504)) == ['R40', 'R493'], ('复审逾期判定',)
    assert review_due(_wv2, 494) == [], ('未到期不报（不扰）',)
    assert review_due(_wv2, 0) == [], ('当前轮不可读→不判逾期（不造假结论）',)
    _inc2 = [{'round': r, 'file': f} for (r, f), w in _wv2.items()
             if any(not w.get(k) for k in ('why', 'evidence', 'at'))]
    assert _inc2 == [], ('三要素齐→不单列', _inc2)
    _wv3 = dict(_wv2)
    _wv3[('R9', 'x.md')] = {'why': 'w', 'evidence': '', 'at': 'R1'}
    _inc3 = sorted((r, f) for (r, f), w in _wv3.items()
                   if any(not w.get(k) for k in ('why', 'evidence', 'at')))
    assert _inc3 == [('R9', 'x.md')], ('缺要素须单列（无结构无代价＝需求黑洞）', _inc3)
    print('selftest: PASS — 注入报红 %s；收据后归零且报数 3；收据不推进前沿（N-5 仍报）；正文 N-2 与已注册 N-3 未误抓'
          % ','.join(got))
    print('selftest(R494): PASS — 轮次标题收据分列：命中/守恒/无收据全报/JR 同形/畸形号不吞')
    print('selftest(R494-waiver): PASS — alloc 痕迹单条/多事件识别；复审逾期判定/未到期不报/轮不可读不判；三要素缺则单列')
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
        print('轮次号碰撞扫描：%d 处；未取号写入：%d 处（收据 %d 处）；注册表单号重复：%d 处；条目号前沿缺口：%d 处（收据 %d 处）'
              % (len(r['collisions']), len(r['unregistered']), r.get('unreg_receipted_n', 0),
                 len(r['index_duplicates']), len(r['item_gaps']), r['item_receipted_n']))
        for c in r['collisions']:
            print('  %s ×%d [%s] 主题：%s' % (c['round'], c['count'], c['file'], ' / '.join(c['topics'])))
        for c in r['unregistered'][:10]:
            print('  未取号：%s [%s] %s' % (c['round'], c['file'], c['line'][:60]))
        for u in r.get('unreg_receipted', [])[:10]:
            print('  轮次标题收据：%s [%s]（三要素见注册表 gap_receipt 事件，每轮报数不静默）'
                  % (u['round'], u['file']))
        for g in r['item_gaps'][:10]:
            print('  前沿缺口：%s 台账有而注册表无 alloc 事件（唯一处置＝开收据 alloc_round --receipt-gap）' % g['id'])
        for w in r['item_receipted'][:10]:
            print('  前沿收据：%s（三要素见注册表 gap_receipt 事件）' % w['id'])
    bad = (r['collisions'] or r['unregistered'] or r['index_duplicates']
           or r['item_gaps'])
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
