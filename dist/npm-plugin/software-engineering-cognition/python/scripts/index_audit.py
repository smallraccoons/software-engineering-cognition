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
    # R48：`rule:R-RULE-*` 指向的是「认知律」（archive/.rules.json 的 rules 列表），
    # 不在 criteria-index 的判据里。旧实现只查 crit_blob → 判「判据声明与代码均无此名」
    # → 这些实为「已落位到认知律」的机制位被错报成无着落（实测 23 条全为 R-RULE-*）。
    # 故另建 rules_blob（律 id 集合），rule: 名先在 crit_blob 命中、再在 rules_blob 命中。
    rules_blob = ""
    try:
        p_rules = str(paths.eng("archive", ".rules.json"))
        if os.path.exists(p_rules):
            rules_blob = io.open(p_rules, encoding="utf-8").read()
    except (OSError, ValueError):
        rules_blob = ""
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
            hit_rule = [r for r in rule if r and r not in crit_blob and ('"%s"' % r) in rules_blob]
            if hit or gatex or hit_rule:
                mech_judged.append((e["id"], (hit or gatex or hit_rule)[0]))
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
    # R274 算子元机制补缺：used⊆declared 是单向——declared 内部与索引 relations/objects
    # 枚举的双源漂移看不见（实测 operators.relation 6 项缺 ORDER、operators.object 5 项缺
    # FACT/SIGNOFF/ARTIFACT，而 relations 7 项 / objects 8 项）。算子声明是**判据语义的
    # 本体表**，它与 relations 枚举是同一物理量的两处声明（双源必漂）→ 双向对账：
    #  - operators.relation 应为 relations 的超集（缺→该关系无算子语义，声明白挂）
    #  - operators.object 应为 objects 的超集
    # 仅 WARN（声明滞后是欠账，不是使用违规；ORDER 等 dormant 由 criteria_admission 管）。
    rels = set(str(x) for x in (idx.get("relations") or []))
    objs = set(str(x) for x in (idx.get("objects") or []))
    op_rels = set((ops.get("relation") or {}).keys()) if isinstance(ops.get("relation"), dict) else set()
    op_objs = set((ops.get("object") or {}).keys()) if isinstance(ops.get("object"), dict) else set()
    rel_missing = sorted(rels - op_rels)
    obj_missing = sorted(objs - op_objs)
    if rel_missing:
        warnings.append("算子载体 OP：operators.relation 缺 %s（relations 枚举有而算子表无——"
                        "算子声明与关系枚举双源漂移，该关系没有算子语义）"
                        % "、".join(rel_missing))
    if obj_missing:
        warnings.append("算子载体 OP：operators.object 缺 %s（objects 枚举有而算子表无——"
                        "该对象类没有算子语义）" % "、".join(obj_missing))
    rows.append({"item": "OP", "level": "体检位",
                 "doc": "通过" if not missing else "未通过",
                 "guard": "ERROR（使用未声明的算子）；WARN（operators 与 relations/objects 双源漂移）",
                 "note": "算子声明 %d 项 ⊇ 实际使用 %d 项；缺 %d 项；双源漂移 关系 %d / 对象 %d"
                         % (len(declared), len(used_rel), len(missing),
                            len(rel_missing), len(obj_missing))})
    return errors, warnings, rows


# ---------------------------------------------------------------- DG 层配比
def domain_ratio(idx, closure_items):
    """DG 纯计数核：返回 (meta, domain_idx, closure_n, ratio, defaulted)。

    抽成纯函数以便 selftest 直接喂合成数据判判别力，不依赖文件系统。
    `closure_items=None` 表示第二载体读不到（与空列表 [] 区分：前者是缺陷）。
    """
    crit = (idx or {}).get("criteria") or {}
    meta, domain, defaulted = [], [], []
    for name, v in crit.items():
        blob = (name + " " + str(v.get("desc") or "") + " "
                + str(v.get("scope") or "")).lower()
        if any(a in blob for a in DOMAIN_ANCHORS):
            domain.append(name)
            continue
        meta.append(name)
        if not any(t in blob for t in META_TARGETS):
            defaulted.append(name)
    closure_n = len(closure_items) if closure_items is not None else 0
    n = len(meta) + len(domain) + closure_n
    ratio = (len(meta) / n) if n else 0.0
    return len(meta), len(domain), closure_n, ratio, len(defaulted)


