#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""载荷解析层（R165）：锚点身份与文件位置解耦。

## 缺陷（本轮起点）

A6 出口律要求 SKILL.md 有"反向出口"（下沉）。出口机制早就有了
（`sink_skill_payload.py`，R151 建，已成功下沉 3 节），但本轮 dry-run 报
**6 节全 BLOCKED、可迁 0 节 / 0 B**——出口在纸面上存在，实际上一节都动不了。

根因不是守卫太严，是**身份被位置绑定**：落位锚点写作 `skill:self/SKILL.md#M1`，
解析时只在 SKILL.md 这一个文件的文本里搜锚点。于是"节里含 M1"⇒"这节不能迁"，
而 SKILL.md 只有 6 节、节节含 M1–M7 或 gate 标题 ⇒ 载荷事实冻结。
这与 R163 修掉的「挂账键 `../bid-tech-proposal/…` 层数当身份」是同一母题的
第二种形态：**路径/位置当身份**。

## 口径（只放开"载体必须是同一文件"，不放开"载体必须可解析"）

锚点可解析 ⇔ 二者之一成立：

  ① 直接命中：锚点出现在 SKILL.md 节体里；
  ② **指针链**：SKILL.md 内有一行显式指针，声明"该内容已迁至 `<dest>`"，
     且 `<dest>` 存在并含该锚点。

② 的指针由 `sink_skill_payload` 迁移时落盘（`> 完整内容见 …#锚（…）`），
所以指针链是**机检对象**，不是口头声明。链只允许一跳：SKILL.md → 下沉包，
杜绝"任意 references 都算载荷"这种把判据放水的写法。

## 分工（同 R163 的 schema/data 分离，落在载荷层）

| 判据类型 | 读什么 | 理由 |
|---|---|---|
| 形态判据（体积、节数、A6 余量、下沉守恒） | **SKILL.md 原文** | 它们是关于这个文件的 |
| 内容判据（M1–M7 七条、通用认知律、状态轴、语义漂移） | **载荷全文**（SKILL + 下沉包） | 它们是关于这个 skill 的 |

