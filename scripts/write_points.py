#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""义务点覆盖度：每个结构化真相源须满足「写入器 + 必填字段 + 门禁读」三件套。

缺陷（R156–R158 连续三轮，第五次复现）
--------------------------------------
「载体已建、触发边未接」被反复当成**单项**修：给造前查接一个触发点、给落位接
一个链接表、给减法接一个审计器。但每一次修的都是同一形状：**某个真相源有了
载体，却没有任何动作被强制经过它**。于是每一项都要单独想起、单独接线，且下
一项出现时原样复现——因为缺的从来不是某一根线，而是「线必须存在」的判据。

第一性判断：义务只能挂在**写入**上，而写入必须有**唯一入口**
--------------------------------------------------------
读可以被跳过（不读照样跑），写不可能被跳过（不写就没有那条记录）。所以义务
的合法挂载点只有一个：**真相源的写入动作**。而只在写入动作上挂义务还不够——
如果记录可以手工编辑 json 落地，写入点就被绕过了。故一个真相源要「受管」，
三件必须同时成立：

  ① 唯一写入器（writer）  —— 绕不过去：手改 json 无入口可走
  ② 必填字段声明（schema）—— 进了入口也填不全：缺字段即拒写
  ③ 门禁读取（reader/gate）—— 填了没人查：等于记账不核账

三者缺一即该源处于「自我申报」状态：内容对不对没人知道。这正是本轮六问的
共同形状——命名、格缺裁定、落位、出处、单例处置**全都是人对机器产出的裁定**，
而裁定结果写进了没有入口、没有字段约束、没有门禁读的 json 里。

判据量：受管源占比 = 三件套齐全的源 / 全部结构化真相源
------------------------------------------------------
不按「修了几项」计量（那是实例计数），按覆盖度计量（这是机制量）。新增一个
真相源即自动进入分母；三件套不全即自动跌出分子。分母不靠人维护。

机器不做什么
------------
- 不猜源的 role。派生态（生成器可重建）与真相源（人可写）的门禁要求不同，
  须源自己声明 `role`；未声明即按真相源要求，宁可报严。
- 不自动生成写入器。写入器是设计，不是文本替换。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import ast
import json
import re
import weakref
from pathlib import Path

# 结构化真相源的候选射程：只收「点开头的隐藏 json/jsonl」——
# 它们是人可编辑的键值真相源形态；.md/.py 不在射程（另有判据）。
SRC_DIRS = ("archive", "scripts")
SRC_PAT = re.compile(r"^\.[\w\-.]+\.jsonl?$")
# 写入/读取的调用形态（只认这两种，避免把注释里的文件名当读写）
# R168：算子表**按语义归类，不按实例集**。原表只有 write_text/write_bytes/json.dump
# 这类"库函数名"，漏了最基础的句柄写入 `fh.write(...)`（layer_ops 正是此形态：
# os.open → fdopen as fh → fh.write）。补 "write"/"writelines" 不会放开精确性：
# 每个调用点仍要过 `hit`（接收者或实参必须可追到该路径的别名闭包），
# `sys.stdout.write` 之类不追到路径即不计。
W_WRITE = ("write_text", "write_bytes", "json.dump", "dump", "writelines",
           "write")
R_READ = ("read_text", "read_bytes", "json.load", "loads", "load")
# 角色决定要求：同一个信号（无写入器）在不同角色下含义相反——
#   authoritative 无写入器 = 只能手改，义务无处可挂（缺陷）
#   config        有写入器 = 配置被程序改写，不可复现（缺陷）；无写入器是**正确**
#   derived/state 无写入器 = 无法重建（缺陷）
#   ledger        必须只有 append 一个入口（多写入口 = 账本可被任意覆盖）
# 不分角色一律要求"有写入器"，会把正确的配置设计判成缺陷——测的是载体布局，
# 不是"义务有没有挂载点"这个物理量（H-0177 第五次复现）。
ROLE_OK = {"authoritative", "config", "derived", "state", "ledger", "manual", "retired"}
# 派生态可不带 schema（生成器自己保证形状），但仍须有唯一 writer
ROLE_SCHEMA_FREE = {"derived", "state"}   # 派生态由生成器保证形状


# 备份/快照**不是真相源**（R166）。判据此前把它们一起收进分母，于是产出 3~4 条
# 永久"无角色/无写入器"——那不是欠账，是射程错位：备份的定义是"某个时刻的副本"，
# 它没有写入器（复制产生）、不该被门禁读。与 `_scan` 排除 `_bak_` 脚本同理，
# 只是当年只治了脚本侧、没治数据侧（同一规则的两处载体，只改一处＝没改）。
_BACKUP_PAT = re.compile(r"\.bak|_bak_|\.bak-|\.tmp|~$|\.rollback")


def discover(root):
    root = Path(root)
    out = []
    for d in SRC_DIRS:
        for p in sorted((root / d).glob(".*")):
            if not p.is_file() or not SRC_PAT.match(p.name):
                continue
            if _BACKUP_PAT.search(p.name):
                continue
            out.append(p.relative_to(root).as_posix())
    return out


def _const_map(tree):
    """模块级路径常量：NAME = "archive/.x.json"（含 f-string 前缀拼接）。

    载体不变性（H-0177）：同一个物理量「这个源被写」有多种合法载体——
      A. 调用实参直接写字面量  `p.write_text(...)` 前面 `Path("archive/.x.json")`
      B. 模块级常量中转      `QUEUE_REL = "archive/.x.json"`；`(root/QUEUE_REL).write_text`
      C. 跨模块中转          `import xdomain; xdomain.SPEC_REL`
    只认 A 会把 B 判成「无写入器」，进而把「代码用常量」报成「人靠手改」——
    测载体布局而非测物理量。故 B 必须识别；C 无法静态解析，单列为 relayed 缺口。
    """
    m = {}
    pairs = []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if names:
            pairs.append((names, node.value))
    # R167：常量之间可互相引用（`BD = BASE + ".json"`），故迭代到不动点；
    # 同时把 `os.path.join(...)` 这类拼装形态折进来（见 _fold_str）。
    for _ in range(3):
        grew = False
        for names, val in pairs:
            s = None
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                s = val.value
            elif isinstance(val, ast.JoinedStr):
                try:
                    s = "".join(v.value for v in val.values
                                if isinstance(v, ast.Constant) and isinstance(v.value, str))
                except TypeError:
                    s = None
            if s is None:
                s = _fold_str(val, m)
            if s is None:
                continue
            for n in names:
                if n not in m:
                    m[n] = s
                    grew = True
        if not grew:
            break
    # R168：**路径 provider**——`def _ops_path(root): return Path(root) / OPS_REL`。
    # 这是同一物理量的又一种载体：路径不出现在写入调用的实参里，而是由函数返回，
    # 调用点写成 `p = _ops_path(root)` 再把 p 交给 open。只认"实参里有路径"
    # 会把 layer_ops 判成"无写入器"。把**返回路径的函数名**登记成常量（名字即路径），
    # 由 `_refs_path_node` 对 Call 认这一族。（载体形态多于尺子，第六次复现。）
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        rets = [x for x in ast.walk(node) if isinstance(x, ast.Return) and x.value is not None]
        if len(rets) != 1:
            continue
        v = _fold_str(rets[0].value, m)
        if v is None:
            v = _provider_via_const(rets[0].value, m)
        if v is not None:
            m.setdefault(node.name, v)
    return m


def _provider_via_const(node, m):
    """provider **经已知常量转发**：`def receipt_path(at): return _abs(RECEIPT_REL, at)`。

    R239 第七次复现「载体形态多于尺子」。上面那轮 provider 识别只折
    `_fold_str`（纯常量拼接），折不出**把已知路径常量交给另一个通用函数**的返回式：
    `receipt_path` 返回 `_abs(RECEIPT_REL, at)`，`_abs` 自身有多个 return（自证分支）
    因此也不是 provider。于是 `verdict.py#write` 明明写了收据，判据仍报
    「archive/.gate-verdict.json 无写入器」——判的是载体布局，不是「这个源有没有写入口」。

    判据量：返回式**整体**是一个函数调用，且它的某个实参是已知路径常量。
    只认这一种形态（不认嵌在更大表达式里的调用），因为目标只是"这个函数返回的是
    那条路径"，不是为了把任何沾边的调用都算成路径——假阳性会掩盖真缺陷。
    """
    if not isinstance(node, ast.Call):
        return None
    vals = set()
    for a in list(node.args) + [k.value for k in node.keywords]:
        if isinstance(a, ast.Name) and a.id in m:
            vals.add(m[a.id])
    if len(vals) == 1:
        return vals.pop()
    return None


