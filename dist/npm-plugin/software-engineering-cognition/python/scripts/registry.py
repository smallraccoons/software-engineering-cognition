#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登记入口：规则表与真相源元信息表的**唯一写入口**。

为什么需要它（而不是"编辑 json 就行了"）
--------------------------------------
这两个表是别的判据的解析目标：`landing: rule:<id>` 要能在这解析到规则，
`write_points` 要能在这读到每源的角色与必填字段。它们自己若可以手改，
则「落位可解析」与「三件套覆盖」两个量都建在流沙上——改一个字段名，
上游全部判据静默变成"不可判"，而没有任何动作会被拦住。

第一性：**元信息表自身必须受管**。凡被其它判据当作解析目标的表，都必须
有唯一写入器 + 字段校验；否则"受管度"这个概念会在它自己身上失效
（R159 实测：19 个真相源受管 0，而其中就有"登记表该受什么管"的答案）。

写这两类表的要求不同：
  rules   规则 id 稳定不可改（散文名改、id 不变）；impl 必须可解析到真实判据，
          否则「母规则有实现」是自述
  stores  角色决定要求（authoritative 须唯一写入器／config 禁程序写入）
只做添加与更新，不做删除——删除必须走人，且需先证明无引用。
"""
# R161 作用域分离：引擎资产相对**引擎根**解析，不随状态根漂移。
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import ENGINE_ROOT as ENG  # noqa: E402,F401
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

RULES_REL = "archive/.rules.json"
STORES_REL = "archive/.stores.json"
IDX_REL = "archive/.criteria-index.json"
MAP_REL = "archive/.mechanism-map.json"
ROLE_OK = {"authoritative", "config", "derived", "state", "ledger", "manual", "retired"}


def _load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")


def _crit(root):
    return set(((_load(Path(root) / IDX_REL, {}) or {}).get("criteria") or {}).keys())


def _crit_cells(root):
    c = (_load(Path(root) / IDX_REL, {}) or {}).get("criteria") or {}
    return {n: (v.get("cell") or []) for n, v in c.items()}


def add_family(root, spec):
    """登记一个机制族（mechanism-map 的唯一写入口）。

    为什么必须有入口：这张表被三个判据当解析目标——`check_mechanism_map` 判五要素、
    `members_link.derive` 由 members 派生 cell、`xdomain.recall` 做召回回归。它若可
    手改，则「族名可检索」与「成员可解析」两项都建在流沙上：改一个 members 项，
    覆盖率的分子和分母同时变，而没有任何东西会报错（R159 实测：7 族里 6 族的 cell
    与实现判据实际所在的格不符，且全部无报错）。

    登记判据量＝「登记后能否被其它判据机械消费」，故只校验四件：
      ① id 形如 MM-NN 且唯一（否则解析歧义）
      ② 族名不等于任何其它族的族名或别名（N1 的唯一性下限；完整 N1–N8 交 check_naming_lint 复检，
         不在入口重复实现——单一真相律）
      ③ transfer 必须同时写「可迁移」与「不可迁移」（无边界＝可迁移是自述）
      ④ members ≥2 且每条都是**已登记判据**（<2 即「为填格造族」，按 MM 律与 H-0483 拒收）

    **cell 不接受手工值**：只写 cell_declared（人声明，作历史对照），cell 由 members
    多数票派生。手填 cell 是 R159 抓出的第一类坐标不可信。
    """
    root = Path(root)
    if not isinstance(spec, dict):
        raise SystemExit("族登记须给对象")
    fid = (spec.get("id") or "").strip()
    fam = (spec.get("family") or "").strip()
    if not re.fullmatch(r"MM-\d{2}", fid):
        raise SystemExit("族 id 须形如 MM-NN：%r" % fid)
    if not fam:
        raise SystemExit("族名不得为空（族名是检索键，不是标签）")
    al = [a for a in (spec.get("aliases") or []) if a]
    if len(al) < 2:
        raise SystemExit("别名须 ≥2（别名集是检索入口的厚度，1 个别名＝只有一个说法能召回）")
    tr = spec.get("transfer") or {}
    if not isinstance(tr, dict) or not tr.get("可迁移") or not tr.get("不可迁移"):
        raise SystemExit("transfer 须同时给「可迁移」与「不可迁移」（无边界即自述可迁移）")
    mem = [m for m in (spec.get("members") or []) if m]
    if len(mem) < 2:
        raise SystemExit("members <2：一条判据成不了可迁移机制（为填格造族＝造假达标）")
    crit = _crit(root)
    bad = [m for m in mem if m not in crit]
    if bad:
        raise SystemExit("members 指向不存在的判据：%s（悬空成员＝族自称有实现）" % bad)
    p = root / MAP_REL
    d = _load(p, {}) or {"entries": []}
    ents = d.setdefault("entries", [])
    # N1 唯一：族名/别名不得与**其它**族冲突（排除自身是 R159 的射程修正）
    clash = []
    for e in ents:
        if e.get("id") == fid:
            continue
        pool = [e.get("family")] + list(e.get("aliases") or [])
        for x in [fam] + al:
            if x in pool:
                clash.append("%s ↔ %s" % (x, e.get("id")))
    if clash:
        raise SystemExit("族名/别名与其它族冲突（检索键必须唯一）：%s" % clash[:3])
    cells_of = _crit_cells(root)
    cnt = Counter(tuple(cells_of[m]) for m in mem
                  if len(cells_of.get(m) or []) == 2)
    der = list(cnt.most_common(1)[0][0]) if cnt else []
    rec = {"id": fid, "family": fam, "cell": der,
           "cell_declared": spec.get("cell_declared") or [],
           "cell_by": "derived:registry（members 多数票；手填只作 declared 对照）",
           "problem": spec.get("problem") or "",
           "aliases": al,
           "transfer": {"可迁移": tr["可迁移"], "不可迁移": tr["不可迁移"]},
           "solutions": spec.get("solutions") or [],
           "members": mem,
           "members_by": spec.get("members_by") or "author:R160（只收语义同构的实现，缺口不硬凑）"}
    for i, e in enumerate(ents):
        if e.get("id") == fid:
            ents[i] = rec
            break
    else:
        ents.append(rec)
    _save(p, d)
    return {"id": fid, "family": fam, "cell": der, "n_members": len(mem),
            "cross": len(cnt) > 1}


def add_aliases(root, fid, aliases, why=""):
    """给**已存在**的机制族补检索别名（别名的唯一写入口，R42）。

    为什么单独入口：meta_gap 扫出"认知有判据载体但别名召回不到"时，正解是补别名，
    不是造新族（造族会凑 members＝造假达标）。但 add_family 是整条覆盖语义，
    用它补别名要重传全部字段，漏一个就静默丢字段——别名的增量写入必须有专用入口。

    判据量：
      ① 目标族必须已存在（补别名不是建族）；
      ② 新别名不得与**其它**族的族名/别名冲突（检索键唯一，与 add_family 同律）；
      ③ 幂等：已存在的别名不重复写；
      ④ 留痕：写 alias_by（人判理由），无理由拒收（防悄悄改检索键）。
    """
    root = Path(root)
    if not why:
        raise SystemExit("补别名须给理由（--why）：检索键是人判语义，不可静默改")
    new = [str(a).strip() for a in aliases if str(a).strip()]
    if not new:
        raise SystemExit("别名集为空")
    p = root / MAP_REL
    d = _load(p, {}) or {"entries": []}
    ents = d.setdefault("entries", [])
    ent = next((e for e in ents if e.get("id") == fid), None)
    if not ent:
        raise SystemExit("族 %s 不存在（补别名不是建族，先 add_family）" % fid)
    # 检索键唯一：与其它族的族名/别名不得冲突
    clash = []
    for e in ents:
        if e is ent:
            continue
        pool = [e.get("family")] + list(e.get("aliases") or [])
        for a in new:
            if a in pool:
                clash.append("%s↔%s" % (a, e.get("id")))
    if clash:
        raise SystemExit("新别名与既有族冲突（检索键必须唯一）：%s" % clash[:3])
    cur = list(ent.get("aliases") or [])
    added = [a for a in new if a not in cur]
    ent["aliases"] = cur + added
    ent["alias_by"] = why
    if added:
        _save(p, d)
    return {"id": fid, "added": added, "total": len(ent["aliases"])}


def add_rule(root, rid, name, law, impl, note="", append=False):
    """登记一条母规则。id 必须形如 R-RULE-NN，且不可含中文（中文是名字，不是 id）。

    `append=True`：只把 impl 并入已有规则的实现集（幂等并集），不改 name/law。

    为什么追加要放在**同一个入口**里，而不是另立一个 append 函数
    ---------------------------------------------------------
    R161 初版另立了 `append_rule_impl`，随即被 WO 判据抓出「同一字段两个写入器」。
    这不是洁癖：两个函数写 `rules[].impl` 意味着两条写路径可以各自并发地改同一份
    权威数据，而**谁最后写谁生效**——后写者不需要知道前写者加了什么。分成两个入口时，
    「实现集变短」不会被任何一处察觉；合成一个入口后，并集语义由入口自己保证。
    （入口若只能全量写，追加就必须在外部手拼——那是把保证挪到了没有门禁的地方。）
    """
    root = Path(root)
    if not rid or any("\u4e00" <= c <= "\u9fff" for c in rid):
        raise SystemExit("规则 id 不得含中文：id 是解析锚点，名字才是中文（%r）" % rid)
    impl = [x for x in (impl or []) if x]
    crit = _crit(root)
    bad = [x for x in impl
           if x not in crit and not (".py#" in x and (ENG / "scripts" / x.split("#")[0]).exists())]
    if bad:
        raise SystemExit("impl 指向不存在的实现：%s（母规则不得自述有实现）" % bad)
    p = root / RULES_REL
    d = _load(p, {}) or {"schema": {"required": ["id", "name", "law", "impl"]},
                         "role": "authoritative", "rules": []}
    rs = d.setdefault("rules", [])

    if append:
        if not impl:
            raise SystemExit("append 模式需 impl")
        tgt = next((r for r in rs if r.get("id") == rid), None)
        if tgt is None:
            raise SystemExit("append：规则 %s 不存在（先 add_rule 登记）" % rid)
        cur = list(tgt.get("impl") or [])
        new = [x for x in impl if x not in cur]
        if not new:
            print("规则 %s impl 已含 %s（幂等，无变更）" % (rid, impl))
            return
        tgt["impl"] = cur + new
        tgt.setdefault("impl_added", []).append({"by": note or "registry", "items": new})
        _save(p, d)
        print("规则 %s impl %d→%d：+%s" % (rid, len(cur), len(tgt["impl"]), new))
        return

    if not name or not law:
        raise SystemExit("规则须有 name 与 law")
    if not impl:
        raise SystemExit("impl 为空：无实现的母规则只能登记为 gap，不能算落地")
    d.setdefault("schema", {})["required"] = ["id", "name", "law", "impl"]
    d["role"] = "authoritative"
    for r in rs:
        if r.get("id") == rid:
            r.update({"name": name, "law": law, "impl": impl,
                      "impl_by": note or "registry:R159", "status": "implemented"})
            _save(p, d)
            print("已更新规则 %s（impl %d 条）" % (rid, len(impl)))
            return
    rs.append({"id": rid, "name": name, "law": law, "impl": impl,
               "impl_by": note or "registry:R159", "status": "implemented"})
    _save(p, d)
    print("已登记规则 %s → impl %s" % (rid, impl))


def _edit_stores(root, mutate):
    """`.stores.json` 的**唯一写入口**。各操作（登记角色/申报写入器/退役）都走它。

    R161 修正：set_store / add_writer / remove_writer 原先各自 `_load → 改 → _save`，
    三个函数都写 `stores` 字段 → WO 判据判「两个入口写同一字段＝真双源」。
    这不是判据过敏：三条写路径可以并发改同一份权威数据，谁最后写谁生效。
    把「改」抽成闭包、把「落盘」收敛到一处后，写入器只有一个，
    而各操作的语义差异留在闭包里——**语义可分化，落盘不可分化**。
    """
    p = Path(root) / STORES_REL
    d = _load(p, {}) or {"role": "authoritative", "stores": {}}
    d["role"] = "authoritative"
    out = mutate(d)
    _save(p, d)
    return out


def set_store(root, src, role, fields=None, why="", manual_by=""):
    """登记一个真相源的角色与必填字段。"""
    root = Path(root)
    if role not in ROLE_OK:
        raise SystemExit("角色非法：%s（须 %s 之一）" % (role, sorted(ROLE_OK)))
    if not (root / src).exists():
        raise SystemExit("源不存在：%s（登记空气等于给不存在的表发合规证）" % src)
    if role in ("authoritative", "ledger") and not fields:
        raise SystemExit("authoritative/ledger 必须给 fields（进了入口也填不全等于没入口）")
    if role == "config" and not why:
        raise SystemExit("config 必须给 why（禁程序写入是设计决定，须说明）")
    if role == "manual" and not manual_by:
        raise SystemExit("manual 必须给 manual_by（人工权威须有出处：谁在改、凭什么改）")

    def _m(d):
        st = d.setdefault("stores", {})
        # 更新语义＝合并，不是替换（R160 修正）。原实现 `st[src] = rec` 会把已申报的
        # writers / added_at 一起抹掉——登记一次角色就把"谁在写"抹成空，
        # 等于登记动作自己销毁被登记的信息。这是"写入口"自身的写缺陷。
        rec = dict(st.get(src) or {})
        rec["role"] = role
        if fields:
            rec["fields"] = [x for x in fields if x]
        if why:
            rec["why" if role != "config" else "why_no_fields"] = why
        if manual_by:
            rec["manual_by"] = manual_by
        st[src] = rec
        return st[src]

    _edit_stores(root, _m)
    print("已登记 %s → %s" % (src, role))


def mark_baseline(root, srcs, note=""):
    """把源登记为**基线**（已目检确认干净的存量），此后新增源不再借用存量豁免。

    为什么需要：判据曾把"新增"写成 `added_at == "R159"` —— 一个轮次字面量。
    后果是 R159 之后任何新源都自动算"存量"、只报 WARN，等于给所有未来缺陷发了
    永久宽免（本轮实测：新增一条无写入器的 authoritative 源，门禁 exit=0）。
    **白名单必须由干净产物反向登记**，不能由"它存在过"自封。
    """
    root = Path(root)

    def _m(d):
        st = d.setdefault("stores", {})
        n = 0
        for src in srcs:
            if src in st:
                st[src]["baseline"] = True
                if note:
                    st[src]["baseline_by"] = note
                n += 1
        return n

    return _edit_stores(root, _m)


def add_writer(root, src, writer, fields, note=""):
    """申报一个真相源的写入器（`writers` 字段的唯一写入口）。

    为什么需要它：`check_write_points` 判"每个受管源要有唯一写入器"，但**申报写入器
    这件事本身没有入口**——只能手改 .stores.json。于是"无写入器的源"这个数里，
    有一部分不是没人写，而是没人能合法地把它写进来（R159 实测 10 个存量源无声明）。
    判据与入口之间的这个缺口，正是"义务无处可挂"的结构性成因。

    writer 须是**可解析的现有实现**（脚本.py#函数）：申报一个不存在的写入器，
    等于给"受管"盖章。同一源允许多条 writer 登记（多写入器是缺陷，但必须**可见**，
    不可见的重复写入才是绕过）。
    """
    root = Path(root)
    if src not in {k for k in ((_load(root / STORES_REL, {}) or {}).get("stores") or {})}:
        raise SystemExit("源未登记角色：%s（先 set_store，再申报写入器）" % src)
    if "#" not in writer:
        raise SystemExit("writer 须形如 脚本.py#函数 或 #模块：%r（否则无法判它是否真在写）" % writer)
    f, fn = writer.split("#", 1)
    cand = root / f
    if not cand.is_file():
        cand = ENG / "scripts" / f
    if f and not cand.is_file():
        raise SystemExit("writer 指向不存在的脚本：%s" % f)
    if not _has_func(cand, fn):
        raise SystemExit("writer 指向脚本里不存在的函数：%s#%s（申报空气等于给受管盖章）"
                         % (f, fn))

    def _m(d):
        rec = d["stores"][src]
        w = rec.setdefault("writers", {})
        w[writer] = [x for x in (fields or []) if x] or w.get(writer) or []
        if note:
            rec["writers_by"] = note
        return len(w)

    n = _edit_stores(root, _m)
    return {"src": src, "writer": writer, "n_writers": n}


def _has_func(py: Path, fn: str) -> bool:
    """脚本里是否真有这个函数。R161 补：原校验只查脚本存在，于是
    `registry.py#append_rule_impl` 在函数被合并删除后仍可申报——**申报空气**。"""
    import ast as _ast
    try:
        tree = _ast.parse(py.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return False
    return any(isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef))
               and n.name == fn for n in _ast.walk(tree))


def remove_writer(root, src, writer, why=""):
    """让一个写入器申报退役（幂等）。

    为什么必须有："写入器申报"本身是 append-only 的，那条便只会变长。合并写入口时
    （R161 把 append_rule_impl 并进 add_rule），旧申报留着就变成「申报了两个写入器、
    实际只有一个」——申报比实际多，与申报比实际少一样是失真，且它会让「多写入器」
    这个缺陷指标永久污染、永远降不下来。**退役没有入口，就等于旧申报不能死。**
    """
    root = Path(root)
    if not (_load(root / STORES_REL, {}) or {}).get("stores", {}).get(src):
        raise SystemExit("源未登记：%s" % src)

    def _m(d):
        rec = d["stores"][src]
        w = rec.get("writers") or {}
        if writer not in w:
            return None
        gone = w.pop(writer)
        rec.setdefault("writers_retired", []).append(
            {"writer": writer, "fields": gone, "why": why or "registry", "by": "R161"})
        return len(w)

    n = _edit_stores(root, _m)
    if n is None:
        print("写入器 %s 未申报于 %s（幂等，无变更）" % (writer, src))
    else:
        print("已退役 %s → %s（余 %d 个写入器）" % (src, writer, n))


def set_declared_cell(root, family, cell, why):
    """修正族的手填格声明（`cell_declared` 的唯一写入口）。

    为什么"改声明"也需要入口与理由：declared 与实现不符时，最省事的做法是把它改成
    实现值——但那正好消灭了唯一的证据（声明与实现曾经错位）。故要求：
      ① 新值必须是**成员实际所在格之一**（否则换了个地方继续当装饰品）；
      ② 旧值必留 `cell_declared_legacy`；
      ③ 必须写 why（为什么旧声明错、凭什么新声明对）。
    这是"修正错误声明"，与"改到不红"的区别只在这三件是否留下。
    """
    root = Path(root)
    p = root / MAP_REL
    d = _load(p, {}) or {"entries": []}
    idx = (_load(root / IDX_REL, {}) or {}).get("criteria") or {}
    for e in d.get("entries") or []:
        if e.get("family") != family:
            continue
        cells = {tuple((idx.get(m) or {}).get("cell") or []) for m in (e.get("members") or [])}
        cells = {c for c in cells if len(c) == 2}
        if tuple(cell) not in cells:
            raise SystemExit("新声明 %s 不是任何成员的实际格 %s——改了还是装饰品"
                             % (cell, [list(c) for c in cells]))
        if not why:
            raise SystemExit("修正声明必须写 why（否则等同改到不红）")
        old = e.get("cell_declared") or e.get("cell") or []
        if list(old) != list(cell):
            e["cell_declared_legacy"] = old
        e["cell_declared"] = list(cell)
        e["cell_by"] = "human:R160（%s）" % why
        _save(p, d)
        return {"family": family, "old": old, "new": list(cell), "why": why}
    raise SystemExit("族不存在：%s" % family)


def add_object(root, name):
    """登记一个对象类（index.objects 取值域的唯一写入口）。

    R162：objects 此前只有 FACT/OBJ/LEDGER/CAPACITY/ALLOC/SIGNOFF/CRITERION
    七个**认知治理对象**——没有一个是「被审计的工程产物」。后果是判据格位
    里根本不存在「交付物」这一维，任何想审工程产物的判据只能落在 CRITERION
    格里冒充元判据（DG 实测元层占比 99%）。这是「插件名是工程产物审计、
    实现只审认知载体」的坐标层成因。

    加对象不改既有 cell 的合法性（objects 是集合，扩容不使旧值非法），
    故风险只在检索面：格坐标变多，已有族的 cell 派生不受影响。
    """
    root = Path(root)
    p = root / IDX_REL
    d = _load(p, {}) or {}
    objs = d.setdefault("objects", [])
    if name in objs:
        return {"object": name, "already": True}
    objs.append(name)
    _save(p, d)
    return {"object": name, "already": False}


def add_operator(root, kind, name, desc="", impl=None, note="", status="declared"):
    """算子元机制的准入入口（R276）：operators.{relation|object|composite} 的唯一写入口。

    为什么需要：R275 查出 operators 与 relations/objects 枚举双源漂移（relation 缺
    ORDER / object 缺 3 类），且**没有登记入口**——加算子只能手改 authoritative json。
    第一性上「算子」是判据本体表的一等公民（cell[0]×cell[1] 的维度值域），
    它必须与 rules/stores 一样有唯一写入口 + 字段校验，否则「算子有声明」建在流沙上。

    准入规则（fail-closed）：
      - kind ∈ relation/object/composite；
      - relation 算子名须在 relations 枚举内（或同时扩枚举？不：枚举是 ontology，
        先扩 objects/relations 是另一入口；此处只收 已枚举 的）；
      - composite 形如 R1∘R2 或 R1xR2（须两关系皆在 relation 内）；声明 composite 必须有
        承载证据（impl 指针 或 承载判据数≥阈值）——空声明＝空话。
      - relation/object 算子必须给非空语义描述（算子名是语义标签，不是标签字）。
    幂等：同名同 kind 已存在 → 更新 desc/impl。
    """
    root = Path(root)
    kind = (kind or "").strip()
    name = (name or "").strip()
    if kind not in ("relation", "object", "composite"):
        raise SystemExit("算子 kind 只接受 relation/object/composite：%r" % kind)
    if not name:
        raise SystemExit("算子名不得为空")
    p = root / IDX_REL
    d = _load(p, {}) or {}
    ops = d.setdefault("operators", {})
    grp = ops.setdefault(kind, {})
    if kind == "relation":
        rels = set(d.get("relations") or [])
        if name not in rels:
            raise SystemExit("relation 算子 %r 不在 relations 枚举（先扩 relations 或拼错）" % name)
        if not desc:
            raise SystemExit("relation 算子须给语义描述（算子名是语义标签不是标签字）")
        ops.setdefault("relation", {})[name] = desc
    elif kind == "object":
        objs = set(d.get("objects") or [])
        if name not in objs:
            raise SystemExit("object 算子 %r 不在 objects 枚举" % name)
        if not desc:
            raise SystemExit("object 算子须给语义描述")
        ops.setdefault("object", {})[name] = desc
    else:  # composite
        parts = re.split(r"[∘×xX]", name)
        if len(parts) != 2 or not all(x.strip() in (ops.get("relation") or {}) for x in parts):
            raise SystemExit("composite 须形如 R1∘R2 且两关系皆已声明：%r" % name)
        if not impl and not desc:
            raise SystemExit("composite 须给 desc（承载语义）或 impl（实现指针）")
        ops.setdefault("composite", {})[name] = desc or ("复合算子 %s（impl=%s）" % (name, impl))
    ops.setdefault("declared_by", "registry.add_operator")
    _save(p, d)
    return {"kind": kind, "name": name, "declared": True}


def add_criterion(root, name, cell, desc, scope, quantum="structure", note="",
                  universe=None, applies_to=None, rename_from=None):
    """登记一条判据（criteria-index 的唯一写入口）。

    为什么必须有入口：这张表被七个判据当解析目标（CT 判分类学、ML 判成员、MA 判归属、
    LF/OI 判落位与出处、SC 判射程、SV 判形状）。此前它**没有登记入口**——判据函数
    写在 gate 里、索引里手工补一行。后果是 R160 实测：新判据 check_mech_attribution
    已在主流程被显式调用，但索引里没有它，CT 立刻报「1 条判据未归入(对象×关系)单元」
    并硬判红。**"凭空造判据"（Q5）的一半成因不是没人想登记，是没有可登记的入口。**

    判据量＝登记后能否被判据体系消费：
      ① name 唯一（重名＝两个实现争一个解析目标）
      ② cell 必须是取值域内的 (对象, 关系) 二元组（否则 CT 判孤儿）
      ③ desc/scope 非空（没有 scope 的判据扫什么由调用方定＝在场依赖）
      ④ quantum 在 quantum_domain 内（判据量类型不自报＝不知道它在测哪一维）

    `applies_to`（R162 新增）：该判据审的是**谁**——engine / state / target 的列表。
    缺省 None = 未声明作用域 = **不适用于被审计项目**（target 模式不跑它）。
    保守缺省的理由见 target_audit 文档头：未声明即全跑，会让本仓历史判据去审
    陌生人只有 src/app.py 的项目，产出 39 项「你还没写我的历史」。
    """
    root = Path(root)
    p = root / IDX_REL
    d = _load(p, {}) or {"criteria": {}}
    crit = d.setdefault("criteria", {})
    # R163：`rename_from` —— 键名即身份，改名是登记的一种形态，不是第二种写出器。
    # 为什么必须走入口而不是手工改 JSON：这张表有 5 个申报写入器，手工改＝绕过
    # （WO 判据会抓）；而"键名写错了"这件事的修法只能是**改名**，不是"再登记一次"
    # （同名冲突）也不是"删了重来"（丢历史字段）。
    # 实例：R162 把 target_audit.py 的两条判据按裸名登记，CT 判 stale——
    # gate 内用裸名、其它文件须 `file#fn`（R155 已定的规矩，登记时没遵守）。
    renamed = None
    if rename_from:
        if rename_from not in crit:
            raise SystemExit("rename_from 不存在：%s" % rename_from)
        if name in crit:
            raise SystemExit("目标名已存在：%s（改名会覆盖已有判据）" % name)
        crit[name] = crit.pop(rename_from)
        renamed = rename_from
    if name in crit and not renamed:
        raise SystemExit("判据名已存在：%s（重名＝两个实现争一个解析目标）" % name)
    objs, rels = set(d.get("objects") or []), set(d.get("relations") or [])
    if renamed:
        # 纯改名：保留旧条目的一切字段（quantum_by/derived_by/universe/applies_to
        # 都是登记时的事实，改名不该把它们重置成默认值），只更新 alias。
        crit[name]["alias"] = name
        crit[name].setdefault("renamed_from", []).append(renamed)
        _save(p, d)
        return {"name": name, "renamed_from": renamed,
                "cell": crit[name].get("cell")}
    if not (isinstance(cell, (list, tuple)) and len(cell) == 2):
        raise SystemExit("cell 须为二元组 (对象, 关系)：%r（否则 CT 判孤儿）" % (cell,))
    if objs and rels and (cell[0] not in objs or cell[1] not in rels):
        raise SystemExit("cell %r 不在取值域 objects×relations 内" % (cell,))
    if not desc:
        raise SystemExit("desc 不得为空（判据要说清它在测什么量）")
    if not scope:
        raise SystemExit("scope 不得为空（射程无载体＝由调用方保证＝在场依赖）")
    qd = (d.get("quantum_domain") or {}).get("enum") or []
    if qd and quantum not in qd:
        raise SystemExit("quantum=%r 不在取值域 %s" % (quantum, qd))
    crit[name] = {
        "alias": name, "desc": desc, "cell": list(cell),
        "quantum": quantum,
        "quantum_by": "registry:R160（登记时自报，judge_quantum 复检）",
        "scope": scope,
        "value": "tuple3",
        "derived_by": note or "R160",
        "universe": universe or {"kind": "declared", "role": "required",
                                 "why": "全集由 scope 声明；未声明只报缺口，不自定"},
    }
    if applies_to:
        crit[name]["applies_to"] = list(applies_to)
    _save(p, d)
    return {"name": name, "cell": list(cell), "quantum": quantum,
            "applies_to": list(applies_to) if applies_to else None}


def sync_universe(root, name, universe, by="measured:scope_check"):
    """刷新某判据的 `universe`（**派生字段的更新入口**，不是第二写入器）。

    分工：`kind`（全集从哪来）是**可测的**——AST 扫描位能直接查出 derived/delegated/
    declared/param；`role`（声称覆盖？还是只查必含？）才是**人的裁定**，因为代码里
    不可区分。可测的东西由人抄写，必然漂移：R166 实测 24 条声明 kind 与实测不符，
    而那些「不符」不是判据坏了，是**声明落后于代码**。

    故本入口只刷新 kind 与它的依据，role / why / scope_note 原样保留，
    并留 `universe_history`（谁在何时把它从什么改成什么），避免"静默改声明"。
    """
    root = Path(root)
    p = root / IDX_REL
    d = _load(p, {}) or {"criteria": {}}
    c = (d.get("criteria") or {}).get(name)
    if not c:
        raise SystemExit("判据不存在：%s" % name)
    old_u = dict(c.get("universe") or {})
    new_u = dict(old_u)
    new_u.update(universe or {})
    if new_u == old_u:
        return {"name": name, "changed": False}
    new_u["kind_by"] = by
    c["universe"] = new_u
    c.setdefault("universe_history", []).append({
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "by": by, "from": old_u, "to": new_u,
    })
    _save(p, d)
    return {"name": name, "changed": True, "from": old_u, "to": new_u}


def _cli():
    ap = argparse.ArgumentParser(description="规则/真相源元信息登记入口")
    ap.add_argument("--root", default=".")
    ap.add_argument("--add-rule")
    ap.add_argument("--add-criterion", metavar="NAME",
                    help="登记一条判据到 criteria-index（唯一写入口；取代手工改 JSON）")
    ap.add_argument("--name")
    # R189：判据登记字段。此前 add_criterion 已实现却未挂 CLI（A2 入口已建门牌未挂），
    # 于是"新增判据"只能手工改 authoritative JSON——实测手工写错嵌套层与括号、
    # JSON 破坏：缺陷量是"登记动作可复算"，不是"函数有没有"。把已实现的入口暴露出来。
    ap.add_argument("--cell", help="判据单元，逗号分隔：对象,关系（如 CRITERION,REFER）")
    ap.add_argument("--desc", default="")
    ap.add_argument("--scope", default="")
    ap.add_argument("--quantum", default="structure")
    ap.add_argument("--universe", help="内联 JSON：universe 声明（kind/role/why/delegated_by）")
    ap.add_argument("--applies-to", help="逗号分隔：engine,state,target")
    ap.add_argument("--rename-from", help="判据改名（键名＝身份，改名走入口不是手改）")
    # R190：add_writer 同 add_criterion——已实现却没挂 CLI，于是"把派生器登记为
    # 合法写入器"只能手改 .stores.json（而它是 authoritative）。兑现入口，不新增实现。
    ap.add_argument("--add-writer", help="登记写入器，格式：源|写入器|字段1,字段2（幂等）")
    ap.add_argument("--derive", action="store_true",
                    help="add-criterion 后自动调 criteria_meta.backfill 补可派生字段")
    ap.add_argument("--law")
    ap.add_argument("--impl", help="逗号分隔：判据名或 脚本.py#函数")
    ap.add_argument("--note", default="")
    ap.add_argument("--store")
    ap.add_argument("--role")
    ap.add_argument("--fields", help="逗号分隔")
    ap.add_argument("--why", default="")
    ap.add_argument("--add-family", help="族登记 JSON（内联或文件路径）")
    ap.add_argument("--add-aliases", help="给既有族补别名：族id|别名1,别名2（R42 meta_gap 补盲区用）")
    ap.add_argument("--add-operator", metavar="KIND|NAME",
                    help="R276 算子准入：relation|NAME、object|NAME 或 composite|R1∘R2")
    ap.add_argument("--op-desc", default="", help="算子语义描述（--add-operator 用）")
    ap.add_argument("--op-impl", default="", help="composite 的实现指针（可选）")
    a = ap.parse_args()
    if a.add_rule:
        add_rule(a.root, a.add_rule, a.name, a.law,
                 [x.strip() for x in (a.impl or "").split(",") if x.strip()], a.note)
    elif a.add_criterion:
        # R189：把已实现的 add_criterion 暴露为 CLI。此前它只在 .stores.json 里
        # 声明为 criteria 字段的唯一写入器，CLI 却没挂——等于"入口建了、门牌没挂"，
        # 使用者只能手改 authoritative JSON（本轮实测手改写错嵌套层 + 多留括号）。
        if not a.cell:
            raise SystemExit("新增判据须 --cell 对象,关系（CT 判分类学要求二元组）")
        cell = tuple(x.strip() for x in a.cell.split(","))
        universe = json.loads(a.universe) if a.universe else None
        applies = [x.strip() for x in (a.applies_to or "").split(",") if x.strip()] or None
        r = add_criterion(a.root, a.add_criterion, cell, a.desc or "", a.scope or "",
                          quantum=a.quantum or "structure", note=a.note or "R189",
                          universe=universe, applies_to=applies,
                          rename_from=a.rename_from)
        print("已登记判据 %s → cell=%s applies_to=%s" %
              (r["name"], r["cell"], r.get("applies_to")))
        if a.derive:
            # 登记后自动派生：调已实现的 criteria_meta.backfill，而不是另写一套字段补全。
            # 这样新判据的 born_from/guard/method 当场补齐，不再等下一轮人工跑回填。
            import criteria_meta as _CM
            changed = _CM.backfill(dry=False)
            print("自动派生 %d 字段（criteria_meta.backfill）：%s" %
                  (len(changed), ", ".join("%s.%s" % (n, f)
                                           for n, f, _v, _b in changed[:8])))
    elif a.add_operator:
        if "|" not in a.add_operator:
            raise SystemExit("--add-operator 格式：KIND|NAME")
        _k, _n = a.add_operator.split("|", 1)
        _r = add_operator(a.root, _k.strip(), _n.strip(), desc=a.op_desc or "",
                          impl=a.op_impl or "" or None, note="R276")
        print("已登记算子 %s → %s" % (_r["kind"], _r["name"]))
    elif a.add_writer:
        # R190：写入器登记入口兑现。criteria_meta#backfill 已在写 criteria 的
        # born_from/guard/method 等字段，却没在 .stores.json 声明——WO 判据此为
        # 「未申报写入器」。经此入口登记，账实相符，不是新增第二个写入器。
        parts = a.add_writer.split("|")
        if len(parts) != 3:
            raise SystemExit("--add-writer 格式：源|写入器|字段1,字段2")
        src, writer, fields = parts[0].strip(), parts[1].strip(), [
            x.strip() for x in parts[2].split(",") if x.strip()]
        r = add_writer(a.root, src, writer, fields, note="R190:兑现已实现入口")
        print("已登记写入器 %s → %s 字段 %s（该源现有 %d 个写入器）" %
              (writer, src, fields, r["n_writers"]))
    elif a.store:
        set_store(a.root, a.store, a.role,
                  [x.strip() for x in (a.fields or "").split(",") if x.strip()], a.why)
    elif a.add_family:
        raw = a.add_family
        if raw.endswith(".json") and Path(raw).is_file():
            spec = json.loads(Path(raw).read_text(encoding="utf-8"))
        else:
            spec = json.loads(raw)
        print(json.dumps(add_family(a.root, spec), ensure_ascii=False))
    elif a.add_aliases:
        parts = a.add_aliases.split("|")
        if len(parts) != 2:
            raise SystemExit("--add-aliases 格式：族id|别名1,别名2")
        al = [x.strip() for x in parts[1].split(",") if x.strip()]
        print(json.dumps(add_aliases(a.root, parts[0].strip(), al, a.why), ensure_ascii=False))
    else:
        raise SystemExit("需 --add-rule / --store / --add-family")


if __name__ == "__main__":
    _cli()
