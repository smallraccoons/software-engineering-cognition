#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实例泄漏元判据（HC, R154）：判据的射程内是"类"，还是被某个个体占满。

**这一条要回答的问题**：一个判据/机制，什么时候是"机制"，什么时候只是
"针对某个具体东西的补丁"？——这是本插件所有具体问题的共同上游，
也是"项目硬编码"这类缺陷的真正定义。

第一性原理（三条关系，不用词表）：
  机制 M ＝ 对任意实例 x ∈ X 都成立的不变量，且 **M 的实现里不出现任何 x 的标识**。
  一旦出现，M 就在事实上退化为"M(这个 x)"：
    · 不可移植：换宿主/x 就失效（或更坏：不失效但静默降级）
    · 不可证伪：只有被写进去的那些 x 能被判，射程外一律通过（与 R102 同源）

**为什么不用黑名单**：词表永远追不上新形态（用户级的母规则）。故本判据只用三条
**关系**，它们对任何名字都成立：

  H1 宿主绝对路径：字符串字面量所指对象位于**本机制作用域之外**且写死在代码里。
     判定：形如盘符绝对（C:/）、POSIX 绝对（/x）、家目录（~/）、UNC（\\\\srv）。
     关系是"指向作用域外 + 无解析环节"，与名字无关 —— 新项目名不会漏。

  H2 有回退但默认仍绑宿主：出现在 os.environ.get(key, DEFAULT) 的 DEFAULT 位。
     判定分级更轻（WARN）：它已经承认"这是外部事实"，只是默认值绑了一个宿主的实例。
     这两档必须分开 —— 把"有回退"和"没回退"报成同一档，等于用同一句话描述两种缺陷量。

  H3 判据的对象粒度（个体 or 类）：
     从 criteria 的 universe 取 —— role=single（作用对象是单一实体）或
     src 指向单一文件/单一条目 ⇒ 该判据是**实例体检位**，不是机制判据。
     这一条不判红（单点判据有其正当用途：查某个特定载体的存在性），
     但它必须**分开计数**：否则"机制判据 40 条"里混着"查某个文件在不在"的条目，
     数量就成了凑出来的能力 —— 用计数冒充覆盖，是 M7 的变体。

判据（机检）：
  H1 → ERROR（换宿主失效，且失效形态常与"机制缺失"不可区分）
  H2 → WARN
  H3 → 只计数并列出（机制判据 M 条 / 实例体检位 N 条），不红

**本判据的射程（如实声明）**：H1/H2 只覆盖**路径形态**的实例泄漏。
"名字形态"的泄漏（`if project_name == "某某"`）不由本判据抓 —— 它需要"名字是否指向
本插件之外的具体实体"这一判定，而该判定本身要么用词表（被否）要么需读项目数据（耦合）。
形态上它由 H3 间接兜住一半（名字形态的判据通常作用对象是单点）。
如实标注比假装覆盖更接近"不造假达标"。

用法：python harden_probe.py [--json] [--rows]
退出码：0 无 H1；1 有 H1。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import ast
import io
import json
import os
import posixpath
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))

# 作用域外的绝对起点。注意：裸 "/" 是 os.sep，不算路径字面量（否则满屏误报）。
RE_ABS = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\[^\\]|/(?=[^/\s])|~[\\/])")
RE_PATHISH = re.compile(r"[\\/]")
RE_ENV = re.compile(r"environ\.get|getenv|expanduser|expandvars")
# 位置构造：这些调用把字面量当作"路径的起点"。只有落在这些位的字面量
# 才指向一个**具体位置**；用在 in/startswith/replace/re 里的只是目录片段，
# 不指向任何位置（判据量必须对齐缺陷量：缺陷是"写死了宿主位置"，
# 不是"出现了形似路径的字符串"——初跑 9 处里 7 处是片段，就是这个错位）。
ANCHOR_FUNCS = {"Path", "PurePath", "PosixPath", "WindowsPath", "open", "join",
                "abspath", "realpath", "normpath", "expanduser", "expandvars",
                "exists", "isfile", "isdir", "listdir", "scandir", "makedirs"}
