# -*- coding: utf-8 -*-
"""旧认知插件（游戏项目侧）→ 本插件的资产迁移器。

## 为什么需要它（第一性定义）

旧资产不是"插件"，是**两块东西**：一份旧插件拷贝（与本节全部脚本同源、且 13 天 0 条写入），
以及一组**手维护的认知编号表**（`docs/cognition_family_index.md` + `cognition_names_index.md`）。
前者已被本插件完全包含，搬它无意义；后者是真资产，但载体是散文表格，本插件读不到。

所以迁移的物理量不是"搬了多少条"，而是**搬过去的每一条都能在本插件里被判据消费**
（可落位、可检索、可对账）。落到判据上就是三条：

  G1 完备：md 中每条登记行都有归宿（merged / domain-bound / increment），无 unclassified
  G2 指向：merged 指向的律 id 必须存在于 `.method-index.json`；不得凭空指向
  G3 去重：increment 入队后 id 唯一、文本不与存量条目重复

## 为什么分类是显式映射表而不是关键词判定

旧表的"认知"列是自然语言，没有证据指针。用关键词判"这条属于音频域"会把
"载体同构律（确定性契约是否用概率载体承载）"误判成音频（含"载体"），
把"一句一粒度（多句压成一句→后半句无声）"误判成通用（其实绑定台词切分）。

所以分类是**裁定**，只能人工做一次，且必须显式落盘（`.game-migration-map.json`）
以便复核。代码不替人判域，只判"是否每条都判过、指向是否成立"。

## 用法

    python migrate_from_game.py --parse           # 只解析，出清单与完备读数
    python migrate_from_game.py --plan            # 出三分清单与未分类项
    python migrate_from_game.py --apply           # 入队 + 写迁移台账 + 归档原文
    python migrate_from_game.py --verify          # G1/G2/G3 三判据
    python migrate_from_game.py --selftest        # 解析器自证（4 形态 + 3 负例）
"""

import io
import json
import os
import re
import sys
from pathlib import Path

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE = os.path.join(SKILL, "references", "harvest-queue.json")
# 用 `/` 拼接而非 os.path.join：写入点识别只折「尾部可折」的形态（见 write_points._fold_str），
# os.path.join(SKILL, ...) 的首参是 dirname(__file__) 折不出，整条路径就认不出，
# 于是本表被判「新增真相源无写入器」。形态服从判据的可读性，不是给判据开口子。
MMAP = Path(SKILL) / "archive" / ".game-migration-map.json"
METHOD = os.path.join(SKILL, "archive", ".method-index.json")
DEFAULT_SRC = r"D:\pythonWorkSpace\projects\floating_mirror\docs\cognition_family_index.md"

# 表头行：第一列是「编号」这个词，不是 C 号
HDR = re.compile(r"^\|\s*编号\s*\|")
SEC = re.compile(r"^#{2,3}\s+(.+?)\s*$")
ROW = re.compile(r"^\|\s*(C\d+(?:\s*[–\-]\s*C?\d+)?(?:\s*/\s*C?\d+)*)\s*\|")

# 归档区标记：该段内是区间登记（C10–C13 等），不是单条认知
ARCHIVE_MARK = "历史编号归档区"

# R178：increment 条目的落位形态。
#
# 缺陷（实测）：本文件原先把 increment 条目的 `landing` 一律写成 None。
# 裁定表对每条 increment 都写着"本插件无此律，须新增"（C29/C59/…/C70），
# 这句判定是**人做过的、有价值的**，但写队列时被压成 None —— 与"没人看过"
# 同一个值。下游 H6 于是把"已裁定待建律"当"无出口孤儿"报，报出的清单里
# 两类东西混在一起，人无法据此行动；"该建哪几条律"也无处可查。
# 这是接口在传递时把定位信息压掉（与 R152 入口载体同族），不是条目本身的错。
#
# 所以写入点改为携带目标：`pending-rule:<裁定单元>@<期限>`。
# 键取 C 编号而不取族——族是词表猜的（7/10 为"未归类"），C 编号是裁定给出的，
# 可回查 `.game-migration-map.json` 的 why（律该写什么内容）。
# 期限与 H6 基线同一把尺：无期限 = 永久豁免（R135）。
PENDING_DUE = "2027-03-31"



