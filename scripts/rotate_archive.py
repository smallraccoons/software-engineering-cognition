#!/usr/bin/env python3
"""rotate_archive.py — 认知日志轮转执行器（R24 裁定建立）

来源与复用判定（R24，E3 实读）：
  - 游戏域 R193：摘要层滚动窗口（最近 20 版）/ 归档层不删只迁 / 索引层编号唯一。
  - 游戏域 R194：迁移前后字节守恒（源文件减少 = 目标文件增加），删除不可逆。
  - 游戏实践日志 2026-08 首行声称「治理脚本自动归档」，但全仓扫描**无对应脚本**
    （audit_cognition_spiral.py 是检测器，不是执行器）——故无代码轮子可搬，
    本脚本是认知机制（R193/R194）的软件域落地，不是复制游戏代码。

共性/个性（复用判定）：
  共性 = 按标题切块 + 保留最近 K 轮 + 不删只迁 + 字节守恒 + 索引唯一。
  个性 = ① 切块锚点：游戏按 v1.2.x，本插件按 R<n>/JR-n；
         ② 格式：游戏是 md 表格，本插件是标题块 + 中文正文；
         ③ gate 依赖：本插件 gate 硬依赖 R1/R4 等 token，游戏无此约束；
         ④ 触发量：R24 按轮数 K=5 触发，曾否决 160K 百分比（原创推导无源）；
            R33 用户 R2 裁定采纳游戏 R359「80% 前置预算」→ 现为 K=5 OR
            REF>160K(余量<20%) 双触发，两判据正交（轮数管时效、字节管容量）。

安全约束：
  - 默认 dry-run；--apply 才写盘。
  - 硬锚点：含 gate 唯一 token 的块 + 最近 K 轮，永不迁出。
  - R194 字节守恒：迁出块字节之和 == 冷存新增字节，否则中止。
  - gate 复跑：apply 后若 cognition_gate.py 判红，全量回滚（备份在 archive/.rollback/）。
  - 只迁不删：温层原位留一行指针（含轮号 + 冷存路径 + 字节数），原文完整存入冷存。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFS = ROOT / "references"
ARCHIVE = ROOT / "archive"
GATE = HERE / "cognition_gate.py"
sys.path.insert(0, str(HERE))
import ledger_paths as _lp  # noqa: E402


def _externalized(root, fname):
    """R50：治理账本已外置则退出容量轮转（暖层仅指针，无块可迁）。"""
    try:
        return _lp.resolve(root, fname) == _lp.gov_path(root, fname)
    except Exception:
        return False

HEAD_RE = r"^##\s*(R\d+|JR-\d+)\b"
TARGETS = ("audit-log.md", "growth-ledger.md", "joint-reviews.md")

# R169：轮转的射程从「3 本治理账本」扩到「references 下的知识卷」。
#
# 缺陷：原实现只认三种文件名 + 标题以 `R<n>` 开头的块。而知识卷的轮次节标题是
# `## 八、R151 实测回填…`（轮号在中段），执行器**看不见**它 —— 这才是"轮转目标
# 须人裁定"的技术成因：不是人该裁定，是尺子看不到可测的块。
#
# 判定（可测即派生）：标题里**任一位置**出现 `R<三位数>` ⇒ 轮次块；没有 ⇒ 理论块。
# 深度（不可测，须声明）：卷的轮次节占比 > hoard_share_pct ⇒ 该卷在兼当日志
# ⇒ 轮次块整体迁出；否则保留最近 keep_recent 轮。阈值与深度都写在
# `scripts/.rotate-policy.json`（人在纸面上声明一次，可审），执行器只读数。
POLICY_NAME = ".rotate-policy.json"
ROUND_IN_HEAD = re.compile(r"\bR(\d{3})\b")
DOC_HEAD = re.compile(r"^## (.+)$", re.M)


def policy():
    try:
        return json.loads((HERE / POLICY_NAME).read_text(encoding="utf-8"))
    except Exception:
        return {"keep_recent": 2, "hoard_share_pct": 60.0}


def split_doc(text):
    """知识卷切块：按 `## ` 切，块身份＝标题原文（同轮可多节，轮号不唯一）。"""
    heads = list(DOC_HEAD.finditer(text))
    if not heads:
        return text, []
    blocks = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        seg = text[h.start():end]
        title = h.group(1).strip()
        if "[已归档]" in title:      # 幂等：指针块不得再次迁出
            continue
        m = ROUND_IN_HEAD.search(title)
        blocks.append({"id": title, "title": title, "text": seg,
                       "round": int(m.group(1)) if m else None})
    return text[:heads[0].start()], blocks


def _report_round(name):
    """R381：轮次报告文件名自带 -R###（如 96-R376…）；正文节标题常为「1./2.」无 R 号。"""
    m = re.search(r"-R(\d{3})(?!\d)", name)
    return int(m.group(1)) if m else None


