## 3. 我自己的抽离回归：check_layout_hygiene 委托落空 → scope指针同步
- R364 把 layout_hygiene 从 budget_governor 抽到 scripts/layout_hygiene.py；criteria-index.scope/infra_by 仍指 budget_governor → R3b「委托落空」。已更新 scope `scripts/layout_hygiene.py#layout_hygiene`、infra_by 新模块；不是新增豁免。

