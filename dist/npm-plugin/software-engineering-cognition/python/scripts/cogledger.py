# -*- coding: utf-8 -*-
"""认知台账（**分层**，不是合一）。一个状态机、三条层间边、六判据、射程自证。

## 为什么改判：R137 的"三轨合一"方向是错的

R137 曾把三份台账当成"同一对象的三种载体"，压进一个 list + 一个 `kind` 字段。
实测证伪（R138）：

    221 = 196(entry) ⊔ 13(executor) ⊔ 12(principle)   跨轨 ref 重叠 0
    字段并集 14 个                                        join key 0 个
    按正确坐标（skill 路径）再比                          交集仍 0

三个证据同时成立只能有一种解释：**它们不在同一个坐标空间里**，所以"统一对象模型"
在类型上不成立——把长度和重量加进同一个数，得到的不是和，是废数。

    L0 观察 entry     坐标 (载体文件, 锚点串)     文本坐标
    L1 规范 principle 坐标 符号（门禁消费点名）   符号坐标
    L2 实现 executor  坐标 (项目路径, 升格目标)   路径对

量纲不同 ⇒ 不存在公共坐标空间。R137 做的只是**容器统一**（14 个字段的 dict），
不是**空间统一**。用 `kind` 字段并排放，等于把纵轴（抽象层次）压成横轴（类型分类）——
这是"把坐标压成计数"母题在元层的复现。

## 三层不是三类

    纵轴（本文件承认的）              横轴（R137 误用的）
    L0 观察 → 归纳 → L1 规范 → 实现 → L2 实现 → 反馈 → L0
    —— 层次之间有方向、有基数、有契约     —— 类型之间只有互斥，没有关系

    EDGES（有向、带基数、带契约）：
      L0→L1  induction    many-to-one   多条观察归纳为一条规范
      L1→L2  realization  one-to-many   一条规范由多处实现承载
      L2→L0  feedback     one-to-many   实现产生新的观察

**"可逆"是错误的要求**：归纳与实现都是有损映射，要求可逆等于要求"从原则还原出所有观察"，
不可能且没必要。正确要求是**可追溯 + 契约明确**：每条边说清楚方向和基数，
每个对象能沿边走一步（有无支撑、有无实现、有无反馈）。

## "消费证据不同"是分层的必然，不是需要打补丁的麻烦

    L0 的存在性 = 锚点命中        证"认知文本在本层载体中"
    L1 的存在性 = 被判定消费      证"规范在判定路径上"
    L2 的存在性 = 指针有效        证"项目侧已转发到 skill"

每层的存在性判据由该层语义决定，**不可能同一种**。R137 先压平、再发现冲突、
再"四形态分派"，补的是自己划的伤口。分层后这个冲突自然消失。

## 对象模型

    layer  L0 / L1 / L2      **由所在表决定，不是标签**（不可伪造：标错层不可能，
                             因为对象只存在于自己那张表里）
    id     H-#### / X-<hash> / P-<key>   全局唯一；executor id 由 ref 派生（稳定）
    ref    本层身份空间内的键
    state  baseline|open|adjudicated|landed|verified|waived|retired
    due    期限（waived / adjudicated 必填）
    landing 落位指针（仅 L0/L1；表达"被谁消费"）

## 六判据

    L1 消费    landed/verified ⇒ 本层存在性判据成立。三态 OK/UNPROVEN/BAD
    L2 期限    waived 必有 due 且未逾期；adjudicated 的 refactor 必有 due
    L3 出口    baseline/open 超 RECHECK_DAYS 未动 ⇒ 出口欠账
    L4 跨层    沿边判：L0 声称 verified 而其 L2 载体已退役 ⇒ 不一致
    L5 层完备  每条边必有实例，或显式声明"无实例+理由"；每个对象至少一条边
    L6 射程    **每个判据自报 (扫到, 全集)**；差集非空 ⇒ SKIP 而非 PASS

L6 是本轮新增的元判据：R137 的门禁读了 R65 而不是最新轮，根因不是正则写错，
而是**判据不知道自己的全集是什么**，扫到旧数据即报 PASS。射程不自证，全绿无意义。

用法：
    python cogledger.py --project <dir> --audit [--json out.json]
    python cogledger.py --sweep            # 非认知条目批量退役
    python cogledger.py --suggest          # 未落位条目的候选载体（派生，非人填）
    python cogledger.py --model            # 打印三层模型与边
    python cogledger.py --selftest         # 判别力自证
"""
import io
import json
import os
import re
import sys
import hashlib
from datetime import datetime, timedelta
from pathlib import Path      # R163：L384 用了 Path 却从未 import——潜伏的 NameError，
                              # 此前被"skill: 先返回 BAD 就 continue"掩盖；R163 把
                              # skill: 改成 NA 后首次走到 rule: 分支即暴露。

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import peers as _PEERS      # noqa: E402  R163：peer 位置由自身位置派生，不写死 home
# R161/R245 单一权威：state.json 属 state 作用域，须从回执 source_root 解析，
# 不是 SKILL（引擎根）。镜像安装点 SKILL=C: 只有载荷、无状态史；硬拼 SKILL/state.json
# 使 from_state() 读空 → l5_pending=0 → 欠账册 WD-32「条候选规范待实现」告警消失
# → 被误判「脱钩」。逻辑与全仓其余 state 消费者（cognition_gate._verify_closed
# 走 paths.get）同源；判据强度不变——状态根真缺 state.json 仍读空、仍告警消失。
sys.path.insert(0, HERE)
import paths as _CL_PATHS  # noqa: E402
_STATE_ROOT, _STATE_BASIS = _CL_PATHS.state_root(SKILL)
# 门禁可显式 --state（paths.configure 已设 state）。安装态引擎根无状态史时
# state_root(SKILL) 回落到安装点；此时配置态才是本次运行的状态根。
_CGFG_STATE = _CL_PATHS.state()
if not _CL_PATHS.has_state(_STATE_ROOT) and _CL_PATHS.has_state(_CGFG_STATE):
    _STATE_ROOT, _STATE_BASIS = _CGFG_STATE, "configured"
# R163：home 的唯一出口在 peers（PORT 判据要求全仓只有一处触达 home）。
HOME = str(_PEERS.home())

# R163：`bid-tech-proposal` 是**可选实践源**（另一个 skill 的缺陷/根因台账），
# 不是本插件的必需依赖。实测：整份插件 `cp -r` 到别处后，这里写死的 home 路径
# 使门禁直接 FAIL（寻址律）——能力长在作者机器的目录布局上。
# 缺 peer 时这些路径退化为空串：`_json('')` 返回 default，下游见「无 L2 条目」；
# 相关判据须报「peer 源 absent，不适用」，**不得**判 BAD（前提按需成立）。
BID = str(_PEERS.root('bid-tech-proposal') or '')
PEER_BID_STATE = _PEERS.state('bid-tech-proposal')
PEER_BID_HOW = _PEERS.how('bid-tech-proposal')
LEDGER = os.path.join(SKILL, 'references', 'cognition-ledger.json')
QUEUE = os.path.join(SKILL, 'references', 'harvest-queue.json')
ESC = os.path.join(BID, 'references', 'escalation-ledger.json') if BID else ''
OBS = os.path.join(BID, 'references', 'escalation-observations.json') if BID else ''
CANDS = os.path.join(BID, 'references', 'escalation-candidates.json') if BID else ''
STATE = os.path.join(str(_STATE_ROOT), 'state.json')
RULES = os.path.join(BID, 'references', 'deliverable_rules.json') if BID else ''

STATES = ('baseline', 'open', 'adjudicated', 'landed', 'verified', 'waived', 'retired')
# 迁移表：任何不在表里的迁移都是非法边（fail-closed）。
TRANSITIONS = {
    ('baseline', 'open'), ('baseline', 'adjudicated'), ('baseline', 'retired'),
    ('open', 'adjudicated'), ('open', 'waived'), ('open', 'landed'), ('open', 'retired'),
    ('adjudicated', 'landed'), ('adjudicated', 'waived'), ('adjudicated', 'open'),
    ('adjudicated', 'retired'),
    ('landed', 'verified'), ('landed', 'open'), ('landed', 'retired'),
    ('verified', 'open'), ('verified', 'retired'),
    ('waived', 'open'), ('waived', 'landed'), ('waived', 'retired'),
}
RECHECK_DAYS = 90
TODAY = datetime.now().strftime('%Y-%m-%d')

# ---------------- 三层（纵轴）与层间边 ----------------
# 层的身份空间与存在性判据写在这里，是全系统唯一一份定义。
LAYERS = (
    {'id': 'L0', 'name': '观察', 'src': 'harvest-queue.json',
     'coord': '(载体文件, 锚点串)', 'exist': '锚点命中',
     'claims': '实践中看到了什么'},
    {'id': 'L1', 'name': '规范', 'src': 'state.json',
     'coord': '符号（门禁消费点名）', 'exist': '被判定消费',
     'claims': '应该怎么判'},
    {'id': 'L2', 'name': '实现', 'src': 'escalation-ledger.json',
     'coord': '(项目路径, 升格目标)', 'exist': '指针有效',
     'claims': '判据在哪里被执行'},
)
LAYER_IDS = tuple(x['id'] for x in LAYERS)

CONTRACTS = os.path.join(SKILL, 'references', 'edge-contracts.json')
# 自证用：临时替换契约（测可空性的分级），None 表示用真源文件
_C_OVERRIDE = None

