#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rulings · 治理裁定的载体（R179）。

## 第一性：裁定为什么会「一直要人重裁」

裁定 = 在若干可选动作中选一个并承担后果。它的失效形态不是「选错」，是**没有载体**：

| 缺了什么 | 会怎样 | 观测到的形态 |
|---|---|---|
| 裁定只在对话里 | 会话结束即失联 | 同一项被下一轮重新问（伪阻断循环） |
| 没有回退路径 | 「我先替你定了」变成不可撤销 | 人不敢放手，凡事都要先确认 |
| 没有失效条件 | 裁定变成永久豁免（R135 同族） | 「将来再议」= 永远不议 |
| 没有依据锚 | 三个月后没人知道为什么这么定 | 依据腐化后无人敢推翻 |
| 没有单源 | 两个 active 裁定并存 | 判据同时按两种口径跑，读数互相矛盾 |

**注意第五条**：这不是新问题，是 M-87/M-88 的同族——同一对象被两个源描述。
迁移裁定表（`.game-migration-map.json` 的 `decisions`）已证明「裁定有表」可行，
本模块只是把它推广到**技能自身的治理裁定**，而不是再发明一套。

## 六条判据（每条对应的都是「裁定的失效形态」，不是「字段齐不齐」）

| 判据 | 物理量 | 抓什么 |
|---|---|---|
| RV1 | `revert` 能否**解析到存在的目标** | 「可回退」只是承诺——真需要回退时找不到位置 |
| RV2 | `revisit_if` 能否**被机读为可观测条件** | 「将来再议」是永久豁免；须落到 `check:` / `cmd:` |
| RV3 | `expires` 存在且未过 | 无期限裁定永不复查 |
| RV4 | `evidence` 含**可复算锚** | 纯论断无法复核，等于「我说了算」 |
| RV5 | 同一 `obj` 的 active 计数 = 1 | 两个裁定并存，口径互斥 |
| RV6 | `superseded_by` 指向存在的裁定 | 被推翻的裁定不留去向，历史断链 |

RV1 是最要紧的一条：**它是「助手可否自主推进」的机检形态**。若每条 `by=assistant`
的裁定都能被一行命令回退，那「先做后报」就是安全的；反之，要求请示才对。
故本模块的输出面 `--mine` 就是「我替你定了哪些事」的可枚举清单。

## R180：为什么「未决」会成为垃圾桶

R179 建了载体，却立刻暴露出下一个缺陷：三条裁定都被登记成 `pending/decide_by=user`。
表面理由是「须人定」，实际理由是**我没有先做派生**。载体修好了，判决权却仍在默认值上
滑向「问人」——因为本模块只问「你是谁定的」，没问「**这件事到底能不能被派生**」。

第一性：人的时间只应花在**不可派生**的地方。可派生却去问人，是把活推回去（伪阻断）。
故裁定必须带 `cls`，分类即判据：

| cls | 含义 | 允许 pending？ | 逾期怎么办 |
|---|---|---|---|
| `derivable` | 判据/源码/实测当场可判 | **否**（缺派生才挂未决） | — |
| `measurable` | 需先建观测面/实验才能判 | 否（裁定内容就是「先建观测」） | — |
| `external_spec` | 依赖外部规格（预算数、法条、甲方要求） | 是 | 按 `default_at_expiry` 生效 |
| `value_tradeoff` | 影响面大且不可逆，须价值取舍 | 是 | 按 `default_at_expiry` 生效 |

**「不允许决策悬而未决」的机检形态不是「禁止 pending」**（那会逼人草率定），
而是：pending 必须有 `default_at_expiry`，**过期后口径自动取默认值**，
人若不同意须显式改表。于是「悬」这个状态在语义上消失——口径永远有值，
而「人是否确认过」被诚实地标为「否（按默认生效）」。

## 与「不造假达标」的关系

`decision` 的取值必须在 `obj` 的 `allowed` 里，`default_at_expiry` 同理——但 `allowed`
由**人**在登记时写死，不由本轮实测派生。若从实测派生，「声明是否等于实测」会退化成恒真
（R176 的教训）。默认值不属于「实测」，它是**预先声明的兜底口径**，故可机检其合法性，
但不能机检其正确性。
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths as _pp  # noqa: E402

TABLE = ".rulings.json"
BY = ("user", "assistant")
# `pending` 不是「没想好」，是**显式承认未决**：它有裁定时限、有裁定人、到期即红。
# 若只允许记「已定」，那「未决」只能留在对话里——正好绕回本模块要解决的那件事。
STATE = ("pending", "active", "superseded", "expired", "reverted")

# 最大期限：24 个月。超过即「事实上无期限」——与 R135「无期限挂账=永久豁免」同族。
MAX_DAYS = 731

# 决策分类（R180）：判「这件事能不能被派生」，而不是判「谁有权定」。
# 前两类不许挂 pending；后两类允许，但必须带 default_at_expiry。
CLS = ("derivable", "measurable", "external_spec", "value_tradeoff")
PENDABLE = ("external_spec", "value_tradeoff")

# 哨兵：区分「没传参」（→ 读盘）与「显式无表」（→ 报 missing）。
# 用 None 兼作两者会让 `audit_all(None)` 去读真盘，把「表缺失」这一状态掩盖掉——
# 自证当场抓到：表建好之后，测「缺失须报 missing」的用例反而假红。
_UNSET = object()

