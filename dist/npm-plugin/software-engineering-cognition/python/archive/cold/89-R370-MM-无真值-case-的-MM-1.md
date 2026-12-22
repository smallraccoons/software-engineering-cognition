## 1. MM 无真值 case 的 MM-19/MM-20 → 补真实可召回 case
- `.mechanism-cases.json` 增4条经 xdomain.lookup 实测 top1 的查询：MM-19「级联/记错/后靠」「问题发现探针」；MM-20「治理收束探针」「承重浅吸收」。src 记 R370真值补测。
- `xdomain.recall`：total42、pass41、rate97.6%、**unproven=[]**、fail=[]；既有 known_gap「上下文窗口爆了」保留不删。MM19/20 从「自称可召回未经实测」变有真值案例。

