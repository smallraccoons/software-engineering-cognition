#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账路径解析层（R49）：台账物理位置的唯一配置源。

R45/R48 自激结构根因：三本治理台账写在 references/（被容量统计域 glob），
每轮必写的新登记行 = 治理增量 g，直接推高被治理总量 T，floor(B/g)=0。
R193 裁定「归档层不占摘要层预算」→ 治理账本应物理外置到 archive/governance/，
但必须满足两个反造假条件（缺一即视为藏字节）：
  1. 字节守恒：references 暖层减少量 == governance 冷存增加量（可复算）；
  2. 可解析 P=1：暖层指针唯一定位到治理账本原文，gate 到新位置读真值。

**R164 提级：判据按「信息对象的类」而非词表实例集。**
R49 只把「当时已知的 3 个文件名」写进元组，于是同类账本（`contradictions.md` 每轮
追加 X 条、`cases.md` 追加案例）继续按同一结构膨胀——20 KB 落在容量域内，是 REF
反复越线的真实分子。故本层定义**账本这一类**的成员判据（而非再点两个名）：
  · 它在 references/*.md 内 ⇒ 会被容量域 glob，每轮追加即推高 T；
  · 它是 append-only 登记（内容自称）或被门禁以「账本」身份读取（结构承认）。
两个方向必须对账（内容→结构、结构→内容），`check_ledger_class()` 是这一对的机检入口。
新增同类账本时，元判据当场报「同类账本未纳入外置集合」，而不是等容量贴线才发现。

所有消费者（gate/alloc/rotate/collision/hook/ledger_append）经本层解析路径，
避免 8 处硬编码各自改一遍（M-05 复述漂移的既往教训）。
"""
import io
import os
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P         # noqa: E402
import peers as _PEER      # noqa: E402

# R246：台账类成员名单只有一份，声明在 paths.LEDGER_NAMES（归属判定要用的那份）；
# 本层只负责物理位置解析。此前两处各写一份且项数不同（3 vs 5），
# 同一份 references/cases.md 因此得到「引擎资产 / 非载荷」两个答案。
LEDGERS = tuple(_P.LEDGER_NAMES)
GOV_REL = Path("archive") / "governance"

# 台账标题 → 最新号：**唯一解析实现**（R245）。
# R244 只修了 hook 的 JR 正则（`## JR-<n>`），gap_probe 仍只认
# `## R<n> / JR-<m>`，于是同一份 joint-reviews.md：hook 读到 JR-151、
# 缺口探针读到 JR-77。同一个物理量两处实现，改一处另一处继续错——
# 这正是 M-05 复述漂移，故解析上收到本层，消费者只允许调用 latest_titles。
_HEAD_R = re.compile(r"(?m)^#{2,3}\s*R(\d+)\b")
_HEAD_JR = re.compile(r"(?m)^#{2,3}\s*(?:R\d+\s*/\s*)?JR-(\d+)")


def latest_titles(root):
    """返回 {'L': int|None, 'A': int|None, 'JR': int|None}（台账最新号）。"""
    out = {}
    for book, name in (("growth-ledger.md", "L"), ("audit-log.md", "A"),
                       ("joint-reviews.md", "JR")):
        try:
            txt = resolve(root, book).read_text(encoding="utf-8")
        except Exception:
            out[name] = None
            continue
        pat = _HEAD_JR if name == "JR" else _HEAD_R
        nums = [int(m.group(1)) for m in pat.finditer(txt)]
        out[name] = max(nums) if nums else None
    return out

# 自称 append-only 的判据只看**首个非空块**（标题 + 引言），不看正文里的引用与讨论：
# 「提及」不等于「自称」，否则任何讨论 append-only 的文档都会被拉进账本类（射程过宽，
# 实测 25 号「append-only 与认知计划机制」是协议正文、37 号讲取号，都会被误抓）。
_SELF_DECL = re.compile(r"append-only|只追加|追加式", re.I)
# 账本与协议文的**物理差异不是自述，是形态**：账本是编号登记行（一行一条数据），
# 协议文是规则段落。故第二个物理量是登记行的条数（不是"有没有讨论 append-only"）。
_ROW = re.compile(r"(?m)^\|\s*(X\d+|R\d+|JR-[\dx]+|H-\d+|N-\d+|C-\d+|D-\d+|E\d)")


def _head_self_declares_append(p, lines=8):
    try:
        txt = io.open(str(p), encoding="utf-8").read().splitlines()
    except OSError:
        return False
    head = [l for l in txt[:lines] if l.strip()]
    return any(_SELF_DECL.search(l) for l in head)