# evidence 的可复算锚。纯论断（「实测表明…」）不命中任何一条 ⇒ broken。
_ANCHOR = re.compile(
    r"(?:R\d{2,3}"                      # 轮次号
    r"|[HMNCR]-\d{3,4}"                # 台账编号
    r"|check_[a-z_]+"                    # 判据名
    r"|cmd:\s*\S+"                       # 可运行命令
    r"|[\w./\\-]+\.(?:py|md|json|txt):\d+"   # 文件:行
    r"|\d+\s*(?:条|个|处|B|%|族|例|文件|判据))"
)

# revert 的可执行形态只接受两种：
#   ① `<文件>:<锚点>`    —— 定位到改哪一处
#   ② `cmd: python scripts/<存在的脚本>.py ...` —— 可复算（脚本自身的副作用由脚本负责）
# 不接受 git/裸 shell：`git reset --hard` 是回退也是毁坏，「可回退」不得比原动作更危险。
# R181 修：原字符类是 `[\w./\\-]+`，而 `\w` 不含中文标点——`57-集合量与基数·
# 读数守卫.md` 里的间隔号 `·` 让整条 revert 被判「非文件:锚点形态」，
# 于是**只要回退目标指向那篇文档就永远判红**。判据的射程被字符类悄悄削掉，
# 报出来的却是"你写错了"。改为「到第一个冒号为止、必须以 .md/.py/.json 结尾」：
# 文件名不含冒号（Windows 硬约束），这条断言比白名单更接近真实约束。
_REVERT_FILE = re.compile(r"^([^:\n]+\.(?:py|md|json)):(.+)$")
_DANGER = ("rm ", "rmtree", "unlink", "shutil", "os.system", "subprocess",
           "--force", "reset --hard", ">|", "&&", ";", "`", "$(")


def _table_path():
    return _pp.eng("archive", TABLE)


def load():
    """读裁定表。缺失返回 None（→ 调用方须判 fail-closed，不得当空表通过）。"""
    p = _table_path()
    try:
        with io.open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("rulings"), dict):
        return None
    return d


def _today():
    return _dt.date.today()