def plan_doc(path, pol, current_round=None):
    """知识卷的轮转计划；不满足触发条件返回 None（未越阈＝不是缺陷）。

    R381：补齐“轮次报告”出口——文件名带 -R### 的旧报告整篇按轮次块迁出（保留当前轮与前一轮=keep_recent 窗口）。
    旧实现只认标题带 R### 的节，导致 78–98 等轮次报告全被当理论锚点永久留在暖层（~130KB不得迁），
    是 R379/R380 容量反复贴线的结构性原因。纯理论文档（文件名/标题均无轮次）仍永不迁出。
    """
    text = path.read_text(encoding="utf-8")
    preamble, blocks = split_doc(text)
    fn_round = _report_round(path.name)
    keep_recent = int(pol.get("keep_recent", 2))
    if fn_round is not None and current_round is not None:
        cutoff = current_round - keep_recent + 1  # 保留当前轮与最近 keep_recent-1 轮
        if fn_round >= cutoff:
            return None  # 近窗口报告保持暖层可读
        # R466 外科修复：仅当全文没有任何显式轮号节（纯轮次报告）时才回填轮号；
        # 已含显式轮号节的知识卷/活SOP，其无轮号节＝核心锚（定义/边界/纪律），
        # 不得回填文件名轮号——否则核心节被当旧轮整篇迁出，把活SOP打碎
        # （references/120 的一～八节险些因此全迁）。纯报告（R381）行为不变。
        # R492 补该修复的洞：split_doc 跳过 [已归档] 桩块——活SOP 的轮次节一旦
        # 全部迁出（只剩桩），在回填逻辑眼里就成了「纯报告」，核心节被当旧轮
        # 整篇迁出（120 的一～八节含 §三 118 对照锚声明实测中招，副本试迁
        # SR-LMA 判孤悬对照锚）。有桩＝轮次节曾存在且已迁＝非纯报告，不回填。
        # 纯报告全有全无（所有块共享 fn_round，要么全迁要么不迁），本条件不影响
        # R381 行为；方向 fail-closed：带桩文档永不按纯报告整篇迁。
        if (not any(b["round"] is not None for b in blocks)
                and "[已归档]" not in text):
            for b in blocks:
                if b["round"] is None:
                    b["round"] = fn_round
        rnd = [b for b in blocks if b["round"]]
        if not rnd:
            return None
        total = len(text.encode("utf-8"))
        rbytes = sum(len(b["text"].encode("utf-8")) for b in rnd)
        share = rbytes * 100.0 / total if total else 0.0
        keep_rounds = {b["round"] for b in rnd if b["round"] >= cutoff}
        move = [b for b in rnd if b["round"] < cutoff]
        if not move:
            return None
        return {"fname": path.name, "path": path, "text": text, "preamble": preamble,
                "blocks": blocks, "keep_ids": keep_rounds,
                "move": move, "anchor": [b for b in blocks if b not in move],
                "kind": "doc", "round_share": round(share, 1), "keep": len(keep_rounds),
                "rounds": sorted({b["round"] for b in rnd}), "mode": "round_report",
                "report_round": fn_round, "cutoff": cutoff}
    rnd = [b for b in blocks if b["round"]]
    if not rnd:
        return None
    total = len(text.encode("utf-8"))
    rbytes = sum(len(b["text"].encode("utf-8")) for b in rnd)
    share = rbytes * 100.0 / total if total else 0.0
    keep = 0 if share > float(pol.get("hoard_share_pct", 60.0)) \
        else int(pol.get("keep_recent", 2))
    rounds = sorted({b["round"] for b in rnd})
    keep_rounds = set(rounds[-keep:]) if keep > 0 else set()
    move = [b for b in rnd if b["round"] not in keep_rounds]
    if not move:
        return None
    return {"fname": path.name, "path": path, "text": text, "preamble": preamble,
            "blocks": blocks, "keep_ids": keep_rounds,
            "move": move, "anchor": [b for b in blocks if b not in move],
            "kind": "doc", "round_share": round(share, 1), "keep": keep,
            "rounds": rounds}

# gate 硬依赖（与 cognition_gate.py 常量同步；改常量须同步此处，负向样本会验）
AUDIT_UNIQUE = ("不能自主触发", "何时可重新考虑")
AUDIT_HISTORICAL = ("R3", "R4", "R7", "R8", "R9", "名义")
HISTORICAL_TOKENS = ("append-only", "MANUAL", "待人工确认", "不自评满格")
JR_REQUIRED = ("螺旋三问", "1.", "2.", "3.", "螺旋判定", "收敛判定", "未收敛")
GL_STRUCT = ("**N 新增**", "### N 新增", "**M 归并**", "### M 归并",
             "**D 消融**", "### D 消融", "**C 修正**", "### C 修正",
             "**R 失败回流**", "### R 失败回流",
             "自动的部分", "不自动的部分", "不自计时")


def split_blocks(text):
    heads = list(re.finditer(HEAD_RE, text, re.M))
    if not heads:
        return text, []
    preamble_end = heads[0].start()
    blocks = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        segment = text[h.start():end]
        # 幂等：已归档块的首行形如「## R10（已归档，见 …）」，其内容只是索引指针，
        # 不得再次当作可迁块（否则每次 apply 都重复迁移同一指针）。
        first_line = segment.split("\n", 1)[0]
        if "已归档" in first_line:
            continue
        blocks.append({"id": h.group(1), "text": segment})
    return text[:preamble_end], blocks


def round_key(block_id):
    m = re.match(r"(?:JR-)?R?(\d+)", block_id)
    return int(m.group(1)) if m else 0


def global_token_cover(fname, blocks, keep_ids):
    """R32 判据量对齐：gate 对 audit-log 的 token 检查是**全文级**
    (`token not in text`)，执行器却按块级 `t in body` 判锚点，导致 16/16
    全锁死、轮转失效。改为全文最小覆盖：每个 gate 必需 token 只需保留
    最后一个承载块（最近轮），另加 R1 硬锚点与最近 K 轮。
    JR 是逐块检查（每个 JR 段都必须有三问），保持逐块锚定，不适用本函数。
    """
    if fname != "audit-log.md":
        return None
    toks = AUDIT_UNIQUE + AUDIT_HISTORICAL + HISTORICAL_TOKENS
    need = set(keep_ids) | {"R1"}
    for t in toks:
        hits = [b for b in blocks if t in b["text"]]
        if hits:
            need.add(max(hits, key=lambda b: round_key(b["id"]))["id"])
    return need


