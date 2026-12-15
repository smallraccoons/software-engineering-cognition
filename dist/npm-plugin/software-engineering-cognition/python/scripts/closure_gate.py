#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""closure_gate · 域交付闭包引擎（R184）

## 替代的第一性

四个源插件（collab-topology-audit / prd-closure-audit /
bid-tech-proposal / delivery-no-pseudoblock）表面是四套知识，底层是同一个结构：

    给定产物 → 按声明的全集逐项判定 → 出带证据的判定表 → 失败挡住交付

差别只有三个参数：**全集、产物类型、判定颜色**。
所以「替代」的正确单位不是四份正文，而是：

    一个参数化引擎（本文件） + 四份域规格（archive/.closure-domains.json）

加第 5 个域＝加一份规格，不改引擎一行代码——这是替代能够"快速"的原因，
也是与"把 D1–D12 抄进本插件"的根本区别（后者只是换了地方继续逐实例维护）。

## 判据的三条硬纪律

1. **判别力**：每条 MACHINE 项必须自带 `probe.hit` / `probe.clean`。
   有样本使它报出、也有样本使它不报，才算判据；只报不赦的恒红项不算。
   （承接 bid-tech-proposal 的判别力元规则：写不出 positive 等于无法证明能发现缺陷。）
2. **不伪造机判**：MANUAL/META 项不靠正则猜，调用方须给 `evidence[id]`；
   缺失即 `UNPROVEN`，不是 `PASS`。语义真伪、感官签收、取向裁定留给人。
3. **委托须可解析**：DELEGATED 项给出真实目标路径；目标不存在即红，
   不得用"本插件已覆盖"把外部能力吞掉。

## 不做

- 不复制四个插件的正文、不复制 39 道门禁的正则。
- 不判定语义真伪（评委主观分、内容质量、视觉/听觉签收）。
- 不在判据里自报"已替代"——替代度由 `--plan` 的机读读数给出。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _P  # noqa: E402
import peers as _PEERS  # noqa: E402 · R250：委托目标解析收敛到唯一出口

# R250：peer 解析的可注入出口。生产路径＝peers.locate（sibling→host→env 单源）；
# selftest 注入「恒 absent」模拟隔离形态，使三态判别力不依赖机器真实布局。
_peer_locate = _PEERS.locate

SPEC_REL = "archive/.closure-domains.json"
DETECTORS = ("forbid_patterns", "require_patterns",
             "require_evidence", "order_after", "delegated")
LEVELS = ("MACHINE", "MANUAL", "META", "DELEGATED")
VERDICTS = ("PASS", "HIT", "UNPROVEN", "DELEGATED")


def spec_path():
    """规格是引擎资产：永不从 root 取（R161 三作用域）。"""
    return _P.eng("archive", ".closure-domains.json")


def load(root=None):
    p = spec_path()
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, ["闭包域规格缺失或不可解析：%s（%s）" % (p, str(exc)[:120])]
    if not isinstance(d.get("domains"), dict) or not d["domains"]:
        return None, ["闭包域规格无 domains（四域声明为空＝替代未开始）"]
    return d, []


def _resolve_target(target):
    """委托目标：绝对路径直接用；相对路径按 peers 唯一出口解析兄弟插件。

    R250 修复：旧实现写死 `_P.ENGINE_ROOT.parent`。开发根外置到
    `D:/pythonWorkSpace/software-engineering-cognition` 后，父目录下没有兄弟
    插件（真身在 `~/.workbuddy/skills`），导致源树形态的合法委托被误判为
    unverifiable、selftest 的 present 断言失败。位置解析必须收敛到 peers.locate
    （sibling→host→env 单一出口），判据不再自持一套路径假设。
    """
    p = Path(target)
    if p.is_absolute():
        return p
    parts = str(target).replace("\\", "/").strip("/").split("/")
    if not parts:
        return p
    name = parts[0]
    base, _how, state = _peer_locate(name)
    if state == "available" and base is not None:
        return base.joinpath(*parts[1:]) if len(parts) > 1 else base
    # 兄弟插件在任何根都缺席：回退旧候选，让 delegate_state 判 missing/unverifiable
    return _P.ENGINE_ROOT.parent / p


