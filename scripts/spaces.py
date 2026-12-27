#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三空间 × ⟨C,Ω,Φ,⊨⟩ 四元组的**具象化**与机检（R152）。

## 为什么需要这个脚本

45 号文 §10 写了"每个空间各有一套 ⟨语料 C, 算子集 Ω, 性质类 Φ, 求值语义 ⊨⟩"。
但那只是**一张散文表格**——表格里写的名字如果不能被指称到磁盘上的实体，
"完备性"就是不可判定的空话（谁都能说"我有 C 和 Ω"）。

本脚本把 12 个格子（3 空间 × 4 要素）变成**可解析的指称**：
每格声明一个载体（JSON 路径 / 代码函数 / 正则计数 / 未声明），
解析器去磁盘上真找，找不到就报 BROKEN（声明即空话），没声明就报 EMPTY（未开工）。

## 三档判读（分级理由，M1）

| 档 | 含义 | 处置 |
|---|---|---|
| VERIFIED | 声明了载体且磁盘上解析成功 | 通过 |
| PARTIAL  | 有载体但射程不全（如算子只实现一半） | WARN，列缺什么 |
| EMPTY    | 未声明载体 | WARN（欠账，非造假） |
| BROKEN   | 声明了但解析失败（指称落空） | **ERROR**（空话当能力，属造假风险） |

EMPTY 判 WARN 而非 ERROR：未开工是事实，长期挂 FAIL 会逼人造假达标（R56 教训）。
BROKEN 判 ERROR：宣称有载体却指不到实体，等价于把散文能力当已具备能力。

## 用法

    python spaces.py            # 人读
    python spaces.py --json     # 机读