# 片段位：比较/包含/正则/字符串替换 —— 字面量在这类位置是"要找的子串"
FRAGMENT_FUNCS = {"compile", "match", "search", "findall", "sub", "subn",
                  "split", "rsplit", "replace", "startswith", "endswith", "join"}


def _parents(tree, _nodes=None):
    """节点 → (父节点, 父内下标/字段名)。"""
    par = {}
    for n in (_nodes if _nodes is not None else ast.walk(tree)):
        for ch in ast.iter_child_nodes(n):
            par[id(ch)] = n
    return par


def _use_site(node, par):
    """判断一个字符串常量被用在"位置起点"还是"路径片段"。

    返回 'anchor' / 'fragment' / 'unknown'。
    这是本判据最关键的一层：同一个字面量，写在 Path("C:/x") 里是把宿主烧进机制；
    写在 rel.startswith("/scripts/") 里只是分割判据的构成词，二者缺陷量不同。
    """
    p = par.get(id(node))
    # 上溯一层括号/容器/方法接收者的简单形态：
    #   BinOp(HOME + "...") 里的片段仍是片段
    #   Attribute("...".join) —— 字面量是**方法接收者**，它是连接符/前缀，不是位置
    depth = 0
    while isinstance(p, (ast.BinOp, ast.IfExp, ast.JoinedStr)) and depth < 3:
        p = par.get(id(p))
        depth += 1
    if isinstance(p, ast.Attribute):
        return "fragment"
    if isinstance(p, ast.Call):
        f = ast.unparse(p.func)
        base = f.rsplit(".", 1)[-1]
        # **默认严格**：只要字面量是"某个未知调用"的参数，就按位置起点处理。
        # 原实现用 ANCHOR_FUNCS 白名单（哪些调用算构造位置），那是**用词表描述调用语义**——
        # 与 HC 自己反对的"词表追不上新形态"同一个错：`io.open`/`PathLike`/自定义封装的
        # 绝对路径会被白名单漏掉。改成黑名单（明确的片段位才排除），射程从"认识的函数"
        # 扩到"除字符串操作外的全部调用"。
        # join 是唯一需要按参数位区分形态的：`os.path.join(a, b)` 首参是起点、其余是分量；
        # 而 `"x".join(...)` 的接收者（Attribute）已在上面判为片段。
        if base == "join" and p.args and id(p.args[0]) != id(node):
            return "fragment"
        if base in FRAGMENT_FUNCS or f.startswith("re."):
            return "fragment"
        return "anchor"
    if isinstance(p, (ast.Compare, ast.In, ast.NotIn)):
        return "fragment"
    if isinstance(p, ast.Subscript):
        return "fragment"
    if isinstance(p, (ast.Assign, ast.AnnAssign)):
        # 赋值给模块级常量：可能后续被 Path() 使用，无法在此裁定 —— 记 unknown 并交给 H1b
        return "unknown"
    if isinstance(p, (ast.Dict, ast.List, ast.Tuple, ast.Set)):
        # 常量集合（GOV_PATH_TOKENS 之类）通常是片段匹配表
        return "fragment"
    return "unknown"


def _docstring_nodes(tree, _nodes=None):
    """mark all Expr(Constant(str)) —— 文档串不是代码，出现在这里的是说明而非依赖。"""
    ids = set()
    for n in (_nodes if _nodes is not None else ast.walk(tree)):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) \
                and isinstance(n.value.value, str):
            ids.add(id(n.value))
    return ids


def _enclosing(fn_stack, node):
    """最内层函数名（用于报位置）。"""
    return fn_stack[-1] if fn_stack else "<module>"


