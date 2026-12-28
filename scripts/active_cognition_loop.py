#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""active_cognition_loop · 主动认知闭环与执行回流母机制（R318）。

## 第一性：为什么不是再写一份"要执行"的提醒

R316 的 multiround_ablation 能产分层计划，R317 的 cognitive_preflight 能审声明合规，
但二者共同缺口是：**机制产计划/声明，不产生执行收据，也不把执行结果回流成状态互知**。
用户 R318 指出：只有执行层 + 执行层回流才算闭环；机制的价值是让处在不同活动状态的
认知体知道其他状态的发展，从而按第一性推进非实例修复。

本模块补的不是"再判一次过程合规"，而是三件可执行的事：

  A EXEC：把可机械执行的缺口映射到**白名单动作**（不接受 JSON 里的任意命令），
          真跑并写收据（命令、退出码、输出文件前后哈希、源哈希）。
  B REFLOW：执行后重新派生 `.active-cognition-loop.json`，把收据 id 与输出哈希
          回流到条目上，形成"谁执行了、执行到哪个状态"的互知视图。
  C MINE：把矛盾(X)、饥饿(hungry)、多轮计划(ablation)、状态陈旧(stale)作为
          主动挖掘触发器，按 MECHANISM / META_MECHANISM / MOTHER_RULE 三层与
          key/leaf 节点角色产出候选；key 必须有 support>=3 与 basis，否则判红。

## 与裁定权的边界（不造假达标）

  · 本模块只执行白名单机械动作；"删空族/消断链判据/换阈值"等创作裁定仍留人，
    以 DECISION 条目 + 登记号(X/D)闭环，机器不代裁。
  · 本模块不自动重装 DSH/npm、不重启宿主进程；跨宿主的真实同步仍走正规派生链。
    它提供的是状态互知收据，不冒充宿主运行时已更新。

用法：
  python active_cognition_loop.py --write
  python active_cognition_loop.py --execute metabolism_refresh
  python active_cognition_loop.py --execute-all
  python active_cognition_loop.py --check
  python active_cognition_loop.py --selftest
输出：archive/.active-cognition-loop.json、archive/.execution-receipts.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover
    _P = None

OUT_REL = "archive/.active-cognition-loop.json"
RECEIPT_REL = "archive/.execution-receipts.json"
CONTRA_REL = "archive/governance/contradictions.md"
LEDGER_REL = "archive/governance/growth-ledger.md"

MIN_SUPPORT = 3
MAX_ACTIVE = 21  # R319：新增 dimension_reset 动作后 11 条，容量随职责增长显式上调；R474：12→16 解 DECISION 饥饿；R474 消费接入：16→21——真实消费候选 surfacing（SOP-125）为第 5 工作来源，按 R319 先例「容量随职责增长显式上调」；实测 EXECUTE 池=16，旧容量 16 只容 12（4 条执行层被恒隐），21=16 执行＋5 决策双层零饥饿
DECISION_FLOOR = 5  # R474：DECISION 候选保底槽位下限（挖掘层信号可见性·防 EXECUTE 洪峰吞掉全部 DECISION）；R474 消费接入：4→5——key 槽 2（X19/X20）＋多样来源 3（crosscut/ablation/消费）恰满，来源轮转不再按字母序截尾（reuse_engagement 曾被恒截不可见）
ACTION_TIMEOUT = 900  # specimens --run 实测可超 300s；超时也写收据，不吞半途状态

# R414 规模拆分：ACTION_SPECS 白名单（纯数据块 ~305 行）迁至 acl_actions.py；
# 本文件 import 再导出，外部消费者 acl.ACTION_SPECS 读取不变（依据见 acl_actions.py docstring）。
from acl_actions import ACTION_SPECS  # noqa: F401  （再导出：外部消费者读 acl.ACTION_SPECS）


# R361：常规动作表拆分——核心只保主链，外围控制器（预算治理/飞轮刷新）由扩展模块
# 登记后并入同一白名单；不是删注释凑行数，而是让 active loop 文件不再承载外围控制器细节。
from cognition_loop_ext import EXTRA_ACTIONS  # noqa: E402
ACTION_SPECS.update(EXTRA_ACTIONS)


def _eng(rel):
    if _P is not None:
        return Path(str(_P.eng(rel)))
    return Path(DEFAULT_ROOT) / rel


_LOAD_MISSING = object()