def _fold_str(node, m, depth=3):
    """把只由字符串常量/已知常量拼成的表达式折成字符串（R167）。

    动因：`REG = os.path.join("archive", ".specimens.json")` 是**同一个物理量**
    「这个源被写」的另一种合法载体，而原实现只折 `ast.Constant` 与 f-string。
    于是 `specimens.py#register` 明明写了 `.specimens.json`，判据仍报"无写入器（只能手改）"
    ——载体形态多于尺子，是"识别机制比代码短一层"的第 N 次复现（前有：只认字面量、
    只认 `/` 不认别名、只认 import 不认 `_mod` 委托、alias 缓存缺 path_name 维度）。
    折 `os.path.join(a, b, …)` 与 `a + b` 两种拼接形态，够覆盖路径常量的写法；
    折不出来的（跨模块属性、运行时拼接）仍由 relayed 缺口单列，不假装看见。
    """
    if depth <= 0:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return m.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
        a = _fold_str(node.left, m, depth - 1)
        b = _fold_str(node.right, m, depth - 1)
        if isinstance(node.op, ast.Div):
            # `Path("archive") / ".layer-ops.jsonl"`：左侧常是 `Path(root)`/`__file__`
            # 这类不可解析的前缀，但**尾部**才是身份——只要右半折得出，就以它为路径。
            # 只认 `+` 不认 `/`，会把 `OPS_REL = Path("archive") / ".x.jsonl"` 判成
            # "常量不存在 ⇒ 无写入器"（第五次"载体形态多于尺子"）。
            if b is None:
                return None
            return (a.rstrip("/") + "/" + b.lstrip("/")) if a else b
        return None if a is None or b is None else a + b
    if isinstance(node, ast.Call):
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        # R216：str() 是恒等字符串包装，不改变路径身份。`path_of()` 常写成
        # `return str(_pp.eng("archive", ".x.json"))`——与 Path()/eng() 同族，
        # 只认后者不认 str() 会把 .method-index/.method-baseline 的真 provider
        # 判成"无写入器+无门禁读"（载体形态多于尺子的又一次复现）。
        # 约束：仅单参数、无关键字的参数位置，不把 `str(x, encoding=…)` 之类
        # 非恒等用法当路径；折不出内部仍返回 None，不假装看见。
        if fname == "str" and len(node.args) == 1 and not node.keywords:
            return _fold_str(node.args[0], m, depth - 1)
        if fname in ("Path", "PurePath") and len(node.args) == 1:
            return _fold_str(node.args[0], m, depth - 1)
        if fname == "join":          # os.path.join(...)
            parts = [_fold_str(a, m, depth - 1) for a in node.args]
            if parts and all(p is not None for p in parts):
                return "/".join(parts).replace("//", "/")
        # R213：`paths.eng("archive", ".x.json")` / `_P.eng(...)` 是引擎根的
        # 路径构造器——与 os.path.join 同族，只是挂在属性上。不认它，
        # `spec_path(): return _P.eng(SPEC_REL)` 就折不出路径，12 个有真实
        # 消费者的源被误报"填了没人核"（载体形态多于尺子，第 N 次复现）。
        # 只认纯字符串/常量实参；含运行时变量仍折不出，不假装看见。
        if fname in ("eng", "engine_rel") and node.args:
            parts = [_fold_str(a, m, depth - 1) for a in node.args]
            if parts and all(p is not None for p in parts):
                return "/".join(str(p).replace("\\", "/").strip("/")
                                for p in parts).replace("//", "/")
    return None


def _generic_writers(tree):
    """识别「通用写/读函数」：写调用存在，且路径来自**形参**。

    载体 D（函数形参中转）：`_dump(p, obj)` 写入的是形参 p，调用点
    `_dump(root/LM_REL, obj)` 才给出真实路径。只看被调函数体，这个源
    永远「无写入器」；只看调用点，看不出它落盘。
    故须二层：先识别通用函数并记住路径在第几个形参，再在模块内找调用点。
    """
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [a.arg for a in node.args.args] + [a.arg for a in node.args.kwonlyargs]
        if not params:
            continue
        idxs = set()
        w = r = False
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Call):
                continue
            fn = sub.func
            nm = getattr(fn, "attr", None) or getattr(fn, "id", None) or ""
            if nm not in W_WRITE and nm not in R_READ and nm != "open":
                continue
            # 路径出现在哪个形参上（实参 / 接收者 / 嵌套调用的实参）
            slots = []
            if isinstance(fn, ast.Attribute):
                slots.append(fn.value)
            slots += list(sub.args)
            for a in slots:
                for x in ast.walk(a):
                    if isinstance(x, ast.Name) and x.id in params:
                        idxs.add((x.id, params.index(x.id)))
            isg = nm in W_WRITE or (nm == "open" and any(
                isinstance(a, ast.Constant) and isinstance(a.value, str)
                and ("w" in a.value or "a" in a.value)
                for a in sub.args[1:2]))
            isr = nm in R_READ or (nm == "open" and not isg)
            if isg:
                w = True
            elif isr:
                r = True
        if idxs and (w or r):
            out.append({"func": node.name, "params": params,
                        "slots": sorted({i for _, i in idxs}),
                        "mode": "write" if w else "read"})
    return out


def _is_data_binding(val):
    """值来自**读取算子**的结果 ⇒ 是数据，不是路径（R168）。

    反例（本轮实测）：bootstrap.init 里
        tmpl = paths.eng("archive", ".state-template.json")
        base = json.loads(tmpl.read_text(...))      # 读出来的**内容**
        st_p = root / "state.json"
        st_p.write_text(json.dumps(base))           # 写的是 state.json
    别名闭包把 base 也当路径载体，于是"写 state.json"被判成"写 .state-template.json"
    ——**把'读过它'当成'写过它'**，与 R164「提及冒充承载」同族，这次栽在数据流上。
    故：只有路径表达式能进别名闭包，读取算子产出的绑定不进。

    R49 性能：别名闭包每 (函数 × 源) 轮询 8 轮 × 全部赋值对，每对调一次本函数走
    整棵值子树（cProfile 实测 9.9s）。值子树「是否含读取算子调用」与 (函数×源)
    无关，下沉为每值节点一次缓存（id + 对象同一性复核；与 _PAIRS_CACHE 同纪律）。
    """
    k = id(val)
    hit = _IDB_CACHE.get(k)
    if hit is not None and hit[0] is val:
        return hit[1]
    res = False
    for x in ast.walk(val):
        if isinstance(x, ast.Call):
            nm = getattr(x.func, "attr", None) or getattr(x.func, "id", "") or ""
            if nm in R_READ:
                res = True
                break
    _IDB_CACHE[k] = (val, res)
    return res


_PAIRS_CACHE = {}          # id(fnode) -> (weakref(fnode), pairs)；跨文件清空
_IDB_CACHE = {}            # R49: id(val) -> (val, 是否数据绑定)；与 (函数×源) 无关，可跨源复用


