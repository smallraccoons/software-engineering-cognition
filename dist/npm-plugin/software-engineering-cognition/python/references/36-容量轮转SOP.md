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

## [已归档] R381 容量治理闭环补齐（轮次报告出口 + 安全垫 + 自动写层轮转）

> [已归档] R381 容量治理闭环补齐（轮次报告出口 + 安全垫 + 自动写层轮转） · 2868 B → archive/cold/36-R381-R381-容量治理闭环补齐.md

## [已归档] R466 references 超硬线手工迁移＋处置链假闭环判据（observe_only≠免处置·活体）

> [已归档] R466 references 超硬线手工迁移＋处置链假闭环判据（observe_only≠免处置·活体） · 2968 B → archive/cold/36-R466-R466-references-超硬.md

