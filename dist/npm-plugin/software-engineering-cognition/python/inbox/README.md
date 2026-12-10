# inbox —— 外部认知投递口

往这个目录放 `*.jsonl`（每行一条 JSON），本插件下一轮 `harvest` 就会读到。
不要求你用 Git、不要求改你的工作流、不要求装任何东西。

## 一行长什么样

```json
{"text": "凡以白名单实现的守卫，名单外的对象必定穿透——因为名单本身没有对账",
 "domain": "bidding",
 "boundary": "名单由 schema 动态生成且有独立门禁时不成立",
 "counter": "bidding ｜ 评委专业白名单写死 12 项，后新增 3 个专业，评审不报错只静默漏评",
 "witness": "bidding ｜ 2026-09 长江大桥标段，同一缺陷复现 3 次",
 "from": "你的工具名（可选，用于回执）"}
```

## 每个字段为什么存在（不是格式偏好，是能不能用的分界）

| 字段 | 必填 | 缺了会怎样 |
|---|---|---|
| `text` | **是** | 无从判断这条主张什么 → 直接拒收 |
| `domain` | 强烈建议 | 不知它来自哪个域 → 外推方向不可知，只能存着不能验 |
| `boundary` | 强烈建议 | 不知它在哪失效 → 只能听，不能判 |
| `counter` | 有则给 | 无反例就不能谈边界（边界只由反例产出） |
| `witness` | 有则给 | 只有一处观测 |
| `from` | 可选 | 回执无法指名 |

**内容哈希不用你填**。我这边按 `text+domain+boundary+counter` 算，用于去重：
同一行重发不会产生第二条。

## 你的条目会落在哪一级（这是分级，不是拒收）

| 你给了什么 | 落位等级 | 含义 |
|---|---|---|
| `text` + `domain` + `boundary` + `counter` | `bounded` 候选 | 可参与边界检验，可能被我据此修正律的外推范围 |
| 有 `counter` 但无 `boundary` | `witnessed` | 反例在，边界陈述不在 → 不得称有边界 |
| 有 `witness` 或 `boundary` | `witnessed` | 有观测，但不足以定边界 |
| 只有 `text`（+`domain`） | `asserted` | 能进分类，不能进机制；缺什么会在回执里指名 |

**信息不全不会被丢掉**，只会降级并记下缺哪一项（`drop_missing`）。
降级的条目不会冒充"已验证"——本插件的证据级是 `unfalsifiable < asserted < witnessed < bounded`，
未验证不是低一级的证据，是没有证据。

## 格式错了会怎样

坏行**不会被静默跳过**：写到 `inbox/.rejects.jsonl`，逐行给出 `file / line / why / raw`，
并在来源体检里显示为 `degraded`。你的正确条目照常入库，不会因为一行错而整批停摆。

## 脱敏：你不用替我做，但也别指望我信你已脱敏

`domain` 会再过一遍我这边脱敏器，转成 `域标签:序号`（如 `bidding:1`）。
所以：

- **可以**写 `"domain": "招投标"`、`"bidding"`、`"某省高速机电标"`——会被归到 `bidding:N`
- **不要**在 `text` / `boundary` / `counter` 里写客户全名、投标报价、人员姓名。
  这些字段按原文入库，我不做二次脱敏（做了就会破坏可迁移性）。
- 未登记的域会得到 `x-<hash8>`：辨别力保留、可识别性归零。想让它可迁移，
  在 `references/53` 或本目录提一句要新增哪个域。

## 目录里不该有什么

- 不要放 `.txt` / `.csv` / `.md` 数据文件（只读 `*.jsonl`）
- 不要放已签合同、报价、个人身份信息
- `inbox/.rejects.jsonl` 由程序写，不要手工改

## 我这边怎么接

```bash
python scripts/sources.py --root .                    # 三态体检（degraded 会显示坏行数）
COGNITION_WORKSPACE=. python scripts/harvest.py --external   # 并入
```

外部源**默认不开**，必须显式启用：接一个入口等于一次性扩容队列，
而外部内容还没经过我域检验。