def _assign_pairs(fnode):
    """函数体内的「赋值对」([targets], value_node)——别名闭包的原料。

    **与 path_name 无关**，故每函数只收集一次。此前 `_aliases` 被每个源各调一次
    （23 源 × ~125 函数 ≈ 2886 次），每次 `ast.walk(fnode)` 走一遍全函数体，实测
    占单次门禁 15.8 s / 74 s（42%，2026-12-08 cProfile 实测）。

    R167 修「缓存键缺维度」时把整个 `_aliases` 按 (函数, 源) 重算：正确性对了，
    **粒度错了**——随源变化的只有 `const_names` 一个集合，不是整个函数体。
    缓存粒度须取「随维度变化的最小单元」；取整体是为了正确性付全部重算的代价，
    而这份代价没有任何判据看守，下一轮判据增量叠上去，时延就回到修复前。
    """
    hit = _PAIRS_CACHE.get(id(fnode))
    if hit is not None and hit[0]() is fnode:      # id 复用须以对象同一性复核
        return hit[1]
    pairs = []
    for node in ast.walk(fnode):
        if isinstance(node, ast.Assign):
            tg = [x for x in node.targets if isinstance(x, ast.Name)]
            if tg and node.value is not None:
                pairs.append((tg, node.value))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.value is not None:
            pairs.append(([node.target], node.value))
        # R168：**绑定不止赋值**。`with os.fdopen(fd, "a") as fh:` 的 fh 是路径句柄，
        # 写入落在 `fh.write(...)` 上；`for x in ...`、`(p := ...)` 同理。
        # 只收 Assign/AnnAssign ⇒ 句柄不在别名闭包 ⇒ 写入器判成"无写入器"：
        # 载体形态多于尺子（同一母题），只是这次差在**语法节点种类**上。
        elif isinstance(node, ast.With):
            for it in node.items:
                if isinstance(it.optional_vars, ast.Name) and it.context_expr is not None:
                    pairs.append(([it.optional_vars], it.context_expr))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            if isinstance(node.target, ast.Name):
                pairs.append(([node.target], node.iter))
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            pairs.append(([node.target], node.value))
    _PAIRS_CACHE[id(fnode)] = (weakref.ref(fnode), pairs)
    return pairs


def _aliases(fnode, path_name, const_names):
    """函数内的路径别名闭包：p = root/QUEUE_REL; q = p / "x"。

    载体（同一物理量的合法写法）至少有五种，全都要认：
      字面量 / 模块常量 / 局部别名 / 通用写函数的形参 / 跨模块 relay。
    只认前两种，就会把"代码里用常量+局部变量"判成"无写入器、靠人忆"
    （H-0177 载体不变性在扫描器自身上的第 5 次复现）。

    R166/R169：赋值对的**收集**（与源无关，见 `_assign_pairs`）与闭包**迭代**
    （只依赖名字集合）分离，不再每次重走函数体。
    """
    pairs = _assign_pairs(fnode)
    alias = set(const_names)
    # R49 性能：别名闭包原样是 8 轮 × 全部 pairs。第一性观察：一轮里只有「值子树
    # 可能指向该路径」的 pairs 才会让 alias 增长；其余 pairs 每轮白走（含
    # _is_data_binding + _refs_path_node 两次遍历）。且 **alias 只增不减**——
    # 一旦某 pair 命中过，后续轮无需再判它（命中收益已兑现）。
    # 等价改写：维护「剩余候选 pairs」，命中即整体移除；未命中者需保留（alias
    # 会在下一轮变大后再尝试）。路径名与 const 名的首轮可判性不变。
    rem = list(pairs)
    for _ in range(8):
        grew = False
        nxt = []
        for tgts, val in rem:
            if _is_data_binding(val):
                continue
            if _refs_path_node(val, path_name, alias):
                for t in tgts:
                    if t.id not in alias:
                        alias.add(t.id)
                        grew = True
            else:
                nxt.append((tgts, val))
        rem = nxt
        if not grew or not rem:
            break
    return alias


def _fingerprint(nodes):
    """一次遍历收集多节点的文本指纹：(texts, names)。

    R162 结构性修复的支点。原实现是「每个源各自遍历一遍整棵树」：
    20 文件 × 19 源 = 380 次 `ast.walk`，外加 alias 闭包「每源 × 每函数 × 4 轮」
    再各遍历一次函数体，以及 `ast.dump` 的字符串构造。实测 `_scan` 46.8 s，
    占门禁 53 s 的 92%——**判据慢到跑不动 = 判据不可用**，后果是回归集
    `specimens.py --run` 连单个样本都超 180 s，等于 L3 收敛层没有载体。

    指纹与源无关，故可算一次、19 个源复用。等价性靠回归基线机检（改前
    `audit()` 的 JSON 已留存，改后须逐字相同），不靠推理声称。
    """
    texts, names = [], []
    for node in nodes:
        for x in ast.walk(node):
            if isinstance(x, ast.Constant) and isinstance(x.value, str):
                texts.append(x.value)
            elif isinstance(x, ast.Attribute):
                texts.append(x.attr)
            elif isinstance(x, ast.Name):
                texts.append(x.id)
                names.append(x.id)
            elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                texts.append(x.name)
            elif isinstance(x, ast.arg):
                texts.append(x.arg)
    return texts, names


def _collect_funcs(tree):
    """一次遍历取出全部函数：([(func_node, assign_edges, calls)], {fname: [(owner, call)]})。

    calls: [(mode, texts, names)]，mode ∈ {'write','read'}；非读写调用不入列。
    与源无关，故整棵树只走一遍（原实现为每源各走一遍）。
    第二项是按被调函数名建的索引，供 `_calls_of` 不必「每个 fname 重走全树」。
    """
    out, call_index = [], {}
    # R277 架构级：原实现 `for ch in ast.walk(tree): for sub in ast.walk(ch)` 是
    # O(#函数 × 子树) 的二次遍历（实测每文件 12 函数 × 全树 ≈ 每树走两遍；全仓 96 嵌套）。
    # 改「单次 DFS + 归属最近函数」：每个节点只归属其**最近** function 祖先；
    # 需要「整棵函数子树（含嵌套后代）」时把 descendants 并按序合并。
    # 等价性：calls 顺序只影响 any()（布尔 w/r），顺序不敏感；edges 同理（迭代合并）。
    # 硬校验：改后 wp.audit('.') 与改前 JSON 逐字相同（r277_wp_audit_before.json）。
    _own = {}
    _kids = {}
    def _walk_collect(t):
        # 显式栈 DFS（前序），记录节点序 + 归属最近 function
        stack = [(t, None)]
        while stack:
            n, owner = stack.pop()
            cur = owner
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _own.setdefault(n, [])
                if owner is not None:
                    _kids.setdefault(owner, []).append(n)
                cur = n
            if cur is not None:
                _own.setdefault(cur, []).append(n)
            for c in ast.iter_child_nodes(n):
                stack.append((c, cur))
    _walk_collect(tree)
    # 每个函数合出「自己 + 全部后代」的节点列表（memo：避免每 ch 重复递归构造）
    _memo = {}
    def _full_nodes(fn):
        hit = _memo.get(id(fn))
        if hit is not None:
            return hit
        acc = list(_own.get(fn, []))
        for k in _kids.get(fn, []):
            acc.extend(_full_nodes(k))
        _memo[id(fn)] = acc
        return acc
    for ch in ast.walk(tree):
        if not isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        edges, calls = [], []
        for sub in _full_nodes(ch):
            if isinstance(sub, ast.Assign):
                tg = [t.id for t in sub.targets if isinstance(t, ast.Name)]
                if tg:
                    texts, names = _fingerprint([sub.value])
                    edges.append((tg, texts, names, _is_data_binding(sub.value)))
            elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name) \
                    and sub.value is not None:
                texts, names = _fingerprint([sub.value])
                edges.append(([sub.target.id], texts, names, _is_data_binding(sub.value)))
            # R168：与 `_aliases` 同权——绑定不止赋值。两套实现（本函数与 `_func_of`）
            # 曾在同一物理量上分叉：`fh.write` 在 `_func_of` 里已判为写、
            # 在边集里却不成边，于是 `archive/.layer-ops.jsonl` 依旧"无写入器"。
            # **同一物理量两个实现 = 双源**，此处按同一份绑定规则补齐。
            elif isinstance(sub, ast.With):
                for it in sub.items:
                    if isinstance(it.optional_vars, ast.Name) and it.context_expr is not None:
                        texts, names = _fingerprint([it.context_expr])
                        edges.append(([it.optional_vars.id], texts, names,
                                      _is_data_binding(it.context_expr)))
            elif isinstance(sub, (ast.For, ast.AsyncFor)) and isinstance(sub.target, ast.Name):
                texts, names = _fingerprint([sub.iter])
                edges.append(([sub.target.id], texts, names, _is_data_binding(sub.iter)))
            elif isinstance(sub, ast.NamedExpr) and isinstance(sub.target, ast.Name):
                texts, names = _fingerprint([sub.value])
                edges.append(([sub.target.id], texts, names, _is_data_binding(sub.value)))
            if not isinstance(sub, ast.Call):
                continue
            fn = sub.func
            nm = getattr(fn, "attr", None) or getattr(fn, "id", None) or ""
            rec = fn.value if isinstance(fn, ast.Attribute) else None
            nodes = list(sub.args) + [k.value for k in sub.keywords]
            if rec is not None:
                nodes.append(rec)
            if nm == "open":
                mode = ""
                for a in sub.args[1:2] + [k.value for k in sub.keywords
                                          if k.arg == "mode"]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        mode = a.value
                # `open(p)` 无 mode 即默认只读——首版写成「无 mode 就跳过」，
                # 少算 1 个读取器（等价基线机检抓到：n_readers 36→35）。
                kind = "write" if ("w" in mode or "a" in mode) else "read"
            elif nmm_ok(nm):
                kind = "write" if nm in W_WRITE else "read"
            else:
                kind = None
            if kind is not None:
                texts, names = _fingerprint(nodes)
                calls.append((kind, texts, names))
            # R162：按被调函数名建索引，供 `_calls_of` 免去「每 fname 重走全树」
            if nm:
                call_index.setdefault(nm, []).append((ch, sub))
        out.append((ch, edges, calls))
    return out, call_index


