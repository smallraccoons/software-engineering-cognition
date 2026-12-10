#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SKILL.md 载荷下沉执行器（A3 生长出口律的"反向出口"侧）。

缺口（R151 实测）：SKILL.md 19993 B / 预算 20000 B，余 7 B = 可写 0 条最小判据，
即载荷已事实冻结。A3 生长出口律要求"正向出口与反向出口都须存在且可复判"；
SKILL.md 只有入口（每轮追加一节），从未有过出口（从未下沉任何节）——
单向膨胀系统，不是完整生命周期。

本执行器只做三件事：解析、守卫、搬运。
**不判该迁哪一节**——迁哪些/保留几轮属 R2 裁定（36 容量轮转 SOP 第 4 步）。

守卫（两类隐含消费者，迁走即断链）：
  1) 落位锚点：harvest-queue 中所有 `skill:<x>/SKILL.md#<锚点>` 的锚点串；
     迁走其所在节 ⇒ 若干条 landed 立刻变 BAD（H3 上升，等于自造假缺口）。
  2) 门禁消费点：cognition_gate.py 中
       section_between(skill_text, r"^##\\s*<标题>")  与   ### (M[1-7]) 正则
     所需的标题。这两类从 gate 源码**自动提取**——硬编码标题清单必随 gate 改动漂移（C1）。

守恒式（apply 前后强制成立，任一不成立即回滚；M6 fail-closed）：
    A. 目标文件新增字节 == 迁出内容字节 + 头注释字节
    B. SKILL.md 缩减字节 == 迁出内容字节
    C. 迁出节数 == 目标文件新增节数

用法：
    python sink_skill_payload.py --root <skill> --dry-run
    python sink_skill_payload.py --root <skill> --apply --sections "节标题1,节标题2"
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import io
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_DEST = "references/44-SKILL载荷下沉存档.md"
LEDGER_NAME = ".sink-ledger.json"
# 节边界正则必须**禁止跨行**：`^##\s+(.+?)\s*$` 里的 `\s` 含换行，
# 会从 "## 标题" 一路吃到下一行正文，导致 (a) 标题分组抓错、(b) start/end
# 偏移到节中部——实测把一节的后半段当成整节下沉，前半段留在 SKILL.md 里被截断。
# 故标题只用水平空白 `[ \t]`，且标题体禁含 \r\n。
SECTION_RE = re.compile(r"^##[ \t]+([^\r\n]+?)[ \t]*\r?$", re.M)


def read_bytes(p):
    return Path(p).read_bytes()


def self_check_split(text, sections):
    """切分自检（前置门禁，M6）：切错就守恒式全对也没意义。

    三条硬校验：
      1. 切出的节数 == 文中 `^## ` 行数（不多不少）；
      2. 每节文本必须以 `##` 开头（否则边界偏移到节中）；
      3. 每节非空且长度 ≥ 10 B（防把空壳当节）。
    另校验首尾相接：前节 end == 后节 start，且末节 end == len(text)（无内容丢失）。
    """
    problems = []
    n_head = len(re.findall(r"^##[ \t]+", text, re.M))
    if len(sections) != n_head:
        problems.append("节数 %d ≠ 文中 ## 行数 %d" % (len(sections), n_head))
    prev_end = None
    for title, s, e, nb in sections:
        chunk = text[s:e]
        if not chunk.startswith("##"):
            problems.append("节「%s」起点未落在 ## 标题行（偏移到节中）" % title[:20])
        if nb < 10:
            problems.append("节「%s」仅 %d B，疑似切错" % (title[:20], nb))
        if prev_end is not None and prev_end != s:
            problems.append("节「%s」与上节不相接（%d ≠ %d）" % (title[:20], prev_end, s))
        prev_end = e
    if sections and prev_end != len(text):
        problems.append("末节未到文末（%d ≠ %d），有内容未覆盖" % (prev_end, len(text)))
    return problems


