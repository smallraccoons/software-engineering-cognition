# 82 · R363 P3 archive 净增：执行收据热/冷分层（产生层非实例修复）

## 1. 第一性根因
- 实测 archive 根总约9.26MB；最大单文件 `.execution-receipts.json` 1.108MB（2330条收据，每条含 id/action/cmd/rc/stdout_sha/stderr_tail/before/after/src_hash/at）。
- 产生层缺陷：`active_cognition_loop.execute` 每次动作 `receipts["receipts"].append(...)` 后把**全部历史收据** `json.dumps(indent=1)` 重写一遍 → 热文件随轮数无界增长，且每轮 N 个动作重写 N 次全量（越往后越重）。GOvernor 只报净增不修产生层，故「archive 净增」WARN长期存在。
- 这不是某条收据太大（单条平均~490B 合理，stderr_tail有上限），是**append-only 证据没有冷热分层**。

## 2. 修复（scripts/receipt_rollover.py + active loop 集成）
- 新增 `scripts/receipt_rollover.py`（仅标准库 gzip/json）：
  - `rollover_file(hot_path,cold_dir,keep_last=500)`：读 `.execution-receipts.json`；若 receipts>keep_last，取最旧 n 条按稳定 JSONL 逐条序列化、gzip(mtime=0) 写 `archive/cold/execution-receipts/receipts-<UTC>-<sha16>.jsonl.gz`（独立文件不append旧gzip member，不覆盖同名，不删收据内容）；热文件只留最近 keep_last 条。
  - 热 JSON 加 `total_receipts` 与 `cold:{dir,files,rotated,keep_last,total_receipts,policy}` 指针；原子替换（同目录临时文件 fsync 后 os.replace），中途崩不吞热文件。
  - `--dry` 预演、`--selftest` 5条：热只保最近N且原文相同、total/cold.rotated、gzip完整还原被迁出条目、压缩后更小、未超阈值幂等不重复写冷档。
- 集成：`active_cognition_loop.execute` 开头调用 `receipt_rollover.rollover(root=None,keep_last=KEEP_LAST)`；异常显式写 stderr 并保留原热收据继续（不静默失败）。热收据仍含最近500≈十几轮全部动作，`_executed` 按最近 receipt 匹配不受影响；`abstraction_lattice` 只用收据数作FEEDBACK说明，冷层保留 total_receipts。
- 冷层目录 `archive/cold/execution-receipts/` 不是备份目录，不进 .rollback 配额；压缩文件参与 archive 体积但远小于热JSON。

## 3. 首轮实跑读数（R363）
- dry：would_rotate=1830, kept=500, total=2330。
- apply：rotated=1830｜kept=500｜total=2330｜raw_bytes=731,269（被迁出条目的JSONL明文）｜cold_bytes=53,164（gzip后，约7.3%）｜hot_bytes=234,725（含cold指针）｜sha16=3416448d1de4801b。
- 冷档 `archive/cold/execution-receipts/receipts-20261219T165351Z-3416448d1de4801b.jsonl.gz` 解压回放1830条：首 `EX-metabolism_refresh-20261218T022229Z`，末 `EX-joint_audit_refresh-20261219T142456Z`；热500条首 `EX-operator_mine_refresh-20261219T142457Z`，末 `EX-meta_domain_refresh-20261219T164640Z`。
- 体积：旧热文件约1,107.9KB → 热234.7KB + 冷53.2KB ≈ 287.9KB；**净减约820KB（≈74%）**。archive 总估由9.26MB降至约8.44MB量级（终验 governor 实测为准）。
- 之后每轮只在 receipts>500 时滚动最旧一批；常驻上限 ≈500条×~0.48KB≈235KB + 冷档压缩历史（增长≈原量的7%）。不是删历史、不是只调WARN阈值。

## 4. 边界与仍未清偿
- 冷档仍随历史增长（压缩后）；P3「净增为正」是否转为不再报警取决于 governor 相邻轮读数，不能靠一次轮转永久清零。下一步可按 TTL/月份合并冷档，但须保持字节守恒与回放自证。
- 本轮只修了最大且明确有「全量重写」缺陷的收据热文件；topology/lattice/dimension-reflow等大派生文件仍是完整重写派生，属下一批可优化对象（是否改为分区/增量需另证）。
- `archive/.rollback/imported-R361` 内备份归位仍由预算GC托管。


## 5. 实测补正：total_receipts 必须随追加 +1，下一轮自动再滚动
- 首轮 apply 后 hot=500,total=2330；完整 loop 追加37条后 hot=537，但 total_receipts 仍2330（停在轮转时点）→ 全量口径失真。原因：轮转函数只在滚动时写 total，append 路径没有递增。
- 修：active_cognition_loop.append 后若存在 cold 指针，则 total_receipts 与 cold.total_receipts 同步 +1（初值=当前hot-1）。KEEP_LAST=500 的滚动在每轮 execute 开头执行，故稳态热条数 ≤500（轮内最多500+单轮动作数≈537），下轮开始即再压回500并把超出部分gzip入新冷档；循环自证。
- active loop 行数经精简仍<1000；完整 loop 后复核 hot/total/cold 三者守恒。
