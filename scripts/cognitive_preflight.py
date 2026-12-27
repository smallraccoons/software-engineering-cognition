#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cognitive_preflight · 认知前置审计母机制（R317）。

## 第一性：为什么这是"机制"而不是"提醒"

用户的两条规则此前只存在于**对话提醒 / 用户级记忆**：
  R1「历史检索须覆盖全射程，不能只看近七天；并行搜历史对话、内部资料、本地项目文件」
  R2「对用户的指令要辩证执行：方向可能对，但指令闭环可能有缺陷、多指令可能矛盾；
      先梳理闭环补充、矛盾消融、显式化说出变化，明显差距才确认」

提醒靠"我记得"——在场依赖三缺：无声明载体 / 无元门禁 / 换人不可复现。
本模块把两条规则变成**可复算的协议 + 声明载体 + 元门禁**：

  面 A RECALL：审计「检索动作的射程声明」。缺陷量＝用局部射程(近七天)下全称
      否定断言（"历史无此认知"）。判据量＝三源覆盖×全射程证据×七天陷阱显式化。
  面 B INTAKE：审计「指令摄入的辩证声明」。缺陷量＝字面执行有缺陷/互矛盾的
      指令。判据量＝闭环五要素×矛盾四步登记×delta显式化×差距分级。
  面 C PROBE（R410）：审计「探针/环境类否定断言的证据面」。缺陷量＝由单一探针
      失败推出全称否定（实例：对镜像 registry 跑 whoami 得 ENEEDAUTH 即判
      『本机无凭证』——探针目标错位＋误导信号当缺席证据；同型误判在 R200/
      R249/R250/R268 复发，R369 才被 scope 路由实证推翻）。判据量＝证据面
      枚举（≥2 独立面）×逐面 evidence×真目标阳性探针×凭证掩码。单探针失败
      只支持『该探针窗口内无命中』。

两面具同一骨架：**声明(derived) → 真对账(非自填) → 判别力回测(selftest)**。
登记在 criteria-index 的 cell=["CRITERION","JUDGE"]；元门禁 cognition_gate
的 check_cognitive_preflight 消费本模块。

## 诚实边界（不造假达标）

  · 本模块**不执行检索、不裁定指令对错**——它审"检索/摄入动作是否被声明且合规"，
    与 multiround_ablation「产计划不执行」同构；执行属运行时动作，裁定留人。
  · conversation_search 实测物理锁近七天（传早日期 HTTP 400，无参返回近七天窗），
    **不可用于全射程**；全射程必须由跨会话本地 transcript(jsonl) 承担。
    这是世界知识约束，硬编码进协议，不靠调用者自觉。
  · 声明初始为空 = "尚未发生运行时动作"的正常态，报 WARN 不判红；但协议骨架
    必须完整，否则空规则不算已启用 → ERROR。

用法：
  python cognitive_preflight.py --write                 # 生成/刷新协议骨架
  python cognitive_preflight.py --record --kind recall --spec-json '{...}'
  python cognitive_preflight.py --record --kind intake --spec-json '{...}'
  python cognitive_preflight.py --check                 # 体检
  python cognitive_preflight.py --selftest              # 判别力回测
  python cognitive_preflight.py --trigger --query "问题描述或问题型"  # 记忆触发检索（R464 机制②）
  python cognitive_preflight.py --json                  # 打印全量
输出 archive/.cognitive-preflight.json（可复算、hash 封存）。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
try:
    import paths as _P  # noqa: E402
except Exception:  # pragma: no cover - 兼容无 paths 的裸调用
    _P = None

OUT_REL = "archive/.cognitive-preflight.json"
CONTRA_BOOK = "contradictions.md"