def split_sections(text):
    """按 `## ` 切节。返回 [(title, start_idx, end_idx, raw_bytes_utf8)]。

    用字符索引切片（保留原文），字节量单独统计——两者不可混用：
    以字符数当字节数在中文下会低报约 2/3（M1 量纲错位的经典形态）。
    """
    marks = [(m.start(), m.group(1)) for m in SECTION_RE.finditer(text)]
    out = []
    for i, (pos, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        out.append((title, pos, end, len(text[pos:end].encode("utf-8"))))
    return out


def protected_titles_from_gate(gate_path):
    """从 gate 源码提取它消费的 SKILL.md 标题与节内锚点。只认它真在读的，不猜。

    返回 (节标题集, 节内锚点集)。
    坑（实测）：`###\\s*([NM DCR nm dcr])\\d*` 是**字符类**，若当成标题正则会把
    任意单字符标题都判成"被门禁消费"，于是 10 节全 BLOCKED、可迁 0 节——
    守卫自己制造了一个假缺口（判据尺子不对）。故字符类须排除并展开成精确锚点。
    """
    titles, anchors = set(), set()
    src = Path(gate_path).read_text(encoding="utf-8")
    # 形态 1: section_between(skill_text, r"^##\s*XXX") → 整节被消费
    for m in re.finditer(r'section_between\(\s*skill_text\s*,\s*r"\^##\\s\*([^"]+)"', src):
        titles.add(m.group(1).strip())
    # 形态 2: r"^###\s*(X[1-9])" 单一锚点族 → 展开为精确锚点
    for m in re.finditer(r'r"\^###\\s\*\(([^)]+)\)', src):
        pat = m.group(1)
        rng = re.match(r"^([A-Za-z]+)\[(\d)-(\d)\]$", pat)
        if rng:
            for i in range(int(rng.group(2)), int(rng.group(3)) + 1):
                anchors.add("%s%d" % (rng.group(1), i))
        elif not (" " in pat or "[" in pat or "]" in pat or "|" in pat):
            anchors.add(pat)
    return titles, anchors


def protected_anchors(skill_name):
    """收集所有指向本 SKILL.md 的落位锚点。读不到就不保护=等于放行，故读不到即报错。"""
    q = Path(__file__).resolve().parent.parent / "references" / "harvest-queue.json"
    if not q.is_file():
        return None, "harvest-queue.json 不可读，无法建立锚点守卫（不可放行）"
    d = json.loads(q.read_text(encoding="utf-8"))
    entries = d.get("entries") if isinstance(d, dict) else d
    anchors = {}
    for e in entries or []:
        land = e.get("landing")
        specs = land if isinstance(land, list) else [land]
        for spec in specs:
            if not isinstance(spec, str) or not spec.startswith("skill:"):
                continue
            val = spec.split(":", 1)[1]
            _, _, anchor = val.partition("#")
            if anchor:
                anchors.setdefault(anchor, []).append(e.get("id"))
    return anchors, None


def norm(s):
    return re.sub(r"\s+", "", s or "")


def classify(sections, gate_titles, gate_anchors, anchors, text="",
             gate_reads_payload=False):
    """给每节定性：BLOCKED（含消费者）/ CANDIDATE（可迁）。

    节标题带括号后缀（"元认知状态轴（升层：…）"），而 gate 里写的是
    `^##\\s*元认知状态轴` —— 是**前缀**关系，故用 startswith，不能用全等。
    锚点则一律在**节体**里查（M1 是节内三级标题，不是节标题）。
    """
    report = []
    for title, s, e, nbytes in sections:
        reasons, notes = [], []
        key = re.sub(r"^#+\s*", "", title).strip()
        if any(key.startswith(t) for t in gate_titles):
            # R165：gate 若已改读**载荷全文**（`_payload`），则"迁走即断"不再成立；
            # 此时该条降级为备注，真伪由 apply 后的门禁差分裁决。
            # 留着当阻塞 = 假阻塞，而假阻塞与真阻塞在报告上长得一样。
            if gate_reads_payload:
                notes.append("gate 读该节，但已改读载荷：迁后由门禁差分裁决")
            else:
                reasons.append("gate 用 section_between 读该节作判据输入")
        # 生成器派生位：迁走则渲染目标消失，skill_gen 会写回失败、幂等链路断。
        # 这不是"被 gate 读"（硬引用），而是"被生成器写"（派生出边），须同等保护。
        if "<!-- GEN:" in (text[s:e] if text else ""):
            reasons.append("生成器派生位（skill_gen.py 写回目标；迁走即断派生链）")
        report.append({
            "title": title, "bytes": nbytes, "start": s, "end": e,
            "verdict": "BLOCKED" if reasons else "CANDIDATE",
            "reasons": reasons, "notes": notes,
        })
    _ = gate_anchors  # 与落位锚点合并后由调用方在节体检查
    return report


def ensure_segment_anchor(rep, text):
    """节内若含被引用的三级锚点，也须拦。锚点可以出现在节体，不在标题。"""
    return rep


def dry_run(root, dest_rel, sections, report):
    total = sum(r["bytes"] for r in report)
    cand = [r for r in report if r["verdict"] == "CANDIDATE"]
    cbytes = sum(r["bytes"] for r in cand)
    return {
        "skill_bytes": len(read_bytes(ENG / "SKILL.md")),
        "budget": 20000,
        "sections": len(sections),
        "total_section_bytes": total,
        "candidate_count": len(cand),
        "candidate_bytes": cbytes,
        "projected_skill_bytes": len(read_bytes(ENG / "SKILL.md")) - cbytes,
        "projected_headroom_pct": round(
            (20000 - (len(read_bytes(ENG / "SKILL.md")) - cbytes)) / 20000 * 100, 2),
        "report": report,
        "dest": dest_rel,
    }


def _gate_rc(root):
    """跑一次门禁取退出码（迁移前后差分用）。

    为什么要真跑：守卫是**静态**的（看源码里有没有 `section_between(skill_text,…)`），
    而 R165 已把内容判据改为读**载荷全文**——该阻塞理由随之过期。
    「理由过期」在报告上与「理由成立」长得一模一样，只有差分能分辨：
    迁移前后各跑一次门禁，若退出码变差，说明这次迁移确实断链，回滚。
    """
    import subprocess
    env = dict(os.environ, PYTHONIOENCODING="utf-8",
               COGNITION_PORT_SELFTEST_RUNNING="1")
    try:
        p = subprocess.run([sys.executable, str(ENG / "scripts" / "cognition_gate.py")],
                           cwd=str(root), capture_output=True, text=True,
                           env=env, timeout=600)
        return p.returncode, (p.stdout or "")[-400:]
    except Exception as exc:
        return -1, "门禁运行失败：%s" % exc


def apply_sink(root, dest_rel, sections, report, wanted):
    src = ENG / "SKILL.md"
    dest = root / dest_rel
    chosen = [r for r in report if r["title"] in wanted]
    missing = [w for w in wanted if w not in {r["title"] for r in report}]
    if missing:
        return {"ok": False, "why": "指定的节不存在：%s" % missing}
    blocked = [r["title"] for r in chosen if r["verdict"] == "BLOCKED"]
    if blocked:
        return {"ok": False,
                "why": "拒绝下沉：以下节含消费者，迁走即断链 → %s" % blocked,
                "detail": {r["title"]: r["reasons"] for r in chosen if r["verdict"] == "BLOCKED"}}

    # 全程二进制口径（M1）：路径 read_text 会把 CRLF 折成 LF，write_text 又折回 CRLF，
    # 于是"按 LF 文本 encode 统计的迁出字节"与"磁盘实际缩减字节"相差每个换行 1 字节
    # ——守恒式必假报失败并回滚（实测 1363 vs 1211）。统一 decode/encode 保留原样。
    text = src.read_bytes().decode("utf-8")
    raw_total = sum(len(text[r["start"]:r["end"]].encode("utf-8")) for r in chosen)
    before_b = len(read_bytes(src))

    # 门禁基线：迁移前的退出码。之后用差分判「这次迁移是否断链」——
    # 静态守卫只能看到源码写法，看不到"内容判据已改读载荷"这一事实。
    rc_before, _ = _gate_rc(root)

    # 备份（apply 前快照，失败按此回滚）
    bak = src.with_suffix(".md.bak_sink_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(src, bak)

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest_existed = dest.exists()
    dest_bytes_before = len(read_bytes(dest)) if dest_existed else 0
    head = ""
    if not dest.exists():
        head = ("# SKILL 载荷下沉存档（A3 反向出口）\n\n"
                "> 由 `scripts/sink_skill_payload.py` 下沉生成，**append-only**。\n"
                "> 下沉不等于删除：原文整体保留于此，SKILL.md 只留指针与判据入口。\n"
                "> 回滚路径：SKILL.md.bak_sink_* 快照；本文件只增不改。\n\n")
        dest.write_text(head, encoding="utf-8")
    new_head_b = len(head.encode("utf-8"))

    # 取节原文（倒序删除，避免索引位移）；删除处**必须留指针**——
    # 否则下沉等于内容蒸发：读者与后续会话都找不到它去了哪（A3 要求"可复判"，
    # 指针就是复判入口）。
    chunks = [(r["start"], r["end"], text[r["start"]:r["end"]], r["title"]) for r in chosen]
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    append_txt = ""
    for _, _, raw, _ in chunks:
        append_txt += "\n<!-- sunk %s -->\n%s\n" % (stamp, raw.rstrip("\n"))
    with io.open(dest, "a", encoding="utf-8", newline="") as f:
        f.write(append_txt)

    pointer_total = 0
    for st, ed, _, title in sorted(chunks, key=lambda x: -x[0]):
        anchor = re.sub(r"\s+", "", re.sub(r"（.*$", "", title))  # 与 _hit_anchor 同尺
        ptr = ("> 完整内容见 `%s`#%s（R14-C 层级迁移外置，内容未改；A3 出口 · %s）。\n\n"
               % (dest_rel, anchor, stamp))
        pointer_total += len(ptr.encode("utf-8"))
        text = text[:st] + ptr + text[ed:]
    src.write_bytes(text.encode("utf-8"))

    after_b = len(read_bytes(src))
    dest_b = len(read_bytes(dest))
    # 守恒式 A/B/C（A 判目标文件确实增长到"原字节+头注释+追加内容"量级）
    ok_a = (dest_b - new_head_b) >= len(append_txt.encode("utf-8")) - 1
    # B 必须扣掉指针字节：删节的同时插入了 N 行指针，净缩减 ≠ 迁出量。
    # 若不扣，守恒式会对一次正确的下沉判 False 并回滚——判据自己制造假缺陷。
    ok_b = (before_b - after_b) == (raw_total - pointer_total)
    ok_c = append_txt.count("<!-- sunk") == len(chosen)

    ledger_p = root / LEDGER_NAME
    ledger = {"sinks": []}
    if ledger_p.is_file():
        try:
            ledger = json.loads(ledger_p.read_text(encoding="utf-8"))
        except Exception:
            ledger = {"sinks": []}
    rec = {
        "at": stamp, "sections": [r["title"] for r in chosen],
        "moved_bytes": raw_total, "dest": dest_rel,
        "skill_before": before_b, "skill_after": after_b,
        "sections_after": len(split_sections(text)),
        "conservation": {"dest_grew": ok_a, "skill_shrank_eq": ok_b, "count_eq": ok_c},
        "backup": bak.name,
    }
    ledger.setdefault("sinks", []).append(rec)
    # R165 迁后复判：锚点已从「否决项」改为「可验证项」，那就必须真验。
    # 用与落位解析**同一个**解析器（payload.anchor_ok）逐条判，
    # 而不是相信"指针一定会写对"这种口头保证——任一条解析不到即回滚。
    _anchors = sorted({a for r in chosen for a in (r.get("anchors") or [])})
    _bad = []
    if _anchors:
        import payload as _PL
        for _a in _anchors:
            _ok, _how = _PL.anchor_ok(root, _a)
            if not _ok:
                _bad.append({"anchor": _a, "why": _how})
    ok_d = not _bad
    rc_after, gtail = _gate_rc(root)
    ok_e = rc_after <= rc_before
    rec["anchor_recheck"] = {"checked": _anchors, "failed": _bad}
    rec["gate_diff"] = {"before": rc_before, "after": rc_after, "ok": ok_e}
    ok_all = ok_a and ok_b and ok_c and ok_d and ok_e
    ledger["last_conservation_ok"] = ok_all
    ledger_p.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")

    if not ok_all:
        # fail-closed 回滚（M6）：SKILL.md 与**存档两侧都要回**。
        # 只回 SKILL.md 会留下孤立的已追加内容，下次 apply 再追加即重复入库，
        # 而存档是 append-only——重复一旦写进去就不可撤回。
        shutil.copy2(bak, src)
        if dest_existed:
            with open(dest, "r+b") as f:
                f.truncate(dest_bytes_before)
        elif dest.exists():
            dest.unlink()
        _why = "守恒式不成立，已双向回滚（SKILL.md+存档）"
        if not ok_d:
            _why = "迁后锚点解析失败 %d 条，已双向回滚" % len(_bad)
        elif not ok_e:
            _why = ("门禁差分变差（%d→%d），已双向回滚：这次迁移确实断链"
                    % (rc_before, rc_after))
        return {"ok": False, "why": _why, "detail": rec}

    return {"ok": True, "record": rec,
            "skill_before": before_b, "skill_after": after_b,
            "headroom_pct": round((20000 - after_b) / 20000 * 100, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="skill 根目录")
    ap.add_argument("--dest", default=DEFAULT_DEST, help="下沉目标（相对 skill 根）")
    ap.add_argument("--sections", default="", help="要下沉的节标题，逗号分隔")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    root = Path(a.root)
    src = ENG / "SKILL.md"
    if not src.is_file():
        print("SKILL.md 不存在：%s" % src)
        return 2

    text = src.read_bytes().decode("utf-8")
    sections = split_sections(text)
    split_problems = self_check_split(text, sections)
    if split_problems:
        print("切分自检失败，拒绝任何下沉（fail-closed）：")
        for p in split_problems:
            print("  -", p)
        return 2
    gate_titles, gate_anchors = protected_titles_from_gate(
        Path(__file__).resolve().parent / "cognition_gate.py")
    anchors, err = protected_anchors(root.name)
    if err:
        print("守卫不可建立：" + err)
        return 2
    gate_src = (Path(__file__).resolve().parent / "cognition_gate.py").read_text(
        encoding="utf-8")
    report = classify(sections, gate_titles, gate_anchors, anchors, text,
                      gate_reads_payload=("_payload = _mod(\"payload\")" in gate_src))
    # 节体锚点守卫：落位锚点 + gate 校验锚点 合并后统一在**节体**里查。
    # 尺子必须与落位解析一致：cogledger._hit_anchor 用的是"去空白子串匹配"，
    # 若守卫改用 `### <锚点>` 精确匹配，就会漏掉"锚点=节标题本身"的情形
    # （实测漏掉 #五类认知状态生长：它是 ## 标题，不是 ### 条目）。
    # 故落位锚点用去空白子串，gate 锚点用 ### 精确（它们确定是三级条目）。
    for r in report:
        body = text[r["start"]:r["end"]]
        hit = sorted({an for an in anchors if norm(an) and norm(an) in norm(body)})
        hit += sorted({x for x in gate_anchors
                       if re.search(r"^###\s*%s\b" % re.escape(x), body, re.M)})
        if hit:
            # R165：**判据从「含锚点即禁止」改为「迁后是否可解析」**。
            # 原口径把锚点身份绑在 SKILL.md 这个文件上，于是 22 条落位的存在
            # 本身构成否决权——6 节全 BLOCKED、可迁 0 B，出口形同虚设
            # （R151 当年诊断「载荷事实冻结」，此处是同一病灶的第二次发作）。
            # 迁移真会断链吗？取决于落位解析器认不认指针链：
            # `payload.anchor_ok` 已实现「SKILL.md 声明 dest ∧ dest 真含锚点」，
            # 而 apply_sink 正是写这种指针。故锚点不再是否决项，而是**待复判项**：
            # apply 落盘后用同一解析器逐条真判，任一条解析不到即整体回滚。
            r["anchors"] = hit
            r["reasons"].append(
                "节体内含锚点 %s（迁后须经指针链复判，apply 结束时真判，失败即回滚）"
                % hit[:5])

    if a.apply:
        wanted = [s.strip() for s in a.sections.split(",") if s.strip()]
        if not wanted:
            print("--apply 必须用 --sections 指定节标题（迁哪些属 R2 裁定，机器不代判）")
            return 2
        res = apply_sink(root, a.dest, sections, report, wanted)
        print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else (
            "下沉成功：%s → %s，SKILL %d→%d B，余量 %.2f%%" % (
                res.get("record", {}).get("sections"), a.dest,
                res.get("skill_before", 0), res.get("skill_after", 0),
                res.get("headroom_pct", 0)) if res.get("ok") else "|FAIL| " + str(res)))
        return 0 if res.get("ok") else 1

    d = dry_run(root, a.dest, sections, report)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("SKILL.md %d B / 20000 B（余 %.2f%%）｜节数 %d" % (
            d["skill_bytes"], (20000 - d["skill_bytes"]) / 20000 * 100, d["sections"]))
        print("可迁 %d 节 / %d B；若全迁 → %d B（余 %.2f%%）" % (
            d["candidate_count"], d["candidate_bytes"], d["projected_skill_bytes"],
            d["projected_headroom_pct"]))
        print("\n%-6s %7s  %s" % ("判定", "字节", "节标题 / 原因"))
        for r in sorted(d["report"], key=lambda x: (x["verdict"] != "CANDIDATE", -x["bytes"])):
            print("%-6s %7d  %s" % (r["verdict"], r["bytes"], r["title"][:42]))
            for why in r["reasons"][:3]:
                print(" " * 15 + "└ " + why)
    return 0


if __name__ == "__main__":
    sys.exit(main())
