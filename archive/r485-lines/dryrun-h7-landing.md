# R485 · H7 族条目 DRY-RUN 落地清单（只读构建，供用户审阅后再执行）

> 生成：2026-12-26（Asia/Shanghai）· 子智能体 dryrun-list。
> 数据源：`references/harvest-queue.json`（sha256 前缀 0b981e62…，809595B，与三份取证报告所记 revision 一致，队列未变动）；判定一律取自三份逐条取证报告的**逐条实际承载锚**（非族锚）：
> - `archive/r485-lines/h7-pandform.md`（判据形态 76 条）
> - `archive/r485-lines/h7-misc.md`（自证 12＋口径 11＋派生 9）
> - `archive/r485-lines/h7-scope.md`（作用域 28＋载体 2）
>
> **红线声明**：本文件与配套 JSON 均为 DRY-RUN 清单，**未执行任何 apply/落地**；未修改 harvest-queue.json / references / scripts / archive 任何既有文件。唯一写入＝本文件＋`dryrun-h7-landing.json`。10 条 C 键条目（ckeys.md）另案，不在本清单。
>
> 分类规则：LAND=(a) 且 status=open；SKIP-ALREADY-LANDED=(a) 且 status=landed；EXCLUDE-存疑=(a) 但报告标存疑/弱/证据不足（不落地）；DEFER-(b)=需新建律/预留候选（用户裁建律，不落地）；LEDGER-(c)=噪声/台账（走欠账通道，与落地分开）。

---

## 1. 按族汇总计数（138 条）

| 族 | 条数 | LAND | SKIP-ALREADY-LANDED | EXCLUDE-存疑 | DEFER-(b) | LEDGER-(c) |
|---|---|---|---|---|---|---|
| 判据形态 | 76 | 31 | 27 | 0 | 0 | 18 |
| 自证 | 12 | 2 | 5 | 1 | 4 | 0 |
| 口径 | 11 | 2 | 5 | 0 | 1 | 3 |
| 派生 | 9 | 2 | 2 | 1 | 2 | 2 |
| 作用域 | 28 | 2 | 14 | 0 | 5 | 7 |
| 载体 | 2 | 0 | 2 | 0 | 0 | 0 |
| **合计** | **138** | **39** | **55** | **2** | **12** | **30** |

LAND 39 条的建议锚点全部经本地实读核验可解析（见 §2 与 §7）；其中 1 条（H-0038）承载律 A11 为**候选律未转正**，落地前需用户裁定（§2 注 ⚠️）。

---

## 2. LAND 核心清单（39 条：判定=(a) 且 status=open，目标＝报告逐条实际承载律）

锚可解析核验方式：对建议目标锚实读目标文件确认节/行存在（核验记录见 §7）。全部 39 条 resolved。

