## 8. 证据索引

- 台账：`archive/governance/growth-ledger.md` L6092（M-280）/L6100（M-281）/L6138（M-283）/L6147（M-284）；
  轮次标题 L6090（## R426）/L6098（## R427）/L6136（## R428）/L6145（## R450）。
- 节点文件：`C:\Users\small\.dsh\.dsh-memory\data\mdcg\contextual\` 下 mem_1798040984497_c0ffe5.md（37 行）/
  mem_1798074169754_6cf6ef.md（34 行）/mem_1798073624765_5420cf.md（37 行）/mem_1798075783310_3528d1.md（36 行）/
  mem_1798076930214_951e03.md（42 行）。
- store 摘要：`cg op=status`（无 node_id）→ nodes=270、dangling=0、root=C:\Users\small\.dsh\.dsh-memory\data\mdcg。
- 对照实验：mem_0000000000000_deadbeef → node_not_found。
- 扫描读数：reflow_guard.summarize → total=718 reflowed=160 weak=21 missing=537（legacy 409＋record-exempt 125＋true-debt 3）；
  tokens=260 resolved=259 coverage=99.6%。