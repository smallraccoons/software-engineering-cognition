# AUTO 自动晋级签收台账（R41）

> 裁定依据：用户 2026-11-25「满足规则机制的流程和认知可以在三轮有效实践（效果可被结构化评价）观察后自动晋级，只是需要在实践签收阶段标注」。
> 作用域：`state.json transitions` 中 `candidate→evaluation` 的 AUTO 通道；`evaluation→formal` 仍须 R301 + R2 人工终判（见 `state.json policy.auto_promotion_R41.hard_guard_no_auto_formal`）。
> 脚本职责：`cognition_gate.check_state` 只机查四前置条件（count≥3 / gate_consumer / ≥3 条完整 decision_diff / 签收标注在场），不代判 R301 真伪、不代签 R2（M7/X7）。

## 登记格式（每行一条，append-only）

| 对象 id | 触发轮次 | 晋级目标 | 四条件证据指针 | 签收人 | 签收时间 | 状态 |
|---|---|---|---|---|---|---|
| （见下方登记） | | | | | | |

**四条件证据指针须填**：
1. `count>=3` 的权威源（`state.json#objects[id].count` + `growth-ledger.md#轮次`）
2. `gate_consumer` 非 null 且机制四环可执行（`state.json#objects[id].gate_consumer` + 对应脚本路径）
3. ≥3 条决策差异（`state.json#objects[id].decision_diffs`，每条含 type/evidence/pointer）
4. 结构化可评价（`evidence` 可指到正/负样本判红数、覆盖率或守恒等式）

---

## 登记记录（append-only）

### R41 初始化（2026-11-25）

- **当前登记：0 条**。理由：现有 `state.json` 候选对象中无一同时满足四条件——
  - A4：`count=3/3` 但 `gate_consumer=null`、仅 1 条 decision_diff → 不满足"机制满足 + 三轮有效实践"；按 R41 fail_policy 维持 evaluation（非自动晋级，属 R29 人工裁定遗留）。
  - A5：`2/3`、A8/M-10/N-13/N-17/M-11/N-18/M-12：`1/3` → 未满三轮。
  - M-05/A6/A7：已 formal，不属本通道（且硬护栏禁止 AUTO 穿透 formal）。
- **不造假达标**：不为演示规则而伪造一个"已自动晋级"对象。本台账初始为空是如实状态；首个真实自动晋级发生时再 append。
- **复判触发**：某候选对象的 `decision_diffs` 补齐至 ≥3 条且 `gate_consumer` 落定后，由下一轮实跑据实登记。

**推翻条件**：任一登记行若被证明四条件证据指针不可复跑，撤销该行并按 R 类失败回流登记（不删原文）。