| id | family | 当前status | 建议landing值 | 律 | 锚可解析? | 报告锚点引用原文（摘录） |
|---|---|---|---|---|---|---|
| H-0014 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130「### M1 判据物理量须对齐缺陷物理量」） | 「判据物理量未对齐缺陷物理量」→M1 同句（强） |
| H-0026 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1＋A1（显式点名两锚） | resolved（44:L130；A1 28:L13） | 「判据量（所有非隐藏文件）≠缺陷量（活文档有无索引），M1 维度错配＋A1 名单守卫失败」（强） |
| H-0033 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「判据物理量(岗位名合法性)未对齐缺陷物理量(岗位-期相-对象关系)」（强） |
| H-0036 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「工具对空行零容忍，缺陷物理量(空行)未对齐判据物理量(表格转换与否)」（中；注：属条目自主张） |
| H-0042 | 判据形态 | open | `doc:references/28-通用认知律.md#A1` | A1＋M1 | resolved（28:L13「## A1 · 名单守卫律」） | 「根因=判据按词表实例集修而非信息对象族抽象」→A1 名单（词表）非族抽象（中） |
| H-0048 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1＋M3＋M10 | resolved（44:L130；M3 44:L146；M10 44:L195） | 「①判据在呈现层/源头在产生层(物理量错位)…③build_full已有NORMALIZE统一入口却另写两清洗脚本」（强） |
| H-0074 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「根因是判据物理量小于缺陷物理量——旧 heading_defects 只查章号连续（一维）」（强） |
| H-0132 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「把缺陷的名字从判据里删掉，判据还成立吗？」（中）。⚠️报告注：疑与 H-0131（已 landed 至 skill 25 号文）同源重复，落地时建议并条 |
| H-0214 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「缺陷物理量是"读者是否看到编写过程痕迹"，不是数据真伪」（强） |
| H-0243 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「违背用户核心命题"判据物理量须对齐缺陷物理量"」（强，直接点名 M1） |
| H-0270 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1（仅①属本族） | resolved（44:L130） | 八条元认知规则「①判据对齐缺陷(出现2次退化)②…」（中；复合条目仅①） |
| H-0281 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「用"遮挡面积小"替代"被压内容是否关键"，判据物理量不对齐」（强） |
| H-0284 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「"底留白0px"是测量把全页背景 0~720 当内容」→量纲错（中；未点名 M1） |
| H-0329 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「理念在母命题层符合第一性原理、落地机制层系统性违反…判据是纠正频率下降而非规则条数」（中） |
| H-0344 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「缺陷物理量是段级绑定缺失非全页面积」（强） |
| H-0353 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 六段链路「M3 守 L1→L2、M2 守缺陷→取证、M1 守 L3→L4」（中；应用投影非缺陷实例） |
| H-0354 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1＋族why | resolved（44:L130） | 「figure_evidence_emit 归一成 [code,count,gate,script] 时把定位吃掉」→输出形态丢物理量（中） |
| H-0401 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1（F2 更直接属 A6，邻接） | resolved（44:L130） | 「四字段：F1时间量纲/F2 margin（判据必须输出带符号距边界量）…」（中） |
| H-0442 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「fail-open 的判据量（子进程25s）与缺陷量（宿主拿不到stdout）维度错配」（强） |
| H-0484 | 判据形态 | open | `doc:references/28-通用认知律.md#A2` | A2（probe check_trigger_receipt） | resolved（28:L34「## A2 · 触发≠消费律」） | 「新增4条判据：XD（触发凭据，自报新增须可复算）/LL/CGQ/RA，均带pre_use凭据并登记consumes」（中；批量登记记录） |
| H-0486 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M2` | M2（类比关联） | resolved（44:L138「### M2 派生与创作显式分离」） | 「归属只认结构字段…cell必须由members派生：7族中6族手填格与实现不符」（中；类比关联） |
| H-0498 | 判据形态 | open | `doc:references/45-最小问题基J与六套定义投影表.md#三、坐标变换` | J | resolved（45:L69「## 三、坐标变换」） | 「「ENG下有同名→engine」永远为真…从「加判据」转向「换判定时机」」→J 前提 R/V 可判定（中；未点名 J） |
| H-0532 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「config与manual无写入器是正确态；原口径一律算欠账=把设计判成缺陷」（中） |
| H-0641 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1（之否的诊断读法） | resolved（44:L130） | 「连续全零命中是"判据可能没对齐"的强信号，触发停手自证而非扩大暴力」（中强） |
| H-0651 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「SIZE是总量、RECLAIMABLE才是可回收量，二者量纲不同…Docker域的新例证」（强，显式点名母题） |
| H-0669 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「把"政策复述完整度"当判据，领导要"决策可用性"…需求层复现，非新机制」（强） |
| H-0670 | 判据形态 | open | `doc:references/45-最小问题基J与六套定义投影表.md#三、坐标变换` | J | resolved（45:L69） | 「重点须外显为可判定断言（每条带对象+判据+证据锚点+失效条件）…不是新机制」（中；条目自声明非新机制） |
| H-0673 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「把"机制可移植"误当"数据可移植"…可移植性上的变体」（强） |
| H-0684 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1＋M2（邻接） | resolved（44:L130） | 「缺陷不是"缺机制"而是"环节未接"：…场景判据量错位(G6)」（中强） |
| H-0689 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1 | resolved（44:L130） | 「读实现代码 vs 读判据对同字段语义差，M1量错位+MM-13双表征互证」（强） |
| H-0697 | 判据形态 | open | `doc:references/44-SKILL载荷下沉存档.md#M1` | M1＋J（同条点名，最典型实例化） | resolved（44:L130） | 「词表匹配的缺陷是 M1 量纲错配——判据量「词命中数」≠缺陷量「律是否适用」…正解把律语义写成 J=⟨S,O,R,V⟩」（强） |
| H-0323 | 自证 | open | `doc:references/41-自我守护律与角色塌缩检测.md#2.2` | M7／四类塌缩（条目自述已写入 41） | resolved（41:L46「### 2.2 四类塌缩」；M7 44:L211 亦在场） | 「六要素身份契约已写入 references/41；四类塌缩自检…任一为真即失去 PASS 资格」与 41§2.2 逐字同构（报告：载体已核验） |
| H-0368 | 自证 | open | `doc:references/44-SKILL载荷下沉存档.md#M7` | M7 | resolved（44:L211「### M7 PASS ≠ 完备」） | 「已固化为第 11 条自证：连续 dump 事件数必须不变。这是自证盲区——原先 10 条都没测兜底幂等」（直接命中） |
| H-0038 | 口径 | open | `doc:references/28-通用认知律.md#A11` | A11（⚠️候选律，未转正） | resolved（28:L153「## A11 · 裁定受认知约束律」文本在场） | 「用户『按"海南口径重写、不整段搬"执行』…纠正 R73『一律重写』过度约束。取号 R74/JR-065」→A11 作用域＋记录要求。⚠️报告诚实标注：A11 当前为 L0→候选（1/3）非转正律；若 A11 最终不转正本条归宿须重判——**落地此条前需用户裁定 A11 地位** |
| H-0141 | 口径 | open | `doc:references/44-SKILL载荷下沉存档.md#M5` | M5＋M1 | resolved（44:L162「### M5 准入门槛」） | 「表头词表曾用『单位/数量/阶段』等通用词→27 处 23 处误报；改…后 5 处全真」＝M5 准入测试完整闭环（中） |
| H-0460 | 派生 | open | `doc:references/44-SKILL载荷下沉存档.md#M3` | M3 | resolved（44:L146「### M3 反馈回流产生层」） | 「缺陷回流R-82…产生层落点＝向腾讯文档实时接口add_paragraph后须核验段落文本非空且非孤立序号」（直接命中；后半工具 API 细节为项目专属，不构成律增量） |
| H-0726 | 派生 | open | `doc:references/28-通用认知律.md#A2` | A2 跨域实例2＋M6 | resolved（28:L34；A2 实例2 28:L40-42；M6 44:L172 邻接） | 「specimens.py --run 实测 >8 分钟…派生链 rescan 重跑后又使旧收据陈旧，须在派生收敛后重跑执行链」＝A2 实例2 事务点收敛近同构（中） |
| H-0140 | 作用域 | open | `rule:R-RULE-02` | R-RULE-02（＋A1 有效作用域） | resolved（archive/.rules.json 有 R-RULE-02「判据的扫描对象集合须等于其声称的全集；射程外的对象不报缺陷、只报通过等于漏报」） | 「arab_dot 要求序号后有空格，`1.检测触发` 这类中文写法整族看不见…enum_seq 立刻 0→7 处真实缺陷」＝典型射程缺陷→漏报 |
| H-0516 | 作用域 | open | `rule:R-RULE-01` | R-RULE-01（＋R166 机制记录） | resolved（archive/.rules.json 有 R-RULE-01 载体不变性「同一物理量换一个合法载体…判据结论必须不变」） | 「识别层补五类"看不见的枚举"…名字不是身份…9→0」＝R-RULE-01 字面表述＋44:258（R166）已登记机制 |

