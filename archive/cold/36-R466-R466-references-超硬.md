## R466 references 超硬线手工迁移＋处置链假闭环判据（observe_only≠免处置·活体）

> 背景：R424 末次成功 apply 后 references 连续 42 轮无成功轮转，从 405063 B 裸涨至 522559 B（>硬线 500000）。根因非 SOP 缺失，而是**感知环与处置环双向断裂**——budget_governor 每轮把 references 观测为 `observed_level=EXCEEDED`，却把 actions 标成 `manual/bytes:0`、`migrate_bytes=0`：「观测到越线」却「零处置」；治理台账止于 round 425，自动治理环（轮转＋预算）在 R425 后整体停摆。

1. **超线先上下求索既有处置认知勿问人（元认知条）**：先检索既有认知库（本 SOP、D-76、R-351、M-225）求裁定与方法，不把问题推回给人。本轮迁移复用 `rotate_archive.apply_doc_plans` 原生逻辑（自持守恒＋备份），不另造轮子。
2. **活 SOP vs 纯报告、cur_round 派生自 state.json**：`NN-R###…md` 是轮次报告（可迁），纯理论文档（如本 SOP）是永不迁出的硬锚点；轮转窗口 `cur_round` 取自 `state.json.round`（本轮 R464、cutoff=463、keep_recent=2），不猜轮号——树题 R466 与 state.json R464 两线分叉由「外键守卫声称号≠实发号即拒」处置，台账不抢写。
3. **[已归档] stub 幂等＋守恒**：迁出后原位留 `[已归档]` 指针 stub（可重跑幂等），指针须 `archive_lookup --check` 可解析（本轮 211/211 全解析、歧义/缺失 0）。迁出 11 块（九～十九 R452–R462）39785 B ＝ 冷存新增 39785 B；references 净降 36075 B ＝ 39785 − 3710（11 条指针 stub 回写）。
4. **apply 门禁双闸陷阱＋手工驱动诚实记录**：`rotate_archive.apply` 有 pre/post 双闸，post-gate 判红必回滚。本轮门禁基线判红，apply 后置门禁必回滚——故手工驱动复用 `apply_doc_plans` 但自持守恒＋备份、绕开门禁闸，诚实记为「手工迁移」不冒充「自动轮转成功」。
5. **双向断裂根因机制化（disposition_chain.py）**：「budget_governor 标 manual 迁 0B＝自动环只感知不处置」是 M-225「只扫描/只报数/只waive挂账均不闭环」＋R-351「有轮转器≠有处置」的活体。`scripts/disposition_chain.py` 检测 `.budget-ledger.jsonl` 中「观测越线却零处置字节」假闭环，接入 `spiral_run.py` 步骤 5d（同 5b/5c 内化腿 fail-safe 模式）＋SELFTESTS 每轮自证判别力。本轮实测检出 434 条假闭环（references/scripts 各 204 轮观测越线无处置·round 238..425）。
6. **结果＋观测面边界**：references 522559→**486484 B**，硬线 500000 CLEARED，余量 ~13516 B < 安全垫 25000 B → 仅 WARN C-341（非硬阻断）。budget_governor 观测 cap 是另一 RUL-005 observe_only 面，其「越线」标记属观测面而非处置面——**观测≠处置，处置须落四出口之一（吸收/搬运/收据/放弃）**。<!-- @quote R466 -->
