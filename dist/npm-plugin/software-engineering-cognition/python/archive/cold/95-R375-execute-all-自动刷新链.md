## 4. execute-all 自动刷新链
`cognition_loop_ext.post_execute` 接在 `active_cognition_loop.execute` 收据终态对账之后：`growth_loop.write → attention_telemetry.write(有会话) → executive_brief.write`。execute-all rc0实测后三派生同窗自动刷新，不靠手跑；R376改：写后校验 brief/telemetry，ERROR 即 raise fail-closed。active 主文件保持≤1000行，不抬白名单。