---

## 3. SKIP-ALREADY-LANDED（55 条：判定=(a) 且 status=landed，已有真实承载）

mismatch 标记说明：
- ✅一致＝报告实际承载与当前 landing 相符（报告显式引用落点，或 landing 即承载律的规则形式）；
- ⚠️不可核验＝当前 landing 指向 `skill:bid-tech-proposal/...`（peer 仓），本工作区 `bid-tech-proposal/` 仅含 `archive/.project-alias.json`，**落点文档内容无法开卷核验**（三份报告局限①/②均如此声明）；报告未判落点有误，一致性以报告转述/条目自述为据；
- ❗mismatch待复核＝当前 landing 与报告逐条实际承载**可证实不同**（§8 汇总）；
- ❗待复核＝R467 裁定已把判据链接改议至本地机制（check_scope 等），而 landing 指向 peer 文档，名实是否相符无法在本工作区确认。

### 3.1 判据形态（27 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0019 | `skill:bid-tech-proposal/references/patterns.json#图题/图内标题来源自述曾 88 条穿门` | ✅一致⚠️（报告将落地段 tie 至 A1；peer 未独立核验） | A1（patterns T7a 补"据…"族） |
| H-0039 | `skill:bid-tech-proposal/references/16-约束可执行化.md` | ⚠️不可核验 | M1＋M10（判据挂错层） |
| H-0054 | `skill:bid-tech-proposal/references/16-约束可执行化.md` | ⚠️不可核验 | M1（判据落点形态实证·正向） |
| H-0101 | `skill:bid-tech-proposal/references/13-判据演化与失败形态.md#结构⇔内容双向对账` | ✅一致⚠️（报告：落点＝13-判据演化） | （族）M1/A1，回流台账 |
| H-0129 | `skill:bid-tech-proposal/references/25-闭环物理量与判据拓扑.md` | ✅一致⚠️（报告：落点＝25-闭环物理量） | M1/A2（物理量建模） |
| H-0131 | `skill:bid-tech-proposal/references/25-闭环物理量与判据拓扑.md` | ⚠️不可核验 | M1（实例与机制分界） |
| H-0255 | `skill:bid-tech-proposal/references/21-插图版式递归核查与判据分层.md#会命中设计性贴边标注` | ⚠️不可核验 | A1（盲区＝穿透；结构关联） |
| H-0302 | `rule:R-RULE-10` | ✅一致（显式落地） | M1/R-RULE-10 |
| H-0381 | `skill:bid-tech-proposal/SKILL.md#恒真或恒无解 ⇒ 判别力 0 ⇒ 判据是装饰` | ✅一致⚠️（报告显式引落地锚→M1+J） | M1＋J |
| H-0396 | `skill:bid-tech-proposal/references/23-零信息句的语法谱系与判据分层.md` | ⚠️不可核验 | J＋M1（四粒度） |
| H-0411 | `rule:R-RULE-18` | ✅一致（显式落地） | R-RULE-18/M1（exists≠readable） |
| H-0427 | `skill:bid-tech-proposal/scripts/imgfix.py#看起来有` ＋ `rule:R-RULE-18` | ✅一致⚠️（R-RULE-18 可核验一致；imgfix.py peer 不可核验） | R-RULE-18/M1（同 H-0411，疑同源重复） |
| H-0471 | `skill:bid-tech-proposal/references/25-闭环物理量与判据拓扑.md#不依赖自动判死的准确性` | ⚠️不可核验 | M9（非本族两锚，既有律关联） |
| H-0476 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md` | ⚠️不可核验 | M3（反向回填结构化） |
| H-0478 | `rule:R-RULE-10` | ✅一致（显式落地） | M1/R-RULE-10（量纲错误提级） |
| H-0511 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#换项目即不成立` | ✅一致⚠️（落地节题即报告引语） | J（换域只换 O） |
| H-0520 | `skill:bid-tech-proposal/SKILL.md#判据真源唯一` | ✅一致⚠️（报告显式引落地锚） | M8（真双源→改只输出建议） |
| H-0545 | `rule:R-RULE-06` | ✅一致（显式落地） | A3/R-RULE-06（状态迁移四通） |
| H-0626 | `skill:bid-tech-proposal/SKILL.md#要得到非零漏报率必须有一份集合不来自被审对象` | ✅一致⚠️（报告显式引落地锚） | C59/M5（自证须含负例） |
| H-0635 | `skill:bid-tech-proposal/SKILL.md` | ⚠️不可核验 | M-05（参考值须回权威源，第4次复发） |
| H-0640 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#查错载体造出来的` | ⚠️不可核验 | M-05（与 H-0635 同源重复） |
| H-0665 | `skill:bid-tech-proposal/SKILL.md#有样本使它报出、也有样本使它不报` | ⚠️不可核验 | C59（负例自证） |
| H-0746 | `rule:R-RULE-10` | ✅一致（显式落地） | M1/R-RULE-10（判据量对齐缺陷量） |
| H-0752 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#已失效但残留` | ⚠️不可核验 | M1（入网完整判据） |
| H-0756 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#同一骨架一处改坏必须被杀` | ⚠️不可核验 | C59（守门层自身须被独立验证） |
| H-0759 | `skill:bid-tech-proposal/references/13-判据演化与失败形态.md#判据的物理量必须对齐缺陷的物理量` | ✅一致⚠️（落地节题＝M1 标题，报告显式引） | M1（显式） |
| H-0771 | `skill:bid-tech-proposal/references/patterns.json#元话语·信息对象总族` | ⚠️不可核验 | M10＋A1（信息对象三问扫全载体） |