把内容判据也绑在原文上，等于规定"知识只许住在 SKILL.md"——那 A6 出口永远不能用。
"""
import io
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths as _P  # noqa: E402

LEDGER_NAME = ".sink-ledger.json"


def skill_path():
    """SKILL.md 是**引擎资产**：在任何状态下都解到引擎根。

    SS 判据（R164）对本模块的第一次实现就报了 4 处 `root / "SKILL.md"`——
    在作者仓里 root==ENG 恰好能跑，装到别的项目就 UnboundLocalError。
    与它抓出的原 13 处同源：**引擎资产不随状态根漂移**。
    """
    return _P.eng("SKILL.md")
_POINTER_RE = re.compile(r"完整内容见\s*`([^`#]+)")


def _read(p):
    try:
        return io.open(str(p), encoding="utf-8").read()
    except OSError:
        return ""


def sink_targets(root):
    """下沉目标（只认台账声明或 SKILL 自身指针行，不按 `44-*` 这种名字猜）。

    R212 第一性修正——同一物理量的两种合法载体：
      ① 作者仓：台账 `.sink-ledger.json` 的 sinks[].dest（完整历史，权威）；
      ② 分发包：bootstrap 重建的空台账（"尚未下沉"是正确态），但 SKILL.md
         内**已带指针行** `完整内容见 <dest>#锚`（R165 定义的机检指针链，
         只允许一跳）。此时若只读台账，payload 退化为 SKILL.md 原文，
         而 SKILL 已载荷下沉 ⇒ 内容判据（机制图指针/M1-M7/锚点）全失效，
         PKA K1 报「SKILL.md 无机制等价表指针」——不是包缺内容，是
         `pointers()` 这个已存在的载体没接进消费边（建载体不建消费边）。
    两路都只认"dest 存在"，都不放宽为"任意 references 都算载荷"。
    台账非空时以台账为准（作者仓历史精确）；空/缺失时回落指针行（分发能力投影）。
    """
    root = Path(root)
    out, seen = [], set()

    def _add(rel):
        if not rel or rel in seen:
            return
        seen.add(rel)
        p = _P.eng(*rel.split("/"))
        if p.exists():
            out.append(p)

    led = root / LEDGER_NAME
    declared = []
    if led.exists():
        try:
            d = json.loads(_read(led) or "{}")
            declared = [s.get("dest") for s in (d.get("sinks") or [])]
        except ValueError:
            declared = []
    for rel in declared:
        _add(rel)
    # 空台账/缺失时回落 SKILL.md 自身指针行（一跳、dest 须存在，不放水）。
    if not declared:
        for rel in pointers(_read(skill_path())):
            _add(rel)
    return out


def payload_text(root):
    """载荷全文 = SKILL.md + 下沉包。内容判据的唯一读取口径。"""
    parts = [_read(skill_path())]
    parts.extend(_read(p) for p in sink_targets(root))
    return "\n\n".join(parts)


def pointers(skill_text):
    """SKILL.md 里声明的下沉指针（dest 相对路径）。"""
    return [m.group(1).strip() for m in _POINTER_RE.finditer(skill_text or "")]


def _norm(s):
    return re.sub(r"\s+", "", s or "")


def strip_pointers(text):
    """剔除指针行与**归档桩**后的正文。

    **必须剔除**：指针行形如 `> 完整内容见 `references/44…`#五类认知状态生长`，
    里面**就含锚点名**。若直接做子串匹配，"锚点存在"会被指针本身满足——
    实测迁完立刻报「直命：SKILL.md」，而该节内容已不在 SKILL.md 里。
    这不是可解析，是"提及"冒充"承载"（与 R164 账本类判据同一个坑：
    首版按"文档里提到 append-only"判，把 25 号协议文也抓进账本）。

    R169：容量轮转（`rotate_archive`）在知识卷里留的桩形如
    `## [已归档] 八、R151 实测回填…` + `> [已归档] … · 6377 B → archive/cold/…`。
    桩**保留了原标题**（读者要看得出这节是什么），所以它同样含锚点名——
    不剔除就会让"节已迁走"在报告上表现为"节还在"。同一母题的第三种载体：
    **指针文本含被指向物的名字**。故直命 = 剔掉指针与桩之后仍在场。
    """
    return "\n".join(l for l in (text or "").splitlines()
                     if "完整内容见" not in l and "[已归档]" not in l)


_ARCH_RE = re.compile(r"\[已归档\][^\n]*?→\s*(\S+)")


def anchor_via_pointer(root, anchor):
    """② 指针链：SKILL.md 声明了 dest，且 dest 含锚点。返回 (dest, why)。"""
    root = Path(root)
    if not anchor:
        return None, "空锚点"
    sk = _read(skill_path())
    decl = pointers(sk)
    if not decl:
        return None, "SKILL.md 未声明任何下沉指针"
    a = _norm(anchor)
    for rel in decl:
        p = _P.eng(*rel.split("/"))
        if not p.exists():
            continue
        if a in _norm(_read(p)):
            return p, "指针链：" + rel
    return None, "指针声明的下沉包均不含该锚点（声明 %d 处）" % len(decl)


def anchor_via_cold(root, anchor, primary=None):
    """③ 冷存链：该文档留有归档桩，桩指向的冷存原文含该锚点。

    R169：轮转把整块原文迁到 `archive/cold/` 后，若锚点解析只认暖层字面，
    任何被迁移过的知识都会同时失去"在场"与"可解析"——于是轮转与锚点是
    互斥的，实际上等于永远不许轮转。R36 对 joint-reviews 已经立过同一口径
    （暖层标签 + 冷存验原文），此处把它扩展到知识卷：**容许的只有载体位置，
    不容许"声明了就算"**——解析必须落到真实存在的冷存文件上。
    """
    p = Path(primary) if primary else skill_path()
    txt = _read(p)
    a = _norm(anchor)
    for m in _ARCH_RE.finditer(txt):
        rel = m.group(1).strip()
        q = (_P.eng(*rel.split("/")) if not os.path.isabs(rel) else Path(rel))
        if not q.exists():
            continue
        if a in _norm(_read(q)):
            return q, "冷存链：" + rel
    return None, "冷存桩均不含该锚点"


def anchor_ok(root, anchor, primary=None):
    """锚点是否可解析（① 原文直命 / ② 指针链 / ③ 冷存链）。返回 (ok, how)。"""
    root = Path(root)
    a = _norm(anchor)
    if not a:
        return False, "空锚点"
    p = Path(primary) if primary else skill_path()
    if a in _norm(strip_pointers(_read(p))):
        return True, "直命：" + p.name
    hit, how = anchor_via_pointer(root, anchor)
    if hit:
        return True, how
    cold, how2 = anchor_via_cold(root, anchor, primary)
    return (bool(cold), how2)


def report(root):
    """诊断：载荷构成与指针链状态。"""
    sk = _read(skill_path())
    return {
        "skill_bytes": len(sk.encode("utf-8")),
        "targets": [(p.name, p.stat().st_size) for p in sink_targets(root)],
        "pointers": pointers(sk),
        "payload_bytes": len(payload_text(root).encode("utf-8")),
    }


if __name__ == "__main__":
    import sys
    r = sys.argv[1] if len(sys.argv) > 1 else "."
    print(json.dumps(report(r), ensure_ascii=False, indent=1))
