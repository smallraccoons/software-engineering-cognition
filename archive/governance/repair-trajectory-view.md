# 修复轨迹册（repair-trajectory-view · 派生只读）

> 生成：`scripts/repair_history.py --refresh`（references/126 §三 Stage 3 · 消费面）。
> 纪律：C-379 字节级幂等（无墙钟·显式排序·write_bytes）· M-281 诚实上界缺口 · 源只读。
> 重生成：`python scripts/repair_history.py --refresh`（内容一致则零变更）。

## 总览

- 条目总数：394
- 按类：audit-round=10，ledger-correction=77，ledger-r=288，practice=19
- 按源：audit-log=10，growth-ledger=365，practice-loop=19
- 族归属（主归属）：族①=16，族②=5，族③=12，族④=22，族⑤=16，未归族=323
- 族提及（多归属计数）：族①=16，族②=5，族③=14，族④=26，族⑤=19

## 诚实缺口（上界，不报假零 · M-281）

- 台账 R 类条目轮次未解析上界：0/288
- 轮次覆盖：轮次标题 308 · 有可解析 R 类条目的轮 245（差额＝归档指针轮/未登记轮）
- 台账已归档轮次标题（原文迁日志轮转·不可解析）：35
- 台账 R 类条目号占撞：5 处
- 台账 R 类无落点：250 · 无问题分界（无→标记）：195 · 无复验标记：165
- PIL 不完整任务：0
- audit-log 轮次：122 总 · 10 有显式回流落点 · 112 无（上界）
- repair-events.jsonl（Stage-2）：尚不存在（如实登记缺失）
- 未归族条目：323（五族规则未命中·不硬凑）

## 条目清单