### 3.2 自证（5 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0052 | `rule:R-RULE-13` | ✅一致（R-RULE-13＝M4 同文；报告：M4 机制化形态＋M7 部分） | M4/R-RULE-13＋M7 部分 |
| H-0225 | `rule:R-RULE-07` | ✅一致（R-RULE-07＝M-05 同文） | M-05（旧序页码误当现序＝复述漂移） |
| H-0711 | `rule:R-RULE-07` | ✅一致 | M-05＋A2 部分（磁盘新鲜证据复核） |
| H-0738 | `skill:software-engineering-cognition/scripts/cognitive_bootstrap.py#append-only 声明更正块` | ✅一致（**本工作区已核**：_amendment_blocks 在 cognitive_bootstrap.py L213/L235/L450 在场） | A7 同母题（声称有而载体无）＋M6 同向 |
| H-0758 | `skill:software-engineering-cognition/scripts/journey_review.py#R343 轮次迹证分级` | ✅一致（**本工作区已核**：journey_review.py L245「R343 轮次迹证分级…缺陷量=轮次不可追溯，不是 growth-ledger 没条目」在场） | M1（缺陷量=不可追溯）＋M6 |

### 3.3 口径（5 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0301 | `rule:R-RULE-02` | ❗**mismatch待复核**：报告实际承载＝M1（判据口径向缺陷量对齐），当前 landing＝R-RULE-02（作用域对齐，另一条律） | M1（＋A11 作用域） |
| H-0391 | `rule:R-RULE-02` | ❗**mismatch待复核**：报告实际承载＝M-05（汇总数对明细求和；＝R-RULE-07），当前 landing＝R-RULE-02 | M-05/R-RULE-07（双口径同报） |
| H-0482 | `rule:R-RULE-02` | ❗**mismatch待复核**：报告实际承载＝M1/M-05/A1（词表污染分母），当前 landing＝R-RULE-02 | M1＋M-05 双命中（＋A1 同型） |
| H-0534 | `skill:software-engineering-cognition/references/44-SKILL载荷下沉存档.md#真相源五态` | ✅一致（**本工作区已核**：44:L262「真相源五态（R168）」在场，报告判近同构） | 44#真相源五态（＋M-05 分母纪律/M2 邻接） |
| H-0598 | `rule:R-RULE-02` | ✅一致（报告承载含 R-RULE-02：「命中 A1/R-RULE-02」） | A1＋R-RULE-02（穷举窗口内对象） |

### 3.4 派生（2 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0725 | `skill:software-engineering-cognition/references/62-主动认知闭环：执行回流与元机制主动挖掘.md#执行回流与元机制主动挖掘` | ✅一致（**本工作区已核**：references/62 文件在场；报告：载体已核验） | M3（回路闭合）＋A2（声明≠消费） |
| H-0739 | `skill:software-engineering-cognition/scripts/addr_probe.py#AD-1 序号当身份` | ✅一致（**本工作区已核**：addr_probe.py L24/L50「AD-1 序号当身份」在场；44:L235 AD 位登记） | M2（再生成形态）＋A7（可回滚）＋AD-1 机制 |

