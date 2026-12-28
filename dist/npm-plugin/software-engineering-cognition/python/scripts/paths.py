#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路径作用域唯一权威（R161）。

## 为什么需要这个文件

R161 实测：把引擎复制到空目录、`--root` 指向一个只有 `src/app.py` 的项目，
`cognition_gate.py` 直接 `UnboundLocalError: skill` 崩溃——因为它去目标项目里找
`SKILL.md`，而 SKILL.md 是**引擎自带的资产**。

根因不是"某处路径写错"，是**目录分区错了**：`references/` 同时装着
- `45-…md` 这类可发布的认知知识（引擎资产，缺了判据实现不成立）
- `harvest-queue.json` 这类本项目的采集队列（状态，缺了只是少历史）

一个目录承载两种作用域，则任何 `root / "references"` 的写法必然对一半错一半。
逐处打补丁修不掉——必须先把分区显式化。

## 三作用域（判据是「缺了它会怎样」，不是「文件在哪」）

| 作用域 | 缺了会怎样 | 可写 | 换项目 |
|---|---|---|---|
| ENGINE | 判据实现本身不成立（代码/知识目录） | 否 | 不变 |
| STATE  | 只是少认知史，引擎仍能在别处跑 | 是 | 跟着项目走 |
| TARGET | 判据的作用对象；缺了判据无输入 | 否 | 就是项目本身 |

自用形态下三者重合（root="." 且引擎在项目内），行为与 R160 完全一致；
发布形态下 ENGINE 只读、STATE/TARGET 由 `--state`/`--target` 指定。

## 用法

    import paths
    paths.configure(root)                    # 单根（兼容旧调用，STATE=TARGET=root）
    paths.configure(target=..., state=...)   # 分离形态
    p = paths.get("references/harvest-queue.json")   # 按 manifest 归类
    paths.eng("SKILL.md")                     # 强制引擎
    paths.st("archive/.rules.json")           # 强制状态

**禁止**再写 `Path(root) / "archive/..."` 字面量：绕过本文件 = 作用域未定 =
发布后必然在陌生项目上崩（`check_scope_split` 机检此违规）。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

# 引擎根：本文件在 <engine>/scripts/paths.py，故父目录的父目录
ENGINE_ROOT = Path(__file__).resolve().parent.parent

