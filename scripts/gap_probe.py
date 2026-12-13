#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R102 缺口探针：把「每轮常量提醒」改为「缺口驱动的按需注入」。

第一性原理（A0 信息差律）：注入的信息必须来自「系统状态 vs 权威源」的
差异，而非自身描述的重放。他律堆积的根因＝注入判据用历史累积量
effective_turns>0（恒真），注入内容是硬编码清单（与真实缺口不连通）。

本脚本只做 MACHINE 级缺口计算，不代判语义（五类对错、是否达标属 R2）：
  - G1 账本滞后：权威账本最新轮次 < 本轮轮次
  - G2 五类待登记：本轮有非治理产物变更但无取号声明
  - G3 双 state 源分离
  - G4 S3 三源未齐（授权已启用但未达标）
  - G5 纠正频率基线不足 / 未下降
  - G6 gate WARN 未消化（读 gate --json 落盘快照，非每轮子进程）

输出轻量 JSON（project/.workbuddy/cognition-gaps.json），hook 每轮只读它：
  {"gaps":[{id,evidence,action,severity}], "turns":n, "at":ts}
无缺口 → gaps=[] → hook 静默；有缺口 → 只注入缺口项，不注入常量清单。

用法：
  python gap_probe.py --project <workspace> --skill <skill-dir>
       [--gate-json <cognition_gate --json 输出>] [--json <out>]
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ledger_paths as lp


def _read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


# R225：账本轮次标题自 R214 起用三级 `### R#`，早期用 `## R#`。
# 原正则只认 `##` → _ledger_titles 读到的是 R213，G1「账本滞后」恒误报，
# 与 R224 取号器撞号同族（同一形态对象、两处实现漏同一切片）。一级收口。
_RE_HEAD = re.compile(r"^#{2,3}\s*R(\d+)\b", re.M)
_RE_HEAD_JR = re.compile(r"^#{2,3}\s*R(\d+)\s*/\s*JR-(\d+)", re.M)


def _ledger_titles(skill):
    out = {}
    for book, name in (("growth-ledger.md", "L"), ("audit-log.md", "A"),
                       ("joint-reviews.md", "JR")):
        try:
            txt = lp.resolve(skill, book).read_text(encoding="utf-8")
        except Exception:
            out[name] = None
            continue
        if name == "JR":
            f = _RE_HEAD_JR.findall(txt)
            out[name] = int(f[-1][1]) if f else None
        else:
            f = [int(x) for x in _RE_HEAD.findall(txt)]
            out[name] = max(f) if f else None
    return out


def _trace_gaps(project, skill):
    """R225：本轮产物变更但未登记五类。

    原判据读 `<project>/.workbuddy/cognition-hook-trace.jsonl` 里的 gov 标记，
    是**恒真判据**：宿主 PostToolUse 不带 file_path，detail 恒为 '? '，
    `_is_governance_write` 恒 False → 只要有 PostToolUse 就报「未登记」，
    与 R133 修掉的 G3 同族（恒真＝不存在）。R225 起不再读该 trace——
    非零散删除检测对象：trace 仍由 hook_adapter/self_awareness 消费，
    此处仅把「本轮登记与否」的真相源换成账本链锚（见下）。
    更深一层是量错配：缺陷量是「产物改了但账没记」，代理量却是「用什么工具
    写的」——后者在跨工具/脚本写入路径上根本不可观测。

    改判真相源：账本 append-chain 末次登记时间 vs 产物（scripts/*.py、
    references/*.md、archive 根 *.json）mtime。登记晚于产物 → 已登记不报；
    产物晚于登记 → 真缺登记，报。排除 trace/state/快照/日志与本脚本自身
    （它们由钩子/门禁自产，不是待登记产物）。skill 路径显式传入，避免
    在 project 里猜 skill 位置（R223「不猜路径」同律）。
    """
    if skill is None:
        return False
    skill = Path(skill)
    chain = lp.resolve(skill, ".append-chain.jsonl")
    try:
        rows = [json.loads(l) for l in chain.read_text(encoding="utf-8").splitlines() if l.strip()]
        stamp = datetime.fromisoformat(rows[-1]["at"]).timestamp()
    except Exception:
        # 无链锚＝无从判断「登记过没有」——不可判不判红（A0 信息差律），
        # 但不能假装登记过。交 G1 账本滞后位去报，这里不重复报。
        return False

    # 待登记产物：真实产生层的三类载体；mtime 用 st_mtime（本地文件系统）。
    candidates = []
    for sub, exts in (("scripts", (".py",)), ("references", (".md",))):
        base = skill / sub
        if base.is_dir():
            for f in base.iterdir():
                if f.is_file() and f.suffix in exts:
                    candidates.append(f)
    abase = skill / "archive"
    if abase.is_dir():
        for f in abase.glob("*.json"):
            if f.is_file():
                candidates.append(f)
    # 判据脚本改动同样须登记（R225 自我适用：不给自己开豁免）。
    # 唯一排除以 . 开头的临时/状态文件（非产生层产物）。
    newest = 0.0
    for f in candidates:
        if f.name.startswith("."):
            continue
        try:
            newest = max(newest, f.stat().st_mtime)
        except OSError:
            continue
    return bool(newest > stamp + 1.0)  # 1s 容差：同批写入的亚秒抖动不算缺登记


