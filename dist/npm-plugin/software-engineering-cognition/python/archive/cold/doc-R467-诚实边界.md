## 5. 诚实边界（不真之处与未覆盖之处）

1. **节点验证态均为 unverified**：5 节点 `verification_state=unverified`（basis=other；N-365 所引两节点 basis=other/test 但同样 unverified）。
   cg-mem 解析＝**存在级**（节点实存＋active），与 reflow_guard 现有 kinds 同语义（anchor/crit/family 皆只核存在）；
   **不**表示该认知已被验证。消费维（R466：被读进逻辑里 vs 只被存起来）仍是另一维，勿把「cg-mem 落地」读成「已验证认知」。
2. **其余 17 条 weak 与本次扩展无关**（扩词表不改变其判定）：M-272/M-273/M-274/M-275/N-359/N-360/N-362/N-364/
   C-368/D-257/D-258/C-369/R-406/M-286/D-259/C-370/R-407——散文式 reflow_to、零可提取 token，是真 weak，需另落。
   其中 **D-257（R425）** 特别值得注意：reflow_to 写「cg structural 节点（链锚更正通道）」但**未给节点 id**——
   扩词表也提取不到；台账 append-only 不可回填 D-257 本身，只能由未来补正条目登记实际 structural 节点 id 后转可核。
3. **M-278/M-279/N-365 所引 2 节点**（mem_1798002579913_261046 / mem_1798008386274_71be27）仅核了存在性
   （cg status ok＋盘上文件），未逐一读内容核对应——它们本就 reflowed，内容对应非本次弱判诊断的必需项。
4. **本诊断不改变任何当前判定**：4 条 weak 在现版 reflow_guard 下仍如实报 weak（不硬凑）；§6 提议供下一轮实施者采纳。

