#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回流搬运路径（reflow transport）——R-132 存量搬运路径律 × M-93 三态分流。

## 为什么需要这个机制（121-R466 §2.5 必做①）

m2（absorption_engagement）判 537 条台账认知 dormant（未落地未复用）。
R-132（R178）：凡「修写入点」的改动，必须同时给一条存量搬运路径，
且**搬运源必须是原裁定表（不猜）**。只「改规则让新条目回流」＝重犯 R-132。
M-93（R183）：欠账不是一个桶——①可派生（机器应读完整个集合）；
②有载体但没消费边（接消费边即可）；③真本体创作（机器不得代劳）。
搬运前须三态分流，三种修法不同，混桶＝M-90。

## 本机制做什么（只提案·不执行搬运）

1. 读台账认知：复用 reflow_guard.parse_entries / classify / boundary_of
   （勿新造读取系统）；位置矩阵复用 absorption_engagement.position +
   absorption_depth 的 stage（真吸收位置五档）。
2. 按真吸收位置 × 回流边界分诊，每条产「搬运建议」：
   - 目标类别（该落哪类产物）：判据(check_*) / 机制族(MM-*) / 文档(references·archive)
     / 脚本(scripts·产生层元门禁) / cg节点（认知图·最小 engagement 面）；
   - 搬运状态：待搬 / 已搬 / 不宜搬。
3. 三态分流对齐 reflow_guard.boundary_of：
   - legacy（round<321 历史存量）：待搬——深挖·吸收·重构面；
     **reflow_to 不回填（Integrity：回填＝造假），搬运≠字段回填**；
   - record-exempt（约定后 R/C/D 记录类）：不宜搬——记录非命题，
     豁免在此结构化在册（M-210：豁免必须显式、有理由，不是黑洞）；
   - true-debt（约定后 M/N 缺回流）：待搬——可行动修复面。
4. M-93 三态落在「搬运面」字段：
   - machine（①②可派生）：条目自身记录（reflow_to/reverse_target/正文）
     含**可核**的产物引用→机器搬运面，建议具体落点、接消费边即可；
   - human（③真语义 engagement）：无可核引用→机器不猜落点（N-148 显式裁定
     不猜关键词），建议最小面 cg节点，具体选择留人裁；
   - exempt：record-exempt。

## 搬运源纪律（R-132「原裁定表」在台账域的具体形态）

搬运源＝**条目自身已记录的裁定**（reflow_to / reverse_target / 正文里的
产物引用）× 既有产生层产物索引（.criteria-index / .mechanism-map /
references / scripts 实存性，经 reflow_guard.ReflowContext.resolve 核验）。
不用关键词表、不用 LLM 猜（N-148：词表会把「载体同构律」误判成音频——
实测反例已在册）。解析不了的目标一律标 resolved=false 在册，不硬凑。

## 双币种与守恒（C-227 / N-167 / M-165）

- 回流字段数与认知 engagement 数**分列**（C-227 falsifier：数字下降须与
  提级同币种；「填了字段」≠「认知被吸收」）；
- 守恒自证：台账条目数＝登记条目数、台账 sha256 前后一致（什么没变同报）；
- transport_executed=false：本机制只产建议，**未执行任何搬运**，
  不伪造搬运状态——「已搬」仅当 reflow 字段可核（≥1 可解析实存引用）。

## 只读纪律

台账/既有脚本/门禁零写入；唯一写出口＝archive/.transport-registry.json
（--apply 时原子写入）。fail-closed：台账读不到→报错退出不伪造。

用法：
  python scripts/reflow_transport.py --view      # 只读总览（不写登记）
  python scripts/reflow_transport.py --apply     # 写 archive/.transport-registry.json
  python scripts/reflow_transport.py --json      # 完整 JSON 到 stdout
  python scripts/reflow_transport.py --selftest  # 判别案（内存假数据，不碰真台账）
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import reflow_guard as rg              # noqa: E402  台账解析/分档/边界分诊
import absorption_engagement as ae     # noqa: E402  真吸收位置纯函数
import absorption_depth as ad          # noqa: E402  复用阶段(stage)

REGISTRY_REL = Path("archive") / ".transport-registry.json"
REGISTRY_VERSION = 1