EDGE_SKEL = (
    {'from': 'L0', 'to': 'L1', 'rel': 'induction', 'card': 'many-to-one',
     'contract': '多条观察归纳为一条规范。不要求每条规范都有观察支撑（强求会逼人编造），'
                 '但要求每条"声称来自实践"的规范能指出支撑。',
     'field': 'supported_by'},
    {'from': 'L1', 'to': 'L2', 'rel': 'realization', 'card': 'one-to-many',
     'contract': '一条规范由一处或多处实现承载。悬空规范合法（规范可以先于实现），'
                 '但必须计入完备性分母，不能当作不存在。',
     'field': 'implemented_by'},
    {'from': 'L2', 'to': 'L0', 'rel': 'feedback', 'card': 'one-to-many',
     'contract': '实现产生新的观察（回流）。缺失即"反馈回流"缺口——'
                 '这正是 R136 之前"派生文件手改、反馈不回流"的同一个病。',
     'field': 'yields'},
)


def _contracts():
    return _C_OVERRIDE if _C_OVERRIDE is not None else (_json(CONTRACTS, {}) or {})


def EDGES_frozen():
    """把契约真源叠加到骨架。可空性来自数据，不来自源码常量。

    R138 的 empty_ok=True 是**我写在源码里的**——改一个 True，欠账就消失。
    判据能被自己放宽，等于判据不成立。现在可空性必须有 owner + due + 撤销条件，
    过期未处理即判红（自授豁免必须有到期日）。
    """
    c = _contracts()
    out = []
    for e in EDGE_SKEL:
        k = '%s->%s' % (e['from'], e['to'])
        d = (c.get('edges') or {}).get(k) or {}
        o = dict(e)
        o['key'] = k
        # fail-closed：无声明即视为不可空
        o['nullable'] = bool(d.get('nullable', False))
        o['owner'] = d.get('owner')
        o['due'] = d.get('due')
        o['empty_reason'] = d.get('evidence') or ''
        o['universe_rule'] = d.get('universe_rule') or ''
        tr = ((c.get('trace') or {}).get('keys') or {}).get(k) or {}
        o['fwd_key'] = tr.get('forward') or e['field']
        o['rev_key'] = tr.get('reverse')
        out.append(o)
    return out


EDGES = EDGE_SKEL  # 兼容旧调用（只读 from/to/rel/card/contract/field）


def _read(p):
    try:
        return io.open(p, encoding='utf-8', errors='replace').read()
    except Exception:
        return ''


def _json(p, default=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return default


def _save(d, path=None):
    """写台账。**可指定目标**：退役等动作必须写回它来自的那一层（L0→harvest-queue），
    写进派生台账而不动源，会出现"报告退役 N 条、源里 retired 仍为 0"的读数脱钩。"""
    p = path or LEDGER
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, 'w', encoding='utf-8').write(
        json.dumps(d, ensure_ascii=False, indent=1))


# ---------------- 落位解析（唯一实现；harvest 与 escalate 都委托到这里） ----------------

def _hit_anchor(path, anchor):
    """锚点命中：去空白后比较。

    提取锚点与验证锚点必须用同一把尺子。首版提取时去空格、验证时不去，
    于是"更坏——静默读到skill目录下"与原文"更坏——静默读到 skill 目录下"
    对不上——判据自己制造了一个假缺口（第 26 条：地址对，尺子不对）。

    R165 载荷解耦：SKILL.md 的节可以按 A6 出口律下沉（内容迁到 `references/44`，
    原位留一行指针）。原实现只在 SKILL.md 文本里搜锚点 ⇒ 任何含锚点的节都不能迁，
    出口形同虚设（dry-run 实测 6 节全 BLOCKED / 可迁 0 B）。
    现改为委托 `payload.anchor_ok`：直命优先，否则走**机检过的指针链**
    （SKILL.md 必须声明 dest，且 dest 真含该锚点）。只允许一跳，
    不放开"任意 references 都算载荷"。
    """
    if not anchor:
        return False
    txt = _read(path)
    if not txt:
        return False
    n = lambda s: re.sub(r'\s+', '', s)
    try:
        import payload as _PL0
        body = _PL0.strip_pointers(txt)
    except Exception:
        body = txt
    if n(anchor) in n(body):
        return True
    if Path(path).name == "SKILL.md":
        try:
            import payload as _PL
            ok, _how = _PL.anchor_ok(Path(path).resolve().parent, anchor, path)
            return ok
        except Exception:
            return False
    # R475：doc 锚点冷存链（R169「轮转与锚点互斥」同一母题第 2 次复现）。
    # 轮转把整节（含标题）迁入 `archive/cold/` 后暖层只留 `[已归档]` 桩，直命必落空；
    # 原实现只在 SKILL.md 走 payload 冷存链，知识卷 doc: 锚点迁出即判 BAD——等于
    # 禁止轮转被任何认知指向的文档。解析跟冷存桩落到**真实存在的冷存原文**（只允许
    # 一跳；冷存文件不存在或原文不含锚点仍判 False，判别力不降）。
    try:
        import payload as _PL
        import re as _re
        base = Path(path).resolve().parent.parent

        def _follow(rel):
            rel = rel.strip()
            q = Path(rel) if os.path.isabs(rel) else (base / rel)
            return q.is_file() and n(anchor) in n(_read(q))

        for _m in _PL._ARCH_RE.finditer(txt):
            if _follow(_m.group(1)):
                return True
        # R492：整卷冷迁桩第二载体（无 → 箭头，「全文逐字见 `archive/cold/X.md`」），
        # 与 R475 冷存链同族修复：H-0575→57 整卷冷迁的落位锚点跟桩到冷存原文解析。
        for _m in _re.finditer(r"(archive/cold/[^\s`]+\.md)", txt):
            if _follow(_m.group(1)):
                return True
    except Exception:
        pass
    return False


# 落位形态的**唯一枚举**（R178）。此前后两处各写一份：本文件 `resolve()` 的
# if 分支与 `landing_link.KINDS`。加入 `pending-rule` 时只改了前者，门禁当场把
# 10 条迁移条目判成"散文锚点"——同一物理量两个源，必然漂移，且漂移方向是
# "新形态被判成非法"。现在 `landing_link` 从这里取，新增形态只改这一行。
# 注意 `criterion:`：gate 侧曾承认而 resolve 从未实现，属"只有名字没有解析"的
# 幽灵形态（LF 放行、H3 判坏），故不列入——形态的合法性须等于可解析性。
LANDING_FORMS = ('rule', 'sample', 'skill', 'doc', 'gate', 'pending-rule', 'waive')
LANDING_PREFIXES = tuple(f + ':' for f in LANDING_FORMS)


