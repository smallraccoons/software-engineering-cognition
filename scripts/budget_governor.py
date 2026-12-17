#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""容量治理控制器（CAP）——把「一次性人工清理」换成「常驻闭环控制」。

缺口（R155 实测）：SKILL.md 19469/20000 B（余 2.66%）、references 176902 B（余 11.55%）。
历史上已做过三次轮转/下沉，但每过几轮又贴边——因为**处置是一次性事件，而容量是单调增
长的过程量**。事件治不了过程。本控制器把处置做成过程量上的常驻控制器：

    测量 -> 分级 -> 自动处置 -> 回读守恒 -> 记账 -> 速率预测

第一性原理（三条根因，逐条对应量纲）：
  1) 治理对象不完整：只治载荷（references/*.md），不治快照。实测 references 目录里
     *.bak* 共 528033 B > 载荷 436281 B；scripts 目录 *.bak* 1262171 B > 载荷 561677 B。
     快照写入即永久、无 TTL、无配额 => 唯一单调增长且无人治理的量。
     => 量纲 A「口径分离」：payload / snapshot / cold 分别计量，禁止混计。混计会诱导
        「压载荷给快照腾地方」的反向操作。
  2) 判据是占用快照型（超线才报），不是速率预测型。余 2.66% 才发现，此时只能做外科手术。
     => 量纲 B「剩余轮次」：按台账算 Δpayload/轮，投影到 cap 的剩余轮次，<warn 即预警。
  3) 出口侧从未与入口侧配对：SKILL 每轮追加一节，历史上从未有出口；references 同样只进
     不出。=> 量纲 C「净增长律」：处置后 payload 仍净增，记 growth_despite_governance，
     连续发生即报「只加不减」——自动处置不得成为增长的润滑剂。

减法纪律（吸收优秀软件工程的克制类实践，防伪减法）：
  - 只有删除/回收才是减法；下沉与轮转是**迁移**，总量守恒，不得计入减法（防「把垃圾
    从左口袋挪到右口袋」充抵）。本控制器对每次动作标注 kind=migrate|reclaim 并分列报账。
  - 可迁移的只有「可逆且不改语义」的布局动作；改阈值、删机制条款、删正文文件属
    policy.human_veto，机器不执行。

用法：
    python budget_governor.py --root <skill> --dry      # 只报，不动
    python budget_governor.py --root <skill> --auto     # 执行自动处置链（gc -> sink -> rotate）
    python budget_governor.py --root <skill> --show     # 读最近台账
    python budget_governor.py --root <skill> --layout   # 格局体检（LH）：跟踪备份=ERROR/散乱备份=WARN
    python budget_governor.py --selftest                # LH 负例自证（判据的判据）
    ... --json                                          # 机器可读
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE / ".budget-ledger.jsonl"
POLICY = HERE / ".budget-policy.json"

DEFAULT_POLICY = {
    "version": 1,
    "segments": {
        "skill": {"path": "SKILL.md", "cap": 20000, "target_pct": 10.0},
        "references": {"path": "references", "payload_glob": "*.md",
                       "soft": 200000, "hard": 212000, "target_pct": 15.0},
        "scripts": {"path": "scripts", "payload_glob": "*.py",
                    "soft": 800000, "hard": 1600000, "target_pct": 20.0},
        "archive": {"path": "archive", "soft": 8000000, "hard": 16000000,
                    "target_pct": 20.0},
    },
    "snapshot": {"ttl_days": 7, "keep_last": 1, "keep_patterns": ["_sink_"],
                 "rollback_keep_dirs": 2, "scattered_dir_keep": 2},
    "rate": {"window": 8, "warn_rounds": 8, "crit_rounds": 3},
    "auto": {"gc": True, "sink": True, "rotate": True, "max_actions_per_run": 3},
}


# ---------------------------------------------------------------- 配置与计量

def load_policy(root):
    """配置层读取。缺失即用内置默认并如实报 source，不静默。"""
    p = Path(root) / "scripts" / ".budget-policy.json"
    if not p.is_file():
        p = POLICY
    if p.is_file():
        try:
            pol = json.loads(p.read_text(encoding="utf-8"))
            pol["_source"] = str(p)
            return pol
        except (OSError, ValueError) as exc:
            pol = dict(DEFAULT_POLICY)
            pol["_source"] = "builtin (policy unreadable: %s)" % exc
            return pol
    pol = dict(DEFAULT_POLICY)
    pol["_source"] = "builtin (no policy file)"
    return pol


def _is_backup_shape(n):
    """备份形态谓词（名字字符串）：点族 .bak*/.orig + 下划线族 _bak_。

    R45+ 格局治理（Stage C/D）：_bak_ 族不含 ".bak" 点标记，原 _is_snapshot 不认，
    于是 measure/gc 对它永久不可见——与 gitignore 缺口同族的「识别机制短一层」。
    谓词与 .gitignore 备份段同一形态集合（判据的物理量 = 缺陷的物理量）。
    """
    return (".bak" in n) or (".orig" in n) or ("_bak_" in n)


def _is_snapshot(p):
    return _is_backup_shape(p.name) or ".rollback" in p.parts


def _snap_group(p):
    """备份文件 → 回收分组键：同文档的备份归并一组，每组保最新锚。

    三形态三归法：
      后缀族 SKILL.md.bak_sink_x  → 标记前前缀归组；
      后缀族 x.md.orig            → 标记前前缀归组；
      前缀族 _bak_chain_r46.json  → 取标记后文档词（chain），同文档轮次
        （r46/r47…）归同组；不同文档**不得**归同组（防删掉另一文档的唯一锚）。
    """
    n = p.name
    if n.startswith("_bak_"):
        doc = n[5:].split(".", 1)[0].split("_", 1)[0]
        return (str(p.parent), "_bak_" + doc)
    if ".orig" in n:
        return (str(p.parent), n.split(".orig")[0])
    return (str(p.parent), n.split(".bak")[0])


def measure(root, pol):
    """三口径分离计量：payload（被消费）/ snapshot（仅回滚）/ cold（archive 正文）。

    该口径必须与 cognition_gate 的 REF 判据一致（同为 *.md），否则两处报数打架。
    """
    root = Path(root)
    seg = {}
    for name, conf in pol["segments"].items():
        base = root / conf["path"]
        payload = snap = 0
        files = []
        if base.is_file():
            payload = base.stat().st_size
        elif base.is_dir():
            for p in base.rglob("*"):
                if not p.is_file():
                    continue
                try:
                    sz = p.stat().st_size
                except OSError:
                    continue
                if _is_snapshot(p):
                    snap += sz
                    continue
                if name == "archive":
                    payload += sz          # 冷存正文即其载荷
                    continue
                g = conf.get("payload_glob")
                if g and not p.match(g):
                    continue
                # glob 只作用于本层：references 的 *.md 不应把子目录算进来
                if g and p.parent != base:
                    continue
                payload += sz
                files.append(str(p.relative_to(root)))
        seg[name] = {"payload": payload, "snapshot": snap, "files": files}
    the_snap = _snapshot_inventory(root, pol)
    seg["_snap_total"] = the_snap["total"]
    seg["_snap_count"] = len(the_snap["items"])
    return {"segments": seg, "snapshot_inventory": the_snap,
            "measured_at": _now()}


def _snapshot_inventory(root, pol):
    root = Path(root)
    items = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if not _is_snapshot(p):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        items.append({"path": str(p.relative_to(root)), "bytes": st.st_size,
                      "mtime": st.st_mtime})
    total = sum(i["bytes"] for i in items)
    return {"total": total, "items": items}


# ---------------------------------------------------------------- 分级与预测

def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return 0
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def rate(entries, pol):
    """Δpayload/轮：用台账最近 window 条算。

    n<3 一律 UNPROVEN 且 per_round=None——**禁报速率**。样本不足时报出的斜率
    会被下游当成真实速率去算剩余轮次，进而把 WARN 抬成 CRIT（阈值误判）。
    """
    win = int(pol.get("rate", {}).get("window", 8))
    rows = [e for e in entries if e.get("readable_total") is not None]
    if len(rows) < 3:
        return {"per_round": None, "per_segment": {},
                "per_segment_median": {}, "n": len(rows), "verdict": "UNPROVEN"}
    tail = rows[-min(win, len(rows)):]
    d = (tail[-1]["readable_total"] - tail[0]["readable_total"]) / max(1, len(tail) - 1)
    # R239 分段速率：全局斜率的分子是**所有段合起来的增长**，把它套到单段上就是
    # 判据量错配——增长源不在同一段（skill 是入口摘要、references 是规范正文、
    # archive 是历史、scripts 是判据体），全局 +N/轮 可能全部来自 archive，而
    # skill 根本没长。实测后果：skill 余量 77.81%（远高于 target 10%）却因
    # 「全局速率 7 轮用完」被判 WARN，进而触发下沉动作，而 SKILL.md 无候选
    # → blocked sink_no_candidate，形成"有动作但动不了"的假欠账。
    # 故每段用自己的斜率；该段无足够样本时不报速率（rl=None），宁可不报不猜。
    seg, seg_med = {}, {}
    names = set()
    for e in tail:
        names |= set((e.get("before") or {}).keys())
    for n in names:
        vals = []
        for e in tail:
            b = (e.get("before") or {}).get(n) or {}
            if b.get("payload") is not None:
                vals.append(b["payload"])
        if len(vals) >= 3:
            seg[n] = round((vals[-1] - vals[0]) / max(1, len(vals) - 1), 1)
            # 稳健斜率：相邻差的中位数。首末差被单轮大动作（一次归档/一次重构）
            # 拉到 10%+ 时，中位数仍读出常态——A8 要判的是"净增长率是否可控"，
            # 可控与否是常态属性，不是某一轮的偶发。实测 archive 首末 4.50%/轮
            # 而中位 0.33%/轮（单轮 +3.3MB 迁入那一下），首末差会误判失控。
            _d = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
            seg_med[n] = round(float(_median(_d)), 1)
    return {"per_round": round(d, 1), "per_segment": seg,
            "per_segment_median": seg_med, "n": len(tail),
            "verdict": "MEASURED" if len(tail) >= 3 else "UNPROVEN"}


def _ruling_active(pol, rid, seg):
    """校验段级处置口径所援引的裁定确实存在且 active，且 obj 与该段对得上。

    不做这一步，policy 里写一句 "mode":"observe_only" 就能让任何段逃避判红——
    那是白名单压绿。裁定必须能被独立核验：存在 + active + obj 指该段容量。
    """
    if not rid:
        return False
    try:
        root = Path(pol.get("_root") or ".") if isinstance(pol, dict) else Path(".")
        rp = Path(__file__).resolve().parent.parent / "archive" / ".rulings.json"
        doc = json.loads(rp.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return False
    r = (doc.get("rulings") or {}).get(rid) or {}
    if str(r.get("state") or "") != "active":
        return False
    obj = str(r.get("obj") or "")
    return seg in obj and str(r.get("decision") or "") == "observe_only"


def grade(meas, pol, rt):
    """每段分级：占用量纲（headroom_pct）+ 速率量纲（rounds_left）取严。"""
    out = {}
    for name, conf in pol["segments"].items():
        m = meas["segments"][name]
        payload = m["payload"]
        if name == "skill":
            cap = conf["cap"]
            head = cap - payload
            hard, soft = cap, cap
        else:
            soft, hard = conf.get("soft", 0), conf.get("hard", 0)
            cap = hard
            head = hard - payload
        pct = round(100.0 * head / cap, 2) if cap else 0.0
        target = conf.get("target_pct", 10.0)
        rl = None
        # R239：剩余轮数只用**该段自己的**速率。该段无斜率数据（per_segment 缺该键）
        # 时不报轮数——把全局速率冒充分段速率，会让"增长慢的段"被误判将满。
        _sr = (rt.get("per_segment") or {}).get(name)
        if _sr is not None and _sr > 0 and head > 0:
            rl = int(head / _sr)
        level = "OK"
        if head < 0:
            level = "EXCEEDED"
        elif pct < 5:
            level = "CRIT"
        elif pct < target:
            level = "WARN"
        if rl is not None:
            if rl < int(pol.get("rate", {}).get("crit_rounds", 3)):
                level = "CRIT" if level != "EXCEEDED" else level
            elif rl < int(pol.get("rate", {}).get("warn_rounds", 8)) and level == "OK":
                level = "WARN"
        # R239 裁定消费：若该段的容量口径已有 active 裁定（如 RUL-005/RUL-012 降为
        # 观测面），则绝对字节超标**不再判红、不再生成处置动作**——裁定有载体却
        # 不被执行层消费，等于没裁定（A2 触发≠消费）。读数原样保留在 observed_level。
        # fail-closed：裁定量不到、或不是 active、或不是 observe_only，一律按原级判，
        # 不许因为"读不到裁定"就默认放行。
        _disp = conf.get("disposition") or {}
        _obs = None
        if str(_disp.get("mode") or "") == "observe_only":
            if _ruling_active(pol, str(_disp.get("by") or ""), name):
                _obs, level = level, "OBSERVE"
        out[name] = {"payload": payload, "cap": cap, "headroom": head,
                     "headroom_pct": pct, "target_pct": target,
                     "soft": soft, "hard": hard, "rounds_left": rl,
                     "level": level, "observed_level": _obs,
                     "disposition_by": _disp.get("by") if _obs else None}
    return out


# ---------------------------------------------------------------- 处置动作

def _safe_unlink(p, dry):
    """dry 也必须报**可回收字节数**：预演的目的是判断处置价值，报 0 等于预演失效。"""
    try:
        sz = p.stat().st_size
    except OSError:
        return 0
    if dry:
        return sz
    try:
        p.unlink()
        return sz
    except OSError:
        return 0


def gc_snapshots(root, pol, dry=True):
    """L0 处置：回收超期快照。唯一真减法（kind=reclaim）。

    保留规则（三条，缺一即危险）：
      a) 每组（按 .bak 前缀归并）保留最新 1 份 —— 回滚锚，永不删；
      b) 文件名命中 keep_patterns（如 _sink_）的额外保留最新 1 份 —— 下沉回滚锚；
      c) mtime 在 ttl_days 内的保留 —— 刚生成的可能还要回滚。
    archive/.rollback/manual-* 属整目录快照：按目录名排序保留最近 rollback_keep_dirs 个。
    """
    root = Path(root)
    conf = pol.get("snapshot", {})
    ttl = float(conf.get("ttl_days", 7)) * 86400
    keep_n = int(conf.get("keep_last", 1))
    pats = conf.get("keep_patterns", [])
    now = time.time()
    acts, reclaimed = [], 0

    # 1) 单文件快照
    groups = {}
    for p in root.rglob("*"):
        if not p.is_file() or not _is_snapshot(p):
            continue
        if ".rollback" in p.parts:
            continue
        groups.setdefault(_snap_group(p), []).append(p)

    for (parent, base), paths in sorted(groups.items()):
        paths.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        keep = set()
        for p in paths[:keep_n]:
            keep.add(p)
        for pat in pats:
            for p in paths:
                if pat in p.name:
                    keep.add(p)
                    break
        for p in paths:
            if p in keep:
                continue
            if now - p.stat().st_mtime < ttl:
                continue
            sz = _safe_unlink(p, dry)
            reclaimed += sz
            acts.append({"kind": "reclaim", "target": str(p.relative_to(root)),
                         "bytes": sz, "reason": "snapshot_ttl_exceeded",
                         "anchor_kept": sorted(str(k.name) for k in keep)})

    # 2) 整目录快照
    rb = root / "archive" / ".rollback"
    if rb.is_dir():
        # 按 mtime 排序（物理量对齐：要保「最近」就必须用时间量，不能用目录名字典序——
        # 名字里的 R32/R34 与时间戳混排，字典序会把较早的 manual-2026* 排到较晚的 manual-R* 之后）
        dirs = [d for d in rb.iterdir() if d.is_dir()]
        dirs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
        keep_n_dir = int(conf.get("rollback_keep_dirs", 2))
        for d in dirs[keep_n_dir:]:
            sz = 0
            for f in d.rglob("*"):
                if f.is_file():
                    try:
                        sz += f.stat().st_size
                    except OSError:
                        pass
            if not dry:
                try:
                    shutil.rmtree(d)
                except OSError:
                    sz = 0
            reclaimed += sz
            acts.append({"kind": "reclaim", "target": str(d.relative_to(root)),
                         "bytes": sz, "reason": "rollback_dir_quota",
                         "anchor_kept": [x.name for x in dirs[:2]]})

    # 3) 散乱备份目录（.rollback 之外的备份形态目录）：仿 .rollback 配额但**更严双闸**——
    #    无条件保最近 scattered_dir_keep 个；其余还须超 TTL 才回收。
    #    理由：.rollback 有明确写入机制（本控制器自己），散乱目录没有（谁写的不知道），
    #    无主对象删除必须比有主对象保守。os.walk 带剪枝：不进 .git/node_modules，
    #    备份目录收编后不再下钻（内容随目录一并处置，不重复计量）。
    sc_keep = int(conf.get("scattered_dir_keep", 2))
    sc_dirs = []
    for dirpath, dirnames, _filenames in os.walk(str(root)):
        base = Path(dirpath)
        keep = []
        for d in dirnames:
            if d in (".git", "node_modules"):
                continue
            dp = base / d
            if _is_backup_shape(d):
                if ".rollback" not in dp.parts:
                    try:
                        sc_dirs.append((dp.stat().st_mtime, dp))
                    except OSError:
                        sc_dirs.append((0.0, dp))
                continue
            keep.append(d)
        dirnames[:] = keep
    if sc_dirs:
        sc_dirs.sort(key=lambda t: t[0], reverse=True)
        anchors = [x.name for _, x in sc_dirs[:sc_keep]]
        for _mt, d in sc_dirs[sc_keep:]:
            if now - _mt < ttl:
                continue          # 双闸：超配额但 TTL 内不删
            sz = 0
            for f in d.rglob("*"):
                if f.is_file():
                    try:
                        sz += f.stat().st_size
                    except OSError:
                        pass
            if not dry:
                try:
                    shutil.rmtree(d)
                except OSError:
                    sz = 0
            reclaimed += sz
            acts.append({"kind": "reclaim", "target": str(d.relative_to(root)),
                         "bytes": sz, "reason": "scattered_backup_dir_quota",
                         "anchor_kept": anchors})

    return {"actions": acts, "reclaimed": reclaimed}


def _run(cmd, cwd, timeout=180):
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, timeout=timeout)
        return {"rc": r.returncode,
                "out": (r.stdout or b"").decode("utf-8", "replace")[-4000:],
                "err": (r.stderr or b"").decode("utf-8", "replace")[-2000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"rc": -1, "out": "", "err": str(exc)}


def plan_sink(root, pol):
    """段1（SKILL）出口预演：由既有下沉器给出 CANDIDATE 列表（不判取向）。"""
    r = _run([sys.executable, str(HERE / "sink_skill_payload.py"), "--root", ".",
              "--dry-run", "--json"], root)
    if r["rc"] != 0:
        return {"ok": False, "why": r["err"] or r["out"], "candidates": []}
    try:
        d = json.loads(r["out"])
    except ValueError:
        return {"ok": False, "why": "sink 输出非 JSON", "candidates": []}
    cands = [s for s in d.get("report", []) if s.get("verdict") == "CANDIDATE"]
    return {"ok": True, "skill_bytes": d.get("skill_bytes"),
            "candidates": cands, "candidate_bytes": sum(c["bytes"] for c in cands),
            "projected_headroom_pct": d.get("projected_headroom_pct")}


def plan_rotate(root, pol):
    """段2（references）出口预演：由既有轮转器给出迁移方案。"""
    keep = int(pol.get("rotate_keep", 5))
    r = _run([sys.executable, str(HERE / "rotate_archive.py"), "--root", ".", "--keep", str(keep)],
             root)
    txt = (r["out"] or "") + (r["err"] or "")
    # rc!=0 混同「执行错误」与「无对象可迁」是判据量错位：后者是出口耗尽，
    # 是一个必须单独报的缺陷形态（说明迁移型出口用尽，只剩归并/压缩可做）。
    no_target = "无可轮转目标" in txt
    return {"ok": r["rc"] == 0 or no_target, "no_target": no_target,
            "keep": keep, "text": txt[-2500:]}


def apply_sink(root, pol, cands, limit):
    """执行下沉（kind=migrate，总量守恒，不计减法）。守恒由下沉器内部强制。"""
    titles = [c["title"] for c in cands[:limit]]
    if not titles:
        return {"rc": -2, "out": "", "err": "无 CANDIDATE 可迁", "titles": []}
    r = _run([sys.executable, str(HERE / "sink_skill_payload.py"), "--root", ".",
              "--apply", "--sections", ",".join(titles), "--json"], root)
    r["titles"] = titles
    return r


def apply_rotate(root, pol):
    keep = int(pol.get("rotate_keep", 5))
    r = _run([sys.executable, str(HERE / "rotate_archive.py"), "--root", ".",
              "--keep", str(keep), "--apply"], root, timeout=300)
    r["keep"] = keep
    return r


# ---------------------------------------------------------------- 台账与回读

def _now():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def read_ledger(root):
    p = Path(root) / "scripts" / ".budget-ledger.jsonl"
    rows = []
    if p.is_file():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def append_ledger(root, rec, dry, prev_rows=None):
    """append-only 记账 + 同轮去抖。

    去抖判据：同一分钟且 payload 未变 => 同一次观测的重复运行，不重复记账。
    否则手动连跑两次会把「只加不减」趋势判据刷成假阳性（台账粒度 = 轮次，不是进程次数）。
    """
    if dry:
        return False
    if prev_rows:
        last = prev_rows[-1]
        if (str(last.get("ts", ""))[:16] == rec["ts"][:16]
                and last.get("payload_total") == rec.get("payload_total")):
            return False
    p = Path(root) / "scripts" / ".budget-ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return True


def payload_total(meas):
    """全量载荷（含代码与冷存），只用于净增长对账。"""
    return sum(meas["segments"][k]["payload"] for k in
               ("skill", "references", "scripts", "archive"))


def readable_total(meas):
    """AI 可读载荷 = SKILL + references。

    速率与趋势只对这个量算：缺陷是「每轮新增条款/内容把可读载荷顶到线」，
    而脚本行数随修 bug 起伏，与认知增长不同量——混算会把「本轮改了脚本」
    误判成「认知在膨胀」，进而把 WARN 抬成 CRIT（量纲错位）。
    """
    return (meas["segments"]["skill"]["payload"]
            + meas["segments"]["references"]["payload"])


def verify(root, pol, before, dry):
    """回读守恒：迁移类动作 payload 分布变化但总量守恒；回收类动作总量必降。"""
    after = measure(root, pol)
    b, a = payload_total(before), payload_total(after)
    snap_b = before["segments"]["_snap_total"]
    snap_a = after["segments"]["_snap_total"]
    return {"payload_before": b, "payload_after": a, "payload_delta": a - b,
            "readable_before": readable_total(before),
            "readable_after": readable_total(after),
            "readable_delta": readable_total(after) - readable_total(before),
            "snapshot_before": snap_b, "snapshot_after": snap_a,
            "snapshot_reclaimed": snap_b - snap_a,
            "skill_after": after["segments"]["skill"]["payload"],
            "refs_after": after["segments"]["references"]["payload"]}, after


# ---------------------------------------------------------------- 主流程

def govern(root, dry=True, note=""):
    root = Path(root)
    pol = load_policy(root)
    entries = read_ledger(root)
    rt = rate(entries, pol)
    before = measure(root, pol)
    g0 = grade(before, pol, rt)

    auto = pol.get("auto", {})
    limit = int(auto.get("max_actions_per_run", 3))
    actions = []
    need = any(v["level"] != "OK" for v in g0.values())

    # L0：快照回收（真减法，永远先做，幂等）
    if auto.get("gc", True) and (need or before["segments"]["_snap_total"] > 0):
        gc = gc_snapshots(root, pol, dry=dry)
        if gc["actions"]:
            actions.extend(gc["actions"])

    mid = measure(root, pol)
    gm = grade(mid, pol, rt)

    # 段1 出口：SKILL 超 target 才下沉（迁移，守恒）
    if auto.get("sink", True) and gm["skill"]["level"] in ("WARN", "CRIT", "EXCEEDED"):
        ps = plan_sink(root, pol)
        if ps["ok"] and ps["candidates"]:
            if dry:
                actions.append({"kind": "migrate", "target": "SKILL.md",
                                "bytes": ps["candidate_bytes"],
                                "reason": "skill_headroom_low(dry:plan)",
                                "plan": [c["title"] for c in ps["candidates"][:limit]],
                                "projected_headroom_pct":
                                    ps["projected_headroom_pct"]})
            else:
                r = apply_sink(root, pol, ps["candidates"], limit)
                actions.append({"kind": "migrate", "target": "SKILL.md",
                                "bytes": ps["candidate_bytes"],
                                "reason": "skill_headroom_low",
                                "titles": r.get("titles", []), "rc": r["rc"],
                                "err": r["err"][-400:] if r["rc"] != 0 else ""})
        else:
            # 处置失败必须可见：否则 level 仍 CRIT 而 actions 为空，等于静默停摆
            actions.append({"kind": "blocked", "target": "SKILL.md", "bytes": 0,
                            "reason": "sink_no_candidate" if ps["ok"] else "sink_plan_failed",
                            "detail": (ps.get("why") or "")[:300]})

    mid2 = measure(root, pol)
    gm2 = grade(mid2, pol, rt)

    # 段2 出口：references 超 target 才轮转（迁移）
    if auto.get("rotate", True) and gm2["references"]["level"] in (
            "WARN", "CRIT", "EXCEEDED"):
        pr = plan_rotate(root, pol)
        if dry:
            actions.append({"kind": "migrate", "target": "references",
                            "bytes": 0, "reason": "refs_headroom_low(dry:plan)",
                            "plan_tail": pr["text"][-600:]})
        elif pr["no_target"]:
            # 出口耗尽是**需要跨域解法**的时刻：过去凭人记得去别的项目翻经验，
            # 记不得就每域从 0 重造。此处按 (CAPACITY×CONTAIN) 格直接查机制等价表。
            tips = ""
            try:
                import xdomain as _xd
                _r = _xd.lookup(root, cell=["CAPACITY", "CONTAIN"])
                if _r["hits"]:
                    tips = "；该格已沉淀解：" + "、".join(
                        "%s(%s)" % (h.get("family"), h.get("id")) for h in _r["hits"])
            except Exception as exc:  # 不静默：降级须留痕
                tips = "；机制等价表不可用（%s）→ 跨域检索降级为无" % exc.__class__.__name__
            # 出口耗尽的正确下一步不是"再找一个迁移目标"，而是**归并/压缩**。
            # 此处直接调归并建议器给出可压对象（消费边：建议器不能只建不用）。
            tips2 = ""
            try:
                import merge_advisor as _ma
                _adv = _ma.advise(root)
                tops = [i for i in _adv["items"] if i["verdict"]][:3]
                if tops:
                    tips2 = "；可压缩对象 Top3：" + "、".join(
                        "%s(%.0f%%/可估 %d B)" % (t["file"].split("-")[0],
                                                  t["share_pct"], t["est_reclaim"])
                        for t in tops)
            except Exception as exc:  # 不静默：降级须留痕
                tips2 = "；归并建议器不可用（%s）" % exc.__class__.__name__
            actions.append({"kind": "blocked", "target": "references", "bytes": 0,
                            "reason": "rotate_no_target",
                            "detail": "迁移型出口已耗尽：references 无可迁轮次块，"
                                      "只剩归并/压缩（真减法）可做" + tips + tips2})
        elif pr["ok"]:
            r = apply_rotate(root, pol)
            actions.append({"kind": "migrate", "target": "references",
                            "bytes": 0, "reason": "refs_headroom_low",
                            "rc": r["rc"], "err": r["err"][-400:] if r["rc"] else "",
                            "out_tail": r["out"][-400:] if r["rc"] else ""})
        else:
            actions.append({"kind": "blocked", "target": "references", "bytes": 0,
                            "reason": "rotate_plan_failed",
                            "detail": pr["text"][-300:]})

    if note:
        _prev = entries[-1].get("readable_total") if entries else None
        actions.append({"kind": "compress", "target": "manual", "bytes": 0,
                        "reason": note, "_pending": _prev})

    ver, after = verify(root, pol, before, dry)
    g1 = grade(after, pol, rt)

    # 净增长律：处置后 payload 仍净增 => 自动处置不得当润滑剂。
    # 物理量对齐：缺陷是「处置这一轮里越处置越多」，故用**本轮前后差**判定；
    # 跨轮总量差含上一轮新建代码/新增条款，属趋势量，只报数不判红（否则把新建算成处置失效）。
    prev = entries[-1]["payload_total"] if entries else None
    net_in_run = ver["payload_delta"]
    growth = {"payload_total": payload_total(after), "prev": prev,
              "readable_delta": ver["readable_delta"],
              "net_in_run": net_in_run,
              "round_delta": (payload_total(after) - prev) if prev is not None else None}
    # 量纲提级（本类错误第二次复现：rate 已改可读载荷，此处仍用全量）：
    # 凡「增长 / 抑制」类判断一律用**可读载荷**（缺陷所在量）；
    # 全量载荷含新建脚本与冷存，它涨说明"资产在增"，不说明"减法失效"。
    # 故 growth_despite_governance 只看 readable 净增；payload 净增只报数。
    growth["growth_despite_governance"] = bool(
        actions and ver["readable_delta"] > 0)

    def _nogo(r):
        return (r.get("reclaim_bytes", 0) == 0 and r.get("migrate_bytes", 0) == 0)

    streak_rows = entries[-2:] + [{"readable_total": readable_total(after),
                                   "reclaim_bytes": sum(a["bytes"] for a in actions
                                                        if a["kind"] == "reclaim"),
                                   "migrate_bytes": sum(a["bytes"] for a in actions
                                                        if a["kind"] == "migrate")}]
    rt_vals = [r.get("readable_total") for r in streak_rows]
    # 减法识别律（floating_mirror v1.2.325 教训）：做了减法而系统不记账，
    # 人就会以为减法无效、转而放弃减法。故「可读载荷下降」必须能被对上账。
    _prev_rt = entries[-1].get("readable_total") if entries else None
    _cur_rt = readable_total(after)
    for _a in actions:
        if _a.get("kind") == "compress" and "_pending" in _a:
            if _a["_pending"] is not None:
                _a["bytes"] = _a["_pending"] - _cur_rt
            _a.pop("_pending", None)
    _acted = any(a["kind"] in ("reclaim", "migrate", "compress") for a in actions)
    growth["shrink_unlogged"] = bool(
        _prev_rt is not None and _cur_rt < _prev_rt and not _acted)

    growth["only_add_streak"] = bool(
        len(streak_rows) == 3
        and all(_nogo(r) for r in streak_rows)
        and all(v is not None for v in rt_vals)
        and rt_vals[0] < rt_vals[1] < rt_vals[2])

    # R212 第一性修正：reclaim_bytes 的真相源是**快照实测降幅**，不是动作声称值。
    # 实测复现：一次 rollback_dir 回收声称 49327 B（=删除前目录 stat 大小），
    # 快照前后只降 31257 B（部分内容被锚点保留/不在 _snap_total 口径内），
    # 于是 gate 的 C 判据判「回收数不实」。两个量的差不是造假，是口径不同：
    # 声称值测的是「计划删多少」，判据要的是「实际少多少」——判据量对齐后者。
    # 不夸大：声称 > 实测时以实测为准（min）；差额如实记入 reclaim_calibration，
    # 可见不消失（M6）。声称 < 实测（删的目录外还有自然下降）不抢占额外回收功劳。
    claimed_reclaim = sum(a["bytes"] for a in actions if a["kind"] == "reclaim")
    real_reclaim = max(0, ver.get("snapshot_reclaimed") or 0)
    calibrated_reclaim = min(claimed_reclaim, real_reclaim) if claimed_reclaim else 0
    if claimed_reclaim != calibrated_reclaim:
        growth["reclaim_calibration"] = {
            "claimed": claimed_reclaim, "measured": real_reclaim,
            "used": calibrated_reclaim,
            "why": "R212：reclaim_bytes 以快照实测为准，声称值>实测时不夸大；"
                   "差额=口径差（计划删除 vs 实际快照降幅），非隐藏删除",
        }

    # R228/#33：round 是事件序（从 growth-ledger 末条 ### R# 取），不是墙钟。
    # 容量新鲜度由「台账轮号 vs 当前轮号」判，不再用 now()-ts（母规则第4次复现）。
    def _last_round_number():
        try:
            import re as _re
            gl = Path(root) / "archive" / "governance" / "growth-ledger.md"
            txt = gl.read_text(encoding="utf-8")
            nums = [int(m) for m in _re.findall(r"^#{2,3}\s*R(\d+)\b", txt, _re.M)]
            return max(nums) if nums else 0
        except (OSError, ValueError):
            return 0

    rec = {"ts": _now(), "round": _last_round_number(), "dry": dry,
           "policy": pol.get("_source"),
           "rate": rt, "before": g0, "after": g1,
           "payload_total": growth["payload_total"],
           "readable_total": readable_total(after),
           "actions": actions,
           "reclaim_bytes": calibrated_reclaim,
           "migrate_bytes": sum(a["bytes"] for a in actions
                                if a["kind"] == "migrate"),
           "verify": ver, "growth": growth}
    append_ledger(root, rec, dry, entries)
    return rec


# ---------------------------------------------------------------- 格局体检（LH）

def _git_tracked(root):
    """git index 成员资格（跟踪维度的权威源）。git 不可用/非仓库 → None。

    为什么权威源是 index 而非磁盘存在性：跟踪备份的缺陷量 =「会随分发面（npm 包/
    clone）与历史面传播」，这个量由 index 成员资格决定——git rm --cached 之后磁盘
    残留只是文件，不再是分发问题；反之磁盘没有但 index 里还挂着（删除未暂存），
    checkout 即复活，仍是缺陷。
    """
    try:
        r = subprocess.run(["git", "ls-files", "-z"], cwd=str(root),
                           capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    out = r.stdout.decode("utf-8", "replace")
    return {x for x in out.split("\0") if x}


def layout_hygiene(root):
    """格局体检（LH）：备份布局缺陷的两个物理量，逐条对齐（R45+ 格局治理 Stage D）。

    缺陷 A「跟踪备份」：量 = git index 成员资格（_git_tracked ∩ 备份形态谓词）。
      → ERROR。这是分发包/历史面污染，必须解除跟踪（git rm --cached）。
    缺陷 B「散乱备份」：量 = 文件系统布局（机制托管位之外的备份形态）。
      → WARN。gc_snapshots 第 3 节有 TTL 回收通道，报出来即有出口，不阻断。

    射程完备性（R102 母题自查）：扫描集合 = os.walk 全树，仅剪 .git/node_modules
    与机制托管位 .rollback（后者有保留策略，属「在治」而非「化外」）。
    退化不静默：git 不可用时缺陷 A 维度明报「不可判」，不冒充通过。
    """
    root = Path(root)
    errors, warnings = [], []
    tracked = _git_tracked(root)
    tracked_bad = []
    if tracked is None:
        warnings.append("git index 维度不可判（git 不可用或非仓库）——缺陷 A 未报，非判通过")
    else:
        tracked_bad = sorted(t for t in tracked
                             if _is_backup_shape(t.rsplit("/", 1)[-1]))
        for t in tracked_bad:
            errors.append("跟踪备份 %s——应 git rm --cached（分发面/历史面污染）" % t)
    scattered, scanned = [], 0
    for dirpath, dirnames, filenames in os.walk(str(root)):
        base = Path(dirpath)
        keep = []
        for d in dirnames:
            if d in (".git", "node_modules"):
                continue
            dp = base / d
            if _is_backup_shape(d):
                if ".rollback" not in dp.parts:
                    scattered.append(str(dp.relative_to(root)) + "/")
                continue          # 备份目录不下钻：内容随目录一并判、一并回收
            keep.append(d)
        dirnames[:] = keep
        for f in filenames:
            scanned += 1
            fp = base / f
            if ".rollback" in fp.parts:
                continue
            if _is_backup_shape(f):
                scattered.append(str(fp.relative_to(root)))
    scattered.sort()
    for s in scattered:
        warnings.append("散乱备份 %s——应 gitignore（防跟踪）或由 gc 超期回收" % s)
    return {"errors": errors, "warnings": warnings,
            "tracked_bad": tracked_bad, "scattered": scattered,
            "scanned_files": scanned, "git": tracked is not None}


def selftest():
    """负例自证（R166「判据的判据」）：抓不住自身缺陷的判据是以全绿形式存在的假覆盖。

    八项：谓词三形态 / 合法件不误伤 / 跟踪备份须抓红 / 散乱备份须抓出 /
    .rollback 托管位不误报 / 干净树全绿（防过报）/ 散乱目录回收（保留锚+TTL 双闸）/
    git 退化显式报告。任一 FAIL → 返回 1。
    """
    import tempfile
    checks = []
    tmp = Path(tempfile.mkdtemp(prefix="lh_selftest_"))
    try:
        (tmp / "SKILL.md.bak_r99").write_text("x", encoding="utf-8")
        (tmp / "_bak_chain_r46.json").write_text("x", encoding="utf-8")
        (tmp / "ok.md").write_text("x", encoding="utf-8")
        rb = tmp / "archive" / ".rollback" / "2099-01-01"
        rb.mkdir(parents=True)
        (rb / "45.pre-R158.md").write_text("x", encoding="utf-8")
        # 散乱备份目录三枚（mtime 递增，全部超 TTL）：应保最近 2、回收最旧 1
        for i, nm in enumerate(("_bak_d1", "_bak_d2", "_bak_d3")):
            d = tmp / nm
            d.mkdir()
            (d / "f.txt").write_text("y", encoding="utf-8")
            old = time.time() - (30 - i) * 86400
            os.utime(d, (old, old))
        # git 维度：临时仓库暂存一枚备份（不 commit，ls-files 即可判）
        git_ok = False
        try:
            subprocess.run(["git", "init", "-q"], cwd=str(tmp),
                           capture_output=True, timeout=30)
            subprocess.run(["git", "add", "SKILL.md.bak_r99"], cwd=str(tmp),
                           capture_output=True, timeout=30)
            git_ok = True
        except (OSError, subprocess.TimeoutExpired):
            pass
        r = layout_hygiene(tmp)
        checks.append(("谓词 .bak 族", _is_backup_shape("SKILL.md.bak_r1")))
        checks.append(("谓词 _bak_ 族", _is_backup_shape("_bak_chain_r46.json")))
        checks.append(("谓词 .orig 族", _is_backup_shape("x.md.orig")))
        checks.append(("合法件不误伤", not _is_backup_shape("harvest.py")))
        checks.append(("散乱备份须抓出", len(r["scattered"]) >= 2))
        checks.append((".rollback 不误报",
                       not any(".rollback" in s for s in r["scattered"])))
        if git_ok:
            checks.append(("跟踪备份须 ERROR",
                           any("SKILL.md.bak_r99" in e for e in r["errors"])))
            checks.append(("git 维度激活", r["git"] is True))
        else:
            checks.append(("git 退化显式报告",
                           any("git" in w for w in r["warnings"])))
        # gc 维度：散乱目录回收（_bak_d1 最旧应回收，_bak_d2/_bak_d3 为锚）
        g = gc_snapshots(tmp, load_policy(tmp), dry=False)
        left = sorted(x.name for x in tmp.iterdir() if x.is_dir())
        checks.append(("散乱目录回收（保锚）",
                       "_bak_d1" not in left and "_bak_d2" in left
                       and "_bak_d3" in left))
        checks.append(("gc 记账含散乱目录",
                       any(a.get("reason") == "scattered_backup_dir_quota"
                           for a in g["actions"])))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print("  [%s] %s" % ("PASS" if ok else "FAIL", n))
    print("LH selftest: %d/%d PASS" % (len(checks) - len(bad), len(checks)))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="容量治理控制器（CAP）")
    ap.add_argument("--root", default=str(HERE.parent))
    ap.add_argument("--dry", action="store_true", help="只报不动（默认）")
    ap.add_argument("--auto", action="store_true", help="执行自动处置链")
    ap.add_argument("--show", action="store_true", help="读最近台账")
    ap.add_argument("--layout", action="store_true",
                    help="格局体检（LH）：跟踪备份=ERROR / 散乱备份=WARN")
    ap.add_argument("--selftest", action="store_true",
                    help="LH 负例自证（判据的判据）")
    ap.add_argument("--note", default="",
                    help="申报一次手工减法/压缩（不申报则裸下降只报 WARN，不会被计为减法）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).resolve()

    if a.selftest:
        return selftest()

    if a.layout:
        r = layout_hygiene(root)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print("[LH] root=%s scanned=%d git=%s tracked_bad=%d scattered=%d"
                  % (root, r["scanned_files"], r["git"],
                     len(r["tracked_bad"]), len(r["scattered"])))
            for e in r["errors"]:
                print("  [ERROR] %s" % e)
            for w in r["warnings"][:30]:
                print("  [WARN] %s" % w)
            if len(r["warnings"]) > 30:
                print("  ... 其余 %d 条略" % (len(r["warnings"]) - 30))
        return 1 if r["errors"] else 0

    if a.show:
        rows = read_ledger(root)
        if a.json:
            print(json.dumps(rows[-3:], ensure_ascii=False, indent=1))
        else:
            for r in rows[-3:]:
                print(r["ts"], "actions=%d reclaim=%d migrate=%d" % (
                    len(r.get("actions", [])), r.get("reclaim_bytes", 0),
                    r.get("migrate_bytes", 0)))
                for k, v in (r.get("after") or {}).items():
                    print("   %-11s %s %8d/%8d B  %5.2f%%  rounds=%s" % (
                        k, v["level"], v["payload"], v["cap"],
                        v["headroom_pct"], v["rounds_left"]))
        return 0

    dry = not a.auto
    rec = govern(root, dry=dry, note=a.note)
    if a.json:
        print(json.dumps(rec, ensure_ascii=False, indent=1))
        return 0
    print("[CAP] %s  dry=%s  policy=%s  rate=%s B/round (%s, n=%d)" % (
        rec["ts"], rec["dry"], rec["policy"], rec["rate"]["per_round"],
        rec["rate"]["verdict"], rec["rate"]["n"]))
    for k, v in rec["after"].items():
        print("  %-11s %-8s %8d / %8d B  余 %5.2f%% (target %.1f)  rounds_left=%s" % (
            k, v["level"], v["payload"], v["cap"], v["headroom_pct"],
            v["target_pct"], v["rounds_left"]))
    print("  snapshot     %d -> %d B (回收 %d)" % (
        rec["verify"]["snapshot_before"], rec["verify"]["snapshot_after"],
        rec["verify"]["snapshot_reclaimed"]))
    print("  payload      %d -> %d B (Δ%+d)" % (
        rec["verify"]["payload_before"], rec["verify"]["payload_after"],
        rec["verify"]["payload_delta"]))
    print("  actions      %d (reclaim %d B / migrate %d B)" % (
        len(rec["actions"]), rec["reclaim_bytes"], rec["migrate_bytes"]))
    for x in rec["actions"][:10]:
        print("    - %-8s %-52s %8d B  %s" % (
            x["kind"], x["target"][:52], x["bytes"], x["reason"]))
    if rec["growth"]["growth_despite_governance"]:
        print("  [WARN] growth_despite_governance：本轮处置前后**可读载荷**净增 %+d B"
              "（全量载荷 %+d B 仅作资产参考，不参与判定）"
              % (rec["growth"].get("readable_delta") or 0,
                 rec["growth"]["net_in_run"]))
    if rec["growth"].get("shrink_unlogged"):
        print("  [WARN] shrink_unlogged：可读载荷下降 %d B 但无处置记录——"
              "减法未被识别，用 --note 申报" % (_prev_rt - _cur_rt))
    if rec["growth"]["only_add_streak"]:
        print("  [WARN] only_add_streak：连续 3 轮只加不减")
    return 0


if __name__ == "__main__":
    sys.exit(main())