| kind | entry | round | families | landing（截断） |
|---|---|---|---|---|
| ledger-r | R-01 | R5 | 未归族 | — |
| ledger-r | R-02 | R8 | 未归族 | — |
| ledger-r | R-03 | R9 | 未归族 | — |
| ledger-r | R-04 | R10 | 未归族 | — |
| ledger-r | R-40 | R42 | 未归族 | — |
| ledger-r | R-40 | R43 | 未归族 | — |
| ledger-r | R-41 | R44 | 未归族 | — |
| ledger-r | R-42 | R45 | 未归族 | — |
| ledger-r | R-43 | R46 | 未归族 | — |
| ledger-r | R-44 | R48 | 族④ | — |
| ledger-r | R-45 | R49 | 族④ | — |
| ledger-r | R-46 | R61 | 未归族 | — |
| ledger-r | R-47 | R62 | 族① | — |
| ledger-r | R-48 | R63 | 未归族 | — |
| ledger-r | R-49 | R64 | 未归族 | — |
| ledger-r | R-50 | R65 | 未归族 | — |
| ledger-r | R-51 | R69 | 未归族 | — |
| ledger-r | R-67 | R92 | 未归族 | — |
| ledger-r | R-69 | R94 | 未归族 | retitle_p42_r93.py:EXPECTED_FONTS基线(同一样本复验PASS) |
| ledger-r | R-70 | R95 | 族① | demand_parse_contract.py:apply_edges(幂等键)/audit_cycle，同一样本复验… |
| ledger-r | R-71 | R96 | 族① | demand_parse_contract.py:apply_edges(幂等键+同sig补齐)/audit_feedb… |
| ledger-r | R-77 | R137 | 未归族 | — |
| ledger-r | R-78 | R138 | 未归族 | 层由表决定、坐标空间分列、sym 取实现出口 |
| ledger-r | R-79 | R139 | 未归族 | 判据须声明物理量（位置派生 vs 计数器）、正则须处理边界、夹具须落在目标分支、手填布尔一律换成可核指针 |
| ledger-r | R-81 | R142 | 未归族 | 量化清单必须与正文数字一一对应、精确到段落或栏目，不得用概括性来源描述 |
| ledger-r | R-82 | R143 | 未归族 | 向腾讯文档实时接口 add_paragraph 后必须核验段落文本非空且非孤立序号，禁止把脚本调用序号当内容写入 |
| ledger-r | R-84 | R145 | 族④ | — |
| ledger-r | R-85 | R146 | 族④ | — |
| ledger-r | R-86 | R147 | 未归族 | — |
| ledger-r | R-87 | R148 | 未归族 | — |
| ledger-r | R-88 | R149 | 未归族 | — |
| ledger-r | R-89 | R150 | 未归族 | — |
| ledger-r | R-91 | R154 | 未归族 | — |
| ledger-r | R-92 | R155 | 未归族 | — |
| ledger-r | R-93 | R155 | 未归族 | — |
| ledger-r | R-94 | R155 | 未归族 | — |
| ledger-r | R-95 | R161 | 未归族 | — |
| ledger-r | R-96 | R162 | 未归族 | — |
| ledger-r | R-97 | R162 | 未归族 | — |
| ledger-r | R-100 | R164 | 未归族 | — |
| ledger-r | R-101 | R164 | 未归族 | — |
| ledger-r | R-102 | R164 | 未归族 | — |
| ledger-r | R-103 | R164 | 未归族 | — |
| ledger-r | R-104 | R164 | 未归族 | — |
| ledger-r | R-105 | R164 | 未归族 | — |
| ledger-r | R-106 | R165 | 未归族 | — |
| ledger-r | R-107 | R165 | 未归族 | — |
| ledger-r | R-108 | R166 | 未归族 | — |
| ledger-r | R-109 | R166 | 未归族 | — |
| ledger-r | R-110 | R166 | 未归族 | — |
| ledger-r | R-111 | R166 | 未归族 | — |
| ledger-r | R-408 | R167 | 未归族 | scripts/specimens.py |
| ledger-r | R-113 | R169 | 族② | — |
| ledger-r | R-114 | R169 | 未归族 | — |
| ledger-r | R-115 | R170 | 未归族 | — |
| ledger-r | R-116 | R170 | 未归族 | — |
| ledger-r | R-117 | R170 | 未归族 | — |
| ledger-r | R-122 | R172 | 未归族 | 产生层 `ledger_append.check_numbers` 的 auto_claim 分支：取号后比对实发号，不… |
| ledger-r | R-120 | R174 | 未归族 | — |
| ledger-r | R-121 | R174 | 未归族 | — |
| ledger-r | R-123 | R175 | 族① | 产生层 `cogledger` 的 sweep 分支：退役结果按 id 写回 `harvest-queue.json` … |
| ledger-r | R-124 | R175 | 未归族 | 模型层：登记单元=`cid_raw`（区间算一个单元），另设 `_range_size()` 只算覆盖多少编号、**不生… |
| ledger-r | R-125 | R176 | 未归族 | 产生层 `trace()` 返回值改为三元组 `(rows, first_break, undecided)`，CLI … |
| ledger-r | R-126 | R176 | 族④ | `_return_acc()` 解析返回第一元（支持 `("name","err")` / `("empty","")`… |
| ledger-r | R-127 | R177 | 未归族 | 基线增 `baseline_unclassified_total` |
| ledger-r | R-128 | R177 | 族① | 同源且自己有清单时，`prev` 记自己（差集 0 = 幂等证据） |
| ledger-r | R-129 | R177 | 族② | 删除 `root` 参数，引擎资产只从引擎解析（`SKILL` 由 `__file__` 推出） |
| ledger-r | R-130 | R177 | 未归族 | 改为 `delegated` 并写明 `delegated_by=docnum._docs`（扫描集合由 `os.lis… |
| ledger-r | R-131 | R178 | 未归族 | 枚举单源化（见 N-158），并加"形态合法性 = 可解析性"一条（`criterion:` 被剔） |
| ledger-r | R-132 | R178 | 族① | 凡"修写入点"的改动，必须同时给一条存量搬运路径，且搬运源必须是原裁定表（不猜） |
| ledger-r | R-133 | R178 | 未归族 | — |
| ledger-r | R-134 | R178 | 未归族 | H5 降为观测面（打印标注"不判红"），判定归 H6（M-87 推论的直接适用） |
| ledger-r | R-135 | R179 | 未归族 | `_UNSET` 哨兵区分「没传」与「显式无」 |
| ledger-r | R-136 | R179 | 未归族 | — |
| ledger-r | R-137 | R180 | 未归族 | — |
| ledger-r | R-138 | R180 | 族④ | `cls` 成为必填，`derivable` 挂未决即判为伪阻断并在 `--effective` 里点名 |
| ledger-r | R-139 | R180 | 未归族 | 裁定表与文档不得复述阈值，只写回源命令 |
| ledger-r | R-140 | R180 | 未归族 | — |
| ledger-r | R-141 | R181 | 族① | `GATE_TRACE` 的分段埋点已是这类问题的正确仪器——**先测三次分布，再谈"变慢"** |
| ledger-r | R-142 | R181 | 未归族 | — |
| ledger-r | R-143 | R182 | 未归族 | **族名是本体创作，不是缺陷形态** |
| ledger-r | R-144 | R182 | 未归族 | 门禁读数必须与被测状态同期 |
| ledger-r | R-145 | R183 | 未归族 | `negderived` 只数 `neg_example`，而回归集定义与执行状态是另一载体，二者从未对账 |
| ledger-r | R-146 | R184 | 未归族 | 判据物理量为"实现是否存在于全集"，扫描射程却只覆盖单文件——量纲对齐了、射程没对齐 |
| ledger-r | R-147 | R184 | 族④ | 不是路径写错——`bid.py` 在源树真实存在，隔离副本按分发设计只携带本引擎、兄弟插件不在包内 |
| ledger-r | R-148 | R185 | 族④ | RUL-014 的 why 与 D-83 |
| ledger-r | R-149 | R189 | 族④ | — |
| ledger-r | R-149 | R189 | 族④ | — |
| ledger-r | R-150 | R190 | 族⑤ | 新增判据/派生物时，**写入器必须具名且在 AST 可见**，否则角色声明只会把 WARN 升级成红 |
| ledger-r | R-151 | R191 | 未归族 | — |
| ledger-r | R-152 | R192 | 未归族 | — |
| ledger-r | R-153 | R193 | 族③ | — |
| ledger-r | R-154 | R194 | 未归族 | — |
| ledger-r | R-155 | R195 | 未归族 | — |
| ledger-r | R-156 | R196 | 未归族 | — |
| ledger-r | R-157 | R197 | 未归族 | — |
| ledger-r | R-158 | R198 | 未归族 | — |
| ledger-r | R-159 | R199 | 未归族 | — |
| ledger-r | R-160 | R200 | 未归族 | — |
| ledger-r | R-161 | R201 | 未归族 | — |
| ledger-r | R-161 | R202 | 未归族 | — |
| ledger-r | R-163 | R203 | 未归族 | — |
| ledger-r | R-161 | R204 | 未归族 | — |
| ledger-r | R-161 | R205 | 未归族 | — |
| ledger-r | R-166 | R206 | 未归族 | — |
| ledger-r | R-168 | R208 | 未归族 | — |
| ledger-r | R-169 | R209 | 未归族 | — |
| ledger-r | R-170 | R210 | 族① | — |
| ledger-r | R-171 | R211 | 未归族 | — |
| ledger-r | R-173 | R212 | 未归族 | — |
| ledger-r | R-174 | R213 | 未归族 | — |
| ledger-r | R-175 | R213 | 未归族 | — |
| ledger-r | R-177 | R213 | 未归族 | — |
| ledger-r | R-176 | R214 | 未归族 | — |
| ledger-r | R-178 | R216 | 未归族 | — |
| ledger-r | R-179 | R217 | 未归族 | — |
| ledger-r | R-180 | R218 | 未归族 | — |
| ledger-r | R-181 | R219 | 未归族 | — |
| ledger-r | R-182 | R220 | 未归族 | — |
| ledger-r | R-183 | R221 | 未归族 | — |
| ledger-r | R-184 | R222 | 未归族 | — |
| ledger-r | R-185 | R223 | 族①,族③ | — |
| ledger-r | R-186 | R224 | 未归族 | — |
| ledger-r | R-187 | R225 | 未归族 | — |
| ledger-r | R-188 | R227 | 未归族 | — |
| ledger-r | R-189 | R228 | 未归族 | — |
| ledger-r | R-190 | R229 | 未归族 | — |
| ledger-r | R-191 | R230 | 族② | — |
| ledger-r | R-192 | R231 | 未归族 | — |
| ledger-r | R-194 | R231 | 未归族 | — |
| ledger-r | R-196 | R232 | 未归族 | — |
| ledger-r | R-198 | R233 | 未归族 | — |
| ledger-r | R-200 | R234 | 未归族 | — |
| ledger-r | R-202 | R235 | 未归族 | — |
| ledger-r | R-203 | R237 | 族④ | — |
| ledger-r | R-204 | R238 | 未归族 | — |
| ledger-r | R-205 | R239 | 未归族 | — |
| ledger-r | R-207 | R240 | 未归族 | — |
| ledger-r | R-209 | R241 | 未归族 | — |
| ledger-r | R-211 | R242 | 未归族 | — |
| ledger-r | R-213 | R243 | 未归族 | — |
| ledger-r | R-215 | R244 | 族⑤ | — |
| ledger-r | R-217 | R245 | 未归族 | — |
| ledger-r | R-219 | R246 | 未归族 | — |
| ledger-r | R-222 | R248 | 未归族 | — |
| ledger-r | R-223 | R249 | 未归族 | — |
| ledger-r | R-224 | R250 | 族②,族④ | — |
| ledger-r | R-225 | R251 | 族④ | — |
| ledger-r | R-226 | R252 | 未归族 | — |
| ledger-r | R-227 | R253 | 未归族 | — |
| ledger-r | R-228 | R254 | 未归族 | — |
| ledger-r | R-230 | R256 | 未归族 | — |
| ledger-r | R-232 | R258 | 未归族 | — |
| ledger-r | R-234 | R260 | 未归族 | — |
| ledger-r | R-235 | R261 | 未归族 | — |
| ledger-r | R-242 | R266 | 族③ | — |
| ledger-r | R-243 | R267 | 未归族 | — |
| ledger-r | R-244 | R268 | 未归族 | — |
| ledger-r | R-245 | R269 | 未归族 | — |
| ledger-r | R-246 | R270 | 未归族 | — |
| ledger-r | R-247 | R271 | 未归族 | — |
| ledger-r | R-248 | R272 | 未归族 | — |
| ledger-r | R-250 | R273 | 未归族 | — |
| ledger-r | R-251 | R274 | 未归族 | — |
| ledger-r | R-252 | R275 | 未归族 | — |
| ledger-r | R-253 | R276 | 未归族 | — |
| ledger-r | R-254 | R277 | 未归族 | — |
| ledger-r | R-255 | R278 | 未归族 | — |
| ledger-r | R-256 | R281 | 未归族 | — |
| ledger-r | R-257 | R282 | 未归族 | — |
| ledger-r | R-258 | R283 | 未归族 | — |
| ledger-r | R-259 | R284 | 未归族 | — |
| ledger-r | R-260 | R285 | 未归族 | — |
| ledger-r | R-261 | R286 | 未归族 | — |
| ledger-r | R-262 | R287 | 未归族 | — |
| ledger-r | R-263 | R288 | 未归族 | — |
| ledger-r | R-264 | R289 | 未归族 | — |
| ledger-r | R-265 | R290 | 未归族 | — |
| ledger-r | R-266 | R291 | 未归族 | — |
| ledger-r | R-267 | R292 | 未归族 | — |
| ledger-r | R-268 | R293 | 未归族 | — |
| ledger-r | R-269 | R294 | 未归族 | — |
| ledger-r | R-270 | R295 | 未归族 | — |
| ledger-r | R-271 | R296 | 未归族 | — |
| ledger-r | R-272 | R297 | 未归族 | — |
| ledger-r | R-273 | R298 | 未归族 | — |
| ledger-r | R-274 | R299 | 未归族 | — |
| ledger-r | R-275 | R300 | 未归族 | — |
| ledger-r | R-276 | R301 | 未归族 | — |
| ledger-r | R-277 | R302 | 未归族 | — |
| ledger-r | R-278 | R303 | 未归族 | — |
| ledger-r | R-279 | R304 | 未归族 | — |
| ledger-r | R-280 | R305 | 族③ | — |
| ledger-r | R-281 | R306 | 未归族 | — |
| ledger-r | R-282 | R307 | 族④ | — |
| ledger-r | R-283 | R309 | 族④ | skill 起手三动作（身份对账/说做分离/资源流向）前置化，同一样本（89条聊天）按新判据重判后结构一致 |
| ledger-r | R-284 | R310 | 未归族 | — |
| ledger-r | R-285 | R311 | 未归族 | — |
| ledger-r | R-286 | R312 | 未归族 | — |
| ledger-r | R-287 | R313 | 族③ | — |
| ledger-r | R-288 | R314 | 族③ | — |
| ledger-r | R-289 | R314 | 族③ | — |
| ledger-r | R-290 | R314 | 族①,族④ | — |
| ledger-r | R-291 | R315 | 未归族 | — |
| ledger-r | R-292 | R316 | 族③ | — |
| ledger-r | R-293 | R317 | 未归族 | — |
| ledger-r | R-294 | R318 | 未归族 | scripts/active_cognition_loop.py#protocol/validate、cognition… |
| ledger-r | R-295 | R319 | 未归族 | scripts/abstraction_lattice.py、cognition_gate.py、active_cogn… |
| ledger-r | R-296 | R319 | 未归族 | scripts/dimension_reflow.py、abstraction_lattice.py#validate、… |
| ledger-r | R-297 | R320 | 未归族 | scripts/recurrence_sop.py、abstraction_lattice.py#build/resol… |
| ledger-r | R-298 | R322 | 未归族 | — |
| ledger-r | R-299 | R323 | 未归族 | — |
| ledger-r | R-300 | R325 | 族① | — |
| ledger-r | R-301 | R326 | 未归族 | — |
| ledger-r | R-302 | R326 | 未归族 | — |
| ledger-r | R-303 | R330 | 未归族 | — |
| ledger-r | R-304 | R332 | 未归族 | — |
| ledger-r | R-305 | R333 | 未归族 | — |
| ledger-r | R-306 | R334 | 未归族 | — |
| ledger-r | R-307 | R335 | 未归族 | — |
| ledger-r | R-308 | R336 | 未归族 | — |
| ledger-r | R-309 | R342 | 未归族 | — |
| ledger-r | R-310 | R343 | 未归族 | — |
| ledger-r | R-311 | R343 | 未归族 | — |
| ledger-r | R-312 | R343 | 未归族 | — |
| ledger-r | R-313 | R343 | 未归族 | — |
| ledger-r | R-314 | R344 | 族① | — |
| ledger-r | R-315 | R346 | 未归族 | — |
| ledger-r | R-317 | R347 | 未归族 | — |
| ledger-r | R-318 | R348 | 未归族 | — |
| ledger-r | R-319 | R349 | 未归族 | — |
| ledger-r | R-320 | R350 | 未归族 | — |
| ledger-r | R-324 | R353 | 族③ | — |
| ledger-r | R-325 | R354 | 未归族 | — |
| ledger-r | R-326 | R355 | 未归族 | — |
| ledger-r | R-327 | R356 | 未归族 | — |
| ledger-r | R-328 | R357 | 未归族 | — |
| ledger-r | R-329 | R358 | 未归族 | — |
| ledger-r | R-330 | R359 | 未归族 | — |
| ledger-r | R-331 | R360 | 未归族 | — |
| ledger-r | R-332 | R361 | 未归族 | — |
| ledger-r | R-333 | R362 | 未归族 | — |
| ledger-r | R-334 | R363 | 未归族 | — |
| ledger-r | R-335 | R364 | 未归族 | — |
| ledger-r | R-336 | R365 | 未归族 | — |
| ledger-r | R-337 | R366 | 未归族 | — |
| ledger-r | R-338 | R367 | 未归族 | — |
| ledger-r | R-339 | R368 | 未归族 | — |
| ledger-r | R-340 | R369 | 未归族 | — |
| ledger-r | R-341 | R370 | 未归族 | — |
| ledger-r | R-342 | R371 | 未归族 | — |
| ledger-r | R-343 | R372 | 未归族 | — |
| ledger-r | R-344 | R373 | 未归族 | — |
| ledger-r | R-345 | R374 | 未归族 | — |
| ledger-r | R-346 | R375 | 未归族 | — |
| ledger-r | R-347 | R376 | 未归族 | — |
| ledger-r | R-348 | R377 | 未归族 | — |
| ledger-r | R-349 | R378 | 未归族 | — |
| ledger-r | R-350 | R379 | 未归族 | — |
| ledger-r | R-351 | R380 | 族⑤ | — |
| ledger-r | R-352 | R381 | 族⑤ | — |
| ledger-r | R-353 | R382 | 未归族 | — |
| ledger-r | R-354 | R383 | 未归族 | — |
| ledger-r | R-355 | R383 | 族① | — |
| ledger-r | R-356 | R384 | 族①,族⑤ | — |
| ledger-r | R-357 | R385 | 族⑤ | — |
| ledger-r | R-358 | R386 | 未归族 | — |
| ledger-r | R-385 | R387 | 未归族 | — |
| ledger-r | R-386 | R388 | 未归族 | — |
| ledger-r | R-387 | R389 | 未归族 | — |
| ledger-r | R-388 | R390 | 未归族 | — |
| ledger-r | R-389 | R391 | 未归族 | — |
| ledger-r | R-390 | R392 | 未归族 | — |
| ledger-r | R-391 | R393 | 未归族 | — |
| ledger-r | R-392 | R394 | 未归族 | — |
| ledger-r | R-393 | R395 | 未归族 | — |
| ledger-r | R-394 | R396 | 未归族 | — |
| ledger-r | R-395 | R397 | 未归族 | — |
| ledger-r | R-397 | R399 | 未归族 | — |
| ledger-r | R-398 | R400 | 族④ | — |
| ledger-r | R-399 | R401 | 族④ | — |
| ledger-r | R-400 | R402 | 未归族 | — |
| ledger-r | R-402 | R405 | 未归族 | — |
| ledger-r | R-401 | R406 | 未归族 | — |
| ledger-r | R-404 | R407 | 族③ | — |
| ledger-r | R-405 | R408 | 未归族 | — |
| ledger-r | R-406 | R427 | 族③ | 产生层已落盘并双根同步；下一轮候选——把 R46/R160/R306 三条元契约收进新判据接入 SOP，减少跨轮复发。 |
| ledger-r | R-407 | R452 | 族③ | 派生链重建后重开全量门禁收据，不预称全绿。 |
| ledger-correction | M-226 | R322 | 未归族 | D-214 四要素 + R-298 回流 + perf_dimension 元门禁 |
| ledger-correction | N-308 | R322 | 未归族 | criteria-index(check_cognitive_bootstrap/check_perf_dimensio… |
| ledger-correction | C-293 | R326 | 族⑤ | cognition_gate.py#check_say_do_alignment, criteria-index(che… |
| ledger-correction | D-217 | R326 | 未归族 | cognition_gate.py#check_say_do_alignment, scripts/say_do_ali… |
| ledger-correction | M-229 | R326 | 未归族 | references/71, scripts/say_do_alignment.py, criteria-index(c… |
| ledger-correction | M-229 | R326 | 未归族 | references/71, scripts/say_do_alignment.py, criteria-index(c… |
| ledger-correction | N-312 | R326 | 未归族 | cognition_gate.py#check_say_do_alignment, criteria-index(che… |
| ledger-correction | N-312 | R326 | 未归族 | criteria-index(check_say_do_alignment), MM-20, references/71… |
| ledger-correction | R-301 | R326 | 未归族 | cognition_gate.py#check_say_do_alignment, criteria-index(che… |
| ledger-correction | N-314 | R330 | 未归族 | — |
| ledger-correction | R-303 | R330 | 未归族 | cognition_gate.py#check_family_cap, scripts/active_cognition… |
| ledger-correction | M-232 | R332 | 未归族 | — |
| ledger-correction | N-315 | R332 | 未归族 | — |
| ledger-correction | M-234 | R334 | 未归族 | cognition_gate.py#check_joint_audit |
| ledger-correction | N-333 | R353 | 未归族 | cognition_gate.py#check_borrowed |
| ledger-correction | N-333 | R353 | 未归族 | — |
| ledger-correction | M-272 | R384 | 未归族 | 母规则回流新判据登记：根来源与哈希源；执行根集中 spiral_run._exec_root，哈希源字段集中 journ… |
| ledger-correction | N-354 | R384 | 未归族 | 执行根单一入口 scripts/spiral_run.py::_exec_root；哈希稳定字段单一入口 scripts… |
| ledger-correction | M-276 | R407 | 未归族 | scripts/cognition_topology.py#build 节点存在性前置口径 |
| ledger-correction | N-355 | R407 | 未归族 | scripts/cognition_topology.py#8c-bis 权威源轮次节点前置建点 |
| ledger-correction | N-363 | R419 | 未归族 | growth_verification 的 evidence_grade 维度＋grade_distribution 视… |
| ledger-correction | M-278 | R424 | 未归族 | — |
| ledger-correction | C-368 | R467 | 未归族 | archive/governance/growth-verification.json |
| ledger-correction | C-369 | R467 | 未归族 | scripts/cognition_topology.py#_relation_type |
| ledger-correction | C-371 | R467 | 未归族 | — |
| ledger-correction | D-257 | R467 | 未归族 | scripts/ledger_append.py + scripts/cognition_gate.py |
| ledger-correction | D-258 | R467 | 未归族 | scripts/cognition_gate.py#check_carrier_kernel + scripts/cog… |
| ledger-correction | D-259 | R467 | 未归族 | scripts/cognition_topology.py#_relation_type |
| ledger-correction | M-272 | R467 | 未归族 | check_scope_split + check_self_outputs + scripts/spiral_run.… |
| ledger-correction | M-273 | R467 | 未归族 | scripts/carrier_lifecycle.py + archive/governance/carrier-li… |
| ledger-correction | M-274 | R467 | 未归族 | scripts/absorption_depth.py + references/113 |
| ledger-correction | M-275 | R467 | 未归族 | check_carrier_kernel + scripts/carrier_kernel.py + archive/g… |
| ledger-correction | M-285 | R467 | 族③,族④ | references/120 + scripts/skeleton_reconciliation.py + script… |
| ledger-correction | M-287 | R467 | 未归族 | scripts/abstraction_lattice.py#ascent_coverage + references/… |
| ledger-correction | M-298 | R467 | 未归族 | scripts/criteria_sv.py#derived_by + scripts/abstraction_latt… |
| ledger-correction | N-333 | R467 | 未归族 | scripts/cognitive_bootstrap.py + check_cognitive_bootstrap |
| ledger-correction | N-359 | R467 | 未归族 | scripts/acl_actions.py + check_growth_verification |
| ledger-correction | N-360 | R467 | 未归族 | scripts/growth_verification.py + scripts/acl_actions.py |
| ledger-correction | N-362 | R467 | 族④ | scripts/ledger_append.py#ITEM_ROUND |
| ledger-correction | N-364 | R467 | 未归族 | archive/governance/growth-verification.json + check_growth_v… |
| ledger-correction | R-406 | R467 | 未归族 | scripts/cognition_gate.py#check_carrier_kernel + scripts/cog… |
| ledger-correction | R-407 | R467 | 未归族 | scripts/specimens.py + archive/.specimens-state.json |
| ledger-correction | C-351 | R473 | 族⑤ | scripts/reuse_engagement.py, scripts/archive_lookup.py, arch… |
| ledger-correction | M-285 | R474 | 未归族 | — |
| ledger-correction | M-287 | R474 | 未归族 | — |
| ledger-correction | M-298 | R474 | 未归族 | — |
| ledger-correction | M-299 | R474 | 未归族 | — |
| ledger-correction | M-302 | R474 | 未归族 | scripts/active_cognition_loop.py mine 配额选择（MAX_ACTIVE/DECISI… |
| ledger-correction | M-303 | R474 | 未归族 | — |
| ledger-correction | M-304 | R474 | 未归族 | — |
| ledger-correction | M-305 | R474 | 未归族 | — |
| ledger-correction | M-306 | R474 | 未归族 | — |
| ledger-correction | M-307 | R474 | 未归族 | — |
| ledger-correction | N-370 | R474 | 未归族 | — |
| ledger-correction | C-349 | R476 | 族⑤ | scripts/practice_loop.py |
| ledger-correction | C-350 | R476 | 族⑤ | scripts/self_health.py |
| ledger-correction | C-355 | R476 | 族⑤ | scripts/carrier_lifecycle.py |
| ledger-correction | M-280 | R477 | 族⑤ | scripts/carrier_kernel.py, scripts/cognition_gate.py |
| ledger-correction | N-279 | R477 | 族⑤ | scripts/criteria_meta.py |
| ledger-correction | M-281 | R478 | 族⑤ | scripts/round_alignment.py |
| ledger-correction | M-283 | R478 | 族④,族⑤ | scripts/say_do_alignment.py, scripts/skeleton_reconciliation… |
| ledger-correction | M-284 | R478 | 族⑤ | references/120-R450-实践认知生长拓扑SOP.md, scripts/abstraction_latt… |
| ledger-correction | M-201 | R479 | 族⑤ | archive/.dsh-status.json |
| ledger-correction | N-282 | R479 | 族⑤ | archive/.dsh-status.json |
| ledger-correction | D-165 | R480 | 族②,族⑤ | scripts/landing_link.py |
| ledger-correction | C-348 | R481 | 未归族 | scripts/practice_loop.py + references/106 |
| ledger-correction | C-352 | R481 | 未归族 | scripts/ref_lifecycle.py + references/110 |
| ledger-correction | C-353 | R481 | 未归族 | scripts/ref_lifecycle.py + references/111 |
| ledger-correction | C-354 | R481 | 未归族 | scripts/ref_lifecycle.py + scripts/rotate_archive.py |
| ledger-correction | C-356 | R481 | 未归族 | scripts/carrier_lifecycle.py + references/114 |
| ledger-correction | C-357 | R481 | 未归族 | references/115 + M-275 |
| ledger-correction | C-358 | R481 | 未归族 | scripts/pattern_governance.py + archive/governance/carrier-m… |
| ledger-correction | C-360 | R481 | 未归族 | archive/governance/carrier-manifest.json + scripts/pattern_g… |
| ledger-correction | C-361 | R481 | 未归族 | scripts/carrier_lifecycle.py + archive/governance/carrier-ma… |
| ledger-correction | C-362 | R481 | 未归族 | scripts/carrier_lifecycle.py + scripts/ref_lifecycle.py |
| ledger-correction | C-363 | R481 | 未归族 | scripts/flywheel.py + check_flywheel |
| ledger-correction | C-364 | R481 | 未归族 | scripts/journey_review.py + scripts/verdict.py + check_journ… |
| practice | PR-001 | R386 | 未归族 | cognition_ref=C-348 |
| practice | PR-002 | R387 | 未归族 | cognition_ref=C-349; reuse_refs=C-348,PR-001 |
| practice | PR-003 | R388 | 未归族 | cognition_ref=C-350; reuse_refs=C-349,PR-002 |
| practice | PR-004 | R389 | 未归族 | cognition_ref=C-351; reuse_refs=C-350,PR-003 |
| practice | PR-005 | R390 | 未归族 | cognition_ref=C-352; reuse_refs=C-351,PR-004 |
| practice | PR-006 | R391 | 未归族 | cognition_ref=C-353; reuse_refs=C-352,PR-005 |
| practice | PR-007 | R392 | 未归族 | cognition_ref=C-354; reuse_refs=C-353,PR-006 |
| practice | PR-008 | R393 | 未归族 | cognition_ref=C-355; reuse_refs=C-354,PR-007 |
| practice | PR-009 | R394 | 未归族 | cognition_ref=C-356; reuse_refs=C-355,PR-008 |
| practice | PR-010 | R395 | 未归族 | cognition_ref=C-357; reuse_refs=C-356,PR-009 |
| practice | PR-011 | R396 | 未归族 | cognition_ref=C-358; reuse_refs=C-357,PR-010 |
| practice | PR-012 | R397 | 未归族 | cognition_ref=C-359; reuse_refs=C-358,PR-011 |
| practice | PR-013 | R399 | 未归族 | cognition_ref=C-361; reuse_refs=C-360,PR-012 |
| practice | PR-014 | R400 | 族④ | cognition_ref=C-362; reuse_refs=C-361,PR-013 |
| practice | PR-015 | R401 | 族④ | cognition_ref=C-363; reuse_refs=C-362,PR-014 |
| practice | PR-016 | R402 | 族①,族③,族④ | cognition_ref=C-364; reuse_refs=C-363,PR-015 |
| practice | PR-017 | R406 | 未归族 | cognition_ref=C-365; reuse_refs=C-364,PR-016 |
| practice | PR-018 | R410 | 族④ | cognition_ref=M-277 |
| practice | PR-019 | R452 | 族④ | cognition_ref=M-298 |
| audit-round | R1 | R1 | 未归族 | 新建 `software-engineering-cognition/SKILL.md`（元认知七条 / 四步闭环 / … |
| audit-round | R4 | R4 | 未归族 | `SKILL.md` 升层（状态轴/自身 ρ 表/联合审查/矛盾消融/域边界）；新建 `references/contr… |
| audit-round | R40 | R40 | 未归族 | `cognition-infra/{mechanism_core,mechanism_scan,mechanism_ne… |
| audit-round | R40 | R40 | 未归族 | `references/23 §6.6` 否决登记 + `_work/seqcheck-合法率样本20条.json`；`… |
| audit-round | R42 | R42 | 未归族 | `bid-tech-proposal/config/params_contract.json` + `scripts/p… |
| audit-round | R44 | R44 | 未归族 | `alloc_round.py`（--domain + append-only 注册表）、`collision_scan… |
| audit-round | R61 | R61 | 未归族 | `.workbuddy/build_full.py`（合稿剥离+残留 FAIL+锁文件另存）、`.workbuddy/m… |
| audit-round | R62 | R62 | 族① | `.workbuddy/expand700_gen.py`、`.workbuddy/expand700_matrix.p… |
| audit-round | R63 | R63 | 未归族 | `.workbuddy/make_selfdraw_figs.py`(+6图)、`insert_topology_fig… |
| audit-round | R64 | R64 | 未归族 | `.workbuddy/make_selfdraw_figs.py`(+6图累计26)、`insert_chain_fi… |