def _alias_from(edges, pos, const_names):
    """单个源的别名闭包：const_names 起步，沿赋值边传播（等价 _aliases）。"""
    alias = set(const_names)
    for _ in range(4):
        grew = False
        for tg, texts, names, isdata in edges:
            if isdata:            # R168：读出来的数据不是路径（见 _is_data_binding）
                continue
            if any(pos in t for t in texts) or any(n in alias for n in names):
                for t in tg:
                    if t not in alias:
                        alias.add(t)
                        grew = True
        if not grew:
            break
    return alias


def _path_providers(funcs, consts):
    """{src_rel: {返回该路径的 provider 函数名}}（R213）。

    动因：`spec_path(): return _P.eng(SPEC_REL)` 把路径**返回**给调用方，
    真正 `read_text()` 的调用点只见 `spec_path()` 这个函数名、不见路径字符串。
    原实现只扫"读写调用节点的直接指纹"，于是 12 个有真实消费者的源被判
    "填了没人核"——又是"载体形态多于尺子"（与 R212 写入 provider 同根，
    但这次在**读者**侧）。路径常量折叠已经能折 `SPEC_REL`，缺的只是沿
    "谁返回了这个路径"这条边把身份传到调用方。

    约束：只认**返回单一路径常量**的函数（Return 节点的值可折到某 src），
    不把"碰巧提到路径字符串"的函数都算 provider——那会用射程放宽换全绿。
    """
    providers = {}
    for ch, _edges, _calls in funcs:
        for node in ast.walk(ch):
            if not isinstance(node, ast.Return) or node.value is None:
                continue
            folded = _fold_str(node.value, consts)
            if folded:
                providers.setdefault(folded, set()).add(ch.name)
    return providers


def _func_of_all(tree, src_names, consts=None, funcs=None, call_index=None):
    """{src: [(func, mode)]} —— 一次遍历服务全部源（R162 结构性提速）。"""
    if consts is None:
        consts = _const_map(tree)
    uniq = sorted({str(s) for s in src_names})
    const_names = {s: {n for n, v in consts.items()
                       if v.endswith(s) or s in v} for s in uniq}
    if funcs is None:
        funcs, call_index = _collect_funcs(tree)
    # R213：provider 传播——谁返回路径，就把这个路径身份记在谁名下，
    # 供下面"调用者持有该路径"判定使用（只传播身份，不新增读写语义）。
    prov_by_src = {}
    _prov_all = set()
    for p, names in _path_providers(funcs, consts).items():
        _prov_all.update(names)
        for s in uniq:
            if s in p or p.endswith(s):
                prov_by_src.setdefault(s, set()).update(names)
    out = {s: [] for s in uniq}
    for ch, edges, calls in funcs:
        # 本函数调用了哪些 provider（'spec_path' 等）
        called_providers = set()
        if call_index:
            for callee, owners in call_index.items():
                for owner, _sub in owners:
                    if owner is ch and callee in _prov_all:
                        called_providers.add(callee)
        for s in uniq:
            alias = _alias_from(edges, s, const_names[s])
            w = r = False
            for kind, texts, names in calls:
                hit = (any(s in t for t in texts) or any(n in alias for n in names)
                       or bool(called_providers & prov_by_src.get(s, set())))
                if not hit:
                    continue
                if kind == "write":
                    w = True
                else:
                    r = True
            if w:
                out[s].append((ch.name, "write"))
            if r:
                out[s].append((ch.name, "read"))
    return out


def _func_of(tree, path_name, consts=None):
    """返回 [(func_name, mode)]：mode ∈ {'write','read'}，按 AST 精确定位。

    为什么不用字符串包含：注释、日志、样本里都会出现文件名，字符串匹配会把
    「提到过这个名字」当成「写了它」，于是写出器凭空多出一个。

    R162 性能修复：`consts` 由调用方按**文件**算一次后传入。此前本函数每次调用
    都 `_const_map(tree)` 重算，而调用形态是 20 文件 × 19 源 = 380 次，每次各遍历
    两遍整棵树——实测 `_scan` 46.8 s，占门禁 53 s 的 92%，直接导致回归集
    `specimens.py --run` 连单样本都跑不完（>180 s/样本 × 20 样本）。
    **判据慢到跑不动 = 判据不可用**，与「没写判据」同结果；故这是判据自身的质量问题，
    不是"性能优化"这种可选项。
    """
    hits = []
    if consts is None:
        consts = _const_map(tree)
    # 值等于该路径的模块级常量名（载体 B）
    const_names = {n for n, v in consts.items() if v.endswith(path_name)
                   or path_name in v}

    def _receiver(call):
        """`p.write_text(..)` / `(root/QUEUE_REL).write_text(..)` 的路径载体
        在**接收者**上，不在实参里。只查实参会把「写入器存在」判成「无写入器」，
        进而把常量化的代码报成「人靠手改」——还是测载体布局而非物理量。"""
        f = call.func
        return f.value if isinstance(f, ast.Attribute) else None

    for ch in ast.walk(tree):
        if not isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        # 函数内别名闭包（载体 C）：p = root/QUEUE_REL; p.write_text()。
        # 三种载体必须同权：字面量 / 模块常量 / 局部别名。只认前两种，
        # 就会把「代码里用常量+局部变量」判成「无写入器、靠手改」——
        # 测的是载体布局，不是「这个源被写」这个物理量（H-0177 的实例）。
        alias = _aliases(ch, path_name, const_names)

        w = r = False
        for sub in ast.walk(ch):
            if not isinstance(sub, ast.Call):
                continue
            fn = sub.func
            nm = getattr(fn, "attr", None) or getattr(fn, "id", None) or ""
            rec = _receiver(sub)
            hit = (_refs_path(sub, path_name, alias)
                   or (rec is not None
                       and _refs_path_node(rec, path_name, alias)))
            if nm == "open":
                if not hit:
                    continue
                mode = ""
                for a in sub.args[1:2] + [k.value for k in sub.keywords
                                          if k.arg == "mode"]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        mode = a.value
                if "w" in mode or "a" in mode:
                    w = True
                else:
                    r = True
                continue
            if nmm_ok(nm) and hit:
                if nm in W_WRITE:
                    w = True
                else:
                    r = True
        if w:
            hits.append((ch.name, "write"))
        if r:
            hits.append((ch.name, "read"))
    return hits


def nmm_ok(nm):
    return nm in W_WRITE or nm in R_READ


