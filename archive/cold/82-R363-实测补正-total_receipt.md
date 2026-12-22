## 5. 实测补正：total_receipts 必须随追加 +1，下一轮自动再滚动
- 首轮 apply 后 hot=500,total=2330；完整 loop 追加37条后 hot=537，但 total_receipts 仍2330（停在轮转时点）→ 全量口径失真。原因：轮转函数只在滚动时写 total，append 路径没有递增。
- 修：active_cognition_loop.append 后若存在 cold 指针，则 total_receipts 与 cold.total_receipts 同步 +1（初值=当前hot-1）。KEEP_LAST=500 的滚动在每轮 execute 开头执行，故稳态热条数 ≤500（轮内最多500+单轮动作数≈537），下轮开始即再压回500并把超出部分gzip入新冷档；循环自证。
- active loop 行数经精简仍<1000；完整 loop 后复核 hot/total/cold 三者守恒。
