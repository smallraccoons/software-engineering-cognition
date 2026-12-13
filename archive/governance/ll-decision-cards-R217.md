# LL 候选 5 组决策卡（机器建议，人拍板）

> 40 条候选链接实测归并为 5 个决策组。每组选 1 个判据即批量落位该组全部条目——边际人力趋零（5 个决定，不是 40 次抄写）。推荐仅是 desc 与格的语义匹配，**均在候选集内**，人可推翻。

| # | 族×格 | 条数 | 候选判据数 | 机器推荐 | 推荐依据（desc 锚） |
|---|---|---|---|---|---|
| 1 | 判据形态×CRITERION-JUDGE | 26 | 6 | `check_mu_nu` | R151 P2 μ/ν 算子：可达性（对象在不可达状态）+ 最大不变集 |
| 2 | 自证×CRITERION-COVER | 6 | 5 | `check_cell_gap_queue` | 格缺裁定队列：缺口必须被产出而非只被测量；假裁定判红 |
| 3 | 口径×FACT-ALIGN | 3 | 2 | `check_mechanism_map` | 跨域机制等价表五要素完整度 + 本域机制是否有格坐标 |
| 4 | 作用域×CRITERION-COVER | 3 | 5 | `check_cell_gap_queue` | 格缺裁定队列：作用域缺口须进候选队列 |
| 5 | 载体×CRITERION-REFER | 2 | 5 | `check_landing_link` | 落位链接锚点是 id 对、双向对账 |

## 拍板后执行（先 dry-run 看批量范围，再正式落位）

```bash
python scripts/landing_link.py --link-group <族> <格> <判据> --dry-run
python scripts/landing_link.py --link-group <族> <格> <判据> --note "R217 人裁定"
```

其中格用连字符，如 `CRITERION-JUDGE`；族为中文族名，如 `判据形态`。例：

```bash
python scripts/landing_link.py --link-group 判据形态 CRITERION-JUDGE check_mu_nu --dry-run
```

## 边界

- **机器不代建链**：40 条候选的 `origin` 全为 `null`，建链是价值判断，机器代建即自证造假。
- 推荐不等于结论：若某组推荐判据与你的意图不符，从该组 `options` 里另选即可（`archive/governance/ll-decision-candidates-R217.json` 有全部候选与 desc）。
- 本决策载体受 RUL-016 约束，默认口径保守＝不自动建链；回退＝删裁定并恢复 `--group` 旧显示。