# ---------------- R49 性能：每子树命名的共享指纹（等价加速，不改判据语义） ----------------
_FP_CACHE = {}   # id(node) -> (weakref-ish id 校验, frozenset of names, names_set)


def _fp_names(node):
    """子树里出现的「文本名」集合：str 常量 / Attribute.attr / Name.id / def 名 / arg 名。

    与 _dump_has 的两处覆盖（子串命中）等价但不构造字符串；调用形态是
    「每源 × 每候选 Call × 每实参」——实参子树被重复走 O(源数) 次（cProfile 实测
    36.7s ast.walk 的主因）。把「子树名集合」算一次、所有源复用：
    命中判定由 O(节点数) 降为 O(1) 集合判断；子串（needle in 名）仍逐名检查，
    但名集合已缩减到本子树去重后的名字（典型数十个），不再每次
    re-walk 整棵子树。
    """
    key = id(node)
    hit = _FP_CACHE.get(key)
    if hit is not None and hit[0] is node:
        return hit[1], hit[2]
    texts = set()
    names = set()
    for x in ast.walk(node):
        if isinstance(x, ast.Constant) and isinstance(x.value, str):
            texts.add(x.value)
        elif isinstance(x, ast.Attribute):
            texts.add(x.attr)
        elif isinstance(x, ast.Name):
            texts.add(x.id)
            names.add(x.id)
        elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            texts.add(x.name)
        elif isinstance(x, ast.arg):
            texts.add(x.arg)
    _FP_CACHE[key] = (node, texts, names)
    return texts, names


def _dump_has(node, needle):
    """等价于 `needle in ast.dump(node)`，但不构造 dump 字符串。

    R162 实测：`ast.dump()` 是本判据的真瓶颈……（原注释见 git）。
    R49：改为查「每子树名集合」指纹（_fp_names），命中语义原样保留：
    needle in 任一 Constant str / attr / Name.id / def 名 / arg 名。
    """
    texts, _names = _fp_names(node)
    for t in texts:
        if needle in t:
            return True
    return False


def _dump_has_walk(node, needle):
    """等价于 `needle in ast.dump(node)`，但不构造 dump 字符串。

    R162 实测：`ast.dump()` 是本判据的真瓶颈——调用形态是 20 文件 × 19 源
    × 每个 Call 的每个实参，`_scan` 46.8 s（占门禁 53 s 的 92%），
    导致回归集连单样本都超 180 s 跑不完。**判据慢到跑不动 = 判据不可用。**

    等价性不是靠推理声称，而是靠回归基线机检：改前 `audit()` 的 JSON 已留存，
    改后须与之逐字相同（已实测 True）。dump 里可能出现的文本只有常量串、
    属性名、标识符与定义名，故下面四类覆盖即为等价。
    """
    for x in ast.walk(node):
        if isinstance(x, ast.Constant) and isinstance(x.value, str):
            if needle in x.value:
                return True
        elif isinstance(x, ast.Attribute):
            if needle in x.attr:
                return True
        elif isinstance(x, ast.Name):
            if needle in x.id:
                return True
        elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if needle in x.name:
                return True
        elif isinstance(x, ast.arg):
            if needle in x.arg:
                return True
    return False


def _call_names(node):
    """子树里出现的 Call 的 func 名集合（attr / id）——按 id(node) 缓存（R277）。

    第一性：`_refs_path_node` 每次调用都 `ast.walk(node)` 找 Call 的 func 名（实测
    12 万次 × 全子树 walk = 96% 的 ast.walk 开销）。这个量只依赖子树结构、与源无关，
    正是 R276 的 `_fp_names` 同款缓存对象——**漏了这一个**（`_fp_names` 已覆盖 Call
    func 名进 texts，但此处是「集合成员判定」，还需遍历 Call 节点本身）。
    缓存键与 `_fp_names` 同纪律：id(node) + 同一性复核；每文件 clear 同 `_PAIRS_CACHE`。
    """
    key = id(node)
    hit = _CN_CACHE.get(key)
    if hit is not None and hit[0] is node:
        return hit[1]
    names = set()
    for x in ast.walk(node):
        if isinstance(x, ast.Call):
            fn = x.func
            nm = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            if nm:
                names.add(nm)
    _CN_CACHE[key] = (node, names)
    return names


_CN_CACHE = {}


def _refs_path_node(node, path_name, const_names):
    """单个 AST 节点是否指向该路径（字面量 / 同名常量 / 路径 provider 调用）。"""
    if _dump_has(node, path_name):
        return True
    texts, names = _fp_names(node)
    if names & const_names:
        return True
    # R168 载体：`p = _ops_path(root)`——路径由一元路径函数返回，名字即路径。
    # R277：Call func 名集合按子树缓存（此前每次 ast.walk 全子树，96% 热点）。
    if _call_names(node) & const_names:
        return True
    return False


def _refs_path(call, path_name, const_names):
    for a in list(call.args) + [k.value for k in call.keywords]:
        if _refs_path_node(a, path_name, const_names):
            return True
    return False


def _scan_files(root, srcs, files):
    """按文件分片处理：返回 {src: {'writers': [...], 'readers': [...], 'test_only': [...]}}。

    R276 进程并行拆分（语义与串行逐字等价，等价性由 artifacts 逐字比对 + 守恒测试机检）：
    原 `_scan` 的 `for f in sorted(files)` 循环每文件只读（ast.parse → 纯函数 → 写 idx[s] 列表），
    文件间无共享可变状态（`_PAIRS_CACHE` 每文件 clear，`_FP_CACHE/_IDB_CACHE` 按 id(node) 且
    `hit[0] is node` 同一性复核）。故可拆到多个进程各跑一段，父进程按 src 合并。
    `root` 只用于 `discover`；此处接收已算好的 `srcs` 与 `files`（worker 内不再 discover）。
    """
    idx = {s: {"writers": [], "readers": []} for s in srcs}
    src_names = [Path(s).name for s in srcs]
    for f in files:
        # 备份/临时文件不是实现：否则 _bak_gate_<ts>.py 会让每个源都多出写入口
        if re.search(r"\.bak|_bak_|\.tmp|~$", f.name):
            continue
        try:
            import astindex as _ai
            tree = _ai.get(str(f), errors="ignore")
        except Exception:
            tree = None
        if tree is None:
            continue
        # R239：造测试数据的函数不是真相源写入器。判据量是「谁能改这个源」，
        # 不是「谁的代码里出现过这个文件名」——自证的负例必须在临时目录里造
        # 同名文件（derive/apply 硬编码相对名），静态扫描会把它们误认成写入器，
        # 于是门禁对自家测试代码报"绕过"。豁免按命名识别（_tmp/_test/selftest），
        # 且**报数可见**：静默豁免等于把判据关掉。
        _test_funcs = set()
        for _n in ast.walk(tree):
            if isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if re.search(r"(^|_)(tmp|test)", _n.name, re.I) or "selftest" in _n.name.lower():
                    _test_funcs.add(_n.name)
        generics = _generic_writers(tree)
        consts = _const_map(tree)          # R162：每文件一次，循环内复用
        al_cache = {}                      # R166：alias 同样每文件一次，跨 generic 复用
        funcs, call_index = _collect_funcs(tree)
        allhits = _func_of_all(tree, src_names, consts, funcs, call_index)
        for s in srcs:
            name = Path(s).name
            for func, mode in allhits.get(name, []):
                if func in _test_funcs:
                    idx[s].setdefault("test_only", []).append(
                        {"file": "scripts/" + f.name, "func": func})
                    continue
                idx[s]["writers" if mode == "write" else "readers"].append(
                    {"file": "scripts/" + f.name, "func": func})
            # 二层：本模块的通用写/读函数的调用点（载体 D）
            if generics:
                for g in generics:
                    for c in _calls_of(tree, g["func"], Path(s).name, g["slots"],
                                       consts, call_index, al_cache):
                        idx[s]["writers" if g["mode"] == "write" else "readers"].append(
                            {"file": "scripts/" + f.name, "func": c})
        # 每文件处理完即清：键是 id()，本文件的函数节点不会在别的文件复现，
        # 清空只是止损内存滞留（同一性已由 weakref 复核，不靠清空保正确）。
        _PAIRS_CACHE.clear()
        _CN_CACHE.clear()
    return idx