def _peer_names(d):
    """兄弟插件名集合，从规格各域 source 字段派生——不硬编码插件名。

    源树里这些兄弟插件真实存在，委托目标可验证；分发包/隔离副本按设计
    只携带本引擎，兄弟插件不在包内，此刻「目标不存在」是预期而非缺陷。
    用 source 做作用域判据＝判据的物理量（委托可解析性）对齐作用域。
    """
    out = set()
    for dom in (d.get("domains") or {}).values():
        src = str(dom.get("source") or "").strip().split("/")[0]
        if src:
            out.add(src)
    return out


def _has_peers(d):
    """是否能看到兄弟插件（=源树形态）。看不到即分发/隔离形态。

    R250：同样收敛到 peers 出口——开发根外置后兄弟插件在宿主 skills 根，
    不在 ENGINE_ROOT.parent。用 peers.locate 判 available，才与 _resolve_target
    同一套位置假设，避免"解析得到却判未见"的双源矛盾。
    """
    names = _peer_names(d)
    for n in names:
        _base, _how, state = _peer_locate(n)
        if state == "available":
            return True
    return False


def delegate_state(target, d):
    """委托目标三态：present（可验证真实执行器）/ missing（源树内写错＝缺陷）
    / unverifiable（分发包内兄弟插件按设计缺席＝非缺陷，须显式记录不可验证）。

    R184 作用域缺陷：旧实现把 missing 与 unverifiable 都压成 ERR，导致
    PORT/PKA 隔离副本（无兄弟插件）必然 FAIL——不是路径写错，是判据把
    「源树可验证」当成「处处可验证」。多态量不得压成二值。

    判别力不依赖文件系统存在性（隔离树里连正常目标都 absent），而依赖
    「目标的 plugin 段是否在规格 source 声明内」：声明内＝合法委托（环境
    缺席则 unverifiable），声明外＝no-such-plugin＝真缺陷。这样负例注入
    no-such 在隔离树里仍报 ERR，修法不制造假通过。
    """
    if not target:
        return "missing", "空目标"
    p = _resolve_target(target)
    if p.exists():
        return "present", str(p)
    # 目标 plugin 段（第一段路径）不在规格 source 声明内＝凭空委托，恒为缺陷。
    plugin = str(target).replace("\\", "/").strip("/").split("/")[0]
    if plugin not in _peer_names(d):
        return "missing", "%s（plugin 段「%s」不在规格 source 声明内＝凭空委托）" % (target, plugin)
    if _has_peers(d):
        return "missing", "%s（兄弟插件根可见但目标不存在）" % target
    return "unverifiable", "%s（合法委托，隔离形态无兄弟插件，包内不可验证）" % target


def _compile(patterns):
    return [re.compile(x) for x in (patterns or [])]


def run_item(item, payload):
    """纯函数：一项 × 一份载荷 → (verdict, evidence)。无副作用、无外部状态。"""
    kind = item.get("detector")
    pid = item.get("id", "?")
    payload = payload or {}
    text = str(payload.get("text") or "")
    if kind == "forbid_patterns":
        hits = [rx.pattern for rx in _compile(item.get("patterns")) if rx.search(text)]
        return ("HIT", "命中：" + " / ".join(hits[:3])) if hits else \
               ("PASS", "全文逐条扫描，禁形零命中（%d 条模式）" % len(item.get("patterns") or []))
    if kind == "require_patterns":
        miss = [p for p in (item.get("patterns") or []) if not re.search(p, text)]
        return ("HIT", "缺少：" + " / ".join(miss[:3])) if miss else \
               ("PASS", "必含模式 %d/%d 齐备" % (len(item.get("patterns") or []),
                                              len(item.get("patterns") or [])))
    if kind == "require_evidence":
        ev = (payload.get("evidence") or {}).get(pid)
        ev = ev.strip() if isinstance(ev, str) else ""
        return ("PASS", "证据：" + ev[:140]) if ev else \
               ("UNPROVEN", "无 %s 的人工/执行证据；不得因正则未命中而判通过" % pid)
    if kind == "order_after":
        order = payload.get("tool_order")
        if not isinstance(order, list) or not order:
            return ("UNPROVEN", "无工具调用序列，加载时机不可判")
        load_tok = item.get("load_token", "")
        work_toks = item.get("work_tokens") or []
        try:
            li = max(i for i, x in enumerate(order) if str(x) == load_tok)
        except ValueError:
            return ("UNPROVEN", "序列中无加载事件 %s" % load_tok)
        late = [i for i, x in enumerate(order)
                if i > li and any(str(x).startswith(t) for t in work_toks)]
        return ("HIT", "加载后仍有实质工作事件（先盖章后干活）：%s" % order[late[0]]) \
            if late else ("PASS", "加载位于最后，之后无实质工作事件")
    if kind == "delegated":
        return ("DELEGATED", "外部执行：" + str(item.get("target") or ""))
    return ("UNPROVEN", "未知检测器 %s——判据不可用时不得默认通过" % kind)