# R164：archive/ 下的**引擎资产**清单——本常量是唯一声明源，pack.ENGINE_FILES 由它派生。
# 为什么必须有这份清单：`archive/` 这个目录名会让人当成"归档＝状态"，于是
# scope_of 与 pack 对同一批文件给出相反答案（诊断说 state、分发包说 engine）。
# 归属判据只有一问「把它换成空，插件还能不能被理解？」——判据索引换成空，
# 判据体系即失去定义 ⇒ engine。目录名不是归属证据（AD-1：名字当身份）。
ENGINE_ARCHIVE_ASSETS = (
    ".criteria-index.json", ".rules.json", ".stores.json", ".gate-spec.json",
    ".family-cell-map.json", ".landing-map.json", ".mechanism-map.json",
    ".mechanism-cases.json", ".specimens.json", ".cell-candidates.json",
    ".state-template.json",
    # R238：欠账处置册。它决定「哪条告警属观测、哪条已挂账、挂到哪天」——
    # 是规则不是数据，与 .gate-spec.json 同级。放进 archive/governance/ 会被
    # 打包排除（那是台账真值），新宿主上欠账期限律就成了空转。按本清单自述的
    # 判据「被判据读取且不含项目数据的，一律属引擎」，此处登记才自洽。
    ".warn-disposition.json",
    # R174：族→律换算表是**规则**不是数据——它决定「这条判据守哪条律」如何推导，
    # 与判据登记（.criteria-index.json）同级。R173 建了表却没登记在此，
    # 结果包内没有它：新用户跑门禁 MT6 报 absent，纵轴在新宿主上等于不存在。
    # 这是「新增引擎资产忘了登记清单」的第二次（前一次：.family-method-map 的
    # 读取器已写、资产未入册），故改为按角色判定：凡被判据读取且不含项目数据的，
    # 一律属引擎。
    ".family-method-map.json",
    # R290：规模红线 XFAIL 白名单。被判据读取且不含项目数据（是规则不是数据）→
    # 按本清单判据「被判据读取且不含项目数据，一律属引擎」归引擎；缺了它新宿主上
    # check_scale_redline 会报「超硬线无白名单」（隔离副本实测）。
    ".scale-waivers.json",
    # R372：阈值逐项证据/到期限 waiver 册是规则输入，随包分发；与本册同判据「被判据读取且不含项目数据」。
    ".threshold-basis-evidence.json",
    # R475：模式护照（carrier-manifest.json）被 skeleton_reconciliation.check_pattern_consume /
    # carrier_kernel / carrier_lifecycle / abstraction_lattice 读取，内容为 patterns/consumer
    # 声明（规则，不含项目数据）⇒ 按本清单判据属引擎。R465 把它落在 archive/governance/ 却
    # 未登记，被 pack 的「archive/governance 属 state」规则整体排除 ⇒ PKA K1 隔离副本实测
    # 「模式护照不可解析：archive/governance/carrier-manifest.json」判红（新增引擎资产忘了
    # 登记清单第 N 次，R229/R239/R247 同族）。登记唯一声明源，pack.ENGINE_FILES 自动派生。
    "governance/carrier-manifest.json",
    # R179：治理裁定表。缺了它，判据仍能跑，但「为什么这样定 / 什么时候该推翻」
    # 没有载体——换人接手时只能重裁。故属引擎（同 .gate-spec.json 的归属判据：
    # 换成空，裁定史即归零）。
    ".rulings.json",
    # R184：四域交付替代的规格。缺了它参数化引擎没有全集，四个源插件的
    # 执行侧又退回"人记得加载"——换成空就失去替代能力，故属 engine。
    ".closure-domains.json",
    # R189：底座契约 E1–E5。缺了它，"什么算认知插件"只剩隐性继承——
    # 8 月两个轻量 skill 里的契约在换宿主/换插件时丢失，现插件有判定引擎却
    # 无显式地基。换成空则"认知插件是什么"无从回答，故属 engine。
    ".essence-contract.json",
    # R197：宿主能力边界声明。缺了它，新宿主上的 HCAP 体检位读不到 config 源，
    # 直接 FileNotFoundError（PKA 隔离副本实测抓到）；换成空则"装了 skill 目录
    # 是否自动生效"又退回靠 README 散文猜——与 .essence-contract 同类，属 engine。
    ".host-capability.json",
    # R210：跨项目引用回执。缺了它，外源认知只有「收进来」没有「回得去」，
    # 多项目共享退化为一次性复制（与 LC 同族：载体在场、消费边缺失）。
    ".cross-project-receipts.json",
    # R239：轮号碰撞豁免登记簿。collision_scan.load_waivers 读它，且它同时是
    # SIG-001 的消费产物。R239 建了文件**却没登记本清单**——包内缺它之后，
    # 新宿主上 collision_scan 只能报"碰撞"不能报"已豁免"，而册子里 WD-26 的
    # 可核证据也随包消失（PKA K1 实测抓到：证据路径不存在）。
    # 「新增引擎资产忘了登记清单」这是第三次，故此处按同一判据登记：
    # 被判据读取且不含项目数据 → 属引擎。
    ".round-collisions-waived.json",
    # R43：养律的权威律清单与结构化认知签名。缺了它们，PKA 隔离副本上
    # law_cultivation / semantic_alignment 的源对账即 FileNotFoundError，
    # 养律在新宿主上退化成"判据在场但律源不可核"（同 R239/R247 三次前科）。
    ".law-cultivation-map.json",
    ".law-semantic-map.json",
    # R44：坐标口径权威源（域信号/角色消歧/关系同义/算子线索/粒度规则）。
    # semantic_alignment 在归一化前必读；缺了它，PKA 隔离副本会把 R44 救回的
    # 4 条强证据重新判成 abstain（机制在、坐标不在＝在场依赖复发）。
    ".coordinate-authority.json",
    # R45：律的可判否三问权威源（结构通道 struct_align 唯一判据源）。
    # 缺了它，换域投影在新宿主整体 fail-closed（返回 falsifier_unavailable），
    # 所有外域认知退回 abstain。
    ".law-falsifier-map.json",
    # R44：候选律预留与批量复核在 PKA 隔离副本也必须可读；否则坐标源
    # 因「处置账不在包里」fail-closed 成整批缺口（R43 三次前科同型）。
    "governance/cognitive-alignment-disposition-R44.json",
    "governance/candidate-law-r301-R44.json",
    "governance/cultivation-bulk-review-R44.json",
    "governance/cultivation-bulk-review-R43.json",
    # R45：132 条剩余 pending 的逐条处置账（含律归并与 craft 层词账）。
    "governance/cognitive-alignment-disposition-R45.json",
    # R247（JR-152「scope_of 与载荷 9 处口径冲突」收口，实测收敛至 2 处）：
    # .method-index.json 被 cognition_topology 当方法→判据拓扑输入读取，
    # 换成空则 MT/拓扑纵轴失效；与 .criteria-index.json 同级，属引擎。
    # 此前只在 pack 载荷里、未登记本清单，scope_of 按「archive→state」目录规则
    # 判成 state，与 pack 给出相反答案（M-05 双答案，同 R239 三次前科）。
    ".method-index.json",
    # R248：cold 不是整体 state，也不是整体 engine——按「暖层是否真指向它」分。
    # 实测：references/*.md 有 17 条冷存指针指向下面 16 份知识正文；发布包把整个
    # archive/cold 排除后，fresh 安装里这 17 条指针全悬空（P_resolvable 无判据、
    # reduce_audit 报「知识移走了但拿不回来」）。这些文件是 E1 渐进披露的**下半截**：
    # 暖层只留摘要，正文在冷层；正文不在包里，披露链就断了。换空则 45/57 号知识卷
    # 成为只指不达的目录。判据不变：被暖层指针消费且不含项目私有数据 ⇒ engine。
    # 其余 cold（R158/R159 旧全文、game-cognition、cold/references 历史副本、
    # 月度轮转块）仍属 state，不随包走——不是漏打，是它们本来就不是知识载体。
    "cold/36-R156-容量自动处置-三量纲常驻控制器.md",
    "cold/45-R151-R151-实测回填-完备性四问与-μ.md",
    "cold/45-R151-三空间-四元组-完备性的完整形态.md",
    "cold/45-R151-缺陷同型-闭环完备性-完备性的合法声.md",
    "cold/45-R152-载体律与-该不该建-的判定.md",
    "cold/45-R153-射程自检-ν-形式化与收敛层.md",
    "cold/45-R154-实例与机制的边界-轨迹与宿主耦合.md",
    "cold/45-R155-决策参照物-向内坍缩-算子载体.md",
    "cold/45-R156-CAP-SUB-减法档与跨域检索.md",
    "cold/45-R158-触发边-五张脸一张母题.md",
    "cold/45-R159-裁定写进了没有入口的表.md",
    "cold/57-R178-七之二-读数不得进入判据的键.md",
    "cold/57-R178-三态分离-None-不是-没有出口.md",
    "cold/57-R178-恒真判据-存量不得进退出码.md",
    "cold/57-R179-缺的不是数据-是连接.md",
    "cold/57-R179-裁定没有载体-就会每轮重问.md",
)