"""
import ast
import io
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, SCRIPT_DIR)
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）

SPACES = ("J", "A", "P")
ELEMS = ("C", "Omega", "Phi", "models")
LABEL = {"C": "语料", "Omega": "算子集", "Phi": "性质类", "models": "求值语义⊨"}
SPACE_NAME = {"J": "命题空间", "A": "归因空间", "P": "过程空间"}


# ---------------------------------------------------------------- 解析器
def _asset_path(root, ref):
    """SS 作用域解析（R164 纪律）：引擎资产（scripts/**、ENGINE_ARCHIVE、
    references/**.md 认知知识）经 paths.eng 从引擎根解析——发布后陌生项目 root
    没有引擎资产，用 root 拼会假报「文件不存在」（BROKEN→ERR）；state/target
    资产（state.json、台账指针、队列、被审代码）仍归调用方给的 root。"""
    try:
        if paths.scope_of(ref) == "engine":
            return str(paths.eng(str(ref)))
    except Exception:
        pass
    return os.path.join(root, ref)


def _r_json_ptr(root, ref, ptr):
    """JSON 点路径取值。空容器视为未落地（声明了但没内容 = 空话）。"""
    p = _asset_path(root, ref)
    if not os.path.exists(p):
        return False, "文件不存在:%s" % ref
    try:
        v = json.loads(io.open(p, encoding="utf-8").read())
    except Exception as e:
        return False, "解析失败:%s" % str(e)[:40]
    for k in [x for x in str(ptr).split(".") if x]:
        if isinstance(v, dict) and k in v:
            v = v[k]
        elif isinstance(v, list) and k.isdigit() and int(k) < len(v):
            v = v[int(k)]
        else:
            return False, "路径不存在:%s" % ptr
    n = len(v) if hasattr(v, "__len__") else 1
    return (n > 0), "%s=%d 项" % (ptr, n)


def _r_code(root, ref, names):
    """函数/符号须真存在于该文件的 AST 里（防"函数名写在文档里但代码没有"）。"""
    p = _asset_path(root, ref)
    if not os.path.exists(p):
        return False, "文件不存在:%s" % ref
    try:
        tree = ast.parse(io.open(p, encoding="utf-8").read())
    except Exception as e:
        return False, "AST 失败:%s" % str(e)[:40]
    have = {n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    miss = [n for n in names if n not in have]
    if miss:
        return False, "缺符号:%s" % ",".join(miss)
    return True, "%s#%s" % (os.path.basename(ref), ",".join(names))


def _r_grep(root, ref, pattern, minimum=1):
    """正则计数：用于"这段治理账本里必须有 N 处该形态条目"。"""
    p = _asset_path(root, ref)
    if not os.path.exists(p):
        return False, "文件不存在:%s" % ref
    txt = io.open(p, encoding="utf-8", errors="replace").read()
    c = len(re.findall(pattern, txt))
    return (c >= minimum), "%d 处(需≥%d)" % (c, minimum)


def _r_schema(root, ref, ptr):
    """契约-实现联动：index 声明的键，实现里必须都有匹配模式。

    这是 A.⊨ 的真载体。没有它，attribution_schema 只是一张 JSON 表，
    而 attribute() 用自己硬编码的键 —— 两处一旦不一致就是判据双源。
    """
    ok, why = _r_json_ptr(root, ref, ptr)
    if not ok:
        return False, why
    p = _asset_path(root, ref)
    v = json.loads(io.open(p, encoding="utf-8").read())
    for k in [x for x in str(ptr).split(".") if x]:
        v = v[k]
    keys = v.get("keys") if isinstance(v, dict) else None
    if not keys:
        return False, "契约无 keys"
    missing = [k for k in keys if k not in ATTR_PATTERNS]
    return (not missing), ("%d 键全部有实现" % len(keys) if not missing
                           else "声明了但无实现:%s" % ",".join(missing))


def _r_table(root, ref, ptr):
    """性质类登记表：非"有表即完备"，须按 status 分档统计。

    covered/partial/missing 三态由**登记表自报**，解析器只做汇总与核对——
    表里若某类标 missing，说明该性质类在本插件无载体，此时"覆盖了该类"是空话。
    有 missing ⇒ PARTIAL（不是 VERIFIED）：避免"填了张表就算完备"。
    """
    ok, why = _r_json_ptr(root, ref, ptr)
    if not ok:
        return False, why
    p = _asset_path(root, ref)
    v = json.loads(io.open(p, encoding="utf-8").read())
    for k in [x for x in str(ptr).split(".") if x]:
        v = v[k]
    if not isinstance(v, dict):
        return False, "%s 不是登记表" % ptr
    st = [x.get("status") for x in v.values() if isinstance(x, dict)]
    cov, par, mis = st.count("covered"), st.count("partial"), st.count("missing")
    if not st:
        return False, "%s 无 status 字段（表壳）" % ptr
    return True, "%s: covered %d / partial %d / missing %d%s" % (
        ptr, cov, par, mis, "" if not mis else "（有 missing ⇒ 该空间性质类不完备）")


RESOLVERS = {"json_ptr": _r_json_ptr, "code": _r_code, "grep": _r_grep,
             "table": _r_table, "schema_impl": _r_schema}


def resolve_cell(root, cell):
    if not isinstance(cell, dict) or not cell.get("kind"):
        return "EMPTY", "未声明载体", {}
    kind = cell["kind"]
    if kind == "na":
        # N/A 是**判定结果**，不是省略：该要素在本空间不需要实体载体，
        # 因为它不被任何判据消费。两个自洽条件防它变成永久豁免：
        #   ① 必须写理由（why 非空）——否则等于"没想过"；
        #   ② 不得同时写 ref —— 既说不建又指向实体，自相矛盾。
        if not str(cell.get("why") or "").strip():
            return "BROKEN", "标 N/A 但无理由（未判断，不是判定）", {}
        if cell.get("ref") or cell.get("names") or cell.get("ptr"):
            return "BROKEN", "标 N/A 却仍声明载体（自相矛盾）", {}
        return "NA", "不需要载体：" + str(cell["why"])[:80], {}
    fn = RESOLVERS.get(kind)
    if not fn:
        return "BROKEN", "未知载体类型:%s" % kind, {}
    ok, why = fn(root, cell.get("ref", ""), cell.get("ptr") or cell.get("names")
                 or cell.get("pattern"))
    if ok and cell.get("partial"):
        return "PARTIAL", why + "（射程不全：" + str(cell.get("partial")) + "）", {}
    if ok and kind == "table" and ("missing" in why and "missing 0" not in why.split("（")[0]
                                   or "partial 0" not in why.split("（")[0]):
        return "PARTIAL", why, {}
    return ("VERIFIED" if ok else "BROKEN"), why, {}


# ---------------------------------------------------------------- 归因算子（A.Omega）
# 键名与顺序由 index 的 attribution_schema.keys 定义（契约），此处只定义**匹配模式**。
# 两者分离的理由：契约要能改（加第五要素时不改代码即可声明），实现要能验
# （声明了却无实现 = BROKEN）。旧实现把键硬编码在此，与 index schema 成双源。
# 匹配模式的**唯一来源**在 ledger_append（写入口即载体处）。
# 此前此处另有一份更窄的模式集，于是写入口强制合规、盘点器报 0%——
# 两处都不算"写错"，错在同一个语义有两份实现（判据双源）。
sys.path.insert(0, SCRIPT_DIR)
from ledger_append import ATTR_PATTERNS, iter_d_entries   # noqa: E402


def schema_keys(root):
    idx = json.loads(io.open(str(paths.eng("archive", ".criteria-index.json")),
                            encoding="utf-8").read())
    return tuple((idx.get("attribution_schema") or {}).get("keys")
                 or tuple(ATTR_PATTERNS))


def attribute(text, keys=None):
    """把一条缺陷条目按 H-0424 四要素切分：返回 {要素: 命中证据 or None}。

    这是归因空间 Ω 的**最小实体**：没有它，"归因"只是个名词。
    判据是关键词共现（语法层），不是语义理解——只回答"这条缺陷能不能被
    结构化归因"，不回答"归因得对不对"（后者是判定，须人）。
    """
    t = str(text or "")
    out = {}
    for name in (keys or tuple(ATTR_PATTERNS)):
        hit = None
        for p in ATTR_PATTERNS.get(name, ()):
            m = re.search(p, t)
            if m:
                hit = m.group(0)
                break
        out[name] = hit
    return out


def attribution_stats(root, ref="archive/governance/growth-ledger.md"):
    """存量 D 条目的四要素合规率。合规 = 四要素全命中。

    切分复用 ledger_append.iter_d_entries（**单源**）：盘点器与写入口必须
    对同一件事给同一答案，否则写入口强制合规而盘点器报 0%，两边都没错却互相矛盾。
    """
    p = _asset_path(root, ref)
    if not os.path.exists(p):
        return {"total": 0, "full": 0, "detail": "账本不存在"}
    text = io.open(p, encoding="utf-8", errors="replace").read()
    keys = schema_keys(root)
    try:
        import sys as _sys
        _sys.path.insert(0, SCRIPT_DIR)
        import ledger_append as _la
        entries = list(_la.iter_d_entries(text))
    except Exception:
        entries = [(ln, ln) for ln in text.split("\n")
                   if re.match(r"^\s*[-*]?\s*\*\*D[（(]", ln)]
    full, miss = 0, []
    for head, joined in entries:
        a = attribute(joined, keys)
        if all(a.get(k) for k in keys):
            full += 1
        else:
            miss.append({"head": head.strip()[:60],
                         "missing": [k for k in keys if not a.get(k)]})
    return {"total": len(entries), "full": full, "missing": miss,
            "rate": (full * 100 // len(entries)) if entries else 0}


# ---------------------------------------------------------------- 主判据
def run(root, fresh=False):
    idx = json.loads(io.open(str(paths.eng("archive", ".criteria-index.json")),
                            encoding="utf-8").read())
    decl = idx.get("spaces") or {}
    cells, counts = [], {"VERIFIED": 0, "PARTIAL": 0, "EMPTY": 0, "BROKEN": 0,
                         "NA": 0}
    for sp in SPACES:
        for el in ELEMS:
            cell = ((decl.get(sp) or {}).get(el)) or {}
            st, why, _ = resolve_cell(root, cell)
            counts[st] += 1
            cells.append({"space": sp, "elem": el, "status": st, "why": why,
                          "ref": cell.get("ref", "-"),
                          "note": cell.get("note", "")})
    a = attribution_stats(root)
    # A.Omega 的射程：有算子不算完备，须看存量可归因率
    if a["total"]:
        for c in cells:
            if c["space"] == "A" and c["elem"] == "Omega":
                c["attr"] = "%d/%d 条 D 条目四要素齐全(%.0f%%)" % (
                    a["full"], a["total"], a["rate"])
    errors, warns = [], []
    for c in cells:
        tag = "%s.%s(%s)" % (c["space"], c["elem"], LABEL[c["elem"]])
        if c["status"] == "BROKEN":
            # R163：BROKEN 有两种成因，物理量不同——
            #   装配缺失（载体文件不存在）   → 任何阶段都是缺陷
            #   内容不足（grep 计数 < minimum）→ fresh 态是"还没长出"，不是缺陷
            # 混判的结果：新装插件把"还没有缺陷案例"报成"载体落空"，
            # 而"落空"这个词让读者去修一个不存在的文件。
            if fresh and "不存在" not in c["why"]:
                warns.append("%s 载体内容未长出：%s（fresh 态观察项）"
                             % (tag, c["why"]))
            else:
                errors.append("%s 载体指称落空：%s" % (tag, c["why"]))
        elif c["status"] == "EMPTY":
            warns.append("%s 未声明载体（该要素在插件内无实体，只有散文）" % tag)
    return {"cells": cells, "counts": counts, "attribution": a,
            "errors": errors, "warns": warns}


def main():
    # Windows GBK 控制台输出非 ASCII（¬、└ 等）会 UnicodeEncodeError——
    # JSON/人读两路输出都含非 ASCII，统一切 UTF-8（重配置失败则保持原编码）。
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    root = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") \
        else DEFAULT_ROOT
    r = run(root)
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 1 if r["errors"] else 0
    print("三空间 × 四元组具象化（%d 格）：" % len(r["cells"]))
    for sp in SPACES:
        print("  [%s %s]" % (sp, SPACE_NAME[sp]))
        for c in [x for x in r["cells"] if x["space"] == sp]:
            print("    %-14s %-9s %-46s %s" % (
                LABEL[c["elem"]], c["status"], c["why"][:46], c["note"][:40]))
            if c.get("attr"):
                print("        └ 归因射程：%s" % c["attr"])
    print("\n统计：VERIFIED %d / PARTIAL %d / N/A %d / EMPTY %d / BROKEN %d"
          % (r["counts"]["VERIFIED"], r["counts"]["PARTIAL"], r["counts"]["NA"],
             r["counts"]["EMPTY"], r["counts"]["BROKEN"]))
    a = r["attribution"]
    print("归因四要素合规（A.Omega 射程）：%d/%d 条 D 条目全要素（%.0f%%）"
          % (a["full"], a["total"], a.get("rate", 0)))
    for w in r["warns"]:
        print("  ~ " + w)
    for e in r["errors"]:
        print("  ! " + e)
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