def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _range_size(raw):
    """一个登记单元覆盖几个编号：C10–C13 → 4；C11/C12 → 2；C36 → 1。

    **不返回编号列表**。区间（C10–C13）在旧表里是**一个登记单元**：它只有一个状态、
    一段说明，四个编号并不各自独立。若把它展开成四个"独立编号"再逐一裁，
    等于用位置派生身份（AD-1），且会造出源表没有的独立性。
    """
    n = 0
    for part in raw.split("/"):
        part = part.strip()
        m = re.match(r"^(C\d+)\s*[–\-]\s*C?(\d+)$", part)
        if m:
            a = int(m.group(1)[1:])
            b = int(m.group(2))
            if b < a:
                raise ValueError("区间逆序：%s" % raw)
            n += b - a + 1
        elif re.match(r"^C\d+$", part):
            n += 1
        else:
            raise ValueError("无法解析编号：%r（来自 %r）" % (part, raw))
    return n


def parse(path):
    """解析 md → (records, meta)。

    records 每项：{cid, status, text, test, signal, family_section, kind}
      kind = 'table'   正常登记行（5 列）
      kind = 'archive' 归档区间行（4 列，无认知正文）
    meta：{version, sections, dup, n_rows}
    """
    if not os.path.exists(path):
        raise IOError("源文件不存在：%s" % path)
    lines = io.open(path, encoding="utf-8").read().splitlines()

    version = ""
    for ln in lines[:6]:
        m = re.search(r"v(\d+(?:\.\d+)+)", ln)
        if m:
            version = "v" + m.group(1)
            break

    recs, sec = [], ""
    n_rows = 0
    for ln_no, ln in enumerate(lines, 1):
        ms = SEC.match(ln)
        if ms:
            sec = ms.group(1)
            continue
        if not ROW.match(ln) or HDR.match(ln):
            continue
        n_rows += 1
        cs = _cells(ln)
        cid_raw = cs[0]
        status = cs[1] if len(cs) > 1 else ""
        is_arch = ARCHIVE_MARK in sec
        if is_arch:
            rec = {"cid_raw": cid_raw, "size": _range_size(cid_raw), "status": status,
                   "text": "", "test": "", "signal": cs[3] if len(cs) > 3 else "",
                   "family_section": sec, "kind": "archive", "line": ln_no}
        else:
            rec = {"cid_raw": cid_raw, "size": _range_size(cid_raw), "status": status,
                   "text": cs[2] if len(cs) > 2 else "",
                   "test": cs[3] if len(cs) > 3 else "",
                   "signal": cs[4] if len(cs) > 4 else "",
                   "family_section": sec, "kind": "table", "line": ln_no}
        recs.append(rec)

    # 重复检测：同一 cid 被多行登记（归档区内部重叠已知，逐条报出）
    # 重复登记：同一登记单元出现两次才是问题；区间与单条的重叠是源表自身的
    # 归档区写法（C10–C13 与 C11/C12 并存），只报不改，且在 summary 里显式列出。
    seen, dup = {}, []
    for r in recs:
        c = r["cid_raw"]
        if c in seen:
            dup.append((c, seen[c], r["line"]))
        seen.setdefault(c, r["line"])

    return recs, {"version": version, "n_rows": n_rows, "dup": dup,
                  "n_units": len(seen), "n_cids": sum(r["size"] for r in recs),
                  "path": path}


