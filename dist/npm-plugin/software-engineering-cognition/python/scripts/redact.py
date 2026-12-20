#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""redact · 跨域标识与脱敏（R174）。

## 为什么这是机制而不是裁定

R173 把「脱敏粒度（项目名 / 哈希 / 域标签+序号）」列为须人裁定项。这是判断错误：
一旦把目标函数写清，答案唯一，不存在第二个可辩护的选项。

目标函数两个分量互相冲突：

    min 可识别性(对外)     ← 不泄漏对方客户名/项目名/组织
    max 可迁移性(对内)     ← 我拿到后能判断「这条律在他那个域是否成立」

三元对照（这是推导，不是偏好）：

| 方案 | 可识别性 | 可迁移性 | 结论 |
|---|---|---|---|
| 项目名 | 高（直接泄漏客户） | 低（"XX投标"对判断律成立无信息量） | **两头都差** |
| 哈希 | 零 | 零（不知哈希代表什么域，无法外推） | 安全但无用 |
| 域标签+序号 | 低（粗粒度类别，非身份） | 高（可直接判域间外推） | **帕累托前沿上唯一解** |

所以裁定不是「选一个」，而是「目标函数决定唯一解」。识别性靠**粒度**降低（类别 < 身份），
可迁移性靠**类别语义**保留（"招投标"能被判外推，"3f2a9c1b" 不能）。

## 两个必须同时成立的性质

1. **对外零映射**：分发包里不存在 tag→真实名 的表。映射表 `.project-alias.json`
   登记为私存（role=private），并列入 distribution 排除名单。
2. **对内可追溯**：同一真实项目必须每次得到同一 tag（幂等），否则同一条目
   两轮入库会变成两个项目，历史连续性断裂。

## 兜底不得是丢弃（A1 的教训）

域标签表是字面量名单——名单守卫律（A1）说：名单本身必须有独立守卫。
故未命中关键词时**不返回 None、不返回 "unknown"**，而返回 `x-<hash8>`：
辨别力保留（不同项目不同 hash），可识别性归零，且立刻可查「哪些域未登记」
（`unregistered()` 报计数与样本），把「我不知道这是什么域」变成可观测事实，
而不是伪装成「它属于 unknown 域」。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
from pathlib import Path

ALIAS_REL = os.path.join("archive", ".project-alias.json")

# 域标签表：粗粒度类别，只收「跨项目复用」的域。
# 新增一条 = 承认这一类项目产出的认知可互相外推。故宁缺勿滥。
DOMAINS = {
    "bidding": ("投标", "招标", "评标", "施工组织", "技术标", "标书", "bid"),
    "game": ("游戏", "关卡", "剧情", "叙事", "音色", "floating", "浮世镜", "level_"),
    "traffic": ("交通", "交能", "流量", "货运", "走廊", "路网", "信号配时"),
    "cognition": ("认知", "插件", "skill", "判据", "门禁", "cognition"),
    "docs": ("公文", "报告", "文档", "排版", "word", "docx", "ppt"),
    "data": ("数据", "表格", "清洗", "对账", "excel", "sheet", "csv"),
}

_HAN = re.compile(r"[\u4e00-\u9fff]")


def _norm(name):
    """归一：去路径、去扩展名、小写。只用于匹配，不用于存储。"""
    s = str(name or "").strip().replace("\\", "/").rstrip("/")
    s = s.split("/")[-1] if s else ""
    s = re.sub(r"\.(json|md|txt|py|jsonl)$", "", s)
    return s.lower()


def classify(name):
    """名字 → 域标签。返回 (tag, how)。

    how 三态，**不合并**（这是本插件老账：未命中 ≠ 无此域）：
      keyword:<域>  已登记的域，可跨项目外推
      x-<hash8>     未登记域：辨别力保留、可识别性归零、可观测
    """
    n = _norm(name)
    if not n:
        return "x-" + hashlib.sha256(b"").hexdigest()[:8], "empty"
    # 长关键词优先，避免「投标」被「标」类短词抢走
    hits = []
    for dom, words in DOMAINS.items():
        for w in words:
            if w.lower() in n:
                hits.append((-len(w), dom, w))
    if hits:
        hits.sort()
        _, dom, w = hits[0]
        return dom, "keyword:%s←%s" % (dom, w)
    return "x-" + hashlib.sha256(n.encode("utf-8")).hexdigest()[:8], "unregistered"


