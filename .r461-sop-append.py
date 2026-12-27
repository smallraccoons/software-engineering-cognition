# -*- coding: utf-8 -*-
# R461 SOP 追加·LF·只追加不改前文
import io

P = "references/120-R450-实践认知生长拓扑SOP.md"
with io.open(P, "r", encoding="utf-8", newline="") as f:
    s = f.read()

anchor = "- 改源不改派生：规则入 abstraction_lattice.py·`--write` 重派·勿手补边；多智能体 qwen4 加速（成本 0）·root 收口单写（git/外部发布）。"
assert s.count(anchor) == 1, "anchor not unique: %d" % s.count(anchor)
assert "## 十八、" not in s, "十八 already exists"

section = (
    "\n\n## 十八、R461 structural_penetration 双路源猎皆否·0.667 如实保留（诚实闸门）\n\n"
    "### 18.1 双路源猎（横向＋纵向·皆无 grounded 源）\n"
    "- **横向**：236 PRIME 横向关系集实测仅 ORDER/CONTAIN/EQUIV/FEEDBACK（870 条·无 DEPEND/RECONCILE）；consumes_by/guard_by 皆纵向·同 cell/dimension 皆分类标签非方向性关系。无 grounded 横源·不造边。\n"
    "- **纵向**：H-only 65（LEDGER 54＋ROUND 11·13 横向分量）三通道全否——① ROUND→CRIT ORDER 须判据 derived_by/origin 真实触及该轮（未达顶 15 轮 criteria-index 0 引用）；② ROUND→ROUND ORDER 链仅连连续轮号（缺号轮真无数据）；③ LEDGER/ROUND→MOTHER_RULE 无 declared 归属。无 grounded 纵源。\n\n"
    "### 18.2 达顶机制（path-trace 独立印证）\n"
    "- 达顶轮靠 ROUND→CRIT 判据派生边通顶（R239 被 check_family_cap 派生·24 引用→ORDER→CRIT→CONTAIN→CELL/FAMILY）。未达顶轮（R228-R235 等）断开是**数据真实状态**（有台账登记·无判据派生·轮号缺档）·非派生遗漏。\n\n"
    "### 18.3 本轮读数（真实·格未改动）\n"
    "- structural_penetration **0.667 如实保留**（618/927·无提升·不粉饰）·maturity 0.913。selftest 15 案全 PASS·--check 0 err/0 warn（节点927/边2283·vert0.92/horiz0.737/both0.667）。\n\n"
    "### 18.4 元认知（grounded 源猎诚实闸门）\n"
    "- **抬指标诱惑是真实风险**·grounded 源猎宁报无源不造边·0.667 如实保留是合格交付·直面自我。时间线推断/文件系统事实/分类标签一律≠lineage。\n"
    "- cg mem_1798087805366_ed14c7·台账 M-296·回流 commit 1b424bc 已推送 origin/main。\n"
)

s2 = s.replace(anchor, anchor + section, 1)
with io.open(P, "w", encoding="utf-8", newline="\n") as f:
    f.write(s2)
print("SOP appended §十八 OK; new tail:")
print(s2[-260:])