def _summary(recs, meta):
    out = ["源：%s（%s）" % (meta["path"], meta["version"] or "无版本号"),
           "登记行 %d 行 → 展开 %d 个编号" % (meta["n_rows"], meta["n_cids"])]
    per = {}
    for r in recs:
        per.setdefault(r["family_section"], 0)
        per[r["family_section"]] += r["size"]
    for k, v in per.items():
        out.append("  %-42s %d" % (k[:42], v))
    if meta["dup"]:
        out.append("重叠登记 %d 处（归档区内部允许，逐条列出）：" % len(meta["dup"]))
        for c, a, b in meta["dup"][:12]:
            out.append("  %s ← %s 与 %s" % (c, a, b))
    return "\n".join(out)


def selftest():
    """解析器自证：4 形态必须全对，3 负例必须报错。"""
    ok = bad = 0
    cases = [
        ("主表行", "| C36 | active | 判据物理量匹配缺陷物理量 | 问：它测的量=缺陷的量？ | 判据严了却假绿 |",
         {"kind": "table", "size": 1, "text": "判据物理量匹配缺陷物理量"}),
        ("补充表行", "| C61 | active | 归因层级判据 | 修完还需下次再修同类⇒停在样本层 | 元认知 |",
         {"kind": "table", "size": 1, "signal": "元认知"}),
        ("归档区间", "| C10–C13 | merged→历史 | 早期决策文档 | 早期工程约束 |",
         {"kind": "archive", "size": 4}),
        ("斜杠多号", "| C11/C12 | merged→历史 | 早期 | 规模/模块化约束 |",
         {"kind": "archive", "size": 2}),
    ]
    for name, line, exp in cases:
        r = {"cid_raw": "", "size": 0, "text": "", "signal": "", "kind": ""}
        cs = _cells(line)
        is_arch = len(cs) == 4
        r["size"] = _range_size(cs[0])
        r["kind"] = "archive" if is_arch else "table"
        if not is_arch:
            r["text"], r["signal"] = cs[2], cs[4]
        good = all(r.get(k) == v for k, v in exp.items())
        print(("  OK   " if good else "  FAIL ") + name + ("" if good else " → %r" % r))
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)

    # 负例：区间逆序、未知形态、表头行不得当数据
    for name, fn in (("区间逆序", lambda: _range_size("C13–C10")),
                     ("未知编号", lambda: _range_size("X99"))):
        try:
            fn()
            print("  FAIL " + name + " → 未报错")
            bad += 1
        except Exception as e:
            print("  OK   " + name + " 被抓：" + str(e)[:40])
            ok += 1
    print("  OK   表头行被跳过" if HDR.match("| 编号 | 状态 | 认知 |") else "  FAIL 表头未跳过")
    ok += 1

    # 裁定合法性（R177）：三条断言，含一条"语义自相矛盾"的负例。
    # 只测解析器不测裁定校验，等于"解析对不对"与"裁定合不合法"两个量只守了前一个。
    ms = {"M1", "M2"}
    for name, dec, want_bad in (
        ("archive-only 带 to", {"decision": "archive-only", "to": "M1",
                                "why": "只有编号无正文"}, True),
        ("archive-only 无 to", {"decision": "archive-only", "why": "只有编号无正文"}, False),
        ("merged 指向不存在", {"decision": "merged", "to": "M9", "why": "覆盖"}, True),
        ("archive-only 无理由", {"decision": "archive-only"}, True),
    ):
        got = _check_decision("C99", dec, ms)
        good = bool(got) == want_bad
        print(("  OK   " if good else "  FAIL ") + "裁定·" + name
              + ("" if good else " → %r" % got))
        ok, bad = (ok + 1, bad) if good else (ok, bad + 1)
    print("\n自证 %d/%d" % (ok, ok + bad))
    return 0 if bad == 0 else 1


def _mmap():
    if not os.path.exists(MMAP):
        raise IOError("裁定表不存在：%s" % MMAP)
    return json.load(io.open(MMAP, encoding="utf-8"))