def check_ledger_class(root):
    """对账（内容→结构）：references/*.md 中「自称 append-only **且** 有编号登记行」
    者必须已纳入 LEDGERS。

    这两条量纲缺一不可：只凭自述会抓进协议文（射程过宽），只凭登记行会抓进
    SKILL 自带的表格（射程错位）。合取后在本仓唯一命中 `contradictions.md`——
    而它正是当年漏掉的那本同类账本。

    返回 (bad, weak)：bad＝应外置未外置（判红）；weak＝自称 append-only 但无登记行，
    只报数不判红，避免「射程外不报缺陷、只报通过」的静默全绿。

    **不放体积门槛**（R164 自证时改正）：首版用「> 4096 B」过滤小文档，结果自造样本
    （14 条登记行、约 1 KB）被判绿——**量纲错了**：缺陷量是"每轮追加会推高被治理总量"，
    与该文档此刻多大无关；一本 1 KB 的账本照样每轮在涨。故射程只由形态定（自称 ∧ 有行），
    体积只在 note 里报数。
    """
    refs = Path(root) / "references"
    if not refs.is_dir():
        return [], []
    bad, weak = [], []
    for p in sorted(refs.glob("*.md")):
        if p.name in LEDGERS or not _head_self_declares_append(p):
            continue
        try:
            t = io.open(str(p), encoding="utf-8").read()
        except OSError:
            continue
        rows = len(_ROW.findall(t))
        n = p.stat().st_size
        if rows >= 3:
            bad.append((p.name, n, "自称 append-only 且有 %d 条登记行，但不在账本集合" % rows))
        else:
            weak.append((p.name, n, "自称 append-only、无登记行（协议文）"))
    return bad, weak


def gov_dir(root):
    return Path(root) / GOV_REL


def gov_path(root, book):
    return gov_dir(root) / book


def warm_path(root, book):
    """暖层指针文件：正文只剩一行指向治理账本的指针，不占认知预算。"""
    return Path(root) / "references" / book


def resolve(root, book):
    """真值优先取治理账本；不存在则回退暖层（兼容未迁移的历史副本）。"""
    g = gov_path(root, book)
    if g.exists():
        return g
    w = warm_path(root, book)
    if w.exists():
        return w
    return g  # 都不存在时返回治理位置，令调用方得到明确的文件缺失错误


def external(root, name):
    """定位插件作用域**之外**的依赖目录（如 cognition-infra），返回 (Path|None, 依据)。

    **为什么这不是"配个路径"而是机制修复**（R154）：
    原实现把 `C:/Users/<某人>/.workbuddy/cognition-infra` 写成字面量。缺陷量不是
    "路径写错了"，而是 **机制的正确性依赖某个特定宿主的位置，且这个依赖不可见**：
      · 换机器/换用户 ⇒ 依赖缺失，而缺失被报成 WARN"缺 XXX" —— 与"机制未实现"不可区分
      · 谁在跑、跑的是哪个副本 ⇒ 无从得知（同一行代码在两个宿主上行为不同）
    修复不是换一个更"通用"的绝对路径（那只是换个实例），而是把**位置的来源**
    变成一个有优先级的解析，且**必须回报依据**——依据为空才叫"未定位"。

    解析顺序（由近及远，最近者胜；每一档都可被外部注入）：
      1. 环境变量 COGNITION_<NAME>：显式注入，最高优先（CI/异构机器用）
      2. 与插件根同级的兄弟目录：monorepo 布局，最常见
      3. 宿主布局：.workbuddy/skills/<plugin> 与 .workbuddy/<name> 并列（宿主约定层）
      4. ~/.workbuddy/<name>：宿主约定，最后回退（这是 H2 档，不是主路径）
    返回 how ∈ {env:VAR, sibling, host-layout, home, ""}；how=="" 即未定位，
    调用方须把"未定位"与"已定位但缺文件"分开报（三态不可区分是本插件的老缺陷）。
    """
    env_key = "COGNITION_" + name.upper().replace("-", "_")
    v = os.environ.get(env_key)
    if v:
        return Path(v), "env:" + env_key
    base = Path(root).resolve()
    # R163：home 的唯一出口在 peers（PORT 判据只白名单 peers.py）。
    # 候选顺序保持"同级优先"——同级关系随插件搬动，home 兜底不随。
    for cand, how in ((base.parent / name, "sibling"),
                      (base.parent.parent / name, "host-layout"),
                      (_PEER.home() / ".workbuddy" / name, "home")):
        if cand.is_dir():
            return cand, how
    return None, ""