def spec_audit(d, root=None):
    """规格自身体检：结构、判别力、委托可解析。返回 (errs, warns)。"""
    errs, warns = [], []
    for name, dom in (d.get("domains") or {}).items():
        items = dom.get("items") or []
        if not items:
            errs.append("域 %s 无条目（声明了域但没有全集＝空转）" % name)
        seen = set()
        for it in items:
            pid, lv, kd = it.get("id"), it.get("level"), it.get("detector")
            if not pid or pid in seen:
                errs.append("%s：条目 id 缺失或重复（%s）" % (name, pid))
            seen.add(pid)
            if lv not in LEVELS:
                errs.append("%s/%s：level 非法 %s（须 %s）" % (name, pid, lv, "/".join(LEVELS)))
            if kd not in DETECTORS:
                errs.append("%s/%s：detector 未注册 %s" % (name, pid, kd))
                continue
            if kd in ("forbid_patterns", "require_patterns") and not it.get("patterns"):
                errs.append("%s/%s：模式判据无 patterns（恒真＝装饰）" % (name, pid))
            if lv == "MACHINE":
                probe = it.get("probe") or {}
                if "hit" not in probe or "clean" not in probe:
                    errs.append("%s/%s：MACHINE 项无正负探针（无判别力证据）" % (name, pid))
                else:
                    pc = probe.get("clean")
                    ph = probe.get("hit")
                    if kd == "require_evidence":
                        pc = {"evidence": {pid: pc}} if isinstance(pc, str) else pc
                        ph = {"evidence": {pid: ph}} if isinstance(ph, str) and ph else (ph or {})
                    vh, _ = run_item(it, ph if isinstance(ph, dict) else {"text": str(ph)})
                    vc, _ = run_item(it, pc if isinstance(pc, dict) else {"text": str(pc)})
                    if vh not in ("HIT", "UNPROVEN"):
                        errs.append("%s/%s：负探针未报出（得到 %s）" % (name, pid, vh))
                    if vc != "PASS":
                        errs.append("%s/%s：正探针未通过（得到 %s）" % (name, pid, vc))
            if lv in ("MANUAL", "META") and kd == "require_evidence" and not it.get("evidence_key"):
                errs.append("%s/%s：非机判项未声明 evidence_key" % (name, pid))
            if kd == "delegated":
                tgt = it.get("target")
                st, why = delegate_state(tgt, d)
                if st == "missing":
                    errs.append("%s/%s：委托目标不存在 %s" % (name, pid, why))
                elif st == "unverifiable":
                    warns.append("%s/%s：委托目标包内不可验证 %s（须由源树门禁验证，不在此判缺陷）"
                                 % (name, pid, why))
        n_m = sum(1 for i in items if i.get("level") == "MACHINE")
        n_d = sum(1 for i in items if i.get("detector") == "delegated")
        if n_m == 0:
            warns.append("域 %s 无 MACHINE 项：该域只是声明，未形成可执行替代" % name)
        if dom.get("delegates"):
            for t in dom["delegates"]:
                st, why = delegate_state(t.get("target"), d)
                if st == "missing":
                    errs.append("域 %s 委托组目标不存在：%s" % (name, why))
                elif st == "unverifiable":
                    warns.append("域 %s 委托组目标包内不可验证：%s（源树门禁已验证，非缺陷）"
                                 % (name, why))
        warns.append("域 %s：MACHINE %d / 非机判 %d / 委托项 %d"
                     % (name, n_m, len(items) - n_m, n_d))
    return errs, warns


