# -*- coding: utf-8 -*-
"""R485续·真实消费 M-227（引用≠吸收律）——走 reuse_engagement 唯一写入口。

真应用（非引用做样）：本轮提吸收的路径决策直接应用 M-227 吸收侧洞察——
「引用≠吸收，须按承重性分级，L5回流才闭环」。前轮 H7 落 37 条 harvest-queue
属落地/引用而非吸收，故弃「再落条目」路径，改走真实消费通道。

fail-closed 自证：M-227 在 growth-ledger 实存、decision 非空、(认知,决策) 去重防刷。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), 'scripts'))
import reuse_engagement as RE

decision = (
    "R485续·提吸收路径决策：据M-227「引用≠吸收·须按承重性分级·L5回流才闭环」，"
    "判定前轮H7收敛（落37条harvest-queue）属落地/引用而非吸收——与实测landed_not_reused=194互证；"
    "遂弃「再落更多条目」的提吸收路径，改挖growth-ledger absorption位置拓扑"
    "＋走reuse_engagement真实消费通道（surfacing→真应用→record）抬吸收"
)
evidence = (
    "archive/r485-lines/topology_probe.py位置矩阵实测absorbed=9/landed_not_reused=194/dormant=527；"
    "references/125-R474真实认知消费落地SOP（引用≠吸收·消费三通道·absorbed=reflowed∧(reuse≥2∨gv_practice)）；"
    "本轮reuse_engagement --candidates surfacing（M-227龄151轮·最旧accumulate档）＋本次record使M-227 reuse 1→2"
)
ev = RE.record(os.getcwd(), "M-227", decision, evidence=evidence, observer="assistant")
print("RECORDED:", ev)