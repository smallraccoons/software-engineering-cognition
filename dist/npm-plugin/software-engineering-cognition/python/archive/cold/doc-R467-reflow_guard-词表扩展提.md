## 6. reflow_guard 词表扩展提议（仅提议·未实施）

### 6.1 token 形态（TOK_PATTERNS 增一行）

```python
("cgmemo", re.compile(_BEHIND + r"(mem_\d+_[0-9a-f]+)" + _AHEAD)),
```

- 沿用既有 ASCII lookaround 纪律（防 CJK 粘连误判）；置于 TOK_PATTERNS 内即先于 BARE_RE 登记 span，
  杜绝裸模块名逻辑重复计数（当前 mem_ 后随全角（也不会被 bare 拾取，但登记顺序保证鲁棒）。
- store 中另有 `concept_<hex>` 形态节点 id（如 concept_0dae0af742），当前**无任何**台账 reflow_to 引用 →
  v1 不收，留扩展点（同 kind 同解析路径，加一 alternative 即可）。

### 6.2 解析规则（ReflowContext.resolve 增 kind="cgmemo" 分支）

- **store 根解析**：环境变量 `MDCG_ROOT`（或 DSH_MEMORY_CG_ROOT）优先；缺省回退 `~/.dsh/.dsh-memory/data/mdcg`。
  注意：store 在项目根之外（用户 home）——这是 reflow_guard 首个外部绝对路径依赖，须在模块 docstring 明示。
- **主解析**：读 `<root>/_index.json` → `tok in index["nodes"]`（现枚举 270 节点；单次加载＋缓存，勿逐 token 读盘）。
- **后备**：_index.json 不可读 → 逐已知层目录（anchor/contextual/structural/knowledge/self/goals/hippocampus）
  文件存在性检查 `<root>/<layer>/<tok>.md`（只核存在，不解析内容）。
- **fail-closed（硬约束）**：store 不可达（env 未设＋缺省路径不存在／index 损坏且文件后备也失败）→
  所有 cgmemo token resolve=False，并附诊断注记「cg store 不可达——cgmemo 不可核」；仅含此类 token 的条目**维持 weak**。
  绝不 default True。与模块既有纪律同构：「台账读不到→报错退出不伪造」「解析不了的一律诚实标 unknown/弱，不硬凑」。
- **无插件机器降级**：未装 dsh-memory 的机器上 cgmemo 全 False → 行为完全退化为现状（weak），不产生假 reflowed。

### 6.3 语义边界（写进 docstring 的诚实声明）

- 解析＝存在级（节点实存＋active），**不**做内容对应校验——本批 5 节点的内容对应系人工核验（§4）；
  自动化内容匹配（如节点功能名须含台账特征子串）有误报风险，留作后续增量或人工复核面。
- **不升格 verification_state**：unverified 的 cg 节点按存在维计入 reflowed，其验证态仍 unverified——
  与 R466「存在维（reflowed/weak/missing）×效果维（consumed/shelf-ware）」双维分诊一致。

### 6.4 预计效果（基于本次实测推算）

| 读数 | 现状 | 扩词表后 |
|---|---|---|
| weak | 21 | **17**（M-280/M-281/M-283/M-284 转 reflowed） |
| reflowed | 160 | **164** |
| formal_landing 判红清单 | 21 | **17** |
| tokens / resolved / coverage | 260 / 259 / 99.6% | **268 / 267 / 99.6%**（+8 处出现：weak 4 条 +5、M-278/M-279/N-365 各 +1；7 个唯一节点全部实存均可核） |
| 真吸收率 | 0.0% | 不变（复用维 stage 来自 absorption_depth，与本次无关） |

absorption_engagement.position() **无需改动**（直接消费 reflow 状态）；boundary_of 不受影响（仅作用 missing）。

### 6.5 selftest 增案建议（给实施者）

合成 cg store fixture（tempdir＋_index.json＋contextual/<id>.md），四案：
① id 在 index → 该 token 可核、条目 reflowed；② id 不在 index → 不可核、维持 weak；
③ store 缺失 → fail-closed：全 cgmemo False＋注记，不抛异常不硬判；④ mem_ span 不被 bare 逻辑重复计数。
另加对照案：伪造 id（如 mem_000…deadbeef）必须不可核（本诊断 §1 对照的固化）。