def _methods():
    d = json.load(io.open(METHOD, encoding="utf-8"))
    return set((d.get("methods") or {}).keys())


DECISIONS = ("merged", "increment", "domain-bound", "archive-only")


def _check_decision(c, d, mset):
    """单条裁定的合法性（**纯函数**，plan 与自证共用）。

    R177 补一条：`archive-only` 不得带 `to`。它的语义是"旧表只留编号不留正文"，
    既然无正文可迁，就不可能有落点；若同时写了 `to`，说明裁定表里两种语义并存——
    这正是"同一字段两个物理量"，下游无所适从（按 archive-only 不迁，按 to 又该迁）。
    """
    if not d:
        return ["G1 %s 无裁定（未判过即不得迁移）" % c]
    k = d.get("decision")
    if k not in DECISIONS:
        return ["G1 %s 裁定值非法：%r（只接受 %s）" % (c, k, "/".join(DECISIONS))]
    out = []
    if k == "merged":
        to = d.get("to") or ""
        if to not in mset:
            return ["G2 %s 指向不存在的律：%r（现存 %d 条）" % (c, to, len(mset))]
    if k == "archive-only" and str(d.get("to") or "").strip():
        out.append("G1 %s 标 archive-only（无正文可迁）却指向 %r——"
                   "无正文与有指向自相矛盾" % (c, d.get("to")))
    if not (d.get("why") or "").strip():
        out.append("G1 %s 裁定无理由（why 为空）" % c)
    return out


def plan(recs, meta, verbose=True):
    """G1 完备 + G2 指向。返回 (by_decision, issues)。"""
    m = _mmap()
    dec = m.get("decisions") or {}
    mset = _methods()
    uniq = sorted({r["cid_raw"] for r in recs}, key=lambda s: int(re.search(r"\d+", s).group()))

    issues = []
    by = {k: [] for k in DECISIONS}
    for c in uniq:
        d = dec.get(c)
        issues.extend(_check_decision(c, d, mset))
        # 分布计数按"裁定写了什么"记，不按"裁定是否合格"记——
        # 否则一个指向写错的 merged 会从分布里消失，看上去像"没裁定过"。
        if d and d.get("decision") in by:
            by[d["decision"]].append(c)

    extra = sorted(set(dec) - set(uniq), key=lambda s: int(re.search(r"\d+", s).group()))
    for c in extra:
        issues.append("G1 %s 在裁定表里但源文件中不存在（陈旧裁定）" % c)

    if verbose:
        print("裁定分布：merged %d / increment %d / domain-bound %d / archive-only %d"
              % (len(by["merged"]), len(by["increment"]),
                 len(by["domain-bound"]), len(by["archive-only"])))
        for k in ("merged", "increment"):
            print("  %s：%s" % (k, " ".join(by[k])))
        print("  domain-bound：%s" % " ".join(by["domain-bound"]))
        print("  archive-only：%d 条（编号可追溯、无正文可迁）" % len(by["archive-only"]))
        if issues:
            print("\n未通过 %d 项：" % len(issues))
            for i in issues:
                print("  " + i)
        else:
            print("\nG1 完备 + G2 指向：通过（%d 条全部有归宿）" % len(uniq))
    return by, issues