def audit(root=None, payload=None, domain=None):
    d, err = load(root)
    if err:
        return {"ok": False, "why": err, "domains": {}, "errs": err, "warns": []}
    e, w = spec_audit(d, root)
    out = {}
    for name, dom in d["domains"].items():
        if domain and name != domain:
            continue
        rows = [dict({"id": i.get("id"), "label": i.get("label", ""),
                      "level": i.get("level"), "detector": i.get("detector")},
                     **dict(zip(("verdict", "evidence"), run_item(i, payload))))
                for i in (dom.get("items") or [])]
        cnt = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
        out[name] = {"rows": rows, "count": cnt,
                     "artifact": dom.get("artifact", ""),
                     "source": dom.get("source", "")}
    return {"ok": not e, "why": [], "errs": e, "warns": w, "domains": out}


def snapshot(domain, payload):
    """按源插件格式输出逐项快照：每项写出实际核对了什么，不用判定标签替代扫描。"""
    a = audit(domain=domain, payload=payload)
    dom = a["domains"].get(domain)
    if not dom:
        return "域 %s 不存在" % domain
    lines = ["闸门快照｜%s" % domain]
    for r in dom["rows"]:
        lines.append("- %s %s：%s → %s" %
                     (r["id"], r["label"], r["evidence"], r["verdict"]))
    c = dom["count"]
    lines.append("→ HIT %d / UNPROVEN %d / DELEGATED %d / PASS %d" %
                 (c["HIT"], c["UNPROVEN"], c["DELEGATED"], c["PASS"]))
    return "\n".join(lines)


def plan():
    d, err = load()
    if err:
        return {"ok": False, "why": err}
    out = {}
    for name, dom in d["domains"].items():
        its = dom.get("items") or []
        out[name] = {
            "source": dom.get("source"),
            "artifact": dom.get("artifact"),
            "total": len(its),
            "machine": sum(1 for i in its if i.get("level") == "MACHINE"),
            "manual": sum(1 for i in its if i.get("level") in ("MANUAL", "META")),
            "delegated": sum(1 for i in its if i.get("detector") == "delegated")
                         + len(dom.get("delegates") or []),
            "delegate_targets": [t.get("target") for t in (dom.get("delegates") or [])]
                                + [i.get("target") for i in its
                                   if i.get("detector") == "delegated"],
        }
    return {"ok": True, "domains": out}


