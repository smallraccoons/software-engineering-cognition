# M3 候选判据链接提议（R467 · cand46 只读审阅）

> 任务：逐条审阅 archive/.landing-map.json `candidates` 字段（机器建议的 cog↔criterion 链接，待人裁定），每条提议「确认/驳回/存疑＋理由＋置信度」。**本文件只是提议，不写裁定表**；`.landing-map.json` 未被本审阅改动（见文末「过程警示」）。
>
> 审阅日期：2026-12-24 ｜ 审阅者：cand46（子代理，只读）
> 范围口径：`--build --dry-run` 复算得 candidates=46，但 `_save_map` 落盘时剔除「已链接/已否决」14 条（`pruned_stale=14`），文件现存 **32 条**待裁候选；`suggested=[]`（0 条）。本文件审阅该 32 条全集。
> 方法：每条读 harvest-queue 条目正文（cog）＋被建议判据（top_option）及其余 options 在 `.criteria-index.json` 的 desc/scope，关键判据另以源码佐证（cogledger.py / target_audit.py / flywheel.py / abstraction_lattice.py）。
> 判定规则：能指到判据的某个具体子句（desc 或源码）校验/承载 cog 的某个具体机制主张 → 确认；有主题邻近但需假设或仅触及边缘 → 存疑；无任何可指认的消费关系 → 驳回（不硬确认）。

---

## [已归档] 逐条提议

> [已归档] 逐条提议 · 23291 B → archive/cold/doc-R467-逐条提议.md

## [已归档] 汇总

> [已归档] 汇总 · 832 B → archive/cold/doc-R467-汇总.md

## [已归档] 横向发现（供人裁定参考）

> [已归档] 横向发现（供人裁定参考） · 1309 B → archive/cold/doc-R467-横向发现.md

## [已归档] 过程警示（如实回报）

> [已归档] 过程警示（如实回报） · 986 B → archive/cold/doc-R467-过程警示.md

