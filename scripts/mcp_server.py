#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 单端口分发（R166）：让插件能力在**任何宿主**上以一份进程暴露。

## 为什么需要它（缺陷，不是功能）

本插件此前只有两种入口：`python scripts/xxx.py --root <状态根>`（人手动跑）
与 skill 的文档说明（LLM 读 SKILL.md 再去跑脚本）。两者都是**在场依赖**：
换一个人、换一个宿主（WorkBuddy / DeepSeek harness / opencode），没人知道该跑哪个
脚本、该传什么参数；也没有任何东西保证"跑了"这件事发生过。

MCP 是标准化的**在场性剥离**手段：能力的可发现性（tools/list）与可调用性
（tools/call）由协议保证，而不是由某个人记得。本文件把插件能力收敛到**一个进程、
一个传输通道**（stdio），不为每个能力起端口——端口数是部署负担，不是能力粒度。

## 设计约束（与插件既有判据一致，不是新规矩）

1. **引擎资产不自造路径**：脚本位置一律 `paths.eng()`，不接受调用方给的"引擎根"。
   （SS 判据在 R164/R165 两次抓过这类写法；本文件从第一天起就不犯。）
2. **状态根是参数**：`root` 由调用方给，默认当前工作目录；缺省不猜 home
   （PORT P2：宿主无关；不写死任何人的目录）。
3. **写操作默认 dry-run**：`harvest_promote` 之类必须显式 `apply=true` 才落盘。
   MCP 的价值是"随手可调"，随手可调 + 默认写盘 = 事故。
4. **失败即错误对象**：未知工具、参数缺失、被调脚本非零退出，一律返回 JSON-RPC
   `error`，不返回"看起来成功的空结果"（fail-closed；空集不得判通过）。
5. **调用有留痕**：每次 tools/call 记一行到 `<root>/.workbuddy/mcp-calls.jsonl`
   （state 作用域，不进引擎载荷）。

## 传输

stdio，NDJSON（一行一条 JSON-RPC 2.0 消息）。这是 MCP 客户端（harness/IDE）
最通用的形态，也是"单端口"在本地场景下的等价物：一个进程、一个管道。

用法：
    python scripts/mcp_server.py --root <状态根>          # 起服务（stdio）
    python scripts/mcp_server.py --root . --list-tools     # 打工具清单（排障用）
    python scripts/mcp_server.py --selftest                # 协议自证