def selftest():
    n, fails = [0], []

    def rep(cond, why):
        n[0] += 1
        if not cond:
            fails.append(why)

    d, err = load()
    rep(not err, "规格可读：" + str(err))
    if err:
        return _finish(n, fails)
    e, _ = spec_audit(d)
    rep(not e, "规格体检无错：" + "；".join(e[:3]))
    # 判别力实跑：每条 MACHINE 项的负/正探针都要产生预期结果
    for name, dom in d["domains"].items():
        for it in dom.get("items") or []:
            if it.get("level") != "MACHINE":
                continue
            pr = it.get("probe") or {}
            ph, pc = pr.get("hit"), pr.get("clean")
            if it.get("detector") == "require_evidence":
                ph, pc = ({"evidence": {it["id"]: ph}} if isinstance(ph, str) and ph else {}), \
                         {"evidence": {it["id"]: pc}}
            vh, _ = run_item(it, ph if isinstance(ph, dict) else {"text": str(ph or "")})
            vc, _ = run_item(it, pc if isinstance(pc, dict) else {"text": str(pc or "")})
            rep(vh in ("HIT", "UNPROVEN"), "%s/%s 负探针未报出（%s）" % (name, it["id"], vh))
            rep(vc == "PASS", "%s/%s 正探针未通过（%s）" % (name, it["id"], vc))
    # 委托目标三态（R184 作用域缺陷自证）：present/missing/unverifiable 不得压成二值
    real = "bid-tech-proposal/scripts/bid.py"
    st_present, _ = delegate_state(real, d)
    rep(st_present == "present", "源树真实委托目标须判 present，实得 %s" % st_present)
    st_missing, _ = delegate_state("", d)
    rep(st_missing == "missing", "空委托目标须判 missing（缺陷），实得 %s" % st_missing)
    # 伪造一个只有本引擎、无兄弟插件的形态，验证 unverifiable 不被误判为缺陷。
    # 隔离根必须放在临时目录下两层：其父级下无 bid-tech-proposal 等兄弟插件。
    import tempfile
    iso_root = Path(tempfile.gettempdir()) / "__cog_closure_iso__" / "cognition"
    orig = _P.ENGINE_ROOT
    orig_locate = _peer_locate
    try:
        _P.ENGINE_ROOT = iso_root
        # 隔离形态 = 任何 peers 根都看不到兄弟插件（不依赖机器真实布局）。
        globals()["_peer_locate"] = lambda name: (None, "iso:absent", "absent")
        st_uv, _ = delegate_state(real, d)
        rep(st_uv == "unverifiable", "隔离形态无兄弟插件须判 unverifiable，实得 %s" % st_uv)
        e_iso, w_iso = spec_audit(d)
        rep(not any("委托组目标不存在" in x for x in e_iso),
            "隔离形态不得把不可验证的委托目标报为 ERR")
        rep(any("不可验证" in x for x in w_iso),
            "隔离形态须显式 WARN 记录委托目标不可验证（不得静默通过）")
        # 隔离形态下，凭空委托（plugin 段不在 source 声明内）仍须判缺陷——负例判别力
        st_bad, _ = delegate_state("no-such-plugin/scripts/bid.py", d)
        rep(st_bad == "missing", "隔离形态下凭空委托仍须判 missing，实得 %s" % st_bad)
    finally:
        _P.ENGINE_ROOT = orig
        globals()["_peer_locate"] = orig_locate
    # 未知检测器不得静默通过
    v, _ = run_item({"id": "X", "detector": "no_such_detector"}, {"text": ""})
    rep(v == "UNPROVEN", "未知检测器须 UNPROVEN，实得 %s" % v)
    # 无证据的非机判项不得通过
    v, _ = run_item({"id": "Y", "detector": "require_evidence"}, {})
    rep(v == "UNPROVEN", "缺证据须 UNPROVEN，实得 %s" % v)
    return _finish(n, fails)


def _finish(n, fails):
    print("closure_gate 自证：%d 条断言，失败 %d" % (n[0], len(fails)))
    for f in fails:
        print("  FAIL", f)
    return 1 if fails else 0


def _cli():
    import argparse
    ap = argparse.ArgumentParser(description="域交付闭包引擎（四域替代的参数化载体）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--domain", default="delivery")
    ap.add_argument("--file", help="待检产物文本文件（整条消息/文档）")
    ap.add_argument("--evidence", help="证据 JSON：{<item id>: <证据文本>}")
    ap.add_argument("--order", help="工具调用序列 JSON 数组，用于 D12 加载时机")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.plan:
        print(json.dumps(plan(), ensure_ascii=False, indent=1))
        return 0
    payload = {}
    if a.file:
        payload["text"] = Path(a.file).read_text(encoding="utf-8")
    if a.evidence:
        payload["evidence"] = json.loads(Path(a.evidence).read_text(encoding="utf-8"))
    if a.order:
        payload["tool_order"] = json.loads(Path(a.order).read_text(encoding="utf-8"))
    if a.audit:
        r = audit(a.root, payload, a.domain)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r["ok"] else 1
    print(snapshot(a.domain, payload))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