# ── 搬运状态（任务口径三态：待搬/已搬/不宜搬） ──────────────────────────
ST_PENDING = "待搬"
ST_DONE = "已搬"
ST_UNFIT = "不宜搬"

# ── 搬运面（M-93 三态分流） ─────────────────────────────────────────────
SF_MACHINE = "machine"    # M-93①②：可派生·接消费边即可（机器搬运面）
SF_HUMAN = "human"        # M-93③：真语义 engagement·机器不得代劳
SF_EXEMPT = "exempt"      # record-exempt：记录类豁免（在册·有理由）
SF_DONE = "done"          # 已搬·无需搬运面

# ── 目标类别（该落哪类产物）与 token 种类映射 ───────────────────────────
KIND_CRITERION = "判据"
KIND_FAMILY = "机制族"
KIND_DOC = "文档"
KIND_SCRIPT = "脚本"
KIND_CG = "cg节点"
KIND_XREF = "交叉引用"   # anchor/contra：指向台账他条/矛盾登记·非落点
TARGET_KINDS = (KIND_CRITERION, KIND_FAMILY, KIND_DOC, KIND_SCRIPT, KIND_CG)
TOKEN_KIND_MAP = {
    "crit": KIND_CRITERION, "filehash": KIND_CRITERION,
    "family": KIND_FAMILY,
    "ref": KIND_DOC, "arch": KIND_DOC,
    "script": KIND_SCRIPT, "bare": KIND_SCRIPT,
    "anchor": KIND_XREF, "contra": KIND_XREF,
}


# ── 单条建议（纯函数·可注入合成数据测试） ───────────────────────────────
def derive_targets(entry, ctx):
    """从条目**自身已记录文本**（正文含 reflow_to/reverse_target 字段行）
    提取产物引用 token 并逐个核可解析性。搬运源＝原裁定表（不猜）。

    返回 [(token, 目标类别, resolved)]，按出现序去重。
    正文是 parse_entries 已切好的条目记录的一部分——不新造读取系统。
    自身锚点（正文首行的 **X-nnn**）不是落点，剔除。
    """
    body_text = "\n".join(entry.get("body") or [])
    if entry.get("reflow"):
        body_text += "\n" + entry["reflow"]
    toks = rg.extract_tokens(body_text)
    seen = set()
    out = []
    for tok, kind in toks:
        if tok in seen:
            continue
        if tok == entry.get("anchor"):
            continue
        seen.add(tok)
        out.append((tok, TOKEN_KIND_MAP.get(kind, KIND_XREF), ctx.resolve(tok, kind)))
    return out


def build_row(entry, cls, ctx, stage_info):
    """单条搬运建议：真吸收位置 × 回流边界分诊 × M-93 三态 → 行记录。

    entry/cls 来自 reflow_guard；stage_info=(stage, stuck, count) 来自
    absorption_depth（复用表无此认知时诚实按 stage1·不假装复用）。
    """
    anchor = entry["anchor"]
    status = cls["status"]
    # boundary_of 读 round/kind——classify 结果不含二者，须并入（同 reflow_guard.scan）
    probe = dict(cls)
    probe["kind"] = entry["kind"]
    probe["round"] = entry["round"]
    boundary = rg.boundary_of(probe)        # None | legacy | record-exempt | true-debt
    stage, stuck, count = stage_info
    position = ae.position(status, stage)   # 真吸收位置五档（m2 口径）
    targets = derive_targets(entry, ctx)
    resolved = [tup for tup in targets if tup[2]]
    res_kinds = sorted({k for _, k, _ in resolved if k != KIND_XREF})

    if status == "reflowed":
        t_status, surface = ST_DONE, SF_DONE
        reason = "reflow 字段可核（≥1 可解析实存产生层产物引用）——搬运已在册，无需动作"
    elif boundary == "record-exempt":
        t_status, surface = ST_UNFIT, SF_EXEMPT
        reason = ("记录类（%s）·回流字段豁免——记录非命题。豁免结构化在册（M-210）："
                  "理由即本行，不是静默黑洞" % entry["kind"])
    else:
        t_status = ST_PENDING
        if resolved:
            surface = SF_MACHINE
            reason = ("条目自身记录含可核产物引用 %d 个——机器搬运面（M-93①②可派生）："
                      "接消费边即可，建议落点见 targets" % len(resolved))
        else:
            surface = SF_HUMAN
            reason = ("正文/记录无可核产物引用——真语义 engagement 面（M-93③）："
                      "机器不猜落点（N-148），建议最小面 %s，具体选择留人裁" % KIND_CG)
        if boundary == "legacy":
            reason += ("；历史存量（R<%d）：reflow_to 不回填（Integrity·回填＝造假），"
                       "搬运＝深挖·吸收·重构，非字段回填（R-132/R466）"
                       % rg.REFLOW_REQUIRED_FROM_ROUND)
        elif boundary == "true-debt":
            reason += "；真债（约定后 %s 缺回流）：可行动修复面" % entry["kind"]
        if status == "weak":
            reason += ("；现有 reflow_to 不可核（形式落地·engagement=0·C-227 假闭环）"
                       "——重搬须真产物引用")
    if position == "reused_not_landed":
        reason += "；实践中已复用（stage≥2）但产生层缺位——搬运优先级高"

    return {
        "anchor": anchor,
        "kind": entry["kind"],
        "round": entry["round"],
        "reflow_status": status,
        "position": position,
        "boundary": boundary,
        "transport_status": t_status,
        "surface": surface,
        "stage": stage,
        "stuck": bool(stuck),
        "reuse_count": count,
        "targets": [{"token": t, "kind": k, "resolved": ok} for t, k, ok in targets],
        "target_kinds": res_kinds if res_kinds else ([KIND_CG] if t_status == ST_PENDING
                                                       and surface == SF_HUMAN else []),
        "reflow_to": entry.get("reflow"),
        "reason": reason,
    }


