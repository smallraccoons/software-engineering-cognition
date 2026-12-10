#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""diagnose_fake_green.py — F1 家族诊断决策树（v1.2.324）

用户：「推进认知机制优化」——把认知从"史书"变"工具"。

**问题**：F1 家族 11 个 C 编号（C26/C27/C28/C36/C45/C46/C53/C56/C57/C58/C59/C60）
都是"判据-缺陷不同维"的实例，但它们散落在 11 轮日志里，遇到新假绿时无法快速定位"这是哪一层"。

**方案**：把 11 个编号组织成一棵**可执行的诊断树**：
  给定"判据全绿但缺陷仍在"，逐层问 8 个问题，定位是哪一层断了，输出对应 C 编号 + 修法。

诊断树（按排查顺序，先便宜后昂贵）：
  Q1 判据测的是用户能看见/听见的那个量吗？     否→C36/C28（物理量错）
  Q2 判据查的是最终发送串/最终产物吗？         否→C27（查中间产物）
  Q3 判据的数据模型与缺陷的存在模型同构吗？     否→C45（按镜头类型 vs 按拍序）
  Q4 扩大样本量能解决吗？                     不能→C46（观测深度≠样本量）
  Q5 判据进了真实运行时吗？                   否→C53（静态判据全绿）
  Q6 判据能被真实缺陷证伪吗？                 否→C57（假 selftest）
  Q7 判据查的是真实字段/真实基准吗？           否→C58/C56（模板字段/循环基线）
  Q8 判据/守门人自身验过吗？                  否→C59（元认知自假绿）
  Q9 "做不到"是物理做不到还是分类放错？       后者→C60（假能力边界）

用法：python tools/diagnose_fake_green.py [--case NAME] [--selftest] [--list]
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))

TREE = [
    ("Q1", "判据测的量 = 用户实际看见/听见的量？", "C36/C28",
     "换判据物理量：内容错→ASR；发送串被覆盖→查发送串；画面虚化→查像素"),
    ("Q2", "判据查的是最终发送串/最终产物？", "C27",
     "别查中间 JSON/提示词稿，查真正发给模型/用户的东西"),
    ("Q3", "判据数据模型与缺陷存在模型同构？", "C45",
     "玩家按拍序体验 → 判据按拍序组织，别按镜头类型反查"),
    ("Q4", "是观测深度不够，而非样本量不够？", "C46",
     "全量样本×错误观测层=更彻底假绿；进运行时探针"),
    ("Q5", "判据进了真实运行时？", "C53",
     "静态文件存在≠运行时能加载；用 DevTools/播放钩子实测"),
    ("Q6", "判据能被真实缺陷证伪？", "C57",
     "selftest 必须调用判据核心函数注入正反例，不能只查字符串"),
    ("Q7", "查的是真实字段/独立基准？", "C58/C56",
     "别拿 scaffold 模板字段当真源；基准独立于被测数据（种子f0×定调）"),
    ("Q8", "守门人/认知插件自身验过？", "C59",
     "五环OK验的是否为激活对象？skill 不召唤=不存在"),
    ("Q9", "'做不到'是物理限制还是分类放错？", "C60",
     "GPU段判据实为CPU→移到quick；先证伪能力边界"),
]

# 历史真实案例 → 命中的层（用于验证决策树）
CASES = {
    "四轮虚化": ["Q1", "Q2"],
    "13处静默": ["Q3"],
    "App无声": ["Q5"],
    "假selftest刷分": ["Q6"],
    "standard字段查3次": ["Q7"],
    "五环OK验非激活文件": ["Q8"],
    "99拍假GPU边界": ["Q9"],
    "词表补4次": ["Q7"],
}


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if "--selftest" in argv:
        assert len(TREE) == 9 and all(q[0].startswith("Q") for q in TREE)
        # 验证决策树能覆盖所有历史案例
        all_hits = {h for hits in CASES.values() for h in hits}
        assert all_hits <= {q[0] for q in TREE}, f"未覆盖: {all_hits - {q[0] for q in TREE}}"
        print("selftest: 9层决策树 + 8历史案例全覆盖 断言通过")
        return 0
    if "--list" in argv:
        print("F1 假绿诊断决策树（按排查顺序）")
        for q, desc, c, fix in TREE:
            print(f"  {q} {desc}  → {c}")
        return 0
    if "--case" in argv:
        name = argv[argv.index("--case") + 1]
        hits = CASES.get(name)
        if not hits:
            print(f"未知案例 {name}；可用: {', '.join(CASES)}")
            return 1
        print(f"案例「{name}」命中层: {hits}")
        for q, desc, c, fix in TREE:
            if q in hits:
                print(f"  {q} → {c}: {fix}")
        return 0
    # 交互模式：逐层问（这里用文本输出，供人/agent 按图索骥）
    print("F1 假绿诊断决策树（判据全绿但缺陷仍在时，按序问）")
    print("=" * 74)
    for q, desc, c, fix in TREE:
        print(f"{q} {desc}")
        print(f"   → {c}: {fix}")
    print("=" * 74)
    print("历史案例回放（--case NAME 可单独查看）:")
    for k, v in CASES.items():
        print(f"  {k:<22} → {', '.join(v)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
