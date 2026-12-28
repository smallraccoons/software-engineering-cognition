#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨域机制检索：**用格检索，不用词检索**。

R156 的实测失败
--------------
做载荷减法时我检索的是「膨胀 / 预算 / 软引用 / LOD / 流式 / 裁剪」，
而《人物志》里早已沉淀的解法叫「压缩态主文件 / 生成器派生 / 分卷冷存 /
家族上限」。两边词表交集为空 → 检索 0 命中 → 我从 0 造了一遍，其中
三项（压缩态、派生、得失记账）本轮才补上。

根因不是「检索技巧差」，而是三层结构缺陷：
  1) 检索量错位：拿**缺陷的症状描述**去匹配**解法的命名**——不在同一层。
  2) 统一语言已建但未接检索边：J=⟨S,O,R,V⟩ 与 O×R 格只用于分类登记，
     没人用它检索（载体建了、消费边没建 —— 与 LC 判据同族）。
  3) 沉淀格式缺格坐标：落位时只写散文，事后无法按格召回 ——
     所以任何跨域检索都只能回落到词。

本模块修第 2、3 层：检索键＝(对象, 关系) 格，词只作别名；
条目必须带 id/family/cell/aliases/transfer 五要素（MM 机制命名律）。
"""
import json
import re
from functools import lru_cache
from pathlib import Path

try:
    import paths as _paths  # SS 作用域：引擎资产经 paths.eng 解析（同 JQ/index_audit）
except Exception:  # pragma: no cover
    _paths = None


def _criteria_index(root):
    """判据索引用路径：引擎资产先走 paths.eng；paths 不可用回落 root 拼
    （作者仓 state==eng 同源，行为不变）。"""
    if _paths:
        return _paths.eng("archive", ".criteria-index.json")
    return Path(root) / "archive" / ".criteria-index.json"


def _is_fresh(root):
    """R492：fresh 探针（懒导入 bootstrap；失败回落 False 不误降级）。"""
    try:
        import bootstrap as _bs
        return _bs.is_fresh(root)
    except Exception:
        return False

MAP_REL = "archive/.mechanism-map.json"
REQUIRED = ("id", "family", "cell", "aliases", "transfer", "solutions")


def load(root):
    p = Path(root) / MAP_REL
    if not p.is_file():
        return None, "机制等价表缺失：%s（跨域检索不可用＝只能靠词，等于未沉淀）" % MAP_REL
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        return None, "机制等价表解析失败：%s" % exc
    refresh_cells(root, d)
    return d, None


def refresh_cells(root, d):
    """cell 是**派生值**：每次读时由 members 重算，落盘值只作漂移对照。

    为什么不能只信落盘值：R159 实测 7 族里 6 族的 cell 与实现判据实际所在的格不符，
    而没有任何东西报错——因为 cell 是人填的装饰，与实现无因果。R160 先把写入口收到
    registry（只许由 members 派生），但**派生值一旦落盘就成了第二真相**：改了 members
    不刷新 cell，读者仍看到旧格。故读时必重算（缓存键＝源内容本身），
    并把落盘值保留为 cell_stored，供 stale 检测（= 派生层被手改或未刷新）。

    代表格取成员格多数票；全分布留在 cells。跨格族合法：机制本来可作用于对象族的
    不同层级（MM-10 核心实现在 OBJ×REFER，外围在 CRITERION×REFER）。
    """
    idx_p = Path(root) / "archive" / ".criteria-index.json"
    try:
        idx = (json.loads(idx_p.read_text(encoding="utf-8")) or {}).get("criteria") or {}
    except (OSError, ValueError):
        return d
    for e in d.get("entries") or []:
        cells = []
        for m in (e.get("members") or []):
            c = (idx.get(m) or {}).get("cell") or []
            if len(c) == 2:
                cells.append(tuple(c))
        if not cells:
            continue
        cnt = {}
        for c in cells:
            cnt[c] = cnt.get(c, 0) + 1
        der = list(max(cnt.items(), key=lambda kv: kv[1])[0])
        e["cell_stored"] = e.get("cell") or []
        e["cell"] = der
        e["cells"] = [list(c) for c in sorted(cnt)]
    return d


@lru_cache(maxsize=8192)
def _frags(t, kmin=2, kmax=4):
    """把一个 term 展开成 2–4 字片段（中文无空格查询的唯一可行底）。

    R357 性能第一性：同一 term 的片段只依赖字符串本身，是纯函数——缓存结果，
    不按调用者重复切 27340 次（cProfile 实测）。返回 tuple（不可变，缓存安全）。

    为什么不引分词器：本项目零第三方依赖（跨宿主搬运的成本必须为零），
    而 2–4 字滑窗在中文里已覆盖绝大多数机制名与术语。**代价是噪声**，
    故计分只取每个 term 的**最长命中片段**，短片段（2 字）不压过长词。
    """
    t = "".join(str(t).split())
    if len(t) <= kmin:
        return (t,) if t else ()
    # 短 term 也要切（"4 条原则" 按空白切出来的是「条原则」——整串在任何机制名里
    # 都不出现，但其中的「原则」是 MM-01 的判据词）。只保留整串会把这个词吃掉。
    out = {t}
    for k in range(kmin, min(kmax, len(t)) + 1):
        for i in range(len(t) - k + 1):
            out.add(t[i:i + k])
    return tuple(sorted(out, key=len, reverse=True))


def lookup(root, cell=None, text=None):
    """返回 {mode, hits, why}。mode=cell 为强匹配，alias 为降级匹配（须声明）。"""
    d, err = load(root)
    if err:
        return {"mode": "none", "hits": [], "why": [err]}
    ents = d.get("entries") or []
    if cell:
        hits = [e for e in ents if list(e.get("cell") or []) == list(cell)]
        return {"mode": "cell", "cell": list(cell), "hits": hits,
                "why": [] if hits else ["该格尚无已沉淀解（不是没有解，是没人按格登记）"]}
    terms = [t for t in re.split(r"[\s,，、/]+", text or "") if t]
    scored = []
    for e in ents:
        pool = [e.get("family", "")] + list(e.get("aliases") or []) + [e.get("problem", "")]
        # 匹配量纲（R156 实测纠正）：原为 `term in alias` 单向整词包含，
        # 「归档轮转」查不到别名「归档」——查询比别名长就漏。
        # 词与别名是**同义集合**，方向不该有偏：任一方向子串命中即可。
        # 这是匹配算法缺陷，不是别名缺失；靠加别名绕过＝把机制问题做成实例补丁。
        # 命中量纲（R160 修正）：原实现 n += 1，把「单字符偶然出现」与「整词命中」
        # 等同计分。实测「51 条 C 实为 4 条原则」里 '条'、'4'（命中 "34%"）两个单字
        # 就给 MM-12 凑了 2 分、压过 MM-01——**新增族一多，噪声命中就把正确项挤下去**，
        # 且召回回归会把它误报成"曾能召回现在不能"。
        # 物量：能否召回取决于「是否提到该机制」，不取决于「字是否出现」。
        # 故：单字 term 不计分；长 term 切成 2–4 字片段（中文无空格时整句当 term
        # 永远匹配不上，原实现只能靠单字噪声"凑活"），每个 term 取**最长命中片段**计分。
        n = 0.0
        for t in terms:
            if not t or len(t) < 2:
                continue
            best = 0
            for f in _frags(t):
                # 片段已按长度降序：最长命中已确定后，后续更短片段不可能改进 best。
                # 只取「最长命中片段」的计分语义不变，省掉了确定性的无效扫描。
                if len(f) < 2 or len(f) <= best:
                    break
                if any(f in x or (len(x) >= 2 and x in f) for x in pool if x):
                    best = max(best, len(f))
            n += best
        if n:
            scored.append((n, e))
    # 中文无空格：整句意图按空白切分只会得到一个 term，词匹配随即 0 命中
    # （实测「要防判据条款条数膨胀」对 7 条机制命中 0）。故 0 命中时降级到
    # **字符 bigram 覆盖率**（启发式），并显式声明 mode=heuristic——
    # 三档强度必须各自可辨：cell(强) > alias(降级) > heuristic(启发式)。
    mode = "alias"
    why0 = ("词匹配为**降级**模式：命中与否取决于别名集覆盖，"
            "别名缺失即漏检（本轮 MM-01..04 就是这样漏的）。")
    if not scored and terms:
        q = "".join(terms)
        def _bg(x):
            return {x[i:i + 2] for i in range(len(x) - 1)}
        qb = _bg(q)
        cand = []
        for e in ents:
            pool = [e.get("family", "")] + list(e.get("aliases") or [])
            best = 0.0
            for x in pool:
                if len(x) < 2:
                    continue
                xb = _bg(x)
                if not xb:
                    continue
                best = max(best, len(qb & xb) / float(len(xb)))
            if best >= 0.5:
                cand.append((best, e))
        cand.sort(key=lambda x: -x[0])
        scored = cand
        mode = "heuristic"
        why0 = ("**启发式**（字符 bigram 覆盖 ≥0.5）：仅在 alias 0 命中时兜底，"
                "会含假阳性，须人工确认；不得据此直接登记复用。")
    scored.sort(key=lambda x: -x[0])
    return {"mode": mode, "terms": terms, "hits": [e for _, e in scored],
            "why": [why0,
                    "可靠做法是先定格再查。"]}


def fmt(hits):
    out = []
    for e in hits:
        out.append("[%s] %s  cell=%s" % (e.get("id"), e.get("family"),
                                         "×".join(e.get("cell") or [])))
        out.append("  问题：" + (e.get("problem") or ""))
        for s in e.get("solutions") or []:
            out.append("  已有解（%s）：%s —— %s" % (s.get("where"), s.get("what"), s.get("mech")))
        tr = e.get("transfer") or {}
        out.append("  可迁移：" + (tr.get("可迁移") or ""))
        out.append("  不可迁移：" + (tr.get("不可迁移") or ""))
    return "\n".join(out)


def refresh_write(root):
    """R329 派生值刷新写入口：把 members 重算的 derived cell 写回落盘，
    并把 used_cells 里已落空的坐标跟随 derived 刷新（消除 stale/uncovered）。

    为什么需要：cell 是派生值（禁手填），members 增长后 derived 变了但落盘没跟，
    于是 audit 报 stale（落盘≠派生）而 covered 用 derived 值 → used_cells 的旧坐标
    落空 → CAP-SUB(2) 报"无格坐标"。这是"派生层未跟源"的非实例根因，
    修法是刷新派生值而非手工补格。
    """
    d, err = load(root)  # load 内已 refresh_cells，e["cell"] 现为 derived
    if err:
        return {"ok": False, "why": err}
    changed = 0
    for e in d.get("entries") or []:
        cur = list(e.get("cell") or [])
        stored = e.get("cell_stored")
        if stored and list(stored) != cur:
            changed += 1
        e["cell"] = cur
        e.pop("cell_stored", None)  # 刷新后落盘=派生，不再留漂移对照的旧值
        # 注意：不写 cell_declared——那是 registry.py#set_declared_cell 的字段，
        # 写它会构成 WO 字段重叠（真双源）。派生刷新只动 cell/used_cells。
    # used_cells：落空坐标跟随 derived 刷新（按机制名对应的 family 的 derived cell）
    cov = {tuple(e.get("cell") or []) for e in d.get("entries") or []}
    used = d.get("used_cells") or {}
    refreshed = []
    for name, cell in list(used.items()):
        if tuple(cell) in cov:
            continue
        # 优先按 family 名匹配（如 "CAP-SUB(2) 生成器派生" 去掉编号前后缀 →
        # family "生成器派生"），priority 高于 solutions 扫描（后者会误命中别族）。
        base = str(name).split(" ")[0]
        mech_name = str(name).split(" ", 1)[1] if " " in str(name) else ""
        target = None
        # ① family 名匹配
        for e in d.get("entries") or []:
            if mech_name and str(e.get("family") or "") == mech_name:
                target = list(e.get("cell") or [])
                break
        # ② 回退：solutions 里 mech 名（含 base）命中
        if not target:
            for e in d.get("entries") or []:
                for s in e.get("solutions") or []:
                    if base and base in str(s.get("mech") or ""):
                        target = list(e.get("cell") or [])
                        break
                if target:
                    break
        if target and tuple(target) in cov:
            used[name] = target
            refreshed.append({"mech": name, "before": list(cell), "after": target})
    d["used_cells"] = used
    p = Path(root) / MAP_REL
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"ok": True, "changed": changed, "used_cells_refreshed": refreshed, "path": str(p)}


def audit(root):
    """MM 机制命名律体检：五要素齐全 + cell 在索引取值域内 + 与已用格对账。"""
    d, err = load(root)
    if err:
        return {"ok": False, "why": [err], "bad": [], "uncovered": []}
    try:
        idx = json.loads(_criteria_index(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        idx = {}
    objs, rels = set(idx.get("objects") or []), set(idx.get("relations") or [])
    bad, covered, unregistered, stale = [], {}, [], []
    for e in d.get("entries") or []:
        miss = [k for k in REQUIRED if not e.get(k)]
        cell = e.get("cell") or []
        # 派生缓存漂移：落盘 cell 与按 members 重算的结果不符（改了成员没刷新，
        # 或有人手改了派生层）。这是"派生值当真相"的机器可判形态。
        st = e.get("cell_stored") or []
        if st and list(st) != list(cell):
            stale.append({"id": e.get("id"), "stored": st, "derived": cell})
        if not (isinstance(cell, list) and len(cell) == 2):
            miss.append("cell 不是二元组")
        elif objs and rels and (cell[0] not in objs or cell[1] not in rels):
            miss.append("cell 不在索引对象×关系取值域内")
        if miss:
            bad.append({"id": e.get("id"), "missing": miss})
        else:
            covered[tuple(cell)] = covered.get(tuple(cell), 0) + 1
    # 本插件已实现的机制，是否都在表里有格（否则＝又一份匿名沉淀）
    used = d.get("used_cells") or {}
    for name, cell in used.items():
        if tuple(cell) not in covered:
            unregistered.append({"mech": name, "cell": cell,
                                 "why": "本域已实现但等价表无对应条目（匿名沉淀，跨域不可召回）"})
    return {"ok": not bad and not unregistered and not stale, "why": [],
            "bad": bad, "stale": stale,
            "uncovered": unregistered, "cells": {"".join(k): v for k, v in covered.items()}}


# 单一入口纪律：本文件曾有两个 `__main__` 块，先执行的那个会吞掉后加的
# --pre / --claim-rate（新增子命令静默失效）。入口只许一处。
def receipt(root, intent, cells=None, verdict="new", why=""):
    """造前查凭据（可复算）。**这是把检索从"习惯"变成"义务"的唯一载体。**

    为什么必须可复算：凭据制最大的退化是**填表制**——只要事后补个字段就算做过。
    故凭据里存的不是"我查过"，而是**可被第三方重放的对账信息**：
    intent（查了什么）、mode（哪一档强度）、hits（得回了什么）。
    门禁重跑 lookup(intent)，把 hits 对一遍；对不上即视为伪造凭据。

    三态 verdict：
      reuse   格/词已命中，本次应登记复用 → 门禁要求命中的族名/id 出现在判据或条目里
      gap     查过格，格是空的 → 门禁要求至少一个 checked_cell 现在仍为空
      new     确属新造 → 同上，另须人写 why_not_existing
    """
    cells = [list(c) for c in (cells or [])]
    by_alias = lookup(root, text=intent)
    cell_hits, empty, via = {}, [], {}
    for c in cells:
        r = lookup(root, cell=c)
        ids = [e.get("id") for e in r["hits"]]
        cell_hits["×".join(c)] = ids
        for i in ids:
            via.setdefault(i, "cell:" + "×".join(c))
        if not r["hits"]:
            empty.append(c)
    for e in by_alias.get("hits") or []:
        via.setdefault(e.get("id"), "text:" + str(by_alias.get("mode")))
    # hits 必须含**两条通道**的并集：只记词通道会把"按格查到了"记成"没查到"，
    # 于是「复用」凭据全都不可复算（R158 首次实跑即 3/4 被判假）。
    return {"at": None,                     # 由调用方填轮号（机读键须取自 alloc_round）
            "intent": intent,
            "mode": by_alias.get("mode"),
            "hits": list(via.keys())[:6],
            "hit_via": via,
            "checked_cells": cells,
            "cell_hits": cell_hits,
            "empty_cells": empty,
            "verdict": verdict,
            "why": why}


def verify(root, rc):
    """复算凭据。返回 (ok, why)。空凭据、无 intent、hits 对不上都判假。"""
    if not isinstance(rc, dict):
        return False, "凭据不是对象"
    intent = (rc.get("intent") or "").strip()
    if not intent:
        return False, "凭据无 intent（等于没查过，只是占了个字段）"
    if rc.get("mode") not in ("cell", "alias", "heuristic"):
        return False, "凭据未声明检索强度（三档必须可辨）"
    cur = lookup(root, text=intent)
    replayed = {e.get("id") for e in cur.get("hits") or []}
    for c in rc.get("checked_cells") or []:
        replayed |= {e.get("id") for e in lookup(root, cell=c)["hits"]}
    rec_hits = [h for h in (rc.get("hits") or []) if h]
    if rec_hits:
        # 收录即须可复现：不是"交集非空"，是**每一条**都要能重放出
        bad = [h for h in rec_hits if h not in replayed]
        if bad:
            return False, ("凭据记命中 %s，重放（词+格两通道）取不到——"
                           "凭据疑似事后补写" % bad[:3])
    elif replayed:
        # 反向差异不是伪造证据（R160 修正）。凭据是**时刻快照**：它记录"那一轮查的时候
        # 有没有解"。族库在之后补全是正常增长，不是"曾能命中却记成没命中"。
        # 判假的物理量是「记了命中却重放不出」（无中生有），不是「当时无命中而后来有」。
        # 实测样本：check_write_points 的凭据 verdict=gap（格空），R160 建了 MM-12
        # 「入口落盘」后重放命中 MM-12——这恰好证明 gap 描述的是**族库当时的缺口**，
        # 不是判据的属性；若把它判假，就会逼人回头改写历史凭据（造假）。
        return True, ("凭据记 0 命中，重放得 %s——凭据之后族库已补全（正常增长，非伪造）"
                      % sorted(replayed)[:3])
    if rc.get("verdict") == "gap":
        cells = rc.get("checked_cells") or []
        if not cells:
            return False, "verdict=gap 却没记查过哪个格（未查不能说无解）"
        empty = [c for c in cells if not lookup(root, cell=c)["hits"]]
        if not empty:
            return False, ("登记为「格内无解」，但所查的格现在都有机制条目——"
                           "无解是假声明")
    if rc.get("verdict") == "reuse" and not rec_hits:
        return False, "verdict=reuse 却无命中（复用谁？）"
    return True, ""


def receipts_audit(root):
    """造前查义务的体检：只判**自报新造**的条目（有 by_round 的）。

    存量不追溯：给老条目补凭据只能补空凭据（当时查没查无从复算），
    补了就是造假达标。故存量只报数，不判红、不要求回填。
    """
    d, err = load(root)
    idx_p = _criteria_index(root)
    if err or not idx_p.is_file():
        return {"ok": False, "why": [err or "索引缺失"], "denom": 0,
                "passed": [], "failed": [], "legacy": 0}
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    rectr = [("criterion", n, v) for n, v in (idx.get("criteria") or {}).items()
             if v.get("by_round")]
    rectr += [("mechanism", e.get("id"), e) for e in (d.get("entries") or [])
              if e.get("by_round")]
    passed, failed = [], []
    for kind, name, v in rectr:
        rc = v.get("pre_use")
        if not rc:
            failed.append({"kind": kind, "name": name,
                           "why": "自报本轮新增但无 pre_use 凭据（等于未造前查）"})
            continue
        ok, why = verify(root, rc)
        if not ok:
            failed.append({"kind": kind, "name": name, "why": why})
            continue
        if rc.get("verdict") == "reuse":
            blob = " ".join([str(v.get("desc") or ""), str(v.get("scope") or ""),
                             str(v.get("note") or ""), str(v.get("why") or "")])
            used = [h for h in (rc.get("hits") or [])
                    if h in blob or any(a and a in blob
                                        for e in (d.get("entries") or [])
                                        if e.get("id") == h
                                        for a in [e.get("family")] + list(e.get("aliases") or []))]
            if not used:
                failed.append({"kind": kind, "name": name,
                               "why": "凭据说命中复用，但条目里没写该族名（查了不用＝白查）"})
                continue
        passed.append(name)
    legacy = (len(idx.get("criteria") or {}) - sum(1 for _, _, v in rectr if _ == "criterion")) \
        + (len(d.get("entries") or []) - sum(1 for k, _, _ in rectr if k == "mechanism"))
    return {"ok": not failed, "why": [], "denom": len(rectr), "passed": passed,
            "failed": failed, "legacy": legacy}


def recheck_legacy(root):
    """R217：对「存量无造前查凭据」重走一次实践，产出**当前可复核性**读数。

    第一性（用户第 1/2 条质疑）：旧口径把判据量定成「造这条判据**当时**查没查」——
    历史事件，不可逆，于是只能判「无从复算、补＝造假」的死结。但「不可追溯」不等于
    「实践不存在」：造前查的载体（lookup/pre_use）此刻仍在，可**现在**重走一遍。

    严格守住两量的边界（不造假达标）：
      · 本函数产出的是「**现在**重跑检索，存量判据能否命中既有机制族」——当前可判量；
      · 它**不能**证明「当时查过」，也**不写回** pre_use 字段（写回＝伪造历史凭据）；
      · 历史量仍在 receipts_audit().legacy 里如实保留，两者不合并、不互相抵消。

    用途：把死结 WARN 拆成两个可操作读数——历史不可判（保留观测）+ 当前可复核
    （孤立条目点名，交人收成员/退役）。孤立≠缺陷（判据未必都有可迁移父机制，见 cell_gap），
    只报数不判红。
    """
    idx_p = _criteria_index(root)
    if not idx_p.is_file():
        return {"ok": False, "why": ["索引缺失"], "total": 0, "covered": 0,
            "orphan": [], "rate": None, "note": ""}
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    criteria = idx.get("criteria") or {}
    covered, orphan = [], []
    for name, v in criteria.items():
        if v.get("by_round"):
            continue                      # 只复核存量；新条目另由 receipts_audit 强制
        intent = " ".join(str(v.get(k) or "") for k in ("desc", "scope", "name"))[:120].strip() or name
        hits = (lookup(root, text=intent).get("hits") or [])
        ids = [e.get("id") for e in hits if e.get("id")]
        if ids:
            covered.append({"criterion": name, "mech": ids[:3]})
        else:
            orphan.append(name)
    total = len(covered) + len(orphan)
    rate = round(100.0 * len(covered) / max(1, total), 1)
    return {"ok": True, "why": [], "total": total, "covered": len(covered),
            "orphan": orphan, "rate": rate,
            "note": "当前可复核≠当时查过：重跑检索只能证明存量判据此刻有既有解覆盖，"
                    "不写回 pre_use、不消历史 legacy 读数；孤立≠缺陷（判据未必都有父机制）"}


def recheck_selftest():
    """自证：recheck 与历史量分离、孤立≠缺陷、读数可复算。"""
    errs, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    d = recheck_legacy(".")
    rep(d.get("ok") is True, "recheck 应可执行，实得 %s" % d.get("why"))
    rep(isinstance(d.get("total"), int) and d["total"] > 0, "total 应为正数")
    rep(d["covered"] + len(d["orphan"]) == d["total"], "covered+orphan 须守恒")
    rep(0 <= d["rate"] <= 100, "rate 应在 0-100")
    rep("不写回" in d["note"], "note 须显式声明不写回历史凭据（防造假达标）")
    # 可复算性：同一输入两次读数须一致
    d2 = recheck_legacy(".")
    rep(d2.get("covered") == d.get("covered") and d2.get("orphan") == d["orphan"],
        "recheck 须可复算（两次读数一致）")
    # 边界：当前覆盖高不等于历史凭据在场——两者必须来自不同函数
    hist = receipts_audit(".")
    rep("legacy" in hist and "orphan" in d, "历史 legacy 与当前 orphan 须并存不合并")
    print("recheck 自证：%s（%d 条断言，失败 %d）；实测 total=%d covered=%d orphan=%d rate=%s%%"
          % ("PASS" if not errs else "FAIL", n[0], len(errs),
             d["total"], d["covered"], len(d["orphan"]), d["rate"]))
    for e in errs:
        print("  ✗", e)
    return 0 if not errs else 1


CASES_REL = "archive/.mechanism-cases.json"


def recall(root):
    """可召回率：判据量＝能召回正确条目的比例（不是表有几条）。

    失败分两类，**不得混同**：
      known_gap=True   已登记缺口（语义跨度大 / 别名薄），报数不判红——
                       判红会逼着人删 case 或改期望值，等于造假达标；
      known_gap=False  **回归**：曾经能召回现在不能，必须判红。
    """
    p = Path(root) / CASES_REL
    if not p.is_file():
        return {"ok": False, "readable": False, "fresh": _is_fresh(root),
                "why": "真值集缺失：%s（无 case 则召回率不可测＝自证）" % CASES_REL,
                "total": 0, "pass": 0, "fail": [], "unproven": [], "rate": None}
    cases = (json.loads(p.read_text(encoding="utf-8")).get("cases") or [])
    fails, gaps, seen = [], [], set()
    for c in cases:
        r = lookup(root, text=c.get("q"))
        got = (r["hits"][0]["id"] if r["hits"] else None)
        if got:
            seen.add(got)
        if got != c.get("expect"):
            rec = {"q": c.get("q"), "expect": c.get("expect"), "got": got,
                   "src": c.get("src")}
            (gaps if c.get("known_gap") else fails).append(rec)
    d, _ = load(root)
    ents = (d or {}).get("entries") or []
    unproven = [e.get("id") for e in ents if e.get("id") not in seen]
    n_alias = sum(len(e.get("aliases") or []) for e in ents)
    return {"ok": not fails, "readable": True, "why": "", "total": len(cases), "pass": len(cases) - len(fails) - len(gaps),
            "rate": round(100.0 * (len(cases) - len(fails) - len(gaps)) / max(1, len(cases)), 1),
            "fail": fails, "gap": gaps, "unproven": unproven,
            "aliases": n_alias, "alias_case_ratio": round(n_alias / max(1, len(cases)), 1)}


def cell_gap(root):
    """格覆盖缺口：检索按格查，格无条目即返回空。

    「有判据无机制」**不判红**：判据是域内实例，不必都有可迁移父机制。
    但必须**报数**——不报就等于宣称「按格检索可用」，而实测 12/16 高频格为空。
    """
    idx_p = Path(root) / "archive" / ".criteria-index.json"
    d, _ = load(root)
    if not d or not idx_p.is_file():
        return {"cells_with_criteria": 0, "gap": [], "gap_criteria": 0, "pct": None}
    have = set(tuple(e.get("cell") or []) for e in d.get("entries") or [])
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    cnt = {}
    for v in (idx.get("criteria") or {}).values():
        c = v.get("cell") or []
        if len(c) == 2:
            cnt[tuple(c)] = cnt.get(tuple(c), 0) + 1
    gap = sorted(((c, n) for c, n in cnt.items() if c not in have),
                 key=lambda x: -x[1])
    tot = sum(cnt.values())
    return {"cells_with_criteria": len(cnt), "gap": gap,
            "gap_criteria": sum(n for _, n in gap),
            "pct": round(100.0 * sum(n for _, n in gap) / max(1, tot), 1)}

def pre_use(root, intent):
    """造前查（pre-use）：**造新机制之前**先查此格是否已有解。

    为什么必须有这一步：被动检索只在「出口耗尽」时触发（budget_governor），
    而真正该查的时刻是「我要造一个新机制之前」——那一刻没有任何环节会
    触发检索，所以 R156 的「检索 0 命中 → 从 0 造一遍」会在每个域反复复发。
    机器只给候选与格清单，**造不造、叫什么名，仍是人的决策**。

    输出同时给两条通道并标注强弱：格（强）优先，词（降级）。
    """
    d, err = load(root)
    if err:
        return {"ok": False, "why": err}
    by_alias = lookup(root, text=intent)
    have_cells = sorted({tuple(e.get("cell") or []) for e in (d.get("entries") or [])})
    return {"ok": True, "intent": intent,
            "alias_mode": by_alias,
            # 主输出是「定格」而非「命中」：实测中文整句走词/启发式通道命中率低
            # （「要防判据条款条数膨胀」对 7 条机制 0 命中）。造前查的正确交互是
            # 先定格再按 --cell 查；词通道只是辅助，未命中不等于无解。
            "cells_with_mech": [list(c) for c in have_cells],
            "next": ("① 先把意图定成一个格 (对象,关系)；② 用 --cell 查该格是否已有解；"
                     "③ 命中→登记复用（desc/scope 写出族名），未命中→按 MM 五要素新增"
                     "条目且同时加 1 条真值 case。只加别名不加 case ＝ 字典自证。"
                     "注意：词/启发式通道未命中属常态，不得据此断定「无解」。")}


def claim_rate(root):
    """造前查使用率：格内已有机制条目的判据，有没有写出该机制族名。

    R156 实测 0/22——「造前查」这条边从未被使用。这是「自动升级」不能
    自动发生的真实原因：通道建了，触发点没接。判据只报数不判红
    （强制填报会逼出假声明，比不填更坏）。
    """
    d, _ = load(root)
    idx_p = Path(root) / "archive" / ".criteria-index.json"
    if not d or not idx_p.is_file():
        return {"n": 0, "claimed": 0, "unclaimed": [], "rate": None}
    cell2 = {tuple(e.get("cell") or []): e for e in d.get("entries") or []}
    idx = json.loads(idx_p.read_text(encoding="utf-8"))
    claimed, unclaimed = 0, []
    for name, v in (idx.get("criteria") or {}).items():
        m = cell2.get(tuple(v.get("cell") or []))
        if not m:
            continue
        blob = " ".join([str(v.get("desc") or ""), str(v.get("scope") or ""),
                         str(v.get("alias") or ""), str(v.get("derived_by") or "")])
        if m.get("family") in blob or m.get("id") in blob or \
                any(a and a in blob for a in (m.get("aliases") or [])):
            claimed += 1
        else:
            unclaimed.append({"criterion": name, "mech": m.get("id"),
                              "family": m.get("family")})
    n = claimed + len(unclaimed)
    return {"n": n, "claimed": claimed, "unclaimed": unclaimed,
            "rate": round(100.0 * claimed / max(1, n), 1)}



def _cli():
    import argparse
    ap = argparse.ArgumentParser(description="跨域机制检索（格优先，词为降级）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--cell", help="按格检索，如 CAPACITY,CONTAIN")
    ap.add_argument("--text", help="按词检索（降级模式）")
    ap.add_argument("--pre", help="造前查：造新机制前先查此格是否已有解")
    ap.add_argument("--receipt", help="生成造前查凭据（可粘贴进条目，门禁会复算）")
    ap.add_argument("--rc-cells", default="", help="凭据查过的格，分号分隔，如 A,B;X,Y")
    ap.add_argument("--rc-verdict", default="new", choices=("new", "reuse", "gap"))
    ap.add_argument("--rc-why", default="", help="new/gap 的理由（人写）")
    ap.add_argument("--receipts-audit", action="store_true")
    ap.add_argument("--recheck", action="store_true", help="R217 存量当前可复核性（≠当时查过）")
    ap.add_argument("--selftest-recheck", action="store_true", help="R217 recheck 自证")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--claim-rate", action="store_true")
    ap.add_argument("--write", action="store_true",
                    help="R329 派生值刷新：把 derived cell 写回落盘并刷新 used_cells 落空坐标")
    a = ap.parse_args()
    if a.write:
        print(json.dumps(refresh_write(a.root), ensure_ascii=False, indent=1))
        return
    if a.selftest_recheck:
        import sys as _sys
        _sys.exit(recheck_selftest())
    elif a.receipt:
        cells = [[y.strip() for y in x.split(",") if y.strip()]
                 for x in a.rc_cells.split(";") if x.strip()]
        print(json.dumps(receipt(a.root, a.receipt, cells, a.rc_verdict, a.rc_why),
                         ensure_ascii=False, indent=1))
    elif a.receipts_audit:
        print(json.dumps(receipts_audit(a.root), ensure_ascii=False, indent=1))
    elif a.recheck:
        print(json.dumps(recheck_legacy(a.root), ensure_ascii=False, indent=1))
    elif a.pre:
        r = pre_use(a.root, a.pre)
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif a.claim_rate:
        print(json.dumps(claim_rate(a.root), ensure_ascii=False, indent=1))
    elif a.cell:
        print(json.dumps(lookup(a.root, cell=[x.strip() for x in a.cell.split(",")]),
                         ensure_ascii=False, indent=1))
    elif a.text:
        print(json.dumps(lookup(a.root, text=a.text), ensure_ascii=False, indent=1))
    else:
        print(json.dumps(audit(a.root), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    _cli()
