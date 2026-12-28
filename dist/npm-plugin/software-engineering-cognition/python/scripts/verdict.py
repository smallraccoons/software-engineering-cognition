"""门禁裁定收据：把「跑一遍门禁」换成「读一次裁定 + 校一次源哈希」。

## 为什么要有这个模块

钩子需要的物理量不是「门禁跑过没有」，而是「**当前源码状态下**，门禁的裁定是什么」。
旧实现拿的是前者（spawn 子进程跑门禁，预算 6 s），而对象实测 11~128 s——
**预算与对象不同量纲** ⇒ 超时 ⇒ 恒 `SKIP`。`SKIP` 又在注入侧被当作
`status != "PASS"` 的退守缺口 ⇒ 每一轮都注入同一句「自检未执行」。
这是 R102 想消灭的「恒真条件携带零信息」换了个变量名重新出现（A0 信息差律第 7 例）。

修法不是放宽超时（宿主 UserPromptSubmit 看门狗 30 s，放宽＝两级判据互相穿透，
R33 已按此把预算压到 6 s，那条推导仍然成立），而是**换物理量**：

    收据 = {source_hash, status, exit_code, at, n_err, n_warn, n_matrix}
    probe() = 算当前 source_hash → 与收据比对：
        相等 → 收据的裁定（PASS / FAIL）
        不等 → STALE   （fail-closed：旧 PASS 不得沿用到新源）
        缺失 → MISSING （从未验证过）

算哈希的成本实测：2.4 MB / 143 文件，冷 315 ms、热 76 ms，**远低于 6 s 预算**；
且不再 spawn 子进程（那才是慢盘上最大的开销来源）。

## source_hash 的范围＝「认知源」

门禁读什么做判断，就拿什么入哈希。唯一的坑是**门禁自产**的文件：
若把收据自己、或运行期状态文件算进去，则「写完收据 → 哈希立刻变」，永远 STALE。
故 `SELF_OUTPUTS` 排除它们。

**这份排除清单不靠人记**：`write()` 写完收据立刻重算一次哈希，
若与刚写进去的不相等，就把差异文件报出来并返回 False——
调用方（gate）据此判红。清单漏登记会当场暴露，而不是稳定地谎报 STALE。

## 状态的四态语义（严格性排序）

    PASS  <  STALE  <  MISSING  <  FAIL     （左侧更宽松）

即：STALE 绝不被当作 PASS；MISSING 绝不被当作 PASS；损坏收据一律 MISSING。
这是本模块唯一的不可协商约束——判据可以慢、可以噪，不许把红读成绿。
"""

import hashlib
import io
import json
import os
import re
import time

RECEIPT_REL = os.path.join("archive", ".gate-verdict.json")

# 认知源：门禁据此判定。只收代码与认知文本，不收运行期状态。
SRC_SPECS = (
    ("scripts", (".py",)),
    ("references", (".md",)),
    (os.path.join("archive", "governance"), (".md",)),
    (os.path.join("archive", "cold"), (".md",)),
    # R210：取号注册表是 collision_scan「未取号写入」的输入；它变了而源哈希没变，
    # PORT 缓存就会把修好的轮次号继续判红（缓存键窄于对象＝缓存吃掉修复）。
    # 只收 allocations.jsonl，不收短期 .claim.json（那是存活期状态，不是认知源）。
    (os.path.join("archive", ".claims"), (".jsonl",)),
)
ARCHIVE_ROOT_EXTS = (".json",)
# R376 HIGH-3：认知账本（非派生产物）须入source_hash，否则缓存收据可能不重跑校验。
COGNITIVE_ARCHIVE_FILES = (".attention-ledger.jsonl",)