### 3.5 作用域（14 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0085 | `skill:bid-tech-proposal/references/13-判据演化与失败形态.md#结构变更必须做回指闭包` | ✅一致⚠️（条目自述 13.10 节已承载「作用域按物理量收窄」；peer 未独立核验） | A1/R-RULE-02/M1（回流记录） |
| H-0473 | `gate:check_cell_gap_queue#缺口从来没有产出边` | ✅一致（R467 裁定「确认→check_cell_gap_queue」；**本工作区已核**：check_cell_gap_queue 在 scripts/cognition_gate.py 等在场） | A2（触发≠消费）＋A1/R-RULE-02 |
| H-0495 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#谁在射程外` | ❗**待复核**：报告实际承载＝48号文（archive/cold/references/48-target审计与判据作用域.md）＋cogledger.py#check_scope（R467 确认裁定），landing 指向 bid 19 号文（peer 不可核验），名实是否相符待复核 | R162 判据作用域律（48号文＋check_scope L6） |
| H-0523 | `skill:bid-tech-proposal/references/13-判据演化与失败形态.md#位置不是身份` | ❗**待复核**：R467 裁定「确认→改议 cogledger.py#check_scope」（射程须自证＝check_scope L6 字面主题），landing 指向 bid 13（peer 不可核验） | R-RULE-01＋C59/check_scope L6 |
| H-0541 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#已判不存在` | ⚠️不可核验（报告未引 landing；承载＝J 族锚 why 逐字同旨，「锚点即承载」） | J（45#S 维；作用域须可判否） |
| H-0549 | `skill:bid-tech-proposal/references/25-闭环物理量与判据拓扑.md#没有分母的计数不是物理量` | ❗**待复核**：R467 裁定「确认→改议 cogledger.py#check_scope」（射程外全绿＝check_scope L6 字面对应），landing 指向 bid 25（peer 不可核验） | R-RULE-02＋check_scope L6 |
| H-0632 | `rule:R-RULE-10` | ✅一致（R44 已按用户裁定并入 R-RULE-10；landing 已带） | R-RULE-10（分区取证） |
| H-0638 | `rule:R-RULE-10` | ✅一致（同上；与 H-0632 重复记录，收口应并条） | R-RULE-10 |
| H-0674 | `skill:bid-tech-proposal/references/24-项目开荒与目录规范.md#避免跨项目污染` | ⚠️不可核验（报告承载＝44:109 三层分离＋44:275 宿主无关原则，均本地在场；landing peer 不可核验） | 三层分离＋宿主无关原则（＋R154） |
| H-0675 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#恒真或恒无解` | ⚠️不可核验（R467 曾驳回其判据链接——判据链接未落≠律层承载存在；机制 check_silence_and_fail_open 本工作区已核 cognition_gate.py:3149 在场） | 40:58-60 处置纪律＋check_silence_and_fail_open＋宿主无关原则 |
| H-0698 | `skill:bid-tech-proposal/SKILL.md#权威源必须可机读` | ⚠️不可核验（R467 驳回判据链接；律层承载 M-05/E4 本地在场） | M-05＋E4（44:106） |
| H-0750 | `skill:bid-tech-proposal/references/19-元层-认知分层与共性抽取.md#样本侧的同义反复` | ❗**待复核**：R467 裁定「确认→改议 check_scope」仅覆盖②（置信度 low）；报告承载①check_self_outputs/③check_landing_forms（均本地已核在场），landing 指向 bid 19（peer 不可核验） | R-RULE-02＋check_scope:1028＋check_self_outputs＋check_landing_forms |
| H-0754 | `skill:bid-tech-proposal/references/13-判据演化与失败形态.md#重编号必须回写到产生层` | ⚠️不可核验（报告承载②M8/R-RULE-02、③R160；①连通度＝机制增量建议挂账非建律） | M8＋R-RULE-02＋R160 |
| H-0766 | `rule:R-RULE-11` | ✅一致（landing 已带 R-RULE-11；R467 驳回判据链接——链接未落≠律层无承载） | R-RULE-11/R-RULE-12/R-RULE-02 |

### 3.6 载体（2 条）

| id | 当前 landing（非 pending 段） | mismatch | 报告逐条实际承载 |
|---|---|---|---|
| H-0150 | `skill:bid-tech-proposal/scripts/facttrace.py#该表就是该数值的首次载体` | ⚠️不可核验（报告明示 peer 仓不可验证；承载＝M-05 逐项形态＋A2） | M-05＋A2（首次载体逐项确认） |
| H-0521 | `rule:R-RULE-15` | ✅一致（landing 已带 R-RULE-15；报告：实际承载 M6/R-RULE-15＋C59/R-RULE-19——族锚 A2/A7 映射错位，但当前 landing 与实际承载相符） | R-RULE-15（fail-closed）＋R-RULE-19（元门禁自验） |

---

## 4. EXCLUDE-存疑（2 条：判定=(a) 但报告标存疑——不落地）

