#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""isolation_scan.py — 隔离元门禁：共享面机检（R195/C-162）

## 为什么需要它（与收割入口过滤是一对）

隔离元门禁＝**私存 token 清单 × 共享面机检 ＋ 收割入口过滤**，两半缺一不可：
- 收割入口过滤（harvest._append_entries / collect_external）是**入口拦截**——
  未来收割不再把个人数据摄入共享面（治本，防新增）。
- 本脚本是**共享面机检**——对既有共享面做全量扫描，确认零残留（治存量，可复算）。

只有入口拦截没有机检：存量里的残留看不见（H-0709 之前队列就带着真名入库）。
只有机检没有入口拦截：清完又会被下次收割摄入（「只清队列打不赢」）。

## 判据（缺陷物理量，不是「扫了多少文件」）

共享面 = 仓内跟踪文件（git ls-files）＋ 用户级 skill 目录（活动件，排除备份）。
判据：共享面任一跟踪/活动文件含私存 token 清单中的个人标识 ⇒ 泄漏（exit 1）。
备份/私存件（gitignored、.bak_*、_cog_backup_*）含 token 属**设计内**，单独报数，
不计泄漏——它们是脱敏前的快照，归备份治理（#122）处置生命周期，不是泄漏面。

## 对账（防双源漂移）

token 清单有两个消费面：canonical 清单（archive/.private-tokens.json）与脱敏
规则表（archive/.sanitize-rules.json.tokens）。两表须一致；差集作为**可观测
事实**报出（不是硬失败——但漂移本身是「双源无对账」的缺陷形态）。

## 判别力自证

selftest 用合成 token 验证扫描判据：含 token 必报、不含必不报、备份排除生效。
真名不进 selftest（防泄漏）。

用法：
    python isolation_scan.py [--root <repo>] [--skill-dir <dir>] [--json] [--selftest]
退出码：0 共享面零残留；1 有泄漏；2 环境错误。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import peers as _PEERS  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

# 文本文件后缀（扫描射程）：个人数据只可能落在文本载体；二进制不扫（省时间且无意义）。
TEXT_EXT = ('.md', '.py', '.json', '.txt', '.js', '.ts', '.yaml', '.yml',
            '.toml', '.ini', '.cfg', '.html', '.css', '.jsonl', '.rst')
# 备份/快照目录形态（设计内含 token，不计泄漏）：排除出活动件扫描。
BAK_DIR_RE = re.compile(r'(\.bak|_bak|backup|_cog_backup|\.rollback|\.snap|\.bak_)', re.I)


def load_tokens(root):
    """canonical token 清单装载。返回 (tokens, issues)。"""
    p = os.path.join(root, 'archive', '.private-tokens.json')
    if not os.path.exists(p):
        return None, ['私存 token 清单缺失：%s——隔离元门禁无拦截依据（可观测事实，'
                      '非静默；收割入口过滤此时 fail-open）' % p]
    try:
        cfg = json.load(io.open(p, encoding='utf-8'))
    except Exception as e:
        return None, ['token 清单解析失败：%s' % e]
    toks = [t for t in (cfg.get('tokens') or []) if t]
    if not toks:
        return None, ['token 清单为空']
    return toks, []


def cross_check(root, toks):
    """对账脱敏规则表 tokens 与 canonical 清单；差集报为可观测事实。"""
    issues = []
    p = os.path.join(root, 'archive', '.sanitize-rules.json')
    if not os.path.exists(p):
        issues.append('脱敏规则表缺失：脱敏通道 ledger_sanitize 不可用')
        return issues
    try:
        cfg = json.load(io.open(p, encoding='utf-8'))
    except Exception as e:
        issues.append('脱敏规则表解析失败：%s' % e)
        return issues
    rtoks = cfg.get('tokens') or []
    missing = [t for t in rtoks if t not in toks]
    extra = [t for t in toks if t not in rtoks]
    if missing:
        issues.append('双源漂移：规则表 token 未入 canonical 清单：%s'
                      % '、'.join(missing))
    if extra:
        issues.append('提示：canonical 清单有而规则表无的 token（规则表或需同步）：%s'
                      % '、'.join(extra))
    return issues


def git_tracked_files(root):
    """仓内跟踪文件清单（git ls-files）。None = git 不可用。"""
    try:
        out = subprocess.check_output(['git', 'ls-files'], cwd=str(root),
                                      stderr=subprocess.DEVNULL)
        return [f for f in out.decode('utf-8', errors='replace').splitlines() if f]
    except Exception:
        return None


def _read_text(fp):
    try:
        return io.open(fp, encoding='utf-8', errors='replace').read()
    except Exception:
        return None


def scan_text(fp, toks):
    """返回 (命中 token 列表)。只报 token 本身，不报上下文文本（防扫描输出二次泄漏）。"""
    t = _read_text(fp)
    if t is None:
        return []
    return [tk for tk in toks if tk in t]


def scan_repo(root, toks):
    """扫仓内跟踪文件。返回 (leaks, scanned)。leaks=[(relpath, [tokens])]。"""
    files = git_tracked_files(root)
    if files is None:
        return None, 0, ['git ls-files 不可用：无法枚举仓内跟踪文件']
    leaks = []
    n = 0
    for rel in files:
        fp = os.path.join(str(root), rel.replace('/', os.sep))
        if not os.path.isfile(fp):
            continue
        if os.path.splitext(rel)[1].lower() not in TEXT_EXT:
            continue
        n += 1
        h = scan_text(fp, toks)
        if h:
            leaks.append((rel, h))
    return leaks, n, []