def _scan_worker(args):
    """进程池 worker：独立进程内重新解析文件（AST 不可跨进程 pickle）。"""
    src_strs, file_strs = args
    return _scan_files(None, src_strs, [Path(p) for p in file_strs])


def _merge_scan(parts):
    """把多个分片按原始文件顺序合并（保持列表顺序与串行逐字一致）。"""
    out = {}
    for p in parts:
        for s, d in p.items():
            if s not in out:
                out[s] = {"writers": [], "readers": []}
            for k in ("writers", "readers", "test_only"):
                if d.get(k):
                    out[s].setdefault(k, []).extend(d[k])
    return out


def _scan(root):
    """{src: {'writers': [(file,func)], 'readers': [(file,func)]}}"""
    root = Path(root)
    srcs = discover(root)
    files = sorted((ENG / "scripts").glob("*.py"))
    # R276 并行：WP_JOBS 环境变量控制进程数（默认 1=串行，保持确定性）。
    # 为什么进程而非线程：本扫描 96% 是纯 Python ast.walk（GIL 受限），线程实测无加速
    # （冷缓存串行 6.0s vs 线程 6.1s）；进程可分片吃满核。分片结果按文件序合并，
    # 与串行逐字等价（由 artfacts 守恒与 specimens 的 IDEMPOTENT 项复核）。
    jobs = 0
    try:
        jobs = int(_os.environ.get("WP_JOBS", "0") or "0")
    except ValueError:
        jobs = 0
    if jobs > 1 and len(files) > 1:
        try:
            from concurrent.futures import ProcessPoolExecutor
            n = min(jobs, len(files))
            # 连续分片（不是 i::n 交叉）保证按原文件序合并 ⇒ 与串行逐字等价（列表顺序一致）
            size = (len(files) + n - 1) // n
            chunks = [files[i:i + size] for i in range(0, len(files), size)]
            with ProcessPoolExecutor(max_workers=n) as ex:
                parts = list(ex.map(_scan_worker,
                                    [(list(srcs), [str(x) for x in ch]) for ch in chunks]))
            return _merge_scan(parts)
        except Exception:
            # 并行失败退回串行（不因加速把判据搞坏：结果必须与串行等价）
            pass
    return _scan_files(root, srcs, files)


def _calls_of(tree, fname, path_name, slots, consts=None, call_index=None,
              alias_cache=None):
    """模块内对通用函数 fname 的调用，且第 slots 个实参指向目标路径。

    须按**函数**遍历而不是按节点：调用点所在的函数名是这条证据的归属，
    节点上没有 owner 指针，取不到归属就只能报 "?"，门禁再无法定位到人。

    R162 性能修复两处（语义不变，等价性由基线 JSON 机检）：
      ① `consts` 由调用方按文件传入（此前每次调用重算 `_const_map(tree)`）；
      ② `_aliases` 提到 `for sub` 之外——alias 只依赖 (函数, 源, 常量集)，
         与具体 Call 无关，此前却是「每个匹配的 Call 各算一次 4 轮全函数遍历」。
    """
    if consts is None:
        consts = _const_map(tree)
    if call_index is None:
        call_index = _collect_funcs(tree)[1]
    const_names = {n for n, v in consts.items() if path_name in v}
    hits = []
    # R166：alias 缓存由调用方按文件传入——alias 与 generic 函数无关，原实现每次
    # _calls_of 都重建，实测被重建 2028 次。
    # R167 修：缓存键**缺维度**。alias 依赖 path_name（每个源不同），只按 `id(node)`
    # 缓存时，第一个源算出的别名会被复用到其余 22 个源——registry.py 的
    # `_edit_stores>_save` / `add_rule>_save` 因此全部漏检，`.rules.json`、`.stores.json`
    # 被判"无写入器"（判据看得见却报空＝比看不见更坏：它给出了一个具体而假的结论）。
    # 与「派生缓存键须含源内容哈希」同族：**缓存键必须含影响结果的全部维度**。
    al_cache = alias_cache if alias_cache is not None else {}
    for node, sub in call_index.get(fname, []):
        k = (id(node), path_name)   # 维度：函数 × 目标源
        if k not in al_cache:
            al_cache[k] = _aliases(node, path_name, const_names)
        al = al_cache[k]
        for i in slots:
            if i < len(sub.args) and _refs_path_node(sub.args[i], path_name, al):
                hits.append("%s>%s" % (node.name, fname))
                break
    return sorted(set(hits))


STORES_REL = "archive/.stores.json"


def _stores(root):
    d = _load(Path(root) / STORES_REL, {}) or {}
    return d.get("stores") or {}


def _meta(root, src):
    """角色与必填字段：先读总表，再回落文件内键。

    总表优先，因为 jsonl 账本首行是数据、无法携带元信息；分散声明必然有一半
    载体写不进去。总表本身是 authoritative 源，由本模块读。
    """
    m = _stores(root).get(src) or {}
    role = m.get("role") or _role(root, src)
    fields = m.get("fields") or None
    if fields:
        return role, "declared:" + ",".join(fields[:4])
    return role, (_schema(root, src) if role not in ROLE_SCHEMA_FREE else "n/a")


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _schema(root, src):
    """读源文件里的 schema 声明。jsonl 取首行对象。"""
    p = Path(root) / src
    try:
        if p.suffix == ".jsonl":
            first = p.read_text(encoding="utf-8").splitlines()[:1]
            if not first:
                return None
            d = json.loads(first[0])
        else:
            d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    for k in ("schema", "_schema", "fields", "_fields"):
        v = d.get(k)
        if isinstance(v, (dict, list)) and v:
            return k
    return None


def _role(root, src):
    p = Path(root) / src
    try:
        d = (json.loads(p.read_text(encoding="utf-8")) if p.suffix == ".json"
             else json.loads((p.read_text(encoding="utf-8").splitlines() or ["{}"])[0]))
    except (OSError, ValueError):
        return None
    for k in ("role", "_role"):
        v = d.get(k) if isinstance(d, dict) else None
        if v in ROLE_OK:
            return v
    return None


def _gate_modules(root):
    """cognition_gate 直接 import 或 `_mod("x")` 委托的模块名集合。

    消费强度三态（R156 已立）：active=执行器符号可解析 / delegated=委托目标可解析 /
    declared_only=仅声明。只把 `cognition_gate.py` 里出现名字当"门禁读"，会把
    经 `landing_link.audit()` 读的 mechanism-map 判成"填了没人核"——测的是调用位置，
    不是"这个源被门禁读"这个物理量。
    """
    f = Path(root) / "scripts" / "cognition_gate.py"
    if not f.exists():
        return set()
    t = f.read_text(encoding="utf-8", errors="ignore")
    mods = set(re.findall(r'_mod\(\s*"([\w.]+)"', t))
    mods |= set(re.findall(r"^\s*(?:from|import)\s+([\w.]+)", t, re.M))
    return {m.split(".")[0] for m in mods}


def _has_func_ast(py, fn):
    """脚本里是否真有这个函数（申报持续性的解码器）。"""
    try:
        t = ast.parse(Path(py).read_text(encoding="utf-8", errors="ignore"))
    except (SyntaxError, OSError):
        return False
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
               for n in ast.walk(t))