# 门禁自产（运行期状态 / 收据自身）：不入哈希。漏登记会被 write() 的反向自检抓出。
SELF_OUTPUTS = frozenset((
    ".gate-verdict.json",
    ".gate-status.json",
    ".pka-state.json",
    ".port-state.json",
    ".rotate-state.json",
    ".specimens-state.json",
    ".session-state.json",
    ".rollback-state.json",
    # R230：认知拓扑图由 8 个权威源每次 --build 重算，属派生产物而非认知源。
    # 漏登记会自指漂移——重建图改变 impl_hash，使 26 例回归状态无端失配。
    ".cognition-topology.json",
    # R285：本轮新增的派生件（由各脚本 --write 每次重算）——须排除出 impl_hash，
    # 否则重扫它们会让 specimens 永久失配（同 R230 的 `.cognition-topology.json` 教训）。
    ".self-health.json",
    # R403：生命周期/模式治理派生视图（每次 refresh 重写）——排除出 impl_hash，避免 specimens 与 execute-all 互相致 stale。
    ".ref-lifecycle.json",
    ".carrier-lifecycle.json",
    ".pattern-governance.json",
    ".ref-gc-plan.json",
    ".cognition-metabolism.json",
    ".cognition-metabolism-disposition.json",
    ".criterion-candidates.json",
    ".cognition-graph.json",
    ".meta-distill.json",
    ".meta-distill-state.json",
    ".meta-domain.json",
    ".dimension-map.json",
    ".family-split.json",
    ".growth-loop.json",
    ".attention-telemetry.json",
    ".executive-brief.json",
    ".ast-op-sem.json",
    ".threshold-basis.json",
    ".error-traverse.json",
    ".error-traverse-disposition.json",
    ".user-actions.json",
    ".family-cap-review.json",
    ".round-closure-class.json",
    ".dsh-status.json",
    ".cognition-ablation.json",
    ".joint-audit.json",
    # R352：三个由 execute-all 每轮重写的派生态（来时路/理论透镜/全史时间线）——漏登记
    # 使 impl_hash 每轮都变 → specimens 永久「过期」→ 每轮被迫全量重跑 26 样本（10 min）。
    # 与 R230/R285/R318/R319 同族：派生件不入判据实现射程。
    ".journey-review.json",
    # R360 第一性：.flywheel.json 是飞轮派生视图（每轮 --write 重算），不是判据实现。
    # 漏登记使它进入 impl_hash → 刷新飞轮就让 specimens「陈旧」→ 重跑 specimens 又
    # 让飞轮/指针视图陈旧，形成派生链互踩环。自产派生视图必须全部排除出判定输入。
    ".flywheel.json",
    ".theory-lens.json",
    ".history-timeline.json",
    # R318：主动闭环状态与执行收据是脚本每次重算的派生产物，排除出 impl_hash。
    ".active-cognition-loop.json",
    ".execution-receipts.json",
    # R319：抽象格是从 cognition_graph / mechanism-map / criteria-index / ACL 重算的派生件。
    ".abstraction-lattice.json",
    # R319 补充：量纲处置候选声明，由 dimension_reflow 从权威源重算。
    ".dimension-reflow.json",
    # R320：复发分析声明与 append-only 错误签名历史，由 recurrence_sop 从裁定载体重算。
    ".recurrence-sop.json",
    ".recurrence-history.json",
    # R321/R322：新认知传递声明与性能量纲读数，由各自脚本从权威源重算的派生件。
    ".cognitive-bootstrap.json",
    ".perf-dimension.json",
    # R361：cProfile 实测 receipt 是自产派生态（聚合读数），不参与 source_hash/impl_hash。
    ".cognition-gate-profile.json",
    # R362：infra 判据第二检索面派生视图（criteria-index 派生，不参与源哈希）。
    ".infra-index.json",
    # R366：L4 语义反馈图（growth-ledger 显式 borrowed_from 编号派生）。
    ".loop-feedback.json",
    # R366：多轮消融计划/结果是派生视图（action multiround_ablation_refresh 每轮重算），
    # 漏出 SELF_OUTPUTS 会被算进 impl_hash → 每轮刷新它即作废 specimens（R360/R366两次实测）。
    ".multiround-ablation.json",
    # R323/R324：吸收深度审计（派生）与决策收束册（状态，含 guard_scope 派生读数）。
    ".absorption-audit.json",
    ".decision-closure.json",
    ".deep-absorption.json",
    # R326：知行对账清单 + 横跨母题挖掘清单，均由各自脚本从权威源重算的派生件。
    ".say-do-alignment.json",
    ".crosscut-mining.json",
    ".operator-candidates.json",
    ".veto-log.jsonl",
    # R286：裁定台账（.rulings.json）是治理产物（每轮可新增裁定，同 growth-ledger）；
    # 若算进 impl_hash，加一条裁定就让 specimens 失效（本轮 RUL-021 实测）。排除出 impl。
    ".rulings.json",
    # R288：stores 里 role=derived 但不在 SELF_OUTPUTS 的 10 个（check_self_outputs 抓到）——
    # 在 impl_hash 里但属派生 → 重扫即失配；补登记排除。
    ".cell-candidates.json",
    ".write_points.json",
    ".method-index.json",
    ".method-baseline.json",
    ".family-gaps.json",
    ".motifs.json",
    ".neg-forms.json",
    ".cross-project-receipts.json",
    ".meta-survey.json",
    ".criteria-effectiveness.json",
    # R289：本轮新增 3 个 derived（check_self_outputs 会逼着必须登记）——
    ".counter-map.json",
    ".gate-sections.json",
    ".remaining-work.json",
    # R290：规模红线白名单 + 运行时依赖观测（derived）
    ".scale-waivers.json",
    ".obs-disposition.json",
    ".dep-observe.json",
    # R332：控制论透镜（6 横跨轴→控制回路 6 要素，由 control_loop_lens.py --write 重算）
    ".control-loop-lens.json",
    # R413：生长验证契约派生视图（growth_verification.py --write 从承重清单×注册表重算）——
    # 漏登记进 impl_hash 会让 execute-all 每轮刷新它即作废 specimens（R360/R366 同族教训）。
    ".growth-verification.json",
    # R494 同族第 7 次收网（用户质询「怎么还有很久前的记忆」驱动的诊断）：
    # .workbench-cache.json＝MCP 桥运行时缓存（全仓 .py 零引用·每轮被重写——实测 14:04 仍在写）；
    # .ds-refresh.json＝ds_refresh 一等动作的仓库内账本（"at" 时间戳每轮必变）。漏登记则
    # impl_hash 每轮变 → gate check_specimens 永久红（R352/R360/R366/R413 同族教训）。
    # .work-context.json 不排除：它是 R493 surfacing 认知输入（active_cognition_loop.py:111 声明），
    # gate 不读它、至多每轮由操作者写一次，R353 无命中沿用路径可吸收——无受害证据不动刚建机制。
    ".workbench-cache.json",
    ".ds-refresh.json",
))