def _load(rel, default=_LOAD_MISSING):
    try:
        return json.loads(_eng(rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is _LOAD_MISSING else default


def _sha(rel):
    p = _eng(rel)
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _source_hash():
    h = hashlib.sha256()
    for rel in (
        "archive/.multiround-ablation.json",
        "archive/.cognition-metabolism.json",
        "archive/.cognitive-preflight.json",
        "archive/.meta-survey.json",
        CONTRA_REL,
        "archive/governance/reuse-engagement.jsonl",  # R474：消费 surfacing 输入（--record 后须重派生视图才见新候选）
        "archive/.work-context.json",  # R493：surfacing 工作上下文感知输入（上下文变须重派生视图才见新过滤）
    ):
        try:
            h.update(rel.encode("utf-8"))
            h.update(_eng(rel).read_bytes())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()[:16]


def _registered_ids(root=None):
    ids = set()
    for rel in (CONTRA_REL, LEDGER_REL):
        try:
            txt = _eng(rel).read_text(encoding="utf-8")
        except OSError:
            continue
        ids.update(re.findall(r"(?m)^#{2,3}\s*(X\d+(?:-[A-Z0-9]+)?)", txt))
        ids.update(re.findall(r"\*\*D-(\d+)（R\d+）", txt))
    return ids


def _receipts():
    d = _load(RECEIPT_REL, {})
    if not isinstance(d, dict):
        return {"schema": 1, "receipts": []}
    d.setdefault("receipts", [])
    return d


def _executed(item, receipts):
    action = item.get("action")
    if not action:
        return False
    matches = [r for r in receipts.get("receipts", [])
               if r.get("action") == action and r.get("rc") == 0]
    if not matches:
        return False
    r = matches[-1]
    for rel in item.get("outputs") or []:
        if r.get("after", {}).get(rel) != _sha(rel):
            return False
    item["receipt_id"] = r.get("id")
    item["executed_at"] = r.get("at")
    return True


def _consume_pools(ad_rows, apos, disposition=None):
    """四档池构建（R493 抽取·判据单源）：与 _pick_consume 同纪律，返回 {档: [refs 有序]}。

    纯函数不触盘。_pick_consume（近邻序）与 _pick_consume_context（工作上下文感知）
    共用此池源——池逻辑单实现，防双实现漂移（本仓号源三实现前科 R-121/R-122）。
    分档（M-227 引用≠吸收）：one=reflowed∧count==1（一步）→ land0=reflowed∧count==0
    （需二）→ acc=非回流 count==1（推广段）→ dorm=休眠海洋（首触评估·R485）。
    同档按年龄降序（最旧优先），年龄未知排最后（诚实不假装知龄）；disposition
    （retire/waive 锚点集）中的候选被排除（R484 C·surfacing 卫生·不动率分母）。
    """
    disposition = disposition or set()
    adge = {r.get("ref"): r for r in ad_rows}

    def _oldest(refs):
        refs = [x for x in refs if x not in disposition]
        return sorted(refs, key=lambda x: (adge.get(x, {}).get("age_rounds") is None,
                                           -(adge.get(x, {}).get("age_rounds") or 0)))

    one = _oldest([a for a, p in apos.items()
                   if p.get("position") == "landed_not_reused" and int(p.get("count", 0)) == 1])
    land0 = _oldest([a for a, p in apos.items()
                     if p.get("position") == "landed_not_reused" and int(p.get("count", 0)) == 0])
    acc = _oldest([x for x, r in adge.items()
                   if int(r.get("count", 0)) == 1
                   and apos.get(x, {}).get("position") != "landed_not_reused"])
    warm = set(one) | set(land0) | set(acc)
    dorm = [a for a in _oldest([a for a, p in apos.items()
                                if p.get("position") == "dormant"]) if a not in warm]
    return {"one": one, "land0": land0, "acc": acc, "dorm": dorm}


def _pick_consume(ad_rows, apos, disposition=None):
    """纯函数（R474b·R485 首触修复·R493 池源抽取）：吸收深度行 × 位置映射 → 最可吸收消费候选（不触盘）。

    返回 (ref|None, kind, (一步池, 落地需二池, 推广段池, 首触池))。选择纪律见
    _consume_pools docstring。R485 首触率非实例修复：休眠海洋（dormant·占全集约 81%）
    入池置最低优先（暖档尽才 surfacing·不挤占最可吸收者）：surfacing 是「首触评估」
    提示·非假装即可复用——真相关→应用并 --record 首触；诚实不相关→retire/waive 处置。
    消除 surfacing 域覆盖盲区（机制级·使 dormant 可被评估/处置·率分母不动）。

    R493：池构建抽取到 _consume_pools（与 _pick_consume_context 共用·判据单源）；
    工作上下文感知见 _pick_consume_context（近邻序只答「谁最可吸收」，不答「谁对当前
    工作有用」——首触率 1.4% 的结构性根因之一）。
    """
    pools = _consume_pools(ad_rows, apos, disposition)
    one, land0, acc, dorm = pools["one"], pools["land0"], pools["acc"], pools["dorm"]
    counts = (len(one), len(land0), len(acc), len(dorm))
    if one:
        return one[0], "一步即吸收（reflowed∧reuse=1→再真消费一次→stage2→absorbed）", counts
    if land0:
        return land0[0], "落地需二（reflowed∧reuse=0→需 2 个不同真决策→absorbed）", counts
    if acc:
        return acc[0], "推广段（reuse=1→推≥2·非回流·复用梯真）", counts
    if dorm:
        return dorm[0], ("首触评估（休眠海洋·未回流未复用→真评估：真相关→应用并 --record 首触；"
                          "诚实不相关→retire/waive·不假装即可复用）"), counts
    return None, "", counts


# R493 工作上下文感知 surfacing（首触率瓶颈·第一性非实例修复·N-381）
WORK_CONTEXT_REL = "archive/.work-context.json"


def _load_work_context():
    """读工作上下文 → (keywords, ctx_round)。

    archive/.work-context.json = {"round": "R493", "task": "...", "keywords": [...]}，
    会话轮首写（当前任务关键词）。文件缺失/解析失败/keywords 空 → ([], None)
    （无上下文·回退近邻序·向后兼容·surfacing 不因缺上下文而死）。
    """
    doc = _load(WORK_CONTEXT_REL, {})
    if not isinstance(doc, dict):
        return [], None
    kws = []
    for k in (doc.get("keywords") or []):
        k = str(k).strip()
        if k:
            kws.append(k)
    rnd = None
    m = re.search(r"([0-9]+)", str(doc.get("round") or ""))
    if m:
        rnd = int(m.group(1))
    return kws, rnd


def _extract_entry_texts(text):
    """条目文本抽取（纯函数）：growth-ledger 文本 → {ref: 文本}。

    ENTRY_RE 单源（absorption_depth·防形态枚举双实现）；条目文本＝条目头之后到
    下一条目头之前（含 borrowed_from/falsifier 等子行·评分上下文更完整）。
    重复编号取首次出现（与 parse_growth_entries 同纪律）。
    """
    import absorption_depth as AD
    matches = list(AD.ENTRY_RE.finditer(text or ""))
    out = {}
    for i, m in enumerate(matches):
        ref = "%s-%s" % (m.group(1), m.group(2))
        if ref in out:
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out[ref] = text[m.end():end]
    return out


def _entry_texts():
    """growth-ledger 条目文本 {ref: 文本}（只读·上下文相关性评分输入）。

    台账缺失 → {}（诚实 fail-closed·不编造）。
    """
    import absorption_depth as AD
    try:
        text = _eng(AD.GROWTH_REL).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    return _extract_entry_texts(text)


def _context_score(entry_text, keywords):
    """条目文本中关键词命中数（大小写不敏感·子串匹配·纯函数）。"""
    if not keywords or not entry_text:
        return 0
    t = entry_text.lower()
    return sum(1 for kw in keywords if kw.lower() in t)


def _current_round_int():
    """state.json round → int|None（fail-closed·缺/坏返 None·不伪造当前轮）。"""
    st = _load("state.json", {})
    if not isinstance(st, dict):
        return None
    m = re.search(r"([0-9]+)", str(st.get("round") or ""))
    return int(m.group(1)) if m else None


def _predates_work(ad_row):
    """R493.2 防自指：认知须先于它所指导的工作存在（age≥1 轮）。

    同轮新登记（age=0）或未来轮异常（age<0）是工作的产物而非工作的指导——
    surfacing 它是自指的（工作产生认知 ≠ 认知指导了工作，--record 即通胀）。
    实测教训：N-379（本轮登记的共享 SOP·分数 8 关键词富集）挤掉 N-376（分数 7·
    真指导本轮 surfacing 设计）。龄 unknown（None）不排除（诚实不假装知龄）；
    龄不可解析不排除（宁多 surface 供评估·不漏）。仅上下文感知模式生效
    （近邻序最旧先天然不选同轮新条目·无需地板）。
    """
    age = (ad_row or {}).get("age_rounds")
    if age is None:
        return True
    try:
        return int(age) >= 1
    except (TypeError, ValueError):
        return True


def _pick_consume_context(ad_rows, apos, disposition, texts, keywords,
                          ctx_round=None, cur_round=None):
    """R493 工作上下文感知 surfacing（首触率瓶颈·第一性非实例修复）。

    第一性：surfacing 的存在是为了提示*真消费*——与当前工作无关的候选不可能被
    真消费（R480 诚实判定：不强行登记·反通胀红线）。近邻序（吸收近远＋最旧先）
    只回答「谁最可吸收」，不回答「谁对当前工作有用」——这是首触率 1.4% 的
    结构性根因之一（N-377 诊断）。

    机制（非实例·建一次惠及所有未来轮）：
    - keywords 空 → 回退 _pick_consume 近邻序（mode=no-context·向后兼容）；
    - ctx_round≠cur_round（两者皆知）→ 上下文过期·回退近邻序（mode=stale-context·
      防过期上下文静默杀死 surfacing——上下文是轮级信号，跨轮须重写）；
    - 否则按优先级扫四档池（one→land0→acc→dorm），每档内只保留工作相关候选
      （score>0·最旧先），命中即 surface 该候选；四档皆无相关 → 诚实报零
      （mode=no-relevant·不强 surface 无关候选·不凑消费）。

    返回 (ref|None, kind, counts, mode)。counts 与 _pick_consume 同口径（诚实报数）。
    真消费判定仍由人/智能体做（读→真应用→--record）；本机制只解决「surface 谁」。
    """
    if not keywords:
        ref, kind, counts = _pick_consume(ad_rows, apos, disposition)
        return ref, kind, counts, "no-context"
    if ctx_round is not None and cur_round is not None and ctx_round != cur_round:
        ref, kind, counts = _pick_consume(ad_rows, apos, disposition)
        return ref, kind, counts, "stale-context"
    pools = _consume_pools(ad_rows, apos, disposition)
    counts = (len(pools["one"]), len(pools["land0"]), len(pools["acc"]), len(pools["dorm"]))
    kinds = (("one", "一步即吸收（工作相关·reflowed∧reuse=1→再真消费一次→stage2→absorbed）"),
             ("land0", "落地需二（工作相关·reflowed∧reuse=0→需 2 个不同真决策→absorbed）"),
             ("acc", "推广段（工作相关·reuse=1→推≥2·非回流·复用梯真）"),
             ("dorm", "首触评估（工作相关·休眠海洋→真评估：真相关→应用并 --record 首触）"))
    adge = {r.get("ref"): r for r in ad_rows}
    for pname, kind in kinds:
        relevant = [x for x in pools[pname]
                    if _context_score(texts.get(x, ""), keywords) > 0
                    and _predates_work(adge.get(x, {}))]
        if relevant:
            # R493.1 相关集内分数降序先（真相关代理：命中越多越可能真相关——实测
            # C-294 分数 1「白名单」巧合命中应让位 N-376 分数 7 真命中），龄降序作
            # 平手纪律（轮转公平）。真消费判定仍由人/智能体做（读→真应用→--record）。
            relevant.sort(key=lambda x: (-_context_score(texts.get(x, ""), keywords),
                                         -(adge.get(x, {}).get("age_rounds") or 0)))
            return relevant[0], kind, counts, "relevant"
    return None, "", counts, "no-relevant"


def mine(root=None):
    receipts = _receipts()
    items = []

    # A. 多轮消融计划：创作裁定留人，不冒充已执行；但进入互知视图。
    abl = _load("archive/.multiround-ablation.json", {})
    for rd in abl.get("rounds") or []:
        for obj in rd.get("objects") or []:
            item = {
                "id": "ABL-R%s-%s" % (rd.get("round"), obj.get("name")),
                "source": "multiround_ablation",
                "trigger": "ablation_plan",
                "object": obj.get("name"),
                "mode": "DECISION",
                "decision_required": True,
                "blocking": False,  # 创作裁定不阻断机械执行闭环；但不能静默消失
                "decision_ref": "",
                "level": "MECHANISM",
                "role": "leaf",
                "basis": "",
                "support": 1,
                "action": None,
                "outputs": [],
                "note": obj.get("revisit_if") or "",
            }
            items.append(item)

    # B. 三类机械动作：真跑 + 收据 + 回流；这是执行层本体。
    for action, spec in ACTION_SPECS.items():
        # R319：support 随动作规格走，禁止另设硬编码字典——新增动作不再 KeyError。
        support = int(spec.get("support", 1))
        items.append({
            "id": "EXEC-" + action,
            "source": "gate_gap",
            "trigger": spec["trigger"],
            "object": action,
            "mode": "EXECUTE",
            "decision_required": False,
            "blocking": True,
            "decision_ref": "",
            "level": "META_MECHANISM" if support >= MIN_SUPPORT else "MECHANISM",
            "role": "key" if support >= MIN_SUPPORT else "leaf",
            "basis": "M-26 机制生效三层（执行/消费/治理）+ 本轮 gate 实测缺口" if support >= MIN_SUPPORT else "",
            "support": support,
            "action": action,
            "outputs": list(spec["outputs"]),
            "note": "白名单机械动作；不裁定业务取舍",
        })

    # C. 矛盾驱动：X19/X20 是本轮新增的显式矛盾，作为关键节点进入图。
    for xid, title, support, basis in (
        ("X19", "执行层/回流 vs 裁定权留人", 3,
         "用户R318指令 + multiround_ablation计划无收据 + M-26三层验证"),
        ("X20", "主动挖掘 vs 原则通胀/容量约束", 3,
         "用户R318指令 + meta-survey盲区/过期 + 游戏AP4防通胀"),
    ):
        items.append({
            "id": "CONTRA-" + xid,
            "source": "contradiction",
            "trigger": "contradiction_driven",
            "object": xid,
            "mode": "DECISION",
            "decision_required": True,
            "blocking": True,
            "decision_ref": xid,
            "level": "META_MECHANISM",
            "role": "key",
            "basis": basis,
            "support": support,
            "action": None,
            "outputs": [],
            "note": title,
        })

    # R326 横跨母题挖掘：gap 簇 = 点成线的跃迁节点候选，进 MINE 视图（不自动造族）。
    cross = _load("archive/.crosscut-mining.json", {})
    for i, leap in enumerate(cross.get("leap_candidates") or []):
        sig = "×".join("-".join(s) for s in (leap.get("signature") or []))
        # 寻址律 AD-1：身份须稳定内容寻址，不用序号（序号随候选增减漂移）。
        import hashlib as _hl
        stable = _hl.sha256(sig.encode("utf-8")).hexdigest()[:8]
        items.append({
            "id": "CROSSCUT-" + stable,
            "source": "crosscut_miner",
            "trigger": "crosscut_leap",
            "object": sig or ("sha256:" + stable),
            "mode": "DECISION",
            "decision_required": True,
            "blocking": False,  # 跃迁节点是创作裁定候选，不阻断机械闭环
            "decision_ref": "",
            "level": "META_MECHANISM",
            "role": "leaf",  # 单簇候选，报数不判红；须人判断是否升横跨元机制
            "basis": "support=%d 跨族=%s；缺横跨元机制覆盖"
                     % (leap.get("support", 0), ",".join(leap.get("families") or [])),
            "support": min(leap.get("support", 1), 3),
            "action": None,
            "outputs": [],
            "note": "跃迁节点候选：零散同构判据缺横跨抽象，点成线；造族/改判据留人",
        })

    # 饥饿/盲区作为 leaf 候选：有饥饿才提请消费/退役，不凭空造机制。
    met = _load("archive/.cognition-metabolism.json", {})
    for h in (met.get("hungry") or [])[:3]:
        items.append({
            "id": "HUNGRY-" + str(h),
            "source": "cognition_metabolism",
            "trigger": "hunger_driven",
            "object": h,
            "mode": "DECISION",
            "decision_required": True,
            "blocking": False,
            "decision_ref": "",
            "level": "MECHANISM",
            "role": "leaf",
            "basis": "",
            "support": 1,
            "action": None,
            "outputs": [],
                "note": "饥饿候选：须消费/退役/waive 三态之一",
            })

    # R474b 回流优先 surfacing（一步即真吸收·SOP-125）：join absorption_engagement 位置
    # 矩阵，只 surfacing 1 条＝最可吸收候选：reflowed∧reuse==1（一步）→ reflowed∧reuse==0
    # （需二）→ 非回流 count==1（推广段）；同档最旧优先。为何只 1 条：quota 可见槽＝1，
    # 多条会按 id 字母序占槽（C 先于 M·记录类恒占槽）。M-226 处置形态：复用权威位置矩阵
    # （AE.evaluate）而非重implement判定；M-227 引用≠吸收：候选按吸收近远分档不 lump。
    # 消费后 count+1·下轮自动 surface 下一条——轮转指针；多轮非真相关→retire/waive 三态
    # （不强消费）。decision_required=False：消费是实践提示非创作裁定；真实消费经 --record
    # 落 reuse-engagement.jsonl·本视图只读不写。失败诚实降级：不阻断主循环·不假造候选。
    try:
        import absorption_depth as AD
        import absorption_engagement as AE
        _adrows = AD.scan(_eng(".")).get("rows") or []
        _apos = {r["anchor"]: r for r in (AE.evaluate(_eng(".")).get("rows") or [])}
        _disp = AE.load_disposition(_eng("."))  # R484 C：retire/waive 处置集（fail-safe·缺省空集）
        # R493 工作上下文感知 surfacing（首触率瓶颈·非实例修复）：读上下文→上下文感知
        # 选择；无上下文/过期→近邻序回退（向后兼容）；有上下文但四档池无相关→诚实报零。
        _kws, _ctx_rnd = _load_work_context()
        _texts = {}
        if _kws:
            _texts = _entry_texts()
            _cref, _ckind, _cpools, _cmode = _pick_consume_context(
                _adrows, _apos, _disp, _texts, _kws, _ctx_rnd, _current_round_int())
        else:
            _cref, _ckind, _cpools = _pick_consume(_adrows, _apos, _disp)
            _cmode = "no-context"
        if _cmode == "no-relevant":
            # 诚实报零：有上下文但无工作相关候选——不强 surface 无关候选（反通胀红线）
            print("surfacing 工作上下文过滤：四档池无工作相关候选（诚实报零·不强 surface 无关候选·"
                  "上下文轮=%s·关键词=%d 个·更新 archive/.work-context.json 或清空可回退近邻序）"
                  % (_ctx_rnd, len(_kws)), file=sys.stderr)
        elif _cref:
            _pr = next((r for r in _adrows if r.get("ref") == _cref), {})
            _ctx_note = ""
            if _cmode == "relevant":
                _ctx_note = ("；工作相关（关键词命中=%d·R493 上下文感知 surfacing·"
                             "真消费仍须真应用＋--record·不凑数）"
                             % _context_score(_texts.get(_cref, ""), _kws))
            elif _cmode == "stale-context":
                _ctx_note = "；上下文轮过期（ctx=%s≠当前轮）·已回退近邻序" % _ctx_rnd
            items.append({
                "id": "CONSUME-" + _cref,
                "source": "reuse_engagement",
                "trigger": "consume_candidate",
                "object": _cref,
                "mode": "DECISION",
                "decision_required": False,
                "blocking": False,
                "decision_ref": "",
                "level": "MECHANISM",
                "role": "leaf",
                "basis": "",
                "support": 1,
                "action": None,
                "outputs": [],
                "note": ("真实消费候选（%s·SOP-125）：读→真应用于本轮决策→--record 记录；"
                         "本认知 reuse=%s·stage=%s·age=%s 轮｜池：一步=%d·落地需二=%d·推广段=%d·首触=%d "
                         "（诚实报数·不凑数；多轮非真相关→retire/waive·不强消费）%s")
                        % (_ckind, _pr.get("count"), _pr.get("stage"), _pr.get("age_rounds"),
                           _cpools[0], _cpools[1], _cpools[2], _cpools[3], _ctx_note),
            })
            # R484 B 机制：surfacing 记账（append-only·同轮去重·fail-safe 永不抛）——
            # 补上轮转指针缺失的「surfaced N 轮却从未真消费」可见性；转化读数见 AE --conversion
            AE.record_surfacing(_cref, _ckind, _eng("."))
    except Exception as _ce:  # 诚实降级：消费 surfacing 是增强层·失败不阻断主循环·不假造候选
        print("消费候选 surfacing 失败（本轮不 surfacing 消费条目）：%s" % str(_ce)[:160],
              file=sys.stderr)

    # 稳定排序 + 容量上限（先执行层，再关键决策，再普通决策）。
    order = {"EXECUTE": 0, "DECISION": 1}
    items.sort(key=lambda x: (order.get(x.get("mode"), 9),
                              0 if x.get("role") == "key" else 1,
                              x.get("id", "")))
    # R474 DECISION 饥饿修复：配额选择。旧逻辑 items[:MAX_ACTIVE] 在排序规则下
    # EXECUTE(order 0) 恒排在 DECISION(order 1) 前，gate_gap EXECUTE 占满容量时全部
    # DECISION 候选（contradiction/饥饿/crosscut/ablation）被尾部截断＝挖掘层信号全不可见
    # （实测 n_items=12 全 EXECUTE·DECISION=0）。修复：DECISION 保底 DECISION_FLOOR 槽，
    # 余归 EXECUTE；不足 MAX_ACTIVE 时按原排序回填（不饿死任一模式）。
    if len(items) > MAX_ACTIVE:
        _dec = [x for x in items if x.get("mode") == "DECISION"]
        _exe = [x for x in items if x.get("mode") != "DECISION"]
        # 来源多样 DECISION 选择（延伸 R474「不饿死任一模式」为「不饿死任一来源」）：
        # R474 的 DECISION_FLOOR 防 EXECUTE 洪峰吞掉全部 DECISION，但 DECISION 内部仍会
        # 被单一来源占满槽位——CONTRA(key)/ABL 按 id 排序在 CROSSCUT 之前，挖掘层跃迁候选
        # （crosscut_miner·有效认知拓扑「认知金矿」）被系统性截断＝回流不可见
        # （实测 .active-cognition-loop.json：CROSSCUT=0·DECISION=CONTRA×2＋ABL×2）。
        # 修复：key/blocking 先占，余按来源轮转（round-robin），每挖掘源得公平槽位；
        # 不截断 EXECUTE、不升 MAX_ACTIVE（容量分配仍守 R474 治理边界，只改 DECISION 内部公平性）。
        _dec_key = [x for x in _dec if x.get("role") == "key" or x.get("blocking")]
        _dec_rest = [x for x in _dec if not (x.get("role") == "key" or x.get("blocking"))]
        _by_src = {}
        for _x in _dec_rest:
            _by_src.setdefault(_x.get("source", "?"), []).append(_x)
        _dec_diverse = []
        _srcs = sorted(_by_src)
        _ri = 0
        while len(_dec_diverse) < len(_dec_rest):
            _progress = False
            for _s in _srcs:
                if _ri < len(_by_src[_s]):
                    _dec_diverse.append(_by_src[_s][_ri])
                    _progress = True
            if not _progress:
                break
            _ri += 1
        _dec_ordered = _dec_key + _dec_diverse
        _n_dec = min(len(_dec_ordered), DECISION_FLOOR, MAX_ACTIVE)
        _n_exe = min(len(_exe), MAX_ACTIVE - _n_dec)
        _picked = _exe[:_n_exe] + _dec_ordered[:_n_dec]
        _seen = {id(x) for x in _picked}
        for _x in items:
            if len(_picked) >= MAX_ACTIVE:
                break
            if id(_x) not in _seen:
                _picked.append(_x)
                _seen.add(id(_x))
        items = _picked[:MAX_ACTIVE]
    else:
        items = items[:MAX_ACTIVE]
    for it in items:
        if it.get("mode") == "EXECUTE":
            it["executed"] = _executed(it, receipts)
        else:
            it["executed"] = None

    plan = {
        "schema": 1,
        "role": "derived",
        "why": "主动认知闭环：执行收据×执行回流×矛盾/饥饿/跨态驱动的分层元机制挖掘",
        "protocol": {
            "mechanical": "白名单动作 → rc=0 + 输出哈希前后对账 → 收据回流",
            "decision": "创作裁定留人：DECISION 条目须有 X/D 登记号；不冒充机器已裁",
            "mining_levels": ["MECHANISM", "META_MECHANISM", "MOTHER_RULE"],
            "node_roles": {"key": "support>=3 且 basis 非空", "leaf": "单源候选，报数不判红"},
            "triggers": ["contradiction", "hunger", "gate_gap", "ablation_plan",
                         "abstraction_starvation", "relation_dimension_gap", "pseudo_loop",
                         "crosscut_leap", "consume_candidate"],
            "boundary": "不自动重装/重启宿主；跨宿主同步走正规派生链",
            # R318 用户补充：修复前先查既有 loop/SOP，避免重造轮子。
            # 每一项都写明"复用什么 + 本机制只补什么缺口"，由 validate 真对账。
            "borrowed_loops": [
                {"path": "references/52-方法论loop与写作逻辑链.md",
                 "role": "产出→观测→归因→回流 四段通用 loop",
                 "gap_filled": "补执行收据作为第四段的机器可复算证据"},
                {"path": "references/36-容量轮转SOP.md",
                 "role": "取数→推荐→副本模拟→裁定→执行→复验 六步 SOP",
                 "gap_filled": "补状态互知视图，使各活动状态读到同一执行前沿"},
                {"path": "references/26-联合审查与递归检视协议.md",
                 "role": "每轮 JR 三问 + 每 3 轮联合审查",
                 "gap_filled": "补执行/决策条目的机器判红，不替人工裁定"},
                {"path": "references/44-SKILL载荷下沉存档.md",
                 "role": "四步闭环 + 五类账 + M3 回流产生层",
                 "gap_filled": "补执行层到治理层之间的收据回流接口"},
                {"path": "scripts/budget_governor.py",
                 "role": "gc→sink→rotate 自动处置链 + verify 守恒",
                 "gap_filled": "只复用其执行器纪律，不重复容量控制"},
                {"path": "scripts/reflow.py",
                 "role": "跨项目双向回执（目标侧/来源侧）",
                 "gap_filled": "把回执思想内化为状态间执行收据消费"},
                {"path": "scripts/install_hosts.py",
                 "role": "安装回执四态 in-sync/drifted/stale/absent",
                 "gap_filled": "不冒充宿主同步，只消费其回执作为互知输入"},
                {"path": "scripts/cognitive_preflight.py",
                 "role": "RECALL/INTAKE 声明 + 真对账 + 判别力回测",
                 "gap_filled": "把声明合规推进到机械执行与状态回流"},
                {"path": "scripts/multiround_ablation.py",
                 "role": "分层逐轮 + 容量受限 + 复判触发",
                 "gap_filled": "给计划条目补执行收据和关键节点提炼"},
                {"path": "scripts/abstraction_lattice.py",
                 "role": "SOP/LOOP 关系量纲×粒度×层次×主次抽象格",
                 "gap_filled": "抽象饥饿/量纲缺口触发主动提炼，不重造 cognition_graph"},
                {"path": "references/125-R474-真实认知消费落地SOP.md",
                 "role": "surfacing→挑真相关→真应用→--record→追踪 reuse 1→2→3 消费五步",
                 "gap_filled": "补主动闭环视图的真实消费候选 surfacing，使消费每轮可见（reuse_engagement 同源·不重造量具）"},
            ],
        },
        "src_hash": _source_hash(),
        "items": items,
        "n_items": len(items),
        "n_exec": sum(1 for x in items if x.get("mode") == "EXECUTE"),
        "n_executed": sum(1 for x in items if x.get("mode") == "EXECUTE" and x.get("executed")),
        "n_decision": sum(1 for x in items if x.get("mode") == "DECISION"),
        "n_key": sum(1 for x in items if x.get("role") == "key"),
    }
    return plan


def validate(plan, registered_ids=None, fresh=False):
    errors, warnings = [], []
    reg = registered_ids if registered_ids is not None else set()
    items = plan.get("items") or []
    if not items:
        errors.append("主动闭环无 active items（空规则不算已启用）")
        return errors, warnings
    if len(items) > MAX_ACTIVE:
        errors.append("主动闭环条目 %d > 容量上限 %d" % (len(items), MAX_ACTIVE))

    # R318 补充守卫：先复用既有 loop/SOP，禁止以"新机制"名义重造轮子。
    borrowed = ((plan.get("protocol") or {}).get("borrowed_loops") or [])
    if len(borrowed) < 3:
        errors.append("主动闭环缺既有 loop/SOP 复用清单（%d<3，防重造守卫）" % len(borrowed))
    for b in borrowed:
        rel = str(b.get("path") or "")
        if not rel or not _eng(rel).exists():
            errors.append("复用清单路径不存在：%s（不得宣称复用空气）" % rel)
        if not b.get("role") or not b.get("gap_filled"):
            errors.append("复用清单 %s 缺 role/gap_filled（只补缺口，不整轮重造）" % rel)

    ids = [x.get("id") for x in items]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        errors.append("主动闭环 id 重复：%s" % dup)

    for x in items:
        iid = x.get("id") or "?"
        if x.get("role") == "key":
            if (x.get("support") or 0) < MIN_SUPPORT:
                errors.append("%s 声称 key 节点但 support=%s < %d"
                              % (iid, x.get("support"), MIN_SUPPORT))
            if not x.get("basis"):
                errors.append("%s 声称 key 节点但无 basis（提纲节点须声明依据）" % iid)
        if x.get("level") in ("META_MECHANISM", "MOTHER_RULE") and not x.get("basis"):
            errors.append("%s level=%s 但无 basis（层级不是自称）"
                          % (iid, x.get("level")))
        if x.get("mode") == "EXECUTE":
            if x.get("action") not in ACTION_SPECS:
                errors.append("%s action=%r 不在白名单（拒接任意命令）"
                              % (iid, x.get("action")))
            if x.get("blocking") and not x.get("executed"):
                # fresh 态观察项（R239 分流纪律）：新装工作区执行收据尚未生成，
                # 是「还没发生」的事实而非缺陷——降 WARN 并给生成命令；写过首条收据即自动恢复硬判。
                if fresh:
                    warnings.append("%s 执行层收据尚未生成（fresh 态观察项；跑 python active_cognition_loop.py --write 生成）" % iid)
                else:
                    errors.append("%s 执行层缺有效收据或输出已陈旧" % iid)
        elif x.get("mode") == "DECISION":
            if x.get("decision_required") and x.get("blocking"):
                ref = str(x.get("decision_ref") or "")
                if not ref or ref not in reg:
                    errors.append("%s 需裁定但登记号 %r 不存在（真对账非自填）"
                                  % (iid, ref))
            if x.get("decision_required") and not x.get("decision_ref"):
                warnings.append("%s 创作裁定未登记（非阻断，但不得冒充已闭环）" % iid)
        else:
            errors.append("%s mode=%r 越界" % (iid, x.get("mode")))
    return errors, warnings


def scan(write=False, root=None):
    d = mine(root)
    e, w = validate(d, _registered_ids(root))
    d["validation"] = {"errors": e, "warnings": w}
    if write:
        p = _eng(OUT_REL)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        # R493 收据自输出校准（R372 同族·裸路径扩展）：OUT_REL 被改写后，把最后一条
        # rc=0 acl_refresh 收据的 after 定格到当前视图。acl_refresh args 即 --write
        # （同代码路径），源变后裸 --write 使旧收据失配 → 假「缺有效收据」（实测 quirk）。
        # fail-safe：校准失败不阻断重派生；下次 --execute acl_refresh 仍可恢复。
        try:
            import receipt_rollover as _rr3
            _rr3.reconcile_self_output_latest(_receipts(), OUT_REL, _sha,
                                              _eng(RECEIPT_REL))
        except Exception:
            pass
    return d


def execute(actions, root=None, execute_all=False):
    targets = list(ACTION_SPECS) if execute_all else list(actions)
    unknown = [a for a in targets if a not in ACTION_SPECS]
    if unknown:
        return None, "未知动作 %s；只允许白名单：%s" % (unknown, sorted(ACTION_SPECS))
    # R320：按 after 依赖做稳定拓扑排序（声明依赖必须真生效，不做摆设字段）。例：
    # lattice_refresh.after=[dimension_reset] ⇒ 先重建 dimension-reflow 再建 AL，否则后写依赖会让先落收据即刻陈旧。
    ordered, target_set = [], set(targets)
    remaining = list(targets)
    while remaining:
        ready = [a for a in remaining
                 if all(dep not in target_set or dep in ordered
                        for dep in (ACTION_SPECS[a].get("after") or []))]
        if not ready:  # 循环依赖：fail-closed，不静默按原序
            return None, "动作依赖成环，无法拓扑排序：%s" % remaining
        for a in ready:
            ordered.append(a)
            remaining.remove(a)
    targets = ([a for a in ordered if a != "budget_refresh"] + ["budget_refresh"]) if execute_all and "budget_refresh" in ordered else ordered  # R382预算写层轮转最后执行，等全部派生刷新后再跑；否则中间态pre-gate必红，自动轮转形同虚设
    # R363 P3：执行前先把超窗的旧收据压缩迁入冷层（不删证据），热文件只留最近K条，
    # 防止每次动作全量重写无限增长的历史 JSON。失败不静默：降级为保持原热文件并留 stderr。
    try:
        import receipt_rollover as _rr
        _rr.rollover(root=None, keep_last=_rr.KEEP_LAST)
    except Exception as _re:
        print("receipt rollover 失败（保留原热收据继续）：%s" % str(_re)[:160], file=sys.stderr)
    receipts = _receipts()
    done = []
    receipt_path = _eng(RECEIPT_REL)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    for action in targets:
        if action == "budget_refresh" and execute_all: __import__("cognition_loop_ext").pre_budget_refresh(root, execute_all)  # R382: rotate pre-gate need P5 derived + DS fresh
        spec = ACTION_SPECS[action]
        before = {rel: _sha(rel) for rel in spec["outputs"]}
        cmd = [sys.executable, str(_eng(spec["script"]))] + spec["args"]
        rc, stdout, stderr = 124, "", "TIMEOUT after %ss" % ACTION_TIMEOUT
        # Windows 控制台默认 GBK：子脚本 print ↔/✓ 会 UnicodeEncodeError，成功写盘仍 rc=1（实测）；子进程统一
        # UTF-8 编码/解码，成功与失败不再取决于终端代码页。
        child_env = dict(os.environ)
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            p = subprocess.run(cmd, cwd=str(_eng(".")), text=True,
                               encoding="utf-8", errors="replace",
                               env=child_env, capture_output=True,
                               timeout=ACTION_TIMEOUT)
            rc, stdout, stderr = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as ex:
            stdout = (ex.stdout or "") if isinstance(ex.stdout, str) else ""
            stderr = (ex.stderr or "") if isinstance(ex.stderr, str) else ""
            stderr = ("TIMEOUT after %ss\n" % ACTION_TIMEOUT) + stderr
        if action == "budget_refresh" and execute_all: receipts = __import__("cognition_loop_ext").reload_receipts(receipt_path, receipts)
        after = {rel: _sha(rel) for rel in spec["outputs"]}
        rid = "EX-%s-%s" % (action, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        receipts["receipts"].append({
            "id": rid,
            "action": action,
            "cmd": [spec["script"]] + spec["args"],
            "rc": rc,
            "stdout_sha": hashlib.sha256(stdout.encode("utf-8", "replace")).hexdigest()[:16],
            "stderr_tail": stderr[-500:],
            "before": before,
            "after": after,
            "src_hash": _source_hash(),
            "at": datetime.now(timezone.utc).isoformat(),
        })
        # R363：total=热+冷全量，每追加+1（否则轮转后停在旧值）；receipt每动作即落盘。
        if receipts.get("cold") is not None:
            receipts["total_receipts"] = receipts["cold"]["total_receipts"] = int(receipts.get("total_receipts") or (len(receipts["receipts"]) - 1)) + 1
        receipt_path.write_text(json.dumps(receipts, ensure_ascii=False, indent=1) + "\n",
                                encoding="utf-8")
        done.append((action, rc, rid))
    d = scan(write=True, root=root)
    # R372：收尾 scan 自写 OUT_REL 后，只校准执行器自身 acl_refresh 的最终哈希（见 receipt_rollover）。
    import receipt_rollover as _rr2; _rr2.reconcile_self_output(receipts, done, OUT_REL, _sha, receipt_path)
    d = scan(write=False, root=root)
    # R375：execute-all在收据终态对账之后自动刷新 growth_loop/attention_telemetry/executive_brief。
    import cognition_loop_ext as _ce; post = _ce.post_execute(root, execute_all)
    # R320：不再收尾重算AL；R372补执行器自身输出收据对账；R375 post自动刷新P5派生层。
    return {"done": done, "validation": d["validation"], "post_execute": post}, None

def _declared_output_deps():
    """从各动作脚本的 _src_hash 真实输入推导「该动作消费了谁的产物」。

    返回 {action: {dep_action, ...}}。只做静态解析（AST 读字符串常量），
    不执行脚本——避免副作用。
    """
    import ast as _ast
    out_idx = {}
    for k, v in ACTION_SPECS.items():
        for o in (v.get("outputs") or []):
            out_idx[o] = k
    deps = {}
    for k, v in ACTION_SPECS.items():
        script = v.get("script")
        try:
            txt = Path(str(_eng(script))).read_text(encoding="utf-8")
            tree = _ast.parse(txt)
        except Exception:
            deps[k] = set()
            continue
        # 模块级字符串常量表（IDX = "archive/.criteria-index.json" 等）——
        # _src_hash 常写成 for f in (IDX, MD) 用 Name 引用而非字面量，
        # 只看 Constant 会漏（R330 实测 metabolism 依赖 meta-distill 被漏）。
        consts = {}
        for n in tree.body:
            if isinstance(n, _ast.Assign):
                for tg in n.targets:
                    if isinstance(tg, _ast.Name) and isinstance(n.value, _ast.Constant) \
                            and isinstance(n.value.value, str):
                        consts[tg.id] = n.value.value
        strs = []
        for n in _ast.walk(tree):
            if isinstance(n, _ast.FunctionDef) and n.name in (
                    "_src_hash", "_source_hash", "_sources_hash"):
                for c in _ast.walk(n):
                    if isinstance(c, _ast.Constant) and isinstance(c.value, str):
                        strs.append(c.value)
                    elif isinstance(c, _ast.Name) and c.id in consts:
                        strs.append(consts[c.id])
        d = set()
        for s in strs:
            if s in out_idx and out_idx[s] != k:
                d.add(out_idx[s])
        deps[k] = d
    return deps


def _topo_complete_errors():
    """R330 拓扑依赖完整性：after 声明须覆盖 _src_hash 真实输入依赖。

    第一性：用户指出「改源→派生旧→再派生→又改源」的涟漪链，正确解法是
    严格按拓扑顺序一次跑完 execute-all，而非手动逐个补。但 after 声明
    是手写的、会漏——R329 实测 cognition_graph/multiround_ablation 两次
    漏声明、acl_refresh 依赖 multiround_ablation 也被漏。本判据从各脚本
    _src_hash 的输入自动推导真实依赖，与 after 声明对账：漏声明判红。
    这不是「再补一条 after」，是把「after 会漏」变成可机检。
    """
    errors = []
    deps = _declared_output_deps()
    for k, d in deps.items():
        if not d:
            continue
        declared = set(ACTION_SPECS[k].get("after") or [])
        missing = d - declared
        if missing:
            errors.append(
                "ACTION 拓扑不完整：%s 的 _src_hash 依赖 %s 的产物，但 after 未声明"
                "（漏声明→按拓扑跑完仍陈旧、手动逐个补无底洞）"
                % (k, ", ".join(sorted(missing))))
    return errors


def check(root=None, fresh=False):
    errors, warnings, rows = [], [], []
    errors.extend(_topo_complete_errors())
    cur = _load(OUT_REL)
    if cur is None:
        # fresh 态：载体未生成是「还没发生」的事实——降观察项并给生成方式，不冒充已闭环。
        if fresh:
            warnings.append("主动闭环载体尚未生成（fresh 态观察项；跑 python active_cognition_loop.py --write 生成）")
            rows.append({"item": "ACL", "level": "体检位", "doc": "观察项",
                         "guard": "WARN（fresh 态载体未生成）", "note": "载体缺失"})
        else:
            errors.append("主动闭环载体未生成：须 python active_cognition_loop.py --write")
            rows.append({"item": "ACL", "level": "体检位", "doc": "未通过",
                         "guard": "ERROR（不可执行）", "note": "载体缺失"})
        return errors, warnings, rows
    if cur.get("src_hash") != _source_hash():
        errors.append("主动闭环源哈希陈旧：%s ≠ %s（须 --write 重派生）"
                      % (str(cur.get("src_hash"))[:12], _source_hash()))
    e, w = validate(cur, _registered_ids(root), fresh=fresh)
    errors.extend(e)
    warnings.extend(w)
    ok_s, _ = selftest()
    if not ok_s:
        errors.append("主动闭环自证未通过（判别力退化：坏样本未被抓出）")
    rows.append({
        "item": "ACL", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（无执行收据/收据陈旧/任意命令/裁定无登记/key 无 support 或 basis/自证退化）",
        "note": "主动闭环：%d 条（执行 %d/%d 已回执，决策 %d，key %d），实跑 %d err / %d warn"
                % (cur.get("n_items", 0), cur.get("n_executed", 0), cur.get("n_exec", 0),
                   cur.get("n_decision", 0), cur.get("n_key", 0), len(e), len(w)),
    })
    return errors, warnings, rows


def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = {
        "protocol": {"borrowed_loops": [
            {"path": "references/52-方法论loop与写作逻辑链.md",
             "role": "四段 loop", "gap_filled": "执行收据"},
            {"path": "references/36-容量轮转SOP.md",
             "role": "六步 SOP", "gap_filled": "状态互知"},
            {"path": "scripts/reflow.py",
             "role": "双向回执", "gap_filled": "执行收据消费"},
        ]},
        "items": [
            {"id": "E1", "mode": "EXECUTE", "action": "metabolism_refresh",
             "blocking": True, "executed": True, "role": "leaf", "level": "MECHANISM"},
            {"id": "D1", "mode": "DECISION", "decision_required": True,
             "blocking": True, "decision_ref": "X19", "role": "key", "support": 3,
             "basis": "用户指令+gate FAIL+多轮计划", "level": "META_MECHANISM"},
        ]
    }
    reg = {"X19"}
    e0, _ = validate(base, reg)
    rep(not e0, "正例无误报（%d err）" % len(e0))

    b1 = json.loads(json.dumps(base))
    b1["items"][0]["executed"] = False
    e1, _ = validate(b1, reg)
    rep(any("缺有效收据" in x for x in e1), "注入未执行被抓出")

    b2 = json.loads(json.dumps(base))
    b2["items"][1]["decision_ref"] = "X999-NOTEXIST"
    e2, _ = validate(b2, reg)
    rep(any("登记号" in x for x in e2), "注入裁定断链被抓出")

    b3 = json.loads(json.dumps(base))
    b3["items"][1]["support"] = 2
    e3, _ = validate(b3, reg)
    rep(any("support" in x for x in e3), "注入无支撑 key 节点被抓出")

    b4 = json.loads(json.dumps(base))
    b4["items"][0]["action"] = "rm -rf /"
    e4, _ = validate(b4, reg)
    rep(any("白名单" in x for x in e4), "注入任意命令被拒绝")

    b5 = json.loads(json.dumps(base))
    b5["items"][1]["basis"] = ""
    e5, _ = validate(b5, reg)
    rep(any("basis" in x for x in e5), "注入元层无依据被抓出")

    b6 = json.loads(json.dumps(base))
    b6["protocol"]["borrowed_loops"] = []
    e6, _ = validate(b6, reg)
    rep(any("防重造守卫" in x for x in e6), "注入不查既有 loop/SOP 被抓出")
    b7 = json.loads(json.dumps(base))
    b7["items"].append({"id": "CONSUME-M-900", "mode": "DECISION", "decision_required": False,
                        "blocking": False, "role": "leaf", "level": "MECHANISM",
                        "source": "reuse_engagement", "trigger": "consume_candidate"})
    e7, _ = validate(b7, reg)
    rep(not any("CONSUME-M-900" in x for x in e7),
        "消费候选条目过 validate（decision_required=False 不索登记号·R474）")
    # R474b 消费候选挑选纯函数判别力（不触盘·合成注入·M-227 分档）
    _fad = [{"ref": "M-1", "count": 1, "age_rounds": 50},
            {"ref": "N-2", "count": 0, "age_rounds": 30},
            {"ref": "C-3", "count": 1, "age_rounds": 10},
            {"ref": "M-4", "count": 0, "age_rounds": 40}]
    _fpos = {"M-1": {"position": "landed_not_reused", "count": 1},
             "N-2": {"position": "landed_not_reused", "count": 0},
             "M-4": {"position": "dormant", "count": 0}}
    _r1, _k1, _p1 = _pick_consume(_fad, _fpos)
    rep(_r1 == "M-1" and _p1 == (1, 1, 1, 1), "一步池优先（reflowed∧reuse=1·最旧先）")
    _fpos2 = {"N-2": {"position": "landed_not_reused", "count": 0},
              "M-4": {"position": "dormant", "count": 0}}
    _r2, _k2, _ = _pick_consume(_fad, _fpos2)
    rep(_r2 == "N-2", "落地需二兜底（无一步池）")
    _fad2 = [{"ref": "C-3", "count": 1, "age_rounds": 10},
             {"ref": "N-2", "count": 0, "age_rounds": 30}]
    _r3, _k3, _p3 = _pick_consume(_fad2, {})
    rep(_r3 == "C-3" and _p3 == (0, 0, 1, 0), "推广段兜底（无回流池·C-3 reuse=1）")
    # R484 C 机制：disposition 排除已处置候选（轮转槽释放·不动率分母）
    _r4, _k4, _p4 = _pick_consume(_fad, _fpos, disposition={"M-1"})
    rep(_r4 == "N-2" and _p4 == (0, 1, 1, 1), "disposition 排除一步候选 M-1→落 land0 N-2（轮转槽释放）")
    # R485 首触率非实例修复：休眠海洋首触评估档（消除 surfacing 域覆盖盲区·最低优先）
    _fad3 = [{"ref": "D-1", "count": 0, "age_rounds": 20},
             {"ref": "D-2", "count": 0, "age_rounds": 5}]
    _fpos3 = {"D-1": {"position": "dormant", "count": 0},
              "D-2": {"position": "dormant", "count": 0}}
    _r5, _k5, _p5 = _pick_consume(_fad3, _fpos3)
    rep(_r5 == "D-1" and "首触评估" in _k5 and _p5 == (0, 0, 0, 2),
        "休眠海洋首触档（暖档全空→surfacing 休眠·最旧先·消除首触盲区）")
    _r6, _k6, _p6 = _pick_consume(_fad3, _fpos3, disposition={"D-1"})
    rep(_r6 == "D-2" and _p6 == (0, 0, 0, 1), "首触档尊重 disposition（D-1 处置→D-2 顶替）")
    _fpos4 = dict(_fpos3)
    _fpos4["N-9"] = {"position": "landed_not_reused", "count": 0}
    _fad4 = _fad3 + [{"ref": "N-9", "count": 0, "age_rounds": 99}]
    _r7, _k7, _p7 = _pick_consume(_fad4, _fpos4)
    rep(_r7 == "N-9" and "落地需二" in _k7 and _p7[3] == 2,
        "暖档优先（land0 非空→surfacing 暖非休眠·首触档让位）")
    # R493 工作上下文感知 surfacing（首触率瓶颈·非实例修复·合成注入·N-381）
    _ftexts = {"M-1": "跨设备认知共享回流飞轮桥接视图白名单",
               "N-2": "投标转换器实例修复",
               "C-3": "认知控制平面调度事件账本收据护栏回滚",
               "M-4": "休眠海洋首触评估样本"}
    _r8, _k8, _p8, _m8 = _pick_consume_context(_fad, _fpos, None, _ftexts, ["共享", "回流"])
    rep(_r8 == "M-1" and _m8 == "relevant" and "工作相关" in _k8,
        "上下文感知：一步池 M-1 命中共享/回流→surface（相关优先·近邻序不变时同选）")
    _r9, _k9, _p9, _m9 = _pick_consume_context(_fad, _fpos, None, _ftexts, ["区块链"])
    rep(_r9 is None and _m9 == "no-relevant",
        "上下文感知：四档池无命中→诚实报零（不强 surface 无关候选·反通胀）")
    _r10, _k10, _p10, _m10 = _pick_consume_context(_fad, _fpos, None, _ftexts, [])
    rep(_m10 == "no-context" and _r10 == "M-1",
        "上下文感知：空 keywords→回退近邻序（向后兼容·surfacing 不因缺上下文而死）")
    _r11, _k11, _p11, _m11 = _pick_consume_context(_fad, _fpos, None, _ftexts,
                                                   ["区块链"], 493, 494)
    rep(_m11 == "stale-context" and _r11 == "M-1",
        "上下文感知：上下文轮过期（493≠494）→回退近邻序（防过期上下文静默杀死 surfacing）")
    # 暖档全不相关·休眠档有相关→surface 休眠（工作相关跨档优先于暖档近邻）
    _fad5 = [{"ref": "N-2", "count": 0, "age_rounds": 30},
             {"ref": "M-4", "count": 0, "age_rounds": 40}]
    _fpos5 = {"N-2": {"position": "landed_not_reused", "count": 0},
              "M-4": {"position": "dormant", "count": 0}}
    _ftexts5 = {"N-2": "投标转换器实例", "M-4": "跨设备共享回流休眠候选"}
    _r12, _k12, _p12, _m12 = _pick_consume_context(_fad5, _fpos5, None, _ftexts5,
                                                   ["共享", "回流"])
    rep(_r12 == "M-4" and _m12 == "relevant" and "首触评估" in _k12,
        "上下文感知：暖档不相关→休眠档相关候选 surface（首触评估档·跨档相关优先）")
    # R493.1 相关集内分数降序先：低分老候选让位高分新候选（真相关代理·实测 C-294 教训）
    _fad6 = [{"ref": "N-5", "count": 0, "age_rounds": 200},
             {"ref": "N-6", "count": 0, "age_rounds": 10}]
    _fpos6 = {"N-5": {"position": "landed_not_reused", "count": 0},
              "N-6": {"position": "landed_not_reused", "count": 0}}
    _ftexts6 = {"N-5": "白名单漏项增补",
                "N-6": "吸收率surfacing首触复用回流消费诊断"}
    _r13, _k13, _p13, _m13 = _pick_consume_context(
        _fad6, _fpos6, None, _ftexts6,
        ["共享", "回流", "白名单", "surfacing", "吸收", "消费", "首触", "复用"])
    rep(_r13 == "N-6" and _m13 == "relevant",
        "相关集分数降序先：N-6 高分（6 词命中）胜 N-5 低分（1 词命中）·龄降序仅平手")
    # R493.2 防自指地板：同轮登记（age=0）不占上下文 surfacing 槽（认知须先于工作）
    _fad7 = [{"ref": "N-7", "count": 0, "age_rounds": 0},
             {"ref": "N-8", "count": 0, "age_rounds": 11}]
    _fpos7 = {"N-7": {"position": "landed_not_reused", "count": 0},
              "N-8": {"position": "landed_not_reused", "count": 0}}
    _ftexts7 = {"N-7": "共享回流飞轮桥接白名单吸收消费首触复用跨设备认知控制平面",
                "N-8": "surfacing近邻序非相关序诊断"}
    _r14, _k14, _p14, _m14 = _pick_consume_context(
        _fad7, _fpos7, None, _ftexts7,
        ["共享", "回流", "surfacing", "吸收", "首触", "复用"])
    rep(_r14 == "N-8" and _m14 == "relevant",
        "防自指：N-7 同轮登记（age=0·关键词全命中）让位 N-8 前轮真命中（认知须先于工作）")
    # 龄 unknown 不排除（诚实不假装知龄·宁 surface 供评估）
    _fad8 = [{"ref": "N-10", "count": 0, "age_rounds": None}]
    _fpos8 = {"N-10": {"position": "landed_not_reused", "count": 0}}
    _ftexts8 = {"N-10": "共享飞轮桥接白名单"}
    _r15, _k15, _p15, _m15 = _pick_consume_context(
        _fad8, _fpos8, None, _ftexts8, ["共享", "飞轮"])
    rep(_r15 == "N-10" and _m15 == "relevant",
        "防自指：龄 unknown 不排除（诚实·供评估不假装知龄）")
    # 纯函数判别力：_context_score 命中计数＋_extract_entry_texts 条目文本抽取
    rep(_context_score("跨设备认知共享回流", ["共享", "回流", "吸收"]) == 2,
        "_context_score 关键词命中计数（大小写不敏感·子串·缺文本=0）")
    _etext = ("## R493 认知登记\n\n- **N-900（R493·测试）**：共享飞轮正文\n"
              "- borrowed_from: C-1\n- **N-901（R493·测试）**：第二条正文\n")
    _ext = _extract_entry_texts(_etext)
    rep("共享飞轮正文" in _ext.get("N-900", "") and "borrowed_from" in _ext.get("N-900", "")
        and "第二条正文" in _ext.get("N-901", "") and "borrowed_from" not in _ext.get("N-901", ""),
        "_extract_entry_texts 条目文本抽取（含子行·下一条目为界·ENTRY_RE 单源）")
    _etext2 = "**N-900（R1）**：首次\n**N-900（R2）**：二次\n"
    rep("首次" in _extract_entry_texts(_etext2).get("N-900", "")
        and "二次" not in _extract_entry_texts(_etext2).get("N-900", ""),
        "_extract_entry_texts 重复编号取首次出现（与 parse_growth_entries 同纪律）")
    rep(all(int(s.get("support", 0)) >= 1 for s in ACTION_SPECS.values()),
        "动作规格自带 support（新增动作不再触发硬编码 KeyError）")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--execute", action="append", default=[])
    ap.add_argument("--execute-all", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.execute or a.execute_all:
        out, err = execute(a.execute, a.root, a.execute_all)
        if err:
            print("execute 拒绝：%s" % err, file=sys.stderr)
            return 2
        print("executed %s；validation %d err / %d warn；P5 post=%s"
              % (out["done"], len(out["validation"]["errors"]),
                 len(out["validation"]["warnings"]), out.get("post_execute") or "未触发（单项execute）"))
        return 1 if out["validation"]["errors"] else 0
    if a.check:
        e, w, rows = check(a.root)
        for r in rows:
            print("[%s] %s｜%s" % (r["doc"], r["guard"], r["note"]))
        for x in e:
            print("ERROR", x)
        for x in w:
            print("WARN", x)
        return 1 if e else 0
    d = scan(write=a.write, root=a.root)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("主动认知闭环：%d 条（执行 %d/%d，决策 %d，key %d）｜validation %d err / %d warn"
              % (d["n_items"], d["n_executed"], d["n_exec"], d["n_decision"],
                 d["n_key"], len(d["validation"]["errors"]),
                 len(d["validation"]["warnings"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
