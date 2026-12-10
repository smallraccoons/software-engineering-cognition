#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""索引一致性三判据（R155）：落位消费边 LC / 算子载体 OP / 层配比 DG。

三条都源于同一母规则：**载体存在 ≠ 被消费**（A2 触发≠消费律）。
本插件的索引（.criteria-index.json + harvest-queue.json）此前只保证"有落位记录"，
不保证"落位被消费"，于是实测出现两个空转：

  ① 58 条落位 / 37 条判据 / **0 条判据反向引用认知编号** —— 认知被存放，没被执行；
  ② `operators` 字段为 null —— 算子（遍历/递归/循环/复合/6 关系）只有定义没有载体，
     而 criteria_sv.SITER 早已是遍历算子的实现。契约↔实现双源，与 R153 attribution_schema 同款缺陷。

第三条 DG 是本轮新发现的**向内坍缩**：9 条人工判据全部判插件自身，0 条判软件工程产物。
判据系统持续自优化而不去干活——这不是懒惰，是激励结构：元层缺陷比域层缺陷更容易被自己发现。

判据量（每条的物理量都对齐它要判的那件事，不是"有没有写字段"）：
  LC：`landed` 条目中被**判据实现**消费的比例；只落文档/只落别处执行器的一律计入"未判据化"。
      两档证据分开报（判据声明 / 代码提及），因为"注释里提到"不等于"被判据消费"。
  OP：索引声明的算子集 ⊇ 判据实际使用的 cell 值集；多出的（用了没声明）判红。
  DG：域层判据数 / 元层判据数。元层占比 > 阈值 WARN——阈值 0.7 取"元层不得超过四分之三"，
      这是**警告线不是目标**：域层判据本就比元层少（元层是保护域层的），但全为元层即坍缩。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import io
import json
import os
import re
import sys
try:
    from srcset import iter_sources as _iter_sources
except ImportError:  # 以文件方式被加载时（gate importlib）
    import importlib.util as _iu
    import os as _o
    _sp = _iu.spec_from_file_location(
        "srcset", _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "srcset.py"))
    _m = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(_m)
    _iter_sources = _m.iter_sources


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

# 元层判据：判"判据系统自身"的。按**判据对象**识别，不按名字：
# 判据名下标提到的对象若只是 scripts/ 与索引本身，它就是元层。
META_TARGETS = ("criteria-index", "harvest-queue", "specimens", "traj", "scope",
                "gate", "ledger", "spaces", "attribution", "operators",
                "universe", "self", "meta")
# 域层判据：判软件工程产物。按 G1–G6 与常见产物锚点识别。
DOMAIN_ANCHORS = ("contract", "schema_drift", "migration", "trace_matrix",
                  "build", "signoff", "req_", "api_", "db_", "g1", "g2", "g3",
                  "g4", "g5", "g6", "coverage_req", "nfr")

META_RATIO_WARN = 0.70


def _load(root):
    p = str(paths.eng("archive", ".criteria-index.json"))
    if not os.path.exists(p):
        return None
    return json.load(io.open(p, encoding="utf-8"))


def _load_queue(root):
    p = os.path.join(root, "references", "harvest-queue.json")
    if not os.path.exists(p):
        return None
    return json.load(io.open(p, encoding="utf-8"))