# R322：gate 每次运行期**自身重写**的收据子集（不是整个 SELF_OUTPUTS）。
# 与 SELF_OUTPUTS 的区别（量纲：谁在写、何时写）：
#   - SELF_OUTPUTS = 所有"脚本 --write 重算的派生产物"（含 ast-op-sem / cognition-graph…）；
#     它们由**各自的产生脚本**在源变化时重写，是 PORT 缓存应当感知的输入。
#   - GATE_RUN_RECEIPTS = 只有 gate 主循环本次运行末尾/中途写的文件：
#       .gate-verdict.json ← verdict.write()（gate 末尾）
#       .port-state.json   ← port_audit.dynamic()（PORT 检查内部）
# 这两个若进"消费 gate 结果的缓存键"就成自指循环：写完即陈旧 → 缓存永不命中
# （R320 recurrence.self_hash 排除 verdict 的同一母规则，第 2 次复发）。
# 设为独立常量供 port_audit 等引用，避免各自硬编码造成第二真相源。
GATE_RUN_RECEIPTS = frozenset((
    ".gate-verdict.json",
    ".port-state.json",
))

_SKIP_DIRS = frozenset(("__pycache__", ".rollback", "negatives", ".git", "dist"))


def _engine_root(at=None):
    """引擎根。`at` 仅供自证指定一棵临时树；生产路径一律由 paths 解析。

    为什么不用 `root` 参数：本模块判的是**引擎自己**的裁定可消费性。收据、判据代码、
    知识卷全在引擎里，与"目标项目"无关。此前签名收 `root` 并由调用方传入——而门禁的
    `root` 在 `mode=target` 下指向**被审计项目**，于是"用 root 拼引擎资产"会在陌生
    项目里必崩（SS 作用域错配，实测抓到 scripts/verdict.py:139）。修法不是改个变量名
    躲开静态检查，而是让引擎资产只能从引擎解析：`paths.eng()`。
    """
    if at is not None:
        return str(at)
    try:
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import paths as _pp
        return str(_pp.eng())
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _abs(rel, at=None):
    """引擎内相对路径 → 绝对路径。

    **引擎资产只能从引擎解析**：生产路径走 `paths.eng(...)`（与全仓同一机制），
    `at` 只在自证时替代引擎根（临时树），不参与生产判定。
    这样写不只是为了过静态检查——它让"收据/判据/知识卷在引擎里"这件事
    成为代码结构本身，而不是一条要靠人记住的约定。
    """
    parts = [x for x in str(rel).replace("\\", "/").split("/") if x]
    if at is not None:
        return os.path.join(str(at), *parts) if parts else str(at)
    try:
        import sys as _sys
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in _sys.path:
            _sys.path.insert(0, here)
        import paths as _pp
        return str(_pp.eng(*parts))
    except Exception:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base, *parts) if parts else base


def _iter_sources(at=None):
    """列出认知源的相对路径（POSIX 分隔符，排序稳定）。"""
    top = _abs("", at)
    out = []
    for sub, exts in SRC_SPECS:
        base = _abs(sub, at)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fn in filenames:
                if not fn.endswith(exts):
                    continue
                out.append(os.path.relpath(os.path.join(dirpath, fn), top)
                           .replace("\\", "/"))
    abase = _abs("archive", at)
    if os.path.isdir(abase):
        for fn in os.listdir(abase):
            if fn in SELF_OUTPUTS or not (fn.endswith(ARCHIVE_ROOT_EXTS) or fn in COGNITIVE_ARCHIVE_FILES):
                continue
            if os.path.isfile(os.path.join(abase, fn)):
                out.append("archive/" + fn)
    return sorted(set(out))