# ---- 协议骨架（唯一真相源；换人按此执行结果一致）----------------------------
PROTOCOL = {
    "recall": {
        "sources": ["history_chat", "internal_docs", "local_project_files"],
        "source_defs": {
            "history_chat": "conversation_search（实测锁近七天，仅作近期旁证）"
                            " ＋ 跨会话本地 transcript(jsonl)（全射程主载体）",
            "internal_docs": "library_search / ima / 腾讯文档 / 乐享（内部资料全源）",
            "local_project_files": "Glob / Grep / Read 本地项目文件（含 references/archive/memory）",
        },
        "seven_day_trap": (
            "conversation_search 默认时间窗＝近七天；传早日期 start_date 实测 HTTP 400。"
            "故『用它覆盖全射程』为假命题——全射程须由本地 transcript 承担。"
        ),
        "full_range_rule": (
            "history_chat.transcript_backed=true 且 window_days>7 才允许 full_range；"
            "否则近七天证据不得支撑全称否定断言。"
        ),
        "negative_claim_guard": (
            "断言『历史无 X / 从无先例』前须三源全查且逐源留 evidence；"
            "缺任一源 → 只能报『某源窗口内无命中』，不得全称否定。"
        ),
    },
    "intake": {
        "closed_loop": ["goal", "boundary", "criterion", "acceptance", "exit"],
        "axes": ["dialectic", "closure_gap", "contradiction", "delta", "gap_grade"],
        "contradiction_four_step": ["parallel_text", "domain_split",
                                    "attribution", "ruling_and_guard"],
        "attribution_classes": ["域混用", "口径漂移", "状态轴错位", "指针断链(环)"],
        "gap_grade": {
            "autonomous": (
                "技术性闭环缺陷/可用第一性＋世界知识消解 → 自主补齐，显式化 delta。"
            ),
            "confirm": (
                "价值取舍 / 影响面大 / 指令真矛盾无法自主裁定 → 显式列出，请人确认。"
            ),
        },
        "watchman": (
            "人做守夜人不是效率阻碍者：默认自主推进；确认只在『明显差距』触发，"
            "不得泛化为事事请示。"
        ),
        "delta_rule": "每条 gap 必有 before→after 的 delta，且 before != after（空 delta 不算显式化）。",
    },
    "probe": {
        "evidence_surfaces": [
            "true_target_routing",
            "config_store",
            "alternate_path",
            "historical_contrast",
        ],
        "surface_defs": {
            "true_target_routing": (
                "真目标路由：显式 --registry / scope 路由 / 真端点直连"
                "（证明探针路径本身可达，而非目标不可达）"
            ),
            "config_store": (
                "配置库直读：~/.npmrc / 环境变量 / 项目本地配置"
                "（只记存在性与标识，凭证值掩码）"
            ),
            "alternate_path": (
                "替代路径：替代命令 / API / 工具自带诊断子命令"
                "（如对真 registry 的 whoami）"
            ),
            "historical_contrast": (
                "历史对照：同目标的历史收据 / 台账"
                "（如成功发布回执、growth-ledger 条目）"
            ),
        },
        "single_probe_rule": (
            "单一探针失败只支持『该探针窗口内无命中』，不得全称否定。"
            "探针报错须先区分『目标不可达 / 认证不被接受 / 误导信号』与『对象不存在』——"
            "误导信号（如对镜像 registry 的 ENEEDAUTH）不算缺席证据。"
        ),
        "surface_rule": (
            "断言『X 不存在 / 不可用 / 无凭证』前须枚举 ≥2 个独立探针面并逐面留 evidence；"
            "至少一面须为真目标阳性探针（positive_probe=true），"
            "否则无法区分『探针不可达』与『对象不存在』。"
        ),
        "mask_rule": (
            "凭证类证据只记存在性与标识（用户名 / registry / 路径），不得回显 token 值；"
            "掩码输出（_authToken=*** 或 npm_***）才算有效证据。"
        ),
    },
}


def _eng(rel):
    if _P is not None:
        return _P.eng(rel)
    return Path(DEFAULT_ROOT) / rel


