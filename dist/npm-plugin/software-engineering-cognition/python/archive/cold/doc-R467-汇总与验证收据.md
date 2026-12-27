## 三、汇总与验证收据

| 分类 | 条数 | 锚点 |
|---|---|---|
| 实存落点·高置信 | 17 | M-285 M-287 M-298 M-272 M-273 M-274 M-275 N-359 N-360 N-362 D-258 R-406 D-259 R-407 M-280* M-281* M-283* M-284*（* 含 cg 待核验维度，仓库侧落点高置信） |
| 实存落点·中置信 | 3 | N-364 C-368 C-369（均 D-257* 同注） |
| 待cg词表核验（仓库侧已补实存落点） | 5 | D-257 M-280 M-281 M-283 M-284 |
| 不宜落地 | 2 | M-286 C-370 |
| 需新建 | 0 | — |

**计数口径**：24 条＝实存落点 22（3 true-debt＋19 weak）＋不宜落地 2。其中 5 条（D-257 M-280 M-281 M-283 M-284）cg mem_ 节点维度标「待cg词表核验」，仓库侧补充落点均实存可解析。

**验证方法（只读·可复算）**：
1. 24 条锚点/round/现 reflow_to 经 `reflow_guard.parse_entries` 实读台账提取（未手抄）。
2. 所有提议落点逐一磁盘核验：脚本 exists＋关键符号源码级在场（check_layer_model_anchor/_rebuild_decision/ascent_coverage/_r463_ledger_dependency_edges/_relation_type/_unquoted/ITEM_ROUND/derived_by 停写注释/EXTRA_ACTIONS/def add_criterion/def _src_hash 等）；判据键核于 archive/.criteria-index.json（160 键）；模式核于 archive/governance/carrier-manifest.json（contradiction-dissolution-sop-v1/round-alignment-v1/growth-topology-sop-v1 实存）；文档核于 references/（120/113 非 stub）。
3. 全部 22 条提议串经 `reflow_guard.extract_tokens + ReflowContext.resolve` 离线模拟：**全部 token 可解析**（无不可核 token 添噪）。
4. 台账零改动；本档为唯一写入件。

**遗留诚实声明**：
- cg mem_ 节点（M-287 之 mem_1798080446477_87bcfe、M-298 之 mem_1798091073795_99052f 亦条目正文自证）的词表核验不在本任务范围，以核验智能体结论为准。
- M-272 现 reflow 之「journey_review._stable」经实核不存在，真符号为 `_src_hash`——提议已纠正；回填台账时建议以声明补正注记此纠正（append-only·不改原文）。
- N-364/C-368 之外向部分（npm bump/GitHub Release/LICENSE/README 根文件）与 R-406/M-283 之「下一轮候选」均无当前仓库产物，如实排除不硬凑。