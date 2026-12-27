# -*- coding: utf-8 -*-
"""实践认知收割器（R134）：把"写在工作日志里的教训"变成"必须落位的条目"。

## 为什么需要它

认知插件的现有输入是**检测器自身的输出**（gate warnings / growth-ledger 标记 /
negatives 目录），它读不到"这一轮到底修了什么、犯了什么错、得出了什么结论"。
那部分只写在工作区 `.workbuddy/memory/*.md` 里——**写完就沉底**，没有任何判据
要求它变成判据、样本、名词或否决台账。这正是体系自己诊断过的形态 1（以文档代判据）：
道理写清了，但没有可自动检查的落点。

## 判据（缺陷物理量，不是"抽了多少条"）

    H1 未落位增量条数      direction=zero   H1＝open∧normative（缺省 normative）∪ 不可解析指针；pending-rule 不算载体
    H2 同族提级欠账        direction=zero   同族 ≥2 条规范认知却 0 提级（promoted：落 rule:/sample:）的族数（口径见 references/57）
    H3 落位指针不可解析    direction=zero   landing 指向的规则/样本/文档不存在
    H4 判据变更未提炼      direction=zero   判定性文件变更新于上次提炼且本轮未新增条目（这批变更尚未提炼）

口径要点：
- **不自造规则**。本脚本只抽"条目 + 证据指针"，landing 必须由人或 agent 填。
  自动生成判据 = 把机器猜测写成权威源，比漏抽更坏。
- **基线不淹没**。首次运行把既有条目全部记为 baseline（不计 H1），只对之后的新增条目
  要求落位。否则第一跑就几十条未落位，gate 长红，人会直接忽略告警——告警疲劳
  本身就是判据失效的一种。
- **append-only**。entry 一旦生成不改文本，只改 status/landing；证据指针保留原始
  文件与行号，便于回溯。

## 落位形态（七形态，必须可机检）

    单一权威源＝cogledger.LANDING_FORMS
    （rule/sample/skill/doc/gate/pending-rule/waive）；其中 pending-rule 是
    "目标已定、载体未生"（R178），不计入落位载体。常用四形态：

    rule:<母规则名>          规则真源里存在该键
    sample:<节点路径>        regression 样本节点存在（如 /meta_rules/空壳承诺）
    doc:<相对路径>#<小节>    文档小节存在（最弱，仅允许用于"认知条目"类）
    waive:<理由>@YYYY-MM-DD  显式挂账，理由不得为空且须含 @YYYY-MM-DD 期限

用法：
    python harvest.py --project <dir> [--json]
    python harvest.py --project <dir> --land H-0003 --to rule:空壳承诺
退出码：0 无未落位；1 有未落位/提级欠账/指针不可解析；2 环境错误。
"""
import argparse
import io
import json
import os
import re
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import paths as _paths  # noqa: E402


def queue_path():
    """采集队列的物理位置：**状态根**下的 references/，不是安装点。

    R245：旧实现 `QUEUE = <本文件父目录>/references/harvest-queue.json`。
    引擎/状态分离后，从 WorkBuddy 安装点跑 hook 会把队列写进安装点——
    既是「钩子写发布产物」的同类缺陷（R242 已禁止门禁写 dist），
    也让镜像各自长出一份互不同步的队列，读到的未落位数是按安装位置分裂的。
    状态根由回执声明（paths.state_root），唯一实现。
    """
    root, _ = _paths.state_root(SKILL)
    return os.path.join(str(root), 'references', 'harvest-queue.json')


def run_state_path():
    """运行时刻的落点：状态根 `.workbuddy/`，**不在载荷里**。

    R245：`last_run_at` 此前写在队列文件内，而队列是载荷的一部分 ⇒
    每跑一次 hook（会话首轮刷新缺口），载荷字节就变一次，三个宿主的回执
    立刻 stale。一次**读取动作**改写了被观察的交付物，与 R242「门禁每轮
    覆盖 dist」同族。运行时刻是状态不是认知，故移出载荷。
    """
    root, _ = _paths.state_root(SKILL)
    return os.path.join(str(root), '.workbuddy', 'harvest-run.json')


QUEUE = queue_path()
# 未归类存量的基线期限（R177）。到期后 `_untriaged` 全量判红——
# 基线是"承认存量"，不是"永久豁免"（R135：无期限挂账就是豁免）。
# 选一个季度而不是"永不到期"，是为了让这条判据本身有到期日可被追问。
UNTR_DEADLINE = '2027-03-31'
# R163：原 `BID_RULES`（写死 home 的 peer 规则真源）在现役代码里**已无消费方**
# ——只有备份文件还在用它。规则校验在 R159 迁到 cogledger._json(RULES)。
# 一个路径常量若无人消费，既不产生能力也不产生缺陷，只产生"看起来接上了"的错觉，
# 故删除；peer 规则源现由 cogledger 经 peers 解析。

sys.path.insert(0, HERE)
import peers as _PEERS      # noqa: E402
SKILL_ROOTS = [str(_PEERS.home())]      # skill: 形态的相对根（home 唯一出口在 peers）
ASSET_RE = re.compile(r'(scripts[/\\][^/\\]+\.py|references[/\\][^/\\]+\.json)$')
# 自身产出物不是判据：把它们算进变更集，H4 就变成恒真（每次运行都写队列→下次必报）。
# 这与 G3 "比两个永不相等的计数器"是同一种错：判据必须先排除自己的噪声源。
OWN_OUTPUTS = ('harvest-queue.json', '.gate-status.json', 'cognition-gaps.json',
               'cognition-hook-state.json', 'admission.json')
KEY = ('缺陷', '漏报', '误报', '假阳性', '假阴性', '纠正', '根因', '教训',
       '不得', '必须', '失效', '退化', '自证', '落位')
FAMILY = (
    ('作用域', ('作用域', '射程', '覆盖不到', '看不见', '论域', '对照集', '全集',
                '外生', '跨文档', '跨项目', '召回', 'E2', 'E3')),
    # 名词族排在判据形态之前：'一量两名'这类句子几乎必然同时含'物理量'，
    # 先到先得会把命名问题吞进判据问题（自证用例当场抓到的就是这个）。
    ('名词', ('名词', '术语', '一量两名', '一量多名', '别名')),
    ('判据形态', ('判据', '恒真', '恒假', '判别力', '量纲', '物理量', '变异',
                  '一类', '等价')),
    ('自证', ('自证', '循环', '造假', '达标', '样本', '回归', 'expect', '未观测')),
    ('派生', ('派生', '手改', '回流', '上收', '升格', '落位', '沉淀', '上收')),
    ('在场', ('在场', '换人', '记得', '人工', '依赖人')),
    ('口径', ('分母', '口径', '阈值', '指标', '未归类', '不写 0', '命名')),
    # '参数错/基准错' 归载体族：它们与 C4（隐式基准）是同一件事——
    # 量没错，取量的地址错了。这是本项目反复复现的形态，不是偶发笔误。
    ('载体', ('载体', '双轨', '两套', '并行', '入口', '转发', '参数错', '基准切错',
              '基准错', '地址')),
)
# 分类器自身也要有回归：补词最容易顺手把已有归类挤掉（先到先得）。
FAM_CASES = [
    ('作用域漏报：扫描集合不等于全集', '作用域'),
    ('判据恒真，两个计数器永不相等', '判据形态'),
    ('expect 是照着实现输出回填的', '自证'),
    ('落位形态扩到 skill: 才有可机检落点', '派生'),
    ('这条靠人记得跑，换人就不一样', '在场'),
    ('分母为 0 时判 INSUFFICIENT', '口径'),
    ('一量两名：规则名与量名不同（空壳承诺 vs 空壳节）', '名词'),
    ('两份载体并存，不知哪份权威', '载体'),
]
ITEM = re.compile(r'^\s*(?:[-*]|\d+[.、])\s*(.{12,200})$')
# 认知 vs 流水（R136）。日志里的列表项一大半是**结果记录**（"复验：标题543(+4)/表279"），
# 不是可以上升的认知。把它们当条目收进来，H5 的"未归类 50%"其实不是分类器弱，
# 而是**考卷本身不是认知题**——拿记录去考分类器，怎么补词都补不上。
# 判据偏保守：含任一因果/规范词即算认知；只有"一个都没有且以流水动词开头"才降级。
COG = ('根因', '因为', '所以', '导致', '教训', '机制', '判据', '口径', '阈值', '原则',
       '必须', '不得', '只能', '不能', '失效', '误报', '漏报', '退化', '自证', '造假',
       '一律', '凡', '若', '应当', '禁止', '系统性', '结构性', '一类', '母规则', '母题',
       '本质', '前提', '意味着', '等于', '不是', '而是')
FLOWHEAD = re.compile(r'^[*\s　]*(复验|收敛|终态|取证|台账|实测|更新|写入|生成|产出|修正|'
                      r'修复|登记|迁移|测得|校验|统计|计数|已修|已改|跑|改|补)')
# R137：形如「判别力自证：把 GOOD 换成断号 → 误伤=2」「载体自证 real 20/26」的，
# 是**复验记录**不是认知。它们含"自证/判据"等认知词，因此逃过了 COG 分拣，
# 被当成条目收进来，然后在落位环节被判"未证明"——考卷本身不是认知题。
# 判据取"标题+冒号+记录体"，不用词表：词表永远追不上新形态。
RECD = re.compile(r'^[*\s　]*[^：:]{0,14}(自证|复验|终态|写照|回归消费者|取证)[：:]')


def is_cognition(t):
    t = t.strip('*\u3000 ')
    if RECD.match(t):
        return False
    if any(k in t for k in COG):
        return True
    return not FLOWHEAD.match(t)


COG_CASES = [
    ('判别力自证：把一条 GOOD 换成断号文本 → 误伤=2', False),
    ('回归消费者：38/39 节点、107 用例、0 失败', False),
    ('判据必须先排除自己的噪声源：把自身产出算进变更集就变成恒真', True),
    ('落位形态扩到 skill: 才有可机检落点', True),
    ('载体不变性：判据报缺失须先证明找的地方是这个量唯一的家', True),
]


def cog_selftest():
    bad = 0
    for t, want in COG_CASES:
        got = is_cognition(t)
        ok = got == want
        print('%s %-46s → %s' % ('PASS' if ok else 'FAIL', t[:44], '认知' if got else '流水'))
        bad += 0 if ok else 1
    return bad
HAN = re.compile(r'[\u4e00-\u9fff]')


def _han(s):
    return len(HAN.findall(s))


# R152 入口分诊：判据从**事后批处理**移回**入库点**。
# 依据（presence decoupling 三问）：判定发生的位置若不在载体产生处，判定结果就无载体，
# 换一个人执行必然重判一遍（本轮实测：formclass 事后重判 + 入口 flow 丢弃 = 判据双源）。
# 故形态判定只保留这一处实现，formclass.py 复用本函数，不得再写第二套词表。
# 入口判别字段契约：scan_logs 判出的这些键必须随条目落盘（gate 机检，缺则判红）。
# 加字段时只改这一处 —— 判据与载体同一处声明，不会两处走偏。
DECIDED_FIELDS = ('form', 'form_by')
# 证据定域契约：evidence 必须带 project（域），否则条目无法分派落位。
# 存量（无 at 字段）此信息已在入库时被 relpath 销毁，**不可恢复**，
# 故对存量只报数不判红 —— 不因不可逆的历史损失而放弃对新条目的守卫。
EVIDENCE_REQUIRED = ('file', 'project')

FORM_MOD = re.compile(r"必须|不得|一律|永不|禁止|应当|须(?!知)|应(?!用)|要有|才算|不可|只能")
FORM_ONCE = re.compile(r"本轮|这一轮|上次|本次|刚才|今日|这一版|上轮")


# 引号/反引号内的文本是**被引述**的话语（别人的规则名、代码、他人说法），
# 不构成本条自身的语法语气。R178 实测：H-0564 的正文是
# 「母规则提级『文档可写历史常量，不得写当前状态』」——这是一条**产出陈述**
# （判据当轮就落地了 docnum.py），却被引号里的 `不得` 判成 normative 认知，
# 于是进了 H6「未归类无出口」，成为一条永远要人 triage 的假欠账。
# 量纲错：判据要的物理量是"本条谓词的语气"，实现读的却是"整串里出现过情态词"。
_QUOTED = re.compile(r"「[^」]*」|『[^』]*』|“[^”]*”|\"[^\"\n]{0,240}\"|`[^`\n]{0,240}`")