def selftest_dg():
    """DG 判别力自检：有域载体判通过 / 缺载体判红 / 坍缩判红。"""
    fails = []
    def rep(cond, msg):
        if not cond:
            fails.append(msg)
    # 合成：10 条元层 + 8 条 closure 域层 → 通过（55% 元层）
    # 同样避 AD-1：用语义词而非序号拼 id。
    idx = {"criteria": {"check_" + w: {"desc": "自检元层判据"} for w in
                        ["gate", "scope", "traj", "spaces", "ledger", "self",
                         "meta", "operators", "universe", "specimens"]}}
    # 语义化 id：不用 enumerate/序号派生（AD-1 序号当身份＝按字面形式寻址）。
    dom = [(dom_name, "D-" + word, "MACHINE")
           for dom_name, word in zip(
               ["delivery"] * 8,
               ["order", "contract", "migration", "schema", "trace", "signoff", "build", "coverage"])]
    _m, _di, cn, ratio, _df = domain_ratio(idx, dom)
    rep(cn == 8 and ratio <= META_RATIO_WARN and (len(dom) + 0) > 0,
        "有 8 条域载体须判非坍缩，实得 closure=%d ratio=%.2f" % (cn, ratio))
    # 无域载体：closure=None 且索引无域锚点 → ratio=1.0 判红（缺载体）
    _m, _di, cn, ratio, _df = domain_ratio(idx, None)
    rep(cn == 0 and ratio > META_RATIO_WARN,
        "缺域载体须判坍缩，实得 closure=%d ratio=%.2f" % (cn, ratio))
    # 索引内有域锚点判据 → 计入 domain
    idx2 = {"criteria": {"check_contract_x": {"desc": "契约一致性"},
                         "check_self": {"desc": "自审"}}}
    _m, di, cn, ratio, _df = domain_ratio(idx2, [])
    rep(di == 1 and _m == 1 and abs(ratio - 0.5) < 1e-9,
        "索引域锚点须计入 domain，实得 domain=%d meta=%d ratio=%.2f" % (di, _m, ratio))
    return fails


def _closure_domain_items(root):
    """R250：域层判据的第二载体＝closure-domains 四域规格。

    WD-42 原判「元层占比 96%＝向内坍缩」建立在**只读 criteria-index** 上；
    但真正的域层判据（判工程产物交付闭包）在 archive/.closure-domains.json：
    delivery 12 / prd 28 / bid 13 / topology 11，每条 MACHINE 项带正负 probe、
    由 closure_gate.py 执行并经 cognition_gate.check_closure_domains 消费。
    判据读错载体（R245 同族）会把「域层判据在另一处」误判成「没有域层判据」。
    返回 [(域, id, level)]，载体缺失/损坏返回 [] 并由 note 显式报数。
    """
    p = str(paths.eng("archive", ".closure-domains.json"))
    if not os.path.exists(p):
        return None
    try:
        d = json.load(io.open(p, encoding="utf-8"))
    except (ValueError, OSError):
        return None
    out = []
    for dom, v in (d.get("domains") or {}).items():
        for it in (v.get("items") or []):
            out.append((dom, it.get("id"), it.get("level")))
    return out