# R380 元机制：冷存随包清单不得是手写第二真相。凡 references 暖层指针实际指向的 archive/cold/*.md
# 都是 E1 渐进披露下半截，必须随包（R248 判据：被暖层指针消费且非私有）。此前手写枚举在轮转新生成
# cold 块时断链（PKA K5 冷存知识断链）——改为从真实指针派生：扫描 references 全部 `archive/cold/<name>.md`
# 引用并追加到 ENGINE_ARCHIVE_ASSETS。私有 game-cognition 等不被暖层引用，故不会被动随包。
def _warm_cold_assets():
    try:
        refs = ENGINE_ROOT / "references"
        names = set()
        for p in refs.glob("*.md"):
            try:
                t = p.read_text(encoding="utf-8")
            except OSError:
                continue
            # R492: char class adds U+00B7 (middle dot) so whole-volume cold names with a dot are no longer truncated at the dot; they ship with the package (PKA K5 replica-verified).

            for m in re.finditer(r"archive/cold/([0-9A-Za-z\-_.\u00b7\u4e00-\u9fff]+\.md)", t):
                if (ENGINE_ROOT / "archive" / "cold" / m.group(1)).is_file():
                    names.add(m.group(1))
        return tuple("cold/" + n for n in sorted(names))
    except Exception:  # noqa: BLE001 —— 派生失败不静默：保留手写清单（fail-closed 由 K5 兜底报红）
        return ()