# ── 别名表：tag 的稳定分配 + 本机私有映射 ──────────────────────

def _dumps(d):
    """序列化。**不碰文件**。

    R174：原为 `_save(root, d)` 直接落盘，于是同一文件出现两个可独立调用的
    写函数，WO 判据报「字段重叠＝双源必漂移」。那不是误报——两个能独立调用的
    写入口，客观上就是两个源，只是当前恰好一个调另一个。
    正解是让「单一写入者」在**结构上**成立：写入动作只允许出现在 `tag_of` 里，
    本函数退化为纯序列化（无副作用，可被自证直接调用）。声明豁免不解决问题，
    它只是把结构性缺陷记进文档。
    """
    return json.dumps(d, ensure_ascii=False, indent=1)


def _load(root, _path=None):
    p = Path(_path) if _path else (Path(root) / ALIAS_REL)
    try:
        with io.open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            d.setdefault("seq", {})   # name -> tag
            d.setdefault("meta", {})  # tag -> {domain, n, first_seen}
            return d
    except (OSError, ValueError):
        pass
    return {"seq": {}, "meta": {}}


def tag_of(name, root=None, persist=False, _path=None):
    """真实名 → 稳定 tag（`<域>:<序号>`）。

    幂等：同一 name 永远得到同一 tag（映射表命中即返回）。这是**可追溯性**的实现，
    不是缓存优化——若每轮重算序号，"同一条目两轮入库"就变成两个项目。

    序号按域内首次出现顺序分配，**只增不改**：项目消失后序号不复用，
    否则旧条目会指向新项目（身份被回收）。
    """
    n = str(name or "").strip()
    if root is None or not persist:
        dom, _how = classify(n)
        return dom
    if not n:
        return classify(n)[0]
    d = _load(root, _path)
    if n in d["seq"]:
        return d["seq"][n]
    dom, _how = classify(n)
    used = [v for v in d["seq"].values() if str(v).split(":")[0] == dom]
    seq = 1 + max([int(str(v).split(":")[-1]) for v in used] or [0])
    tag = "%s:%d" % (dom, seq)
    d["seq"][n] = tag
    # R350 幂等：meta.n 不再每次调用 +1 —— 读/查询不得改变被读之物（同上轮
    # 「两次裁定逐字相同」判据：原来每次 _tag() 都让 .project-alias.json 变大
    # → archive 载荷漂移 33B/次 → 净增长告警两次读数不同 → IDEMPOTENT 判红）。
    if tag not in d["meta"]:
        d["meta"][tag] = {"n": 0}
    # 全模块**唯一**的写盘点。不抽成函数：抽出即成为第二个可独立调用的写入口。
    _p = Path(_path) if _path else (Path(root) / ALIAS_REL)
    _p.parent.mkdir(parents=True, exist_ok=True)
    with io.open(_p, "w", encoding="utf-8") as _fh:
        _fh.write(_dumps(d))
    return tag


def unregistered(root=None, _path=None):
    """未登记域的观测面。

    不做成错误：新域出现是正常的。但必须**可见**——否则「域标签表覆盖不足」
    会静默地把一批可迁移认知降级成不可迁移，而读数上一切正常。
    """
    if root is None:
        return {"count": 0, "samples": [], "why": "未指定 root，不做观测"}
    d = _load(root, _path)
    bad = sorted({t for t in d["seq"].values() if str(t).startswith("x-")})
    return {"count": len(bad), "samples": bad[:8],
            "hint": "这些域未登记域标签，条目只能作「不可外推」使用"}


# ── 自证 ────────────────────────────────────────────────