def scan_file(path, root):
    """抽一个文件里的实例泄漏位。

    R312 P0 修复：relpath 基准必须是 ENG（被扫描脚本所在的引擎根），不是状态
    根 root。scan_scripts 扫的是 ENG/scripts 下的引擎资产（R161 引擎资产相对
    引擎根解析），当 ENG 与 STATE 跨盘（WorkBuddy 镜像在 C:、状态根在 D:）时，
    若仍以 root 为基准，os.path.relpath 抛 ValueError → 体检位被 try/except
    降级为 WARN（"未判不等于无泄漏"）。这是 M6 fail-closed 与 R245/R251
    「判据读错载体、ENG≠STATE 双源」母题的又一个 straggler。ENG==STATE
    （源仓本地跑）时二者相等，本修复零回归。
    """
    src = io.open(path, encoding="utf-8", errors="replace").read()
    # R278：进程级 AST 共享索引（六消费者各 parse 100 文件=674 次/门禁 → 共享后~130）
    try:
        import astindex as _ai
        tree = _ai.get(path, errors="replace")
    except Exception:
        tree = None
    if tree is None:
        return [], []
    # R50 性能（同类 O(n²) 非实例修复）：原来 scan_file 对同一棵树调了 8 遍
    # ast.walk(tree)（docs/par/owner/env/mod_consts/anchored/主循环…），
    # cProfile 200 万次 ast.walk / 10.2s。第一性：同一棵树的节点列表只算一次，
    # 各段共享。等价：节点集合与顺序不变（walk 顺序一致）。
    # R358：整树节点全集走 astindex.walk 共享 tuple（同一棵树被 scope_check 等
    # 消费者反复 ast.walk 是跨判据重复做功；顺序与 ast.walk 一致，只读）。
    nodes_all = _ai.walk(tree)
    docs = _docstring_nodes(tree, nodes_all)
    par = _parents(tree, nodes_all)
    # 位置索引：节点 id → 所处函数名
    owner = {}
    for fn in [n for n in nodes_all if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for sub in _ai.subtree(fn):
            owner.setdefault(id(sub), fn.name)
    # 环境回退位：os.environ.get(k, DEFAULT) / getenv(k, DEFAULT) 的第 2 个参数
    env_defaults = set()
    for n in nodes_all:
        if isinstance(n, ast.Call):
            f = ast.unparse(n.func)
            if RE_ENV.search(f) and len(n.args) >= 2:
                env_defaults.add(id(n.args[1]))
    # 模块级常量 → 是否被当作 Path 起点使用（补 unknown 档）
    mod_consts, anchored_names = {}, set()
    for n in nodes_all:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            mod_consts[n.targets[0].id] = n
        if isinstance(n, ast.Call):
            base = ast.unparse(n.func).rsplit(".", 1)[-1]
            if base in ANCHOR_FUNCS:
                for a in list(n.args) + [k.value for k in n.keywords]:
                    if isinstance(a, ast.Name):
                        anchored_names.add(a.id)
    const_anchored = {id(n.value) for k, n in mod_consts.items() if k in anchored_names}
    out, undecided = [], []
    for n in nodes_all:
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
            continue
        if id(n) in docs or len(n.value) > 300:
            continue
        s = n.value
        if not RE_PATHISH.search(s):
            continue
        is_abs = bool(RE_ABS.search(s))
        escaped = False
        if not is_abs and ".." in s:
            norm = posixpath.normpath(s.replace("\\", "/"))
            escaped = norm.startswith("../") or norm == ".."
        if not (is_abs or escaped):
            continue
        use = _use_site(n, par)
        if id(n) in const_anchored:
            use = "anchor"
        if use == "fragment":
            continue                      # 片段：不指向位置，不是本判据的缺陷量
        if use == "unknown":
            undecided.append({"file": os.path.relpath(path, ENG).replace("\\", "/"),
                              "line": n.lineno, "text": s[:70]})
            continue
        in_env = id(n) in env_defaults
        out.append({
            "file": os.path.relpath(path, ENG).replace("\\", "/"),
            "line": n.lineno,
            "fn": owner.get(id(n), "<module>"),
            "kind": "abs" if is_abs else "escape",
            "level": "WARN" if in_env else "ERROR",
            "rule": "H2" if in_env else "H1",
            "text": s[:80],
        })
    return out, undecided


def scan_scripts(root):
    # R162：射程修复。此前 `d = ENG`（引擎**顶层**）而脚本全在 ENG/scripts/，
    # 实测 `os.listdir(ENG)` 里 0 个 .py ⇒ 扫描 0 文件 ⇒ H1/H2 恒为 0 ⇒
    # 判据每天报「通过」，而它什么也没扫。负例样本 SP-HC-ABS 把宿主绝对路径
    # 写进 scripts/zz_host_coupling.py，判据抓不到——**回归集一跑就暴露**。
    # 这正是「空集被判通过」：与本轮在 target 模式里刚立的律同一条，
    # 判据自己先违反了一次（射程为空 ≠ 无缺陷）。
    d = os.path.join(ENG, "scripts")
    if not os.path.isdir(d):
        return [], []
    hits, und = [], []
    for n in sorted(os.listdir(d)):
        if n.endswith(".py") and not re.search(r"\.bak|_bak_|\.tmp", n):
            h, u = scan_file(os.path.join(d, n), root)
            hits.extend(h)
            und.extend(u)
    return hits, und


def classify_scope(root):
    """H3：判据对象粒度 —— 机制判据 vs 实例体检位。

    判定只用 criteria 已声明的两件事：
      role=single          → 作用对象是单一实体，无成员集合，不可能是"类"的覆盖
      universe.kind=file   → 全集是一个具体文件
    两条任一成立即记为实例体检位。这不判红：查"某载体是否存在"是正当的，
    但把它混进"机制判据"的数量里，就是用计数冒充覆盖。
    """
    p = str(paths.eng("archive", ".criteria-index.json"))
    if not os.path.exists(p):
        return {"mech": [], "inst": [], "why": "无 criteria-index"}
    idx = json.loads(io.open(p, encoding="utf-8").read())
    mech, inst = [], []
    for k, v in (idx.get("criteria") or {}).items():
        us = (v or {}).get("universe") or {}
        role, kind = us.get("role"), us.get("kind")
        if role == "single" or kind == "file":
            inst.append({"criterion": k, "role": role, "kind": kind,
                         "src": us.get("src", "")})
        else:
            mech.append({"criterion": k, "role": role, "kind": kind})
    return {"mech": mech, "inst": inst}


def check(root):
    hits, und = scan_scripts(root)
    sc = classify_scope(root)
    h1 = [h for h in hits if h["rule"] == "H1"]
    h2 = [h for h in hits if h["rule"] == "H2"]
    return {
        "H1": h1, "H2": h2, "undecided": und,
        "counts": {"H1": len(h1), "H2": len(h2), "undecided": len(und),
                   "mech": len(sc.get("mech") or []),
                   "inst": len(sc.get("inst") or [])},
        "instances": sc.get("inst") or [],
        "scanned_files": len([n for n in os.listdir(os.path.join(ENG, "scripts"))
                              if n.endswith(".py")
                              and not re.search(r"\.bak|_bak_|\.tmp", n)])
        if os.path.isdir(os.path.join(ENG, "scripts")) else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--rows", action="store_true")
    a = ap.parse_args()
    r = check(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("实例泄漏自检（HC）：扫 %d 个脚本" % r["scanned_files"])
        print("  H1 宿主绝对路径 %d 处 / H2 环境回退默认绑宿主 %d 处"
              % (r["counts"]["H1"], r["counts"]["H2"]))
        for h in r["H1"] + r["H2"]:
            print("  %s [%s] %s:%d (%s) %s" % (
                "!" if h["level"] == "ERROR" else "~", h["rule"],
                h["file"], h["line"], h["fn"], h["text"]))
        print("  粒度：机制判据 %d 条 / 实例体检位 %d 条（分开计数，不互相冒充）"
              % (r["counts"]["mech"], r["counts"]["inst"]))
        if r["undecided"]:
            print("  用途未判定 %d 处（不静默：位置用途在代码内不可区分，须逐条定性）"
                  % r["counts"]["undecided"])
            for u in r["undecided"]:
                print("    ? %s:%d %s" % (u["file"], u["line"], u["text"]))
        if a.rows:
            for x in r["instances"]:
                print("    · 实例位 %-34s role=%s kind=%s src=%s"
                      % (x["criterion"], x["role"], x["kind"], x["src"]))
    return 1 if r["counts"]["H1"] else 0


if __name__ == "__main__":
    sys.exit(main())