| id | family | 当前status/landing | 存疑理由（报告原文要旨） |
|---|---|---|---|
| H-0120 | 自证 | landed；`rule:R-RULE-03` | 报告判 (a) 但标【存疑：文本截断】：条目以「——」截断，「假阳性 1/3」的确切含义无法确认，否决的数字证据不完整。律关联方向（R-RULE-03 重复判据射程＋M5 准入测试）与当前 landing 一致，但证据不完整——不作为干净样本，收口前建议人工复核原文。 |
| H-0137 | 派生 | open；仅 `pending-rule:fam:派生@2027-06-30` | 报告判 (a) 但标【重大存疑：回流落点在场性核验失败】：条目声称「references/25 新增 §12」，实读 25 仅有 §1–§5（本轮复核确认：25 只有 §1 X7/§2 X8/§3 四计划位/§4 静默检视标记/§5 复判触发，无 §12），且声称内容关键词全库零命中。若回流从未兑现，本条自身就是 M11 落点缺失/M3 回流失效的实例而非 M3 的实例。**不落地**；建议 root 核查轮转档案或 R 轮次记录后定归属。 |

---

## 5. DEFER-(b)（12 条：需新建律/预留候选——用户裁建律，不落地）

| id | family | 候选律主题（报告 §5.5 等） | 备注 |
|---|---|---|---|
| H-0374 | 自证 | 上界不等式对账形态：`max(合法实测) <= declared`，越界＝主张被推翻；边界登记须带 falsifier＋derivation | 与 H-0415 近重复对（本条多 R131 归属号）；兑现时须定一条为权威源 |
| H-0415 | 自证 | 同 H-0374（措辞压缩版） | 近重复对；并存即 M-05 复述漂移风险 |
| H-0377 | 自证 | 矛盾处理管线＋成长完成判据：检测→分类→归层→归因→裁决→机械化→双向自证→退役；只有「机械化+换人可复现」才算成长 | 与 H-0418 近重复对（本条多「停在前段一律记负债」半句） |
| H-0418 | 自证 | 同 H-0377（压缩版） | 近重复对 |
| H-0788 | 口径 | 处置轨迹升维：缺口无法自动修复（死锁）时轨迹不终止而升维为「诊断为什么没有机制能修它」，机制拓扑诊断产物即处置轨迹本身 | 最近既有律 M9 方向相同机制不同；建律与否属 root |
| H-0510 | 派生 | 通用机制去项目耦合：通用引擎须参数化（--project）、不得含项目专有假设 | 第二落点 escalation-ledger.json 属 bid peer 仓，本工作区不可核验（报告已标存疑，不影响 (b) 判定） |
| H-0526 | 派生 | 派生缓存键维度完备：键须含影响结果的全部维度（例：改 (id(node), path_name)） | 增量薄且特定于单次修复；是否成文属 root 决策 |
| H-0139 | 作用域 | 自证独立性簇（循环自证/证据不独立）：边界由被审对象自身给出→缺陷自证合法 | **未被 R44 预留捕获（缺口）**：候选「自证独立性律」evidence_ids=[H-0626,H-0634,H-0639] 不含本条；是否并入证据链（复现 3→4）属 root 裁定；裁定前禁止借既有律换皮（semantic_alignment.py:819-823 防换皮机制在场） |
| H-0612 | 作用域 | 端到端阳性对照：组件对≠链路对，从未证明整条链对已知正确样本能命中 | 独立增量但与候选簇不同格；复现数存疑（队列内仅此一例，<3 门槛）——不宜单独建律 |
| H-0634 | 作用域 | 自证独立性律**预留候选实例**（R44 reserved_pending_ruling，recurrence=3，needs_user_ruling） | 收口路径＝R301 三阶段核验＋用户裁定；不得回填既有律。与 H-0639 重复应并条 |
| H-0639 | 作用域 | 同 H-0634（另一文件记录：MEMORY.md） | R467 判「存疑（置信度 low）」；与 H-0634 并条 |
| H-0679 | 作用域 | 读者分层母规则：创作源唯一＋交付件净化＋执行点不可绕过（读者是信息的"作用域"） | 真增量但复现<3（locus=undecidable；R44 pending_coordinate_alias j_incomplete:V）——建议作候选观察项挂账，不直接建律；第二落点 deliverable_sanitizer.py 属 peer 仓不可核验 |

---

## 6. LEDGER-(c)（30 条：噪声/台账——走欠账/台账通道，与落地分开，不建律）

### 6.1 判据形态（18 条）

