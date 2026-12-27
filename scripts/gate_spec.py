#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CAP-SUB(3) 压缩态主文件 + 生成器派生：判据输入的单一真相源。

问题（实测，非推断）
-------------------
cognition_gate.py 有三条判据用 `section_between(skill_text, r"^##\\s*X")`
从 SKILL.md **散文正文**里正则抽字符串：
  · 过程产物门禁六条：正文出现 `| G1 |` 就判该门禁「通过」
  · 元认知状态轴：正文出现 13 个 token 就判「齐备」
  · 通用认知律：正文含 A1/A2/A3 + 两处 references 指针

由此产生三个**同族**后果（不是三个独立 bug）：
  1) 判据物理量错位：存在性 ≠ 结构完整性。G1–G6 无任何执行器，判据仍报
     「通过」——射程外通过不报缺陷（用户既有命题的复现）。
  2) 正文不可迁移：迁走任一节即断一条判据 → sink 报 5 节 BLOCKED，
     SKILL 余量只能靠加阈值或删条款解决（都是造假或砍机制）。
  3) 措辞即契约：改写同义句即判红（JR「书写惯例即实例」同族）。

解法：不换一个地方读散文，而是把判据输入改成**结构化字段**，
并按三态解析（fail-closed：缺就声明缺，不得冒充通过）：
    spec   → archive/.gate-spec.json   （单一真相源，机读）
    inline → SKILL 正文                （兼容位；命中即报 fallback_inline）
    none   → 判 undefined              （不得计为通过）

executor / delegated 的可解析性单独判：这是「声明绑定实现」的消费边，
只声明不解析＝又一处「建了载体不建消费边」。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import json
import re
from pathlib import Path

SPEC_REL = "archive/.gate-spec.json"
REQUIRED_GATES = ("G1", "G2", "G3", "G4", "G5", "G6")


def _read(p):
    try:
        return Path(p).read_text(encoding="utf-8")
    except OSError:
        return None


def load(root):
    """三态解析判据输入。返回 {source, spec, why}；source∈{spec,inline,none}。

    R492 SS 作用域：.gate-spec.json 是引擎资产（判据输入随引擎发布），先读 ENG——
    发布后陌生项目 state 根没有 spec，从 state 读会假报「判据输入仍在 SKILL.md
    正文」（fresh 假红）；state 根读取保留为旧形态回退（作者仓 state==eng 同源）。
    """
    root = Path(root)
    raw = _read(ENG / SPEC_REL)
    if raw is None:
        raw = _read(root / SPEC_REL)
    if raw:
        try:
            spec = json.loads(raw)
        except ValueError as exc:
            return {"source": "none", "spec": None,
                    "why": ["%s 解析失败：%s（不得回落正文冒充已判）" % (SPEC_REL, exc)]}
        miss = [k for k in ("process_gates", "status_axis", "general_layer")
                if not isinstance(spec.get(k), dict)]
        if miss:
            return {"source": "none", "spec": spec,
                    "why": ["%s 缺块 %s：字段不全时不得计为通过" % (SPEC_REL, miss)]}
        return {"source": "spec", "spec": spec, "why": []}
    skill = _read(ENG / "SKILL.md")
    return {"source": "inline" if skill else "none", "spec": None,
            "why": ["%s 不存在%s：判据输入仍在 SKILL.md 正文（硬引用），"
                    "正文改写/下沉即断判据。须迁入 spec 后此处静默。"
                    % (SPEC_REL, "" if skill else "且 SKILL.md 不可读")]}


def _symbols(path):
    """取 .py 内的顶层与类内函数/变量名（不 import，避免副作用）。"""
    src = _read(path)
    if src is None:
        return None
    return set(re.findall(r"^\s*(?:def|class)\s+(\w+)", src, re.M)) | set(
        re.findall(r"^([A-Z_][A-Z0-9_]{2,})\s*=", src, re.M))


def resolve(root, gate):
    """判一条门禁的**消费强度**：active(实现可解析) / delegated(委托可解析) /
    declared_only(只有声明) 。返回 (state, detail)。

    只声明不解析＝未消费。故 declared_only 不得计入「通过」。
    """
    root = Path(root)
    ex = (gate.get("executor") or "").strip()
    if ex:
        rel, _, sym = ex.partition("::")
        p = root / rel
        if not p.is_file():
            return "declared_only", "executor 文件不存在：%s" % rel
        names = _symbols(p)
        if names is None or (sym and sym not in names):
            return "declared_only", "executor 符号不可解析：%s" % ex
        return "active", ex
    dg = gate.get("delegated") or {}
    if isinstance(dg, str):
        dg = {"ref": dg}
    ref = (dg.get("ref") or "").strip()
    if ref:
        p = root / ref
        if not p.is_file():
            return "declared_only", "delegated 目标不存在：%s" % ref
        anchor = (dg.get("anchor") or "").strip()
        if anchor and anchor not in (_read(p) or ""):
            return "declared_only", "delegated 锚点不存在：%s#%s" % (ref, anchor)
        return "delegated", "%s#%s" % (ref, anchor) if anchor else ref
    return "declared_only", gate.get("unresolved_reason") or "未声明执行器或委托"


def render_gates_block(spec):
    """从 spec 渲染 SKILL 的压缩态门禁表（生成器派生的输出形态）。

    压缩态纪律：每行只留「编号 | 名称 | 一句话判什么」，判据细节在 spec，
    人读细节由 `--show` 渲染。这样表格不再承载契约，改写措辞不断判据。
    """
    rows = ["| # | 门禁 | 判什么（压缩态，详情见 spec） |", "|---|---|---|"]
    for k in REQUIRED_GATES:
        g = spec["process_gates"].get(k) or {}
        rows.append("| %s | **%s** | %s |" % (k, g.get("name", ""), g.get("brief", "")))
    return "\n".join(rows)


def audit(root):
    """给 gate 用的体检报告：三态 + 每条门禁消费强度 + 压缩态是否就位。"""
    root = Path(root)
    r = load(root)
    out = {"source": r["source"], "why": list(r["why"]),
           "gates": {}, "unproven": [], "counts": {}}
    spec = r["spec"]
    if not spec:
        out["counts"] = {"active": 0, "delegated": 0, "declared_only": len(REQUIRED_GATES)}
        out["unproven"] = list(REQUIRED_GATES)
        return out
    c = {"active": 0, "delegated": 0, "declared_only": 0}
    for k in REQUIRED_GATES:
        g = spec["process_gates"].get(k) or {}
        st, det = resolve(root, g)
        out["gates"][k] = {"state": st, "detail": det, "name": g.get("name", "")}
        c[st] += 1
        if st == "declared_only":
            out["unproven"].append("%s(%s)" % (k, det))
    out["counts"] = c
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--render", action="store_true")
    a = ap.parse_args()
    rep = audit(Path(a.root).resolve())
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if a.render and rep["source"] == "spec":
        print("\n--- 压缩态渲染 ---")
        print(render_gates_block(load(a.root)["spec"]))
