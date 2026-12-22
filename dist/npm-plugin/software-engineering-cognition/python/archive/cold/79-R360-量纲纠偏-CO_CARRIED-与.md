## 2. 量纲纠偏：CO_CARRIED 与 COG→CRIT DEPEND 不是同一量（撤回「必须合并」）

读数核查：
- `cognition_graph.CO_CARRIED` 是 cognition↔cognition 边：landing-map.links 中**两条认知被同一判据锚定**才相连；43 节点里 31 有这类共载边，涉及 10 个判据。它是「共载相似性/溯源簇」，不是判据说对认知一一实证。
- `dimension_reflow` 的 `COG→CRIT DEPEND` 来自 **criteria-index.consumes 字段里的 H-id**：判据声明自己消费某条认知作为输入（57边覆盖32判据），方向是认知→判据，含义是「判据依赖该认知载体」。
- 一个是共载二跳邻接，一个是 consumes 直接输入依赖：主语/方向/关系量纲都不同。R357/78 把它们都叫「直接实证」并称「两投影不一致需收束」是**量纲混用**，R360 撤回该欠账表述。
- 正确口径：覆盖问题分开报——共载锚定 10 判据（31节点）；consumes 依赖 32 判据；两者可并用作不同证据路线（锚定/依赖），不得合成一个「实证覆盖率」也不得互否。12 个 H 节点无 CO_CARRIED 共载边只是没有第二认知共享判据，不等于无判据依赖它们；后续如需「认知被承重」读数，应以 consumes∪landing-link（带类型分列）派生。

