#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台账统一写入口（R48）：把三本台账的 append 接入 LayerOps 统一鉴权。

R46 只接入了 alloc_round 一处（动词 [alloc]），台账 append 仍是裸写——
这正是"未取号写入"类缺陷的剩余发生地。本模块提供唯一台账写入函数：

  append(root, book, text, token) -> (是否写入, 记录):

统一经 LayerOps.write(L2→L1, verb=ledger_append, token=token) 鉴权留痕：
  - 无有效 token（未取号）→ 拒绝，不写台账；
  - 通过后 append-only 追加到 references/<book>。

既有 bash heredoc 追加方式保留可用（append-only 不改旧行），本模块供
"机制化写入"路径使用；gate 的 LO 位统计动词覆盖，不谎报全覆盖。

边界：不自动从环境猜测 token（那是绕过取号纪律）；调用方须显式传入
由 alloc_round 取得的 token，或由协调层从存活声明注入。
"""
import os, io, sys, argparse, json, re
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parent
VALID_BOOKS = ("growth-ledger.md", "audit-log.md", "joint-reviews.md")

# ---- 号码外键（R138）：台账里出现的每个号，都必须有取号记录 ----
# 为什么不是"事后扫描"：collision_scan 的 unregistered 是**写完之后**才发现的，
# 而事后发现的代价是"已经写进真值"。外键把约束前移到写入点——不允许发生，
# 而不是发生后再报告。这是"唯一入口"与"事后体检"的差别。
# R224 非实例修复：与 alloc_round.KIND_PATTERNS["round"] 同口径收三级标题，
# 否则写入器看不见 `### R###`，会把已占用轮号当新号写进真值（撞号）。
NUM_RE_ROUND = re.compile(r'(?m)^#{2,3}\s*R(\d+)\s*\S')
# R305 非实例修复（残留双源 / 判据量错配）：原正则要求数字后紧跟闭合 `**`，
# 对 R303 起的条目头形态 `**N-290（R305）**`（全角括号后缀在 `**` 内）不命中，
# 号码外键对带后缀条目号静默空转——与取号器 `\bN-(\d+)\b` 宽正则构成
# 「同一物理量两个实现两个读数」（R174 修过 _claimed 的双源，此处是漏网者）。
# 修法：锚定行首条目头（容忍前导空白与 `-`/`*` 项目符号），不再要求闭合 `**`，
# 兼容两代格式：R213 前 `**N-200**（R213-b）`（后缀在外）与 R303 起
# `**N-290（R305）**`（后缀在内）；正文中段交叉引用不再误抓。
NUM_RE_ITEM = re.compile(r'(?m)^[ \t]*(?:[-*][ \t]*)?\*\*([NMDCR])-(\d+)')

# R314-g1 写入口结构守卫（根因修复 R137→G1→R314 第 3 次同族形态）：
# 缺陷量＝「growth-ledger 条目 **X-n（R<m>） 所属轮次 m，在账本中缺行首 ## R<m>
# 标题，或标题被追加在条目之后」。两种后果实测：①R314 漏标题→权威账本
# latest_titles 口径(^#{2,3} R<n>)读到 L=313、gap_probe 连放 G1；②标题补在条目后
# →四步闭环按 ^## R<n> 切块时 R 条落进上一块、误报「R314 无补正回流」。
# 共性＝写入口不保证「写出的东西判据读得到」（R137 段落分隔同构），第 3 次复现
# 按「多次错误必须提级」升为写入口机械守卫，不再逐实例补标题。
# 第一性：在场性剥离（换人写也强制合规）、派生/创作分离（标题是结构、写入器生成，
# 条目正文不动）、fail-closed（写前补，不等 gate 事后报）、射程全集（所有本类条目）、
# 幂等（target/本批已有标题则不补）。世界知识：写入时校验 schema 是数据库/日志
# 写入口的标准职责（write-time invariant），不是事后清洗。
HEAD_R = re.compile(r'(?m)^#{2,3}\s*R(\d+)\b')
# R418 根因修复：原正则要求数字后紧跟 ） ，不匹配实际条目格式 **N-XXX（RXXX·主题）**
# （·主题后缀），致 ensure_round_heading 自动补标题自 R326 停摆、## 标题断档 R408、
# state.json 保鲜与 G10 读断源（轮次记账分叉）。放宽为 （R数字(·任意非）后缀)?） 。
ITEM_ROUND = re.compile(r'(?m)^[ \t]*(?:[-*][ \t]*)?\*\*[NMDCR]-(\d+)（R(\d+)(?:·[^）]*)?）')


def ensure_round_heading(text, target_text):
    """写前结构守卫：本批条目所属轮次缺行首 `## R<m>` 标题则补在文本前。

    只认行首条目头（缩进/`-`/`*` 前缀容忍），正文中间的交叉引用不命中——
    `**见 R-288（R314）**` 带前缀、旧格式 `**R-288**` 无 `（Rm）` 均不误判。
    幂等：target 已有标题或本批自带标题则不补。返回 (new_text, added_rounds)。
    audit-log（## Rn 审计+无条目头）、joint-reviews（## JR-n+螺旋块）天然不命中。
    """
    items = {int(m) for _n, m in ITEM_ROUND.findall(text)}
    if not items:
        return text, []
    have = {int(x) for x in HEAD_R.findall(target_text or "")}
    have |= {int(x) for x in HEAD_R.findall(text)}
    missing = sorted(items - have)
    if not missing:
        return text, []
    head = "\n".join("## R%d 认知登记（写入器自动补标题）" % m for m in missing)
    return head + "\n\n" + text + "\n", missing


def _backfill_round_allocs(root, rounds):
    """R418 非实例修复：写入口保证「标题在 ⇒ alloc 在」一致性。

    ensure_round_heading 是写前结构守卫（补缺失 ## R<m> 标题，但不取号），
    collision_scan 要求轮次标题有注册表 alloc 事件（G31 硬判红）。两者脱钩
    => 手写轮次号无 alloc => G31 硬判红（R418 暴露：ITEM_ROUND 修复恢复
    补标题后，R410 起手写轮次号未取号的存量漂移显形）。

    写入口对补完的轮次同步补 alloc 事件（显式兜底补录）：
    - 轮次号取标题号（手写现实；不走 alloc_round max+1——标题已在
      fresh_ids 中，max+1 会发错号）。
    - note 字段显式标「writer-backfill」（区别于正常轮开取号，非静默）。
    - 这是兜底；正路仍是轮开 alloc_round.alloc kind='round'；
      取号缺位的根因仍需流程纪律（见台账 reflow 观察点）。
    """
    if not rounds:
        return
    import alloc_round as _ar
    existing = set()
    try:
        for ev in _ar.read_events(root):
            if ev.get("event") == "alloc" and ev.get("kind") == "round":
                try:
                    existing.add(int(ev["num"]))
                except Exception:
                    pass
    except Exception:
        pass
    import uuid
    import time
    import os as _os
    from datetime import datetime
    for m in rounds:
        m = int(m)
        if m in existing:
            continue
        _ar.append_event(root, {
            "kind": "round", "num": m,
            "domain": _ar.DEFAULT_DOMAIN,
            "ts": time.time(),
            "time": datetime.now().isoformat(timespec="seconds"),
            "session": _os.environ.get("WB_SESSION_ID", ""),
            "pid": _os.getpid(),
            "token": uuid.uuid4().hex[:8],
            "event": "alloc",
            "note": "writer-backfill",
        })


def _claimed(root):
    """号的全集 → {(kind, num)}。

    R174 修正（撞号事故）：本函数原只读 `archive/.claims/allocations.jsonl`，
    而取号器 `alloc_round.fresh_ids()` 读的是「台账文本 ∪ 注册表 ∪ 声明」。
    同一物理量（"下一个可用号"）因此有**两个实现、两个读数**：写入器认为
    N 的下一个号是 119，而台账正文已用到 N-135；于是 119 被判"可发"，
    写入后即与已存在的 N-119 撞号。

    修法不是把两个数对齐，而是**消灭第二个实现**：直接复用取号器的
    `fresh_ids()`。写入器不再自己扫，只消费取号器的结论。
    """
    sys.path.insert(0, str(SCRIPT_DIR))
    import alloc_round as _ar
    out = set()
    for kind in _ar.KIND_PATTERNS:
        try:
            ids, _w = _ar.fresh_ids(Path(root), kind, 7200)
        except Exception:
            continue
        out |= {(kind, int(n)) for n in ids}
    return out


def _numbers_in(text):
    """台账文本里声称的号：[(kind, num, label)]。"""
    want = []
    for m in NUM_RE_ROUND.finditer(text):
        want.append(("round", int(m.group(1)), "R%s" % m.group(1)))
    for m in NUM_RE_ITEM.finditer(text):
        want.append((m.group(1), int(m.group(2)), "%s-%s" % (m.group(1), m.group(2))))
    return want


def _next_num(have, kind):
    nums = [n for k, n in have if k == kind]
    return (max(nums) + 1) if nums else 1


def _read_target(p):
    """读取目标台账现状；不存在视为空。用于**重号**判定（见 check_numbers）。"""
    try:
        p = Path(p)
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        pass
    return ""


def check_numbers(root, text, auto_claim=True, target_text=None):
    """外键校验并（可选）补取号。返回 (issues, claimed_now)。

    规则：
      号在**目标台账**已出现 → 拒绝（重号）。append-only 台账里一个号只能有一条，
                              复用号等于让两条不同事实共用一个身份，事后无法引用。
      号在号全集（取号器视角）→ 放行
      号不在全集且是下一个号   → 自动补取（连续号，说明只是漏了取号动作）
      号不在全集且跳号        → 拒绝。跳号意味着这个号不是取号器发的，
                              要么是伪造，要么是手改；两者都不能进真值。
    """
    have = _claimed(root)
    dup = {(k, n) for k, n, _l in _numbers_in(target_text or "")}
    issues, claimed = [], []
    for kind, num, label in _numbers_in(text):
        if (kind, num) in dup:
            issues.append("%s 在目标台账中已存在：重号（一个号只能登记一条事实）" % label)
            continue
        if (kind, num) in have:
            continue
        nxt = _next_num(have, kind)
        if num != nxt:
            issues.append("%s 不在取号账本，且非下一个可用号（下一个 %s-%d）：跳号即伪造"
                          % (label, kind, nxt))
            continue
        if not auto_claim:
            issues.append("%s 未取号（须先 alloc_round --kind %s）" % (label, kind))
            continue
        try:
            sys.path.insert(0, str(SCRIPT_DIR))
            import alloc_round as _ar
            got, _w = _ar.alloc(Path(root), kind, 7200, session="ledger_append-auto",
                                domain=os.environ.get("WB_COGNITION_DOMAIN", _ar.DEFAULT_DOMAIN))
            # R174 修正：原代码丢弃 alloc 的返回值，直接把**文本里声称的号**记入 have。
            # 若取号器实发号与此不同（它读的是"台账文本 ∪ 注册表"，写入口读的是
            # 另一套视野），注册表记 A、台账写 B，两源从此永久分叉——本仓实测
            # 台账已到 N-135 而注册表只到 N-118，正是这样积出来的。
            # 故取号后必须比对实发号；不等即拒绝，不容"注册表抹平"。
            if int(got) != int(num):
                issues.append("%s 声称号与取号器实发号不一致（实发 %s）：拒绝"
                              % (label, got))
                continue
            have.add((kind, num))
            claimed.append(label)
        except Exception as _e:
            issues.append("%s 自动取号失败：%s" % (label, str(_e)[:60]))
    return issues, claimed


# ---------------- 归因四要素：入口强制（R153） ----------------
# 载体律的落地：D 类缺陷条目必须在**写入口**就带齐四要素，而不是事后抽查存量。
# 事后检查存量 = 在场依赖（谁记得查谁查）；入口校验 = 换人执行结果一样。
# 四要素取自 H-0424（既有），键名由 index 的 attribution_schema 定义。
ATTR_PATTERNS = {
    "defect_carrier": (r"载体", r"判据测的是", r"实际测", r"缺陷量"),
    "evidence_carrier": (r"证据", r"实测", r"样本", r"复现"),
    "fix_operator": (r"修复", r"改", r"拆", r"换", r"补"),
    "layer": (r"L[0-3]", r"层", r"空间"),
}
D_LINE = re.compile(r"^\s*[-*]?\s*\*\*D[-（(]")


def iter_d_entries(text):
    """D 条目的**唯一切分实现**：产出 (首行, 整条合并文本)。

    切分必须只有一份：此前写入口按"行"、盘点器按"行"，两处都错成
    只查首行，于是合规率永远 0（真合规被误报）。而两个实现同时错同一个地方，
    是"判据双源"的典型形态——修一处另一处继续错，且没人知道该信哪个。
    """
    lines = (text or "").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not D_LINE.match(ln):
            i += 1
            continue
        block = [ln]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if (not nxt.strip()) or re.match(r"^\s*[-*]\s", nxt) or nxt.startswith("#"):
                break
            block.append(nxt)
            i += 1
        yield ln, " ".join(block)


def check_attribution(text):
    """对每个 D 条目做四要素齐全性校验。返回 (ok, issues)。

    只查 D 类：N/M/C/R 各有五类生长律的形态要求，归因四要素是**缺陷**专属，
    对其它类强加即判据量错位（M1）。
    """
    issues = []
    for head, joined in iter_d_entries(text):
        miss = [k for k, pats in ATTR_PATTERNS.items()
                if not any(re.search(pat, joined) for pat in pats)]
        if miss:
            issues.append("D 条目缺归因要素 %s：%s" % ("/".join(miss), head.strip()[:70]))
    return (not issues), issues


# ---------------- JR 三问齐全性：入口强制（R37） ----------------
# R37 实测：JR-158 上一轮只写「螺旋三问/收敛判定」，漏 cognition_gate 必需的
# 精确 token「螺旋判定」，写入口放行、下一轮 gate 才报 E3——缺陷直到跨轮才暴露。
# 与 D 类归因四要素同构：四要素在入口强制，JR 三问token却在事后抽查，不对称。
# 修法=入口也强制，且**委托 cognition_gate.check_joint_reviews 单一真源**，
# 不在本文件重实现 token 表/三问计数——重实现就是判据双源（本仓三处前科）。
def check_jr_blocks(text):
    """对 JR 块做三问齐全性校验。返回 (ok, issues)。

    传空 audit_log_text：本函数只校验**本次写入的块**自身是否齐全，
    不做"轮次覆盖全部 R 轮"的全仓对账（那是 gate 全量跑的职责，写入时尚未同步）。
    """
    try:
        sys.path.insert(0, str(SCRIPT_DIR))
        import cognition_gate as _gate
        errs, _rows = _gate.check_joint_reviews(text, audit_log_text="")
    except Exception as _e:  # noqa: BLE001
        # 判据不可执行 → fail-closed：宁可拒写，不可放行一个未校验的 JR 块。
        return False, ["JR 校验不可执行（fail-closed）：%s" % str(_e)[:80]]
    return (not errs), list(errs)


# R474 非实例修复：锚点格式校验（M-299 半角括号事故根因）。
# 锚点行必须全角（R数字）：reflow_guard.ANCHOR_RE／ledger_append.ITEM_ROUND／
# 自反闭环审计都认全角。半角 ( 写进去则 parse_entries 不可见、写入器不识别
# 归属轮次不补标题、审计无法计入——「写了等于没写」（R137 同构）。
# 靶向判别：锚点号后紧跟半角 (R数字 必错（正确态全角（·旧式 **N-200**（R 中间
# 隔 ** 不误报·(重要) 等正常引用无 R数字 不误报）。
BAD_ANCHOR_RE = re.compile(
    r'^[ \t]*(?:[-*][ \t]*)?\*\*(?:声明补正·|声明更正·)?[NMDCR]-\d+[ \t]*\(R\d'
)


def check_anchor_format(text):
    """校验锚点行用全角（R数字）。返回 (ok, issues)。fail-closed：写前即拒。"""
    issues = []
    for ln in text.splitlines():
        if BAD_ANCHOR_RE.match(ln):
            issues.append("锚点行用半角括号（应全角（R数字））：%s — "                          "半角使 parse_entries/审计全不可见，拒写" % ln.strip()[:60])
    return (not issues), issues


def append(root, book, text, token, actor="ledger_append", root_layer="L2",
           auto_claim=True):
    """经 LayerOps 鉴权 + 号码外键后 append-only 追加台账。返回 (是否写入, rec)。"""
    root = Path(root)
    if book not in VALID_BOOKS:
        return False, {"status": "REJECTED", "issues": ["未知台账：%s" % book]}
    sys.path.insert(0, str(SCRIPT_DIR))
    _attr_ok, _attr_issues = check_attribution(text)
    if not _attr_ok:
        return False, {"issues": _attr_issues}
    # R474：锚点格式校验（M-299 半角括号事故根因）——fail-closed 写前即拒，
    # 不等门禁事后报（半角锚点全机制不可见＝写了等于没写）。
    _fmt_ok, _fmt_issues = check_anchor_format(text)
    if not _fmt_ok:
        return False, {"status": "REJECTED", "issues": _fmt_issues}
    # R37：JR 块与 D 类同构——内容齐全性在写入口强制（委托 gate 判据，零双源）。
    # 缺「螺旋判定/收敛判定」或三问未逐条作答的块在入口即拒，不等下一轮 gate 报 E3。
    if book == "joint-reviews.md":
        _jr_ok, _jr_issues = check_jr_blocks(text)
        if not _jr_ok:
            return False, {"issues": _jr_issues}
    from layer_ops import write as _write
    from ledger_paths import resolve as _resolve
    ok, rec = _write(
        actor, root_layer, "L1", "ledger_append",
        {"book": book, "bytes": len(text.encode("utf-8"))},
        root=root, token=token)
    if not ok:
        return False, rec
    # 号码外键：鉴权过了不等于号是真的。token 是"存活声明"，与具体号无关，
    # 所以它能防"未授权写入"，防不了"绕过取号器自己写号"。
    nissue, nclaimed = check_numbers(root, text, auto_claim=auto_claim,
                                     target_text=_read_target(_resolve(root, book)))
    if nissue:
        return False, {"status": "REJECTED", "issues": nissue, "claimed": nclaimed}
    rec = dict(rec or {})
    if nclaimed:
        rec["auto_claimed"] = nclaimed
    # R50：真值写治理账本；暖层指针不得直接追加（否则又成治理增量推高 REF）。
    target = _resolve(root, book)
    target.parent.mkdir(parents=True, exist_ok=True)
    # R314-g1 写入口结构守卫：在号码外键校验之后补标题（补的 ## R<m> 不喂给
    # check_numbers，避免被当成新 round 号误判跳号——条目所属轮次派生自已校验的
    # 条目正文，安全）。只影响最终落盘文本与链锚（链锚按最终字节算，天然准确）。
    text, _heads_added = ensure_round_heading(text, _read_target(target))
    if _heads_added:
        rec["round_headings_added"] = _heads_added
        # R418 非实例修复：写入口保证「标题在 ⇒ alloc 在」一致性——补完的轮次
        # 同步补 alloc 事件，避免 collision_scan G31 硬判红（详见
        # _backfill_round_allocs 注释；正路仍是轮开取号，兜底非静默）。
        _backfill_round_allocs(root, _heads_added)
    # R137：追加前必须保证段落分隔。首版直接 fh.write(text)，于是
    # 「…E2。## R137 实跑登记」粘在上一行末尾——段头不在行首，
    # check_growth_escalation 的 ^## 正则认不出，台账写了但门禁读不到。
    # 写入器自己制造"写了等于没写"，与"载体存在但内容不在"是同一种错。
    sep = ""
    try:
        if target.exists() and target.stat().st_size:
            with io.open(str(target), encoding="utf-8", errors="replace") as _r:
                _r.seek(0, 2)
                _r.seek(max(0, _r.tell() - 2))
                tail = _r.read()
            if not tail.endswith("\n\n"):
                sep = "\n" if tail.endswith("\n") else "\n\n"
    except Exception:
        sep = ""
    import hashlib
    _pre = target.read_bytes() if target.exists() else b""
    _prev_len, _prev_sha = len(_pre), hashlib.sha256(_pre).hexdigest()
    fd = os.open(str(target), os.O_CREAT | os.O_WRONLY | os.O_APPEND)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(sep + text)
    # 追加即记链锚（R153）：此后完整性由**链**保证，不再依赖"迁移时自报的基线"。
    # 链锚只用前后长度与 sha，不假设文件从空开始 —— 故 genesis 之前的内容
    # 如实标为"未被链覆盖"（UNPROVEN），不冒充已校验。
    _post = target.read_bytes()
    _chain = target.parent / ".append-chain.jsonl"
    _rec = {"book": book, "at": __import__("time").strftime("%Y-%m-%dT%H:%M:%S"),
            "prev_len": _prev_len, "prev_sha": _prev_sha,
            "post_len": len(_post), "post_sha": hashlib.sha256(_post).hexdigest(),
            "actor": actor}
    with io.open(str(_chain), "a", encoding="utf-8") as ch:
        ch.write(json.dumps(_rec, ensure_ascii=False) + "\n")
    return True, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--book", required=True, choices=VALID_BOOKS)
    ap.add_argument("--token", default="", help="alloc_round 取得的 token（必填才放行）")
    ap.add_argument("--text", default="", help="待追加文本；空则从 stdin 读")
    a = ap.parse_args()
    text = a.text or sys.stdin.read()
    ok, rec = append(a.root, a.book, text, a.token)
    print("ledger_append: %s %s" % ("OK" if ok else "REJECTED", rec.get("issues") or rec.get("verb")))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