def audit(root):
    root = Path(root)
    scan = _scan(root)
    rows, cnt = [], {"authoritative": 0, "derived": 0, "state": 0, "undeclared": 0}
    retired = 0
    for src, io in scan.items():
        role, schema = _meta(root, src)
        role = role or "undeclared"
        cnt[role] = cnt.get(role, 0) + 1
        writers, readers = io["writers"], io["readers"]
        delegates = _gate_modules(root)
        gates = [r for r in readers if "cognition_gate" in r["file"]
                 or "gate" in r["func"].lower()
                 or Path(r["file"]).stem in delegates]
        nw = len({w["file"] for w in writers})
        st = _stores(root).get(src) or {}
        # 字段级判据：危害不是写入器数量，是**同一字段被两个入口写**。
        # 未申报的写入器＝绕过（它改了没人知道改了什么）。
        decl = st.get("writers") or {}
        declared_funcs = {k.split(">")[0] for k in decl}
        # 通用写函数的调用点记作 `func>_dump`：真正的入口是外层函数，
        # 归一化后与声明表比对，否则同一入口因表示法不同永远"未申报"。
        actual_funcs = {w["file"] + "#" + w["func"].split(">")[0] for w in writers}
        # R213 清理器豁免：退役记录里标了「清理器」的写入口不算绕过——
        # 它只回收本派生器的垃圾（repair 删非法 consumes），不是独立写入源。
        # 按 R161「清理器不作为独立写入器」，识别层必须按同一规则处理：
        # 已正规退役且 why 含「清理器」的函数，从未申报集合剔除。
        # 未退役的真写入器仍照报，射程不静默缩小。
        cleaner_retired = set()
        for rec in (st.get("writers_retired") or []):
            if "清理器" in str(rec.get("why", "")):
                cleaner_retired.add(rec.get("writer"))
        undeclared = sorted(actual_funcs - declared_funcs - cleaner_retired)
        fld = {}
        for k, v in decl.items():
            for f in (v or []):
                fld.setdefault(f, []).append(k)
        overlap = {f: ks for f, ks in fld.items() if len(ks) > 1}
        # R168 申报持续性：申报的写入器必须**此刻仍可解析**。一次性校验不等于持续约束——
        # `registry.py#add_case` 被合并删除后，申报还挂着，WO 便把它当"有写入器"，
        # 于是"真缺陷"被一条**空气申报**掩盖（比没有申报更坏：它给出具体而假的结论）。
        stale = []
        for k in decl:
            fp, _, fnm = k.partition("#")
            pp = root / fp
            cand = pp if pp.is_file() else (ENG / fp)
            if not cand.is_file() or not _has_func_ast(cand, fnm):
                stale.append(k)
        lacks = []
        # R168 退役态：退出分母。退役≠删除——文件留着、记录留着，
        # 只是"它是否受管"这个问题暂时不成立（无生产者也无消费者时，
        # 留在分母里就是把空载体算成欠账，分母被凑数污染）。
        if role == "retired":
            retired += 1
            continue
        if role in ("authoritative", "ledger"):
            if nw == 0:
                lacks.append("无写入器（只能手改，义务无处可挂）")
            if undeclared:
                lacks.append("未申报的写入器 %d 个（%s）——绕过：改了没人知道改什么字段"
                             % (len(undeclared), undeclared[:2]))
            if overlap:
                lacks.append("字段重叠 %s（两个入口写同一字段＝双源必漂移）"
                             % list(overlap)[:2])
            if not schema:
                lacks.append("未声明必填字段（进了入口也填不全）")
            if not gates:
                lacks.append("无门禁读取（填了没人核）")
            if stale:
                lacks.append("申报已失效 %d 条（%s）——函数已被删/改名，申报成空气"
                             % (len(stale), stale[:2]))
        elif role == "manual":
            # R168 第五态：**人工权威**。这类源本就该由人改（门禁规格、机制真值样本、
            # ρ 台账、决策流水）——把它们当"无写入器＝义务无处可挂"是量错了物理量：
            # 它们不缺入口，缺的是**出处**。故要求：①不得同时被程序写（人机双写必漂）；
            # ②须声明 manual_by（谁在改）；③须有门禁读（人工维护也得有人核）。
            if nw:
                lacks.append("人工权威源出现程序写入器 %d 处（%s）——人机双写＝双源必漂"
                             % (nw, [w["file"] for w in writers][:2]))
            if not (st.get("manual_by") or st.get("by")):
                lacks.append("未声明 manual_by（谁在改这个人工权威源）——无出处不可审计")
            # R168：人工权威源的消费者就是人，**不要求门禁读**。原口径借用
            # authoritative 的"须门禁读"，把 ρ 台账/决策流水判成缺陷——那要求的是
            # "门禁核它"，而它们的物理用途是"人回头看"；错的是判据，不是它们。
        elif role == "config":
            if nw:
                lacks.append("配置被程序写入 %d 处（%s）——配置须可复现，"
                             "程序改写即失去单一源" % (nw, [w["file"] for w in writers][:2]))
            # R168：配置的物理量是"**被谁执行**"，不是"门禁读它"。
            # budget-policy 由 budget_governor 读（轮次级工具，非门禁件）——
            # 原口径要求 gate 读，等于要求"所有配置都必须门禁化"，把工具配置判成缺陷。
            if not readers:
                lacks.append("无消费者（0 读 0 写：配置写了没人执行）")
        elif role in ("derived", "state"):
            if nw == 0:
                lacks.append("无写入器（%s 须由生成器产出，否则手改即不可重建）" % role)
            elif nw > 1:
                lacks.append("多写入器 %d 个" % nw)
            if stale:
                lacks.append("申报已失效 %d 条（%s）——函数已被删/改名，申报成空气"
                             % (len(stale), stale[:2]))
        else:
            # 未声明角色＝不可判，不得计受管。三态里的 undecidable 不能算通过
            # （R156 G1–G6 的旧病：存在性冒充结构完整性，在扫描器自身复现）。
            lacks.append("未声明角色（authoritative/config/derived/state/ledger）"
                         "——要求未知，不可判，不得计受管")
        managed = not lacks
        rows.append({"src": src, "role": role,
                     "declared_writers": sorted(declared_funcs),
                     "added_at": (st or {}).get("added_at", "?"),
                     "baseline": bool((st or {}).get("baseline")),
                     "writers": sorted({w["file"] + "#" + w["func"] for w in writers}),
                     "n_readers": len(readers),
                     "n_gate_readers": len(gates), "schema": schema,
                     "managed": managed, "lacks": lacks})
    total = len(rows)
    managed = sum(1 for r in rows if r["managed"])
    auth = [r for r in rows if r["role"] != "undeclared"]
    # R168：欠账分母只统计**角色要求写入器**的源。config（人设计、程序只读）与
    # manual（人工权威）无写入器是**正确态**，把它们算进"无写入器"是把设计判成缺陷。
    need_writer = [r for r in rows if r["role"] in
                   ("authoritative", "ledger", "derived", "state")]
    return {"ok": managed == total,
            "total": total, "managed": managed, "retired": retired,
            "rate": round(managed * 100.0 / total, 1) if total else 0.0,
            "declared_role": len(auth),
            "undeclared": [r["src"] for r in rows if r["role"] == "undeclared"],
            "no_writer": [r["src"] for r in need_writer if not r["writers"]],
            # R168：「新增」不再等于某个轮次字面量（此前写死 added_at=="R159"，
            # 于是 R159 之后**任何**新源都自动落进 legacy ⇒ 只报 WARN ⇒ 永久宽免；
            # 本轮实测：新增一条无写入器的 authoritative 源，门禁 exit=0）。
            # 判据改为**反向登记的基线**：已目检确认干净的源由 registry 打 baseline；
            # 不在基线里 = 新增（红）。白名单必须由干净产物反向登记，不能由"曾经存在"自封。
            "no_writer_new": [r["src"] for r in need_writer
                              if not r["writers"] and not r.get("baseline")],
            "no_writer_legacy": [r["src"] for r in need_writer
                                 if not r["writers"] and r.get("baseline")],
            "declared_stale": [r["src"] for r in rows
                               if any("申报已失效" in x for x in r["lacks"])],
            "manual_no_by": [r["src"] for r in rows
                             if any("未声明 manual_by" in x for x in r["lacks"])],
            "multi_writer": [r["src"] for r in rows
                             if len({w.split("#")[0] for w in r["writers"]}) > 1],
            "undeclared_writer": [r["src"] for r in rows
                                  if any("未申报的写入器" in x for x in r["lacks"])],
            "field_overlap": [r["src"] for r in rows
                              if any("字段重叠" in x for x in r["lacks"])],
            # R216：`no_gate` 报数口径须与 `managed` 判定口径一致。原实现
            # 无差别报 `not n_gate_readers`，把 manual（人回头看）/config（被工具执行）/
            # derived|state（被产生脚本消费）也报成"填了没人核"——但它们的设计里
            # 本就不要求门禁读（见上方角色分支：只有 authoritative/ledger 才检查 gates）。
            # 报数与判定不同口径＝同一源在 managed 里通过、在 no_gate 里报缺陷，
            # 与 R168 no_writer 分档同类。改为只报判定里真的因缺门禁读而 lacking 的源。
            "no_gate": [r["src"] for r in rows
                        if any("无门禁读取" in x for x in r["lacks"])],
            # R292：与 R216 no_gate 同口径修正。原 `not r["schema"]` 把 manual/config/
            # derived 也报成"未声明必填字段"——它们的 role 分支本就不要求 schema
            # （manual=人改的覆盖表，无入口字段；derived=派生重算）。判定与报数不同口径
            # = 同一源在 managed/lacks 通过、在 no_schema 报缺陷（R216 同类复发）。
            # 改为「判定里真的因缺 schema 而 lacks」的源。
            "no_schema": [r["src"] for r in rows
                          if any("未声明必填字段" in x for x in r["lacks"])],
            "rows": rows}


