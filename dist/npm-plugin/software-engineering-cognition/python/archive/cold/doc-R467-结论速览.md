## 0. 结论速览

| 问题 | 读数 |
|---|---|
| weak（formal_landing）总数 | 21 条（absorption_engagement 判红清单） |
| 其中 reflow_to 含 `mem_\d+_[0-9a-f]+` | **4 条**：M-280（R426）· M-281（R427）· M-283（R428）· M-284（R450） |
| 涉及唯一 cg 节点 | **5 个** |
| 节点实存（cg status ok＋盘上文件） | **5/5 实存**，全部 lifecycle=active、protected（importance≥0.7） |
| 节点内容与台账认知对应 | **5/5 对应**（功能名逐字级对应，CCG 六要素格式完整） |
| 判定 | 这 4 条 weak 是**误判**：认知实已落 cg 环节，reflow_guard 不识别 `mem_` 形态 → 提取 0 token → 弱判 |
| 词表扩展后预计 | **weak 21→17（4 条转 reflowed）**；reflowed 160→164；判红清单 21→17 |

另两条诚实发现（详见 §5）：D-257 引 cg structural 节点但**无节点 id**，扩词表也救不了，是真 weak；
其余 16 条 weak 与 cg-mem 无关（散文式 reflow_to、零可提取 token），须另落。