_warm_cold = _warm_cold_assets()
ENGINE_ARCHIVE_ASSETS = tuple(dict.fromkeys(tuple(ENGINE_ARCHIVE_ASSETS) + _warm_cold))
ENGINE_ARCHIVE = frozenset("archive/" + n for n in ENGINE_ARCHIVE_ASSETS)

# R240：**零散 engine 文件**的唯一名单（不在 archive/ 下、也不属于整目录规则）。
# 判据与上一常量相同：换成空，插件还能不能被理解或接入？
#   README.md                        人读的用法与典型案例（换来的人不会用）
#   inbox/README.md                  B 唯一可读的投递契约（缺了等于没有门牌）
#   references/legacy-coverage-cases.json  旧判据覆盖用例＝**定义**不是运行结果
# 为什么要在 paths 里声明：`references/*.json → state` 是按目录的批量规则，
# 这三个是个例；若只在 pack 里列，scope_of 会给相反答案（M-05 双答案），
# R239 已在 archive/ 上踩过一次（engine_asset 死声明），此处按同一判据收口。
ENGINE_EXTRA = (
    "README.md",
    "inbox/README.md",
    "references/legacy-coverage-cases.json",
    # R240：寻址律的挂账表是**判据输入**，不是本项目队列。不随包时，对端只要
    # 装了同辈 bid-tech-proposal（两插件本就配套），就会复现作者仓已挂账的 2 条红：
    # 实测 fresh 安装 168 文件 + bootstrap 后门禁 1 ERR（basis.py:302 等）——
    # 判据在跑，但它读不到自己需要的输入。同 R239「证据要在交付物内可核」。
    "references/addr-waivers.json",
)

_TARGET = Path(".")
_STATE = None  # None = 与 target 同根（自用/兼容形态）


def configure(root=None, *, target=None, state=None):
    """设定作用域。root= 给旧式单根调用（STATE=TARGET=root）。"""
    global _TARGET, _STATE
    if root is not None:
        _TARGET = Path(root)
        _STATE = None
        return
    if target is not None:
        _TARGET = Path(target)
    if state is not None:
        _STATE = Path(state)


def target() -> Path:
    return _TARGET


def state() -> Path:
    return _STATE if _STATE is not None else _TARGET


def eng(*parts) -> Path:
    return ENGINE_ROOT.joinpath(*parts)


def st(*parts) -> Path:
    return state().joinpath(*parts)


def tgt(*parts) -> Path:
    return _TARGET.joinpath(*parts)