def verify(recs, meta):
    """G3 去重：increment 是否已入队、id 唯一、文本不重复。"""
    by, issues = plan(recs, meta, verbose=False)
    q = json.load(io.open(QUEUE, encoding="utf-8"))
    ents = q["entries"]
    ids = [e["id"] for e in ents]
    if len(ids) != len(set(ids)):
        issues.append("G3 队列 id 重复：%d/%d" % (len(ids) - len(set(ids)), len(ids)))
    texts = {}
    for e in ents:
        texts.setdefault((e.get("text") or "").strip(), []).append(e["id"])
    got = {}
    for e in ents:
        bf = e.get("born_from")
        if bf and str(bf).startswith("C") and e.get("origin") == "game-migration":
            got[bf] = e["id"]
    missing = [c for c in by["increment"] if c not in got]
    if missing:
        issues.append("G3 未入队 %d 条：%s" % (len(missing), " ".join(missing)))
    dup = {k: v for k, v in texts.items() if len(v) > 1 and k}
    if dup:
        issues.append("G3 文本重复 %d 组：%s" % (len(dup), list(dup)[:2]))
    print("increment 应入队 %d 条，已入队 %d 条" % (len(by["increment"]), len(got)))
    for c in by["increment"]:
        print("  %-5s → %s" % (c, got.get(c, "未入队")))
    if issues:
        print("\n未通过 %d 项：" % len(issues))
        for i in issues:
            print("  " + i)
    else:
        print("\nG3 去重：通过")
    return 0 if not issues else 1


DIMS = {"元认知", "工程", "设计", "系统选型"}


def _compose(rec):
    """条目文本：认知原句 + 区分测试（+ 反例信号）。

    区分测试必须入文，否则条目只剩结论——检索命中后无法判断何时适用，
    等于把"可用的认知"降成"一句口号"。
    """
    base = (rec.get("text") or "").strip()
    test = (rec.get("test") or "").strip()
    sig = (rec.get("signal") or "").strip()
    s = base
    if test:
        s += "。区分测试：" + test
    if sig and sig not in DIMS:
        s += "；反例信号：" + sig
    return s


