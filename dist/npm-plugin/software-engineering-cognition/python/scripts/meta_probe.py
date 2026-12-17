#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meta_probe · 三类问题（级联 / 记错 / 后靠）的批量发现探针（R300）。

## 第一性：这三类问题为什么「发现是被动的」

R281–R297 的缺陷大多来自三条路径：

| 类 | 发现方式 | 为什么被动 |
|---|---|---|
| **级联** | 修 A → 跑门禁 → 新错 B 冒出来 | 只有「改后重扫」(rescan)，没有「**改前**估影响面」 |
| **记错** | 用户追问 | 「结论断言」没有「对源」这一步——说 X 前不查 X 的源 |
| **后靠** | JR「未收敛」写下轮 | 未收敛靠人记 → 没有「自动进 next 任务」的驱动 |

三者的共同形态 = **发现发生在「错已发生」之后**。要批量找出任务，就得把发现提前。

## 三个探针（都从可复算的源算，不编造）

- `cascade_impact(paths)`：读 `.dep-observe.json`（判据→reads 映射），给一组被改文件 → 反查
  「哪些判据/样本读它」= **改动的影响面**（改前就能列）。
- `mistake_claims(text)`：从 growth-ledger 抽「断言类陈述」中**无源对照**的（未验证/推测/疑似/应当…）
  = **可能的记错**（待对源）。
- `carry_forward()`：读 joint-reviews 的「未收敛」段 → 是否已进 remaining_work / 是否已在后续轮处置
  = **后靠**（未收敛项没被驱动）。

## 用法
    python scripts/meta_probe.py                 # 全部探针
    python scripts/meta_probe.py --json          # 机读
    python scripts/meta_probe.py --changed foo.py # 只算影响面
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def _read(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _j(p):
    try:
        return json.loads(_read(p) or "{}")
    except Exception:
        return {}


def cascade_impact(changed, root=None):
    """级联探针：改了哪些文件 → 哪些判据读它（从 dep-observe 反查）。"""
    root = Path(root or DEFAULT_ROOT)
    dep = _j(root / "archive" / ".dep-observe.json")
    rows = dep.get("criteria") or []
    hit = {}
    for c in rows:
        name = c.get("criterion")
        for r in (c.get("reads") or []):
            for f in changed:
                if f and (r == f or r.endswith("/" + f) or r.endswith(f)):
                    hit.setdefault(name, set()).add(r)
    out = []
    for k, v in sorted(hit.items()):
        out.append({"criterion": k, "reads": sorted(v)})
    return out


_NOCLAIM = re.compile(r"(未验证|推测|疑似|应当|应该|大概|可能|估计)")


def mistake_claims(root=None, limit=20):
    """记错探针：growth-ledger 里「未验证/推测」类断言（没对过源）→ 待对源。"""
    root = Path(root or DEFAULT_ROOT)
    t = _read(root / "archive" / "governance" / "growth-ledger.md")
    # R300：只认**强推测词**（未验证/推测/疑似）——「可能/应当/应该」是日常散文，噪声（20 条全是）。
    out = []
    for m in re.finditer(r"^[^\n]{0,200}?(未验证|推测|疑似)[^\n]{0,120}", t, re.M):
        seg = m.group(0).strip()
        if len(seg) > 40:
            out.append(seg[:160])
        if len(out) >= limit:
            break
    return out


def carry_forward(root=None):
    """后靠探针：JR 未收敛项 → 是否已进 remaining-work。"""
    root = Path(root or DEFAULT_ROOT)
    jr = _read(root / "archive" / "governance" / "joint-reviews.md")
    rw = _j(root / "archive" / ".remaining-work.json")
    items = rw.get("items") or []
    texts = " ".join(str(i.get("text") or "") for i in items)
    # R300：只取「最近 3 个 JR」的未收敛（与 remaining_work 口径一致）——旧 JR 的未收敛项
    # 后续轮可能已处置，全扫会把旧账当「后靠」。
    out = []
    _hs = list(re.finditer(r"^##\s*JR-(\d+)", jr, re.M))
    _cut = int(_hs[-3].group(1)) if len(_hs) >= 3 else 0
    for m in re.finditer(r"\*\*未收敛\*\*[：:]([^\n]+)", jr):
        _pre = jr[:m.start()]
        _r = re.findall(r"^##\s*JR-(\d+)", _pre, re.M)
        if _r and int(_r[-1]) < _cut:
            continue
        raw = m.group(1).strip().rstrip("。")
        if raw and raw not in ("无", "无（B' 已不需要）") and raw not in texts:
            out.append(raw[:120])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="三类问题（级联/记错/后靠）批量探针")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--changed", nargs="*", default=[])
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    a = ap.parse_args(argv)
    res = {
        "cascade": cascade_impact(a.changed, a.root) if a.changed else [],
        "mistake": mistake_claims(a.root),
        "carry": carry_forward(a.root),
    }
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print("级联影响面（改了 %s）：%d 条判据受影响" % (a.changed or "—", len(res["cascade"])))
        for x in res["cascade"][:8]:
            print("  -", x["criterion"], "读", x["reads"][:3])
        print("记错（未验证/推测断言）%d 条" % len(res["mistake"]))
        for x in res["mistake"][:5]:
            print("  -", x[:100])
        print("后靠（JR 未收敛未进 remaining）%d 条" % len(res["carry"]))
        for x in res["carry"][:5]:
            print("  -", x[:100])
    return 0


if __name__ == "__main__":
    sys.exit(main())