def _proto_hash():
    return hashlib.sha256(
        json.dumps(PROTOCOL, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]


def _load(rel=None):
    p = _eng(rel or OUT_REL)
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _wire(root=None):
    """真实读 contradictions.md 已登记编号，供 INTAKE 真对账（非自填）。"""
    ids = set()
    try:
        sys.path.insert(0, SCRIPT_DIR)
        import ledger_paths as _lp  # noqa: E402
        sys.path.remove(SCRIPT_DIR)
        p = _lp.resolve(root or DEFAULT_ROOT, CONTRA_BOOK)
        txt = Path(p).read_text(encoding="utf-8")
        ids = set(re.findall(r"(?m)^#{2,3}\s*(X\d+(?:-[A-Z0-9]+)?)", txt))
    except Exception:
        pass
    return ids


# ---- 纯函数校验：check 与 selftest 共用 --------------------------------------
def validate(plan, registered_ids=None):
    """返回 (errors, warnings)。判据量对齐缺陷量，真对账非自填。"""
    errors, warnings = [], []
    registered = registered_ids if registered_ids is not None else set()

    proto = plan.get("protocol") or {}
    for face in ("recall", "intake", "probe"):
        if not proto.get(face):
            errors.append("协议骨架缺 %s 面（空规则不算已启用）" % face)

    decls = plan.get("declarations") or []
    if not decls:
        warnings.append("尚无运行时动作声明（正常初始态）：须 --record 登记检索/摄入动作")
        return errors, warnings

    for i, d in enumerate(decls, 1):
        kind = d.get("kind")
        if kind == "recall":
            errors.extend(_validate_recall(i, d))
        elif kind == "intake":
            errors.extend(_validate_intake(i, d, registered))
        elif kind == "probe":
            errors.extend(_validate_probe(i, d))
        else:
            errors.append("声明#%d kind=%r 非 recall/intake/probe（射程外不报通过）" % (i, kind))
    return errors, warnings


def _validate_recall(i, d):
    """RECALL 面：否定断言的全射程守卫。"""
    out = []
    claim = d.get("claim") or ""
    if not claim:
        out.append("RECALL#%d 缺 claim（审什么没声明）" % i)
    sources = d.get("sources") or {}
    proto_src = PROTOCOL["recall"]["sources"]
    missing = [s for s in proto_src if s not in sources]
    is_negative = bool(d.get("claim_is_negative"))

    # 三源覆盖：否定断言必须三源齐全；肯定断言缺源只报 WARN（区分射程）
    if is_negative and missing:
        out.append("RECALL#%d 全称否定断言缺源 %s——只能报『某源窗口内无命中』"
                   % (i, missing))
    elif missing:
        out.append("RECALL#%d 三源声明不齐 %s（射程未声明）" % (i, missing))

    # 逐源 evidence：声称 checked 却无 evidence = 自填
    no_ev = [s for s, v in sources.items()
             if (v or {}).get("checked") and not (v or {}).get("evidence")]
    if no_ev:
        out.append("RECALL#%d 源 %s 声称已查但无 evidence（自填不算核验）" % (i, no_ev))

    # 七天陷阱：history_chat 用近七天且无 transcript 补位却声称 full_range
    hc = sources.get("history_chat") or {}
    window_days = hc.get("window_days", 0) or 0
    seven_day = (window_days <= 7) and not hc.get("transcript_backed")
    full_range = bool(d.get("full_range"))
    if is_negative and (not full_range or seven_day):
        out.append("RECALL#%d 否定断言无全射程证据：full_range=%s、history window=%sd、"
                   "transcript_backed=%s（近七天不得撑全称否定）"
                   % (i, full_range, window_days, bool(hc.get("transcript_backed"))))
    # 空规则不算已启用：三源 hits 全 0 却 full_range
    hits = sum((v or {}).get("hits", 0) or 0 for v in sources.values())
    if full_range and hits == 0:
        out.append("RECALL#%d 三源 hits 全 0 却声明 full_range（空规则不算已启用）" % i)
    return out


def _validate_probe(i, d):
    """PROBE 面：探针/环境类否定断言的证据面守卫（R410）。

    缺陷量＝由单一探针失败推出全称否定断言（实例：对镜像 registry 跑 whoami 得
    ENEEDAUTH 即判『本机无凭证』——探针目标错位＋误导信号当缺席证据）。
    判据量＝证据面枚举（≥2 独立面）×逐面 evidence×真目标阳性探针×凭证掩码。
    与 recall 面同骨架：单探针失败只支持『该探针窗口内无命中』。
    """
    out = []
    claim = d.get("claim") or ""
    if not claim:
        out.append("PROBE#%d 缺 claim（断言了什么没声明）" % i)
    is_negative = bool(d.get("claim_is_negative"))
    surfaces = d.get("surfaces") or {}
    proto_surfaces = PROTOCOL["probe"]["evidence_surfaces"]
    checked = {s: v for s, v in surfaces.items() if (v or {}).get("checked")}

    # 射程外表面名：不报通过（与 recall 三源对账同纪律）
    unknown = [s for s in surfaces if s not in proto_surfaces]
    if unknown:
        out.append("PROBE#%d 证据面 %s 不在协议内（可用面：%s）"
                   % (i, unknown, proto_surfaces))

    if is_negative:
        # ≥2 个独立证据面：单探针失败不得全称否定
        if len(checked) < 2:
            out.append("PROBE#%d 单探针失败不得支撑全称否定（已查面 %d < 2：%s）"
                       % (i, len(checked), sorted(checked)))
        # 逐面 evidence：声称 checked 却无 evidence = 自填
        no_ev = [s for s, v in checked.items() if not (v or {}).get("evidence")]
        if no_ev:
            out.append("PROBE#%d 面 %s 声称已查但无 evidence（自填不算核验）" % (i, no_ev))
        # 真目标阳性探针：探针路径本身须可达，否则『不可达』与『不存在』不可分
        if not any((v or {}).get("positive_probe") for v in checked.values()):
            out.append("PROBE#%d 否定断言无真目标阳性探针（探针失败≠对象不存在；"
                       "须先证明探针路径可达）" % i)

    # 凭证掩码：证据不得带 token 值（发布纪律：token 只从环境读，不写文件/对话/日志）
    for s, v in checked.items():
        ev = str((v or {}).get("evidence") or "")
        if re.search(r"npm_[A-Za-z0-9]{16,}", ev) or re.search(r"_authToken=(?!\*)\S+", ev):
            out.append("PROBE#%d 面 %s 证据携带未掩码凭证（须掩码为 *** 或仅记路径/存在性）"
                       % (i, s))
    return out


def _validate_intake(i, d, registered):
    """INTAKE 面：闭环/矛盾/delta/差距分级。"""
    out = []
    dirs = d.get("directives") or []
    if not dirs:
        out.append("INTAKE#%d 无 directives（摄入对象为空）" % i)

    # 闭环五要素：逐条指令检查；允许用 gap 显式声明缺口，但不得静默缺失
    gaps = {str(g.get("directive", "")) for g in (d.get("gaps") or [])}
    closed = d.get("closed_loop") or {}
    for k in PROTOCOL["intake"]["closed_loop"]:
        if not closed.get(k) and k not in gaps:
            out.append("INTAKE#%d 闭环要素 %s 缺失且未登记为 gap" % (i, k))

    # gap → delta：每个 gap 必须有 before→after 且非空
    deltas = {str(x.get("directive", "")) for x in (d.get("delta") or [])}
    for g in (d.get("gaps") or []):
        key = str(g.get("directive", ""))
        if key not in deltas:
            out.append("INTAKE#%d gap[%s] 无对应 delta（缺口未显式化）" % (i, key))
    for x in (d.get("delta") or []):
        if x.get("before") == x.get("after"):
            out.append("INTAKE#%d delta[%s] before==after（空 delta 不算显式化）"
                       % (i, x.get("directive")))

    # 矛盾：双方 id 必须在 directives 内（真对账非凭空）；须走四步且登记
    n_dir = len(dirs)
    for c in (d.get("contradictions") or []):
        a, b = c.get("a"), c.get("b")
        if not (isinstance(a, int) and isinstance(b, int)) \
                or not (0 <= a < n_dir and 0 <= b < n_dir and a != b):
            out.append("INTAKE#%d 矛盾方 (%s,%s) 不在 directives[0..%d]（凭空矛盾）"
                       % (i, a, b, n_dir - 1))
        steps = c.get("four_step") or {}
        for st in PROTOCOL["intake"]["contradiction_four_step"]:
            if not steps.get(st):
                out.append("INTAKE#%d 矛盾 (%s,%s) 缺消融步 %s" % (i, a, b, st))
        reg = c.get("registered_as")
        if not reg:
            out.append("INTAKE#%d 矛盾 (%s,%s) 未登记 contradictions.md（未登记即未消融）"
                       % (i, a, b))
        elif registered and reg not in registered:
            out.append("INTAKE#%d 矛盾登记号 %s 在 contradictions.md 中不存在（指针断链）"
                       % (i, reg))

    # 差距分级：高影响面必须 confirm；低影响面却 confirm 是过度请示（违守夜人定位）
    for g in (d.get("gaps") or []):
        impact = g.get("impact")
        level = g.get("grade")
        if impact == "high" and level != "confirm":
            out.append("INTAKE#%d gap[%s] impact=high 却 grade=%s（影响面大须请人确认）"
                       % (i, g.get("directive"), level))
        if impact == "low" and level == "confirm":
            out.append("INTAKE#%d gap[%s] impact=low 却 grade=confirm（事事请示违守夜人定位）"
                       % (i, g.get("directive")))
    return out


# ---- 生成 / 追加 / 体检 -------------------------------------------------------
def mine():
    return {
        "schema": 1,
        "role": "derived",
        "why": ("认知前置审计：把『全射程检索』与『指令辩证摄入』从提醒变成"
                "协议落盘＋真对账＋元门禁（在场性剥离三问）"),
        "faces": {
            "RECALL": "检索动作射程声明：三源覆盖×全射程证据×七天陷阱显式化",
            "INTAKE": "指令摄入声明：闭环五要素×矛盾四步登记×delta显式化×差距分级",
            "PROBE": ("探针/环境类否定断言：证据面枚举（≥2 独立面）×逐面 evidence×"
                      "真目标阳性探针×凭证掩码（R410：单探针失败≠全称否定）"),
        },
        "protocol": copy.deepcopy(PROTOCOL),
        "declarations": [],
        "verbatim": ("不执行检索、不裁定指令对错；审『动作是否被声明且合规』。"
                     "conversation_search 锁七天为世界知识硬约束，全射程靠本地 transcript。"),
    }


def scan(write=False, root=None):
    d = mine()
    d["src_hash"] = _proto_hash()
    e, w = validate(d)
    d["validation"] = {"errors": e, "warnings": w}
    if write:
        p = Path(str(_eng(OUT_REL)))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d


def record(kind, spec, root=None):
    """追加一条运行时动作声明，重算 validation（src_hash 不变，协议未改）。"""
    d = _load()
    if d is None:
        d = scan(write=False, root=root)
    if d.get("src_hash") != _proto_hash():
        return None, "协议已变更：须先 --write 刷新骨架再 --record"
    item = {"kind": kind}
    item.update(spec or {})
    d.setdefault("declarations", []).append(item)
    reg = _wire(root)
    e, w = validate(d, reg)
    d["validation"] = {"errors": e, "warnings": w}
    p = Path(str(_eng(OUT_REL)))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return d, None


def check(root=None):
    """体检位：协议新鲜 + 声明校验 + 矛盾登记真对账。"""
    errors, warnings, rows = [], [], []
    cur = _load()
    if cur is None:
        warnings.append("认知前置审计协议未生成：须 python cognitive_preflight.py --write")
        return errors, warnings, rows
    if cur.get("src_hash") != _proto_hash():
        errors.append("认知前置审计协议陈旧：src_hash %s ≠ 现行 %s"
                      % (str(cur.get("src_hash"))[:12], _proto_hash()[:12]))
    # 协议骨架与现行常量逐字段对账（防手改载体绕过 hash）
    for face, fields in PROTOCOL.items():
        cp = (cur.get("protocol") or {}).get(face) or {}
        for k, v in fields.items():
            if cp.get(k) != v:
                errors.append("认知前置审计协议字段被改：protocol.%s.%s（须改脚本后 --write）"
                              % (face, k))
    reg = _wire(root)
    e, w = validate(cur, reg)
    errors.extend(e)
    warnings.extend(w)
    rows.append({
        "item": "CPF", "level": "体检位",
        "doc": "通过" if not errors else "未通过",
        "guard": "ERROR（协议陈旧/否定断言无全射程/探针单探针否定断言/矛盾未登记/delta空/缺口未显式化/impact错配）",
        "note": "认知前置审计：%d 条声明（recall %d / intake %d / probe %d），矛盾登记真对账 %d 号，"
                "实跑校验 %d err / %d warn"
                % (len(cur.get("declarations") or []),
                   sum(1 for x in cur.get("declarations") or [] if x.get("kind") == "recall"),
                   sum(1 for x in cur.get("declarations") or [] if x.get("kind") == "intake"),
                   sum(1 for x in cur.get("declarations") or [] if x.get("kind") == "probe"),
                   len(reg), len(e), len(w)),
    })
    return errors, warnings, rows


# ---- R464 机制②：记忆触发 preflight（问题型 → 主动检索既往认知）--------------
# 认知原理：问题发生时，「遍寻来时路」的记忆检索应被**主动触发**（而非被动事后查）
# ——补「下无记忆触发」之失守。本节是 preflight 流程的**附加步骤**：
#   · 不改 PROTOCOL / validate / check 三态（src_hash 稳定，既有声明→对账→回测不受扰）；
#   · 只读检索、不落盘；检索面＝growth-ledger 条目（N/M/D/C/R 锚点＋轮次，最可靠机检面）；
#   · 映射＝朴素 2-gram 重合（不上重型 NLP）；无命中诚实报空，不伪造。

MEM_LEDGER_REL = "archive/governance/growth-ledger.md"
_MIN_HIT_GRAMS = 2

# 特判检索项（R464 补充指令·自反性修复）：「将要 defer 给用户／重复要求用户裁定／
# 机制晋升待裁／是否该推回用户」这一动作本身须被边界判别提醒。该问题型的两条权威
# 认知不在检索面内（cg 认知图 contextual 层节点无台账/references 镜像），故按指令
# 硬编码节点 id＋一句判别要点；输出中诚实标注「特判项」，不冒充检索命中。
DEFER_TRIGGER_KEYWORDS = ("defer", "用户裁定", "推回用户", "待裁", "晋升待裁", "是否该推回")
DEFER_FIXED_ITEMS = (
    {"anchor": "mem_1798092133423_a601aa",
     "title": "ruling-boundary-discrimination-v1（cg contextual 层）",
     "point": "机制变更若「有根据＋可回退＋可实践验证」→自主螺旋不 defer；"
              "仅真价值取舍／外向不可逆动作／真弱判据→用户裁定。"},
    {"anchor": "R459",
     "title": "螺旋自动推进·价值取舍可从过往实践收束",
     "point": "推进之界非「停人裁」而是「过往实践有根据＋可回退可控」；"
              "有根据＋可回退即大胆尝试；无根据则诚实登记缺口。"},
)

_ENTRY_RE = re.compile(r"(?m)^-\s+\*\*([NMDCR]-\d+)\*\*（(R\d+)）[：:](.*)$")
_ROUND_RE = re.compile(r"(?m)^(?:(M-\d+)\s+)?(R\d+)\s+(\S.*)$")
_BARE_RE = re.compile(r"(?m)^-\s+([NMDCR]-\d+)\s+(\S.*)$")


def load_ledger_entries():
    """读 growth-ledger 条目 → [{anchor, round, text}]。

    三种格式都收：标准条目「- **N-01**（R1）：…」、轮次摘要行「R459 …」／「M-289 R454 …」、
    旧式裸行「- R-67 …」／「- C-79 …」（轮次不可考 → round=""，诚实不猜）。
    文件缺失/不可读 → []（诚实空，fail-closed，不伪造）。
    """
    try:
        txt = Path(str(_eng(MEM_LEDGER_REL))).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return []
    entries = []
    for m in _ENTRY_RE.finditer(txt):
        entries.append({"anchor": m.group(1), "round": m.group(2),
                        "text": m.group(3).strip()})
    seen = {e["anchor"] for e in entries}
    for m in _ROUND_RE.finditer(txt):
        anchor = m.group(1) or m.group(2)
        if anchor in seen:
            continue
        seen.add(anchor)
        entries.append({"anchor": anchor, "round": m.group(2),
                        "text": m.group(3).strip()})
    for m in _BARE_RE.finditer(txt):
        anchor = m.group(1)
        if anchor in seen:
            continue
        seen.add(anchor)
        entries.append({"anchor": anchor, "round": "",
                        "text": m.group(2).strip()})
    return entries


def _grams(text):
    """朴素切词：中文段取 2 字 gram＋字母数字词（小写）。不上重型 NLP。"""
    grams = set(re.findall(r"[A-Za-z0-9_.#-]{2,}", text.lower()))
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        grams.update(seg[i:i + 2] for i in range(len(seg) - 1))
    return grams


def memory_trigger(query, entries=None, limit=5):
    """问题描述/问题型 → 主动检索既往认知（R464 机制②·附加步骤，三态不变）。

    返回 {"query", "special", "fixed_items", "hits", "honest_empty"}：
    · defer 型问题型 → 先列特判检索项（诚实标注 special=True，非检索命中）；
    · 命中＝查询 2-gram 与条目 2-gram 重合 ≥ _MIN_HIT_GRAMS 个不同 gram；
    · 无命中且无特判项 → honest_empty=True，不硬凑不伪造。
    """
    q = (query or "").strip()
    out = {"query": q, "special": False, "fixed_items": [], "hits": [],
           "honest_empty": True}
    if not q:
        return out
    ql = q.lower()
    if any(k.lower() in ql for k in DEFER_TRIGGER_KEYWORDS):
        out["special"] = True
        out["fixed_items"] = copy.deepcopy(list(DEFER_FIXED_ITEMS))
    if entries is None:
        entries = load_ledger_entries()
    qg = _grams(q)
    scored = []
    for e in entries:
        matched = sorted(qg & _grams(e["anchor"] + " " + e["text"]))
        if len(matched) >= _MIN_HIT_GRAMS:
            scored.append((-len(matched), e["anchor"], e, matched))
    scored.sort(key=lambda t: (t[0], t[1]))
    for _, _, e, matched in scored[:limit]:
        out["hits"].append({"anchor": e["anchor"], "round": e["round"],
                            "text": e["text"][:100], "matched_grams": matched})
    out["honest_empty"] = not out["hits"] and not out["special"]
    return out


def preflight_with_memory(query, limit=5):
    """preflight 流程的附加步骤编排：记忆触发检索（新）与既有三态体检并列。

    两者独立：附加步骤不改声明→对账→回测三态及其判定，也不写盘。
    """
    mem = memory_trigger(query, limit=limit)
    e, w, rows = check()
    return {"memory_trigger": mem, "preflight_errors": e,
            "preflight_warnings": w, "preflight_rows": rows}


# ---- 判别力回测：负例注入必须被抓 --------------------------------------------
def selftest():
    ok = True
    rows = []

    def rep(cond, msg):
        nonlocal ok
        ok = ok and bool(cond)
        rows.append((msg, bool(cond)))

    base = mine()
    good_recall = {
        "kind": "recall", "claim": "历史无 X 认知", "claim_is_negative": True,
        "full_range": True,
        "sources": {
            "history_chat": {"checked": True, "evidence": "transcript 7 文件 12-12→18",
                             "window_days": 30, "transcript_backed": True, "hits": 2},
            "internal_docs": {"checked": True, "evidence": "library_search 无命中(全源)",
                              "hits": 0},
            "local_project_files": {"checked": True, "evidence": "grep references/ 命中 3",
                                    "hits": 3},
        },
    }
    good_intake = {
        "kind": "intake",
        "directives": ["D0", "D1"],
        "closed_loop": {k: "已声明" for k in PROTOCOL["intake"]["closed_loop"]},
        "gaps": [{"directive": "D0", "impact": "low", "grade": "autonomous"}],
        "delta": [{"directive": "D0", "before": "提醒", "after": "机制+元门禁"}],
        "contradictions": [{
            "a": 0, "b": 1,
            "four_step": {k: "已走" for k in PROTOCOL["intake"]["contradiction_four_step"]},
            "registered_as": "X9-E",
        }],
    }
    good_probe = {
        "kind": "probe",
        "claim": "本机具备 @coco_water 在 registry.npmjs.org 的发布凭证",
        "claim_is_negative": False,
        "surfaces": {
            "true_target_routing": {
                "checked": True, "positive_probe": True, "hits": 1,
                "evidence": "whoami --registry=https://registry.npmjs.org/ → coco_water rc=0",
            },
            "config_store": {
                "checked": True, "hits": 1,
                "evidence": "~/.npmrc 含 //registry.npmjs.org/:_authToken=***MASKED***"
                            " 与 @coco_water:registry 路由（仅记存在性）",
            },
            "historical_contrast": {
                "checked": True, "hits": 1,
                "evidence": "R369 发布回执 archive/cold/88-R369-npm-发布与在线回读.md",
            },
        },
    }
    reg = {"X9-E"}

    # 正例：本体无误报
    e0, _ = validate({**base, "declarations": [good_recall, good_intake, good_probe]}, reg)
    rep(not e0, "正例无误报（%d err）" % len(e0))

    # 负例1：否定断言只有 conversation_search 近七天、无 transcript → 抓
    b1 = copy.deepcopy(good_recall)
    b1["sources"]["history_chat"] = {
        "checked": True, "evidence": "conversation_search 近七天",
        "window_days": 7, "transcript_backed": False, "hits": 0}
    e1, _ = validate({**base, "declarations": [b1]}, reg)
    rep(any("否定断言无全射程" in x for x in e1), "注入近七天冒充全射程被抓出")

    # 负例2：否定断言缺一源 → 抓
    b2 = copy.deepcopy(good_recall)
    b2["sources"].pop("internal_docs")
    e2, _ = validate({**base, "declarations": [b2]}, reg)
    rep(any("缺源" in x for x in e2), "注入缺源被抓出")

    # 负例3：声称 checked 无 evidence（自填）→ 抓
    b3 = copy.deepcopy(good_recall)
    b3["sources"]["local_project_files"].pop("evidence")
    e3, _ = validate({**base, "declarations": [b3]}, reg)
    rep(any("无 evidence" in x for x in e3), "注入自填证据被抓出")

    # 负例4：闭环要素缺失且未登记 gap → 抓
    b4 = copy.deepcopy(good_intake)
    b4["closed_loop"].pop("exit")
    b4["gaps"] = []
    e4, _ = validate({**base, "declarations": [b4]}, reg)
    rep(any("闭环要素 exit" in x for x in e4), "注入闭环缺项被抓出")

    # 负例5：gap 无 delta → 抓
    b5 = copy.deepcopy(good_intake)
    b5["delta"] = []
    e5, _ = validate({**base, "declarations": [b5]}, reg)
    rep(any("无对应 delta" in x for x in e5), "注入缺口无delta被抓出")

    # 负例6：空 delta（before==after）→ 抓
    b6 = copy.deepcopy(good_intake)
    b6["delta"][0]["after"] = b6["delta"][0]["before"]
    e6, _ = validate({**base, "declarations": [b6]}, reg)
    rep(any("before==after" in x for x in e6), "注入空delta被抓出")

    # 负例7：矛盾方越界（凭空矛盾）→ 抓
    b7 = copy.deepcopy(good_intake)
    b7["contradictions"][0]["b"] = 9
    e7, _ = validate({**base, "declarations": [b7]}, reg)
    rep(any("凭空矛盾" in x for x in e7), "注入凭空矛盾被抓出")

    # 负例8：矛盾未登记 → 抓
    b8 = copy.deepcopy(good_intake)
    b8["contradictions"][0].pop("registered_as")
    e8, _ = validate({**base, "declarations": [b8]}, reg)
    rep(any("未登记即未消融" in x for x in e8), "注入矛盾未登记被抓出")

    # 负例9：登记号在 contradictions.md 不存在（真对账非自填）→ 抓
    b9 = copy.deepcopy(good_intake)
    b9["contradictions"][0]["registered_as"] = "X999-NOTEXIST"
    e9, _ = validate({**base, "declarations": [b9]}, reg)
    rep(any("指针断链" in x for x in e9), "注入登记号断链被抓出")

    # 负例10：impact=high 却自主决断 → 抓
    b10 = copy.deepcopy(good_intake)
    b10["gaps"][0]["impact"] = "high"
    b10["gaps"][0]["grade"] = "autonomous"
    e10, _ = validate({**base, "declarations": [b10]}, reg)
    rep(any("影响面大须请人确认" in x for x in e10), "注入高影响面自主决断被抓出")

    # 负例11：impact=low 却 confirm（违守夜人）→ 抓
    b11 = copy.deepcopy(good_intake)
    b11["gaps"][0]["grade"] = "confirm"
    e11, _ = validate({**base, "declarations": [b11]}, reg)
    rep(any("事事请示违守夜人" in x for x in e11), "注入过度请示被抓出")

    # 负例12（R410 探针面）：单探针失败推全称否定（npm ENEEDAUTH 镜像案）→ 抓
    b12 = {
        "kind": "probe", "claim": "本机无 npm 凭证", "claim_is_negative": True,
        "surfaces": {
            "true_target_routing": {
                "checked": True, "hits": 0,
                "evidence": "npm whoami（默认镜像 registry）→ ENEEDAUTH",
            },
        },
    }
    e12, _ = validate({**base, "declarations": [b12]}, reg)
    rep(any("单探针失败不得支撑全称否定" in x for x in e12),
        "注入单探针否定断言被抓出（R410 原型案）")

    # 负例13：≥2 面但一面自填无 evidence → 抓
    b13 = copy.deepcopy(good_probe)
    b13["claim_is_negative"] = True
    b13["surfaces"]["config_store"].pop("evidence")
    e13, _ = validate({**base, "declarations": [b13]}, reg)
    rep(any("声称已查但无 evidence" in x for x in e13), "注入探针面自填被抓出")

    # 负例14：否定断言无真目标阳性探针（不可达≠不存在）→ 抓
    b14 = {
        "kind": "probe", "claim": "本机无 npm 凭证", "claim_is_negative": True,
        "surfaces": {
            "config_store": {"checked": True, "hits": 0,
                             "evidence": "~/.npmrc 无 npmjs.org 条目（仅查了镜像配置）"},
            "alternate_path": {"checked": True, "hits": 0,
                               "evidence": "未对真 registry 跑任何探针"},
        },
    }
    e14, _ = validate({**base, "declarations": [b14]}, reg)
    rep(any("无真目标阳性探针" in x for x in e14),
        "注入无阳性探针否定断言被抓出")

    # 负例15：证据携带未掩码凭证 → 抓
    b15 = copy.deepcopy(good_probe)
    b15["surfaces"]["config_store"]["evidence"] = (
        "~/.npmrc 含 _authToken=npm_abc123def456ghi789jkl012mno")
    e15, _ = validate({**base, "declarations": [b15]}, reg)
    rep(any("未掩码凭证" in x for x in e15), "注入凭证未掩码被抓出")

    # ---- R464 记忆触发判别案（内存假数据，不碰真实台账）------------------------
    fake_entries = [
        {"anchor": "M-901", "round": "R901",
         "text": "归因链断裂须回流产生层：反馈先回需求/契约再重派生"},
        {"anchor": "D-902", "round": "R902", "text": "判据过慢拖垮门禁：改增量扫描"},
        {"anchor": "C-903", "round": "R903", "text": "复用≥3 未转正的判据须晋升母规则"},
    ]
    # 判别案①：注入某问题型 → 命中相关既往认知
    ra = memory_trigger("归因链断裂", entries=fake_entries)
    rep(any(h["anchor"] == "M-901" for h in ra["hits"]),
        "记忆触发：问题型命中相关既往认知（假台账）")
    # 判别案②：无相关认知 → 诚实空（不伪造）
    rb = memory_trigger("量子隧穿效应", entries=fake_entries)
    rep(not rb["hits"] and rb["honest_empty"],
        "记忆触发：无相关认知诚实报空（不伪造）")
    # 判别案③：defer 型问题型 → 特判检索项被提示（自反性修复）
    rc = memory_trigger("是否该 defer 给用户", entries=fake_entries)
    rep(rc["special"] and len(rc["fixed_items"]) == 2
        and rc["fixed_items"][0]["anchor"] == "mem_1798092133423_a601aa"
        and rc["fixed_items"][1]["anchor"] == "R459",
        "记忆触发：defer 型问题型提示特判检索项（自反性修复）")
    # 判别案④（回归）：记忆触发增量不改既有三态（协议三面＋缺骨架判别仍有效）
    rep(all(PROTOCOL.get(f) for f in ("recall", "intake", "probe"))
        and any("协议骨架缺" in x
                for x in validate({"protocol": {}, "declarations": []})[0]),
        "记忆触发增量不改既有三态（回归）")

    # 幂等
    rep(json.dumps(mine(), ensure_ascii=False, sort_keys=True) ==
        json.dumps(mine(), ensure_ascii=False, sort_keys=True), "mine 幂等")
    return ok, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--trigger", action="store_true")
    ap.add_argument("--query", default=None)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--kind", choices=("recall", "intake", "probe"))
    ap.add_argument("--spec-json", default=None)
    a = ap.parse_args()

    if a.selftest:
        ok, rows = selftest()
        for m, c in rows:
            print(("PASS" if c else "FAIL"), m)
        print("selftest %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if a.trigger:
        if not a.query:
            print("trigger 须 --query <问题描述或问题型>", file=sys.stderr)
            return 2
        print(json.dumps(memory_trigger(a.query), ensure_ascii=False, indent=1))
        return 0
    if a.record:
        if not a.kind or not a.spec_json:
            print("record 须 --kind recall|intake 且 --spec-json", file=sys.stderr)
            return 2
        try:
            spec = json.loads(a.spec_json)
        except ValueError as ex:
            print("spec-json 非法：%s" % ex, file=sys.stderr)
            return 2
        d, err = record(a.kind, spec, a.root)
        if err:
            print("record 拒绝：%s" % err, file=sys.stderr)
            return 1
        print("recorded %s#%d；validation %d err / %d warn"
              % (a.kind, len(d["declarations"]),
                 len(d["validation"]["errors"]), len(d["validation"]["warnings"])))
        return 0
    if a.write:
        d = scan(write=True, root=a.root)
    elif a.check:
        e, w, rows = check(a.root)
        for r in rows:
            print("[%s] %s｜%s" % (r["doc"], r["guard"], r["note"]))
        for x in e:
            print("ERROR", x)
        for x in w:
            print("WARN", x)
        return 1 if e else 0
    else:
        d = scan(write=False, root=a.root)

    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("认知前置审计母机制（R317）：协议 %s｜声明 %d"
              % (d.get("src_hash"), len(d.get("declarations") or [])))
        for face, desc in d["faces"].items():
            print("  %s: %s" % (face, desc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
