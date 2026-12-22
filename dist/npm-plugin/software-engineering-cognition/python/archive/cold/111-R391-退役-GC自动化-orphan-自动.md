## 2. 退役/GC自动化：orphan 自动退役到可恢复区（非硬删）

- `--auto-apply` 同时对 orphan cold（无暖层指针）执行**自动退役**：移到 `archive/.retired/`（保留原文/备份）、事件 `retire`、记 bytes/backup/reason；**不硬删**；人可恢复/改判。
- 首跑：5 orphan（45-附录、R158–R161）全部退役；cold **161→155**、orphan **5→0**、retired **5**。`archive_lookup --check` 156/156；RL row orphan0。
- 意义：不再让“待 GC 候选”长期挂在警告里等人；自动可逆处置 + 守夜人可恢复，形成可运行的退役 LOOP。
- 自证：`ref_lifecycle --selftest` **10 PASS**（新增 auto_apply orphan→.retired 可恢复）；未登记准入/无note拒/GC只报不删仍保留。

