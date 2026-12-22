## 1. cProfile 实测 receipt 正式化（清掉「无 cProfile 实测 receipt」WARN）

此前 R357/R359 的 cProfile 数据只在临时 profile/报告里，`archive/.cognition-gate-profile.json` 不存在 → 门禁 WARN「无 cProfile 实测 receipt」，性能量纲只有源码结构读数。R361 把「一次真实采样」变成受管、可复核、可再生成的派生收据：

- `scripts/perf_dimension.py` 新增 `record_profile(root, profile_path)` 与 CLI `--record-profile PATH`：
  - 用 `pstats.Stats` 只读聚合：`elapsed_s`、`n_function_calls`、Top12 tottime、Top12 cumtime；不复制原始 .prof，不落全调用图/敏感路径全文进上下文。
  - 记 `gate_source_sha = sha256(cognition_gate.py)[:16]`，源码变则旧收据只作历史、不冒充当前性能；写明 cProfile 有采样开销，elapsed_s 只作同工具相对观测，不是生产墙钟。
- 受管登记：`registry.set_store(... role=derived, fields=[receipts,src_hash])` + `registry.add_writer(... scripts/perf_dimension.py#record_profile)`；`verdict.SELF_OUTPUTS` 登记 `.cognition-gate-profile.json`，自产收据不进 source_hash/impl_hash（防自指）。
- 实跑：`python -m cProfile -o .tmp_perf/r361_gate.prof scripts/cognition_gate.py --state . --json` → rc0；`perf_dimension.py --record-profile .tmp_perf/r361_gate.prof` →
  - `tool=cProfile`, `elapsed_s=109.216s`, `n_function_calls=86,464,835`, `gate_source_sha=d33e9527175e73f5`
  - Top tottime：builtin BufferedReader.read ~67.31s（含子进程/文件 IO 采样开销）、regex search 4.695s、ast.iter_child_nodes 2.82s。
  - `perf_dimension --write`：`性能量纲：3 项，err=0 warn=0`；`--check` errors[] warnings[]。
- **边界**：cProfile `elapsed_s=109.2s` 不等于生产冷门禁 92–98s（采样开销/IO 包含不同）；它的价值是正式收据在场 + 可复核热点，不拿来宣称加速比。R359 的同流程墙钟前后 139.6→92.9s 仍是另一量。