def build_registry(root, eng=None):
    """整库搬运登记。fail-closed：台账读不到→ IOError（不伪造读数）。"""
    text, path = rg.load_ledger_text(root)      # 复用 ledger_paths 唯一配置源
    sha_before = hashlib.sha256(text.encode("utf-8")).hexdigest()
    ctx = rg.ReflowContext(root, text, eng=eng)
    entries = rg.parse_entries(text)

    # 复用阶段（真吸收位置的 stage 维）：复用表无此认知→诚实 stage1
    try:
        depth_rep = ad.scan(root)
        depth_idx = {row["ref"]: (row.get("stage", 1), bool(row.get("stuck")),
                                  row.get("count", 0))
                     for row in depth_rep.get("rows", [])}
    except Exception:  # noqa: BLE001  复用表不可读→不假装复用，诚实 stage1
        depth_idx = {}

    rows = []
    for e in entries:
        cls = rg.classify(e, ctx)
        stage_info = depth_idx.get(e["anchor"], (1, False, 0))
        rows.append(build_row(e, cls, ctx, stage_info))

    # ── 汇总（双币种分列·C-227/M-165） ──────────────────────────────────
    by_status = {ST_PENDING: 0, ST_DONE: 0, ST_UNFIT: 0}
    by_boundary = {"legacy": 0, "record-exempt": 0, "true-debt": 0}
    by_position = {p: 0 for p in ae.POSITIONS}
    by_surface = {SF_MACHINE: 0, SF_HUMAN: 0, SF_EXEMPT: 0, SF_DONE: 0}
    by_target_kind = {k: 0 for k in TARGET_KINDS}
    for r in rows:
        by_status[r["transport_status"]] += 1
        if r["boundary"]:
            by_boundary[r["boundary"]] += 1
        if r["position"] in by_position:
            by_position[r["position"]] += 1
        by_surface[r["surface"]] += 1
        for k in r["target_kinds"]:
            if k in by_target_kind:
                by_target_kind[k] += 1
    reflow_field_count = sum(1 for r in rows if r["reflow_status"] == "reflowed")
    engaged_count = sum(1 for r in rows if r["stage"] >= 2)
    true_debt_anchors = [r["anchor"] for r in rows if r["boundary"] == "true-debt"]

    sha_after = hashlib.sha256(
        io.open(str(path), encoding="utf-8").read().encode("utf-8")).hexdigest()
    return {
        "version": REGISTRY_VERSION,
        "mode": "proposal-only（只读台账·未执行任何搬运·不写台账）",
        "source_note": ("搬运源＝台账条目内原裁定（reflow_to/reverse_target/正文产物引用）"
                        "×既有产生层产物索引实存性核验（R-132 原裁定表·不猜/N-148）"),
        "root": str(Path(root).resolve()),
        "ledger_path": str(path),
        "summary": {
            "total": len(rows),
            "by_transport_status": by_status,
            "by_boundary": by_boundary,
            "by_position": by_position,
            "by_surface": by_surface,
            "by_target_kind": by_target_kind,
            "true_debt_anchors": true_debt_anchors,
        },
        "currencies": {   # C-227 双币种：回流字段数 vs 认知 engagement 数·分列不混算
            "reflow_field_count": reflow_field_count,
            "engaged_count": engaged_count,
            "note": ("回流字段数与 engagement 数分列（C-227 falsifier）：字段可核≠认知被吸收；"
                     "搬运执行后若 engagement=0 而回流数降＝假闭环复发，判红"),
        },
        "conservation": {   # N-167 迁移守恒：什么没变同报
            "ledger_entries": len(entries),
            "registry_entries": len(rows),
            "ledger_sha256_before": sha_before,
            "ledger_sha256_after": sha_after,
            "ledger_unchanged": sha_before == sha_after,
            "transport_executed": False,
        },
        "entries": rows,
    }