def resolve(spec, project=None):
    """落位指针 → (state, why)。state ∈ OK / UNPROVEN / BAD。

    这是全系统唯一一份落位解析。harvest 的 H3 只认 BAD；cogledger 的 L1 认三态。
    两份实现会让"什么算落位"漂移（C1），所以只留这一份。

    多值（R151）：landing 的物理量是**归属关系**，一条认知可同时归属多条母规则、
    多个证据节点。单值存储把关系压成属性——实测 74 条复合断言（一条对多规则）
    因字符串单值而无法表达，只能被硬拆或丢弃。故此处接受 str 或 list。

    合成语义取 **fail-closed**（M6），不取"多数通过"：
      · 空列表 → BAD（未落位，不是"无要求"）
      · 任一指针 BAD → 整体 BAD（存在虚假归属即等同造假达标，不能因其余 OK 而放行）
      · 全部 OK → OK；否则 UNPROVEN
    这三条合起来保证"部分落位不算落位"——与 H3 的射程一致。

    注意：本函数是**跨层的证据解析器**，不判"该不该有这条边"——那是 L5 的事。
    """
    # --- 多值分支：递归聚合，保持单一解析实现（不另写一份，避免 C1 漂移） ---
    if isinstance(spec, (list, tuple)):
        items = [s for s in spec if s]
        if not items:
            return 'BAD', '落位列表为空（未落位）'
        bads, oks, unproven, na = [], 0, [], []
        for s in items:
            st, why = resolve(s, project)
            if st == 'BAD':
                bads.append('%s（%s）' % (s, why))
            elif st == 'OK':
                oks += 1
            elif st == 'NA':
                # R163：不适用 ≠ 未证明。混为一谈会让"此宿主无该 peer"
                # 显示成"指针没兑现"，读者据此去修一个不存在的错。
                na.append(s)
            else:
                unproven.append(s)
        if bads:
            return 'BAD', '多值落位中 %d/%d 条不可解析：%s' % (
                len(bads), len(items), '; '.join(bads[:2]))
        if oks == len(items):
            return 'OK', ''
        if na and oks + len(na) == len(items):
            return 'NA', '全部指针不适用（peer 缺失）：%s' % '; '.join(na[:2])
        return 'UNPROVEN', '部分指针未证明：%s' % '; '.join(unproven[:2])

    if not spec or ':' not in spec:
        return 'BAD', ('形态不合法（须 rule:/sample:/skill:/doc:/gate:/'
                       'pending-rule:/waive:）')
    form, val = spec.split(':', 1)

    if form == 'waive':
        # 挂账必须有期限。无期限挂账＝永久豁免，而"永久豁免"正是 12 个候选
        # 挂 7 轮的那个状态（refs/19 §10.8）。第二次复现，提级为硬判据。
        reason, _, due = val.partition('@')
        if len(reason.strip()) < 4:
            return 'BAD', '挂账理由过短'
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', due.strip()):
            return 'BAD', '挂账无期限（须 waive:<理由>@YYYY-MM-DD）'
        return ('BAD', '挂账已逾期（%s）' % due) if due.strip() < TODAY else ('OK', '')

    if form == 'pending-rule':
        # R178 第五形态：**目标已定、载体未生**。
        #
        # 缺陷（实测）：迁移入队的 10 条 increment 条目一律写 `landing: None`，
        # 而裁定表对每条都写着"本插件无此律，须新增"（C29/C59/C62/C64/C65/
        # C66/C67/C68/C69/C70）。`None` 同时表示两件完全不同的事——
        #   (i) 有人判过、明确要建这条律，只是律还没诞生；
        #   (ii) 没人看过，没有任何目标。
        # 于是 H6「无出口」把 (i) 当 (ii) 报，报出的 42 条里混着两类东西，
        # 人无法据此行动；而"该建哪几条律"这个最有价值的信息在入库时被压掉了。
        # 这是本轮的同一母题：**三态被压成二值**（计数是集合的像，不是集合）。
        #
        # 解析语义刻意与 waive 同构而不是与 rule 同构：
        #   · 合法 → UNPROVEN（有目标、未兑现）——**不算落位**，H1 分母不变，
        #     H2 的 promoted 也不动。它只让"有主"可被分辨。
        #   · 必带期限，无期限即 BAD —— 否则它是永久豁免（R135 同族）。
        #   · 逾期即 BAD —— 期限是判据，不是装饰。
        # key 用裁定单元号（C29）或族级键（family-载体）：两者都可回查，
        # 前者指向 `.game-migration-map.json` 的 why（律该写什么），
        # 后者指向该族在等一条律的条目集合。
        key, _, due = val.partition('@')
        if len(key.strip()) < 2:
            return 'BAD', '待建律无标识（须 pending-rule:<键>@YYYY-MM-DD）'
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', due.strip()):
            return 'BAD', '待建律无期限（须 pending-rule:<键>@YYYY-MM-DD）'
        return ('BAD', '待建律已逾期（%s）' % due) if due.strip() < TODAY else \
            ('UNPROVEN', '目标已定未兑现（%s）' % key.strip())

    if form in ('rule', 'sample'):
        # R163：peer 缺失 ⇒ 该形态的锚点**不适用**，不是 BAD。
        # 原实现无条件 `_json(RULES)` 失败就报 "规则真源不可达" 并判 BAD——
        # 于是把一个"此宿主没有那个 peer"的事实说成"锚点写错了"。
        # 前提按需成立：锚点形态的射程 = 有该 peer 的宿主。
        if not BID:
            return 'NA', 'peer bid-tech-proposal absent（此形态不适用）'
        d = _json(RULES)
        if d is None:
            return 'BAD', '规则真源不可达：%s' % RULES
        if form == 'rule':
            # R159：rule:<id> 的解析目标改为 .rules.json（id 稳定，散文名可改）。
            # 加旧表回落：老锚点仍可解析，但新锚点必须是 id。
            ids = {r.get('id') for r in
                   ((_json(Path(__file__).resolve().parent.parent / "archive" / ".rules.json")
                     or {}).get('rules') or [])}
            if val in ids:
                return 'OK', ''
            return ('OK', '') if val in (d.get('meta_rules') or {}) else ('BAD', '真源无此母规则（须 rule:<id>，见 .rules.json）')
        node = d
        for seg in [x for x in val.split('/') if x]:
            m = re.match(r'(.+)\[(\d+)\]$', seg)
            try:
                node = node[m.group(1)][int(m.group(2))] if m else node[seg]
            except Exception:
                return 'BAD', '节点路径不可解析'
        return ('OK', '') if isinstance(node, dict) and 'regression' in node else \
            ('BAD', '该节点无 regression 样本')

    if form == 'skill':
        path, _, anchor = val.partition('#')
        # R163：`skill:<peer>/...` 的解析目标在 peer 里。peer 不存在时，
        # 这条认知历史**仍然有效**，只是本机无从核对——判 NA 不判 BAD。
        # 实测：把整份插件搬到无 peer 的机器上，46 项落位全部被报成
        # "skill 侧无此文件"并硬判红；那不是缺陷，是"本机没有那个 peer"。
        # 前提按需成立（同母题第 5 次）：skill 形态的射程 = 该 peer 存在的宿主。
        parts = [x for x in path.split('/') if x]
        peer_name = parts[0] if parts else ''
        rel_in_peer = '/'.join(parts[1:])
        pr = None
        if peer_name and peer_name not in ('scripts', 'references', 'self'):
            pr = _PEERS.root(peer_name)
            if pr is None:
                return 'NA', ('peer %s absent（本机无从核对，非缺陷）' % peer_name)
        cands = ([os.path.join(str(pr), rel_in_peer)] if (pr and rel_in_peer) else [])
        cands += [os.path.join(HOME, '.workbuddy', 'skills', path),
                  os.path.join(SKILL, path),
                  os.path.join(BID, path) if BID else '']
        got = [c for c in cands if c and os.path.exists(c)]
        if not got:
            return 'BAD', 'skill 侧无此文件'
        if not anchor:
            # 文件在 ≠ 认知在。没有锚点就只是"未证明"，不能算 OK，
            # 否则 5 条不同认知落进同一个 .py 会同时通过（批量盖章）。
            return 'UNPROVEN', '无锚点（文件存在但未证明该认知在其中）'
        return ('OK', '') if _hit_anchor(got[0], anchor) else ('BAD', '锚点未在目标文件中出现')

    if form == 'gate':
        # 规范层的消费证据 = "被某个判定消费"。消费点有四种载体形态，
        # 必须都认——否则是拿一种形态套所有：
        #   check_xxx       gate 里的函数
        #   mod.field       gate 里的计算项（如 budget.headroom）
        #   rotate_archive  scripts/ 下的独立执行器
        gp = os.path.join(SKILL, 'scripts', 'cognition_gate.py')
        txt = _read(gp)
        if not txt:
            return 'BAD', '门禁脚本不可读'
        fn, _, anchor = val.partition('#')
        if '.' in fn:
            fld = fn.split('.', 1)[1]
            return ('OK', '') if fld in txt else ('BAD', '门禁中无该计算项 %s' % fld)
        m = re.search(r'^def\s+%s\b' % re.escape(fn), txt, re.M)
        if not m:
            sp = os.path.join(SKILL, 'scripts', fn + '.py')
            if os.path.exists(sp):
                # 独立执行器形态（A7：Detector needs an actuator）。要证的是
                # "有执行器且能被独立调用"，不是"gate 调用了它"。
                return ('OK', '') if '__main__' in _read(sp) else \
                    ('UNPROVEN', '执行器 %s 存在但不可独立调用' % fn)
            return 'BAD', '门禁中无此判定函数 %s' % fn
        if not anchor:
            return 'UNPROVEN', '门禁函数存在但未证明消费该认知'
        body = txt[m.end():]
        nxt = re.search(r'^def\s', body, re.M)
        return ('OK', '') if anchor in (body[:nxt.start()] if nxt else body) else \
            ('BAD', '门禁函数体内无该消费锚点 %s' % anchor)

    if form == 'doc':
        path, _, sec = val.partition('#')
        parts = [x for x in path.split('/') if x]
        cands = [os.path.join(SKILL, path)]
        # R163：落位可写成 `<skillname>/references/xxx.md`（带自身名前缀）。
        # 原实现靠 `HOME/.workbuddy/skills/<path>` 兜底才命中——**兜底掩盖了
        # "前缀没剥"这件事**：换个 HOME 就断，且报"文档不存在"看不出是寻址错。
        # 且**不能按目录名判前缀**：目录名会被改（复制成 cog/ 即失配），
        # 用名字当身份本身就是按字面形式寻址（AD-1）。改为"剥掉首段能命中就认"。
        if len(parts) >= 2:
            cands.append(os.path.join(SKILL, *parts[1:]))
            _pr = _PEERS.root(parts[0])
            if _pr:
                cands.append(os.path.join(str(_pr), *parts[1:]))
        for base in cands + [os.path.join(HOME, '.workbuddy', 'skills', path)]:
            if os.path.exists(base):
                if not sec:
                    return 'UNPROVEN', '无小节锚点'
                return ('OK', '') if _hit_anchor(base, sec) else ('BAD', '文档中无该小节')
        return 'BAD', '文档不存在：%s' % path
    return 'BAD', '未知落位形态 %s' % form


# ---------------- adapter：三份台账 → 三层的各自身份空间 ----------------

def _xid(rel):
    """executor id：由 ref 派生，稳定。

    R137 用 `'X-%04d' % enumerate 序号`，只要 decisions 里增删一条，
    后面所有 id 全部平移——派生不稳定，跨轮引用立刻失效。
    """
    return 'X-%s' % hashlib.sha1(rel.encode('utf-8')).hexdigest()[:6]


def from_harvest():
    """L0 观察层。身份坐标 = (载体文件, 锚点串)，由 landing 指针表达。"""
    q = _json(QUEUE, {'entries': []})
    out = []
    for e in q.get('entries', []):
        st = e.get('status', 'baseline')
        state = {'baseline': 'baseline', 'open': 'open',
                 'landed': 'landed', 'waived': 'waived'}.get(st, 'open')
        out.append({'id': e['id'], 'layer': 'L0', 'ref': e['id'],
                    'text': e.get('text', ''), 'state': state,
                    'landing': e.get('landing'),
                    # waive: 老格式无期限 → 交 L2 判 BAD，不在这里偷偷补（不造假达标）
                    'due': e.get('due'),
                    'since': e.get('at') or q.get('baseline_at') or TODAY,
                    'family': e.get('family'), 'flow': bool(e.get('flow')),
                    # 反向边：观察侧记录"我支撑了哪些规范"。没有它，
                    # 规范的 supported_by 只是单侧愿望，构不成边。
                    'supports': e.get('supports') or []})
    return out


def from_escalation():
    """L2 实现层。身份坐标 = (项目路径, 升格目标)。"""
    d = _json(ESC, {'decisions': {}})
    out = []
    for rel, v in sorted(d.get('decisions', {}).items()):
        dec = v.get('decision')
        state = {'promote': 'landed', 'merge': 'landed',
                 'refactor': 'adjudicated', 'waive': 'waived'}.get(dec, 'open')
        out.append({'id': _xid(rel), 'layer': 'L2', 'ref': rel,
                    'text': v.get('note', ''), 'state': state,
                    'landing': ('skill:bid-tech-proposal/scripts/%s%s' % (
                        v['target'],
                        ('#' + str(v['anchor'])) if v.get('anchor') else ''))
                    if v.get('target') else None,
                    'due': v.get('due'), 'since': (v.get('at') or TODAY)[:10],
                    'decision': dec})
    return out