def source_hash(at=None):
    """返回 (整体哈希, {相对路径: 单文件哈希})。

    逐文件哈希同时给出「变了什么」，STALE 的原因才可举证，不是只说"不同了"。
    """
    per = {}
    total = hashlib.sha256()
    for rel in _iter_sources(at):
        h = hashlib.sha256()
        try:
            with io.open(_abs(rel, at), "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 16), b""):
                    h.update(chunk)
        except OSError:
            continue
        d = h.hexdigest()
        per[rel] = d
        total.update(rel.encode("utf-8"))
        total.update(b"\0")
        total.update(d.encode("ascii"))
        total.update(b"\n")
    return total.hexdigest(), per


# 「判据实现」范围：与「判定输入」不同量。
#   判定输入（source_hash）＝门禁裁定依赖的全部源，含治理账本与冷存；
#   判据实现（impl_hash）＝**改了就要重放回归**的那部分，含判据代码、知识卷、
#   判据索引与样本库，但**不含**治理账本/冷存——那两份每轮都会长，若纳入，
#   回归状态会因为"写了一轮台账"而永久过期，等于要求每轮跑一遍回归。
# 两个范围都只在这里定义一次：port_audit（要重算隔离副本）用前者，
# specimens（要判断据改没改）用后者，谁都不许再手抄第三份。
_SKILL_FILE = "SKILL.md"

# 判据实现的目录表（与 SRC_SPECS 并列声明：目录名是数据，不是拼接参数）。
IMPL_SPECS = (
    ("scripts", (".py",)),
    ("references", (".md",)),
)


def _iter_impls(at=None):
    """判据实现清单：与 _iter_sources 同构，但收的是代码/知识卷/索引，不收每轮都长的账本。"""
    top = _abs("", at)
    out = []
    for sub, exts in IMPL_SPECS:
        base = _abs(sub, at)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fn in filenames:
                if not fn.endswith(exts):
                    continue
                out.append(os.path.relpath(os.path.join(dirpath, fn), top)
                           .replace("\\", "/"))
    if os.path.isfile(_abs(_SKILL_FILE, at)):
        out.append(_SKILL_FILE)
    abase = _abs("archive", at)
    if os.path.isdir(abase):
        for fn in os.listdir(abase):
            if fn in SELF_OUTPUTS or not fn.endswith(ARCHIVE_ROOT_EXTS):
                continue
            if os.path.isfile(os.path.join(abase, fn)):
                out.append("archive/" + fn)
    return sorted(set(out))


def _hash_of(at, rels):
    total = hashlib.sha256()
    for rel in rels:
        h = hashlib.sha256()
        try:
            with io.open(_abs(rel, at), "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 16), b""):
                    h.update(chunk)
        except OSError:
            continue
        total.update(rel.encode("utf-8"))
        total.update(b"\0")
        total.update(h.hexdigest().encode("ascii"))
        total.update(b"\n")
    return total.hexdigest()


def impl_hash(at=None):
    """判据实现的哈希：改了它，回归状态即作废（specimens 专用）。"""
    return _hash_of(at, _iter_impls(at))


def impl_hash_per_file(at=None):
    """判据实现的 per-file 哈希 {rel: sha}（R288）——增量 specimens 的依据。

    第一性：impl_hash 是一个总哈希，只知「变了」不知「变在哪」→ 只能全量重跑 26 样本。
    给出 per-file 快照 → 上一轮 state 存 per_file，本轮 diff 出 changed files，按
    「样本 criterion → 判据定义所在文件」映射只跑受影响样本，其余沿用上轮裁定（增量）。
    """
    out = {}
    for rel in _iter_impls(at):
        try:
            with io.open(_abs(rel, at), "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            continue
    return out


def receipt_path(at=None):
    return _abs(RECEIPT_REL, at)


def _read_file(p):
    """按**文件路径**读收据；不存在或损坏返回 None（→ 不可判，不是空集）。"""
    try:
        with io.open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def read(at=None):
    """读收据；不存在或无法解析一律返回 None（→ MISSING，不是 PASS）。"""
    return _read_file(receipt_path(at))


def write(status, at=None, state_root=None, **kw):
    """写收据。返回 (ok, 说明)。

    R498 state_root（可选，仅键不位）：传入时收据多记一个 state_source_hash 字段
    ＝状态侧语料哈希。收据**位置**不变（仍是引擎属性，落引擎根）；该字段只供消费方
    （mcp_server._gate_cached）校「状态侧未前进」——安装态门禁裁定亦依赖状态侧输入，
    缓存键窄于对象＝缓存吃掉修复（R210 同母规则）。不传→字段缺席→消费方按
    「不可判」fail-closed（完整重跑一次即恢复）。state_root 不参与 prev 链与反向自检。

    ok=False 表示**自产清单漏登记**或**清单与计数不一致**：两种情况都必须判红——
    前者让收据稳定地谎报 STALE，后者让"82 条 WARN 持平"变成一句无人能验的话。

    R177：收据从「只存计数」改为「存计数 + 清单」。原因是**把集合压成基数**
    丢掉了下游唯一的判别量：两张收据 n_warn 都是 82，集合可以完全不同，
    而人只能靠记忆判断"这是不是同一批"（在场依赖）。清单带稳定哈希 h，
    差集即可逐条报"新增/消失"，不依赖任何人的记忆。

    同时在写之前把**上一张收据**压成 `prev`（只留一层，不递归），
    因为"这一轮比上一轮多了哪几条 WARN"这个问题的答案，必须住在收据里，
    不能住在"上一次运行时终端滚过的那些行"里。
    """
    root = _engine_root(at)
    status = str(status)
    if status not in ("PASS", "FAIL"):
        return False, "收据状态非法：%r（只接受 PASS/FAIL）" % (status,)
    # 清单-计数对账：两个源必须相等。不等说明调用方漏传或截断，
    # 此时写下去的收据会自相矛盾（说 82 条，却只有 80 条名字）——
    # 这种收据比没有收据更坏：它看起来可核对。
    for lst_k, cnt_k in (("warns", "n_warn"), ("errs", "n_err")):
        if lst_k in kw and cnt_k in kw and len(kw[lst_k] or []) != int(kw[cnt_k]):
            return False, ("%s=%s 与 %s 长度 %d 不一致——清单与计数是两个源，"
                           "不得各写一份" % (cnt_k, kw[cnt_k], lst_k, len(kw[lst_k] or [])))
    prev = read(root)
    hexd, per = source_hash(root)
    rec = {"source_hash": hexd, "n_sources": len(per), "status": status,
           "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    # R498 双侧缓存键：引擎语料哈希（hexd）＋状态侧语料哈希（仅当 state_root 给出）。
    # 反向自检只重算引擎侧（收据的位置属性）；状态侧只是缓存键，不进收据位置逻辑。
    if state_root is not None:
        rec["state_source_hash"] = source_hash(state_root)[0]
    for k, v in kw.items():
        rec[str(k)] = v
    if prev and prev.get("source_hash"):
        if prev.get("source_hash") != hexd:
            # 上一次是另一份源 ⇒ 它就是"上一轮"，记进来（只留一层，不递归）。
            rec["prev"] = {"source_hash": prev.get("source_hash"),
                           "status": prev.get("status"),
                           "at": prev.get("at"),
                           "n_warn": prev.get("n_warn")}
            # 旧收据没有清单时必须**留缺**，不能填成 []：
            # `[]` 意为"上一轮 0 条"，会把当前 82 条全报成新增（假差异）；
            # 缺键则 diff 判 NO_LIST，如实说"不可判"。
            if prev.get("warns") is not None:
                rec["prev"]["warns"] = prev["warns"]
        elif prev.get("warns") is not None:
            # 同源重写：**上一轮就是它自己**（同源 ⇒ 同集合），差集应当是 0。
            # 这个 0 是可判的 0，不是"没数据"。此前走"继承更早 prev"的分支，
            # 而首张带清单的收据没有 prev ⇒ 链断 ⇒ diff 退回 NO_LIST，
            # 于是"同一份源跑两次"永远得不到可判结果（实测第二次即触发）。
            rec["prev"] = {"source_hash": prev.get("source_hash"),
                           "status": prev.get("status"),
                           "at": prev.get("at"),
                           "n_warn": prev.get("n_warn"),
                           # R350 幂等：同源重写 prev 就是自己——不再复制 warns 数组
                           # （每次复制 5-7B/条 → 收据文件逐跑变大 → archive 载荷
                           # 漂移 → 「净增长为正」数值两次不同 → IDEMPOTENT 判红）。
                           # same=True 表示「同源，差集=0」，diff 无需读 warns。
                           "same": True}
        elif prev.get("prev"):
            # 同源但自己无清单（旧格式）：继承更早那张，至少不失真。
            rec["prev"] = prev["prev"]
    p = receipt_path(at)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, indent=2))
    except OSError as exc:
        return False, "收据写不进：%s" % str(exc)[:80]
    # 反向自检：写完重算必须逐字相等，否则说明有自产未排除。
    hex2, per2 = source_hash(root)
    if hex2 != hexd:
        changed = sorted(set(per2) - set(per)) + \
            sorted(k for k in per if k in per2 and per[k] != per2[k])
        return False, ("自产文件漏登记（写入后源哈希变了）：%s —— 须加入 SELF_OUTPUTS"
                       % ", ".join(changed[:4] or ["<文件已消失>"]))
    return True, "收据已写：%s@%s（%d 源）" % (status, hexd[:8], len(per))


def probe(at=None):
    """返回 (status, reason, key)。key 供注入侧做「同因不重报」去重。

    status ∈ PASS / FAIL / STALE / MISSING；严格性 PASS < STALE < MISSING < FAIL。
    """
    hexd, _per = source_hash(at)
    key = hexd[:8]
    rec = read(at)
    if not rec:
        return "MISSING", "无裁定收据：当前源码状态从未完整跑过门禁", "missing@" + key
    st = rec.get("status")
    if st not in ("PASS", "FAIL"):
        return "MISSING", "收据状态非法（%r），按未验证处理" % (st,), "bad@" + key
    old = str(rec.get("source_hash") or "")
    if not old:
        return "MISSING", "收据缺 source_hash（字段不全＝未验证，不按过期处理）", "bad@" + key
    if old != hexd:
        return ("STALE",
                "认知源已变（收据 %s ≠ 现行 %s）：上次裁定不适用于当前源码" %
                (old[:8], key),
                "stale@" + key)
    return st, "cached@%s（%s）" % (key, rec.get("at", "?")), "%s@%s" % (st, key)


def _norm_key(s):
    """把消息里**会自己变的读数**折成占位符，得到"同一项"的稳定键。

    R178 实测：`前置预算：REF 186616 B > 160000 B（余量 6.69%）` 这类告警，
    读数一变整条消息就变，于是逐条差集把它报成"消失 + 新增"——差集被读数抖动
    污染成噪声，而噪声会让人重新回到"看总数"的老路（等于把上一轮建的清单废掉）。

    折的是**数值与摘要**，不折语义：`#` 之后仍保留措辞，所以"换了说法"照样能被识别
    （h 不同）。这条与 `docnum` 同源——**读数不得进入判据的键**。
    """
    s = re.sub(r"[0-9a-f]{8,}", "#", str(s))      # 哈希/摘要
    s = re.sub(r"\d[\d,\.]*", "#", s)             # 数字（含千分位/小数）
    return s.strip()[:120]


def warn_digest(msgs, limit=160):
    """把警告/错误消息列表压成可逐条比对的清单 `[{h, k, m}]`。

    `h` 是全文哈希（不含截断），所以"同一条消息内容变了"能被识别；
    `k` 是**归一化键**（读数折成 `#`），用于回答"是不是同一项"。
    两个键分工：`k` 判身份，`h` 判内容。只用 `h` 会把读数抖动当成新增（噪声）；
    只用 `k` 会把"措辞改了口径没变"当成没变（掩盖）。**两者都要。**
    截断只影响呈现，不影响判别——判据不得读被截断的字段。
    """
    out = []
    for m in (msgs or []):
        s = str(m)
        out.append({"h": hashlib.sha256(s.encode("utf-8")).hexdigest()[:12],
                    "k": _norm_key(s), "m": s[:limit]})
    return out


def diff(at=None, base_file=None):
    """当前收据 vs 基准收据的**逐条差集**（集合，不是计数）。

    回答的问题是「82 WARN 持平」能否坐实：计数相等只说明基数相等，
    集合可以完全不同。本函数返回 added/gone；`same_count_diff_set` 显式标出
    "总数一样但内容换了一批"这一最容易骗过人的形态。

    `base_file`：指定基准收据文件。**为什么必须有这个参数**：默认比 `prev`
    （上一张），而"上一张"通常是同一份源——同源差集恒为 0，只证明幂等，
    不能回答"这批改动引入了哪几条"。要回答后者，必须在**改之前** `snapshot`
    一张，改完再拿它当基准。否则归因只能靠人回忆上一轮终端滚过什么。
    """
    rec = read(at)
    if not rec:
        return {"status": "MISSING", "why": "无收据", "added": [], "gone": []}
    cur = rec.get("warns")
    if base_file:
        base_rec = _read_file(base_file) or {}
        src_note = "snapshot:%s" % base_file
    else:
        base_rec = rec.get("prev") or {}
        src_note = "prev"
    prev = base_rec.get("warns")
    # R350：同源重写 prev 不复制 warns（same=True）——同源差集必为 0（幂等证据）。
    if base_rec.get("same") and cur is not None:
        return {"status": "OK", "n_cur": len(cur), "n_prev": len(cur),
                "prev_at": base_rec.get("at"), "same_source": True,
                "added": [], "gone": [], "changed": [],
                "same_count_diff_set": False}
    if cur is None or prev is None:
        return {"status": "NO_LIST",
                "why": "缺少警告清单（%s 只有计数或不存在）——逐条比对不可判，"
                       "须重跑门禁生成带清单的收据" % src_note,
                "added": [], "gone": []}
    # 身份键优先用归一化键 `k`（读数折成 #），内容用 `h`。
    # 只用 h：`REF 183046 B` → `REF 186616 B` 被报成"消失+新增"，差集被读数抖动
    #   污染，人只好回到看总数（把上一轮建的清单废掉）。
    # 只用 k：措辞改了口径没变会被当成没变，掩盖。
    # 所以两个都用：k 判身份（added/gone），h 判内容（changed）。
    cs = {(w.get("k") or w.get("h")): (w.get("h"), w.get("m")) for w in cur}
    ps = {(w.get("k") or w.get("h")): (w.get("h"), w.get("m")) for w in prev}
    added = [cs[k][1] for k in cs if k not in ps]
    gone = [ps[k][1] for k in ps if k not in cs]
    changed = [cs[k][1] for k in cs if k in ps and cs[k][0] != ps[k][0]]
    return {"status": "OK", "n_cur": len(cur), "n_prev": len(prev),
            "prev_at": base_rec.get("at"),
            # 同源时差集必为 0——那是**幂等证据**，不是"这轮没变"的证据。
            # 两者必须分开称呼，否则"0 条差异"会被读成"没改动"（假绿）。
            "same_source": base_rec.get("source_hash") == rec.get("source_hash"),
            "added": added, "gone": gone, "changed": changed,
            "same_count_diff_set": (len(cur) == len(prev)) and bool(added or gone)}


def snapshot(dest, at=None):
    """把当前收据复制到 `dest`，作为以后归因的基准。返回 (ok, note)。

    存在的理由：裁定的可比对象必须**在改动之前**固定下来。
    改完再去找"上一张"，找到的往往是同一份源（幂等），归因就断了。
    """
    rec = read(at)
    if not rec:
        return False, "无收据可快照（先跑一次门禁）"
    if not rec.get("warns"):
        return False, "收据无警告清单，快照无判别力"
    try:
        d = os.path.dirname(os.path.abspath(dest))
        if d:
            os.makedirs(d, exist_ok=True)
        with io.open(dest, "w", encoding="utf-8", newline="") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, indent=2))
    except OSError as exc:
        return False, "快照写不进：%s" % str(exc)[:80]
    return True, "快照 %d 条警告 → %s" % (len(rec["warns"]), dest)


