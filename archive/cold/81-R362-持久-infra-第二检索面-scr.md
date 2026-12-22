## 2. 持久 infra 第二检索面：scripts/infra_index.py

- 第一性：infra 判据不能进机制族，但必须按治理产物可检索；MCP 动态过滤只是入口，没有持久派生视图。
- 新增 `scripts/infra_index.py`：从唯一权威 archive/.criteria-index.json 纯函数派生 index_from(criteria)：
  - `by_artifact`（infra_by→判据）、`by_name`（infra_name→判据）、`by_role.infra`、`count`、`orphans`（非member非infra真欠账）、`invalid`（infra缺infra_by，fail-closed单列）。
  - `write_index()` 唯一 writer 落 archive/.infra-index.json；`check()` 判缺失/陈旧/count自相矛盾/invalid；`--selftest` 5条（分组、count、orphan与invalid分列、member不进infra）。
- 实测写盘：**infra 32 条｜22 个治理产物组｜6 个 infra_name 类别｜orphan 0｜invalid 0**；selftest 5/5 PASS；`--check` errors[] warnings[]。
- 受管登记：registry.set_store(role=derived, fields=[by_artifact,by_role,count,src_hash]) + add_writer(scripts/infra_index.py#write_index)；verdict.SELF_OUTPUTS 加 `.infra-index.json`；cognition_loop_ext EXTRA_ACTIONS 加 `infra_index_refresh`（--write，outputs该文件，support2），随 execute-all 每轮刷新。