| id | 理由（报告要旨） |
|---|---|
| H-0311 | 阈值参数设计决策记录（T1-T5 intentional 变动），非判据形态缺陷实例 |
| H-0318 | 存疑：实现缺陷清单 D1-D5，仅 D2 触及判据弱但未给可判别形态；证据不足 |
| H-0319 | 幂等键实现缺陷与修复纪律；主体是实现修复非判据形态实例 |
| H-0375 | 存疑：M11 分诊 SOP 属处置流程；若 root 认 M11 为方法锚可改判 (a)（与 H-0416 疑似同源重复） |
| H-0404 | 内容守恒判据**被正确执行并抓到缺陷**，不构成「判据写错形态」 |
| H-0408 | P13 审查执行结果记录，证判据**有效**而非形态缺陷 |
| H-0416 | 存疑：同 H-0375（M11 分诊 SOP），疑同源重复 |
| H-0483 | 聚族门槛 n≥2 治理规则，属台账治理（本条可作「单例不立律」依据） |
| H-0488 | 终态指标记录（状态台账），无判据形态内容 |
| H-0509 | 存疑：与落地锚「19#根不是入参」关系不明（条目说注册表由入参给，锚标题说根不是入参）。**status=landed——弱关联落地，建议收口复核名实** |
| H-0537 | 存疑：landing_link 工具入口台账，属执行器建设；与 A1 同型但无名单穿透 |
| H-0542 | 存疑：条目文本不完整（以冒号截断无正文），证据不足 |
| H-0645 | 存疑：检测脚本实现教训（grep 排除自身进程），属检测实现。**status=landed——弱关联落地，建议复核** |
| H-0692 | 存疑：元机制建设台账（check_cultivation 合入 check_redemption），属执行器建设结果 |
| H-0694 | 存疑：元机制辨析记录，辨析非判据形态实例 |
| H-0696 | 存疑：gate 修复台账（5缺陷 fail-closed 修复），属执行器修复结果 |
| H-0728 | 存疑：用户指令与纠正台账，与 J 同型弱。**status=landed——弱关联落地，建议复核** |
| H-0783 | 存疑：记忆架构三性判据，域专用单例；按 H-0483 聚族门槛 n≥2 单例不立律；是否立律属治理决策 |

### 6.2 自证（0 条）／口径（3 条）／派生（2 条）／作用域（7 条）／载体（0 条）

| id | family | 理由（报告要旨） |
|---|---|---|
| H-0008 | 口径 | 项目专属裁定快照（海南项目一次性决定），无可迁移口径方法增量。注：既有第二落点 R-RULE-02 与条目内容不对应，疑为词表驱动归类噪声（family_by=backfill:vocab:指标）——已 landed，建议复核 |
| H-0587 | 口径 | 存疑：对具体交付物（docx）的结构事实描述；文本以「；」结尾疑为截断片段，证据不支持 (a)/(b) |
| H-0680 | 口径 | 存疑/边界：呈报稿口吻转换记录（文档写作模板非判据律）；locus=undecidable。若 root 认为「口径转换须保实质结论」值得成文属 root 决策 |
| H-0283 | 派生 | 项目专属布局/审美反馈；③「是否自动回流」是疑问句非认知声称 |
| H-0667 | 派生 | 存疑：项目专属大纲修复记录；M2 前提（存在真相源 S 与 generated-by 头）未证——若大纲为手写件则 M2 不适用 |
| H-0160 | 作用域 | 债清单记录（R467 存疑：非机制主张）；「作用域缝隙」点在 R-RULE-02 射程内，其余为实现待办——走欠账处置（debt ledger） |
| H-0239 | 作用域 | 待用户决策队列项（内核存放位置），无律内容；family_by 与 landing 族不一致（词表回填猜测） |
| H-0462 | 作用域 | 纯挂账记录（容量字节数/存量数/待改项），无新律内容 |
| H-0502 | 作用域 | 跨项目复用观察＋待办（须参数化契约）；R44 no_strong_hit |
| H-0652 | 作用域 | 澄清记录（设计裁剪≠版本退化），无规范增量；R44 no_strong_hit；如需保留可并入 H-0674 族记录 |
| H-0687 | 作用域 | 元记录——本条记录的就是「H7 待建律族级归纳」任务过程本身，属过程台账 |
| H-0767 | 作用域 | 实例层规格（docx 段距三角色落盘参数）；R467 驳回「类比不是消费关系——不硬确认」。诚实备注：条目所引「母规则按作用域分别声明」在律库未检索到独立律文，若 root 认为独立增量应另走窄问 |

---

## 7. 锚点核验记录（LAND 39 条建议目标锚，全部本地实读）