def _scripts_text(root):
    d = ENG
    out = {}
    if not os.path.isdir(d):
        return out
    _srcs, _snap = _iter_sources(d)
    excluded_snapshot = _snap
    for n in _srcs:
        if not n.endswith(".py"):
            continue
        try:
            out[n] = io.open(os.path.join(d, n), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
    return out


# ---------------------------------------------------------------- LC 落位消费边
def check_landing_consume(root):
    """落位消费边（LC）：**分母先定义，再谈率**。

    R156 复查：470 条里 412 条 landing=null；58 条已落位中
    skill:45 / doc:7 / rule:5 / waive:2。旧口径用 rule 落位做分母（5），
    样本太小；用全集做分母（470）则率 1%，告警被当噪声忽略。

    真问题不是率低，是**分母没定义**：一条认知该不该要求判据化，
    取决于它的四合法位（R154）与可机检性：
      mechanism → 必须落 rule:/gate:（进判据），进分母
      config/sample/ledger → 合法沉淀位，不进分母（但必须报出剔除数）
      undecidable → 须人工定，不进分母、也不得冒充通过
    """
    errors, warnings, rows = [], [], []
    q = _load_queue(root)
    idx = _load(root)
    if q is None or idx is None:
        rows.append({"item": "LC", "level": "体检位", "doc": "不可执行",
                     "guard": "前缀不成立（队列/索引缺失）", "note": ""})
        return errors, warnings, rows

    crit = idx.get("criteria") or {}
    crit_text = {}
    for name, v in crit.items():
        crit_text[name] = " ".join([name, str(v.get("desc") or ""),
                                    str(v.get("script") or "")])
    crit_blob = "\n".join(crit_text.values())
    code = _scripts_text(root)
    ents = q.get("entries") or []

    # R169：判据化率必须读**链表**，不是队列里的自由文本字段。
    # 实测：`link()` 早已把 H-0480→check_trigger_receipt、H-0482→check_landing_link
    # 写进 `.landing-map.json`，而 LC 只读 `e["landing"]`（从没被 link 更新过），
    # 于是「机制位无着落 112 条」是一个**永久噪音**：判据化率不读判据化的账本。
    # 同一物理量两个源（字段 vs 链表），必有一源是陈的。以链表为准：
    # 它由唯一落盘入口 `_save_map` 维护、判据存在性由 `audit.refute` 对账。
    links, link_why = {}, None
    try:
        p_map = str(paths.eng("archive", ".landing-map.json"))
        if not os.path.exists(p_map):
            raise OSError("链表缺失：%s" % p_map)
        mp = json.load(io.open(p_map, encoding="utf-8"))
        for ln in mp.get("links") or []:
            if ln.get("cog") and ln.get("criterion"):
                links.setdefault(ln["cog"], []).append(ln["criterion"])
    except (OSError, ValueError) as exc:
        link_why = "链表不可读：%s（判据化率回落字段口径，须报数）" % exc
    if link_why:
        warnings.append("落位消费边 LC：" + link_why)

    def _vals(e):
        v = e.get("landing")
        v = v if isinstance(v, list) else ([v] if v else [])
        return list(v) + ["rule:" + c for c in links.get(e.get("id"), [])]

    # 位分布（未定性的条目不得静默：naked 必须报数）
    pos = {"mechanism": [], "config": [], "sample": [], "ledger": [],
           "undecidable": [], None: []}
    for e in ents:
        pos.setdefault(e.get("locus"), []).append(e)
    naked = pos.get(None, [])

    mech = pos["mechanism"]
    mech_judged, mech_presented, mech_none = [], [], []
    mech_pending = []       # R181：`pending-rule:` 是第三类，不是「散文呈现」
    # R169：机制位的分母须可分「可定域 / 缺出处域」。
    # 实测 538 条里只有 78 条带 `evidence.project`（R152 契约之后才强制），
    # 存量条目的 file 是相对路径 `.workbuddy\\memory\\2026-11-25.md`——**项目名在
    # 生产时就被压掉**，事后无从反推。把它们混进"无着落"，等于要求每轮为
    # 40 条不属于任何域的不变量逐个裁定；而判据化率的分母若含不可判定项，
    # 这个比率就不再是"覆盖率"，是"不可判定项占多大比例"。
    # 故：缺域者单列，仍报数（不得静默），但不进主分母。
    unattributed = [e["id"] for e in mech if not ((e.get("evidence") or {}).get("project"))]
    mech_attr = [e for e in mech if (e.get("evidence") or {}).get("project")]
    mech = mech_attr                    # 主分母＝可定域的机制位
    for e in mech:
        vals = [str(x) for x in _vals(e)]
        # R181：`pending-rule:` 不是载体，也不是「写进 doc/skill」。
        # 原实现把它落进 `elif vals` ⇒ 机械位「仅散文呈现」从 19 涨到 85，
        # 看起来像"更多认知进了文档"，其实一条都没进——只是 66 条从"无着落"
        # 搬到了另一个不准确的桶里。**pending 的语义是"目标已定、载体未生"**：
        # 它仍属"未判据化"（分母内、judged 外），单列报数。
        pend = [x for x in vals if x.startswith("pending-rule:")]
        vals = [x for x in vals if not x.startswith("pending-rule:")]
        rule = [x[5:].strip() for x in vals if x.startswith("rule:")]
        gatex = [x for x in vals if x.startswith("gate:")]
        if rule or gatex:
            hit = [r for r in rule if r and r in crit_blob]
            if hit or gatex:
                mech_judged.append((e["id"], (hit or gatex)[0]))
            else:
                mech_none.append((e["id"], rule or gatex, "判据声明与代码均无此名"))
        elif vals:
            mech_presented.append((e["id"], vals[0]))
        elif pend:
            mech_pending.append((e["id"], pend[0]))
        else:
            mech_none.append((e["id"], [], "机制位未落任何位"))

    rate = (100.0 * len(mech_judged) / len(mech)) if mech else 0.0
    _n = ("机制位 %d：判据化 %d（%.1f%%）/ 仅散文呈现 %d / 待建 %d / 无着落 %d；"
          "非机制位 %d 不计入分母（config %d / sample %d / ledger %d）；"
          "未定性 %d / 不可判 %d")
    rows.append({"item": "LC", "level": "体检位",
                 "doc": "通过" if mech and len(mech_judged) == len(mech) else "有缺口",
                 "guard": "WARN（机制位未判据化）；不判红（存量为挂账，不得当通过）",
                 "note": _n % (len(mech), len(mech_judged), rate,
                               len(mech_presented), len(mech_pending), len(mech_none),
                               len(ents) - len(mech) - len(naked) - len(pos["undecidable"]),
                               len(pos["config"]), len(pos["sample"]), len(pos["ledger"]),
                               len(naked), len(pos["undecidable"]))})
    if naked:
        warnings.append("落位消费边 LC：%d 条条目无 locus 定性——分母不可定义时"
                        "「判据化率」是伪指标；跑 landing_triage.py" % len(naked))
    if mech_none:
        warnings.append("落位消费边 LC：机制位无着落 %d 条（例 %s）——"
                        "不变量只沉淀不执行＝不可证伪%s" %
                        (len(mech_none), ", ".join(x[0] for x in mech_none[:5]),
                         "；另有 %d 条已定待建律（pending-rule，见 H7），"
                         "它们仍算未判据化、不算散文" % len(mech_pending)
                         if mech_pending else ""))
    if unattributed:
        warnings.append("落位消费边 LC：机制位缺出处域 %d 条（例 %s）——**不是待人裁定，"
                        "是无从裁定**：`evidence.project` 在采集时被压掉，相对路径无法"
                        "反推项目。处置是回填出处（一次机械回溯），不是逐条给 link"
                        "（逐条猜出来的链会让判据化率变成伪指标）" %
                        (len(unattributed), ", ".join(unattributed[:5])))
    if mech_presented:
        warnings.append("落位消费边 LC：机制位仅散文呈现 %d 条（例 %s）——"
                        "写进 doc/skill 不等于进判据，改写即失效" %
                        (len(mech_presented), ", ".join(x[0] for x in mech_presented[:5])))
    return errors, warnings, rows


def check_operators(root):
    """索引声明的算子集须覆盖判据实际使用的 cell 值集；未声明的使用判红。"""
    errors, warnings, rows = [], [], []
    idx = _load(root)
    if idx is None:
        rows.append({"item": "OP", "level": "体检位", "doc": "不可执行",
                     "guard": "索引缺失", "note": ""})
        return errors, warnings, rows

    ops = idx.get("operators")
    crit = idx.get("criteria") or {}
    # 实际使用：cell 的两维值（对象类, 关系算子）
    used_obj, used_rel = set(), set()
    for name, v in crit.items():
        cell = v.get("cell") or []
        if len(cell) >= 1 and cell[0]:
            used_obj.add(str(cell[0]))
        if len(cell) >= 2 and cell[1]:
            used_rel.add(str(cell[1]))

    if not ops:
        # 未声明：报数不判红（历史条目按写入时口径，N-95）。但"用了却没处声明"必须点名。
        rows.append({"item": "OP", "level": "体检位", "doc": "有提示",
                     "guard": "WARN（operators 未声明）",
                     "note": "实现使用 对象类 %d 种 / 关系算子 %d 种：%s"
                             % (len(used_obj), len(used_rel), "、".join(sorted(used_rel)))})
        warnings.append("算子载体 OP：索引 operators 字段为空，而实现已使用 %d 种关系算子——"
                        "算子只有定义无载体（契约↔实现双源）" % len(used_rel))
        return errors, warnings, rows

    # 声明的收集口径：`{族名: {算子: 说明}}` 取算子名；`{算子: 说明}` 取键；
    # 列表取成员。三种存储形态都认——但**只认名字**，说明文本不参与匹配
    # （说明里出现"ALIGN"不等于声明了 ALIGN）。
    declared = set()
    for k, v in (ops or {}).items():
        if isinstance(v, dict):
            declared.update(v.keys())
            declared.add(k)
        elif isinstance(v, list):
            declared.update(str(x) for x in v)
        else:
            declared.add(k)
    missing = sorted(used_rel - declared)
    if missing:
        errors.append("算子载体 OP：判据使用了未声明的算子 %s（索引未收录 ⇒ 无法被检查/复用）"
                      % "、".join(missing))
    rows.append({"item": "OP", "level": "体检位",
                 "doc": "通过" if not missing else "未通过",
                 "guard": "ERROR（使用未声明的算子）",
                 "note": "算子声明 %d 项 ⊇ 实际使用 %d 项；缺 %d 项"
                         % (len(declared), len(used_rel), len(missing))})
    return errors, warnings, rows


# ---------------------------------------------------------------- DG 层配比
def check_domain_meta_ratio(root):
    """域层（判工程产物）/ 元层（判插件自身）判据配比；全为元层即向内坍缩。"""
    errors, warnings, rows = [], [], []
    idx = _load(root)
    if idx is None:
        rows.append({"item": "DG", "level": "体检位", "doc": "不可执行",
                     "guard": "索引缺失", "note": ""})
        return errors, warnings, rows
    crit = idx.get("criteria") or {}
    meta, domain, defaulted = [], [], []
    for name, v in crit.items():
        blob = (name + " " + str(v.get("desc") or "") + " "
                + str(v.get("scope") or "")).lower()
        if any(a in blob for a in DOMAIN_ANCHORS):
            domain.append(name)
            continue
        # **默认严格**（HC 白名单→黑名单的同一条教训，R154）：
        # 原实现用 META_TARGETS 词表判元层，而 23 条判据的 desc 是纯中文
        # （"E/ρ 轴声明在场""语义无漂移""JR 三问覆盖"），一个英文锚点都不命中
        # ⇒ 掉进"待分"，等于判据对它们不判（射程外一律通过 = R102 老毛病）。
        # 改为：**除域锚点命中，一律归元层**，并单独报出"按默认归类"的条数
        # （排除/默认必须报数，R154 N-94）。
        meta.append(name)
        if not any(t in blob for t in META_TARGETS):
            defaulted.append(name)
    n = len(meta) + len(domain)
    ratio = (len(meta) / n) if n else 0.0
    rows.append({"item": "DG", "level": "体检位",
                 "doc": "通过" if (ratio <= META_RATIO_WARN and domain) else "有提示",
                 "guard": "WARN（元层 >70% / 零域层判据）",
                 "note": "域层 %d / 元层 %d（元层占比 %.0f%%；按默认归元层 %d 条）"
                         % (len(domain), len(meta), ratio * 100, len(defaulted))})
    if ratio > META_RATIO_WARN:
        warnings.append("层配比 DG：元层判据占比 %.0f%% > %.0f%% —— 判据系统向内坍缩"
                        "（持续自检而不判工程产物；元层缺陷比域层缺陷更易被自己发现，"
                        "这是激励结构而非疏忽）"
                        % (ratio * 100, META_RATIO_WARN * 100))
    if not domain:
        warnings.append("层配比 DG：**零条**域层判据——G1–G6 过程产物门禁（契约一致性/迁移/"
                        "追踪矩阵/构建签名）在 SKILL 有声明、无执行器；声明-执行器配对缺口")
    return errors, warnings, rows


# ------------------------------------------------- RF 跨项目引用回执
def check_cross_project_reflow(root):
    """RF：外源认知必须有来源可观测的回执（R210 非实例修复）。

    与 LC 同族：收进来 ≠ 回得去。目标侧只有 `origin: external:*` 而来源侧
    不知道被谁复用，等于一次性复制，不是可审计的共享。只读体检，不写盘。
    """
    errors, warnings, rows = [], [], []
    try:
        import reflow as _rf
        a = _rf.audit()
    except Exception as exc:
        errors.append("跨项目回执 RF 不可执行（%s）：外源引用闭环失效" % exc)
        rows.append({"item": "RF", "level": "体检位", "doc": "不可执行",
                     "guard": "fail-closed", "note": str(exc)[:120]})
        return errors, warnings, rows
    rows.append({"item": "RF", "level": "体检位",
                 "doc": "通过" if a["ok"] else "有缺口",
                 "guard": "WARN（外源引用无双向回执）；不判红（存量为挂账）",
                 "note": "外源 %d；目标侧缺 %d；来源侧未回流 %d；孤儿 %d" % (
                     a["external_total"], len(a["missing_target"]),
                     len(a["missing_source"]), len(a["stale_target"]))})
    if a["missing_target"]:
        warnings.append("跨项目回执 RF：目标侧缺 %d 条（例 %s）——"
                        "收进来了但没生成回执；跑 scripts/reflow.py --apply" %
                        (len(a["missing_target"]), ", ".join(a["missing_target"][:5])))
    if a["missing_source"]:
        warnings.append("跨项目回执 RF：来源侧未回流 %d 条（例 %s）——"
                        "来源不可观测时，共享退化为一次性复制；"
                        "peer 可用则 --apply 回写，不可用则保留 absent 待来源上线" %
                        (len(a["missing_source"]), ", ".join(a["missing_source"][:5])))
    if a["stale_target"]:
        warnings.append("跨项目回执 RF：孤儿回执 %d（例 %s）——"
                        "队列已无对应外源条目，回执须随队列收敛，不得留作假证据" %
                        (len(a["stale_target"]), ", ".join(map(str, a["stale_target"][:5]))))
    return errors, warnings, rows


# ---------------------------------------------------------------- 汇总
def check(root):
    e1, w1, r1 = check_landing_consume(root)
    e2, w2, r2 = check_operators(root)
    e3, w3, r3 = check_domain_meta_ratio(root)
    e4, w4, r4 = check_cross_project_reflow(root)
    return e1 + e2 + e3 + e4, w1 + w2 + w3 + w4, r1 + r2 + r3 + r4


def main():
    root = ROOT
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        root = sys.argv[1]
    errors, warnings, rows = check(root)
    for r in rows:
        print("  %-4s %s" % (r["item"], r["doc"]))
    for w in warnings:
        print("  WARN " + w)
    for e in errors:
        print("  FAIL " + e)
    print("结果：%d FAIL / %d WARN" % (len(errors), len(warnings)))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