def probe(project, skill, gate_json=None):
    project, skill = Path(project), Path(skill)
    wb = project / ".workbuddy"
    state = _read_json(wb / "cognition-hook-state.json")
    skill_state = _read_json(skill / ".workbuddy" / "cognition-hook-state.json")
    titles = _ledger_titles(skill)
    turns = int(state.get("turns", 0))
    gaps = []
    observations = []          # R133：数据不足类，不占缺陷槽位（A0 信息差律）

    # G1 账本滞后：权威账本最新轮次落后于当前发言轮次
    l = titles.get("L")
    if l is not None and turns - l >= 2:
        gaps.append({"id": "G1_LEDGER_LAG", "severity": "high",
                     "evidence": "权威账本L=R%s，本轮turn=%s，滞后%s轮" % (l, turns, turns - l),
                     "action": "收尾按 token 写三本台账并 release"})

    # G2 五类待登记：本轮有产物变更但无治理写入
    if _trace_gaps(project, skill):
        gaps.append({"id": "G2_UNLOGGED_CHANGE", "severity": "high",
                     "evidence": "本轮产物(scripts/references/archive根)mtime 晚于账本链锚末次登记，五类未落账",
                     "action": "显式登记 N/M/D/C/R 五类（无成长记静默检视标记）"})

    # G3 双 state 源分离（R133 改判据形态）
    # 原判据 `state.turns != skill_state.turns` 是**恒真判据**：冷副本 state.json 里根本没有
    # turns 字段（它是"状态投影"，字段为 schema/generated/round），与活体 turns 永不相等。
    # 恒真的判据等于不存在——报了几十轮 WARN，一次也没指向真缺陷，反而把"冷副本该不该刷新"
    # 这个真问题淹没了。
    # 判据形态错在"比相等"：快照与活体本来就该不同（同 R130 修的 G3 前身）。
    # 改判派生指针：投影必须声明它生成于何时。有则通过；无则告警（无法溯源）。
    _sk_gen = skill_state.get("generated")
    if not _sk_gen:
        gaps.append({"id": "G3_DUAL_STATE", "severity": "low",
                     "evidence": "skill 冷副本缺 generated 字段，无法追溯到它派生自哪一版",
                     "action": "在 state.json 写 generated（投影生成日期）；快照与活体不等不是缺陷"})

    # G8 实践认知未落位（R134）：认知插件的职责是"自动提取一切实践的认知"，
    # 但此前其输入只有检测器自身输出（gate warnings / ledger 标记），读不到
    # "这轮修了什么、错在哪"——那部分只写在工作区 memory 日志里，写完就沉底。
    # harvest 把日志条目抽成带证据指针的队列，并要求每条落位到判据/样本/文档/挂账。
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import harvest as _hv
        _h = _hv.run(str(project))
        # R211 第一性修复：H1 存量（128 条外域实践认知）此前无基线无期限，
        # 每轮当活跃缺口重放——永久告警=告警失效。现与 H2/H6 同构：
        #   · open_split.red  = 新增未落位 或 存量到期 ⇒ 才判缺口；
        #   · 存量带期限不重放，但仍进 observations（可见、不消失，守 M6）；
        #   · bad_pointer 恒红（指针不可解析是当场缺陷，不是存量）；
        #   · escalation_debt 用其 split.red（新增族/到期），不用裸存量。
        _osp = _h.get('open_split') or {}
        _esc = _h.get('escalation') or {}
        _h1_red = bool(_osp.get('red'))
        _esc_red = bool(_esc.get('red'))
        if _h1_red or _esc_red or _h['bad_pointer']:
            gaps.append({"id": "G8_COGNITION_UNLANDED", "severity": "medium",
                         "evidence": "未落位新增 %d 条(存量 %d/%d 带期限 %s，到期=%s)"
                                     " / 同族提级新增 %d 族(存量 %d)"
                                     " / 落位指针不可解析 %d 条"
                                     % (_osp.get('new_n', _h['open']),
                                        _osp.get('total', _h['open']),
                                        _osp.get('baseline_n', 0),
                                        _osp.get('deadline', '-'),
                                        _osp.get('expired', False),
                                        len(_esc.get('new', [])),
                                        len(_esc.get('baseline', [])),
                                        len(_h['bad_pointer'])),
                         "action": "harvest.py --land <id> --to rule:<母规则>|sample:<节点>|doc:<文件>#<节>|waive:<理由>"
                                   "；存量按期限归纳建律，到期即全量判红"})
        elif _osp.get('total'):
            observations.append(
                "G8 存量 %d 条未落位（新增 0 / 期限 %s / 未到期）：外域实践认知待归纳建律，"
                "非本轮新增缺口，不占缺陷槽位（R211）"
                % (_osp.get('total', 0), _osp.get('deadline', '-')))
    except Exception as _e:
        observations.append("G8 不可执行：%s" % str(_e)[:70])

    # G4 S3 三源未齐（授权启用但未达标）
    s3 = state.get("autonomous_growth_enabled")
    if isinstance(s3, dict) and s3.get("enabled"):
        gaps.append({"id": "G4_S3_NOT_MET", "severity": "low",
                     "evidence": "S3 自主取证机制已授权启用，三源未齐（授权≠达标）",
                     "action": "积累 trace候选/台账AUTONOMOUS标记/频率DOWN 实证"})

    # G5 纠正频率：从 self_awareness 读取，不重复实现
    # R133 改判据形态：原实现把 trend ∈ {INSUFFICIENT_BASELINE, NOT_DOWN} 都当 gap 报。
    # 但这两者性质不同——NOT_DOWN 是缺陷（纠正变多），INSUFFICIENT 是**数据不足**（prior 段
    # 不在台账里，轮转已迁走），后者不是缺口。把"判不了"当"有问题"报了几十轮，等于用告警
    # 噪音冒充发现，而 A0 信息差律要求"无缺口须静默"。现改为：只有 NOT_DOWN 进 gaps，
    # 基线不足降为观测（observations），不再占缺陷槽位。
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from self_awareness import audit as _sa
        sa = _sa(str(project), str(skill))
        trend = sa["correction_frequency"]["trend"]
        _ew = sa["correction_frequency"].get("equal_window") or {}
        if trend == "NOT_DOWN":
            # R217 用户裁定：G5 降为永久观测面（RUL-015）。
            # 第一性：文本代理的"同类纠正频率"测的是长期母题复发分布，不是本轮缺陷增量；
            # 每轮当 gap 重放＝用恒真告警训练人忽略（R167 同族），而"再纠正一次"本身
            # 又抬高 next 窗口——修复动作与判据量反相关，是不可收敛的控制环。
            # 降级≠达标：读数原样留在 observations（M6 诚实），不压成 DOWN、不删证据、不占缺陷槽位。
            # 回退＝删 RUL-015 并把本段改回 gaps（见裁定 revert）。
            observations.append(
                "G5 纠正频率（永久观测面·RUL-015）：AΩ 同类纠正未下降"
                "（等长窗口 W=%s：recent=%s ≥ prior=%s，区间 %s vs %s；"
                "累计 recent=%s/prior=%s）；降级≠达标，读数如实保留、不占缺陷槽位"
                % (_ew.get("width", "?"), _ew.get("recent", "?"),
                   _ew.get("prior", "?"), _ew.get("recent_range", "?"),
                   _ew.get("prior_range", "?"),
                   sa["correction_frequency"]["recent_ge_95"],
                   sa["correction_frequency"]["prior_80_94"]))
        elif trend == "INSUFFICIENT_BASELINE":
            observations.append(
                "G5 纠正频率不可判：等长窗口覆盖不足（台账可见轮次不足以切两个等长窗口），"
                "累计 recent=%s/prior=%s。数据不足不是缺陷，不判趋势、不报 DOWN"
                % (sa["correction_frequency"]["recent_ge_95"],
                   sa["correction_frequency"]["prior_80_94"]))
    except Exception as e:
        gaps.append({"id": "G5_PROBE_ERROR", "severity": "low",
                     "evidence": "纠正频率探针异常 %s" % str(e)[:60],
                     "action": "检查 self_awareness.py"})

    # G7 防角色塌缩自检：仅当本轮确有塌缩迹象时按需注入（非恒重放）。
    # 四类自检句定义在 hook_adapter 的 ROLE_GUARD_CHECKS，这里从权威源判定。
    try:
        from self_awareness import audit as _sa2
        _sa2doc = _sa2(str(project), str(skill))
        _lv = _sa2doc["level_machine_read"]
        _claim = _sa2doc["level_evidence"]["S3_sources"].get("self_claim_not_trusted")
        if _claim:
            gaps.append({"id": "G7_ROLE_COLLAPSE", "severity": "high",
                         "evidence": "检出自证声明（state.autonomous_growth=true）未获跨源采信",
                         "action": "防角色塌缩：自证≠独立校验，清单≠不变量，声明≠执行，局部≠全域"})
    except Exception:
        pass

    # G6 gate WARN 未消化（从落盘快照读，不每轮子进程）
    if gate_json:
        gd = _read_json(gate_json)
        warns = gd.get("warnings", []) if isinstance(gd, dict) else []
        for i, w in enumerate(warns[:6]):  # 上限防注入膨胀
            gaps.append({"id": "G6_GATE_WARN_%d" % (i + 1), "severity": "medium",
                         "evidence": str(w)[:90],
                         "action": "按 WARN 指向的产生层修复，勿只加门禁"})

    return {
        "schema": "cognition-gaps-v1",
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "turns": turns,
        "ledger_titles": titles,
        "gaps": gaps,
        "observations": observations,
        "note": "缺口来自权威源差异，非常量清单；无缺口须静默（A0 信息差律）。"
                "observations 是数据不足/不可判项，不是缺陷，不进 gaps",
    }


def main():
    ap = argparse.ArgumentParser(description="R102 缺口探针")
    ap.add_argument("--project", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--gate-json")
    ap.add_argument("--json", dest="json_out")
    a = ap.parse_args()
    d = probe(a.project, a.skill, a.gate_json)
    out = a.json_out or str(Path(a.project) / ".workbuddy" / "cognition-gaps.json")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    print("缺口探针：%d 项" % len(d["gaps"]))
    for g in d["gaps"]:
        print("  [%s] %s → %s" % (g["id"], g["evidence"][:50], g["action"][:40]))
    for o in d.get("observations") or []:
        print("  (观测·非缺陷) %s" % o[:90])
    return 0


if __name__ == "__main__":
    sys.exit(main())
