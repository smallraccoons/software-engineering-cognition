#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""射程自检元判据（R153）：每个**扫描位**必须声明「全集从哪来」与「它在扮演什么角色」。

**为什么必须有这一条**：插件的缺陷母题（R102 教训）是——判据只扫到一部分，
射程外的对象一律"通过"，于是出现"97 个无锚节全绿、却另有 40 处重复"。
根因不是判据写错，而是**判据从不回答"你的 S 是不是全集"**：
一个只检查 12 个必需条目的判据，和一个检查全部条目的判据，
在输出上完全一样（都是 PASS），**语义却差一个量级**。

第一性原理：
  缺陷量 δ = "扫描集合 ⊊ 声称覆盖的集合，且不报"
  判据量 π = (S_scan, role, S_full)
  M1 要求 π 的量纲与 δ 对齐 ⇒ 判据必须同时给出 role（声称什么）与 S_full（全集源）。
  只给 S_scan 的判据**无法**表达这个缺陷 —— 这正是此前 32 条判据的共同盲区。

三档角色（这是本判据的核心区分）：
  universe 覆盖型：S_scan == S_full，漏一个就是缺陷
  required 必含型：S_req ⊆ S_scan，只保证"这些必须在"，**不声称覆盖**
  sample   抽样型：S_scan ⊂ S_full，明确不声称覆盖
把 required/sample 当 universe 用，就是缺陷本体的来源。

四档全集来源：
  derived  全集由机检源自身产生（AST / glob / 目录列举 / JSON 键 / 文档正则）
  declared 全集来自字面量清单 —— 自报，可漂移，**不得承担 universe 角色**
  delegated 全集在外部模块 —— 须给出模块名并可解析
  param    全集由调用方给 —— 要看内部有没有 derived 枚举，有则不算漏洞

判据（机检，四级）：
  R1 role 缺失                         → WARN（未声明，不冒充齐全）
  R2 role=universe ∧ kind=declared      → RISK（覆盖性无法保证：清单可漂移）
  R3 kind=delegated 且模块不可解析       → ERROR（指称落空＝空话当能力）
  R4 kind=param ∧ 内部无 derived 枚举     → WARN（射程无载体，属在场依赖）

自指要求：本判据自身也是一个检查器，它的 universe = AST 里全部 check_*（derived），
role = universe。它若也按上述四级被检查，必须全绿——否则元判据自身未通过射程自检。

用法：python scope_check.py [--emit] [--json]
退出码：0 无 RISK/ERROR；1 有 RISK 或 ERROR。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import paths  # noqa: E402  （引擎资产只在引擎根：SS/R164）
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import ast
import copy
import io
import json
import os
import re
import sys
try:
    from srcset import iter_sources as _iter_sources
except ImportError:  # 以文件方式被加载时（gate importlib）
    import importlib.util as _iu
    import os as _o
    _sp = _iu.spec_from_file_location(
        "srcset", _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "srcset.py"))
    _m = _iu.module_from_spec(_sp)
    _sp.loader.exec_module(_m)
    _iter_sources = _m.iter_sources


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))

