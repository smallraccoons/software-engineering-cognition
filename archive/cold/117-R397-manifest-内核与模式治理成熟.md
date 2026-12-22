## 2. manifest 内核与模式治理成熟度的关系

- **manifest 内核不是成熟度本身；它是成熟度的“乘数/地基”**：
  - 没有 manifest：每载体各自写脚本/检查 → 推广成本线性增长、漂移、漏检（成熟度上限低）。
  - 有 manifest：载体声明（对象源/owner/复审周期/use信号/退场/备份/gate/守夜人/状态）成为统一契约；**新增载体只填声明**；护栏/适应度/收据自动继承 → 推广广度可扩展且可度量。
- **成熟度 = breadth × depth × conformance × fitness × drift 受控**；manifest 贡献：
  1. **breadth 的分母/分子可计算**（是否有声明+gate）；
  2. **depth 的声明起点**（adoption L1 起算，未登记不能假称）；
  3. **conformance 的统一输入**（PG 行读 manifest 对照 RL/CL/PL）；
  4. **Golden Path 与偏离**（waiver/ADR）；5. **模式版本继承**（升级模式只改 manifest/契约）。
- 但 **manifest≠成熟**：R396 有 manifest breadth 0.67/depth0.63 即“有声明但实例深度不够”；R397 把 mechanism 真正接入登记+review+gate 才升到 breadth0.83/depth0.73。**核心公式：成熟度 = manifest 覆盖率 × 每载体真实执行深度 × 自动护栏/收据 × 跨轮证据；manifest 是必要不充分条件。**
- 当前 manifest 仍未完全驱动对象扫描/事件/版本继承（RL/CL 仍两套实现）；growth 未迁；因此成熟度中段（L3左右），不是“治理完成”。