def classify_form(t):
    """规范性模态分诊：返回 (form, 命中的模态词)。form ∈ {normative, narrative}。

    判据是**语法成分**（模态助动词/否定祈使），不是主题词表——词表追不上新形态。
    一次性词（本轮/上次）出现即降 narrative：规范应无时效，"本轮必须"是记录不是律。
    被引述的片段先剥掉（`_QUOTED`）：引用别人的"不得"不是在立规范。
    """
    t = str(t or "")
    bare = _QUOTED.sub(" ", t)
    m = FORM_MOD.findall(bare)
    once = bool(FORM_ONCE.search(bare))
    return ("normative" if (m and not once) else "narrative",
            "".join(dict.fromkeys(m))[:12])


def _norm(s):
    return re.sub(r'[\s，。；：、（）()\-—·]', '', s)


# ---------------------------------------------------------------------------
# 隔离元门禁（R195/C-162）：个人数据不进共享面 —— 收割入口拦截
#
# 为什么拦截挂在收割入口而不是只做事后清理：H-0709 已证「只清队列打不赢」——
# 队列脱敏改变文本后，源文本会被当新条目再收割（seen 按文本去重的副作用）。
# 事后清理是治标；入口拦截是治本：源头漏脱敏时，个人数据在入库前被挡在共享面
# 之外，而不是先入库再靠扫描追认。token 清单私存（archive/.private-tokens.json，
# gitignored），本文件不含任何真名——拦截机制自身不得成为新的泄漏面。
# ---------------------------------------------------------------------------

def _isolation_tokens():
    """私存 token 清单装载。缺失/不可读时返回空列表（无拦截依据）。

    收割是批处理，不因私存文件缺失而全拒（fail-open）；但「清单缺失」是
    **可观测事实**，由 isolation_scan 显式报出，不在此静默吞掉。
    """
    p = os.path.join(SKILL, 'archive', '.private-tokens.json')
    if not os.path.exists(p):
        return []
    try:
        cfg = json.load(io.open(p, encoding='utf-8'))
        return [t for t in (cfg.get('tokens') or []) if t]
    except Exception:
        return []


def _has_personal_data(text, tokens):
    """候选文本是否含个人标识 token（子串匹配，与 ledger_sanitize.postcheck 同口径）。

    返回命中的 token 或 None。调用方只判「是否命中」做拦截，**不得**把命中
    的 token 值写进日志/队列——拦截动作自身不回 token，避免二次泄漏。
    """
    for tk in tokens:
        if tk and tk in text:
            return tk
    return None


def isolation_selftest(verbose=True):
    """隔离元门禁自证：拦截判据判别力＋token 清单装载（合成 token，不触真名）。"""
    def rep(ok, name, note=''):
        if verbose:
            print('  [%s] %s%s' % ('PASS' if ok else 'FAIL', name,
                                   ('  ' + note) if note else ''))
        return 0 if ok else 1
    bad = 0
    # 1) 匹配判据判别力：含 token 必命中、不含必不命中（合成 token 防泄漏真名）
    bad += rep(_has_personal_data('abc FAKE_TOK_XYZ def', ['FAKE_TOK_XYZ'])
               == 'FAKE_TOK_XYZ', '含 token 命中')
    bad += rep(_has_personal_data('clean cognition text', ['FAKE_TOK_XYZ']) is None,
               '不含 token 不命中')
    bad += rep(_has_personal_data('', ['FAKE_TOK_XYZ']) is None, '空文本不命中')
    # 2) 多 token 任一命中即拦截（判据是「含任一」，非「全含」）
    bad += rep(_has_personal_data('x TOKEN_A y', ['TOKEN_A', 'TOKEN_B']) == 'TOKEN_A',
               '多 token 任一命中')
    # 3) 空 token 清单不误伤（无拦截依据时放行，缺失由 isolation_scan 报）
    bad += rep(_has_personal_data('any text', []) is None, '空清单放行')
    # 4) token 清单装载为列表（只报项数，不报内容，防泄漏）
    toks = _isolation_tokens()
    bad += rep(isinstance(toks, list), 'token 清单装载为列表',
               '(当前 %d 项；缺失时空列表，属可观测事实)' % len(toks))
    return bad


def family_selftest():
    bad = 0
    for t, want in FAM_CASES:
        got = family_of(t)
        ok = got == want
        print('%s %-40s → %s' % ('PASS' if ok else 'FAIL', t, got))
        bad += 0 if ok else 1
    return bad


def family_probe(text):
    """族**候选**：返回 (族名, 依据)。依据 = `vocab:<命中词>` / `no-hit`。

    为什么把「族」改成候选而不是判定（R177）：
    - 族的真值是「这条认知挂在哪个母规则下」，而母规则只有**落位之后**才知道
      （`rule:<id>`）。入口给不出真值，只能给候选；
    - 旧实现把候选当真值：命中词表即定族、不命中即 `未归类`，于是**异源条目**
      （词表按本域语料训）只能落进 `未归类`，而 `未归类` 又被 esc 显式排除，
      结果它们既无族、也无提级观测面 —— 静默角落。实测 10 条迁移条目 7 条如此；
    - 修法不是扩词表（拿旧考卷给新题库打分，`retriage` 已证无效），
      而是把「依据」落盘（`family_by`，与 `form_by`/`locus_by` 同构），
      让「猜的」与「有依据的」可举证，真值交给落位反推（见 `_family_stats`）。
    """
    for fam, words in FAMILY:
        for w in words:
            if w in text:
                return fam, 'vocab:' + w
    return '未归类', 'no-hit'


def family_of(text):
    """族候选名。保留此签名：调用点只关心名字，依据另取 `family_probe`。"""
    return family_probe(text)[0]


def _locus_of(rec):
    """单条定域（位：机制/配置/样本/台账/不可判）。

    与 landing_triage.classify 共用同一张特征表——**不得各写一份**：
    两份表就是两个源，改一处另一处必然漂移（同一物理量不得两个源）。
    传入**整条 rec**：classify 判的是 text+family+form 三者合起来，
    只给 text 会丢掉已补的判别字段，把本可判的条目降成 undecidable。

    R46：返回 (locus, why, falsifiable) 三元组——旧实现只写 locus，
    locus_why/falsifiable 留 None（147 条 open 条目全缺，与 loci 权威表
    划定的「undecidable 须留理由」脱钩）。这两个字段本就由 landing_triage
    的 classify().why 与 falsifiable(locus) 给出，在此一次取齐，
    避免下游每次全量重算、也避免「写了 locus 却不写依据」静默发生。
    """
    import landing_triage as _LT
    r = _LT.classify(rec)
    locus = r.get("locus") or "undecidable"
    return (locus, r.get("why") or "", _LT.falsifiable(locus))


# 追加点必须补齐的**判别字段**（R173 由逐字段列举改为声明式清单）。
# 加字段只改这一行，不再需要在追加逻辑里补一个 if —— 那次漏 locus 就是漏在这里。
# 统一签名 rec -> value；元组顺序即依赖顺序（locus 依赖前两者已就位）。
_DISCRIMINATORS = (
    ("family", lambda r: family_of(r.get("text") or "")),
    # R177：族是候选，必须留下依据。`family_by` 与 `form_by`/`locus_by` 同构——
    # 没有依据的判定与有依据的判定，在下游看起来一样，这正是「代理量当真值」的入口。
    ("family_by", lambda r: family_probe(r.get("text") or "")[1]),
    ("form", lambda r: classify_form(r.get("text") or "")),
    ("locus", _locus_of),
)


def _sources():
    """认知来源适配层（R161）。**为什么不再直接读 .workbuddy/memory**：
    目录、列表项形态、中文门槛都是作者的工作习惯，不是认知的物理量。
    别人项目的 git log / PR review / CI 失败里同样有缺陷与根因，但一条也进不来
    —— 因为「认知来源」被当成了「目录」。适配层把来源与判定分开：
    来源只交原始条目（带可定位的 evidence），判定仍归本文件（_han/KEY/classify_form）。
    """
    import sources  # 同目录
    return sources


def scan_logs(project, only=None):
    """抽结论性条目。**判定逻辑不变**，只把「从哪读」交给 sources。

    `only`：来源白名单；None = sources.DEFAULT_SOURCES（仅 memory，与历史等价）。
    抽 git log 用 `only=('git-log',)`——显式开关而非改默认，避免一次换默认集
    把队列扩容成"这轮进来了什么"而非"这轮改了什么"。
    """
    out = []
    src = _sources()
    for it in src.collect(project, only):
        t = (it.get("text") or "").strip()
        if not t:
            continue
        if _han(t) < 8 or not any(k in t for k in KEY):
            continue
        # 判别字段在建条处一次生成（R152）：form 是入口原生字段，
        # 不再由 formclass 事后派生；flow 亦在此立标，不再在落盘时丢弃。
        form, mod = classify_form(t)
        fam_, fam_how = family_probe(t)
        # R152：证据必须携带**定域信息**。旧实现只存 relpath(fp, project)，
        # 项目根被压掉 ⇒ 条目来自哪个域不可判，落位只能靠人记（在场依赖）。
        # 同型缺陷本轮已见两次（flow 被丢、project 被压），故一次修两处：
        # evidence 增 project（项目名，非绝对路径，可移植）与 at（入库时间，
        # 用于区分"新条目须守契约"与"存量不可恢复"）。
        rec = {"text": t,
               "evidence": dict(it.get("evidence") or {}),
               "family": fam_, "family_by": fam_how, "form": form,
               "form_by": "modality:entry:" + (mod or "-"),
               "at": it.get("at") or datetime.now().strftime("%Y-%m-%d %H:%M")}
        if not is_cognition(t):
            # 流水记录保留在队列里可追溯，但不占"认知条目"槽位，不进 H2/H5 分母。
            # 与 A0 信息差律同一处理：**不构成认知的东西不算欠账**。
            rec["flow"] = True
        out.append(rec)
    return out


def backfill_decision(root):
    """历史条目回填入口判别字段（幂等）。**只补派生字段，不动 status/landing**。

    回填的意义不是"修数据"，而是让入口判定在存量上有载体：gate 的入口载体判据
    要求每条 open 条目都带 DECIDED_FIELDS，否则"判定结果没落盘"这一机制缺陷
    会在存量里永远看不见。
    """
    q = _load()
    n = 0
    for e in q['entries']:
        form, mod = classify_form(e.get('text'))
        changed = False
        if e.get('form') != form:
            e['form'], changed = form, True
        if not e.get('form_by'):
            e['form_by'], changed = 'modality:backfill:R152:' + (mod or '-'), True
        if not is_cognition(e.get('text')) and not e.get('flow'):
            e['flow'], changed = True, True
        if changed:
            n += 1
    if n:
        io.open(QUEUE, 'w', encoding='utf-8').write(
            json.dumps(q, ensure_ascii=False, indent=1))
    return {'updated': n, 'total': len(q['entries'])}


def changed_assets(project, hours=8, extra_roots=(), since=None):
    """本轮判定性文件变更集（按 mtime 窗口，不依赖 trace——trace 没有路径字段）。

    判据的用途不是"统计改了多少文件"，而是给自动提取一个**对照集**：
    改了判据就必须产生认知条目；没产生，说明这一轮的认知没被提炼。
    """
    import time
    # 截止点优先取"上次 harvest 运行时刻"——mtime 窗口会把上一轮改过的文件算进本轮，
    # 那是把累积量当增量（与 G3 恒真同族的错）。只有首次运行才退回小时窗口。
    cutoff = since if since else (time.time() - hours * 3600.0)
    roots = list(extra_roots) + [os.path.join(project, '.workbuddy')]
    out = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in ('__pycache__', '.git', 'negatives')]
            for fn in fns:
                if not fn.endswith(('.py', '.json')) or fn in OWN_OUTPUTS:
                    continue
                fp = os.path.join(dp, fn)
                try:
                    if os.path.getmtime(fp) < cutoff:
                        continue
                except OSError:
                    continue
                rel = fp.replace('\\', '/')
                if ASSET_RE.search(rel) or ('/.workbuddy/' in rel and fn.endswith('.py')
                                            and not fn.startswith('_fix')):
                    try:
                        rel_out = os.path.relpath(fp, project).replace('\\', '/')
                    except ValueError:
                        rel_out = fp.replace('\\', '/')   # 换盘符：skill 在 C:，项目在 D:
                    out.append((rel_out, os.path.getmtime(fp)))
    seen, res = set(), []
    for rel, mt in sorted(out):
        if rel in seen:
            continue
        seen.add(rel)
        res.append((rel, mt))
    return res


def _load():
    if os.path.exists(QUEUE):
        try:
            return json.load(io.open(QUEUE, encoding='utf-8'))
        except Exception:
            pass
    return {'version': 1, 'baseline_at': None, 'entries': []}


