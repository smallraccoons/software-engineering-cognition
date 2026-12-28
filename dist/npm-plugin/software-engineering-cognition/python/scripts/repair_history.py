#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修复轨迹册（repair-trajectory-view）—— references/126 §三「Repair-Trajectory Capture Loop」
提案 Stage 3（消费面·派生视图）。

第一性（R482 §三·断点 d）：修复轨迹散在台账正文 / audit-log / practice-loop / 声明补正
四处，无单一视图。本脚本把四源**只读**派生为一个确定性视图：
问题(problem) → 解法(solution) → 改变(changed) → 落点(landing) → 复验(reverify)
＋ 族①–⑤ 归属（归属规则＝references/126 §二 五族断言的关键词规则表；允许多族归属，
规则未命中即「未归族」——不硬凑，宁报无不强归因）。

纪律（循 C-379 / M-281 / N-124）：
- 字节级幂等：输出无墙钟/无生成时间戳；全部列表显式排序；json.dumps sort_keys；
  write_bytes 落盘（Windows 文本模式 \\n→\\r\\n 漂移是收敛天敌，N-124）。
  重跑 --refresh＝零变更（内容一致即不重写）。
- 诚实上界（M-281）：轮次对齐缺口、不可解析项、未归族数一律如实报上界计数，
  「缺口=0」是假绿，不伪造条目与归属。
- 只读：绝不写任何源文件（growth-ledger.md / practice-loop.jsonl / audit-log.md /
  repair-events.jsonl）；只写本脚本自有派生件 repair-trajectory-view.{json,md}。
- repair-events.jsonl（Stage-2 事件流）可能尚未存在：如实登记缺失，不失败、不伪造。
- 不 import 任何 WIP 在制模块（cognition_gate / cognition_topology / landing_link /
  spiral_run / MEMORY.md 均不读不引）。