def is_anchor(fname, block, keep_ids, all_text, cover_ids=None):
    bid = block["id"]
    if bid in keep_ids:
        return True
    body = block["text"]
    if fname == "audit-log.md":
        # 全文级 token 检查 → 全文最小覆盖集；不再逐块命中即锁死
        return bid in (cover_ids or set())
    if fname == "growth-ledger.md":
        if any(t in body for t in GL_STRUCT):
            return True
    if fname == "joint-reviews.md":
        # R36 同类边界修复：原「逐块含 JR 必需 token 即锚定」使 20/20 全锁死
        # （每条 JR 都有三问/收敛判定），执行器形同虚设。改为只锚定最近 K 轮；
        # 迁出块在暖层留「摘要指针 + 冷存原文」，`cognition_gate.check_joint_reviews`
        # 对归档块追加 `_cold_jr_verify`——校验冷存原文确有完整三问，
        # 判据从「暖层字面在场」升级为「冷存可解析且原文在场」，不是放宽。
        return False
    return False


def plan(root, keep):
    refs = root / "references"
    result = []
    for fname in TARGETS:
        if _externalized(root, fname):
            continue
        p = refs / fname
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        preamble, blocks = split_blocks(text)
        if not blocks:
            continue
        ordered = sorted(blocks, key=lambda b: (round_key(b["id"]), b["id"]))
        keep_ids = {b["id"] for b in ordered[-keep:]} if keep > 0 else set()
        cover_ids = global_token_cover(fname, blocks, keep_ids)
        move, anchor = [], []
        for b in blocks:
            (anchor if is_anchor(fname, b, keep_ids, text, cover_ids) else move).append(b)
        if move:
            result.append({"fname": fname, "path": p, "text": text,
                           "preamble": preamble, "blocks": blocks,
                           "keep_ids": keep_ids, "move": move, "anchor": anchor,
                           "kind": "ledger"})
    # R169：知识卷。未越阈的卷不进计划（不是缺陷，是还没到该收束的时候）。
    pol = policy()
    # R381：当前轮用于轮次报告窗口（当前轮+前一轮保留暖层；更旧报告才迁出）。
    cur_round = None
    try:
        st = json.loads((root / "state.json").read_text(encoding="utf-8"))
        mm = re.match(r"^R(\d+)$", str(st.get("round") or ""))
        cur_round = int(mm.group(1)) if mm else None
    except (OSError, ValueError):
        cur_round = None
    # R392：被pin/自动再晋升的文档免轮转（否则刚回热就被下一轮重新归档，再晋升形同虚设）。
    try:
        import ref_lifecycle as _rlc
        pinned = _rlc.pinned_docs(root)
    except Exception:
        pinned = set()
    for p in sorted(refs.glob("*.md")):
        if p.name in TARGETS or p.name in pinned:
            continue
        pl = plan_doc(p, pol, current_round=cur_round)
        if pl:
            result.append(pl)
    return result


def print_plan(plans, keep):
    print("轮转计划（dry-run）")
    print("=" * 72)
    for pl in plans:
        mv = sum(len(b["text"].encode("utf-8")) for b in pl["move"])
        if pl.get("kind") == "doc":
            print("\n{}（知识卷：轮次节 {:.1f}% → 保留 {} 轮）".format(
                pl["fname"], pl["round_share"], pl["keep"]))
        else:
            print("\n{}".format(pl["fname"]))
        print("  块总数 {} / 保留 {} / 迁出 {} / 迁出字节 {}".format(
            len(pl["blocks"]), len(pl["anchor"]), len(pl["move"]), mv))
        print("  迁出：{}".format(
            ", ".join((b.get("title") or b["id"]) for b in pl["move"]) or "（无）"))
    print("\n注：dry-run 不写盘；apply 前跑 gate，守恒失败或 gate 判红均回滚。")


GATE_TIMEOUT = 900


def run_gate(root, timeout=None):
    """跑门禁，返回 (rc, blob)。

    R169：原实现写死 `timeout=60`。门禁要跑 PORT/PKA 自证（复制 13 MB 副本再跑），
    冷缓存/杀软扫描下单次可到 60 s 以上——超时被 `except` 吞成 rc=2，
    报告上与"门禁判红"同形，于是 apply **因为环境慢而回滚**（实测两次）。
    与 R167 的样本预算同一缺陷：**绝对时间不是判据**。
    故：①预算放宽到 300 s（等待时间不是断言）；②超时与判红分型——
    超时返回 rc=None + 明确原因，调用方据此说"环境未给出证据"，不得说"判红"；
    ③超时后热跑一次再判（冷副本首扫只发生一次），仍超时才放弃。
    """
    cmd = [sys.executable, str(GATE), "--root", str(root), "--json"]
    t = timeout or GATE_TIMEOUT
    for attempt in (1, 2):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=t)
            return r.returncode, r.stdout
        except subprocess.TimeoutExpired as exc:
            if attempt == 2:
                return None, "门禁超时（%ss×2，环境未给出证据）：%s" % (t, str(exc)[:80])
            continue
        except Exception as exc:
            return 2, str(exc)
    return None, "门禁未返回"


