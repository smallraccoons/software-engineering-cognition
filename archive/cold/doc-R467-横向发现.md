## 横向发现（供人裁定参考）

1. **候选集生成盲区**：多条 cog 的天然消费者不在其 options 里——check_landing_link（H-0537 主题即该机制）、check_silence_and_fail_open（H-0675 恒真 fail-open）、semantic_alignment.py#check_coordinate_authority（H-0382/H-0422 坐标口径）、check_dimension_reflow/check_self_outputs（H-0766 派生件回流）、check_legacy_coverage（H-0019/H-0639 反向自证）、check_cognition_topology（H-0698 cog 自己点名）。与 H-0521 人工链接注「候选算法未含 infra 判据」同现象，建议评估候选算法是否纳入脚本限定/infra 判据。
2. **作用域族防万能汇**：H-0495/H-0523/H-0549 三条均指向 cogledger.py#check_scope（H-0140 已人工链接于此）。三条理由各自独立成立（分别对应 applies_to 声明、射程自证+负样本、分母自报），但请逐条确认后落位，避免 check_scope 变成「凡射程 cog 都入」的汇。
3. **重复候选**：H-0375≈H-0416 文本几乎相同（M11 分诊），建议去重后裁一次。
4. **词面重叠≠消费**：H-0675（margin=14）、H-0478（20）、H-0537（20）等高 overlap 均经核为词面重叠而非消费关系——印证「判别力=文本区分度，消费=物理量对应」须分开量。