CLI：--refresh 构建/更新视图；--selftest 判别案（正案/负案/幂等复跑/只读守恒）；
缺省打印一行摘要。
"""
import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

# ── 源（只读）与本脚本自有派生件 ─────────────────────────────────────────────
SRC_LEDGER = "archive/governance/growth-ledger.md"
SRC_PRACTICE = "archive/governance/practice-loop.jsonl"
SRC_AUDIT = "archive/governance/audit-log.md"
SRC_EVENTS = "archive/governance/repair-events.jsonl"  # Stage-2 事件流，可能不存在
OUT_JSON = "archive/governance/repair-trajectory-view.json"
OUT_MD = "archive/governance/repair-trajectory-view.md"

KIND_RANK = {"ledger-r": 0, "ledger-correction": 1, "practice": 2,
             "audit-round": 3, "repair-event": 4}

# ── 族①–⑤ 归属规则（references/126 §二 五族断言 → 关键词表；确定性，按表序优先）──
FAMILY_RULES = (
    # 族① 易变输出破对账（幂等/墙钟/哈希乱序/自产写回）
    ("族①", ("幂等", "IDEMPOTENT", "墙钟", "哈希乱序", "PYTHONHASHSEED", "自产写回",
             "字节漂移", "收敛天敌", "每跑必变", "易变", "假失败", "PYTHONDONTWRITEBYTECODE")),
    # 族② 锚定非位置（ENGINE_ROOT/paths.eng/声明锚定，身份离开位置）
    ("族②", ("paths.eng", "ENGINE_ROOT", "root 拼", "自拼", "锚定", "身份离开位置",
             "声明了什么", "HEAD_RE", "位置识别")),
    # 族③ 不动点兜动态输入（拓扑序全刷/级联/静态分析不完备）
    ("族③", ("不动点", "级联刷新", "拓扑序全刷", "静态分析不完备", "stale", "ad-hoc",
             "迭代到", "闭包", "受影响集")),
    # 族④ 非实例修复（修产生层/机制/契约而非逐实例；裁定对象是映射不是实例）
    ("族④", ("非实例", "不逐条", "逐条修", "根因", "机制组织方式", "映射不是实例",
             "类级", "修类", "改源不改派生", "修产生层", "修排程", "统一留痕",
             "修机制", "修类规则")),
    # 族⑤ 捕获缺口（实践洞察不自动流入吸收管线）
    ("族⑤", ("捕获缺口", "未落位", "不回流", "死骨架", "看得见", "机制存在", "账实",
             "补正非偿债", "实践信号", "external_acceptance", "回声", "未记录",
             "记下", "写下")),
)

REVERIFY_MARKERS = ("复证", "复验", "三证", "实证", "selftest", "PASS", "判红",
                    "EXIT=0", "负样本", "核验")

ROUND_HEAD_RE = re.compile(r"^##\s*R(\d+)")
R_ENTRY_LIST_RE = re.compile(r"^-\s*\*{0,2}R-(\d+)\*{0,2}")
R_ENTRY_PARA_RE = re.compile(r"^\*{0,2}R-(\d+)")
CORR_RE = re.compile(r"^\*\*声明(补正|更正)·([A-Z]+-\d+)（(R\d+)）\*\*")
FIELD_RE = re.compile(r"^-\s+(reflow_to|borrowed_from|falsifier|reverse_target"
                      r"|borrowed_from_before)\s*[:：]\s*(.*)$")
AUDIT_LANDING_RE = re.compile(r"^-\s*\*\*回流落点\*\*\s*[:：]\s*(.*)$")
ROUND_INLINE_RE = re.compile(r"[（(]R(\d+)[）)]")
LANDING_INLINE_RE = re.compile(r"落点[＝:=：]\s*(\S[^。；;]*)")
REFLOW_HINT_RE = re.compile(r"回流[^。；;]{0,60}")


def engine_root():
    """引擎根经 paths.eng 锚定（族②纪律：不用 root 自拼）；paths 不可达时退回脚本父目录。"""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import paths as _paths
        return _paths.eng()
    except Exception:
        return DEFAULT_ROOT


def _read_source(root, rel):
    """只读源文件：返回 (bytes|None, err|None)。bytes 同时用于解析与 sha256（同源一次读）。"""
    p = Path(root) / rel
    try:
        data = p.read_bytes()
        return data, None
    except FileNotFoundError:
        return None, "missing"
    except Exception as e:  # 权限/损坏等一律如实记，不吞
        return None, "error:%s" % type(e).__name__


def _src_stat(data):
    return {"exists": data is not None,
            "bytes": len(data) if data is not None else 0,
            "sha256": hashlib.sha256(data).hexdigest() if data is not None else None}


def attribute_family(text):
    """五族关键词归属：返回 (families按表序, basis{族:[命中词]})。未命中＝空（不硬凑）。"""
    fams, basis = [], {}
    for fam, kws in FAMILY_RULES:
        hits = sorted({kw for kw in kws if kw and kw in text})
        if hits:
            fams.append(fam)
            basis[fam] = hits
    return fams, basis


def _body_and_head(line, marker_end):
    """条目行 → (head, body)：head＝标记后到首个 ：/：/—— 之间（含轮号括注），body＝其余。"""
    rest = line[marker_end:]
    m = re.search(r"：|——", rest)
    if m:
        return rest[:m.start()], rest[m.end():]
    return rest, ""


def _fields_after(lines, idx, limit=12):
    """条目行后续字段行（reflow_to/borrowed_from/...），遇非字段行即停。返回 (fields, next_idx)。"""
    fields, i = {}, idx + 1
    while i < len(lines) and i - idx <= limit:
        m = FIELD_RE.match(lines[i])
        if not m:
            break
        k, v = m.group(1), m.group(2).strip()
        if k not in fields:
            fields[k] = v
        i += 1
    return fields, i


def parse_ledger(root):
    """只读解析 growth-ledger.md → (entries, gaps)。R 类条目＋声明补正块。"""
    data, err = _read_source(root, SRC_LEDGER)
    out = []
    gaps = {"ledger_source_error": err, "ledger_r_duplicates": [],
            "ledger_archived_round_heads": []}
    if data is None:
        return out, gaps
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        gaps["ledger_source_error"] = "decode_error:%s" % e.reason
        return out, gaps
    lines = text.splitlines()
    current_round = None
    seen_ids = {}
    round_head_count = 0
    for idx, line in enumerate(lines):
        h = ROUND_HEAD_RE.match(line)
        if h:
            current_round = int(h.group(1))
            round_head_count += 1
            if "已归档" in line:
                gaps["ledger_archived_round_heads"].append(current_round)
            continue
        c = CORR_RE.match(line)
        if c:
            body = line[c.end():].lstrip("：:").strip()
            fields, _ = _fields_after(lines, idx)
            landing = fields.get("reflow_to") or None
            fams, basis = attribute_family(body + " " + (landing or ""))
            out.append({
                "kind": "ledger-correction",
                "key": "correction:%s:%d" % (c.group(2), idx + 1),
                "entry_id": c.group(2),
                "correction_type": "声明补正" if c.group(1) == "补正" else "声明更正",
                "round": c.group(3), "round_num": int(c.group(3)[1:]),
                "line": idx + 1,
                "problem": None,
                "solution": body or None,
                "changed": "append-only 声明补正/更正·原条目正文不动" if body else None,
                "landing": landing,
                "reverify": [m for m in REVERIFY_MARKERS if m in body],
                "families": fams, "family_basis": basis,
                "source": "growth-ledger",
            })
            continue
        m = R_ENTRY_LIST_RE.match(line) or R_ENTRY_PARA_RE.match(line)
        if not m:
            continue
        eid = "R-%s" % m.group(1)
        head, body = _body_and_head(line, m.end())
        fields, _ = _fields_after(lines, idx)
        ri = ROUND_INLINE_RE.search(head)
        if ri:
            round_num = int(ri.group(1))
        elif current_round is not None:
            round_num = current_round
        else:
            round_num = None
        landing = fields.get("reflow_to")
        if not landing:
            lm = LANDING_INLINE_RE.search(body)
            landing = lm.group(1).strip() if lm else None
        cm = REFLOW_HINT_RE.search(body)
        fams, basis = attribute_family(body + " " + (landing or ""))
        if "→" in body:
            left = body.split("→", 1)[0].strip()
            problem = left or None
        else:
            problem = None
        if eid in seen_ids:
            gaps["ledger_r_duplicates"].append(
                {"entry_id": eid, "first_line": seen_ids[eid], "dup_line": idx + 1})
        else:
            seen_ids[eid] = idx + 1
        out.append({
            "kind": "ledger-r",
            "key": "ledger-r:%s:%d" % (eid, idx + 1),
            "entry_id": eid,
            "round": ("R%d" % round_num) if round_num is not None else None,
            "round_num": round_num,
            "line": idx + 1,
            "problem": problem,
            "solution": body or None,
            "changed": cm.group(0) if cm else None,
            "landing": landing,
            "reverify": [mk for mk in REVERIFY_MARKERS if mk in body],
            "families": fams, "family_basis": basis,
            "source": "growth-ledger",
        })
    gaps["ledger_round_headings"] = round_head_count
    return out, gaps


def parse_practice(root):
    """只读解析 practice-loop.jsonl → (entries, gaps)。按 PR id 聚合 intake/delivery/decision。"""
    data, err = _read_source(root, SRC_PRACTICE)
    out = []
    gaps = {"practice_source_error": err, "practice_incomplete": []}
    if data is None:
        return out, gaps
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        gaps["practice_source_error"] = "decode_error:%s" % e.reason
        return out, gaps
    by_id = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        pid = rec.get("id")
        if not pid:
            continue
        bucket = by_id.setdefault(pid, {})
        ev = rec.get("event")
        if ev in ("intake", "delivery", "decision"):
            bucket[ev] = rec
    for pid in sorted(by_id):
        b = by_id[pid]
        intake, delivery, decision = b.get("intake"), b.get("delivery"), b.get("decision")
        missing = [k for k, v in (("intake", intake), ("delivery", delivery),
                                  ("decision", decision)) if v is None]
        if missing:
            gaps["practice_incomplete"].append({"id": pid, "missing": missing})
        title = (intake or {}).get("title")
        context = (intake or {}).get("context")
        summary = (delivery or {}).get("summary")
        outcome = (decision or {}).get("outcome")
        lesson = (decision or {}).get("lesson")
        cref = (decision or {}).get("cognition_ref")
        reuse = (decision or {}).get("reuse_refs") or []
        landing_parts = []
        if cref:
            landing_parts.append("cognition_ref=%s" % cref)
        if reuse:
            landing_parts.append("reuse_refs=%s" % ",".join(sorted(map(str, reuse))))
        landing = "; ".join(landing_parts) or None
        reverify = (decision or {}).get("evidence") or []
        fams, basis = attribute_family(" ".join(str(x) for x in
                                               (title, context, summary, outcome, lesson) if x))
        num = 0
        mnum = re.search(r"(\d+)$", pid)
        if mnum:
            num = int(mnum.group(1))
        rnd_s = (intake or {}).get("round") or (decision or {}).get("round")
        rnd_n = None
        if rnd_s:
            mr = re.search(r"(\d+)", str(rnd_s))
            if mr:
                rnd_n = int(mr.group(1))
        out.append({
            "kind": "practice",
            "key": "practice:%s" % pid,
            "entry_id": pid,
            "round": rnd_s,
            "round_num": rnd_n,
            "line": None,
            "problem": title or None,
            "solution": summary or None,
            "changed": outcome or None,
            "landing": landing,
            "reverify": reverify,
            "decision": (decision or {}).get("decision"),
            "observer": (decision or {}).get("observer"),
            "incomplete": bool(missing),
            "families": fams, "family_basis": basis,
            "source": "practice-loop",
            "_sort_num": num,
        })
    return out, gaps


def parse_audit(root):
    """只读解析 audit-log.md → (entries, gaps)。仅收有显式「回流落点」字段的轮次（可靠解析面）。"""
    data, err = _read_source(root, SRC_AUDIT)
    out = []
    gaps = {"audit_source_error": err, "audit_rounds_total": 0,
            "audit_rounds_without_landing": 0}
    if data is None:
        return out, gaps
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        gaps["audit_source_error"] = "decode_error:%s" % e.reason
        return out, gaps
    lines = text.splitlines()
    heads = []  # (round_num, head_line, line_idx)
    for idx, line in enumerate(lines):
        h = ROUND_HEAD_RE.match(line)
        if h:
            heads.append((int(h.group(1)), line, idx))
    gaps["audit_rounds_total"] = len(heads)
    for n, (rnd, head, idx) in enumerate(heads):
        end = heads[n + 1][2] if n + 1 < len(heads) else len(lines)
        landing = None
        for j in range(idx + 1, end):
            m = AUDIT_LANDING_RE.match(lines[j])
            if m:
                landing = m.group(1).strip()
                break
        if landing is None:
            continue  # 无显式回流落点→不入册，计入缺口上界（不伪造）
        fams, basis = attribute_family(head + " " + landing)
        out.append({
            "kind": "audit-round",
            "key": "audit:R%d" % rnd,
            "entry_id": "R%d" % rnd,
            "round": "R%d" % rnd, "round_num": rnd,
            "line": idx + 1,
            "title": head,
            "problem": None,
            "solution": None,
            "changed": None,
            "landing": landing or None,
            "reverify": [],
            "families": fams, "family_basis": basis,
            "source": "audit-log",
        })
    gaps["audit_rounds_without_landing"] = gaps["audit_rounds_total"] - len(out)
    return out, gaps


def _rec_sha(rec):
    """内容派生稳定身份（R494 寻址律 AD-1 修复）：同一记录无论在哪一行，id 恒定；
    增删行不平移其他事件的 id。位置派生 id（enumerate）增删即全平移、历史外键
    全断——AD-1 的物理量正是「id 是否随集合位置变化」。相同内容的记录共享同一
    id（去重语义，非缺陷）。addr_probe 自证认可形态（内容派生 id 无命中）。"""
    raw = json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def parse_events(root):
    """只读解析 repair-events.jsonl（Stage-2 事件流）。不存在＝如实登记缺失，不失败。"""
    data, err = _read_source(root, SRC_EVENTS)
    out = []
    gaps = {"events_source_error": err}
    if data is None:
        return out, gaps  # err in ("missing", "error:...") 已如实记录
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        gaps["events_source_error"] = "decode_error:%s" % e.reason
        return out, gaps
    for idx, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        rnd = rec.get("round")
        rnum = None
        m = re.search(r"(\d+)", str(rnd)) if rnd else None
        if m:
            rnum = int(m.group(1))
        landing = rec.get("landing")
        text_all = " ".join(str(rec.get(k) or "") for k in
                            ("defect", "fix_operator", "landing", "reverify"))
        fams, basis = attribute_family(text_all)
        _sha = _rec_sha(rec)
        out.append({
            "kind": "repair-event",
            "key": "event:%s:%s" % (rec.get("round", "?"), _sha[:12]),
            "entry_id": "event-%s" % _sha[:8],
            "round": str(rnd) if rnd else None, "round_num": rnum,
            "line": idx + 1,
            "problem": rec.get("defect"),
            "solution": rec.get("fix_operator"),
            "changed": None,
            "landing": landing if isinstance(landing, str) else json.dumps(
                landing, ensure_ascii=False, sort_keys=True) if landing else None,
            "reverify": rec.get("reverify"),
            "cognition_refs": rec.get("cognition_refs"),
            "families": fams, "family_basis": basis,
            "source": "repair-events",
        })
    return out, gaps


def _entry_sort_key(e):
    kr = KIND_RANK.get(e.get("kind"), 9)
    rnd = e.get("round_num")
    if rnd is None:
        return (kr, 1, 0, str(e.get("entry_id") or ""), e.get("line") or 0,
                e.get("_sort_num") or 0)
    return (kr, 0, rnd, str(e.get("entry_id") or ""), e.get("line") or 0,
            e.get("_sort_num") or 0)


def build_view(root):
    """构建视图（纯函数：只读源，不写任何文件）。返回 dict。"""
    root = Path(root)
    ledger, g_ledger = parse_ledger(root)
    practice, g_practice = parse_practice(root)
    audit, g_audit = parse_audit(root)
    events, g_events = parse_events(root)
    entries = ledger + practice + audit + events
    entries.sort(key=_entry_sort_key)
    for e in entries:
        e.pop("_sort_num", None)

    # ── 汇总（全部显式排序，无墙钟）──
    by_kind, by_source = {}, {}
    fam_primary, fam_mentions = {}, {}
    for e in entries:
        by_kind[e["kind"]] = by_kind.get(e["kind"], 0) + 1
        by_source[e["source"]] = by_source.get(e["source"], 0) + 1
        prim = e["families"][0] if e["families"] else "未归族"
        fam_primary[prim] = fam_primary.get(prim, 0) + 1
        for f in e["families"]:
            fam_mentions[f] = fam_mentions.get(f, 0) + 1
    fam_distribution = {}
    for fam, _ in FAMILY_RULES:
        fam_distribution[fam] = fam_primary.get(fam, 0)
    fam_distribution["未归族"] = fam_primary.get("未归族", 0)

    ledger_r = [e for e in entries if e["kind"] == "ledger-r"]
    round_unresolved = [e["key"] for e in ledger_r if e["round_num"] is None]
    landing_missing = sum(1 for e in ledger_r if not e.get("landing"))
    problem_unsplit = sum(1 for e in ledger_r if not e.get("problem"))
    reverify_none = sum(1 for e in ledger_r if not e.get("reverify"))
    unattributed = [e["key"] for e in entries if not e["families"]]

    # 对勘：audit 轮号 ∩ 台账轮次标题号（确定性集合运算，只报计数与排序清单）
    audit_rounds = sorted({e["round_num"] for e in entries
                           if e["source"] == "audit-log" and e["round_num"] is not None})
    ledger_rounds = set()
    for e in ledger_r:
        if e["round_num"] is not None:
            ledger_rounds.add(e["round_num"])
    overlap = sorted(set(audit_rounds) & ledger_rounds)

    sources = {}
    for rel in (SRC_LEDGER, SRC_PRACTICE, SRC_AUDIT, SRC_EVENTS):
        data, err = _read_source(root, rel)
        st = _src_stat(data)
        st["rel"] = rel
        if err == "missing":
            st["note"] = "源不存在——如实登记缺失（repair-events 为 Stage-2 事件流，尚未产生属预期）" \
                if rel == SRC_EVENTS else "源不存在"
        elif err:
            st["note"] = "源读取失败：%s" % err
        sources[rel] = st

    view = {
        "schema": 1,
        "view": "repair-trajectory-view",
        "generated_by": "scripts/repair_history.py --refresh（Stage 3 · references/126 §三）",
        "discipline": ["C-379 字节级幂等（无墙钟/显式排序/write_bytes）",
                       "M-281 诚实上界缺口（不报假零）",
                       "只读源·只写自有派生件",
                       "归属＝references/126 §二 五族关键词规则·未命中不硬凑"],
        "entries": entries,
        "summary": {
            "total_entries": len(entries),
            "by_kind": dict(sorted(by_kind.items())),
            "by_source": dict(sorted(by_source.items())),
            "family_distribution_primary": dict(sorted(fam_distribution.items())),
            "family_mentions_multi": dict(sorted(fam_mentions.items())),
            "attribution_note": "primary＝族表序首个命中族；mentions＝多族归属计数；"
                                "未归族＝五族规则均未命中（不硬凑）。",
        },
        "honest_gaps": {
            "round_alignment": {
                "ledger_r_entries_total": len(ledger_r),
                "ledger_r_round_resolved": len(ledger_r) - len(round_unresolved),
                "ledger_r_round_unresolved_upper_bound": len(round_unresolved),
                "ledger_round_headings_total": g_ledger.get("ledger_round_headings", 0),
                "rounds_with_parsed_r_entries": len(ledger_rounds),
                "unresolved_keys": sorted(round_unresolved),
                "note": "M-281：缺口真值是上界；早期轮（R11–R41）原文已迁日志轮转文件，"
                        "台账只留索引指针，该段轨迹不可从台账正文解析（见 archived_round_heads）。"
                        "rounds_with_parsed_r_entries 低于 round_headings_total 的差额＝无可解析"
                        "R 类条目的轮次（已归档指针轮或未登记 R 类条目的轮）。",
            },
            "ledger_r_duplicate_entry_ids": g_ledger.get("ledger_r_duplicates", []),
            "ledger_archived_round_heads": sorted(g_ledger.get(
                "ledger_archived_round_heads", [])),
            "ledger_landing_missing": landing_missing,
            "ledger_problem_unsplit": problem_unsplit,
            "ledger_reverify_absent": reverify_none,
            "practice_incomplete": g_practice.get("practice_incomplete", []),
            "audit": {
                "rounds_total": g_audit.get("audit_rounds_total", 0),
                "rounds_with_landing": len(audit),
                "rounds_without_landing_upper_bound": g_audit.get(
                    "audit_rounds_without_landing", 0),
            },
            "repair_events": {
                "present": sources[SRC_EVENTS]["exists"],
                "entries": len(events),
                "note": "Stage-2 事件流未产生前本视图无该类条目（不伪造）。"
                if not sources[SRC_EVENTS]["exists"] else None,
            },
            "family_unattributed": {
                "count": len(unattributed),
                "keys": sorted(unattributed),
                "note": "五族关键词规则未命中——如实报未归族，不硬凑归属。",
            },
            "source_errors": {
                rel: sources[rel].get("note")
                for rel in (SRC_LEDGER, SRC_PRACTICE, SRC_AUDIT, SRC_EVENTS)
                if sources[rel].get("note") and not sources[rel]["exists"]
            },
        },
        "cross_check": {
            "audit_rounds": audit_rounds,
            "audit_ledger_round_overlap_count": len(overlap),
            "audit_ledger_round_overlap": overlap,
            "note": "audit-log 轮号与台账 R 类条目轮号交集（对勘面；两线并行口径见 R424–R428）。",
        },
        "sources": sources,
    }
    return view


def _render_md(view):
    """确定性 .md 伴生视图（内容全部派生自 view dict，无墙钟）。"""
    s, g = view["summary"], view["honest_gaps"]
    L = []
    L.append("# 修复轨迹册（repair-trajectory-view · 派生只读）")
    L.append("")
    L.append("> 生成：`scripts/repair_history.py --refresh`（references/126 §三 Stage 3 · 消费面）。")
    L.append("> 纪律：C-379 字节级幂等（无墙钟·显式排序·write_bytes）· M-281 诚实上界缺口 · 源只读。")
    L.append("> 重生成：`python scripts/repair_history.py --refresh`（内容一致则零变更）。")
    L.append("")
    L.append("## 总览")
    L.append("")
    L.append("- 条目总数：%d" % s["total_entries"])
    L.append("- 按类：%s" % "，".join("%s=%d" % (k, v) for k, v in s["by_kind"].items()))
    L.append("- 按源：%s" % "，".join("%s=%d" % (k, v) for k, v in s["by_source"].items()))
    fd = s["family_distribution_primary"]
    L.append("- 族归属（主归属）：%s" % "，".join("%s=%d" % (k, fd[k]) for k in
                                          ["族①", "族②", "族③", "族④", "族⑤", "未归族"]
                                          if k in fd))
    fm = s["family_mentions_multi"]
    L.append("- 族提及（多归属计数）：%s" % ("，".join("%s=%d" % (k, fm[k]) for k in
                                          sorted(fm)) if fm else "无"))
    L.append("")
    L.append("## 诚实缺口（上界，不报假零 · M-281）")
    L.append("")
    ra = g["round_alignment"]
    L.append("- 台账 R 类条目轮次未解析上界：%d/%d" % (
        ra["ledger_r_round_unresolved_upper_bound"], ra["ledger_r_entries_total"]))
    L.append("- 轮次覆盖：轮次标题 %d · 有可解析 R 类条目的轮 %d（差额＝归档指针轮/未登记轮）" % (
        ra.get("ledger_round_headings_total", 0), ra.get("rounds_with_parsed_r_entries", 0)))
    L.append("- 台账已归档轮次标题（原文迁日志轮转·不可解析）：%d" %
             len(g["ledger_archived_round_heads"]))
    L.append("- 台账 R 类条目号占撞：%d 处" % len(g["ledger_r_duplicate_entry_ids"]))
    L.append("- 台账 R 类无落点：%d · 无问题分界（无→标记）：%d · 无复验标记：%d" % (
        g["ledger_landing_missing"], g["ledger_problem_unsplit"],
        g["ledger_reverify_absent"]))
    L.append("- PIL 不完整任务：%d" % len(g["practice_incomplete"]))
    L.append("- audit-log 轮次：%d 总 · %d 有显式回流落点 · %d 无（上界）" % (
        g["audit"]["rounds_total"], g["audit"]["rounds_with_landing"],
        g["audit"]["rounds_without_landing_upper_bound"]))
    L.append("- repair-events.jsonl（Stage-2）：%s" % (
        "存在" if g["repair_events"]["present"] else "尚不存在（如实登记缺失）"))
    L.append("- 未归族条目：%d（五族规则未命中·不硬凑）" % g["family_unattributed"]["count"])
    L.append("")
    L.append("## 条目清单")
    L.append("")
    L.append("| kind | entry | round | families | landing（截断） |")
    L.append("|---|---|---|---|---|")
    for e in view["entries"]:
        land = (e.get("landing") or "—").replace("\n", " ")
        if len(land) > 60:
            land = land[:60] + "…"
        fams = ",".join(e["families"]) if e["families"] else "未归族"
        L.append("| %s | %s | %s | %s | %s |" % (
            e["kind"], e.get("entry_id") or "—", e.get("round") or "—", fams, land))
    L.append("")
    return "\n".join(L) + "\n"


def _write_if_changed(path, data):
    """N-124：write_bytes 落盘（防文本模式 \\n→\\r\\n 漂移）；内容一致则不写（零变更）。"""
    p = Path(path)
    try:
        if p.exists() and p.read_bytes() == data:
            return False
    except Exception:
        pass
    p.write_bytes(data)
    return True


def refresh(root=None):
    root = Path(root or engine_root())
    view = build_view(root)
    js = json.dumps(view, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    md = _render_md(view)
    jb, mb = js.encode("utf-8"), md.encode("utf-8")
    wj = _write_if_changed(root / OUT_JSON, jb)
    wm = _write_if_changed(root / OUT_MD, mb)
    digest = hashlib.sha256(jb).hexdigest()
    s = view["summary"]
    print("repair-trajectory-view: %s（json%s, md%s）entries=%d sha256=%s" % (
        "wrote" if (wj or wm) else "unchanged",
        "" if wj else ",skip", "" if wm else ",skip",
        s["total_entries"], digest))
    return view


def summarize(root=None):
    root = Path(root or engine_root())
    p = root / OUT_JSON
    if not p.is_file():
        print("repair-trajectory-view: 尚未构建——运行 python scripts/repair_history.py --refresh")
        return
    try:
        view = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print("repair-trajectory-view: 读取失败 %s" % e)
        return
    s = view.get("summary", {})
    fd = s.get("family_distribution_primary", {})
    print("repair-trajectory-view: entries=%d kinds=%s families(主)=%s 未归族=%d" % (
        s.get("total_entries", 0),
        ",".join("%s:%d" % (k, v) for k, v in s.get("by_kind", {}).items()),
        ",".join("%s:%d" % (k, fd.get(k, 0)) for k in ("族①", "族②", "族③", "族④", "族⑤")),
        fd.get("未归族", 0)))


# ── selftest：判别案（正案/负案/幂等复跑/只读守恒/事件缺失优雅）──
def selftest():
    results = []

    def case(name, fn):
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, "exception:%s:%s" % (type(e).__name__, e)
        results.append((name, bool(ok), detail))

    def mk_fixture(tmp):
        gov = tmp / "archive" / "governance"
        gov.mkdir(parents=True, exist_ok=True)
        (gov / "growth-ledger.md").write_text(
            "\n".join([
                "## R120 认知登记（测试轮）",
                "",
                "**R-901（R120）**：参数契约首跑 FAIL → 改产生层取号器；根因＝正则漏配标题。非实例修复。E2。",
                "- reflow_to: scripts/alloc_round.py",
                "",
                "- **R-902**（R121）：某小修，无族标记。",
                "- **R-903**：无箭头无族标记条目。",
                "",
                "**声明补正·C-901（R122）**：append-only 声明补正补齐回流落点。",
                "- reflow_to: scripts/fixture_x.py",
                "",
            ]), encoding="utf-8")
        (gov / "practice-loop.jsonl").write_text(
            "\n".join([
                json.dumps({"event": "intake", "id": "PR-901", "round": "R120",
                            "title": "测试真实任务", "context": "ctx"}, ensure_ascii=False),
                json.dumps({"event": "delivery", "id": "PR-901", "round": "R120",
                            "summary": "机制落地", "evidence": ["selftest 3 PASS"]},
                           ensure_ascii=False),
                json.dumps({"event": "decision", "id": "PR-901", "round": "R120",
                            "decision": "accepted", "outcome": "验收通过",
                            "cognition_ref": "C-901", "reuse_refs": ["C-900"],
                            "evidence": ["gate 0 err"]}, ensure_ascii=False),
                # PR-902 缺 decision（不完整任务→诚实缺口）
                json.dumps({"event": "intake", "id": "PR-902", "round": "R121",
                            "title": "未交付任务"}, ensure_ascii=False),
                "",
            ]), encoding="utf-8")
        (gov / "audit-log.md").write_text(
            "\n".join([
                "## R120 · 2026-01-01 · 测试审计轮",
                "- **回流落点**：scripts/alloc_round.py（测试）",
                "## R121 · 2026-01-02 · 无落点轮",
                "- **发现**：无落点字段。",
                "",
            ]), encoding="utf-8")
        return gov

    def t_positive():
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mk_fixture(root)
            view = build_view(root)
            byk = {}
            for e in view["entries"]:
                byk.setdefault(e["kind"], []).append(e)
            r901 = next(e for e in byk["ledger-r"] if e["entry_id"] == "R-901")
            assert r901["round_num"] == 120, "round from inline （R120）"
            assert r901["problem"] == "参数契约首跑 FAIL", "problem split on →"
            assert "族④" in r901["families"], "族④ via 非实例/根因"
            assert r901["landing"] == "scripts/alloc_round.py", "landing from reflow_to field"
            corr = byk["ledger-correction"][0]
            assert corr["entry_id"] == "C-901" and corr["landing"] == "scripts/fixture_x.py"
            pr = next(e for e in byk["practice"] if e["entry_id"] == "PR-901")
            assert "cognition_ref=C-901" in pr["landing"]
            aud = byk["audit-round"][0]
            assert aud["round_num"] == 120 and "alloc_round" in aud["landing"]
            assert view["summary"]["total_entries"] == len(view["entries"])
            return True, "ledger/correction/practice/audit 四源正案解析正确"

    def t_negative():
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mk_fixture(root)
            view = build_view(root)
            r902 = next(e for e in view["entries"]
                        if e["kind"] == "ledger-r" and e["entry_id"] == "R-902")
            r903 = next(e for e in view["entries"]
                        if e["kind"] == "ledger-r" and e["entry_id"] == "R-903")
            assert r902["families"] == [], "无关键词不得硬凑归属"
            assert r903["families"] == [], "无关键词不得硬凑归属"
            assert r902["problem"] is None, "无→不得伪造 problem"
            assert r903["problem"] is None
            assert r903["round_num"] == 120, "轮次继承自 ## R120 标题"
            g = view["honest_gaps"]
            assert g["family_unattributed"]["count"] >= 2
            assert g["ledger_problem_unsplit"] >= 2
            # 判别力：含族①关键词的文本必须归族①（规则表非恒空）
            fams, _ = attribute_family("派生视图每跑必变，幂等被破坏")
            assert fams == ["族①"], "族①规则须有判别力"
            fams2, _ = attribute_family("纯描述文本无任何族信号")
            assert fams2 == [], "无信号须未归族"
            return True, "负案：无信号不硬凑、无→不伪造、规则表判别力在场"

    def t_idempotent():
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mk_fixture(root)
            v1 = build_view(root)
            b1 = json.dumps(v1, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
            v2 = build_view(root)
            b2 = json.dumps(v2, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
            m1 = _render_md(v1).encode("utf-8")
            m2 = _render_md(v2).encode("utf-8")
            assert b1 == b2, "同输入两次构建字节级一致"
            assert m1 == m2, "md 伴生视图字节级一致"
            # 不同 dict 插入序也不得影响输出（sort_keys＋显式排序的判别）
            v3 = {"entries": list(reversed(v1["entries"])),
                  "summary": dict(v1["summary"])}
            assert json.dumps(v3["summary"], sort_keys=True) == \
                   json.dumps(v1["summary"], sort_keys=True)
            return True, "两次构建字节一致（sha256 %s…）" % hashlib.sha256(b1).hexdigest()[:12]

    def t_readonly():
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = mk_fixture(root)
            before = {p: p.read_bytes() for p in sorted(gov.iterdir())}
            build_view(root)
            after = {p: p.read_bytes() for p in sorted(gov.iterdir())}
            assert before == after, "构建不得改动任何源文件"
            return True, "构建前后源文件字节守恒（只读纪律）"

    def t_events_absent_then_present():
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = mk_fixture(root)
            v1 = build_view(root)
            assert not v1["sources"][SRC_EVENTS]["exists"], "缺失须如实登记"
            assert v1["honest_gaps"]["repair_events"]["entries"] == 0
            assert not any(e["kind"] == "repair-event" for e in v1["entries"]), \
                "缺失时不得伪造事件条目"
            (gov / "repair-events.jsonl").write_text(
                json.dumps({"round": "R123", "defect": "X", "fix_operator": "Y",
                            "landing": "scripts/z.py", "reverify": "PASS",
                            "cognition_refs": ["C-1"]}, ensure_ascii=False) + "\n",
                encoding="utf-8")
            v2 = build_view(root)
            assert v2["sources"][SRC_EVENTS]["exists"]
            ev = [e for e in v2["entries"] if e["kind"] == "repair-event"]
            assert len(ev) == 1 and ev[0]["landing"] == "scripts/z.py"
            return True, "事件流缺失优雅、产生后可解析"

    def t_event_id_position_independent():
        """R494 AD-1 修复自证：内容派生 id 增删不平移（位置派生必平移）。
        负例判别：旧实现（event-%d % idx）在头部插入后 ev1 的 id 会从
        event-1 平移到 event-2，m1 的键值映射必断言失败。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = mk_fixture(root)
            _NL = "\n"
            ev0 = {"round": "R0", "defect": "Z", "fix_operator": "W",
                   "landing": "z", "reverify": "PASS", "cognition_refs": []}
            ev1 = {"round": "R1", "defect": "A", "fix_operator": "B",
                   "landing": "x", "reverify": "PASS", "cognition_refs": []}
            ev2 = {"round": "R2", "defect": "C", "fix_operator": "D",
                   "landing": "y", "reverify": "PASS", "cognition_refs": []}
            (gov / "repair-events.jsonl").write_text(
                json.dumps(ev1, ensure_ascii=False) + _NL +
                json.dumps(ev2, ensure_ascii=False) + _NL, encoding="utf-8")
            v1 = build_view(root)
            m1 = {e["entry_id"]: e["problem"] for e in v1["entries"]
                  if e.get("kind") == "repair-event"}
            assert len(m1) == 2 and m1, "两事件应得两个内容派生 id：%s" % m1
            # 头部插入新事件：位置派生 id 会全平移；内容派生必须不变
            (gov / "repair-events.jsonl").write_text(
                json.dumps(ev0, ensure_ascii=False) + _NL +
                json.dumps(ev1, ensure_ascii=False) + _NL +
                json.dumps(ev2, ensure_ascii=False) + _NL, encoding="utf-8")
            v2 = build_view(root)
            m2 = {e["entry_id"]: e["problem"] for e in v2["entries"]
                  if e.get("kind") == "repair-event"}
            assert all(m2.get(k) == v for k, v in m1.items()), \
                "内容派生 id 须增删不平移：%s vs %s" % (sorted(m1.items()), sorted(m2.items()))
            return True, "头部插入不平移既有事件 id（AD-1 内容派生身份）"

    case("正案·四源解析", t_positive)
    case("负案·不硬凑不伪造", t_negative)
    case("幂等·两次构建字节一致", t_idempotent)
    case("只读·源字节守恒", t_readonly)
    case("事件流·缺失优雅/产生可解析", t_events_absent_then_present)
    case("AD-1·内容派生身份（头部插入不平移）", t_event_id_position_independent)

    ok = True
    for name, passed, detail in results:
        print("[%s] %s — %s" % ("PASS" if passed else "FAIL", name, detail))
        ok = ok and passed
    return ok, [d for _, p, d in results if not p], len(results)


def main():
    try:  # 控制台编码鲁棒（GBK 控制台打印中文不乱码；不影响输出文件字节）
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="修复轨迹册派生视图（Stage 3 · references/126 §三）")
    ap.add_argument("--refresh", action="store_true", help="构建/更新视图（字节级幂等）")
    ap.add_argument("--selftest", action="store_true", help="跑判别案")
    a = ap.parse_args()
    if a.selftest:
        ok, fails, n = selftest()
        if not ok:
            print("selftest FAILED: %s" % fails)
            sys.exit(1)
        print("selftest: all %d cases PASS" % n)
        return
    if a.refresh:
        refresh()
        return
    summarize()


if __name__ == "__main__":
    main()
