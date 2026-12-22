## 容量轮转 SOP（七要素流程化，R40）

> 权威：`rotate_archive.py`（执行器）+ `cognition_gate.py`（判据）+ `archive_lookup.py`（冷层可解析）。本节只固化**顺序与裁定边界**，不复制脚本实现。

**触发（机器只报）**：`cognition_gate` 四维中 `H_ref_pct < 20%` 或 `T_ref > 200000` 即给 WARN；`ΔT>0` 为净增长证据。不硬阻断——迁不迁属 R2。

**六步顺序（缺一不可）**：
1. **取即时数**：`cognition_gate.py --json` 读 `budget`（T/H/A/P/ΔT）；`archive_lookup.py --check` 读 P。并发会话持续 append，**不得拿上一轮数字当本轮数**（M-05 复述回权威源）。
2. **生成推荐**：`rotate_archive.py --root <skill> --keep <K>`（dry-run）列出迁出编号/字节/保留锚点；机器只迁不删不判。
3. **副本全量模拟**：`cp -r <skill> <tmp>` → `rotate_archive.py --root <tmp> --keep <K> --apply` → 检查守恒式（迁出字节 == 冷存新增）→ `cognition_gate.py --root <tmp>` EXIT=0 → `archive_lookup.py --root <tmp> --check`。任一步 FAIL 即回步骤 2 改 K，**不得改判据门槛**。副本模拟不得写真实目录（R35 N-34 作用域错位）。
4. **R2 裁定**（人工，唯一可改取向的步）：迁哪些、保留几轮 K、阈值是否变更。机器不得代判，也不得把「推荐已生成」写成「已执行」。
5. **真实执行**：用户裁定后 `rotate_archive.py --root <skill> --keep <K> --apply`；失败按 apply 前快照回滚（不得 `unlink()` 历史冷存）。
6. **复验与登记**：重跑 gate/指针/守恒 → 在 `growth-ledger` 更新 REF-G 进度条（有进有出）→ audit/JR 登记 → 复核 `A_active` 是否来自**真实 apply**（副本证据不得计入 A）。

**当前状态（R40 实测，未执行）**：REF 220,422 B（余 -10.21%）；dry-run 迁出 25 块 / 71,916 B（audit R13/R14 8,382 B + growth R30–R34 10,322 B + JR-001…JR-018 53,212 B），保留最近 5 轮 + gate 锚点。当前基线副本模拟：守恒 71,916 == 71,916 B、gate EXIT=0 / 0 WARN、REF 落 155,534 B（余 22.23%）。并发 session 仍可能 append，执行前须重跑步骤 1–3。

**完成条件**：真实 apply 后 REF ≤160,000 B（余≥20%）、P=1.0、A 活性证据来自真实 apply。当前**未达成，不宣称完成**。

---

## [已归档] 容量自动处置（R156）：三量纲常驻控制器

> [已归档] 容量自动处置（R156）：三量纲常驻控制器 · 4059 B → archive/cold/36-R156-容量自动处置-三量纲常驻控制器.md

---

## R381 容量治理闭环补齐（轮次报告出口 + 安全垫 + 自动写层轮转）

> 背景：R379 references 499,951 B / 硬线 500,000（仅余49B）仍全绿。根因非单一SOP缺失：RUL-005观察面关掉预警与自动轮转、轮转器对无R标题报告失明、轮转后派生未刷新且冷存随包清单手写→执行必回滚。R380–R381修：

1. **轮次报告出口**：文件名 `NN-R###…md` 即轮次记录；早于「当前轮 - keep_recent + 1」的旧报告整篇（含 `## 1.` 等无R号节）迁出至 `archive/cold/`，当前轮与前一轮保留暖层；纯理论文档（文件名/标题均无轮次）仍为永不迁出的硬锚点。轮转执行器 `plan_doc(..., current_round)` 从 `state.json.round` 取窗口。
2. **跨文档重复归因**：RA 的 fake 判据只比较「同一文档号 暖层↔冷存」；不同文档号引用的同段文本记 `cross_dup_*` 并 WARN，建议合并去重，不冒充本轮压缩失败（R381 实测 77↔78 的 R360 节 798 B 已去重为冷存指针）。<!-- @quote R381 -->
3. **硬线前安全垫**：`REF_HARD_BUFFER_BYTES=25000`（硬线5%，TB-041）余量低于此即 WARN，**独立于 RUL-005**（RUL-005 只把 200k 软线降观测，不取消硬线前预警）。
4. **observe_only ≠ 免处置**：`budget_governor` 对 references 即使 level=OBSERVE，`observed_level` 越线时仍尝试写层自动轮转；无可迁块不产 blocked 噪声；`COGNITION_ROTATE_ACTIVE` 防递归。每轮 `execute-all → budget_refresh` 即感知/处置闭环。
5. **轮转执行闭环**：`paths.ENGINE_ARCHIVE_ASSETS` 从暖层冷存指针派生（新 cold 随包）；rotate 迁移后跑 `active_cognition_loop --execute-all` + `dsh_skill_adapter.py` 再后置门禁；回滚恢复 references/cold/index 后重新对齐派生。
6. **R381 实跑**：迁出20份旧报告共130,151 B（守恒=130,151 B）；cold 28→117；references 498,174→**384,389 B**（距硬线余115,611 B > 25,000安全垫）；gate EXIT=0、REF硬线预警熄灭、PKA冷存113/113可解析。**旧R40“≤160k完成条件”是历史软线口径；现行操作线=硬线500k + 安全垫25k；RUL-005软线200k仍仅观测。**

**R382补（自动闭环实跑）**：`execute-all` 中 `budget_refresh` 置末；执行前 `pre_budget_refresh` 先走正规 P5 post + DS adapter，使 rotate 的 pre-gate 在中间态也能通过；嵌套 execute-all 的新收据由 `reload_receipts` 重载，避免外层旧内存覆盖；外层 `post_execute` 末尾刷新 DS。实测在 observe_only 下由 execute-all 自动迁出报告99/100共 5957 B（cold117→122，refs389779→384699），budget-ledger 记 `migrate rc=0`；修后 execute-all validation 0/0，gate 0 err 0 warn。`reduce_audit`/`rotate_archive` 各自 `--selftest` 并接入/可单跑，防判据为绿改软。<!-- @quote R382 -->
