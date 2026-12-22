## 5. 规模红线 budget_governor.py >1000 → 职责拆分
- 实测1012行>1000。R364 把 `layout_hygiene / _git_tracked / _is_backup_shape` 抽到新 `scripts/layout_hygiene.py`（90行），budget_governor 通过 import 复用（调用名不变）；budget_governor 降为933行，`--selftest` LH10/10 PASS、`--layout` scattered=0 tracked_bad=0。是职责拆分非删注释。 @quote R364

