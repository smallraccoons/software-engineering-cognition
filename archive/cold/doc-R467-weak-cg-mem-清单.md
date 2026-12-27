## 2. weak × cg-mem 清单（4 条 / 5 节点）

21 条 weak **全部 tokens=0**（一个可提取产物引用都没有）——`mem_` id 是这 4 条 reflow_to 中唯一的产品引用形态，故零 token → weak。

| 台账 | 取号轮 | reflow_to（摘） | 引用的 cg 节点 |
|---|---|---|---|
| M-280 | R426 | 「cg contextual 节点 mem_1798040984497_c0ffe5（manifest 驱动载体内核 carrier_kernel，CCG 六要素）…」 | `mem_1798040984497_c0ffe5` |
| M-281 | R427 | 「cg contextual 节点 mem_1798074169754_6cf6ef（判据消解·对账偏差腿代理认知地位，CCG 六要素；问题侧见两线分叉结构认知 mem_1798073624765_5420cf）…」 | `mem_1798074169754_6cf6ef` ＋ `mem_1798073624765_5420cf` |
| M-283 | R428 | 「cg contextual 节点 mem_1798075783310_3528d1（矛盾消融五步法·CCG 六要素）…」 | `mem_1798075783310_3528d1` |
| M-284 | R450 | 「cg contextual 节点 mem_1798076930214_951e03（生长拓扑 SOP·CCG 六要素·ACCEPT 无冲突）…」 | `mem_1798076930214_951e03` |

台账行位：M-280→L6092、M-281→L6100、M-283→L6138、M-284→L6147（growth-ledger.md）。

**为什么现在提取不到**：`TOK_PATTERNS` 八种形态（anchor/crit/family/ref/script/arch/contra/filehash）均不匹配
`mem_1798040984497_c0ffe5`；裸模块名逻辑（BARE_RE）要求紧邻 CJK（\u4e00-\u9fff）或门禁关键词，而 mem_ id 后随全角
「」（U+FF08，不在 CJK 区）→ 也不计。于是 tokens=0 → `classify` 判 weak（「有文本但一个产物引用都提不出」）。

**旁证（已 reflowed 的 3 条也引 cg-mem）**：M-278、M-279、N-365 的 reflow_to 亦含 mem_ 节点
（`mem_1798002579913_261046`、`mem_1798008386274_71be27`，cg status 均 ok:true、active）——它们靠**其他** token
（references/63、X1、M-278/M-279 锚点、references/28）已判 reflowed，不受影响；扩词表后各 +1 token（均可核）。

