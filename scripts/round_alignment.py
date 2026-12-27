#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轮次对账（R445）：工作轮（提交标签）与台账认知登记轮的对账判据。

缺陷量：两条轮次编号线分叉而无人知晓。提交标签用「工作轮计数器」（每工作增量＋1，
如 R425→R426→…→R444）；台账认知登记轮经 alloc_round 取号（读台账既有最大轮＋1）。
两线曾同源（同止于 R425），其后提交标签继续递增而台账登记停驻——分叉静默增长＝
回流欠账不可见，JR 覆盖检查与引用指向随之漂移（与 alloc_round.py R39 所载同族）。

对账三角（循 skeleton_reconciliation 范式）：
  期望声明＝工作轮：最新一条带 R 标签的提交之轮号（git log 客观读取，非自报）
  实际比较＝台账登记轮：ledger_paths.latest_titles['L']（台账真值，经 _lp.resolve 定位）
  偏差纠正＝缺口＝工作轮−台账轮＝登记滞后（覆盖缺口）；缺口>0 报登记滞后 WARN 并指向回流正门

R448 判据消解（类别错误纠正——计数差≠欠账数）：
  工作轮（git 计数器，每工作增量＋1）与台账轮（alloc_round 计数器，仅认知登记时＋1）
  是两种粒度的独立计数器，台账登记是工作的真子集——并非每轮工作都产登记级认知。
  故缺口只是欠账的上界（覆盖缺口），非欠账本身；真欠账＝已产未登记的认知，需逐轮
  认知信号方能测（现无信号）。判据诚实报滞后，不把滞后数谎称欠账数，避免误指回流
  射程（代理量≠直接测量量，偏差纠正腿须保留代理的认知地位）。

诚实边界（fail-closed，不假装对齐）：
  · 本判据只测量＋报出分叉，绝不改台账——growth-ledger 是 append-only＋链锚完整性
    （D-257 教训：就地编辑＝截断信号）；实际对账（补登/回流）走 ledger_append 正门
    ＋alloc_round 取号，属回流任务射程，不在本判据内代做。
  · 工作轮不可读（非 git 仓/近期提交无 R 标签）或台账轮不可读＝「不可判」，
    WARN 而非判红，也不谎报对齐。
  · 缺口≤0（台账不落后）＝通过；台账领先工作轮属正常（登记可先行），不报。

用法：
    python round_alignment.py --check      # 对账体检（缺口>0 → WARN）
    python round_alignment.py --selftest   # 反向自证（纯逻辑案，不依赖 git/台账）
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# 工作轮标签：提交标题里的 R<n>。取首个匹配（标题首词即轮号；正文引用如
# 「R410→R443」在标题后段，首个匹配仍是本增量轮号，故取首不取全量 max）。
_WORK_ROUND_RE = re.compile(r"\bR(\d+)\b")


def parse_work_round(subjects):
    """从提交标题序列（新→旧）解析工作轮号。纯函数，selftest 可直测。

    取最新一条含 R 标签者；无任何标签返回 None（不可判，不猜）。
    """
    for s in subjects:
        m = _WORK_ROUND_RE.search(s or "")
        if m:
            return int(m.group(1))
    return None


def reconcile(work, ledger):
    """对账裁定（纯函数）。返回 (status, gap, note)。

    status ∈ {aligned, lag, undetermined}：
      undetermined＝任一侧不可读（None）；
      lag＝工作轮>台账轮（登记滞后/覆盖缺口＝欠账上界）；
      aligned＝缺口≤0（台账不落后，登记先行属正常）。

    R448 判据消解：旧版把缺口>0 判为 debt（回流欠账），将两条独立计数器之差当作
    欠账数。但工作轮（git 计数器）与台账轮（alloc_round 计数器）粒度不同，台账登记
    是工作的真子集——并非每轮工作都产登记级认知。故缺口只是欠账上界，非欠账本身；
    真欠账＝已产未登记的认知，需逐轮认知信号方能测（现无信号）。裁定诚实报 lag，
    不谎称欠账（类别错误消解）。
    """
    if work is None or ledger is None:
        return "undetermined", None, "工作轮=%r 台账轮=%r 任一不可读" % (work, ledger)
    gap = work - ledger
    if gap > 0:
        return "lag", gap, "登记滞后：工作轮 R%d，台账登记轮 R%d，滞后 %d 轮（覆盖缺口＝欠账上界；真欠账＝已产未登记认知，需逐轮认知信号方能测，此处诚实报滞差不谎称欠账数）" % (work, ledger, gap)
    return "aligned", gap, "工作轮 R%d，台账登记轮 R%d：缺口 %d（台账不落后）" % (work, ledger, gap)


def _git(root, *args):
    try:
        out = subprocess.run(["git", "-C", str(root)] + list(args),
                             capture_output=True, text=True, timeout=10,
                             encoding="utf-8", errors="replace")
        if out.returncode == 0:
            return out.stdout
    except Exception:
        pass
    return None


def work_round_from_git(root, depth=20):
    """工作轮：最新 depth 条提交标题里最近一条 R 标签。返回 (num|None, 依据)。"""
    raw = _git(root, "log", "-%d" % depth, "--format=%s")
    if raw is None:
        return None, "git log 不可读（非 git 仓或 git 缺失）"
    subjects = [ln for ln in raw.splitlines() if ln.strip()]
    n = parse_work_round(subjects)
    if n is None:
        return None, "近 %d 条提交无 R 标签" % depth
    return n, "最新带 R 标签提交标题"