def selftest(root=None):
    """判据的判据：识别层的三条载体不变性，**每条都须有能失败的样本**。

    为什么必须自证：`no_writer` 为空既可以来自"每个源都确实有写入器"，也可以来自
    "尺子看不见写入器"——两者在报告上完全一样（R166 的 SC 假覆盖同一形态）。
    故这里不测"当前树是否干净"（那随内容变化），只测尺子本身：
      S1 `os.path.join("a","b")` 常量载体须被折成路径（否则 specimens.register 那种
         写法被判"手改"）；
      S2 常量互引 `BD = BASE + ".json"` 须折到不动点；
      S3 alias 缓存**不得跨目标源复用**（同一个缓存对象、两个不同 path_name，
         两次都要命中；否则第二个源被前一个的别名污染，实测导致 .rules/.stores
         的写入器全部漏检）；
      S4 反向：纯提到文件名（注释/字符串常量但无写调用）不得算写入器。
    返回 0 = 全过；非 0 = 尺子自身失效（**不得**被当成"数据有缺陷"）。
    """
    import textwrap
    bad = []

    def _fn(src, fname, path_name):
        tree = ast.parse(textwrap.dedent(src))
        consts = _const_map(tree)
        funcs, cidx = _collect_funcs(tree)
        hits = _func_of_all(tree, [path_name], consts, funcs).get(path_name, [])
        gen = [g for g in _generic_writers(tree)]
        for g in gen:
            hits += _calls_of(tree, g["func"], path_name, g["slots"], consts, cidx, {})
        return hits

    # S1：os.path.join 常量载体
    c1 = _const_map(ast.parse('import os\nREG = os.path.join("archive", ".x.json")\n'))
    if c1.get("REG") != "archive/.x.json":
        bad.append("S1 os.path.join 未折叠：%r" % c1.get("REG"))
    # S2：常量互引
    c2 = _const_map(ast.parse('BASE = "archive/.y"\nREG = BASE + ".json"\n'))
    if c2.get("REG") != "archive/.y.json":
        bad.append("S2 常量互引未折到不动点：%r" % c2.get("REG"))
    # S3：alias 缓存跨源复用（共享同一 cache 对象，两次不同 path_name）
    src = """
        import os
        STORES_REL = "archive/.a.json"
        RULES_REL = "archive/.b.json"
        def _save(p, d):
            open(p, "w").write(d)
        def w_a(root):
            p = root / STORES_REL
            _save(p, "{}")
        def w_b(root):
            q = root / RULES_REL
            _save(q, "{}")
    """
    tree = ast.parse(textwrap.dedent(src))
    consts = _const_map(tree)
    funcs, cidx = _collect_funcs(tree)
    cache = {}                                  # **同一个** cache 传给两个源
    gen = [g for g in _generic_writers(tree) if g["mode"] == "write"]
    got = {}
    for nm in (".a.json", ".b.json"):
        hs = []
        for g in gen:
            hs += _calls_of(tree, g["func"], nm, g["slots"], consts, cidx, cache)
        got[nm] = hs
    if not got[".a.json"] or not got[".b.json"]:
        bad.append("S3 alias 缓存跨源污染：.a=%r .b=%r（第二个源被前一个的别名吃掉）"
                   % (got[".a.json"], got[".b.json"]))
    # S3b 反事实：用**旧键**（只按函数节点、不含目标源）重放一次，且让缓存先被一个
    # **无关源**（.z.json，本模块无对应常量）污染成空集——这正是实测失效的形态：
    # registry.py 按源处理时，先算的那个源在本模块没有常量 ⇒ 别名空集入缓存 ⇒
    # 后续 22 个源全部漏检（.rules/.stores 判"无写入器"）。若用非空别名去污染，
    # 反而会因"名字集合"的松匹配产生假命中，把漏检掩盖掉——故反事实必须打在污染方向。
    _cz = {n for n, v in consts.items() if ".z.json" in v}          # 空集
    _old = {}
    for node, sub in cidx.get("_save", []):
        al_old = _old.setdefault(id(node), _aliases(node, ".z.json", _cz))
    old_sees_b = any(
        sub.args and _refs_path_node(sub.args[0], ".b.json", _old[id(node)])
        for node, sub in cidx.get("_save", []))
    if old_sees_b:
        bad.append("S3b 反事实未成立：空集污染下旧键仍看见 .b.json ⇒ 该自证无判别力")
    # S4：反向样本——只提到名字，不是写入器
    s4 = """
        def note():
            # 这里只是提到 archive/.c.json
            return "archive/.c.json"
    """
    if _fn(s4, "n.py", ".c.json"):
        bad.append("S4 假阳性：仅提及文件名即被判写入器：%r" % _fn(s4, "n.py", ".c.json"))
    # S5（R216）：str() 恒等包装不得阻断 provider 折叠。实测载体：
    # `return str(_pp.eng("archive", ".m.json"))` 的 .m.json 必须被认出。
    s5 = """
        def path_of():
            return str(_pp.eng("archive", ".m.json"))
    """
    t5 = ast.parse(textwrap.dedent(s5))
    p5 = _path_providers(_collect_funcs(t5)[0], _const_map(t5))
    if not any(".m.json" in k and "path_of" in v for k, v in p5.items()):
        bad.append("S5 str() 包装阻断 provider 折叠：%r" % p5)
    # S5b 反事实：非恒等用法（带 keywords 的 str 调用）不得被当路径包装。
    # 若上面实现放宽成"任何 str(...) 都折"，这条会失败——保证放宽有边界。
    s5b = "def path_of():\n    return str(_pp.eng('archive', '.m.json'), 'utf-8')\n"
    t5b = ast.parse(s5b)
    p5b = _path_providers(_collect_funcs(t5b)[0], _const_map(t5b))
    if any(".m.json" in k for k in p5b):
        bad.append("S5b 反事实失效：非恒等 str(x, kw) 被误当路径包装：%r" % p5b)
    for b in bad:
        print("  ✗ " + b)
    print("识别层自证：%d 条，%s" % (7, "全过" if not bad else "%d 条失败" % len(bad)))
    return 0 if not bad else 1


def _cli():
    ap = argparse.ArgumentParser(description="义务点覆盖度（真相源三件套）")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="只跑识别层自证（判据的判据；5 条，含 1 条反事实）")
    a = ap.parse_args()
    if a.selftest:
        return selftest(a.root)
    r = audit(a.root)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    print("受管 %d/%d（%.1f%%）｜角色已声明 %d/%d"
          % (r["managed"], r["total"], r["rate"], r["declared_role"], r["total"]))
    for x in sorted(r["rows"], key=lambda y: (y["managed"], -len(y["lacks"]))):
        if x["managed"]:
            continue
        print(" ✗ %-34s %-13s %s" % (x["src"], x["role"], "；".join(x["lacks"])))


if __name__ == "__main__":
    _cli()