def selftest():
    errs = []

    def rep(ok, msg):
        if not ok:
            errs.append(msg)

    # 1) 三类名字都能判出，且未登记域不返回 None / unknown（A1：兜底不得是丢弃）
    for nm in ("2026-12-07-零碳货运走廊标准共建", "floating_mirror/rebuild", ""):
        t, _h = classify(nm)
        rep(bool(t) and t != "unknown", "空/未知输入必须得到可辨别 tag，实得 %r" % t)

    # 2) 已登记域必须是类别而非身份：不含原名的汉字片段
    t, how = classify("投标-长江公路大桥-2026")
    rep(t == "bidding" and how.startswith("keyword"), "招投标类应归 bidding，实得 %s/%s" % (t, how))
    rep(_HAN.search(t) is None, "tag 不得含汉字（否则等于泄漏原名的类别词之外的信息）")

    # 3) 未登记域必须两两可辨（否则等于丢掉区分力）
    a, _ = classify("alpha-项目甲")
    b, _ = classify("beta-项目乙")
    rep(a != b, "两个不同未登记项目应得不同 tag，实得 %s / %s" % (a, b))

    # 4) 未登记域必须稳定（同一名字两次同 tag）
    rep(classify("gamma-丙")[0] == classify("gamma-丙")[0], "未登记域 tag 必须稳定")

    # 5) 别名表幂等：同域内序号只增不改，且不复用
    import tempfile
    tmp = tempfile.mkdtemp(prefix="redact_st_")
    tp = Path(tmp) / "alias_st.json"
    t1 = tag_of("投标-项目甲", tmp, persist=True, _path=tp)
    t2 = tag_of("投标-项目乙", tmp, persist=True, _path=tp)
    t3 = tag_of("投标-项目甲", tmp, persist=True, _path=tp)
    rep(t1 == "bidding:1" and t2 == "bidding:2", "域内序号应按首次出现分配，实得 %s/%s" % (t1, t2))
    rep(t3 == t1, "同一 name 必须返回同一 tag（幂等），实得 %s≠%s" % (t3, t1))

    # 6) 身份不回收：删掉中间项目后，新项目不得复用旧序号
    d = _load(tmp, tp)
    d["seq"].pop("投标-项目甲")
    tp.write_text(_dumps(d), encoding="utf-8")
    t4 = tag_of("投标-项目丙", tmp, persist=True, _path=tp)
    rep(t4 not in ("bidding:1", "bidding:2"), "序号不得复用，实得 %s" % t4)

    # 7) 观测面能报出未登记域（否则「覆盖不足」不可见）
    tag_of("zzz-未登记-甲", tmp, persist=True, _path=tp)
    u = unregistered(tmp, tp)
    rep(u["count"] >= 1, "未登记域必须被 unregistered() 观测到，实得 %s" % u["count"])
    return errs


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        e = selftest()
        for x in e:
            print("✗", x)
        print("redact 自证 %d/%d" % (7 - len(e), 7))
        sys.exit(1 if e else 0)
    if "--apply" in sys.argv:
        root = Path(sys.argv[sys.argv.index("--apply") + 1])
        q = root / "references" / "harvest-queue.json"
        d = json.load(io.open(q, encoding="utf-8"))
        n = 0
        for e in d.get("entries") or []:
            ev = e.get("evidence") or {}
            raw = ev.get("project")
            if not raw:
                # 历史条目从未带 project：**不伪造归属**，但让缺失可见。
                # 静默留空会让「脱敏覆盖率 15.6%」看起来像"忘了填"，
                # 实际是"产生它的那一层当时没有这个字段"（M2：反馈应回产生层）。
                ev["project_missing"] = True
                continue
            if str(raw).startswith(("bidding:", "game:", "traffic:", "cognition:",
                                    "docs:", "data:", "x-")):
                continue  # 已是 tag
            name = str(raw).split(":", 1)[1] if str(raw).startswith("peer:") else str(raw)
            ev["project"] = tag_of(name, root, persist=True)
            ev["project_by"] = "redact:R174"
            n += 1
        json.dump(d, io.open(q, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("脱敏重写 %d 条" % n)
        sys.exit(0)
    print(json.dumps({"note": "redact --selftest | --apply <root>"}, ensure_ascii=False))
