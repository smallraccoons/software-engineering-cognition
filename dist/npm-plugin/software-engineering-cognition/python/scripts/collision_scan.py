#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轮次号碰撞机检（R41）：判据量＝「同一轮次号对应多个不同主题的独立块」。

排除合法同号：
  - "（已归档...）" 指针占位（R12×4 等）——内容相同，非独立主题；
  - 带 -A/-B/-C 后缀的批次（R40-A 是同轮分批，语义上属 R40 子块）。

判红：同一裸号 R<n> / JR-<nnn> 出现 >=2 个主题不同的独立块 => 并发碰撞
（两个会话各写独立主题却拿到同一号，append-only 未丢行但"轮次号=唯一定位"语义失效）。

用法：python collision_scan.py [--root <dir>] [--json]
R44 增补：再查 append-only 取号注册表（领域+号码复合索引）——注册启用后的号码若未经
alloc_round 取号直接写台账，记「未取号写入」；同一 (kind,num) 被两次不同 token 分配记
「注册表单号重复」。退出码：0 无异常；1 检出（只报告，G31 硬门禁待 R2 故仅 WARN 级消费）。
"""
import os, re, sys, json, io, argparse
from collections import defaultdict
from pathlib import Path

DEFAULT_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
LEDGERS = ("audit-log.md", "growth-ledger.md", "joint-reviews.md")
# R50 外置后读治理账本真值，暖层指针不含轮次标题（读暖层会假绿）。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger_paths as _lp  # noqa: E402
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


def topic_of(line):
    """取标题里的主题描述：去掉轮次号/日期/append-only 标记后的关键词，用于判异。"""
    t = line.lstrip('#').strip()
    t = re.sub(r'^(?:JR-)?R\d+[A-Z]?\s*[·:：]?\s*', '', t)
    t = re.sub(r'\d{4}-\d{2}-\d{2}', '', t)
    t = re.sub(r'（?append-only）?', '', t)
    t = re.sub(r'实跑登记|联合审|·', '', t)
    return re.sub(r'\s+', '', t).strip()


def registry_index(root):
    """读 append-only 取号注册表，形成 (域, 号码) 复合索引与重复分配体检。"""
    p = os.path.join(root, 'archive', '.claims', 'allocations.jsonl')
    allocs, dup = {}, []
    if not os.path.exists(p):
        return allocs, dup
    for ln in io.open(p, encoding='utf-8').read().splitlines():
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        if ev.get('event') != 'alloc':
            continue
        key = (ev.get('kind'), str(ev.get('num')))
        if key in allocs:
            if allocs[key] != (ev.get('domain'), ev.get('token')):
                dup.append({'kind': ev.get('kind'), 'num': ev.get('num')})
            continue
        allocs[key] = (ev.get('domain'), ev.get('token'))
    return allocs, dup


def scan(root):
    collisions = []
    # 判据量＝"同一台账文件内，同一轮次号出现多个不同主题的独立块"。
    # 跨台账同号是正常的（每本台账都记该轮），不算碰撞——M1 维度对齐。
    seen = defaultdict(list)  # (fname, num) -> [(topic, line)]
    allocs, index_dup = registry_index(root)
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
    _wv = load_waivers(root)
    _hit = [{'round': c['round'], 'file': c['file']} for c in collisions
            if (c['round'], c['file']) in _wv]
    collisions = [c for c in collisions
                  if (c['round'], c['file']) not in _wv]
    return {'collisions': collisions, 'waived': _hit, 'waived_n': len(_hit),
            'unregistered': unregistered,
            'index_duplicates': index_dup, 'ledgers_scanned': list(LEDGERS)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=DEFAULT_ROOT)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    r = scan(os.path.normpath(a.root))
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print('轮次号碰撞扫描：%d 处；未取号写入：%d 处；注册表单号重复：%d 处'
              % (len(r['collisions']), len(r['unregistered']), len(r['index_duplicates'])))
        for c in r['collisions']:
            print('  %s ×%d [%s] 主题：%s' % (c['round'], c['count'], c['file'], ' / '.join(c['topics'])))
        for c in r['unregistered'][:10]:
            print('  未取号：%s [%s] %s' % (c['round'], c['file'], c['line'][:60]))
    bad = r['collisions'] or r['unregistered'] or r['index_duplicates']
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