SITER = (ast.For, ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
# 能产生"全集"的调用：它们的结果集由外部源定义，不是人手抄的
DERIVE_CALL = re.compile(r"glob|iterdir|listdir|scandir|walk|finditer|findall|split\(|"
                         r"read_text|read_bytes|^open$|\.open$|items\(|values\(|keys\(|"
                         r"ast\.walk|ast\.parse|load\(")
ROLES = ("universe", "required", "sample", "single")
KINDS = ("derived", "declared", "delegated", "param")


def _iters(node):
    if isinstance(node, SITER):
        if hasattr(node, "iter"):
            return [node.iter]
        return [g.iter for g in getattr(node, "generators", [])]
    return []


def _is_literal_container(node, assigns):
    """is this expression a module-level literal list/tuple/set name?"""
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return True
    if isinstance(node, ast.Name) and node.id in assigns:
        return True
    if isinstance(node, ast.Constant) and isinstance(node.value, (list, tuple, set)):
        return True
    return False


def scan_sites(root, dropped=None):
    """抽每个 check_* 的扫描位。一个判据可有多个扫描位，各自独立声明角色。

    R155 射程修正：原实现只读 `cognition_gate.py` 一个文件 —— 而判据的全集
    不止门禁内的函数，还有独立执行器里的 `check_*`（index_audit.py 的三条、
    其它脚本的体检位）。只扫一个文件，等于**射程外一律通过**（R102 老毛病），
    新判据写进 scripts/ 其它文件后 SC 完全看不见它（实测：索引已 40 条，
    SC 仍报 37 条）。现扫 scripts/ 全部 .py，来源写进函数名（file#fn），
    同名不同文件不再互相覆盖。

    R164 修（层级丢失第四例，前两例是 CT 与 specimens.src_hash）：
    `d = ENG` 传的是**引擎根**，而 `iter_sources()` 要的是 `scripts/`。根下没有 .py
    ⇒ 返回空集，于是 SC 长期报「0 条判据 / 0 扫描位」并判**通过**——
    与本插件反复立的「空集不得判通过」直接冲突，只是它自己也犯了。
    同时把 `iter_sources` 给出的**排除理由**（为什么射程为空）保留下来：
    上一版把它命名成 `_snap` 后丢弃，于是"没扫到东西"与"扫了但都合规"在输出上无法区分。
    """
    d = os.path.join(ENG, "scripts")
    files, _snap = _iter_sources(d) if os.path.isdir(d) else ([], [])
    if dropped is not None:
        dropped.extend(_snap)
    # R169：同一批 62 个脚本在本进程内被 `scan_sites` 扫了 4 次（测量位、判定、
    # 自证各调一次），每次重新 parse 全仓 + 逐树 unparse —— profile 实测占门禁
    # 1/3，其中 3/4 是**纯重复**。扫描结果只依赖源文件内容，故按源签名缓存。
    _sig = (d, _src_sig(d, files))
    _hit = _SITES_CACHE.get(d)
    if _hit is not None and _hit[0] == _sig:
        return copy.deepcopy(_hit[1])
    out = {}
    for fn_file in files:
        path = os.path.join(d, fn_file)
        try:
            import astindex as _ai
            tree = _ai.get(path)
        except Exception:
            tree = None
        if tree is None:
            continue
        _MOD_ALIAS[fn_file] = _mod_alias(tree)
        _scan_one(tree, out, fn_file)
    _SITES_CACHE[d] = (_sig, copy.deepcopy(out))
    return out


_SITES_CACHE = {}          # scripts 目录 -> (源签名, sites)


def _src_sig(d, files):
    """源清单签名：(文件名, 字节数, mtime_ns)。

    进程内缓存的生命周期是一次门禁运行（秒级），期间源不被改写；**跨进程或
    持久化**缓存必须另含内容哈希（本插件已立命题「缓存键须含源内容哈希」），
    此处不适用——故不付读全仓的代价，但也不能被当作那个命题的反例。
    """
    sig = []
    for fn in sorted(files):        # 顺序须稳定：listdir 无序，签名一比就永不命中
        try:
            st = os.stat(os.path.join(d, fn))
            sig.append((fn, st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append((fn, -1, -1))
    return tuple(sig)


_MOD_ALIAS = {}


def _mod_alias(tree):
    """模块级 `x = _mod("y")` 别名表（含 `from ... import` 形式不需要——本仓用前者）。"""
    src = ast.unparse(tree).replace("'", '"')
    return {m.group(1): m.group(2)
            for m in re.finditer(r'(\w+)\s*=\s*_mod\(\s*"([\w.]+)"\s*\)', src)}


_UNPARSE_CACHE = {}


def _unparse_cached(node):
    """R49 性能：ast.unparse 是 scope_check 的第一热点（cProfile 实测 4603 次 × 整个
    cognition_gate.py 4.3s / 总 6.2s）。等价化：同一 AST 节点对象 unparse 结果与
    对象同一次解析内不变，按 id + 同一性缓存（与 write_points._PAIRS_CACHE 同纪律）；
    实测命中率极高（同一节点在 _iters/表达式两处被反复 unparse）。"""
    k = id(node)
    hit = _UNPARSE_CACHE.get(k)
    if hit is not None and hit[0] is node:
        return hit[1]
    v = ast.unparse(node)
    _UNPARSE_CACHE[k] = (node, v)
    return v


def _scan_one(tree, out, fn_file):
    """单文件扫描（与拆分前逐字等价，只多了来源前缀）。"""
    import astindex as _ai  # R358：整树节点全集共享，别对同一棵共享树反复 ast.walk
    assigns = {}
    _tcalls = {}   # R49 性能：函数体 → 直接调用名集合（语法事实，整树收集一次）
    _local_fns = {}
    for n in _ai.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            if isinstance(n.value, (ast.List, ast.Tuple, ast.Set)):
                assigns[n.targets[0].id] = True
        if isinstance(n, ast.FunctionDef):
            _local_fns[n.name] = n
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _dir = set()
            for nn in _ai.subtree(n):
                if isinstance(nn, ast.Call) and isinstance(nn.func, ast.Name):
                    _dir.add(nn.func.id)
            _tcalls[n.name] = _dir
    for fn in [n for n in _ai.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name.startswith("check_")]:
        # 局部数据流（轻量）：把「x = finditer/glob/read/items...」的 x 标记为 derived 绑定。
        # 不做它，`heads = list(re.finditer(...)); for h in heads` 会被误判成 other，
        # 于是真实枚举被藏起来 —— 判据射程比实现更宽，正是本判据要防的错。
        derived_names = set()
        for n in _ai.subtree(fn):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                rhs = _unparse_cached(n.value)
                if DERIVE_CALL.search(rhs):
                    derived_names.add(n.targets[0].id)
        sites = []
        for n in _ai.subtree(fn):
            for it in _iters(n):
                expr = _unparse_cached(it).strip()
                if len(expr) > 90:
                    expr = expr[:87] + "..."
                if _is_literal_container(it, assigns):
                    kind = "declared"
                elif DERIVE_CALL.search(expr):
                    kind = "derived"
                elif isinstance(it, ast.Name) and it.id in derived_names:
                    kind = "derived"         # 由机检源赋值的局部变量
                elif isinstance(it, ast.Name) and len(it.id) <= 3:
                    kind = "param"           # 短名多为入参/局部变量
                elif isinstance(it, ast.Call) and re.search(r"range\(", expr):
                    kind = "declared"        # range(1,7) 之类是手写边界
                else:
                    kind = "other"
                sites.append({"expr": expr, "kind": kind, "at": "iter"})
            # 读取位：open/read_text/glob 的目标也是扫描位
            if isinstance(n, ast.Call):
                f = _unparse_cached(n.func)
                if re.search(r"read_text|read_bytes|glob|iterdir|^open$|\.open$", f):
                    a = _unparse_cached(n.args[0]) if n.args else f
                    sites.append({"expr": a[:90], "kind": "derived", "at": "read"})
        # R166：两种**看不见的枚举**——这是 9 条判据长期挂 R4「射程由调用方保证」的真因。
        #
        # (a) 同模块辅助函数一跳：`check_x(root)` 自己没写 glob，但它调 `_collect(root)`，
        #     而 `_collect` 里 os.walk/glob 齐全。SC 只看函数体 ⇒ 误判「无枚举」。
        #     判据射程被低估，等于把真实枚举判成在场依赖（假缺陷）。
        # (b) 动态加载器委托：本仓的跨模块调用是 `_mod("write_points").audit(root)`，
        #     而不是 `import write_points`。原检测只认 import 语句 ⇒ 8 条判据的委托
        #     全部不可见，于是全部落到 param 档。
        # 两者都是**识别机制**的缺口，修机制即可覆盖未来任何穷等价写法，不必逐条声明。
        # R49 性能：原实现**每个 check_ 函数**都 ast.walk 整棵树一次重建 local
        # （69 × 全树 = 2.3s / 单文件；cognition_gate.py 最大项）。同名函数 dict 的
        # 语义（后者覆盖前者）与一次预构建相同——整文件只算一次。
        local = _local_fns

        _ENUM_MEMO = {}
        def _enumerates(node, depth=1):
            # R49 性能：对「函数 × depth」记忆结果（同一文件内函数名唯一；_enumerates 的
            # 结果只取决于该函数体与 depth，与调用者无关）。原实现对每个调用点整棵
            # ast.walk（cognition_gate.py 单文件 2.9M 次 walk / 5.6s 的主因）。
            mk = (node.name, depth)
            if mk in _ENUM_MEMO:
                return _ENUM_MEMO[mk]
            src_ = _unparse_cached(node)
            if DERIVE_CALL.search(src_) or re.search(
                    r"os\.walk|iterdir|glob\(|iter_sources|json\.load|listdir", src_):
                _ENUM_MEMO[mk] = True
                return True
            if depth <= 0:
                _ENUM_MEMO[mk] = False
                return False
            res = False
            # R49 性能：`ast.walk(node)` 只为找「调了哪些 local 函数」——_tcalls 已收齐。
            # 结果与该子集是否 enumerates 等价的遍历顺序一致（只要存在任一即返回 True）。
            for nm in _tcalls.get(node.name, set()):
                if nm in local and nm != node.name and _enumerates(local[nm], depth - 1):
                    res = True
                    break
            _ENUM_MEMO[mk] = res
            return res

        # R49 性能：原实现每个 check_ 函数都 ast.walk 整个函数体来找「对 local 函数的调用」。
        # 语法事实：fn 体里有没有调用 local 里的函数，查 _tcalls[fn.name] 即可（O(1)）。
        # 没有候选就不 walk（cognition_gate.py 的 check_ 绝大多数不调用 local 函数）。
        if _tcalls.get(fn.name, set()) & (set(local) - {fn.name}):
            for n in _ai.subtree(fn):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                    nm = n.func.id
                    if nm in local and nm != fn.name and _enumerates(local[nm]):
                        sites.append({"expr": "helper:" + nm, "kind": "derived", "at": "helper"})

        # 委托位：本函数 import 兄弟模块并调用其函数 → 全集在外模块
        deleg = None
        body_src = _unparse_cached(fn)
        # 别名也是枚举入口：仓里惯用 `_ap = _mod("addr_probe"); _ap.hardcode(root)`。
        # 只认 `_mod("x").fn(` 的直接形式，会把别名形式的委托判成"无委托"——
        # 实测代价：check_cell_gap_queue / check_landing_forms / check_landing_link
        # 三条仍被误报 R4，而它们的枚举明明在 cell_synth.audit / landing_link 里。
        # **识别机制比代码短一层，判据就会把真实枚举判成在场依赖。**
        # 别名可能声明在**模块级**（`_wp = _mod("write_points")` 写在文件头），
        # 只在函数体里找 ⇒ 8 条判据的委托仍然不可见。故两级合并：模块级 + 函数级。
        # ast.unparse 统一输出**单引号**，而正则按双引号写——尺子与载体不一致，
        # 实测导致 8 条判据的委托全部看不见（第三次同族：地址对、尺子不对）。
        # 规范化放在入口一处，正则只有一种形态。
        src_q = body_src.replace("'", '"')
        alias = dict(_MOD_ALIAS.get(fn_file, {}))
        alias.update({m.group(1): m.group(2) for m in re.finditer(
            r'(\w+)\s*=\s*_mod\(\s*"([\w.]+)"\s*\)', src_q)})
        for _m in re.finditer(r'_mod\(\s*"([\w.]+)"\s*\)\s*\.\s*(\w+)\s*\(', src_q):
            sites.append({"expr": "delegate:%s#%s" % (_m.group(1), _m.group(2)),
                          "kind": "delegated", "at": "delegate-dyn"})
            deleg = _m.group(1)
        # 别名可能被**重绑定**（`src = _mod("sources")` 后又 `src = d.get(...)`）。
        # 此时 `src.get(` 与委托无关——按名字匹配就会认错人（实测把 check_self_awareness
        # 判成"委托 sources#get 落空"）。名字不是身份：重绑定即失效。
        rebind = set()
        for _n in _ai.subtree(fn):
            if isinstance(_n, ast.Assign) and len(_n.targets) == 1 and isinstance(_n.targets[0], ast.Name):
                if "_mod(" not in _unparse_cached(_n.value):
                    rebind.add(_n.targets[0].id)
        # from X import f as y 也是委托（不含 `_mod`），须认
        for _n in _ai.subtree(fn):
            if isinstance(_n, ast.ImportFrom) and _n.module:
                for _al in _n.names:
                    _y = _al.asname or _al.name
                    if re.search(r'(?<![\w.])' + re.escape(_y) + r'\s*\(', src_q):
                        sites.append({"expr": "delegate:%s#%s" % (_n.module, _al.name),
                                      "kind": "delegated", "at": "delegate-from"})
                        deleg = deleg or _n.module
        for _a, _modname in alias.items():
            if _a in rebind:
                continue
            for _m in re.finditer(r'(?<![\w.])' + re.escape(_a) + r'\s*\.\s*(\w+)\s*\(', src_q):
                sites.append({"expr": "delegate:%s#%s" % (_modname, _m.group(1)),
                              "kind": "delegated", "at": "delegate-alias"})
                deleg = deleg or _modname
        for n in _ai.subtree(fn):
            mods = []
            if isinstance(n, ast.Import):
                mods = [al.asname or al.name.split(".")[0] for al in n.names]
            elif isinstance(n, ast.ImportFrom):
                # from mod import fn as alias → 真正被调用的是 alias
                mods = [(al.asname or al.name) for al in n.names] or [n.module or ""]
                mods = [m.split(".")[0] for m in mods if m]
            for mod in mods:
                if mod and re.search(r"\b" + re.escape(mod) + r"(\.\w+)?\(", body_src):
                    deleg = mod
        if deleg:
            sites.append({"expr": "delegate:" + deleg, "kind": "delegated", "at": "delegate"})
        # 入参位：函数签名里第 1 个非 self 参数
        args = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        has_inner_derive = any(s["kind"] == "derived" for s in sites)
        if args:
            # param 判据是否内部仍有 derived 枚举：有 ⇒ 全集由传入对象结构决定，不算漏洞
            sites.append({"expr": "param:" + args[0],
                          "kind": "param-inner-derived" if has_inner_derive else "param",
                          "at": "param"})
        # 去重
        seen, uniq = set(), []
        for s in sites:
            k = (s["expr"], s["kind"])
            if k not in seen:
                seen.add(k)
                uniq.append(s)
        key = fn.name if fn_file == "cognition_gate.py" else "%s#%s" % (fn_file, fn.name)
        out[key] = uniq


def load_contract(root):
    p = str(paths.eng("archive", ".criteria-index.json"))
    return json.load(io.open(p, encoding="utf-8"))


def _src_path(root, rel):
    """R492 SS：委托引用先按 root 解析；缺失且归属引擎资产（scope_of=engine）
    时回落 ENG——引擎资产随包分发，用户状态按 root 拼必落空（sim7 实测
    check_scope/check_specimens 委托全集指称落空×2）。state 类引用保持 root：
    用户状态缺就是缺，不得拿引擎同名文件假补（假绿）。"""
    p = os.path.join(str(root), rel)
    if os.path.exists(p):
        return p
    try:
        if paths.scope_of(rel) == "engine":
            ep = str(paths.eng(*str(rel).replace("\\", "/").split("/")))
            if os.path.exists(ep):
                return ep
    except Exception:
        pass
    return p


def _resolve_src(root, ref):
    """src 必须能解析到实体：module:func / file / json ptr / doc#regex。"""
    if not ref:
        return False, "无 src"
    try:
        if ref.startswith("json:"):
            rel, _, ptr = ref[5:].partition("#")
            p = _src_path(root, rel)
            if not os.path.exists(p):
                return False, "JSON 文件不存在 %s" % rel
            v = json.load(io.open(p, encoding="utf-8"))
            for k in [x for x in ptr.split(".") if x]:
                if isinstance(v, list):
                    return True, "列表 %d 项" % len(v)
                if k not in v:
                    return False, "JSON 键不存在 %s" % ptr
                v = v[k]
            return True, "JSON 路径可解析"
        if ref.startswith("module:"):
            rel, _, fname = ref[7:].partition("#")
            p = _src_path(root, "scripts/" + rel + ".py")
            if not os.path.exists(p):
                return False, "模块不存在 %s" % rel
            if fname:
                src = io.open(p, encoding="utf-8").read()
                if not re.search(r"^def\s+%s\s*\(" % re.escape(fname), src, re.M):
                    return False, "函数不存在 %s" % fname
            return True, "模块/函数可解析"
        if ref.startswith("ast:"):
            return True, "AST 自动派生（结构上覆盖）"
        if ref.startswith("doc:"):
            rel, _, pat = ref[4:].partition("#")
            p = _src_path(root, rel)
            if not os.path.exists(p):
                return False, "文档不存在 %s" % rel
            txt = io.open(p, encoding="utf-8", errors="replace").read()
            n = len(re.findall(pat, txt)) if pat else 1
            return (n > 0), ("正则命中 %d 处" % n if n else "正则零命中")
        if ref.startswith("file:"):
            return os.path.exists(_src_path(root, ref[5:])), "文件存在性"
        return False, "未识别的 src 形式：%s" % ref[:30]
    except Exception as e:
        return False, "解析异常 %s" % str(e)[:60]


def measure_kinds(root):
    """实测每条判据的扫描位 kind 集合（**声明字段的真相源**）。"""
    sites = scan_sites(root)
    return {k: sorted({x["kind"] for x in v}) for k, v in sites.items()}


def primary_kind(kinds):
    """从实测 kind 集合取主档（与 basis_of 同序）：delegated > derived > declared > param。"""
    ks = set(kinds or [])
    for k in ("delegated", "derived", "param-inner-derived", "declared", "param"):
        if k in ks:
            return "derived" if k == "param-inner-derived" else k
    return ""


def _delegate_enumerates(root, ref, depth=1):
    """被委托方（module#fn）体内是否真有派生枚举（含一跳同模块辅助函数）。"""
    mod, _, fname = ref.partition("#")
    p = os.path.join(str(ENG), "scripts", (mod.replace(".", "/") + ".py"))
    if not os.path.exists(p):
        return False
    try:
        tree = ast.parse(io.open(p, encoding="utf-8", errors="replace").read())
    except (SyntaxError, OSError):
        return False
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    node = funcs.get(fname)
    if node is None:
        return False

    def _enum(nd, dep):
        src = ast.unparse(nd)
        if DERIVE_CALL.search(src) or re.search(
                r"os\.walk|iterdir|glob\(|iter_sources|json\.load|listdir", src):
            return True
        if dep <= 0:
            return False
        for nn in ast.walk(nd):
            if isinstance(nn, ast.Call):
                nm = getattr(nn.func, "id", None)
                if nm and nm in funcs and nm != nd.name and _enum(funcs[nm], dep - 1):
                    return True
        return False

    return _enum(node, depth)


def auto_role(ss, decl_role=None):
    """role 的默认值由扫描位形态唯一决定，人只在**真正有歧义**处裁决。

    推理（不是约定）：字面量清单再长也只包含人手抄进去的成员，它**无法**比同判据内
    的机检枚举看到更多对象；故当同判据另有 derived 枚举时，该字面量位的语义只能是
    "这些必须在"（required），不可能是覆盖声明。所以这一档无需人裁决。
    只有"某判据的枚举**全部**来自字面量"时，它到底是在声称覆盖还是在查必含，
    代码里不可区分 —— 这一档才须声明。
    """
    kinds = {k for s in ss for k in [s["kind"]]}
    if decl_role:
        return decl_role, "declared"
    if kinds & {"derived", "param-inner-derived"}:
        return "universe", "auto:derived"
    if kinds == {"declared"} or (kinds & {"declared"} and not kinds & {"param", "other"}):
        return None, "needs-declaration"
    if kinds & {"declared"} and kinds & {"param", "other"} and not kinds & {"derived"}:
        return None, "needs-declaration"
    if kinds & {"delegated"}:
        return "universe", "auto:delegated"
    if kinds == {"param"}:
        return None, "needs-declaration"
    if not kinds or kinds <= {"other"}:
        # 无任何枚举：判的是单一对象（结构/常量/单文件），无覆盖语义 —— 不可能是覆盖声明，
        # 也不可能漏报成员（它根本没有成员集合）。此为 single 档，自动裁定。
        return "single", "auto:single"
    if kinds <= {"declared"} or kinds <= {"declared", "other"}:
        return None, "needs-declaration"
    return None, "needs-declaration"


def basis_of(ss):
    """判据的**覆盖依据**是什么。这是本判据的核心量：不是"有没有 S"，而是
    "S 的覆盖面由谁担保"。

    优先级：delegated > derived > declared > param > none
    理由：delegated/derived 的集合由外部源产生，结构上等于源；
    declared 是人手抄的，永远只能是源的子集；param 则连集合都没有。
    """
    kinds = {x["kind"] for x in ss}
    if "delegated" in kinds:
        return "delegated"
    if kinds & {"derived", "param-inner-derived"}:
        return "derived"
    if "declared" in kinds:
        return "declared"
    if kinds == {"param"} or (kinds and kinds <= {"param", "other"}) and not kinds - {"param", "other"}:
        return "param"
    return "none"


def check(root, emit=False):
    dropped = []
    sites = scan_sites(root, dropped)
    idx = load_contract(root)
    decl = idx.get("criteria") or {}
    findings = {"RISK": [], "ERROR": [], "WARN": [], "OK": []}
    rows = []
    # R164：射程为空不得判通过。空射程有两种：目录不存在 / 全被排除为快照，
    # 两种都必须以 ERROR 报出，并附**理由**（否则"没扫到"与"扫了都合规"不可区分）。
    if not sites:
        findings["ERROR"].append({
            "criterion": "check_scope", "rule": "EMPTY-SCOPE", "role": "universe",
            "basis": "ast:check_*",
            "why": "扫描位 0 个：%s" % (reason_note(dropped) if dropped else "scripts 下无 .py"),
        })

    def put(name, role, basis, verdict, why="", rule=""):
        rows.append((name, role, basis, verdict))
        if verdict == "OK":
            findings["OK"].append({"criterion": name, "role": role, "basis": basis})
        else:
            findings[verdict].append({"criterion": name, "rule": rule,
                                      "role": role, "basis": basis, "why": why})

    for name, ss in sorted(sites.items()):
        got = decl.get(name) or {}
        us = got.get("universe") or {}
        role = us.get("role")
        src = us.get("src")
        basis = basis_of(ss)

        # --- role 解析：形态能唯一决定的自动定，其余须声明 ---
        if not role:
            auto = {"delegated": "universe", "derived": "universe",
                    "none": "single"}.get(basis)
            if auto:
                role = auto
            else:
                put(name, "?", basis, "WARN",
                    "枚举全部来自字面量清单/纯入参，role 在代码内不可区分"
                    "（声称覆盖？还是只查必含？）—— 须在 index 声明 universe.role", "R1")
                continue

        if role not in ROLES:
            put(name, role, basis, "WARN", "role 非法：%s" % role, "R1b")
            continue

        # R6 声明不得独立于机检：`universe.kind` 是自报字段，若代码里根本没有那类枚举，
        # 声明就成了一纸空话（"覆盖依据=声明"）。这是"自报当证据"在射程判据上的入口，
        # 与 R164 账本判据（"文档提到 append-only 就算账本"）同源。
        _dkind = (us.get("kind") or "").strip()
        if _dkind:
            _ks = {x["kind"] for x in ss}
            _ok_kinds = {_dkind} | ({"param-inner-derived"} if _dkind == "derived" else set())
            if not (_ks & _ok_kinds):
                put(name, role, basis, "WARN",
                    "声明 universe.kind=%s 与实测不符（实测 %s）——声明不得独立于机检"
                    % (_dkind, ",".join(sorted(_ks)) or "无枚举"), "R6")
                continue

        # --- 判定表（四档 × role）---
        if role == "single":
            put(name, role, basis, "OK")
            continue
        if role == "universe" and basis in ("derived", "delegated"):
            if basis == "delegated":
                # R166：委托不是声明就完事——**被委托方是否真的枚举**必须机检。
                # 只验"模块能 import"是空心判据：模块在、函数在、里面没有任何枚举，
                # 声明照样成立（"指称可解析"不等于"全集被产生"）。
                refs = [x["expr"][len("delegate:"):] for x in ss
                        if x["kind"] == "delegated" and x["expr"].startswith("delegate:")
                        and "#" in x["expr"]]
                # R212 第一性修正：R3b 要回答的是「universe 是否只靠声明」。
                # 若判据体内**同时**有 derived 枚举站点（自己读源产生全集，如
                # check_specimens 读 .specimens.json），则 universe 由自枚举担保，
                # 辅助委托（如 specimens.src_hash 只返回标量哈希）不产生集合是
                # 合法消费，**不是**覆盖落空。旧实现用 basis_of 的 delegated 优先级
                # 把辅助委托顶成主 basis，再拿它判 universe —— 量纲错配：
                # 「委托是否枚举」这个量被拿去回答「全集由谁担保」这个问题。
                # 红线不变：无任何 derived 站点、全集完全依赖委托时，R3b 照报。
                self_enumerates = any(x["kind"] == "derived" for x in ss)
                if refs and not self_enumerates:
                    bad = [r for r in refs if not _delegate_enumerates(root, r)]
                    if bad:
                        put(name, role, basis, "WARN",
                            "委托落空：%s 无派生枚举（模块在、集合不产生）——"
                            "覆盖依据只剩声明" % ", ".join(bad), "R3b")
                        continue
                if src:
                    ok, why = _resolve_src(root, src)
                    if not ok:
                        put(name, role, basis, "ERROR", "委托全集指称落空：%s" % why, "R3")
                        continue
            put(name, role, basis, "OK")
            continue
        if role == "universe" and basis == "declared":
            if src:
                ok, why = _resolve_src(root, src)
                if ok:
                    put(name, role, basis, "OK")
                    continue
                put(name, role, basis, "RISK",
                    "声称覆盖但字面量清单对应的源不可解析：%s" % why, "R2b")
                continue
            put(name, role, basis, "RISK",
                "声称覆盖(universe)，但覆盖依据是人手抄的字面量清单、且无 src 指向机检源 "
                "→ 覆盖性不可证，清单可随数据漂移（这是 R102 型漏报的结构来源）", "R2")
            continue
        if role == "universe" and basis == "none":
            put(name, role, basis, "RISK",
                "声称覆盖，但本判据内**没有任何枚举** → 覆盖声明无对象，属空话", "R2c")
            continue
        if role in ("required", "sample"):
            if basis == "param" and not src:
                # R371（用户批准推荐A）：纯谓词由调用方提供全集，是可声明的 caller-scope 契约，
                # 不是缺陷。必须在 criteria-index.universe 显式声明 scope_contract 才认；未声明仍 WARN。
                _cv = (decl.get(name) or {})
                _uv = _cv.get("universe") or {}
                if _uv.get("scope_contract") == "caller_supplied_universe":
                    put(name, role, basis, "OK")
                    continue
                put(name, role, basis, "WARN",
                    "作用域纯入参且内部无机检枚举 → 射程由调用方保证（在场依赖）", "R4")
                continue
            put(name, role, basis, "OK")
            continue
        if role == "param":
            put(name, role, basis, "WARN",
                "作用域纯入参且内部无机检枚举 → 射程由调用方保证（在场依赖）", "R4")
            continue
        put(name, role, basis, "OK")

    kinds = {}
    for x in [v for v in sites.values() for v in v]:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    # ---- 自指：本判据须过同一套判 ----
    selfcheck = {
        "criterion": "check_scope",
        "universe": {"role": "universe", "kind": "derived", "src": "ast:check_*"},
        "verdict": "OK",
        "why": "本判据的全集 = AST 里全部 check_*，由 ast.walk 产生（derived），"
               "不是人手抄的清单；role=universe，basis=derived ⇒ 按上表判 OK。"
               "若它自己落在 R2（清单自报），元判据即未通过射程自检，须先自修。"}
    res = {"criteria": len(sites), "sites": sum(len(v) for v in sites.values()),
           "basis_dist": {}, "findings": findings, "rows": rows,
           "selfcheck": selfcheck,
           "counts": {k: len(v) for k, v in findings.items()}}
    for (n, role, basis, v) in rows:
        res["basis_dist"][basis] = res["basis_dist"].get(basis, 0) + 1
    if emit:
        # R166：**判据不得自写结论**。
        # 原实现在 `emit` 时把默认 universe 直接写进 criteria-index——于是索引有两个
        # 写 universe 的入口（本函数 + registry.sync_universe），WO 判据如实报「字段重叠」。
        # 更根本的问题是：判据一边判、一边把判据内容改掉，下一轮它判的是自己的产物。
        # 现在 emit 只**输出建议**（谁是 single、谁缺 role），写入一律走
        # `registry.sync_universe`（登记入口），读与写分离到两个可分别复判的位置。
        sug = []
        for name, ss in sites.items():
            if name not in decl or not isinstance(decl[name], dict):
                continue
            us = decl[name].get("universe") or {}
            if not us.get("role"):
                auto = {"delegated": "universe", "derived": "universe",
                        "none": "single"}.get(basis_of(ss))
                if auto:
                    sug.append({"criterion": name, "role_suggest": auto,
                                "why": "代码内可区分，可免人工声明"})
                else:
                    sug.append({"criterion": name, "role_suggest": None,
                                "why": "代码内不可区分，须人工裁定 role"})
        res["emit_suggest"] = sug
    return res


def selftest():
    """R166 自证：证明判据**抓得住**，而不是把射程认宽了。

    本轮的动因就是「WARN 9→0」：如果那是靠放宽识别得到的，就与"用减法达成通过"同罪。
    故用四类负样本反向验，缺一即自证无效：

      N1 纯入参判据（无枚举、无委托）      → 实测 kind 只能是 param
      N2 别名委托 `_wp = _mod("x"); _wp.f(` → 必须识别为 delegated#f
      N3 委托落空（被委托方不枚举）        → `_delegate_enumerates` 必须 False
      N4 声明 kind 与实测不符              → R6 必须报 WARN（不许静默对齐声明）

    第三项是本轮新增的判别力核心：只验"模块能 import"是空心判据。
    """
    import shutil
    import tempfile
    ok = True
    global ENG
    _keep = ENG
    td = tempfile.mkdtemp(prefix="sc_self_")
    try:
        sd = os.path.join(td, "scripts")
        os.makedirs(sd)
        io.open(os.path.join(sd, "sam.py"), "w", encoding="utf-8").write(
            "def audit(root):\n"
            "    return {'n': len(os.listdir(root))}\n"
            "def no_enum(root):\n"
            "    return {'n': 0}\n"
            "def check_param_only(root):\n"
            "    for x in root:\n"
            "        pass\n"
            "def check_alias_deleg(root):\n"
            "    w = _mod('sam')\n"
            "    return w.audit(root)\n"
            "def check_empty_deleg(root):\n"
            "    w = _mod('sam')\n"
            "    return w.no_enum(root)\n"
            "def check_helper_hop(root):\n"
            "    return _walk(root)\n"
            "def _walk(root):\n"
            "    return [n for n in os.listdir(root)]\n")
        ENG = td
        mk = measure_kinds(td)
        # 键形态是 `file#fn`（非 gate 内判据一律带文件前缀）——自证也必须用同形键，
        # 否则"断言落空"看起来与"判据没抓到"一模一样（本轮第二次踩：名字不是身份）。
        K = "sam.py#%s"
        got = {k: set(v) for k, v in mk.items()}
        n1 = (got.get(K % "check_param_only") or set()) <= {"param", "other"} and \
            "param" in (got.get(K % "check_param_only") or set())
        n2 = "delegated" in got.get(K % "check_alias_deleg", set()) and \
            any(x for x in scan_sites(td).get(K % "check_alias_deleg", [])
                if x["expr"] == "delegate:sam#audit")
        n3 = (_delegate_enumerates(td, "sam#no_enum") is False and
              _delegate_enumerates(td, "sam#audit") is True)
        n4 = "derived" in got.get(K % "check_helper_hop", set())
        # N5 声明与实测不符 → R6 必须报（用假索引替换 load_contract）
        _keep_lc = globals()["load_contract"]
        globals()["load_contract"] = lambda root: {"criteria": {
            "sam.py#check_alias_deleg": {"universe": {"kind": "derived", "role": "required"}}}}
        r = check(td)
        n5 = any(f["rule"] == "R6" and f["criterion"] == K % "check_alias_deleg"
                 for f in r["findings"]["WARN"])
        globals()["load_contract"] = _keep_lc
        for tag, v, why in (("N1", n1, "纯入参判据须落 param 档"),
                            ("N2", n2, "别名委托须被识别为 delegated#fn"),
                            ("N3", n3, "委托落空须判 False、真枚举判 True"),
                            ("N4", n4, "同模块辅助函数一跳须算 derived"),
                            ("N5", n5, "声明与实测不符须报 R6")):
            print("  %s %s %s" % ("PASS" if v else "FAIL", tag, why))
            ok = ok and v
    finally:
        ENG = _keep
        shutil.rmtree(td, ignore_errors=True)
    print("自证：%s" % ("PASS（5/5 抓得住）" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--emit", action="store_true")
    ap.add_argument("--sync", action="store_true",
                    help="把 universe.kind 刷成实测值（kind 可测→派生；role 是裁定，不动）")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--rows", action="store_true", help="打印逐条裁定")
    ap.add_argument("--selftest", action="store_true", help="反向自证（判据抓得住吗）")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.sync:
        import registry as _RG
        mk = measure_kinds(a.root)
        decl = (load_contract(a.root).get("criteria") or {})
        n_chg = 0
        for name, kinds in sorted(mk.items()):
            got = decl.get(name) or {}
            us = got.get("universe") or {}
            dkind = (us.get("kind") or "").strip()
            if not dkind:
                continue
            others = {k for k in kinds if k != "other"}
            if dkind in others or not others:
                continue
            pk = primary_kind(kinds)
            if not pk or pk == dkind:
                continue
            newU = {"kind": pk}
            if pk == "delegated":
                newU["delegated_by"] = "scope_check:R166 实测（AST 委托位）"
            elif pk == "derived":
                newU["derived_by"] = "scope_check:R166 实测（AST 派生位）"
            res = _RG.sync_universe(a.root, name, newU, by="measured:scope_check:R166")
            if res.get("changed"):
                n_chg += 1
                print("同步 %-32s kind %s → %s（实测 %s）"
                      % (name, dkind, pk, ",".join(others)))
        print("共刷新 %d 条声明（kind 派生自实测；role 未动）" % n_chg)
    r = check(a.root, emit=a.emit)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        c = r["counts"]
        print("射程自检（SC）：%d 条判据 / %d 个扫描位" % (r["criteria"], r["sites"]))
        print("  覆盖依据分布：%s" % r["basis_dist"])
        print("  裁定：OK %d / RISK %d / ERROR %d / WARN %d"
              % (c["OK"], c["RISK"], c["ERROR"], c["WARN"]))
        if a.rows:
            print("\n  %-32s %-9s %-9s %s" % ("判据", "role", "kind", "裁定"))
            for n, ro, kd, v in r["rows"]:
                print("  %-32s %-9s %-9s %s" % (n, ro, kd, v))
        for k in ("ERROR", "RISK"):
            for f in r["findings"][k]:
                print("  ! [%s] %s：%s" % (f["rule"], f["criterion"], f["why"]))
    return 1 if (r["counts"]["RISK"] or r["counts"]["ERROR"]) else 0


if __name__ == "__main__":
    sys.exit(main())
