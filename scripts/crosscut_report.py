#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""crosscut_report · 把 .crosscut-mining.json 渲染成可查看的 HTML 清单（R329）。

用途：用户要"能查看的横跨元机制挖掘与落地列表"。报告是**派生件**——
数据全部来自权威清单 JSON，不硬编码，源变则重跑本脚本即更新。
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import paths as _P
    ENG = Path(str(_P.eng()))
except Exception:
    ENG = HERE.parent

SRC = ENG / "archive/.crosscut-mining.json"
# H1 反例：宿主投影位置不得写死在本脚本里（脚本是载荷，会被装到任意宿主）。
# 默认输出到工程根（paths.eng() 动态解析），用户可见位置用 --out 显式指定。
DEFAULT_OUT = ENG / "横跨元机制挖掘与落地清单.html"

AXIS_CN = {
    "say_do": "声明↔执行（知行合一）",
    "presence_consume": "在场↔消费（载体/守卫/援引）",
    "source_derived": "源↔派生（副本/投影/同步）",
    "trigger_dispose": "暴露↔处置（WARN/出口/收束）",
    "scope_cover": "射程↔覆盖（域/抽样/完备）",
    "constrain_free": "约束↔豁免（判红/降级/宽）",
}


def esc(x):
    return html.escape(str(x))