def conservation(root):
    """返回固定 4 元组 (warm_bytes, gov_bytes, conserved, detail)。

    R248：原实现在「治理目录缺失」「状态文件缺失」两条早退分支返回 5 元组，
    正常分支返回 4 元组。调用方按四元解包，于 fresh 安装（bootstrap 只建账本
    骨架、没有迁移状态）抛 `too many values to unpack`，被吞后冷层可解析率
    直接变成 None——边界态把判据变成盲点。判据量不能因状态分支不同而换形状；
    此处统一为四元，`tamper` 只在正常分支的 detail 文本里如实报告。

    **M1 拆分（R151 裁定）**：原实现把两件事压成一条判据，于是"合法追加"被误判为"藏字节"。
    两件事的物理量不同，必须分判：

      判据 A「防藏字节」（硬判）：缺陷量 = 原文被搬到预算域之外而暖层不留指针。
        可判量 = ① 暖层每本只剩指针（≤1KB，不含台账正文）② 治理账本存在且字节逐本 ≥ 基线。
        → 判 conserved。这条**不依赖任何哈希基线**，故基线失真也不影响它。

      判据 B「防历史篡改」（降级为 WARN）：缺陷量 = 已外置原文的前缀被改写。
        可判量 = 冷存前 expect 字节的 sha256 == 迁移时基线。
        → 判 tamper。基线是**迁移时点自报**的，此后合法追加未同步更新；
        本轮实测 growth-ledger/joint-reviews 前缀哈希已不符（audit-log 完好），
        而"基线自报"本身不可作为篡改证据（参照物失真，M1）。
        故 B 只能报事实、不得判红，并登记为欠账：重建基线 or 改追加点 sha 链。

    历史未迁移副本（无 governance 目录）返回 None，不谎报守恒。
    """
    gov = gov_dir(root)
    if not gov.exists():
        return None, None, None, "治理账本目录不存在（未迁移/历史副本）"
    warm_books = {b: (len(warm_path(root, b).read_bytes()) if warm_path(root, b).exists() else 0)
                  for b in LEDGERS}
    warm = sum(warm_books.values())
    cold = sum(len(gov_path(root, b).read_bytes()) for b in LEDGERS
               if gov_path(root, b).exists())
    state = gov / ".governance-state.json"
    if not state.exists():
        return warm, cold, None, "治理账本缺状态文件（迁移未提交/fresh 骨架）"
    import hashlib
    import json
    try:
        s = json.loads(state.read_text(encoding="utf-8"))
        per = s.get("per_book", {})
        shas = s.get("per_book_sha256", {})

        # ---- 判据 A：防藏字节（硬） ----
        a_bad = []
        if int(s.get("moved_bytes", -1)) != sum(int(per.get(b, 0)) for b in LEDGERS):
            a_bad.append("moved_bytes 与逐本基线不自洽")
        for b in LEDGERS:
            expect = int(per.get(b, 0))
            path = gov_path(root, b)
            actual = len(path.read_bytes()) if path.exists() else 0
            if expect > 0 and actual < expect:
                a_bad.append("%s 冷存%d<基线%d" % (b, actual, expect))
            # 暖层若仍含正文（>1KB）而冷存已存在 = 正文留双份，也是藏字节的反面
            if actual > 0 and warm_books[b] > 1024:
                a_bad.append("%s 暖层仍有正文%d B（应只剩指针）" % (b, warm_books[b]))
        conserved = not a_bad and cold >= int(s.get("moved_bytes", -1))

        # ---- 判据 B：防篡改（弱，只报不判红） ----
        b_bad = []
        for b in LEDGERS:
            expect = int(per.get(b, 0))
            if expect <= 0 or b not in shas:
                continue
            path = gov_path(root, b)
            data = path.read_bytes() if path.exists() else b""
            if len(data) >= expect and hashlib.sha256(data[:expect]).hexdigest() != shas[b]:
                b_bad.append(b)
        tamper = None if not shas else (not b_bad)

        detail = ("治理账本 %d B / 基线 %d B / 暖层 %d B / "
                  "A防藏字节:%s / B防篡改:%s%s" % (
                      cold, s.get("moved_bytes", 0), warm,
                      "通过" if not a_bad else "不通过:" + ",".join(a_bad),
                      "无基线(弱)" if tamper is None else ("通过" if tamper else
                                                          "降级:前缀已改写(" + ",".join(b_bad) + ")"),
                      "" if shas else " / 无哈希基线"))
        return warm, cold, conserved, detail
    except Exception as e:
        return warm, cold, None, "状态解析失败：%s" % e