# ── 归属 manifest：按「缺了它会怎样」判，不按文件名枚举 ──────────────────
# 判据必须对**新文件自动生效**（分母含新源），故不用文件名白名单。
#
# references/ 是混装目录（R161 实测），三种东西同居：
#   · 知识文本（45/46 号文档、28/29、cases、contradictions）→ engine
#   · 台账指针（audit-log / growth-ledger / joint-reviews）→ state（ledger_paths
#     已把真值外置到 archive/governance/，暖层只剩一行指针）
#   · 采集队列（harvest-queue.json / 候选队列）→ state（本项目流水）
# 区分手段是**有无 state 真值源**，不是扩展名：
#   台账指针必然在 archive/governance/ 有同名真值；知识文本没有。
# 这是对「是否 append-only 记录」的**可判定代理**，不是等价判据——
# 如实标注：新增一本台账若未先建 governance 真值，会被误判为 engine。
# R246：台账**类成员名单**的唯一声明。此前本文件只列 3 项（L/A/JR），
# ledger_paths 另列 5 项（多 contradictions/cases），pack.manifest 用的是后者。
# 于是同一份 `references/cases.md`：分发包说「不是载荷」，归属判定说「是引擎资产」，
# `clean_state` 于是永不清理它。台账是一个**类**，不是三个名字；名单只允许一份。
LEDGER_NAMES = ("audit-log.md", "growth-ledger.md", "joint-reviews.md",
                "contradictions.md", "cases.md")


def _is_ledger_pointer(rel: str) -> bool:
    """references/<ledger>.md 是指向 archive/governance 的指针——**按类判定**。

    R246：旧实现还要求「状态根下确实存在 governance 副本」。这让归属判定依赖
    运行位置（在安装点判成 engine、在源仓判成 state），而归属必须对**同一路径**
    给出同一答案。台账名在册即是 state；副本在不在是另一个量（由 G3/回执判）。
    """
    p = Path(rel)
    return p.parent == Path("references") and p.name in LEDGER_NAMES


def scope_of(rel: str) -> str:
    """返回 'engine' | 'state' | 'target'。

    规则序（先判不可缺者）：
      1. SKILL.md                          → engine（缺了引擎无入口）
      1.5 ENGINE_ARCHIVE（archive/ 下引擎资产）→ engine（判据索引等：换成空体系即崩）
      2. 其余 archive/**、state.json         → state
      3. references/**/*.json(l)            → state（队列是流水不是知识）
      4. references/signoffs/**             → state（签收记录，本项目所有）
      5. references/<ledger>.md 台账指针   → state（R246：按类判定，不看副本是否存在）
      6. references/**.md                   → engine（认知知识）
      7. 其余                               → target（被审计代码）
    """
    rel = str(rel).replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if rel == "SKILL.md":
        return "engine"
    if rel in ENGINE_EXTRA:      # R240：零散引擎文件的个例（见常量注释）
        return "engine"
    p = Path(rel)
    # R164：archive/ 里的**引擎资产**先于"archive→state"的目录规则判定。
    if rel in ENGINE_ARCHIVE:
        return "engine"
    if p.parts and p.parts[0] == "archive":
        return "state"
    if rel == "state.json" or rel == ".workbuddy/memory" or \
            rel.startswith(".workbuddy/memory/"):
        return "state"
    if rel.startswith("scripts/.budget-ledger.jsonl"):
        return "state"
    if p.parts[:1] == ("scripts",):
        return "engine"          # 引擎代码本身：缺了判据实现不成立
    if p.parts[:1] == ("references",):
        if p.suffix in (".json", ".jsonl"):
            return "state"
        if len(p.parts) > 2 and p.parts[1] == "signoffs":
            return "state"
        if p.suffix == ".md" and _is_ledger_pointer(rel):
            return "state"
        if p.suffix == ".md":
            return "engine"
    return "target"


def get(rel: str) -> Path:
    """按 manifest 归类后解析。这是**唯一**推荐的取路径方式。"""
    s = scope_of(rel)
    if s == "engine":
        return eng(rel)
    if s == "state":
        return st(rel)
    return tgt(rel)


def exists(rel: str) -> bool:
    return get(rel).exists()


def read_text(rel: str, default=None, encoding="utf-8"):
    p = get(rel)
    try:
        return p.read_text(encoding=encoding)
    except OSError:
        return default