def from_candidates():
    """L2 射程的另一半：scan 到但**尚未裁定**的候选。

    R138 的 L2 只读 decisions，于是射程 = 已裁定集。未裁定候选不在里面，
    所以"零欠账"只证明"已裁定的都合规"，不证明"没有漏裁的"。
    快照由 escalate --audit 机制生成，不手填。

    state 用 open：未裁定≠无欠账，它是要在 RECHECK_DAYS 内裁掉的出口欠账。
    """
    d = _json(CANDS, {'candidates': []})
    led = (_json(ESC, {'decisions': {}}) or {}).get('decisions', {})
    out = []
    for c in d.get('candidates', []):
        if c.get('decided') or c['path'] in led:
            continue
        out.append({'id': _xid(c['path']), 'layer': 'L2', 'ref': c['path'],
                    'text': '未裁定候选（%s）' % c.get('level'),
                    'state': 'open', 'landing': None, 'due': None,
                    'since': (d.get('scanned_at') or TODAY)[:10],
                    'decision': None})
    return out


def from_state():
    """L1 规范层。身份坐标 = 符号（门禁消费点名）。"""
    d = _json(STATE, {'objects': []})
    out = []
    for o in d.get('objects', []):
        st = o.get('state', 'candidate')
        state = {'candidate': 'open', 'evaluation': 'adjudicated'}.get(
            st, 'verified' if str(st).startswith('formal') else 'open')
        ref = o.get('gate_consumer_ref') or o.get('gate_consumer')
        dd = o.get('decision_diffs') or []
        # 出处与支撑**由数据派生**，不由人填：
        #   decision_diffs 存在 → 观察来源成立（origin=observation），观察 id 由它派生
        #   显式 supported_by → harvest 来源
        #   两者都无 → origin=None（未声明，判欠账）
        sb = ['D-%s-%d' % (o.get('id'), i) for i in range(1, len(dd) + 1)] \
            if dd else list(o.get('supported_by') or [])
        origin = o.get('origin') or ('observation' if dd else
                                     ('harvest' if sb else None))
        out.append({'id': 'P-%s' % o.get('id'), 'layer': 'L1', 'ref': o.get('id', ''),
                    'text': o.get('note') or '', 'state': state,
                    # gate_consumer 是**字符串**（消费点名），不是布尔。R137 首版当布尔，
                    # 4 条 formal 被判"无消费证据"——第 26 条按字面类型寻址的第 8 次。
                    # gate_consumer_ref 是补全字段：消费点 + 锚点，证"消费的是这一条"。
                    'landing': ('gate:%s' % ref) if ref else None,
                    'due': o.get('due'), 'since': o.get('since') or TODAY,
                    'count': o.get('count'), 'gate_consumer': o.get('gate_consumer'),
                    'supported_by': sb,
                    # 出处声明：dialog|harvest|observation。缺=未声明出处，
                    # 与"没有出处"不同——后者是事实，前者是欠账。
                    'origin': origin,
                    'origin_ref': o.get('origin_ref'),
                    'decision_diffs': len(o.get('decision_diffs') or [])})
    return out


def from_decisions():
    """L0 观察层之三：state.json 的 decision_diffs（评估态内修正记录）。

    为什么需要它：4 条 formal 规范声称"来自实践"，其证据一直躺在
    decision_diffs 里（type=拦下缺陷/修正判据 + evidence + pointer），
    却从未投影成 L0 对象——于是 L0→L1 边零实例，而边零实例被当成
    "规范本来就不需要支撑"（我给的自授豁免）。

    真相是：证据存在，只是没有进模型。派生即可，不需要人补字段。
    这也是"派生与创作分离"：来源由数据算出来，不由人回忆着写。

    pointer 能否解析决定 state；不能解析的不假装已落位（landing=None），
    但它作为**观察**仍然存在，仍可支撑规范——观察的载体与观察本身是两件事。
    """
    d = _json(STATE, {'objects': []})
    out = []
    for o in d.get('objects', []):
        for i, dd in enumerate(o.get('decision_diffs') or [], 1):
            ptr = (dd.get('pointer') or '').strip()
            landing, state = None, 'baseline'
            if ptr:
                spec = 'doc:' + ptr
                if resolve(spec)[0] == 'OK':
                    landing, state = spec, 'landed'
            out.append({'id': 'D-%s-%d' % (o.get('id'), i), 'layer': 'L0',
                        'ref': 'D-%s-%d' % (o.get('id'), i),
                        'text': '%s：%s' % (dd.get('type') or '', dd.get('evidence') or ''),
                        'state': state, 'landing': landing, 'due': None,
                        # at 是复用计数（3/3）不是日期。不许把计数当时间用——
                        # 那正是"定位信息被压成计数"的同一种错。无时钟记 NULL。
                        'since': None, 'family': None, 'flow': False,
                        'supports': [o.get('id')],
                        'exit_exempt_reason': 'decision_diff 无日期字段（at 是复用计数），'
                                              '出口律不可判；不假装刚建'})
    return out


def from_observations():
    """L0 观察层之二：由 L2 裁定派生的观察（R138 建 L2→L0 反馈边）。

    R138 实测 L2→L0 边零实例：escalate 每次裁定都产生"这里有个什么形态"的观察，
    但只存在 note 里，从未落盘为 L0 条目，于是下一轮同一形态从零发现。
    本 adapter 让这条边有实例，且由裁定自动派生（人不需要额外输入）。

    state 用 baseline 而非 open：观察是"看到了什么"，本身待纳入，
    不该进 H1（未落位增量）的分母；但它有 landing，故 L1 的 H3 会检查其可解析性。
    """
    d = _json(OBS, {'observations': []})
    out = []
    for o in d.get('observations', []):
        tgt = o.get('target')
        out.append({'id': o['id'], 'layer': 'L0', 'ref': o['id'],
                    'text': o.get('text', ''), 'state': 'baseline',
                    'landing': ('skill:bid-tech-proposal/scripts/%s' % tgt) if tgt else None,
                    'due': None, 'since': o.get('at') or TODAY,
                    'family': None, 'flow': False,
                    # 可追溯：记**哪条裁定**（rel），不是 True。压成布尔就丢了
                    # "这条观察出自哪条裁定"——反向核对无从做起，边只剩单向。
                    'from_decision': o.get('rel')})
    return out


def load():
    """三层分表。对象只能存在于自己那张表里——层由表决定，不可能标错。

    R137 用 `kind` 字段区分，那是**数据字段**，可被误填/伪造；判据按 label 分派，
    等于让被检对象自己声明"我该用哪套判据"。
    """
    return {'L0': from_harvest() + from_observations() + from_decisions(),
            'L1': from_state(),
            # L2 射程 = 已裁定 ∪ 扫描到未裁定。只读 decisions 时射程恒等于
            # 已裁定集，"零欠账"只证明"已裁定的都合规"，不证明"没有漏裁的"。
            'L2': from_escalation() + from_candidates()}


def flat(tiers=None):
    tiers = tiers or load()
    return tiers['L0'] + tiers['L1'] + tiers['L2']


# ---------------- 六判据 ----------------

def check_consumption(o, root=None):
    """L1。landed/verified 必在本层存在性判据上成立。

    分派依据是 `layer`（由所在表决定），不是 `kind` 标签。三层的存在性判据
    本来就不同，这是分层的必然——不是"需要统一的差异"。
    """
    if o['state'] not in ('landed', 'verified'):
        return None
    if o.get('flow'):
        # 非认知条目（复验记录/流水）不构成认知，也就不欠消费证据（A0 信息差律）。
        return None

    if o['layer'] == 'L2':
        if not root:
            return ('UNPROVEN', '%s 无项目根，指针有效性无法核' % o['id'])
        txt = _read(os.path.join(root, o['ref']))
        if not txt:
            # M1 判据量对齐（R151 裁定）：本判据的缺陷量是"双轨"（项目侧与 skill 侧
            # 各有一份实现），不是"项目侧文件在不在"。文件不在有三种可能：
            #   已删（上收成功，比薄壳更彻底）/ 路径写错（坏）/ 跨根运行（中性）。
            # 三者在数据上不可区分 → 只能 UNPROVEN，不得判 BAD 冒充"已证伪"。
            # 旧实现判 BAD，于是"在 skill 目录跑 gate"必然误报 2 条（射程≠全集的反面：
            # 判据把参照系错配当缺陷）。须给 L2 条目补归属域 project 才能升级为可判。
            #
            # R239 补出口：**上收成功的物理形态就是"项目侧消失 + skill 侧有参数化实现"**。
            # 原实现读到项目侧没有就一律 UNPROVEN，于是任何被清理过的项目都会把
            # 晋级裁定变成永久未证明——"项目侧删了"这件事永远换不来收口，这就是
            # 判据自己制造的挂账（用户判据：挂账不得变成另一种不处置）。
            # 故此处不在项目侧停死：转核 skill 侧落位（target + 锚点），能证明即收口。
            # fail-closed 不变：skill 侧也证明不了，仍旧 UNPROVEN，不默认通过。
            _land = o.get('landing') or ''
            if _land:
                _st, _why = resolve(_land)
                if _st == 'OK':
                    return None
            return ('UNPROVEN',
                    '%s 项目侧无此文件且 skill 侧落位未证明（已删/路径错/根不对'
                    '三者须由 target+锚点区分）：%s' % (o['id'], o['ref']))
        if 'runpy.run_path' in txt and 'SKILL_SCRIPTS' in txt:
            return None
        return ('BAD', '%s 声称已上收但项目侧仍是独立实现（双轨）' % o['id'])

    if not o.get('landing'):
        # 压根没有消费证据 ≠ 指向了错地址。前者 UNPROVEN，后者 BAD。
        return ('UNPROVEN', '%s 已达 %s 但无任何消费证据' % (o['id'], o['state']))
    st, why = resolve(o.get('landing') or '')
    if st == 'BAD':
        return ('BAD', '%s 落位不可解析：%s' % (o['id'], why))
    if st == 'UNPROVEN':
        return ('UNPROVEN', '%s 落位未证明：%s' % (o['id'], why))
    return None