def build_html(d):
    axes = d.get("protocol", {}).get("direction_axes") or []
    lines = d.get("axis_clusters") or []
    surfaces = d.get("surfaces") or []
    leaps = d.get("leap_candidates") or []
    disc = d.get("discovered") or []

    n_line_cov = sum(1 for c in lines if c.get("status") == "covered")
    n_line_gap = sum(1 for c in lines if c.get("status") == "gap")
    n_sur_cov = sum(1 for s in surfaces if s.get("status") == "covered")
    n_sur_gap = sum(1 for s in surfaces if s.get("status") == "gap")

    parts = []
    parts.append("""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>横跨元机制挖掘与落地清单</title>
<style>
body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;max-width:1080px;margin:32px auto;padding:0 24px;color:#1a1a1a;line-height:1.65}
h1{border-bottom:3px solid #2b6cb0;padding-bottom:8px}h2{margin-top:36px;color:#2b4c7e}
.badge{display:inline-block;padding:2px 9px;border-radius:12px;font-size:12px;font-weight:600;margin-right:6px}
.covered{background:#e6f4ea;color:#1e7e34}.gap{background:#fff3cd;color:#9c6f03}
.kpi{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}
.kpi div{background:#f5f7fa;border:1px solid #dde3ea;border-radius:10px;padding:12px 18px;min-width:110px}
.kpi b{font-size:26px;color:#2b6cb0;display:block}.kpi span{font-size:13px;color:#555}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}
th,td{border:1px solid #dde3ea;padding:8px 10px;text-align:left;vertical-align:top}
th{background:#f0f4f8}.mono{font-family:Consolas,monospace;font-size:12px;color:#444}
.note{background:#fffbe6;border-left:4px solid #e0a800;padding:10px 14px;margin:12px 0}
.ok{background:#eef7f0;border-left:4px solid #2e8b57;padding:10px 14px;margin:12px 0}
small{color:#666}
</style></head><body>""")
    parts.append("<h1>横跨元机制挖掘与落地清单</h1>")
    parts.append("<p><small>派生件 · 数据源 <span class='mono'>archive/.crosscut-mining.json</span> · 生成器 <span class='mono'>scripts/crosscut_report.py</span> · 源哈希 %s</small></p>" % esc(d.get("src_hash", "")))
    parts.append("<div class='kpi'>")
    for label, val in (("方向轴", len(axes)), ("判据命中", len(disc)), ("横跨线", len(lines)),
                       ("线已覆盖", n_line_cov), ("线缺口", n_line_gap),
                       ("认知面", len(surfaces)), ("面已覆盖", n_sur_cov), ("面缺口", n_sur_gap)):
        parts.append("<div><b>%d</b><span>%s</span></div>" % (val, label))
    parts.append("</div>")

    parts.append("<div class='ok'><b>已知案例自证：</b>%s —— say-do 横跨线被挖出且由 <span class='mono'>say_do_alignment</span> 真覆盖（防挖掘器退化）。</div>"
                 % ("PASS" if d.get("known_case_covered") else "FAIL"))
    parts.append("<div class='note'><b>回答「除 say-do 外还有哪些横跨机制」：</b>本次从 1 个方向轴扩到 6 个，除 say-do 外还挖出 presence_consume / source_derived / trigger_dispose / scope_cover / constrain_free 五条线，其中三条达跨族门槛并已成线（见下表）。更早的人工归纳横跨元机制（在场依赖 M-224、暴露≠处置 M-225、双源自指 R322、知行合一 M-229、校验vs挖掘 M-230 等）此前散在 references/58·66·71·72 与五类账中，无汇总文件——本清单即为该缺口的补件。</div>")

    parts.append("<h2>一、方向轴（挖掘射程，R329 从 1 扩到 6）</h2>")
    parts.append("<table><tr><th>轴 ID</th><th>对账母题</th><th>命中判据数</th></tr>")
    cnt = {}
    for x in disc:
        cnt[x.get("axis")] = cnt.get(x.get("axis"), 0) + 1
    for a in axes:
        parts.append("<tr><td class='mono'>%s</td><td>%s</td><td>%d</td></tr>"
                     % (esc(a), esc(AXIS_CN.get(a, a)), cnt.get(a, 0)))
    parts.append("</table>")

    parts.append("<h2>二、横跨线（点→线）</h2>")
    parts.append("<table><tr><th>状态</th><th>轴</th><th>母题</th><th>support</th><th>机制族</th><th>成员判据</th></tr>")
    for c in lines:
        st = c.get("status")
        members = c.get("members") or []
        shown = ", ".join(members[:6]) + (" …" if len(members) > 6 else "")
        parts.append("<tr><td><span class='badge %s'>%s</span></td><td class='mono'>%s</td><td>%s</td><td>%d</td><td class='mono'>%s</td><td class='mono'>%s</td></tr>"
                     % (st, st, esc(c.get("axis")), esc(AXIS_CN.get(c.get("axis"), "")),
                        c.get("support", 0), esc(", ".join(c.get("families") or [])),
                        esc(shown)))
    parts.append("</table>")

    parts.append("<h2>三、认知面（线→面，R329 新落地）</h2>")
    parts.append("<p><small>面 = ≥2 条不同方向的线在共享判据成员上交汇；covered 表示有判据跨轴真覆盖，gap 表示缺面级元机制（跃迁节点）。</small></p>")
    parts.append("<table><tr><th>状态</th><th>交汇轴</th><th>共享判据</th><th>成员数</th><th>跨轴覆盖判据数</th></tr>")
    for s in surfaces:
        st = s.get("status")
        parts.append("<tr><td><span class='badge %s'>%s</span></td><td class='mono'>%s</td><td class='mono'>%s</td><td>%d</td><td>%d</td></tr>"
                     % (st, st, esc(" + ".join(s.get("axes") or [])),
                        esc(", ".join(s.get("shared_members") or [])),
                        len(s.get("members") or []), len(s.get("covered_by") or [])))
    parts.append("</table>")

    parts.append("<h2>四、跃迁节点候选（gap 线/面，回流主动闭环）</h2>")
    parts.append("<table><tr><th>类型</th><th>轴/交汇</th><th>support</th><th>为什么是跃迁节点</th></tr>")
    for l in leaps:
        key = l.get("axis") or " + ".join(l.get("axes") or [])
        parts.append("<tr><td>%s</td><td class='mono'>%s</td><td>%d</td><td>%s</td></tr>"
                     % (esc(l.get("kind")), esc(key), l.get("support", 0), esc(l.get("why"))))
    parts.append("</table>")
    parts.append("<p><small>gap 候选经 active_cognition_loop 的 crosscut_leap 触发器回流 MINE 视图，仅作候选，不自动造族/改判据（创作裁定留人 X19/X20）。</small></p>")
    parts.append("</body></html>")
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args()
    d = json.loads(Path(a.src).read_text(encoding="utf-8"))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(d), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