def load_json(rel: str, default=None):
    import json
    t = read_text(rel)
    if t is None:
        return default
    try:
        return json.loads(t)
    except ValueError:
        return default


# ── 状态根解析（R245）──────────────────────────────────────────────
# 引擎/状态分离（R243）后「我被装在哪」不再是「状态在哪」：安装点是载荷副本，
# 台账/裁定收据/采集队列都在源仓。故状态根必须由**回执声明的源**解析，
# 而不是每个消费者各自假定「__file__ 的父目录即状态根」。
#
# 判据（与 bootstrap 同一口径）：状态就位 ≠ archive/ 目录存在，而是
#   `.cognition-init.json` 存在，或 archive/governance/ 下有台账真值。
# 只有归档表（判据索引等）而没有台账，是"分发包"，不是"状态史"。
INIT_MARK = ".cognition-init.json"


def gov_books(root) -> dict:
    """治理台账真值在位情况。台账集合取 ledger_paths.LEDGERS（唯一声明源）。"""
    from ledger_paths import LEDGERS
    gov = Path(root) / "archive" / "governance"
    return {b: (gov / b).exists() for b in LEDGERS}


def has_state(root) -> bool:
    """状态是否就位：初始化标记或台账真值，任一成立即可。"""
    root = Path(root)
    return (root / INIT_MARK).exists() or any(gov_books(root).values())


def state_root(plugin=None):
    """返回 (状态根, 依据)；依据 ∈ self / receipt / declared-unreachable。

    - self：无回执（开发/自用形态），插件目录即状态根；
    - receipt：回执 `source_root` 可达且确有状态，状态在源仓；
    - declared-unreachable：回执声明了源但源不可达/无状态（分发包换机），
      回落到插件目录，由调用方按 has_state 判「不可检」——
      **不得**把不可达读成「从未执行」。
    """
    plugin = Path(plugin) if plugin is not None else ENGINE_ROOT
    rec = plugin / ".install-receipt.json"
    if rec.is_file():
        try:
            d = json.loads(rec.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        sr = d.get("source_root")
        if sr:
            cand = Path(str(sr)).expanduser()
            if cand.is_dir() and has_state(cand):
                return cand, "receipt"
            return plugin, "declared-unreachable"
    return plugin, "self"


def _ref_sample():
    """references/*.md 的类别样本：按目录取，不写死文件名。

    R164 实测：这里原先写死 `references/45-判据归属三态与分发对账.md`，而该文在 R160
    已改成 46 号——诊断一直对着一个**不存在的路径**报作用域，且报告里看不出异常
    （scope_of() 对任何相对路径都给一个答案）。这正是 AD-1「序号当身份」的形态：
    编号会变、会被复用（冷存里还并存着另一个 45/46），名字不是身份。
    样本的目的是测「references 文档这一类的归属」，取该类任一份即可。
    """
    refs = sorted((ENGINE_ROOT / "references").glob("*.md")) if ENGINE_ROOT else []
    return (refs[0].relative_to(ENGINE_ROOT).as_posix() if refs
            else "references/(无文档)")


def report(root=None) -> dict:
    """自检：三根实况 + manifest 归属抽样。供门禁/诊断用。"""
    if root is not None:
        configure(root)
    return {
        "engine": str(ENGINE_ROOT),
        "state": str(state()),
        "target": str(target()),
        "separated": _STATE is not None and Path(_STATE) != _TARGET,
        "engine_is_readable": ENGINE_ROOT.is_dir(),
        "samples": {r: scope_of(r) for r in (
            "SKILL.md", _ref_sample(),
            "references/harvest-queue.json", "archive/.criteria-index.json",
            "state.json", "src/app.py")},
    }


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="路径作用域自检")
    ap.add_argument("--root", default=".")
    ap.add_argument("--state", default=os.environ.get("COGNITION_STATE"))
    a = ap.parse_args()
    configure(target=Path(a.root), state=Path(a.state) if a.state else None)
    print(json.dumps(report(), ensure_ascii=False, indent=1))