def check_term(o):
    """L2。挂账与进行中的裁定必须有期限；**到期即必须复核**。

    分级按语义：waived 无期限/逾期是 BAD（永久豁免＝账永远挂着，是第 2 次复现的
    硬缺陷）；adjudicated 逾期是 DEBT（refactor 是定期动作，到期未复核是欠账不是
    作弊——但必须报出来，否则"有期限"就成了装饰，期限一到静默跳过）。
    R138 修：此前 adjudicated 只查"有没有 due"，不查"过没过期"，于是
    X-0009（2026-12-02 到期）到期也不报——期限字段存在但从不生效。
    """
    if o['state'] == 'waived':
        if not o.get('due'):
            return ('BAD', '%s 挂账无期限（无期即永久豁免）' % o['id'])
        if o['due'] < TODAY:
            return ('BAD', '%s 挂账逾期（%s）' % (o['id'], o['due']))
        return None
    if o['state'] == 'adjudicated':
        if not o.get('due'):
            return ('BAD', '%s 裁定进行中但无期限（refactor 不是消债，是定期）' % o['id'])
        if o['due'] < TODAY:
            return ('DEBT', '%s 定期复核已到期（%s），未复核' % (o['id'], o['due']))
    return None


def check_exit(o):
    """L3。baseline/open 不是豁免，是未纳入；超期未动即出口欠账。

    声明过 exit_exempt_reason 的对象不判——但那是**声明**，不是静默跳过：
    豁免对象计入 L6 的 SKIP 名单，看得见。
    """
    if o['state'] not in ('baseline', 'open'):
        return None
    if o.get('exit_exempt_reason') or not o.get('since'):
        return None
    # R236/#41 时间依赖收敛：母规则要求「判据只依赖已发生的事件及其序，
    # 墙钟不得进入判定」。同文件 check_waived/check_adjudicated/check_term
    # 一律用模块基准日 TODAY（= 观测时的事件锚，先取出再比较），唯独此处
    # 把 datetime.now() 直接写进 if test——同一判据量两种形态，检测器判红。
    # 修法与 time_dependence.S3 正例一致：先算 elapsed，再比较；基准日仍是
    # TODAY（可被测试注入），不引入新的墙钟调用，语义（停留天数）不变。
    try:
        d0 = datetime.strptime((o.get('since') or TODAY)[:10], '%Y-%m-%d')
        d1 = datetime.strptime(TODAY[:10], '%Y-%m-%d')
    except Exception:
        return None
    elapsed_days = (d1 - d0).days
    if elapsed_days <= RECHECK_DAYS:
        return None
    return ('DEBT', '%s 在 %s 停留超过 %d 天未裁定' % (o['id'], o['state'], RECHECK_DAYS))


def _base(p):
    return re.sub(r'[_\-\s]', '', os.path.splitext(os.path.basename(p or ''))[0]).lower()


def _skill_base(spec):
    """从落位指针取 skill 侧文件名基；非 skill: 形态返回 None。

    多值（R151）：list 逐项取，返回**首个**可解析的 skill 载体基。
    这里取首个而非全部，是因为调用方（L4 check_cross）判"载体是否退役"——
    一条观察若同时挂在多个 skill 载体上，任一载体退役即应报跨层不一致，
    故把多值展开后逐个比对才是正确功（见 check_cross 的 list 处理）。
    """
    if isinstance(spec, (list, tuple)):
        return None  # 由 check_cross 逐项展开，此处不折叠
    if not spec or ':' not in spec:
        return None
    form, val = spec.split(':', 1)
    if form != 'skill':
        return None
    return _base(val.split('#')[0])


def check_cross(tiers):
    """L4。沿 L0→L2 判：观察声称 verified，其 skill 载体不得已退役/挂账。

    多值（R151）：一条观察可挂多个 skill 载体，逐项展开比对——
    任一载体退役即报跨层不一致（不因另一个载体健康而放行）。
    """
    def _bases(spec):
        items = spec if isinstance(spec, (list, tuple)) else [spec]
        return [k for k in (_skill_base(x) for x in items) if k]

    gone = {}
    for o in tiers['L2']:
        if o['state'] in ('retired', 'waived'):
            for k in _bases(o.get('landing')):
                gone[k] = o
    bad = []
    for o in tiers['L0']:
        if o['state'] != 'verified':
            continue
        for k in _bases(o.get('landing')):
            if k in gone:
                bad.append('%s 声称 verified，但载体 %s 处于 %s（跨层不一致）'
                           % (o['id'], gone[k]['ref'], gone[k]['state']))
    return bad


def edge_instances(tiers):
    """三边的**双向**实例。可追溯 = 双向：甲声称指向乙，乙必须记录甲。

    单侧声明只是甲的愿望，不是边。R138 的边计数是
    `sum(1 for o in L1 if o.get('supported_by'))`——数"有字段的条数"，
    既没验证对方存在，也没验证对方承认。那报出来的实例数是虚的。

    返回 {key: {'pairs': [(src,dst)], 'one_sided': [why], 'universe': [id]}}
    """
    L0 = {o['id']: o for o in tiers['L0']}
    L1 = {o['id']: o for o in tiers['L1']}
    L2 = {o['id']: o for o in tiers['L2']}
    res = {}

    # ── L0→L1 归纳：规范声明 supported_by；观察侧 supports 须回指 ──
    pairs, one, dom = [], [], []
    for p in tiers['L1']:
        if p['state'] == 'retired':
            continue
        o = p.get('origin')
        if not o:
            # 只对**已成立**的规范要求出处。候选规范还没声称成立，
            # 逼它先报出处只会催生编造。
            if p['state'] in ('verified', 'landed'):
                one.append('%s 已成立但未声明出处（origin 缺）：出处未声明 ≠ 无需出处'
                           % p['id'])
            continue
        if o not in ('harvest', 'observation'):
            # dialog：出处是对话，须能指到轮次；不参与本边（没有 L0 对象）
            if not p.get('origin_ref'):
                one.append('%s origin=dialog 但未记 origin_ref（哪一轮），出处不可核'
                           % p['id'])
            continue
        dom.append(p['id'])
        ids = p.get('supported_by') or []
        if not ids:
            one.append('%s origin=%s 但无 supported_by（声称源于实践却说不出是哪条）'
                       % (p['id'], o))
            continue
        for eid in ids:
            e = L0.get(eid)
            if not e:
                one.append('%s supported_by 指向不存在的观察 %s' % (p['id'], eid))
            elif p['ref'] not in (e.get('supports') or []):
                one.append('%s→%s 单侧：观察未把该规范列进 supports' % (p['id'], eid))
            else:
                pairs.append((p['id'], eid))
    res['L0->L1'] = {'pairs': pairs, 'one_sided': one, 'universe': dom}

    # ── L1→L2 实现：规范声明 gate_consumer；门禁侧须真判它 ──
    pairs, one, dom, na = [], [], [], []
    for p in tiers['L1']:
        if p['state'] not in ('verified', 'landed'):
            continue
        dom.append(p['id'])
        gc = p.get('gate_consumer')
        if not gc:
            one.append('%s 已成立但无实现承载（无 gate_consumer）' % p['id'])
            continue
        st, why = resolve(p.get('landing') or '')
        if st == 'NA':
            # R163：落位指向 peer skill 而此宿主无该 peer ⇒ 该边不适用，
            # 不算单边（单边是"声明了却没兑现"，不适用是"声明的前提不存在"）。
            na.append(p['id'])
            continue
        if st != 'OK':
            one.append('%s 声明实现 %s，反向核验 %s：%s' % (p['id'], gc, st, why))
            continue
        pairs.append((p['id'], gc.split('#')[0]))
    res['L1->L2'] = {'pairs': pairs, 'one_sided': one, 'universe': dom,
                     'not_applicable': na}

    # ── L2→L0 反馈：执行侧 yields；观察侧 from_decision 须回指 ──
    pairs, one, dom = [], [], []
    obs = [o for o in tiers['L0'] if o.get('from_decision')]
    for x in tiers['L2']:
        if x['state'] not in ('landed', 'adjudicated'):
            continue
        dom.append(x['id'])
        ys = [o for o in obs if o['from_decision'] == x['ref']]
        if not ys:
            one.append('%s 已执行但未回流观察（feedback 缺失）' % x['id'])
            continue
        for o in ys:
            pairs.append((x['id'], o['id']))
    for o in obs:
        if not any(x['ref'] == o['from_decision'] for x in tiers['L2']):
            one.append('%s 声称来自裁定 %s，但 L2 无此对象（单侧）'
                       % (o['id'], o['from_decision']))
    res['L2->L0'] = {'pairs': pairs, 'one_sided': one, 'universe': dom}
    return res