def ledger_round(root):
    """台账登记轮：ledger_paths.latest_titles['L']（台账真值）。返回 (num|None, 依据)。"""
    try:
        import ledger_paths as _lp
        t = _lp.latest_titles(root)
        n = t.get("L")
        if n is None:
            return None, "台账无 R 轮标题或不可读"
        return int(n), "ledger_paths.latest_titles['L']"
    except Exception as e:  # noqa: BLE001
        return None, "ledger_paths 不可用：%s" % str(e)[:60]


def check(root):
    """轮次对账体检。返回 (errors, warnings, rows)。缺口>0 → WARN（登记滞后·欠账上界）。"""
    errors, warnings, rows = [], [], []
    w, w_src = work_round_from_git(root)
    l, l_src = ledger_round(root)
    status, gap, note = reconcile(w, l)
    if status == "undetermined":
        warnings.append("轮次对账不可判：%s（工作轮依据：%s；台账轮依据：%s）" % (note, w_src, l_src))
        rows.append({"item": "RND", "level": "体检位", "doc": "不可判",
                     "guard": "WARN（工作轮/台账轮任一不可读，不假装对齐）",
                     "note": "工作轮 %s｜台账轮 %s" % (w, l)})
        return errors, warnings, rows
    if status == "lag":
        warnings.append("轮次分叉（登记滞后·欠账上界）：工作轮 R%d（提交标签），台账认知登记仅至 R%d，滞后 %d 轮——滞后是覆盖缺口（欠账上界）非必为欠账；真欠账＝已产未登记认知；补登走 ledger_append 正门（append-only，勿就地改写）"
                        % (w, l, gap))
        rows.append({"item": "RND", "level": "体检位", "doc": "未通过",
                     "guard": "WARN（工作轮>台账轮＝登记滞后方叉·欠账上界）",
                     "note": "工作轮 R%d(%s)｜台账登记轮 R%d(%s)｜滞后 %d 轮" % (w, w_src, l, l_src, gap)})
    else:
        rows.append({"item": "RND", "level": "体检位", "doc": "通过",
                     "guard": "WARN（工作轮>台账轮＝登记滞后·欠账上界）",
                     "note": "工作轮 R%d(%s)｜台账登记轮 R%d(%s)｜%s" % (w, w_src, l, l_src, note)})
    return errors, warnings, rows


def selftest():
    """反向自证：纯逻辑案（不依赖 git/台账真值）。全过返回 (True, '')。"""
    fails = []

    # 案1 正例：最新提交标题首词即轮号
    if parse_work_round(["R444 框架对账机制增强：护照10模式…", "R443 元骨架…"]) != 444:
        fails.append("案1 工作轮解析应取最新标题 R444")

    # 案2 回退：最新提交无标签→取近序列里最近一条带标签者
    if parse_work_round(["无标签提交（纯 chore）", "R438-fix: 同步 MCP", "R437: …"]) != 438:
        fails.append("案2 应回退取最近带标签提交 R438")

    # 案3 负例：序列全无标签→None（不可判，不猜）
    if parse_work_round(["chore: bump", "docs: 说明"]) is not None:
        fails.append("案3 无标签应返回 None 而非臆造轮号")

    # 案4 标题内多 R 引用：取首个（标题首词＝本增量轮号），非 max
    if parse_work_round(["R443 元骨架 SOP 化：patterns 7→10，R410→R443"]) != 443:
        fails.append("案4 应取标题首个 R443，非正文 R410/max")

    # 案5 对账裁定·滞后：工作轮>台账轮 → lag＋缺口（R448：非 debt）
    st, gap, note5 = reconcile(444, 425)
    if st != "lag" or gap != 19:
        fails.append("案5 (444,425) 应 lag 缺口19，实得 %s/%r" % (st, gap))
    # 案5b 判据消解判别案（R448 核心）：lag 的 note 须含「上界」诚实框定——
    # 若回退为谎称滞后数＝欠账数（类别错误）或丢失代理认知地位标注，本案抓住
    if "上界" not in note5:
        fails.append("案5b lag note 应含「欠账上界」诚实框定（代理≠直接测量）")

    # 案6 对账裁定·对齐：缺口≤0 → aligned（台账领先属正常）
    st2, gap2, _ = reconcile(425, 425)
    st3, gap3, _ = reconcile(420, 425)
    if st2 != "aligned" or st3 != "aligned":
        fails.append("案6 缺口≤0 应 aligned")

    # 案7 对账裁定·不可判：任一侧 None → undetermined
    st4, _, _ = reconcile(None, 425)
    st5, _, _ = reconcile(444, None)
    if st4 != "undetermined" or st5 != "undetermined":
        fails.append("案7 任一侧 None 应 undetermined")

    # 案8 矩阵 item 唯一性（R427 回归 SP-RA-DUP）：本检位用 RND，
    # 不得占用 reduce_audit 的 RA（specimens 按 item 索引，重名即覆盖旧样本期望）
    _root = Path(__file__).resolve().parent.parent
    _, _, _rows = check(_root)
    if not _rows or any(r.get("item") != "RND" for r in _rows):
        fails.append("案8 轮次对账矩阵行 item 应为 RND（不占 RA）")

    if fails:
        return False, "；".join(fails)
    return True, ""


def main(argv):
    if "--selftest" in argv:
        ok, msg = selftest()
        print("selftest:", "PASS" if ok else "FAIL", msg)
        return 0 if ok else 1
    # 默认 --check
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1])
    errors, warnings, rows = check(root)
    for r in rows:
        print("[RND]", r["doc"], "—", r["note"])
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print("check: %d errors / %d warnings" % (len(errors), len(warnings)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