# ── 写登记（唯一写出口·原子替换） ───────────────────────────────────────
def write_registry(root, rep):
    if not rep["conservation"]["ledger_unchanged"]:
        raise IOError("台账 sha256 前后不一致——拒绝写登记（守恒破坏）")
    out = Path(root) / REGISTRY_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    io.open(str(tmp), "w", encoding="utf-8").write(
        json.dumps(rep, ensure_ascii=False, indent=1))
    os.replace(str(tmp), str(out))   # 原子替换·不留半截
    return out


# ── 视图 ────────────────────────────────────────────────────────────────
def print_view(rep):
    s = rep["summary"]
    print("回流搬运路径登记（%s）" % rep["ledger_path"])
    print("=" * 72)
    print("模式：%s" % rep["mode"])
    print("台账认知 %d 条 ｜ 搬运建议 %d 条（守恒：台账条目 %d＝登记条目 %d·台账未变 %s）"
          % (s["total"], s["total"], rep["conservation"]["ledger_entries"],
             rep["conservation"]["registry_entries"],
             rep["conservation"]["ledger_unchanged"]))
    print("-" * 72)
    bs = s["by_transport_status"]
    print("搬运状态：待搬 %d ｜ 已搬 %d ｜ 不宜搬 %d"
          % (bs[ST_PENDING], bs[ST_DONE], bs[ST_UNFIT]))
    bb = s["by_boundary"]
    print("三态分流（boundary_of 对齐）：legacy 历史存量 %d ｜ record-exempt 记录豁免 %d"
          " ｜ true-debt 真债 %d" % (bb["legacy"], bb["record-exempt"], bb["true-debt"]))
    sf = s["by_surface"]
    print("M-93 搬运面：machine 可派生 %d ｜ human 真语义面 %d ｜ exempt %d ｜ done %d"
          % (sf[SF_MACHINE], sf[SF_HUMAN], sf[SF_EXEMPT], sf[SF_DONE]))
    print("真吸收位置（m2 口径）：%s"
          % " ".join("%s=%d" % (p, s["by_position"].get(p, 0)) for p in ae.POSITIONS))
    print("目标类别分布（已核落点）：%s"
          % " ".join("%s=%d" % (k, v) for k, v in s["by_target_kind"].items() if v))
    c = rep["currencies"]
    print("双币种（C-227）：回流字段可核 %d ｜ 认知 engagement（stage≥2）%d——分列不混算"
          % (c["reflow_field_count"], c["engaged_count"]))
    if s["true_debt_anchors"]:
        print("真债锚点（可行动修复面）：%s"
              % ", ".join(s["true_debt_anchors"][:12]))
    pend = [r for r in rep["entries"] if r["transport_status"] == ST_PENDING]
    mach = [r for r in pend if r["surface"] == SF_MACHINE]
    if mach:
        print("机器搬运面样例（前 8·可派生落点）：")
        for r in mach[:8]:
            kinds = "/".join(r["target_kinds"]) or "-"
            toks = ", ".join(t["token"] for t in r["targets"] if t["resolved"])[:60]
            print("  [%s] (%s) → %s：%s" % (r["anchor"], r["boundary"], kinds, toks))
    print("=" * 72)