def check_layers(tiers):
    """L5。层完备性：边必须有**双向**实例，契约（方向/基数/可空性）来自数据。

    三条纪律，各自治一个已发生的病：
      ① 可空性来自 edge-contracts.json，不来自源码常量——源码里的 True 一次改动
         就能让欠账消失，那是判据自授权限。可空还必须有期限，无期即永久豁免。
      ② 实例必须双向，单侧声明不计——否则报出的边数是"许愿数"。
      ③ 域为空必须单列 SKIP，不并入 PASS——射程为空而报通过，是恒绿判据。
    """
    res = {'edge_empty': [], 'edge_ok_empty': [], 'edge_skip': [], 'one_sided': [],
           'orphan': [], 'pending': [], 'n_edges': {}, 'coverage': []}
    inst = edge_instances(tiers)
    for e in EDGES_frozen():
        k = e['key']
        d = inst[k]
        n = len(d['pairs'])
        res['n_edges'][k] = n
        res['one_sided'].extend(d['one_sided'])
        # 射程自报：域内每个对象都被逐一评估（要么成边、要么进 one_sided）
        res['coverage'].append({'criterion': 'L5:%s' % k, 'domain': len(d['universe']),
                                'scanned': len(d['universe']),
                                'pairs': n, 'one_sided': len(d['one_sided'])})
        if n:
            continue
        if not d['universe']:
            res['edge_skip'].append('%s 域为空（%s）——无适用对象，不判通过'
                                    % (k, e['universe_rule'] or '未声明'))
        elif e['nullable']:
            if not e['due']:
                res['edge_empty'].append('%s 声明可空但无期限（自授无期豁免）' % k)
            elif e['due'] < TODAY:
                res['edge_empty'].append('%s 可空豁免已过期（%s）：%s'
                                         % (k, e['due'], e['empty_reason'][:44]))
            else:
                res['edge_ok_empty'].append('%s 零实例，挂账至 %s（撤销条件：%s）'
                                            % (k, e['due'], e['empty_reason'][:36]))
        else:
            res['edge_empty'].append('%s 零实例：%s' % (k, e['contract'][:40]))

    # 孤儿：已成立的规范双向都无边
    sup = {a for a, _ in inst['L0->L1']['pairs']}
    imp = {a for a, _ in inst['L1->L2']['pairs']}
    for o in tiers['L1']:
        if o['state'] == 'retired' or o['id'] in sup or o['id'] in imp:
            continue
        if o['state'] in ('verified', 'landed'):
            res['orphan'].append('%s（%s）已成立却既无观察支撑也无实现'
                                 % (o['id'], o['state']))
        else:
            res['pending'].append('%s（%s）待实现' % (o['id'], o['state']))
    return res


# 判据注册表：L6 射程自证的对象。每个判据必须声明 APPLIES（适用层）。
CRITERIA = (
    {'id': 'L1', 'fn': 'check_consumption', 'applies': ('L0', 'L1', 'L2'),
     'note': '存在性证据，三层各用本层判据'},
    {'id': 'L2', 'fn': 'check_term', 'applies': ('L0', 'L1', 'L2'),
     'note': '期限与逾期'},
    {'id': 'L3', 'fn': 'check_exit', 'applies': ('L0', 'L1', 'L2'),
     'note': '出口律'},
    {'id': 'L4', 'fn': 'check_cross', 'applies': ('L0', 'L2'),
     'note': '沿 L0→L2 的跨层一致'},
    {'id': 'L5', 'fn': 'check_layers', 'applies': ('L0', 'L1', 'L2'),
     'note': '层完备与孤儿'},
)


def check_source_scope():
    """每个真源：文件里的记录数 vs 适配器载入数。差额必须为声明过的形态过滤。

    这是"扫到 vs 扫全"在**数据入口**上的机检。R137 门禁读 R65 而报 PASS，
    根因就是入口少扫却无人对比"文件里有多少 / 我读到多少"。
    任何适配器悄悄收窄范围，这里立刻红。
    """
    rows, bad = [], []
    q = _json(QUEUE, {'entries': []})
    rows.append(('harvest-queue', len(q.get('entries') or []), len(from_harvest())))
    s = _json(STATE, {'objects': []})
    rows.append(('state', len(s.get('objects') or []), len(from_state())))
    e = _json(ESC, {'decisions': {}})
    rows.append(('escalation-ledger', len(e.get('decisions') or {}),
                 len(from_escalation())))
    o = _json(OBS, {'observations': []})
    rows.append(('escalation-observations', len(o.get('observations') or []),
                 len(from_observations())))
    c = _json(CANDS, {'candidates': []})
    cands = c.get('candidates') or []
    led = (e.get('decisions') or {})
    # 快照里已裁定的部分由 from_escalation 载入，未裁定的由 from_candidates 载入
    cov = len([1 for x in cands if x.get('decided') or x['path'] in led]) \
        + len(from_candidates())
    rows.append(('escalation-candidates', len(cands), cov))
    for name, total, loaded in rows:
        if loaded < total:
            bad.append('%s 文件 %d 条，适配器仅载入 %d 条（漏扫 %d）'
                       % (name, total, loaded, total - loaded))
    return {'rows': rows, 'bad': bad}


def check_scope(tiers):
    """L6。射程自证：判据的域由声明推导，不由判据自己的过滤条件推导。

    这是元判据。R137 的门禁读了 R65 而不是最新轮（段头粘连导致正则匹配不到），
    根因不是正则写错，而是**判据不知道自己的全集是什么**——扫到旧数据即报 PASS。
    射程不自证，全绿无意义（作用域两层：形态 × 射程；射程外不报缺陷、只报通过）。

    R139 补：不只问"每层有没有判据覆盖"，还问"每条判据的域里有没有被它漏掉的"。
    """
    present = {k for k in LAYER_IDS if tiers.get(k)}
    uncovered = []
    for c in CRITERIA:
        miss = present - set(c['applies'])
        if miss:
            uncovered.append('%s(%s) 未覆盖层 %s' % (c['id'], c['fn'], sorted(miss)))
    blind = []
    for lv in present:
        if not any(lv in c['applies'] for c in CRITERIA):
            blind.append(lv)
    short = [x for x in (tiers.get('_coverage') or []) if x['scanned'] < x['domain']]
    src = check_source_scope()
    return {'layers_present': sorted(present), 'uncovered': uncovered, 'blind': blind,
            'covered_ratio': round(1.0 - len(blind) / max(1, len(present)), 2),
            'coverage': tiers.get('_coverage') or [], 'short': short,
            'source_scope': src['rows'], 'source_bad': src['bad']}


def audit(root=None):
    tiers = load()
    objs = flat(tiers)
    l1b, l1u, l2, l3 = [], [], [], []
    for o in objs:
        r = check_consumption(o, root)
        if r and r[0] == 'BAD':
            l1b.append(r[1])
        elif r:
            l1u.append(r[1])
        r = check_term(o)
        if r:
            # 已证伪进 l2（硬），到期未复核进 l3（欠账）——两者性质不同，
            # 混在一起会让"定期复核"看起来和"挂账无期"一样严重，失去分级意义。
            (l2 if r[0] == 'BAD' else l3).append(r[1])
        r = check_exit(o)
        if r:
            l3.append(r[1])
    l4 = check_cross(tiers)
    l5 = check_layers(tiers)
    # 射程自报要先有 L5 的域数据，再交给 L6 汇总——顺序反了 L6 就只看得到层覆盖
    tiers['_coverage'] = l5['coverage']
    l6 = check_scope(tiers)
    by_layer = {}
    for o in objs:
        by_layer.setdefault(o['layer'], {}).setdefault(o['state'], 0)
        by_layer[o['layer']][o['state']] += 1
    return {'objects': len(objs), 'by_layer': by_layer,
            'l1_bad': l1b, 'l1_unproven': l1u, 'l2_term': l2, 'l3_exit': l3,
            'l4_cross': l4, 'l5_edge_empty': l5['edge_empty'],
            'l5_edge_ok_empty': l5['edge_ok_empty'],
            'l5_edge_skip': l5['edge_skip'], 'l5_one_sided': l5['one_sided'],
            'l5_orphan': l5['orphan'], 'l5_pending': l5['pending'],
            'l5_edges': l5['n_edges'], 'l6_scope': l6,
            'errors': (len(l1b) + len(l2) + len(l4) + len(l5['orphan'])
                       + len(l5['one_sided']) + len(l6['source_bad'])),
            'debt': (len(l1u) + len(l3) + len(l5['edge_empty']) + len(l5['pending'])
                     + len(l6['blind']) + len(l6['short']))}


# ---------------- 迁移合法性（唯一状态机的执法点） ----------------

def legal(frm, to):
    return (frm, to) in TRANSITIONS


def transition(o, to, why, due=None):
    if not legal(o['state'], to):
        raise ValueError('非法迁移 %s: %s → %s' % (o['id'], o['state'], to))
    return {'id': o['id'], 'from': o['state'], 'to': to, 'why': why,
            'due': due, 'at': TODAY}


def sweep(objs):
    """非认知条目（flow）批量退役。这是出口的机械部分，不代判语义。"""
    moved = []
    for o in objs:
        if o['state'] == 'baseline' and o.get('flow'):
            moved.append(transition(o, 'retired', '非认知条目（流水记录），不构成欠账（A0）'))
    return moved


# ---------------- 落位派生（把"凭记忆写"换成"从候选里选"） ----------------