# ---------------------------------------------------------------- 自证

def _mkroot(tmp):
    """造一棵最小认知源树，供自证使用（不碰真实仓）。"""
    layout = {
        "scripts/a.py": "X = 1\n",
        "references/b.md": "# b\n",
        "archive/governance/c.md": "# c\n",
        "archive/.stores.json": "{}\n",
    }
    for rel, body in layout.items():
        p = os.path.join(tmp, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
    return tmp


def selftest(verbose=True):
    """四条断言，缺一不可。返回 0/1。

    ① 往返：写收据 → 读回逐字相等（收据本身是可解析的）
    ② 反事实：改一字节源 → probe 必须 STALE，**不得沿用旧 PASS**
    ③ 负例：收据损坏 / 缺 source_hash / 状态非法 → 一律不得读出 PASS
    ④ 自产不漏：自产文件变动不得改变源哈希；漏登记必须被 write() 抓出
    """
    import shutil
    import tempfile
    global RECEIPT_REL
    fails = []
    n_assert = [0]

    def rep(ok, name, note):
        n_assert[0] += 1
        if verbose:
            print("  %s  %s  %s" % ("PASS" if ok else "FAIL", name, note))
        if not ok:
            fails.append(name)

    tmp = tempfile.mkdtemp(prefix="verdict_st_")
    try:
        _mkroot(tmp)
        # ① 往返
        ok, note = write("PASS", at=tmp, n_err=0, n_warn=3)
        rec = read(at=tmp)
        rep(ok and isinstance(rec, dict) and rec.get("status") == "PASS"
            and rec.get("n_warn") == 3, "往返", note)
        h0 = (rec or {}).get("source_hash")
        st, why, _k = probe(at=tmp)
        rep(st == "PASS", "同源读回", "%s | %s" % (st, why))

        # ② 反事实：改一字节
        with io.open(os.path.join(tmp, "scripts", "a.py"), "a",
                     encoding="utf-8", newline="") as fh:
            fh.write("# touched\n")
        st, why, _k = probe(at=tmp)
        rep(st == "STALE", "反事实（改源即 STALE）", "%s | %s" % (st, why))
        # 还原后应回到 PASS（证明 STALE 不是永久态）
        with io.open(os.path.join(tmp, "scripts", "a.py"), "w",
                     encoding="utf-8", newline="") as fh:
            fh.write("X = 1\n")
        st, why, _k = probe(at=tmp)
        rep(st == "PASS", "还原即复用", "%s | %s" % (st, why))

        # ③ 负例三种损坏形态
        p = os.path.join(tmp, RECEIPT_REL)
        for label, body in (
            ("空对象", {}),
            ("缺哈希", {"status": "PASS"}),
            ("状态非法", {"status": "OK", "source_hash": h0}),
            ("非 JSON", None),
        ):
            if body is None:
                with io.open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write("{broken")
            else:
                with io.open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(json.dumps(body))
            st, why, _k = probe(at=tmp)
            rep(st != "PASS", "负例·" + label, "%s | %s" % (st, why))

        # ④ 自产不漏
        write("PASS", at=tmp)
        h_before = source_hash(at=tmp)[0]
        with io.open(os.path.join(tmp, "archive", ".pka-state.json"), "w",
                     encoding="utf-8", newline="") as fh:
            fh.write('{"at": "now"}')
        write("PASS", at=tmp)
        h_after = source_hash(at=tmp)[0]
        rep(h_before == h_after, "自产不入哈希", "%s vs %s" % (h_before[:8], h_after[:8]))
        # 漏登记必须被抓：把收据改到 SELF_OUTPUTS 之外的路径再写，
        # write() 的「写完重算必须相等」自检应当返回 False 并点名该文件。
        keep, RECEIPT_REL = RECEIPT_REL, os.path.join("archive", ".leak-receipt.json")
        try:
            ok3, note3 = write("PASS", at=tmp)
        finally:
            RECEIPT_REL = keep
        rep((not ok3) and ".leak-receipt.json" in note3, "漏登记被抓",
            note3[:70])

        # ⑤ 清单-计数对账：不一致必须拒绝写。否则收据会"说 3 条却只有 2 个名字"，
        # 而它看起来是可核对的——这比没有收据更坏。
        ok5, note5 = write("PASS", at=tmp, n_warn=3, warns=warn_digest(["a", "b"]))
        rep((not ok5) and "不一致" in note5, "清单-计数对账", note5[:60])

        # ⑥ 差集：**集合变了但计数相同**必须被识别。这是"82 持平"唯一能坐实的判据。
        write("PASS", at=tmp, n_warn=2, warns=warn_digest(["A 类警告", "B 类警告"]))
        with io.open(os.path.join(tmp, "scripts", "a.py"), "a",
                     encoding="utf-8", newline="") as fh:
            fh.write("# touch2\n")
        write("PASS", at=tmp, n_warn=2, warns=warn_digest(["A 类警告", "C 类警告"]))
        d = diff(at=tmp)
        rep(d["status"] == "OK" and len(d["added"]) == 1 and "C 类" in d["added"][0]
            and len(d["gone"]) == 1 and "B 类" in d["gone"][0]
            and d["same_count_diff_set"], "差集（同数不同集）",
            "+%s -%s" % (d["added"], d["gone"]))

        # ⑦ prev 只留一层：同源连写不得让收据无限增长（否则差集对象变成自己）
        write("PASS", at=tmp, n_warn=2, warns=warn_digest(["A 类警告", "C 类警告"]))
        rec7 = read(at=tmp) or {}
        rep("prev" not in (rec7.get("prev") or {}), "prev 不递归",
            "prev keys=%s" % sorted((rec7.get("prev") or {}).keys()))

        # ⑧ 指定基准差集：改前快照 → 改源 → 必须报出差异。
        # 这是**归因能力**的最小验证：默认比 prev 时同源恒为 0，
        # 无法回答"这批改动引入了哪几条"，只有基准在改动前固定才行。
        snap = os.path.join(tmp, "snap.json")
        ok8, _note8 = snapshot(snap, at=tmp)
        with io.open(os.path.join(tmp, "scripts", "a.py"), "a",
                     encoding="utf-8", newline="") as fh:
            fh.write("# touch3\n")
        write("PASS", at=tmp, n_warn=1, warns=warn_digest(["D 类警告"]))
        d8 = diff(at=tmp, base_file=snap)
        rep(ok8 and d8["status"] == "OK" and not d8["same_source"]
            and any("D 类" in m for m in d8["added"])
            and any("A 类" in m for m in d8["gone"]), "指定基准差集（归因）",
            "+%s -%s same_source=%s" % (len(d8["added"]), len(d8["gone"]),
                                        d8.get("same_source")))

        # ⑨ 读数抖动不得被报成新增/消失（R178）。实测最常见的告警是
        # 「前置预算：REF 183046 B …」这类：读数一变整条消息就变，
        # 若按全文哈希比，差集每轮都显示"换了一条"，人只会回到看总数。
        write("PASS", at=tmp, n_warn=2,
              warns=warn_digest(["前置预算：REF 183046 B > 160000 B（余量 8.48%）",
                                 "稳定项：口径未漂移"]))
        with io.open(os.path.join(tmp, "scripts", "a.py"), "a",
                     encoding="utf-8", newline="") as fh:
            fh.write("# touch4\n")
        write("PASS", at=tmp, n_warn=2,
              warns=warn_digest(["前置预算：REF 186616 B > 160000 B（余量 6.69%）",
                                 "稳定项：口径未漂移"]))
        d9 = diff(at=tmp)
        rep(d9["status"] == "OK" and not d9["added"] and not d9["gone"]
            and len(d9.get("changed") or []) == 1,
            "读数抖动 → 同一项（不是新增）",
            "added=%s gone=%s changed=%d" % (d9["added"], d9["gone"],
                                             len(d9.get("changed") or [])))

        # ⑩ 措辞改了（身份变了）仍须报成新增+消失，不得被 ⑨ 的归一化掩盖。
        with io.open(os.path.join(tmp, "scripts", "a.py"), "a",
                     encoding="utf-8", newline="") as fh:
            fh.write("# touch5\n")
        write("PASS", at=tmp, n_warn=2,
              warns=warn_digest(["前置预算：载荷占比超限（余量 6.69%）",
                                 "稳定项：口径未漂移"]))
        d10 = diff(at=tmp)
        rep(len(d10["added"]) == 1 and d10["gone"] and not d10.get("changed"),
            "措辞改了 → 仍报新增+消失（归一化不掩盖）",
            "added=%d gone=%d" % (len(d10["added"]), len(d10["gone"])))

        # ⑪ R498 双侧键：state_root 给出 → 状态侧哈希入收据；不给出 → 字段缺席
        #    （消费方按不可判 fail-closed）。两条都断言：只测前者会漏掉「旧收据
        #    必须不可缓存」这条迁移边界。
        tmp2 = tempfile.mkdtemp(prefix="verdict_st_state_")
        try:
            _mkroot(tmp2)
            write("PASS", at=tmp, state_root=tmp2, n_warn=0)
            rec11 = read(at=tmp) or {}
            want11 = source_hash(at=tmp2)[0]
            rep(rec11.get("state_source_hash") == want11, "双侧键（state_root 记录）",
                "%s vs %s" % (str(rec11.get("state_source_hash"))[:8], want11[:8]))
            write("PASS", at=tmp, n_warn=0)
            rec11b = read(at=tmp) or {}
            rep("state_source_hash" not in rec11b, "未传 state_root → 字段缺席",
                "state keys=%s" % (sorted(k for k in rec11b if k.startswith("state"))
                                   or ["(无)"]))
        finally:
            shutil.rmtree(tmp2, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if verbose:
        print("结论：%s（%d 条断言，失败 %d：%s）" %
              ("PASS" if not fails else "FAIL", n_assert[0], len(fails),
               ",".join(fails) or "-"))
    return 0 if not fails else 1


def _main():
    import argparse
    ap = argparse.ArgumentParser(description="门禁裁定收据：读/写/probe")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), help="插件根目录")
    ap.add_argument("--probe", action="store_true", help="只读裁定（不跑门禁）")
    ap.add_argument("--write", choices=("PASS", "FAIL"), help="写收据")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--diff", action="store_true",
                    help="当前收据 vs 上一张收据的逐条差集（集合，不是计数）")
    ap.add_argument("--base", default=None,
                    help="配合 --diff：指定基准收据文件（改前 snapshot 的产物）")
    ap.add_argument("--snapshot", default=None,
                    help="把当前收据复制为基准文件（改代码前先跑）")
    ap.add_argument("--digest", action="store_true",
                    help="只打印当前收据的警告清单哈希（供外部比对）")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.snapshot:
        ok, note = snapshot(a.snapshot, at=a.root)
        print(note)
        return 0 if ok else 1
    if a.diff:
        d = diff(at=a.root, base_file=a.base)
        if d["status"] != "OK":
            print("差集不可判：%s" % d.get("why"))
            return 3
        print("警告清单：本轮 %d 条 / 上轮 %d 条（上轮 @%s%s）"
              % (d["n_cur"], d["n_prev"], d.get("prev_at") or "?",
                 "，同一份源 ⇒ 这是幂等证据" if d.get("same_source") else ""))
        if d["same_count_diff_set"]:
            print("注意：**总数相同但集合不同**——计数持平不能证明这是同一批")
        for m in d["added"]:
            print("  + %s" % m)
        for m in d["gone"]:
            print("  - %s" % m)
        if d.get("changed"):
            # 同一项、读数变了：不是新增也不是消失。分开报，否则会被上述两类吞掉。
            print("  ~ 同一项读数变化 %d 条（身份不变）：" % len(d["changed"]))
            for m in d["changed"][:3]:
                print("      %s" % m)
        if not d["added"] and not d["gone"]:
            print("集合逐条相同" if not d.get("changed") else
                  "集合逐条相同（仅读数数值变化，见上）")
        return 0 if (not d["added"] and not d["gone"]) else 1
    if a.digest:
        rec = read(at=a.root) or {}
        for w in rec.get("warns") or []:
            print("%s\t%s" % (w.get("h"), w.get("m")))
        return 0
    if a.write:
        ok, note = write(a.write, at=a.root)
        print(note)
        return 0 if ok else 1
    st, why, key = probe(at=a.root)
    print("%s\t%s\t%s" % (st, key, why))
    return 0 if st == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(_main())