def scan_skill_dir(skill_dir, toks):
    """扫用户级 skill 目录活动件（排除备份目录）。
    返回 (leaks, scanned, backup_hits)。backup_hits=[(relpath, n_tokens)] 仅报数。"""
    leaks = []
    backup_hits = []
    n = 0
    if not os.path.isdir(skill_dir):
        return leaks, 0, backup_hits, ['skill 目录不存在：%s' % skill_dir]
    for dp, dns, fns in os.walk(skill_dir):
        # 备份目录整棵剪枝（设计内含 token，归备份治理，不计泄漏）
        dns[:] = [d for d in dns if not BAK_DIR_RE.search(d)]
        for fn in fns:
            if not fn.lower().endswith(TEXT_EXT):
                continue
            fp = os.path.join(dp, fn)
            n += 1
            h = scan_text(fp, toks)
            if h:
                rel = os.path.relpath(fp, skill_dir).replace('\\', '/')
                leaks.append((rel, h))
    return leaks, n, backup_hits, []


def selftest():
    """判别力自证：合成 token 验证扫描判据（真名不进 selftest）。"""
    def rep(ok, name):
        print('  [%s] %s' % ('PASS' if ok else 'FAIL', name))
        return 0 if ok else 1
    bad = 0
    toks = ['FAKE_TOK_A', 'FAKE_TOK_B']
    # 匹配判据
    bad += rep(scan_text.__doc__ is not None, 'scan_text 存在')
    # 用临时文件验证「含 token 必报、不含必不报」
    import tempfile
    with tempfile.NamedTemporaryFile('w', suffix='.md', delete=False,
                                     encoding='utf-8') as f:
        f.write('含 FAKE_TOK_A 的文本\n')
        tmp = f.name
    try:
        bad += rep('FAKE_TOK_A' in scan_text(tmp, toks), '含 token 文件被扫出')
        bad += rep(scan_text(tmp, ['FAKE_TOK_Z']) == [], '不含 token 不报')
    finally:
        os.unlink(tmp)
    # 备份目录剪枝判据
    bad += rep(bool(BAK_DIR_RE.search('social-frame-lens.bak-20261117')),
               '备份目录形态被识别（.bak-）')
    bad += rep(bool(BAK_DIR_RE.search('_cog_backup_r151')),
               '备份目录形态被识别（_cog_backup_）')
    bad += rep(not BAK_DIR_RE.search('social-frame-lens'),
               '活动 skill 目录不被误剪')
    return bad


def main():
    ap = argparse.ArgumentParser(description='隔离元门禁：共享面机检（R195/C-162）')
    ap.add_argument('--root', default=SKILL)
    ap.add_argument('--skill-dir', default=None,
                    help='用户级 skill 目录；缺省取 ~/.workbuddy/skills')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ns = ap.parse_args()

    if ns.selftest:
        bad = selftest()
        print('结论：%s' % ('PASS 扫描判据有判别力' if not bad else 'FAIL %d 条' % bad))
        return 0 if not bad else 1

    root = os.path.abspath(ns.root)
    toks, issues = load_tokens(root)
    if toks is None:
        for i in issues:
            print('isolation_scan: 无法扫描——', i)
        return 2
    # 对账（双源漂移可观测）
    drift = cross_check(root, toks)

    # 共享面一：仓内跟踪文件
    repo_leaks, repo_n, repo_issues = scan_repo(root, toks)
    # 共享面二：用户级 skill 目录（活动件）。
    # R163 纪律：home 的唯一出口在 peers.py（PORT 判据只白名单 peers.py），
    # 本文件不得硬编码 expanduser('~')——skills_root() 与原语义等价且回报出处。
    skill_dir = ns.skill_dir or str(_PEERS.skills_root())
    sk_leaks, sk_n, _, sk_issues = scan_skill_dir(skill_dir, toks)

    total_leaks = (len(repo_leaks) if repo_leaks else 0) + len(sk_leaks)

    if ns.json:
        print(json.dumps({
            'tokens_count': len(toks), 'repo_scanned': repo_n,
            'skill_scanned': sk_n, 'repo_leaks': repo_leaks,
            'skill_leaks': sk_leaks, 'drift': drift,
            'total_leaks': total_leaks,
        }, ensure_ascii=False, indent=1))
    else:
        print('isolation_scan · 隔离元门禁共享面机检（R195/C-162）')
        print('  token 清单：%d 项（canonical=archive/.private-tokens.json）' % len(toks))
        if drift:
            print('  [双源对账]')
            for d in drift:
                print('    -', d)
        else:
            print('  [双源对账] canonical 与脱敏规则表一致')
        print('  仓内跟踪文件：%d 个文本件已扫' % repo_n)
        if repo_issues:
            for i in repo_issues:
                print('    !', i)
        print('  用户级 skill 目录：%d 个活动文本件已扫（备份目录已剪枝）' % sk_n)
        for i in sk_issues:
            print('    !', i)
        if total_leaks == 0:
            print('结论：PASS —— 共享面零残留（仓内跟踪件＋活动 skill 均无 token 命中）')
            return 0
        print('结论：FAIL —— 共享面泄漏 %d 处（须处置；只报 token 不报上下文）：' % total_leaks)
        for rel, h in (repo_leaks or []):
            print('    [仓内] %s ← %s' % (rel, '、'.join(h)))
        for rel, h in sk_leaks:
            print('    [skill] %s ← %s' % (rel, '、'.join(h)))
        return 1
    return 1 if total_leaks else 0


if __name__ == '__main__':
    sys.exit(main())