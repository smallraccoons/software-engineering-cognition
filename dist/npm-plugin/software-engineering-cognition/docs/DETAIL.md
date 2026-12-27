# 软件工程认知

工程产物闭环审计与多智能体协作纠偏。核心命题：把「这次为什么错、错在哪一层」记下来，变成下一次能自动检查的规则（本质契约 E1–E5，门禁 cognition_gate 真对账）。

## 插件里有什么

- **13 个对话工具**：gate（认知门禁）、executive_brief（一屏总情）、cognition_map（认知语料多维聚合）、harvest / harvest_promote（收获与晋升）、criteria_list / disposition_list（判据与处置）、rulings_pending（待裁决）、consume_candidates（复用候选 surfacing）、jr_latest、route_task、practice、selftest。
- **认知工作台**：侧栏「工程认知」入口 → 六视图（闭环总览／方向／实践／认知／治理／能力·工具）。长列表分页＋检索、计数可下钻到对应视图、洞察/教训最小 markdown 渲染；只读呈现，数据缺失不假绿（端点回落缓存时显诚实横幅）。
- **运行时技能**：把包内 SKILL.md（认知方法论与判据库）注册为 DSH skill——安装即可在 `/` 菜单与模型目录见。

## 怎么用

- 在对话里说：「体检」（跑门禁）、「总情/简报」（一屏总情）、「复盘」（认知提炼）、「判据清单」「待裁决」（看队列）。
- 工作台是只读展示：不修改状态、不替代门禁裁决；数据不可用时呈现引导，不假绿。

## 已知限制

- 工作台数据端点依赖宿主 webServer 服务；缺失时面板降级为使用引导（fail-closed，不冒充就绪）。重启后以状态根提示文件＋磁盘缓存兜底（stale-while-revalidate，诚实标注 cached/cachedAt/reason）。
- 工作台展示「最近活动工作区」（最近一次工具调用的状态根，或插件配置的 root），不随会话自动切换。
- 技能注册为静态快照（安装时包内 SKILL.md）；引擎更新随插件版本升级。