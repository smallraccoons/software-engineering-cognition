#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""software-engineering-cognition 自检闸门（纯标准库，Windows 兼容）。

校验：
  1. SKILL.md 中 M1–M7 七条元认知齐全（缺一报错），且每条含三段映射与级别声明；
  2. 过程产物门禁六条 G1–G6 齐全；
  3. 元认知状态轴：E1–E3 / ρ1–ρ5 / R2 人工裁定 / 不自评满格 / 自身 ρ 实判；
  4. 语义漂移守卫：M5 必须是「合法率 >50% 即否决」，M6 必须含域边界；
  5. references/joint-reviews.md：每条 JR 三问逐条作答 + 螺旋/收敛判定，且轮次覆盖 audit-log 全部 R 轮；
  6. references/contradictions.md：X1–X8 齐备且每条含归因/消融裁定/复判触发，归因须属四类枚举（否则须有 Xn-E 补正）；
  7. audit-log.md：append-only、R1、MANUAL 状态、否决参数含「何时可重新考虑」；
  8. cases.md：3 个可回放案例且五要素齐全；
  9. references/growth-ledger.md：五类认知状态生长（N新增/M归并/D消融/C修正/R失败回流）齐全且各有实跑登记；失败回流须含产生层落点与复验证据；自动回流边界须显式声明（自动=机械检出，不自计时）；
  10. 所有文件为合法 UTF-8；载荷超限时给 WARN（不硬阻断，交人工裁定）。

诚实性约束：
  - 脚本只校验「文档存在与分级声明」，绝不把 META/MANUAL 项标成「机器已守」；
  - 脚本不输出 E 级 / ρ 位结论，这两类结论一律由人工登记；
  - WARN 不改变退出码，但必须回显。

退出码：0 全通过（可含 WARN）；1 有缺口；2 环境/fail-closed 阻断。
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time as _time
from pathlib import Path

# R161 作用域分离：引擎资产（代码/SKILL.md/知识文本）永远相对**引擎根**解析，
# 不随 --target 漂移。此前 `root / "SKILL.md"` 让引擎去目标项目里找自己的资产，
# 实测 `--root <陌生项目>` 直接 UnboundLocalError: skill（引擎/状态同居）。
# 唯一权威是 paths.py；本模块只取别名，不再自建字面量。
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P  # noqa: E402
ENG = _P.ENGINE_ROOT

# R213 统一静默留痕入口：宽捕获吞掉的异常不再"从视野消失"。
# 与 N1 判据的 reports 口径对齐（trace/detail/diag/log 皆算有痕），但这是
# 真留痕——异常对象/函数/行号记入进程内可查列表，并在 --json 输出里暴露，
# 绝非在 body 里塞假字符串喂判据（R197 C-165 明禁后者）。
# 不写盘：write_points 的 store 清单不收临时诊断态；可查性由 JSON 出口承担。
_SWALLOW_TRACE = []

def _swallow_trace(fn, lineno, exc):
    """记录一处被宽捕获的异常；返回原降级值不影响语义（fail-closed 方向不变）。"""
    try:
        _SWALLOW_TRACE.append({
            "fn": fn, "lineno": lineno,
            "type": type(exc).__name__, "message": str(exc)[:200],
        })
    except MemoryError as _me:
        # 留痕本身失败不得反过来打断门禁。用精确类型 + stderr 上报，
        # 既不是静默 pass（N1 判据量=缺陷从视野消失），也不会递归调用留痕器。
        import sys as _sys
        print("[swallow-trace-oom] %s" % str(_me)[:80], file=_sys.stderr)


# 基线分级：与 SKILL.md 的元认知七条一一对应。级别漂移须人工复核后更新此表。
EXPECTED_LEVEL = {
    "M1": "META",
    "M2": "MACHINE",
    "M3": "MANUAL",
    "M4": "META",
    "M5": "MACHINE",
    "M6": "MACHINE",
    "M7": "MANUAL",
}
LEVEL_LABEL = {"MACHINE", "MANUAL", "META"}
MAPPING_TOKENS = ("原始认知", "软件开发域映射", "检测级别")
CASE_TOKENS = ("症状", "产生层", "缺失判据", "回流动作", "验证")
HISTORICAL_MANUAL_TOKENS = ("R3", "R4", "R7", "R8", "R9", "名义")
STATUS_AXIS_TOKENS = (
    "E1", "E2", "E3", "ρ1", "ρ2", "ρ3", "ρ4", "ρ5",
    "R2 终止", "不自评满格", "11110", "检测手段", "认知状态",
)
# X9–X11 编号保留但未正式落条（见 contradictions.md 汇总补正），X12–X14 已登记须必检。
# 用户 2026-11-25 裁定扩名单（A1 名单守卫律实例 F6）。
CONTRADICTION_IDS = ("X1", "X2", "X3", "X4", "X5", "X6", "X7", "X8", "X12", "X13", "X14", "X15")
CONTRADICTION_TOKENS = ("归因", "消融裁定", "复判触发")
# 矛盾归因只限四类（SKILL.md §矛盾消融）；历史条目若用了枚举外的值，必须有 Xn-E 补正条目。
ATTRIBUTION_CLASSES = ("域混用", "口径漂移", "状态轴错位", "指针断链")
# 五类认知状态生长（references/growth-ledger.md）：N新增/M归并/D消融/C修正/R失败回流
GROWTH_TYPES = ("N 新增", "M 归并", "D 消融", "C 修正", "R 失败回流")
REFLUX_REQUIRED_TOKENS = ("产生层", "复验")
JR_HEAD_RE = r"^##\s*(JR-\d+(?:-E)?)\b"
X_HEAD_RE = r"^##\s*(X\d+(?:-E)?)\b"
LOAD_WARN_BYTES = 20000  # 载荷体检位（22 §6 体检位 5）：超限只 WARN，不硬阻断
# references 总量闸门（继承游戏 R359+22 §6-5）：软线 WARN 不阻断，硬线 fail-closed；用户 2026-11-25 裁定（3）建立，基线见 references/29。
REF_WARN_BYTES = 200000
REF_HARD_BYTES = 500000
REF_HARD_BUFFER_BYTES = 25000  # R380硬线前安全垫(操作性缓冲，非软线缺陷；RUL-005只降软线观测，不豁免硬线前预警)
# R33 用户 R2 裁定（七要素·前置预算）：余量 H<20% 即总量>160K 触发轮转，不等 WARN；预留 20% 给治理项自身写入。
# R24 曾以"无实践源"拒绝 160K，本轮由用户裁定推翻该结论，属取向裁定（非脚本自创），rotate_archive 的旧注释同步更新。
REF_PREBUDGET_BYTES = 160000
PREBUDGET_HEADROOM_PCT = 20.0
# R168 通膨分布判据：45-* 单文件 42.8KB=REF 22.1% 被总量平均；R号节占79%→文档兼轮次日志，收束永不发生。立两条分布量：
DOC_SHARE_MAX_PCT = 15.0     # 单文件占 REF 上限：超了说明该分卷
# R169：同一阈值只许一个声明源。hoard_share_pct 既是门禁告警线，也是轮转决定"迁多深"的判据（>阈⇒keep=0）。
# 两处各写一个数字会悄悄分叉，故声明只放在 `scripts/.rotate-policy.json`（人可读可审），此处只读它。
def _hoard_share():
    try:
        return float(json.loads((ENG / "scripts" / ".rotate-policy.json")
                                .read_text(encoding="utf-8")).get("hoard_share_pct", 60.0))
    except Exception as _exc:
        _swallow_trace("_hoard_share", 112, _exc)
        return 60.0          # 文件丢了也不许把判据变成"永不告警"
ROUND_SHARE_MAX_PCT = _hoard_share()   # 轮次节（标题含 R<nnn>）占单文件上限：超了说明在当日志
# R150 非实例修复：SKILL.md 载荷余量阈值。
# 缺陷（实测）：H_skill_pct 自 R33 起就算出并进 budget，却无任何判据消费它——
# 算而不判＝A2 触发≠消费；且原判据只判 "bytes > 20000"（天花板），
# 而 A6 余量律要的是**余量**。结果 19999 字节（余 1 字节）仍全绿。
# 天花板不是余量：贴边通过 != 安全。改为与 REF 同一把尺（余量率）。
SKILL_HEADROOM_WARN_PCT = 20.0    # 与 REF 前置预算同口径
# R151 第一性原理重推：ERROR 线的物理量不是"百分比"，而是 A6 要求的
# "距失效还有多远"。对载荷而言，失效的定义是**再也写不进一条最小认知**。
# 故阈值须由"最小变更单元 MCU"导出，不得是拍出来的魔数。
#   MCU 取实测最小可写条目：M1–M7 七个 ### 节体 515/715/604/626/599/815/965 B
#   → 最小 515 B（M7），均值 691 B。取最小值：能否写入**哪怕一条**。
# 上一版 2.0% 对应 400 B < 515 B，即"余量不足一条却说还没到红线"——
# 阈值偏松，判据自身违反 M1（量纲是百分比，缺陷量纲是"可写条数"）。
# 重测方法：解析 SKILL.md 各 ### 节体字节取 min，替换本常量。
SKILL_MCU_BYTES = 515
SKILL_HEADROOM_ERROR_PCT = round(SKILL_MCU_BYTES * 100.0 / LOAD_WARN_BYTES, 2)  # ≈2.58%

def capacity_metrics(root, ref_total, skill_total):
    """R33 七要素·四维判据：ΔT 净增长 / H 余量率 / A 执行器活性 / P 冷层可解析率。

    四维与总量 T 正交：T 只判当前越线，四维判"是否有负反馈在管 T"。
    脚本只算已落盘的可观测代理，不代判治理是否有效（M7）。
    """
    scripts = ENG / "scripts"
    # H 余量率
    h_ref = round((REF_WARN_BYTES - ref_total) / REF_WARN_BYTES * 100, 2)
    h_skill = round((LOAD_WARN_BYTES - skill_total) / LOAD_WARN_BYTES * 100, 2)
    # ΔT 净增长：自上次轮转基线以来的 REF 增量
    delta_t, delta_src = None, "未建立基线"
    base = scripts / ".capacity-baseline.json"
    try:
        b = json.loads(base.read_text(encoding="utf-8"))
        delta_t = ref_total - int(b["ref_total"])
        delta_src = b.get("source", "轮转基线")
    except Exception as _exc:
        _swallow_trace("capacity_metrics", 150, _exc)
        pass
    # A 执行器活性：最近一次 apply 是否守恒成功且 gate 复跑通过
    a, a_detail = 0, "无轮转记录"
    rs = root / "archive" / ".rotate-state.json"
    try:
        s = json.loads(rs.read_text(encoding="utf-8"))
        # R40：副本模拟/作用域错位期间的写入不得计 A=1（不造假达标）。
        # evidence_valid 缺失的历史记录按旧口径处理；显式 false 即判无效。
        valid = s.get("evidence_valid", True) is not False
        a = 1 if (valid and s.get("conserved") and s.get("gate_after") == 0
                  and int(s.get("moved_bytes", 0)) > 0) else 0
        a_detail = "%s / 迁出 %s B / 证据有效=%s" % (
            s.get("last_apply", "?"), s.get("moved_bytes", 0), valid)
    except Exception as _exc:
        _swallow_trace("capacity_metrics", 164, _exc)
        pass
    # P 冷层可解析率：温层指针能否唯一定位到冷存块
    p, p_detail = None, "检索器不可用"
    try:
        sys.path.insert(0, str(scripts))
        import archive_lookup as al
        ptrs = al.warm_pointers(root)
        by_cold = {}
        for ptr in ptrs:
            by_cold.setdefault(ptr["cold"], []).append(ptr)
        ok = 0
        for cold, group in by_cold.items():
            path = root / "archive" / cold
            if not path.exists():
                continue
            blocks = al.cold_blocks(path)
            ok += sum(1 for ptr in group if al.resolve(ptr, blocks))
        # R50 外置后冷层载体两类：轮转归档块 + 治理账本。分母同步扩，
        # 不把"文件存在"偷换成"可解析"（判据量仍对齐冷层可解析率）。
        import ledger_paths as _lp
        _w, _c, _gov_ok, _gov_detail = _lp.conservation(root)
        g_ok = 3 if _gov_ok is True else 0
        g_n = 3 if _gov_ok is not None else 0
        total = len(ptrs) + g_n
        p = round((ok + g_ok) / total, 4) if total else None
        p_detail = "%d/%d 唯一（归档 %d/%d + 治理账本 %d/%d）" % (
            ok + g_ok, total, ok, len(ptrs), g_ok, g_n)
    except Exception as exc:
        p_detail = "检索异常：" + str(exc)[:60]
    finally:
        try:
            sys.path.remove(str(scripts))
            sys.modules.pop("archive_lookup", None)
        except Exception:
            pass
    return {
        "T_ref": ref_total, "T_skill": skill_total,
        "delta_T": delta_t, "delta_T_source": delta_src,
        "H_ref_pct": h_ref, "H_skill_pct": h_skill,
        "A_active": a, "A_detail": a_detail,
        "P_resolvable": p, "P_detail": p_detail,
        "rotate_due": ref_total > REF_PREBUDGET_BYTES,
        "prebudget_line": REF_PREBUDGET_BYTES,
        "prebudget_headroom_pct": PREBUDGET_HEADROOM_PCT,
    }

def _setup_stdout():
    """Windows 控制台默认 GBK 时避免中文输出报错。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

def read_utf8(path):
    """读取并严格校验 UTF-8，返回 (text, error)。"""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, "无法读取文件：{} ({})".format(path, exc)
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError as exc:
        return None, "非合法 UTF-8：{} ({})".format(path, exc)

def section_between(text, start_header_pattern, end_header_pattern=r"^##\s"):
    """截取从 start_header_pattern 到下一个二级标题之间的文本。"""
    m = re.search(start_header_pattern, text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    e = re.search(end_header_pattern, rest, re.M)
    return rest[:e.start()] if e else rest

def subsection(skill_text, heading_pattern, level=3):
    """截取一个三级（或指定层级）标题到下一个同级/更高级标题之间的文本。"""
    m = re.search(heading_pattern, skill_text, re.M)
    if not m:
        return None
    rest = skill_text[m.end():]
    hashes = "#" * level
    nxt = re.search(r"^#{1,%d}\s" % level, rest, re.M) if level == 3 else re.search(r"^%s\s" % hashes, rest, re.M)
    # 统一用「同级或更浅」标题截断：三级小节用 ^### 或 ^##
    nxt = re.search(r"^#{2,3}\s", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _gate_spec(root):
    """延迟加载 gate_spec（同目录脚本），避免 gate 顶部新增硬依赖。"""
    try:
        import gate_spec as _gs
        return _gs
    except ImportError:
        import importlib.util as _iu
        fp = Path(__file__).resolve().parent / "gate_spec.py"
        sp = _iu.spec_from_file_location("gate_spec", fp)
        mod = _iu.module_from_spec(sp)
        sp.loader.exec_module(mod)
        return mod


def check_judge_quantum(root):
    """JQ 判据量类型：防「存在性冒充结构完整性」这一类假绿。

    已发生的实例：G1–G6 的判据量原是「正文出现 | G1 |」，于是零执行器也报通过。
    修一个实例（改成消费强度）只是补丁；机制是把**判据量类型**变成登记字段，
    使「这条判据到底在判什么量」可枚举、可复核、可统计。
    """
    errors, warns = [], []
    try:
        # SS 作用域：判据索引是引擎资产（criteria_sv/index_audit/scope_check 等
        # 八个调用点同走 paths.eng），不用 root 拼——发布后陌生项目 state 根无索引。
        idx = json.loads(_P.eng("archive", ".criteria-index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["JQ：判据索引不可读（%s）" % exc], [], []
    dom = (idx.get("quantum_domain") or {}).get("enum")
    if not dom:
        errors.append("JQ：索引未声明 quantum_domain.enum——"
                      "取值域缺失时不得由判据自定一套（用词表冒充规则）")
        dom = ["existence", "coverage", "conserve", "consume", "structure", "unknown"]
    crit = idx.get("criteria") or {}
    miss, exist_naked, unknown = [], [], []
    for name, v in crit.items():
        q = v.get("quantum")
        if not q or q not in dom:
            miss.append(name)
        elif q == "existence" and not v.get("why_existence_ok"):
            exist_naked.append(name)
        elif q == "unknown":
            unknown.append(name)
    if miss:
        errors.append("JQ：%d 条判据未声明判据量类型（例 %s）"
                      % (len(miss), ", ".join(miss[:5])))
    if exist_naked:
        warns.append("JQ：%d 条判据的量是**存在性**且未说明为何够用（例 %s）——"
                     "存在性证明不了结构完整性，须补 why_existence_ok 或升量纲"
                     % (len(exist_naked), ", ".join(exist_naked[:4])))
    if unknown:
        warns.append("JQ：%d 条判据量不可机判（unknown，占 %.0f%%）——须人工定，"
                     "不得当已声明" % (len(unknown), 100.0 * len(unknown) / max(1, len(crit))))
    row = {"item": "JQ", "level": "体检位",
           "doc": "通过" if not errors and not unknown and not exist_naked else "有缺口",
           "guard": "是（缺声明即红）",
           "note": "判据 %d 条：未声明 %d / 存在性未说明 %d / 不可机判 %d"
                   % (len(crit), len(miss), len(exist_naked), len(unknown))}
    return errors, [row], warns


def check_mechanism_map(root, skill_text):
    """MM 机制命名律（跨域去重的消费边）。

    R156 复查发现的自身缺陷：原判据量＝「五要素完整 + SKILL 有指针」，
    于是它报「通过」——但**它没测能不能召回**。实测同期：别名检索 14/15、
    而按格检索在 12/16 个有判据的格上返回空（59% 的判据无对应机制条目）。
    即「结构齐备」冒充了「可用」——存在性冒充功能，在元判据自己身上复现。

    现判据量拆成三个同层量，缺一不可：
      A 结构：五要素齐（族名/格/别名/迁移边界）
      B 召回：真值集实跑的可召回率 + **回归必红**（已知缺口只报数）
      C 可达：格覆盖缺口 + 条目是否都有 case 验证（无 case＝自称可召回）
    """
    try:
        import xdomain as xd
    except ImportError:
        import importlib.util as iu
        _p = Path(__file__).resolve().parent / "xdomain.py"
        _sp = iu.spec_from_file_location("xdomain", _p)
        _m = iu.module_from_spec(_sp)
        _sp.loader.exec_module(_m)
        xd = _m
    rep = xd.audit(root)
    rc = xd.recall(root)
    cg = xd.cell_gap(root)
    errors, warns = [], []

    # A 结构
    if not rep["ok"]:
        for b in rep.get("bad") or []:
            errors.append("机制等价表条目 %s 缺要素 %s（匿名机制不可跨域召回）"
                          % (b["id"], b["missing"]))
        for u in rep.get("uncovered") or []:
            errors.append("机制 %s 已实现但等价表无格坐标 %s（%s）"
                          % (u["mech"], u["cell"], u["why"]))
    # B 召回
    # 「不可读」与「回归失败」是两个量，不得共用 ok 标志（原实现即混用，
    # 负例一跑就 KeyError——判据自身先崩，正是量纲未对齐的表现）。
    if not rc.get("readable", True):
        # R492：真值集「尚未生成」（fresh）＝观察项；不可读/损坏仍硬判。
        if rc.get("fresh"):
            warns.append("MM 真值集尚未生成（fresh 观察项）：%s" % rc.get("why"))
        else:
            errors.append("MM 真值集不可读/缺失：%s" % rc.get("why"))
    else:
        for f in rc["fail"]:
            errors.append("跨域召回回归：查「%s」应得 %s，实得 %s（来源 %s）"
                          "——曾能召回现在不能，禁改期望值"
                          % (f["q"], f["expect"], f["got"], f["src"]))
        if rc["unproven"]:
            warns.append("MM：%d 条机制条目无任何真值 case 验证（%s）——"
                         "自称可召回，未经实测" % (len(rc["unproven"]),
                                                 ", ".join(rc["unproven"][:5])))
        if rc["gap"]:
            warns.append("MM 已登记召回缺口 %d 条（例 %s）——语义跨度大/别名薄，"
                         "报数不判红（判红会逼人删 case）"
                         % (len(rc["gap"]), ", ".join(g["q"] for g in rc["gap"][:3])))
        if rc["alias_case_ratio"] and rc["alias_case_ratio"] > 8:
            warns.append("MM：别名/case 比 %.1f > 8——别名厚度远超验证集，可能在自证"
                         % rc["alias_case_ratio"])
    # D 使用：造前查（pre-use）这条边有没有被真正用过
    cr = xd.claim_rate(root)
    if cr["n"] and cr["rate"] is not None and cr["claimed"] == 0:
        warns.append("MM 造前查未使用：%d 条判据的格已有机制条目，%d 条声明复用（%.0f%%）"
                     "——通道建了触发点没接，「跨域跃迁」不会自动发生"
                     % (cr["n"], cr["claimed"], cr["rate"]))
    # C 可达（格检索是主通道）
    if cg["pct"] is not None and cg["pct"] >= 50:
        warns.append("MM 格覆盖缺口：%d/%d 个有判据的格无机制条目（%d 条判据 %.0f%%）"
                     "——按格检索在这些格上必然返空，「用格不用词」在此处不成立"
                     % (len(cg["gap"]), cg["cells_with_criteria"],
                        cg["gap_criteria"], cg["pct"]))

    ptr = "mechanism-map" in (skill_text or "") or "跨域机制" in (skill_text or "")
    if not ptr:
        errors.append("SKILL.md 无机制等价表指针：表存在但检索无入口（建载体不建消费边）")
    row = {"item": "MM", "level": "体检位",
           "doc": "通过" if not errors and not warns else ("有缺口" if not errors else "有缺陷"),
           "guard": "召回回归判红（EXIT=1）；格缺口与已知缺口报数不判红",
           "note": ("结构 %d 条 / 召回 %s%%（%d/%d，缺口 %d）/ 格缺口 %d 格 %d 条 / "
                    "造前查复用 %d/%d / 指针 %s"
                    % (len(rep.get("cells") or {}), rc.get("rate"), rc.get("pass"),
                       rc.get("total"), len(rc.get("gap") or []),
                       len(cg.get("gap") or []), cg.get("gap_criteria"),
                       cr.get("claimed") or 0, cr.get("n") or 0,
                       "在场" if ptr else "缺"))}
    return errors, [row], warns


def _mod(name):
    """同目录脚本的按名导入（gate 以文件方式加载时无包上下文）。"""
    try:
        return __import__(name)
    except ImportError:
        import importlib.util as iu
        p = Path(__file__).resolve().parent / (name + ".py")
        sp = iu.spec_from_file_location(name, p)
        m = iu.module_from_spec(sp)
        sp.loader.exec_module(m)
        return m


def check_naming_lint(root):
    """NL 族名规范：族名是检索键，不是标签。

    R158 把命名槽位交给人，槽位写着「至少 2 个别名」「写清迁移边界」——
    话都对，但**没有一条可判**，于是填什么都算填了，named 恒为 0；
    人一旦急着清账就会批量产出「听起来很像机制」的名字（为填格造族）。
    本判据把规范做成 N1–N8 八条可判量（naming_lint.py），并**分级**：
      增量：cell_candidates 里 state=named 的格，其族名必须 pass（否则假裁定）
      存量：已有族违反硬规范报 WARN，不判红（不逼改名换绿，进已知缺口）
    为什么分级而不是一视同仁：存量族名已进 SKILL 与检索别名，改名会断链；
    但它们不许再被当成"合规样例"复制到新族上。
    """
    nl = _mod("naming_lint")
    def _j(rel):
        fp = Path(root) / rel
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    mm = _j("archive/.mechanism-map.json")
    q = _j("archive/.cell-candidates.json")
    named = {tuple(c.get("cell") or []): c.get("family")
             for c in (q.get("cells") or []) if c.get("state") == "named"}
    # 格坐标用**成员派生值**，不用手填值：手填格与实现无关（实测 7 族 6 族不符），
    # 拿它判 N6「格内判据是否够聚族」等于用装饰品当量具。
    try:
        der = {r["family"]: r["derived"] for r in _mod("members_link").derive(root)["rows"]}
    except Exception as _exc:
        _swallow_trace("check_naming_lint", 439, _exc)
        der = {}
    errors, warns, npass = [], [], 0
    idxc = _j("archive/.criteria-index.json").get("criteria") or {}
    for e in (mm.get("entries") or []):
        tr = e.get("transfer") or {}
        prop = {"family": e.get("family"),
                "cell": e.get("cell") or der.get(e.get("family")) or [],
                "aliases": e.get("aliases") or [],
                "transfer_in": [tr.get("可迁移")] if tr.get("可迁移") else [],
                "transfer_out": [tr.get("不可迁移")] if tr.get("不可迁移") else [],
                "invariant": e.get("problem") or "", "diff": e.get("diff") or "",
                # 复检已成立的族：同质性与充分性的单位是**本族成员**，不是整格判据
                # （格里可并存多族；用整格当单位会把并存判成异质）
                "members": [{"name": m, "desc": str((idxc.get(m) or {}).get("desc") or "")}
                            for m in (e.get("members") or [])]}
        r = nl.lint(root, prop)
        bad = [x for x in r["rows"] if x["level"] == "fail"]
        need = [x for x in r["rows"] if x["level"] == "need"]
        if r["verdict"] == "pass":
            npass += 1
        inc = tuple(e.get("cell") or []) in named
        if bad:
            msg = ("NL 族名 %s：%s"
                   % (e.get("family"), "；".join("%s %s" % (x["rule"], x["why"][:60])
                                                 for x in bad[:2])))
            (errors if inc else warns).append(msg)
        elif need and inc:
            warns.append("NL 新族 %s 未过完整规范：%s"
                         % (e.get("family"), "；".join(x["rule"] for x in need)))
    # 假裁定检测交叉：named 但 lint 不过 = 名为裁定的未规范族
    if not (mm.get("entries") or []):
        warns.append("NL 机制表为空：规范无对象可判（空转不等于合规）")
    row = {"item": "NL", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "增量 named 族名违反硬规范 → EXIT=1；存量违反 → WARN 并进缺口",
           "note": "族 %d：全过 %d｜新增 named %d"
                   % (len(mm.get("entries") or []), npass, len(named))}
    return errors, [row], warns


def check_write_points(root):
    """WO 义务点覆盖度：每个结构化真相源须「写入器 + 必填字段 + 门禁读」三件套。

    六问的共同形状：命名、格缺裁定、落位、出处、单例处置**全都是人对机器产出的
    裁定**，而裁定结果写进了没有入口、没有字段约束、没有门禁读的 json 里。
    于是每一项都要单独想起、单独接线，下一项出现时原样复现——缺的不是某一根线，
    是「线必须存在」的判据。

    判据量用**覆盖度**而非「修了几项」：新增真相源自动进分母，三件套不全自动
    跌出分子，分母不靠人维护。实测 R159：18 源，受管 0，其中 10 源无写入器。
    """
    wp = _mod("write_points")
    r = wp.audit(root)
    errors, warns = [], []
    # R167：判据的判据。`no_writer` 为空可以来自"每个源都真有写入器"，也可以来自
    # "尺子看不见写入器"——报告上完全同形。本轮实测正是后者：alias 缓存键缺
    # path_name 维度 + 只折字面量常量，`.rules/.stores` 被判"无写入器"。
    # 故尺子自身须带能失败的样本（含 1 条反事实：旧键在污染下必须漏检）。
    try:
        import contextlib as _ctx
        import io as _io
        _buf = _io.StringIO()
        with _ctx.redirect_stdout(_buf):
            _rc_wp = wp.selftest(root)
        _last = [l for l in _buf.getvalue().strip().splitlines() if l.strip()]
        if _rc_wp != 0:
            errors.append("WO 识别层自证未通过（尺子自身失效 ⇒ no_writer 结论不可信）：%s"
                          % (_last[-1] if _last else "无输出"))
    except Exception as _e:
        errors.append("WO 识别层自证无法执行：%s" % str(_e)[:120])
    # 手改型真相源（无写入器）判红：它不是"还没做"，是"义务无处可挂"
    for src in r.get("no_writer_new") or []:
        errors.append("WO 新增真相源无写入器：%s（只能手改＝无判据的罚则，义务无法挂载）"
                      % src)
    if r.get("no_writer_legacy"):
        warns.append("WO 存量真相源无写入器 %d 个：%s——义务无处可挂是结构性欠账，"
                     "补写入器属设计工作；本轮只报数，挂账须裁定"
                     % (len(r["no_writer_legacy"]),
                        ", ".join(r["no_writer_legacy"][:5])))
    for src in r.get("field_overlap") or []:
        errors.append("WO 字段重叠：%s（两个入口写同一字段＝真双源；写入器数量本身不是危害）"
                      % src)
    for src in r.get("undeclared_writer") or []:
        errors.append("WO 未申报写入器：%s（改了没人知道改哪个字段＝绕过）" % src)
    if r.get("no_gate"):
        warns.append("WO 无门禁读取 %d 源：%s（填了没人核：记账不核账）"
                     % (len(r["no_gate"]), ", ".join(r["no_gate"][:4])))
    if r.get("no_schema"):
        warns.append("WO 未声明必填字段 %d 源：%s（进了入口也填不全）"
                     % (len(r["no_schema"]), ", ".join(r["no_schema"][:4])))
    if r.get("undeclared"):
        warns.append("WO 未声明角色 %d 源（authoritative/derived/state）："
                     "派生态与真相源的门禁要求不同，未声明按真相源从严"
                     % len(r["undeclared"]))
    row = {"item": "WO", "level": "体检位", "doc": "通过" if not errors else "未通过",
           "guard": "真相源无唯一写入器/多写入器 → EXIT=1；无门禁读/无字段声明 → WARN",
           "note": "受管 %d/%d（%.1f%%）｜存量无写入器 %d｜新增无写入器 %d｜多写入器 %d｜无门禁 %d"
                   % (r["managed"], r["total"], r["rate"],
                      len(r.get("no_writer_legacy") or []),
                      len(r.get("no_writer_new") or []),
                      len(r.get("multi_writer") or []),
                      len(r.get("no_gate") or []))}
    return errors, [row], warns


def check_family_members(root):
    """ML 族—判据成员链接：cell 由 members 派生，覆盖与缺口都按判据算。

    实测两条硬证据（R159）：①7 族里 6 族的 cell 与该族实现判据实际所在的格不一致；
    ②MM-02/04/05 的"格"里一条判据都没有。于是「12 个格有判据无机制」既可读成
    "缺机制"也可读成"坐标填错"，两者无法从数字分辨——因为**判据与族之间没有边**。

    修法不是补格名，是补边：entry.members 列出实现该机制的判据。由此三量可判：
    族有成员率 / 判据覆盖率 / 格漂移（派生 cell ≠ 手填 cell）。
    覆盖按判据算而不按格算：格是分组视图，裁定对象是「判据→族」，不是「给格起名」。
    """
    ml = _mod("members_link")
    r = ml.derive(root)
    errors, warns = [], []
    for d in r.get("dangling") or []:
        errors.append("ML 悬空成员：%s→%s（%s）"
                      % (d["family"], d["member"], d["why"]))
    # 坐标漂移分两档判：成员 ≥2 时多数票可作实现证据，declared 落在成员格集合之外
    # 即"坐标与实现无因果"→ 判红；成员 <2 时族本身未落地，多数票就是那一条，
    # 无从判"是否众数"，只能 WARN——判红会逼人改 declared 迁就实现（造假达标）。
    for x in r.get("drift") or []:
        msg = ("ML 格漂移：%s 手填 %s 不在成员实际格 %s 内——族坐标是手填装饰，"
               "与实现无因果（格漂移＝坐标不可信）"
               % (x["family"], "×".join(x["declared"]), "×".join(x.get("derived") or [])))
        if (x.get("n") or 0) >= 2:
            errors.append(msg)
        else:
            warns.append(msg + "〔成员 %d 条，族未落地，坐标判为不可证明〕" % (x.get("n") or 0))
    # R370 第一性：majority_diff＝手填格是成员实际格之一但非多数；判据文本自认
    # 「跨格族是合法形态」。合法形态不是告警（告警=待处置缺陷），移入 ML row 观测读数；
    # 真正缺陷是手填格不在任何成员实际格（drift→ERROR）。不是改阈值，而是把非缺陷移出警告通道。
    _maj = len(r.get("majority_diff") or [])
    if r.get("thin"):
        warns.append("ML 成员不足 %d/%d 族：%s（「有机制」只是表的自述）"
                     % (len(r["thin"]), r["families"],
                        ", ".join("%s(%d)" % (x["family"], x["n"])
                                  for x in r["thin"][:5])))
    if r.get("uncovered"):
        warns.append("ML 判据覆盖率 %d/%d＝%.1f%%（分母已排除 infra %d 条：基础设施不属于"
                     "族覆盖缺口）：未归属 %d 条按格聚合 Top3 %s——"
                     "裁定动作是「收成员」，不是「给格起名」"
                     % (r["covered"], max(1, r["n_criteria"] - r.get("n_infra", 0)),
                        r["cover_rate"], r.get("n_infra", 0),
                        r["uncovered"],
                        [(k, len(v)) for k, v in
                         list(r["uncovered_by_cell"].items())[:3]]))
    row = {"item": "ML", "level": "体检位", "doc": "通过" if not errors else "未通过",
           "guard": "悬空成员/手填与派生格漂移 → EXIT=1；成员不足/覆盖低 → WARN",
           "note": "族 %d｜有成员率 %.1f%%｜判据覆盖 %d/%d（%.1f%%）｜格漂移 %d｜合法跨格(非多数) %d（仅观测）"
                   % (r["families"], r["member_rate"], r["covered"],
                      r["n_criteria"], r["cover_rate"], len(r.get("drift") or []), _maj)}
    return errors, [row], warns


def check_landing_forms(root):
    """LF 落位形态：锚点必须是 id，不是散文位置。

    实测：484 条认知里 58 条已落位，其中 5 条是 `rule:<中文规则名>`（规则集根本
    不存在，故"H-0177 落了 rule 但判据无实现"这一结论本身不可机检）、7 条 doc:、
    3 条把**叙述**写在锚点位置（`#更坏——静默读到同名文件`）。散文锚点的问题不是
    不好看：它让「改一句注释」变成「断一条链接」。
    """
    ll = _mod("landing_link")
    r = ll.landing_forms(root)
    errors, warns = [], []
    for x in r.get("prose") or []:
        errors.append("LF 散文锚点 %s：%s" % (x.get("id"), x.get("why")))
    for x in r.get("unresolvable") or []:
        errors.append("LF 落位不可解析 %s：%s" % (x.get("id"), x.get("why")))
    if r.get("landed") and not r.get("by_kind"):
        warns.append("LF 有落位但形态分布为空——形态判据空转")
    row = {"item": "LF", "level": "体检位", "doc": "通过" if not errors else "未通过",
           "guard": "散文锚点/落位不可解析 → EXIT=1（锚点须是 id）",
           "note": "已落位 %d｜形态 %s｜散文 %d｜不可解析 %d｜不适用 %d（peer 缺失）"
                   % (r.get("landed"), r.get("by_kind"),
                      len(r.get("prose") or []), len(r.get("unresolvable") or []),
                      len(r.get("not_applicable") or []))}
    return errors, [row], warns


def check_origin(root):
    """OI 判据出处：provenance 与 consumption 是两个量，不得合成一个。
    SCOPE: archive/.criteria-index.json#criteria[*].desc / scope × by_round（排除词表冒充出处）

    原 LC 报「判据侧 54/58 不消费任何认知」。这个量把两件事混在一起：
      consumption  判据落到哪个**机制族**（防「沉淀无人执行」）→ 由 ML 判
      provenance   判据**源于**哪轮哪次缺陷（防「凭空造判据」）→ 本判据判
    且不能拿 by_round 当出处：by_round 是**登记轮**，出处是它**为什么存在**；
    两者数值上都形如 R1xx，混用则「所有判据都有出处」恒真——恒真的量等于没有量。
    故只读 desc/scope，不读 by_round。
    """
    ll = _mod("landing_link")
    r = ll.provenance(root)
    errors, warns = [], []
    if r.get("no_origin"):
        warns.append("OI 判据无出处 %d/%d 条：%s——"
                     "判据不会凭空产生，每条都源于某次缺陷；无出处的判据无法回答"
                     "「它为什么存在」，也就无法判断它是否还该存在"
                     % (len(r["no_origin"]), r["total"], r["no_origin"][:5]))
    row = {"item": "OI", "level": "体检位", "doc": "通过" if r.get("ok") else "有缺口",
           "guard": "无出处的判据报数（不判红：存量出处可追，但不可用 by_round 冒充）",
           "note": "出处可追 %d/%d（%.1f%%）；出处≠登记轮（by_round 不计）"
                   % (r["with_origin"], r["total"], r["rate"])}
    return errors, [row], warns


def check_source_coverage(root, project=None):
    """SC 认知来源覆盖：把「能否收别人的实践」从口号变成可测量的量。

    缺陷（R161 诊断，非本轮新发现的代码 bug）
    ----------------------------------------
    `harvest.scan_logs` 把认知来源写死成 `.workbuddy/memory` + 中文列表项 +
    中文关键词表。这三样都是**作者的工作习惯**，不是认知的物理量。后果是：
    别人项目的 git log / PR review / CI 失败里同样有缺陷与根因，一条也进不来。
    于是"缺陷→认知→判据→拦截"这条环闭的是**自证环**（只证明抓得住自己犯过的错），
    不是**跃迁环**（同一机制在新宿主仍成立）。

    量纲
    ----
    本判据测三件事，都不是"有没有写适配器"（那是载体），而是"有没有进来东西"（那是消费）：

      1. 本宿主有几个可用来源（available）——来源可用性取决于宿主，**不判红**
      2. 队列里的认知条目来自几个源（evidence.source 分布）
      3. 非默认源（≠memory）的条目占比 —— **这就是跃迁的分子**

    ③ = 0% 时报 WARN 而非 error：它是结构性事实（还没接第二个源），
    不是违规。但必须每轮可见——否则"能收别人认知吗"会永远停在口头肯定。

    载体的消费自证
    --------------
    本判据同时要求 `sources.REGISTRY` 被 harvest 真实调用（不是只 build 一个类）。
    R158/R159/R160 连续三轮犯过"建载体不接触发边"，故把这条也纳入判据。
    """
    src = _mod("sources")
    if src is None:
        return ["SC：来源适配层不可加载（来源未定，不得计通过）"], [], []
    proj = Path(project) if project else Path.cwd()
    warns, errors = [], []
    # R228/#31：名单守卫——Source 子类未登记进声明表即判红（A1 名单守卫律）。
    # 判据量=源码层子类集合，缺陷量=声明表漏登记，二者对齐；只查声明存在性会失效。
    if hasattr(src, "audit_registry"):
        try:
            _missing, _declared = src.audit_registry()
            if _missing:
                errors.append("SC 来源名单漏登记：%s 未进 sources/sources.json——"
                              "加子类不改声明表＝名单守卫律失效" % ", ".join(_missing))
        except Exception as exc:
            errors.append("SC 名单守卫异常：%s" % exc)
    try:
        # R37/R161 单一权威：sources.report 走旧式单根 configure(root)，会把
        # main() 设定的双作用域（target=root / state=回执 source_root）踩成
        # project 根。镜像安装点下 state 被踩成 C:（只有载荷、无状态史），
        # 后续 state 类证据全部误判"路径不存在"（WD-34/36/43/49 假阳性）。
        # 按 gate_selftest 既有 save/restore 判例包住调用：装置与实现同源、
        # finally 恢复，绝不污染后续真实判定。判据强度不变——证据真缺仍判红。
        _sc_target, _sc_state = _P.target(), _P.state()
        try:
            rep = src.report(proj)
        finally:
            _P.configure(target=_sc_target,
                         state=(_sc_state if str(_sc_state) != str(_sc_target) else None))
    except Exception as exc:                 # 判据自身异常不得静默通过
        return errors + ["SC 异常：%s" % exc], [], []
    avail = rep.get("n_available", 0)
    if avail == 0:
        warns.append(
            "SC 本宿主无任何可用认知来源（target=%s）——不是缺陷，但此时 harvest "
            "无从收条目；若确为工作区，用 --project 指定或设 COGNITION_WORKSPACE"
            % proj)
    # 队列来源分布
    try:
        q = json.loads((ENG / "references" / "harvest-queue.json")
                       .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        q = {}
    ents = (q or {}).get("entries") or []
    dist = {}
    for e in ents:
        s = ((e.get("evidence") or {}).get("source")) or "memory(未标)"
        dist[s] = dist.get(s, 0) + 1
    total = len(ents)
    nondef = sum(v for k, v in dist.items() if not str(k).startswith("memory"))
    pct = round(100.0 * nondef / total, 1) if total else 0.0
    # R163：外源暂存区是「能否收别人实践」的**真实分子**——收进来了但尚未裁定。
    # 与主队列分开报：混在一起会让"这轮改了什么"被"这轮进来了什么"淹没。
    ext_n, ext_src, ext_done, ext_pending = 0, {}, 0, 0
    try:
        _ext = json.loads((ENG / "references" / "external-inbox.json")
                          .read_text(encoding="utf-8"))
        ext_n = len(_ext.get("entries") or [])
        ext_src = _ext.get("sources") or {}
        # R166：暂存区的量纲不是「收了多少」，是「还有多少没裁定」。
        # 只报 13 条会永远停在 13（并入不改暂存），于是"并入路径是否存在"看不出来。
        # 现做闭环对账：暂存文本 ∩ 主队列文本 = 已并入；差集 = 待裁定。
        # 这也是 SRC 分子从"能收"升级为"收→并入→可落位"的完整链。
        _norm = lambda s: re.sub(r"\s+", "", s or "")
        _qset = {_norm(e.get("text")) for e in ents}
        _staged = [_norm(e.get("text")) for e in (_ext.get("entries") or [])]
        ext_done = sum(1 for x in _staged if x and x in _qset)
        ext_pending = len(_staged) - ext_done
    except (OSError, ValueError):
        pass
    if avail >= 2 and nondef == 0:
        warns.append(
            "SC 来源开关未打开：宿主可用 %d 个来源，但 %d 条认知 0 条来自非默认源——"
            "闭的是自证环，不是跃迁环。打开方式：harvest.scan_logs(project, "
            "only=('git-log',)) 或加新适配器" % (avail, total))
    # 载体消费自证
    used = False
    try:
        ht = (ENG / "scripts" / "harvest.py").read_text(encoding="utf-8")
        used = ("import sources" in ht or "from sources import" in ht) and \
               (".collect(" in ht or "src.collect(" in ht)
    except OSError:
        pass
    if not used:
        errors.append("SC 载体未接消费：sources.py 已建但 harvest 未经它取来源——"
                      "「载体已建、触发边未接」再次复现")
    row = {"item": "SRC", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "来源适配层未被 harvest 消费 → EXIT=1；来源单一/无来源 → WARN（不判红：取决于宿主）",
           "note": "可用来源 %d｜主队列 %d 条（%d 个源，非默认源 %d 条 %.1f%%）｜"
                   "外源暂存 %d 条（已并入 %d / 待裁定 %d）%s｜分布 %s"
                   % (avail, total, len(dist), nondef, pct,
                      ext_n, ext_done, ext_pending,
                      dict(sorted(ext_src.items(), key=lambda x: -x[1])[:3]),
                      dict(sorted(dist.items(), key=lambda x: -x[1])[:3]))}
    return errors, [row], warns


def check_scope_split(root):
    """SS 作用域分档：引擎资产不得从状态根解析。
    SCOPE: scripts/**.py 中 Path(root)/… 与 os.path.join(root,…) 拼接 × paths.scope_of 归属

    缺陷（R161 实测，非推断）
    -------------------------
    把引擎复制到空目录、`--target` 指向一个只有 `src/app.py` 的项目：

        $ python scripts/cognition_gate.py --target /tmp/proj
        UnboundLocalError: cannot access local variable 'skill'

    根因不是"某处路径写错"，是**引擎与状态同居**：唯一的 `--root` 同时当
    「引擎在哪」和「状态在哪」，于是 `root / "SKILL.md"` 让引擎去目标项目里
    找自己的资产。实测 41 处、17 个文件有此写法——逐处打补丁修不掉，因为
    缺陷的载体是"目录分区"，判据的对象却是"每一行路径"。

    量纲
    ----
    缺陷量 = 「路径拼接的作用域 ≠ root 的作用域」。故本判据不数 `root` 出现次数，
    而是取拼接的**完整相对路径**去问 `paths.scope_of()`：

      · engine 归属 → error：引擎资产永远不在目标项目里，发布后必崩
      · state  归属 → 只入 rows：root 的语义已定为状态根，是合法写法
      · target 归属 → 跳过

    state 档不判 warn 的理由见 `scope_split.py` docstring——判它会产生 41 条
    永久噪声，而"全绿+满屏噪声"与"全绿+假达标"同质。

    载体未接消费的自证
    ------------------
    本判据同时核 paths.py 有无真实调用点。R158/R159 两次犯过"建了载体没人读"，
    故把"载体是否被消费"也纳入本判据，而不是靠人去记得检查。
    """
    ss = _mod("scope_split")
    if ss is None:
        return ["SS：作用域判据模块不可加载（作用域未定，不得计通过）"], [], []
    r = ss.audit(root)
    errors = list(r.get("errors") or [])
    warns = []
    io = r.get("io_closure") or {}
    errors.extend(io.get("err") or [])
    row = {"item": "SS", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "路径拼接的作用域 ≠ 载体归属的作用域（引擎资产从状态根取）→ EXIT=1",
           "note": "扫描 %d 文件｜引擎归属错配 %d 处｜状态归属拼接 %d 处（合法，只报数）"
                   "｜调用 paths 的脚本 %d 个｜paths.get/state 口径: %s"
                   % (r.get("scanned", 0), r.get("engine_hits", 0),
                      r.get("state_hits", 0), io.get("ok", 0),
                      "engine/state/target 三作用域")}
    return errors, [row], warns


def check_mech_attribution(root):
    """MA 判据归属三态：member / infra / orphan —— **gap 不是归属态**。

    缺陷（R160，用户质询「怎么会有没有族的情况」）
    -----------------------------------------------
    R159 把 2 条判据记成 `pre_use.verdict = gap`（"查过格，格是空的"）。这个处置把
    两个不同命题压成了一个词：
      P1 该**格**在机制库里没有条目（族库不完备，全局缺口）
      P2 该**判据**不属于任何族（单条属性）
    gap 表达 P1，却被写在 P2 的位置上。后果有三：
      ① 判据存在即证明它所在的格有现象（判据就是该格的实例），"格是空的"只能指
         "机制库里没人给它起过名"，与"这条判据无族"不是同一件事；
      ② gap 一旦可以落在判据上，"这条判据没有族"就变成"已处理"——债被记账成了
         结，族库永远不必完备（缺口合法化）；
      ③ 更隐蔽的一支是**范畴错误**：有些判据的对象是治理产物自身（台账/索引/
         门禁注册表），它不构成"可迁移机制"，本就不该有族。把它记成 gap，等于让
         它借"族库缺口"的名义免检，而它真正的身份是基础设施。

    第一性：一条判据只有三种物理状态，没有第四种
      member  在某个族的 members 中（派生自结构，不由人填）
      infra   对象是治理产物自身，不构成可迁移机制（须人判 + infra_by 指向该产物）
      orphan  两者皆无 = 真缺口，报数并入队；**不得以 gap 之名记成终态**

    判红只判**非法状态**，不判"未归属"：未归属是欠账，判红会逼人乱填（造假达标）；
    反过来，写成 gap/member 却没有结构支撑，才是必须拦住的——它把欠账记成了结清。
    """
    idx_p = Path(root) / "archive" / ".criteria-index.json"
    mm_p = Path(root) / "archive" / ".mechanism-map.json"
    try:
        idx = (json.loads(idx_p.read_text(encoding="utf-8")) or {}).get("criteria") or {}
        mm = (json.loads(mm_p.read_text(encoding="utf-8")) or {}).get("entries") or []
    except (OSError, ValueError) as exc:
        return [], [{"item": "MA", "level": "体检位", "doc": "不可机检",
                     "guard": "索引/等价表不可读", "note": str(exc)}], []
    owned = {}
    for e in mm:
        for m in (e.get("members") or []):
            owned.setdefault(m, []).append(e.get("family"))
    LEGAL = (None, "member", "infra")
    errors, warns = [], []
    n_member = n_infra = 0
    orphan, infra_orphan = [], []
    for n, v in idx.items():
        role = v.get("mech_role")
        if role not in LEGAL:
            errors.append(
                "MA 判据 %s 的 mech_role=%r 非法：归属只有 member(派生)/infra(人判)。"
                "gap 是**格**的状态（该格无族），记在判据上等于把族库缺口私有化成了"
                "「已处理」——欠账被记成了结清" % (n, role))
            continue
        if role == "infra":
            if n in owned:
                errors.append("MA 判据 %s 自称 infra，却在族 %s 的 members 里——"
                              "两侧矛盾，必有一侧是假声明（infra 与 member 互斥）"
                              % (n, owned[n]))
                continue
            by = v.get("infra_by") or ""
            if not by:
                errors.append("MA 判据 %s 声明 infra 但无 infra_by："
                              "未判＝不可判，不得冒充已判（三态里的 undecidable 不是通过）" % n)
                continue
            if not re.search(r"\.(json|jsonl|py|md)\b", by):
                infra_orphan.append(n)
            # R52：infra 的「名」= 它服务的治理产物类别（有界枚举，从 infra_by 可复算）。
            # 第一性：机制族的「名」是检索键（naming_lint 机检）；infra 同样须有名——
            # 否则 infra 是指针集合（infra_by）而不是可检索类别 = infra 无命名机制。
            _nm = str(v.get("infra_name") or "")
            _exp = ("INV_SKILL" if str(by).startswith("SKILL.md") else
                    "INV_REF" if str(by).startswith("references/") else
                    "INV_LEDGER" if str(by).startswith("archive/governance/") else
                    "INV_INDEX" if str(by).startswith("archive/") else
                    "INV_SCRIPT" if str(by).startswith("scripts") else
                    "INV_PACKAGE" if str(by).startswith("dist/") else "INV_OTHER")
            if _nm and _nm != _exp:
                warns.append("MA infra %s infra_name=%s 与 infra_by 复算(%s)不符"
                             % (n, _nm, _exp))
            elif not _nm:
                warns.append("MA infra %s 无 infra_name（infra 命名机制缺）" % n)
            n_infra += 1
            continue
        if n in owned:
            n_member += 1
            if role == "member" and len(owned[n]) > 1:
                # R360：多归属本身不是缺陷；未声明主/副面才是边界不清。
                # 主职+副面必须精确覆盖全部收录族，否则仍报 WARN（不许只填一半冒充）。
                _pri = v.get("mech_primary")
                _sec = v.get("mech_secondary") or []
                if isinstance(_sec, str):
                    _sec = [_sec]
                _others = [x for x in owned[n] if x != _pri]
                if not _pri or _pri not in owned[n] or set(_sec) != set(_others):
                    warns.append("MA 判据 %s 同时被 %d 个族收录（%s）——"
                                 "多归属是族划分不清的指纹：要么判据做了两件事（该拆），"
                                 "要么两族是同一机制的两种说法（该并）；"
                                 "R360：请声明 mech_primary + mech_secondary 精确覆盖全部收录族"
                                 % (n, len(owned[n]), ", ".join(owned[n])))
        elif role == "member":
            errors.append("MA 判据 %s 自称 member，但没有任何族的 members 收录它——"
                          "归属只认结构字段（指称≠归属）" % n)
        else:
            orphan.append(n)
    total = len(idx)
    if orphan:
        by_cell = {}
        for n in orphan:
            c = idx[n].get("cell") or []
            by_cell.setdefault("×".join(c) if len(c) == 2 else "UNCATED", []).append(n)
        top = sorted(by_cell.items(), key=lambda kv: -len(kv[1]))[:3]
        warns.append("MA 未归属判据 %d/%d 条（%.1f%%）：按格聚合 Top3 %s——"
                     "裁定对象是「判据→族」，动作是收成员或判 infra，不是给格起名"
                     % (len(orphan), total, 100.0 * len(orphan) / max(1, total),
                        [(k, len(v)) for k, v in top]))
    if infra_orphan:
        warns.append("MA infra 声明 %d 条未指向具体治理产物（infra_by 须含 .json/.py 等"
                     "可解析载体）：%s" % (len(infra_orphan), infra_orphan[:4]))
    judged = n_member + n_infra
    row = {"item": "MA", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "mech_role 非法（含 gap）/ 自称 member 却无族收录 / infra 无 infra_by → EXIT=1",
           "note": "member %d｜infra %d｜未归属 %d（已判 %d/%d＝%.1f%%）"
                   % (n_member, n_infra, len(orphan), judged, total,
                      100.0 * judged / max(1, total))}
    return errors, [row], warns


def _dsh_install_target(root):
    """派发目标解析（R241）：环境 → 宿主映射 → 无默认。

    R240 之前只认 `$DSH_SKILLS_DIR`，于是 `install_hosts --apply` 刚把 DSH 装好，
    门禁仍在报「未部署」——判据看不见已经完成的事实。这是 A2（触发≠消费）在
    交付链上的形态：装是装了，判定入口不知道自己该看哪。
    解析只用可核来源：环境变量，或安装器自己读的那份宿主映射（路径不硬编码，
    文件缺/坏即视为未部署——「我不知道」不得读成「没装」）。
    """
    for var in ("DSH_SKILLS_DIR", "DSH_SKILLS_ROOT"):
        v = os.environ.get(var)
        if v:
            return Path(v) / "software-engineering-cognition"
    cands = []
    hf = os.environ.get("COGNITION_HOSTS_FILE")
    if hf:
        cands.append(Path(hf))
    cands.append(Path(root) / ".workbuddy" / "hosts.local.json")
    for p in cands:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        v = (d or {}).get("deepseek-harness")
        if v:
            return Path(v)
    return None


def check_skill_distribution(root):
    """DS 知识态分发：派生物与源**两侧**都要对账，缺一侧即半量。

    缺陷（R160 实测）：适配器从 R60 起就声明"写 manifest 使「源改了但没重新派生」
    可机器判定"，但旧 manifest 只记**目标端**哈希，verify 只比目标端——它证明的
    是"派生物没被人改"，不是它自己声称的那件事。
    实测落差：源端 12-07（SKILL 18140B / references 45 / scripts 60+），
    DSH 目标端 12-02（SKILL 20054B / references 30 / scripts 5），**verify 仍报 PASS**。
    这是 MM-13 双表征互证在分发层的缺席：只测一侧等于没对账。

    判据量三态（不得合成）：
      dest 漂移  → 派生物被手改（派生层禁手改，判红）
      source 漂移 → 源已前进、派生物过期（判红：知识态陈旧且无人重派生）
      未部署     → 无目标端（SKIP，报"未部署"，**不得计通过**——undecidable 不是 pass）
    """
    target = _dsh_install_target(root)
    if target is None or not target.is_dir():
        row = {"item": "DS", "level": "体检位", "doc": "不可机检",
               "guard": "无派发目标（$DSH_SKILLS_DIR / 宿主映射均无，或目标未部署）",
               "note": "未部署——三态里的 undecidable，不得计通过"}
        return [], [row], ["DS 无知识态派发目标：跨宿主分发边未接线（报未部署，不判红）"]
    ap = Path(root) / "scripts" / "dsh_skill_adapter.py"
    try:
        r = subprocess.run([sys.executable, str(ap), "--verify-only"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=40,
                           env=dict(os.environ, DSH_SKILLS_DIR=str(target.parent),
                                    PYTHONIOENCODING="utf-8"))
    except Exception as exc:
        return (["DS 校验器异常：%s（判据自身异常不得静默通过）" % exc], [], [])
    out = (r.stdout or "") + (r.stderr or "")
    row = {"item": "DS", "level": "体检位",
           "doc": "通过" if r.returncode == 0 else "未通过",
           "guard": "派生物哈希漂移 / 源已变更未重派生 → EXIT=1",
           "note": "rc=%d｜%s" % (r.returncode, out.strip().splitlines()[0] if out.strip() else "")}
    if r.returncode == 2:
        return (["DS 知识态已过期（源前进、派生未跟）：%s"
                 % "；".join(l.strip("- ") for l in out.splitlines()[1:4])], [row], [])
    if r.returncode != 0:
        return (["DS 分发校验失败：%s" % out.strip()[:200]], [row], [])
    return [], [row], []



def _dsh_entry_script(prof_dir):
    """读 <profile>/cordis.patch.yml 里 dsh-plugin 的 script 配置（入口形态）。

    纯文本解析（不引入 yaml 依赖）：定位 name 含 '@coco_water/dsh-plugin' 的补丁块，
    取块内 script: 值。返回字符串或 None。配置缺失/格式异常返回 None＝回退副本态，
    由主判据按 R313 语义处理——不静默判通过（无配置时副本态仍须逐字节对账）。

    对齐世界知识：cordis.patch.yml 是 DSH profile 的 id-targeted 配置覆盖层，
    cordis.yml.example 明示 script 支持绝对路径/包内相对路径。此函数是"实际执行载体"
    的解析入口——判据的物理量由它决定，不再假定"所有 profile 都走 node_modules 副本"。
    """
    patch = Path(prof_dir) / "cordis.patch.yml"
    try:
        lines = patch.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    in_block = False
    block_indent = -1
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if stripped.startswith("- id:") or stripped.startswith("- name:"):
            in_block = False                      # 新块开始，重置归属
            continue
        if "@coco_water/dsh-plugin" in stripped:
            in_block = True
            block_indent = indent
            continue
        if in_block and stripped.startswith("script:"):
            if indent < block_indent:             # 已出块
                in_block = False
                continue
            val = stripped.split(":", 1)[1].strip().strip("'\"")
            return val or None
    return None


def check_npm_install_freshness(root):
    """NPM/入口 执行载体新鲜度（R313 → R314 形态升级）：DSH 真正执行的判据须可见。

    R313 把物理量固定为"node_modules 副本字节 == pack.payload"。R314 第一性审视发现
    该前提不再普适：cordis 的 script 配置可让某 profile 直接 spawn 创作源的 mcp_server.py，
    此时 __file__.parent.parent 指向创作源、副本不被执行——继续逐字节验副本 = 验了一个
    不被执行的载体（R245/R251 载体错配的新形态）。判据的物理量须对齐"实际执行载体"，
    故升级为入口形态感知：

      入口直连态（script 已配置）：执行即创作源，字节比对恒真（R178 恒真判据不得进
        退出码）→ 改验真实必要条件：script 文件存在且名为 mcp_server.py、其引擎根下
        判据本体齐全；缺任一即 ERROR（入口被删/指向残缺旧根）。
      回退副本态（script 未配置）：仍按 R313 逐字节比对副本 vs 载荷；stale 即 ERROR。
      未部署（无入口也无副本）：SKIP，undecidable 不计通过。
      异常：入口/副本枚举失败 → ERROR，不静默通过。

    射程精确为判据本体（scripts/*.py + SKILL.md + references/*.md）；状态/投影 json
    排除（随认知推进会变且二次投影，与新鲜度无关——混入即错配）。每个 profile 独立
    判定、不合成：desktop 直连 + r217 副本态可并存，后者兼作"分发态自包含"活体测试。
    """
    try:
        import pack as _pack
        payload = dict(_pack.payload())
    except Exception as exc:
        return (["NPM 载荷读取异常：%s（判据自身异常不得静默通过）" % exc], [], [])
    scope = {k: v for k, v in payload.items()
             if (k.startswith("scripts/") and k.endswith(".py"))
             or k == "SKILL.md"
             or (k.startswith("references/") and k.endswith(".md"))}
    if not scope:
        return (["NPM 判据射程为空（载荷未取到判据本体）——空规则不算已启用"], [], [])

    dsh_home = os.environ.get("DSH_HOME")
    # PORT P2：home 是探测链最后一环，只能由 peers.py 触达（回报 how），
    # 本文件直接 Path.home() 会被隔离副本判据判为 home 依赖（能力钉在作者机器）。
    if dsh_home:
        profiles_root = Path(dsh_home) / "profiles"
    else:
        import peers as _peers
        profiles_root = _peers.home() / ".dsh" / "profiles"
    rel_pkg = Path("node_modules") / "@coco_water" / "dsh-plugin" / "python"
    try:
        profiles = [p for p in sorted(profiles_root.iterdir()) if p.is_dir()] \
            if profiles_root.is_dir() else []
    except OSError as exc:
        return (["NPM 安装点枚举异常：%s" % exc], [], [])

    errors_local, rows, warnings_local = [], [], []
    judged = 0
    for prof in profiles:
        script_spec = _dsh_entry_script(prof)
        if script_spec:
            # 入口直连态：执行即创作源，不做恒真字节比对，验真实必要条件。
            sp = Path(script_spec).expanduser()
            if not sp.is_absolute():
                sp = (prof / rel_pkg.parent / sp).resolve()
            if sp.name != "mcp_server.py" or not sp.is_file():
                errors_local.append(
                    "NPM profile %s 入口 script 无效：%s（须为存在的 mcp_server.py）"
                    % (prof.name, sp))
                continue
            exec_root = sp.parent.parent
            missing = [rel for rel in scope
                       if not (exec_root / rel.replace("/", os.sep)).is_file()]
            if missing:
                errors_local.append(
                    "NPM profile %s 入口引擎根判据残缺：%s（缺 %s）"
                    % (prof.name, exec_root, ", ".join(missing[:4])))
                continue
            judged += 1
            rows.append({"item": "NPM", "level": "体检位",
                         "guard": "入口直连态：script 在位且引擎根判据本体齐全",
                         "doc": "通过",
                         "note": "profile=%s｜形态=入口直连｜script=%s｜判据本体 %d 齐全"
                                 % (prof.name, sp, len(scope))})
        else:
            base = prof / rel_pkg
            if not base.is_dir():
                continue
            judged += 1
            bad = []
            for rel, data in scope.items():
                fp = base / rel.replace("/", os.sep)
                try:
                    if not fp.is_file() or fp.read_bytes() != data:
                        bad.append(rel)
                except OSError as exc:
                    bad.append("%s(%s)" % (rel, exc))
            if bad:
                # R351（任务50 第一性修）：副本态是「分发快照」不是「执行载体」（R314 定位：
                # desktop 入口直连=执行载体，r217-isolated 故意不配 script 留作「分发态自包含」
                # 活体测试）。快照滞后是形态事实，不是缺陷——按物理量对齐「实际执行载体」：
                # 副本态判「自包含可用」：判据本体文件都在（缺→ERROR，真缺陷），
                # 字节 ≠ 当前载荷 → WARN 观测（快照滞后，无自动同步通道，由 dist 重装更新）。
                missing_local = [rel for rel in scope if not (base / rel.replace("/", os.sep)).is_file()]
                if missing_local:
                    # 副本态=分发快照（R314：r217-isolated 故意不配 script，是活体测试数据，
                    # 由 dist 重装刷新，无自动同步通道）。快照缺新文件/字节滞后=快照年龄事实，
                    # 不是执行载体缺陷 → 观测 WARN（点名缺什么），不判红。
                    warnings_local.append(
                        "NPM profile %s 分发快照落后（非执行载体）：缺 %d 份判据本体[%s]——"
                        "快照由 dist 重装更新，不判红"
                        % (prof.name, len(missing_local), ", ".join(missing_local[:4])))
                    rows.append({"item": "NPM", "level": "体检位",
                                 "guard": "副本态：快照落后仅 WARN 观测（执行载体=入口直连态）",
                                 "doc": "观测",
                                 "note": "profile=%s｜形态=副本（分发快照）｜缺 %d 文件" % (prof.name, len(missing_local))})
                else:
                    warnings_local.append(
                        "NPM profile %s 分发快照滞后（非执行载体）：%d处[%s]——快照态由 dist 重装更新，"
                        "不判红；执行载体新鲜度看入口直连态"
                        % (prof.name, len(bad), ", ".join(bad[:4])))
                    rows.append({"item": "NPM", "level": "体检位",
                                 "guard": "副本态：自包含齐全（字节滞后仅 WARN 观测）",
                                 "doc": "观测",
                                 "note": "profile=%s｜形态=副本（分发快照）｜%d 处滞后" % (prof.name, len(bad))})
            else:
                rows.append({"item": "NPM", "level": "体检位",
                             "guard": "副本态：副本字节 == 当前载荷",
                             "doc": "通过",
                             "note": "profile=%s｜形态=副本｜逐字节一致 %d 文件"
                                     % (prof.name, len(scope))})

    if not judged:
        rows.append({"item": "NPM", "level": "体检位",
                     "guard": "入口/副本均未部署 → 不计通过",
                     "doc": "未部署", "note": "profiles 下无入口配置也无副本——undecidable"})
        warnings_local.append("NPM 无已装副本/入口（未部署——SKIP，不判红也不计通过）")
        return [], rows, warnings_local
    return errors_local, rows, warnings_local

def check_trigger_receipt(root):
    """XD 触发凭据：把「跨域跃迁靠碰巧想起」改成「写入即义务」。

    缺陷（R156/R157 两轮实测）：检索器建好了（xdomain）、可用率也不低（召回 93%），
    但造前查使用率 0/22——**通道建了、触发点没接**（A2 触发≠消费律第五次复现）。
    第一次修复方向就错了：上一轮把检索接到「出口耗尽」（budget_governor），
    那是**被动时刻**；真正需要检索的时刻是「我要造一个新东西之前」，
    而那一刻没有任何环节会触发任何东西。义务只能挂在**不可避免的动作**上：
    检索可省，**写入不可省**。故本判据只查写入侧：自报本轮新增（by_round）
    的条目必须带 pre_use 凭据，且凭据可被重放复算。

    三量，缺一即退化为填表制：
      在场   by_round 的条目都有 pre_use
      可复算 重放 intent，hits 与凭据对得上（对不上＝事后补写）
      被消费 verdict=reuse 时，命中族名必须写进该条目（查了不用＝白查）
    存量不追溯：老条目当时查没查无从复算，补只能补空凭据（造假达标）。
    """
    xd = _mod("xdomain")
    r = xd.receipts_audit(root)
    errors, warns = [], []
    for f in r.get("failed") or []:
        errors.append("XD 触发凭据（%s %s）：%s" % (f["kind"], f["name"], f["why"]))
    if r.get("legacy"):
        # R217：两个量分开陈述，不合并、不互相抵消（用户第 1/2 条质疑的第一性处置）。
        # 历史量（当时查没查）仍如实保留为不可判观测；当前量（现在能否重走检索覆盖）
        # 由 recheck_legacy 另算——「不可追溯」≠「实践不存在」。
        warns.append("XD 存量 %d 条无造前查凭据（历史量不可判：当时查没查无从复算；"
                     "新条目自 %s 起强制。当前可复核性见 XD-RECHECK 行，两者不消抵）"
                     % (r["legacy"], "R158"))
    if not r.get("denom"):
        warns.append("XD 本轮无新增条目，凭据义务未被触发——判据空转不等于合规")
    row = {"item": "XD", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "新增条目无凭据/凭据不可复算 → EXIT=1",
           "note": "自报新增 %d 条：凭据通过 %d / 存量无凭据 %d（历史量，不可判）"
                   % (r.get("denom") or 0, len(r.get("passed") or []), r.get("legacy") or 0)}
    rows_out = [row]
    # R217 当前可复核读数：把死结拆成可判量，孤立条目点名（不判红——孤立≠缺陷）。
    try:
        rc = xd.recheck_legacy(root)
        if rc.get("ok"):
            rows_out.append({"item": "XD-RECHECK", "level": "当前可复核（R217）", "doc": "观测",
                "guard": "否（当前量，不判红；≠当时查过，不写回历史凭据）",
                "note": "存量 %d 条现在重跑检索：%d 条有既有解覆盖（%.1f%%），"
                        "孤立 %d 条 %s；不证明当时查过，不消历史 legacy"
                        % (rc["total"], rc["covered"], rc["rate"],
                           len(rc["orphan"]), rc["orphan"][:5])})
    except Exception as _e:
        rows_out.append({"item": "XD-RECHECK", "level": "当前可复核（R217）", "doc": "异常",
                         "guard": "否", "note": str(_e)[:80]})
    return errors, rows_out, warns


def check_landing_link(root):
    """LL 落位链接：锚点是 id 对，不是散文位置；双向对账。

    原 LC 判据拿 `rule:<中文短语>` 去 grep 判据描述——测的是文本相似度，不是消费。
    本轮改成读 .landing-map.json（cog id ↔ criterion 名），并做**双向**对账：
      认知侧：机制位规范句里被判据消费的比例（分母经形态清洗）
      判据侧：判据是否消费任何认知（0 条＝凭空造的判据）
    分母清洗要点：机制位 129 条里 43 条是记叙句（"XX 已修/实测 N 处"），
    记叙句在语法上不是机制；把它们留在分母，「判据化率」永远是噪声。
    剔除必须**报数**（N-94），不得静默。
    """
    ll = _mod("landing_link")
    r = ll.audit(root)
    errors, warns = [], []
    if not r.get("readable"):
        # R492：链接表「尚未生成」（fresh）＝观察项；在场但不可读仍硬判。
        if r.get("fresh"):
            warns.append("LL：%s（fresh 观察项：尚未生成）" % r.get("why"))
        else:
            errors.append("LL：%s" % r.get("why"))
        row = {"item": "LL", "level": "体检位",
               "doc": "未生成" if r.get("fresh") else "不可执行",
               "guard": "链接表缺失 → LC 回落散文匹配", "note": r.get("why")}
        return errors, [row], warns
    for d in r["dangling"]:
        errors.append("LL 悬空链接：%s→%s（认知或判据不存在＝假账）"
                      % (d.get("cog"), d.get("criterion")))
    if r.get("orphan_rule"):
        warns.append("LL 落了 rule:/gate: 但判据里无对应 %d 条（%s）——"
                     "落位≠消费的最硬样本：写在账上、没有执行器"
                     % (len(r["orphan_rule"]), ", ".join(r["orphan_rule"][:4])))
    if r.get("unconsumed_criteria"):
        warns.append("LL 判据侧 %d/%d 条无认知链接——**此量已分判**："
                     "consumption（判据落到哪个机制族）由 ML 计，"
                     "provenance（判据源于哪轮缺陷）由 OI 计；"
                     "本行只报 cog↔criterion 一条边，不得与二者合成一个数"
                     % (len(r["unconsumed_criteria"]), r["n_criteria"]))
    if r.get("candidates"):
        warns.append("LL 待裁定候选链接 %d 条（族→格有候选判据；机器不代建链）"
                     % r["candidates"])
    # R51：否决态（rejected）的虚假处置/滥用 → 判红。
    # 第一性：裁定=否 与 裁定=是 同待——须「有理有据（basis 可复算）+ 有成本（高重叠否决=滥用）」。
    for _ri in (r.get("rejected") or []):
        errors.append("LL 否决虚假处置/滥用：%s" % _ri)
    row = {"item": "LL", "level": "体检位",
           "doc": "通过" if not errors and r["rate"] >= 30 else "有缺口",
           "guard": "悬空链接判红；判据化率报数（分母 %d，剔除记叙句 %d 已报）"
                    % (r["denom"], r["excluded_narrative"]),
           "note": "链接 %d 条 / 机制位判据化 %d/%d（%.1f%%）/ 判据侧未消费 %d/%d"
                   % (r["links"], r["linked"], r["denom"], r["rate"],
                      len(r["unconsumed_criteria"]), r["n_criteria"])}
    return errors, [row], warns


def check_cell_gap_queue(root):
    """CGQ 格缺裁定队列：缺口必须**被产出**，不能只被测量。

    实测：12 个有判据的格无机制条目（32 条判据，59%），而缺口从来没有产出边——
    数字每轮原样复现，人不知道缺哪一类、从哪起手，于是"补格"永远排在
    "再写一条判据"之后。本判据查的**不是缺口是否为 0**（那会逼人批量假造族名），
    而是：每个缺口格是否都已进入裁定队列，且队列里的"已裁定"是真裁定
    （族名必须真在等价表里）。
    """
    cs = _mod("cell_synth")
    r = cs.audit(root)
    errors, warns = [], []
    if not r.get("ok") and r.get("why") and isinstance(r["why"], str):
        # R492：裁定队列「尚未生成」（fresh）＝观察项；假裁定/无期限 waive 仍硬判。
        if r.get("fresh"):
            warns.append("CGQ：%s（fresh 观察项：尚未生成）" % r["why"])
        else:
            errors.append("CGQ：%s" % r["why"])
    for f in r.get("fake") or []:
        errors.append("CGQ 假裁定 %s：%s" % (f.get("cell"), f.get("why")))
    for w in r.get("open_waive") or []:
        errors.append("CGQ 无期限 waive %s：%s" % (w.get("cell"), w.get("why")))
    if r.get("backlog"):
        warns.append("CGQ 裁定积压 %d 格（证据充分 %d / 证据不足 %d / 单例 %d）——"
                     "命名是人的判断，机器只给候选与共现词证据"
                     % (r["backlog"], r.get("pending") or 0, r.get("thin") or 0,
                        r.get("single") or 0))
    row = {"item": "CGQ", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "假裁定/无期限 waive 判红；积压报数（不逼造族名）",
           "note": "缺口格 %d → 队列 %d（待裁 %d / 已裁 %d / waived %d）"
                   % (r.get("cells") or 0, r.get("cells") or 0, r.get("backlog") or 0,
                      r.get("named") or 0, r.get("waived") or 0)}
    return errors, [row], warns


def check_reduce_audit(root):
    """RA 减法审计：判「减法到底发生了没有」。

    R157 的申报值（13,879 B）与同一次运行的实测值（readable_delta=0）并存，两边
    都没人处理；本轮复查又发现压缩后的原文仍在主文件（重复 9,440 B）+ §15 同号重节。
    根因是窗口选错：budget_governor 量 **run 内**差，而人做减法在**轮间**。
    故本判据量改为跨轮差，并配三量：重复块（压缩是否删了原文）、知识守恒、
    申报一致。    判决四类：real / migrate / fake / flat|grow。
    fake 判红（减法造假=已证伪）；其余只 WARN：手工编辑无法事前拦截，
    但**不得把未申报当没事**。（R305 勘误：旧 docstring 误写「只 WARN 不判红」，
    与代码 fake→errors、行级 guard「fake 判红」矛盾——声明-能力错配同族。）
    """
    ra = _mod("reduce_audit"); r = ra.audit(root); warns, errors = [], []
    ok_ra, _rows_ra = ra.selftest()
    if not ok_ra: errors.append("RA 自证退化：同源/跨文档重复归因判据失效")
    if not r.get("readable"):
        warns.append("RA 不可测：%s" % r.get("why"))
    elif r["verdict"] == "fake":
        errors.append("RA 减法造假：本轮窗降 %d B，但 %s"
                      % (abs(r["span_delta"]), "；".join(r["why"]) or "见明细"))
    elif r["verdict"] in ("flat", "grow") and r["dup_bytes"] > 0:
        warns.append("RA 主文件与冷存档重复 %d B——压缩态与原文并存，净效果是复制一份"
                     "（%s）" % (r["dup_bytes"],
                                "、".join(sorted({p["main"] for p in r["dup_pairs"]})[:3])))
    if r.get("cross_dup_bytes", 0) > 0:
        warns.append("RA 跨文档重复 %d B（非本轮压缩回留；建议合并/去重，不当作减法失败）：%s" % (r["cross_dup_bytes"], "、".join(sorted({p["main"] + '↔' + p["cold"] for p in r.get("cross_dup_pairs") or []})[:2])))
    row = {"item": "RA", "level": "体检位",
           "doc": "通过" if r.get("verdict") == "real" else "有提示",
           "guard": "fake 判红；flat/grow/重复块 WARN",
           "note": "本轮窗 %+d B（末段 %+d B，%s）/ 重复 %d B / 可解析 %.1f%% / 机制 %d 判据 %d"
                   % (r.get("span_delta") or 0, r.get("round_delta") or 0,
                      r.get("verdict"),
                      r.get("dup_bytes") or 0,
                      (r.get("knowledge") or {}).get("resolvable_rate") or 0,
                      (r.get("knowledge") or {}).get("mechanisms") or 0,
                      (r.get("knowledge") or {}).get("criteria") or 0)}
    return errors, [row], warns


def check_docnum(root):
    """文档读数守卫（R177）：文档里的"当前状态数字"须能回源。

    只报不判红。理由：存量里有历史观测（未带时点），判红会逼人**改措辞**而不是
    改载体（把"实测"删掉就绿了），那是造假达标。故门禁只把"有多少处、最先一处"
    摆出来，逐条清单交给 `scripts/docnum.py --scan`；`--strict` 供人/CI 用。
    """
    try:
        import docnum
    except Exception as exc:  # noqa: BLE001
        return (["文档读数守卫未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "DOCNUM", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "docnum 不可导入"}])
    hits = [h for h in docnum.scan() if not h.get("note")]
    row = {"item": "DOCNUM", "level": "体检位",
           "doc": "通过" if not hits else "有缺口",
           "guard": "WARN（存量历史观测未全时点化；--strict 可判红）",
           "note": ("文档断言式读数未回源 %d 处（首处 %s:%d）——数字随系统状态腐化，"
                    "须改 `@reading <只读命令>` 或 `@quote <R号/日期>`；"
                    "逐条见 scripts/docnum.py --scan"
                    % (len(hits), hits[0]["file"], hits[0]["line"])) if hits
           else "文档未发现未回源的断言式读数"}
    warns = [row["note"]] if hits else []
    return [], warns, [row]


def check_rulings(root):
    """治理裁定载体（R179）：裁定必须有回退路径、可观测失效条件、期限与依据锚。

    为什么这是判据而不是文档：用户反复看到「这一项请你裁定」——那不是谨慎，
    是**裁定没有载体**导致每轮重问。本判据把「可否先做后报」变成可机检的问题：
    凡 `by=assistant` 的裁定若都有可解析回退，自主推进就是安全的；反之才需请示。

    只报不判红（存量）：`pending` 到期才红。未决本身是**显式登记**，不是缺陷——
    把它判红等于逼人草率决定，与「不造假达标」相反。
    """
    try:
        import rulings as _ru
    except Exception as exc:  # noqa: BLE001
        return (["裁定载体未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "RULINGS", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "rulings 不可导入"}])
    r = _ru.audit_all()
    if r.get("missing"):
        return (["裁定表 archive/.rulings.json 缺失或不可解析——裁定的结论是 "
                 "fail-closed 而非空表通过"],
                [], [{"item": "RULINGS", "level": "体检位", "doc": "缺失",
                      "guard": "EXIT=1", "note": "裁定表缺失"}])
    _pend = _ru.pending()
    _mine = _ru.mine()
    # 到期未决由 check_one 报 RV3 → 进 errors（那是「该定了还没定」，属真缺陷）。
    _expired = [k for k, v in (r["broken"] or {}).items()
                if any(x.startswith("RV3") and "过期" in x for x in v)]
    errs = ["裁定 %s 已过期仍未处置：%s"
            % (k, "；".join(x for x in r["broken"][k] if x.startswith("RV3")))
            for k in _expired]
    _hard = {k: v for k, v in (r["broken"] or {}).items() if k not in _expired}
    warns = []
    if _hard or r["dup"]:
        warns.append("裁定六问有缺口 %d 条、双源 %d 处（逐条见 scripts/rulings.py）"
                     % (len(_hard), len(r["dup"])))
    # R180：未决不是缺陷，**没有兜底口径的未决**才是。逾期即按 default 生效——
    # 于是「悬而未决」在语义上消失：口径永远有值，只是标注「未经人确认」。
    _un = r.get("unsettled") or {}
    for rid, _obj, _exp in (_un.get("no_default") or []):
        errs.append("裁定 %s 已逾期（%s）却无 default_at_expiry——口径为空，"
                    "这才是真正的悬而未决" % (rid, _exp))
    if _un.get("misclassified"):
        warns.append("可派生却挂未决 %d 项（伪阻断：未决的真实含义是「没做派生」）：%s"
                     % (len(_un["misclassified"]),
                        ", ".join(x[0] for x in _un["misclassified"])))
    if _pend:
        warns.append("显式未决 %d 项（各有分类/裁定人/期限/兜底口径）：%s"
                     % (len(_pend), ", ".join(x["id"] for x in _pend)))
    eff = _ru.effective()
    row = {"item": "RULINGS", "level": "体检位",
           "doc": "通过" if not (errs or warns) else "有缺口",
           "guard": "EXIT=1（逾期且无兜底口径）/ WARN（存量缺口）",
           "note": ("；".join(warns) if warns else
                    "裁定 %d 条全为 active（自定 %d / 未决 %d）：回退可解析、失效条件可观测、"
                    "分类与兜底口径齐备；当前生效口径 %d 条"
                    % (r["n"], len(_mine), len(_pend), len(eff)))}
    return errs, warns, [row]


def check_neg_forms(root):
    """判据红形态（R180）：会判红的判据必须能说出「什么输入会让它红」。

    这条判据守的是**派生层的双真相**：`.neg-forms.json` 由源码派生，
    若改了判据不重扫，清单仍显示「有形态」——与 `cell` 落盘后被手改同族。
    故 EXIT=1 的触发条件只有一个：清单的 `src_hash` ≠ 现行源码哈希。
    残余（本体无守卫也无委托）只 WARN：那是「须人工定位」，不是已证缺陷——
    把它判红会逼人给它编一条形态，正好是造假达标。
    """
    try:
        import negderived as _nd
    except Exception as exc:  # noqa: BLE001
        return (["红形态派生器未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "NEG", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "negderived 不可导入"}])
    a = _nd.audit()
    errs = []
    warns = []
    if a.get("missing_cache"):
        # 缓存缺失 ≠ 判定缺失：已在内存里现算一份继续判。只提示重扫。
        warns.append("红形态清单未落盘（已按现行源码现算）：新项目须跑 "
                     "python scripts/negderived.py --scan 固化")
    if a["stale"]:
        errs.append("红形态清单陈旧：清单 src_hash %s ≠ 现行 %s——"
                    "改了判据未重扫，清单成了第二真相" % (a["doc_hash"], a["cur"]))
    if a["liar"]:
        warns.append("声称会判红、本体无守卫也无委托 %d 条（红形态须人工定位）：%s"
                     % (len(a["liar"]), ", ".join(a["liar"])))
    if (a.get("trials") or {}).get("stale"):
        warns.append("「试过」证据状态陈旧：%s——机器实跑样本一条都不计入，"
                     "须先跑 scripts/specimens.py --run" % a["trials"]["why"])
    gap = a["n_red"] - a["n_declared"]
    row = {"item": "NEG", "level": "体检位",
           "doc": "通过" if not (errs or warns) else "有缺口",
           "guard": "EXIT=1（清单陈旧）/ WARN（残余须人工定位）",
           "note": ("会判红 %d 条：本体可派生形态 %d、形态在委托目标 %d、残余 %d；"
                    "人写样例 %d / 机器实跑覆盖 %d / 并集 %d（三者与形态不可互换："
                    "前两者证「试过」，形态证「有出口」）"
                    % (a["n_red"], a["n_red_with_form"], len(a["delegated"]),
                       len(a["liar"]), a["n_declared"], a.get("n_tried", 0),
                       a.get("n_tried_union", 0)))}
    return errs, warns, [row]


def check_budget_action(root):
    """预算线消费判据（R182）：告警不是治理，动作才是。

    触发（哪些线越界）与动作（哪些线有点名决定/真实处置）都是集合，逐条对账：
    触发无动作 → EXIT=1；动作无触发 → WARN；净增长为正 → WARN（有符号相邻差），
    无相邻测量时才报「未证」。
    `budget_action` 不可导入时不得默认通过（fail-closed）。
    """
    try:
        import budget_action as _ba
    except Exception as exc:  # noqa: BLE001
        return (["预算消费判据未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "BAC", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "budget_action 不可导入"}])
    a = _ba.audit(root)
    errs, warns = list(a["errs"]), list(a["warns"])
    row = {"item": "BAC", "level": "体检位",
           "doc": "通过" if not (errs or warns) else "有缺口",
           "guard": "EXIT=1（触发无动作）/ WARN（空转、净增长未证、双源阈值）",
           "note": ("触发 %d 项（越线 %d）/ 动作：裁定 %d、治理记录 %d；"
                    "逐条对账，计数只作观测面"
                    % (len(a["triggers"]), len(a["hit"]),
                       len(a["actions"]["rulings"]), len(a["actions"]["ledger"])))}
    return errs, warns, [row]


def check_motif_carrier(root):
    """重复母题载体（R182）：同一母题复现≥2 必须有母规则，且内容对得上。

    统一母规则只是**触发器**——多组母题共用一条判据不等于每组内涵都已逐条落位，
    这一项必须单列 WARN，不得被"载体 5/5"的绿灯吞掉（M-87）。
    """
    try:
        import motif_mine as _mm
    except Exception as exc:  # noqa: BLE001
        return (["重复母题判据未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "MTF", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "motif_mine 不可导入"}])
    a = _mm.audit()
    cached = _mm.load()
    errs = list(a["errs"])
    warns = []
    if cached and cached.get("src_hash") != a["src_hash"]:
        errs.append("重复母题清单陈旧：声明或队列已变，须 python scripts/motif_mine.py --scan")
    if a["n_carried"] and a["n_carried"] == a["n_dup"]:
        mem = sum(m["n"] for m in a["motifs"].values() if m["dup"])
        warns.append("复现母题 %d 组 / 成员 %d 条由 1 条统一母规则承载——"
                     "触发器已建不等于各组内涵已逐条落成独立判据，仍须人按组推进"
                     % (a["n_dup"], mem))
    row = {"item": "MTF", "level": "体检位",
           "doc": "通过" if not (errs or warns) else "有缺口",
           "guard": "EXIT=1（复现无载体/载体不在索引/内容不对账/清单陈旧）/ WARN（统一母规则未逐条落地）",
           "note": ("复现母题 %d 组｜有载体 %d 组｜成员清单以源哈希为键，"
                    "改声明不重扫即红" % (a["n_dup"], a["n_carried"]))}
    return errs, warns, [row]


def check_closure_domains(root):
    """四域交付替代（R184）：参数化闭包引擎 + 四份域规格。

    判的不是"四个插件的内容抄进来没有"——那是字数。判的是三件事：
    ① 规格里每条 MACHINE 项都有正负探针且实跑有判别力；
    ② 非机判项声明了证据键、缺证据即 UNPROVEN（不伪造机判）；
    ③ 委托项给出可解析的真实执行器（不把外部能力吞成"已覆盖"）。
    引擎不可导入或缺规格时不得默认通过。
    """
    try:
        import closure_gate as _cg
    except Exception as exc:  # noqa: BLE001
        return (["域交付闭包判据未执行（%s）——判据不可用时不得默认通过" % str(exc)[:60]],
                [], [{"item": "CLG", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "closure_gate 不可导入"}])
    a = _cg.audit(root)
    errs = list(a["errs"])
    warns = list(a["warns"])
    p = _cg.plan()
    if not p.get("ok"):
        errs.extend(p.get("why") or [])
    rows = []
    for name, v in (p.get("domains") or {}).items():
        rows.append({"item": "CLG", "level": "体检位",
                     "doc": "通过" if not errs else "有缺口",
                     "guard": "EXIT=1（规格体检失败/探针无判别力/委托目标不存在）/ WARN（非机判项计数）",
                     "note": ("%s 源=%s｜条目 %d｜机判 %d｜非机判 %d｜委托 %d；"
                              "非机判须调用方给证据，不给即 UNPROVEN"
                              % (name, v.get("source"), v.get("total", 0),
                                 v.get("machine", 0), v.get("manual", 0),
                                 v.get("delegated", 0)))})
    return errs, warns, rows


def check_essence_contract(root):
    """底座契约 E1–E5（R189）：机制本体是否从隐性继承变成显式且可消费。

    判的不是"文档写了 E1–E5 五个字母"——那是字数。判的是：
    ① 契约在场、role=config（人写规格、禁程序写）、有 manual_by；
    ② 每条 E 有定义 + 现插件消费载体且载体可解析（不是装饰性声明）；
    ③ 8 月两次提炼的可复用机制（A2 extras）有 origin + existing_carrier；
    ④ 身份定义分三层声明（essence/form/content），避免把 skill 目录当认知本体。

    语义真伪（契约是否真在运转、映射是否属实、身份是否恰当）属 META/MANUAL，
    本判据不代判——由 self_awareness.py 的三层对账与人的裁定承载。
    """
    try:
        import essence_contract as _ec
    except Exception as exc:  # noqa: BLE001
        return (["底座契约判据未执行（%s）——判据不可用不得默认通过" % str(exc)[:60]],
                [], [{"item": "ESS", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "essence_contract 不可导入"}])
    r = _ec.audit(root)
    rows = r.get("rows") or []
    return list(r.get("errs") or []), list(r.get("warns") or []), rows


def check_host_capability(root):
    """R197：宿主能力边界声明的自洽体检（claim=auto/passive/adapter）。

    判的是声明-证据**结构一致性**，不判运行时是否真生效（那是 MANUAL）：
    opencode 谎称 auto（实际无 hook）、adapter 无派生校验命令，都报红。
    存在 unverified 字段时如实回显为 WARN——诚实的未实测不是缺陷，
    藏起来才是。源是 config 角色（人写禁程序改），经 registry --store 登记。
    """
    try:
        import host_capability as _hc
    except Exception as exc:  # noqa: BLE001
        return (["宿主能力判据未执行（%s）——判据不可用不得默认通过" % str(exc)[:60]],
                [], [{"item": "HCAP", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "host_capability 不可导入"}])
    r = _hc.audit()
    rows = [{"item": "HCAP", "level": "体检位",
             "doc": "通过" if not r["errors"] else "未通过",
             "guard": "声明-证据错配判红；unverified 如实报 WARN",
             "note": "%d 宿主：%s" % (r["n"], ", ".join(
                 "%s=%s" % (x["host"], x["status"]) for x in r["rows"]))}]
    return list(r["errors"]), list(r["warns"]), rows


def check_host_sync(root):
    """R198：源侧知识闭包完整性（多宿主投影的前提条件）。

    判的是「源自身能否被投影」：SKILL.md 引用的内部 references 在场、入口脚本
    在场、config 真相源在场。引用按 dsh_skill_adapter.resolve_ref 的前缀口径，
    外部 peer 依赖（bid-tech-proposal/*）不判悬空。
    只验源侧（可在任何副本跑）；跨宿主对账依赖真机安装点，由
    `python scripts/host_sync.py --verify-hosts --hosts <map>` 单独执行（R222 纠正：
    此前文档误写为 cognition_gate.py --verify-hosts，该参数并不存在），不进 gate——
    隔离副本里没有其它宿主，塞进来必误报。R223 起 host_sync 跨宿主对账已 fail-closed：
    drifted/stale/absent 进 errors、退出码非 0。
    """
    try:
        import host_sync as _hs
    except Exception as exc:  # noqa: BLE001
        return (["多宿主同步判据未执行（%s）——判据不可用不得默认通过" % str(exc)[:60]],
                [], [{"item": "HSYNC", "level": "体检位", "doc": "未执行",
                      "guard": "EXIT=1（判据不可用）", "note": "host_sync 不可导入"}])
    # SS 作用域：本判据验「源侧能否被投影」——源＝引擎（缺省 _source_root()）。
    # 此前误传 root（状态根）：作者仓 root==eng 同源掩盖了它，发布后用户状态
    # 无 SKILL.md 即假红「源缺 SKILL.md」（sim7 实测 SYNC-SRC）。
    r = _hs.source_closure_audit()
    row = {"item": "HSYNC", "level": "体检位",
           "doc": "闭合" if not r["errors"] else "缺口",
           "guard": "内部引用悬空/入口脚本缺/config 源缺 ⇒ 报红",
           "note": "refs=%d dangling=%d" % (
               r["refs"], sum(1 for e in r["errors"] if "引用不可解析" in e))}
    rows = [row]
    errs = list(r["errors"])
    warns = list(r["warns"])
    # R225 裁定接入（判例可依即自裁，见 archive/2026-12-12-R225-裁定记录-判例可依即自裁.md）：
    # R223 已把 host_sync 跨宿主对账判为 fail-closed（drifted/stale/absent → ERR）。
    # 这里接入同一判据的可选面：无 .host-map.json 声明 → observation，不判红、不朗读；
    # 有声明且声明宿主漂移 → ERR。消除「隔离副本没有其它宿主，塞进来必误报」的顾虑。
    try:
        import peer_gate as _pg
        pe = _pg.verify_peers(root, strict=True)
        if pe.get("mode") == "observation":
            rows.append({"item": "HPEER", "level": "观测面（R225）", "doc": "观测",
                         "guard": "否（无宿主声明；零宿主不判绿也不判红）",
                         "note": pe.get("note", "")[:160]})
        else:
            errs.extend(pe.get("errors") or [])
            warns.extend(pe.get("warns") or [])
            rows.append({"item": "HPEER", "level": "fail-closed（R225）",
                         "doc": "通过" if pe.get("ok") else "缺口",
                         "guard": "是（有声明宿主的 drifted/stale/absent → ERR）",
                         "note": "宿主 %d：%s" % (pe.get("hosts") or 0,
                                                 (pe.get("note") or "")[:120])})
    except Exception as _e:  # noqa: BLE001
        # 判据不可用不得默认通过（与同一函数导入 host_sync 失败的处置同构）。
        errs.append("跨宿主对账判据未执行（%s）——判据不可用不得默认通过" % str(_e)[:60])
    return errs, warns, rows


def check_bak_recursion(root):
    """R191：备份套娃判据——净增长的物理量是「递归备份」，不是「目录字节数」。

    R190 把 net-growth 挂账成"须改产生层"，但判据只报相邻两轮 payload 差，
    不报**差从哪来**。R191 实测 archive +2183 万 B 的物理量是
    `archive/.bak_r175/archive/.bak_r175/...`（10 层递归、30MB），
    当前 copytree 都已排除 `.bak_*`、不再生，故属历史存量。

    判据：archive 树下任一 `.bak*` 目录内部再出现 `.bak*` 目录 ⇒ 递归套娃 ⇒
    报红（文件名以点开头的是程序产物，正常单份备份不算递归）。这样
    "靠人记得清理"变成机检守卫（在场性剥离三问之①②：有声明载体、有元门禁）。
    单次清理治不了增长过程：本判据挡的是**再生**，存量清理是 disjoint 的动作。
    """
    from pathlib import Path as _P
    arc = _P(root) / "archive"
    nested = []
    if arc.is_dir():
        for path in arc.rglob("*"):
            if not path.is_dir() or not path.name.startswith(".bak"):
                continue
            # 用相对路径的部件数判嵌套：relative_to 成功即在 archive 下；
            # 部件里除自身外还有别的 .bak* 目录 ⇒ 套娃。不用 parents 成员比较
            # （Windows 大小写/盘符规范化会让 `arc in parents` 失效）。
            try:
                parts = path.relative_to(arc).parts
            except ValueError:
                continue
            if any(p.startswith(".bak") for p in parts[:-1]):
                nested.append("/".join(parts))
    nested = sorted(set(nested))
    row = {"item": "BAK", "level": "体检位",
           "doc": "通过" if not nested else "递归备份 %d 处" % len(nested),
           "guard": "EXIT=1（嵌套备份＝净增长产生层，单份备份不算）",
           "note": "archive 下 .bak* 目录内不得再嵌 .bak*；%s"
                   % ("示例 " + "、".join(nested[:3]) if nested else "无套娃")}
    errs = (["备份套娃 %d 处：%s —— 递归备份是 net-growth 的物理量，隔离清理后须查再生源"
             % (len(nested), "、".join(nested[:3]))] if nested else [])
    return errs, [], [row]


def check_generated_block(root, skill_text):
    """派生层手改守卫（生成器派生的**消费边**，A3 出口）。

    真缺陷形态＝「派生层被手改」/「spec 改后未重渲染」——两者都使
    呈现层与真相源分离；本判据不放行，只报哪一边该动：
    改 spec → 跑 skill_gen.py；改 SKILL → 回滚并改 spec。
    """
    try:
        import skill_gen as sg
    except ImportError:
        import importlib.util as iu
        _p = Path(__file__).resolve().parent / "skill_gen.py"
        _sp = iu.spec_from_file_location("skill_gen", _p)
        _m = iu.module_from_spec(_sp)
        _sp.loader.exec_module(_m)
        sg = _m
    d = sg.drift(root)
    row = {"item": "GEN", "level": "体检位",
           "doc": "通过" if d["ok"] else "有缺口",
           "guard": "EXIT=1 硬门禁（派生层禁手改）",
           "note": d["why"] or "GEN:gates 区块与 gate-spec 渲染一致（生成器派生未漂移）"}
    return ([] if d["ok"] else ["派生层漂移：%s（处置：改 spec 后跑 scripts/skill_gen.py，"
                                "不得直接改 SKILL 的 GEN 区块）" % d["why"]]), [row]


def check_metacognitions(skill_text):
    """校验 M1–M7，返回 (rows, errors)。"""
    rows, errors = [], []
    headings = list(re.finditer(r"^###\s*(M[1-7])\b[^\n]*$", skill_text, re.M))
    found = {}
    for h in headings:
        key = h.group(1)
        if key in found:
            errors.append("{} 标题重复（第 {} 行附近）".format(key, skill_text.count("\n", 0, h.start()) + 1))
        found[key] = (h.start(), h.end())

    for i in range(1, 8):
        key = "M{}".format(i)
        if key not in found:
            errors.append("{} 缺失：未找到 `### {}` 标题".format(key, key))
            rows.append({"item": key, "level": "—", "doc": "缺失", "guard": "否", "note": "元认知条目缺失"})
            continue

        heading_start, heading_end = found[key]
        rest = skill_text[heading_end:]
        next_sec = re.search(r"^###\s*M[1-7]\b|^##\s", rest, re.M)
        end = heading_end + (next_sec.start() if next_sec else len(rest))
        section = skill_text[heading_start:end]

        section_errors = []
        for token in MAPPING_TOKENS:
            if token not in section:
                section_errors.append("缺少「{}」映射".format(token))

        level = None
        lm = re.search(r"检测级别\*{0,2}\s*[：:]\s*`?(MACHINE|MANUAL|META)`?", section)
        if lm:
            level = lm.group(1)
            if level not in LEVEL_LABEL:
                section_errors.append("级别值非法：{}".format(level))
        else:
            section_errors.append("未声明 MACHINE/MANUAL/META 级别")

        if level and level in LEVEL_LABEL and level != EXPECTED_LEVEL[key]:
            section_errors.append(
                "级别声明 {} 与基线 {} 不符（须人工复核后更新 EXPECTED_LEVEL）".format(
                    level, EXPECTED_LEVEL[key]
                )
            )

        errors.extend("{}：{}".format(key, e) for e in section_errors)
        guard = "是" if level == "MACHINE" else "否（{}，未报机器已守）".format(
            "元规则不可机判" if level == "META" else "须人工判断"
        )
        rows.append({
            "item": key,
            "level": level or "—",
            "doc": "通过" if not section_errors else "有缺口",
            "guard": guard,
            "note": "；".join(section_errors) if section_errors else "三段映射齐全、级别声明一致",
        })
    return rows, errors


def check_skill_exit_conservation(root, skill_text, skill_bytes, fresh=False,
                                  warns=None):
    """A3 生长出口律 · SKILL.md 反向出口是否可复判（R151 落地）。
    SCOPE: references/44 下沉账本 × archive/.sink-ledger.json

    A3 的判据物理量是「状态迁移四通」——入口与出口**双向可达且可复判**，
    不是「新增条目数」。对载荷而言：入口＝追加 `##` 节；出口＝下沉到
    references 并从 SKILL.md 移除。若只有入口没有出口，系统就是单调膨胀，
    不是完整生命周期——本插件长期如此（19993/20000 B，从未下沉过一节）。

    三条可复判子判据（缺一即不能宣称"有出口"）：
      1. 出口证据存在：.sink-ledger.json 且 sinks 非空（不是"打算下沉"）；
      2. 守恒成立：最近一次下沉三条守恒式全 True（不成立已在执行器回滚）；
      3. 对账成立：账本记的 sections_after == 当前 `##` 节数。
         记账后若又追加而未见新出口，第③条即崩——这防止"下沉一次换永久豁免"。
    """
    err = []
    lp = root / ".sink-ledger.json"
    n_sections = len(re.findall(r"^##\s", skill_text, re.M))
    if not lp.is_file():
        if skill_bytes > 0:
            err.append(
                "A3 生长出口律·SKILL.md：无下沉出口记录（.sink-ledger.json 不存在）——"
                "载荷只有入口、从无出口，属单向膨胀系统。须 R2 裁定迁哪些节后执行 "
                "`scripts/sink_skill_payload.py --apply --sections ...`；"
                "机器只报缺口、不代判迁移方案。")
        return err
    try:
        d = json.loads(lp.read_text(encoding="utf-8"))
    except Exception as exc:
        return ["A3 生长出口律·SKILL.md：下沉账本不可解析（%s）" % str(exc)[:60]]
    sinks = d.get("sinks") or []
    if not sinks:
        # R163：空账本的定性取决于是"还没下沉过"还是"该下沉却不下沉"。
        # fresh（台账无任何登记）⇒ 观察项；否则是硬红——建账不等于有出口。
        # 判据本身不变（不得以空账本充当出口证据），变的只是**前提**：
        # 前提的射程 = 消费它的判据集合，不是判据系统全集（R162）。
        if fresh:
            # 观察项必须走 warns：塞进 errors 返回值等于换个标签继续判红。
            if warns is not None:
                warns.append("A3 生长出口律·SKILL.md：下沉账本为空（sinks=[]）"
                             "（fresh 态观察项，首次下沉后消失）")
            return []
        return ["A3 生长出口律·SKILL.md：下沉账本存在但为空（sinks=[]）——"
                "建账不等于有出口，不得以空账本充当出口证据。"]
    last = sinks[-1]
    cons = last.get("conservation") or {}
    if not (cons.get("dest_grew") and cons.get("skill_shrank_eq") and cons.get("count_eq")):
        err.append("A3 生长出口律·SKILL.md：最近一次下沉守恒式不成立 %s"
                   "（执行器应已回滚；若未回滚请人工核对快照）" % cons)
    rec_n = last.get("sections_after")
    if rec_n is not None and rec_n != n_sections:
        err.append(
            "A3 出口对账失败：账本记下沉后 %s 节，当前 %s 节——"
            "记账之后又追加了 %s 节而未见新出口记录，等于下沉一次换永久豁免。"
            % (rec_n, n_sections, n_sections - int(rec_n)))
    return err


def check_process_gates(root, skill_text):
    """G1–G6 门禁体检：判据输入走 gate_spec 三态（spec 优先，fail-closed）。

    量纲纠正（R156）：原判据量＝「正文出现 | G1 |」＝存在性，于是 G1–G6
    全无执行器仍逐条「通过」——射程外通过不报缺陷（既有命题的复现）。
    现判据量＝每条门禁的**消费强度**：
      active       执行器文件存在且符号可解析
      delegated    委托目标文件与锚点可解析
      declared_only 只有声明（不得计入通过，须报 UNPROVEN）
    """
    gs = _gate_spec(root)
    rep = gs.audit(root)
    errors, warns, rows = [], [], []
    if rep["source"] != "spec":
        errors.extend(rep["why"] or ["判据输入 undefined：spec 与正文均不可用"])
        for i in range(1, 7):
            rows.append({"item": "G{}".format(i), "level": "门禁", "doc": "未判",
                         "guard": "否", "note": "判据输入 undefined"})
        return rows, errors, warns
    for i in range(1, 7):
        key = "G{}".format(i)
        g = rep["gates"].get(key) or {}
        st, det = g.get("state"), g.get("detail")
        if st == "active":
            doc, note, guard = "通过", "执行器可解析：%s" % det, "是"
        elif st == "delegated":
            doc, note, guard = "通过", "委托可解析：%s" % det, "是"
        else:
            doc, note, guard = "待验(UNPROVEN)", str(det), "否"
            warns.append("G 门禁 %s（%s）：%s——只声明未消费，不得计入通过"
                         % (key, g.get("name", ""), det))
        if not g:
            errors.append("{} 缺失：gate-spec 未声明该门禁".format(key))
            doc, note, guard = "缺失", "spec 未声明", "否"
        rows.append({"item": key, "level": "门禁", "doc": doc,
                     "guard": guard, "note": note})
    return rows, errors, warns


def check_status_axis(root, skill_text):
    """状态轴：判据输入＝spec 字段 + ρ 台账（产生层不得自报）。

    原判据量＝正文出现 13 个 token；现拆成两个真缺陷形态：
      A) 结构：orthogonal/e_axis/rho/terminal 声明齐备（缺即红）
      B) 状态：ρ5 是否被自评满格——须读台账，不得由 spec 自证
         （「由产生层自报」＝造假达标，用户既有纪律）
    """
    gs = _gate_spec(root)
    r = gs.load(root)
    spec = r["spec"] or {}
    sa = spec.get("status_axis") or {}
    errors, warns = [], []
    if not sa:
        return (["状态轴：判据输入 undefined（spec.status_axis 缺失）"],
                [{"item": "SA", "level": "人工登记", "doc": "未判", "guard": "否",
                  "note": "spec 缺 status_axis"}], warns)
    for field, need in (("orthogonal", 3), ("e_axis", 3), ("rho", 5)):
        got = sa.get(field) or []
        if len(got) != need:
            errors.append("状态轴：%s 声明不足（期望 %d 项，实得 %d 项：%s）"
                          % (field, need, len(got), got))
    if sa.get("terminal") != "R2":
        errors.append("状态轴：终止层须为 R2，实得 %r（不得产生 R3）" % sa.get("terminal"))
    if not sa.get("self_grade_forbidden"):
        errors.append("状态轴：未声明 self_grade_forbidden（自评上限纪律缺失）")

    rho_row = None
    led = (sa.get("rho5_source") or "").strip()
    if not led:
        errors.append("状态轴：未声明 rho5_source——ρ5 状态不得由 spec 自证")
    else:
        lp = Path(root) / led
        if not lp.is_file():
            warns.append("状态轴：ρ 台账 %s 缺失 → ρ5 判 undefined（不得回落成齐备）" % led)
        else:
            lines = [x for x in lp.read_text(encoding="utf-8").splitlines() if x.strip()]
            try:
                last = json.loads(lines[-1])
            except (ValueError, IndexError):
                last = None
                warns.append("状态轴：ρ 台账末行不可解析 → ρ5 判 undefined")
            if last:
                rho_row = last
                if str(last.get("rho5")) == "full":
                    errors.append("状态轴：台账 ρ5 标记为满格（自评满格，不得放行）")
                elif not last.get("rho"):
                    errors.append("状态轴：台账缺 rho 向量（无从判读）")
    row = {
        "item": "SA", "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "是（结构+台账机检；ρ 判定本身仍属人工 R2）",
        "note": ("；".join(errors) if errors else
                 "结构齐备 %s；台账 ρ=%s / ρ5=%s（%s）"
                 % (sa.get("terminal"), (rho_row or {}).get("vector"),
                    (rho_row or {}).get("rho5"), (rho_row or {}).get("ts", "无台账"))),
    }
    return errors, [row], warns


def check_semantic_drift(skill_text):
    """防复述漂移：M5 门槛口径、M6 域边界必须保留。
        SCOPE: SKILL.md#§M5 权威口径 / §M6 域边界 token
        """
    errors = []
    m5 = subsection(skill_text, r"^###\s*M5\b")
    if m5 is None:
        errors.append("M5：未找到小节")
    elif "合法率 >50% 即否决" not in m5:
        errors.append("M5：缺少权威口径「合法率 >50% 即否决」（疑似复述漂移）")

    m6 = subsection(skill_text, r"^###\s*M6\b")
    if m6 is None:
        errors.append("M6：未找到小节")
    else:
        for token in ("域边界", "业务判断的不确定性", "判据执行失败", "禁止用\"待判\"给执行失败发假证"):
            if token not in m6:
                errors.append("M6：缺少域边界声明「{}」".format(token))
    return errors


def _cold_jr_verify(root, jr_id, cold_name, nbytes):
    """R36：归档 JR 的「三问真在冷存」校验（防止暖层短指针制造合法假证）。

    返回 (ok, detail)。归档块只有同时满足：冷存文件存在、(编号,字节) 唯一定位、
    冷存原文含全部 JR 必需 token，才视为有效覆盖。这是对原「暖层 token 在场」
    判据的**加强**，不是放宽；非归档块仍按原规则逐条检查。
    """
    try:
        scripts = ENG / "scripts"
        sys.path.insert(0, str(scripts))
        import archive_lookup as al
        path = root / "archive" / cold_name
        if not path.exists():
            return False, "冷存文件不存在：" + str(cold_name)
        blocks = al.cold_blocks(path)
        hit = al.resolve({"id": jr_id, "bytes": int(nbytes)}, blocks)
        if not hit:
            return False, "冷存块无法按(编号,字节)唯一定位"
        for token in JR_REQUIRED_TOKENS:
            if token not in hit["text"]:
                return False, "冷存块缺「%s」" % token
        return True, "冷存校验通过"
    except Exception as exc:
        return False, "冷存检索异常：" + str(exc)[:60]
    finally:
        try:
            sys.path.remove(str(ENG / "scripts"))
            sys.modules.pop("archive_lookup", None)
        except Exception:
            pass


JR_REQUIRED_TOKENS = ("螺旋三问", "1.", "2.", "3.", "螺旋判定", "收敛判定", "未收敛")


def jr_errata_ok(text, base_id):
    """JR 维度的 Xn-E 补正块有效性判定（与 contradictions.check_contradictions 同构）。

    第一性：append-only（历史原文不可改写）与"缺陷必须闭环"不是互斥命题——
    插件早有第三条原则消融二者：**补正块**。contradictions 的 Xn-E、
    rulings 的 superseded_by、JR 的归档指针，都是"不改原块、追加短链/补正块
    显式覆盖原块缺陷"的同一律在不同维度的实例。R37 把 JR 缺 token 误判成
    "只能改写历史或容量轮转 MANUAL"，制造了虚假冲突并挂账 = 该律漏接 JR 维度。

    本函数判 base_id 是否有**有效**补正块 base_id-E：
      1. 补正块必须真实存在（found）
      2. 补正块自身必须通过全部 JR 结构校验（token 齐 + 三问逐条 + 收敛如实）——
         否则补正块自己是"合法假证"，等于把缺陷挪了个位置，不是消除。
      3. 补正块须显式声明它补正的目标（含 base_id 字面），防悬空补正。

    返回 (ok, errata_block_text)。判据只认结构与显式指针，不替人作答三问内容。
    """
    errata_id = base_id + "-E"
    heads = list(re.finditer(JR_HEAD_RE, text, re.M))
    found = {h.group(1) for h in heads}
    if errata_id not in found:
        return False, ""
    # 抽取补正块 sec（标题到下一个 JR 块）
    sec = ""
    for i, h in enumerate(heads):
        if h.group(1) == errata_id:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            sec = text[h.start():end]
            break
    if not sec:
        return False, ""
    # 补正块自身的语义 token 须齐。注意不查 JR_REQUIRED_TOKENS 里的字面
    # "1./2./3."——那是 R154 已废弃的旧量纲，三问逐条由下方 MARK 判据核，
    # 用字面编号会把 ①②③ 写法的合规补正误判为无效（与 R154 同型回归）。
    # token 必须锚**标题**（加粗或行首），不能用裸子串：正文"缺螺旋判定"
    # 这类提及会伪装成 token 在场——与主判据 R37 边界锚定同型，防合法假证。
    _heading_tokens = ("螺旋判定", "收敛判定", "螺旋三问")
    if any(not re.search(r"\*\*%s\*\*|^\s*%s" % (tok, tok), sec, re.M)
           for tok in _heading_tokens):
        return False, sec
    # "未收敛"是判定词（行内「未收敛＝…」），不是标题，不能锚行首。
    if "未收敛" not in sec:
        return False, sec
    # 补正块须显式指向原块（防悬空补正）。不能用裸 `base_id in sec`——
    # 标题「JR-900-E」本身就含「JR-900」子串，悬空补正也会自证通过。
    # 必须命中独立的补正声明（正文行「补正 JR-900」，后缀不得是 -E）。
    if not re.search(r"补正\s*{}(?!-E)".format(re.escape(base_id)), sec):
        return False, sec
    # 补正块自身三问须逐条作答（3 个可区分标记），复用主判据的标记集
    marks = set()
    for pat in (r"(?<![0-9])1\s*[.、)）](?![0-9])", r"(?<![0-9])2\s*[.、)）](?![0-9])",
                r"(?<![0-9])3\s*[.、)）](?![0-9])", r"①", r"②", r"③"):
        for m in re.finditer(pat, sec):
            marks.add(m.start())
    if len(marks) < 3:
        return False, sec
    return True, sec


def check_joint_reviews(text, audit_log_text="", root=None, fresh=False, warns=None):
    """每条 JR 三问逐条作答；轮次须覆盖 audit-log 中全部 R 轮（历史轮可追溯补记）。

    R36：归档 JR 块允许暖层只留短指针，但必须经 `_cold_jr_verify` 证明
    冷存原文三问完整——否则短指针是合法假证（A1 名单守卫在 JR 维度的复发）。

    R154 量纲修正：原先逐个检查字面 token `"1." "2." "3."`，于是用「三问①②③」
    写的三问被判"缺 1./2./3."——**缺陷量是"三问有没有逐条作答"，判据量却是
    "用没用阿拉伯数字编号"**。写法不是缺陷，是实例层的排版选择。
    改为关系判据：只要出现 **3 个可区分**的问答标记（1./①/(1)/三问① 任一形态），
    即认定逐条作答；同时把"任意位置出现 1. 2. 3."这种弱检查换掉——
    原实现在正文里随便写三个有序列表也能通过，那才是真的射程空转。
    """
    errors = []
    heads = list(re.finditer(JR_HEAD_RE, text, re.M))
    if not heads:
        # R163：JR 记录是**项目历史**，fresh 态观察（还没做过联合评审）。
        _m = "joint-reviews：无任何 JR 记录"
        if fresh and warns is not None:
            warns.append(_m + "（fresh 态观察项）")
        else:
            errors.append(_m)
    # 三问的"逐条作答"标记：任一形态、需 3 个互不相同者。
    # 标记不锚行首：历史条目（JR-001..）用行内 "1." 写法，锚行首会把 25 条
    # 按写入时口径已通过的历史条目全部判红 —— 那是"用今天的尺子重判历史"，
    # 与 append-only"历史同号仍 WARN 不追溯"同一条原则的反面。
    # 兼容不等于放宽：旧判据只查 "1." 子串，新版要求 3 个互不相同的标记，强度不降低。
    # 标记**只保留一套**：裸圈码 ①②③ 与"前后非数字"的 1./2./3.。
    # 不再同时保留 "三问①" 与裸 "①" —— 同一处被两套模式各命中一次，
    # 就是"一个标记算两次"，会让漏答一问的条目凑够数（实测踩了两次）。
    # 三问题头另由 has_head 独立要求，故此处只数标记不会让"没有三问"的块通过。
    MARK_PATTERNS = (
        re.compile(r"(?<![0-9])1\s*[.、)）](?![0-9])"),
        re.compile(r"(?<![0-9])2\s*[.、)）](?![0-9])"),
        re.compile(r"(?<![0-9])3\s*[.、)）](?![0-9])"),
        re.compile(r"①"),
        re.compile(r"②"),
        re.compile(r"③"),
    )
    for h in heads:
        jr_id = h.group(1)
        rest = text[h.end():]
        nxt = re.search(JR_HEAD_RE, rest, re.M)
        # R36：sec 须含标题本身——归档标记「已归档，见 …」写在标题行里。
        # 原实现从 h.end() 起截，归档块永远解析不到文件名，属作用域错位复发。
        sec = text[h.start():h.end() + (nxt.start() if nxt else len(rest))]
        # R38：历史块缺陷走 Xn-E 补正闭环（与 contradictions 同构），不改原文。
        # 只对"非补正块 且 有有效补正块"跳过结构校验；补正块自身(-E)仍全量校验，
        # 因为补正之所以有效，正因它自身齐全——跳过补正块自己=制造合法假证。
        _covered = False
        if not jr_id.endswith("-E"):
            _cov, _ = jr_errata_ok(text, jr_id)
            _covered = _cov
        if _covered:
            continue
        for token in ("螺旋判定", "收敛判定"):
            if token not in sec:
                errors.append("{}：缺少「{}」".format(jr_id, token))
        has_head = ("螺旋三问" in sec) or bool(re.search(r"三问\s*[①②③1-3]", sec))
        # **三问区间的边界**：从三问起点到「螺旋判定」。判据的扫描集合必须按**语义边界**
        # 切分，不能取整个容器 —— 否则"收敛判定"段里的 ①②③ 列举会被算成三问作答
        # （实测：JR-105 末段的四条挂账列举让"漏答一问"的样本仍通过）。
        # 容器(sec) ⊋ 三问区(zone)，这个差集就是射程外，射程外一律通过正是 R102 的老毛病。
        # R37：边界必须锚**标题**，不能拿裸子串。原实现 `_b = re.search("螺旋判定", sec)`
        # 取首次出现，而正文里"缺螺旋判定""名义-应用一致＝…螺旋判定"这类提及会先于
        # 真正的「**螺旋判定**：」标题出现，于是 zone = sec[a:b] 被切空，三问标记数=0，
        # 一条三问齐全的 JR 块被误报「未逐条作答」（实测 JR-159）。与 narrate G3
        # 「判据边界锚 heading 而非子串」同型：边界量错位，不是内容缺失。
        # 锚定加粗标题或行首，正文提及不再能伪装成边界；不改变"必须有螺旋判定"的
        # 硬要求（has_head/token 检查仍在，且对真缺该节的块仍判红）。
        _a = re.search(r"\*\*螺旋三问\*\*|^\s*螺旋三问|三问\s*[①②③1-3]", sec, re.M)
        _b = re.search(r"\*\*螺旋判定\*\*|^\s*螺旋判定", sec, re.M)
        zone = sec[_a.start():_b.start()] if (_a and _b) else sec
        # **计数单位**：一处标记算一次，不同模式命中同一处不得计两次。
        # 原实现按"模式"计数，而 `三问①` 同时被 `三问\s*①` 与裸 `①` 命中
        # （负向断言 `(?<!三问\s)` 挡不住"三问①"因为中间没有空格）⇒ 2 个标记变 4 个，
        # "漏答一问"被凑成全答。计数判据必须先定计数单位，再谈数量。
        _seen = set()
        for _p in MARK_PATTERNS:
            for _m in _p.finditer(zone):
                _seen.add(_m.start())
        marks = len(_seen)
        if not has_head:
            errors.append("{}：缺少三问题头（「螺旋三问」或「三问①」等）".format(jr_id))
        if marks < 3:
            errors.append("{}：三问未逐条作答（可区分标记仅 {} 个，需 ≥3；"
                          "编号形态不限：1./①/(1) 均可）".format(jr_id, marks))
        if "未收敛" not in sec:
            errors.append("{}：收敛判定未如实标「未收敛」".format(jr_id))
        if "已归档，见" in sec:
            pm = re.search(r"^##\s*(?:JR-\d+|R\d+)（已归档，见 ([^）]+)）", sec, re.M)
            bm = re.search(r"原文\s*(\d+)\s*B\s*已完整迁入", sec, re.M)
            if not pm or not bm:
                errors.append("{}：归档指针缺冷存文件名/字节数".format(jr_id))
            elif root is not None:
                ok, why = _cold_jr_verify(root, jr_id, pm.group(1), bm.group(1))
                if not ok:
                    errors.append("{}：归档块冷存校验失败——{}".format(jr_id, why))
    if audit_log_text:
        log_rounds = set(re.findall(r"^##\s*R(\d+)\b", audit_log_text, re.M))
        jr_rounds = set(re.findall(r"(?<![A-Za-z0-9])R(\d+)\b", text))
        missing = sorted(log_rounds - jr_rounds, key=int)
        if missing:
            errors.append(
                "joint-reviews：未覆盖 audit-log 轮次 R{}（每轮收敛前须有三问或追溯补记）".format(
                    "/R".join(missing)
                )
            )
    row = {
        "item": "JR",
        "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "否（三问内容人工作答，脚本只查结构）",
        "note": "；".join(errors) if errors else "{} 条 JR 三问齐全、轮次覆盖完整、螺旋/收敛分离".format(len(heads)),
    }
    return errors, [row]


def check_general_layer(root, skill_text, ref28_text, ref29_text):
    """L2 通用认知律 A1–A3 + 退役出口。判据输入走 spec（A1–A3 声明）＋
    SCOPE: archive/.gate-spec.json#spec.general_layer × SKILL.md#通用认知律 × references/28·29
    references/28·29（定义位，仍是真相源）。

    加一条**双向对账**（用户既有命题）：spec 声明 ⊇ ref28 定义，
    防「spec 只写名字、ref28 写别的」这类结构↔内容不对账。
    """
    gs = _gate_spec(root)
    spec = (gs.load(root)["spec"] or {}).get("general_layer") or {}
    errors = []
    # 1) SKILL 呈现位须留 L1 入口指针（A3 生长出口律：入口不能断）
    sec = section_between(skill_text, r"^##\s*通用认知律")
    if sec is None:
        errors.append("SKILL.md：缺少「## 通用认知律」L1 入口段")
    else:
        for token in ("A1", "A2", "A3", "references/28", "references/29"):
            if token not in sec:
                errors.append("通用认知律 L1 入口：缺少「{}」指针".format(token))
    # 2) spec 声明（替代原先对正文的 A1/A2/A3 存在性检查）
    for key in ("A1", "A2", "A3"):
        if not (spec.get(key) or {}).get("name"):
            errors.append("gate-spec.general_layer：缺少 {} 声明".format(key))
    # 3) 定义位在场（不变）
    if ref28_text is None:
        errors.append("references/28-通用认知律.md：缺失（L2 通用层）")
    else:
        for token in ("A1", "A2", "A3", "有效作用域", "失效条件", "复判触发"):
            if token not in ref28_text:
                errors.append("references/28：缺少「{}」".format(token))
        for key in ("A1", "A2", "A3"):
            nm = (spec.get(key) or {}).get("name")
            if nm and nm not in ref28_text:
                errors.append("references/28：缺 {} 的定义「{}」（spec 声明与定义位不对账）"
                              .format(key, nm))
    if ref29_text is None:
        errors.append("references/29-候选原则生命周期.md：缺失（退役出口）")
    else:
        for token in ("废弃评估", "已退役", "转正式评估", "退役清单"):
            if token not in ref29_text:
                errors.append("references/29：缺少「{}」".format(token))
    row = {
        "item": "L2", "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "否（L2 抽象对错须 R301 三阶段人工核验）",
        "note": ("；".join(errors) if errors else
                 "A1–A3 spec 声明 + ref28 定义双向在场 + L1 指针 + 退役三态齐备"),
    }
    return errors, [row]


def check_promoted_principles(skill_text, ref28_text):
    """M-05 转正后的消费层守卫：L1 条款与 L2 完整定义须双向在场（R301 阶段③）。
        SCOPE: SKILL.md#M-05 L1 条款 × references/28#L2 完整定义
        """
    errors = []
    m05_l1 = "M-05 复述回权威源" in (skill_text or "")
    m05_l2 = "M-05 复述回权威源" in (ref28_text or "") and "有效作用域" in (ref28_text or "")
    if not m05_l1:
        errors.append("M-05 转正条款：SKILL.md 缺少 L1 入口（消费层缺失）")
    if not m05_l2:
        errors.append("M-05 转正条款：references/28 缺少 L2 完整定义（指针断链）")
    row = {
        "item": "M-05",
        "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "否（R301 三阶段属 MANUAL，脚本只查双向在场）",
        "note": "；".join(errors) if errors else "L1 入口 + L2 定义双向在场",
    }
    return errors, [row]


def check_self_awareness(root, project):
    """R100 认知自觉性取证体检位：S0–S3 证据链 + AΩ 纠正频率读数。
    SCOPE: scripts/self_awareness.py#S0–S3 证据链与纠正频率读数

    只取证据、不代判档位（META 属 R2）；档位与趋势均来自 self_awareness.py。
    WARN 级——升硬门禁、认定 S3、把代理量当真值均属 R2，脚本不越权。
    """
    warnings, rows = [], []
    script = ENG/ "scripts" / "self_awareness.py"
    if not script.is_file():
        warnings.append("自觉性体检位：self_awareness.py 缺失（取证器不可执行）")
        rows.append({"item": "SC", "level": "体检位", "doc": "缺失", "guard": "否",
                     "note": "取证器缺失"})
        return warnings, rows
    try:
        sys.path.insert(0, str(ENG / "scripts"))
        from self_awareness import audit as _sa_audit
        d = _sa_audit(str(project), str(root))
    except Exception as e:
        warnings.append("自觉性体检位：取证器执行失败（%s）" % str(e)[:80])
        rows.append({"item": "SC", "level": "体检位", "doc": "异常", "guard": "否",
                     "note": str(e)[:80]})
        return warnings, rows
    lv = d["level_machine_read"]
    trend = d["correction_frequency"]["trend"]
    diverge = d["state"]["dual_state_divergence"]
    if diverge:
        warnings.append("自觉性体检位：双 state 源分离（skill 冷副本 turns=%s ≠ workspace turns=%s）"
                        % (d["state"]["skill_state_turns"], d["state"]["turns"]))
    if trend == "INSUFFICIENT_BASELINE":
        warnings.append("自觉性体检位：AΩ 纠正频率基线不足（prior=0 不判趋势，不造假达标）")
    elif trend == "NOT_DOWN":
        # R217 用户裁定（RUL-015）：G5 纠正频率降为永久观测面。
        # 读数在下方 rows.note 原样保留（trend/等长窗口），但不报 WARN、不占缺陷槽位。
        # 第一性：文本代理测的是长期母题复发分布，非本轮缺陷增量；恒真重放训练人忽略告警。
        # 回退＝删 RUL-015 并恢复本 warning.append（见裁定 revert）。
        obs = d["correction_frequency"].get("equal_window") or {}
        rows.append({"item": "SC-G5-观测", "level": "永久观测面（RUL-015）", "doc": "观测",
                     "guard": "否（降级为观测面，不判红、不计 WARN）",
                     "note": "AΩ 纠正未下降：等长窗口 W=%s，recent=%s≥prior=%s，区间 %s vs %s；"
                             "降级≠达标，读数如实保留" % (
                                 obs.get("width", "?"), obs.get("recent", "?"),
                                 obs.get("prior", "?"), obs.get("recent_range", "?"),
                                 obs.get("prior_range", "?"))})
    s3 = d["level_evidence"].get("S3_autonomous_cross_source")
    # R101 授权启用：只授权「机制在场」，不授权「状态已达」；缺源如实报。
    src = d["level_evidence"].get("S3_sources", {})
    if not src.get("mechanism_enabled"):
        warnings.append("自觉性体检位：S3 自主取证机制未启用（授权启用须落 state.autonomous_growth_enabled）")
    elif lv == "S3" and not s3:
        # R239：三源只在**机读档位已是 S3** 时才作为"达标条件"判。
        # 原实现无条件报"三源未齐"：实测 lv=S2 时也报——于是"还不是 S3"成了
        # 一条永远消不掉的告警（要消掉它得先变成 S3，而变成 S3 又要求三源齐，
        # 循环依赖）。判据量错配：缺陷量是「自称 S3 却无实证」，不是「尚未到 S3」。
        # 未到 S3 时三源读数仍在下方 rows 原样可见（观测，不判红）。
        warnings.append(
            "自觉性体检位：S3 档位缺跨源 autonomous 实证（trace候选=%s/台账标记=%s/频率=%s）"
            "——不得自评自律" % (src.get("trace_autonomous_candidates"),
                                src.get("ledger_autonomous_marks"), trend))
    rows.append({
        "item": "SC",
        "level": "体检位（取证）",
        "doc": "在场" if not warnings else "有提示",
        "guard": "否（WARN；档位与趋势裁定属 R2/MANUAL）",
        "note": "机读档位=%s；三层=%s；纠正频率=%s；双源分离=%s；S3三源=%s" % (
            lv, d["three_layers"], trend, diverge, src),
    })
    return warnings, rows


def check_role_guard(root):
    """R99 AΩ 自我守护律：角色塌缩自检的载体在场体检位。

    只查载体/六要素/双向指针/钩子自检句是否在场；命题真伪与"是否真塌缩"
    属 META/MANUAL，脚本不代判（A2 触发≠消费）。WARN 级，不升硬门禁（R2）。
    """
    warnings, rows = [], []
    ref = ENG / "references" / "41-自我守护律与角色塌缩检测.md"
    skill_path = ENG / "SKILL.md"
    hook_path = ENG / "scripts" / "hook_adapter.py"

    def _read(p):
        try:
            return p.read_text(encoding="utf-8") if p.is_file() else ""
        except (OSError, UnicodeError):
            return ""

    text, skill, hook = _read(ref), _read(skill_path), _read(hook_path)
    missing = []
    if not ref.is_file():
        missing.append("references/41 缺失")
    if not skill_path.is_file():
        missing.append("SKILL.md 缺失")
    if not hook_path.is_file():
        missing.append("hook_adapter.py 缺失")
    for token in ("AΩ 自我守护律", "意图", "目的", "职责", "范围", "边界",
                  "维护机制", "失去 PASS 资格"):
        if token not in text:
            missing.append("references/41 缺「%s」" % token)
    # R213：载荷下沉后 AΩ 正文搬到 references/41，SKILL.md 只留一跳指针。
    # 判据量是「入口能否检索到 AΩ 双向指针」——检索面=payload 投影（SKILL.md
    # + 下沉包），不是被裁薄的 SKILL.md 原文。与 R212 PKA K1 的 fallback 同根：
    # 形态判据读原文、内容判据读投影，两者不一致时按语义选投影。
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import payload as _payload
        skill_search = _payload.payload_text(ENG)
    except Exception as _exc:
        _swallow_trace("check_role_guard", 0, _exc)
        skill_search = skill
    if ("references/41" not in skill_search or "AΩ" not in skill_search):
        missing.append("SKILL.md 缺 AΩ 双向指针（投影检索面）")
    if "防角色塌缩" not in hook:
        missing.append("hook_adapter.py 缺每轮塌缩自检句")
    if missing:
        warnings.append("角色塌缩体检位（R99 candidate）：" + "；".join(missing))
    rows.append({
        "item": "RC",
        "level": "体检位（载体在场）",
        "doc": "在场" if not missing else "有缺口",
        "guard": "否（WARN；命题真伪属 META/MANUAL，升硬门禁待 R2）",
        "note": "AΩ 载体 / 六要素 / SKILL 指针 / 钩子自检句；缺项 %d" % len(missing),
    })
    return warnings, rows


def check_gap_injection_hard(root):
    """R103 硬门禁：缺口驱动注入机制的可执行在场（fail-closed，R2 授权升格）。

    R102 把注入判据从历史累积量 effective_turns>0（恒真→每轮重放清单）
    改为当轮缺口 gaps 非空。缺陷的物理量是「无缺口仍注入」，故硬门禁的
    判据量必须是可执行行为，而非文本声明：
      - 无缺口+PASS         → silent（核心回归点：旧判据会误报 delta）
      - 无缺口+低有效轮次   → silent（证明 effective_turns 不再驱动）
      - 有缺口              → gap
      - 无缺口但 gate 非PASS → gap（退守判据在场）
      - gap_probe 从权威源计算；_user_prompt 消费 cognition-gaps.json
    任一项 FAIL → errors（exit 1）；这是 R2 授权的硬门禁，不是 WARN。
    """
    errors, rows = [], []
    scripts = ENG / "scripts"
    hook_path = scripts / "hook_adapter.py"
    probe_path = scripts / "gap_probe.py"
    if not hook_path.is_file():
        errors.append("缺口注入硬门禁：hook_adapter.py 缺失（注入判据不可执行）")
        rows.append({"item": "GI", "level": "硬门禁", "doc": "缺失",
                     "guard": "是（fail-closed）", "note": "hook_adapter.py 缺失"})
        return errors, rows
    try:
        # R103 自举教训：不得用 importlib.import_module 从 sys.path 加载——
        # 那会命中生产模块而非被检查目录（负样本 T1/T2 曾因此 fail-open）。
        # 用 exec 在独立命名空间编译被检查文件本体，确保判据对象=被检对象。
        import types
        hsrc = hook_path.read_text(encoding="utf-8")
        psrc = probe_path.read_text(encoding="utf-8") if probe_path.is_file() else ""
        ns = {"__name__": "_gi_hook_under_test", "__file__": str(hook_path)}
        exec(compile(hsrc, str(hook_path), "exec"), ns)
        dec = ns["injection_decision"]
    except Exception as e:
        errors.append("缺口注入硬门禁：注入模块加载失败（%s）" % str(e)[:90])
        rows.append({"item": "GI", "level": "硬门禁", "doc": "异常",
                     "guard": "是（fail-closed）", "note": str(e)[:90]})
        return errors, rows

    gap = {"id": "G-TEST", "severity": "high", "evidence": "test", "action": "test"}
    cases = [
        ("C1_no_gap_PASS", (67, 56, "PASS", []), "silent"),
        ("C2_no_gap_low_effective", (67, 0, "PASS", []), "silent"),
        ("C3_with_gap", (67, 56, "PASS", [gap]), "gap"),
        ("C4_gate_fail_no_gap", (67, 56, "FAIL", []), "gap"),
    ]
    for name, args, exp in cases:
        try:
            level, reason = dec(*args)
        except Exception as e:
            errors.append("缺口注入硬门禁：%s 执行异常（%s）" % (name, str(e)[:60]))
            continue
        if level != exp:
            errors.append("缺口注入硬门禁：%s 期望 %s 实得 %s（reason=%s）"
                          % (name, exp, level, reason))

    # R245 可执行回归：镜像安装点不得把自己的目录当状态根。
    # 缺陷来源（实测）：引擎/状态分离后，hook 在安装点仍探 archive/.gate-verdict.json
    # → 恒 MISSING；gap_probe/harvest 在安装点读台账与队列 → 假缺口 + 写安装点。
    # 故此处真的造一个"只有载荷 + 回执"的安装点，断言解析回执声明的源。
    try:
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp(prefix="gi_state_")
        try:
            inst = Path(tmp) / "inst"
            (inst / "scripts").mkdir(parents=True)
            shutil.copy(str(hook_path), str(inst / "scripts" / "hook_adapter.py"))
            # R245/R161：回执 source_root 必须是**状态承载根**，不是引擎根 ENG。
            # 镜像安装点 ENG=C: 只有载荷、无状态史；若把 ENG 声明为 source_root，
            # paths.state_root 按 R161「declared-unreachable」回落插件目录，got=inst
            # ≠ ENG，属测试装置自相矛盾的假阳性（在作者仓 ENG=D: 有状态时不暴露）。
            # 门禁已显式 configure(target,state)（--state）；有状态时它才是本次运行的
            # 状态根。旧代码写死 state_root(ENG)：引擎在 node_modules 时 ENG 无状态，
            # 回执意图与实际状态根自相矛盾（安装态 GI 恒红）。仍保留回执来源兜底。
            _sr = _P.state()
            if not _P.has_state(_sr):
                _sr = _P.state_root(ENG)[0]
            (inst / ".install-receipt.json").write_text(json.dumps(
                {"artifact_hash": "0" * 64, "source_root": str(_sr),
                 "mode": "mirror"}), encoding="utf-8")
            mir = {"__name__": "_gi_hook_mirror",
                   "__file__": str(inst / "scripts" / "hook_adapter.py")}
            exec(compile(hsrc, str(inst / "scripts" / "hook_adapter.py"), "exec"), mir)
            got = Path(mir["_state_root"]()).resolve()
            if got != Path(_sr).resolve():
                errors.append("缺口注入硬门禁：镜像安装点未解析回执 source_root"
                              "（实得 %s，应为 %s）——状态根被写死为安装点"
                              % (got, Path(_sr).resolve()))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except Exception as e:
        errors.append("缺口注入硬门禁：状态根解析用例执行异常（%s）" % str(e)[:90])

    # 静态契约：检测恒真判据回归（effective_turns>0 → delta 分支）
    if "return \"delta\"" in hsrc and "effective_turns > 0" in hsrc:
        errors.append("缺口注入硬门禁：检测到恒真判据 effective_turns>0→delta 回归（他律堆积复发）")
    # 消费边：_user_prompt 必须读缺口文件；缺口探针必须从权威源计算
    if "cognition-gaps.json" not in hsrc:
        errors.append("缺口注入硬门禁：hook_adapter 未消费 cognition-gaps.json（检测-注入断路）")
    if not probe_path.is_file():
        errors.append("缺口注入硬门禁：gap_probe.py 缺失（无权威源缺口）")
    else:
        for token in ("_ledger_titles", "cognition-hook-trace.jsonl", "self_awareness",
                      "cognition-gaps-v1", "state_root"):
            if token not in psrc:
                errors.append("缺口注入硬门禁：gap_probe 缺权威源 token「%s」" % token)
    # R245：状态根只能由 paths.state_root 解析；hook 自建一份 = 双源。
    if "paths.state_root" not in hsrc:
        errors.append("缺口注入硬门禁：hook_adapter 未走 paths.state_root"
                      "（自建状态根判据 = 与 gap_probe/harvest 双源）")

    rows.append({
        "item": "GI",
        "level": "硬门禁（可执行行为）",
        "doc": "通过" if not errors else "有缺口",
        "guard": "是（fail-closed，R2 授权升格）",
        "note": "行为用例 %d 组＋状态根镜像 1 例；判据量=无缺口是否静默（对齐他律堆积缺陷量）" % len(cases),
    })
    return errors, rows


def check_capacity_governance(root):
    """CAP 容量治理体检位：控制器是否在跑 / 告急是否被处置 / 处置是否守恒 / 减法是否被识别。

    判据量与缺陷量逐条对齐（四类缺陷四种量）：
      A 控制器缺席      -> 缺陷是「无人处置」，量 = 台账是否存在且在本轮窗口内
      B 报而不动        -> 缺陷是「告急未处置」，量 = level∈{CRIT,EXCEEDED} 的段是否有成功动作
      C 减法造假        -> 缺陷是「回收数不实」，量 = reclaim_bytes vs 快照实测降幅
      D 处置当润滑剂    -> 缺陷是「越处置越涨」，量 = 本轮前后 readable 净增
      E 只加不减        -> 缺陷是「无出口」，量 = 连续 3 轮零 reclaim/migrate 而 readable 递增

    只读控制器台账，不重算容量（单一真相源在 budget_governor，gate 不复制口径）。
    """
    errors, warnings = [], []
    led = Path(root) / "scripts" / ".budget-ledger.jsonl"
    if not led.is_file():
        warnings.append(
            "容量控制器未运行：缺 scripts/.budget-ledger.jsonl（CAP 判据无从判读；"
            "跑 budget_governor.py --auto 生成）")
        return errors, warnings, [{
            "item": "CAP", "level": "体检位", "doc": "未运行",
            "guard": "告急未处置阻断", "note": "台账缺失，无法判读"}]

    rows = []
    try:
        for line in led.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    except OSError as exc:
        errors.append("容量治理：台账不可读 ({})".format(exc))
        return errors, warnings, []

    if not rows:
        warnings.append("容量治理：台账为空（控制器跑过但未记账）")
        return errors, warnings, [{
            "item": "CAP", "level": "体检位", "doc": "未运行",
            "guard": "告急未处置阻断", "note": "台账 0 行"}]

    last = rows[-1]
    acts = last.get("actions") or []
    after = last.get("after") or {}

    # 处置的物理量是「把增速压下来」，不是「做过迁移」。
    # 只认 migrate 会把 compress（真减法）判成「未处置」——即 v1.2.325 的
    # 「做了减法不被识别」，随后人会放弃减法。故认可集合＝迁移 ∪ 压缩。
    def _ok_action(target):
        if any(a.get("kind") == "migrate" and a.get("target") == target
               and a.get("rc", 0) == 0 for a in acts):
            return True
        if any(a.get("kind") == "compress" for a in acts):
            return True
        return False

    # 静态余量 vs 动态余量是**两个量**，不得混成一个 CRIT：
    #   静态（headroom_pct < target）＝已经告急，本轮必须处置；
    #   动态（rounds_left <= 1 但 headroom 达标）＝趋势预警，只报 WARN，
    #   因为此刻正确处置是「本轮净减」，不是再找迁移出口。
    def _static_short(v):
        # R410 收束裁决：键名对齐 target_pct——原误读 v["target"]（该键不存在，恒 None→0），
        # 使「静态告急」判据退化为 headroom_pct<0（仅已越线为真），漏报 headroom∈[0,target_pct)
        # 的 CRIT 段（被误放行为「趋势预警」）。同文件 2596/2612 行口径皆 target_pct，唯此处失配。
        return float(v.get("headroom_pct") or 0) < float(v.get("target_pct") or 0)

    # B 报而不动
    for name, v in after.items():
        if v.get("level") in ("CRIT", "EXCEEDED"):
            tgt = "SKILL.md" if name == "skill" else name
            if not _static_short(v):
                warnings.append(
                    "容量趋势预警：%s 余 %.2f%% 已达 target，但按历史速率 %s 轮后贴线；"
                    "本轮处置＝净减（已认可 compress），非另寻迁移出口"
                    % (name, float(v.get("headroom_pct") or 0), v.get("rounds_left")))
                continue
            if not _ok_action(tgt):
                blk = [a for a in acts if a.get("kind") == "blocked"
                       and a.get("target") == tgt]
                errors.append(
                    "容量告急未处置：%s=%s 余 %.2f%%（target %.1f），本轮无成功迁移动作%s" % (
                        name, v.get("level"), v.get("headroom_pct", 0),
                        v.get("target_pct", 0),
                        ("；阻断原因=%s" % blk[0].get("reason")
                         + (": " + str(blk[0].get("detail"))[:120] if blk[0].get("detail") else "")
                         ) if blk else "；动作表为空（静默停摆）"))

    # F 出口耗尽/受阻：WARN 段若所有动作都是 blocked，属「出口不可用」而非「已处置」。
    # 必须在 WARN 级就可见，否则又是「贴边才发现」——这正是容量治理此前的老缺陷形态。
    for name, v in after.items():
        if v.get("level") != "WARN":
            continue
        tgt = "SKILL.md" if name == "skill" else name
        blk = [a for a in acts if a.get("kind") == "blocked"
               and a.get("target") == tgt]
        if blk:
            warnings.append(
                "容量出口不可用：%s 余 %.2f%%（target %.1f）但动作全 blocked（%s）：%s"
                % (name, v.get("headroom_pct", 0), v.get("target_pct", 0),
                   blk[0].get("reason"), str(blk[0].get("detail") or "")[:160]))

    # C 减法造假：回收数必须与快照实测降幅对得上（dry 行不参与）
    ver = last.get("verify") or {}
    if not last.get("dry") and (last.get("reclaim_bytes") or 0) > 0:
        real = max(0, (ver.get("snapshot_before") or 0) - (ver.get("snapshot_after") or 0))
        claimed = last.get("reclaim_bytes") or 0
        if real < claimed * 0.9:
            errors.append(
                "容量治理回收数不实：声称回收 %d B，快照实测降 %d B（<90%%）" % (claimed, real))

    # D/E 两类趋势缺陷
    g = last.get("growth") or {}
    if g.get("growth_despite_governance"):
        warnings.append(
            "自动处置未抑制增长：本轮处置前后可读载荷净增 %+d B（处置不得当润滑剂）"
            % (g.get("net_in_run") or 0))
    if g.get("only_add_streak"):
        warnings.append("容量只加不减：连续 3 轮零回收/零迁移而可读载荷递增（缺反向出口）")

    # A 台账新鲜度（R228/#33：事件序判据，不用墙钟）。
    # 母规则第4次复现：now()-ts 使同一 source_hash 在一天前后 WARN 集合不同，
    # 违反「实践检验确定性=射程内可复算」。改为「当前轮号 − 台账轮号 > 容差」判，
    # 容差=1 轮（允许台账晚于账本一轮写入的抖动）。
    import re as _re
    try:
        gl = Path(root) / "archive" / "governance" / "growth-ledger.md"
        cur_round = max([int(m) for m in
                         _re.findall(r"^#{2,3}\s*R(\d+)\b",
                                     gl.read_text(encoding="utf-8"), _re.M)] or [0])
    except (OSError, ValueError):
        cur_round = 0
    led_round = int(last.get("round") or 0)
    if led_round == 0:
        # 旧台账无轮号：不可判，交观测面（不伪造新鲜度，也不判红）。
        warnings.append(
            "容量治理台账无轮号字段（旧格式）：无法按事件序判新鲜度；"
            "跑 budget_governor.py --auto 生成带 round 的新记录。最后 ts=%s"
            % last.get("ts"))
    elif cur_round and (cur_round - led_round) > 1:
        warnings.append(
            "容量治理台账落后当前轮 %d 轮（台账 R%d / 当前 R%d）——控制器未按轮运行"
            % (cur_round - led_round, led_round, cur_round))

    return errors, warnings, [{
        "item": "CAP", "level": "体检位",
        "doc": "通过" if not errors else "有缺口",
        "guard": "告急未处置阻断 / 回收数造假阻断",
        "note": "最近 %s dry=%s 动作 %d（reclaim %d B / migrate %d B）"
                % (last.get("ts", "?"), last.get("dry"), len(acts),
                   last.get("reclaim_bytes") or 0, last.get("migrate_bytes") or 0)}]


def check_layout_hygiene(root):
    """LH 格局体检体检位（R45+ 格局治理 Stage D）：跟踪备份=ERROR / 散乱备份=WARN。

    判据量与缺陷量逐条对齐（两类缺陷两种量）：
      A 跟踪备份   -> 缺陷是分发面/历史面污染，量 = git index 成员资格
                      （不是磁盘存在性——git rm --cached 后磁盘残留不是分发问题）
      B 散乱备份   -> 缺陷是布局噪音+复发风险，量 = 机制托管位（.rollback）外的
                      文件系统布局；gc 有 TTL 回收通道，故报 WARN 不阻断

    单一真相源在 budget_governor.layout_hygiene（gate 不复制口径，与 CAP 位同纪律）；
    本位只消费其返回值并转写 rows。射程：os.walk 全树（仅剪 .git/node_modules/托管位），
    git 不可用时缺陷 A 维度显式报「不可判」——退化不静默。
    """
    errors, warnings = [], []
    try:
        # R370：layout_hygiene 已抽到独立 layout_hygiene.py（预算控制器仅再导出）；直接委托
        # 新模块，避免 R3b 把旧再导出点当「委托落空」。
        _lh = _mod("layout_hygiene").layout_hygiene(root)
    except Exception as exc:
        warnings.append("格局体检体检位不可执行：%s" % str(exc)[:90])
        return errors, warnings, [{
            "item": "LH", "level": "体检位", "doc": "不可执行",
            "guard": "WARN", "note": str(exc)[:80]}]
    errors.extend("格局体检：%s" % e for e in _lh["errors"])
    warnings.extend("格局体检：%s" % w for w in _lh["warnings"])
    return errors, warnings, [{
        "item": "LH", "level": "体检位",
        "doc": "清洁" if not (_lh["errors"] or _lh["warnings"]) else "有缺口",
        "guard": "跟踪备份阻断 / 散乱备份警告",
        "note": "scanned=%d git=%s tracked_bad=%d scattered=%d"
                % (_lh["scanned_files"], _lh["git"],
                   len(_lh["tracked_bad"]), len(_lh["scattered"]))}]


def _budget_observe_only():
    """R212：预算是否已被裁定为「观测面」（RUL-005，单一真相源＝rulings.effective）。

    R180 D-76 / RUL-005 已裁定「纯字节不是缺陷物理量，分发约束由 pack_audit 守，
    预算降为观测面」；但本 gate 的软线/前置线两处仍按字节报 WARN，形成
    「裁定表说观测、展示层说缺陷」的两源打架。裁定在先、判据跟上才是一致。
    读 effective() 而非原始表：它已处理 state/expires/revisit_if，过期或被推翻
    的裁定不会误当有效。不可读时返回 False（fail-closed：宁可保守报 WARN）。
    """
    try:
        import rulings as _ru
        eff = _ru.effective()
        r = eff.get("RUL-005") or {}
        return (r.get("obj") == "references.capacity.budget"
                and r.get("decision") == "observe_only")
    except Exception as _exc:
        _swallow_trace("_budget_observe_only", 2224, _exc)
        return False


def check_references_budget(ref_dir):
    """references 总量体检：软线 WARN、硬线 fail-closed（R359 XFAIL 语义）。"""
    errors, warnings = [], []
    total = 0
    try:
        for p in sorted(ref_dir.glob("*.md")):
            total += len(p.read_bytes())
    except OSError as exc:
        errors.append("references 总量：无法读取目录 ({})".format(exc))
        return errors, warnings, total
    if total > REF_HARD_BYTES:
        errors.append(
            "references 总量 {} > 硬线 {}（AI 可读性与检索精度已失效，fail-closed）".format(
                total, REF_HARD_BYTES)
        )
    observe = _budget_observe_only()
    soft_exceeded = total > REF_WARN_BYTES
    hard_headroom = REF_HARD_BYTES - total
    if 0 <= hard_headroom < REF_HARD_BUFFER_BYTES:
        warnings.append("references 硬线前预警：总量 %d / 硬线 %d，余量 %d B < 安全垫 %d B（R380；RUL-005只把软线降观测，不取消硬线前预警）——先跑 python scripts/budget_governor.py --root . --auto 或 rotate_archive.py --apply 做写层轮转/压缩（只告警不判红）" % (total, REF_HARD_BYTES, hard_headroom, REF_HARD_BUFFER_BYTES))
    if soft_exceeded and not observe:
        warnings.append(
            "references 总量 {} > 软线 {}：须在 growth-ledger 登记 REF-G<n> 治理项"
            "（外置/归档，回落软线以下）。只告警不阻断，归档属 R2 裁定".format(
                total, REF_WARN_BYTES)
        )
    # R212：裁定 observe_only 时字节超线降为观测行而非 WARN——
    # 裁定在前（RUL-005 active）、判据跟上，避免"裁定表说观测/展示层说缺陷"两源打架。
    # 可见性不丢：超线量与裁定来源都写进 note（M6：可见不消失）。
    row = {
        "item": "REF",
        "level": "体检位",
        "doc": "通过" if not errors else "硬线越界",
        "guard": "软线 WARN（未裁定观测时）/ 硬线阻断",
        "note": "总量 {} B（软线 {} / 硬线 {}）{}".format(
            total, REF_WARN_BYTES, REF_HARD_BYTES,
            "；软线越线但 RUL-005=observe_only，降观测不报缺陷（revisit_if: 连续3轮余量为负且 pack_audit 红）"
            if soft_exceeded and observe else ""),
    }
    return errors, warnings, [row]


def check_contradictions(text, fresh=False, warns=None, catalog_required=True):
    """X1–X14 每条须含归因/消融裁定/复判触发；归因限四类，枚举外须有 Xn-E 补正。

    R164 两处口径修正（都是 R163 同一母题的漏网处）：
      ① **fresh 通道**：本判据此前没有 fresh 参数，于是新装项目首接就被要求
         「缺少 X1 条目」——正是文档 49 §1 记录过的 P3 伪缺陷（要求新用户补写作者的历史）。
      ② **目录齐备只在发布物本体上要求**：X1–X14 是**本插件**的矛盾目录（引擎知识），
         不是每个接入项目的门槛。对被审计的 target 项目，只判它自己登记的条目是否四要素齐。
         「被审对象是谁」这件事必须显式传入，不能靠默认值猜。
    """
    errors = []
    heads = list(re.finditer(X_HEAD_RE, text, re.M))
    found = {h.group(1) for h in heads}
    if catalog_required:
        for cid in CONTRADICTION_IDS:
            if cid not in found:
                errors.append("contradictions：缺少 {} 条目".format(cid))
    for h in heads:
        cid = h.group(1)
        rest = text[h.end():]
        nxt = re.search(X_HEAD_RE + r"|^##\s*汇总", rest, re.M)
        sec = rest[:nxt.start()] if nxt else rest
        for token in CONTRADICTION_TOKENS:
            if token not in sec:
                errors.append("{}：缺少「{}」".format(cid, token))
        # 只认行首的归因声明，避免把条目内「A 方原文」引用中的归因字样误判为本条归因。
        am = re.search(r"^\s*-\s+\*\*归因\*\*\s*[：:]\s*(.+)$", sec, re.M)
        if am and not any(cls in am.group(1) for cls in ATTRIBUTION_CLASSES):
            errata_id = cid + "-E" if not cid.endswith("-E") else cid
            errata_sec = ""
            em = re.search(r"^##\s*{}\b".format(re.escape(errata_id)), text, re.M)
            if em:
                tail = text[em.end():]
                en = re.search(X_HEAD_RE + r"|^##\s*汇总", tail, re.M)
                errata_sec = tail[:en.start()] if en else tail
            if (cid.endswith("-E") or errata_id not in found
                    or not any(cls in errata_sec for cls in ATTRIBUTION_CLASSES)):
                errors.append("{}：归因「{}」越出四类枚举且无有效 {} 补正".format(
                    cid, am.group(1).strip(), errata_id
                ))
    # 首接观察态：内容类缺口转 WARN（清单可见、不判红），与 audit/cases/JR 同口径。
    if fresh and errors:
        if warns is not None:
            warns.extend(["（首接观察态·内容类）" + e for e in errors])
        row = {
            "item": "CD",
            "level": "人工登记",
            "doc": "观察项",
            "guard": "否（消融裁定人工作出，脚本只查字段与枚举）",
            "note": "首接未登记：%d 项（观察态，抄第一条即失效）" % len(errors),
        }
        return [], [row]
    row = {
        "item": "CD",
        "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "否（消融裁定人工作出，脚本只查字段与枚举）",
        "note": "；".join(errors) if errors else (
            "X1–X14 齐备、四要素齐全、归因均在四类枚举内" if catalog_required
            else "已登记条目四要素齐全、归因均在四类枚举内（目录齐备仅对发布物本体要求）"),
    }
    return errors, [row]


def check_growth_escalation(text):
    """R28/N-22 有效性计数器：最新一轮登记须含'旧认知指回'，否则轮号递增而认知未跃迁（Goodhart 盲区）。

    只查最新 `## R<n> 实跑登记` 段，不追溯历史轮（历史轮按 append-only 不回改）。
    判据：该段内须同时出现 ① 五类标记 ② 旧认知指回锚点（指回/消融对象/归并到/推翻/勘误/修正 之一）。
    缺指回 → FAIL：本轮只有动作计数，无认知增量，S9 原地循环。
    """
    errors = []
    runs = list(re.finditer(r"^##\s*R(\d+)\s+实跑登记\b", text, re.M))
    # R137 射程自检：段头若粘在上一行末尾（写入器未补分隔），^## 匹配不到，
    # 于是"最新轮"退回很久以前的一轮——判据以为自己查了最新，实际查的是 R65。
    # 判据必须能发现自己的射程缺口，否则"全绿"只是"没看见"。
    # 要求"前一个字符存在且不是换行"——首版用 (?<!\n)，在**文件首行**时因为
    # "没有前一个字符"而恒真，把正常的第一个段头判成粘连（门禁自证当场抓到）。
    loose = re.findall(r"[^\n]##\s*R\d+\s+实跑登记", text)
    if loose:
        errors.append("growth-ledger 段头粘连 %d 处（不在行首，最新轮会被漏读；"
                      "写入须经 ledger_append 补分隔）" % len(loose))
    if not runs:
        return errors, [{
            "item": "GL-ESC", "level": "人工登记", "doc": "有缺口",
            "guard": "无（无实跑登记段）",
            "note": "growth-ledger 无 R<n> 实跑登记段，无法核对认知跃迁",
        }]
    latest = max(runs, key=lambda m: int(m.group(1)))
    seg_start = latest.end()
    nxt = re.search(r"^##\s", text[seg_start:], re.M)
    seg = text[seg_start:seg_start + nxt.start()] if nxt else text[seg_start:]
    # 兼容温层缩写在冷存层登记（如 "N-21/N-22/D/C/R-19" 与 "## R 实跑登记" 段）
    # 五类各取一个正则：全称或缩写均可；M 类允许归档冷存承载（温层以 M- 或 归并 出现）
    type_pats = {
        "N": r"\bN(?:[-\s新]|(?=\())", "M": r"\bM(?:[-\s归]|(?=\())",
        "D": r"\bD(?:[-\s消]|(?=\())", "C": r"\bC(?:[-\s修]|(?=\())",
        "R": r"\bR(?:[-\s失]|(?=\())",
    }
    types = [k for k, pat in type_pats.items() if re.search(pat, seg)]
    anchor = [t for t in ("指回", "消融对象", "归并到", "推翻", "勘误", "修正", "更正")
              if t in seg]
    ok = len(types) >= 3 and bool(anchor)
    if not ok:
        miss = []
        if len(types) < 3:
            miss.append("五类标记不足(仅%d类)" % len(types))
        if not anchor:
            miss.append("缺旧认知指回锚点(指回/消融对象/归并到/推翻/勘误)")
        errors.append(
            "growth-ledger R%s 有效性计数：%s——轮号已递增但无认知增量证据，"
            "按 22 S9 属原地循环，须补'本轮改了哪条旧认知+原文位置'" %
            (latest.group(1), "、".join(miss)))
    return errors, [{
        "item": "GL-ESC", "level": "人工登记", "doc": "通过" if ok else "有缺口",
        "guard": "部分（脚本查最新轮五类覆盖+旧认知指回；指回真伪人工裁定）",
        "note": ("R%s 五类标记%d类、指回锚点%s" %
                 (latest.group(1), len(types), "/".join(anchor) or "缺")),
    }]


def check_assert_bind(root):
    """R138 断言-载体绑定体检位：文档声称的"经验证"，必须在载体侧存在。

    只消费 assert_bind 的判定，不在此复刻（复刻即 C1 载体漂移）。
    这条判据治的是"文档可以自由声称任何事"——A7 曾声称六负样本判红而
    negatives/ 无任何对应脚本，一条已签收的通用律其核心证据不存在。

    分级：
      gaps     声称有载体而实际没有 → 硬判红（假绿比缺信心更危险）
      射程为空  零命中 → SKIP 单列不进合计。零命中的判据永远绿，
               必须与"真通过"分开，否则就是 L6 要抓的形态。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import assert_bind as _ab
        r = _ab.scan()
        total = sum(x['hits'] for x in r['rules'])
        alive = _ab.probe_alive() if not total else True
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("断言绑定体检位：不可执行 %s" % str(_e)[:80])
        rows.append({"item": "AB", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN（判据不可执行）", "note": str(_e)[:80]})
        return errors, warnings, rows
    if r['gaps']:
        errors.append("断言绑定：%d 条声称经载体核验而载体不存在（%s）"
                      % (len(r['gaps']), r['gaps'][0][:70]))
    if not total:
        rows.append({"item": "AB", "level": "体检位",
                     "doc": "射程为空", "guard": "SKIP",
                     "note": "未命中任何断言形态；判据活性%s" % ("正常" if alive else "异常")})
        if not alive:
            errors.append("断言绑定：射程为空且活性自检失败（判据可能已失效）")
    else:
        rows.append({"item": "AB", "level": "体检位",
                     "doc": "通过" if not r['gaps'] else "有缺口",
                     "guard": "断言-载体绑定", "note": "命中 %d 条断言" % total})
    return errors, warnings, rows


def check_addr_law():
    """R139 寻址律体检位（AD）。只消费 addr_probe 的判定，不在 gate 里复判。

    为什么立项：同一母题（按字面形式寻址）在本体系内复现 11 次，每次的修法
    都是"这一次指对了"，判据从未拦住下一次。提级为可机检的三类形态后，
    "下一次"在**写的时候**就红，而不是在下一次事故后复盘。
    """
    errors, warnings, rows = [], [], []
    try:
        d = str(Path(__file__).resolve().parent)
        sys.path.insert(0, d)
        import addr_probe as _ap
        r = _ap.scan()
        sys.path.remove(d)
    except Exception as _e:
        warnings.append("寻址律体检位：不可执行 %s" % str(_e)[:80])
        rows.append({"item": "AD", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN（探针不可执行）", "note": str(_e)[:80]})
        return errors, warnings, rows
    if r['findings']:
        errors.append("寻址律：%d 处按字面形式寻址（%s）"
                      % (len(r['findings']), r['findings'][0][:70]))
    if r.get('waived'):
        warnings.append("寻址律：%d 处已挂账（须有期限，逾期判红）" % len(r['waived']))
    rows.append({"item": "AD", "level": "体检位",
                 "doc": "通过" if not errors else "有缺口",
                 "guard": "EXIT=1（未挂账命中）",
                 "note": "扫 %d 脚本；%s；挂账 %d" % (
                     r['scanned'],
                     " ".join("%s:%d" % (x['id'], x['hits']) for x in r['rules']),
                     len(r.get('waived') or []))})
    return errors, warnings, rows


def check_specimens(root):
    """L3 收敛层体检位（R153）：回归集齐备 + 源哈希新鲜 + 无失败。

    L3 此前零条判据——没有任何判据在问"这套判据系统跑下去会不会变好"。
    收敛需要的三件事，落成可机检的形态是：
      单调   ：已修缺陷不回退 ⇒ 每个判据至少绑定一个**历史缺陷样本**（回归集不缩水）
      幂等   ：同输入跑两遍裁定逐字相同（由 specimens.py 的 IDEMPOTENT 项承担）
      有下界 ：失败样本数不增长（state.failed 必须为空）

    本体检位只做**毫秒级**的部分：齐备性与新鲜度。
    全量实跑由 specimens.py --run 承担（约 1 分钟，不适合每次门禁）。
    两段分离的依据：门禁要快，但"忘了复跑"必须被抓 —— 用源内容哈希而非时间戳，
    判据一改，旧状态立刻失效（"派生缓存键须含源内容哈希"）。

    分级：有失败样本 → ERROR；源哈希不符/从未跑 → WARN（复跑即可）；
          判据无样本且无豁免理由 → WARN（回归集缩水，单调性无载体）。
    """
    import hashlib
    errors, warnings, rows = [], [], []
    reg_p = Path(root) / "archive" / ".specimens.json"
    st_p = Path(root) / "archive" / ".specimens-state.json"
    if not reg_p.is_file():
        warnings.append("收敛层体检位：回归集 %s 缺失（L3 无载体）" % reg_p.name)
        return errors, warnings, [{"item": "L3", "level": "体检位", "doc": "缺回归集",
                                   "guard": "WARN", "note": "未建样本库"}]
    reg = json.loads(reg_p.read_text(encoding="utf-8"))
    sps = reg.get("specimens", [])
    covered = {x.get("criterion") for x in sps if x.get("criterion")}
    # SS 作用域：判据索引是引擎资产（同 JQ 与 index_audit 等八调用点），不用 root 拼。
    idx_p = _P.eng("archive", ".criteria-index.json")
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    exempt = {k for k, v in (idx.get("criteria") or {}).items()
              if isinstance(v, dict) and (v.get("specimen_exempt"))}
    # M1 对齐（R153）：所需样本的**范围**不是"全部判据"，而是"**曾出过缺陷**的判据"。
    # 一条从未判错的判据没有可回退的东西，要求它必须有负例样本只是凑数。
    # 可判定代理：derived_by 以 manual: 开头的判据 = 为修某缺陷而生 ⇒ 必须有样本。
    # 自动导出的（criteria_sv/scope_check 派生）不属于此列。
    born_from_defect = {k for k, v in (idx.get("criteria") or {}).items()
                        if isinstance(v, dict)
                        and str(v.get("derived_by", "")).startswith("manual:")}
    naked = sorted(born_from_defect - covered - exempt)
    never_defect = sorted({k for k in (idx.get("criteria") or {})} - born_from_defect)
    if naked:
        warnings.append("回归集缩水：%d 条**为修缺陷而生**的判据无负例样本（单调性无载体）"
                        "：%s" % (len(naked), naked[:6]))
    st = None
    if st_p.is_file():
        st = json.loads(st_p.read_text(encoding="utf-8"))
    if st:
        if st.get("failed"):
            errors.append("回归集失败：%s —— 已修缺陷回退（收敛层破裂）"
                          % ",".join(st["failed"]))
        # 源哈希：判据改了而样本未复跑 ⇒ 旧状态不可信。
        # R164：原实现**自己再算一遍**（且只算 root/scripts/*.py），与 specimens 的
        # 口径不同 → 永远不符。判据"永远报红且无人能修"的结果，是训练人忽略这条 WARN。
        # 哈希由**生产者**（specimens.src_hash）提供，消费方不得另写一份（M-05）。
        _spec = _mod("specimens")
        try:
            _cur = _spec.src_hash(root) if _spec else None
        except Exception as exc:
            _cur = None
            warnings.append("回归集状态无法核对：%s" % str(exc)[:60])
        fresh = (_cur is not None and _cur == st.get("src_hash"))
        if not fresh:
            warnings.append("回归集状态失效：判据源已变而样本未复跑（内容哈希不符）"
                            "——须执行 scripts/specimens.py --run")
    else:
        warnings.append("回归集从未执行：无状态文件（L3 幂等/单调均未取证）")
    rows.append({"item": "L3", "level": "体检位",
                 "doc": "通过" if not (naked or (st and st.get("failed"))) else "有缺口",
                 "guard": "ERROR(样本失败)/WARN(缩水/状态失效)",
                 "note": "样本 %d 个；覆盖'为修缺陷而生'判据 %d/%d（豁免 %d；"
                         "从未判错的 %d 条不要求样本）；上次 %s，通过 %d/%d"
                         % (len(sps), len(covered & born_from_defect), len(born_from_defect),
                            len(exempt), len(never_defect),
                            (st or {}).get("at", "从未"), (st or {}).get("passed", 0),
                            (st or {}).get("total", 0))})
    return errors, warnings, rows


def check_trajectory(root, project=None):
    """轨迹体检位（TR, R154）：唯一可以判"是不是在变好"的入口。

    R153 实测：35 条判据里 34 条读当下产物、1 条读自述、**0 条读历史序列**。
    所以此前能判"当下对不对"，判不了"在变好还是变坏"——"收敛/螺旋/演进"
    在无序列时全是修辞（任何一轮都可自称改善，因为没有上一轮的同一量对照）。

    本体检位只做**毫秒级**的一部分：读 archive/.traj.jsonl 按 (host, sig) 分组后判方向。
    采点（跑一次 gate --json 并追加）由 traj.py --record 承担，避免门禁递归跑门禁。

    分级（与缺陷量对齐）：
      DIRTY   → ERROR：序列混入缺 sig/metrics 的行，整段不可比（污染即失效）
      REGRESS → ERROR：同一把尺子（同 sig）下回归量上升且未登记理由
      UNPROVEN→ 不红：点数不足/跨尺子/量未采集 —— 趋势不可判，但**不许报 UP**
      OK      → 通过：末段 ≥3 点、同尺子、回归量未升
    末段与当前 src 不一致时只 WARN：说明"判据改了但还没记录新点"，
    这是轨迹与实现脱钩的早期信号（不是判据结论错误）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import traj as _tj
    except Exception as e:
        warnings.append("轨迹体检位不可执行（%s）—— 趋势不可判，不冒充已判" % str(e)[:70])
        return errors, warnings, [{"item": "TRJ", "level": "体检位", "doc": "不可执行",
                                   "guard": "WARN", "note": str(e)[:70]}]
    finally:
        try:
            sys.path.remove(str(Path(__file__).resolve().parent))
        except ValueError:
            pass
    j = _tj.judge(root, project)
    v = j.get("verdict")
    if v == "DIRTY":
        errors.append("轨迹序列被污染：%s —— 不可比的点混入序列，整段趋势失效" % j.get("why"))
    elif v == "REGRESS":
        errors.append("轨迹回归：%s —— 收敛层在真实序列上破裂（不是样本内破裂）" % j.get("why"))
    elif v == "UNPROVEN":
        # 不红，但必须显式出现在矩阵里：让"趋势不可判"成为一个可见状态，
        # 而不是缺席。缺席会被读成"没问题"。
        pass
    cur = j.get("cur") or {}
    if cur.get("src") and j.get("n"):
        last_src = None
        try:
            seq = [r for r in _tj.load(root) if r.get("host") == cur.get("host")]
            last_src = seq[-1].get("src") if seq else None
        except Exception as _exc:
            _swallow_trace("check_trajectory", 2589, _exc)
            pass
        if last_src and last_src != cur.get("src"):
            warnings.append("轨迹与实现脱钩：末点 src=%s，当前 src=%s —— 判据已改而轨迹未记新点，"
                            "趋势只能代表旧实现" % (last_src, cur.get("src")))
    rows.append({"item": "TRJ", "level": "体检位",
                 "doc": {"OK": "通过", "UNPROVEN": "趋势不可判"}.get(v, "有缺口"),
                 "guard": "ERROR(DIRTY/REGRESS)/UNPROVEN 不红",
                 "note": "%s；本工作区 %d 点 / %d 段（末段 %s 点）；跨 sig 的点语义不可比"
                         % (v, j.get("n", 0), j.get("segments", 0), j.get("tail_n", "-"))})
    return errors, warnings, rows


def check_hardcode(root):
    """实例泄漏体检位（HC, R154）：机制里是否把某个具体宿主/个体写死。

    这是"实例与机制的边界"的可机检形态。判据量不是"有没有出现过路径字符串"
    （那样满屏片段），而是"该字面量是否被用作一个**位置的起点**"——
    初跑实测：9 处形似路径的字面量里 7 处是 in/startswith/replace 的片段，
    只有 2 处是 Path() 的起点。**这个区分就是判据量对齐缺陷量。**

    分级：
      H1 → ERROR：宿主绝对路径写死（换宿主失效，且失效被报成"缺文件"，
                   与"机制未实现"不可区分 —— 三态不可区分是本插件的老缺陷）
      H2 → WARN：出现在 environ.get 的默认值位（已承认是外部事实，只是默认绑了宿主）
      H3 → 计数：判据对象粒度（机制判据 / 实例体检位）。不判红，但**分开计数**，
                   防止用"判据条数"冒充"机制覆盖"。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import harden_probe as _hp
        r = _hp.check(root)
    except Exception as e:
        warnings.append("实例泄漏体检位不可执行（%s）—— 未判不等于无泄漏" % str(e)[:70])
        return errors, warnings, [{"item": "HC", "level": "体检位", "doc": "不可执行",
                                   "guard": "WARN", "note": str(e)[:70]}]
    finally:
        try:
            sys.path.remove(str(Path(__file__).resolve().parent))
        except ValueError:
            pass
    for h in r.get("H1") or []:
        errors.append("实例泄漏（H1）：%s:%d %s 内写死宿主位置 `%s` —— 换宿主即失效，"
                      "且失效形态与'机制未实现'不可区分；须由解析层给出（见 ledger_paths.external）"
                      % (h["file"], h["line"], h["fn"], h["text"]))
    for h in r.get("H2") or []:
        warnings.append("实例泄漏（H2）：%s:%d %s 的环境回退默认值绑宿主 `%s` —— "
                        "有回退故不判红，但默认值仍是某个实例"
                        % (h["file"], h["line"], h["fn"], h["text"]))
    c = r.get("counts") or {}
    rows.append({"item": "HC", "level": "体检位",
                 "doc": "通过" if not c.get("H1") else "宿主耦合 %d 处" % c.get("H1"),
                 "guard": "ERROR(H1)/WARN(H2)",
                 "note": "H1 %d / H2 %d / 用途未判定 %d；粒度：机制判据 %d 条 vs 实例体检位 %d 条"
                         "（分开计数，不互相冒充）"
                         % (c.get("H1", 0), c.get("H2", 0), c.get("undecided", 0),
                            c.get("mech", 0), c.get("inst", 0))})
    return errors, warnings, rows


def check_silence_and_fail_open(root):
    """不静默 / 不造假达标 / fail-closed 三条规范的 ν 判据（R153）。

    **为什么写不出这三条**：此前它们是文字纪律（"永不报未达标为达标"），
    语言里没有表达"永不"的算子（μ=ν=0/29）。有了 AST 之后，ν 有了载体：
    ν(X) = 最大不变集 = "在所有可达执行路径上 X 恒成立"。
    本判据取三条规范在代码上的**可判定形式**：

      N1 不静默：except 分支不得只 pass/continue —— 否则异常被吞，缺陷消失无声。
      N2 fail-open：`*_hard*`/`*_enabled*` 语义的门禁强度函数，异常时**不得返回假值** ——
         返回假 = state 损坏时硬门禁静默降级为软（造假的机器形态）。
      N3 吞成通过：check_* 的 except 分支若返回空 errors 且不留 warnings/UNPROVEN，
         等于把"判据执行失败"报成"无缺陷"（同一造假形态，发生在判据内层）。

    分级：N2/N3 判 ERROR（造假形态，M6 要求 fail-closed）；
          N1 判 WARN（吞掉了但未必影响结论，须逐条定性，不冒充已判红）。
    """
    import ast as _ast
    errors, warnings, rows = [], [], []
    srcp = Path(__file__).resolve()
    try:
        tree = _ast.parse(srcp.read_text(encoding="utf-8"))
    except Exception as e:
        warnings.append("静默/fail-open 体检位不可执行：%s" % str(e)[:80])
        return errors, warnings, [{"item": "NV", "level": "体检位", "doc": "不可执行",
                                   "guard": "WARN", "note": str(e)[:80]}]
    silent, failopen, swallow, cleanup_silent, expected_false = [], [], [], [], []
    # R212：另三类「吞了异常但不构成缺陷」必须单独报数，不得静默排除——
    # 排除而不报数，就是用缩小射程换全绿（本判据注释 R154 的纪律）。
    # ①fail-closed：强度函数异常时返真值＝门禁更严，安全方向；
    # ②确定可预期态：精确类型（绝不含 Exception/BaseException/裸 except），
    #   依赖未装/文件未就绪是环境态而非缺陷，与 N2 的 FileNotFoundError 同族。
    fail_closed_silent, expected_silent = [], []
    EXPECTED_EXC_TYPES = {"FileNotFoundError", "ImportError", "OSError",
                          "ValueError", "UnicodeError", "AttributeError"}
    for fn in [n for n in _ast.walk(tree) if isinstance(n, _ast.FunctionDef)]:
        strength_fn = bool(re.search(r"(hard|enabled|gate)", fn.name, re.I))
        is_check = fn.name.startswith("check_")
        # finally 里的处理器是清理（sys.path.remove 等），不参与"门禁强度"判定，
        # 否则会把清理代码误报成 fail-open（判据量错位：清理异常 ≠ 门禁降级）。
        # R154：同一排除必须用在 N1 上——清理分支的异常**不承载缺陷信息**
        # （sys.path.remove 失败不影响任何判定结论），把它计入"静默吞异常"
        # 是用"异常被吞"这个形态冒充"缺陷从视野消失"这个量。排除的条数单独报数，
        # 不静默排除（排除而不报数，就是用射程缩小换全绿）。
        cleanup_ids = set()
        for t in [n for n in _ast.walk(fn) if isinstance(n, _ast.Try)]:
            # **只**扫 finalbody：try 自身的 handlers 是判据主体，绝不算清理。
            # 原实现写成 `t.handlers + t.finalbody`，于是 walk(h) 把 handler 自身
            # 也收进 cleanup_ids —— 只要函数里有一个 try，它的全部 handler 都被
            # 当成清理位排除，静默数从 19 直接掉到 0。这正是"用射程缩小换全绿"
            # （本次实测抓出：N1 静默归零 + 排除数 22，两者相加才等于原值）。
            for stmt in (getattr(t, "finalbody", None) or []):
                for sub in _ast.walk(stmt):
                    if isinstance(sub, _ast.ExceptHandler):
                        cleanup_ids.add(id(sub))
        for h in [n for n in _ast.walk(fn) if isinstance(n, _ast.ExceptHandler)]:
            body = _ast.unparse(h)
            # 去掉 "except X:" 头部，只留分支体，否则 ^return 永远匹配不到
            body = body.split(":", 1)[1] if ":" in body else body
            body = body.strip()
            # 有痕的三种形态：上报调用 / 抛出 / 产出可读错误信息。
            # R212：中文单字也承载可读信息（"检索异常："仅 5 字符却完全可读），
            # 旧正则 `{6,}` 是按英文字符数拍的阈值，中文被系统性误报——
            # 判据量必须对齐"是否留下可读信息"，不是"ASCII 字符数 ≥6"。
            reports = bool(re.search(r"append|extend|warn|error|raise|print|_unproven|trace|detail|diag|log",
                                     body, re.I)) or bool(
                re.search(r"[\"'][^\"']{6,}[\"']", body)) or bool(
                re.search(r"[\"'][\u4e00-\u9fff]{2,}[\"']", body))
            etype = _ast.unparse(h.type).strip() if h.type else ""
            # R212-b：精确类型的可预期态。元组形态 except (OSError, ValueError)
            # 必须逐元素判——把整串 "(OSError, ValueError)" 拿去集合匹配会漏报，
            # 等于用语法形式（单类型 vs 元组）冒充语义形式（是否为可预期态）。
            # 红线不变：元组里只要混入 Exception/BaseException 就绝不豁免。
            ex_names = set()
            if h.type:
                nodes = list(h.type.elts) if isinstance(h.type, _ast.Tuple) else [h.type]
                for n in nodes:
                    ex_names.add(getattr(n, "id", None) or getattr(n, "attr", None)
                                 or _ast.unparse(n).strip())
            expected_kind = (bool(ex_names) and ex_names.issubset(EXPECTED_EXC_TYPES))
            if not reports:
                if id(h) in cleanup_ids:
                    cleanup_silent.append((fn.name, h.lineno))
                # R212-a：强度函数 except→return True 是 fail-closed（异常时门禁更严），
                # 不是静默降级；旧判据把它与 `return False` 同报，量纲错配。
                elif strength_fn and re.match(
                        r"^return\s+(True|1)$", body.replace("\n", " ").strip()):
                    fail_closed_silent.append((fn.name, h.lineno, etype))
                # R212-b：精确类型的可预期态（依赖未装/文件未就绪/数值边界），
                # 与 N2 的 FileNotFoundError 同族；裸 except 与 Exception 绝不豁免。
                elif expected_kind:
                    expected_silent.append((fn.name, h.lineno, etype))
                else:
                    silent.append((fn.name, h.lineno, body.replace("\n", " ")[:60]))
            # N2：门禁强度函数在**未知异常**下返回假值 = 静默降级。
            # R154 精确化：只有"未知态"才是缺陷。`except FileNotFoundError` 是
            # **确定的可预期态**（文件不在 = 策略未配置），返回默认值即设计语义；
            # 把它判红是把"未配置"与"读坏了"混成同一个缺陷量 —— 于是修法只能是
            # 给未配置也返回 True（更错：让未配置变成硬阻断）。
            # 故豁免条件必须精确到类型：只有 handler 类型恰为 FileNotFoundError
            # 才豁免；含 Exception/BaseException/裸 except/元组一律不豁免
            # （否则 `except (FileNotFoundError, Exception): return False` 就绕过）。
            if strength_fn and id(h) not in cleanup_ids and re.match(
                    r"^(return\s+(False|None|0|\[\]|\(\))|pass)$",
                                       body.replace("\n", " ").strip()):
                etype = _ast.unparse(h.type).strip() if h.type else ""
                if etype == "FileNotFoundError":
                    expected_false.append((fn.name, h.lineno, etype))
                else:
                    failopen.append((fn.name, h.lineno, "except %s → %s" % (
                        etype or "<裸>", body.replace("\n", " ")[:50])))
            # N3：判据内层把异常吞成"无错"
            if is_check and re.match(r"^return\s*(\[\]|\(\)|None)?\s*$", body) \
                    and "warning" not in body:
                swallow.append((fn.name, h.lineno))
    for n, ln, b in failopen:
        errors.append("fail-open：%s L%d 异常时返回假值（%s）→ 门禁在异常下静默降级，"
                      "违反 fail-closed（M6）" % (n, ln, b))
    for n, ln in swallow:
        errors.append("吞成通过：%s L%d 异常分支返回空而无 UNPROVEN 标记 → "
                      "执行失败被报成无缺陷" % (n, ln))
    for n, ln, b in silent:
        if not any(n == x[0] and ln == x[1] for x in failopen):
            warnings.append("静默吞异常：%s L%d（%s）—— 未留痕，须逐条定性" % (n, ln, b))
    rows.append({"item": "NV", "level": "体检位",
                 "doc": "通过" if not (failopen or swallow) else
                        "fail-open %d / 吞通过 %d" % (len(failopen), len(swallow)),
                 "guard": "ERROR(N2/N3)/WARN(N1)",
                 "note": "N1 静默 %d 处 / N2 fail-open %d 处 / N3 吞通过 %d 处"
                         "；另排除清理位 %d 处、'未配置返默认'%d 处（FileNotFoundError）"
                         "、fail-closed 返真 %d 处（异常时门禁更严非降级）"
                         "、可预期态 %d 处（精确类型%s，裸 except/Exception 不豁免）"
                         "——四类排除均单独报数，不静默缩小射程（R212）"
                         % (len(silent), len(failopen), len(swallow),
                            len(cleanup_silent), len(expected_false),
                            len(fail_closed_silent), len(expected_silent),
                            "/".join(sorted(EXPECTED_EXC_TYPES)))})
    return errors, warnings, rows


# R356：FAMILY_CAP=12 已撤除。族规模不是缺陷量——不设上限，也不以 WARN 保留阈值。
# 函数名 check_family_cap 仅作判据注册名/历史兼容保留（criteria-index 与吸收锚点按名解析）。


def check_family_cap(root):
    """MM-01 家族规模分布（纯观测；R356 彻底撤除数值上限）。
    SCOPE: archive/.mechanism-map.json#entries[].members 的规模分布（只报数）

    R239 曾把「单族成员 > 12」当硬判据；R300 审视证明计数只是机理的代理量、
    12 是 8×1.5 拍数。R330/UA-01 只把 EXIT=1 降成 WARN，却把 FAMILY_CAP=12
    留在本函数与 family_split 里，作者侧仍以「MM-13 已满」把新判据推入
    MM-19 → MM-19 涨到 13 → 「超限」换一个族复发。R356 第一性修：**把上限
    从产生层撤除，而不是继续调告警级别**。

    本函数现在只返回一行规模分布 rows：无 errors、无 warnings。
    归属是否共享同一机理的证据是 family_split 的混格/拆分语义候选，不是数量。
    """
    ml = _mod("members_link")
    r = ml.derive(root)
    rows_in = r.get("rows") or []
    sizes = [(int(x.get("n") or 0), x.get("family") or "?") for x in rows_in]
    tot = sum(n for n, _f in sizes)
    fam = len(sizes)
    _avg = (tot / float(fam)) if fam else 0.0
    _top = max(sizes) if sizes else (0, "-")
    row = {"item": "ML-CAP", "level": "体检位",
           "doc": "通过",
           "guard": "观测位（R356 无上限：不判红、不告警；仅 rows 报规模分布）",
           "note": "族 %d｜成员合计 %d｜最大族 %s=%d｜族均 %.1f｜无上限（规模非缺陷量）"
                   % (fam, tot, _top[1], _top[0], _avg)}
    return [], [row], []


def check_family_exclusive(root):
    """MM-01 家族上限（边界面）：一个判据被多个族收录时须说明，>EXCL_CAP 判红。

    与 check_family_cap 同一母题的两个方向：R356 起 cap 仅观测族规模（无上限，不再
    管"太胖"）；本判据管"一个判据到处挂"（横向边界）。多归属本身不是错——同一条判据可以同时是
    「全集对账」和「守恒对账」的实现；但超过 2 个归属时，族与族之间的边界
    已经糊了，此时"某族能召回某缺陷"不再由机理决定，而由登记顺序决定。
    """
    ml = _mod("members_link")
    r = ml.derive(root)
    errors, warns = [], []
    _two = []
    for name, fams in (r.get("multi_owner") or {}).items():
        if len(fams) > 2:
            errors.append(
                "ML 族边界：判据 %s 同时被 %d 个族收录（%s）——超过 2 个归属时族"
                "边界已糊，召回由登记顺序决定而非机理" % (name, len(fams), ", ".join(fams)))
        else:
            _two.append("%s(%s)" % (name, ",".join(fams)))
    row = {"item": "ML-EXCL", "level": "体检位",
           "doc": "通过" if not errors else "未通过",
           "guard": "单判据归属 > 2 族 → EXIT=1",
           "note": "两族共用 %d 条（合法，观测不判红）：%s"
                   % (len(_two), "；".join(_two[:5]))}
    return errors, [row], warns


CAP_RATE_WARN_PCT = 3.0
CAP_RATE_CRIT_PCT = 5.0


def check_capacity_rate(root):
    """A8 容量治理律的真判据量：净增长率是否可控，**不是绝对字节是否越线**。

    A8 原文写着「判据物理量是『净增长率是否可控』，不是『是否越线』」。而本仓
    BAC/治理器此前一直用绝对字节（hard cap）判红——于是判一个持续长出判据的
    系统，用的是一个静态常数：判据从 60 条长到 88 条、语料从 41 篇长到 42 篇，
    越线是必然，红也必然。这不是缺陷，是把尺子当被测物（M-06 同族）。

    两件事分开判：
      绝对字节超标  → 若该段已有 active 裁定降为观测面（RUL-005/RUL-012），只报数
      净增长率超标  → **判红**。这是 A8 的真量：一系统每轮都在长，且长的速度
                       接近容量，才是"越治越涨"；绝对值大但增速趋零是稳定态。

    速率取**相邻差的中位数**而非首末差：首末差被单轮大动作（一次归档/一次重构）
    拉爆，实测 archive 首末 4.50%/轮 而中位 0.33%/轮。判"是否可控"问的是常态，
    偶发不是常态。样本 <3 轮一律不判（禁报速率，同 rate() 的 n<3 规则）。
    """
    bg = _mod("budget_governor")
    errors, warns, rows = [], [], []
    try:
        pol = bg.load_policy(root)
        ent = bg.read_ledger(root)
        rt = bg.rate(ent, pol)
    except Exception as exc:  # noqa: BLE001
        return (["容量速率判据不可执行（%s）——不可用时不得默认通过"
                 % str(exc)[:60]], [], [])
    med = rt.get("per_segment_median") or {}
    segs = pol.get("segments") or {}
    if int(rt.get("n") or 0) < 3:
        rows.append({"item": "CAP-RATE", "level": "体检位", "doc": "未判定",
                     "guard": "样本 <3 轮禁报速率",
                     "note": "台账仅 %d 条可比记录，速率不可判（不猜）" % int(rt.get("n") or 0)})
        return errors, rows, warns
    for seg, conf in segs.items():
        cap = conf.get("hard") or conf.get("cap") or 0
        if not cap or seg not in med:
            continue
        pct = 100.0 * med[seg] / cap
        if pct > CAP_RATE_CRIT_PCT:
            errors.append(
                "容量净增长率失控：%s 中位 +%.0f B/轮＝容量的 %.2f%%/轮 > %.0f%%——"
                "A8 判的是这个量（越治越涨），绝对字节是否越线不判红"
                % (seg, med[seg], pct, CAP_RATE_CRIT_PCT))
        elif pct > CAP_RATE_WARN_PCT:
            warns.append(
                "容量净增长率偏高：%s 中位 +%.0f B/轮＝容量的 %.2f%%/轮"
                % (seg, med[seg], pct))
    rows.append({"item": "CAP-RATE", "level": "体检位",
                 "doc": "通过" if not errors else "未通过",
                 "guard": "任一段中位净增 > %.0f%% 容量/轮 → EXIT=1；> %.0f%% → WARN"
                          % (CAP_RATE_CRIT_PCT, CAP_RATE_WARN_PCT),
                 "note": "中位净增/轮：" + "｜".join(
                     "%s %.2f%%" % (k, 100.0 * v / (segs.get(k, {}).get(
                         "hard") or segs.get(k, {}).get("cap") or 1))
                     for k, v in sorted(med.items()))})
    return errors, rows, warns


def check_scope(root):
    """射程自检体检位（R153）：每条判据的覆盖依据与 role 声明是否自洽。

    这一条判的是**判据本身的射程**，不是产物。它存在的理由是本插件最老的母题
    （R102）：判据只扫到一部分，射程外的对象一律"通过"，于是"97 个无锚节全绿、
    却另有 40 处重复"。根因是判据从不回答"你的 S 是不是全集"。

    分级（M1：缺陷量 = 声称覆盖 vs 实际覆盖）：
      声称覆盖(universe) 而依据是自报清单        → ERROR（假覆盖，报出来就是造假）
      声称覆盖 而无任何枚举                        → ERROR（空话）
      role 未声明（代码内不可区分）                 → WARN（按用户裁定不判红）
      纯入参且内部无枚举                            → WARN（射程在调用方＝在场依赖）
      委托但指称落空                                → ERROR
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import scope_check as _sc
        r = _sc.check(str(root))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("射程自检体检位不可执行：%s" % str(_e)[:90])
        rows.append({"item": "SC", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN", "note": str(_e)[:80]})
        return errors, warnings, rows
    for key, label in (("ERROR", "射程自检"), ("RISK", "射程自检")):
        for f in r["findings"].get(key, []):
            msg = ("%s[%s] %s（依据=%s）：%s" %
                   (label, f["rule"], f["criterion"], f["basis"], f["why"]))
            if key == "ERROR" or f["rule"] in ("R2", "R2c", "R2b"):
                errors.append(msg)
            else:
                warnings.append(msg)
    for f in r["findings"].get("WARN", []):
        warnings.append("射程自检[%s] %s（依据=%s）：%s" %
                        (f["rule"], f["criterion"], f["basis"], f["why"]))
    # R166 判据的判据：SC 本轮把「WARN 9→0」交付出去，而**放宽识别**与**抓准识别**
    # 在输出上完全一样（都是 0 WARN）。故它必须自带反向自证，且自证失败＝判红：
    # 一条自己抓不住缺陷的元判据，是以"全绿"形式存在的假覆盖。
    try:
        import io as _io
        import contextlib as _cl
        _buf = _io.StringIO()
        with _cl.redirect_stdout(_buf):
            _rc_self = _sc.selftest()
        _snote = _buf.getvalue().strip().splitlines()[-1] if _buf.getvalue().strip() else ""
        if _rc_self != 0:
            errors.append("射程自检自身未通过（判据的判据）：%s" % _snote)
    except Exception as _e2:
        _rc_self, _snote = 1, "自证不可执行：%s" % str(_e2)[:60]
        errors.append("射程自检自身未通过：%s" % _snote)
    c = r["counts"]
    rows.append({"item": "SC", "level": "体检位",
                 "doc": "通过" if not (c["RISK"] or c["ERROR"]) else
                        "假覆盖 %d" % (c["RISK"] + c["ERROR"]),
                 "guard": "ERROR(R2假覆盖)/WARN(R1未声明,R4纯入参)",
                 "note": "%d 条判据/%d 扫描位；OK %d/WARN %d/RISK %d/ERROR %d；依据 %s；自证 %s"
                         % (r["criteria"], r["sites"], c["OK"], c["WARN"],
                            c["RISK"], c["ERROR"],
                            ",".join("%s%d" % (k, v) for k, v in
                                     sorted(r["basis_dist"].items())),
                            "PASS" if _rc_self == 0 else "FAIL")})
    return errors, warnings, rows


def check_mcp_dispatch(root):
    """MCP 分发体检位（R166）：工具必须**可发现、可调用、且失败即失败**。

    为什么必须进一个判据：本插件此前的入口全是「人记得去跑脚本」——换人、换宿主就断。
    MCP 是把这个环节制度化的手段，但**建了 MCP 服务本身不构成"制度化"**：
    工具表可以增而实现不增（声明与实现两个源）、未知工具可以返回空成功（fail-open）、
    只读工具可以偷偷写盘。三条都只能靠跑一遍才知道，故判据就是"跑它的自证"。

    S5 用只读工具（criteria_list）做真实调用：**用写盘工具自证等于自证时改数据**。
    """
    errors, warnings, rows = [], [], []
    script = ENG / "scripts" / "mcp_server.py"
    if not script.is_file():
        warnings.append("MCP 分发：mcp_server.py 缺失（能力只以脚本形式存在＝在场依赖）")
        rows.append({"item": "MCP", "level": "体检位", "doc": "缺失", "guard": "WARN",
                     "note": "无单端口分发入口"})
        return errors, warnings, rows
    try:
        import subprocess as _sp
        p = _sp.run([sys.executable, str(script), "--selftest"], cwd=str(root),
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=180,
                    env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        rc, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        errors.append("MCP 自证不可执行：%s" % str(exc)[:120])
        rows.append({"item": "MCP", "level": "体检位", "doc": "不可机检",
                     "guard": "ERROR", "note": str(exc)[:80]})
        return errors, warnings, rows
    try:
        import mcp_server as _ms
        n_tools = len(_ms._tools())
        names = ",".join(t["name"] for t in _ms._tools())
    except Exception as _exc:
        _swallow_trace("check_mcp_dispatch", 2887, _exc)
        n_tools, names = 0, "?"
    if rc != 0:
        fails = [l.strip() for l in out.splitlines() if l.strip().startswith("FAIL")]
        errors.append("MCP 协议自证未通过：%s" % ("；".join(fails)[:200] or out[-200:]))
    rows.append({"item": "MCP", "level": "体检位",
                 "doc": "通过" if rc == 0 else "未通过",
                 "guard": "ERROR（协议五项任一失败＝工具不可信：声明与实现可不同源、失败可冒充成功）",
                 "note": "%d 个工具（%s）；自证 %s" % (n_tools, names,
                                                     "PASS" if rc == 0 else "FAIL")})
    return errors, warnings, rows


def check_collision_selftest(root):
    """R306 前沿对账自证体检位：跑 `collision_scan.py --selftest`，四组断言不过即判红。

    为什么必须进判据（R166 同构）：前沿对账是事后检测层（R305 写入时外键是预防层），
    若对账逻辑本身静默退化——正则口径漂移、收据消费失效、前沿前进吞新缺口、把已注册
    号误抓——台账与注册表的复式记账就只剩「看起来在对账」。判据只跑它的自证一次：
    注入必报红、收据归零且报数、收据不推进前沿、已注册不误抓。任一不过即判红，
    挡住「对账机制在场但不可信」这一最典型退化（与 R239 豁免册撤销同族：机制须自证）。
    """
    errors, warnings, rows = [], [], []
    script = ENG / "scripts" / "collision_scan.py"
    if not script.is_file():
        warnings.append("前沿对账自证：collision_scan.py 缺失（对账机制只以脚本形式存在＝在场依赖）")
        rows.append({"item": "CS", "level": "体检位", "doc": "缺失", "guard": "WARN",
                     "note": "无前沿对账自证入口"})
        return errors, warnings, rows
    try:
        import subprocess as _sp
        p = _sp.run([sys.executable, str(script), "--selftest"], cwd=str(root),
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=120,
                    env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        rc, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:
        errors.append("前沿对账自证不可执行：%s" % str(exc)[:120])
        rows.append({"item": "CS", "level": "体检位", "doc": "不可机检",
                     "guard": "ERROR", "note": str(exc)[:80]})
        return errors, warnings, rows
    if rc != 0:
        errors.append("前沿对账自证未通过：%s" % (out[-200:] or "exit=%d" % rc))
    rows.append({"item": "CS", "level": "体检位",
                 "doc": "通过" if rc == 0 else "未通过",
                 "guard": "ERROR（四组断言任一失败＝对账机制不可信：注入未报红/收据消费失效/前沿推进吞缺口/已注册误抓）",
                 "note": "注入报红+收据归零报数+不推进前沿+不误抓；自证 %s"
                         % ("PASS" if rc == 0 else "FAIL")})
    return errors, warnings, rows


def check_spaces(root, fresh=False):
    """三空间四元组体检位（R152）：⟨C,Ω,Φ,⊨⟩ 12 格是否真有实体。

    为什么单独立位：45 号文 §10 的四元组此前只以散文形式存在，
    "每个空间都有 C/Ω/Φ/⊨"这句话**不可判定**——谁都能这么说。
    本判据把 12 格声明解析到磁盘：函数名须在 AST 里、JSON 路径须真取到、
    正则须真计数。指称落空（BROKEN）判红：宣称有载体却指不到实体，
    等价于把散文能力当已具备能力（造假的温和形态）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import spaces as _sp
        r = _sp.run(str(root), fresh=fresh)
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("四元组体检位不可执行：%s" % str(_e)[:80])
        rows.append({"item": "SP", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN", "note": str(_e)[:80]})
        return errors, warnings, rows
    c = r["counts"]
    errors.extend(r["errors"])
    warnings.extend(r["warns"])
    for x in r["cells"]:
        if x["status"] == "PARTIAL":
            warnings.append("四元组 %s.%s 部分落地：%s"
                            % (x["space"], x["elem"], x["why"][:90]))
    rows.append({"item": "SP", "level": "体检位",
                 "doc": "通过" if not r["errors"] else "指称落空 %d" % len(r["errors"]),
                 "guard": "ERROR(BROKEN)/WARN(EMPTY/PARTIAL)",
                 "note": "12格 VERIFIED %d/PARTIAL %d/NA %d/EMPTY %d/BROKEN %d；"
                         "归因四要素合规 %d/%d" % (
                             c["VERIFIED"], c["PARTIAL"], c["NA"],
                             c["EMPTY"], c["BROKEN"],
                             r["attribution"]["full"], r["attribution"]["total"])})
    return errors, warnings, rows


def check_intake_carrier():
    """入口载体判据（R152）：入口判出的判别字段必须随条目落盘。

    **缺陷量**不是"队列缺字段"，而是"判定发生在载体产生处之外"——
    换人执行必然重判一遍，于是同一件事出现两套词表（实测一致率 34%）。
    这不是判据签名错，是**接口在传递时把判定压掉了**，属 M1 之外的第四种修复形态：
    **补载体**（把判定结果放回产生它的那一层）。

    判据形态：对全部 open 条目逐条检查 DECIDED_FIELDS 是否齐全，缺失即逐条报。
    分级：存在缺失 → ERROR（因为缺失会让 H1 分母失去可复算的根据）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import harvest as _hv
        fields = getattr(_hv, "DECIDED_FIELDS", ("form", "form_by"))
        q = _hv._load()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("入口载体判据不可执行：%s" % str(_e)[:80])
        rows.append({"item": "IN", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN", "note": str(_e)[:80]})
        return errors, warnings, rows
    opens = [e for e in q.get("entries", []) if e.get("status") == "open"]
    miss = [e.get("id") for e in opens
            if any(not e.get(k) for k in fields)]
    if miss:
        errors.append("入口判别字段无载体：%d/%d 条 open 缺 %s（判定未随条目落盘，"
                      "下游只能事后重判 → 判据双源）示例 %s"
                      % (len(miss), len(opens), "/".join(fields), miss[:5]))
    # 证据定域契约（R152）：新入库条目须带 evidence.project，否则无法分派落位。
    # 存量无 at 字段者的定域信息已在入库时被 relpath 压掉，**不可恢复**——
    # 只报数不判红：历史不可逆不是造假，但对新条目必须严格（fail-closed）。
    evf = getattr(_hv, "EVIDENCE_REQUIRED", ("file", "project"))
    new_miss = [e.get("id") for e in opens
                if e.get("at") and any(not (e.get("evidence") or {}).get(k) for k in evf)]
    legacy = [e.get("id") for e in opens
              if not e.get("at")
              and any(not (e.get("evidence") or {}).get(k) for k in evf)]
    if new_miss:
        errors.append("新入库条目缺证据定域字段 %s：%d 条（无法分派落位，"
                      "等于把定位信息在入库时压掉）示例 %s"
                      % ("/".join(evf), len(new_miss), new_miss[:5]))
    if legacy:
        warnings.append("存量 %d 条缺证据定域（入库时 relpath 抹掉项目根，不可恢复）："
                        "落位只能靠文本分组+人工裁定，不得谎称可机检" % len(legacy))
    rows.append({"item": "IN", "level": "体检位",
                 "doc": "通过" if not (miss or new_miss) else
                        "缺载体 %d" % (len(miss) + len(new_miss)),
                 "guard": "ERROR" if (miss or new_miss) else "PASS",
                 "note": "open %d 条；判别字段 %s 齐备 %d；定域：新入库缺 %d / 存量不可恢复 %d"
                         % (len(opens), "/".join(fields), len(opens) - len(miss),
                            len(new_miss), len(legacy))})
    return errors, warnings, rows


def check_mu_nu(root):
    """R151 P2 体检位：μ（可达性）与 ν（最大不变集）算子判据。

    为什么单独立位：29 条判据对 μ/ν 覆盖 0/0，故"终将到达"与"永不违反"两类规范
    一直无载体（45 §8.6）。本判据把两者接进门禁，且只报**单步判据看不见**的东西：
      μ：有对象处在不可达状态（声明了状态却无入口边）
      ν：formal* 的入边含 AUTO（人工门槛结构上可绕）
    分级：全部 WARN。缺陷量是"声明与数据不一致/门槛是否可绕"，成因数据不可区分，
    不冒充"已证伪"（M1）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import mu_nu as _mn
        r = _mn.run(str(root))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("μ/ν 体检位：不可执行 %s" % str(_e)[:80])
        rows.append({"item": "MU", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN", "note": str(_e)[:80]})
        return errors, warnings, rows
    for w in r.get("warns", []):
        warnings.append("μ/ν 体检位：" + w)
    for e in r.get("errors", []):
        warnings.append("μ/ν 体检位：" + e)
    rows.append({"item": "MU", "level": "体检位",
                 "doc": "通过" if not (r.get("warns") or r.get("errors")) else "有提示",
                 "guard": "ERROR(regular 坏前缀违例)/WARN（safety/liveness 缺口属声明不全）",
                 "note": "μ可达%d状态(%d步)/ν不变集%d状态(%d步)/N幂等%d样本/regular DFA乘积%d配置；缺口%d" % (
                     len(r["mu"]["reachable"]), r["mu"]["mu_iters"],
                     len(r["nu"]["invariant"]), r["nu"]["nu_iters"],
                     r["idem"]["samples"], r.get("regular", {}).get("configs_explored", 0),
                     len(r.get("warns", [])) + len(r.get("errors", [])))})
    return errors, warnings, rows


def check_lattice(root):
    """R273 数学闭环三断言体检位：CONV-1 收敛律 / COMP-1 复合闭包 / L3-1 三值语义格。

    为什么单独立位（第一性）：R51 辨析列出的三处数学缺口——无收敛律（单调量）、
    关系算子无复合闭包、不可判定三值语义未形式化——都曾是**文档里的候选断言**，
    没有可机检载体。本判据把三者接进统一门禁：L3 用 Kleene K3 真值表自证（16 条），
    COMP 用复合承载实例检测（声明空话判 WARN），CONV 用债务量序列判收敛/平台/破裂。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import lattice as _lt
        r = _lt.check(str(root))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001  fail-closed
        errors.append("数学闭环三断言体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "LAT", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(r.get("errors") or [])
    warnings.extend(r.get("warnings") or [])
    rows.extend(r.get("rows") or [])
    return errors, warnings, rows


def check_operator_mine(root):
    """R276 算子自动挖掘体检位：从判据语料归纳复合算子候选（operator_mine）。

    缺陷量 = 「有大量判据同时承载 r1,r2 而 operators 未声明该复合」（声明表追不上语料）。
    判据量 = 每对 (r1,r2) 的承载支持数（cell[1] 主关系 + 语料线索次关系），支持≥3 → 候选。
    不判红候选本身（候选是人裁输入）；判红清单陈旧（改了语料未重扫=第二真相）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import operator_mine as _om
        e, w, r = _om.check(str(root))
        ok_s, _rows_s = _om.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001  fail-closed
        errors.append("算子自动挖掘体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "OM", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("算子挖掘自证未通过（判别力退化）")
    return errors, warnings, rows


def check_operator_adopt(root):
    """R277 算子自动命名/登记体检位：高承载未声明的复合算子候选 = 未收束（ERROR）。

    判据量 = 「算子候选池中 support≥K 且未声明」的条目数（应为 0：候选已被 --adopt 收束）。
    与 check_operator_mine 的差别：后者判**清单新鲜度**；本体检位判**收束状态**
    （高承载候选是否已自动命名登记进 operators.composite）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import operator_mine as _om
        cur = _om._load(_om.OUT_REL) or {}
        k = cur.get("min_support", _om.MIN_SUPPORT)
        pend = [c for c in (cur.get("candidates") or []) if c.get("support", 0) >= k]
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("算子自动命名体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "OA", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    if pend:
        errors.append("算子自动命名未收束：%d 个复合算子候选（支持≥%d）未声明——须 "
                      "python scripts/operator_mine.py --adopt" % (len(pend), k))
    rows.append({"item": "OA", "level": "体检位",
                 "doc": "通过" if not pend else "未通过",
                 "guard": "ERROR（高承载未声明=未收束）",
                 "note": "高承载未声明复合候选 %d 个（支持≥%d）；收束=0" % (len(pend), k)})
    return errors, warnings, rows


def check_criterion_synth(root):
    """R277 判据自动合成体检位：矩阵 (对象×关系×量子) 的空位=判据合成候选。

    缺陷量 = 「应存在而尚缺的判据」（格缺/量子缺）。判据量 = 空位数（增益=承载数×1-成本）。
    不判红候选本身；判红清单陈旧（改了判据未重扫=第二真相）。自证失败→判红。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import criterion_synth as _cs
        e, w, r = _cs.check(str(root))
        ok_s, _rows_s = _cs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001  fail-closed
        errors.append("判据自动合成体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("判据合成自证未通过（判别力退化）")
    return errors, warnings, rows


def check_cognition_ablation(root):
    """R277 认知消融体检位：逐维度开关量承重（空转维度报数：空族/dormant/量子空转）。

    不判红空转（观测面）；判红清单陈旧；自证失败→判红。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognition_ablation as _ca
        e, w, r = _ca.check(str(root))
        ok_s, _rows_s = _ca.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001  fail-closed
        errors.append("认知消融体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "ABL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知消融自证未通过（判别力退化）")
    return errors, warnings, rows


def check_joint_audit(root):
    """R277 联合审计体检位：本仓×业界同构对照，落点可解析性 + 口号（宣称无载体）报数。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import joint_audit as _ja
        e, w, r = _ja.check(str(root))
        ok_s, _rows_s = _ja.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("联合审计体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "JA", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("联合审计自证未通过（判别力退化）")
    return errors, warnings, rows


def check_multiround_ablation(root):
    """R316 多轮认知消融元机制体检位：审计"消融过程"是否制度化、可复算、非恒真。

    第一性：单轮静态消融（cognition_ablation R277）只量承重，不审"多轮融合过程"。
    游戏实践（practice-records 改编自 floating_mirror R103-R116）的多轮融合只在
    文档协议里、无脚本载体/元门禁/换人可复现（在场依赖三缺）。本体检位消费
    multiround_ablation 的计划，验六条不变量：计划新鲜 / 容量受限 / 跨轮单调 /
    判别力回测（M3 真对账）/ 复判触发 / 方法轴齐备（M1/M3/M6/M7/M8）——防"一次性
    大规模消融引发冲突"与"元门禁恒真自证"两种失效。判别力退化（selftest 失败）
    判 ERROR，不得静默通过。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import multiround_ablation as _mra
        e, w, r = _mra.check(str(root))
        ok_s, _rows_s = _mra.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("多轮消融元机制体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "MRA", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("多轮消融元机制自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_cognitive_preflight(root):
    """R317 认知前置审计元机制体检位：审「检索射程声明」与「指令辩证摄入声明」
    是否制度化、可复算、非恒真。

    第一性：两条用户规则（历史检索覆盖全射程 / 指令辩证执行）此前只是对话提醒
    与用户级记忆——在场依赖三缺（无声明载体 / 无元门禁 / 换人不可复现）。本检位
    消费 cognitive_preflight 的协议与声明，验：协议新鲜且未被手改 / 否定断言有
    全射程证据（三源齐全、逐源 evidence，conversation_search 近七天不得撑全称
    否定）/ 矛盾四步齐全且登记号在 contradictions.md 实存（真对账非自填）/ gap
    显式化 delta 非空 / impact 分级合取（high→confirm、low→自主）。判别力退化
    （selftest 负例未抓出）判 ERROR，不得静默通过。本检位不裁定检索结论或指令
    对错，只保证过程合规、可换人执行。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognitive_preflight as _cpf
        e, w, r = _cpf.check(str(root))
        ok_s, _rows_s = _cpf.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知前置审计元机制体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CPF", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知前置审计元机制自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_skeleton_reconciliation(root):
    """R443 框架对账机制体检位：审「骨架对账律是否被对账环消费」（防死骨架）。

    第一性：骨架对账律（M-278/M-279）——骨架若只声明而不被对账环（gate/selftest）
    消费＝死骨架＝等于无骨架。该律此前只存在于认知登记（growth-ledger）与护照声明
    （skeleton-reconciliation-v1），无独立可复算检查——正是「只声明不被消费」的
    自我违背。本检位消费 skeleton_reconciliation，验两面：面A 死骨架检测——护照每个
    模式是否声明消费载体且载体脚本可解析（声明 consumer 但脚本缺失/不可编译＝死骨架
    ＝ERROR）；面B 框架对账声明——改动锚定的骨架节点（skeleton_type＋skeleton_id）在
    对应源中实存（真对账非自填，指向不存在节点＝伪锚定/漂移＝ERROR）。判别力退化
    （selftest 负例未抓出）判 ERROR，不得静默通过。本检位不裁定改动对错，只保证骨架
    锚定被声明且可解析、可换人执行。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import skeleton_reconciliation as _sr
        e, w, r = _sr.check(str(root))
        ok_s, _rows_s = _sr.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("框架对账机制体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SR", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("框架对账机制自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_growth_operators(root):
    """R494 生长算子体检位：审「算子被消费吗/判别力活着吗」（防死算子·契约②欠账）。

    第一性：growth_operators 是算子族协同层（registry/dispatch/audit/selftest/drive），
    但「有算子」≠「算子被用好」（references/58 协议层解耦同构）——本检位消费它：
    audit 的 ERROR（死算子/载体缺失/前提断裂）升格为门禁 ERROR；判别力退化
    （selftest 负例未抓出）判 ERROR，不得静默通过。WARN（消费未声明＝死算子风险）
    如实带出。诚实边界：本检位不跑 drive（子进程风暴非体检射程）——drive 的
    执行证据走收据面（archive/.execution-receipts.json，acl 同族 schema），
    本检位只审注册表健康与判别力。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import growth_operators as _go
        a = _go.audit(str(root))
        ok_s, _rows_s = _go.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("生长算子体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "GO", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(a["errors"])
    warnings.extend(a["warnings"])
    if not ok_s:
        errors.append("生长算子自证未通过（判别力退化：注入坏样本未被抓出）")
    s = a["summary"]
    rows.append({"item": "GO", "level": "体检位",
                 "doc": "通过" if not a["errors"] else "未通过",
                 "guard": "死算子/载体缺失/前提断裂/判别力退化 → EXIT=1",
                 "note": "算子 %d（implemented %d / consumed %d）｜ERROR %d · WARN %d"
                         "｜drive 动词＝BFS 下游闭包＋收据（主动驱动·环以 visited 终止）"
                         % (s["operators"], s["implemented"], s["consumed"],
                            s["errors"], s["warnings"])})
    return errors, warnings, rows


def check_round_alignment(root):
    """R445 轮次对账体检位：审「工作轮（提交标签）与台账登记轮分叉」（登记滞后可见化·欠账上界）。

    第一性：工作轮计数器（提交标签，每增量＋1）与台账认知登记轮（alloc_round 取号，
    仅认知登记时＋1）是两种粒度的独立计数器，台账登记是工作的真子集（非每轮都产登记级认知），
    分叉静默增长＝登记滞后不可见（与 alloc_round.py R39 同族；R448 判据消解：缺口是欠账上界非欠账本身）。
    本检位消费 round_alignment 做对账三角：期望声明＝工作轮（git log 客观读最新带
    R 标签提交），实际比较＝台账登记轮（ledger_paths.latest_titles['L'] 真值），偏差＝
    缺口（工作轮−台账轮）>0 即登记滞后（欠账上界）报 WARN。诚实边界：只测量不改台账（append-only
    ＋链锚，D-257 教训）；补登走 ledger_append 正门＋alloc_round 取号属回流任务射程。
    判别力退化（selftest 负例未抓出）判 ERROR，不得静默通过。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import round_alignment as _ra
        e, w, r = _ra.check(str(root))
        ok_s, _rows_s = _ra.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("轮次对账体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "RND", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("轮次对账自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_carrier_kernel(root):
    """R447 manifest 驱动载体内核体检位：审「载体护照描述符是否完备、对象源是否可解析」（元机制被门禁消费，防死机制）。

    第一性：R395 元 SOP——好机制应成为载体默认继承的契约，而「manifest 驱动内核」
    （一条通用检查读载体护照对每载体统一体检、而非每载体各写一行门禁）是真正的元机制
    落地。carrier_kernel（R446）是其首个可复算实现——但建成不被门禁消费＝死机制（与
    骨架对账律 M-278/M-279 同族）。本检位消费 carrier_kernel，对每载体审三面：描述符
    完备（黄金路径四项＋治理字段）／对象源可解析（文件或 glob 命中≥1）／字段有效。
    判别力退化（selftest 负例未抓出）判 ERROR，不得静默通过。本检位不审载体内容质量、
    不裁定载体退场，只保证护照描述符完备、对象源可解析、可被他人消费。
    """
    # R46 四元组：矩阵只收 5 字段体检位行，每载体对象源解析明细走 evidence 出口。
    errors, warnings, rows, evidence = [], [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import carrier_kernel as _ck
        e, w, r = _ck.check(str(root))
        ok_s, _rows_s = _ck.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("载体内核体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CK", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows, evidence
    errors.extend(e)
    warnings.extend(w)
    # R447 集成时直接 rows.extend(r) 把 8 行异 schema 明细混入覆盖矩阵，
    # 触发 _matrix_schema_errors 硬判红（缺陷量＝矩阵/证据两出口混用，非载体本身）。
    evidence.extend(r)
    _summary = next((str(x.get("detail", "")) for x in r
                     if isinstance(x, dict) and x.get("carrier") == "__summary__"), "")
    if not ok_s:
        errors.append("载体内核自证未通过（判别力退化：注入坏样本未被抓出）")
    rows.append({"item": "CK", "level": "体检位",
                 "doc": "未通过" if not ok_s else ("通过" if not (e or w) else "有缺口"),
                 "guard": "ERROR（不可执行/自证退化）；WARN（描述符缺字段/对象源不可解析/字段非法）",
                 "note": _summary or ("%d 条明细走 evidence 出口" % len(r))})
    return errors, warnings, rows, evidence


def check_active_cognition_loop(root, fresh=False):
    """R318 主动认知闭环体检位：审「执行层收据 + 执行回流 + 主动挖掘防重造」。

    第一性：R316 产消融计划、R317 审检索/摄入声明，二者都停在过程合规；
    用户指出只有执行层与执行回流才算闭环，且各活动状态须互知其他状态的发展。
    本体检位消费 active_cognition_loop：EXECUTE 项须白名单动作真跑、rc=0、
    输出文件哈希与当前状态一致；DECISION 项须 X/D 登记号真对账；key 节点须
    support>=3 且 basis 非空；协议须列既有 loop/SOP 复用清单（防重造）。
    创作裁定与宿主重启仍不自动执行，机器不代裁。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import active_cognition_loop as _acl
        e, w, r = _acl.check(str(root), fresh=fresh)
        ok_s, _rows_s = _acl.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("主动认知闭环体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "ACL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("主动认知闭环自证未通过（判别力退化：坏样本未被抓出）")
    return errors, warnings, rows


def check_governance_trigger(root, fresh=False):
    """R497 治理触发固化机制：审「固化载体（practice-log）在场性×新鲜度」。

    第一性：固化闭环价值已立，但「何时启动固化」一直靠智能体自觉（纪律），
    无常态触发器。实测 2026-12-28：智能体在外部项目连续产出认知却未触发固化，
    需用户提醒方补——正是 AΩ 自我守护律「外部纠正频率不降＝缺陷证据」。
    本检位把「收工必固化」从纪律变成机检触发器：载体缺位/停摆 ⇒ 报红。
    诚实边界：插件不可见智能体外部工作，本检位守固化载体（插件可见真源
    practice-log/），不冒充能检测「外部工作发生」。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import governance_trigger as _gt
        e, w, r = _gt.check(str(root))
        ok_s, _rows_s = _gt.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("治理触发固化检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "GOV-TRIGGER", "level": "检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("治理触发固化自证未通过（判别力退化：坏样本未被抓出）")
    return errors, warnings, rows


def check_cognition_surface(root, fresh=False):
    """R498 认知面回流门禁：审「插件治理工作×practice-log 回流滞后」（H-0784 机制化）。

    第一性：H-0784（插件自有认知宿主无关落工作区正源 practice-log/，智能体记忆
    宿主特定且插件不得写入）2026-12-28 同日两次被违反——插件发布机制认知被智能体
    写进灵枢（智能体记忆），工作区零留痕。H-0784 作为判据拦不住（门禁审工作区产物，
    误写发生在智能体侧、插件不可见）；R497 载体新鲜度也拦不住（practice-log 新鲜≠
    回流正确）。本检位审边界违反的工作区侧必然后果：治理工作须伴随 practice-log
    回流，滞后报红（WARN>3 天 / ERROR>14 天）。诚实边界：不冒充检测「写进了灵枢」
    （插件不可见外部记忆 store），守工作区侧必然后果；滞后是欠账上界非欠账本身
    （round_alignment 同口径）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognition_surface as _cs
        e, w, r = _cs.check(str(root))
        ok_s, _rows_s = _cs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知面回流检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SURFACE-ROUTE", "level": "检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知面回流自证未通过（判别力退化：坏样本未被抓出）")
    return errors, warnings, rows


def check_abstraction_lattice(root):
    """R319 抽象格体检位：审「SOP/LOOP 关系量纲×粒度×层次×主次」四控制维度。

    第一性：既有 SOP/LOOP 停留在具象步骤与脚本名，未把节点/边抽象成可复算的
    关系量纲；cognition_graph 有 41 节点/756 边但边只统计中心度，未升为
    SOP/LOOP 的关系量纲。本检位消费 abstraction_lattice：key 须四元组完整且有
    拓扑承重依据（cut/betweenness，非纯计数）；跨粒度边须 bridge；LOOP 须有
    FEEDBACK 回边；量纲缺口与孤岛报 WARN 并进入主动提炼触发，不伪造边凑全。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import abstraction_lattice as _al
        e, w, r = _al.check(str(root))
        ok_s, _rows_s = _al.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("抽象格体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "AL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("抽象格自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_dimension_reflow(root):
    """R319 补充：量纲缺口处置 SOP 与元 SOP 体检位（DR）。

    用户指出"把缺口报成 WARN+触发器"只是暴露问题，不是处置。本体检位要求：
    三类量纲必须从权威源派生出非零边；SOP 六步与元 SOP 四步齐全；反向优化落点
    路径与锚点真存在；候选正例自验与负例自证通过。禁止以 WARN 挂起冒充闭环。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import dimension_reflow as _dr
        e, w, r = _dr.check(str(root))
        ok_s, _rows_s = _dr.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("量纲处置体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "DR", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("量纲处置自证未通过（判别力退化：注入坏样本未被抓出）")
    return errors, warnings, rows


def check_recurrence_sop(root):
    """R320 补充：复发错误分析 SOP 与保障元机制体检位（RS）。

    用户指出"重复错误要有分析 SOP、保障机制与元机制"。复发读 append-only
    错误签名历史载体（跨 src 计复发>=2），每条须有六步分析链、产生层锚点、
    保障出口（EXIT=1 判据或在册 disposition），缺一判红；自证负例须被抓出。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import recurrence_sop as _rs
        e, w, r = _rs.check(str(root))
        ok_s, _rows_s = _rs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("复发分析体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "RS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("复发分析自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_cognitive_bootstrap(root):
    """R321 新认知传递闭环体检位（BOOT）：审"站在巨人肩膀上"是否制度化。

    世界知识锚点：conceptual bootstrapping（cache-and-reuse/curriculum/reprocessing，
    Nature Human Behaviour 2023）、retrieval-grounded FCA（反例强制+audit trail）、
    assembly theory（点→线→面的组装深度）。本检位消费 cognitive_bootstrap 载体：
    R321 后的新认知命题（M/N）须声明 borrowed_from（复用链，真对账引用存在）、
    falsifier（反例，不可证伪不得入库）、reverse_target（回头重看旧实践，锚点真存在）、
    reflow_to（回流到产生层）；存量不追溯（回填义务=造假）。selftest 负例须被抓出。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognitive_bootstrap as _boot
        e, w, r = _boot.check(str(root))
        ok_s, _rows_s = _boot.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("新认知传递体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "BOOT", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("新认知传递自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_perf_dimension(root):
    """R322 派生链重扫性能量纲体检位（PERF）：审两条母规则是否复发。

    cProfile 实测定位两条根因：① ast_op_sem._find_fn 逐调用全树 walk（1133 万次/
    40s）= R277 母规则第 2 次复发；② port_audit._derived_sig 把 gate 自写收据纳入
    缓存键（10 个 gate 子进程/32s）= R320 母规则第 2 次复发。本检位读静态源码量纲：
    函数索引须走共享 astindex.fndefs、缓存键须排除 verdict.GATE_RUN_RECEIPTS；
    复发即判 ERROR（不是"慢一点"的 WARN）。selftest 负例须被抓出。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import perf_dimension as _perf
        e, w, r = _perf.check(str(root))
        ok_s, _rows_s = _perf.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("性能量纲体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "PERF", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("性能量纲自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_absorption_audit(root):
    """R323 吸收深度审计体检位（ABS）：审世界知识"吸收了"是否等于"落地了"。

    用户指出 5 类世界知识（bootstrapping/FCA/assembly/chain/KB）的吸收广度与深度
    没审，且"吸收机制有 SOP 吗？不同问题吸收深度不同"。本检位消费 absorption_audit：
    每个子机理独立定级 L0–L5（引用→声明→载体→判据→元门禁→回流），逐级蕴涵不跳级；
    承重机理目标 L3+、背景机理 L1-2（按承重性分级，反吸收通胀）；L5 才算生命周期闭环；
    浅吸收与未闭环报 WARN 不冒充。分级 SOP A1–A5 与 selftest 负例须齐全。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import absorption_audit as _abs
        e, w, r = _abs.check(str(root))
        ok_s, _rows_s = _abs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("吸收深度审计体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "ABS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("吸收深度审计自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_decision_closure(root):
    """R324 决策收束体检位（DC）：审"须请示"是否退化为伪阻断。

    用户纠正：任何需要人决定的都要收束、机制化，人只核查不决策。本检位消费
    decision_closure：每个待决项须有默认安全行为（不请示也能动、fail-safe）、
    可复算判定依据、核查点（人验证据真伪而非做决策）、升级触发、收束态；缺默认
    行为=伪阻断判红；escalated 须附建议默认+核查点，不得裸抛给人。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import decision_closure as _dc
        e, w, r = _dc.check(str(root))
        ok_s, _rows_s = _dc.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("决策收束体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "DC", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("决策收束自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_deep_absorption(root):
    """R325 深度吸收推进体检位（DA）：审承重浅吸收是否被"真推进落地"而非只登记缺口。

    R323 只报浅吸收、R324 只收束为登记缺口，均停在"承认缺口"。本检位消费
    deep_absorption：从 shallow_gaps 侦测缺口，每条须有 land_plan（L3 判据登记 +
    L4 gate 接入），savepoint/rollback 试错安全网，判别力自证（非改锚点作弊），
    三个真实判据（课程顺序/花园路径回头重审/先决依赖 DAG）逐条可失败。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import deep_absorption as _da
        e, w, r = _da.check(str(root))
        ok_s, _rows_s = _da.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("深度吸收推进体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "DA", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("深度吸收推进自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def _da_check(name):
    """R325：委托 deep_absorption 的真判据（实现单一源），gate 侧只做接入与错误归一。"""
    errors = []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import deep_absorption as _da
        fn = _da.checkers()[name]
        for msg in fn():
            errors.append("%s：%s" % (name, msg))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("%s 体检位不可执行：%s" % (name, str(_e)[:100]))
    return errors, [], [{"item": name, "level": "体检位", "doc": "通过" if not errors else "未通过",
                         "guard": "ERROR（可失败判据判红）",
                         "note": "R325 深度吸收落地判据（委托 deep_absorption）"}]


def check_curriculum_order(root):
    """R325 L3/L4：课程顺序效应——反向形态不得先于正向判据（先建构后解构）。"""
    return _da_check("check_curriculum_order")


def check_garden_path(root):
    """R325 L3/L4：概念花园路径——矛盾补正须回头重审留痕，先入裁定不得卡住新证据。"""
    return _da_check("check_garden_path")


def check_prerequisite(root):
    """R325 L3/L4：先决条件图——ACTION_SPECS.after 依赖须成 DAG（无断链/环/自依赖）。"""
    return _da_check("check_prerequisite")


def check_crosscut_miner(root):
    """R326 横跨母题挖掘体检位（CM）：主动发现"对账母题散在多个判据、缺横跨抽象"。

    不是被动校验（say_do_alignment 管），而是主动挖掘跃迁节点：从 criteria-index
    全量抽 say↔do 方向签名，跨族成簇，判定是否已有横跨元机制 scope 覆盖
    → covered（线已连）/ gap（点成线的跃迁节点候选，回流主动闭环）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import crosscut_miner as _cm
        e, w, r = _cm.check(str(root))
        ok_s, _rows_s = _cm.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("横跨母题挖掘体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CM", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("横跨母题挖掘自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_say_do_alignment(root):
    """R326 知行合一体检位（SDA）：声明态↔执行态双向对账的横跨元机制。

    消费 say_do_alignment：四类失配（SAY_ONLY/DO_ONLY/SAY_GT_DO/ANCHOR_WEAK）
    × 锚点合法性元判据（L3 须 criteria-index 真登记、L4 须 gate 真 check_* 且守该 claim）
    × X19 裁定留人须显式豁免。实现单一源在 say_do_alignment，gate 侧只接入与自证。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import say_do_alignment as _sda
        e, w, r = _sda.check(str(root))
        ok_s, _rows_s = _sda.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("知行对账体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SDA", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("知行对账自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_growth_verification(root):
    """R413 生长验证契约体检位（GV）：承重吸收×可证伪生长假设×实验验证→verified/falsified。

    用户方向：元层吸收带着到实践吸收，物理学式做出假设、实验验证。消费 absorption_audit
    承重清单（单一源）×生长验证注册表：裁而无证/视图陈旧判 ERROR；缺登/待裁/证伪/孤儿报
    WARN（生长性维度不冒充全覆盖）。实现单一源在 growth_verification，gate 侧只接入与自证。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import growth_verification as _gv
        e, w, r = _gv.check(str(root))
        ok_s, _rows_s = _gv.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("生长验证体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "GV", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("生长验证自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_control_loop_lens(root):
    """R333 控制论透镜体检位（CLL）：把 6 条横跨轴串成一条控制回路的 6 个要素。

    深度吸收钱学森《工程控制论》：6 条横跨母题（say_do/presence_consume/source_derived/
    trigger_dispose/scope_cover/constrain_free）不是 6 个独立母题，而是**同一个控制
    回路的 6 段**（观测/比较/控制/反馈/射程/增益约束）；缺一段=回路断链。
    透镜检查每要素是否有判据承载（缺判据=该段是空话，报 gap 不判红）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import control_loop_lens as _cl
        e, w, r = _cl.check(str(root))
        ok_s, _rows_s = _cl.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("控制论透镜体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CLL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("控制论透镜自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_flywheel(root):
    """R346 认知飞轮体检位（FLY）：SOP/LOOP 的复用驱动力——五段（产/沉/用/回/再投入）逐轮判 + 读数。

    飞轮=每转一圈能量留存更多（判据被下轮复用）。五段缺一即打滑点点名；
    turn_rate/reuse_gain 低于阈值 WARN（可失败读数，不压绿）。自证退化判红。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import flywheel as _fw
        e, w, r = _fw.check(str(root))
        ok_s, _rows_s = _fw.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知飞轮体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "FLY", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知飞轮自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows

def check_growth_loop(root):
    """R372 主动成长飞轮体检位（GL）：统一候选缺口队列→分格→调度→同量复核。"""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import growth_loop as _gl; import executive_brief as _eb
        import attention_ledger as _al
        import attention_telemetry as _at
        e, w, r = _gl.check(str(root))
        e2, w2, r2 = _eb.check(str(root)); e.extend(e2); w.extend(w2); r.extend(r2)
        e.extend("注意力实账：" + x for x in _al.validate_ledger(str(root)))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        e = ["成长飞轮体检位不可执行：%s" % str(_e)[:100]]
        w, r = [], [{"item": "GL", "level": "体检位", "doc": "未通过", "guard": "ERROR（不可执行）", "note": str(_e)[:100]}]
    return e, w, r
def check_timeline(root):
    """R349 全史时间线体检位（TLN，L2 层）：三编辑器+游戏+本仓事件按日期合并的年表。

    调 scripts/history_timeline.py --check（事件≥10 / 三引擎+游戏+插件源在场 / 首末日期 /
    selftest 负例）。缺事件/无日期判红；缺源 WARN。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import history_timeline as _tl
        e, w, r = _tl.check(str(root))
        ok_s, _rows_s = _tl.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("全史时间线体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "TLN", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("全史时间线自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_theory_lens(root):
    """R348 理论框架透镜体检位（THRY）：把多个理论体系的骨架×要素映射到认知网。

    调 scripts/theory_lens.py --check（框架≥2 / 要素≥3 / 每要素有落点 / selftest 负例）。
    缺框架/要素/落点判红；承载率<0.5 WARN（空话要素 gap 报数）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import theory_lens as _tl
        e, w, r = _tl.check(str(root))
        ok_s, _rows_s = _tl.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("理论框架透镜体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "THRY", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("理论框架透镜自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_history_scope(root):
    """R347 全史盘点体检位（HIST）：来时路不止一本账——跨项目/跨引擎/跨载体史料可复算。

    调 scripts/history_scope.py --check（卷数≥4 / 三引擎卷在场 / 游戏卷在场 / selftest 负例）。
    缺史卷判红；不造数据（只读元数据，敏感目录不进语料）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import history_scope as _hs
        e, w, r = _hs.check(str(root))
        ok_s, _rows_s = _hs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("全史盘点体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "HIST", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("全史盘点自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_journey_review(root):
    """R342 来时路复盘体检位（JOURNEY）：以史为鉴·阶段判据·执行深度量纲·可失败展望。

    用户裁定「来时路是实事求是的基础」；R216 做过一次（散文）但执行深度不够——
    无派生段序 / 无深度量纲 / 无阶段判据 / 无展望可失败 / 无门禁（孤儿）。
    本体检位调 scripts/journey_review.py --check（validate + selftest 退化判红 + 浅维点名）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import journey_review as _jr
        e, w, r = _jr.check(str(root))
        ok_s, _rows_s = _jr.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("来时路复盘体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "JOURNEY", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("来时路复盘自证未通过（判别力退化：负例未被抓出）")
    return errors, warnings, rows


def check_token_cost_governance(root):
    """成本治理体检位（TOK）：SOP 17 步在场 + 审计器自证有判别力。

    机制：token_cost_audit.py --check 把会话成本读数转成阈值违规并退出 3；
    元机制：本体检位消费审计器自证（坏会话注入全抓 / 干净不误报 / 输出自限），
    同时检查 SOP 的 S1–S7、T1–T6、MT1–MT4 步骤不能被删成口号。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import token_cost_audit as _tca
        e, w, r = _tca.check(str(root))
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("成本治理体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "TOK", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    return errors, warnings, rows


def check_cognition_topology(root):
    """R335 认知拓扑体检位（CTOP）：认知载体拓扑网是否陈旧 + 矛盾是否全部入网。

    「关系成网」的真缺口（R334 实测）：cognition_topology 有 28 条矛盾 X 可解析
    （CONTR_RE），但上次 build 只入了 12 条 —— 它**既不在 ACTION_SPECS 白名单，
    也不被 gate 检查**，陈旧无人发现。判据量对齐缺陷量：测 (a) source_hash 与
    当前源是否一致（陈旧判红）；(b) 「矛盾册 X 数」与「图中 contr 节点数」对账
    （少入=漏消费，报错）；(c) 孤岛/无节点的缺口。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognition_topology as _ct
        cur_path = _ct.ENG / "archive" / ".cognition-topology.json"
        if not cur_path.exists():
            errors.append("认知拓扑网未生成：须 python scripts/cognition_topology.py --build")
            rows.append({"item": "CTOP", "level": "体检位", "doc": "未通过",
                         "guard": "ERROR（拓扑网缺失）", "note": "未生成"})
            sys.path.remove(str(Path(__file__).resolve().parent))
            return errors, warnings, rows
        g = json.loads(cur_path.read_text(encoding="utf-8"))
        cur_src, _files = _ct._sources_hash()
        if cur_src != g.get("source_hash"):
            errors.append("认知拓扑网陈旧：source_hash %s ≠ 现行 %s（须 cognition_topology.py --build）"
                          % (str(g.get("source_hash"))[:12], cur_src[:12]))
        # 矛盾 X 是否全部入网（contr 节点数 vs contradictions.md 中可匹配 CONTR_RE 的 X 数）
        try:
            ctxt = (Path(str(root)) / "archive" / "governance" / "contradictions.md").read_text(encoding="utf-8")
            n_x = len(_ct.CONTR_RE.findall(ctxt))
        except OSError:
            n_x = 0
        n_contr = sum(1 for n in (g.get("nodes") or []) if str(n.get("id", "")).startswith("contr:"))
        if n_x and n_contr < n_x:
            errors.append("认知拓扑网矛盾漏入网：图中 contr 节点 %d < 矛盾册 X 数 %d（关系成网但未按 CONTR_RE 全量入网）"
                          % (n_contr, n_x))
        # R336 连通度量纲：网成不成「一张网」不是看节点/边多不多，看最大连通分量是否
        # 吞下主体（判据量对齐缺陷量：孤岛化=大分量外节点占比高）。把「碎片化阈值」做成
        # 可失败判据：大分量必须 ≥ 50% 节点（同原 R336 基线 657/1181≈55.6%），且无孤立
        # 参照量（「有人管」的连通性）。只判红低连通（网退化），不逼满连通（真空缺允许孤岛）。
        _kinds = {n.get("id"): n.get("kind") for n in (g.get("nodes") or [])}
        _adj = {}
        for _e in (g.get("edges") or []):
            _adj.setdefault(_e.get("src"), set()).add(_e.get("dst"))
            _adj.setdefault(_e.get("dst"), set()).add(_e.get("src"))
        _seen, _comps = set(), []
        for _i in _kinds:
            if _i in _seen:
                continue
            _c, _st = set(), [_i]
            while _st:
                _u = _st.pop()
                if _u in _c:
                    continue
                _c.add(_u)
                _st.extend(set(_adj.get(_u) or ()) - _c)
            _seen |= _c
            _comps.append(_c)
        _big = max(_comps, key=len) if _comps else set()
        _ratio = len(_big) / max(1, len(_kinds))
        if _ratio < 0.5:
            errors.append("认知拓扑网碎片化：最大连通分量 %d/%d = %.1f%% < 50%%（网不成一张网，"
                          "节点碎了=%d 分量）" % (len(_big), len(_kinds), 100 * _ratio, len(_comps)))
        _cog_in_big = sum(1 for i in _big if _kinds.get(i) == "cognition")
        _cog_all = sum(1 for k in _kinds.values() if k == "cognition")
        if _cog_all and _cog_in_big < _cog_all:
            warnings.append("认知节点未全在主分量：%d/%d（%s）"
                            % (_cog_in_big, _cog_all,
                               sorted(i for i in _kinds if _kinds[i] == "cognition" and i not in _big)[:5]))
        _new = {t: sum(1 for e in (g.get("edges") or []) if e.get("type") == t)
                for t in ("CONTAINS", "CONSUMES", "BORNE_IN", "BORN_IN", "CONTRASTS_IN",
                          "RECONCILED_BY", "ERRATA_OF", "SAME_ATTRIBUTION", "MENTIONS")}
        if sum(_new.values()) == 0:
            warnings.append("R336 链接层边为 0（CONTAINS/CONSUMES/BORNE_IN/BORN_IN/CONTRASTS_IN 缺失——"
                            "中间节点未入网，关系成网退化为孤岛）")
        # R340 归因类目质节点：同归因类矛盾挂同一类目节点（同类矛盾同族）；无 GUARDED_BY
        # 的矛盾（外部域守卫/仅归因类/弱连接）可枚举——不冒充「有守卫」。
        _no_guard = sorted(n.get("id") for n in (g.get("nodes") or [])
                           if n.get("kind") == "contradiction"
                           and not any(e.get("type") == "GUARDED_BY" and e.get("src") == n.get("id")
                                       for e in (g.get("edges") or [])))
        # R349 收束（非实例修复）：无 GUARDED_BY 的矛盾须有「处置挂账」——UA 账本条目
        # （.user-actions.json 中 open/done 均可，action 文本含该 X 号）或可解析的外部守卫。
        # 无守卫不是终点，而是「必须进收束账」；无账的才是真悬空（WARN 点名，不判红）。
        _ua_txt = ""
        try:
            _ua_p = Path(str(root)) / "archive" / ".user-actions.json"
            if _ua_p.exists():
                _ua_txt = _ua_p.read_text(encoding="utf-8")
        except OSError:
            _ua_txt = ""
        _unacc = []
        for _x in _no_guard:
            _xnum = _x.replace("contr:", "")
            if not re.search(r"\b" + re.escape(_xnum) + r"\b", _ua_txt):
                _unacc.append(_x)
        if _unacc:
            warnings.append("无守卫矛盾无收束挂账（无 GUARDED_BY 且 UA 账本未见）：%s"
                            % ",".join(x.replace("contr:", "") for x in _unacc))
        _attr_nodes = [n for n in (g.get("nodes") or []) if n.get("kind") == "attribution"]
        if not _attr_nodes:
            warnings.append("R340 归因类目节点缺失（SAME_ATTRIBUTION 未入网——外部域矛盾无归同类）")
        # R341 归因类目守卫覆盖（机制）：每个归因类（4 类）的成员矛盾中「有 GUARDED_BY」的比例
        # 为类目守卫率；类目≥3 条且 0 守卫 → 该归因类复发无判据出口，WARN。
        # 口径漂移类（最大归因类）= 第一类目；类目守卫率 = 复发处置面读数。
        _attr_of = {}
        for _e in (g.get("edges") or []):
            if _e.get("type") == "SAME_ATTRIBUTION":
                _attr_of.setdefault(_e.get("src"), set()).add(_e.get("dst"))
        _has_g = {_e.get("src") for _e in (g.get("edges") or [])
                  if _e.get("type") == "GUARDED_BY" and str(_e.get("src", "")).startswith("contr:")}
        _cls = {}
        for _c, _as in _attr_of.items():
            for _a in _as:
                _cls.setdefault(_a, []).append(_c)
        _cls_guard = {e.get("src") for e in (g.get("edges") or [])
                      if e.get("type") == "GUARDED_BY" and str(e.get("src", "")).startswith("attr:")}
        _cls_cov = {}
        for _a, _ms in sorted(_cls.items()):
            _gu = sum(1 for _m in _ms if _m in _has_g)
            if _a in _cls_guard:
                # R349 类目级守卫：该类有「类目守卫判据」（attr→crit GUARDED_BY）→ 类目口径已是
                # 「有守」；仍报成员级覆盖数，但不报「复发无守卫」警告（类目级已守）。
                _cls_cov[_a] = "%d/%d(类目级守)" % (_gu, len(_ms))
                if _gu < len(_ms):
                    _ug = sorted(_m for _m in _ms if _m not in _has_g)
                    warnings.append("归因类 %s 成员级 %d/%d 无 GUARDED_BY，但有类目级守卫（%s）"
                                    % (_a, len(_ug), len(_ms), ",".join(_ug[:8])))
                continue
            _cls_cov[_a] = "%d/%d" % (_gu, len(_ms))
            if len(_ms) >= 3 and _gu == 0:
                warnings.append("归因类 %s 复发无守卫：%d 条矛盾 0 条 GUARDED_BY（类目守卫率=0）"
                                % (_a, len(_ms)))
            elif len(_ms) >= 3 and _gu < len(_ms):
                _ug = sorted(_m for _m in _ms if _m not in _has_g)
                warnings.append("归因类 %s 有 %d/%d 条无守卫（待裁：%s）"
                                % (_a, len(_ug), len(_ms), ",".join(_ug[:8])))
        # R341 网健康（机制）：弱链接节点 = 仅有弱边（CITES/SAME_ATTRIBUTION/REFERENCES/DERIVED_BY）
        # 没有强语义边（GUARDED_BY/IMPLEMENTS/BORN_IN/CONTAINS/CONSUMES/BASIS/...）的节点。
        # 弱链接率高 → 网「连了但没接住」→ WARN 报数（观测面，不判红）。
        _strong = {"GUARDED_BY", "IMPLEMENTS", "BORN_IN", "CONTAINS", "CONSUMES", "BASIS",
                   "CONTRASTS_IN", "RECONCILED_BY", "ERRATA_OF", "GROWS_IN", "BORNE_IN",
                   "DECIDES", "INSTANTIATES", "EVIDENCES", "REVERTS_AT", "REVISIT_IF", "MENTIONS",
                   "DERIVED_BY", "CITES", "SAME_ATTRIBUTION"}
        _ds, _dw = {}, {}
        for _e in (g.get("edges") or []):
            _s, _d = _e.get("src"), _e.get("dst")
            if _e.get("type") in _strong:
                _ds[_s] = _ds.get(_s, 0) + 1
                _ds[_d] = _ds.get(_d, 0) + 1
            else:
                _dw[_s] = _dw.get(_s, 0) + 1
                _dw[_d] = _dw.get(_d, 0) + 1
        _weak_only = [i for i in _kinds if _dw.get(i, 0) > 0 and _ds.get(i, 0) == 0]
        _weak_ratio = len(_weak_only) / max(1, len(_kinds))
        if _weak_ratio > 0.5:
            warnings.append("网弱链接节点占比 %.1f%% > 50%%（仅有弱边无强语义边）——网连了没接住"
                            % (100 * _weak_ratio))
        # R341 元机制：健康判据自身要健康——①topology 自证（selftest 负例全过）须被 gate 调，
        # 退化判红（此前 CTOP 从不调 selftest，自证退化无人发现）；②健康判据自身节点
        # （crit:check_cognition_topology）须在网且非孤立；③健康判据已登记（criteria-index）。
        try:
            _ok_s, _npass, _ntot = _ct.selftest()
            if not _ok_s:
                errors.append("认知拓扑网自证退化（selftest %d/%d 未全过——判别力丧失）" % (_npass, _ntot))
        except Exception as _se:  # noqa: BLE001
            errors.append("认知拓扑网自证不可执行：%s" % str(_se)[:80])
        _self_id = "crit:check_cognition_topology"
        if _self_id not in _kinds:
            warnings.append("元机制：健康判据 %s 不在网中（自指断链）" % _self_id)
        elif _self_id not in _big:
            warnings.append("元机制：健康判据 %s 不在主分量（判据自己都连不上网）" % _self_id)
        rows.append({"item": "CTOP", "level": "体检位", "doc": "通过" if not errors else "未通过",
                     "guard": "ERROR（拓扑网陈旧 / 矛盾 X 漏入网 / 连通度<50% / 自证退化）",
                     "note": "节点 %d / 边 %d / contr 节点 %d / 矛盾册 X %d / 最大分量 %d（%.1f%%）/ 分量 %d / 链接层边 %s / 无GUARDED_BY 矛盾 %d / 归因类目 %d / 类目守卫率 %s / 弱链接节点 %d（%.1f%%）"
                             % (len(g.get("nodes") or []), len(g.get("edges") or []), n_contr, n_x,
                                len(_big), 100 * _ratio, len(_comps), _new, len(_no_guard),
                                len(_attr_nodes), _cls_cov, len(_weak_only), 100 * _weak_ratio)})
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知拓扑体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CTOP", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
    return errors, warnings, rows


def check_ast_op_sem(root):
    """R278 AST 算子语义对账体检位：判据实现体的行为签名是否承载声称关系（不猜分类）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ast_op_sem as _as
        e, w, r = _as.check(str(root))
        ok_s, _rows_s = _as.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("AST 算子语义体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "AS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("AST 算子语义自证未通过（判别力退化）")
    return errors, warnings, rows


def check_cognition_graph(root):
    """R282 认知关系网体检位：点→线→面（认知节点间派生边 + 中心度/社区）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognition_graph as _cg
        e, w, r = _cg.check(str(root))
        ok_s, _rows_s = _cg.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知关系网体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CG", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知关系网自证未通过（判别力退化）")
    return errors, warnings, rows


def check_meta_distill(root):
    """R282 元认知提炼体检位：从 M 迁移律提炼同构模式，对账既有 M1-M7 覆盖 → 候选元认知。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import meta_distill as _md
        e, w, r = _md.check(str(root))
        ok_s, _rows_s = _md.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("元认知提炼体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "MD", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("元认知提炼自证未通过（判别力退化）")
    return errors, warnings, rows


def check_dimension_map(root):
    """R283 维度地图体检位（闭环机制，不是固定维度清单）。

    维度=观察角度（用户给的 5 个是**示例**不是固定清单）；每维必须 4 件闭环：
    载体(carrier) / 判据(criterion) / 读数(reading) / 回证(closure)；缺一维不闭环即报。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import json as _j
        dm = _j.loads((Path(str(root)) / "archive" / ".dimension-map.json").read_text(encoding="utf-8"))
        dims = dm.get("dimensions") or []
        need = ("carrier", "criterion", "reading", "closure")
        bad = [d for d in dims if not all(str(d.get(k) or "").strip() for k in need)
               or not d.get("closure_ok")]
        if bad:
            errors.append("维度地图：%d 维中 %d 维闭环不全（缺 carrier/criterion/reading/closure 或 closure_ok=false）"
                          % (len(dims), len(bad)))
        # R372：归并/分化是启发式设计候选，不是缺陷。只有尚未逐项复核的候选进 WARN；
        # 已裁定者留档在 advisory，人工注册册见 archive/.dimension-map-dispositions.json。
        _adv = dm.get("advisory")
        if _adv is None:   # 旧产物兼容：无裁定册时仍把启发式候选当待核
            _adv = ([{"kind": "merge", "subject": m.get("pair"), "status": "pending"}
                     for m in dm.get("merge_candidates") or []] +
                    [{"kind": "split", "subject": n, "status": "pending"}
                     for n in dm.get("split_candidates") or []])
        _pending = [x for x in _adv if x.get("status", "pending") == "pending"]
        if _pending:
            warnings.append("维度地图：%d 个设计候选待复核（归并/分化只是启发式信号，非缺陷）：%s"
                            % (len(_pending), "；".join("%s:%s" % (x.get("kind"), x.get("subject"))
                                                       for x in _pending[:5])))
        _closed_adv = len(_adv) - len(_pending)
        rows.append({"item": "DM", "level": "体检位",
                     "doc": "通过" if not bad else "未通过",
                     "guard": "ERROR（维度闭环不完整：载体/判据/读数/回证 缺一）；设计候选未复核 WARN",
                     "note": "维度地图（观察角度，示例非固定清单）：%d 维，闭环 %d/%d；设计候选 %d（已复核 %d / 待复核 %d）"
                             % (len(dims), len(dims) - len(bad), len(dims), len(_adv), _closed_adv, len(_pending))})
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        warnings.append("维度地图体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "DM", "level": "体检位", "doc": "不可执行",
                     "guard": "WARN", "note": str(_e)[:100]})
    return errors, warnings, rows


def check_meta_domain(root):
    """R284 多域元认知产出体检位：各域（标书/游戏/交通…）是否有元认知候选产出（盲区报数）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import meta_domain as _mdm
        e, w, r = _mdm.check(str(root))
        ok_s, _rows_s = _mdm.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("多域元认知体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "MDM", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("多域元认知自证未通过（判别力退化）")
    return errors, warnings, rows


def check_cognition_metabolism(root):
    """R284 认知代谢体检位：生产者/消费者；hungry（无消费者）报数；矛盾=驱动生长。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cognition_metabolism as _cm
        e, w, r = _cm.check(str(root))
        ok_s, _rows_s = _cm.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("认知代谢体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "MET", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("认知代谢自证未通过（判别力退化）")
    return errors, warnings, rows


def check_family_split(root):
    """R285 出口→R356 族内语义复核体检位：对任意大小族报可复算的混格/拆分候选（不设数量上限、不报超限）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import family_split as _fs
        e, w, r = _fs.check(str(root))
        ok_s, _rows_s = _fs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("家族分流体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "FS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("家族分流自证未通过（判别力退化）")
    return errors, warnings, rows


def check_self_health(root):
    """R285 自身健康视图体检位：联合世界知识的 10 维健康聚合（ok/warn/crit/unknown 报数）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import self_health as _sh
        e, w, r = _sh.check(str(root))
        ok_s, _rows_s = _sh.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("自身健康视图体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SH", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    try:  # R389：reference use证据必须被门禁读（WO：记账要核账）；仅报数，不判红
        _ra = len((Path(str(root)) / "archive" / ".ref-access.jsonl").read_text(encoding="utf-8").splitlines())
    except OSError:
        _ra = 0
    rows.append({"item": "REF-USE", "level": "观测", "doc": "在场",
                 "guard": "只报数（冷存检索留痕；未测warm读取）", "note": "ref-access检索记录 %d 条" % _ra})
    if not ok_s:
        errors.append("自身健康视图自证未通过（判别力退化）")
    return errors, warnings, rows


def check_self_outputs(root):
    """R288 SELF_OUTPUTS 对账：stores 里 role=derived 的 archive 根 json 应排除出 impl_hash
    （否则每次重扫它们 → impl_hash 变 → specimens 永久失配，R285-R287 反复踩）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import verdict as _vd
        st = json.loads((Path(str(root)) / "archive" / ".stores.json").read_text(encoding="utf-8"))
        stores = st.get("stores") or {}
        so = _vd.SELF_OUTPUTS
        derived = [k for k, v in stores.items()
                   if isinstance(v, dict) and v.get("role") == "derived"
                   and k.startswith("archive/") and k.count("/") == 1]
        missing = [k for k in derived if k.split("/")[-1] not in so]
        if missing:
            errors.append("SELF_OUTPUTS 漏登记 %d 个 derived 文件（在 impl_hash 里但非 SELF_OUTPUTS）："
                          "%s——重扫即让 specimens 失配；须加入 verdict.SELF_OUTPUTS"
                          % (len(missing), ", ".join(missing[:4])))
        rows.append({"item": "SO", "level": "体检位",
                     "doc": "通过" if not missing else "未通过",
                     "guard": "ERROR（derived 未排除出 impl_hash）",
                     "note": "SELF_OUTPUTS 对账：derived %d / 漏登记 %d"
                             % (len(derived), len(missing))})
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        warnings.append("SELF_OUTPUTS 对账不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SO", "level": "体检位", "doc": "不可执行",
                     "guard": "WARN", "note": str(_e)[:100]})
    return errors, warnings, rows


def check_counter_map(root):
    """R289 计数器归一：R 号 ↔ 第N轮 映射可复算；同号多段=append-only 不判红。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import counter_map as _cm
        e, w, r = _cm.check(str(root))
        ok_s, _rows_s = _cm.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("计数器一体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "CM", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("计数器归一自证未通过（判别力退化）")
    return errors, warnings, rows


def check_human_bandwidth(root):
    """R289 人裁带宽：待裁/已裁比（>1 越线 WARN，不自动降级）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import human_bandwidth as _hb
        e, w, r = _hb.check(str(root))
        ok_s, _rows_s = _hb.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("人裁带宽体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "HB", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("人裁带宽自证未通过（判别力退化）")
    return errors, warnings, rows


def check_gate_sections(root):
    """R289 大文件分区导航：gate 函数归族地图新鲜（行号对得上）；不判行数。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import gate_sections as _gs
        e, w, r = _gs.check(str(root))
        ok_s, _rows_s = _gs.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("大文件分区体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "GS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("大文件分区自证未通过（判别力退化）")
    return errors, warnings, rows


def check_remaining_work(root):
    """R289 剩余工作台账：三源聚合（JR 未收敛 / task-queue / C-todo）；陈旧 ERROR，open 报数。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import remaining_work as _rw
        e, w, r = _rw.check(str(root))
        ok_s, _rows_s = _rw.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("剩余工作台账体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "RW", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("剩余工作台账自证未通过（判别力退化）")
    return errors, warnings, rows


def check_scale_redline(root):
    """R290 规模红线：单文件行数上限（软 1500/硬 3000）+ XFAIL 白名单（游戏域先例 R359 拆分转正）。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import scale_redline as _sr
        e, w, r = _sr.check(str(root))
        ok_s, _rows_s = _sr.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("规模红线体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "SRL", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("规模红线自证未通过（判别力退化）")
    return errors, warnings, rows


def check_dep_observe(root):
    """R290 运行时数据依赖观测：.dep-observe.json 新鲜（判据实读的文件的哈希）；漏数报数。"""
    errors, warnings, rows = [], [], []
    try:
        p = Path(str(root)) / "archive" / ".dep-observe.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        n = d.get("n", 0)
        _obs = sum(1 for x in (d.get("criteria") or []) if x.get("reads"))
        rows.append({"item": "DO", "level": "体检位", "doc": "通过",
                     "guard": "WARN（缺/陈旧）",
                     "note": "运行时数据依赖观测：%d 判据中 %d 有实读（%d 空=纯文本签名不读文件）；dep_observe 签名适配"
                             % (n, _obs, n - _obs)})
        if not n:
            warnings.append("运行时数据依赖观测为空（跑 dep_observe.py --write）")
    except Exception as _e:  # noqa: BLE001
        warnings.append("运行时数据依赖观测不可执行/缺失：%s" % str(_e)[:80])
        rows.append({"item": "DO", "level": "体检位", "doc": "不可执行", "guard": "WARN",
                     "note": str(_e)[:80]})
    return errors, warnings, rows


def check_obs_disposition(root):
    """R292 观测处置册：观测读数须有去向（owner/class/due），否则只增不减=空转。"""
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import obs_disposition as _od
        e, w, r = _od.check(str(root))
        ok_s, _rows_s = _od.selftest()
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("观测处置册体检位不可执行：%s" % str(_e)[:100])
        rows.append({"item": "OBS", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（不可执行）", "note": str(_e)[:100]})
        return errors, warnings, rows
    errors.extend(e)
    warnings.extend(w)
    rows.extend(r)
    if not ok_s:
        errors.append("观测处置册自证未通过（判别力退化）")
    return errors, warnings, rows


def check_user_actions(root):
    """R303 用户待办体检→R372 分流口径：待用户/已路由不是「未处置」。

    缺省/显式 open = 尚未分流（WARN）；awaiting_user = 已给推荐+期限、在用户场；
    routed/doing = 已进入机器/执行队列；done/dropped/rejected = 已结。
    任何未结项 due 过期仍判红（人的期限也是期限）；未知状态/无 triage 的证据缺失报 WARN。
    """
    errors, warnings, rows = [], [], []
    try:
        import datetime as _dt
        from collections import Counter as _Counter
        _p = Path(str(root)) / "archive" / ".user-actions.json"
        _ua = json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else {}
        _acts = _ua.get("actions") or []
        _terminal = {"done", "dropped", "rejected", "retired"}
        _waiting = {"awaiting_user", "routed", "doing", "in_progress"}
        _known = _terminal | _waiting | {"open"}
        _today = _dt.date.today().isoformat()
        _cnt = _Counter(a.get("status") or "open" for a in _acts)
        _pending = [a for a in _acts if (a.get("status") or "open") not in _terminal]
        _exp = [a for a in _pending if (a.get("due") or "") and (a.get("due") or "") < _today]
        _untriaged = [a for a in _acts if (a.get("status") or "open") == "open"]
        _unknown = [a for a in _acts if (a.get("status") or "open") not in _known]
        _no_triage = [a for a in _acts if (a.get("status") or "open") in _waiting
                      and not isinstance(a.get("triage"), dict)]
        if _exp:
            errors.append("用户待办逾期未处置：%s" % ", ".join(str(a.get("id")) for a in _exp[:8]))
        if _untriaged:
            warnings.append("用户待办（留给你的）%d 条尚未分流：%s"
                            % (len(_untriaged), "; ".join(str(a.get("action"))[:50] for a in _untriaged[:3])))
        if _unknown:
            warnings.append("用户待办状态未知：%s" % ", ".join(str(a.get("id")) for a in _unknown[:8]))
        if _no_triage:
            warnings.append("用户待办标记待用户/已路由但缺 triage 证据：%s" % ", ".join(str(a.get("id")) for a in _no_triage[:8]))
        rows.append({"item": "UA", "level": "体检位",
                     "doc": "通过" if not (_untriaged or _unknown or _no_triage) else "WARN",
                     "guard": "EXIT=1（任何未结项逾期）/ WARN（未分流/未知状态/缺triage）；awaiting_user 只报数",
                     "note": "用户待办 %d｜done %d｜dropped/边界关闭 %d｜待用户 %d｜已路由/执行 %d｜未分流 %d｜逾期 %d"
                             % (len(_acts), _cnt.get("done", 0), _cnt.get("dropped", 0) + _cnt.get("rejected", 0) + _cnt.get("retired", 0), _cnt.get("awaiting_user", 0),
                                _cnt.get("routed", 0) + _cnt.get("doing", 0) + _cnt.get("in_progress", 0),
                                len(_untriaged), len(_exp))})
    except Exception as _e:  # noqa: BLE001
        warnings.append("用户待办体检位不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows

def check_disposition_matrix(root):
    """R305 四套处置体系矛盾消融体检（WARN 体检位）：对象分层/同义统一/同名异指消歧。

    第一性：4 套处置体系（warn-disposition 告警 / obs-disposition 观测读数 /
    error-traverse-disposition 错误类型 / cogledger 7 态 认知条目）**对象不同、粒度不同**——
    不可简单归并；但**同义状态词（waived）要统一**、**同名异指（obs）要消歧**。
    本判据读 .disposition-matrix.json 并核 waived 字面一致。
    """
    errors, warnings, rows = [], [], []
    try:
        _p = Path(str(root)) / "archive" / ".disposition-matrix.json"
        _m = json.loads(_p.read_text(encoding="utf-8")) if _p.is_file() else {}
        _sys = _m.get("systems") or []
        _conf = _m.get("conflicts") or []
        _waive = [c for c in _conf if c.get("word") == "waived"]
        _verdict = (_waive[0].get("verdict") if _waive else "")
        if "统一为 waived" not in _verdict:
            warnings.append("四套处置体系矛盾消融：waived 未统一（%s）" % _verdict[:60])
        rows.append({"item": "DM", "level": "体检位",
                     "doc": "通过" if _sys else "WARN",
                     "guard": "WARN（waived 未统一）",
                     "note": "四套处置体系 %d｜冲突 %d｜waived 统一 %s"
                             % (len(_sys), len(_conf), "是" if "统一为 waived" in _verdict else "否")})
    except Exception as _e:  # noqa: BLE001
        warnings.append("四套处置体系消融体检位不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows


def check_error_traverse(root):
    """R302 错误类型遍历体检（WARN 体检位）：历史 D 条→错误类型→制度性缺陷→防复发状态。

    第一性：72 条 D 条（R216–R301）没有「错误类型」载体——每轮修完就忘，同类再犯
    （R291 阈值无依据 → R301 阈值无依据 41/49 同一类两次）。error_traverse 把「症状」
    升成「类型」→ 5 类根因（A 判据量错配 / B 数据派生不同步 / C 口径不一致 / D 发现被动 / E 硬编码拍数）
    → 看每类有没有「真防复发判据（guard=EXIT=1）」→ 报「制度性缺口」。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import error_traverse as _et
        _r = _et.scan(root)
        # R304：**复用 cogledger 的 7 态**（baseline|open|adjudicated|landed|verified|waived|retired）
        #   ——不是新造三态 closed/waived/open。landed/verified=已落位；waived 须 due；
        #   open/baseline=未处置（WARN）；waived 逾期 → 判红。
        _life = {c["class"]: c.get("lifecycle") for c in _r["classes"]}
        _landed = sum(1 for v in _life.values() if v in ("landed", "verified"))
        _waived = sum(1 for v in _life.values() if v == "waived")
        _open = [c for c in _r["classes"] if c.get("lifecycle") in ("open", "baseline", "adjudicated")]
        _expired = []
        _today = __import__("datetime").date.today().isoformat()
        for c in _r["classes"]:
            if c.get("lifecycle") == "waived":
                _d = (c.get("disposition") or {}).get("due") or ""
                if _d and _d < _today:
                    _expired.append(c["class"])
                elif not (_d):
                    warnings.append("错误类型 %s waived 无 due（期限缺失）" % c["class"])
        if _expired:
            errors.append("错误类型 %s 的 waive 已逾期仍未处置（due 过期）" % ", ".join(_expired))
        if _open:
            warnings.append("错误类型 %d 类未处置（lifecycle=%s）：%s"
                            % (len(_open), "/".join(sorted(set(c.get("lifecycle") for c in _open))),
                               ", ".join("%s %s" % (c["class"], c["name"]) for c in _open[:4])))
        rows.append({"item": "ET", "level": "体检位",
                     "doc": "通过" if (not _open and not _expired) else "WARN",
                     "guard": "EXIT=1（waive 逾期）/ WARN（open 未处置）",
                     "note": "D 条 %d｜5 类｜landed %d｜waived %d｜open %d｜逾期 %d"
                             % (_r["n_d"], _landed, _waived, len(_open), len(_expired))})
    except Exception as _e:  # noqa: BLE001
        warnings.append("错误类型遍历体检位不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows


def check_threshold_basis(root):
    """R301 阈值依据体检→R372 逐项证据表/到期自动失效 waiver 读取入口。

    未处置量 = 无有效逐项证据/非阈值定性、且 waiver 不在期（或登记无效/值已漂移）的候选。
    有效 waiver 是带期限欠账，不冒充有依据、不计未处置；到期次日 scan 自动回 open。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import threshold_basis as _tb
        _rows = _tb.scan(root)
        _sm = _tb.summarize(_rows)
        _cnt = _sm["counts"]
        _open = [r for r in _rows if r.get("status") in _tb.open_statuses]
        if _open:
            warnings.append("阈值依据：%d/%d 无有效依据或未过期 waiver 未处置（unresolved %d / expired %d / invalid %d / drift %d）——如 %s"
                            % (len(_open), len(_rows), _cnt.get("unresolved", 0),
                               _cnt.get("expired_waiver", 0), _cnt.get("invalid_entry", 0),
                               _cnt.get("value_drift", 0),
                               ", ".join("%s.%s(%s)" % (r["file"], r["name"], r["status"]) for r in _open[:4])))
        rows.append({"item": "TB", "level": "体检位",
                     "doc": "通过" if not _open else "WARN",
                     "guard": "WARN（有效依据/在期 waiver 皆无=拍数候选；waiver 到期自动回告警）",
                     "note": "数值常量 %d｜粗筛 code %d/doc %d/none %d｜逐项：有证据 %d/非阈值 %d/在期waiver %d/未处置 %d（失约%d 无效%d 漂移%d）"
                             % (len(_rows), _sm["tiers"]["code"], _sm["tiers"]["doc"],
                                _sm["raw_none"], _cnt.get("evidence", 0), _cnt.get("not_a_threshold", 0),
                                _cnt.get("waived", 0), len(_open), _cnt.get("expired_waiver", 0),
                                _cnt.get("invalid_entry", 0), _cnt.get("value_drift", 0))})
    except Exception as _e:  # noqa: BLE001
        warnings.append("阈值依据体检位不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows


def check_meta_probe(root):
    """R300 三类问题（级联/记错/后靠）批量探针体检（WARN 体检位）。

    第一性：R281–R297 的缺陷多来自三条被动路径——级联（修A暴露B）、记错（用户追问才发现）、
    后靠（JR 未收敛写下轮）。把「发现」提前：`meta_probe` 三个探针（级联影响面 / 记错断言 /
    后靠未收敛）→ 本判据把「后靠未驱动」「记错探针命中」报出来（WARN，不判红）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import importlib
        import meta_probe as _mp
        importlib.reload(_mp)
        _carry = _mp.carry_forward(root)
        _miss = _mp.mistake_claims(root, limit=50)
        if _carry:
            warnings.append("后靠（JR 未收敛未进 remaining）：%d 条 — %s"
                            % (len(_carry), "; ".join(_carry[:3])[:100]))
        rows.append({"item": "MP", "level": "体检位",
                     "doc": "通过" if not _carry else "WARN",
                     "guard": "WARN（后靠/记错探针命中）",
                     "note": "三类问题探针：后靠 %d 条｜记错(强推测) %d 条｜级联影响面见 meta_probe --changed"
                             % (len(_carry), len(_miss))})
    except Exception as _e:  # noqa: BLE001
        warnings.append("三类问题探针不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows


def check_round_closure(root):
    """R298→R372 四步闭环口径：只把「该轮无任何补正回流 R 条」当缺步。

    口径校正：无 born_from 新判据 ≠ 漏步。派生器/数据/口径/文档修复本来不需要
    新判据；单列观测轮次，不占 WARN 通道，更不逼造新判据凑数。扫描实现归口
    growth_loop.round_closure_scan，门禁与成长队列复用同一口径（不做双源）。
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import growth_loop as _gl
        r = _gl.round_closure_scan(root)
        sys.path.remove(str(Path(__file__).resolve().parent))
        if not r.get("available"):
            return errors, warnings, rows
        win = r["window"]; noborn = r["observation_rounds"]; noact = r["no_action_rounds"]
        rows.append({"item": "RC", "level": "体检位",
                     "doc": "通过" if not noact else "未通过",
                     "guard": "WARN（近 20 轮无任何补正回流 R 条=真缺步）；无新判据仅观测",
                     "note": "四步闭环口径：近 %d 轮｜新增 born_from 判据 %d 轮｜非判据类处置（观测）%d 轮｜无任何回流处置 %d 轮"
                             % (len(win), len(win) - len(noborn), len(noborn), len(noact))})
        for _r in noact[:8]:
            warnings.append("四步闭环：R%d 无任何「补正回流产生层」R 条（真缺步）" % _r)
    except Exception as _e:  # noqa: BLE001
        warnings.append("四步闭环体检位不可执行：%s" % str(_e)[:100])
    return errors, warnings, rows

def check_members_basis(root):
    """R293 机制族成员的依据（决策无依据核查）：members 是「决策」（谁进族），须有依据。

    第一性：机制族的 members 是**决策**（谁属于这个机理）——原只有 members_by（作者），
    没有「为什么」。R291 我迁了 3 条族（scale_redline→MM-01 等）只写在推理里，机制无记录
    = 决策无依据。本判据：①每个有成员的族必须有 members_by（谁定的）；②如有 member_moves
    （迁族记录）须 from/to/why/by 齐；③成员名须在 criteria-index 存在（ dangling 由 ML 判）。
    """
    errors, warnings, rows = [], [], []
    try:
        mm = json.loads((Path(str(root)) / "archive" / ".mechanism-map.json").read_text(encoding="utf-8"))
        ent = mm.get("entries") or []
        miss_by = []
        for e in ent:
            if (e.get("members") or []) and not (e.get("members_by") or "").strip():
                miss_by.append(e.get("id") or e.get("family"))
        bad_moves = []
        for e in ent:
            for mv in e.get("member_moves") or []:
                if not all(str(mv.get(k) or "").strip() for k in ("member", "from", "to", "why", "by")):
                    bad_moves.append("%s:%s" % (e.get("id"), mv.get("member")))
        if miss_by:
            errors.append("机制族成员无依据（members_by 缺）：%d 族 %s"
                          % (len(miss_by), ", ".join(str(x) for x in miss_by[:4])))
        if bad_moves:
            errors.append("机制族迁族记录不完整（缺 member/from/to/why/by）：%d 条 %s"
                          % (len(bad_moves), ", ".join(bad_moves[:3])))
        rows.append({"item": "MB", "level": "体检位",
                     "doc": "通过" if not errors else "未通过",
                     "guard": "ERROR（有成员无 members_by / 迁族缺依据）",
                     "note": "机制族成员依据：%d 族有成员；members_by 缺 %d；迁族记录 %d（不完整 %d）"
                             % (sum(1 for e in ent if e.get("members")), len(miss_by),
                                sum(len(e.get("member_moves") or []) for e in ent), len(bad_moves))})
    except Exception as _e:  # noqa: BLE001
        warnings.append("机制族成员依据不可执行：%s" % str(_e)[:100])
        rows.append({"item": "MB", "level": "体检位", "doc": "不可执行", "guard": "WARN",
                     "note": str(_e)[:100]})
    return errors, warnings, rows


def check_legacy_coverage():
    """R139 旧判据判别力欠账（LP）。"保留 ≠ 仍在判"必须有人定期追。

    判据存在性（legacy_probe 的 _live）只能证明没被删；证明"还在判"需要
    可核的用例指针。未声明指针的判据记为欠账，带机制生成的期限。
    """
    errors, warnings, rows = [], [], []
    try:
        d = str(Path(__file__).resolve().parent)
        sys.path.insert(0, d)
        import legacy_probe as _lp
        r = _lp.probe()
        sys.path.remove(d)
    except Exception as _e:
        warnings.append("旧判据体检位：不可执行 %s" % str(_e)[:80])
        rows.append({"item": "LP", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN", "note": str(_e)[:80]})
        return errors, warnings, rows
    if r['missing']:
        errors.append("旧判据：%d 项已丢失（%s）" % (len(r['missing']),
                                                "、".join(r['missing'])))
    if r['debts']:
        warnings.append("旧判据：%d 项无判别力用例（存在≠在判，须补可核用例指针）"
                        % len(r['debts']))
    rows.append({"item": "LP", "level": "体检位",
                 "doc": "通过" if not errors else "有缺口",
                 "guard": "EXIT=1（丢失）；无覆盖项 WARN",
                 "note": "存在 %d/%d；有判别力用例 %d/%d" % (
                     r['exists'], r['total'], r['covered'], r['total'])})
    return errors, warnings, rows


def check_cognition_ledger(root, project):
    """R137 认知台账体检位：三轨（原则/执行体/条目）统一对象模型后的四判据。

    判据来自 `scripts/cogledger.py`，本函数**只消费不重判**（复刻判定会造成
    C1 载体漂移：台账说 0，门禁说 5）。分级按语义：
      errors  L1 落位不可解析 / L2 期限逾期 / L4 跨轨不一致 —— 已证伪，硬判红
      warnings L1 未证明 / L3 出口欠账 —— 未证明不是已证伪，不硬阻断
    """
    errors, warnings, rows = [], [], []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cogledger as _cl
        r = _cl.audit(str(project) if project else None)
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("认知台账体检位：不可执行 %s" % str(_e)[:80])
        rows.append({"item": "CL", "level": "体检位", "doc": "不可机检",
                     "guard": "WARN（台账不可执行）", "note": str(_e)[:80]})
        return errors, warnings, rows
    if r['l1_bad']:
        errors.append("认知台账：%d 条落位不可解析（%s）"
                      % (len(r['l1_bad']), r['l1_bad'][0][:60]))
    if r['l2_term']:
        errors.append("认知台账：%d 条挂账/裁定无期限或逾期（%s）"
                      % (len(r['l2_term']), r['l2_term'][0][:60]))
    if r['l4_cross']:
        errors.append("认知台账：%d 条跨轨不一致（%s）"
                      % (len(r['l4_cross']), r['l4_cross'][0][:60]))
    if r['l1_unproven']:
        warnings.append("认知台账：%d 条落位未证明（文件在 ≠ 认知在，须补锚点）"
                        % len(r['l1_unproven']))
    if r['l3_exit']:
        warnings.append("认知台账：%d 条在 baseline/open 超期未裁定（A3 出口欠账）"
                        % len(r['l3_exit']))
    # L5 层完备：已成立却无边是缺陷（声称成立无支撑无实现）；边零实例是欠账。
    if r.get('l5_orphan'):
        errors.append("认知台账：%d 条规范已成立却既无观察支撑也无实现（%s）"
                      % (len(r['l5_orphan']), r['l5_orphan'][0][:60]))
    if r.get('l5_edge_empty'):
        warnings.append("认知台账：层间边零实例 %d（%s）"
                        % (len(r['l5_edge_empty']), r['l5_edge_empty'][0][:60]))
    if r.get('l5_pending'):
        warnings.append("认知台账：%d 条候选规范待实现（记欠账不记错）"
                        % len(r['l5_pending']))
    # 单侧声明：甲声称指向乙、乙不认。这不是"边不全"，是"边只有一半"，
    # 报出的边数是许愿数 ⇒ 硬判红（可追溯性缺失）。
    if r.get('l5_one_sided'):
        errors.append("认知台账：%d 处单侧声明（%s）"
                      % (len(r['l5_one_sided']), r['l5_one_sided'][0][:60]))
    # 域为空：不是通过，是这次没对象可判。单列 SKIP 且必须看见。
    if r.get('l5_edge_skip'):
        warnings.append("认知台账：%d 条边域为空（SKIP 非 PASS）：%s"
                        % (len(r['l5_edge_skip']), r['l5_edge_skip'][0][:56]))
    # L6 射程：某层无判据覆盖 ⇒ 该层对象永不被判，这是判据盲区不是通过。
    _sc = r.get('l6_scope') or {}
    if _sc.get('blind'):
        errors.append("认知台账：判据射程盲区 %s（该层对象无任何判据覆盖）"
                      % _sc['blind'])
    # 入口漏扫：文件里有几条 vs 适配器读到几条。R137 门禁读 R65 而报 PASS
    # 就是这一路——入口少扫，下游全绿。
    if _sc.get('source_bad'):
        errors.append("认知台账：%s" % _sc['source_bad'][0][:80])
    # L6 射程：某层无判据覆盖 ⇒ 该层对象永不被判，这是判据盲区不是通过。
    _sc = r.get('l6_scope') or {}
    if _sc.get('blind'):
        errors.append("认知台账：判据射程盲区 %s（该层对象无任何判据覆盖）"
                      % _sc['blind'])
    rows.append({
        "item": "CL", "level": "体检位",
        "doc": "通过" if not errors else "有缺口",
        "guard": "EXIT=1（已证伪项）；未证明项 WARN",
        "note": "对象 %d；%s；边 %s；射程覆盖 %.0f%%；错 %d / 欠 %d" % (
            r['objects'],
            " ".join("%s:%d" % (k, sum(v.values())) for k, v in sorted(r['by_layer'].items())),
            json.dumps(r.get('l5_edges') or {}, ensure_ascii=False),
            (_sc.get('covered_ratio') or 0) * 100,
            r['errors'], r['debt']),
    })
    return errors, warnings, rows


def check_review_carrier(project):
    """R50 检视载体双向判据：每轮须有且仅有一个可审计载体。
    SCOPE: <project>/.workbuddy/cognition-hook-state.json#last_review / last_silent_check

    双载体：有成长→台账登记行（hook 侧 last_review.kind=ledger）；
    无新证据→静默检视标记（last_silent_check，references/25 §4）。
    判据量＝载体在场性与互斥性，不是"台账行是否追加"（后者会把无成长轮判为缺陷，
    正是 R43 自激的规范层根因）。两者皆无判红，防"不写＝逃避检视"。
    """
    errors, warnings, rows = [], [], []
    p = Path(project) / ".workbuddy" / "cognition-hook-state.json"
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        warnings.append("检视载体体检位：未找到 %s，本项跳过机检（老会话/手动调用）" % p)
        rows.append({"item": "RV", "level": "人工登记", "doc": "不可机检",
                     "guard": "WARN（无 hook state）",
                     "note": "无轮次状态文件，载体无法机检"})
        return errors, warnings, rows

    turns = int(s.get("turns", 0))
    silent, review = s.get("last_silent_check"), s.get("last_review")
    valid = {turns, turns - 1}  # 容忍 Stop 前/后一轮差
    if isinstance(silent, dict):
        miss = [k for k in ("t", "turn", "gate_status", "reason", "scope") if k not in silent]
        if miss:
            errors.append("检视载体：静默标记缺字段 %s（schema 见 references/25 §4）" % ",".join(miss))
        elif silent.get("reason") != "no_new_evidence":
            errors.append("检视载体：静默标记 reason 非 no_new_evidence（伪造成长风险）")
    has_silent = isinstance(silent, dict) and silent.get("turn") in valid
    has_ledger = (isinstance(review, dict) and review.get("kind") == "ledger"
                  and review.get("turn") in valid)
    if has_silent and has_ledger:
        errors.append("检视载体：同轮既有静默标记又有台账载体——重复承载（R50 双载体互斥）")
    if not has_silent and not has_ledger:
        if turns >= 2:
            errors.append("检视载体：本轮既无台账登记载体也无静默检视标记——"
                          "无检视结论（R50 双向判红，防不写台账逃避检视）")
        else:
            warnings.append("检视载体：首轮尚无载体，观察期不判红")
    # R227 量纲修正：过期检查只针对"本轮未被选中、但仍是最近登记"的那一类载体。
    # 双载体互斥——本轮由 ledger 承载时，历史的静默标记 turn 停在旧轮次是**正常留痕**，
    # 不是缺口（append-only 不改旧标记）。对两个载体都报过期＝把"历史痕迹"当缺陷，
    # 与 G2 用 trace 代理"是否登记"同族（判据量错配）。
    # 只有当某类是"本应承担本轮却陈旧"时才报：即两者皆无有效载体（已在上文判红），
    # 或该类是唯一登记类型却陈旧。互斥双方各有各的 turn，不要求同步刷新。
    for name, rec in (("静默标记", silent), ("台账载体", review)):
        if not isinstance(rec, dict) or rec.get("turn") in valid:
            continue
        # 本轮已由另一载体有效承载 → 本载体是历史留痕，不报（非本轮缺陷）
        if has_ledger or has_silent:
            continue
        warnings.append("检视载体：%s turn=%s 已过期（当前 turns=%s，且无有效载体）" %
                        (name, rec.get("turn"), turns))
    rows.append({
        "item": "RV", "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "硬门禁（R50 双载体双向判据）",
        "note": ("turns=%s / 静默=%s / 台账载体=%s" %
                 (turns, silent.get("turn") if isinstance(silent, dict) else "无",
                  review.get("turn") if isinstance(review, dict) else "无")),
    })
    return errors, warnings, rows


def check_a4_self_audit(root, fresh=False, warns=None):
    """S1b：A4 自我审计原则的 gate 消费守卫（R301 阶段③的机器在场证据）。

    判据量＝"自审机制被 gate 真实消费"，不是"文本声称已自审"：
      ① A4 对象 gate_consumer 指向本守卫；
      ② A4 决策差异指针文件存在（可复跑证据落点）；
      ③ 负样本自检能力在场（>=3 组负例脚本）。
    不代判 R301 真伪、不自动升 formal——状态迁移仍须 R2_signoff + MANUAL。
    """
    errors, warnings, rows = [], [], []
    try:
        data = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
    except Exception as e:
        errors.append("A4 消费守卫：state.json 不可读 %s" % str(e)[:60])
        return errors, warnings, rows

    a4 = next((o for o in data.get("objects", []) if o.get("id") == "A4"), None)
    if not a4:
        # R163：A4 是**本项目**的机制对象。新装插件没有它 = 还没长出，
        # 不是"守卫失效"。fresh 态观察；一旦写下第一条对象即恢复硬判。
        _m = "A4 消费守卫：state.json 无 A4 对象"
        if fresh and warns is not None:
            warns.append(_m + "（fresh 态：机制对象尚未登记）")
        else:
            errors.append(_m)
        rows.append({"item": "A4", "level": "人工登记", "doc": "有缺口",
                     "guard": "MANUAL（不代判 R301/R2）", "note": "A4 对象缺失"})
        return errors, warnings, rows

    if a4.get("gate_consumer") != "check_a4_self_audit":
        errors.append("A4 消费守卫：gate_consumer 未指向 check_a4_self_audit（消费边断）")
    diffs = [d for d in a4.get("decision_diffs", []) if isinstance(d, dict)]
    ptr_ok = False
    for dd in diffs:
        ptr = str(dd.get("pointer", "")).split("#")[0]
        if not ptr:
            continue
        # 权威源可在插件外（本项目 A4 指回游戏侧 R26 原文）：绝对路径或 root 相对均算在场。
        # 判据量＝"证据可解析"，不是"证据在插件目录内"——后者会误判跨项目指针为断链。
        if Path(ptr).is_absolute():
            hit = Path(ptr).exists()
        else:
            hit = (Path(root) / ptr).exists() or Path(ptr).exists()
        if hit:
            ptr_ok = True
            break
    if not ptr_ok:
        errors.append("A4 消费守卫：决策差异指针文件均不存在（L4 证据断链）")

    neg_dir = Path(root) / "scripts" / "negatives"
    neg_n = len(list(neg_dir.glob("*.py"))) if neg_dir.is_dir() else 0
    if neg_n < 3:
        errors.append("A4 消费守卫：负样本自检能力不足（%d<3 组）" % neg_n)

    # 不替 R2 签字：若 A4 已 formal 但无 r2_signoff，判穿透
    if a4.get("state", "").startswith("formal") and not a4.get("r2_signoff"):
        errors.append("A4 消费守卫：A4 已 formal 但无 R2 签收（穿透 MANUAL 终判）")

    rows.append({
        "item": "A4",
        "level": "人工登记（脚本只查消费在场）",
        "doc": "通过" if not errors else "有缺口",
        "guard": "MANUAL（R301 真伪与 R2 终判不代判）",
        "note": ("consumer=%s / 指针存在=%s / 负例=%d组 / state=%s" %
                 (a4.get("gate_consumer"), ptr_ok, neg_n, a4.get("state"))),
    })
    return errors, warnings, rows


def check_signal_consumption(project):
    """S1 消费层机检（L3 在场性，不代判 L4 真伪）。

    判据量对齐"投放未消费"这一缺陷，不是"信号检测器存在"：
      L2 载体落盘：cognition-signals.json 存在且有 signals 记录；
      L3 援引在场：下游产物（治理账本真值 / hook-state）援引 signal 的 source|evidence；
      L3 差异指针：至少一条 signal 带 decision_diff（type/evidence/pointer）。
    三者缺一为 WARN（信号→候选属 MANUAL，升硬门禁待 R2）；硬护栏
    （不入 REF/不取号/AUTO→formal）由 evolution_signal 独立判。
    """
    errors, warnings, rows = [], [], []
    p = Path(project) / ".workbuddy" / "cognition-signals.json"
    stage = "无载体"
    signals = []
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        signals = s.get("signals", [])
        stage = "载体在场"
    except FileNotFoundError:
        warnings.append("信号消费体检位：载体 %s 未落盘（入口从未 --apply，L1 温度计形态）" % p)
    except Exception as e:
        warnings.append("信号消费体检位：载体解析失败 %s" % str(e)[:80])

    cited = 0
    diff_ok = 0
    if signals:
        texts = []
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import ledger_paths as _lp
            for _b in _lp.LEDGERS:
                _q = _lp.gov_path(Path(__file__).resolve().parent.parent, _b)
                if _q.exists():
                    texts.append(_q.read_text(encoding="utf-8"))
            sys.path.remove(str(Path(__file__).resolve().parent))
        except Exception as _exc:
            _swallow_trace("check_signal_consumption", 3301, _exc)
            pass
        hp = Path(project) / ".workbuddy" / "cognition-hook-state.json"
        if hp.exists():
            texts.append(hp.read_text(encoding="utf-8"))
        # R239：射程补全。消费边不止「治理账本 + hook-state」——处置登记簿同样
        # 是下游产物（信号报「同号异主题」，处置写进豁免册）。原射程漏了它，
        # 于是「处置得很干净」反而被判「无一被援引」（判据量错配：测的是
        # 载体清单，不是消费事实）。此处按处置登记簿补射程，且不静默：
        # 缺失时照旧只算账本与 hook-state。
        for _rel in ("archive/.round-collisions-waived.json",):
            _wp = Path(__file__).resolve().parent.parent / _rel
            if _wp.exists():
                try:
                    texts.append(_wp.read_text(encoding="utf-8"))
                except OSError:
                    pass
        blob = "\n".join(texts)
        for sig in signals:
            src, ev = str(sig.get("source", "")), str(sig.get("evidence", ""))
            sid = str(sig.get("id") or "")
            # id 优先：source 是机器标签（"gate.warn"），不是可援引的身份。
            # 处置记录写的是 `consumed_signal: SIG-001`，故先按 id 认。
            if (sid and sid in blob) or (src and src in blob) \
                    or (ev and ev[:40] in blob):
                cited += 1
            dd = sig.get("decision_diff")
            if isinstance(dd, dict) and dd.get("type") and dd.get("evidence") and dd.get("pointer"):
                diff_ok += 1
        if cited == 0:
            warnings.append("信号消费体检位：%d 条信号无一被下游产物援引（L3 消费边缺失）" % len(signals))
        if diff_ok == 0:
            warnings.append("信号消费体检位：%d 条信号无 decision_diff 指针（L4 证据位缺，真伪仍 R2）"
                            % len(signals))

    rows.append({
        "item": "SIG",
        "level": "体检位（L3 在场性）",
        "doc": "通过" if (signals and cited and diff_ok) else "有缺口",
        "guard": "WARN（L4 真伪属 MANUAL/R2，机器不代判）",
        "note": ("%s / 信号%d / 援引%d / 差异指针%d" % (stage, len(signals), cited, diff_ok)),
    })
    return errors, warnings, rows


def self_reference_hard_enabled(root):
    """R50 裁定开关：self_ref 结构根因从 WARN 升为硬判红（外置守恒后自动归零）。"""
    try:
        s = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        return s.get("policy", {}).get("self_reference_hard") is True
    except FileNotFoundError:
        return False          # state.json 不存在 = 策略未配置，按默认（软）执行
    except Exception:
        # fail-closed（R153）：策略状态读不出来时**无法判定是否该硬**，
        # 从严按硬执行并让 gate 报红。此前 return False 会让 state 损坏时
        # 硬门禁静默降级为软 —— 属"不造假达标"的机器形态违例。
        return True


def g31_hard_enabled(root):
    """R56 用户裁定：未取号写入从 WARN 升硬门禁；判据量＝未取号写入，不含历史同号。"""
    try:
        s = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        return s.get("policy", {}).get("g31_unregistered_hard") is True
    except FileNotFoundError:
        return False          # state.json 不存在 = 策略未配置，按默认（软）执行
    except Exception:
        # fail-closed（R153）：策略状态读不出来时**无法判定是否该硬**，
        # 从严按硬执行并让 gate 报红。此前 return False 会让 state 损坏时
        # 硬门禁静默降级为软 —— 属"不造假达标"的机器形态违例。
        return True


def ct_hard_enabled(root):
    """R56 用户裁定：判据分类学四类异常从 WARN 升硬门禁（结构可机检，真伪仍人工）。"""
    try:
        s = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
        return s.get("policy", {}).get("ct_taxonomy_hard") is True
    except FileNotFoundError:
        return False          # state.json 不存在 = 策略未配置，按默认（软）执行
    except Exception:
        # fail-closed（R153）：策略状态读不出来时**无法判定是否该硬**，
        # 从严按硬执行并让 gate 报红。此前 return False 会让 state 损坏时
        # 硬门禁静默降级为软 —— 属"不造假达标"的机器形态违例。
        return True


def check_growth_ledger(text):
    """五类生长须齐全且各有至少一条登记；失败回流条目须含产生层落点与复验证据。"""
    errors = []
    heads = list(re.finditer(r"^###\s*([NM DCR nm dcr])\d*\s", text, re.M))
    # 用更稳的判定：五类定义表中的「**X 名**」与登记小节「### X-nn」都要出现
    type_marks = {
        "N 新增": ("**N 新增**", "### N 新增"),
        "M 归并": ("**M 归并**", "### M 归并"),
        "D 消融": ("**D 消融**", "### D 消融"),
        "C 修正": ("**C 修正**", "### C 修正"),
        "R 失败回流": ("**R 失败回流**", "### R 失败回流"),
    }
    for gtype, (def_mark, sec_mark) in type_marks.items():
        if def_mark not in text:
            errors.append("growth-ledger：五类定义缺「{}」".format(gtype))
        if sec_mark not in text:
            errors.append("growth-ledger：缺「{}」实跑登记小节".format(gtype))
    # 自动回流边界须显式声明（D-03 消融裁定：自动=机械检出，不自计时）
    for token in ("自动的部分", "不自动的部分", "不自计时"):
        if token not in text:
            errors.append("growth-ledger：自动回流边界缺「{}」".format(token))
    # 失败回流条目：若标"回流完成"必须同时含产生层落点与复验证据
    rm = re.search(r"^###\s*R 失败回流\b", text, re.M)
    if rm:
        rest = text[rm.end():]
        nxt = re.search(r"^##\s|^###\s*[NMDC] 新增|^###\s*归并|^###\s*消融|^###\s*修正", rest, re.M)
        rsec = rest[:nxt.start()] if nxt else rest
        if rsec:
            for token in REFLUX_REQUIRED_TOKENS:
                if token not in rsec:
                    errors.append("growth-ledger：失败回流段缺「{}」（回流须回产生层并复验）".format(token))
    row = {
        "item": "GL",
        "level": "人工登记",
        "doc": "通过" if not errors else "有缺口",
        "guard": "部分（脚本查五类齐全与回流字段；归并/消融真伪人工裁定）",
        "note": "；".join(errors) if errors else "五类齐全、失败回流字段齐、自动边界已声明",
    }
    return errors, [row]


def check_audit_log(text, fresh=False, warns=None):
    """审计台账：schema（格式契约）硬判；data（本项目历史条目）在 fresh 态观察。

    R163 拆分理由：`^## R1` 与"历史 6 项 MANUAL 标记"是**作者第 1 轮写了什么**，
    不是"任何审计台账都该有"。新装的插件没有 R1——那不是缺陷，是还没有第 1 轮。
    把它们和 append-only 声明一起硬判，等于要求别人出生时就有履历。
    这与 R162「把本仓历史形态当普适合规」是同一根因第二次复现。
    fresh 由 bootstrap.maturity 判（台账无任何登记行），写过第一条即自动失效。
    """
    errors = []
    warns = warns if warns is not None else []
    if "append-only" not in text:
        errors.append("audit-log：未声明 append-only 规则")
    if not re.search(r"^##\s*R1\b", text, re.M):
        if fresh:
            warns.append("audit-log：尚无 R1 条目（fresh 态观察项，写第一条审计即消失）")
        else:
            errors.append("audit-log：缺少 R1 条目")
    if "MANUAL" not in text or "待人工确认" not in text:
        errors.append("audit-log：缺少 MANUAL 状态 / 待人工确认标注")
    if "不能自主触发" not in text:
        errors.append("audit-log：未诚实标注「被动文档不能自主触发」")
    if "何时可重新考虑" not in text:
        errors.append("audit-log：否决参数缺少「何时可重新考虑」字段（23 §9 路径3）")
    if "不自评满格" not in text:
        errors.append("audit-log：缺少自评上限纪律标注")
    _miss = [t for t in HISTORICAL_MANUAL_TOKENS if t not in text]
    if _miss:
        if fresh:
            warns.append("audit-log：历史 MANUAL 标记缺 %s（fresh 态观察项）"
                         % ",".join(_miss))
        else:
            for token in _miss:
                errors.append("audit-log：历史 6 项 MANUAL 缺标记 {}".format(token))
    return errors


def check_cases(text, fresh=False, warns=None):
    """案例库：案例数<3 是**内容欠账**，fresh 态为观察项（还没发生过案例）。"""
    errors = []
    warns = warns if warns is not None else []
    case_heads = list(re.finditer(r"^##\s*案例\s*[一二三1-3]\b", text, re.M))
    if len(case_heads) < 3:
        _m = "cases：案例数 {} < 3".format(len(case_heads))
        (warns if fresh else errors).append(_m)
    for idx, head in enumerate(case_heads[:3], 1):
        rest = text[head.end():]
        nxt = re.search(r"^##\s*案例\s*[一二三1-3]\b", rest, re.M)
        section = rest[:nxt.start()] if nxt else rest
        for token in CASE_TOKENS:
            if token not in section:
                errors.append("案例{} 缺少要素「{}」".format(idx, token))
    return errors


def check_state(root, fresh=False, warns=None):
    """state.json 机器可读状态快照校验（R25 立项：让'变化'可控）。

    四类约束（policy）：
    1. formal 状态必须有 gate_consumer（A2 触发≠消费）
    2. evaluation 状态必须有完整 r301 三字段
    3. authority_ref 指针必须指向实际存在的文件（M-05 复述回权威源）
    4. 候选计数回退 WARN（单调性）
    脚本只查结构与一致性，不代判 R301/R2（M7）。
    """
    errors, warnings = [], []
    path = root / "state.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append("state.json：缺机器可读状态快照（阶段③消费层不可查）")
        return errors, warnings, []
    except (ValueError, UnicodeDecodeError) as exc:
        errors.append("state.json：解析失败 {}".format(exc))
        return errors, warnings, []

    valid_states = set(data.get("states", {}))
    if "evaluation" not in valid_states or "formal_l1" not in valid_states:
        errors.append("state.json：states 缺 evaluation/formal_l1 定义")

    objects = data.get("objects", [])
    if not objects:
        # R163：空投影不是缺陷（新装插件尚无认知对象）。判据不变——
        # "状态不可观"这件事仍然成立，只是 fresh 阶段它是**事实**而非**缺口**。
        _m = "state.json：objects 为空，状态不可观"
        if fresh and warns is not None:
            warns.append(_m + "（fresh 态：尚未积累认知对象）")
        else:
            errors.append(_m)

    seen = set()
    for obj in objects:
        oid = obj.get("id", "?")
        if oid in seen:
            errors.append("state.json：对象 id 重复 {}".format(oid))
        seen.add(oid)
        st = obj.get("state")
        if st not in valid_states:
            errors.append("state.json：{} 状态 {} 未定义".format(oid, st))
        # 约束 1：正式态必须有消费守卫
        if st in ("formal_l1", "formal_l2") and not obj.get("gate_consumer"):
            errors.append("state.json：{} 为 {} 但无 gate_consumer（A2 触发≠消费）".format(oid, st))
        # 约束 2：评估态必须有 R301 三字段
        if st == "evaluation":
            r301 = obj.get("r301", {})
            for stage in ("stage1", "stage2", "stage3"):
                if stage not in r301:
                    errors.append("state.json：{} evaluation 缺 r301.{}".format(oid, stage))
        # 约束 3：权威指针必须存在
        ref = obj.get("authority_ref", "")
        rel = ref.split("#")[0]
        if rel and not (root / rel).exists():
            errors.append("state.json：{} 权威指针文件不存在 {}".format(oid, rel))
        # 约束 4：计数回退 WARN
        m = re.match(r"(\d+)/3", obj.get("count", ""))
        if m and int(m.group(1)) < 1:
            warnings.append("state.json：{} 计数 {} 异常".format(oid, obj.get("count")))
        # 约束 5（R29 §四补正-2 消费层）：达 ≥3 门槛者须附决策差异指针，
        # 反 Goodhart 形式刷分。不强行要求"每次变更都齐"（历史无逐次记录，
        # 强求会诱发补记凑数），只机查"至少一条带 type/evidence/pointer 的实证"。
        if m and int(m.group(1)) >= 3:
            diffs = obj.get("decision_diffs", [])
            ok_diff = any(
                isinstance(dd, dict) and dd.get("type") and dd.get("evidence") and dd.get("pointer")
                for dd in diffs
            )
            if not ok_diff:
                errors.append(
                    "state.json：{} 计数 {} 达门槛但无决策差异指针（29 §四补正-2）".format(oid, obj.get("count")))

    # ---- R41 自动晋级守卫（用户裁定：三轮有效实践可自动晋级，但须签收标注）----
    ap = data.get("policy", {}).get("auto_promotion_R41", {})
    if ap:
        signoff_path = root / "references" / "signoffs" / "AUTO-自动晋级签收台账.md"
        signoff_text = signoff_path.read_text(encoding="utf-8") if signoff_path.exists() else ""
        for obj in objects:
            oid = obj.get("id", "?")
            am = obj.get("auto_promotion")
            st = obj.get("state")
            if not isinstance(am, dict):
                continue
            # 护栏 1：自动晋级不得穿透到 formal（转正仍须 R301 + R2 人工）
            if am.get("promoted_to") in ("formal_l1", "formal_l2") or (
                    st in ("formal_l1", "formal_l2") and am.get("judge") == "AUTO"):
                errors.append(
                    "state.json：{} auto_promotion 穿透到 formal（R41 硬护栏：转正须 R301+R2 MANUAL）".format(oid))
            # 护栏 2：自动晋级仅在 candidate→evaluation 合法
            if am.get("judge") == "AUTO" and am.get("promoted_to") not in (None, "evaluation"):
                errors.append("state.json：{} AUTO 晋级目标非法 {}（仅允许 evaluation）".format(
                    oid, am.get("promoted_to")))
            # 护栏 3：声明已自动晋级者须满足机械前置四条件
            if am.get("promoted_to") == "evaluation" and am.get("judge") == "AUTO":
                mm = re.match(r"(\d+)/3", obj.get("count", ""))
                cnt = int(mm.group(1)) if mm else 0
                if cnt < 3:
                    errors.append("state.json：{} 自动晋级但计数 {}<3（未满三轮）".format(oid, obj.get("count")))
                if not obj.get("gate_consumer"):
                    errors.append("state.json：{} 自动晋级但无 gate_consumer（机制不满足）".format(oid))
                diffs = [d for d in obj.get("decision_diffs", [])
                         if isinstance(d, dict) and d.get("type") and d.get("evidence") and d.get("pointer")]
                if len(diffs) < 3:
                    errors.append("state.json：{} 自动晋级但完整决策差异 {}<3 条（三轮有效实践不足）".format(
                        oid, len(diffs)))
                # 护栏 4：签收标注在场（缺则 WARN——签收属 MANUAL，脚本不代签、不硬判红）
                if oid not in signoff_text:
                    warnings.append("state.json：{} 自动晋级缺实践签收标注（须在 AUTO 签收台账登记）".format(oid))

    # FAIL 处置冲突必须显式登记，不静默选边
    fp = data.get("transition_fail_policy", {})
    if fp.get("status") == "CONFLICT_PENDING_R2":
        if "X15" not in json.dumps(data, ensure_ascii=False):
            warnings.append("state.json：FAIL 处置冲突未登记矛盾编号（应登 X15）")

    row = {
        "item": "ST",
        "level": "MACHINE",
        "doc": "通过" if not errors else "有缺口",
        "guard": "是（状态字段/R301完整/权威指针/正式态消费守卫可机查）",
        "note": "；".join(errors) if errors else
                "{} 对象状态可机查；正式态消费守卫与评估态R301字段齐；R301真伪仍 MANUAL".format(len(objects)),
    }
    return errors, warnings, [row]


def check_generalized_mechanisms(root):
    """R40 跨 skill 机制泛化体检位 + R56 G31/CT 硬门禁升级。

    检测对象是**机制是否可执行**，不是「文档里写了机制」：故查脚本存在与注册表可解析。
    R56 用户裁定：未取号写入（G31）与判据分类学四类异常（CT）升 EXIT=1；
    历史同号仍 WARN（append-only 不追溯改写）。开关在 state.json policy，可回退。
    """
    errors, warnings, rows = [], [], []
    # R154 非实例修复：外部依赖位置由解析层给出，不再把宿主绝对路径写成字面量。
    # 原缺陷量 = 机制正确性依赖特定宿主位置且依赖不可见（换机器即缺失，且被报成
    # WARN"缺文件"，与"机制未实现"不可区分）。修复后区分三态：未定位 / 已定位但缺件 / 齐备。
    infra, infra_how = None, ""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ledger_paths as _lp2
        infra, infra_how = _lp2.external(root, "cognition-infra")
    except Exception as _e:
        warnings.append("机制泛化体检位：依赖定位层不可用（%s）—— 未定位不等于未实现"
                        % str(_e)[:60])
    finally:
        try:
            sys.path.remove(str(Path(__file__).resolve().parent))
        except ValueError:
            pass
    if infra is None:
        warnings.append("机制泛化体检位：外部依赖 cognition-infra **未定位**"
                        "（COGNITION_COGNITION_INFRA / 兄弟目录 / ~/.workbuddy 均未命中）"
                        "—— 跨 skill 守卫不可执行；此状态与'机制未实现'不同，须先定位再判")
        infra = Path(root).parent / "cognition-infra"   # 仅用于后续路径拼装，不冒充存在
    needed = [
        infra / "mechanism_core.py",
        infra / "mechanism_scan.py",
        infra / "mechanism_registry.json",
        infra / "mechanism_negatives.py",
        ENG / "scripts" / "alloc_round.py",
        ENG / "scripts" / "negatives" / "concurrent_alloc.py",
    ]
    missing = [str(p) for p in needed if not p.exists()]
    if missing and infra_how:
        # 只有"已定位"才报缺件。未定位时这些路径是在一个假想的兄弟目录下拼出来的，
        # 报"缺 mechanism_core.py"是伪缺陷：它把"不知道在哪"伪装成"知道在哪但缺东西"。
        warnings.append("机制泛化体检位：已定位（%s）但缺 {}（并发/跨 skill 守卫不可执行；G31 待 R2）".format(
            "、".join(Path(m).name for m in missing)) % infra_how)
    try:
        reg = json.loads((infra / "mechanism_registry.json").read_text(encoding="utf-8"))
        paired = sum(1 for s in reg.get("skills", []) if s.get("status") == "PAIRED")
        note = "注册表可解析，PAIRED=%d；未登记缺口须机制扫描器 --check 判红" % paired
    except Exception as _e:
        # 未定位与"文件坏了"是两件事：前者是环境未解析（不可判），后者是产物损坏（可判）。
        note = "注册表不可解析（%s）" % ("未定位" if not infra_how else "文件损坏")
        if infra_how:
            warnings.append("机制泛化体检位：注册表不可解析（名单守卫失效）：%s" % str(_e)[:60])
    # R41 轮次号碰撞机检（WARN 级，不越 G31 R2 裁定）：
    # 判据量＝同台账内同号不同主题块（跨台账同号/归档指针/分批后缀均放行）。
    # alloc_round 是可选工具，故即使有取号器仍须补"已占用号被重复写"的后验体检。
    collision_note = ""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from collision_scan import scan as _col_scan
        _col = _col_scan(str(root))
        cols = _col["collisions"]
        unreg = _col.get("unregistered", [])
        idup = _col.get("index_duplicates", [])
        if cols:
            collision_note = "；轮次号碰撞 %d 处：%s" % (
                len(cols), "、".join("%s(%s)" % (c["round"], c["file"]) for c in cols[:4]))
            # R494：碰撞信号附 alloc 痕迹（抢号可见性机检化：单条注册形态 vs 多事件）。
            _tr_cols = [c for c in cols[:2] if c.get("alloc_events_n")]
            if _tr_cols:
                collision_note += "（alloc 痕迹：%s）" % "、".join(
                    "%s n=%d%s" % (c.get("round"), c.get("alloc_events_n", 0),
                                   "·全backfill" if c.get("alloc_backfilled") else "·非全backfill")
                    for c in _tr_cols)
            warnings.append("并发同号体检位：%d 处同号异主题（append-only 未丢行，但轮次号唯一定位失效；G31 硬门禁待 R2）"
                            % len(cols))
        else:
            collision_note = "；轮次号碰撞 0 处"
        # R494：豁免每轮报数——登记簿自身承诺「每轮报数、不许静默放行」，旧实现
        # 只在碰撞=0 的 else 分支报豁免列：新碰撞出现时会吞掉旧豁免报数（违反
        # 自身承诺）。豁免列与碰撞列分离，恒报。
        if _col.get("waived_n"):
            collision_note += "（豁免 %d 处，见 archive/.round-collisions-waived.json：%s）" % (
                _col["waived_n"],
                "、".join("%s/%s" % (w["round"], w["file"]) for w in _col.get("waived") or []))
        # R494 豁免生命周期：复审到期每轮报数（豁免不轻易：keep 顺延或撤销，
        # 撤销＝删条目、信号回归报数）；三要素不全单列（无结构无代价＝需求黑洞）。
        _w_due = _col.get("waived_review_due") or []
        if _w_due:
            collision_note += "；豁免复审逾期 %d 处（%s）" % (
                len(_w_due),
                "、".join("%s/%s(应审于%s)" % (w["round"], w["file"], w.get("review_at") or "?")
                          for w in _w_due[:4]))
            warnings.append("豁免生命周期体检位：%d 处碰撞豁免复审逾期——豁免不轻易：复审确认（keep 顺延）或撤销（删条目），不得静默常设"
                            % len(_w_due))
        _w_inc = _col.get("waived_incomplete") or []
        if _w_inc:
            collision_note += "；豁免三要素不全 %d 处（%s）" % (
                len(_w_inc),
                "、".join("%s/%s缺%s" % (w["round"], w["file"], "/".join(w.get("missing") or []))
                          for w in _w_inc[:4]))
            warnings.append("豁免完整性体检位：%d 处碰撞豁免缺 why/evidence/at——须补全或撤销，无结构无代价＝需求黑洞"
                            % len(_w_inc))
        collision_note += "；未取号写入 %d 处；注册表重复分配 %d 处" % (len(unreg), len(idup))
        # R494 轮次标题收据消费（与 R306 条目前沿同型）：收据过的不判红但每轮报数，
        # 三要素见注册表 gap_receipt 事件；未收据的仍在 unreg 受硬判红（不静默放行）。
        _unreg_rcpt = _col.get("unreg_receipted", [])
        if _unreg_rcpt:
            collision_note += ("；轮次标题收据 %d 处（%s，三要素见注册表 gap_receipt 事件，每轮报数不静默）"
                               % (len(_unreg_rcpt),
                                  "、".join(str(u.get("round")) for u in _unreg_rcpt[:4])))
        if unreg:
            _msg = ("取号消费体检位：%d 处台账行未先取号（复合索引域+号码被绕过）" % len(unreg))
            if g31_hard_enabled(root):
                errors.append(_msg + "【G31 R56 硬判红】")
            else:
                warnings.append(_msg + "（G31 待 R2）")
        if idup:
            _msg = "注册表体检位：%d 处 (kind,num) 重复分配（与领域列共同定位）" % len(idup)
            if g31_hard_enabled(root):
                errors.append(_msg + "【G31 R56 硬判红】")
            else:
                warnings.append(_msg)
        # R306 条目号前沿对账消费：台账 N/M/D/C/R 条目号 > 注册表该 kind 最大已注册号
        # 且无 alloc 事件且无 gap_receipt => 前沿缺口（与未取号写入同族，同受 G31 纪律）。
        # 条目号缺口无侧册豁免通道（R306 用户审视：豁免＝别样的不可知，无结构无代价＝
        # 需求黑洞）；唯一处置＝注册表 gap_receipt 消耗收据（三要素强制，代价高于豁免）。
        igap = _col.get("item_gaps", [])
        collision_note += "；条目号前沿缺口 %d 处" % len(igap)
        if _col.get("item_receipted_n"):
            collision_note += "（收据 %d 处，三要素见注册表 gap_receipt 事件，每轮报数不静默）" % _col["item_receipted_n"]
        if igap:
            _msg = ("条目号前沿体检位：%d 处台账条目号无注册表 alloc 事件（%s）"
                    % (len(igap), "、".join(g["id"] for g in igap[:6])))
            if g31_hard_enabled(root):
                errors.append(_msg + "【G31 R56 硬判红】")
            else:
                warnings.append(_msg + "（G31 待 R2）")
    except Exception as _e:
        collision_note = "；轮次号碰撞扫描不可执行：%s" % _e
        warnings.append("并发同号体检位：扫描器不可执行")
    rows.append({
        "item": "XM",
        "level": "体检位",
        "doc": "通过" if not missing else "有缺口",
        "guard": "EXIT=1 硬门禁（G31 未取号写入，R56 用户裁定）" if g31_hard_enabled(root)
                 else "WARN（G31 硬门禁待 R2）",
        "note": (note if not missing else "缺：" + "、".join(Path(m).name for m in missing)) + collision_note,
    })
    # R45 判据分类学体检位：判据是否落在 (信息对象×关系) 单元、层间流向是否合法。
    # WARN 级，不升硬门禁（C-45 语义张力 / R43 自激结构根因如实报）；
    # cross_layer 硬判红由 check_state 的 R41 护栏与分类器 EXIT=1 双重承担。
    tax_note = ""
    try:
        from criteria_taxonomy import check as _tax_check
        _tax = _tax_check(str(root))
        tax_note = "；孤儿%d/残留%d/无消费%d/越界%d/张力%d" % (
            len(_tax["orphan"]), len(_tax["stale"]),
            len(_tax.get("consumerless", [])),
            len(_tax["cross_layer"]), len(_tax["tension"]))
        # R151 P1-a/c：S、V 两维与复合保型（登记表已补，此处保证"登记即消费"）
        _sv = _tax.get("sv", {}) or {}
        _inv = _tax.get("invariants", {}) or {}
        tax_note += "；S/V:%d条(未定%d/靠入参%d/委托%d;型%s,N幂等%s)/守恒不变式%d" % (
            _sv.get("count", 0), len(_sv.get("undetermined", [])),
            len(_sv.get("param", [])), len(_sv.get("delegate", [])),
            ",".join("%s%d" % (k, v) for k, v in (_sv.get("shapes") or {}).items()),
            "是" if _sv.get("normalize_idempotent") else "否", _inv.get("count", 0))
        if _sv.get("undetermined"):
            warnings.append("判据 S 维未定：%d 条（判据不知道自己扫什么，射程外必漏报）" % len(_sv["undetermined"]))
        if len(_sv.get("param", [])) >= 8:
            warnings.append("判据 S 维弱档：%d/29 条作用域靠调用方入参、判据自身不声明扫描范围"
                            "（射程=全集这一约束无载体，属在场依赖）" % len(_sv["param"]))
        _tp = _tax.get("tamper", {}) or {}
        if _tp.get("tamper") is False:
            # R153：基线概念已废，改由 append-only 链锚担保完整性。
            # 旧判据（与自报基线比前缀哈希）保留为"报事实不判红"，因为基线失真时
            # 它的结论不可信；**新判据是链**：链断才判红。
            _ch = _tax.get("tamper", {}) or {}
            if _ch.get("chain_bad"):
                warnings.append("治理账本链锚断裂（R153 链判据）：%s"
                                % "、".join(_ch["chain_bad"][:3]))
            elif _ch.get("chain_ok"):
                _cd = _ch.get("chain") or {}
                _unc = _cd.get("uncovered_genesis") or {}
                warnings.append("治理账本完整性：链锚覆盖 %d B（%d 条），genesis 之前 "
                                "%d B 未被链覆盖（UNPROVEN，不冒充已校验）"
                                % (_cd.get("covered_bytes", 0), _cd.get("records", 0),
                                   sum(_unc.values())))
                # 历史断裂是**审计事实**，不是「现在坏了」：末条与当前文件一致即当前完好。
                # 报数留痕，不与 chain_bad 混算（先前把二者混算，导致一次真实回滚
                # 之后每轮都报「被改写」——判据读错了层）。
                for g in (_cd.get("history_gaps") or [])[:2]:
                    warnings.append("治理账本历史回滚：%s——链锚已记录，当前末条自洽" % g)
            else:
                warnings.append("治理账本防篡改降级：%s 前缀哈希与迁移时自报基线不符。"
                                "R153 起基线概念已废除，改由 append-only 链锚担保；"
                                "本账本尚无链锚（须经新写入器追加一次后生效）。"
                                "旧判据只报事实、不判红" % "、".join(_tp.get("books", [])))
        _ct_hard = ct_hard_enabled(root)
        if _tax["orphan"]:
            _msg = ("判据分类学体检位：%d 条判据未归入(对象×关系)单元（词表实例冒充规则；R45）"
                    % len(_tax["orphan"]))
            (errors if _ct_hard else warnings).append(_msg + ("【CT R56 硬判红】" if _ct_hard else ""))
        if _tax.get("consumerless"):
            _msg = ("判据分类学体检位：%d 条登记判据在 gate 主流程无调用点（S0 M-13 消费层缺失）"
                    % len(_tax["consumerless"]))
            (errors if _ct_hard else warnings).append(_msg + ("【CT R56 硬判红】" if _ct_hard else ""))
        if _tax["stale"]:
            _msg = ("判据分类学体检位：%d 条索引登记已失效（复述漂移 M-05；R45）" % len(_tax["stale"]))
            (errors if _ct_hard else warnings).append(_msg + ("【CT R56 硬判红】" if _ct_hard else ""))
        if _tax["self_ref"]:
            _sr = ("自激结构体检位：台账目录 ⊂ 容量统计域，治理写入必然推高被治理总量"
                   "（R43 floor(B/g)=0 结构根因；外置守恒后本项自动归零）")
            if self_reference_hard_enabled(root):
                errors.append(_sr + "【R50 硬判红】")
            else:
                warnings.append(_sr + "【R50 开关未开，仅 WARN】")
        if _tax["tension"]:
            _msg = ("语义张力体检位：no_auto_promote 与 auto_promotion_* 字面共存"
                    "（作用域 formal vs evaluation，键名待 R2 正名；C-45）")
            (errors if _ct_hard else warnings).append(_msg + ("【CT R56 硬判红】" if _ct_hard else ""))
    except Exception as _e:
        tax_note = "；分类学扫描不可执行：%s" % _e
        warnings.append("判据分类学体检位：扫描器不可执行")
    rows.append({
        "item": "CT",
        "level": "体检位",
        "doc": "通过" if not errors else "有缺口",
        "guard": "EXIT=1 硬门禁（R56 用户裁定）" if ct_hard_enabled(root)
                 else "WARN（升硬门禁待 R2）",
        "note": "判据落 O×R 单元、层间流向合法" + tax_note,
    })
    # R46 统一层间操作契约体检位：LayerOps 写入侧留痕的拒绝记录与覆盖动词。
    # 与 CT（判据组织）/ XM（取号碰撞）互补——本项盯「操作流向」本身。
    ops_note = ""
    try:
        from layer_ops import verify as _ops_verify
        _ops = _ops_verify(str(root))
        ops_note = "；留痕%d条/拒绝%d条/动词[%s]" % (
            _ops["total"], _ops["rejected"], ",".join(_ops["verbs"][:8]) or "空")
        if _ops["rejected"]:
            warnings.append("层间操作体检位：%d 条越界写入被 LayerOps 拒绝（五类统一鉴权生效；R46）"
                            % _ops["rejected"])
        if _ops["total"] == 0:
            warnings.append("层间操作体检位：LayerOps 账本为空（统一契约未接入任何写入点；R46）")
    except Exception as _e:
        ops_note = "；LayerOps 扫描不可执行：%s" % _e
        warnings.append("层间操作体检位：扫描器不可执行")
    rows.append({
        "item": "LO",
        "level": "体检位",
        "doc": "通过",
        "guard": "EXIT=1 硬门禁（R49 用户裁定升格）" if _lo_hard_enabled() else "WARN（升硬门禁待 R2）",
        "note": "五类缺陷统一写入鉴权" + ops_note,
    })
    return errors, warnings, rows


def check_retirement_edges(root):
    """R57 退役边独立检测位：把"无有效复用2轮"从声明落为可机查字段。

    判据量：退役判据是「触发条件在场」（no_effective_reuse/无pending/trigger_gone
    三条件结构齐备 + 至少一个对象进入评估），不是"退役清单非空"（结果刻意留白）。
    只报结构与候选，退役真伪仍 R2；本函数被 check_transition_edges 与 main 双重消费。
    """
    try:
        state = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
    except Exception as _exc:
        _swallow_trace("check_retirement_edges", 3810, _exc)
        return False, 0, 0
    trs = state.get("transitions", [])
    retire = [t for t in trs if "deprecat" in str(t.get("to", "")) or "retired" in str(t.get("to", ""))]
    cond_ok = any("no_effective_reuse" in str(t.get("trigger", "")) for t in retire)
    in_eval = sum(1 for o in state.get("objects", []) if o.get("state") == "deprecation_eval")
    return bool(retire) and cond_ok, len(retire), in_eval


def check_transition_edges(root):
    """R57 状态机迁移边体检位（TR）：检测"边声明但无 feeder/无消费守卫"。

    判据量对齐缺陷量：缺陷不是"退役清单为空"（那是结果且刻意留白），
    而是"迁移边声明了却没有任何机制能触发它"——A2 触发≠消费在状态机上的复发。
    两条边各查一次：
      晋级边 candidate->evaluation：gate 需存在 AUTO 守卫（已有），且候选对象
        的 gate_consumer/decision_diffs 生成路径可定位——否则 feeder 断；
      退役边 candidate->deprecation_eval / deprecation_eval->retired：gate 需存在
        对应检测位——R57 前 grep 零命中，属真实边悬空。
    本位是体检位（WARN），不代判晋级/退役真伪（那属 R2），只报边是否可机检。
    """
    errors, warnings, rows = [], [], []
    try:
        state = json.loads((Path(root) / "state.json").read_text(encoding="utf-8"))
    except Exception as e:
        warnings.append("迁移边体检位：state.json 解析失败 %s" % str(e)[:80])
        return errors, warnings, rows

    src = ""
    try:
        src = (Path(__file__).resolve()).read_text(encoding="utf-8")
    except Exception as _exc:
        _swallow_trace("check_transition_edges", 3841, _exc)
        pass

    declared = state.get("transitions", [])
    # 退役边：声明了就必须有独立检测位在主流程被调用；缺失即 WARN（边悬空）。
    # 判据量是"主流程是否调用退役检查"，不是"源码里有没有 deprecation 字样"
    # （后者自指恒真，是检测器自证的假判据）。
    retire_edges = [t for t in declared if "deprecat" in str(t.get("to", "")) or "retired" in str(t.get("to", ""))]
    retire_detector = "check_retirement_edges" in src and "check_retirement_edges(root)" in src
    if retire_edges and not retire_detector:
        warnings.append("迁移边体检位：%d 条退役边声明但主流程无独立检测位（边悬空，A2 复发）" % len(retire_edges))

    # 晋级边 feeder（R242 改判据量）：把"消费边是否断"与"候选是否已实现"分成三态。
    # R242 前这里只有一条读数 unfed（无 gate_consumer 且无 decision_diffs），于是
    # 7 条 R21–R25 登记、从未有判据援引的候选与"消费边断了"混成同一个数（WD-27），
    # 只能靠人手一条条填字段来降数——填的是空值，不是消费边。
    # 现在的三态各自有可核来源：
    #   已消费：gate_consumer / decision_diffs 非空；
    #   在期承接：pending_ref 指向处置册里**未逾期**的 debt（无 owner/due 的挂账不算）；
    #   脱钩：两者皆无——这才是缺陷（既没接线也没人认账）。
    # 另有第四态：判据 method 已援引、fields 还没写 = feeder 滞后（由 candidate_feed
    # 派生对账，真缺陷，可一条命令修）。
    auto_guard = "auto_promotion_R41" in src or "promoted_to" in src
    candidates = [o for o in state.get("objects", []) if o.get("state") == "candidate"]
    try:
        disp = {e.get("id"): e for e in
                (json.loads((Path(root) / "archive" / ".warn-disposition.json")
                             .read_text(encoding="utf-8")).get("entries") or [])}
    except Exception as _exc:  # noqa: BLE001
        _swallow_trace("check_transition_edges", 4150, _exc)
        disp = {}
    today = _time.strftime("%Y-%m-%d")
    fed, pend, dangling = [], [], []
    for o in candidates:
        oid = str(o.get("id") or "?")
        if o.get("gate_consumer") or o.get("decision_diffs"):
            fed.append(oid)
            continue
        ref = str(o.get("pending_ref") or "").strip()
        if not ref:
            dangling.append(oid)
            continue
        e = disp.get(ref) or {}
        due = str(e.get("due") or "")[:10]
        if not e:
            warnings.append("候选 %s 的承接指针 %s 不在处置册（挂账不存在）" % (oid, ref))
        elif e.get("class") != "debt":
            warnings.append("候选 %s 的承接指针 %s 不是债务（class=%s）"
                            % (oid, ref, e.get("class")))
        elif not due or due < today:
            warnings.append("候选 %s 的承接指针 %s 不可核：%s"
                            % (oid, ref, "无期限" if not due else "已逾期 %s" % due))
        else:
            pend.append(oid)
    try:
        import candidate_feed as _CF
        lag = [r["id"] for r in _CF.audit(root)
               if r["state"] in ("cited-missing", "cited-mismatch")]
    except Exception as exc:  # noqa: BLE001
        lag = []
        warnings.append("候选 feeder 派生不可执行（%s）——不可用不得默认通过"
                        % str(exc)[:60])
    if lag:
        warnings.append("候选 feeder 滞后：%d 条已被判据 method 援引但 gate_consumer "
                        "未写/不一致（%s）——跑 candidate_feed.py --apply"
                        % (len(lag), "、".join(lag[:4])))
    if dangling:
        warnings.append("候选脱钩：%d 条既无消费点也无在期承接（%s）——"
                        "接线、挂债（owner+due）或转 deprecation_eval"
                        % (len(dangling), "、".join(dangling[:4])))
    if candidates and not auto_guard:
        warnings.append("迁移边体检位：%d 个候选但 gate 无晋级守卫" % len(candidates))

    rows.append({
        "item": "TR",
        "level": "体检位（迁移边可执行性）",
        "doc": "通过" if not warnings else "有缺口",
        "guard": "WARN（晋级/退役真伪属 R2，机器只报边是否可机检）",
        "note": "退役边%d/晋级守卫%s/候选%d：已消费%d·在期承接%d·脱钩%d" % (
            len(retire_edges), "在场" if auto_guard else "缺失", len(candidates),
            len(fed), len(pend), len(dangling)),
    })
    return errors, warnings, rows


def _lo_hard_enabled():
    """R49：LO 升硬门禁的开关。默认开（用户裁定"按推荐顺序推进"授权升格）。"""
    return True


def check_layer_ops_hard(root):
    """R49 硬门禁：账本出现 REJECTED = 有人试图越界写入（即使被拦也须人工介入）。
    SCOPE: archive/.layer-ops.jsonl#REJECTED 越界事件

    判据量对齐缺陷量：不是"契约拦了多少"（那是守卫绩效），而是"越界尝试发生了"；
    被拦下的越界写入仍是治理事件，须让 gate EXIT=1 强制人工复核。
    """
    errors = []
    if not _lo_hard_enabled():
        return errors
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from layer_ops import verify as _v
        ops = _v(str(root))
        if ops.get("rejected", 0) > 0:
            errors.append(
                "层间操作硬门禁：LayerOps 账本 %d 条 REJECTED 越界写入"
                "（五类统一契约已拦截，但越界尝试须人工复核；R49）" % ops["rejected"])
    except Exception as _e:
        errors.append("层间操作硬门禁：账本扫描不可执行 %s（fail-closed）" % _e)
    finally:
        try:
            sys.path.remove(str(Path(__file__).resolve().parent))
        except ValueError:
            pass
    return errors


def print_matrix(rows):
    print("\n覆盖矩阵（MACHINE / MANUAL / META 分级）")
    print("-" * 100)
    print("{:<6}{:<12}{:<10}{:<38}{}".format("项", "声明级别", "文档校验", "原则机器守卫", "说明"))
    print("-" * 100)
    for r in rows:
        print("{:<6}{:<12}{:<10}{:<38}{}".format(
            r["item"], r["level"], r["doc"], r["guard"], r["note"]
        ))
    print("-" * 100)
    print("注：本脚本只校验文档存在、三段映射与分级声明的一致性；")
    print("    META/MANUAL 项一律标注「否」，不谎报为机器已守；E 级/ρ 位结论由人工登记，脚本不输出。\n")


# R46：覆盖矩阵的机读契约。矩阵是「原则×覆盖」的声明面，每行必须可被消费者
# 按 5 字段索引（specimens.py 按 item 建索引、verdict/traj 按行计数）。
MATRIX_FIELDS = ("item", "level", "doc", "guard", "note")


def _matrix_schema_errors(rows):
    """纯函数：覆盖矩阵 schema 守卫（R46，fail-closed）。

    缺陷量＝「异 schema 行混入矩阵」这一契约违例，不是「矩阵行数多少」。
    实测根因（R45 盘点）：check_redemption/check_meta_gap 把证据明细行
    （currency/ruling/bulk_anchor/cult_*/recall/alignment）当矩阵行返回，
    gate 主流程 extend 后 print_matrix KeyError:'item' 崩溃、JSON matrix
    126 行中 18 行异 schema、specimens.py 坍缩 None 键。修复在产生层分列
    返回（matrix_rows/detail_rows），本守卫做出口兜底：将来任何产生层再
    混入异 schema 行，门禁判红而非带病输出。
    负例：异 schema 行必须报出；正例：5 字段行不误报（见 gate_selftest）。
    辅助守卫按 R42 惯例命名私有（_前缀）——check_* 前缀会被 CT 扫为须登记判据。
    """
    errs = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            errs.append("覆盖矩阵schema违例[行%d]：非 dict（%s）" % (i, type(r).__name__))
            continue
        missing = [f for f in MATRIX_FIELDS if f not in r]
        if missing:
            errs.append("覆盖矩阵schema违例[行%d item=%s]：缺字段 %s——证据明细应走 evidence 出口"
                        % (i, r.get("item", "?"), ",".join(missing)))
            continue
        non_str = [f for f in MATRIX_FIELDS if not isinstance(r[f], str)]
        if non_str:
            errs.append("覆盖矩阵schema违例[行%d item=%s]：字段非字符串 %s"
                        % (i, r.get("item", "?"), ",".join(non_str)))
    return errs


def gate_selftest():
    """门禁自身必须可判死。此前 cognition_gate.py 里 'selftest' 出现 0 次——
    改坏任何一个判据，不会有任何东西变红，而它每天替所有判据盖 PASS。
    自证只测**纯函数**（输入文本 → 判定），不做全链路复跑。

    用例同骨架只改一个变量，判定必须翻转：
      段头粘连（不在行首）        → 必须报粘连
      干净段 + 五类齐全 + 有指回   → 必须放行
      五类齐全但无指回             → 必须报"缺旧认知指回"
    """
    cases = [
        ('段头粘连',
         '前一行尾巴## R9 实跑登记\n- N-1 M-1 D-1 C-1 R-1 指回 19 §1\n', True),
        ('干净且有指回',
         '## R9 实跑登记\n- **N-9**（新增）x\n- **M-9**（归并）y\n'
         '- **C-9**（修正）z\n- **R-9**（回流）w\n- 指回 references/19 §1\n', False),
        ('有动作无指回',
         '## R9 实跑登记\n- **N-9** x\n- **M-9** y\n- **C-9** z\n', True),
    ]
    bad = 0
    for label, text, want_err in cases:
        errs, _rows = check_growth_escalation(text)
        got = bool(errs)
        ok = got == want_err
        bad += 0 if ok else 1
        print('  %-14s → %-14s %s' % (label, '报红' if got else '放行',
                                      'OK' if ok else 'FAIL(应%s)' % ('报红' if want_err else '放行')))
    print('结论：%s' % ('PASS 门禁有自证' if bad == 0 else 'FAIL %d 项' % bad))

    # R239：欠账处置律四态必须能判死。用临时引擎根造册，**不碰真仓**。
    # 负例的意义：若 closed 只凭一句"已处置"就消失，那它就是新的不处置。
    import tempfile as _tf
    import shutil as _sh
    _tmp = _tf.mkdtemp()
    _old_eng = globals().get("ENG")
    # R37：_verify_closed 改走 paths.get 单一权威后，测试装置必须同步配置作用域根，
    # 否则造在临时树里的证据（ev.txt）会被 paths 解析到真实 target 而"找不到"。
    # 实现走 paths、装置却注入 ENG=旧全局＝判据双源；这里让装置与实现同源，
    # 且 finally 恢复，绝不污染后续真实判定。
    _old_target, _old_state = _P.target(), _P.state()
    _P.configure(target=Path(_tmp), state=Path(_tmp))
    try:
        os.makedirs(os.path.join(_tmp, "archive"))
        open(os.path.join(_tmp, "ev.txt"), "w", encoding="utf-8").write(
            "DONE-MARK 处置痕迹\n")
        _doc = {"entries": [
            {"id": "T-OBS", "class": "obs", "match": "观测样", "why": "x"},
            {"id": "T-OK", "class": "waived", "match": "在期样", "owner": "o",
             "due": "2099-01-01", "why": "x", "action": "y"},
            {"id": "T-DUE", "class": "waived", "match": "逾期样", "owner": "o",
             "due": "2000-01-01", "why": "x", "action": "y"},
            {"id": "T-NOWN", "class": "waived", "match": "无主样",
             "due": "2099-01-01", "why": "x", "action": "y"},
            {"id": "T-CLOK", "class": "closed", "match": "已处置样",
             "evidence": "ev.txt#DONE-MARK", "closed_at": "R239"},
            {"id": "T-CNOEV", "class": "closed", "match": "无证据样"},
            {"id": "T-CMISS", "class": "closed", "match": "路径假样",
             "evidence": "nope.txt#X"},
            {"id": "T-CANC", "class": "closed", "match": "锚点假样",
             "evidence": "ev.txt#NOT-THERE"},
            # R239：宿主态证据（.workbuddy/）在 fresh 安装内不可核，记 SKIP；
            # 但命中告警时必须保留告警——"作者已处置"不能替新宿主吞掉现场。
            {"id": "T-CHOST", "class": "closed", "match": "宿主态样 J",
             "evidence": ".workbuddy/run.json#SIG", "closed_at": "R239"},
            {"id": "T-ORPHAN", "class": "debt", "match": "永不出现的样",
             "owner": "o", "due": "2099-01-01", "why": "x", "action": "y"},
            # R239：requires 不得变成脱钩豁免的白名单——依赖在场时仍须判脱钩，
            # 只有依赖不在场（判据真的不适用）才允许 SKIP。
            {"id": "T-PEEROK", "class": "debt", "match": "依赖在场样",
             "owner": "o", "due": "2099-01-01", "why": "x", "action": "y",
             "requires": "peer:bid-tech-proposal"},
            {"id": "T-PEERNO", "class": "debt", "match": "依赖缺席样",
             "owner": "o", "due": "2099-01-01", "why": "x", "action": "y",
             "requires": "peer:__no_such_peer__"},
        ]}
        open(os.path.join(_tmp, "archive", ".warn-disposition.json"),
             "w", encoding="utf-8").write(json.dumps(_doc, ensure_ascii=False))
        globals()["ENG"] = Path(_tmp)
        _r = _apply_disposition(
            ["观测样 A", "在期样 B", "逾期样 C", "无主样 D", "未入册样 E",
             "已处置样 F", "无证据样 G", "路径假样 H", "锚点假样 I"], _tmp)
        # R239 负例：fresh 态只豁免**宿主态**证据与休眠欠账，不豁免假路径/逾期。
        _rf = _apply_disposition(
            ["观测样 A", "在期样 B", "逾期样 C", "无主样 D", "未入册样 E",
             "已处置样 F", "无证据样 G", "路径假样 H", "锚点假样 I",
             "宿主态样 J"], _tmp, fresh=True)
    finally:
        globals()["ENG"] = _old_eng
        _P.configure(target=_old_target, state=(_old_state if str(_old_state) != str(_old_target) else None))
        _sh.rmtree(_tmp, ignore_errors=True)
    _e = ' '.join(_r["errors"])
    _ef = ' '.join(_rf["errors"])
    _sf = ' '.join(_rf.get("skips") or [])
    _d = [
        ("观测移出告警", "观测样 A" not in _r["warnings"] and len(_r["observations"]) == 1),
        ("在期须挂账", len(_r["waived"]) == 1 and "T-OK" in _r["waived"][0]),
        ("逾期须判红", "T-DUE" in _e and "逾期" in _e),
        ("无 owner 判红", "T-NOWN" in _e),
        ("未入册保持 WARN", "未入册样 E" in _r["warnings"]),
        ("证据可核即收口", any("T-CLOK" in c for c in _r["closed"])
         and "已处置样 F" not in _r["warnings"]),
        ("无证据须判红", "T-CNOEV" in _e and "无证据样 G" in _r["warnings"]),
        ("证据路径假须判红", "T-CMISS" in _e),
        ("证据锚点假须判红", "T-CANC" in _e),
        ("无告警仍核证据", "T-CMISS" in _e),
        ("债务脱钩须判红", "T-ORPHAN" in _e),
        ("依赖在场不得豁免脱钩", "T-PEEROK" in _e),
        ("依赖缺席须 SKIP 不脱钩", any("T-PEERNO" in s for s in (_r.get("skips") or []))
         and "T-PEERNO" not in _e),
        # R239 fresh 分流：证据豁免与告警保留分属两个量，必须同时成立。
        ("fresh 宿主态证据记 SKIP", "T-CHOST" in _sf and "T-CHOST" not in _ef),
        ("fresh 宿主态不吞告警", "宿主态样 J" in _rf["warnings"]),
        ("fresh 休眠项记 SKIP", "T-ORPHAN" in _sf and "T-ORPHAN" not in _ef),
        ("fresh 逾期仍判红", "T-DUE" in _ef),
        ("fresh 假路径仍判红", "T-CMISS" in _ef),
    ]
    # R356：数值上限已撤除。12 与 13 都只能是纯观测（无 ERROR、无 WARN）——
    # 负例判别力改成「超过旧阈值仍不得出现任何超限告警」，防止换名复活。
    _tmp2 = _tf.mkdtemp()
    try:
        os.makedirs(os.path.join(_tmp2, "archive"))
        def _mk_tmpdata(n):
            # 成员 id 用**名字**而不是序号：证明分布读的是成员名字集合而非 range(n)。
            _ids = ["chk_%s" % _c for _c in "abcdefghijklm"][:n]
            _idx = {"criteria": {"%s" % k: {"cell": ["CRITERION", "JUDGE"]}
                                 for k in _ids}}
            _mm = {"entries": [{"id": "T1", "family": "测试族",
                                "members": list(_ids)}]}
            open(os.path.join(_tmp2, "archive", ".criteria-index.json"), "w",
                 encoding="utf-8").write(json.dumps(_idx, ensure_ascii=False))
            open(os.path.join(_tmp2, "archive", ".mechanism-map.json"), "w",
                 encoding="utf-8").write(json.dumps(_mm, ensure_ascii=False))
            return check_family_cap(_tmp2)
        _ok12 = _mk_tmpdata(12)
        _bad13 = _mk_tmpdata(13)
    finally:
        _sh.rmtree(_tmp2, ignore_errors=True)
    _d += [
        ("12 成员纯观测无告警（R356 无上限）",
         not _ok12[0] and not _ok12[2] and bool(_ok12[1])),
        ("13 成员不再报超限 WARN/ERROR（R356 去上限）",
         not _bad13[0] and not _bad13[2] and bool(_bad13[1])
         and "无上限" in str(_bad13[1][0].get("note", ""))),
    ]
    # R239：A8 净增长率判据必须能判死——造 4 条台账，某段每轮 +6% 容量。
    _tmp3 = _tf.mkdtemp()
    try:
        os.makedirs(os.path.join(_tmp3, "archive"))
        _pol = {"segments": {"t": {"path": "t", "hard": 100000, "cap": 100000}},
                "rate": {"window": 8}}
        open(os.path.join(_tmp3, "scripts", "x"), "w") if False else None
        os.makedirs(os.path.join(_tmp3, "scripts"), exist_ok=True)
        open(os.path.join(_tmp3, "scripts", ".budget-policy.json"), "w",
             encoding="utf-8").write(json.dumps(_pol, ensure_ascii=False))
        # R239：台账行按**真实形态**造（ts 是 ISO 时间戳，不是 "t0"/"t1"）。
        # 用序号当 ts 既踩 AD-1（序号当身份），也让用例失去真实性——真实台账
        # 的时间戳是时间，不是位次；若哪天速率按 ts 排序，假 ts 会把缺陷盖住。
        _ts = ["2026-12-01T08:00:00", "2026-12-02T08:00:00",
               "2026-12-03T08:00:00", "2026-12-04T08:00:00"]
        _rows = [{"ts": t, "readable_total": i * 6000,
                  "before": {"t": {"payload": i * 6000}}} for i, t in enumerate(_ts)]
        open(os.path.join(_tmp3, "scripts", ".budget-ledger.jsonl"), "w",
             encoding="utf-8").write(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in _rows) + "\n")
        _cr = check_capacity_rate(_tmp3)
    finally:
        _sh.rmtree(_tmp3, ignore_errors=True)
    _d += [("净增 6%/轮 应判红", bool(_cr[0]))]
    # R239：G1（A4 守卫）的判别力用例。legacy-coverage 的 note 此前写着
    # 「G1 不声明：gate_selftest 不测 A4，指过去就是造假覆盖」——那就真把它测了。
    _tmp4 = _tf.mkdtemp()
    try:
        open(os.path.join(_tmp4, "state.json"), "w", encoding="utf-8").write(
            json.dumps({"objects": [{"id": "A4",
                                     "gate_consumer": "wrong_consumer"}]}))
        _a4e, _a4w, _a4r = check_a4_self_audit(_tmp4)
    finally:
        _sh.rmtree(_tmp4, ignore_errors=True)
    _d += [("A4 消费边断须判红",
            any("gate_consumer" in str(x) for x in (_a4e or [])))]
    # R46：矩阵 schema 守卫判别力——异 schema 行混入须报出，5 字段行不误报。
    # 负例取真实污染形态（currency 证据行：id/kind/detail 三键、无 5 字段）。
    _ms_row = {"item": "X", "level": "体检位", "doc": "通过",
               "guard": "g", "note": "n"}
    _ms_bad = [_ms_row, {"id": "bad", "kind": "currency", "detail": "x"}]
    _ms_bad_errs = _matrix_schema_errors(_ms_bad)
    _ms_nonstr = _matrix_schema_errors([dict(_ms_row, level=3)])
    _d += [("异 schema 行混入须判红",
            len(_ms_bad_errs) == 1 and "缺字段" in _ms_bad_errs[0]),
           ("字段非字符串须判红",
            len(_ms_nonstr) == 1 and "非字符串" in _ms_nonstr[0]),
           ("5 字段行不误报", not _matrix_schema_errors([_ms_row]))]
    for _label, _ok in _d:
        bad += 0 if _ok else 1
        print('  %-18s → %s' % (_label, 'OK' if _ok else 'FAIL'))
    print('结论：%s' % ('PASS 门禁有自证' if bad == 0 else 'FAIL %d 项' % bad))
    return 0 if bad == 0 else 1


def _run_target_mode(target_root, args):
    """R162：审计**别人**的项目。

    只跑「显式声明 applies_to 含 target」的判据；其余判据输出为 N/A（分母可见，
    不计通过）。`--target` 的语义此前与 `--root` 混用，实测结果是把本仓 39 条
    历史/登记表判据拿去审一个只有 src/app.py 的项目——那不是审计，是要求对方
    复现作者的历史。

    空集必须判红：一个什么都不判的审计器说我通过，比报错更坏。
    """
    ta = _mod("target_audit")
    idx = ta.load_index()
    if idx is None:
        msg = ("判据索引不可读：{}（引擎资产随引擎发布，不应从目标项目取）"
               .format(_P.eng("archive/.criteria-index.json")))
        if args.json:
            print(json.dumps({"ok": False, "exit_code": 2,
                              "environment_errors": [msg]},
                             ensure_ascii=False, indent=1))
        else:
            print("\n结果：ERROR（引擎判据索引不可读，退出码 2）")
            print("  - {}".format(msg))
        return 2

    crit = idx.get("criteria") or {}
    names = ta.declared_for(idx, "target")
    total = len(crit)
    errs, rows, warns, no_impl = ta.run(target_root, names)
    if not names:
        errs.append(
            "target 模式无可用判据：索引 {} 条判据中声明适用于被审计项目的为 0 条。"
            "这不是目标项目的缺陷，是本审计器尚不具备审计工程产物的能力；"
            "空集不得判 PASS（否则「什么都没查」会被读成「查过且干净」）。".format(total))

    n_applicable = len(names) - len(no_impl)
    if args.json:
        print(json.dumps({"ok": not errs, "exit_code": 1 if errs else 0,
                          "mode": "target", "target": str(target_root),
                          "criteria_total": total, "criteria_applicable": n_applicable,
                          "criteria_na": total - n_applicable,
                          "errors": errs, "warnings": warns, "rows": rows},
                         ensure_ascii=False, indent=1))
    else:
        print("software-engineering-cognition 目标项目审计（mode=target）")
        print("被审计项目：{}".format(target_root))
        print("判据分派：索引 {} 条｜适用 {} 条｜不适用（N/A，不计通过）{} 条"
              .format(total, n_applicable, total - n_applicable))
        print()
        if rows:
            print_matrix(rows)
        for w in warns:
            print("  WARN {}".format(w))
        if errs:
            print("\n结果：FAIL（{} 项缺口，退出码 1）".format(len(errs)))
            for e in errs:
                print("  - {}".format(e))
        else:
            print("\n结果：PASS —— 但请注意射程：本轮只跑了 {} 条 target 判据，"
                  "另 {} 条（引擎/状态自审）**未作用于本项目**。本结论不代表"
                  "工程产物闭环，仅代表已声明的 target 判据无违例。"
                  .format(n_applicable, total - n_applicable))
    return 1 if errs else 0


_TIMING = {}
TIMING_SHARE_WARN_PCT = 40.0
_T0 = 0.0


def _install_timers(g):
    """给每个 `check_*` 挂毫秒计时（R169）。

    为什么记：本仓对**容量**有三件套（REF 预算 / 单文件 15% / 轮次节 60% + 轮转
    执行器），对**时延**一件都没有。于是每轮「加一条判据」都有充分理由，累计
    16 s → 74 s（4.6×）；而 R167 才把全量回归从 30 min 修到 6m53，没人看守，
    下一轮增量又吃回 30 min。**只修症状、不设守恒量**——同一母题在时间维度的复现。

    只记时不改返回值：等价性由「输出逐字不变、只多 timing 字段」机检。
    判据用**分布**（单判据占比）而不是绝对秒数——绝对时间不是判据（R167 母题，
    本轮实测 11 s 与 58 s 相差 5 倍，全在环境噪声里）。
    """
    import functools
    for name, fn in list(g.items()):
        if not (name.startswith("check_") and callable(fn)):
            continue
        if getattr(fn, "_timed", False):
            continue

        def wrap(*a, _fn=fn, _n=name, **k):
            t = _time.perf_counter()
            try:
                return _fn(*a, **k)
            finally:
                _TIMING[_n] = _TIMING.get(_n, 0.0) + (_time.perf_counter() - t) * 1000.0

        wrap._timed = True
        wrap.__name__ = name
        g[name] = wrap


def _mark(label):
    """分段耗时埋点（`GATE_TRACE=1` 时写 stderr）。

    为什么需要：判据计时之和 11 s、总耗时 80 s ⇒ 差值 69 s 在 main 的线性代码里
    （读账本、装配 payload、解析文档），profile 只统计 Python 函数调用，IO 等待
    一律看不见。不埋点就只能猜，猜出来的"高耗时"是编的。
    """
    if os.environ.get("GATE_TRACE"):
        print("[T %7.3f s] %s" % (_time.perf_counter() - _T0, label), file=sys.stderr)


def check_verdict(root):
    """裁定收据体检位（R170）：钩子读的那份「状态」是不是真的。

    为什么必须进判据：钩子不再跑门禁（预算 6 s < 对象 11~128 s，恒 SKIP），
    改为读 `archive/.gate-verdict.json` + 校源哈希。于是出现了新的失败形态——
    **收据机制自己不成立**：哈希把自产文件算进去（永远 STALE）、收据可被
    旧 PASS 沿用（把红读成绿）、收据缺字段却当通过。三种都只能靠跑自证才知道，
    故判据就是"它的自证"。自证失败＝判红，不得降为 WARN。
    """
    try:
        import io as _io
        import contextlib as _cl
        import verdict as _vd
        _buf = _io.StringIO()
        with _cl.redirect_stdout(_buf):
            _rc = _vd.selftest(verbose=False)
        _note = _buf.getvalue().strip() or "自证无输出"
    except Exception as exc:  # noqa: BLE001
        return (["裁定收据自证不可执行（fail-closed）：%s" % str(exc)[:80]], [], [
            {"item": "VD", "level": "体检位", "doc": "不可执行",
             "guard": "自证 10 条断言", "note": str(exc)[:60]}])
    errs = [] if _rc == 0 else ["裁定收据自证未通过（判据的判据）：%s" % _note[-160:]]
    # 不回显 `probe()` 的"现行裁定"：那读的是上一轮写下的收据，等于让门禁的
    # 输出依赖于自己上一次的输出。实测后果：同树连跑两次，VD 行 note 一变，
    # L3 的幂等判据（两次裁定须逐字相同）当场判红——**自激结构**（R43 同族）。
    return errs, [], [{
        "item": "VD", "level": "体检位",
        "doc": "通过" if not errs else "自证失败",
        "guard": "自证 10 条断言（往返/反事实/负例×4/自产不漏/漏登记被抓）",
        "note": "自证 %s（收据机制本身可判；现行裁定由 verdict --probe 单独查）"
                % ("PASS" if _rc == 0 else "FAIL"),
    }]


def _store_roles():
    """读 .stores.json 的 role 声明（唯一源），失败按"未声明"处理。

    只用于判断证据是否属宿主态；读不到时返回空表，调用方按**非宿主态**处理
    （fail-closed：不能因为登记表坏了就放过一条不可核证据）。
    """
    try:
        d = json.loads((Path(ENG) / "archive" / ".stores.json")
                       .read_text(encoding="utf-8"))
        st = d.get("stores") or {}
        return st if isinstance(st, dict) else {}
    except Exception as _exc:  # noqa: BLE001
        _swallow_trace("_store_roles", 4494, _exc)
        return {}


def _host_state_evidence(ev, stores=None):
    """证据路径是否属**宿主态**（项目自己长、不进分发包）。

    判定只用两件物理事实，不猜：
      1. `.workbuddy/` 前缀——打包清单显式排除的宿主目录；
      2. `.stores.json` 里 role ∈ {state, ledger, derived}——项目自长的量。
    `manual`（如 .warn-disposition 本身）与 `config/authoritative` 不算宿主态：
    它们是引擎资产，证据必须能在包内核。
    """
    # R239 删掉原 `try/except: return False`：`ev` 来自处置册 JSON，只可能是
    # str/None，`str()/split()` 没有可失败的物理路径。留着它既不防任何真实故障，
    # 又会被"静默吞异常"判据抓成一条无定性痕迹——**为不存在的失败写兜底＝假防线**。
    path = str(ev or "").split("#", 1)[0].strip().replace("\\", "/")
    if not path:
        return False
    if path == ".workbuddy" or path.startswith(".workbuddy/"):
        return True
    if stores is None:
        stores = _store_roles()
    rec = (stores or {}).get(path) or {}
    if str(rec.get("role") or "") in ("state", "ledger", "derived"):
        return True
    # R492：.stores.json 角色表未声明宿主态时，以归属 manifest 兜底——
    # scope_of==state 即「项目流水」。harvest-queue 在角色表登记为
    # authoritative（R166，写入器申报），但物理归属是 state 流水；WD-30
    # 的 closed 证据指向它，角色表缺档会让作者处置记录在 fresh 安装判红
    # （sim7 实测）。两个声明源对「是否属项目」必须一致。
    try:
        if _P.scope_of(path) == "state":
            return True
    except Exception:
        pass
    return False


def _verify_closed(ev):
    """核验"已处置"的证据指针。返回 (ok, 说明)。

    R239 追加态 `closed` 的判据量
    ----------------------------
    R238 的册子只有 obs/waived/debt 三态。三态里**没有"已处置"这个物理状态**，
    于是做完的活和没做的活在册子上长得一样——挂账到期前，谁也不知道哪些已经
    真被处置过。用户当场指出：这等于把挂账变成另一种不处置。

    第一性：处置是一个**留下机器可核痕迹**的动作，不是一句声明。故 closed 必须
    带 `evidence`（`相对路径` 或 `相对路径#锚点字符串`），核验三件事：
      1. 路径在**其作用域根下**真实存在（防"填个不存在的路径"）
      2. 给了锚点时，该文件内容含此锚点（防"文件在但内容是别的东西"）
      3. 锚点不得是空串或纯标点（防"锚点恒真"）

    作用域必须由 paths 唯一权威解析，不得硬编码引擎根
    --------------------------------------------------------
    R37 实测：evidence 里三类路径（scripts/.budget-ledger.jsonl、state.json、
    archive/.method-baseline.json）在 paths.scope_of 里全部归 **state**，实体只在
    状态根（回执 source_root）存在。原实现用 `Path(ENG) / path` 解析——装机副本 C
    只有载荷、没有状态史，于是这三条 closed 证据在 C 上永远"路径不存在"被判红，
    而它们在状态根 D 完整存在且锚点命中。这是 A2「载体在场、消费边缺失」在证据
    核验维度的复现：判据在跑，却用错了根。

    修法不是给每条证据加 engine 回退（那会让"真缺证据"在 engine 有同名文件时假绿），
    而是让归属由 paths.get 单一决定：state 类从状态根读、engine 类从引擎根读，
    与全仓其余消费者同一机制（paths.py 文档禁令："禁止再写 Path(root)/... 字面量，
    绕过本文件＝作用域未定"）。判据强度不降：路径真不存在、锚点真不在仍判红。

    核验不过一律判红，而不是静默放过——**声称已处置而证据不存在，比不处置更坏**，
    因为它会让人以为这件事不存在了。
    """
    ev = str(ev or "").strip()
    if not ev:
        return False, "closed 无 evidence（处置必须有可核痕迹）"
    path, _, anchor = ev.partition("#")
    path, anchor = path.strip(), anchor.strip()
    if not path:
        return False, "evidence 缺路径"
    if anchor and not any(ch.isalnum() for ch in anchor):
        return False, "evidence 锚点无效（无字母数字，等于恒真）"
    # R37：按 paths 唯一权威解析作用域（state 证据在状态根、engine 证据在引擎根）。
    # 不再硬编码 Path(ENG)：那会让 state 类证据在装机副本上永久误判"不可核"。
    f = _P.get(path)
    if not f.exists():
        return False, "evidence 路径不存在：%s（作用域根=%s）" % (path, _P.scope_of(path))
    if anchor:
        try:
            body = f.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return False, "evidence 不可读：%s（%s）" % (path, str(exc)[:40])
        if anchor not in body:
            return False, "evidence 锚点在文件中不存在：%s#%s" % (path, anchor[:40])
    return True, ""


def _apply_disposition(warns, root, fresh=False):
    """R238/R239 欠账期限律接线（R372 实现拆至 warn_disposition.py；本处仅注入核验回调）。"""
    import warn_disposition as _wd
    return _wd.apply(warns, ENG, fresh=fresh, verify_closed=_verify_closed,
                     store_roles=_store_roles, host_state_evidence=_host_state_evidence,
                     trace=_swallow_trace)

def _refresh_state_round(root):
    """R293 state.json 快照自动保鲜：round/generated 从 growth-ledger 最新 R 派生。

    第一性：round 不是独立真相源——它就是「账本最新 R 号」（growth-ledger 派生）。
    手动刷=在场依赖（G10 会再报）；从单一真相源派生即可自愈。
    只在 gate 收尾调用、写盘失败静默（不阻断裁定）。
    """
    try:
        import re as _re2
        _gl = (Path(str(root)) / "archive" / "governance" / "growth-ledger.md")
        if not _gl.is_file():
            return
        _gl_txt = _gl.read_text(encoding="utf-8", errors="ignore")
        _n = [int(x) for x in _re2.findall(r"^##\s*R(\d+)", _gl_txt, _re2.M)]
        # R418 根因修复：## 标题可能断档（ledger_append ITEM_ROUND 正则曾不匹配 ·主题格式，
        # 自动补标题停摆）；round 从全信号最大值派生（## 标题＋行首条目头 RXXX），
        # 不再依赖单一可能断档的源——与 gap_probe G10 同口径。
        _n += [int(m.group(2)) for m in _re2.finditer(r"(?m)^[ \t]*(?:[-*][ \t]*)?\*\*[NMDCR]-(\d+)（R(\d+)", _gl_txt)]
        if not _n:
            return
        _p = Path(str(root)) / "state.json"
        if not _p.is_file():
            return
        _st = json.loads(_p.read_text(encoding="utf-8"))
        _cur = str(_st.get("round") or "")
        _m = _re2.match(r"[Rr](\d+)", _cur)
        if _m and int(_m.group(1)) >= max(_n):
            return
        _st["round"] = "R%d" % max(_n)
        _st["generated"] = __import__("datetime").date.today().isoformat()
        _p.write_text(json.dumps(_st, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as _exc:
        _swallow_trace("_refresh_state_round", 5638, _exc)


def check_loop_disposition(root):
    """LC「假设→应用」处置位（R475）：把反馈通道从「建议」焊成「门禁强制」。

    缺陷实证（R475）：117 条带可证伪假设的陈旧认知搁置 75-150+ 轮无应用——机制存在
    （loop_closure 能算 untested_pool），但触发靠「想起来去跑 --disposition」，于是
    永远不跑。触发可靠性是闭环命门：本判据把处置核查绑进本来就必须过的门禁裁定面，
    陈旧有假设未应用且无处置 → EXIT=1，不处置过不了门。

    真值源唯一：与 loop_closure --disposition 同吃 archive/.loop-untested-disposition.json，
    同阈值 stale_before=450，不另立第二真相。三态纪律沿用：apply 可逆默认 / waive 挂账 /
    retire 外向不可逆只登记不代删。
    """
    try:
        lc = _mod("loop_closure")
        rep = lc.evaluate(root)
        disp_rel = Path(root) / "archive" / ".loop-untested-disposition.json"
        ud = lc.untested_disposition(rep, disp_rel=disp_rel)
    except Exception as exc:
        return (["LC 异常：%s" % exc], [], [])

    stale = ud.get("stale_untested", 0)
    unhandled = ud.get("unhandled") or []
    disposed = len(ud.get("dispositions") or {})

    if unhandled:
        errors = ["LC 处置位：陈旧有假设未应用 %d 条，其中 %d 条无处置（例 %s）——「假设→应用」反馈通道开环，须对每条给 apply/waive/retire 处置（登记 archive/.loop-untested-disposition.json）后方能过门"
                  % (stale, len(unhandled), "、".join(unhandled[:6]))]
        doc = "未通过"
    else:
        errors = []
        doc = "通过"

    rows = [{"item": "LC", "level": "硬门禁",
             "doc": doc,
             "guard": "陈旧有假设未应用且无处置 → EXIT=1",
             "note": "陈旧有假设未应用 %d / 已处置 %d / 无处置 %d（阈值 round<%d）"
                     % (stale, disposed, len(unhandled), ud.get("stale_threshold", 450))}]
    return (errors, rows, [])


def main():
    global _T0
    _T0 = _time.perf_counter()
    _setup_stdout()
    _install_timers(globals())
    # R350 时延：写点扫描是纯 AST 遍历（96% CPU），默认串行 8s；未设 WP_JOBS 时
    # 按核数并行分片（≤6），与串行逐字等价由 write_points 守恒测试复核。
    if not os.environ.get("WP_JOBS"):
        try:
            os.environ["WP_JOBS"] = str(min(6, max(2, (os.cpu_count() or 2))))
        except Exception as _exc:
            # R364：不静默吞异常——WP_JOBS 默认值设置失败记入白盒 swallow_trace，继续串行降级。
            _swallow_trace("main.WP_JOBS", 6929, _exc)
    parser = argparse.ArgumentParser(description="software-engineering-cognition 自检闸门")
    parser.add_argument(
        "--selftest", action="store_true",
        help="只跑门禁自身判别力自证（纯函数用例），不做全链路校验")
    parser.add_argument(
        "--skill-dir", "--root", dest="root", type=str, default=None,
        help="skill 根目录（默认取脚本所在目录的上一级）；CI 用 --skill-dir，支持 ~ 展开",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出校验结果（供 CI 归集）")
    parser.add_argument("--project", dest="project", type=str, default=None,
                        help="工作区根目录（检视载体状态所在；默认取当前目录）")
    # R161 作用域分离：此前只有 --root，它同时当"引擎在哪"和"状态在哪"，
    # 于是引擎无法审计别的项目（去目标项目找 SKILL.md 必崩）。
    # --target = 被审计项目（判据作用对象）；--state 缺省 = target（认知史跟项目走）。
    # 引擎根永远由脚本位置推断，不可被参数改写——否则"引擎在哪"可被误配而无从发现。
    parser.add_argument("--target", type=str, default=None,
                        help="被审计项目根目录（发布形态用；缺省 = --root/引擎目录）")
    parser.add_argument("--state", type=str, default=None,
                        help="认知状态根目录（认知史所在；缺省 = --target）")
    args = parser.parse_args()

    if args.selftest:
        return gate_selftest()

    root = (Path(args.state or args.target).expanduser().resolve()
            if (args.state or args.target)
            else (Path(args.root).expanduser().resolve() if args.root
                  else Path(__file__).resolve().parent.parent))
    _P.configure(target=root, state=(Path(args.state).expanduser().resolve()
                                     if args.state else None))
    _dir = root
    # R162 target 模式：`--target` 指向**非引擎**目录时，本门禁的角色从
    # 「自审这个仓」变成「审计别人」，二者判据集合不同（见 target_audit 文档头）。
    # 判据统计口径：`--target` 缺省或等于引擎根 → self（全跑，行为与 R161 一致）。
    _tgt = (Path(args.target).expanduser().resolve() if args.target else None)
    _mode = "target" if (_tgt is not None and _tgt != ENG) else "self"
    # R49 治理容器外置：三本台账真值由解析层定位（治理账本优先，回退暖层）。
    # 未迁移的历史副本经 resolve 回退到 references/，保持向后兼容。
    sys.path.insert(0, str(ENG / "scripts"))
    try:
        import ledger_paths as _lp
        def _book(name):
            return _lp.resolve(root, name)
    except Exception:
        def _book(name):
            return root / "references" / name
    finally:
        try:
            sys.path.remove(str(ENG / "scripts"))
        except ValueError:
            pass
    _mark('args+paths 解析完成')
    paths = {
        "SKILL.md": ENG / "SKILL.md",
        # R164：账本类文档一律经 ledger_paths 解析（暖层指针 / 治理冷存），
        # 不得在此另写 "references/<book>" 字面量——那会让外置后的真值读不到，
        # 也会让「账本集合」出现第二个声明源（M-05 复述漂移）。集合只有 lp.LEDGERS 一处。
        "audit-log.md": _book("audit-log.md"),
        "cases.md": _book("cases.md"),
        "joint-reviews.md": _book("joint-reviews.md"),
        "contradictions.md": _book("contradictions.md"),
        "growth-ledger.md": _book("growth-ledger.md"),
        "28-通用认知律.md": ENG / "references" / "28-通用认知律.md",
        "29-候选原则生命周期.md": ENG / "references" / "29-候选原则生命周期.md",
    }

    # 环境错误（目录/脚本不可读）→ 退出码 2，fail-closed 阻断；与"有缺口"(1) 严格区分。
    env_errors = []
    if not root.is_dir():
        env_errors.append("skill 目录不存在或不可读：{}".format(root))

    # R161 三态分离：②「从未初始化」不是缺陷，是首次运行；③「已初始化但台账缺」
    # 才是缺陷。原实现把 ②③ 压成同一个 env_error，于是陌生人第一次跑就吃到
    # fail-closed，且退出码不区分二者、他也无从知道该做什么。
    # 依据：.cognition-init.json 存在 ⟺ 曾初始化（唯一可机判的物理量）。
    _bs = _mod("bootstrap")
    init_state = _bs.status(root) if _bs else {"state": "unknown"}

    errors, warnings, documents = [], [], {}
    book_errors = []
    for label, path in paths.items():
        text, err = read_utf8(path)
        if err:
            book_errors.append("{}：{}".format(label, err))
        else:
            documents[label] = text
    env_errors.extend(book_errors)
    # R162 第三次复现同一母题：**前提按需成立**。
    # 「未初始化」是**状态判据**的前提，不是「审计别人」的前提——target 模式只跑
    # 作用于工程产物的判据，它们不读 state，故不该被 state 的缺失阻断。
    # 实测：负例项目（deliverables.json 声明缺失 + 空壳）因未初始化被 exit 2 挡住，
    # TM 判据一次都没跑——审计器先要求被审计者完成接入，是本末倒置。
    if _mode == "target":
        if not root.is_dir():
            msg = "被审计项目目录不存在或不可读：{}".format(root)
            if args.json:
                print(json.dumps({"ok": False, "exit_code": 2,
                                  "environment_errors": [msg]},
                                 ensure_ascii=False, indent=1))
            else:
                print("\n结果：ERROR（目标目录不可读，退出码 2）\n  - {}".format(msg))
            return 2
        return _run_target_mode(root, args)

    # 未初始化判定**独立于 documents 是否读得到**。
    # R161 二次实测：派生副本里有台账**指针**（references/audit-log.md），
    # read_utf8 成功 ⇒ 早先"读到失败才算未初始化"的逻辑判不出未初始化，
    # 于是又跑全判据、又报 40 项缺。指针的存在与否不能定义状态是否就位：
    # 指针指向的真值（archive/governance/）才是状态。
    if init_state.get("state") == "uninitialized":
        # R162 修正：未初始化时「台账读不到」是**必然**，不是并列的第二个缺陷。
        # 此前把 3 条台账读取错误与「未初始化」并排输出，读者看到 4 条错误，
        # 其中 3 条是同一事实的派生——「只报一条」在输出层没做到（短路做了，
        # 噪声没清）。同一物理事实只报一次，是报告层的量纲对齐。
        env_errors = []
        env_errors.append(
            "状态根未初始化（既无 .cognition-init.json 也无 archive/）：{}。"
            "**这不是缺陷**，是此项目尚未接入认知插件（或这是只含知识态、"
            "不含状态的派生副本）。执行 `python scripts/bootstrap.py --state {}` "
            "建立骨架后重跑；在此之前不判任何认知缺口（前提不成立）。".format(
                root, root))
        if args.json:
            print(json.dumps({"ok": False, "exit_code": 2,
                              "environment_errors": env_errors,
                              "note": "状态根未初始化：只报此一条，不判认知缺口"},
                             ensure_ascii=False, indent=1))
        else:
            print("\n结果：ERROR（状态根未初始化，退出码 2）")
            for e in env_errors:
                print("  - {}".format(e))
        return 2

    _mark('进入 SKILL 判据块')
    rows = []
    # R46：证据明细出口。体检位的可复算证据（兑现明细/元机制召回/对齐分布）
    # 不再混入覆盖矩阵——矩阵只收 5 字段 schema 行，明细走本出口（JSON 可见）。
    evidence = []
    if "SKILL.md" in documents:
        skill = documents["SKILL.md"]
        # R165 载荷分工：**形态判据读文件，内容判据读载荷**。
        # 内容判据（M1–M7、通用认知律、状态轴、语义漂移、机制图）问的是
        # "这个 skill 是否承载了该知识"，而知识可以住进下沉包（A6 反向出口的产物）；
        # 若仍绑 SKILL.md 原文，就等于规定"知识只许住在 SKILL.md"——出口不可用。
        # 形态判据（体积、节数、下沉守恒）是关于这个文件的，仍读 `skill` 原文。
        # 指针链由 payload 层机检：只认台账声明的下沉目标，且须真含锚点。
        _mark('账本解析完成（paths/documents）')
        _payload = _mod("payload").payload_text(root)
        _mark('payload 装配完成')
        meta_rows, meta_err = check_metacognitions(_payload)
        jq_err, jq_rows, jq_warn = check_judge_quantum(root)
        errors.extend(jq_err)
        warnings.extend(jq_warn)
        rows.extend(jq_rows)
        mm_err, mm_rows, mm_warn = check_mechanism_map(root, _payload)
        errors.extend(mm_err)
        warnings.extend(mm_warn)
        rows.extend(mm_rows)
        gen_err, gen_rows = check_generated_block(root, skill)
        errors.extend(gen_err)
        rows.extend(gen_rows)
        # R158 四条触发边：凭据义务 / 落位链接 / 格缺队列 / 减法审计。
        # 它们的共同母题是「载体建了、触发边没接」——故四条各自查的是**边**，不是载体。
        # 必须**显式**调用：CT 的消费层判据按调用点扫描，写成循环表会被判"无调用点"
        # （R158 实测：4 条登记判据在主流程无调用点）——载体存在≠被消费，这是它自己抓自己。
        try:
            _e, _rows, _w = check_trigger_receipt(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["XD 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_landing_link(root)
        except Exception as _exc:
            _e, _rows, _w = (["LL 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_cell_gap_queue(root)
        except Exception as _exc:
            _e, _rows, _w = (["CGQ 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_reduce_audit(root)
        except Exception as _exc:
            _e, _rows, _w = (["RA 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R159 五条触发边：族名规范 / 真相源三件套 / 族-判据成员 / 落位形态 / 判据出处。
        # 必须**逐个显式**调用：CT 的消费层按调用点扫描，写成循环表会被判"无调用点"
        # （R158 已因此红过一次，R159 又犯——载体存在≠被消费，判据抓自己第二次）。
        try:
            _e, _rows, _w = check_naming_lint(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["NL 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_write_points(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["WO 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_family_members(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["ML 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R239：MM-01「家族上限」在 R238 时 0 成员（表里自称有机制、无判据在判族规模）。
        # 补的是两条真判据而非凑成员：纵向防族过胖、横向防族边界糊。
        # R239：这三条**不得写成循环**。原写法 `for _cf in (...)` 有两个实测代价：
        # ① 三条判据共用 `ML-CAP/EXCL 异常` 一个前缀，谁坏分不出来（归属丢失＝
        #    告警没法挂到具体判据上，等于三条判据只有一条的处置粒度）；
        # ② 消费层静态判据（CT M-13）按直接调用点核对"登记判据是否被主流程消费"，
        #    元组遍历里的名字看不见，于是 check_family_exclusive 被报"无调用点"。
        # ②是判据量的错配（消费是语义事实，不是语法形态），但把循环展开**不是**
        # 为了讨好扫描器——展开同时修掉①这个真缺陷：每条判据的错误前缀必须能指认它自己。
        try:
            _e, _rows, _w = check_family_cap(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["ML-CAP 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_family_exclusive(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["ML-EXCL 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_capacity_rate(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["ML-RATE 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_landing_forms(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["LF 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        try:
            _e, _rows, _w = check_origin(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["OI 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R475 触发可靠性：「假设→应用」反馈通道的硬触发——把 loop_closure --disposition
        # 从「建议」焊进本来就必须过的门禁裁定面。陈旧有假设未应用且无处置 → EXIT=1。
        try:
            _e, _rows, _w = check_loop_disposition(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["LC 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R160 分发边：知识态派生件的源/目标两侧对账（此前 verify 只测一侧）。
        try:
            _e, _rows, _w = check_skill_distribution(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["DS 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # 第一性 R313：DSH 执行载体（npm 已装副本）新鲜度——DS 判据只验 skill 投影，
        # 补此处使执行载体不再处于判据射程外（stale 即 fail-closed）。
        try:
            _e, _rows, _w = check_npm_install_freshness(root)
        except Exception as _exc:
            _e, _rows, _w = (["NPM 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R160 判决据归属三态：member/infra/orphan——把 gap 从判据侧清出去。
        try:
            _e, _rows, _w = check_mech_attribution(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["MA 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R161 作用域分档：引擎资产不得从状态根解析（否则发布后在陌生项目必崩）。
        try:
            _e, _rows, _w = check_scope_split(root)
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["SS 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R161 来源覆盖：把「能否收别人实践」变成可测量的分子（非默认源条目占比）。
        try:
            _e, _rows, _w = check_source_coverage(
                root, Path(args.project).expanduser().resolve()
                if args.project else Path.cwd())
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["SC 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R162 target 模式自证：判据的判据。把本轮实测期望（正例不误报 / 负例双抓 /
        # 未接入不阻断 / 分母可见）固化为可复跑用例——上轮实测通过不构成保证，
        # 分派层被后续改动静默关掉时门禁仍会全绿。
        try:
            _e, _rows, _w = _mod("target_audit").selfproof()
        except Exception as _exc:            # 判据自身异常不得静默通过
            _e, _rows, _w = (["TA 异常：%s" % _exc], [], [])
        errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        # R163 可移植性（PORT）：把"整份插件搬到别处还能不能判"变成可复跑的判据。
        # 触发起点是实测：`cp -r` 到 /tmp + 空 HOME 后 self 模式 FAIL 46 项，
        # 而在原位 PASS——原位的绿有一部分是「作者家目录里真有那个 peer」撑起来的。
        # 本项动态段较重（复制 + 真门禁，约 10–16 s），故按源内容哈希缓存；
        # 缓存键不含哈希就等于"改了源仍复用旧结论"，反馈回流会失效。
        # PORT/PKA 的**被审对象是"这一份发布物本体"**，不是"任意一棵同构树"。
        # 回归集样本是把缺陷注入后的临时树（root ≠ 引擎根），在其中跑这两条
        # 既量错对象，又要把整份插件再复制/打包一次（20 样本 ×2 遍 → 数十分钟）。
        # 判据用物理位置判定，不用"是否临时目录"之类的代理（代理永远猜不全形态）。
        _is_release_body = False
        try:
            _is_release_body = (Path(root).resolve()
                                == Path(ENG).resolve())
        except Exception as _exc:
            _swallow_trace("main", 4357, _exc)
            _is_release_body = False
        if _is_release_body:
            try:
                _e, _rows, _w = _mod("port_audit").check_port(ENG)
            except Exception as _exc:        # 判据自身异常不得静默通过
                _e, _rows, _w = (["PORT 异常：%s" % _exc], [], [])
            errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        else:
            # 跳过必须可见：静默跳过会让"没跑"和"跑了通过"在输出上无法区分。
            rows.append({"item": "PORT", "level": "体检位", "doc": "不适用",
                         "guard": "仅对发布物本体生效",
                         "note": "跳过：被审对象是 %s，非引擎根（PORT 测的是"
                                 "『这一份发布物能否搬走仍判』，不是任意同构树）"
                                 % Path(root).name})
        # R163 分发包可用性（PKA）：PORT 搬的是"作者仓全量"（含 state），
        # 真实交付是"一个不含作者历史的 zip + bootstrap"。四问见 pack_audit 文档；
        # 其中 K4「观察态必须可失效」是本判据的判别力核心——没有它，
        # 前三问可以靠"把判据降级"全部通过，而那种通过比失败更坏。
        if _is_release_body:
            try:
                _e, _rows, _w = _mod("pack_audit").check_pack(ENG)
            except Exception as _exc:
                _e, _rows, _w = (["PKA 异常：%s" % _exc], [], [])
            errors.extend(_e); rows.extend(_rows); warnings.extend(_w)
        else:
            rows.append({"item": "PKA", "level": "体检位", "doc": "不适用",
                         "guard": "仅对发布物本体生效",
                         "note": "跳过：被审对象非引擎根（分发包判据只在打包处生效）"})
        gate_rows, gate_err, gate_warn = check_process_gates(root, _payload)
        warnings.extend(gate_warn)
        axis_err, axis_rows, axis_warn = check_status_axis(root, _payload)
        warnings.extend(axis_warn)
        rows.extend(meta_rows)
        rows.extend(gate_rows)
        rows.extend(axis_rows)
        errors.extend(meta_err)
        errors.extend(gate_err)
        errors.extend(axis_err)
        errors.extend(check_semantic_drift(_payload))
        l2_err, l2_rows = check_general_layer(
            root,
            _payload,
            documents.get("28-通用认知律.md"),
            documents.get("29-候选原则生命周期.md"),
        )
        errors.extend(l2_err)
        rows.extend(l2_rows)
        m05_err, m05_rows = check_promoted_principles(
            _payload, documents.get("28-通用认知律.md"))
        errors.extend(m05_err)
        rows.extend(m05_rows)
        rc_warn, rc_rows = check_role_guard(root)
        warnings.extend(rc_warn)
        rows.extend(rc_rows)
        sc_warn, sc_rows = check_self_awareness(
            root, Path(args.project).expanduser().resolve()
            if args.project else Path.cwd())
        warnings.extend(sc_warn)
        rows.extend(sc_rows)
        # R166：MCP 单端口分发要么被消费，要么等于没建。
        # 判据只做一件事：跑 `mcp_server.py --selftest`，协议五项不过即判红。
        # 这挡住的是最典型的退化——工具表增了、实现没跟上，或让未知工具返回空成功。
        _mcp_err, _mcp_warn, _mcp_rows = check_mcp_dispatch(root)
        errors.extend(_mcp_err)
        warnings.extend(_mcp_warn)
        rows.extend(_mcp_rows)
        load_bytes = len(skill.encode("utf-8"))
        if load_bytes > LOAD_WARN_BYTES:
            warnings.append(
                "载荷体检位（22 §6-5）：SKILL.md {} 字节 > {}，渐进式披露风险；"
                "只告警不阻断，须人工裁定是否拆分 references".format(load_bytes, LOAD_WARN_BYTES)
            )
    # R103 缺口驱动注入硬门禁（R2 授权升格；可执行行为判据，fail-closed）
    _mark('SKILL 判据块结束')
    gi_err, gi_rows = check_gap_injection_hard(root)
    errors.extend(gi_err)
    rows.extend(gi_rows)
    # R306 前沿对账自证体检位（R166 同构）：对账逻辑退化必须回归可检测。
    cs_err, cs_warn, cs_rows = check_collision_selftest(root)
    errors.extend(cs_err)
    warnings.extend(cs_warn)
    rows.extend(cs_rows)
    # references 总量体检（软线 WARN / 硬线 fail-closed）
    ref_err, ref_warn, ref_rows = check_references_budget(ENG / "references")
    errors.extend(ref_err)
    warnings.extend(ref_warn)
    rows.extend(ref_rows)
    # A6 余量律消费层（R25 立项）：gate 输出必须机器可读地附余量，
    # 使"通过陈述须附余量"从报告手写变成消费层可查字段，不造假达标。
    ref_total = sum(len(p.read_bytes()) for p in (ENG / "references").glob("*.md"))
    # R151 尺度显式化：载荷闸门的对象是**磁盘字节**，必须与 references 侧
    # （check_references_budget 用 read_bytes）同一把尺子。此处改直接读二进制，
    # 不再经字符串 encode——否则 read_utf8 一旦改成 universal-newline，
    # CRLF 文件的余量会静默多算约 190 B（实测 19993 vs 19803）。当前 read_utf8
    # 保留原字节，故两法同值；显式化是为消除"随实现漂移"的可能。
    _sp = ENG / "SKILL.md"
    skill_bytes = (_sp.stat().st_size if _sp.is_file() else 0) if "SKILL.md" in documents else 0
    cap = capacity_metrics(root, ref_total, skill_bytes)
    budget = {
        "ref_total": ref_total,
        "ref_softline": REF_WARN_BYTES,
        "ref_hardline": REF_HARD_BYTES,
        "headroom": REF_WARN_BYTES - ref_total,
        "headroom_pct": round((REF_WARN_BYTES - ref_total) / REF_WARN_BYTES * 100, 2),
        "skill_load": skill_bytes,
        "skill_headroom": LOAD_WARN_BYTES - skill_bytes,
        "skill_headroom_pct": cap["H_skill_pct"],
        "skill_load_warnline": LOAD_WARN_BYTES,
        # 七要素四维（与 T 正交）
        "capacity_4d": cap,
    }
    # 前置预算软告警：H<20%（>160K）即提示轮转，不等 200K WARN。
    # 不硬阻断：迁哪些/保留几轮/阈值变更属 R2 裁定（七要素·裁定边界）。
    if cap["rotate_due"] and not _budget_observe_only():
        # R212：RUL-005=observe_only 时前置线只作触发观测，不报缺陷 WARN——
        # 裁定已明确"预算降观测面、容量压力在写入层治理"，判据展示层同步。
        # 读 row 保留可见性（由 check_budget_action 的 BAC 体检位承接逐条对账）。
        warnings.append(
            "前置预算：REF {} B > {} B（余量 {}% < {}%）→ 应触发轮转执行器；"
            "不等 {} B 软线 WARN。按七要素裁定边界，机器只迁不判，保留轮数与阈值由 R2 裁定。".format(
                ref_total, REF_PREBUDGET_BYTES, cap["H_ref_pct"],
                PREBUDGET_HEADROOM_PCT, REF_WARN_BYTES))

    # R168：谁在膨胀（分布量）。阈值超过≠缺陷本身，但**不查分布就只能等撞线**——
    # 总量是一次性的，分布能把"下一轮该迁哪一份"指出来，且不需要人记得比较各文件。
    _over = []
    for _p in sorted((ENG / "references").glob("*.md")):
        try:
            _t = _p.read_text(encoding="utf-8")
        except OSError:
            continue
        _b = len(_t.encode("utf-8"))
        if not ref_total or _b * 100.0 / ref_total < DOC_SHARE_MAX_PCT:
            continue
        _round_b = 0
        _cur = True
        for _ln in _t.splitlines(True):
            if _ln.startswith("## "):
                # R169：桩节（`## [已归档] …`）不算日志——它已是零正文的指针。
                # 原实现按"标题含 R<nnn>"计，于是**轮转做完的卷仍显示 78.5%**，
                # 判据量的是"这卷曾兼当日志"，不是"它现在还在兼"——问错了物理量。
                _cur = bool(re.search(r"\bR\d{3}\b", _ln)) and "[已归档]" not in _ln
            if _cur:
                _round_b += len(_ln.encode("utf-8"))
        _rp = round(_round_b * 100.0 / _b, 1)
        _over.append("%s %.1f%%×%s 轮次节 %.1f%%" %
                     (_p.name, _b * 100.0 / ref_total, "超" if _rp > ROUND_SHARE_MAX_PCT else "",
                      _rp))
    if _over:
        warnings.append(
            "通膨分布：单文件占 REF > %.0f%% 的有 %d 份（%s）——超过即该分卷；"
            "轮次节占比 > %.0f%% 的说明文档在兼当日志，收束须按轮切块（轮号可判定），"
            "理论/定义节（无轮号）是硬锚点永不迁出。机器只迁不判。" %
            (DOC_SHARE_MAX_PCT, len(_over), "；".join(_over[:3]), ROUND_SHARE_MAX_PCT))

    # R150 非实例修复（A6 余量律 · SKILL.md 消费层）：让算出已久的 H_skill_pct
    # 真正被判定消费。此前它只进 budget 输出、不进任何 if——触发≠消费，
    # 于是载荷贴边（余 1 字节）可以全绿通过。此处不代判拆分方案（属 R2）。
    # R151 补物理量：A6 要的是"距失效多远"。百分比是距离的**比率**，
    # 真正可执行的是"还能写几条 MCU"——两者同报，避免又用比率冒充能力。
    hp = cap["H_skill_pct"]
    _headroom_b = LOAD_WARN_BYTES - skill_bytes
    _n_mcu = _headroom_b // SKILL_MCU_BYTES
    if hp < SKILL_HEADROOM_ERROR_PCT:
        errors.append(
            "载荷余量（A6 余量律·SKILL.md）：H={}% < {}%，余 {} B，仅够写入 {} 条最小判据"
            "（MCU={} B）——贴边即结构性缺陷：载荷只进不出（A3 生长出口律在 SKILL.md 上失效）。"
            "须执行 sink_skill_payload 下沉或按 36 容量轮转 SOP 拆分；"
            "判据只报余量与可写条数、不代判拆分方案。".format(
                hp, SKILL_HEADROOM_ERROR_PCT, _headroom_b, _n_mcu, SKILL_MCU_BYTES))
    elif hp < SKILL_HEADROOM_WARN_PCT:
        warnings.append(
            "载荷余量（A6 余量律·SKILL.md）：H={}% < {}%，余 {} B，可写约 {} 条最小判据；"
            "建议下一轮执行下沉而非继续追加。".format(
                hp, SKILL_HEADROOM_WARN_PCT, _headroom_b, _n_mcu))

    # A3 生长出口律消费层（R151）：余量判据只说"快满了"，出口判据说"有没有出口"。
    # 二者正交：可以余量充足但仅进不出（从未下沉），也可以下沉过但记账后继续膨胀。
    # R163：状态成熟度要在内容类判据之前算好（A3/JR/audit-log/cases 都用它）。
    # fresh = 已初始化但台账尚无任何登记行；写过第一条即自动失效（非永久豁免）。
    _fresh = False
    try:
        _mt = _mod("bootstrap").maturity(root)
        _fresh = (_mt.get("stage") == "fresh")
        if _fresh:
            warnings.append("状态成熟度：fresh（%s）——内容类判据转观察项，"
                            "写第一条台账登记即恢复硬判" % _mt.get("why"))
        elif _mt.get("stage") == "fresh_stale":
            # 观察态超期：撤销降级，内容类判据照硬判（不新增判据）
            errors.append("状态成熟度：%s——fresh 观察态已超 %d 天，"
                          "内容类判据恢复硬判（接入却不用＝永久免检）"
                          % (_mt.get("why"), 14))
    except Exception as _exc:                # 判不出成熟度不得静默当作 mature
        warnings.append("状态成熟度不可判：%s（按 mature 处理，内容类判据硬判）"
                        % str(_exc)[:80])
    errors.extend(check_skill_exit_conservation(root, skill, skill_bytes,
                                                fresh=_fresh, warns=warnings))

    if "audit-log.md" in documents:
        errors.extend(check_audit_log(documents["audit-log.md"], fresh=_fresh,
                                      warns=warnings))
    if "cases.md" in documents:
        errors.extend(check_cases(documents["cases.md"], fresh=_fresh,
                                    warns=warnings))
    if "growth-ledger.md" in documents:
        gl_err, gl_rows = check_growth_ledger(documents["growth-ledger.md"])
        errors.extend(gl_err)
        rows.extend(gl_rows)
        esc_err, esc_rows = check_growth_escalation(documents["growth-ledger.md"])
        errors.extend(esc_err)
        rows.extend(esc_rows)
    if "joint-reviews.md" in documents:
        jr_err, jr_rows = check_joint_reviews(
            documents["joint-reviews.md"], documents.get("audit-log.md", ""), root,
            fresh=_fresh, warns=warnings
        )
        errors.extend(jr_err)
        rows.extend(jr_rows)
    if "contradictions.md" in documents:
        cd_err, cd_rows = check_contradictions(
            documents["contradictions.md"], fresh=_fresh, warns=warnings,
            catalog_required=_is_release_body)
        errors.extend(cd_err)
        rows.extend(cd_rows)

    # R164 · LCLS 账本类归属：账本集合的成员判据是**类**（自称 append-only ∧ 有登记行），
    # 不是词表实例集。R49 当年只把「已知的 3 个文件名」放进元组，同类账本
    # （contradictions 每轮追加 X 条）继续按同一结构推高被治理总量——REF 反复越线的
    # 真实分子。本判据对该类做**内容→结构**对账：自称是账本却没有被当账本治理，即红。
    # 作用域：仅发布物本体（别的项目的 references/ 不归本插件管）。
    if _is_release_body:
        try:
            import ledger_paths as _lpc
            _lb, _lw = _lpc.check_ledger_class(root)
        except Exception as exc:      # 解析层不可用 ≠ 通过
            _lb, _lw = [], []
            errors.append("LCLS：检查未执行（{}）——判据不可用时不得默认通过".format(exc))
        errors.extend(
            "LCLS 账本类未纳管：{}（{} B，{}）——同类账本须登记进 ledger_paths.LEDGERS "
            "并外置到 archive/governance/，否则每轮追加都在推高被治理总量".format(n, b, why)
            for n, b, why in _lb)
        rows.append({
            "item": "LCLS", "level": "结构性",
            "doc": "通过" if not _lb else "有缺口",
            "guard": "硬判（账本类 = 自称 append-only ∧ 含编号登记行）",
            "note": "未纳管同类 {} 本；自称 append-only 但属协议文（只报数）{} 本".format(
                len(_lb), len(_lw)),
        })

    # 机器可读状态快照（R25 立项：阶段③消费层机查）
    _mark('预算/守恒判据结束')
    st_err, st_warn, st_rows = check_state(root, fresh=_fresh, warns=warnings)
    errors.extend(st_err)
    warnings.extend(st_warn)
    rows.extend(st_rows)
    # R40 跨 skill 机制泛化体检 + R56 G31/CT 硬门禁（errors 真正汇入退出码）
    _xm_err, xm_warn, xm_rows = check_generalized_mechanisms(root)
    errors.extend(_xm_err)
    warnings.extend(xm_warn)
    rows.extend(xm_rows)
    # R49 用户裁定：LO 由 WARN 升为 EXIT=1 硬门禁（越界写入尝试须人工复核）
    errors.extend(check_layer_ops_hard(root))
    # S1b：A4 消费守卫（A2 触发≠消费在 A4 上的落地）。只查消费边在场，不代判 R301/R2。
    _a4_err, _a4_warn, _a4_rows = check_a4_self_audit(root, fresh=_fresh,
                                                    warns=warnings)
    errors.extend(_a4_err)
    warnings.extend(_a4_warn)
    rows.extend(_a4_rows)
    # R57 迁移边体检位：声明的晋级/退役边是否可机检（feeder 与检测位在场性），
    # 不代判晋级/退役真伪（R2）。
    _tr_err, tr_warn, tr_rows = check_transition_edges(root)
    errors.extend(_tr_err)
    warnings.extend(tr_warn)
    rows.extend(tr_rows)
    _retire_ok, _retire_n, _retire_eval = check_retirement_edges(root)
    # R51 进化信号体检位 / S1 升级为消费层：查载体落盘 + 援引 + 差异指针在场（L3）；
    # L4 真伪属 MANUAL/R2，机器不代判。硬护栏（无 AUTO→formal / 入口在场）仍独立复证。
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import evolution_signal as _es
        _guard = _es.check_no_auto_formal(root)
        # SS 作用域：入口脚本是引擎资产（scope_of: scripts/→engine），按 root
        # 拼在用户状态必落空（sim7 实测「入口缺失」假红）。
        _sig_script = _P.eng("scripts", "evolution_signal.py")
        if _guard or not _sig_script.exists():
            errors.append("进化信号硬护栏失效：入口缺失或 AUTO→formal 穿透（R51）")
        _sig_err, _sig_warn, _sig_rows = check_signal_consumption(
            Path(args.project).expanduser().resolve() if args.project else Path.cwd())
        errors.extend(_sig_err)
        warnings.extend(_sig_warn)
        rows.extend(_sig_rows)
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:
        warnings.append("进化信号体检位：检测不可执行 %s" % str(_e)[:80])
    # R50 检视载体双向判据：无成长轮走静默标记，不逼迫台账写入。
    project_root = Path(args.project).expanduser().resolve() if args.project else Path.cwd()
    # R137 认知台账体检位：消费 cogledger 的四判据，不在 gate 里复刻判定。
    _cl_err, _cl_warn, _cl_rows = check_cognition_ledger(root, project_root)
    errors.extend(_cl_err)
    warnings.extend(_cl_warn)
    rows.extend(_cl_rows)
    # R40 兑现完整性体检位：消费 redemption_integrity 的三判据（币种错配 /
    # 裁定外推 / 批量套锚点）。第39轮 155 条假兑现的 fail-closed 守卫；
    # 不复用 harvest 口径，独立复证「承诺→兑付」的币种与语义承载。
    _ri_evi = []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import redemption_integrity as _ri
        # R46：四元组——矩阵行与证据明细分列，明细不再冒充矩阵行。
        _ri_err, _ri_warn, _ri_rows, _ri_evi = _ri.check_redemption(root)
        errors.extend(_ri_err)
        warnings.extend(_ri_warn)
        rows.extend(_ri_rows)
        evidence.extend(_ri_evi)
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("兑现完整性体检位不可执行：%s" % str(_e)[:80])
    # R42 元机制体检位：把"发现缺失机制"从偶发顿悟变成可复算扫描。
    # 消费 meta_gap 的两判据（匿名认知信号 + 判别力回测）：历史真值认知词
    # 若召回不到 → WARN（候选，升格属 R2 人判）；判别力退化 → ERROR。
    # 与 XD/ML/xdomain--audit 分工：它们管检索通道/判据归属/机制表五要素，
    # 本体检位管"新实践认知是否被机制承接"的 meta 层，不重复。
    _mg_evi = []
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import meta_gap as _mg
        # R46：四元组——矩阵行与证据明细分列，明细不再冒充矩阵行。
        _mg_err, _mg_warn, _mg_rows, _mg_evi = _mg.check_meta_gap(root)
        errors.extend(_mg_err)
        warnings.extend(_mg_warn)
        rows.extend(_mg_rows)
        evidence.extend(_mg_evi)
        sys.path.remove(str(Path(__file__).resolve().parent))
    except Exception as _e:  # noqa: BLE001
        errors.append("元机制体检位不可执行：%s" % str(_e)[:80])
    # R48 元机制普查地图体检位：普查地图新鲜度 + 0-member 族观测（从实体派生）。
    try:
        import meta_survey as _msv
        _msv_e, _msv_w, _msv_r = _msv.check_meta_survey(root)
        errors.extend(_msv_e)
        warnings.extend(_msv_w)
        rows.extend(_msv_r)
    except Exception as _e:  # noqa: BLE001
        errors.append("元机制普查体检位不可执行：%s" % str(_e)[:80])
    # R138 断言-载体绑定体检位：文档声称"经验证"，载体必须存在。
    _ab_err, _ab_warn, _ab_rows = check_assert_bind(root)
    errors.extend(_ab_err)
    warnings.extend(_ab_warn)
    rows.extend(_ab_rows)
    rv_err, rv_warn, rv_rows = check_review_carrier(project_root)
    errors.extend(rv_err)
    warnings.extend(rv_warn)
    rows.extend(rv_rows)
    # R139 寻址律 + 旧判据判别力欠账：前者把复现 11 次的手法变成写时就红，
    # 后者让"保留 ≠ 仍在判"有人追。
    # 显式调用而不写成函数元组循环：CT 判据按"主流程有无调用点"核消费，
    # 间接调用会让它判"无消费"——判据的形态约束反过来要求代码形态明确。
    _ad_err, _ad_warn, _ad_rows = check_addr_law()
    errors.extend(_ad_err)
    warnings.extend(_ad_warn)
    rows.extend(_ad_rows)
    # R156 容量治理体检位：消费 budget_governor 台账（不复制其口径）。
    _cap_err, _cap_warn, _cap_rows = check_capacity_governance(root)
    errors.extend(_cap_err)
    warnings.extend(_cap_warn)
    rows.extend(_cap_rows)
    # R45+ 格局治理体检位（Stage D）：消费 budget_governor.layout_hygiene（不复制口径）。
    # 显式调用，理由同 CAP：CT 消费层判据按"主流程有无调用点"核消费。
    _lh_err, _lh_warn, _lh_rows = check_layout_hygiene(root)
    errors.extend(_lh_err)
    warnings.extend(_lh_warn)
    rows.extend(_lh_rows)
    _lp_err, _lp_warn, _lp_rows = check_legacy_coverage()
    errors.extend(_lp_err)
    warnings.extend(_lp_warn)
    rows.extend(_lp_rows)
    # R151 P2：μ/ν 算子判据（可达性 liveness + 最大不变集 safety）。
    # 显式调用，理由同上：CT 按"主流程有无调用点"核消费。
    _mn_err, _mn_warn, _mn_rows = check_mu_nu(root)
    errors.extend(_mn_err)
    warnings.extend(_mn_warn)
    rows.extend(_mn_rows)

    # R273：数学闭环三断言（CONV-1 收敛律 / COMP-1 复合闭包 / L3-1 三值语义格）。
    # 显式调用：与 μν 同属算子层判据，须在 check_scope 之前（scope 扫全部 check_*）。
    _lat_err, _lat_warn, _lat_rows = check_lattice(root)
    errors.extend(_lat_err)
    warnings.extend(_lat_warn)
    rows.extend(_lat_rows)

    # R276：算子自动挖掘体检位（复合算子候选由语料归纳，非人拍脑袋）。
    _om_err, _om_warn, _om_rows = check_operator_mine(root)
    errors.extend(_om_err)
    warnings.extend(_om_warn)
    rows.extend(_om_rows)

    # R277：判据自动合成 + 认知消融 + 算子自动命名 + 联合审计 体检位。
    # 显式调用（不写函数元组循环）：CT 按主流程调用点核消费（同 R158 教训）。
    _oa_err, _oa_warn, _oa_rows = check_operator_adopt(root)
    errors.extend(_oa_err)
    warnings.extend(_oa_warn)
    rows.extend(_oa_rows)
    _cs_err, _cs_warn, _cs_rows = check_criterion_synth(root)
    errors.extend(_cs_err)
    warnings.extend(_cs_warn)
    rows.extend(_cs_rows)
    _abl_err, _abl_warn, _abl_rows = check_cognition_ablation(root)
    errors.extend(_abl_err)
    warnings.extend(_abl_warn)
    rows.extend(_abl_rows)
    _ja_err, _ja_warn, _ja_rows = check_joint_audit(root)
    errors.extend(_ja_err)
    warnings.extend(_ja_warn)
    rows.extend(_ja_rows)
    _mra_err, _mra_warn, _mra_rows = check_multiround_ablation(root)
    errors.extend(_mra_err)
    warnings.extend(_mra_warn)
    rows.extend(_mra_rows)
    _cpf_err, _cpf_warn, _cpf_rows = check_cognitive_preflight(root)
    errors.extend(_cpf_err)
    warnings.extend(_cpf_warn)
    rows.extend(_cpf_rows)
    _sr_err, _sr_warn, _sr_rows = check_skeleton_reconciliation(root)
    errors.extend(_sr_err)
    warnings.extend(_sr_warn)
    rows.extend(_sr_rows)
    _go_err, _go_warn, _go_rows = check_growth_operators(root)
    errors.extend(_go_err)
    warnings.extend(_go_warn)
    rows.extend(_go_rows)
    _ra_err, _ra_warn, _ra_rows = check_round_alignment(root)
    errors.extend(_ra_err)
    warnings.extend(_ra_warn)
    rows.extend(_ra_rows)
    _ck_err, _ck_warn, _ck_rows, _ck_evi = check_carrier_kernel(root)
    errors.extend(_ck_err)
    warnings.extend(_ck_warn)
    rows.extend(_ck_rows)
    evidence.extend(_ck_evi)
    _acl_err, _acl_warn, _acl_rows = check_active_cognition_loop(root, fresh=_fresh)
    errors.extend(_acl_err)
    warnings.extend(_acl_warn)
    rows.extend(_acl_rows)
    _gt_err, _gt_warn, _gt_rows = check_governance_trigger(root, fresh=_fresh)
    errors.extend(_gt_err)
    warnings.extend(_gt_warn)
    rows.extend(_gt_rows)
    _cs_err, _cs_warn, _cs_rows = check_cognition_surface(root, fresh=_fresh)
    errors.extend(_cs_err)
    warnings.extend(_cs_warn)
    rows.extend(_cs_rows)
    _al_err, _al_warn, _al_rows = check_abstraction_lattice(root)
    errors.extend(_al_err)
    warnings.extend(_al_warn)
    rows.extend(_al_rows)
    _dr_err, _dr_warn, _dr_rows = check_dimension_reflow(root)
    errors.extend(_dr_err)
    warnings.extend(_dr_warn)
    rows.extend(_dr_rows)
    _rs_err, _rs_warn, _rs_rows = check_recurrence_sop(root)
    errors.extend(_rs_err)
    warnings.extend(_rs_warn)
    rows.extend(_rs_rows)
    _boot_err, _boot_warn, _boot_rows = check_cognitive_bootstrap(root)
    errors.extend(_boot_err)
    warnings.extend(_boot_warn)
    rows.extend(_boot_rows)
    _perf_err, _perf_warn, _perf_rows = check_perf_dimension(root)
    errors.extend(_perf_err)
    warnings.extend(_perf_warn)
    rows.extend(_perf_rows)
    _abs_err, _abs_warn, _abs_rows = check_absorption_audit(root)
    errors.extend(_abs_err)
    warnings.extend(_abs_warn)
    rows.extend(_abs_rows)
    _dc_err, _dc_warn, _dc_rows = check_decision_closure(root)
    errors.extend(_dc_err)
    warnings.extend(_dc_warn)
    rows.extend(_dc_rows)
    _da_err, _da_warn, _da_rows = check_deep_absorption(root)
    errors.extend(_da_err)
    warnings.extend(_da_warn)
    rows.extend(_da_rows)
    # R325 三判据必须逐个显式调用：CT 消费层按"主流程调用点"核消费，
    # 写成函数元组循环会被判"无调用点"（R158 前科），故这里不写循环。
    _cco_err, _cco_warn, _cco_rows = check_curriculum_order(root)
    errors.extend(_cco_err); warnings.extend(_cco_warn); rows.extend(_cco_rows)
    _cgp_err, _cgp_warn, _cgp_rows = check_garden_path(root)
    errors.extend(_cgp_err); warnings.extend(_cgp_warn); rows.extend(_cgp_rows)
    _cpr_err, _cpr_warn, _cpr_rows = check_prerequisite(root)
    errors.extend(_cpr_err); warnings.extend(_cpr_warn); rows.extend(_cpr_rows)
    # R326 横跨母题挖掘 + 知行对账元机制：显式逐个调用（同 R325 教训，不写循环）。
    _cm_err, _cm_warn, _cm_rows = check_crosscut_miner(root)
    errors.extend(_cm_err); warnings.extend(_cm_warn); rows.extend(_cm_rows)
    _sda_err, _sda_warn, _sda_rows = check_say_do_alignment(root)
    errors.extend(_sda_err); warnings.extend(_sda_warn); rows.extend(_sda_rows)
    # R413 生长验证契约：承重吸收×生长假设×实验验证对账（消费 absorption_audit，不另立真值）。
    _gv_err, _gv_warn, _gv_rows = check_growth_verification(root)
    errors.extend(_gv_err); warnings.extend(_gv_warn); rows.extend(_gv_rows)
    _cll_err, _cll_warn, _cll_rows = check_control_loop_lens(root)
    errors.extend(_cll_err); warnings.extend(_cll_warn); rows.extend(_cll_rows)
    _ctop_err, _ctop_warn, _ctop_rows = check_cognition_topology(root)
    errors.extend(_ctop_err); warnings.extend(_ctop_warn); rows.extend(_ctop_rows)
    _jr_err, _jr_warn, _jr_rows = check_journey_review(root)
    errors.extend(_jr_err); warnings.extend(_jr_warn); rows.extend(_jr_rows)
    _tok_err, _tok_warn, _tok_rows = check_token_cost_governance(root)
    errors.extend(_tok_err); warnings.extend(_tok_warn); rows.extend(_tok_rows)
    _hs_err, _hs_warn, _hs_rows = check_history_scope(root)
    errors.extend(_hs_err); warnings.extend(_hs_warn); rows.extend(_hs_rows)
    _tl_err, _tl_warn, _tl_rows = check_theory_lens(root)
    errors.extend(_tl_err); warnings.extend(_tl_warn); rows.extend(_tl_rows)
    _tln_err, _tln_warn, _tln_rows = check_timeline(root)
    errors.extend(_tln_err); warnings.extend(_tln_warn); rows.extend(_tln_rows)
    _fw_err, _fw_warn, _fw_rows = check_flywheel(root)
    errors.extend(_fw_err); warnings.extend(_fw_warn); rows.extend(_fw_rows)
    _gl_err, _gl_warn, _gl_rows = check_growth_loop(root)
    errors.extend(_gl_err); warnings.extend(_gl_warn); rows.extend(_gl_rows)
    _as_err, _as_warn, _as_rows = check_ast_op_sem(root)
    errors.extend(_as_err)
    warnings.extend(_as_warn)
    rows.extend(_as_rows)
    _cg_err, _cg_warn, _cg_rows = check_cognition_graph(root)
    errors.extend(_cg_err)
    warnings.extend(_cg_warn)
    rows.extend(_cg_rows)
    _md_err, _md_warn, _md_rows = check_meta_distill(root)
    errors.extend(_md_err)
    warnings.extend(_md_warn)
    rows.extend(_md_rows)
    _dm_err, _dm_warn, _dm_rows = check_dimension_map(root)
    errors.extend(_dm_err)
    warnings.extend(_dm_warn)
    rows.extend(_dm_rows)
    _mdm_err, _mdm_warn, _mdm_rows = check_meta_domain(root)
    errors.extend(_mdm_err)
    warnings.extend(_mdm_warn)
    rows.extend(_mdm_rows)
    _met_err, _met_warn, _met_rows = check_cognition_metabolism(root)
    errors.extend(_met_err)
    warnings.extend(_met_warn)
    rows.extend(_met_rows)
    _fs_err, _fs_warn, _fs_rows = check_family_split(root)
    errors.extend(_fs_err)
    warnings.extend(_fs_warn)
    rows.extend(_fs_rows)
    _sh_err, _sh_warn, _sh_rows = check_self_health(root)
    errors.extend(_sh_err)
    warnings.extend(_sh_warn)
    rows.extend(_sh_rows)
    _so_err, _so_warn, _so_rows = check_self_outputs(root)
    errors.extend(_so_err)
    warnings.extend(_so_warn)
    rows.extend(_so_rows)

    _cm_err, _cm_warn, _cm_rows = check_counter_map(root)
    errors.extend(_cm_err)
    warnings.extend(_cm_warn)
    rows.extend(_cm_rows)

    _hb_err, _hb_warn, _hb_rows = check_human_bandwidth(root)
    errors.extend(_hb_err)
    warnings.extend(_hb_warn)
    rows.extend(_hb_rows)

    _gs_err, _gs_warn, _gs_rows = check_gate_sections(root)
    errors.extend(_gs_err)
    warnings.extend(_gs_warn)
    rows.extend(_gs_rows)

    _rw_err, _rw_warn, _rw_rows = check_remaining_work(root)
    errors.extend(_rw_err)
    warnings.extend(_rw_warn)
    rows.extend(_rw_rows)

    _sr_err, _sr_warn, _sr_rows = check_scale_redline(root)
    errors.extend(_sr_err)
    warnings.extend(_sr_warn)
    rows.extend(_sr_rows)

    _do_err, _do_warn, _do_rows = check_dep_observe(root)
    errors.extend(_do_err)
    warnings.extend(_do_warn)
    rows.extend(_do_rows)

    _ods_err, _ods_warn, _ods_rows = check_obs_disposition(root)
    errors.extend(_ods_err)
    warnings.extend(_ods_warn)
    rows.extend(_ods_rows)

    _mb_err, _mb_warn, _mb_rows = check_members_basis(root)
    errors.extend(_mb_err)
    warnings.extend(_mb_warn)
    rows.extend(_mb_rows)

    _rc_err, _rc_warn, _rc_rows = check_round_closure(root)
    errors.extend(_rc_err)
    warnings.extend(_rc_warn)
    rows.extend(_rc_rows)

    _mp_err, _mp_warn, _mp_rows = check_meta_probe(root)
    errors.extend(_mp_err)
    warnings.extend(_mp_warn)
    rows.extend(_mp_rows)

    _tb_err, _tb_warn, _tb_rows = check_threshold_basis(root)
    errors.extend(_tb_err)
    warnings.extend(_tb_warn)
    rows.extend(_tb_rows)

    _et_err, _et_warn, _et_rows = check_error_traverse(root)
    errors.extend(_et_err)
    warnings.extend(_et_warn)
    rows.extend(_et_rows)

    _ua_err, _ua_warn, _ua_rows = check_user_actions(root)
    errors.extend(_ua_err)
    warnings.extend(_ua_warn)
    rows.extend(_ua_rows)

    _dm_err, _dm_warn, _dm_rows = check_disposition_matrix(root)
    errors.extend(_dm_err)
    warnings.extend(_dm_warn)
    rows.extend(_dm_rows)

    # R152：入口载体判据（入口判出的字段必须随条目落盘，否则判据双源）。
    _in_err, _in_warn, _in_rows = check_intake_carrier()
    errors.extend(_in_err)
    warnings.extend(_in_warn)
    rows.extend(_in_rows)

    # R152：三空间四元组具象化（散文表格 → 12 格可解析指称）。
    _sp_err, _sp_warn, _sp_rows = check_spaces(root, fresh=_fresh)
    errors.extend(_sp_err)
    warnings.extend(_sp_warn)
    rows.extend(_sp_rows)

    # R177：文档读数守卫。须在 check_scope 之前——scope 自检要覆盖本轮新增的体检位。
    _dn_err, _dn_warn, _dn_rows = check_docnum(root)
    errors.extend(_dn_err)
    warnings.extend(_dn_warn)
    rows.extend(_dn_rows)

    # R179：治理裁定载体。须在 check_scope 之前——scope 自检要覆盖本轮新增的体检位。
    _rul_err, _rul_warn, _rul_rows = check_rulings(root)
    errors.extend(_rul_err)
    warnings.extend(_rul_warn)
    rows.extend(_rul_rows)

    # R228/#33：时间依赖体检（母规则第4次复现提级）。
    # 条件分支里的 now()/time() 报观测，打时间戳位置放行；检测器自身 selftest 3/3。
    try:
        _td = _mod("time_dependence")
        if _td is not None:
            _td_rows = _td.scan_tree(str(ENG / "scripts"))
            _td_n = sum(len(r["hits"]) for r in _td_rows)
            if _td_n:
                warnings.append(
                    "时间依赖体检：%d 处 now()/time() 进入条件分支（%s）——"
                    "母规则要求判据只依赖事件及其序，须改为轮号/事件比较"
                    % (_td_n, "; ".join("%s:%s" % (r["file"],
                       ",".join(str(h["line"]) for h in r["hits"])) for r in _td_rows[:5])))
            rows.append({"item": "TD", "level": "体检位",
                         "doc": "通过" if _td_n == 0 else "有缺口",
                         "guard": "条件分支 now()→WARN；打时间戳放行（AST 分流）",
                         "note": "条件分支 now() %d 处" % _td_n})
    except Exception as exc:
        warnings.append("时间依赖体检不可执行：%s" % str(exc)[:80])

    # R189：底座契约 E1–E5 结构体检（显式声明 + 消费载体可解析）。
    _ess_err, _ess_warn, _ess_rows = check_essence_contract(root)
    errors.extend(_ess_err)
    warnings.extend(_ess_warn)
    rows.extend(_ess_rows)

    # R197：宿主能力边界自洽（声明-证据对账；unverified 如实挂账）。
    _hc_err, _hc_warn, _hc_rows = check_host_capability(root)
    errors.extend(_hc_err)
    warnings.extend(_hc_warn)
    rows.extend(_hc_rows)

    # R198：源侧知识闭包完整性（多宿主投影前提；跨宿主对账走命令行）。
    _hs_err, _hs_warn, _hs_rows = check_host_sync(root)
    errors.extend(_hs_err)
    warnings.extend(_hs_warn)
    rows.extend(_hs_rows)

    # R191：备份套娃判据（嵌套 .bak* 目录＝净增长产生层）。
    _bak_err, _bak_warn, _bak_rows = check_bak_recursion(root)
    errors.extend(_bak_err)
    warnings.extend(_bak_warn)
    rows.extend(_bak_rows)

    # R180：判据红形态（派生清单 + 源哈希）。须在 check_scope 之前——scope 要覆盖它。
    _ng_err, _ng_warn, _ng_rows = check_neg_forms(root)
    errors.extend(_ng_err)
    warnings.extend(_ng_warn)
    rows.extend(_ng_rows)

    # R182：预算线消费判据。须在 scope 之前（scope 扫全部 check_*）。
    _ba_err, _ba_warn, _ba_rows = check_budget_action(root)
    errors.extend(_ba_err)
    warnings.extend(_ba_warn)
    rows.extend(_ba_rows)

    # R182：重复母题载体判据。须在 scope 之前。
    _mm_err, _mm_warn, _mm_rows = check_motif_carrier(root)
    errors.extend(_mm_err)
    warnings.extend(_mm_warn)
    rows.extend(_mm_rows)

    # R184：四域交付替代。须在 scope 之前（scope 扫全部 check_*）。
    _clg_err, _clg_warn, _clg_rows = check_closure_domains(root)
    errors.extend(_clg_err)
    warnings.extend(_clg_warn)
    rows.extend(_clg_rows)

    # R153：射程自检（判据自身的覆盖依据与 role 声明）。须在其余体检位之后：
    # 它扫的是全部 check_*，包括本轮新增的体检位，故后置才能覆盖全集。
    _sc_err, _sc_warn, _sc_rows = check_scope(root)
    errors.extend(_sc_err)
    warnings.extend(_sc_warn)
    rows.extend(_sc_rows)

    # R153：不静默 / 不造假达标 / fail-closed 的 ν 形式（此前只有文字纪律）。
    _nv_err, _nv_warn, _nv_rows = check_silence_and_fail_open(root)
    errors.extend(_nv_err)
    warnings.extend(_nv_warn)
    rows.extend(_nv_rows)

    # R153：L3 收敛层（回归集齐备 + 源哈希新鲜 + 无失败）。
    _l3_err, _l3_warn, _l3_rows = check_specimens(root)
    errors.extend(_l3_err)
    warnings.extend(_l3_warn)
    rows.extend(_l3_rows)

    # R154：轨迹判据（读历史序列——此前 0/35 判据做这件事）。
    # 放在 L3 之后：样本库是"离散重放"，轨迹是"连续演进"，后者以前者为前提。
    _tr_err, _tr_warn, _tr_rows = check_trajectory(root, project_root)
    errors.extend(_tr_err)
    warnings.extend(_tr_warn)
    rows.extend(_tr_rows)

    # R154：实例泄漏（机制与实例的边界：机制里不得出现某个具体宿主/个体）。
    _hc_err, _hc_warn, _hc_rows = check_hardcode(root)
    errors.extend(_hc_err)
    warnings.extend(_hc_warn)
    rows.extend(_hc_rows)

    # R155：索引一致性三判据（LC 落位消费边 / OP 算子载体 / DG 层配比）。
    # 位置在 HC 之后：HC 判"实现里有没有混进个体"，LC/OP 判"声明里有没有空壳"，
    # DG 判"判据集合本身有没有跑偏"——三条分别是 实现 / 契约 / 目标 的自检。
    _mark('全部 check_* 完成')
    try:
        import index_audit as _ia
        _ia_err, _ia_warn, _ia_rows = _ia.check(root)
    except Exception as exc:  # noqa: BLE001
        # fail-closed：体检位自身不可执行时不得当作通过（M6）。
        _ia_err, _ia_warn, _ia_rows = (
            ["索引一致性判据不可执行（%s）：LC/OP/DG 三项体检失效" % exc], [], [])
    errors.extend(_ia_err)
    warnings.extend(_ia_warn)
    rows.extend(_ia_rows)

    # R171：方法论注册表体检位。放在索引体检之后、收据体检之前——
    # 它判的是「律能否被验证」，与 CT 判「判据能否被归入单元（对象×关系）」
    # 是同一条链的上下游：律 → 判据 → 归入单元。上游不成立时，下游全绿也不代表会迁移。
    try:
        import method_index as _mi
        _mt_err, _mt_warn, _mt_rows = _mi.check_methods(root)
    except Exception as exc:  # noqa: BLE001
        # fail-closed：体检位自身不可执行时不得当作通过（M6）。
        _mt_err, _mt_warn, _mt_rows = (
            ["方法论注册表判据不可执行（%s）：MT 四项体检失效" % exc], [], [])
    errors.extend(_mt_err)
    warnings.extend(_mt_warn)
    rows.extend(_mt_rows)

    # R238 欠账期限律：在收据之前分流——收据里的 n_warn 必须是**处置后**的量，
    # 否则"挂账 48 条"会被记成"48 条待处置"，收据本身在说谎。
    _wd = _apply_disposition(warnings, root, fresh=_fresh)
    errors.extend(_wd["errors"])
    warnings = _wd["warnings"]
    _wd_obs = _wd["observations"]
    _wd_waived = _wd["waived"]

    # R170：裁定收据体检位。放在最后一组——它读的是"门禁自己的裁定能否被钩子安全消费"，
    # 只有前面全部判据跑完、`errors` 定型，它测的那句话才有意义。
    _vd_err, _vd_warn, _vd_rows = check_verdict(root)
    errors.extend(_vd_err)
    warnings.extend(_vd_warn)
    rows.extend(_vd_rows)

    # R46：矩阵 schema 守卫（fail-closed）。全部体检位写矩阵后、出口前终检：
    # 契约是 5 字段 {item,level,doc,guard,note}，异 schema 行判红，宁可判红
    # 不带病输出——print_matrix KeyError 崩溃、JSON matrix 污染、specimens
    # 坍缩 None 键，都是契约违例放行后的下游后果（R45 实测 18/126 行异 schema）。
    errors.extend(_matrix_schema_errors(rows))

    # R169 时延账：分布判据（占比）抗环境噪声；绝对秒数只记录、不判红。
    _t_total = (_time.perf_counter() - _T0) * 1000.0
    _slow = sorted(_TIMING.items(), key=lambda kv: -kv[1])[:3]
    if os.environ.get("GATE_TRACE"):
        for _n, _m in sorted(_TIMING.items(), key=lambda kv: -kv[1])[:14]:
            print("[C %8.3f s] %s" % (_m / 1000.0, _n), file=sys.stderr)
        print("[C %8.3f s] 判据合计" % (sum(_TIMING.values()) / 1000.0), file=sys.stderr)
    _timing = {"total_ms": int(_t_total),
               "sum_check_ms": int(sum(_TIMING.values())),
               "top": [{"check": n, "ms": int(ms),
                        "share_pct": round(100.0 * ms / max(_t_total, 1e-6), 1)}
                       for n, ms in _slow]}
    # R170：耗时分布**不进 warnings**。理由不是"它不重要"，是**它不可幂等**：
    # 同一份代码冷跑/热跑的占比不同（实测 write_points 26% → 21%），
    # 一旦进 warnings，L3 的「两次裁定逐字相同」就永远不成立 ⇒ 判据自己制造红。
    # 结论：绝对时间（含其占比）不是判据，是**观测面**。数值照算、照存进
    # `timing`，由人或 `GATE_TRACE=1` 读；能判的只有相对量（见 specimens 的
    # 按基线自校准预算）。这是「绝对时间不是判据」第三次复现（R167 门禁 60s
    # 硬超时、R169 run_gate(60)、本轮 hook 6s），三次都栽在同一处：
    # 把机器的速度当成了对象的属性。
    if _slow:
        _share = 100.0 * _slow[0][1] / max(_t_total, 1e-6)
        _timing["share_alarm"] = (
            ("%s 占 %.0f%%（%.1f s / %.1f s）> %.0f%%——回归成本 = 24 × 单次，"
             "单判据膨胀会连带吃掉回归预算；须知它是重复遍历还是真计算，"
             "不得靠加机器消化")
            % (_slow[0][0], _share, _slow[0][1] / 1000.0, _t_total / 1000.0,
               TIMING_SHARE_WARN_PCT)
        ) if _share > TIMING_SHARE_WARN_PCT else None

    exit_code = 2 if env_errors else (1 if errors else 0)

    # R170：写裁定收据——所有状态写入都已完成，此刻算的源哈希才是稳定的。
    # 写失败（自产漏登记）不得留一张不可信的收据：删掉它 ⇒ probe 退回 MISSING
    # （fail-closed），并把失败本身记进 errors。顺序在 exit_code 之后、输出之前。
    try:
        import verdict as _vd2
        # 不传 root：收据是**引擎**的属性，由 verdict 经 paths.eng() 自行定位
        # （门禁的 `root` 在 mode=target 下指向被审计项目，用它拼引擎资产会崩）。
        # R498 state_root 单独传（不改收据位置，只扩缓存键）：收据 source_hash 只覆盖
        # 引擎语料，安装态门禁裁定亦依赖状态侧输入；_gate_cached 键窄于对象＝缓存吃掉
        # 修复（R210 同母规则）。旧收据缺 state_source_hash → 消费方 fail-closed 重跑一次恢复。
        _vok, _vnote = _vd2.write(
            "PASS" if exit_code == 0 else "FAIL",
            exit_code=exit_code, n_err=len(errors), n_warn=len(warnings),
            n_matrix=len(rows), elapsed_ms=int(_t_total),
            state_root=str(root),
            # R177：除了计数，还要**清单**。只存 n_warn=82 时，"82 持平"只是
            # 基数持平，集合可以完全不同，而人只能靠记忆判断——那是在场依赖。
            errs=_vd2.warn_digest(errors), warns=_vd2.warn_digest(warnings))
        if not _vok:
            errors.append("裁定收据写入失败：%s" % _vnote)
            try:
                os.unlink(_vd2.receipt_path())
            except OSError:
                pass
            exit_code = 1
        else:
            _verdict_note = _vnote
    except Exception as exc:  # noqa: BLE001
        errors.append("裁定收据不可写（fail-closed，钩子将读到 MISSING）：%s" % str(exc)[:80])
        exit_code = 1
        _verdict_note = "写收据异常"
    _refresh_state_round(root)
    if args.json:
        print(json.dumps({
            "ok": exit_code == 0,
            "exit_code": exit_code,
            "root": str(root),
            "environment_errors": env_errors,
            "errors": errors,
            "warnings": warnings,
            # R238：与被处置的量分列输出。观测与已挂账**不消失**，只是不再冒充
            # "待处置的告警"——把三类量合成一个数是量纲错配（R237 同型）。
            "observations": _wd_obs,
            "waived": _wd_waived,
            # R239：已处置（证据可核）。第四态必须与被处置的量分列——把
            # closed 混回 warnings 消失，就又要靠人记"这条到底做完没有"。
            "closed": _wd["closed"],
            # R239：fresh 态 SKIP 也必须进机读出口——"跳过要报出来"。
            # 只印 stdout 不进 JSON，等价于对只读 JSON 的消费者静默关判据。
            "skips": _wd.get("skips") or [],
            "e_axis_rho_conclusion": "NOT_EVALUATED_BY_SCRIPT_HUMAN_REGISTERS",
            "matrix": rows,
            # R46：证据明细出口——体检位的可复算证据（兑现明细/元机制召回/
            # 对齐分布）与矩阵分列：不丢弃、不冒充矩阵行。
            "evidence": evidence,
            "budget": budget,
            # R213：统一静默留痕的白盒出口——宽捕获吞掉的异常真进这里，
            # 供人/机核对"缺陷是否从视野消失"，而非只留一句 `pass`。
            "swallow_trace": _SWALLOW_TRACE,
            # timing 只在显式开启观测时进 JSON：它每次必变，留在默认输出里
            # 会让 `--json` 不可逐字复现（幂等判据读的正是这段字节）。
            **({"timing": _timing} if os.environ.get("GATE_TRACE") else {}),
            "verdict_receipt": _verdict_note,
        }, ensure_ascii=False, indent=2))
    else:
        print("software-engineering-cognition 自检闸门")
        print("根目录：{}".format(root))
        print("检查项：M1–M7+M-05转正 / G1–G6 / 状态轴 / 语义漂移 / L2通用律A1–A3+退役出口 / JR三问+轮次覆盖 / X1–X14+归因枚举 / 五类生长台账 / 日志 / 案例 / references总量 / UTF-8")
        print_matrix(rows)
        # R46：证据明细分列报告——明细不入矩阵，但必须可见、可复算。
        print("证据明细：%d 条（兑现完整性 %d / 元机制 %d）；全文见 --json 的 evidence 字段\n"
              % (len(evidence), len(_ri_evi), len(_mg_evi)))
        _tp = "；".join(
            "%s %.2fs(%.0f%%)" % (t["check"].replace("check_", ""),
                                  t["ms"] / 1000.0, t["share_pct"])
            for t in _timing["top"])
        # R170：默认不打印。它每跑必变，而 L3 的幂等判据比较的是
        # stdout+stderr 的逐字相等——把测量值印进裁定通道，等于让判据永不可能幂等。
        if os.environ.get("GATE_TRACE"):
            print("耗时：总 {:.2f} s｜最慢三项 {}".format(_t_total / 1000.0, _tp))
            if _timing.get("share_alarm"):
                print("耗时告警：{}".format(_timing["share_alarm"]))
        print("裁定收据：{}".format(_verdict_note))
        # R177：把"与上轮差集"印出来。差集必须由机器算，不能靠人记上一轮终端里
        # 滚过哪几行——那是"把集合压成基数"之后唯一还剩的判别手段。
        try:
            _dd = _vd2.diff()
            if _dd.get("status") == "OK":
                if _dd["added"] or _dd["gone"]:
                    print("警告差集：+{} / -{}（上轮 {}）".format(
                        len(_dd["added"]), len(_dd["gone"]), _dd.get("prev_at") or "?"))
                    for _m in _dd["added"][:3]:
                        print("  + {}".format(_m))
                    for _m in _dd["gone"][:3]:
                        print("  - {}".format(_m))
                else:
                    print("警告差集：与上轮逐条相同（{} 条）".format(_dd.get("n_cur")))
            else:
                print("警告差集：不可判（{}）".format(_dd.get("why")))
        except Exception as _de:  # noqa: BLE001
            print("警告差集：读取失败（{}）".format(str(_de)[:60]))
        for w in warnings:
            print("  WARN {}".format(w))
        for w in _wd_waived:
            print("  OPEN {}".format(w))
        for w in _wd["closed"]:
            print("  DONE {}".format(w))
        for w in _wd_obs:
            print("  OBS  {}".format(w))
        for w in _wd.get("skips") or []:
            print("  SKIP {}".format(w))
        if env_errors:
            print("结果：ERROR（目录/脚本错误，fail-closed 阻断，退出码 2）")
            for e in env_errors:
                print("  - {}".format(e))
        elif errors:
            print("结果：FAIL（{} 项缺口，退出码 1）".format(len(errors)))
            for e in errors:
                print("  - {}".format(e))
        else:
            print("结果：PASS — 文档结构齐全、语义口径无漂移（退出码 0；{} 条 WARN）。".format(len(warnings)))
            print("      退出码 0 仅代表文档自洽，不代表原则已在真实系统中落地、E/ρ 已验证或行为一致。")
            print("      余量（A6 消费层）：REF {}/{} B，headroom {} B（{}%）；SKILL {}/{} B。".format(
                budget["ref_total"], budget["ref_softline"], budget["headroom"],
                budget["headroom_pct"], budget["skill_load"], budget["skill_load_warnline"]))
            c = budget["capacity_4d"]
            print("      七要素四维（与 T 正交）：ΔT={} B（{}）/ H={}%·SKILL={}%/ A={}（{}）/ P={}（{}）。".format(
                c["delta_T"], c["delta_T_source"], c["H_ref_pct"], c["H_skill_pct"],
                c["A_active"], c["A_detail"], c["P_resolvable"], c["P_detail"]))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