# R494 非实例修复（轮转门禁自阻塞豁免）：gate 判红含 references 尺寸族——轮转
# 正是此族的疗法（块迁冷存、暖层留指针、尺寸净下降、守恒式保证不丢数据）。
# 旧实现「判红即拒/即回滚」等于用要治的病禁止治病的动作（R466 实测 42 轮
# 无一次成功轮转）。豁免窄域：全部错误属尺寸族（含 PORT/PKA 隔离副本同源
# 镜像与聚合）才豁免；混入任何未知形态不豁免（fail-closed 默认）。
_SIZE_EXPLICIT_RES = re.compile(r"references 总量 \d+ > 硬线")
_SIZE_FAMILY_RES = (
    _SIZE_EXPLICIT_RES,                                  # 直连＋PORT 隔离副本镜像
    re.compile(r"隔离副本另有 \d+ 项缺口"),               # PORT 聚合（副本跑同一 gate，同源红）
    re.compile(r"初始化后仍有缺口.*references 总量"),     # PKA 镜像（首条为尺寸族）
)


def _size_family_only(errors):
    """纯函数：gate 错误是否全属 references 尺寸族。空列→False（gate 通过时无需豁免）。

    另须至少一条显式尺寸族错误（含「references 总量 N > 硬线 M」）：聚合计数只是
    同源镜像，须由显式条目锚定才可整体可信，防「纯聚合列」被整体豁免。
    """
    if not errors:
        return False
    has_explicit = False
    for e in errors:
        s = e if isinstance(e, str) else str(e.get("m") or e.get("msg") or e.get("k") or "")
        if not any(rx.search(s) for rx in _SIZE_FAMILY_RES):
            return False
        if _SIZE_EXPLICIT_RES.search(s):
            has_explicit = True
    return has_explicit


def _refs_total(root):
    """references 顶层 *.md 总字节（与 gate check_references_budget 同口径）。"""
    try:
        return sum(len(p.read_bytes()) for p in (Path(root) / "references").glob("*.md"))
    except OSError:
        return -1


def _keep_despite_red(conserved, t_before, t_after, errors):
    """纯函数：迁移后判红的保留条件（R494 死锁 b 修复）。

    三条件全满足才保留迁移：守恒通过（不丢数据）＋ references 尺寸实降（方向
    正确）＋ 剩余判红全为尺寸族（轮转在政策约束内无法一次治愈的残红，属用户
    裁定域：升硬线/整卷冷迁/内容归并）。任一不满足→照旧全量回滚。
    t<0 为不可读，一律不保留（fail-closed）。
    """
    if not conserved or t_before < 0 or t_after < 0:
        return False
    if t_after >= t_before:
        return False
    return _size_family_only(errors)


def _slug(title, docnum, rnd):
    """冷存块文件名：文档号 + 轮号 + 标题去编号后的前若干字。

    命名不用位置（`§八` 会随编辑漂移），也不用序号（同轮可多节、序不稳定）；
    用「文档号 + 轮号 + 标题」——三者都在原文里，且人的检索习惯也是这三者。
    """
    t = re.sub(r"^\s*(?:[一二三四五六七八九十]+[、.]|\d+[.、])\s*", "", title or "")
    t = re.sub(r"[（(][^）)]*[）)]", "", t)
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "-", t).strip("-")
    return "%s-R%s-%s.md" % (docnum, rnd, (t[:18] or "节").rstrip("-"))


def apply_doc_plans(plans, root):
    """知识卷：一块一文（`archive/cold/`），温层留标题指针。

    返回 (moved, colder_bytes, created, backups, ptr_lines)；命名冲突且内容不同
    时返回 (None, None, None, None, None)，由调用方中止（fail-closed）。
    colder_bytes 统计的是**冷存里这些块的字节**（含幂等复用的既有文件），
    因为守恒的物理量是"原文都在冷存"，不是"本次写了多少"。
    """
    cold_dir = root / "archive" / "cold"
    cold_dir.mkdir(parents=True, exist_ok=True)
    moved = colder = 0
    created, ptr_lines, backups = [], [], {}
    for pl in plans:
        backups[pl["fname"]] = pl["path"].read_bytes()
        docnum = re.match(r"(\d+)", pl["fname"])
        docnum = docnum.group(1) if docnum else "doc"
        rebuilt = pl["text"]
        for b in pl["move"]:
            nb = len(b["text"].encode("utf-8"))
            name = _slug(b["title"], docnum, b["round"])
            dst = cold_dir / name
            if dst.exists() and dst.read_bytes() != b["text"].encode("utf-8"):
                print("冷存命名冲突且内容不同，中止：{}".format(dst))
                return None, None, None, None, None
            if not dst.exists():
                # 必须按字节写：Windows 的文本模式把 `\n` 落成 `\r\n`，
                # 实测 548 字节的虚增让守恒判据当场判红（R169 首次 apply 即抓到）。
                # 守恒的物理量是"原文的字节"，不是"读回来的字符串长度"。
                dst.write_bytes(b["text"].encode("utf-8"))
                created.append(dst)
            moved += nb
            colder += len(dst.read_bytes())
            ptr_lines.append("> [已归档] {} · {} B → archive/cold/{}\n".format(
                b["title"], nb, name))
            pointer = ("## [已归档] {title}\n\n"
                       "> [已归档] {title} · {nb} B → archive/cold/{name}\n\n").format(
                title=b["title"], nb=nb, name=name)
            rebuilt = rebuilt.replace(b["text"], pointer, 1)
        pl["path"].write_bytes(rebuilt.encode("utf-8"))
    return moved, colder, created, backups, ptr_lines