def _parse_date(s):
    try:
        return _dt.datetime.strptime(str(s), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _resolve_file_target(spec):
    """`revert` 的 `<文件>:<锚点>` 形态能否落到真实位置。返回 (ok, why)。"""
    m = _REVERT_FILE.match(str(spec or "").strip())
    if not m:
        return False, "非「文件:锚点」形态"
    fname, anchor = m.group(1), m.group(2).strip()
    if not anchor:
        return False, "锚点为空"
    # 引擎资产只从引擎解析（R129 的教训：不得用 target 拼引擎路径）
    # 候选根须覆盖三作用域：引擎裁定指向引擎资产，项目裁定指向 state（队列/台账）。
    # 只查引擎会让「回退指向本项目数据」的裁定在自用形态下假红、在分发形态下真红。
    roots, seen = [], set()
    for b in (_pp.ENGINE_ROOT, _pp.ENGINE_ROOT / "scripts",
              _pp.ENGINE_ROOT / "references", _pp.ENGINE_ROOT / "archive",
              _pp.state(), _pp.state() / "references", _pp.state() / "archive"):
        if str(b) not in seen:
            seen.add(str(b))
            roots.append(b)
    for base in roots:
        p = base / fname
        if p.is_file():
            try:
                txt = io.open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            # 锚点 = 该文件里真实出现的片段（函数名/行内容）。不做模糊匹配。
            if anchor.split("(")[0].strip() in txt:
                return True, ""
            return False, "锚点 %r 在 %s 中不存在" % (anchor[:30], fname)
    return False, "文件 %s 不存在" % fname


def _revert_ok(spec):
    s = str(spec or "").strip()
    if not s:
        return False, "revert 为空"
    if s.lower().startswith("cmd:"):
        body = s[4:].strip()
        if not body:
            return False, "cmd: 后无命令"
        for bad in _DANGER:
            if bad in body:
                return False, "命令含危险片段 %r（回退不得比原动作更危险）" % bad
        argv = body.split()
        head = argv[0].rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if not head.startswith("python"):
            return False, "只接受 python 脚本形态，实得 %r" % head
        # 必须指向引擎内真实存在的脚本：否则「可复算」无从复算。
        if len(argv) < 2:
            return False, "缺脚本路径（须 python scripts/<名>.py）"
        cand = argv[1]
        for base in (_pp.ENGINE_ROOT, _pp.ENGINE_ROOT / "scripts"):
            if (base / cand).is_file():
                return True, ""
        if (Path(cand)).is_file():
            return True, ""
        return False, "脚本 %r 不存在，回退无从复算" % cand
    return _resolve_file_target(s)


def _revisit_ok(spec):
    """`revisit_if` 必须是可观测条件：`check:<判据名>` 或 `cmd:<命令>`。"""
    s = str(spec or "").strip()
    if not s:
        return False, "revisit_if 为空（「将来再议」= 永久豁免）"
    low = s.lower()
    if low.startswith("cmd:"):
        return (True, "") if len(s) > 5 else (False, "cmd: 后无命令")
    if low.startswith("check:"):
        # 判据名取到第一个空白或 `/` 为止：`check:check_specimens 连续 3 轮无失败`
        # 里的阈值是**给人读的解释**，机器只需确认「产该观测的判据真实存在」。
        # 若按整串查名，合法写法会被判坏——自证当场抓到过这一条。
        name = re.split(r"[\s/（(]", s[6:].strip(), maxsplit=1)[0]
        if not name:
            return False, "check: 后无判据名"
        # 判据是否真实存在：criteria-index 或门禁源码二选一
        idx = _pp.eng("archive", ".criteria-index.json")
        try:
            with io.open(idx, encoding="utf-8") as fh:
                names = set((json.load(fh).get("criteria") or {}).keys())
        except (OSError, ValueError):
            names = set()
        if name in names:
            return True, ""
        try:
            src = io.open(_pp.eng("scripts", "cognition_gate.py"),
                          encoding="utf-8", errors="ignore").read()
        except OSError:
            src = ""
        if name in src:
            return True, ""
        return False, "判据 %r 既不在索引也不在门禁源码" % name
    return False, "须以 check:/cmd: 开头（纯文字条件不可观测）"


def _probe_ok(ev, revisit=None):
    """`derivable` 的机检形态：依据里必须有**现在就能重算**的锚。

    R 号/编号只是「当时看过」，不是「现在可复算」。一个声称「可派生」的裁定，
    若拿不出当场能跑的东西，那它就不是可派生，是**断言**——而断言恰恰是
    本模块要消灭的东西（「我说了算」）。
    """
    s = str(ev or "") + " " + str(revisit or "")
    m = re.search(r"cmd:\s*(\S.*)", s)
    if m:
        # 不能只看有没有写 `cmd:`——要问这条命令**跑得起来吗**。
        # 自证当场抓到过：`cmd: echo_hi.py` 也曾被当成可复算锚。
        ok, why = _revert_ok("cmd: " + m.group(1).strip())
        if ok:
            return True, ""
        return False, "cmd 锚不可执行：%s" % why
    # 裸判据名（check_xxx）也可：只要该判据真实存在，跑它就是复算。
    for m in re.finditer(r"\b(check_[a-z0-9_]+)\b", s):
        ok, _ = _revisit_ok("check:" + m.group(1))
        if ok:
            return True, ""
    return False, "derivable 的依据里没有可重算锚（须 cmd: 或存在于索引/门禁的 check_*）"


def _expired(r, today):
    exp = _parse_date((r or {}).get("expires"))
    return bool(exp and exp < today)


def effective(doc=_UNSET, today=None):
    """**当前实际生效的裁定**。这是「不允许悬而未决」的机检面。

    三种来源合一：active 直接生效；逾期 pending 按其 `default_at_expiry` 生效；
    其余（未到期 pending / superseded / reverted / 无默认的逾期）一律无生效值。
    `src` 如实区分「人定的」与「按默认生效的」——不许把后者写成前者。
    """
    today = today or _today()
    if doc is _UNSET:
        doc = load()
    doc = doc if isinstance(doc, dict) else {}
    out = {}
    for rid, r in sorted(((doc or {}).get("rulings") or {}).items()):
        r = r if isinstance(r, dict) else {}
        st = str(r.get("state") or "active")
        if st == "active":
            out[rid] = {"obj": r.get("obj"), "decision": r.get("decision"),
                        "src": "active", "by": r.get("by"), "expires": r.get("expires")}
        elif st == "pending" and _expired(r, today):
            d = r.get("default_at_expiry")
            if d:
                out[rid] = {"obj": r.get("obj"), "decision": d,
                            "src": "expired→default", "by": "default",
                            "expires": r.get("expires")}
    return out


def unsettled(doc, today=None):
    """逾期却**没有**生效口径的项：这才是「悬而未决」，其余都已有值。

    加上「可派生却挂未决」，就是本模块要消灭的两类残留。
    """
    today = today or _today()
    if doc is _UNSET:
        doc = load()
    R = (doc or {}).get("rulings") or {}
    no_default, misclassified = [], []
    for rid, r in sorted(R.items()):
        r = r if isinstance(r, dict) else {}
        st = str(r.get("state") or "active")
        if st != "pending":
            continue
        if str(r.get("cls") or "") not in PENDABLE:
            misclassified.append((rid, r.get("obj"), r.get("cls")))
        if _expired(r, today) and not r.get("default_at_expiry"):
            no_default.append((rid, r.get("obj"), r.get("expires")))
    return {"no_default": no_default, "misclassified": misclassified}


_IDS_CACHE = {}


def _known_cognition_ids(root=None):
    """仓里已知的认知 id 集合：A1-A8 律 / MM-xx 机制族 / 判据名。

    RV10 的 basis 必须落在这个集合里，防止把依据写成一句散文冒充 id。
    三源都可缺（打包/裁剪环境），缺源则该源不贡献 id——但已有源不得因此判通过。
    """
    base = Path(root) if root else _pp.ENGINE_ROOT
    if base in _IDS_CACHE:
        return _IDS_CACHE[base]
    ids = set()
    # 机制族
    try:
        _mm = json.loads((base / "archive" / ".mechanism-map.json").read_text(
            encoding="utf-8")) or {}
        for e in _mm.get("entries") or []:
            if e.get("id"):
                ids.add(str(e["id"]))
    except (OSError, ValueError):
        pass
    # 判据名
    try:
        _ci = json.loads((base / "archive" / ".criteria-index.json").read_text(
            encoding="utf-8")) or {}
        ids |= set((_ci.get("criteria") or {}).keys())
    except (OSError, ValueError):
        pass
    # 通用律编号（references/28 里的 A1..A8 标题）
    try:
        _txt = (base / "references" / "28-通用认知律.md").read_text(
            encoding="utf-8", errors="replace")
        ids |= set(re.findall(r"\*\*(A\d+)", _txt))
        ids |= set(re.findall(r"^#+\s*(A\d+)", _txt, re.M))
    except (OSError, ValueError):
        pass
    # 状态机对象 id：A4/A5 等律对象登记在 state.json 而非 references/28 标题里，
    # 若只从 28 收 id，"依据 A4"会被误判成凭空写。
    try:
        _st = json.loads((base / "state.json").read_text(encoding="utf-8")) or {}
        for o in _st.get("objects") or []:
            if o.get("id"):
                ids.add(str(o["id"]))
    except (OSError, ValueError):
        pass
    _IDS_CACHE[base] = ids
    return ids


def audit_one(rid, r, today=None):
    """单条裁定的九问。**纯函数**（除 revert 的文件存在性）。返回 broken 列表。"""
    today = today or _today()
    bad = []
    r = r if isinstance(r, dict) else {}
    st = str(r.get("state") or "active")
    pend = (st == "pending")

    # RV1 revert（所有状态都要——superseded 的旧裁定同样可能被回滚）。
    # pending 例外：还没定，无物可回滚；改为要求「谁在什么时候必须定」。
    if pend:
        if str(r.get("decide_by") or "") not in BY:
            bad.append("RV1b pending 缺 decide_by（未决也必须指定由谁定）")
    else:
        ok, why = _revert_ok(r.get("revert"))
        if not ok:
            bad.append("RV1 revert 不可解析：%s" % why)

    # RV2 失效条件
    ok, why = _revisit_ok(r.get("revisit_if"))
    if not ok:
        bad.append("RV2 revisit_if 不可观测：%s" % why)

    # RV3 期限
    exp = _parse_date(r.get("expires"))
    if exp is None:
        bad.append("RV3 expires 缺失或非 YYYY-MM-DD")
    else:
        if exp < today and st in ("active", "pending"):
            bad.append("RV3 已于 %s 过期而 state 仍为 %s——%s"
                       % (exp, st, "未决事项到期必须变成决定" if pend
                          else "过期裁定不得继续生效"))
        if (exp - today).days > MAX_DAYS:
            bad.append("RV3 expires 超过 %d 天（事实上无期限）" % MAX_DAYS)

    # RV4 依据锚
    ev = str(r.get("evidence") or "")
    if not ev.strip():
        bad.append("RV4 evidence 为空")
    elif not _ANCHOR.search(ev):
        bad.append("RV4 evidence 无复算锚（纯论断，例如「实测表明…」）")

    # RV6 推翻去向
    if st == "superseded":
        if not str(r.get("superseded_by") or "").strip():
            bad.append("RV6 superseded 缺 superseded_by")
        # 指向存在性由 audit_all 用全表校验（单条看不到邻居）

    # RV7 决策分类（R180）：能不能被派生，决定允不允许挂未决。
    cls = str(r.get("cls") or "")
    if not cls:
        bad.append("RV7a 缺 cls（derivable/measurable/external_spec/value_tradeoff）"
                   "——不分类就等于默认「问人」，那正是每轮重问的产生层")
    elif cls not in CLS:
        bad.append("RV7a cls 非法：%r（只接受 %s）" % (cls, "/".join(CLS)))
    elif pend and cls not in PENDABLE:
        bad.append("RV7b cls=%s 可派生/可建观测，不得挂 pending——"
                   "「未决」在这里的真实含义是「没做派生」，属伪阻断" % cls)
    elif (not pend) and cls == "derivable":
        ok, why = _probe_ok(r.get("evidence"), r.get("revisit_if"))
        if not ok:
            bad.append("RV7d %s（声称可派生却拿不出当场能跑的东西）" % why)

    # RV8 兜底口径：pending 必须有「逾期后自动生效」的默认值，否则就是永久悬置。
    dft = r.get("default_at_expiry")
    if pend and not str(dft or "").strip():
        bad.append("RV8 缺 default_at_expiry——没有兜底口径的未决，"
                   "到期后口径为空，等于把决定永久悬起")
    if str(dft or "").strip():
        allowed0 = r.get("allowed")
        if isinstance(allowed0, (list, tuple)) and allowed0 \
                and str(dft) not in [str(x) for x in allowed0]:
            bad.append("RV8 default_at_expiry %r 不在 allowed %s 内"
                       % (dft, list(allowed0)))

    # RV10（R239，A8 裁定受认知约束律）：裁定必须援引它依据的认知载体。
    #
    # 用户本轮明确要求「即使我做的决定也要符合之前的认知」，并认可 C-207
    # （撤销 MM-01 被机器判回）。这句话若只活在对话里，换人换会话即失效。故落成机检：
    #   每条 **active** 裁定必须有 `basis`＝它依据的认知 id（A1-A8 律 / MM-xx 机制 /
    #   判据名），且该 id 必须真实存在于仓里。
    # 机器不判"依据对不对"（人的判断），只判"有没有把依据写成可核的 id"。
    #
    # 为什么不用词表猜"是否推翻"：第一版 RV10 靠「撤销/放宽/退役」等词匹配，
    # 当场误报 RUL-010/RUL-013——它们的 why 里写着「不放宽任何阈值」，否定句把
    # 判据骗了。**从散文猜语义必然误判**，故改为结构化字段，无词表。
    if st == "active":
        _b = str(r.get("basis") or "").strip()
        if not _b:
            bad.append("RV10 active 裁定缺 basis——须写出它依据的认知 id"
                       "（A1-A8/MM-xx/判据名）。不写依据的裁定等于按位阶生效，"
                       "而裁定的效力应来自可证伪的认知，不是来自谁说的")
        else:
            _ids = set()
            try:
                _ids |= set(_known_cognition_ids())
            except Exception:  # noqa: BLE001
                _ids = set()
            if _ids and _b not in _ids:
                bad.append("RV10a basis %r 不是仓里已知的认知 id——依据不得凭空写"
                           "（已知形如 A1-A8、MM-xx、判据名）" % _b)

    # 状态合法性 + 归属合法性
    if st not in STATE:
        bad.append("state 非法：%r（只接受 %s）" % (st, "/".join(STATE)))
    if str(r.get("by") or "") not in BY:
        bad.append("by 非法：%r（须 user/assistant——「谁定的」不能含糊）" % (r.get("by"),))

    # 必备语义字段。pending 允许 decision 为空（还没定），但 why 必须写清
    # 「为什么现在不能定」——否则 pending 就是「不想管的遮羞布」。
    for k in ("obj", "why"):
        if not str(r.get(k) or "").strip():
            bad.append("%s 为空" % k)
    if not pend and not str(r.get("decision") or "").strip():
        bad.append("decision 为空")
    allowed = r.get("allowed")
    if not pend and isinstance(allowed, (list, tuple)) and allowed:
        if str(r.get("decision")) not in [str(x) for x in allowed]:
            bad.append("decision %r 不在该对象的 allowed %s 内"
                       % (r.get("decision"), list(allowed)))

    # RV9（R227）：造前查凭据消费。本轮两次「未读源码就断言要新建机制」的错误，
    # 根因是裁定层写了「已有解/非新造/沿用判例」却没有任何机检要求给出检索凭据——
    # XD/check_trigger_receipt 只覆盖判据条目写入侧，裁定侧是射程外的同族盲区。
    # 判据量＝「reuse 声明 ↔ 凭据可重放」的对账，不是「why 里有没有关键词」（后者
    # 会把存量 17 条追溯判红＝造假达标）。故设为 opt-in：声称复用的裁定显式写
    # reuse_claim=true，才强制 pre_use 且须 xdomain.verify 当场重放通过。
    # 第一性：查了不用＝白查（复用凭据的 hits 必须落进 why/evidence）。
    if bool(r.get("reuse_claim")):
        rc = r.get("pre_use")
        if not isinstance(rc, dict):
            bad.append("RV9 声明 reuse_claim=true 却无 pre_use 凭据——"
                       "「已有解」是断言不是检索（未读源码就下结论同族）")
        else:
            try:
                import xdomain as _xd
                ok, why = _xd.verify(_pp.ENGINE_ROOT, rc)
            except Exception as exc:  # noqa: BLE001
                ok, why = False, "造前查凭据复算不可用：%s" % str(exc)[:60]
            if not ok:
                bad.append("RV9 pre_use 凭据重放失败：%s" % why)
            if rc.get("verdict") != "reuse":
                bad.append("RV9 reuse_claim=true 但凭据 verdict=%r（非 reuse）"
                           % rc.get("verdict"))
            blob = " ".join([str(r.get("why") or ""), str(r.get("evidence") or "")])
            hits = [h for h in (rc.get("hits") or []) if h]
            if hits and not any(h in blob for h in hits):
                bad.append("RV9 凭据命中 %s 却未落进裁定正文——查了不用＝白查"
                           % hits[:3])
    return bad


# 哨兵已在文件头定义（effective/unsettled 的默认参数要用它，故不能后置）。
def audit_all(doc=_UNSET, today=None):
    """全表六问 + 单源 + 指向存在性。返回 {broken:{id:[...]}, dup:[...], n:int}。"""
    if doc is _UNSET:
        doc = load()
    if not isinstance(doc, dict):
        return {"missing": True, "broken": {}, "dup": [], "n": 0,
                "unsettled": {"no_default": [], "misclassified": []}}
    R = doc.get("rulings") or {}
    today = today or _today()
    broken = {}
    for rid, r in R.items():
        bad = audit_one(rid, r, today)
        if bad:
            broken[rid] = bad
    # RV5 单源：同一 obj 至多一条 active
    by_obj = {}
    for rid, r in R.items():
        if str((r or {}).get("state") or "active") != "active":
            continue
        by_obj.setdefault(str((r or {}).get("obj") or ""), []).append(rid)
    dup = ["%s ← %s" % (o, ",".join(sorted(v)))
           for o, v in by_obj.items() if o and len(v) > 1]
    # RV6 指向存在性（表级）
    for rid, r in R.items():
        sb = str((r or {}).get("superseded_by") or "").strip()
        if sb and sb not in R:
            broken.setdefault(rid, []).append("RV6 superseded_by 指向不存在的 %r" % sb)
    return {"missing": False, "broken": broken, "dup": dup, "n": len(R),
            "unsettled": unsettled(doc, today)}


def mine(doc=None):
    """我（assistant）替用户定的事。附各自的 revert——这是「可否先做后报」的证据。"""
    doc = doc if isinstance(doc, dict) else load()
    if not doc:
        return []
    out = []
    for rid, r in sorted((doc.get("rulings") or {}).items()):
        if str((r or {}).get("by")) == "assistant" \
                and str((r or {}).get("state") or "active") == "active":
            out.append({"id": rid, "obj": r.get("obj"),
                        "decision": r.get("decision"),
                        "revert": r.get("revert"),
                        "expires": r.get("expires")})
    return out


def pending(doc=None):
    """显式未决清单。这是「不再用问句把活推回去」的载体：未决就登记，不悬在对话里。"""
    doc = doc if isinstance(doc, dict) else load()
    if not doc:
        return []
    out = []
    for rid, r in sorted((doc.get("rulings") or {}).items()):
        if str((r or {}).get("state")) == "pending":
            out.append({"id": rid, "obj": r.get("obj"), "why": r.get("why"),
                        "decide_by": r.get("decide_by"),
                        "expires": r.get("expires"), "cls": r.get("cls"),
                        "default_at_expiry": r.get("default_at_expiry")})
    return out


# ---------------------------------------------------------------- 自证
def selftest():
    errs, n = [], [0]

    def rep(ok, msg):
        n[0] += 1
        if not ok:
            errs.append(msg)

    good = {
        "obj": "H5.judge_source", "decision": "h5_observational",
        "allowed": ["h5_observational", "h5_judging"],
        "cls": "derivable",
        "why": "同一物理量两源必然漂移",
        "evidence": "H-0564 两源同红；check_specimens 22/22",
        "by": "assistant", "at": "2026-12-08", "expires": "2027-06-30",
        "revisit_if": "check:check_specimens 连续 3 轮出现回归失效",
        "revert": "harvest.py:def run(",
        "state": "active",
        "basis": "check_specimens",   # R239 RV10：基准样例须带可核依据 id
    }
    rep(audit_one("RUL-X", good) == [], "完整裁定应无缺口，实得 %s"
        % audit_one("RUL-X", good))

    # RV1 三种坏形态
    e = dict(good, revert="")
    rep(any("RV1" in x for x in audit_one("a", e)), "空 revert 须被抓")
    e = dict(good, revert="改回来就行")
    rep(any("RV1" in x for x in audit_one("a", e)), "纯文字 revert 须被抓（承诺不是回退）")
    e = dict(good, revert="no_such_file_xyz.py:def foo(")
    rep(any("RV1" in x for x in audit_one("a", e)), "指向不存在文件须被抓")
    e = dict(good, revert="harvest.py:def run(")
    rep(not any("RV1" in x for x in audit_one("a", e)), "指向真实函数须放行")
    e = dict(good, revert="cmd: rm -rf /")
    rep(any("RV1" in x for x in audit_one("a", e)), "非白名单命令须被抓（回退不得更危险）")
    e = dict(good, revert="cmd: python scripts/rulings.py --selftest")
    rep(not any("RV1" in x for x in audit_one("a", e)),
        "指向真实脚本的 cmd: 须放行，实得 %s" % audit_one("a", e))
    e = dict(good, revert="cmd: python scripts/no_such.py")
    rep(any("RV1" in x for x in audit_one("a", e)),
        "指向不存在脚本须被抓（可复算无从复算）")

    # RV9：声称复用（非新造）须带可复算造前查凭据——「未读源码就下结论」的机检载体。
    # 只对显式声明 reuse_claim 的裁定生效（存量不追溯，补空凭据＝造假达标）。
    e = dict(good, reuse_claim=True)
    rep(any("RV9" in x for x in audit_one("a", e)),
        "声称复用却无 pre_use 凭据须被抓（RV9）")
    e = dict(good, reuse_claim=True,
             pre_use={"intent": "查既有判据载体", "mode": "alias",
                      "hits": ["no_such_family_xyz"], "hit_via": {},
                      "checked_cells": [], "cell_hits": [], "empty_cells": [],
                      "verdict": "reuse", "why": "x"})
    rep(any("RV9" in x for x in audit_one("a", e)),
        "复用凭据重放不出命中须被抓（防事后补写）")
    rep(not audit_one("RUL-X", good),
        "未声明复用的裁定不应被 RV9 误伤（存量不追溯）")
    e = dict(good, reuse_claim=False, pre_use=None)
    rep(not any("RV9" in x for x in audit_one("a", e)),
        "显式声明非复用不应触发 RV9")

    # RV2
    e = dict(good, revisit_if="将来再议")
    rep(any("RV2" in x for x in audit_one("a", e)), "「将来再议」须被抓（永久豁免同族）")
    e = dict(good, revisit_if="check:no_such_check")
    rep(any("RV2" in x for x in audit_one("a", e)), "指向不存在的判据须被抓")

    # RV3
    e = dict(good)
    e.pop("expires")
    rep(any("RV3" in x for x in audit_one("a", e)), "缺 expires 须被抓")
    e = dict(good, expires="2020-01-01")
    rep(any("RV3" in x for x in audit_one("a", e)), "过期仍 active 须被抓")
    e = dict(good, expires="2099-01-01")
    rep(any("RV3" in x for x in audit_one("a", e)), "超 24 个月须被抓（事实无期限）")

    # RV4
    e = dict(good, evidence="实测表明这样做是对的")
    rep(any("RV4" in x for x in audit_one("a", e)), "纯论断 evidence 须被抓")

    # RV6 + state + by
    e = dict(good, state="superseded")
    rep(any("RV6" in x for x in audit_one("a", e)), "superseded 缺去向须被抓")
    e = dict(good, by="ai")
    rep(any("by 非法" in x for x in audit_one("a", e)), "by 非法值须被抓")
    e = dict(good, decision="whatever")
    rep(any("allowed" in x for x in audit_one("a", e)), "decision 越界须被抓")

    # RV5 单源（表级）
    doc = {"rulings": {"A": dict(good), "B": dict(good, decision="h5_judging")}}
    r5 = audit_all(doc)
    rep(len(r5["dup"]) == 1, "同 obj 双 active 须被抓，实得 %s" % r5["dup"])
    doc2 = {"rulings": {"A": dict(good), "B": dict(good, state="superseded")}}
    rep(not audit_all(doc2)["dup"], "另一条已 superseded 时不算双源")

    # RV6 表级指向
    doc3 = {"rulings": {"A": dict(good, state="superseded", superseded_by="RUL-NOPE")}}
    rep(any("RV6" in x for xs in audit_all(doc3)["broken"].values() for x in xs),
        "superseded_by 指向不存在须被抓")

    # RV10（R239 A8 裁定受认知约束律）：依据必须写成可核 id。
    e = dict(good)
    e.pop("basis", None)
    rep(any("RV10" in x for x in audit_one("a", e)),
        "active 裁定缺 basis 须被抓（不写依据＝按位阶生效）")
    e = dict(good, basis="我觉得这样对")
    rep(any("RV10a" in x for x in audit_one("a", e)),
        "basis 写散文须被抓（依据不得凭空写）")
    e = dict(good, basis="MM-01")
    rep(not any("RV10" in x for x in audit_one("a", e)),
        "basis 指向真实机制须放行")
    e = dict(good, state="superseded", superseded_by="RUL-001")
    e.pop("basis", None)
    rep(not any("RV10" in x for x in audit_one("a", e)),
        "非 active 不追溯 basis（存量不追溯）")

    # 缺失表不得当空表通过
    rep(audit_all(None)["missing"] is True, "裁定表缺失须报 missing 而非 0 条通过")

    # pending 形态：未决也必须有裁定人与期限，否则「未决」=「永久不管」
    p = dict(good)
    p.pop("decision")
    p["state"] = "pending"
    p["decide_by"] = "user"
    p["cls"] = "external_spec"
    p["default_at_expiry"] = "h5_observational"
    rep(audit_one("p", p) == [], "完整 pending 应无缺口，实得 %s" % audit_one("p", p))
    e = dict(p)
    e.pop("decide_by")
    rep(any("RV1b" in x for x in audit_one("p", e)), "pending 缺 decide_by 须被抓")
    e = dict(p, expires="2020-01-01")
    rep(any("RV3" in x for x in audit_one("p", e)),
        "pending 过期须被抓（未决到期必须变成决定）")
    e = dict(p, why="")
    rep(any("why" in x for x in audit_one("p", e)), "pending 无理由须被抓")

    # RV7：可派生的裁定不得挂未决（「未决」=「没做派生」= 伪阻断）
    e = dict(p, cls="derivable")
    rep(any("RV7b" in x for x in audit_one("p", e)),
        "derivable 挂 pending 须被抓（这正是每轮重问的产生层），实得 %s"
        % audit_one("p", e))
    e = dict(good)
    e.pop("cls")
    rep(any("RV7a" in x for x in audit_one("a", e)), "缺 cls 须被抓")
    e = dict(good, cls="whatever")
    rep(any("RV7a" in x for x in audit_one("a", e)), "cls 非法须被抓")
    # derivable 的依据须能当场重算：光有 R 号不算
    e = dict(good, cls="derivable", evidence="R-134 实测过",
             revisit_if="check:check_specimens")
    rep(not any("RV7d" in x for x in audit_one("a", e)),
        "有真实 check_* 锚的 derivable 须放行，实得 %s" % audit_one("a", e))
    e = dict(good, cls="derivable", evidence="R-134 实测过",
             revisit_if="cmd: echo_hi.py")
    rep(any("RV7d" in x for x in audit_one("a", e)),
        "derivable 只有轮次号、无可跑锚时须被抓（轮次号不是复算）")

    # RV8：未决必须有兜底口径，且须落在 allowed 内
    e = dict(p)
    e.pop("default_at_expiry")
    rep(any("RV8" in x for x in audit_one("p", e)),
        "pending 无 default_at_expiry 须被抓（永久悬置）")
    e = dict(p, default_at_expiry="whatever")
    rep(any("RV8" in x for x in audit_one("p", e)),
        "default 越出 allowed 须被抓")

    # effective：逾期 pending 按默认生效——「悬而未决」在语义上消失
    d = {"rulings": {"P": dict(p, expires="2020-01-01")}}
    eff = effective(d, today=_dt.date(2026, 12, 9))
    rep(eff.get("P", {}).get("decision") == "h5_observational"
        and eff["P"]["src"] == "expired→default",
        "逾期带默认的 pending 须按默认生效并标注来源，实得 %s" % eff)
    rep(eff.get("P", {}).get("by") == "default",
        "按默认生效的不得记成人的决定")
    d2 = {"rulings": {"P": dict(p, expires="2099-01-01")}}
    rep("P" not in effective(d2, today=_dt.date(2026, 12, 9)),
        "未到期 pending 不得提前生效")
    d3 = {"rulings": {"P": dict(p, expires="2020-01-01")}}
    d3["rulings"]["P"].pop("default_at_expiry")
    u = unsettled(d3, today=_dt.date(2026, 12, 9))
    rep(len(u["no_default"]) == 1, "逾期且无默认须进「真悬置」清单，实得 %s" % u)
    d4 = {"rulings": {"P": dict(p, cls="derivable", state="pending")}}
    rep(len(unsettled(d4)["misclassified"]) == 1,
        "可派生却挂未决须进「错分类」清单")

    # pending 不参与双源（它还没定，不构成口径冲突）
    docp = {"rulings": {"A": dict(good), "P": dict(p)}}
    rep(not audit_all(docp)["dup"], "pending 不应与 active 构成双源")

    # R181：路径解析的射程不得被字符类削掉。
    # 实测缺陷：`[\w./\\-]+` 不含中文间隔号 `·`，于是任何指向
    # `57-集合量与基数·读数守卫.md` 的回退都判「非文件:锚点形态」——
    # 报的是"你写错了"，而错在判据自己的字符类。
    rep(bool(_REVERT_FILE.match("references/57-集合量与基数·读数守卫.md:## 十三、x")),
        "含中文标点的路径须能解析（字符类不得削射程）")
    rep(not _REVERT_FILE.match("references/x.txt:## y"),
        "非 py/md/json 仍须拒（防把任意冒号句当路径）")

    # 自证条数由执行流计数（C-133 同型已复现 3 次：写死分母会在加断言后静默失真）
    print("结论：%s（%d 条断言，失败 %d）"
          % ("PASS" if not errs else "FAIL", n[0], len(errs)))
    for x in errs:
        print("  ✗", x)
    return 0 if not errs else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    doc = load()
    if "--pending" in argv:
        items = pending(doc)
        if not items:
            print("无显式未决事项")
            return 0
        print("未决 %d 项（未决不是不管：各有分类/裁定人/期限/兜底口径）：" % len(items))
        for it in items:
            print("  %-9s %-26s [%s] 须 %-9s 于 %s 前定；逾期按 %s 生效"
                  % (it["id"], it["obj"], it.get("cls"), it["decide_by"],
                     it["expires"], it.get("default_at_expiry")))
            print("            理由：%s" % (it["why"] or "")[:70])
        return 0
    if "--effective" in argv:
        eff = effective(doc)
        print("当前实际生效的裁定 %d 条（含「按默认生效」）：" % len(eff))
        for rid, it in sorted(eff.items()):
            tag = "人定" if it["src"] == "active" else "★按默认生效"
            print("  %-9s %-30s = %-22s %s" % (rid, it["obj"], it["decision"], tag))
        u = unsettled(doc)
        if u["no_default"]:
            print("  ✗ 逾期且无兜底口径（这才是「悬而未决」）%d 项：%s"
                  % (len(u["no_default"]), ", ".join(x[0] for x in u["no_default"])))
        if u["misclassified"]:
            print("  ✗ 可派生却挂未决（伪阻断）%d 项：%s"
                  % (len(u["misclassified"]), ", ".join(x[0] for x in u["misclassified"])))
        return 0 if not (u["no_default"] or u["misclassified"]) else 1
    if "--mine" in argv:
        items = mine(doc)
        if not items:
            print("无 assistant 自定裁定")
            return 0
        print("我（assistant）替用户定的事 %d 项——每项都带一行回退：" % len(items))
        for it in items:
            print("  %-9s %-26s = %-20s 回退：%s" % (it["id"], it["obj"],
                                                   it["decision"], it["revert"]))
        return 0
    r = audit_all(doc)
    if r.get("missing"):
        print("裁定表 %s 缺失或不可解析——裁定的结论是 fail-closed 而非空表通过" % TABLE)
        return 1
    print("裁定 %d 条｜缺口 %d 条｜双源 %d 处" % (r["n"], len(r["broken"]), len(r["dup"])))
    for rid, bad in sorted(r["broken"].items()):
        print("  ✗ %s" % rid)
        for b in bad:
            print("      " + b)
    for d in r["dup"]:
        print("  ✗ 双源：%s" % d)
    u = r.get("unsettled") or {}
    if u.get("no_default"):
        print("  ✗ 逾期且无兜底口径 %d 项：%s"
              % (len(u["no_default"]), ", ".join(x[0] for x in u["no_default"])))
    if u.get("misclassified"):
        print("  ✗ 可派生却挂未决 %d 项：%s"
              % (len(u["misclassified"]), ", ".join(x[0] for x in u["misclassified"])))
    if not r["broken"] and not r["dup"] and not u.get("no_default") \
            and not u.get("misclassified"):
        print("九问全过：可解析回退／可观测失效条件／期限／依据锚／单源／去向／"
              "决策分类／兜底口径／复用须造前查凭据（R227 RV9）／裁定须援引认知依据（R239 RV10）")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
