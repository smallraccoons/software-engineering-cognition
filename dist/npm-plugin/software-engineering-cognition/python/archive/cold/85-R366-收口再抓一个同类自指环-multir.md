## 4. 收口再抓一个同类自指环：`.multiround-ablation.json` 漏出 SELF_OUTPUTS
- 现象：R366完整loop后 specimens impl_hash 不匹配，diff唯一文件 archive/.multiround-ablation.json（由 multiround_ablation_refresh 每轮重算，且晚于specimens刷新）。
- 根因同 `.flywheel.json`：派生视图未进 verdict.SELF_OUTPUTS → 被算入 impl_hash → 每次重派多轮消融就让回归集作废。R360曾靠重跑specimens绕过，未修根因，本轮复发。
- 修：SELF_OUTPUTS 增 `.multiround-ablation.json`；再跑loop验证 specimens hash一致。原则：凡由ACTION_SPECS outputs产出的archive派生视图必须全部在SELF_OUTPUTS，否则是自指环。