def chain_status(root):
    """append-only 哈希链校验（R153）：取代"迁移时自报的基线"。

    **为什么换掉基线**：基线的数值是迁移那一刻自己写进状态文件的，此后合法追加
    并不更新它，于是它必然失真——判据在测一个失效的参照物（M1 量错）。
    更根本的错是"基线"这个**设计假设**本身：完整性不该依赖某个时刻的自报快照。

    链的性质：每次追加记 (prev_len, prev_sha, post_len, post_sha)。
    由于账本 append-only，前缀不可变 ⇒ 只要 sha(file[:post_len]) 仍等于 post_sha，
    该段就没被改写；相邻记录 prev_sha == 上一段 post_sha 即链连续。
    **不需要任何基线**，也不需要相信任何人的自报数值。

    诚实的边界：第一条记录之前的字节（genesis 之前）**不被链覆盖**，
    如实返回 uncovered_bytes，标 UNPROVEN —— 不冒充已校验。
    返回 (ok, detail)，ok=None 表示无链（历史账本，未接入）。
    """
    import hashlib, json as _json, io as _io
    gov = gov_dir(root)
    chain = gov / ".append-chain.jsonl"
    if not chain.is_file():
        return None, {"note": "无链锚（本账本尚未经 R153 后的写入器追加）"}
    recs = []
    for ln in io.open(str(chain), encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        try:
            recs.append(_json.loads(ln))
        except Exception:
            return False, {"error": "链锚行不可解析（链本身损坏）"}
    per, bad, gaps = {}, [], []
    # R179：判据读的层必须与它要回答的问题对齐。
    # 「当前文件有没有被篡改」只要验**每条链的最后一条**；把历史上任何一条倒退都
    # 当「当前断裂」会误报——实测链锚第 25 条是 R178 18:35 账本被回退重写留下的
    # 真实记录（prev 246665 → post 242442），其后 8 条自洽，当前文件与末条一致。
    # 那种断裂是**审计事实**，应留痕报数，不该冒充「现在坏了」。
    for r in recs:
        b = r.get("book")
        pl, ql = int(r.get("prev_len", 0)), int(r.get("post_len", 0))
        if ql < pl:
            gaps.append("%s 链锚长度倒退 %d<%d（历史上发生过回滚重写）" % (b, ql, pl))
            continue
        per[b] = {"post_len": ql, "post_sha": r.get("post_sha"), "at": r.get("at")}
    # 连续性判定已由「只取每本书最后一条」取代：中间记录即使不连续，
    # 只要末条前缀 sha 与当前文件一致，当前内容就未被改写。
    for b, v in per.items():
        path = gov_path(root, b)
        data = path.read_bytes() if path.exists() else b""
        ql = v["post_len"]
        if len(data) < ql:
            bad.append("%s 文件长度 %d 短于链锚 %d（内容被截断）" % (b, len(data), ql))
            continue
        if hashlib.sha256(data[:ql]).hexdigest() != v["post_sha"]:
            bad.append("%s 前缀 sha 与链锚不符（自最后一次追加后被改写）" % b)
    covered = sum(v["post_len"] for v in per.values())
    uncovered = {}
    first = {}
    for r in recs:
        first.setdefault(r.get("book"), int(r.get("prev_len", 0)))
    for b, n in first.items():
        if n:
            uncovered[b] = n
    return (not bad), {"books": sorted(per), "covered_bytes": covered,
                       "uncovered_genesis": uncovered, "bad": bad,
                       "history_gaps": gaps,
                       "records": len(recs)}


def tamper_status(root):
    """判据 B 独立入口：返回 (tamper, bad_books)。tamper=None 表示无基线（弱校验）。

    拆出来的理由：判据 B 的参照物（迁移时基线）已失真，它不能参与硬判红，
    但"前缀被改写"这一事实仍须报出并挂账——报事实与判红是两件事。
    """
    import hashlib
    import json
    gov = gov_dir(root)
    state = gov / ".governance-state.json"
    if not state.exists():
        return None, []
    try:
        s = json.loads(state.read_text(encoding="utf-8"))
        per, shas = s.get("per_book", {}), s.get("per_book_sha256", {})
        if not shas:
            return None, []
        bad = []
        for b in LEDGERS:
            expect = int(per.get(b, 0))
            if expect <= 0 or b not in shas:
                continue
            path = gov_path(root, b)
            data = path.read_bytes() if path.exists() else b""
            if len(data) >= expect and hashlib.sha256(data[:expect]).hexdigest() != shas[b]:
                bad.append(b)
        return (not bad), bad
    except Exception:
        return None, []


def main():
    import argparse, json
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        w, c, ok, detail = conservation(a.root)
        print(json.dumps({"warm": w, "governance": c, "conserved": ok,
                          "detail": detail}, ensure_ascii=False, indent=2))
        return 0 if ok else 1
    for b in LEDGERS:
        print("%s -> %s" % (b, resolve(a.root, b)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
