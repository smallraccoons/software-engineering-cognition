## 过程警示（如实回报）

- `scripts/landing_link.py` 的 `--build` **不读 `--dry-run`**：`build()` 末尾无条件调 `_save_map`（landing_link.py:296、853-877），`--dry-run` 只被 `link_group` 消费（:778、:927）。本次按任务令跑了 `--build --dry-run`，实际走了写路径；**经核验输出与运行前文件字节一致**（sha256 `140abcb907a40220fdac2023990ea825446bd049f09f00b2282f843489ebde01` 运行前后相同），无数据变更。
- 该文件在本次运行前相对 git HEAD 已处脏态（含 H-0521/H-0674 等既存人工裁定链接）；build 的 links 合并逻辑（landing_link.py:272-281）保住了这些链接，未丢失。
- 建议修复：让 `build` 尊重 `--dry-run`（否则「只读审阅」类任务跑该命令必有写副作用）。
- 本审阅只写了本提议文件（references/m3-candidates-proposal-R467.md），未写 `.landing-map.json`、未跑任何 `--link`/`--reject`/不带 `--dry-run` 的 `--build`。