def suggest(limit=8, topn=3):
    """未落位条目的候选载体。

    落位为什么老是错位：harvest.py 明写"landing 必须由人或 agent 填"——
    而落位信息在认知产生时**本来就是已知的**（这条认知是从哪个判据缺陷得出的），
    却被压成人的记忆，再凭记忆写一个字符串。这是"派生被当创作"，必然错。

    本函数把候选产出来，人只做确认。派生与创作分离。
    """
    import difflib
    # R163：落位候选的扫描根 = 自身 scripts/references + peer 的（若有）。
    # peer 缺失时它就少两个根，候选面变小但**不报错**——候选是提示不是判据。
    roots = [os.path.join(SKILL, 'scripts'),
             os.path.join(SKILL, 'references')]
    _PEERS.add_all(roots, 'bid-tech-proposal', 'scripts', 'references')
    files = []
    for r in roots:
        for dp, dns, fns in os.walk(r):
            dns[:] = [d for d in dns if d not in ('__pycache__', 'archive', 'negatives', '.rollback')]
            for fn in fns:
                if fn.endswith(('.py', '.md')) and '.bak' not in fn:
                    files.append(os.path.join(dp, fn))
    out = []
    n = 0
    # 先给 open（增量欠账）派候选，再退到 baseline（存量导入）。
    # 只看 baseline 时，171 条存量会淹没 3 条真正待落位的增量——
    # 判据的射程顺序决定了人看到什么，这和"最新轮 vs 旧轮"是同一个问题。
    order = [e for e in from_harvest() if e['state'] == 'open'] + \
            [e for e in from_harvest() if e['state'] == 'baseline']
    for e in order:
        if e.get('landing') or e['state'] not in ('baseline', 'open'):
            continue
        t = re.sub(r'\s', '', e['text'])
        if len(t) < 6:
            continue
        scored = []
        for f in files:
            s = re.sub(r'\s', '', _read(f))
            if len(s) < 200:
                continue
            m = difflib.SequenceMatcher(None, t, s, autojunk=False).find_longest_match(
                0, len(t), 0, len(s))
            if m.size >= 8:
                scored.append((m.size, f, s[m.b:m.b + m.size]))
        scored.sort(reverse=True)
        if scored:
            out.append({'id': e['id'], 'text': e['text'][:50],
                        'cands': [(x[0], x[1].replace(HOME + '/.workbuddy/skills/', ''),
                                   x[2][:26]) for x in scored[:topn]]})
        n += 1
        if n >= limit:
            break
    return out


# ---------------- 自证：判别力 ----------------