def _save(q):
    d = os.path.dirname(QUEUE)
    if not os.path.isdir(d):
        os.makedirs(d)
    json.dump(q, io.open(QUEUE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def _load_run():
    try:
        return json.load(io.open(run_state_path(), encoding='utf-8'))
    except Exception:
        return {}


def _save_run(d):
    p = run_state_path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(d, io.open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except OSError:
        pass


def _next_id(q):
    n = 0
    for e in q['entries']:
        m = re.match(r'H-(\d+)$', e.get('id', ''))
        if m:
            n = max(n, int(m.group(1)))
    return 'H-%04d' % (n + 1)


def _landing_forms(e, bad_ids):
    """该条目**可解析**的落位形态集合。空集 = 未落位。

    `bad_ids` 是「任一指针不可解析」的条目集合（R151 守恒：多值落位里有坏指针
    不算已落位，否则归属统计虚高）。这里沿用同一条守恒，不另立口径。

    `pending-rule:` **不计入**（R178）：它是"目标已定、载体未生"，不是载体本身。
    若把它算成落位形态，H1 的未落位分母会凭空下降——等于用"说了要建"冒充
    "建了"。它有自己的观测面（`_pending_rules`），两者不互相顶替。
    """
    L = e.get('landing')
    if not L or e.get('id') in bad_ids:
        return set()
    vals = L if isinstance(L, list) else [L]
    return {str(v).split(':', 1)[0] for v in vals
            if v and not str(v).startswith(PENDING_FORM + ':')}


# 提级的物理量 = 落位到**规则/样本**（升格为判据），不是"落到任一载体"。
# R177 之前的 `esc` 用 `landed`（任一形态可解析）判"已提级"，量纲错：
# 一条落到 `doc:` 的认知并没有被提级为规则，却被算作"该族不欠提级"。
# 实测后果：旧口径只报 ['名词','在场'] 两族，新口径报 ['口径','载体','自证','名词','在场']
# —— 自证 41 条、载体 12 条、口径 13 条全部 0 提级，被 `doc:` 落位掩掉了。
PROMOTE_FORMS = frozenset(('rule', 'sample'))

# R178：第五形态。与 PROMOTE_FORMS 互斥——它是"目标"不是"载体"。
PENDING_FORM = 'pending-rule'

# R181：**入口不得产出沉默的 null**。
# 实测：`status=open ∧ form=normative ∧ 无载体` = 124 条，其中 121 条的 `landing`
# 是 null——那不是"决定不落位"，是**没有人决定过**。H1 把这个集合报成 124，
# 数字是准的，但集合里没有任何一份记录说明"谁、凭什么、什么时候定"
# ⇒ 每轮读到的都是同一个沉默集合。这是 R179 母题（决定没有载体）的第二个载体。
#
# 处置不是替它们编落位：编了就是拿"说了要建"冒充"建了"，H1 会假降。
# 而是**由规则给出显式未决目标**——规范性认知缺载体只有两种可能：
# ① 本族尚无律（族级待建）② 本已有律却未落位。取①作目标、带期限作复核点。
# 键加 `fam:` 前缀，与判据号键（`C29`…）不混一个键空间。
PLACEMENT_DUE = '2027-06-30'
FAM_KEY_PREFIX = 'fam:'


def placement_fallback(rec, due=None):
    """规范性条目无载体时的**显式未决**指针；非规范条目返回 None。

    为什么必须由规则给、不能留 null：null 在读数上等于"未落位"，在语义上等于
    "没人决定"。前者可观测，后者不可——所以这 121 条挂了多轮也没人被问到。
    pending-rule 不是载体（见 `_landing_forms`），H1 不会因此假降。
    """
    if str(rec.get('form') or '') != 'normative':
        return None
    fam = (rec.get('family') or '').strip() or '未归类'
    return '%s:%s%s@%s' % (PENDING_FORM, FAM_KEY_PREFIX, fam, due or PLACEMENT_DUE)


def _placement_why():
    return ('规范性认知入库即须有载体；无现成载体时唯一可写的目标是'
            '「本族是否立律」——记族级待建律并带期限（pending 不算落位）')


def _family_stats(entries, bad_ids):
    """按族统计 {n, resolved, promoted} —— **纯函数**，供 run 与自证共用。

    resolved：任一形态可解析（对应 H1「未落位」的对账口径）
    promoted：含 rule:/sample: 且可解析（对应 H2「同族提级欠账」）
    两个量分开存，因为它们是**两个缺陷**：没落位 ≠ 没提级。
    """
    out = {}
    for e in entries:
        if e.get('flow'):
            continue
        if e.get('status') not in ('open', 'landed', 'waived'):
            continue
        forms = _landing_forms(e, bad_ids)
        g = out.setdefault(e.get('family') or '未归类',
                           {'n': 0, 'resolved': 0, 'promoted': 0, 'ids': []})
        g['n'] += 1
        g['ids'].append(e['id'])
        if forms:
            g['resolved'] += 1
        if forms & PROMOTE_FORMS:
            g['promoted'] += 1
    return out


def _escalation_debt(stats):
    """同族提级欠账：族内 ≥2 条规范认知，却一条都没被提级为规则/样本。

    '未归类' 不进此表——它不是一族（不可判不得当缺陷，M6 的正面）。
    但**不得因此让它消失**：未归类的独立观测面是 `_untriaged`，
    那里是逐条绝对量，不是比例。旧实现只把它从 H2 摘掉、不给新面，
    等于"不可判 → 不观测"（fail-open），这正是 R177 的原始缺陷。
    """
    return sorted(k for k, v in stats.items()
                  if k != '未归类' and v['n'] >= 2 and v['promoted'] == 0)


TRIAGE_NEXT = ('reword', 'land', 'demote', 'waive')


def _untriaged(entries, base=None):
    """未归类**且无处置出口**的规范候选：逐条绝对量，不是比例。

    为什么不能用「未归类率」代替（第一性）：
    - 缺陷是「某条认知进不了族桥」——**逐条、绝对**；
    - 比率对绝对缺陷不敏感：混入大量已归类条目即可把它稀释（基数量纲错）。
      实测 7 条迁移条目在 563 条里只占 1.2%，任何比率都感知不到；
    - 故判据改为集合差集：`当前 ⊄ 基线` ⇒ 有新增的静默角落 ⇒ 红并点名。
    基线必须带期限（无期限挂账=永久豁免，R135），到期即全量判红。

    R178 射程修正：本函数名为「**无出口**」，而旧实现只查族不查 `landing`
    ——一条已声明 `pending-rule:C29` 的条目（目标已定）也被当成"无出口"报，
    于是 42 条里混着两类完全不同的东西（有主待建 / 真无主）。判据名说 A、
    代码查 B，是射程与命名不符（M1 在作用域维度上的形态）。
    补 `not e.get('landing')` 后：H6 = 真无主；有主的进 `_pending_rules`（H7）。

    R181 边界（必须读）：入口/回填补上**族级 pending** 之后，本集合会整体搬进 H7，
    于是 H6 可能报 0。**0 不等于清干净**——它等于"全部都有出口决定了，都在等建律"。
    这正是 R178 划两面的理由：pending 是出口（有人认领、有期限），不是载体。
    想确认"载体真的多了"，得看 H1/`_landing_forms`，不能看 H6。
    """
    cur = [e for e in entries
           if (e.get('family') or '未归类') == '未归类'
           and e.get('status') == 'open'
           and e.get('form', 'normative') == 'normative'
           and not e.get('flow')
           and not e.get('triage_next')
           and not e.get('landing')]
    ids = [e['id'] for e in cur]
    b = base or {}
    bset = set(b.get('ids') or [])
    new = [i for i in ids if i not in bset]
    deadline = b.get('deadline')
    expired = bool(deadline) and deadline < datetime.now().strftime('%Y-%m-%d')
    return {'n': len(ids), 'ids': ids, 'new': new,
            'baseline_n': len(bset), 'deadline': deadline,
            'expired': expired, 'red': bool(new) or expired,
            'sample': [(e['id'], e['text'][:56]) for e in cur[:5]]}


def _escalation_split(stats, base=None):
    """H2 拆成「存量」与「新增」（R178 与 H6 同构）。

    缺陷（实测）：`_escalation_debt` 返回的是**存量**，而 harvest 的退出码直接用
    `if r['escalation_debt']: return 1` —— 5 族存量在，工具就永远退出 1。
    一个恒为真的条件不是判据，是背景音；它训练人忽略退出码，于是**真红也看不见**。
    这与 H5 的棘轮同型：拿"有没有欠账"当"这一轮有没有变坏"。

    物理量对齐后是两个量：
      · 存量 families：报，并挂账带期限（期限是判据，不是装饰）；
      · 新增 families（当前 − 基线）：判红并点名 —— 这一轮真的多欠了一族提级。
    到期后存量全量判红（与 H6 同一把尺）。
    """
    cur = _escalation_debt(stats)
    b = base or {}
    bset = set(b.get('families') or [])
    deadline = b.get('deadline')
    expired = bool(deadline) and deadline < datetime.now().strftime('%Y-%m-%d')
    return {'cur': cur, 'baseline': sorted(bset),
            'new': [f for f in cur if f not in bset],
            'gone': [f for f in bset if f not in cur],
            'deadline': deadline, 'expired': expired,
            'red': bool([f for f in cur if f not in bset]) or expired}


def _open_split(open_ids, base=None, today=None):
    """H1 存量三态：新增即红 / 存量带期限不报 / 到期全量判红。

    R211 第一性修复（与 H6 `_untriaged`、H2 `_escalation_split` 同构）：
    H1 此前是唯一没有存量基线的缺口面——gap_probe 直接 `if open:` 就报，
    于是 128 条外域存量每轮都当活跃缺口重放，报了几十轮。永久告警＝告警失效
    （与 R135「无期限挂账＝永久豁免」同一个根，方向相反）。

    判据的物理量对齐：缺陷是「**本轮新增**的未落位规范」，不是「累计存量」。
    存量必须有主（基线 id 集）且有期限（deadline），到期即全量判红——
    基线不是永久豁免，只是给归纳留时间。新增不在基线内即红并点名。
    """
    today = today or datetime.now().strftime('%Y-%m-%d')
    cur = set(open_ids)
    b = base or {}
    bset = set(b.get('ids') or [])
    deadline = b.get('deadline')
    expired = bool(deadline) and deadline < today
    new_ids = sorted(cur - bset)
    gone = sorted(bset - cur)          # 已落位/已移除，仅供观测，不判红
    return {'total': len(cur), 'baseline_n': len(bset), 'deadline': deadline,
            'new': new_ids, 'new_n': len(new_ids), 'gone': gone,
            'expired': expired, 'red': bool(new_ids) or expired,
            'stock': sorted(cur & bset)}


def _pending_engaged(e):
    """121 §2.5-3：「已 engagement 或已再裁定」的**可机检定义**（口径裁定，可复核）。

    返回 (engaged, why)：why 必须点名豁免依据——「到期不判红」要能回答
    「凭什么不红」，否则豁免就成了新的沉默角落（R181「入口不得产出沉默的
    null」的反面：出口不得产出沉默的豁免）。

    三条信号全部只读条目自身的队列字段，不硬造字段、不从「被提到」推
    「已处置」（文本提及≠裁定，且不可复核）：

      E1 landing 已含真实载体：landing（含多值）里存在非 pending-rule 的值。
         「目标已定、载体未生」被打破——载体（或显式 waive 挂账）已生。
         指针可否解析由 H3（bad_pointer）判，H7 不越位（两物理量两面，
         与 `_landing_forms` 同守恒）。landing 被整体替换为真实载体时该条
         已不在本集合、无须再查；E1 只覆盖 pending 与载体**共存**的多值形态。
      E2 status 离开活跃态：status ∈ {landed, waived, retired}。landed/waived
         只能由 `apply_landing`（唯一写入实现）写出，二者都以真实指针为前提；
         retired 是生命周期退场（`cogledger.sweep` 写 status 与 retired_by 同笔）。
         注意：`retired_by` 在但 status=open 的**不一致态**（实测存在，H-0041/
         H-0047 同形）**不算**——裁定后来被改回 open，处置与否不可判；
         fail-closed 保留判红交人复核，宁可多报不可假豁免。
      E3 人工再裁定记录：`triage_next` 置位（reword/land/demote/waive 之一，
         带 triage_by 出处）。这与 H6 `_untriaged` 的「出口」信号同源——
         人对该条明确裁过下一步动作（动作本身可能尚待执行，但裁定已发生，
         属「已再裁定」；执行侧仍留在 H7 存量面可见，不被豁免吞掉）。

    明确**不采用**的口径（留 root/用户裁定，不夹带进实现）：
      · 族级提级代理（该族出现 rule:/sample: ⇒ 该族族级 pending 整体豁免）：
        族聚合量而非逐条量；「族有律了」与「这条被消化了」不同币种
        （M-165：数字下降须与提级同币种才算闭环）。
      · 跨条目引用（别条 text/evidence 提到本 id）：提及不是裁定，不可复核。
      · 判据库中判据号（Cnn）是否已立：harvest 不读判据库，加依赖超出
        「队列现有字段」口径。
    """
    L = e.get('landing')
    vals = L if isinstance(L, list) else ([L] if L else [])
    for v in vals:
        s = str(v or '')
        if s and not s.startswith(PENDING_FORM + ':'):
            return True, 'E1 landing 已含真实载体：%s' % s
    st = str(e.get('status') or '')
    if st in ('landed', 'waived', 'retired'):
        return True, 'E2 status=%s（已处置/退场）' % st
    if e.get('triage_next'):
        return True, 'E3 人工再裁定：triage_next=%s（by=%s）' % (
            e.get('triage_next'), e.get('triage_by') or '-')
    return False, ''


def _pending_rules(entries, today=None):
    """H7 待建律存量：`landing` 声明了 pending-rule 目标的条目（R178）。

    为什么单立一面而不是并入 H1/H2/H6（第一性：三个量是三件事）
      · H1「未落位」= 有没有**载体**。pending 没有载体 ⇒ 计入 H1，不变。
      · H2「同族提级欠账」= 该族有没有**产出一条律**。pending 不是律 ⇒ 不变。
      · H7「待建律存量」= 有多少条被明确判为"须新增却还没有"的认知，
        以及它们等多久了。**这是唯一能回答"该建哪几条律"的面**。
    合起来会让三件事互相顶替：把 pending 当落位会让 H1 假降；
    把 pending 并入 H6 会让"有主"与"无主"混同（旧实现的正缺陷）。

    到期触发（121 §2.5-3 升级）：旧口径「逾期即红」——到期⇒无条件判红，
    不查该条是否已被消化（期限仍是判据不是装饰，与 waive 同一把尺；但
    到期时先查处置）。现口径「**到期未处置才判红**」：expired 条目逐条过
    `_pending_engaged` 机检（只读队列现有字段），已处置/已再裁定者仍列在
    观测面（存量数 n/keys 守恒、不消失）但不占判红；判红集收窄为
    `expired_unresolved`（到期且无人动过——121 §2.5-3 要点名的正是这个量）。
    """
    today = today or datetime.now().strftime('%Y-%m-%d')
    rows = []
    for e in entries:
        L = e.get('landing')
        if not L:
            continue
        vals = L if isinstance(L, list) else [L]
        _eng, _eng_why = _pending_engaged(e)   # 121 §2.5-3：处置/再裁定机检
        for v in vals:
            s = str(v or '')
            if not s.startswith(PENDING_FORM + ':'):
                continue
            key, _, due = s.split(':', 1)[1].partition('@')
            rows.append({'id': e.get('id'), 'key': key.strip(), 'due': due.strip(),
                         'family': e.get('family'),
                         'born_from': e.get('born_from'),
                         'expired': bool(due.strip()) and due.strip() < today,
                         'engaged': _eng, 'engaged_by': _eng_why,
                         'text': (e.get('text') or '')[:56]})
    keys = {}
    for r in rows:
        keys.setdefault(r['key'], []).append(r['id'])
    return {'n': len(rows), 'ids': [r['id'] for r in rows], 'rows': rows,
            'keys': keys, 'n_keys': len(keys),
            'expired': [r['id'] for r in rows if r['expired']],
            'expired_unresolved': [r['id'] for r in rows
                                   if r['expired'] and not r['engaged']],
            'expired_engaged': [r['id'] for r in rows
                                if r['expired'] and r['engaged']],
            'red': bool([r for r in rows if r['expired'] and not r['engaged']])}


def esc_selftest(verbose=True):
    """H2/H5 口径自证：**必须能抓出旧口径的漏报**。

    ① 旧陷阱：2 条同族、都落 doc: → 该族欠提级（旧实现因 landed>0 而漏报）
    ② 反例：其中 1 条落 rule: → 不欠（提级量已满足）
    ③ 未归类不误报：未归类条目带 triage_next → 不进 untriaged
    ④ 基线差集：超出基线的未归类 → 判红并点名（绝对量，不被比率稀释）
    ⑤ H7 到期触发（121 §2.5-3）：到期未处置 ⇒ 判红；已处置（E1 真实载体
       共存 / E2 status 离开活跃态 / E3 人工再裁定）⇒ 到期不判红；
       retired_by 残留（status=open 的不一致态）不豁免（fail-closed）。
    """
    fails = []

    _n = [0]

    def rep(ok, name, note):
        _n[0] += 1
        if verbose:
            print('  %s  %s  %s' % ('PASS' if ok else 'FAIL', name, note))
        if not ok:
            fails.append(name)

    E = [{'id': 'H-A1', 'text': 'x', 'family': '载体', 'status': 'landed',
          'landing': 'doc:a.md#b', 'form': 'normative'},
         {'id': 'H-A2', 'text': 'y', 'family': '载体', 'status': 'landed',
          'landing': 'doc:a.md#c', 'form': 'normative'}]
    st = _family_stats(E, set())
    rep(_escalation_debt(st) == ['载体'], '旧陷阱（doc: 不算提级）',
        'esc=%s promoted=%d' % (_escalation_debt(st), st['载体']['promoted']))

    E2 = [dict(E[0]), dict(E[1])]
    E2[1]['landing'] = 'rule:R-RULE-01'
    st2 = _family_stats(E2, set())
    rep(_escalation_debt(st2) == [], '反例（rule: 即已提级）',
        'esc=%s promoted=%d' % (_escalation_debt(st2), st2['载体']['promoted']))

    U = [{'id': 'H-U1', 'text': '异源条目', 'family': '未归类', 'status': 'open',
          'form': 'normative', 'triage_next': 'land'},
         {'id': 'H-U2', 'text': '异源条目二', 'family': '未归类', 'status': 'open',
          'form': 'normative'}]
    u = _untriaged(U)
    rep(u['ids'] == ['H-U2'], '出口即离场（有 triage_next 不计数）', 'ids=%s' % u['ids'])

    ub = _untriaged(U, {'ids': [], 'deadline': '2099-01-01'})
    ub2 = _untriaged(U, {'ids': ['H-U2'], 'deadline': '2099-01-01'})
    ue = _untriaged(U, {'ids': ['H-U2'], 'deadline': '2000-01-01'})
    rep(ub['red'] and ub['new'] == ['H-U2'] and not ub2['red'] and ue['red'],
        '基线差集（新增即红/在基线内不红/过期即红）',
        'new=%s base内red=%s 过期red=%s' % (ub['new'], ub2['red'], ue['red']))

    # R178：三态分离。断言的是"pending 既不冒充落位、也不冒充无出口"。
    P = [{'id': 'H-P1', 'text': '待建律', 'family': '未归类', 'status': 'open',
          'form': 'normative', 'landing': 'pending-rule:C29@2099-01-01'}]
    stp = _family_stats(P, set())
    rep(stp['未归类']['resolved'] == 0,
        'pending 不算落位（H1 分母不被"说了要建"顶替）',
        'resolved=%d promoted=%d' % (stp['未归类']['resolved'],
                                     stp['未归类']['promoted']))
    rep(_untriaged(P)['ids'] == [],
        'pending 不进 H6（有主 ≠ 无主）', 'ids=%s' % _untriaged(P)['ids'])
    p7 = _pending_rules(P)
    p7x = _pending_rules([dict(P[0], landing='pending-rule:C29@2000-01-01')])
    rep(p7['n'] == 1 and p7['keys'] == {'C29': ['H-P1']}
        and not p7['red'] and p7x['red'] and p7x['expired'] == ['H-P1']
        and p7x['expired_unresolved'] == ['H-P1']
        and p7x['expired_engaged'] == [],
        'H7 收待建律：到期未处置 ⇒ 判红',
        'n=%d keys=%s exp=%s 未处置=%s' % (p7['n'], p7['keys'],
                                           p7x['expired'],
                                           p7x['expired_unresolved']))

    # 121 §2.5-3：到期触发升级——「到期未处置才判红」。三类处置信号
    # （E1 真实载体共存 / E2 status 离开活跃态 / E3 人工再裁定）任一满足
    # ⇒ 到期不判红；判红集收窄为 expired_unresolved。
    PX = 'pending-rule:fam:载体@2000-01-01'          # 已过期的 fam 键
    e1 = dict(P[0], id='H-E1', status='landed', landing=PX)
    e2 = dict(P[0], id='H-E2', status='waived', landing=PX)
    e3 = dict(P[0], id='H-E3', landing=PX, triage_next='land',
              triage_by='cli:2026-12-14')
    e4 = dict(P[0], id='H-E4', landing=[PX, 'rule:R-RULE-01'])
    e5 = dict(P[0], id='H-E5', landing=PX)            # 对照：到期未处置
    e6 = dict(P[0], id='H-E6', landing=PX,
              retired_by='cogledger.sweep:非认知条目（flow）')
    mx = _pending_rules([e1, e2, e3, e4, e5, e6])
    rep(mx['n'] == 6
        and sorted(mx['expired_engaged']) == ['H-E1', 'H-E2', 'H-E3', 'H-E4']
        and mx['expired_unresolved'] == ['H-E5', 'H-E6'] and mx['red'],
        'H7 到期：已处置(E1/E2/E3)不判红，未处置判红',
        'engaged=%s 未处置=%s' % (sorted(mx['expired_engaged']),
                                  mx['expired_unresolved']))
    rep(all(r['engaged_by'] for r in mx['rows'] if r['engaged']),
        '处置豁免必须点名依据（engaged_by 非空）',
        'H-E1: %s' % next(r['engaged_by'] for r in mx['rows'] if r['id'] == 'H-E1'))
    # 守恒：处置信号只改「判不判红」，不改 H7 存量数（n/keys），也不顶替
    # H1——pending 仍不算落位（`_landing_forms` 不变）。
    rep(_landing_forms(e1, set()) == set() and _landing_forms(e3, set()) == set()
        and _landing_forms(e4, set()) == {'rule'},
        '处置信号不顶替 H1：E2/E3 无载体，E1 只认 rule: 值',
        'e1=%s e3=%s e4=%s' % (_landing_forms(e1, set()), _landing_forms(e3, set()),
                               _landing_forms(e4, set())))
    # fail-closed 直测：retired_by 在但 status=open（H-0041/H-0047 同形
    # 不一致态）不算已处置；三信号各自有判别力，全无则未处置。
    rep(not _pending_engaged(e6)[0] and not _pending_engaged(e5)[0]
        and _pending_engaged(e4)[0] and _pending_engaged(e1)[0]
        and _pending_engaged(e3)[0],
        '_pending_engaged 判别力（retired_by 残留不豁免）',
        'e6(残留retired_by)=%s e5(未处置)=%s e4=%s e1=%s e3=%s'
        % tuple(_pending_engaged(x)[0] for x in (e6, e5, e4, e1, e3)))

    if verbose:
        # 断言条数由执行流计数，不写字面量（C-133 同型已复现 3 次：
        # 写死分母的自证会在加断言后静默失真，且失真方向是"看起来全过"）。
        print('结论：%s（%d 条断言，失败 %d：%s）'
              % ('PASS' if not fails else 'FAIL', _n[0], len(fails),
                 ','.join(fails) or '-'))
    return 0 if not fails else 1


def placement_selftest(verbose=True):
    """R181「入口不得产出沉默的 null」自证。

    核心断言是**迁移守恒**，不是"补了多少条"：补完之后载体数必须一条都没多
    （`_landing_forms` 仍为空），而 H6 少 1、H7 多 1——总量守恒。
    缺这条断言，"补显式未决"与"假装落位"在读数上不可区分。
    """
    fails, _n = [], [0]

    def rep(ok, name, note):
        _n[0] += 1
        if verbose:
            print('  %s  %s  %s' % ('PASS' if ok else 'FAIL', name, note))
        if not ok:
            fails.append(name)

    rep(placement_fallback({'form': 'narrative', 'family': '载体'}) is None,
        '叙述型不补指针', 'narrative 不是规范，不该有"待建律"目标')
    rep(placement_fallback({'form': 'normative', 'family': '载体'}, '2030-01-01')
        == 'pending-rule:fam:载体@2030-01-01',
        '规范型按族给目标', '键带 fam: 前缀，与判据号键不混')
    rep(placement_fallback({'form': 'normative'}, '2030-01-01')
        == 'pending-rule:fam:未归类@2030-01-01',
        '无族名落到 未归类 键', '缺族不得变成空键')

    X = {'id': 'H-X1', 'text': '无载体规范', 'family': '未归类', 'status': 'open',
         'form': 'normative', 'landing': None}
    before_h6 = _untriaged([X])['ids']
    before_h7 = _pending_rules([X])['n']
    before_carrier = bool(_landing_forms(X, ()))
    r = _placement_backfill_core([X], apply=True, due='2030-01-01')
    after_h6 = _untriaged([X])['ids']
    after_h7 = _pending_rules([X])['n']
    after_carrier = bool(_landing_forms(X, ()))
    rep(before_h6 == ['H-X1'] and after_h6 == []
        and before_h7 == 0 and after_h7 == 1
        and not before_carrier and not after_carrier and r['n'] == 1,
        '迁移守恒（H6 −1 / H7 +1 / 载体 +0）',
        'h6 %s→%s h7 %d→%d 载体 %s→%s'
        % (before_h6, after_h6, before_h7, after_h7, before_carrier, after_carrier))

    r2 = _placement_backfill_core([X], apply=True, due='2030-01-01')
    rep(r2['n'] == 0 and r2['kept'] == 1,
        '幂等（第二次不再补）', 'n=%d kept=%d' % (r2['n'], r2['kept']))

    C = {'id': 'H-C1', 'text': 'x', 'family': '未归类', 'status': 'open',
         'form': 'normative', 'landing': 'pending-rule:C65@2027-03-31'}
    _placement_backfill_core([C], apply=True, due='2030-01-01')
    rep(C['landing'] == 'pending-rule:C65@2027-03-31',
        '不覆盖更精确的既有 pending',
        '已定到条（C65）的不得被降到族级：%s' % C['landing'])

    D = [{'id': 'H-B1', 'text': 'b', 'family': '载体', 'status': 'baseline',
          'form': 'normative', 'landing': None},
         {'id': 'H-R1', 'text': 'r', 'family': '载体', 'status': 'retired',
          'form': 'normative', 'landing': None},
         {'id': 'H-L1', 'text': 'l', 'family': '载体', 'status': 'open',
          'form': 'normative', 'landing': 'doc:57-集合量与基数·读数守卫.md#五'}]
    r3 = _placement_backfill_core(D, apply=True, due='2030-01-01')
    rep(r3['n'] == 0 and D[0]['landing'] is None and D[1]['landing'] is None,
        '只动 open（baseline/retired 不补）', 'n=%d' % r3['n']
        + '；已落位的不动：%s' % D[2]['landing'])

    if verbose:
        print('结论：%s（%d 条断言，失败 %d：%s）'
              % ('PASS' if not fails else 'FAIL', _n[0], len(fails),
                 ','.join(fails) or '-'))
    return 0 if not fails else 1


def _h1_open(entries, bad_ids):
    """H1 的物理量：**规范候选未落位**的条目集合。

    R239：把它从 run() 的内联表达式提成可单测单元。理由不是"代码整洁"，而是
    「无判别力用例」的成因就是判据不可单测——内联在长流程里的判据，改了实现
    不会有任何东西变红，于是它存在与否只能靠读代码确认（存在≠在判）。

    计入口径（R151/R152 两次修正后的定义，不是"status 写着 open 的条数"）：
      · status=open 且 form=normative（叙述流水本就没有母规则可落，不进分母）
      · 或 已存 landing 但解析不了（bad_ids）——"落位做过、指针已坏"也算未落位
    无 form 字段者按 normative 保守计入（fail-closed，不静默排除欠账）。
    """
    return [e for e in entries
            if (e.get('status') == 'open' and e.get('form', 'normative') == 'normative')
            or (e.get('landing') and e.get('id') in bad_ids)]


def _h4_gap(changed, added, newest_mtime, extracted_at):
    """H4 的物理量：**源文件变了但认知没提炼**的条数（改文件未提炼 / 召回缺口）。

    R239：从 run() 内联表达式提成可单测单元（同 H1：不可单测＝无判别力用例）。

    判据三条件同时成立才算欠账：
      · 有变更文件集（changed 非空）
      · 本轮新增条目为 0（`added == 0`）——有人干活却没产出认知
      · 最新变更时间 > 上次提炼时间 +1（时间容差，避免同秒误判）
    三者缺一不计数：只看"文件变了"会把正常编辑报成欠账；只看"没新增"会把
    不需要提炼的周期报成欠账。
    """
    if not changed or added != 0:
        return 0
    try:
        if int(newest_mtime) <= int(extracted_at) + 1:
            return 0
    except (TypeError, ValueError):
        return 0
    return len(changed)


def legacy_selftest(verbose=True):
    """R239：H1/H3 的判别力用例。存在≠在判——改实现必须让这里变红。"""
    bad = 0

    def rep(ok, name, note=''):
        nonlocal bad
        bad += 0 if ok else 1
        if verbose:
            print('%s %-38s %s' % ('PASS' if ok else 'FAIL', name, note))

    E = lambda **kw: dict({'id': 'x', 'status': 'open', 'form': 'normative',
                           'text': 't'}, **kw)
    # H1 三态：规范候选计入 / 叙述流水不计 / 坏指针计入
    rep(len(_h1_open([E()], set())) == 1, 'H1 规范候选计入')
    rep(len(_h1_open([E(form='narrative')], set())) == 0, 'H1 叙述流水不进分母')
    rep(len(_h1_open([E(status='baseline', landing='doc:x', id='y')], {'y'})) == 1,
        'H1 坏指针计入（状态字段脱钩）')
    # H3 两态：可解析放行 / 不可解析判坏
    _ok, _ = _landing_ok('skill:SKILL.md')
    rep(_ok, 'H3 可解析落位放行')
    _bad, _ = _landing_ok('doc:不存在的文件.md')
    rep(not _bad, 'H3 文档不存在须判坏')
    _bad2, _ = _landing_ok('garbage')
    rep(not _bad2, 'H3 形态不合法须判坏')
    # skill: 指向不存在文件时返回 ok=True（why=peer absent，本机无从核对）——
    # 那是 UNPROVEN 而不是"已通过"，与判"坏"不同；此处如实只测可判坏的两态。
    _peer, _w = _landing_ok('skill:不存在的文件.md')
    rep(_peer and 'absent' in str(_w), 'H3 peer 不可核对按不可证明处理（不冒充通过）')
    # H4 三态：三条件同时成立才算欠账
    rep(_h4_gap(['a.py', 'b.py'], 0, 2000, 1000) == 2, 'H4 改文件未提炼须计数')
    rep(_h4_gap(['a.py'], 1, 2000, 1000) == 0, 'H4 有新增则不计数')
    rep(_h4_gap(['a.py'], 0, 1000, 1000) == 0, 'H4 未更新则不计数')
    return bad


def _landing_ok(spec):
    """落位能否解析到真实目标。解析不了就是"写了落位但落空"。

    R137：解析委托给 cogledger.resolve——落位解析全系统只留一份。
    此前 harvest 自带一份，与新加的 `#锚点` 语法立刻漂移（C1 载体漂移）：
    台账判 OK 的条目，收割器报"skill 侧无此文件"。两份实现必然漂移，
    不是"补一下 strip('#')"能解决的。
    """
    import cogledger
    st, why = cogledger.resolve(spec)
    return (st != 'BAD'), why


def _append_entries(q, items, origin="memory"):
    """**向主队列追加条目的唯一实现**（run 与 promote 共用）。

    为什么必须单点：两个入口各写一份 `entries`，在 WO 判据眼里就是"字段重叠＝真双源"，
    而在行为上是"谁后写谁覆盖、去重表各算一份"——两套 seen 集合必然漏重。
    本仓已经为同类问题付过代价（R160 两处哈希口径不一致），故此处先合并再谈功能。
    返回 (added, skipped[{'why','evidence'}])。
    """
    seen = set(_norm(e['text']) for e in q['entries'])
    fresh = q.get('baseline_at') is None
    added, skipped = 0, []
    _iso = _isolation_tokens()
    for it in items:
        text = (it.get('text') or '').strip()
        if not text:
            skipped.append({'why': '空文本', 'evidence': it.get('evidence')})
            continue
        # 隔离元门禁（R195/C-162）：个人数据不进共享面。候选文本含私存 token
        # 清单中的个人标识 ⇒ 拒收（不入库、不留文本、skipped 只记「拦截」不记
        # token 值）。源头脱敏之外的第二道闸：源头漏脱敏时在此挡下，而非先入库
        # 再靠事后扫描追认（H-0709「只清队列打不赢」的治本闭环）。
        if _has_personal_data(text, _iso):
            skipped.append({'why': '个人数据拦截（隔离元门禁 R195/C-162）',
                            'evidence': it.get('evidence')})
            continue
        k = _norm(text)
        if k in seen:
            skipped.append({'why': '重复', 'evidence': it.get('evidence')})
            continue
        seen.add(k)
        _ev = dict(it.get('evidence') or {})
        # 定域兜底：证据缺 project 时由 peer 推得（不压掉定位信息，只补缺）
        if _ev and not _ev.get('project') and _ev.get('peer'):
            _ev['project'] = 'peer:%s' % _ev['peer']
        rec = {'id': _next_id(q), 'text': text,
               'evidence': _ev,
               'family': it.get('family'), 'landing': None,
               'status': 'baseline' if fresh else 'open',
               'origin': origin}
        # R152：入口判定必须**随条目落盘**（键名透明转发，不逐键列举）。
        for _k in it:
            if _k not in ('text', 'evidence', 'family'):
                rec[_k] = it[_k]
        # R166：判别字段的空缺**由追加点自己补**，不信生产者为空。
        # 实测：外源 13 条并入后 `family` 全为 null（peer 台账不提供族名），
        # 于是它们在队列里既不可落位也不可归类，H5 未归类率将被它们抬高——
        # 并入动作把一个"待裁定"升级成了"永久不可判"。
        #
        # R173 提级（A1 修）：原实现是**逐字段列举**（`if not rec['family']` 一个、
        # `if not rec['form']` 一个），新增判别字段 `locus` 时名单没同步 ⇒ 实测
        # 71 条新条目 `locus_by=None` 从未定域，落位分支把它们当「不归我管」静默跳过。
        # 这正是「用枚举名单实现守卫，而名单本身没有守卫」。
        # 改为**声明式清单**：字段加进 _DISCRIMINATORS 就自动补，不再依赖有人记得写 if。
        for _f, _fn in _DISCRIMINATORS:
            if rec.get(_f):
                continue
            try:
                _v = _fn(rec)
                # R46：locus 判别器返回 (locus, why, falsifiable) 三元组——先解包，
                # 否则下面的「非字符串即抛」会把正常返回值判成坏判别器。
                if (_f == 'locus' and isinstance(_v, tuple)
                        and len(_v) == 3 and isinstance(_v[0], str)):
                    _locus_v, _locus_w, _locus_f = _v
                    _v = _locus_v
                else:
                    _locus_w = None
                    _locus_f = None
                # R178：判别器允许返回 `(值, 依据)`。旧实现直接把返回值塞进字段，
                # 而 `classify_form` 返回的是二元组 ⇒ 13 条条目的 `form` 被存成
                # `['normative','须']`（JSON 把 tuple 变 list）。后果不是报错，
                # 是 `e.get('form') == 'normative'` 恒假 —— 这 13 条**永久静默**
                # 逃出 H2/H6 的射程。载体类型被破坏，判据射程就悄悄缩小，
                # 而所有告警都显示"通过"。这是"接口把结构压成标量"的典型形态。
                _ev = None
                if isinstance(_v, (tuple, list)) and len(_v) == 2:
                    _v, _ev = _v[0], _v[1]
                if not isinstance(_v, str):
                    raise TypeError('%s 判别器返回非字符串：%r' % (_f, type(_v)))
                rec[_f] = _v
                if _ev:
                    rec[_f + '_mod'] = _ev
                # `family_by` 自己就是依据字段，再给它套一层 `_by_by` 只产生垃圾键。
                if not _f.endswith('_by'):
                    rec[_f + '_by'] = 'harvest._append_entries:auto'
                # R46：locus 三元组的另两值（why / falsifiable）在此落盘。
                if _f == 'locus':
                    if _locus_w:
                        rec.setdefault('locus_why', _locus_w)
                    if _locus_f is not None:
                        rec.setdefault('falsifiable', _locus_f)
            except Exception as _exc:
                # 不静默吞：留痕。填不上的字段会让 IN 判据判红（缺判别字段），
                # 而"填不上"的原因必须可读，否则只剩一句"字段为空"。
                rec[_f] = None
                rec.setdefault('_fill_error', []).append(
                    '%s: %s' % (_f, str(_exc)[:80]))
        # R181：入口处补显式未决指针——「沉默的 null」不得再从本函数产生。
        # 放在判别字段之后：族名是 `placement_fallback` 的输入，先补齐才谈得上级。
        if not rec.get('landing'):
            _pf = placement_fallback(rec)
            if _pf:
                rec['landing'] = _pf
                rec['landing_by'] = 'rule:R181 族级待建律兜底'
                rec['landing_why'] = _placement_why()
        q['entries'].append(rec)
        added += 1
    return added, skipped


def repair_fields(apply=True):
    """一次性修正**载体类型被破坏**的判别字段（R178）。幂等，可复跑。

    已修的机制在 `_append_entries`（判别器返回 `(值, 依据)` 时拆开写、非字符串即抛）。
    但机制只作用于**新**条目；存量 13 条的 `form` 已经是 list，必须定向搬运一次，
    否则新判据只对新条目生效——"修产生层"与"修存量"是两件事，不能拿前者当后者。

    只做无损搬运：`['normative','须']` → `form='normative'`、`form_mod='须'`。
    不认识的形态（非二元组、值不在合法域）一律**不动并报**——修工具不猜。
    """
    q = _load()
    fixed, unknown = [], []
    for e in q['entries']:
        v = e.get('form')
        if isinstance(v, (list, tuple)):
            if len(v) == 2 and v[0] in ('normative', 'narrative'):
                if apply:
                    e['form'], e['form_mod'] = v[0], v[1]
                    e['form_by'] = (e.get('form_by') or '') + '|R178:unlist'
                fixed.append((e['id'], list(v)))
            else:
                unknown.append((e['id'], v))
        elif v not in (None, 'normative', 'narrative'):
            unknown.append((e['id'], v))
    if apply and fixed:
        _save(q)
    return fixed, unknown


def backfill_locus_why(apply=True):
    """R46：把存量 open 条目的 `locus_why` / `falsifiable` 补齐（幂等，可复跑）。

    产生层已修（`_locus_of` 返回三元组，`_append_entries` 落盘 why+falsifiable），
    但旧条目是旧判别器的输出：147 条 open 条目 `locus_why=None`、
    `falsifiable` 部分为 None。`locus` 位本身早已认定 undecidable 须留理由
    （landing_triage `set_locus` 明写「人工裁定（未写理由＝不可复核）」），
    缺理由的存量就是「判了位却无留痕」——修产生层不等于修存量。

    只补空字段，不覆盖已有值；`locus_why` 的来源是 `landing_triage.classify`
    的 why（与判定 locus 同一张表，不另起一份），`falsifiable` 同源 `falsifiable(locus)`。
    """
    import landing_triage as _LT
    q = _load()
    filled = []
    for e in q['entries']:
        if e.get('status') != 'open':
            continue
        if e.get('locus_why') is None or e.get('falsifiable') is None:
            r = _LT.classify(e)
            locus = e.get('locus') or r.get('locus') or 'undecidable'
            if e.get('locus_why') is None and r.get('why'):
                if apply:
                    e['locus_why'] = r['why']
                filled.append((e['id'], 'locus_why'))
            if e.get('falsifiable') is None:
                fv = _LT.falsifiable(locus)
                if fv is not None and apply:
                    e['falsifiable'] = fv
                if fv is not None:
                    filled.append((e['id'], 'falsifiable'))
    if apply and filled:
        _save(q)
    return filled


def rejudge_form(apply=True):
    """按**现行**分类器重判存量 `form`（R178）。只动机器判出来的条目。

    为什么必须重判而不是只修向前的机制：引号剥离修的是"分类器读错了量"，
    而旧条目的 `form` 是旧分类器的**输出**——不重算，已判错的条目会一直是错的，
    新判据只对新条目生效。这与 R177「词表扩容只重算未归类」不冲突：
    那里重算会**悄悄改族、破坏历史可比性**；这里是**修正同一判据的实现错误**，
    不重算等于让已知假阳性继续污染 H2/H6 的射程。

    两条守恒：
      · 只重判 `form_by` 由机器给出（harvest/game-migration）的条目；
        人手判的（form_by 含 'author' 或为空以外的人工标记）不动。
      · 改判一律留痕 `form_by|R178:rejudge`，使"这条被改过"可查，
        而不是让新旧读数的差异无出处。
    """
    q = _load()
    moved, kept, skipped = [], 0, 0
    for e in q['entries']:
        by = str(e.get('form_by') or '')
        if 'author' in by or 'manual' in by:
            skipped += 1
            continue
        new, mod = classify_form(e.get('text') or '')
        old = e.get('form')
        if old == new:
            kept += 1
            continue
        moved.append((e['id'], old, new))
        if apply:
            e['form'] = new
            e['form_mod'] = mod
            e['form_by'] = by + '|R178:rejudge'
    if apply and moved:
        _save(q)
    return moved, kept, skipped


def rebaseline_untriaged(why, apply=True):
    """重建 H6 基线。**必须给理由**，且理由要能解释"为什么这批不是新债"。

    为什么允许重建：基线的物理量是"已知的存量"，它随**射程**变化而变化。
    R178 实测：修好 `form` 载体后 6 条原本被静默排除的条目回到射程内，
    H6 从 41 升到 47——这 6 条不是新产生的欠账，是**本来就欠、只是没被数到**。
    此时不重建会让判据永远红（旧基线永远比当前小），等于让"射程修好了"表现为
    "退步了"，人只能学会忽略这条告警。

    两条防线（区分"重建"与"刷绿"）：
      · 必须给 why，且 why 要指向**射程/口径变化**，不是"太多了先挂账"。
        这是执行纪律，机检只保证它不空、不短。
      · 期限不变（deadline 沿用）。重建不是延期；延期要单独动作、单独留痕。
    """
    q = _load()
    cur = _untriaged(q['entries'])['ids']
    old = q.get('untriaged_baseline') or {}
    if not (why or '').strip() or len(why.strip()) < 8:
        return None, 'why 必填且至少 8 字（要写清射程/口径怎么变了）'
    rec = {'at': datetime.now().strftime('%Y-%m-%d %H:%M'),
           'deadline': old.get('deadline') or UNTR_DEADLINE,
           'ids': cur, 'why': why.strip(),
           'prev': {'at': old.get('at'), 'n': len(old.get('ids') or [])}}
    if apply:
        q['untriaged_baseline'] = rec
        _save(q)
    return rec, ''


def _placement_backfill_core(entries, apply=True, due=None):
    """`backfill_placement` 的纯函数核（供自证直接喂内存条目，不碰盘）。"""
    due = due or PLACEMENT_DUE
    hit, kept = [], 0
    for e in entries:
        if e.get('status') != 'open':
            continue
        if str(e.get('form') or '') != 'normative':
            continue
        if _landing_forms(e, ()):
            continue
        if str(e.get('landing') or '').startswith(PENDING_FORM + ':'):
            kept += 1
            continue
        hit.append(e)
        if apply:
            e['landing'] = placement_fallback(e, due)
            e['landing_by'] = 'rule:R181 族级待建律兜底'
            e['landing_why'] = _placement_why()
    fams = {}
    for e in hit:
        k = str(e.get('family') or '未归类')
        fams[k] = fams.get(k, 0) + 1
    return {'n': len(hit), 'kept': kept, 'fams': fams, 'due': due,
            'applied': bool(apply)}


def backfill_placement(apply=True, due=None):
    """把**历史**「沉默的 null」补成显式未决（R181）。幂等，可复跑。

    射程刻意窄：只动 `status=open ∧ form=normative ∧ 无载体`。
    baseline 是抽样基线、retired 已退场——给它们补指针只会把 H7 变成噪声面
    （一个"待建律 160 条"的面没人会读，等于没有面）。

    不覆盖已有 pending：那 3 条各自带着**具体判据号**（C65/C67/C70），
    比族级兜底更精确；用族级覆盖它等于把"已定到条"降回"已定到族"。
    """
    q = _load()
    r = _placement_backfill_core(q['entries'], apply=apply, due=due)
    if apply and r['n']:
        _save(q)
    return r


def apply_landing(q, land, to):
    """落位的**唯一写入实现**（CLI 与建律器共用，R183）。

    返回 (已落位条目 id, 实际新增指针数)。幂等：同一 (id, to) 重复调用不再增加
    指针，也不改 status —— 否则重跑建律会把"已落位"刷成新事件。
    """
    ids = ([land] if isinstance(land, str) else list(land or []))
    dests = ([to] if isinstance(to, str) else list(to or []))
    by_id = {e.get('id'): e for e in q.get('entries') or []}
    landed, added = [], 0
    for eid in ids:
        e = by_id.get(eid)
        if not e:
            continue
        cur = e.get('landing')
        vals = cur if isinstance(cur, list) else ([cur] if cur else [])
        for t in dests:
            if t and t not in vals:
                vals.append(t)
                added += 1
        if vals:
            e['landing'] = vals[0] if len(vals) == 1 else vals
            e['status'] = 'waived' if all(
                str(v).startswith('waive:') for v in vals) else 'landed'
            # R46：waive 落位须同步 e['due'] —— check_term 读的是条目字段不是文本，
            # 只写 @期限不写 due 会被判「挂账无期限（无期即永久豁免）」。
            # 与 cogledger.resolve 的解析同源：取 waive 文本 '@' 后的 YYYY-MM-DD。
            _wv = [str(v) for v in vals if str(v).startswith('waive:')]
            if _wv:
                _due = _wv[-1].partition('@')[2].strip()
                if re.match(r'^\d{4}-\d{2}-\d{2}$', _due):
                    e['due'] = _due
            landed.append(eid)
    return landed, added


def run(project, land=None, to=None, hours=8, triage=None, tnext=None):
    q = _load()
    # R245：运行时刻从队列文件（载荷）移到状态文件；旧值兜底读一次以兼容迁移。
    _run_st = _load_run()
    prev_run = _run_st.get('last_run_at') or q.get('last_run_at')  # 先取旧值：本轮变更集的截止点
    q.pop('last_run_at', None)          # 载荷内不留每轮必变的字段
    fresh = q.get('baseline_at') is None
    added, _skipped = _append_entries(q, scan_logs(project), origin='memory')
    if fresh:
        q['baseline_at'] = datetime.now().strftime('%Y-%m-%d %H:%M')

    if land and to:
        # 多值（R151）：一条认知可归属多条母规则/多个证据节点。旧实现 `=` 覆盖，
        # 第二次 land 会**静默冲掉**第一条归属——不是"不支持多值"，是丢数据。
        # 现改为追加去重；单值仍存为字符串（不升级历史 460 条的存储形态，
        # 避免一次性改写全部存量）。
        # R183：land 可传 id 清单——建律时一次落位整组成员。逐条调用会让
        # run() 的采集入口在每条之间各追加一次日志变更集，落位前后分母漂移，
        # "同一组成员一起落位"这件事在读数上不可复算。
        apply_landing(q, land, to)

    if triage and tnext:
        # 未归类条目的**处置出口**（R177）：只有四种，且必须可机检后续动作。
        # 这条指令是"人裁定"的载体——脚本不猜族名（猜就是自造真值），
        # 只记录人给的出口，供 H6 把它们从静默角落里放出来。
        if tnext not in TRIAGE_NEXT:
            raise SystemExit('triage_next 非法：%r（只接受 %s）'
                             % (tnext, '/'.join(TRIAGE_NEXT)))
        for e in q['entries']:
            if e['id'] == triage:
                e['triage_next'] = tnext
                e['triage_by'] = 'cli:' + datetime.now().strftime('%Y-%m-%d')
                break
        else:
            raise SystemExit('无此条目：%s' % triage)

    # 判定
    bad_ptr = []
    bad_ids = set()
    for e in q['entries']:
        if e.get('landing'):
            ok, why = _landing_ok(e['landing'])
            if not ok:
                v = e['landing']
                disp = ' | '.join(v) if isinstance(v, list) else v
                bad_ptr.append('%s %s（%s）' % (e['id'], disp, why))
                bad_ids.add(e['id'])
    # 对账方向（R151）：H1 的物理量是"当前**没有有效落位**的条目数"，不是
    # "status 字段写着 open 的条目数"。旧口径把"落位动作做过、但指针已坏"的条目
    # 排除在外——实测注入 1 条坏指针，H3 报 1 条而 H1 纹丝不动（231→231）：
    # 状态字段与解析事实脱钩，等于只看结构不看内容（对账方向缺失）。
    # 故 H1 = status 为 open 的 ∪ 已存 landing 但不可解析的。
    # M1 二次对齐（R151 P3 / R152 修正）：H1 的物理量是"**规范候选**未落位"，
    # 不是"队列里 open 的条目"。实测 231 条 open 里 156 条为无模态的叙述流水（观察），
    # 它们本就没有母规则可落；cogledger 早已写明"观察不该进 H1 分母"，
    # 矛盾在 harvest 入库时一律标 open。
    # R152 修正：form 已改为**入口原生字段**（scan_logs 建条时即判，随条目落盘）。
    # 旧实现由 formclass.py 事后批处理，属"判定在载体产生处之外" ⇒ 判据双源。
    # 无 form 字段者保守计入 normative —— fail-closed，不静默排除欠账。
    open_ = _h1_open(q['entries'], bad_ids)
    # 存量回填（两段都必须在统计之前）：① 流水分拣 ② 族候选与依据。
    # 词表升级后回填：family 是入库时算的，不重算的话补多少词都不动指标
    # （等于拿旧考卷给新题库打分）。只重算"未归类"，已归族的不动——
    # 避免新词把老条目的族悄悄改掉，那会让历史统计失去可比性。
    # R177 起同时补 `family_by`：只有族名没有依据，下游无法区分"猜的"与"有依据的"。
    for e in q['entries']:
        if e.get('family') == '未归类':
            f, how = family_probe(e['text'])
            if f != '未归类':
                e['family'] = f
                e['family_by'] = how
                e['retriage'] = 'R136 词表扩充后重归族'
        if not e.get('family_by'):
            e['family_by'] = ('backfill:' + family_probe(e['text'])[1])
    for e in q['entries']:
        if e['status'] == 'baseline' and not e.get('flow') and not is_cognition(e['text']):
            e['flow'] = True
            e['triage'] = 'R136 回填：无因果/规范词且以流水动词开头'
    fam = _family_stats(q['entries'], bad_ids)
    # H2 同族提级欠账（R177 口径修正）：判"提级"用 promoted（rule:/sample:），
    # 不用 resolved。旧实现的 `landed` 含 doc:/skill: 落位，把"落到文档"当成
    # "已升格为规则"——量纲错，实测掩掉 3 个族（自证 41 / 载体 12 / 口径 13 全 0 提级）。
    esc = _escalation_debt(fam)
    # H2 存量挂账（R178）：与 H6 同构——存量带期限、新增即红。
    _eb = q.get('escalation_baseline')
    if not _eb:
        q['escalation_baseline'] = _eb = {
            'at': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'deadline': UNTR_DEADLINE, 'families': sorted(esc),
            'why': 'R178 首次建立：把「同族 ≥2 条规范认知却零提级」的存量族登记为欠账。'
                   '判据是集合差集（新增族即红）＋到期全量判红，不是"必须为 0"——'
                   '提出一条律需要人做归纳，机器只能保证不静默新增。'}
    esc_split = _escalation_split(fam, _eb)
    # H5 分类器命中率（R136）：把'未归类'从 H2 摘出去之后，它就成了没人看的角落——
    # 摘出去是因为它不是一族，但不是让它消失。分类器失效是一种独立的缺陷：
    # 它意味着"这些认知抽到了但没归族，因此永远不会被提级"。用棘轮（只降不升）量，
    # 而不是 zero——新实践必然带来新形态，要求 0 等于要求停止学习。
    #
    # R177：棘轮基线必须带**样本量**。实测旧基线记着 `rate=0.0` 而当前 0.316，
    # 永远判"回归"——因为基线来自一次空/极小队列（0 条未归类），它记录的是
    # "那一轮的样本"而不是"分类器的能力"。基线与样本量分离 ⇒ 代理量当真值。
    unc_ = fam.get('未归类', {'n': 0})['n']
    tot_ = sum(v['n'] for v in fam.values()) or 0
    rate_ = round(float(unc_) / tot_, 3) if tot_ else None
    base_ = q.get('baseline_unclassified_rate')
    base_tot = q.get('baseline_unclassified_total')
    _MIN_SAMPLE = 50
    _invalid = (base_ is None or not base_tot
                or int(base_tot) < max(_MIN_SAMPLE, tot_ // 2))
    if _invalid and rate_ is not None and tot_ >= _MIN_SAMPLE:
        q['rate_baseline_reset'] = {
            'at': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'old_rate': base_, 'old_total': base_tot,
            'new_rate': rate_, 'new_total': tot_,
            'why': '基线无样本量或样本量不足当前一半 ⇒ 基线不可比，按当前重建'}
        q['baseline_unclassified_rate'] = base_ = rate_
        q['baseline_unclassified_total'] = base_tot = tot_
    h5_reg = (not _invalid) and rate_ is not None and base_ is not None \
        and rate_ > base_ + 1e-9
    if (not _invalid) and rate_ is not None and base_ is not None \
            and rate_ < base_ - 1e-9:
        # 棘轮只朝一个方向：指标改善就把基线收紧到当前值，否则旧基线会一直兜着，
        # "曾经 50%" 变成永久豁免（与 R135 那条"无期限挂账=永久豁免"同族）。
        q['baseline_unclassified_rate'] = base_ = rate_
        q['baseline_unclassified_total'] = base_tot = tot_
    h5 = {'unclassified': unc_, 'total': tot_, 'rate': rate_,
          'baseline': base_, 'regressed': h5_reg,
          'sample': [e['text'][:60] for e in q['entries']
                     if e.get('family') == '未归类' and e.get('status') == 'open'][:3]}
    # H6 未归类无出口（R177）：**逐条绝对量 + 基线差集**，不与被比率稀释。
    # 与 H5 的分工：H5 是趋势（率变了要人看），H6 是缺陷（哪几条进不了族桥）。
    # 率可以靠"多进几条已归类的"降下来，绝对量不能——这是两个物理量，不得合并。
    _ub = q.get('untriaged_baseline')
    if not _ub:
        _ids = _untriaged(q['entries'])['ids']
        q['untriaged_baseline'] = _ub = {
            'at': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'deadline': UNTR_DEADLINE, 'ids': _ids,
            'why': 'R177 首次建立：把这些"未归类且无处置出口"的规范候选登记为存量。'
                   '判据是差集（新增即红），不是"必须为 0"；'
                   '到期(%s)后全量判红——基线不是永久豁免。' % UNTR_DEADLINE}
    untr = _untriaged(q['entries'], _ub)
    # H4：判定性文件改过但没产出认知条目（对照集差集）
    ch = changed_assets(project, hours=hours, extra_roots=(
        os.path.join(SKILL, 'scripts'), os.path.join(SKILL, 'references')),
        since=prev_run)
    # 上一轮运行若已产出条目，说明那次改动已被提炼过；本轮不再重报 H4，
    # 否则"改完→抽条目→再跑一次"必然报红（时序假缺陷，与 G3 恒真同族）。
    # H4 的正确语义是"**这批改动**还没被提炼过"，不是"这一轮没抽到条目"。
    # 首版用 added==0 判，于是"改文件→抽到条目→再跑一次"必然报红：
    # 第二次运行 added 当然是 0。改用时间戳对账——上次提炼之后又改过才报。
    _newest = max([mt for _r, mt in ch], default=0)
    _extracted_at = q.get('extracted_at') or 0
    h4_n = _h4_gap(ch, added, _newest, _extracted_at)
    h4 = (h4_n, [r for r, _m in ch][:8])
    if added:
        q['extracted_at'] = __import__('time').time()
    _run_st['last_run_at'] = __import__('time').time()
    _save_run(_run_st)
    _save(q)
    # R152：H1 三态分档。缺陷量是"**本域应有载体而未落位**的规范"，
    # 存量条目的定域信息在入库时被 relpath 压掉，**不可恢复** ⇒ 属"不可判定",
    # 既不能并入分母（M1：S 不等），也不能清零（M6：不可判定≠通过）。
    # 三档同报，总数保留，让人看见"有多少是真欠账、多少是查不清"。
    _mef = getattr(__import__(__name__), 'EVIDENCE_REQUIRED', ('file', 'project'))
    scoped = [e for e in open_
              if (e.get('evidence') or {}).get('project')]
    noscope = [e for e in open_
               if not (e.get('evidence') or {}).get('project')]
    h1_split = {'scoped': len(scoped), 'noscope': len(noscope),
                'noscope_note': '定域信息入库时被 relpath 销毁，不可恢复；'
                                '仅可人工/文本分组裁定，不计入本域欠账也不清零'}
    # R211：H1 存量三态（与 H6/H2 同构）——首次把当前未落位 id 集登记为基线，
    # 带期限；此后只有「新增未落位」或「到期」才判红，存量不每轮重放。
    _hb = q.get('open_baseline')
    if not _hb:
        q['open_baseline'] = _hb = {
            'at': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'deadline': UNTR_DEADLINE, 'ids': sorted(e['id'] for e in open_),
            'why': 'R211 首次建立：H1 此前无基线、无期限，128 条存量每轮当活跃缺口重放。'
                   '判据是集合差集（新增即红）＋到期全量判红，存量带期限给归纳留时间。'}
    open_split = _open_split([e['id'] for e in open_], _hb)
    # R178：H7 与 H6 是**不相交的两个集合**，并集才是"全部无载体的规范候选"。
    # 分开报的理由见 `_pending_rules` docstring；合并会出现"报给谁看都看不出该干什么"。
    pending = _pending_rules(q['entries'])
    return {'added': added, 'total': len(q['entries']), 'open': len(open_),
            'h1_split': h1_split, 'open_split': open_split,
            'bad_pointer': bad_ptr, 'escalation_debt': sorted(esc),
            'escalation': esc_split,
            'untriaged': untr, 'pending_rules': pending,
            'baseline_at': q['baseline_at'], 'h4': h4[0], 'changed': h4[1], 'h5': h5}


def query(term="", project=None, family=None, status=None, locus=None, limit=40):
    """按词/域/族/状态查条目。**现算，不落索引文件**。

    为什么不建索引：索引是派生层，源一变就腐（C-133 同型已实测两次）。
    队列本身是 json，几百到几千条的过滤是毫秒级，现算的代价远低于维护一份会过期的索引。

    返回 (hits, total_matched)。每条带出处与落位，因为"查到了"不等于"可用"——
    调用方需要知道这条是否已落位、落在哪。
    """
    q = _load()
    hits = []
    t = (term or "").strip().lower()
    for e in q.get("entries") or []:
        ev = e.get("evidence") or {}
        if project and (ev.get("project") or "") != project:
            continue
        if family and (e.get("family") or "") != family:
            continue
        if status and (e.get("status") or "") != status:
            continue
        if locus and (e.get("locus") or "") != locus:
            continue
        hay = " ".join(str(e.get(k) or "") for k in ("text", "family", "form", "born_from"))
        if t and t not in hay.lower():
            continue
        hits.append(e)
    return hits[:limit], len(hits)


def main():
    ap = argparse.ArgumentParser(description='实践认知收割：日志条目 → 必须落位')
    ap.add_argument('--project', default=None)
    ap.add_argument('--json', default=None)
    ap.add_argument('--hours', type=int, default=8, help='H4 变更集窗口（小时）')
    ap.add_argument('--land', default=None,
                    help='条目 id，如 H-0003；逗号分隔可一次落位整组')
    ap.add_argument('--to', default=None,
                    help='落地指针：七形态，详见 cogledger.LANDING_FORMS'
                         '（rule:/sample:/skill:/doc:/gate:/pending-rule:/waive:）')
    ap.add_argument('--triage', default=None, help='未归类条目 id（配合 --next）')
    ap.add_argument('--next', dest='tnext', default=None,
                    help='处置出口：%s' % '/'.join(TRIAGE_NEXT))
    ap.add_argument('--repair-fields', action='store_true',
                    help='修正载体类型被破坏的判别字段（幂等；配 --dry-run 只报不改）')
    ap.add_argument('--rejudge-form', action='store_true',
                    help='按现行分类器重判存量 form（只动机器判出的；配 --dry-run）')
    ap.add_argument('--rebaseline-untriaged', action='store_true',
                    help='重建 H6 基线（必须配 --why 说明射程/口径变化）')
    ap.add_argument('--why', default='', help='重建基线的理由（必填，≥8 字）')
    ap.add_argument('--untriaged', action='store_true',
                    help='只列未归类且无出口的规范候选（逐条点名，不跑全流程）')
    ap.add_argument('--backfill-placement', action='store_true',
                    help='把「沉默的 null」规范条目补成显式未决（族级待建律 + 期限；幂等）')
    ap.add_argument('--selftest-esc', action='store_true', help='验 H2/H6 口径自证')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--query', default=None, help='按词检索条目（现算，不落索引）')
    ap.add_argument('--qproj', default=None, help='配合 --query：按出处域过滤')
    ap.add_argument('--qfam', default=None, help='配合 --query：按族过滤')
    ap.add_argument('--qstat', default=None, help='配合 --query：按状态过滤')
    ap.add_argument('--qlocus', default=None, help='配合 --query：按位过滤')
    ap.add_argument('--qlimit', type=int, default=40)
    ap.add_argument('--external', action='store_true',
                    help='收非默认源的认知到 references/external-inbox.json（不动主队列）')
    ap.add_argument('--promote', action='store_true',
                    help='把外源暂存并入主队列（须证据可解析；不可判者留在暂存并报数）')
    ap.add_argument('--reflow', action='store_true',
                    help='为已并入的外源条目补写双向回执（存量修复；幂等）')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--only', default=None,
                    help='来源白名单，逗号分隔，如 peer-ledger,git-log')
    ns = ap.parse_args()
    if ns.query is not None:
        hits, n = query(ns.query, ns.qproj, ns.qfam, ns.qstat, ns.qlocus, ns.qlimit)
        cond = []
        for k, v in (("域", ns.qproj), ("族", ns.qfam), ("状态", ns.qstat), ("位", ns.qlocus)):
            if v:
                cond.append("%s=%s" % (k, v))
        print("命中 %d 条%s%s" % (n, "（条件：" + " ".join(cond) + "）" if cond else "",
                                "，显示前 %d" % len(hits) if n > len(hits) else ""))
        for e in hits:
            ev = e.get("evidence") or {}
            print("  %-8s %-26s %-8s %-10s %s" % (
                e["id"], (ev.get("project") or "-")[:26], e.get("family") or "-",
                e.get("status") or "-", (e.get("text") or "")[:56]))
            if e.get("landing"):
                v = e["landing"]
                print("           ↳ 落位 %s" % (" | ".join(v) if isinstance(v, list) else v))
        return 0
    if ns.selftest:
        bad = (family_selftest() + cog_selftest() + esc_selftest()
               + placement_selftest() + isolation_selftest())
        print('结论：%s' % ('PASS 分类器有判别力' if not bad else 'FAIL %d 条' % bad))
        return 0 if not bad else 1
    if getattr(ns, 'backfill_placement', False):
        r = backfill_placement(apply=not getattr(ns, 'dry_run', False))
        print('%s：补显式未决 %d 条（已带 pending 保留 %d 条），期限 %s'
              % ('演练' if not r['applied'] else '已写回', r['n'], r['kept'], r['due']))
        for k, v in sorted(r['fams'].items(), key=lambda kv: -kv[1])[:12]:
            print('  %-12s %d 条 → pending-rule:%s%s' % (k, v, FAM_KEY_PREFIX, k))
        return 0
    if ns.selftest_esc:
        return esc_selftest()
    if getattr(ns, 'repair_fields', False):
        fx, unk = repair_fields(apply=not getattr(ns, 'dry_run', False))
        print('修正判别字段类型 %d 条' % len(fx))
        for eid, old in fx[:15]:
            print('  %s  %r → %s/%s' % (eid, old, old[0], old[1]))
        for eid, v in unk:
            print('  未识别（不动）%s %r' % (eid, v))
        return 0 if not unk else 1
    if getattr(ns, 'rebaseline_untriaged', False):
        rec, err = rebaseline_untriaged(getattr(ns, 'why', '') or '',
                                        apply=not getattr(ns, 'dry_run', False))
        if err:
            print('拒绝重建基线：%s' % err)
            return 2
        print('H6 基线重建：%d 条（上一条基线 %s 条 @%s，期限 %s）'
              % (len(rec['ids']), rec['prev']['n'], rec['prev']['at'] or '-',
                 rec['deadline']))
        print('理由：%s' % rec['why'])
        return 0
    if getattr(ns, 'rejudge_form', False):
        mv, kept, sk = rejudge_form(apply=not getattr(ns, 'dry_run', False))
        print('重判 form：改判 %d / 不变 %d / 人工判定不动 %d'
              % (len(mv), kept, sk))
        for eid, old, new in mv[:20]:
            print('  %s  %s → %s' % (eid, old, new))
        return 0
    if ns.untriaged:
        _q = _load()
        _u = _untriaged(_q['entries'], _q.get('untriaged_baseline'))
        print('未归类且无出口 %d 条（基线 %d，到期 %s，新增 %d）'
              % (_u['n'], _u['baseline_n'], _u['deadline'] or '-', len(_u['new'])))
        for _e in _q['entries']:
            if _e['id'] in set(_u['ids']):
                print('  %-8s %-26s %-10s %s' % (
                    _e['id'], ((_e.get('evidence') or {}).get('project') or '-')[:26],
                    _e.get('form') or '-', (_e.get('text') or '')[:56]))
        return 1 if _u['red'] else 0
    if getattr(ns, 'reflow', False):
        import reflow as _rf
        r = _rf.apply(apply_write=not ns.dry_run)
        print('跨项目回执%s：%d 条｜来源回写 %d / 来源不可用 %d / 不可解析 %d → %s'
              % ('（dry-run）' if ns.dry_run else '', r['total'],
                 len(r['source_written']), len(r['source_absent']),
                 len(r['source_failed']), r['target_path']))
        return 0
    if ns.external:
        only = tuple(x.strip() for x in ns.only.split(',') if x.strip()) \
            if ns.only else None
        r = collect_external(ns.project or os.getcwd(), only)
        print('外源暂存 %d 条｜隔离拦截 %d 条｜来源 %s｜写入 %s'
              % (len(r['entries']), r.get('blocked_last_run', 0),
                 r['sources'], EXTERNAL))
        return 0
    if ns.promote:
        r = promote_external(ns.project or os.getcwd(), ns.only, dry=ns.dry_run)
        print('外源并入%s：暂存 %d 条 → 候选 %d / 实际新增 %d / 留暂存 %d / 队列总 %d'
              % ('（dry-run）' if r['dry'] else '', r['inbox_total'], r['candidates'],
                 r['added'], len(r['held']), r['queue_total']))
        for h in r['held'][:8]:
            print('   留在暂存：%s ← %s（%s）' % (h['source'], h['text'][:36], h['why']))
        for s in (r['skipped'] or [])[:5]:
            print('   跳过：%s' % s.get('why'))
        return 0
    if not ns.project:
        print('需要 --project（或用 --selftest 只验分类器；--external 收外源）')
        return 2
    land = ([x.strip() for x in ns.land.split(',') if x.strip()]
            if ns.land and ',' in ns.land else ns.land)
    r = run(ns.project, land, ns.to, ns.hours, ns.triage, ns.tnext)
    if ns.json:
        json.dump(r, io.open(ns.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    _sp = r.get('h1_split') or {}
    print('H1 未落位 %d（可定域 %d / 定域不可判 %d）/ 总条目 %d（基线 %s）'
          % (r['open'], _sp.get('scoped', 0), _sp.get('noscope', 0),
             r['total'], r['baseline_at']))
    _esc = r.get('escalation') or {}
    if _esc.get('red'):
        print('H2 提级欠账**新增/超期**：新增 %s（存量 %d 族，期限 %s）'
              % ('、'.join(_esc.get('new') or []) or '存量已到期',
                 len(_esc.get('cur') or []), _esc.get('deadline') or '-'))
    elif _esc.get('cur'):
        print('H2 同族提级欠账 %d 族（全在基线内，到期 %s）：%s'
              % (len(_esc['cur']), _esc.get('deadline') or '-',
                 '、'.join(_esc['cur'])))
    if r['h4']:
        print('H4 判定性文件变更新于上次提炼且本轮未新增条目（尚未提炼）：%d 个文件（%s）'
              % (r['h4'], '、'.join(r['changed'][:4])))
    h5 = r['h5']
    if h5['regressed']:
        # R178：只报不判红。同一物理量（"分类器是否跟得上新形态"）若有两个判定源，
        # 两源必然漂移：H6 用**集合差集 + 点名 + 期限**判这条，H5 用**率**判同一条。
        # 实测两源同时红、红的是同一件事，而率的那个给不出该处置哪一条——
        # 且新条目天然抬高率，棘轮会把"正常学习"判成"能力退化"。
        # M-87 的结论直接适用：指标可留作趋势观测面，不得承担缺陷判定。
        print('H5 分类器（观测面，不判红）：未归类 %d/%d = %s（基线 %s）'
              '——判定归 H6（集合差集+点名）' % (
                  h5['unclassified'], h5['total'], h5['rate'], h5['baseline']))
    elif h5['unclassified']:
        print('H5 分类器：未归类 %d/%d = %s（基线 %s，未上升）'
              % (h5['unclassified'], h5['total'], h5['rate'], h5['baseline']))
    if r['bad_pointer']:
        print('H3 落位指针不可解析 %d 条：' % len(r['bad_pointer']))
        for x in r['bad_pointer'][:5]:
            print('   ' + x)
    _u = r.get('untriaged') or {}
    if _u.get('red'):
        print('H6 未归类且无出口 %d 条（基线 %d，到期 %s）：新增/超期 ⇒ 这些认知'
              '既无族桥也无出口，永远不会被提级' % (
                  _u.get('n', 0), _u.get('baseline_n', 0), _u.get('deadline') or '-'))
        for _id, _tx in (_u.get('sample') or []):
            print('   %s %s' % (_id, _tx))
    elif _u.get('n'):
        print('H6 未归类且无出口 %d 条（全在基线内，到期 %s；处置：'
              'harvest.py --triage <id> --next reword|land|demote|waive）'
              % (_u.get('n', 0), _u.get('deadline') or '-'))
    _p = r.get('pending_rules') or {}
    if _p.get('n'):
        # H7 是"该建哪几条律"的唯一出口。它不进 H6（有主 ≠ 无主），
        # 也不进 H1（未兑现 ≠ 已落位）。
        print('H7 待建律 %d 条（%d 个键）：%s'
              % (_p['n'], _p['n_keys'],
                 '、'.join('%s×%d' % (k, len(v)) for k, v in
                           list(_p['keys'].items())[:6])))
        if _p.get('expired'):
            # 121 §2.5-3：到期判红升级为「到期未处置才判红」——到期先查
            # 该条是否已 engagement/已再裁定（`_pending_engaged` 机检），
            # 已处置者仍列出（观测面不消失）但不占判红；判红集＝未处置者。
            _eu = _p.get('expired_unresolved') or []
            _ee = _p.get('expired_engaged') or []
            print('   逾期 %d 条：已 engagement/已再裁定 %d（到期不判红），未处置 %d ⇒ 判红'
                  % (len(_p['expired']), len(_ee), len(_eu)))
            if _eu:
                print('     未处置（判红）：%s' % '、'.join(_eu[:6]))
            if _ee:
                print('     已处置（逐条依据见 row.engaged_by）：%s'
                      % '、'.join(_ee[:6]))
    # R181：H6 归零必须与 H7 一起读。
    # 补上族级出口决定后，`未归类且无出口` 会整体搬进 H7，H6 报 0。
    # 若只打 0 不打去向，读者会把它读成"静默角落清干净了"——而载体一条都没多。
    _fam_unk = len((((r.get('pending_rules') or {}).get('keys') or {})
                    .get(FAM_KEY_PREFIX + '未归类')) or [])
    if not _u.get('n') and _fam_unk:
        print('H6 未归类且无出口 0 条 —— **不是清干净**：%d 条已按规则补上族级出口'
              '决定（pending-rule:fam:未归类），整体转入 H7 等建律；载体一条没多（H1 不变）'
              % _fam_unk)
    # R178 退出码语义：**只反映"这一轮变得更好没有坏"**，不反映存量多大。
    # 旧实现用 `r['open']`（存量未落位）与 `escalation_debt`（存量族）判红，
    # 两者都长期非零 ⇒ 退出码恒为 1 ⇒ 判据恒真 ⇒ 人学会忽略它 ⇒ 真红被淹。
    # 存量由上面的打印承担（各带期限），退出码只承担"新增/坏指针/未提炼"。
    if r['bad_pointer'] or r['h4'] or _u.get('red') or _p.get('red') \
            or _esc.get('red'):
        return 1
    # R178：退出码的语义已改为"本轮有没有变坏"，所以这里不能再说"无未落位条目"
    # ——存量 123 条还在。打印必须落回判据真正测到的那一层，否则人读到的是
    # 一句比判据更强的断言（报告层动作不等于它读的那一层）。
    print('本轮无新增/超期缺口（存量见上：H1 %d 条未落位）' % r['open'])
    return 0


# R372 真拆分：外源暂存/并入（收集、证据可解析性、promote）独立为 harvest_external.py；
# 既有调用名从本模块重导出，CLI 行为不变，原 133 行实现不再挤在收割器主文件。
from harvest_external import EXTERNAL, collect_external, _evidence_resolvable, promote_external  # noqa: E402,F401


if __name__ == '__main__':
    sys.exit(main())