def check_domain_meta_ratio(root):
    """域层（判工程产物）/ 元层（判插件自身）判据配比；全为元层即向内坍缩。

    R250 修复（WD-42）：域层判据有两个真载体——criteria-index 的域锚点项 +
    closure-domains 四域项。旧实现只读前者得出 96%（向内坍缩），是判据读错位置。
    两载体合并计数后，配比反映真实的域/元结构。
    """
    errors, warnings, rows = [], [], []
    idx = _load(root)
    if idx is None:
        rows.append({"item": "DG", "level": "体检位", "doc": "不可执行",
                     "guard": "索引缺失", "note": ""})
        return errors, warnings, rows
    # 第二载体：closure-domains 的域判据（真正判工程产物的判据集）
    closure = _closure_domain_items(root)
    if closure is None:
        warnings.append("层配比 DG：closure-domains 载体缺失/不可解析——域层判据"
                        "第二载体读不到，配比只反映 criteria-index（读数不完整）")
    n_meta, n_idx_domain, closure_n, ratio, defaulted = domain_ratio(idx, closure)
    n_domain = n_idx_domain + closure_n
    rows.append({"item": "DG", "level": "体检位",
                 "doc": "通过" if (ratio <= META_RATIO_WARN and n_domain) else "有提示",
                 "guard": "WARN（元层 >70% / 零域层判据）",
                 "note": "域层 %d（索引 %d + closure-domains %d）/ 元层 %d"
                         "（元层占比 %.0f%%；按默认归元层 %d 条）"
                         % (n_domain, n_idx_domain, closure_n, n_meta,
                            ratio * 100, defaulted)})
    if ratio > META_RATIO_WARN:
        warnings.append("层配比 DG：元层判据占比 %.0f%% > %.0f%% —— 判据系统向内坍缩"
                        "（持续自检而不判工程产物；元层缺陷比域层缺陷更易被自己发现，"
                        "这是激励结构而非疏忽）"
                        % (ratio * 100, META_RATIO_WARN * 100))
    if not n_domain:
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


# ------------------------------------------------- SV 实例满足关系（WD-38）
def check_satisfaction_relation(root):
    """S：实例 × 判据 → sat/unsat/undetermined；三态须可实跑，不得只声明。"""
    errors, warnings, rows = [], [], []
    try:
        import criteria_sv as _sv
        d = _sv.check(root, emit=False)
    except Exception as exc:  # noqa: BLE001  fail-closed：体检不可执行不得算通过
        errors.append("满足关系 SV 判据不可执行（%s）：只归一返回型不等于定义了满足关系" % exc)
        rows.append({"item": "SV", "level": "体检位", "doc": "未通过",
                     "guard": "ERROR（满足关系不可执行）", "note": str(exc)[:160]})
        return errors, warnings, rows
    live = d.get("satisfaction_live") or {}
    ok = bool(d.get("satisfaction_ok"))
    if not ok:
        errors.append("满足关系 SV：三态自检或逐条实跑未成立（%s）——"
                      "空 errors 与「判据未跑」不得合并为 sat" % live)
    rows.append({"item": "SV", "level": "体检位",
                 "doc": "通过" if ok else "未通过",
                 "guard": "ERROR（sat/unsat/undetermined 未逐条实跑）",
                 "note": "样本 %s｜登记 %s，sat %s / unsat %s"
                         % (len(d.get("satisfaction_samples") or []),
                            live.get("registered"), live.get("sat"), live.get("unsat"))})
    return errors, warnings, rows


# ---------------------------------------------------------------- 汇总
def check(root):
    e1, w1, r1 = check_landing_consume(root)
    e2, w2, r2 = check_operators(root)
    e3, w3, r3 = check_domain_meta_ratio(root)
    e4, w4, r4 = check_cross_project_reflow(root)
    e5, w5, r5 = check_satisfaction_relation(root)
    return (e1 + e2 + e3 + e4 + e5, w1 + w2 + w3 + w4 + w5,
            r1 + r2 + r3 + r4 + r5)


def main():
    if "--selftest" in sys.argv:
        fails = selftest_dg()
        print("DG 判别力自检：%s%s" % (
            "PASS" if not fails else "FAIL %d 项" % len(fails),
            ("｜" + "；".join(fails)) if fails else ""))
        sys.exit(1 if fails else 0)
    root = ROOT
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args:
        root = args[0]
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