def selftest():
    """同一骨架只改一个变量，判定必须变。"""
    import tempfile
    tmp = tempfile.mkdtemp()
    good = os.path.join(tmp, 'good.py')
    io.open(good, 'w', encoding='utf-8').write('# 载体不变性：同一量只有一个家\n')
    cases = [
        ('真实落位（有锚点）', 'skill:%s#载体不变性' % good, 'OK'),
        ('文件在但无锚点', 'skill:%s' % good, 'UNPROVEN'),
        ('有锚点但文中没有', 'skill:%s#量子完备性' % good, 'BAD'),
        ('文件不存在', 'skill:%s' % os.path.join(tmp, 'nope.py'), 'BAD'),
        ('挂账无期限', 'waive:项目专用不可移植', 'BAD'),
        ('挂账有期限未到', 'waive:项目专用不可移植@2099-01-01', 'OK'),
        ('挂账已逾期', 'waive:项目专用不可移植@2020-01-01', 'BAD'),
        ('原则消费点：执行器可调用', 'gate:rotate_archive', 'OK'),
        ('原则消费点：不存在', 'gate:no_such_fn_xyz', 'BAD'),
    ]
    bad = 0
    for label, spec, want in cases:
        got, why = resolve(spec)
        ok = got == want
        bad += 0 if ok else 1
        print('  %-18s → %-9s %s' % (label, got, 'OK' if ok else 'FAIL(应 %s：%s)' % (want, why)))

    # R475：doc 锚点冷存链——迁出节锚点跟 `[已归档]` 桩落到冷存原文才算命中；
    # 冷存不含该锚点/仅桩文字提及均判 False（防「桩文字冒充承载」假阳性）。
    _sk = os.path.join(tmp, 'cold-skill')
    os.makedirs(os.path.join(_sk, 'references'), exist_ok=True)
    os.makedirs(os.path.join(_sk, 'archive', 'cold'), exist_ok=True)
    io.open(os.path.join(_sk, 'archive', 'cold', 'x.md'), 'w',
            encoding='utf-8').write('## 16. 锚点示例\n\n正文只剩这一段。\n')
    _doc = os.path.join(_sk, 'references', 'd.md')
    io.open(_doc, 'w', encoding='utf-8').write(
        '## [已归档] 16. 锚点示例\n\n'
        '> [已归档] 16. 锚点示例 · 24 B → archive/cold/x.md\n\n暖层无正文。\n')
    for label, doc, anchor, want in (
            ('冷存链命中', _doc, '16. 锚点示例', True),
            ('冷存不含锚点', _doc, '量子完备性', False),
            ('桩文字不冒充承载', _doc, '已归档', False)):
        got = _hit_anchor(doc, anchor)
        bad += 0 if got == want else 1
        print('  %-18s → %-9s %s' % (label, '命中' if got else '未命中',
                                      'OK' if got == want else 'FAIL(应 %s)' % want))

    # R492：整卷冷迁桩第二载体（无 → 箭头，「全文逐字见 `archive/cold/x.md`」）。
    # 与 R475 冷存链同族修复：整卷冷迁的落位锚点跟桩到冷存原文解析。
    _r492nl = chr(10)
    _doc_whole = os.path.join(_sk, 'references', 'd_whole.md')
    io.open(_doc_whole, 'w', encoding='utf-8').write(
        '## [已归档] 57 · 集合量与基数' + _r492nl + _r492nl +
        '> [已归档] 全文逐字见 `archive/cold/x.md`。' + _r492nl)
    for label, anchor, want in (
            ('整卷桩冷存命中', '16. 锚点示例', True),
            ('整卷桩冷存不含', '量子完备性', False)):
        got = _hit_anchor(_doc_whole, anchor)
        bad += 0 if got == want else 1
        print('  %-18s → %-9s %s' % (label, '命中' if got else '未命中',
                                      'OK' if got == want else 'FAIL(应 %s)' % want))

    # 状态机：合法边放行、非法边拦截
    ob = {'id': 'T-1', 'state': 'retired', 'since': TODAY}
    try:
        transition(ob, 'verified', 'x')
        print('  %-18s → 放行 %s' % ('终态→verified', 'FAIL(应拦截)'))
        bad += 1
    except ValueError:
        print('  %-18s → 拦截 OK' % '终态→verified')
    ob2 = {'id': 'T-2', 'state': 'open', 'since': TODAY}
    try:
        transition(ob2, 'adjudicated', 'x')
        print('  %-18s → 放行 OK' % 'open→adjudicated')
    except ValueError:
        print('  %-18s → 拦截 %s' % ('open→adjudicated', 'FAIL(应放行)'))
        bad += 1

    # 出口：刚建不欠账、超期才欠账
    fresh = {'id': 'T-3', 'state': 'baseline', 'since': TODAY}
    old = {'id': 'T-4', 'state': 'baseline',
           'since': (datetime.now() - timedelta(days=RECHECK_DAYS + 1)).strftime('%Y-%m-%d')}
    a, b = check_exit(fresh), check_exit(old)
    if a is None and b and b[0] == 'DEBT':
        print('  %-18s → 拦截 OK' % '出口超期')
    else:
        print('  %-18s → %s' % ('出口超期', 'FAIL(新条报红或旧条漏报)'))
        bad += 1

    # 定期到期：adjudicated 有 due 但已过期必须报 DEBT（R138 前只查有无 due，从不生效）
    adj_late = {'id': 'T-5', 'layer': 'L2', 'ref': 'x', 'state': 'adjudicated',
                'due': (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d')}
    adj_ok = {'id': 'T-6', 'layer': 'L2', 'ref': 'y', 'state': 'adjudicated',
              'due': (datetime.now() + timedelta(days=7)).strftime('%Y-%m-%d')}
    rl, ro = check_term(adj_late), check_term(adj_ok)
    if rl and rl[0] == 'DEBT' and ro is None:
        print('  %-18s → 拦截 OK' % 'refactor 定期到期')
    else:
        print('  %-18s → %s' % ('refactor 定期到期', 'FAIL(到期不报或未到期误报)'))
        bad += 1
    adj_nodue = {'id': 'T-7', 'layer': 'L2', 'ref': 'z', 'state': 'adjudicated'}
    if (check_term(adj_nodue) or ('',))[0] == 'BAD':
        print('  %-18s → 拦截 OK' % 'refactor 无期限')
    else:
        print('  %-18s → %s' % ('refactor 无期限', 'FAIL(漏报)'))
        bad += 1

    # 层完备：已成立却无边的规范必须被抓；有待实现必须只记欠账不记错
    t_orphan = {'L0': [], 'L2': [],
                'L1': [{'id': 'P-X', 'layer': 'L1', 'ref': 'X', 'state': 'verified',
                        'supported_by': [], 'gate_consumer': None}]}
    r1 = check_layers(t_orphan)
    if r1['orphan']:
        print('  %-18s → 拦截 OK' % '已成立无边')
    else:
        print('  %-18s → %s' % ('已成立无边', 'FAIL(漏报)'))
        bad += 1
    t_pend = {'L0': [], 'L2': [],
              'L1': [{'id': 'P-Z', 'layer': 'L1', 'ref': 'Z', 'state': 'open',
                      'supported_by': [], 'gate_consumer': None}]}
    r2 = check_layers(t_pend)
    if r2['pending'] and not r2['orphan']:
        print('  %-18s → 归欠账 OK' % '候选未实现')
    else:
        print('  %-18s → %s' % ('候选未实现', 'FAIL(错记为缺陷或漏报)'))
        bad += 1
    t_ok = {'L0': [], 'L2': [],
            'L1': [{'id': 'P-Y', 'layer': 'L1', 'ref': 'Y', 'state': 'open',
                    'supported_by': [], 'gate_consumer': 'check_x'}]}
    if not check_layers(t_ok)['orphan']:
        print('  %-18s → 放行 OK' % '有实现无支撑')
    else:
        print('  %-18s → %s' % ('有实现无支撑', 'FAIL(误报)'))
        bad += 1

    # 射程自证：某层无判据覆盖必须报盲区
    blind_case = {'L0': [{'id': 'a'}], 'L1': [], 'L2': [],
                  }
    global CRITERIA
    orig = CRITERIA
    try:
        CRITERIA = tuple(c for c in CRITERIA if 'L0' not in c['applies'])
        r = check_scope(blind_case)
        if r['blind']:
            print('  %-18s → 拦截 OK' % '射程盲区')
        else:
            print('  %-18s → %s' % ('射程盲区', 'FAIL(漏报)'))
            bad += 1
    finally:
        CRITERIA = orig

    # ── 可追溯：边必须双向 ──
    def _tier(origin, sup, supports, state='verified'):
        return {'L0': [{'id': 'E1', 'layer': 'L0', 'layer_state': None,
                        'state': 'landed', 'supports': supports, 'landing': None}],
                'L1': [{'id': 'P-1', 'layer': 'L1', 'ref': 'P1', 'state': state,
                        'origin': origin, 'supported_by': sup, 'gate_consumer': None}],
                'L2': []}
    r = edge_instances(_tier('observation', ['E1'], ['P1']))
    ok = len(r['L0->L1']['pairs']) == 1 and not r['L0->L1']['one_sided']
    print('  %-18s → %s' % ('双边成立', '放行 OK' if ok else 'FAIL(当成边或误报)'))
    bad += 0 if ok else 1
    r = edge_instances(_tier('observation', ['E1'], []))
    ok = not r['L0->L1']['pairs'] and r['L0->L1']['one_sided']
    print('  %-18s → %s' % ('观察不认（单侧）', '拦截 OK' if ok else 'FAIL(计成边)'))
    bad += 0 if ok else 1
    r = edge_instances(_tier('observation', ['NOPE'], []))
    ok = any('不存在的观察' in x for x in r['L0->L1']['one_sided'])
    print('  %-18s → %s' % ('指向不存在的观察', '拦截 OK' if ok else 'FAIL(漏报)'))
    bad += 0 if ok else 1
    r = edge_instances(_tier(None, [], []))
    ok = any('未声明出处' in x for x in r['L0->L1']['one_sided'])
    print('  %-18s → %s' % ('已成立无出处', '拦截 OK' if ok else 'FAIL(漏报)'))
    bad += 0 if ok else 1

    # ── 可空性来自数据：无声明=不可空；可空必须有期限 ──
    global _C_OVERRIDE
    kept = _C_OVERRIDE
    def _lay(contract, tiers):
        globals()['_C_OVERRIDE'] = contract
        try:
            return check_layers(tiers)
        finally:
            globals()['_C_OVERRIDE'] = kept
    # 域**非空**但零实例才算"可空性"问题；域为空是 SKIP，不是可空。
    # 首版夹具用空集，判的是 SKIP 分支，四条用例全假红——夹具选错射程。
    empty = {'L0': [],
             'L1': [{'id': 'P-1', 'layer': 'L1', 'ref': 'P1', 'state': 'verified',
                     'origin': 'observation', 'supported_by': [], 'gate_consumer': None}],
             'L2': [{'id': 'X-1', 'layer': 'L2', 'ref': 'r', 'state': 'landed',
                     'due': None, 'landing': None}]}
    r = _lay({}, empty)
    ok = len(r['edge_empty']) == 3
    print('  %-18s → %s' % ('无声明零实例', '判红 OK' if ok else
                            'FAIL(默认放行：%d 红 %d skip)' % (len(r['edge_empty']),
                                                             len(r['edge_skip']))))
    bad += 0 if ok else 1
    r = _lay({'edges': {'L0->L1': {'nullable': True}}}, empty)
    ok = any('无期限' in x for x in r['edge_empty'])
    print('  %-18s → %s' % ('可空但无期限', '判红 OK' if ok else 'FAIL(自授永久豁免)'))
    bad += 0 if ok else 1
    r = _lay({'edges': {'L0->L1': {'nullable': True, 'due': '2099-01-01',
                                   'evidence': '挂账理由足够长'}}}, empty)
    ok = any('挂账至' in x for x in r['edge_ok_empty'])
    print('  %-18s → %s' % ('可空有期限', '记挂账 OK' if ok else 'FAIL(误判红)'))
    bad += 0 if ok else 1
    r = _lay({'edges': {'L0->L1': {'nullable': True, 'due': '2020-01-01',
                                   'evidence': '挂账理由足够长'}}}, empty)
    ok = any('已过期' in x for x in r['edge_empty'])
    print('  %-18s → %s' % ('可空已过期', '判红 OK' if ok else 'FAIL(过期不报)'))
    bad += 0 if ok else 1

    # ── 射程：入口漏扫必须被抓（文件 N 条，适配器只读 M 条）──
    src = check_source_scope()
    ok = all(a >= b for _n, a, b in src['rows'])
    print('  %-18s → %s' % ('入口载入量', '不超文件数 OK' if ok else 'FAIL(载入多于文件)'))
    bad += 0 if ok else 1
    print('结论：%s' % ('PASS 判别力成立' if bad == 0 else 'FAIL %d 项' % bad))
    return 0 if bad == 0 else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if '--model' in argv:
        print('== 三层模型（纵轴） ==')
        for x in LAYERS:
            print('  %s %-4s 坐标 %-24s 存在性 %-8s 真源 %s'
                  % (x['id'], x['name'], x['coord'], x['exist'], x['src']))
        print('\n== 层间边（有向 · 基数 · 契约） ==')
        for e in EDGES:
            print('  %s→%s  %-12s %-13s %s' % (e['from'], e['to'], e['rel'],
                                               e['card'], e['contract'][:52]))
        return 0
    if '--suggest' in argv:
        rows = suggest()
        print('== 未落位条目候选载体（派生候选，人只做确认） ==')
        if not rows:
            print('  无未落位条目')
        for r in rows:
            print('  %-8s %s' % (r['id'], r['text']))
            for n, f, seg in r['cands']:
                print('        %3d 字 @ %-52s 「%s」' % (n, f, seg))
        return 0
    if '--sweep' in argv:
        objs = flat()
        moved = sweep(objs)
        # 回源（M3）：退役的对象来自 L0（harvest-queue），状态必须写回那里。
        # 旧实现只写派生台账 cognition-ledger（objects 为空），于是"报退役 11 条、
        # 源里 retired 仍 0"——报告层动了、产生层没动，属报数与真值脱钩。
        ids = {m['id'] for m in moved}
        q = _json(QUEUE, {'entries': []})
        n_src = 0
        for e in (q.get('entries') or []):
            if e.get('id') in ids and e.get('status') != 'retired':
                e['status'] = 'retired'
                e['retired_by'] = 'cogledger.sweep:非认知条目（flow）'
                n_src += 1
        if n_src:
            _save(q, QUEUE)
        d = _json(LEDGER, {'version': 2, 'objects': [], 'history': []})
        d.setdefault('history', []).extend(moved)
        _save(d)
        print('批量退役 %d 条（非认知条目）；源内改 %d 条' % (len(moved), n_src))
        if len(moved) != n_src:
            print('  ⚠ 退役数与源内改动数不一致 %d≠%d：有对象不在 queue 里，须查' %
                  (len(moved), n_src))
        return 0
    out, root = None, None
    for i, a in enumerate(argv):
        if a == '--json' and i + 1 < len(argv):
            out = argv[i + 1]
        if a == '--project' and i + 1 < len(argv):
            root = argv[i + 1]
    r = audit(root)
    if out:
        io.open(out, 'w', encoding='utf-8').write(json.dumps(r, ensure_ascii=False, indent=1))
    print('== 认知台账对账（三层） ==')
    print('对象 %d；按层：%s' % (r['objects'], json.dumps(r['by_layer'], ensure_ascii=False)))
    print('层间边实例：%s' % json.dumps(r['l5_edges'], ensure_ascii=False))
    if r['l1_bad']:
        print('\nL1 存在性证据不成立 %d：' % len(r['l1_bad']))
        for x in r['l1_bad'][:8]:
            print('  ' + x)
    if r['l1_unproven']:
        print('\nL1 存在性证据未证明 %d（文件在 ≠ 认知在）：' % len(r['l1_unproven']))
        for x in r['l1_unproven'][:8]:
            print('  ' + x)
    if r['l2_term']:
        print('\nL2 期限缺失/逾期 %d：' % len(r['l2_term']))
        for x in r['l2_term'][:8]:
            print('  ' + x)
    if r['l3_exit']:
        print('\nL3 出口/定期欠账 %d（baseline 超 %d 天未裁定，或 refactor 定期已到期）：'
              % (len(r['l3_exit']), RECHECK_DAYS))
        for x in r['l3_exit'][:6]:
            print('  ' + x)
    if r['l4_cross']:
        print('\nL4 跨层不一致 %d：' % len(r['l4_cross']))
        for x in r['l4_cross'][:8]:
            print('  ' + x)
    if r['l5_edge_empty']:
        print('\nL5 层间边零实例 %d（契约要求必有不空）：' % len(r['l5_edge_empty']))
        for x in r['l5_edge_empty']:
            print('  ' + x)
    for x in r['l5_edge_ok_empty']:
        print('\nL5 边零实例但契约允许：%s' % x)
    if r['l5_orphan']:
        print('\nL5 已成立却无边 %d（声称成立却无支撑无实现）：' % len(r['l5_orphan']))
        for x in r['l5_orphan'][:8]:
            print('  ' + x)
    if r['l5_pending']:
        print('\nL5 待实现规范 %d（候选，记欠账不记错）：' % len(r['l5_pending']))
        print('  ' + '，'.join(r['l5_pending'][:8]))
    sc = r['l6_scope']
    print('\nL6 射程：层 %s 覆盖 %.0f%%%s'
          % (sc['layers_present'], sc['covered_ratio'] * 100,
             ('；盲区 %s' % sc['blind']) if sc['blind'] else ''))
    print('\n结论：%s' % ('PASS 六判据无欠账' if r['errors'] == 0 and r['debt'] == 0
                         else 'FAIL 错误 %d / 欠账 %d' % (r['errors'], r['debt'])))
    return 0 if (r['errors'] == 0 and r['debt'] == 0) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
