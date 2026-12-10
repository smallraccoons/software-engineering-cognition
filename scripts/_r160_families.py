#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R160 一次性登记：两个稀薄格各立一族 + 五个已裁定族名落库。

只调 registry.add_family（唯一写入口），不自带任何写文件逻辑——
登记规则若在别处重写一遍，入口就不再是唯一入口。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registry

ROOT = str(Path(__file__).resolve().parents[1])

SPECS = [
    {
        "id": "MM-08", "family": "判据自指体检",
        "cell_declared": ["CRITERION", "JUDGE"],
        "problem": "判据改造别的对象，却从不体检自己：判据量不自报、凭据可事后补、射程由自己的过滤条件推导、判据异常时静默吞成通过。于是判据自身一错，产出的是最危险的假发现——带着门禁签字的错。",
        "aliases": ["判据的判据", "元判据", "判据自检", "自指体检", "判据质量体检"],
        "transfer": {
            "可迁移": "任何『规则/判据/检查器』体系都可自指检查四件事：量是否声明、凭据是否可复算、射程是否来自声明而非实现、异常路径是否出声。",
            "不可迁移": "体检项的具体形态来自本域已复现的缺陷（CJK 正则缺量词、射程排除自身、凭据事后补写），换域须重列清单，不能照搬条目。",
        },
        "members": ["check_judge_quantum", "check_trigger_receipt", "check_scope",
                    "check_family_members", "check_origin",
                    "check_silence_and_fail_open"],
        "solutions": [
            {"where": "本插件 R159", "what": "family 覆盖只按判据算后，才第一次能问『每条判据属哪个族』；此前 54/63 从未被判据侧体检", "mech": "ML"},
            {"where": "本插件 R159", "what": "naming_lint 的 CJK 正则缺 + 号，把 9 条判据全判异质——判据自身缺陷产出假发现", "mech": "NL"},
        ],
    },
    {
        "id": "MM-09", "family": "全集对账",
        "cell_declared": ["LEDGER", "COVER"],
        "problem": "台账/登记声称「已覆盖」，但分母取自台账自己的清单而不是真实全集；差额既不被要求解释，也不被要求为零。覆盖率高只是「清单自己数自己」。",
        "aliases": ["分母对全集", "覆盖对账", "全覆盖核对", "差额须解释", "台账完备性"],
        "transfer": {
            "可迁移": "任何覆盖率声称都可对账三步：分母是否等于全集、差额是否每条有解释、解释是否可机检。",
            "不可迁移": "全集的界定依赖各域对象本体（判据全集 / 轮次全集 / 边全集），不能跨域套用同一张清单。",
        },
        "members": ["check_joint_reviews", "check_audit_log", "check_growth_escalation",
                    "check_growth_ledger", "cogledger.py#check_layers"],
        "solutions": [
            {"where": "本插件 R137", "what": "五类登记齐不齐原按台账自身字段判，改为按轮次全集差分", "mech": "CL"},
        ],
    },
    {
        "id": "MM-10", "family": "消费守卫",
        "cell_declared": ["OBJ", "REFER"],
        "problem": "对象被声明、登记、落位之后，没有任何消费点使用它；声明本身被当成了成果。通道建了、触发点没接，等于没建。",
        "aliases": ["死对象检测", "声明未消费", "消费边在场", "落位消费对账", "未使用登记"],
        "transfer": {
            "可迁移": "任何『声明-消费』结构都能判：声明侧有指针不等于消费侧有读取；须在消费侧找到可执行读取点，且能指出消费后行为有何差异。",
            "不可迁移": "消费点的形态依赖宿主（hook 事件、门禁注册、CLI 调用），跨域只能验『有读取』，不能验『读得对』。",
        },
        "members": ["check_promoted_principles", "check_a4_self_audit",
                    "check_signal_consumption", "index_audit.py#check_landing_consume",
                    "check_landing_link"],
        "solutions": [
            {"where": "本插件 R155", "what": "58 条落位中被判据消费 0 条；仅代码提及 4 条", "mech": "LC"},
            {"where": "R158→R159", "what": "触发边修复：harvest 落位接上可解析门禁，找到 5 条散文锚点", "mech": "LF"},
        ],
    },
    {
        "id": "MM-11", "family": "迁移边闭合",
        "cell_declared": ["OBJ", "JUDGE"],
        "problem": "状态/资格迁移只声明了边，边两端不是可解析实体，也没有 feeder 与检测位；于是迁移可以任意发生，越界迁移无人拦，「晋级」只是一个词。",
        "aliases": ["迁移边可解析", "状态边闭合", "边两端在场", "晋级退役边", "越界迁移"],
        "transfer": {
            "可迁移": "任何状态机/生命周期都能判：边的两端可解析、进入该边有 feeder、边被违反时有检测位。三件缺一即边是装饰。",
            "不可迁移": "状态与边名是各域本体（候选/正式/退役、待核/已验/冻结），不可跨域复用；只能复用三件套的检查形态。",
        },
        "members": ["check_transition_edges", "check_retirement_edges",
                    "check_layer_ops_hard", "evolution_signal.py#check_no_auto_formal"],
        "solutions": [
            {"where": "本插件 R57", "what": "晋级/退役边须有可机检 feeder 与检测位；真伪仍留人工裁定", "mech": "TE/RE"},
            {"where": "本插件 R41", "what": "AUTO→formal 穿透判红，独立实现不复用主判据", "mech": "NAF"},
        ],
    },
    {
        "id": "MM-12", "family": "入口落盘",
        "cell_declared": ["LEDGER", "CONTAIN"],
        "problem": "判定在下游做，入口不落载体；下游必须重新判定一遍，而重判必然分叉。实测同一条目在入口与下游的判定一致率只有 34%——不是执行者粗心，是接口把定位信息压成了计数。",
        "aliases": ["入口载体", "写入处判定", "入口归因", "产生处判定", "落盘前置"],
        "transfer": {
            "可迁移": "任何写入入口都能判：入口处必须落齐下游所需的全部字段（含定位信息），缺一即拒写；否则下游重判是必然，不是失误。",
            "不可迁移": "必填字段集依赖下游要什么，换域须重新推导；不能照搬字段名。",
        },
        "members": ["check_intake_carrier", "ledger_append.py#check_attribution",
                    "check_review_carrier", "check_assert_bind", "check_role_guard",
                    "check_write_points"],
        "solutions": [
            {"where": "本插件 R152", "what": "DECIDED_FIELDS 缺失=判定无载体；判据双源一致率 34%", "mech": "IC"},
            {"where": "本插件 R159", "what": "20 个真相源受管 11/20；角色决定要求（config 有写入器才是缺陷）", "mech": "WO"},
        ],
    },
    {
        "id": "MM-13", "family": "双表征互证",
        "cell_declared": ["CRITERION", "ALIGN"],
        "problem": "同一个量存在两种表征（声明 vs 实现、派生 vs 手填、声称 vs 明细），不一致时没有任何东西去比对。两套表征各自自洽，合起来就是错的。",
        "aliases": ["双源互证", "声明实现对账", "派生与手填互证", "契约实现双源", "声称与明细"],
        "transfer": {
            "可迁移": "任何『一处声明、另一处实现』的结构都可互证：把两侧取成同一物理量，不一致即判红；两侧都自洽不等于两侧一致。",
            "不可迁移": "『同一物理量』的界定依赖域语义（cell 坐标 / 算子集 / 编号明细），跨域须重定对齐关系。",
        },
        "members": ["check_generated_block", "index_audit.py#check_operators",
                    "check_semantic_drift", "cogledger.py#check_cross",
                    "ledger_append.py#check_numbers"],
        "solutions": [
            {"where": "本插件 R159", "what": "7 族 cell 中 6 族手填值与实现判据实际格不符——两侧从未比对", "mech": "ML"},
            {"where": "本插件 R155", "what": "operators 声明 null 而实现已用 6 种关系算子", "mech": "OP"},
        ],
    },
    {
        "id": "MM-14", "family": "守恒对账",
        "cell_declared": ["CRITERION", "CONSERVE"],
        "problem": "增删改之后，入＝出＋存 的守恒式无人核算；差额被当作「迁移」处理掉，于是丢失被记成搬运，减法永远做不成。",
        "aliases": ["守恒式", "入出对账", "知识守恒", "数量守恒", "差额为零"],
        "transfer": {
            "可迁移": "任何增减动作都能核守恒：入、出、存三个量里取两个，第三个必须由等式给出；差额非零时须逐条解释，解释须可机检。",
            "不可迁移": "『同一知识/同一容量』的识别依赖域（机制是否同一条、判据是否同一条），跨域不可照搬相等判定。",
        },
        "members": ["check_skill_exit_conservation", "check_capacity_governance",
                    "check_reduce_audit", "check_specimens",
                    "cogledger.py#check_source_scope"],
        "solutions": [
            {"where": "floating_mirror v1.2.325", "what": "归并后仍按总数报膨胀 → 减法不被识别即放弃减法", "mech": "CAP-SUB(4)"},
            {"where": "本插件 R159", "what": "references 净增却报 −6,275 B：窗口跨轮，守恒式未对齐窗口", "mech": "RA"},
        ],
    },
]


def main():
    ok, fail = [], []
    for s in SPECS:
        try:
            r = registry.add_family(ROOT, s)
            ok.append(r)
        except SystemExit as ex:
            fail.append({"id": s["id"], "family": s["family"], "why": str(ex)})
    print(json.dumps({"ok": ok, "fail": fail}, ensure_ascii=False, indent=1))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