| 建议锚 | 实读位置 | 状态 |
|---|---|---|
| `references/44-SKILL载荷下沉存档.md#M1` | L130「### M1 判据物理量须对齐缺陷物理量」 | resolved |
| `references/44-SKILL载荷下沉存档.md#M2` | L138「### M2 派生与创作显式分离」 | resolved |
| `references/44-SKILL载荷下沉存档.md#M3` | L146「### M3 反馈回流产生层」 | resolved |
| `references/44-SKILL载荷下沉存档.md#M5` | L162「### M5 准入门槛」 | resolved |
| `references/44-SKILL载荷下沉存档.md#M7` | L211「### M7 PASS ≠ 完备」 | resolved |
| `references/44-SKILL载荷下沉存档.md#真相源五态`（SKIP H-0534 用） | L262「**真相源五态**（R168）」 | resolved |
| `references/28-通用认知律.md#A1` | L13「## A1 · 名单守卫律（Guard-the-guard）」 | resolved |
| `references/28-通用认知律.md#A2` | L34「## A2 · 触发≠消费律」 | resolved |
| `references/28-通用认知律.md#A11` | L153「## A11 · 裁定受认知约束律」——文本在场；⚠️但 A11 为候选律（L0→候选 1/3，报告标注）未转正 | resolved（律地位存疑） |
| `references/45-最小问题基J与六套定义投影表.md#三、坐标变换` | L69「## 三、坐标变换」 | resolved |
| `references/41-自我守护律与角色塌缩检测.md#2.2` | L46「### 2.2 四类塌缩（每轮最短自检…）」 | resolved |
| `rule:R-RULE-01` / `rule:R-RULE-02` | archive/.rules.json 实读含 R-RULE-01（载体不变性）、R-RULE-02（作用域对齐） | resolved |
| `scripts/cognitive_bootstrap.py#_amendment_blocks`（SKIP H-0738） | L213/L235/L450 | resolved（本地） |
| `scripts/journey_review.py#R343 轮次迹证分级`（SKIP H-0758） | L245 起 | resolved（本地） |
| `scripts/addr_probe.py#AD-1 序号当身份`（SKIP H-0739） | L24/L50 | resolved（本地） |
| `gate:check_cell_gap_queue`（SKIP H-0473） | scripts/cognition_gate.py 等 3 文件实读在场 | resolved（本地） |
| `cogledger.py#check_scope`（H-0495/0523/0549/0750 报告承载） | cogledger.py:65「L6 射程 每个判据自报 (扫到, 全集)；差集非空 ⇒ SKIP 而非 PASS」；check_scope def 于 L1027 | resolved（本地） |
| `cognition_gate.py:3149 check_silence_and_fail_open`（H-0675 报告承载） | L3149 def 在场；另 check_landing_forms:595、check_self_outputs:4972、check_abstraction_lattice:4045 | resolved（本地） |
| `references/41` 四类塌缩（H-0323） | L46-55 实读确认 | resolved |
| `references/25`（H-0137 存疑核验） | 实读仅 §1–§5，**无 §12** | 证实报告「回流落点缺失」 |
| `archive/cold/references/48-target审计与判据作用域.md`（H-0495 承载） | 文件在场 | resolved |
| `references/62-主动认知闭环….md`（SKIP H-0725） | 文件在场 | resolved |

## 8. 当前 landing 与报告实际承载冲突/待复核汇总（供用户优先审阅）

**❗mismatch待复核（可证实不同，3 条）**：
- H-0301（口径）：landing=`rule:R-RULE-02`；报告实际承载＝**M1**（判据口径向缺陷量对齐）。
- H-0391（口径）：landing=`rule:R-RULE-02`；报告实际承载＝**M-05/R-RULE-07**（汇总数对明细求和）。
- H-0482（口径）：landing=`rule:R-RULE-02`；报告实际承载＝**M1/M-05/A1**（词表污染分母）。

**❗待复核（R467 裁定改议本地机制，landing 却指向 peer 文档，4 条）**：
- H-0495：landing=bid 19#谁在射程外；R467 确认→改议 `cogledger.py#check_scope`（报告承载＝48号文＋check_scope）。
- H-0523：landing=bid 13#位置不是身份；R467 确认→改议 check_scope（承载＝R-RULE-01＋C59）。
- H-0549：landing=bid 25#没有分母的计数不是物理量；R467 确认→改议 check_scope（承载＝R-RULE-02＋check_scope L6）。
- H-0750：landing=bid 19#样本侧的同义反复；R467 仅覆盖②（low）；承载①③＝check_self_outputs/check_landing_forms（本地在场）。

**⚠️不可核验（19 条）**：所有 `skill:bid-tech-proposal/...` landing（判据形态 13 条：H-0039/0054/0131/0255/0396/0471/0476/0635/0640/0665/0752/0756/0771；作用域 6 条：H-0150/0541/0674/0675/0698/0754）——本工作区 `bid-tech-proposal/` 仅含 `archive/.project-alias.json`，落点文档内容无法开卷核验（三份报告局限①/②）。其中报告另标「弱关联落地，建议复核」3 条（均 (c) 已 landed）：H-0509、H-0645、H-0728。

**另**：✅一致⚠️ 9 条（H-0019/0085/0101/0129/0381/0511/0520/0626/0759）为 peer 锚但报告显式引用落点且 tie 至承载律，一致性以报告为据、未独立核验。

---

## 9. 局限（诚实报告）

1. **peer 仓锚点不可核验**：`skill:bid-tech-proposal/...` 共 22 条 landing（含 SKIP 19＋DEFER H-0510/H-0679 第二落点＋EXCLUDE 外）无法在本工作区开卷核验；相关一致性判断仅依据报告转述与条目自述。
2. **判定依据＝队列 text 字段**：条目 evidence 指向 `.workbuddy/memory/*.md` 等外部原始源，不在本工作区；未回溯原始 memory 核验 text 摘录 fidelity（三份报告局限②同此）。
3. **H-0038 的 A11 为候选律**：文本锚可解析但律地位（L0→候选 1/3）未转正——落地与否属用户裁定，不是本清单可代决事项。
4. **(b) 类 12 条全部未落地**：建律/并簇/权威源指定/是否并入 R44 预留候选，均待用户与 root 裁定；本清单只列主题。
5. **近重复对未合并**：H-0131↔H-0132（后者在 LAND，落地前建议并条）、H-0374↔H-0415、H-0377↔H-0418、H-0411↔H-0427、H-0635↔H-0640、H-0632↔H-0638、H-0634↔H-0639、H-0375↔H-0416——去重决策属 root。
6. 本清单为只读构建；未执行任何落地/apply；未改动 harvest-queue.json/references/scripts/archive 任何既有文件。