# ── selftest（内存假数据＋临时目录假产物·不碰真实台账/真登记） ──────────
def selftest():
    fails = []
    n_checks = [0]

    def check(name, cond):
        n_checks[0] += 1
        print("  %s %s" % ("PASS" if cond else "FAIL", name))
        if not cond:
            fails.append(name)

    tmp = Path(tempfile.mkdtemp(prefix="reflow-transport-selftest-"))
    (tmp / "scripts").mkdir()
    (tmp / "references").mkdir()
    (tmp / "archive" / "governance").mkdir(parents=True)
    (tmp / "scripts" / "fake_mod.py").write_text("# fake\n", encoding="utf-8")
    (tmp / "references" / "98-fake.md").write_text("# fake\n", encoding="utf-8")
    io.open(str(tmp / "archive" / ".criteria-index.json"), "w",
            encoding="utf-8").write(json.dumps(
                {"criteria": {"check_fake_known": {}}}, ensure_ascii=False))
    io.open(str(tmp / "archive" / ".mechanism-map.json"), "w",
            encoding="utf-8").write(json.dumps({"MM-77": {}}, ensure_ascii=False))
    (tmp / "archive" / "governance" / "contradictions.md").write_text(
        "X12 某矛盾\n", encoding="utf-8")

    fake_ledger = "\n".join([
        "## R900 测试",
        # ① 已搬：reflow 可核 → 已搬
        "**N-900（R900）**：条目一",
        "- reflow_to: scripts/fake_mod.py + check_fake_known",
        "",
        # ② true-debt·机器面：约定后缺回流，但正文含可核引用（reverse_target 形态）
        "**M-901（R900）**：命题二",
        "- reverse_target: references/98-fake.md + check_fake_known + MM-77",
        "",
        # ③ true-debt·人面：约定后缺回流且无可核引用 → cg节点最小面
        "**M-902（R900）**：命题三·纯叙事无可核引用",
        "",
        # ④ legacy·机器面：约定前存量，正文含可核引用
        "**N-100（R100）**：存量条目",
        "- 修复见 check_fake_known 与 scripts/fake_mod.py",
        "",
        # ⑤ record-exempt：约定后 R 类 → 不宜搬
        "**R-77（R900）**：轮次记录",
        "",
        # ⑥ weak：有 reflow 但不可核 → 待搬（重搬·假闭环）
        "**D-900（R900）**：缺陷记录（约定后）",
        "- reflow_to: scripts/ghost_mod.py + check_ghost",
        "",
    ])
    ledger_file = tmp / "archive" / "governance" / "growth-ledger.md"
    ledger_file.write_text(fake_ledger, encoding="utf-8")

    # fail-closed 判别案①：台账读不到 → 报错（_LP 置 None 走候选路径·临时目录无台账）
    saved_lp = rg._LP
    rg._LP = None
    try:
        empty = Path(tempfile.mkdtemp(prefix="reflow-transport-empty-"))
        try:
            build_registry(empty)
            check("fail-closed 台账读不到→报错", False)
        except IOError:
            check("fail-closed 台账读不到→报错(IOError)", True)
        # 把台账写回临时根后 build_registry 应成功且台账 sha 不变
        rep = build_registry(tmp, eng=tmp)
        check("build_registry 成功且台账守恒",
              rep["conservation"]["ledger_unchanged"]
              and rep["conservation"]["ledger_entries"] == len(rep["entries"]))
        rows = {r["anchor"]: r for r in rep["entries"]}
        check("条目数==台账解析数", len(rows) == 6)
        # ① 已搬
        check("① reflow 可核→已搬", rows["N-900"]["transport_status"] == ST_DONE
              and rows["N-900"]["surface"] == SF_DONE)
        # ② true-debt 机器面：三类落点（文档/判据/机制族）
        r = rows["M-901"]
        check("② true-debt·机器面→待搬+判据/机制族/文档",
              r["boundary"] == "true-debt" and r["transport_status"] == ST_PENDING
              and r["surface"] == SF_MACHINE
              and set(r["target_kinds"]) == {KIND_CRITERION, KIND_FAMILY, KIND_DOC})
        # ③ true-debt 人面：无可核引用→cg节点·机器不猜
        r = rows["M-902"]
        check("③ true-debt·人面→待搬+cg节点（M-93③不猜落点）",
              r["boundary"] == "true-debt" and r["surface"] == SF_HUMAN
              and r["target_kinds"] == [KIND_CG] and not r["targets"])
        # ④ legacy：待搬·理由含不回填纪律
        r = rows["N-100"]
        check("④ legacy→待搬·机器面·reflow_to 不回填理由",
              r["boundary"] == "legacy" and r["transport_status"] == ST_PENDING
              and r["surface"] == SF_MACHINE and "不回填" in r["reason"])
        # ⑤ record-exempt → 不宜搬·豁免在册
        r = rows["R-77"]
        check("⑤ record-exempt→不宜搬+exempt（M-210 在册）",
              r["boundary"] == "record-exempt" and r["transport_status"] == ST_UNFIT
              and r["surface"] == SF_EXEMPT and not r["targets"])
        # ⑥ weak → 待搬（重搬）
        r = rows["D-900"]
        check("⑥ weak→待搬（假闭环重搬·C-227）",
              r["transport_status"] == ST_PENDING and "不可核" in r["reason"])
        # 三态计数：legacy 1（N-100）/ record-exempt 1（R-77）/ true-debt 2（M-901/902）
        # ——N-900(reflowed)与 D-900(weak)非 missing，boundary=None 不入三态
        sb = rep["summary"]["by_boundary"]
        check("三态计数（1/1/2·weak/reflowed 不入界）",
              sb["legacy"] == 1 and sb["record-exempt"] == 1 and sb["true-debt"] == 2)
        # 状态计数：待搬 4 / 已搬 1 / 不宜搬 1
        ss = rep["summary"]["by_transport_status"]
        check("状态计数（待搬4/已搬1/不宜搬1）",
              ss[ST_PENDING] == 4 and ss[ST_DONE] == 1 and ss[ST_UNFIT] == 1)
        # 双币种分列
        check("双币种分列（reflow 1 vs stage≥2 0）",
              rep["currencies"]["reflow_field_count"] == 1
              and rep["currencies"]["engaged_count"] == 0)
        # ⑦ 写登记：原子落临时根·不动台账
        out = write_registry(tmp, rep)
        check("⑦ 登记落盘且台账未变",
              out.exists()
              and hashlib.sha256(ledger_file.read_text(encoding="utf-8")
                                 .encode("utf-8")).hexdigest()
              == rep["conservation"]["ledger_sha256_before"]
              and json.load(io.open(str(out), encoding="utf-8"))["version"]
              == REGISTRY_VERSION)
        # ⑧ derive_targets 去重与 resolved 诚实（ghost 不可核→resolved=false 在册）
        ctx = rg.ReflowContext(tmp, fake_ledger, eng=tmp)
        e900 = next(e for e in rg.parse_entries(fake_ledger) if e["anchor"] == "D-900")
        tg = derive_targets(e900, ctx)
        check("⑧ 不可核目标 resolved=false 在册（不硬凑）",
              all(ok is False for _, _, ok in tg) and len(tg) == 2)
    finally:
        rg._LP = saved_lp

    print("selftest: %s（%d 案）" % ("ALL PASS" if not fails else "FAIL",
                                     n_checks[0]))
    return 0 if not fails else 1


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="回流搬运路径（R-132×M-93·只读台账·只写搬运登记）")
    ap.add_argument("--root", default=str(HERE.parent),
                    help="项目根（缺省＝本脚本上级目录）")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--view", action="store_true", help="只读总览（缺省）")
    g.add_argument("--apply", action="store_true",
                   help="写 archive/.transport-registry.json（原子）")
    g.add_argument("--json", action="store_true", help="完整 JSON 到 stdout")
    g.add_argument("--selftest", action="store_true", help="判别案（假数据）")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    try:
        rep = build_registry(a.root)
    except Exception as exc:  # noqa: BLE001
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1   # fail-closed：台账读不到不伪造读数
    if a.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print_view(rep)
    if a.apply:
        out = write_registry(a.root, rep)
        print("登记已写：%s（%d 条建议·transport_executed=false）"
              % (out, len(rep["entries"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