"""
import argparse
import io
import json
import os
import subprocess
import sys
from pathlib import Path

# R161/R164 作用域：引擎资产只在引擎根，不从状态根拼。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths as _P  # noqa: E402
import re as _re  # noqa: E402


def _server_version():
    """版本单一真相源＝SKILL.md frontmatter；读不到才回退 1.1（不虚构版本）。

    R249：此前这里硬编码 1.1，而发布包版本号由 pack._version() 从 SKILL.md
    取，同一份交付物两处报不同版本。工具名可以逐字同源，版本号也必须同源。
    """
    try:
        txt = _P.eng("SKILL.md").read_text(encoding="utf-8")[:800]
        m = _re.search(r"^version:\s*([0-9][0-9.\-]*)", txt, _re.M)
        return m.group(1) if m else "1.1"
    except (OSError, ValueError):
        return "1.1"


PROTOCOL = "2024-11-05"
SERVER_NAME = "software-engineering-cognition"
SERVER_VERSION = _server_version()

# 工具名唯一口径（R194 · 吸收灵枢 ADR）：同一 MCP 服务在所有宿主必须逐字同名。
# 灵枢曾因 toolPrefix 把 cg 注册成 lingshu_cg，造成"同一服务、不同端看到不同名"的
# 初次识别错误（其 docs/mdcg/MCP工具名口径_v1.0.md 为证）。本插件走 B（npm plugin）
# 后跨 WorkBuddy/OpenCode/DSH 三端分发，同类漂移风险放大，故把禁前缀写成**声明**
# + S6 自证，而不是靠人记得。serverName 仅作内部标识，永不参与工具名。
TOOL_NAME_POLICY = {
    "rule": "工具名＝裸名，逐字同源；server_name 不得作为前缀",
    "forbidden_prefixes": ("lingshu_", "mdcg_", "sec_", "sec_", SERVER_NAME + "_"),
    "canonical": ("gate", "executive_brief", "route_task", "harvest_status", "harvest_promote",
                  "criteria_list", "cognition_map", "disposition_list", "rulings_pending",
                  "jr_latest", "practice", "selftest", "consume_candidates"),
}


def _read_json(path):
    """读引擎侧 JSON：文件缺失/损坏一律抛错（fail-closed），不返回空集冒充成功。"""
    if not path.exists():
        raise IOError("引擎资产缺失：%s" % path)
    return json.loads(io.open(str(path), encoding="utf-8").read())


def _gov_file(name, root=None):
    """治理台账路径：优先状态根（项目侧），回退引擎 archive/governance。

    R247：隔离副本/发布包不含治理台账（台账是状态，不随载荷分发）。读态工具
    在两种环境都要能给出结构化结果，不得因文件缺失崩溃——那会把「合法的
    不可读」误判成「工具坏了」。调用方据返回值区分 unavailable 与真内容。
    """
    if root is not None:
        candidate = Path(root) / "archive" / "governance" / name
        if candidate.is_file():
            return candidate
    return _P.eng("archive", "governance", name)


# ---------------------------------------------------------------- 工具表
def _tools():
    """工具清单：**声明即契约**。名字/参数/是否写盘都在这里唯一决定。"""
    return [
        {
            "name": "gate",
            "description": "跑认知插件门禁（cognition_gate），这是唯一的总体裁定入口。"
                           "默认返回计数+前 N 条告警（可用 match 子串过滤），不倾倒全矩阵；"
                           "json=true 才返回完整矩阵。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "root": {"type": "string",
                             "description": "状态根（项目目录）；默认由宿主传入会话工作区，"
                                            "裸 MCP 调用时为进程 cwd"},
                    "json": {"type": "boolean", "description": "返回完整矩阵（默认只返回紧凑摘要：计数+前 limit 条）"},
                    "match": {"type": "string", "description": "仅看错误/告警文本含该子串的条目（大小写不敏感）；配合 limit，避免为查一条而拉全矩阵"},
                    "limit": {"type": "integer", "description": "默认摘要返回的 errors/warns 条数上限（缺省 5，按 match 时缺省 10；最大 50；0=只要计数）"},
                    "refresh": {"type": "boolean", "description": "true 强制重跑完整门禁；默认在认知源哈希未变且收据为 PASS/FAIL 时复用收据（~50ms，不返回 matrix；源一变自动重跑）"},
                },
            },
        },
        {
            "name": "executive_brief",
            "description": "R373 P5 一屏总情简报（只读）：当前主攻/结果/主约束、在押判断与待校准预测、计划vs实际注意力/WIP、维护读数。先读它再决定当下该守/断/探/用/炼；fresh无方向时返回available=false而非崩溃。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string", "description": "状态根（项目目录）；缺省当前工作目录"},
                "full": {"type": "boolean", "description": "缺省false只回一屏投影；true回完整派生JSON"}}},
        },
        {
            "name": "route_task",
            "description": "判域建议模板v1（R379正名；显式信号驱动的可解释规则查表，不自动抽取信号/不是黑箱终裁）：调用者须给出处境signals，返回守/用/断/探/炼、注意力桶、理由与下一步；缺信号默认审慎断。高风险/价值取舍由有权者裁定。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string"},
                "signals": {"type": "object", "description": "信号：integrity_breach/irreversible_risk/spreading_incident/experiment_cheap/outcome_due/repeat_surprise/values_conflict(bool)；cause_clarity(clear/analyzable/complex/chaotic)；stakes(low/medium/high)；reversibility(easy/hard/irreversible)；novelty(familiar/novel)；uncertainty(low/medium/high)；deadline_pressure(low/medium/high)"}}},
        },
        {
            "name": "harvest_status",
            "description": "认知队列现状：总条目、未落位、可定域/不可判。（外源待裁定见 gate SC 检查，非本工具）",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string"}}},
        },
        {
            "name": "harvest_promote",
            "description": "把外源暂存并入主队列。默认 dry-run；apply=true 才落盘，"
                           "且并入前逐条校验证据可解析。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "root": {"type": "string"},
                    "apply": {"type": "boolean", "description": "缺省 false＝只报不写"},
                    "only": {"type": "string", "description": "来源白名单，逗号分隔"},
                },
            },
        },
        {
            "name": "criteria_list",
            "description": "列出已登记判据（名、格位、射程依据、作用域）。默认只回前 40 条+total，"
                           "可按 query/cell 过滤；需要全量时显式传 limit。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string"},
                "query": {"type": "string", "description": "子串过滤：匹配判据名/cell/role/basis/applies_to"},
                "cell": {"type": "string", "description": "格位过滤（如 CRITERION/JUDGE）"},
                "mech_role": {"type": "string", "description": "归属角色过滤：member(机制族) / infra(治理产物第二检索面) / orphan(若有)"},
                "limit": {"type": "integer", "description": "缺省 40；最大 500；0 只回统计"},
                "offset": {"type": "integer", "description": "分页偏移，缺省 0"}}},
        },
        {
            "name": "cognition_map",
            "description": "R436 认知语料多维聚合（只读）：backbone 四层投影（机制族/拓扑/格阵/关系网）、"
                           "skeleton（判据层/格位/角色/growth 五类/承重族）、fruits（采集队列状态/形态/落点/时间三段）、"
                           "network（节点边 kind/components/hub 短句）、time（轮次跨度与落位时间）、"
                           "granularity（文本长度桶）、verification（落地率）。只回计数+top-N+代表短句，<6000 字符；"
                           "派生清单缺失时内存复算并标 recomputed；不可测层如实标 null，不造假。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string", "description": "状态根（项目目录）；缺省当前工作目录"}}},
        },
        {
            "name": "consume_candidates",
            "description": "CONSUME候选surfacing（复用参与机制R467·只读）：复用 reuse_engagement.candidates——accumulate(reuse=1→推≥2比较·距真吸收最近)、generalize(reuse≥2→推≥3转正)、dormant(reuse=0主体)。候选≠消费：真实消费走 reuse_engagement --record 正门；本工具只surfacing不记消费。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string", "description": "状态根（项目目录）；缺省当前工作目录"},
                "limit": {"type": "integer", "description": "每档候选条数上限，缺省 40；最大 200"}}},
        },
        {
            "name": "disposition_list",
            "description": "欠账处置册现状：按 obs/waived/debt/closed 分档统计，"
                           "可按 class 过滤列明细（含 owner/due/evidence）。只读；默认只回前 30 条+总数，全量显式传 limit。",
            "inputSchema": {"type": "object", "properties": {
                "class": {"type": "string", "description": "缺省全档；可选 obs/waived/debt/closed"},
                "overdue_only": {"type": "boolean", "description": "仅列逾期 waived/debt"},
                "limit": {"type": "integer", "description": "明细条数上限，缺省 30；最大 2000；0 只要统计"},
                "offset": {"type": "integer", "description": "分页偏移，缺省 0"},
            }},
        },
        {
            "name": "rulings_pending",
            "description": "显式未决裁定清单（不再用问句把活推回去）：id/对象/理由/裁定期限/默认动作。"
                           "只读，不代裁。",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "jr_latest",
            "description": "最近一条联合审查（JR）的螺旋三问与螺旋/收敛判定原文。"
                           "认知轨迹的正确载体——决策差异，不是思维流水。只读。",
            "inputSchema": {"type": "object", "properties": {
                "n": {"type": "integer", "description": "取最近 n 条，缺省 1"},
                "root": {"type": "string", "description": "状态根（项目目录）；缺省用宿主默认根"}}},
        },
        {
            "name": "practice",
            "description": "R386 真实实践入口与验收闭环（写入口）：action=intake登记真实任务+可验收标准；deliver提交可核证据；decide验收并强制认知回流（cognition_ref 或 no_new_cognition_reason）；list只读。只用于真实用户/外部任务，禁止自测样例入真实台账。",
            "inputSchema": {"type": "object", "required": ["action"], "properties": {
                "action": {"type": "string", "enum": ["intake", "deliver", "decide", "list"]},
                "id": {"type": "string", "description": "practice id，如 PR-001"},
                "title": {"type": "string"}, "context": {"type": "string"},
                "acceptance": {"type": "array", "items": {"type": "string"}, "description": "可验收标准（至少1条）"},
                "source": {"type": "string", "description": "真实来源：user/external_session/peer_project/mcp/cli"},
                "project": {"type": "string", "description": "项目/工作区归属（真实任务；缺省 unassigned）"},
                "requester": {"type": "string"}, "owner": {"type": "string"},
                "due": {"type": "string", "description": "YYYY-MM-DD"},
                "evidence": {"type": "array", "items": {"type": "string"}},
                "summary": {"type": "string"},
                "decision": {"type": "string", "enum": ["accepted", "rejected"]},
                "outcome": {"type": "string"}, "observer": {"type": "string"},
                "cognition_ref": {"type": "string", "description": "N/M/D/C/R-编号（须在growth-ledger已存在）"},
                "no_new_cognition_reason": {"type": "string"},
                "reuse_refs": {"type": "array", "items": {"type": "string"}, "description": "跨任务复用证据：既有N/M/D/C/R编号或已验收PR编号；不存在即拒"},
                "lesson": {"type": "string"}, "round": {"type": "string"},
                "root": {"type": "string"}}},
        },
        {
            "name": "selftest",
            "description": "跑判据自身的反向自证（SC 5 项），返回是否仍抓得住缺陷。",
            "inputSchema": {"type": "object", "properties": {
                "root": {"type": "string"}}},
        },
    ]


# ---------------------------------------------------------------- 执行层
def _run(script, args, root, timeout=900):
    """跑引擎脚本：cwd=root，返回 (rc, stdout, stderr)。"""
    cmd = [sys.executable, str(_P.eng("scripts", script))] + list(args)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=env, timeout=timeout)
        return p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        return -1, "", "超时（%ds）：%s" % (timeout, script)


def _root(args, default):
    r = (args or {}).get("root") or default
    return Path(r).expanduser().resolve()


def _gate_item_text(x):
    if isinstance(x, dict):
        # 归档 verdict 的 k 是带 # 的模板、m 是实值；优先 m，避免把模板重复拼回摘要。
        return str(x.get("m") or x.get("msg") or x.get("k") or "")
    return str(x)


MAX_RESPONSE_BYTES = 16000  # R357：MCP 回包的物理上限（<20KB 大结果阈值），与具体工具无关


def _bound_response(res, limit=MAX_RESPONSE_BYTES):
    """R357 元机制：在传输边界给任意工具结果设回包预算，默认截尾列表并声明截断。

    第一性：大结果不是某个工具的坏习惯，而是「返回形状×数据规模无上界」。
    逐工具改默认值只管当前三个；这里对每次 tools/call 的结果统一称重，超限时
    只裁列表型载荷（entries/criteria/latest/pending...），保留统计字段并写
    budget_truncated/hint。模型因此不会在不知情时被截断，也不会为全量回灌付费。

    R494 非实例修复（回包预算对非列表形状的盲区）：S17 设计假设大结果多为列表形，
    实测 executive_brief 投影 24125 B 的主体是 judgments dict（13108 B）与 text
    字符串（6613 B）——一级列表截尾救不了，守卫只能硬拒（-32000），违反「任何新
    工具不能把上下文灌爆」的无条件承诺。故补两级降级（仍诚实声明）：
    二级＝长字符串字段二分截最长可行前缀（带 …[truncated] 标记）；
    三级＝仍超则按大小弃最大可选顶层键（保留骨架＋dropped_keys 声明）。
    骨架本身超预算才硬拒（fail-closed 不放宽）。判别力见 selftest S22。
    """
    def size(o):
        return len(json.dumps(o, ensure_ascii=False).encode("utf-8"))
    if size(res) <= limit:
        return res
    out = dict(res)
    # 先写入声明再称重/二分：否则声明本身会把结果顶出预算（S17 首跑实测 16078>16000）。
    out["budget_truncated"] = True
    out["hint"] = ("回包超过回包预算 %d B：已按列表截尾→字符串截断→弃可选键三级降级并保留统计；"
                   "用过滤/分页/更小 limit 取全" % limit)
    keys = [k for k, v in out.items() if isinstance(v, list) and v]
    for k in sorted(keys, key=lambda x: -len(out[x])):
        arr = out[k]
        lo, hi = 0, len(arr)
        while lo < hi:  # 最大可行前缀：单调二分，不反复序列化全量
            mid = (lo + hi + 1) // 2
            trial = dict(out)
            trial[k] = arr[:mid]
            trial["budget_truncated"] = True
            if size(trial) <= limit:
                lo = mid
            else:
                hi = mid - 1
        out[k] = arr[:lo]
        out["budget_truncated"] = True
        if "returned" in out and isinstance(out["returned"], int):
            out["returned"] = lo
    # R494 二级：长字符串主体（非列表形状的一级截尾救不了）——二分截最长可行前缀。
    if size(out) > limit:
        for k in sorted((k for k, v in out.items()
                         if isinstance(v, str) and len(v) > 32),
                        key=lambda x: -len(out[x])):
            s = out[k]
            lo, hi = 0, len(s)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                trial = dict(out)
                trial[k] = s[:mid] + "…[truncated]"
                if size(trial) <= limit:
                    lo = mid
                else:
                    hi = mid - 1
            if lo > 0:
                out[k] = s[:lo] + "…[truncated]"
    # R494 三级：仍超预算→按大小弃最大可选顶层键（骨架＋dropped_keys 声明保留）。
    _KEEP = ("budget_truncated", "hint", "available", "error", "tool", "next",
             "returned", "total", "matched")
    dropped = []
    while size(out) > limit:
        cand = [k for k in out if k not in _KEEP and k != "dropped_keys"]
        if not cand:
            break
        kmax = max(cand, key=lambda k: size({k: out[k]}))
        out.pop(kmax)
        dropped.append(kmax)
    if dropped:
        out["dropped_keys"] = dropped
        out["budget_truncated"] = True
    if size(out) > limit:
        return {"error": "响应超过回包预算（%d B），已拒绝回灌；请用过滤/分页参数收窄"
                         % limit, "budget_truncated": True}
    return out


def _gate_cached(root):
    """R357 增量元机制：输入内容哈希未变 → 复用已验证的裁定收据，不再跑同一纯计算。

    缓存键不是时间/调用者，而是 verdict.source_hash（门禁裁定依赖的全部认知源；
    已排除自产收据）+ 收据健康门槛：只有 PASS/0 err、哈希与现行源同源、且告警
    不含派生件 freshness（陈旧/失效/过期/滞后/未复跑/stale）时才命中；因为
    source_hash 依设计不含自产派生物，派生态的前后变化只能从这些告警识别。
    收据缺失/损坏/源已前进/FAIL/含时效告警一律返回 None → 回退完整门禁（fail-closed）。

    R498 收据落点对齐（安装态三层故障的非实例修复·同源性能缺陷）：verdict.write()
    不传 root，收据恒落**引擎根**（paths.eng()；cognition_gate.py「收据是引擎的属性」
    注释）。旧实现从状态根读 → 安装态（引擎在 node_modules、状态在项目）永找不到
    收据 → 缓存永不命中 → 每次 gate 全量跑。修法读写同源：引擎根优先（写者落点），
    状态根回落（单体布局两者同路径；亦兼容显式写状态根的历史收据）。

    R498 双侧缓存键（R210：键须覆盖影响答案的全部输入）：收据 source_hash 只覆盖
    引擎语料，安装态门禁裁定亦依赖状态侧输入——键窄于对象＝缓存吃掉修复（R210
    同母规则）。新 gate 收据带 state_source_hash（verdict.write(state_root=…)），
    此处引擎哈希与状态哈希双校；旧收据缺该字段一律不可缓存（fail-closed，
    完整重跑一次 gate 重写收据即恢复）。
    """
    try:
        import verdict as _v
        rec = _v.read()
        if not rec:
            rec = _v.read(at=str(root))
        if not rec or rec.get("status") not in ("PASS", "FAIL"):
            return None
        try:
            rec_rc = int(rec.get("exit_code"))
        except (TypeError, ValueError):
            return None
        if rec_rc not in (0, 1):
            return None
        # 缓存键（与写者同源）：verdict.write 在引擎根算 source_hash，现行值须同口径。
        cur, _per = _v.source_hash()
        if not cur or rec.get("source_hash") != cur:
            return None
        st_hash = rec.get("state_source_hash")
        if not st_hash:
            return None
        cur_state, _per_s = _v.source_hash(at=str(root))
        if st_hash != cur_state:
            return None
        # R357 实测补正：source_hash 有意排除自产派生件以防自指，但 verdict 的
        # warnings 仍可能描述派生件新鲜度（如 specimens 陈旧）。所以「哈希同源」只
        # 证明判据源未变，不证明派生态未变：仅当收据为 PASS/0 err 且不含陈旧/
        # 失效/过期/滞后类 freshness 告警时才可复用；否则回退完整门禁重取真实读数。
        if rec.get("status") != "PASS" or rec_rc != 0:
            return None
        if rec.get("errs"):
            return None
        # R360：补「源哈希与现行源不等」这类指针陈旧告警（不含字面陈旧/失效），
        # 它同样是派生视图与源不一致，不能把旧指针读数当可缓存健康态。
        marks = ("陈旧", "失效", "过期", "滞后", "未复跑", "stale", "源哈希与现行源不等")
        wtxt = [_gate_item_text(x).lower() for x in (rec.get("warns") or [])]
        if any(m in x for x in wtxt for m in marks):
            return None
        return rec
    except Exception:
        return None


def _gate_project(doc, rc, a):
    """把完整裁定/收据投影成同形状的紧凑摘要（默认不返回 matrix）。"""
    errs = doc.get("errors") if doc.get("errors") is not None else (doc.get("errs") or [])
    warns = doc.get("warnings") if doc.get("warnings") is not None else (doc.get("warns") or [])
    et = [_gate_item_text(x) for x in errs]
    wt = [_gate_item_text(x) for x in warns]
    match = str(a.get("match") or "").strip()
    if match:
        mlow = match.lower()
        et = [x for x in et if mlow in x.lower()]
        wt = [x for x in wt if mlow in x.lower()]
    default_lim = 10 if match else 5
    try:
        lim = int(a["limit"]) if a.get("limit") is not None else default_lim
    except (TypeError, ValueError):
        lim = default_lim
    lim = max(0, min(50, lim))
    ok = bool(doc.get("ok")) if doc.get("ok") is not None else (doc.get("status") == "PASS")
    res = {"exit_code": rc, "ok": ok, "n_err": len(errs), "n_warn": len(warns)}
    if "waived" in doc:
        res["n_waived"] = len(doc.get("waived") or [])
    if "observations" in doc:
        res["n_observations"] = len(doc.get("observations") or [])
    if match:
        res["match"] = match
        res["matched"] = {"errs": len(et), "warns": len(wt)}
    if lim:
        if et:
            res["errors_top"] = [x[:260] for x in et[:lim]]
        if wt:
            res["warns_top"] = [x[:260] for x in wt[:lim]]
    if len(et) > lim or len(wt) > lim:
        res["truncated"] = True
    res["hint"] = ("完整矩阵传 json=true（大）；按关键词过滤传 match=子串 + limit；"
                   "limit=0 只要计数；refresh=true 强制重跑")
    return res


def t_gate(args, default_root):
    root = _root(args, default_root)
    a = args or {}
    # gate 的默认 root 是**引擎根**（cognition_gate 里是脚本位置的上一级），
    # 不是 cwd。安装态（引擎在 node_modules、状态在项目里）必须显式传 --state。
    # R356 编排：只跑一次 --json，服务端投影为「计数+Top-N」；json=true 才回全矩阵。
    # R357 增量：认知源哈希未变且不要求 refresh/json 时复用裁定收据（实测 ~47ms vs ~76s）。
    # R498：收据读写落点已对齐（引擎根）＋双侧哈希键（引擎＋状态），安装态缓存可命中。
    if not a.get("json") and not a.get("refresh"):
        rec = _gate_cached(root)
        if rec is not None:
            res = _gate_project(rec, int(rec.get("exit_code")), a)
            res["cached"] = True
            res["verdict_at"] = rec.get("at")
            res["source_key"] = str(rec.get("source_hash") or "")[:12]
            return res
    cmd = ["--state", str(root), "--json"]
    rc, out, err = _run("cognition_gate.py", cmd, root)
    if rc == -1:
        return {"error": err}
    txt = out.strip()
    try:
        doc = json.loads(txt)
    except ValueError:
        return {"exit_code": rc, "raw": txt[-4000:], "stderr": err[-800:]}
    if a.get("json"):
        return {"exit_code": rc, "matrix": doc}
    res = _gate_project(doc, rc, a)
    res["cached"] = False
    if err:
        res["stderr"] = err[-800:]
    return res


def t_harvest_status(args, default_root):
    root = _root(args, default_root)
    rc, out, err = _run("harvest.py", ["--project", str(root)], root)
    if rc == -1:
        return {"error": err}
    return {"exit_code": rc, "summary": [l.strip() for l in out.splitlines()[:8]]}


def t_harvest_promote(args, default_root):
    root = _root(args, default_root)
    a = args or {}
    cmd = ["--promote", "--project", str(root)]
    if not a.get("apply"):
        cmd.append("--dry-run")
    if a.get("only"):
        cmd += ["--only", str(a["only"])]
    rc, out, err = _run("harvest.py", cmd, root)
    if rc == -1:
        return {"error": err}
    return {"exit_code": rc, "applied": bool(a.get("apply")),
            "summary": [l.strip() for l in out.splitlines()[:8]]}


def t_criteria_list(args, default_root):
    p = _P.eng("archive", ".criteria-index.json")
    d = json.loads(io.open(str(p), encoding="utf-8").read())
    items = []
    for name, c in sorted((d.get("criteria") or {}).items()):
        it = {"name": name, "cell": c.get("cell"),
              "role": (c.get("universe") or {}).get("role"),
              "basis": (c.get("universe") or {}).get("kind"),
              "applies_to": c.get("applies_to"),
              # R358 第二检索面：infra 不入可迁移机制族，但必须可按治理产物检索；
              # mech_role 是归属三态 member/infra，infra_by/name 是 infra 的坐标。
              "mech_role": c.get("mech_role")}
        for k in ("infra_by", "infra_name"):
            if c.get(k):
                it[k] = c.get(k)
        items.append(it)
    a = args or {}
    q = str(a.get("query") or "").strip().lower()
    cell = str(a.get("cell") or "").strip().upper()
    mrole = str(a.get("mech_role") or "").strip().lower()
    def _hit(it):
        if cell and "/".join(it.get("cell") or []).upper() != cell:
            return False
        if mrole and str(it.get("mech_role") or "").lower() != mrole:
            return False
        if not q:
            return True
        blob = " ".join([str(it.get("name") or ""), "/".join(it.get("cell") or []),
                         str(it.get("role") or ""), str(it.get("basis") or ""),
                         str(it.get("applies_to") or ""), str(it.get("mech_role") or ""),
                         str(it.get("infra_by") or ""), str(it.get("infra_name") or "")]).lower()
        return q in blob
    matched = [it for it in items if _hit(it)]
    total = len(matched)
    try:
        limit = int(a.get("limit") if a.get("limit") is not None else 40)
    except (TypeError, ValueError):
        limit = 40
    limit = max(0, min(500, limit))
    try:
        offset = max(0, int(a.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    rows = matched[offset:offset + limit] if limit else []
    out = {"total": len(items), "matched": total, "offset": offset,
           "returned": len(rows), "criteria": rows}
    if total > len(rows):
        out["hint"] = "还有未返回条目：用 query/cell 收敛，或 offset 分页（limit≤500）"
    return out


def _cmap_load(rel, root):
    """R436：读状态根语料 JSON；缺失/损坏回 None（调用方决定回落内存复算或标 null）。

    paths.st() 是状态作用域权威访问器；旧版 paths 无 st/configure 时退回直拼。
    状态语料不走 _P.eng()——引擎根在包内，.cognition-*.json 不在那里（R436 实测）。
    """
    try:
        _P.configure(root=str(root))
        p = _P.st(rel) if hasattr(_P, "st") else _P.state().joinpath(rel)
    except Exception:  # noqa: BLE001
        p = Path(root) / rel
    try:
        if not Path(p).is_file():
            return None
        return json.loads(io.open(str(p), encoding="utf-8").read())
    except (OSError, ValueError):
        return None


def _cmap_eng_load(rel):
    """R436：读引擎资产 JSON（.mechanism-map.json 按 paths.py 清单属引擎）；缺失回 None。"""
    try:
        p = _P.eng(*rel.split("/"))
        if p.is_file():
            return json.loads(io.open(str(p), encoding="utf-8").read())
    except Exception:  # noqa: BLE001
        pass
    return None


def _cmap_count(vals):
    """R436：计数聚合（跳过空值，None 键不入回包）。"""
    d = {}
    for v in vals:
        if v is None or v == "":
            continue
        d[str(v)] = d.get(str(v), 0) + 1
    return d


def _cmap_sorted(d):
    """R436：计数 dict 按键排序（跨运行稳定输出）。"""
    return {k: d[k] for k in sorted(d)}


def _cmap_top(counter, n):
    """R436：按计数取 top-N（同数按名 tie-break），[[键,计数],...]。"""
    return [[k, v] for k, v in sorted(counter.items(), key=lambda x: (-x[1], x[0]))[:n]]


def _cmap_fit(res, limit=5800):
    """R436 回包预算：超限迭代裁最长列表尾部并声明 truncated（统计标量字段不裁）。"""
    def size(o):
        return len(json.dumps(o, ensure_ascii=False))
    if size(res) <= limit:
        res["truncated"] = False
        return res
    res["truncated"] = True
    while size(res) > limit:
        cands = []
        for k, v in res.items():
            if isinstance(v, list) and v:
                cands.append((len(v), (k,)))
            elif isinstance(v, dict):
                for k2, v2 in v.items():
                    if isinstance(v2, list) and v2:
                        cands.append((len(v2), (k, k2)))
        if not cands:
            break
        cands.sort(key=lambda x: -x[0])
        path = cands[0][1]
        obj = res
        for p in path[:-1]:
            obj = obj[p]
        obj[path[-1]].pop()
    return res


def t_cognition_map(args, default_root):
    """R436 认知语料多维聚合（只读，供工程认知面板）。

    数据源＝状态根语料：references/harvest-queue.json（果实）、
    archive/.cognition-topology.json、archive/.cognition-graph.json、
    archive/.abstraction-lattice.json、archive/.criteria-index.json（骨架）；
    机制族取引擎资产 .mechanism-map.json。派生清单缺失时回落
    cognition_topology.build()/cognition_graph.build() 内存复算，回包标 recomputed。
    回包纪律：计数+top-N+代表短句（≤60 字），不透传全文，<6000 字符；
    不可测层/字段如实标 null 并入 missing——存在性不是结构完整性，不造假。
    """
    root = _root(args, default_root)
    recomputed, missing = [], []

    q = _cmap_load("references/harvest-queue.json", root)
    ents = (q or {}).get("entries") or []
    if q is None:
        missing.append("references/harvest-queue.json")
    ci = _cmap_load("archive/.criteria-index.json", root)
    crit = (ci or {}).get("criteria") or {}
    if ci is None:
        missing.append("archive/.criteria-index.json")
    topo = _cmap_load("archive/.cognition-topology.json", root)
    if topo is None:
        try:
            import cognition_topology as _ct
            topo = _ct.build(root=root)
            recomputed.append("topology")
        except Exception:  # noqa: BLE001
            topo = None
            missing.append("archive/.cognition-topology.json")
    graph = _cmap_load("archive/.cognition-graph.json", root)
    if graph is None:
        try:
            import cognition_graph as _cg
            graph = _cg.build()
            recomputed.append("graph")
        except Exception:  # noqa: BLE001
            graph = None
            missing.append("archive/.cognition-graph.json")
    lat = _cmap_load("archive/.abstraction-lattice.json", root)
    if lat is None:
        missing.append("archive/.abstraction-lattice.json")
    mm = _cmap_eng_load("archive/.mechanism-map.json") or \
        _cmap_load("archive/.mechanism-map.json", root)
    if mm is None:
        missing.append("archive/.mechanism-map.json")

    tn = (topo or {}).get("nodes") or []
    te = (topo or {}).get("edges") or []
    gm = (graph or {}).get("metrics") or {}
    kinds = _cmap_count(n.get("kind") for n in tn)
    etypes = _cmap_count(e.get("type") for e in te)

    # backbone 四层投影（R436 增补）：机制族/拓扑/格阵/认知关系网；不可测层＝null
    mm_cells = set()
    mm_by_id = {}
    for e in (mm or {}).get("entries") or []:
        c = e.get("cell")
        if isinstance(c, list) and len(c) == 2:
            mm_cells.add(tuple(str(x) for x in c))
        mid = str(e.get("id") or "")
        if mid:
            mm_by_id[mid] = {"family": str(e.get("family") or ""),
                             "members": len(e.get("members") or [])}
    backbone = {
        "mechanism_map": ({"families": len(mm.get("entries") or []), "slots": len(mm_cells)}
                          if mm is not None else None),
        "topology": ({"nodes": len(tn), "edges": len(te)} if topo is not None else None),
        "lattice": ({"nodes": len(lat.get("nodes") or []), "edges": len(lat.get("edges") or [])}
                    if lat is not None else None),
        "cognition_graph": ({"nodes": gm.get("n_nodes", len((graph or {}).get("nodes") or [])),
                             "edges": gm.get("n_edges", len((graph or {}).get("edges") or []))}
                            if graph is not None else None),
    }

    # skeleton：判据层（实测定义）/格位 top/角色归属/族与方法计数/growth 五类（果实分类学）
    fam_name = {}
    fam_deg = {}
    fam_ids = set()
    for n in tn:
        if n.get("kind") == "family":
            fid = str(n.get("id"))
            fam_ids.add(fid)
            fam_name[fid] = str(n.get("name") or fid)
    for e in te:
        s, d = str(e.get("src")), str(e.get("dst"))
        if s in fam_ids:
            fam_deg[s] = fam_deg.get(s, 0) + 1
        if d in fam_ids and d != s:
            fam_deg[d] = fam_deg.get(d, 0) + 1
    gcls = {}
    for n in tn:
        m = _re.match(r"growth:([NMDCR])", str(n.get("id") or ""))
        if m:
            gcls[m.group(1)] = gcls.get(m.group(1), 0) + 1
    skeleton = {
        "layers": (ci or {}).get("layers") or {},
        "cells_top": _cmap_top(_cmap_count("/".join(str(x) for x in (c.get("cell") or []))
                                           for c in crit.values()), 6),
        "mech_role": _cmap_sorted(_cmap_count(c.get("mech_role") for c in crit.values())),
        "families": kinds.get("family", 0),
        "methods": kinds.get("method", 0),
    }
    if gcls:
        skeleton["growth_classes"] = {k: gcls.get(k, 0) for k in ("N", "M", "D", "C", "R")}
    # R436 承重标记：成员规模（mechanism-map members）与边覆盖（拓扑度）双前四分位才标，
    # 任一指标不可测（机制族源缺失）即不标——判不出承重就只给计数，不造承重。
    if mm_by_id:
        nq = max(1, (len(mm_by_id) + 3) // 4)
        rank_m = sorted(mm_by_id, key=lambda mid: (-mm_by_id[mid]["members"], mid))
        rank_d = sorted(mm_by_id, key=lambda mid: (-fam_deg.get("fam:" + mid, 0), mid))
        bearing = []
        for mid in sorted(set(rank_m[:nq]) & set(rank_d[:nq])):
            fid = "fam:" + mid
            bearing.append([fam_name.get(fid) or mm_by_id[mid]["family"] or mid,
                            mm_by_id[mid]["members"], fam_deg.get(fid, 0)])
        if bearing:
            skeleton["families_bearing"] = bearing

    # 时间轴：轮次跨度（round 节点）与落位时间（harvest 无 intake 时间戳，以 at 为代理）
    rnums = sorted({int(m.group(1)) for m in
                    (_re.match(r"round:R(\d+)$", str(n.get("id") or "")) for n in tn) if m})
    round_span = ("R%d→R%d" % (rnums[0], rnums[-1])) if rnums else None
    today = __import__("datetime").date.today()
    d7 = (today - __import__("datetime").timedelta(days=7)).isoformat()
    d30 = (today - __import__("datetime").timedelta(days=30)).isoformat()
    tb = {"now": 0, "recent": 0, "history": 0}
    with_at = 0
    for e in ents:
        d = str(e.get("at") or "")[:10]
        if not d:
            continue
        with_at += 1
        if d >= d7:
            tb["now"] += 1
        elif d >= d30:
            tb["recent"] += 1
        else:
            tb["history"] += 1
    ats = sorted(str(e.get("at") or "")[:10] for e in ents if e.get("at"))

    # fruits：采集队列状态/形态/落点分布 + 时间三段
    status = _cmap_count(e.get("status") for e in ents)
    landed_n = status.get("landed", 0)
    fruits = {
        "total": len(ents), "landed": landed_n,
        "by_status": _cmap_sorted(status),
        "by_family_top": _cmap_top(_cmap_count(e.get("family") for e in ents), 6),
        "by_form": _cmap_sorted(_cmap_count(e.get("form") for e in ents)),
        "by_locus": _cmap_sorted(_cmap_count(e.get("locus") for e in ents)),
        "time": {"now": tb["now"], "recent": tb["recent"], "history": tb["history"],
                 "with_at": with_at, "round_span": round_span,
                 "proxy": "harvest 无 intake 时间戳，以 at 字段为时间代理"},
    }

    # network：拓扑节点/边 kind top + 关系网中心度（分量/孤立/hub 短句）
    # R490 关联横跳＋指标拆解：hub 携带 deg（关联数＝可拆解指标）＋assoc（邻接条目＝该指标之源），
    #   邻接＝[nbId, edgeType, nbText 短样]，逐条源 graph.edges 可复算——不造假关系（诚实缺数）。
    gmap = {n.get("id"): n for n in (graph or {}).get("nodes") or []}
    gedges = (graph or {}).get("edges") or []
    gdeg = (graph or {}).get("degree") or {}
    _nbr = {}
    for _e in gedges:
        _s, _d, _t = _e.get("src"), _e.get("dst"), _e.get("type")
        for _a, _b in ((_s, _d), (_d, _s)):
            if _a and _b:
                _nbr.setdefault(_a, []).append(
                    [_b, _t, str((gmap.get(_b) or {}).get("text") or "")[:40]])
    key_nodes = []
    for _kid in ((graph or {}).get("key_nodes") or [])[:5]:
        kid = str(_kid)
        _seen, _assoc = set(), []
        for _nb in (_nbr.get(kid) or []):
            if _nb[0] in _seen:
                continue
            _seen.add(_nb[0])
            _assoc.append(_nb)
            if len(_assoc) >= 4:
                break
        key_nodes.append([kid, str((gmap.get(kid) or {}).get("text") or "")[:60],
                          int(gdeg.get(kid) if gdeg.get(kid) is not None else len(_assoc)), _assoc])
    network = {
        "kinds_top": _cmap_top(kinds, 8),
        "edge_types_top": _cmap_top(etypes, 8),
        "components": gm.get("n_components"),
        "isolated": gm.get("n_isolated"),
        "key_nodes": key_nodes,
    }

    # granularity：文本长度桶（实测口径 <50 / 50-120 / 120-200；>200 出现才另报）
    buckets = {"<50": 0, "50-120": 0, "120-200": 0}
    over = 0
    for e in ents:
        n = len(str(e.get("text") or ""))
        if n < 50:
            buckets["<50"] += 1
        elif n < 120:
            buckets["50-120"] += 1
        elif n <= 200:
            buckets["120-200"] += 1
        else:
            over += 1
    if over:
        buckets[">200"] = over

    # verification：落地率 + 落地族集中度
    verification = {
        "landed_rate": round(landed_n / len(ents), 3) if ents else None,
        "landed_by_family_top": _cmap_top(
            _cmap_count(e.get("family") for e in ents if e.get("status") == "landed"), 5),
    }

    # R437 果实实感：真实样本——提炼（harvest 落地果实）＋生长（生长台账近条）。
    # 纪律：截断短句（果实≤80/生长≤90 字），不透传全文；源缺失即空列表，不造假。
    samples = {"fruits": [], "growth": []}
    try:
        landed_ents = sorted((e for e in ents if e.get("status") == "landed"),
                             key=lambda e: str(e.get("at") or ""), reverse=True)
        for e in landed_ents[:8]:
            txt = str(e.get("text") or "").replace("**", "").replace("\n", " ").strip()
            samples["fruits"].append({"id": str(e.get("id") or ""), "text": txt[:80],
                                      "family": str(e.get("family") or ""),
                                      "form": str(e.get("form") or "")})
    except Exception:  # noqa: BLE001
        pass
    try:
        lp = Path(str(root)) / "archive" / "governance" / "growth-ledger.md"
        if lp.exists():
            gpat = _re.compile(r"^\*\*([NMDCR])-(\d+)（R(\d+)([^）]*)）\*\*\s*(.*)")
            grecs = []
            with io.open(str(lp), "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    gmatch = gpat.match(line)
                    if gmatch:
                        sub = (gmatch.group(4) or "").lstrip("·• ").strip()
                        body = (gmatch.group(5) or "").strip()
                        head = ((sub + "：") if sub else "") + body
                        grecs.append({"cls": gmatch.group(1), "round": "R" + gmatch.group(3),
                                      "text": head.replace("**", "").strip()[:90]})
            samples["growth"] = grecs[-6:]
    except Exception:  # noqa: BLE001
        pass

    # R438 提炼深度·观察层次：恒久抽象阶梯（具体实例→最根本原则）＋格阵观察层次＋机制族粒度。
    # 纪律：阶段/层次名恒久（常量键），数字为活占位；源缺失＝null/空列表，不造假。
    lad_cnt = _cmap_count(n.get("level") for n in (lat or {}).get("nodes") or [])
    lattice_levels = ({k: lad_cnt.get(k, 0)
                       for k in ("INSTANCE", "MECHANISM", "FAMILY", "MOTHER_RULE")}
                      if lat is not None else None)
    cog_n = gm.get("n_nodes", len((graph or {}).get("nodes") or [])) if graph is not None else None
    mm_entries = (mm or {}).get("entries") or []
    abstraction = {
        "ladder": [
            {"stage": "fruit", "count": len(ents), "landed": landed_n},
            {"stage": "cognition", "count": cog_n},
            {"stage": "criterion", "count": len(crit)},
            {"stage": "family", "count": (len(mm_entries) if mm is not None else None)},
            {"stage": "mother_rule",
             "count": (lattice_levels.get("MOTHER_RULE") if lattice_levels else None)},
        ],
        "lattice_levels": lattice_levels,
        "families": [str(e.get("family") or "") for e in mm_entries if e.get("family")],
    }

    res = {
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "sources": {"harvest": len(ents),
                    "topology": ({"nodes": len(tn), "edges": len(te)}
                                 if topo is not None else None),
                    "graph": ({"nodes": gm.get("n_nodes", len((graph or {}).get("nodes") or [])),
                               "edges": gm.get("n_edges", len((graph or {}).get("edges") or []))}
                              if graph is not None else None),
                    "criteria": len(crit)},
        "backbone": backbone,
        "skeleton": skeleton,
        "fruits": fruits,
        "network": network,
        "time": {"round_span": round_span, "rounds": len(rnums),
                 "landed_at": ({"min": ats[0], "max": ats[-1], "with_at": len(ats)}
                               if ats else None),
                 "recent_rounds": ["R%d" % x for x in rnums[-3:]]},
        "granularity": {"text_len_buckets": buckets},
        "samples": samples,
        "abstraction": abstraction,
        "verification": verification,
        "recomputed": bool(recomputed),
    }
    if recomputed:
        res["recomputed_sources"] = recomputed
    if missing:
        res["missing"] = missing
    return _cmap_fit(res)


def t_disposition_list(args, default_root):
    """欠账处置册读态。逾期口径＝due < today（ISO 字符串可比，与 gate 同口径）。"""
    d = _read_json(_P.eng("archive", ".warn-disposition.json"))
    ents = d.get("entries") or []
    a = args or {}
    cls = str(a.get("class") or "").strip()
    today = __import__("datetime").date.today().isoformat()
    dist = {}
    for e in ents:
        c = e.get("class")
        dist[c] = dist.get(c, 0) + 1

    def overdue(e):
        due = str(e.get("due") or "")
        return e.get("class") in ("waived", "debt") and bool(due) and due < today

    rows = []
    for e in ents:
        if cls and e.get("class") != cls:
            continue
        if a.get("overdue_only") and not overdue(e):
            continue
        rows.append({k: e.get(k) for k in
                     ("id", "class", "match", "owner", "due", "evidence", "why")
                     if e.get(k) is not None})
    total_rows = len(rows)
    try:
        limit = int(a.get("limit") if a.get("limit") is not None else 30)
    except (TypeError, ValueError):
        limit = 30
    limit = max(0, min(2000, limit))
    try:
        offset = max(0, int(a.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    page = rows[offset:offset + limit] if limit else []
    out = {"total": len(ents), "by_class": dist, "today": today,
           "overdue": sum(1 for e in ents if overdue(e)),
           "matched": total_rows, "offset": offset,
           "returned": len(page), "entries": page}
    if total_rows > len(page):
        out["hint"] = "还有未返回条目：用 class/overdue_only 过滤，或 offset 分页（limit≤2000）"
    return out


def t_rulings_pending(args, default_root):
    """未决裁定读态：直接复用 rulings.pending()——不另写一份解析逻辑（单一真相源）。"""
    sys.path.insert(0, str(_P.eng("scripts")))
    import rulings as _R
    rows = _R.pending()
    return {"total": len(rows), "pending": rows,
            "note": "显式未决清单；裁定属取向决策，本工具只读不代裁"}


def t_consume_candidates(args, default_root):
    """CONSUME候选surfacing（推复用段·R467复用参与机制）：复用 reuse_engagement.candidates——
    accumulate(reuse=1→推≥2比较·距真吸收最近)／generalize(reuse≥2→推≥3转正)／dormant(reuse=0主体)。
    候选≠消费：本工具只surfacing不记消费；真实消费走 reuse_engagement --record 正门（genuine-only）。"""
    root = _root(args, default_root)
    a = args or {}
    try:
        limit = max(1, min(200, int(a.get("limit") or 40)))
    except (TypeError, ValueError):
        limit = 40
    try:
        sys.path.insert(0, str(_P.eng("scripts")))
        import reuse_engagement as _RE
        c = _RE.candidates(root, limit)
        return dict(c, tool="consume_candidates",
                    note="CONSUME候选（复用参与机制R467）：accumulate=距真吸收最近(推≥2比较)·generalize=可转正(推≥3)·dormant=未复用主体；候选≠消费，真实消费走 --record 正门")
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": str(e)[:300],
                "note": "候选计算失败（吸收扫描不可用）；如实报不可用，不假装有候选"}


def _jr_blocks(text):
    """按 '## JR-<n>' / '## R<n> / JR-<m>' 切块（与 gate latest_titles 同正则口径）。"""
    import re
    pat = re.compile(r"^##\s+(?:JR-\d+|R\d+\s*/\s*JR-\d+)", re.M)
    marks = list(pat.finditer(text or ""))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append({"title": m.group(0).strip(" #"), "body": text[m.end():end].strip()})
    return out


def t_jr_latest(args, default_root):
    """联合审查读态：螺旋三问 + 螺旋/收敛判定原文（认知＝决策差异，非思维流水）。

    治理台账不随载荷分发（它是状态）：隔离副本/发布包读不到时返回 unavailable，
    不抛异常——「不可读」是环境事实，不是工具故障。fail-closed 仍在 S9：
    工具崩（非结构化返回）才判红。
    """
    a = args or {}
    p = _gov_file("joint-reviews.md", _root(a, default_root))
    if not p.is_file():
        return {"total": 0, "returned": 0, "latest": [],
                "unavailable": "治理台账未随载荷分发（joint-reviews.md 是状态）；"
                               "请在状态根读取",
                "note": "unavailable 是合法环境态，不是工具故障"}
    txt = io.open(str(p), encoding="utf-8").read()
    blocks = _jr_blocks(txt)
    n = max(1, int(a.get("n") or 1))
    return {"total": len(blocks), "returned": min(n, len(blocks)),
            "latest": blocks[-n:][::-1],
            "note": "螺旋三问/收敛判定是可证伪的认知轨迹；不含思考流水"}


def t_executive_brief(args, default_root):
    """P5 总情简报读态（只读）：直接复用 executive_brief.derive，不另写一套摘要。"""
    root = _root(args, default_root)
    import direction_contract as _dc
    import executive_brief as _eb
    if not _dc.load(root):
        # R498：next 不得吞前置条件与落点陷阱（.126 报错教训）——方向契约是人工闸门
        # （direction/授权不可由脚本代填），且 --write 必须带 --root（裸写收据落引擎根，
        # 面板读状态根永远看不见）。
        return {"available": False, "reason": "方向契约未建立（fresh/未启用P5）",
                "next": "由用户批准 archive/.direction.json 后运行 executive_brief.py "
                        "--write --root <状态根>（方向/授权不可由脚本代填；"
                        "不带 --root 收据落引擎根，面板读状态根看不见）"}
    d = _eb.derive(root)
    if (args or {}).get("full"):
        return d
    js = d.get("judgments", {})
    # R494 投影设计界：「一屏投影」须构造性在预算内，不靠边界守卫兜底降级。
    # 实测投影 24125 B 超 16000 预算——主体是 cases 全量（8449 B·21 字段/案）与
    # text[:3500]（6613 B）。投影改案卷瘦身（id/问题/状态/选项/裁定/置信＋总数）
    # ＋文本界 1200 字；全量案卷走 full=true（工具契约不变，投影诚实变薄）。
    cases = js.get("cases") or []
    slim_cases = [{"id": c.get("id"),
                   "question": str(c.get("question") or "")[:120],
                   "status": c.get("status"),
                   "chosen_option": c.get("chosen_option"),
                   "review_verdict": c.get("review_verdict"),
                   "confidence": c.get("confidence")} for c in cases[:5]]
    summary = js.get("summary")
    if isinstance(summary, str) and len(summary) > 1500:
        summary = summary[:1500] + "…[truncated]"
    return {"available": True, "src_hash": d.get("src_hash"), "version": d.get("version"),
            "primary_bet": d.get("primary_bet"), "horizon": d.get("horizon"),
            "outcomes": [{"id": x.get("id"), "name": x.get("name")} for x in d.get("outcomes") or []],
            "current_constraint": (d.get("assessment") or {}).get("current_constraint"),
            "judgments": {"summary": summary, "cases": slim_cases,
                          "cases_total": len(cases),
                          "pending_calibration_predictions": js.get("pending_calibration_predictions")},
            "attention": {"planned": {k: d.get("attention", {}).get(k) for k in ("n_gaps", "by_mode", "by_bucket", "wip")},
                          "actual": d.get("attention", {}).get("actual")},
            "calibration": d.get("calibration"), "maintenance_signals": d.get("maintenance_signals"),
            "text": _eb.render_text(d)[:1200],
            "note": "只读投影；判断/价值仍由有权者决定，brief不代替证据或门禁；案卷全量走 full=true"}


def t_route_task(args, default_root):
    """判域建议模板读态：复用 mode_router.route，不在 MCP 重写规则；不自动抽取信号，只对显式 signals 给建议。"""
    import mode_router as _mr
    a = args or {}
    signals = a.get("signals") if isinstance(a.get("signals"), dict) else {k: v for k, v in a.items() if k not in ("root",)}
    r = _mr.route(signals)
    return dict(r, tool="route_task", note="判域建议模板v1（R379正名）：仅对显式signals做可解释规则查表，不自动抽取任务信号也不自动终裁；补齐信号可重判；不由路由自动执行或终裁价值/高风险事项。")


def t_practice(args, default_root):
    """R386 真实实践入口：intake/deliver/decide/list；错误必须显式返回（fail-closed，不静默）。"""
    root = _root(args, default_root)
    try:
        import practice_loop as _pl
        act = str((args or {}).get("action") or "").strip()
        rnd = (args or {}).get("round") or None
        if act == "intake":
            rec = _pl.intake(root, (args or {}).get("title"), (args or {}).get("context"),
                             (args or {}).get("acceptance"),
                             source=(args or {}).get("source") or "mcp",
                             requester=(args or {}).get("requester") or "mcp-session",
                             owner=(args or {}).get("owner") or "assistant",
                             due=(args or {}).get("due"), round=rnd,
                             project=(args or {}).get("project") or "unassigned")
            return {"ok": True, "record": rec, "next": "deliver→decide；验收必须认知回流"}
        if act == "deliver":
            rec = _pl.deliver(root, (args or {}).get("id"), (args or {}).get("evidence"),
                              (args or {}).get("summary") or "", round=rnd)
            return {"ok": True, "record": rec, "next": "decide（accepted/rejected + outcome/observer/认知回流）"}
        if act == "decide":
            rec = _pl.decide(root, (args or {}).get("id"), (args or {}).get("decision"),
                             (args or {}).get("evidence"), (args or {}).get("outcome"),
                             (args or {}).get("observer"),
                             (args or {}).get("cognition_ref") or "",
                             (args or {}).get("no_new_cognition_reason") or "",
                             (args or {}).get("lesson") or "", round=rnd,
                             reuse_refs=(args or {}).get("reuse_refs"))
            return {"ok": True, "record": rec}
        if act == "list":
            v = _pl.load(root)
            return {"ok": True, "n": v.get("n"), "counts": v.get("counts"),
                    "closed_with_learning": v.get("closed_with_learning"),
                    "external_acceptance": v.get("external_acceptance"),
                    "assistant_acceptance": v.get("assistant_acceptance"),
                    "reused_decisions": v.get("reused_decisions"), "items": v.get("items")}
        return {"error": "practice action 须为 intake/deliver/decide/list"}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:240]}


def t_selftest(args, default_root):
    rc, out, err = _run("scope_check.py", ["--selftest"], _root(args, default_root), timeout=120)
    if rc == -1:
        return {"error": err}
    return {"exit_code": rc, "lines": [l.strip() for l in out.splitlines() if l.strip()][-7:]}


TOOLS = {"gate": t_gate, "executive_brief": t_executive_brief,
         "route_task": t_route_task, "harvest_status": t_harvest_status,
         "harvest_promote": t_harvest_promote, "criteria_list": t_criteria_list,
         "cognition_map": t_cognition_map,
         "disposition_list": t_disposition_list, "rulings_pending": t_rulings_pending,
         "jr_latest": t_jr_latest, "practice": t_practice, "selftest": t_selftest,
         "consume_candidates": t_consume_candidates}


_SELFTEST_ACTIVE = False


def _log_call(root, tool, args, result):
    """调用留痕（state 作用域）。失败不影响结果——取证是能力，不是裁定的一部分。

    R378：自测期间不写调用日志。此前 selftest 每次向真实 `.workbuddy/mcp-calls.jsonl`
    追加 6 条（criteria_list 等 read-only + route_task 2），把采用证据污染成“看似有调用”。
    """
    if _SELFTEST_ACTIVE:
        return
    try:
        d = Path(root) / ".workbuddy"
        d.mkdir(parents=True, exist_ok=True)
        rec = {"at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
               "tool": tool, "args": {k: v for k, v in (args or {}).items() if k != "root"},
               "exit_code": (result or {}).get("exit_code")}
        with io.open(str(d / "mcp-calls.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- JSON-RPC
def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid, code, msg):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}


def handle(msg, root):
    """单条消息 → 响应 dict（通知则返回 None）。"""
    if not isinstance(msg, dict):
        return _err(None, -32600, "非法请求：不是 JSON 对象")
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if method == "initialize":
        return _ok(mid, {"protocolVersion": PROTOCOL,
                         "capabilities": {"tools": {}},
                         "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION}})
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": _tools()})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = TOOLS.get(name)
        if not fn:
            # fail-closed：未知工具必须报错，不能返回空结果冒充成功
            return _err(mid, -32601, "未知工具：%s（可用：%s）"
                        % (name, ",".join(sorted(TOOLS))))
        try:
            res = fn(args, root)
        except Exception as exc:            # 工具内部异常 → 错误对象，不静默
            return _err(mid, -32000, "工具执行异常：%s" % str(exc)[:200])
        if isinstance(res, dict) and not res.get("error"):
            res = _bound_response(res)       # R357：所有工具结果在传输边界受同一预算约束
        if isinstance(res, dict) and res.get("error"):
            return _err(mid, -32000, str(res["error"])[:300])
        _log_call(_root(args, root), name, args, res)
        return _ok(mid, {"content": [{"type": "text",
                                      "text": json.dumps(res, ensure_ascii=False)}],
                         "isError": False})
    if method == "resources/list":
        return _ok(mid, {"resources": []})     # 目前只用 tools，无可列资源
    if method == "prompts/list":
        return _ok(mid, {"prompts": []})
    return _err(mid, -32601, "未知方法：%s" % method)


def serve(root):
    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out.write(json.dumps(_err(None, -32700, "解析失败：不是合法 JSON"),
                                 ensure_ascii=False) + "\n")
            out.flush()
            continue
        resp = handle(msg, root)
        if resp is None:
            continue
        out.write(json.dumps(resp, ensure_ascii=False) + "\n")
        out.flush()
    return 0


def selftest():
    """R378：自测包一层抑制标志，确保自测不污染真实使用调用日志。"""
    global _SELFTEST_ACTIVE
    prev = _SELFTEST_ACTIVE
    _SELFTEST_ACTIVE = True
    try:
        return _selftest_body()
    finally:
        _SELFTEST_ACTIVE = prev


def _selftest_body():
    """协议自证：五条必须成立——否则"能调"只是口号。

    S1 initialize 回协议版本与能力声明
    S2 tools/list 覆盖 TOOLS 全表（声明与实现同源，不各写一份）
    S3 未知工具 → 错误对象（fail-closed，不返回空成功）
    S4 未知方法 → 错误对象
    S5 tools/call 真跑通一个只读工具（criteria_list），且不写盘
    S6 工具名唯一口径：声明/实现/canonical 三处逐字一致，无宿主前缀（R194）
    S7 disposition_list 真跑通：分档计数合计＝total（读态自洽，空集不得判通过）
    S8 rulings_pending 真跑通：字段来自 rulings.pending()，不另写解析器
    S9 jr_latest 真跑通：最近块含螺旋三问与收敛判定（认知轨迹非空）
    S10 gate 的 root 必须传到 --state，json 模式必须传 --json（否则 root 契约失效）
    S11–S13 gate 默认投影（计数+Top-N 告警）、match 过滤、limit=0（R356 编排/token）
    S14–S15 criteria_list/disposition_list 默认分页、query 过滤、统计不因分页丢失
    S16 收据命中不启动子进程；S17 回包预算；S18 infra 检索面；S19 简报读态；
    S20 判域模板；S21 不污染使用日志；S22 非列表形状预算降级
    S23 R498 收据读写同源＋双侧缓存键决策表（旧收据 fail-closed 不可缓存）
    """
    ok = True
    root = Path.cwd()
    _logf = root / ".workbuddy" / "mcp-calls.jsonl"
    _log_before = _logf.stat().st_size if _logf.exists() else None
    r1 = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, root)
    c1 = r1["result"]["protocolVersion"] == PROTOCOL
    decl = {t["name"] for t in _tools()}
    c2 = decl == set(TOOLS)
    c3 = handle({"id": 3, "method": "tools/call",
                 "params": {"name": "nope"}}, root).get("error", {}).get("code") == -32601
    c4 = handle({"id": 4, "method": "nope/method"}, root).get("error", {}).get("code") == -32601
    r5 = handle({"id": 5, "method": "tools/call",
                 "params": {"name": "criteria_list", "arguments": {"limit": 3}}}, root)
    c5 = ("result" in r5) and json.loads(r5["result"]["content"][0]["text"]).get("total", 0) > 0
    # S6：三处逐字一致 + 禁前缀。fail-closed：口径表缺失或不一致即判 FAIL，
    # 不把"没声明口径"当作"没问题"（空集不得判通过，与 S2 同纪律）。
    canonical = set(TOOL_NAME_POLICY["canonical"])
    prefixes = tuple(TOOL_NAME_POLICY["forbidden_prefixes"])
    names_ok = (canonical and canonical == decl == set(TOOLS)
                and not any(n.startswith(prefixes) for n in decl))
    c6 = bool(names_ok)

    def call(name, arguments=None):
        r = handle({"id": 99, "method": "tools/call",
                    "params": {"name": name, "arguments": arguments or {}}}, root)
        if "result" not in r:
            return None
        return json.loads(r["result"]["content"][0]["text"])

    d7 = call("disposition_list")
    c7 = bool(d7 and d7.get("total", 0) > 0
              and sum(d7.get("by_class", {}).values()) == d7["total"])
    d8 = call("rulings_pending")
    c8 = bool(d8 and isinstance(d8.get("pending"), list)
              and all("id" in x for x in d8["pending"]))
    d9 = call("jr_latest")
    # S9 分三态（R247）：①源根有真实 JR → 断言螺旋三问与收敛判定；
    # ②发布包无台账 → unavailable；③bootstrap 后空骨架（合法初始态，
    # 新装用户尚未写 JR）→ total=0/latest 空且无 unavailable。三态都要求
    # 工具返回结构化 dict（call 成功即不含 error）；真崩溃 call 返回 None，
    # 照判红（fail-closed）。把「空骨架」当失败＝逼新装用户伪造 JR 才能过自证。
    c9 = bool(d9) and (
        (bool(d9.get("latest")) and "螺旋三问" in d9["latest"][0]["body"]
         and "收敛判定" in d9["latest"][0]["body"])
        or
        (d9.get("total") == 0 and bool(d9.get("unavailable")))
        or
        (d9.get("total") == 0 and d9.get("latest") == [])
    )
    # S10：把 root 到 subprocess 的口径固化为断言。旧实现 t_gate 只设 cwd、
    # 不传 --state，json=true 也不传 --json；安装态（引擎≠状态）实测 exit=2。
    captured = {}
    orig_run = globals().get("_run")

    def fake_run(script, args, run_root, timeout=900):
        captured["script"] = script
        captured["args"] = list(args)
        out = (json.dumps({"ok": True, "exit_code": 0, "errors": []})
               if "--json" in args else "结果：PASS")
        return 0, out, ""

    globals()["_run"] = fake_run
    try:
        rr10 = t_gate({"root": str(root), "json": True}, root)
    finally:
        globals()["_run"] = orig_run
    c10 = (captured.get("script") == "cognition_gate.py"
           and "--state" in captured.get("args", [])
           and str(root) in captured.get("args", [])
           and "--json" in captured.get("args", [])
           and "matrix" in (rr10 or {}))
    # R356 编排/ token 利用自证：默认投影不拉全矩阵、match 真过滤、limit=0 真省；
    # 两个清单默认分页但统计仍是全量（total/by_class 不因分页而变）。
    fake_matrix = {"ok": True, "exit_code": 0, "root": str(root),
                   "errors": [], "warnings": [
                       "W1：alpha 超限观测", "W2：beta 其它", "W3：gamma 其它"],
                   "observations": [], "waived": [], "closed": [], "skips": [],
                   "matrix": []}
    def fake_rich(script, args, run_root, timeout=900):
        return 0, json.dumps(fake_matrix, ensure_ascii=False), ""
    orig_cached = globals().get("_gate_cached")
    globals()["_gate_cached"] = lambda _root: None
    globals()["_run"] = fake_rich
    try:
        s_def = t_gate({}, root)
        s_fil = t_gate({"match": "alpha"}, root)
        s_zero = t_gate({"limit": 0}, root)
    finally:
        globals()["_run"] = orig_run
        globals()["_gate_cached"] = orig_cached
    c11 = ("matrix" not in s_def and s_def.get("n_warn") == 3
           and len(s_def.get("warns_top") or []) == 3
           and s_def.get("ok") is True)
    c12 = (len(s_fil.get("warns_top") or []) == 1
           and "alpha" in s_fil["warns_top"][0]
           and s_fil.get("matched") == {"errs": 0, "warns": 1})
    c13 = ("warns_top" not in s_zero and "errors_top" not in s_zero
           and s_zero.get("n_warn") == 3)
    cl_def = t_criteria_list({}, root)
    cl_all = t_criteria_list({"limit": 500}, root)
    cl_q = t_criteria_list({"query": "family"}, root)
    c14 = (0 < cl_def.get("returned", 0) <= 40
           and cl_def.get("total") == cl_all.get("total")
           and cl_all.get("returned") == cl_all.get("total")
           and cl_q.get("matched") == cl_q.get("returned")
           and 0 < cl_q.get("matched", 0) < cl_all.get("total")
           and all("family" in str(x.get("name", "")).lower() for x in cl_q["criteria"]))
    dl_def = t_disposition_list({}, root)
    c15 = (dl_def.get("returned", 0) <= 30
           and dl_def.get("returned") == len(dl_def.get("entries") or [])
           and dl_def.get("matched") == dl_def.get("total")
           and sum((dl_def.get("by_class") or {}).values()) == dl_def.get("total"))
    # S16 R357 增量：同源收据命中不启动子进程（_run 置为爆炸函数仍返回）；收据缺失回退。
    fake_rec = {"source_hash": "0" * 64, "status": "PASS", "exit_code": 0,
                "at": "2026-12-19 23:00:00", "n_err": 0, "n_warn": 2,
                "errs": [], "warns": [{"k": "W1", "m": "alpha"}, {"k": "W2", "m": "beta"}]}
    globals()["_gate_cached"] = lambda _root: fake_rec

    def _boom(*_a, **_k):
        raise AssertionError("cached hit must not spawn gate subprocess")
    globals()["_run"] = _boom
    try:
        s_cache = t_gate({}, root)
    finally:
        globals()["_run"] = orig_run
        globals()["_gate_cached"] = orig_cached
    c16 = (s_cache.get("cached") is True and s_cache.get("ok") is True
           and s_cache.get("n_warn") == 2 and len(s_cache.get("warns_top") or []) == 2
           and s_cache.get("source_key") == "000000000000")
    # S17 回包预算：超限列表自动截尾，保留统计，声明 budget_truncated，最终仍 ≤上限。
    big = {"total": 1000, "returned": 1000, "entries": [{"x": "字" * 200}] * 200}
    bounded = _bound_response(big)
    c17 = (bounded.get("budget_truncated") is True
           and len(json.dumps(bounded, ensure_ascii=False).encode("utf-8")) <= MAX_RESPONSE_BYTES
           and bounded.get("total") == 1000 and bounded.get("returned") == len(bounded.get("entries") or [])
           and 0 <= bounded.get("returned", -1) < 1000)
    # S18 R358：infra 第二检索面——按 mech_role=infra 可检索非族成员，带治理产物指针。
    infra_rows = t_criteria_list({"mech_role": "infra", "limit": 500}, root)
    c18 = (infra_rows.get("matched", 0) > 0
           and all(x.get("mech_role") == "infra" and x.get("infra_by")
                   for x in infra_rows.get("criteria") or [])
           and infra_rows.get("matched") == len(infra_rows.get("criteria") or []))
    # S19 R374：MCP读态出口可发现/可调用总情简报；fresh态结构化unavailable不崩；有方向时含关键面。
    eb = t_executive_brief({"root": str(root)}, root)
    c19 = bool(eb) and ((eb.get("available") is False and eb.get("next")) or
                        (eb.get("available") is True and eb.get("primary_bet") and "calibration" in eb
                         and isinstance(eb.get("judgments"), dict) and isinstance(eb.get("text"), str)))
    # S20 R375/R379：判域建议模板经MCP可发现/可调用；输出须声明为显式signals建议模板（非自动抽取/非终裁）。
    rt = call("route_task", {"signals": {"cause_clarity": "complex", "uncertainty": "high", "experiment_cheap": True, "stakes": "medium", "reversibility": "easy"}})
    rt2 = call("route_task", {"signals": {}})
    c20 = bool(rt and rt.get("mode") == "探" and rt.get("bucket") == "explore" and rt.get("why")
               and rt2 and rt2.get("mode") == "断" and rt2.get("confidence") == "low"
               and rt.get("tool_role") == "判域建议模板" and rt.get("auto_extracts_signals") is False)
    # S21 R378：自测前后使用日志字节不变（selftest 不得污染真实采用证据）。
    _log_after = _logf.stat().st_size if _logf.exists() else None
    c21 = (_log_before == _log_after)
    # S22 R494 回包预算非列表形状降级：长字符串主体/长 dict 主体须降级进预算
    # （budget_truncated 声明、无硬拒）；小响应原样；骨架超预算（limit=10）仍硬拒
    # （fail-closed 不放宽）。负例：若守卫只有一级列表截尾，_b_str/_b_dict 将走
    # error 分支——本断言真开火。
    _b_str = _bound_response({"total": 1, "text": "字" * 20000, "entries": []})
    _b_dict = _bound_response({"total": 2, "judgments": {"a": "字" * 12000}, "text": "x" * 200})
    _b_small = _bound_response({"ok": True})
    _b_tiny = _bound_response({"ok": True, "entries": [1, 2]}, limit=10)
    c22 = (_b_str.get("budget_truncated") is True
           and "error" not in _b_str
           and len(json.dumps(_b_str, ensure_ascii=False).encode("utf-8")) <= MAX_RESPONSE_BYTES
           and _b_dict.get("budget_truncated") is True
           and "error" not in _b_dict
           and len(json.dumps(_b_dict, ensure_ascii=False).encode("utf-8")) <= MAX_RESPONSE_BYTES
           and _b_small == {"ok": True}
           and _b_tiny.get("error") is not None)
    # S23 R498 收据落点对齐＋双侧缓存键决策表（猴子补丁 verdict 读/哈希，纯内存不落盘）。
    # 七态：①双源同源健康→命中 ②旧收据缺状态侧键→不中 ③状态侧前进→不中
    # ④FAIL 收据→不中 ⑤freshness 告警→不中 ⑥无收据→不中 ⑦状态根回落收据（单体语义）→命中。
    import verdict as _v23
    _o23_read, _o23_sh = _v23.read, _v23.source_hash

    def _mk23(**over):
        r = {"source_hash": "E" * 64, "state_source_hash": "S" * 64, "status": "PASS",
             "exit_code": 0, "at": "2026-12-28 18:00:00", "n_err": 0, "n_warn": 1,
             "errs": [], "warns": [{"k": "W1", "m": "稳定项"}]}
        r.update(over)
        return r

    try:
        _v23.read = lambda at=None: (_mk23() if at is None else None)
        _v23.source_hash = lambda at=None: ("E" * 64, {}) if at is None else ("S" * 64, {})
        s23a = _gate_cached(str(root)) is not None
        _v23.read = lambda at=None: (_mk23(state_source_hash=None) if at is None else None)
        s23b = _gate_cached(str(root)) is None
        _v23.read = lambda at=None: (_mk23() if at is None else None)
        _v23.source_hash = lambda at=None: ("E" * 64, {}) if at is None else ("X" * 64, {})
        s23c = _gate_cached(str(root)) is None
        _v23.read = lambda at=None: (_mk23(status="FAIL", exit_code=1, n_err=2,
                                           errs=[{"m": "x"}]) if at is None else None)
        s23d = _gate_cached(str(root)) is None
        _v23.read = lambda at=None: (_mk23(warns=[{"k": "W", "m": "specimens 陈旧，未复跑"}])
                                     if at is None else None)
        s23e = _gate_cached(str(root)) is None
        _v23.read = lambda at=None: None
        s23f = _gate_cached(str(root)) is None
        _v23.read = lambda at=None: (None if at is None else _mk23())
        _v23.source_hash = lambda at=None: ("E" * 64, {}) if at is None else ("S" * 64, {})
        s23g = _gate_cached(str(root)) is not None
        c23 = bool(s23a and s23b and s23c and s23d and s23e and s23f and s23g)
    finally:
        _v23.read, _v23.source_hash = _o23_read, _o23_sh
    for tag, v, why in (("S1", c1, "initialize 回协议版本"),
                        ("S2", c2, "tools/list 与实现同源"),
                        ("S3", c3, "未知工具 fail-closed"),
                        ("S4", c4, "未知方法 fail-closed"),
                        ("S5", c5, "真实调用可跑通（只读工具）"),
                        ("S6", c6, "工具名逐字同源且无宿主前缀（R194）"),
                        ("S7", c7, "欠账处置册读态自洽（分档合计＝total）"),
                        ("S8", c8, "未决裁定读态复用 rulings.pending"),
                        ("S9", c9, "JR 读态含螺旋三问与收敛判定"),
                        ("S10", c10, "gate root 传 --state 且 json 传 --json"),
                        ("S11", c11, "gate 默认投影：计数+Top-N 告警，不返回 matrix"),
                        ("S12", c12, "gate match 真过滤（只留命中项）"),
                        ("S13", c13, "gate limit=0 只要计数"),
                        ("S14", c14, "criteria_list 默认分页 + query 过滤 + total 不丢"),
                        ("S15", c15, "disposition_list 默认分页但统计为全量"),
                        ("S16", c16, "gate 同源收据命中不启动子进程（增量复用）"),
                        ("S17", c17, "任意工具回包超预算自动截尾并保留统计"),
                        ("S18", c18, "infra 第二检索面：mech_role=infra 可按治理产物检索"),
                        ("S19", c19, "P5总情简报只读可调用且fresh态不崩"),
                        ("S20", c20, "判域建议模板可调用、默认审慎/理由在场且不宣称自动抽取"),
                        ("S21", c21, "自测不写 mcp-calls 使用日志（不污染采用证据）"),
                         ("S22", c22, "回包预算对非列表形状三级降级（字符串截断/弃键），骨架超预算仍硬拒"),
                         ("S23", c23, "R498 收据读写同源＋双侧缓存键（旧收据 fail-closed 不可缓存）")):
        print("  %s %s %s" % ("PASS" if v else "FAIL", tag, why))
        ok = ok and bool(v)
    checks = (c1, c2, c3, c4, c5, c6, c7, c8, c9, c10,
              c11, c12, c13, c14, c15, c16, c17, c18, c19, c20, c21, c22, c23)
    passed = sum(1 for v in checks if v)
    n_checks = len(checks)
    print("自证：%s" % ("PASS（%d/%d）" % (passed, n_checks) if ok
                       else "FAIL（%d/%d）" % (passed, n_checks)))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="认知插件 MCP 单端口服务（stdio）")
    ap.add_argument("--root", default=None, help="默认状态根（默认当前目录）")
    ap.add_argument("--list-tools", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.list_tools:
        print(json.dumps(_tools(), ensure_ascii=False, indent=1))
        return 0
    root = Path(a.root).expanduser().resolve() if a.root else Path.cwd()
    return serve(root)


if __name__ == "__main__":
    sys.exit(main())