def apply(plans, root, keep, skip_pre=False):
    if skip_pre:
        print("迁移前预检按操作者声明跳过（skipped-by-operator）：需在 --skip-pre-gate 里写明依据；"
              "迁移后仍跑一次全量门禁，判红即全量回滚——证据不会因跳过预检而被埋掉。")
        code, out = 0, ""
    else:
        code, out = run_gate(root)
    if code is None:
        print("迁移前 gate 未能给出裁定（{}），拒绝执行——不把「环境慢」当「通过了」。".format(out))
        return 2
    # R494 死锁 a 修复：尺寸族全红时豁免预检（轮转即此族疗法，单调性论证见
    # _SIZE_FAMILY_RES 注释）；豁免打印留痕；非尺寸族判红照旧拒绝。
    size_exempt = False
    if code != 0:
        try:
            _errs = json.loads(out).get("errors") or []
        except Exception:
            _errs = []
        if _size_family_only(_errs):
            size_exempt = True
            print("迁移前预检尺寸族豁免（R494）：gate 判红 {} 条全为 references 尺寸族——"
                  "轮转即此族疗法，豁免继续迁移；迁移后仍全量复跑，非尺寸族判红照旧全量回滚。".format(len(_errs)))
        else:
            print("迁移前 gate 已判红（EXIT={}），拒绝执行（仅尺寸族全红可豁免，见 R494；"
                  "非尺寸族缺陷须先修复，或 --skip-pre-gate 显式声明）。".format(code))
            return 2
    if not plans:
        print("无待迁块（治理账本已外置 / 暖层仅指针），跳过归档写入。")
        return 0
    t_before = _refs_total(root)  # R494：迁移前尺寸基线（迁移后保留条件与 gate 同口径）
    stamp = date.today().isoformat()
    # R33 七要素·分层：冷层按月归档（历史按日文件保留不动，append-only）。
    month = stamp[:7]
    cold = root / "archive" / "{}-日志轮转.md".format(month)
    index = root / "archive" / "INDEX.md"
    rollback = root / "archive" / ".rollback" / stamp
    rollback.mkdir(parents=True, exist_ok=True)
    # R36 回滚安全：冷存/索引可能**先于本次 apply 已存在**。原实现失败时
    # 无条件 cold.unlink() / 重置 INDEX，等于把历史归档删掉——违反「只迁不删」
    # 与 R194 守恒，是比"迁移失败"更严重的破坏。先快照，失败按原状恢复。
    cold_existed = cold.exists()
    cold_backup = cold.read_bytes() if cold_existed else None
    index_existed = index.exists()
    index_backup = index.read_bytes() if index_existed else None
    backups = {}
    moved_bytes = 0
    pointers = []

    # R169：知识卷走"一块一文"冷存（archive/cold/），账本仍走月度归档。
    doc_plans = [pl for pl in plans if pl.get("kind") == "doc"]
    led_plans = [pl for pl in plans if pl.get("kind") != "doc"]
    doc_moved, doc_colder, doc_created, doc_backups, doc_ptrs = \
        apply_doc_plans(doc_plans, root)
    if doc_moved is None:
        return 3
    moved_bytes += doc_moved
    backups.update(doc_backups)
    pointers.extend(doc_ptrs)

    for pl in led_plans:
        if not pl["move"]:
            continue
        backups[pl["fname"]] = pl["path"].read_bytes()
        # 原位替换：只在 move 块的字节区间替换为指针行，其余原文（preamble、
        # 已归档指针、锚点块）原样保留——避免重建时丢失历史指针，也保证幂等。
        move_texts = {b["text"] for b in pl["move"]}
        rebuilt = pl["text"]
        for b in pl["move"]:
            nb = len(b["text"].encode("utf-8"))
            moved_bytes += nb
            pointers.append("> [已归档] {} · {} B → {}\n".format(
                b["id"], nb, cold.name))
            if pl["fname"] == "joint-reviews.md":
                # R36：暖层摘要指针保留 gate 必需 token 作为**标签**，真值在冷存；
                # gate 的 _cold_jr_verify 会验冷存原文，杜绝"标签在场即合格"的假证。
                # 索引信息（覆盖的 R 轮）必须随指针留在暖层：gate 的轮次覆盖检查
                # 读暖层全文，迁走原块会丢 R3/R4… 引用而误判缺覆盖。这是**索引**
                # 不是证据本体；三问真值仍由 gate 到冷存校验。
                rnums = sorted(set(re.findall(r"\bR\d+\b", b["text"])),
                               key=lambda s: int(s[1:]))
                pointer = (
                    "## {}（已归档，见 {}）\n\n"
                    "覆盖轮次：{}。\n"
                    "螺旋三问：1. 见冷存原文；2. 见冷存原文；3. 见冷存原文。\n"
                    "螺旋判定：见冷存原文。收敛判定：未收敛（见冷存原文）。\n\n"
                    "> 原文 {} B 已完整迁入 {}，本处留索引指针。\n\n"
                ).format(b["id"], cold.name, " ".join(rnums) or "无", nb, cold.name)
            else:
                pointer = "## {}（已归档，见 {}）\n\n> 原文 {} B 已完整迁入 {}，本处留索引指针。\n\n".format(
                    b["id"], cold.name, nb, cold.name)
            rebuilt = rebuilt.replace(b["text"], pointer, 1)
        pl["path"].write_text(rebuilt, encoding="utf-8")

    cold_existing = cold.read_text(encoding="utf-8") if cold.exists() else "# 日志轮转归档 {}\n\n".format(stamp)
    moved_text = "".join(b["text"] for b in sum([pl["move"] for pl in led_plans], []))
    cold_new = cold_existing + moved_text
    cold.write_text(cold_new, encoding="utf-8")

    idx_text = index.read_text(encoding="utf-8") if index.exists() else "# 归档索引（编号唯一，append-only）\n\n"
    # R32 检索优化：索引须「编号唯一」(R193)。历史 apply 在幂等修复前产生
    # 同名重复行（R12×4/R15×2 等），按 (轮号,字节数) 去重并保留首次出现顺序；
    # 原文仍在冷存，去重只动索引指针，不违反 append-only 不删原文。
    lines = idx_text.splitlines(True)
    seen_ptr, dedup = set(), []
    for ln in lines:
        m = re.match(r"> \[已归档\] (\S+) · (\d+) B", ln)
        if m:
            key = (m.group(1), m.group(2))
            if key in seen_ptr:
                continue
            seen_ptr.add(key)
        dedup.append(ln)
    idx_text = "".join(dedup)
    for p in pointers:
        key = re.match(r"> \[已归档\] (\S+) · (\d+) B", p)
        k = (key.group(1), key.group(2)) if key else None
        if k and k in seen_ptr:
            continue
        if k:
            seen_ptr.add(k)
        idx_text += p
    index.write_text(idx_text, encoding="utf-8")

    # R194 守恒口径：只比对"迁出块字节"与"冷存里的原文字节"。
    # 容器头不追加到本次冷存写盘，因此 added 恰等于迁出块之和；治理开销走 INDEX.md，不混入守恒式。
    # R169：知识卷走一块一文，冷存侧另计 doc_colder（含幂等复用的既有文件，
    # 因为守恒的物理量是"原文都在冷存"，不是"本次写了多少字节"）。
    added = len(cold_new.encode("utf-8")) - len(cold_existing.encode("utf-8")) + doc_colder
    if added != moved_bytes:
        print("R194 字节守恒失败：迁出 {} / 冷存新增 {}，回滚。".format(moved_bytes, added))
        for fname, data in backups.items():
            (root / "references" / fname).write_bytes(data)
        for f in doc_created:            # R169：本次新建的冷存块随回滚撤销，
            try:                         # 否则留下"有原文、无指针"的孤儿（只迁不删的对偶）
                f.unlink()
            except OSError:
                pass
        if cold_backup is not None:
            cold.write_bytes(cold_backup)
        elif cold.exists():
            cold.unlink()
        return 3
    print("R194 字节守恒通过：迁出 {} B == 冷存新增 {} B".format(moved_bytes, added))
    # R380：轮转是源变更，派生消费者必须同步刷新再做迁移后门禁；否则成熟仓的
    # DS/吸收审计/收束册/飞轮会因源前进必红→始终回滚，轮转执行器名存实亡（R379 实测两次回滚）。
    # 走完整刷新链（active_cognition_loop --execute-all），而不是手挑几个脚本——
    # 后者必然漏掉下游（R380 实测漏了 decision_closure/deep_absorption/say_do/growth）。
    def _refresh_after_move(root_path):
        script = HERE / "active_cognition_loop.py"
        if not script.is_file():
            return
        try:
            env = dict(os.environ, COGNITION_ROTATE_ACTIVE="1", PYTHONIOENCODING="utf-8")
            rr = subprocess.run([sys.executable, str(script), "--root", str(root_path), "--execute-all"],
                                cwd=str(root_path), capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=900, env=env)
            tail = ((rr.stdout or "") + (rr.stderr or "")).strip().splitlines()
            print("迁移后派生刷新(execute-all) rc=%s %s" % (rr.returncode, (tail[-1] if tail else "")[:160]))
            # DS 知识态分发不在 active_loop 动作表内；rotate 后必须重派生，否则原源哈希永久陈旧。
            ad = HERE / "dsh_skill_adapter.py"
            if ad.is_file():
                ra = subprocess.run([sys.executable, str(ad)], cwd=str(root_path),
                                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    timeout=180, env=env)
                atail = ((ra.stdout or "") + (ra.stderr or "")).strip().splitlines()
                print("迁移后DS派生 rc=%s %s" % (ra.returncode, (atail[-1] if atail else "")[:140]))
        except Exception as exc:  # noqa: BLE001
            print("迁移后派生刷新不可执行：%s" % str(exc)[:120])

    _refresh_after_move(root)
    code2, out2 = run_gate(root)
    if code2 is None:
        print("gate 复跑未能给出裁定（{}）——环境未给出证据，回滚并如实报边界。".format(out2))
        for fname, data in backups.items():
            (root / "references" / fname).write_bytes(data)
        # R380：与 code2!=0 同一回滚契约——只删本次新建冷存，按快照恢复已有冷存/索引；原实现漏恢复 cold/index，失败会留下半迁移。
        for f in doc_created:
            try:
                f.unlink()
            except OSError:
                pass
        if cold_backup is not None:
            cold.write_bytes(cold_backup)
        elif cold.exists():
            cold.unlink()
        if index_backup is not None:
            index.write_bytes(index_backup)
        elif index.exists():
            index.unlink()
        _refresh_after_move(root)  # 回滚后把派生消费者恢复到原源状态，避免半迁移残影
        return 5
    kept_size_residual = False
    t_after = -1
    if code2 != 0:
        # R494 死锁 b 修复：迁移后只剩尺寸族残红（尺寸实降＋守恒已过）时，回滚
        # ＝撤销部分治愈、让 references 继续超硬线（实测轮转只能迁政策合法块，
        # 无法保证一次治愈）。保留仅当三条件全满足（_keep_despite_red）；非尺寸族
        # 判红或尺寸未降→照旧全量回滚（轮转引入了新问题或无效）。
        try:
            _errs2 = json.loads(out2).get("errors") or []
        except Exception:
            _errs2 = []
        t_after = _refs_total(root)
        if _keep_despite_red(True, t_before, t_after, _errs2):
            kept_size_residual = True
            print("迁移后保留（R494 尺寸族残红）：尺寸 {}→{} B（Δ{} B），守恒已通过；"
                  "剩余判红全为尺寸族——references 仍超硬线（用户 2026-11-25 裁定阈值），"
                  "升线/整卷冷迁/内容归并属用户裁定域，迁移保留不回滚，残红登记治理项待裁。".format(
                      t_before, t_after, t_after - t_before))
            for e in _errs2[:8]:
                print("  残红 -", (e if isinstance(e, str) else str(e.get("m") or e.get("k") or ""))[:150])
        else:
            print("gate 复跑判红（EXIT={}），全量回滚。".format(code2))
            for fname, data in backups.items():
                (root / "references" / fname).write_bytes(data)
            for f in doc_created:
                try:
                    f.unlink()
                except OSError:
                    pass
            # R36：按 apply 前快照恢复，不得无条件删除已存在的历史冷存/索引。
            if cold_backup is not None:
                cold.write_bytes(cold_backup)
            elif cold.exists():
                cold.unlink()
            if index_backup is not None:
                index.write_bytes(index_backup)
            elif index.exists():
                index.unlink()
            try:
                d = json.loads(out2)
                for e in d.get("errors", [])[:6]:
                    print("  -", e)
            except Exception:
                print(out2[:600])
            _refresh_after_move(root)  # R380：回滚后重新对齐派生到恢复后的源，避免下一次门禁莫名陈旧
            return 4
    # R33 七要素·执行器活性 A 的可观测证据：守恒成功 + gate 复跑 0 + 实际迁出>0。
    # 写入 archive/.rotate-state.json，由 cognition_gate.capacity_metrics 消费。
    import json as _json
    from datetime import datetime as _dt
    state = {
        "last_apply": _dt.now().strftime("%Y-%m-%d %H:%M:%S"),
        "moved_bytes": moved_bytes,
        "conserved": True,
        "gate_after": code2,
        "keep": keep,
        "cold": cold.name,
        "rationale": "R33 七要素 A 活性证据；机器只迁不判，保留轮数/阈值属 R2 裁定",
        "evidence_valid": True,
        "evidence_scope": str(root),
    }
    if kept_size_residual:
        state["kept_despite_residual_size_red"] = True
        state["size_before"] = t_before
        state["size_after"] = t_after
        state["residual_note"] = ("剩余判红全为 references 尺寸族；硬线为用户裁定阈值，"
                                  "升线/整卷冷迁/内容归并属用户裁定域（R494 登记）")
    if size_exempt:
        state["pre_gate_size_exempt"] = True
    try:
        (root / "archive" / ".rotate-state.json").write_text(
            _json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    # R48：L0 事实写入经 LayerOps 统一鉴权留痕。evidence 指向真实冷存字节落点
    # （外部可验），不指向同进程刚写的 state 文件（防 A=1 自证）。优雅降级：
    # 叠加不破坏既有轮转流程；读取侧 gate LO 位统计动词覆盖。
    try:
        import sys as _sys
        if str(HERE) not in _sys.path:
            _sys.path.insert(0, str(HERE))
        from layer_ops import write as _layer_write
        _layer_write(
            "rotate_archive", "L2", "L0", "apply",
            {"moved_bytes": moved_bytes, "cold": cold.name, "gate_after": code2},
            root=str(root), evidence=str(cold.resolve()))
    except Exception as _e:
        print("LayerOps 留痕（apply）不可用：%s" % _e)
    # R33 ΔT 基线：轮转后总量作为下一次净增长的起点（M-05 复述回权威源）
    try:
        total = sum(len(p.read_bytes()) for p in (root / "references").glob("*.md"))
        (HERE / ".capacity-baseline.json").write_text(
            _json.dumps({"ref_total": total, "at": state["last_apply"],
                         "source": "rotate_archive.apply R33"}, ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass
    if kept_size_residual:
        print("轮转提交（尺寸族残红保留路径）：迁出 {} B，尺寸 {}→{} B；"
              "gate 剩余判红仅尺寸族，待用户裁定。".format(moved_bytes, t_before, t_after))
    else:
        print("gate 复跑 EXIT=0，轮转提交。备份：{}".format(rollback))
    return 0


def selftest():
    """R382：轮次报告出口回归自证（旧报告迁出 / 当前与前一轮保留 / 纯理论不动）。"""
    rows = []
    def rep(c, m): rows.append((m, bool(c)))
    tmp = Path(tempfile.mkdtemp(prefix="rot_selftest_"))
    refs = tmp / "references"; refs.mkdir()
    old = refs / "96-R350旧报告.md"
    old.write_text("# 96\n\n## 1. 背景\n\nold body\n\n## 2. 修复\n\nmore\n", encoding="utf-8")
    pol = {"keep_recent": 2, "hoard_share_pct": 60.0}
    p_old = plan_doc(old, pol, current_round=352)
    rep(bool(p_old) and p_old.get("mode") == "round_report" and len(p_old["move"]) == 2
        and all(b["round"] == 350 for b in p_old["move"]), "R382自证：旧轮次报告无R号节也整篇迁出（文件名-R###出口生效）")
    rep(plan_doc(old, pol, current_round=351) is None and plan_doc(old, pol, current_round=350) is None,
        "R382自证：当前轮/前一轮报告保留暖层（keep_recent=2窗口）")
    theory = refs / "77-纯理论.md"
    theory.write_text("## 概念\n\n不是轮次日志。\n", encoding="utf-8")
    rep(plan_doc(theory, pol, current_round=352) is None, "R382自证：无轮次来源的理论文档永不迁出（硬锚点）")
    # R466自证：活SOP（无轮号核心节＋显式轮号节）——无轮号核心节是锚，不回填不迁
    _NL = chr(10)
    sop = refs / "120-R450活SOP.md"
    sop.write_text(_NL.join(["# 120", "", "## 一、核心定义", "", "core one", "", "## 二、核心边界", "", "core two", "", "## 九、R452 追加", "", "update one", "", "## 二十、R466 追加", "", "update two", ""]), encoding="utf-8")
    p_sop = plan_doc(sop, pol, current_round=466)
    rep(bool(p_sop) and len(p_sop["move"]) == 1 and p_sop["move"][0]["round"] == 452
        and len(p_sop["anchor"]) == 3,
        "R466自证：活SOP无轮号核心节不回填不迁出（只迁早于cutoff的显式轮号节·核心与当前轮保留）")
    # R492自证：补R466回填的洞——活SOP轮次节若已全部迁出（只剩[已归档]桩），
    # split_doc跳过桩块→看似「纯报告」→回填逻辑会把核心节当旧轮整篇迁出
    # （120一～八节含§三118对照锚声明实测中招）。有桩＝非纯报告＝不回填。
    sop_stub = refs / "120-R450桩守卫.md"
    sop_stub.write_text(_NL.join([
        "# 120", "",
        "## [已归档] 九、R452 追加", "",
        "> [已归档] 九、R452 追加 · 100 B → archive/cold/x.md", "",
        "## 一、核心定义", "", "core one", "",
        "## 二、核心边界", "", "core two", ""]), encoding="utf-8")
    p_stub = plan_doc(sop_stub, pol, current_round=466)
    rep(p_stub is None,
        "R492自证：带桩活SOP（轮次节已迁）不按纯报告回填，核心节留暖（plan_doc返None）")
    (tmp / "state.json").write_text('{"round":"R352"}', encoding="utf-8")
    plans = plan(tmp, 5)
    rep(len(plans) == 1 and plans[0]["fname"] == old.name, "R382自证：plan()按state.round只-plan旧报告、不含理论文档")
    # R494自证：尺寸族豁免分类器（预检死锁 a）与保留条件（后检死锁 b）判别力。
    # 负例真开火：混入非尺寸族判红→不豁免；尺寸未降→不保留；守恒失败→不保留；
    # 纯聚合计数无显式条目→不豁免；尺寸不可读→不保留（fail-closed）。
    _size_e = ["references 总量 509768 > 硬线 500000（AI 可读性与检索精度已失效，fail-closed）",
               "PORT P1 隔离副本门禁未通过：references 总量 509768 > 硬线 500000（fail-closed）",
               "PORT 隔离副本另有 89 项缺口",
               "PKA K1 初始化后仍有缺口：rc=1 err=2（首条：references 总量 508690 > 硬线 500000（fail-closed））"]
    rep(_size_family_only(_size_e), "R494自证：全尺寸族判红（直连+PORT镜像+聚合+PKA镜像）→豁免")
    rep(not _size_family_only(_size_e + ["DS 知识态已过期（源前进、派生未跟）"]),
        "R494自证：混入非尺寸族判红→不豁免（fail-closed 默认）")
    rep(not _size_family_only([]), "R494自证：空错误列→不豁免（gate 通过时豁免无意义）")
    rep(not _size_family_only(["取号消费体检位：1 处台账行未先取号（复合索引域+号码被绕过）"]),
        "R494自证：取号族判红→不豁免")
    rep(not _size_family_only(["PORT 隔离副本另有 89 项缺口"]),
        "R494自证：纯聚合计数无显式尺寸族条目→不豁免（聚合须显式条目锚定）")
    rep(_keep_despite_red(True, 509768, 502860, _size_e),
        "R494自证：守恒过+尺寸下降+全尺寸族判红→保留迁移")
    rep(not _keep_despite_red(True, 502860, 509768, _size_e),
        "R494自证：尺寸未降反升→回滚（轮转无效或有害）")
    rep(not _keep_despite_red(False, 509768, 502860, _size_e),
        "R494自证：守恒失败→回滚（数据完整优先于尺寸）")
    rep(not _keep_despite_red(True, 509768, 502860, ["DS 知识态已过期（源前进、派生未跟）"]),
        "R494自证：非尺寸族残红→回滚（不是轮转射程内的残红）")
    rep(not _keep_despite_red(True, -1, 502860, _size_e),
        "R494自证：迁移前尺寸不可读→不保留（fail-closed）")
    return all(v for _, v in rows), rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--keep", type=int, default=5)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--skip-pre-gate", default="", metavar="WHY",
                    help="跳过迁移前全量门禁（须写明依据；迁移后仍全量复跑）")
    args = ap.parse_args()
    if args.selftest:
        ok, rows = selftest()
        for m, v in rows:
            print(("PASS" if v else "FAIL"), m)
        return 0 if ok else 1
    root = Path(args.root)
    plans = plan(root, args.keep)
    if not plans:
        print("无可轮转目标。")
        return 1
    print_plan(plans, args.keep)
    if not args.apply:
        print("\n[dry-run] 未写盘。确认后加 --apply 执行。")
        return 0
    return apply(plans, root, args.keep, skip_pre=bool(args.skip_pre_gate))


if __name__ == "__main__":
    sys.exit(main())