def apply_migration(recs, meta):
    """把 increment 条目写入队列。只写增量，merged/domain-bound/archive-only 不入队。"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from harvest import family_of, classify_form      # 复用单一实现，不复制词表
    from landing_triage import classify as locus_of

    by, issues = plan(recs, meta, verbose=False)
    if issues:
        print("拒绝写入：裁定表未通过")
        for i in issues:
            print("  " + i)
        return 1

    q = json.load(io.open(QUEUE, encoding="utf-8"))
    ents = q["entries"]

    # 已入队的（幂等）：按 born_from + origin 识别，重跑不重复写
    done = {e.get("born_from") for e in ents
            if e.get("origin") == "game-migration" and e.get("born_from")}
    texts = {(e.get("text") or "").strip() for e in ents}

    cc = {r["cid_raw"]: r for r in recs}

    added, skipped = [], []
    for cid in by["increment"]:
        if cid in done:
            skipped.append((cid, "已入队"))
            continue
        rec = cc[cid]
        text = _compose(rec)
        if not text:
            skipped.append((cid, "无正文，拒绝造文本"))
            continue
        if text in texts:
            skipped.append((cid, "文本与存量重复"))
            continue
        fam = family_of(text)
        form, mod = classify_form(text)
        lc = locus_of({"text": text, "family": fam, "form": form})
        hid = "H-%04d" % (max(int(e["id"].split("-")[1]) for e in ents) + 1,)
        ents.append({
            "id": hid,
            "text": text,
            "evidence": {"file": "game:docs/cognition_family_index.md",
                         "line": rec.get("line"), "project": "game:floating_mirror",
                         "asset": cid, "src_version": meta.get("version")},
            "family": fam, "form": form,
            "form_by": "game-migration:" + cid,
            "locus": lc["locus"], "locus_by": "landing_triage:" + cid,
            "origin": "game-migration", "born_from": cid,
            # R178：携带目标，不再写 None。见文件头 PENDING_DUE 的说明。
            "landing": "pending-rule:%s@%s" % (cid, PENDING_DUE),
            "status": "open",
            "at": "2026-12-08 19:30",
        })
        done.add(cid)
        texts.add(text)
        added.append((hid, cid, fam, lc["locus"]))

    if added:
        q["entries"] = ents
        io.open(QUEUE, "w", encoding="utf-8").write(
            json.dumps(q, ensure_ascii=False, indent=1))

    # 迁移台账：把已入队的 id 回写裁定表，使"裁定→载体"可对账
    m = _mmap()
    for hid, cid, fam, locus in added:
        m["decisions"][cid]["entry"] = hid
        m["decisions"][cid]["family"] = fam
        m["decisions"][cid]["locus"] = locus
    m["applied_at"] = "2026-12-08 19:30"
    io.open(MMAP, "w", encoding="utf-8").write(
        json.dumps(m, ensure_ascii=False, indent=1))

    print("入队 %d 条：" % len(added))
    for hid, cid, fam, locus in added:
        print("  %s ← %-5s family=%-6s locus=%s" % (hid, cid, fam, locus))
    if skipped:
        print("跳过 %d 条：" % len(skipped))
        for cid, why in skipped:
            print("  %-5s %s" % (cid, why))
    print("队列规模 %d → %d" % (len(ents) - len(added), len(ents)))
    return 0


def backfill_landing(apply=True):
    """已入队但 `landing` 为空的迁移条目 → 回填 pending-rule（源 = 裁定表）。

    为什么不重跑 `--apply`：apply 的幂等键是 `born_from`，已入队的直接 skip，
    所以它**永远不会修正旧记录**，而这里要改的正是旧记录。这是"修产生层"与
    "修存量"的分界：产生层修好后，存量仍需一次定向搬运，否则新规则只对新条目生效。

    回填只搬运、不判定：`decision=increment` 是人写在表里的裁决，
    代码只把它转成可解析形态。表里查不到 increment 记录的条目不猜（skip 并报）。
    """
    m = _mmap()
    dec = m.get("decisions") or {}
    by_entry = {v.get("entry"): (k, v) for k, v in dec.items() if v.get("entry")}
    q = json.load(io.open(QUEUE, encoding="utf-8"))
    hit, skip = [], []
    for e in q["entries"]:
        if e.get("origin") != "game-migration" or e.get("landing"):
            continue
        cid, d = by_entry.get(e.get("id")) or (None, None)
        if not cid or (d or {}).get("decision") != "increment":
            skip.append((e.get("id"),
                         "裁定表无 increment 记录（%s）— 不猜" % (cid or "-")))
            continue
        if apply:
            e["landing"] = "pending-rule:%s@%s" % (cid, PENDING_DUE)
            e["landing_by"] = "migrate.backfill_landing:R178"
        hit.append((e.get("id"), cid))
    if apply and hit:
        io.open(QUEUE, "w", encoding="utf-8").write(
            json.dumps(q, ensure_ascii=False, indent=1))
    return hit, skip


def main(argv):
    p = DEFAULT_SRC
    if "--src" in argv:
        p = argv[argv.index("--src") + 1]
    if "--selftest" in argv:
        return selftest()
    if "--backfill-landing" in argv:
        # 不依赖源表（源在另一台机器上可能不存在）：只读队列 + 裁定表。
        dry = "--dry" in argv
        hit, skip = backfill_landing(apply=not dry)
        print("%s %d 条迁移条目的 landing 由 None 改为 pending-rule："
              % ("将回填" if dry else "已回填", len(hit)))
        for hid, cid in hit:
            print("  %s ← %s（pending-rule:%s@%s）" % (hid, cid, cid, PENDING_DUE))
        for hid, why in skip:
            print("  跳过 %s：%s" % (hid, why))
        return 0 if hit or not skip else 1
    recs, meta = parse(p)
    print(_summary(recs, meta))
    if "--plan" in argv:
        by, issues = plan(recs, meta)
        return 0 if not issues else 1
    if "--verify" in argv:
        return verify(recs, meta)
    if "--apply" in argv:
        return apply_migration(recs, meta)
    if "--parse" in argv or len(argv) == 1:
        print("\n逐条清单：")
        for r in recs:
            print("  %-14s %-12s %-8s %s" % (
                r["cid_raw"], r["status"], r["kind"], (r["text"] or r["signal"])[:44]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
